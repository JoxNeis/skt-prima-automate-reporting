from config import CALCULATED_DECIMAL_DIGIT


def up(connection):
    connection.execute(f"""
        CREATE TABLE categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            code       TEXT    NOT NULL UNIQUE,
            name       TEXT    NOT NULL DEFAULT '',
            multiplier REAL    NOT NULL CHECK (multiplier >= 0),
            CHECK (multiplier = ROUND(multiplier, {CALCULATED_DECIMAL_DIGIT}))
        )
    """)
