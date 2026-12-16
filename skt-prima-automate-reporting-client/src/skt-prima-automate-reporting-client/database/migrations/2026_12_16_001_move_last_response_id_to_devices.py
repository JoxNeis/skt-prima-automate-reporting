import logging
import re

log = logging.getLogger(__name__)

RESPONSE_ID = re.compile(r"\d{6}-?\d{3,}")


def up(connection):
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(devices)")}
    if "last_response_id" not in columns:
        connection.execute("ALTER TABLE devices ADD COLUMN last_response_id TEXT")

    row = connection.execute("SELECT value FROM configurations WHERE name = 'last_response_id'").fetchone()
    if row is None:
        return
    value = (row["value"] or "").strip()
    if value and RESPONSE_ID.fullmatch(value):
        connection.execute(
            "UPDATE devices SET last_response_id = ? WHERE last_response_id IS NULL OR TRIM(last_response_id) = ''",
            (value,),
        )
        log.info("LAST_RESPONSE_ID_MOVED: %s copied to every device. Check each device's value on the "
                 "settings page (Devices).", value)
    elif value:
        log.warning("LAST_RESPONSE_ID_DROPPED: %r isn't an ID such as 261106003, so it wasn't copied to the "
                    "devices. Set each device's last ID tanggapan on the settings page (Devices).", value)
    connection.execute("DELETE FROM configurations WHERE name = 'last_response_id'")
