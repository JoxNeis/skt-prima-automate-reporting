import ipaddress
import json
from typing import Optional

from utils.validation_utils import (
    is_blank,
    is_valid_id,
    is_valid_ip_address,
    is_valid_port,
    is_valid_response_id,
    normalize_mac_address,
)


class Device:
    NonValidId = "Device.NonValidId"
    NonValidIpAddress = "Device.NonValidIpAddress"
    NonValidMacAddress = "Device.NonValidMacAddress"
    NonValidPort = "Device.NonValidPort"
    NonValidCertificate = "Device.NonValidCertificate"
    NonValidLastResponseId = "Device.NonValidLastResponseId"

    def __init__(
        self,
        name: str = "",
        serial_code: str = "",
        mac_address: Optional[str] = None,
        port: Optional[int] = None,
        plant: str = "",
        building: str = "",
        unit: str = "",
        id: Optional[int] = None,
        bagian: str = "",
        certificate: Optional[str] = None,
        last_response_id: Optional[str] = None,
    ) -> None:
        self.id = id
        self.last_response_id = last_response_id
        self.plant = plant
        self.building = building
        self.unit = unit
        self.bagian = bagian
        self.certificate = certificate
        self.name = name
        self.serial_code = serial_code
        self.mac_address = mac_address
        self.ip_address = None
        self.port = port

    @property
    def id(self) -> Optional[int]:
        return self._id

    @id.setter
    def id(self, value: Optional[int]) -> None:
        if not is_valid_id(value):
            raise ValueError(Device.NonValidId)
        self._id = value

    @property
    def plant(self) -> str:
        return self._plant

    @plant.setter
    def plant(self, value: str) -> None:
        self._plant = str(value).strip()

    @property
    def building(self) -> str:
        return self._building

    @building.setter
    def building(self, value: str) -> None:
        self._building = str(value).strip()

    @property
    def unit(self) -> str:
        return self._unit

    @unit.setter
    def unit(self, value: str) -> None:
        self._unit = str(value).strip()

    @property
    def bagian(self) -> str:
        return self._bagian

    @bagian.setter
    def bagian(self, value: str) -> None:
        self._bagian = str(value).strip()

    @property
    def certificate(self) -> Optional[str]:
        return self._certificate

    @certificate.setter
    def certificate(self, value: Optional[str]) -> None:
        if is_blank(value):
            self._certificate = None
            return
        text = str(value).strip()
        if "-----BEGIN CERTIFICATE-----" not in text or "-----END CERTIFICATE-----" not in text:
            raise ValueError(Device.NonValidCertificate)
        self._certificate = text + "\n"

    @property
    def last_response_id(self) -> Optional[str]:
        return self._last_response_id

    @last_response_id.setter
    def last_response_id(self, value: Optional[str]) -> None:
        if is_blank(value):
            self._last_response_id = None
            return
        if not is_valid_response_id(value):
            raise ValueError(Device.NonValidLastResponseId)
        self._last_response_id = str(value).strip()

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = str(value).strip()

    @property
    def serial_code(self) -> str:
        return self._serial_code

    @serial_code.setter
    def serial_code(self, value: str) -> None:
        self._serial_code = str(value).strip()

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
            raise ValueError(Device.NonValidMacAddress)
        self._mac_address = mac_address

    @property
    def ip_address(self) -> Optional[str]:
        return self._ip_address

    @ip_address.setter
    def ip_address(self, value: Optional[str]) -> None:
        if is_blank(value):
            self._ip_address = None
            return
        if not is_valid_ip_address(value):
            raise ValueError(Device.NonValidIpAddress)
        self._ip_address = str(ipaddress.ip_address(str(value).strip()))

    @property
    def port(self) -> Optional[int]:
        return self._port

    @port.setter
    def port(self, value: Optional[int]) -> None:
        if not is_valid_port(value):
            raise ValueError(Device.NonValidPort)
        self._port = value

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "plant": self.plant,
            "building": self.building,
            "unit": self.unit,
            "bagian": self.bagian,
            "certificate": self.certificate,
            "name": self.name,
            "serial_code": self.serial_code,
            "mac_address": self.mac_address,
            "port": self.port,
            "last_response_id": self.last_response_id,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Device":
        return cls(
            id=data.get("id"),
            plant=data.get("plant", ""),
            building=data.get("building", ""),
            unit=data.get("unit", ""),
            bagian=data.get("bagian", ""),
            certificate=data.get("certificate"),
            name=data.get("name", ""),
            serial_code=data.get("serial_code", ""),
            mac_address=data.get("mac_address"),
            port=data.get("port"),
            last_response_id=data.get("last_response_id"),
        )

    @classmethod
    def from_json(cls, text: str) -> "Device":
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        return (
            f"Device(id={self.id!r}, plant={self.plant!r}, building={self.building!r}, "
            f"unit={self.unit!r}, bagian={self.bagian!r}, name={self.name!r}, serial_code={self.serial_code!r}, "
            f"mac_address={self.mac_address!r}, port={self.port!r}, last_response_id={self.last_response_id!r})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Device):
            return NotImplemented
        return self.to_dict() == other.to_dict()
