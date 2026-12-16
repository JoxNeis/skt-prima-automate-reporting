import argparse
import logging
import sys
import webbrowser
from contextlib import closing

from config import APP_NAME, WEB_HOST, WEB_PORT
from database.connect_to_database import connect_to_database
from services.database_service import prepare_database
from services.device_board import DeviceBoard
from services.fetch_service import fetch_all
from utils.dashboard import Dashboard
from utils.errors import ConfigurationError
from utils.progress import configure_logging
from utils.terminal import painter

log = logging.getLogger(__name__)


def run_reports(devices: list = None) -> int:
    board = DeviceBoard()
    with Dashboard(APP_NAME, board.header):
        log.info("APP_START: %s", APP_NAME)
        prepare_database()
        with closing(connect_to_database()) as connection:
            try:
                outcomes = fetch_all(connection, devices, board.show)
            except ConfigurationError as error:
                log.error("%s", error)
                return 1
    paint = painter(sys.stdout)
    failed = [outcome for outcome in outcomes if not outcome.success]
    for outcome in outcomes:
        label = outcome.device.name or outcome.device.serial_code or outcome.device.id
        status = paint("OK    ", "success") if outcome.success else paint("FAILED", "error")
        print(f"{status} {label}: {outcome.message}")
    print(paint(f"Done: {len(outcomes) - len(failed)} of {len(outcomes)} devices delivered.",
                "error" if failed else "success"))
    return 1 if failed else 0


def run_settings_page(port: int) -> int:
    from web.settings_tables import PAGE_TITLE, POST_ROUTES, create_crud
    from web.web_server import create_web_server

    try:
        server = create_web_server(WEB_HOST, port, create_crud(), PAGE_TITLE, post_routes=POST_ROUTES)
    except OSError as error:
        log.error("The settings page couldn't start on %s:%s: %s", WEB_HOST, port, error)
        return 1
    url = f"http://{WEB_HOST}:{port}/"
    paint = painter(sys.stdout)
    print(f"Settings page: {paint(url, 'success')}  {paint('(Ctrl+C to stop)', 'dim')}")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list = None) -> int:
    parser = argparse.ArgumentParser(prog="skt-prima-automate-reporting-client", description=APP_NAME)
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("run", help="fetch and process the reports (default)")
    run.add_argument("devices", nargs="*", metavar="DEVICE",
                     help="only these devices: id, name, serial code or MAC address")
    settings = commands.add_parser("settings", help="open the settings page")
    settings.add_argument("--port", type=int, default=WEB_PORT)
    commands.add_parser("migrate", help="only prepare the database")
    args = parser.parse_args(argv)

    sys.stdout.reconfigure(errors="backslashreplace")
    configure_logging(logging.INFO)
    if args.command in (None, "run"):
        try:
            return run_reports(getattr(args, "devices", None))
        except KeyboardInterrupt:
            log.warning("Stopped by Ctrl+C. Reports that weren't delivered are sent again next time.")
            return 130

    log.info("APP_START: %s", APP_NAME)
    prepare_database()
    if args.command == "settings":
        return run_settings_page(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
