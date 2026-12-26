"""Colours, type and spacing. Everything that paints reads the current palette from here."""
from __future__ import annotations

from dataclasses import dataclass
from importlib import resources

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

UI_FONT = "Inter"
BOOK_FONT = "Caladea"  # headings and generated covers
S1, S2, S3, S4, S5, S6 = 4, 8, 12, 16, 24, 32  # spacing scale
RADIUS = 8


@dataclass(frozen=True)
class Palette:
    dark: bool
    wall: str  # window background, the wall behind the shelves
    surface: str  # panels
    raised: str  # inputs and menus
    sunk: str  # hover and wells
    ink: str
    ink2: str  # secondary text
    line: str
    edge: str  # control outlines, 3:1 against panels
    accent: str
    accent_hover: str
    on_accent: str
    tint: str  # selected background
    ribbon: str  # the bookmark on books that need a look
    warn_ink: str
    warn_bg: str
    error: str
    shelf_top: str
    shelf_front: str
    shelf_shadow: str


LIGHT = Palette(
    dark=False, wall="#E8EDE8", surface="#F8FAF7", raised="#FFFFFF", sunk="#DDE5DD", ink="#16231D", ink2="#4B5C53",
    line="#CDD7CF", edge="#74867B", accent="#1B5E45", accent_hover="#154B37", on_accent="#FFFFFF", tint="#CFE3D7",
    ribbon="#E8A020", warn_ink="#744A00", warn_bg="#FBEBC8", error="#A8322A",
    shelf_top="#FBFDFB", shelf_front="#C3CFC6", shelf_shadow="#9FAEA4",
)
DARK = Palette(
    dark=True, wall="#121A16", surface="#19231E", raised="#223029", sunk="#26352D", ink="#E9F0EB", ink2="#A3B5AA",
    line="#2D3D35", edge="#6C8176", accent="#7DCBA3", accent_hover="#98DBB8", on_accent="#0C1A13", tint="#25493A",
    ribbon="#F2B544", warn_ink="#F5CB7C", warn_bg="#3A2F17", error="#FF9D92",
    shelf_top="#4A6156", shelf_front="#2C3C34", shelf_shadow="#080D0A",
)


class _Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode = "system"
        self.p = LIGHT

    def apply(self, mode: str | None = None) -> None:
        """mode: 'system', 'light' or 'dark'."""
        if mode:
            self.mode = mode
        app = QApplication.instance()
        dark = self.mode == "dark" or (
            self.mode == "system" and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
        self.p = DARK if dark else LIGHT
        app.setPalette(_qpalette(self.p))
        app.setStyleSheet(_stylesheet(self.p))
        self.changed.emit()


theme = _Theme()


def color(name: str, alpha: float = 1.0) -> QColor:
    c = QColor(getattr(theme.p, name))
    c.setAlphaF(alpha)
    return c


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3], strict=True)))


def font(px: float = 13, weight: int = 400, family: str = UI_FONT, italic: bool = False) -> QFont:
    f = QFont(family)
    f.setPixelSize(max(1, round(px)))
    f.setWeight(QFont.Weight(weight))
    f.setItalic(italic)
    return f


def heading(px: float = 26) -> QFont:
    return font(px, 700, BOOK_FONT)


def load_fonts() -> None:
    for item in (resources.files("ordenalibros") / "assets" / "fonts").iterdir():
        if item.name.endswith(".ttf"):
            QFontDatabase.addApplicationFontFromData(item.read_bytes())


def _qpalette(p: Palette) -> QPalette:
    q = QPalette()
    role = QPalette.ColorRole
    for r, c in (
        (role.Window, p.wall), (role.WindowText, p.ink), (role.Base, p.raised), (role.AlternateBase, p.surface),
        (role.Text, p.ink), (role.Button, p.surface), (role.ButtonText, p.ink), (role.Highlight, p.accent),
        (role.HighlightedText, p.on_accent), (role.ToolTipBase, p.ink), (role.ToolTipText, p.wall),
        (role.PlaceholderText, p.ink2), (role.Link, p.accent), (role.LinkVisited, p.accent),
        (role.Light, p.raised), (role.Mid, p.line), (role.Dark, p.edge), (role.Accent, p.accent),
    ):
        q.setColor(r, QColor(c))
    for r in (role.Text, role.WindowText, role.ButtonText):
        q.setColor(QPalette.ColorGroup.Disabled, r, QColor(p.ink2))
    return q


def _stylesheet(p: Palette) -> str:
    return f"""
* {{ font-family: "{UI_FONT}"; font-size: 13px; }}
QToolTip {{ background: {p.ink}; color: {p.wall}; border: none; padding: 6px 8px; }}
QLabel {{ background: transparent; color: {p.ink}; }}
QLabel[role="muted"] {{ color: {p.ink2}; }}
QLabel[role="small"] {{ color: {p.ink2}; font-size: 12px; }}
QLabel[role="strong"] {{ font-weight: 600; }}
QLabel[role="error"] {{ color: {p.error}; }}
QLabel[role="hero"] {{ font-family: "{BOOK_FONT}"; font-weight: 700; font-size: 38px; }}
QLabel[role="h1"] {{ font-family: "{BOOK_FONT}"; font-weight: 700; font-size: 27px; }}
QLabel[role="h2"] {{ font-family: "{BOOK_FONT}"; font-weight: 700; font-size: 19px; }}
QLabel[role="h3"] {{ font-weight: 600; font-size: 14px; }}
QLabel[role="lead"] {{ color: {p.ink2}; font-size: 15px; }}
QLineEdit, QPlainTextEdit {{ background: {p.raised}; color: {p.ink}; border: 1px solid {p.edge}; border-radius: 7px;
    padding: 0 9px; min-height: 32px; selection-background-color: {p.accent}; selection-color: {p.on_accent}; }}
QLineEdit:hover {{ border-color: {p.ink2}; }}
QLineEdit:focus {{ border: 2px solid {p.accent}; padding: 0 8px; }}
QLineEdit:disabled {{ background: {p.surface}; color: {p.ink2}; border-color: {p.line}; }}
QLineEdit[problem="true"] {{ border: 2px solid {p.error}; padding: 0 8px; }}
QMenu, QComboBox QAbstractItemView, QListView#popup {{ background: {p.raised}; color: {p.ink};
    border: 1px solid {p.edge}; padding: 5px; outline: none; }}
QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 5px; }}
QMenu::item:selected, QComboBox QAbstractItemView::item:selected, QListView#popup::item:selected
    {{ background: {p.tint}; color: {p.ink}; }}
QMenu::item:disabled {{ color: {p.ink2}; }}
QMenu::separator {{ height: 1px; background: {p.line}; margin: 5px 8px; }}
QComboBox QAbstractItemView::item, QListView#popup::item {{ min-height: 28px; padding: 0 8px; border-radius: 5px; }}
QScrollArea, QScrollArea > QWidget > QWidget#scrolled {{ background: transparent; border: none; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle {{ background: {p.edge}; border-radius: 2px; margin: 3px; }}
QScrollBar::handle:vertical {{ min-height: 36px; }}
QScrollBar::handle:horizontal {{ min-width: 36px; }}
QScrollBar::handle:hover {{ background: {p.ink2}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page
    {{ background: none; border: none; width: 0; height: 0; }}
QTableView, QTreeView, QListView {{ background: transparent; border: none; outline: none; color: {p.ink}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {p.wall}; color: {p.ink2}; border: none; border-bottom: 1px solid {p.edge};
    padding: 8px 8px; font-weight: 600; text-align: left; }}
QHeaderView::section:hover {{ color: {p.ink}; }}
QTableCornerButton::section {{ background: {p.wall}; border: none; }}
QSlider::groove:horizontal {{ height: 3px; background: {p.edge}; border-radius: 1px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: {p.accent}; }}
QSlider::handle:horizontal:focus {{ background: {p.ink}; }}
QProgressBar {{ background: {p.line}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 3px; }}
QDialog {{ background: {p.surface}; }}
"""
