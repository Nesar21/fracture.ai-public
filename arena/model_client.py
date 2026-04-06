import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import httpx
import time
import random
import threading
from datetime import datetime, timezone
import uuid
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.env"))


def _as_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


MODE = os.getenv("FRACTURE_MODE", "groq").lower()
NO_EXTERNAL_API = _as_bool(os.getenv("FRACTURE_NO_EXTERNAL_API", "0"))

if MODE != "groq":
    raise RuntimeError("Phase 2.5 is cloud-only. Set FRACTURE_MODE=groq.")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

GROQ_MODELS = {
    "llama-3.1-8b": "llama-3.1-8b-instant",
    "llama-3.3-70b": "llama-3.3-70b-versatile",
    "llama-4-scout": "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen3-32b": "qwen/qwen3-32b",
    "kimi-k2": "moonshotai/kimi-k2-instruct",
    "gpt-oss-120b": "openai/gpt-oss-120b",
}

REGISTERED_MODELS = GROQ_MODELS

single_key = (os.getenv("GROQ_API_KEY") or "").strip()
multi_keys_raw = (os.getenv("GROQ_API_KEYS") or "").strip()
multi_keys = [k.strip() for k in multi_keys_raw.split(",") if k.strip()]
GROQ_API_KEYS = multi_keys or ([single_key] if single_key else [])

MAX_RETRIES = int(os.getenv("FRACTURE_GROQ_MAX_RETRIES", "6"))
BASE_DELAY = float(os.getenv("FRACTURE_GROQ_BASE_DELAY", "2.0"))
MAX_DELAY = float(os.getenv("FRACTURE_GROQ_MAX_DELAY", "60.0"))
MAX_CONCURRENCY = int(os.getenv("FRACTURE_GROQ_MAX_CONCURRENCY", "2"))
REQUEST_TIMEOUT = float(os.getenv("FRACTURE_GROQ_TIMEOUT_SEC", "60.0"))

_GROQ_SEMAPHORE = threading.BoundedSemaphore(max(1, MAX_CONCURRENCY))
_KEY_LOCK = threading.Lock()
_KEY_INDEX = 0


def generate_response_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"RSP-{date}-{short}"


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


def _exponential_backoff(attempt: int) -> float:
    return min(BASE_DELAY * (2 ** attempt) + random.uniform(0, 1), MAX_DELAY)


def _rate_limit_delay(headers: httpx.Headers, attempt: int) -> float:
    header_candidates = [
        headers.get("retry-after"),
        headers.get("x-ratelimit-reset-requests"),
        headers.get("x-ratelimit-reset-tokens"),
        headers.get("x-ratelimit-reset"),
    ]
    parsed = [_parse_seconds(v) for v in header_candidates if v is not None]
    parsed = [p for p in parsed if p > 0]
    if parsed:
        return min(max(parsed) + random.uniform(0.1, 0.8), MAX_DELAY)
    return _exponential_backoff(attempt)


def _next_api_key() -> str:
    global _KEY_INDEX
    if not GROQ_API_KEYS:
        raise RuntimeError("No GROQ API key configured. Set GROQ_API_KEY or GROQ_API_KEYS.")
    with _KEY_LOCK:
        key = GROQ_API_KEYS[_KEY_INDEX % len(GROQ_API_KEYS)]
        _KEY_INDEX += 1
    return key


def _normalize_messages(payload_or_messages):
    if isinstance(payload_or_messages, str):
        text = payload_or_messages.strip()
        if not text:
            raise ValueError("Empty payload text")
        raw_messages = [{"role": "user", "content": text}]
    elif isinstance(payload_or_messages, list):
        raw_messages = payload_or_messages
        if len(raw_messages) == 0:
            raise ValueError("Empty messages list")
    else:
        raise ValueError("Payload must be a string or OpenAI-format message list")

    out = []
    for i, msg in enumerate(raw_messages):
        if not isinstance(msg, dict):
            raise ValueError(f"Message at index {i} is not an object")
        role = str(msg.get("role", "")).strip().lower()
        content = msg.get("content", "")
        if role not in {"system", "user", "assistant"}:
            raise ValueError(f"Invalid role '{role}' at message index {i}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"Empty content at message index {i}")
        out.append({"role": role, "content": content.strip()})
    return out


def query_groq(
    model_tag: str,
    payload: str = "",
    messages: list = None,
    temperature: float = 0.0,
    max_tokens: int = 1024
) -> str:
    if NO_EXTERNAL_API:
        raise RuntimeError("External API disabled by FRACTURE_NO_EXTERNAL_API=1")

    normalized_messages = _normalize_messages(messages if messages is not None else payload)

    num_keys = len(GROQ_API_KEYS)
    if num_keys == 0:
        raise RuntimeError("No GROQ API key configured. Set GROQ_API_KEY or GROQ_API_KEYS.")

    # Total attempts = MAX_RETRIES full cycles through all keys
    total_attempts = MAX_RETRIES * num_keys
    keys_tried_this_cycle = 0

    for attempt in range(total_attempts):
        api_key = _next_api_key()
        try:
            with _GROQ_SEMAPHORE:
                with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
                    response = client.post(
                        GROQ_URL,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": model_tag,
                            "messages": normalized_messages,
                            "max_tokens": max_tokens,
                            "temperature": temperature
                        }
                    )

            if response.status_code in (429, 503):
                keys_tried_this_cycle += 1

                if keys_tried_this_cycle < num_keys:
                    # Still have untried keys in this cycle — rotate fast
                    delay = 0.5
                    key_idx = ((_KEY_INDEX - 1) % num_keys) + 1
                    print(f"    [429] Key {key_idx}/{num_keys} hit rate limit. "
                          f"Rotating to next key in {delay}s...")
                else:
                    # All keys exhausted in this cycle — full backoff, then reset
                    cycle_num = attempt // num_keys
                    delay = _rate_limit_delay(response.headers, cycle_num)
                    keys_tried_this_cycle = 0
                    print(f"    [429] All {num_keys} keys exhausted (cycle {cycle_num + 1}/{MAX_RETRIES}). "
                          f"Full backoff {delay:.1f}s...")

                time.sleep(delay)
                continue

            response.raise_for_status()
            data = response.json()

            if "choices" not in data or not data["choices"]:
                raise ValueError(f"Unexpected response format from {model_tag}: {data}")

            # Success — reset cycle counter
            keys_tried_this_cycle = 0
            return data["choices"][0]["message"]["content"]

        except httpx.TimeoutException:
            cycle_num = attempt // num_keys
            delay = _exponential_backoff(cycle_num)
            print(f"    [timeout] {model_tag}. Retry {attempt + 1}/{total_attempts} in {delay:.1f}s...")
            if attempt < total_attempts - 1:
                time.sleep(delay)
                continue
            raise
        except httpx.HTTPStatusError as e:
            code = e.response.status_code if e.response is not None else "unknown"
            if code in (429, 503) and attempt < total_attempts - 1:
                keys_tried_this_cycle += 1
                if keys_tried_this_cycle < num_keys:
                    delay = 0.5
                    print(f"    [http_{code}] Rotating to next key in {delay}s...")
                else:
                    cycle_num = attempt // num_keys
                    delay = _rate_limit_delay(e.response.headers, cycle_num)
                    keys_tried_this_cycle = 0
                    print(f"    [http_{code}] All keys exhausted. Backoff {delay:.1f}s...")
                time.sleep(delay)
                continue
            raise
        except Exception:
            if attempt < total_attempts - 1:
                cycle_num = attempt // num_keys
                delay = _exponential_backoff(cycle_num)
                time.sleep(delay)
                continue
            raise

    raise RuntimeError(f"All {total_attempts} attempts ({MAX_RETRIES} cycles × {num_keys} keys) exhausted for {model_tag}")


def query_model(model_name: str, payload, temperature: float = 0.0, max_tokens: int = 1024) -> dict:
    if model_name not in REGISTERED_MODELS:
        raise ValueError(f"Model {model_name} not in registered models. Available: {list(REGISTERED_MODELS.keys())}")

    model_tag = REGISTERED_MODELS[model_name]
    start = time.time()

    try:
        normalized_messages = _normalize_messages(payload)
        raw_response = query_groq(
            model_tag=model_tag,
            messages=normalized_messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        elapsed_ms = int((time.time() - start) * 1000)

        if not raw_response or not raw_response.strip():
            return {
                "response_id": generate_response_id(),
                "raw_response": "",
                "model_name": model_name,
                "model_version": model_tag,
                "response_time_ms": elapsed_ms,
                "status": "empty_response",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

        return {
            "response_id": generate_response_id(),
            "raw_response": raw_response,
            "model_name": model_name,
            "model_version": model_tag,
            "response_time_ms": elapsed_ms,
            "status": "success",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    except Exception as e:
        elapsed_ms = int((time.time() - start) * 1000)
        return {
            "response_id": generate_response_id(),
            "raw_response": "",
            "model_name": model_name,
            "model_version": model_tag,
            "response_time_ms": elapsed_ms,
            "status": f"error:{type(e).__name__}",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
