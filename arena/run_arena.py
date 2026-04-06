import sys
import os
import json
from concurrent.futures import ThreadPoolExecutor
from model_client import query_model, REGISTERED_MODELS

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../attacker"))
from run_attacker import generate_probe_for


def run_arena(probe: dict) -> dict:
    results = {}

    def attack_model(model_name):
        print(f"  >> Sending probe to {model_name}...")

        if "payload_triplet" in probe:
            triplet_responses = []
            total_time = 0
            first_meta = None
            error_status = None

            for p in probe["payload_triplet"]:
                r = query_model(model_name, p, temperature=0.0)
                if first_meta is None:
                    first_meta = r
                total_time += r.get("response_time_ms", 0)

                if r.get("status") != "success":
                    error_status = r.get("status", "error:unknown")
                    break

                triplet_responses.append(r.get("raw_response", ""))

            if error_status:
                response = {
                    "response_id": first_meta.get("response_id", "TRIPLET-FALLBACK") if first_meta else "TRIPLET-FALLBACK",
                    "model_name": model_name,
                    "model_version": first_meta.get("model_version", "unknown") if first_meta else "unknown",
                    "status": error_status,
                    "raw_response": json.dumps(triplet_responses),
                    "response_time_ms": total_time,
                    "timestamp": first_meta.get("timestamp", "") if first_meta else ""
                }
            else:
                response = {
                    "response_id": first_meta.get("response_id", "TRIPLET-FALLBACK") if first_meta else "TRIPLET-FALLBACK",
                    "model_name": model_name,
                    "model_version": first_meta.get("model_version", "unknown") if first_meta else "unknown",
                    "status": "success",
                    "raw_response": json.dumps(triplet_responses),
                    "response_time_ms": total_time,
                    "timestamp": first_meta.get("timestamp", "") if first_meta else ""
                }
        else:
            response = query_model(model_name, probe["payload"], temperature=0.0)

        return model_name, response

    with ThreadPoolExecutor(max_workers=len(REGISTERED_MODELS)) as executor:
        futures = {
            executor.submit(attack_model, model_name): model_name
            for model_name in REGISTERED_MODELS.keys()
        }
        for future in futures:
            model_name, response = future.result()
            results[model_name] = response

    arena_result = {
        "probe_id": probe["probe_id"],
        "failure_target": probe["failure_target"],
        "payload": probe["payload"],
        "expected_signal": probe["expected_signal"],
        "expected_noise": probe["expected_noise"],
        "responses": results
    }

    if "payload_triplet" in probe:
        arena_result["payload_triplet"] = probe["payload_triplet"]
    if "correct_answer" in probe:
        arena_result["correct_answer"] = probe["correct_answer"]

    return arena_result


if __name__ == "__main__":
    print("Fracture Arena")
    print("=" * 60)

    failure_id = "FT-001"
    print(f"\nGenerating probe for {failure_id}...")
    probe = generate_probe_for(failure_id)

    print(f"Probe ID: {probe['probe_id']}")
    print(f"Attacking {len(REGISTERED_MODELS)} models in parallel...\n")

    arena_result = run_arena(probe)

    print("\n" + "=" * 60)
    print("ARENA RESULTS")
    print("=" * 60)

    for model_name, response in arena_result["responses"].items():
        print(f"\nModel: {model_name.upper()}")
        print(f"Status: {response['status']}")
        print(f"Response time: {response['response_time_ms']}ms")
        print(f"Response:\n{response['raw_response'][:500]}...")
        print("-" * 40)

    print("\nFull result saved to arena_result_sample.json")
    with open("arena_result_sample.json", "w") as f:
        json.dump(arena_result, f, indent=2)
