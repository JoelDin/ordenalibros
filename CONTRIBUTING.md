# Contributing

Bug reports, books identified wrongly, translations and code are all welcome.

## Set up

```
git clone https://github.com/JoelDin/ordenalibros.git
cd ordenalibros
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python ordenalibros.pyw
```

Before opening a pull request:

```
ruff check .
python -m pytest
```

To try the app without using your own books, `python scripts/make_demo.py demo-library` writes about 60 public-domain
titles with untidy names, missing metadata and duplicates.

## How it is organised

| Folder | What it holds |
|---|---|
| `src/ordenalibros/core` | Reading, classifying, copying and exporting. No Qt here. |
| `src/ordenalibros/gui` | The PySide6 interface. It uses only the public names of `core`. |
| `src/ordenalibros/locales` | Translations. The English text is the key. |
| `packaging` | What turns the code into installers. |
| `scripts` | Demo library and README screenshots. |

## Rules that do not change

- Original books are opened for reading only. Nothing that exists is overwritten or deleted.
- No network access unless the user clicks something that says so.

## Translations

Copy `src/ordenalibros/locales/es.json`, name it with the code of your language, translate the values and leave the keys
as they are. Keep `{placeholders}` unchanged. Then add the language to `LANGUAGES` in `i18n.py`.

## Releases (maintainer)

1. Update `__version__` in `src/ordenalibros/__init__.py`, `CHANGELOG.md`, and the version in the `.metainfo.xml` file.
2. Run the *Release* workflow by hand to build everything without publishing.
3. Push a tag such as `v1.0.0`. The workflow builds, tests and publishes the downloads.
