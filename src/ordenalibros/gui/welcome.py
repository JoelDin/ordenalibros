"""The first page, where a folder is chosen, and the one shown while it is read."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics, QImage, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ordenalibros.core import offline
from ordenalibros.i18n import tr

from . import icons, settings
from .covers import bind, generate
from .session import num
from .theme import S1, S2, S3, S4, S6, color, font, heading
from .widgets import Button, SpineShelf, label, paint_shelf


def short_path(path: str) -> str:
    home = str(Path.home())
    return "~" + path[len(home):] if path.startswith(home) else path


class _Drop(QPushButton):
    """The whole box is a button; folders can be dropped on it or anywhere else."""

    def __init__(self):
        super().__init__()
        self.hot = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(tr("Choose a folder"))

    def sizeHint(self):
        return QSize(400, 138)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lively = self.hot or self.underMouse() or self.hasFocus()
        pen = QPen(color("accent" if lively else "edge"), 2 if lively else 1.5)
        if not self.hot:
            pen.setStyle(Qt.PenStyle.CustomDashLine)
            pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.setBrush(color("tint" if self.hot else "surface"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        text = tr("Drop it here") if self.hot else tr("Drop your books folder here")
        p.setFont(font(16, 600))
        p.setPen(color("ink"))
        p.drawText(QRectF(0, 24, self.width(), 26), Qt.AlignmentFlag.AlignCenter, text)
        choose = tr("Choose a folder")
        f = font(13, 600)
        w = QFontMetrics(f).horizontalAdvance(choose) + 58
        r = QRectF((self.width() - w) / 2, 68, w, 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("accent_hover" if self.underMouse() else "accent"))
        p.drawRoundedRect(r, 8, 8)
        icons.draw(p, "folder", QRectF(r.left() + 16, r.top() + 11, 18, 18), color("on_accent"))
        p.setFont(f)
        p.setPen(color("on_accent"))
        p.drawText(r.adjusted(42, 0, 0, 0), int(Qt.AlignmentFlag.AlignVCenter), choose)


class _Recent(QPushButton):
    """A folder opened before: its name, and where it is."""

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.saved = offline.saved(Path(path)) and not offline.available(Path(path))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(path)

    def sizeHint(self):
        return QSize(300, 34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        lively = self.underMouse() or self.hasFocus()
        if self.hasFocus():
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 8, 8)
        icons.draw(p, "folder", QRectF(4, 8, 18, 18), color("accent"))
        name = Path(self.path).name or self.path
        where = tr("Saved · Disk not connected") if self.saved else short_path(str(Path(self.path).parent))
        p.setFont(font(13, 600))
        p.setPen(color("accent" if lively else "ink"))
        half = r.width() * 0.5
        name = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(half))
        p.drawText(QRectF(32, 0, half + 4, r.height()), int(Qt.AlignmentFlag.AlignVCenter), name)
        x = 32 + p.fontMetrics().horizontalAdvance(name) + 12
        p.setFont(font(13))
        p.setPen(color("ink2"))
        cut = p.fontMetrics().elidedText(where, Qt.TextElideMode.ElideMiddle, int(r.width() - x - 14))
        self.setToolTip(self.path)
        p.drawText(QRectF(x, 0, r.width() - x, r.height()), int(Qt.AlignmentFlag.AlignVCenter), cut)


class _Star(Button):
    """Marks the favourite library, the one shown first and large."""

    def __init__(self, path: str, on: bool):
        super().__init__(icon="star-full" if on else "star", kind="ghost",
                         tip=tr("It is your favourite library") if on else tr("Make it my favourite library"))
        self.path, self.on = path, on

    def _content(self, p, ink):
        super()._content(p, color("ribbon") if self.on else color("ink2"))


class _Library(QPushButton):
    """The favourite library, or the last one, large: some of its covers, how many books, and whether its disk is
    connected."""

    COVER = 132

    def __init__(self, path: str, favourite: bool):
        super().__init__()
        self.path, self.favourite = path, favourite
        folder = Path(path)
        self.connected = offline.available(folder)
        self.saved = offline.saved(folder) and not self.connected
        self.facts = settings.summary(path)
        self.covers: dict[float, list[QImage]] = {}
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.name = folder.name or path
        self.setAccessibleName(f"{self.name}. {self.count()}. {self.state()[1]}")
        self.setToolTip(path)
        self.star = _Star(path, favourite)
        self.star.setParent(self)
        self.star.setFixedSize(self.star.sizeHint())

    def count(self) -> str:
        books, authors = self.facts.get("books"), self.facts.get("authors")
        if not isinstance(books, int) or not isinstance(authors, int):
            return short_path(self.path)
        return (tr("1 book") if books == 1 else tr("{n} books", n=num(books))) + " · " + (
            tr("1 author") if authors == 1 else tr("{n} authors", n=num(authors)))

    def state(self) -> tuple[str, str]:
        """Icon and text."""
        if self.connected:
            return "folder", short_path(self.path)
        return "disk", tr("Saved · Disk not connected") if self.saved else tr("Disk not connected")

    def sizeHint(self):
        return QSize(500, 212)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.star.move(self.width() - self.star.width() - 10, 10)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)

    def _pictures(self, dpr: float) -> list[QImage]:
        """Real covers if they are saved, drawn ones if not."""
        if dpr not in self.covers:
            h = round(self.COVER * dpr)
            real = [QImage.fromData(d) for d in offline.some_covers(Path(self.path), 4)]
            found = [bind(i, h) for i in real if not i.isNull()]
            for pair in self.facts.get("titles") or []:
                if len(found) < 4 and isinstance(pair, list) and len(pair) == 2:
                    found.append(generate(str(pair[0]), str(pair[1]), h))
            self.covers[dpr] = found
        return self.covers[dpr]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        lively = self.underMouse() or self.hasFocus()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(color("accent" if lively else "line"), 2 if lively else 1))
        p.setBrush(color("surface"))
        p.drawRoundedRect(r, 14, 14)
        vcenter = int(Qt.AlignmentFlag.AlignVCenter)
        # the covers, standing on a shelf at the right
        dpr, pictures = icons.density(p), self._pictures(icons.density(p))
        floor, x = r.bottom() - 30, r.right() - 28
        shown = []
        room = r.width() * 0.5
        for image in pictures:
            w, h = image.width() / dpr, image.height() / dpr
            if room < w:
                break
            room -= w + 8
            x -= w
            shown.append((QRectF(x, floor - h, w, h), image))
            x -= 8
        left = r.left() + 26
        width = (shown[-1][0].left() if shown else r.right()) - left - 20
        if shown:
            shelf = shown[-1][0].left() - 12
            paint_shelf(p, shelf, floor, r.right() - 16 - shelf)
            for box, image in shown:
                p.drawImage(box, image)
        # the words
        p.setFont(font(12.5, 600))
        p.setPen(color("ink2"))
        p.drawText(QRectF(left, 20, width, 24), vcenter,
                   tr("Favourite library") if self.favourite else tr("Last library"))

        def line(text, y, height, f, role, at=left, wide=width):
            p.setFont(f)
            p.setPen(color(role))
            p.drawText(QRectF(at, y, wide, height), vcenter,
                       p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(wide)))

        line(self.name, 50, 38, heading(30), "ink")
        line(self.count(), 90, 22, font(14), "ink")
        icon, text = self.state()
        icons.draw(p, icon, QRectF(left, 117, 16, 16), color("ink2"))
        line(text, 114, 22, font(13), "ink2", left + 24, width - 24)
        f = font(13, 600)
        w = QFontMetrics(f).horizontalAdvance(tr("Open")) + 62
        button = QRectF(left, r.bottom() - 58, w, 38)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("accent_hover" if lively else "accent"))
        p.drawRoundedRect(button, 8, 8)
        icons.draw(p, "books", QRectF(button.left() + 16, button.top() + 10, 18, 18), color("on_accent"))
        p.setFont(f)
        p.setPen(color("on_accent"))
        p.drawText(button.adjusted(42, 0, 0, 0), vcenter, tr("Open"))


def _column(page: QWidget, width: int) -> QVBoxLayout:
    """A centred column of limited width."""
    row = QHBoxLayout(page)
    row.setContentsMargins(S6, S4, S6, S4)
    host = QWidget()
    host.setMaximumWidth(width)
    row.addStretch(1)
    row.addWidget(host, 1000)
    row.addStretch(1)
    col = QVBoxLayout(host)
    col.setContentsMargins(0, 0, 0, 0)
    return col


class WelcomePage(QWidget):
    choose = Signal()
    open_folder = Signal(str)

    def __init__(self):
        super().__init__()
        col = _column(self, 660)
        col.setSpacing(0)
        col.addStretch(3)
        self.shelf = SpineShelf(116, 1.0)
        col.addWidget(self.shelf)
        col.addSpacing(S4)
        self.title = label("", "hero", wrap=True)
        col.addWidget(self.title)
        col.addSpacing(S2)
        self.lead = label(tr("Choose a folder, check who wrote what, and get a tidy copy sorted by author and "
                             "series, with a list of everything you own."), "lead", wrap=True)
        col.addWidget(self.lead)
        self.library: _Library | None = None  # the large one
        self.large = QVBoxLayout()
        self.large.setContentsMargins(0, S1, 0, 0)
        col.addLayout(self.large)
        self.recent_title = label(tr("Other libraries"), "h3")
        col.addSpacing(S4)
        col.addWidget(self.recent_title)
        self.recent = QVBoxLayout()
        self.recent.setSpacing(0)
        col.addLayout(self.recent)
        col.addSpacing(S4)
        self.drop = _Drop()
        self.drop.clicked.connect(self.choose)
        col.addWidget(self.drop)
        col.addSpacing(S3)
        self.promise = _Promise(tr("Your original files are never moved, renamed or changed."))
        col.addWidget(self.promise)
        col.addStretch(4)
        self.refresh()

    def refresh(self) -> None:
        for column in (self.recent, self.large):
            while column.count():
                old = column.takeAt(0).widget()
                old.hide()  # it is not deleted until later
                old.deleteLater()
        favourite, folders = settings.favourite(), settings.recent()
        first = favourite or (folders[0] if folders else "")
        others = [p for p in folders if p != first][: 1 if 0 < self.height() < 640 else 4]
        self.title.setText(tr("Your library") if first else tr("Put your ebooks in order"))
        self.lead.setVisible(not first)
        self.promise.setVisible(not first)
        self.recent_title.setVisible(bool(others))
        self.library = None
        if first:
            self.library = _Library(first, first == favourite)
            self.library.clicked.connect(lambda _=False, p=first: self.open_folder.emit(p))
            self.library.star.clicked.connect(lambda _=False, s=self.library.star: self._choose_favourite(s))
            self.large.addWidget(self.library)
        for path in others:
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            line.open, line.star = _Recent(path), _Star(path, False)
            line.open.clicked.connect(lambda _=False, p=path: self.open_folder.emit(p))
            line.star.clicked.connect(lambda _=False, s=line.star: self._choose_favourite(s))
            row.addWidget(line.open, 1)
            row.addWidget(line.star)
            self.recent.addWidget(line)
        self._fit()

    def _choose_favourite(self, star: _Star) -> None:
        settings.put_favourite("" if star.on else star.path)
        # Not while the button that is about to go is still being clicked.
        QTimer.singleShot(0, self, self.refresh)

    def _fit(self) -> None:
        self.shelf.setVisible(self.height() > 610 and self.library is None)

    def showEvent(self, e):
        super().showEvent(e)
        if self.library:
            self.library.setFocus()  # Enter opens it

    def set_hot(self, on: bool) -> None:
        self.drop.hot = on
        self.drop.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()
        if (e.oldSize().height() < 640) != (self.height() < 640):
            self.refresh()


class _Promise(QWidget):
    def __init__(self, text: str):
        super().__init__()
        self.setMinimumHeight(22)
        row = QHBoxLayout(self)
        row.setContentsMargins(26, 0, 0, 0)
        row.addWidget(label(text, "muted", wrap=True))

    def paintEvent(self, _):
        icons.draw(QPainter(self), "shield", QRectF(0, (self.height() - 18) / 2, 18, 18), color("accent"))


class ScanPage(QWidget):
    cancel = Signal()

    def __init__(self):
        super().__init__()
        col = _column(self, 660)
        col.setSpacing(0)
        col.addStretch(2)
        self.title = label("", "h1", wrap=True)
        col.addWidget(self.title)
        col.addSpacing(S1)
        self.detail = label("", "muted", wrap=True)
        col.addWidget(self.detail)
        col.addSpacing(S4)
        self.shelf = SpineShelf(120)
        col.addWidget(self.shelf)
        col.addSpacing(S4)
        self.stop = Button(tr("Cancel"))
        self.stop.clicked.connect(self._cancel)
        col.addWidget(self.stop)
        col.addStretch(3)

    def start(self, root: Path) -> None:
        self.title.setText(tr("Reading “{name}”", name=root.name or str(root)))
        self.detail.setText(tr("Looking for books…"))
        self.shelf.set_value(0)
        self.stop.setEnabled(True)
        self.stop.setText(tr("Cancel"))

    def _cancel(self):
        self.stop.setEnabled(False)
        self.stop.setText(tr("Stopping…"))
        self.stop.updateGeometry()
        self.cancel.emit()

    def progress(self, value) -> None:
        phase, done, total = value
        n, t = num(done), num(total)
        if phase == "scan":
            self.detail.setText(tr("Looking for books… {n} files found", n=n))
        elif phase == "read":
            self.detail.setText(tr("Opening files: {n} of {total}", n=n, total=t))
            self.shelf.set_value(0.92 * done / total if total else 0)
        else:
            self.detail.setText(tr("Working out authors, series and genres: {n} of {total}", n=n, total=t))
            self.shelf.set_value(0.92 + 0.08 * done / total if total else 0.92)
