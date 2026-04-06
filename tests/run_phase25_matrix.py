import json
import os
from datetime import datetime, timezone
from run_benchmark import load_probes
from benchmark import run_full_benchmark

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_PATH = os.path.join(BASE_DIR, "benchmark_history.jsonl")
MATRIX_RESULTS_PATH = os.path.join(BASE_DIR, "benchmark_results.json")
FAILURE_TYPES = ["FT-001", "FT-002", "FT-003", "FT-004", "FT-005", "FT-006", "FT-007", "FT-008", "FT-009", "FT-010", "FT-011", "FT-012"]


def resolve_models():
    mode = os.getenv("FRACTURE_MODE", "groq").lower()
    if mode != "groq":
        raise RuntimeError("Phase 2.5 matrix is cloud-only. Set FRACTURE_MODE=groq.")

    custom = (os.getenv("FRACTURE_MODELS") or "").strip()
    if custom:
        models = [m.strip() for m in custom.split(",") if m.strip()]
        if models:
            return models

    return ["llama-3.3-70b", "llama-3.1-8b"]


def append_history(record: dict):
    with open(HISTORY_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")


def main():
    mode = os.getenv("FRACTURE_MODE", "groq").lower()
    models = resolve_models()
    started_at = datetime.now(timezone.utc).isoformat()
    run_id = f"BM-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    print(f"Mode={mode} models={models} run_id={run_id}")

    matrix = {
        "run_id": run_id,
        "mode": mode,
        "models": models,
        "failure_types": FAILURE_TYPES,
        "started_at": started_at,
        "completed_at": None,
        "entries": [],
        "overall": {
            "evaluated_probes": 0,
            "skipped_probes": 0,
            "agreed": 0,
            "disagreed": 0,
            "precision": 0.0
        },
        "per_model": {}
    }

    model_acc = {m: {"evaluated": 0, "skipped": 0, "agreed": 0, "disagreed": 0} for m in models}

    for model in models:
        for ft in FAILURE_TYPES:
            probes = load_probes(ft)
            if not probes:
                continue

            output = run_full_benchmark(
                probes,
                model,
                save_to_file=False
            )

            record = {
                "run_id": run_id,
                "model": model,
                "failure_type": ft,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "summary": output["summary"],
                "results": output["results"]
            }
            append_history(record)
            matrix["entries"].append(record)

            s = output["summary"]
            model_acc[model]["evaluated"] += s["evaluated_probes"]
            model_acc[model]["skipped"] += s["skipped_probes"]
            model_acc[model]["agreed"] += s["agreed"]
            model_acc[model]["disagreed"] += s["disagreed"]

            print(f"[history] appended {model} {ft}")

    total_eval = 0
    total_skip = 0
    total_agreed = 0
    total_disagreed = 0

    for model, acc in model_acc.items():
        evaluated = acc["evaluated"]
        precision = (acc["agreed"] / evaluated) if evaluated else 0.0
        matrix["per_model"][model] = {
            "evaluated_probes": evaluated,
            "skipped_probes": acc["skipped"],
            "agreed": acc["agreed"],
            "disagreed": acc["disagreed"],
            "precision": round(precision, 3)
        }
        total_eval += evaluated
        total_skip += acc["skipped"]
        total_agreed += acc["agreed"]
        total_disagreed += acc["disagreed"]

    overall_precision = (total_agreed / total_eval) if total_eval else 0.0
    matrix["overall"] = {
        "evaluated_probes": total_eval,
        "skipped_probes": total_skip,
        "agreed": total_agreed,
        "disagreed": total_disagreed,
        "precision": round(overall_precision, 3)
    }
    matrix["completed_at"] = datetime.now(timezone.utc).isoformat()

    with open(MATRIX_RESULTS_PATH, "w") as f:
        json.dump(matrix, f, indent=2)

    print(f"Saved full matrix results to {MATRIX_RESULTS_PATH}")
    print(f"Completed matrix run_id={run_id}")


if __name__ == "__main__":
    main()
