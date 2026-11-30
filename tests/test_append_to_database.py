"""Tests for the client's calculation, archive and append of a report (src/client/).

Run: python -m unittest discover -s tests -v
"""

import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from client import append_to_database, archive, brands, calculation, configuration, errors, excel_database, response_ids  # noqa: E402
from client import report_settings as settings  # noqa: E402
from client.inspec import SpecLimit  # noqa: E402

JAKARTA = ZoneInfo("Asia/Jakarta")

# One row of the summary_report view in set-up/view.sql.
SAMPLE = {
    "ID Group / Cell": "U14C5",
    "Nama Group / Cell": "G14 - CELL 7",
    "ID PPSKT": "317057",
    "Nama PPSKT": "Anjarwati",
    "Set Sample": 1,
    **{defect.view_column: 0 for defect in settings.DEFECTS.values()},
    "Wrinkled": "6.00",  # MySQL DECIMAL values arrive as text.
    "TPIS": 2,
    "Weak / Open 4": 1,
    "Incompletely Field": 1,
    "Trial 1": 7,
    **{f"Reserved {number}": 0 for number in range(2, 11)},
    "UB [1]": "9.70", "UB [2]": 10.0, "UB [3]": 9.76, "UB [4]": 9.74, "UB [5]": 9.67, "UB [6]": 9.82,
    "UH [1]": 8.12, "UH [2]": 8.0, "UH [3]": 8.0, "UH [4]": 7.98, "UH [5]": 8.24, "UH [6]": 8.31,
    "Avg CW [1]": 5.91,  # 1.97 per cigarette: 1.95-1.99
    "Avg CW [2]": 6.06,  # 2.02 per cigarette: 2.00-2.04
    "Start": "2026-11-23T12:16:16",
    "End": "2026-11-23T12:20:05",
    "Tanggal": "2026-11-23",
}

DSS_REQUIREMENT = {
    "TARGET_CW": 2.02, "TOLERANCE_CW": 0.14,
    "TARGET_ME": 8.0, "TOLERANCE_ME": 0.2,
    "TARGET_BE": 10.0, "TOLERANCE_BE": 0.2,
}
BRAND_CONFIG = {
    "BRANDS": {
        "DSS": {"MODELS": ["DSS12", "DSS16"], "INSPEC_REQUIREMENTS": DSS_REQUIREMENT},
        # A different CW spec, so the tests can tell which brand's entry was used.
        "SAI": {"MODELS": ["SAI12"], "INSPEC_REQUIREMENTS": {**DSS_REQUIREMENT, "TARGET_CW": 1.5, "TOLERANCE_CW": 0.1}},
    },
}
CLIENT_CONFIG = {
    # Relative to the test's project folder.
    "OUTPUT_FILES": {
        "ARCHIVE_FOLDER": "out/archive",
        "MONITORING_PLANT": "out/monitoring.xlsx",
        "DATABASE_IPC": "out/database.xlsx",
    },
    # Matched ignoring case and repeated spaces.
    "GROUP_MODELS": {"g14 -  cell 7": "DSS12", "G14 - CELL 8": "sai12"},
}
# The server's server-config.json, as sent in the response.
SERVER_CONFIG = {
    "PLANT": "RK1", "LOKASI": "GEDUNG 14", "BAGIAN": "Rolling & Cutting",
    "MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-001",
}


def make_brand(name="DSS"):
    return brands.parse_brands(BRAND_CONFIG)[name]


def calculate(sample=SAMPLE, model="DSS12", bagian="Rolling & Cutting", plant="RK1"):
    metadata = {
        "submitted_at": datetime(2026, 11, 24, 11, 40), "plant": plant, "lokasi": "GEDUNG 14",
        "unit": "GEDUNG 14", "bagian": bagian, "machine_name": None, "machine_serial_code": None,
    }
    normalized = {calculation.normalize_source_key(key): value for key, value in sample.items()}
    brand = make_brand("SAI" if model == "SAI12" else "DSS")
    return calculation.calculate_record(normalized, brand, model, metadata, JAKARTA)


# region CALCULATION
class CwTests(unittest.TestCase):
    """Each cigarette's weight falls in a range, whose middle is its CW (Spec!U:V)."""

    def test_weights_fall_in_their_0_05_range(self):
        cases = {2.02: "2.00-2.04", 2.0: "2.00-2.04", 2.04: "2.00-2.04", 2.05: "2.05-2.09",
                 2.044: "2.00-2.04", 2.045: "2.05-2.09", 1.234: "1.20-1.24", 2.7: "2.70-2.74"}
        for weight, expected in cases.items():
            with self.subTest(weight=weight):
                self.assertEqual(calculation.calculate_cw_range(weight), expected)

    def test_range_value_is_its_middle(self):
        self.assertEqual(calculation.calculate_cw_range_value("2.00-2.04"), 2.02)
        self.assertEqual(calculation.calculate_cw_range_value("1.95-1.99"), 1.97)
        self.assertIsNone(calculation.calculate_cw_range_value(None))
        self.assertIsNone(calculation.calculate_cw_range(None))


class VfiTests(unittest.TestCase):
    """severity x multiplier x (count / 6 x 100) x 5, at most 30 for severity 1."""

    def test_vfi_formula(self):
        defects = settings.DEFECTS
        self.assertAlmostEqual(calculation.calculate_vfi(1, defects["IF"]), 5 * 1 / 6 * 100 * 5)  # 416.67
        self.assertEqual(calculation.calculate_vfi(1, defects["W04"]), 250)
        self.assertAlmostEqual(calculation.calculate_vfi(3, defects["LV"]), 5 * 0.1 * 3 / 6 * 100 * 5)  # "L": 1/10
        self.assertEqual(calculation.calculate_vfi(0, defects["IF"]), 0)

    def test_severity_1_is_capped_at_30(self):
        self.assertEqual(calculation.calculate_vfi(6, settings.DEFECTS["WRINKLED"]), 30)
        self.assertEqual(calculation.calculate_vfi(1, settings.DEFECTS["WRINKLED"]), 30)  # 83.3 -> 30

    def test_missing_count_counts_as_0(self):
        self.assertEqual(calculation.calculate_vfi(None, settings.DEFECTS["IF"]), 0)


class PercentageTests(unittest.TestCase):
    def test_counted_over_6_cigarettes(self):
        limit = SpecLimit(10.0, 0.2)
        result = calculation.calculate_percentages([10, 9.8, 10.2, 9.79, 10.21, None], limit)
        for got, expected in zip(result, (50, 100 / 6, 100 / 6)):
            self.assertAlmostEqual(got, expected)

    def test_limits_are_compared_without_float_noise(self):
        # 2.01 - 0.14 is 1.8699999999999999 as a float; 1.87 is still in spec.
        self.assertEqual(calculation.calculate_percentages([1.87] * 6, SpecLimit(2.01, 0.14))[0], 100)


class CalculationTests(unittest.TestCase):
    def test_record_of_one_sample(self):
        record = calculate()
        self.assertEqual(record["cw_range_1"], "1.95-1.99")
        self.assertEqual(record["cw_range_6"], "2.00-2.04")
        self.assertEqual([record[f"cw_{n}"] for n in range(1, 7)], [1.97] * 3 + [2.02] * 3)
        self.assertEqual((record["avg_cw_1"], record["avg_cw_2"]), (1.97, 2.02))
        self.assertEqual((record["avg_cw_1_undivided"], record["avg_cw_2_undivided"]), (5.91, 6.06))
        self.assertEqual(record["avg_cw"], 1.995)
        self.assertAlmostEqual(record["avg_be"], 9.781666667)
        self.assertEqual(record["in_spec_cw"], 100)
        self.assertAlmostEqual(record["in_spec_be"], 100 / 3)  # 10.0, 9.82 of 6 in 9.8-10.2
        self.assertAlmostEqual(record["out_low_be"], 200 / 3)
        self.assertAlmostEqual(record["in_spec_me"], 200 / 3)
        self.assertAlmostEqual(record["out_high_me"], 100 / 3)
        self.assertEqual((record["lsl_cw"], record["usl_cw"]), (1.88, 2.16))
        self.assertEqual(record["spec_be"], "9.80 - 10.20")
        self.assertEqual(record["target_cw"], 2.02)
        self.assertEqual(record["vfi_wrinkled"], 30)
        self.assertAlmostEqual(record["total_vfi_cig"], 30 + 30 + 250 + 416.6666667)
        self.assertEqual(record["nc_wrinkled"], 6)
        self.assertEqual(record["ub_1"], 9.7)
        self.assertEqual(record["worker_id"], 317057)
        self.assertEqual(record["worker_name"], "Anjarwati")
        self.assertEqual(record["inspection_date"], date(2026, 11, 23))
        self.assertEqual(record["inspected_at_text"], "2026-11-23 12:16:16")
        self.assertEqual((record["year"], record["week"], record["month"], record["month_name"]), (2026, 48, 11, "Nov"))
        self.assertEqual(record["brand_code"], 1)
        self.assertEqual((record["factory"], record["product"]), ("PH", "SKT"))
        self.assertEqual(record["loc_brand"], "GEDUNG 14-DSS12")
        self.assertEqual(calculation.get_field_value(record, "view:Trial 1"), 7)

    def test_the_brand_of_the_model_gives_the_spec(self):
        self.assertEqual(calculate(model="SAI12")["target_cw"], 1.5)
        self.assertEqual(calculate(model="SAI12")["in_spec_cw"], 0)

    def test_other_bagian_gets_no_vfi_in_spec_or_targets(self):
        record = calculate(bagian="Packing")
        for field in ("vfi_if", "total_vfi_cig", "in_spec_cw", "out_low_be", "target_me"):
            with self.subTest(field=field):
                self.assertIsNone(record[field])
        self.assertEqual(record["avg_cw"], 1.995)  # Averages don't depend on Bagian.

    def test_unknown_plant_and_model_codes_are_empty(self):
        record = calculate(plant="RUNGKUT 2")
        self.assertEqual((record["factory"], record["product"]), (None, None))

    def test_set_sample(self):
        for value, expected in ((1, 1), ("2", 2), (2.0, 2), ("1.00", 1)):
            with self.subTest(value=value):
                self.assertEqual(calculation.parse_set_sample(value, "sample"), expected)
        for value in (None, "", "null", "x", 0, 1.5):
            with self.subTest(value=value), self.assertRaises(errors.InvalidInputError):
                calculation.parse_set_sample(value, "sample")


class ReportSettingsTests(unittest.TestCase):
    """report_settings.py is edited by hand, so its dictionaries are checked here."""

    def test_every_output_column_uses_a_known_field(self):
        self.assertEqual(settings.find_unknown_fields(), [])

    def test_every_field_is_calculated(self):
        record = calculate()
        missing = [field for field in settings.FIELDS if field not in record and field != settings.ROW_NUMBER_FIELD]
        self.assertEqual(missing, ["response_id"])  # Added afterwards by response_ids.py.

    def test_every_view_column_is_in_the_view(self):
        view_sql = (ROOT / "set-up" / "view.sql").read_text(encoding="utf-8")
        summary = view_sql[view_sql.index("summary_report"):]
        columns = set(re.findall(r"AS `([^`]+)`", summary))
        used = [
            settings.VIEW_GROUP_ID, settings.VIEW_GROUP_NAME, settings.VIEW_WORKER_ID, settings.VIEW_WORKER_NAME,
            settings.VIEW_SET_SAMPLE, settings.VIEW_START, settings.VIEW_END, *settings.VIEW_CW,
            *settings.VIEW_UB, *settings.VIEW_UH, *(defect.view_column for defect in settings.DEFECTS.values()),
        ]
        self.assertEqual([column for column in used if column not in columns], [])

    def test_defect_categories_have_a_multiplier(self):
        for code, defect in settings.DEFECTS.items():
            with self.subTest(code=code):
                self.assertIn(defect.category, settings.VFI_CATEGORY_MULTIPLIERS)


# endregion


class ResponseIdTests(unittest.TestCase):
    def test_numbering_continues_on_the_same_date(self):
        records = response_ids.assign_response_ids([{}, {}], "261106009", date(2026, 11, 6))
        self.assertEqual([record["response_id"] for record in records], ["261106010", "261106011"])

    def test_numbering_starts_at_001_on_a_new_date_or_without_a_last_id(self):
        self.assertEqual(response_ids.assign_response_ids([{}], "261105007", date(2026, 11, 6))[0]["response_id"], "261106001")
        self.assertEqual(response_ids.assign_response_ids([{}], None, date(2026, 11, 6))[0]["response_id"], "261106001")

    def test_old_hyphenated_last_id_still_continues(self):
        records = response_ids.assign_response_ids([{}], "261106-009", date(2026, 11, 6))
        self.assertEqual(records[0]["response_id"], "261106010")


class ColumnTests(unittest.TestCase):
    def test_headers_match_by_name_ignoring_case_and_spaces(self):
        resolved = excel_database.resolve_columns(["  set   SAMPLE ", "Plant/Reg"], {"Set Sample": "set_sample", "plant/reg": "plant"}, set(), "x")
        self.assertEqual(resolved, {1: "set_sample", 2: "plant"})

    def test_missing_column_names_every_missing_header(self):
        with self.assertRaises(errors.MissingExcelColumnError) as context:
            excel_database.resolve_columns(["A"], {"A": "plant", "B": "lokasi", "C": "unit"}, set(), "x")
        self.assertIn("'B', 'C'", str(context.exception))

    def test_header_found_twice_uses_the_column_without_a_formula(self):
        headers = ["IF", "Other", "IF"]
        self.assertEqual(excel_database.resolve_columns(headers, {"IF": "vfi_if"}, {3}, "x"), {1: "vfi_if"})
        with self.assertRaises(errors.TableHeaderError):
            excel_database.resolve_columns(headers, {"IF": "vfi_if"}, set(), "x")

    def test_last_data_row_ignores_rows_with_only_formulas(self):
        # The cells below the headers, as Excel's FormulaR1C1 gives them.
        contents = [("1", "x", "=RC[-1]*2"), ("", "y", "=RC[-1]*2"), ("", "", "=RC[-1]*2"), ("", "", "")]
        self.assertEqual(excel_database.find_last_data_row(contents), 3)  # Worksheet row 3.
        self.assertEqual(excel_database.find_last_data_row([("", "", "=1")]), 1)
        self.assertEqual(excel_database.find_column_formulas(contents, 3), {3: "=RC[-1]*2"})
        # An empty table's first row is searched too.
        self.assertEqual(excel_database.find_column_formulas([("", "=R1C1")], 1), {2: "=R1C1"})

    def test_values_are_written_so_excel_keeps_them(self):
        to_excel = excel_database.to_excel_value
        self.assertEqual(to_excel("2026-11-23 12:16:16"), "'2026-11-23 12:16:16")  # Stays text.
        self.assertEqual(to_excel("001"), "'001")
        self.assertEqual(to_excel("=1+1"), "'=1+1")  # Never a formula.
        self.assertEqual(to_excel(""), None)
        self.assertEqual(to_excel(2.5), 2.5)
        self.assertEqual(to_excel(date(2026, 11, 23)), 46349)  # Excel serial numbers: no time zone shift.
        self.assertAlmostEqual(to_excel(datetime(2026, 11, 23, 12, 0)), 46349.5)


class ClientConfigTests(unittest.TestCase):
    def test_output_files_are_read(self):
        output = configuration.parse_output_files(CLIENT_CONFIG["OUTPUT_FILES"], Path("/project"))
        self.assertEqual(output.archive_folder, Path("/project/out/archive").resolve())
        self.assertEqual(output.database_ipc.name, "database.xlsx")

    def test_invalid_output_files_are_rejected(self):
        good = CLIENT_CONFIG["OUTPUT_FILES"]
        for values in (
            None,
            {**good, "ARCHIVE_FOLDER": ""},
            {**good, "DATABASE_IPC": "database.xls"},
            {**good, "DATABASE_IPC": good["MONITORING_PLANT"]},
            {**good, "SHEET_NAME": "IPC"},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                configuration.parse_output_files(values, Path("/project"))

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
        self.assertEqual(result["SAI"].inspec.cw.target, 1.5)
        self.assertEqual(brands.find_brand_of_model(result, "dss16"), (result["DSS"], "DSS16"))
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
            {"BRANDS": {"DSS": {**dss, "INSPEC_REQUIREMENTS": {**DSS_REQUIREMENT, "TOLERANCE_CW": -1}}}},
            {"BRANDS": {"DSS": {**dss, "COLOR": "red"}}},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                brands.parse_brands(values)

    def test_group_models_must_be_known_models(self):
        known = brands.parse_brands(BRAND_CONFIG)
        self.assertEqual(configuration.parse_group_models({" G14  - CELL 8 ": "dss16"}, known), {"G14 - CELL 8": "DSS16"})
        for values in ({"G14": "DSS20"}, {"G14": ""}, {"G14": "SAI12", "g14": "SAI12"}, ["G14"]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                configuration.parse_group_models(values, known)


class ArchivePathTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.folder = Path(self._directory.name)
        self.submitted = datetime(2026, 11, 24, 11, 40, tzinfo=JAKARTA)

    def tearDown(self):
        self._directory.cleanup()

    def _path(self, set_sample=1, plant="RK1", unit="GEDUNG 14"):
        return archive.build_archive_path(self.folder, plant, unit, self.submitted, set_sample)

    def test_name_and_folders(self):
        self.assertEqual(
            self._path(), self.folder / "RK1" / "2026" / "48" / "SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0001.xlsx"
        )

    def test_sequence_continues_after_the_highest_existing_archive(self):
        first = self._path()
        first.parent.mkdir(parents=True)
        first.touch()
        self.assertEqual(self._path().name, "SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0002.xlsx")
        # A deleted 0002 isn't reused, and each Set Sample and unit has its own sequence.
        first.with_name("SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0003.xlsx").touch()
        self.assertEqual(self._path().name, "SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0004.xlsx")
        self.assertEqual(self._path(set_sample=2).name, "SKT_PRIMA_RK1_GEDUNG-14_26_11_24_02_0001.xlsx")
        self.assertEqual(self._path(unit="U6").name, "SKT_PRIMA_RK1_U6_26_11_24_01_0001.xlsx")

    def test_sequence_limit_raises_collision(self):
        last = self._path().with_name("SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_9999.xlsx")
        last.parent.mkdir(parents=True)
        last.touch()
        with self.assertRaises(errors.ArchiveCollisionError):
            self._path()

    def test_plant_or_unit_unusable_in_a_name_is_rejected(self):
        for plant in ("RK/1", "RK:1", "RK1.", ""):
            with self.subTest(plant=plant), self.assertRaises(errors.ConfigurationError):
                self._path(plant=plant)

    def test_existing_archive_is_never_overwritten(self):
        path = self._path()
        path.parent.mkdir(parents=True)
        path.write_bytes(b"existing")
        with self.assertRaises(errors.ArchiveCollisionError):
            archive.create_archive_workbook([calculate()], path)
        self.assertEqual(path.read_bytes(), b"existing")


@unittest.skipUnless(excel_database.is_excel_available(), "Microsoft Excel and pywin32 are needed to append")
class AppendEndToEndTests(unittest.TestCase):
    """Runs the whole flow in a temporary project folder, with workbooks like the templates.

    The rows are appended by Excel itself, so these tests start Excel (a few seconds each).
    """

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.root = Path(self._directory.name)
        (self.root / "out").mkdir()
        self.monitoring_path = self.root / "out" / "monitoring.xlsx"
        self.database_path = self.root / "out" / "database.xlsx"
        self._create_monitoring_workbook()
        self._create_database_workbook()

        (self.root / ".env").write_text("REPORT_JSON_PATH=report.json\n", encoding="utf-8")
        self._write_client_config(CLIENT_CONFIG)
        self._write_last_response_id("261124003")
        second_sample = {**SAMPLE, "ID PPSKT": "319894", "Nama Group / Cell": "G14 - CELL 8", "Set Sample": 2}
        self._write_report("2026-11-24T04:40:41.362000+00:00", [SAMPLE, second_sample])

    def tearDown(self):
        self._directory.cleanup()

    # region helpers
    @staticmethod
    def _create_table_sheet(sheet, headers, table_name, extra_rows=()):
        """Headers in row 1, the given rows, and an Excel Table with one empty row, like the templates."""
        sheet.append(headers)
        for row in extra_rows:
            sheet.append(row)
        last_row = max(2, len(extra_rows) + 1)
        sheet.add_table(Table(displayName=table_name, ref=f"A1:{get_column_letter(len(headers))}{last_row}"))

    def _create_monitoring_workbook(self):
        workbook = Workbook()
        dashboard = workbook.active
        dashboard.title = "DASHBOARD"
        dashboard["A1"] = "PRIMA DAILY MONITORING"
        dashboard.merge_cells("A1:M1")
        self._create_table_sheet(workbook.create_sheet("DATABASE"), list(settings.MONITORING_PLANT_COLUMNS), "Table1")
        workbook.save(self.monitoring_path)

    def _create_database_workbook(self, extra_rows=()):
        """Like SKT_DATABASE_IPC.xlsx: the mapped columns, unmapped ones, and a formula column."""
        headers = ["Seed", *settings.DATABASE_IPC_COLUMNS, "Total VFI FW", "Check"]
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "IPC_SKT"
        self._create_table_sheet(sheet, headers, "Table_Database_IPC", extra_rows)
        check = get_column_letter(len(headers))
        sheet[f"{check}2"] = "=B2*2"  # A formula the append copies down.
        workbook.save(self.database_path)

    @property
    def last_response_file(self):
        return self.root / "cache" / "last-response.json"

    def _write_last_response_id(self, response_id):
        self.last_response_file.parent.mkdir(exist_ok=True)
        self.last_response_file.write_text(json.dumps({"last_response_id": response_id, "saved_at": "x"}), encoding="utf-8")

    def _read_last_response_id(self):
        return json.loads(self.last_response_file.read_text(encoding="utf-8"))["last_response_id"]

    @property
    def client_config_file(self):
        return self.root / "config" / "client-config.json"

    def _write_client_config(self, config, brand_config=BRAND_CONFIG):
        self.client_config_file.parent.mkdir(exist_ok=True)
        self.client_config_file.write_text(json.dumps(config), encoding="utf-8")
        (self.client_config_file.parent / "brand-config.json").write_text(json.dumps(brand_config), encoding="utf-8")

    def _write_report(self, responded_at, samples, server_config=SERVER_CONFIG, status="ok"):
        report = {
            "request": "REQUEST QUALITY IPC REPORT DATA",
            "responded_at": responded_at,
            "status": status,
            "server_config": server_config,
            "report": {"samples_after": None, "sample_count": len(samples), "samples": samples},
        }
        (self.root / "report.json").write_text(json.dumps(report), encoding="utf-8")

    def _run(self):
        with self.assertLogs("client", "INFO") as logs:
            result = append_to_database.append_data_to_excel_database(
                env_file=self.root / ".env", client_config_file=self.client_config_file, project_root=self.root,
            )
        self.logs = logs.output
        return result

    def _rows(self, path, sheet_name):
        sheet = load_workbook(path)[sheet_name]
        headers = [cell.value for cell in sheet[1]]
        return sheet, [dict(zip(headers, (cell.value for cell in row))) for row in sheet.iter_rows(min_row=2)]

    def _archives(self):
        return sorted((self.root / "out" / "archive").rglob("*.xlsx"))

    def _assert_nothing_written(self, monitoring_before, database_before):
        self.assertEqual(self.monitoring_path.read_bytes(), monitoring_before)
        self.assertEqual(self.database_path.read_bytes(), database_before)
        self.assertEqual(self._archives(), [])
        self.assertEqual(self._read_last_response_id(), "261124003")

    # endregion

    def test_successful_run(self):
        result = self._run()
        self.assertEqual(result.appended_row_count, 2)
        self.assertEqual(result.set_samples, [1, 2])
        self.assertEqual([(rows.first_row, rows.last_row) for rows in result.appended], [(2, 3), (2, 3)])
        self.assertEqual(self._read_last_response_id(), "261124005")

        # 1. One archive per Set Sample.
        self.assertEqual(
            [path.relative_to(self.root / "out" / "archive").as_posix() for path in self._archives()],
            ["RK1/2026/48/SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0001.xlsx",
             "RK1/2026/48/SKT_PRIMA_RK1_GEDUNG-14_26_11_24_02_0001.xlsx"],
        )
        sheet, rows = self._rows(self._archives()[0], settings.ARCHIVE_SHEET_NAME)
        self.assertEqual(list(rows[0]), list(settings.ARCHIVE_COLUMNS))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["NAMA PEKERJA"], "Anjarwati")
        self.assertEqual(rows[0]["TRIAL 1"], 7)
        self.assertEqual(rows[0]["CW RANGE [1]"], "1.95-1.99")
        self.assertEqual(rows[0]["VFI NC WEAK/OPEN 04"], 250)
        self.assertEqual(sheet.tables[settings.ARCHIVE_TABLE_NAME].ref, f"A1:{get_column_letter(len(settings.ARCHIVE_COLUMNS))}2")

        # 2. SKT PRIMA MONITORING PLANT.
        workbook = load_workbook(self.monitoring_path)
        self.assertEqual(workbook["DASHBOARD"]["A1"].value, "PRIMA DAILY MONITORING")
        sheet, rows = self._rows(self.monitoring_path, "DATABASE")
        self.assertEqual(sheet.tables["Table1"].ref, f"A1:{get_column_letter(len(settings.MONITORING_PLANT_COLUMNS))}3")
        self.assertEqual([row["NO"] for row in rows], [1, 2])
        self.assertEqual(rows[0]["TANGGAL"], datetime(2026, 11, 23))
        self.assertEqual((rows[0]["GEDUNG"], rows[0]["UNIT"]), ("GEDUNG 14", "GEDUNG 14"))
        self.assertEqual((rows[0]["CW [1]"], rows[0]["CW [2]"]), (1.97, 2.02))
        self.assertAlmostEqual(rows[0]["IF"], 416.6666667)  # The VFI, not the count.
        self.assertEqual((rows[0]["SPEC_BOTTOM_CW"], rows[0]["SPEC_UPPER_CW"]), (1.88, 2.16))
        self.assertEqual(rows[1]["SPEC_BOTTOM_CW"], 1.4)  # The second sample is SAI12.

        # 3. SKT DATABASE IPC.
        sheet, rows = self._rows(self.database_path, "IPC_SKT")
        self.assertEqual(sheet.tables["Table_Database_IPC"].ref, f"A1:{get_column_letter(sheet.max_column)}3")
        self.assertEqual([row["ID tanggapan"] for row in rows], [261124004, 261124005])  # Numbers.
        submitted = rows[0]["Tanggal pengiriman"]  # Excel stores times to about a millisecond.
        self.assertLess(abs((submitted - datetime(2026, 11, 24, 11, 40, 41, 362000)).total_seconds()), 0.01)
        self.assertEqual(rows[0]["Tanggal Pemeriksaan"], "2026-11-23 12:16:16")  # Text, not a date.
        self.assertEqual(rows[0]["Brand"], "DSS12")
        self.assertEqual(rows[1]["Brand"], "SAI12")
        self.assertEqual(rows[0]["VFI NC Wrinkled"], 30)
        self.assertAlmostEqual(rows[0]["Total VFI Cig."], 726.6666667)
        self.assertEqual(rows[0]["%In Spec CW"], 100)
        self.assertEqual(rows[1]["%In Spec CW"], 0)
        self.assertEqual((rows[0]["Week"], rows[0]["Month Name"], rows[0]["Brand Code"]), (48, "Nov", 1))
        self.assertEqual((rows[0]["Factory"], rows[0]["Product"]), ("PH", "SKT"))
        self.assertEqual(rows[0]["Loc.-Brand"], "GEDUNG 14-DSS12")
        self.assertIsNone(rows[0]["Seed"])  # Not in the column dictionary.
        self.assertIsNone(rows[0]["Total VFI FW"])
        self.assertEqual([row["Check"] for row in rows], ["=B2*2", "=B3*2"])  # The formula is copied down.

    def test_same_report_twice_is_appended_twice(self):
        self._run()
        result = self._run()
        self.assertEqual([(rows.first_row, rows.last_row) for rows in result.appended], [(4, 5), (4, 5)])
        _, rows = self._rows(self.monitoring_path, "DATABASE")
        self.assertEqual([row["NO"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(len(self._archives()), 4)
        self.assertTrue(self._archives()[1].name.endswith("_01_0002.xlsx"))

    def test_rows_go_below_existing_rows(self):
        existing = [None] * (len(settings.DATABASE_IPC_COLUMNS) + 3)
        existing[1] = 261120001
        self._create_database_workbook([existing, existing])
        self._write_last_response_id("261120001")  # Another date: numbering starts again.
        result = self._run()
        self.assertEqual((result.appended[1].first_row, result.appended[1].last_row), (4, 5))
        _, rows = self._rows(self.database_path, "IPC_SKT")
        self.assertEqual([row["ID tanggapan"] for row in rows], [261120001, 261120001, 261124001, 261124002])

    def test_locked_workbook_changes_nothing_and_deletes_the_archives(self):
        monitoring, database = self.monitoring_path.read_bytes(), self.database_path.read_bytes()
        lock = self.database_path.with_name(f"~${self.database_path.name}")
        lock.touch()
        with self.assertRaises(errors.WorkbookLockedError):
            self._run()
        self._assert_nothing_written(monitoring, database)

    def test_missing_column_changes_nothing(self):
        workbook = load_workbook(self.monitoring_path)
        workbook["DATABASE"]["G1"] = "UNIT NAME"
        workbook["DATABASE"].tables["Table1"].tableColumns[6].name = "UNIT NAME"  # As Excel renames it.
        workbook.save(self.monitoring_path)
        monitoring, database = self.monitoring_path.read_bytes(), self.database_path.read_bytes()
        with self.assertRaises(errors.MissingExcelColumnError) as context:
            self._run()
        self.assertIn("'UNIT'", str(context.exception))
        self._assert_nothing_written(monitoring, database)

    def test_missing_worksheet_is_reported(self):
        workbook = load_workbook(self.database_path)
        workbook["IPC_SKT"].title = "Sheet1"
        workbook.save(self.database_path)
        with self.assertRaises(errors.WorksheetNotFoundError):
            self._run()
        self.assertEqual(self._archives(), [])

    def test_group_without_model_is_rejected(self):
        self._write_report("2026-11-24T04:40:41+00:00", [{**SAMPLE, "Nama Group / Cell": "G99 - CELL 1"}])
        with self.assertRaises(errors.ConfigurationError) as context:
            self._run()
        self.assertIn("G99 - CELL 1", str(context.exception))
        self.assertEqual(self._archives(), [])

    def test_group_model_missing_from_brand_config_is_rejected(self):
        self._write_client_config({**CLIENT_CONFIG, "GROUP_MODELS": {"G14 - CELL 7": "XYZ12"}})
        with self.assertRaises(errors.ConfigurationError):
            self._run()

    def test_other_bagian_leaves_vfi_empty(self):
        self._write_report("2026-11-24T04:40:41+00:00", [SAMPLE], {**SERVER_CONFIG, "BAGIAN": "Packing"})
        self._run()
        self.assertTrue(any("VFI_BAGIAN" in line for line in self.logs))
        _, rows = self._rows(self.database_path, "IPC_SKT")
        self.assertIsNone(rows[0]["Total VFI Cig."])
        self.assertEqual(rows[0]["Avg. CW"], 1.995)

    def test_empty_report_writes_nothing(self):
        monitoring, database = self.monitoring_path.read_bytes(), self.database_path.read_bytes()
        self._write_report("2026-11-24T04:40:41+00:00", [])
        self.assertEqual(self._run().appended_row_count, 0)
        self._assert_nothing_written(monitoring, database)

    def test_invalid_reports_are_rejected(self):
        without_start = {key: value for key, value in SAMPLE.items() if key != "Start"}
        cases = {
            "set sample": ([{**SAMPLE, "Set Sample": None}], SERVER_CONFIG, "ok", errors.InvalidInputError),
            "view column": ([without_start], SERVER_CONFIG, "ok", errors.InvalidInputError),
            "server config": ([SAMPLE], None, "ok", errors.InvalidInputError),
            "status": ([SAMPLE], SERVER_CONFIG, "error", errors.InvalidInputError),
            "unit": ([SAMPLE], {**SERVER_CONFIG, "LOKASI": "A/B"}, "ok", errors.ConfigurationError),
        }
        for name, (samples, server_config, status, error) in cases.items():
            with self.subTest(name=name):
                self._write_report("2026-11-24T04:40:41+00:00", samples, server_config, status)
                with self.assertRaises(error):
                    self._run()
                self.assertEqual(self._archives(), [])

    def test_server_without_machine_details_still_appends(self):
        server_config = {key: SERVER_CONFIG[key] for key in ("PLANT", "LOKASI", "BAGIAN")}
        self._write_report("2026-11-24T04:40:41+00:00", [SAMPLE], server_config)
        self.assertEqual(self._run().appended_row_count, 1)

    def test_response_is_processed_without_a_json_file(self):
        response = json.loads((self.root / "report.json").read_text(encoding="utf-8"))
        with self.assertLogs("client", "INFO"):
            result = append_to_database.append_response_to_database(
                response, env_file=self.root / ".env", client_config_file=self.client_config_file, project_root=self.root,
            )
        self.assertEqual(result.appended_row_count, 2)

    def test_damaged_last_response_file_is_rejected(self):
        self.last_response_file.write_text("{", encoding="utf-8")
        with self.assertRaises(errors.ConfigurationError):
            self._run()

    def test_old_last_response_file_is_moved_to_the_cache_folder(self):
        old = self.root / "last-response.json"
        self.last_response_file.replace(old)
        self._run()
        self.assertFalse(old.exists())
        self.assertEqual(self._read_last_response_id(), "261124005")

    def test_missing_workbook_is_reported(self):
        os.remove(self.database_path)
        with self.assertRaises(errors.WorkbookNotFoundError):
            self._run()

    def test_old_master_data_config_is_reported(self):
        self._write_client_config({"MASTER_DATA": {"EXCEL_PATH": "x.xlsx"}, "GROUP_MODELS": {}})
        with self.assertLogs("client", "WARNING") as logs, self.assertRaises(errors.ConfigurationError) as context:
            append_to_database.append_data_to_excel_database(
                env_file=self.root / ".env", client_config_file=self.client_config_file, project_root=self.root,
            )
        self.assertIn("OUTPUT_FILES", str(context.exception))
        self.assertTrue(any("MASTER_DATA" in line for line in logs.output))

    def test_file_run_without_report_json_path_is_reported(self):
        (self.root / ".env").write_text("", encoding="utf-8")
        with self.assertRaises(errors.ConfigurationError):
            self._run()


if __name__ == "__main__":
    unittest.main()
