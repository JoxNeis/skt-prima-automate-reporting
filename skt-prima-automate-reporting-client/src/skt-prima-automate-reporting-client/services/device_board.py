import time

from services.fetch_service import (
    DEVICE_CONNECTED,
    DEVICE_CONNECTING,
    DEVICE_DELIVERED,
    DEVICE_FAILED,
    DEVICE_WAITING,
)
from utils.terminal import clean, pad, paint

STYLES = {DEVICE_WAITING: "dim", DEVICE_CONNECTING: "warning", DEVICE_CONNECTED: "success",
          DEVICE_DELIVERED: "success", DEVICE_FAILED: "error"}
NAME_WIDTH, STATUS_WIDTH = 36, 11


class DeviceBoard:
    def __init__(self) -> None:
        self._rows: dict = {}
        self._current = None
        self._started = time.monotonic()

    def show(self, device, status: str, detail: str = "") -> None:
        name = device.name or device.serial_code or f"#{device.id}"
        self._rows = {**self._rows, device.id: (clean(name), status, clean(detail))}
        if status != DEVICE_WAITING:
            self._current = device.id

    def header(self, max_lines: int) -> list:
        rows, current = self._rows, self._current
        statuses = [status for _, status, _ in rows.values()]
        delivered, failed = statuses.count(DEVICE_DELIVERED), statuses.count(DEVICE_FAILED)
        minutes, seconds = divmod(int(time.monotonic() - self._started), 60)
        totals = [f"Devices {delivered + failed}/{len(rows)} finished",
                  paint(f"{delivered} delivered", "success" if delivered else ""),
                  paint(f"{failed} failed", "error" if failed else ""),
                  f"Elapsed {minutes:02d}:{seconds:02d}"]

        room = max(max_lines - 1, 0)
        ids = list(rows)
        first = 0
        if len(ids) > room:
            position = ids.index(current) if current in rows else 0
            first = min(max(position - room // 2, 0), len(ids) - room)
            totals.append(f"showing {first + 1}-{first + room}")
        return [" " + "   ".join(totals), *(self._line(*rows[key]) for key in ids[first:first + room])]

    @staticmethod
    def _line(name: str, status: str, detail: str) -> str:
        style = STYLES[status]
        return (f" {paint('●', style)} {pad(name, NAME_WIDTH)} {paint(pad(status, STATUS_WIDTH), style)} "
                f"{paint(detail, 'error' if status == DEVICE_FAILED else 'dim')}")
