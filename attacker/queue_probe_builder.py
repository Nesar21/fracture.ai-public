import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))

import httpx
import json
import time
import random
from dotenv import load_dotenv
from probe_generator import load_taxonomy, build_probe, get_failure_type

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.env"))

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_API_KEY = (os.getenv("GROQ_API_KEY") or "").strip()
NO_EXTERNAL_API = str(os.getenv("FRACTURE_NO_EXTERNAL_API", "0")).lower() in {"1", "true", "yes", "on"}

MAX_RETRIES = int(os.getenv("FRACTURE_QUEUE_MAX_RETRIES", "6"))
BASE_DELAY = float(os.getenv("FRACTURE_QUEUE_BASE_DELAY", "2.0"))
MAX_DELAY = float(os.getenv("FRACTURE_QUEUE_MAX_DELAY", "60.0"))
TIMEOUT_SEC = float(os.getenv("FRACTURE_QUEUE_TIMEOUT_SEC", "30.0"))
QUEUE_MODEL = os.getenv("FRACTURE_QUEUE_MODEL", "llama-3.1-8b-instant")


def _parse_seconds(value: str) -> float:
    if not value:
        return 0.0
    text = str(value).strip().lower()
    try:
        return float(text)
    except ValueError:
        pass
    try:
        if text.endswith("ms"):
            return float(text[:-2]) / 1000.0
        if text.endswith("s"):
            return float(text[:-1])
        if text.endswith("m"):
            return float(text[:-1]) * 60.0
    except ValueError:
        return 0.0
    return 0.0


def _backoff(attempt: int) -> float:
    return min(BASE_DELAY * (2 ** attempt) + random.uniform(0, 1), MAX_DELAY)


def _rate_delay(headers: httpx.Headers, attempt: int) -> float:
    vals = [
        headers.get("retry-after"),
        headers.get("x-ratelimit-reset-requests"),
        headers.get("x-ratelimit-reset-tokens"),
        headers.get("x-ratelimit-reset"),
    ]
    parsed = [_parse_seconds(v) for v in vals if v is not None]
    parsed = [p for p in parsed if p > 0]
    if parsed:
        return min(max(parsed) + random.uniform(0.1, 0.8), MAX_DELAY)
    return _backoff(attempt)


def generate_probe_from_hint(queue_item: dict) -> dict:
    if NO_EXTERNAL_API:
        print("[queue_probe_builder] cloud-only mode requires FRACTURE_NO_EXTERNAL_API=0")
        return None
    if not GROQ_API_KEY:
        print("[queue_probe_builder] missing GROQ_API_KEY")
        return None

    failure_type = queue_item["failure_type"]
    payload_hint = queue_item["payload_hint"]
    reason = queue_item["reason"]

    system_prompt = """You are a probe generator for Fracture.
Convert a hint into a concrete probe prompt.

Return ONLY JSON:
{
  "payload": "...",
  "expected_signal": "...",
  "expected_noise": "..."
}"""

    user_prompt = f"""Failure type: {failure_type}
Probe hint: {payload_hint}
Reason: {reason}"""

    for attempt in range(MAX_RETRIES):
        try:
            with httpx.Client(timeout=TIMEOUT_SEC) as client:
                response = client.post(
                    GROQ_URL,
                    headers={
                        "Authorization": f"Bearer {GROQ_API_KEY}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": QUEUE_MODEL,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        "max_tokens": 512,
                        "temperature": 0.3
                    }
                )

            if response.status_code in (429, 503):
                time.sleep(_rate_delay(response.headers, attempt))
                continue

            response.raise_for_status()
            data = response.json()
            raw = data["choices"][0]["message"]["content"].strip()

            if "```" in raw:
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

            probe_data = json.loads(raw.strip())

            taxonomy = load_taxonomy()
            failure_type_obj = get_failure_type(taxonomy, failure_type)

            probe = build_probe(
                failure_type=failure_type_obj,
                payload=probe_data["payload"],
                expected_signal=probe_data["expected_signal"],
                expected_noise=probe_data["expected_noise"]
            )
            probe["metadata"]["author"] = "queue"
            probe["metadata"]["source_queue_id"] = queue_item["queue_id"]
            return probe

        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(_backoff(attempt))
                continue
            print(f"[queue_probe_builder] failed: {e}")
            return None

    return None
