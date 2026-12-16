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
        return self.path.stem


def parse_dated_name(name: str) -> tuple:
    match = _NAME.match(name)
    if not match:
        raise ValueError(f"File name must start with <yyyy>_<mm>_<dd>_: {name}")
    year, month, day, rest = match.groups()
    return date(int(year), int(month), int(day)), rest


def dated_file(path: Path) -> DatedFile:
    file_date, rest = parse_dated_name(path.stem)
    return DatedFile(path=path, date=file_date, rest=rest)


def list_dated_files(directory: Path, pattern: str) -> list:
    return [dated_file(path) for path in sorted(directory.glob(pattern))]
