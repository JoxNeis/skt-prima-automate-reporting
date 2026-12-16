from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, List, Optional, Sequence
from uuid import UUID

from utils.date_utils import parse_date, parse_datetime
from utils.number_utils import round_calculated, round_optional_calculated, to_optional_floats
from utils.validation_utils import (
    is_instance,
    is_ordered,
    is_valid_count,
    is_valid_datetime,
    is_valid_list_of,
    is_valid_readings,
)

from .Group import Group
from .InspectionHeader import InspectionHeader
from .NonConformityRecord import NonConformityRecord
from .Operator import Operator

BURN_END_COUNT = 6
MOUTH_END_COUNT = 6
CIGARETTE_WEIGHT_COUNT = 2
CW_RANGE_STEP_HUNDREDTHS = 5


class Inspection(InspectionHeader):
    NonValidOperator = "Inspection.NonValidOperator"
    NonValidSequence = "Inspection.NonValidSequence"
    NonValidStart = "Inspection.NonValidStart"
    NonValidEnd = "Inspection.NonValidEnd"
    NonValidBurnEnds = "Inspection.NonValidBurnEnds"
    NonValidMouthEnds = "Inspection.NonValidMouthEnds"
    NonValidCigaretteWeights = "Inspection.NonValidCigaretteWeights"
    NonValidNonConformityRecords = "Inspection.NonValidNonConformityRecords"

    def __init__(
        self,
        inspection_date: date,
        set_sample: int,
        group: Group,
        operator: Operator,
        sequence: int,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        burn_ends: Optional[Sequence[Optional[float]]] = None,
        mouth_ends: Optional[Sequence[Optional[float]]] = None,
        cigarette_weights: Optional[Sequence[Optional[float]]] = None,
        non_conformity_records: Optional[Iterable[NonConformityRecord]] = None,
        uuid: Optional[UUID] = None,
    ) -> None:
        super().__init__(inspection_date, set_sample, group, uuid)
        self.operator = operator
        self.sequence = sequence
        self._end = None
        self.start = start
        self.end = end
        self.burn_ends = burn_ends if burn_ends is not None else [None] * BURN_END_COUNT
        self.mouth_ends = mouth_ends if mouth_ends is not None else [None] * MOUTH_END_COUNT
        self.cigarette_weights = (
            cigarette_weights if cigarette_weights is not None else [None] * CIGARETTE_WEIGHT_COUNT
        )
        self.non_conformity_records = non_conformity_records if non_conformity_records is not None else []

    @property
    def uuid(self) -> str:
        return f"{self._uuid}-{self.sequence}"

    @property
    def operator(self) -> Operator:
        return self._operator

    @operator.setter
    def operator(self, value: Operator) -> None:
        if not is_instance(value, Operator):
            raise TypeError(Inspection.NonValidOperator)
        self._operator = value

    @property
    def sequence(self) -> int:
        return self._sequence

    @sequence.setter
    def sequence(self, value: int) -> None:
        if not is_valid_count(value):
            raise ValueError(Inspection.NonValidSequence)
        self._sequence = value

    @property
    def start(self) -> Optional[datetime]:
        return self._start

    @start.setter
    def start(self, value: Optional[datetime]) -> None:
        if not is_valid_datetime(value) or not is_ordered(value, self._end):
            raise ValueError(Inspection.NonValidStart)
        self._start = value

    @property
    def end(self) -> Optional[datetime]:
        return self._end

    @end.setter
    def end(self, value: Optional[datetime]) -> None:
        if not is_valid_datetime(value) or not is_ordered(self._start, value):
            raise ValueError(Inspection.NonValidEnd)
        self._end = value

    @property
    def burn_ends(self) -> List[Optional[float]]:
        return list(self._burn_ends)

    @burn_ends.setter
    def burn_ends(self, values: Sequence[Optional[float]]) -> None:
        if not is_valid_readings(values, BURN_END_COUNT):
            raise ValueError(Inspection.NonValidBurnEnds)
        self._burn_ends = to_optional_floats(values)

    @property
    def mouth_ends(self) -> List[Optional[float]]:
        return list(self._mouth_ends)

    @mouth_ends.setter
    def mouth_ends(self, values: Sequence[Optional[float]]) -> None:
        if not is_valid_readings(values, MOUTH_END_COUNT):
            raise ValueError(Inspection.NonValidMouthEnds)
        self._mouth_ends = to_optional_floats(values)

    @property
    def cigarette_weights(self) -> List[Optional[float]]:
        return list(self._cigarette_weights)

    @cigarette_weights.setter
    def cigarette_weights(self, values: Sequence[Optional[float]]) -> None:
        if not is_valid_readings(values, CIGARETTE_WEIGHT_COUNT):
            raise ValueError(Inspection.NonValidCigaretteWeights)
        self._cigarette_weights = to_optional_floats(values)

    @property
    def non_conformity_records(self) -> List[NonConformityRecord]:
        return list(self._non_conformity_records)

    @non_conformity_records.setter
    def non_conformity_records(self, values: Iterable[NonConformityRecord]) -> None:
        if not is_valid_list_of(values, NonConformityRecord):
            raise TypeError(Inspection.NonValidNonConformityRecords)
        self._non_conformity_records = list(values)

    @property
    def average_burn_end(self) -> Optional[float]:
        return self._average(self._burn_ends)

    @property
    def average_mouth_end(self) -> Optional[float]:
        return self._average(self._mouth_ends)

    @property
    def average_cigarette_weight(self) -> Optional[float]:
        return self._average(self._cigarette_weights)

    @property
    def cigarette_weight_range(self) -> Optional[str]:
        weight = self.average_cigarette_weight
        if weight is None:
            return None
        hundredths = int((Decimal(repr(weight)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        low = hundredths - hundredths % CW_RANGE_STEP_HUNDREDTHS
        high = low + CW_RANGE_STEP_HUNDREDTHS - 1
        return f"{low // 100}.{low % 100:02d}-{high // 100}.{high % 100:02d}"

    @property
    def total_vfi(self) -> float:
        return round_calculated(sum(record.calculate_vfi_point() for record in self._non_conformity_records))

    @staticmethod
    def _average(values: Iterable[Optional[float]]) -> Optional[float]:
        numbers = [value for value in values if value is not None]
        if not numbers:
            return None
        return round_optional_calculated(sum(numbers) / len(numbers))

    def to_dict(self) -> dict:
        return {
            **super().to_dict(),
            "operator": self.operator.to_dict(),
            "sequence": self.sequence,
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "burn_ends": self.burn_ends,
            "mouth_ends": self.mouth_ends,
            "cigarette_weights": self.cigarette_weights,
            "non_conformity_records": [record.to_dict() for record in self._non_conformity_records],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Inspection":
        group = data.get("group")
        operator = data.get("operator")
        return cls(
            uuid=data.get("uuid"),
            inspection_date=parse_date(data.get("inspection_date")),
            set_sample=data.get("set_sample", 0),
            group=Group.from_dict(group) if group else None,
            operator=Operator.from_dict(operator) if operator else None,
            sequence=data.get("sequence", 0),
            start=parse_datetime(data.get("start")),
            end=parse_datetime(data.get("end")),
            burn_ends=data.get("burn_ends"),
            mouth_ends=data.get("mouth_ends"),
            cigarette_weights=data.get("cigarette_weights"),
            non_conformity_records=[
                NonConformityRecord.from_dict(record) for record in data.get("non_conformity_records", [])
            ],
        )

    def __repr__(self) -> str:
        return (
            f"Inspection(uuid={self.uuid!r}, inspection_date={self.inspection_date!r}, "
            f"set_sample={self.set_sample!r}, operator={self.operator!r}, "
            f"start={self.start!r}, end={self.end!r})"
        )
