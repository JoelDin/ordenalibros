"""Seeing the library without its disk: notices when it comes and goes, and saves the covers meanwhile."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QBuffer, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage

from ordenalibros import core
from ordenalibros.core import offline

from . import settings
from .covers import RATIO, CoverStore
from .tasks import TaskPool

log = logging.getLogger(__name__)

HEIGHT = 200  # enough for the shelves
QUALITY = 40


def shrink(image: bytes) -> bytes | None:
    """A thumbnail of a few KB."""
    full = QImage.fromData(image)
    if full.isNull():
        return None
    small = full.scaled(round(HEIGHT * RATIO), HEIGHT, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    small.convertToFormat(QImage.Format.Format_RGB888).save(buffer, "WEBP", QUALITY)
    return bytes(buffer.data()) or None


def wanted(root: Path) -> bool:
    """Whether to keep a copy of this library."""
    return settings.get("keep_library") and offline.on_another_disk(root)


class Keeper(QObject):
    changed = Signal()  # the disk came or went, or saving started or ended
    progress = Signal()
    finished = Signal()

    EVERY = 2500

    def __init__(self, pool: TaskPool, store: CoverStore, parent=None):
        super().__init__(parent)
        self.pool, self.store = pool, store
        self.busy = lambda: False  # whether something more urgent is using the disk
        self.root: Path | None = None
        self.books: list = []
        self.thumbnails: offline.Thumbnails | None = None
        self.connected = True
        self.done = self.total = 0
        self.task = None
        self._look = None
        self._timer = QTimer(self, interval=self.EVERY)
        self._timer.timeout.connect(self.look)

    @property
    def saving(self) -> bool:
        return self.task is not None

    def open(self, result: core.ScanResult) -> None:
        """Take charge of a library that has just been opened."""
        self.close()
        self.root, self.books = result.root, result.books
        self.connected = not result.from_memory
        if result.kept:
            self.thumbnails = self.store.thumbnails = offline.Thumbnails(self.root)
            self._timer.start()
            if self.connected:
                self._save()
        self.changed.emit()

    def close(self, wait: bool = False) -> None:
        self._timer.stop()
        self._look = None
        if self.task:
            self.task.cancel()
            if wait:  # its files are about to be deleted
                self.task.wait(5000)
            self.task = None
        self.store.thumbnails = None
        if self.thumbnails:
            self.thumbnails.close()
        self.thumbnails = None
        self.connected = True

    def look(self) -> None:
        """Ask in the background: a network folder may take long to answer."""
        if self._look or self.root is None:
            return
        root, task = self.root, None

        def seen(connected):
            if self._look is task:
                self._look = None
                self.set_connected(connected)

        task = self._look = self.pool.start(lambda _: offline.available(root), seen)

    def set_connected(self, connected: bool) -> None:
        if connected == self.connected or self.thumbnails is None:
            return
        self.connected = connected
        self.store.clear()  # what could not be read now may be, and the other way round
        if connected:
            self._save()
        elif self.task:
            self.task.cancel()
            self.task = None
        self.changed.emit()

    def _save(self) -> None:
        thumbnails, books = self.thumbnails, self.books
        self.done, self.total = 0, len(books)

        def work(task):
            thumbnails.prune(books)
            offline.keep_covers(thumbnails, books, shrink, HEIGHT * 2, lambda *a: task.report(a), task.cancelled,
                                lambda: self.busy() or not self.store.idle())

        task = None

        def over(good):
            def slot(*_):
                if self.task is task:
                    self.task = None
                    self.changed.emit()
                    if good:
                        self.finished.emit()
            return slot

        def step(value):
            if self.task is task:
                self.done, self.total = value
                self.progress.emit()

        if thumbnails.missing(books):
            task = self.task = self.pool.start(work, over(True), over(False), over(False), step)
