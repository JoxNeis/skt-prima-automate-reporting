import sqlite3


def seeded_names(connection: sqlite3.Connection) -> set:
    return {row["name"] for row in connection.execute("SELECT name FROM seeds")}


def record_seed(connection: sqlite3.Connection, name: str, migration_id: int, remarks: str) -> None:
    connection.execute(
        "INSERT INTO seeds (name, migration_id, remarks) VALUES (?, ?, ?)",
        (name, migration_id, remarks),
    )


def column_types(connection: sqlite3.Connection, table: str) -> dict:
    return {row["name"]: row["type"].upper() for row in connection.execute(f"PRAGMA table_info({table})")}


def insert_rows(connection: sqlite3.Connection, table: str, columns: list, rows: list) -> None:
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    connection.executemany(sql, rows)


def defer_foreign_keys(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA defer_foreign_keys = ON")
