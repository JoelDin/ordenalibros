"""The data that travels between the core and whoever shows it. No logic beyond trivial properties."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class Confidence(str, Enum):
    MANUAL = "manual"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class Cancelled(Exception):
    """The user asked to stop."""


_uids = itertools.count(1)


def _next_uid() -> str:
    return f"b{next(_uids)}"


@dataclass(eq=False)
class Book:
    """One work, stored in one or more files."""

    title: str
    author: str = ""  # empty when unknown
    co_authors: str = ""
    series: str = ""
    number: str = ""
    genre: str = ""  # one of GENRES, or empty when undetermined
    language: str = ""  # ISO 639-1 when known
    year: str = ""
    publisher: str = ""
    isbn: str = ""
    description: str = ""
    pages: int = 0
    author_confidence: Confidence = Confidence.NONE
    genre_confidence: Confidence = Confidence.NONE
    files: list[Path] = field(default_factory=list)
    size: int = 0
    warnings: list[str] = field(default_factory=list)
    selected: bool = True  # include it in the copy
    # Which fields the user has typed; only those are remembered between sessions.
    edited: set[str] = field(default_factory=set, repr=False)
    # Size of each file, to plan a copy without asking the disk again.
    sizes: dict[Path, int] = field(default_factory=dict, repr=False)
    # When each file was last modified, to notice changes.
    times: dict[Path, int] = field(default_factory=dict, repr=False)
    _uid: str = field(default_factory=_next_uid, init=False, repr=False)

    @property
    def formats(self) -> list[str]:
        return sorted({f.suffix.strip(". ").upper() for f in self.files} - {""})

    @property
    def needs_review(self) -> bool:
        return self.author_confidence in (Confidence.LOW, Confidence.NONE)

    @property
    def uid(self) -> str:
        """Stable within a session."""
        return self._uid


@dataclass
class ScanResult:
    root: Path
    books: list[Book] = field(default_factory=list)
    ignored: int = 0  # files that are not books
    errors: list[str] = field(default_factory=list)  # folders that could not be read
    restored: int = 0  # books whose saved corrections were applied again
    skipped: list[Path] = field(default_factory=list)  # folders not looked into: earlier copies and `exclude`
    kept: bool = False  # it can be seen later without its disk
    from_memory: bool = False  # this is that saved copy: the disk was not read
    connected: bool = True  # whether its files can be opened now


class CopyStatus(str, Enum):
    PENDING = "pending"
    COPIED = "copied"
    ALREADY_THERE = "already_there"
    DUPLICATE = "duplicate"
    ERROR = "error"


@dataclass
class CopyItem:
    source: Path
    target: Path
    book: Book
    size: int = 0
    status: CopyStatus = CopyStatus.PENDING
    detail: str = ""
    base: Path | None = None  # the destination folder: the target must end up inside it


@dataclass
class CopyProgress:
    index: int  # files finished
    total: int
    name: str
    bytes_done: int
    bytes_total: int


@dataclass
class CopyReport:
    items: list[CopyItem] = field(default_factory=list)
    cancelled: bool = False
    out_of_space: bool = False
    destination_lost: bool = False  # the disk was unplugged halfway
    seconds: float = 0.0
    bytes_copied: int = 0

    def count(self, status: CopyStatus) -> int:
        return sum(i.status == status for i in self.items)


@dataclass
class Suggestion:
    """What an online catalogue says about a book."""

    source: str
    title: str = ""
    author: str = ""
    series: str = ""
    number: str = ""
    genre: str = ""
    year: str = ""
    publisher: str = ""
    isbn: str = ""
    language: str = ""
    score: float = 0.0  # 0..1, how well it matches the book
    url: str = ""


class LookupFailed(Exception):
    """The online catalogue could not be reached or did not answer properly."""
