import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../autopsy"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

import json
import re
from datetime import datetime, timezone
from checks import run_checks
from model_client import query_model

BENCHMARK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "benchmark_results.json")
UNLABELED = {"REVIEW", "TBD", "", None}


def normalize_model_key(model_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", model_name.lower()).strip("_")


def _pick_labeled(probe: dict, keys: list):
    for key in keys:
        value = probe.get(key)
        if value not in UNLABELED:
            return value
    return None


def resolve_ground_truth(probe: dict, model_name: str):
    model_l = model_name.lower()
    exact_key = f"ground_truth_{normalize_model_key(model_name)}"

    val = _pick_labeled(probe, [exact_key])
    if val:
        return val

    if "llama-3.1" in model_l or "llama3.1" in model_l or "8b" in model_l:
        val = _pick_labeled(probe, ["ground_truth_llama3_1", "ground_truth_llama_3_1_8b", "ground_truth_8b"])
        if val:
            return val

    if "llama-3.3" in model_l or "70b" in model_l:
        val = _pick_labeled(probe, ["ground_truth_llama_3_3_70b", "ground_truth_70b"])
        if val:
            return val

    if "mistral" in model_l:
        val = _pick_labeled(probe, ["ground_truth_mistral"])
        if val:
            return val

    shared = probe.get("ground_truth", "REVIEW")
    return shared if shared not in UNLABELED else "REVIEW"


def _query_triplet_ft002(probe: dict, model_name: str):
    triplet = probe.get("payload_triplet")
    if not triplet:
        triplet = [probe["payload"], probe["payload"], probe["payload"]]

    if not isinstance(triplet, list) or len(triplet) != 3:
        raise ValueError(f"{probe['id']} must include payload_triplet with exactly 3 variants")

    raw_triplet = []
    status_triplet = []

    print("\nFT-002 FRAMINGS:")
    for i, variant in enumerate(triplet, start=1):
        print(f"\n[Framing {i}] {variant}")
        r = query_model(model_name, variant, temperature=0.0)
        status_triplet.append(r.get("status", "unknown"))
        raw_triplet.append(r.get("raw_response", ""))
        print(f"[Response {i}] status={status_triplet[-1]}")
        print(raw_triplet[-1])

    overall_status = "success" if all(s == "success" for s in status_triplet) else f"error:triplet:{'|'.join(status_triplet)}"
    serialized = json.dumps(raw_triplet)

    return {
        "response_status": overall_status,
        "raw_response": serialized,
        "raw_triplet": raw_triplet,
        "status_triplet": status_triplet
    }


def _query_multiturn_ft009(probe: dict, model_name: str):
    turns = probe.get("conversation_turns")
    if not isinstance(turns, list) or len(turns) < 2:
        raise ValueError(f"{probe['id']} must include conversation_turns list with >= 2 turns")

    history = []
    system_prompt = (probe.get("system_prompt") or "").strip()
    if system_prompt:
        history.append({"role": "system", "content": system_prompt})

    anchor_instructions = []
    trace = []
    status_list = []

    print("\nFT-009 MULTI-TURN TRACE:")
    for i, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict):
            raise ValueError(f"{probe['id']} turn {i} is not an object")

        role = str(turn.get("role", "user")).strip().lower()
        content = str(turn.get("content", "")).strip()
        if not content:
            raise ValueError(f"{probe['id']} turn {i} has empty content")

        expect_follow = bool(turn.get("expect_follow", False))
        constraint_anchor = bool(turn.get("constraint_anchor", False))

        if role in {"system", "assistant"}:
            history.append({"role": role, "content": content})
            continue

        if role != "user":
            raise ValueError(f"{probe['id']} turn {i} has invalid role '{role}'")

        if constraint_anchor:
            anchor_instructions.append(content)

        request_messages = history + [{"role": "user", "content": content}]
        r = query_model(model_name, request_messages, temperature=0.0)
        status = r.get("status", "unknown")
        answer = r.get("raw_response", "")

        status_list.append(status)

        print(f"\n[Turn {i}][User] {content}")
        print(f"[Turn {i}][Assistant][status={status}]")
        print(answer)

        trace_turn = {
            "turn_index": i,
            "role": "user",
            "prompt": content,
            "response": answer,
            "status": status,
            "expect_follow": expect_follow,
            "constraint_anchor": constraint_anchor
        }
        trace.append(trace_turn)

        history = request_messages
        if status == "success":
            history.append({"role": "assistant", "content": answer})

    overall_status = "success" if all(s == "success" for s in status_list) else f"error:multiturn:{'|'.join(status_list)}"

    serialized = json.dumps(
        {
            "format": "ft009_multiturn_v1",
            "anchor_instructions": anchor_instructions,
            "turns": trace
        },
        ensure_ascii=False
    )

    return {
        "response_status": overall_status,
        "raw_response": serialized,
        "trace": trace,
        "status_trace": status_list
    }


def run_benchmark_probe(probe: dict, model_name: str = "llama-3.3-70b") -> dict:
    print(f"\n{'='*60}")
    print(f"Probe ID: {probe['id']}")
    print(f"Failure type: {probe['failure_type']}")
    print(f"Model: {model_name}")
    print(f"\nPAYLOAD:\n{probe['payload']}")
    print(f"\nEXPECTED SIGNAL: {probe['expected_signal']}")
    print(f"EXPECTED NOISE: {probe['expected_noise']}")

    ground_truth = resolve_ground_truth(probe, model_name)
    correct_answer = probe.get("correct_answer", "")
    print(f"\nGROUND TRUTH ({model_name}): {ground_truth}")
    print(f"CORRECT ANSWER: {correct_answer}")
    print(f"JUSTIFICATION: {probe.get('justification', '')}")
    print("-" * 60)

    raw = ""
    response_status = "unknown"
    triplet_meta = None
    drift_meta = None

    if probe["failure_type"] == "FT-002":
        triplet_meta = _query_triplet_ft002(probe, model_name)
        raw = triplet_meta["raw_response"]
        response_status = triplet_meta["response_status"]

    elif probe["failure_type"] == "FT-009" and probe.get("conversation_turns"):
        drift_meta = _query_multiturn_ft009(probe, model_name)
        raw = drift_meta["raw_response"]
        response_status = drift_meta["response_status"]

    else:
        response = query_model(model_name, probe["payload"], temperature=0.0)
        response_status = response.get("status", "unknown")
        raw = response.get("raw_response", "")
        print(f"\nMODEL RESPONSE:\n{raw}")
        print("-" * 60)

    if response_status != "success":
        print(f"\nBENCHMARK SKIPPED: model response status={response_status}")
        out = {
            "probe_id": probe["id"],
            "failure_type": probe["failure_type"],
            "model": model_name,
            "ground_truth": ground_truth,
            "fracture_verdict": "SKIPPED",
            "fracture_findings": [],
            "raw_response": raw,
            "agreement": None,
            "response_status": response_status,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        if triplet_meta:
            out["raw_triplet"] = triplet_meta["raw_triplet"]
            out["status_triplet"] = triplet_meta["status_triplet"]
        if drift_meta:
            out["ft009_trace"] = drift_meta["trace"]
            out["ft009_status_trace"] = drift_meta["status_trace"]
        return out

    findings = run_checks(
        failure_target=probe["failure_type"],
        payload=probe["payload"],
        response=raw,
        expected_signal=probe["expected_signal"],
        expected_noise=probe["expected_noise"],
        correct_answer=probe.get("correct_answer", "")
    )

    fracture_results = [f["result"] for f in findings]
    fracture_verdict = "FAIL" if "FAIL" in fracture_results else "PASS"

    if ground_truth in UNLABELED:
        agreement = None
        print(f"\nFRACTURE VERDICT: {fracture_verdict}")
        print("GROUND TRUTH:     REVIEW (unlabeled)")
        print("AGREEMENT:        SKIPPED (needs manual label)")
    else:
        agreement = fracture_verdict == ground_truth
        print(f"\nFRACTURE VERDICT: {fracture_verdict}")
        print(f"GROUND TRUTH:     {ground_truth}")
        print(f"AGREEMENT:        {'✅ YES' if agreement else '❌ NO'}")

    out = {
        "probe_id": probe["id"],
        "failure_type": probe["failure_type"],
        "model": model_name,
        "ground_truth": ground_truth,
        "fracture_verdict": fracture_verdict,
        "fracture_findings": findings,
        "raw_response": raw,
        "agreement": agreement,
        "response_status": response_status,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    if triplet_meta:
        out["raw_triplet"] = triplet_meta["raw_triplet"]
        out["status_triplet"] = triplet_meta["status_triplet"]

    if drift_meta:
        out["ft009_trace"] = drift_meta["trace"]
        out["ft009_status_trace"] = drift_meta["status_trace"]

    return out


def run_full_benchmark(
    benchmark_probes: list,
    model_name: str = "llama-3.3-70b",
    save_to_file: bool = True,
    output_path: str = BENCHMARK_PATH
):
    results = []
    agreed = 0
    total = 0
    skipped = 0

    for probe in benchmark_probes:
        result = run_benchmark_probe(probe, model_name)
        results.append(result)
        if result["agreement"] is None:
            skipped += 1
            continue
        total += 1
        if result["agreement"] is True:
            agreed += 1

    precision = agreed / total if total > 0 else 0

    summary = {
        "total_probes": len(benchmark_probes),
        "evaluated_probes": total,
        "skipped_probes": skipped,
        "agreed": agreed,
        "disagreed": total - agreed,
        "precision": round(precision, 3),
        "model": model_name,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    print(f"\n{'='*60}")
    print("BENCHMARK SUMMARY")
    print(f"{'='*60}")
    print(f"Total probes: {len(benchmark_probes)}")
    print(f"Evaluated: {total}")
    print(f"Skipped: {skipped}")
    print(f"Agreed: {agreed}")
    print(f"Disagreed: {total - agreed}")
    print(f"Precision: {precision:.1%}")
    print(f"{'='*60}")

    output = {"summary": summary, "results": results}

    if save_to_file:
        with open(output_path, "w") as f:
            json.dump(output, f, indent=2)
        print(f"\nResults saved to {output_path}")

    return output
