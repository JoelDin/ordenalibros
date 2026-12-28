"""Keeps the open library up to date: looks at its folder now and then, and when the user asks."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer, Signal

from ordenalibros.core import offline, refresh

from . import settings
from .session import Session, earlier_copy
from .tasks import TaskPool

log = logging.getLogger(__name__)


class Updater(QObject):
    changed = Signal()  # it started, ended, or goes on reading
    updated = Signal(object, bool)  # the Update that the session has just taken in, and whether the user asked
    up_to_date = Signal()  # the user asked and there was nothing
    suspicious = Signal(int)  # none of the known files is there: how many
    unplugged = Signal()  # the user asked and the disk is not there
    failed = Signal(object)

    EVERY = 15 * 60_000
    RETRY = 1500

    def __init__(self, pool: TaskPool, session: Session, parent=None):
        super().__init__(parent)
        self.pool, self.session = pool, session
        self.free = lambda: True  # whether the list of books can change now
        self.task = None
        self.asked = False  # by the user, who is waiting for an answer
        self.done = self.total = 0  # files being read
        self._warned = False
        self._ready = None
        self._timer = QTimer(self, interval=self.EVERY)
        self._timer.timeout.connect(self.check)
        self._wait = QTimer(self, singleShot=True, interval=self.RETRY)
        self._wait.timeout.connect(lambda: self._take_in() if self._ready else self.check())

    @property
    def reading(self) -> bool:
        return self.task is not None and self.total > 0

    def open(self, look_now: bool) -> None:
        """A library has just been opened."""
        self.stop()
        self._warned = False
        self._timer.start()
        if look_now:
            self.check()

    def stop(self) -> None:
        self._timer.stop()
        self._wait.stop()
        self._ready = None
        self.asked = False
        self.total = 0
        if self.task:
            self.task.cancel()
            self.task = None
            self.changed.emit()

    def check(self, asked: bool = False) -> None:
        """Look for changes in the background, and read what is new."""
        if self.session.result is None or not asked and not settings.get("auto_update"):
            return
        self.asked = self.asked or asked
        if self.task or self._ready:
            return
        if not asked and not self.free():
            self._wait.start()
            return
        root, books = self.session.root, self.session.books
        left_out, keep = earlier_copy(root), self.session.result.kept
        self.done = self.total = 0

        def work(task):
            changes = refresh.look(root, books, left_out, task.cancelled)
            if not changes or changes.suspicious and not self.asked:
                return changes
            return refresh.refresh(changes, books, keep, lambda *a: task.report(a), task.cancelled)

        def current(slot):  # what a task that was left behind says does not matter
            def call(*args):
                if self.task is task:
                    slot(*args)
            return call

        task = None
        task = self.task = self.pool.start(work, current(self._found), current(self._failed), current(self._over),
                                           current(self._progress))
        self.changed.emit()

    def _progress(self, value) -> None:
        self.done, self.total = value
        self.changed.emit()

    def _over(self) -> bool:
        asked, self.asked = self.asked, False
        self.task, self.total = None, 0
        self.changed.emit()
        return asked

    def _failed(self, error) -> None:
        asked = self._over()
        if isinstance(error, offline.Disconnected):
            if asked:
                self.unplugged.emit()
        elif asked:
            self.failed.emit(error)

    def _found(self, found) -> None:
        asked = self._over()
        if isinstance(found, refresh.Update):
            self._ready = (found, asked)
            self._take_in()
        elif found:
            if asked:  # the user asked while it was looking on its own
                self.check(asked=True)
            elif not self._warned:
                self._warned = True
                self.suspicious.emit(len(found.missing))
        elif asked:
            self.up_to_date.emit()

    def _take_in(self) -> None:
        """Change the list, when that does not get in the way of what the user is doing."""
        if self._ready is None:
            return
        if not self.free():
            self._wait.start()
            return
        (update, asked), self._ready = self._ready, None
        self.session.update(update)
        self.updated.emit(update, asked)
