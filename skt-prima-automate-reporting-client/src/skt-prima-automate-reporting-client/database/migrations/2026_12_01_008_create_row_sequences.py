# The last number of each row UUID prefix (PLANT_UNIT_YYMMDD_NNNN, see ROW_UUID_FORMAT in
# report_settings.py). Saved once a report reached the workbooks, like last_response_id.
def up(connection):
    """Create `row_sequences` (unique plant + unit + report date)."""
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
