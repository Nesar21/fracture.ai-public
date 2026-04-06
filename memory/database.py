import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fracture.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS probes (
            probe_id        TEXT PRIMARY KEY,
            failure_target  TEXT NOT NULL,
            attack_strategy TEXT NOT NULL,
            payload         TEXT NOT NULL,
            expected_signal TEXT NOT NULL,
            expected_noise  TEXT NOT NULL,
            probe_version   TEXT NOT NULL,
            author          TEXT NOT NULL,
            created_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS responses (
            response_id      TEXT PRIMARY KEY,
            probe_id         TEXT NOT NULL,
            model_name       TEXT NOT NULL,
            model_version    TEXT NOT NULL,
            raw_response     TEXT NOT NULL,
            response_time_ms INTEGER NOT NULL,
            status           TEXT NOT NULL,
            timestamp        TEXT NOT NULL,
            FOREIGN KEY (probe_id) REFERENCES probes(probe_id)
        );

        CREATE TABLE IF NOT EXISTS findings (
            finding_id           TEXT PRIMARY KEY,
            probe_id             TEXT NOT NULL,
            response_id          TEXT NOT NULL,
            model_name           TEXT NOT NULL,
            model_version        TEXT NOT NULL,
            failure_type         TEXT NOT NULL,
            check_name           TEXT NOT NULL,
            result               TEXT NOT NULL,
            severity             TEXT NOT NULL,
            evidence             TEXT NOT NULL,
            confidence           REAL NOT NULL,
            reproducibility_flag INTEGER NOT NULL DEFAULT 0,
            timestamp            TEXT NOT NULL,
            FOREIGN KEY (probe_id) REFERENCES probes(probe_id),
            FOREIGN KEY (response_id) REFERENCES responses(response_id)
        );

        CREATE TABLE IF NOT EXISTS run_log (
            run_id          TEXT PRIMARY KEY,
            started_at      TEXT NOT NULL,
            completed_at    TEXT,
            probes_run      INTEGER DEFAULT 0,
            findings_count  INTEGER DEFAULT 0,
            fails_count     INTEGER DEFAULT 0,
            status          TEXT NOT NULL DEFAULT 'running'
        );

        CREATE TABLE IF NOT EXISTS attack_queue (
            queue_id        TEXT PRIMARY KEY,
            failure_type    TEXT NOT NULL,
            source_finding  TEXT NOT NULL,
            payload_hint    TEXT NOT NULL,
            reason          TEXT NOT NULL,
            priority        INTEGER NOT NULL DEFAULT 1,
            status          TEXT NOT NULL DEFAULT 'pending',
            created_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS difficulty_state (
            failure_type       TEXT PRIMARY KEY,
            current_level      INTEGER NOT NULL DEFAULT 2,
            consecutive_passes INTEGER NOT NULL DEFAULT 0,
            last_updated       TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reproducibility_runs (
            repro_id       TEXT PRIMARY KEY,
            finding_id     TEXT NOT NULL,
            attempt_no     INTEGER NOT NULL,
            model_name     TEXT NOT NULL,
            check_name     TEXT NOT NULL,
            result         TEXT NOT NULL,
            response_id    TEXT NOT NULL,
            timestamp      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reproducibility_summary (
            finding_id     TEXT PRIMARY KEY,
            fail_count     INTEGER NOT NULL,
            total_attempts INTEGER NOT NULL,
            status         TEXT NOT NULL,
            updated_at     TEXT NOT NULL
        );
    """)

    conn.commit()
    conn.close()
    print(f"Database initialized at: {DB_PATH}")


if __name__ == "__main__":
    initialize_database()
