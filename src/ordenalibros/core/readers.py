"""Reads what each file says about itself. Files are only ever opened for reading."""

from __future__ import annotations

import html
import posixpath
import re
import struct
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import unquote

from . import genres, workers
from .identifiers import find_isbn, find_year, normal_isbn, sane_year
from .paths import long_path
from .text import clean

MAX_TEXT = 2500  # enough to guess the language, and the author or genre when nobody states them
MAX_FRONT = 12000  # searched for ISBN and copyright notices, then thrown away


def _name(e) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _text(e) -> str:
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip()


def strip_tags(b: bytes) -> str:
    b = re.sub(rb"(?is)<(script|style|head)\b.*?</\1\s*>", b" ", b)
    b = re.sub(rb"(?s)<!--.*?-->", b" ", b)
    t = re.sub(r"<[^>]*>?", " ", b.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def read_entry(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    """A file inside a zip, refusing absurd sizes (zip bombs)."""
    with z.open(name) as f:
        b = f.read(limit + 1)
    if len(b) > limit:
        raise ValueError("too large")
    return b


def _start_of(z: zipfile.ZipFile, name: str, size: int) -> bytes:
    with z.open(name) as f:
        return f.read(size)


def parse_xml(b: bytes) -> ET.Element:
    """Parse XML, forgiving the two usual mistakes: loose «&» and HTML entities."""
    try:
        return ET.fromstring(b)
    except ET.ParseError:
        t = b.decode("utf-8", "replace").lstrip("\ufeff \r\n\t")
        t = re.sub(
            r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)(\w+;)?",
            lambda m: html.escape(html.unescape(m[0]), quote=False),
            t,
        )
        t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)
        return ET.fromstring(re.sub(r"^<\?xml[^>]*\?>", "", t))


def _front_matter(d: dict, front: str) -> None:
    """Fill in what the first pages print, without contradicting the metadata."""
    if not d.get("isbn"):
        d["isbn"] = find_isbn(front)
    if not d.get("year"):
        d["year"] = find_year(front)
    d["copyright"] = _copyright_holder(front)


_HOLDER = re.compile(
    r"(?i:©|\(c\)|copyright(?:\s*©)?)\s*(?i:copyright\s*)?(?:\d{4}[,.:]?\s+)?(?i:by\s+|de\s+|del texto:?\s*)?"
    r"([^\W\d_](?:[^\W\d_]|[.'’\-]|[ \xa0](?=[^\W\d_]))*)"
)


def _copyright_holder(front: str) -> str:
    for m in _HOLDER.finditer(front):
        # Stop at the end of the sentence, which is a full stop after something longer than an initial.
        name = re.split(r"(?<=[^\W\d_]{3})\.\s", clean(m[1]))[0].strip(" .,-")
        if re.search(
            r"(?i)traduc|transl|ilustr|illustr|edici|editor|publish|books|press|design|"
            r"derech|right|inc\b|ltd|s\. ?[al]\.|"
            r"group|grupo|photo|foto|cover|cubierta",
            name,
        ):
            continue
        if len(name.split()) <= 6:
            return name
    return ""


# ------------------------------------------------------------------ formats
def find_opf(z: zipfile.ZipFile) -> str:
    try:
        container = parse_xml(read_entry(z, "META-INF/container.xml", 1_000_000))
        path = next(e.get("full-path") for e in container.iter() if _name(e) == "rootfile")
        z.getinfo(path)
        return path
    except (KeyError, StopIteration, ET.ParseError, TypeError):
        return next(n for n in z.namelist() if n.lower().endswith(".opf"))


def _epub(path: Path) -> dict:
    d: dict = {}
    with zipfile.ZipFile(path) as z:
        opf = find_opf(z)
        root = parse_xml(read_entry(z, opf, 5_000_000))
        roles = {
            e.get("refines").lstrip("#"): _text(e)
            for e in root.iter()
            if _name(e) == "meta" and e.get("property") == "role" and e.get("refines")
        }
        authors, others, subjects, manifest, order = [], [], [], {}, []
        for e in root.iter():
            n = _name(e)
            if n == "title":
                d.setdefault("title", _text(e))
            elif n == "creator":
                role = next((v for k, v in e.attrib.items() if k.endswith("role")), "") or roles.get(e.get("id"), "")
                (authors if role in ("", "aut") else others).append(_text(e))
            elif n == "subject":
                subjects.append(_text(e))
            elif n == "language":
                d.setdefault("language", _text(e))
            elif n == "publisher":
                d.setdefault("publisher", _text(e))
            elif n == "description":
                d.setdefault("description", strip_tags(html.unescape(_text(e)).encode())[:1500])
            elif n == "date":
                event = next((v for k, v in e.attrib.items() if k.endswith("event")), "")
                if event in ("", "publication", "original-publication", "issued"):
                    d["year"] = d.get("year") or sane_year(_text(e))
            elif n in ("identifier", "source"):
                d["isbn"] = d.get("isbn") or normal_isbn(_text(e))
            elif n == "meta":
                what, value = e.get("name") or e.get("property") or "", (e.get("content") or _text(e)).strip()
                field = {
                    "calibre:series": "series",
                    "calibre:series_index": "number",
                    "belongs-to-collection": "collection",
                    "group-position": "collection_number",
                }.get(what)
                if field:
                    d.setdefault(field, value)
            elif n == "item":
                manifest[e.get("id")] = e.get("href") or ""
            elif n == "itemref":
                order.append(e.get("idref"))
        d["authors"] = [a for a in authors if a]
        d["subjects"] = [t for t in subjects if t][:20]
        text = front = inside = ""
        for i in order[:12]:
            try:
                name = posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(manifest[i])))
                chapter = strip_tags(_start_of(z, name, 60_000))
            except Exception:
                continue  # one broken chapter does not spoil the book's data
            if len(text) < MAX_TEXT:
                text += " " + chapter[:1200]
            if len(front) < MAX_FRONT:
                front += "\n" + chapter[:3000]
            inside += " " + chapter[:4000]
        d["text"] = text[:MAX_TEXT].strip()
        d["clues"] = genres.clues(inside)
        _front_matter(d, front)
    return d


def open_pdf(path: Path):
    import pymupdf  # slow to import and only needed for PDF

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    return pymupdf.open(str(path), filetype="pdf")


def _pdf(path: Path) -> dict:
    with open_pdf(path) as doc:
        if doc.needs_pass:
            return {"error": "Password-protected PDF"}
        m = doc.metadata or {}
        pages = doc.page_count
        front = ""
        for i in range(min(8, pages)):
            front += "\n" + doc[i].get_text()
            if len(front) > MAX_FRONT:
                break
        # A few pages from further on, where the story is, to guess the genre.
        inside = " ".join(doc[pages * i // 100].get_text() for i in (8, 15, 25, 35, 50, 60)) if pages > 20 else ""
    keywords = f"{m.get('keywords') or ''};{m.get('subject') or ''}"
    d = {
        "title": (m.get("title") or "").strip(),
        "authors": [a] if (a := (m.get("author") or "").strip()) else [],
        "subjects": [t.strip() for t in keywords.split(";") if t.strip()][:20],
        "text": re.sub(r"\s+", " ", front).strip()[:MAX_TEXT],
        "pages": pages,
        "clues": genres.clues(inside),
    }
    _front_matter(d, front)
    return d


def mobi_header(f) -> tuple[bytes, list[int]]:
    """First record of a MOBI/AZW and the position of all of them."""
    f.seek(0)
    head = f.read(78)
    if head[60:68] != b"BOOKMOBI":
        raise ValueError("not a MOBI")
    (count,) = struct.unpack(">H", head[76:78])
    table = f.read(8 * count)
    offsets = [struct.unpack(">L", table[i : i + 4])[0] for i in range(0, len(table) - 7, 8)]
    f.seek(offsets[0])
    return f.read(65536), offsets


def mobi_exth(r: bytes) -> list[tuple[int, bytes]]:
    """The metadata records («EXTH») of a MOBI."""
    records = []
    if struct.unpack(">L", r[128:132])[0] & 0x40:
        p = 16 + struct.unpack(">L", r[20:24])[0]
        if r[p : p + 4] == b"EXTH":
            (count,) = struct.unpack(">L", r[p + 8 : p + 12])
            p += 12
            for _ in range(min(count, 500)):
                if p + 8 > len(r):
                    break
                kind, size = struct.unpack(">LL", r[p : p + 8])
                if size < 8:
                    break
                records.append((kind, r[p + 8 : p + size]))
                p += size
    return records


def _mobi(path: Path) -> dict:
    with open(path, "rb") as f:
        r, _ = mobi_header(f)
    encoding = "utf-8" if struct.unpack(">L", r[28:32])[0] == 65001 else "cp1252"
    d: dict = {"authors": [], "subjects": []}
    start, size = struct.unpack(">LL", r[84:92])
    d["title"] = r[start : start + size].decode(encoding, "replace").strip()
    for kind, raw in mobi_exth(r):
        v = raw.decode(encoding, "replace").strip()
        if not v:
            continue
        if kind == 100:
            d["authors"].append(v)
        elif kind == 101:
            d["publisher"] = v
        elif kind == 103:
            d["description"] = strip_tags(v.encode())[:1500]
        elif kind == 104:
            d["isbn"] = normal_isbn(v)
        elif kind == 105:
            d["subjects"].append(v)
        elif kind == 106:
            d["year"] = sane_year(v)
        elif kind == 503:
            d["title"] = v
        elif kind == 524:
            d["language"] = v
    return d


class _Start:
    """The beginning of a file, for parsers that would otherwise read it whole."""

    def __init__(self, f, size: int):
        self.f, self.left = f, size

    def read(self, n: int = -1) -> bytes:
        b = self.f.read(self.left if n < 0 else min(n, self.left))
        self.left -= len(b)
        return b


def _fb2(f) -> dict:
    d: dict = {"authors": [], "subjects": []}
    for _, e in ET.iterparse(_Start(f, 20_000_000)):
        n = _name(e)
        if n == "title-info":
            for x in e:
                kind = _name(x)
                if kind == "author":
                    p = {_name(y): _text(y) for y in x}
                    author = " ".join(p[k] for k in ("first-name", "middle-name", "last-name") if p.get(k))
                    d["authors"] += [author] if author else []
                elif kind == "book-title":
                    d["title"] = _text(x)
                elif kind == "genre":
                    d["subjects"].append(_text(x).replace("_", " "))
                elif kind == "annotation":
                    d["description"] = _text(x)[:1500]
                elif kind == "sequence" and x.get("name"):
                    d["series"], d["number"] = x.get("name"), x.get("number") or ""
                elif kind == "lang":
                    d["language"] = _text(x)
        elif n == "publish-info":
            for x in e:
                if _name(x) == "publisher":
                    d["publisher"] = _text(x)
                elif _name(x) == "year":
                    d["year"] = sane_year(_text(x))
                elif _name(x) == "isbn":
                    d["isbn"] = normal_isbn(_text(x))
        elif n == "description":
            break  # what follows is the whole book
    return d


def _office(path: Path) -> dict:
    """DOCX and ODT. Like PDFs, their «author» is often whoever typed them."""
    d: dict = {"authors": [], "subjects": []}
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        meta = next((n for n in ("docProps/core.xml", "meta.xml") if n in names), None)
        for e in parse_xml(read_entry(z, meta, 2_000_000)).iter() if meta else ():
            n, t = _name(e), _text(e)
            if n == "title" and t:
                d["title"] = t
            elif n in ("creator", "initial-creator") and t and not d["authors"]:
                d["authors"].append(t)
            elif n == "language" and t:
                d["language"] = t
        body = next((n for n in ("word/document.xml", "content.xml") if n in names), None)
        front = strip_tags(re.sub(rb"</(?:w|text):p>", b"\n", _start_of(z, body, 200_000))) if body else ""
    d["text"] = front[:MAX_TEXT]
    _front_matter(d, front[:MAX_FRONT])
    return d


def _comic(path: Path) -> dict:
    d: dict = {"authors": [], "subjects": ["comic"]}
    with zipfile.ZipFile(path) as z:
        info = next((n for n in z.namelist() if n.lower().endswith("comicinfo.xml")), None)
        if info:
            v = {_name(e): _text(e) for e in parse_xml(read_entry(z, info, 2_000_000))}
            series, number = v.get("Series", ""), v.get("Number", "")
            d.update(
                title=v.get("Title") or f"{series} {number}".strip(),
                series=series,
                number=number,
                authors=[a.strip() for a in v.get("Writer", "").split(",") if a.strip()],
                publisher=v.get("Publisher", ""),
                language=v.get("LanguageISO", ""),
                year=sane_year(v.get("Year", "")),
                description=v.get("Summary", "")[:1500],
            )
    return d


def _txt(path: Path) -> dict:
    with open(path, "rb") as f:
        b = f.read(MAX_FRONT)
    try:
        if b[:2] in (b"\xff\xfe", b"\xfe\xff"):  # what Notepad calls «Unicode»
            b = b.decode("utf-16", "ignore").encode()
        t = b.decode("utf-8-sig", "ignore" if len(b) == MAX_FRONT else "strict")
    except UnicodeDecodeError:
        t = b.decode("cp1252", "replace")
    d: dict = {"authors": [], "subjects": [], "text": re.sub(r"\s+", " ", t).strip()[:MAX_TEXT]}
    for field, label in (("title", "Title|Título"), ("authors", "Author|Autora?"), ("language", "Language|Idioma")):
        if m := re.search(rf"(?m)^(?:{label}):[ \t]*(\S.{{1,100}}?)\s*$", t):  # as Project Gutenberg does
            d[field] = [m[1]] if field == "authors" else m[1]
    _front_matter(d, t)
    return d


def read(path: str) -> dict:
    """A book's own data. Never raises: a damaged file returns {'error': ...}."""

    def short(v):
        # No honest title has thousands of letters, and the main process has to handle these texts one by one.
        return v[: MAX_TEXT + 1] if isinstance(v, str) else [short(x) for x in v[:50]] if isinstance(v, list) else v

    return {k: short(v) for k, v in _read(path).items()}


def _read(path: str) -> dict:
    p = Path(long_path(path))
    try:
        with open(p, "rb") as f:
            head = f.read(1024)
        if not head:
            return {"error": "The file is damaged or is not what its name says"}
        ext = p.suffix.lower().strip()
        # The content rules, not the name: there are PDFs saved as .epub and the other way round.
        if head.startswith(b"%PDF-") or (ext == ".pdf" and b"%PDF-" in head):  # the format lets something go before
            return {**_pdf(p), "loose": True}
        if head[60:68] == b"BOOKMOBI":
            return _mobi(p)
        if ext == ".fb2":
            with open(p, "rb") as f:
                return _fb2(f)
        if ext in (".docx", ".odt"):
            return {**_office(p), "loose": True}
        if ext == ".cbz":
            return _comic(p)
        if ext in (".cbr", ".cb7"):
            return {"subjects": ["comic"]}
        if ext == ".txt":
            return {**_txt(p), "loose": True}
        if ext == ".epub" or (head.startswith(b"PK\3\4") and b"mimetype" in head[:68]):
            return _epub(p)
        if ext == ".pdf":
            return {"error": "The file is damaged or is not what its name says"}
        return {}
    except PermissionError:
        return {"error": "No permission to read the file"}
    except OSError:
        return {"error": "The file could not be read"}
    except Exception:
        return {"error": "The file is damaged or is not what its name says"}


def read_all(
    paths, progress=lambda done, total: None, cancelled=lambda: False, processes: int | None = None, function=read
) -> dict[str, dict]:
    """Read books in helper processes: {path: data}, in the given order. One bad file does not stop the rest."""
    paths = [str(p) for p in paths]
    result: dict[str, dict] = {}
    last = 0.0

    def done(path: str, data: dict) -> None:
        nonlocal last
        result[path] = data
        if time.monotonic() - last > 0.1 or len(result) == len(paths):
            last = time.monotonic()
            progress(len(result), len(paths))

    if paths:
        workers.run(function, paths, done, cancelled, processes)
    return {p: result[p] for p in paths if p in result}
