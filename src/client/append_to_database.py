"""Calculates the server's quality report, archives it, then appends it to the two output
workbooks. Runs on the client."""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from client.archive import build_archive_path, create_archive_workbook
from client.configuration import (
    CLIENT_CONFIG_FILE,
    ENV_FILE,
    OUTPUT_DATABASE_IPC,
    OUTPUT_MONITORING_PLANT,
    OUTPUT_WORKBOOK_LABELS,
    PROJECT_ROOT,
    ClientConfig,
    load_client_configuration,
    read_report_json_path,
    resolve_project_path,
    validate_output_files,
    warn_about_moved_env_settings,
)
from client.errors import (
    AppendDatabaseError,
    ArchiveCreationError,
    ConfigurationError,
    LastResponseSaveError,
    PartialAppendError,
    PostAppendError,
)
from client.excel_database import ExcelApplication, append_records, open_output_sheet, save_workbook
from client.report_conversion import PreparedRecords, load_input_data, prepare_records, validate_input_structure
from client.report_settings import (
    DATABASE_IPC_COLUMNS,
    DATABASE_IPC_SHEET,
    MONITORING_PLANT_COLUMNS,
    MONITORING_PLANT_SHEET,
)
from client.response_ids import (
    LAST_RESPONSE_ID_KEY,
    RESPONSE_ID_KEY,
    find_last_response_file,
    load_last_response_id,
    save_last_response_id,
)
from client.values import get_local_timezone
from managers.environment_manager import ENV_REPORT_JSON_PATH

LOGGER = logging.getLogger(__name__)

__all__ = [
    "AppendDatabaseError",
    "AppendResult",
    "PostAppendError",
    "append_data_to_excel_database",
    "append_response_to_database",
]

OUTPUT_WORKBOOKS = {
    OUTPUT_MONITORING_PLANT: (MONITORING_PLANT_SHEET, MONITORING_PLANT_COLUMNS),
    OUTPUT_DATABASE_IPC: (DATABASE_IPC_SHEET, DATABASE_IPC_COLUMNS),
}


@dataclass(frozen=True)
class AppendedRows:
    """The rows written to one output workbook."""

    label: str
    workbook_path: Path
    worksheet_name: str
    first_row: int
    last_row: int


@dataclass(frozen=True)
class AppendResult:
    """What the run did."""

    appended_row_count: int
    archive_paths: list[Path]
    set_samples: list[int]
    submission_datetime: datetime
    appended: list[AppendedRows] = field(default_factory=list)


def append_data_to_excel_database(
    input_json_path: Path | str | None = None,
    *,
    env_file: Path = ENV_FILE,
    client_config_file: Path = CLIENT_CONFIG_FILE,
    project_root: Path = PROJECT_ROOT,
    current_time: datetime | None = None,
) -> AppendResult:
    """Processes a saved report JSON file: archives it and appends it to both workbooks."""
    client_config = _load_settings(env_file, client_config_file, project_root)
    if input_json_path is not None:
        json_path = resolve_project_path(input_json_path, project_root)
    else:
        json_path = read_report_json_path(env_file, project_root)
        if json_path is None:
            raise ConfigurationError(
                f"No report JSON was given. Set {ENV_REPORT_JSON_PATH} in {env_file}, "
                "or pass the file path."
            )

    LOGGER.info("Reading %s", json_path)
    response = load_input_data(json_path)
    return _process_response(response, client_config, current_time, find_last_response_file(project_root))


def append_response_to_database(
    response: dict[str, Any],
    *,
    env_file: Path = ENV_FILE,
    client_config_file: Path = CLIENT_CONFIG_FILE,
    project_root: Path = PROJECT_ROOT,
    current_time: datetime | None = None,
) -> AppendResult:
    """Processes a server response, as returned by send_request()."""
    client_config = _load_settings(env_file, client_config_file, project_root)
    validate_input_structure(response, "The server response")
    return _process_response(response, client_config, current_time, find_last_response_file(project_root))


def _load_settings(env_file: Path, client_config_file: Path, project_root: Path) -> ClientConfig:
    """Loads config/client-config.json and checks both output workbooks exist."""
    warn_about_moved_env_settings(env_file)
    client_config = load_client_configuration(client_config_file, project_root)
    validate_output_files(client_config.output)
    return client_config


def _process_response(
    response: dict[str, Any],
    client_config: ClientConfig,
    current_time: datetime | None,
    last_response_file: Path,
) -> AppendResult:
    """1. calculate, 2. archive, 3. append to both workbooks, 4. save the last response ID."""
    local_timezone = get_local_timezone()
    prepared = prepare_records(
        response, client_config, local_timezone, current_time, load_last_response_id(last_response_file)
    )
    records = prepared.records
    LOGGER.info(
        "Submitted at %s by %s (%s), %d samples, models %s",
        prepared.submission_datetime.isoformat(), prepared.server.plant, prepared.server.unit,
        len(records), ", ".join(prepared.models) or "none",
    )
    if not records:
        LOGGER.info("The report has no samples. Nothing was archived or appended.")
        return AppendResult(0, [], [], prepared.submission_datetime)

    records_by_set_sample: dict[int, list[dict[str, Any]]] = {}
    for record in records:
        records_by_set_sample.setdefault(record["set_sample"], []).append(record)

    archive_paths = _create_archives(client_config.output.archive_folder, prepared, records_by_set_sample)
    try:
        appended = _append_to_workbooks(client_config, records)
    except PostAppendError:
        raise
    except BaseException:
        _delete_archives(archive_paths)
        raise

    last_id = records[-1][RESPONSE_ID_KEY]
    try:
        save_last_response_id(last_response_file, last_id, datetime.now(local_timezone))
        LOGGER.info("Saved the last response ID %s to %s", last_id, last_response_file)
    except OSError as error:
        raise LastResponseSaveError(
            f"The rows were appended to both workbooks, but {last_response_file} couldn't be updated: "
            f"{error}. Set {LAST_RESPONSE_ID_KEY} in it to {last_id!r} before the next report, or "
            "the ID tanggapan numbering will repeat. Don't process this report again.",
            [item.workbook_path for item in appended],
            len(records),
        ) from error

    return AppendResult(
        len(records), archive_paths, sorted(records_by_set_sample), prepared.submission_datetime, appended
    )


def _create_archives(
    archive_folder: Path,
    prepared: PreparedRecords,
    records_by_set_sample: dict[int, list[dict[str, Any]]],
) -> list[Path]:
    """Writes one archive per Set Sample. On failure, deletes those already written and raises."""
    archive_paths: list[Path] = []
    try:
        for set_sample, set_records in sorted(records_by_set_sample.items()):
            archive_path = build_archive_path(
                archive_folder, prepared.server.plant, prepared.server.unit,
                prepared.submission_datetime, set_sample,
            )
            create_archive_workbook(set_records, archive_path)
            archive_paths.append(archive_path)
            LOGGER.info("Archive of Set Sample %d saved to %s", set_sample, archive_path)
    except ConfigurationError:
        _delete_archives(archive_paths)
        raise
    except (AppendDatabaseError, OSError, ValueError) as error:
        _delete_archives(archive_paths)
        raise ArchiveCreationError(
            f"An archive couldn't be created in {archive_folder}: {error}. Nothing was appended."
        ) from error
    return archive_paths


def _append_to_workbooks(client_config: ClientConfig, records: list[dict[str, Any]]) -> list[AppendedRows]:
    """Appends the records to both workbooks in one hidden Excel, then saves both."""
    with ExcelApplication() as excel:
        targets = []
        for key, (sheet_name, columns) in OUTPUT_WORKBOOKS.items():
            target = open_output_sheet(
                excel, OUTPUT_WORKBOOK_LABELS[key], client_config.output.workbooks()[key], sheet_name, columns
            )
            targets.append((target, append_records(target, records)))

        saved: list[AppendedRows] = []
        for target, (first_row, last_row) in targets:
            try:
                save_workbook(target)
            except AppendDatabaseError as error:
                if not saved:
                    raise
                done = ", ".join(f"{item.label} ({item.workbook_path})" for item in saved)
                raise PartialAppendError(
                    f"The rows were appended to {done}, but {target.label} couldn't be saved: {error} "
                    f"Add the {len(records)} rows to {target.workbook_path} from the archive of this "
                    "report. Don't process this report again, or the other workbook gets them twice.",
                    [item.workbook_path for item in saved],
                    len(records),
                ) from error
            saved.append(AppendedRows(target.label, target.workbook_path, target.worksheet_name, first_row, last_row))
            LOGGER.info(
                "Appended %d rows (worksheet rows %d-%d) to %s in %s",
                len(records), first_row, last_row, target.worksheet_name, target.workbook_path,
            )
        return saved


def _delete_archives(archive_paths: list[Path]) -> None:
    for archive_path in archive_paths:
        try:
            archive_path.unlink(missing_ok=True)
            LOGGER.info("Deleted the archive %s, because nothing was appended.", archive_path)
        except OSError as error:
            LOGGER.warning("The archive %s couldn't be deleted: %s. Delete it by hand.", archive_path, error)
