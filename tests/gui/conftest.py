import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # before Qt starts: a test must never open a window
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "src")]

import pytest  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent, QSettings  # noqa: E402
from window_helpers import wait  # noqa: E402

from ordenalibros.selftest import _epub  # noqa: E402

BOOKS = [
    ("dune.epub", "Dune", "Frank Herbert"),
    ("emma.epub", "Emma", "Jane Austen"),
    ("Persuasion.epub", "Persuasion", "Jane Austen"),
    ("cronica.epub", "Crónica de una muerte anunciada", "Gabriel García Márquez"),
    ("notes.epub", "Loose notes", ""),
]


@pytest.fixture(autouse=True)
def isolated(tmp_path_factory, monkeypatch):
    """Neither the user's settings nor their saved corrections."""
    home = tmp_path_factory.mktemp("home")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA", "HOME"):
        monkeypatch.setenv(name, str(home))
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(home))
    from ordenalibros.gui import settings

    settings.put("reduce_motion", True)
    settings.put("language", "en")


@pytest.fixture
def app(isolated):
    from ordenalibros.gui.app import make_app

    return make_app(["ordenalibros"])


@pytest.fixture
def library(tmp_path) -> Path:
    root = tmp_path / "books"
    root.mkdir()
    for name, title, author in BOOKS:
        _epub(root / name, title, author)
    (root / "copy").mkdir()
    (root / "copy" / "dune (1).epub").write_bytes((root / "dune.epub").read_bytes())
    return root


@pytest.fixture
def window(app):
    from ordenalibros.gui.window import MainWindow

    w = MainWindow()
    w.show()
    yield w
    if not w._closing:
        w.shut_down()
    assert w.clean_exit
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def opened(window, library):
    window.open_folder(library)
    wait(lambda: window.scan_task is None)
    assert window.pages.currentWidget() is window.library
    return window
