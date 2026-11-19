"""Runs the TCP client: asks each server device in SERVER_IP_ADDRESSES of
config/client-config.json for its report over TLS, and appends each report to the Excel
master data (see client/append_to_database.py), one server after the other.

Usage: python src/run_client.py [server] [message]

Without [server], every server in the list is asked. [server] picks one: its IP address,
MACHINE_NAME or MACHINE_SERIAL_CODE from the list, or any other IP address.
"""

import sys
import logging

from client.append_to_database import (
    AppendDatabaseError,
    PostAppendError,
    append_response_to_database,
)
from client.configuration import (
    CLIENT_CONFIG_LABEL,
    CONFIG_SERVER_IP_ADDRESSES,
    ENV_FILE,
    LEGACY_ENV_SERVER_HOST,
    ServerEntry,
    load_client_configuration,
)
from client.errors import ConfigurationError
from client.report_conversion import SERVER_CONFIG_MACHINE_SERIAL_CODE
from client.tcp_client import ClientBindIpError, send_request
from managers.environment_manager import EnvironmentManager
from shared.address import format_address
from shared.settings import CLIENT_DEFAULT_MESSAGE, SERVER_PORT
from tls.contexts import create_client_tls_context
from tls.settings import TLS_CERTIFICATE_FILE

LOGGER = logging.getLogger("client.run_client")


def get_message() -> str:
    """Returns the message given on the command line, or the default if there is none."""
    return sys.argv[2] if len(sys.argv) > 2 else CLIENT_DEFAULT_MESSAGE


def choose_servers(servers: list[ServerEntry], wanted: str | None) -> list[ServerEntry]:
    """Returns the servers to ask: all of them, or the one the command line names."""
    if not servers:
        # The old single server IP in .env, until SERVER_IP_ADDRESSES is filled in.
        legacy_host = EnvironmentManager(ENV_FILE).get(LEGACY_ENV_SERVER_HOST)
        if legacy_host and not wanted:
            LOGGER.warning(
                "%s in .env is deprecated. Add the server to %s in %s instead.",
                LEGACY_ENV_SERVER_HOST, CONFIG_SERVER_IP_ADDRESSES, CLIENT_CONFIG_LABEL,
            )
            return [ServerEntry(legacy_host, legacy_host, legacy_host)]

    if wanted is None:
        if not servers:
            raise ConfigurationError(
                f"{CONFIG_SERVER_IP_ADDRESSES} in {CLIENT_CONFIG_LABEL} is empty. Add each server "
                "device's MACHINE_NAME, MACHINE_SERIAL_CODE and IP_ADDRESS, or give a server IP: "
                "python src/run_client.py <server-ip>"
            )
        return servers

    wanted_key = wanted.strip().casefold()
    for server in servers:
        if wanted_key in (
            server.ip_address.casefold(),
            server.machine_name.casefold(),
            server.machine_serial_code.casefold(),
        ):
            return [server]
    # An IP that isn't in the list, for a quick test.
    return [ServerEntry(wanted, wanted, wanted)]


def check_server_identity(server: ServerEntry, response: dict) -> None:
    """Warns if the server that answered isn't the device in the list."""
    if server.machine_serial_code == server.ip_address:
        return  # Not from the list, so there's nothing to compare.
    sent = (response.get("server_config") or {}).get(SERVER_CONFIG_MACHINE_SERIAL_CODE)
    if sent and sent.strip().casefold() != server.machine_serial_code.casefold():
        LOGGER.warning(
            "%s answered as machine %r, not %r. Check its IP_ADDRESS in %s, and "
            "MACHINE_SERIAL_CODE in the server's server-config.json.",
            server.ip_address, sent, server.machine_serial_code, CLIENT_CONFIG_LABEL,
        )


def fetch_and_append(server: ServerEntry, message: str, tls_context) -> str | None:
    """Asks one server for its report and appends it. Returns an error message, or None."""
    if not server.ip_address:
        return f"no IP_ADDRESS in {CLIENT_CONFIG_LABEL}, so it was skipped."

    print(f"\n== {server.label} at {format_address(server.ip_address, SERVER_PORT)} ==")
    try:
        response = send_request(server.ip_address, message, tls_context)
    except ValueError as error:
        return f"Could not complete the request: {error}"
    except OSError as error:
        return f"The request to {format_address(server.ip_address, SERVER_PORT)} failed: {error}"
    print("Connection closed")

    check_server_identity(server, response)
    try:
        result = append_response_to_database(response)
    except PostAppendError as error:
        return str(error)
    except AppendDatabaseError as error:
        return f"Nothing was written to the Excel master data: {error}"

    print(f"Report received, and {result.appended_row_count} rows appended")
    return None


def main():
    # Print any character safely, even if the output is redirected to a limited encoding.
    sys.stdout.reconfigure(errors="backslashreplace")
    # Shows the progress messages of the Excel database append.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        tls_context = create_client_tls_context()
    except OSError as error:
        sys.exit(f"Could not load {TLS_CERTIFICATE_FILE}: {error}\nCopy server.crt from the server device.")

    try:
        servers = choose_servers(
            load_client_configuration().servers, sys.argv[1] if len(sys.argv) > 1 else None
        )
    except ConfigurationError as error:
        sys.exit(str(error))

    message = get_message()
    failures: list[str] = []
    for server in servers:
        try:
            error = fetch_and_append(server, message, tls_context)
        except ClientBindIpError as bind_error:
            # This device's own IP is wrong, so no server can be reached.
            sys.exit(str(bind_error))
        if error is not None:
            print(f"{server.label}: {error}")
            failures.append(server.label)

    succeeded = len(servers) - len(failures)
    print(f"\nDone: {succeeded} of {len(servers)} servers appended.")
    if failures:
        sys.exit(f"Failed: {', '.join(failures)}")
    print("Success...")


if __name__ == "__main__":
    main()
