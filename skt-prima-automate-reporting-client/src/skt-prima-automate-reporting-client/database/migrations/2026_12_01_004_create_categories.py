# models/Category.py - VFI category of a non-conformity: its count is multiplied by `multiplier`
# in the VFI formula (H = 1, L = 1/10 in v2).
from config import CALCULATED_DECIMAL_DIGIT


def up(connection):
    """Create `categories` (unique code, multiplier >= 0)."""
    connection.execute(f"""
        CREATE TABLE categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            code       TEXT    NOT NULL UNIQUE,
            name       TEXT    NOT NULL DEFAULT '',
            multiplier REAL    NOT NULL CHECK (multiplier >= 0),
            CHECK (multiplier = ROUND(multiplier, {CALCULATED_DECIMAL_DIGIT}))
        )
    """)
