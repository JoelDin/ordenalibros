"""Tiny books made on the fly."""

import hashlib
import struct
import zipfile
from html import escape

CONTAINER = (
    '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
    '<rootfile full-path="OEBPS/c.opf"/></rootfiles></container>'
)


def epub(path, title="", author="", series="", number="", tags=(), text="Hola", extra="", manifest="", files=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = f"<dc:title>{escape(title)}</dc:title>" + (f"<dc:creator>{escape(author)}</dc:creator>" if author else "")
    meta += "".join(f"<dc:subject>{escape(t)}</dc:subject>" for t in tags) + extra
    if series:
        meta += f'<meta name="calibre:series" content="{escape(series)}"/>'
        meta += f'<meta name="calibre:series_index" content="{number}"/>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr(
            "OEBPS/c.opf",
            '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            f'xmlns:opf="http://www.idpf.org/2007/opf"><metadata>{meta}</metadata><manifest>'
            f'<item id="a" href="a.xhtml"/>{manifest}</manifest><spine><itemref idref="a"/></spine></package>',
        )
        z.writestr("OEBPS/a.xhtml", f"<html><head><title>x</title></head><body><p>{text}</p></body></html>")
        for name, content in (files or {}).items():
            z.writestr(name, content)
    return path


def pdf(path, text="", password=None, **meta):
    import pymupdf

    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        page = doc.new_page()
        for i, line in enumerate(text.split("\n")):
            page.insert_text((50, 50 + 15 * i), line, fontsize=8)
        doc.set_metadata(meta)
        options = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": password, "owner_pw": "o"} if password else {}
        doc.save(str(path), **options)
    return path


def mobi(path, title, author, tags=(), language="es", image=None):
    """The smallest MOBI with metadata, and optionally a cover."""
    records = [(100, author.encode()), (524, language.encode()), (503, title.encode())]
    records += [(105, t.encode()) for t in tags]
    if image:
        records.append((201, struct.pack(">L", 0)))
    exth = b"".join(struct.pack(">LL", kind, len(v) + 8) + v for kind, v in records)
    exth = b"EXTH" + struct.pack(">LL", len(exth) + 12, len(records)) + exth
    header = bytearray(16 + 232)
    header[16:20] = b"MOBI"
    struct.pack_into(">L", header, 20, 232)
    struct.pack_into(">L", header, 28, 65001)
    struct.pack_into(">LL", header, 84, len(header) + len(exth), len(title.encode()))
    struct.pack_into(">L", header, 108, 1)
    struct.pack_into(">L", header, 128, 0x40)
    first = bytes(header) + exth + title.encode()
    contents = [first, *([image, b"end"] if image else [])]
    head = bytearray(78)
    head[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", head, 76, len(contents))
    position, table = 78 + 8 * len(contents), b""
    for i, c in enumerate(contents):
        table += struct.pack(">LL", position, i)
        position += len(c)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(head) + table + b"".join(contents))
    return path


def picture(width=300, height=450, kind="png"):
    import pymupdf

    p = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height))
    p.set_rect(p.irect, (200, 40, 40))
    return p.tobytes(kind)


def snapshot(folder):
    """Content and dates of everything in a folder."""
    return {
        str(p): (hashlib.sha1(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }
