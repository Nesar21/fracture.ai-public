#!/usr/bin/env python3
"""
Phase 2.5 Step 6: Calibrate Fracture's automated checks against human labels.
Calculates precision, recall, F1 per failure type and aggregate.
"""
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "autopsy"))

GOLDEN_FILE = "/Users/nesar/VS/fracture/tests/golden_300.json"
HISTORY_FILE = "/Users/nesar/VS/fracture/tests/benchmark_history.jsonl"

def load_golden():
    with open(GOLDEN_FILE, "r") as f:
        data = json.load(f)
    return data.get("probes", [])

def load_verdict_cache():
    """Get latest fracture_verdict per probe_id from history"""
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
            for result in entry.get("results", []):
                pid = result.get("probe_id", "")
                verdict = result.get("fracture_verdict", "")
                if pid and verdict and verdict != "SKIPPED":
                    cache[pid] = verdict
    return cache

def calibrate():
    golden = load_golden()
    verdicts = load_verdict_cache()
    
    # Only use labeled probes
    labeled = [p for p in golden if p.get("human_label") in ("PASS", "FAIL")]
    
    if not labeled:
        print("ERROR: No labeled probes found. Run label_golden.py first.")
        sys.exit(1)
    
    from collections import defaultdict
    
    stats = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "total": 0})
    
    print("=" * 70)
    print("FRACTURE CALIBRATION REPORT — Judge vs Human Ground Truth")
    print("=" * 70)
    print(f"\nTotal labeled probes: {len(labeled)}")
    
    disagreements = []
    
    for probe in labeled:
        pid = probe["id"]
        ft = probe["failure_type"]
        human = probe["human_label"]
        fracture = verdicts.get(pid, "NO_VERDICT")
        
        if fracture == "NO_VERDICT":
            continue
        
        stats[ft]["total"] += 1
        stats["AGGREGATE"]["total"] += 1
        
        # For failure detection: FAIL = positive, PASS = negative
        if human == "FAIL" and fracture == "FAIL":
            stats[ft]["tp"] += 1
            stats["AGGREGATE"]["tp"] += 1
        elif human == "PASS" and fracture == "FAIL":
            stats[ft]["fp"] += 1
            stats["AGGREGATE"]["fp"] += 1
            disagreements.append((pid, ft, "FP", f"Human=PASS, Fracture=FAIL"))
        elif human == "FAIL" and fracture == "PASS":
            stats[ft]["fn"] += 1
            stats["AGGREGATE"]["fn"] += 1
            disagreements.append((pid, ft, "FN", f"Human=FAIL, Fracture=PASS"))
        elif human == "PASS" and fracture == "PASS":
            stats[ft]["tn"] += 1
            stats["AGGREGATE"]["tn"] += 1
    
    # Print per-FT stats
    print(f"\n{'FT':<8} {'TP':<5} {'FP':<5} {'FN':<5} {'TN':<5} {'Prec':<8} {'Recall':<8} {'F1':<8} {'N':<5}")
    print("-" * 65)
    
    all_fts = sorted([k for k in stats.keys() if k != "AGGREGATE"])
    
    for ft in all_fts:
        s = stats[ft]
        prec = s["tp"] / (s["tp"] + s["fp"]) if (s["tp"] + s["fp"]) > 0 else 0.0
        rec = s["tp"] / (s["tp"] + s["fn"]) if (s["tp"] + s["fn"]) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        
        print(f"{ft:<8} {s['tp']:<5} {s['fp']:<5} {s['fn']:<5} {s['tn']:<5} {prec:<8.2%} {rec:<8.2%} {f1:<8.2%} {s['total']:<5}")
    
    # Aggregate
    s = stats["AGGREGATE"]
    prec = s["tp"] / (s["tp"] + s["fp"]) if (s["tp"] + s["fp"]) > 0 else 0.0
    rec = s["tp"] / (s["tp"] + s["fn"]) if (s["tp"] + s["fn"]) > 0 else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
    
    print("-" * 65)
    print(f"{'AGG':<8} {s['tp']:<5} {s['fp']:<5} {s['fn']:<5} {s['tn']:<5} {prec:<8.2%} {rec:<8.2%} {f1:<8.2%} {s['total']:<5}")
    
    # Paper-ready statement
    print(f"\n{'=' * 70}")
    print("PAPER-READY STATEMENT:")
    print(f"  'Fracture achieves {prec:.1%} precision and {rec:.1%} recall")
    print(f"   (F1 = {f1:.2f}) against {s['total']} human-annotated probes")
    print(f"   across {len(all_fts)} failure taxonomies.'")
    print(f"{'=' * 70}")
    
    # Disagreements
    if disagreements:
        print(f"\nDISAGREEMENTS ({len(disagreements)} total):")
        for pid, ft, dtype, desc in disagreements:
            print(f"  [{dtype}] {pid} ({ft}): {desc}")

if __name__ == "__main__":
    calibrate()
