def up(connection):
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(devices)")}
    if "mac_address" not in columns:
        connection.execute("ALTER TABLE devices ADD COLUMN mac_address TEXT")
    if "ip_address" in columns:
        connection.execute("ALTER TABLE devices DROP COLUMN ip_address")
