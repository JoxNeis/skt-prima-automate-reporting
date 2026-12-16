import json
import re
from contextlib import closing
from datetime import datetime, timezone

from config import (
    APP_NAME,
    CONFIG_BAGIAN,
    CONFIG_BUILDING,
    CONFIG_DEVICE_NAME,
    CONFIG_LAST_DATA_DATE,
    CONFIG_LISTEN_HOST,
    CONFIG_LISTEN_PORT,
    CONFIG_MAC_ADDRESS,
    CONFIG_PLANT,
    CONFIG_REPORT_END_COLUMN,
    CONFIG_REPORT_VIEW,
    CONFIG_SERIAL_CODE,
    CONFIG_UNIT,
    ENV_FILE,
    TLS_CERTIFICATE_FILE,
)
from dao.sent_report_dao import fail_pending_reports
from database.connect_to_database import connect_to_database
from services.mysql_service import fetch_samples_after
from services.settings_service import (
    SettingsValueError,
    current_ip_address,
    format_data_date,
    load_identity,
    load_last_data_date,
    load_mysql_settings,
    parse_data_date,
)
from services.tls_service import ensure_certificate
from web.crud import Column, Crud, SettingsError, TableDef
from web.web_server import Download

DEVICE_FILE_FORMAT = "skt-prima-device/1"


def _validate_configuration(row: dict) -> dict:
    if row.get("name") == CONFIG_LAST_DATA_DATE:
        try:
            value = parse_data_date(row.get("value"))
        except SettingsValueError as error:
            raise SettingsError(str(error)) from error
        row["value"] = format_data_date(value) if value else ""
    return row


TABLES = [
    TableDef(
        "configurations", "Configuration",
        (Column("name", "Name", required=True), Column("value", "Value")),
        note=(
            f"This device ({CONFIG_DEVICE_NAME}, {CONFIG_SERIAL_CODE}, {CONFIG_PLANT}, {CONFIG_BUILDING}, "
            f"{CONFIG_UNIT}, {CONFIG_BAGIAN}) is sent to the client in the device file.\n"
            f"{CONFIG_MAC_ADDRESS}: the MAC address of the network adapter the client reaches this device "
            f"by. Filled in at the first start; empty it to detect it again at the next start. The client "
            f"finds the current IP from it, so no IP is saved.\n"
            f"{CONFIG_LISTEN_HOST} / {CONFIG_LISTEN_PORT}: where the server listens (restart the server after a change).\n"
            f"{CONFIG_REPORT_VIEW} / {CONFIG_REPORT_END_COLUMN}: the view read and its end-time column.\n"
            f"{CONFIG_LAST_DATA_DATE}: the {CONFIG_REPORT_END_COLUMN} value of the newest sample delivered, "
            f"such as 2026-11-30 10:05:00 (MySQL's local time). The next report sends the samples after it; "
            f"empty = every sample. Updated only after the client reports success. Set it earlier to send "
            f"samples again.\n"
            f"The MySQL connection (MYSQL_HOST, MYSQL_PORT, MYSQL_DATABASE, MYSQL_USER, MYSQL_PASSWORD) "
            f"is read from the environment or {ENV_FILE}, not from here."
        ),
        validate=_validate_configuration,
    ),
    TableDef(
        "sent_reports", "Report history",
        (
            Column("sent_at", "Sent (UTC)", readonly=True),
            Column("status", "Status", readonly=True),
            Column("reason", "Reason", readonly=True),
            Column("sample_count", "Samples", "int", readonly=True),
            Column("samples_after", "Samples after", readonly=True),
            Column("last_report_end", "Last End", readonly=True),
            Column("client_ip", "Client", readonly=True),
            Column("completed_at", "Completed (UTC)", readonly=True),
            Column("last_report_uuid", "Report UUID", readonly=True),
        ),
        note=(f"A log of every report. Where the next report starts is set by {CONFIG_LAST_DATA_DATE} in the "
              "Configuration, not by this table."),
        order_by="id DESC", can_create=False, can_edit=False,
    ),
]

ACTIONS = [
    {"id": "check", "label": "Check settings", "kind": "post", "endpoint": "/api/check",
     "note": "Checks the device identity, TLS certificate and MySQL connection."},
    {"id": "device-file", "label": "Download device file", "kind": "download", "endpoint": "/api/device-file",
     "note": "Import this file on the client's settings page (Devices > Import device file)."},
    {"id": "fail-pending", "label": "Mark pending reports failed", "kind": "post", "endpoint": "/api/fail-pending",
     "note": "Use when a client stopped before answering; their samples are sent again."},
]


def check_settings(_body: dict) -> dict:
    lines = []

    def report(ok: bool, text: str) -> None:
        lines.append(f"{'OK  ' if ok else 'FIX '} {text}")

    with closing(connect_to_database()) as connection:
        try:
            identity = load_identity(connection)
            missing = identity.missing()
            report(not missing, "device identity" + (f": set {', '.join(missing)}" if missing else
                                                     f": {identity.name} ({identity.serial_code})"))
            ip_address = current_ip_address(identity.mac_address)
            if not identity.mac_address:
                report(False, f"MAC address couldn't be detected: set {CONFIG_MAC_ADDRESS}")
            elif not ip_address:
                report(False, f"MAC address {identity.mac_address}: no connected network adapter of this PC has it")
            else:
                report(True, f"MAC address for clients: {identity.mac_address} (now at {ip_address}:{identity.port})")
        except Exception as error:  # noqa: BLE001
            report(False, str(error))
        try:
            ensure_certificate()
            report(True, f"TLS certificate: {TLS_CERTIFICATE_FILE}")
        except Exception as error:  # noqa: BLE001
            report(False, f"TLS certificate: {error}")
        try:
            last_end = load_last_data_date(connection)
        except SettingsValueError as error:
            report(False, str(error))
            return {"ok": True, "lines": lines}
        report(True, f"{CONFIG_LAST_DATA_DATE}: " + (
            f"the next report sends the samples after {format_data_date(last_end)}" if last_end else
            "empty: the next report sends every sample"))
        try:
            settings = load_mysql_settings(connection)
            samples = fetch_samples_after(settings, last_end)
            report(True, f"MySQL {settings.user}@{settings.host}:{settings.port}/{settings.database}: "
                         f"{len(samples)} sample(s) waiting in {settings.view}")
        except Exception as error:  # noqa: BLE001
            report(False, f"MySQL: {error}")
    return {"ok": True, "lines": lines}


def device_file(_query: dict) -> Download:
    with closing(connect_to_database()) as connection:
        identity = load_identity(connection)
    missing = identity.missing()
    if missing:
        raise SettingsError(f"Set {', '.join(missing)} in the Configuration first.")
    if not identity.mac_address:
        raise SettingsError(f"The MAC address couldn't be detected. Set {CONFIG_MAC_ADDRESS} in the Configuration first.")
    ensure_certificate()
    content = {
        "format": DEVICE_FILE_FORMAT,
        **identity.to_dict(),
        "certificate": TLS_CERTIFICATE_FILE.read_text(encoding="ascii"),
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
    safe_name = re.sub(r"[^0-9A-Za-z._-]+", "-", identity.serial_code or identity.name).strip("-") or "device"
    return Download(json.dumps(content, indent=2).encode("utf-8"), f"device-{safe_name}.json")


def fail_pending(_body: dict) -> dict:
    with closing(connect_to_database()) as connection:
        count = fail_pending_reports(connection, "marked_failed_on_settings_page")
    return {"ok": True, "message": f"{count} pending report(s) marked failed."}


def create_crud() -> Crud:
    return Crud(connect=connect_to_database, tables=TABLES, actions=ACTIONS)


PAGE_TITLE = f"{APP_NAME} - server settings"
GET_ROUTES = {"/api/device-file": device_file}
POST_ROUTES = {"/api/check": check_settings, "/api/fail-pending": fail_pending}
