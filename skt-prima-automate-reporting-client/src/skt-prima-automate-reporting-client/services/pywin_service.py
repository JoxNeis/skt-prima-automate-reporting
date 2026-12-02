"""Microsoft Excel through pywin32: a hidden Excel of its own, opening and saving workbooks.

Existing workbooks (Monitoring Plant, Database IPC, Anomaly) are only written through Excel,
so their dashboards, charts, tables and formulas are kept.
"""
import gc
import logging
import traceback
import winreg
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from utils.errors import ConfigurationError, ExcelDatabaseError, WorkbookLockedError, WorkbookSaveError

log = logging.getLogger(__name__)

EXCEL_QUIT_SECONDS = 10
MSO_AUTOMATION_SECURITY_FORCE_DISABLE = 3  # Macros in the workbooks don't run.
EXCEL_PROG_ID = "Excel.Application"
XL_CALCULATION_MANUAL = -4135
XL_CALCULATION_AUTOMATIC = -4105


def is_excel_available() -> bool:
    """True if pywin32 and Microsoft Excel are installed."""
    try:
        import win32com.client  # noqa: F401
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, EXCEL_PROG_ID))
    except (ImportError, OSError):
        return False
    return True


class ExcelApplication:
    """A hidden Excel of its own, for the time of a `with` block."""

    def __init__(self) -> None:
        self.application = None
        self._workbooks: list = []
        self._holders: list = []
        self._process_id = None

    def track(self, holder: Any) -> None:
        """Remember an object holding Excel objects (workbook/worksheet/table attributes), so they
        are released when Excel closes."""
        self._holders.append(holder)

    def __enter__(self) -> "ExcelApplication":
        try:
            import pythoncom
            import win32com.client
            import win32process
        except ImportError as error:
            raise ConfigurationError(
                "pywin32 isn't installed, so Excel can't be used. Install it with: "
                "python -m pip install -r requirements.txt"
            ) from error
        pythoncom.CoInitialize()
        try:
            self.application = win32com.client.DispatchEx(EXCEL_PROG_ID)
        except Exception as error:
            pythoncom.CoUninitialize()
            raise ConfigurationError(
                f"Microsoft Excel couldn't be started ({describe_com_error(error)}). Excel must be installed "
                "on this PC, and the client run by a logged-in user."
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
        """Open the workbook for writing. Raises WorkbookLockedError if someone has it open."""
        check_workbook_not_locked(workbook_path)
        with com_errors(f"{label}: {workbook_path} couldn't be opened. If it's damaged, open it in Excel to repair it"):
            workbook = self.application.Workbooks.Open(
                str(workbook_path), UpdateLinks=0, ReadOnly=False,
                IgnoreReadOnlyRecommended=True, Notify=False, AddToMru=False,
            )
        self._workbooks.append(workbook)
        if len(self._workbooks) == 1:
            # Excel's calculation mode can only be set once a workbook is open. Without this, every
            # write recalculates every open workbook (dashboards, charts) before the next write.
            with com_errors(f"{label}: Excel's calculation couldn't be paused"):
                self.application.Calculation = XL_CALCULATION_MANUAL
                self.application.EnableEvents = False
        if workbook.ReadOnly:
            raise WorkbookLockedError(
                f"{workbook_path} is open on another computer, or is read-only. Close it and try again."
            )
        return workbook

    def calculate_automatically(self) -> None:
        """Turn automatic calculation back on (one recalculation), before saving, so the workbooks
        are saved calculated and with their usual calculation mode."""
        with com_errors("Excel's calculation couldn't be turned back on"):
            self.application.Calculation = XL_CALCULATION_AUTOMATIC

    def __exit__(self, exc_type=None, exc=None, exc_traceback=None) -> None:
        import pythoncom

        if exc_traceback is not None:
            # The failed calls' variables still hold Excel objects, which would keep Excel open.
            traceback.clear_frames(exc_traceback)
        for workbook in self._workbooks:
            try:
                workbook.Close(SaveChanges=False)
            except Exception as error:
                log.debug("Closing a workbook failed: %s", error)
        self._workbooks.clear()
        # Excel only closes once Python holds none of its objects.
        for holder in self._holders:
            for name in ("workbook", "worksheet", "table"):
                if hasattr(holder, name):
                    setattr(holder, name, None)
        self._holders.clear()
        if self.application is not None:
            try:
                self.application.Quit()
            except Exception as error:
                log.debug("Excel couldn't be asked to quit: %s", error)
            self.application = None
        gc.collect()
        pythoncom.CoUninitialize()
        self._end_process()

    def _end_process(self) -> None:
        """Wait for this Excel to close, and end it if it doesn't, so no hidden Excel is left."""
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
                log.warning("Excel didn't close within %d seconds, so it was ended.", EXCEL_QUIT_SECONDS)
                win32api.TerminateProcess(handle, 1)
        finally:
            win32api.CloseHandle(handle)


@contextmanager
def com_errors(context: str) -> Iterator[None]:
    """Turn an Excel (COM) error into an ExcelDatabaseError with a readable message."""
    try:
        yield
    except ExcelDatabaseError:
        raise
    except Exception as error:
        if type(error).__name__ != "com_error":
            raise
        raise ExcelDatabaseError(f"{context}: {describe_com_error(error)}") from error


def describe_com_error(error: Exception) -> str:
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


def save_workbook(workbook: Any, workbook_path: Path) -> None:
    """Save with Excel, which writes a new file before replacing the old one."""
    try:
        workbook.Save()
    except Exception as error:
        if type(error).__name__ != "com_error":
            raise
        raise WorkbookSaveError(
            f"Saving {workbook_path} failed: {describe_com_error(error)}. The original is unchanged."
        ) from error
