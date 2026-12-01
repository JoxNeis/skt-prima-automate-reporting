"""Errors raised while processing a report. Each message explains what to fix."""
from pathlib import Path


class ReportError(Exception):
    """The report can't be archived or appended. The message explains what to fix."""


class ConfigurationError(ReportError):
    """A setting (configurations, devices, groups, brands, ...) is missing or invalid."""


class InvalidInputError(ReportError):
    """The server's report doesn't have the expected structure."""


class ExcelDatabaseError(ReportError):
    """An output workbook or its worksheet can't be used."""


class WorkbookNotFoundError(ExcelDatabaseError):
    """An output workbook doesn't exist."""


class WorksheetNotFoundError(ExcelDatabaseError):
    """The worksheet in report_settings.py isn't in the workbook."""


class TableHeaderError(ExcelDatabaseError):
    """The worksheet has no headers, or a mapped header is in several columns."""


class MissingExcelColumnError(ExcelDatabaseError):
    """The worksheet lacks a column of its column dictionary."""


class WorkbookLockedError(ExcelDatabaseError):
    """The workbook is open in Excel or locked by another program."""


class WorkbookSaveError(ExcelDatabaseError):
    """The workbook couldn't be saved. The original file is unchanged."""


class ArchiveCollisionError(ReportError):
    """No free archive file name is left."""


class ArchiveCreationError(ReportError):
    """An archive workbook couldn't be created, so nothing was appended."""


class PostAppendError(ReportError):
    """Rows are in at least one output workbook, but a later step failed.

    The report counts as delivered (the client replies "success"), so the server doesn't send
    the same rows again and duplicate them; the message says what to finish by hand.
    """

    def __init__(self, message: str, appended_paths: list, appended_row_count: int):
        super().__init__(message)
        self.appended_paths: list[Path] = appended_paths
        self.appended_row_count = appended_row_count


class PartialAppendError(PostAppendError):
    """Some output workbooks were saved, another couldn't be."""


class LastResponseSaveError(PostAppendError):
    """The workbooks were saved, but last_response_id couldn't be updated."""
