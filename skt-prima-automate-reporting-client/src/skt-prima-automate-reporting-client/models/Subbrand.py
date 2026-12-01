from typing import Optional

from utils.validation_utils import is_instance, is_valid_count

from .Brand import Brand


class Subbrand(Brand):

    # region ERRORS
    NonValidId = "Subbrand.NonValidId"
    NonValidCigaretteAmount = "Subbrand.NonValidCigaretteAmount"
    NonValidBrand = "Subbrand.NonValidBrand"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        id: int,
        name: str = "",
        code: str = "",
        cigarette_amount: int = 0,
        brand: Optional[Brand] = None,
    ) -> None:
        """Subbrand (model, such as DSS12); id is required (it is the Brand Code). No specification.

        brand: the brand it belongs to (subbrands.brand_id).
        """
        super().__init__(name=name, code=code, id=id)
        self.cigarette_amount = cigarette_amount
        self.brand = brand
    # endregion

    # region PROPERTIES
    @property
    def id(self) -> int:
        """DB id (required)."""
        return self._id

    @id.setter
    def id(self, value: int) -> None:
        """Raises ValueError(NonValidId) if not a non-negative int."""
        if not is_valid_count(value):
            raise ValueError(Subbrand.NonValidId)
        self._id = value

    @property
    def cigarette_amount(self) -> int:
        """Cigarettes per pack."""
        return self._cigarette_amount

    @cigarette_amount.setter
    def cigarette_amount(self, value: int) -> None:
        """Raises ValueError(NonValidCigaretteAmount) if not a non-negative int."""
        if not is_valid_count(value):
            raise ValueError(Subbrand.NonValidCigaretteAmount)
        self._cigarette_amount = value

    @property
    def brand(self) -> Optional[Brand]:
        """The brand this subbrand belongs to, or None if not loaded."""
        return self._brand

    @brand.setter
    def brand(self, value: Optional[Brand]) -> None:
        """Raises TypeError(NonValidBrand) if not a Brand (and not a Subbrand) / None."""
        if not is_instance(value, Brand, allow_none=True) or isinstance(value, Subbrand):
            raise TypeError(Subbrand.NonValidBrand)
        self._brand = value
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields; no specification key."""
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "cigarette_amount": self.cigarette_amount,
            "brand": self.brand.to_dict() if self.brand else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Subbrand":
        """Build from a to_dict()-shaped dict. KeyError if 'id' missing."""
        brand = data.get("brand")
        return cls(
            id=data["id"],
            name=data.get("name", ""),
            code=data.get("code", ""),
            cigarette_amount=data.get("cigarette_amount", 0),
            brand=Brand.from_dict(brand) if brand else None,
        )

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"Subbrand(id={self.id!r}, name={self.name!r}, code={self.code!r}, "
            f"cigarette_amount={self.cigarette_amount!r}, brand={self.brand!r})"
        )
    # endregion
