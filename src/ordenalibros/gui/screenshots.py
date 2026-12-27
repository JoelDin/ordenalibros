"""Pictures of every page, taken from the real window without showing it on a screen."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QWidget

from ordenalibros.i18n import set_language

from . import settings
from .app import make_app
from .theme import theme as current_theme
from .window import MainWindow

SIZE = QSize(1360, 860)


def wait(until, seconds: float = 60) -> None:
    """Let the window live until something is true."""
    end = time.monotonic() + seconds
    while not until():
        if time.monotonic() > end:
            raise TimeoutError("The window did not get there in time")
        QApplication.processEvents()
        time.sleep(0.005)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def grab(widget: QWidget, path: Path, scale: float = 2.0) -> None:
    image = QImage(widget.size() * scale, QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(scale)
    widget.render(image)  # the first pass asks for the covers at this size
    window = widget.window()
    if isinstance(window, MainWindow):
        wait(window.store.idle)
    widget.render(image)
    image.save(str(path))


def render(folder, outdir, language: str = "en", theme: str = "light", size: QSize = SIZE) -> list:
    """Drive the window over a library and save one PNG per page: library-light.png, table-light.png...

    The sorted copy it makes, beside the library, is deleted afterwards."""
    folder, outdir = Path(folder).resolve(), Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or make_app(["ordenalibros"])
    if app.applicationName() != "OrdenaLibros":
        make_app([])
    settings.put("reduce_motion", True)
    set_language(language)
    current_theme.apply(theme)
    home, os.environ["HOME"] = os.environ.get("HOME"), str(folder.parent)  # paths are shown as ~/...
    destination = folder.parent / "Sorted books"
    if destination.exists():
        raise FileExistsError(destination)
    saved = []
    window = MainWindow()
    try:
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.resize(size)

        def shot(name: str) -> None:
            window.toast.hide()
            window.setFocus()
            QApplication.processEvents()
            path = outdir / f"{name}-{theme}.png"
            grab(window, path)
            saved.append(path)

        settings.add_recent(folder)
        window.show()
        window.show_page(window.welcome)
        shot("welcome")
        window.open_folder(folder)
        wait(lambda: window.scan_task is None)
        library = window.library
        library.set_view("grid")
        shot("library")
        settings.put_favourite(str(folder))
        wait(lambda: not window.keeper.saving)
        window.show_libraries()
        shot("favourite")
        window.show_page(library)
        books = library.model.rows
        star = next((b for b in books if b.series and len(b.title) < 40 and not b.needs_review), books[0])
        library.select_uids([star.uid])
        shot("detail")
        library.set_view("table")
        library.shelves.clearSelection()
        shot("table")
        library.set_view("grid")
        window.show_page(window.statistics)
        shot("stats")
        window.session.destination = destination
        window.organise_copy()
        planning = window.organise.planning
        wait(lambda: planning.preview is not None)
        shot("organise")
        window.organise.start_copy()
        wait(lambda: window.organise.task is None)
        shot("result")
    finally:
        window.shut_down()
        window.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        shutil.rmtree(destination, ignore_errors=True)
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home
    return saved
