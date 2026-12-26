"""Write a demo library: about 60 public-domain books with the disorder of a real folder.

    python scripts/make_demo.py FOLDER [--contact-sheet covers.png]

Titles, authors and dates are real; the text inside is an original placeholder. Running it twice gives the same files.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import uuid
import zipfile
from dataclasses import dataclass
from html import escape
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import demo_covers  # noqa: E402  (the platform must be chosen before Qt loads)
import pymupdf  # noqa: E402
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

PUBLISHER = "Demo Classics"


@dataclass(frozen=True)
class Demo:
    file: str  # where it is, with its untidy name
    title: str
    author: str
    language: str
    year: int
    genre: str
    cover: str  # "layout art palette"
    about: str
    series: str = ""
    number: int = 0
    # What the file says about itself: "full", "none" (only the file name helps), "title" (the author is missing) or
    # "junk" (what a scanner or a word processor leaves).
    metadata: str = "full"


DOYLE, BURROUGHS, BAUM = "Arthur Conan Doyle", "Edgar Rice Burroughs", "L. Frank Baum"
GALDOS, VERNE, ROSALIA = "Benito Pérez Galdós", "Jules Verne", "Rosalía de Castro"
HOLMES, BARSOOM, OZ, EPISODIOS = "Sherlock Holmes", "Barsoom", "Oz", "Episodios Nacionales"
MYSTERY, SF, FANTASY, HISTORICAL = "Mystery", "Science fiction", "Fantasy", "Historical fiction"

BOOKS = [
    # Series
    Demo("Downloads/doyle_-_study_in_scarlet (1).epub", "A Study in Scarlet", DOYLE, "en", 1887, MYSTERY,
         "cloth magnifier oxblood", "A doctor back from the war shares rooms with a man who reads crimes like books.",
         HOLMES, 1),
    Demo("Downloads/ACD 02 the sign of the four [ebook].epub", "The Sign of the Four", DOYLE, "en", 1890, MYSTERY,
         "cloth pipe forest", "A pearl arrives by post every year, until the sender asks for a meeting.", HOLMES, 2),
    Demo("Sherlock/Adventures of Sherlock Holmes, The - Conan Doyle.epub", "The Adventures of Sherlock Holmes", DOYLE,
         "en", 1892, MYSTERY, "cloth violin navy", "Twelve small mysteries, and one woman who was never outwitted.",
         HOLMES, 3),
    Demo("Sherlock/sh_memoirs_v2_final.epub", "The Memoirs of Sherlock Holmes", DOYLE, "en", 1893, MYSTERY,
         "cloth hat plum", "Early cases, a missing racehorse and a path above a waterfall.", HOLMES, 4),
    Demo("Sherlock/Hound_Baskervilles.epub", "The Hound of the Baskervilles", DOYLE, "en", 1902, MYSTERY,
         "poster scene_moor slate", "A family legend leaves footprints on the moor.", HOLMES, 5),
    Demo("New folder (2)/A PRINCESS OF MARS.epub", "A Princess of Mars", BURROUGHS, "en", 1917, SF,
         "poster scene_desert mars", "A soldier wakes under two moons, on a dying world at war.", BARSOOM, 1),
    Demo("New folder (2)/burroughs-gods-of-mars-1918.epub", "The Gods of Mars", BURROUGHS, "en", 1918, SF,
         "poster scene_planet dusk", "Something waits at the end of the river everyone follows.", BARSOOM, 2),
    Demo("New folder (2)/Barsoom 3 - Warlord of Mars.epub", "The Warlord of Mars", BURROUGHS, "en", 1919, SF,
         "poster scene_mountains rust", "A chase from pole to pole across the red planet.", BARSOOM, 3),
    Demo("New folder (2)/Thuvia Maid of Mars_ERB.epub", "Thuvia, Maid of Mars", BURROUGHS, "en", 1920, SF,
         "poster scene_desert violet", "A kidnapped princess and an army made of thought.", BARSOOM, 4),
    Demo("kids/wizard_of_oz_(baum).epub", "The Wonderful Wizard of Oz", BAUM, "en", 1900, FANTASY,
         "poster scene_road emerald", "A cyclone, a yellow road and three companions who lack nothing.", OZ, 1),
    Demo("kids/Oz 2.epub", "The Marvelous Land of Oz", BAUM, "en", 1904, FANTASY, "deco star emerald",
         "A boy, a pumpkin-headed man and a sawhorse run away from a witch.", OZ, 2),
    Demo("kids/OZMA OF OZ - L F Baum.epub", "Ozma of Oz", BAUM, "en", 1907, FANTASY, "deco crown ruby",
         "Washed ashore with a talking hen, a girl meets a mechanical man.", OZ, 3),
    Demo("kids/baum_oz_04.epub", "Dorothy and the Wizard in Oz", BAUM, "en", 1908, FANTASY, "deco balloon teal",
         "An earthquake opens the way to a country of glass, deep below.", OZ, 4),
    Demo("Libros/Galdos/01 trafalgar.epub", "Trafalgar", GALDOS, "es", 1873, HISTORICAL, "poster scene_sea sea",
         "Un muchacho de Cádiz embarca con su amo la víspera de la batalla.", EPISODIOS, 1),
    Demo("Libros/Galdos/La corte de Carlos IV.epub", "La corte de Carlos IV", GALDOS, "es", 1873, HISTORICAL,
         "band mask ruby", "Teatro, intrigas y secretos entre bastidores de un reino que se tambalea.", EPISODIOS, 2),
    Demo("Libros/Galdos/19 marzo y 2 mayo.epub", "El 19 de marzo y el 2 de mayo", GALDOS, "es", 1873, HISTORICAL,
         "band flame rust", "Madrid se levanta y Gabriel busca a Inés entre la multitud.", EPISODIOS, 3),
    Demo("Libros/Galdos/bailen_ok.epub", "Bailén", GALDOS, "es", 1873, HISTORICAL, "band star ochre",
         "Un ejército improvisado espera bajo el sol de julio.", EPISODIOS, 4),
    Demo("Libros/Galdos/Napoleón en Chamartín.epub", "Napoleón en Chamartín", GALDOS, "es", 1874, HISTORICAL,
         "band bicorne navy", "El emperador llega a las puertas de una ciudad que discute qué hacer.", EPISODIOS, 5),
    # English
    Demo("Ebooks 2019/Austen, Jane - Pride and Prejudice.epub", "Pride and Prejudice", "Jane Austen", "en", 1813,
         "Romance", "label pattern_leaves+fan rose", "Two proud people take a whole novel to change their minds."),
    Demo("Ebooks 2019/frankenstein_shelley.epub", "Frankenstein", "Mary Shelley", "en", 1818, "Horror",
         "type_only flame night", "A student gives life to something and cannot bear to look at it."),
    Demo("Ebooks 2019/Dracula (Bram Stoker) [v5.0].epub", "Dracula", "Bram Stoker", "en", 1897, "Horror",
         "type_only bat blood", "Letters and diaries follow a count who wants to move to London."),
    Demo("Ebooks 2019/mobydick.epub", "Moby-Dick", "Herman Melville", "en", 1851, "Adventure", "band whale ice",
         "A captain chases one animal across every ocean."),
    Demo("Ebooks 2019/alice-in-wonderland-FINAL.epub", "Alice’s Adventures in Wonderland", "Lewis Carroll", "en", 1865,
         "Fantasy", "label pattern_diamonds+key ruby", "Down a rabbit hole, where logic is polite and quite mad."),
    Demo("Ebooks 2019/wells time machine.epub", "The Time Machine", "H. G. Wells", "en", 1895, SF,
         "swiss hourglass sun", "A dinner guest arrives late, from the year 802,701."),
    Demo("Ebooks 2019/HG Wells - The War of the Worlds.epub", "The War of the Worlds", "H. G. Wells", "en", 1898, SF,
         "poster scene_city rust", "Something falls on a quiet common outside London."),
    Demo("Ebooks 2019/treasure_island_stevenson.epub", "Treasure Island", "Robert Louis Stevenson", "en", 1883,
         "Adventure", "poster scene_island sky", "A map, a one-legged cook and a crew nobody should trust."),
    Demo("Ebooks 2019/Robert Louis Stevenson - Strange Case of Dr Jekyll and Mr Hyde.epub",
         "Strange Case of Dr Jekyll and Mr Hyde", "Robert Louis Stevenson", "en", 1886, "Horror",
         "swiss candle mint", "A lawyer wonders why his friend protects such an unpleasant man.", metadata="none"),
    Demo("kindle backup/B0084 dorian.epub", "The Picture of Dorian Gray", "Oscar Wilde", "en", 1890, "Fiction",
         "deco eye plum", "A portrait grows old so that its model does not have to."),
    Demo("kindle backup/Emily Bronte - Wuthering Heights.epub", "Wuthering Heights", "Emily Brontë", "en", 1847,
         "Fiction", "poster scene_mountains mist", "Two houses on a windy hill, and a love that ruins both."),
    Demo("kindle backup/jane_eyre.epub", "Jane Eyre", "Charlotte Brontë", "en", 1847, "Romance", "band candle blush",
         "A governess hears laughter behind a locked door."),
    Demo("kindle backup/great expectations - dickens.epub", "Great Expectations", "Charles Dickens", "en", 1861,
         "Fiction", "swiss anchor cream", "A blacksmith’s boy receives a fortune and guesses wrongly who sent it."),
    Demo("kindle backup/walden.epub", "Walden", "Henry David Thoreau", "en", 1854, "Essays", "type_only tree pine",
         "Two years, two months and two days beside a pond."),
    Demo("kindle backup/poe_raven_and_other_poems.epub", "The Raven and Other Poems", "Edgar Allan Poe", "en", 1845,
         "Poetry", "band raven sand", "A midnight visitor with a vocabulary of one word."),
    Demo("kindle backup/Jack London - The Call of the Wild.epub", "The Call of the Wild", "Jack London", "en", 1903,
         "Adventure", "poster scene_forest pine", "A stolen dog learns the law of the north.", metadata="none"),
    Demo("kids/The Secret Garden.epub", "The Secret Garden", "Frances Hodgson Burnett", "en", 1911, "Children",
         "label pattern_leaves+key forest", "A sour girl, a buried key and a door under the ivy."),
    Demo("kids/wind_in_willows.epub", "The Wind in the Willows", "Kenneth Grahame", "en", 1908, "Children",
         "label pattern_waves+tree mint", "Mole gives up on spring cleaning and discovers the river."),
    Demo("kids/Little Women - Alcott.epub", "Little Women", "Louisa May Alcott", "en", 1868, "Fiction",
         "deco rose blush", "Four sisters, one winter and very little money."),
    Demo("Ebooks 2019/gatsby.epub", "The Great Gatsby", "F. Scott Fitzgerald", "en", 1925, "Fiction",
         "deco compass night", "Every party is for someone who has not come yet."),
    # Spanish
    Demo("Libros/Cervantes - Don Quijote de la Mancha.epub", "Don Quijote de la Mancha", "Miguel de Cervantes", "es",
         1605, "Classics", "poster scene_windmills sun", "Un hidalgo lee demasiado y sale a arreglar el mundo."),
    Demo("Libros/la regenta (clarin).epub", "La Regenta", "Leopoldo Alas «Clarín»", "es", 1884, "Fiction",
         "cloth fan umber", "Una ciudad entera vigila a una mujer que se aburre."),
    Demo("Libros/niebla_unamuno.epub", "Niebla", "Miguel de Unamuno", "es", 1914, "Fiction", "type_only eye mist",
         "Un personaje va a Salamanca a discutir con su autor."),
    Demo("Libros/Fortunata y Jacinta.epub", "Fortunata y Jacinta", GALDOS, "es", 1887, "Fiction", "swiss heart blush",
         "Dos mujeres, un mismo hombre y todo Madrid alrededor."),
    Demo("Libros/PARDO BAZAN los pazos de ulloa.epub", "Los pazos de Ulloa", "Emilia Pardo Bazán", "es", 1886,
         "Fiction", "cloth wolf forest", "Un cura joven llega a una casa que se cae, y no solo por el tejado."),
    Demo("Libros/becquer-rimas.epub", "Rimas y leyendas", "Gustavo Adolfo Bécquer", "es", 1871, "Poetry",
         "label pattern_stars+quill navy", "Arpas olvidadas, ojos verdes y campanas que suenan solas."),
    Demo("Libros/Calderón de la Barca - La vida es sueño.epub", "La vida es sueño", "Pedro Calderón de la Barca", "es",
         1636, "Drama", "deco key navy", "Un príncipe encerrado despierta un día en palacio.", metadata="none"),
    Demo("Libros/don juan tenorio.epub", "Don Juan Tenorio", "José Zorrilla", "es", 1844, "Drama",
         "type_only mask ruby", "Una apuesta, un convento y un convidado de piedra."),
    Demo("Libros/quiroga cuentos selva.epub", "Cuentos de la selva", "Horacio Quiroga", "es", 1918, "Children",
         "label pattern_leaves+butterfly emerald", "Flamencos con medias, un loro pelado y una tortuga agradecida."),
    Demo("Libros/martin_fierro.epub", "Martín Fierro", "José Hernández", "es", 1872, "Poetry", "swiss star ochre",
         "Un gaucho canta lo que le han quitado."),
    Demo("Libros/Valle-Inclán - Luces de bohemia.epub", "Luces de bohemia", "Ramón del Valle-Inclán", "es", 1924,
         "Drama", "poster scene_city night", "La última noche de un poeta ciego por las calles de Madrid."),
    # Galician
    Demo("Galego/cantares gallegos.epub", "Cantares gallegos", ROSALIA, "gl", 1863, "Poetry",
         "label pattern_tiles+shell navy", "Romarías, gaitas e saudade na voz dun pobo."),
    Demo("Galego/Rosalia - Follas novas.epub", "Follas novas", ROSALIA, "gl", 1880, "Poetry", "swiss butterfly mint",
         "Versos de sombra, de ausencia e das viúvas dos vivos."),
    Demo("Galego/aires_da_miña_terra.epub", "Aires da miña terra", "Manuel Curros Enríquez", "gl", 1880, "Poetry",
         "poster scene_forest teal", "Poemas da aldea que incomodaron a moita xente."),
    Demo("Galego/Curros Enriquez - O divino sainete.epub", "O divino sainete", "Manuel Curros Enríquez", "gl", 1888,
         "Poetry", "band mask pine", "Unha viaxe a Roma en tren, con sorna e en tercetos.", metadata="none"),
    Demo("Galego/pondal.epub", "Queixumes dos pinos", "Eduardo Pondal", "gl", 1886, "Poetry", "cloth tree teal",
         "O vento nos piñeiros lembra os tempos dos bardos."),
    Demo("Galego/maxina.epub", "Maxina ou a filla espúrea", "Marcial Valladares", "gl", 1880, "Fiction",
         "cloth rose slate", "Unha rapaza sen pai coñecido e un segredo gardado moitos anos."),
    # French
    Demo("Français/verne_20000_lieues.epub", "Vingt mille lieues sous les mers", VERNE, "fr", 1870, SF,
         "poster scene_depths abyss", "Un savant monte à bord du navire qu’il prenait pour un monstre."),
    Demo("Français/Le tour du monde en 80 jours.epub", "Le Tour du monde en quatre-vingts jours", VERNE, "fr", 1873,
         "Adventure", "poster scene_globe sky", "Un pari, une montre et un valet qui perd ses pantoufles."),
    Demo("Français/Jules Verne - Voyage au centre de la Terre.epub", "Voyage au centre de la Terre", VERNE, "fr", 1864,
         SF, "poster scene_cave mars", "Un volcan d’Islande sert de porte d’entrée."),
    Demo("Français/les miserables - hugo.epub", "Les Misérables", "Victor Hugo", "fr", 1862, "Historical fiction",
         "type_only candle sand", "Un pain volé, deux chandeliers et un policier obstiné."),
    Demo("Français/bovary.epub", "Madame Bovary", "Gustave Flaubert", "fr", 1857, "Fiction",
         "label pattern_scallops+rose blush", "Elle voulait vivre dans les romans qu’elle lisait."),
    Demo("Français/Monte-Cristo.epub", "Le Comte de Monte-Cristo", "Alexandre Dumas", "fr", 1846, "Adventure",
         "deco anchor sea", "Quatorze ans de prison laissent le temps de faire des plans."),
    Demo("Français/baudelaire - les fleurs du mal.epub", "Les Fleurs du mal", "Charles Baudelaire", "fr", 1857,
         "Poetry", "band rose violet", "La beauté cherchée là où personne ne regardait."),
    Demo("Français/lupin.epub", "Arsène Lupin, gentleman-cambrioleur", "Maurice Leblanc", "fr", 1907, MYSTERY,
         "swiss hat ice", "Le voleur le plus poli de France est arrêté dès la première page."),
    # Files that need a person: this is what the review list is for
    Demo("Scans/scan_0043.pdf", "The Yellow Wallpaper", "Charlotte Perkins Gilman", "en", 1892, "Short stories",
         "label pattern_scallops+eye sun", "A room, a rest cure and a pattern that moves.", metadata="junk"),
    Demo("Scans/documento1.pdf", "Beowulf", "", "en", 1815, "Poetry", "swiss wolf slate",
         "A hall, a monster and a stranger from over the sea.", metadata="junk"),
    Demo("Downloads/sleepy hollow.epub", "The Legend of Sleepy Hollow", "Washington Irving", "en", 1820, "Horror",
         "poster scene_forest dusk", "A schoolmaster rides home late, and not alone.", metadata="title"),
    Demo("Downloads/ebook(3).epub", "Lazarillo de Tormes", "", "es", 1554, "Classics", "cloth candle umber",
         "Un niño sirve a muchos amos y aprende a comer sin que lo vean.", metadata="title"),
]
# The same work again in another format, and exact copies of a file in another folder.
ALSO_PDF = {
    "Dracula": "Downloads/dracula-stoker.pdf",
    "Pride and Prejudice": "Scans/Pride and Prejudice - Jane Austen.pdf",
    "Don Quijote de la Mancha": "Libros/Don Quijote de la Mancha - Miguel de Cervantes.pdf",
}
COPIES = {
    "A Study in Scarlet": "kindle backup/A Study in Scarlet.epub",
    "The Time Machine": "Downloads/wells time machine (1).epub",
    "Cantares gallegos": "Libros/cantares gallegos - copia.epub",
    "Moby-Dick": "New folder (2)/mobydick.epub",
}
SAMPLE = {
    "en": ("Chapter One", "This is a sample page of the OrdenaLibros demo library. The real book is in the public "
           "domain and can be read for free in many places. The rain had stopped, the lamp was lit, and somebody had "
           "left all the books on the floor again."),
    "es": ("Capítulo primero", "Esta es una página de muestra de la biblioteca de prueba de OrdenaLibros. La obra "
           "verdadera es de dominio público y se puede leer gratis en muchos sitios. Había dejado de llover, la "
           "lámpara estaba encendida y alguien había vuelto a dejar los libros por el suelo."),
    "gl": ("Capítulo primeiro", "Esta é unha páxina de mostra da biblioteca de proba de OrdenaLibros. A obra "
           "verdadeira é de dominio público e pódese ler de balde en moitos sitios. Deixara de chover, a lámpada "
           "estaba acesa e alguén volvera deixar os libros polo chan."),
    "fr": ("Chapitre premier", "Ceci est une page d’exemple de la bibliothèque de démonstration d’OrdenaLibros. "
           "L’œuvre véritable est dans le domaine public et se lit gratuitement un peu partout. La pluie avait cessé, "
           "la lampe était allumée et quelqu’un avait encore laissé tous les livres par terre."),
}
ANONYMOUS = {"en": "Anonymous", "es": "Anónimo"}
PAGE = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml"{attributes} lang="{language}" xml:lang="{language}">
<head><title>{title}</title></head>
<body>{body}</body>
</html>
"""


def cover_image(book: Demo) -> QImage:
    layout, art, palette = book.cover.split()
    return demo_covers.draw(book.title, book.author or ANONYMOUS[book.language], layout, art, palette)


def package(book: Demo) -> str:
    """The OPF file, where an EPUB says what it is."""
    e = escape
    title, facts = "Unknown", ["<dc:creator>Unknown</dc:creator>"]
    if book.metadata != "none":
        title, facts = book.title, []
    if book.metadata == "full":
        facts = [f"<dc:creator>{e(book.author)}</dc:creator>", f"<dc:date>{book.year}</dc:date>",
                 f"<dc:publisher>{PUBLISHER}</dc:publisher>", f"<dc:subject>{book.genre}</dc:subject>",
                 f"<dc:description>{e(book.about)}</dc:description>"]
        if book.series:
            facts += [f'<meta name="calibre:series" content="{e(book.series)}"/>',
                      f'<meta name="calibre:series_index" content="{book.number}"/>']
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, f"ordenalibros-demo/{book.title}")
    lines = "\n    ".join(facts)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">urn:uuid:{identifier}</dc:identifier>
    <dc:title>{e(title)}</dc:title>
    <dc:language>{book.language}</dc:language>
    {lines}
    <meta name="cover" content="cover"/>
    <meta property="dcterms:modified">2020-01-01T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="first" href="cover.xhtml" media-type="application/xhtml+xml"/>
    <item id="text" href="text.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="first"/><itemref idref="text"/></spine>
</package>
"""


def write_epub(path: Path, book: Demo, jpeg: bytes) -> None:
    heading, paragraph = SAMPLE[book.language]
    page = dict(language=book.language, title=escape(heading), attributes="")
    parts = {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": '<?xml version="1.0"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        "OEBPS/content.opf": package(book),
        "OEBPS/nav.xhtml": PAGE.format(**page | {"attributes": ' xmlns:epub="http://www.idpf.org/2007/ops"'}, body=(
            f'<nav epub:type="toc"><ol><li><a href="text.xhtml">{escape(heading)}</a></li></ol></nav>')),
        "OEBPS/cover.xhtml": PAGE.format(**page, body='<div><img src="cover.jpg" alt=""/></div>'),
        "OEBPS/text.xhtml": PAGE.format(**page, body=f"<h1>{escape(heading)}</h1><p>{escape(paragraph)}</p>"),
        "OEBPS/cover.jpg": jpeg,
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in parts.items():
            # Fixed date and system, or every run would give different files. The format wants "mimetype" uncompressed.
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_STORED if name in ("mimetype", "OEBPS/cover.jpg") else zipfile.ZIP_DEFLATED
            archive.writestr(info, data)


def write_pdf(path: Path, book: Demo, jpeg: bytes) -> None:
    heading, paragraph = SAMPLE[book.language]
    with pymupdf.open("jpeg", jpeg) as picture:
        first = picture.convert_to_pdf()  # unlike insert_image, it does not make up a random name for the image
    with pymupdf.open("pdf", first) as document:
        for _ in range(3):
            page = document.new_page(width=400, height=600)
            page.insert_text((50, 80), heading, fontsize=20, fontname="tibo")
            page.insert_textbox(pymupdf.Rect(50, 110, 350, 550), paragraph, fontsize=12, fontname="tiro")
        moment = "D:20200101000000Z"
        info = {"creationDate": moment, "modDate": moment}
        if book.metadata == "junk":
            info |= {"title": "Microsoft Word - Document1", "author": "user", "producer": "Scanner"}
        else:
            info |= {"title": book.title, "author": book.author, "subject": book.genre}
        document.set_metadata(info)
        mark = uuid.uuid5(uuid.NAMESPACE_URL, f"ordenalibros-demo/{path.name}").hex
        document.xref_set_key(-1, "ID", f"[<{mark}><{mark}>]")  # otherwise it is random
        document.save(path, garbage=3, deflate=True, no_new_id=True)


def build(folder: Path) -> list[QImage]:
    """Write the library in a new or empty folder. Returns the covers, in the order of BOOKS."""
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty: choose a new folder")
    build.application = QApplication.instance() or QApplication([])  # fonts need it, and it must stay alive
    covers = []
    for book in BOOKS:
        image = cover_image(book)
        covers.append(image)
        jpeg = demo_covers.to_jpeg(image)
        path = folder / book.file
        path.parent.mkdir(parents=True, exist_ok=True)
        (write_pdf if path.suffix == ".pdf" else write_epub)(path, book, jpeg)
        if book.title in ALSO_PDF:
            (folder / ALSO_PDF[book.title]).parent.mkdir(parents=True, exist_ok=True)
            write_pdf(folder / ALSO_PDF[book.title], book, jpeg)
    paths = {book.title: folder / book.file for book in BOOKS}
    for title, copy in COPIES.items():
        (folder / copy).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(paths[title], folder / copy)
    # Things that are not books and must be ignored
    (folder / "Ebooks 2019" / "desktop.ini").write_text("[.ShellClassInfo]\n", encoding="utf-8")
    (folder / "Downloads" / "photo_cat.jpg").write_bytes(demo_covers.to_jpeg(covers[0], 40))
    return covers


def contact_sheet(covers: list[QImage], path: Path, columns: int = 11, width: int = 170) -> None:
    height, gap = width * 3 // 2, 14
    rows = -(-len(covers) // columns)
    sheet = QImage(columns * (width + gap) + gap, rows * (height + gap) + gap, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#e9e7e2"))
    painter = QPainter(sheet)
    for i, cover in enumerate(covers):
        small = cover.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        spot = QRectF(gap + i % columns * (width + gap), gap + i // columns * (height + gap), width, height)
        painter.drawImage(spot.topLeft(), small)
    painter.end()
    sheet.save(str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a demo library of public-domain books.")
    parser.add_argument("folder", type=Path, help="new or empty folder")
    parser.add_argument("--contact-sheet", type=Path, help="also save an image with every cover")
    options = parser.parse_args()
    covers = build(options.folder)
    if options.contact_sheet:
        contact_sheet(covers, options.contact_sheet)
    files = sum(1 for path in options.folder.rglob("*") if path.suffix in (".epub", ".pdf"))
    print(f"{len(BOOKS)} books in {files} files: {options.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
