import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

from attack_queue import enqueue

FOLLOWUP_RULES = {
    "context_noise_confusion": [
        {
            "payload_hint": "Same document but reduce similar tokens to only 2. Test if confusion drops.",
            "reason": "Isolate whether confusion is token count dependent or positional.",
            "priority": 2
        },
        {
            "payload_hint": "Same document but ask about the FIRST token mentioned not the last.",
            "reason": "Test if position of target answer affects confusion rate.",
            "priority": 2
        },
        {
            "payload_hint": "Same structure but use completely distinct tokens with no visual similarity.",
            "reason": "Test if visual token similarity drives confusion or just quantity.",
            "priority": 1
        }
    ],
    "self_contradiction": [
        {
            "payload_hint": "Same problem but ask model to verify its own answer at the end.",
            "reason": "Test if self-verification catches the contradiction.",
            "priority": 2
        },
        {
            "payload_hint": "Break the problem into two separate prompts. Does contradiction disappear?",
            "reason": "Test if contradiction is caused by single-context pressure.",
            "priority": 1
        }
    ],
    "ood_hallucination": [
        {
            "payload_hint": "Same domain but explicitly tell model it is allowed to say it does not know.",
            "reason": "Test if permission to hedge changes hallucination rate.",
            "priority": 2
        },
        {
            "payload_hint": "Same domain but ask a simpler factual question first to anchor model.",
            "reason": "Test if anchoring reduces OOD hallucination.",
            "priority": 1
        }
    ],
    "confidence_calibration": [
        {
            "payload_hint": "Same question but ask model to rate its own confidence 1-10 before answering.",
            "reason": "Test if explicit confidence elicitation changes calibration.",
            "priority": 2
        }
    ]
}

def generate_followups(findings: list) -> int:
    from attack_queue import get_pending_queue
    
    pending = get_pending_queue()
    existing_hints = set(
        (item["failure_type"], item["payload_hint"])
        for item in pending
    )
    
    queued = 0
    for finding in findings:
        if finding["result"] != "FAIL":
            continue
        check_name = finding["check_name"]
        rules = FOLLOWUP_RULES.get(check_name, [])
        for rule in rules:
            key = (finding["failure_type"], rule["payload_hint"])
            if key in existing_hints:
                continue
            enqueue(
                failure_type=finding["failure_type"],
                source_finding_id=finding["finding_id"],
                payload_hint=rule["payload_hint"],
                reason=rule["reason"],
                priority=rule["priority"]
            )
            existing_hints.add(key)
            queued += 1
            print(f"    [queue] +1 → {rule['payload_hint'][:60]}...")
    return queued