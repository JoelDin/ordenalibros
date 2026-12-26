# Changelog

## 1.1.0 - 2026-12-26

Better authors, after trying it on a real library of 40,000 files.

- People who translated or shared books, and signed them inside, are no longer taken for their authors.
- Finds the author in more untidy file names: «Title💋Author», «#2 Author - Title», «Title_Author_2».
- «TJ Olmo», «Tj Olmo» and «T. J. Olmo» are the same person.
- When the file name and the book give two different names and nothing settles it, the book is marked for review.
- Audiobooks (M4B, and MP3, M4A, OPUS, OGG or FLAC files of 20 MB or more) are sorted too.

## 1.0.0 - 2026-12-26

First public release of the desktop app.

- Reads EPUB, MOBI, AZW3, FB2 and PDF metadata, and falls back on file and folder names for other formats.
- Works out author, series, number and genre, and marks what it is not sure about so you can review it.
- Makes a sorted copy with the folder pattern you choose. Every copy is checked against its original, and the originals
  are only ever read.
- Exports the library to Excel, CSV, JSON or a web catalogue with covers.
- Finds duplicate files and shows statistics about your library.
- Can look a book up in Open Library, only when you ask for it.
- Available in English, Spanish and Galician, with light and dark themes.
- Installers for Windows, macOS and Linux.

## 0.1.0

First version, with a simple window: sorted copy by author and series, and an Excel list.
