"""Errors raised while archiving a report and appending it to the output workbooks. Each
message explains what to fix."""

from pathlib import Path


class AppendDatabaseError(Exception):
    """The report can't be archived or appended. The message explains what to fix."""


class ConfigurationError(AppendDatabaseError):
    """.env or client-config.json is missing or contains an invalid value."""


class InvalidInputError(AppendDatabaseError):
    """The report JSON is missing, isn't valid JSON, or doesn't have the expected structure."""


class SubmissionTimestampError(InvalidInputError):
    """The report's submission timestamp is invalid."""


class ExcelDatabaseError(AppendDatabaseError):
    """An output workbook or its worksheet can't be used."""


class WorkbookNotFoundError(ExcelDatabaseError):
    """An output workbook doesn't exist."""


class WorksheetNotFoundError(ExcelDatabaseError):
    """The worksheet in client/report_settings.py isn't in the workbook."""


class TableHeaderError(ExcelDatabaseError):
    """The worksheet has no headers, or a mapped header is in several columns."""


class MissingExcelColumnError(ExcelDatabaseError):
    """The worksheet lacks a column of its column dictionary."""


class WorkbookLockedError(ExcelDatabaseError):
    """The workbook is open in Excel or locked by another program."""


class WorkbookSaveError(ExcelDatabaseError):
    """The workbook couldn't be saved. The original file is unchanged."""


class ArchiveCollisionError(AppendDatabaseError):
    """No free archive file name is left for this date and Set Sample."""


class ArchiveCreationError(AppendDatabaseError):
    """An archive workbook couldn't be created, so nothing was appended."""


class PostAppendError(AppendDatabaseError):
    """Rows are in an output workbook, but a later step failed."""

    def __init__(self, message: str, appended_paths: list[Path], appended_row_count: int):
        super().__init__(message)
        self.appended_paths = appended_paths
        self.appended_row_count = appended_row_count


class PartialAppendError(PostAppendError):
    """One output workbook was saved, but the other couldn't be."""


class LastResponseSaveError(PostAppendError):
    """Both workbooks were saved, but last-response.json couldn't be updated."""
