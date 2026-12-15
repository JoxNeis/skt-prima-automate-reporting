import logging
import socket
import ssl
from typing import Callable, Optional
from uuid import uuid4

from config import (
    CONNECT_TIMEOUT_SECONDS,
    RESPONSE_TIMEOUT_SECONDS,
    SEND_TIMEOUT_SECONDS,
    SERVER_DEFAULT_PORT,
    TLS_SERVER_NAME,
)
from models.Device import Device
from services.address_service import resolve_ip_address
from utils.errors import ConfigurationError
from utils.message_framing import ProtocolError, receive_message, send_message
from utils.progress import NULL_PROGRESS, byte_progress
from utils.protocol import (
    STATUS_FAILED,
    STATUS_OK,
    STATUS_SUCCESS,
    TYPE_REQUEST,
    TYPE_RESPONSE,
    TYPE_RESULT,
)
from utils.terminal import LOG_SUCCESS

log = logging.getLogger(__name__)

Processor = Callable[[dict], Optional[bool]]


class ServerJobError(Exception):
    pass


def create_client_context(certificate_pem: str) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.load_verify_locations(cadata=certificate_pem)
    return context


STEP_CONNECT = "Connecting"
STEP_REQUEST = "Requesting report"
STEP_RECEIVE = "Receiving report"
STEP_SEND_RESULT = "Sending result"


def request_job(host: str, port: int, process: Processor, tls_context: ssl.SSLContext,
                bind_ip: Optional[str] = None, progress=NULL_PROGRESS,
                client_info: Callable[[], dict] = dict) -> bool:
    token = str(uuid4())
    progress.start(STEP_CONNECT, f"{host}:{port}")
    source_address = _source_address(bind_ip)
    with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_SECONDS,
                                  source_address=source_address) as plain_socket:
        with tls_context.wrap_socket(plain_socket, server_hostname=TLS_SERVER_NAME) as tls_socket:
            log.info("SERVER_CONNECTED: %s:%s using %s", host, port, tls_socket.version(), extra=LOG_SUCCESS)

            progress.start(STEP_REQUEST, "waiting for the server to read its database")
            tls_socket.settimeout(SEND_TIMEOUT_SECONDS)
            send_message(tls_socket, {**client_info(), "type": TYPE_REQUEST, "token": token})
            log.info("REQUEST_SENT: token=%s", token)

            tls_socket.settimeout(RESPONSE_TIMEOUT_SECONDS)
            response = receive_message(tls_socket, on_progress=_receiving(progress))
            if response.get("type") != TYPE_RESPONSE or response.get("token") != token:
                raise ProtocolError(f"Unexpected response for token {token}")
            if response.get("status") != STATUS_OK:
                raise ServerJobError(response.get("message") or "The server could not complete the job")
            log.info("RESPONSE_RECEIVED: token=%s", token)

            success = _run_processor(process, response.get("data") or {}, token)

            progress.start(STEP_SEND_RESULT, "success" if success else "failed")
            tls_socket.settimeout(SEND_TIMEOUT_SECONDS)
            send_message(tls_socket, {
                **client_info(),
                "type": TYPE_RESULT,
                "token": token,
                "status": STATUS_SUCCESS if success else STATUS_FAILED,
            })
            log.info("RESULT_SENT: token=%s success=%s", token, success)
            return success


def _source_address(bind_ip: Optional[str]) -> Optional[tuple]:
    if not bind_ip:
        return None
    try:
        with socket.socket() as probe:
            probe.bind((bind_ip, 0))
    except OSError as error:
        raise ConfigurationError(
            f"client_bind_ip is {bind_ip}, but that IP can't be used on this PC: {error}. It may have changed: "
            "run ipconfig, find this PC's Ethernet IPv4 address and update client_bind_ip (or empty it)."
        ) from error
    return bind_ip, 0


def _receiving(progress):
    show = byte_progress(progress, "received")
    state = {"started": False}

    def update(done: int, total: int) -> None:
        if not state["started"]:
            state["started"] = True
            progress.start(STEP_RECEIVE)
        show(done, total)
    return update


def request_job_from_device(device: Device, process: Processor, tls_context: Optional[ssl.SSLContext] = None,
                            bind_ip: Optional[str] = None, progress=NULL_PROGRESS,
                            client_info: Callable[[], dict] = dict) -> bool:
    label = device.name or device.serial_code or device.id
    missing = [] if device.mac_address else ["MAC address"]
    if tls_context is None and not device.certificate:
        missing.append("TLS certificate")
    if missing:
        raise ConfigurationError(
            f"Device {label!r} has no {' and no '.join(missing)}. Download the device file from its server's "
            "settings page and import it on the client's settings page."
        )
    if tls_context is None:
        tls_context = create_client_context(device.certificate)
    _source_address(bind_ip)
    device.ip_address = resolve_ip_address(device, bind_ip, progress)
    return request_job(device.ip_address, device.port or SERVER_DEFAULT_PORT, process, tls_context, bind_ip,
                       progress, client_info)


def _run_processor(process: Processor, data: dict, token: str) -> bool:
    try:
        return process(data) is not False
    except Exception:
        log.exception("PROCESS_FAILED: token=%s", token)
        return False
