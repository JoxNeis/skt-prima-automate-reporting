"""SKT PRIMA MONITORING PLANT: every record is appended to its DATABASE worksheet."""
from config import CONFIG_MONITORING_WORKBOOK
from report_settings import MONITORING_PLANT_COLUMNS, MONITORING_PLANT_SHEET
from services.excel_service import OutputTarget

MONITORING_OUTPUT = OutputTarget(
    label="SKT PRIMA MONITORING PLANT",
    config_key=CONFIG_MONITORING_WORKBOOK,
    sheet_name=MONITORING_PLANT_SHEET,
    columns=MONITORING_PLANT_COLUMNS,
)
