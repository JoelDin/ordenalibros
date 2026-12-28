<div align="center">

<img src="src/ordenalibros/assets/icon.svg" width="96" alt="">

# OrdenaLibros

**Turn a messy pile of ebooks into a tidy library.**
Point it at a folder, check who wrote what, and get a clean copy sorted by author and series,
with a spreadsheet of everything you own.

[![tests](https://github.com/JoelDin/ordenalibros/actions/workflows/tests.yml/badge.svg)](https://github.com/JoelDin/ordenalibros/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/release/JoelDin/ordenalibros?color=1d6045&label=release)](https://github.com/JoelDin/ordenalibros/releases/latest)
![Windows · macOS · Linux](https://img.shields.io/badge/Windows%20·%20macOS%20·%20Linux-1d6045)
![AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-c98a1b)

[Download](#install) · [How it works](#how-it-works) · [Features](#features) · [Command line](#command-line) · [FAQ](#faq)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/library-dark.webp">
  <img src="docs/img/library-light.webp" width="900" alt="The library window: book covers standing on shelves, with genres and authors on the left">
</picture>

</div>

- **Your originals are only read.** They are never moved, renamed or changed. You get a sorted copy next to them.
- **Every copy is checked.** Each file is read back and compared with its original, and nothing is ever overwritten.
- **Your library stays on your computer.** No account and no tracking. It goes online only when you press *Look up online*.

## Install

One command downloads the latest version, checks it, installs it for your user and opens it. **Your system shows no
"unknown developer" warning this way.** Run it again whenever you want to update.

**Windows** 10, 11: press <kbd>Win</kbd> + <kbd>R</kbd>, type `powershell`, press <kbd>Enter</kbd> and paste this:

```powershell
irm https://raw.githubusercontent.com/JoelDin/ordenalibros/main/install.ps1 | iex
```

**macOS** 14 or newer, and **Linux** x86-64: open the *Terminal* app and paste this:

```bash
curl -fsSL https://raw.githubusercontent.com/JoelDin/ordenalibros/main/install.sh | sh
```

**With [pipx](https://pipx.pypa.io/stable/installation/)**, on any system with Python 3.10 or newer:

```bash
pipx install https://github.com/JoelDin/ordenalibros/archive/refs/heads/main.zip
ordenalibros
```

This way there is no icon in the menu of the system: open it with `ordenalibros`. Update it with
`pipx reinstall ordenalibros`.

You can read [`install.ps1`](install.ps1) and [`install.sh`](install.sh) first: they are short and change no security
setting.

<details>
<summary><b>Download the files yourself</b></summary>

| System | Recommended | Also available |
|---|---|---|
| **Windows** 10, 11 | [Installer](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-Windows-Setup.exe) | [Portable .zip](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-Windows-Portable.zip) |
| **macOS** 14 or newer | [Apple silicon](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-macOS-AppleSilicon.dmg) | [Intel](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-macOS-Intel.dmg) |
| **Linux** x86-64 | [AppImage](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-Linux-x86_64.AppImage) | [.tar.gz with installer](https://github.com/JoelDin/ordenalibros/releases/latest/download/OrdenaLibros-Linux-x86_64.tar.gz) |

The app is not signed with a paid certificate, so files downloaded with a browser are stopped the first time:

- **Windows:** if the browser stops the download, choose *Keep*. In the blue window choose *More info* › *Run anyway*.
- **macOS:** drag the app to *Applications* and try to open it. Choose *Done*, not *Move to Trash*. Then go to *System
  Settings › Privacy & Security*, scroll down and choose *Open Anyway*.
- **Linux:** make the AppImage executable with `chmod +x OrdenaLibros-Linux-x86_64.AppImage`. It needs a recent system:
  Ubuntu 24.04, Fedora 40, Debian 13 or newer.

You can compare your download with [`SHA256SUMS`](https://github.com/JoelDin/ordenalibros/releases/latest/download/SHA256SUMS).

</details>

## How it works

**1. Choose a folder.** OrdenaLibros reads the data inside each book and combines it with the file name and its folder.

**2. Check the doubtful ones.** It says how sure it is about each author. The unsure ones carry a yellow bookmark, so
you check those first instead of all of them.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/detail-dark.webp">
  <img src="docs/img/detail-light.webp" width="900" alt="A selected book with its cover, editable details and a note on how reliable the author is">
</picture>

**3. Make the sorted copy.** Choose how to name the folders and see the result before anything is written.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/organise-dark.webp">
  <img src="docs/img/organise-light.webp" width="900" alt="The copy page, with the folder pattern on the left and a preview of the resulting folders on the right">
</picture>

```text
before                                      after
books/                                      sorted/
├── doyle_-_study_in_scarlet (1).epub       ├── Arthur Conan Doyle/
├── sh_memoirs_v2_final.epub                │   └── Sherlock Holmes/
├── Monte-Cristo.epub                       │       ├── 01 - A Study in Scarlet.epub
└── new/dracula-stoker.pdf                  │       └── 04 - The Memoirs of Sherlock Holmes.epub
                                            ├── Alexandre Dumas/
                                            │   └── Le Comte de Monte-Cristo.epub
                                            ├── Bram Stoker/
                                            │   └── Dracula.pdf
                                            └── Book list.xlsx
```

## Features

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/favourite-dark.webp">
  <img src="docs/img/favourite-light.webp" width="900" alt="The first page: the favourite library, large, with some of its covers, how many books it has and a button to open it">
</picture>

| | |
|---|---|
| **Covers** | Shelves of real covers from EPUB, MOBI, PDF and comics, with a drawn one for books that have none. There is also a table view. |
| **Review** | Go through the doubtful books from the keyboard: `F8` for the next one, `F7` to confirm its author. |
| **Corrections** | Edit one book or many at once, with undo and redo. Corrections are saved and come back the next time you scan. |
| **Online lookup** | Asks [Open Library](https://openlibrary.org) about a book when you want it, and lets you accept each field. |
| **Favourite library** | The first page shows it large, with its covers. It opens at once, however many books it has. |
| **Up to date** | Notices new, changed and moved books in the background, or with `F5`, and reads only those. Your library only grows: books deleted from the folder stay in the list. |
| **Without the disk** | A library on an external disk can be seen, searched and corrected while the disk is unplugged. It keeps the list and small covers, about 3 KB per book, never the books. |
| **Folder patterns** | Seven presets, or your own: `{author}/{series}/{number2} - {title}`. |
| **Duplicates** | Finds byte-identical files and can copy them only once. |
| **Copying** | Pause, cancel and pick up where you left off. File names are safe for Windows and USB drives. |
| **Export** | Excel, CSV, JSON, or a web catalogue in a single file, with covers and search. |
| **Statistics** | Genres, authors, languages, formats and decades. |
| **Yours** | Light and dark themes. English, Spanish and Galician. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/stats-dark.webp">
  <img src="docs/img/stats-light.webp" width="900" alt="Statistics: number of books, authors and series, and bar charts by genre, author, language and format">
</picture>

<sub>The books in these pictures are a demo library of public-domain classics, with covers drawn for it.</sub>

### Formats

| What is read | Formats |
|---|---|
| Details inside the file, and its name | EPUB, MOBI, AZW, AZW3, FB2, PDF |
| Mostly the file and folder name | CBZ, CBR, DJVU, DOC, DOCX, ODT, RTF, TXT, LIT, audiobooks and others |

## Command line

The pipx install also adds `ordenalibros-cli`, for scripts and servers:

```bash
ordenalibros-cli scan ~/Books --export library.xlsx
ordenalibros-cli copy ~/Books /media/usb/Sorted --dry-run
ordenalibros-cli copy ~/Books /media/usb/Sorted --pattern "{author}/{series}/{number2} - {title}" --skip-duplicates
```

## FAQ

<details>
<summary><b>How accurate is it?</b></summary>

It depends on your files. On a set of deliberately awkward file names it had not seen before, it got author, title,
series and number all right in 83% of them. Books with good data inside do better. Genre is the least reliable field:
when a book has no tags, it is a guess from the text, and the app says so.

</details>

<details>
<summary><b>Why a copy, and not just moving the files?</b></summary>

Guesses can be wrong, and a library is hard to rebuild. With a copy you can look at the result, change the pattern and try
again. When you are happy, deleting the old folder is up to you. The app tells you beforehand how much space it needs.

</details>

<details>
<summary><b>How is it different from calibre?</b></summary>

[Calibre](https://calibre-ebook.com) is a complete library manager: it converts, edits and syncs books, and keeps them in
its own database. OrdenaLibros does one job: it puts an existing folder in order and leaves you with ordinary folders and
a spreadsheet. The result is easy to import into calibre.

</details>

<details>
<summary><b>What is sent when I look a book up?</b></summary>

The title, author and ISBN of that one book, to Open Library. Nothing else, and nothing until you press the button.

</details>

## Contributing

Books it gets wrong are the most useful reports: [tell me about one](https://github.com/JoelDin/ordenalibros/issues/new/choose).
To run the code or add a translation, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[AGPL-3.0](LICENSE). Built with [Qt for Python](https://doc.qt.io/qtforpython-6/), [PyMuPDF](https://pymupdf.readthedocs.io)
and [openpyxl](https://openpyxl.readthedocs.io).
