"""The small web server behind the settings page. Only reachable from this PC (127.0.0.1), and
requests from other websites are refused, so they can't change the settings.

Kept identical in the client and server packages.
"""
import json
import logging
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

from web.crud import Crud, SettingsError

log = logging.getLogger(__name__)

PAGES_DIR = Path(__file__).resolve().parent / "pages"
INDEX_PAGE = "settings.html"
MAX_REQUEST_BYTES = 2 * 1024 * 1024
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}


class Download:
    """A file the page downloads: returned by a GET route."""

    def __init__(self, content: bytes, file_name: str, content_type: str = "application/json") -> None:
        self.content, self.file_name, self.content_type = content, file_name, content_type


class SettingsRequestHandler(BaseHTTPRequestHandler):
    server_version = "SettingsPage"

    def __init__(self, *args, crud: Crud, title: str, get_routes: dict, post_routes: dict, **kwargs):
        self.crud = crud
        self.title = title
        self.extra_get = get_routes
        self.extra_post = post_routes
        super().__init__(*args, **kwargs)

    # region ROUTES
    def do_GET(self) -> None:
        if not self._is_own_host():
            return
        url = urlsplit(self.path)
        query = {key: values[-1] for key, values in parse_qs(url.query).items()}
        if url.path == "/":
            self._send_file(INDEX_PAGE)
        elif url.path == "/api/schema":
            self._run(lambda: {"ok": True, "title": self.title, **self.crud.schema()})
        elif url.path == "/api/rows":
            self._run(lambda: {"ok": True, "rows": self.crud.rows(query.get("table"))})
        elif url.path in self.extra_get:
            self._run(lambda: self.extra_get[url.path](query))
        else:
            self._send_file(url.path.lstrip("/"))

    def do_POST(self) -> None:
        if not self._is_own_host() or not self._is_own_page():
            return
        path = urlsplit(self.path).path
        routes: dict = {
            "/api/save": lambda body: self.crud.save(body.get("table"), body.get("row")),
            "/api/delete": lambda body: self.crud.delete(body.get("table"), body.get("id")),
            **self.extra_post,
        }
        if path not in routes:
            self._send_json({"ok": False, "error": "Not found."}, HTTPStatus.NOT_FOUND)
            return
        body = self._read_json_body()
        if body is not None:
            self._run(lambda: routes[path](body if isinstance(body, dict) else {}))
    # endregion

    # region SECURITY
    def _allowed_hosts(self) -> set:
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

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
    # endregion

    # region IO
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

    def _run(self, action: Callable[[], Any]) -> None:
        """Run an API action. Expected problems are shown on the page as a message."""
        try:
            result = action()
        except SettingsError as error:
            result = {"ok": False, "error": str(error)}
        except Exception as error:  # noqa: BLE001 - shown to the local user, logged in full
            log.exception("SETTINGS_PAGE_ERROR")
            result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
        if isinstance(result, Download):
            self._send(result.content, result.content_type, headers={
                "Content-Disposition": f'attachment; filename="{result.file_name}"',
            })
        else:
            self._send_json(result)

    def _send_file(self, name: str) -> None:
        """Send one file of the pages folder. Only files directly in it can be read."""
        available = {path.name: path for path in PAGES_DIR.iterdir() if path.is_file()}
        path = available.get(name)
        if path is None or path.suffix not in CONTENT_TYPES:
            self._send_json({"ok": False, "error": f"{name} not found."}, HTTPStatus.NOT_FOUND)
            return
        self._send(path.read_bytes(), CONTENT_TYPES[path.suffix])

    def _send_json(self, data: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    def _send(self, content: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK, headers: dict = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args) -> None:
        if self.command == "POST":
            log.info("%s %s -> %s", self.command, self.path, args[1] if len(args) > 1 else "")
    # endregion


def create_web_server(host: str, port: int, crud: Crud, title: str,
                      get_routes: dict = None, post_routes: dict = None) -> ThreadingHTTPServer:
    """The settings page server on host:port (use 127.0.0.1)."""
    handler = partial(
        SettingsRequestHandler, crud=crud, title=title,
        get_routes=get_routes or {}, post_routes=post_routes or {},
    )
    return ThreadingHTTPServer((host, port), handler)
