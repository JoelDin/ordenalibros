# Changelog

## 1.3.1 - 2026-12-28

Your library only grows.

- Books that are deleted from the folder stay in the library, with what is known of them, also after *Read everything
  again*. This needs the saved copy of the list, which is on unless you turned it off in *Settings*.
- Their files are marked as no longer in the folder, and are left out when copying.
- A deleted book that comes back is not shown twice.

## 1.3.0 - 2026-12-27

Your favourite library first, and always up to date.

- The first page shows your favourite library large, with its covers and how many books it has. Choose it with the star.
  Click the emblem of the app to go back there.
- A library that was read before opens at once. The app then looks at its folder in the background, reads only the books
  that are new or have changed, and takes out the ones that are gone. It looks again every 15 minutes and when the disk
  is connected. This can be turned off in *Settings*.
- The new *Update the library* button (`F5`) does it when you want. *Read everything again* is in the menu.
- Corrections follow a book that is moved to another folder or changed by another program.
- If most of a library is missing, as with another disk in the same place, nothing is taken out without asking.
- The list of libraries on the computer's own disk is saved too, without covers, so they also open at once.
- Installing with pipx is now tested on Windows, macOS and Linux.

## 1.2.0 - 2026-12-27

See your library without its disk.

- Libraries on external disks open from *Recent folders* also when the disk is not connected: with their covers, search,
  filters, statistics, corrections and exports. Opening or copying a book still needs the disk.
- Only the list and small covers are kept, about 3 KB per book, and never the books. It can be turned off in *Settings*.
- The app notices when the disk is connected or unplugged, and goes on from there.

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
