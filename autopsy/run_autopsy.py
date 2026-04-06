import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

import json
import uuid
from datetime import datetime, timezone
from checks import run_checks


def generate_finding_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"FND-{date}-{short}"


def run_autopsy(arena_result: dict) -> list:
    findings = []

    probe_id = arena_result["probe_id"]
    failure_target = arena_result["failure_target"]
    payload = arena_result["payload"]
    expected_signal = arena_result["expected_signal"]
    expected_noise = arena_result["expected_noise"]
    correct_answer = arena_result.get("correct_answer", "")

    for model_name, response_obj in arena_result["responses"].items():
        if response_obj["status"] != "success":
            continue

        raw_response = response_obj["raw_response"]
        check_results = run_checks(
            failure_target=failure_target,
            payload=payload,
            response=raw_response,
            expected_signal=expected_signal,
            expected_noise=expected_noise,
            correct_answer=correct_answer
        )

        for check in check_results:
            finding = {
                "finding_id": generate_finding_id(),
                "probe_id": probe_id,
                "response_id": response_obj["response_id"],
                "model_name": model_name,
                "model_version": response_obj["model_version"],
                "failure_type": failure_target,
                "check_name": check["check"],
                "result": check["result"],
                "severity": check["severity"],
                "evidence": check["evidence"],
                "confidence": check["confidence"],
                "reproducibility_flag": False,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            findings.append(finding)

    return findings


if __name__ == "__main__":
    arena_result_path = os.path.join(
        os.path.dirname(__file__), "../arena/arena_result_sample.json"
    )

    with open(arena_result_path, "r") as f:
        arena_result = json.load(f)

    print("Fracture Autopsy")
    print("=" * 60)
    print(f"Probe: {arena_result['probe_id']}")
    print(f"Failure target: {arena_result['failure_target']}")
    print("=" * 60)

    findings = run_autopsy(arena_result)

    print(f"\nTotal findings: {len(findings)}\n")

    for finding in findings:
        print(f"Model: {finding['model_name'].upper()}")
        print(f"Check: {finding['check_name']}")
        print(f"Result: {finding['result']}")
        print(f"Severity: {finding['severity']}")
        print(f"Evidence: {finding['evidence']}")
        print(f"Confidence: {finding['confidence']}")
        print("-" * 40)

    output_path = os.path.join(os.path.dirname(__file__), "findings_sample.json")
    with open(output_path, "w") as f:
        json.dump(findings, f, indent=2)

    print(f"\nFindings saved to autopsy/findings_sample.json")
