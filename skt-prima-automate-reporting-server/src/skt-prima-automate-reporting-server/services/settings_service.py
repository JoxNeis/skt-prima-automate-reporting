import logging
import socket
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from config import (
    CONFIG_BAGIAN,
    CONFIG_BUILDING,
    CONFIG_DEVICE_NAME,
    CONFIG_LAST_DATA_DATE,
    CONFIG_LISTEN_HOST,
    CONFIG_LISTEN_PORT,
    CONFIG_MAC_ADDRESS,
    CONFIG_PLANT,
    CONFIG_REPORT_END_COLUMN,
    CONFIG_REPORT_VIEW,
    CONFIG_SERIAL_CODE,
    CONFIG_UNIT,
    DATA_DATE_FORMAT_EXAMPLE,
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
from dao.configuration_dao import get_configuration, set_configuration
from models.DeviceIdentity import DeviceIdentity
from utils.env_utils import load_env
from utils.network_utils import local_addresses, own_mac_address
from utils.terminal import LOG_SUCCESS
from utils.validation_utils import normalize_mac_address

log = logging.getLogger(__name__)


class SettingsValueError(Exception):
    pass


def _int(connection: sqlite3.Connection, name: str, default: int) -> int:
    value = get_configuration(connection, name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as error:
        raise SettingsValueError(f"{name} must be a whole number, not {value!r}.") from error


def parse_data_date(value: Optional[str]) -> Optional[datetime]:
    """Reads last_data_date: the report end column's value of the newest sample delivered (MySQL local time)."""
    if value is None or not str(value).strip():
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip())
    except ValueError as error:
        raise SettingsValueError(
            f"{CONFIG_LAST_DATA_DATE} must be a date and time such as {DATA_DATE_FORMAT_EXAMPLE}, not {value!r}."
        ) from error
    if parsed.tzinfo is not None:
        raise SettingsValueError(f"{CONFIG_LAST_DATA_DATE} is MySQL's local time: leave out the time zone.")
    return parsed


def format_data_date(value: datetime) -> str:
    return value.isoformat(sep=" ")


def load_last_data_date(connection: sqlite3.Connection) -> Optional[datetime]:
    return parse_data_date(get_configuration(connection, CONFIG_LAST_DATA_DATE))


def save_last_data_date(connection: sqlite3.Connection, value: datetime) -> None:
    set_configuration(connection, CONFIG_LAST_DATA_DATE, format_data_date(value))


def listen_address(connection: sqlite3.Connection) -> tuple:
    return get_configuration(connection, CONFIG_LISTEN_HOST) or SERVER_HOST, _int(connection, CONFIG_LISTEN_PORT, SERVER_PORT)


def detect_ip_address() -> Optional[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return None


def detect_mac_address(listen_host: str) -> Optional[str]:
    addresses = {address.ip for address in local_addresses()}
    return own_mac_address(listen_host if listen_host in addresses else detect_ip_address())


def current_ip_address(mac_address: Optional[str]) -> Optional[str]:
    if not mac_address:
        return None
    return next((address.ip for address in local_addresses() if own_mac_address(address.ip) == mac_address), None)


def prepare_mac_address(connection: sqlite3.Connection) -> None:
    configured = get_configuration(connection, CONFIG_MAC_ADDRESS)
    if configured is None:
        mac_address = detect_mac_address(get_configuration(connection, CONFIG_LISTEN_HOST) or SERVER_HOST)
        if mac_address is None:
            log.warning("MAC_ADDRESS_NOT_DETECTED: no network is connected. Connect this PC and start again, or set "
                        "%s on the settings page.", CONFIG_MAC_ADDRESS)
            return
        set_configuration(connection, CONFIG_MAC_ADDRESS, mac_address)
        log.info("MAC_ADDRESS_SAVED: clients find this device by %s", mac_address, extra=LOG_SUCCESS)
    elif current_ip_address(normalize_mac_address(configured)) is None:
        log.warning("MAC_ADDRESS_NOT_CONNECTED: clients find this device by %s, but no connected network adapter of "
                    "this PC has it. Check %s on the settings page.", configured, CONFIG_MAC_ADDRESS)


def load_identity(connection: sqlite3.Connection) -> DeviceIdentity:
    host, port = listen_address(connection)
    try:
        return DeviceIdentity(
            name=get_configuration(connection, CONFIG_DEVICE_NAME),
            serial_code=get_configuration(connection, CONFIG_SERIAL_CODE),
            plant=get_configuration(connection, CONFIG_PLANT),
            building=get_configuration(connection, CONFIG_BUILDING),
            unit=get_configuration(connection, CONFIG_UNIT),
            bagian=get_configuration(connection, CONFIG_BAGIAN),
            mac_address=get_configuration(connection, CONFIG_MAC_ADDRESS) or detect_mac_address(host),
            port=port,
        )
    except ValueError as error:
        raise SettingsValueError(f"Invalid device setting: {error}") from error


@dataclass(frozen=True)
class MySqlSettings:
    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)
    view: str = "summary_report"
    end_column: str = "End"


def load_mysql_settings(connection: sqlite3.Connection) -> MySqlSettings:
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
