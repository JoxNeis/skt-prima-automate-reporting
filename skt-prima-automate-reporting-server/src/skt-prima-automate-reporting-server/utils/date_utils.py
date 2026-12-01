from datetime import date, datetime


def parse_date(value):
    """ISO string -> date; None for ''/None; returns input unchanged if unparseable."""
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return value


def parse_datetime(value):
    """ISO string -> datetime; None for ''/None; returns input unchanged if unparseable."""
    if value is None or value == "":
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
