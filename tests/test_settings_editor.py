"""Tests for the settings pages' server (src/settings_editor/).

Run: python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from settings_editor import sections  # noqa: E402
from settings_editor.web import PAGES_FOLDER, create_settings_server  # noqa: E402

REQUIREMENT = {
    "TARGET_CW": 2.02, "TOLERANCE_CW": 0.14,
    "TARGET_ME": 8.0, "TOLERANCE_ME": 0.25,
    "TARGET_BE": 10.0, "TOLERANCE_BE": 0.25,
}
BRANDS = {
    "DSS": {"MODELS": ["DSS12", "DSS16"], "INSPEC_REQUIREMENTS": REQUIREMENT},
    "SAI": {"MODELS": ["SAI12"], "INSPEC_REQUIREMENTS": {**REQUIREMENT, "TARGET_CW": 1.9}},
}
SERVER = {
    "PLANT": "RK2", "LOKASI": "GEDUNG 14", "BAGIAN": "Rolling & Cutting",
    "MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-001",
}


class SettingsServerTests(unittest.TestCase):
    """Starts the real server on a free port and uses it like the pages do."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.root = Path(self._directory.name)
        self.config = self.root / "config"
        self.server = create_settings_server("client", 0, config_folder=self.config, project_root=self.root)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._directory.cleanup()

    def _get(self, path):
        with urllib.request.urlopen(self.base + path) as response:
            return response.read(), response.headers["Content-Type"]

    def _post(self, path, body):
        request = urllib.request.Request(
            self.base + path, json.dumps(body).encode(), {"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(request) as response:
            return json.loads(response.read())

    def _file(self, name):
        return json.loads((self.config / name).read_text(encoding="utf-8"))

    def test_pages_and_their_files_are_served(self):
        page, content_type = self._get("/")
        self.assertIn(b"Client Settings", page)
        self.assertTrue(content_type.startswith("text/html"))
        for name in ("server-settings.html", "brand-settings.html", "common.css", "common.js"):
            with self.subTest(name=name):
                self.assertTrue(self._get(f"/{name}")[0])
                self.assertTrue((PAGES_FOLDER / name).is_file())
        with self.assertRaises(urllib.error.HTTPError):
            self._get("/../README.md")

    def test_server_settings_are_saved_without_ip_address(self):
        result = self._post("/api/server-config", {**SERVER, "IP_ADDRESS": "1.2.3.4", "PLANT": " RK1 "})
        self.assertTrue(result["ok"])
        self.assertEqual(self._file("server-config.json"), {**SERVER, "PLANT": "RK1"})
        self.assertFalse(self._post("/api/server-config", {**SERVER, "MACHINE_NAME": ""})["ok"])

    def test_brands_then_groups_then_servers(self):
        self.assertTrue(self._post("/api/brand-config", {"BRANDS": BRANDS})["ok"])
        self.assertEqual(self._file("brand-config.json"), {"BRANDS": BRANDS})
        # A model can only be in one brand.
        bad = {**BRANDS, "SAI": {**BRANDS["SAI"], "MODELS": ["DSS16"]}}
        self.assertFalse(self._post("/api/brand-config", {"BRANDS": bad})["ok"])

        state = json.loads(self._get("/api/client-config")[0])
        self.assertEqual([item["model"] for item in state["models"]], ["DSS12", "DSS16", "SAI12"])

        result = self._post("/api/client-config/group-models", {"GROUP_MODELS": {"G14 - CELL 7": "dss16"}})
        self.assertTrue(result["ok"])
        self.assertFalse(self._post("/api/client-config/group-models", {"GROUP_MODELS": {"G1": "XX99"}})["ok"])

        servers = [{"MACHINE_NAME": "D-1", "MACHINE_SERIAL_CODE": "SN-1", "IP_ADDRESS": ""}]
        result = self._post("/api/client-config/servers", {"SERVER_IP_ADDRESSES": servers})
        self.assertTrue(result["ok"])
        self.assertTrue(result["warnings"])  # No IP address, so it's skipped.

        output = {"ARCHIVE_FOLDER": "archive", "MONITORING_PLANT": '"monitoring.xlsx"', "DATABASE_IPC": "database.xlsx"}
        result = self._post("/api/client-config/output-files", output)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["warnings"]), 3)  # Neither workbook nor the folder exists yet.
        self.assertFalse(self._post("/api/client-config/output-files", {**output, "DATABASE_IPC": "monitoring.xlsx"})["ok"])
        state = json.loads(self._get("/api/client-config")[0])
        self.assertFalse(state["output_files_status"]["paths"]["DATABASE_IPC"]["found"])

        # Each save keeps the other sections.
        self.assertEqual(
            self._file("client-config.json"),
            {
                "OUTPUT_FILES": {"ARCHIVE_FOLDER": "archive", "MONITORING_PLANT": "monitoring.xlsx", "DATABASE_IPC": "database.xlsx"},
                "GROUP_MODELS": {"G14 - CELL 7": "DSS16"},
                "SERVER_IP_ADDRESSES": servers,
            },
        )

        # Removing a model that a group uses is saved, with a warning.
        result = self._post("/api/brand-config", {"BRANDS": {"DSS": {**BRANDS["DSS"], "MODELS": ["DSS12"]}}})
        self.assertTrue(result["ok"])
        self.assertIn("DSS16", result["warnings"][0])

    def test_requests_from_other_hosts_are_refused(self):
        request = urllib.request.Request(self.base + "/api/client-config", headers={"Host": "evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as context:
            urllib.request.urlopen(request)
        self.assertEqual(context.exception.code, 403)


class ExampleConfigTests(unittest.TestCase):
    """The committed .example files must be valid, so copying them gives a working start."""

    def test_examples_are_valid(self):
        root = Path(__file__).resolve().parents[1]
        files = sections.ConfigFiles(root / "config", root)
        example = lambda name: json.loads((root / "config" / f"{name}.example").read_text(encoding="utf-8"))

        from client.brands import parse_brands
        from client.configuration import parse_group_models, parse_output_files, parse_server_ip_addresses
        from server.server_config import parse_server_config

        brands = parse_brands(example("brand-config.json"))
        client = example("client-config.json")
        parse_output_files(client["OUTPUT_FILES"], root)
        parse_group_models(client["GROUP_MODELS"], brands)
        parse_server_ip_addresses(client["SERVER_IP_ADDRESSES"])
        parse_server_config(example("server-config.json"))
        self.assertEqual(files.client.name, "client-config.json")


if __name__ == "__main__":
    unittest.main()
