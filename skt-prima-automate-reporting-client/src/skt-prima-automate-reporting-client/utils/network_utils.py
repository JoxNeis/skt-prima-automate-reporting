import ctypes
import os
import socket
import struct
from dataclasses import dataclass
from ipaddress import IPv4Network
from typing import Optional

from utils.validation_utils import normalize_mac_address

_NO_ERROR = 0
_ERROR_INSUFFICIENT_BUFFER = 122
_ROW_BYTES = 24
_USABLE_NEIGHBOR_TYPES = (3, 4)


@dataclass(frozen=True)
class LocalAddress:
    ip: str
    network: IPv4Network
    interface: int


@dataclass(frozen=True)
class Neighbor:
    ip: str
    mac: str
    interface: int


def _ip_helper():
    return ctypes.WinDLL("iphlpapi") if os.name == "nt" else None


def _table_rows(function_name: str) -> list:
    helper = _ip_helper()
    if helper is None:
        return []
    size = ctypes.c_ulong(16 * 1024)
    for _ in range(3):
        buffer = ctypes.create_string_buffer(size.value)
        result = getattr(helper, function_name)(buffer, ctypes.byref(size), False)
        if result != _ERROR_INSUFFICIENT_BUFFER:
            break
    if result != _NO_ERROR:
        return []
    data = buffer.raw
    count = struct.unpack_from("<I", data)[0]
    return [data[4 + _ROW_BYTES * index:4 + _ROW_BYTES * (index + 1)] for index in range(count)]


def local_addresses() -> list:
    addresses = []
    for row in _table_rows("GetIpAddrTable"):
        ip, mask = socket.inet_ntoa(row[0:4]), socket.inet_ntoa(row[8:12])
        if ip.startswith("127.") or ip == "0.0.0.0":
            continue
        addresses.append(LocalAddress(ip, IPv4Network(f"{ip}/{mask}", strict=False),
                                      struct.unpack_from("<I", row, 4)[0]))
    return addresses


def neighbors() -> list:
    found = []
    for row in _table_rows("GetIpNetTable"):
        interface, length = struct.unpack_from("<II", row)
        mac = normalize_mac_address(row[8:8 + length].hex()) if length == 6 else None
        if mac and struct.unpack_from("<I", row, 20)[0] in _USABLE_NEIGHBOR_TYPES:
            found.append(Neighbor(socket.inet_ntoa(row[16:20]), mac, interface))
    return found


def mac_address_of(ip: Optional[str], source_ip: Optional[str] = None) -> Optional[str]:
    helper = _ip_helper()
    if helper is None or not ip:
        return None
    try:
        target = int.from_bytes(socket.inet_aton(ip), "little")
        source = int.from_bytes(socket.inet_aton(source_ip or "0.0.0.0"), "little")
    except OSError:
        return None
    buffer = (ctypes.c_ubyte * 8)()
    length = ctypes.c_ulong(6)
    result = helper.SendARP(ctypes.c_ulong(target), ctypes.c_ulong(source), buffer, ctypes.byref(length))
    if result != _NO_ERROR or length.value != 6:
        return None
    return normalize_mac_address(bytes(buffer[:6]).hex())


def own_mac_address(ip: Optional[str]) -> Optional[str]:
    return mac_address_of(ip) if ip in {address.ip for address in local_addresses()} else None


def ask_mac_address(neighbor: Neighbor) -> Optional[str]:
    helper = _ip_helper()
    if helper is None:
        return None
    row = ctypes.create_string_buffer(88)
    struct.pack_into("<HH4sI", row, 0, socket.AF_INET, 0, socket.inet_aton(neighbor.ip), 0)
    struct.pack_into("<I", row, 28, neighbor.interface)
    if helper.ResolveIpNetEntry2(row, None) != _NO_ERROR:
        return None
    length = struct.unpack_from("<I", row, 72)[0]
    return normalize_mac_address(row.raw[40:40 + length].hex())
