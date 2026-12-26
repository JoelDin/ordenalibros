"""Text helpers: normalising, repairing broken encodings, and guessing a language."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import lru_cache


def plain(s: str) -> str:
    """Lower case without accents."""
    if s.isascii():
        return s.lower()
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def key(s: str) -> str:
    """Only letters and digits: equal for texts that differ in case, accents or punctuation."""
    return re.sub(r"[\W_]", "", plain(s))


def clean(s: str) -> str:
    """Text that can be shown and stored: no control characters, no broken surrogates."""
    s = s.encode("utf-8", "replace").decode("utf-8")
    out = []
    for c in s:
        category = unicodedata.category(c)
        if category in ("Cc", "Zl", "Zp"):
            out.append(" ")
        elif category not in ("Cf", "Co", "Cn"):
            out.append(c)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", "".join(out))).strip()


# ------------------------------------------------------------------ mojibake
# UTF-8 text that somebody read with one of these encodings («maldiciÃ³n»).
_WRONG = ("cp1252", "cp1250", "cp1257", "cp1254", "mac_roman", "cp850", "cp437", "cp1251")


@lru_cache(None)
def _to_bytes(encoding: str) -> dict[str, int]:
    table = {}
    for b in range(0x80, 0x100):
        try:
            table[bytes([b]).decode(encoding)] = b
        except UnicodeDecodeError:
            table[chr(b)] = b  # decoders usually let undefined bytes through as control characters
    return table


def _plausible(c: str) -> bool:
    o = ord(c)
    if o < 0x80:
        return True
    if 0xC0 <= o < 0x180 or 0x386 <= o < 0x3CF or 0x401 <= o < 0x45F:
        return c.isalpha()
    return c in "¡¿«»ªº·°©®–—‘’“”„…€™"


def _undo(s: str) -> str | None:
    results = set()
    for encoding in _WRONG:
        table = _to_bytes(encoding)
        try:
            raw = bytes(ord(c) if ord(c) < 0x80 else table[c] for c in s)
            fixed = raw.decode("utf-8")
        except (KeyError, UnicodeDecodeError):
            continue
        # «IRMû» would be a capitals word gaining a lower case letter: that was a real quote, not mojibake.
        odd_case = re.search(r"[A-Z]{2}[à-ÿ]", fixed)
        if all(map(_plausible, fixed)) and not odd_case:
            results.add(fixed)
    return results.pop() if len(results) == 1 else None


def fix_mojibake(s: str) -> str:
    """Undo a wrong decoding, only when exactly one valid reading exists; otherwise leave the text alone."""
    if not re.search(r"[^\x00-\x7f]{2}", s):
        return s  # broken letters always come out as two or more odd characters in a row
    whole = _undo(s)
    if whole is not None:
        return whole
    words = s.split(" ")
    fixed = [w if w.isascii() else _undo(w) for w in words]
    rest = "".join(w for w, f in zip(words, fixed, strict=True) if f is None)
    changed = "".join(w for w, f in zip(words, fixed, strict=True) if f not in (None, w))
    if any(ord(c) > 0x7F and not c.isalpha() for c in rest) and re.search("[»”’›]", changed):
        return s  # «A IRMÃ» is Portuguese between quotes, not a broken «û»
    return " ".join(w if f is None else f for w, f in zip(words, fixed, strict=True))


def tidy(s: str) -> str:
    """What every piece of metadata goes through."""
    return clean(fix_mojibake(s))


# ------------------------------------------------------------------ languages
_NAMES = {
    "es": "spa esp spanish espanol castellano castilian",
    "en": "eng english ingles",
    "fr": "fra fre french francais frances",
    "it": "ita italian italiano",
    "pt": "por portuguese portugues",
    "de": "deu ger german deutsch aleman",
    "ca": "cat catalan catala",
    "gl": "glg galician galego gallego",
    "eu": "eus baq basque euskara euskera",
    "nl": "nld dut dutch nederlands",
    "ru": "rus russian",
    "pl": "pol polish polski",
    "ro": "ron rum romanian romana",
    "sv": "swe swedish svenska",
    "da": "dan danish dansk",
    "no": "nor nob nno norwegian norsk",
    "fi": "fin finnish suomi",
    "cs": "ces cze czech",
    "hu": "hun hungarian magyar",
    "tr": "tur turkish turkce",
    "el": "ell gre greek",
    "la": "lat latin",
    "ja": "jpn japanese",
    "zh": "zho chi chinese",
    "ko": "kor korean",
    "ar": "ara arabic",
    "he": "heb hebrew",
    "uk": "ukr ukrainian",
    "hr": "hrv croatian",
    "sr": "srp serbian",
    "sk": "slk slo slovak",
    "sl": "slv slovenian",
    "bg": "bul bulgarian",
    "lt": "lit lithuanian",
    "lv": "lav latvian",
    "et": "est estonian",
    "hi": "hin hindi",
    "fa": "fas per persian",
    "eo": "epo esperanto",
    "vi": "vie vietnamese",
    "id": "ind indonesian",
    "is": "isl ice icelandic",
    "th": "tha thai",
}
_LANGUAGES = {alias: code for code, names in _NAMES.items() for alias in [code, *names.split()]}


def language_code(s: str) -> str:
    """«es-ES», «spa» or «Español» → «es». Empty when it is not a language we recognise."""
    s = plain(clean(s or ""))
    return _LANGUAGES.get(s) or _LANGUAGES.get(re.split(r"[-_ ,;(]", s, maxsplit=1)[0], "")


_COMMON = {
    code: set(words.split())
    for code, words in {
        "es": "el la los las de que y en un una por con para se su del al lo como mas pero sus le ha muy era habia",
        "en": "the of and to in a that it is was he for on with as his her at be you not had but she they have this",
        "fr": "le la les de et des un une du en que qui dans il est pour pas sur ce se au plus elle ne je avec",
        "it": "il la di e che un una per in non con del della si le era i da al lo sono gli nel piu alla mi",
        "pt": "o a os as de que e do da em um uma para com nao se no na por mais dos ao seu sua como mas foi",
        "de": "der die das und in zu den von mit ist nicht ein eine sich auf er sie es im dem war als auch ich",
        "ca": "el la els les de que i en un una per amb no del al es va seva seu mes com pero aquest dels",
        "gl": "o a os as de que e do da en un unha para con non se no na por mais dos ao seu sua como pero foi era",
    }.items()
}


def detect_language(text: str) -> tuple[str, bool]:
    """(code, certain) from the most common words, or ('', False) when it is not clear."""
    words = Counter(re.findall(r"[^\W\d_]+", plain(text[:6000])))
    total = sum(words.values())
    if total < 40:
        return "", False
    scores = sorted(((sum(words[w] for w in common) / total, code) for code, common in _COMMON.items()), reverse=True)
    (best, code), (second, _) = scores[:2]
    if best < 0.2 or best < second * 1.25:
        return "", False
    return code, total >= 80 and best > second * 1.35
