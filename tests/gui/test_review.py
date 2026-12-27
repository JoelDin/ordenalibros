"""Going through the books: the panel, the doubtful ones, the keyboard, and what must never be lost in silence."""
import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication
from window_helpers import book, select, wait

from ordenalibros import core
from ordenalibros.core import Confidence, ScanResult
from ordenalibros.gui import settings
from ordenalibros.gui import window as window_module


def cell(window, row):
    shelves = window.library.shelves
    return shelves.visualRect(shelves.model().index(row, 0))


def many(window, folder, n=300, **fields):
    books = [core.Book(f"Title {i:04}", author=f"Author {i:04}", files=[folder / f"{i}.epub"], **fields)
             for i in range(n)]
    window._scanned(ScanResult(folder, books))
    return books


def test_the_panel_comes_with_the_selection_and_obeys_the_button(opened):
    lib = opened.library
    assert lib.panel.isHidden()
    select(opened, "Dune")
    assert not lib.panel.isHidden()
    lib.shelves.clearSelection()
    assert lib.panel.isHidden()
    select(opened, "Dune")
    lib.panel_button.click()
    select(opened, "Emma")
    assert lib.panel.isHidden()  # closed by the user: it stays closed
    lib.shelves.clearSelection()
    lib.panel_button.click()
    select(opened, "Emma")
    lib.shelves.clearSelection()
    assert not lib.panel.isHidden() and lib.panel.stack.currentWidget() is lib.panel.nothing


def test_double_click_opens_the_book_that_was_clicked(window, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "cover", lambda b: None)
    files = []
    monkeypatch.setattr("ordenalibros.gui.library.open_path", files.append)
    window.resize(1280, 800)
    many(window, tmp_path)
    lib, view = window.library, window.library.shelves.viewport()
    lib.model.rows[5].files[0].touch()  # only files that are there can be opened
    before = cell(window, 5)
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=before.center())
    assert lib.panel.isHidden() and cell(window, 5) == before  # nothing moves until it cannot be a double click
    QTest.mouseDClick(view, Qt.MouseButton.LeftButton, pos=before.center())
    QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=before.center())
    assert files == [lib.model.rows[5].files[0]]
    wait(lambda: not lib.panel.isHidden(), 3)


def test_the_chosen_book_keeps_its_height_when_the_panel_opens(window, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "cover", lambda b: None)
    window.resize(1280, 800)
    many(window, tmp_path)
    window.library.shelves.verticalScrollBar().setValue(5000)
    QApplication.processEvents()
    row = window.library.shelves.indexAt(window.library.shelves.viewport().rect().center()).row()
    before = cell(window, row).top()
    window.library.shelves.selectionModel().setCurrentIndex(
        window.library.model.index(row, 0), window.library.shelves.selectionModel().SelectionFlag.ClearAndSelect)
    QApplication.processEvents()
    assert not window.library.panel.isHidden()
    assert cell(window, row).top() == before


def test_doubtful_books_with_the_keyboard_only(opened):
    opened.activateWindow()
    b, lib = book(opened, "Loose notes"), opened.library
    assert lib.review_bar.isVisible()
    QTest.keyClick(lib.shelves, Qt.Key.Key_F8)
    field = lib.panel.editor.fields["author"]
    assert lib.selected() == [b] and field.hasFocus()
    QTest.keyClick(field, Qt.Key.Key_F7)  # there is nothing to confirm
    assert b.needs_review and opened.toast.isVisible()
    QTest.keyClicks(field, "Ana Ruiz")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert b.author_confidence == Confidence.MANUAL
    QTest.keyClick(field, Qt.Key.Key_F8)
    assert "Nothing left" in opened.toast.text.text()
    QTest.keyClick(field, Qt.Key.Key_Escape)
    assert lib.shelves.hasFocus() and lib.selected() == [b]
    lib._refresh_counts()
    lib.review_bar.button.click()
    assert lib.sidebar.active == ("all", "") and not lib.review_bar.isVisible()


def test_the_reminder_can_be_dismissed(opened):
    bar = opened.library.review_bar
    bar.close_button.click()
    opened.library.filter("author", "Jane Austen")
    assert bar.isHidden()
    opened.change_language("es")
    assert opened.library.review_bar.isHidden()


def test_a_name_picked_from_the_list_is_kept(opened):
    select(opened, "Loose notes")
    field = opened.library.panel.editor.fields["author"]
    field.setFocus()
    QTest.keyClicks(field, "aust")
    popup = field.completer().popup()
    QTest.keyClick(popup, Qt.Key.Key_Down)
    QTest.keyClick(popup, Qt.Key.Key_Return)
    assert book(opened, "Loose notes").author == "Jane Austen"


def test_escape_gives_up_what_is_being_typed(opened):
    opened.activateWindow()
    select(opened, "Emma")
    field = opened.library.panel.editor.fields["publisher"]
    field.setFocus()
    QTest.keyClicks(field, "Wrong")
    QTest.keyClick(field, Qt.Key.Key_Escape)
    assert field.text() == "" and book(opened, "Emma").publisher == "" and not opened.session.undo.canUndo()


def test_a_wrong_value_left_behind_is_told(opened):
    select(opened, "Dune")
    field = opened.library.panel.editor.fields["isbn"]
    field.setFocus()
    QTest.keyClicks(field, "123")
    select(opened, "Emma")
    assert opened.toast.isVisible() and opened.toast.text.text().startswith("ISBN")


def test_enter_applies_to_several_and_leaving_warns(opened):
    select(opened, "Emma", "Persuasion")
    field = opened.library.panel.editor.fields["series"]
    field.setFocus()
    QTest.keyClicks(field, "Novels")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert {book(opened, t).series for t in ("Emma", "Persuasion")} == {"Novels"}
    QTest.keyClicks(field, " again")
    select(opened, "Dune")
    assert "not applied" in opened.toast.text.text() and book(opened, "Dune").series == ""


def test_shift_starts_from_the_book_shown(opened):
    opened.activateWindow()
    rows, shelves = opened.library.model.rows, opened.library.shelves
    shelves.setFocus()
    QTest.keyClick(shelves, Qt.Key.Key_Home)
    opened.library.select_uids([rows[2].uid])
    QTest.keyClick(shelves, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert opened.library.selected() == rows[2:4]


@pytest.mark.parametrize("sort", ["series", "genre", "language", "year", "review"])
def test_groups_on_the_shelves(opened, sort):
    opened.library._set_sort(sort, False)
    first = opened.library.model.rows[0]
    assert opened.library.shelves._group(first)
    assert opened.library.shelves.TOP > 22 and not opened.grab().isNull()
    opened.library._set_sort("title", False)
    assert opened.library.shelves._group is None


def test_table_columns_fit(opened):
    opened.library.set_view("table")
    select(opened, "Dune")
    table = opened.library.table
    for width in (900, 1100, 1280, 1920):
        opened.resize(width, 700)
        QApplication.processEvents()
        assert table.horizontalHeader().length() <= table.viewport().width(), width


def test_every_icon_button_has_a_name_and_a_tooltip(opened):
    select(opened, "Dune")
    ours = [b for b in opened.findChildren(QAbstractButton) if type(b).__module__.startswith("ordenalibros")]
    bare = [b.icon_name for b in ours if getattr(b, "icon_name", "") and not b.text()
            and not (b.accessibleName() and b.toolTip())]
    assert ours and bare == []
    assert opened.library.slider.accessibleName() and opened.library.slider.toolTip()


def test_a_folder_called_sorted_is_read_and_skipped_copies_are_told(window, library):
    (library / "sorted").mkdir()
    (library / "copy" / "dune (1).epub").rename(library / "sorted" / "other.epub")
    window.open_folder(library)
    wait(lambda: window.scan_task is None)
    files = {f.name for b in window.session.books for f in b.files}
    assert "other.epub" in files and not window.toast.isVisible()
    settings.put_destination(library, library / "sorted")
    window.rescan()
    wait(lambda: window.scan_task is None)
    assert "“sorted” was not read" in window.toast.text.text() and window.toast.action.text() == "Details"


@pytest.mark.parametrize("sure", [True, False])
def test_corrections_that_cannot_be_saved_are_not_lost_in_silence(opened, monkeypatch, sure):
    def fail(*_):
        raise PermissionError(13, "Permission denied")

    asked = []
    monkeypatch.setattr(core, "save_corrections", fail)
    monkeypatch.setattr(window_module, "ask", lambda *a, **k: asked.append(a) or sure)
    opened.session.edit([book(opened, "Dune")], {"publisher": "Mine"})
    opened.session.save_now()
    wait(lambda: opened.session._saving is None)
    assert "Permission denied" in opened.toast.text.text()
    opened.rescan()
    assert (opened.scan_task is not None) is sure and len(asked) == 1
    if sure:
        wait(lambda: opened.scan_task is None)
        return
    assert book(opened, "Dune").publisher == "Mine"
    opened.close()
    assert opened.isVisible() and len(asked) == 2
    opened.session.discard_unsaved()


def test_doubtful_books_left_out_from_the_copy_page(opened):
    opened.organise_copy()
    plan = opened.organise.planning
    wait(lambda: plan.preview is not None)
    n = len(opened.session.books)
    opened.leave_doubtful_out()
    assert plan.go.text() == f"Copy {n - 1} books" and plan.doubt_actions.isHidden()
    opened.toast._run()
    assert plan.go.text() == f"Copy {n} books"


def test_the_window_gets_its_turn_while_work_is_done(app):
    assert sys.getswitchinterval() <= 0.001  # painting waited 5 ms at a time for the interpreter


def test_empty_folder_offers_another(window, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(window_module.QFileDialog, "getExistingDirectory", lambda *a: asked.append(a) or "")
    window.open_folder(tmp_path)
    wait(lambda: window.scan_task is None)
    window.library.empty.button.click()
    assert asked
