"""The favourite library on the first page, and keeping the open one up to date."""
import pytest
from PySide6.QtWidgets import QApplication
from window_helpers import book, select, wait

from ordenalibros import core
from ordenalibros.core import offline
from ordenalibros.gui import settings
from ordenalibros.selftest import _epub


@pytest.fixture
def disk(library, monkeypatch):
    monkeypatch.setattr(offline, "on_another_disk", lambda root: True)
    return library


def opens(window, folder):
    window.open_folder(folder)
    wait(lambda: window.scan_task is None)
    settle(window)


def settle(window):
    wait(lambda: window.updater.task is None and window.updater._ready is None and not window.keeper.saving)


def titles(window):
    return {b.title for b in window.session.books}


@pytest.fixture
def full_readings(monkeypatch):
    done, real = [], core.analyze
    monkeypatch.setattr(core, "analyze", lambda root, *a: done.append(root) or real(root, *a))
    return done


def test_opening_again_is_immediate_and_brings_what_is_new(window, disk, full_readings):
    opens(window, disk)
    assert len(full_readings) == 1
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    (disk / "emma.epub").unlink()
    opens(window, disk)
    assert len(full_readings) == 1  # only what is new was read
    assert {"Nova", "Emma"} <= titles(window)  # what is deleted stays
    assert "1 new book" in window.toast.text.text()
    assert {b.title for b in window.library.model.rows} == titles(window)
    assert not window.keeper.thumbnails.missing(window.session.books)
    assert {b.title for b in offline.load(disk).books} == titles(window)


def test_the_button_updates(window, disk):
    opens(window, disk)
    window.library.update_button.click()
    settle(window)
    assert "up to date" in window.toast.text.text()
    select(window, "Dune")
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    window.library.update_button.click()
    assert not window.library.update_button.isEnabled()
    settle(window)
    assert "Nova" in titles(window) and window.library.update_button.isEnabled()
    assert [b.title for b in window.library.selected()] == ["Dune"]


def test_it_looks_on_its_own_now_and_then(window, disk):
    opens(window, disk)
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    window.updater._timer.setInterval(20)
    wait(lambda: "Nova" in titles(window))


def test_looking_on_its_own_can_be_turned_off(window, disk):
    settings.put("auto_update", False)
    opens(window, disk)
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    window.updater.check()
    assert window.updater.task is None
    window.update_library()
    settle(window)
    assert "Nova" in titles(window)


def test_a_library_that_is_not_saved_is_updated_too(window, library):
    settings.put("keep_library", False)
    opens(window, library)
    assert not offline.saved(library)
    _epub(library / "nova.epub", "Nova", "Samuel Delany")
    window.update_library()
    settle(window)
    assert "Nova" in titles(window) and not offline.saved(library)


def test_it_looks_when_the_disk_is_back(window, disk):
    opens(window, disk)
    away = disk.with_name("unplugged")
    wait(lambda: window.store.idle() and not window.keeper._look)
    disk.rename(away)
    window.keeper.look()
    wait(lambda: not window.keeper.connected)
    window.update_library()
    settle(window)
    assert "not available" in window.toast.text.text() and len(window.session.books) == 5
    _epub(away / "nova.epub", "Nova", "Samuel Delany")
    away.rename(disk)
    window.keeper.look()
    wait(lambda: "Nova" in titles(window))


def test_the_list_does_not_change_while_the_user_types(window, disk):
    window.updater._wait.setInterval(20)
    opens(window, disk)
    select(window, "Dune")
    window.activateWindow()
    field = window.library.panel.editor.fields["publisher"]
    field.setFocus()
    if not window.library.typing():
        pytest.skip("this system gives no focus to the window")
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    window.updater.check()
    for _ in range(20):
        QApplication.processEvents()
    assert "Nova" not in titles(window)
    window.library.active_view().setFocus()
    wait(lambda: "Nova" in titles(window))


def test_corrections_and_undo_survive_an_update(window, disk):
    opens(window, disk)
    window.session.edit([book(window, "Dune")], {"series": "Arrakis"})
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    (disk / "more").mkdir()
    (disk / "dune.epub").rename(disk / "more" / "dune.epub")
    window.update_library()
    settle(window)
    assert book(window, "Dune").series == "Arrakis"
    window.session.flush()
    opens(window, disk)
    assert book(window, "Dune").series == "Arrakis"


def test_another_disk_in_the_same_place_is_not_believed(window, disk):
    for i in range(40):
        (disk / f"Story number {i} of many.txt").write_text(f"story {i}")
    opens(window, disk)
    n = len(window.session.books)
    for f in [f for f in disk.rglob("*") if f.is_file()]:
        f.unlink()
    _epub(disk / "nova.epub", "Nova", "Samuel Delany")
    window.updater.check()
    settle(window)
    assert len(window.session.books) == n and window.toast.action.text() == "Update"
    window.toast._run()
    settle(window)
    assert len(window.session.books) == n + 1


def test_deleted_books_stay_and_say_so(window, disk):
    opens(window, disk)
    before = titles(window)
    (disk / "emma.epub").unlink()
    window.update_library()
    settle(window)
    assert titles(window) == before and "up to date" in window.toast.text.text()
    select(window, "Emma")
    window.library._open_first_file(window.library.active_view().currentIndex())
    assert "stays in your library" in window.toast.text.text()
    window.rescan()
    wait(lambda: window.scan_task is None)
    settle(window)
    assert titles(window) == before


def test_the_favourite_is_shown_first_and_large(window, disk, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    _epub(other / "nova.epub", "Nova", "Samuel Delany")
    assert window.welcome.library is None
    opens(window, disk)
    opens(window, other)
    window.home.click()
    page = window.welcome
    assert window.pages.currentWidget() is page
    assert page.library.path == str(other) and not page.library.favourite  # the last one, until one is chosen
    page.recent.itemAt(0).widget().star.click()
    wait(lambda: page.library.favourite)
    assert page.library.path == str(disk) and settings.favourite() == str(disk)
    assert page.library.count() == "5 books · 3 authors"
    assert not page.library.grab().isNull()
    assert page.library.star.geometry().right() == page.library.width() - 11
    page.library.click()
    wait(lambda: window.scan_task is None and window.session.root == disk)
    settle(window)
    window.home.click()
    page.library.star.click()
    wait(lambda: not page.library.favourite)
    assert settings.favourite() == ""
