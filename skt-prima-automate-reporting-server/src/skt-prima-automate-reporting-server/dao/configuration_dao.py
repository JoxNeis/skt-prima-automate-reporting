"""SQL for the `configurations` table (name/value settings)."""
import sqlite3
from typing import Optional


def get_configuration(connection: sqlite3.Connection, name: str) -> Optional[str]:
    """Value of `name`, or None if missing/blank."""
    row = connection.execute("SELECT value FROM configurations WHERE name = ?", (name,)).fetchone()
    if row is None or row["value"] is None or not str(row["value"]).strip():
        return None
    return str(row["value"]).strip()


def set_configuration(connection: sqlite3.Connection, name: str, value: Optional[str]) -> None:
    """Insert or update `name`."""
    connection.execute(
        "INSERT INTO configurations (name, value) VALUES (?, ?) "
        "ON CONFLICT (name) DO UPDATE SET value = excluded.value",
        (name, value),
    )
