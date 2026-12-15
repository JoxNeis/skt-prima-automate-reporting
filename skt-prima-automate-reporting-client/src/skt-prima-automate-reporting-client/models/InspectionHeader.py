import json
from datetime import date
from typing import Optional
from uuid import UUID, uuid4

from utils.date_utils import parse_date
from utils.validation_utils import is_instance, is_valid_count, is_valid_date, is_valid_uuid

from .Group import Group


class InspectionHeader:
    NonValidUuid = "InspectionHeader.NonValidUuid"
    NonValidInspectionDate = "InspectionHeader.NonValidInspectionDate"
    NonValidSetSample = "InspectionHeader.NonValidSetSample"
    NonValidGroup = "InspectionHeader.NonValidGroup"

    def __init__(
        self,
        inspection_date: date,
        set_sample: int,
        group: Group,
        uuid: Optional[UUID] = None,
    ) -> None:
        if uuid is not None and not is_valid_uuid(uuid):
            raise ValueError(InspectionHeader.NonValidUuid)
        self._uuid = UUID(str(uuid)) if uuid is not None else uuid4()
        self.inspection_date = inspection_date
        self.set_sample = set_sample
        self.group = group

    @property
    def inspection_date(self) -> date:
        return self._inspection_date

    @inspection_date.setter
    def inspection_date(self, value: date) -> None:
        if not is_valid_date(value, allow_none=False):
            raise ValueError(InspectionHeader.NonValidInspectionDate)
        self._inspection_date = value

    @property
    def set_sample(self) -> int:
        return self._set_sample

    @set_sample.setter
    def set_sample(self, value: int) -> None:
        if not is_valid_count(value):
            raise ValueError(InspectionHeader.NonValidSetSample)
        self._set_sample = value

    @property
    def group(self) -> Group:
        return self._group

    @group.setter
    def group(self, value: Group) -> None:
        if not is_instance(value, Group):
            raise TypeError(InspectionHeader.NonValidGroup)
        self._group = value

    def to_dict(self) -> dict:
        return {
            "uuid": str(self._uuid),
            "inspection_date": self.inspection_date.isoformat(),
            "set_sample": self.set_sample,
            "group": self.group.to_dict(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "InspectionHeader":
        group = data.get("group")
        return cls(
            uuid=data.get("uuid"),
            inspection_date=parse_date(data.get("inspection_date")),
            set_sample=data.get("set_sample", 0),
            group=Group.from_dict(group) if group else None,
        )

    @classmethod
    def from_json(cls, text: str) -> "InspectionHeader":
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        return (
            f"InspectionHeader(inspection_date={self.inspection_date!r}, "
            f"set_sample={self.set_sample!r}, group={self.group!r})"
        )

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        return self.to_dict() == other.to_dict()
