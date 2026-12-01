# models/Device.py - one row per server device. Usually imported from the device file the
# server's settings page downloads (identity + TLS certificate).
def up(connection):
    """Create `devices` + unique serial_code (when set)."""
    connection.execute("""
        CREATE TABLE devices (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL DEFAULT '',
            serial_code TEXT    NOT NULL DEFAULT '',
            ip_address  TEXT,
            port        INTEGER CHECK (port IS NULL OR port BETWEEN 1 AND 65535),
            plant       TEXT    NOT NULL DEFAULT '',
            building    TEXT    NOT NULL DEFAULT '',
            unit        TEXT    NOT NULL DEFAULT '',
            bagian      TEXT    NOT NULL DEFAULT '',
            certificate TEXT
        )
    """)
    connection.execute(
        "CREATE UNIQUE INDEX idx_devices_serial_code ON devices (serial_code) WHERE serial_code <> ''"
    )
