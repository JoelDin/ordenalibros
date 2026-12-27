"""A small copy of the library to see it when its disk is not connected: what is known of each book, and thumbnails.

The books themselves are never kept. Everything can be deleted at any time: it is made again from the disk.
"""

from __future__ import annotations

import hashlib
import json
import logging
import lzma
import os
import sqlite3
import threading
import time
from pathlib import Path

from .corrections import _file, data_folder, reapply
from .model import Book, Confidence, ScanResult

log = logging.getLogger(__name__)

VERSION = 1
_TEXTS = "title author co_authors series number genre language year publisher isbn description pages warnings".split()
_CONFIDENCES = ("author_confidence", "genre_confidence")


def _folder() -> Path:
    return data_folder() / "libraries"


def _path(root: Path, suffix: str) -> Path:
    return _folder() / (_file(Path(root)).stem + suffix)


def available(root: Path) -> bool:
    """Whether the folder is there. An empty one may be just the place where the disk goes."""
    try:
        with os.scandir(root) as entries:
            return next(entries, None) is not None
    except OSError:
        return False


def on_another_disk(root: Path) -> bool:
    """A library on the disk of this computer cannot be unplugged, so keeping a copy would waste space."""
    try:
        return os.stat(root).st_dev != os.stat(Path.home()).st_dev
    except OSError:
        return False


def _replace(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save(root: Path, books: list[Book], ignored: int = 0) -> None:
    """Keep what is known of the books, before the user's corrections: those have their own file."""
    root = Path(root)
    # Field by field instead of book by book: similar things together take up much less once compressed.
    data = {f: [getattr(b, f) for b in books] for f in _TEXTS}
    data |= {f: [getattr(b, f).value for b in books] for f in _CONFIDENCES}
    data["files"] = [[f.relative_to(root).as_posix() for f in b.files] for b in books]
    data["sizes"] = [[b.sizes.get(f, 0) for f in b.files] for b in books]
    data["size"] = [b.size for b in books]
    data["times"] = [[b.times.get(f) for f in b.files] for b in books]
    text = json.dumps({"version": VERSION, "ignored": ignored, "books": data}, ensure_ascii=False,
                      separators=(",", ":"))  # fmt: skip
    # surrogatepass: names in an odd encoding must come back exactly as they were
    _replace(_path(root, ".library"), lzma.compress(text.encode("utf-8", "surrogatepass"), preset=4))


def saved(root: Path) -> bool:
    return _path(root, ".library").is_file()


def load(root: Path, corrected: bool = True) -> ScanResult | None:
    """The library as it was the last time, with the corrections applied. None if there is nothing usable."""
    root = Path(root)
    try:
        data = json.loads(lzma.decompress(_path(root, ".library").read_bytes()).decode("utf-8", "surrogatepass"))
        if data["version"] != VERSION:
            return None
        fields = data["books"]
        books = []
        for i, names in enumerate(fields["files"]):
            files = [root / name for name in names]
            b = Book(**{f: fields[f][i] for f in _TEXTS}, files=files, size=fields["size"][i])
            for f in _CONFIDENCES:
                setattr(b, f, Confidence(fields[f][i]))
            b.sizes = dict(zip(files, fields["sizes"][i], strict=True))
            if "times" in fields:  # not in those saved by 1.2.0
                times = zip(files, fields["times"][i], strict=True)
                b.times = {f: t for f, t in times if t is not None}
            books.append(b)
        restored = reapply(root, books) if corrected else 0
        there = available(root)
        return ScanResult(root, books, data["ignored"], restored=restored, kept=True, from_memory=True, connected=there)
    except FileNotFoundError:
        return None
    except (OSError, EOFError, lzma.LZMAError, ValueError, KeyError, IndexError, TypeError):
        log.warning("The saved library cannot be used", exc_info=True)
        return None


def space_used() -> int:
    """Bytes that all the saved libraries take up."""
    try:
        return sum(f.stat().st_size for f in _folder().iterdir() if f.is_file())
    except OSError:
        return 0


def forget_all() -> None:
    """Delete every saved library. Corrections are kept."""
    if _folder().is_dir():
        for f in _folder().iterdir():
            if f.suffix in (".library", ".covers", ".covers-journal", ".tmp"):
                f.unlink(missing_ok=True)


class Thumbnails:
    """The small covers of one library, in a single file. May be used from any thread."""

    BATCH = 64

    def __init__(self, root: Path):
        self.root = Path(root)
        self.path = _path(self.root, ".covers")
        self._lock = threading.RLock()
        self._db: sqlite3.Connection | None = None
        self._pending = 0

    def _key(self, book: Book) -> int:
        file = book.files[0]
        name = f"{file.relative_to(self.root).as_posix()}|{book.sizes.get(file, 0)}"
        return self._number(name.encode("utf-8", "surrogatepass"))

    @staticmethod
    def _number(data: bytes) -> int:
        return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big", signed=True) or 1

    def _open(self) -> sqlite3.Connection:
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=5, check_same_thread=False)
            try:
                db.execute("PRAGMA page_size = 32768")  # small pages would leave a quarter of the file empty
                db.execute("PRAGMA auto_vacuum = FULL")
                # The same cover is only kept once, however many books share it. Image 0: the book has no cover.
                db.execute("CREATE TABLE IF NOT EXISTS covers (book INTEGER PRIMARY KEY, image INTEGER NOT NULL)")
                db.execute("CREATE TABLE IF NOT EXISTS images (id INTEGER PRIMARY KEY, data BLOB NOT NULL)")
                db.commit()
            except sqlite3.Error:
                db.close()
                raise
            self._db = db
        return self._db

    def _safely(self, work, default=None):
        """Thumbnails are not worth an error: a damaged file is thrown away and made again."""
        with self._lock:
            for _ in range(2):
                try:
                    return work(self._open())
                except sqlite3.OperationalError:  # locked by another window, disk full…
                    log.warning("Thumbnails are not available", exc_info=True)
                    return default
                except sqlite3.DatabaseError:
                    log.warning("The thumbnails are damaged: starting again", exc_info=True)
                    self.close()
                    self.path.unlink(missing_ok=True)
            return default

    def get(self, book: Book) -> bytes | None:
        query = "SELECT data FROM covers JOIN images ON image = id WHERE book = ?"
        row = self._safely(lambda db: db.execute(query, (self._key(book),)).fetchone())
        return row[0] if row else None

    def missing(self, books: list[Book]) -> list[Book]:
        """Books that have not been looked at yet."""
        known = self._safely(lambda db: {k for (k,) in db.execute("SELECT book FROM covers")}, set())
        return [b for b in books if b.files and self._key(b) not in known]

    def put(self, book: Book, image: bytes | None) -> bool:
        """Remember a cover, or that the book has none. False if it could not be written."""

        def work(db):
            number = self._number(image) if image else 0
            if image:
                db.execute("INSERT OR IGNORE INTO images VALUES (?, ?)", (number, image))
            db.execute("INSERT OR REPLACE INTO covers VALUES (?, ?)", (self._key(book), number))
            self._pending += 1
            if self._pending >= self.BATCH:
                db.commit()
                self._pending = 0
            return True

        return self._safely(work, False)

    def prune(self, books: list[Book]) -> None:
        """Forget the covers of books that are gone."""

        def work(db):
            keep = {self._key(b) for b in books if b.files}
            gone = [(k,) for (k,) in db.execute("SELECT book FROM covers") if k not in keep]
            db.executemany("DELETE FROM covers WHERE book = ?", gone)
            db.execute("DELETE FROM images WHERE id NOT IN (SELECT image FROM covers)")
            db.commit()

        self._safely(work)

    def forget(self, books: list[Book]) -> None:
        """Their files have changed, so their covers may have too."""
        self._safely(lambda db: db.executemany("DELETE FROM covers WHERE book = ?", [(self._key(b),) for b in books]))

    def some(self, n: int) -> list[bytes]:
        """A few covers, to recognise the library by."""
        return self._safely(lambda db: [d for (d,) in db.execute("SELECT data FROM images LIMIT ?", (n,))], [])

    def close(self) -> None:
        """Write what is pending. It opens again on its own if it is needed."""
        with self._lock:
            db, self._db, self._pending = self._db, None, 0
            if db:
                try:
                    db.commit()
                except sqlite3.Error:
                    log.warning("The last thumbnails were not saved", exc_info=True)
                db.close()


def some_covers(root: Path, n: int) -> list[bytes]:
    """A few covers of a saved library, to recognise it by."""
    thumbnails = Thumbnails(root)
    if not thumbnails.path.is_file():
        return []
    try:
        return thumbnails.some(n)
    finally:
        thumbnails.close()


class Disconnected(Exception):
    """The disk went away halfway."""


def keep_covers(
    thumbnails: Thumbnails,
    books: list[Book],
    shrink,
    height: int,
    progress=lambda done, total: None,
    cancelled=lambda: False,
    wait=lambda: False,
) -> None:
    """Save the covers that are still missing, with shrink(jpeg) -> bytes. While wait() is true it lets others work."""
    from . import workers
    from .covers import _ORDER, extract

    def hold() -> bool:
        while wait() and not cancelled():
            time.sleep(0.1)
        return cancelled()

    left = {}  # file being tried: its book and the other files it may try
    for b in thumbnails.missing(books):
        files = sorted((f for f in b.files if f.suffix.lower() in _ORDER), key=lambda f: _ORDER.index(f.suffix.lower()))
        if files:
            left[str(files[0])] = (b, files[1:])
        else:
            thumbnails.put(b, None)
    total = len(books)
    done = total - len(left)
    progress(done, total)
    stop = None

    def one(job, image):
        nonlocal done, stop
        file, _ = job
        book, others = left.pop(file)
        image = shrink(image) if isinstance(image, bytes) else None
        if image is None and not os.path.exists(file):
            if not available(thumbnails.root):
                stop = Disconnected()
                return
        elif image is None and others:
            left[str(others[0])] = (book, others[1:])  # tried in the next round
            return
        elif not thumbnails.put(book, image):
            stop = OSError("The covers could not be saved")
            return
        done += 1
        progress(done, total)

    try:
        while left and not stop and not hold():
            workers.run(
                extract, [(f, height) for f in left], one, lambda: bool(stop) or hold(), processes=3, timeout=20
            )
    finally:
        thumbnails.close()
    if stop:
        raise stop
