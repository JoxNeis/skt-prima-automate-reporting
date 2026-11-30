"""Creates the response IDs ("ID tanggapan") of the records, and remembers the last one."""

import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from client.errors import ConfigurationError

LOGGER = logging.getLogger(__name__)

LAST_RESPONSE_FILE_NAME = "last-response.json"
CACHE_FOLDER_NAME = "cache"
LAST_RESPONSE_ID_KEY = "last_response_id"
RESPONSE_ID_KEY = "response_id"
SAVED_AT_KEY = "saved_at"
RESPONSE_ID_PATTERN = re.compile(r"(\d{6})-?(\d{3,})")


def format_response_id(submission_date: date, number: int) -> str:
    """Returns the ID, such as "261106001" for the first record of 6 November 2026."""
    return f"{submission_date:%y%m%d}{number:03d}"


def load_last_response_id(last_response_file: Path) -> str | None:
    """Returns the last response ID, or None if no report has been appended yet."""
    if not last_response_file.exists():
        return None
    try:
        values = json.loads(last_response_file.read_text(encoding="utf-8-sig"))
        response_id = values[LAST_RESPONSE_ID_KEY]
        if isinstance(response_id, int) and not isinstance(response_id, bool):
            response_id = str(response_id)
        if not isinstance(response_id, str) or RESPONSE_ID_PATTERN.fullmatch(response_id.strip()) is None:
            raise ValueError(f"{response_id!r} isn't an ID such as \"261106001\"")
    except (OSError, ValueError, KeyError, TypeError) as error:
        # Don't guess: starting again at 001 could reuse IDs that are already in SKT DATABASE IPC.
        raise ConfigurationError(
            f"{last_response_file} is damaged ({error}). Set {LAST_RESPONSE_ID_KEY} to the "
            "last ID tanggapan in SKT DATABASE IPC, such as \"261106003\"."
        ) from error
    return response_id.strip()


def assign_response_ids(
    records: list[dict[str, Any]],
    last_response_id: str | None,
    submission_date: date,
) -> list[dict[str, Any]]:
    """Returns the records, each with its response ID as the first field."""
    prefix = submission_date.strftime("%y%m%d")
    last_number = 0
    if last_response_id is not None:
        match = RESPONSE_ID_PATTERN.fullmatch(last_response_id)
        if match is not None and match[1] == prefix:
            last_number = int(match[2])

    return [
        {RESPONSE_ID_KEY: format_response_id(submission_date, last_number + offset), **record}
        for offset, record in enumerate(records, start=1)
    ]


def save_last_response_id(last_response_file: Path, response_id: str, saved_at: datetime) -> None:
    """Saves the last response ID. A temporary file first means a crash can't leave a
    half-written file."""
    content = {LAST_RESPONSE_ID_KEY: response_id, SAVED_AT_KEY: saved_at.isoformat()}
    last_response_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = last_response_file.with_name(f"{last_response_file.name}.tmp")
    temporary_file.write_text(json.dumps(content, indent=4) + "\n", encoding="utf-8")
    temporary_file.replace(last_response_file)


def find_last_response_file(project_root: Path) -> Path:
    """Returns <project>/cache/last-response.json."""
    path = project_root / CACHE_FOLDER_NAME / LAST_RESPONSE_FILE_NAME
    old_path = project_root / LAST_RESPONSE_FILE_NAME
    if not path.exists() and old_path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        old_path.replace(path)
        LOGGER.info("Moved %s to %s", old_path, path)
    return path
