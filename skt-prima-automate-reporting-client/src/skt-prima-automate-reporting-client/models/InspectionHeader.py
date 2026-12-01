import json
from datetime import date
from typing import Optional
from uuid import UUID, uuid4

from utils.date_utils import parse_date
from utils.validation_utils import is_instance, is_valid_count, is_valid_date, is_valid_uuid

from .Group import Group


class InspectionHeader:

    # region ERRORS
    NonValidUuid = "InspectionHeader.NonValidUuid"
    NonValidInspectionDate = "InspectionHeader.NonValidInspectionDate"
    NonValidSetSample = "InspectionHeader.NonValidSetSample"
    NonValidGroup = "InspectionHeader.NonValidGroup"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        inspection_date: date,
        set_sample: int,
        group: Group,
        uuid: Optional[UUID] = None,
    ) -> None:
        """Inspection identity: date, sample set, group. Generates uuid4 if uuid is None. Raises ValueError(NonValidUuid) if uuid invalid."""
        if uuid is not None and not is_valid_uuid(uuid):
            raise ValueError(InspectionHeader.NonValidUuid)
        self._uuid = UUID(str(uuid)) if uuid is not None else uuid4()
        self.inspection_date = inspection_date
        self.set_sample = set_sample
        self.group = group
    # endregion

    # region PROPERTIES
    @property
    def inspection_date(self) -> date:
        """Inspection day."""
        return self._inspection_date

    @inspection_date.setter
    def inspection_date(self, value: date) -> None:
        """Raises ValueError(NonValidInspectionDate) if not a date."""
        if not is_valid_date(value, allow_none=False):
            raise ValueError(InspectionHeader.NonValidInspectionDate)
        self._inspection_date = value

    @property
    def set_sample(self) -> int:
        """Sample set number."""
        return self._set_sample

    @set_sample.setter
    def set_sample(self, value: int) -> None:
        """Raises ValueError(NonValidSetSample) if not a non-negative int."""
        if not is_valid_count(value):
            raise ValueError(InspectionHeader.NonValidSetSample)
        self._set_sample = value

    @property
    def group(self) -> Group:
        """Inspected Group."""
        return self._group

    @group.setter
    def group(self, value: Group) -> None:
        """Raises TypeError(NonValidGroup) if not a Group."""
        if not is_instance(value, Group):
            raise TypeError(InspectionHeader.NonValidGroup)
        self._group = value
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict: uuid, ISO inspection_date, set_sample, group dict."""
        return {
            "uuid": str(self._uuid),
            "inspection_date": self.inspection_date.isoformat(),
            "set_sample": self.set_sample,
            "group": self.group.to_dict(),
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "InspectionHeader":
        """Build from a to_dict()-shaped dict; ISO date and nested group parsed."""
        group = data.get("group")
        return cls(
            uuid=data.get("uuid"),
            inspection_date=parse_date(data.get("inspection_date")),
            set_sample=data.get("set_sample", 0),
            group=Group.from_dict(group) if group else None,
        )

    @classmethod
    def from_json(cls, text: str) -> "InspectionHeader":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"InspectionHeader(inspection_date={self.inspection_date!r}, "
            f"set_sample={self.set_sample!r}, group={self.group!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when same exact type and to_dict() matches."""
        if type(other) is not type(self):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
