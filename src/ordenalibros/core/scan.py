"""Finds the books in a folder. Only looks: never opens or writes anything."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .model import Cancelled
from .paths import is_copy, long_path

EXTENSIONS = {
    ".epub",
    ".pdf",
    ".mobi",
    ".azw",
    ".azw3",
    ".azw4",
    ".kfx",
    ".prc",
    ".fb2",
    ".djvu",
    ".cbz",
    ".cbr",
    ".cb7",
    ".chm",
    ".doc",
    ".docx",
    ".odt",
    ".rtf",
    ".txt",
    ".lit",
}
AUDIO = {".m4b", ".m4a", ".mp3", ".opus", ".ogg", ".flac"}
AUDIO_SIZE = 20_000_000  # a whole audiobook; shorter ones are songs, voice notes or loose chapters


@dataclass
class Found:
    books: list[tuple[Path, int]] = field(default_factory=list)  # path and size
    times: dict[Path, int] = field(default_factory=dict)  # last modification of each one
    ignored: int = 0
    errors: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)  # paths of those errors
    skipped: list[Path] = field(default_factory=list)  # folders left out on purpose


def find_books(
    root: Path,
    exclude: Path | Iterable[Path] | None = None,
    progress=lambda done: None,
    cancelled=lambda: False,
) -> Found:
    """Walk a folder, except `exclude` and the copies made by this program.

    Links are not followed, so nothing outside the folder is read and nothing is seen twice.
    """
    found = Found()
    outside = set()
    for folder in [exclude] if isinstance(exclude, (str, os.PathLike)) else exclude or ():
        try:
            info = os.stat(folder)
            outside.add((info.st_dev, info.st_ino))  # identity: paths may differ in case or go through links
        except OSError:
            pass  # it does not exist yet, so there is nothing to skip
    pending = [str(root)]
    while pending:
        if cancelled():
            raise Cancelled
        folder = pending.pop()
        folders = []
        try:
            with os.scandir(long_path(folder)) as entries:
                for e in sorted(entries, key=lambda e: e.name):
                    if e.name.startswith("."):  # hidden files and the «._» leftovers of macOS
                        continue
                    try:
                        path = os.path.join(folder, e.name)
                        if e.is_symlink() or _is_junction(e):
                            found.ignored += 1
                        elif e.is_dir():
                            info = os.stat(long_path(path)) if outside else None
                            if info and (info.st_dev, info.st_ino) in outside or is_copy(long_path(path)):
                                found.skipped.append(Path(path))
                            else:
                                folders.append(path)
                        elif _is_book(e):
                            book, info = Path(path), e.stat()
                            found.books.append((book, info.st_size))
                            found.times[book] = int(info.st_mtime)
                        else:
                            found.ignored += 1
                    except OSError as error:
                        found.errors.append(str(error))
                        found.unread.append(os.path.join(folder, e.name))
        except OSError as error:
            found.errors.append(str(error))
            found.unread.append(folder)
        pending += reversed(folders)
        progress(len(found.books))
    return found


def _is_junction(entry: os.DirEntry) -> bool:
    """The other kind of link of Windows, which is_symlink() does not see and could make the walk endless."""
    tag = getattr(entry.stat(follow_symlinks=False), "st_reparse_tag", 0) if os.name == "nt" else 0
    return tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def _is_book(entry: os.DirEntry) -> bool:
    suffix = os.path.splitext(entry.name)[1].lower().strip()
    if suffix not in EXTENSIONS and suffix not in AUDIO:
        return False
    info = entry.stat()
    return stat.S_ISREG(info.st_mode) and (suffix in EXTENSIONS or suffix == ".m4b" or info.st_size >= AUDIO_SIZE)
