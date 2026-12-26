"""Starts the graphical interface."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QStyleFactory

from ordenalibros import __version__
from ordenalibros.i18n import set_language

from . import settings
from .theme import load_fonts, theme

APP_ID = "io.github.joeldin.ordenalibros"


def make_app(argv: list[str]) -> QApplication:
    """The application object with its name, fonts, theme and language ready."""
    QCoreApplication.setApplicationName("OrdenaLibros")
    QCoreApplication.setOrganizationName("OrdenaLibros")
    QCoreApplication.setApplicationVersion(__version__)
    QGuiApplication.setDesktopFileName(APP_ID)
    if sys.platform == "win32":  # otherwise the taskbar groups it with Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication.instance() or QApplication(argv)
    app.setStyle(QStyleFactory.create("Fusion"))  # the same base everywhere; the rest is painted by us
    # Threads take turns at the interpreter. With the usual 5 ms turns, painting while a preview is worked out
    # stutters for half a second in a large library.
    sys.setswitchinterval(0.0005)
    load_fonts()
    set_language(settings.get("language") or None)
    theme.apply(settings.get("theme"))
    app.styleHints().colorSchemeChanged.connect(_system_theme_changed, Qt.ConnectionType.QueuedConnection)
    return app


def _system_theme_changed(_) -> None:
    if theme.mode == "system":
        theme.apply()


def run(folder: str | None = None) -> int:
    from .window import MainWindow, window_icon

    app = make_app(sys.argv[:1])
    app.setWindowIcon(window_icon())
    window = MainWindow()
    window.show()
    if folder:
        window.open_folder(Path(folder).expanduser())
    code = app.exec()
    if not window.clean_exit:
        # A thread is stuck on a disk or network that does not answer; everything of value is saved by now.
        os._exit(code)
    return code
