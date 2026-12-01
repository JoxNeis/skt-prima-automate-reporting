import json

from utils.number_utils import round_calculated
from utils.validation_utils import is_instance, is_valid_count

from .NonConformity import NonConformity


class NonConformityRecord:

    # region ERRORS
    NonValidNonConformity = "NonConformityRecord.NonValidNonConformity"
    NonValidCount = "NonConformityRecord.NonValidCount"
    # endregion

    # region CONSTRUCTOR
    def __init__(self, non_conformity: NonConformity, count: int = 0) -> None:
        """Occurrence count of one NonConformity in an inspection."""
        self.non_conformity = non_conformity
        self.count = count
    # endregion

    # region PROPERTIES
    @property
    def non_conformity(self) -> NonConformity:
        """The defect type counted."""
        return self._non_conformity

    @non_conformity.setter
    def non_conformity(self, value: NonConformity) -> None:
        """Raises TypeError(NonValidNonConformity) if not a NonConformity."""
        if not is_instance(value, NonConformity):
            raise TypeError(NonConformityRecord.NonValidNonConformity)
        self._non_conformity = value

    @property
    def count(self) -> int:
        """Number of occurrences."""
        return self._count

    @count.setter
    def count(self, value: int) -> None:
        """Raises ValueError(NonValidCount) if not a non-negative int."""
        if not is_valid_count(value):
            raise ValueError(NonConformityRecord.NonValidCount)
        self._count = value
    # endregion

    # region UTILS
    def calculate_vfi_point(self) -> float:
        """VFI points = severity_point * count, rounded."""
        return round_calculated(self.non_conformity.severity_point * self.count)

    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {"non_conformity": self.non_conformity.to_dict(), "count": self.count}

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "NonConformityRecord":
        """Build from a to_dict()-shaped dict; nested non_conformity parsed."""
        non_conformity = data.get("non_conformity")
        return cls(
            non_conformity=NonConformity.from_dict(non_conformity) if non_conformity else None,
            count=data.get("count", 0),
        )

    @classmethod
    def from_json(cls, text: str) -> "NonConformityRecord":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return f"NonConformityRecord(non_conformity={self.non_conformity!r}, count={self.count!r})"

    def __eq__(self, other: object) -> bool:
        """Equal when other is a NonConformityRecord and to_dict() matches."""
        if not isinstance(other, NonConformityRecord):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
