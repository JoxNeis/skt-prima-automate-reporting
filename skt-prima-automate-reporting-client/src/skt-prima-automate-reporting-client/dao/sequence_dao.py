"""SQL for the `row_sequences` table: the last NNNN of each row UUID prefix (PLANT_UNIT_YYMMDD)."""
import sqlite3
from datetime import date


def last_numbers(connection: sqlite3.Connection, keys: set) -> dict:
    """{(plant, unit, report_date): last number} for the given keys (missing keys are 0)."""
    numbers = {key: 0 for key in keys}
    for plant, unit, report_date in keys:
        row = connection.execute(
            "SELECT last_number FROM row_sequences WHERE plant = ? AND unit = ? AND report_date = ?",
            (plant, unit, report_date.isoformat()),
        ).fetchone()
        if row is not None:
            numbers[(plant, unit, report_date)] = row["last_number"]
    return numbers


def save_last_numbers(connection: sqlite3.Connection, numbers: dict) -> None:
    """Insert or raise the last number of each (plant, unit, report_date); never lowers one."""
    for (plant, unit, report_date), number in numbers.items():
        connection.execute(
            "INSERT INTO row_sequences (plant, unit, report_date, last_number) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (plant, unit, report_date) DO UPDATE "
            "SET last_number = MAX(last_number, excluded.last_number)",
            (plant, unit, report_date.isoformat() if isinstance(report_date, date) else report_date, number),
        )
