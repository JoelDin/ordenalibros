"""Bringing a known library up to date by reading only what is new."""

import os

import pytest
from helpers import epub, pdf

from ordenalibros.core import analyze, apply_edit, offline, refresh, save_corrections
from ordenalibros.core.model import Cancelled


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "disk"
    folder.mkdir()
    epub(folder / "Marea.epub", "Marea", "Marta Vidal")
    epub(folder / "Bruma.epub", "Bruma", "Marta Vidal")
    pdf(folder / "Torre - Marta Vidal.pdf")
    return folder


def again(root, books, keep=False):
    changes = refresh.look(root, books)
    return refresh.apply(books, refresh.refresh(changes, books, keep)), changes


def facts(books):
    return [{k: v for k, v in vars(b).items() if k not in ("_uid", "edited")} for b in books]


def test_nothing_new(root):
    books = analyze(root).books
    assert not refresh.look(root, books)


def test_the_result_is_the_same_as_reading_everything(root):
    books = analyze(root, keep=True).books
    epub(root / "Niebla.epub", "Niebla", "Marta Vidal")
    epub(root / "Faro.epub", "Faro", "Iker Soto")
    now, changes = again(root, books, keep=True)
    assert len(changes.read) == 2 and not changes.gone and not changes.missing
    everything = analyze(root).books
    assert facts(now) == facts(everything)
    assert facts(offline.load(root).books) == facts(everything)
    assert len({b.uid for b in now}) == len(now)
    assert not refresh.look(root, now)


def test_the_books_that_were_there_are_the_same_objects(root):
    books = analyze(root).books
    marea = next(b for b in books if b.title == "Marea")
    pdf(root / "Marea - Marta Vidal.pdf")
    now, _ = again(root, books)
    assert next(b for b in now if b.title == "Marea") is marea
    assert marea.formats == ["EPUB", "PDF"] and marea.size == sum(f.stat().st_size for f in marea.files)
    (root / "Marea.epub").unlink()
    now, _ = again(root, now)
    assert marea in now and marea.formats == ["EPUB", "PDF"]


def test_a_changed_book_is_read_again_and_keeps_what_the_user_typed(root):
    books = analyze(root, keep=True).books
    bruma = next(b for b in books if b.title == "Bruma")
    apply_edit(bruma, {"series": "Nieblas"})
    save_corrections(root, books)
    epub(root / "Bruma.epub", "Bruma del norte", "Marta Vidal")
    now, _ = again(root, books, keep=True)
    new = next(b for b in now if b.title == "Bruma del norte")
    assert new.series == "Nieblas" and "series" in new.edited
    assert next(b for b in offline.load(root, corrected=False).books if b.title == new.title).series == ""


def test_a_moved_book_keeps_what_the_user_typed(root):
    books = analyze(root).books
    bruma = next(b for b in books if b.title == "Bruma")
    apply_edit(bruma, {"publisher": "Mar"})
    bruma.selected = False
    (root / "Vidal").mkdir()
    (root / "Bruma.epub").rename(root / "Vidal" / "Bruma.epub")
    changes = refresh.look(root, books)
    update = refresh.refresh(changes, books)
    now = refresh.apply(books, update)
    new = next(b for b in now if b.title == "Bruma")
    assert new.publisher == "Mar" and not new.selected and new.files == [root / "Vidal" / "Bruma.epub"]
    assert update.added == 0 and len(now) == len(books)


def test_the_clock_of_a_fat_disk(root):
    books = analyze(root).books
    for f in root.iterdir():
        t = f.stat().st_mtime
        os.utime(f, (t, t + 3600))  # summer time
    assert not refresh.look(root, books)
    os.utime(root / "Marea.epub", (1e9 + 77, 1e9 + 77))
    assert refresh.look(root, books).read == [root / "Marea.epub"]


def test_a_library_saved_by_the_first_version(root):
    books = analyze(root).books
    for b in books:
        b.times = {}
    assert not refresh.look(root, books)


def test_a_folder_that_cannot_be_read_is_not_empty(root):
    (root / "sub").mkdir()
    epub(root / "sub" / "Faro.epub", "Faro", "Iker Soto")
    books = analyze(root).books
    from ordenalibros.core.scan import find_books

    found = find_books(root)
    found.books = [x for x in found.books if x[0].parent == root]
    assert refresh.compare(root, books, found).missing == [root / "sub" / "Faro.epub"]
    found.unread = [str(root / "sub")]
    assert not refresh.compare(root, books, found).missing


def test_unplugged(root, tmp_path):
    books = analyze(root).books
    root.rename(tmp_path / "away")
    with pytest.raises(offline.Disconnected):
        refresh.look(root, books)
    root.mkdir()  # just the place where the disk goes
    with pytest.raises(offline.Disconnected):
        refresh.look(root, books)


def test_another_disk_in_the_same_place(root, tmp_path):
    from ordenalibros.core import Book
    from ordenalibros.core.scan import Found

    books = [Book(str(i), files=[root / f"{i}.epub"], sizes={root / f"{i}.epub": i}) for i in range(100)]
    others = [(root / f"other {i}.epub", 1000 + i) for i in range(30)]
    assert refresh.compare(root, books, Found(others)).suspicious
    assert not refresh.compare(root, books, Found([(root / "1.epub", 1), *others])).suspicious
    assert not refresh.compare(root, books, Found([]))  # nothing to add


def titles(books):
    return sorted(b.title for b in books)


def test_deleted_books_stay(root):
    books = analyze(root, keep=True).books
    (root / "Bruma.epub").unlink()
    assert not refresh.look(root, books)
    epub(root / "Faro.epub", "Faro", "Iker Soto")
    now, _ = again(root, books, keep=True)
    assert titles(now) == ["Bruma", "Faro", "Marea", "Torre"]
    assert titles(offline.load(root).books) == titles(now)


def test_reading_everything_again_loses_nothing(root):
    pdf(root / "Marea - Marta Vidal.pdf")
    books = analyze(root, keep=True).books
    bruma = next(b for b in books if b.title == "Bruma")
    apply_edit(bruma, {"series": "Nieblas"})
    save_corrections(root, books)
    (root / "Bruma.epub").unlink()
    (root / "Marea - Marta Vidal.pdf").unlink()
    (root / "sub").mkdir()
    (root / "Torre - Marta Vidal.pdf").rename(root / "sub" / "Torre - Marta Vidal.pdf")
    for _ in range(2):
        now = analyze(root, keep=True).books
        assert titles(now) == ["Bruma", "Marea", "Torre"]
        assert next(b for b in now if b.title == "Bruma").series == "Nieblas"
        assert next(b for b in now if b.title == "Marea").formats == ["EPUB", "PDF"]
        assert titles(offline.load(root).books) == titles(now)
    for f in [*root.glob("*.epub"), *root.glob("sub/*.pdf")]:
        f.unlink()
    assert titles(analyze(root, keep=True).books) == ["Bruma", "Marea", "Torre"]


@pytest.mark.parametrize("everything", [False, True])
@pytest.mark.parametrize("name", ["Bruma.epub", "Bruma - otra vez.epub"])
def test_a_deleted_book_that_comes_back_is_not_repeated(root, everything, name):
    books = analyze(root, keep=True).books
    (root / "Bruma.epub").unlink()
    now, _ = again(root, books, keep=True)
    (root / "sub").mkdir()
    epub(root / "sub" / name, "Bruma", "Marta Vidal")
    os.utime(root / "sub" / name, (1e9, 1e9))
    now = analyze(root, keep=True).books if everything else again(root, now, keep=True)[0]
    assert titles(now) == ["Bruma", "Marea", "Torre"]
    assert next(b for b in now if b.title == "Bruma").files == [root / "sub" / name]


def test_only_what_is_there_is_copied(root, tmp_path):
    from ordenalibros.core import plan, present

    items = plan(analyze(root).books, tmp_path / "out")
    (root / "Bruma.epub").unlink()
    assert len(present(root, items)) == 2
    root.rename(tmp_path / "away")
    assert present(root, items) == items


def test_cancelled(root):
    books = analyze(root).books
    epub(root / "Faro.epub", "Faro", "Iker Soto")
    with pytest.raises(Cancelled):
        refresh.refresh(refresh.look(root, books), books, cancelled=lambda: True)
