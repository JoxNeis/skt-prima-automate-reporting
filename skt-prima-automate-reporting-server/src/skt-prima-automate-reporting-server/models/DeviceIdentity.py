import json
from typing import Optional

from utils.validation_utils import is_blank, is_valid_ip_address, is_valid_port


class DeviceIdentity:
    """This server device, as the client knows it (sent in every report and in the device file)."""

    # region ERRORS
    NonValidIpAddress = "DeviceIdentity.NonValidIpAddress"
    NonValidPort = "DeviceIdentity.NonValidPort"
    # endregion

    REQUIRED = ("name", "serial_code", "plant", "building", "unit", "bagian")

    # region CONSTRUCTOR
    def __init__(
        self,
        name: str = "",
        serial_code: str = "",
        plant: str = "",
        building: str = "",
        unit: str = "",
        bagian: str = "",
        ip_address: Optional[str] = None,
        port: Optional[int] = None,
    ) -> None:
        self.name = str(name or "").strip()
        self.serial_code = str(serial_code or "").strip()
        self.plant = str(plant or "").strip()
        self.building = str(building or "").strip()
        self.unit = str(unit or "").strip()
        self.bagian = str(bagian or "").strip()
        self.ip_address = ip_address
        self.port = port
    # endregion

    # region PROPERTIES
    @property
    def ip_address(self) -> Optional[str]:
        return self._ip_address

    @ip_address.setter
    def ip_address(self, value: Optional[str]) -> None:
        if is_blank(value):
            self._ip_address = None
            return
        if not is_valid_ip_address(value):
            raise ValueError(DeviceIdentity.NonValidIpAddress)
        self._ip_address = str(value).strip()

    @property
    def port(self) -> Optional[int]:
        return self._port

    @port.setter
    def port(self, value: Optional[int]) -> None:
        if not is_valid_port(value):
            raise ValueError(DeviceIdentity.NonValidPort)
        self._port = value
    # endregion

    # region UTILS
    def missing(self) -> list:
        """Names of the required fields that are empty."""
        return [name for name in DeviceIdentity.REQUIRED if not getattr(self, name)]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "serial_code": self.serial_code,
            "plant": self.plant,
            "building": self.building,
            "unit": self.unit,
            "bagian": self.bagian,
            "ip_address": self.ip_address,
            "port": self.port,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    def __repr__(self) -> str:
        return f"DeviceIdentity({self.to_dict()!r})"
    # endregion
