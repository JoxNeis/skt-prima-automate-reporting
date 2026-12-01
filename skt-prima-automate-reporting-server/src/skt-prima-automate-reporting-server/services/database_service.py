"""Bring the server database up to date before the app starts (steps 1-6)."""
import logging
from contextlib import closing
from pathlib import Path

from config import DATABASE_PATH
from database.connect_to_database import connect_to_database, database_exists
from database.start_migration import is_migration_current, latest_migration_file, start_migration
from database.start_seeding import is_seeding_current, start_seeding
from utils.progress import ProgressBar

log = logging.getLogger(__name__)

STEPS = ["Checking", "Migrating", "Seeding"]


def prepare_database(path: Path = DATABASE_PATH) -> None:
    # 1. Check database existance
    """Ensure DB at `path` exists, then apply pending migrations and seeds."""
    if database_exists(path):
        log.info("DB_FOUND: %s", path)
    else:
        log.info("DB_MISSING: %s", path)

    # 2. connect
    with closing(connect_to_database(path)) as connection, ProgressBar("Database", STEPS) as bar:
        bar.start("Checking", str(path.name))
        latest = latest_migration_file()
        latest_label = f"{latest.path.name} ({latest.date})" if latest else "none"

        def show(done: int, total: int, name: str) -> None:
            bar.detail(f"{done + 1}/{total} {name}", done, total)

        # 3-4. migrate up to the newest migration file
        bar.start("Migrating")
        if is_migration_current(connection):
            log.info("MIGRATE_SKIP: LATEST=%s", latest_label)
        else:
            ran = start_migration(connection, on_file=show)
            log.info("MIGRATE_DONE: COUNT=%d LATEST=%s", len(ran), latest_label)

        # 5-6. seed files dated to the applied migrations
        bar.start("Seeding")
        if is_seeding_current(connection):
            log.info("SEED_SKIP")
        else:
            seeded = start_seeding(connection, on_file=show)
            log.info("SEED_DONE: COUNT=%d", len(seeded))
