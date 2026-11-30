"""The in-spec ("inspec") requirement of each brand: the targets and tolerances of CW, ME and BE."""

import math
from dataclasses import dataclass
from typing import Any

TARGET_CW = "TARGET_CW"
TOLERANCE_CW = "TOLERANCE_CW"
TARGET_ME = "TARGET_ME"
TOLERANCE_ME = "TOLERANCE_ME"
TARGET_BE = "TARGET_BE"
TOLERANCE_BE = "TOLERANCE_BE"
REQUIREMENT_KEYS = (TARGET_CW, TOLERANCE_CW, TARGET_ME, TOLERANCE_ME, TARGET_BE, TOLERANCE_BE)


class InspecRequirementError(ValueError):
    """An entry in INSPEC_REQUIREMENTS is missing or invalid."""


@dataclass(frozen=True)
class SpecLimit:
    """One measurement's target and tolerance."""

    target: float
    tolerance: float

    def __post_init__(self):
        if self.tolerance < 0:
            raise InspecRequirementError("Tolerance cannot be negative.")

    @property
    def low(self) -> float:
        return self.target - self.tolerance

    @property
    def high(self) -> float:
        return self.target + self.tolerance


@dataclass(frozen=True)
class InspecRequirement:
    """The CW, ME and BE specification of one brand."""

    brand: str
    cw: SpecLimit
    me: SpecLimit
    be: SpecLimit


def parse_requirement(brand: str, entry: Any) -> InspecRequirement:
    """Returns the brand's requirement. Raises InspecRequirementError if it's invalid."""
    if not isinstance(entry, dict):
        raise InspecRequirementError(f"{brand!r} must be an object with {', '.join(REQUIREMENT_KEYS)}.")

    missing = [key for key in REQUIREMENT_KEYS if key not in entry]
    if missing:
        raise InspecRequirementError(f"{brand!r} is missing: {', '.join(missing)}.")
    unknown = sorted(set(entry) - set(REQUIREMENT_KEYS))
    if unknown:
        raise InspecRequirementError(f"{brand!r} has unknown keys: {', '.join(unknown)}.")

    def number(key: str) -> float:
        value = entry[key]
        if value is None:
            raise InspecRequirementError(f"{key} of {brand!r} is empty. Enter a number.")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise InspecRequirementError(f"{key} of {brand!r} must be a number, not {value!r}.")
        if key.startswith("TOLERANCE") and value < 0:
            raise InspecRequirementError(f"{key} of {brand!r} cannot be negative.")
        return float(value)

    return InspecRequirement(
        brand=brand,
        cw=SpecLimit(number(TARGET_CW), number(TOLERANCE_CW)),
        me=SpecLimit(number(TARGET_ME), number(TOLERANCE_ME)),
        be=SpecLimit(number(TARGET_BE), number(TOLERANCE_BE)),
    )


