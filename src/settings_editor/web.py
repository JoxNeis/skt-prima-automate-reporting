"""The small web server behind the settings pages in the settings/ folder.

A browser page can't write files itself, so this server shows the page and saves each section
when its Save button is pressed. It only listens on 127.0.0.1, so other devices can't reach
it, and it only accepts requests from its own pages.
"""

import json
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable

from settings_editor import sections
from settings_editor.sections import ConfigFiles, SettingsError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PAGES_FOLDER = PROJECT_ROOT / "settings"
CONFIG_FOLDER = PROJECT_ROOT / "config"
EDITOR_HOST = "127.0.0.1"
MAX_REQUEST_BYTES = 256 * 1024

# Each settings page: its file in settings/, and the port its .bat opens it on, so two
# pages can be open at once.
PAGES = {
    "server": ("server-settings.html", 8765),
    "client": ("client-settings.html", 8766),
    "brand": ("brand-settings.html", 8767),
}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}


def browse_for_excel_file(current_path: str) -> str | None:
    """Opens a Windows file dialog for an .xlsx file. Returns its path, or None if cancelled."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError as error:
        raise SettingsError("The file dialog isn't available on this computer. Paste the path instead.") from error

    current = Path(current_path) if current_path else None
    initial_folder = current.parent if current is not None and current.parent.is_dir() else Path.home()
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes("-topmost", True)  # In front of the browser.
        selected = filedialog.askopenfilename(
            parent=root,
            title="Select the master data workbook",
            initialdir=str(initial_folder),
            filetypes=[("Excel workbook", "*.xlsx")],
        )
    finally:
        root.destroy()
    return str(Path(selected)) if selected else None


class SettingsRequestHandler(BaseHTTPRequestHandler):
    """Serves the settings pages and the API they use."""

    server_version = "SettingsEditor"

    def __init__(self, *args, files: ConfigFiles, page: str, pages_folder: Path, **kwargs):
        self.files = files
        self.page = page
        self.pages_folder = pages_folder
        super().__init__(*args, **kwargs)

    def _get_routes(self) -> dict[str, Callable[[], dict[str, Any]]]:
        return {
            "/api/server-config": lambda: sections.read_server_settings(self.files),
            "/api/client-config": lambda: sections.read_client_settings(self.files),
            "/api/brand-config": lambda: sections.read_brand_settings(self.files),
        }

    def _post_routes(self) -> dict[str, Callable[[Any], dict[str, Any]]]:
        return {
            "/api/server-config": lambda body: sections.save_server_settings(self.files, body),
            "/api/brand-config": lambda body: sections.save_brand_settings(self.files, body),
            "/api/client-config/master-data": lambda body: sections.save_master_data(self.files, body),
            "/api/client-config/group-models": lambda body: sections.save_group_models(self.files, body),
            "/api/client-config/servers": lambda body: sections.save_servers(self.files, body),
            "/api/browse-excel": lambda body: {
                "ok": True,
                "path": browse_for_excel_file(body.get("current_path", "") if isinstance(body, dict) else ""),
            },
        }

    def do_GET(self):
        if not self._is_own_host():
            return
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._send_file(self.page)
        elif path in self._get_routes():
            self._run(self._get_routes()[path])
        else:
            self._send_file(path.lstrip("/"))

    def do_POST(self):
        if not self._is_own_host() or not self._is_own_page():
            return
        path = self.path.split("?", 1)[0]
        routes = self._post_routes()
        if path not in routes:
            self._send_json({"ok": False, "error": "Not found."}, HTTPStatus.NOT_FOUND)
            return
        body = self._read_json_body()
        if body is not None:
            self._run(lambda: routes[path](body))

    # Requests from other websites are refused, so they can't change the config.
    def _allowed_hosts(self) -> set[str]:
        port = self.server.server_address[1]
        return {f"{EDITOR_HOST}:{port}", f"localhost:{port}"}

    def _is_own_host(self) -> bool:
        if self.headers.get("Host", "") in self._allowed_hosts():
            return True
        self._send_json({"ok": False, "error": "Unknown host."}, HTTPStatus.FORBIDDEN)
        return False

    def _is_own_page(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is not None and origin not in {f"http://{host}" for host in self._allowed_hosts()}:
            self._send_json({"ok": False, "error": "Requests from other pages are refused."}, HTTPStatus.FORBIDDEN)
            return False
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self._send_json({"ok": False, "error": "Expected JSON."}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return False
        return True

    def _read_json_body(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_json({"ok": False, "error": "The request is too large."}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8") or "null")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json({"ok": False, "error": "The request isn't valid JSON."}, HTTPStatus.BAD_REQUEST)
            return None

    def _run(self, action) -> None:
        """Runs an API action. Expected problems are shown on the page as a message."""
        try:
            result = action()
        except SettingsError as error:
            result = {"ok": False, "error": str(error)}
        except OSError as error:
            result = {"ok": False, "error": f"The file couldn't be saved: {error}"}
        self._send_json(result)

    def _send_file(self, name: str) -> None:
        """Sends one file of the settings folder. Only files directly in it can be read."""
        try:
            available = {path.name: path for path in self.pages_folder.iterdir() if path.is_file()}
        except OSError:
            available = {}
        path = available.get(name)
        if path is None or path.suffix not in CONTENT_TYPES:
            self._send_json({"ok": False, "error": f"{name} isn't in {self.pages_folder}."}, HTTPStatus.NOT_FOUND)
            return
        self._send(path.read_bytes(), CONTENT_TYPES[path.suffix])

    def _send_json(self, data: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status)

    def _send(self, content: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args) -> None:
        # Only saves are printed, so the terminal shows what was saved.
        if self.command == "POST":
            print(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


def create_settings_server(
    page: str,
    port: int | None = None,
    config_folder: Path = CONFIG_FOLDER,
    project_root: Path = PROJECT_ROOT,
    pages_folder: Path = PAGES_FOLDER,
) -> HTTPServer:
    """Returns the server of one settings page ("server", "client" or "brand"), on 127.0.0.1.

    It answers one request at a time, so the file dialog runs on the server's own thread.
    """
    page_file, default_port = PAGES[page]
    handler = partial(
        SettingsRequestHandler,
        files=ConfigFiles(config_folder, project_root),
        page=page_file,
        pages_folder=pages_folder,
    )
    return HTTPServer((EDITOR_HOST, default_port if port is None else port), handler)
