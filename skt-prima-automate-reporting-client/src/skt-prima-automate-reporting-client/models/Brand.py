import json
from typing import Optional

from utils.validation_utils import is_instance, is_valid_id

from .Specification import Specification


class Brand:

    # region ERRORS
    NonValidId = "Brand.NonValidId"
    NonValidSpecification = "Brand.NonValidSpecification"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        name: str = "",
        code: str = "",
        specification: Optional[Specification] = None,
        id: Optional[int] = None,
    ) -> None:
        """Brand; id None until saved."""
        self.id = id
        self.name = name
        self.code = code
        self.specification = specification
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
            raise ValueError(Brand.NonValidId)
        self._id = value

    @property
    def name(self) -> str:
        """Brand name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._name = str(value).strip()

    @property
    def code(self) -> str:
        """Brand code."""
        return self._code

    @code.setter
    def code(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._code = str(value).strip()

    @property
    def specification(self) -> Optional[Specification]:
        """Current Specification, or None."""
        return self._specification

    @specification.setter
    def specification(self, value: Optional[Specification]) -> None:
        """Raises TypeError(NonValidSpecification) if not Specification/None."""
        if not is_instance(value, Specification, allow_none=True):
            raise TypeError(Brand.NonValidSpecification)
        self._specification = value
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "specification": self.specification.to_dict() if self.specification else None,
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Brand":
        """Build from a to_dict()-shaped dict; nested specification parsed if present."""
        spec = data.get("specification")
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            code=data.get("code", ""),
            specification=Specification.from_dict(spec) if spec else None,
        )

    @classmethod
    def from_json(cls, text: str) -> "Brand":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"Brand(id={self.id!r}, name={self.name!r}, code={self.code!r}, "
            f"specification={self.specification!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when same exact type and to_dict() matches."""
        if type(other) is not type(self):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
