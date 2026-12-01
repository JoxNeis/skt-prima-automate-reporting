import json
from datetime import date
from typing import Optional

from utils.date_utils import parse_date
from utils.number_utils import round_calculated
from utils.validation_utils import is_ordered, is_valid_date, is_valid_id, is_valid_non_negative_number, is_valid_number


class Specification:

    # region ERRORS
    NonValidId = "Specification.NonValidId"
    NonValidMouthEnd = "Specification.NonValidMouthEnd"
    NonValidBurnEnd = "Specification.NonValidBurnEnd"
    NonValidCigaretteWeight = "Specification.NonValidCigaretteWeight"
    NonValidMouthEndTolerance = "Specification.NonValidMouthEndTolerance"
    NonValidBurnEndTolerance = "Specification.NonValidBurnEndTolerance"
    NonValidCigaretteWeightTolerance = "Specification.NonValidCigaretteWeightTolerance"
    NonValidMouthEndAnomalyTolerance = "Specification.NonValidMouthEndAnomalyTolerance"
    NonValidBurnEndAnomalyTolerance = "Specification.NonValidBurnEndAnomalyTolerance"
    NonValidCigaretteWeightAnomalyTolerance = "Specification.NonValidCigaretteWeightAnomalyTolerance"
    NonValidReading = "Specification.NonValidReading"
    NonValidValidFrom = "Specification.NonValidValidFrom"
    NonValidValidUntil = "Specification.NonValidValidUntil"
    NonValidDay = "Specification.NonValidDay"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        mouth_end: float,
        burn_end: float,
        cigarette_weight: float,
        valid_from: date,
        valid_until: Optional[date] = None,
        mouth_end_tolerance: float = 0,
        burn_end_tolerance: float = 0,
        cigarette_weight_tolerance: float = 0,
        mouth_end_anomaly_tolerance: Optional[float] = None,
        burn_end_anomaly_tolerance: Optional[float] = None,
        cigarette_weight_anomaly_tolerance: Optional[float] = None,
        id: Optional[int] = None,
    ) -> None:
        """Brand targets + tolerances valid over [valid_from, valid_until]. Numbers rounded to storage precision.

        Anomaly tolerances: a reading deviating from its target by more than this is an anomaly.
        None disables anomaly detection for that metric.
        """
        self.id = id
        self.mouth_end = mouth_end
        self.burn_end = burn_end
        self.cigarette_weight = cigarette_weight
        self.mouth_end_tolerance = mouth_end_tolerance
        self.burn_end_tolerance = burn_end_tolerance
        self.cigarette_weight_tolerance = cigarette_weight_tolerance
        self.mouth_end_anomaly_tolerance = mouth_end_anomaly_tolerance
        self.burn_end_anomaly_tolerance = burn_end_anomaly_tolerance
        self.cigarette_weight_anomaly_tolerance = cigarette_weight_anomaly_tolerance
        self._valid_until = None
        self.valid_from = valid_from
        self.valid_until = valid_until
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
            raise ValueError(Specification.NonValidId)
        self._id = value

    @property
    def mouth_end(self) -> float:
        """Mouth-end target."""
        return self._mouth_end

    @mouth_end.setter
    def mouth_end(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidMouthEnd) if not numeric."""
        if not is_valid_number(value):
            raise ValueError(Specification.NonValidMouthEnd)
        self._mouth_end = round_calculated(value)

    @property
    def burn_end(self) -> float:
        """Burn-end target."""
        return self._burn_end

    @burn_end.setter
    def burn_end(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidBurnEnd) if not numeric."""
        if not is_valid_number(value):
            raise ValueError(Specification.NonValidBurnEnd)
        self._burn_end = round_calculated(value)

    @property
    def cigarette_weight(self) -> float:
        """Cigarette weight target."""
        return self._cigarette_weight

    @cigarette_weight.setter
    def cigarette_weight(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidCigaretteWeight) if not numeric."""
        if not is_valid_number(value):
            raise ValueError(Specification.NonValidCigaretteWeight)
        self._cigarette_weight = round_calculated(value)

    @property
    def mouth_end_tolerance(self) -> float:
        """Allowed +/- deviation on mouth_end."""
        return self._mouth_end_tolerance

    @mouth_end_tolerance.setter
    def mouth_end_tolerance(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidMouthEndTolerance) if negative/not numeric."""
        if not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidMouthEndTolerance)
        self._mouth_end_tolerance = round_calculated(value)

    @property
    def burn_end_tolerance(self) -> float:
        """Allowed +/- deviation on burn_end."""
        return self._burn_end_tolerance

    @burn_end_tolerance.setter
    def burn_end_tolerance(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidBurnEndTolerance) if negative/not numeric."""
        if not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidBurnEndTolerance)
        self._burn_end_tolerance = round_calculated(value)

    @property
    def cigarette_weight_tolerance(self) -> float:
        """Allowed +/- deviation on cigarette_weight."""
        return self._cigarette_weight_tolerance

    @cigarette_weight_tolerance.setter
    def cigarette_weight_tolerance(self, value: float) -> None:
        """Round and set. Raises ValueError(NonValidCigaretteWeightTolerance) if negative/not numeric."""
        if not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidCigaretteWeightTolerance)
        self._cigarette_weight_tolerance = round_calculated(value)

    @property
    def mouth_end_anomaly_tolerance(self) -> Optional[float]:
        """Max +/- deviation on mouth_end before a reading is an anomaly; None = disabled."""
        return self._mouth_end_anomaly_tolerance

    @mouth_end_anomaly_tolerance.setter
    def mouth_end_anomaly_tolerance(self, value: Optional[float]) -> None:
        """Round and set. Raises ValueError(NonValidMouthEndAnomalyTolerance) if not None/non-negative number."""
        if value is not None and not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidMouthEndAnomalyTolerance)
        self._mouth_end_anomaly_tolerance = None if value is None else round_calculated(value)

    @property
    def burn_end_anomaly_tolerance(self) -> Optional[float]:
        """Max +/- deviation on burn_end before a reading is an anomaly; None = disabled."""
        return self._burn_end_anomaly_tolerance

    @burn_end_anomaly_tolerance.setter
    def burn_end_anomaly_tolerance(self, value: Optional[float]) -> None:
        """Round and set. Raises ValueError(NonValidBurnEndAnomalyTolerance) if not None/non-negative number."""
        if value is not None and not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidBurnEndAnomalyTolerance)
        self._burn_end_anomaly_tolerance = None if value is None else round_calculated(value)

    @property
    def cigarette_weight_anomaly_tolerance(self) -> Optional[float]:
        """Max +/- deviation on cigarette_weight before a reading is an anomaly; None = disabled."""
        return self._cigarette_weight_anomaly_tolerance

    @cigarette_weight_anomaly_tolerance.setter
    def cigarette_weight_anomaly_tolerance(self, value: Optional[float]) -> None:
        """Round and set. Raises ValueError(NonValidCigaretteWeightAnomalyTolerance) if not None/non-negative number."""
        if value is not None and not is_valid_non_negative_number(value):
            raise ValueError(Specification.NonValidCigaretteWeightAnomalyTolerance)
        self._cigarette_weight_anomaly_tolerance = None if value is None else round_calculated(value)

    @property
    def valid_from(self) -> date:
        """First day this spec applies (inclusive)."""
        return self._valid_from

    @valid_from.setter
    def valid_from(self, value: date) -> None:
        """Raises ValueError(NonValidValidFrom) if not a date or after valid_until."""
        if not is_valid_date(value, allow_none=False) or not is_ordered(value, self._valid_until):
            raise ValueError(Specification.NonValidValidFrom)
        self._valid_from = value

    @property
    def valid_until(self) -> Optional[date]:
        """Last day this spec applies (inclusive); None = open-ended."""
        return self._valid_until

    @valid_until.setter
    def valid_until(self, value: Optional[date]) -> None:
        """Raises ValueError(NonValidValidUntil) if not date/None or before valid_from."""
        if not is_valid_date(value) or not is_ordered(self._valid_from, value):
            raise ValueError(Specification.NonValidValidUntil)
        self._valid_until = value
    # endregion

    # region UTILS
    def is_valid_on(self, day: date) -> bool:
        """True if `day` is within [valid_from, valid_until]. Raises ValueError(NonValidDay) if not a date."""
        if not is_valid_date(day, allow_none=False):
            raise ValueError(Specification.NonValidDay)
        if day < self.valid_from:
            return False
        if self.valid_until and day > self.valid_until:
            return False
        return True

    @staticmethod
    def _is_anomaly(value: Optional[float], target: float, anomaly_tolerance: Optional[float]) -> bool:
        """True if detection is enabled and |value - target| > anomaly_tolerance. None reading -> False."""
        if value is None or anomaly_tolerance is None:
            return False
        if not is_valid_number(value):
            raise ValueError(Specification.NonValidReading)
        return abs(round_calculated(float(value) - target)) > anomaly_tolerance

    def is_mouth_end_anomaly(self, value: Optional[float]) -> bool:
        """True if a mouth-end reading surpasses mouth_end_anomaly_tolerance."""
        return self._is_anomaly(value, self.mouth_end, self.mouth_end_anomaly_tolerance)

    def is_burn_end_anomaly(self, value: Optional[float]) -> bool:
        """True if a burn-end reading surpasses burn_end_anomaly_tolerance."""
        return self._is_anomaly(value, self.burn_end, self.burn_end_anomaly_tolerance)

    def is_cigarette_weight_anomaly(self, value: Optional[float]) -> bool:
        """True if a cigarette-weight reading surpasses cigarette_weight_anomaly_tolerance."""
        return self._is_anomaly(value, self.cigarette_weight, self.cigarette_weight_anomaly_tolerance)

    def to_dict(self) -> dict:
        """Plain dict of all fields; dates as ISO strings."""
        return {
            "id": self.id,
            "mouth_end": self.mouth_end,
            "burn_end": self.burn_end,
            "cigarette_weight": self.cigarette_weight,
            "mouth_end_tolerance": self.mouth_end_tolerance,
            "burn_end_tolerance": self.burn_end_tolerance,
            "cigarette_weight_tolerance": self.cigarette_weight_tolerance,
            "mouth_end_anomaly_tolerance": self.mouth_end_anomaly_tolerance,
            "burn_end_anomaly_tolerance": self.burn_end_anomaly_tolerance,
            "cigarette_weight_anomaly_tolerance": self.cigarette_weight_anomaly_tolerance,
            "valid_from": self.valid_from.isoformat(),
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Specification":
        """Build from a to_dict()-shaped dict; ISO date strings parsed."""
        return cls(
            id=data.get("id"),
            mouth_end=data.get("mouth_end", 0),
            burn_end=data.get("burn_end", 0),
            cigarette_weight=data.get("cigarette_weight", 0),
            mouth_end_tolerance=data.get("mouth_end_tolerance", 0),
            burn_end_tolerance=data.get("burn_end_tolerance", 0),
            cigarette_weight_tolerance=data.get("cigarette_weight_tolerance", 0),
            mouth_end_anomaly_tolerance=data.get("mouth_end_anomaly_tolerance"),
            burn_end_anomaly_tolerance=data.get("burn_end_anomaly_tolerance"),
            cigarette_weight_anomaly_tolerance=data.get("cigarette_weight_anomaly_tolerance"),
            valid_from=parse_date(data.get("valid_from")),
            valid_until=parse_date(data.get("valid_until")),
        )

    @classmethod
    def from_json(cls, text: str) -> "Specification":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"Specification(id={self.id!r}, mouth_end={self.mouth_end}, burn_end={self.burn_end}, "
            f"cigarette_weight={self.cigarette_weight}, "
            f"mouth_end_tolerance={self.mouth_end_tolerance}, burn_end_tolerance={self.burn_end_tolerance}, "
            f"cigarette_weight_tolerance={self.cigarette_weight_tolerance}, "
            f"mouth_end_anomaly_tolerance={self.mouth_end_anomaly_tolerance}, "
            f"burn_end_anomaly_tolerance={self.burn_end_anomaly_tolerance}, "
            f"cigarette_weight_anomaly_tolerance={self.cigarette_weight_anomaly_tolerance}, "
            f"valid_from={self.valid_from!r}, valid_until={self.valid_until!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when other is a Specification and to_dict() matches."""
        if not isinstance(other, Specification):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
