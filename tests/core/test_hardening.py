"""Hostile files, hostile folders and bad luck."""

import json
import os
import sys
import unicodedata
import zipfile
from pathlib import Path

import pytest
from helpers import CONTAINER, epub, pdf, snapshot

from ordenalibros.core import Book, CopyStatus, analyze, apply_edit, copier, copy, plan, save_corrections, workers
from ordenalibros.core import corrections as memory
from ordenalibros.core.paths import MARKER, extended
from ordenalibros.core.readers import read
from ordenalibros.core.scan import find_books
from ordenalibros.core.text import key


def book(path, title="T", author="Ana Ruiz", content=b"uno"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return Book(title, author, files=[path], size=len(content))


# ------------------------------------------------------------------ copying
def test_a_link_in_the_destination_creates_nothing_outside(tmp_path):
    b = book(tmp_path / "l/a.epub")
    b.series = "Serie"
    for target in ("elsewhere", "missing"):
        out = tmp_path / f"out-{target}"
        out.mkdir()
        (tmp_path / "elsewhere").mkdir(exist_ok=True)
        (out / "Ana Ruiz").symlink_to(tmp_path / target)
        items = plan([b], out)
        copy(items)
        assert items[0].status is CopyStatus.ERROR and "leads outside" in items[0].detail
    assert not list((tmp_path / "elsewhere").iterdir()) and not (tmp_path / "missing").exists()


@pytest.mark.parametrize("change", ["shorter", "longer", "same size"])
def test_an_original_that_changes_while_copying_is_not_a_copy(tmp_path, change):
    b = book(tmp_path / "l/a.epub", content=b"a" * (3 * copier.BLOCK))
    source = b.files[0]
    changed = []

    def progress(p):
        if p.bytes_done and not changed:
            changed.append(1)
            with open(source, "r+b") as f:
                if change == "shorter":
                    f.truncate(copier.BLOCK + 5)
                else:
                    f.seek(0, 2 if change == "longer" else 0)
                    f.write(b"other")
            os.utime(source, (5, 5))

    items = plan([b], tmp_path / "out")
    original = copier.time.monotonic
    ticks = iter(range(10**6))
    copier.time.monotonic = lambda: next(ticks)  # so that progress is told at every block
    try:
        copy(items, progress=progress)
    finally:
        copier.time.monotonic = original
    assert changed and items[0].status is CopyStatus.ERROR and "changed" in items[0].detail
    assert [p.name for p in (tmp_path / "out").rglob("*") if p.is_file()] == [MARKER]


def test_a_copy_that_is_in_place_counts_even_if_the_temporary_stays(tmp_path, monkeypatch):
    b = book(tmp_path / "l/a.epub")
    real = os.unlink

    def unlink(path, *args, **kwargs):
        if str(path).endswith(".partial"):
            raise PermissionError(13, "an antivirus has it open")
        real(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", unlink)
    items = plan([b], tmp_path / "out")
    copy(items)
    assert items[0].status is CopyStatus.COPIED and items[0].target.read_bytes() == b"uno"


def test_awkward_names_survive_the_whole_trip(tmp_path):
    """Case, accent forms, reserved names, endings that Windows drops, long names and names in no encoding."""
    root = tmp_path / "l"
    names = [b"CON.epub", b"aux .epub", b"nul.tar.epub", b"x...epub", b"-rf.epub"]
    names += [unicodedata.normalize(form, "ñandú.epub").encode() for form in ("NFC", "NFD")]
    names += [
        b"Book.epub",
        b"BOOK.epub",
        b"\xff\xfe\xfa.epub",
        "ñ".encode() * 120 + b".epub",
        b"a\nb.epub",
        b"-rf.epub",
    ]
    names += [b"COM1.epub", b" lead.epub", b"a:b*c?.epub", b'q"<>|.epub', b"..hid.EPUB", b"back\\slash.epub"]
    os.makedirs(root)
    for i, name in enumerate(names):
        try:
            with open(os.path.join(os.fsencode(root), name), "wb") as f:
                f.write(b"%d" % i)
        except (OSError, ValueError):
            pass  # Windows and macOS refuse some of these names, or take two of them for the same
    before = snapshot(root)
    found = analyze(root).books
    out = tmp_path / "out"
    items = plan(found, out)
    report = copy(items)
    assert report.count(CopyStatus.COPIED) == len(items)
    assert len(items) == sum(not n.startswith(".") for n in os.listdir(root)) >= 8  # «..hid» is hidden
    for i in items:
        assert i.target.read_bytes() == i.source.read_bytes() and out in i.target.parents
        relative = i.target.relative_to(out)
        for part in relative.parts:
            assert not part.endswith((".", " ")) and len(part.encode()) <= 255 and part.isprintable()
            assert not set(part) & set('<>:"|?*\\') and part.split(".")[0].strip().upper() not in ("CON", "AUX", "COM1")
    assert len({copier._fold(str(i.target)) for i in items}) == len(items)
    assert snapshot(root) == before
    assert copy(plan(found, out)).count(CopyStatus.ALREADY_THERE) == len(items)


def test_books_of_the_user_in_the_destination_stay(tmp_path):
    b = book(tmp_path / "l/a.epub")
    out = tmp_path / "out"
    book(out / "Ana Ruiz/a.epub", content=b"mine")
    (out / "Ana Ruiz/a (2).epub").symlink_to(tmp_path / "nowhere")
    items = plan([b], out)
    copy(items)
    assert items[0].target.name == "a (3).epub" and (out / "Ana Ruiz/a.epub").read_bytes() == b"mine"
    assert (out / "Ana Ruiz/a (2).epub").is_symlink() and not (tmp_path / "nowhere").exists()
    assert not (out / MARKER).exists()  # a folder with the user's books must not disappear from the scans


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a normal user")
def test_unreadable_original(tmp_path):
    b, c = book(tmp_path / "l/a.epub"), book(tmp_path / "l/b.epub")
    b.files[0].chmod(0)
    items = plan([b, c], tmp_path / "out")
    copy(items)
    assert [i.status for i in items] == [CopyStatus.ERROR, CopyStatus.COPIED]
    assert not list((tmp_path / "out").rglob("*.partial"))


# ------------------------------------------------------------------ earlier copies
def test_earlier_copies_are_recognised(tmp_path):
    root = tmp_path / "l"
    book(root / "a.epub")
    out = root / "sorted"
    result = analyze(root)
    assert len(result.books) == 1 and result.skipped == []
    copy(plan(result.books, out))
    again = analyze(root)
    assert len(again.books) == 1 and again.books[0].files == [root / "a.epub"] and again.skipped == [out]
    assert len(analyze(out).books) == 1  # but it can be opened as a library
    copy(plan(result.books, out))
    assert json.loads((out / MARKER).read_text())["app"] == "OrdenaLibros"


@pytest.mark.parametrize("content", ["", "{", "[]", '{"app": "other"}', "[" * 5000, "link"])
def test_a_false_marker_hides_nothing(tmp_path, content):
    book(tmp_path / "l/mine/a.epub")
    marker = tmp_path / "l/mine" / MARKER
    if content == "link":
        (tmp_path / "real").write_text('{"app": "OrdenaLibros"}')
        marker.symlink_to(tmp_path / "real")
    else:
        marker.write_text(content)
    found = find_books(tmp_path / "l")
    assert len(found.books) == 1 and not found.skipped


def test_exclude_takes_one_folder_or_several(tmp_path):
    for name in "abc":
        book(tmp_path / name / "x.epub")
    a, b = tmp_path / "a", tmp_path / "b"
    assert [len(find_books(tmp_path, x).books) for x in (None, a, str(a), [], [a, b], iter([a, tmp_path / "no"]))] == [
        3, 2, 2, 3, 1, 2,
    ]  # fmt: skip
    assert find_books(tmp_path, [a, b]).skipped == [a, b]


# ------------------------------------------------------------------ remembering corrections
def test_damaged_corrections_are_kept_aside(tmp_path):
    root = tmp_path / "l"
    b = book(root / "a.epub")
    file = memory._file(root)
    file.parent.mkdir(parents=True)
    file.write_text("[" * 100_000)
    assert analyze(root).restored == 0
    apply_edit(b, {"title": "New"})
    b.sizes = {b.files[0]: 3}
    save_corrections(root, [b])
    assert file.with_suffix(".damaged").read_text().startswith("[[") and analyze(root).books[0].title == "New"


def test_corrections_that_cannot_be_read_are_not_replaced(tmp_path, monkeypatch):
    b = book(tmp_path / "l/a.epub")
    apply_edit(b, {"title": "New"})
    save_corrections(tmp_path / "l", [b])
    before = memory._file(tmp_path / "l").read_bytes()

    def fail(*args, **kwargs):
        raise PermissionError(13, "no")

    with monkeypatch.context() as m:
        m.setattr(Path, "read_text", fail)
        with pytest.raises(OSError):
            save_corrections(tmp_path / "l", [])
    assert memory._file(tmp_path / "l").read_bytes() == before


def test_tampered_corrections_cannot_escape(tmp_path):
    root = tmp_path / "l"
    book(root / "a.epub")
    file = memory._file(root)
    file.parent.mkdir(parents=True)
    evil = {"title": "../../../x", "author": "/etc", "series": "..", "files": ["/etc/passwd"], "selected": False}
    file.write_text(json.dumps({"files": {"a.epub|3": evil}}))
    (b,) = analyze(root).books
    assert b.files == [root / "a.epub"] and b.selected
    (item,) = plan([b], tmp_path / "out", "{author}/{series}/{title}")
    assert tmp_path / "out" in Path(os.path.normpath(item.target)).parents


# ------------------------------------------------------------------ reading
def _epub(path, opf, body="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/c.opf", opf)
        z.writestr("OEBPS/a.xhtml", body)
    return str(path)


def test_absurd_metadata_does_not_reach_the_program(tmp_path):
    meta = "<title>" + "x " * 10**6 + "</title>" + "<creator>Ana Ruiz</creator>" * 10**4
    meta += "<publisher>" + "p" * 10**6 + "</publisher>"
    data = read(_epub(tmp_path / "a.epub", f"<package>{meta}</package>"))
    assert data["title"].startswith("x x") and len(repr(data)) < 20_000


def test_entities_do_not_expand(tmp_path):
    entities = '<!ENTITY a "ha">' + "".join(
        f'<!ENTITY {chr(98 + i)} "{f"&{chr(97 + i)};" * 10}">'.replace("'", "") for i in range(9)
    )
    data = read(_epub(tmp_path / "a.epub", f"<!DOCTYPE l [{entities}]><package><title>&j;</title></package>"))
    assert len(repr(data)) < 5000


def test_endless_fb2_is_not_read_whole(tmp_path):
    path = tmp_path / "a.fb2"
    with open(path, "wb") as f:
        f.write(b"<FictionBook><description><title-info><book-title>")
        f.truncate(3 << 30)  # takes no room on the disk
    assert "error" in read(str(path))


@pytest.mark.skipif(sys.platform != "linux", reason="the limit is only set on Linux")
def test_memory_of_the_helpers_is_limited():
    results = {}
    workers.run(_greedy, ["a"], results.__setitem__, processes=1, timeout=30)
    assert results == {"a": {"ok": "MemoryError"}}


def _greedy(_):
    try:
        return {"ok": len(bytearray(3 << 30))}
    except MemoryError:
        return {"ok": "MemoryError"}


def test_unusual_but_honest_files(tmp_path):
    p = pdf(tmp_path / "a.pdf", "hola", title="Faro")
    (tmp_path / "b.pdf").write_bytes(b"\r\n\r\n" + p.read_bytes())
    assert read(str(tmp_path / "b.pdf"))["title"] == "Faro"
    (tmp_path / "c.txt").write_bytes("Título: El faro\nAutora: Ana Ruiz\n".encode("utf-16"))
    assert read(str(tmp_path / "c.txt"))["title"] == "El faro"
    (tmp_path / "d.mobi").write_bytes(b"")
    assert "error" in read(str(tmp_path / "d.mobi"))


def test_name_only_books_are_at_least_proposed(tmp_path):
    epub(tmp_path / "Calderón de la Barca - La vida es sueño.epub", "Unknown", "Unknown")
    epub(tmp_path / "x/Dracula.epub", "Dracula", "Bram Stoker")
    pdf(tmp_path / "dracula-stoker.pdf", "", title="Dracula", author="Bram Stoker")
    found = {key(b.title): b for b in analyze(tmp_path).books}
    assert set(found) == {"lavidaessueno", "dracula"}
    assert found["lavidaessueno"].author == "Calderón de la Barca" and found["lavidaessueno"].needs_review
    assert found["dracula"].formats == ["EPUB", "PDF"]


def test_long_windows_paths():
    long = "x" * 250
    assert extended("C:\\a") == "C:\\a" and extended(f"C:\\{long}") == f"\\\\?\\C:\\{long}"
    assert extended(f"\\\\nas\\books\\{long}") == f"\\\\?\\UNC\\nas\\books\\{long}"
    assert extended(f"\\\\?\\C:\\{long}") == f"\\\\?\\C:\\{long}"
