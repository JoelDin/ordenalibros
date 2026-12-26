"""Genera el Excel con la lista de libros."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .clasificar import SIN_AUTOR, Libro, limpio
from .copiar import Copia

NOMBRE = "Lista de libros.xlsx"


def _ruta_libre(p: Path) -> Path:
    q, i = p, 1
    while q.exists():
        i += 1
        q = p.with_name(f"{p.stem} ({i}){p.suffix}")
    return q


def _hoja(wb, nombre, columnas, filas, total):
    ws = wb.create_sheet(nombre)
    for i, (_, ancho) in enumerate(columnas, 1):
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{total + 1}"

    def celda(v, cab=False):
        c = WriteOnlyCell(ws, value=limpio(v)[:32000] if isinstance(v, str) else v)
        if isinstance(v, str):
            c.data_type = "s"  # un título que empiece por «=» no es una fórmula
        if cab:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F4B3C")
            c.alignment = Alignment(vertical="center")
        return c

    ws.append([celda(t, True) for t, _ in columnas])
    for f in filas:
        ws.append([celda(v) for v in f])


def _num(s: str):
    try:
        n = float(s)
        return int(n) if n.is_integer() else n
    except ValueError:
        return s


def guardar(ruta: Path, libros: list[Libro], origen: Path, copias: list[Copia] | None = None, base: Path | None = None) -> Path:
    """Escribe el Excel y devuelve su ruta. Si ya había uno, crea otro al lado."""
    carpetas = {}
    for c in copias or []:
        if c.estado in ("Copiado", "Ya estaba"):
            carpetas.setdefault(id(c.libro), str(c.destino.parent.relative_to(base)))
    wb = Workbook(write_only=True)
    _hoja(wb, "Libros", [("Nombre", 50), ("Autor", 30), ("Género", 26), ("Saga", 30), ("Nº", 7), ("Otros autores", 26),
                         ("Formatos", 14), ("Idioma", 9), ("Fiabilidad del autor", 20), ("Fiabilidad del género", 21),
                         ("Archivos", 10), ("Carpeta", 50), ("Avisos", 30)],
          ((b.titulo, b.autor or SIN_AUTOR, b.genero, b.saga, _num(b.numero), b.coautores, b.formatos, b.idioma,
            b.fiab_autor, b.fiab_genero, len(b.archivos), carpetas.get(id(b), ""), b.avisos) for b in libros), len(libros))
    if copias:
        _hoja(wb, "Archivos", [("Original", 80), ("Copia", 80), ("Estado", 12), ("Detalle", 50)],
              ((str(c.origen.relative_to(origen)), str(c.destino.relative_to(base)) if c.estado in ("Copiado", "Ya estaba") else "",
                c.estado, c.detalle) for c in copias), len(copias))
    gen = Counter(b.genero for b in libros).most_common()
    aut = Counter(b.autor for b in libros if b.autor).most_common()
    _hoja(wb, "Por género", [("Género", 34), ("Libros", 10)], gen, len(gen))
    _hoja(wb, "Por autor", [("Autor", 34), ("Libros", 10)], aut, len(aut))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta = _ruta_libre(ruta)
    wb.save(ruta)
    return ruta
