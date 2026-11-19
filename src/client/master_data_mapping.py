"""The dictionaries that turn the server's report (the summary_report view) into master data rows.

Edit this file when a column of set-up/view.sql or of the master data worksheet changes.

The master data is the "IPC SKT" worksheet of "Quality Inspection Report - Master Data.xlsx".
It has no Excel Table: row 1 holds the headers, and each row below is one sample.

- Data columns (A to EQ) hold the raw values. Only these are written by the append.
- Formula columns (ER to JA: CW, VFI, totals, averages, % in spec, date parts, targets...)
  calculate from the data columns and the Spec worksheet. The append never writes them:
  it copies each column's formula from the last row and moves it to the new row, so a
  formula such as =IF(N2122="","",VLOOKUP(N2122,Spec!$U$3:$V$250,2,FALSE)) becomes
  =IF(N2123="","",VLOOKUP(N2123,Spec!$U$3:$V$250,2,FALSE)).

- REPORT_TO_MASTER_COLUMNS: view columns copied straight into a master data column.
- CALCULATED_TO_MASTER_COLUMNS: values the client calculates or adds, and their master column.
- MASTER_DATA_COLUMN_MAPPING: both together. Only these master columns are written; the
  others stay empty, or get the column's formula if it has one.

Master columns are matched by name, ignoring case and repeated spaces, never by position.
Every view column, mapped or not, is also kept in the archive workbook.
"""

from client.values import normalize_source_key

# region VIEW COLUMNS (set-up/view.sql), as normalized by normalize_source_key()
# "Set Sample" in the view is ProcessH_Set: the sample's Set Sample. It must not be empty.
SOURCE_SET_SAMPLE_KEY = normalize_source_key("Set Sample")
# The group leader's member ID, written to Group/Cell.
SOURCE_GROUP_ID_KEY = normalize_source_key("ID Group / Cell")
# The group name, such as "G14 - CELL 7". GROUP_MODELS in client-config.json gives its model.
SOURCE_GROUP_NAME_KEY = normalize_source_key("Nama Group / Cell")
SOURCE_WORKER_ID_KEY = normalize_source_key("ID PPSKT")
SOURCE_START_KEY = normalize_source_key("Start")
# "Avg CW [1]" is the weight of cigarettes 1-3 together (scales 1 and 2), "Avg CW [2]" of
# cigarettes 4-6 (scales 3 and 4).
CW_SOURCE_KEYS = (normalize_source_key("Avg CW [1]"), normalize_source_key("Avg CW [2]"))
BE_SOURCE_KEYS = tuple(normalize_source_key(f"UB [{number}]") for number in range(1, 7))
ME_SOURCE_KEYS = tuple(normalize_source_key(f"UH [{number}]") for number in range(1, 7))
# endregion

# region CIGARETTE TYPE
# The master data has Reg., Slim and Cyl columns for each measurement. Every row so far is
# a regular cigarette, so the report is written to the Reg. columns. Change this to "Slim"
# or "Cyl" if the device measures another type.
CIGARETTE_TYPE = "Reg."
CIGARETTES_PER_SAMPLE = 6
# endregion

# region VIEW COLUMN -> MASTER DATA COLUMN
# The defect counts. The master's "VFI NC ..." columns are formulas that calculate the
# VFI from these counts. The view's "Trial 1" and "Reserved 2" to "Reserved 10" have no
# master column, so they're only archived.
REPORT_TO_MASTER_COLUMNS = {
    "Loose / Void": "NC LV",
    "Wrinkled": "NC Wrinkled",
    "Improper Cut 1": "NC IC 01",
    "Improper Cut 3": "NC IC 03",
    "Improper Cut 4": "NC IC 04",
    "Improper Cut 5": "NC IC 05",
    "TPIS": "NC TPIS",
    "Weak / Open 1": "NC Weak/Open 01",
    "Weak / Open 3": "NC Weak/Open 03",
    "Weak / Open 4": "NC Weak/Open 04",
    "Weak / Open 5": "NC Weak/Open 05",
    "Weak / Open 6": "NC Weak/Open 06",
    "Tear / Ragged 1": "NC Tear/Ragged 01",
    "Tear / Ragged 2": "NC Tear/Ragged 02",
    "TBU": "NC TBU",
    "Pleat": "NC Pleat",
    "Tear / Hole": "NC Tear/Hole",
    "Smeared / Dirty": "NC Smeared/Dirty",
    "Artwork Alignment": "NC Artwork Alignment",
    "Incompletely Field": "NC Incompletely Filled",
    "Foreign Matter": "NC Foreign Matter",
    "Clove Spot": "NC Clove Spot",
    # The diameters of the 6 cigarettes. UB is the butt end (BE), UH the mouth end (ME).
    **{f"UB [{number}]": f"Dia. BE - {CIGARETTE_TYPE} [{number}]" for number in range(1, 7)},
    **{f"UH [{number}]": f"Dia. ME - {CIGARETTE_TYPE} [{number}]" for number in range(1, 7)},
}
# The defect view columns, by normalized key: "Loose / Void" becomes "loose_void".
DEFECT_SOURCE_COLUMNS = tuple(column for column in REPORT_TO_MASTER_COLUMNS if not column.startswith(("UB", "UH")))
DEFECT_SOURCE_KEYS = tuple(normalize_source_key(column) for column in DEFECT_SOURCE_COLUMNS)
# endregion

# region CALCULATED AND METADATA FIELDS
RESPONSE_ID_KEY = "tanggapan_id"
SUBMITTED_AT_KEY = "tanggal_pengiriman"
INSPECTED_AT_KEY = "tanggal_pemeriksaan"  # From the view's "Start".
# Start as text, "2026-11-06 07:41:59", like the existing rows. The master's Year column
# is =LEFT(F2,4), which only works on text.
INSPECTED_AT_TEXT_KEY = "tanggal_pemeriksaan_text"
INSPECTED_AT_TEXT_FORMAT = "%Y-%m-%d %H:%M:%S"
WORKER_ID_KEY = "no_id_pekerja"  # From the view's "ID PPSKT".
SET_SAMPLE_KEY = SOURCE_SET_SAMPLE_KEY  # From the view's "Set Sample".
GROUP_KEY = "group"  # From the view's "ID Group / Cell".
# The model, such as "DSS12": the group's entry in GROUP_MODELS of client-config.json.
# Written to the master data's Brand column, which the Spec worksheet looks up.
MODEL_KEY = "model"
# The model's brand, such as "DSS", from brand-config.json. Its inspec requirement is used.
BRAND_KEY = "brand"
PLANT_KEY = "plant"  # From server-config.json on the server, sent in each response.
LOKASI_KEY = "lokasi"  # From server-config.json.
BAGIAN_KEY = "bagian"  # From server-config.json.
# The server device that sent the report, from its server-config.json. Archive only.
MACHINE_NAME_KEY = "machine_name"
MACHINE_SERIAL_CODE_KEY = "machine_serial_code"
# The sum of every defect count. Archive only: the master has its own formula.
TOTAL_VFI_CIG_KEY = "total_vfi_cig"

# The weight range of each cigarette, such as "2.00-2.04", which the master's CW formula
# looks up in Spec!U:V. Cigarettes 1-3 get Avg CW [1] / 3, and 4-6 get Avg CW [2] / 3.
CW_RANGE_KEYS = tuple(f"cw_range_{number}" for number in range(1, CIGARETTES_PER_SAMPLE + 1))
CW_RANGE_STEP_HUNDREDTHS = 5  # The ranges are 0.05 wide: 2.00-2.04, 2.05-2.09, ...

CALCULATED_TO_MASTER_COLUMNS = {
    RESPONSE_ID_KEY: "ID tanggapan",
    SUBMITTED_AT_KEY: "Tanggal pengiriman",
    INSPECTED_AT_TEXT_KEY: "Tanggal Pemeriksaan",
    PLANT_KEY: "Plant/Reg",
    LOKASI_KEY: "Lokasi",
    GROUP_KEY: "Group/Cell",
    WORKER_ID_KEY: "No ID Pekerja",
    MODEL_KEY: "Brand",
    SET_SAMPLE_KEY: "Set Sample",
    BAGIAN_KEY: "Bagian",
    **{
        key: f"Cig. Weight - {CIGARETTE_TYPE} [{number}]"
        for number, key in enumerate(CW_RANGE_KEYS, start=1)
    },
}

# Column names of the calculated and metadata fields in the archive workbook.
# View columns keep their name from the view.
ARCHIVE_FIELD_LABELS = {
    RESPONSE_ID_KEY: "Tanggapan ID",
    SUBMITTED_AT_KEY: "Tanggal Pengiriman",
    INSPECTED_AT_KEY: "Tanggal Pemeriksaan",
    INSPECTED_AT_TEXT_KEY: "Tanggal Pemeriksaan (Text)",
    PLANT_KEY: "Plant",
    LOKASI_KEY: "Lokasi",
    GROUP_KEY: "Group",
    WORKER_ID_KEY: "No Id Pekerja",
    BRAND_KEY: "Brand",
    MODEL_KEY: "Model",
    BAGIAN_KEY: "Bagian",
    SET_SAMPLE_KEY: "Set Sample",
    MACHINE_NAME_KEY: "Machine Name",
    MACHINE_SERIAL_CODE_KEY: "Machine Serial Code",
    "avg_cw_first": "Avg Cw [First]",
    "avg_cw_second": "Avg Cw [Second]",
    "avg_cw": "Avg Cw",
    "avg_dia_be": "Avg Dia Be",
    "avg_dia_me": "Avg Dia Me",
    "in_spec_cw": "In Spec Cw",
    "in_spec_be": "In Spec Be",
    "in_spec_me": "In Spec Me",
    TOTAL_VFI_CIG_KEY: "Total VFI Cig",
    **{key: f"CW Range [{number}]" for number, key in enumerate(CW_RANGE_KEYS, start=1)},
}
# endregion

# region THE COMPLETE MAPPING
# Normalized key -> master data column. This is what the append writes.
MASTER_DATA_COLUMN_MAPPING = {
    **CALCULATED_TO_MASTER_COLUMNS,
    **{normalize_source_key(column): master for column, master in REPORT_TO_MASTER_COLUMNS.items()},
}

# The append stops if the worksheet lacks one of these columns. A mapped column that isn't
# required is skipped with a warning. Remove a key from this set to make its column optional.
REQUIRED_MASTER_DATA_KEYS = frozenset(MASTER_DATA_COLUMN_MAPPING)

# A sample without one of these view columns means the view changed, so it's rejected.
# Their values may still be empty: measurements are then left out of the averages.
REQUIRED_SOURCE_KEYS = (
    SOURCE_WORKER_ID_KEY,
    SOURCE_START_KEY,
    SOURCE_SET_SAMPLE_KEY,
    SOURCE_GROUP_ID_KEY,
    SOURCE_GROUP_NAME_KEY,
    *CW_SOURCE_KEYS,
    *BE_SOURCE_KEYS,
    *ME_SOURCE_KEYS,
    *DEFECT_SOURCE_KEYS,
)
# endregion

# region LOOKUPS IN THE MASTER WORKBOOK
# Written values that the master's formulas look up in another worksheet. A value missing
# from its list would show #N/A in Excel, so the append warns about it (and still writes it).
# Key -> (worksheet, column letter, first row).
LOOKUP_CHECKS = {
    MODEL_KEY: ("Spec", "C", 3),
    **{key: ("Spec", "U", 3) for key in CW_RANGE_KEYS},
}
# endregion
