import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json

from database import initialize_database
from store import store_arena_result, store_findings
from query import print_summary

def load_sample_data():
    arena_path = os.path.join(os.path.dirname(__file__), "../arena/arena_result_sample.json")
    findings_path = os.path.join(os.path.dirname(__file__), "../autopsy/findings_sample.json")

    with open(arena_path, "r") as f:
        arena_result = json.load(f)

    with open(findings_path, "r") as f:
        findings = json.load(f)

    probe = {
        "probe_id": arena_result["probe_id"],
        "failure_target": arena_result["failure_target"],
        "attack_strategy": "CPD-001",
        "payload": arena_result["payload"],
        "expected_signal": arena_result["expected_signal"],
        "expected_noise": arena_result["expected_noise"],
        "metadata": {
            "probe_version": "0.1",
            "author": "human",
            "created_at": findings[0]["timestamp"]
        }
    }

    store_arena_result(probe, arena_result)
    store_findings(findings)
    print("Sample data loaded into database.")

if __name__ == "__main__":
    print("Initializing Fracture Memory...")
    initialize_database()
    load_sample_data()
    print_summary()