"""Appends rows to the master data worksheet, and saves the workbook safely.

The master data is a plain worksheet (no Excel Table): headers in row 1, one sample per
row below. Columns are matched by name using client/master_data_mapping.py.

New rows go below the last row that holds data. In each new row:
- mapped columns get the record's value;
- columns with a formula in the rows above get that formula, moved to the new row, the
  way Excel does when a cell is copied down: relative references follow the row, $
  references stay. So =IF(N2122="","",VLOOKUP(N2122,Spec!$U$3:$V$250,2,FALSE)) in row
  2123 becomes =IF(N2123="","",VLOOKUP(N2123,Spec!$U$3:$V$250,2,FALSE));
- every cell copies the formatting of the last data row.

The workbook is saved through a temporary file, so a failed save can't damage it.
"""

import logging
import os
import tempfile
import zipfile
from copy import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import column_index_from_string, range_boundaries
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.worksheet import Worksheet

from client.errors import (
    ExcelDatabaseError,
    MissingExcelColumnError,
    TableHeaderError,
    WorkbookLockedError,
    WorkbookSaveError,
    WorksheetNotFoundError,
)
from client.master_data_mapping import (
    LOOKUP_CHECKS,
    MASTER_DATA_COLUMN_MAPPING,
    REQUIRED_MASTER_DATA_KEYS,
    RESPONSE_ID_KEY,
)
from client.values import normalize_header_name, write_cell_value

LOGGER = logging.getLogger(__name__)

# Where the worksheet name is set, for error messages.
SHEET_SETTING = "MASTER_DATA.SHEET_NAME in config/client-config.json"
HEADER_ROW = 1
# Without SHEET_NAME, the worksheet with this header in HEADER_ROW is used.
IDENTIFYING_HEADER = MASTER_DATA_COLUMN_MAPPING[RESPONSE_ID_KEY]
# How many rows above the last data row are searched for a column's formula, in case the
# last row's formula was overwritten by hand.
FORMULA_SEARCH_ROWS = 50


@dataclass
class MasterDataSheet:
    """A loaded master data workbook and the worksheet to append to."""

    workbook_path: Path
    workbook: Workbook
    worksheet: Worksheet
    # The header of each column, from column A to the last named column. Blank headers are "".
    headers: list[str]
    # The last row that holds data, or HEADER_ROW when there is none.
    last_row: int
    # {column number: (row, formula)} for each column whose rows above have a formula.
    formulas: dict[int, tuple[int, Any]] = field(default_factory=dict)
    file_signature: tuple[int, int] = (0, 0)
    # The columns whose formula append_rows() copied into the new rows.
    copied_formula_columns: set[int] = field(default_factory=set)

    @property
    def first_data_row(self) -> int:
        return HEADER_ROW + 1

    @property
    def last_column(self) -> int:
        return len(self.headers)

    @property
    def formula_columns(self) -> set[int]:
        return set(self.formulas)


# region COLUMN MAPPING
def resolve_excel_columns(
    excel_headers: list[str],
    mapping: dict[str, str] = MASTER_DATA_COLUMN_MAPPING,
    formula_columns: Iterable[int] = (),
) -> tuple[dict[str, int], list[str]]:
    """Matches the mapping to the worksheet headers by name.

    Returns (source key -> column number, source keys whose column is missing). The master
    data has some headers twice, such as "FW-Scratched/Marked" for the count and for its
    VFI formula. A mapped header found twice uses the column without a formula; if that
    still leaves two, TableHeaderError is raised.
    """
    formula_columns = set(formula_columns)
    columns_by_name: dict[str, list[int]] = {}
    for column, header in enumerate(excel_headers, start=1):
        if header is not None and str(header).strip():
            columns_by_name.setdefault(normalize_header_name(header), []).append(column)

    resolved: dict[str, int] = {}
    missing: list[str] = []
    for source_key, column_name in mapping.items():
        candidates = columns_by_name.get(normalize_header_name(column_name), [])
        if len(candidates) > 1:
            candidates = [column for column in candidates if column not in formula_columns] or candidates
        if not candidates:
            missing.append(source_key)
        elif len(candidates) > 1:
            letters = ", ".join(get_column_letter(column) for column in candidates)
            raise TableHeaderError(
                f"The master data has the header {column_name!r} in several data columns ({letters}). "
                "Rename all but one so the append knows where to write."
            )
        else:
            resolved[source_key] = candidates[0]
    return resolved, missing


def validate_excel_columns(
    excel_headers: list[str],
    mapping: dict[str, str] = MASTER_DATA_COLUMN_MAPPING,
    required_keys: Iterable[str] = REQUIRED_MASTER_DATA_KEYS,
    formula_columns: Iterable[int] = (),
) -> dict[str, int]:
    """Raises MissingExcelColumnError for missing required columns; warns about other ones."""
    resolved, missing = resolve_excel_columns(excel_headers, mapping, formula_columns)
    required = set(required_keys)
    missing_required = [key for key in missing if key in required]
    missing_optional = [key for key in missing if key not in required]

    if missing_required:
        columns = ", ".join(repr(mapping[key]) for key in missing_required)
        raise MissingExcelColumnError(f"The master data worksheet is missing required columns: {columns}")
    for key in missing_optional:
        LOGGER.warning(
            "The master data worksheet has no column %r, so %r isn't written.", mapping[key], key
        )
    return resolved


def map_data_to_excel_columns(
    data: dict[str, Any],
    resolved_columns: dict[str, int],
) -> dict[int, Any]:
    """Returns {column number: value} for the mapped fields whose column is in the worksheet."""
    return {column: data.get(source_key) for source_key, column in resolved_columns.items()}


# endregion


# region DATABASE WORKBOOK
def check_workbook_not_locked(workbook_path: Path) -> None:
    """Raises WorkbookLockedError if the workbook is open in Excel or can't be written."""
    lock_file = workbook_path.with_name(f"~${workbook_path.name}")
    if lock_file.exists():
        raise WorkbookLockedError(
            f"{workbook_path} is open in Excel. Close it and try again. If Excel isn't "
            f"running, delete the leftover lock file {lock_file}."
        )
    try:
        with workbook_path.open("r+b"):
            pass
    except PermissionError as error:
        raise WorkbookLockedError(
            f"{workbook_path} is open in another program or is read-only. Close it and try again."
        ) from error
    except OSError as error:
        raise ExcelDatabaseError(f"{workbook_path} can't be opened: {error}") from error


def open_master_data_sheet(workbook_path: Path, worksheet_name: str | None) -> MasterDataSheet:
    """Loads the workbook, and finds and reads the master data worksheet."""
    check_workbook_not_locked(workbook_path)
    file_signature = _get_file_signature(workbook_path)
    try:
        workbook = load_workbook(workbook_path)
    except PermissionError as error:
        raise WorkbookLockedError(f"{workbook_path} is locked by another program.") from error
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise ExcelDatabaseError(f"{workbook_path} isn't a readable .xlsx workbook: {error}") from error

    worksheet = locate_worksheet(workbook, worksheet_name)
    headers = read_headers(worksheet)
    last_row = find_last_data_row(worksheet, len(headers))
    formulas = find_column_formulas(worksheet, len(headers), last_row)
    return MasterDataSheet(workbook_path, workbook, worksheet, headers, last_row, formulas, file_signature)


def locate_worksheet(workbook: Workbook, worksheet_name: str | None) -> Worksheet:
    """Returns the configured worksheet, or the one whose header row has "ID tanggapan"."""
    if worksheet_name is not None:
        for name in workbook.sheetnames:
            if name.casefold() == worksheet_name.casefold():
                return workbook[name]
        raise WorksheetNotFoundError(
            f"The worksheet {worksheet_name!r} isn't in the workbook. "
            f"Worksheets: {workbook.sheetnames}. Check {SHEET_SETTING}."
        )

    identifying = normalize_header_name(IDENTIFYING_HEADER)
    matches = [
        sheet
        for sheet in workbook.worksheets
        if any(
            cell.value is not None and normalize_header_name(cell.value) == identifying
            for cell in sheet[HEADER_ROW]
        )
    ]
    if len(matches) != 1:
        found = "none" if not matches else ", ".join(sheet.title for sheet in matches)
        raise WorksheetNotFoundError(
            f"Set {SHEET_SETTING}: the worksheet to append to can't be chosen on its own "
            f"(worksheets with an {IDENTIFYING_HEADER!r} header: {found})."
        )
    return matches[0]


def read_headers(worksheet: Worksheet) -> list[str]:
    """Returns the header row, up to the last named column. Raises TableHeaderError if empty."""
    values = [cell.value for cell in worksheet[HEADER_ROW]]
    while values and (values[-1] is None or not str(values[-1]).strip()):
        values.pop()
    if not values:
        raise TableHeaderError(f"Row {HEADER_ROW} of {worksheet.title} has no headers.")
    return ["" if value is None else str(value).strip() for value in values]


def find_last_data_row(worksheet: Worksheet, last_column: int) -> int:
    """Returns the last row with a value that isn't a formula, or HEADER_ROW if there is none.

    Rows below it that only hold formulas, dragged down in advance, count as free.
    """
    last_row = HEADER_ROW
    for row in worksheet.iter_rows(min_row=HEADER_ROW + 1, max_col=last_column):
        if any(cell.value is not None and cell.value != "" and not is_formula(cell.value) for cell in row):
            last_row = row[0].row
    return last_row


def find_column_formulas(worksheet: Worksheet, last_column: int, last_row: int) -> dict[int, tuple[int, Any]]:
    """Returns {column: (row, formula)}: each column's lowest formula in the last data rows."""
    formulas: dict[int, tuple[int, Any]] = {}
    if last_row <= HEADER_ROW:
        return formulas
    first_row = max(HEADER_ROW + 1, last_row - FORMULA_SEARCH_ROWS + 1)
    for row in worksheet.iter_rows(min_row=first_row, max_row=last_row, max_col=last_column):
        for cell in row:
            if is_formula(cell.value):
                formulas[cell.column] = (cell.row, cell.value)
    return formulas


def read_column_values(target: MasterDataSheet, column: int) -> list[Any]:
    """Returns the values of one column in the data rows."""
    if target.last_row < target.first_data_row:
        return []
    return [
        row[0]
        for row in target.worksheet.iter_rows(
            min_row=target.first_data_row, max_row=target.last_row,
            min_col=column, max_col=column, values_only=True,
        )
    ]


def find_used_response_ids(records: list[dict[str, Any]], existing_ids: Iterable[Any]) -> list[str]:
    """Returns the records' response IDs that are already in the master data.

    The IDs are created from last-response.json, so this only finds a file that is behind
    the master data, for example after it was deleted or edited.
    """
    existing = {str(value).strip() for value in existing_ids if value is not None}
    return [record[RESPONSE_ID_KEY] for record in records if str(record[RESPONSE_ID_KEY]) in existing]


def warn_about_unknown_lookup_values(
    target: MasterDataSheet,
    records: list[dict[str, Any]],
    checks: dict[str, tuple[str, str, int]] = LOOKUP_CHECKS,
) -> None:
    """Warns about values a formula would look up but can't find, so Excel would show #N/A."""
    lists: dict[tuple[str, str, int], set[str]] = {}
    for key, (sheet_name, column_letter, first_row) in checks.items():
        if sheet_name not in target.workbook.sheetnames:
            continue
        location = (sheet_name, column_letter, first_row)
        if location not in lists:
            column = column_index_from_string(column_letter)
            sheet = target.workbook[sheet_name]
            lists[location] = {
                str(value).strip().casefold()
                for (value,) in sheet.iter_rows(min_row=first_row, min_col=column, max_col=column, values_only=True)
                if value is not None and not is_formula(value)
            }
        unknown = sorted({
            str(record[key]) for record in records
            if record.get(key) is not None and str(record[key]).strip().casefold() not in lists[location]
        })
        if unknown:
            LOGGER.warning(
                "%s isn't in %s!%s, so its formulas will show #N/A: %s. Add it to %s, or fix "
                "the models in brand-config.json.",
                key, sheet_name, column_letter, ", ".join(unknown), sheet_name,
            )


def append_rows(target: MasterDataSheet, rows: list[dict[int, Any]]) -> tuple[int, int]:
    """Writes the rows below the last data row, in memory.

    Each row is {column number: value}. Unmapped columns stay empty, or get the column's
    formula moved to the new row. New cells copy the formatting of the last data row.
    Returns the first and last worksheet row written.
    """
    if not rows:
        raise ValueError("There are no rows to append.")

    worksheet = target.worksheet
    start_row = target.last_row + 1
    end_row = start_row + len(rows) - 1
    _ensure_range_is_free(target, start_row, end_row)

    template_row = target.last_row if target.last_row > HEADER_ROW else None
    if template_row is None and not target.formulas:
        LOGGER.warning("The master data has no rows yet, so there are no formulas to copy down.")
    target.copied_formula_columns = set(target.formulas) - set(rows[0])
    for column in rows[0]:
        if column in target.formulas:
            LOGGER.warning(
                "Column %r has a formula, but the mapped value replaces it.", target.headers[column - 1]
            )

    for row_number, row in zip(range(start_row, end_row + 1), rows):
        for column in range(1, target.last_column + 1):
            cell = worksheet.cell(row_number, column)
            if template_row is not None:
                cell._style = copy(worksheet.cell(template_row, column)._style)
            if column in row:
                write_cell_value(cell, row[column])
            elif column in target.formulas:
                source_row, formula = target.formulas[column]
                cell.value = move_formula(formula, column, source_row, row_number)
            else:
                cell.value = None
        if template_row is not None and template_row in worksheet.row_dimensions:
            height = worksheet.row_dimensions[template_row].height
            if height is not None:
                worksheet.row_dimensions[row_number].height = height

    _extend_ranges(target, end_row)
    target.last_row = end_row
    # openpyxl can't calculate, so Excel recalculates every formula when it opens the file.
    if target.workbook.calculation is not None:
        target.workbook.calculation.fullCalcOnLoad = True
    return start_row, end_row


def move_formula(formula: Any, column: int, source_row: int, target_row: int) -> Any:
    """Returns the formula of (column, source_row) as it would be in target_row."""
    letter = get_column_letter(column)
    origin, destination = f"{letter}{source_row}", f"{letter}{target_row}"
    if isinstance(formula, ArrayFormula):
        text = Translator(formula.text, origin=origin).translate_formula(destination)
        return ArrayFormula(ref=destination, text=text)
    return Translator(str(formula), origin=origin).translate_formula(destination)


def save_workbook_atomically(target: MasterDataSheet, expected_last_id: Any = None) -> None:
    """Saves to a temporary file, checks it, then replaces the workbook in one step.

    If anything fails, the original workbook is left unchanged.
    """
    path = target.workbook_path
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp.xlsx", dir=path.parent
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)

    try:
        try:
            target.workbook.save(temporary_path)
        except (OSError, ValueError, TypeError) as error:
            raise WorkbookSaveError(f"Saving {path} failed: {error}. The original is unchanged.") from error

        _verify_saved_workbook(temporary_path, target, expected_last_id)

        if _get_file_signature(path) != target.file_signature:
            raise WorkbookSaveError(
                f"{path} was changed by another program while this script ran. "
                "Nothing was written. Run the script again."
            )
        check_workbook_not_locked(path)

        try:
            os.replace(temporary_path, path)
        except PermissionError as error:
            raise WorkbookLockedError(
                f"{path} couldn't be replaced because it's open in another program. "
                "Close it and try again. The original is unchanged."
            ) from error
        except OSError as error:
            raise WorkbookSaveError(f"Replacing {path} failed: {error}. The original is unchanged.") from error
    finally:
        if temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError as error:
                LOGGER.warning("The temporary file %s couldn't be deleted: %s", temporary_path, error)


def is_formula(value: Any) -> bool:
    return isinstance(value, ArrayFormula) or (isinstance(value, str) and value.startswith("="))


def _ensure_range_is_free(target: MasterDataSheet, start_row: int, end_row: int) -> None:
    """Raises ExcelDatabaseError if merged cells are where the new rows would go.

    Other cells there are empty or only formulas, because start_row is below the last data row.
    """
    for merged in target.worksheet.merged_cells.ranges:
        if merged.min_col <= target.last_column and merged.min_row <= end_row and merged.max_row >= start_row:
            raise ExcelDatabaseError(f"Merged cells {merged.coord} are where the new rows would go.")


def _extend_ranges(target: MasterDataSheet, end_row: int) -> None:
    """Extends the filter, and any Excel Table on the header row, down to end_row."""
    worksheet = target.worksheet
    if worksheet.auto_filter.ref:
        min_col, min_row, max_col, max_row = range_boundaries(worksheet.auto_filter.ref)
        if min_row == HEADER_ROW and max_row < end_row:
            worksheet.auto_filter.ref = f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{end_row}"
    for table in worksheet.tables.values():
        min_col, min_row, max_col, max_row = range_boundaries(table.ref)
        if min_row == HEADER_ROW and max_row < end_row:
            table.ref = f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{end_row}"
            if table.autoFilter is not None:
                table.autoFilter.ref = table.ref


def _verify_saved_workbook(path: Path, target: MasterDataSheet, expected_last_id: Any) -> None:
    """Reads the saved file back: the worksheet, its last row's ID and formulas must be there."""
    try:
        saved = load_workbook(path, read_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise WorkbookSaveError(f"The saved workbook couldn't be read back: {error}") from error
    try:
        if target.worksheet.title not in saved.sheetnames:
            raise WorkbookSaveError(f"The saved workbook is missing the worksheet {target.worksheet.title}.")
        sheet = saved[target.worksheet.title]
        row = next(
            sheet.iter_rows(min_row=target.last_row, max_row=target.last_row,
                            max_col=target.last_column, values_only=True),
            (),
        )
        if expected_last_id is not None:
            id_column = next(
                (column for column, header in enumerate(target.headers, start=1)
                 if normalize_header_name(header) == normalize_header_name(IDENTIFYING_HEADER)),
                None,
            )
            saved_id = row[id_column - 1] if id_column is not None and id_column <= len(row) else None
            if str(saved_id) != str(expected_last_id):
                raise WorkbookSaveError(
                    f"The saved workbook's row {target.last_row} has ID {saved_id!r}, not {expected_last_id!r}."
                )
        lost = [
            column for column in sorted(target.copied_formula_columns)
            if column > len(row) or not is_formula(row[column - 1])
        ]
        if lost:
            raise WorkbookSaveError(
                f"The saved workbook lost the formulas of row {target.last_row} in columns "
                f"{', '.join(get_column_letter(column) for column in lost[:5])}."
            )
    finally:
        saved.close()


def _get_file_signature(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size


# endregion
