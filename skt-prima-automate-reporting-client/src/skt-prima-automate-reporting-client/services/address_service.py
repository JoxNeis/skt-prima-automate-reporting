import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from ipaddress import IPv4Network
from typing import Optional

from config import RESOLVE_ATTEMPTS, RESOLVE_RETRY_SECONDS, SWEEP_MAX_ADDRESSES, SWEEP_THREADS
from models.Device import Device
from utils.errors import DeviceNotFoundError
from utils.network_utils import ask_mac_address, local_addresses, mac_address_of, neighbors
from utils.progress import NULL_PROGRESS

log = logging.getLogger(__name__)

STEP_RESOLVE = "Finding device"


def resolve_ip_address(device: Device, bind_ip: Optional[str] = None, progress=NULL_PROGRESS) -> str:
    label = device.name or device.serial_code or device.id
    for attempt in range(1, RESOLVE_ATTEMPTS + 1):
        progress.start(STEP_RESOLVE, f"MAC {device.mac_address}, attempt {attempt}/{RESOLVE_ATTEMPTS}")
        ip_address = find_ip_address(device.mac_address, bind_ip)
        if ip_address is not None:
            log.info("DEVICE_FOUND: %s is at %s (MAC %s)", label, ip_address, device.mac_address)
            return ip_address
        if attempt < RESOLVE_ATTEMPTS:
            log.warning("DEVICE_NOT_FOUND: no answer from MAC %s (%s), attempt %d/%d. Trying again in %d s.",
                        device.mac_address, label, attempt, RESOLVE_ATTEMPTS, RESOLVE_RETRY_SECONDS)
            progress.detail(f"not found, attempt {attempt}/{RESOLVE_ATTEMPTS}; trying again in {RESOLVE_RETRY_SECONDS} s")
            time.sleep(RESOLVE_RETRY_SECONDS)
    networks = ", ".join(str(address.network) for address in _addresses(bind_ip)) or "none: no network is connected"
    raise DeviceNotFoundError(
        f"MAC address {device.mac_address} wasn't found on this PC's network ({networks}) after "
        f"{RESOLVE_ATTEMPTS} attempts. Check that the device is on, that it is on the same network as this PC, "
        "and its MAC address on the settings page."
    )


def find_ip_address(mac: str, bind_ip: Optional[str] = None) -> Optional[str]:
    addresses = _addresses(bind_ip)
    for address in addresses:
        if mac_address_of(address.ip) == mac:
            return address.ip
    interfaces = {address.interface for address in addresses}
    for neighbor in neighbors():
        if neighbor.mac == mac and neighbor.interface in interfaces and ask_mac_address(neighbor) == mac:
            return neighbor.ip
    return _sweep(mac, addresses, bind_ip)


def _addresses(bind_ip: Optional[str]) -> list:
    return [address for address in local_addresses() if not bind_ip or address.ip == bind_ip]


def _sweep(mac: str, addresses: list, bind_ip: Optional[str]) -> Optional[str]:
    targets = {str(ip) for address in addresses for ip in _sweep_network(address).hosts()}
    if not targets:
        return None
    executor = ThreadPoolExecutor(max_workers=SWEEP_THREADS, thread_name_prefix="arp")
    try:
        asked = {executor.submit(mac_address_of, ip, bind_ip): ip for ip in targets}
        for answer in as_completed(asked):
            if answer.result() == mac:
                return asked[answer]
        return None
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _sweep_network(address) -> IPv4Network:
    if address.network.num_addresses <= SWEEP_MAX_ADDRESSES:
        return address.network
    if address.network.is_link_local:
        return IPv4Network(f"{address.ip}/32")
    prefix = 33 - SWEEP_MAX_ADDRESSES.bit_length()
    return IPv4Network(f"{address.ip}/{prefix}", strict=False)
