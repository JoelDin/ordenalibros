"""Brings a library that is already known up to date: only the files that are new or have changed are read.

A library only grows: books whose files are deleted from the folder stay in it.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from . import offline
from .classify import classify, order
from .corrections import EDITABLE_FIELDS, apply_edit, reapply
from .model import Book, Cancelled, _next_uid
from .readers import read_all
from .scan import Found, find_books
from .text import plain
from .workers import Worker

log = logging.getLogger(__name__)

FILL = "description year isbn publisher language pages".split()  # what another format of a book may add to it


@dataclass
class Changes:
    """What is different in the folder."""

    root: Path
    read: list[Path] = field(default_factory=list)  # new files, and those with other content
    gone: list[Path] = field(default_factory=list)  # files that are now somewhere else, see origin
    missing: list[Path] = field(default_factory=list)  # files that are nowhere: their books are kept
    origin: dict[Path, Path] = field(default_factory=dict)  # files moved or changed -> what they were before
    sizes: dict[Path, int] = field(default_factory=dict)  # of the files to read
    times: dict[Path, int] = field(default_factory=dict)
    known: int = 0  # files there were before

    def __bool__(self) -> bool:
        return bool(self.read)

    @property
    def suspicious(self) -> bool:
        """There are books, but none of those known: it may be another disk in the same place."""
        return bool(self.read) and 0 < self.known == len(self.missing)


@dataclass
class Update:
    """How to bring a list of books up to date. It works on any list with the same files, see apply()."""

    changes: Changes
    books: list[Book] = field(default_factory=list)  # new ones
    joined: list[tuple[Path, Book]] = field(default_factory=list)  # new formats of the book that has that file
    added: int = 0  # filled by apply(), for the user


def _same_time(a: int, b: int) -> bool:
    """FAT disks count in steps of 2 s and in local time, so every hour jumps when the clocks change."""
    apart = abs(a - b)
    return apart <= 2 or apart <= 14 * 3600 + 2 and min(apart % 900, -apart % 900) <= 2


def compare(root: Path, books: list[Book], found: Found) -> Changes:
    """Which files are not as they were. What could not be looked at now is supposed to be still there."""
    old = {f: b for b in books for f in b.files}
    changes = Changes(root, known=len(old))
    now = set()
    for path, size in found.books:
        now.add(path)
        book, time = old.get(path), found.times.get(path, 0)
        if book:
            before = book.times.get(path)  # not known in libraries saved by the first version that did it
            if book.sizes.get(path) == size and (before is None or _same_time(before, time)):
                continue
            changes.origin[path] = path
        changes.read.append(path)
        changes.sizes[path], changes.times[path] = size, time
    unread = set(found.unread)
    away = [f for f in old if f not in now and unread.isdisjoint((str(f), *map(str, f.parents)))]
    if away and changes.read:  # the same file in another folder, or with another name
        by_size: dict[int, list[Path]] = {}
        for f in away:
            by_size.setdefault(old[f].sizes.get(f, 0), []).append(f)
        for path in changes.read:
            same = [
                f
                for f in by_size.get(changes.sizes[path], ())
                if path not in changes.origin
                and (f.name == path.name or _same_time(old[f].times.get(f, -1), changes.times[path]))
            ]
            named = [f for f in same if f.name == path.name] or same
            if len(named) == 1:
                changes.origin[path] = named[0]
                by_size[changes.sizes[path]].remove(named[0])
    moved = set(changes.origin.values())
    changes.gone = [f for f in away if f in moved]
    changes.missing = [f for f in away if f not in moved]
    return changes


def keep_missing(root: Path, books: list[Book], found: Found) -> list[Book]:
    """After reading everything again: the books, and those of the saved library that are not in the folder now."""
    saved = offline.load(root, corrected=False)
    if saved is None:
        return books
    changes = compare(root, saved.books, found)
    here, moved = {f for f, _ in found.books}, {old: new for new, old in changes.origin.items()}
    owner = {f: b for b in books for f in b.files}
    known = {f for b in saved.books for f in b.files} | set(changes.origin)
    fresh = {_work(b): b for b in books if b.author and known.isdisjoint(b.files)}
    kept = []
    for old in saved.books:
        lost = [f for f in old.files if f not in here and f not in moved]
        if not lost:
            continue
        now = next((owner[g] for f in old.files if (g := moved.get(f, f)) in owner), None) or fresh.get(_work(old))
        if now:
            lost = [f for f in lost if f.suffix.lower() not in {g.suffix.lower() for g in now.files}]
            _set_files(now, [*now.files, *lost], {**old.sizes, **now.sizes}, {**old.times, **now.times})
        else:
            _set_files(old, lost, old.sizes, old.times)
            kept.append(old)
    return sorted([*books, *kept], key=order)


def _work(b: Book) -> tuple:
    return plain(b.title), plain(b.author), plain(b.series), b.number


def look(
    root: Path,
    books: list[Book],
    exclude: Path | Iterable[Path] | None = None,
    cancelled=lambda: False,
) -> Changes:
    """Walk the folder and compare it with what is known. Opens no book."""
    if not offline.available(root):
        raise offline.Disconnected
    found = find_books(root, exclude, cancelled=cancelled)
    if not offline.available(root):  # unplugged halfway
        raise offline.Disconnected
    return compare(root, books, found)


def refresh(
    changes: Changes,
    books: list[Book],
    keep: bool = False,
    progress=lambda done, total: None,
    cancelled=lambda: False,
) -> Update:
    """Read what is new and place it among what is known. `books` is not modified: apply() does that.

    With `keep`, the saved library is brought up to date too.
    """
    root = changes.root
    data = read_all(changes.read, progress, cancelled) if changes.read else {}
    if cancelled():
        raise Cancelled
    if not offline.available(root):  # or every file would look damaged
        raise offline.Disconnected
    saved = keep and offline.saved(root)
    # In another process: with a large library it takes seconds, and the window would stutter.
    worker = Worker(_place)
    try:
        worker.send((changes, data, None if saved else books, keep))
        while not worker.pipe.poll(0.1):
            if cancelled():
                raise Cancelled
        update = worker.pipe.recv()
    except (EOFError, OSError) as error:
        raise RuntimeError("The library could not be updated") from error
    finally:
        worker.kill()
    if isinstance(update, str):
        raise RuntimeError(update)
    for b in update.books:
        b._uid = _next_uid()  # those of another process may be in use here
    return update


def _place(job) -> Update | str:
    """The heavy half of refresh()."""
    changes, data, books, keep = job
    try:
        ignored = 0
        if books is None:
            result = offline.load(changes.root, corrected=False)
            if result is None:
                return "The library could not be updated"
            books, ignored = result.books, result.ignored
        update = _classify_new(changes, data, books)
        if keep:
            offline.save(changes.root, apply(books, update, corrections=False), ignored)
        return update
    except Exception as error:
        log.exception("Could not update the library")
        return f"{type(error).__name__}: {error}"


def _classify_new(changes: Changes, data: dict[str, dict], books: list[Book]) -> Update:
    """Decide on the new files with the help of all the known ones, which stay as they were."""
    update = Update(changes)
    if not data:
        return update
    away = {*changes.gone, *changes.read}
    everything, sizes = {}, {str(f): n for f, n in changes.sizes.items()}
    known = {}
    for b in books:
        file = next((f for f in b.files if f not in away), None)
        if file is None:
            continue
        sure = b.author and not b.needs_review
        known[str(file)] = b
        everything[str(file)] = {
            "title": b.title,
            "authors": [b.author, *filter(None, b.co_authors.split(", "))] if sure else [],
            "series": b.series,
            "number": b.number,
            "language": b.language,
            "subjects": [b.genre] if b.genre else [],
        }
    everything.update(data)
    for b in classify(changes.root, everything, sizes):
        new = [f for f in b.files if str(f) in data]
        if not new:
            continue
        old = next((str(f) for f in b.files if str(f) in known), None)
        b.files = new
        b.sizes = {f: changes.sizes[f] for f in new}
        b.times = {f: changes.times[f] for f in new}
        b.size = sum(b.sizes.values())
        if old:
            update.joined.append((Path(old), b))
        else:
            update.books.append(b)
    return update


def apply(books: list[Book], update: Update, corrections: bool = True) -> list[Book]:
    """The books up to date, in a new list. Those that were there are the same objects, with their files changed.

    With `corrections`, new books get what the user had typed for them, and moved ones what they had.
    """
    changes = update.changes
    away, missing = {*changes.gone, *changes.read}, set(changes.missing)
    owner = {f: b for b in books for f in b.files}
    before = {new: owner[old] for new, old in changes.origin.items() if old in owner}
    touched = {id(owner[f]): owner[f] for f in away if f in owner}
    for b in touched.values():
        _set_files(b, [f for f in b.files if f not in away], b.sizes, b.times)
    for file, extra in update.joined:
        b = owner[file]
        again = {f.suffix.lower() for f in extra.files}  # a format that was deleted and is back takes its place
        files = [f for f in b.files if f not in missing or f.suffix.lower() not in again]
        files += [f for f in extra.files if f not in files]
        _set_files(b, files, {**b.sizes, **extra.sizes}, {**b.times, **extra.times})
        b.warnings = sorted({*b.warnings, *extra.warnings})
        for f in FILL:
            if not getattr(b, f) and f not in b.edited:
                setattr(b, f, getattr(extra, f))
    if corrections:
        reapply(changes.root, update.books)
        for b in update.books:
            was = next((before[f] for f in b.files if f in before), None)
            if was and not was.files:
                b.selected = was.selected
                if not b.edited and was.edited:
                    apply_edit(b, {f: getattr(was, f) for f in EDITABLE_FIELDS if f in was.edited})
    left = [b for b in books if b.files]
    replaced = {id(before[f]) for b in update.books for f in b.files if f in before and not before[f].files}
    update.added = max(0, len(update.books) - len(replaced))
    return sorted([*left, *update.books], key=order)


def _set_files(b: Book, files: list[Path], sizes: dict, times: dict) -> None:
    b.sizes = {f: sizes.get(f, 0) for f in files}
    b.times = {f: times[f] for f in files if f in times}
    b.size = sum(b.sizes.values())
    b.files = files
