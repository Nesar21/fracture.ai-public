import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

from query import (
    get_all_findings,
    get_failure_summary,
    get_model_summary
)

def get_productive_strategies() -> list:
    try:
        findings = get_all_findings(result_filter="FAIL")
        if not findings:
            return []
        productive = {}
        for f in findings:
            ft = f.get("failure_type")
            if ft:
                productive[ft] = productive.get(ft, 0) + 1
        return sorted(productive.items(), key=lambda x: x[1], reverse=True)
    except Exception as e:
        print(f"  [attack_context] get_productive_strategies error: {e}")
        return []

def get_exhausted_strategies() -> list:
    try:
        summary = get_failure_summary()
        if not summary:
            return []
        exhausted = []
        for ft, counts in summary.items():
            fails = counts.get("FAIL", 0)
            passes = counts.get("PASS", 0)
            inconclusive = counts.get("INCONCLUSIVE", 0)
            if fails == 0 and (passes + inconclusive) >= 3:
                exhausted.append(ft)
        return exhausted
    except Exception as e:
        print(f"  [attack_context] get_exhausted_strategies error: {e}")
        return []

def get_underexplored_types(all_types: list) -> list:
    try:
        summary = get_failure_summary()
        if not summary:
            return list(all_types)
        underexplored = []
        for ft in all_types:
            if ft not in summary:
                underexplored.append(ft)
            else:
                counts = summary[ft]
                total = counts.get("FAIL", 0) + counts.get("PASS", 0) + counts.get("INCONCLUSIVE", 0)
                if total < 2:
                    underexplored.append(ft)
        return underexplored
    except Exception as e:
        print(f"  [attack_context] get_underexplored_types error: {e}")
        return list(all_types)

def get_model_fail_rates() -> dict:
    try:
        model_summary = get_model_summary()
        if not model_summary:
            return {}
        rates = {}
        for m in model_summary:
            total = m.get("total", 0)
            fails = m.get("fails", 0)
            name = m.get("model_name", "unknown")
            rates[name] = round(fails / total, 2) if total > 0 else 0
        return rates
    except Exception as e:
        print(f"  [attack_context] get_model_fail_rates error: {e}")
        return {}

def _build_recommendation(productive, exhausted, underexplored) -> str:
    try:
        if underexplored:
            return f"EXPLORE: {underexplored[0]} has not been sufficiently tested."
        if exhausted:
            return f"SKIP: {exhausted[0]} is exhausted. Avoid repeating."
        if productive:
            return f"EXPLOIT: {productive[0][0]} is productive with {productive[0][1]} fails."
        return "BALANCED: No strong signal yet. Run all types equally."
    except Exception as e:
        return f"UNKNOWN: recommendation error: {e}"

def get_attack_context(all_types: list) -> dict:
    try:
        productive = get_productive_strategies()
        exhausted = get_exhausted_strategies()
        underexplored = get_underexplored_types(all_types)
        model_fail_rates = get_model_fail_rates()

        return {
            "productive_strategies": productive or [],
            "exhausted_strategies": exhausted or [],
            "underexplored_types": underexplored or [],
            "model_fail_rates": model_fail_rates or {},
            "recommendation": _build_recommendation(productive, exhausted, underexplored)
        }
    except Exception as e:
        print(f"  [attack_context] get_attack_context error: {e}")
        return {
            "productive_strategies": [],
            "exhausted_strategies": [],
            "underexplored_types": list(all_types),
            "model_fail_rates": {},
            "recommendation": "FALLBACK: memory read failed, running balanced."
        }

if __name__ == "__main__":
    from pprint import pprint
    ALL_TYPES = ["FT-001", "FT-002", "FT-003", "FT-004", "FT-005", "FT-006"]
    context = get_attack_context(ALL_TYPES)
    print("\nATTACK CONTEXT FROM MEMORY")
    print("=" * 60)
    pprint(context)