"""Worksheet operations shared by every output workbook.

- Existing workbooks: rows are appended through Excel (pywin_service), below the last data row,
  extending the Excel Table and filling formula columns down.
- New workbooks (archive, a missing anomaly workbook): created with openpyxl.
Every written date uses EXCEL_DATE_FORMAT / EXCEL_DATETIME_FORMAT (DD-MMM-YYYY) and every
number EXCEL_DECIMAL_FORMAT (DISPLAY_DECIMAL_DIGIT digits) or, for whole-number fields, EXCEL_INTEGER_FORMAT.
"""
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.table import Table, TableStyleInfo

from config import EXCEL_DATE_FORMAT, EXCEL_DATETIME_FORMAT, EXCEL_DECIMAL_FORMAT, EXCEL_INTEGER_FORMAT
from report_settings import ADD_MISSING_COLUMNS, ROW_NUMBER_FIELD, is_integer_field
from services.calculation_service import get_field_value
from services.pywin_service import ExcelApplication, com_errors, save_workbook
from utils.errors import (
    ArchiveCollisionError,
    ExcelDatabaseError,
    MissingExcelColumnError,
    TableHeaderError,
    WorksheetNotFoundError,
)
from utils.value_utils import normalize_header_name, to_nullable_float, write_cell_value

log = logging.getLogger(__name__)

HEADER_ROW = 1
FORMULA_SEARCH_ROWS = 50
XL_TO_LEFT = -4159
XL_FORMULAS = -4123
XL_PART = 2
XL_BY_ROWS = 1
XL_PREVIOUS = 2
MAX_COLUMN_WIDTH = 40


# region FORMATS
def number_format_for(field_name: str, value: Any) -> Optional[str]:
    """The Excel number format of a value of `field_name`, or None to leave the cell's format."""
    if isinstance(value, datetime):
        return EXCEL_DATETIME_FORMAT
    if isinstance(value, date):
        return EXCEL_DATE_FORMAT
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return EXCEL_INTEGER_FORMAT if is_integer_field(field_name) else EXCEL_DECIMAL_FORMAT


def to_excel_value(value: Any) -> Any:
    """The value as written to Excel through COM: dates as serial numbers, text kept as text."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return to_excel(value.replace(tzinfo=None) if isinstance(value, datetime) else value)
    text = str(value)
    return f"'{text}" if text else None
# endregion


# region NEW WORKBOOK (openpyxl)
def create_new_workbook(
    path: Path,
    sheet_name: str,
    table_name: str,
    table_style: str,
    columns: dict,
    records: list,
) -> None:
    """Create a workbook with `columns` as headers and one row per record, inside an Excel Table.

    Never overwrites: raises ArchiveCollisionError if `path` already exists.
    """
    headers = list(columns)
    normalized = [normalize_header_name(header) for header in headers]
    if any(not header.strip() for header in headers) or len(set(normalized)) != len(normalized):
        raise TableHeaderError(f"The columns of {path.name} have blank or repeated headers: {headers}")

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name
    widths = [len(header) for header in headers]
    for column, header in enumerate(headers, start=1):
        write_cell_value(worksheet.cell(HEADER_ROW, column), header)
    for row_number, record in enumerate(records, start=HEADER_ROW + 1):
        for column, header in enumerate(headers, start=1):
            field_name = columns[header]
            value = row_number - HEADER_ROW if field_name == ROW_NUMBER_FIELD else get_field_value(record, field_name)
            cell = worksheet.cell(row_number, column)
            write_cell_value(cell, value)
            number_format = number_format_for(field_name, value)
            if number_format:
                cell.number_format = number_format
            shown = len("01-Dec-2026 00:00:00") if isinstance(value, datetime) else len(str(value)) if value is not None else 0
            widths[column - 1] = max(widths[column - 1], shown)

    last_row = max(len(records), 1) + HEADER_ROW
    table = Table(displayName=table_name, ref=f"A{HEADER_ROW}:{get_column_letter(len(headers))}{last_row}")
    table.tableStyleInfo = TableStyleInfo(name=table_style, showRowStripes=True)
    worksheet.add_table(table)
    worksheet.freeze_panes = f"A{HEADER_ROW + 1}"
    for column, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(column)].width = min(width + 4, MAX_COLUMN_WIDTH)

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # "x" creates the file only if it doesn't exist, so a workbook is never overwritten.
        with path.open("xb") as file:
            workbook.save(file)
    except FileExistsError as error:
        raise ArchiveCollisionError(f"{path} was created by another process just now.") from error
    except BaseException:
        if path.exists():
            path.unlink()
        raise
# endregion


# region APPEND (Excel)
@dataclass
class OutputSheet:
    """An open workbook and the worksheet to append to."""

    label: str
    workbook_path: Path
    workbook: Any
    worksheet: Any
    table: Any
    headers: list
    last_row: int
    columns: dict
    formulas: dict = field(default_factory=dict)
    next_row_number: int = 1

    @property
    def first_data_row(self) -> int:
        return HEADER_ROW + 1

    @property
    def last_column(self) -> int:
        return len(self.headers)

    @property
    def worksheet_name(self) -> str:
        return self.worksheet.Name

    def save(self) -> None:
        save_workbook(self.workbook, self.workbook_path)


def open_output_sheet(excel: ExcelApplication, label: str, workbook_path: Path, sheet_name: str, columns: dict) -> OutputSheet:
    """Open the workbook in Excel, find the worksheet and match the column dictionary to its headers."""
    workbook = excel.open_workbook(workbook_path, label)
    with com_errors(f"{label}: {workbook_path} couldn't be read"):
        worksheet = locate_worksheet(workbook, sheet_name, label)
        headers = read_headers(worksheet)
        table = _find_table(worksheet)
        if _add_missing_columns(worksheet, table, headers, columns, label):
            headers = read_headers(worksheet)
        contents = _read_contents(worksheet, table, len(headers))

    last_row = find_last_data_row(contents)
    formulas = find_column_formulas(contents, last_row)
    where = f"{label} ({worksheet.Name})"
    resolved = resolve_columns(headers, columns, set(formulas), where)
    target = OutputSheet(label, workbook_path, workbook, worksheet, table, headers, last_row, resolved, formulas)
    excel.track(target)
    target.next_row_number = _next_row_number(target, contents)
    return target


def _add_missing_columns(worksheet: Any, table: Any, headers: list, columns: dict, label: str) -> bool:
    """Add each ADD_MISSING_COLUMNS header of `columns` that the worksheet lacks, at the end of its
    Excel Table (or after the last header). Saved with the rows. Returns True if any was added."""
    present = {normalize_header_name(header) for header in headers}
    missing = [header for header in columns
               if header in ADD_MISSING_COLUMNS and normalize_header_name(header) not in present]
    for header in missing:
        if table is not None:
            table.ListColumns.Add().Name = header
        else:
            worksheet.Cells(HEADER_ROW, len(headers) + 1).Value = header
            headers = [*headers, header]
        log.warning("%s: added the missing column %r at the end of %s.", label, header, worksheet.Name)
    return bool(missing)


def locate_worksheet(workbook: Any, sheet_name: str, label: str) -> Any:
    """The worksheet with that name, ignoring case."""
    names = []
    for worksheet in workbook.Worksheets:
        if worksheet.Name.casefold() == sheet_name.casefold():
            return worksheet
        names.append(worksheet.Name)
    raise WorksheetNotFoundError(
        f"The {label} workbook has no worksheet {sheet_name!r}. Worksheets: {names}. "
        "Check the worksheet name in report_settings.py."
    )


def read_headers(worksheet: Any) -> list:
    """The header row, up to the last named column. Raises TableHeaderError if empty."""
    last_column = worksheet.Cells(HEADER_ROW, worksheet.Columns.Count).End(XL_TO_LEFT).Column
    values = list(_as_rows(worksheet.Range(worksheet.Cells(HEADER_ROW, 1), worksheet.Cells(HEADER_ROW, last_column)).Value)[0])
    while values and (values[-1] is None or not str(values[-1]).strip()):
        values.pop()
    if not values:
        raise TableHeaderError(f"Row {HEADER_ROW} of {worksheet.Name} has no headers.")
    return ["" if value is None else str(value).strip() for value in values]


def _find_table(worksheet: Any) -> Any:
    for table in worksheet.ListObjects:
        if table.HeaderRowRange is not None and table.HeaderRowRange.Row == HEADER_ROW:
            return table
    return None


def _read_contents(worksheet: Any, table: Any, last_column: int) -> list:
    """The cells below the headers, as FormulaR1C1: formulas start with "=", empty cells are ""."""
    # Not UsedRange: formatting a whole column stretches it to row 1,048,576, and reading
    # that block over COM takes minutes. Find("*") stops at the last cell with content.
    last_cell = worksheet.Cells.Find(
        What="*", After=worksheet.Cells(1, 1), LookIn=XL_FORMULAS, LookAt=XL_PART,
        SearchOrder=XL_BY_ROWS, SearchDirection=XL_PREVIOUS,
    )
    bottom = last_cell.Row if last_cell is not None else HEADER_ROW
    if table is not None:
        bottom = max(bottom, table.Range.Row + table.Range.Rows.Count - 1)
    if bottom <= HEADER_ROW:
        return []
    cells = worksheet.Range(worksheet.Cells(HEADER_ROW + 1, 1), worksheet.Cells(bottom, last_column))
    return _as_rows(cells.FormulaR1C1)


def _as_rows(value: Any) -> list:
    """Excel returns one cell as a value, and a range as a tuple of row tuples."""
    if isinstance(value, tuple):
        return [row if isinstance(row, tuple) else (row,) for row in value]
    return [(value,)]


def resolve_columns(headers: list, columns: dict, formula_columns: set, where: str) -> dict:
    """{column number: field} for the column dictionary {header: field}."""
    columns_by_name: dict = {}
    for column, header in enumerate(headers, start=1):
        if header:
            columns_by_name.setdefault(normalize_header_name(header), []).append(column)

    resolved, missing = {}, []
    for header, field_name in columns.items():
        candidates = columns_by_name.get(normalize_header_name(header), [])
        if len(candidates) > 1:
            candidates = [column for column in candidates if column not in formula_columns] or candidates
        if not candidates:
            missing.append(header)
        elif len(candidates) > 1:
            letters = ", ".join(get_column_letter(column) for column in candidates)
            raise TableHeaderError(
                f"{where} has the header {header!r} in several columns ({letters}). "
                "Rename all but one so the append knows where to write."
            )
        else:
            resolved[candidates[0]] = field_name
    if missing:
        raise MissingExcelColumnError(
            f"{where} has no column {', '.join(map(repr, missing))} in row {HEADER_ROW}. Add the column to "
            "the worksheet, or change its column dictionary in report_settings.py. Nothing was written."
        )
    return resolved


def find_last_data_row(contents: list) -> int:
    """The last row with a value that isn't a formula, or HEADER_ROW if there is none."""
    for index in range(len(contents) - 1, -1, -1):
        if any(_is_value(cell) for cell in contents[index]):
            return HEADER_ROW + 1 + index
    return HEADER_ROW


def find_column_formulas(contents: list, last_row: int) -> dict:
    """{column: R1C1 formula}: each column's lowest formula in the last data rows."""
    formulas = {}
    last_searched = max(last_row, HEADER_ROW + 1)
    first_row = max(HEADER_ROW + 1, last_searched - FORMULA_SEARCH_ROWS + 1)
    for row in contents[first_row - HEADER_ROW - 1:last_searched - HEADER_ROW]:
        for column, cell in enumerate(row, start=1):
            if is_formula(cell):
                formulas[column] = cell
    return formulas


def _next_row_number(target: OutputSheet, contents: list) -> int:
    """One more than the highest number in the row_number column (NO), or 1."""
    column = next((column for column, name in target.columns.items() if name == ROW_NUMBER_FIELD), None)
    if column is None:
        return 1
    numbers = [to_nullable_float(row[column - 1]) for row in contents[: target.last_row - HEADER_ROW]]
    return int(max((number for number in numbers if number is not None), default=0)) + 1


def is_formula(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("=")


def _is_value(cell: Any) -> bool:
    return cell is not None and cell != "" and not is_formula(cell)


def append_records(target: OutputSheet, records: list) -> tuple:
    """Write one row per record below the last data row, in Excel. Nothing is saved yet.

    Returns (first row, last row) written.
    """
    if not records:
        raise ValueError("There are no rows to append.")

    worksheet = target.worksheet
    start_row = target.last_row + 1
    end_row = start_row + len(records) - 1
    for column in target.columns:
        if column in target.formulas:
            log.warning(
                "%s: column %r has a formula, but the value of %r replaces it.",
                target.label, target.headers[column - 1], target.columns[column],
            )

    def row_range(first: int, last: int) -> Any:
        return worksheet.Range(worksheet.Cells(first, 1), worksheet.Cells(last, target.last_column))

    with com_errors(f"{target.label}: the rows couldn't be written to {target.workbook_path}"):
        if row_range(start_row, end_row).MergeCells is not False:
            raise ExcelDatabaseError(f"{target.label}: merged cells are where the new rows would go.")
        _extend_table(target, end_row)

        template_row = max(target.last_row, target.first_data_row)
        copy_from = start_row + 1 if template_row == start_row else start_row
        if copy_from <= end_row:
            row_range(template_row, template_row).Copy(row_range(copy_from, end_row))

        rows = []
        cell_formats: dict = {}  # (row offset, column) -> format
        for offset, record in enumerate(records):
            row = []
            for column in range(1, target.last_column + 1):
                field_name = target.columns.get(column)
                if field_name == ROW_NUMBER_FIELD:
                    value = target.next_row_number + offset
                elif field_name is not None:
                    value = get_field_value(record, field_name)
                else:
                    row.append(target.formulas.get(column))
                    continue
                number_format = number_format_for(field_name, value)
                if number_format:
                    cell_formats[(offset, column)] = number_format
                row.append(to_excel_value(value))
            rows.append(tuple(row))
        # One write for all the rows: values, and the formulas in R1C1 notation, which moves
        # their relative references to each new row.
        row_range(start_row, end_row).FormulaR1C1 = tuple(rows)
        _apply_formats(worksheet, start_row, cell_formats)

    target.last_row = end_row
    target.next_row_number += len(records)
    return start_row, end_row


def _apply_formats(worksheet: Any, start_row: int, cell_formats: dict) -> None:
    """Set the number formats, one Range call per run of rows sharing a column and format."""
    by_column: dict = {}
    for (offset, column), number_format in cell_formats.items():
        by_column.setdefault(column, {}).setdefault(number_format, []).append(offset)
    for column, formats in by_column.items():
        for number_format, offsets in formats.items():
            offsets.sort()
            run_start = previous = offsets[0]
            for offset in offsets[1:] + [None]:
                if offset is not None and offset == previous + 1:
                    previous = offset
                    continue
                worksheet.Range(
                    worksheet.Cells(start_row + run_start, column), worksheet.Cells(start_row + previous, column)
                ).NumberFormat = number_format
                if offset is not None:
                    run_start = previous = offset


def _extend_table(target: OutputSheet, end_row: int) -> None:
    """Resize the Excel Table, in one call, so it reaches end_row. The formulas and formats of the
    new rows are written by append_records."""
    table = target.table
    if table is None:
        if target.worksheet.AutoFilterMode:
            log.warning(
                "%s: the filter of %s isn't an Excel Table, so it isn't extended to the new rows.",
                target.label, target.worksheet.Name,
            )
        return
    table_range = table.Range
    if table_range.Row + table_range.Rows.Count - 1 >= end_row:
        return
    worksheet = target.worksheet
    first_column = table_range.Column
    last_column = first_column + table_range.Columns.Count - 1
    table.Resize(worksheet.Range(worksheet.Cells(table_range.Row, first_column), worksheet.Cells(end_row, last_column)))
# endregion


# region OUTPUT TARGETS
@dataclass(frozen=True, eq=False)  # identity-hashed: used as a dict key
class OutputTarget:
    """An existing workbook rows are appended to: where its path is configured, which worksheet,
    and which {header: field} columns."""

    label: str
    config_key: str
    sheet_name: str
    columns: dict
# endregion
