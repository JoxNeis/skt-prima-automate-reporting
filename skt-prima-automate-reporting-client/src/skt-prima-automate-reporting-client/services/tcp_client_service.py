"""TLS 1.3 TCP client: one request -> response -> process -> result exchange per call.

Exchange (see utils/protocol.py):
    send request(token) -> receive response(token, data) -> process(data)
    -> send result(token, success|failed)
Each device's server has its own self-signed certificate (devices.certificate, imported from
the device file); the client trusts only that certificate for that device.
"""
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

log = logging.getLogger(__name__)

# Return False or raise to report "failed"; return anything else (incl. None) for "success".
Processor = Callable[[dict], Optional[bool]]


class ServerJobError(Exception):
    """The server answered, but could not do the job. Nothing was processed."""


def create_client_context(certificate_pem: str) -> ssl.SSLContext:
    """Client context: TLS 1.3 only, trusts only the given server certificate."""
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
                bind_ip: Optional[str] = None, progress=NULL_PROGRESS) -> bool:
    """Ask the server at host:port to do its job, process the data, and report the result.

    Returns True if `process` succeeded (and the server was told), False if it failed.
    Raises ServerJobError if the server couldn't do the job; OSError/ssl.SSLError/ProtocolError
    on connection or protocol problems (the server then treats the job as failed).
    """
    token = str(uuid4())
    progress.start(STEP_CONNECT, f"{host}:{port}")
    source_address = _source_address(bind_ip)
    with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_SECONDS,
                                  source_address=source_address) as plain_socket:
        # The certificate names TLS_SERVER_NAME, not an IP, so it survives IP changes.
        with tls_context.wrap_socket(plain_socket, server_hostname=TLS_SERVER_NAME) as tls_socket:
            log.info("SERVER_CONNECTED: %s:%s using %s", host, port, tls_socket.version())

            progress.start(STEP_REQUEST, "waiting for the server to read its database")
            tls_socket.settimeout(SEND_TIMEOUT_SECONDS)
            send_message(tls_socket, {"type": TYPE_REQUEST, "token": token})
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
                "type": TYPE_RESULT,
                "token": token,
                "status": STATUS_SUCCESS if success else STATUS_FAILED,
            })
            log.info("RESULT_SENT: token=%s success=%s", token, success)
            return success


def _source_address(bind_ip: Optional[str]) -> Optional[tuple]:
    """(bind_ip, 0) to connect from that local IP (e.g. the Ethernet cable), or None to let Windows choose."""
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
    """Byte progress that switches the bar to STEP_RECEIVE on the first bytes of the report."""
    show = byte_progress(progress, "received")
    state = {"started": False}

    def update(done: int, total: int) -> None:
        if not state["started"]:
            state["started"] = True
            progress.start(STEP_RECEIVE)
        show(done, total)
    return update


def request_job_from_device(device: Device, process: Processor, tls_context: Optional[ssl.SSLContext] = None,
                            bind_ip: Optional[str] = None, progress=NULL_PROGRESS) -> bool:
    """request_job() against device.ip_address:device.port, trusting device.certificate."""
    label = device.name or device.serial_code or device.id
    if not device.ip_address:
        raise ConfigurationError(f"Device {label!r} has no IP address. Set it on the settings page.")
    if tls_context is None:
        if not device.certificate:
            raise ConfigurationError(
                f"Device {label!r} has no TLS certificate. Download the device file from its server's "
                "settings page and import it on the client's settings page."
            )
        tls_context = create_client_context(device.certificate)
    return request_job(device.ip_address, device.port or SERVER_DEFAULT_PORT, process, tls_context, bind_ip, progress)


def _run_processor(process: Processor, data: dict, token: str) -> bool:
    try:
        return process(data) is not False
    except Exception:
        log.exception("PROCESS_FAILED: token=%s", token)
        return False
