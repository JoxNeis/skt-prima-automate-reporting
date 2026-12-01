def up(connection):
    """Create `seeds` (applied seed log, FK to migrations)."""
    connection.execute("""
        CREATE TABLE seeds (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT    NOT NULL UNIQUE,
            migration_id INTEGER REFERENCES migrations (id),
            remarks      TEXT
        )
    """)
