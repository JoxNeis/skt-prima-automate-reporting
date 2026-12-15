from uuid import UUID

TYPE_REQUEST = "request"
TYPE_RESPONSE = "response"
TYPE_RESULT = "result"

STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"

FIELD_CLIENT = "client"
FIELD_LAST_ID = "last_id"


def is_valid_token(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        UUID(value)
    except ValueError:
        return False
    return True
