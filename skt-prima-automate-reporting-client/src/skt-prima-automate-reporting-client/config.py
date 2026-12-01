from pathlib import Path

APP_NAME = "SKT-PRIMA-AUTOMATE-REPORTING-V3"
APP_DIR = Path(__file__).resolve().parent

DATABASE_DIR = APP_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "database.sqlite3"
MIGRATIONS_DIR = DATABASE_DIR / "migrations"
SEEDS_DIR = DATABASE_DIR / "seeds"

CALCULATED_DECIMAL_DIGIT = 3
DISPLAY_DECIMAL_DIGIT = 2

# Excel cell formats (DD-MMM-YYYY). [$-409] forces English month names (01-Dec-2026) whatever the
# PC's language, and the quoted "-" stays a hyphen (a bare - becomes the PC's date separator).
EXCEL_DATE_FORMAT = '[$-409]dd"-"mmm"-"yyyy'
EXCEL_DATETIME_FORMAT = '[$-409]dd"-"mmm"-"yyyy hh:mm:ss'
# Decimal numbers show DISPLAY_DECIMAL_DIGIT digits (0.00); whole-number columns show 0.
EXCEL_DECIMAL_FORMAT = "0." + "0" * DISPLAY_DECIMAL_DIGIT if DISPLAY_DECIMAL_DIGIT > 0 else "0"
EXCEL_INTEGER_FORMAT = "0"

LOCAL_TIMEZONE_NAME = "Asia/Jakarta"

# configurations table keys (edited on the settings page)
CONFIG_MONITORING_WORKBOOK = "monitoring_workbook_path"   # SKT PRIMA MONITORING PLANT
CONFIG_REPORT_WORKBOOK = "report_workbook_path"           # SKT DATABASE IPC
CONFIG_ANOMALY_WORKBOOK = "anomaly_workbook_path"         # anomalies (created if missing)
CONFIG_ARCHIVE_FOLDER = "archive_folder_path"
CONFIG_LAST_RESPONSE_ID = "last_response_id"              # last "ID tanggapan" written
CONFIG_CLIENT_BIND_IP = "client_bind_ip"                  # optional: this PC's Ethernet IP to connect from

# TCP client (TLS 1.3). Each device's certificate is stored in devices.certificate.
SERVER_DEFAULT_PORT = 5000            # used when a Device has no port
CONNECT_TIMEOUT_SECONDS = 10          # TCP connect + TLS handshake
RESPONSE_TIMEOUT_SECONDS = 120        # wait for the server's job response
SEND_TIMEOUT_SECONDS = 30
TLS_SERVER_NAME = "skt-prima-reporting-server"   # must match the server's TLS_SERVER_NAME

# Settings web page (only reachable from this PC)
WEB_HOST = "127.0.0.1"
WEB_PORT = 8766
