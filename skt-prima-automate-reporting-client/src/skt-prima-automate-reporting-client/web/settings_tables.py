import json
from contextlib import closing
from datetime import date
from pathlib import Path

from config import (
    APP_NAME,
    CONFIG_ANOMALY_WORKBOOK,
    CONFIG_ARCHIVE_FOLDER,
    CONFIG_CLIENT_BIND_IP,
    CONFIG_MONITORING_WORKBOOK,
    CONFIG_REPORT_WORKBOOK,
    SERVER_DEFAULT_PORT,
)
from dao.configuration_dao import get_configuration
from dao.device_dao import find_device_by_serial_code, list_devices, save_device
from database.connect_to_database import connect_to_database
from database.transaction import transaction
from models.Brand import Brand
from models.Category import Category
from models.Device import Device
from models.NonConformity import NonConformity
from models.Specification import Specification
from models.Subbrand import Subbrand
from report_settings import VFI_BAGIAN, find_unknown_fields
from services.address_service import find_ip_address
from services.pywin_service import is_excel_available
from services.record_service import Catalog, check_last_response_id
from utils.errors import ConfigurationError
from utils.number_utils import round_calculated
from web.crud import Column, Crud, SettingsError, TableDef, options_query

DEVICE_FILE_FORMAT = "skt-prima-device/1"


def _validate_device(row: dict) -> dict:
    device = Device(**{key: ("" if value is None and key not in ("mac_address", "port", "certificate") else value)
                       for key, value in row.items()})
    data = device.to_dict()
    return {key: data[key] for key in row}


def _validate_brand(row: dict) -> dict:
    Brand(name=row["name"] or "", code=row["code"] or "")
    return row


def _validate_subbrand(row: dict) -> dict:
    Subbrand(id=row["id"], name=row["name"] or "", code=row["code"] or "", cigarette_amount=row["cigarette_amount"] or 0)
    return row


def _validate_category(row: dict) -> dict:
    data = Category(code=row["code"], name=row["name"], multiplier=row["multiplier"]).to_dict()
    return {key: data[key] for key in row}


def _validate_group(row: dict) -> dict:
    if row.get("subbrand_id") is None:
        return row
    with closing(connect_to_database()) as connection:
        found = connection.execute(
            "SELECT s.code, s.brand_id, b.code AS brand_code FROM subbrands AS s JOIN brands AS b ON b.id = s.brand_id "
            "WHERE s.id = ?", (row["subbrand_id"],)).fetchone()
    if found is not None and found["brand_id"] != row["brand_id"]:
        raise SettingsError(
            f"Subbrand {found['code']} belongs to brand {found['brand_code']}. Choose that brand, or another subbrand."
        )
    return row


def _validate_specification(row: dict) -> dict:
    values = {key: value for key, value in row.items() if key != "brand_id"}
    values["valid_from"] = date.fromisoformat(values["valid_from"])
    values["valid_until"] = date.fromisoformat(values["valid_until"]) if values["valid_until"] else None
    for key in ("mouth_end_tolerance", "burn_end_tolerance", "cigarette_weight_tolerance"):
        values[key] = values[key] or 0
    data = Specification(**values).to_dict()
    return {key: (row[key] if key == "brand_id" else data[key]) for key in row}


def _validate_non_conformity(row: dict) -> dict:
    NonConformity(
        name=row["name"], code=row["code"], severity_point=row["severity_point"],
        view_column=row["view_column"], category=Category(code="-", multiplier=0),
        valid_from=date.fromisoformat(row["valid_from"]),
        valid_until=date.fromisoformat(row["valid_until"]) if row["valid_until"] else None,
    )
    return row


BRAND_OPTIONS = options_query("SELECT id, code || ' - ' || name FROM brands ORDER BY code")
SUBBRAND_OPTIONS = options_query(
    "SELECT s.id, s.code || ' (' || s.id || ', ' || b.code || ')' FROM subbrands AS s "
    "JOIN brands AS b ON b.id = s.brand_id ORDER BY s.code"
)
CATEGORY_OPTIONS = options_query("SELECT id, code || ' (x ' || multiplier || ')' FROM categories ORDER BY code")


def _date_note(kind: str) -> str:
    return f"{kind}. Leave 'Valid until' empty while it still applies."


TABLES = [
    TableDef(
        "configurations", "Configuration",
        (
            Column("name", "Name", required=True),
            Column("value", "Value"),
        ),
        note=(
            f"{CONFIG_MONITORING_WORKBOOK}: SKT PRIMA MONITORING PLANT workbook (.xlsx)\n"
            f"{CONFIG_REPORT_WORKBOOK}: SKT DATABASE IPC workbook (.xlsx)\n"
            f"{CONFIG_ANOMALY_WORKBOOK}: anomaly workbook (.xlsx; created on the first anomaly if missing)\n"
            f"{CONFIG_ARCHIVE_FOLDER}: folder the archives are written to\n"
            f"{CONFIG_CLIENT_BIND_IP}: optional, this PC's Ethernet IP to connect from (direct cable); empty = Windows chooses"
        ),
        order_by="id",
    ),
    TableDef(
        "devices", "Devices",
        (
            Column("name", "Name"),
            Column("serial_code", "Serial code"),
            Column("mac_address", "MAC address", required=True,
                   note="The 'Physical Address' that ipconfig /all shows on the server "
                        "device. Its IP is found from it for every connection and never saved. Both PCs must "
                        "be on the same network."),
            Column("port", "Port", "int", note="Empty = 5000."),
            Column("plant", "Plant", required=True),
            Column("building", "Building (gedung)", required=True),
            Column("unit", "Unit", required=True),
            Column("bagian", "Bagian", required=True, note=f"VFI is only calculated for {VFI_BAGIAN!r}."),
            Column("last_response_id", "Last ID tanggapan",
                   note="The last ID tanggapan written for this device, such as 261106003. The next report "
                        "continues after it on the same day. Updated automatically after each report; "
                        "kept when the device file is imported again."),
            Column("certificate", "TLS certificate", "textarea", in_grid=False,
                   note="Filled by 'Import device file'. The client only trusts this certificate for this device."),
        ),
        note="Each server device. Use 'Import device file' with the file downloaded from the server's settings page.",
        validate=_validate_device,
    ),
    TableDef(
        "groups", "Groups",
        (
            Column("group_name", "Group name", required=True,
                   note="As the report's 'Nama Group / Cell', such as G14 - CELL 7 (case and spaces ignored)."),
            Column("brand_id", "Brand", "select", required=True, options=BRAND_OPTIONS,
                   note="The group's brand. Its specification gives the targets and tolerances."),
            Column("subbrand_id", "Subbrand / model", "select", options=SUBBRAND_OPTIONS,
                   note="The model written to the reports (such as DSS12); its id is the Brand Code. "
                        "It must belong to the group's brand."),
            Column("group_code", "Group code"),
            Column("group_plant", "Plant"),
            Column("group_building", "Building"),
            Column("group_number", "Number"),
        ),
        validate=_validate_group, order_by="group_name",
    ),
    TableDef(
        "brands", "Brands",
        (Column("code", "Code", required=True), Column("name", "Name", required=True)),
        validate=_validate_brand, order_by="code",
    ),
    TableDef(
        "subbrands", "Subbrands",
        (
            Column("id", "Brand Code (id)", "int", required=True),
            Column("brand_id", "Brand", "select", required=True, options=BRAND_OPTIONS),
            Column("code", "Model", required=True, note="Such as DSS12."),
            Column("name", "Name"),
            Column("cigarette_amount", "Cigarettes per pack", "int"),
        ),
        validate=_validate_subbrand, order_by="brand_id, code",
    ),
    TableDef(
        "specifications", "Specifications",
        (
            Column("brand_id", "Brand", "select", required=True, options=BRAND_OPTIONS),
            Column("cigarette_weight", "CW target", "real", required=True),
            Column("cigarette_weight_tolerance", "CW tolerance", "real"),
            Column("cigarette_weight_anomaly_tolerance", "CW anomaly tolerance", "real",
                   note="A reading further than this from the target is an anomaly. Empty = not checked."),
            Column("burn_end", "BE target", "real", required=True),
            Column("burn_end_tolerance", "BE tolerance", "real"),
            Column("burn_end_anomaly_tolerance", "BE anomaly tolerance", "real"),
            Column("mouth_end", "ME target", "real", required=True),
            Column("mouth_end_tolerance", "ME tolerance", "real"),
            Column("mouth_end_anomaly_tolerance", "ME anomaly tolerance", "real"),
            Column("valid_from", "Valid from", "date", required=True),
            Column("valid_until", "Valid until", "date"),
        ),
        note=_date_note("Targets and tolerances of each brand"),
        validate=_validate_specification, order_by="brand_id, valid_from DESC",
    ),
    TableDef(
        "non_conformities", "Non-conformities",
        (
            Column("code", "Code", required=True, note="Names the report fields: IF gives nc_if and vfi_if."),
            Column("name", "Name", required=True),
            Column("view_column", "Report column", required=True, note="The summary_report column with the count."),
            Column("severity_point", "Severity", "real", required=True),
            Column("category_id", "Category", "select", required=True, options=CATEGORY_OPTIONS,
                   note="Its count is multiplied by the category's multiplier in the VFI."),
            Column("valid_from", "Valid from", "date", required=True),
            Column("valid_until", "Valid until", "date"),
        ),
        note=_date_note("The defects counted in the report"),
        validate=_validate_non_conformity,
    ),
    TableDef(
        "categories", "Categories",
        (
            Column("code", "Code", required=True),
            Column("name", "Name"),
            Column("multiplier", "Multiplier", "real", required=True,
                   note="VFI = severity x multiplier x (count / 6 x 100) x 5. v2: H = 1, L = 0.1."),
        ),
        note="The VFI categories of the non-conformities.",
        validate=_validate_category, order_by="code",
    ),
    TableDef(
        "logs", "Logs",
        (
            Column("date", "Date (UTC)", readonly=True),
            Column("device_serial_code", "Device", readonly=True),
            Column("device_ip", "IP", readonly=True),
            Column("details", "Details", readonly=True),
        ),
        note="One row per report fetched from a device.",
        order_by="id DESC", can_create=False, can_edit=False,
    ),
]

ACTIONS = [
    {"id": "check", "label": "Check settings", "kind": "post", "endpoint": "/api/check",
     "note": "Checks the workbooks, groups and specifications, and finds each device on the network."},
    {"id": "import-device", "label": "Import device file", "kind": "upload", "endpoint": "/api/import-device",
     "note": "The .json file downloaded from a server's settings page (identity + TLS certificate)."},
]


def check_settings(_body: dict) -> dict:
    lines = []

    def report(ok: bool, text: str) -> None:
        lines.append(f"{'OK  ' if ok else 'FIX '} {text}")

    with closing(connect_to_database()) as connection:
        for key, must_exist, kind in (
            (CONFIG_MONITORING_WORKBOOK, True, "file"), (CONFIG_REPORT_WORKBOOK, True, "file"),
            (CONFIG_ANOMALY_WORKBOOK, False, "file"), (CONFIG_ARCHIVE_FOLDER, False, "folder"),
        ):
            value = get_configuration(connection, key)
            if value is None:
                report(False, f"{key} is empty")
                continue
            path = Path(value).expanduser()
            if key == CONFIG_ANOMALY_WORKBOOK and path.suffix.lower() != ".xlsx":
                report(False, f"{key}: {path} must be an .xlsx file path")
            elif kind == "file" and path.is_file():
                report(True, f"{key}: {path}")
            elif kind == "file" and not must_exist and path.parent.is_dir():
                report(True, f"{key}: {path} (will be created on the first anomaly)")
            elif kind == "folder" and (path.is_dir() or (not path.exists() and path.parent.is_dir())):
                report(True, f"{key}: {path}")
            else:
                report(False, f"{key}: {path} doesn't exist")
        report(is_excel_available(), "Microsoft Excel and pywin32 are installed" if is_excel_available()
               else "Microsoft Excel or pywin32 is missing")

        bind_ip = get_configuration(connection, CONFIG_CLIENT_BIND_IP)
        devices = list_devices(connection)
        report(bool(devices), f"{len(devices)} device(s)")
        for device in devices:
            label = device.name or device.serial_code or f"#{device.id}"
            missing = [name for name in ("mac_address", "certificate", "plant", "building", "unit", "bagian")
                       if not getattr(device, name)]
            if missing:
                report(False, f"device {label}: missing {', '.join(missing)}. Import its device file")
                continue
            try:
                last_id = check_last_response_id(device.last_response_id, label)
                report(True, f"device {label}: last ID tanggapan {last_id or '(none yet)'}")
            except ConfigurationError as error:
                report(False, str(error))
            ip_address = find_ip_address(device.mac_address, bind_ip)
            report(ip_address is not None, f"device {label}: MAC {device.mac_address} " + (
                f"is at {ip_address}:{device.port or SERVER_DEFAULT_PORT}" if ip_address else
                "wasn't found. Check that the device is on and on the same network as this PC"))

        catalog = Catalog.load(connection)
        report(bool(catalog.groups), f"{len(catalog.groups)} group(s)")
        today = date.today()
        for group in catalog.groups:
            specification = catalog.specification_for(group, today)
            report(specification is not None,
                   f"group {group.group_name}: brand {group.brand.code}, model {group.model or '-'}, "
                   + ("specification valid today" if specification else "NO specification valid today"))
        try:
            defects = catalog.defects_on(today)
            report(bool(defects), f"{len(defects)} non-conformities valid today")
        except ConfigurationError as error:
            report(False, str(error))
    unknown = find_unknown_fields()
    report(not unknown, "report_settings.py output columns" + (f": unknown fields {unknown}" if unknown else ""))
    return {"ok": True, "lines": lines}


def import_device_file(body: dict) -> dict:
    try:
        data = json.loads(body.get("content") or "")
    except json.JSONDecodeError as error:
        raise SettingsError(f"The file isn't valid JSON: {error}") from error
    if not isinstance(data, dict) or data.get("format") != DEVICE_FILE_FORMAT:
        raise SettingsError("This isn't a device file. Download it from the server's settings page.")
    serial_code = str(data.get("serial_code") or "").strip()
    if not serial_code:
        raise SettingsError("The device file has no serial code. Set it on the server's settings page first.")

    with closing(connect_to_database()) as connection, transaction(connection):
        existing = find_device_by_serial_code(connection, serial_code)
        mac_address = data.get("mac_address") or (existing.mac_address if existing else None)
        if not mac_address:
            raise SettingsError("The device file has no MAC address. Update the server app, then download the "
                                "device file again from its settings page.")
        try:
            device = Device(
                id=existing.id if existing else None,
                name=data.get("name") or "",
                serial_code=serial_code,
                mac_address=mac_address,
                port=data.get("port") or (existing.port if existing else None),
                plant=data.get("plant") or "",
                building=data.get("building") or "",
                unit=data.get("unit") or "",
                bagian=data.get("bagian") or "",
                certificate=data.get("certificate"),
                last_response_id=existing.last_response_id if existing else None,
            )
        except (TypeError, ValueError) as error:
            raise SettingsError(f"The device file has an invalid value: {error}") from error
        device_id = save_device(connection, device)
    action = "Updated" if existing else "Added"
    return {"ok": True, "message": f"{action} device {device.name or serial_code} (#{device_id}) "
                                   f"with MAC address {device.mac_address}."}


def create_crud() -> Crud:
    return Crud(connect=connect_to_database, tables=TABLES, parse_real=round_calculated, actions=ACTIONS)


PAGE_TITLE = f"{APP_NAME} - client settings"
POST_ROUTES = {"/api/check": check_settings, "/api/import-device": import_device_file}
