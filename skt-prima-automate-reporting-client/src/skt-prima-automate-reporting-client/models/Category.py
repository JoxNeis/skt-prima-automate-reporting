import json
from typing import Optional

from utils.number_utils import round_calculated
from utils.validation_utils import is_valid_id, is_valid_non_negative_number


class Category:

    # region ERRORS
    NonValidId = "Category.NonValidId"
    NonValidCode = "Category.NonValidCode"
    NonValidMultiplier = "Category.NonValidMultiplier"
    # endregion

    # region CONSTRUCTOR
    def __init__(self, code: str, multiplier: float, name: str = "", id: Optional[int] = None) -> None:
        """VFI category of a non-conformity; its count is multiplied by `multiplier` (H = 1, L = 0.1)."""
        self.id = id
        self.code = code
        self.name = name
        self.multiplier = multiplier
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
            raise ValueError(Category.NonValidId)
        self._id = value

    @property
    def code(self) -> str:
        """Category code, upper-case, such as H."""
        return self._code

    @code.setter
    def code(self, value: str) -> None:
        """Raises ValueError(NonValidCode) if blank."""
        text = "" if value is None else str(value).strip().upper()
        if not text:
            raise ValueError(Category.NonValidCode)
        self._code = text

    @property
    def name(self) -> str:
        """Description."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Set as str(value).strip(); None -> ''."""
        self._name = "" if value is None else str(value).strip()

    @property
    def multiplier(self) -> float:
        """Multiplier of the count in the VFI formula."""
        return self._multiplier

    @multiplier.setter
    def multiplier(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidMultiplier) if negative/not numeric."""
        if not is_valid_non_negative_number(value):
            raise ValueError(Category.NonValidMultiplier)
        self._multiplier = round_calculated(value)
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {"id": self.id, "code": self.code, "name": self.name, "multiplier": self.multiplier}

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Category":
        """Build from a to_dict()-shaped dict."""
        return cls(
            id=data.get("id"),
            code=data.get("code", ""),
            name=data.get("name", ""),
            multiplier=data.get("multiplier", 0),
        )

    @classmethod
    def from_json(cls, text: str) -> "Category":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return f"Category(id={self.id!r}, code={self.code!r}, name={self.name!r}, multiplier={self.multiplier!r})"

    def __eq__(self, other: object) -> bool:
        """Equal when other is a Category and to_dict() matches."""
        if not isinstance(other, Category):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
