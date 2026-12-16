def up(connection):
    connection.execute("""
        CREATE TABLE seeds (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT    NOT NULL UNIQUE,
            migration_id INTEGER REFERENCES migrations (id),
            remarks      TEXT
        )
    """)
