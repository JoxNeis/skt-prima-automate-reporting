import json

from utils.number_utils import round_calculated
from utils.validation_utils import is_instance, is_valid_count

from .NonConformity import NonConformity


class NonConformityRecord:
    NonValidNonConformity = "NonConformityRecord.NonValidNonConformity"
    NonValidCount = "NonConformityRecord.NonValidCount"

    def __init__(self, non_conformity: NonConformity, count: int = 0) -> None:
        self.non_conformity = non_conformity
        self.count = count

    @property
    def non_conformity(self) -> NonConformity:
        return self._non_conformity

    @non_conformity.setter
    def non_conformity(self, value: NonConformity) -> None:
        if not is_instance(value, NonConformity):
            raise TypeError(NonConformityRecord.NonValidNonConformity)
        self._non_conformity = value

    @property
    def count(self) -> int:
        return self._count

    @count.setter
    def count(self, value: int) -> None:
        if not is_valid_count(value):
            raise ValueError(NonConformityRecord.NonValidCount)
        self._count = value

    def calculate_vfi_point(self) -> float:
        return round_calculated(self.non_conformity.severity_point * self.count)

    def to_dict(self) -> dict:
        return {"non_conformity": self.non_conformity.to_dict(), "count": self.count}

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "NonConformityRecord":
        non_conformity = data.get("non_conformity")
        return cls(
            non_conformity=NonConformity.from_dict(non_conformity) if non_conformity else None,
            count=data.get("count", 0),
        )

    @classmethod
    def from_json(cls, text: str) -> "NonConformityRecord":
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        return f"NonConformityRecord(non_conformity={self.non_conformity!r}, count={self.count!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, NonConformityRecord):
            return NotImplemented
        return self.to_dict() == other.to_dict()
