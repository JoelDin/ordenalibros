"""Making the sorted copy: choices with a live preview, the copy itself, and what came of it."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from ordenalibros import core
from ordenalibros.core import CopyItem, CopyProgress, CopyReport, CopyStatus
from ordenalibros.i18n import tr

from . import icons, settings
from .detail import human_size, open_path
from .session import Session, fold, num
from .theme import S1, S2, S3, S4, S5, S6, color, font
from .welcome import short_path
from .widgets import Button, Card, Check, Combo, Elided, Notice, SpineShelf, label, set_role

CUSTOM = "custom"
NOWHERE = QModelIndex()  # the parent of the top level


def field_word(name: str) -> str:
    return {
        "author": tr("Author"), "author_sort": tr("Surname, Name"), "series": tr("Series"), "number": tr("No."),
        "number2": tr("No. (01)"), "title": tr("Title"), "genre": tr("Genre"), "language": tr("Language"),
        "year": tr("Year"), "original": tr("Original name"),
    }.get(name, name)


class Node:
    __slots__ = ("name", "parent", "children", "row", "is_file", "files")

    def __init__(self, name: str, parent: Node | None, is_file: bool):
        self.name, self.parent, self.is_file = name, parent, is_file
        self.children: list[Node] = []
        self.row = 0
        self.files = 1 if is_file else 0


def build_tree(items: list[CopyItem], destination: Path) -> Node:
    """The folders the copy will create. Runs in the worker thread."""
    root = Node(destination.name or str(destination), None, False)
    folders: dict[tuple, Node] = {(): root}
    for item in items:
        parts = item.target.relative_to(destination).parts
        for depth in range(1, len(parts)):
            key = parts[:depth]
            if key not in folders:
                parent = folders[parts[: depth - 1]]
                folders[key] = Node(parts[depth - 1], parent, False)
                parent.children.append(folders[key])
        parent = folders[parts[:-1]]
        parent.children.append(Node(parts[-1], parent, True))
        while parent:
            parent.files += 1
            parent = parent.parent
    for folder in folders.values():
        folder.children.sort(key=lambda n: (n.is_file, fold(n.name)))
        for i, child in enumerate(folder.children):
            child.row = i
    return root


@dataclass
class Preview:
    root: Node
    items: list[CopyItem]
    needed: int
    free: int


class TreeModel(QAbstractItemModel):
    def __init__(self):
        super().__init__()
        self.top = Node("", None, False)
        self._nodes: dict[int, Node] = {}  # keeps the nodes alive while Qt holds their ids

    def set(self, root: Node | None) -> None:
        self.beginResetModel()
        self.top = Node("", None, False)
        self._nodes = {}
        if root is not None:
            root.parent = self.top
            self.top.children = [root]
        self.endResetModel()

    def node(self, index) -> Node:
        return self._nodes[index.internalId()] if index.isValid() else self.top

    def index(self, row, column, parent=NOWHERE):
        children = self.node(parent).children
        if not (0 <= row < len(children) and column == 0):
            return QModelIndex()
        child = children[row]
        self._nodes[id(child)] = child
        return self.createIndex(row, column, id(child))

    def parent(self, index=None):
        node = self.node(index).parent if index is not None and index.isValid() else None
        if node is None or node is self.top:
            return QModelIndex()
        self._nodes[id(node)] = node
        return self.createIndex(node.row, 0, id(node))

    def rowCount(self, parent=NOWHERE):
        return len(self.node(parent).children)

    def columnCount(self, parent=NOWHERE):
        return 1

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self.node(index).name
        return None


class _TreeRow(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(100, 30)

    def paint(self, p, option, index):
        node = index.model().node(index)
        r = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not option.state & QStyle.StateFlag.State_Enabled:
            p.setOpacity(0.35)
        if option.state & QStyle.StateFlag.State_Selected:
            p.setPen(QPen(color("accent"), 1.5) if option.state & QStyle.StateFlag.State_HasFocus
                     else Qt.PenStyle.NoPen)
            p.setBrush(color("tint"))
            p.drawRoundedRect(r.adjusted(1, 1, -5, -1), 6, 6)
        icons.draw(p, "file" if node.is_file else "folder", QRectF(r.left() + 5, r.center().y() - 8, 17, 17),
                   color("ink2" if node.is_file else "accent"))
        right = r.right() - 14
        if not node.is_file:
            p.setFont(font(12))
            p.setPen(color("ink2"))
            count = num(node.files)
            w = p.fontMetrics().horizontalAdvance(count)
            p.drawText(QRectF(right - w, r.top(), w + 2, r.height()), int(Qt.AlignmentFlag.AlignVCenter), count)
            right -= w + 10
        p.setFont(font(13, 400 if node.is_file else 600))
        p.setPen(color("ink"))
        box = QRectF(r.left() + 30, r.top(), right - r.left() - 30, r.height())
        text = p.fontMetrics().elidedText(node.name, Qt.TextElideMode.ElideMiddle, int(box.width()))
        p.drawText(box, int(Qt.AlignmentFlag.AlignVCenter), text)
        p.restore()


class Tree(QTreeView):
    def __init__(self):
        super().__init__()
        self.setModel(TreeModel())
        self.setItemDelegate(_TreeRow(self))
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setIndentation(20)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName(tr("Preview of the folders"))

    def drawBranches(self, p, rect: QRect, index):
        if self.model().node(index).children:
            box = QRectF(rect.right() - 17, rect.center().y() - 7, 15, 15)
            icons.draw(p, "down" if self.isExpanded(index) else "right", box, color("ink2"))

    def show_preview(self, root: Node | None) -> None:
        self.model().set(root)
        if root is None:
            return
        top = self.model().index(0, 0)
        self.expand(top)
        room = 14  # open the first folders until the page is about full
        for i in range(min(8, len(root.children))):
            index = self.model().index(i, 0, top)
            if room <= 0 or self.model().node(index).is_file:
                break
            self.expandRecursively(index, 3)
            room -= self.model().node(index).files + 1


class _Space(QWidget):
    """Space needed against space free."""

    def __init__(self):
        super().__init__()
        self.needed, self.free = 0, 0
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, needed, free):
        self.needed, self.free = needed, free
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect())
        p.setBrush(color("line"))
        p.drawRoundedRect(r, 3, 3)
        if self.needed:
            share = min(1.0, self.needed / max(1, self.free))
            p.setBrush(color("error" if self.needed > self.free else "accent"))
            p.drawRoundedRect(QRectF(0, 0, max(6.0, r.width() * share), r.height()), 3, 3)


class PlanView(QWidget):
    start = Signal()
    back = Signal()
    review = Signal()
    leave_out = Signal()

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.preview: Preview | None = None
        self._task = None
        self._problem = ""
        self._timer = QTimer(self, singleShot=True, interval=220)
        self._timer.timeout.connect(self._work_out)

        side = QWidget()
        side.setObjectName("scrolled")
        left = QVBoxLayout(side)
        left.setContentsMargins(S5, S5, S5, S5)
        left.setSpacing(S2)
        left.addWidget(label(tr("Make a sorted copy"), "h1", wrap=True))
        left.addWidget(label(tr("Your books are copied into new folders. The originals stay as they are."), "muted",
                             wrap=True))
        left.addSpacing(S4)
        left.addWidget(label(tr("Copy to"), "h3"))
        row = QHBoxLayout()
        row.setSpacing(S2)
        self.destination = QLineEdit()
        self.destination.setAccessibleName(tr("Copy to"))
        self.destination.textEdited.connect(self._destination_typed)
        self.pick = Button(icon="folder", tip=tr("Choose a folder"))
        self.pick.clicked.connect(self._choose_destination)
        row.addWidget(self.destination, 1)
        row.addWidget(self.pick)
        left.addLayout(row)
        self.destination_error = label("", "error", wrap=True)
        self.destination_error.hide()
        left.addWidget(self.destination_error)

        left.addSpacing(S4)
        left.addWidget(label(tr("Folders"), "h3"))
        self.presets = Combo()
        self.presets.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.presets.setAccessibleName(tr("Folders"))
        for name, template in core.PATTERNS:
            self.presets.addItem(tr(name), template)
        self.presets.addItem(tr("My own pattern"), CUSTOM)
        self.presets.activated.connect(self._preset_chosen)
        left.addWidget(self.presets)
        self.custom = QWidget()
        custom = QVBoxLayout(self.custom)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.setSpacing(S2)
        self.pattern = QLineEdit()
        self.pattern.setAccessibleName(tr("My own pattern"))
        self.pattern.textChanged.connect(lambda _: self._changed())
        custom.addWidget(self.pattern)
        self.pattern_error = label("", "error", wrap=True)
        self.pattern_error.hide()
        custom.addWidget(self.pattern_error)
        custom.addWidget(label(tr("Click to insert. A slash / starts a new folder."), "small", wrap=True))
        chips = QGridLayout()
        chips.setSpacing(6)
        for i, name in enumerate(core.FIELDS):
            chip = Button(field_word(name), small=True)
            chip.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            chip.clicked.connect(lambda _=False, n=name: self._insert(n))
            chips.addWidget(chip, i // 3, i % 3)
        custom.addLayout(chips)
        left.addWidget(self.custom)

        left.addSpacing(S4)
        left.addWidget(label(tr("Options"), "h3"))
        self.skip = Check(tr("Copy identical files only once"))
        self.skip.setChecked(settings.get("skip_duplicates"))
        self.skip.toggled.connect(lambda on: settings.put("skip_duplicates", on))
        left.addWidget(self.skip)
        left.addWidget(label(tr("A spreadsheet with the whole list is saved next to the books."), "small", wrap=True))
        self.doubts = Notice()
        left.addSpacing(S2)
        left.addWidget(self.doubts)
        self.doubt_actions = QWidget()
        actions = QHBoxLayout(self.doubt_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(S2)
        look, drop = Button(tr("Review them"), small=True), Button(tr("Leave them out"), small=True)
        look.clicked.connect(self.review)
        drop.clicked.connect(self.leave_out)
        actions.addWidget(look)
        actions.addWidget(drop)
        actions.addStretch()
        left.addWidget(self.doubt_actions)
        left.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        area.setWidget(side)
        area.viewport().setAutoFillBackground(False)
        self.area = area

        card = Card()
        right = QVBoxLayout(card)
        right.setContentsMargins(S4, S4, S1, S2)
        right.setSpacing(S2)
        right.addWidget(label(tr("This is how it will look"), "h2"))
        self.tree = Tree()
        right.addWidget(self.tree, 1)
        holder = QVBoxLayout()
        holder.setContentsMargins(0, S5, S5, S4)
        holder.addWidget(card)

        foot = _Foot()
        bar = QHBoxLayout(foot)
        bar.setContentsMargins(S5, S3, S5, S3)
        bar.setSpacing(S4)
        self.space = _Space()
        self.space_text = label("", "muted")
        room = QVBoxLayout()
        room.setSpacing(6)
        room.addWidget(self.space_text)
        room.addWidget(self.space)
        bar.addLayout(room, 1)
        back = Button(tr("Back to the library"))
        back.clicked.connect(self.back)
        self.go = Button("", kind="primary")
        self.go.clicked.connect(self.start)
        bar.addWidget(back)
        bar.addWidget(self.go)

        top = QHBoxLayout()
        top.setSpacing(0)
        top.addWidget(area)
        top.addLayout(holder, 1)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addLayout(top, 1)
        col.addWidget(foot)
        self._load_pattern()

    def _load_pattern(self) -> None:
        saved = settings.get("pattern") or core.PATTERNS[0][1]
        at = self.presets.findData(saved)
        self.presets.setCurrentIndex(at if at >= 0 else self.presets.count() - 1)
        self.pattern.setText(saved)
        self.custom.setVisible(at < 0)

    def current_pattern(self) -> str:
        data = self.presets.currentData()
        return self.pattern.text().strip() if data == CUSTOM else data

    def current_destination(self) -> Path | None:
        text = self.destination.text().strip()
        path = Path(text).expanduser() if text else None
        return path if path and path.is_absolute() else None

    def enter(self) -> None:
        """Called each time the page is shown: the library may have changed."""
        target = self.session.destination or self.session.suggested_destination()
        self.destination.setText(short_path(str(target)))
        self.destination.setCursorPosition(0)
        chosen = [b for b in self.session.books if b.selected]
        doubtful = sum(b.needs_review for b in chosen)
        self.doubt_actions.setVisible(doubtful > 0)
        self.doubts.set("" if not doubtful else tr("1 book still has a doubtful author.") if doubtful == 1
                        else tr("{n} books still have a doubtful author.", n=num(doubtful)))
        n = len(chosen)
        self.go.setText(tr("Copy 1 book") if n == 1 else tr("Copy {n} books", n=num(n)))
        self.go.updateGeometry()
        self._changed(now=True)

    def _destination_typed(self, _) -> None:
        self.session.destination = self.current_destination()
        self._changed()

    def _choose_destination(self) -> None:
        start = self.current_destination()
        while start and not start.exists() and start != start.parent:
            start = start.parent
        picked = QFileDialog.getExistingDirectory(self, tr("Copy to"), str(start or self.session.root))
        if picked:
            self.session.destination = Path(picked)
            self.destination.setText(picked)
            self._changed()

    def _preset_chosen(self, _) -> None:
        data = self.presets.currentData()
        self.custom.setVisible(data == CUSTOM)
        if data != CUSTOM:
            self.pattern.setText(data)  # so that a pattern of one's own starts from the last one
        else:
            self.pattern.setFocus()
        self._changed()

    def _insert(self, name: str) -> None:
        self.pattern.insert("{" + name + "}")
        self.pattern.setFocus()

    def _changed(self, now: bool = False) -> None:
        self.detach()  # a preview of the old choices must not enable the button
        self.preview = None
        self.go.setEnabled(False)
        if now:
            self._work_out()
        else:
            self._timer.start()

    def _work_out(self) -> None:
        if self.session.root is None:
            return
        pattern, destination = self.current_pattern(), self.current_destination()
        wrong = core.validate_pattern(pattern)
        self.pattern_error.setText(tr(wrong) if wrong else "")
        self.pattern_error.setVisible(bool(wrong))
        _mark(self.pattern, bool(wrong))
        if destination:
            bad = core.check_destination(self.session.root, destination)
            bad = tr(bad) if bad else ""
        else:
            bad = tr("Type the full path of a folder.")
        self.destination_error.setText(bad)
        self.destination_error.setVisible(bool(bad))
        self.destination.setToolTip(str(destination or ""))
        _mark(self.destination, bool(bad))
        if not wrong:
            settings.put("pattern", pattern)
        if wrong or bad:
            self.preview = None
            self.tree.setEnabled(False)  # the last good preview stays, dimmed, instead of flickering while typing
            self.space.set(0, 0)
            self.space_text.setText(tr("Fix what is marked in red to go on."))
            set_role(self.space_text, "muted")
            return
        root, books = self.session.root, self.session.books

        def work(task):
            items = core.present(root, core.plan(books, destination, pattern))
            if task.cancelled():
                raise core.Cancelled
            return Preview(build_tree(items, destination), items, core.space_needed(items),
                           core.free_space(destination))

        task = None
        task = self.session.pool.start(
            work, lambda p: self._show(p) if self._task is task else None,
            lambda e: self._failed(e) if self._task is task else None)
        self._task = task

    def detach(self) -> None:
        """Forget the preview under way."""
        self._timer.stop()
        if self._task:
            self._task.cancel()
        self._task = None

    def _show(self, preview: Preview) -> None:
        self._task = None
        self.preview = preview
        self.tree.setEnabled(True)
        self.tree.show_preview(preview.root)
        self.space.set(preview.needed, preview.free)
        short = preview.needed > preview.free
        needed, free = human_size(preview.needed), human_size(preview.free)
        if not preview.items:
            text = tr("No books are included in the copy.")
        elif short:
            text = tr("Not enough space: {needed} needed, {free} free. Choose another disk.", needed=needed, free=free)
        else:
            text = tr("{needed} needed, {free} free", needed=needed, free=free)
        self.space_text.setText(text)
        set_role(self.space_text, "error" if short else "muted")
        self.go.setEnabled(bool(preview.items) and not short)

    def _failed(self, error) -> None:
        self._task = None
        self.preview = None
        self.tree.show_preview(None)
        self.space_text.setText(tr("The preview could not be made: {reason}", reason=str(error)))
        set_role(self.space_text, "error")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.area.setFixedWidth(max(370, min(460, self.width() * 38 // 100)))


def _mark(w: QWidget, wrong: bool) -> None:
    """A red outline around what has to be corrected."""
    if bool(w.property("problem")) != wrong:
        w.setProperty("problem", wrong)
        w.style().polish(w)


class _Foot(QFrame):
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), color("surface"))
        p.fillRect(0, 0, self.width(), 1, color("line"))


def duration(seconds: float) -> str:
    s = int(seconds)
    if s < 60:
        return tr("{n} s", n=max(1, s))
    if s < 3600:
        return tr("{m} min {s} s", m=s // 60, s=s % 60)
    return tr("{h} h {m} min", h=s // 3600, m=s % 3600 // 60)


class CopyView(QWidget):
    cancel = Signal()
    pause = Signal(bool)

    def __init__(self):
        super().__init__()
        col = _middle(self)
        self.title = label(tr("Copying your books"), "h1")
        self.where = Elided(role="ink2", mode=Qt.TextElideMode.ElideMiddle)
        self.shelf = SpineShelf(150)
        self.percent = label("0 %", "h2")
        self.counts = label("", "muted")
        self.name = Elided(role="ink2", mode=Qt.TextElideMode.ElideMiddle)
        self.speed = label("", "muted")
        col.addWidget(self.title)
        col.addSpacing(S1)
        col.addWidget(self.where)
        col.addSpacing(S4)
        col.addWidget(self.shelf)
        col.addSpacing(S3)
        row = QHBoxLayout()
        row.addWidget(self.percent)
        row.addStretch()
        row.addWidget(self.speed)
        col.addLayout(row)
        col.addSpacing(S1)
        col.addWidget(self.counts)
        col.addSpacing(S1)
        col.addWidget(self.name)
        col.addSpacing(S5)
        row = QHBoxLayout()
        row.setSpacing(S2)
        self.pause_button = Button(tr("Pause"), "pause")
        self.pause_button.clicked.connect(self._pause)
        self.stop = Button(tr("Cancel"), kind="danger")
        self.stop.clicked.connect(self._cancel)
        row.addWidget(self.pause_button)
        row.addWidget(self.stop)
        row.addStretch()
        col.addLayout(row)
        col.addStretch(3)
        self.paused = False
        self._marks: deque[tuple[float, int]] = deque(maxlen=120)

    def start(self, destination: Path) -> None:
        self.where.setText(short_path(str(destination)))
        self.shelf.set_value(0)
        self.percent.setText("0 %")
        for w in (self.counts, self.name, self.speed):
            w.setText("")
        self._marks.clear()
        self._set_paused(False)
        self.title.setText(tr("Copying your books"))
        for b in (self.stop, self.pause_button):
            b.setEnabled(True)

    def _set_paused(self, on: bool) -> None:
        self.paused = on
        self.pause_button.setText(tr("Resume") if on else tr("Pause"))
        self.pause_button.icon_name = "play" if on else "pause"
        self.pause_button.updateGeometry()
        self.title.setText(tr("Copy paused") if on else tr("Copying your books"))
        self._marks.clear()
        if on:
            self.speed.setText("")

    def _pause(self):
        self._set_paused(not self.paused)
        self.pause.emit(self.paused)

    def _cancel(self):
        self.setFocus()  # a disabled button would pass the focus to any other
        self.stop.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.title.setText(tr("Stopping…"))
        self.cancel.emit()

    def progress(self, c: CopyProgress) -> None:
        if c.name is None:  # the books are in place, only the list is missing
            self._set_paused(False)
            self.title.setText(tr("Writing the spreadsheet…"))
            self.name.setText("")
            self.speed.setText("")
            self.pause_button.setEnabled(False)
            return
        share = c.bytes_done / c.bytes_total if c.bytes_total else c.index / max(1, c.total)
        self.shelf.set_value(share)
        self.percent.setText(f"{int(share * 100)} %")
        self.counts.setText(tr("{n} of {total} files, {done} of {size}", n=num(c.index), total=num(c.total),
                               done=human_size(c.bytes_done), size=human_size(c.bytes_total)))
        self.name.setText(c.name)
        now = time.monotonic()
        while self._marks and now - self._marks[0][0] > 6:
            self._marks.popleft()
        self._marks.append((now, c.bytes_done))
        elapsed = now - self._marks[0][0]
        if elapsed > 1 and not self.paused:
            rate = (c.bytes_done - self._marks[0][1]) / elapsed
            if rate > 0:
                left = duration((c.bytes_total - c.bytes_done) / rate)
                self.speed.setText(tr("{speed}/s, {time} left", speed=human_size(rate), time=left))


@dataclass
class CopyResult:
    report: CopyReport
    destination: Path
    sheet: Path | None
    sheet_error: str = ""


class ResultView(QWidget):
    back = Signal()
    again = Signal()

    def __init__(self):
        super().__init__()
        self.result: CopyResult | None = None
        col = _middle(self)
        self.shelf = SpineShelf(120)
        self.title = label("", "h1", wrap=True)
        self.text = label("", "muted", wrap=True)
        col.addWidget(self.shelf)
        col.addSpacing(S4)
        col.addWidget(self.title)
        col.addSpacing(S1)
        col.addWidget(self.text)
        col.addSpacing(S4)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(0)
        col.addLayout(self.rows)
        self.notice = Notice()
        self.rows_gap = QWidget()
        self.rows_gap.setFixedHeight(S3)
        col.addWidget(self.rows_gap)
        col.addWidget(self.notice)
        self.problems_card = Card()
        inner = QVBoxLayout(self.problems_card)
        inner.setContentsMargins(S4, S3, S2, S2)
        inner.setSpacing(S2)
        inner.addWidget(label(tr("What could not be copied"), "h3"))
        self.problems = QScrollArea()
        self.problems.setWidgetResizable(True)
        self.problems.setFrameShape(QFrame.Shape.NoFrame)
        self.problems.setMinimumHeight(90)
        self.problems.viewport().setAutoFillBackground(False)
        inner.addWidget(self.problems)
        col.addSpacing(S3)
        col.addWidget(self.problems_card, 4)
        col.addSpacing(S4)
        row = QHBoxLayout()
        row.setSpacing(S2)
        self.open = Button(tr("Open the folder"), "folder", "primary")
        self.open.clicked.connect(lambda: open_path(self.result.destination))
        self.sheet = Button(tr("Open the spreadsheet"), "table")
        self.sheet.clicked.connect(lambda: open_path(self.result.sheet))
        self.retry = Button(tr("Try again"), "redo")
        self.retry.clicked.connect(self.again)
        done = Button(tr("Back to the library"), kind="ghost")
        done.clicked.connect(self.back)
        for w in (self.open, self.sheet, self.retry, done):
            row.addWidget(w)
        row.addStretch()
        col.addLayout(row)
        col.addStretch(3)

    def show_result(self, r: CopyResult) -> None:
        self.result = r
        rep = r.report
        copied = rep.count(CopyStatus.COPIED)
        there, twice = rep.count(CopyStatus.ALREADY_THERE), rep.count(CopyStatus.DUPLICATE)
        errors = [i for i in rep.items if i.status == CopyStatus.ERROR]
        waiting = rep.count(CopyStatus.PENDING)
        if rep.destination_lost:
            title = tr("The destination disk is gone")
            text = tr("Connect it again and copy once more: what is already there is not repeated.")
        elif rep.out_of_space:
            title = tr("The disk is full")
            text = tr("Free some space or choose another disk, then copy again: what is already there is not repeated.")
        elif rep.cancelled:
            title = tr("Copy stopped")
            text = tr("The books already copied stay there. Copy again to finish: they are not repeated.")
        elif errors:
            title = tr("Done, with some problems")
            text = tr("Everything else is in its place.")
        else:
            title = tr("Your books are in order")
            text = tr("Saved in {folder}", folder=short_path(str(r.destination)))
        self.title.setText(title)
        self.text.setText(text)
        total = max(1, len(rep.items))
        self.shelf.set_value((total - waiting - len(errors)) / total)
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        detail = ""
        if rep.bytes_copied:
            detail = tr("{size} in {time}", size=human_size(rep.bytes_copied), time=duration(rep.seconds))
        for icon, tone, text, count, more in (
            ("check", "accent", tr("Copied"), copied, detail),
            ("folder", "ink2", tr("Already there"), there, tr("left as they were")),
            ("copies", "ink2", tr("Identical copies skipped"), twice, ""),
            ("alert", "error", tr("Not copied because of an error"), len(errors), ""),
            ("pause", "ink2", tr("Not reached"), waiting, ""),
        ):
            if count or icon == "check":
                self.rows.addWidget(_ResultRow(icon, tone, text, count, more))
        self.notice.set(tr("The spreadsheet could not be saved: {reason}", reason=tr(r.sheet_error))
                        if r.sheet_error else "")
        self.problems_card.setVisible(bool(errors))
        if errors:
            inside = QWidget()
            inside.setObjectName("scrolled")
            col = QVBoxLayout(inside)
            col.setContentsMargins(0, 0, S2, 0)
            col.setSpacing(S2)
            for item in errors[:200]:
                line = QVBoxLayout()
                line.setSpacing(0)
                line.addWidget(Elided(item.source.name, weight=600, mode=Qt.TextElideMode.ElideMiddle))
                line.addWidget(label(tr(item.detail), "small", wrap=True))
                col.addLayout(line)
            if len(errors) > 200:
                col.addWidget(label(tr("And {n} more.", n=num(len(errors) - 200)), "small"))
            col.addStretch()
            self.problems.setWidget(inside)
        self.sheet.setVisible(r.sheet is not None)
        self.retry.setVisible(bool(errors or waiting))


class _ResultRow(QWidget):
    def __init__(self, icon, tone, text, count, more):
        super().__init__()
        self.icon, self.tone, self.text, self.count, self.more = icon, tone, text, num(count), more
        self.setFixedHeight(40)
        self.setAccessibleName(f"{text}: {count}")

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(0, self.height() - 1, self.width(), 1, color("line"))
        mid = self.height() / 2
        icons.draw(p, self.icon, QRectF(0, mid - 9, 18, 18), color(self.tone))
        align = int(Qt.AlignmentFlag.AlignVCenter)
        p.setFont(font(14, 600))
        p.setPen(color("ink"))
        w = p.fontMetrics().horizontalAdvance(self.count)
        p.drawText(QRectF(self.width() - w - 2, 0, w + 2, self.height()), align, self.count)
        p.setFont(font(13))
        p.drawText(QRectF(30, 0, self.width(), self.height()), align, self.text)
        if self.more:
            x = 30 + p.fontMetrics().horizontalAdvance(self.text) + 10
            p.setPen(color("ink2"))
            p.drawText(QRectF(x, 0, self.width() - x - w - 12, self.height()), align, self.more)


def _middle(page: QWidget) -> QVBoxLayout:
    row = QHBoxLayout(page)
    row.setContentsMargins(S6, S5, S6, S5)
    host = QWidget()
    host.setMaximumWidth(720)
    row.addStretch(1)
    row.addWidget(host, 1000)
    row.addStretch(1)
    col = QVBoxLayout(host)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(0)
    col.addStretch(2)
    return col


class OrganisePage(QStackedWidget):
    back = Signal()
    busy = Signal(bool)

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.task = None
        self.planning = PlanView(session)
        self.copying = CopyView()
        self.finished = ResultView()
        for w in (self.planning, self.copying, self.finished):
            self.addWidget(w)
        self.planning.start.connect(self.start_copy)
        self.planning.back.connect(self.back)
        self.finished.back.connect(self._leave)
        self.finished.again.connect(self.enter)
        self.copying.cancel.connect(lambda: self.task and self.task.cancel())
        self.copying.pause.connect(lambda on: self.task and self.task.set_paused(on))

    def _leave(self) -> None:
        self.back.emit()
        self.setCurrentWidget(self.planning)

    def enter(self) -> None:
        if self.task is None:
            self.setCurrentWidget(self.planning)
            self.planning.enter()
            self.planning.tree.setFocus()

    def enter_again(self) -> None:
        """The books changed while the choices were on screen."""
        if self.task is None and self.currentWidget() is self.planning and self.isVisible():
            self.planning.enter()

    def start_copy(self) -> None:
        if self.task is not None or self.planning.preview is None:
            return
        session = self.session
        root, books = session.root, session.books
        destination, pattern = self.planning.current_destination(), self.planning.current_pattern()
        skip = self.planning.skip.isChecked()
        name = tr("Book list") + core.EXPORTERS["xlsx"][1]

        def work(task):
            items = core.present(root, core.plan(books, destination, pattern))
            report = core.copy(items, skip, task.report, task.cancelled, task.paused)
            result = CopyResult(report, destination, None)
            if not (report.cancelled or report.out_of_space):
                task.report(CopyProgress(len(items), len(items), None, 0, 0), final=True)
                try:
                    result.sheet = core.export(destination / name, books, "xlsx", root, items, destination)
                except Exception as error:  # the books are already copied: say so instead of failing
                    result.sheet_error = str(getattr(error, "strerror", None) or error)
            return result

        self.copying.start(destination)
        self.setCurrentWidget(self.copying)
        self.copying.pause_button.setFocus()
        self.task = session.pool.start(work, self._done, self._failed, self._stopped, self.copying.progress)
        self.busy.emit(True)

    def _over(self) -> None:
        self.task = None
        self.busy.emit(False)

    def _done(self, result: CopyResult) -> None:
        self._over()
        if result.report.count(CopyStatus.COPIED):
            # Next time the copy goes on there, and reading the library leaves it out.
            settings.put_destination(self.session.root, result.destination)
            self.session.destination = result.destination  # also if the language, and the suggestion, change
        self.finished.show_result(result)
        self.setCurrentWidget(self.finished)
        self.finished.open.setFocus()

    def _stopped(self) -> None:
        self._over()
        self.enter()

    def _failed(self, error) -> None:
        self._over()
        self.enter()
        self.planning.space_text.setText(tr("The copy could not start: {reason}", reason=str(error)))
        set_role(self.planning.space_text, "error")

    def state(self):
        return (self.indexOf(self.currentWidget()), self.finished.result)

    def restore(self, state) -> None:
        at, result = state
        if at == 2 and result:
            self.finished.show_result(result)
            self.setCurrentWidget(self.finished)
        else:
            self.enter()
