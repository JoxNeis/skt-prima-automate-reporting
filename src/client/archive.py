"""Writes the archive of each report: one new workbook per Set Sample, with the calculated
records in the columns of ARCHIVE_COLUMNS (client/report_settings.py), like the template
SKT_PRIMA_PLANT_UNIT_YY_MM_DD_SS_NNNN.xlsx."""

import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from client.calculation import get_field_value
from client.errors import ArchiveCollisionError, ConfigurationError, TableHeaderError
from client.report_settings import (
    ARCHIVE_COLUMNS,
    ARCHIVE_FILE_NAME,
    ARCHIVE_NAME_SPACE_REPLACEMENT,
    ARCHIVE_SHEET_NAME,
    ARCHIVE_SUBFOLDER,
    ARCHIVE_TABLE_NAME,
    ARCHIVE_TABLE_STYLE,
)
from client.values import normalize_header_name, write_cell_value

INVALID_NAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
DATETIME_FORMAT = "yyyy-mm-dd hh:mm:ss"
DATE_FORMAT = "yyyy-mm-dd"
MAX_COLUMN_WIDTH = 40


class _SequenceMarker:
    """Stands in for {sequence} while the name is built, to find where the number goes."""

    MARK = "\x00"

    def __init__(self):
        self.format_spec = ""

    def __format__(self, format_spec: str) -> str:
        self.format_spec = format_spec
        return self.MARK


def clean_name_part(value: str, setting: str) -> str:
    """Returns a PLANT or UNIT usable in a file name: spaces replaced, no invalid characters."""
    text = " ".join(value.split())
    if not text or INVALID_NAME_CHARACTERS.search(text) or text.strip(".") != text:
        raise ConfigurationError(
            f"{setting} {value!r} from the server's server-config.json can't be used in the archive "
            'name. It must not contain < > : " / \\ | ? * or start or end with a dot.'
        )
    return text.replace(" ", ARCHIVE_NAME_SPACE_REPLACEMENT)


def build_archive_path(
    archive_folder: Path,
    plant: str,
    unit: str,
    submission_datetime: datetime,
    set_sample: int,
) -> Path:
    """Returns the next free archive path for this plant, unit, date and Set Sample."""
    iso_year, iso_week, _ = submission_datetime.isocalendar()
    values = {
        "plant": clean_name_part(plant, "PLANT"),
        "unit": clean_name_part(unit, "UNIT"),
        "date": submission_datetime,
        "iso_year": iso_year,
        "iso_week": iso_week,
        "set_sample": set_sample,
    }
    folder = archive_folder / ARCHIVE_SUBFOLDER.format(**values)
    marker = _SequenceMarker()
    name = ARCHIVE_FILE_NAME.format(**values, sequence=marker)
    if name.count(_SequenceMarker.MARK) != 1:
        raise ConfigurationError("ARCHIVE_FILE_NAME in client/report_settings.py must contain {sequence} once.")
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
        raise ArchiveCollisionError(
            f"{folder} already has archives up to {prefix}{sequence - 1}{suffix}. No sequence number "
            "is left for this date and Set Sample."
        )
    return folder / f"{prefix}{format(sequence, marker.format_spec)}{suffix}"


def create_archive_workbook(records: list[dict[str, Any]], archive_path: Path) -> None:
    """Writes the records into a new workbook, inside an Excel Table."""
    if not records:
        raise ValueError("There are no records to archive.")

    headers = list(ARCHIVE_COLUMNS)
    normalized = [normalize_header_name(header) for header in headers]
    if any(not header.strip() for header in headers) or len(set(normalized)) != len(normalized):
        raise TableHeaderError(f"ARCHIVE_COLUMNS has blank or repeated headers: {headers}")

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = ARCHIVE_SHEET_NAME
    widths = [len(header) for header in headers]
    for column, header in enumerate(headers, start=1):
        write_cell_value(worksheet.cell(1, column), header)
    for row_number, record in enumerate(records, start=2):
        for column, header in enumerate(headers, start=1):
            value = get_field_value(record, ARCHIVE_COLUMNS[header])
            cell = worksheet.cell(row_number, column)
            write_cell_value(cell, value)
            if isinstance(value, datetime):
                cell.number_format = DATETIME_FORMAT
            elif isinstance(value, date):
                cell.number_format = DATE_FORMAT
            widths[column - 1] = max(widths[column - 1], len(str(value)) if value is not None else 0)

    table = Table(displayName=ARCHIVE_TABLE_NAME, ref=f"A1:{get_column_letter(len(headers))}{len(records) + 1}")
    table.tableStyleInfo = TableStyleInfo(name=ARCHIVE_TABLE_STYLE, showRowStripes=True)
    worksheet.add_table(table)
    worksheet.freeze_panes = "A2"
    for column, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(column)].width = min(width + 4, MAX_COLUMN_WIDTH)

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # "x" creates the file only if it doesn't exist, so an archive is never overwritten.
        with archive_path.open("xb") as file:
            workbook.save(file)
    except FileExistsError as error:
        raise ArchiveCollisionError(f"{archive_path} was created by another process just now.") from error
    except BaseException:
        if archive_path.exists():
            archive_path.unlink()
        raise
