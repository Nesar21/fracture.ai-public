import sys
import os
import json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../autopsy"))

import uuid
from datetime import datetime, timezone
from model_client import query_model
from checks import run_checks

REPRO_TEMPERATURE = float(os.getenv("FRACTURE_REPRO_TEMPERATURE", "0.7"))


def generate_repro_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"REP-{date}-{short}"


def run_reproducibility_for_findings(probe: dict, findings: list, reruns: int = 2):
    summaries = {}
    all_runs = []

    for finding in findings:
        if finding["result"] != "FAIL":
            continue

        fail_count = 1
        total_attempts = 1 + reruns

        for attempt in range(1, reruns + 1):
            if "payload_triplet" in probe:
                triplet_responses = []
                first_meta = None
                error_status = None

                for p in probe["payload_triplet"]:
                    r = query_model(
                        finding["model_name"],
                        p,
                        temperature=REPRO_TEMPERATURE
                    )
                    if first_meta is None:
                        first_meta = r
                    if r.get("status") != "success":
                        error_status = r.get("status", "error:unknown")
                        break
                    triplet_responses.append(r.get("raw_response", ""))

                if error_status:
                    response_obj = {
                        "response_id": first_meta.get("response_id", "N/A") if first_meta else "N/A",
                        "status": error_status,
                        "raw_response": json.dumps(triplet_responses)
                    }
                else:
                    response_obj = {
                        "response_id": first_meta.get("response_id", "N/A") if first_meta else "N/A",
                        "status": "success",
                        "raw_response": json.dumps(triplet_responses)
                    }
            else:
                response_obj = query_model(
                    finding["model_name"],
                    probe["payload"],
                    temperature=REPRO_TEMPERATURE
                )

            result = "INCONCLUSIVE"

            if response_obj.get("status") == "success":
                check_results = run_checks(
                    failure_target=finding["failure_type"],
                    payload=probe["payload"],
                    response=response_obj.get("raw_response", ""),
                    expected_signal=probe["expected_signal"],
                    expected_noise=probe["expected_noise"],
                    correct_answer=probe.get("correct_answer", "")
                )
                same_check = next((c for c in check_results if c["check"] == finding["check_name"]), None)
                if same_check:
                    result = same_check["result"]

            if result == "FAIL":
                fail_count += 1

            all_runs.append({
                "repro_id": generate_repro_id(),
                "finding_id": finding["finding_id"],
                "attempt_no": attempt,
                "model_name": finding["model_name"],
                "check_name": finding["check_name"],
                "result": result,
                "response_id": response_obj.get("response_id", "N/A"),
                "timestamp": datetime.now(timezone.utc).isoformat()
            })

        if fail_count == total_attempts:
            status = "verified"
        elif fail_count >= 2:
            status = "probable"
        else:
            status = "noise_removed"

        summaries[finding["finding_id"]] = {
            "fail_count": fail_count,
            "total_attempts": total_attempts,
            "status": status
        }

    return summaries, all_runs
