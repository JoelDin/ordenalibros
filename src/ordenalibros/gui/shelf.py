"""The books: one model, seen as shelves of covers or as a table."""
from __future__ import annotations

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QItemSelectionRange,
    QModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QFontMetrics, QPainter, QPen, QRegion, QTextLayout, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QTableView,
    QToolTip,
)

from ordenalibros.core import Book, Confidence
from ordenalibros.i18n import tr

from . import covers, icons
from .covers import CoverStore
from .session import SORTS, confidence_word, language_name
from .theme import color, font
from .widgets import paint_check, paint_shelf

NOWHERE = QModelIndex()  # the parent of the top level
BOOK = Qt.ItemDataRole.UserRole + 1
COLUMNS = ("title", "author", "series", "genre", "year", "language", "formats", "review")
SPARE = ("formats", "language", "year", "genre", "series")  # hidden in this order when the window is narrow


def column_title(name: str) -> str:
    return {
        "title": tr("Title"), "author": tr("Author"), "series": tr("Series"), "genre": tr("Genre"),
        "language": tr("Language"), "year": tr("Year"), "formats": tr("Format"), "review": tr("Author check"),
    }[name]


def series_text(b: Book) -> str:
    return f"{b.series} · {b.number}" if b.series and b.number else b.series


class BookModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[Book] = []
        self._row_of: dict[str, int] = {}

    def set_books(self, books: list[Book], sort: str, descending: bool) -> None:
        self.beginResetModel()
        self.rows = sorted(books, key=SORTS[sort], reverse=descending)
        self._row_of = {b.uid: i for i, b in enumerate(self.rows)}
        self.endResetModel()

    def row_of(self, uid: str) -> int:
        return self._row_of.get(uid, -1)

    def repaint_book(self, uid: str) -> None:
        row = self.row_of(uid)
        if row >= 0:
            self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1))

    def rowCount(self, parent=NOWHERE):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=NOWHERE):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return column_title(COLUMNS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        b = self.rows[index.row()]
        if role == BOOK:
            return b
        if role == Qt.ItemDataRole.DisplayRole:
            name = COLUMNS[index.column()]
            if name == "title":
                return b.title
            if name == "author":
                return b.author or tr("Unknown author")
            if name == "series":
                return series_text(b)
            if name == "genre":
                return tr(b.genre) if b.genre else ""
            if name == "language":
                return language_name(b.language) if b.language else ""
            if name == "formats":
                return ", ".join(b.formats)
            if name == "review":
                return confidence_word(b.author_confidence)
            return b.year
        if role == Qt.ItemDataRole.AccessibleTextRole:
            text = f"{b.title}, {b.author or tr('Unknown author')}"
            return f"{text}. {tr('Needs review')}" if b.needs_review else text
        return None


def whole_rows(model, first: int, last: int) -> QItemSelection:
    return QItemSelection(model.index(first, 0), model.index(last, model.columnCount() - 1))


def paint_tick(p: QPainter, centre_x: float, centre_y: float, size: float = 22) -> None:
    r = QRectF(centre_x - size / 2, centre_y - size / 2, size, size)
    p.setPen(QPen(color("wall"), 2))
    p.setBrush(color("accent"))
    p.drawEllipse(r)
    icons.draw(p, "check", r.adjusted(4, 4, -4, -4), color("on_accent"))


class _KeyboardFocus:
    """The mark of the current book is for those who move with the keyboard: a click makes it leave."""

    by_keyboard = False

    def keyPressEvent(self, e):
        self.by_keyboard = True
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        if e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                          Qt.FocusReason.ShortcutFocusReason):
            self.by_keyboard = True
        super().focusInEvent(e)

    def marked_row(self) -> int:
        return self.currentIndex().row() if self.by_keyboard and self.hasFocus() else -1


class ShelfView(_KeyboardFocus, QAbstractItemView):
    """Covers standing on shelves. Only what is on screen is measured or painted."""

    zoomed = Signal(int)
    MARGIN, GAP, TEXT = 28, 26, 78

    def __init__(self, store: CoverStore, cover_height: int, parent=None):
        super().__init__(parent)
        self.store, self.cover_height = store, cover_height
        self._hover = -1
        self._anchor = self._target = -1
        self._columns_shown = 1
        self._group = None
        self.TOP = 22  # room above the covers
        self.setFrameShape(QAbstractItemView.Shape.NoFrame)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.setAccessibleName(tr("Books"))

    # --- geometry

    def _cell_width(self) -> int:
        return round(self.cover_height * covers.RATIO)

    def _row_height(self) -> int:
        return self.TOP + self.cover_height + self.TEXT

    def columns(self) -> int:
        free = self.viewport().width() - 2 * self.MARGIN + self.GAP
        return max(1, free // (self._cell_width() + self.GAP))

    def _step(self) -> float:
        """Distance between neighbours; the spare width is shared out between them."""
        cols = self.columns()
        if self._count() < cols or cols == 1:
            return self._cell_width() + self.GAP
        return (self.viewport().width() - 2 * self.MARGIN - self._cell_width()) / (cols - 1)

    def _count(self) -> int:
        return self.model().rowCount() if self.model() else 0

    def _cell(self, i: int) -> QRect:
        row, col = divmod(i, self.columns())
        x = self.MARGIN + col * self._step()
        return QRect(round(x), row * self._row_height() - self.verticalOffset(), self._cell_width(), self._row_height())

    def visualRect(self, index):
        return self._cell(index.row()) if index.isValid() else QRect()

    def indexAt(self, point: QPoint):
        cols = self.columns()
        row = (point.y() + self.verticalOffset()) // self._row_height()
        col = int((point.x() - self.MARGIN + self.GAP / 2) // self._step())
        i = row * cols + col
        if row < 0 or not 0 <= col < cols or not 0 <= i < self._count():
            return QModelIndex()
        return self.model().index(i, 0)

    def horizontalOffset(self):
        return 0

    def verticalOffset(self):
        return self.verticalScrollBar().value()

    def isIndexHidden(self, index):
        return False

    def visualRegionForSelection(self, selection):
        return QRegion(self.viewport().rect())

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible):
        if not index.isValid():
            return
        r, bar = self.visualRect(index), self.verticalScrollBar()
        if hint == QAbstractItemView.ScrollHint.PositionAtCenter:
            bar.setValue(bar.value() + r.center().y() - self.viewport().height() // 2)
        elif r.top() < 0:
            bar.setValue(bar.value() + r.top())
        elif r.bottom() > self.viewport().height():
            bar.setValue(bar.value() + min(r.top(), r.bottom() - self.viewport().height()))

    def set_group(self, name_of) -> None:
        """Announce the groups the order makes: name_of(book), or None for no groups."""
        self._group = name_of
        self.TOP = 46 if name_of else 22

    def updateGeometries(self):
        super().updateGeometries()
        self._columns_shown = self.columns()
        rows = -(-self._count() // self.columns())
        bar = self.verticalScrollBar()
        bar.setSingleStep(max(20, self._row_height() // 4))
        bar.setPageStep(self.viewport().height())
        bar.setRange(0, max(0, rows * self._row_height() + 12 - self.viewport().height()))
        self.viewport().update()

    def resizeEvent(self, e):
        # The viewport already has its new size: what was on screen is worked out with the old columns.
        old, height, offset = self._columns_shown, self._row_height(), self.verticalOffset()
        current = self.currentIndex()
        y = current.row() // old * height - offset  # the chosen book stays at the same height, under the pointer
        seen = current.isValid() and -height < y < e.oldSize().height()
        first = offset // height * old
        super().resizeEvent(e)
        self.updateGeometries()
        bar = self.verticalScrollBar()
        if seen:
            bar.setValue(current.row() // self.columns() * height - y)
            self.scrollTo(current)
        elif offset:
            bar.setValue(first // self.columns() * height)

    def set_cover_height(self, h: int) -> None:
        if h != self.cover_height:
            centre = self.currentIndex() if self.currentIndex().isValid() else self.indexAt(QPoint(self.MARGIN + 2, 60))
            self.cover_height = h
            self.updateGeometries()
            self.scrollTo(centre, QAbstractItemView.ScrollHint.PositionAtCenter)

    def dataChanged(self, top, bottom, roles=()):
        super().dataChanged(top, bottom, roles)
        for i in range(top.row(), min(bottom.row(), top.row() + 200) + 1):
            self.viewport().update(self._cell(i).adjusted(-16, 0, 16, 0))

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    # --- keyboard and mouse

    def set_anchor(self, row: int) -> None:
        """Where a selection with Shift starts from, after the books were chosen by other means."""
        self._anchor = self._target = row

    def moveCursor(self, action, modifiers):
        A = QAbstractItemView.CursorAction
        n, i, cols = self._count(), self.currentIndex().row(), self.columns()
        if not n:
            return QModelIndex()
        page = max(1, self.viewport().height() // self._row_height()) * cols
        step = {A.MoveLeft: -1, A.MovePrevious: -1, A.MoveRight: 1, A.MoveNext: 1, A.MoveUp: -cols, A.MoveDown: cols,
                A.MovePageUp: -page, A.MovePageDown: page}.get(action, 0)
        if i < 0 or action == A.MoveHome:
            i = 0
        elif action == A.MoveEnd:
            i = n - 1
        elif abs(step) == 1 or 0 <= i + step < n:
            i = max(0, min(n - 1, i + step))
        elif step > 0 and i // cols < (n - 1) // cols:  # the row below is shorter
            i = n - 1
        self._target = i
        if not modifiers & Qt.KeyboardModifier.ShiftModifier or self._anchor < 0:
            self._anchor = i
        return self.model().index(i, 0)

    def setSelection(self, rect, command):
        a, b = self._anchor, self._target
        if a < 0 or b < 0 or max(a, b) >= self._count():
            selection = QItemSelection()
        else:
            selection = whole_rows(self.model(), min(a, b), max(a, b))
        self.selectionModel().select(selection, command)

    def mousePressEvent(self, e):
        self.by_keyboard = False
        i = self.indexAt(e.position().toPoint()).row()
        self._target = i
        if not e.modifiers() & Qt.KeyboardModifier.ShiftModifier or self._anchor < 0:
            self._anchor = i
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        i = self.indexAt(e.position().toPoint()).row()
        if i != self._hover:
            self._hover = i
            self.viewport().update()
        if i >= 0 and e.buttons() & Qt.MouseButton.LeftButton:
            self._target = i
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._hover = -1
        self.viewport().update()
        super().leaveEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoomed.emit(1 if e.angleDelta().y() > 0 else -1)
            e.accept()
        else:
            super().wheelEvent(e)

    def viewportEvent(self, e):
        if e.type() == QEvent.Type.ToolTip:
            index = self.indexAt(e.pos())
            if index.isValid():
                b = index.data(BOOK)
                lines = [b.title, b.author or tr("Unknown author"), series_text(b)]
                if b.needs_review:
                    lines.append(tr("Needs review"))
                if not b.selected:
                    lines.append(tr("Left out of the copy"))
                QToolTip.showText(e.globalPos(), "\n".join(x for x in lines if x), self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(e)

    # --- painting

    def paintEvent(self, e):
        p = QPainter(self.viewport())
        n, cols, height = self._count(), self.columns(), self._row_height()
        if not n:
            return
        first = max(0, (self.verticalOffset() + e.rect().top()) // height)
        final = min((n - 1) // cols, (self.verticalOffset() + e.rect().bottom()) // height)
        chosen, current = self.selectionModel(), self.marked_row()
        for row in range(first, final + 1):
            floor = row * height - self.verticalOffset() + self.TOP + self.cover_height
            paint_shelf(p, 0, floor - 2, self.viewport().width())
            if self._group:
                self._paint_groups(p, row * cols, min(n, (row + 1) * cols))
            for i in range(row * cols, min(n, (row + 1) * cols)):
                index = self.model().index(i, 0)
                self._paint_book(p, i, index.data(BOOK), chosen.isSelected(index), i == current)

    def _paint_groups(self, p: QPainter, first: int, end: int) -> None:
        """The name of each group over its first book, and again, quieter, where a row goes on with it."""
        rows = self.model().rows
        starts = [i for i in range(first, end) if i == first or self._group(rows[i]) != self._group(rows[i - 1])]
        for i, after in zip(starts, [*starts[1:], None], strict=True):
            goes_on = i > 0 and self._group(rows[i]) == self._group(rows[i - 1])
            p.setFont(font(13, 400 if goes_on else 600))
            p.setPen(color("ink2" if goes_on else "ink"))
            cell = self._cell(i)
            right = self._cell(after).left() - 10 if after is not None else self.viewport().width() - self.MARGIN
            text = p.fontMetrics().elidedText(self._group(rows[i]), Qt.TextElideMode.ElideRight, right - cell.left())
            p.drawText(QRectF(cell.left(), cell.top() + 14, right - cell.left() + 2, 20),
                       int(Qt.AlignmentFlag.AlignVCenter), text)

    def _paint_book(self, p: QPainter, i: int, b: Book, selected: bool, focused: bool) -> None:
        cell = QRectF(self._cell(i))
        floor = cell.top() + self.TOP + self.cover_height
        lines = _two_lines(b.title, cell.width() + 4)
        text_box = QRectF(cell.left() - 8, floor + 12, cell.width() + 16, 28 + 16 * len(lines))
        if selected or focused:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(color("accent"), 2) if focused else Qt.PenStyle.NoPen)
            p.setBrush(color("tint") if selected else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(text_box, 7, 7)
        p.setOpacity(1 if b.selected else 0.4)
        box = QRectF(cell.left(), cell.top() + self.TOP, cell.width(), self.cover_height)
        if i == self._hover:
            box.translate(0, -3)
        r = covers.paint(p, box, b, self.store)
        p.setOpacity(1)
        if b.needs_review:
            covers.ribbon(p, r, max(11, self.cover_height * 0.075))
        if selected:
            p.setPen(QPen(color("accent"), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 5, 5)
            paint_tick(p, r.left() + 3, r.top() + 3)
        if not b.selected:
            centre = r.center()
            badge = QRectF(centre.x() - 18, centre.y() - 18, 36, 36)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color("surface"))
            p.drawEllipse(badge)
            icons.draw(p, "skip", badge.adjusted(7, 7, -7, -7), color("ink"))
        inner = text_box.adjusted(7, 5, -5, -4)
        p.setFont(font(12.5, 600))
        p.setPen(color("ink"))
        y = inner.top()
        for line in lines:
            p.drawText(QRectF(inner.left(), y, inner.width() + 2, 16), int(Qt.AlignmentFlag.AlignVCenter), line)
            y += 16
        p.setFont(font(12))
        p.setPen(color("ink2"))
        who = b.author or tr("Unknown author")
        p.drawText(QRectF(inner.left(), y + 1, inner.width(), 16), int(Qt.AlignmentFlag.AlignVCenter),
                   p.fontMetrics().elidedText(who, Qt.TextElideMode.ElideRight, int(inner.width())))


_line_cache: dict[tuple[str, int], list[str]] = {}


def _two_lines(text: str, width: float) -> list[str]:
    key = (text, int(width))
    if key in _line_cache:
        return _line_cache[key]
    f = font(12.5, 600)
    layout = QTextLayout(text, f)
    layout.setTextOption(QTextOption(Qt.AlignmentFlag.AlignLeft))
    layout.beginLayout()
    first = layout.createLine()
    lines = [text]
    if first.isValid():
        first.setLineWidth(width)
        cut = first.textLength()
        rest = text[cut:].strip()
        lines = [text[:cut].strip()]
        if rest:
            lines.append(QFontMetrics(f).elidedText(rest, Qt.TextElideMode.ElideRight, int(width)))
    layout.endLayout()
    if len(_line_cache) > 5000:
        _line_cache.clear()
    _line_cache[key] = lines
    return lines


class _RowDelegate(QStyledItemDelegate):
    def __init__(self, view: BookTable):
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index):
        return QSize(80, 48)

    def paint(self, p, option, index):
        b: Book = index.data(BOOK)
        name = COLUMNS[index.column()]
        r = QRectF(option.rect)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected or index.row() == self.view.hover_row:
            p.fillRect(r, color("tint" if selected else "sunk"))
        p.fillRect(QRectF(r.left(), r.bottom() - 0.5, r.width(), 1), color("line"))
        p.save()
        p.setOpacity(1 if b.selected else 0.55)
        inner = r.adjusted(8, 0, -8, 0)
        ink, weight = color("ink2"), 400
        if name == "title":
            state = Qt.CheckState.Checked if b.selected else Qt.CheckState.Unchecked
            paint_check(p, self.check_rect(option.rect), state)
            box = QRectF(r.left() + 40, r.top() + 5, 28, 38)
            cover = covers.paint(p, box, b, self.view.store, shadow=False)
            if b.needs_review:
                covers.ribbon(p, cover, 6)
            inner.setLeft(r.left() + 82)
            ink, weight = color("ink"), 600
        elif name == "author":
            ink = color("ink" if b.author else "ink2")
        elif name == "review":
            good = b.author_confidence in (Confidence.HIGH, Confidence.MANUAL)
            if b.needs_review:
                ink = color("warn_ink")
                weight = 600
            icons.draw(p, "bookmark" if b.needs_review else "check" if good else "more",
                       QRectF(inner.left(), r.center().y() - 8, 16, 16), ink)
            inner.setLeft(inner.left() + 22)
        p.setFont(font(13, weight))
        p.setPen(ink)
        text = p.fontMetrics().elidedText(index.data() or "", Qt.TextElideMode.ElideRight, int(inner.width()))
        p.drawText(inner, int(Qt.AlignmentFlag.AlignVCenter), text)
        p.restore()
        if index.row() == self.view.marked_row():
            p.setPen(QPen(color("accent"), 2))
            p.drawLine(r.topLeft(), r.topRight())
            p.drawLine(r.bottomLeft(), r.bottomRight())

    @staticmethod
    def check_rect(r: QRect) -> QRectF:
        return QRectF(r.left() + 10, r.center().y() - 8, 18, 18)

    def helpEvent(self, event, view, option, index):
        text = index.data() or ""
        room = option.rect.width() - (90 if index.column() == 0 else 16)
        if QFontMetrics(font(13, 600)).horizontalAdvance(text) > room:
            QToolTip.showText(event.globalPos(), text, view)
        else:
            QToolTip.hideText()
        return True


class _Header(QHeaderView):
    """Column names, with an arrow on the one that sorts."""

    def __init__(self, view: BookTable):
        super().__init__(Qt.Orientation.Horizontal, view)
        self.sorting = ("author", False)
        self.setMouseTracking(True)

    def set_sorting(self, name: str, descending: bool) -> None:
        self.sorting = (name, descending)
        self.parent().share_width()
        self.viewport().update()

    def paintSection(self, p, rect, section):
        name = COLUMNS[section]
        active = name == self.sorting[0]
        r = QRectF(rect)
        p.save()
        p.fillRect(r, color("wall"))
        p.fillRect(QRectF(r.left(), r.bottom() - 1, r.width(), 1), color("edge"))
        p.setFont(font(12.5, 600))
        p.setPen(color("ink" if active else "ink2"))
        left = r.left() + (82 if name == "title" else 8)  # above the text of the column
        text = p.fontMetrics().elidedText(column_title(name), Qt.TextElideMode.ElideRight, int(r.right() - left - 20))
        p.drawText(QRectF(left, r.top(), r.right() - left, r.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
        if active:
            x = left + p.fontMetrics().horizontalAdvance(text) + 4
            icons.draw(p, "down" if self.sorting[1] else "up", QRectF(x, r.center().y() - 7, 14, 14), color("ink"))
        p.restore()


class BookTable(_KeyboardFocus, QTableView):
    sorted_by = Signal(str)
    include_toggled = Signal(object)  # Book

    def __init__(self, store: CoverStore, parent=None):
        super().__init__(parent)
        self.store, self.hover_row = store, -1
        self.setFrameShape(QTableView.Shape.NoFrame)
        self.setShowGrid(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # the columns always fit
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.setMouseTracking(True)
        self.setItemDelegate(_RowDelegate(self))
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setDefaultSectionSize(48)
        head = _Header(self)
        self.setHorizontalHeader(head)
        head.setHighlightSections(False)
        head.setSectionsClickable(True)
        head.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        head.setMinimumSectionSize(56)
        head.setFixedHeight(38)
        head.sectionClicked.connect(self._clicked)

    def _clicked(self, section: int) -> None:
        if COLUMNS[section] != "formats":
            self.sorted_by.emit(COLUMNS[section])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.share_width()

    def share_width(self) -> None:
        """Columns share the width by weight; when they do not fit, the least useful ones are left out."""
        shares = dict(zip(COLUMNS, (30, 18, 18, 14, 6, 9, 8, 14), strict=True))
        least = dict(zip(COLUMNS, (220, 150, 140, 130, 62, 88, 78, 142), strict=True))
        width = self.viewport().width()
        shown = list(COLUMNS)
        order = self.horizontalHeader().sorting[0]
        for name in sorted(SPARE, key=lambda n: n == order):  # the one that gives the order goes last
            if sum(least[n] for n in shown) > width:
                shown.remove(name)
        spare = max(0, width - sum(least[n] for n in shown))
        total = sum(shares[n] for n in shown)
        for i, name in enumerate(COLUMNS):
            self.setColumnHidden(i, name not in shown)
            self.setColumnWidth(i, least[name] + spare * shares[name] // total)

    def mousePressEvent(self, e):
        self.by_keyboard = False
        index = self.indexAt(e.position().toPoint())
        if index.isValid() and index.column() == 0 and e.button() == Qt.MouseButton.LeftButton:
            if _RowDelegate.check_rect(self.visualRect(index)).adjusted(-6, -8, 6, 8).contains(e.position()):
                self.include_toggled.emit(index.data(BOOK))
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self._set_hover(self.indexAt(e.position().toPoint()).row())
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._set_hover(-1)
        super().leaveEvent(e)

    def _set_hover(self, row):
        if row != self.hover_row:
            self.hover_row = row
            self.viewport().update()


def select_rows(view: QAbstractItemView, rows: list[int]) -> None:
    """Select these rows, joining neighbours so that thousands of them stay cheap."""
    selection, model = QItemSelection(), view.model()
    end = model.columnCount() - 1
    start = previous = None
    for r in sorted(rows):
        if previous is None or r != previous + 1:
            if previous is not None:
                selection.append(QItemSelectionRange(model.index(start, 0), model.index(previous, end)))
            start = r
        previous = r
    if previous is not None:
        selection.append(QItemSelectionRange(model.index(start, 0), model.index(previous, end)))
    view.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)


def selected_books(view: QAbstractItemView) -> list[Book]:
    rows = {r for part in view.selectionModel().selection() for r in range(part.top(), part.bottom() + 1)}
    return [view.model().rows[r] for r in sorted(rows)]
