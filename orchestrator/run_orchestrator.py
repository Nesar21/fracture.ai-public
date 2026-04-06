import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../attacker"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../arena"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../autopsy"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../memory"))

import uuid
import json
from datetime import datetime, timezone
from rich.console import Console
from rich.panel import Panel

from smart_attacker import generate_smart_probe, update_difficulty
from queue_probe_builder import generate_probe_from_hint
from run_arena import run_arena
from run_autopsy import run_autopsy
from reproducibility import run_reproducibility_for_findings
from followup_generator import generate_followups
from database import initialize_database
from store import (
    store_arena_result,
    store_findings,
    store_reproducibility_runs,
    store_reproducibility_summary
)
from query import print_summary
from attack_queue import get_pending_queue, get_queue_depth, mark_complete

console = Console()

FAILURE_TYPES = [
    "FT-001", "FT-002", "FT-003", "FT-004", "FT-005", "FT-006",
    "FT-007", "FT-008", "FT-009", "FT-010", "FT-011", "FT-012"
]

REPRO_RERUNS = int(os.getenv("FRACTURE_REPRO_RERUNS", "2"))


def generate_run_id():
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    short = str(uuid.uuid4())[:6].upper()
    return f"RUN-{date}-{short}"


def run_single_probe(probe: dict, run_log: dict, label: str = "") -> list:
    console.print(f"  [cyan]Probe ID:[/cyan] {probe['probe_id']} {label}")

    console.print("  [cyan]Arena:[/cyan] attacking models in parallel...")
    arena_result = run_arena(probe)

    console.print("  [cyan]Autopsy:[/cyan] running checks...")
    findings = run_autopsy(arena_result)

    console.print("  [cyan]Reproducibility:[/cyan] rerunning FAIL findings...")
    repro_summary_map, repro_runs = run_reproducibility_for_findings(probe, findings, reruns=REPRO_RERUNS)

    verified = 0
    probable = 0
    noise_removed = 0

    for finding in findings:
        finding["reproducibility_flag"] = False
        if finding["result"] == "FAIL":
            summary = repro_summary_map.get(finding["finding_id"])
            if summary:
                status = summary["status"]
                fail_count = summary["fail_count"]
                total_attempts = summary["total_attempts"]
                finding["reproducibility_flag"] = status == "verified"
                finding["evidence"] = (
                    f"{finding['evidence']} | reproducibility={status} ({fail_count}/{total_attempts} FAIL)"
                )
                if status == "verified":
                    verified += 1
                elif status == "probable":
                    probable += 1
                else:
                    noise_removed += 1

    store_arena_result(probe, arena_result)
    store_findings(findings)
    store_reproducibility_runs(repro_runs)
    for finding_id, summary in repro_summary_map.items():
        store_reproducibility_summary(
            finding_id=finding_id,
            fail_count=summary["fail_count"],
            total_attempts=summary["total_attempts"],
            status=summary["status"]
        )

    run_log["probes_run"] += 1
    run_log["findings_count"] += len(findings)
    run_log["fails_count"] += sum(1 for f in findings if f["result"] == "FAIL")
    run_log["verified_fails"] += verified
    run_log["probable_fails"] += probable
    run_log["noise_removed"] += noise_removed

    for finding in findings:
        color = "red" if finding["result"] == "FAIL" else "green" if finding["result"] == "PASS" else "yellow"
        console.print(
            f"    [{color}]{finding['result']}[/{color}] "
            f"{finding['model_name']} — {finding['check_name']} "
            f"(severity: {finding['severity']}, confidence: {finding['confidence']})"
        )

    followup_candidates = []
    for finding in findings:
        if finding["result"] != "FAIL":
            continue
        summary = repro_summary_map.get(finding["finding_id"])
        if summary and summary["status"] == "noise_removed":
            continue
        followup_candidates.append(finding)

    queued = generate_followups(followup_candidates)
    if queued > 0:
        console.print(f"  [cyan]Queue:[/cyan] +{queued} follow-ups | depth: {get_queue_depth()}")

    return findings


def run_standard_loop(failure_types: list, run_log: dict):
    console.print("\n[bold magenta]── Standard Probes ──[/bold magenta]")
    for failure_id in failure_types:
        try:
            console.print(f"\n[bold yellow]► {failure_id}[/bold yellow]")
            probe = generate_smart_probe(failure_id)
            if probe is None:
                console.print(f"  [red]Probe generation failed for {failure_id}. Skipping.[/red]")
                continue

            findings = run_single_probe(probe, run_log)
            had_fails = any(f["result"] == "FAIL" for f in findings)
            update_difficulty(failure_id, had_fails)

        except Exception as e:
            console.print(f"  [red]ERROR on {failure_id}: {e}[/red]")
            continue


def run_queue_loop(run_log: dict, max_queue_items: int = 10):
    pending = get_pending_queue()
    if not pending:
        console.print("\n[dim]No items in follow-up queue.[/dim]")
        return

    to_run = pending[:max_queue_items]
    console.print(f"\n[bold magenta]── Queue Probes ({len(to_run)} of {len(pending)} pending) ──[/bold magenta]")

    for item in to_run:
        try:
            console.print(f"\n[bold yellow]► Queue: {item['failure_type']} — {item['payload_hint'][:50]}...[/bold yellow]")
            console.print(f"  [dim]Reason: {item['reason']}[/dim]")

            probe = generate_probe_from_hint(item)
            if probe is None:
                console.print("  [red]Failed to generate probe from hint. Skipping.[/red]")
                mark_complete(item["queue_id"])
                continue

            run_single_probe(probe, run_log, label="[queue]")
            mark_complete(item["queue_id"])

        except Exception as e:
            console.print(f"  [red]ERROR on queue item: {e}[/red]")
            mark_complete(item["queue_id"])
            continue


def run_full_loop(failure_types: list = None):
    if failure_types is None:
        failure_types = FAILURE_TYPES

    run_id = generate_run_id()
    run_log = {
        "run_id": run_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "probes_run": 0,
        "findings_count": 0,
        "fails_count": 0,
        "verified_fails": 0,
        "probable_fails": 0,
        "noise_removed": 0,
        "status": "running"
    }

    console.print(Panel(
        f"[bold cyan]FRACTURE — FULL AUTONOMOUS LOOP[/bold cyan]\n"
        f"Run ID: {run_id}\n"
        f"Standard probes: {len(failure_types)}\n"
        f"Queue depth: {get_queue_depth()} pending\n"
        f"Mode: Memory-guided + Queue consumption\n"
        f"Repro reruns: {REPRO_RERUNS}\n"
        f"Started: {run_log['started_at']}",
        title="Fracture"
    ))

    run_standard_loop(failure_types, run_log)
    run_queue_loop(run_log, max_queue_items=10)

    run_log["completed_at"] = datetime.now(timezone.utc).isoformat()
    run_log["status"] = "completed"

    log_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"../memory/run_{run_id}.json"
    )
    with open(log_path, "w") as f:
        json.dump(run_log, f, indent=2)

    console.print(Panel(
        f"[bold green]RUN COMPLETE[/bold green]\n"
        f"Probes run: {run_log['probes_run']}\n"
        f"Total findings: {run_log['findings_count']}\n"
        f"Fails found: {run_log['fails_count']}\n"
        f"Verified FAILs: {run_log['verified_fails']}\n"
        f"Probable FAILs: {run_log['probable_fails']}\n"
        f"Noise removed: {run_log['noise_removed']}\n"
        f"Queue remaining: {get_queue_depth()} pending\n"
        f"Completed: {run_log['completed_at']}",
        title="Summary"
    ))

    print_summary()
    return run_log


if __name__ == "__main__":
    initialize_database()
    run_full_loop()
