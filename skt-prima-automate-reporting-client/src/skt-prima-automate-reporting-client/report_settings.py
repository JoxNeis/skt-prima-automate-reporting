"""Every reporting rule that management may change, in one file.

Data that changes per brand/device lives in SQLite instead (edit it on the settings page):
  - defects (code, view column, severity, category)      -> non_conformities, categories
  - targets, tolerances, anomaly tolerances per brand    -> specifications
  - group -> brand / model, Brand Code (= subbrands.id)  -> groups, subbrands
  - plant, building, unit, bagian of a device            -> devices
"""
import re
from typing import NamedTuple

# region 1. VIEW COLUMNS (MySQL summary_report view on the server)
VIEW_GROUP_ID = "ID Group / Cell"  # The group leader's ID, such as "U14C5".
VIEW_GROUP_NAME = "Nama Group / Cell"  # Such as "G14 - CELL 7". Matched with groups.group_name.
VIEW_WORKER_ID = "ID PPSKT"
VIEW_WORKER_NAME = "Nama PPSKT"  # Optional.
VIEW_SET_SAMPLE = "Set Sample"  # Must not be empty.
VIEW_START = "Start"  # The inspection's start time. Its date is the inspection (report) date.
VIEW_END = "End"  # Optional.
# "Avg CW [1]" is the weight of cigarettes 1-3 together, "Avg CW [2]" of cigarettes 4-6.
VIEW_CW = ("Avg CW [1]", "Avg CW [2]")
# Diameters of the 6 cigarettes: UB is the butt end (BE), UH the mouth end (ME).
VIEW_UB = tuple(f"UB [{number}]" for number in range(1, 7))
VIEW_UH = tuple(f"UH [{number}]" for number in range(1, 7))
# endregion


# region 2. DEFECTS (rows of the non_conformities table)
class Defect(NamedTuple):
    code: str  # Names the fields: "IF" gives nc_if (the count) and vfi_if (its VFI).
    view_column: str  # The view column holding the count.
    severity: float  # Spec column "Severity".
    multiplier: float  # Its category's multiplier (categories.multiplier: H = 1, L = 0.1).


def nc(code: str) -> str:
    """The field of a defect's count: nc("IF") is "nc_if"."""
    return f"nc_{code.lower()}"


def vfi(code: str) -> str:
    """The field of a defect's VFI: vfi("IF") is "vfi_if"."""
    return f"vfi_{code.lower()}"
# endregion


# region 3. VFI
#   VFI = severity x multiplier x (count / VFI_SAMPLE_SIZE x 100) x VFI_FACTOR
#   (multiplier = the defect's category multiplier, from the categories table)
#   and when severity is VFI_CAP_SEVERITY, the VFI is at most VFI_CAP.
# VFI, Total VFI Cig., %In Spec, % O and the targets are only calculated for this Bagian
# (devices.bagian). Otherwise they stay empty, as in the calculation workbook.
VFI_BAGIAN = "Rolling & Cutting"
VFI_SAMPLE_SIZE = 6
VFI_FACTOR = 5
VFI_CAP = 30
VFI_CAP_SEVERITY = 1
# endregion


# region 4. CIGARETTE WEIGHT
CW_DIVISOR = 3  # Each Avg CW is the weight of 3 cigarettes.
CIGARETTES_PER_SAMPLE = 6
# Each cigarette's weight is rounded to 0.01 g, then put in its 0.05 g range ("2.00-2.04").
# The range's middle (2.02) is the cigarette's CW, used by the averages and %In Spec.
CW_RANGE_STEP_HUNDREDTHS = 5
IN_SPEC_DIVISOR = 6  # A missing measurement counts as not in spec.
SPEC_TEXT_FORMAT = "{low:.2f} - {high:.2f}"
# endregion


# region 5. PLANT FACTORIES
# PLANT: (Factory, Product). Matched ignoring case.
PLANT_FACTORIES = {
    "RK1": ("PH", "SKT"),
    "RK2": ("PH", "SKT"),
    "MLG": ("PH", "SKT"),
    "KRS": ("PH", "SKT"),
    "REG1": ("PV", "SKT"),
    "REG2": ("PV", "SKT"),
    "REG3": ("PV", "SKT"),
}
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# endregion


# region 6. ARCHIVE
# One archive per report date and Set Sample, in archive_folder_path:
#   <archive_folder_path>/<ARCHIVE_SUBFOLDER>/<ARCHIVE_FILE_NAME>
# Placeholders: {plant}, {building}, {unit} (from the device), {report_date} (the inspection
# date), {created} (when the archive was made), {iso_year}, {iso_week} (of report_date),
# {set_sample} and, in the file name only, {sequence}: one more than the highest existing file
# with the same name.
# Archives are kept even if a later step fails, so nothing measured is lost.
ARCHIVE_SUBFOLDER = "{plant}/{iso_year}/{iso_week:02d}"
ARCHIVE_FILE_NAME = (
    "{plant}_{building}_{unit}_{report_date:%y%m%d}_{created:%y%m%d%H%M%S}_{set_sample:02d}_{sequence:03d}.xlsx"
)
# Spaces in plant/building/unit become this, so "GEDUNG 14" is written "GEDUNG-14".
ARCHIVE_NAME_SPACE_REPLACEMENT = "-"
ARCHIVE_SHEET_NAME = "PRIMA_IPC_SKT"
ARCHIVE_TABLE_NAME = "Table_PRIMA_IPC"
ARCHIVE_TABLE_STYLE = "TableStyleLight16"
# endregion


# region 6b. ROW UUID
# Every row written (archive, Monitoring Plant, Database IPC, Anomaly) gets this ID, so a row can
# be found in every workbook: PLANT_UNIT_YYMMDD_NNNN, such as RK2_UNIT-6_261130_0001.
# {report_date} is the inspection date; NNNN counts per plant + unit + date (row_sequences table)
# and is saved once the report reached the workbooks, so a retried report keeps its IDs.
ROW_UUID_FORMAT = "{plant}_{unit}_{report_date:%y%m%d}_{number:04d}"
ROW_UUID_FIELD = "row_uuid"
ROW_UUID_HEADER = "UUID"
# Headers added at the end of an existing workbook's table when missing (instead of an error).
ADD_MISSING_COLUMNS = {ROW_UUID_HEADER}
# endregion


# region FIELDS: what an output column can hold
# Besides these:
#   nc_<code>, vfi_<code>   a defect's count and VFI (codes from non_conformities)
#   ub_1 ... ub_6, uh_1 ... uh_6, cw_range_1 ... cw_range_6, cw_1 ... cw_6
#   view:<column>           any view column as the server sent it, such as "view:Trial 1"
FIELDS = {
    "row_number": "One more than the highest number already in the column (the Monitoring Plant's NO)",
    "response_id": "ID tanggapan: YYMMDD###, continuing after configurations.last_response_id",
    "row_uuid": "The row's ID in every workbook: PLANT_UNIT_YYMMDD_NNNN (ROW_UUID_FORMAT)",
    "submitted_at": "When the server sent the report",
    "inspected_at": "The view's Start (date and time)",
    "inspected_at_text": 'Start as text, "2026-11-23 12:16:16"',
    "ended_at": "The view's End",
    "inspection_date": "The date of Start",
    "year": "Year of Start",
    "week": "ISO week of Start",
    "month": "Month of Start, 1-12",
    "month_name": "Month of Start, from MONTH_NAMES",
    "plant": "The device's plant",
    "lokasi": "The device's building",
    "building": "The device's building",
    "unit": "The device's unit",
    "bagian": "The device's bagian",
    "machine_name": "The device's name",
    "machine_serial_code": "The device's serial code",
    "factory": "The plant's Factory, from PLANT_FACTORIES",
    "product": "The plant's Product, from PLANT_FACTORIES",
    "group_id": "The view's ID Group / Cell",
    "group_name": "The view's Nama Group / Cell",
    "group_number": "The group's group_number (groups table, settings page)",
    "worker_id": "The view's ID PPSKT",
    "worker_name": "The view's Nama PPSKT",
    "model": "The group's model (subbrand code, else brand code), such as DSS12",
    "brand": "The group's brand name",
    "brand_code": "The subbrand's id",
    "loc_brand": 'building-model, such as "GEDUNG 14-DSS12"',
    "set_sample": "The view's Set Sample",
    "avg_cw_1": "Avg CW [1] / CW_DIVISOR: the weight of one of cigarettes 1-3",
    "avg_cw_2": "Avg CW [2] / CW_DIVISOR: the weight of one of cigarettes 4-6",
    "avg_cw_1_undivided": "Avg CW [1] as the view sent it",
    "avg_cw_2_undivided": "Avg CW [2] as the view sent it",
    "avg_cw": "Average of cw_1 ... cw_6",
    "avg_be": "Average of UB [1-6]",
    "avg_me": "Average of UH [1-6]",
    **{f"{kind}_{key}": f"{kind} of {key.upper()}"
       for kind in ("target", "lsl", "usl", "spec", "in_spec", "out_low", "out_high")
       for key in ("cw", "be", "me")},
    "total_vfi_cig": "The sum of the VFI of every defect",
    "anomaly": "Which readings are past the anomaly tolerance, such as \"BE, CW\"",
    "anomaly_be": "The BE readings past the anomaly tolerance",
    "anomaly_me": "The ME readings past the anomaly tolerance",
    "anomaly_cw": "The CW readings past the anomaly tolerance",
    "anomaly_target_be": "The brand's burn_end target (always filled, unlike target_be)",
    "anomaly_target_me": "The brand's mouth_end target",
    "anomaly_target_cw": "The brand's cigarette_weight target",
    "anomaly_tolerance_be": "The brand's burn_end_anomaly_tolerance",
    "anomaly_tolerance_me": "The brand's mouth_end_anomaly_tolerance",
    "anomaly_tolerance_cw": "The brand's cigarette_weight_anomaly_tolerance",
    **{f"ub_{number}": f"UB [{number}]" for number in range(1, 7)},
    **{f"uh_{number}": f"UH [{number}]" for number in range(1, 7)},
    **{f"cw_range_{number}": f"Weight range of cigarette {number}" for number in range(1, 7)},
    **{f"cw_{number}": f"CW of cigarette {number}: the middle of its range" for number in range(1, 7)},
}
VIEW_FIELD_PREFIX = "view:"
ROW_NUMBER_FIELD = "row_number"
_DEFECT_FIELD = re.compile(r"(nc|vfi)_[0-9a-z_]+")

# Whole-number fields: shown as 0, every other number as EXCEL_DECIMAL_FORMAT (config.py).
INTEGER_FIELDS = {
    "row_number", "set_sample", "year", "week", "month", "brand_code", "response_id", "worker_id", "group_id",
    "group_number",
}


def view(column: str) -> str:
    """The field of a view column as the server sent it: view("Trial 1") is "view:Trial 1"."""
    return f"{VIEW_FIELD_PREFIX}{column}"


def is_integer_field(field: str) -> bool:
    """True for whole-number fields: INTEGER_FIELDS and defect counts (nc_<code>)."""
    return field in INTEGER_FIELDS or field.startswith("nc_")


def is_known_field(field: str) -> bool:
    if field.startswith(VIEW_FIELD_PREFIX):
        return bool(field[len(VIEW_FIELD_PREFIX):].strip())
    return field in FIELDS or bool(_DEFECT_FIELD.fullmatch(field))
# endregion


# region 7. OUTPUT COLUMNS
# The archive is a new workbook, so its columns are exactly these, in this order.
ARCHIVE_COLUMNS = {
    ROW_UUID_HEADER: ROW_UUID_FIELD,
    "TANGGAL PENGIRIMAN": "submitted_at",
    "TANGGAL PEMERIKSAAN": "inspection_date",
    "PLANT": "plant",
    "LOKASI": "lokasi",
    "UNIT": "unit",
    "BAGIAN": "bagian",
    "MACHINE NAME": "machine_name",
    "MACHINE SERIAL CODE": "machine_serial_code",
    "ID GROUP": "group_id",
    "NAMA GROUP": "group_name",
    "NO ID PEKERJA": "worker_id",
    "NAMA PEKERJA": "worker_name",
    "BRAND": "model",
    "SET SAMPLE": "set_sample",
    "START INSPECTION": "inspected_at",
    "END INSPECTION": "ended_at",
    **{f"UB [{number}]": f"ub_{number}" for number in range(1, 7)},
    **{f"UH [{number}]": f"uh_{number}" for number in range(1, 7)},
    "AVG CW [1]": "avg_cw_1",
    "AVG CW [2]": "avg_cw_2",
    "AVG CW [1] - UNDIVIDED": "avg_cw_1_undivided",
    "AVG CW [2] - UNDIVIDED": "avg_cw_2_undivided",
    "AVG CW": "avg_cw",
    "AVG DIA BE": "avg_be",
    "AVG DIA ME": "avg_me",
    "SPEC CW": "spec_cw",
    "SPEC ME": "spec_me",
    "SPEC BE": "spec_be",
    "IN SPEC CW": "in_spec_cw",
    "IN SPEC ME": "in_spec_me",
    "IN SPEC BE": "in_spec_be",
    "LOOSE / VOID": nc("LV"),
    "WRINKLED": nc("WRINKLED"),
    "IMPROPER CUT 1": nc("IC01"),
    "IMPROPER CUT 3": nc("IC03"),
    "IMPROPER CUT 4": nc("IC04"),
    "IMPROPER CUT 5": nc("IC05"),
    "TPIS": nc("TPIS"),
    "WEAK / OPEN 1": nc("W01"),
    "WEAK / OPEN 3": nc("W03"),
    "WEAK / OPEN 4": nc("W04"),
    "WEAK / OPEN 5": nc("W05"),
    "WEAK / OPEN 6": nc("W06"),
    "TEAR / RAGGED 1": nc("TR01"),
    "TEAR / RAGGED 2": nc("TR02"),
    "TBU": nc("TBU"),
    "PLEAT": nc("PLEAT"),
    "TEAR / HOLE": nc("TH"),
    "SMEARED / DIRTY": nc("SD"),
    "ARTWORK ALIGNMENT": nc("AA"),
    "INCOMPLETELY FIELD": nc("IF"),
    "FOREIGN MATTER": nc("FM"),
    "CLOVE SPOT": nc("CS"),
    "TRIAL 1": view("Trial 1"),
    **{f"RESERVED {number}": view(f"Reserved {number}") for number in range(2, 11)},
    **{f"CW RANGE [{number}]": f"cw_range_{number}" for number in range(1, 7)},
    "VFI NC LV": vfi("LV"),
    "VFI NC WRINKLED": vfi("WRINKLED"),
    "VFI NC IC 01": vfi("IC01"),
    "VFI NC IC 03": vfi("IC03"),
    "VFI NC IC 04": vfi("IC04"),
    "VFI NC IC 05": vfi("IC05"),
    "VFI NC TPIS": vfi("TPIS"),
    "VFI NC WEAK/OPEN 01": vfi("W01"),
    "VFI NC WEAK/OPEN 03": vfi("W03"),
    "VFI NC WEAK/OPEN 04": vfi("W04"),
    "VFI NC WEAK/OPEN 05": vfi("W05"),
    "VFI NC WEAK/OPEN 06": vfi("W06"),
    "VFI NC TEAR/RAGGED 01": vfi("TR01"),
    "VFI NC TEAR/RAGGED 02": vfi("TR02"),
    "VFI NC TBU": vfi("TBU"),
    "VFI NC PLEAT": vfi("PLEAT"),
    "VFI NC TEAR/HOLE": vfi("TH"),
    "VFI NC SMEARED/DIRTY": vfi("SD"),
    "VFI NC ARTWORK ALIGNMENT": vfi("AA"),
    "VFI NC INCOMPLETELY FILLED": vfi("IF"),
    "VFI NC FOREIGN MATTER": vfi("FM"),
    "VFI NC CLOVE SPOT": vfi("CS"),
    "TOTAL VFI CIG": "total_vfi_cig",
}

# SKT PRIMA MONITORING PLANT (monitoring_workbook_path): rows appended to this worksheet.
MONITORING_PLANT_SHEET = "DATABASE"
MONITORING_PLANT_COLUMNS = {
    "NO": ROW_NUMBER_FIELD,
    ROW_UUID_HEADER: ROW_UUID_FIELD,
    "TANGGAL": "inspection_date",
    "ID PEKERJA": "worker_id",
    "PEKERJA": "worker_name",
    "BRAND": "model",
    "GEDUNG": "lokasi",
    "UNIT": "unit",
    **{f"UB [{number}]": f"ub_{number}" for number in range(1, 7)},
    **{f"UH [{number}]": f"uh_{number}" for number in range(1, 7)},
    "CW [1]": "avg_cw_1",
    "CW [2]": "avg_cw_2",
    # The defect counts as the view sent them (nc_<code>), not their VFI.
    "IF": nc("IF"),
    "IC04": nc("IC04"),
    "IC05": nc("IC05"),
    "W04": nc("W04"),
    "W05": nc("W05"),
    "SPEC_BOTTOM_UB": "lsl_be",
    "SPEC_UPPER_UB": "usl_be",
    "SPEC_BOTTOM_UH": "lsl_me",
    "SPEC_UPPER_UH": "usl_me",
    "SPEC_BOTTOM_CW": "lsl_cw",
    "SPEC_UPPER_CW": "usl_cw",
}

# SKT DATABASE IPC (report_workbook_path): rows appended to this worksheet.
DATABASE_IPC_SHEET = "IPC_SKT"
DATABASE_IPC_COLUMNS = {
    # The row UUID (such as RK2_UNIT-6_261130_0001) goes in "ID tanggapan": no separate UUID column.
    "ID tanggapan": ROW_UUID_FIELD,
    "Tanggal pengiriman": "submitted_at",
    "Tanggal Pemeriksaan": "inspected_at_text",
    "Plant/Reg": "plant",
    "Lokasi": "unit",
    "Group/Cell": "group_number",
    "No ID Pekerja": "worker_id",
    "Brand": "model",
    "Set Sample": "set_sample",
    "Bagian": "bagian",
    "VFI NC LV": vfi("LV"),
    "VFI NC Wrinkled": vfi("WRINKLED"),
    "VFI NC IC 01": vfi("IC01"),
    "VFI NC IC 03": vfi("IC03"),
    "VFI NC IC 04": vfi("IC04"),
    "VFI NC IC 05": vfi("IC05"),
    "VFI NC TPIS": vfi("TPIS"),
    "VFI NC Weak/Open 01": vfi("W01"),
    "VFI NC Weak/Open 03": vfi("W03"),
    "VFI NC Weak/Open 04": vfi("W04"),
    "VFI NC Weak/Open 05": vfi("W05"),
    "VFI NC Weak/Open 06": vfi("W06"),
    "VFI NC Tear/Ragged 01": vfi("TR01"),
    "VFI NC Tear/Ragged 02": vfi("TR02"),
    "VFI NC TBU": vfi("TBU"),
    "VFI NC Pleat": vfi("PLEAT"),
    "VFI NC Tear/Hole": vfi("TH"),
    "VFI NC Smeared/Dirty": vfi("SD"),
    "VFI NC Artwork Alignment": vfi("AA"),
    "VFI NC Incompletely Filled": vfi("IF"),
    "VFI NC Foreign Matter": vfi("FM"),
    "VFI NC Clove Spot": vfi("CS"),
    "Total VFI Cig.": "total_vfi_cig",
    "Avg. CW": "avg_cw",
    "Avg. Dia. BE": "avg_be",
    "Avg. Dia. ME": "avg_me",
    "%In Spec CW": "in_spec_cw",
    "%In Spec Dia. BE": "in_spec_be",
    "%In Spec Dia. ME": "in_spec_me",
    "% O CW Low": "out_low_cw",
    "% O CW High": "out_high_cw",
    "% O BE Low": "out_low_be",
    "% O BE High": "out_high_be",
    "% O ME Low": "out_low_me",
    "% O ME High": "out_high_me",
    "Date": "inspection_date",
    "Year": "year",
    "Week": "week",
    "Month": "month",
    "Month Name": "month_name",
    "Brand Code": "brand_code",
    "Factory": "factory",
    "Product": "product",
    "Target CW": "target_cw",
    "Target Dia. ME": "target_me",
    "Target Dia. BE": "target_be",
    "Loc.-Brand": "loc_brand",
}

# ANOMALY (anomaly_workbook_path): an inspection with any reading past its brand's anomaly
# tolerance is appended here. If the workbook doesn't exist it is created with these headers.
ANOMALY_SHEET = "ANOMALY"
ANOMALY_TABLE_NAME = "Table_ANOMALY"
ANOMALY_COLUMNS = {
    "NO": ROW_NUMBER_FIELD,
    ROW_UUID_HEADER: ROW_UUID_FIELD,
    "ID TANGGAPAN": "response_id",
    "TANGGAL PENGIRIMAN": "submitted_at",
    "TANGGAL PEMERIKSAAN": "inspection_date",
    "START INSPECTION": "inspected_at",
    "PLANT": "plant",
    "GEDUNG": "lokasi",
    "UNIT": "unit",
    "MACHINE NAME": "machine_name",
    "MACHINE SERIAL CODE": "machine_serial_code",
    "ID GROUP": "group_id",
    "NAMA GROUP": "group_name",
    "ID PEKERJA": "worker_id",
    "PEKERJA": "worker_name",
    "BRAND": "model",
    "SET SAMPLE": "set_sample",
    "ANOMALY": "anomaly",
    **{f"UB [{number}]": f"ub_{number}" for number in range(1, 7)},
    **{f"UH [{number}]": f"uh_{number}" for number in range(1, 7)},
    "CW [1]": "avg_cw_1",
    "CW [2]": "avg_cw_2",
    "TARGET BE": "anomaly_target_be",
    "ANOMALY TOLERANCE BE": "anomaly_tolerance_be",
    "TARGET ME": "anomaly_target_me",
    "ANOMALY TOLERANCE ME": "anomaly_tolerance_me",
    "TARGET CW": "anomaly_target_cw",
    "ANOMALY TOLERANCE CW": "anomaly_tolerance_cw",
}
# endregion


def find_unknown_fields() -> list:
    """"<output>: <header> -> <field>" for each output column whose field doesn't exist."""
    outputs = {
        "ARCHIVE_COLUMNS": ARCHIVE_COLUMNS,
        "MONITORING_PLANT_COLUMNS": MONITORING_PLANT_COLUMNS,
        "DATABASE_IPC_COLUMNS": DATABASE_IPC_COLUMNS,
        "ANOMALY_COLUMNS": ANOMALY_COLUMNS,
    }
    return [
        f"{name}: {header!r} -> {field!r}"
        for name, columns in outputs.items()
        for header, field in columns.items()
        if not is_known_field(field)
    ]
