"""Reads config/server-config.json: where this server device is, and which device it is.
Every report response includes it, so the client knows where the data came from."""

import json
from pathlib import Path

SERVER_CONFIG_FILE = Path(__file__).resolve().parents[2] / "config" / "server-config.json"

CONFIG_PLANT = "PLANT"
CONFIG_LOKASI = "LOKASI"
CONFIG_BAGIAN = "BAGIAN"
CONFIG_MACHINE_NAME = "MACHINE_NAME"
CONFIG_MACHINE_SERIAL_CODE = "MACHINE_SERIAL_CODE"
SERVER_CONFIG_KEYS = (
    CONFIG_PLANT,
    CONFIG_LOKASI,
    CONFIG_BAGIAN,
    CONFIG_MACHINE_NAME,
    CONFIG_MACHINE_SERIAL_CODE,
)


class ServerConfigError(Exception):
    """server-config.json is missing or invalid. The message explains what to fix."""


def load_server_config(config_file: Path = SERVER_CONFIG_FILE) -> dict[str, str]:
    """Returns every key of SERVER_CONFIG_KEYS as trimmed text."""
    if not config_file.is_file():
        raise ServerConfigError(
            f"{config_file} was not found. Create it with server-setting.bat, or copy "
            f"{config_file.name}.example and fill it in."
        )
    try:
        values = json.loads(config_file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ServerConfigError(f"{config_file} isn't valid JSON: {error}") from error
    except OSError as error:
        raise ServerConfigError(f"{config_file} can't be read: {error}") from error
    try:
        return parse_server_config(values)
    except ValueError as error:
        raise ServerConfigError(f"{config_file}: {error}") from error


def parse_server_config(values) -> dict[str, str]:
    """Checks the file's JSON object. Raises ValueError naming the first invalid key."""
    if not isinstance(values, dict):
        raise ValueError("must contain a JSON object.")
    config: dict[str, str] = {}
    for key in SERVER_CONFIG_KEYS:
        value = values.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be non-empty text.")
        config[key] = value.strip()
    return config
