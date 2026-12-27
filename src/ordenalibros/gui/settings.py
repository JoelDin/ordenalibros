"""What the app remembers between sessions."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSettings

DEFAULTS = {
    "theme": "system", "language": "", "view": "grid", "sort": "author", "cover_size": 168, "pattern": "",
    "skip_duplicates": True, "reduce_motion": False, "sidebar": True, "details": "auto",
    "keep_library": True, "auto_update": True,
}


def get(key: str):
    default = DEFAULTS[key]
    value = QSettings().value(key, default)
    if isinstance(default, bool):  # INI files give back text
        return value in (True, "true", "1", 1)
    try:
        return type(default)(value)
    except (TypeError, ValueError):
        return default


def put(key: str, value) -> None:
    assert key in DEFAULTS
    QSettings().setValue(key, value)


def recent() -> list[str]:
    value = QSettings().value("recent", [])
    items = [value] if isinstance(value, str) else list(value or [])
    return [p for p in items if p]


def add_recent(folder: Path) -> None:
    folder = str(folder)
    QSettings().setValue("recent", [folder, *(p for p in recent() if p != folder)][:6])


def remove_recent(folder: str) -> None:
    QSettings().setValue("recent", [p for p in recent() if p != folder])


def favourite() -> str:
    """The library shown first and large, or nothing if the user has not chosen one."""
    return str(QSettings().value("favourite", "") or "")


def put_favourite(folder: str) -> None:
    QSettings().setValue("favourite", folder)


def summary(folder: str) -> dict:
    """What is told of a library before opening it: how many books and authors, and a few titles."""
    found = _table("summaries").get(folder)
    return found if isinstance(found, dict) else {}


def put_summary(folder: Path, facts: dict) -> None:
    _put_in_table("summaries", str(folder), facts)


def raw(key: str):
    return QSettings().value(key)


def put_raw(key: str, value) -> None:
    QSettings().setValue(key, value)


def destination(root: Path) -> Path | None:
    """Where the sorted copy of this library went the last time."""
    found = _table("destinations").get(str(root))
    return Path(found) if found else None


def put_destination(root: Path, folder: Path) -> None:
    _put_in_table("destinations", str(root), str(folder))


def _put_in_table(name: str, key: str, value) -> None:
    """The newest go last, and only the last ones are kept."""
    known = _table(name)
    known.pop(key, None)
    known[key] = value
    QSettings().setValue(name, json.dumps(dict(list(known.items())[-30:])))


def _table(name: str) -> dict:
    try:
        return dict(json.loads(QSettings().value(name, "{}")))
    except (TypeError, ValueError):
        return {}
