"""Decides author, series, title and genre of every file, and joins the formats of the same work.

Evidence, from best to worst: metadata of formats made for books, metadata of PDFs and office files (often the name of
whoever clicked «save»), the file name, the folder, and the first pages. Whatever is not clear stays LOW or NONE.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from . import genres
from .identifiers import normal_isbn
from .model import Book, Cancelled, Confidence
from .names import (
    FAMOUS,
    FAMOUS_SURNAMES,
    GIVEN,
    PARTICLES,
    author_key,
    author_name,
    by_surname,
    name_strength,
    people,
    split_authors,
)
from .text import detect_language, fix_mojibake, key, language_code, plain, tidy
from .titles import (
    SERIES_PIECE,
    SERIES_ROMAN,
    TRAILING_NUM,
    FileName,
    _without_noise,
    clean_title,
    edition_language,
    is_bad_title,
    number,
    parse_file_name,
    roman,
    sentence_case,
    series_key,
    series_name,
    split_series,
)

HIGH, MEDIUM, LOW, NONE = Confidence.HIGH, Confidence.MEDIUM, Confidence.LOW, Confidence.NONE
RANK = {Confidence.MANUAL: 4, HIGH: 3, MEDIUM: 2, LOW: 1, NONE: 0}


@dataclass
class _Card:
    """What we know about one file."""

    path: Path
    size: int
    data: dict
    name: FileName
    authors: list[str]  # according to its metadata
    loose: bool  # metadata that people rarely fill in: PDF, DOCX...
    front: str  # start of the text, for looking names up
    author: str = ""
    co_authors: list[str] = field(default_factory=list)
    confidence: Confidence = NONE
    title: str = ""
    text_title: str = ""
    series: str = ""
    number: str = ""


@dataclass
class _Library:
    """What the whole collection tells about each file."""

    root: Path
    known: dict[str, str] = field(default_factory=dict)  # author key -> best spelling
    surnames: dict[str, str] = field(default_factory=dict)  # of the known authors, when only one has it
    series: set[str] = field(default_factory=set)  # names of series, which are not authors: «Harry Potter»
    author_first: int = 0  # «Author - Title» or «Title - Author»?
    author_last: int = 0
    backed: Counter = field(default_factory=Counter)  # author key -> files that name them both inside and outside
    helpers: set[str] = field(default_factory=set)  # who shared or translated books of many authors
    author_folders: set[str] = field(default_factory=set)  # folders whose subfolders are mostly people


def classify(
    root: Path,
    data: dict[str, dict],
    sizes: dict[str, int] | None = None,
    progress=lambda done, total: None,
    cancelled=lambda: False,
) -> list[Book]:
    """Turn {path: what the file says} into a list of books, one per work."""
    cards = []
    total = len(data)
    for i, (path, d) in enumerate(data.items()):
        if i % 200 == 0:
            if cancelled():
                raise Cancelled
            progress(i, total)
        cards.append(_card(Path(path), (sizes or {}).get(path, 0), d))
    library = _learn(root, cards)
    for card in cards:
        _find_author(card, library)
        _find_title(card, library)
    _find_numbers(cards)
    _authors_by_title(cards)
    _authors_by_series(cards)
    _same_spelling(cards, library)
    _clean_series(cards)
    if cancelled():
        raise Cancelled
    groups = _group(cards)
    books = [_book(g) for g in groups]
    _find_genres(books, groups)
    books.sort(key=order)
    progress(total, total)
    return books


def order(b: Book) -> tuple:
    """How the books of a library are sorted at first."""
    return not b.author, plain(b.author), plain(b.series), float(b.number or 0), plain(b.title)


def _card(path: Path, size: int, d: dict) -> _Card:
    if len(d.get("title") or "") > 300:
        d["title"] = d["title"][:300]  # nobody's title: a whole abstract, or a trick to hang the program
    name, authors, title = parse_file_name(path.stem), split_authors(d.get("authors") or []), d.get("title") or ""
    if not authors and not name.author and len(name.pieces) < 2 and not is_bad_title(title):
        inside = parse_file_name(clean_title(title))  # some write «Author - Title» in the title
        if inside.author or len(inside.pieces) > 1:
            name = inside
    if len(authors) > 1 and not _mentions(path.stem, authors[0]):
        # The first creator may be the translator: the one the file is named after goes first.
        authors.sort(key=lambda a: not _mentions(path.stem, a))
    return _Card(
        path,
        size,
        d,
        name,
        authors,
        bool(d.get("loose")),
        (d.get("text") or "")[:700],
    )


# ------------------------------------------------------------------ authors
def _learn(root: Path, cards: list[_Card]) -> _Library:
    lib = _Library(root)
    spellings: dict[str, Counter] = defaultdict(Counter)
    for c in cards:
        for s in (c.data.get("series"), c.name.series):
            if s:
                lib.series.add(series_key(s))
        if c.authors:
            c.confidence = _trust(c)
            if c.confidence in (HIGH, MEDIUM):
                for a in c.authors:
                    spellings[author_key(a)][a] += 1
    _find_helpers(cards, lib)
    for k in lib.helpers:
        spellings.pop(k, None)
    lib.series -= spellings.keys()
    for c in cards:  # the ones only file names tell about need a spelling too
        for p in c.name.pieces if lib.known else ():
            if (k := _person_key(p)) in lib.known and k not in lib.helpers:
                spellings[k][next(iter(people(p)), p)] += 1
    lib.known = {k: FAMOUS.get(k) or _best_spelling(c) for k, c in spellings.items()}
    lib.surnames = by_surname(lib.known.values())

    siblings: dict[str, set[str]] = defaultdict(set)
    for c in cards:
        if len(c.name.pieces) > 1:
            first, last = _person_key(c.name.pieces[0]), _person_key(c.name.pieces[-1])
            lib.author_first += first in lib.known or first in FAMOUS
            lib.author_last += last in lib.known or last in FAMOUS
        parents = _parents(c, root)
        for i, folder in enumerate(parents):
            siblings["/".join(parents[:i])].add(folder)
    for parent, folders in siblings.items():
        persons = sum(name_strength(author_name(f)) == 3 or author_key(f) in lib.known for f in folders)
        if len(folders) >= 3 and persons >= 0.6 * len(folders):
            lib.author_folders.add(parent)
    return lib


def _find_helpers(cards: list[_Card], lib: _Library) -> None:
    """Many files carry the name of whoever translated or shared them as their author.

    It shows when looking at the whole library: that name is never in the file names, and those
    name several other authors, whom other files confirm.
    """
    for c in cards:
        for a in c.authors if c.confidence in (HIGH, MEDIUM) else ():
            if _in_words(c.path.stem, a):
                lib.backed[author_key(a)] += 1
    _back_by_names(cards, lib)
    others: dict[str, Counter] = defaultdict(Counter)
    files: Counter = Counter()
    for c in cards:
        if c.authors:
            k = author_key(c.authors[0])
            files[k] += 1
            named = _backed_in_name(c, lib)
            if named and named != k and not _in_words(c.path.stem, c.authors[0]):
                others[k][named] += 1
    for k, named in others.items():
        if len(named) >= 2 and sum(named.values()) >= 0.3 * files[k] and lib.backed[k] < 0.1 * files[k]:
            lib.helpers.add(k)
    for c in cards:
        if any(author_key(a) in lib.helpers for a in c.authors):
            c.authors = [a for a in c.authors if author_key(a) not in lib.helpers]
            c.confidence = _trust(c) if c.authors else NONE


def _back_by_names(cards: list[_Card], lib: _Library) -> None:
    """Authors whose books are all signed by others: «One - Ana Ruiz», «Two - Ana Ruiz», «Three - Ana Ruiz».

    Two different signatures at least: with a single one, «Harry Potter - One» would make an author of him.
    """
    titles: dict[str, set[str]] = defaultdict(set)
    signers: dict[str, set[str]] = defaultdict(set)
    for c in cards:
        pieces = [c.name.author, *c.name.pieces] if c.name.author else c.name.pieces
        for p in {pieces[0], pieces[-1]} if len(pieces) > 1 else ():
            if name_strength(author_name(p)) >= 2:
                k = _person_key(p)
                titles[k].update(key(x) for x in pieces if x is not p)
                signers[k].update(author_key(a) for a in c.authors[:1])
    for k, found in titles.items():
        if len(found) >= 3 and len(signers[k] - {k}) >= 2 and k not in lib.series:
            lib.backed[k] = max(lib.backed[k], len(found))
            lib.known.setdefault(k, "")


def _in_words(text: str, author: str) -> bool:
    """Whether all the words of a name are in a text, in any order."""
    return set(author_key(author).split()) <= set(_words(text))


@lru_cache(4096)
def _words(text: str) -> tuple[str, ...]:
    text = re.sub(r"\b([A-Z])([A-Z])\b", r"\1 \2", text.replace("_", " "))
    return tuple(re.findall(r"[^\W_]+", plain(text).replace("'", "").replace("’", "")))


def _backed_in_name(c: _Card, lib: _Library, votes: int = 2) -> str:
    """Key of an author that the file name states, and other files of the library confirm."""

    def good(k: str) -> bool:
        return k not in lib.helpers and (lib.backed[k] >= votes or (k in FAMOUS and " " in k))

    for p in [c.name.author] if c.name.author else [*c.name.pieces[-1:], *c.name.pieces[:-1]]:
        k = _person_key(p)
        if good(k):
            return k
    # «Some_Title_Ana_Ruiz_&_Juan_Gil 2»: with nothing in between, at either end, where names go.
    words = [w for w in _words(_without_noise(c.path.stem)) if not w.isdigit()]
    for n in (4, 3, 2):
        for start in (len(words) - n, 0) if len(words) > n else ():
            k = " ".join(sorted(words[start : start + n]))
            if good(k):
                return k
    # In the middle only for authors with several books, since a title may contain a name.
    for n in (4, 3, 2):
        for start in range(1, len(words) - n):
            k = " ".join(sorted(words[start : start + n]))
            if k not in lib.helpers and lib.backed[k] >= max(5, votes):
                return k
    return ""


def _parents(c: _Card, root: Path) -> tuple[str, ...]:
    try:
        return c.path.relative_to(root).parts[:-1]
    except ValueError:
        return ()


def _best_spelling(c: Counter) -> str:
    """The most used one; in a tie, the one with accents."""
    return max(c, key=lambda a: (c[a], sum(ord(x) > 127 for x in a), a))


def _mentions(text: str, author: str) -> bool:
    return key(author) in key(text)


def _trust(c: _Card) -> Confidence:
    """How far to believe the author in the metadata. May empty c.authors when it is plainly something else."""
    a = c.authors[0]
    strength = name_strength(a)
    text = c.data.get("text") or ""
    printed = _mentions(text, a) or author_key(c.data.get("copyright") or "") == author_key(a)
    in_name = _mentions(c.path.stem, a)
    title = key(clean_title(c.data.get("title") or ""))
    if title and key(a) == title:  # the title written twice
        c.authors = []
        return NONE
    if strength <= 1 and " " in a and key(text).startswith(key(a)):
        # The first thing printed is the «author», and it does not look like a person: it is the title.
        c.authors, c.text_title = [], a
        return NONE
    if c.loose:
        if strength == 0 or (strength == 1 and " " not in a):  # a nickname, unless the pages say otherwise
            if not (printed and strength):
                c.authors = []
                return NONE
            return MEDIUM
        if strength == 1:
            return LOW
        # The file name often comes from the metadata, so only the printed text gives real confidence.
        return HIGH if printed else MEDIUM if in_name else LOW
    if " " not in a:
        if re.search(r"[a-z][A-Z]", a) or a.islower():
            return MEDIUM if printed else LOW
        return HIGH if printed or in_name else MEDIUM
    if strength == 0 and re.search(r"\d", a):
        return MEDIUM if printed else LOW  # «4a5 Something» signs like a program
    return HIGH if strength else MEDIUM


def _find_author(c: _Card, lib: _Library) -> None:
    holder = author_name(c.data.get("copyright") or "")
    if name_strength(holder) < 2:
        holder = ""
    named = _backed_in_name(c, lib)
    title_inside = c.authors and len(c.name.pieces) > 1 and key(c.authors[0]) in map(key, c.name.pieces)
    if (
        c.authors
        and named
        and named != author_key(c.authors[0])
        and (title_inside or not any(_in_words(c.path.stem, a) for a in c.authors))
    ):
        # The file is named after one author and signed inside by another: usually whoever translated or shared it.
        if named in FAMOUS or lib.backed[named] > lib.backed[author_key(c.authors[0])]:
            c.author, c.confidence = lib.known.get(named) or FAMOUS[named], MEDIUM
            return
    if c.authors and c.confidence in (HIGH, MEDIUM):
        if not _in_words(c.path.stem, c.authors[0]) and _names_somebody_else(c):
            c.confidence = LOW  # two different names and nothing to choose between them: let the user see it
        c.author, c.co_authors = lib.known.get(author_key(c.authors[0]), c.authors[0]), c.authors[1:]
        return
    claimed = c.authors[0] if c.authors else ""
    c.confidence = NONE
    if holder:
        k = author_key(holder)
        sure = k in lib.known or k in FAMOUS or _mentions(c.path.stem, holder)
        c.author = lib.known.get(k) or FAMOUS.get(k) or holder
        c.confidence = HIGH if sure else MEDIUM if name_strength(holder) == 3 else LOW
        return
    if named:
        c.author, c.confidence = lib.known.get(named) or FAMOUS[named], HIGH if lib.backed[named] >= 3 else MEDIUM
        return
    if _author_from_name(c, lib) or _author_from_folder(c, lib):
        return
    found = _known_in_text(c.front, lib)
    if found:
        c.author, c.confidence = found, LOW  # it might be a quote from another writer on the cover
    elif claimed:
        c.author, c.confidence = claimed, LOW


def _names_somebody_else(c: _Card) -> bool:
    """«Some Title - Ana Ruiz» with another author inside. Not «Jane Eyre - Some Publisher»: that is the title."""
    title = key(clean_title(c.data.get("title") or ""))
    ends = [c.name.author] if c.name.author else [c.name.pieces[0], c.name.pieces[-1]] if len(c.name.pieces) > 1 else []
    return any(name_strength(author_name(p)) == 3 and key(p) not in title for p in ends)


def _person_key(piece: str) -> str:
    return author_key(next(iter(people(piece)), "") or piece)


def _person(piece: str, lib: _Library) -> str:
    """The author a piece of a file name stands for, if it can be one."""
    a = next(iter(people(piece)), "")
    return a if a and name_strength(a) >= 2 and series_key(a) not in lib.series else ""


def _author_from_name(c: _Card, lib: _Library) -> bool:
    pieces = c.name.pieces
    if c.name.author:
        k = author_key(c.name.author)
        c.author = lib.known.get(k) or FAMOUS.get(k) or c.name.author
        c.co_authors = c.name.co_authors
        c.confidence = HIGH if k in lib.known else MEDIUM
        return True
    if len(pieces) > 1:
        ends = [pieces[0], pieces[-1]]
        if lib.author_last > lib.author_first:
            ends.reverse()
        for table, confidence in ((lib.known, HIGH), (FAMOUS, MEDIUM)):
            for p in [*ends, *pieces[1:-1]]:
                if _person_key(p) in table:
                    c.author, c.co_authors, c.confidence = table[_person_key(p)], people(p)[1:], confidence
                    return True
        for p in ends:  # «Surname, Name - Title»
            a = _person(p, lib)
            if a and re.fullmatch(r"[^,\d]+,[^,\d]+", p) and len(p.split()) <= 5:
                c.author, c.confidence = a, MEDIUM
                return True
        for p in ends:  # «García Márquez - Some Title»: two surnames together are rarely a coincidence
            if " " in p and (a := lib.surnames.get(key(p)) or FAMOUS_SURNAMES.get(key(p))):
                c.author, c.confidence = a, MEDIUM
                return True
        candidates = [(name_strength(a), p, a) for p in ends if (a := _person(p, lib))]
        best = max((s for s, _, _ in candidates), default=0)
        # «Doyle - Some Title»: worth proposing, no more, and never over a complete name.
        surname = next((a for p in ends if (a := lib.surnames.get(key(p)) or FAMOUS_SURNAMES.get(key(p)))), "")
        nobody = next((p for p in ends if key(p) in ("anonimo", "anonymous", "anonyme")), "")
        if best < 3 and (surname or nobody):
            c.author, c.confidence = nobody or surname, MEDIUM if nobody else LOW
            return True
        if candidates:
            likely = [(p, a) for s, p, a in candidates if s == best]
            votes = lib.author_first, lib.author_last
            usual = ends[0] if max(votes) >= 5 and max(votes) >= 0.8 * sum(votes) else None  # a clear habit
            folder = next(iter(reversed(_parents(c, lib.root))), "")
            # «J. M. Barrie» can only be a person; «Peter Pan» may also be a title.
            initials = [x for x in likely if re.match(r"[^\W\d_]\.\s", x[1])]
            likely = initials if len(initials) == 1 else likely
            p, c.author = likely[0]
            c.co_authors = people(p)[1:]
            agrees = p == usual or author_key(author_name(folder)) == author_key(c.author)
            c.confidence = MEDIUM if len(likely) == 1 and (best == 3 or agrees) else LOW
            return True
        maybe = [a for p in ends if " " in (a := author_name(p)) and name_strength(a) == 1]
        if len(maybe) == 1 and series_key(maybe[0]) not in lib.series:  # «Calderón de la Barca»
            c.author, c.confidence = maybe[0], LOW
            return True
    if c.name.from_site and len(pieces) == 1:
        # Some sites name files «Title Author Z-Library», without any mark in between.
        words = pieces[0].split()
        for n in (3, 2):
            tail = " ".join(words[-n:])
            if (
                len(words) >= n + 2
                and name_strength(tail) == 3
                and words[-n - 1][:1].isupper()
                and plain(words[-n - 1]) not in PARTICLES
            ):
                if n == 3 and name_strength(" ".join(words[-2:])) == 3 and "." not in tail:
                    continue
                c.author, c.confidence = author_name(tail), LOW
                pieces[:] = [" ".join(words[:-n]), tail]
                return True
    return False


def _author_from_folder(c: _Card, lib: _Library) -> bool:
    parents = _parents(c, lib.root)
    for i in reversed(range(len(parents))):
        a = author_name(parents[i])
        k = author_key(a)
        if a and (k in lib.known or k in FAMOUS):
            c.author, c.confidence = lib.known.get(k) or FAMOUS[k], MEDIUM
            return True
        if _person(parents[i], lib) and name_strength(a) == 3:
            inverted = re.fullmatch(r"[^,\d]+,[^,\d]+", parents[i])
            organised = "/".join(parents[:i]) in lib.author_folders
            c.author, c.confidence = a, MEDIUM if inverted or organised or _mentions(c.front, a) else LOW
            return True
    return False


def _known_in_text(text: str, lib: _Library) -> str:
    words = re.findall(r"[^\W_]+", plain(re.sub(r"\b([A-Z])([A-Z])\b", r"\1 \2", text)))
    for n in (5, 4, 3, 2):
        for i in range(len(words) - n + 1):
            k = " ".join(sorted(words[i : i + n]))
            if k in FAMOUS or k in lib.known:
                return lib.known.get(k) or FAMOUS[k]
    return ""


def _authors_by_title(cards: list[_Card]) -> None:
    """A file without author takes the one of another file with the same title, if there is a single candidate."""
    by_title = defaultdict(set)
    for c in cards:
        if c.author and c.confidence != LOW and len(key(c.title)) >= 8:
            by_title[key(c.title)].add(c.author)
    for c in cards:
        found = by_title.get(key(c.title), ())
        if not c.author and len(found) == 1:
            c.author = next(iter(found))
            c.confidence = MEDIUM if len(key(c.title)) >= 12 else LOW


def _authors_by_series(cards: list[_Card]) -> None:
    by_series: dict[str, dict[str, str]] = defaultdict(dict)
    for c in cards:
        if c.series and c.author:
            by_series[series_key(c.series)][author_key(c.author)] = c.author
    for c in cards:
        found = by_series.get(series_key(c.series), {}) if c.series else {}
        if not c.author and len(found) == 1:
            c.author, c.confidence = next(iter(found.values())), LOW


def _same_spelling(cards: list[_Card], lib: _Library) -> None:
    spellings: dict[str, Counter] = defaultdict(Counter)
    for c in cards:
        if c.author:
            spellings[author_key(c.author)][c.author] += RANK[c.confidence]
    best = {k: FAMOUS.get(k) or _best_spelling(s) for k, s in spellings.items()}
    for c in cards:
        if c.author:
            c.author = best[author_key(c.author)]


# ------------------------------------------------------------------ titles and series
def _find_title(c: _Card, lib: _Library) -> None:
    d, name = c.data, c.name
    mine = {author_key(c.author)} if c.author else set()
    claimed = " ".join(d.get("authors") or [])
    words = c.author.split() if name_strength(c.author) >= 2 else []
    surnames = [key(" ".join(words[i:])) for i in range(1, len(words))]
    rest = [p for p in name.pieces if _person_key(p) not in mine and key(p) not in (key(claimed), *surnames)]
    if not rest and not c.author:
        rest = [p for p in name.pieces if key(p) != key(claimed)]
    name_series, name_number = name.series, name.number
    if len(rest) > 1:  # «Series 01 - Title»
        for p in rest:
            m = SERIES_PIECE.match(p) or SERIES_ROMAN.match(p)
            if m and series_name(m[1]) and not (m.re is SERIES_ROMAN and plain(p.split()[0]) in GIVEN):
                rest = [x for x in rest if x is not p]
                name_series, name_number = name_series or series_name(m[1]), name_number or number(m[2]) or roman(m[2])
                break
    from_name = " - ".join(rest)
    if len(rest) == 1:
        from_name, s, n = split_series(from_name)
        name_series, name_number = name_series or s, name_number or n

    from_name = _without_surname(from_name, surnames[-1] if surnames else "", c.path.stem)

    inner, title_series, title_number = "", "", ""
    raw = fix_mojibake(d.get("title") or "")
    if not is_bad_title(raw):
        raw = clean_title(raw)
        parts = re.split(r"\s+[-–—]\s+", raw)
        if len(parts) > 1 and mine:  # «Title - Author»
            raw = " - ".join(p for p in parts if _person_key(p) not in mine) or raw
        inner, title_series, title_number = split_series(raw)
        parsed = parse_file_name(inner) if re.match(r"\d", inner) else None
        if parsed and parsed.number and parsed.pieces:
            name_number, inner = name_number or parsed.number, " - ".join(parsed.pieces)
        if author_key(inner) in mine or is_bad_title(inner):
            inner = ""
    if c.text_title:  # the «author» was in fact the title
        c.title = c.text_title
    elif inner and from_name and c.author and key(inner) == key(c.author + from_name):
        c.title = from_name  # «Author Title», as some shops write it
    elif c.loose and not _alike(inner, from_name):
        c.title = from_name or inner  # the title inside a PDF is often rubbish
    else:
        c.title = inner or from_name
    if is_bad_title(c.title) or (c.author and author_key(c.title).split() and _part_of_name(c.title, c.author)):
        c.title = _title_from_text(c) or c.title
    c.title = _without_author(c.title, c.author) or tidy(c.path.stem) or "?"
    c.title = sentence_case(c.title)
    c.title = c.title[:1].upper() + c.title[1:]

    for s, n in (
        (d.get("series"), d.get("number")),
        (d.get("collection"), d.get("collection_number")),
        (title_series, title_number),
        (name_series, name_number),
    ):
        s = series_name(s or "")
        if s and author_key(s) not in mine:
            c.series, c.number = s, number(n or "") or title_number or name_number
            return
    c.number = number(d.get("number") or "") or title_number or name_number


def _alike(a: str, b: str) -> bool:
    a, b = key(a), key(b)
    if a == b:
        return True
    m = SequenceMatcher(None, a, b)
    return m.real_quick_ratio() > 0.85 and m.quick_ratio() > 0.85 and m.ratio() > 0.85


def _without_author(title: str, author: str) -> str:
    """«Some Title Heather Fawcett» → «Some Title», but «Diario de Ana Frank» stays."""
    if name_strength(author) < 2 or not key(title).endswith(key(author)):
        return title
    n = len(author.replace(".", ". ").split())
    words = title.split()
    rest = words[:-n]
    if len(rest) < 2 or author_key(" ".join(words[-n:])) != author_key(author) or not rest[-1][:1].isupper():
        return title
    return " ".join(rest).rstrip(" ,-–")


def _without_surname(title: str, surname: str, stem: str) -> str:
    """«dracula-stoker» → «dracula». Only in names written like a web address: «King-Kong» stays."""
    if len(surname) < 4 or stem != stem.lower() or re.search(r"\s", stem):
        return title
    words = re.split(r"([-\s]+)", title)
    if len(words) > 2 and key(words[-1]) == surname:
        return "".join(words[:-2])
    if len(words) > 2 and key(words[0]) == surname:
        return "".join(words[2:])
    return title


def _part_of_name(title: str, author: str) -> bool:
    """«GEORGE R» is a cut author, not a title."""
    return len(title.split()) <= 4 and key(author).startswith(key(title))


def _title_from_text(c: _Card) -> str:
    """The words printed before the author's name, when there are just a few."""
    if not c.author:
        return ""
    first = re.escape(c.author.split()[0].strip("."))
    m = re.match(rf"\s*(\S.{{1,70}}?)\s+{first}\b", c.front)
    title = re.sub(r"\s+(?:de|by|por|di|von|par)$", "", m[1]) if m else ""
    return clean_title(title) if title and len(title.split()) <= 8 and not re.search(r"\d{3}|©|[.!?]\s", title) else ""


def _find_numbers(cards: list[_Card]) -> None:
    """«Some Series 5»: a number at the end means a series only if something confirms it («Fahrenheit 451» does not)."""
    known: dict[str, str] = {series_key(c.series): c.series for c in cards if c.series}
    endings = []
    seen = defaultdict(set)
    for c in cards:
        m = TRAILING_NUM.match(c.title) if not c.series else None
        if not m:
            continue
        before, n = m[1], m[2] and number(m[2]) or roman(m[3] or "")
        left, base = re.match(r"^(?:(.*\S)(?::\s+|\s+[-–]\s+))?(.+)$", before).groups()
        last = plain(base.split()[-1])
        if not n or not series_name(base) or last in PARTICLES or last in ("un", "a", "the", "en", "in", "of", "con"):
            continue
        endings.append((c, left, base, n, bool(m[2])))
        seen[series_key(base)].add(n)
    for c, left, base, n, digits in endings:
        k = series_key(base)
        long_enough = digits and len(base.split()) >= 4 and int(n) <= 20
        if k in known or len(seen[k]) > 1 or long_enough:
            c.series, c.number = known.setdefault(k, series_name(base)), n
            c.title = left or c.title
    # «Title. Book 2» next to «Title. Book 1»: then the shared title is the name of the series.
    numbered = defaultdict(set)
    for c in cards:
        if not c.series and c.number and c.author:
            numbered[author_key(c.author), key(c.title)].add(c.number)
    for c in cards:
        if not c.series and c.number and len(numbered.get((author_key(c.author), key(c.title)), ())) > 1:
            c.series, c.title = series_name(c.title), f"{c.title} {c.number}"
    # A series known from other books, printed in the first lines of this one.
    phrases = {}
    for c in cards:
        words = tuple(re.findall(r"[^\W_]+", plain(c.series)))
        if len(words) >= 3 and author_key(c.series) not in FAMOUS:
            phrases[words] = c.series
    by_start = defaultdict(list)
    for words, s in phrases.items():
        by_start[words[0]].append((words, s))
    for c in cards:
        if c.series or not by_start or not c.front:
            continue
        printed = re.findall(r"[^\W_]+", c.front[:250])
        text = [plain(w) for w in printed]
        for i, w in enumerate(text):
            for words, s in by_start.get(w, ()):
                n = text[i + len(words)] if i + len(words) < len(text) else ""
                n = number(n) or roman(n.upper())
                if n and tuple(text[i : i + len(words)]) == words:
                    c.series, c.number = series_name(" ".join(printed[i : i + len(words)])) or s, n
                    break
            if c.series:
                break


def _clean_series(cards: list[_Card]) -> None:
    """A «series» by four or more authors is a publisher's collection. Also, one spelling per series."""
    authors, spellings = defaultdict(set), defaultdict(Counter)
    for c in cards:
        if c.series:
            if c.author:
                authors[series_key(c.series)].add(author_key(c.author))
            spellings[author_key(c.author), series_key(c.series)][c.series] += 1
    for c in cards:
        if c.series:
            k = series_key(c.series)
            if len(authors[k]) >= 4:
                c.series = c.number = ""
            else:
                c.series = _best_spelling(spellings[author_key(c.author), k])


# ------------------------------------------------------------------ joining files into books
def _group(cards: list[_Card]) -> list[list[_Card]]:
    works = defaultdict(list)
    for c in cards:
        k = key(c.title)
        # Without an author, or with a tiny title, nothing says that two files are the same book.
        works[(author_key(c.author), k) if c.author and len(k) > 2 else str(c.path)].append(c)
    groups = []
    for same in works.values():
        # Two volumes or two languages under one title are two books; files that do not say go with the first.
        parts: dict = {}
        for c in sorted(same, key=lambda c: (not c.number, not _language(c))) if len(same) > 1 else same:
            language = _language(c)
            for (n, lang), members in parts.items():
                if (not c.number or not n or c.number == n) and (not language or not lang or language == lang):
                    members.append(c)
                    break
            else:
                parts[c.number, language] = [c]
        groups += parts.values()
    return groups


def _language(c: _Card) -> str:
    if "_language" not in c.data:
        stated = language_code(edition_language(f"{c.data.get('title')} {c.path.stem}") or c.data.get("language") or "")
        guess, certain = detect_language(c.data.get("text") or c.data.get("description") or "")
        # Converters put «en» on everything, so a clear text is worth more than the label.
        c.data["_language"] = guess if guess and (certain and c.data.get("text") or not stated) else stated
    return c.data["_language"]


def _first(group: list[_Card], field_name: str) -> str:
    return next((tidy(str(c.data[field_name])) for c in group if c.data.get(field_name)), "")


def _publisher(group: list[_Card]) -> str:
    s = _first(group, "publisher")
    return (
        ""
        if re.search(r"(?i)www\.|https?:|\.(com|org|net)\b|epublibre|calibre|lectulandia|^unknown$|^desconocid", s)
        else s[:80]
    )


def _book(group: list[_Card]) -> Book:
    best = max(group, key=lambda c: RANK[c.confidence])
    with_series = next((c for c in group if c.series), None) or next((c for c in group if c.number), best)
    titles = Counter(c.title for c in group)
    return Book(
        title=_best_spelling(titles),
        author=best.author,
        co_authors=", ".join(best.co_authors),
        series=with_series.series,
        number=with_series.number,
        language=next(filter(None, map(_language, group)), ""),
        year=_first(group, "year") or next((c.name.year for c in group if c.name.year), ""),
        publisher=_publisher(group),
        isbn=normal_isbn(_first(group, "isbn")),
        description=_first(group, "description"),
        pages=max((c.data.get("pages") or 0 for c in group), default=0),
        author_confidence=best.confidence if best.author else NONE,
        files=[c.path for c in group],
        size=sum(c.size for c in group),
        warnings=sorted({c.data["error"] for c in group if c.data.get("error")}),
        sizes={c.path: c.size for c in group},
    )


# ------------------------------------------------------------------ genres
def _find_genres(books: list[Book], groups: list[list[_Card]]) -> None:
    by_author, by_series = defaultdict(Counter), defaultdict(Counter)
    for b, group in zip(books, groups, strict=True):
        tags = [fix_mojibake(t) for c in group for t in c.data.get("subjects") or []]
        b.genre, b.genre_confidence = genres.from_tags(tags)
        if b.genre and b.genre not in genres.GENERIC and b.author:
            by_author[b.author][b.genre] += 1
            if b.series:
                by_series[b.author, b.series][b.genre] += 1
    for b, group in zip(books, groups, strict=True):
        specific = b.genre and b.genre not in genres.GENERIC
        if specific:
            continue
        votes = by_series.get((b.author, b.series)) if b.series else None
        same_series = bool(votes)
        votes = votes or by_author.get(b.author)
        if votes:
            genre, n = votes.most_common(1)[0]
            if n >= 0.6 * sum(votes.values()):
                b.genre, b.genre_confidence = genre, MEDIUM if n > 1 or same_series else LOW
                continue
        if b.genre in ("", "Fiction"):
            blurb = max((c.data.get("description") or "" for c in group), key=len)
            body = max((c.data.get("text") or "" for c in group), key=len)
            inside = max((c.data.get("clues") or {} for c in group), key=len)
            genre = genres.from_text(f"{b.title} {b.series}", blurb, body, inside)
            if genre:
                b.genre, b.genre_confidence = genre, LOW
    # What a guess says about a book is also worth something for the rest of its series or its author.
    guesses = defaultdict(Counter)
    for b in books:
        if b.genre and b.author:
            guesses[b.author, b.series][b.genre] += 1
            if b.series:
                guesses[b.author, ""][b.genre] += 1
    for b in books:
        if not b.genre and b.author:
            for votes, enough in (
                (guesses.get((b.author, b.series)) if b.series else None, 1),
                (guesses.get((b.author, "")), 2),
            ):
                if votes and len(votes) == 1 and sum(votes.values()) >= enough:
                    b.genre, b.genre_confidence = next(iter(votes)), LOW
                    break
