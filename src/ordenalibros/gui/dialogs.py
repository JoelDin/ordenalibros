"""Settings, keyboard shortcuts and about."""
from __future__ import annotations

from importlib import resources

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from ordenalibros import __version__
from ordenalibros.core import offline
from ordenalibros.i18n import LANGUAGES, tr

from . import settings
from .detail import human_size
from .theme import S1, S2, S3, S4, S5, S6, color, font, theme
from .widgets import Button, Check, Combo, Segmented, ask, label

HOME = "https://github.com/JoelDin/ordenalibros"


class Emblem(QWidget):
    """The app icon, sharp at any size."""

    _svg: QSvgRenderer | None = None

    def __init__(self, size: int):
        super().__init__()
        self.setFixedSize(size, size)

    @classmethod
    def renderer(cls) -> QSvgRenderer:
        if cls._svg is None:
            cls._svg = QSvgRenderer((resources.files("ordenalibros") / "assets" / "icon.svg").read_bytes())
        return cls._svg

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.renderer().render(p, QRectF(self.rect()))


def app_pixmap(size: int) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    Emblem.renderer().render(p, QRectF(0, 0, size, size))
    p.end()
    return pix


class _Dialog(QDialog):
    def __init__(self, parent, title: str, width: int):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(S5, S5, S5, S4)
        self.col.setSpacing(S3)
        self.col.addWidget(label(title, "h1"))

    def close_button(self) -> None:
        self.col.addSpacing(S2)
        done = Button(tr("Close"))
        done.clicked.connect(self.accept)
        done.setDefault(True)
        self.col.addWidget(done, 0, Qt.AlignmentFlag.AlignRight)


class SettingsDialog(_Dialog):
    language_chosen = Signal(str)
    forget = Signal()
    keep = Signal(bool)

    def __init__(self, parent, busy: bool, has_library: bool, connected: bool = True):
        super().__init__(parent, tr("Settings"), 480)
        grid = QGridLayout()
        grid.setHorizontalSpacing(S6)
        grid.setVerticalSpacing(S4)
        grid.setColumnStretch(1, 1)
        look = Segmented([("system", tr("Like the system"), ""), ("light", tr("Light"), ""), ("dark", tr("Dark"), "")],
                         theme.mode)
        look.chosen.connect(self._theme)
        self.look = look
        grid.addWidget(label(tr("Appearance")), 0, 0)
        grid.addWidget(look, 0, 1, Qt.AlignmentFlag.AlignLeft)
        self.language = Combo()
        self.language.addItem(tr("Like the system"), "")
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.get("language"))))
        self.language.setEnabled(not busy)
        self.language.setAccessibleName(tr("Language"))
        self.language.activated.connect(lambda _: self.language_chosen.emit(self.language.currentData()))
        grid.addWidget(label(tr("Language")), 1, 0)
        side = QVBoxLayout()
        side.setSpacing(S1)
        side.addWidget(self.language, 0, Qt.AlignmentFlag.AlignLeft)
        if busy:
            side.addWidget(label(tr("Available when the current task finishes."), "small"))
        grid.addLayout(side, 1, 1)
        still = Check(tr("Reduce motion"))
        still.setChecked(settings.get("reduce_motion"))
        still.toggled.connect(lambda on: settings.put("reduce_motion", on))
        grid.addWidget(label(tr("Animations")), 2, 0)
        grid.addWidget(still, 2, 1)
        fresh = Check(tr("Look for new books now and then"))
        fresh.setChecked(settings.get("auto_update"))
        fresh.toggled.connect(lambda on: settings.put("auto_update", on))
        fresh.setToolTip(tr("Only looks at the folder of the open library, and reads what is new."))
        grid.addWidget(label(tr("Library")), 3, 0)
        grid.addWidget(fresh, 3, 1)
        self.col.addSpacing(S2)
        self.col.addLayout(grid)
        self.col.addSpacing(S4)
        self.col.addWidget(label(tr("Saved corrections"), "h3"))
        self.col.addWidget(label(tr("What you correct is remembered on this computer and applied again the next time "
                                    "you open the folder. Your books are not modified."), "muted", wrap=True))
        drop = Button(tr("Forget the corrections of this folder"), kind="danger")
        drop.setEnabled(has_library and not busy)
        drop.clicked.connect(self.forget)
        self.col.addWidget(drop)
        self.col.addSpacing(S4)
        self.col.addWidget(label(tr("Saved libraries"), "h3"))
        self.col.addWidget(label(tr("They open at once, and those on external disks can be seen when the disk is not "
                                    "connected. Only the list and small covers are kept, never the books."),
                                 "muted", wrap=True))
        used = offline.space_used()
        text = tr("Keep a copy of the list and the covers")
        kept = Check(f"{text} ({human_size(used)})" if used else text)
        kept.setChecked(settings.get("keep_library"))
        kept.setEnabled(not busy and connected)  # it is all there is while the disk is away
        kept.clicked.connect(self._keep)
        self.kept = kept
        self.col.addWidget(kept)
        self.close_button()

    def _keep(self, on: bool) -> None:
        """Nothing is deleted without asking: making it again needs the disk and some time."""
        if not on and offline.space_used() and not ask(
                self, tr("Delete the saved libraries?"),
                tr("You will need the disks to see your libraries, and reading them again takes a while. Your books "
                   "and your corrections are not touched."), tr("Delete them"), danger=True):
            self.kept.setChecked(True)
            return
        self.keep.emit(on)
        self.kept.setText(tr("Keep a copy of the list and the covers"))

    @staticmethod
    def _theme(mode: str) -> None:
        settings.put("theme", mode)
        theme.apply(mode)


SHORTCUTS = {  # name: keys, also used by the window to create them
    "open": "Ctrl+O", "update": "F5", "search": "Ctrl+F", "undo": "Ctrl+Z", "redo": "Ctrl+Shift+Z",
    "view": "Ctrl+T", "bigger": "Ctrl++", "smaller": "Ctrl+-", "sidebar": "F9", "panel": "Ctrl+I",
    "next": "F8", "confirm": "F7",
    "copy": "Ctrl+Return", "export": "Ctrl+E", "settings": "Ctrl+,", "help": "F1", "quit": "Ctrl+Q",
}


class _Keys(QWidget):
    """A key combination drawn as key caps."""

    def __init__(self, keys: str):
        super().__init__()
        text = QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)
        plus = text.endswith("++")  # Ctrl++ is Ctrl and the plus key
        names = {"Return": tr("Enter"), "Space": tr("Space")}
        self.parts = [names.get(k, k) for k in ((text[:-2].split("+") + ["+"]) if plus else text.split("+"))]
        self.setAccessibleName(text)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def _widths(self):
        m = self.fontMetrics()
        return [max(26, m.horizontalAdvance(k) + 16) for k in self.parts]

    def sizeHint(self):
        return QSize(sum(self._widths()) + 5 * (len(self.parts) - 1), 26)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 0
        for k, w in zip(self.parts, self._widths(), strict=True):
            p.setPen(color("edge"))
            p.setBrush(color("raised"))
            p.drawRoundedRect(QRectF(x + 0.5, 1.5, w - 1, 23), 5, 5)
            p.setFont(font(12, 600))
            p.setPen(color("ink"))
            p.drawText(QRectF(x, 1, w, 24), Qt.AlignmentFlag.AlignCenter, k)
            x += w + 5


class ShortcutsDialog(_Dialog):
    def __init__(self, parent):
        super().__init__(parent, tr("Keyboard shortcuts"), 660)
        rows = [
            (tr("Open a folder"), "open"), (tr("Update the library"), "update"), (tr("Search"), "search"),
            (tr("Undo"), "undo"), (tr("Redo"), "redo"), (tr("Edit the selected book"), "Return"),
            (tr("Next doubtful book"), "next"), (tr("Confirm author"), "confirm"),
            (tr("Include or leave out"), "Space"), (tr("Make a sorted copy"), "copy"), (tr("Export"), "export"),
            (tr("Shelves or table"), "view"), (tr("Larger covers"), "bigger"), (tr("Smaller covers"), "smaller"),
            (tr("Filters"), "sidebar"), (tr("Book details"), "panel"), (tr("Settings"), "settings"),
            (tr("This help"), "help"),
        ]
        grid = QGridLayout()
        grid.setHorizontalSpacing(S3)
        grid.setVerticalSpacing(S3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(3, 1)
        grid.setColumnMinimumWidth(2, S5)
        half = (len(rows) + 1) // 2
        for i, (text, key) in enumerate(rows):
            r, c = i % half, 3 * (i // half)
            grid.addWidget(label(text), r, c)
            grid.addWidget(_Keys(SHORTCUTS.get(key, key)), r, c + 1, Qt.AlignmentFlag.AlignRight)
        self.col.addSpacing(S1)
        self.col.addLayout(grid)
        self.close_button()


class AboutDialog(_Dialog):
    def __init__(self, parent):
        super().__init__(parent, "OrdenaLibros", 420)
        title = self.col.takeAt(0).widget()
        row = QHBoxLayout()
        row.setSpacing(S4)
        row.addWidget(Emblem(72))
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addStretch()
        names.addWidget(title)
        names.addWidget(label(tr("Version {v}", v=__version__), "muted"))
        names.addStretch()
        row.addLayout(names, 1)
        self.col.addLayout(row)
        self.col.addWidget(label(tr("Sorts ebooks into folders by author and series, without touching the originals."),
                                 wrap=True))
        self.col.addWidget(label(tr("Free software under the GNU Affero General Public License 3.0. It comes with no "
                                    "warranty."), "muted", wrap=True))
        link = Button(tr("Source code and help"), "open")
        link.setToolTip(HOME)
        link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(HOME)))
        self.col.addWidget(link)
        self.close_button()


class ListDialog(_Dialog):
    """A plain list of messages that can be copied."""

    def __init__(self, parent, title: str, lines: list[str], note: str = ""):
        super().__init__(parent, title, 560)
        if note:
            self.col.addWidget(label(note, "muted", wrap=True))
        box = QPlainTextEdit("\n".join(lines))
        box.setReadOnly(True)
        box.setMinimumHeight(max(90, min(220, 40 + 18 * (len(lines) + "".join(lines).count("\n")))))
        self.col.addWidget(box)
        self.close_button()
