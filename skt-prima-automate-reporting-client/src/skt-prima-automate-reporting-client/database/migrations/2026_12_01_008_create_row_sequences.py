def up(connection):
    connection.execute("""
        CREATE TABLE row_sequences (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            plant       TEXT    NOT NULL,
            unit        TEXT    NOT NULL,
            report_date TEXT    NOT NULL,
            last_number INTEGER NOT NULL CHECK (last_number >= 0),
            UNIQUE (plant, unit, report_date)
        )
    """)
