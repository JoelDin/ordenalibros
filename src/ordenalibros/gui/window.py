"""The main window: header, pages, and what connects them."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ordenalibros import core
from ordenalibros.core import ScanResult
from ordenalibros.i18n import set_language, tr

from . import icons, settings
from .covers import CoverStore
from .detail import Field, human_size, open_path
from .dialogs import SHORTCUTS, AboutDialog, Emblem, ListDialog, SettingsDialog, ShortcutsDialog, app_pixmap
from .keeper import Keeper
from .library import LibraryPage
from .organise import OrganisePage
from .session import Session, earlier_copy, num, reason
from .stats import StatsPage
from .tasks import TaskPool
from .theme import S1, S2, S4, color, theme
from .updater import Updater
from .welcome import ScanPage, WelcomePage
from .widgets import Button, Elided, Tab, Toast, ask, fade_in


def _plain(error: str) -> str:
    """The folder first and the reason after it, without the codes of the system."""
    m = re.fullmatch(r"\[(?:Errno|WinError) \d+\] (.+?): '(.+)'", error)
    return f"{m[2]}\n    {tr(m[1])}" if m else tr(error)


class _Header(QFrame):
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), color("surface"))
        p.fillRect(0, self.height() - 1, self.width(), 1, color("line"))


class _Home(QAbstractButton):
    """The emblem of the app, which leads to the first page."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tr("My libraries"))
        self.setToolTip(tr("My libraries"))

    def paintEvent(self, _):
        p = QPainter(self)
        Emblem.renderer().render(p, QRectF(self.rect()))
        if self.hasFocus():
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)


class _Search(Field):
    def __init__(self):
        super().__init__()
        self.setPlaceholderText(tr("Search title, author, series…"))
        self.setAccessibleName(tr("Search"))
        self.setClearButtonEnabled(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(130)
        self.setMaximumWidth(420)
        self.setTextMargins(24, 0, 0, 0)

    def paintEvent(self, e):
        super().paintEvent(e)
        icons.draw(QPainter(self), "search", QRectF(10, (self.height() - 17) / 2, 17, 17), color("ink2"))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OrdenaLibros")
        self.setMinimumSize(900, 600)
        self.setAcceptDrops(True)
        self.pool = TaskPool()
        self.store = CoverStore(self)
        self.session = Session(self.pool, self)
        self.keeper = Keeper(self.pool, self.store, self)
        self.updater = Updater(self.pool, self.session, self)
        self.updater.free = self._list_may_change
        self.updater.updated.connect(self._updated)
        self.updater.up_to_date.connect(lambda: self.toast.say(tr("The library is up to date.")))
        self.updater.suspicious.connect(self._many_gone)
        self.updater.unplugged.connect(self._needs_disk)
        self.updater.failed.connect(lambda error: self.toast.say(
            tr("The library could not be updated: {reason}", reason=reason(error)), ms=12000))
        self.keeper.back.connect(self.updater.check)
        self.keeper.busy = lambda: (self.organise.task is not None or self.library._duplicates_task is not None
                                    or self.updater.task is not None)
        self.keeper.finished.connect(self._library_kept)
        self.session.unavailable.connect(self._needs_disk)
        self.session.undo.indexChanged.connect(self._undo_changed)
        self.session.save_failed.connect(lambda text: self.toast.say(text, ms=12000))
        self.session.changed.connect(lambda _: self._stats_are_old())
        self.scan_task = None
        self.export_task = None
        self.clean_exit = True
        self._closing = False
        self._old_stats = True
        self._shortcuts = []
        self._make_shortcuts()
        self._build()
        self.show_page(self.welcome)
        theme.changed.connect(self._repaint)
        shape = settings.raw("geometry")
        if not (isinstance(shape, QByteArray) and self.restoreGeometry(shape)):
            self.resize(1320, 840)

    # --- building

    def _build(self) -> None:
        self.welcome = WelcomePage()
        self.welcome.choose.connect(self.choose_folder)
        self.welcome.open_folder.connect(lambda p: self.open_folder(Path(p)))
        self.scanning = ScanPage()
        self.scanning.cancel.connect(self.cancel_scan)
        self.library = LibraryPage(self.session, self.store, self.keeper, self.updater)
        self.library.update_wanted.connect(self.update_library)
        self.library.message.connect(self._library_says)
        self.library.another_folder.connect(self.choose_folder)
        self.statistics = QWidget()  # replaced by the real page the first time it is shown
        self.organise = OrganisePage(self.session)
        self.organise.back.connect(lambda: self.show_page(self.library))
        self.organise.planning.review.connect(self.next_doubtful)
        self.organise.planning.leave_out.connect(self.leave_doubtful_out)
        self.organise.busy.connect(lambda _: self._refresh_header())
        self.pages = QStackedWidget()
        for w in (self.welcome, self.scanning, self.library, self.statistics, self.organise):
            self.pages.addWidget(w)
        root = QWidget()
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._make_header())
        col.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

    def _make_header(self) -> QWidget:
        bar = _Header()
        bar.setFixedHeight(60)
        row = QHBoxLayout(bar)
        row.setContentsMargins(S4, 0, S4, 0)
        row.setSpacing(S2)
        self.home = _Home()
        self.home.clicked.connect(self.show_libraries)
        row.addWidget(self.home)
        self.brand = Elided("OrdenaLibros", px=19, serif=True)
        self.brand.setFixedWidth(self.brand.sizeHint().width() + 4)
        row.addWidget(self.brand)
        row.addSpacing(S2)
        self.tab_library, self.tab_stats = Tab(tr("Library")), Tab(tr("Statistics"))
        self.tab_library.clicked.connect(lambda: self.show_page(self.library))
        self.tab_stats.clicked.connect(lambda: self.show_page(self.statistics))
        row.addWidget(self.tab_library)
        row.addWidget(self.tab_stats)
        row.addStretch(1)
        self.search = _Search()
        self._search_timer = QTimer(self.search, singleShot=True, interval=130)
        self._search_timer.timeout.connect(self._search_now)
        self.search.textChanged.connect(lambda _: self._search_timer.start())
        self.search.returnPressed.connect(
            lambda: self.library.active_view().setFocus(Qt.FocusReason.ShortcutFocusReason))
        row.addWidget(self.search, 100)
        row.addStretch(1)
        self.undo_button = Button(icon="undo", kind="ghost", tip=tr("Undo"))
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = Button(icon="redo", kind="ghost", tip=tr("Redo"))
        self.redo_button.clicked.connect(self.redo)
        self.export_button = Button(icon="export", kind="ghost", tip=tr("Export the list"))
        self.export_button.with_shortcut(SHORTCUTS["export"])
        self.export_button.clicked.connect(self.export_menu)
        self.more_button = Button(icon="more", kind="ghost", tip=tr("More"))
        self.more_button.clicked.connect(self.more_menu)
        self.copy_button = Button(tr("Sorted copy"), "books", "primary", tip=tr("Make a sorted copy"))
        self.copy_button.with_shortcut(SHORTCUTS["copy"])
        self.copy_button.clicked.connect(self.organise_copy)
        for w in (self.undo_button, self.redo_button, self.export_button, self.more_button):
            row.addWidget(w)
        row.addSpacing(S1)
        row.addWidget(self.copy_button)
        return bar

    def _make_shortcuts(self) -> None:
        for name, slot in (
            ("open", self.choose_folder), ("update", self.update_library), ("search", self.focus_search),
            ("undo", self.undo), ("redo", self.redo), ("view", self._other_view),
            ("bigger", lambda: self.library.zoom(1)),
            ("smaller", lambda: self.library.zoom(-1)), ("sidebar", lambda: self.library.sidebar_button.click()),
            ("panel", lambda: self.library.panel_button.click()), ("next", self.next_doubtful),
            ("confirm", self.confirm_authors), ("copy", self.organise_copy),
            ("export", self.export_menu), ("settings", self.show_settings), ("help", self.show_shortcuts),
            ("quit", self.close),
        ):
            self._shortcut(SHORTCUTS[name], slot)
        for keys, slot in (("Ctrl+Y", self.redo), ("Ctrl+=", lambda: self.library.zoom(1)), ("Escape", self._escape)):
            self._shortcut(keys, slot)

    def _shortcut(self, keys: str, slot) -> None:
        s = QShortcut(QKeySequence(keys), self)
        s.activated.connect(slot)
        self._shortcuts.append(s)

    def _repaint(self) -> None:
        for w in self.findChildren(QWidget):
            w.update()

    # --- pages

    def show_page(self, page: QWidget) -> None:
        if page is self.statistics:
            page = self._fresh_stats()
        elif page is self.organise:
            self.organise.enter()
        elif page is self.welcome:
            self.welcome.refresh()
        moved = self.pages.currentWidget() is not page
        self.pages.setCurrentWidget(page)
        if moved and self.isVisible():
            fade_in(page)
        self._refresh_header()

    def _refresh_header(self) -> None:
        page = self.pages.currentWidget()
        ready = page not in (self.welcome, self.scanning)
        copying = self.organise.task is not None
        for w in (self.tab_library, self.tab_stats, self.undo_button, self.redo_button, self.export_button,
                  self.copy_button):
            w.setVisible(ready)
        self.search.setVisible(ready and page is self.library)
        for tab, target in ((self.tab_library, self.library), (self.tab_stats, self.statistics)):
            tab.setAutoExclusive(False)
            tab.setChecked(page is target)
            tab.setAutoExclusive(page is not self.organise)
            tab.setEnabled(not copying)
        self.copy_button.setEnabled(page is not self.organise and bool(self.session.books))
        self.export_button.setEnabled(bool(self.session.books) and self.export_task is None and not copying)
        self.toast.lift = 84 if page is self.organise else 20  # clear of the buttons at the foot
        self._undo_changed()
        self._fit_header()

    def _fit_header(self) -> None:
        self.brand.setVisible(self.width() >= 1080 or not self.tab_library.isVisibleTo(self))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_header()

    def _stats_are_old(self) -> None:
        self._old_stats = True

    def _fresh_stats(self) -> QWidget:
        if self._old_stats or not isinstance(self.statistics, StatsPage):
            page = StatsPage(self.session)
            page.picked.connect(self._show_filter)
            self.pages.insertWidget(self.pages.indexOf(self.statistics), page)
            self.pages.removeWidget(self.statistics)
            self.statistics.deleteLater()
            self.statistics = page
            self._old_stats = False
        return self.statistics

    def _show_filter(self, kind: str, value: str) -> None:
        self._library_says("clear-search")
        self.library.search_text = ""
        self.library.filter(kind, value)
        self.show_page(self.library)

    def _library_says(self, text: str) -> None:
        if text == "clear-search":
            self._search_timer.stop()
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        else:
            self.toast.say(text)

    # --- opening a folder

    def busy(self) -> bool:
        return self.scan_task is not None or self.organise.task is not None

    def choose_folder(self) -> None:
        if self.busy():
            return
        start = str(self.session.root or (settings.recent() or [str(Path.home())])[0])
        folder = QFileDialog.getExistingDirectory(self, tr("Choose your books folder"), start)
        if folder:
            self.open_folder(Path(folder))

    def show_libraries(self) -> None:
        if not self.busy():
            self.library.panel.editor.commit_pending()
            self.show_page(self.welcome)

    def open_folder(self, root: Path, everything: bool = False) -> None:
        """Open a library: the saved one if there is, unless everything has to be read again."""
        if self.busy():
            return
        here = core.offline.available(root)
        if core.offline.saved(root) and not (everything and here):
            if here:
                root = root.resolve()
            self._open(root, lambda task: core.offline.load(root) or (self._read(root, task) if here else None))
            return
        if not root.is_dir():
            self.toast.say(tr("“{name}” is not available. If it is on another disk, connect it and try again.",
                              name=root.name or str(root)), ms=9000)
            return
        root = root.resolve()
        self._open(root, lambda task: self._read(root, task))

    @staticmethod
    def _read(root: Path, task) -> ScanResult:
        return core.analyze(root, earlier_copy(root), lambda *a: task.report(a), task.cancelled,
                            settings.get("keep_library"))

    def _open(self, root: Path, work) -> None:
        self.library.panel.editor.detach()
        self.library.cancel_duplicates()
        if not self._saved_or_given_up():  # what was just typed must be there when the folder is read again
            return
        self.keeper.close()
        self.updater.stop()
        self.scanning.start(root)
        self.show_page(self.scanning)
        self.scan_task = self.pool.start(work, self._scanned, self._scan_failed, self._scan_stopped,
                                         self.scanning.progress)

    def _saved_or_given_up(self) -> bool:
        """Corrections that cannot be saved are only lost if the user says so."""
        why = self.session.flush()
        if why and not ask(self, tr("Your corrections are not saved"),
                           tr("They could not be written: {reason}. If you go on, what you corrected is lost.",
                              reason=why), tr("Go on without saving"), danger=True):
            return False
        if why:
            self.session.discard_unsaved()
        return True

    def rescan(self) -> None:
        """Read every book again."""
        if self.session.root:
            self.open_folder(self.session.root, everything=True)

    def update_library(self) -> None:
        """Look for changes in the folder and read only what is new."""
        if self.session.root and not self.busy() and self.pages.currentWidget() is not self.organise:
            self.toast.say(tr("Looking for changes…"), ms=600000, busy=True)
            self.updater.check(asked=True)

    def _list_may_change(self) -> bool:
        return not (self.busy() or self.export_task or self._closing or self.library._duplicates_task
                    or self.pages.currentWidget() is self.organise or self.library.typing()
                    or QApplication.activePopupWidget() or QApplication.activeModalWidget())

    def _updated(self, update, asked: bool) -> None:
        self.keeper.update(update, self.session.books)
        self.store.try_again(self.session.books)
        self._remember()
        self._old_stats = True
        self.library.updated()
        if self.pages.currentWidget() is self.statistics:
            self.show_page(self.statistics)
        elif self.pages.currentWidget() is self.welcome:
            self.welcome.refresh()
        self._refresh_header()
        new = update.added
        news = tr("1 new book") if new == 1 else tr("{n} new books", n=num(new))
        self.toast.say(tr("Library updated: {news}.", news=news) if new else tr("Library updated."))

    def _many_gone(self, n: int) -> None:
        self.toast.say(tr("None of the {n} files of this library is here. If this is the right disk, update it.",
                          n=num(n)),
                       tr("Update"), self.update_library, ms=30000)

    def _remember(self) -> None:
        """A few facts of the open library, for the first page."""
        books = self.session.books
        some = [b for b in books if b.author and not b.needs_review and len(b.title) < 50] or books
        some = {b.author: b for b in some[::max(1, len(some) // 40)]}  # one of each author
        settings.put_summary(self.session.root, {
            "books": len(books), "authors": len({b.author for b in books if b.author}),
            "titles": [[b.title, b.author] for b in list(some.values())[:6]]})

    def cancel_scan(self) -> None:
        if self.scan_task:
            self.scan_task.cancel()

    def _scanned(self, result: ScanResult | None) -> None:
        self.scan_task = None
        if self._closing:
            return
        if result is None:
            self._scan_stopped()
            self.toast.say(tr("The saved library cannot be used. Connect the disk to read it again."), ms=12000)
            return
        self.store.clear()
        self.keeper.open(result)
        self.session.open(result)
        self._old_stats = True
        settings.add_recent(self.session.root)
        self._remember()
        self.updater.open(look_now=result.from_memory and result.connected)
        self._library_says("clear-search")
        self.library.search_text = ""
        self.library.filter("all")
        self.setWindowTitle(f"{self.session.root.name} · OrdenaLibros")
        self.show_page(self.library)
        self.library.active_view().setFocus()
        if result.errors:
            text = tr("Some folders could not be read.")
            lines = [_plain(e) for e in result.errors]
            self.toast.say(text, tr("See which"), lambda: ListDialog(self, text, lines).exec(), ms=12000)
            return
        news = []
        n, copies = result.restored, result.skipped
        if n:
            news.append(tr("Your corrections to 1 book were applied again.") if n == 1
                        else tr("Your corrections to {n} books were applied again.", n=num(n)))
        if len(copies) == 1:
            news.append(tr("“{name}” was not read: it is a sorted copy made before.", name=copies[0].name))
        elif copies:
            news.append(tr("{n} sorted copies made before were not read.", n=num(len(copies))))
        if copies:
            title = tr("Folders that were not read")
            note = tr("They are sorted copies made before. Books you added to them by hand are not shown either: to "
                      "work on those, open that folder on its own.")
            self.toast.say(" ".join(news), tr("Details"),
                           lambda: ListDialog(self, title, [str(p) for p in copies], note).exec(), ms=12000)
        elif news:
            self.toast.say(news[0])

    def _scan_failed(self, error) -> None:
        self._scan_stopped()
        self.toast.say(tr("The folder could not be read: {reason}", reason=tr(str(error))), ms=12000)

    def _scan_stopped(self) -> None:
        self.scan_task = None
        if not self._closing:
            if self.session.result:
                self.keeper.open(self.session.result)  # the one that was open is still there
                self.updater.open(look_now=False)
            self.show_page(self.library if self.session.root else self.welcome)

    def _needs_disk(self) -> None:
        self.keeper.look()
        if core.offline.available(self.session.root):
            self.toast.say(tr("That file is no longer in the folder. The book stays in your library."), ms=9000)
            return
        self.toast.say(tr("“{name}” is not available. If it is on another disk, connect it and try again.",
                          name=self.session.root.name), ms=9000)

    def _library_kept(self) -> None:
        self.toast.say(tr("You can now see this library without its disk. It takes up {size} on this computer.",
                          size=human_size(core.offline.space_used())), ms=12000)

    def dragEnterEvent(self, e):
        if not self.busy() and self._dropped(e.mimeData()):
            e.acceptProposedAction()
            self.welcome.set_hot(True)

    def dragLeaveEvent(self, e):
        self.welcome.set_hot(False)

    def dropEvent(self, e):
        self.welcome.set_hot(False)
        folder = self._dropped(e.mimeData())
        if folder:
            e.acceptProposedAction()
            # Let the file manager finish its side of the drop before anything slow begins.
            QTimer.singleShot(0, self, lambda: self.open_folder(folder))

    @staticmethod
    def _dropped(mime) -> Path | None:
        for url in mime.urls():
            path = Path(url.toLocalFile()) if url.isLocalFile() else None
            if path and path.is_dir():
                return path
        return None

    # --- actions

    def focus_search(self) -> None:
        if self.session.root and not self.busy():
            self.show_page(self.library)
            self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.search.selectAll()

    def _search_now(self) -> None:
        self.library.search(self.search.text())

    def next_doubtful(self) -> None:
        if self.session.books and not self.busy():
            self.show_page(self.library)
            self.library.next_doubtful()

    def confirm_authors(self) -> None:
        if self._can_edit():
            self.library.confirm_selected()

    def leave_doubtful_out(self) -> None:
        """Doubtful books are not copied, wherever it is asked from."""
        books = [b for b in self.session.books if b.selected and b.needs_review]
        self.session.include(books, False)
        self.organise.enter_again()
        n = len(books)
        self.toast.say(tr("1 doubtful book is left out of the copy.") if n == 1
                       else tr("{n} doubtful books are left out of the copy.", n=num(n)), tr("Undo"), self._take_back)

    def _take_back(self) -> None:
        if not self.busy():
            self.session.undo.undo()
            self.organise.enter_again()

    def _escape(self) -> None:
        focus = QApplication.focusWidget()
        if focus and self._can_edit() and self.library.panel.isAncestorOf(focus):
            self.library.leave_editor()
        elif self.toast.isVisible():
            self.toast.hide()
        elif self.search.text():
            self.search.clear()
        elif self.search.hasFocus():
            self.library.active_view().setFocus(Qt.FocusReason.ShortcutFocusReason)
        elif self.pages.currentWidget() is self.library:
            self.library.shelves.clearSelection()
        elif self.pages.currentWidget() is self.organise and not self.busy():
            self.show_page(self.library)

    def _other_view(self) -> None:
        if self.pages.currentWidget() is self.library:
            self.library.set_view("table" if self.library.view == "grid" else "grid")

    def undo(self) -> None:
        if self._can_edit() and self.session.undo.canUndo():
            text = self.session.undo.undoText()
            self.session.undo.undo()
            self.toast.say(tr("Undone: {what}", what=text), tr("Redo"), self.redo, ms=4000)

    def redo(self) -> None:
        if self._can_edit() and self.session.undo.canRedo():
            self.session.undo.redo()

    def _can_edit(self) -> bool:
        return self.pages.currentWidget() is self.library

    def _undo_changed(self, *_) -> None:
        stack = self.session.undo
        self.undo_button.setEnabled(stack.canUndo() and self._can_edit())
        self.redo_button.setEnabled(stack.canRedo() and self._can_edit())
        self.undo_button.setToolTip(tr("Undo"))
        self.undo_button.with_shortcut(SHORTCUTS["undo"])
        self.redo_button.setToolTip(tr("Redo"))
        self.redo_button.with_shortcut(SHORTCUTS["redo"])

    def organise_copy(self) -> None:
        if self.session.books and not self.busy() and self.session.ready():
            self.library.panel.editor.commit_pending()
            self.show_page(self.organise)

    def _popup(self, menu: QMenu, button: Button) -> None:
        at = button.mapToGlobal(button.rect().bottomRight())
        at.setX(at.x() - menu.sizeHint().width())
        menu.exec(at)
        menu.deleteLater()

    def export_menu(self) -> None:
        if not self.export_button.isEnabled() or not self.export_button.isVisible():
            return
        menu = QMenu(self)
        for kind, (name, suffix) in core.EXPORTERS.items():
            menu.addAction(f"{tr(name)}  ({suffix})", lambda k=kind: self.export(k))
        self._popup(menu, self.export_button)

    def export(self, kind: str) -> None:
        name, suffix = core.EXPORTERS[kind]
        home = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Export the list"), str(Path(home) / (tr("Book list") + suffix)),
            f"{tr(name)} (*{suffix})", options=QFileDialog.Option.DontConfirmOverwrite)
        if path:
            path = Path(path)
            self.export_to(kind, path if path.suffix.lower() == suffix else path.with_name(path.name + suffix))

    def export_to(self, kind: str, path: Path) -> None:
        books, root = self.session.books, self.session.root

        def work(_):
            return core.export(path, books, kind, root)

        self.export_task = self.pool.start(work, self._exported, self._export_failed)
        self.toast.say(tr("Writing {name}…", name=path.name), ms=600000, busy=True)
        self._refresh_header()

    def _exported(self, path: Path) -> None:
        self.export_task = None
        self._refresh_header()
        self.toast.say(tr("Saved as {name}", name=Path(path).name), tr("Open"), lambda: open_path(path), ms=10000)

    def _export_failed(self, error) -> None:
        self.export_task = None
        self._refresh_header()
        self.toast.say(tr("The list could not be saved: {reason}", reason=tr(str(error))), ms=12000)

    def more_menu(self) -> None:
        menu = QMenu(self)

        def add(text, name, slot, on=True):
            menu.addAction(text, QKeySequence(SHORTCUTS[name]) if name else QKeySequence(), slot).setEnabled(on)

        add(tr("Open another folder…") if self.session.root else tr("Open a folder…"), "open", self.choose_folder,
            not self.busy())
        add(tr("My libraries"), "", self.show_libraries, not self.busy())
        if self.session.root:
            add(tr("Update the library"), "update", self.update_library,
                not self.busy() and self.pages.currentWidget() is not self.organise)
            add(tr("Read everything again"), "", self.rescan, not self.busy())
            menu.addSeparator()
            review = [b for b in self.session.books if b.needs_review]
            free = not self.busy()
            add(tr("Next doubtful book"), "next", self.next_doubtful, bool(review) and free)
            add(tr("Leave doubtful books out of the copy"), "", self.leave_doubtful_out,
                any(b.selected for b in review) and free)
        menu.addSeparator()
        add(tr("Settings"), "settings", self.show_settings)
        add(tr("Keyboard shortcuts"), "help", self.show_shortcuts)
        add(tr("About OrdenaLibros"), "", self.show_about)
        self._popup(menu, self.more_button)

    def show_settings(self) -> None:
        d = SettingsDialog(self, self.busy() or self.export_task is not None, self.session.root is not None,
                           self.keeper.connected)
        d.language_chosen.connect(lambda code: (d.accept(), self.change_language(code)))
        d.forget.connect(lambda: self._forget(d))
        d.keep.connect(self.keep_library)
        d.exec()
        d.deleteLater()

    def _forget(self, d) -> None:
        if ask(d, tr("Forget your corrections?"),
               tr("Everything you corrected in this folder is discarded and the folder is read again. This cannot be "
                  "undone."), tr("Forget them"), danger=True):
            d.accept()
            self.forget_corrections()

    def forget_corrections(self) -> None:
        self.session.discard_unsaved()
        try:
            core.forget_corrections(self.session.root)
        except OSError as error:
            self.toast.say(tr("The corrections could not be deleted: {reason}", reason=str(error)))
            return
        self.open_folder(self.session.root)

    def keep_library(self, on: bool) -> None:
        """Turning it off deletes what was saved. It is saved again when a folder is read."""
        settings.put("keep_library", on)
        if on:
            self.toast.say(tr("Each library will be saved the next time its folder is read."))
        else:
            if self.session.result:
                self.session.result.kept = False
            self.keeper.close(wait=True)
            self.keeper.changed.emit()
            core.offline.forget_all()

    def show_shortcuts(self) -> None:
        ShortcutsDialog(self).exec()

    def show_about(self) -> None:
        AboutDialog(self).exec()

    # --- language

    def change_language(self, code: str) -> None:
        """Build the pages again in the new language and put everything back where it was."""
        if self.busy() or self.export_task is not None:
            return
        settings.put("language", code)
        set_language(code or None)
        at = self.pages.currentIndex()
        kept, organise = self.library.state(), self.organise.state()
        typed = self.search.text()
        self.library.panel.editor.detach()
        self.library.cancel_duplicates()
        self.organise.planning.detach()
        old = self.takeCentralWidget()
        self._build()
        old.deleteLater()
        self._old_stats = True
        self.session.forget_search()
        if self.session.root:
            self.search.blockSignals(True)
            self.search.setText(typed)
            self.search.blockSignals(False)
            self.library.restore(kept)
        page = self.pages.widget(at)
        self.show_page(page)
        if page is self.organise:
            self.organise.restore(organise)

    # --- closing

    def closeEvent(self, e):
        if self._closing:
            e.accept()
            return
        if self.organise.task is not None and not ask(
                self, tr("Stop copying and quit?"),
                tr("The books already copied stay there. Next time, the copy goes on from where it was."),
                tr("Stop and quit"), danger=True):
            e.ignore()
            return
        self.library.panel.editor.commit_pending()
        if not self._saved_or_given_up():
            e.ignore()
            return
        self.shut_down()
        e.accept()

    def shut_down(self) -> None:
        self._closing = True
        self.library.panel.editor.detach()
        self.organise.planning.detach()
        self.keeper.close()
        self.updater.stop()
        settings.put_raw("geometry", self.saveGeometry())
        self.hide()
        self.clean_exit = self.pool.shutdown() and self.store.shutdown()
        self.session.flush()


def window_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(app_pixmap(size))
    return icon
