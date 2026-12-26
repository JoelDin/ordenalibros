"""A small pool of helper processes. Some broken files crash or hang their reader: here only the helper dies."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterable
from multiprocessing import connection, get_context

MAX_MEMORY = 2 << 30  # per helper
CRASHED = {"error": "The file crashes its reader"}
TIMED_OUT = {"error": "The file takes too long to read"}


def _limit_memory() -> None:
    """Then a file made to fill the memory only gets a MemoryError. Other systems count memory in other ways."""
    if sys.platform == "linux":
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        most = MAX_MEMORY if hard == resource.RLIM_INFINITY else min(MAX_MEMORY, hard)
        resource.setrlimit(resource.RLIMIT_AS, (most, hard))


def _serve(pipe, function) -> None:
    _limit_memory()
    try:
        while (argument := pipe.recv()) is not None:
            pipe.send(function(argument))
    except (EOFError, KeyboardInterrupt, OSError):
        pass


class Worker:
    """One process that runs a function on one argument at a time."""

    def __init__(self, function: Callable):
        context = get_context("spawn")  # the only safe way to start processes from a program with threads
        self.pipe, theirs = context.Pipe()
        self.process = context.Process(target=_serve, args=(theirs, function), daemon=True)
        self.process.start()
        theirs.close()
        self.job = None
        self.started = 0.0

    def send(self, argument) -> None:
        self.job, self.started = argument, time.monotonic()
        self.pipe.send(argument)

    def kill(self) -> None:
        self.process.kill()
        self.process.join()
        self.pipe.close()

    def close(self) -> None:
        try:
            self.pipe.send(None)
        except OSError:
            pass
        self.process.join(2)
        self.kill()

    def call(self, argument, timeout: float):
        """Run one job. Raises EOFError if the process dies and TimeoutError if it takes too long."""
        self.send(argument)
        if not self.pipe.poll(timeout):
            raise TimeoutError
        return self.pipe.recv()


def run(
    function: Callable,
    jobs: Iterable[str],
    done: Callable[[str, dict], None],
    cancelled=lambda: False,
    processes: int | None = None,
    timeout: float = 90,
) -> None:
    """Call done(job, result) for every job, in the order they finish. Returns early when cancelled."""
    jobs = list(reversed(list(jobs)))
    wanted = min(processes or max(1, min(6, (os.cpu_count() or 2) - 1)), max(1, len(jobs) // 15 + 1))
    workers: list[Worker] = []
    clean = False
    try:
        while jobs or any(w.job for w in workers):
            if cancelled():
                return
            while jobs and len(workers) < wanted:
                workers.append(Worker(function))
            for w in list(workers):
                if w.job is None and jobs:
                    job = jobs.pop()
                    try:
                        w.send(job)
                    except OSError:  # it died while idle: the job is not to blame
                        jobs.append(job)
                        w.kill()
                        workers.remove(w)
            ready = connection.wait([w.pipe for w in workers if w.job], timeout=0.2)
            now = time.monotonic()
            for w in list(workers):
                if w.pipe in ready:
                    job, w.job = w.job, None
                    try:
                        result = w.pipe.recv()
                    except (EOFError, OSError):
                        result = dict(CRASHED)
                        w.kill()
                        workers.remove(w)
                elif w.job and now - w.started > timeout:
                    job, result = w.job, dict(TIMED_OUT)
                    w.kill()
                    workers.remove(w)
                else:
                    continue
                done(job, result)
        clean = True
    finally:
        for w in workers:
            w.close() if clean else w.kill()
