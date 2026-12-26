"""Busca los libros de una carpeta y lee sus datos internos. Nunca escribe nada."""
from __future__ import annotations

import html
import os
import posixpath
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import get_context
from pathlib import Path
from urllib.parse import unquote

EXTENSIONES = {
    ".epub", ".pdf", ".mobi", ".azw", ".azw3", ".prc", ".fb2", ".djvu", ".cbz", ".cbr",
    ".doc", ".docx", ".odt", ".rtf", ".txt", ".lit",
}
MAX_TEXTO = 2500


def buscar(origen: Path, excluir: Path | None = None, parar=lambda: False):
    """Devuelve (libros, otros, errores): rutas de libros, nº de otros archivos y carpetas ilegibles."""
    libros, otros, errores = [], 0, []
    fuera = os.path.realpath(excluir) if excluir else None
    for carpeta, subs, archivos in os.walk(origen, onerror=lambda e: errores.append(str(e))):
        if parar():
            break
        subs[:] = sorted(
            s for s in subs
            if not s.startswith(".") and os.path.realpath(os.path.join(carpeta, s)) != fuera
        )
        for a in sorted(archivos):
            if a.startswith("."):  # ocultos y restos «._» de macOS
                continue
            ruta = Path(carpeta, a)
            if ruta.suffix.lower().strip() in EXTENSIONES and ruta.is_file() and not ruta.is_symlink():
                libros.append(ruta)
            else:
                otros += 1
    return libros, otros, errores


def _local(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _texto(e):
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip()


def _sin_etiquetas(b: bytes) -> str:
    b = re.sub(rb"(?is)<(script|style|head)\b.*?</\1>", b" ", b)
    t = re.sub(r"<[^>]+>", " ", b.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _leer_zip(z: zipfile.ZipFile, nombre: str, limite: int) -> bytes:
    with z.open(nombre) as f:
        b = f.read(limite + 1)
    if len(b) > limite:
        raise ValueError(f"{nombre} es demasiado grande")
    return b


def _epub(ruta: Path) -> dict:
    d: dict = {}
    with zipfile.ZipFile(ruta) as z:
        cont = ET.fromstring(_leer_zip(z, "META-INF/container.xml", 1_000_000))
        opf = next(e.get("full-path") for e in cont.iter() if _local(e) == "rootfile")
        raiz = ET.fromstring(_leer_zip(z, opf, 5_000_000))
        roles = {}
        for e in raiz.iter():
            if _local(e) == "meta" and e.get("property") == "role" and e.get("refines"):
                roles[e.get("refines").lstrip("#")] = _texto(e)
        autores, temas, manifiesto, orden = [], [], {}, []
        for e in raiz.iter():
            n, t = _local(e), None
            if n == "title" and "titulo" not in d:
                d["titulo"] = _texto(e)
            elif n == "creator":
                rol = next((v for k, v in e.attrib.items() if k.endswith("role")), "") or roles.get(e.get("id"), "")
                if rol in ("", "aut"):
                    autores.append(_texto(e))
            elif n == "subject":
                temas.append(_texto(e))
            elif n == "language":
                d.setdefault("idioma", _texto(e))
            elif n == "description":
                d["descripcion"] = _sin_etiquetas(html.unescape(_texto(e)).encode())[:800]
            elif n == "meta":
                clave = e.get("name") or e.get("property") or ""
                t = (e.get("content") or _texto(e)).strip()
                if clave == "calibre:series":
                    d["saga"] = t
                elif clave == "calibre:series_index":
                    d["numero"] = t
                elif clave == "belongs-to-collection":
                    d.setdefault("coleccion", t)
                elif clave == "group-position":
                    d.setdefault("numero_coleccion", t)
            elif n == "item":
                manifiesto[e.get("id")] = e.get("href") or ""
            elif n == "itemref":
                orden.append(e.get("idref"))
        d["autores"], d["temas"] = [a for a in autores if a], [t for t in temas if t][:20]
        texto = ""
        for i in orden[:8]:
            try:
                p = posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(manifiesto[i])))
                texto += " " + _sin_etiquetas(_leer_zip(z, p, 2_000_000))[:1200]
            except Exception:
                continue  # un capítulo roto no invalida los datos del libro
            if len(texto) > MAX_TEXTO:
                break
        d["texto"] = texto[:MAX_TEXTO].strip()
    return d


def _pdf(ruta: Path) -> dict:
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(str(ruta), filetype="pdf") as doc:
        if doc.needs_pass:
            return {"error": "PDF con contraseña"}
        m = doc.metadata or {}
        texto = ""
        for i in range(min(4, doc.page_count)):
            texto += " " + doc[i].get_text()
            if len(texto) > MAX_TEXTO:
                break
    autor = (m.get("author") or "").strip()
    return {
        "titulo": (m.get("title") or "").strip(),
        "autores": [autor] if autor else [],
        "temas": [t.strip() for t in re.split(r"[,;]", m.get("keywords") or "") if t.strip()][:20],
        "texto": re.sub(r"\s+", " ", texto).strip()[:MAX_TEXTO],
    }


def _mobi(ruta: Path) -> dict:
    with open(ruta, "rb") as f:
        cab = f.read(86)
        if cab[60:68] != b"BOOKMOBI":
            return {}
        ini, = struct.unpack(">L", cab[78:82])
        f.seek(ini)
        r = f.read(65536)
    cod = "utf-8" if struct.unpack(">L", r[28:32])[0] == 65001 else "cp1252"
    d: dict = {"autores": [], "temas": []}
    des, lon = struct.unpack(">LL", r[84:92])
    d["titulo"] = r[des:des + lon].decode(cod, "replace").strip()
    if struct.unpack(">L", r[128:132])[0] & 0x40:
        p = 16 + struct.unpack(">L", r[20:24])[0]
        if r[p:p + 4] == b"EXTH":
            n, = struct.unpack(">L", r[p + 8:p + 12])
            p += 12
            for _ in range(min(n, 500)):
                if p + 8 > len(r):
                    break
                tipo, largo = struct.unpack(">LL", r[p:p + 8])
                if largo < 8:
                    break
                v = r[p + 8:p + largo].decode(cod, "replace").strip()
                p += largo
                if tipo == 100:
                    d["autores"].append(v)
                elif tipo == 105:
                    d["temas"].append(v)
                elif tipo == 503 and v:
                    d["titulo"] = v
                elif tipo == 524:
                    d["idioma"] = v
                elif tipo == 103:
                    d["descripcion"] = _sin_etiquetas(v.encode())[:800]
    return d


def _fb2(ruta: Path) -> dict:
    if ruta.stat().st_size > 60_000_000:
        return {}
    d: dict = {"autores": [], "temas": []}
    info = next((e for e in ET.parse(ruta).iter() if _local(e) == "title-info"), None)
    for e in info if info is not None else ():
        n = _local(e)
        if n == "author":
            p = {_local(x): _texto(x) for x in e}
            a = " ".join(p[k] for k in ("first-name", "middle-name", "last-name") if p.get(k))
            if a:
                d["autores"].append(a)
        elif n == "book-title":
            d["titulo"] = _texto(e)
        elif n == "genre":
            d["temas"].append(_texto(e).replace("_", " "))
        elif n == "sequence" and e.get("name"):
            d["saga"], d["numero"] = e.get("name"), e.get("number") or ""
        elif n == "lang":
            d["idioma"] = _texto(e)
    return d


def leer(ruta: str) -> dict:
    """Datos internos de un libro. Si está dañado devuelve {'error': ...}, no lanza excepción."""
    p = Path(ruta)
    try:
        with open(p, "rb") as f:
            firma = f.read(5)
        ext = p.suffix.lower().strip()
        if firma == b"%PDF-":  # manda el contenido: hay PDF guardados como .epub
            return _pdf(p)
        if ext == ".epub":
            return _epub(p)
        if ext in (".mobi", ".azw", ".azw3", ".prc"):
            return _mobi(p)
        if ext == ".fb2":
            return _fb2(p)
        return {}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:160]}


def _aislado(ruta: str) -> dict:
    try:
        with ProcessPoolExecutor(1, mp_context=get_context("spawn")) as ex:
            return ex.submit(leer, ruta).result()
    except BrokenProcessPool:
        return {"error": "El archivo hace fallar al lector"}


def leer_todos(rutas, avance=lambda hechos, total: None, parar=lambda: False, procesos=None) -> dict:
    """Lee los libros en paralelo: {ruta: datos}. Un archivo que tumbe al lector no para el resto."""
    rutas = [str(r) for r in rutas]
    res: dict = {}
    if len(rutas) < 30:
        for r in rutas:
            if parar():
                break
            res[r] = leer(r)
            avance(len(res), len(rutas))
        return res
    n = procesos or max(1, min(8, (os.cpu_count() or 2) - 1))
    pend = list(reversed(rutas))
    while pend and not parar():
        ex, vivos = ProcessPoolExecutor(n, mp_context=get_context("spawn")), {}
        try:
            while (pend or vivos) and not parar():
                while pend and len(vivos) < n * 4:
                    r = pend[-1]
                    vivos[ex.submit(leer, r)] = r
                    pend.pop()
                for f in wait(vivos, timeout=0.3, return_when=FIRST_COMPLETED).done:
                    res[vivos[f]] = f.result()
                    del vivos[f]
                avance(len(res), len(rutas))
        except BrokenProcessPool:
            for r in vivos.values():
                if r not in res and not parar():
                    res[r] = _aislado(r)
        finally:
            ex.shutdown(wait=True, cancel_futures=True)
    return res
