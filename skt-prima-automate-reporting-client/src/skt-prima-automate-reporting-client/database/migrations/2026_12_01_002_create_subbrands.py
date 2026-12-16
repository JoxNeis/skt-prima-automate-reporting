def up(connection):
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
