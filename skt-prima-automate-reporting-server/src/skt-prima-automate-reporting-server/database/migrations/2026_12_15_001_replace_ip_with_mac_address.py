import logging

from utils.network_utils import own_mac_address

log = logging.getLogger(__name__)


def up(connection):
    row = connection.execute("SELECT value FROM configurations WHERE name = 'ip_address'").fetchone()
    if row is None:
        return
    ip_address = (row["value"] or "").strip()
    mac_address = own_mac_address(ip_address)
    if ip_address and not mac_address:
        log.warning("MAC_ADDRESS_NOT_SET: no connected network adapter has the configured ip_address %s. "
                    "Check mac_address on the settings page.", ip_address)
    connection.execute(
        "UPDATE configurations SET name = 'mac_address', value = ? WHERE name = 'ip_address'", (mac_address,)
    )
