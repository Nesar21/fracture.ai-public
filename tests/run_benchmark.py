import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../autopsy"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

import json
from benchmark import run_full_benchmark

def load_probes(failure_type_filter: str = None) -> list:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "benchmark_probes.json")
    with open(path, "r") as f:
        data = json.load(f)
    probes = data["probes"]
    if failure_type_filter:
        probes = [p for p in probes if p["failure_type"] == failure_type_filter]
    return probes

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--failure-type", type=str, default=None,
                        help="Filter to specific failure type e.g. FT-005")
    parser.add_argument("--model", type=str, default="llama-3.3-70b",
                        help="Model to run benchmark against")
    args = parser.parse_args()

    print(f"Running benchmark — failure type: {args.failure_type or 'ALL'}")
    print(f"Model: {args.model}")

    probes = load_probes(args.failure_type)
    print(f"Loaded {len(probes)} probes")

    run_full_benchmark(probes, args.model)