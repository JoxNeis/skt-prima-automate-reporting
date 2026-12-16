import json
from typing import Optional

from utils.validation_utils import is_blank, is_valid_port, normalize_mac_address


class DeviceIdentity:
    NonValidMacAddress = "DeviceIdentity.NonValidMacAddress"
    NonValidPort = "DeviceIdentity.NonValidPort"

    REQUIRED = ("name", "serial_code", "plant", "building", "unit", "bagian")

    def __init__(
        self,
        name: str = "",
        serial_code: str = "",
        plant: str = "",
        building: str = "",
        unit: str = "",
        bagian: str = "",
        mac_address: Optional[str] = None,
        port: Optional[int] = None,
    ) -> None:
        self.name = str(name or "").strip()
        self.serial_code = str(serial_code or "").strip()
        self.plant = str(plant or "").strip()
        self.building = str(building or "").strip()
        self.unit = str(unit or "").strip()
        self.bagian = str(bagian or "").strip()
        self.mac_address = mac_address
        self.port = port

    @property
    def mac_address(self) -> Optional[str]:
        return self._mac_address

    @mac_address.setter
    def mac_address(self, value: Optional[str]) -> None:
        if is_blank(value):
            self._mac_address = None
            return
        mac_address = normalize_mac_address(value)
        if mac_address is None:
            raise ValueError(DeviceIdentity.NonValidMacAddress)
        self._mac_address = mac_address

    @property
    def port(self) -> Optional[int]:
        return self._port

    @port.setter
    def port(self, value: Optional[int]) -> None:
        if not is_valid_port(value):
            raise ValueError(DeviceIdentity.NonValidPort)
        self._port = value

    def missing(self) -> list:
        return [name for name in DeviceIdentity.REQUIRED if not getattr(self, name)]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "serial_code": self.serial_code,
            "plant": self.plant,
            "building": self.building,
            "unit": self.unit,
            "bagian": self.bagian,
            "mac_address": self.mac_address,
            "port": self.port,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    def __repr__(self) -> str:
        return f"DeviceIdentity({self.to_dict()!r})"
