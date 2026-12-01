"""SQL for the `devices` table."""
import sqlite3
from typing import Optional

from models.Device import Device

_COLUMNS = ("name", "serial_code", "ip_address", "port", "plant", "building", "unit", "bagian", "certificate")


def row_to_device(row: sqlite3.Row) -> Device:
    """Device from a `devices` row."""
    return Device(id=row["id"], **{column: row[column] for column in _COLUMNS if row[column] is not None})


def list_devices(connection: sqlite3.Connection) -> list:
    """All devices, by id."""
    return [row_to_device(row) for row in connection.execute("SELECT * FROM devices ORDER BY id")]


def find_device_by_serial_code(connection: sqlite3.Connection, serial_code: str) -> Optional[Device]:
    row = connection.execute(
        "SELECT * FROM devices WHERE serial_code = ? COLLATE NOCASE", (serial_code,)
    ).fetchone()
    return row_to_device(row) if row else None


def save_device(connection: sqlite3.Connection, device: Device) -> int:
    """INSERT (id None) or UPDATE the device; returns its id."""
    values = device.to_dict()
    data = [values[column] for column in _COLUMNS]
    if device.id is None:
        cursor = connection.execute(
            f"INSERT INTO devices ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' for _ in _COLUMNS)})", data
        )
        return cursor.lastrowid
    connection.execute(
        f"UPDATE devices SET {', '.join(f'{column} = ?' for column in _COLUMNS)} WHERE id = ?",
        [*data, device.id],
    )
    return device.id
