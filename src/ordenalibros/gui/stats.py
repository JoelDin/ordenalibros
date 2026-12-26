"""Statistics: a few numbers and plain bars. Every bar leads to its books."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ordenalibros import core
from ordenalibros.i18n import tr

from .detail import human_size
from .session import Session, language_name, num
from .theme import S2, S4, S5, S6, color, font, heading
from .widgets import Card, label, paint_shelf

TOP = 10


class _Marks(QWidget):
    """Shared behaviour of the bars: hover, keyboard and choosing one."""

    picked = Signal(str)

    def __init__(self, rows: list[tuple[str, str, int]], clickable: bool):
        super().__init__()
        self.rows = rows  # (value, text, count)
        self.clickable = clickable
        self.at = -1
        self.setMouseTracking(True)
        if clickable:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleDescription("; ".join(f"{t}: {n}" for _, t, n in rows))

    def hit(self, pos) -> int:
        raise NotImplementedError

    def _move(self, at):
        if at != self.at:
            self.at = at
            good = self.clickable and at >= 0
            self.setCursor(Qt.CursorShape.PointingHandCursor if good else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, e):
        self._move(self.hit(e.position()))
        if self.at >= 0:
            _, text, n = self.rows[self.at]
            share = 100 * n / max(1, sum(r[2] for r in self.rows))
            self.setToolTip(f"{text}\n{_books(n)} ({share:.0f} %)")

    def leaveEvent(self, _):
        self._move(-1)

    def focusInEvent(self, e):
        if self.at < 0 and self.rows and e.reason() != Qt.FocusReason.MouseFocusReason:
            self._move(0)
        super().focusInEvent(e)

    def mouseReleaseEvent(self, e):
        if self.clickable and self.hit(e.position()) >= 0:
            self.picked.emit(self.rows[self.hit(e.position())][0])

    def keyPressEvent(self, e):
        step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_Left: -1}.get(e.key())
        if step and self.rows:
            self._move((self.at + step) % len(self.rows))
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.at >= 0 and self.clickable:
            self.picked.emit(self.rows[self.at][0])
        else:
            super().keyPressEvent(e)


def _books(n: int) -> str:
    return tr("1 book") if n == 1 else tr("{n} books", n=num(n))


class Bars(_Marks):
    """Names on the left, one bar each, the figure at its end."""

    ROW = 28

    def __init__(self, rows, clickable=True):
        super().__init__(rows, clickable)
        self.setFixedHeight(max(1, len(rows)) * self.ROW)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def hit(self, pos):
        i = int(pos.y() // self.ROW)
        return i if 0 <= i < len(self.rows) else -1

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = QFontMetrics(font(13))
        widest = max((m.horizontalAdvance(t) for _, t, _ in self.rows), default=0) + 22
        names = min(widest, self.width() * 0.42)
        top = max((n for *_, n in self.rows), default=1)
        figures = m.horizontalAdvance(num(top)) + 10
        room = self.width() - names - figures
        for i, (_, text, n) in enumerate(self.rows):
            y = i * self.ROW
            if i == self.at:
                p.setPen(QPen(color("accent"), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
                p.setBrush(color("sunk"))
                p.drawRoundedRect(QRectF(1, y + 1, self.width() - 2, self.ROW - 2), 5, 5)
            p.setFont(font(13))
            p.setPen(color("ink"))
            p.drawText(QRectF(6, y, names - 12, self.ROW), int(Qt.AlignmentFlag.AlignVCenter),
                       m.elidedText(text, Qt.TextElideMode.ElideRight, int(names - 14)))
            w = max(3.0, (room - 8) * n / top)
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.WindingFill)
            r = QRectF(names, y + 8, w, self.ROW - 16)
            path.addRoundedRect(r, 3, 3)
            path.addRect(QRectF(r.x(), r.y(), min(3, w), r.height()))  # square where it meets the baseline
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color("accent"))
            p.drawPath(path)
            p.setPen(color("ink2"))
            p.drawText(QRectF(names + w + 8, y, figures + 6, self.ROW), int(Qt.AlignmentFlag.AlignVCenter), num(n))


class Columns(_Marks):
    """Books per decade, as spines standing on a shelf."""

    def __init__(self, rows):
        super().__init__(rows, clickable=False)
        self.setFixedHeight(224)

    def _slot(self) -> float:
        return min(72.0, self.width() / max(1, len(self.rows)))

    def hit(self, pos):
        i = int(pos.x() // self._slot())
        return i if 0 <= i < len(self.rows) else -1

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        floor, slot = self.height() - 40, self._slot()
        paint_shelf(p, 0, floor, self.width())
        top = max((n for *_, n in self.rows), default=1)
        p.setFont(font(12))
        m = p.fontMetrics()
        widest = max((m.horizontalAdvance(t) for _, t, _ in self.rows), default=1) + 8
        every = max(1, -(-widest // int(max(1, slot))))
        for i, (_, text, n) in enumerate(self.rows):
            x = i * slot
            if n:
                h = max(3.0, (floor - 24) * n / top)
                w = min(38.0, slot - 3)
                r = QRectF(x + (slot - w) / 2, floor + 1 - h, w, h)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color("accent_hover" if i == self.at else "accent"))
                p.drawRoundedRect(r, min(3, h / 2), min(3, h / 2))
                p.setPen(color("ink2"))
                if slot > 30 or i == self.at or n == top:
                    p.drawText(QRectF(r.center().x() - 30, r.top() - 19, 60, 16), Qt.AlignmentFlag.AlignCenter, num(n))
            if i % every == 0:
                p.setPen(color("ink2"))
                p.drawText(QRectF(x + slot / 2 - 40, floor + 18, 80, 18), Qt.AlignmentFlag.AlignCenter, text)


class Numbers(QWidget):
    """Headline figures standing on a shelf."""

    def __init__(self, items: list[tuple[str, str]]):
        super().__init__()
        self.items = items
        self.setAccessibleDescription("; ".join(f"{t}: {n}" for n, t in items))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(108)

    def sizeHint(self):
        return QSize(500, 108)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        floor = 58
        paint_shelf(p, 0, floor, self.width())
        slot = self.width() / len(self.items)
        for i, (number, text) in enumerate(self.items):
            x = i * slot + 4
            p.setFont(heading(46 if slot > 150 else 32))
            p.setPen(color("ink"))
            # Lining figures have no descenders, so their baseline can rest on the shelf.
            p.drawText(QRectF(x, floor - 60, slot, 100).bottomLeft().toPoint().x(), floor + 1, number)
            p.setFont(font(13))
            p.setPen(color("ink2"))
            cut = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(slot - 12))
            p.drawText(QRectF(x, floor + 22, slot, 20), int(Qt.AlignmentFlag.AlignVCenter), cut)


class StatsPage(QScrollArea):
    picked = Signal(str, str)  # filter kind, value

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self._cards: list[QWidget] = []
        self._two = None
        self.refresh()

    def refresh(self) -> None:
        s = core.stats(self.session.books)
        page = QWidget()
        page.setObjectName("scrolled")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(S6, S5, S6, S6)
        outer.setSpacing(S5)
        outer.addWidget(label(tr("Your library in numbers"), "h1"))
        outer.addWidget(Numbers([
            (num(s['books']), tr("Books")), (num(s['authors']), tr("Authors")), (num(s['series']), tr("Book series")),
            (num(s['files']), tr("Files")), (human_size(s["size"]), tr("On disk")),
            (num(s['needs_review']), tr("Need review")),
        ]))
        self.grid = QGridLayout()
        self.grid.setSpacing(S4)
        outer.addLayout(self.grid)
        outer.addStretch()
        genres = [(g, tr(g) if g else tr("Undetermined"), n) for g, n in s["by_genre"]]
        authors = [(a, a, n) for a, n in s["by_author"] if a]
        languages = [(c, language_name(c) if c else tr("Unknown"), n) for c, n in s["by_language"]]
        formats = [(f, f, n) for f, n in s["by_format"] if f]
        self._cards = [
            self._bars(tr("Genres"), genres, "genre"),
            self._bars(tr("Authors with the most books"), authors, "author"),
            self._bars(tr("Languages"), languages, "language"),
            self._bars(tr("Formats"), formats, ""),
            self._decades(s["by_decade"]),
        ]
        self._two = None
        self.setWidget(page)
        self._arrange()

    def _card(self, title: str) -> tuple[Card, QVBoxLayout]:
        card = Card()
        col = QVBoxLayout(card)
        col.setContentsMargins(S4 + 4, S4, S4 + 4, S4 + 4)
        col.setSpacing(S2)
        col.addWidget(label(title, "h2"))
        return card, col

    def _bars(self, title, rows, kind) -> Card:
        card, col = self._card(title)
        if len(rows) > TOP:
            rest = rows[TOP:]
            rows = rows[:TOP]
            note = tr("And {n} more.", n=num(len(rest)))
        else:
            note = ""
        if rows:
            bars = Bars(rows, bool(kind))
            bars.setAccessibleName(title)
            bars.picked.connect(lambda v: v and self.picked.emit(kind, v))
            col.addWidget(bars)
        else:
            col.addWidget(label(tr("Nothing to show yet."), "muted"))
        if note:
            col.addWidget(label(note, "small"))
        col.addStretch()
        return card

    def _decades(self, rows) -> Card:
        card, col = self._card(tr("Year of publication, by decade"))
        found = {int(str(d)[:4]): n for d, n in rows if str(d)[:4].isdigit()}
        if found:
            newest = max(found)
            oldest = min(d for d in found if d >= newest - 190)  # one ancient book must not flatten the rest
            chart = Columns([(str(d), str(d), found.get(d, 0)) for d in range(oldest, newest + 10, 10)])
            chart.setAccessibleName(tr("Year of publication, by decade"))
            col.addWidget(chart)
            left = sum(n for d, n in found.items() if d < oldest)
            if left:
                col.addWidget(label(tr("Older books, not drawn: {n}", n=num(left)), "small"))
        else:
            col.addWidget(label(tr("The files do not say when they were published."), "muted"))
        return card

    def _arrange(self) -> None:
        two = self.viewport().width() >= 820
        if two == self._two:
            return
        self._two = two
        for card in self._cards:
            self.grid.removeWidget(card)
        for i, card in enumerate(self._cards):
            if two:
                row, col, span = (2, 0, 2) if i == 4 else (i // 2, i % 2, 1)
            else:
                row, col, span = i, 0, 2
            self.grid.addWidget(card, row, col, 1, span)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._arrange()
