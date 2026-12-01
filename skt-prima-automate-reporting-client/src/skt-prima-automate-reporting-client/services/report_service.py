"""SKT DATABASE IPC (report workbook): every record is appended to its IPC_SKT worksheet."""
from config import CONFIG_REPORT_WORKBOOK
from report_settings import DATABASE_IPC_COLUMNS, DATABASE_IPC_SHEET
from services.excel_service import OutputTarget

REPORT_OUTPUT = OutputTarget(
    label="SKT DATABASE IPC",
    config_key=CONFIG_REPORT_WORKBOOK,
    sheet_name=DATABASE_IPC_SHEET,
    columns=DATABASE_IPC_COLUMNS,
)
