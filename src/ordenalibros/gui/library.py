"""The library page: filters, shelves or table, and the panel of the selected book."""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QEvent, QItemSelectionModel, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QContextMenuEvent, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QSlider,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ordenalibros.core import Book
from ordenalibros.i18n import tr

from . import icons, settings
from .covers import CoverStore
from .detail import DetailPanel, open_path, show_in_folder
from .keeper import Keeper
from .session import GROUPS, SORTS, Session, language_name, num
from .shelf import BookModel, BookTable, ShelfView, select_rows, selected_books
from .sidebar import Sidebar
from .theme import S2, S3, S4, S5, color
from .updater import Updater
from .widgets import Button, Combo, Elided, Segmented, label

ZOOM = (120, 144, 168, 200, 240)
NARROW = 1060


class _Empty(QWidget):
    """Shown when a filter or a search leaves nothing."""

    clear = Signal()

    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(S5, S5, S5, S5)
        col.setSpacing(S3)
        self.title = label("", "h2", wrap=True)
        self.text = label("", "muted", wrap=True)
        self.button = Button(tr("Show all books"))
        self.button.clicked.connect(self.clear)
        for w in (self.title, self.text):
            w.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        col.addStretch(2)
        col.addSpacing(44)
        col.addWidget(self.title)
        col.addWidget(self.text)
        col.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addStretch(3)
        self.icon = "search"

    def set(self, icon, title, text, button=True):
        self.icon = icon
        self.title.setText(title)
        self.text.setText(text)
        self.button.setVisible(button)

    def paintEvent(self, _):
        y = self.title.y() - 52
        icons.draw(QPainter(self), self.icon, QRectF(self.width() / 2 - 18, y, 36, 36), color("ink2"))


class _TopBar(QFrame):
    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), color("wall"))


class _ReviewBar(QFrame):
    """One line that leads through the doubtful books, and says when there are none left."""

    go = Signal()
    finished = Signal()
    dismissed = Signal()

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(S4 + 40, 0, S4 + 6, 0)
        row.setSpacing(S3)
        self.setFixedHeight(44)
        self.text = Elided(role="warn_ink", weight=600)
        self.why = Elided(role="warn_ink")
        self.button = Button(small=True)
        self.button.clicked.connect(self._pressed)
        self.close_button = Button(icon="close", kind="ghost", tip=tr("Dismiss"), small=True)
        self.close_button.clicked.connect(self.dismissed)
        row.addWidget(self.text)
        row.addWidget(self.why, 1)
        row.addWidget(self.button)
        row.addWidget(self.close_button)
        self.left = 0

    def set(self, doubtful: int, reviewing: bool) -> None:
        self.left = doubtful
        if not doubtful:
            text, why, button = tr("Nothing left to review"), tr("Every book has an author you can rely on."), \
                tr("Show all books")
        elif reviewing:
            text = tr("1 book left to review") if doubtful == 1 else tr("{n} books left to review", n=num(doubtful))
            why, button = tr("Correct the author or confirm it, and go on."), tr("Next doubtful book")
        else:
            text = tr("1 book needs a look") if doubtful == 1 else tr("{n} books need a look", n=num(doubtful))
            why = tr("The author is doubtful or missing.")
            button = tr("Review it") if doubtful == 1 else tr("Review them")
        self.text.setText(text)
        self.text.setFixedWidth(self.text.sizeHint().width())
        self.why.setText(why)
        self.button.setText(button)
        self.button.setToolTip(button)
        if doubtful:
            self.button.with_shortcut("F8")
        self.button.updateGeometry()
        self.close_button.setVisible(not reviewing)
        self.update()

    def _pressed(self) -> None:
        (self.go if self.left else self.finished).emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("warn_bg"))
        p.drawRoundedRect(QRectF(S4, 0, self.width() - 2 * S4, self.height() - 4), 8, 8)
        icons.draw(p, "bookmark" if self.left else "check", QRectF(S4 + 13, (self.height() - 4) / 2 - 9, 18, 18),
                   color("warn_ink"))


class _DiskBar(QFrame):
    """Says that the disk is not connected, that new books are being read, or that covers are being saved."""

    def __init__(self, keeper: Keeper, updater: Updater):
        super().__init__()
        self.keeper, self.updater = keeper, updater
        self.part = 0.0  # how much is done
        row = QHBoxLayout(self)
        row.setContentsMargins(S4 + 40, 0, S4 + 6, 6)
        row.setSpacing(S3)
        self.setFixedHeight(42)
        self.text = Elided(weight=600)
        self.why = Elided(role="ink2")
        self.close_button = Button(icon="close", kind="ghost", tip=tr("Dismiss"), small=True)
        self.close_button.clicked.connect(self._dismiss)
        row.addWidget(self.text)
        row.addWidget(self.why, 1)
        row.addWidget(self.close_button)
        self.dismissed = False
        keeper.changed.connect(self.refresh)
        keeper.progress.connect(self.refresh)
        updater.changed.connect(self.refresh)

    def refresh(self) -> None:
        k, u = self.keeper, self.updater
        done, total = (u.done, u.total) if u.reading else (k.done, k.total)
        self.part = done / total if k.connected and total else 0
        self.close_button.setVisible(k.connected)
        if not k.connected:
            self.dismissed = False
            text = tr("The disk is not connected")
            why = tr("This is your saved library: look, search and correct. Connect the disk to open or copy books.")
        elif u.reading:
            text = tr("Reading what is new: {n} of {total}", n=num(u.done), total=num(u.total))
            why = tr("The books will appear when it ends. You can go on using the app.")
        else:
            text = tr("Saving covers: {n} of {total}", n=num(k.done), total=num(k.total))
            why = tr("When it ends you can see this library without its disk. You can go on using the app.")
        self.text.setText(text)
        self.text.setFixedWidth(self.text.sizeHint().width())
        self.why.setText(why)
        self.why.setToolTip(why)
        self.setVisible(not k.connected or (k.saving or u.reading) and not self.dismissed)
        self.update()

    def _dismiss(self) -> None:
        self.dismissed = True
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("sunk"))
        r = QRectF(S4, 0, self.width() - 2 * S4, self.height() - 6)
        p.drawRoundedRect(r, 8, 8)
        icons.draw(p, "disk", QRectF(S4 + 13, r.center().y() - 9, 18, 18), color("ink2"))
        if self.part:
            p.setBrush(color("accent"))
            p.drawRoundedRect(QRectF(r.left() + 8, r.bottom() - 3, (r.width() - 16) * self.part, 3), 1.5, 1.5)


class LibraryPage(QWidget):
    message = Signal(str)
    another_folder = Signal()
    update_wanted = Signal()

    def __init__(self, session: Session, store: CoverStore, keeper: Keeper, updater: Updater):
        super().__init__()
        self.session, self.store = session, store
        self.search_text = ""
        self.sort = settings.get("sort") if settings.get("sort") in SORTS else "author"
        self.descending = False
        self._duplicates_task = None

        self.model = BookModel(self)
        zoom = min(ZOOM, key=lambda z: abs(z - settings.get("cover_size")))
        self.shelves = ShelfView(store, zoom)
        self.table = BookTable(store)
        for view in (self.shelves, self.table):
            view.setModel(self.model)
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, v=view: self._context_menu(v, pos))
            view.doubleClicked.connect(self._open_first_file)
            view.installEventFilter(self)
            view.viewport().installEventFilter(self)
        self.table.setSelectionModel(self.shelves.selectionModel())
        self.shelves.selectionModel().selectionChanged.connect(self._selection_changed)
        self.shelves.zoomed.connect(self.zoom)
        self.table.sorted_by.connect(self._header_sort)
        self.table.include_toggled.connect(self._toggle_include)
        store.ready.connect(self._cover_ready)

        self.sidebar = Sidebar(session)
        self.sidebar.picked.connect(self.filter)
        self.sidebar.duplicates_wanted.connect(self.find_duplicates)
        self.panel = DetailPanel(session, store)
        self.panel.editor.problem.connect(self.message)
        self._since_click = QElapsedTimer()
        self._pressed = False
        self._settle = QTimer(self, singleShot=True)
        self._settle.timeout.connect(self._selection_settled)

        self.title = Elided(px=26, serif=True)
        self.count = label("", "muted")
        self.sidebar_button = Button(icon="sidebar", kind="toggle", tip=tr("Filters"), checkable=True)
        self.sidebar_button.with_shortcut("F9")
        self.sidebar_button.clicked.connect(self._toggle_sidebar)
        self.update_button = Button(icon="refresh", kind="ghost", tip=tr("Update the library"))
        self.update_button.with_shortcut("F5")
        self.update_button.clicked.connect(self.update_wanted)
        updater.changed.connect(lambda: self.update_button.setEnabled(updater.task is None))
        self.panel_button = Button(icon="panel", kind="toggle", tip=tr("Book details"), checkable=True)
        self.panel_button.with_shortcut("Ctrl+I")
        self.panel_button.clicked.connect(self._toggle_panel)
        self.sorter = Combo()
        self.sorter.setAccessibleName(tr("Sort by"))
        self.sorter.setToolTip(tr("Sort by"))
        for key, text in (("author", tr("Author")), ("title", tr("Title")), ("series", tr("Series")),
                          ("genre", tr("Genre")), ("language", tr("Language")), ("year", tr("Year")),
                          ("size", tr("Largest first")), ("review", tr("Doubtful first"))):
            self.sorter.addItem(text, key)
        self.sorter.setCurrentIndex(self.sorter.findData(self.sort))
        self.sorter.activated.connect(lambda _: self._set_sort(self.sorter.currentData(), False))
        self.view_choice = Segmented([("grid", tr("Shelves"), "grid"), ("table", tr("Table"), "table")],
                                     settings.get("view"), icon_only=True)
        self.view_choice.chosen.connect(self.set_view)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, len(ZOOM) - 1)
        self.slider.setValue(ZOOM.index(zoom))
        self.slider.setPageStep(1)
        self.slider.setFixedWidth(84)
        self.slider.setAccessibleName(tr("Cover size"))
        self.slider.setToolTip(tr("Cover size"))
        self.slider.valueChanged.connect(self._zoom_to)

        bar = _TopBar()
        row = QHBoxLayout(bar)
        row.setContentsMargins(S4, S3, S4, S3)
        row.setSpacing(S2)
        row.addWidget(self.sidebar_button)
        names = QHBoxLayout()
        names.setSpacing(S3)
        names.addWidget(self.title, 0)
        names.addWidget(self.count, 0, Qt.AlignmentFlag.AlignVCenter)
        names.addStretch(1)
        row.addLayout(names, 1)
        for w in (self.update_button, self.slider, self.sorter, self.view_choice, self.panel_button):
            row.addWidget(w)

        self.busy = QWidget()
        busy = QHBoxLayout(self.busy)
        busy.setContentsMargins(S4 + 8, 0, S4, S3)
        busy.setSpacing(S3)
        self.busy_text = label(tr("Comparing files…"), "muted")
        self.busy_bar = QProgressBar()
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedHeight(6)
        stop = Button(tr("Cancel"), small=True)
        stop.clicked.connect(self.cancel_duplicates)
        busy.addWidget(self.busy_text)
        busy.addWidget(self.busy_bar, 1)
        busy.addWidget(stop)
        self.busy.hide()

        self.disk_bar = _DiskBar(keeper, updater)
        keeper.changed.connect(self._disk_changed)
        self.review_bar = _ReviewBar()
        self.review_bar.go.connect(self.next_doubtful)
        self.review_bar.finished.connect(self.clear_filters)
        self.review_bar.dismissed.connect(self._dismiss_review)
        self.dismissed_for = None  # the folder whose reminder was closed

        self.empty = _Empty()
        self.empty.clear.connect(lambda: self.clear_filters() if self.session.books else self.another_folder.emit())
        self.stack = QStackedWidget()
        for w in (self.shelves, self.table, self.empty):
            self.stack.addWidget(w)
        middle = QVBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(0)
        middle.addWidget(bar)
        middle.addWidget(self.busy)
        middle.addWidget(self.disk_bar)
        middle.addWidget(self.review_bar)
        middle.addWidget(self.stack, 1)
        self.disk_bar.hide()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addLayout(middle, 1)
        row.addWidget(self.panel)

        self.disk_bar.refresh()  # not before it is inside the page, or it would show up as a window
        self.view = settings.get("view")
        self._narrow = None
        self._facets = QTimer(self, singleShot=True, interval=120)
        self._facets.timeout.connect(self._refresh_counts)
        session.changed.connect(self._books_changed)
        session.duplicates_changed.connect(self.sidebar.refresh)

    # --- what is shown

    def filter(self, kind: str, value: str = "") -> None:
        self.sidebar.set_active(kind, value)
        self.reload(keep=False)

    def search(self, text: str) -> None:
        self.search_text = text
        self.reload()

    def clear_filters(self) -> None:
        self.message.emit("clear-search")
        self.search_text = ""
        self.filter("all")

    def reload(self, keep: bool = True) -> None:
        """Work out again which books are shown, keeping the selection and the place."""
        chosen = {b.uid for b in self.selected()} if keep else set()
        current = self.shelves.currentIndex()
        current = self.model.rows[current.row()].uid if keep and current.isValid() else None
        kind, value = self.sidebar.active
        books = self.session.matches(kind, value, self.search_text)
        self.shelves.set_group(GROUPS.get(self.sort))
        scroll = [v.verticalScrollBar().value() for v in (self.shelves, self.table)]
        selection = self.shelves.selectionModel()
        selection.blockSignals(True)
        self.model.set_books(books, self.sort, self.descending)
        self.shelves.updateGeometries()
        select_rows(self.shelves, [r for r in map(self.model.row_of, chosen) if r >= 0])
        if current is not None and self.model.row_of(current) >= 0:
            selection.setCurrentIndex(self.model.index(self.model.row_of(current), 0),
                                      QItemSelectionModel.SelectionFlag.NoUpdate)
        self.shelves.set_anchor(self.shelves.currentIndex().row())
        selection.blockSignals(False)
        for v, at in zip((self.shelves, self.table), scroll, strict=True):
            v.verticalScrollBar().setValue(at if keep else 0)
        self._selection_changed()
        self.table.horizontalHeader().set_sorting(self.sort, self.descending)
        self._titles(len(books))
        self._place_review_bar()
        self._show_view()

    def updated(self) -> None:
        """The folder has changed."""
        self.sidebar.refresh()
        if self.sidebar.active[0] == "duplicates":  # they have to be looked for again
            self.filter("all")
        else:
            self.reload()

    def typing(self) -> bool:
        """Whether the user is writing in the panel of the book."""
        focus = QApplication.focusWidget()
        return isinstance(focus, (QLineEdit, QPlainTextEdit, QTextEdit)) and self.panel.isAncestorOf(focus)

    def _refresh_counts(self) -> None:
        self.sidebar.refresh()
        self._place_review_bar()

    def _place_review_bar(self) -> None:
        doubtful, reviewing = sum(b.needs_review for b in self.session.books), self.sidebar.active[0] == "review"
        self.review_bar.set(doubtful, reviewing)
        self.review_bar.setVisible(bool(self.model.rows) if reviewing
                                   else doubtful > 0 and self.dismissed_for != self.session.root)

    def _dismiss_review(self) -> None:
        self.dismissed_for = self.session.root
        self._place_review_bar()

    def next_doubtful(self) -> None:
        """Go to the next book whose author needs a look, ready to type it."""
        self.panel.editor.commit_pending()
        rows, at = self.model.rows, self.shelves.currentIndex().row() if self.selected() else -1
        found = next((b for b in [*rows[at + 1:], *rows[:at + 1]] if b.needs_review), None)
        if found is None:
            if not any(b.needs_review for b in self.session.books):
                self.message.emit(tr("Nothing left to review"))
                return
            self.message.emit("clear-search")  # they are out of sight: show them
            self.search_text = ""
            self.filter("review")
            found = self.model.rows[0]
        elif at < 0:
            self.filter("review")
        self.select_uids([found.uid])
        self.show_panel(True)
        self.panel.edit_field("author")

    def confirm_selected(self) -> None:
        self.panel.editor.commit_pending()
        if not self.session.confirm_authors(self.selected()) and self.selected():
            self.message.emit(tr("There is no author to confirm: type it first."))

    def leave_editor(self) -> None:
        """Escape in the panel: first what is being typed is given up, then the books get the keyboard back."""
        if not self.panel.editor.give_up():
            self.active_view().setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _titles(self, n: int) -> None:
        kind, value = self.sidebar.active
        name = {
            "all": tr("All books"), "review": tr("Needs review"), "noauthor": tr("No author"),
            "duplicates": tr("Duplicates"), "excluded": tr("Left out of the copy"), "genre": tr(value) if value else "",
            "language": language_name(value) if value else "",
        }.get(kind, value)
        self.title.setText(name)
        self.count.setText(tr("1 book") if n == 1 else tr("{n} books", n=num(n)))
        self.empty.button.setText(tr("Show all books"))
        if self.search_text:
            self.empty.set("search", tr("No books match “{text}”", text=self.search_text),
                           tr("The search looks at titles, authors, series, genres, ISBN and file names."))
        elif kind == "review":
            self.empty.set("check", tr("Nothing left to review"), tr("Every book has an author you can rely on."))
        elif kind == "duplicates":
            self.empty.set("check", tr("No duplicates"), tr("No two files are identical."))
        elif not self.session.books:
            if self.session.result and self.session.result.errors:
                self.empty.set("alert", tr("This folder could not be read"),
                               tr("Check that you have permission to open it, or choose another one."))
            else:
                self.empty.set("books", tr("There are no books in this folder"),
                               tr("EPUB, PDF, MOBI, AZW3, FB2, comics and documents are recognised, also in "
                                  "subfolders."))
            self.empty.button.setText(tr("Choose another folder"))
        else:
            self.empty.set("books", tr("Nothing here"), tr("No book matches this filter now."))

    def _show_view(self) -> None:
        self.stack.setCurrentWidget(
            self.empty if not self.model.rows else self.shelves if self.view == "grid" else self.table)
        self._fit_bar()

    def _fit_bar(self) -> None:
        """The name of what is shown comes first: the rest makes room for it."""
        room = self.width() - (0 if self.sidebar.isHidden() else self.sidebar.width()) \
            - (0 if self.panel.isHidden() else self.panel.width())
        self.slider.setVisible(self.view == "grid" and room >= 800)
        self.count.setVisible(room >= 610)
        self.sorter.prefix = f"{tr('Sort:')} " if room >= 720 else ""
        self.sorter.setMaximumWidth(400 if room >= 660 else 130)
        self.sorter.updateGeometry()

    def set_view(self, view: str) -> None:
        self.view = view
        settings.put("view", view)
        self.view_choice.set_current(view)
        self._show_view()
        current = self.shelves.currentIndex()
        if current.isValid():
            self.active_view().scrollTo(current)

    def active_view(self) -> QAbstractItemView:
        return self.shelves if self.view == "grid" else self.table

    def _header_sort(self, key: str) -> None:
        self._set_sort(key, not self.descending if key == self.sort else False)

    def _set_sort(self, key: str, descending: bool) -> None:
        self.sort, self.descending = key, descending
        settings.put("sort", key)
        self.sorter.setCurrentIndex(self.sorter.findData(key))
        self.reload()
        if self.shelves.currentIndex().isValid():
            self.active_view().scrollTo(self.shelves.currentIndex())

    def zoom(self, step: int) -> None:
        self.slider.setValue(self.slider.value() + step)

    def _zoom_to(self, at: int) -> None:
        self.shelves.set_cover_height(ZOOM[at])
        settings.put("cover_size", ZOOM[at])

    # --- selection

    def selected(self) -> list[Book]:
        return selected_books(self.shelves)

    def select_uids(self, uids: list[str]) -> None:
        rows = [r for r in map(self.model.row_of, uids) if r >= 0]
        select_rows(self.shelves, rows)
        if rows:
            index = self.model.index(rows[0], 0)
            self.shelves.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.shelves.set_anchor(rows[0])
            self.active_view().scrollTo(index)

    def _selection_changed(self, *_) -> None:
        books = self.selected()
        self.panel.editor.commit_pending()
        if books or settings.get("details") == "open":  # a panel about to leave keeps its last face
            self.panel.show_books(books)
        else:
            self.panel.editor.books = []
        # The panel coming or going moves the books. After a click that waits until it cannot be a double click,
        # or its second half would land on another book.
        left = QApplication.doubleClickInterval() + 30 - self._since_click.elapsed() if self._since_click.isValid() \
            else 0
        if left > 0 and self.panel.isHidden() == self._panel_wanted():
            self._settle.start(left)
        else:
            self._selection_settled()
        for v in (self.shelves, self.table):
            v.viewport().update()

    def _panel_wanted(self) -> bool:
        mode = settings.get("details")
        return mode == "open" or mode != "closed" and bool(self.selected())

    def _selection_settled(self) -> None:
        self._settle.stop()
        if self._pressed and QApplication.mouseButtons():
            self._settle.start(100)  # still dragging over the books
        elif self._panel_wanted() == self.panel.isHidden():
            self._place_panels()
            self._fit_bar()

    def _books_changed(self, books: list[Book]) -> None:
        # A corrected book stays where it is until the filter or the order changes, unless it was removed by undo.
        for b in books[:300]:
            self.model.repaint_book(b.uid)
        if len(books) > 300:
            self.shelves.viewport().update()
            self.table.viewport().update()
        self.panel.show_books(self.panel.editor.books)
        self._facets.start()

    def _disk_changed(self) -> None:
        for v in (self.shelves, self.table):
            v.viewport().update()
        self.panel.update_cover()

    def _cover_ready(self, uid: str) -> None:
        row = self.model.row_of(uid)
        if row >= 0:
            view = self.active_view()
            view.viewport().update(view.visualRect(self.model.index(row, 0)).adjusted(-16, 0, 16, 0))

    # --- actions on books

    def _toggle_include(self, book: Book) -> None:
        books = self.selected()
        self.session.include(books if book in books else [book], not book.selected)

    def toggle_include_selected(self) -> None:
        books = self.selected()
        if books:
            self.session.include(books, any(not b.selected for b in books))

    def _open_first_file(self, index) -> None:
        book = self.model.rows[index.row()]
        if book.files and self.session.ready(path := self.session.file(book)):
            open_path(path)

    def _context_menu(self, view, pos) -> None:
        books = self.selected()
        if not books or pos is not None and not view.indexAt(pos).isValid():
            return
        if pos is None:  # asked with the keyboard: over the current book
            pos = view.visualRect(view.currentIndex()).center()
        menu = QMenu(self)
        menu.addAction(tr("Edit") if len(books) == 1 else tr("Edit {n} books", n=num(len(books))),
                       QKeySequence(Qt.Key.Key_Return), self.edit_selected)
        if any(b.author and b.author_confidence.value != "manual" for b in books):
            text = tr("Confirm author") if len(books) == 1 else tr("Confirm these authors")
            menu.addAction(text, QKeySequence("F7"), self.confirm_selected)
        out = any(not b.selected for b in books)
        menu.addAction(tr("Include in the copy") if out else tr("Leave out of the copy"),
                       QKeySequence(Qt.Key.Key_Space), self.toggle_include_selected)
        if len(books) == 1:
            menu.addAction(tr("Look up online"), self.look_up_selected)
        menu.addSeparator()
        if len(books) == 1 and books[0].files:
            path = self.session.file(books[0])
            menu.addAction(tr("Open this file"), lambda: self.session.ready(path) and open_path(path))
            menu.addAction(tr("Show in folder"), lambda: self.session.ready(path) and show_in_folder(path))
            menu.addSeparator()
            if books[0].author:
                menu.addAction(tr("All books by this author"), lambda: self.filter("author", books[0].author))
            if books[0].series:
                menu.addAction(tr("All books in this series"), lambda: self.filter("series", books[0].series))
        menu.exec(view.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def edit_selected(self) -> None:
        self.show_panel(True)
        self.panel.edit_field("title" if len(self.selected()) == 1 else "author")

    def look_up_selected(self) -> None:
        self.show_panel(True)
        self.panel.look_up()

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self._pressed = True
            self._since_click.start()
        elif e.type() == QEvent.Type.MouseButtonRelease:
            self._pressed = False
        elif e.type() == QEvent.Type.ContextMenu and e.reason() == QContextMenuEvent.Reason.Keyboard:
            self._context_menu(self.active_view(), None)
            return True
        elif e.type() == QEvent.Type.KeyPress and self.selected():
            self._since_click.invalidate()
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.edit_selected()
                return True
            if e.key() == Qt.Key.Key_Space:
                self.toggle_include_selected()
                return True
        return False

    # --- duplicates

    def find_duplicates(self) -> None:
        if self._duplicates_task or not self.session.books or not self.session.ready():
            return
        self.busy_bar.setRange(0, 0)
        self.busy.show()
        self._duplicates_task = self.session.find_duplicates(
            self._duplicates_done, self._duplicates_failed, self._duplicates_over, self._duplicates_progress)

    def cancel_duplicates(self) -> None:
        if self._duplicates_task:
            self._duplicates_task.cancel()

    def _duplicates_progress(self, value) -> None:
        done, total = value
        self.busy_bar.setRange(0, 1000)
        self.busy_bar.setValue(int(1000 * done / total) if total else 0)

    def _duplicates_over(self) -> None:
        self._duplicates_task = None
        self.busy.hide()

    def _duplicates_done(self, groups) -> None:
        self._duplicates_over()
        self.session.set_duplicates(groups)
        self.filter("duplicates")

    def _duplicates_failed(self, error) -> None:
        self._duplicates_over()
        self.message.emit(tr("The files could not be compared: {reason}", reason=str(error)))

    # --- side panels

    def _toggle_sidebar(self) -> None:
        self.show_sidebar(self.sidebar.isHidden())

    def show_sidebar(self, on: bool) -> None:
        self.sidebar.setVisible(on)
        if on and self._narrow and not self.panel.isHidden():  # there is room for one
            self.panel.hide()
            self.panel_button.setChecked(False)
        self._fit_bar()
        self.sidebar_button.setChecked(on)
        if not self._narrow:
            settings.put("sidebar", on)

    def _toggle_panel(self) -> None:
        self.show_panel(self.panel.isHidden())

    def show_panel(self, on: bool) -> None:
        """What the user asks for is kept: closed it stays closed; opened with no book selected, it stays open."""
        if on:
            settings.put("details", "auto" if self.selected() and settings.get("details") != "open" else "open")
        else:
            settings.put("details", "closed")
        self.panel.show_books(self.selected())
        self._place_panels()
        self._fit_bar()

    def _place_panels(self) -> None:
        wanted, focus = self._panel_wanted(), QApplication.focusWidget()
        if not wanted and focus and self.panel.isAncestorOf(focus):
            self.active_view().setFocus()  # otherwise it jumps to any button
        self.panel.setVisible(wanted)
        if self._narrow:
            if not self.panel.isHidden():
                self.sidebar.hide()
        else:
            self.sidebar.setVisible(settings.get("sidebar"))
        self.sidebar_button.setChecked(not self.sidebar.isHidden())
        self.panel_button.setChecked(not self.panel.isHidden())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < NARROW
        if narrow != self._narrow:
            self._narrow = narrow
            if narrow:
                self.sidebar.hide()
            self._place_panels()
        self._fit_bar()

    # --- state kept when the window is rebuilt

    def state(self) -> dict:
        return {
            "active": self.sidebar.active, "closed": self.sidebar.closed, "full": self.sidebar.full,
            "selected": [b.uid for b in self.selected()], "descending": self.descending, "search": self.search_text,
            "dismissed": self.dismissed_for,
            "scroll": self.active_view().verticalScrollBar().value(),
        }

    def restore(self, s: dict) -> None:
        self.sidebar.closed, self.sidebar.full = s["closed"], s["full"]
        self.descending, self.search_text, self.dismissed_for = s["descending"], s["search"], s["dismissed"]
        self.filter(*s["active"])
        self.select_uids(s["selected"])
        QTimer.singleShot(0, self, lambda: self.active_view().verticalScrollBar().setValue(s["scroll"]))
