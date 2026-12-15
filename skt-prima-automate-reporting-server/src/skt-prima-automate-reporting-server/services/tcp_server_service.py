import logging
import socket
import ssl
import threading
from typing import Optional

from config import (
    RESULT_TIMEOUT_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    SEND_TIMEOUT_SECONDS,
    SERVER_ACCEPT_TIMEOUT_SECONDS,
    SERVER_BACKLOG,
    TLS_HANDSHAKE_TIMEOUT_SECONDS,
)
from services.job_service import ServerJob
from utils.dashboard import log_context
from utils.message_framing import ProtocolError, receive_message, send_message
from utils.progress import ProgressBar, byte_progress
from utils.protocol import (
    FIELD_CLIENT,
    FIELD_LAST_ID,
    STATUS_ERROR,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_SUCCESS,
    TYPE_REQUEST,
    TYPE_RESPONSE,
    TYPE_RESULT,
    is_valid_token,
)
from utils.terminal import LOG_SUCCESS, clean

log = logging.getLogger(__name__)

JOB_ERROR_MESSAGE = "The server could not complete the job"

STEP_HANDSHAKE = "TLS handshake"
STEP_REQUEST = "Waiting for request"
STEP_CREATE = "Creating report"
STEP_SEND = "Sending report"
STEP_WAIT_RESULT = "Waiting for client result"
STEP_SAVE_RESULT = "Saving result"
SESSION_STEPS = [STEP_HANDSHAKE, STEP_REQUEST, STEP_CREATE, STEP_SEND, STEP_WAIT_RESULT, STEP_SAVE_RESULT]


def _shown_field(message: dict, name: str) -> str:
    value = message.get(name)
    return clean(value).strip()[:40] if isinstance(value, str) else ""


class TcpServer:
    def __init__(self, host: str, port: int, tls_context: ssl.SSLContext, job: ServerJob) -> None:
        self.host = host
        self.port = port
        self._tls_context = tls_context
        self._job = job
        self._stop_requested = threading.Event()
        self._listening_socket: Optional[socket.socket] = None
        self.listening = False
        self.connected_client: Optional[str] = None

    def start(self) -> None:
        self._listening_socket = socket.create_server((self.host, self.port), backlog=SERVER_BACKLOG)
        self._listening_socket.settimeout(SERVER_ACCEPT_TIMEOUT_SECONDS)
        self.port = self._listening_socket.getsockname()[1]
        self.listening = True
        log.info("SERVER_LISTENING: %s:%s", self.host, self.port, extra=LOG_SUCCESS)

    def serve_forever(self) -> None:
        while not self._stop_requested.is_set():
            try:
                plain_socket, address = self._listening_socket.accept()
            except TimeoutError:
                continue
            except OSError as error:
                if self._stop_requested.is_set():
                    break
                log.error("SERVER_ACCEPT_ERROR: %r", error)
                continue
            self._serve_client(plain_socket, f"{address[0]}:{address[1]}")
        log.info("SERVER_STOPPED")

    def stop(self) -> None:
        self._stop_requested.set()
        self.listening = False
        if self._listening_socket is not None:
            self._listening_socket.close()

    def _serve_client(self, plain_socket: socket.socket, address: str) -> None:
        bar = ProgressBar(f"Client {address}", SESSION_STEPS)
        bar.__enter__()
        ok, outcome = False, "disconnected"
        self.connected_client = address
        log_context(device=address.rsplit(":", 1)[0], last_id="")
        try:
            bar.start(STEP_HANDSHAKE)
            plain_socket.settimeout(TLS_HANDSHAKE_TIMEOUT_SECONDS)
            with self._tls_context.wrap_socket(plain_socket, server_side=True) as tls_socket:
                log.info("CLIENT_CONNECTED: %s using %s", address, tls_socket.version(), extra=LOG_SUCCESS)
                ok, outcome = self._exchange(tls_socket, address, bar)
        except (OSError, ssl.SSLError, ProtocolError) as error:
            log.warning("CLIENT_ERROR: %s %r", address, error)
            outcome = f"error: {type(error).__name__}"
        except Exception:
            log.exception("CLIENT_UNEXPECTED_ERROR: %s", address)
            outcome = "unexpected error (see the log)"
        finally:
            plain_socket.close()
            bar.close(ok=ok, message=outcome)
            log.info("CLIENT_DISCONNECTED: %s", address)
            self.connected_client = None
            log_context(device="", last_id="")
        log.info("WAITING: for the next client on %s:%s", self.host, self.port)

    def _exchange(self, tls_socket: ssl.SSLSocket, address: str, bar) -> tuple:
        bar.start(STEP_REQUEST, tls_socket.version())
        tls_socket.settimeout(REQUEST_TIMEOUT_SECONDS)
        request = receive_message(tls_socket)
        token = request.get("token")
        if request.get("type") != TYPE_REQUEST or not is_valid_token(token):
            raise ProtocolError(f"Expected a request with a UUID token, got {request!r}"[:300])
        name = _shown_field(request, FIELD_CLIENT)
        if name:
            self.connected_client = f"{name} ({address})"
        log_context(device=name or None, last_id=_shown_field(request, FIELD_LAST_ID))
        log.info("REQUEST_RECEIVED: %s token=%s", address, token)

        bar.start(STEP_CREATE)
        try:
            data = self._job.run(token, address, bar)
        except Exception:
            log.exception("JOB_RUN_ERROR: token=%s", token)
            bar.start(STEP_SEND, "error response")
            self._send(tls_socket, {"type": TYPE_RESPONSE, "token": token,
                                    "status": STATUS_ERROR, "message": JOB_ERROR_MESSAGE})
            return False, "the report couldn't be created (see the log)"

        bar.start(STEP_SEND)
        self._send(tls_socket, {"type": TYPE_RESPONSE, "token": token, "status": STATUS_OK, "data": data},
                   byte_progress(bar, "sent"))
        log.info("RESPONSE_SENT: %s token=%s", address, token)

        bar.start(STEP_WAIT_RESULT, "the client is archiving and appending")
        status, reason = self._receive_result(tls_socket, token)
        bar.start(STEP_SAVE_RESULT, status)
        if status == STATUS_SUCCESS:
            self._job.on_success(token, data)
        else:
            self._job.on_failed(token, data, reason)
        samples = (data.get("report") or {}).get("sample_count") if isinstance(data, dict) else None
        count = f", {samples} samples" if samples is not None else ""
        return status == STATUS_SUCCESS, (f"client succeeded{count}" if status == STATUS_SUCCESS
                                          else f"client failed ({reason}){count}: will be sent again")

    def _receive_result(self, tls_socket: ssl.SSLSocket, token: str) -> tuple:
        tls_socket.settimeout(RESULT_TIMEOUT_SECONDS)
        try:
            result = receive_message(tls_socket)
        except (OSError, ConnectionError) as error:
            log.warning("RESULT_NOT_RECEIVED: token=%s %r", token, error)
            return STATUS_FAILED, "no_result"
        except ProtocolError as error:
            log.warning("RESULT_INVALID: token=%s %r", token, error)
            return STATUS_FAILED, "invalid_result"

        status = result.get("status")
        if result.get("type") != TYPE_RESULT or result.get("token") != token \
                or status not in (STATUS_SUCCESS, STATUS_FAILED):
            log.warning("RESULT_INVALID: token=%s got %r", token, result)
            return STATUS_FAILED, "invalid_result"
        log_context(last_id=_shown_field(result, FIELD_LAST_ID) or None)
        log.info("RESULT_RECEIVED: token=%s status=%s", token, status)
        return status, status

    def _send(self, tls_socket: ssl.SSLSocket, message: dict, on_progress=None) -> None:
        tls_socket.settimeout(SEND_TIMEOUT_SECONDS)
        send_message(tls_socket, message, on_progress)
