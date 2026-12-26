"""Figures about a library."""

from __future__ import annotations

from collections import Counter

from .model import Book


def _sorted(counter: Counter) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda x: (-x[1], x[0]))


def stats(books: list[Book]) -> dict:
    """Totals and (name, count) lists, largest first. In by_genre the name "" stands for «undetermined»."""
    return {
        "books": len(books),
        "files": sum(len(b.files) for b in books),
        "size": sum(b.size for b in books),
        "authors": len({b.author for b in books if b.author}),
        "series": len({(b.author, b.series) for b in books if b.series}),
        "needs_review": sum(b.needs_review for b in books),
        "by_genre": _sorted(Counter(b.genre for b in books)),
        "by_author": _sorted(Counter(b.author for b in books if b.author)),
        "by_language": _sorted(Counter(b.language for b in books if b.language)),
        "by_format": _sorted(Counter(f for b in books for f in b.formats)),
        "by_decade": _sorted(Counter(f"{b.year[:3]}0s" for b in books if len(b.year) == 4)),
    }
