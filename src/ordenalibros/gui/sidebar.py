"""Filters with their counts, down the left side of the library."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyledItemDelegate, QToolTip

from ordenalibros.i18n import tr

from . import icons
from .session import Session, language_name, num
from .theme import color, font

NOWHERE = QModelIndex()  # the parent of the top level
SHORT = 7  # values shown per section before "Show all"


@dataclass
class Entry:
    type: str  # item, head, more or gap
    kind: str = ""
    value: str = ""
    text: str = ""
    count: int | None = None
    icon: str = ""


class _Model(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.entries: list[Entry] = []

    def set(self, entries):
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=NOWHERE):
        return 0 if parent.isValid() else len(self.entries)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return e.text
        if role == Qt.ItemDataRole.UserRole:
            return e
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{e.text}, {e.count}" if e.count is not None else e.text
        return None

    def flags(self, index):
        if index.isValid() and self.entries[index.row()].type == "gap":
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled


class _Delegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(100, {"gap": 14, "head": 32}.get(index.data(Qt.ItemDataRole.UserRole).type, 32))

    def paint(self, p: QPainter, option, index):
        view: Sidebar = self.parent()
        e: Entry = index.data(Qt.ItemDataRole.UserRole)
        if e.type == "gap":
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(8, 1, -4, -1)
        active = e.type == "item" and (e.kind, e.value) == view.active
        hover = index.row() == view.hover
        if active or hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color("tint" if active else "sunk"))
            p.drawRoundedRect(r, 7, 7)
        if view.hasFocus() and index.row() == view.currentIndex().row():
            p.setPen(QPen(color("accent"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 6, 6)
        left, right = r.left() + 10, r.right() - 10
        if e.type == "head":
            icons.draw(p, "down" if e.kind not in view.closed else "right",
                       QRectF(right - 14, r.center().y() - 7, 14, 14), color("ink2"))
            p.setFont(font(12, 600))
            p.setPen(color("ink2"))
            p.drawText(QRectF(left, r.top(), right - left - 18, r.height()), int(Qt.AlignmentFlag.AlignVCenter), e.text)
            p.restore()
            return
        if e.icon:
            tone = "warn_ink" if e.kind == "review" and e.count else "accent" if active else "ink2"
            icons.draw(p, e.icon, QRectF(left, r.center().y() - 9, 18, 18), color(tone))
            left += 27
        if e.count is not None:
            p.setFont(font(12, 600 if active else 400))
            p.setPen(color("ink" if active else "ink2"))
            text = num(e.count)
            w = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QRectF(right - w, r.top(), w + 2, r.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
            right -= w + 8
        p.setFont(font(13, 600 if active else 400))
        p.setPen(color("accent" if e.type == "more" else "ink"))
        cut = p.fontMetrics().elidedText(e.text, Qt.TextElideMode.ElideRight, int(right - left))
        p.drawText(QRectF(left, r.top(), right - left + 2, r.height()), int(Qt.AlignmentFlag.AlignVCenter), cut)
        p.restore()

    def helpEvent(self, event, view, option, index):
        e = index.data(Qt.ItemDataRole.UserRole)
        if e and QFontMetrics(font(13)).horizontalAdvance(e.text) > option.rect.width() - 80:
            QToolTip.showText(event.globalPos(), e.text, view)
        else:
            QToolTip.hideText()
        return True


class Sidebar(QListView):
    picked = Signal(str, str)  # kind, value
    duplicates_wanted = Signal()

    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self.session = session
        self.active = ("all", "")
        self.hover = -1
        self.closed: set[str] = set()
        self.full: set[str] = set()
        self._model = _Model()
        self.setModel(self._model)
        self.setItemDelegate(_Delegate(self))
        self.setFixedWidth(232)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName(tr("Filters"))
        self.clicked.connect(self._use)
        self.setViewportMargins(0, 8, 0, 8)

    def refresh(self) -> None:
        s = self.session
        review = sum(b.needs_review for b in s.books)
        lost = sum(not b.author for b in s.books)
        out = sum(not b.selected for b in s.books)
        entries = [
            Entry("item", "all", "", tr("All books"), len(s.books), "books"),
            Entry("item", "review", "", tr("Needs review"), review, "bookmark"),
            Entry("item", "noauthor", "", tr("No author"), lost, "person-off"),
            Entry("item", "duplicates", "", tr("Duplicates") if s.duplicates is not None else tr("Find duplicates"),
                  s.duplicate_count() if s.duplicates is not None else None, "copies"),
        ]
        if out or self.active[0] == "excluded":
            entries.append(Entry("item", "excluded", "", tr("Left out of the copy"), out, "skip"))
        for field, title in (("genre", tr("Genres")), ("author", tr("Authors")), ("series", tr("Book series")),
                             ("language", tr("Languages"))):
            values = s.facet(field)
            if not values:
                continue
            entries += [Entry("gap"), Entry("head", field, "", title)]
            if field in self.closed:
                continue
            if field in ("author", "series") and field not in self.full:
                # The short list shows the largest ones; the full list is alphabetical.
                shown = sorted(values, key=lambda kv: -kv[1])[:SHORT]
            else:
                shown = values if field in self.full else values[:SHORT]
            if self.active[0] == field and self.active[1] not in dict(shown) and self.active[1] in dict(values):
                shown.append((self.active[1], dict(values)[self.active[1]]))
            names = {"genre": tr, "language": language_name}.get(field, str)
            entries += [Entry("item", field, v, names(v), n) for v, n in shown]
            if len(values) > SHORT:
                text = tr("Show fewer") if field in self.full else tr("Show all {n}", n=len(values))
                entries.append(Entry("more", field, "", text))
        row, scroll = self.currentIndex().row(), self.verticalScrollBar().value()
        self._model.set(entries)
        if 0 <= row < len(entries):
            self.setCurrentIndex(self._model.index(row))
        self.verticalScrollBar().setValue(scroll)

    def set_active(self, kind: str, value: str = "") -> None:
        self.active = (kind, value)
        self.refresh()

    def _use(self, index) -> None:
        e: Entry = index.data(Qt.ItemDataRole.UserRole)
        if e.type == "head":
            self.closed ^= {e.kind}
            self.refresh()
        elif e.type == "more":
            self.full ^= {e.kind}
            self.refresh()
        elif e.kind == "duplicates" and self.session.duplicates is None:
            self.duplicates_wanted.emit()
        elif e.type == "item":
            self.picked.emit(e.kind, e.value)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.currentIndex().isValid():
            self._use(self.currentIndex())
        else:
            super().keyPressEvent(e)

    def mouseMoveEvent(self, e):
        self._hover(self.indexAt(e.position().toPoint()).row())

    def leaveEvent(self, e):
        self._hover(-1)

    def _hover(self, row):
        if row != self.hover:
            self.hover = row
            pointing = row >= 0 and self._model.entries[row].type != "gap"
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if pointing else Qt.CursorShape.ArrowCursor)
            self.viewport().update()
