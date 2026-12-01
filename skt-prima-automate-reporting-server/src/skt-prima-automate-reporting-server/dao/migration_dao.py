"""SQL for the `migrations` table."""
import sqlite3


def migrations_table_exists(connection: sqlite3.Connection) -> bool:
    """True if the `migrations` table exists in sqlite_master."""
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'migrations'"
    ).fetchone()
    return row is not None


def applied_migrations(connection: sqlite3.Connection) -> list:
    """[(id, name)] in the order they were applied; [] before the first migration."""
    if not migrations_table_exists(connection):
        return []
    rows = connection.execute("SELECT id, name FROM migrations ORDER BY id")
    return [(row["id"], row["name"]) for row in rows]


def record_migration(connection: sqlite3.Connection, name: str) -> None:
    """INSERT `name` into `migrations` (caller owns the transaction)."""
    connection.execute("INSERT INTO migrations (name) VALUES (?)", (name,))
