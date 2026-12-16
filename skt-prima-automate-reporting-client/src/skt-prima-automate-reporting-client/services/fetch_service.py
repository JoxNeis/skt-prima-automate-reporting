import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from config import CONFIG_CLIENT_BIND_IP, SERVER_DEFAULT_PORT
from dao.configuration_dao import get_configuration
from dao.device_dao import get_last_response_id, list_devices
from dao.log_dao import insert_log
from models.Device import Device
from services.address_service import STEP_RESOLVE
from services.processing_service import PROCESS_STEPS, ProcessResult, process_report
from services.tcp_client_service import (
    STEP_CONNECT,
    STEP_RECEIVE,
    STEP_REQUEST,
    STEP_SEND_RESULT,
    ServerJobError,
    request_job_from_device,
)
from utils.dashboard import log_context
from utils.errors import ConfigurationError, DeviceNotFoundError, PostAppendError, ReportError
from utils.message_framing import ProtocolError
from utils.progress import ProgressBar
from utils.protocol import FIELD_CLIENT, FIELD_LAST_ID
from utils.terminal import LOG_SUCCESS
from utils.validation_utils import normalize_mac_address

log = logging.getLogger(__name__)

DEVICE_STEPS = [STEP_RESOLVE, STEP_CONNECT, STEP_REQUEST, STEP_RECEIVE, *PROCESS_STEPS, STEP_SEND_RESULT]

DEVICE_WAITING = "waiting"
DEVICE_CONNECTING = "connecting"
DEVICE_CONNECTED = "connected"
DEVICE_DELIVERED = "delivered"
DEVICE_FAILED = "failed"
StatusCallback = Callable[[Device, str, str], None]


def _ignore_status(device: Device, status: str, detail: str) -> None:
    pass


@dataclass
class DeviceOutcome:
    device: Device
    success: bool
    message: str


def choose_devices(connection: sqlite3.Connection, wanted: Optional[Sequence[str]] = None) -> list:
    devices = list_devices(connection)
    if not devices:
        raise ConfigurationError("There are no devices. Import a device file on the settings page.")
    if not wanted:
        return devices
    chosen = set()
    for text in wanted:
        key = text.strip().casefold()
        mac_address = normalize_mac_address(text)
        for device in devices:
            if key in (str(device.id), device.name.casefold(), device.serial_code.casefold()) \
                    or (mac_address is not None and mac_address == device.mac_address):
                chosen.add(device.id)
                break
        else:
            raise ConfigurationError(f"No device has the id, name, serial code or MAC address {text!r}.")
    return [device for device in devices if device.id in chosen]


def _last_response_id(connection: sqlite3.Connection, device: Device) -> str:
    if device.id is None:
        return device.last_response_id or ""
    try:
        return get_last_response_id(connection, device.id) or ""
    except sqlite3.Error:
        return device.last_response_id or ""


def fetch_device(connection: sqlite3.Connection, device: Device, position: str = "",
                 on_status: StatusCallback = _ignore_status) -> DeviceOutcome:
    state: dict = {}

    def process(data: dict) -> bool:
        try:
            state["result"] = process_report(connection, device, data, progress=bar)
            log_context(last_id=_last_response_id(connection, device))
            return True
        except PostAppendError as error:
            log.error("PARTIALLY_DELIVERED: %s", error)
            state["error"] = f"partially delivered: {error}"
            return True
        except ReportError as error:
            log.error("REPORT_FAILED: %s", error)
            state["error"] = str(error)
            return False

    def show_step(step: str) -> None:
        if step == STEP_RESOLVE:
            on_status(device, DEVICE_CONNECTING, f"finding MAC {device.mac_address}")
            return
        address = f"{device.ip_address}:{device.port or SERVER_DEFAULT_PORT}"
        if step == STEP_CONNECT:
            on_status(device, DEVICE_CONNECTING, address)
        else:
            on_status(device, DEVICE_CONNECTED, f"{address}  {step}")

    def client_info() -> dict:
        return {FIELD_CLIENT: os.environ.get("COMPUTERNAME", ""), FIELD_LAST_ID: _last_response_id(connection, device)}

    label = device.name or device.serial_code or str(device.id)
    log_context(device=label, last_id=_last_response_id(connection, device))
    bar = ProgressBar(f"{position} {label}".strip(), DEVICE_STEPS, on_step=show_step)
    bar.__enter__()
    try:
        success = request_job_from_device(device, process, progress=bar, client_info=client_info,
                                          bind_ip=get_configuration(connection, CONFIG_CLIENT_BIND_IP))
    except (ConfigurationError, DeviceNotFoundError) as error:
        success, state["error"] = False, str(error)
    except ServerJobError as error:
        success, state["error"] = False, f"the server could not create the report: {error}"
    except (OSError, ProtocolError) as error:
        success = False
        state["error"] = f"connection to {device.ip_address}:{device.port or SERVER_DEFAULT_PORT} failed: {error}"
    except BaseException as error:
        bar.close(ok=False, message=f"stopped: {type(error).__name__}")
        raise

    result: Optional[ProcessResult] = state.get("result")
    if "error" in state:
        message = state["error"]
    elif result is not None:
        message = (
            f"{result.record_count} rows, {result.anomaly_count} anomalies, "
            f"{len(result.archive_paths)} archives, last ID {result.last_response_id or '-'}"
        )
    else:
        message = "the processing step did not run"
    try:
        insert_log(connection, device.id, device.ip_address, device.serial_code,
                   f"{'SUCCESS' if success else 'FAILED'}: {message}")
    except sqlite3.Error as error:
        log.warning("The log row couldn't be saved: %s", error)
    delivered = success and "error" not in state
    bar.close(ok=delivered, message=("delivered: " if delivered else "FAILED: ") + message[:120])
    on_status(device, DEVICE_DELIVERED if delivered else DEVICE_FAILED, message)
    log.log(logging.INFO if delivered else logging.ERROR, "DEVICE_DONE: %s success=%s %s", label, success, message,
            extra=LOG_SUCCESS)
    return DeviceOutcome(device, delivered, message)


def fetch_all(connection: sqlite3.Connection, wanted: Optional[Sequence[str]] = None,
              on_status: StatusCallback = _ignore_status) -> list:
    devices = choose_devices(connection, wanted)
    for device in devices:
        on_status(device, DEVICE_WAITING, "")
    return [fetch_device(connection, device, f"[{number}/{len(devices)}]", on_status)
            for number, device in enumerate(devices, start=1)]
