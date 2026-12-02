"""Anomalies: an inspection with any reading past its brand's anomaly tolerance
(specifications.*_anomaly_tolerance) is appended to the anomaly workbook.

Readings checked: BE = UB [1-6] (burn_end), ME = UH [1-6] (mouth_end),
CW = Avg CW [1] / 3 and Avg CW [2] / 3 (cigarette_weight). A metric whose anomaly tolerance is
empty is not checked.
"""
import logging
from pathlib import Path
from typing import Optional

from config import CONFIG_ANOMALY_WORKBOOK
from models.Specification import Specification
from report_settings import ANOMALY_COLUMNS, ANOMALY_SHEET, ANOMALY_TABLE_NAME, ARCHIVE_TABLE_STYLE
from services.calculation_service import SPECIFICATION_KEY
from services.excel_service import OutputTarget, create_new_workbook
from utils.number_utils import format_display
from utils.value_utils import to_nullable_float

log = logging.getLogger(__name__)

ANOMALY_OUTPUT = OutputTarget(
    label="ANOMALY",
    config_key=CONFIG_ANOMALY_WORKBOOK,
    sheet_name=ANOMALY_SHEET,
    columns=ANOMALY_COLUMNS,
)

# key: (label, record fields, Specification check, target attribute, anomaly tolerance attribute)
_METRICS = {
    "be": ("BE", [f"ub_{n}" for n in range(1, 7)], Specification.is_burn_end_anomaly,
           "burn_end", "burn_end_anomaly_tolerance"),
    "me": ("ME", [f"uh_{n}" for n in range(1, 7)], Specification.is_mouth_end_anomaly,
           "mouth_end", "mouth_end_anomaly_tolerance"),
    "cw": ("CW", ["avg_cw_1", "avg_cw_2"], Specification.is_cigarette_weight_anomaly,
           "cigarette_weight", "cigarette_weight_anomaly_tolerance"),
}


def find_anomaly(record: dict) -> Optional[dict]:
    """The record plus anomaly fields if any reading is past its anomaly tolerance, else None."""
    specification: Specification = record[SPECIFICATION_KEY]
    fields, labels = {}, []
    for key, (label, record_fields, is_anomaly, target, tolerance) in _METRICS.items():
        readings = [to_nullable_float(record.get(name)) for name in record_fields]
        bad = [value for value in readings if is_anomaly(specification, value)]
        fields[f"anomaly_{key}"] = ", ".join(format_display(value) for value in bad) or None
        fields[f"anomaly_target_{key}"] = getattr(specification, target)
        fields[f"anomaly_tolerance_{key}"] = getattr(specification, tolerance)
        if bad:
            labels.append(label)
    if not labels:
        return None
    return {**record, **fields, "anomaly": ", ".join(labels)}


def find_anomalies(records: list) -> list:
    """The anomalous records (with anomaly fields), in report order."""
    anomalies = [anomaly for record in records if (anomaly := find_anomaly(record)) is not None]
    if anomalies:
        log.info("ANOMALIES: %d of %d inspections", len(anomalies), len(records))
    return anomalies


def ensure_anomaly_workbook(path: Path) -> None:
    """Create the anomaly workbook (headers + empty table) if it doesn't exist yet."""
    if path.exists():
        return
    if not path.parent.is_dir():
        raise FileNotFoundError(f"The folder of the anomaly workbook {path} doesn't exist.")
    try:
        create_new_workbook(path, ANOMALY_SHEET, ANOMALY_TABLE_NAME, ARCHIVE_TABLE_STYLE, ANOMALY_COLUMNS, [])
    except PermissionError as error:
        raise PermissionError(
            f"The anomaly workbook {path} can't be created there (no permission). "
            "Choose a folder you can write to on the settings page."
        ) from error
    log.info("ANOMALY_WORKBOOK_CREATED: %s", path)
