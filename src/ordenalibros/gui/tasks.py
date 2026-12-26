"""Slow work off the interface thread, with cancel and pause."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QThread, Signal

from ordenalibros.core import Cancelled

log = logging.getLogger(__name__)


class Task(QThread):
    """Runs work(task) in a thread. Exactly one of done, failed or stopped is emitted."""

    progress = Signal(object)
    done = Signal(object)
    failed = Signal(object)
    stopped = Signal()

    def __init__(self, work: Callable[[Task], object], parent=None):
        super().__init__(parent)
        self._work = work
        self._cancel = threading.Event()
        self._pause = threading.Event()
        self._last = 0.0
        self.error: Exception | None = None

    def cancel(self) -> None:
        self._cancel.set()
        self._pause.clear()

    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def set_paused(self, on: bool) -> None:
        (self._pause.set if on else self._pause.clear)()

    def paused(self) -> bool:
        return self._pause.is_set()

    def report(self, value, final: bool = False) -> None:
        """Tell the interface, at most 25 times a second."""
        now = time.monotonic()
        if final or now - self._last > 0.04:
            self._last = now
            self.progress.emit(value)

    def run(self) -> None:
        try:
            result = self._work(self)
        except Cancelled:
            self.stopped.emit()
        except Exception as error:
            log.exception("Task failed")
            self.error = error
            self.failed.emit(error)
        else:
            self.done.emit(result)


class TaskPool:
    """Keeps running tasks alive and stops them all when the window closes."""

    def __init__(self):
        self._tasks: set[Task] = set()

    def start(self, work, done=None, failed=None, stopped=None, progress=None) -> Task:
        task = Task(work)
        for signal, slot in ((task.done, done), (task.failed, failed), (task.stopped, stopped),
                             (task.progress, progress)):
            if slot:
                signal.connect(slot)
        self._tasks.add(task)
        task.finished.connect(lambda: self._forget(task))
        task.start()
        return task

    def _forget(self, task: Task) -> None:
        self._tasks.discard(task)
        task.deleteLater()

    def shutdown(self, timeout_ms: int = 12000) -> bool:
        for task in self._tasks:
            task.cancel()
        deadline = time.monotonic() + timeout_ms / 1000
        for task in list(self._tasks):
            if not task.wait(max(1, int((deadline - time.monotonic()) * 1000))):
                return False
        self._tasks.clear()
        return True
