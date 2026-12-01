"""Reads the inspection samples from MySQL (the summary_report view)."""
import re
from datetime import datetime
from typing import Optional

from config import MYSQL_CONNECTION_TIMEOUT_SECONDS
from services.settings_service import MySqlSettings, SettingsValueError

_IDENTIFIER = re.compile(r"[^`\x00]+")


def _quote(identifier: str) -> str:
    """`identifier` for SQL. Raises SettingsValueError on characters that can't be quoted."""
    if not _IDENTIFIER.fullmatch(identifier):
        raise SettingsValueError(f"{identifier!r} can't be used as a MySQL view or column name.")
    return f"`{identifier}`"


def fetch_samples_after(settings: MySqlSettings, after: Optional[datetime]) -> list:
    """Rows of the view whose end column is after `after` (all rows when None), oldest first."""
    import mysql.connector

    view, end = _quote(settings.view), _quote(settings.end_column)
    query = f"SELECT * FROM {view}"
    parameters: tuple = ()
    if after is not None:
        query += f" WHERE {end} > %s"
        parameters = (after,)
    query += f" ORDER BY {end}"

    connection = mysql.connector.connect(
        host=settings.host,
        port=settings.port,
        database=settings.database,
        user=settings.user,
        password=settings.password,
        connection_timeout=MYSQL_CONNECTION_TIMEOUT_SECONDS,
        autocommit=True,
    )
    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(query, parameters)
            return cursor.fetchall()
    finally:
        connection.close()


def newest_end(samples: list, end_column: str) -> Optional[datetime]:
    """Newest end value of the samples (rows without one are skipped)."""
    ends = []
    for sample in samples:
        value = sample.get(end_column)
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if isinstance(value, datetime):
            ends.append(value.replace(tzinfo=None))
    return max(ends, default=None)
