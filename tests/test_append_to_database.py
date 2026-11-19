"""Tests for the client's append of the report to the Excel master data (src/client/).

Run: python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from client import append_to_database, archive, brands, configuration, errors, excel_database, response_ids  # noqa: E402
from client import master_data_mapping as mapping  # noqa: E402
from client.report_conversion import calculate_cw_range, parse_set_sample  # noqa: E402

JAKARTA = ZoneInfo("Asia/Jakarta")
SHEET = "IPC SKT"

# The data columns of the master data, like "IPC SKT" in the real workbook.
DATA_HEADERS = [
    "ID tanggapan",
    "Tanggal pengiriman",
    "Halaman terakhir",
    "Bahasa utama",
    "Seed",
    "Tanggal Pemeriksaan",
    "Plant/Reg",
    "Lokasi",
    "Group/Cell",
    "No ID Pekerja",
    "Brand",
    "Set Sample",
    "Bagian",
    *(f"Cig. Weight - Reg. [{number}]" for number in range(1, 7)),
    *(column for column in mapping.REPORT_TO_MASTER_COLUMNS.values() if column.startswith("NC ")),
    *(f"Dia. BE - Reg. [{number}]" for number in range(1, 7)),
    *(f"Dia. ME - Reg. [{number}]" for number in range(1, 7)),
    # Also a formula header below: a mapped name found twice uses the data column.
    "FW-Scratched/Marked",
]
COLUMN = {header: index for index, header in enumerate(DATA_HEADERS, start=1)}


def letter(header):
    from openpyxl.utils import get_column_letter
    return get_column_letter(COLUMN[header])


# The formula columns, written for row 2. The append moves them to each new row.
FORMULA_HEADERS = {
    "CW - Reg. [1]": f'=IF({letter("Cig. Weight - Reg. [1]")}2="","",VLOOKUP({letter("Cig. Weight - Reg. [1]")}2,Spec!$U$3:$V$250,2,FALSE))',
    "Avg. Dia. BE": f'=IF(SUM({letter("Dia. BE - Reg. [1]")}2:{letter("Dia. BE - Reg. [6]")}2)=0,"",AVERAGE({letter("Dia. BE - Reg. [1]")}2:{letter("Dia. BE - Reg. [6]")}2))',
    "Year": f'=IF({letter("Tanggal Pemeriksaan")}2="","",LEFT({letter("Tanggal Pemeriksaan")}2,4))',
    "FW-Scratched/Marked": f"=Spec!$Z$25*{letter('FW-Scratched/Marked')}2",
}
HEADERS = DATA_HEADERS + list(FORMULA_HEADERS)
FORMULA_COLUMN = {header: len(DATA_HEADERS) + index for index, header in enumerate(FORMULA_HEADERS, start=1)}

# One row of the summary_report view in set-up/view.sql.
SAMPLE = {
    "ID Group / Cell": "105569",
    "Nama Group / Cell": "G14 - CELL 7",
    "ID PPSKT": "317057",
    "Nama PPSKT": "Anjarwati",
    "Set Sample": 1,
    **{column: 0 for column in mapping.DEFECT_SOURCE_COLUMNS},
    "Loose / Void": "2.00",
    "Trial 1": 0,
    **{f"Reserved {number}": 0 for number in range(2, 11)},
    "UB [1]": "9.93", "UB [2]": 9.24, "UB [3]": 9.71, "UB [4]": 9.67, "UB [5]": 9.3, "UB [6]": 10.0,
    "UH [1]": 7.54, "UH [2]": 8.05, "UH [3]": 8.24, "UH [4]": 8.4, "UH [5]": 8.12, "UH [6]": 8.0,
    "Avg CW [1]": 6.06,
    "Avg CW [2]": 8.1,
    "Start": "2026-11-06T07:41:59",
    "End": "2026-11-06T07:46:03",
    "Tanggal": "2026-11-06",
}

SAI_REQUIREMENT = {
    "TARGET_CW": 2.02, "TOLERANCE_CW": 0.14,
    "TARGET_ME": 8.0, "TOLERANCE_ME": 0.25,
    "TARGET_BE": 10.0, "TOLERANCE_BE": 0.25,
}

CLIENT_CONFIG = {
    # Relative to the test's project folder.
    "MASTER_DATA": {"EXCEL_PATH": "excel/database.xlsx", "SHEET_NAME": ""},
    # Matched ignoring case and repeated spaces.
    "GROUP_MODELS": {"g14 -  cell 7": "SAI12", "G14 - CELL 8": "dss16"},
}

BRAND_CONFIG = {
    "BRANDS": {
        "SAI": {"MODELS": ["SAI12"], "INSPEC_REQUIREMENTS": SAI_REQUIREMENT},
        # A different CW spec, so the tests can tell which brand's entry was used.
        "DSS": {
            "MODELS": ["DSS12", "DSS16"],
            "INSPEC_REQUIREMENTS": {**SAI_REQUIREMENT, "TARGET_CW": 2.36, "TOLERANCE_CW": 0.35},
        },
    },
}

# The server's server-config.json, as sent in the response.
SERVER_CONFIG = {
    "PLANT": "RK1", "LOKASI": "U6", "BAGIAN": "Rolling & Cutting",
    "MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-001",
}


class SetSampleTests(unittest.TestCase):
    """Set Sample is the view's value, never calculated on the client."""

    def test_whole_numbers_are_accepted(self):
        for value, expected in ((1, 1), (2, 2), ("2", 2), (2.0, 2), ("1.00", 1)):
            with self.subTest(value=value):
                self.assertEqual(parse_set_sample(value, "sample"), expected)

    def test_empty_or_invalid_set_sample_is_rejected(self):
        for value in (None, "", "null", "x", 0, 1.5):
            with self.subTest(value=value), self.assertRaises(errors.InvalidInputError):
                parse_set_sample(value, "sample")


class CwRangeTests(unittest.TestCase):
    """Each cigarette's weight is written as the range the Spec worksheet looks up."""

    def test_weights_fall_in_their_0_05_range(self):
        cases = {2.02: "2.00-2.04", 2.0: "2.00-2.04", 2.04: "2.00-2.04", 2.05: "2.05-2.09",
                 2.044: "2.00-2.04", 2.045: "2.05-2.09", 1.234: "1.20-1.24", 2.7: "2.70-2.74"}
        for weight, expected in cases.items():
            with self.subTest(weight=weight):
                self.assertEqual(calculate_cw_range(weight), expected)

    def test_missing_weight_has_no_range(self):
        self.assertIsNone(calculate_cw_range(None))


class ResponseIdTests(unittest.TestCase):
    def test_numbering_continues_on_the_same_date(self):
        records = response_ids.assign_response_ids([{}, {}], "261106009", date(2026, 11, 6))
        self.assertEqual([record["tanggapan_id"] for record in records], ["261106010", "261106011"])

    def test_numbering_starts_at_001_on_a_new_date(self):
        records = response_ids.assign_response_ids([{}], "261105007", date(2026, 11, 6))
        self.assertEqual(records[0]["tanggapan_id"], "261106001")

    def test_old_hyphenated_last_id_still_continues(self):
        records = response_ids.assign_response_ids([{}], "261106-009", date(2026, 11, 6))
        self.assertEqual(records[0]["tanggapan_id"], "261106010")

    def test_numbering_starts_at_001_without_a_last_id(self):
        records = response_ids.assign_response_ids([{}], None, date(2026, 11, 6))
        self.assertEqual(records[0]["tanggapan_id"], "261106001")


class ColumnMappingTests(unittest.TestCase):
    def test_missing_required_column_raises(self):
        headers = [header for header in HEADERS if header != "Brand"]
        with self.assertRaises(errors.MissingExcelColumnError) as context:
            excel_database.validate_excel_columns(headers)
        self.assertIn("'Brand'", str(context.exception))

    def test_missing_optional_column_is_reported_and_skipped(self):
        headers = [header for header in HEADERS if header != "Brand"]
        required = mapping.REQUIRED_MASTER_DATA_KEYS - {mapping.MODEL_KEY}
        with self.assertLogs(excel_database.LOGGER, "WARNING") as logs:
            resolved = excel_database.validate_excel_columns(headers, required_keys=required)
        self.assertNotIn(mapping.MODEL_KEY, resolved)
        self.assertIn("Brand", logs.output[0])

    def test_headers_match_by_name_ignoring_case_and_spaces(self):
        headers = ["  set   SAMPLE ", "Plant/Reg"]
        resolved, _ = excel_database.resolve_excel_columns(headers, {"set_sample": "Set Sample", "plant": "Plant/Reg"})
        row = excel_database.map_data_to_excel_columns({"set_sample": 2, "plant": "RK1", "unmapped": "x"}, resolved)
        self.assertEqual(row, {1: 2, 2: "RK1"})

    def test_header_found_twice_uses_the_column_without_a_formula(self):
        headers = ["FW-Scratched/Marked", "Other", "FW-Scratched/Marked"]
        resolved, _ = excel_database.resolve_excel_columns(headers, {"fw": "FW-Scratched/Marked"}, formula_columns={3})
        self.assertEqual(resolved, {"fw": 1})
        with self.assertRaises(errors.TableHeaderError):
            excel_database.resolve_excel_columns(headers, {"fw": "FW-Scratched/Marked"})

    def test_defects_and_diameters_go_to_the_new_data_columns(self):
        self.assertEqual(mapping.MASTER_DATA_COLUMN_MAPPING["loose_void"], "NC LV")
        self.assertEqual(mapping.MASTER_DATA_COLUMN_MAPPING["ub_1"], "Dia. BE - Reg. [1]")
        self.assertEqual(mapping.MASTER_DATA_COLUMN_MAPPING["uh_6"], "Dia. ME - Reg. [6]")
        self.assertEqual(mapping.MASTER_DATA_COLUMN_MAPPING["cw_range_4"], "Cig. Weight - Reg. [4]")
        # The master's formulas calculate these, so they're never written.
        written = set(mapping.MASTER_DATA_COLUMN_MAPPING.values())
        for formula_column in ("VFI NC LV", "Avg. CW", "%In Spec CW", "Total VFI Cig."):
            self.assertNotIn(formula_column, written)


class FormulaMoveTests(unittest.TestCase):
    def test_relative_references_follow_the_row_and_absolute_ones_stay(self):
        formula = "=IF($K2122=\"\",\"\",VLOOKUP(N2122,Spec!$U$3:$V$250,2,FALSE)+'IPC SKT'!AF2122)"
        moved = excel_database.move_formula(formula, 148, 2122, 2125)
        self.assertEqual(moved, "=IF($K2125=\"\",\"\",VLOOKUP(N2125,Spec!$U$3:$V$250,2,FALSE)+'IPC SKT'!AF2125)")


class ClientConfigTests(unittest.TestCase):
    def test_server_list_is_read(self):
        servers = configuration.parse_server_ip_addresses([
            {"MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-1", "IP_ADDRESS": " 192.168.50.1 "},
            {"MACHINE_NAME": "DESKTOP-2", "MACHINE_SERIAL_CODE": "SN-2", "IP_ADDRESS": ""},
        ])
        self.assertEqual([server.ip_address for server in servers], ["192.168.50.1", ""])
        self.assertEqual(servers[1].label, "DESKTOP-2 (SN-2)")

    def test_invalid_server_lists_are_rejected(self):
        entry = {"MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-1", "IP_ADDRESS": "192.168.50.1"}
        for values in (
            entry,  # Not a list.
            [{**entry, "MACHINE_NAME": ""}],
            [{**entry, "PORT": 5000}],
            [entry, {**entry, "MACHINE_NAME": "DESKTOP-2"}],  # The same serial code twice.
            [entry, {**entry, "MACHINE_SERIAL_CODE": "SN-2"}],  # The same IP twice.
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                configuration.parse_server_ip_addresses(values)

    def test_brands_are_read(self):
        result = brands.parse_brands(BRAND_CONFIG)
        self.assertEqual(result["DSS"].models, ("DSS12", "DSS16"))
        self.assertEqual(result["DSS"].inspec.cw.target, 2.36)
        self.assertEqual(brands.find_brand_of_model(result, "dss16")[0].name, "DSS")
        self.assertEqual(brands.find_brand_of_model(result, "dss16")[1], "DSS16")
        self.assertIsNone(brands.find_brand_of_model(result, "DSS20"))

    def test_invalid_brands_are_rejected(self):
        dss = BRAND_CONFIG["BRANDS"]["DSS"]
        for values in (
            {},
            {"BRANDS": {}},
            {"BRANDS": {"DSS": {**dss, "MODELS": []}}},
            {"BRANDS": {"DSS": {**dss, "MODELS": ["DSS12", "dss12"]}}},
            {"BRANDS": {"DSS": dss, "SAI": {**dss, "MODELS": ["DSS16"]}}},  # A model in two brands.
            {"BRANDS": {"DSS": {"MODELS": ["DSS12"]}}},  # No inspec requirement.
            {"BRANDS": {"DSS": {**dss, "INSPEC_REQUIREMENTS": {**SAI_REQUIREMENT, "TOLERANCE_CW": -1}}}},
            {"BRANDS": {"DSS": {**dss, "COLOR": "red"}}},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                brands.parse_brands(values)

    def test_group_models_must_be_known_models(self):
        known = brands.parse_brands(BRAND_CONFIG)
        self.assertEqual(
            configuration.parse_group_models({" G14  - CELL 8 ": "dss16"}, known), {"G14 - CELL 8": "DSS16"}
        )
        for values in ({"G14": "DSS20"}, {"G14": ""}, {"G14": "SAI12", "g14": "SAI12"}, ["G14"]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                configuration.parse_group_models(values, known)

    def test_old_table_name_is_still_accepted(self):
        with self.assertLogs("client", "WARNING"):
            excel = configuration.parse_master_data(
                {"EXCEL_PATH": "master.xlsx", "SHEET_NAME": "IPC_SKT", "TABLE_NAME": "TableIPC"}, Path("/tmp")
            )
        self.assertEqual(excel.worksheet_name, "IPC_SKT")


class ArchivePathTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.archive_root = archive.build_archive_root(Path(self._directory.name), "RK1")
        self.submitted = datetime(2026, 11, 6, 9, 0, tzinfo=JAKARTA)

    def tearDown(self):
        self._directory.cleanup()

    def test_archive_folder_is_named_after_the_plant(self):
        self.assertEqual(self.archive_root, Path(self._directory.name) / "archived-RK1")

    def test_plant_unusable_as_folder_name_is_rejected(self):
        for plant in ("RK/1", "RK:1", "RK1.", " RK1", ""):
            with self.subTest(plant=plant), self.assertRaises(errors.ConfigurationError):
                archive.build_archive_root(Path(self._directory.name), plant)

    def test_base_path_uses_iso_year_and_week(self):
        path = archive.build_archive_base_path(self.archive_root, self.submitted, 1)
        self.assertEqual(path, self.archive_root / "2026" / "45" / "26_11_06_1.xlsx")

    def test_first_archive_gets_counter_001(self):
        base = archive.build_archive_base_path(self.archive_root, self.submitted, 1)
        self.assertEqual(archive.resolve_archive_path(base).name, "26_11_06_1_001.xlsx")

    def test_counter_continues_after_the_highest_existing_archive(self):
        base = archive.build_archive_base_path(self.archive_root, self.submitted, 1)
        base.parent.mkdir(parents=True)
        base.with_name("26_11_06_1_001.xlsx").touch()
        self.assertEqual(archive.resolve_archive_path(base).name, "26_11_06_1_002.xlsx")
        # A deleted 002 isn't reused, and other Set Samples have their own counter.
        base.with_name("26_11_06_1_003.xlsx").touch()
        base.with_name("26_11_06_2_007.xlsx").touch()
        self.assertEqual(archive.resolve_archive_path(base).name, "26_11_06_1_004.xlsx")

    def test_counter_limit_raises_collision(self):
        base = archive.build_archive_base_path(self.archive_root, self.submitted, 1)
        base.parent.mkdir(parents=True)
        base.with_name("26_11_06_1_999.xlsx").touch()
        with self.assertRaises(errors.ArchiveCollisionError):
            archive.resolve_archive_path(base)

    def test_existing_archive_is_never_overwritten(self):
        path = archive.resolve_archive_path(
            archive.build_archive_base_path(self.archive_root, self.submitted, 1)
        )
        path.parent.mkdir(parents=True)
        path.write_bytes(b"existing")
        with self.assertRaises(errors.ArchiveCollisionError):
            archive.create_archive_workbook([{"plant": "RK1"}], {"plant": "Plant"}, path)
        self.assertEqual(path.read_bytes(), b"existing")


class AppendEndToEndTests(unittest.TestCase):
    """Runs the whole flow in a temporary project folder."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.root = Path(self._directory.name)
        self.workbook_path = self.root / "excel" / "database.xlsx"
        self.workbook_path.parent.mkdir()
        self._create_database_workbook()

        (self.root / ".env").write_text("REPORT_JSON_PATH=report.json\n", encoding="utf-8")
        self._write_client_config(CLIENT_CONFIG)
        # The master data's existing row has ID 261106001.
        self._write_last_response_id("261106001")
        second_sample = {**SAMPLE, "ID PPSKT": "319894", "Avg CW [1]": 8.4, "Set Sample": 2}
        self._write_report("2026-11-06T08:16:11.983512+00:00", [SAMPLE, second_sample])

    def tearDown(self):
        self._directory.cleanup()

    @property
    def last_response_file(self):
        return self.root / "cache" / "last-response.json"

    def _write_last_response_id(self, response_id):
        self.last_response_file.parent.mkdir(exist_ok=True)
        self.last_response_file.write_text(
            json.dumps({"last_response_id": response_id, "saved_at": "2026-11-06T09:00:00+07:00"}),
            encoding="utf-8",
        )

    def _read_last_response_id(self):
        return json.loads(self.last_response_file.read_text(encoding="utf-8"))["last_response_id"]

    def _create_database_workbook(self):
        """A plain worksheet like the real master data: data columns, then formula columns."""
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = SHEET
        sheet.append(HEADERS)
        existing = dict.fromkeys(DATA_HEADERS)
        existing.update({
            "ID tanggapan": 261106001, "No ID Pekerja": 111111, "Brand": "SAI12",
            "Tanggal Pemeriksaan": "2026-11-05 00:00:00", "Cig. Weight - Reg. [1]": "2.00-2.04",
        })
        sheet.append([existing[header] for header in DATA_HEADERS] + list(FORMULA_HEADERS.values()))
        sheet.cell(2, FORMULA_COLUMN["Avg. Dia. BE"]).number_format = "0.00"
        sheet.auto_filter.ref = f"A1:{sheet.cell(1, len(HEADERS)).column_letter}2"
        spec = workbook.create_sheet("Spec")
        spec["C2"], spec["C3"], spec["C4"] = "Brand", "DSS12", "SAI12"
        spec["U3"], spec["V3"] = "2.00-2.04", 2.02
        spec["U4"], spec["V4"] = "2.70-2.74", 2.72
        spec["B1"] = "=A1*2"
        workbook.save(self.workbook_path)

    @property
    def client_config_file(self):
        return self.root / "config" / "client-config.json"

    def _write_client_config(self, config, brand_config=BRAND_CONFIG):
        self.client_config_file.parent.mkdir(exist_ok=True)
        self.client_config_file.write_text(json.dumps(config), encoding="utf-8")
        (self.client_config_file.parent / "brand-config.json").write_text(json.dumps(brand_config), encoding="utf-8")

    def _write_report(self, responded_at, samples, server_config=SERVER_CONFIG):
        report = {
            "request": "REQUEST QUALITY IPC REPORT DATA",
            "responded_at": responded_at,
            "status": "ok",
            "server_config": server_config,
            "report": {"samples_after": None, "sample_count": len(samples), "samples": samples},
        }
        (self.root / "report.json").write_text(json.dumps(report), encoding="utf-8")

    def _run(self):
        with self.assertLogs("client", "INFO") as logs:
            result = append_to_database.append_data_to_excel_database(
                env_file=self.root / ".env",
                client_config_file=self.client_config_file,
                project_root=self.root,
            )
        self.logs = logs.output
        return result

    def _read_row(self, row_number):
        sheet = load_workbook(self.workbook_path)[SHEET]
        values = [cell.value for cell in sheet[row_number]]
        data = dict(zip(DATA_HEADERS, values))
        formulas = {header: values[column - 1] for header, column in FORMULA_COLUMN.items()}
        return data, formulas

    def test_successful_append(self):
        result = self._run()

        self.assertEqual((result.appended_row_count, result.first_row, result.last_row), (2, 3, 4))
        self.assertEqual(result.set_samples, [1, 2])  # From the view.

        workbook = load_workbook(self.workbook_path)
        sheet = workbook[SHEET]
        self.assertEqual(sheet.max_row, 4)
        self.assertEqual(sheet.auto_filter.ref, f"A1:{sheet.cell(1, len(HEADERS)).column_letter}4")
        self.assertEqual(workbook["Spec"]["B1"].value, "=A1*2")

        row, formulas = self._read_row(3)
        self.assertEqual(row["ID tanggapan"], 261106002)  # A number, like the existing IDs.
        self.assertEqual(row["Tanggal pengiriman"], datetime(2026, 11, 6, 15, 16, 11, 984000))
        # Text, like the existing rows, so the Year formula =LEFT(F,4) works.
        self.assertEqual(row["Tanggal Pemeriksaan"], "2026-11-06 07:41:59")
        self.assertEqual(row["Plant/Reg"], "RK1")  # From the server's server-config.json.
        self.assertEqual(row["Lokasi"], "U6")
        self.assertEqual(row["Bagian"], "Rolling & Cutting")
        self.assertEqual(row["Group/Cell"], 105569)  # From the view's ID Group / Cell.
        self.assertEqual(row["Brand"], "SAI12")  # The model of group "G14 - CELL 7" in GROUP_MODELS.
        self.assertEqual(row["No ID Pekerja"], 317057)
        # From the view. The submission time, 15:16 in Jakarta, plays no part.
        self.assertEqual(row["Set Sample"], 1)
        self.assertEqual(row["NC LV"], 2)  # "2.00" from the view becomes a number.
        self.assertEqual(row["NC Incompletely Filled"], 0)
        self.assertEqual(row["Dia. BE - Reg. [1]"], 9.93)  # "9.93" from the view becomes a number.
        self.assertEqual(row["Dia. ME - Reg. [6]"], 8.0)
        # 6.06 / 3 = 2.02 for cigarettes 1-3, and 8.1 / 3 = 2.70 for 4-6.
        self.assertEqual(
            [row[f"Cig. Weight - Reg. [{number}]"] for number in range(1, 7)],
            ["2.00-2.04"] * 3 + ["2.70-2.74"] * 3,
        )
        self.assertIsNone(row["Halaman terakhir"])
        self.assertIsNone(row["FW-Scratched/Marked"])

        # The formulas are copied down from row 2 and point at their own row.
        n, f = letter("Cig. Weight - Reg. [1]"), letter("Tanggal Pemeriksaan")
        self.assertEqual(formulas["CW - Reg. [1]"], f'=IF({n}3="","",VLOOKUP({n}3,Spec!$U$3:$V$250,2,FALSE))')
        self.assertEqual(formulas["Year"], f'=IF({f}3="","",LEFT({f}3,4))')
        self.assertEqual(formulas["FW-Scratched/Marked"], f"=Spec!$Z$25*{letter('FW-Scratched/Marked')}3")
        _, last_formulas = self._read_row(4)
        self.assertIn("AVERAGE(", last_formulas["Avg. Dia. BE"])
        self.assertIn("4:", last_formulas["Avg. Dia. BE"])
        self.assertEqual(sheet.cell(4, FORMULA_COLUMN["Avg. Dia. BE"]).number_format, "0.00")
        self.assertTrue(workbook.calculation.fullCalcOnLoad)

        self.assertEqual(sheet["A4"].value, 261106003)
        self.assertEqual(self._read_last_response_id(), "261106003")
        second_row, _ = self._read_row(4)
        self.assertEqual(second_row["Set Sample"], 2)
        self.assertEqual(second_row["Cig. Weight - Reg. [1]"], "2.80-2.84")  # 8.4 / 3
        # 2.80-2.84 isn't in Spec!U, so its CW formula would show #N/A.
        self.assertTrue(any("2.80-2.84" in line for line in self.logs))

        # One archive per Set Sample, each holding only its own row.
        week_folder = self.root / "excel" / "archived-RK1" / "2026" / "45"
        self.assertEqual(
            result.archive_paths,
            [week_folder / "26_11_06_1_001.xlsx", week_folder / "26_11_06_2_001.xlsx"],
        )
        for archive_path, worker_id in zip(result.archive_paths, ("317057", "319894")):
            archive_sheet = load_workbook(archive_path)["Data"]
            self.assertEqual(archive_sheet.tables["ArchivedData"].ref.split(":")[1][-1], "2")
            archive_row = dict(zip((cell.value for cell in archive_sheet[1]), (cell.value for cell in archive_sheet[2])))
            self.assertEqual(archive_row["ID PPSKT"], worker_id)
            self.assertEqual(archive_row["Machine Serial Code"], "SN-001")
        archive_sheet = load_workbook(result.archive_paths[0])["Data"]
        archive_headers = [cell.value for cell in archive_sheet[1]]
        for header in ("Tanggapan ID", "Plant", "Lokasi", "Group", "Brand", "Model", "Set Sample",
                       "Bagian", "Machine Name", "Machine Serial Code", "Nama Group / Cell", "Avg Cw [First]", "In Spec Me",
                       "Total VFI Cig", "UB [1]", "Nama PPSKT", "Start", "Loose / Void", "Reserved 10"):
            self.assertIn(header, archive_headers)
        self.assertEqual(len(archive_headers), len(set(archive_headers)))

    def test_rows_go_below_the_last_data_row_not_below_prefilled_formulas(self):
        # Formulas dragged down in advance to row 6, with no data.
        workbook = load_workbook(self.workbook_path)
        sheet = workbook[SHEET]
        for row in range(3, 7):
            sheet.cell(row, FORMULA_COLUMN["Year"]).value = f"=LEFT(F{row},4)"
        workbook.save(self.workbook_path)

        result = self._run()
        self.assertEqual((result.first_row, result.last_row), (3, 4))
        _, formulas = self._read_row(3)
        self.assertIn("F3", formulas["Year"])

    def test_each_sample_gets_the_model_of_its_group(self):
        dss_sample = {**SAMPLE, "ID PPSKT": "319894", "Nama Group / Cell": "G14 - CELL 8"}
        self._write_report("2026-11-06T08:16:11+00:00", [SAMPLE, dss_sample])
        self._run()
        sai_row, _ = self._read_row(3)
        dss_row, _ = self._read_row(4)
        self.assertEqual(sai_row["Brand"], "SAI12")
        # The model, as brand-config.json writes it, not the brand.
        self.assertEqual(dss_row["Brand"], "DSS16")
        # DSS16 isn't in Spec!C, so its formulas would show #N/A.
        self.assertTrue(any("model" in line and "DSS16" in line for line in self.logs))

    def test_each_sample_uses_its_brand_requirement_in_the_archive(self):
        dss_sample = {**SAMPLE, "ID PPSKT": "319894", "Nama Group / Cell": "G14 - CELL 8"}
        self._write_report("2026-11-06T08:16:11+00:00", [SAMPLE, dss_sample])
        result = self._run()
        sheet = load_workbook(result.archive_paths[0])["Data"]
        headers = [cell.value for cell in sheet[1]]
        sai_row = dict(zip(headers, (cell.value for cell in sheet[2])))
        dss_row = dict(zip(headers, (cell.value for cell in sheet[3])))
        self.assertEqual((sai_row["Brand"], sai_row["Model"]), ("SAI", "SAI12"))
        self.assertEqual((dss_row["Brand"], dss_row["Model"]), ("DSS", "DSS16"))
        self.assertAlmostEqual(sai_row["In Spec Cw"], 0.5)  # Only 2.02 is within 2.02 +/- 0.14.
        self.assertAlmostEqual(dss_row["In Spec Cw"], 1.0)  # 2.02 and 2.70 are within 2.36 +/- 0.35.

    def test_group_without_model_is_rejected(self):
        samples = [SAMPLE, {**SAMPLE, "Nama Group / Cell": "G99 - CELL 1"}, {**SAMPLE, "Nama Group / Cell": "G98"}]
        self._write_report("2026-11-06T08:16:11+00:00", samples)
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.ConfigurationError) as context:
            self._run_without_logs()
        self.assertIn("G99 - CELL 1, G98", str(context.exception))
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_group_model_missing_from_brand_config_is_rejected(self):
        self._write_client_config({**CLIENT_CONFIG, "GROUP_MODELS": {"G14 - CELL 7": "SAI16"}})
        with self.assertRaises(errors.ConfigurationError) as context:
            self._run_without_logs()
        self.assertIn("SAI16", str(context.exception))

    def test_missing_brand_config_is_reported(self):
        (self.client_config_file.parent / "brand-config.json").unlink()
        with self.assertRaises(errors.ConfigurationError) as context:
            self._run_without_logs()
        self.assertIn("brand-setting.bat", str(context.exception))

    def test_old_last_response_file_is_moved_to_the_cache_folder(self):
        old_file = self.root / "last-response.json"
        self.last_response_file.replace(old_file)
        self._run()
        self.assertFalse(old_file.exists())
        self.assertEqual(self._read_last_response_id(), "261106003")

    def test_response_without_server_config_is_rejected(self):
        self._write_report("2026-11-06T08:16:11+00:00", [SAMPLE], server_config=None)
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.InvalidInputError) as context:
            self._run_without_logs()
        self.assertIn("server_config", str(context.exception))
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_server_without_machine_details_still_appends(self):
        old_server = {key: SERVER_CONFIG[key] for key in ("PLANT", "LOKASI", "BAGIAN")}
        self._write_report("2026-11-06T08:16:11+00:00", [SAMPLE], server_config=old_server)
        result = self._run()
        self.assertEqual(result.appended_row_count, 1)
        self.assertTrue(any("MACHINE_NAME" in line for line in self.logs))

    def test_worksheet_is_found_by_name(self):
        self._write_client_config({**CLIENT_CONFIG, "MASTER_DATA": {"EXCEL_PATH": "excel/database.xlsx", "SHEET_NAME": "ipc skt"}})
        self.assertEqual(self._run().worksheet_name, SHEET)
        self._write_client_config({**CLIENT_CONFIG, "MASTER_DATA": {"EXCEL_PATH": "excel/database.xlsx", "SHEET_NAME": "Missing"}})
        with self.assertRaises(errors.WorksheetNotFoundError):
            self._run_without_logs()

    def test_same_sample_twice_is_appended_twice(self):
        # Samples aren't compared with the master data any more: only the IDs must be new.
        self._run()
        self._run()
        sheet = load_workbook(self.workbook_path)[SHEET]
        self.assertEqual([sheet.cell(row, 1).value for row in range(2, 7)],
                         [261106001, 261106002, 261106003, 261106004, 261106005])

    def _run_without_logs(self):
        return append_to_database.append_data_to_excel_database(
            env_file=self.root / ".env",
            client_config_file=self.client_config_file,
            project_root=self.root,
        )

    def test_response_is_appended_without_a_json_file(self):
        response = json.loads((self.root / "report.json").read_text(encoding="utf-8"))
        (self.root / "report.json").unlink()
        # .env and its REPORT_JSON_PATH aren't needed when the response is passed in.
        (self.root / ".env").unlink()

        with self.assertLogs("client", "INFO"):
            result = append_to_database.append_response_to_database(
                response,
                env_file=self.root / ".env",
                client_config_file=self.client_config_file,
                project_root=self.root,
            )

        self.assertEqual((result.appended_row_count, result.first_row, result.last_row), (2, 3, 4))
        self.assertEqual(
            [path.name for path in result.archive_paths],
            ["26_11_06_1_001.xlsx", "26_11_06_2_001.xlsx"],
        )
        self.assertEqual(load_workbook(self.workbook_path)[SHEET].max_row, 4)

    def test_error_response_is_rejected(self):
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.InvalidInputError):
            append_to_database.append_response_to_database(
                {"request": "X", "status": "error", "message": "Unknown request"},
                env_file=self.root / ".env",
                client_config_file=self.client_config_file,
                project_root=self.root,
            )
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_response_ids_continue_after_last_response_file(self):
        # The master data only has 261106001, so the IDs must come from the file.
        self._write_last_response_id("261106010")
        self._run()
        sheet = load_workbook(self.workbook_path)[SHEET]
        self.assertEqual([sheet["A3"].value, sheet["A4"].value], [261106011, 261106012])
        self.assertEqual(self._read_last_response_id(), "261106012")

    def test_second_report_continues_numbering(self):
        self._run()
        third_sample = {**SAMPLE, "ID PPSKT": "320001"}
        self._write_report("2026-11-06T09:00:00+00:00", [third_sample])
        self._run()
        sheet = load_workbook(self.workbook_path)[SHEET]
        self.assertEqual(sheet["A5"].value, 261106004)
        self.assertEqual(self._read_last_response_id(), "261106004")

    def test_last_response_file_behind_master_data_is_rejected(self):
        # Without the file, numbering starts at 261106001, which the master data already has.
        self.last_response_file.unlink()
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.DuplicateRecordError) as context:
            self._run_without_logs()
        self.assertIn("261106001", str(context.exception))
        self.assertIn("last-response.json", str(context.exception))
        self.assertEqual(self.workbook_path.read_bytes(), before)
        self.assertFalse(self.last_response_file.exists())

    def test_damaged_last_response_file_is_rejected(self):
        self.last_response_file.write_text("{\"last_response_id\": \"not an id\"}", encoding="utf-8")
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.ConfigurationError):
            self._run_without_logs()
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_total_vfi_cig_is_the_sum_of_all_defect_counts(self):
        counts = {column: number for number, column in enumerate(mapping.DEFECT_SOURCE_COLUMNS, start=1)}
        # Text from MySQL, an empty count and a non-number are handled like the view gives them.
        counts.update({"Loose / Void": "1.00", "Wrinkled": None, "TPIS": "x"})
        expected = sum(range(1, 23)) - 2 - 7  # Wrinkled (2) and TPIS (7) are left out.
        self._write_report("2026-11-06T08:16:11+00:00", [{**SAMPLE, **counts}])
        result = self._run()
        # Archived only: the master data has its own Total VFI Cig. formula.
        sheet = load_workbook(result.archive_paths[0])["Data"]
        row = dict(zip((cell.value for cell in sheet[1]), (cell.value for cell in sheet[2])))
        self.assertEqual(row["Total VFI Cig"], expected)
        self.assertEqual(len(mapping.DEFECT_SOURCE_COLUMNS), 22)
        master_row, _ = self._read_row(3)
        self.assertEqual(master_row["NC LV"], 1)
        self.assertIsNone(master_row["NC Wrinkled"])
        self.assertEqual(master_row["NC TPIS"], "x")

    def test_sample_with_empty_set_sample_is_rejected(self):
        self._write_report("2026-11-06T08:16:11+00:00", [{**SAMPLE, "Set Sample": None}])
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.InvalidInputError) as context:
            self._run_without_logs()
        self.assertIn("Set Sample", str(context.exception))
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_sample_without_a_view_column_is_rejected(self):
        incomplete = {key: value for key, value in SAMPLE.items() if key != "Clove Spot"}
        self._write_report("2026-11-06T08:16:11+00:00", [incomplete])
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.InvalidInputError) as context:
            self._run_without_logs()
        self.assertIn("clove_spot", str(context.exception))
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_file_append_without_report_json_path_is_reported(self):
        (self.root / ".env").unlink()
        with self.assertRaises(errors.ConfigurationError):
            self._run_without_logs()

    def test_invalid_submission_timestamp_changes_nothing(self):
        self._write_report("not a time", [SAMPLE])
        before = self.workbook_path.read_bytes()
        with self.assertRaises(errors.SubmissionTimestampError):
            self._run_without_logs()
        self.assertEqual(self.workbook_path.read_bytes(), before)

    def test_missing_workbook_is_reported(self):
        self.workbook_path.unlink()
        with self.assertRaises(errors.WorkbookNotFoundError) as context:
            self._run_without_logs()
        self.assertIn("MASTER_DATA.EXCEL_PATH", str(context.exception))

    def test_missing_client_config_is_reported(self):
        self.client_config_file.unlink()
        with self.assertRaises(errors.ConfigurationError):
            self._run_without_logs()

    def test_excel_settings_left_in_env_are_reported(self):
        (self.root / ".env").write_text(
            "REPORT_JSON_PATH=report.json\nEXCEL_DATABASE_PATH=old/database.xlsx\n", encoding="utf-8"
        )
        with self.assertLogs("client", "WARNING") as logs:
            self._run_without_logs()
        self.assertTrue(any("EXCEL_DATABASE_PATH" in line for line in logs.output))


if __name__ == "__main__":
    unittest.main()
