import sqlite3
from typing import Optional

from models.Device import Device

_COLUMNS = ("name", "serial_code", "mac_address", "port", "plant", "building", "unit", "bagian", "certificate",
            "last_response_id")


def row_to_device(row: sqlite3.Row) -> Device:
    return Device(id=row["id"], **{column: row[column] for column in _COLUMNS if row[column] is not None})


def list_devices(connection: sqlite3.Connection) -> list:
    return [row_to_device(row) for row in connection.execute("SELECT * FROM devices ORDER BY id")]


def find_device_by_serial_code(connection: sqlite3.Connection, serial_code: str) -> Optional[Device]:
    row = connection.execute(
        "SELECT * FROM devices WHERE serial_code = ? COLLATE NOCASE", (serial_code,)
    ).fetchone()
    return row_to_device(row) if row else None


def save_device(connection: sqlite3.Connection, device: Device) -> int:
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


def get_last_response_id(connection: sqlite3.Connection, device_id: int) -> Optional[str]:
    row = connection.execute("SELECT last_response_id FROM devices WHERE id = ?", (device_id,)).fetchone()
    if row is None or row["last_response_id"] is None or not str(row["last_response_id"]).strip():
        return None
    return str(row["last_response_id"]).strip()


def set_last_response_id(connection: sqlite3.Connection, device_id: int, value: Optional[str]) -> None:
    updated = connection.execute(
        "UPDATE devices SET last_response_id = ? WHERE id = ?", (value, device_id)
    ).rowcount
    if not updated:
        raise sqlite3.IntegrityError(f"device #{device_id} no longer exists")
