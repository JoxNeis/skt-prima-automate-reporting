# models/NonConformity.py - the defects counted in the MySQL summary_report view.
# view_column is the view column holding the count; category_id gives the VFI multiplier.
# `code` names the report fields (nc_<code>, vfi_<code>).
from config import CALCULATED_DECIMAL_DIGIT


def up(connection):
    """Create `non_conformities` (severity points with validity range, FK category)."""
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
