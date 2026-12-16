import sqlite3
from typing import Optional

from models.SentReport import SentReport


def insert_sent_report(connection: sqlite3.Connection, report: SentReport) -> int:
    data = report.to_dict()
    cursor = connection.execute(
        "INSERT INTO sent_reports (last_report_uuid, status, reason, client_ip, samples_after, "
        "last_report_end, sample_count) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (data["token"], data["status"], data["reason"], data["client_ip"], data["samples_after"],
         data["last_report_end"], data["sample_count"]),
    )
    return cursor.lastrowid


def complete_sent_report(connection: sqlite3.Connection, token: str, status: str, reason: Optional[str]) -> None:
    connection.execute(
        "UPDATE sent_reports SET status = ?, reason = ?, completed_at = CURRENT_TIMESTAMP "
        "WHERE last_report_uuid = ?",
        (status, reason, token),
    )


def fail_pending_reports(connection: sqlite3.Connection, reason: str) -> int:
    return connection.execute(
        "UPDATE sent_reports SET status = 'failed', reason = ?, completed_at = CURRENT_TIMESTAMP "
        "WHERE status = 'pending'",
        (reason,),
    ).rowcount
