"""Seeing and using the library when its disk is not connected."""
import pytest
from PySide6.QtGui import QImage
from window_helpers import book, select, wait

from ordenalibros import core
from ordenalibros.core import offline
from ordenalibros.gui import settings
from ordenalibros.selftest import _pdf


@pytest.fixture
def disk(library, monkeypatch):
    """The library as if it were on an external disk, with one real cover."""
    monkeypatch.setattr(offline, "on_another_disk", lambda root: True)
    _pdf(library / "cover.pdf")
    return library


def read(window, folder):
    window.open_folder(folder)
    wait(lambda: window.scan_task is None)
    wait(lambda: not window.keeper.saving)


def unplug(window, folder):
    wait(lambda: window.store.idle() and not window.keeper._look)  # Windows does not rename a folder in use
    away = folder.with_name("unplugged")
    folder.rename(away)
    return away


def plug(away, folder):
    away.rename(folder)


def facts(window):
    return sorted((b.title, b.author, b.series, b.size, [f.name for f in b.files]) for b in window.session.books)


def test_the_library_opens_without_its_disk(window, disk):
    read(window, disk)
    before = facts(window)
    unplug(window, disk)
    window.open_folder(disk)
    wait(lambda: window.scan_task is None)
    assert window.pages.currentWidget() is window.library
    assert facts(window) == before
    assert not window.keeper.connected and window.library.disk_bar.isVisible()
    # search, filters and statistics work the same
    window.search.setText("austen")
    wait(lambda: {b.author for b in window.library.model.rows} == {"Jane Austen"})
    window.show_page(window.statistics)
    window.show_page(window.library)


def test_covers_are_seen_without_the_disk(window, disk):
    read(window, disk)
    unplug(window, disk)
    window.keeper.look()
    wait(lambda: not window.keeper.connected)
    b = next(b for b in window.session.books if any(f.name == "cover.pdf" for f in b.files))
    window.store.get(b, 168, 1.0)
    wait(window.store.idle)
    wait(lambda: window.store.get(b, 168, 1.0) is not None)
    assert b.uid not in window.store._bare
    image = QImage.fromData(window.keeper.thumbnails.get(b))
    assert 0 < image.height() <= 200


def test_corrections_made_without_the_disk_are_there_when_it_is_back(window, disk):
    read(window, disk)
    away = unplug(window, disk)
    window.open_folder(disk)
    wait(lambda: window.scan_task is None)
    window.session.edit([book(window, "Dune")], {"series": "Arrakis"})
    assert window.session.flush() == ""
    window.open_folder(disk)  # still without the disk
    wait(lambda: window.scan_task is None)
    assert book(window, "Dune").series == "Arrakis"
    plug(away, disk)
    read(window, disk)
    assert window.keeper.connected and book(window, "Dune").series == "Arrakis"


def test_what_needs_the_disk_says_so(window, disk, monkeypatch):
    opened = []
    monkeypatch.setattr("ordenalibros.gui.library.open_path", opened.append)
    read(window, disk)
    away = unplug(window, disk)
    select(window, "Dune")
    window.library._open_first_file(window.library.shelves.currentIndex())
    assert not opened and window.toast.isVisible()
    window.toast.hide()
    window.organise_copy()
    assert window.pages.currentWidget() is window.library and window.toast.isVisible()
    window.library.find_duplicates()
    assert window.library._duplicates_task is None
    plug(away, disk)
    window.keeper.look()
    wait(lambda: window.keeper.connected)
    window.library._open_first_file(window.library.shelves.currentIndex())
    assert len(opened) == 1


def test_the_disk_coming_and_going_is_noticed(window, disk):
    window.keeper._timer.setInterval(20)
    read(window, disk)
    assert not window.library.disk_bar.isVisible()
    away = unplug(window, disk)
    wait(lambda: window.library.disk_bar.isVisible())
    plug(away, disk)
    wait(lambda: not window.library.disk_bar.isVisible())


def test_covers_left_halfway_are_finished_when_the_disk_is_back(window, disk, monkeypatch):
    real = offline.keep_covers

    def unplugged(*_, **__):
        raise offline.Disconnected

    monkeypatch.setattr(offline, "keep_covers", unplugged)
    read(window, disk)
    assert window.keeper.thumbnails.missing(window.session.books)
    monkeypatch.setattr(offline, "keep_covers", real)
    away = unplug(window, disk)
    window.keeper.look()
    wait(lambda: not window.keeper.connected)
    plug(away, disk)
    window.keeper.look()
    wait(lambda: window.keeper.connected)
    wait(lambda: not window.keeper.saving)
    assert not window.keeper.thumbnails.missing(window.session.books)


def test_an_empty_mount_point_does_not_replace_the_library(window, disk):
    read(window, disk)
    n = len(window.session.books)
    unplug(window, disk)
    disk.mkdir()
    read(window, disk)
    assert len(window.session.books) == n and not window.keeper.connected


def test_exports_work_without_the_disk(window, disk, tmp_path):
    read(window, disk)
    unplug(window, disk)
    for kind, (_, suffix) in core.EXPORTERS.items():
        core.export(tmp_path / f"list{suffix}", window.session.books, kind, disk)
    assert "data:image/webp;base64," in (tmp_path / "list.html").read_text(encoding="utf-8")


def test_a_damaged_copy_is_explained(window, disk):
    read(window, disk)
    unplug(window, disk)
    offline._path(disk, ".library").write_bytes(b"nonsense")
    window.open_folder(disk)
    wait(lambda: window.scan_task is None)
    assert "cannot be used" in window.toast.text.text()


def test_turning_it_off_deletes_what_was_saved(window, disk):
    read(window, disk)
    assert offline.space_used()
    window.keep_library(False)
    assert offline.space_used() == 0 and window.session.books
    read(window, disk)
    assert offline.space_used() == 0
    settings.put("keep_library", True)


def test_only_the_list_is_saved_of_a_library_on_this_computer(window, library, monkeypatch):
    monkeypatch.setattr(offline, "on_another_disk", lambda root: False)
    read(window, library)
    assert offline.saved(library) and not offline._path(library, ".covers").exists()
    assert not window.library.disk_bar.isVisible()


def test_the_welcome_page_tells_which_folders_are_saved(window, disk):
    read(window, disk)
    unplug(window, disk)
    window.show_page(window.welcome)
    assert window.welcome.library.saved


def test_the_language_can_change_without_the_disk(window, disk):
    read(window, disk)
    unplug(window, disk)
    window.keeper.look()
    wait(lambda: not window.keeper.connected)
    window.change_language("es")
    wait(window.library.disk_bar.isVisible)
    assert window.library.disk_bar.text.text() == "El disco no está conectado"
