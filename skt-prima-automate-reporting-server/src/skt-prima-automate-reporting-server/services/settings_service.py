"""Reads the server's settings: the configurations table, and the MySQL connection from the
environment / the .env file."""
import socket
import sqlite3
from dataclasses import dataclass, field
from typing import Optional

from config import (
    CONFIG_BAGIAN,
    CONFIG_BUILDING,
    CONFIG_DEVICE_NAME,
    CONFIG_IP_ADDRESS,
    CONFIG_LISTEN_HOST,
    CONFIG_LISTEN_PORT,
    CONFIG_PLANT,
    CONFIG_REPORT_END_COLUMN,
    CONFIG_REPORT_VIEW,
    CONFIG_SERIAL_CODE,
    CONFIG_UNIT,
    ENV_FILE,
    ENV_MYSQL_DATABASE,
    ENV_MYSQL_HOST,
    ENV_MYSQL_PASSWORD,
    ENV_MYSQL_PORT,
    ENV_MYSQL_USER,
    MYSQL_DEFAULT_PORT,
    SERVER_HOST,
    SERVER_PORT,
)
from dao.configuration_dao import get_configuration
from models.DeviceIdentity import DeviceIdentity
from utils.env_utils import load_env


class SettingsValueError(Exception):
    """A configuration value is invalid. The message names it."""


def _int(connection: sqlite3.Connection, name: str, default: int) -> int:
    value = get_configuration(connection, name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as error:
        raise SettingsValueError(f"{name} must be a whole number, not {value!r}.") from error


def listen_address(connection: sqlite3.Connection) -> tuple:
    """(host, port) the TCP server listens on."""
    return get_configuration(connection, CONFIG_LISTEN_HOST) or SERVER_HOST, _int(connection, CONFIG_LISTEN_PORT, SERVER_PORT)


def detect_ip_address() -> Optional[str]:
    """This PC's LAN IP (the interface used to reach other networks); None if unknown.

    A UDP "connect" sends nothing; it only makes the OS pick the outgoing interface.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return None


def load_identity(connection: sqlite3.Connection) -> DeviceIdentity:
    """This device's identity; ip_address detected when not configured."""
    try:
        return DeviceIdentity(
            name=get_configuration(connection, CONFIG_DEVICE_NAME),
            serial_code=get_configuration(connection, CONFIG_SERIAL_CODE),
            plant=get_configuration(connection, CONFIG_PLANT),
            building=get_configuration(connection, CONFIG_BUILDING),
            unit=get_configuration(connection, CONFIG_UNIT),
            bagian=get_configuration(connection, CONFIG_BAGIAN),
            ip_address=get_configuration(connection, CONFIG_IP_ADDRESS) or detect_ip_address(),
            port=listen_address(connection)[1],
        )
    except ValueError as error:
        raise SettingsValueError(f"Invalid device setting: {error}") from error


@dataclass(frozen=True)
class MySqlSettings:
    """MySQL connection + the view to read. repr=False keeps the password out of logs."""

    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)
    view: str = "summary_report"
    end_column: str = "End"


def load_mysql_settings(connection: sqlite3.Connection) -> MySqlSettings:
    """Connection from the environment / .env, view from the configurations table.

    Raises SettingsValueError if a required MySQL variable is empty.
    """
    env = load_env(ENV_FILE, (ENV_MYSQL_HOST, ENV_MYSQL_PORT, ENV_MYSQL_DATABASE, ENV_MYSQL_USER,
                              ENV_MYSQL_PASSWORD))
    missing = [name for name in (ENV_MYSQL_HOST, ENV_MYSQL_DATABASE, ENV_MYSQL_USER) if env[name] is None]
    if missing:
        raise SettingsValueError(f"Set {', '.join(missing)} in {ENV_FILE} (see .env.example).")
    port = env[ENV_MYSQL_PORT]
    try:
        port = int(port) if port is not None else MYSQL_DEFAULT_PORT
    except ValueError as error:
        raise SettingsValueError(f"{ENV_MYSQL_PORT} must be a whole number, not {port!r}.") from error
    return MySqlSettings(
        host=env[ENV_MYSQL_HOST],
        port=port,
        database=env[ENV_MYSQL_DATABASE],
        user=env[ENV_MYSQL_USER],
        password=env[ENV_MYSQL_PASSWORD] or "",
        view=get_configuration(connection, CONFIG_REPORT_VIEW) or "summary_report",
        end_column=get_configuration(connection, CONFIG_REPORT_END_COLUMN) or "End",
    )
