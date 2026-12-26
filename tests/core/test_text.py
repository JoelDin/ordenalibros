import datetime

import pytest

from ordenalibros.core.genres import GENRES, from_tags, from_text
from ordenalibros.core.identifiers import find_isbn, find_year, normal_isbn, sane_year
from ordenalibros.core.model import Confidence
from ordenalibros.core.names import FAMOUS, author_key, author_name, name_strength, split_authors
from ordenalibros.core.text import clean, detect_language, fix_mojibake, language_code
from ordenalibros.core.titles import parse_file_name, roman, series_key, split_series


@pytest.mark.parametrize(
    "broken, fixed",
    [
        ("maldiciĆ³n", "maldición"),  # read as Baltic
        ("La maldiciÃ³n", "La maldición"),
        ("Ã‰rase una vez", "Érase una vez"),
        ("GarcÃ\xada", "García"),  # the soft hyphen must not be lost before repairing
        ("MALDICIÃ“N", "MALDICIÓN"),
        ("√≥rbita", "órbita"),
        ("Ð’Ð¾Ð¹Ð½Ð°", "Война"),
        ("naÃ¯ve — ok", "naïve — ok"),
    ],
)
def test_mojibake_is_repaired(broken, fixed):
    assert fix_mojibake(broken) == fixed


@pytest.mark.parametrize(
    "text",
    [
        "maldición",
        "ó",
        "«CAFÉ»",
        "«A IRMÃ»",
        "Łódź",
        "Straße",
        "Война и мир",
        "Ğ",
        "50 °C",
        "Ã",
        "São João",
        "Žižek",
        "Ελλάδα",
        "日本",
        "plain",
    ],
)
def test_good_text_is_left_alone(text):
    assert fix_mojibake(text) == text


def test_clean():
    assert clean("a\x00b\n c\u200bd\ud800") == "a b cd?"


@pytest.mark.parametrize(
    "given, name",
    [
        ("ROWLING, J.K.", "J. K. Rowling"),
        ("García Márquez, Gabriel", "Gabriel García Márquez"),
        ("GABRIEL GARCÍA", "Gabriel García"),
        ("GARBER, STEPHANIE", "Stephanie Garber"),
        ("Tijan", "Tijan"),
        ("Conor O'Brien", "Conor O'Brien"),
        ("by Ana Ruiz", "Ana Ruiz"),
        *[(junk, "") for junk in ("Windows User", "www.lectulandia.com", "Microsoft Word", "Usuario",
            "Desconocido", "a@b.com",
                                  "calibre", "VV. AA.", "Z-Library", "Jdet.rtf", "user 1234", "...", "")],
    ],
)  # fmt: skip
def test_author_name(given, name):
    assert author_name(given) == name


def test_author_key_joins_spellings():
    names = ("J.K. Rowling", "Rowling, J. K.", "JK Rowling", "Rowling J K")
    assert len({author_key(author_name(n)) for n in names}) == 1
    assert author_key("George RR Martin") == author_key("Martin George R. R.") in FAMOUS


def test_split_authors():
    assert split_authors(["Ana Ruiz, Juan Gil", "Neil Gaiman & Terry Pratchett"]) == [
        "Ana Ruiz", "Juan Gil", "Neil Gaiman", "Terry Pratchett"]  # fmt: skip
    assert split_authors(["Ruiz, Ana; Gil, Juan"]) == ["Ana Ruiz", "Juan Gil"]
    assert split_authors(["Ruiz, Ana, Gil, Juan"]) == ["Ana Ruiz", "Juan Gil"]
    assert split_authors(["José Ortega y Gasset"]) == ["José Ortega y Gasset"]


def test_name_strength():
    assert [name_strength(n) for n in ("Ana Ruiz", "J. K. Rowling", "George Orwell")] == [3, 3, 3]
    assert name_strength("Ciriaco Barrera") == 2
    assert name_strength("Festín de Lobos") == name_strength("CurreN") == 1
    for title in ("La casa verde", "Romeo y Julieta", "Capítulo 3", "Historia de España", "¿Quién mató?"):
        assert name_strength(title) == 0, title


def test_isbn():
    assert normal_isbn("ISBN 978-0-306-40615-7") == normal_isbn("0-306-40615-2") == "9780306406157"
    assert normal_isbn("urn:isbn:080442957X") == "9780804429573"
    for bad in ("9780306406158", "0306406153", "1234567890123", "0000000000", "", "uuid:123"):
        assert normal_isbn(bad) == ""
    assert find_isbn("Depósito legal B-1\nISBN: 978-0-306-40615-7\nImpreso") == "9780306406157"
    assert find_isbn("ISBN-13: 978 0 306 40615 7") == "9780306406157"
    assert find_isbn("Tel. 978-0-306-40615-7") == ""  # nothing says it is an ISBN
    assert find_isbn("ISBN 978-0-306-40615-8") == ""


def test_years():
    assert sane_year("2007-12-01T00:00:00") == "2007"
    for bad in ("0101-01-01", "9999", "", "12", str(datetime.date.today().year + 5)):
        assert sane_year(bad) == ""
    assert find_year("Primera edición: diciembre del 2007\n© 2005, Ana Ruiz") == "2007"
    assert find_year("Copyright © 2012 by Ana Ruiz. © 2015 de la traducción") == "2012"


def test_languages():
    assert [language_code(x) for x in ("es-ES", "spa", "Español", "en_US", "und", "", "xx")] == [
        "es",
        "es",
        "es",
        "en",
        "",
        "",
        "",
    ]
    spanish = (
        "El hombre que se había sentado en la mesa de la cocina "
        "no era el que ella esperaba, pero le sonrió como a un amigo. "
    )
    assert detect_language(spanish * 5) == ("es", True)
    assert detect_language(
        "The man who sat at the table was not the one she had been waiting for, but it was fine. " * 5
    ) == ("en", True)
    assert detect_language("Capítulo 1") == ("", False)


@pytest.mark.parametrize(
    "tags, genre",
    [
        (["Fiction; Erotica; General; Romance"], "Erotica"),
        (["Novela; Policial"], "Mystery & thriller"),
        (["Fiction / Romance / Historical"], "Historical romance"),
        (["Fiction / Romance / Historical / Regency"], "Historical romance"),
        (["FICTION / Romance / Paranormal / Vampires"], "Paranormal romance"),
        (["Fiction", "Romance", "Fantasy", "General"], "Romance"),
        (["Novela", "Romántico"], "Romance"),
        (["Novela, Histórico"], "Historical fiction"),
        (["Fiction / Historical / General"], "Historical fiction"),
        (["Science Fiction & Fantasy"], "Science fiction"),
        (["Juvenile Fiction / Fantasy & Magic"], "Children"),
        (["Young Adult Fiction", "Fantasía"], "Fantasy"),
        (["Ciencia ficción"], "Science fiction"),
        (["Policier"], "Mystery & thriller"),
        (["Krimi"], "Mystery & thriller"),
        (["Fantascienza"], "Science fiction"),
        (["Romance policial"], "Mystery & thriller"),
        (["Ficção científica"], "Science fiction"),
        (["Historia"], "History"),
        (["Historia de amor"], "Romance"),
        (["Biography & Autobiography / Personal Memoirs"], "Biography & memoir"),
        (["Body, Mind & Spirit"], "Religion & spirituality"),
        (["Drama / Shakespeare"], "Plays"),
        (["Novela", "Drama"], "Fiction"),
        (["sf_fantasy"], "Fantasy"),
        (["sf_space"], "Science fiction"),
        (["Autoayuda"], "Self-help"),
        (["General", "libro", "2019", ""], ""),
        ([], ""),
    ],
)
def test_genre_from_tags(tags, genre):
    found, confidence = from_tags(tags)
    assert found == genre
    assert found == "" or found in GENRES
    assert (confidence is Confidence.NONE) == (genre == "")


def test_genre_from_text_needs_real_evidence():
    assert (
        from_text("", "Un detective investiga el asesinato de un hombre cuyo cadáver aparece en el puerto", "")
        == "Mystery & thriller"
    )
    assert from_text("", "Una novela romántica sobre dos vecinos", "") == "Romance"
    for vague in ("Una boda", "Hubo un asesinato y luego otro asesinato", "Un reino y una nave espacial", ""):
        assert from_text("", vague, "") == ""


@pytest.mark.parametrize(
    "title, expected",
    [
        ("La cámara (Una Saga, #2)", ("La cámara", "Una Saga", "2")),
        ("Lujuria. Libro 2", ("Lujuria", "", "2")),
        ("Pecados: Volumen II", ("Pecados", "", "2")),
        ("Fuego (Libro 3 de Los Reinos)", ("Fuego", "Reinos", "3")),
        ("Ash (Book Two of The Burning)", ("Ash", "Burning", "2")),
        ("Los Reinos Libro 2: Ceniza", ("Ceniza", "Los Reinos", "2")),
        ("Fahrenheit 451", ("Fahrenheit 451", "", "")),
        ("1984", ("1984", "", "")),
        ("Manual (2019)", ("Manual (2019)", "", "")),
        ("El libro de la selva", ("El libro de la selva", "", "")),
        ("Primera parte de la vida", ("Primera parte de la vida", "", "")),
    ],
)
def test_split_series(title, expected):
    assert split_series(title) == expected


def test_series_helpers():
    assert series_key("La Saga del Mar") == series_key("Saga del Mar") == series_key("saga del mar series")
    assert [roman(x) for x in ("I", "IV", "IX", "XII", "", "IIII", "ABC")] == ["1", "4", "9", "12", "", "", ""]


def test_file_names():
    n = parse_file_name("Eva Paz - [Los habitantes del lago 01] - El príncipe gris (z-lib.org)")
    assert (n.pieces, n.series, n.number) == (["Eva Paz", "El príncipe gris"], "Los habitantes del lago", "1")
    n = parse_file_name("5.-El trono-Cancion de Mar y Niebla 5 - Desconocido")
    assert (n.pieces, n.number) == (["El trono", "Cancion de Mar y Niebla 5"], "5")
    n = parse_file_name("El príncipe gris (Eva Paz) (Z-Library)")
    assert (n.pieces, n.author) == (["El príncipe gris"], "Eva Paz")
    n = parse_file_name("El faro -- Eva Paz -- Editorial, 2010 -- 0123456789abcdef0123456789abcdef -- Anna’s Archive")
    assert (n.pieces, n.author, n.year) == (["El faro"], "Eva Paz", "2010")
    assert parse_file_name("1984 - George Orwell").pieces == ["1984", "George Orwell"]
    assert parse_file_name("El faro (2019)").year == "2019"
    assert parse_file_name("el Diccionario breve_B005064LTK").pieces == ["el Diccionario breve"]


@pytest.mark.parametrize(
    "written, expected",
    [
        ("TJ Olmo", "T. J. Olmo"),
        ("Tj Olmo", "T. J. Olmo"),
        ("JRR Olmo", "J. R. R. Olmo"),
        ("Raquel RP", "Raquel R. P."),
        ("Al Gore", "Al Gore"),
        ("Ed Yong", "Ed Yong"),
        ("Dr Seuss", "Dr Seuss"),
        ("Louis XI", "Louis XI"),
    ],
)
def test_initials_written_together(written, expected):
    assert author_name(written) == expected
