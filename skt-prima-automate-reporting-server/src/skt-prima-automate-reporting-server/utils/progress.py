"""Console progress bars for the long-running steps, kept below the log lines.

    with ProgressBar("[1/3] GEDUNG 14", ["Connecting", "Calculating", ...]) as bar:
        bar.start("Connecting", "10.0.0.5:5000")
        bar.start("Calculating")
        bar.detail("12/40 samples", 12, 40)     # fills part of the current step

In a console the bar is redrawn on one line:
    [1/3] GEDUNG 14 [#########---------------]  38% 3/8 Calculating | 12/40 samples
When the output is not a console (Task Scheduler, redirected to a file) each step is printed
once as a plain line instead. Log lines printed through configure_logging() appear above the
bar without breaking it. Kept identical in the client and server packages.
"""
import logging
import shutil
import sys
import threading
import time
from typing import Optional, Sequence

BAR_WIDTH = 24
_lock = threading.RLock()
_active: Optional["ProgressBar"] = None


def _is_console(stream) -> bool:
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class ProgressBar:
    """A bar over named steps. Use as a context manager; it closes as done, or as stopped on an error."""

    def __init__(self, label: str, steps: Sequence[str], stream=None) -> None:
        self.label = label
        self.steps = list(steps)
        self.stream = stream or sys.stderr
        self.interactive = _is_console(self.stream)
        self._index = -1          # current step; -1 before the first
        self._fraction = 0.0      # part of the current step done
        self._detail = ""
        self._started = time.monotonic()
        self._closed = False
        self._drawn_length = 0

    # region API
    def __enter__(self) -> "ProgressBar":
        global _active
        with _lock:
            _active = self
            if self.interactive:
                self._draw()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if exc_type is None:
            self.close()
        else:
            self.close(ok=False, message=f"stopped at {self._step_name()}: {exc_type.__name__}")

    def start(self, step: str, detail: str = "") -> None:
        """Begin `step` (a name in steps). Steps before it count as done, so skipped steps are fine."""
        with _lock:
            self._index = self.steps.index(step)
            self._fraction = 0.0
            self._detail = detail
            if self.interactive:
                self._draw()
            else:
                suffix = f" - {detail}" if detail else ""
                self._write_line(f"{self.label}: [{self._index + 1}/{len(self.steps)}] {step}{suffix}")

    def detail(self, text: str, done: Optional[float] = None, total: Optional[float] = None) -> None:
        """Change the current step's detail; with done/total, fill that part of the step."""
        with _lock:
            self._detail = text
            if done is not None and total:
                self._fraction = max(0.0, min(float(done) / float(total), 1.0))
            if self.interactive:
                self._draw()

    def close(self, ok: bool = True, message: str = "") -> None:
        """Finish the bar (full when ok) and move to a new line."""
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
            if self.interactive:
                self._draw(final=True)
                self.stream.write("\n")
                self.stream.flush()
            else:
                self._write_line(f"{self.label}: {text}")
            if _active is self:
                _active = None
    # endregion

    # region DRAWING
    def _step_name(self) -> str:
        if 0 <= self._index < len(self.steps):
            return self.steps[self._index]
        return "start" if self._index < 0 else "end"

    def _render(self, final: bool = False) -> str:
        total = max(len(self.steps), 1)
        done = min(max(self._index, 0) + self._fraction, total) if self._index < total else total
        filled = int(BAR_WIDTH * done / total)
        bar = "#" * filled + "-" * (BAR_WIDTH - filled)
        position = "" if final else f" {min(self._index + 1, total)}/{total} {self._step_name()}"
        detail = f" | {self._detail}" if self._detail else ""
        line = f"{self.label} [{bar}] {int(100 * done / total):3d}%{position}{detail}"
        width = max(shutil.get_terminal_size((100, 20)).columns - 1, 20)
        return line if len(line) <= width else line[: width - 3] + "..."

    def _draw(self, final: bool = False) -> None:
        line = self._render(final)
        padding = " " * max(self._drawn_length - len(line), 0)
        self.stream.write("\r" + line + padding)
        self.stream.flush()
        self._drawn_length = len(line)

    def clear(self) -> None:
        """Erase the bar's line (before a log line is printed)."""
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
    # endregion


class NullProgress:
    """Stands in for a ProgressBar where none is shown (tests, the settings page)."""

    def start(self, step: str, detail: str = "") -> None:
        pass

    def detail(self, text: str, done: Optional[float] = None, total: Optional[float] = None) -> None:
        pass


NULL_PROGRESS = NullProgress()


class ProgressLogHandler(logging.StreamHandler):
    """A log handler that prints above the active progress bar, then redraws it."""

    def emit(self, record: logging.LogRecord) -> None:
        with _lock:
            bar = _active
            if bar is not None and bar.stream is self.stream:
                bar.clear()
            super().emit(record)
            if bar is not None and bar.stream is self.stream:
                bar.redraw()


def configure_logging(level: int = logging.INFO,
                      fmt: str = "%(asctime)s %(levelname)s %(name)s: %(message)s") -> None:
    """Log to stderr through ProgressLogHandler (instead of logging.basicConfig)."""
    handler = ProgressLogHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(fmt))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)


def byte_progress(bar, unit_label: str):
    """A (done, total) callback showing transferred bytes in the bar's current step."""
    def update(done: int, total: int) -> None:
        bar.detail(f"{unit_label} {_size(done)} / {_size(total)}", done, total)
    return update


def _size(count: int) -> str:
    for unit in ("B", "KB", "MB"):
        if count < 1024 or unit == "MB":
            return f"{count:.0f} {unit}" if unit == "B" else f"{count:.1f} {unit}"
        count /= 1024
    return f"{count:.1f} MB"
