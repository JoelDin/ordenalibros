"""What the app remembers between sessions."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSettings

DEFAULTS = {
    "theme": "system", "language": "", "view": "grid", "sort": "author", "cover_size": 168, "pattern": "",
    "skip_duplicates": True, "reduce_motion": False, "sidebar": True, "details": "auto",
    "keep_library": True,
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


def raw(key: str):
    return QSettings().value(key)


def put_raw(key: str, value) -> None:
    QSettings().setValue(key, value)


def destination(root: Path) -> Path | None:
    """Where the sorted copy of this library went the last time."""
    found = _destinations().get(str(root))
    return Path(found) if found else None


def put_destination(root: Path, folder: Path) -> None:
    known = _destinations()
    known.pop(str(root), None)
    known[str(root)] = str(folder)
    QSettings().setValue("destinations", json.dumps(dict(list(known.items())[-30:])))


def _destinations() -> dict[str, str]:
    try:
        return dict(json.loads(QSettings().value("destinations", "{}")))
    except (TypeError, ValueError):
        return {}
