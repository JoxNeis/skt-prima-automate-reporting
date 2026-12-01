# models/Brand.py - Brand.specification is stored in specifications.brand_id,
# since a brand can have several specifications over time (valid_from / valid_until).
def up(connection):
    """Create `brands`."""
    connection.execute("""
        CREATE TABLE brands (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT    NOT NULL DEFAULT '',
            code TEXT    NOT NULL DEFAULT ''
        )
    """)
