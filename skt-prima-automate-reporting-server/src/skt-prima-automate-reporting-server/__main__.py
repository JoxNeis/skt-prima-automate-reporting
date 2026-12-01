"""Server entry point. Run from the server project folder:

    python src/skt-prima-automate-reporting-server              serve clients until Ctrl+C
    python src/skt-prima-automate-reporting-server run          the same
    python src/skt-prima-automate-reporting-server settings     open the settings page
    python src/skt-prima-automate-reporting-server migrate      only prepare the database
"""
import argparse
import logging
import sys
import webbrowser
from contextlib import closing

from config import APP_NAME, WEB_HOST, WEB_PORT
from database.connect_to_database import connect_to_database
from services.database_service import prepare_database
from services.job_service import ReportJob
from services.settings_service import SettingsValueError, listen_address
from services.tcp_server_service import TcpServer
from services.tls_service import TlsSetupError, create_server_context, ensure_certificate
from utils.progress import ProgressBar, configure_logging

log = logging.getLogger(__name__)


def run_server() -> int:
    """Prepare TLS, then serve clients one at a time until Ctrl+C. Keeps running after each client."""
    with ProgressBar("Server start", ["Preparing TLS", "Reading settings", "Checking report history",
                                      "Opening port"]) as bar:
        bar.start("Preparing TLS")
        try:
            ensure_certificate()
            tls_context = create_server_context()
        except (TlsSetupError, OSError) as error:
            bar.close(ok=False, message="TLS failed")
            log.error("Could not set up TLS: %s", error)
            return 1
        bar.start("Reading settings")
        try:
            with closing(connect_to_database()) as connection:
                host, port = listen_address(connection)
        except SettingsValueError as error:
            bar.close(ok=False, message="invalid settings")
            log.error("%s", error)
            return 1

        bar.start("Checking report history")
        job = ReportJob()
        job.recover()
        bar.start("Opening port", f"{host}:{port}")
        server = TcpServer(host, port, tls_context, job)
        try:
            server.start()
        except OSError as error:
            bar.close(ok=False, message="port unavailable")
            log.error("Could not listen on %s:%s: %s. Check listen_host/listen_port on the settings page.",
                      host, port, error)
            return 1
        bar.close(message=f"listening on {host}:{server.port}, waiting for a client (Ctrl+C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.stop()
    return 0


def run_settings_page(port: int) -> int:
    """Serve the settings page on 127.0.0.1 until Ctrl+C."""
    from web.settings_tables import GET_ROUTES, PAGE_TITLE, POST_ROUTES, create_crud
    from web.web_server import create_web_server

    try:
        server = create_web_server(WEB_HOST, port, create_crud(), PAGE_TITLE, GET_ROUTES, POST_ROUTES)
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
    parser = argparse.ArgumentParser(prog="skt-prima-automate-reporting-server", description=APP_NAME)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("run", help="serve clients (default)")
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
    return run_server()


if __name__ == "__main__":
    sys.exit(main())
