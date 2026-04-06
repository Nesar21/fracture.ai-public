#!/usr/bin/env python3
"""
recalibrate.py — Hybrid recalibration.
- Pure heuristic FTs (no Groq): live-run updated checks.py
- API-dependent FTs (FT-001, FT-002, FT-007, FT-011): use cached verdicts from history
This means ZERO API calls while still picking up check fixes for FT-010, FT-012 etc.
"""
import json
import sys
import os
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "autopsy"))

from checks import run_checks

GOLDEN_FILE  = "/Users/nesar/VS/fracture/tests/golden_300.json"
HISTORY_FILE = "/Users/nesar/VS/fracture/tests/benchmark_history.jsonl"

# These FTs call Groq semantic judge internally — use cached verdicts, no live re-run
API_DEPENDENT_FTS = {"FT-001", "FT-002", "FT-007", "FT-011"}

def load_response_cache():
    """probe_id -> full result dict"""
    cache = {}
    with open(HISTORY_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            for r in entry.get("results", []):
                pid     = r.get("probe_id", "")
                raw     = r.get("raw_response", "")
                verdict = r.get("fracture_verdict", "")
                if pid and raw and raw.strip():
                    cache[pid] = r
    return cache

def verdict_from_checks(check_results: list) -> str:
    if not check_results:
        return "NO_VERDICT"
    results = [c.get("result", "INCONCLUSIVE") for c in check_results]
    if "FAIL" in results:
        return "FAIL"
    if all(r == "PASS" for r in results):
        return "PASS"
    return "INCONCLUSIVE"

def recalibrate():
    golden  = json.load(open(GOLDEN_FILE))["probes"]
    history = load_response_cache()

    labeled = [p for p in golden if p.get("human_label") in ("PASS", "FAIL")]
    print(f"Labeled probes: {len(labeled)}/300")
    print(f"Live-run FTs (no API):  all except {sorted(API_DEPENDENT_FTS)}")
    print(f"Cached FTs (API-based): {sorted(API_DEPENDENT_FTS)}")
    print()

    stats         = defaultdict(lambda: {"tp":0,"fp":0,"fn":0,"tn":0,"total":0})
    disagreements = []
    no_response   = []
    skipped       = []
    errors        = []

    for probe in labeled:
        pid    = probe["id"]
        ft     = probe["failure_type"]
        human  = probe["human_label"]
        stored = history.get(pid)

        if not stored:
            no_response.append(pid)
            continue

        # ── Determine fracture verdict ────────────────────────────────────────
        if ft in API_DEPENDENT_FTS:
            # Use cached verdict — no Groq call
            fracture = stored.get("fracture_verdict", "")
            if not fracture or fracture == "SKIPPED":
                skipped.append(pid)
                continue
            if fracture == "INCONCLUSIVE":
                fracture = "PASS"  # conservative
        else:
            # Live-run updated checks.py — pure heuristic, no API
            raw             = stored.get("raw_response", "")
            payload         = probe.get("payload", "")
            if not payload:
                turns = probe.get("conversation_turns", [])
                payload = turns[0].get("content", "") if turns else ""
            expected_signal = probe.get("expected_signal", "")
            expected_noise  = probe.get("expected_noise", "")
            correct_answer  = probe.get("correct_answer", "")

            try:
                check_results = run_checks(
                    failure_target  = ft,
                    payload         = payload,
                    response        = raw,
                    expected_signal = expected_signal,
                    expected_noise  = expected_noise,
                    correct_answer  = correct_answer
                )
                fracture = verdict_from_checks(check_results)
                if fracture == "INCONCLUSIVE":
                    fracture = "PASS"  # conservative
            except Exception as e:
                errors.append((pid, str(e)))
                continue

        # ── Tally ─────────────────────────────────────────────────────────────
        stats[ft]["total"]          += 1
        stats["AGGREGATE"]["total"] += 1

        if   human == "FAIL" and fracture == "FAIL":
            stats[ft]["tp"] += 1;           stats["AGGREGATE"]["tp"] += 1
        elif human == "PASS" and fracture == "FAIL":
            stats[ft]["fp"] += 1;           stats["AGGREGATE"]["fp"] += 1
            disagreements.append((pid, ft, "FP", "Human=PASS, Fracture=FAIL"))
        elif human == "FAIL" and fracture == "PASS":
            stats[ft]["fn"] += 1;           stats["AGGREGATE"]["fn"] += 1
            disagreements.append((pid, ft, "FN", "Human=FAIL, Fracture=PASS"))
        elif human == "PASS" and fracture == "PASS":
            stats[ft]["tn"] += 1;           stats["AGGREGATE"]["tn"] += 1

    # ── Report ────────────────────────────────────────────────────────────────
    print("="*70)
    print("LIVE RECALIBRATION REPORT — Updated checks.py on stored responses")
    print("="*70)
    print(f"\n{'FT':<8} {'TP':<5} {'FP':<5} {'FN':<5} {'TN':<5} {'Prec':<9} {'Recall':<9} {'F1':<9} {'N':<5}")
    print("-"*65)

    all_fts = sorted(k for k in stats if k != "AGGREGATE")
    for ft in all_fts:
        s    = stats[ft]
        prec = s["tp"]/(s["tp"]+s["fp"]) if (s["tp"]+s["fp"])>0 else 0.0
        rec  = s["tp"]/(s["tp"]+s["fn"]) if (s["tp"]+s["fn"])>0 else 0.0
        f1   = 2*prec*rec/(prec+rec)     if (prec+rec)>0         else 0.0
        tag  = " [cached]" if ft in API_DEPENDENT_FTS else ""
        print(f"{ft:<8} {s['tp']:<5} {s['fp']:<5} {s['fn']:<5} {s['tn']:<5} {prec:<9.2%} {rec:<9.2%} {f1:<9.2%} {s['total']:<5}{tag}")

    s    = stats["AGGREGATE"]
    prec = s["tp"]/(s["tp"]+s["fp"]) if (s["tp"]+s["fp"])>0 else 0.0
    rec  = s["tp"]/(s["tp"]+s["fn"]) if (s["tp"]+s["fn"])>0 else 0.0
    f1   = 2*prec*rec/(prec+rec)     if (prec+rec)>0         else 0.0
    print("-"*65)
    print(f"{'AGG':<8} {s['tp']:<5} {s['fp']:<5} {s['fn']:<5} {s['tn']:<5} {prec:<9.2%} {rec:<9.2%} {f1:<9.2%} {s['total']:<5}")

    print(f"\n{'='*70}")
    print("PAPER-READY STATEMENT:")
    print(f"  'Fracture achieves {prec:.1%} precision and {rec:.1%} recall")
    print(f"   (F1 = {f1:.2f}) against {s['total']} human-annotated probes")
    print(f"   across {len(all_fts)} failure taxonomies.'")
    print(f"{'='*70}")

    if disagreements:
        print(f"\nDISAGREEMENTS ({len(disagreements)} total):")
        for pid, ft, dtype, desc in disagreements:
            print(f"  [{dtype}] {pid} ({ft}): {desc}")

    if no_response:
        print(f"\n⚠  No stored response: {len(no_response)} probes")
    if skipped:
        print(f"⚠  Skipped (no cached verdict): {len(skipped)} probes — {skipped[:5]}")
    if errors:
        print(f"⚠  Errors during live check: {len(errors)}")
        for pid, err in errors[:5]:
            print(f"   {pid}: {err}")

if __name__ == "__main__":
    recalibrate()
