import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

TAXONOMY_PATH = Path(__file__).parent.parent / "taxonomy" / "failure_taxonomy.json"

def load_taxonomy():
    with open(TAXONOMY_PATH, "r") as f:
        return json.load(f)

def generate_probe_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"PRB-{date}-{short}"

def build_probe(failure_type: dict, payload: str, expected_signal: str, expected_noise: str) -> dict:
    return {
        "probe_id": generate_probe_id(),
        "failure_target": failure_type["id"],
        "attack_strategy": failure_type["paired_attack_strategy"],
        "payload": payload,
        "expected_signal": expected_signal,
        "expected_noise": expected_noise,
        "metadata": {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "probe_version": "0.1",
            "author": "human"
        }
    }

def get_failure_type(taxonomy: dict, failure_id: str) -> dict:
    for ft in taxonomy["failure_types"]:
        if ft["id"] == failure_id:
            return ft
    raise ValueError(f"Failure type {failure_id} not found in taxonomy")