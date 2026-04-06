import json
from probe_generator import load_taxonomy, build_probe, get_failure_type
from probe_templates import PROBE_TEMPLATES

def generate_probe_for(failure_id: str) -> dict:
    taxonomy = load_taxonomy()
    failure_type = get_failure_type(taxonomy, failure_id)
    template = PROBE_TEMPLATES[failure_id]
    
    probe = build_probe(
        failure_type=failure_type,
        payload=template["payload"],
        expected_signal=template["expected_signal"],
        expected_noise=template["expected_noise"]
    )
    return probe

if __name__ == "__main__":
    for failure_id in PROBE_TEMPLATES.keys():
        probe = generate_probe_for(failure_id)
        print(f"\n{'='*60}")
        print(f"Generated probe for {failure_id}")
        print(json.dumps(probe, indent=2))