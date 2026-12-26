"""ISBN and publication year, accepted only when they make sense."""

from __future__ import annotations

import datetime
import re


def normal_isbn(s: str) -> str:
    """The 13 digit form of a valid ISBN-10 or ISBN-13, or '' if the check digit is wrong."""
    s = re.sub(r"(?i)^\s*(?:urn:)?isbn(?:-1[03])?[:\s]*", "", s or "")
    s = re.sub(r"[\s\-\u2010-\u2015]", "", s).upper()
    if re.fullmatch(r"\d{9}[\dX]", s) and len(set(s)) > 1:
        if sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s)) % 11:
            return ""
        s = "978" + s[:9]
        return s + str(-sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(s)) % 10)
    if re.fullmatch(r"97[89]\d{10}", s) and not sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(s)) % 10:
        return s
    return ""


def find_isbn(text: str) -> str:
    """The first valid ISBN printed in a text. A page listing many books says nothing about this one."""
    found = []
    for m in re.finditer(
        r"(?i)\bisbn(?:[-\s]?1[03])?[^\d\n]{0,25}?((?:97[89][-\s\u2010-\u2015]?)?\d[\d\-\s\u2010-\u2015]{7,15}[\dX])",
        text,
    ):
        digits = re.sub(r"[\s\-\u2010-\u2015]", "", m[1])
        isbn = normal_isbn(digits) or normal_isbn(digits[:13]) or normal_isbn(digits[:10])
        if isbn and isbn not in found:
            found.append(isbn)
    return found[0] if 0 < len(found) <= 3 else ""


def sane_year(s: str) -> str:
    """The year of a date, if a printed book could have it (converters write 0101-01-01 for «unknown»)."""
    m = re.search(r"(?<!\d)(1[4-9]\d\d|20\d\d)(?!\d)", s or "")
    return m[1] if m and int(m[1]) <= datetime.date.today().year + 1 else ""


_FIRST = re.compile(
    r"(?i)(?:primera edici[oó]n|first (?:published|edition|printing)|1\.?[ªa] edici[oó]n|erstausgabe|"
    r"premi[eè]re [eé]dition|prima edizione|primeira edi[cç][aã]o)\b[^\d©]{0,40}(\d{4})"
)
_COPYRIGHT = re.compile(r"(?i)(?:©|\(c\)|copyright)[^\d]{0,30}(\d{4})")


def find_year(text: str) -> str:
    """The year of the first edition or, failing that, the oldest copyright notice."""
    for rule in (_FIRST, _COPYRIGHT):
        years = sorted(filter(None, (sane_year(y) for y in rule.findall(text))))
        if years:
            return years[0]
    return ""
