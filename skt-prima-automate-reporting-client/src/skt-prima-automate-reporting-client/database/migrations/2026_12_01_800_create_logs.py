def up(connection):
    """Create `logs` (device activity) + date/device_id indexes."""
    connection.execute("""
        CREATE TABLE logs (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            date               TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            device_id          INTEGER REFERENCES devices (id),
            client_ip          TEXT,
            device_ip          TEXT,
            device_serial_code TEXT,
            details            TEXT
        )
    """)
    connection.execute("CREATE INDEX idx_logs_date ON logs (date)")
    connection.execute("CREATE INDEX idx_logs_device_id ON logs (device_id)")
