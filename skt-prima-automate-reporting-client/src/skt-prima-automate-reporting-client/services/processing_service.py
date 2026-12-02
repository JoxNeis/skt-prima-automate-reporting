"""Processes one device's report on the client:

1. calculate every sample (record_service) - nothing is written if this fails
2. archive: one new workbook per report date and Set Sample (kept even if a later step fails)
3. append to SKT PRIMA MONITORING PLANT, SKT DATABASE IPC and, for anomalies, the ANOMALY
   workbook, in one hidden Excel, then save each
4. save the last ID tanggapan (configurations.last_response_id)

Raises ReportError when the report wasn't delivered (the client replies "failed", so the
server sends the same samples again next time). A PostAppendError means rows are already in
a workbook: the caller replies "success" so they aren't appended twice.
"""
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import CONFIG_ARCHIVE_FOLDER, CONFIG_LAST_RESPONSE_ID
from dao.configuration_dao import get_configuration, set_configuration
from dao.sequence_dao import last_numbers, save_last_numbers
from database.transaction import transaction
from models.Device import Device
from services.anomaly_service import ANOMALY_OUTPUT, ensure_anomaly_workbook, find_anomalies
from services.archive_service import create_archives
from services.excel_service import OutputTarget, append_records, open_output_sheet
from services.monitoring_service import MONITORING_OUTPUT
from services.pywin_service import ExcelApplication
from services.record_service import RESPONSE_ID_KEY, Catalog, check_last_response_id, prepare_records
from services.report_service import REPORT_OUTPUT
from utils.errors import (
    ConfigurationError,
    ExcelDatabaseError,
    LastResponseSaveError,
    PartialAppendError,
    WorkbookNotFoundError,
)
from utils.progress import NULL_PROGRESS
from utils.value_utils import get_local_timezone

log = logging.getLogger(__name__)

# The progress steps of processing one report (fetch_service puts the connection steps around them).
STEP_CALCULATE = "Calculating"
STEP_ARCHIVE = "Writing archives"
STEP_OPEN_EXCEL = "Opening workbooks"
STEP_APPEND = "Appending rows"
STEP_SAVE_WORKBOOKS = "Saving workbooks"
STEP_SAVE_IDS = "Saving IDs"
PROCESS_STEPS = [STEP_CALCULATE, STEP_ARCHIVE, STEP_OPEN_EXCEL, STEP_APPEND, STEP_SAVE_WORKBOOKS, STEP_SAVE_IDS]


@dataclass(frozen=True)
class AppendedRows:
    """The rows written to one output workbook."""

    label: str
    workbook_path: Path
    worksheet_name: str
    first_row: int
    last_row: int


@dataclass
class ProcessResult:
    """What processing one report did."""

    record_count: int = 0
    anomaly_count: int = 0
    archive_paths: list = field(default_factory=list)
    appended: list = field(default_factory=list)
    last_response_id: Optional[str] = None


def _configured_path(connection: sqlite3.Connection, key: str, label: str) -> Path:
    value = get_configuration(connection, key)
    if value is None:
        raise ConfigurationError(f"{key} ({label}) isn't set. Set it on the settings page.")
    return Path(value).expanduser()


def load_output_paths(connection: sqlite3.Connection) -> tuple:
    """(archive folder, {OutputTarget: workbook path}). Raises if a required workbook is missing.

    The anomaly workbook may be missing (it's created on the first anomaly) but its folder must exist.
    """
    archive_folder = _configured_path(connection, CONFIG_ARCHIVE_FOLDER, "archive folder")
    if archive_folder.exists() and not archive_folder.is_dir():
        raise WorkbookNotFoundError(f"{CONFIG_ARCHIVE_FOLDER} {archive_folder} isn't a folder.")
    paths = {}
    for target in (MONITORING_OUTPUT, REPORT_OUTPUT):
        path = _configured_path(connection, target.config_key, target.label)
        if not path.is_file():
            raise WorkbookNotFoundError(
                f"The {target.label} workbook {path} doesn't exist. Check {target.config_key} on the settings page."
            )
        paths[target] = path
    anomaly_path = _configured_path(connection, ANOMALY_OUTPUT.config_key, ANOMALY_OUTPUT.label)
    if anomaly_path.suffix.lower() != ".xlsx":
        raise WorkbookNotFoundError(
            f"The {ANOMALY_OUTPUT.label} workbook {anomaly_path} must be an .xlsx file path "
            f"(e.g. D:\\Reports\\anomalies.xlsx). Check {ANOMALY_OUTPUT.config_key} on the settings page."
        )
    if not anomaly_path.is_file() and not anomaly_path.parent.is_dir():
        raise WorkbookNotFoundError(
            f"The folder of the {ANOMALY_OUTPUT.label} workbook {anomaly_path} doesn't exist. "
            f"Check {ANOMALY_OUTPUT.config_key} on the settings page."
        )
    paths[ANOMALY_OUTPUT] = anomaly_path
    return archive_folder, paths


def process_report(
    connection: sqlite3.Connection,
    device: Device,
    data: dict,
    current_time: Optional[datetime] = None,
    progress=NULL_PROGRESS,
) -> ProcessResult:
    """Calculate, archive and append one report. See the module docstring for the steps.

    progress: a ProgressBar with the steps of PROCESS_STEPS (or NULL_PROGRESS).
    """
    progress.start(STEP_CALCULATE, "loading settings")
    local_timezone = get_local_timezone()
    archive_folder, paths = load_output_paths(connection)
    last_response_id = check_last_response_id(get_configuration(connection, CONFIG_LAST_RESPONSE_ID))

    prepared = prepare_records(
        data, device, Catalog.load(connection), local_timezone, last_response_id, current_time,
        load_row_numbers=lambda keys: last_numbers(connection, keys),
        on_sample=lambda done, total: progress.detail(f"{done}/{total} samples", done, total),
    )
    records = prepared.records
    log.info(
        "REPORT: device=%s samples=%d models=%s",
        device.serial_code or device.name, len(records), ", ".join(prepared.models) or "none",
    )
    result = ProcessResult(record_count=len(records))
    if not records:
        log.info("The report has no samples. Nothing was archived or appended.")
        return result

    created = (current_time or datetime.now(local_timezone)).replace(tzinfo=None)
    progress.start(STEP_ARCHIVE)
    result.archive_paths = create_archives(
        archive_folder, records, created,
        on_file=lambda done, total, name: progress.detail(f"{done}/{total} {name}", done, total),
    )

    anomalies = find_anomalies(records)
    result.anomaly_count = len(anomalies)
    batches = [(MONITORING_OUTPUT, records), (REPORT_OUTPUT, records)]
    if anomalies:
        ensure_anomaly_workbook(paths[ANOMALY_OUTPUT])
        batches.append((ANOMALY_OUTPUT, anomalies))
    try:
        result.appended = _append_to_workbooks(batches, paths, progress)
    except PartialAppendError:
        # Rows are in some workbooks: keep their IDs used, so they never repeat.
        _save_counters(connection, prepared, result)
        raise
    progress.start(STEP_SAVE_IDS)
    _save_counters(connection, prepared, result)
    return result


def _save_counters(connection: sqlite3.Connection, prepared, result: ProcessResult) -> None:
    """Save the last ID tanggapan and row UUID numbers, once rows reached a workbook."""
    last_id = prepared.records[-1][RESPONSE_ID_KEY]
    try:
        with transaction(connection):
            set_configuration(connection, CONFIG_LAST_RESPONSE_ID, last_id)
            save_last_numbers(connection, prepared.row_sequences)
    except sqlite3.Error as error:
        raise LastResponseSaveError(
            f"The rows were appended, but {CONFIG_LAST_RESPONSE_ID} and the row UUID numbers couldn't be saved: "
            f"{error}. Set {CONFIG_LAST_RESPONSE_ID} to {last_id!r} on the settings page before the next report, "
            "or the IDs will repeat.",
            [item.workbook_path for item in result.appended],
            len(prepared.records),
        ) from error
    result.last_response_id = last_id
    log.info("LAST_RESPONSE_ID: %s, row UUIDs up to %s", last_id,
             ", ".join(f"{plant}_{unit}_{day:%y%m%d}_{number:04d}"
                       for (plant, unit, day), number in sorted(prepared.row_sequences.items())))


def _append_to_workbooks(batches: list, paths: dict, progress=NULL_PROGRESS) -> list:
    """Append each batch to its workbook in one hidden Excel, then save them in order.

    Nothing is saved unless every workbook could be opened and written. If a save fails after
    another workbook was saved, raises PartialAppendError.
    """
    progress.start(STEP_OPEN_EXCEL, "starting Excel")
    with ExcelApplication() as excel:
        sheets = []
        for number, (target, rows) in enumerate(batches, start=1):
            progress.detail(f"{number}/{len(batches)} {target.label}", number - 1, len(batches))
            sheets.append((open_output_sheet(excel, target.label, paths[target], target.sheet_name, target.columns), rows))

        progress.start(STEP_APPEND)
        opened = []
        for number, (sheet, rows) in enumerate(sheets, start=1):
            progress.detail(f"{number}/{len(sheets)} {sheet.label} ({len(rows)} rows)", number - 1, len(sheets))
            opened.append((sheet, rows, append_records(sheet, rows)))

        progress.start(STEP_SAVE_WORKBOOKS)
        excel.calculate_automatically()
        saved = []
        for number, (sheet, rows, (first_row, last_row)) in enumerate(opened, start=1):
            progress.detail(f"{number}/{len(opened)} {sheet.label}", number - 1, len(opened))
            try:
                sheet.save()
            except ExcelDatabaseError as error:
                if not saved:
                    raise
                done = ", ".join(f"{item.label} ({item.workbook_path})" for item in saved)
                raise PartialAppendError(
                    f"The rows were appended to {done}, but {sheet.label} couldn't be saved: {error} "
                    f"Add the {len(rows)} rows to {sheet.workbook_path} from this report's archive. "
                    "The report is marked delivered so the saved workbooks don't get the rows twice.",
                    [item.workbook_path for item in saved],
                    len(rows),
                ) from error
            saved.append(AppendedRows(sheet.label, sheet.workbook_path, sheet.worksheet_name, first_row, last_row))
            log.info(
                "APPENDED: %d rows (worksheet rows %d-%d) to %s in %s",
                len(rows), first_row, last_row, sheet.worksheet_name, sheet.workbook_path,
            )
        return saved
