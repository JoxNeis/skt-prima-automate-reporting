"""Tests for the server device's server-config.json and the client's choice of servers.

Run: python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import run_client  # noqa: E402
from client.configuration import ServerEntry  # noqa: E402
from client.errors import ConfigurationError  # noqa: E402
from server import server_config  # noqa: E402

SERVER_CONFIG = {
    "PLANT": "RK2", "LOKASI": "GEDUNG 14", "BAGIAN": "Rolling & Cutting",
    "MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-001",
}


class ServerConfigTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.file = Path(self._directory.name) / "server-config.json"

    def tearDown(self):
        self._directory.cleanup()

    def _load(self, values):
        self.file.write_text(json.dumps(values), encoding="utf-8")
        return server_config.load_server_config(self.file)

    def test_machine_details_are_passed_on(self):
        config = self._load({**SERVER_CONFIG, "MACHINE_NAME": " DESKTOP-1 "})
        self.assertEqual(config["MACHINE_NAME"], "DESKTOP-1")
        self.assertEqual(config["MACHINE_SERIAL_CODE"], "SN-001")

    def test_ip_address_is_no_longer_sent(self):
        self.assertNotIn("IP_ADDRESS", self._load({**SERVER_CONFIG, "IP_ADDRESS": "192.168.50.1"}))

    def test_machine_name_and_serial_code_are_required(self):
        for key in ("MACHINE_NAME", "MACHINE_SERIAL_CODE"):
            with self.subTest(key=key), self.assertRaises(server_config.ServerConfigError):
                self._load({**SERVER_CONFIG, key: ""})


class ChooseServersTests(unittest.TestCase):
    SERVERS = [
        ServerEntry("DESKTOP-1", "SN-001", "192.168.50.1"),
        ServerEntry("DESKTOP-2", "SN-002", "192.168.50.2"),
    ]

    def test_every_server_is_asked_by_default(self):
        self.assertEqual(run_client.choose_servers(self.SERVERS, None), self.SERVERS)

    def test_one_server_is_picked_by_ip_name_or_serial_code(self):
        for wanted in ("192.168.50.2", "desktop-2", "SN-002"):
            with self.subTest(wanted=wanted):
                self.assertEqual(run_client.choose_servers(self.SERVERS, wanted), [self.SERVERS[1]])

    def test_an_ip_outside_the_list_is_used_as_it_is(self):
        self.assertEqual(run_client.choose_servers(self.SERVERS, "10.0.0.9")[0].ip_address, "10.0.0.9")

    def test_empty_list_without_a_server_is_rejected(self):
        with mock.patch.object(run_client.EnvironmentManager, "get", return_value=None):
            with self.assertRaises(ConfigurationError):
                run_client.choose_servers([], None)

    def test_old_env_server_host_is_still_used_when_the_list_is_empty(self):
        with mock.patch.object(run_client.EnvironmentManager, "get", return_value="169.254.50.1"):
            with self.assertLogs("client", "WARNING"):
                servers = run_client.choose_servers([], None)
        self.assertEqual([server.ip_address for server in servers], ["169.254.50.1"])


if __name__ == "__main__":
    unittest.main()
