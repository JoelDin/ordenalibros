"""The whole analysis: find the books, read them and classify them."""

from __future__ import annotations

import time
from collections.abc import Iterable
from pathlib import Path

from .classify import classify
from .corrections import reapply
from .model import Cancelled, ScanResult
from .readers import read_all
from .scan import find_books


def analyze(
    root: Path,
    exclude: Path | Iterable[Path] | None = None,
    progress=lambda phase, done, total: None,
    cancelled=lambda: False,
) -> ScanResult:
    """Look at a folder without touching it. Phases: «scan» (total 0, not known yet), «read» and «classify»."""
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
    return ScanResult(root, books, found.ignored, found.errors, reapply(root, books), found.skipped)
