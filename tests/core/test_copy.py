"""The promises that matter: originals untouched, nothing overwritten, never half a book."""

import errno
import os
import random
import shutil
from pathlib import Path

import pytest
from helpers import snapshot

from ordenalibros.core import (
    PATTERNS,
    Book,
    Cancelled,
    CopyStatus,
    check_destination,
    copier,
    copy,
    find_duplicates,
    free_space,
    plan,
    space_needed,
    validate_pattern,
)
from ordenalibros.core.paths import MARKER
from ordenalibros.core.templates import safe_name, sort_name

S = CopyStatus


@pytest.fixture
def library(tmp_path):
    """Three books, one of them of several blocks, with an identical file repeated."""
    root = tmp_path / "libros"
    root.mkdir()
    big = random.Random(1).randbytes(3 * copier.BLOCK + 17)
    books = []
    for name, author, content in (
        ("a.epub", "Ana Ruiz", b"uno"),
        ("b.pdf", "Eva Paz", big),
        ("c.pdf", "Eva Paz", b"uno"),
    ):
        (root / name).write_bytes(content)
        os.utime(root / name, (1e9, 1e9))
        books.append(Book(name[0].upper(), author, files=[root / name], size=len(content)))
    return root, books, tmp_path / "salida"


def files(folder):
    """What there is in a folder, apart from the mark of our copies."""
    found = (p for p in folder.rglob("*") if not p.is_dir() and p.name != MARKER)
    return sorted(p.relative_to(folder).as_posix() for p in found)


def test_copy_is_exact_and_resumable(library):
    root, books, out = library
    before = snapshot(root)
    items = plan(books, out)
    needed = space_needed(items)
    seen = []
    report = copy(items, progress=seen.append)
    assert [i.status for i in items] == [S.COPIED] * 3
    assert files(out) == ["Ana Ruiz/a.epub", "Eva Paz/b.pdf", "Eva Paz/c.pdf"]
    assert all(i.source.read_bytes() == i.target.read_bytes() and i.target.stat().st_mtime == 1e9 for i in items)
    assert report.bytes_copied == needed == sum(b.size for b in books)
    assert (seen[-1].index, seen[-1].total, seen[-1].bytes_done, seen[-1].bytes_total) == (3, 3, needed, needed)
    assert [p.bytes_done for p in seen] == sorted(p.bytes_done for p in seen)
    copies = snapshot(out)
    again = plan(books, out)
    assert space_needed(again) == 0
    report = copy(again)
    assert (report.count(S.ALREADY_THERE), report.bytes_copied, report.cancelled) == (3, 0, False)
    assert (snapshot(out), snapshot(root)) == (copies, before)


def test_nothing_is_overwritten(library):
    root, books, out = library
    items = plan(books, out)
    items[0].target.parent.mkdir(parents=True)
    items[0].target.write_bytes(b"dos")  # same size, other content
    broken = items[1].target
    broken.parent.mkdir(parents=True)
    broken.symlink_to(out / "nowhere")
    copy(items)
    assert (out / "Ana Ruiz/a.epub").read_bytes() == b"dos"
    assert broken.is_symlink() and not (out / "nowhere").exists()
    assert [i.target.name for i in items[:2]] == ["a (2).epub", "b (2).pdf"]
    assert (items[0].status, items[0].target.read_bytes()) == (S.COPIED, b"uno")
    items = plan(books, out)
    copy(items)
    assert {i.status for i in items} == {S.ALREADY_THERE}  # the renamed copies are recognised too


def test_a_file_that_appears_at_the_last_moment_survives(library, monkeypatch):
    root, books, out = library
    items = plan(books[:1], out)
    real = copier.publish

    def late(temporary, target):
        if not os.path.exists(target):
            Path(target).write_bytes(b"de otro")
        real(temporary, target)

    monkeypatch.setattr(copier, "publish", late)
    items[0].target.parent.mkdir(parents=True)
    (out / "Ana Ruiz/a (2).epub").write_bytes(b"uno")
    copy(items)
    assert (out / "Ana Ruiz/a.epub").read_bytes() == b"de otro"
    assert items[0].status is S.ALREADY_THERE


@pytest.mark.parametrize("taken", [False, True])
def test_disks_without_hard_links(tmp_path, monkeypatch, taken):
    def link(a, b):
        raise OSError(errno.EPERM, "not supported")

    monkeypatch.setattr(os, "link", link)
    (tmp_path / "t").write_bytes(b"new")
    if taken:
        (tmp_path / "x").write_bytes(b"old")
        with pytest.raises(FileExistsError):
            copier.publish(str(tmp_path / "t"), str(tmp_path / "x"))
        assert (tmp_path / "x").read_bytes() == b"old"
    else:
        copier.publish(str(tmp_path / "t"), str(tmp_path / "x"))
        assert files(tmp_path) == ["x"]


def test_cancel_in_the_middle_of_a_file(library):
    root, books, out = library
    items = plan(books, out)
    state = {"bytes": 0}
    report = copy(items, progress=lambda p: state.update(bytes=p.bytes_done),
                  cancelled=lambda: (out / "Eva Paz").exists() and any((out / "Eva Paz").iterdir()))  # fmt: skip
    assert report.cancelled and not report.out_of_space
    assert files(out) == ["Ana Ruiz/a.epub"]  # no partial file, with a final name or without it
    assert [i.status for i in items] == [S.COPIED, S.PENDING, S.PENDING]
    assert copy(plan(books, out)).count(S.COPIED) == 2


def test_pause(library):
    _, books, out = library
    left = [3]

    def paused():
        left[0] -= 1
        return left[0] >= 0

    assert copy(plan(books, out), paused=paused).count(S.COPIED) == 3
    assert copy(plan(books, out / "x"), paused=lambda: True, cancelled=lambda: True).cancelled


def fail_with(monkeypatch, code, after=0):
    calls = [0]

    def fsync(fd):
        calls[0] += 1
        if calls[0] > after:
            raise OSError(code, "boom")

    monkeypatch.setattr(copier.os, "fsync", fsync)


def test_full_disk(library, monkeypatch):
    root, books, out = library
    before = snapshot(root)
    fail_with(monkeypatch, errno.ENOSPC, after=1)
    items = plan(books, out)
    report = copy(items)
    assert report.out_of_space and [i.status for i in items] == [S.COPIED, S.ERROR, S.PENDING]
    assert files(out) == ["Ana Ruiz/a.epub"] and snapshot(root) == before


def test_other_errors_do_not_stop_the_rest(library, monkeypatch):
    root, books, out = library
    items = plan(books, out)
    (root / "a.epub").unlink()
    report = copy(items)
    assert (items[0].status, items[0].detail) == (S.ERROR, "The original is no longer there")
    assert report.count(S.COPIED) == 2 and not report.cancelled


def test_unplugged_disk(library, monkeypatch):
    """The mount point may stay as an empty folder of the main disk: it must not be filled."""
    root, books, out = library
    items = plan(books, out)
    calls = [0]

    def lost(self):
        calls[0] += 1
        return calls[0] > 1

    monkeypatch.setattr(copier._Destination, "lost", lost)
    report = copy(items)
    assert report.destination_lost and [i.status for i in items] == [S.COPIED, S.ERROR, S.PENDING]
    assert files(out) == ["Ana Ruiz/a.epub"]


def test_destination_that_disappears(library):
    _, books, out = library
    watch = copier._Destination(out)
    assert not watch.lost()
    shutil.rmtree(out)
    assert watch.lost()


def test_wrong_copy_is_detected(library, monkeypatch):
    root, books, out = library
    real = copier.digest
    monkeypatch.setattr(copier, "digest", lambda p, *a, **k: "bad" if ".partial" in str(p) else real(p, *a, **k))
    items = plan(books, out)
    copy(items)
    assert {i.detail for i in items} == {"The copy did not match the original"} and files(out) == []


def test_links_cannot_lead_outside_the_destination(library):
    root, books, out = library
    out.mkdir()
    (out / "Ana Ruiz").symlink_to(root)
    before = snapshot(root)
    items = plan(books, out)
    copy(items)
    assert items[0].status is S.ERROR and snapshot(root) == before


def test_leftovers_of_a_power_cut_are_removed(library, monkeypatch):
    _, books, out = library
    (out / "Ana Ruiz").mkdir(parents=True)
    ours, theirs = out / "Ana Ruiz/.ordenalibros-1-2.partial", out / "Ana Ruiz/.otro.partial"
    ours.touch()
    theirs.touch()
    copy(plan(books[:1], out))
    assert ours.exists()  # recent: it might belong to another window
    monkeypatch.setattr(copier.time, "time", lambda: 9e9)
    copy(plan(books[:1], out))
    assert theirs.exists() and not ours.exists()


def test_duplicates(library):
    root, books, out = library
    items = plan(books, out)
    report = copy(items, skip_duplicates=True)
    assert report.count(S.DUPLICATE) == 1 and items[2].detail == "Same content as a.epub"
    (root / "d.pdf").write_bytes(b"dos")
    books.append(Book("D", files=[root / "d.pdf"]))
    phases = []
    groups = find_duplicates(books, lambda *a: phases.append(a))
    assert [sorted(p.name for p in g) for g in groups] == [["a.epub", "c.pdf"]]
    assert phases[-1] == ("duplicates", 3, 3)
    with pytest.raises(Cancelled):
        find_duplicates(books, cancelled=lambda: True)


def test_check_destination(library, tmp_path):
    root, _, out = library
    assert check_destination(root, out) is None and not out.exists()
    assert check_destination(root, root / "nueva") is None
    assert "itself" in check_destination(root, root)
    assert "contain" in check_destination(root, tmp_path)
    (tmp_path / "link").symlink_to(root)
    assert "itself" in check_destination(root, tmp_path / "link")
    assert "itself" in check_destination(tmp_path / "link", root)
    assert check_destination(root, root / "a.epub") == check_destination(root, root / "a.epub/x") != None  # noqa: E711
    if os.name == "posix" and os.geteuid():  # root and Windows ignore the mode
        out.mkdir(mode=0o500)
        assert check_destination(root, out / "x") == "You cannot write in the destination"
    assert free_space(tmp_path / "not/yet") > 0


# ------------------------------------------------------------------ patterns
def book(**changes):
    values = dict(title="Emma", author="Jane Austen", series="Classics", number="2", year="1815",
        genre="Romance", language="en",
                  files=[Path("/x/emma file.epub")]) | changes  # fmt: skip
    return Book(**values)


def where(b, pattern):
    (item,) = plan([b], Path("/out"), pattern)
    return item.target.relative_to("/out").as_posix()


@pytest.mark.parametrize(
    "pattern, missing, expected",
    [
        ("{author}/{series}/{number2} - {title}", (), "Jane Austen/Classics/02 - Emma.epub"),
        ("{author}/{series}/{number2} - {title}", ("number",), "Jane Austen/Classics/Emma.epub"),
        ("{author}/{series}/{number2} - {title}", ("series", "number"), "Jane Austen/Emma.epub"),
        ("{author}/{series}/{original}", ("author",), "_Unknown author/Classics/emma file.epub"),
        ("{author} - {title}", ("author",), "Emma.epub"),
        ("{title} ({year})", (), "Emma (1815).epub"),
        ("{title} ({year})", ("year",), "Emma.epub"),
        ("{title} ({series} {number})", ("number",), "Emma (Classics).epub"),
        ("{title} ({series} {number})", ("series",), "Emma (2).epub"),
        ("{title} ({series} {number})", ("series", "number"), "Emma.epub"),
        ("[{series} {number}] {title}", ("series", "number"), "Emma.epub"),
        ("[{series} {number}] {title}", (), "[Classics 2] Emma.epub"),
        ("Vol. {number} - {title}", (), "Vol. 2 - Emma.epub"),
        ("Vol. {number} - {title}", ("number",), "Emma.epub"),
        ("{author} - {series} - {number} - {title}", ("series", "number"), "Jane Austen - Emma.epub"),
        ("{author}, {year}, {title}", ("year",), "Jane Austen, Emma.epub"),
        ("{genre}/{language}/{title} {year}", ("genre", "language", "year"), "Emma.epub"),
        ("Books/{author_sort}/{title}", (), "Books/Austen, Jane/Emma.epub"),
    ],
)
def test_patterns(pattern, missing, expected):
    assert where(book(**dict.fromkeys(missing, "")), pattern) == expected


def test_presets_are_valid():
    for name, pattern in PATTERNS:
        assert name and validate_pattern(pattern) is None
        assert where(book(), pattern).endswith(".epub")


@pytest.mark.parametrize(
    "bad",
    ["", "  ", "/{title}", "{title}/", "a//{title}", "../{title}", "{author}/../{title}", "./{title}",
        "{nope}/{title}", "{title",
     "title}", "{author}", "{title}/{author}", "C:/{title}", "{author}\\{title}", "{title}?", "{}{title}", "x" * 301],
)  # fmt: skip
def test_bad_patterns(bad):
    assert validate_pattern(bad)
    with pytest.raises(ValueError):
        plan([book()], Path("/out"), bad)


@pytest.mark.parametrize(
    "evil", ["..", "../../etc", "/etc/passwd", "a/b", "a\\b", "...", "C:\\x", "a\x00b", "..\\..", "．．／x", "\u2024."]
)
def test_metadata_cannot_escape(evil):
    b = book(author=evil, series=evil, title=evil, files=[Path("/x/..  .epub")])
    for pattern in ("{author}/{series}/{title}", "{author}/{series}/{original}", "{title}"):
        target = Path(os.path.normpath(Path("/out") / where(b, pattern)))
        assert target.is_relative_to("/out") and target != Path("/out")
        assert ".." not in target.parts and len(target.relative_to("/out").parts) <= pattern.count("/") + 1


def test_safe_names():
    for given, safe in (("Dune: Parte 1?", "Dune - Parte 1"), ("AC/DC...", "AC-DC"), ("con", "_con"),
        ("NUL.txt", "_NUL.txt"),
                        ("..", "_"), ("../../x", "-..-x"), ('"a"', "'a'"), ("com¹", "_com¹")):  # fmt: skip
        assert safe_name(given) == safe
    assert len(safe_name("ñ" * 500, 400).encode()) <= 230


def test_targets_are_unique_ignoring_case():
    names = ("a/x.epub", "b/X.epub", "c/x.EPUB", "d/x.pdf")
    books = [
        book(title=t, author=a, files=[Path("/s") / n])
        for n, t, a in zip(names, "abcd", ("Eva", "EVA", "eva", "Eva"), strict=True)
    ]
    targets = [i.target.relative_to("/out").as_posix() for i in plan(books, Path("/out"), "{author}/{original}")]
    assert targets == ["Eva/x.epub", "Eva/X [2].epub", "Eva/x [3].EPUB", "Eva/x.pdf"]
    books = [book(title="Eva.epub", author="", files=[Path("/s/y.epub")]), book(title="Eva", author="")]
    folder = book(title="z", author="Eva.epub")
    targets = {i.target.as_posix().casefold() for i in plan([*books, folder], Path("/out"), "{author}/{title}")}
    assert len(targets) == 3
    clash = [book(title="Eva", series=""), book(title="z", series="Eva.epub")]
    assert where(clash[0], "{series}/{title}") == "Eva.epub"
    a, b = plan(clash, Path("/out"), "{series}/{title}")
    assert a.target not in b.target.parents and a.target.name == "Eva [2].epub"


def test_many_equal_names_are_fast():
    import time

    books = [book(files=[Path(f"/s/{i}/x.epub")]) for i in range(20000)]
    start = time.monotonic()
    for b in books:
        b.sizes = {b.files[0]: 1}
    assert len({i.target for i in plan(books, Path("/out"), "{title}")}) == 20000
    assert time.monotonic() - start < 8


def test_only_selected_books_and_long_names():
    long = book(title="t" * 500, author="ñ" * 300, files=[Path("/s") / ("n" * 240 + ".epub")])
    (item,) = plan([long, book(selected=False)], Path("/out"))
    assert all(len(p.encode()) <= 255 for p in item.target.parts) and item.target.suffix == ".epub"


def test_sort_name():
    for name, expected in (("Jane Austen", "Austen, Jane"), ("Gabriel García Márquez", "García Márquez, Gabriel"),
                           ("Ursula K. Le Guin", "Le Guin, Ursula K."), ("Homero", "Homero"),
                               ("Lope de Vega", "Vega, Lope de"),
                           ("J. R. R. Tolkien", "Tolkien, J. R. R."), ("Real Academia Nueva",
                               "Real Academia Nueva")):  # fmt: skip
        assert sort_name(name) == expected
