"""Copies books. Originals are opened only for reading and nothing that exists is ever overwritten.

Every copy is written to a temporary file, read back from the disk, compared, and only then given its name. Whatever
interrupts it (cancelling, a full disk, a pulled cable) there is never half a book under a final name.
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import time
from collections import Counter, defaultdict
from pathlib import Path

from ..i18n import tr
from . import offline
from .model import Book, Cancelled, CopyItem, CopyProgress, CopyReport, CopyStatus
from .paths import long_path, mark_copy
from .templates import _fold

BLOCK = 1 << 20
TEMP_PREFIX, TEMP_SUFFIX = ".ordenalibros-", ".partial"
_FULL = {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)}
_MESSAGES = {
    errno.EACCES: "Permission denied",
    errno.EPERM: "Permission denied",
    errno.EROFS: "The disk is read-only",
    errno.EIO: "The disk reported an error",
    errno.EFBIG: "The file is too large for that disk",
    errno.ENOENT: "The original is no longer there",
    errno.ENOTDIR: "A file is in the way of a folder",
    errno.EEXIST: "A file is in the way of a folder",
    errno.ENAMETOOLONG: "The name is too long for that disk",
}


class _Mismatch(OSError):
    pass


class _Escape(OSError):
    pass


class _Changed(OSError):
    pass


def _existing_ancestor(path: Path) -> Path:
    p = Path(os.path.abspath(path))
    while not os.path.lexists(p) and p != p.parent:
        p = p.parent
    return p


def check_destination(root: Path, destination: Path) -> str | None:
    """Why the copy cannot go there, or None. A folder inside the library is fine: it holds only new files."""
    if not str(destination).strip():
        return "Choose a destination folder"
    destination = Path(os.path.abspath(destination))
    base = _existing_ancestor(destination)
    if not base.is_dir():
        return "The destination is not a folder"
    try:
        # By identity and not by name: links and disks that ignore case can disguise the same folder.
        library = Path(os.path.realpath(root))
        if base == destination:
            for folder in (library, *library.parents):
                if os.path.samefile(folder, destination):
                    return (
                        "The destination cannot be the library itself"
                        if folder == library
                        else "The destination cannot contain the library"
                    )
    except OSError:
        return "The library folder cannot be read"
    if not os.access(base, os.W_OK | os.X_OK):
        return "You cannot write in the destination"
    return None


def present(root: Path, items: list[CopyItem]) -> list[CopyItem]:
    """Leave out the files that are no longer in the library. With the disk unplugged nothing can be said."""
    if not offline.available(root):
        return items
    return [i for i in items if os.path.exists(long_path(i.source))]


def space_needed(items: list[CopyItem]) -> int:
    """Bytes the copy will take, without what is already there."""
    total = 0
    for item in items:
        try:
            if os.stat(long_path(item.target)).st_size == item.size:
                continue
        except OSError:
            pass
        total += item.size
    return total


def free_space(destination: Path) -> int:
    return shutil.disk_usage(_existing_ancestor(destination)).free


def digest(path: Path | str, wait=lambda: None, limit: int | None = None) -> str:
    h = hashlib.blake2b(digest_size=20)
    with open(long_path(path), "rb") as f:
        if limit:
            h.update(f.read(limit))
            return h.hexdigest()
        while b := f.read(BLOCK):
            wait()
            h.update(b)
    return h.hexdigest()


def publish(temporary: str, target: str) -> None:
    """Give a finished file its name, failing if the name is taken."""
    try:
        os.link(temporary, target)  # unlike a rename, it never replaces a file that appeared meanwhile
    except FileExistsError:
        raise
    except OSError:  # exFAT and others have no hard links
        if os.path.lexists(target):
            raise FileExistsError(errno.EEXIST, "exists", target) from None
        os.rename(temporary, target)
    else:
        _remove(temporary)  # the book is already in its place: failing here must not say otherwise


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass  # never created, already renamed, or the disk is gone


def _remove_leftovers(folder: str) -> None:
    """Our own temporary files from a copy that a power cut interrupted."""
    with os.scandir(folder) as entries:
        for e in entries:
            if e.name.startswith(TEMP_PREFIX) and e.name.endswith(TEMP_SUFFIX):
                try:
                    old = time.time() - e.stat(follow_symlinks=False).st_ctime > 3600
                except OSError:
                    continue
                if old:
                    _remove(e.path)


def _copy_one(source: Path, target: Path, wait, written) -> str:
    folder, name = os.path.split(long_path(target))
    temporary = os.path.join(
        folder, f"{TEMP_PREFIX}{hashlib.blake2b(name.encode(), digest_size=8).hexdigest()}-{os.getpid()}{TEMP_SUFFIX}"
    )
    h = hashlib.blake2b(digest_size=20)
    done = 0
    try:
        with open(long_path(source), "rb") as original:
            info = os.fstat(original.fileno())
            _remove(temporary)
            with open(temporary, "xb") as copy_:
                while b := original.read(BLOCK):
                    wait()
                    h.update(b)
                    copy_.write(b)
                    done += len(b)
                    written(len(b))
                copy_.flush()
                os.fsync(copy_.fileno())
                if hasattr(os, "posix_fadvise"):  # so that the check reads the disk and not the memory
                    os.posix_fadvise(copy_.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            now = os.fstat(original.fileno())
        if (now.st_size, now.st_mtime_ns) != (info.st_size, info.st_mtime_ns) or done != info.st_size:
            raise _Changed  # half of one version and half of another
        if digest(temporary, wait) != h.hexdigest():
            raise _Mismatch
        try:
            os.utime(temporary, ns=(info.st_atime_ns, info.st_mtime_ns))
        except OSError:
            pass  # some disks refuse dates; the content is already checked
        publish(temporary, long_path(target))
    finally:
        _remove(temporary)
    return h.hexdigest()


class _Destination:
    """Watches that the folder we write to is still the one we started with."""

    def __init__(self, base: Path | None):
        self.base = base
        self.folders: set[Path] = set()
        if base:
            os.makedirs(long_path(base), exist_ok=True)
            mark_copy(long_path(base))
            self.device = os.stat(long_path(base)).st_dev
            self.real = os.path.realpath(base)

    def lost(self) -> bool:
        """Unplugged. Then the mount point may be an empty folder of the main disk, which must not be filled."""
        if not self.base:
            return False
        try:
            return os.stat(long_path(self.base)).st_dev != self.device
        except OSError:
            return True

    def prepare(self, folder: Path) -> None:
        if folder in self.folders:
            return
        if self.base:
            real = os.path.realpath(folder)  # before creating anything
            if real != self.real and not real.startswith(self.real.rstrip(os.sep) + os.sep):
                raise _Escape  # a link inside the destination leads somewhere else
        os.makedirs(long_path(folder), exist_ok=True)
        _remove_leftovers(long_path(folder))
        self.folders.add(folder)


def _message(e: OSError, item: CopyItem) -> str:
    if isinstance(e, _Mismatch):
        return "The copy did not match the original"
    if isinstance(e, _Changed):
        return "The original changed while it was being copied"
    if isinstance(e, _Escape):
        return "A link in the destination leads outside it"
    if e.errno == errno.ENOENT and os.path.exists(item.source):
        return "The copy could not be written"
    return _MESSAGES.get(e.errno, "") or e.strerror or str(e) or type(e).__name__


def copy(
    items: list[CopyItem],
    skip_duplicates: bool = False,
    progress=lambda p: None,
    cancelled=lambda: False,
    paused=lambda: False,
) -> CopyReport:
    """Carry out a plan. It can be stopped and run again: what is already copied and identical is not copied twice."""
    start = time.monotonic()
    report = CopyReport(items)
    total_bytes = sum(i.size for i in items)
    done_bytes = index = 0
    last = 0.0
    name = ""

    def tell(force: bool = False) -> None:
        nonlocal last
        now = time.monotonic()
        if force or now - last >= 0.08:
            last = now
            progress(CopyProgress(index, len(items), name, min(done_bytes, total_bytes), total_bytes))

    def wait() -> None:
        while paused() and not cancelled():
            time.sleep(0.05)
        if cancelled():
            raise Cancelled

    def written(n: int) -> None:
        nonlocal done_bytes
        done_bytes += n
        report.bytes_copied += n
        tell()

    sizes = Counter(i.size for i in items) if skip_duplicates else Counter()
    seen: dict[str, CopyItem] = {}
    planned = {_fold(str(i.target)) for i in items}
    destinations: dict[Path | None, _Destination] = {}
    tell(True)
    for index, item in enumerate(items):  # noqa: B007 (tell() reads index)
        name = item.source.name
        item.status, item.detail = CopyStatus.PENDING, ""
        before, copied_before = done_bytes, report.bytes_copied
        try:
            wait()
            tell()
            if item.base not in destinations:
                destinations[item.base] = _Destination(item.base)
            destination = destinations[item.base]
            if destination.lost():
                raise OSError(errno.ENODEV, "lost")
            _copy_item(item, sizes, seen, planned, destination, wait, written)
        except Cancelled:
            report.cancelled = True
            item.status = CopyStatus.PENDING
        except OSError as e:
            item.status, item.detail = CopyStatus.ERROR, _message(e, item)
            if e.errno in _FULL or getattr(e, "winerror", None) in (39, 112):
                # Going on would only give thousands of identical errors.
                item.detail, report.out_of_space = "No space left on the disk", True
            elif destinations.get(item.base) is None or destinations[item.base].lost():
                item.detail = "The destination is no longer available"
                report.destination_lost = report.cancelled = True
        if item.status is not CopyStatus.COPIED:
            report.bytes_copied = copied_before
        if report.cancelled or report.out_of_space:
            done_bytes = before
            break
        done_bytes = before + item.size
    else:
        index = len(items)
    report.seconds = time.monotonic() - start
    tell(True)
    return report


def _copy_item(
    item: CopyItem,
    sizes: Counter,
    seen: dict[str, CopyItem],
    planned: set[str],
    destination: _Destination,
    wait,
    written,
) -> None:
    fingerprint = None
    if sizes[item.size] > 1:
        fingerprint = digest(item.source, wait)
        if fingerprint in seen:
            item.status = CopyStatus.DUPLICATE
            item.detail = tr("Same content as {name}", name=seen[fingerprint].source.name)
            return
    size = os.stat(long_path(item.source)).st_size
    destination.prepare(item.target.parent)
    first, n = item.target, 1
    while True:
        while os.path.lexists(long_path(item.target)):
            try:
                same = os.stat(long_path(item.target)).st_size == size
            except OSError:  # a broken link
                same = False
            if same and os.path.isfile(long_path(item.target)):
                fingerprint = fingerprint or digest(item.source, wait)
                if digest(item.target, wait) == fingerprint:
                    item.status = CopyStatus.ALREADY_THERE
                    seen.setdefault(fingerprint, item)
                    return
            # Something else has that name: it stays, and the copy goes next to it.
            n += 1
            while _fold(str(candidate := first.with_name(f"{first.stem} ({n}){first.suffix}"))) in planned:
                n += 1
            item.target = candidate
        try:
            fingerprint = _copy_one(item.source, item.target, wait, written)
            break
        except FileExistsError:
            if not os.path.lexists(long_path(item.target)):
                raise
    item.status = CopyStatus.COPIED
    seen.setdefault(fingerprint, item)


def find_duplicates(
    books: list[Book], progress=lambda phase, done, total: None, cancelled=lambda: False
) -> list[list[Path]]:
    """Groups of byte-identical files. Compares sizes, then beginnings, then the whole content."""

    def wait() -> None:
        if cancelled():
            raise Cancelled

    by_size = defaultdict(list)
    for b in books:
        for f in b.files:
            size = b.sizes.get(f)
            try:
                by_size[os.stat(long_path(f)).st_size if size is None else size].append(f)
            except OSError:
                continue
    candidates = [(size, files) for size, files in by_size.items() if size and len(files) > 1]
    total = sum(len(files) for _, files in candidates)
    done, last, groups = 0, 0.0, []
    for size, files in candidates:
        starts = defaultdict(list)
        for f in files:
            wait()
            done += 1
            if time.monotonic() - last > 0.1 or done == total:
                last = time.monotonic()
                progress("duplicates", done, total)
            try:
                starts[digest(f, limit=1 << 16)].append(f)
            except OSError:
                continue
        for same in starts.values():
            if len(same) < 2:
                continue
            whole = defaultdict(list)
            for f in same:
                try:
                    whole[digest(f, wait) if size > 1 << 16 else ""].append(f)
                except OSError:
                    continue
            groups += [g for g in whole.values() if len(g) > 1]
    return groups
