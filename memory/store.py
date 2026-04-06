import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime, timezone
from database import get_connection


def store_probe(probe: dict):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO probes (
                probe_id, failure_target, attack_strategy,
                payload, expected_signal, expected_noise,
                probe_version, author, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            probe["probe_id"],
            probe["failure_target"],
            probe["attack_strategy"],
            probe["payload"],
            probe["expected_signal"],
            probe["expected_noise"],
            probe["metadata"]["probe_version"],
            probe["metadata"]["author"],
            probe["metadata"]["created_at"]
        ))
        conn.commit()
    finally:
        conn.close()


def store_response(probe_id: str, response: dict):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO responses (
                response_id, probe_id, model_name, model_version,
                raw_response, response_time_ms, status, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            response["response_id"],
            probe_id,
            response["model_name"],
            response["model_version"],
            response["raw_response"],
            response["response_time_ms"],
            response["status"],
            response["timestamp"]
        ))
        conn.commit()
    finally:
        conn.close()


def store_finding(finding: dict):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO findings (
                finding_id, probe_id, response_id, model_name,
                model_version, failure_type, check_name, result,
                severity, evidence, confidence,
                reproducibility_flag, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            finding["finding_id"],
            finding["probe_id"],
            finding["response_id"],
            finding["model_name"],
            finding["model_version"],
            finding["failure_type"],
            finding["check_name"],
            finding["result"],
            finding["severity"],
            finding["evidence"],
            finding["confidence"],
            1 if finding["reproducibility_flag"] else 0,
            finding["timestamp"]
        ))
        conn.commit()
    finally:
        conn.close()


def store_arena_result(probe: dict, arena_result: dict):
    store_probe(probe)
    for _, response in arena_result["responses"].items():
        store_response(probe["probe_id"], response)


def store_findings(findings: list):
    for finding in findings:
        store_finding(finding)


def store_reproducibility_runs(runs: list):
    if not runs:
        return
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.executemany("""
            INSERT OR REPLACE INTO reproducibility_runs (
                repro_id, finding_id, attempt_no, model_name,
                check_name, result, response_id, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (
                r["repro_id"], r["finding_id"], r["attempt_no"], r["model_name"],
                r["check_name"], r["result"], r["response_id"], r["timestamp"]
            )
            for r in runs
        ])
        conn.commit()
    finally:
        conn.close()


def store_reproducibility_summary(finding_id: str, fail_count: int, total_attempts: int, status: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT OR REPLACE INTO reproducibility_summary (
                finding_id, fail_count, total_attempts, status, updated_at
            ) VALUES (?, ?, ?, ?, ?)
        """, (
            finding_id,
            fail_count,
            total_attempts,
            status,
            datetime.now(timezone.utc).isoformat()
        ))
        conn.commit()
    finally:
        conn.close()
