import logging
import sys
import time
from typing import Callable, Optional, Sequence

from utils.dashboard import active_dashboard
from utils.terminal import LOCK as _lock
from utils.terminal import ColorFormatter, clean, enable_ansi, fit, is_console, paint, painter, terminal_size, text_width

BAR_WIDTH = 24
_active: Optional["ProgressBar"] = None


class ProgressBar:
    def __init__(self, label: str, steps: Sequence[str], stream=None,
                 on_step: Optional[Callable[[str], None]] = None) -> None:
        self.label = label
        self.steps = list(steps)
        self.stream = stream or sys.stderr
        self.interactive = is_console(self.stream)
        self._paint = painter(self.stream)
        self._on_step = on_step
        self._style = "accent"
        self._index = -1
        self._fraction = 0.0
        self._detail = ""
        self._started = time.monotonic()
        self._closed = False
        self._drawn_length = 0

    def __enter__(self) -> "ProgressBar":
        global _active
        with _lock:
            _active = self
            dashboard = active_dashboard()
            if dashboard is not None:
                dashboard.bar = self
            if self.interactive:
                self._draw()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is None:
            self.close()
        else:
            self.close(ok=False, message=f"stopped at {self._step_name()}: {exc_type.__name__}")

    def start(self, step: str, detail: str = "") -> None:
        with _lock:
            self._index = self.steps.index(step)
            self._fraction = 0.0
            self._detail = detail
            if self._on_step is not None:
                self._on_step(step)
            if self.interactive:
                self._draw()
            else:
                suffix = f" - {detail}" if detail else ""
                self._write_line(f"{self.label}: [{self._index + 1}/{len(self.steps)}] {step}{suffix}")

    def detail(self, text: str, done: Optional[float] = None, total: Optional[float] = None) -> None:
        with _lock:
            self._detail = text
            if done is not None and total:
                self._fraction = max(0.0, min(float(done) / float(total), 1.0))
            if self.interactive:
                self._draw()

    def close(self, ok: bool = True, message: str = "") -> None:
        global _active
        with _lock:
            if self._closed:
                return
            self._closed = True
            elapsed = time.monotonic() - self._started
            text = f"{message or ('done' if ok else 'stopped')} ({elapsed:.1f}s)"
            if ok:
                self._index, self._fraction = len(self.steps), 0.0
            self._detail = text
            self._style = "success" if ok else "error"
            if self.interactive:
                self._draw()
                if active_dashboard() is None:
                    self.stream.write("\n")
                    self.stream.flush()
            else:
                self._write_line(f"{self.label}: {text}")
            if _active is self:
                _active = None

    def _step_name(self) -> str:
        if 0 <= self._index < len(self.steps):
            return self.steps[self._index]
        return "start" if self._index < 0 else "end"

    def _done(self) -> float:
        total = max(len(self.steps), 1)
        done = min(max(self._index, 0) + self._fraction, total) if self._index < total else total
        return done / total

    def _position(self) -> str:
        total = max(len(self.steps), 1)
        return "" if self._closed else f"{min(self._index + 1, total)}/{total} {self._step_name()}"

    def _render(self) -> str:
        filled = int(BAR_WIDTH * self._done())
        bar = self._paint("#" * filled, self._style) + self._paint("-" * (BAR_WIDTH - filled), "dim")
        position = f" {self._position()}" if self._position() else ""
        detail = f" | {self._paint(clean(self._detail), self._style if self._closed else '')}" if self._detail else ""
        line = f"{clean(self.label)} [{bar}] {int(100 * self._done()):3d}%{position}{detail}"
        return fit(line, terminal_size(self.stream)[0] - 1)

    def panel_lines(self, width: int) -> list:
        detail = paint(clean(self._detail), self._style if self._closed else "dim")
        text = "  ".join(part for part in (paint(clean(self.label), "bold"), self._position(), detail) if part)
        room = max(width - 8, 10)
        filled = int(room * self._done())
        bar = paint("█" * filled, self._style) + paint("░" * (room - filled), "dim")
        return [f" {text}", f" {bar} {int(100 * self._done()):3d}%"]

    def _draw(self) -> None:
        dashboard = active_dashboard()
        if dashboard is not None:
            dashboard.refresh()
            return
        line = self._render()
        padding = " " * max(self._drawn_length - text_width(line), 0)
        self.stream.write("\r" + line + padding)
        self.stream.flush()
        self._drawn_length = text_width(line)

    def clear(self) -> None:
        if self.interactive and self._drawn_length:
            self.stream.write("\r" + " " * self._drawn_length + "\r")
            self.stream.flush()
            self._drawn_length = 0

    def redraw(self) -> None:
        if self.interactive and not self._closed:
            self._draw()

    def _write_line(self, text: str) -> None:
        self.stream.write(text + "\n")
        self.stream.flush()


class NullProgress:
    def start(self, step: str, detail: str = "") -> None:
        pass

    def detail(self, text: str, done: Optional[float] = None, total: Optional[float] = None) -> None:
        pass


NULL_PROGRESS = NullProgress()


class ProgressLogHandler(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        with _lock:
            dashboard = active_dashboard()
            if dashboard is not None:
                try:
                    formatted = self.format(record)
                    dashboard.add_log(record, formatted)
                except Exception:  # noqa: BLE001
                    self.handleError(record)
                return
            bar = _active
            if bar is not None and bar.stream is self.stream:
                bar.clear()
            super().emit(record)
            if bar is not None and bar.stream is self.stream:
                bar.redraw()


def configure_logging(level: int = logging.INFO,
                      fmt: str = "%(asctime)s %(levelname)s %(name)s: %(message)s") -> None:
    handler = ProgressLogHandler(sys.stderr)
    handler.setFormatter((ColorFormatter if enable_ansi(sys.stderr) else logging.Formatter)(fmt))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)


def byte_progress(bar, unit_label: str):
    def update(done: int, total: int) -> None:
        bar.detail(f"{unit_label} {_size(done)} / {_size(total)}", done, total)
    return update


def _size(count: int) -> str:
    for unit in ("B", "KB", "MB"):
        if count < 1024 or unit == "MB":
            return f"{count:.0f} {unit}" if unit == "B" else f"{count:.1f} {unit}"
        count /= 1024
    return f"{count:.1f} MB"
