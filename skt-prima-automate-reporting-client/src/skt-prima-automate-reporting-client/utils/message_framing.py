import json
import socket
from datetime import date, datetime
from decimal import Decimal
from typing import Callable, Optional
from uuid import UUID

LENGTH_PREFIX_BYTES = 4
MAX_MESSAGE_BYTES = 16 * 1024 * 1024
CHUNK_BYTES = 64 * 1024

Progress = Callable[[int, int], None]


class ProtocolError(Exception):
    pass


def send_message(sock: socket.socket, message: dict, on_progress: Optional[Progress] = None) -> None:
    payload = json.dumps(message, default=_json_default).encode("utf-8")
    if len(payload) > MAX_MESSAGE_BYTES:
        raise ProtocolError(f"Message of {len(payload)} bytes is over the {MAX_MESSAGE_BYTES} byte limit")
    data = len(payload).to_bytes(LENGTH_PREFIX_BYTES, "big") + payload
    if on_progress is None:
        sock.sendall(data)
        return
    view = memoryview(data)
    for offset in range(0, len(data), CHUNK_BYTES):
        sock.sendall(view[offset:offset + CHUNK_BYTES])
        on_progress(min(offset + CHUNK_BYTES, len(data)), len(data))


def receive_message(sock: socket.socket, on_progress: Optional[Progress] = None) -> dict:
    size = int.from_bytes(_receive_exactly(sock, LENGTH_PREFIX_BYTES), "big")
    if size > MAX_MESSAGE_BYTES:
        raise ProtocolError(f"Message of {size} bytes is over the {MAX_MESSAGE_BYTES} byte limit")
    try:
        message = json.loads(_receive_exactly(sock, size, on_progress).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProtocolError(f"Message is not valid JSON: {error}") from error
    if not isinstance(message, dict):
        raise ProtocolError("Message is not a JSON object")
    return message


def _receive_exactly(sock: socket.socket, size: int, on_progress: Optional[Progress] = None) -> bytes:
    buffer = bytearray()
    while len(buffer) < size:
        chunk = sock.recv(min(size - len(buffer), CHUNK_BYTES))
        if not chunk:
            raise ConnectionError("Connection closed before a complete message arrived")
        buffer.extend(chunk)
        if on_progress is not None:
            on_progress(len(buffer), size)
    return bytes(buffer)


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"{type(value).__name__} is not JSON serializable")
