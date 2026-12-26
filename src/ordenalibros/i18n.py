"""Translations. The English text is the key, so untranslated strings still read well."""
from __future__ import annotations

import json
import locale
import os
from importlib import resources

LANGUAGES = {"en": "English", "es": "Español", "gl": "Galego"}
_table: dict[str, str] = {}
_current = "en"


def system_language() -> str:
    """Two-letter code of the system language, or 'en' if it is not one we have."""
    names = [os.environ.get(v, "") for v in ("LC_ALL", "LC_MESSAGES", "LANG")]
    try:
        names.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    first = next((n for n in names if n), "en").lower()
    if first.startswith(("galician", "gl")):
        return "gl"
    if first.startswith(("spanish", "es")):
        return "es"
    return "en"


def set_language(code: str | None = None) -> str:
    """Load a language ('en', 'es', 'gl'); None or an unknown code follows the system."""
    global _current
    _current = code if code in LANGUAGES else system_language()
    _table.clear()
    if _current != "en":
        path = resources.files("ordenalibros") / "locales" / f"{_current}.json"
        _table.update(json.loads(path.read_text(encoding="utf-8")))
    return _current


def current_language() -> str:
    return _current


def tr(text: str, /, **values) -> str:
    """Translate an English source string and fill its {placeholders}."""
    out = _table.get(text, text)
    return out.format(**values) if values else out
