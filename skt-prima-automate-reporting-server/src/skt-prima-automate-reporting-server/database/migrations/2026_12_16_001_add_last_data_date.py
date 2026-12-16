import logging
from datetime import datetime

log = logging.getLogger(__name__)


def up(connection):
    # A new database gets the row from the configurations seed, which runs after the migrations.
    if connection.execute("SELECT COUNT(*) FROM configurations").fetchone()[0] == 0:
        return
    # Start where the report history left off, so the next report doesn't resend delivered samples.
    row = connection.execute(
        "SELECT MAX(last_report_end) AS value FROM sent_reports "
        "WHERE status = 'success' AND last_report_end IS NOT NULL"
    ).fetchone()
    value = datetime.fromisoformat(row["value"]).isoformat(sep=" ") if row and row["value"] else ""
    connection.execute(
        "INSERT INTO configurations (name, value) VALUES ('last_data_date', ?) ON CONFLICT (name) DO NOTHING",
        (value,),
    )
    log.info("LAST_DATA_DATE_SET: %s (from the newest successful report)", value or "(empty: every sample)")
