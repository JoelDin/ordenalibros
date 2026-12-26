"""The real window, offscreen, over a small real library."""
import threading

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from window_helpers import book, select, wait

from ordenalibros import core
from ordenalibros.core import Confidence, CopyStatus, ScanResult
from ordenalibros.gui import settings
from ordenalibros.gui.theme import theme


def titles(window):
    return {b.title for b in window.library.model.rows}


def type_in(window, field, text):
    w = window.library.panel.editor.fields[field]
    w.setFocus()
    w.selectAll()
    QTest.keyClicks(w, text)
    QTest.keyClick(w, Qt.Key.Key_Return)


def snapshot(root):
    return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}


def test_edit_undo_redo_and_saved_corrections(opened, library):
    before = snapshot(library)
    b = book(opened, "Loose notes")
    assert b.needs_review
    select(opened, "Loose notes")
    type_in(opened, "author", "Ana Ruiz")
    assert (b.author, b.author_confidence) == ("Ana Ruiz", Confidence.MANUAL)
    assert b.edited == {"author"}
    opened.undo()
    assert b.author == "" and b.needs_review
    opened.redo()
    assert b.author == "Ana Ruiz"
    opened.session.save_now()
    wait(lambda: not opened.session._saving)
    opened.rescan()
    wait(lambda: opened.scan_task is None)
    assert book(opened, "Loose notes").author == "Ana Ruiz"
    assert "applied again" in opened.toast.text.text()
    assert snapshot(library) == before


def test_wrong_value_is_explained_and_not_applied(opened):
    select(opened, "Dune")
    type_in(opened, "isbn", "123")
    editor = opened.library.panel.editor
    assert editor.error.isVisible() and editor.error.text()
    assert book(opened, "Dune").isbn == "" and not opened.session.undo.canUndo()


def test_filters_and_search(opened):
    lib = opened.library
    lib.filter("author", "Jane Austen")
    assert titles(opened) == {"Emma", "Persuasion"}
    lib.filter("review")
    assert titles(opened) == {"Loose notes"}
    lib.filter("all")
    opened.search.setText("CRONICA marquez")  # neither accents nor capitals matter
    wait(lambda: titles(opened) == {"Crónica de una muerte anunciada"})
    opened.search.setText("nothing like this")
    wait(lambda: lib.stack.currentWidget() is lib.empty)
    lib.empty.button.click()
    assert len(titles(opened)) == len(opened.session.books) and opened.search.text() == ""


def test_bulk_edit_changes_only_touched_fields(opened):
    select(opened, "Emma", "Persuasion", "Dune")
    editor = opened.library.panel.editor
    editor.fields["series"].setFocus()
    QTest.keyClicks(editor.fields["series"], "Classics shelf")
    genre = editor.fields["genre"]
    genre.setCurrentIndex(genre.findData("Fiction"))
    editor.apply.click()
    chosen = [book(opened, t) for t in ("Emma", "Persuasion", "Dune")]
    assert {(b.series, b.genre) for b in chosen} == {("Classics shelf", "Fiction")}
    assert {b.author for b in chosen} == {"Jane Austen", "Frank Herbert"}
    opened.undo()  # one step for all of them
    assert {b.series for b in chosen} == {""}


def test_confirm_author_and_leave_out(opened):
    b = book(opened, "Dune")
    opened.session.confirm_authors([b])
    assert b.author_confidence == Confidence.MANUAL
    select(opened, "Dune", "Emma")
    opened.library.toggle_include_selected()
    assert not b.selected
    opened.library.filter("excluded")
    assert titles(opened) == {"Dune", "Emma"}
    opened.undo()
    assert b.selected


def test_suggestions_wait_for_the_user(opened, monkeypatch):
    found = core.Suggestion("Open Library", "Dune", "Frank Herbert", year="1965", publisher="Chilton")
    monkeypatch.setattr(core, "lookup", lambda b: [found])
    select(opened, "Dune")
    editor, b = opened.library.panel.editor, book(opened, "Dune")
    editor.look.click()
    wait(lambda: editor._cards)
    assert b.year == ""
    editor._cards[0].rows["year"][1].click()
    assert (b.year, b.publisher) == ("1965", "")
    assert not editor._cards[0].rows["year"][1].isEnabled()


def test_lookup_failure_is_told(opened, monkeypatch):
    def fail(_):
        raise core.LookupFailed("Open Library took too long to answer")

    monkeypatch.setattr(core, "lookup", fail)
    select(opened, "Dune")
    editor = opened.library.panel.editor
    editor.look.click()
    wait(editor.look.isEnabled)
    assert editor.look_note.text() == "Open Library took too long to answer"


def test_duplicates_on_demand(opened):
    opened.library.find_duplicates()
    wait(lambda: opened.session.duplicates is not None)
    assert opened.library.sidebar.active[0] == "duplicates"
    assert "Dune" in titles(opened)


def test_copy_from_start_to_end(opened, library):
    before = snapshot(library)
    opened.session.include([book(opened, "Emma")], False)
    opened.organise_copy()
    plan = opened.organise.planning
    assert plan.current_destination() == library / "sorted"
    wait(lambda: plan.preview is not None)
    assert plan.go.isEnabled()
    plan.go.click()
    wait(lambda: opened.organise.task is None)
    done = opened.organise.finished
    assert opened.organise.currentWidget() is done
    assert done.result.report.count(CopyStatus.ERROR) == 0
    assert [p.suffix for p in (library / "sorted" / "Frank Herbert").iterdir()] == [".epub"]
    assert not list((library / "sorted").rglob("emma*"))
    assert done.result.sheet.suffix == ".xlsx" and done.result.sheet.is_file()
    assert {p: v for p, v in snapshot(library).items() if library / "sorted" not in p.parents} == before
    n = len(opened.session.books)
    opened.rescan()  # the copy is not taken for more books
    wait(lambda: opened.scan_task is None)
    assert len(opened.session.books) == n


def test_pattern_is_checked_while_typing(opened):
    opened.organise_copy()
    plan = opened.organise.planning
    plan.presets.setCurrentIndex(plan.presets.count() - 1)
    plan._preset_chosen(0)
    plan.pattern.setText("{author}/{nonsense}")
    wait(plan.pattern_error.isVisible)
    assert not plan.go.isEnabled()
    plan.pattern.setText("{title}")
    wait(plan.go.isEnabled)
    assert not plan.pattern_error.isVisible()
    plan.destination.setText(str(opened.session.root))
    plan._destination_typed("")
    wait(plan.destination_error.isVisible)
    assert not plan.go.isEnabled()


@pytest.fixture
def slow_copy(monkeypatch):
    """A copy that only ends when it is cancelled."""
    started = threading.Event()

    def copy(items, skip_duplicates=False, progress=None, cancelled=None, paused=None):
        started.set()
        while not cancelled():
            progress(core.CopyProgress(1, len(items), "x.epub", 10, 100))
            threading.Event().wait(0.005)
        return core.CopyReport(items, cancelled=True)

    monkeypatch.setattr(core, "copy", copy)
    return started


def start_copy(window):
    window.organise_copy()
    wait(lambda: window.organise.planning.preview is not None)
    window.organise.start_copy()


def test_cancel_copy(opened, slow_copy):
    start_copy(opened)
    wait(slow_copy.is_set)
    opened.change_language("es")  # refused while something is under way
    assert opened.tab_library.text() == "Library"
    opened.organise.copying.stop.click()
    wait(lambda: opened.organise.task is None)
    assert opened.organise.finished.title.text() == "Copy stopped"
    assert opened.organise.finished.retry.isVisible()


@pytest.mark.parametrize("report, title", [
    ({"destination_lost": True, "cancelled": True}, "The destination disk is gone"),
    ({"out_of_space": True}, "The disk is full"),
])
def test_disk_trouble_is_told_apart(opened, monkeypatch, report, title):
    monkeypatch.setattr(core, "copy", lambda items, *a: core.CopyReport(items, **report))
    start_copy(opened)
    wait(lambda: opened.organise.task is None)
    assert opened.organise.finished.title.text() == title


@pytest.mark.parametrize("sure", [True, False])
def test_close_while_copying(opened, slow_copy, monkeypatch, sure):
    monkeypatch.setattr("ordenalibros.gui.window.ask", lambda *a, **k: sure)
    start_copy(opened)
    wait(slow_copy.is_set)
    opened.close()
    assert opened.isVisible() is not sure
    if sure:
        assert opened.clean_exit


def test_close_while_scanning_and_cancel_scan(window, library, monkeypatch):
    def analyze(root, exclude=None, progress=None, cancelled=None):
        while not cancelled():
            progress("read", 1, 10)
            threading.Event().wait(0.005)
        raise core.Cancelled

    monkeypatch.setattr(core, "analyze", analyze)
    window.open_folder(library)
    QApplication.processEvents()
    window.scanning.stop.click()
    wait(lambda: window.scan_task is None)
    assert window.pages.currentWidget() is window.welcome
    window.open_folder(library)
    window.close()
    assert window.clean_exit and not window.isVisible()


def test_what_is_being_typed_is_saved_on_close(opened, library):
    select(opened, "Emma")
    field = opened.library.panel.editor.fields["publisher"]
    field.setFocus()
    QTest.keyClicks(field, "John Murray")
    opened.close()
    assert next(b for b in core.analyze(library).books if b.title == "Emma").publisher == "John Murray"


def test_language_switch_keeps_the_place(opened):
    opened.library.set_view("table")
    opened.library.filter("author", "Jane Austen")
    select(opened, "Emma")
    type_in(opened, "publisher", "John Murray")
    opened.change_language("es")
    lib = opened.library
    assert opened.tab_library.text() == "Biblioteca"
    assert lib.sidebar.active == ("author", "Jane Austen") and lib.view == "table"
    assert [b.title for b in lib.selected()] == ["Emma"]
    opened.undo()  # the history survives too
    assert book(opened, "Emma").publisher == ""
    opened.show_page(opened.statistics)
    opened.change_language("gl")
    assert opened.pages.currentWidget() is opened.statistics
    assert opened.tab_stats.text() == "Estatísticas"


def test_every_page_paints_in_both_themes(opened):
    for mode in ("dark", "light"):
        theme.apply(mode)
        for name in ("welcome", "library", "statistics", "organise"):
            opened.show_page(getattr(opened, name))
            assert not opened.grab().isNull()


def test_keyboard_on_the_shelves(opened):
    shelves = opened.library.shelves
    shelves.setFocus()
    QTest.keyClick(shelves, Qt.Key.Key_Home)
    QTest.keyClick(shelves, Qt.Key.Key_Right)
    assert opened.library.selected() == [opened.library.model.rows[1]]
    QTest.keyClick(shelves, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert opened.library.selected() == opened.library.model.rows[1:3]
    QTest.keyClick(shelves, Qt.Key.Key_Space)
    assert [b.selected for b in opened.library.model.rows[1:3]] == [False, False]
    QTest.keyClick(shelves, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert len(opened.library.selected()) == len(opened.session.books)


def test_mouse_on_the_shelves(opened):
    shelves, rows = opened.library.shelves, opened.library.model.rows

    def click(i, keys=Qt.KeyboardModifier.NoModifier):
        at = shelves.visualRect(shelves.model().index(i, 0)).center()
        QTest.mouseClick(shelves.viewport(), Qt.MouseButton.LeftButton, keys, at)

    click(0)
    assert opened.library.selected() == [rows[0]]
    click(2, Qt.KeyboardModifier.ControlModifier)
    assert opened.library.selected() == [rows[0], rows[2]]
    click(0)
    click(2, Qt.KeyboardModifier.ShiftModifier)
    assert opened.library.selected() == rows[:3]
    outside = QPoint(shelves.viewport().width() - 3, shelves.viewport().height() - 3)
    QTest.mouseClick(shelves.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, outside)
    assert opened.library.selected() == []


def test_checkbox_in_the_table(opened):
    opened.library.set_view("table")
    table = opened.library.table
    first = opened.library.model.rows[0]
    at = table.itemDelegate().check_rect(table.visualRect(table.model().index(0, 0))).center().toPoint()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
    assert not first.selected


@pytest.mark.parametrize("kind", list(core.EXPORTERS))
def test_export(opened, tmp_path, kind):
    path = tmp_path / ("list" + core.EXPORTERS[kind][1])
    opened.export_to(kind, path)
    wait(lambda: opened.export_task is None)
    assert path.stat().st_size and path.name in opened.toast.text.text()


def test_missing_folder_and_dropped_folder(window, library):
    window.open_folder(library / "gone")
    assert "not available" in window.toast.text.text() and window.scan_task is None
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(library / "dune.epub")), QUrl.fromLocalFile(str(library))])
    assert window._dropped(mime) == library


def test_forget_corrections(opened):
    select(opened, "Dune")
    type_in(opened, "publisher", "Mine")
    opened.session.save_now()
    wait(lambda: not opened.session._saving)
    opened.forget_corrections()
    wait(lambda: opened.scan_task is None)
    assert book(opened, "Dune").publisher == ""


def test_empty_folder(window, tmp_path):
    (tmp_path / "empty").mkdir()
    window.open_folder(tmp_path / "empty")
    wait(lambda: window.scan_task is None)
    assert window.library.stack.currentWidget() is window.library.empty
    assert not window.copy_button.isEnabled()


def test_twenty_thousand_books(window, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "cover", lambda b: None)
    books = [core.Book(f"Title {i}", author=f"Author {i % 900}", files=[tmp_path / f"{i}.epub"]) for i in range(20000)]
    window._scanned(ScanResult(tmp_path, books))
    window.library.shelves.selectAll()
    assert len(window.library.selected()) == 20000
    window.grab()
    assert len(window.store._queue) + len(window.store._cache) < 400  # only what is on screen is asked for
    window.library.search("title 19999")
    assert len(window.library.model.rows) == 1


def test_settings_survive(app):
    settings.put("skip_duplicates", False)
    assert settings.get("skip_duplicates") is False
    settings.put_raw("cover_size", "rubbish")
    assert settings.get("cover_size") == settings.DEFAULTS["cover_size"]
