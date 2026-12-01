"""SQL for the `sent_reports` table: which reports were sent and whether the client succeeded."""
import sqlite3
from datetime import datetime
from typing import Optional

from models.SentReport import SentReport


def last_success_end(connection: sqlite3.Connection) -> Optional[datetime]:
    """Newest last_report_end of a successful report, or None if none succeeded yet."""
    row = connection.execute(
        "SELECT MAX(last_report_end) AS value FROM sent_reports "
        "WHERE status = 'success' AND last_report_end IS NOT NULL"
    ).fetchone()
    return datetime.fromisoformat(row["value"]) if row and row["value"] else None


def insert_sent_report(connection: sqlite3.Connection, report: SentReport) -> int:
    """INSERT a report row (normally pending); returns its id."""
    data = report.to_dict()
    cursor = connection.execute(
        "INSERT INTO sent_reports (last_report_uuid, status, reason, client_ip, samples_after, "
        "last_report_end, sample_count) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (data["token"], data["status"], data["reason"], data["client_ip"], data["samples_after"],
         data["last_report_end"], data["sample_count"]),
    )
    return cursor.lastrowid


def complete_sent_report(connection: sqlite3.Connection, token: str, status: str, reason: Optional[str]) -> None:
    """Set the client's result (success/failed) of the report `token`."""
    connection.execute(
        "UPDATE sent_reports SET status = ?, reason = ?, completed_at = CURRENT_TIMESTAMP "
        "WHERE last_report_uuid = ?",
        (status, reason, token),
    )


def fail_pending_reports(connection: sqlite3.Connection, reason: str) -> int:
    """Mark reports still pending (e.g. after a crash) as failed; returns how many."""
    return connection.execute(
        "UPDATE sent_reports SET status = 'failed', reason = ?, completed_at = CURRENT_TIMESTAMP "
        "WHERE status = 'pending'",
        (reason,),
    ).rowcount
