import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uuid
from datetime import datetime, timezone
from database import get_connection

def generate_queue_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"QUE-{date}-{short}"

def enqueue(failure_type: str, source_finding_id: str,
            payload_hint: str, reason: str, priority: int = 1):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO attack_queue (
                queue_id, failure_type, source_finding,
                payload_hint, reason, priority, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
        """, (
            generate_queue_id(),
            failure_type,
            source_finding_id,
            payload_hint,
            reason,
            priority,
            datetime.now(timezone.utc).isoformat()
        ))
        conn.commit()
    finally:
        conn.close()

def get_pending_queue() -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM attack_queue
        WHERE status = 'pending'
        ORDER BY priority DESC, created_at ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def mark_complete(queue_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE attack_queue SET status = 'complete' WHERE queue_id = ?",
            (queue_id,)
        )
        conn.commit()
    finally:
        conn.close()

def get_queue_depth() -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) as count FROM attack_queue WHERE status = 'pending'"
    )
    row = cursor.fetchone()
    conn.close()
    return row["count"] if row else 0