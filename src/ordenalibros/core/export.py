"""Saves the list of books as a spreadsheet, a table, data or a web page. Never replaces an existing file."""

from __future__ import annotations

import csv
import datetime
import json
import os
from collections.abc import Iterable
from pathlib import Path

from .. import __version__
from ..i18n import current_language, tr
from .catalogue import write_html
from .copier import TEMP_PREFIX, TEMP_SUFFIX, publish
from .model import Book, Confidence, CopyItem, CopyStatus
from .stats import stats
from .text import clean

EXPORTERS: dict[str, tuple[str, str]] = {
    "xlsx": ("Excel spreadsheet", ".xlsx"),
    "csv": ("CSV table", ".csv"),
    "json": ("JSON data", ".json"),
    "html": ("Web catalogue", ".html"),
}
_CONFIDENCE = {
    Confidence.MANUAL: "Manual",
    Confidence.HIGH: "High",
    Confidence.MEDIUM: "Medium",
    Confidence.LOW: "Low",
    Confidence.NONE: "None",
}
_STATUS = {
    CopyStatus.PENDING: "Pending",
    CopyStatus.COPIED: "Copied",
    CopyStatus.ALREADY_THERE: "Already there",
    CopyStatus.DUPLICATE: "Duplicate",
    CopyStatus.ERROR: "Error",
}
_DONE = (CopyStatus.COPIED, CopyStatus.ALREADY_THERE)


def _number(s: str) -> int | float | str:
    try:
        n = float(s)
    except ValueError:
        return s
    return int(n) if n.is_integer() else n


def _relative(path: Path, base: Path | None) -> str:
    """Without the user's folders when possible: a shared list should not tell where it was made."""
    try:
        return clean(str(path.relative_to(base))) if base else clean(path.name)
    except ValueError:
        return clean(path.name)


def _folders(items: list[CopyItem] | None, destination: Path | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for i in items or ():
        if i.status in _DONE:
            result.setdefault(i.book.uid, _relative(i.target.parent, destination))
    return result


def _table(books: list[Book], folders: dict[str, str]) -> tuple[list[tuple[str, int]], Iterable[tuple]]:
    columns = [
        ("Title", 48),
        ("Author", 30),
        ("Genre", 24),
        ("Series", 28),
        ("No.", 7),
        ("Other authors", 24),
        ("Year", 8),
        ("Publisher", 24),
        ("Language", 10),
        ("ISBN", 16),
        ("Pages", 8),
        ("Formats", 14),
        ("Author certainty", 16),
        ("Genre certainty", 16),
        ("Files", 8),
        ("Size (MB)", 11),
        ("Folder", 44),
        ("Notes", 32),
    ]
    rows = (
        (
            b.title,
            b.author or tr("Unknown author"),
            tr(b.genre or "Undetermined"),
            b.series,
            _number(b.number),
            b.co_authors,
            _number(b.year),
            b.publisher,
            b.language,
            b.isbn,
            b.pages or "",
            ", ".join(b.formats),
            tr(_CONFIDENCE[b.author_confidence]),
            tr(_CONFIDENCE[b.genre_confidence]),
            len(b.files),
            round(b.size / 1e6, 2),
            folders.get(b.uid, ""),
            "; ".join(map(tr, b.warnings)),
        )
        for b in books
    )
    return [(tr(name), width) for name, width in columns], rows


# ------------------------------------------------------------------ formats
def _write_xlsx(file: str, books: list[Book], root: Path, items, destination) -> None:
    from openpyxl import Workbook  # slow to import
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    header_font, header_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F4B3C")
    book = Workbook(write_only=True)

    def sheet(name: str, columns: list[tuple[str, int]], rows: Iterable[tuple], total: int) -> None:
        ws = book.create_sheet(tr(name)[:31])
        for i, (_, width) in enumerate(columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{total + 1}"

        def cell(value, header: bool = False):
            c = WriteOnlyCell(ws, value=clean(value)[:32000] if isinstance(value, str) else value)
            if isinstance(value, str):
                c.data_type = "s"  # a title that starts with «=» is not a formula
            if header:
                c.font, c.fill, c.alignment = header_font, header_fill, Alignment(vertical="center")
            return c

        ws.append([cell(name, True) for name, _ in columns])
        for row in rows:
            ws.append([cell(v) for v in row])

    columns, rows = _table(books, _folders(items, destination))
    sheet("Books", columns, rows, len(books))
    if items:
        sheet(
            "Files",
            [(tr("Original"), 80), (tr("Copy"), 80), (tr("Status"), 14), (tr("Detail"), 50)],
            (
                (
                    _relative(i.source, root),
                    _relative(i.target, destination) if i.status in _DONE else "",
                    tr(_STATUS[i.status]),
                    tr(i.detail),
                )
                for i in items
            ),
            len(items),
        )
    figures = stats(books)
    genres = [(tr(name or "Undetermined"), n) for name, n in figures["by_genre"]]
    sheet("By genre", [(tr("Genre"), 34), (tr("Books"), 10)], genres, len(genres))
    sheet("By author", [(tr("Author"), 34), (tr("Books"), 10)], figures["by_author"], len(figures["by_author"]))
    book.save(file)


def _harmless(value) -> object:
    """Spreadsheets run any CSV text that starts like a formula; an apostrophe in front stops them."""
    if not isinstance(value, str):
        return value
    value = clean(value)
    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")) else value


def _write_csv(file: str, books: list[Book], root: Path, items, destination) -> None:
    columns, rows = _table(books, _folders(items, destination))
    with open(file, "w", encoding="utf-8-sig", newline="") as f:  # Excel needs the mark to read the accents
        w = csv.writer(f)
        w.writerow([name for name, _ in columns])
        w.writerows([_harmless(v) for v in row] for row in rows)


def _write_json(file: str, books: list[Book], root: Path, items, destination) -> None:
    folders = _folders(items, destination)
    text = (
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
        "description",
    )
    data = {
        "generator": f"OrdenaLibros {__version__}",
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "books": [
            {
                **{f: clean(getattr(b, f)) for f in text},
                "pages": b.pages,
                "size": b.size,
                "formats": b.formats,
                "author_confidence": b.author_confidence.value,
                "genre_confidence": b.genre_confidence.value,
                "files": [_relative(f, root) for f in b.files],
                "folder": folders.get(b.uid, ""),
                "warnings": b.warnings,
            }
            for b in books
        ],
    }
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _write_html(file: str, books: list[Book], root: Path, items, destination) -> None:
    write_html(file, books, clean(root.name) or "OrdenaLibros", current_language(), root)


_WRITERS = {"xlsx": _write_xlsx, "csv": _write_csv, "json": _write_json, "html": _write_html}


def export(
    path: Path,
    books: list[Book],
    kind: str,
    root: Path,
    items: list[CopyItem] | None = None,
    destination: Path | None = None,
) -> Path:
    """Write the list and return where it ended up: «name (2).xlsx» if «name.xlsx» was taken."""
    if kind not in EXPORTERS:
        raise ValueError("Unknown export format")
    path, suffix = Path(path), EXPORTERS[kind][1]
    if path.suffix.lower() != suffix:
        path = path.with_name(path.name + suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = str(path.with_name(f"{TEMP_PREFIX}export-{os.getpid()}{TEMP_SUFFIX}"))
    try:
        _WRITERS[kind](temporary, books, Path(root), items, destination)
        target, n = path, 1
        while True:
            try:
                publish(temporary, str(target))
                return target
            except FileExistsError:
                n += 1
                target = path.with_name(f"{path.stem} ({n}){path.suffix}")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
