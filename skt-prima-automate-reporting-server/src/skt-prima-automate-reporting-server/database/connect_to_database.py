import sqlite3
from pathlib import Path

from config import DATABASE_PATH


def database_exists(path: Path = DATABASE_PATH) -> bool:
    """True if the SQLite file at `path` exists."""
    return path.is_file()


def connect_to_database(path: Path = DATABASE_PATH) -> sqlite3.Connection:
    """Open (creating if needed) the client database with foreign keys enforced.

    isolation_level=None leaves transaction control to the caller
    (see database.transaction), so a migration or seed run rolls back as a whole.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
