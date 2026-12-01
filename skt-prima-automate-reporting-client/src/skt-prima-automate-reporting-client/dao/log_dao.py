"""SQL for the `logs` table (one row per report fetched from a device)."""
import sqlite3
from typing import Optional


def insert_log(
    connection: sqlite3.Connection,
    device_id: Optional[int],
    device_ip: Optional[str],
    device_serial_code: Optional[str],
    details: str,
    client_ip: Optional[str] = None,
) -> None:
    connection.execute(
        "INSERT INTO logs (device_id, client_ip, device_ip, device_serial_code, details) VALUES (?, ?, ?, ?, ?)",
        (device_id, client_ip, device_ip, device_serial_code, details),
    )
