"""Book covers: real ones loaded in the background, generated ones for books without."""
from __future__ import annotations

import logging
import threading
import zlib
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from ordenalibros import core
from ordenalibros.core import Book, offline
from ordenalibros.i18n import tr

from .icons import density
from .theme import BOOK_FONT, font, mix, theme

log = logging.getLogger(__name__)

# Bookcloth colours; cream lettering reaches 4.5:1 on all of them.
CLOTH = ("#1F5A4A", "#7A2E2E", "#28476B", "#87481D", "#4E3A66", "#55572A", "#2B5D70", "#8A3853", "#3D4650", "#6B4A3A")
FOIL = QColor("#F6ECD4")
RATIO = 0.70  # width of the space reserved for a cover, relative to its height
CACHE_BYTES = 128 * 1024 * 1024


def cloth(name: str) -> QColor:
    """Always the same colour for the same name, in every session."""
    return QColor(CLOTH[zlib.crc32(name.casefold().encode()) % len(CLOTH)])


def _finish(p: QPainter, w: float, h: float) -> None:
    """Hinge and edge light that make a flat image read as a book."""
    g = QLinearGradient(0, 0, w * 0.075, 0)
    for at, c in ((0, QColor(255, 255, 255, 60)), (0.35, QColor(255, 255, 255, 10)), (0.7, QColor(0, 0, 0, 55)),
                  (1, QColor(0, 0, 0, 0))):
        g.setColorAt(at, c)
    p.fillRect(QRectF(0, 0, w * 0.075, h), g)
    p.setPen(QPen(QColor(0, 0, 0, 45), max(1.0, h / 260)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), h * 0.014, h * 0.014)


def _canvas(w: int, h: int) -> tuple[QImage, QPainter]:
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w, h), h * 0.014, h * 0.014)
    p.setClipPath(path)
    return img, p


def bind(image: QImage, height: int) -> QImage:
    """Scale a real cover into its space and give it rounded corners."""
    box_w = round(height * RATIO)
    scaled = image.scaled(box_w, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    w, h = max(1, scaled.width()), max(1, scaled.height())
    img, p = _canvas(w, h)
    p.fillRect(0, 0, w, h, QColor("white"))
    p.drawImage(0, 0, scaled)
    _finish(p, w, h)
    p.end()
    return img


def _fit(text: str, rect: QRectF, biggest: float, smallest: float, weight: int, italic=False):
    """The largest font at which text fits rect without breaking a word."""
    size = biggest
    while True:
        f = font(size, weight, BOOK_FONT, italic)
        m = QFontMetricsF(f)
        used = m.boundingRect(QRectF(0, 0, rect.width(), 10000), int(Qt.TextFlag.TextWordWrap), text)
        words_fit = max((m.horizontalAdvance(w) for w in text.split()), default=0) <= rect.width()
        if (used.height() <= rect.height() and words_fit) or size <= smallest:
            return f
        size -= max(1.0, size * 0.06)


def _text(p: QPainter, rect: QRectF, text: str, align, biggest, smallest, weight=700, italic=False) -> None:
    f = _fit(text, rect, biggest, smallest, weight, italic)
    m = QFontMetricsF(f)
    flags = int(Qt.TextFlag.TextWordWrap | align)
    while len(text) > 12 and m.boundingRect(rect, flags, text).height() > rect.height() + 1:
        text = text[: int(len(text) * 0.9)].rstrip(" .,…") + "…"
    p.setFont(f)
    p.drawText(rect, flags | int(Qt.TextFlag.TextWrapAnywhere if " " not in text else 0), text)


def generate(title: str, author: str, height: int) -> QImage:
    """A cloth binding with the title and author set on it."""
    w, h = round(height * 0.66), height
    base = cloth(author or title)
    img, p = _canvas(w, h)
    p.fillRect(0, 0, w, h, base)
    style = zlib.crc32(title.encode()) % 3
    align = Qt.AlignmentFlag
    title = title.strip() or tr("Untitled")
    m = w * 0.13
    if style == 0:  # a ruled frame
        p.setPen(QPen(mix(base, FOIL, 0.65), max(1.0, w * 0.008)))
        inset = w * 0.07
        p.drawRect(QRectF(inset + w * 0.03, inset, w - 2 * inset - w * 0.03, h - 2 * inset))
        x, tw = m + w * 0.03, w - 2 * m - w * 0.03
        p.setPen(FOIL)
        _text(p, QRectF(x, h * 0.12, tw, h * 0.46), title, align.AlignHCenter | align.AlignTop, w * 0.145, w * 0.07)
        p.setPen(QPen(FOIL, max(1.0, w * 0.008)))
        p.drawLine(QPointF(x + tw * 0.36, h * 0.65), QPointF(x + tw * 0.64, h * 0.65))
        _text(p, QRectF(x, h * 0.69, tw, h * 0.19), author, align.AlignHCenter | align.AlignBottom,
              w * 0.092, w * 0.06, 400, True)
    elif style == 1:  # a pasted paper label
        label = QRectF(w * 0.16, h * 0.13, w * 0.73, h * 0.42)
        p.fillRect(label, FOIL)
        p.setPen(QPen(base, max(1.0, w * 0.008)))
        g = w * 0.025
        p.drawRect(label.adjusted(g, g, -g, -g))
        p.setPen(base.darker(150))
        _text(p, label.adjusted(w * 0.06, w * 0.06, -w * 0.06, -w * 0.06), title,
              align.AlignCenter, w * 0.125, w * 0.065)
        p.setPen(FOIL)
        _text(p, QRectF(w * 0.16, h * 0.72, w * 0.73, h * 0.18), author, align.AlignHCenter | align.AlignBottom,
              w * 0.092, w * 0.06, 400, True)
    else:  # a contrasting band across the foot
        band = h * 0.70
        p.fillRect(QRectF(0, band, w, h - band), base.darker(135))
        p.fillRect(QRectF(0, band, w, max(1.0, h * 0.008)), mix(base, FOIL, 0.75))
        p.setPen(FOIL)
        _text(p, QRectF(m, h * 0.09, w - m * 1.7, h * 0.55), title, align.AlignLeft | align.AlignTop,
              w * 0.155, w * 0.07)
        _text(p, QRectF(m, band + h * 0.04, w - m * 1.7, h * 0.21), author, align.AlignLeft | align.AlignVCenter,
              w * 0.092, w * 0.06, 400, True)
    _finish(p, w, h)
    p.end()
    return img


class CoverStore(QThread):
    """Loads covers one at a time, newest request first, and keeps the recent ones."""

    ready = Signal(str)  # uid
    _loaded = Signal(str, int, object)

    MAX_QUEUE = 160  # anything older has scrolled away

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache: OrderedDict[tuple, QPixmap] = OrderedDict()
        self._bytes = 0
        self._bare: set[str] = set()  # books known to have no cover
        self._queue: OrderedDict[tuple[str, int], Book] = OrderedDict()
        self._busy: set[tuple[str, int]] = set()
        self._wake = threading.Condition()
        self._stop = False
        self._loaded.connect(self._store)
        self.thumbnails: offline.Thumbnails | None = None  # what is painted when the disk is not connected

    # --- interface thread

    def get(self, book: Book, height: float, dpr: float) -> QPixmap | None:
        """The cover to paint, or None while it is on its way."""
        h = max(8, round(height * dpr))
        if book.uid in self._bare:
            key = ("made", book.title, book.author, h)
            pix = self._hit(key)
            if pix is None:
                pix = QPixmap.fromImage(generate(book.title, book.author, h))
                self._put(key, pix)
        else:
            key = (book.uid, h)
            pix = self._hit(key)
            if pix is None:
                self._request(key, book)
                return None
        pix.setDevicePixelRatio(dpr)
        return pix

    def clear(self) -> None:
        with self._wake:
            self._queue.clear()
        self._cache.clear()
        self._bare.clear()
        self._bytes = 0

    def try_again(self, books: list[Book]) -> None:
        """They have new files, so they may have a cover now."""
        self._bare.difference_update(b.uid for b in books)

    def idle(self) -> bool:
        with self._wake:
            return not self._queue and not self._busy

    def shutdown(self, timeout_ms: int = 5000) -> bool:
        with self._wake:
            self._stop = True
            self._queue.clear()
            self._wake.notify()
        return self.wait(timeout_ms) if self.isRunning() else True

    def _hit(self, key):
        pix = self._cache.get(key)
        if pix is not None:
            self._cache.move_to_end(key)
        return pix

    def _put(self, key, pix: QPixmap) -> None:
        self._cache[key] = pix
        self._bytes += pix.width() * pix.height() * 4
        while self._bytes > CACHE_BYTES and len(self._cache) > 1:
            _, old = self._cache.popitem(last=False)
            self._bytes -= old.width() * old.height() * 4

    def _request(self, key, book: Book) -> None:
        with self._wake:
            if key in self._busy:
                return
            self._queue[key] = book
            self._queue.move_to_end(key)
            while len(self._queue) > self.MAX_QUEUE:
                self._queue.popitem(last=False)
            self._wake.notify()
        if not self.isRunning() and not self._stop:
            self.start(QThread.Priority.LowPriority)

    def _store(self, uid: str, h: int, image) -> None:
        with self._wake:
            self._busy.discard((uid, h))
        if image is None:
            self._bare.add(uid)
        elif (uid, h) not in self._cache:
            self._put((uid, h), QPixmap.fromImage(image))
        self.ready.emit(uid)

    # --- worker thread

    def _read(self, book: Book) -> bytes | None:
        thumbnails = self.thumbnails
        if thumbnails and book.files and not book.files[0].exists():
            image = thumbnails.get(book)
            if image or not any(f.exists() for f in book.files[1:]):
                return image
        return core.cover(book)

    def run(self) -> None:
        while True:
            with self._wake:
                while not self._queue and not self._stop:
                    self._wake.wait()
                if self._stop:
                    return
                key, book = self._queue.popitem(last=True)
                self._busy.add(key)
            image = None
            try:
                data = self._read(book)
                if data:
                    full = QImage.fromData(data)
                    image = None if full.isNull() else bind(full, key[1])
            except Exception:  # a broken file must not stop the others
                log.warning("Could not read the cover of %s", book.title, exc_info=True)
            self._loaded.emit(key[0], key[1], image)


def paint(p: QPainter, box: QRectF, book: Book, store: CoverStore, shadow: bool = True) -> QRectF:
    """Paint the book standing at the bottom centre of box. Returns the space it takes."""
    pix = store.get(book, box.height(), density(p))
    if pix is None:
        w, h = box.height() * 0.66, box.height()
    else:
        size = pix.deviceIndependentSize()
        w, h = size.width(), size.height()
    r = QRectF(round(box.center().x() - w / 2), round(box.bottom() - h), w, h)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if shadow:
        p.setPen(Qt.PenStyle.NoPen)
        for i, a in enumerate((26, 18, 12, 7) if not theme.p.dark else (70, 50, 32, 18)):
            p.setBrush(QColor(8, 20, 14, a))
            p.drawRoundedRect(r.adjusted(-i * 0.6, 1.5 + i, i + 1.5, 0), 4 + i, 4 + i)
    if pix is None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix(QColor(theme.p.sunk), cloth(book.author or book.title), 0.35))
        p.drawRoundedRect(r, 3, 3)
    else:
        p.drawPixmap(r.topLeft(), pix)
    return r


def ribbon(p: QPainter, cover: QRectF, width: float) -> None:
    """The bookmark hanging from a book that needs a look."""
    x, y, h = cover.right() - width * 1.75, cover.top() - 3, width * 2.1
    path = QPainterPath(QPointF(x, y))
    for dx, dy in ((width, 0), (width, h), (width / 2, h - width * 0.45), (0, h)):
        path.lineTo(x + dx, y + dy)
    path.closeSubpath()
    p.setPen(QPen(QColor(60, 35, 0, 90), 1))
    p.setBrush(QColor(theme.p.ribbon))
    p.drawPath(path)
