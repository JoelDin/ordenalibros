"""Telling people's names from titles, nicknames and software that signs documents as «author»."""

from __future__ import annotations

import re
from functools import lru_cache

from .text import key, plain, tidy

# Common given names in the languages most libraries here hold. They only say «this looks like a person».
GIVEN = set(
    """
aaron abel abigail abraham ada adam adele adolfo adrian adriana agatha agnes agustin aida alain alan albert
alberto alejandra alejandro alejo aldous alessandro alex alexander alexandra alexandre alexis alfonso alfred
alfredo ali alice alicia alison allan allen alma almudena alphonse alvaro amanda amelia amelie amy ana anais
andre andrea andreas andres andrew andrzej andy angel angela angeles angelica anita ann anna anne annie
anthony antoine anton antoni antonia antonio april arantxa ariana arnold arthur arturo ashley astrid audrey
august augusto aurora ava ayn barbara bartolome beatrice beatriz becky belen benito benjamin bernard bernardo
bertolt bertrand beth betty bill blake blanca blas bob boris brad bram brandon brenda brian bruce bruno bryan
calvin camila camille camilo candace carla carlo carlos carmen carol carolina caroline carlota casey cassandra
catalina catherine cayetano cecelia cecilia celia cesar charles charlie charlotte chloe chris christian
christina christine christopher chuck cixin claire clara clarice clarissa claudia claudio clive colin colleen
concepcion connie conor constanza corin cormac cornelia cristian cristina cynthia daisy dale damian dan daniel
daniela danielle dante daphne dario dave david deborah delia denis denise dennis diana diane diego dino
dolores domingo don donald donna donato dora doris dorothy douglas duncan dylan eckhart edgar edith edmund
eduardo eduard edward edwin eiji elena eleanor elia elias elisa elisabet elisabeth eliza elizabeth ella ellen
elliot elmer eloy elsa elvira emilia emilio emily emma emmanuel enid enric enrique enzo eric erica erich erik
erin ernest ernesto erri esther ethan eudald eugene eugenia eugenio eva evelyn ezra fabio fatima federico
felipe felix fernando fernanda fiona flannery florence fran frances francesc francesca francesco francine
francis francisco franck francois francoise frank franz fred frederic frederick frederik friedrich fyodor
fiodor gabriel gabriela gabriella gabrielle gail gary gaston gemma geoffrey george georges georgina gerald
gerard gerardo giacomo gillian gina giorgio giovanni giuseppe gloria gonzalo grace graciela graham greg
gregory greta guadalupe guillaume guillem guillermo gunter gustav gustave gustavo guy hannah hans harlan
harold harper harriet harry haruki heather hector heidi heinrich helen helena henning henri henrik henry
herbert herman hermann hernan hilary holly honore horacio howard hugh hugo ian ibon idoia ignacio ildefonso
imma ines ingrid inma iñaki inaki irene iris irvine irving isaac isabel isabella isabelle isaiah isidro ismael
italo ivan jack jackie jacob jacobo jacqueline jacques jaime jake james jamie jan jandy jane janet janice
jared jasmine jason jasper javier jay jean jeanette jeff jeffrey jen jenna jennifer jenny jeremy jerome jesse
jessica jesus jill jim jimmy joan joana joanna joanne joaquin jodi joe joel johann johannes john johnny jojo
jon jonathan jordan jordi jorge jose josefina joseph josep joshua joyce juan juana judith jules julia julian
juliana julie julien juliet julieta julio julius justin karen karin karl kate katherine kathleen kathryn kathy
katie katy kazuo keith kelly ken kenneth kevin khaled kiera kim kristen kristin kurt lara larry laura lauren
laurent lawrence leah leandro lee leigh len lena leo leon leonard leonardo leopoldo leslie leticia lev lewis
liam lidia lila liliana lily linda lionel lisa liz llorenc lope loreto lorena lorenzo louis louisa louise
lourdes lucas lucia luciano lucy ludwig luigi luis luisa luke luz lydia lynn mabel madeleine madeline maggie
magdalena maite malcolm manel manuel manuela mar marc marcel marcela marcelo marco marcos marcus margaret
margarita marguerite maria marian mariana marianne marie marina mario marion marisa marissa mark markus marta
martha marti martin martina mary mateo mathias matilde matt matthew matthias maureen maurice mauricio max maya
megan meg melissa mercedes mercè mia michael michel michele michelle miguel mihail mijail mikhail mike mikel
milan milena miranda miriam mitch moises molly monica monika montserrat muriel nadia nancy naomi natalia
natalie nathan nathaniel neal neil nelson nerea neus niccolo nicholas nick nicola nicolas nicole niklas
nikolai nikolas nils noah noam noelia nora norma nuria octavia octavio olga oliver olivia oriol orson oscar
osamu oswald otto pablo paco paloma pamela paolo pascal pat patricia patrick patrik paul paula paulina paulo
pau pearl pedro penelope pere peter petra phil philip philippa philippe pierre pilar pio quim quentin rachel
rafael rainbow rainer ralph ramiro ramon randall raquel raul ray raymond rebeca rebecca regina renata rene
reyes rhys ricardo richard rick rita rob robert roberta roberto robin robyn rocio rodolfo rodrigo roger roland
rolf roman romain ron ronald rosa rosario rosalia rose rosemary ross roxane roy ruben rudyard rupi rupert ruth
ryan sabrina sally salman salvador sam samanta samantha samuel sandra santiago sara sarah sasha scott sean
sebastian selma serena serge sergio seth shannon sharon shirley sidney sigmund silvia simon simona simone siri
sofia sofie sonia sonsoles sophia sophie stan stanislaw stanley stefan stefano steinar stella stendhal stephan
stephanie stephen steve steven stieg stuart sue suki susan susana susanna suzanne svetlana sylvia sylvain
tahereh tamara tamsyn tania tara tatiana taylor tennessee teresa terry theodor theodore theresa thomas tiffany
tim timothy tina tobias todd tom tomas tomi toni tony tracy trinidad truman umberto unai urban ursula
valentina valerie vanessa vera veronica veronique vicente victor victoria vince vincent vincenzo viola violeta
virginia virginie vita vladimir walter walt wendy wilbur wilhelm wilkie will willa william wolfgang wladyslaw
xavier xavi xose yann yasmina yasunari yolanda yukio yuval yvonne zadie zoe zygmunt
""".split()
)
GIVEN = {plain(n) for n in GIVEN}

# Very well known writers: a tie-breaker when the file itself gives little, and the right spelling of their names.
FAMOUS_NAMES = """
Adolfo Bioy Casares|Agatha Christie|Albert Camus|Aldous Huxley|Alejandro Dumas|Alexandre Dumas|Alice Munro|
Almudena Grandes|Ana María Matute|Anne Rice|Antoine de Saint-Exupéry|Antón Chéjov|Antonio Machado|Arthur C. Clarke|
Arthur Conan Doyle|Arturo Pérez-Reverte|Benito Pérez Galdós|Brandon Sanderson|Bram Stoker|C. S. Lewis|
Camilo José Cela|Carl Sagan|Carlos Fuentes|Carlos Ruiz Zafón|Carmen Laforet|Carmen Martín Gaite|Charles Bukowski|
Charles Dickens|Charlotte Brontë|Clarice Lispector|Colleen Hoover|Cormac McCarthy|Dan Brown|Dante Alighieri|
David Foster Wallace|Edgar Allan Poe|Eduardo Galeano|Eduardo Mendoza|Elena Ferrante|Emilia Pardo Bazán|
Emily Brontë|Ernest Hemingway|Ernesto Sabato|F. Scott Fitzgerald|Federico García Lorca|Fernando Pessoa|
Francisco de Quevedo|Franz Kafka|Friedrich Nietzsche|Gabriel García Márquez|George Orwell|George R. R. Martin|
Gillian Flynn|Gustave Flaubert|Gustavo Adolfo Bécquer|H. G. Wells|H. P. Lovecraft|Haruki Murakami|Herman Melville|
Hermann Hesse|Honoré de Balzac|Ian McEwan|Isaac Asimov|Isabel Allende|Italo Calvino|J. D. Salinger|J. K. Rowling|
J. R. R. Tolkien|Jack London|James Joyce|Jane Austen|Javier Marías|John Grisham|John le Carré|John Steinbeck|
Jorge Luis Borges|José Saramago|Joseph Conrad|Juan Rulfo|Jules Verne|Julio Cortázar|Julio Verne|Ken Follett|
Kurt Vonnegut|León Tolstói|Lewis Carroll|Lope de Vega|Marcel Proust|Margaret Atwood|Mario Benedetti|
Mario Vargas Llosa|Mark Twain|Mary Shelley|Miguel de Cervantes|Miguel de Cervantes Saavedra|Miguel de Unamuno|
Milan Kundera|Neil Gaiman|Noam Chomsky|Octavio Paz|Oscar Wilde|Pablo Neruda|Patricia Highsmith|Paul Auster|
Paulo Coelho|Philip K. Dick|Philip Roth|Ray Bradbury|Raymond Chandler|Rick Riordan|Roald Dahl|
Robert Louis Stevenson|Roberto Bolaño|Rosalía de Castro|Rudyard Kipling|Salman Rushdie|Samuel Beckett|
Santa Teresa de Jesús|Sarah J. Maas|Simone de Beauvoir|Stefan Zweig|Stephen Hawking|Stephen King|Stieg Larsson|
Suzanne Collins|Sylvia Plath|Terry Pratchett|Thomas Mann|Toni Morrison|Truman Capote|Umberto Eco|Ursula K. Le Guin|
Victor Hugo|Virginia Woolf|Vladimir Nabokov|Walt Whitman|William Faulkner|William Gibson|William Golding|
William Shakespeare|Yuval Noah Harari
""".replace("\n", "").split("|")

JUNK = {
    key(x)
    for x in (
        "unknown|unknown author|desconocido|anonymous author|autor desconocido|autor|autora|author|"
        "admin|administrador|administrator|"
        "user|username|usuario|windows user|usuario de windows|microsoft|microsoft word|"
        "microsoft office user|usuario de microsoft office|"
        "microsoft office|word|libreoffice|openoffice|calibre|adobe|adobe indesign|acrobat|pc|"
        "mi pc|hp|dell|lenovo|owner|propietario|"
        "toshiba|asus|acer|samsung|sony|apple|mac|home|casa|epublibre|lectulandia|z library|"
        "zlibrary|z-lib|zlib|z-lib.org|libgen|"
        "library genesis|annas archive|pdfdrive|oceanofpdf|scribd|wattpad|scan|scanner|escaner|"
        "canon|epson|xerox|na|n/a|none|null|"
        "varios|vv aa|vvaa|aa vv|aavv|various|various authors|varios autores|autores varios|user1|"
        "user2|equipo|intel|root|test|ebook|"
        "ebooks|epub|pdf|kindle|amazon|quarkxpress|latex|tex|writer|cliente|guest|invitado|inconnu|"
        "unbekannt|sconosciuto|"
        "alumno|alumna|operador|operator|nobody|compaq|valued acer customer|profesor|estudiante|student|hogar|familia|"
        "autor desconhecido|no author|sin autor|default|end user|registered user|valued customer|preferred customer"
    ).split("|")
}
_NOT_IN_NAMES = set(
    "el la los las un una unos the an of and to in on for with que como por para en con sin mi "
    "tu su my your his her is es no todo "
    "libro book tomo vol volumen volume parte part capitulo chapter saga serie series edicion "
    "edition manual guia guide curso "
    "historia history novela novel cuentos relatos poemas obras vida muerte amor casa noche mundo reino guerra".split()
)
PARTICLES = set(
    "de del la las los y van von der den di da dos du le el bin ibn al san st mac e do das ten ter af zu".split()
)
_CAPITAL = r"A-ZÁÀÂÄÃÅÆÉÈÊËÍÌÎÏÓÒÔÖÕØÚÙÛÜÝÑÇŠŽČĆŁŚŻŐŰ"


# Initials written as a word: «TJ Klune», «Tj Klune», «JRR Tolkien», «Rachel RP». Not «Dr Seuss» or «Louis XI».
_INITIALS_TOGETHER = re.compile(
    rf"^(?!(?:Dr|Mr|Ms|Sr|Jr|St|Ng|Mc|DR|MR|MS|SR|JR|ST)\b)"
    rf"(?:[{_CAPITAL}]{{2,3}}|[B-DF-HJ-NP-TV-Z][bcdfghjklmnpqrstvwxz])(?=\s+[{_CAPITAL}]\w)"
    rf"|(?<=[a-zà-ÿ]\s)(?![IVX]+$)[{_CAPITAL}]{{2}}$"
)


def author_name(s: str) -> str:
    """«ROWLING, J.K.» → «J. K. Rowling». Empty when it is not the name of an author."""
    s = tidy(s[:200].replace("_", " "))
    s = re.sub(r"\s*[\[(].*?[\])]", "", s).strip(" .,;-–—&'\"")
    s = re.sub(r",?\s+\d{4}\??\s*[-–]\s*(?:\d{4}\??)?$", "", s)  # «Austen, Jane, 1775-1817», as libraries do
    s = re.sub(r"(?i)^(?:by|por|autora?|author|written by|escrito por)\s*:?\s+(?=\S)", "", s)
    if re.fullmatch(r"\w[\w.\-]+@[\w.\-]+", s) or key(s) in JUNK:
        return ""
    m = re.fullmatch(r"([^,]+),\s*([^,]+)", s)
    suffix = m and re.fullmatch(r"(?i)(jr|sr|ph\.?\s?d|m\.?d|ii|iii|iv)\.?", m[2])
    if m and not suffix and len(m[1].split()) <= 4 and len(m[2].split()) <= 4:
        s = f"{m[2]} {m[1]}"
    if not s.isupper():
        s = _INITIALS_TOGETHER.sub(lambda m: "".join(f"{x}." for x in m[0].upper()), s)
    s = re.sub(rf"\b([{_CAPITAL}])\.\s*(?=\S)", r"\1. ", s)
    if not (s.isupper() and len(s) > 4 and all(len(w) == 1 for w in s.split())):
        s = re.sub(rf"\b([{_CAPITAL}])\b(?!['’.])(?=\s)", r"\1.", s)
    s = re.sub(rf"(?<=\s)([{_CAPITAL}])$", r"\1.", s)
    letters = [c for c in s if c.isalpha()]
    if len(letters) > 4 and (s.isupper() or s.islower()):
        words = [p.lower() if i and p.lower() in PARTICLES else _capitalise(p) for i, p in enumerate(s.split())]
        s = " ".join(words)
    s = re.sub(r"\s+", " ", s).strip()
    if len(letters) < 3 or len(s) > 70 or key(s) in JUNK:
        return ""
    if re.search(
        r"https?:|www\.|\.(com|org|net|docx?|pdf|rtf|epub|indd)\b|@|\\|\d{3}|microsoft|adobe|calibre \d", s, re.I
    ):
        return ""
    return s


def _capitalise(word: str) -> str:
    return re.sub(r"[^\W\d_]+", lambda m: m[0][:1].upper() + m[0][1:].lower(), word)


# Creators who say themselves that they did not write the book.
_HELPER = re.compile(
    r"[\[(]\s*(?:trad|transl|[iï]l+ustr|edit|ed\.|pr[oó]log|pref|foreword|introd|narrat|narrad|cover|dise[ñn]|design)",
    re.I,
)


def _is_inverted(chunks: list[str]) -> bool:
    """«Martínez Ruiz, José Luis» is one person: only given names, or initials, follow the comma."""
    given = [plain(w).strip(".") for w in chunks[1].replace(".", ". ").split()]
    return (
        len(chunks) == 2
        and plain(chunks[0].split()[0]) not in GIVEN
        and all(w in GIVEN or len(w) == 1 or w in PARTICLES for w in given)
    )


def split_authors(names: list[str]) -> list[str]:
    result = []
    names = [s for s in names if not _HELPER.search(s[:1000])]
    for s in names:
        for p in re.split(rf"\s*(?:;|&|\||/|\s(?:y|and|with|con|et|und)\s(?=[{_CAPITAL}][\w.]*\s))\s*", tidy(s[:1000])):
            chunks = [x.strip() for x in p.split(",") if x.strip()]
            if len(chunks) > 1 and _is_inverted(chunks):
                found = [p]
            elif len(chunks) > 1 and all(len(x.split()) >= 2 for x in chunks) and name_strength(chunks[0]) >= 2:
                found = chunks  # «Ana Ruiz, Juan Gil»
            elif len(chunks) >= 4 and len(chunks) % 2 == 0:
                found = [", ".join(chunks[i : i + 2]) for i in range(0, len(chunks), 2)]  # «Ruiz, Ana, Gil, Juan»
            else:
                found = [p]
            for name in map(author_name, found):
                if name and author_key(name) not in {author_key(r) for r in result}:
                    result.append(name)
    return result


def people(s: str) -> list[str]:
    """The authors a piece of a file name stands for: usually one, or several if all of them look like people."""
    names = split_authors([s])
    strengths = [name_strength(n) for n in names]
    if len(names) > 1 and min(strengths) >= 2 and max(strengths) == 3:
        return names
    whole = author_name(s)
    return [whole] if whole else []


@lru_cache(100_000)
def author_key(s: str) -> str:
    """The same for «J.K. Rowling», «Rowling, J. K.» and «Rowling J K»."""
    s = re.sub(r"\b([A-Z])([A-Z])([A-Z])?\b", lambda m: " ".join(filter(None, m.groups())), s)
    return " ".join(sorted(re.findall(r"[^\W_]+", plain(s).replace("'", "").replace("’", ""))))


FAMOUS = {author_key(n): n for n in FAMOUS_NAMES}


def by_surname(names) -> dict[str, str]:
    """Surnames, alone or double, that belong to a single one of these authors."""
    found: dict[str, set[str]] = {}
    for name in names:
        words = name.split()
        for i in range(1, len(words)):
            k = key(" ".join(words[i:]))
            if len(k) >= 4 and words[i].lower() not in PARTICLES:
                found.setdefault(k, set()).add(name)
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}


FAMOUS_SURNAMES = by_surname(FAMOUS.values())


@lru_cache(100_000)
def name_strength(s: str) -> int:
    """How much a text looks like a person: 0 no, 1 hardly, 2 could be, 3 surely."""
    if author_key(s) in FAMOUS:
        return 3
    words = s.replace(".", ". ").split()
    if not words or len(words) > 6 or re.search(r"[\d!?:¿¡()\[\]_#]", s):
        return 0
    if not all(w[:1].isupper() or w.lower() in PARTICLES or re.match(r"[dl]['’]", w) for w in words):
        return 0
    low = [plain(w).strip(".,") for w in words]
    if not words[-1][:1].isupper() or low[0] in _NOT_IN_NAMES or any(w in _NOT_IN_NAMES - PARTICLES for w in low):
        return 0
    if len(words) == 1 or low[1] in ("y", "e"):  # «Romeo y Julieta»
        return 1 if len(words) == 1 else 0
    if any(re.search(r"[a-z][A-Z]{2}|[a-z][A-Z]$", w) for w in words):  # «CurreN»
        return 1
    if low[1] in ("la", "el", "the"):  # «Isabel la Católica» is usually who the book is about
        return 2
    if low[0].split("-")[0] in GIVEN or (len(low[0]) == 1 and len(low[-1]) > 2):
        return 3
    return 1 if any(w in PARTICLES for w in low[1:-1]) and low[0] not in ("van", "von") else 2
