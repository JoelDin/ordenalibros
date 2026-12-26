"""Asks Open Library about one book. The only module that uses the network, and only when the user asks for it."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

from .. import __version__
from .genres import from_tags
from .identifiers import normal_isbn, sane_year
from .model import Book, LookupFailed, Suggestion
from .names import author_key
from .text import clean, key, language_code

URL = "https://openlibrary.org/search.json"
_FIELDS = "key,title,author_name,first_publish_year,publisher,isbn,language,subject,series"
_MAX = 4_000_000


def _get(query: dict[str, str], timeout: float) -> list[dict]:
    url = f"{URL}?{urllib.parse.urlencode({**query, 'fields': _FIELDS, 'limit': 10})}"
    request = urllib.request.Request(
        url, headers={"User-Agent": f"OrdenaLibros/{__version__}", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            raw = answer.read(_MAX + 1)
        docs = json.loads(raw)["docs"] if len(raw) <= _MAX else None
        if isinstance(docs, list):
            return [d for d in docs if isinstance(d, dict)]
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise LookupFailed("Open Library is receiving too many requests. Try again in a while") from e
        raise LookupFailed("Open Library is not working right now. Try again later") from e
    except TimeoutError as e:
        raise LookupFailed("Open Library took too long to answer") from e
    except OSError as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):
            raise LookupFailed("Open Library took too long to answer") from e
        raise LookupFailed("Could not connect to Open Library. Check your internet connection") from e
    except (ValueError, KeyError, TypeError):
        pass
    raise LookupFailed("Open Library sent an answer that cannot be understood")


def _list(value) -> list[str]:
    values = value if isinstance(value, list) else [value] if value else []
    return [clean(str(v)) for v in values]


def _alike(a: str, b: str) -> float:
    return SequenceMatcher(None, key(a), key(b)).ratio() if a and b else 0.0


def _suggestion(doc: dict, book: Book) -> Suggestion:
    title = clean(str(doc.get("title") or ""))
    authors = _list(doc.get("author_name"))
    isbns = [i for i in map(normal_isbn, _list(doc.get("isbn"))) if i]
    languages = [c for c in map(language_code, _list(doc.get("language"))) if c]
    same_isbn = bool(book.isbn) and book.isbn in isbns
    score = _alike(title, book.title)
    if book.author:
        close = max(
            (1.0 if author_key(a) == author_key(book.author) else _alike(a, book.author) for a in authors), default=0
        )
        score = 0.55 * score + 0.45 * close
    else:
        score *= 0.8  # the title alone never makes it certain
    work = str(doc.get("key") or "")
    series = (_list(doc.get("series")) or [""])[0]
    # The record is of the work, with all its editions: publisher, ISBN and language are only safe if unique.
    publishers = _list(doc.get("publisher"))
    return Suggestion(
        source="Open Library",
        title=title,
        author=authors[0] if authors else "",
        series=series,
        genre=from_tags(_list(doc.get("subject"))[:25])[0],
        year=sane_year(str(doc.get("first_publish_year") or "")),
        publisher=publishers[0] if len(set(publishers)) == 1 else "",
        isbn=book.isbn if same_isbn else isbns[0] if len(set(isbns)) == 1 else "",
        language=languages[0] if len(set(languages)) == 1 else "",
        score=round(max(score, 0.95) if same_isbn else min(score, 1.0), 3),
        url=f"https://openlibrary.org{work}" if re.fullmatch(r"/works/OL\w+", work) else "",
    )


def lookup(book: Book, timeout: float = 8) -> list[Suggestion]:
    """What Open Library knows, best match first. Sends the ISBN, or else the title and author, and nothing more."""
    queries = [{"isbn": book.isbn}] if book.isbn else []
    if book.title:
        queries.append({"title": book.title, **({"author": book.author} if book.author else {})})
        queries.append({"q": f"{book.title} {book.author}".strip()})
    best: dict[str, Suggestion] = {}
    for query in queries:
        for doc in _get(query, timeout):
            s = _suggestion(doc, book)
            k = s.url or f"{s.title}|{s.author}"
            if s.title and s.score >= 0.35 and (k not in best or best[k].score < s.score):
                best[k] = s
        if any(s.score >= 0.6 for s in best.values()):
            break
    return sorted(best.values(), key=lambda s: -s.score)[:8]
