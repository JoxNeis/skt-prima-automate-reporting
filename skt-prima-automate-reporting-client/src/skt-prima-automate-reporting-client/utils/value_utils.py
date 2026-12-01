"""Small helpers for reading report values and writing them to Excel."""
import math
import re
from typing import Any, Iterable, Optional, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell

from config import LOCAL_TIMEZONE_NAME
from utils.errors import ConfigurationError, InvalidInputError

NULL_TEXT_VALUES = {"", "na", "n/a", "nan", "none", "null", "<na>", "nat", "-"}


def get_local_timezone() -> ZoneInfo:
    """The LOCAL_TIMEZONE_NAME time zone (needs the tzdata package on Windows)."""
    try:
        return ZoneInfo(LOCAL_TIMEZONE_NAME)
    except ZoneInfoNotFoundError as error:
        raise ConfigurationError(
            f"The time zone {LOCAL_TIMEZONE_NAME} isn't available. "
            "Install it with: python -m pip install -r requirements.txt"
        ) from error


def is_missing(value: Any) -> bool:
    """True for None, a recognized empty text, or a number that isn't finite."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in NULL_TEXT_VALUES
    if isinstance(value, float):
        return not math.isfinite(value)
    return False


def to_nullable_float(value: Any) -> Optional[float]:
    """The value as a finite float, or None if it's missing or not a number."""
    if is_missing(value) or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
    else:
        try:
            number = float(value)  # Decimal from MySQL
        except (TypeError, ValueError):
            return None
    return number if math.isfinite(number) else None


def safe_divide(value: Any, divisor: Any) -> Optional[float]:
    """value / divisor, or None when either is missing or the divisor is 0."""
    numeric_value = to_nullable_float(value)
    numeric_divisor = to_nullable_float(divisor)
    if numeric_value is None or numeric_divisor is None or numeric_divisor == 0:
        return None
    result = numeric_value / numeric_divisor
    return result if math.isfinite(result) else None


def safe_mean(values: Iterable[Any]) -> Optional[float]:
    """Average of the values that aren't missing, or None if all are."""
    valid_values = [number for number in map(to_nullable_float, values) if number is not None]
    if not valid_values:
        return None
    average = sum(valid_values) / len(valid_values)
    return average if math.isfinite(average) else None


def to_number_or_text(value: Any) -> Union[int, float, str, None]:
    """A number for numeric values such as 3 or "3.00", trimmed text otherwise."""
    if is_missing(value):
        return None
    number = to_nullable_float(value)
    if number is None:
        return str(value).strip()
    return int(number) if number.is_integer() else number


def normalize_source_key(name: str) -> str:
    """Canonical key of a source field: "Avg CW [1]" -> "avg_cw_1", "Loose / Void" -> "loose_void"."""
    return re.sub(r"[^0-9a-z]+", "_", name.strip().casefold()).strip("_")


def normalize_header_name(name: Any) -> str:
    """An Excel header for comparing: case and repeated spaces are ignored."""
    return " ".join(str(name).split()).casefold()


def normalize_identifier(value: Any, context: str = "value") -> Union[int, str]:
    """A whole number for digit-only IDs such as "317057", otherwise trimmed text."""
    if isinstance(value, bool) or is_missing(value):
        raise InvalidInputError(f"{context}: the ID is missing.")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    text = str(value).strip()
    return int(text) if re.fullmatch(r"[1-9]\d*", text) else text


def ensure_excel_safe_text(text: str, context: str) -> None:
    """Raises InvalidInputError if the text has control characters Excel can't store."""
    if ILLEGAL_CHARACTERS_RE.search(text):
        raise InvalidInputError(f"{context} contains control characters that Excel can't store.")


def write_cell_value(cell: Cell, value: Any) -> None:
    """Writes a value. Text starting with = stays text, or Excel would run it as a formula."""
    cell.value = value
    if isinstance(value, str) and cell.data_type == "f":
        cell.data_type = "s"
