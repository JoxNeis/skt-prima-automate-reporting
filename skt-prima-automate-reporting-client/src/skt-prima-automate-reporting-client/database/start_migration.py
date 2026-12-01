"""Apply migration files (MIGRATIONS_DIR) that are not recorded in `migrations`.

Each migration is a .py file defining `up(connection)`, run in its own
transaction together with its `migrations` record.

Run alone from the app directory:  python -m database.start_migration
"""
import importlib.util
import logging
import sqlite3
from contextlib import closing
from typing import Optional

from config import MIGRATIONS_DIR
from dao.migration_dao import applied_migrations, record_migration

from .connect_to_database import connect_to_database
from .dated_files import DatedFile, list_dated_files
from .transaction import transaction

log = logging.getLogger(__name__)


def migration_files() -> list:
    """All migration .py files in MIGRATIONS_DIR, ordered."""
    return list_dated_files(MIGRATIONS_DIR, "*.py")


def latest_migration_file() -> Optional[DatedFile]:
    """Newest migration file, or None if there are none."""
    files = migration_files()
    return files[-1] if files else None


def pending_migrations(connection: sqlite3.Connection) -> list:
    """Migration files not yet recorded in `migrations`, ordered."""
    applied = {name for _, name in applied_migrations(connection)}
    return [file for file in migration_files() if file.name not in applied]


def is_migration_current(connection: sqlite3.Connection) -> bool:
    """True when the newest migration file (and every one before it) is applied."""
    return not pending_migrations(connection)


def _load_up(file: DatedFile):
    """Import a migration file and return its up(connection). Raises ValueError if missing."""
    spec = importlib.util.spec_from_file_location(f"migrations.{file.name}", file.path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    up = getattr(module, "up", None)
    if up is None:
        raise ValueError(f"Migration {file.path.name} has no up(connection)")
    return up


def start_migration(connection: sqlite3.Connection, on_file=None) -> list:
    """Apply each pending migration in its own transaction; return applied names.

    on_file(done, total, file name) is called before each file.
    """
    ran = []
    pending = pending_migrations(connection)
    for number, file in enumerate(pending):
        if on_file is not None:
            on_file(number, len(pending), file.path.name)
        up = _load_up(file)
        with transaction(connection):
            up(connection)
            record_migration(connection, file.name)
        log.info("MIGRATE_FILE: %s", file.path.name)
        ran.append(file.name)
    return ran


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with closing(connect_to_database()) as connection:
        start_migration(connection)
