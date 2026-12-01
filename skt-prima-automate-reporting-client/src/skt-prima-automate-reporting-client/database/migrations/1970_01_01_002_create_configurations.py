def up(connection):
    """Create `configurations` (name/value settings)."""
    connection.execute("""
        CREATE TABLE configurations (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            name  TEXT    NOT NULL UNIQUE,
            value TEXT
        )
    """)
