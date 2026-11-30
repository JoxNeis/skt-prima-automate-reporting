"""Checks the server's response (rows of the summary_report view) and turns each sample into
a calculated record, before any file is touched."""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any

from client.brands import BRAND_CONFIG_LABEL, Brand, find_brand_of_model
from client.calculation import calculate_record, warn_about_unknown_lookups
from client.configuration import CLIENT_CONFIG_LABEL, CONFIG_GROUP_MODELS, ClientConfig
from client.errors import ConfigurationError, InvalidInputError, SubmissionTimestampError
from client.report_settings import (
    DEFECTS,
    UNIT_SERVER_CONFIG_KEY,
    VIEW_CW,
    VIEW_GROUP_ID,
    VIEW_GROUP_NAME,
    VIEW_SET_SAMPLE,
    VIEW_START,
    VIEW_UB,
    VIEW_UH,
    VIEW_WORKER_ID,
)
from client.response_ids import assign_response_ids
from client.values import LOCAL_TIMEZONE_NAME, ensure_excel_safe_text, is_missing, normalize_source_key
from managers.environment_manager import ENV_REPORT_JSON_PATH

LOGGER = logging.getLogger(__name__)

RESPONSE_SERVER_CONFIG_KEY = "server_config"
SERVER_CONFIG_PLANT = "PLANT"
SERVER_CONFIG_LOKASI = "LOKASI"
SERVER_CONFIG_BAGIAN = "BAGIAN"
SERVER_CONFIG_KEYS = (SERVER_CONFIG_PLANT, SERVER_CONFIG_LOKASI, SERVER_CONFIG_BAGIAN)
SERVER_CONFIG_MACHINE_NAME = "MACHINE_NAME"
SERVER_CONFIG_MACHINE_SERIAL_CODE = "MACHINE_SERIAL_CODE"

REQUIRED_VIEW_COLUMNS = (
    VIEW_WORKER_ID,
    VIEW_START,
    VIEW_SET_SAMPLE,
    VIEW_GROUP_ID,
    VIEW_GROUP_NAME,
    *VIEW_CW,
    *VIEW_UB,
    *VIEW_UH,
    *(defect.view_column for defect in DEFECTS.values()),
)


@dataclass(frozen=True)
class ServerConfig:
    """Where the server device is, and which device it is, from "server_config" in the response."""

    plant: str
    lokasi: str
    bagian: str
    unit: str
    machine_name: str | None = None
    machine_serial_code: str | None = None


@dataclass(frozen=True)
class PreparedRecords:
    """The validated and calculated report, ready to write. Each record has its response ID."""

    records: list[dict[str, Any]]
    submission_datetime: datetime
    server: ServerConfig
    models: list[str]


def load_input_data(input_json_path: Path) -> dict[str, Any]:
    """Loads a saved report JSON and checks its structure."""
    if not input_json_path.is_file():
        raise InvalidInputError(
            f"The report JSON {input_json_path} was not found. Check {ENV_REPORT_JSON_PATH} "
            "in .env, or pass the file path."
        )

    try:
        response = json.loads(input_json_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise InvalidInputError(f"{input_json_path} isn't valid JSON: {error}") from error
    except (OSError, UnicodeDecodeError) as error:
        raise InvalidInputError(f"{input_json_path} can't be read: {error}") from error

    validate_input_structure(response, input_json_path)
    return response


def validate_input_structure(response: Any, source: Path | str) -> None:
    """Raises InvalidInputError unless the response has the shape the server sends."""
    if not isinstance(response, dict):
        raise InvalidInputError(f"{source} must contain a JSON object.")

    status = response.get("status")
    if status != "ok":
        detail = response.get("message", "no message")
        raise InvalidInputError(f"{source} has status {status!r}, not 'ok' ({detail}).")

    read_server_config(response, source)

    report = response.get("report")
    if not isinstance(report, dict):
        raise InvalidInputError(f"{source} has no 'report' object.")

    samples = report.get("samples")
    if not isinstance(samples, list):
        raise InvalidInputError(f"{source} has no 'report.samples' list.")

    for index, sample in enumerate(samples, start=1):
        if not isinstance(sample, dict):
            raise InvalidInputError(f"Sample {index} in {source} isn't a JSON object.")

    sample_count = report.get("sample_count")
    if sample_count is not None and sample_count != len(samples):
        raise InvalidInputError(
            f"{source} says sample_count is {sample_count}, but it has {len(samples)} samples. "
            "The file may be incomplete."
        )


def read_server_config(response: dict[str, Any], source: Path | str = "The server response") -> ServerConfig:
    """Returns PLANT, LOKASI, BAGIAN and the unit from the response's "server_config"."""
    values = response.get(RESPONSE_SERVER_CONFIG_KEY)
    if not isinstance(values, dict):
        raise InvalidInputError(
            f"{source} has no '{RESPONSE_SERVER_CONFIG_KEY}' object. Update the server, so it "
            "sends PLANT, LOKASI and BAGIAN from its server-config.json."
        )

    def require_text(key: str) -> str:
        value = values.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InvalidInputError(
                f"{key} in '{RESPONSE_SERVER_CONFIG_KEY}' of {source} must be non-empty text. "
                "Check server-config.json on the server."
            )
        ensure_excel_safe_text(value, f"{key} in '{RESPONSE_SERVER_CONFIG_KEY}' of {source}")
        return value.strip()

    def optional_text(key: str) -> str | None:
        value = values.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if not isinstance(value, str):
            raise InvalidInputError(f"{key} in '{RESPONSE_SERVER_CONFIG_KEY}' of {source} must be text.")
        ensure_excel_safe_text(value, f"{key} in '{RESPONSE_SERVER_CONFIG_KEY}' of {source}")
        return value.strip()

    return ServerConfig(
        plant=require_text(SERVER_CONFIG_PLANT),
        lokasi=require_text(SERVER_CONFIG_LOKASI),
        bagian=require_text(SERVER_CONFIG_BAGIAN),
        unit=require_text(UNIT_SERVER_CONFIG_KEY),
        machine_name=optional_text(SERVER_CONFIG_MACHINE_NAME),
        machine_serial_code=optional_text(SERVER_CONFIG_MACHINE_SERIAL_CODE),
    )


def normalize_source_record(raw_sample: dict[str, Any], sample_number: int) -> dict[str, Any]:
    """Returns the sample with normalized keys. Raises InvalidInputError if a view column is missing."""
    values: dict[str, Any] = {}
    labels: dict[str, str] = {}
    for raw_key, value in raw_sample.items():
        key = normalize_source_key(raw_key)
        if not key:
            raise InvalidInputError(f"Sample {sample_number} has a field with no usable name: {raw_key!r}")
        if key in values:
            raise InvalidInputError(
                f"Sample {sample_number} has fields {labels[key]!r} and {raw_key!r}, "
                "which mean the same field."
            )
        if isinstance(value, str):
            ensure_excel_safe_text(value, f"Sample {sample_number}, field {raw_key!r}")
        values[key] = value
        labels[key] = raw_key.strip()

    missing = [column for column in REQUIRED_VIEW_COLUMNS if normalize_source_key(column) not in values]
    if missing:
        raise InvalidInputError(
            f"Sample {sample_number} is missing these fields: {', '.join(missing)}. "
            "The summary_report view may have changed; check VIEW COLUMNS in client/report_settings.py."
        )
    return values


def parse_submission_datetime(value: Any, local_timezone: tzinfo) -> datetime:
    """Parses an ISO 8601 timestamp and returns it in the local time zone."""
    if not isinstance(value, str) or not value.strip():
        raise SubmissionTimestampError(
            f"The submission timestamp 'responded_at' must be ISO 8601 text, not {value!r}."
        )
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as error:
        raise SubmissionTimestampError(
            f"The submission timestamp 'responded_at' isn't a valid ISO 8601 time: {value!r}"
        ) from error

    if parsed.tzinfo is None:
        LOGGER.warning(
            "The submission timestamp %s has no time zone, so it's taken as %s time.",
            value,
            LOCAL_TIMEZONE_NAME,
        )
        return parsed.replace(tzinfo=local_timezone)
    return parsed.astimezone(local_timezone)


def resolve_submission_datetime(
    response: dict[str, Any],
    local_timezone: tzinfo,
    current_time: datetime | None = None,
) -> datetime:
    """Returns the report's submission time in the local time zone."""
    value = response.get("responded_at")
    if value is not None:
        return parse_submission_datetime(value, local_timezone)

    if current_time is None:
        current_time = datetime.now(local_timezone)
    elif current_time.tzinfo is None:
        raise SubmissionTimestampError("current_time must include a time zone.")

    LOGGER.warning(
        "The report has no 'responded_at' timestamp. Using the current time instead: %s",
        current_time.astimezone(local_timezone).isoformat(),
    )
    return current_time.astimezone(local_timezone)


def find_sample_models(samples: list[dict[str, Any]], client_config: ClientConfig) -> list[tuple[Brand, str]]:
    """Returns (brand, model) of each normalized sample, from its group's entry in GROUP_MODELS."""
    group_key = normalize_source_key(VIEW_GROUP_NAME)
    found: list[tuple[Brand, str]] = []
    unmapped: dict[str, None] = {}
    for number, sample in enumerate(samples, start=1):
        group_name = sample.get(group_key)
        if not isinstance(group_name, str) or is_missing(group_name):
            raise InvalidInputError(f"Sample {number} has no {VIEW_GROUP_NAME}, so its model is unknown.")
        model = client_config.find_model(group_name)
        if model is None:
            unmapped.setdefault(" ".join(group_name.split()))
            continue
        brand_and_model = find_brand_of_model(client_config.brands, model)
        if brand_and_model is None:
            raise ConfigurationError(f"The model {model!r} of the group {group_name!r} isn't in {BRAND_CONFIG_LABEL}.")
        found.append(brand_and_model)
    if unmapped:
        raise ConfigurationError(
            f"These groups aren't in {CONFIG_GROUP_MODELS} of {CLIENT_CONFIG_LABEL}, so their model "
            f"is unknown: {', '.join(unmapped)}. Add each group with its model (client-setting.bat), "
            "then run it again. Nothing was written."
        )
    return found


def build_metadata(server: ServerConfig, submission_datetime: datetime) -> dict[str, Any]:
    """Returns the fields that are the same for every sample in the report."""
    return {
        "submitted_at": submission_datetime.replace(tzinfo=None),
        "plant": server.plant,
        "lokasi": server.lokasi,
        "unit": server.unit,
        "bagian": server.bagian,
        "machine_name": server.machine_name,
        "machine_serial_code": server.machine_serial_code,
    }


def prepare_records(
    response: dict[str, Any],
    client_config: ClientConfig,
    local_timezone: tzinfo,
    current_time: datetime | None = None,
    last_response_id: str | None = None,
) -> PreparedRecords:
    """Validates and calculates every sample, before any file is touched."""
    submission_datetime = resolve_submission_datetime(response, local_timezone, current_time)
    server = read_server_config(response)
    if server.machine_name is None or server.machine_serial_code is None:
        LOGGER.warning(
            "The report doesn't say which server device sent it (%s and %s in the server's "
            "server-config.json). Update the server.",
            SERVER_CONFIG_MACHINE_NAME, SERVER_CONFIG_MACHINE_SERIAL_CODE,
        )
    metadata = build_metadata(server, submission_datetime)

    samples = [
        normalize_source_record(raw_sample, sample_number)
        for sample_number, raw_sample in enumerate(response["report"]["samples"], start=1)
    ]
    sample_models = find_sample_models(samples, client_config)
    records = [
        calculate_record(sample, brand, model, metadata, local_timezone)
        for sample, (brand, model) in zip(samples, sample_models)
    ]
    warn_about_unknown_lookups(records)

    records = assign_response_ids(records, last_response_id, submission_datetime.date())
    models = list(dict.fromkeys(model for _, model in sample_models))
    return PreparedRecords(records, submission_datetime, server, models)
