"""Load seed CSVs (SEEDS_DIR) that are not recorded in `seeds`.

A seed file is named <yyyy>_<mm>_<dd>_<table>.csv. Its date must equal the
date of an applied migration; the seed is recorded against that migration
(the last one applied on that date). The header row names the table's columns.
Empty cells are stored as NULL and REAL columns are rounded to
CALCULATED_DECIMAL_DIGIT. A file with no data rows is not pending, so it can
be filled in and seeded later.

All pending seeds load in one transaction with foreign-key checks deferred to
COMMIT, so file order does not matter.

Run alone from the app directory (after migrating):  python -m database.start_seeding
"""
import csv
import logging
import sqlite3
from contextlib import closing

from config import SEEDS_DIR
from dao.migration_dao import applied_migrations
from dao.seed_dao import column_types, defer_foreign_keys, insert_rows, record_seed, seeded_names
from utils.number_utils import round_calculated

from .connect_to_database import connect_to_database
from .dated_files import DatedFile, list_dated_files, parse_dated_name
from .transaction import transaction

log = logging.getLogger(__name__)


def seed_files() -> list:
    """All seed .csv files in SEEDS_DIR, ordered."""
    return list_dated_files(SEEDS_DIR, "*.csv")


def _read_csv(file: DatedFile) -> tuple:
    """(columns, rows) with blank lines dropped."""
    with file.path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = [row for row in reader if any((value or "").strip() for value in row.values())]
        return reader.fieldnames or [], rows


def pending_seeds(connection: sqlite3.Connection) -> list:
    """Seed files not yet recorded in `seeds` that have data rows."""
    done = seeded_names(connection)
    return [file for file in seed_files() if file.name not in done and _read_csv(file)[1]]


def is_seeding_current(connection: sqlite3.Connection) -> bool:
    """True when no seed file is pending."""
    return not pending_seeds(connection)


def _migration_id_by_date(connection: sqlite3.Connection) -> dict:
    """{migration file date: id of the last migration applied with that date}."""
    by_date = {}
    for migration_id, name in applied_migrations(connection):
        by_date[parse_dated_name(name)[0]] = migration_id
    return by_date


def _to_value(text, column_type: str):
    """CSV cell -> DB value: blank -> None, REAL -> round_calculated, else stripped text."""
    text = (text or "").strip()
    if text == "":
        return None
    return round_calculated(text) if column_type == "REAL" else text


def _seed_file(connection: sqlite3.Connection, file: DatedFile) -> int:
    """Insert one CSV into its table; return row count. Raises ValueError on unknown table/column."""
    table = file.rest
    types = column_types(connection, table)
    if not types:
        raise ValueError(f"{file.path.name}: table '{table}' does not exist")
    columns, rows = _read_csv(file)
    unknown = [column for column in columns if column not in types]
    if unknown:
        raise ValueError(f"{file.path.name}: unknown columns for '{table}': {unknown}")
    values = [[_to_value(row[column], types[column]) for column in columns] for row in rows]
    insert_rows(connection, table, columns, values)
    return len(rows)


def start_seeding(connection: sqlite3.Connection, on_file=None) -> list:
    """Load all pending seeds in one FK-deferred transaction; return seeded names. Raises ValueError if a seed date has no migration."""
    pending = pending_seeds(connection)
    if not pending:
        return []
    migration_ids = _migration_id_by_date(connection)
    for file in pending:
        if file.date not in migration_ids:
            raise ValueError(
                f"{file.path.name}: seed date {file.date} does not match any applied migration date"
            )
    seeded = []
    with transaction(connection):
        defer_foreign_keys(connection)
        for number, file in enumerate(pending):
            if on_file is not None:
                on_file(number, len(pending), file.path.name)
            count = _seed_file(connection, file)
            record_seed(connection, file.name, migration_ids[file.date], f"{count} rows")
            log.info("SEED_FILE: %s ROWS=%d", file.path.name, count)
            seeded.append(file.name)
    return seeded


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with closing(connect_to_database()) as connection:
        start_seeding(connection)
