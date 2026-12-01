def up(connection):
    """Create `migrations` (applied migration log)."""
    connection.execute("""
        CREATE TABLE IF NOT EXISTS migrations (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            name    TEXT    NOT NULL UNIQUE,
            date    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            remarks TEXT
        )
    """)
