"""Covers: the picture inside the book or the first page of a PDF. Decoded in a helper process that may crash."""

from __future__ import annotations

import atexit
import posixpath
import re
import struct
import threading
import zipfile
from pathlib import Path
from urllib.parse import unquote

from . import workers
from .model import Book
from .readers import _name, _start_of, find_opf, mobi_exth, mobi_header, open_pdf, parse_xml, read_entry

HEIGHT = 600
MAX_IMAGE = 30_000_000
_IMAGE = re.compile(r"\.(?:jpe?g|png|gif|bmp|webp)$", re.I)
_ORDER = (".epub", ".azw3", ".mobi", ".azw", ".prc", ".cbz", ".pdf")


def _shrink(image: bytes, height: int) -> bytes | None:
    """A JPEG of at most that height. Whatever cannot be decoded is not a cover."""
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    kind = (
        "png"
        if image.startswith(b"\x89PNG")
        else "gif"
        if image.startswith(b"GIF8")
        else "jpeg"
        if image.startswith(b"\xff\xd8")
        else "bmp"
        if image.startswith(b"BM")
        else None
    )
    if not kind:
        return None
    with pymupdf.open(stream=image, filetype=kind) as doc:
        return _render(doc[0], height)


def _render(page, height: int) -> bytes | None:
    import pymupdf

    w, h = page.rect.width, page.rect.height
    if w < 2 or h < 2 or not 0.1 < w / h < 10:
        return None
    scale = height / h  # pages are measured in points and pictures in pixels: both end at the same height
    if w * scale > height * 2:
        scale = height * 2 / w
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("jpeg", jpg_quality=82)


def _epub_cover(path: Path) -> bytes | None:
    with zipfile.ZipFile(path) as z:
        opf = find_opf(z)
        base = posixpath.dirname(opf)
        root = parse_xml(read_entry(z, opf, 5_000_000))
        names = {n.lower(): n for n in z.namelist()}

        def inside(folder: str, href: str) -> str:
            return names.get(posixpath.normpath(posixpath.join(folder, unquote(href.split("#")[0]))).lower(), "")

        items = [e for e in root.iter() if _name(e) == "item"]
        wanted = next((e.get("content") for e in root.iter() if _name(e) == "meta" and e.get("name") == "cover"), None)
        images = [
            e for e in items if (e.get("media-type") or "").startswith("image/") and "svg" not in e.get("media-type")
        ]
        choices = [e for e in images if "cover-image" in (e.get("properties") or "").split()]
        choices += [e for e in images if wanted and wanted in (e.get("id"), e.get("href"))]
        choices += [e for e in images if re.search(r"cover|portada|cubierta", f"{e.get('id')} {e.get('href')}", re.I)]
        found = [inside(base, e.get("href") or "") for e in choices]
        if not any(found):  # the first picture of the first pages
            pages = {e.get("id"): e.get("href") or "" for e in items}
            for ref in [e.get("idref") for e in root.iter() if _name(e) == "itemref"][:3]:
                page = inside(base, pages.get(ref, ""))
                m = page and re.search(
                    rb"""<(?:img|image)\b[^>]*?(?:src|href)\s*=\s*["']([^"']+)""", _start_of(z, page, 60_000)
                )
                if m:
                    found.append(inside(posixpath.dirname(page), m[1].decode("utf-8", "replace")))
        name = next(filter(None, found), None)
        return read_entry(z, name, MAX_IMAGE) if name else None


def _mobi_cover(path: Path) -> bytes | None:
    with open(path, "rb") as f:
        r, offsets = mobi_header(f)
        (first,) = struct.unpack(">L", r[108:112])
        values = {
            kind: struct.unpack(">L", raw)[0] for kind, raw in mobi_exth(r) if kind in (201, 202) and len(raw) == 4
        }
        for kind in (201, 202):  # cover, thumbnail
            i = first + values.get(kind, 0xFFFFFFFF)
            if i + 1 < len(offsets) and 0 < offsets[i + 1] - offsets[i] < MAX_IMAGE:
                f.seek(offsets[i])
                return f.read(offsets[i + 1] - offsets[i])
    return None


def _comic_cover(path: Path) -> bytes | None:
    with zipfile.ZipFile(path) as z:
        pages = sorted(
            (n for n in z.namelist() if _IMAGE.search(n) and "__macosx" not in n.lower()),
            key=lambda n: re.sub(r"\d+", lambda m: m[0].zfill(8), n.lower()),
        )  # page 2 before page 10
        return read_entry(z, pages[0], MAX_IMAGE) if pages else None


def extract(job: tuple[str, int]) -> bytes | None:
    """Cover of one file, or None. Never raises."""
    path, height = Path(job[0]), job[1]
    try:
        with open(path, "rb") as f:
            head = f.read(68)
        if head.startswith(b"%PDF-"):
            with open_pdf(path) as doc:
                return None if doc.needs_pass else _render(doc[0], height)
        if head[60:68] == b"BOOKMOBI":
            image = _mobi_cover(path)
        elif path.suffix.lower() == ".cbz":
            image = _comic_cover(path)
        elif head.startswith(b"PK\3\4") and path.suffix.lower() == ".epub":
            image = _epub_cover(path)
        else:
            return None
        return _shrink(image, height) if image else None
    except Exception:
        return None


_lock = threading.Lock()
_worker: workers.Worker | None = None


def _stop() -> None:
    global _worker
    if _worker:
        _worker.kill()
        _worker = None


atexit.register(_stop)


def cover(book: Book, height: int = HEIGHT) -> bytes | None:
    """The cover as a JPEG, or None. May be called from any thread; calls wait for each other."""
    global _worker
    files = [f for f in book.files if f.suffix.lower() in _ORDER]
    for file in sorted(files, key=lambda f: _ORDER.index(f.suffix.lower())):
        with _lock:
            try:
                _worker = _worker or workers.Worker(extract)
                image = _worker.call((str(file), height), timeout=20)
            except (EOFError, OSError):  # includes TimeoutError
                _stop()
                continue
        if image:
            return image
    return None
