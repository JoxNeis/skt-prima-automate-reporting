# models/Group.py - each group has its own brand (whose specification applies) and,
# optionally, the subbrand/model it makes (DSS12: Brand Code = subbrands.id).
# group_name is matched with the view's "Nama Group / Cell" (case and spaces ignored).
def up(connection):
    """Create `groups` + unique group_name."""
    connection.execute("""
        CREATE TABLE groups (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            group_name     TEXT    NOT NULL,
            group_code     TEXT    NOT NULL DEFAULT '',
            group_plant    TEXT    NOT NULL DEFAULT '',
            group_building TEXT    NOT NULL DEFAULT '',
            group_number   TEXT    NOT NULL DEFAULT '',
            brand_id       INTEGER NOT NULL REFERENCES brands (id),
            subbrand_id    INTEGER REFERENCES subbrands (id)
        )
    """)
    connection.execute("CREATE UNIQUE INDEX idx_groups_group_name ON groups (group_name COLLATE NOCASE)")
