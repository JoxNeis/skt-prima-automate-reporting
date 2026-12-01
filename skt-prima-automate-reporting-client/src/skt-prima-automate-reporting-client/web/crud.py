"""Generic create / read / update / delete of SQLite tables for the settings page.

Each table is described by a TableDef (columns, types, validation); the page builds its grids
and forms from schema(). Kept identical in the client and server packages.
"""
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Optional


class SettingsError(Exception):
    """Shown on the page as a message."""


@dataclass(frozen=True)
class Column:
    name: str
    label: str
    type: str = "text"  # text | int | real | date | textarea | select | password
    required: bool = False
    options: Optional[Callable[[sqlite3.Connection], list]] = None  # [(value, label)] for select
    note: str = ""
    in_grid: bool = True
    readonly: bool = False


@dataclass(frozen=True)
class TableDef:
    name: str
    label: str
    columns: tuple
    note: str = ""
    order_by: str = "id"
    can_create: bool = True
    can_edit: bool = True
    can_delete: bool = True
    # validate(row) -> row: raise ValueError/SettingsError, or return the cleaned row
    validate: Optional[Callable[[dict], dict]] = None
    # to_display(row) -> row shown on the page (e.g. mask a password)
    to_display: Optional[Callable[[dict], dict]] = None
    # before_save(row, existing row or None) -> row stored (e.g. encrypt a password)
    before_save: Optional[Callable[[dict, Optional[dict]], dict]] = None


@dataclass
class Crud:
    connect: Callable[[], sqlite3.Connection]
    tables: list
    parse_real: Callable[[Any], float] = float
    actions: list = field(default_factory=list)  # [{"id", "label", "kind": post|download|upload, "endpoint", "note"}]

    # region READ
    def schema(self) -> dict:
        with closing(self.connect()) as connection:
            return {
                "tables": [
                    {
                        "name": table.name,
                        "label": table.label,
                        "note": table.note,
                        "can_create": table.can_create,
                        "can_edit": table.can_edit,
                        "can_delete": table.can_delete,
                        "columns": [
                            {
                                "name": column.name,
                                "label": column.label,
                                "type": column.type,
                                "required": column.required,
                                "note": column.note,
                                "in_grid": column.in_grid,
                                "readonly": column.readonly,
                                "options": [
                                    {"value": value, "label": label}
                                    for value, label in (column.options(connection) if column.options else [])
                                ],
                            }
                            for column in table.columns
                        ],
                    }
                    for table in self.tables
                ],
                "actions": self.actions,
            }

    def rows(self, table_name: str) -> list:
        table = self._table(table_name)
        names = ["id", *(column.name for column in table.columns if column.name != "id")]
        with closing(self.connect()) as connection:
            rows = connection.execute(f"SELECT {', '.join(names)} FROM {table.name} ORDER BY {table.order_by}")
            result = [dict(row) for row in rows]
        return [table.to_display(row) if table.to_display else row for row in result]
    # endregion

    # region WRITE
    def save(self, table_name: str, values: Any) -> dict:
        table = self._table(table_name)
        if not isinstance(values, dict):
            raise SettingsError("Expected the row's values.")
        row_id = values.get("_id")  # the row being edited; None for a new row
        if row_id in ("", None):
            row_id = None
            if not table.can_create:
                raise SettingsError(f"New rows can't be added to {table.label}.")
        elif not table.can_edit:
            raise SettingsError(f"{table.label} can't be changed here.")
        row = {}
        for column in table.columns:
            if column.readonly:
                continue
            row[column.name] = self._coerce(column, values.get(column.name))
        if table.validate:
            try:
                row = table.validate(dict(row)) or row
            except ValueError as error:
                raise SettingsError(humanize_error(error)) from error

        with closing(self.connect()) as connection:
            existing = None
            if row_id is not None:
                found = connection.execute(f"SELECT * FROM {table.name} WHERE id = ?", (row_id,)).fetchone()
                if found is None:
                    raise SettingsError("That row no longer exists. Reload the page.")
                existing = dict(found)
            if table.before_save:
                row = table.before_save(row, existing)
            try:
                if row_id is None:
                    cursor = connection.execute(
                        f"INSERT INTO {table.name} ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})",
                        list(row.values()),
                    )
                    row_id = cursor.lastrowid
                else:
                    connection.execute(
                        f"UPDATE {table.name} SET {', '.join(f'{name} = ?' for name in row)} WHERE id = ?",
                        [*row.values(), row_id],
                    )
            except sqlite3.IntegrityError as error:
                raise SettingsError(describe_integrity_error(error)) from error
        return {"ok": True, "id": row.get("id", row_id)}

    def delete(self, table_name: str, row_id: Any) -> dict:
        table = self._table(table_name)
        if not table.can_delete:
            raise SettingsError(f"Rows of {table.label} can't be deleted here.")
        with closing(self.connect()) as connection:
            try:
                deleted = connection.execute(f"DELETE FROM {table.name} WHERE id = ?", (row_id,)).rowcount
            except sqlite3.IntegrityError as error:
                raise SettingsError("Not deleted: other rows still use it (change or delete those first).") from error
        if not deleted:
            raise SettingsError("That row no longer exists. Reload the page.")
        return {"ok": True}
    # endregion

    # region UTILS
    def _table(self, name: Any) -> TableDef:
        for table in self.tables:
            if table.name == name:
                return table
        raise SettingsError(f"Unknown table {name!r}.")

    def _coerce(self, column: Column, value: Any) -> Any:
        """Page value -> stored value. Blank -> None. Raises SettingsError naming the column."""
        if isinstance(value, str):
            value = value.strip() if column.type != "textarea" else value.strip("\r\n ")
        if value in ("", None):
            if column.required:
                raise SettingsError(f"{column.label} is required.")
            # Blank text is stored as '' (text columns are NOT NULL DEFAULT ''); other types as NULL.
            return "" if column.type in ("text", "textarea", "password") else None
        try:
            if column.type in ("int", "select") and (column.type == "int" or str(value).lstrip("-").isdigit()):
                number = float(value)
                if not number.is_integer():
                    raise ValueError
                return int(number)
            if column.type == "real":
                return self.parse_real(float(str(value).replace(",", ".")))
            if column.type == "date":
                return date.fromisoformat(str(value)).isoformat()
        except (TypeError, ValueError) as error:
            kind = {"int": "a whole number", "select": "one of the choices", "real": "a number",
                    "date": "a date (YYYY-MM-DD)"}[column.type]
            raise SettingsError(f"{column.label} must be {kind}, not {value!r}.") from error
        return str(value)
    # endregion


def humanize_error(error: Exception) -> str:
    """"Device.NonValidIpAddress" -> "Invalid ip address"; other messages unchanged."""
    text = str(error)
    match = re.fullmatch(r"\w+\.NonValid(\w+)", text)
    if not match:
        return text
    words = re.sub(r"(?<!^)(?=[A-Z])", " ", match[1]).lower()
    return f"Invalid {words}."


def describe_integrity_error(error: sqlite3.IntegrityError) -> str:
    text = str(error)
    if "FOREIGN KEY" in text:
        return "Not saved: it refers to a row that doesn't exist, or other rows still use it (delete those first)."
    if "UNIQUE" in text:
        column = text.rsplit(".", 1)[-1]
        return f"Not saved: another row already has this {column.replace('_', ' ')}."
    if "CHECK" in text:
        return f"Not saved: a value is out of range ({text})."
    if "NOT NULL" in text:
        return f"Not saved: {text.rsplit('.', 1)[-1].replace('_', ' ')} is required."
    return f"Not saved: {text}"


def options_query(sql: str) -> Callable[[sqlite3.Connection], list]:
    """Select options from `sql` returning (value, label) rows."""
    def load(connection: sqlite3.Connection) -> list:
        return [(row[0], row[1]) for row in connection.execute(sql)]
    return load
