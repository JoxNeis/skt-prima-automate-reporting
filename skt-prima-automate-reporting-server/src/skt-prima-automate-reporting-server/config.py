from pathlib import Path

APP_NAME = "SKT-PRIMA-AUTOMATE-REPORTING-SERVER-V3"
APP_DIR = Path(__file__).resolve().parent

DATABASE_DIR = APP_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "database.sqlite3"
MIGRATIONS_DIR = DATABASE_DIR / "migrations"
SEEDS_DIR = DATABASE_DIR / "seeds"

CALCULATED_DECIMAL_DIGIT = 3
DISPLAY_DECIMAL_DIGIT = 2

# configurations table keys (edited on the settings page). The device identity is sent to the
# client in the device file; the client takes plant/building/unit/bagian from it.
CONFIG_DEVICE_NAME = "device_name"
CONFIG_SERIAL_CODE = "serial_code"
CONFIG_PLANT = "plant"
CONFIG_BUILDING = "building"
CONFIG_UNIT = "unit"
CONFIG_BAGIAN = "bagian"
CONFIG_IP_ADDRESS = "ip_address"          # the IP clients connect to; empty = detected
CONFIG_LISTEN_HOST = "listen_host"
CONFIG_LISTEN_PORT = "listen_port"
CONFIG_REPORT_VIEW = "report_view"
CONFIG_REPORT_END_COLUMN = "report_end_column"

# TCP defaults (used when the configuration is empty)
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 5000
SERVER_ACCEPT_TIMEOUT_SECONDS = 1     # how often the accept loop checks for stop()
SERVER_BACKLOG = 5                    # devices waiting while one is being served

# Per-connection timeouts
TLS_HANDSHAKE_TIMEOUT_SECONDS = 10
REQUEST_TIMEOUT_SECONDS = 30          # wait for the client's request after the handshake
RESULT_TIMEOUT_SECONDS = 600          # wait for the client's success/failed (it processes in between)
SEND_TIMEOUT_SECONDS = 30

# MySQL connection, read from environment variables or the server's .env file (the environment
# wins). The .env file is git-ignored; .env.example lists the names.
ENV_FILE = APP_DIR.parents[1] / ".env"
ENV_MYSQL_HOST = "MYSQL_HOST"
ENV_MYSQL_PORT = "MYSQL_PORT"
ENV_MYSQL_DATABASE = "MYSQL_DATABASE"
ENV_MYSQL_USER = "MYSQL_USER"
ENV_MYSQL_PASSWORD = "MYSQL_PASSWORD"
MYSQL_DEFAULT_PORT = 3306
MYSQL_CONNECTION_TIMEOUT_SECONDS = 10

# TLS 1.3. server.crt goes to the client inside the device file; server.key never leaves this device.
CERTS_DIR = APP_DIR / "certs"
TLS_CERTIFICATE_FILE = CERTS_DIR / "server.crt"
TLS_PRIVATE_KEY_FILE = CERTS_DIR / "server.key"
TLS_SERVER_NAME = "skt-prima-reporting-server"   # must match the client's TLS_SERVER_NAME
TLS_CERTIFICATE_VALID_DAYS = 3650

# Settings web page (only reachable from this PC)
WEB_HOST = "127.0.0.1"
WEB_PORT = 8765
