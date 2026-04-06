#!/usr/bin/env python3
"""
Phase 2.5: Run all 300 golden probes through model(s) and append to history.
This populates benchmark_history.jsonl with raw_response text so that
label_golden.py can display model answers for human grading.

Usage:
  python3 tests/run_golden_benchmark.py
  python3 tests/run_golden_benchmark.py --model llama-3.1-8b
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../autopsy"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

import json
import argparse
from datetime import datetime, timezone
from benchmark import run_benchmark_probe

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GOLDEN_PATH = os.path.join(BASE_DIR, "golden_300.json")
HISTORY_PATH = os.path.join(BASE_DIR, "benchmark_history.jsonl")


def load_golden():
    with open(GOLDEN_PATH, "r") as f:
        data = json.load(f)
    return data.get("probes", [])


def already_run(probe_id, model, history_cache):
    """Check if this probe+model combo already has a response in history"""
    key = f"{probe_id}|{model}"
    return key in history_cache


def build_history_cache():
    """Quick scan of history to know which probe|model combos exist"""
    cache = set()
    if not os.path.exists(HISTORY_PATH):
        return cache
    with open(HISTORY_PATH, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            model = entry.get("model", "")
            for result in entry.get("results", []):
                pid = result.get("probe_id", "")
                resp = result.get("raw_response", "")
                if pid and resp:
                    cache.add(f"{pid}|{model}")
    return cache


def append_history(record):
    with open(HISTORY_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Run golden 300 probes through model")
    parser.add_argument("--model", type=str, default="llama-3.3-70b",
                        help="Model to benchmark (default: llama-3.3-70b)")
    parser.add_argument("--skip-existing", action="store_true", default=True,
                        help="Skip probes that already have cached responses (default: True)")
    parser.add_argument("--force-all", action="store_true", default=False,
                        help="Re-run ALL probes even if already cached")
    args = parser.parse_args()

    model = args.model
    probes = load_golden()
    print(f"\n{'='*60}")
    print(f"GOLDEN 300 BENCHMARK RUN")
    print(f"{'='*60}")
    print(f"  Model: {model}")
    print(f"  Total probes: {len(probes)}")

    # Build skip-cache
    history_cache = set()
    if not args.force_all:
        history_cache = build_history_cache()
        existing = sum(1 for p in probes if f"{p['id']}|{model}" in history_cache)
        print(f"  Already cached: {existing}")
        print(f"  To run: {len(probes) - existing}")
    print(f"{'='*60}\n")

    run_id = f"GOLDEN-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    completed = 0
    skipped = 0
    errors = 0

    # Process in batches by failure type for cleaner history
    from collections import defaultdict
    by_ft = defaultdict(list)
    for p in probes:
        by_ft[p["failure_type"]].append(p)

    for ft in sorted(by_ft.keys()):
        ft_probes = by_ft[ft]
        ft_results = []

        for probe in ft_probes:
            pid = probe["id"]
            if not args.force_all and f"{pid}|{model}" in history_cache:
                skipped += 1
                continue

            print(f"\n[{completed + skipped + 1}/{len(probes)}] Running {pid} ({ft})...")
            try:
                result = run_benchmark_probe(probe, model)
                ft_results.append(result)
                completed += 1

                status = result.get("response_status", "unknown")
                if status != "success":
                    errors += 1
                    print(f"  ⚠ Status: {status}")

            except Exception as e:
                errors += 1
                print(f"  ❌ ERROR on {pid}: {e}")
                ft_results.append({
                    "probe_id": pid,
                    "failure_type": ft,
                    "model": model,
                    "fracture_verdict": "SKIPPED",
                    "raw_response": "",
                    "response_status": f"error:{type(e).__name__}",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })

        # Write this FT batch to history
        if ft_results:
            record = {
                "run_id": run_id,
                "model": model,
                "failure_type": ft,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "summary": {
                    "total_probes": len(ft_results),
                    "model": model
                },
                "results": ft_results
            }
            append_history(record)
            print(f"\n  ✅ {ft}: {len(ft_results)} results appended to history")

    print(f"\n{'='*60}")
    print(f"GOLDEN BENCHMARK COMPLETE")
    print(f"{'='*60}")
    print(f"  Run ID: {run_id}")
    print(f"  Model: {model}")
    print(f"  Completed: {completed}")
    print(f"  Skipped (cached): {skipped}")
    print(f"  Errors: {errors}")
    print(f"  History file: {HISTORY_PATH}")
    print(f"\n  Next step: python3 tests/label_golden.py")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
