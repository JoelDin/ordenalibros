# OrdenaLibros

Copia una biblioteca de libros desordenada en carpetas `Autor/Saga/libro` y crea un Excel con el nombre, el autor, el
género y la saga de cada uno. **Los originales no se mueven, no se renombran y no se modifican.**

## Usarlo

```
pip install openpyxl pymupdf
python3 ordenalibros.pyw
```

En Linux hace falta también Tkinter (`python3-tkinter` en Fedora, `python3-tk` en Debian y Ubuntu).

1. Elige la carpeta de tus libros y pulsa **Analizar**. Todavía no se escribe nada en el disco.
2. Revisa la lista. En amarillo salen los libros con autor dudoso o desconocido. Con doble clic corriges uno; si
   seleccionas varios, **Corregir…** los cambia a la vez.
3. Pulsa **Copiar ordenados y crear Excel**, o **Solo el Excel…** si no quieres copiar.

Cada copia se relee y se compara con su original. Si cancelas o se desconecta el disco, al repetir sigue por donde iba.
Nunca sobrescribe un archivo que ya exista.

## De dónde salen los datos

- **Autor, título y saga:** de los datos internos (EPUB, MOBI, AZW3, FB2, PDF), del nombre del archivo y de la carpeta.
- **Género:** de las etiquetas del libro; si no tiene, de otros libros del mismo autor o de palabras del texto.

No consulta internet. Son deducciones y puede haber errores: el Excel indica la fiabilidad del autor y del género. De
CBZ, CBR, DJVU, DOC, DOCX, ODT, RTF, TXT y LIT solo se mira el nombre del archivo y la carpeta.

## Pruebas

```
python3 -m unittest discover -s tests
```
