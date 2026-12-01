"""Migration and seed files are named <yyyy>_<mm>_<dd>_<rest>.<ext>.

The date in the name is the file's date; the full name (date first) gives the
order, so two files on the same day are still ordered by what follows the date.
"""
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_NAME = re.compile(r"^(\d{4})_(\d{2})_(\d{2})_(.+)$")

@dataclass(frozen=True)
class DatedFile:
    path: Path
    date: date
    rest: str

    @property
    def name(self) -> str:
        """File stem, e.g. 2026_12_01_001_create_brands."""
        return self.path.stem


def parse_dated_name(name: str) -> tuple:
    """Split '<yyyy>_<mm>_<dd>_<rest>' into (date, rest). Raises ValueError if malformed."""
    match = _NAME.match(name)
    if not match:
        raise ValueError(f"File name must start with <yyyy>_<mm>_<dd>_: {name}")
    year, month, day, rest = match.groups()
    return date(int(year), int(month), int(day)), rest


def dated_file(path: Path) -> DatedFile:
    """Wrap `path` as a DatedFile parsed from its stem."""
    file_date, rest = parse_dated_name(path.stem)
    return DatedFile(path=path, date=file_date, rest=rest)


def list_dated_files(directory: Path, pattern: str) -> list:
    """DatedFiles in `directory` matching `pattern`, sorted by name."""
    return [dated_file(path) for path in sorted(directory.glob(pattern))]
