import logging
import os
import re
import sys
import threading
import unicodedata

LOCK = threading.RLock()

LOG_SUCCESS = {"success": True}

_CODES = {"success": "32", "warning": "33", "error": "31", "dim": "90", "accent": "36", "bold": "1", "": "0"}
_ANSI = re.compile(r"(\x1b\[[0-9;]*m)")
_ENABLE_VIRTUAL_TERMINAL = 0x0004


def is_console(stream) -> bool:
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def enable_ansi(stream) -> bool:
    if not is_console(stream) or os.environ.get("NO_COLOR"):
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt
    try:
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
    except (OSError, ValueError):
        return False
    mode = ctypes.c_ulong()
    kernel = ctypes.windll.kernel32
    return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode))
                and kernel.SetConsoleMode(handle, mode.value | _ENABLE_VIRTUAL_TERMINAL))


def paint(text, style: str) -> str:
    return f"\x1b[{_CODES[style]}m{text}\x1b[0m" if style else str(text)


def painter(stream):
    return paint if enable_ansi(stream) else lambda text, style: str(text)


def clean(text) -> str:
    return "".join(char if char.isprintable() else " " for char in str(text))


def _cells(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in "WF" else 1


def text_width(text: str) -> int:
    return sum(_cells(char) for char in _ANSI.sub("", text))


def fit(text: str, width: int) -> str:
    if text_width(text) <= width:
        return text
    room = max(width - 3, 0)
    result, colored = [], False
    for part in _ANSI.split(text):
        if _ANSI.fullmatch(part):
            result.append(part)
            colored = True
            continue
        for char in part:
            if _cells(char) > room:
                return "".join(result) + "..."[:width] + ("\x1b[0m" if colored else "")
            room -= _cells(char)
            result.append(char)
    return "".join(result)


def pad(text: str, width: int) -> str:
    text = fit(text, width)
    return text + " " * (width - text_width(text))


def record_style(record: logging.LogRecord) -> str:
    if record.levelno >= logging.ERROR:
        return "error"
    if record.levelno >= logging.WARNING:
        return "warning"
    return "success" if getattr(record, "success", False) else ""


class ColorFormatter(logging.Formatter):
    def formatMessage(self, record: logging.LogRecord) -> str:
        style = record_style(record)
        return (f"{paint(record.asctime, 'dim')} {paint(record.levelname, style)} "
                f"{paint(record.name + ':', 'dim')} {paint(record.message, style)}")


def terminal_size(stream=None) -> tuple:
    try:
        size = os.get_terminal_size((stream or sys.stderr).fileno())
        return max(size.columns, 20), max(size.lines, 8)
    except (AttributeError, OSError, ValueError):
        return 100, 30
