"""Shared by the tests of the window."""
import time

from PySide6.QtWidgets import QApplication


def wait(until, seconds=15):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, "it took too long"
        QApplication.processEvents()
        time.sleep(0.002)


def book(window, title):
    return next(b for b in window.session.books if b.title == title)


def select(window, *titles):
    window.library.select_uids([book(window, t).uid for t in titles])
    QApplication.processEvents()
