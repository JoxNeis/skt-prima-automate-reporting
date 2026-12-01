"""Asks each device for its report, one after the other, and processes it.

For every device: connect (TLS 1.3) -> the server sends the samples after its last success ->
process_report() -> reply success/failed. A failed device doesn't stop the others.
"""
import logging
import sqlite3
from dataclasses import dataclass
from typing import Optional

from config import CONFIG_CLIENT_BIND_IP
from dao.configuration_dao import get_configuration
from dao.device_dao import list_devices
from dao.log_dao import insert_log
from models.Device import Device
from services.processing_service import PROCESS_STEPS, ProcessResult, process_report
from services.tcp_client_service import (
    STEP_CONNECT,
    STEP_RECEIVE,
    STEP_REQUEST,
    STEP_SEND_RESULT,
    ServerJobError,
    request_job_from_device,
)
from utils.errors import ConfigurationError, PostAppendError, ReportError
from utils.message_framing import ProtocolError
from utils.progress import ProgressBar

log = logging.getLogger(__name__)

# Every step of one device, in order (the bar of each device).
DEVICE_STEPS = [STEP_CONNECT, STEP_REQUEST, STEP_RECEIVE, *PROCESS_STEPS, STEP_SEND_RESULT]


@dataclass
class DeviceOutcome:
    device: Device
    success: bool
    message: str


def choose_devices(connection: sqlite3.Connection, wanted: Optional[str] = None) -> list:
    """All devices, or the one whose id, name, serial code or IP is `wanted`."""
    devices = list_devices(connection)
    if not devices:
        raise ConfigurationError("There are no devices. Import a device file on the settings page.")
    if wanted is None:
        return devices
    key = wanted.strip().casefold()
    for device in devices:
        if key in (str(device.id), device.name.casefold(), device.serial_code.casefold(),
                   (device.ip_address or "").casefold()):
            return [device]
    raise ConfigurationError(f"No device has the id, name, serial code or IP {wanted!r}.")


def fetch_device(connection: sqlite3.Connection, device: Device, position: str = "") -> DeviceOutcome:
    """Fetch and process one device's report. Never raises for report/connection problems."""
    state: dict = {}

    def process(data: dict) -> bool:
        try:
            state["result"] = process_report(connection, device, data, progress=bar)
            return True
        except PostAppendError as error:
            # Rows are already in a workbook: tell the server "success" so they aren't sent again.
            log.error("PARTIALLY_DELIVERED: %s", error)
            state["error"] = f"partially delivered: {error}"
            return True
        except ReportError as error:
            log.error("REPORT_FAILED: %s", error)
            state["error"] = str(error)
            return False

    label = device.name or device.serial_code or str(device.id)
    bar = ProgressBar(f"{position} {label}".strip(), DEVICE_STEPS)
    bar.__enter__()
    try:
        success = request_job_from_device(device, process, progress=bar,
                                          bind_ip=get_configuration(connection, CONFIG_CLIENT_BIND_IP))
    except ConfigurationError as error:
        success, state["error"] = False, str(error)
    except ServerJobError as error:
        success, state["error"] = False, f"the server could not create the report: {error}"
    except (OSError, ProtocolError) as error:
        success, state["error"] = False, f"connection to {device.ip_address}:{device.port} failed: {error}"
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
    log.info("DEVICE_DONE: %s success=%s %s", label, success, message)
    return DeviceOutcome(device, delivered, message)


def fetch_all(connection: sqlite3.Connection, wanted: Optional[str] = None) -> list:
    """fetch_device() for each chosen device, in id order."""
    devices = choose_devices(connection, wanted)
    return [fetch_device(connection, device, f"[{number}/{len(devices)}]")
            for number, device in enumerate(devices, start=1)]
