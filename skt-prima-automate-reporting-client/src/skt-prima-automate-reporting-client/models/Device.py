import ipaddress
import json
from typing import Optional

from utils.validation_utils import is_blank, is_valid_id, is_valid_ip_address, is_valid_port


class Device:

    # region ERRORS
    NonValidId = "Device.NonValidId"
    NonValidIpAddress = "Device.NonValidIpAddress"
    NonValidPort = "Device.NonValidPort"
    NonValidCertificate = "Device.NonValidCertificate"
    # endregion

    # region CONSTRUCTOR
    def __init__(
        self,
        name: str = "",
        serial_code: str = "",
        ip_address: Optional[str] = None,
        port: Optional[int] = None,
        plant: str = "",
        building: str = "",
        unit: str = "",
        id: Optional[int] = None,
        bagian: str = "",
        certificate: Optional[str] = None,
    ) -> None:
        """Inspection device; ip_address normalized or None; port 1..65535 or None.

        bagian: e.g. "Rolling & Cutting" (VFI is only calculated for VFI_BAGIAN).
        certificate: the device server's TLS certificate (PEM); the client trusts only it.
        """
        self.id = id
        self.plant = plant
        self.building = building
        self.unit = unit
        self.bagian = bagian
        self.certificate = certificate
        self.name = name
        self.serial_code = serial_code
        self.ip_address = ip_address
        self.port = port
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
            raise ValueError(Device.NonValidId)
        self._id = value

    @property
    def plant(self) -> str:
        """Plant location."""
        return self._plant

    @plant.setter
    def plant(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._plant = str(value).strip()

    @property
    def building(self) -> str:
        """Building location."""
        return self._building

    @building.setter
    def building(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._building = str(value).strip()

    @property
    def unit(self) -> str:
        """Unit location."""
        return self._unit

    @unit.setter
    def unit(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._unit = str(value).strip()

    @property
    def bagian(self) -> str:
        """Section, e.g. Rolling & Cutting."""
        return self._bagian

    @bagian.setter
    def bagian(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._bagian = str(value).strip()

    @property
    def certificate(self) -> Optional[str]:
        """TLS certificate PEM, or None."""
        return self._certificate

    @certificate.setter
    def certificate(self, value: Optional[str]) -> None:
        """Blank -> None. Raises ValueError(NonValidCertificate) if not a PEM certificate."""
        if is_blank(value):
            self._certificate = None
            return
        text = str(value).strip()
        if "-----BEGIN CERTIFICATE-----" not in text or "-----END CERTIFICATE-----" not in text:
            raise ValueError(Device.NonValidCertificate)
        self._certificate = text + "\n"

    @property
    def name(self) -> str:
        """Device name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._name = str(value).strip()

    @property
    def serial_code(self) -> str:
        """Device serial code."""
        return self._serial_code

    @serial_code.setter
    def serial_code(self, value: str) -> None:
        """Set as str(value).strip()."""
        self._serial_code = str(value).strip()

    @property
    def ip_address(self) -> Optional[str]:
        """Normalized IP string, or None."""
        return self._ip_address

    @ip_address.setter
    def ip_address(self, value: Optional[str]) -> None:
        """Blank -> None; else normalize. Raises ValueError(NonValidIpAddress) if not a valid IP."""
        if is_blank(value):
            self._ip_address = None
            return
        if not is_valid_ip_address(value):
            raise ValueError(Device.NonValidIpAddress)
        self._ip_address = str(ipaddress.ip_address(str(value).strip()))

    @property
    def port(self) -> Optional[int]:
        """TCP port (1..65535), or None."""
        return self._port

    @port.setter
    def port(self, value: Optional[int]) -> None:
        """Raises ValueError(NonValidPort) if not None/int in 1..65535."""
        if not is_valid_port(value):
            raise ValueError(Device.NonValidPort)
        self._port = value
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        """Plain dict of all fields (JSON-safe)."""
        return {
            "id": self.id,
            "plant": self.plant,
            "building": self.building,
            "unit": self.unit,
            "bagian": self.bagian,
            "certificate": self.certificate,
            "name": self.name,
            "serial_code": self.serial_code,
            "ip_address": self.ip_address,
            "port": self.port,
        }

    def to_json(self) -> str:
        """Serialize to_dict() as a JSON string."""
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "Device":
        """Build from a to_dict()-shaped dict; missing keys use defaults."""
        return cls(
            id=data.get("id"),
            plant=data.get("plant", ""),
            building=data.get("building", ""),
            unit=data.get("unit", ""),
            bagian=data.get("bagian", ""),
            certificate=data.get("certificate"),
            name=data.get("name", ""),
            serial_code=data.get("serial_code", ""),
            ip_address=data.get("ip_address"),
            port=data.get("port"),
        )

    @classmethod
    def from_json(cls, text: str) -> "Device":
        """Build an instance from a JSON string via from_dict()."""
        return cls.from_dict(json.loads(text))

    def __repr__(self) -> str:
        """Debug representation."""
        return (
            f"Device(id={self.id!r}, plant={self.plant!r}, building={self.building!r}, "
            f"unit={self.unit!r}, bagian={self.bagian!r}, name={self.name!r}, serial_code={self.serial_code!r}, "
            f"ip_address={self.ip_address!r}, port={self.port!r})"
        )

    def __eq__(self, other: object) -> bool:
        """Equal when other is a Device and to_dict() matches."""
        if not isinstance(other, Device):
            return NotImplemented
        return self.to_dict() == other.to_dict()
    # endregion
