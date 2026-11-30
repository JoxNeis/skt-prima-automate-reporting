"""Appends records to a worksheet of an existing workbook, through Microsoft Excel (pywin32)."""

import gc
import logging
import traceback
import winreg
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from openpyxl.utils.datetime import to_excel

from client.calculation import get_field_value
from client.errors import (
    ConfigurationError,
    ExcelDatabaseError,
    MissingExcelColumnError,
    TableHeaderError,
    WorkbookLockedError,
    WorkbookSaveError,
    WorksheetNotFoundError,
)
from client.report_settings import ROW_NUMBER_FIELD
from client.values import normalize_header_name, to_nullable_float

LOGGER = logging.getLogger(__name__)

HEADER_ROW = 1
FORMULA_SEARCH_ROWS = 50
DATE_FORMAT = "yyyy-mm-dd"
DATETIME_FORMAT = "yyyy-mm-dd hh:mm:ss"
EXCEL_QUIT_SECONDS = 10

XL_TO_LEFT = -4159
MSO_AUTOMATION_SECURITY_FORCE_DISABLE = 3  # Macros in the workbooks don't run.
EXCEL_PROG_ID = "Excel.Application"


def is_excel_available() -> bool:
    """Returns whether pywin32 and Microsoft Excel are installed."""
    try:
        import win32com.client  # noqa: F401
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, EXCEL_PROG_ID))
    except (ImportError, OSError):
        return False
    return True


class ExcelApplication:
    """A hidden Excel of its own, for the time of a `with` block."""

    def __init__(self):
        self.application = None
        self._workbooks: list[Any] = []
        self._sheets: list["OutputSheet"] = []
        self._process_id: int | None = None

    def track(self, sheet: "OutputSheet") -> None:
        """Remembers a sheet, so its Excel objects are released when Excel closes."""
        self._sheets.append(sheet)

    def __enter__(self) -> "ExcelApplication":
        try:
            import pythoncom
            import win32com.client
            import win32process
        except ImportError as error:
            raise ConfigurationError(
                "pywin32 isn't installed, so Excel can't be used to append the rows. Install it with: "
                "python -m pip install -r requirements.txt"
            ) from error
        pythoncom.CoInitialize()
        try:
            self.application = win32com.client.DispatchEx(EXCEL_PROG_ID)
        except Exception as error:
            pythoncom.CoUninitialize()
            raise ConfigurationError(
                f"Microsoft Excel couldn't be started ({_describe(error)}). Excel must be installed on "
                "this device, and the client run by a logged-in user."
            ) from error
        try:
            self._process_id = win32process.GetWindowThreadProcessId(self.application.Hwnd)[1]
            self.application.Visible = False
            self.application.DisplayAlerts = False
            self.application.ScreenUpdating = False
            self.application.AskToUpdateLinks = False
            self.application.AutomationSecurity = MSO_AUTOMATION_SECURITY_FORCE_DISABLE
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def open_workbook(self, workbook_path: Path, label: str) -> Any:
        """Opens the workbook for writing. Raises WorkbookLockedError if someone has it open."""
        check_workbook_not_locked(workbook_path)
        with com_errors(
            f"{label}: {workbook_path} couldn't be opened. If it's damaged, open it in Excel to repair it"
        ):
            workbook = self.application.Workbooks.Open(
                str(workbook_path), UpdateLinks=0, ReadOnly=False,
                IgnoreReadOnlyRecommended=True, Notify=False, AddToMru=False,
            )
        self._workbooks.append(workbook)
        if workbook.ReadOnly:
            raise WorkbookLockedError(
                f"{workbook_path} is open on another computer, or is read-only. Close it and try again."
            )
        return workbook

    def __exit__(self, exc_type=None, exc=None, exc_traceback=None) -> None:
        import pythoncom

        if exc_traceback is not None:
            # The failed calls' variables still hold Excel objects, which would keep Excel open.
            traceback.clear_frames(exc_traceback)
        for workbook in self._workbooks:
            try:
                workbook.Close(SaveChanges=False)
            except Exception as error:
                LOGGER.debug("Closing a workbook failed: %s", error)
        self._workbooks.clear()
        # Excel only closes once Python holds none of its objects.
        for sheet in self._sheets:
            sheet.workbook = sheet.worksheet = sheet.table = None
        self._sheets.clear()
        if self.application is not None:
            try:
                self.application.Quit()
            except Exception as error:
                LOGGER.debug("Excel couldn't be asked to quit: %s", error)
            self.application = None
        gc.collect()
        pythoncom.CoUninitialize()
        self._end_process()

    def _end_process(self) -> None:
        """Waits for this Excel to close, and ends it if it doesn't, so no hidden Excel is left."""
        if self._process_id is None:
            return
        import win32api
        import win32con
        import win32event

        try:
            handle = win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_TERMINATE, False, self._process_id)
        except Exception:
            return
        try:
            if win32event.WaitForSingleObject(handle, EXCEL_QUIT_SECONDS * 1000) == win32event.WAIT_TIMEOUT:
                LOGGER.warning("Excel didn't close within %d seconds, so it was ended.", EXCEL_QUIT_SECONDS)
                win32api.TerminateProcess(handle, 1)
        finally:
            win32api.CloseHandle(handle)


@contextmanager
def com_errors(context: str) -> Iterator[None]:
    """Turns an Excel (COM) error into an ExcelDatabaseError with a readable message."""
    try:
        yield
    except ExcelDatabaseError:
        raise
    except Exception as error:
        if type(error).__name__ != "com_error":
            raise
        raise ExcelDatabaseError(f"{context}: {_describe(error)}") from error


def _describe(error: Exception) -> str:
    """The message of a pywintypes.com_error: Excel's own text when there is one."""
    arguments = getattr(error, "args", ())
    if len(arguments) >= 3 and isinstance(arguments[2], tuple) and len(arguments[2]) > 2 and arguments[2][2]:
        return str(arguments[2][2]).strip()
    if len(arguments) >= 2 and arguments[1]:
        return str(arguments[1])
    return str(error)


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


@dataclass
class OutputSheet:
    """An open workbook and the worksheet to append to."""

    label: str
    workbook_path: Path
    workbook: Any
    worksheet: Any
    table: Any
    headers: list[str]
    last_row: int
    columns: dict[int, str]
    formulas: dict[int, str] = field(default_factory=dict)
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


def open_output_sheet(
    excel: ExcelApplication, label: str, workbook_path: Path, sheet_name: str, columns: dict[str, str]
) -> OutputSheet:
    """Opens the workbook in Excel, finds the worksheet and matches the column dictionary to its headers."""
    workbook = excel.open_workbook(workbook_path, label)
    with com_errors(f"{label}: {workbook_path} couldn't be read"):
        worksheet = locate_worksheet(workbook, sheet_name, label)
        headers = read_headers(worksheet)
        table = _find_table(worksheet)
        contents = _read_contents(worksheet, table, len(headers))

    last_row = find_last_data_row(contents)
    formulas = find_column_formulas(contents, last_row)
    where = f"{label} ({worksheet.Name})"
    resolved = resolve_columns(headers, columns, set(formulas), where)
    target = OutputSheet(label, workbook_path, workbook, worksheet, table, headers, last_row, resolved, formulas)
    excel.track(target)
    target.next_row_number = _next_row_number(target, contents)
    return target


def locate_worksheet(workbook: Any, sheet_name: str, label: str) -> Any:
    """Returns the worksheet with that name, ignoring case."""
    names = []
    for worksheet in workbook.Worksheets:
        if worksheet.Name.casefold() == sheet_name.casefold():
            return worksheet
        names.append(worksheet.Name)
    raise WorksheetNotFoundError(
        f"The {label} workbook has no worksheet {sheet_name!r}. Worksheets: {names}. "
        "Check the worksheet name in client/report_settings.py."
    )


def read_headers(worksheet: Any) -> list[str]:
    """Returns the header row, up to the last named column. Raises TableHeaderError if empty."""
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


def _read_contents(worksheet: Any, table: Any, last_column: int) -> list[tuple]:
    """Returns the cells of the rows below the headers, as Excel's FormulaR1C1: a formula
    starts with "=", other cells are their value as text, empty cells are ""."""
    used = worksheet.UsedRange
    bottom = used.Row + used.Rows.Count - 1
    if table is not None:
        bottom = max(bottom, table.Range.Row + table.Range.Rows.Count - 1)
    if bottom <= HEADER_ROW:
        return []
    cells = worksheet.Range(worksheet.Cells(HEADER_ROW + 1, 1), worksheet.Cells(bottom, last_column))
    return _as_rows(cells.FormulaR1C1)


def _as_rows(value: Any) -> list[tuple]:
    """Excel returns one cell as a value, and a range as a tuple of row tuples."""
    if isinstance(value, tuple):
        return [row if isinstance(row, tuple) else (row,) for row in value]
    return [(value,)]


def resolve_columns(
    headers: list[str], columns: dict[str, str], formula_columns: set[int], where: str
) -> dict[int, str]:
    """Returns {column number: field} for the column dictionary {header: field}."""
    columns_by_name: dict[str, list[int]] = {}
    for column, header in enumerate(headers, start=1):
        if header:
            columns_by_name.setdefault(normalize_header_name(header), []).append(column)

    resolved: dict[int, str] = {}
    missing: list[str] = []
    for header, field_name in columns.items():
        candidates = columns_by_name.get(normalize_header_name(header), [])
        if len(candidates) > 1:
            candidates = [column for column in candidates if column not in formula_columns] or candidates
        if not candidates:
            missing.append(header)
        elif len(candidates) > 1:
            letters = ", ".join(_column_letter(column) for column in candidates)
            raise TableHeaderError(
                f"{where} has the header {header!r} in several columns ({letters}). "
                "Rename all but one so the append knows where to write."
            )
        else:
            resolved[candidates[0]] = field_name
    if missing:
        raise MissingExcelColumnError(
            f"{where} has no column {', '.join(map(repr, missing))} in row {HEADER_ROW}. Add the "
            "column to the worksheet, or change its column dictionary in client/report_settings.py. "
            "Nothing was written."
        )
    return resolved


def find_last_data_row(contents: list[tuple]) -> int:
    """Returns the last row with a value that isn't a formula, or HEADER_ROW if there is none."""
    for index in range(len(contents) - 1, -1, -1):
        if any(_is_value(cell) for cell in contents[index]):
            return HEADER_ROW + 1 + index
    return HEADER_ROW


def find_column_formulas(contents: list[tuple], last_row: int) -> dict[int, str]:
    """Returns {column: R1C1 formula}: each column's lowest formula in the last data rows."""
    formulas: dict[int, str] = {}
    last_searched = max(last_row, HEADER_ROW + 1)
    first_row = max(HEADER_ROW + 1, last_searched - FORMULA_SEARCH_ROWS + 1)
    for row in contents[first_row - HEADER_ROW - 1:last_searched - HEADER_ROW]:
        for column, cell in enumerate(row, start=1):
            if is_formula(cell):
                formulas[column] = cell
    return formulas


def _next_row_number(target: OutputSheet, contents: list[tuple]) -> int:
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


def _column_letter(column: int) -> str:
    letters = ""
    while column:
        column, remainder = divmod(column - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def append_records(target: OutputSheet, records: list[dict[str, Any]]) -> tuple[int, int]:
    """Writes one row per record below the last data row, in Excel. Nothing is saved yet."""
    if not records:
        raise ValueError("There are no rows to append.")

    worksheet = target.worksheet
    start_row = target.last_row + 1
    end_row = start_row + len(records) - 1
    for column in target.columns:
        if column in target.formulas:
            LOGGER.warning(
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
        date_formats: dict[int, str] = {}
        for offset, record in enumerate(records):
            row = []
            for column in range(1, target.last_column + 1):
                field_name = target.columns.get(column)
                if field_name == ROW_NUMBER_FIELD:
                    row.append(target.next_row_number + offset)
                elif field_name is not None:
                    value = get_field_value(record, field_name)
                    if isinstance(value, datetime):
                        date_formats[column] = DATETIME_FORMAT
                    elif isinstance(value, date):
                        date_formats.setdefault(column, DATE_FORMAT)
                    row.append(to_excel_value(value))
                else:
                    row.append(target.formulas.get(column))
            rows.append(tuple(row))
        # One write for all the rows: values, and the formulas in R1C1 notation, which moves
        # their relative references to each new row.
        row_range(start_row, end_row).FormulaR1C1 = tuple(rows)

        for column, number_format in date_formats.items():
            cells = worksheet.Range(worksheet.Cells(start_row, column), worksheet.Cells(end_row, column))
            if cells.NumberFormat in ("General", None):
                cells.NumberFormat = number_format

    target.last_row = end_row
    target.next_row_number += len(records)
    return start_row, end_row


def _extend_table(target: OutputSheet, end_row: int) -> None:
    """Adds rows to the Excel Table until it reaches end_row. Excel fills its formulas and formats."""
    table = target.table
    if table is None:
        if target.worksheet.AutoFilterMode:
            LOGGER.warning(
                "%s: the filter of %s isn't an Excel Table, so it isn't extended to the new rows.",
                target.label, target.worksheet.Name,
            )
        return
    for _ in range(end_row):
        if table.Range.Row + table.Range.Rows.Count - 1 >= end_row:
            return
        table.ListRows.Add(AlwaysInsert=True)


def to_excel_value(value: Any) -> Any:
    """Returns the value as it's written to Excel."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return to_excel(value.replace(tzinfo=None) if isinstance(value, datetime) else value)
    text = str(value)
    return f"'{text}" if text else None


def save_workbook(target: OutputSheet) -> None:
    """Saves the workbook with Excel, which writes a new file before replacing the old one."""
    try:
        target.workbook.Save()
    except Exception as error:
        if type(error).__name__ != "com_error":
            raise
        raise WorkbookSaveError(
            f"Saving {target.workbook_path} failed: {_describe(error)}. The original is unchanged."
        ) from error


