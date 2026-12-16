import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from typing import Any, Callable, Optional

from dao.catalog_dao import list_groups, list_non_conformities, list_specifications
from models.Device import Device
from models.Group import Group
from models.Specification import Specification
from report_settings import (
    ROW_UUID_FIELD,
    ROW_UUID_FORMAT,
    VIEW_CW,
    VIEW_GROUP_ID,
    VIEW_GROUP_NAME,
    VIEW_SET_SAMPLE,
    VIEW_START,
    VIEW_UB,
    VIEW_UH,
    VIEW_WORKER_ID,
    Defect,
)
from services.calculation_service import calculate_record, parse_view_datetime, warn_about_unknown_lookups
from utils.errors import ConfigurationError, InvalidInputError
from utils.name_utils import clean_name_part
from utils.validation_utils import RESPONSE_ID_PATTERN
from utils.value_utils import ensure_excel_safe_text, is_missing, normalize_header_name, normalize_source_key

log = logging.getLogger(__name__)

RESPONSE_ID_KEY = "response_id"
BASE_VIEW_COLUMNS = (
    VIEW_WORKER_ID, VIEW_START, VIEW_SET_SAMPLE, VIEW_GROUP_ID, VIEW_GROUP_NAME, *VIEW_CW, *VIEW_UB, *VIEW_UH,
)


@dataclass
class Catalog:
    groups: list
    specifications: dict
    non_conformities: list
    _by_name: dict = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self._by_name = {normalize_header_name(group.group_name): group for group in self.groups}

    @classmethod
    def load(cls, connection: sqlite3.Connection) -> "Catalog":
        try:
            return cls(list_groups(connection), list_specifications(connection), list_non_conformities(connection))
        except ValueError as error:
            raise ConfigurationError(str(error)) from error

    def find_group(self, group_name: str) -> Optional[Group]:
        return self._by_name.get(normalize_header_name(group_name))

    def specification_for(self, group: Group, day: date) -> Optional[Specification]:
        for specification in self.specifications.get(group.brand.id, []):
            if specification.is_valid_on(day):
                return specification
        return None

    def defects_on(self, day: date) -> list:
        defects = []
        for item in self.non_conformities:
            if not item.is_valid_on(day):
                continue
            if not item.view_column:
                raise ConfigurationError(
                    f"Non-conformity {item.code!r} has no view column. Set it on the settings page."
                )
            defects.append(Defect(item.code, item.view_column, item.severity_point, item.category.multiplier))
        return defects


@dataclass(frozen=True)
class PreparedRecords:
    records: list
    submission_datetime: datetime
    models: list
    row_sequences: dict = field(default_factory=dict)


def validate_report_data(data: Any) -> list:
    if not isinstance(data, dict):
        raise InvalidInputError("The server's data must be a JSON object.")
    report = data.get("report")
    if not isinstance(report, dict):
        raise InvalidInputError("The server's data has no 'report' object.")
    samples = report.get("samples")
    if not isinstance(samples, list):
        raise InvalidInputError("The server's data has no 'report.samples' list.")
    for index, sample in enumerate(samples, start=1):
        if not isinstance(sample, dict):
            raise InvalidInputError(f"Sample {index} isn't a JSON object.")
    sample_count = report.get("sample_count")
    if sample_count is not None and sample_count != len(samples):
        raise InvalidInputError(
            f"The report says sample_count is {sample_count}, but it has {len(samples)} samples."
        )
    return samples


def check_device(device: Device, data: dict) -> None:
    missing = [name for name in ("plant", "building", "unit", "bagian") if not getattr(device, name)]
    if missing:
        raise ConfigurationError(
            f"Device {device.name or device.serial_code or device.id!r} has no {', '.join(missing)}. "
            "Import the device file from its server again, or fill them in on the settings page."
        )
    for name in ("plant", "building", "unit", "name"):
        ensure_excel_safe_text(getattr(device, name), f"Device {name}")
    sent = (data.get("device") or {}).get("serial_code") if isinstance(data, dict) else None
    if sent and device.serial_code and str(sent).strip().casefold() != device.serial_code.casefold():
        log.warning(
            "%s answered as device %r, not %r. Check its MAC address on the settings page.",
            device.ip_address, sent, device.serial_code,
        )


def parse_submission_datetime(value: Any, local_timezone: tzinfo, current_time: Optional[datetime]) -> datetime:
    if value is None:
        now = current_time or datetime.now(local_timezone)
        log.warning("The report has no 'responded_at'. Using the current time: %s", now.isoformat())
        return now.astimezone(local_timezone)
    if not isinstance(value, str) or not value.strip():
        raise InvalidInputError(f"'responded_at' must be ISO 8601 text, not {value!r}.")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as error:
        raise InvalidInputError(f"'responded_at' isn't a valid ISO 8601 time: {value!r}") from error
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=local_timezone)
    return parsed.astimezone(local_timezone)


def build_metadata(device: Device, submission_datetime: datetime) -> dict:
    return {
        "submitted_at": submission_datetime.replace(tzinfo=None),
        "plant": device.plant,
        "lokasi": device.building,
        "building": device.building,
        "unit": device.unit,
        "bagian": device.bagian,
        "machine_name": device.name or None,
        "machine_serial_code": device.serial_code or None,
    }


def normalize_source_record(raw_sample: dict, sample_number: int) -> dict:
    values: dict = {}
    labels: dict = {}
    for raw_key, value in raw_sample.items():
        key = normalize_source_key(raw_key)
        if not key:
            raise InvalidInputError(f"Sample {sample_number} has a field with no usable name: {raw_key!r}")
        if key in values:
            raise InvalidInputError(
                f"Sample {sample_number} has fields {labels[key]!r} and {raw_key!r}, which mean the same field."
            )
        if isinstance(value, str):
            ensure_excel_safe_text(value, f"Sample {sample_number}, field {raw_key!r}")
        values[key] = value
        labels[key] = raw_key.strip()
    return values


def _require_columns(sample: dict, sample_number: int, defects: list) -> None:
    required = (*BASE_VIEW_COLUMNS, *(defect.view_column for defect in defects))
    missing = [column for column in required if normalize_source_key(column) not in sample]
    if missing:
        raise InvalidInputError(
            f"Sample {sample_number} is missing these fields: {', '.join(missing)}. The summary_report view "
            "may have changed; check VIEW COLUMNS in report_settings.py and the non-conformities' view columns."
        )


def prepare_records(
    data: dict,
    device: Device,
    catalog: Catalog,
    local_timezone: tzinfo,
    last_response_id: Optional[str] = None,
    current_time: Optional[datetime] = None,
    load_row_numbers: Optional[Callable[[set], dict]] = None,
    on_sample: Optional[Callable[[int, int], None]] = None,
) -> PreparedRecords:
    raw_samples = validate_report_data(data)
    check_device(device, data)
    submission_datetime = parse_submission_datetime(data.get("responded_at"), local_timezone, current_time)
    metadata = build_metadata(device, submission_datetime)

    group_key = normalize_source_key(VIEW_GROUP_NAME)
    records, unmapped, no_spec = [], {}, {}
    for number, raw_sample in enumerate(raw_samples, start=1):
        sample = normalize_source_record(raw_sample, number)
        group_name = sample.get(group_key)
        if not isinstance(group_name, str) or is_missing(group_name):
            raise InvalidInputError(f"Sample {number} has no {VIEW_GROUP_NAME}, so its brand is unknown.")
        group = catalog.find_group(group_name)
        if group is None:
            unmapped.setdefault(" ".join(group_name.split()))
            continue
        day = parse_view_datetime(sample.get(normalize_source_key(VIEW_START)), local_timezone,
                                  f"Sample {number}: {VIEW_START}").date()
        specification = catalog.specification_for(group, day)
        if specification is None:
            no_spec.setdefault(f"{group.brand.name or group.brand.code} on {day.isoformat()}")
            continue
        defects = catalog.defects_on(day)
        _require_columns(sample, number, defects)
        records.append(calculate_record(sample, group, specification, defects, metadata, local_timezone))
        if on_sample is not None:
            on_sample(number, len(raw_samples))

    if unmapped:
        raise ConfigurationError(
            f"These groups aren't in the groups table, so their brand is unknown: {', '.join(unmapped)}. "
            "Add each group with its brand on the settings page, then run again. Nothing was written."
        )
    if no_spec:
        raise ConfigurationError(
            f"These brands have no specification valid on the inspection date: {', '.join(no_spec)}. "
            "Add one on the settings page. Nothing was written."
        )
    warn_about_unknown_lookups(records)
    records = assign_response_ids(records, last_response_id, submission_datetime.date())
    records, row_sequences = assign_row_uuids(records, load_row_numbers or (lambda keys: {key: 0 for key in keys}))
    models = list(dict.fromkeys(record["model"] for record in records))
    return PreparedRecords(records, submission_datetime, models, row_sequences)


def row_uuid_key(record: dict) -> tuple:
    return (clean_name_part(record["plant"], "plant"), clean_name_part(record["unit"], "unit"),
            record["inspection_date"])


def assign_row_uuids(records: list, load_row_numbers: Callable[[set], dict]) -> tuple:
    keys = {row_uuid_key(record) for record in records}
    numbers = dict(load_row_numbers(keys))
    result = []
    for record in records:
        key = row_uuid_key(record)
        numbers[key] = numbers.get(key, 0) + 1
        plant, unit, report_date = key
        result.append({**record, ROW_UUID_FIELD: ROW_UUID_FORMAT.format(
            plant=plant, unit=unit, report_date=report_date, number=numbers[key])})
    return result, {key: numbers[key] for key in keys}


def format_response_id(submission_date: date, number: int) -> str:
    return f"{submission_date:%y%m%d}{number:03d}"


def check_last_response_id(value: Optional[str], device_label: str = "") -> Optional[str]:
    if value is None or not str(value).strip():
        return None
    if RESPONSE_ID_PATTERN.fullmatch(value.strip()) is None:
        where = f" of device {device_label}" if device_label else ""
        raise ConfigurationError(
            f"The last ID tanggapan{where} {value!r} isn't an ID such as \"261106003\". Set it to the "
            "device's last ID tanggapan in SKT DATABASE IPC on the settings page (Devices)."
        )
    return value.strip()


def assign_response_ids(records: list, last_response_id: Optional[str], submission_date: date) -> list:
    prefix = submission_date.strftime("%y%m%d")
    last_number = 0
    if last_response_id is not None:
        match = RESPONSE_ID_PATTERN.fullmatch(last_response_id)
        if match is not None and match[1] == prefix:
            last_number = int(match[2])
    return [
        {RESPONSE_ID_KEY: format_response_id(submission_date, last_number + offset), **record}
        for offset, record in enumerate(records, start=1)
    ]
