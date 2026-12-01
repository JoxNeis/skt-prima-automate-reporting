"""Client entry point. Run from the client project folder:

    python src/skt-prima-automate-reporting-client                 fetch every device's report
    python src/skt-prima-automate-reporting-client run [DEVICE]    the same, or one device (id, name, serial code or IP)
    python src/skt-prima-automate-reporting-client settings        open the settings page
    python src/skt-prima-automate-reporting-client migrate         only prepare the database
"""
import argparse
import logging
import sys
import webbrowser
from contextlib import closing

from config import APP_NAME, WEB_HOST, WEB_PORT
from database.connect_to_database import connect_to_database
from services.database_service import prepare_database
from services.fetch_service import fetch_all
from utils.errors import ConfigurationError
from utils.progress import configure_logging

log = logging.getLogger(__name__)


def run_reports(device: str = None) -> int:
    """Fetch and process each device's report. Exit code 1 if any device failed."""
    with closing(connect_to_database()) as connection:
        try:
            outcomes = fetch_all(connection, device)
        except ConfigurationError as error:
            log.error("%s", error)
            return 1
    failed = [outcome for outcome in outcomes if not outcome.success]
    for outcome in outcomes:
        label = outcome.device.name or outcome.device.serial_code or outcome.device.id
        print(f"{'OK    ' if outcome.success else 'FAILED'} {label}: {outcome.message}")
    print(f"Done: {len(outcomes) - len(failed)} of {len(outcomes)} devices delivered.")
    return 1 if failed else 0


def run_settings_page(port: int) -> int:
    """Serve the settings page on 127.0.0.1 until Ctrl+C."""
    from web.settings_tables import PAGE_TITLE, POST_ROUTES, create_crud
    from web.web_server import create_web_server

    try:
        server = create_web_server(WEB_HOST, port, create_crud(), PAGE_TITLE, post_routes=POST_ROUTES)
    except OSError as error:
        log.error("The settings page couldn't start on %s:%s: %s", WEB_HOST, port, error)
        return 1
    url = f"http://{WEB_HOST}:{port}/"
    print(f"Settings page: {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list = None) -> int:
    """Entry point: configure logging, prepare the database, run the command."""
    parser = argparse.ArgumentParser(prog="skt-prima-automate-reporting-client", description=APP_NAME)
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("run", help="fetch and process the reports (default)")
    run.add_argument("device", nargs="?", help="only this device: id, name, serial code or IP")
    settings = commands.add_parser("settings", help="open the settings page")
    settings.add_argument("--port", type=int, default=WEB_PORT)
    commands.add_parser("migrate", help="only prepare the database")
    args = parser.parse_args(argv)

    sys.stdout.reconfigure(errors="backslashreplace")
    configure_logging(logging.INFO)
    log.info("APP_START: %s", APP_NAME)
    prepare_database()

    if args.command == "settings":
        return run_settings_page(args.port)
    if args.command == "migrate":
        return 0
    return run_reports(getattr(args, "device", None))


if __name__ == "__main__":
    sys.exit(main())
