"""The whole analysis: find the books, read them and classify them."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from pathlib import Path

from . import offline, refresh
from .classify import classify
from .corrections import reapply
from .model import Cancelled, ScanResult
from .readers import read_all
from .scan import find_books

log = logging.getLogger(__name__)


def analyze(
    root: Path,
    exclude: Path | Iterable[Path] | None = None,
    progress=lambda phase, done, total: None,
    cancelled=lambda: False,
    keep: bool = False,
) -> ScanResult:
    """Look at a folder without touching it. Phases: «scan» (total 0, not known yet), «read» and «classify».

    With `keep`, a small copy of the result is saved to see it without the disk: offline.load(). Books that were in
    that copy and are no longer in the folder are kept.
    """
    root = Path(root).absolute()
    if not root.is_dir():
        raise NotADirectoryError("That folder does not exist or cannot be opened")
    last = 0.0

    def scanning(done: int) -> None:
        nonlocal last
        if time.monotonic() - last > 0.1:
            last = time.monotonic()
            progress("scan", done, 0)

    found = find_books(root, exclude, scanning, cancelled)
    progress("scan", len(found.books), 0)
    progress("read", 0, len(found.books))
    data = read_all([p for p, _ in found.books], lambda done, total: progress("read", done, total), cancelled)
    if cancelled():
        raise Cancelled
    books = classify(
        root,
        data,
        {str(p): size for p, size in found.books},
        lambda done, total: progress("classify", done, total),
        cancelled,
    )
    for b in books:
        b.times = {f: found.times[f] for f in b.files}
    kept = False
    there = keep and offline.available(root)  # if it was unplugged halfway the last good copy is better
    if there:
        books = refresh.keep_missing(root, books, found)
    if there and books:
        try:
            offline.save(root, books, found.ignored)
            kept = True
        except OSError:  # the library is still useful without it
            log.warning("The library could not be saved", exc_info=True)
    return ScanResult(root, books, found.ignored, found.errors, reapply(root, books), found.skipped, kept)
