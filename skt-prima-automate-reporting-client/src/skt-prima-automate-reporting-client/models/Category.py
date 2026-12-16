import json
from typing import Optional

from utils.number_utils import round_calculated
from utils.validation_utils import is_valid_id, is_valid_non_negative_number


class Category:
    NonValidId = "Category.NonValidId"
    NonValidCode = "Category.NonValidCode"
    NonValidMultiplier = "Category.NonValidMultiplier"

    def __init__(self, code: str, multiplier: float, name: str = "", id: Optional[int] = None) -> None:
        self.id = id
        self.code = code
        self.name = name
        self.multiplier = multiplier

    @property
    def id(self) -> Optional[int]:
        return self._id

    @id.setter
    def id(self, value: Optional[int]) -> None:
        if not is_valid_id(value):
            raise ValueError(Category.NonValidId)
        self._id = value

    @property
    def code(self) -> str:
        return self._code

    @code.setter
    def code(self, value: str) -> None:
        text = "" if value is None else str(value).strip().upper()
        if not text:
            raise ValueError(Category.NonValidCode)
        self._code = text

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = "" if value is None else str(value).strip()

    @property
    def multiplier(self) -> float:
        return self._multiplier

    @multiplier.setter
    def multiplier(self, value: float) -> None:
        if not is_valid_non_negative_number(value):
            raise ValueError(Category.NonValidMultiplier)
        self._multiplier = round_calculated(value)

    def to_dict(self) -> dict:
        return {"id": self.id, "code": self.code, "name": self.name, "multiplier": self.multiplier}

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Category":
        return cls(
            id=data.get("id"),
            code=data.get("code", ""),
            name=data.get("name", ""),
            multiplier=data.get("multiplier", 0),
        )

    @classmethod
    def from_json(cls, text: str) -> "Category":
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        return f"Category(id={self.id!r}, code={self.code!r}, name={self.name!r}, multiplier={self.multiplier!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Category):
            return NotImplemented
        return self.to_dict() == other.to_dict()
