import json
from datetime import date
from typing import Optional

from utils.date_utils import parse_date
from utils.number_utils import round_calculated
from utils.validation_utils import is_instance, is_ordered, is_valid_date, is_valid_id, is_valid_non_negative_number

from .Category import Category


class NonConformity:

    # region ERRORS
    NonValidId = "NonConformity.NonValidId"
    NonValidSeverityPoint = "NonConformity.NonValidSeverityPoint"
    NonValidValidFrom = "NonConformity.NonValidValidFrom"
    NonValidValidUntil = "NonConformity.NonValidValidUntil"
    NonValidDay = "NonConformity.NonValidDay"
    NonValidCategory = "NonConformity.NonValidCategory"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        name: str,
        code: str,
        severity_point: float,
        valid_from: date,
        valid_until: Optional[date] = None,
        id: Optional[int] = None,
        view_column: str = "",
        category: Optional[Category] = None,
    ) -> None:
        """Defect type with severity points valid over [valid_from, valid_until].

        view_column: the MySQL summary_report column holding the count, e.g. "Loose / Void".
        category: its VFI Category (required; gives the count multiplier).
        """
        self.id = id
        self.name = name
        self.code = code
        self.severity_point = severity_point
        self.view_column = view_column
        self.category = category
        self._valid_until = None
        self.valid_from = valid_from
        self.valid_until = valid_until
    # endregion

    # region PROPERTIES
    @property
    def id(self) -> Optional[int]:
        """DB id; None if unsaved."""
        return self._id

    @id.setter
    def id(self, value: Optional[int]) -> None:
        """Raises ValueError(NonValidId) if not None/non-negative int."""
        if not is_valid_id(value):
            raise ValueError(NonConformity.NonValidId)
        self._id = value

    @property
    def name(self) -> str:
        """Defect name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._name = str(value).strip()

    @property
    def code(self) -> str:
        """Defect code."""
        return self._code

    @code.setter
    def code(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._code = str(value).strip()

    @property
    def severity_point(self) -> float:
        """Points per occurrence (VFI weight)."""
        return self._severity_point

    @severity_point.setter
    def severity_point(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidSeverityPoint) if negative/not numeric."""
        if not is_valid_non_negative_number(value):
            raise ValueError(NonConformity.NonValidSeverityPoint)
        self._severity_point = round_calculated(value)

    @property
    def view_column(self) -> str:
        """summary_report column holding this defect's count."""
        return self._view_column

    @view_column.setter
    def view_column(self, value: str) -> None:
        """Set as str(value).strip(); None -> ''."""
        self._view_column = "" if value is None else str(value).strip()

    @property
    def category(self) -> Category:
        """VFI category (gives the count multiplier)."""
        return self._category

    @category.setter
    def category(self, value: Category) -> None:
        """Raises TypeError(NonValidCategory) if not a Category."""
        if not is_instance(value, Category):
            raise TypeError(NonConformity.NonValidCategory)
        self._category = value

    @property
    def valid_from(self) -> date:
        """First day this applies (inclusive)."""
        return self._valid_from

    @valid_from.setter
    def valid_from(self, value: date) -> None:
        """Raises ValueError(NonValidValidFrom) if not a date or after valid_until."""
        if not is_valid_date(value, allow_none=False) or not is_ordered(value, self._valid_until):
            raise ValueError(NonConformity.NonValidValidFrom)
        self._valid_from = value

    @property
    def valid_until(self) -> Optional[date]:
        """Last day this applies (inclusive); None = open-ended."""
        return self._valid_until

    @valid_until.setter
    def valid_until(self, value: Optional[date]) -> None:
        """Raises ValueError(NonValidValidUntil) if not date/None or before valid_from."""
        if not is_valid_date(value) or not is_ordered(self._valid_from, value):
            raise ValueError(NonConformity.NonValidValidUntil)
        self._valid_until = value
    # endregion

    # region UTILS
    def is_valid_on(self, day: date) -> bool:
        """True if `day` is within [valid_from, valid_until]. Raises ValueError(NonValidDay) if not a date."""
        if not is_valid_date(day, allow_none=False):
            raise ValueError(NonConformity.NonValidDay)
        if day < self.valid_from:
            return False
        if self.valid_until and day > self.valid_until:
            return False
        return True

    def to_dict(self) -> dict:
        """Plain dict of all fields; dates as ISO strings."""
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "severity_point": self.severity_point,
            "view_column": self.view_column,
            "category": self.category.to_dict(),
            "valid_from": self.valid_from.isoformat(),
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "NonConformity":
        """Build from a to_dict()-shaped dict; ISO date strings parsed."""
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            code=data.get("code", ""),
            severity_point=data.get("severity_point", 0),
            view_column=data.get("view_column", ""),
            category=Category.from_dict(data["category"]) if data.get("category") else None,
            valid_from=parse_date(data.get("valid_from")),
            valid_until=parse_date(data.get("valid_until")),
        )

    @classmethod
    def from_json(cls, text: str) -> "NonConformity":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"NonConformity(id={self.id!r}, name={self.name!r}, code={self.code!r}, "
            f"severity_point={self.severity_point!r}, view_column={self.view_column!r}, "
            f"category={self.category!r}, "
            f"valid_from={self.valid_from!r}, valid_until={self.valid_until!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when other is a NonConformity and to_dict() matches."""
        if not isinstance(other, NonConformity):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
