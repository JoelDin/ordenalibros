"""The open library and everything that can be done to it. Survives rebuilding the window."""
from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QLocale, QObject, QTimer, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from ordenalibros import core
from ordenalibros.core import Book, Confidence, ScanResult
from ordenalibros.i18n import current_language, tr

from . import settings
from .tasks import TaskPool

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {
    "ar": "Arabic", "bg": "Bulgarian", "ca": "Catalan", "cs": "Czech", "da": "Danish", "de": "German", "el": "Greek",
    "en": "English", "es": "Spanish", "eu": "Basque", "fi": "Finnish", "fr": "French", "gl": "Galician",
    "he": "Hebrew", "hu": "Hungarian", "it": "Italian", "ja": "Japanese", "ko": "Korean", "la": "Latin",
    "nl": "Dutch", "no": "Norwegian", "pl": "Polish", "pt": "Portuguese", "ro": "Romanian", "ru": "Russian",
    "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "zh": "Chinese",
}


def reason(error: Exception) -> str:
    """Why something failed, without the codes of the system."""
    return tr(str(getattr(error, "strerror", None) or error))


def num(n: int) -> str:
    """A whole number with the separators of the interface language."""
    return QLocale(current_language()).toString(int(n))


def language_name(code: str) -> str:
    return tr(LANGUAGE_NAMES[code]) if code in LANGUAGE_NAMES else code.upper()


@lru_cache(maxsize=1 << 17)
def fold(text: str) -> str:
    """Lower case without accents, for searching and sorting."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


@lru_cache(maxsize=4096)
def _number(text: str) -> float:
    m = re.search(r"\d+(?:[.,]\d+)?", text)
    return float(m.group().replace(",", ".")) if m else 1e9


def last(text: str) -> tuple[bool, str]:
    """Sort key that leaves empty values at the end."""
    return (not text, fold(text))


SORTS = {
    "author": lambda b: (last(b.author), last(b.series), _number(b.number), fold(b.title)),
    "title": lambda b: (fold(b.title), last(b.author)),
    "series": lambda b: (last(b.series), _number(b.number), fold(b.title)),
    "genre": lambda b: (last(tr(b.genre) if b.genre else ""), last(b.author), fold(b.title)),
    "language": lambda b: (last(b.language), last(b.author), fold(b.title)),
    "year": lambda b: (_number(b.year), last(b.author), fold(b.title)),
    "size": lambda b: (-b.size, fold(b.title)),
    "review": lambda b: (("none", "low", "medium", "high", "manual").index(b.author_confidence.value),
                         last(b.author), fold(b.title)),
}


def confidence_word(c: Confidence) -> str:
    return {
        Confidence.MANUAL: tr("Checked by you"), Confidence.HIGH: tr("Reliable"), Confidence.MEDIUM: tr("Likely"),
        Confidence.LOW: tr("Doubtful"), Confidence.NONE: tr("Not found"),
    }[c]


GROUPS = {  # what the shelves announce above the books when they are in this order
    "series": lambda b: b.series or tr("No series"),
    "genre": lambda b: tr(b.genre) if b.genre else tr("Undetermined"),
    "language": lambda b: language_name(b.language) if b.language else tr("Unknown"),
    "year": lambda b: b.year or tr("No year"),
    "review": lambda b: confidence_word(b.author_confidence),
}


class _Edit(QUndoCommand):
    """Changes to one or more books, as a single step."""

    def __init__(self, session: Session, edits: list[tuple[Book, dict[str, str]]], text: str):
        super().__init__(text)
        self.session, self.edits = session, edits
        self.before = self._apply()  # raises ValueError before anything reaches the undo stack
        self._first = True

    def _apply(self):
        done = []
        try:
            for book, changes in self.edits:
                done.append((book, core.apply_edit(book, changes)))
        except ValueError:
            for book, snapshot in reversed(done):
                core.restore(book, snapshot)
            raise
        return done

    def redo(self):
        if not self._first:
            self.before = self._apply()
        self._first = False
        self.session.touched([b for b, _ in self.edits])

    def undo(self):
        for book, snapshot in reversed(self.before):
            core.restore(book, snapshot)
        self.session.touched([b for b, _ in self.edits])


class _Select(QUndoCommand):
    """Include books in the copy, or leave them out."""

    def __init__(self, session: Session, books: list[Book], on: bool, text: str):
        super().__init__(text)
        self.session, self.on = session, on
        self.before = [(b, b.selected) for b in books]

    def redo(self):
        for b, _ in self.before:
            b.selected = self.on
        self.session.touched([b for b, _ in self.before], save=False)

    def undo(self):
        for b, was in self.before:
            b.selected = was
        self.session.touched([b for b, _ in self.before], save=False)


def earlier_copy(root: Path) -> Path | None:
    """The last sorted copy of this library, when it is inside it: its files are not more books."""
    folder = settings.destination(root)
    return folder if folder and root in folder.parents and folder.is_dir() else None


class Session(QObject):
    changed = Signal(object)  # list of books that changed
    save_failed = Signal(str)
    duplicates_changed = Signal()
    unavailable = Signal()  # something needs the disk and it is not connected

    SAVE_DELAY = 700

    def __init__(self, pool: TaskPool, parent=None):
        super().__init__(parent)
        self.pool = pool
        self.undo = QUndoStack(self)
        self.root: Path | None = None
        self.result: ScanResult | None = None
        self.books: list[Book] = []
        self.destination: Path | None = None  # chosen by the user, or None for the suggested one
        self.duplicates: list[list[Path]] | None = None  # None: not looked for yet
        self._duplicate_uids: set[str] = set()
        self._search: dict[str, str] = {}
        self._saving = None  # the task that is writing
        self._dirty = False
        self._timer = QTimer(self, singleShot=True, interval=self.SAVE_DELAY)
        self._timer.timeout.connect(self.save_now)

    def open(self, result: ScanResult) -> None:
        self.undo.clear()
        self.result, self.root, self.books = result, Path(result.root), result.books
        self.duplicates = None
        self.destination = settings.destination(self.root)
        self._duplicate_uids.clear()
        self._search.clear()

    def update(self, update: core.refresh.Update) -> None:
        """Take in what has changed in the folder."""
        self.books = self.result.books = core.refresh.apply(self.books, update)
        self._search.clear()
        self.duplicates = None
        self._duplicate_uids.clear()
        if any(b.edited for b in update.books):  # corrections of a file that was moved or changed
            self._dirty = True
            self._timer.start()
        self.duplicates_changed.emit()

    def ready(self, path: Path | None = None) -> bool:
        """Whether a file, or the whole library, can be read now. If not, the user is told."""
        there = path.exists() if path else core.offline.available(self.root)
        if not there:
            self.unavailable.emit()
        return there

    @staticmethod
    def file(book: Book) -> Path:
        """The one to open: the first that is still there."""
        return next((f for f in book.files if f.exists()), book.files[0])

    def lost(self, path: Path) -> bool:
        """Deleted from the folder, and not just unplugged."""
        return self.result.connected and not path.exists() and core.offline.available(self.root)

    def suggested_destination(self) -> Path:
        return self.root / ("sorted" if current_language() == "en" else "ordenados")

    # --- editing

    def edit(self, books: list[Book], changes: dict[str, str]) -> bool:
        """Apply the same changes to every book. Raises ValueError with a message for the user."""
        edits = []
        for b in books:
            real = {k: v.strip() for k, v in changes.items() if v.strip() != getattr(b, k)}
            if real:
                edits.append((b, real))
        return self._push(edits)

    def confirm_authors(self, books: list[Book]) -> bool:
        return self._push([(b, {"author": b.author}) for b in books if b.author])

    def _push(self, edits) -> bool:
        if not edits:
            return False
        n = len(edits)
        text = tr("“{title}”", title=edits[0][0].title) if n == 1 else tr("{n} books", n=n)
        self.undo.push(_Edit(self, edits, text))
        return True

    def include(self, books: list[Book], on: bool) -> None:
        books = [b for b in books if b.selected != on]
        if books:
            self.undo.push(_Select(self, books, on, tr("{n} books", n=len(books))))

    def touched(self, books: list[Book], save: bool = True) -> None:
        for b in books:
            self._search.pop(b.uid, None)
        if save:
            self._dirty = True
            self._timer.start()
        self.changed.emit(books)

    # --- saving corrections

    def save_now(self) -> None:
        """Write corrections in the background; edits made meanwhile are written right after."""
        self._timer.stop()
        if not self._dirty or self._saving or self.root is None:
            return
        self._dirty = False
        root, books = self.root, self.books
        self._saving = self.pool.start(
            lambda _: core.save_corrections(root, books), self._saved, self._not_saved)

    def _saved(self, _=None):
        self._saving = None
        if self._dirty:
            self.save_now()

    def _not_saved(self, error):
        self._saving = None
        self._dirty = True  # tried again with the next correction, or before leaving
        self.save_failed.emit(tr("Your corrections could not be saved: {reason}", reason=reason(error)))

    def flush(self) -> str:
        """Save now, before leaving the library. Returns why it could not be done, or nothing."""
        self._timer.stop()
        if self._saving and self._saving.wait(5000) and self._saving.error:
            self._dirty = True
        if self._dirty and self.root is not None:
            try:
                core.save_corrections(self.root, self.books)
            except Exception as error:  # whatever it is, the user has to know that the work is not safe
                log.exception("Could not save corrections")
                return reason(error)
            self._dirty = False
        return ""

    def discard_unsaved(self) -> None:
        self._timer.stop()
        self._dirty = False

    # --- looking at the library

    def forget_search(self) -> None:
        """Genre names are part of what is searched, and they change with the language."""
        self._search.clear()

    def matches(self, kind: str, value: str = "", text: str = "") -> list[Book]:
        books = self.books
        if kind == "review":
            books = [b for b in books if b.needs_review]
        elif kind == "noauthor":
            books = [b for b in books if not b.author]
        elif kind == "excluded":
            books = [b for b in books if not b.selected]
        elif kind == "duplicates":
            books = [b for b in books if b.uid in self._duplicate_uids]
        elif kind != "all":
            books = [b for b in books if getattr(b, kind) == value]
        words = fold(text).split()
        if words:
            books = [b for b in books if all(w in self._haystack(b) for w in words)]
        return books

    def _haystack(self, b: Book) -> str:
        found = self._search.get(b.uid)
        if found is None:
            parts = [b.title, b.author, b.co_authors, b.series, tr(b.genre) if b.genre else "", b.publisher, b.isbn,
                     b.year, *(f.name for f in b.files)]
            found = self._search[b.uid] = fold("\n".join(parts))
        return found

    def facet(self, field: str) -> list[tuple[str, int]]:
        """Values of a field with how many books have each, the empty value left out."""
        counts = Counter(getattr(b, field) for b in self.books)
        counts.pop("", None)
        if field in ("genre", "language"):
            return counts.most_common()
        return sorted(counts.items(), key=lambda kv: fold(kv[0]))

    def values(self, field: str) -> list[str]:
        return [v for v, _ in self.facet(field)]

    # --- duplicates

    def find_duplicates(self, done, failed, stopped, progress):
        books = self.books

        def work(task):
            return core.find_duplicates(books, lambda *a: task.report(a[-2:]), task.cancelled)

        return self.pool.start(work, done, failed, stopped, progress)

    def set_duplicates(self, groups: list[list[Path]]) -> None:
        self.duplicates = groups
        paths = {p for g in groups for p in g}
        self._duplicate_uids = {b.uid for b in self.books if paths.intersection(b.files)}
        self.duplicates_changed.emit()

    def duplicate_count(self) -> int:
        return len(self._duplicate_uids)

    def twins(self, path: Path) -> list[Path]:
        for g in self.duplicates or []:
            if path in g:
                return [p for p in g if p != path]
        return []
