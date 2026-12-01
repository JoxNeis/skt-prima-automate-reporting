"""Message types and fields of the client <-> server exchange. Kept identical in client and server.

One connection = one exchange:
    client -> server  {"type": "request", "token": T}
    server -> client  {"type": "response", "token": T, "status": "ok", "data": {...}}
                      or {"type": "response", "token": T, "status": "error", "message": "..."}
    client -> server  {"type": "result", "token": T, "status": "success" | "failed"}   (only after "ok")
Then both sides close. T is a UUID the client creates for each request.
"""
from uuid import UUID

TYPE_REQUEST = "request"
TYPE_RESPONSE = "response"
TYPE_RESULT = "result"

STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"


def is_valid_token(value) -> bool:
    """True if value is a UUID string."""
    if not isinstance(value, str):
        return False
    try:
        UUID(value)
    except ValueError:
        return False
    return True
