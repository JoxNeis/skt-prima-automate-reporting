import argparse
import logging
import sys
import time
import webbrowser
from contextlib import closing

from config import APP_NAME, WEB_HOST, WEB_PORT
from database.connect_to_database import connect_to_database
from services.database_service import prepare_database
from services.job_service import ReportJob
from services.settings_service import SettingsValueError, listen_address, prepare_mac_address
from services.tcp_server_service import TcpServer
from services.tls_service import TlsSetupError, create_server_context, ensure_certificate
from utils.dashboard import Dashboard
from utils.progress import ProgressBar, configure_logging
from utils.terminal import paint, painter

log = logging.getLogger(__name__)


class StatusHeader:
    def __init__(self) -> None:
        self.server = None
        self._started = time.monotonic()

    def lines(self, _max_lines: int) -> list:
        server = self.server
        listening = server is not None and server.listening
        state = (paint(f"● Listening on {server.host}:{server.port}", "success") if listening
                 else paint("● Not listening yet", "warning"))
        client = server.connected_client if server is not None else None
        minutes, seconds = divmod(int(time.monotonic() - self._started), 60)
        hours, minutes = divmod(minutes, 60)
        connected = paint(f"1  {client}", "success") if client else "0"
        return [f" {state}", f" Uptime {hours:02d}:{minutes:02d}:{seconds:02d}   Connected devices {connected}"]


def run_server(header: StatusHeader) -> int:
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
        server = header.server = TcpServer(host, port, tls_context, job)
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
    from web.settings_tables import GET_ROUTES, PAGE_TITLE, POST_ROUTES, create_crud
    from web.web_server import create_web_server

    try:
        server = create_web_server(WEB_HOST, port, create_crud(), PAGE_TITLE, GET_ROUTES, POST_ROUTES)
    except OSError as error:
        log.error("The settings page couldn't start on %s:%s: %s", WEB_HOST, port, error)
        return 1
    url = f"http://{WEB_HOST}:{port}/"
    paint_out = painter(sys.stdout)
    print(f"Settings page: {paint_out(url, 'success')}  {paint_out('(Ctrl+C to stop)', 'dim')}")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def prepare_app() -> None:
    prepare_database()
    with closing(connect_to_database()) as connection:
        prepare_mac_address(connection)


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
    if args.command in (None, "run"):
        header = StatusHeader()
        with Dashboard(APP_NAME, header.lines):
            log.info("APP_START: %s", APP_NAME)
            prepare_app()
            return run_server(header)

    log.info("APP_START: %s", APP_NAME)
    prepare_app()
    if args.command == "settings":
        return run_settings_page(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
