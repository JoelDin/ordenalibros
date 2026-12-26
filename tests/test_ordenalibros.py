import hashlib
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyxl import load_workbook

from ordenalibros import copiar, excel, lectura
from ordenalibros.clasificar import clasificar, clave_autor, nombre_autor, partir_nombre, separar_autores


def epub(p, titulo, autor, saga="", n="", temas=(), texto="Hola"):
    p.parent.mkdir(parents=True, exist_ok=True)
    s = f'<meta name="calibre:series" content="{saga}"/><meta name="calibre:series_index" content="{n}"/>' if saga else ""
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>')
        z.writestr("OEBPS/c.opf", f'<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>{titulo}</dc:title><dc:creator>{autor}</dc:creator>{"".join(f"<dc:subject>{t}</dc:subject>" for t in temas)}{s}</metadata><manifest><item id="a" href="a.xhtml"/></manifest><spine><itemref idref="a"/></spine></package>')
        z.writestr("OEBPS/a.xhtml", f"<html><body><p>{texto}</p></body></html>")


def pdf(p, texto, **meta):
    import pymupdf
    p.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as d:
        d.new_page().insert_text((50, 50), texto)
        d.set_metadata(meta)
        d.save(str(p))


def foto(raiz):
    return {str(p): (hashlib.sha1(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in sorted(raiz.rglob("*")) if p.is_file()}


class Nombres(unittest.TestCase):
    def test_autor(self):
        for a, b in (("ROWLING, J.K.", "J. K. Rowling"), ("García Márquez, Gabriel", "Gabriel García Márquez"), ("Windows User", ""),
                     ("GABRIEL GARCÍA", "Gabriel García"), ("www.lectulandia.com", ""), ("Tijan", "Tijan"), ("Conor O'Brien", "Conor O'Brien")):
            self.assertEqual(nombre_autor(a), b, a)
        self.assertEqual(len({clave_autor(nombre_autor(x)) for x in ("J.K. Rowling", "Rowling, J. K.", "JK Rowling", "Rowling J K")}), 1)
        self.assertEqual(separar_autores(["Ana Ruiz, Juan Gil", "Neil Gaiman & Terry Pratchett"]), ["Ana Ruiz", "Juan Gil", "Neil Gaiman", "Terry Pratchett"])

    def test_archivo(self):
        n = partir_nombre("Holly Black - [Los habitantes del aire 01] - El príncipe cruel (z-lib.org)")
        self.assertEqual((n.trozos, n.saga, n.numero), (["Holly Black", "El príncipe cruel"], "Los habitantes del aire", "1"))
        self.assertEqual(partir_nombre("1984 - George Orwell").trozos, ["1984", "George Orwell"])
        self.assertEqual(partir_nombre("Manual (2019)").trozos, ["Manual (2019)"])

    def test_casos_reales(self):
        base = Path("/x")
        def uno(nombre, titulo="", autor=""):
            b, = clasificar(base, {f"/x/{nombre}.pdf": {"titulo": titulo, "autores": [autor] if autor else [], "texto": ""}})
            return b.titulo, b.autor
        self.assertEqual(uno("balada de nunca jamas, La - Stephanie Garber", "La balada de nunca jamás", "Stephanie Garber"), ("La balada de nunca jamás", "Stephanie Garber"))
        self.assertEqual(uno("2. Las cadenas del rey - Ciriaco Barrera", "2. Las cadenas del rey", "Ciriaco Barrera"), ("Las cadenas del rey", "Ciriaco Barrera"))
        self.assertEqual(uno("Microsoft Word - Jdet.rtf - Uploader", "Microsoft Word - Jdet.rtf", "Uploader")[1], "")
        self.assertEqual(uno("GEORGE R - Usuario", "GEORGE R", "Usuario"), ("George r", ""))
        self.assertEqual(uno("5.-Juego de Tronos - Desconocido", "", "Desconocido"), ("Juego de Tronos", ""))
        self.assertEqual(uno("1984 - George Orwell"), ("1984", "George Orwell"))

    def test_nombre_seguro(self):
        for a, b in (("Dune: Parte 1?", "Dune - Parte 1"), ("AC/DC...", "AC-DC"), ("con", "_con"), ("..", "_"), ("../../x", "-..-x")):
            self.assertEqual(copiar.nombre_seguro(a), b)


class Todo(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = r = Path(t.name).resolve() / "libros"
        epub(r / "hp1.epub", "La piedra filosofal", "Rowling, J. K.", "Harry Potter", "1.0", ["Fantasía"])
        epub(r / "otra/hp1.epub", "La piedra filosofal", "J. K. Rowling", "Harry Potter", "1", ["Fantasía"])
        epub(r / "hp2.epub", "La cámara secreta (Harry Potter, #2)", "J.K. Rowling")
        pdf(r / "La piedra filosofal - JK Rowling.pdf", "x", author="Windows User", title="Microsoft Word - a.doc")
        pdf(r / "Orwell, George - 1984.pdf", "x")
        pdf(r / "apuntes.pdf", "nada")
        for i, a in enumerate(("Ana Ruiz", "Juan Gil", "Eva Paz", "Luis Mora")):
            epub(r / f"c{i}.epub", f"Obra número {i}x", a, "Séptimo Círculo", str(i))
        epub(r / "formula.epub", "=1+1", "Ana Ruiz")
        (r / "roto.epub").write_bytes(b"PK\3\4basura")
        (r / "._hp1.epub").write_bytes(b"mac")
        (r / "foto.jpg").write_bytes(b"x")
        self.d = r / "ordenados"

    def analizar(self):
        rutas, otros, err = lectura.buscar(self.r, self.d)
        return clasificar(self.r, lectura.leer_todos(rutas)), otros, err

    def test_clasifica(self):
        libros, otros, _ = self.analizar()
        self.assertEqual(otros, 1)
        t = {b.titulo: b for b in libros}
        hp = t["La piedra filosofal"]
        self.assertEqual((hp.autor, hp.saga, hp.numero, hp.genero, len(hp.archivos), hp.formatos), ("J. K. Rowling", "Harry Potter", "1", "Fantasía", 3, "EPUB, PDF"))
        self.assertEqual((t["La cámara secreta"].saga, t["La cámara secreta"].numero, t["La cámara secreta"].genero), ("Harry Potter", "2", "Fantasía"))
        self.assertEqual(t["1984"].autor, "George Orwell")
        self.assertEqual(t["Apuntes"].autor, "")
        self.assertTrue(t["Roto"].avisos)
        self.assertFalse([b for b in libros if b.saga == "Séptimo Círculo"])

    def test_copia_excel_y_reanuda(self):
        antes = foto(self.r)
        libros, _, _ = self.analizar()
        plan = copiar.planificar(libros, self.d)
        r = copiar.copiar(plan)
        self.assertEqual({c.estado for c in r.copias}, {"Copiado"})
        self.assertTrue((self.d / "J. K. Rowling/Harry Potter/hp1.epub").exists())
        self.assertTrue((self.d / "J. K. Rowling/Harry Potter/hp1 [2].epub").exists())
        for c in plan:
            self.assertEqual(c.origen.read_bytes(), c.destino.read_bytes())
        h = excel.guardar(self.d / excel.NOMBRE, libros, self.r, plan, self.d)
        wb = load_workbook(h)
        self.assertEqual((wb["Libros"].max_row, wb["Archivos"].max_row), (len(libros) + 1, len(plan) + 1))
        self.assertIn("=1+1", [c.value for c in wb["Libros"]["A"] if c.data_type == "s"])
        self.assertEqual(excel.guardar(self.d / excel.NOMBRE, libros, self.r).name, "Lista de libros (2).xlsx")
        # Repetir: no analiza su propia salida, no duplica nada y los originales siguen iguales.
        libros2, _, _ = self.analizar()
        self.assertEqual(len(libros2), len(libros))
        n = len(foto(self.d))
        r2 = copiar.copiar(copiar.planificar(libros2, self.d))
        self.assertEqual({c.estado for c in r2.copias}, {"Ya estaba"})
        self.assertEqual(len(foto(self.d)), n)
        self.assertEqual({k: v for k, v in foto(self.r).items() if "/ordenados/" not in k}, antes)

    def test_no_sobrescribe(self):
        libros, _, _ = self.analizar()
        plan = copiar.planificar(libros, self.d)
        ajeno = plan[0].destino
        ajeno.parent.mkdir(parents=True)
        ajeno.write_bytes(b"de otro")
        copiar.copiar(plan)
        self.assertEqual(ajeno.read_bytes(), b"de otro")
        self.assertEqual(plan[0].estado, "Copiado")

    def test_repetidos_y_cancelar(self):
        (self.r / "copia.pdf").write_bytes((self.r / "apuntes.pdf").read_bytes())
        libros, _, _ = self.analizar()
        r = copiar.copiar(copiar.planificar(libros, self.d), omitir_repetidos=True)
        self.assertEqual(r.cuenta("Repetido"), 1)
        ev = threading.Event()
        d2 = self.r.parent / "d2"
        r = copiar.copiar(copiar.planificar(libros, d2), avance=lambda i, n, t: ev.set() if i == 3 else None, parar=ev.is_set)
        self.assertTrue(r.cancelado)
        self.assertEqual(r.cuenta("Copiado"), 3)
        self.assertFalse(list(d2.rglob("*.parcial")))

    def test_en_paralelo(self):
        for i in range(40):
            epub(self.r / f"m/{i}.epub", f"Libro {i}", "Ana Ruiz")
        rutas, _, _ = lectura.buscar(self.r, self.d)
        self.assertEqual(len(lectura.leer_todos(rutas, procesos=2)), len(rutas))


if __name__ == "__main__":
    unittest.main()
