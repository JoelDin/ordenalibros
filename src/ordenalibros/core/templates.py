"""Where each copy goes: patterns like «{author}/{series}/{number2} - {title}» turned into safe paths."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from ..i18n import tr
from .model import Book, CopyItem
from .names import PARTICLES, name_strength

PATTERNS: list[tuple[str, str]] = [
    ("Author / Series / original name", "{author}/{series}/{original}"),
    ("Author / Series / Number - Title", "{author}/{series}/{number2} - {title}"),
    ("Author / Title", "{author}/{title}"),
    ("Genre / Author / Series / Number - Title", "{genre}/{author}/{series}/{number2} - {title}"),
    ("Language / Author / Title", "{language}/{author}/{title}"),
    ("Author (surname first) / Series / Number - Title", "{author_sort}/{series}/{number2} - {title}"),
    ("One folder: Author - Title", "{author} - {title}"),
]
FIELDS = ["author", "author_sort", "series", "number", "number2", "title", "genre", "language", "year", "original"]

_RESERVED = re.compile(r"^(?:con|prn|aux|nul|conin\$|conout\$|com[\d¹²³]|lpt[\d¹²³])(?:\.|$)", re.I)  # by Windows
_FIELD = re.compile(r"\{(\w+)\}")
MAX_BYTES = 230  # of the 255 most disks allow for a name, leaving room for « (2)» and the like


def _safe_value(s: str, length: int = 90) -> str:
    """Text for a part of a name: without separators or characters that some disk refuses."""
    s = unicodedata.normalize("NFC", s.encode("utf-8", "replace").decode("utf-8"))
    s = "".join(c for c in s if unicodedata.category(c) not in ("Cc", "Cf", "Cn", "Co"))
    s = re.sub(r"\s*[:\uff1a]\s*", " - ", s)
    s = re.sub(r"[/\\\u2215\u2044\uff0f\uff3c]", "-", s).replace('"', "'")
    s = re.sub(r"[<>|?*]", "", s)
    return re.sub(r"\s+", " ", s)[:length].strip()


def safe_name(s: str, length: int = 90) -> str:
    """A file or folder name valid on Linux, Windows, macOS and exFAT disks. It can never contain a separator."""
    s = _safe_value(s, length).strip(" .")
    while len(s.encode()) > MAX_BYTES:
        s = s[:-1].rstrip(" .")
    return "_" + s if not s or _RESERVED.match(s) else s


def validate_pattern(pattern: str) -> str | None:
    """What is wrong with a pattern, or None."""
    if not pattern.strip():
        return "The pattern is empty"
    if len(pattern) > 300:
        return "The pattern is too long"
    if any(name not in FIELDS for name in _FIELD.findall(pattern)):
        return "The pattern has an unknown field"
    literal = _FIELD.sub("", pattern)
    if "{" in literal or "}" in literal:
        return "A brace is missing or left over in the pattern"
    if "\\" in literal:
        return "Use / to separate folders"
    if re.search(r'[<>:"|?*\x00-\x1f]', literal):
        return 'These characters are not allowed: < > : " | ? *'
    parts = pattern.split("/")
    if pattern.startswith("/") or any(not p.strip() for p in parts):
        return "There is an empty folder in the pattern"
    if any(p.strip(" .") == "" for p in parts):
        return "A folder cannot be made of dots"
    if not {"title", "original"} & set(_FIELD.findall(parts[-1])):
        return "The file name needs {title} or {original}"
    return None


def sort_name(author: str) -> str:
    """«Gabriel García Márquez» → «García Márquez, Gabriel». Two surnames only when it is safe to tell."""
    words = author.split()
    if len(words) < 2 or "," in author or (len(words) > 2 and name_strength(author) < 3):
        return author  # «Real Academia Española» has no surname
    start = len(words) - 1
    if (
        len(words) == 3
        and len(words[1].strip(".")) > 1
        and any(ord(c) > 127 for c in " ".join(words[1:]))
        and words[1].lower() not in PARTICLES
    ):
        start = 1  # an accented pair is nearly always a Spanish double surname
    while start > 1 and words[start - 1].lower() in PARTICLES and words[start - 1].istitle():
        start -= 1  # «Le Guin, Ursula K.», but «Vega, Lope de»
    return f"{' '.join(words[start:])}, {' '.join(words[:start])}"


def _values(book: Book) -> dict[str, str]:
    n = book.number
    whole, _, decimals = n.partition(".")
    return {
        "author": book.author,
        "author_sort": sort_name(book.author) if book.author else "",
        "series": book.series,
        "number": n,
        "number2": (whole.zfill(2) + (f".{decimals}" if decimals else "")) if n else "",
        "title": book.title,
        "genre": tr(book.genre) if book.genre else "",
        "language": book.language,
        "year": book.year,
    }


_OPEN, _CLOSE = "([{", ")]}"


def _join_gap(literals: list[str], dropped: bool) -> str:
    """The text to leave between two fields when the ones in between are empty."""
    if not dropped:
        return literals[0]
    # Words before an empty field («Vol. {number}») go away with it.
    literals = [re.sub(r"[^\W_]+\W?", "", x) for x in literals[:-1]] + literals[-1:]
    s = "".join(literals)
    while (t := re.sub(r"[(\[{][^\w()\[\]{}]*[)\]}]", " ", s)) != s:
        s = t
    brackets = "".join(c for c in s if c in _OPEN + _CLOSE)
    marks = re.findall(r"[^\w\s()\[\]{}]+", s)
    if any(c in _OPEN for c in brackets):
        return " " + brackets
    return brackets + (
        f" {marks[-1]} " if marks and marks[-1] not in ",." else f"{marks[-1]} " if marks else " " if s else ""
    )


def _segment(template: str, values: dict[str, str]) -> str:
    """Fill one folder or file name. Empty fields leave no loose dashes or brackets behind."""
    tokens = _FIELD.split(template)  # literal, field, literal, field, ..., literal
    literals, fields = tokens[::2], tokens[1::2]
    kept = [i for i, f in enumerate(fields) if values.get(f)]
    if not fields:
        return template
    if not kept:
        return ""
    out = literals[0] if kept[0] == 0 else re.sub(r"[^(\[{]", "", _join_gap(literals[: kept[0] + 1], True))
    for a, b in zip(kept, [*kept[1:], None], strict=True):
        out += values[fields[a]]
        if b is not None:
            out += _join_gap(literals[a + 1 : b + 1], b > a + 1)
        elif a == len(fields) - 1:
            out += literals[-1]
        else:
            out += re.sub(r"[^)\]}]", "", _join_gap([*literals[a + 1 :], ""], True))
    return _balance(out)


def _balance(s: str) -> str:
    """Drop brackets without a partner."""
    stack, bad = [], set()
    for i, c in enumerate(s):
        if c in _OPEN:
            stack.append(i)
        elif c in _CLOSE:
            if stack and _OPEN.index(s[stack[-1]]) == _CLOSE.index(c):
                stack.pop()
            else:
                bad.add(i)
    bad.update(stack)
    return re.sub(r"\s+", " ", "".join(c for i, c in enumerate(s) if i not in bad)).strip(" -–—,;_")


def _fold(path: str) -> str:
    """Equal for names that a disk without case (or accent forms) would confuse."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def plan(books: list[Book], destination: Path, pattern: str = PATTERNS[0][1]) -> list[CopyItem]:
    """Where every file of the selected books goes, never two to one path. Raises ValueError on a bad pattern."""
    problem = validate_pattern(pattern)
    if problem:
        raise ValueError(problem)
    destination = Path(destination)
    *folders, last = [p.strip() for p in pattern.split("/")]
    unknown = "_" + tr("Unknown author")
    spelling: dict[tuple[str, str], str] = {}  # one spelling per folder: «Tolkien» and «TOLKIEN» are the same
    rows = []
    for book in books:
        if not book.selected:
            continue
        values = {k: _safe_value(v) for k, v in _values(book).items()}
        path = ""
        for template in folders:
            name = _segment(template, values)
            if not name and not book.author and re.search(r"\{author(_sort)?\}", template):
                name = unknown  # loose in the parent folder they would be a mess
            if name:
                name = safe_name(name, 120)
                name = spelling.setdefault((_fold(path), _fold(name)), name)
                path = f"{path}/{name}" if path else name
        for file in book.files:
            suffix = _suffix(file)
            original = file.name[: len(file.name) - len(file.suffix)] if file.suffix else file.name
            values["original"] = _safe_value(original, 200)
            name = safe_name(_segment(last, values) or values["original"], 200)
            rows.append((book, file, path, name, suffix))

    used = {_fold(p) for _, _, path, _, _ in rows for p in _ancestors(path)}  # a file cannot be called like a folder
    next_number: dict[str, int] = {}
    items = []
    for book, file, path, name, suffix in rows:
        prefix = f"{path}/" if path else ""
        while len((name + suffix).encode()) > 240:
            name = name[:-1].rstrip(" .")
        target = f"{prefix}{name}{suffix}"
        base = _fold(target)
        n = next_number.get(base, 1)
        while _fold(target) in used:
            n += 1
            target = f"{prefix}{name} [{n}]{suffix}"
        next_number[base] = n
        used.add(_fold(target))
        size = book.sizes.get(file)
        if size is None:
            try:
                size = os.stat(file).st_size
            except OSError:
                size = 0
        items.append(CopyItem(file, destination.joinpath(*target.split("/")), book, size, base=destination))
    return items


def _suffix(file: Path) -> str:
    return re.sub(r'[\s<>:"/\\|?*\x00-\x1f]', "", file.suffix.encode("utf-8", "replace").decode("utf-8"))


def _ancestors(path: str) -> list[str]:
    parts = path.split("/") if path else []
    return ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
