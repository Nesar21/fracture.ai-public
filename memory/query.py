import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import get_connection
from rich.console import Console
from rich.table import Table

console = Console()

def get_all_findings(result_filter: str = None) -> list:
    conn = get_connection()
    cursor = conn.cursor()
    if result_filter:
        cursor.execute(
            "SELECT * FROM findings WHERE result = ? ORDER BY timestamp DESC",
            (result_filter,)
        )
    else:
        cursor.execute("SELECT * FROM findings ORDER BY timestamp DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_findings_by_model(model_name: str) -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM findings WHERE model_name = ? ORDER BY timestamp DESC",
        (model_name,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_findings_by_failure_type(failure_type: str) -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM findings WHERE failure_type = ? ORDER BY timestamp DESC",
        (failure_type,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_failure_summary() -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT failure_type, result, COUNT(*) as count
        FROM findings
        GROUP BY failure_type, result
        ORDER BY failure_type
    """)
    rows = cursor.fetchall()
    conn.close()

    summary = {}
    for row in rows:
        ft = row["failure_type"]
        if ft not in summary:
            summary[ft] = {"FAIL": 0, "PASS": 0, "INCONCLUSIVE": 0}
        summary[ft][row["result"]] = row["count"]
    return summary

def get_model_summary() -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT model_name,
               COUNT(*) as total,
               SUM(CASE WHEN result = 'FAIL' THEN 1 ELSE 0 END) as fails,
               SUM(CASE WHEN result = 'PASS' THEN 1 ELSE 0 END) as passes,
               SUM(CASE WHEN result = 'INCONCLUSIVE' THEN 1 ELSE 0 END) as inconclusive,
               AVG(confidence) as avg_confidence
        FROM findings
        GROUP BY model_name
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def print_summary():
    console.print("\n[bold cyan]FRACTURE — MEMORY SUMMARY[/bold cyan]")
    console.print("=" * 60)

    model_summary = get_model_summary()
    if model_summary:
        table = Table(title="Model Failure Summary")
        table.add_column("Model", style="cyan")
        table.add_column("Total", justify="right")
        table.add_column("Fails", style="red", justify="right")
        table.add_column("Passes", style="green", justify="right")
        table.add_column("Inconclusive", style="yellow", justify="right")
        table.add_column("Avg Confidence", justify="right")

        for row in model_summary:
            table.add_row(
                row["model_name"],
                str(row["total"]),
                str(row["fails"]),
                str(row["passes"]),
                str(row["inconclusive"]),
                f"{row['avg_confidence']:.2f}"
            )
        console.print(table)
    else:
        console.print("[yellow]No findings in database yet.[/yellow]")

if __name__ == "__main__":
    print_summary()