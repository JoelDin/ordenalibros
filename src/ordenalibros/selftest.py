"""`ordenalibros --self-test`: checks that an installed or packaged copy has everything it needs."""
from __future__ import annotations

import os
import ssl
import tempfile
import traceback
import zipfile
from pathlib import Path

_OPF = """<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0"><metadata
xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{title}</dc:title><dc:creator>{author}</dc:creator>
<dc:language>en</dc:language></metadata><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>
</manifest><spine><itemref idref="a"/></spine></package>"""
_CONTAINER = """<?xml version="1.0"?><container version="1.0"
xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="b.opf"
media-type="application/oebps-package+xml"/></rootfiles></container>"""


def _epub(path: Path, title: str, author: str) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", _CONTAINER)
        z.writestr("b.opf", _OPF.format(title=title, author=author))
        z.writestr("a.xhtml", f"<html xmlns='http://www.w3.org/1999/xhtml'><body><p>{title}</p></body></html>")


def _pdf(path: Path) -> None:
    import pymupdf

    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "Emma, by Jane Austen")
        doc.set_metadata({"title": "Emma", "author": "Jane Austen"})
        doc.save(str(path))


def _check(work: Path) -> None:
    from ordenalibros import core, i18n

    library = work / "books"
    library.mkdir()
    _epub(library / "persuasion.epub", "Persuasion", "Jane Austen")
    _epub(library / "middlemarch.epub", "Middlemarch", "George Eliot")
    _pdf(library / "emma.pdf")
    books = core.analyze(library).books  # always read in helper processes, also when there are few files
    found = {(b.title, b.author) for b in books}
    wanted = {("Persuasion", "Jane Austen"), ("Middlemarch", "George Eliot"), ("Emma", "Jane Austen")}
    assert found == wanted, f"the books were not recognised: {found}"
    pdf = next(b for b in books if b.title == "Emma")
    assert core.cover(pdf), "the PDF page could not be drawn"

    from ordenalibros.gui.keeper import shrink

    core.offline.save(library, books)
    assert len(core.offline.load(library).books) == 3, "the library cannot be seen without its disk"
    thumbnails = core.offline.Thumbnails(library)
    core.offline.keep_covers(thumbnails, books, shrink, 400)
    assert (thumbnails.get(pdf) or b"")[8:12] == b"WEBP", "covers cannot be saved"
    thumbnails.close()

    for code in ("es", "gl"):
        i18n.set_language(code)
        assert i18n.tr("Library") == "Biblioteca", f"translation {code} is missing"

    report = core.copy(core.plan(books, work / "sorted"))
    assert report.count(core.CopyStatus.COPIED) == 3, "the copy failed"
    assert core.export(work / "list.xlsx", books, "xlsx", library).stat().st_size, "the spreadsheet is empty"

    from PySide6.QtGui import QFontDatabase

    from ordenalibros.gui.app import make_app
    from ordenalibros.gui.dialogs import Emblem
    from ordenalibros.gui.theme import BOOK_FONT, UI_FONT
    from ordenalibros.gui.window import MainWindow

    app = make_app(["ordenalibros"])
    assert {BOOK_FONT, UI_FONT} <= set(QFontDatabase.families()), "the fonts are missing"
    assert Emblem.renderer().isValid(), "the icon is missing"
    window = MainWindow()
    window.grab()
    window.shut_down()
    app.processEvents()

    assert ssl.create_default_context().cert_store_stats()["x509_ca"] > 0, "there are no certificates for https"


def run(say) -> int:
    with tempfile.TemporaryDirectory(prefix="ordenalibros-test-", ignore_cleanup_errors=True) as work:
        # Neither the screen nor the settings of the user take part.
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA"):
            os.environ[name] = str(Path(work, "home"))
        from PySide6.QtCore import QSettings

        QSettings.setDefaultFormat(QSettings.Format.IniFormat)  # not the registry nor the macOS preferences
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(Path(work, "home")))
        try:
            _check(Path(work))
        except Exception:
            say(traceback.format_exc())
            return 1
    say("OK")
    return 0
