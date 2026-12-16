import sqlite3
from pathlib import Path

from config import DATABASE_PATH


def database_exists(path: Path = DATABASE_PATH) -> bool:
    return path.is_file()


def connect_to_database(path: Path = DATABASE_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
