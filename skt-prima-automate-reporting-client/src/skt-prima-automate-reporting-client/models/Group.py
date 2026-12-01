import json
from typing import Optional

from utils.validation_utils import is_instance, is_valid_id

from .Brand import Brand
from .Subbrand import Subbrand


class Group:

    # region ERRORS
    NonValidGroupId = "Group.NonValidGroupId"
    NonValidBrand = "Group.NonValidBrand"
    NonValidSubbrand = "Group.NonValidSubbrand"
    SubbrandOfOtherBrand = "Group.SubbrandOfOtherBrand"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        group_name: str = "",
        group_code: str = "",
        group_plant: str = "",
        group_building: str = "",
        group_number: str = "",
        brand: Optional[Brand] = None,
        group_id: Optional[int] = None,
        subbrand: Optional[Subbrand] = None,
    ) -> None:
        """Production group (location + brand).

        brand: the group's brand; its specification gives the targets and tolerances.
        subbrand: the model the group makes (e.g. DSS12); its id is the Brand Code.
        """
        self.group_id = group_id
        self.group_name = group_name
        self.group_code = group_code
        self.group_plant = group_plant
        self.group_building = group_building
        self.group_number = group_number
        self.brand = brand
        self.subbrand = subbrand
    # endregion

    # region PROPERTIES
    @property
    def group_id(self) -> Optional[int]:
        """DB id; None if unsaved."""
        return self._group_id

    @group_id.setter
    def group_id(self, value: Optional[int]) -> None:
        """Raises ValueError(NonValidGroupId) if not None/non-negative int."""
        if not is_valid_id(value):
            raise ValueError(Group.NonValidGroupId)
        self._group_id = value

    @property
    def group_name(self) -> str:
        """Group name."""
        return self._group_name

    @group_name.setter
    def group_name(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._group_name = str(value).strip()

    @property
    def group_code(self) -> str:
        """Group code."""
        return self._group_code

    @group_code.setter
    def group_code(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._group_code = str(value).strip()

    @property
    def group_plant(self) -> str:
        """Plant location."""
        return self._group_plant

    @group_plant.setter
    def group_plant(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._group_plant = str(value).strip()

    @property
    def group_building(self) -> str:
        """Building location."""
        return self._group_building

    @group_building.setter
    def group_building(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._group_building = str(value).strip()

    @property
    def group_number(self) -> str:
        """Group number (text)."""
        return self._group_number

    @group_number.setter
    def group_number(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._group_number = str(value).strip()

    @property
    def brand(self) -> Optional[Brand]:
        """Brand or Subbrand produced, or None."""
        return self._brand

    @brand.setter
    def brand(self, value: Optional[Brand]) -> None:
        """Raises TypeError(NonValidBrand) if not Brand/None."""
        if not is_instance(value, Brand, allow_none=True):
            raise TypeError(Group.NonValidBrand)
        if not self._brands_match(value, getattr(self, "_subbrand", None)):
            raise ValueError(Group.SubbrandOfOtherBrand)
        self._brand = value

    @property
    def subbrand(self) -> Optional[Subbrand]:
        """Model the group makes, or None."""
        return self._subbrand

    @subbrand.setter
    def subbrand(self, value: Optional[Subbrand]) -> None:
        """Raises TypeError(NonValidSubbrand) if not Subbrand/None."""
        if not is_instance(value, Subbrand, allow_none=True):
            raise TypeError(Group.NonValidSubbrand)
        if not self._brands_match(getattr(self, "_brand", None), value):
            raise ValueError(Group.SubbrandOfOtherBrand)
        self._subbrand = value

    @staticmethod
    def _brands_match(brand: Optional[Brand], subbrand: Optional[Subbrand]) -> bool:
        """False only when both are known and the subbrand belongs to another brand."""
        if brand is None or subbrand is None or subbrand.brand is None:
            return True
        if brand.id is not None and subbrand.brand.id is not None:
            return brand.id == subbrand.brand.id
        return brand.code.casefold() == subbrand.brand.code.casefold()

    @property
    def model(self) -> str:
        """Model name written to the reports: subbrand code, else brand code."""
        if self.subbrand is not None and self.subbrand.code:
            return self.subbrand.code
        return self.brand.code if self.brand is not None else ""
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {
            "group_id": self.group_id,
            "group_name": self.group_name,
            "group_code": self.group_code,
            "group_plant": self.group_plant,
            "group_building": self.group_building,
            "group_number": self.group_number,
            "brand": self.brand.to_dict() if self.brand else None,
            "subbrand": self.subbrand.to_dict() if self.subbrand else None,
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Group":
        """Build from a to_dict()-shaped dict; brand parsed as Subbrand if it has cigarette_amount, else Brand."""
        brand = data.get("brand")
        if brand is not None:
            brand = (Subbrand if "cigarette_amount" in brand else Brand).from_dict(brand)
        subbrand = data.get("subbrand")
        return cls(
            subbrand=Subbrand.from_dict(subbrand) if subbrand else None,
            group_id=data.get("group_id"),
            group_name=data.get("group_name", ""),
            group_code=data.get("group_code", ""),
            group_plant=data.get("group_plant", ""),
            group_building=data.get("group_building", ""),
            group_number=data.get("group_number", ""),
            brand=brand,
        )

    @classmethod
    def from_json(cls, text: str) -> "Group":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"Group(group_id={self.group_id!r}, group_name={self.group_name!r}, "
            f"group_code={self.group_code!r}, group_plant={self.group_plant!r}, "
            f"group_building={self.group_building!r}, group_number={self.group_number!r}, "
            f"brand={self.brand!r}, subbrand={self.subbrand!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when other is a Group and to_dict() matches."""
        if not isinstance(other, Group):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
