"""Ventana de OrdenaLibros."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import copiar, excel, generos, lectura
from .clasificar import MANUAL, SIN_AUTOR, clasificar, limpio, plano

FONDO, PANEL, TINTA, SUAVE, ACENTO, DUDA = "#f4f2ec", "#ffffff", "#22302a", "#66736c", "#2f6b4f", "#fbefd5"
COLUMNAS = [("titulo", "Título", 300), ("autor", "Autor", 190), ("saga", "Saga", 170), ("numero", "Nº", 45),
            ("genero", "Género", 170), ("formatos", "Formatos", 90), ("fiab_autor", "Fiabilidad", 85)]


def tamano(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def cuantos(n: int, uno: str, varios: str) -> str:
    return f"{miles(n)} {uno if n == 1 else varios}"


def abrir(p: Path) -> None:
    if sys.platform == "win32":
        os.startfile(p)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class App(tk.Tk):
    def __init__(self):
        super().__init__(className="OrdenaLibros")
        self.title("OrdenaLibros")
        self.geometry("1120x720")
        self.minsize(860, 560)
        self.configure(bg=FONDO)
        self.libros, self.visibles, self.origen_leido = [], {}, None
        self.orden, self.cola, self.parar, self.ocupado = ("", False), queue.Queue(), threading.Event(), False
        self.origen, self.destino, self.filtro = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.solo_dudosos, self.omitir = tk.BooleanVar(), tk.BooleanVar()
        self.estado = tk.StringVar(value="Elige la carpeta donde están tus libros y pulsa «Analizar».")
        self._estilo()
        self._construir()
        self.filtro.trace_add("write", lambda *_: self._programar_filtro())
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._tras_filtro = None
        self.after(80, self._mirar_cola)

    # ------------------------------------------------------------ aspecto
    def _estilo(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=FONDO, foreground=TINTA, font=("TkDefaultFont", 10), bordercolor="#d5d2c8")
        s.configure("Titulo.TLabel", font=("TkDefaultFont", 19, "bold"))
        s.configure("Suave.TLabel", foreground=SUAVE)
        s.configure("TEntry", fieldbackground=PANEL, padding=5)
        s.configure("TCombobox", fieldbackground=PANEL, padding=5)
        s.configure("TButton", padding=(12, 6), background="#e6e2d7")
        s.map("TButton", background=[("disabled", "#eeece5"), ("active", "#d9d4c5")], foreground=[("disabled", "#a5aba7")])
        s.configure("Accion.TButton", background=ACENTO, foreground="#ffffff", font=("TkDefaultFont", 10, "bold"))
        s.map("Accion.TButton", background=[("disabled", "#b9c9c0"), ("active", "#25573f")], foreground=[("disabled", "#f4f2ec")])
        s.map("TCheckbutton", background=[("active", FONDO)])
        alto = tk.font.nametofont("TkDefaultFont").metrics("linespace") + 9
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=alto, borderwidth=0)
        s.configure("Treeview.Heading", background="#e6e2d7", font=("TkDefaultFont", 10, "bold"), padding=5)
        s.map("Treeview", background=[("selected", ACENTO)], foreground=[("selected", "#ffffff")])
        s.configure("Horizontal.TProgressbar", background=ACENTO, troughcolor="#e6e2d7")

    def _construir(self):
        caja = ttk.Frame(self, padding=18)
        caja.pack(fill="both", expand=True)
        caja.columnconfigure(1, weight=1)
        caja.rowconfigure(5, weight=1)
        ttk.Label(caja, text="OrdenaLibros", style="Titulo.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(caja, text="Copia tus libros ordenados por autor y saga, y crea un Excel con todos. Los originales no se tocan.",
                  style="Suave.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 12))
        self.controles = []
        for f, (t, v, cmd) in enumerate((("Tus libros", self.origen, self._elegir_origen),
                                         ("Copiar en", self.destino, self._elegir_destino)), 2):
            ttk.Label(caja, text=t).grid(row=f, column=0, sticky="w", padx=(0, 10), pady=3)
            e = ttk.Entry(caja, textvariable=v)
            e.grid(row=f, column=1, sticky="ew", pady=3)
            b = ttk.Button(caja, text="Elegir…", command=cmd)
            b.grid(row=f, column=2, padx=(8, 0), pady=3)
            self.controles += [e, b]

        barra = ttk.Frame(caja)
        barra.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(12, 8))
        self.b_analizar = ttk.Button(barra, text="Analizar", style="Accion.TButton", command=self.analizar)
        self.b_analizar.pack(side="left")
        self.b_editar = ttk.Button(barra, text="Corregir…", command=self.editar)
        self.b_editar.pack(side="left", padx=8)
        ttk.Checkbutton(barra, text="Solo dudosos", variable=self.solo_dudosos, command=self._pintar).pack(side="right")
        ttk.Entry(barra, textvariable=self.filtro, width=26).pack(side="right", padx=(6, 14))
        ttk.Label(barra, text="Buscar").pack(side="right")

        marco = ttk.Frame(caja)
        marco.grid(row=5, column=0, columnspan=3, sticky="nsew")
        marco.rowconfigure(0, weight=1)
        marco.columnconfigure(0, weight=1)
        self.tabla = ttk.Treeview(marco, columns=[c for c, _, _ in COLUMNAS], show="headings", selectmode="extended")
        for c, t, a in COLUMNAS:
            self.tabla.heading(c, text=t, anchor="w", command=lambda c=c: self._ordenar(c))
            self.tabla.column(c, width=a, minwidth=40, stretch=c in ("titulo", "autor", "saga"))
        self.tabla.tag_configure("duda", background=DUDA)
        des = ttk.Scrollbar(marco, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=des.set)
        self.tabla.grid(row=0, column=0, sticky="nsew")
        des.grid(row=0, column=1, sticky="ns")
        self.tabla.bind("<Double-1>", lambda e: self.tabla.identify_row(e.y) and self.editar())
        self.tabla.bind("<Return>", lambda e: self.editar())
        self.tabla.bind("<Control-a>", lambda e: self.tabla.selection_set(self.tabla.get_children()))

        self.progreso = ttk.Progressbar(caja, maximum=1000)
        self.progreso.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 4))
        ttk.Label(caja, textvariable=self.estado, style="Suave.TLabel").grid(row=7, column=0, columnspan=3, sticky="w")
        pie = ttk.Frame(caja)
        pie.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.c_omitir = ttk.Checkbutton(pie, text="No copiar archivos repetidos (idénticos)", variable=self.omitir)
        self.c_omitir.pack(side="left")
        self.b_copiar = ttk.Button(pie, text="Copiar ordenados y crear Excel", style="Accion.TButton", command=self.copiar)
        self.b_copiar.pack(side="right")
        self.b_excel = ttk.Button(pie, text="Solo el Excel…", command=self.solo_excel)
        self.b_excel.pack(side="right", padx=8)
        self.b_cancelar = ttk.Button(pie, text="Cancelar", command=self._cancelar)
        self.b_cancelar.pack(side="right")
        self._activar()

    def _activar(self):
        def pon(w, si):
            w.state(["!disabled" if si else "disabled"])
        libre, hay = not self.ocupado, bool(self.libros)
        for w in (*self.controles, self.b_analizar, self.c_omitir):
            pon(w, libre)
        for w in (self.b_editar, self.b_copiar, self.b_excel):
            pon(w, libre and hay)
        pon(self.b_cancelar, self.ocupado)

    # ------------------------------------------------------------ carpetas
    def _elegir_origen(self):
        d = filedialog.askdirectory(title="Carpeta con tus libros", initialdir=self.origen.get() or str(Path.home()), mustexist=True)
        if d:
            anterior = self.origen.get()
            self.origen.set(d)
            if not self.destino.get() or (anterior and self.destino.get() == str(Path(anterior, "ordenados"))):
                self.destino.set(str(Path(d, "ordenados")))

    def _elegir_destino(self):
        d = filedialog.askdirectory(title="Dónde copiar los libros ordenados", initialdir=self.destino.get() or str(Path.home()))
        if d:
            self.destino.set(d)

    def _rutas(self):
        """Comprueba las dos carpetas. Devuelve (origen, destino) o None tras avisar."""
        if not self.origen.get().strip():
            messagebox.showinfo("Falta la carpeta", "Elige primero la carpeta donde están tus libros.", parent=self)
            return None
        o = Path(self.origen.get().strip()).expanduser()
        if not o.is_dir():
            messagebox.showerror("No encuentro la carpeta", f"Esta carpeta no existe o no está conectada:\n{o}", parent=self)
            return None
        o = o.resolve()
        if not self.destino.get().strip():
            self.destino.set(str(o / "ordenados"))
        d = Path(self.destino.get().strip()).expanduser().resolve()
        if d == o or d in o.parents:
            messagebox.showerror("Elige otra carpeta", "El destino no puede ser la carpeta de tus libros ni una que la contenga. "
                                 "Puede ser una subcarpeta nueva, por ejemplo «ordenados».", parent=self)
            return None
        return o, d

    # ------------------------------------------------------------ trabajo en segundo plano
    def _lanzar(self, trabajo, al_acabar):
        self.ocupado = True
        self.parar.clear()
        self.progreso["value"] = 0
        self._activar()

        def correr():
            try:
                r = trabajo()
                self.cola.put(lambda: self._fin(al_acabar, r))
            except Exception as e:
                traceback.print_exc()
                self.cola.put(lambda e=e: self._fin(lambda _: self._fallo(e), None))
        threading.Thread(target=correr, daemon=True).start()

    def _fin(self, f, r):
        self.ocupado = False
        self._activar()
        f(r)

    def _fallo(self, e):
        self.estado.set("No se pudo terminar.")
        messagebox.showerror("No se pudo terminar", f"{type(e).__name__}: {e}", parent=self)

    def _avance(self, i, n, texto):
        self.cola.put(lambda: (self.progreso.configure(value=1000 * i / max(n, 1)), self.estado.set(texto)))

    def _mirar_cola(self):
        try:
            for _ in range(500):
                self.cola.get_nowait()()
        except queue.Empty:
            pass
        self.after(80, self._mirar_cola)

    def _cancelar(self):
        self.parar.set()
        self.estado.set("Cancelando…")

    def _cerrar(self):
        if self.ocupado and not messagebox.askyesno("Hay un trabajo en marcha", "¿Cancelarlo y salir? Lo ya copiado se conserva.", parent=self):
            return
        self.parar.set()
        self._esperar_y_salir()

    def _esperar_y_salir(self):
        if self.ocupado:
            self.after(100, self._esperar_y_salir)
        else:
            self.destroy()

    # ------------------------------------------------------------ analizar
    def analizar(self):
        rutas = self._rutas()
        if not rutas:
            return
        if any(b.fiab_autor == MANUAL for b in self.libros) and not messagebox.askyesno(
                "Volver a analizar", "Se perderán las correcciones que has hecho a mano. ¿Seguir?", parent=self):
            return
        o, d = rutas
        self.estado.set("Buscando libros…")

        def trabajo():
            libros, otros, errores = lectura.buscar(o, d, self.parar.is_set)
            datos = lectura.leer_todos(libros, lambda i, n: self._avance(i, n, f"Leyendo libros: {miles(i)} de {miles(n)}"), self.parar.is_set)
            if self.parar.is_set():
                return None
            self._avance(1, 1, "Clasificando…")
            return clasificar(o, datos), otros, errores

        def acabar(r):
            if r is None:
                self.estado.set("Análisis cancelado.")
                return
            self.libros, otros, errores = r
            self.origen_leido = o
            self._activar()
            self._pintar()
            t = self._resumen()
            if otros:
                t += f" · {cuantos(otros, 'archivo no es un libro y se queda', 'archivos no son libros y se quedan')} fuera"
            self.estado.set(t)
            if errores:
                messagebox.showwarning("Carpetas sin leer", "No pude entrar en:\n" + "\n".join(limpio(e) for e in errores[:10]), parent=self)
        self._lanzar(trabajo, acabar)

    def _resumen(self):
        if not self.libros:
            return "No encontré libros en esa carpeta."
        return (f"{cuantos(len(self.libros), 'libro', 'libros')} de {cuantos(len({b.autor for b in self.libros if b.autor}), 'autor', 'autores')}"
                f" · {cuantos(sum(b.dudoso for b in self.libros), 'dudoso', 'dudosos')} (en amarillo)")

    # ------------------------------------------------------------ tabla
    def _programar_filtro(self):
        if self._tras_filtro:
            self.after_cancel(self._tras_filtro)
        self._tras_filtro = self.after(250, self._pintar)

    def _ordenar(self, c):
        self.orden = (c, not self.orden[1] if self.orden[0] == c else False)
        self._pintar()

    def _pintar(self):
        self._tras_filtro = None
        q = plano(self.filtro.get()).split()
        lista = [b for b in self.libros if (not self.solo_dudosos.get() or b.dudoso)
                 and all(x in plano(f"{b.titulo} {b.autor} {b.saga} {b.genero}") for x in q)]
        c, inv = self.orden
        if c == "numero":
            lista.sort(key=lambda b: float(b.numero or -1), reverse=inv)
        elif c:
            lista.sort(key=lambda b: plano(getattr(b, c)), reverse=inv)
        self.tabla.delete(*self.tabla.get_children())
        self.visibles = {}
        for b in lista:
            i = self.tabla.insert("", "end", values=self._fila(b), tags=("duda",) if b.dudoso else ())
            self.visibles[i] = b

    @staticmethod
    def _fila(b):
        return [b.autor or SIN_AUTOR if c == "autor" else limpio(getattr(b, c)) for c, _, _ in COLUMNAS]

    # ------------------------------------------------------------ corregir
    def editar(self):
        ids = self.tabla.selection()
        if self.ocupado or not ids:
            if self.libros and not self.ocupado:
                self.estado.set("Selecciona uno o varios libros de la lista para corregirlos.")
            return
        sel = [self.visibles[i] for i in ids]
        varios = len(sel) > 1
        v = tk.Toplevel(self, bg=FONDO)
        v.title("Corregir")
        v.transient(self)
        m = ttk.Frame(v, padding=18)
        m.pack(fill="both", expand=True)
        m.columnconfigure(1, weight=1)
        ttk.Label(m, style="Suave.TLabel", wraplength=430, text=f"{len(sel)} libros. Lo que dejes en blanco no cambia." if varios
                  else "Archivos: " + limpio(", ".join(a.name for a in sel[0].archivos[:3]))).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        campos = [("autor", "Autor"), ("saga", "Saga"), ("genero", "Género")]
        if not varios:
            campos = [("titulo", "Título"), campos[0], campos[1], ("numero", "Nº en la saga"), campos[2]]
        listas = {"autor": sorted({b.autor for b in self.libros if b.autor}, key=plano), "saga": sorted({b.saga for b in self.libros if b.saga}, key=plano),
                  "genero": [*generos.GENEROS, generos.SIN]}
        variables = {}
        for f, (c, t) in enumerate(campos, 1):
            ttk.Label(m, text=t).grid(row=f, column=0, sticky="w", padx=(0, 12), pady=4)
            variables[c] = tk.StringVar(value="" if varios else getattr(sel[0], c))
            w = ttk.Combobox(m, textvariable=variables[c], values=listas[c], width=44) if c in listas else ttk.Entry(m, textvariable=variables[c], width=46)
            w.grid(row=f, column=1, sticky="ew", pady=4)
            if f == 1:
                w.focus_set()

        def guardar():
            nuevos = {c: limpio(x.get()) for c, x in variables.items()}
            if nuevos.get("numero"):
                try:
                    nuevos["numero"] = f"{float(nuevos['numero'].replace(',', '.')):g}"
                except ValueError:
                    messagebox.showerror("Número no válido", "El número en la saga tiene que ser un número, por ejemplo 2 o 2.5.", parent=v)
                    return
            for i, b in zip(ids, sel):
                for c, x in nuevos.items():
                    if (varios or c == "titulo") and not x or x == getattr(b, c):
                        continue
                    setattr(b, c, x or (generos.SIN if c == "genero" else ""))
                    if c == "genero":
                        b.fiab_genero = MANUAL
                if nuevos["autor"]:
                    b.fiab_autor = MANUAL  # guardarlo sin cambios es confirmarlo
                self.tabla.item(i, values=self._fila(b), tags=("duda",) if b.dudoso else ())
            v.destroy()
            self.estado.set(self._resumen())
        pie = ttk.Frame(m)
        pie.grid(row=9, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(pie, text="Descartar", command=v.destroy).pack(side="left", padx=8)
        ttk.Button(pie, text="Guardar", style="Accion.TButton", command=guardar).pack(side="left")
        v.bind("<Return>", lambda e: guardar())
        v.bind("<Escape>", lambda e: v.destroy())
        v.wait_visibility()
        v.grab_set()

    # ------------------------------------------------------------ salida
    def _mismo_origen(self, o):
        if o == self.origen_leido:
            return True
        messagebox.showinfo("Falta analizar", "Has cambiado la carpeta de tus libros. Pulsa «Analizar» otra vez.", parent=self)
        return False

    def solo_excel(self):
        r = filedialog.asksaveasfilename(parent=self, title="Guardar el Excel", initialfile=excel.NOMBRE, defaultextension=".xlsx",
                                         filetypes=[("Excel", "*.xlsx")], confirmoverwrite=False)
        if r:
            self.estado.set("Creando el Excel…")
            self._lanzar(lambda: excel.guardar(Path(r), self.libros, self.origen_leido), lambda p: self.estado.set(f"Excel guardado en {p}"))

    def copiar(self):
        rutas = self._rutas()
        if not rutas or not self._mismo_origen(rutas[0]):
            return
        o, d = rutas
        plan = copiar.planificar(self.libros, d)
        falta = copiar.espacio_necesario(plan)
        cerca = next(p for p in (d, *d.parents) if p.exists())
        libre = copiar.shutil.disk_usage(cerca).free
        if falta > libre and not self.omitir.get():
            messagebox.showerror("No hay espacio", f"Hacen falta {tamano(falta)} y en el destino quedan {tamano(libre)}.", parent=self)
            return
        if not messagebox.askokcancel("Copiar los libros", f"Copiaré {cuantos(len(plan), 'archivo', 'archivos')} ({tamano(falta)}) en:\n{d}\n\n"
                                      "Tus originales se quedan como están.", parent=self):
            return
        omitir = self.omitir.get()

        def trabajo():
            r = copiar.copiar(plan, omitir, lambda i, n, t: self._avance(i, n, f"Copiando {miles(i)} de {miles(n)}: {limpio(t)[:80]}"), self.parar.is_set)
            self._avance(1, 1, "Creando el Excel…")
            return r, excel.guardar(d / excel.NOMBRE, self.libros, o, plan, d)

        def acabar(x):
            r, hoja = x
            errores = [c for c in r.copias if c.estado == "Error"]
            t = [cuantos(r.cuenta("Copiado"), "archivo copiado y comprobado", "archivos copiados y comprobados")]
            for e, uno, varios in (("Ya estaba", "ya estaba", "ya estaban"), ("Repetido", "repetido sin copiar", "repetidos sin copiar"), ("Error", "con error", "con error")):
                if r.cuenta(e):
                    t.append(cuantos(r.cuenta(e), uno, varios))
            if r.cancelado:
                t.append(f"parado antes de acabar: {cuantos(r.cuenta('Pendiente'), 'pendiente', 'pendientes')}")
            self.estado.set(" · ".join(t))
            msg = "\n".join(x[:1].upper() + x[1:] for x in t) + f"\n\nExcel: {hoja.name}"
            if errores:
                msg += "\n\nErrores (todos están en la hoja «Archivos»):\n" + "\n".join(f"{limpio(c.origen.name)}: {limpio(c.detalle)}" for c in errores[:5])
            if r.cancelado:
                msg += "\n\nSi vuelves a pulsar el botón, sigue por donde iba."
            f = messagebox.showwarning if errores or r.cancelado else messagebox.showinfo
            f("Copia parada" if r.cancelado else "Terminado", msg, parent=self)
            if messagebox.askyesno("Abrir la carpeta", "¿Abrir la carpeta de los libros ordenados?", parent=self):
                abrir(d)
        self._lanzar(trabajo, acabar)
