"""How often the analysis is right with file names and metadata as people have them."""

from pathlib import Path

from accuracy_cases import rows

from ordenalibros.core.classify import classify
from ordenalibros.core.model import Confidence
from ordenalibros.core.names import author_key
from ordenalibros.core.text import key
from ordenalibros.core.titles import series_key

ROOT = Path("/library")


def _check(book, author, title, series, number):
    """(author is right, the rest is right). Not knowing is the right answer when nobody could know."""
    known = not book.needs_review if author == "-" else author_key(book.author) != author_key(author)
    rest = not title or (key(book.title), series_key(book.series), book.number) == (
        key(title),
        series_key(series),
        number,
    )
    return not known, rest


def test_accuracy_of_each_file_alone():
    wrong, sure_and_wrong, total = [], [], 0
    for name, data, *expected in rows():
        path = str(ROOT / name)
        (book,) = classify(ROOT, {path: data})
        author, rest = _check(book, *expected)
        total += 1
        if not (author and rest):
            wrong.append((name, book.author, book.title, book.series, book.number))
        if not author and book.author_confidence is Confidence.HIGH:
            sure_and_wrong.append(name)
    assert total >= 250 and not sure_and_wrong
    assert len(wrong) <= 0.04 * total, wrong


def test_accuracy_as_one_library():
    """Together, books learn from each other: that may help, but never make one surely wrong."""
    data, expected = {}, {}
    for i, (name, d, *answer) in enumerate(rows()):
        path = str(ROOT / f"d{i}" / name)
        data[path], expected[path] = d, answer
    wrong = []
    for book in classify(ROOT, data):
        for file in book.files:
            author, title, *_ = expected[str(file)]
            if author != "-" and (
                author_key(book.author) != author_key(author) or title and key(book.title) != key(title)
            ):
                wrong.append((file.name, book.author, book.title))
                assert book.author_confidence is not Confidence.HIGH, wrong[-1]
    assert len(wrong) <= 0.04 * len(data), wrong
