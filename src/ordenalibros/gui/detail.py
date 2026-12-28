"""The right-hand panel: one book in full, or several edited together."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QStringListModel, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QCompleter,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ordenalibros import core
from ordenalibros.core import Book, Confidence, Suggestion
from ordenalibros.i18n import current_language, tr

from . import covers, icons
from .covers import CoverStore
from .session import LANGUAGE_NAMES, Session, fold, language_name
from .theme import S1, S2, S3, S4, S5, color
from .widgets import Button, Card, Combo, Elided, Notice, label, paint_shelf, set_role

WIDTH = 348


def decimal_mark() -> str:
    return "." if current_language() == "en" else ","


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            break
        n /= 1000
    text = f"{n:.0f}" if unit in ("B", "KB") or n >= 100 else f"{n:.1f}"
    return f"{text.replace('.', decimal_mark())} {unit}"


def field_title(name: str) -> str:
    return {
        "title": tr("Title"), "author": tr("Author"), "co_authors": tr("Co-authors"), "series": tr("Series"),
        "number": tr("No."), "genre": tr("Genre"), "language": tr("Language"), "year": tr("Year"),
        "publisher": tr("Publisher"), "isbn": tr("ISBN"),
    }[name]


def show_in_folder(path: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        open_path(path.parent)


def open_path(path: Path) -> bool:
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class Field(QLineEdit):
    """Ctrl+Z undoes typing while there is some, and otherwise reaches the window."""

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and not self.isModified():
            keys = QKeySequence.StandardKey
            if e.matches(keys.Undo) or e.matches(keys.Redo):
                e.ignore()
                return False
        return super().event(e)


class _BigCover(QWidget):
    """The selected book on its own bit of shelf; several books are fanned."""

    def __init__(self, store: CoverStore):
        super().__init__()
        self.store, self.books = store, []
        self.setFixedHeight(262)
        store.ready.connect(self._arrived)

    def set(self, books):
        self.books = books
        self.update()

    def _arrived(self, uid):
        if any(b.uid == uid for b in self.books[:4]):
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        floor = self.height() - 22
        paint_shelf(p, 0, floor, self.width())
        floor += 2
        if len(self.books) == 1:
            r = covers.paint(p, QRectF(0, 14, self.width(), floor - 14), self.books[0], self.store)
            if self.books[0].needs_review:
                covers.ribbon(p, r, 16)
            return
        shown = self.books[:4]
        h = 168.0
        step = min(54, (self.width() - 60 - h * 0.7) / max(1, len(shown) - 1))
        x = (self.width() - step * (len(shown) - 1) - h * covers.RATIO) / 2
        for i in reversed(range(len(shown))):
            tall = h - i * 7
            covers.paint(p, QRectF(x + i * step, floor - tall, h * covers.RATIO, tall), shown[i], self.store)


class _FileRow(QWidget):
    def __init__(self, session: Session, path: Path):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, S1, 0, S1)
        row.setSpacing(2)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(Elided(path.name, mode=Qt.TextElideMode.ElideMiddle))
        if twins := session.twins(path):
            same = tr("Identical to {name}", name=twins[0].name)
            if len(twins) > 1:
                same = tr("Identical to {n} other files", n=len(twins))
            note = Elided(same, "warn_ink", 12)
            text.addWidget(note)
        if session.lost(path):
            text.addWidget(Elided(tr("No longer in the folder"), "muted", 12))
        row.addLayout(text, 1)
        see = Button(icon="open", kind="ghost", tip=tr("Open this file"), small=True)
        see.clicked.connect(lambda: session.ready(path) and open_path(path))
        where = Button(icon="folder", kind="ghost", tip=tr("Show in folder"), small=True)
        where.clicked.connect(lambda: session.ready(path) and show_in_folder(path))
        row.addWidget(see)
        row.addWidget(where)


class _SuggestionCard(Card):
    """What the catalogue says, one field at a time."""

    def __init__(self, s: Suggestion, book: Book, use):
        super().__init__(tone="raised", radius=10)
        self.rows: dict[str, tuple[str, Button]] = {}
        self._use = use
        col = QVBoxLayout(self)
        col.setContentsMargins(S3, S3, S2, S2)
        col.setSpacing(S2)
        for name in ("title", "author", "series", "number", "genre", "year", "publisher", "isbn", "language"):
            value = str(getattr(s, name) or "").strip()
            if not value:
                continue
            row = QHBoxLayout()
            row.setSpacing(S2)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(label(field_title(name), "small"))
            shown = tr(value) if name == "genre" else language_name(value) if name == "language" else value
            text.addWidget(Elided(shown))
            row.addLayout(text, 1)
            b = Button(tr("Use"), small=True)
            b.setAccessibleName(tr("Use {field}: {value}", field=field_title(name), value=shown))
            b.clicked.connect(lambda _=False, n=name, v=value: self._use({n: v}))
            row.addWidget(b)
            col.addLayout(row)
            self.rows[name] = (value, b)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, S2, 0, 0)
        if s.url.startswith("https://"):
            link = Button(s.source or "Open Library", "open", "ghost", small=True)
            link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(s.url)))
            foot.addWidget(link)
        foot.addStretch()
        self.everything = Button(tr("Use all"), small=True)
        self.everything.clicked.connect(lambda: self._use({n: v for n, (v, _) in self.rows.items()}))
        foot.addWidget(self.everything)
        col.addLayout(foot)
        self.refresh(book)

    def refresh(self, book: Book) -> None:
        for name, (value, b) in self.rows.items():
            same = getattr(book, name) == value
            b.setEnabled(not same)
            b.setText(tr("Same") if same else tr("Use"))
            b.updateGeometry()
        self.everything.setEnabled(any(b.isEnabled() for _, b in self.rows.values()))


class _Editor(QWidget):
    problem = Signal(str)  # something typed was lost: the field itself is no longer there to say it

    def __init__(self, session: Session, store: CoverStore):
        super().__init__()
        self.setObjectName("scrolled")
        self.session = session
        self.books: list[Book] = []
        self._filling = False
        self._lookup = None
        self._cards: list[_SuggestionCard] = []
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, S5)
        col.setSpacing(0)
        self.cover = _BigCover(store)
        col.addWidget(self.cover)
        body = QVBoxLayout()
        body.setContentsMargins(S4 + 4, S2, S4 + 4, 0)
        body.setSpacing(S3)
        col.addLayout(body)
        self.heading = label("", "h2", wrap=True)
        self.meta = label("", "muted", wrap=True)
        head = QVBoxLayout()
        head.setSpacing(S1)
        head.addWidget(self.heading)
        head.addWidget(self.meta)
        body.addLayout(head)

        self.doubt = Notice()
        body.addWidget(self.doubt)
        self.trust = QWidget()
        row = QHBoxLayout(self.trust)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S2)
        self.trust_icon = _Icon("check")
        self.trust_text = label("", "muted", wrap=True)
        row.addWidget(self.trust_icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.trust_text, 1)
        body.addWidget(self.trust)
        self.confirm = Button(tr("Confirm author"), "check")
        self.confirm.clicked.connect(lambda: self.session.confirm_authors(self.books))
        body.addWidget(self.confirm)

        self.fields: dict[str, QWidget] = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(S2)
        grid.setVerticalSpacing(S1)
        for c, stretch in enumerate((3, 3, 2)):
            grid.setColumnStretch(c, stretch)
        places = {"title": (0, 0, 3), "author": (1, 0, 3), "co_authors": (2, 0, 3), "series": (3, 0, 2),
                  "number": (3, 2, 1), "genre": (4, 0, 3), "language": (5, 0, 2), "year": (5, 2, 1),
                  "publisher": (6, 0, 3), "isbn": (7, 0, 3)}
        self.titles = {}
        for name, (r, c, span) in places.items():
            w = self._choice(name) if name in ("genre", "language") else self._line(name)
            t = label(field_title(name), "small")
            t.setBuddy(w)
            w.setAccessibleName(field_title(name))
            grid.addWidget(t, r * 2, c, 1, span)
            grid.addWidget(w, r * 2 + 1, c, 1, span)
            grid.setRowMinimumHeight(r * 2, 22)
            self.fields[name], self.titles[name] = w, t
        body.addLayout(grid)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        body.addWidget(self.error)
        self.apply = Button("", kind="primary")
        self.apply.clicked.connect(self._apply_many)
        body.addWidget(self.apply)

        self.include = Button("", "skip")
        self.include.clicked.connect(self._toggle_include)
        body.addWidget(self.include)

        self.files_title = label(tr("Files"), "h3")
        body.addSpacing(S2)
        body.addWidget(self.files_title)
        self.files = QVBoxLayout()
        self.files.setSpacing(0)
        body.addLayout(self.files)

        self.online = QWidget()
        online = QVBoxLayout(self.online)
        online.setContentsMargins(0, S2, 0, 0)
        online.setSpacing(S2)
        online.addWidget(label(tr("Missing something?"), "h3"))
        self.look = Button(tr("Look up online"), "globe")
        self.look.clicked.connect(self._look_up)
        online.addWidget(self.look)
        self.look_note = label("", "small", wrap=True)
        online.addWidget(self.look_note)
        self.found = QVBoxLayout()
        self.found.setSpacing(S2)
        online.addLayout(self.found)
        body.addWidget(self.online)

        self.about_title = label(tr("Description"), "h3")
        self.about = label("", "muted", wrap=True, selectable=True)
        body.addSpacing(S2)
        body.addWidget(self.about_title)
        body.addWidget(self.about)
        col.addStretch()

    # --- building

    def _line(self, name: str) -> QLineEdit:
        w = Field()
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        w.setMinimumWidth(40)
        w.editingFinished.connect(lambda: self._line_done(name))
        w.returnPressed.connect(lambda: self._apply_many() if len(self.books) > 1 else None)
        if name in ("author", "co_authors", "series", "publisher"):
            c = QCompleter(QStringListModel(w), w)
            c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            c.setFilterMode(Qt.MatchFlag.MatchContains)
            c.setMaxVisibleItems(8)
            c.popup().setObjectName("popup")
            w.setCompleter(c)
            c.activated.connect(lambda _: self._completed(name))
        return w

    def _choice(self, name: str) -> Combo:
        w = Combo()
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if name == "genre":
            options = sorted(((tr(g), g) for g in core.GENRES if g), key=lambda x: fold(x[0]))
            w.addItem(tr("Undetermined"), "")
        else:
            options = sorted(((language_name(c), c) for c in LANGUAGE_NAMES), key=lambda x: fold(x[0]))
            w.addItem(tr("Unknown"), "")
        for text, value in options:
            w.addItem(text, value)
        w.setPlaceholderText(tr("Several values"))
        w.activated.connect(lambda _: self._choice_done(name))
        return w

    # --- filling

    def show_books(self, books: list[Book]) -> None:
        same = [b.uid for b in books] == [b.uid for b in self.books]
        self.books = books
        if not same:
            self._clear_lookup()
        self.refresh()

    def refresh(self) -> None:
        if not self.books:
            return
        self._filling = True
        one = len(self.books) == 1
        b = self.books[0]
        self.cover.set(self.books)
        self.heading.setText(b.title if one else tr("{n} books", n=len(self.books)))
        size = human_size(sum(x.size for x in self.books))
        if one:
            bits = [b.author or tr("Unknown author"), ", ".join(b.formats), size]
            if b.pages:
                bits.append(tr("{n} pages", n=b.pages))
        else:
            authors = len({x.author for x in self.books if x.author})
            bits = [tr("1 author") if authors == 1 else tr("{n} authors", n=authors), size]
        self.meta.setText(" · ".join(x for x in bits if x))
        self._fill_trust(one, b)
        for name, w in self.fields.items():
            visible = one or name not in ("title", "isbn", "number")
            w.setVisible(visible)
            self.titles[name].setVisible(visible)
            values = {getattr(x, name) for x in self.books}
            value = values.pop() if len(values) == 1 else None
            if isinstance(w, Combo):
                if value and w.findData(value) < 0:
                    w.addItem(tr(value) if name == "genre" else language_name(value), value)
                w.setCurrentIndex(w.findData(value) if value is not None else -1)
                w.update()
            else:
                if not (w.hasFocus() and w.isModified() and not one):
                    w.setText(value or "")
                    w.setCursorPosition(0)
                several = "…" if name == "year" else tr("Several values")
                w.setPlaceholderText(several if value is None else "")
        for name in ("author", "co_authors", "series", "publisher"):
            source = self.session.values("author" if name == "co_authors" else name)
            self.fields[name].completer().model().setStringList(source)
        self._problem("")
        self.apply.setVisible(not one)
        self.apply.setText(tr("Apply to {n} books", n=len(self.books)))
        self.apply.updateGeometry()
        out = any(not x.selected for x in self.books)
        self.include.setText(tr("Include in the copy") if out else tr("Leave out of the copy"))
        self.include.icon_name = "check" if out else "skip"
        self.include.updateGeometry()
        self._fill_files(one, b)
        self.online.setVisible(one)
        if self._lookup is None and not self._cards:
            self._consent()
        for card in self._cards:
            card.refresh(b)
        for w in (self.about_title, self.about):
            w.setVisible(one and bool(b.description))
        self.about.setText(b.description if one else "")
        self._filling = False

    def _fill_trust(self, one: bool, b: Book) -> None:
        doubtful = [x for x in self.books if x.needs_review]
        named = [x for x in self.books if x.author and x.author_confidence != Confidence.MANUAL]
        if one:
            text = {
                Confidence.MANUAL: tr("You checked this author."),
                Confidence.HIGH: tr("The author looks right: the clues in the file agree."),
                Confidence.MEDIUM: tr("The author is probably right."),
                Confidence.LOW: tr("The author is doubtful. Confirm it or correct it below."),
                Confidence.NONE: tr("No author was found. Type it below if you know it."),
            }[b.author_confidence]
        else:
            text = tr("{n} of these need review.", n=len(doubtful)) if doubtful else ""
        extra = [tr(w) for w in b.warnings] if one else []
        self.doubt.set("\n".join([text, *extra]) if doubtful else "\n".join(extra))
        self.trust.setVisible(bool(text) and not doubtful)
        self.trust_text.setText(text)
        good = b.author_confidence in (Confidence.MANUAL, Confidence.HIGH)
        self.trust_icon.set("check" if good else "more")
        self.confirm.setVisible(bool(named) and (bool(doubtful) or b.author_confidence == Confidence.MEDIUM))
        self.confirm.setText(tr("Confirm author") if one else tr("Confirm these authors"))
        self.confirm.updateGeometry()

    def _fill_files(self, one: bool, b: Book) -> None:
        _empty(self.files)
        self.files_title.setVisible(one)
        if one:
            for path in b.files[:40]:
                self.files.addWidget(_FileRow(self.session, path))
            if len(b.files) > 40:
                self.files.addWidget(label(tr("And {n} more.", n=len(b.files) - 40), "small"))

    # --- committing

    def _line_done(self, name: str) -> None:
        w = self.fields[name]
        if self._filling or not w.isModified() or len(self.books) != 1:
            return
        w.setModified(False)
        self._commit({name: w.text()}, w)

    def _completed(self, name: str) -> None:
        self.fields[name].setModified(True)  # a name picked from the list counts as typed; Qt says it does not
        self._line_done(name)

    def _choice_done(self, name: str) -> None:
        if not self._filling and len(self.books) == 1:
            self._commit({name: self.fields[name].currentData()}, None)

    def commit_pending(self) -> None:
        """Keep what is being typed when something else takes over."""
        for name, w in self.fields.items():
            if not isinstance(w, QLineEdit) or not w.isModified():
                continue
            if len(self.books) == 1:
                self._line_done(name)
            elif len(self.books) > 1:
                w.setModified(False)
                self.problem.emit(tr("What you typed was not applied to the {n} books.", n=len(self.books)))
                return
        wrong = next((name for name, w in self.fields.items() if w.property("problem")), None)
        if wrong:
            self.problem.emit(f"{field_title(wrong)}: {self.error.text()}")
            self.refresh()

    def give_up(self) -> bool:
        """Put back the values of what is being typed. False when nothing was."""
        typed = [w for w in self.fields.values() if isinstance(w, QLineEdit) and w.isModified()]
        for w in typed:
            w.setModified(False)
        if typed:
            self.refresh()
        return bool(typed)

    def _commit(self, changes: dict[str, str], w: QWidget | None) -> bool:
        try:
            self.session.edit(self.books, changes)
        except ValueError as error:
            self._problem(tr(str(error)), w)
            return False
        return True

    def _apply_many(self) -> None:
        changes = {}
        for name, w in self.fields.items():
            if isinstance(w, Combo):
                shared = {getattr(b, name) for b in self.books}
                if w.currentIndex() >= 0 and shared != {w.currentData()}:
                    changes[name] = w.currentData()
            elif w.isVisibleTo(self) and w.isModified():
                changes[name] = w.text()
        if not changes:
            self._problem(tr("Change a field first, then apply it to all the selected books."))
            return
        for name in changes:
            if isinstance(self.fields[name], QLineEdit):
                self.fields[name].setModified(False)
        self._commit(changes, None)

    def _problem(self, text: str, w: QWidget | None = None) -> None:
        for f in self.fields.values():
            wrong = f is w and bool(text)
            if bool(f.property("problem")) != wrong:
                f.setProperty("problem", wrong)
                f.style().polish(f)
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def _toggle_include(self) -> None:
        self.session.include(self.books, any(not b.selected for b in self.books))

    # --- looking up online

    def detach(self) -> None:
        """Forget the question under way: this widget is about to be replaced."""
        self.commit_pending()
        if self._lookup:
            self._lookup.cancel()
        self._lookup = None

    def _consent(self) -> None:
        set_role(self.look_note, "small")
        self.look_note.setText(tr("Only this book’s title, author and ISBN are sent, to openlibrary.org."))

    def _clear_lookup(self) -> None:
        if self._lookup:
            self._lookup.cancel()
        self._lookup = None
        self._cards.clear()
        _empty(self.found)
        self.look.setEnabled(True)
        self.look.setText(tr("Look up online"))

    def _look_up(self) -> None:
        self.commit_pending()
        self._clear_lookup()
        book = self.books[0]
        self.look.setEnabled(False)
        self.look_note.setText(tr("Asking Open Library…"))
        task = None

        def current(slot):
            # Answers for a book that is no longer shown are dropped.
            def run(value):
                if self._lookup is task:
                    self._lookup = None
                    self.look.setEnabled(True)
                    slot(value)
            return run

        task = self.session.pool.start(
            lambda _: core.lookup(book), current(self._suggest), current(self._no_answer))
        self._lookup = task

    def _suggest(self, suggestions: list[Suggestion]) -> None:
        if not suggestions:
            self.look_note.setText(tr("Open Library has nothing like it. Correcting the title may help."))
            return
        self.look_note.setText(tr("Nothing changes until you choose it."))
        for s in suggestions[:4]:
            card = _SuggestionCard(s, self.books[0], lambda changes: self._commit(changes, None))
            self._cards.append(card)
            self.found.addWidget(card)

    def _no_answer(self, error) -> None:
        set_role(self.look_note, "error")
        self.look_note.setText(tr(str(error)) or tr("Open Library did not answer. Try again later."))


class _Icon(QWidget):
    def __init__(self, name: str, tone="accent", size=18):
        super().__init__()
        self.name, self.tone = name, tone
        self.setFixedSize(size, size)

    def set(self, name):
        self.name = name
        self.update()

    def paintEvent(self, _):
        icons.draw(QPainter(self), self.name, QRectF(self.rect()), color(self.tone))


def _empty(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()


class _Nothing(QWidget):
    """What the panel says when it is kept open and no book is selected."""

    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(S5, S5, S5, S5)
        col.setSpacing(S3)
        col.addStretch(2)
        col.addWidget(_Icon("books", "ink2", 30), 0, Qt.AlignmentFlag.AlignLeft)
        col.addWidget(label(tr("No book selected"), "h2", wrap=True))
        col.addWidget(label(tr("Select a book to see it and correct it. Select several to change them together."),
                            "muted", wrap=True))
        col.addStretch(3)


class DetailPanel(QFrame):
    def __init__(self, session: Session, store: CoverStore):
        super().__init__()
        self.session = session
        self.setFixedWidth(WIDTH)
        self.editor = _Editor(session, store)
        self.nothing = _Nothing()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        area.setWidget(self.editor)
        area.viewport().setAutoFillBackground(False)
        self.area = area
        self.stack = QStackedWidget()
        self.stack.addWidget(self.nothing)
        self.stack.addWidget(area)
        col = QVBoxLayout(self)
        col.setContentsMargins(1, 0, 0, 0)
        col.addWidget(self.stack)
        self.show_books([])

    def show_books(self, books: list[Book]) -> None:
        if [b.uid for b in books] != [b.uid for b in self.editor.books]:
            self.area.verticalScrollBar().setValue(0)
        self.editor.show_books(books)
        self.stack.setCurrentIndex(1 if books else 0)

    def update_cover(self) -> None:
        self.editor.cover.update()

    def edit_field(self, name: str) -> None:
        w = self.editor.fields[name]
        w.setFocus(Qt.FocusReason.ShortcutFocusReason)
        w.selectAll()
        # In a low window the field may be out of sight; its place is known once the panel is laid out.
        QTimer.singleShot(0, self, lambda: self.area.ensureWidgetVisible(w, 0, 60))

    def look_up(self) -> None:
        self.editor.look.click()
        QTimer.singleShot(0, self, lambda: self.area.ensureWidgetVisible(self.editor.online, 0, 60))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), color("surface"))
        p.fillRect(0, 0, 1, self.height(), color("line"))
