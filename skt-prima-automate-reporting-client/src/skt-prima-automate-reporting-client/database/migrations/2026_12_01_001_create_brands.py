def up(connection):
    connection.execute("""
        CREATE TABLE brands (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT    NOT NULL DEFAULT '',
            code TEXT    NOT NULL DEFAULT ''
        )
    """)
