"""Copia los libros a la carpeta nueva. Los originales solo se abren para leer y nada se sobrescribe."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .clasificar import Libro

CARPETA_SIN_AUTOR = "_Sin autor identificado"
BLOQUE = 1 << 20
_RESERVADOS = re.compile(r"^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.I)


@dataclass
class Copia:
    origen: Path
    destino: Path
    libro: Libro
    estado: str = "Pendiente"
    detalle: str = ""


@dataclass
class Resultado:
    copias: list[Copia] = field(default_factory=list)
    cancelado: bool = False

    def cuenta(self, estado: str) -> int:
        return sum(c.estado == estado for c in self.copias)


def nombre_seguro(s: str, largo: int = 90) -> str:
    """Nombre válido en Linux, Windows, macOS y discos exFAT."""
    s = unicodedata.normalize("NFC", s.encode("utf-8", "replace").decode("utf-8"))
    s = re.sub(r"\s*:\s*", " - ", s).replace("/", "-").replace("\\", "-").replace('"', "'")
    s = re.sub(r'[<>|?*\x00-\x1f]', "", s)
    s = re.sub(r"\s+", " ", s)[:largo].strip(" .")
    return "_" + s if not s or _RESERVADOS.match(s) else s


def _nombre_archivo(p: Path) -> str:
    ext = p.suffix.strip()
    base = nombre_seguro(p.name[:len(p.name) - len(p.suffix)] if p.suffix else p.name, 180)
    while len((base + ext).encode()) > 240:
        base = base[:-1]
    return base + ext


def planificar(libros: list[Libro], destino: Path) -> list[Copia]:
    """Autor/Saga/archivo, sin dos copias en la misma ruta (ni cambiando solo mayúsculas)."""
    carpetas: dict = {}
    usados: set[str] = set()

    def carpeta(padre: str, nombre: str) -> str:
        n = nombre_seguro(nombre)
        return carpetas.setdefault((padre, n.casefold()), n)

    plan = []
    for b in libros:
        partes = [carpeta("", b.autor or CARPETA_SIN_AUTOR)]
        if b.autor and b.saga:
            partes.append(carpeta(partes[0], b.saga))
        for a in b.archivos:
            n = _nombre_archivo(a)
            base, ext = os.path.splitext(n)
            i = 1
            while (r := "/".join([*partes, n])).casefold() in usados:
                i += 1
                n = f"{base} [{i}]{ext}"
            usados.add(r.casefold())
            plan.append(Copia(a, destino.joinpath(*partes, n), b))
    return plan


def huella(p: Path, parar=lambda: False) -> str:
    h = hashlib.blake2b(digest_size=20)
    with open(p, "rb") as f:
        while b := f.read(BLOQUE):
            if parar():
                raise InterruptedError
            h.update(b)
    return h.hexdigest()


def _copiar_uno(o: Path, d: Path, parar) -> str:
    """Copia a un temporal, relee lo escrito y solo entonces le pone su nombre."""
    d.parent.mkdir(parents=True, exist_ok=True)
    tmp = d.with_name(f".{hashlib.blake2b(d.name.encode(), digest_size=8).hexdigest()}.parcial")
    h = hashlib.blake2b(digest_size=20)
    try:
        with open(o, "rb") as fo, open(tmp, "wb") as fd:
            while b := fo.read(BLOQUE):
                if parar():
                    raise InterruptedError
                h.update(b)
                fd.write(b)
            fd.flush()
            os.fsync(fd.fileno())
            if hasattr(os, "posix_fadvise"):  # para releer del disco y no de la memoria
                os.posix_fadvise(fd.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        if huella(tmp, parar) != h.hexdigest():
            raise OSError("la copia no coincide con el original")
        try:
            shutil.copystat(o, tmp)
        except OSError:
            pass  # hay discos que no admiten fechas o permisos; el contenido ya está comprobado
        if d.exists():
            raise FileExistsError(f"ya existe {d.name}")
        os.rename(tmp, d)
    finally:
        tmp.unlink(missing_ok=True)
    return h.hexdigest()


def espacio_necesario(plan: list[Copia]) -> int:
    t = 0
    for c in plan:
        try:
            if not c.destino.exists():
                t += c.origen.stat().st_size
        except OSError:
            pass
    return t


def copiar(plan: list[Copia], omitir_repetidos=False, avance=lambda i, n, texto: None, parar=lambda: False) -> Resultado:
    """Ejecuta el plan. Se puede cancelar y repetir: lo que ya esté copiado e idéntico no se copia otra vez."""
    res = Resultado(plan)
    tam: dict = defaultdict(int)
    if omitir_repetidos:
        for c in plan:
            try:
                tam[c.origen.stat().st_size] += 1
            except OSError:
                pass
    vistos: dict[str, Copia] = {}
    for i, c in enumerate(plan):
        if parar():
            res.cancelado = True
            break
        avance(i, len(plan), c.origen.name)
        try:
            h = None
            if omitir_repetidos and tam[c.origen.stat().st_size] > 1:
                h = huella(c.origen, parar)
                if h in vistos:
                    c.estado, c.detalle = "Repetido", f"Idéntico a {vistos[h].origen}"
                    continue
            base, ext, n = c.destino.stem, c.destino.suffix, 1
            while c.destino.exists():
                if c.destino.stat().st_size == c.origen.stat().st_size and huella(c.destino, parar) == (h := h or huella(c.origen, parar)):
                    c.estado = "Ya estaba"
                    break
                n += 1
                c.destino = c.destino.with_name(f"{base} (nuevo {n}){ext}")
            else:
                h = _copiar_uno(c.origen, c.destino, parar)
                c.estado = "Copiado"
            vistos.setdefault(h, c)
        except InterruptedError:
            res.cancelado = True
            break
        except OSError as e:
            c.estado, c.detalle = "Error", str(e)
            if e.errno == 28:  # disco lleno: seguir solo daría miles de errores iguales
                c.detalle = "No queda espacio en el disco"
                res.cancelado = True
                break
    avance(len(plan), len(plan), "")
    return res
