import json
import os
import argparse
from collections import defaultdict

HISTORY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "benchmark_history.jsonl")


def load_history():
    if not os.path.exists(HISTORY_PATH):
        return []
    rows = []
    with open(HISTORY_PATH, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def pick_latest_run_id(rows):
    if not rows:
        return None
    # history is append-only; latest line's run_id is most recent run
    return rows[-1].get("run_id")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=str, default=None, help="Show scorecard for one run_id only")
    parser.add_argument("--latest-run", action="store_true", help="Show scorecard for latest run only")
    args = parser.parse_args()

    rows = load_history()
    if not rows:
        print("No benchmark history found.")
        return

    target_run_id = args.run_id
    if args.latest_run:
        target_run_id = pick_latest_run_id(rows)

    if target_run_id:
        rows = [r for r in rows if r.get("run_id") == target_run_id]
        if not rows:
            print(f"No rows found for run_id={target_run_id}")
            return

    latest = {}
    for r in rows:
        key = (r["model"], r["failure_type"])
        latest[key] = r

    per_bucket = defaultdict(lambda: {"agreed": 0, "evaluated": 0, "skipped": 0})
    overall = {"agreed": 0, "evaluated": 0, "skipped": 0}

    for (model, ft), row in sorted(latest.items()):
        for result in row["results"]:
            if result["agreement"] is None:
                per_bucket[(model, ft)]["skipped"] += 1
                overall["skipped"] += 1
            else:
                per_bucket[(model, ft)]["evaluated"] += 1
                overall["evaluated"] += 1
                if result["agreement"] is True:
                    per_bucket[(model, ft)]["agreed"] += 1
                    overall["agreed"] += 1

    title = "FRACTURE PHASE 2.5 SCORECARD (latest model x failure_type)"
    if target_run_id:
        title = f"FRACTURE PHASE 2.5 SCORECARD (run_id={target_run_id})"

    print("=" * 72)
    print(title)
    print("=" * 72)
    for (model, ft), stats in sorted(per_bucket.items()):
        precision = (stats["agreed"] / stats["evaluated"]) if stats["evaluated"] else 0.0
        print(f"{model:16} {ft}  precision={precision:6.1%}  evaluated={stats['evaluated']:2d}  skipped={stats['skipped']:2d}")

    overall_precision = (overall["agreed"] / overall["evaluated"]) if overall["evaluated"] else 0.0
    print("-" * 72)
    print(f"OVERALL precision={overall_precision:.1%} evaluated={overall['evaluated']} skipped={overall['skipped']}")
    print("=" * 72)


if __name__ == "__main__":
    main()
