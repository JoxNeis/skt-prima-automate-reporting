import json


class Operator:

    # region CONSTRUCTOR
    def __init__(self, operator_id: str = "", operator_name: str = "") -> None:
        """Inspection operator."""
        self.operator_id = operator_id
        self.operator_name = operator_name
    # endregion

    # region PROPERTIES
    @property
    def operator_id(self) -> str:
        """Operator id (text)."""
        return self._operator_id

    @operator_id.setter
    def operator_id(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._operator_id = str(value).strip()

    @property
    def operator_name(self) -> str:
        """Operator name."""
        return self._operator_name

    @operator_name.setter
    def operator_name(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._operator_name = str(value).strip()
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {"operator_id": self.operator_id, "operator_name": self.operator_name}

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Operator":
        """Build from a to_dict()-shaped dict; missing keys use defaults."""
        return cls(
            operator_id=data.get("operator_id", ""),
            operator_name=data.get("operator_name", ""),
        )

    @classmethod
    def from_json(cls, text: str) -> "Operator":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return f"Operator(operator_id={self.operator_id!r}, operator_name={self.operator_name!r})"

    def __eq__(self, other: object) -> bool:
        """Equal when other is a Operator and to_dict() matches."""
        if not isinstance(other, Operator):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
