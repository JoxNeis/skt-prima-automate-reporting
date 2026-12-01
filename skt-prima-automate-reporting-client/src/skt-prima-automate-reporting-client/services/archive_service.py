"""The archive: one new workbook per report date and Set Sample, named
PLANT_GEDUNG_UNIT_YYMMDD(report date)_YYMMDDHHMMSS(archive created)_SS(set sample)_NNN(sequence).xlsx

Archives are never deleted, even when a later step fails: they are the raw record of what the
device sent, and a retry simply writes new ones (with a new creation time).
"""
import logging
import re
from datetime import datetime
from pathlib import Path

from report_settings import (
    ARCHIVE_COLUMNS,
    ARCHIVE_FILE_NAME,
    ARCHIVE_SHEET_NAME,
    ARCHIVE_SUBFOLDER,
    ARCHIVE_TABLE_NAME,
    ARCHIVE_TABLE_STYLE,
)
from services.excel_service import create_new_workbook
from utils.errors import ArchiveCollisionError, ArchiveCreationError, ConfigurationError, ReportError
from utils.name_utils import clean_name_part

log = logging.getLogger(__name__)


class _SequenceMarker:
    """Stands in for {sequence} while the name is built, to find where the number goes."""

    MARK = "\x00"

    def __init__(self) -> None:
        self.format_spec = ""

    def __format__(self, format_spec: str) -> str:
        self.format_spec = format_spec
        return self.MARK


def build_archive_path(archive_folder: Path, record: dict, created: datetime) -> Path:
    """The next free archive path for this device, report date, creation time and Set Sample."""
    report_date = record["inspection_date"]
    iso_year, iso_week, _ = report_date.isocalendar()
    values = {
        "plant": clean_name_part(record["plant"], "plant"),
        "building": clean_name_part(record["building"], "building"),
        "unit": clean_name_part(record["unit"], "unit"),
        "report_date": report_date,
        "created": created,
        "iso_year": iso_year,
        "iso_week": iso_week,
        "set_sample": record["set_sample"],
    }
    folder = archive_folder / ARCHIVE_SUBFOLDER.format(**values)
    marker = _SequenceMarker()
    name = ARCHIVE_FILE_NAME.format(**values, sequence=marker)
    if name.count(_SequenceMarker.MARK) != 1:
        raise ConfigurationError("ARCHIVE_FILE_NAME in report_settings.py must contain {sequence} once.")
    prefix, suffix = name.split(_SequenceMarker.MARK)

    pattern = re.compile(rf"{re.escape(prefix)}(\d+){re.escape(suffix)}", re.IGNORECASE)
    existing = (
        [int(match[1]) for file in folder.iterdir() if (match := pattern.fullmatch(file.name))]
        if folder.is_dir()
        else []
    )
    sequence = max(existing, default=0) + 1
    width = re.fullmatch(r"0?(\d*)d?", marker.format_spec)
    if width and width[1] and len(str(sequence)) > int(width[1]):
        raise ArchiveCollisionError(f"{folder} has no sequence number left for {prefix}...{suffix}.")
    return folder / f"{prefix}{format(sequence, marker.format_spec)}{suffix}"


def group_for_archive(records: list) -> dict:
    """{(report date, set sample): records}, in date then Set Sample order."""
    groups: dict = {}
    for record in records:
        groups.setdefault((record["inspection_date"], record["set_sample"]), []).append(record)
    return dict(sorted(groups.items()))


def create_archives(archive_folder: Path, records: list, created: datetime, on_file=None) -> list:
    """Write one archive per report date and Set Sample. Returns the paths written.

    Raises ArchiveCreationError (or ConfigurationError) if one can't be written; archives already
    written are kept.
    """
    paths = []
    try:
        groups = group_for_archive(records)
        for number, group_records in enumerate(groups.values(), start=1):
            path = build_archive_path(archive_folder, group_records[0], created)
            if on_file is not None:
                on_file(number - 1, len(groups), path.name)
            create_new_workbook(
                path, ARCHIVE_SHEET_NAME, ARCHIVE_TABLE_NAME, ARCHIVE_TABLE_STYLE, ARCHIVE_COLUMNS, group_records
            )
            paths.append(path)
            log.info("ARCHIVE_SAVED: %s (%d rows)", path, len(group_records))
    except ConfigurationError:
        raise
    except (ReportError, OSError, ValueError) as error:
        raise ArchiveCreationError(
            f"An archive couldn't be created in {archive_folder}: {error}. Nothing was appended "
            f"(archives already written are kept: {', '.join(map(str, paths)) or 'none'})."
        ) from error
    return paths
