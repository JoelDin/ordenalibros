"""The small copy of a library, to see it without its disk."""
import os
import sys

import pytest
from helpers import epub, pdf

from ordenalibros.core import analyze, apply_edit, offline, save_corrections


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "disk"
    folder.mkdir()
    epub(folder / "Marea.epub", "Marea", "Marta Vidal")
    pdf(folder / "Torre - Marta Vidal.pdf")
    return folder


def same(a, b):
    def facts(books):
        return [{k: v for k, v in vars(x).items() if k != "_uid"} for x in books]

    return facts(a) == facts(b)


def test_everything_comes_back(root):
    result = analyze(root, keep=True)
    assert result.kept and offline.saved(root)
    copy = offline.load(root)
    assert copy.from_memory and copy.root == result.root and same(copy.books, result.books)


def test_nothing_is_kept_unless_asked(root):
    assert not analyze(root).kept and not offline.saved(root) and offline.load(root) is None


def test_the_copy_does_not_include_corrections(root):
    """Or forgetting them without the disk would be impossible."""
    result = analyze(root, keep=True)
    old = result.books[0].series
    apply_edit(result.books[0], {"series": "Mareas"})
    save_corrections(root, result.books)
    assert analyze(root, keep=True).restored == 1
    assert offline.load(root).books[0].series == "Mareas"
    from ordenalibros.core import forget_corrections

    forget_corrections(root)
    assert offline.load(root).books[0].series == old


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux allows any bytes in a name")
def test_names_in_an_odd_encoding(root):
    with open(os.fsencode(root) + b"/M\xe1rea vieja.txt", "wb") as f:
        f.write(b"text")
    result = analyze(root, keep=True)
    assert same(offline.load(root).books, result.books)
    assert all(f.exists() for b in offline.load(root).books for f in b.files)


def test_thumbnails(root):
    books = analyze(root).books
    t = offline.Thumbnails(root)
    assert t.missing(books) == books
    t.put(books[0], b"picture")
    t.put(books[1], None)
    t.close()
    t = offline.Thumbnails(root)
    assert t.missing(books) == [] and t.get(books[0]) == b"picture" and t.get(books[1]) is None
    t.prune(books[1:])
    assert t.missing(books) == books[:1] and t.get(books[0]) is None
    t.close()


def test_the_same_cover_is_kept_once(root):
    books = analyze(root).books
    t = offline.Thumbnails(root)
    for b in books:
        t.put(b, b"x" * 200_000)
    t.close()
    assert t.path.stat().st_size < 400_000


def test_damaged_thumbnails_start_again(root):
    books = analyze(root).books
    t = offline.Thumbnails(root)
    t.path.parent.mkdir(parents=True, exist_ok=True)
    t.path.write_bytes(b"this is not a database at all" * 100)
    assert t.missing(books) == books and t.put(books[0], b"picture") and t.get(books[0]) == b"picture"
    t.close()


def test_unplugged_while_saving_covers(root, tmp_path):
    books = analyze(root).books
    root.rename(tmp_path / "away")
    t = offline.Thumbnails(root)
    with pytest.raises(offline.Disconnected):
        offline.keep_covers(t, books, lambda image: image, 200)
    assert len(t.missing(books)) == len(books)  # nobody concluded that they have no cover
    t.close()
