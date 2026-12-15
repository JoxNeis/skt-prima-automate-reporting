import logging
import sys
import textwrap
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

from utils.terminal import LOCK, clean, enable_ansi, fit, pad, paint, record_style, terminal_size, text_width

LOG_HISTORY = 1000
REDRAW_SECONDS = 0.5
POLL_SECONDS = 0.1
MIN_LOG_ROWS = 4
TIME_WIDTH, LAST_ID_WIDTH = 8, 12
SCROLL_KEYS = {"H": "up", "P": "down", "I": "page_up", "Q": "page_down", "G": "home", "O": "end"}

_active: Optional["Dashboard"] = None
_context = {"device": "", "last_id": ""}


def active_dashboard() -> Optional["Dashboard"]:
    return _active


def log_context(device: Optional[str] = None, last_id: Optional[str] = None) -> None:
    with LOCK:
        if device is not None:
            _context["device"] = clean(device)
        if last_id is not None:
            _context["last_id"] = clean(last_id)


@dataclass(frozen=True)
class LogEntry:
    time: str
    device: str
    last_id: str
    style: str
    lines: tuple
    formatted: str


class Dashboard:
    def __init__(self, title: str, header: Callable[[int], list], stream=None) -> None:
        self.title = title
        self.header = header
        self.stream = stream or sys.stderr
        self.enabled = enable_ansi(self.stream)
        self.bar = None
        self._entries: deque = deque(maxlen=LOG_HISTORY)
        self._scroll = 0
        self._page = MIN_LOG_ROWS
        self._changed = threading.Event()
        self._closing = threading.Event()
        self._thread = threading.Thread(target=self._redraw_loop, name="dashboard", daemon=True)

    def __enter__(self) -> "Dashboard":
        global _active
        if self.enabled:
            with LOCK:
                _active = self
                self.stream.write("\x1b[?1049h\x1b[?25l")
                self._draw()
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        global _active
        if not self.enabled:
            return
        self._closing.set()
        self._changed.set()
        self._thread.join()
        with LOCK:
            _active = None
            self.stream.write("\x1b[?25h\x1b[?1049l")
            for entry in self._entries:
                self.stream.write(entry.formatted + "\n")
            self.stream.flush()

    def refresh(self) -> None:
        self._changed.set()

    def add_log(self, record: logging.LogRecord, formatted: str) -> None:
        lines = record.getMessage().splitlines() or [""]
        if record.levelno >= logging.WARNING:
            lines[0] = f"{record.levelname}: {lines[0]}"
        if record.exc_text:
            lines += record.exc_text.splitlines()
        with LOCK:
            self._entries.append(LogEntry(
                time.strftime("%H:%M:%S", time.localtime(record.created)),
                _context["device"], _context["last_id"], record_style(record),
                tuple(clean(line) for line in lines), formatted,
            ))
        self.refresh()

    def _redraw_loop(self) -> None:
        last = 0.0
        while not self._closing.is_set():
            changed = self._changed.wait(POLL_SECONDS)
            if self._read_keys() or changed or time.monotonic() - last >= REDRAW_SECONDS:
                self._changed.clear()
                last = time.monotonic()
                try:
                    with LOCK:
                        self._draw()
                except (OSError, ValueError):
                    return

    def _draw(self) -> None:
        width, height = terminal_size(self.stream)
        lines = [line + "\x1b[K" if text_width(line) < width else fit(line, width)
                 for line in self.frame(width, height)]
        self.stream.write("\x1b[H" + "\n".join(lines) + "\x1b[J")
        self.stream.flush()

    def frame(self, width: int, height: int) -> list:
        hint = "Ctrl+C to stop "
        top = [pad(" " + paint(self.title, "bold"), width - len(hint)) + paint(hint, "dim")]
        bottom = [_rule("Progress", width), *self._bar_lines(width)]
        top += self.header(max(min(height // 2, height - len(bottom) - MIN_LOG_ROWS - 3), 1))
        rows = max(height - len(top) - len(bottom) - 2, 0)
        shown = self._log_rows(width, rows)
        hint = f"scrolled up {self._scroll}, End for the newest" if self._scroll else "PgUp/PgDn to scroll"
        device_width = _device_width(width)
        names = f" {'TIME':<{TIME_WIDTH}} {'DEVICE':<{device_width}} {'LAST ID':<{LAST_ID_WIDTH}} MESSAGE"
        frame = [*top, _rule("Log", width, hint), paint(names, "dim"), *shown,
                 *[""] * (rows - len(shown)), *bottom]
        return frame[:height]

    def _bar_lines(self, width: int) -> list:
        return self.bar.panel_lines(width) if self.bar is not None else [paint(" Nothing running", "dim"), ""]

    def _log_rows(self, width: int, count: int) -> list:
        self._page = max(count - 1, 1)
        rows: list = []
        for entry in reversed(self._entries):
            rows[:0] = _entry_rows(entry, width)
            if len(rows) >= count + self._scroll:
                break
        self._scroll = min(self._scroll, max(len(rows) - count, 0))
        end = len(rows) - self._scroll
        return rows[max(end - count, 0):end]

    def _read_keys(self) -> bool:
        try:
            import msvcrt
        except ImportError:
            return False
        moved = False
        while msvcrt.kbhit():
            key = msvcrt.getwch()
            if key == "\x03":
                import _thread
                _thread.interrupt_main()
            if key not in ("\x00", "\xe0"):
                continue
            action = SCROLL_KEYS.get(msvcrt.getwch())
            if action is None:
                continue
            with LOCK:
                step = {"up": 1, "down": -1, "page_up": self._page, "page_down": -self._page,
                        "home": LOG_HISTORY * 100, "end": -self._scroll}[action]
                self._scroll = max(self._scroll + step, 0)
            moved = True
        return moved


def _device_width(width: int) -> int:
    return max(8, min(26, width // 5))


def _entry_rows(entry: LogEntry, width: int) -> list:
    device_width = _device_width(width)
    indent = 1 + TIME_WIDTH + 1 + device_width + 1 + LAST_ID_WIDTH + 1
    rows = []
    for number, line in enumerate(entry.lines):
        style = entry.style if number == 0 else "dim"
        rows += [paint(part, style)
                 for part in textwrap.wrap(line, max(width - indent, 10), break_on_hyphens=False) or [""]]
    first = (f" {paint(entry.time, 'dim')} {pad(entry.device or '-', device_width)} "
             f"{pad(entry.last_id or '-', LAST_ID_WIDTH)} ")
    return [(first if number == 0 else " " * indent) + row for number, row in enumerate(rows)]


def _rule(name: str, width: int, hint: str = "") -> str:
    right = f" {hint} ──" if hint else ""
    left = f"── {name} "
    return paint(left + "─" * max(width - text_width(left) - text_width(right), 0) + right, "dim")
