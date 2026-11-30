"""What the settings pages read and save. Each save checks its values with the same rules the
programs use, then replaces only its own part of the file and keeps the rest."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from client.brands import (
    BRAND_INSPEC_REQUIREMENTS,
    BRAND_MODELS,
    CONFIG_BRANDS,
    Brand,
    parse_brands,
)
from client.configuration import (
    CLIENT_CONFIG_ORDER,
    CONFIG_GROUP_MODELS,
    CONFIG_OUTPUT_FILES,
    CONFIG_SERVER_IP_ADDRESSES,
    OUTPUT_ARCHIVE_FOLDER,
    OUTPUT_FILES_KEYS,
    OUTPUT_WORKBOOK_LABELS,
    SERVER_ENTRY_KEYS,
    SERVER_IP_ADDRESS,
    SERVER_MACHINE_NAME,
    SERVER_MACHINE_SERIAL_CODE,
    parse_group_models,
    parse_output_files,
    parse_server_ip_addresses,
)
from client.inspec import REQUIREMENT_KEYS
from server.server_config import SERVER_CONFIG_KEYS, parse_server_config


class SettingsError(Exception):
    """A value can't be saved, or a file can't be read. The message is shown on the page."""


class ConfigFiles:
    """Where the config files are."""

    def __init__(self, config_folder: Path, project_root: Path):
        self.config_folder = config_folder
        self.project_root = project_root

    @property
    def server(self) -> Path:
        return self.config_folder / "server-config.json"

    @property
    def client(self) -> Path:
        return self.config_folder / "client-config.json"

    @property
    def brand(self) -> Path:
        return self.config_folder / "brand-config.json"


def read_json(path: Path) -> dict[str, Any]:
    """Returns the file's JSON object, or {} if the file doesn't exist or is empty."""
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise SettingsError(f"{path} can't be read: {error}") from error
    if not text.strip():
        return {}
    try:
        values = json.loads(text)
    except json.JSONDecodeError as error:
        raise SettingsError(f"{path} isn't valid JSON: {error}. Fix it by hand, then reload the page.") from error
    if not isinstance(values, dict):
        raise SettingsError(f"{path} must contain a JSON object. Fix it by hand, then reload the page.")
    return values


def write_json(path: Path, values: dict[str, Any]) -> None:
    """Writes through a temporary file, so a failed save can't leave a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as file:
            file.write(json.dumps(values, indent=4, ensure_ascii=False) + "\n")
        os.replace(temporary_name, path)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _saved(message: str, warnings: list[str] | None = None) -> dict[str, Any]:
    return {"ok": True, "message": message, "warnings": warnings or []}


def read_server_settings(files: ConfigFiles) -> dict[str, Any]:
    values = read_json(files.server)
    problem = None
    if values:
        try:
            parse_server_config(values)
        except ValueError as error:
            problem = str(error)
    return {
        "ok": True,
        "config_file": "config/server-config.json",
        "exists": files.server.exists(),
        "values": {key: _text(values.get(key)) for key in SERVER_CONFIG_KEYS},
        "problem": problem,
    }


def save_server_settings(files: ConfigFiles, body: Any) -> dict[str, Any]:
    values = {key: _text(body.get(key)) for key in SERVER_CONFIG_KEYS} if isinstance(body, dict) else None
    try:
        config = parse_server_config(values)
    except ValueError as error:
        raise SettingsError(f"Not saved: {error}") from error
    write_json(files.server, config)
    return _saved("Server settings saved. The server uses them for the next report, without a restart.")


def _load_brands(files: ConfigFiles) -> tuple[dict[str, Brand] | None, str | None]:
    """Returns the brands, or None and the reason they can't be used."""
    if not files.brand.exists():
        return None, "config/brand-config.json doesn't exist yet. Add the brands with brand-setting.bat."
    try:
        return parse_brands(read_json(files.brand)), None
    except (SettingsError, ValueError) as error:
        return None, f"config/brand-config.json: {error}"


def read_brand_settings(files: ConfigFiles) -> dict[str, Any]:
    values = read_json(files.brand)
    brands = values.get(CONFIG_BRANDS)
    problem = None
    if values:
        try:
            parse_brands(values)
        except ValueError as error:
            problem = str(error)
    return {
        "ok": True,
        "config_file": "config/brand-config.json",
        "exists": files.brand.exists(),
        "brands": brands if isinstance(brands, dict) else {},
        "problem": problem,
    }


def save_brand_settings(files: ConfigFiles, body: Any) -> dict[str, Any]:
    values = {CONFIG_BRANDS: body.get(CONFIG_BRANDS)} if isinstance(body, dict) else None
    try:
        brands = parse_brands(values)
    except ValueError as error:
        raise SettingsError(f"Not saved: {error}") from error

    section = {
        brand.name: {
            BRAND_MODELS: list(brand.models),
            BRAND_INSPEC_REQUIREMENTS: {
                key: values[CONFIG_BRANDS][name][BRAND_INSPEC_REQUIREMENTS][key] for key in REQUIREMENT_KEYS
            },
        }
        for name, brand in zip(values[CONFIG_BRANDS], brands.values())
    }
    write_json(files.brand, {CONFIG_BRANDS: section})

    warnings = []
    try:
        group_models = read_json(files.client).get(CONFIG_GROUP_MODELS)
        parse_group_models(group_models, brands)
    except (SettingsError, ValueError) as error:
        warnings.append(
            f"Saved, but {CONFIG_GROUP_MODELS} in config/client-config.json no longer matches: {error} "
            "Update it with client-setting.bat."
        )
    return _saved(f"Brands saved: {', '.join(brands)}.", warnings)


def read_client_settings(files: ConfigFiles) -> dict[str, Any]:
    values = read_json(files.client)
    brands, brands_problem = _load_brands(files)

    output_files = values.get(CONFIG_OUTPUT_FILES)
    output_files = output_files if isinstance(output_files, dict) else {}
    output_problem, output_paths = None, {}
    if output_files:
        try:
            output_paths = _describe_output_files(parse_output_files(output_files, files.project_root))
        except ValueError as error:
            output_problem = str(error)

    group_models = values.get(CONFIG_GROUP_MODELS)
    group_models = group_models if isinstance(group_models, dict) else {}
    group_problem = None
    try:
        parse_group_models(group_models, brands)
    except ValueError as error:
        group_problem = f"{CONFIG_GROUP_MODELS} {error}"

    servers = values.get(CONFIG_SERVER_IP_ADDRESSES)
    servers = servers if isinstance(servers, list) else []
    servers_problem = None
    try:
        parse_server_ip_addresses(servers)
    except ValueError as error:
        servers_problem = f"{CONFIG_SERVER_IP_ADDRESSES} {error}"

    return {
        "ok": True,
        "config_file": "config/client-config.json",
        "exists": files.client.exists(),
        "output_files": {key: _text(output_files.get(key)) for key in OUTPUT_FILES_KEYS},
        "output_files_status": {"problem": output_problem, "paths": output_paths},
        "group_models": group_models,
        "group_models_problem": group_problem,
        "servers": [
            {key: _text(entry.get(key)) for key in SERVER_ENTRY_KEYS} for entry in servers if isinstance(entry, dict)
        ],
        "servers_problem": servers_problem,
        "models": [
            {"brand": brand.name, "model": model} for brand in (brands or {}).values() for model in brand.models
        ],
        "brands_problem": brands_problem,
    }


def _save_client_section(files: ConfigFiles, key: str, section: Any) -> None:
    values = read_json(files.client)
    values[key] = section
    ordered = {name: values[name] for name in CLIENT_CONFIG_ORDER if name in values}
    ordered.update({name: value for name, value in values.items() if name not in ordered})
    write_json(files.client, ordered)


def _describe_output_files(output) -> dict[str, dict[str, Any]]:
    """{key: {"resolved_path", "found"}} of each OUTPUT_FILES path, for the page."""
    paths = {OUTPUT_ARCHIVE_FOLDER: output.archive_folder, **output.workbooks()}
    return {
        key: {
            "resolved_path": str(path),
            "found": path.is_dir() if key == OUTPUT_ARCHIVE_FOLDER else path.is_file(),
        }
        for key, path in paths.items()
    }


def save_output_files(files: ConfigFiles, body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise SettingsError("The output files must be sent as an object.")
    section = {key: _text(body.get(key)).strip('"').strip() for key in OUTPUT_FILES_KEYS}
    try:
        output = parse_output_files(section, files.project_root)
    except ValueError as error:
        raise SettingsError(f"Not saved: {error}") from error
    _save_client_section(files, CONFIG_OUTPUT_FILES, section)

    warnings = []
    for key, path in output.workbooks().items():
        if not path.is_file():
            warnings.append(
                f"Saved, but the {OUTPUT_WORKBOOK_LABELS[key]} workbook {path} wasn't found. Copy its "
                "template there, or check that OneDrive has synced it, before the next report."
            )
    if not output.archive_folder.is_dir():
        warnings.append(f"The archive folder {output.archive_folder} doesn't exist yet. It's created with the first archive.")
    return _saved("Output files saved.", warnings)


def save_group_models(files: ConfigFiles, body: Any) -> dict[str, Any]:
    values = body.get(CONFIG_GROUP_MODELS) if isinstance(body, dict) else None
    brands, brands_problem = _load_brands(files)
    try:
        group_models = parse_group_models(values, brands)
    except ValueError as error:
        raise SettingsError(f"Not saved: {CONFIG_GROUP_MODELS} {error}") from error
    _save_client_section(files, CONFIG_GROUP_MODELS, group_models)
    warnings = [f"Saved, but the models couldn't be checked: {brands_problem}"] if brands_problem else []
    return _saved(f"Groups saved: {len(group_models)}.", warnings)


def save_servers(files: ConfigFiles, body: Any) -> dict[str, Any]:
    values = body.get(CONFIG_SERVER_IP_ADDRESSES) if isinstance(body, dict) else None
    try:
        servers = parse_server_ip_addresses(values)
    except ValueError as error:
        raise SettingsError(f"Not saved: {CONFIG_SERVER_IP_ADDRESSES} {error}") from error
    section = [
        {
            SERVER_MACHINE_NAME: server.machine_name,
            SERVER_MACHINE_SERIAL_CODE: server.machine_serial_code,
            SERVER_IP_ADDRESS: server.ip_address,
        }
        for server in servers
    ]
    _save_client_section(files, CONFIG_SERVER_IP_ADDRESSES, section)
    warnings = [f"{server.label} has no IP address, so the client skips it." for server in servers if not server.ip_address]
    return _saved(f"Server devices saved: {len(servers)}.", warnings)


