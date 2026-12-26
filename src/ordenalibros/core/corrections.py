"""What the user types by hand: checking it, undoing it and remembering it between sessions."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path

from .genres import GENRES
from .identifiers import normal_isbn
from .model import Book, Confidence
from .text import clean, language_code
from .titles import number

EDITABLE_FIELDS = (
    "title",
    "author",
    "co_authors",
    "series",
    "number",
    "genre",
    "language",
    "year",
    "publisher",
    "isbn",
)


def _check(field: str, value: str) -> str:
    value = clean(str(value))
    if len(value) > 300:
        raise ValueError("The text is too long")
    if field == "title" and not value:
        raise ValueError("The title cannot be empty")
    if not value:
        return ""
    if field == "genre" and value not in GENRES:
        raise ValueError("Choose a genre from the list")
    if field == "number":
        if not re.fullmatch(r"\d{1,3}([.,]\d{1,2})?", value):
            raise ValueError("The number must be between 0 and 999")
        return number(value)
    if field == "year" and not (re.fullmatch(r"\d{1,4}", value) and 0 < int(value) <= datetime.date.today().year + 1):
        raise ValueError("That year is not valid")
    if field == "isbn":
        value = normal_isbn(value)
        if not value:
            raise ValueError("That ISBN is not valid: check its digits")
    if field == "language":
        value = language_code(value)
        if not value:
            raise ValueError("Write a language code such as en or es")
    return value


def apply_edit(book: Book, changes: dict[str, str]) -> dict[str, object]:
    """Change some fields, all or none (ValueError if a value is wrong). Returns what restore() needs to undo it."""
    if any(f not in EDITABLE_FIELDS for f in changes):
        raise ValueError("That field cannot be edited")
    values = {f: _check(f, v) for f, v in changes.items()}
    snapshot = {f: getattr(book, f) for f in EDITABLE_FIELDS}
    snapshot.update(
        author_confidence=book.author_confidence, genre_confidence=book.genre_confidence, edited=set(book.edited)
    )
    for f, v in values.items():
        setattr(book, f, v)
    book.edited |= values.keys()
    if "author" in values:
        book.author_confidence = Confidence.MANUAL if book.author else Confidence.NONE
    if "genre" in values:
        book.genre_confidence = Confidence.MANUAL if book.genre else Confidence.NONE
    return snapshot


def restore(book: Book, snapshot: dict[str, object]) -> None:
    """Undo an edit."""
    for f, v in snapshot.items():
        setattr(book, f, set(v) if f == "edited" else v)


# ------------------------------------------------------------------ memory
def data_folder() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or Path.home() / "AppData/Roaming"
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "ordenalibros"


def _file(root: Path) -> Path:
    name = hashlib.blake2b(os.fsencode(os.path.realpath(root)), digest_size=12).hexdigest()
    return data_folder() / "corrections" / f"{name}.json"


def _load(root: Path) -> dict[str, dict[str, str]]:
    """Raises OSError if there is something that cannot be read and ValueError if it cannot be understood."""
    try:
        data = json.loads(_file(root).read_text(encoding="utf-8"))
        return {k: v for k, v in data["files"].items() if isinstance(v, dict)}
    except FileNotFoundError:
        return {}
    except (KeyError, TypeError, AttributeError, RecursionError) as e:
        raise ValueError("damaged") from e


def _keys(root: Path, book: Book) -> list[str]:
    keys = []
    for f in book.files:
        try:
            relative = f.relative_to(root).as_posix()
        except ValueError:
            relative = f.as_posix()
        # Names in an odd encoding cannot be written as they are.
        keys.append(f"{relative.encode('utf-8', 'backslashreplace').decode()}|{book.sizes.get(f, 0)}")
    return keys


def save_corrections(root: Path, books: list[Book]) -> None:
    """Remember the edited fields. Those of files that are not here now (another disk) are kept."""
    root = Path(root)
    path = _file(root)
    try:
        saved = _load(root)
    except ValueError:  # damaged: start again, but the hand-typed work may still be rescued from it
        saved = {}
        os.replace(path, path.with_suffix(".damaged"))
    for book in books:
        values = {f: getattr(book, f) for f in EDITABLE_FIELDS if f in book.edited}
        for k in _keys(root, book):
            if values:
                saved[k] = values
            else:
                saved.pop(k, None)
    if not saved:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    temporary.write_text(json.dumps({"version": 1, "files": saved}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)  # our own file, never one of the user's


def forget_corrections(root: Path) -> None:
    _file(Path(root)).unlink(missing_ok=True)


def reapply(root: Path, books: list[Book]) -> int:
    """Put the saved corrections back. Returns how many books had any."""
    try:
        saved = _load(root)
    except (OSError, ValueError):
        return 0
    count = 0
    for book in books if saved else ():
        values = next((saved[k] for k in _keys(root, book) if k in saved), None)
        if values:
            try:
                apply_edit(book, {f: v for f, v in values.items() if f in EDITABLE_FIELDS})
                count += 1
            except ValueError:
                continue  # written by another version or by hand
    return count
