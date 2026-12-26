"""Contrast, translations and generated covers."""
import ast
import json
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QColor

from ordenalibros import core
from ordenalibros.gui import covers
from ordenalibros.gui.session import LANGUAGE_NAMES
from ordenalibros.gui.theme import DARK, LIGHT

SRC = Path(core.__file__).resolve().parents[1]


def contrast(a: str, b: str) -> float:
    def light(c):
        parts = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in QColor(c).getRgbF()[:3]]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


@pytest.mark.parametrize("p", [LIGHT, DARK], ids=["light", "dark"])
def test_text_contrast_is_aa(p):
    grounds = (p.wall, p.surface, p.raised, p.sunk, p.tint)
    pairs = [(ink, ground) for ink in (p.ink, p.ink2) for ground in grounds]
    pairs += [(ink, ground) for ink in (p.accent, p.error, p.warn_ink) for ground in (p.wall, p.surface, p.raised)]
    pairs += [(p.warn_ink, p.warn_bg), (p.on_accent, p.accent), (p.on_accent, p.accent_hover), (p.wall, p.ink)]
    assert {pair: round(contrast(*pair), 2) for pair in pairs if contrast(*pair) < 4.5} == {}
    outlines = {g: round(contrast(p.edge, g), 2) for g in (p.wall, p.surface, p.raised)}
    assert min(outlines.values()) >= 3, outlines


def test_lettering_on_cloth_is_readable():
    assert min(contrast(c, covers.FOIL.name()) for c in covers.CLOTH) >= 4.5


def test_generated_covers_are_stable(app):
    assert covers.cloth("Ana Ruiz") == covers.cloth("ANA RUIZ")
    for title in ("", "It", "Supercalifragilisticexpialidocious", "A very long title " * 20):
        assert covers.generate(title, "Ana Ruiz", 336) == covers.generate(title, "Ana Ruiz", 336)


def constants(node) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def literals() -> set[str]:
    found = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "tr" \
                    and node.args and isinstance(node.args[0], ast.Constant):
                found.add(node.args[0].value)
    return found


def core_messages() -> set[str]:
    """What the core says in English for the window to translate: errors, warnings and reasons."""
    found = set()
    for path in (SRC / "core").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args \
                    and getattr(node.exc.func, "id", "") in ("ValueError", "LookupFailed", "NotADirectoryError"):
                found |= constants(node.exc.args[0])
            elif isinstance(node, ast.Return) and node.value:
                found |= {t for t in constants(node.value) if re.match(r"[A-Z][a-z]* \w+ ", t)}
            elif isinstance(node, ast.Dict):
                found |= {v.value for k, v in zip(node.keys, node.values, strict=True)
                          if isinstance(k, ast.Constant) and k.value == "error" and isinstance(v, ast.Constant)}
            elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_MESSAGES":
                found |= constants(node.value)
    return {m for m in found if m[:1].isupper()}


@pytest.mark.parametrize("code", ["es", "gl"])
def test_everything_is_translated(code):
    table = json.loads((SRC / "locales" / f"{code}.json").read_text(encoding="utf-8"))
    wanted = literals() | core_messages() | set(core.GENRES) - {""} | {n for n, _ in core.PATTERNS}
    wanted |= {n for n, _ in core.EXPORTERS.values()} | set(LANGUAGE_NAMES.values())
    assert sorted(wanted - table.keys()) == []
    for english, translated in table.items():
        assert translated.strip()
        assert set(re.findall(r"\{\w+\}", english)) == set(re.findall(r"\{\w+\}", translated)), english
