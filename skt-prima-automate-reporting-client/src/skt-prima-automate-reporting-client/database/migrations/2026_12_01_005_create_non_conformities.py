from config import CALCULATED_DECIMAL_DIGIT


def up(connection):
    connection.execute(f"""
        CREATE TABLE non_conformities (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            name           TEXT    NOT NULL,
            code           TEXT    NOT NULL,
            severity_point REAL    NOT NULL CHECK (severity_point >= 0),
            view_column    TEXT    NOT NULL DEFAULT '',
            category_id    INTEGER NOT NULL REFERENCES categories (id),
            valid_from     TEXT    NOT NULL,
            valid_until    TEXT,
            CHECK (severity_point = ROUND(severity_point, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (valid_until IS NULL OR valid_until >= valid_from)
        )
    """)
    connection.execute("CREATE INDEX idx_non_conformities_category_id ON non_conformities (category_id)")
