"""Paths as the system wants them, and the mark that tells our own copies from the user's folders."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

MARKER = ".ordenalibros-copy"


def extended(p: str) -> str:
    """The form in which Windows accepts paths over 260 characters."""
    if len(p) <= 240 or p.startswith("\\\\?\\"):
        return p
    return "\\\\?\\UNC" + p[1:] if p.startswith("\\\\") else "\\\\?\\" + p


def long_path(path: Path | str) -> str:
    return extended(os.path.abspath(path)) if os.name == "nt" else os.fspath(path)


def mark_copy(folder: str) -> None:
    """Sign a new destination, so that a later scan does not take the copies for more books.

    A folder that already holds something of the user's is never signed: its books would vanish from the scans.
    """
    try:
        if any(not name.startswith(".") for name in os.listdir(folder)):
            return
        with open(os.path.join(folder, MARKER), "x", encoding="utf-8") as f:
            json.dump({"app": "OrdenaLibros", "about": "Sorted copy. Scans of the folders above skip this one."}, f)
    except OSError:
        pass  # already signed, or a disk that will complain by itself when the copy starts


def is_copy(folder: str) -> bool:
    path = os.path.join(folder, MARKER)
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return False
        with open(path, encoding="utf-8") as f:
            data = json.loads(f.read(1000))
        return isinstance(data, dict) and data.get("app") == "OrdenaLibros"
    except (OSError, ValueError, RecursionError):
        return False
