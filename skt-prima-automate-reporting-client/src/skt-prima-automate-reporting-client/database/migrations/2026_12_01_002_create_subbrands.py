# models/Subbrand.py - id is required (no AUTOINCREMENT): it is the Brand Code of the reports.
# Each subbrand (model, such as DSS12) belongs to a brand (brand_id).
def up(connection):
    """Create `subbrands` (explicit id, FK brand, cigarette_amount >= 0)."""
    connection.execute("""
        CREATE TABLE subbrands (
            id               INTEGER PRIMARY KEY,
            brand_id         INTEGER NOT NULL REFERENCES brands (id),
            name             TEXT    NOT NULL DEFAULT '',
            code             TEXT    NOT NULL DEFAULT '',
            cigarette_amount INTEGER NOT NULL DEFAULT 0 CHECK (cigarette_amount >= 0)
        )
    """)
    connection.execute("CREATE INDEX idx_subbrands_brand_id ON subbrands (brand_id)")
