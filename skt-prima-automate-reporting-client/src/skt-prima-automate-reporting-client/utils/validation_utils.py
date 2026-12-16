import ipaddress
import re
from datetime import date, datetime
from typing import Optional
from uuid import UUID


def is_valid_id(value) -> bool:
    return value is None or is_valid_count(value)


def is_valid_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_valid_number(value) -> bool:
    if isinstance(value, bool):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def is_valid_non_negative_number(value) -> bool:
    return is_valid_number(value) and float(value) >= 0


def is_valid_port(value, allow_none: bool = True) -> bool:
    if value is None:
        return allow_none
    return is_valid_count(value) and 1 <= value <= 65535


def is_valid_date(value, allow_none: bool = True) -> bool:
    if value is None:
        return allow_none
    return isinstance(value, date) and not isinstance(value, datetime)


def is_valid_datetime(value, allow_none: bool = True) -> bool:
    if value is None:
        return allow_none
    return isinstance(value, datetime)


def is_ordered(start, end) -> bool:
    return not (start and end and start > end)


def is_instance(value, cls, allow_none: bool = False) -> bool:
    if value is None:
        return allow_none
    return isinstance(value, cls)


def is_valid_list_of(values, cls) -> bool:
    return isinstance(values, (list, tuple)) and all(isinstance(value, cls) for value in values)


def is_valid_readings(values, count: int) -> bool:
    return (
        isinstance(values, (list, tuple))
        and len(values) == count
        and all(value is None or is_valid_number(value) for value in values)
    )


RESPONSE_ID_PATTERN = re.compile(r"(\d{6})-?(\d{3,})")


def is_valid_response_id(value) -> bool:
    return RESPONSE_ID_PATTERN.fullmatch(str(value).strip()) is not None


def is_blank(value) -> bool:
    return value is None or str(value).strip() == ""


def is_valid_ip_address(value) -> bool:
    try:
        ipaddress.ip_address(str(value).strip())
    except ValueError:
        return False
    return True


def normalize_mac_address(value) -> Optional[str]:
    text = str(value).strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{12}|[0-9A-Fa-f]{2}([-:][0-9A-Fa-f]{2}){5}|[0-9A-Fa-f]{4}(\.[0-9A-Fa-f]{4}){2}", text):
        return None
    digits = re.sub(r"[-:.]", "", text).upper()
    if digits == "0" * 12 or int(digits[:2], 16) & 1:
        return None
    return "-".join(digits[index:index + 2] for index in range(0, 12, 2))


def is_valid_uuid(value) -> bool:
    if isinstance(value, UUID):
        return True
    try:
        UUID(str(value))
    except ValueError:
        return False
    return True
