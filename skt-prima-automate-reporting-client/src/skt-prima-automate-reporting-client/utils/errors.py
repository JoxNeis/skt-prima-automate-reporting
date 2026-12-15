from pathlib import Path


class ReportError(Exception):
    pass


class ConfigurationError(ReportError):
    pass


class DeviceNotFoundError(ReportError):
    pass


class InvalidInputError(ReportError):
    pass


class ExcelDatabaseError(ReportError):
    pass


class WorkbookNotFoundError(ExcelDatabaseError):
    pass


class WorksheetNotFoundError(ExcelDatabaseError):
    pass


class TableHeaderError(ExcelDatabaseError):
    pass


class MissingExcelColumnError(ExcelDatabaseError):
    pass


class WorkbookLockedError(ExcelDatabaseError):
    pass


class WorkbookSaveError(ExcelDatabaseError):
    pass


class ArchiveCollisionError(ReportError):
    pass


class ArchiveCreationError(ReportError):
    pass


class PostAppendError(ReportError):
    def __init__(self, message: str, appended_paths: list, appended_row_count: int):
        super().__init__(message)
        self.appended_paths: list[Path] = appended_paths
        self.appended_row_count = appended_row_count


class PartialAppendError(PostAppendError):
    pass


class LastResponseSaveError(PostAppendError):
    pass
