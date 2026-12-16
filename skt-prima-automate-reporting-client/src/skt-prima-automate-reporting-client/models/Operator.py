import json


class Operator:
    def __init__(self, operator_id: str = "", operator_name: str = "") -> None:
        self.operator_id = operator_id
        self.operator_name = operator_name

    @property
    def operator_id(self) -> str:
        return self._operator_id

    @operator_id.setter
    def operator_id(self, value: str) -> None:
        self._operator_id = str(value).strip()

    @property
    def operator_name(self) -> str:
        return self._operator_name

    @operator_name.setter
    def operator_name(self, value: str) -> None:
        self._operator_name = str(value).strip()

    def to_dict(self) -> dict:
        return {"operator_id": self.operator_id, "operator_name": self.operator_name}

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Operator":
        return cls(
            operator_id=data.get("operator_id", ""),
            operator_name=data.get("operator_name", ""),
        )

    @classmethod
    def from_json(cls, text: str) -> "Operator":
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        return f"Operator(operator_id={self.operator_id!r}, operator_name={self.operator_name!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Operator):
            return NotImplemented
        return self.to_dict() == other.to_dict()
