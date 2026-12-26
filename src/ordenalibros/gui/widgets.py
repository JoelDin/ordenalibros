"""Small painted controls shared by every page."""
from __future__ import annotations

import random

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QKeySequence, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionComboBox,
    QVBoxLayout,
    QWidget,
)

from ordenalibros.i18n import tr

from . import icons, settings
from .covers import CLOTH
from .theme import RADIUS, S2, S3, S4, S5, color, font, heading, mix, theme


def label(text: str = "", role: str = "", wrap: bool = False, selectable: bool = False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)  # titles come from files: never interpret them
    if role:
        w.setProperty("role", role)
    if wrap:
        w.setWordWrap(True)
    if selectable:
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return w


def set_role(w: QWidget, role: str) -> None:
    if w.property("role") != role:
        w.setProperty("role", role)
        w.style().polish(w)


class Elided(QWidget):
    """One line of text, cut with an ellipsis when it does not fit; the whole of it in the tooltip."""

    def __init__(self, text="", role="ink", px=13, weight=400, mode=Qt.TextElideMode.ElideRight, serif=False):
        super().__init__()
        self._font = heading(px) if serif else font(px, weight)
        self._text, self._role, self._mode = "", role, mode
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:
        self._text = text
        self.setAccessibleName(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        m = QFontMetrics(self._font)
        return QSize(m.horizontalAdvance(self._text) + 2, m.height() + 2)

    def minimumSizeHint(self):
        return QSize(30, self.sizeHint().height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self._font)
        p.setPen(color(self._role))
        cut = QFontMetrics(self._font).elidedText(self._text, self._mode, self.width())
        self.setToolTip(self._text if cut != self._text else "")
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), cut)


class Button(QPushButton):
    """kind: primary, secondary, ghost or danger. Without text it is a square icon button."""

    def __init__(self, text="", icon="", kind="secondary", tip="", small=False, checkable=False, parent=None):
        super().__init__(text, parent)
        self.icon_name, self.kind, self.small = icon, kind, small
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._keyboard = False
        if tip:
            self.setToolTip(tip)
        if tip and not text:
            self.setAccessibleName(tip)

    def with_shortcut(self, keys) -> Button:
        """Show the shortcut in the tooltip (the window owns the shortcut itself)."""
        native = QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)
        self.setToolTip(f"{self.toolTip() or self.text()}  ({native})")
        return self

    def _font(self):
        return font(12.5 if self.small else 13, 600)

    def sizeHint(self):
        h = 28 if self.small else 36
        if not self.text():
            return QSize(h, h)
        w = QFontMetrics(self._font()).horizontalAdvance(self.text())
        w += (20 if self.small else 32) + (24 if self.icon_name else 0) + (16 if self.menu() else 0)
        return QSize(w, h)

    minimumSizeHint = sizeHint

    def focusInEvent(self, e):
        self._keyboard = e.reason() in (
            Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, hover, down = self.isEnabled(), self.underMouse(), self.isDown() or self.isChecked()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        fill, edge, ink = None, None, color("ink")
        if self.kind == "primary":
            fill, ink = color("accent_hover" if hover or down else "accent"), color("on_accent")
        elif self.kind == "danger":
            edge, ink = color("error"), color("error")
            fill = color("error", 0.12) if hover or down else None
        elif self.kind == "secondary":
            fill, edge = color("sunk" if hover or down else "raised"), color("edge")
        elif self.kind == "toggle":  # shows or hides a panel: quiet, only its ink tells
            fill, ink = color("sunk") if hover else None, color("accent" if self.isChecked() else "ink2")
        elif hover or down:
            fill = color("tint" if self.isChecked() else "sunk")
        if not on:
            p.setOpacity(0.55)
            if self.kind == "primary":
                fill, ink = color("sunk"), color("ink2")
                p.setOpacity(1)
        p.setPen(QPen(edge, 1) if edge else Qt.PenStyle.NoPen)
        p.setBrush(fill or Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, RADIUS, RADIUS)
        self._content(p, ink)
        if self.hasFocus() and self._keyboard:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color("on_accent") if self.kind == "primary" else color("accent"), 2))
            p.drawRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), RADIUS - 2.5, RADIUS - 2.5)

    def _content(self, p: QPainter, ink: QColor) -> None:
        size = 16 if self.small else 18
        if not self.text():
            box = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
            icons.draw(p, self.icon_name, box, ink)
            return
        p.setFont(self._font())
        m = p.fontMetrics()
        text = m.elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - 16)
        tw = m.horizontalAdvance(text)
        extra = (size + 6 if self.icon_name else 0) + (18 if self.menu() else 0)
        x = (self.width() - tw - extra) / 2
        if self.icon_name:
            icons.draw(p, self.icon_name, QRectF(x, (self.height() - size) / 2, size, size), ink)
            x += size + 6
        p.setPen(ink)
        p.drawText(QRectF(x, 0, tw + 4, self.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
        if self.menu():
            icons.draw(p, "down", QRectF(x + tw + 4, (self.height() - 14) / 2, 14, 14), ink)


class Tab(Button):
    """A page name in the header; the open one is underlined like a ribbon marker."""

    def __init__(self, text):
        super().__init__(text, kind="ghost", checkable=True)
        self.setAutoExclusive(True)

    def sizeHint(self):
        return QSize(QFontMetrics(font(13.5, 600)).horizontalAdvance(self.text()) + 24, 36)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(13.5, 600))
        active = self.isChecked()
        p.setPen(color("ink" if active or self.underMouse() else "ink2"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        if active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color("accent"))
            p.drawRoundedRect(QRectF(12, self.height() - 4, self.width() - 24, 3), 1.5, 1.5)
        if self.hasFocus() and self._keyboard:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), RADIUS, RADIUS)


class Segmented(QFrame):
    """A few exclusive choices side by side."""

    chosen = Signal(str)

    def __init__(self, options: list[tuple[str, str, str]], current: str, icon_only=False):
        """options: (value, text, icon)."""
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self.buttons: dict[str, Button] = {}
        for value, text, icon in options:
            b = Button("" if icon_only else text, icon, "ghost", text if icon_only else "", small=True, checkable=True)
            b.setAutoExclusive(True)
            b.setChecked(value == current)
            b.clicked.connect(lambda _=False, v=value: self.chosen.emit(v))
            row.addWidget(b)
            self.buttons[value] = b

    def set_current(self, value: str) -> None:
        self.buttons[value].setChecked(True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(color("edge"), 1))
        p.setBrush(color("raised"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)


class Check(QCheckBox):
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._keyboard = False

    focusInEvent = Button.focusInEvent

    def sizeHint(self):
        return QSize(QFontMetrics(font(13)).horizontalAdvance(self.text()) + 30, 28)

    def minimumSizeHint(self):
        return QSize(60, 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(1 if self.isEnabled() else 0.5)
        paint_check(p, QRectF(1, (self.height() - 18) / 2, 18, 18), self.checkState(), self.underMouse())
        p.setFont(font(13))
        p.setPen(color("ink"))
        text = p.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - 28)
        self.setToolTip(self.text() if text != self.text() else "")
        p.drawText(QRectF(27, 0, self.width() - 27, self.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
        if self.hasFocus() and self._keyboard:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)


def paint_check(p: QPainter, r: QRectF, state, hover=False) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = r.adjusted(0.75, 0.75, -0.75, -0.75)
    if state == Qt.CheckState.Unchecked:
        p.setPen(QPen(color("ink2" if hover else "edge"), 1.5))
        p.setBrush(color("raised"))
        p.drawRoundedRect(r, 4.5, 4.5)
        return
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color("accent"))
    p.drawRoundedRect(r, 4.5, 4.5)
    p.setPen(QPen(color("on_accent"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    c, s = r.center(), r.width()
    if state == Qt.CheckState.PartiallyChecked:
        p.drawLine(QPointF(c.x() - s * 0.24, c.y()), QPointF(c.x() + s * 0.24, c.y()))
    else:
        p.drawPolyline([QPointF(c.x() - s * 0.25, c.y()), QPointF(c.x() - s * 0.06, c.y() + s * 0.19),
                        QPointF(c.x() + s * 0.26, c.y() - s * 0.18)])


class Combo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMaxVisibleItems(14)
        self.setMinimumContentsLength(4)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.prefix = ""

    def _shown(self):
        return self.prefix + (self.currentText() or self.placeholderText())

    def sizeHint(self):
        m = QFontMetrics(font(13, 500))
        widest = max((m.horizontalAdvance(self.itemText(i)) for i in range(min(60, self.count()))), default=60)
        return QSize(m.horizontalAdvance(self.prefix) + widest + 44, 34)

    def minimumSizeHint(self):
        return QSize(70, 34)

    def wheelEvent(self, e):
        e.ignore()  # scrolling the panel must not change a value by accident

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.6)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        focus = bool(opt.state & QStyle.StateFlag.State_HasFocus)
        p.setPen(QPen(color("accent" if focus else "ink2" if self.underMouse() else "edge"), 2 if focus else 1))
        p.setBrush(color("raised"))
        d = 1 if focus else 0.5
        p.drawRoundedRect(QRectF(self.rect()).adjusted(d, d, -d, -d), 7, 7)
        p.setFont(font(13))
        p.setPen(color("ink2" if self.currentIndex() < 0 else "ink"))
        text = p.fontMetrics().elidedText(self._shown(), Qt.TextElideMode.ElideRight, self.width() - 38)
        p.drawText(QRectF(10, 0, self.width() - 36, self.height()), int(Qt.AlignmentFlag.AlignVCenter), text)
        icons.draw(p, "down", QRectF(self.width() - 25, (self.height() - 15) / 2, 15, 15), color("ink2"))


class Card(QFrame):
    """A panel on the wall."""

    def __init__(self, parent=None, tone="surface", border=True, radius=12):
        super().__init__(parent)
        self.tone, self.border, self.radius = tone, border, radius

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(color("line"), 1) if self.border else Qt.PenStyle.NoPen)
        p.setBrush(color(self.tone))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)


class Notice(Card):
    """A short message with an icon; tone 'warn_bg' for things to look at."""

    def __init__(self, text="", icon="alert", tone="warn_bg", ink="warn_ink"):
        super().__init__(tone=tone, border=False, radius=8)
        self.icon_name, self.ink = icon, ink
        row = QHBoxLayout(self)
        row.setContentsMargins(38, 9, 12, 9)
        self.text = label(text, wrap=True)
        row.addWidget(self.text)
        self._tint()
        theme.changed.connect(self._tint)

    def _tint(self):
        self.text.setStyleSheet(f"color: {getattr(theme.p, self.ink)};")

    def set(self, text: str) -> None:
        self.text.setText(text)
        self.setVisible(bool(text))

    def paintEvent(self, e):
        super().paintEvent(e)
        icons.draw(QPainter(self), self.icon_name, QRectF(12, 9, 18, 18), color(self.ink))


def paint_shelf(p: QPainter, x: float, y: float, w: float) -> None:
    """A shelf edge whose top starts at y. Books stand at y + 3."""
    p.setPen(Qt.PenStyle.NoPen)
    p.fillRect(QRectF(x, y, w, 4), color("shelf_top"))
    p.fillRect(QRectF(x, y + 4, w, 6), color("shelf_front"))
    g = QLinearGradient(0, y + 10, 0, y + 20)
    g.setColorAt(0, color("shelf_shadow", 0.55))
    g.setColorAt(1, color("shelf_shadow", 0))
    p.fillRect(QRectF(x, y + 10, w, 10), g)


class SpineShelf(QWidget):
    """Progress shown as books filling a shelf; full, it is also the app's emblem."""

    def __init__(self, height=96, value=0.0, seed=7, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._value, self._shown, self._seed = value, value, seed
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(300)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._step)

    def _step(self, v):
        self._shown = v
        self.update()

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, value))
        self.setAccessibleDescription(f"{round(self._value * 100)} %")
        if not motion() or self._value < self._shown:
            self._anim.stop()
            self._step(self._value)
        elif abs(self._value - self._shown) > 0.001:
            self._anim.stop()
            self._anim.setStartValue(float(self._shown))
            self._anim.setEndValue(float(self._value))
            self._anim.start()

    def _spines(self, width: float, tall: float):
        """The books, stretched a little so that the row ends where the shelf does."""
        books = list(self._draw_lots(width, tall))
        end = books[-1][0] + books[-1][1]
        k = (width - 6) / end
        return [(x * k, w * k, *rest) for x, w, *rest in books]

    def _draw_lots(self, width: float, tall: float):
        rnd, x, last = random.Random(self._seed), 6.0, None
        while x < width - 24:
            w = rnd.choice((13, 16, 18, 21, 25, 30)) * tall / 84
            tone = rnd.choice([c for c in CLOTH if c != last])
            last = tone
            yield x, w, tall * rnd.uniform(0.66, 0.98), QColor(tone), rnd.randrange(4), rnd.random() < 0.05
            x += w + 1.5

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        floor = self.height() - 20
        paint_shelf(p, 0, floor, self.width())
        floor += 2
        reach = self._shown * (self.width() - 6)
        for x, w, h, tone, style, marked in self._spines(self.width(), floor - 6):
            if x + w * 0.5 > reach and self._shown < 1:
                break
            r = QRectF(x, floor - h, w, h)
            if theme.p.dark:
                tone = mix(tone, QColor("white"), 0.12)
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, tone.lighter(118))
            g.setColorAt(0.35, tone)
            g.setColorAt(1, tone.darker(125))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(r, 2, 2)
            p.setBrush(QColor(246, 236, 212, 190))
            inner = r.adjusted(w * 0.2, 0, -w * 0.2, 0)
            if style == 0:
                for t in (0.12, 0.17, 0.82):
                    p.drawRect(QRectF(r.x(), r.y() + h * t, w, 1.5))
            elif style == 1:
                p.drawRect(QRectF(inner.x(), r.y() + h * 0.16, inner.width(), h * 0.26))
            elif style == 2:
                p.drawRect(QRectF(r.x(), r.y() + h * 0.2, w, 1.5))
                p.drawRect(QRectF(r.x(), r.y() + h * 0.72, w, 1.5))
                p.drawRect(QRectF(r.center().x() - 1, r.y() + h * 0.3, 2, h * 0.32))
            if marked:
                p.setBrush(color("ribbon"))
                p.drawRect(QRectF(r.center().x() - 3, r.y() - 5, 6, 16))


def motion() -> bool:
    """Whether animations are welcome."""
    from PySide6.QtWidgets import QApplication

    if settings.get("reduce_motion"):
        return False
    return QApplication.style().styleHint(QStyle.StyleHint.SH_Widget_Animation_Duration) > 0


def fade_in(w: QWidget) -> None:
    """A short cross-fade when a page appears."""
    if not motion():
        return
    effect = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(effect)
    a = QVariantAnimation(w)
    a.setDuration(140)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.valueChanged.connect(effect.setOpacity)
    a.finished.connect(lambda: w.setGraphicsEffect(None))
    a.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)


class Toast(QFrame):
    """A message over the bottom of the window that leaves on its own."""

    def __init__(self, parent):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 8, 8)
        row.setSpacing(S3)
        self.text = label()
        self.action = QPushButton()
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.setFlat(True)
        self._close = QPushButton()
        self._close.setFlat(True)
        self._close.setFixedSize(26, 26)
        self._close.setAccessibleName(tr("Dismiss"))
        self._close.setToolTip(tr("Dismiss"))
        self._close.clicked.connect(self.hide)
        self._bar = QProgressBar()  # moves while something is being written
        self._bar.setRange(0, 0)
        self._bar.setTextVisible(False)
        self._bar.setFixedSize(72, 6)
        for w in (self.text, self._bar, self.action, self._close):
            row.addWidget(w)
        self._slot = None
        self.lift = 20  # above the bottom of the window
        self.action.clicked.connect(self._run)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.hide)
        parent.installEventFilter(self)
        self.hide()

    def _run(self):
        self.hide()
        if self._slot:
            self._slot()

    def say(self, text: str, action: str = "", slot=None, ms: int = 6000, busy=False) -> None:
        p = theme.p
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {p.wall};")
        self.text.setWordWrap(False)
        self._bar.setVisible(busy)
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.action.setStyleSheet(
            f"QPushButton {{ color: {p.wall}; font-weight: 600; border: 1px solid {p.wall}; border-radius: 6px;"
            f"padding: 4px 10px; }} QPushButton:focus {{ border-width: 2px; padding: 3px 9px; }}")
        self._close.setIcon(icons.icon("close", QColor(p.wall)))
        self._close.setStyleSheet("border: none;")
        self._slot = slot
        limit = self.parent().width() - 48
        self.text.setMaximumWidth(16777215)
        self.adjustSize()
        if self.width() > limit:
            self.text.setWordWrap(True)
            self.text.setFixedWidth(max(160, limit - 60 - (self.action.sizeHint().width() + S3 if action else 0)))
            self.adjustSize()
            self.text.setMinimumWidth(0)
        self._place()
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _place(self):
        host = self.parent()
        self.move((host.width() - self.width()) // 2, host.height() - self.height() - self.lift)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("ink"))
        p.drawRoundedRect(self.rect(), 10, 10)


def ask(parent, title: str, text: str, yes: str, danger=False) -> bool:
    """A plain question. The button says what will happen."""
    d = QDialog(parent)
    d.setWindowTitle(title)
    col = QVBoxLayout(d)
    col.setContentsMargins(S5, S5, S5, S4)
    col.setSpacing(S3)
    col.addWidget(label(title, "h2", wrap=True))
    body = label(text, wrap=True)
    body.setMinimumWidth(360)
    col.addWidget(body)
    col.addSpacing(S2)
    row = QHBoxLayout()
    row.addStretch()
    no = Button(tr("Go back"))
    go = Button(yes, kind="danger" if danger else "primary")
    no.clicked.connect(d.reject)
    go.clicked.connect(d.accept)
    row.addWidget(no)
    row.addWidget(go)
    col.addLayout(row)
    no.setFocus()
    return d.exec() == QDialog.DialogCode.Accepted

