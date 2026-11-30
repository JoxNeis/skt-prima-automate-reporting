"""Every reporting rule that management may change, in one file. See docs/report-settings.md."""

from typing import NamedTuple

from client.values import normalize_source_key

# region 1. VIEW COLUMNS (set-up/view.sql, summary_report)
# Change these when a column of the view is renamed.
VIEW_GROUP_ID = "ID Group / Cell"  # The group leader's ID, such as "U14C5".
VIEW_GROUP_NAME = "Nama Group / Cell"  # Such as "G14 - CELL 7". GROUP_MODELS gives its model.
VIEW_WORKER_ID = "ID PPSKT"
VIEW_WORKER_NAME = "Nama PPSKT"  # Optional: an older server may not send it.
VIEW_SET_SAMPLE = "Set Sample"  # Must not be empty.
VIEW_START = "Start"  # The inspection's start time. Its date is the inspection date.
VIEW_END = "End"  # Optional.
# "Avg CW [1]" is the weight of cigarettes 1-3 together, "Avg CW [2]" of cigarettes 4-6.
VIEW_CW = ("Avg CW [1]", "Avg CW [2]")
# Diameters of the 6 cigarettes: UB is the butt end (BE), UH the mouth end (ME).
VIEW_UB = tuple(f"UB [{number}]" for number in range(1, 7))
VIEW_UH = tuple(f"UH [{number}]" for number in range(1, 7))

# The server_config key whose value is the UNIT (the archive name and the Monitoring
# Plant's UNIT column). Set it to "UNIT" if a UNIT setting is ever added to the servers.
UNIT_SERVER_CONFIG_KEY = "LOKASI"
# endregion


# region 2. DEFECTS (Spec!Y3:AA24 of the calculation workbook)
class Defect(NamedTuple):
    view_column: str  # The view column holding the count.
    severity: int  # Spec column "Severity".
    category: str  # Spec column "Category": a key of VFI_CATEGORY_MULTIPLIERS.


# code: Defect. The code names the fields: "IF" gives nc_if (the count) and vfi_if (its VFI).
# The order is the order of the VFI columns.
DEFECTS = {
    "LV": Defect("Loose / Void", severity=5, category="L"),
    "WRINKLED": Defect("Wrinkled", severity=1, category="H"),
    "IC01": Defect("Improper Cut 1", severity=1, category="H"),
    "IC03": Defect("Improper Cut 3", severity=1, category="H"),
    "IC04": Defect("Improper Cut 4", severity=1, category="H"),
    "IC05": Defect("Improper Cut 5", severity=3, category="H"),
    "TPIS": Defect("TPIS", severity=1, category="H"),
    "W01": Defect("Weak / Open 1", severity=3, category="H"),
    "W03": Defect("Weak / Open 3", severity=5, category="H"),
    "W04": Defect("Weak / Open 4", severity=3, category="H"),
    "W05": Defect("Weak / Open 5", severity=3, category="H"),
    "W06": Defect("Weak / Open 6", severity=1, category="H"),
    "TR01": Defect("Tear / Ragged 1", severity=1, category="H"),
    "TR02": Defect("Tear / Ragged 2", severity=1, category="H"),
    "TBU": Defect("TBU", severity=1, category="H"),
    "PLEAT": Defect("Pleat", severity=1, category="H"),
    "TH": Defect("Tear / Hole", severity=3, category="H"),
    "SD": Defect("Smeared / Dirty", severity=5, category="H"),
    "AA": Defect("Artwork Alignment", severity=1, category="H"),
    "IF": Defect("Incompletely Field", severity=5, category="H"),
    "FM": Defect("Foreign Matter", severity=5, category="H"),
    "CS": Defect("Clove Spot", severity=1, category="H"),
}


def nc(code: str) -> str:
    """The field of a defect's count: nc("IF") is "nc_if"."""
    return f"nc_{code.lower()}"


def vfi(code: str) -> str:
    """The field of a defect's VFI: vfi("IF") is "vfi_if"."""
    return f"vfi_{code.lower()}"


# endregion


# region 3. VFI (the "VFI NC ..." formulas of the calculation workbook)
#   VFI = severity x multiplier x (count / VFI_SAMPLE_SIZE x 100) x VFI_FACTOR
#   and when severity is VFI_CAP_SEVERITY, the VFI is at most VFI_CAP.
# VFI, Total VFI Cig., %In Spec, % O and the targets are only calculated for this Bagian
# (the server's BAGIAN). Otherwise they stay empty, as in the workbook.
VFI_BAGIAN = "Rolling & Cutting"
VFI_SAMPLE_SIZE = 6  # Spec!R2 "Cig Sample".
VFI_FACTOR = 5  # Spec!AD2 "Factor Cig.".
VFI_CATEGORY_MULTIPLIERS = {"H": 1, "L": 1 / 10}  # "L" defects use (1/10) x count.
VFI_CAP = 30
VFI_CAP_SEVERITY = 1
# endregion


# region 4. CIGARETTE WEIGHT
# Each Avg CW is the weight of this many cigarettes, so each cigarette weighs Avg CW / 3.
CW_DIVISOR = 3
CIGARETTES_PER_SAMPLE = 6
# Each cigarette's weight is rounded to 0.01 g, then put in its 0.05 g range, such as
# "2.00-2.04" (Spec!U:V). The range's middle, 2.02, is the cigarette's CW, which the
# averages and %In Spec use, as the workbook's VLOOKUP does.
CW_RANGE_STEP_HUNDREDTHS = 5
# %In Spec and % O are counted over this many cigarettes ("/6*100" in the workbook), so a
# missing measurement counts as not in spec.
IN_SPEC_DIVISOR = 6
# How the archive's SPEC CW, SPEC ME and SPEC BE are written: the lowest - highest value in spec.
SPEC_TEXT_FORMAT = "{low:.2f} - {high:.2f}"
# endregion


# region 5. BRAND CODES (Spec!B:C of the calculation workbook, "No" and "Brand")
# model: Brand Code. A model that isn't listed gets an empty Brand Code, with a warning.
BRAND_CODES = {
    "DSS12": 1, "DSS16": 2, "DLE12": 3, "SAH12": 4, "SLE12": 5, "DSB12": 6,
    "PNK12": 7, "DRE12": 8, "MBC12": 9, "MCO12": 10, "DSB16": 11, "DTS12": 12,
    "SAL12": 13, "MKT12": 14, "SAI12": 15, "SLM12": 16, "SLN12": 17, "DLA12": 18,
    "MCS12": 19, "MKB12": 20, "SGO12": 21, "MKM12": 22, "MKC12": 23, "DTC12": 24,
}
# endregion


# region 6. PLANT FACTORIES (Spec!AF:AH of the calculation workbook)
# PLANT: (Factory, Product). Matched ignoring case. A plant that isn't listed gets an empty
# Factory and Product, with a warning.
PLANT_FACTORIES = {
    "RK1": ("PH", "SKT"),
    "RK2": ("PH", "SKT"),
    "MLG": ("PH", "SKT"),
    "KRS": ("PH", "SKT"),
    "REG1": ("PV", "SKT"),
    "REG2": ("PV", "SKT"),
    "REG3": ("PV", "SKT"),
}

# "Month Name" of each month, as the workbook's TEXT(..., "mmm") writes it.
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# endregion


# region 7. ARCHIVE
# One archive per Set Sample of each report, in OUTPUT_FILES.ARCHIVE_FOLDER of client-config.json:
#   <ARCHIVE_FOLDER>/<ARCHIVE_SUBFOLDER>/<ARCHIVE_FILE_NAME>
# Placeholders: {plant}, {unit}, {date} (the report's submission date), {iso_year},
# {iso_week}, {set_sample} and, in the file name only, {sequence}: one more than the
# highest existing file with the same name, starting at 1.
ARCHIVE_SUBFOLDER = "{plant}/{iso_year}/{iso_week:02d}"
ARCHIVE_FILE_NAME = "SKT_PRIMA_{plant}_{unit}_{date:%y_%m_%d}_{set_sample:02d}_{sequence:04d}.xlsx"
# Spaces in {plant} and {unit} become this, so "GEDUNG 14" is written "GEDUNG-14".
ARCHIVE_NAME_SPACE_REPLACEMENT = "-"
ARCHIVE_SHEET_NAME = "PRIMA_IPC_SKT"
ARCHIVE_TABLE_NAME = "Table_PRIMA_IPC"
ARCHIVE_TABLE_STYLE = "TableStyleLight16"
# endregion


# region FIELDS: what an output column can hold
# Besides these:
#   nc_<code>, vfi_<code>   a defect's count and VFI, such as nc_if and vfi_if (see DEFECTS)
#   ub_1 ... ub_6           UB [1-6], the BE diameters
#   uh_1 ... uh_6           UH [1-6], the ME diameters
#   cw_range_1 ... _6       each cigarette's weight range, such as "2.00-2.04"
#   cw_1 ... cw_6           each cigarette's CW: the middle of its range, such as 2.02
#   view:<column>           any view column as the server sent it, such as "view:Trial 1"
FIELDS = {
    "row_number": "One more than the highest number already in the column (the Monitoring Plant's NO)",
    "response_id": "ID tanggapan: YYMMDD###, continuing after cache/last-response.json",
    "submitted_at": "When the server sent the report",
    "inspected_at": "The view's Start (date and time)",
    "inspected_at_text": 'Start as text, "2026-11-23 12:16:16"',
    "ended_at": "The view's End",
    "inspection_date": "The date of Start",
    "year": "Year of Start",
    "week": "ISO week of Start (WEEKNUM(..., 21))",
    "month": "Month of Start, 1-12",
    "month_name": "Month of Start, from MONTH_NAMES",
    "plant": "The server's PLANT",
    "lokasi": "The server's LOKASI",
    "unit": "The server's UNIT_SERVER_CONFIG_KEY (LOKASI)",
    "bagian": "The server's BAGIAN",
    "machine_name": "The server's MACHINE_NAME",
    "machine_serial_code": "The server's MACHINE_SERIAL_CODE",
    "factory": "The plant's Factory, from PLANT_FACTORIES",
    "product": "The plant's Product, from PLANT_FACTORIES",
    "group_id": "The view's ID Group / Cell",
    "group_name": "The view's Nama Group / Cell",
    "worker_id": "The view's ID PPSKT",
    "worker_name": "The view's Nama PPSKT",
    "model": "The group's model in GROUP_MODELS, such as DSS12",
    "brand": "The model's brand in brand-config.json, such as DSS",
    "brand_code": "The model's code in BRAND_CODES",
    "loc_brand": 'LOKASI-model, such as "GEDUNG 14-DSS12"',
    "set_sample": "The view's Set Sample",
    "avg_cw_1": "Avg CW [1] / CW_DIVISOR: the weight of one of cigarettes 1-3",
    "avg_cw_2": "Avg CW [2] / CW_DIVISOR: the weight of one of cigarettes 4-6",
    "avg_cw_1_undivided": "Avg CW [1] as the view sent it",
    "avg_cw_2_undivided": "Avg CW [2] as the view sent it",
    "avg_cw": "Average of cw_1 ... cw_6",
    "avg_be": "Average of UB [1-6]",
    "avg_me": "Average of UH [1-6]",
    "target_cw": "The brand's TARGET_CW",
    "target_be": "The brand's TARGET_BE",
    "target_me": "The brand's TARGET_ME",
    "lsl_cw": "TARGET_CW - TOLERANCE_CW",
    "usl_cw": "TARGET_CW + TOLERANCE_CW",
    "lsl_be": "TARGET_BE - TOLERANCE_BE",
    "usl_be": "TARGET_BE + TOLERANCE_BE",
    "lsl_me": "TARGET_ME - TOLERANCE_ME",
    "usl_me": "TARGET_ME + TOLERANCE_ME",
    "spec_cw": "The CW spec as text, from SPEC_TEXT_FORMAT",
    "spec_be": "The BE spec as text",
    "spec_me": "The ME spec as text",
    "in_spec_cw": "% of cw_1 ... cw_6 within LSL-USL (0-100)",
    "in_spec_be": "% of UB [1-6] within LSL-USL (0-100)",
    "in_spec_me": "% of UH [1-6] within LSL-USL (0-100)",
    "out_low_cw": "% of cw_1 ... cw_6 below the LSL",
    "out_high_cw": "% of cw_1 ... cw_6 above the USL",
    "out_low_be": "% of UB [1-6] below the LSL",
    "out_high_be": "% of UB [1-6] above the USL",
    "out_low_me": "% of UH [1-6] below the LSL",
    "out_high_me": "% of UH [1-6] above the USL",
    "total_vfi_cig": "The sum of the VFI of every defect",
    **{nc(code): f"Count of {defect.view_column}" for code, defect in DEFECTS.items()},
    **{vfi(code): f"VFI of {defect.view_column}" for code, defect in DEFECTS.items()},
    **{f"ub_{number}": f"UB [{number}]" for number in range(1, 7)},
    **{f"uh_{number}": f"UH [{number}]" for number in range(1, 7)},
    **{f"cw_range_{number}": f"Weight range of cigarette {number}" for number in range(1, 7)},
    **{f"cw_{number}": f"CW of cigarette {number}: the middle of its range" for number in range(1, 7)},
}
VIEW_FIELD_PREFIX = "view:"
ROW_NUMBER_FIELD = "row_number"


def view(column: str) -> str:
    """The field of a view column as the server sent it: view("Trial 1") is "view:Trial 1"."""
    return f"{VIEW_FIELD_PREFIX}{column}"


def is_known_field(field: str) -> bool:
    if field.startswith(VIEW_FIELD_PREFIX):
        return bool(normalize_source_key(field[len(VIEW_FIELD_PREFIX):]))
    return field in FIELDS


# endregion


# region 8. OUTPUT COLUMNS
# The archive (template SKT_PRIMA_PLANT_UNIT_YY_MM_DD_SS_NNNN.xlsx). The archive is a new
# workbook, so its columns are exactly these, in this order.
ARCHIVE_COLUMNS = {
    "TANGGAL PENGIRIMAN": "submitted_at",
    "TANGGAL PEMERIKSAAN": "inspection_date",
    "PLANT": "plant",
    "LOKASI": "lokasi",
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

# SKT PRIMA MONITORING PLANT: rows are appended to this worksheet (an Excel Table is extended).
MONITORING_PLANT_SHEET = "DATABASE"
MONITORING_PLANT_COLUMNS = {
    "NO": ROW_NUMBER_FIELD,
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
    # The focus NCs, as VFI values.
    "IF": vfi("IF"),
    "IC04": vfi("IC04"),
    "IC05": vfi("IC05"),
    "W04": vfi("W04"),
    "W05": vfi("W05"),
    "SPEC_BOTTOM_UB": "lsl_be",
    "SPEC_UPPER_UB": "usl_be",
    "SPEC_BOTTOM_UH": "lsl_me",
    "SPEC_UPPER_UH": "usl_me",
    "SPEC_BOTTOM_CW": "lsl_cw",
    "SPEC_UPPER_CW": "usl_cw",
}

# SKT DATABASE IPC: rows are appended to this worksheet (an Excel Table is extended).
# Its other columns (Halaman terakhir, Bahasa utama, Seed, Batch No, MC - ..., and the
# FW, BL, ST and FM VFIs, which the PRIMA device doesn't measure) are left empty.
DATABASE_IPC_SHEET = "IPC_SKT"
DATABASE_IPC_COLUMNS = {
    "ID tanggapan": "response_id",
    "Tanggal pengiriman": "submitted_at",
    "Tanggal Pemeriksaan": "inspected_at_text",
    "Plant/Reg": "plant",
    "Lokasi": "lokasi",
    "Group/Cell": "group_id",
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
# endregion


def find_unknown_fields() -> list[str]:
    """Returns "<output>: <header> -> <field>" for each output column whose field doesn't exist."""
    outputs = {
        "ARCHIVE_COLUMNS": ARCHIVE_COLUMNS,
        "MONITORING_PLANT_COLUMNS": MONITORING_PLANT_COLUMNS,
        "DATABASE_IPC_COLUMNS": DATABASE_IPC_COLUMNS,
    }
    return [
        f"{name}: {header!r} -> {field!r}"
        for name, columns in outputs.items()
        for header, field in columns.items()
        if not is_known_field(field)
    ]
