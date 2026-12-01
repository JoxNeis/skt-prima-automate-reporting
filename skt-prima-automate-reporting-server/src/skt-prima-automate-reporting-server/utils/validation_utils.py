import ipaddress
from datetime import date, datetime
from uuid import UUID


def is_valid_id(value) -> bool:
    """None (unsaved) or a non-negative int."""
    return value is None or is_valid_count(value)


def is_valid_count(value) -> bool:
    """Non-negative int, bool excluded."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_valid_number(value) -> bool:
    """Convertible by float(), bool excluded."""
    if isinstance(value, bool):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def is_valid_non_negative_number(value) -> bool:
    """is_valid_number and >= 0."""
    return is_valid_number(value) and float(value) >= 0


def is_valid_port(value, allow_none: bool = True) -> bool:
    """Int in 1..65535, bool excluded; None allowed when allow_none."""
    if value is None:
        return allow_none
    return is_valid_count(value) and 1 <= value <= 65535


def is_valid_date(value, allow_none: bool = True) -> bool:
    """A date (not datetime); None allowed when allow_none."""
    if value is None:
        return allow_none
    return isinstance(value, date) and not isinstance(value, datetime)


def is_valid_datetime(value, allow_none: bool = True) -> bool:
    """A datetime; None allowed when allow_none."""
    if value is None:
        return allow_none
    return isinstance(value, datetime)


def is_ordered(start, end) -> bool:
    """False only when both are set and start > end."""
    return not (start and end and start > end)


def is_instance(value, cls, allow_none: bool = False) -> bool:
    """isinstance(value, cls); None allowed when allow_none."""
    if value is None:
        return allow_none
    return isinstance(value, cls)


def is_valid_list_of(values, cls) -> bool:
    """List/tuple whose items are all `cls`."""
    return isinstance(values, (list, tuple)) and all(isinstance(value, cls) for value in values)


def is_valid_readings(values, count: int) -> bool:
    """List/tuple of exactly `count` items, each None or numeric."""
    return (
        isinstance(values, (list, tuple))
        and len(values) == count
        and all(value is None or is_valid_number(value) for value in values)
    )


def is_blank(value) -> bool:
    """None or whitespace-only."""
    return value is None or str(value).strip() == ""


def is_valid_ip_address(value) -> bool:
    """Parses as IPv4/IPv6 after strip."""
    try:
        ipaddress.ip_address(str(value).strip())
    except ValueError:
        return False
    return True


def is_valid_uuid(value) -> bool:
    """UUID instance or a string parseable as UUID."""
    if isinstance(value, UUID):
        return True
    try:
        UUID(str(value))
    except ValueError:
        return False
    return True
