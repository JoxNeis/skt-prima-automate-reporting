"""Loads the client device settings: config/client-config.json and config/brand-config.json.

client-config.json:

    {
        "MASTER_DATA": {
            "EXCEL_PATH": "C:\\...\\Quality Inspection Report - Master Data.xlsx",
            "SHEET_NAME": "IPC SKT"
        },
        "GROUP_MODELS": { "G14 - CELL 7": "DSS12" },
        "SERVER_IP_ADDRESSES": [
            { "MACHINE_NAME": "DESKTOP-1", "MACHINE_SERIAL_CODE": "SN-001", "IP_ADDRESS": "192.168.50.1" }
        ]
    }

- MASTER_DATA: the master data workbook. SHEET_NAME may be empty: the worksheet whose row 1
  has an "ID tanggapan" header is used. A relative EXCEL_PATH is taken from the project folder.
- GROUP_MODELS: the group of each sample (the view's "Nama Group / Cell") -> the model it
  makes. The model must be in brand-config.json, which gives its brand and inspec
  requirement (see client/brands.py). Group names match ignoring case and repeated spaces.
- SERVER_IP_ADDRESSES: the server devices the client asks for a report, one after the other.

Edit the files with client-setting.bat and brand-setting.bat, or by hand.
Only REPORT_JSON_PATH, used to append a saved response file, is still read from .env.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from client.brands import Brand, find_brand_of_model, load_brands
from client.errors import ConfigurationError, WorkbookNotFoundError
from client.values import normalize_header_name
from managers.environment_manager import (
    ENV_CLIENT_DEFAULT_SERVER_HOST,
    ENV_REPORT_JSON_PATH,
    EnvironmentManager,
)

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FOLDER = PROJECT_ROOT / "config"
# Files the programs write while running, such as last-response.json.
CACHE_FOLDER = PROJECT_ROOT / "cache"
ENV_FILE = PROJECT_ROOT / ".env"
CLIENT_CONFIG_FILE = CONFIG_FOLDER / "client-config.json"
BRAND_CONFIG_FILE = CONFIG_FOLDER / "brand-config.json"
CLIENT_CONFIG_LABEL = "config/client-config.json"
SUPPORTED_WORKBOOK_SUFFIXES = {".xlsx"}

# Keys in client-config.json.
CONFIG_MASTER_DATA = "MASTER_DATA"
CONFIG_GROUP_MODELS = "GROUP_MODELS"
CONFIG_SERVER_IP_ADDRESSES = "SERVER_IP_ADDRESSES"
# Required sections.
CLIENT_CONFIG_KEYS = (CONFIG_MASTER_DATA, CONFIG_GROUP_MODELS)
# Optional sections. SERVER_IP_ADDRESSES is only needed to ask the servers for a report.
OPTIONAL_CLIENT_CONFIG_KEYS = (CONFIG_SERVER_IP_ADDRESSES,)
# The order of the sections in the file.
CLIENT_CONFIG_ORDER = (CONFIG_MASTER_DATA, CONFIG_GROUP_MODELS, CONFIG_SERVER_IP_ADDRESSES)
# Older keys whose settings moved, and where they are now.
MOVED_CLIENT_CONFIG_KEYS = {
    "INSPEC_REQUIREMENTS": "INSPEC_REQUIREMENTS of each brand in config/brand-config.json",
    "MASTER_BRAND_CODES": "MODELS of each brand in config/brand-config.json",
    "GROUP_BRAND": f"{CONFIG_GROUP_MODELS}, which maps each group to a model such as DSS12",
}

# Keys of the MASTER_DATA section.
MASTER_DATA_EXCEL_PATH = "EXCEL_PATH"
MASTER_DATA_SHEET_NAME = "SHEET_NAME"
MASTER_DATA_KEYS = (MASTER_DATA_EXCEL_PATH, MASTER_DATA_SHEET_NAME)
# No longer used, but still accepted so an older file keeps working.
MASTER_DATA_TABLE_NAME = "TABLE_NAME"
LEGACY_MASTER_DATA_KEYS = (MASTER_DATA_TABLE_NAME,)

# Keys of each entry of SERVER_IP_ADDRESSES. The first two match the server's server-config.json.
SERVER_MACHINE_NAME = "MACHINE_NAME"
SERVER_MACHINE_SERIAL_CODE = "MACHINE_SERIAL_CODE"
SERVER_IP_ADDRESS = "IP_ADDRESS"
SERVER_ENTRY_KEYS = (SERVER_MACHINE_NAME, SERVER_MACHINE_SERIAL_CODE, SERVER_IP_ADDRESS)

# .env settings that moved to MASTER_DATA. Still set ones are reported, because they're ignored.
MOVED_ENV_SETTINGS = {
    "EXCEL_DATABASE_PATH": MASTER_DATA_EXCEL_PATH,
    "EXCEL_DATABASE_SHEET": MASTER_DATA_SHEET_NAME,
}
# The server IP in .env, replaced by SERVER_IP_ADDRESSES. Still used when that list is
# missing, with a warning.
LEGACY_ENV_SERVER_HOST = ENV_CLIENT_DEFAULT_SERVER_HOST


@dataclass(frozen=True)
class ExcelConfig:
    """The master data workbook and its worksheet, from MASTER_DATA."""

    workbook_path: Path
    worksheet_name: str | None


@dataclass(frozen=True)
class ServerEntry:
    """One server device in SERVER_IP_ADDRESSES."""

    machine_name: str
    machine_serial_code: str
    # Empty when it isn't known yet. The client skips such a server.
    ip_address: str

    @property
    def label(self) -> str:
        return f"{self.machine_name} ({self.machine_serial_code})"


@dataclass(frozen=True)
class ClientConfig:
    """Everything in config/client-config.json, with the brands of config/brand-config.json."""

    excel: ExcelConfig
    # {group name: model}, as written in GROUP_MODELS.
    group_models: dict[str, str]
    # {brand: Brand}, from brand-config.json.
    brands: dict[str, Brand]
    servers: list[ServerEntry] = field(default_factory=list)

    def find_model(self, group_name: str) -> str | None:
        """Returns the model of the group, matching its name ignoring case and repeated spaces."""
        wanted = normalize_header_name(group_name)
        for group, model in self.group_models.items():
            if normalize_header_name(group) == wanted:
                return model
        return None


def resolve_project_path(value: str | Path, project_root: Path = PROJECT_ROOT) -> Path:
    """Returns the path, with a relative path taken from the project folder."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


# region CLIENT CONFIG
def read_client_config_values(config_file: Path = CLIENT_CONFIG_FILE) -> dict[str, Any]:
    """Returns the JSON object in the file. Raises ConfigurationError if it's missing or invalid."""
    if not config_file.is_file():
        raise ConfigurationError(
            f"{config_file} was not found. Create it with client-setting.bat, or copy "
            f"{config_file.name}.example and fill it in."
        )
    try:
        values = json.loads(config_file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ConfigurationError(f"{config_file} isn't valid JSON: {error}") from error
    except OSError as error:
        raise ConfigurationError(f"{config_file} can't be read: {error}") from error
    if not isinstance(values, dict):
        raise ConfigurationError(f"{config_file} must contain a JSON object.")
    return values


def parse_master_data(values: Any, project_root: Path = PROJECT_ROOT) -> ExcelConfig:
    """Returns the MASTER_DATA section. Raises ValueError if it's invalid.

    Doesn't check that the workbook exists: see validate_workbook_path().
    """
    if not isinstance(values, dict):
        raise ValueError(f"must be an object with {', '.join(MASTER_DATA_KEYS)}.")
    unknown = sorted(set(values) - set(MASTER_DATA_KEYS) - set(LEGACY_MASTER_DATA_KEYS))
    if unknown:
        raise ValueError(f"has unknown keys: {', '.join(unknown)}.")
    if isinstance(values.get(MASTER_DATA_TABLE_NAME), str) and values[MASTER_DATA_TABLE_NAME].strip():
        LOGGER.warning(
            "%s.%s is no longer used: the master data is a plain worksheet, not an Excel Table. "
            "You can remove it.", CONFIG_MASTER_DATA, MASTER_DATA_TABLE_NAME,
        )

    excel_path = values.get(MASTER_DATA_EXCEL_PATH)
    if not isinstance(excel_path, str) or not excel_path.strip():
        raise ValueError(f"{MASTER_DATA_EXCEL_PATH} must be the path of the master data workbook.")
    workbook_path = resolve_project_path(excel_path.strip(), project_root)
    if workbook_path.suffix.lower() not in SUPPORTED_WORKBOOK_SUFFIXES:
        raise ValueError(
            f"{MASTER_DATA_EXCEL_PATH} must be an .xlsx workbook, not {workbook_path.name!r}."
        )

    def optional_text(key: str) -> str | None:
        value = values.get(key)
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{key} must be text, or empty.")
        return value.strip() or None

    return ExcelConfig(
        workbook_path=workbook_path,
        worksheet_name=optional_text(MASTER_DATA_SHEET_NAME),
    )


def parse_group_models(values: Any, brands: dict[str, Brand] | None = None) -> dict[str, str]:
    """Returns {group name: model} from GROUP_MODELS. Raises ValueError if it's invalid.

    With brands, each model must be one of theirs, and is written as the brand config writes it.
    """
    if values is None:
        values = {}
    if not isinstance(values, dict):
        raise ValueError('must be an object such as {"G14 - CELL 7": "DSS12"}.')
    groups: dict[str, str] = {}
    for raw_group, raw_model in values.items():
        group = " ".join(raw_group.split())
        if not group:
            raise ValueError("has a group with an empty name.")
        if not isinstance(raw_model, str) or not raw_model.strip():
            raise ValueError(f"has no model for the group {group!r}.")
        if any(normalize_header_name(existing) == normalize_header_name(group) for existing in groups):
            raise ValueError(f"has the group {group!r} more than once.")
        model = raw_model.strip()
        if brands is not None:
            found = find_brand_of_model(brands, model)
            if found is None:
                raise ValueError(
                    f"maps the group {group!r} to {model!r}, which isn't a model in "
                    "config/brand-config.json. Add it there with brand-setting.bat first."
                )
            model = found[1]
        groups[group] = model
    return groups


def parse_server_ip_addresses(values: Any) -> list[ServerEntry]:
    """Returns the SERVER_IP_ADDRESSES entries. Raises ValueError if one is invalid."""
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError(f"must be a list of objects with {', '.join(SERVER_ENTRY_KEYS)}.")
    servers: list[ServerEntry] = []
    for number, entry in enumerate(values, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"entry {number} must be an object with {', '.join(SERVER_ENTRY_KEYS)}.")
        unknown = sorted(set(entry) - set(SERVER_ENTRY_KEYS))
        if unknown:
            raise ValueError(f"entry {number} has unknown keys: {', '.join(unknown)}.")
        texts = {}
        for key in SERVER_ENTRY_KEYS:
            value = entry.get(key, "")
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise ValueError(f"{key} of entry {number} must be text.")
            texts[key] = value.strip()
        for key in (SERVER_MACHINE_NAME, SERVER_MACHINE_SERIAL_CODE):
            if not texts[key]:
                raise ValueError(f"{key} of entry {number} must not be empty.")
        if " " in texts[SERVER_IP_ADDRESS]:
            raise ValueError(f"{SERVER_IP_ADDRESS} of entry {number} must not contain spaces.")
        server = ServerEntry(
            machine_name=texts[SERVER_MACHINE_NAME],
            machine_serial_code=texts[SERVER_MACHINE_SERIAL_CODE],
            ip_address=texts[SERVER_IP_ADDRESS],
        )
        for other in servers:
            if other.machine_serial_code.casefold() == server.machine_serial_code.casefold():
                raise ValueError(f"has the serial code {server.machine_serial_code!r} more than once.")
            if server.ip_address and other.ip_address == server.ip_address:
                raise ValueError(f"has the IP address {server.ip_address!r} more than once.")
        servers.append(server)
    return servers


def load_client_configuration(
    config_file: Path = CLIENT_CONFIG_FILE,
    project_root: Path = PROJECT_ROOT,
    brand_config_file: Path | None = None,
) -> ClientConfig:
    """Reads and checks client-config.json and brand-config.json.

    brand_config_file defaults to brand-config.json next to client-config.json.
    """
    values = read_client_config_values(config_file)
    brand_config_file = brand_config_file or config_file.with_name(BRAND_CONFIG_FILE.name)

    missing_keys = [key for key in CLIENT_CONFIG_KEYS if key not in values]
    if missing_keys:
        raise ConfigurationError(
            f"{config_file} is missing: {', '.join(missing_keys)}. Add them with "
            "client-setting.bat, or by hand."
        )

    for key in sorted(set(values) & set(MOVED_CLIENT_CONFIG_KEYS)):
        LOGGER.warning("%s in %s is no longer used. The setting is now %s.", key, config_file, MOVED_CLIENT_CONFIG_KEYS[key])
    unknown_keys = sorted(
        set(values) - set(CLIENT_CONFIG_KEYS) - set(OPTIONAL_CLIENT_CONFIG_KEYS) - set(MOVED_CLIENT_CONFIG_KEYS)
    )
    if unknown_keys:
        LOGGER.warning("%s has keys that aren't used, which are ignored: %s.", config_file, unknown_keys)

    try:
        excel = parse_master_data(values[CONFIG_MASTER_DATA], project_root)
    except ValueError as error:
        raise ConfigurationError(f"{CONFIG_MASTER_DATA} in {config_file}: {error}") from error

    brands = load_brands(brand_config_file)
    try:
        group_models = parse_group_models(values[CONFIG_GROUP_MODELS], brands)
    except ValueError as error:
        raise ConfigurationError(f"{CONFIG_GROUP_MODELS} in {config_file} {error}") from error

    try:
        servers = parse_server_ip_addresses(values.get(CONFIG_SERVER_IP_ADDRESSES))
    except ValueError as error:
        raise ConfigurationError(f"{CONFIG_SERVER_IP_ADDRESSES} in {config_file} {error}") from error

    return ClientConfig(excel=excel, group_models=group_models, brands=brands, servers=servers)


def validate_workbook_path(workbook_path: Path) -> None:
    """Raises WorkbookNotFoundError unless the path is an existing .xlsx file."""
    setting = f"{CONFIG_MASTER_DATA}.{MASTER_DATA_EXCEL_PATH} in {CLIENT_CONFIG_LABEL}"
    if not workbook_path.exists():
        raise WorkbookNotFoundError(
            f"The Excel master data {workbook_path} doesn't exist. Check {setting}, "
            "or create the workbook first."
        )
    if not workbook_path.is_file():
        raise WorkbookNotFoundError(f"{setting} points to {workbook_path}, which isn't a file.")
    if workbook_path.suffix.lower() not in SUPPORTED_WORKBOOK_SUFFIXES:
        raise WorkbookNotFoundError(
            f"{workbook_path} isn't an .xlsx workbook. Save it as .xlsx in Excel first."
        )


# endregion


# region .env
def read_report_json_path(env_file: Path = ENV_FILE, project_root: Path = PROJECT_ROOT) -> Path | None:
    """Returns REPORT_JSON_PATH from .env, or None if it isn't set."""
    if not env_file.is_file():
        return None
    value = EnvironmentManager(env_file).get(ENV_REPORT_JSON_PATH)
    if value is None or not value.strip():
        return None
    return resolve_project_path(value.strip(), project_root)


def warn_about_moved_env_settings(env_file: Path = ENV_FILE) -> None:
    """Logs a warning for each Excel setting still in .env, because it's no longer read."""
    if not env_file.is_file():
        return
    environment = EnvironmentManager(env_file)
    for env_name, master_data_key in MOVED_ENV_SETTINGS.items():
        if environment.get(env_name):
            LOGGER.warning(
                "%s in %s is no longer used and is ignored. The setting is now %s.%s in %s.",
                env_name, env_file, CONFIG_MASTER_DATA, master_data_key, CLIENT_CONFIG_LABEL,
            )


# endregion
