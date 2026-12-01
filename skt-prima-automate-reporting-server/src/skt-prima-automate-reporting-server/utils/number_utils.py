from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from config import CALCULATED_DECIMAL_DIGIT, DISPLAY_DECIMAL_DIGIT


def round_half_up(value, digits: int) -> float:
    """Round like a calculator (2.675 -> 2.68), not like float round() (2.675 -> 2.67)."""
    exponent = Decimal(1).scaleb(-digits)
    return float(Decimal(repr(float(value))).quantize(exponent, rounding=ROUND_HALF_UP))


def round_calculated(value) -> float:
    """round_half_up to CALCULATED_DECIMAL_DIGIT (storage precision)."""
    return round_half_up(value, CALCULATED_DECIMAL_DIGIT)


def round_optional_calculated(value) -> Optional[float]:
    """round_calculated, passing None through."""
    return None if value is None else round_calculated(value)


def format_display(value) -> str:
    """Text for showing a number to people: DISPLAY_DECIMAL_DIGIT digits, '' for None."""
    if value is None:
        return ""
    return f"{round_half_up(value, DISPLAY_DECIMAL_DIGIT):.{DISPLAY_DECIMAL_DIGIT}f}"


def to_optional_floats(values) -> list:
    """Apply round_optional_calculated to each value; return a list."""
    return [round_optional_calculated(value) for value in values]
