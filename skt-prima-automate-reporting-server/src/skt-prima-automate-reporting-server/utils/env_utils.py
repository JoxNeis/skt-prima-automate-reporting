import os
from pathlib import Path


def read_env_file(path: Path) -> dict:
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def load_env(env_file: Path, names: tuple) -> dict:
    file_values = read_env_file(env_file)
    result = {}
    for name in names:
        value = os.environ.get(name)
        if value is None:
            value = file_values.get(name)
        result[name] = value if value else None
    return result
