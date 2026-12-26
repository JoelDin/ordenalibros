"""Takes titles and file names apart: noise, series, volume numbers."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .identifiers import sane_year
from .names import GIVEN, JUNK, PARTICLES, author_name, name_strength, people
from .text import key, plain, tidy

# Marks left by download sites and shops. They say where a file came from, not what it is.
_SITES = r"(?:z-?lib|1lib|pdfdrive|libgen|b-ok|oceanofpdf)[^)\]]*|epublibre|anna.?s archive"
_NOISE = re.compile(
    rf"[\[(](?:{_SITES}|www\.[^)\]]*|spanish edition|english edition|french edition|german edition|italian edition|"
    r"edici[oó]n (?:en )?espa[nñ]ol[a]?|edici[oó]n kindle|kindle edition|scan|retail|\d{1,2}|\d{5,7}|"
    r"r\d+(?:\.\d+)*|epub|pdf|mobi|azw3|kindle|e-?book)[\])]"
    r"|\bz[- ]?library\b|\bz[- ]?lib(?:\.\w+)?\b|\banna.?s archive\b|\boceanofpdf\S*|\bwww\.\S+"
    r"|\bepublibre\b|\blectulandia\S*"
    r"|_B0[0-9A-Z]{8}$|_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$",
    re.I,
)
_SITE_MARK = re.compile(r"\bz[- ]?lib(?:rary)?\b|\b1lib|\banna.?s archive", re.I)
_COPY_MARK = re.compile(r"^(?:copia de|copy of|copie de)\s+|\s+[-–]\s+(?:copia|copy|copie)$", re.I)
_BAD_TITLE = re.compile(
    r"^(?:unknown|untitled.*|no title|sin t[ií]tulo.*|t[ií]tulo|desconocido|microsoft word.*|documento?\s*\d*|"
    r"cover|cubierta|"
    r"portada|slide 1|presentaci[oó]n de powerpoint|powerpoint presentation|[0-9a-f\-]{20,}|\W*|\d|\d{5,})$"
    r"|\.(?:docx?|indd|pdf|epub|cdr|qxd|rtf|odt|txt|wpd|pmd|html?)$|https?:|www\.|\\",
    re.I,
)
_NUM = r"(\d{1,3}(?:[.,]\d{1,2})?)"
_ROMAN = r"((?=[IVX])X{0,2}(?:IX|IV|V?I{0,3}))"
_WORDS = {
    w: str(n)
    for n, ws in enumerate(
        (
            "",
            "primero primera uno first one i",
            "segundo segunda dos second two ii",
            "tercero tercera tercer tres third three iii",
            "cuarto cuarta cuatro fourth four iv",
            "quinto quinta cinco fifth five v",
            "sexto sexta seis sixth six vi",
            "septimo septima siete seventh seven vii",
            "octavo octava ocho eighth eight viii",
            "noveno novena nueve ninth nine ix",
            "decimo decima diez tenth ten x",
        )
    )
    for w in ws.split()
}
_MARK = r"(?:#|n[ºo°]\.?|n[úu]mero|vol(?:umen|ume)?\.?|libro|book|tomo|parte|part|band|tome|livre|volum)"
_WORD_NUM = r"(\d{1,3}(?:[.,]\d{1,2})?|[a-záéíóúA-Z]{1,8})"

_SERIES_IN_BRACKETS = re.compile(rf"[\[(]([^\[\]()]*?[^\W\d][^\[\]()]*?)[\s,;:]*{_MARK}?\s*#?{_NUM}[\])]", re.I)
_ROMAN_IN_BRACKETS = re.compile(rf"[\[(]([^\[\]()]*[^\W\d][^\[\]()]*?)[\s,]+{_ROMAN}[\])]")
_BOOK_N_OF = re.compile(
    rf"\s*[\[(:,.\-–]*\s*{_MARK}\s*{_WORD_NUM}\s+(?:of|de|in|en|du|von)\s+(?:the\s+|la\s+|el\s+|los\s+|las\s+)?"
    rf"(?:series?\s+|saga\s+|trilog[ií]a\s+)?([^\[\]()]+?)[\])]?$",
    re.I,
)
_SERIES_N_TITLE = re.compile(rf"^(\D{{2,60}}?)[\s,.:]*\s{_MARK}\s*{_NUM}\s*[:.\-–]+\s+(\S.+)$", re.I)
_TITLE_MARK_N = re.compile(rf"^(.{{2,}}?)[\s,.:;\-–]+[\[(]?{_MARK}\s*{_WORD_NUM}[\])]?$", re.I)
SERIES_PIECE = re.compile(rf"^(\D.{{1,60}}?)[\s,]*(?:{_MARK})?\s+[#T]?{_NUM}$", re.I)
SERIES_ROMAN = re.compile(rf"^(\D+\s\D+?)\s+{_ROMAN}$")
_ONLY_NUM = re.compile(rf"^{_MARK}\s*{_NUM}$", re.I)
_LEADING_NUM = re.compile(rf"^{_NUM}\s*(?:[.\-–_):]+\s*|\s[-–]\s)(?=[¿¡]?[^\W\d])")
TRAILING_NUM = re.compile(rf"^(.*\S)[\s,]+(?:(\d{{1,2}})|{_ROMAN})$")

_NOT_SERIES = {
    key(x)
    for x in (
        "libro|book|vol|volumen|volume|tomo|parte|part|edicion|edition|ed|capitulo|chapter|cap|"
        "serie|series|saga|trilogia|"
        "novela|novel|version|v|spanish edition|english|español|unknown|copia|copy|pagina|page|pag|"
        "temporada|coleccion|collection|n|no|"
        "isbn|edicion revisada|none|null|n/a|sin serie|standalone|unidad|tema|leccion|lesson|unit|"
        "marzo|enero|febrero|abril|mayo|junio|"
        "julio|agosto|septiembre|octubre|noviembre|diciembre"
    ).split("|")
}


def number(s: str) -> str:
    """«02» → «2», «1.0» → «1». Empty if it cannot be a volume number."""
    try:
        n = float(str(s).strip().replace(",", "."))
    except ValueError:
        return ""
    return f"{n:g}" if 0 <= n < 1000 else ""


def spoken_number(s: str) -> str:
    """Also understands «dos», «Second» or «IV»."""
    return number(s) or _WORDS.get(plain(s), "") or roman(s)


def roman(s: str) -> str:
    if not s or not re.fullmatch(_ROMAN, s):
        return ""
    values = [{"I": 1, "V": 5, "X": 10}[c] for c in s]
    return str(sum(-v if v < max(values[i:]) else v for i, v in enumerate(values)))


_EDITION = re.compile(
    r"[\[(](?:(spanish|english|french|german|italian|portuguese) edition|edici[oó]n (?:en )?(español)a?)[\])]", re.I
)


def edition_language(t: str) -> str:
    """The language a shop states in a title: «(Spanish Edition)»."""
    m = _EDITION.search(t)
    return m[1] or m[2] if m else ""


def series_key(s: str) -> str:
    s = plain(s)
    for _ in range(2):
        s = re.sub(
            r"^(?:serie|saga|trilogia|bilogia|coleccion|the|la|el|los|las)\s+"
            r"|\s+(?:series?|saga|trilogy|trilogia|duet|duology)$",
            "",
            s.strip(),
        )
    return key(s)


def series_name(s: str) -> str:
    s = re.sub(r"(?i)^(?:serie|saga)\s+", "", tidy(s[:300].replace("_", " "))).strip(" .,-–#:;([")
    if s.isupper() and len(s) > 6:
        s = s.capitalize()
    if len(series_key(s)) < 2 or len(s) > 70 or key(s) in _NOT_SERIES or key(s).isdigit():
        return ""
    return s[:1].upper() + s[1:]


def _without_noise(t: str) -> str:
    t = _NOISE.sub(
        " ",
        tidy(t.replace("_", " ") if not re.search(r"_B0|_[0-9a-f]{8}-", t) else _NOISE.sub(" ", t).replace("_", " ")),
    )
    t = re.sub(r"[\[(]\s*[\])]", "", t)
    return re.sub(r"\s+(?=,)", "", re.sub(r"\s+", " ", t)).strip(" .,-–—~|#")


def clean_title(t: str) -> str:
    return sentence_case(_article_first(_without_noise(t)))


def sentence_case(t: str) -> str:
    """Titles that shout stop shouting; the rest stay as they are."""
    return t.capitalize() if t.isupper() and len(t) > 6 else t


def _article_first(t: str) -> str:
    return re.sub(
        r"^(.{3,}), (el|la|los|las|the|an?|un|una|le|les|il|der|die|das)$",
        lambda m: f"{m[2].capitalize()} {m[1]}",
        t,
        flags=re.I,
    )  # «Balada, La»


def is_bad_title(t: str) -> bool:
    return not t or bool(_BAD_TITLE.search(t.strip())) or key(t) in JUNK


def bracketed_series(t: str) -> tuple[str, str, str]:
    m = _SERIES_IN_BRACKETS.search(t)
    if m and series_name(m[1]) and plain(m[1]).strip() not in PARTICLES:
        rest = re.sub(r"\s+", " ", t[: m.start()] + " " + t[m.end() :]).strip(" -–,.")
        return rest, series_name(m[1]), number(m[2])
    m = _ROMAN_IN_BRACKETS.search(t)
    # «(Isabel II)» is a queen, not the second volume of anything.
    if m and series_name(m[1]) and not {plain(w) for w in m[1].split()} & GIVEN:
        rest = re.sub(r"\s+", " ", t[: m.start()] + " " + t[m.end() :]).strip(" -–,.")
        return rest, series_name(m[1]), roman(m[2])
    return t, "", ""


def split_series(t: str) -> tuple[str, str, str]:
    """«Title (Series, #2)» → («Title», «Series», «2»). Only explicit forms; whatever is not there comes empty."""
    found = bracketed_series(t)
    if found[1]:
        return found
    m = _BOOK_N_OF.search(t)
    if m and m.start() > 1 and spoken_number(m[1]) and series_name(m[2]):
        return t[: m.start()].strip(" -–,.:"), series_name(m[2]), spoken_number(m[1])
    m = _SERIES_N_TITLE.match(t)
    if m and series_name(m[1]):
        return m[3].strip(), series_name(m[1]), number(m[2])
    m = _TITLE_MARK_N.match(t)
    if m and spoken_number(m[2]) and key(m[1]) not in _NOT_SERIES:
        return m[1].strip(" -–,.:;"), "", spoken_number(m[2])  # «Lujuria. Libro 2»: a number, but no series stated
    return t, "", ""


@dataclass
class FileName:
    pieces: list[str] = field(default_factory=list)  # the parts between dashes
    series: str = ""
    number: str = ""
    author: str = ""  # only when the form makes it clear: «Title (Author) (Z-Library)»
    co_authors: list[str] = field(default_factory=list)
    year: str = ""
    from_site: bool = False


def _spaced(stem: str) -> str:
    """«Some.Name.-.The.Title»: dots instead of spaces, but «20.000» keeps its own."""
    if stem.count(".") < 2 or re.search(r"[\s_]", stem):
        return stem
    return re.sub(r"(?<!\d)\.|\.(?!\d)", " ", stem)


def _split_tight_dash(s: str) -> str:
    """«Ana Ruiz-The Title»: a dash without spaces, when exactly one side is surely a person."""
    if re.search(r"\s[-–—]+\s", s):
        return s
    for m in re.finditer(r"(?<=\w)[-–](?=[^\W\d])", s):
        sides = s[: m.start()], s[m.end() :]
        if all(" " in x for x in sides) and sorted(name_strength(x) for x in sides) in ([0, 3], [1, 3]):
            return " - ".join(sides)
    return s


def _marks_to_dashes(s: str) -> str:
    """«Some Title💋Ana Ruiz», «Some Title(TM)Ana Ruiz»: pictures and tags of who shared it, used as separators."""
    s = re.sub(r"[\[(](?:TM|PV|ING|ESP|ENG|SPA)[\])]", " - ", s)
    s = "".join(" - " if unicodedata.category(c) == "So" and c not in "©®™°" else c for c in s)
    s = re.sub(rf"^#\s*{_NUM}[\s._\-–]+(?=[^\W\d])", r"\1 - ", s)  # «#2 Ana Ruiz - Some Title»
    s = re.sub(r"\s+[~•│|]\s+", " - ", s)
    s = re.sub(r"[\ufe0e\ufe0f\u200d]", "", s)
    return re.sub(r"(?:[\s_]+-)+[\s_]*$|^(?:[\s_]*-[\s_]+)+", "", re.sub(r"(?:\s-\s\s*){2,}", " - ", s))


def parse_file_name(stem: str) -> FileName:
    result = FileName(from_site=bool(_SITE_MARK.search(stem)))
    stem = _marks_to_dashes(stem) or stem
    fields = [x.strip() for x in stem.split(" -- ")]
    if len(fields) > 2 and result.from_site and len(found := people(fields[1])) and name_strength(found[0]) >= 2:
        # Anna's Archive: «Title -- Author -- year -- publisher -- ISBN -- checksum -- ...», always in that order.
        result.author, *result.co_authors = found
        result.year = next(filter(None, (sane_year(x) for x in fields[2:] if len(x) < 40)), "")
        stem = fields[0]
    s = _COPY_MARK.sub("", _without_noise(_spaced(stem)))
    m = re.search(r"\s*[\[(]([^\[\]()]*)[\])]$", s)
    if m and len(s) > len(m[0]):
        if (year := sane_year(m[1])) and key(m[1]) == year:
            result.year, s = year, s[: m.start()]
        elif not result.author and (found := people(m[1])):
            if name_strength(found[0]) >= (2 if result.from_site else 3):
                (result.author, *result.co_authors), s = found, s[: m.start()]
    m = re.match(r"[\[(](\d{4})[\])]\s*(?=\S)", s)
    if m and sane_year(m[1]):
        result.year, s = m[1], s[m.end() :]
    s, result.series, result.number = bracketed_series(s)
    m = _LEADING_NUM.match(s)
    if m:
        result.number, s = result.number or number(m[1]), s[m.end() :]
    before, by, after = s.rpartition(" by ")
    if by and name_strength(author_name(after)) >= 2:  # but not «Stand by Me»
        s = f"{before} - {after}"
    s = re.sub(rf"(?<=\w)[-–](?=[^\W\d][^-–]* [^-–]*\s{_NUM}(?:$|\s+[-–]))", " - ", s)  # «Title-Some Series 5»
    parts = [_article_first(_without_noise(x)) for x in re.split(r"\s+[-–—]+\s+", _split_tight_dash(s))]
    if len(parts) > 2 and sane_year(parts[0]) == parts[0]:  # «2015 - Title - Author», but «1984 - Author» is a title
        result.year = result.year or parts.pop(0)
    for x in parts:
        if m := _ONLY_NUM.match(x):  # «Vol. 3»
            result.number = result.number or number(m[1])
        elif re.fullmatch(_NUM, x) and len(x) < 4:
            result.number = result.number or number(x)
        elif re.fullmatch(r"[0-9a-fA-F]{32}|97[89][\d\-]{10,14}", x):
            continue  # a checksum or an ISBN
        elif x and key(x) not in JUNK and not re.search(r"\.(?:rtf|docx?|indd|odt|pdf)$", x, re.I):
            result.pieces.append(x)
    last = parts[-1]
    if len(parts) > 1 and len(result.pieces) == 1 and name_strength(author_name(result.pieces[0])) == 3:
        if re.fullmatch(r"\d{2,3}", last) or _ONLY_NUM.match(last):
            result.pieces.append(last)  # «Author - 300», «Author - Book 1»: that is all the title there is
            result.number = ""
    return result
