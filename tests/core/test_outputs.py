"""Exports, covers, corrections, online lookups, figures and the command line."""

import csv
import io
import json
import re
import urllib.error
import zipfile
from pathlib import Path

import pytest
from helpers import epub, mobi, pdf, picture, snapshot
from openpyxl import load_workbook

from ordenalibros import cli, i18n
from ordenalibros.core import (
    EXPORTERS,
    GENRES,
    Book,
    Confidence,
    LookupFailed,
    analyze,
    apply_edit,
    copy,
    cover,
    covers,
    export,
    forget_corrections,
    lookup,
    online,
    plan,
    restore,
    save_corrections,
    stats,
)

EVIL = '</script><script>alert("x")</script><!-- &amp; @@DATA@@ \u2028'


@pytest.fixture
def books(tmp_path):
    root = tmp_path / "My <library>"
    epub(
        root / "a.epub",
        "A",
        files={"OEBPS/c.jpg": picture(kind="jpeg")},
        manifest='<item id="c" href="c.jpg" media-type="image/jpeg" properties="cover-image"/>',
    )  # noqa: E501
    (root / "b.txt").write_text("x")
    return root, [
        Book(
            "=1+1",
            "Ana Ruiz",
            series="Faro",
            number="2",
            genre="Fantasy",
            year="1999",
            language="es",
            files=[root / "a.epub"],
            size=9,
        ),
        Book(
            EVIL,
            "@SUM(A1)",
            description=EVIL,
            number="1.5",
            files=[root / "b.txt"],
            warnings=["The file could not be read"],
        ),
        Book("-2", files=[], year="1990"),
    ]


def test_exports_never_overwrite(books, tmp_path):
    root, items = books
    for kind, (_, suffix) in EXPORTERS.items():
        first = export(tmp_path / "out/list", items, kind, root)
        content = first.read_bytes()
        assert first.name == f"list{suffix}"
        assert export(first, items, kind, root).name == f"list (2){suffix}"
        assert first.read_bytes() == content
    assert len(list((tmp_path / "out").iterdir())) == 2 * len(EXPORTERS)  # and no temporary file
    with pytest.raises(ValueError):
        export(tmp_path / "x", items, "exe", root)
    export(tmp_path / "empty", [], "html", root)
    export(tmp_path / "empty", [], "xlsx", root)


def test_failed_export_leaves_nothing(books, tmp_path, monkeypatch):
    from ordenalibros.core import export as module  # the function hides the module of the same name

    writers = module.__globals__["_WRITERS"]

    def broken(file, *a):
        Path(file).write_text("half")
        raise OSError("disk")

    monkeypatch.setitem(writers, "csv", broken)
    with pytest.raises(OSError):
        export(tmp_path / "out/x", books[1], "csv", books[0])
    assert list((tmp_path / "out").iterdir()) == []


def test_xlsx(books, tmp_path):
    root, items = books
    copies = plan(items, tmp_path / "copias")
    copy(copies)
    sheets = load_workbook(export(tmp_path / "l.xlsx", items, "xlsx", root, copies, tmp_path / "copias"))
    assert sheets.sheetnames == ["Books", "Files", "By genre", "By author"]
    row = [c.value for c in sheets["Books"][2]]
    assert (row[0], row[1], row[4], row[6], row[16]) == ("=1+1", "Ana Ruiz", 2, 1999, "Ana Ruiz/Faro")
    assert all(c.data_type != "f" for sheet in sheets for line in sheet for c in line)
    assert [c.value for c in sheets["Files"][2]][:3] == ["a.epub", "Ana Ruiz/Faro/a.epub", "Copied"]


def test_csv_formulas_are_harmless(books, tmp_path):
    raw = export(tmp_path / "l.csv", books[1], "csv", books[0]).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert (rows[1][0], rows[2][1], rows[3][0]) == ("'=1+1", "'@SUM(A1)", "'-2")
    assert not any(cell[:1] in "=+-@" for row in rows for cell in row if cell)


def test_json(books, tmp_path):
    file = export(tmp_path / "l.json", books[1], "json", books[0])
    data = json.loads(file.read_text(encoding="utf-8"))
    assert data["books"][0]["title"] == "=1+1" and data["books"][0]["files"] == ["a.epub"]
    assert str(tmp_path) not in file.read_text(encoding="utf-8")


def test_html_is_safe_and_self_contained(books, tmp_path):
    root, items = books
    page = export(tmp_path / "l.html", items, "html", root).read_text(encoding="utf-8")
    assert page.count("<script") == 3 and page.count("</script>") == 3 and "alert(" in page
    assert "<title>My &lt;library&gt;</title>" in page and "<library>" not in page
    rows = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
    assert rows[1]["t"] == '</script><script>alert("x")</script><!-- &amp; @@DATA@@'
    assert rows[0]["c"].startswith("data:image/jpeg;base64,") and "c" not in rows[1]
    assert not re.search(
        r"(?:src|href)\s*=|url\(|@import|https?://",
        re.sub(r'id="data">.*?</script>', "", page, flags=re.S).replace("i.src=b.c", ""),
    )
    assert "default-src 'none'" in page and "prefers-color-scheme:dark" in page and "\u2028" not in page
    assert str(tmp_path) not in page


def test_exports_are_translated(books, tmp_path, monkeypatch):
    monkeypatch.setitem(i18n._table, "Title", "Título")
    file = export(tmp_path / "l.csv", books[1], "csv", books[0])
    assert file.read_text(encoding="utf-8-sig").startswith("Título,")


# ------------------------------------------------------------------ covers
def test_covers(tmp_path):
    big = picture(1200, 1800)
    by_meta = {
        "extra": '<meta name="cover" content="img"/>',
        "manifest": '<item id="img" href="x%20y.png" media-type="image/png"/>',
    }
    in_page = {"text": '<img alt="" src="../pics/1.png"/>'}
    with zipfile.ZipFile(tmp_path / "c.cbz", "w") as z:
        z.writestr("10.png", b"no")
        z.writestr("2.png", picture())
    files = [
        epub(tmp_path / "a.epub", "A", files={"OEBPS/x y.png": big}, **by_meta),
        epub(tmp_path / "b.epub", "B", files={"pics/1.png": big}, **in_page),
        mobi(tmp_path / "m.mobi", "M", "Eva Paz", image=picture(kind="jpeg")),
        pdf(tmp_path / "p.pdf", "Hola"),
        tmp_path / "c.cbz",
    ]
    import pymupdf

    for f in files:
        image = cover(Book("x", files=[f]))
        assert image and image.startswith(b"\xff\xd8"), f.name
        assert 100 < pymupdf.Pixmap(image).height <= 601, f.name


def test_books_without_cover(tmp_path):
    (tmp_path / "x.epub").write_bytes(b"PK\3\4")
    (tmp_path / "x.txt").write_text("x")
    epub(tmp_path / "n.epub", "N")
    for f in ("x.epub", "x.txt", "n.epub", "missing.pdf"):
        assert cover(Book("x", files=[tmp_path / f])) is None
    assert cover(Book("x")) is None


def test_cover_survives_a_dead_helper(tmp_path):
    p = pdf(tmp_path / "p.pdf", "Hola")
    assert cover(Book("x", files=[p]))
    covers._worker.process.kill()
    covers._worker.process.join()
    cover(Book("x", files=[p]))
    assert cover(Book("x", files=[p]))


# ------------------------------------------------------------------ corrections
def test_edit_and_undo():
    b = Book("Emma", "J Austen", author_confidence=Confidence.LOW)
    before = apply_edit(
        b,
        {
            "author": " Jane  Austen ",
            "genre": "Romance",
            "number": "02",
            "language": "Spanish",
            "isbn": "0-306-40615-2",
        },
    )
    assert (b.author, b.number, b.language, b.isbn) == ("Jane Austen", "2", "es", "9780306406157")
    assert b.author_confidence is b.genre_confidence is Confidence.MANUAL and not b.needs_review
    restore(b, before)
    assert (b.author, b.genre, b.author_confidence, b.edited) == ("J Austen", "", Confidence.LOW, set())
    apply_edit(b, {"author": ""})
    assert b.author_confidence is Confidence.NONE


@pytest.mark.parametrize(
    "field, value",
    [("title", " "), ("genre", "Nope"), ("number", "x"), ("number", "-1"), ("number", "1000"), ("year",
        "3000"), ("year", "x"),
     ("isbn", "9780306406158"), ("language", "klingon"), ("author", "a" * 301), ("size", "3"), ("files", "")],
)  # fmt: skip
def test_bad_edits_change_nothing(field, value):
    b = Book("Emma", "Jane")
    with pytest.raises(ValueError):
        apply_edit(b, {"publisher": "New", field: value})
    assert (b.title, b.publisher, b.edited) == ("Emma", "", set())


def test_corrections_are_remembered(tmp_path):
    root = tmp_path / "libros"
    epub(root / "a.epub", "A", "Eva Paz")
    epub(root / "b.epub", "B", "Eva Paz")
    before = snapshot(root)
    result = analyze(root)
    a, b = result.books
    undo = apply_edit(a, {"title": "Alfa", "genre": GENRES[0]})
    apply_edit(b, {"series": "Faro"})
    save_corrections(root, result.books)
    again = analyze(root)
    assert (again.restored, [(x.title, x.series) for x in again.books]) == (2, [("Alfa", ""), ("B", "Faro")])
    assert again.books[0].genre_confidence is Confidence.MANUAL
    # Saving with a book missing (another disk) keeps its corrections; undoing removes them.
    restore(a, undo)
    save_corrections(root, [a])
    assert analyze(root).restored == 1
    epub(root / "b.epub", "B, now another file", "Eva Paz")
    assert analyze(root).restored == 0
    forget_corrections(root)
    forget_corrections(root)
    assert analyze(root).restored == 0
    assert snapshot(root).keys() == before.keys()


def test_damaged_corrections_are_ignored(tmp_path):
    from ordenalibros.core import corrections

    epub(tmp_path / "l/a.epub", "A")
    file = corrections._file(tmp_path / "l")
    file.parent.mkdir(parents=True)
    for content in ("{", "[]", '{"files": 3}', '{"files": {"a.epub|1": 2}}'):
        file.write_text(content)
        assert analyze(tmp_path / "l").restored == 0


# ------------------------------------------------------------------ online
class Answer(io.BytesIO):
    pass


def serve(monkeypatch, docs, requests):
    def urlopen(request, timeout):
        requests.append(request)
        return Answer(docs if isinstance(docs, bytes) else json.dumps({"docs": docs}).encode())

    monkeypatch.setattr(online.urllib.request, "urlopen", urlopen)


def test_lookup(monkeypatch):
    requests = []
    docs = [
        {"key": "/works/OL1W", "title": "Other thing", "author_name": ["Somebody"]},
        {"key": "/works/OL2W", "title": "Emma", "author_name": ["Jane Austen"],
            "first_publish_year": 1815, "language": ["eng"],
         "subject": ["Fiction / Romance / Historical"], "isbn": ["0306406152"], "publisher": ["A", "B"]},
        {"key": "javascript:alert(1)", "title": "Emma", "author_name": None},
    ]  # fmt: skip
    serve(monkeypatch, docs, requests)
    book = Book("Emma", "Austen, Jane", files=[Path("/private/secret.epub")], publisher="Private")
    best, *others = lookup(book)
    assert (best.title, best.author, best.year, best.language, best.isbn, best.publisher, best.genre) == (
        "Emma", "Jane Austen", "1815", "en", "9780306406157", "", "Historical romance")  # fmt: skip
    assert best.score == 1 and best.url == "https://openlibrary.org/works/OL2W" and best.source == "Open Library"
    assert all(s.score < best.score and not s.url.startswith("java") for s in others)
    (request,) = requests
    assert request.full_url.startswith("https://openlibrary.org/search.json?") and "secret" not in request.full_url
    assert re.fullmatch(r"OrdenaLibros/[\w.]+", request.get_header("User-agent"))
    serve(monkeypatch, [], requests)
    assert lookup(book) == []


@pytest.mark.parametrize(
    "error",
    [TimeoutError(), urllib.error.URLError("down"), urllib.error.URLError(TimeoutError()), ConnectionResetError(),
     urllib.error.HTTPError("u", 429, "", {}, None), urllib.error.HTTPError("u", 500, "", {}, None)],
)  # fmt: skip
def test_lookup_errors_are_clear(monkeypatch, error):
    def urlopen(*a, **k):
        raise error

    monkeypatch.setattr(online.urllib.request, "urlopen", urlopen)
    with pytest.raises(LookupFailed, match="Open Library"):
        lookup(Book("Emma"))


@pytest.mark.parametrize("answer", [b"<html>", b"[]", b'{"docs": 3}', b"{}"])
def test_lookup_with_a_strange_answer(monkeypatch, answer):
    serve(monkeypatch, answer, [])
    with pytest.raises(LookupFailed):
        lookup(Book("Emma"))


# ------------------------------------------------------------------ figures and command line
def test_stats():
    a = Book(
        "A",
        "Eva",
        series="S",
        genre="Fantasy",
        year="1995",
        language="es",
        files=[Path("a.epub"), Path("a.pdf")],
        size=5,
    )
    s = stats([a, Book("B", "Eva", year="1999", files=[Path("b.epub")], size=2), Book("C")])
    assert (s["books"], s["files"], s["size"], s["authors"], s["series"], s["needs_review"]) == (3, 3, 7, 1, 1, 3)
    assert s["by_genre"] == [("", 2), ("Fantasy", 1)] and s["by_author"] == [("Eva", 2)]
    assert (
        s["by_decade"] == [("1990s", 2)]
        and s["by_format"] == [("EPUB", 2), ("PDF", 1)]
        and s["by_language"] == [("es", 1)]
    )
    assert stats([])["books"] == 0


def test_cli(tmp_path, capsys):
    root, out = tmp_path / "libros", tmp_path / "salida"
    epub(root / "a.epub", "Alfa", "Eva Paz", "Faro", "1")
    epub(root / "b.epub", "Alfa", "Eva Paz", "Faro", "1")
    assert cli.main(["scan", str(root)]) == 0
    assert "Eva Paz - Alfa [Faro 1]" in capsys.readouterr().out
    assert cli.main(["scan", str(root), "--export", str(tmp_path / "l.csv")]) == 0
    assert (tmp_path / "l.csv").exists()
    assert cli.main(["copy", str(root), str(out), "--dry-run"]) == 0
    assert not out.exists()
    assert cli.main(["copy", str(root), str(out), "--skip-duplicates", "--pattern", "{author}/{title}"]) == 0
    assert [p.name for p in out.rglob("*.epub")] == ["Alfa.epub"]
    assert "1 copied, 1 duplicate" in capsys.readouterr().out
    assert cli.main(["copy", str(root), str(out), "--pattern", "../{title}"]) == 2
    assert cli.main(["copy", str(root), str(root)]) == 2
    assert cli.main(["scan", str(tmp_path / "nope")]) == 2
    assert cli.main(["scan", str(root), "--export", str(tmp_path / "l.exe")]) == 1
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code == 2
