"""Decide autor, saga, título y género de cada libro y agrupa sus formatos."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from . import generos

ALTA, MEDIA, BAJA, NINGUNA, MANUAL = "Alta", "Media", "Baja", "—", "Manual"
_ORDEN = {MANUAL: 4, ALTA: 3, MEDIA: 2, BAJA: 1, NINGUNA: 0}
SIN_AUTOR = "Desconocido"


@dataclass
class Libro:
    titulo: str
    autor: str = ""  # vacío si no se sabe
    coautores: str = ""
    saga: str = ""
    numero: str = ""
    genero: str = generos.SIN
    fiab_autor: str = NINGUNA
    fiab_genero: str = NINGUNA
    idioma: str = ""
    archivos: list[Path] = field(default_factory=list)
    avisos: str = ""

    @property
    def formatos(self) -> str:
        return ", ".join(sorted({a.suffix.strip(". ").upper() for a in self.archivos}))

    @property
    def dudoso(self) -> bool:
        return self.fiab_autor in (BAJA, NINGUNA)


def plano(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def clave(s: str) -> str:
    return re.sub(r"[\W_]", "", plano(s))


def limpio(s: str) -> str:
    """Texto que se puede enseñar y guardar: sin caracteres de control ni nombres mal codificados."""
    s = s.encode("utf-8", "replace").decode("utf-8")
    s = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in s if unicodedata.category(c) not in ("Cf", "Co", "Cn"))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


# ---------------------------------------------------------------- autores
_MALOS = {clave(x) for x in (
    "unknown|desconocido|anonymous author|autor desconocido|autor|author|admin|administrador|administrator|user|usuario|"
    "windows user|usuario de windows|microsoft|microsoft word|microsoft office user|calibre|adobe|acrobat|pc|hp|dell|lenovo|owner|"
    "propietario|toshiba|asus|acer|home|casa|epublibre|lectulandia|z-library|zlibrary|libgen|scan|scanner|canon|na|n/a|"
    "none|null|varios|vv aa|vvaa|aa vv|aavv|various|varios autores|various authors|user1|equipo|intel|root|test|ebook|epub|pdf"
).split("|")}
_NO_NOMBRE = set("el la los las un una unos the an of and to in on for with del al que como por para en con sin mi tu su my your his her is es no todo libro book tomo vol volumen parte capitulo saga serie edicion edition manual guia curso historia novela".split())
_PARTICULAS = set("de del la las los y van von der den di da dos du le el bin ibn al san st mac e".split())


def nombre_autor(s: str) -> str:
    """Normaliza un nombre: «ROWLING, J.K.» → «J. K. Rowling». Devuelve '' si no es un autor."""
    s = limpio(s.replace("_", " "))
    s = re.sub(r"\s*[\[(].*?[\])]", "", s).strip(" .,;-–—&")
    m = re.fullmatch(r"([^,]+),\s*([^,]+)", s)
    if m and len(m[1].split()) <= 4 and len(m[2].split()) <= 4 and not re.fullmatch(r"(?i)(jr|sr|ph\.?d|m\.?d|ii|iii)\.?", m[2]):
        s = f"{m[2]} {m[1]}"
    s = re.sub(r"\b([A-ZÁÉÍÓÚÑ])\.\s*(?=\S)", r"\1. ", s)
    s = re.sub(r"\b([A-ZÁÉÍÓÚÑ])\b(?!['’.])(?=\s)", r"\1.", s)
    letras = [c for c in s if c.isalpha()]
    if len(letras) > 4 and (s.isupper() or s.islower()):
        s = " ".join(p.lower() if i and p.lower() in _PARTICULAS else p[:1].upper() + p[1:].lower() for i, p in enumerate(s.split()))
    s = re.sub(r"\s+", " ", s).strip()
    if len(letras) < 3 or len(s) > 70 or clave(s) in _MALOS or re.search(r"https?:|www\.|\.(com|org|net)\b|@|\\|\d{3}", s, re.I):
        return ""
    return s


def separar_autores(lista: list[str]) -> list[str]:
    res = []
    for s in lista:
        for p in re.split(r"\s*(?:;|&|\||/|\s(?:y|and|with|con)\s(?=[A-ZÁÉÍÓÚÑ][\w.]*\s))\s*", s):
            trozos = [p]
            q = [x.strip() for x in p.split(",")]
            if len(q) > 1 and all(len(x.split()) >= 2 for x in q):  # «Ana Ruiz, Juan Gil»
                trozos = q
            for t in trozos:
                a = nombre_autor(t)
                if a and a not in res:
                    res.append(a)
    return res


def clave_autor(s: str) -> str:
    """Igual para «J.K. Rowling», «Rowling, J. K.» y «Rowling J K»."""
    t = re.findall(r"[^\W_]+", plano(re.sub(r"\b([A-Z])([A-Z])\b", r"\1 \2", s)))
    return " ".join(sorted(t))


def parece_nombre(s: str) -> bool:
    p = s.replace(".", ". ").split()
    if not 2 <= len(p) <= 5 or re.search(r"[\d!?:¿¡]", s):
        return False
    if {plano(x) for x in p[:1]} & (_NO_NOMBRE | _PARTICULAS - {"van", "von"}) or any(plano(x) in _NO_NOMBRE - _PARTICULAS for x in p):
        return False
    return all(x[:1].isupper() or x.lower() in _PARTICULAS for x in p) and p[-1][:1].isupper()


# ---------------------------------------------------------------- títulos y sagas
_RUIDO = re.compile(
    r"\((?:z-?lib[^)]*|z-library|pdfdrive[^)]*|libgen[^)]*|spanish edition|edici[oó]n espa[nñ]ola|scan|\d{1,2})\)"
    r"|\bz[- ]?lib(?:rary)?(?:\.\w+)?\b|\boceanofpdf\S*|\bwww\.\S+|\[?epublibre\]?|\blectulandia\S*", re.I)
_TITULO_MALO = re.compile(
    r"^(?:unknown|untitled|sin t[ií]tulo|desconocido|microsoft word.*|documento?\s*\d*|cover|slide 1|[0-9a-f\-]{20,}|\W*|\d+)$"
    r"|\.(?:docx?|indd|pdf|epub|cdr|qxd|rtf)$|https?:|www\.|\\", re.I)
_NUM = r"(\d{1,3}(?:[.,]\d{1,2})?)"
_SAGA_PAR = re.compile(r"[\[(]([^\[\]()]*?[^\W\d][^\[\]()]*?)[\s,;:]*(?:#|n[ºo°]\.?|vol(?:umen|ume)?\.?|libro|book|tomo|parte)?\s*#?" + _NUM + r"[\])]", re.I)
_SAGA_SEG = re.compile(r"^(\D.{1,50}?)[\s,]*(?:#|\bn[ºo°]\.?|\bvol\.?|\blibro\b|\bbook\b|\btomo\b)?\s+#?" + _NUM + "$", re.I)
_SAGA_MALA = {clave(x) for x in (
    "libro|book|vol|volumen|volume|tomo|parte|part|edicion|edition|ed|capitulo|chapter|cap|serie|series|saga|trilogia|"
    "novela|version|v|spanish edition|english|español|unknown|copia|copy|pagina|page|pag|temporada|coleccion|n|no|isbn|edicion revisada"
).split("|")}


def clave_saga(s: str) -> str:
    s = plano(s)
    for _ in range(2):
        s = re.sub(r"^(?:serie|saga|trilogia|bilogia|coleccion|the|la|el|los|las)\s+|\s+(?:series?|saga|trilogy|trilogia|duet|duology)$", "", s.strip())
    return clave(s)


def nombre_saga(s: str) -> str:
    s = re.sub(r"(?i)^(?:serie|saga)\s+", "", limpio(s.replace("_", " "))).strip(" .,-–#:([")
    return "" if len(clave_saga(s)) < 2 or len(s) > 70 or clave(s) in _SAGA_MALA or clave(s).isdigit() else s[:1].upper() + s[1:]


def numero(s: str) -> str:
    try:
        n = float(str(s).replace(",", "."))
    except ValueError:
        return ""
    return f"{n:g}" if 0 <= n < 1000 else ""


def quitar_saga(t: str) -> tuple[str, str, str]:
    """«Título (Saga, #2)» → («Título», «Saga», «2»)."""
    m = _SAGA_PAR.search(t)
    if m and nombre_saga(m[1]):
        resto = re.sub(r"\s+", " ", t[:m.start()] + " " + t[m.end():]).strip(" -–,.")
        return resto, nombre_saga(m[1]), numero(m[2])
    return t, "", ""


def titulo_limpio(t: str) -> str:
    t = re.sub(r"[\[(]\s*[\])]", "", _RUIDO.sub(" ", limpio(t.replace("_", " "))))
    t = re.sub(r"\s+", " ", t).strip(" .,-–—~|#")
    t = re.sub(r"^(.{3,}), (el|la|los|las|the|an?)$", lambda m: f"{m[2].capitalize()} {m[1]}", t, flags=re.I)  # «Balada, La»
    return t.capitalize() if t.isupper() and len(t) > 6 else t


_NUM_INICIAL = re.compile(r"^" + _NUM + r"\s*(?:[.\-–_):]+\s*|\s[-–]\s)(?=[^\W\d])")


@dataclass
class _Nombre:
    trozos: list[str]
    saga: str = ""
    numero: str = ""


def partir_nombre(stem: str) -> _Nombre:
    s = titulo_limpio(stem)
    s, saga, num = quitar_saga(s)
    m = _NUM_INICIAL.match(s)
    if m:
        num, s = num or numero(m[1]), s[m.end():]
    s = re.sub(r"\s+by\s+(?=[A-ZÁÉÍÓÚÑ])", " - ", s)
    trozos = []
    for x in re.split(r"\s+[-–—]+\s+", s):
        x = x.strip(" .,-–")
        if re.fullmatch(_NUM, x) and len(x) < 4:
            num = num or numero(x)
        elif x and clave(x) not in _MALOS:
            trozos.append(x)
    return _Nombre(trozos or [s or stem], saga, num)


# ---------------------------------------------------------------- clasificación
@dataclass
class _Ficha:
    ruta: Path
    datos: dict
    nombre: _Nombre
    internos: list[str]
    autor: str = ""
    coautores: list[str] = field(default_factory=list)
    fiab: str = NINGUNA
    titulo: str = ""
    saga: str = ""
    numero: str = ""


def _en_texto(texto: str, conocidos: dict) -> str:
    pal = re.findall(r"[^\W_]+", plano(texto))
    for n in (4, 3, 2):
        for i in range(len(pal) - n + 1):
            k = " ".join(sorted(pal[i:i + n]))
            if k in conocidos:
                return conocidos[k]
    return ""


def clasificar(origen: Path, datos: dict[str, dict]) -> list[Libro]:
    """Convierte los datos leídos ({ruta: datos}) en una lista de libros, uno por obra."""
    fichas = []
    for ruta, d in datos.items():
        p = Path(ruta)
        fichas.append(_Ficha(p, d, partir_nombre(p.stem), separar_autores(d.get("autores") or [])))

    # 1. Autores conocidos: los que vienen dentro de los libros. Un PDF solo cuenta si algo lo confirma.
    formas: dict[str, Counter] = defaultdict(Counter)
    for f in fichas:
        if not f.internos:
            continue
        k = clave_autor(f.internos[0])
        entorno = clave(f.ruta.stem + " " + f.datos.get("texto", ""))
        confirmado = clave(f.internos[0]) in entorno or all(x in entorno for x in k.split() if len(x) > 2)
        es_pdf = f.ruta.suffix.lower() == ".pdf"
        if es_pdf and not (confirmado and parece_nombre(f.internos[0])):
            f.fiab = BAJA
            if not parece_nombre(f.internos[0]):
                f.internos = []
            continue
        # El nombre del archivo suele salir de los propios metadatos: en un PDF solo el texto da fiabilidad alta.
        f.fiab = ALTA if not es_pdf or clave(f.internos[0]) in clave(f.datos.get("texto", "")) else MEDIA
        for a in f.internos:
            formas[clave_autor(a)][a] += 1
    # La forma más usada; si empatan, la que lleva acentos.
    conocidos = {k: max(c, key=lambda a: (c[a], sum(ord(x) > 127 for x in a), a)) for k, c in formas.items()}

    # 2. ¿Esta biblioteca usa «Autor - Título» o «Título - Autor»?
    orden = Counter()
    for f in fichas:
        t = f.nombre.trozos
        if len(t) > 1:
            orden["primero"] += clave_autor(t[0]) in conocidos
            orden["ultimo"] += clave_autor(t[-1]) in conocidos

    for f in fichas:
        _autor(f, conocidos, orden, origen)
        _titulo_y_saga(f)

    _unificar_autores(fichas)
    _heredar(fichas)
    _quitar_colecciones(fichas)
    libros = _agrupar(fichas)
    _generos(libros, {f.ruta: f for f in fichas})
    libros.sort(key=lambda b: (not b.autor, plano(b.autor), plano(b.saga), float(b.numero or 0), plano(b.titulo)))
    return libros


def _autor(f: _Ficha, conocidos: dict, orden: Counter, origen: Path) -> None:
    trozos = f.nombre.trozos
    if f.internos and f.fiab in (ALTA, MEDIA):
        f.autor, f.coautores = conocidos.get(clave_autor(f.internos[0]), f.internos[0]), f.internos[1:]
        return
    interno = f.internos[0] if f.internos else ""
    f.fiab = NINGUNA
    if len(trozos) > 1:
        for t in (trozos[0], trozos[-1], *trozos[1:-1]):
            if clave_autor(t) in conocidos:
                f.autor, f.fiab = conocidos[clave_autor(t)], ALTA
                return
        # «Apellido, Nombre - Título»
        for t in (trozos[0], trozos[-1]):
            a = nombre_autor(t)
            if a and re.fullmatch(r"[^,\d]+,[^,\d]+", t) and len(t.split()) <= 5 and parece_nombre(a):
                f.autor, f.fiab = a, MEDIA
                return
    try:
        padres = f.ruta.relative_to(origen).parts[:-1]
    except ValueError:
        padres = ()
    for p in reversed(padres):
        a = nombre_autor(p)
        if a and clave_autor(a) in conocidos:
            f.autor, f.fiab = conocidos[clave_autor(a)], MEDIA
            return
    if len(trozos) > 1:
        extremos = [t for t in (trozos[0], trozos[-1]) if parece_nombre(t) and nombre_autor(t)]
        if len(extremos) == 1:
            f.autor, f.fiab = nombre_autor(extremos[0]), MEDIA
            return
        if extremos:
            f.autor = nombre_autor(extremos[0] if orden["primero"] > orden["ultimo"] else extremos[-1])
            f.fiab = BAJA
            return
    if interno:
        f.autor, f.fiab = interno, BAJA
        return
    a = _en_texto(f.datos.get("texto", "")[:700], {k: v for k, v in conocidos.items() if " " in k})
    if a:
        f.autor, f.fiab = a, BAJA


def _titulo_y_saga(f: _Ficha) -> None:
    d, n = f.datos, f.nombre
    ka = clave_autor(f.autor) if f.autor else None
    resto = [t for t in n.trozos if clave_autor(nombre_autor(t) or t) != ka] or n.trozos
    saga_nombre, num_nombre = n.saga, n.numero
    if len(resto) > 1:  # «Saga 01 - Título»
        for t in resto:
            m = _SAGA_SEG.match(t)
            if m and nombre_saga(m[1]):
                resto = [x for x in resto if x is not t]
                saga_nombre, num_nombre = saga_nombre or nombre_saga(m[1]), num_nombre or numero(m[2])
                break
    del_nombre = " - ".join(resto)

    interno, saga_t, num_t = "", "", ""
    if d.get("titulo") and not _TITULO_MALO.search(d["titulo"].strip()):
        interno, saga_t, num_t = quitar_saga(titulo_limpio(d["titulo"]))
        m = _NUM_INICIAL.match(interno)
        if m:
            num_nombre, interno = num_nombre or numero(m[1]), interno[m.end():]
        if clave_autor(interno) == ka:
            interno = ""
    # En los PDF el título interno suele ser basura: manda el nombre del archivo, salvo que digan casi lo mismo.
    parecidos = SequenceMatcher(None, clave(interno), clave(del_nombre)).ratio() > 0.85
    es_pdf = f.ruta.suffix.lower() == ".pdf"
    f.titulo = (del_nombre or interno) if es_pdf and not parecidos else (interno or del_nombre)
    f.titulo = f.titulo or limpio(f.ruta.stem)

    for s, num in ((d.get("saga"), d.get("numero")), (d.get("coleccion"), d.get("numero_coleccion")),
                   (saga_t, num_t), (saga_nombre, num_nombre)):
        s = nombre_saga(s or "")
        if s and clave_autor(s) != ka:
            f.saga, f.numero = s, numero(num or "") or num_nombre
            break


def _unificar_autores(fichas: list[_Ficha]) -> None:
    formas: dict[str, Counter] = defaultdict(Counter)
    for f in fichas:
        if f.autor:
            formas[clave_autor(f.autor)][f.autor] += _ORDEN[f.fiab]
    for f in fichas:
        if f.autor:
            c = formas[clave_autor(f.autor)]
            f.autor = max(c, key=lambda a: (c[a], sum(ord(x) > 127 for x in a), a))


def _heredar(fichas: list[_Ficha]) -> None:
    """Un archivo sin autor toma el de otro con el mismo título, si solo hay un candidato."""
    por_titulo = defaultdict(set)
    for f in fichas:
        if f.autor and len(clave(f.titulo)) >= 8:
            por_titulo[clave(f.titulo)].add(f.autor)
    for f in fichas:
        c = por_titulo.get(clave(f.titulo), ())
        if not f.autor and len(c) == 1:
            f.autor, f.fiab = next(iter(c)), MEDIA


def _quitar_colecciones(fichas: list[_Ficha]) -> None:
    """Una «saga» con cuatro autores o más es una colección editorial. Y unifica cómo se escribe cada saga."""
    autores, formas = defaultdict(set), defaultdict(Counter)
    for f in fichas:
        if f.saga:
            autores[clave_saga(f.saga)].add(clave_autor(f.autor))
            formas[clave_autor(f.autor), clave_saga(f.saga)][f.saga] += 1
    for f in fichas:
        if f.saga:
            if len(autores[clave_saga(f.saga)]) >= 4:
                f.saga = f.numero = ""
            else:
                f.saga = formas[clave_autor(f.autor), clave_saga(f.saga)].most_common(1)[0][0]


def _agrupar(fichas: list[_Ficha]) -> list[Libro]:
    grupos = defaultdict(list)
    for f in fichas:
        k = clave(f.titulo)
        # Sin autor o con un título mínimo no hay base para decir que son el mismo libro.
        grupos[(clave_autor(f.autor), k) if f.autor and len(k) > 2 else str(f.ruta)].append(f)
    libros = []
    for g in grupos.values():
        mejor = max(g, key=lambda f: _ORDEN[f.fiab])
        con_saga = next((f for f in g if f.saga), mejor)
        titulo = Counter(f.titulo for f in g).most_common(1)[0][0]
        libros.append(Libro(
            titulo=titulo[:1].upper() + titulo[1:], autor=mejor.autor, coautores=", ".join(mejor.coautores),
            saga=con_saga.saga, numero=con_saga.numero, fiab_autor=mejor.fiab,
            idioma=next((limpio(f.datos["idioma"])[:12] for f in g if f.datos.get("idioma")), ""),
            archivos=[f.ruta for f in g],
            avisos="; ".join(sorted({limpio(f.datos["error"]) for f in g if f.datos.get("error")})),
        ))
    return libros


def _generos(libros: list[Libro], fichas: dict[Path, _Ficha]) -> None:
    votos = defaultdict(Counter)
    for b in libros:
        temas = [plano(t) for a in b.archivos for t in fichas[a].datos.get("temas") or []]
        g = generos.por_etiquetas(temas)
        if g:
            b.genero, b.fiab_genero = g, MEDIA if g in generos.GENERICOS else ALTA
            if g not in generos.GENERICOS and b.autor:
                votos[b.autor][g] += 1
    for b in libros:
        if b.fiab_genero != NINGUNA:
            continue
        v = votos.get(b.autor)
        if v and v.most_common(1)[0][1] >= 0.6 * sum(v.values()):
            b.genero, b.fiab_genero = v.most_common(1)[0][0], MEDIA
            continue
        cuerpo = max((plano(f"{fichas[a].datos.get('descripcion', '')} {fichas[a].datos.get('texto', '')}") for a in b.archivos), key=len)
        g = generos.por_texto(plano(f"{b.titulo} {b.saga}"), cuerpo)
        if g:
            b.genero, b.fiab_genero = g, BAJA
