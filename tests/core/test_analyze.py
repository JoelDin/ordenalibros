"""From a messy folder to a list of books."""

import os
import zipfile

import pytest
from helpers import epub, mobi, pdf, snapshot

from ordenalibros.core import Cancelled, Confidence, analyze
from ordenalibros.core import readers as readers_module
from ordenalibros.core.classify import classify
from ordenalibros.core.readers import read, read_all
from ordenalibros.core.workers import Worker, run

C = Confidence


def one(tmp_path, name, **data):
    """Classify a single file from invented data."""
    path = tmp_path / name
    (book,) = classify(tmp_path, {str(path): {"loose": path.suffix == ".pdf", **data}})
    return book


def many(tmp_path, *files):
    books = classify(tmp_path, {str(tmp_path / n): {"loose": n.endswith(".pdf"), **d} for n, d in files})
    return {b.files[0].name: b for b in books}


# ------------------------------------------------------------------ authors
@pytest.mark.parametrize(
    "junk", ["Microsoft Word", "Usuario", "Windows User", "LectorX", "xXpiratAXx", "Desconocido", "admin"]
)
def test_junk_pdf_authors_are_ignored(tmp_path, junk):
    b = one(tmp_path, f"El faro perdido - {junk}.pdf", title="El faro perdido", authors=[junk], text="Capítulo uno")
    assert (b.title, b.author, b.author_confidence) == ("El faro perdido", "", C.NONE)
    assert b.needs_review


def test_title_given_as_author(tmp_path):
    b = one(
        tmp_path, "Lobos, Danza de/4.- Trono - Danza de Lobos.pdf", title="4.- Trono", authors=["Danza de Lobos"],
        text="Danza de L obos Canto de Sal IV", copyright="Marta R.R. Vidal",
    )  # fmt: skip
    assert (b.title, b.author) == ("Danza de Lobos", "Marta R. R. Vidal")


def test_a_title_as_author_without_other_evidence_is_never_sure(tmp_path):
    b = one(tmp_path, "Trono - Danza de Lobos.pdf", title="Trono", authors=["Danza de Lobos"], text="Capítulo uno")
    assert b.needs_review


def test_copyright_notice_wins_over_uploader(tmp_path):
    b = one(tmp_path, "novela.pdf", authors=["Pepe Uploader"], text="Capítulo uno", copyright="Marta Vidal")
    assert (b.author, b.author_confidence) == ("Marta Vidal", C.MEDIUM)


def test_pdf_author_is_sure_only_if_printed(tmp_path):
    name = "La torre - Marta Vidal.pdf"
    assert one(tmp_path, name, authors=["Marta Vidal"], text="La torre\nMarta Vidal").author_confidence is C.HIGH
    assert one(tmp_path, name, authors=["Marta Vidal"], text="Capítulo uno").author_confidence is C.MEDIUM
    assert one(tmp_path, "scan1.pdf", authors=["Marta Vidal"], text="Capítulo uno").author_confidence is C.LOW


def test_file_name_order(tmp_path):
    assert one(tmp_path, "1984 - George Orwell.pdf").author == "George Orwell"
    assert one(tmp_path, "Orwell, George - 1984.pdf").title == "1984"
    b = one(tmp_path, "Vidal, Marta - La torre.pdf")
    assert (b.title, b.author, b.author_confidence) == ("La torre", "Marta Vidal", C.MEDIUM)
    # Two possible people: the rest of the library tells the order, and it stays doubtful.
    books = many(
        tmp_path,
        ("a.epub", {"authors": ["Ana Ruiz"], "title": "Uno"}),
        ("Ana Ruiz - Dos.pdf", {}),
        ("Marta Vidal - Emma Woodhouse.pdf", {}),
    )
    b = books["Marta Vidal - Emma Woodhouse.pdf"]
    assert (b.author, b.author_confidence) == ("Marta Vidal", C.LOW)


def test_a_known_series_is_not_an_author(tmp_path):
    books = many(
        tmp_path,
        ("1.epub", {"title": "La piedra", "authors": ["Marta Vidal"], "series": "Harry Lobo", "number": "1"}),
        ("Harry Lobo - La cueva.pdf", {}),
    )
    assert books["Harry Lobo - La cueva.pdf"].author != "Harry Lobo"


def test_site_names_without_marks(tmp_path):
    b = one(
        tmp_path,
        "atlas de sombras de Clara Bosque Marta Vidal Z Library, El - Desconocido.pdf",
        authors=["Desconocido"],
    )
    assert (b.title, b.author, b.author_confidence) == ("El atlas de sombras de Clara Bosque", "Marta Vidal", C.LOW)
    assert one(tmp_path, "Diario de Ana Frank Z Library.pdf").title == "Diario de Ana Frank"


def test_cut_title_is_taken_from_the_text(tmp_path):
    b = one(tmp_path, "GEORGE R - Usuario.pdf", title="GEORGE R", authors=["Usuario"],
        text="Un Título Nuevo George Martin R. R. Cap",
            copyright="George R.R. Martin")  # fmt: skip
    assert (b.title, b.author) == ("Un Título Nuevo", "George R. R. Martin")


def test_folders(tmp_path):
    assert one(tmp_path, "Vidal, Marta/La torre.pdf").author == "Marta Vidal"
    assert one(tmp_path, "Novelas buenas/La torre.pdf").author == ""
    assert one(tmp_path, "Marta Vidal/La torre.pdf").author_confidence is C.LOW
    books = many(tmp_path, *((f"{a}/libro {i}.pdf", {}) for i, a in enumerate(("Ana Ruiz", "Juan Gil", "Eva Paz"))))
    assert {b.author_confidence for b in books.values()} == {C.MEDIUM}  # the library is organised by author


def test_same_title_inherits_the_author(tmp_path):
    books = many(
        tmp_path,
        ("a.epub", {"title": "La torre de los vientos", "authors": ["Marta Vidal"]}),
        ("La torre de los vientos.pdf", {}),
    )
    assert len(books) == 1
    (b,) = books.values()
    assert (b.author, len(b.files), b.formats) == ("Marta Vidal", 2, ["EPUB", "PDF"])


# ------------------------------------------------------------------ titles, series and numbers
def test_series(tmp_path):
    b = one(tmp_path, "Lujuria. Libro 2 - Eva Paz.pdf", title="Lujuria. Libro 2", authors=["Eva Paz"])
    assert (b.title, b.series, b.number) == ("Lujuria", "", "2")
    b = one(tmp_path, "2. Las cadenas - Ciriaco Barro.pdf", title="2. Las cadenas", authors=["Ciriaco Barro"])
    assert (b.title, b.number) == ("Las cadenas", "2")
    b = one(tmp_path, "5.-El trono-Cancion de Mar y Niebla 5 - Desconocido.pdf", authors=["Desconocido"])
    assert (b.title, b.series, b.number, b.author) == ("El trono", "Cancion de Mar y Niebla", "5", "")
    b = one(tmp_path, "Canción de Mar y Niebla 5.epub", title="Canción de Mar y Niebla 5", authors=["Eva Paz"])
    assert (b.series, b.number) == ("Canción de Mar y Niebla", "5")
    b = one(tmp_path, "x.epub", title="La niebla", authors=["Eva Paz"], series="Eva Paz", number="1.0")
    assert (b.series, b.number) == ("", "1")  # a series called like its author says nothing


@pytest.mark.parametrize("title", ["Fahrenheit 451", "Apolo 13", "Area 51", "1984", "Los 100", "Trampa 22"])
def test_numbers_that_are_part_of_the_title(tmp_path, title):
    b = one(tmp_path, "x.epub", title=title, authors=["Eva Paz"])
    assert (b.title, b.series, b.number) == (title, "", "")


def test_volumes_are_not_merged(tmp_path):
    books = many(
        tmp_path,
        ("1.epub", {"title": "Ceniza. Libro 1", "authors": ["Eva Paz"]}),
        ("2.epub", {"title": "Ceniza. Libro 2", "authors": ["Eva Paz"]}),
        ("3.epub", {"title": "Niebla", "authors": ["Eva Paz"], "language": "es"}),
        ("4.epub", {"title": "Niebla", "authors": ["Eva Paz"], "language": "en"}),
    )
    assert len(books) == 4
    assert [(books[n].series, books[n].number) for n in ("1.epub", "2.epub")] == [("Ceniza", "1"), ("Ceniza", "2")]


def test_known_series_is_found_in_the_first_page_and_gives_the_author(tmp_path):
    books = many(
        tmp_path,
        ("El trono-Cancion de Mar y Niebla 5.pdf", {"text": "Nota de la traducción"}),
        ("danza.pdf", {"text": "Danza Canción de Mar y Niebla IV Marta Vidal", "copyright": "Marta Vidal"}),
    )
    danza, trono = books["danza.pdf"], books["El trono-Cancion de Mar y Niebla 5.pdf"]
    assert (danza.series, danza.number) == ("Canción de Mar y Niebla", "4")
    assert (trono.author, trono.author_confidence, trono.series) == ("Marta Vidal", C.LOW, "Canción de Mar y Niebla")


def test_publisher_collections_are_not_series(tmp_path):
    names = ("Ana Ruiz", "Juan Gil", "Eva Paz", "Luis Mora")
    books = many(
        tmp_path,
        *((f"{i}.epub", {"title": f"Obra {a}", "authors": [a], "series": "Séptimo Anillo", "number": i})
          for i, a in enumerate(names)),
    )  # fmt: skip
    assert {b.series for b in books.values()} == {""}


def test_mojibake_title(tmp_path):
    b = one(
        tmp_path, "maldiciC3n del mar, La - Marta Vidal.pdf", title="La maldiciĆ³n del mar", authors=["Marta Vidal"]
    )
    assert b.title == "La maldición del mar"


def test_genre_is_shared_carefully(tmp_path):
    books = many(
        tmp_path,
        ("1.epub", {"title": "Uno", "authors": ["Eva Paz"], "subjects": ["Fantasía"]}),
        ("2.epub", {"title": "Dos", "authors": ["Eva Paz"]}),
        ("3.epub", {"title": "Tres", "authors": ["Ana Ruiz"]}),
    )
    assert [(books[n].genre, books[n].genre_confidence) for n in ("1.epub", "2.epub", "3.epub")] == [
        ("Fantasy", C.HIGH), ("Fantasy", C.LOW), ("", C.NONE)]  # fmt: skip


# ------------------------------------------------------------------ readers
def test_epub(tmp_path):
    p = epub(
        tmp_path / "a.epub", "Torres & vientos", "Vidal, Marta", "Norte", "2.0", ["Fantasy"],
        extra='<dc:language>es-ES</dc:language><dc:identifier>urn:isbn:9780306406157</dc:identifier>'
              '<dc:date opf:event="modification">2020</dc:date><dc:date>2011-02-03</dc:date>'
              "<dc:publisher>Ediciones Faro</dc:publisher>"
              "<dc:description>&lt;p&gt;Una historia&lt;/p&gt;</dc:description>"
              '<dc:creator opf:role="trl">Otra Persona</dc:creator>',
    )  # fmt: skip
    (b,) = classify(tmp_path, {str(p): read(str(p))})
    assert (b.title, b.author, b.co_authors, b.series, b.number) == (
        "Torres & vientos",
        "Marta Vidal",
        "",
        "Norte",
        "2",
    )
    assert (b.language, b.isbn, b.year, b.publisher, b.description) == (
        "es", "9780306406157", "2011", "Ediciones Faro", "Una historia")  # fmt: skip


def test_epub_with_broken_xml_or_container(tmp_path):
    p = tmp_path / "a.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(
            "x.opf", '<package xmlns:dc="d"><metadata><dc:title>Sal & mar&nbsp;azul</dc:title></metadata></package>'
        )
    assert read(str(p))["title"] == "Sal & mar azul"


def test_mobi_docx_fb2_txt_cbz(tmp_path):
    d = read(str(mobi(tmp_path / "a.mobi", "La torre", "Vidal, Marta", ["Novela; Policial"])))
    assert (d["title"], d["authors"], d["language"], d["subjects"]) == (
        "La torre",
        ["Vidal, Marta"],
        "es",
        ["Novela; Policial"],
    )
    (tmp_path / "a.fb2").write_text(
        "<FictionBook><description><title-info><genre>sf_space</genre><author><first-name>Eva</first-name>"
        "<last-name>Paz</last-name></author><book-title>Lejos</book-title>"
        '<sequence name="Astros" number="3"/></title-info>'
        "</description><body>lo que sigue no se lee: <roto></body>"
    )
    d = read(str(tmp_path / "a.fb2"))
    assert (d["title"], d["authors"], d["series"], d["number"]) == ("Lejos", ["Eva Paz"], "Astros", "3")
    with zipfile.ZipFile(tmp_path / "a.docx", "w") as z:
        z.writestr(
            "docProps/core.xml", '<c xmlns:dc="d"><dc:title>Tesis</dc:title><dc:creator>Usuario</dc:creator></c>'
        )
        z.writestr("word/document.xml", '<w:d xmlns:w="w"><w:p>Hola</w:p><w:p>mundo</w:p></w:d>')
    d = read(str(tmp_path / "a.docx"))
    assert (d["title"], d["text"], d["loose"]) == ("Tesis", "Hola mundo", True)
    (tmp_path / "a.txt").write_text("Title: Emma\nAuthor: Jane Austen\nLanguage: English\n\nCHAPTER I")
    assert read(str(tmp_path / "a.txt"))["authors"] == ["Jane Austen"]
    with zipfile.ZipFile(tmp_path / "a.cbz", "w") as z:
        z.writestr("ComicInfo.xml", "<C><Series>Gatos</Series><Number>4</Number><Writer>Eva Paz</Writer></C>")
    assert read(str(tmp_path / "a.cbz"))["title"] == "Gatos 4"


def test_pdf(tmp_path):
    text = "La torre\nTítulo original: The Tower\n© 2005, Marta R.R. Vidal\nISBN: 978-0-306-40615-7"
    d = read(
        str(pdf(tmp_path / "a.epub", text, title="La torre", keywords="Fiction; Romance"))
    )  # a PDF by another name
    assert (d["pages"], d["isbn"], d["year"], d["copyright"]) == (1, "9780306406157", "2005", "Marta R.R. Vidal")
    assert read(str(pdf(tmp_path / "b.pdf", "x", password="secret"))) == {
        "error": "Password-protected PDF",
        "loose": True,
    }


def test_translator_is_not_the_copyright_holder(tmp_path):
    text = (
        "© de la traducción: Eva González, 2020\n© Faro Books, 2020\n"
        "Copyright © 2019 by Marta Vidal. All rights reserved"
    )
    assert read(str(pdf(tmp_path / "a.pdf", text)))["copyright"] == "Marta Vidal"


def test_damaged_files_do_not_raise(tmp_path):
    for name, content in (("a.epub", b"PK\3\4junk"), ("b.pdf", b"%PDF-1.4 junk"), ("c.mobi",
        b"\0" * 60 + b"BOOKMOBI" + b"\xff" * 40),
                          ("d.fb2", b"<x"), ("e.pdf", b""), ("f.docx", b"no")):  # fmt: skip
        (tmp_path / name).write_bytes(content)
        assert "error" in read(str(tmp_path / name)), name
    assert "error" in read(str(tmp_path / "missing.epub"))


def fragile(path):
    if "crash" in path:
        os._exit(9)
    if "hang" in path:
        import time

        time.sleep(60)
    return {"title": path}


def test_a_crashing_or_hanging_file_does_not_stop_the_rest():
    result = {}
    jobs = [f"{i}" for i in range(20)] + ["crash1", "hang", "crash2", "last"]
    run(fragile, jobs, result.__setitem__, processes=2, timeout=2)
    assert set(result) == set(jobs)
    assert [j for j in jobs if "error" in result[j]] == ["crash1", "hang", "crash2"]


def test_reading_can_be_cancelled():
    seen = []
    assert len(read_all(range(50), lambda done, total: seen.append(done), lambda: bool(seen), function=fragile)) < 50


def test_worker_reports_death():
    w = Worker(fragile)
    with pytest.raises((EOFError, OSError)):
        w.call("crash", 10)
    w.kill()


# ------------------------------------------------------------------ the whole thing
def test_analyze(tmp_path):
    root = tmp_path / "libros"
    epub(root / "hp1.epub", "La piedra", "Rowling, J. K.", "Harry Potter", "1.0", ["Fantasía"])
    epub(root / "otra/hp1.epub", "La piedra", "J. K. Rowling", "Harry Potter", "1", ["Fantasía"])
    epub(root / "hp2.epub", "La cámara (Harry Potter, #2)", "J.K. Rowling")
    pdf(root / "La piedra - JK Rowling.pdf", "x", author="Windows User", title="Microsoft Word - a.doc")
    pdf(root / "apuntes.pdf", "nada")
    (root / "roto.epub").write_bytes(b"PK\3\4junk")
    (root / "._hp1.epub").write_bytes(b"mac")
    (root / ".oculta").mkdir()
    epub(root / ".oculta/no.epub", "No")
    (root / "foto.jpg").write_bytes(b"x")
    epub(root / "salida/copia.epub", "Copia")
    epub(tmp_path / "fuera/ajeno.epub", "Ajeno")
    (root / "enlace.epub").symlink_to(tmp_path / "fuera/ajeno.epub")
    (root / "carpeta").symlink_to(tmp_path / "fuera")
    (root / "bucle").symlink_to(root)
    before = snapshot(root)
    phases = []
    result = analyze(root, root / "salida", lambda phase, done, total: phases.append(phase))
    books = {b.title: b for b in result.books}
    assert set(books) == {"La piedra", "La cámara", "Apuntes", "Roto"}
    b = books["La piedra"]
    assert (b.author, b.series, b.number, b.genre, len(b.files)) == ("J. K. Rowling", "Harry Potter", "1", "Fantasy", 3)
    assert b.size == sum(f.stat().st_size for f in b.files)
    assert books["Roto"].warnings and books["Apuntes"].author == ""
    assert (result.ignored, result.errors, result.restored) == (4, [], 0)
    assert list(dict.fromkeys(phases)) == ["scan", "read", "classify"]
    assert len({b.uid for b in result.books}) == 4
    assert snapshot(root) == before


def test_excluded_folder_is_recognised_through_a_link(tmp_path):
    epub(tmp_path / "libros/salida/a.epub", "A")
    epub(tmp_path / "libros/b.epub", "B")
    (tmp_path / "atajo").symlink_to(tmp_path / "libros/salida")
    assert [b.title for b in analyze(tmp_path / "libros", tmp_path / "atajo").books] == ["B"]


def test_analyze_cancelled_missing_and_empty(tmp_path):
    epub(tmp_path / "a.epub", "A")
    with pytest.raises(Cancelled):
        analyze(tmp_path, cancelled=lambda: True)
    with pytest.raises(NotADirectoryError):
        analyze(tmp_path / "nope")
    (tmp_path / "vacia").mkdir()
    assert analyze(tmp_path / "vacia").books == []


def test_unreadable_folder_is_reported(tmp_path):
    epub(tmp_path / "a.epub", "A")
    closed = tmp_path / "cerrada"
    closed.mkdir()
    closed.chmod(0)
    try:
        if os.access(closed, os.R_OK):
            pytest.skip("running as root")
        assert len(analyze(tmp_path).errors) == 1
    finally:
        closed.chmod(0o700)


def test_large_libraries_are_not_quadratic(tmp_path):
    import time

    data = {
        str(tmp_path / f"Autor {i % 900}/Título número {i} - Marta Vidal{'abcdefghij'[i % 10]}.pdf"): {
            "loose": True, "title": f"Título número {i}",
                "authors": [f"Marta Vidal{'abcdefghij'[i % 10]}"], "text": "Hola " * 60}
        for i in range(8000)
    }  # fmt: skip
    start = time.monotonic()
    assert len(classify(tmp_path, data)) == 8000
    assert time.monotonic() - start < 15
    assert readers_module.MAX_TEXT < 5000


@pytest.mark.parametrize("piece", ["a ", "(a", "a 1 ", "1", "libro 1 ", "A. ", " - ", "a,", "[", "é"])
def test_hostile_metadata_does_not_hang(tmp_path, piece):
    import time

    long = piece * 50000
    start = time.monotonic()
    one(
        tmp_path,
        f"{(piece * 200)[:240]}.pdf",
        title=long,
        authors=[long],
        series=long,
        text=long[:2500],
        subjects=[long[:5000]],
    )
    assert time.monotonic() - start < 2


# ------------------------------------------------------------------ what a whole library tells
LIBRARY = [(f"{i:02d}. {t} - Marta Vidal.epub", {"authors": ["Marta Vidal"]}) for i, t in enumerate(("Faro", "Torre"))]
LIBRARY += [(f"{t} - Nora Ferreiro.epub", {"authors": ["Nora Ferreiro"]}) for t in ("Niebla", "Sal")]


def test_who_shared_the_books_is_not_their_author(tmp_path):
    """Files signed inside by whoever translated or shared them, but named after an author other files confirm."""
    shared = [
        ("Marea - Marta Vidal.epub", {"authors": ["Tomasa Compartidora"], "title": "Marea"}),
        ("Viento - Nora Ferreiro.epub", {"authors": ["Tomasa Compartidora"], "title": "Viento"}),
        ("Brisa.epub", {"authors": ["Tomasa Compartidora"], "title": "Brisa"}),
    ]
    books = many(tmp_path, *LIBRARY, *shared)
    assert books["Marea - Marta Vidal.epub"].author == "Marta Vidal"
    assert books["Viento - Nora Ferreiro.epub"].author == "Nora Ferreiro"
    assert books["Brisa.epub"].author != "Tomasa Compartidora"


def test_two_names_without_other_evidence_need_review(tmp_path):
    book = one(tmp_path, "Marea - Daniel Otero.epub", authors=["Laura Campos"], title="Marea", text="Capítulo uno")
    assert book.needs_review


@pytest.mark.parametrize(
    "name",
    [
        "Marea💋Marta Vidal.epub",
        "Marea(TM)Marta_Vidal.epub",
        "#2 Marta Vidal - Marea.epub",
        "Marta Vidal ~ Marea.epub",
        "Marea_Marta_Vidal_&_Someone.epub",
        "Marta Vidal 2.Marea.epub",
        "Marea - Marta Vidal 2.epub",
    ],
)
def test_known_author_in_untidy_names(tmp_path, name):
    more = [(f"{t} - Marta Vidal.epub", {"authors": ["Marta Vidal"]}) for t in ("Uno", "Dos", "Tres", "Cuatro")]
    assert many(tmp_path, *LIBRARY, *more, (name, {}))[name].author == "Marta Vidal"


def test_a_character_is_not_an_author_however_often(tmp_path):
    files = [(f"Tristan Lobo - {t}.epub", {"authors": ["Marta Vidal"]}) for t in ("Uno", "Dos", "Tres", "Cuatro")]
    books = many(tmp_path, *LIBRARY, *files)
    assert {books[n].author for n, _ in files} == {"Marta Vidal"}


def test_audiobooks_are_books_but_songs_are_not(tmp_path):
    for name, size in (("Marea - Marta Vidal.m4b", 10), ("Torre - Marta Vidal.mp3", 21_000_000), ("song.mp3", 10)):
        with open(tmp_path / name, "wb") as f:
            f.truncate(size)
    result = analyze(tmp_path)
    assert sorted(b.formats[0] for b in result.books) == ["M4B", "MP3"] and result.ignored == 1
    assert {b.author for b in result.books} == {"Marta Vidal"}
