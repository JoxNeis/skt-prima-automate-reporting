# models/SentReport.py - one row per report request (the client's token).
# status: pending (sent, waiting for the client) -> success | failed.
# The next report starts after the newest last_report_end of a *success* row, so a failed or
# unanswered report is sent again. Delete success rows on the settings page to resend older data.
def up(connection):
    """Create `sent_reports` + indexes."""
    connection.execute("""
        CREATE TABLE sent_reports (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            last_report_uuid TEXT    NOT NULL UNIQUE,
            status           TEXT    NOT NULL DEFAULT 'pending'
                                     CHECK (status IN ('pending', 'success', 'failed')),
            reason           TEXT,
            client_ip        TEXT,
            sent_at          TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at     TEXT,
            samples_after    TEXT,
            last_report_end  TEXT,
            sample_count     INTEGER NOT NULL DEFAULT 0,
            remarks          TEXT
        )
    """)
    connection.execute("CREATE INDEX idx_sent_reports_status_end ON sent_reports (status, last_report_end)")
    connection.execute("CREATE INDEX idx_sent_reports_sent_at ON sent_reports (sent_at)")
