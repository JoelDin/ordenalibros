"""Draws the book covers of the demo library with Qt: seven layouts, a set of motifs and hand-picked palettes.

Everything is made of plain shapes, so there are no image files to license. The same book always gives the same cover.
"""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

W, H = 600, 900
LEFT, CENTER = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter

# The first family that is installed is used, so covers look right on any system and best where all are present.
PALATINO = ["P052", "Palatino Linotype", "Palatino", "Georgia", "DejaVu Serif"]
GARAMOND = ["Garamond Libre", "EB Garamond", "Garamond", "Georgia", "DejaVu Serif"]
CENTURY = ["C059", "Century Schoolbook", "Georgia", "DejaVu Serif"]
BOOKMAN = ["URW Bookman", "Bookman Old Style", "Georgia", "DejaVu Serif"]
GOTHIC = ["URW Gothic", "Century Gothic", "Futura", "Montserrat", "DejaVu Sans"]
GROTESK = ["Inter Display", "Inter", "Helvetica Neue", "Segoe UI", "DejaVu Sans"]
MONTSERRAT = ["Montserrat", "Futura", "Century Gothic", "DejaVu Sans"]


@dataclass(frozen=True)
class Palette:
    ground: str  # background
    ink: str  # main shapes and text
    accent: str
    second: str
    light: str


PALETTES = {
    "oxblood": Palette("#5b1a1f", "#e2bf7a", "#c79a4b", "#3f1015", "#f3e3bf"),
    "forest": Palette("#1f3d32", "#dcc285", "#b8964f", "#142a22", "#f0e6c8"),
    "navy": Palette("#1b2a4a", "#dfc58a", "#c0a05a", "#111c34", "#f2e8cd"),
    "plum": Palette("#43264a", "#e3c49a", "#c08f6a", "#2e1834", "#f4e6d3"),
    "umber": Palette("#6b4226", "#eed3a0", "#d3a660", "#4b2c17", "#f8ebcf"),
    "slate": Palette("#38464f", "#e4d3b0", "#c7a873", "#263138", "#f3ecdb"),
    "teal": Palette("#0f4c55", "#ecd9a8", "#cfa75b", "#0a343b", "#f6eed6"),
    "ochre": Palette("#c98a2b", "#2b2118", "#7a2e1d", "#a86f1c", "#fbeed0"),
    "mars": Palette("#d9572b", "#3a1220", "#f3a63b", "#8f2a26", "#fde3b8"),
    "dusk": Palette("#2c2350", "#f6c28b", "#ec6b56", "#1a1535", "#fdeacb"),
    "rust": Palette("#a63d22", "#f7e3c0", "#f0a04b", "#5d1d16", "#fdf3df"),
    "violet": Palette("#54305f", "#f4c9a0", "#e2725b", "#2d1739", "#fcebd7"),
    "emerald": Palette("#0b6b4f", "#f2d98d", "#e8b23f", "#06402f", "#fbf3d4"),
    "ruby": Palette("#a3203a", "#f6dfae", "#efb04c", "#64102a", "#fdf2d8"),
    "sky": Palette("#8ec5cf", "#17364a", "#f0b64d", "#4f96a8", "#f8f2df"),
    "sand": Palette("#ecd9b4", "#33302c", "#c8502f", "#d1b37d", "#fbf5e6"),
    "cream": Palette("#f4ead5", "#1f2a37", "#c43d2b", "#e0a63a", "#fffaf0"),
    "mint": Palette("#bfd8c6", "#1e3a34", "#e0694a", "#7fae97", "#f7f6e9"),
    "blush": Palette("#eec1b0", "#4a1f2e", "#b8364a", "#dc8f7e", "#fdf1e8"),
    "sea": Palette("#134a68", "#f3ead2", "#ef8a5a", "#0b2f45", "#fbf5e4"),
    "abyss": Palette("#0a2c3d", "#8fd3cf", "#f2b04c", "#061c28", "#e6f4ee"),
    "night": Palette("#141b2e", "#e8dcc0", "#e9b44c", "#26304a", "#f7f0dc"),
    "blood": Palette("#15110f", "#efe4d2", "#b9202a", "#3a1413", "#f9f1e4"),
    "mist": Palette("#c9ced0", "#2a343b", "#8b5e52", "#9aa5aa", "#f2f3f0"),
    "pine": Palette("#234b45", "#eee5c6", "#e39a4a", "#122e2b", "#f8f3df"),
    "rose": Palette("#f0d6cf", "#5a2333", "#c9566b", "#dfaaa5", "#fdf6f1"),
    "sun": Palette("#f2b632", "#2a2430", "#d9452b", "#e08a1e", "#fff4d6"),
    "ice": Palette("#dbe7ec", "#1d3a55", "#d8664a", "#9dbccb", "#fafcfb"),
}


def colour(name: str, alpha: float = 1.0) -> QColor:
    result = QColor(name)
    result.setAlphaF(alpha)
    return result


def mix(a: str, b: str, amount: float) -> str:
    x, y = QColor(a), QColor(b)
    parts = [round(m + (n - m) * amount) for m, n in zip(x.getRgb()[:3], y.getRgb()[:3], strict=True)]
    return QColor(*parts).name()


def darkest(c: Palette) -> str:
    return min((c.ground, c.ink, c.second), key=lambda tone: QColor(tone).lightnessF())


# --- Text -----------------------------------------------------------------------------------------------------------

def make_font(families: list[str], size: float, weight=QFont.Weight.Normal, spacing=0.0, italic=False) -> QFont:
    font = QFont()
    font.setFamilies(families)
    font.setPixelSize(max(1, round(size)))
    font.setWeight(weight)
    font.setItalic(italic)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 + spacing)
    return font


def wrap(words: list[str], count: int, width: Callable[[str], float]) -> list[str]:
    """Split the words in `count` lines as even as possible."""
    if count == 1:
        return [" ".join(words)]
    best: tuple[float, list[str]] | None = None
    for cut in range(1, len(words) - count + 2):
        first = " ".join(words[:cut])
        rest = wrap(words[cut:], count - 1, width)
        widest = max(width(first), *map(width, rest))
        if best is None or widest < best[0]:
            best = widest, [first, *rest]
    return best[1]


def text(p: QPainter, box: QRectF, words: str, families: list[str], ink: str, *, size: float, align=CENTER, spacing=0.0,
         weight=QFont.Weight.Normal, leading=1.08, lines=5, bottom=False, middle=False, italic=False) -> QRectF:
    """Write as large as fits in the box, up to `size`, without breaking words. Returns the area used."""
    parts = words.split()
    while True:
        font = make_font(families, size, weight, spacing, italic)
        metrics = QFontMetricsF(font)
        step = size * leading
        options = (wrap(parts, n, metrics.horizontalAdvance) for n in range(1, min(lines, len(parts)) + 1))
        fitting = next((o for o in options if max(map(metrics.horizontalAdvance, o)) <= box.width()
                        and metrics.capHeight() + step * (len(o) - 1) <= box.height()), None)
        if fitting or size <= 10:
            break
        size -= 1
    fitting = fitting or [words]
    height = metrics.capHeight() + step * (len(fitting) - 1)
    top = box.bottom() - height if bottom else box.center().y() - height / 2 if middle else box.top()
    p.setFont(font)
    p.setPen(QColor(ink))
    for i, line in enumerate(fitting):
        # The spacing after the last letter would push centred lines to the left.
        width = metrics.horizontalAdvance(line) - size * spacing / 200
        x = box.left() if align == LEFT else box.center().x() - width / 2
        p.drawText(QPointF(x, top + metrics.capHeight() + step * i), line)
    return QRectF(box.left(), top, box.width(), height)


# --- Emblems: single figures, drawn around (0, 0) in a square of about 200 units ------------------------------------

def shape(p: QPainter, fill: str, *points: tuple[float, float]) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def disc(p: QPainter, fill: str, x: float, y: float, rx: float, ry: float | None = None) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawEllipse(QPointF(x, y), rx, rx if ry is None else ry)


def stroke(p: QPainter, ink: str, width: float, path: QPainterPath | None = None) -> None:
    p.setPen(QPen(QColor(ink), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if path is not None:
        p.drawPath(path)


def curve(start: tuple[float, float], *segments: tuple[float, ...]) -> QPainterPath:
    """Path from tuples: 2 numbers are a line, 4 a quadratic curve and 6 a cubic one."""
    path = QPainterPath(QPointF(*start))
    for s in segments:
        {2: path.lineTo, 4: path.quadTo, 6: path.cubicTo}[len(s)](*s)
    return path


def solid(p: QPainter, fill: str, start, *segments) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawPath(curve(start, *segments))


def mirrored(p: QPainter, draw: Callable[[], None]) -> None:
    draw()
    p.save()
    p.scale(-1, 1)
    draw()
    p.restore()


def magnifier(p, ink, cut):
    p.save()
    p.rotate(-45)
    shape(p, ink, (-9, 40), (9, 40), (13, 118), (-13, 118))
    p.restore()
    disc(p, ink, -18, -18, 66)
    disc(p, cut, -18, -18, 54)
    # A fingerprint under the glass
    for r in range(10, 48, 9):
        path = QPainterPath()
        path.arcMoveTo(QRectF(-18 - r * 0.8, -18 - r, r * 1.6, r * 2), 215)
        path.arcTo(QRectF(-18 - r * 0.8, -18 - r, r * 1.6, r * 2), 215, -250)
        stroke(p, ink, 3.6, path)


def pipe(p, ink, cut):
    solid(p, ink, (-86, -8), (-22, -8), (-22, 30, -20, 62, -54, 62), (-88, 62, -88, 30, -86, -8))
    solid(p, ink, (-34, 50), (0, 50, 14, 8, 48, -20), (66, -34, 84, -36, 98, -36), (98, -24),
          (80, -24, 68, -20, 56, -8), (26, 24, 8, 66, -44, 64))
    p.fillRect(QRectF(-90, -18, 72, 9), QColor(ink))
    for i, x in enumerate((-60, -44)):
        stroke(p, ink, 5, curve((x, -32), (x - 18, -52, x + 20, -64, x, -90 - 8 * i)))


def violin(p, ink, cut):
    p.save()
    p.rotate(24)
    p.fillRect(QRectF(-6, -104, 12, 100), QColor(ink))
    disc(p, ink, 0, -106, 11)
    mirrored(p, lambda: solid(p, ink, (0, -30), (22, -34, 42, -22, 36, 4), (22, 14, 22, 28, 36, 40),
                              (58, 70, 40, 104, 0, 104), (0, -30)))
    mirrored(p, lambda: stroke(p, cut, 4, curve((17, 10), (10, 18, 24, 34, 15, 46))))
    p.fillRect(QRectF(-14, 54, 28, 5), QColor(cut))
    for x in (-3, 3):
        p.fillRect(QRectF(x - 0.8, -88, 1.6, 170), QColor(cut))
    p.restore()


def crown(p, ink, cut):
    shape(p, ink, (-80, 50), (-92, -40), (-44, 2), (0, -70), (44, 2), (92, -40), (80, 50))
    p.fillRect(QRectF(-80, 58, 160, 16), QColor(ink))
    for x, y in ((-92, -50), (0, -82), (92, -50)):
        disc(p, ink, x, y, 10)
    for x in (-44, 0, 44):
        shape(p, cut, (x, 14), (x + 10, 29), (x, 44), (x - 10, 29))


def key(p, ink, cut):
    for x, y in ((-24, -64), (24, -64), (0, -92)):
        disc(p, ink, x, y, 27)
        disc(p, cut, x, y, 13)
    disc(p, ink, 0, -62, 14)
    p.fillRect(QRectF(-7, -50, 14, 150), QColor(ink))
    p.fillRect(QRectF(-14, -34, 28, 8), QColor(ink))
    for y, w in ((56, 34), (72, 24), (88, 34)):
        p.fillRect(QRectF(0, y, w, 10), QColor(ink))


def rose(p, ink, cut):
    stroke(p, ink, 7, curve((0, 0), (6, 50, -4, 104)))
    for side, y in ((1, 44), (-1, 66)):
        solid(p, ink, (0, y + 14), (side * 20, y - 26, side * 66, y - 22), (side * 56, y + 20, 0, y + 14))
    for i in range(5):
        p.save()
        p.translate(0, -44)
        p.rotate(i * 72)
        disc(p, ink, 0, -26, 31, 27)
        p.restore()
    for r in (44, 31, 18):
        path = QPainterPath()
        for turn in range(3):
            box = QRectF(-r, -44 - r, 2 * r, 2 * r)
            path.arcMoveTo(box, turn * 120 + r * 3)
            path.arcTo(box, turn * 120 + r * 3, 88)
        stroke(p, cut, 4, path)
    disc(p, cut, 0, -44, 6)


def bat(p, ink, cut):
    mirrored(p, lambda: solid(p, ink, (0, -22), (10, -22), (15, -44), (22, -20), (60, -66, 112, -40), (92, -20, 96, 14),
                              (76, -4, 60, 24), (42, 6, 24, 34), (14, 32, 0, 62)))
    mirrored(p, lambda: disc(p, cut, 7, -10, 3))


def raven(p, ink, cut):
    solid(p, ink, (-96, -34), (-70, -46), (-58, -78, -14, -72, -8, -40), (30, -20, 58, 14, 96, 70), (52, 58),
          (30, 66, 8, 62, -4, 56), (-44, 44, -58, 10, -52, -22))
    solid(p, cut, (-14, -14), (24, 4, 40, 26, 58, 48), (20, 42, -8, 26, -14, -14))
    disc(p, cut, -40, -44, 5)
    for x in (-10, 12):
        stroke(p, ink, 5, curve((x, 54), (x - 4, 86), (x - 18, 90)))
        stroke(p, ink, 5, curve((x - 4, 86), (x + 12, 90)))
    p.fillRect(QRectF(-80, 90, 160, 7), QColor(ink))


def whale(p, ink, cut):
    solid(p, ink, (-104, 6), (-104, -52, -30, -62, 20, -36), (54, -18, 64, -14, 78, -34), (62, -58, 74, -72, 74, -72),
          (90, -64, 92, -50, 92, -50), (100, -66, 118, -64, 118, -64), (118, -40, 106, -28, 94, -22),
          (90, 40, 20, 62, -40, 58), (-84, 54, -104, 40, -104, 6))
    for i in range(6):
        stroke(p, cut, 2.6, curve((-94 + i * 5, 24 + i * 5), (-50, 34 + i * 5, -14 + i * 3, 20 + i * 6)))
    disc(p, cut, -56, 0, 5)
    for side in (-1, 1):
        stroke(p, ink, 6, curve((-44, -58), (-44, -88, -44 + side * 24, -100, -44 + side * 32, -78)))


def hourglass(p, ink, cut):
    for y in (-96, 82):
        p.fillRect(QRectF(-62, y, 124, 14), QColor(ink))
    solid(p, ink, (-48, -82), (48, -82), (48, -34, 7, -18, 7, 0), (7, 18, 48, 34, 48, 82), (-48, 82),
          (-48, 34, -7, 18, -7, 0), (-7, -18, -48, -34, -48, -82))
    solid(p, cut, (-39, -76), (39, -76), (39, -60), (-39, -60))
    solid(p, cut, (-2, 6), (2, 6), (6, 26, 38, 40, 39, 50), (20, 52, 8, 34, 0, 34), (-8, 34, -20, 52, -39, 50),
          (-38, 40, -6, 26, -2, 6))


def quill(p, ink, cut):
    p.save()
    p.rotate(32)
    solid(p, ink, (0, 60), (-44, 20, -40, -60, 6, -108), (44, -60, 40, 20, 0, 60))
    stroke(p, cut, 3.5, curve((0, 58), (-4, -20, 4, -88)))
    for y in (-50, -16, 18):
        stroke(p, cut, 2.6, curve((-1, y + 16), (-30, y - 4)))
        stroke(p, cut, 2.6, curve((1, y + 26), (30, y + 4)))
    shape(p, ink, (-4, 56), (4, 56), (1, 106))
    p.restore()
    stroke(p, ink, 5, curve((-84, 98), (-50, 84, -30, 110, 4, 96), (40, 84, 60, 104, 84, 94)))


def heart(p, ink, cut):
    mirrored(p, lambda: solid(p, ink, (0, 84), (0, -36), (14, -84, 92, -78, 88, -16), (84, 24, 34, 52, 0, 84)))
    p.save()
    p.rotate(-32)
    p.fillRect(QRectF(-104, -8, 208, 6), QColor(cut))
    p.restore()


def eye(p, ink, cut):
    for i in range(-4, 5):
        p.save()
        p.rotate(i * 15)
        shape(p, ink, (-4, -70), (4, -70), (0, -100))
        p.restore()
    solid(p, ink, (-100, 0), (-50, -64, 50, -64, 100, 0), (50, 64, -50, 64, -100, 0))
    solid(p, cut, (-80, 0), (-40, -46, 40, -46, 80, 0), (40, 46, -40, 46, -80, 0))
    disc(p, ink, 0, 0, 34)
    disc(p, cut, 0, 0, 14)
    disc(p, ink, 12, -12, 7)


def butterfly(p, ink, cut):
    def wing():
        solid(p, ink, (3, -8), (20, -86, 104, -92, 96, -36), (92, -4, 40, 4, 6, 4))
        solid(p, ink, (4, 2), (50, 2, 88, 26, 70, 60), (48, 92, 10, 62, 4, 14))
        disc(p, cut, 66, -46, 13)
        disc(p, cut, 48, 42, 10)
        stroke(p, ink, 3.5, curve((2, -34), (10, -66, 26, -78)))
    mirrored(p, wing)
    disc(p, ink, 0, 4, 7, 46)


def tree(p, ink, cut):
    solid(p, ink, (-12, 96), (-4, 40, -8, 10), (8, 10), (4, 40, 12, 96))
    for x, y, r in ((0, -54, 44), (-42, -22, 36), (42, -22, 36), (-20, 2, 32), (22, 2, 32)):
        disc(p, ink, x, y, r)
    stroke(p, cut, 4, curve((0, 40), (0, -56)))
    for y, s in ((-8, 30), (-30, 22)):
        mirrored(p, lambda y=y, s=s: stroke(p, cut, 4, curve((0, y + 24), (s, y))))
    p.fillRect(QRectF(-70, 96, 140, 6), QColor(ink))


def mask(p, ink, cut):
    solid(p, ink, (-86, -70), (-40, -50, 40, -50, 86, -70), (96, 20, 50, 96, 0, 100), (-50, 96, -96, 20, -86, -70))
    solid(p, cut, (-56, -12), (-40, -34, -20, -26, -14, -8), (-28, -2, -44, -2, -56, -12))
    solid(p, cut, (56, -12), (40, -34, 20, -26, 14, -8), (28, -2, 44, -2, 56, -12))
    solid(p, cut, (-44, 34), (-20, 52, 20, 52, 44, 34), (30, 82, -30, 82, -44, 34))


def shell(p, ink, cut):
    solid(p, ink, (-16, 88), (16, 88), (22, 66), (70, 40, 104, -10, 86, -42), (60, -86, -60, -86, -86, -42),
          (-104, -10, -70, 40, -22, 66))
    for x, y in ((-72, -34), (-46, -58), (-16, -70), (16, -70), (46, -58), (72, -34)):
        stroke(p, cut, 4, curve((x * 0.13, 64), (x, y)))


def hat(p, ink, cut):
    solid(p, ink, (-52, 30), (-60, -84), (-30, -96, 30, -96, 60, -84), (52, 30))
    solid(p, ink, (-104, 26), (-60, 50, 60, 50, 104, 26), (96, 66, -96, 66, -104, 26))
    shape(p, cut, (-54, 2), (54, 2), (53, 22), (-53, 22))


def candle(p, ink, cut):
    solid(p, ink, (0, -104), (26, -66, 20, -44, 0, -42), (-20, -44, -26, -66, 0, -104))
    disc(p, cut, 0, -58, 6, 11)
    p.fillRect(QRectF(-16, -32, 32, 92), QColor(ink))
    solid(p, ink, (-60, 60), (60, 60), (54, 90, -54, 90, -60, 60))
    path = QPainterPath()
    path.addEllipse(QPointF(68, 70), 15, 15)
    stroke(p, ink, 7, path)


def anchor(p, ink, cut):
    disc(p, ink, 0, -82, 19)
    disc(p, cut, 0, -82, 9)
    p.fillRect(QRectF(-7, -66, 14, 150), QColor(ink))
    p.fillRect(QRectF(-44, -46, 88, 12), QColor(ink))
    stroke(p, ink, 14, curve((-74, 26), (-62, 84, 62, 84, 74, 26)))
    mirrored(p, lambda: shape(p, ink, (74, 0), (96, 38), (54, 34)))


def wolf(p, ink, cut):
    mirrored(p, lambda: solid(p, ink, (0, 98), (0, -34), (26, -44), (66, -100), (76, -34), (94, 8), (58, 24), (30, 70),
                              (22, 90, 0, 98)))
    mirrored(p, lambda: shape(p, cut, (22, -4), (52, -16), (44, 6)))
    shape(p, cut, (-15, 58), (15, 58), (0, 76))
    mirrored(p, lambda: shape(p, cut, (56, -46), (62, -74), (67, -38)))


def flame(p, ink, cut):
    solid(p, ink, (0, 96), (-84, 92, -70, 14, -34, -16), (-30, 10, -18, 14, -14, 8), (-34, -44, 6, -84, 16, -104),
          (14, -60, 70, -30, 66, 34), (62, 78, 34, 96, 0, 96))
    solid(p, cut, (2, 84), (-34, 80, -24, 38, 6, 8), (6, 34, 34, 40, 30, 62), (26, 80, 14, 84, 2, 84))


def fan(p, ink, cut):
    path = QPainterPath(QPointF(0, 78))
    path.arcTo(QRectF(-110, -76, 220, 308), 25, 130)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    p.drawPath(path)
    for i in range(-4, 5):
        angle = math.radians(i * 13)
        stroke(p, cut, 3, curve((0, 74), (math.sin(angle) * 150, 74 - math.cos(angle) * 170)))
    ring = QPainterPath()
    ring.arcMoveTo(QRectF(-62, -2, 124, 160), 28)
    ring.arcTo(QRectF(-62, -2, 124, 160), 28, 124)
    stroke(p, cut, 5, ring)
    disc(p, ink, 0, 80, 9)


def compass(p, ink, cut):
    ring = QPainterPath()
    ring.addEllipse(QPointF(0, 0), 74, 74)
    stroke(p, ink, 5, ring)
    for turn, length in ((45, 62), (0, 104)):
        for i in range(4):
            p.save()
            p.rotate(turn + i * 90)
            shape(p, ink, (0, -length), (15, -15), (0, 0))
            shape(p, cut, (0, -length), (-15, -15), (0, 0))
            stroke(p, ink, 2.5, curve((0, -length), (-15, -15), (0, 0)))
            p.restore()


def star(p, ink, cut):
    for size, fill in ((104, ink), (62, cut), (42, ink)):
        points = [(math.sin(i * math.pi / 8) * r, -math.cos(i * math.pi / 8) * r)
                  for i in range(16) for r in [size if i % 2 == 0 else size * 0.52]]
        shape(p, fill, *points)


def bicorne(p, ink, cut):
    solid(p, ink, (-108, 40), (-70, 20, -56, -72, 0, -76), (56, -72, 70, 20, 108, 40), (60, 62, -60, 62, -108, 40))
    stroke(p, cut, 4.5, curve((-88, 38), (-54, 14, -46, -56, 0, -59), (46, -56, 54, 14, 88, 38)))
    disc(p, cut, 0, -14, 19)
    disc(p, ink, 0, -14, 12)
    disc(p, cut, 0, -14, 5)
    p.fillRect(QRectF(-3, 4, 6, 40), QColor(cut))


def balloon(p, ink, cut):
    solid(p, ink, (-16, 48), (-74, 6, -76, -104, 0, -104), (76, -104, 74, 6, 16, 48))
    mirrored(p, lambda: stroke(p, cut, 5, curve((8, 46), (38, 0, 38, -72, 6, -102))))
    p.fillRect(QRectF(-15, 72, 30, 24), QColor(ink))
    mirrored(p, lambda: stroke(p, ink, 3, curve((13, 48), (12, 74))))


# --- Scenes: they fill the whole cover ------------------------------------------------------------------------------

def sky(p: QPainter, top: str, low: str, until: float = H) -> None:
    gradient = QLinearGradient(0, 0, 0, until)
    gradient.setColorAt(0, QColor(top))
    gradient.setColorAt(1, QColor(low))
    p.fillRect(QRectF(0, 0, W, H), QBrush(gradient))


def ridge(p: QPainter, rng: random.Random, fill: str, base: float, height: float, step: int, jagged=True) -> None:
    points = [(-20.0, H + 10.0)]
    x = -20.0
    up = rng.random() < 0.5
    while x < W + step:
        points.append((x, base - (height if up else height * 0.15) * rng.uniform(0.65, 1.0)))
        x += step * rng.uniform(0.7, 1.3)
        up = not up
    points.append((x, H + 10.0))
    if jagged:
        shape(p, fill, *points)
        return
    segments: list[tuple[float, ...]] = [points[1]]
    for (x1, y1), (x2, y2) in zip(points[1:-2], points[2:-1], strict=True):
        middle = (x1 + x2) / 2
        segments.append((middle, y1, middle, y2, x2, y2))
    solid(p, fill, points[0], *segments, points[-1])


def stars(p: QPainter, rng: random.Random, ink: str, until: float, count=60) -> None:
    for _ in range(count):
        disc(p, ink, rng.uniform(0, W), rng.uniform(0, until), rng.choice((1, 1.3, 2.2)))


def scene_sea(p, c, rng):
    sky(p, c.ground, mix(c.ground, c.accent, 0.55), 640)
    disc(p, c.light, 390, 470, 105)
    for i in range(9):
        y = 590 + i * 38
        fill = mix(mix(c.ground, c.accent, 0.35), c.second, i / 8)
        path = QPainterPath(QPointF(-60 - i * 17, y))
        x = -60 - i * 17
        while x < W + 60:
            path.quadTo(x + 30, y - 20, x + 60, y)
            x += 60
        path.lineTo(x, H)
        path.lineTo(-90, H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(fill))
        p.drawPath(path)
        if i == 1:
            p.save()
            p.translate(270, 588)
            galleon(p, c.second, c.light)
            p.restore()


def galleon(p, ink, sail):
    solid(p, ink, (-120, -14), (-96, 44, -60, 48), (74, 48), (110, 40, 128, -34), (92, -16, 60, -10))
    for x, h in ((-66, 190), (4, 240), (70, 180)):
        p.fillRect(QRectF(x - 2.5, -h, 5, h), QColor(ink))
        for i, w in enumerate((30, 40, 50)):
            y = -h + 20 + i * (h - 50) / 3
            deep = (h - 50) / 3 - 7
            solid(p, sail, (x - w * 0.75, y), (x + w * 0.75, y), (x + w * 1.25, y + deep / 2, x + w, y + deep),
                  (x, y + deep - 12, x - w, y + deep), (x - w * 0.55, y + deep / 2, x - w * 0.75, y))
        shape(p, ink, (x, -h - 14), (x + 28, -h - 8), (x, -h - 1))
    stroke(p, ink, 4, curve((-112, -8), (-164, -44)))
    shape(p, sail, (-154, -36), (-72, -150), (-84, -24))


def scene_mountains(p, c, rng):
    sky(p, c.ground, mix(c.ground, c.light, 0.75), 560)
    disc(p, c.accent, 420, 370, 80)
    far, near = mix(c.ground, c.light, 0.45), mix(darkest(c), "#000000", 0.25)
    for i, (base, height) in enumerate(((560, 190), (650, 170), (750, 150), (860, 110))):
        ridge(p, rng, mix(far, near, i / 3), base, height, 110 - i * 8)


def scene_planet(p, c, rng):
    sky(p, c.second, c.ground, 760)
    stars(p, rng, c.light, 560, 80)
    disc(p, c.accent, 330, 400, 175)
    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(330, 400), 175, 175)
    p.setClipPath(clip)
    for y, h in ((285, 16), (330, 34), (392, 12), (430, 42), (500, 20)):
        p.fillRect(QRectF(130, y, 400, h), colour(c.ground, 0.75))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour(c.second, 0.35))
    shadow = QPainterPath()
    shadow.addEllipse(QPointF(330, 400), 180, 180)
    lit = QPainterPath()
    lit.addEllipse(QPointF(285, 360), 185, 185)
    p.drawPath(shadow.subtracted(lit))
    p.restore()
    disc(p, c.light, 120, 270, 26)
    dark = mix(darkest(c), "#000000", 0.35)
    ridge(p, rng, mix(c.accent, dark, 0.55), 730, 90, 90)
    ridge(p, rng, dark, 830, 90, 70)


def scene_desert(p, c, rng):
    dark = mix(darkest(c), "#000000", 0.2)
    sky(p, c.ground, c.accent, 640)
    disc(p, c.light, 170, 330, 62)
    disc(p, c.light, 400, 250, 30)
    for i, (base, height) in enumerate(((600, 70), (690, 80), (790, 70))):
        ridge(p, rng, mix(c.ground, dark, 0.25 + i * 0.35), base, height, 190, jagged=False)
    for x, h, w in ((330, 220, 34), (380, 300, 40), (438, 180, 30), (290, 130, 26)):  # a city of towers
        ink = mix(c.ground, dark, 0.6)
        shape(p, ink, (x - w * 0.6, 660), (x - w * 0.32, 660 - h), (x + w * 0.32, 660 - h), (x + w * 0.6, 660))
        disc(p, ink, x, 660 - h, w * 0.5)
        p.fillRect(QRectF(x - 1.5, 660 - h - w, 3, w), QColor(ink))
    ridge(p, rng, dark, 800, 90, 170, jagged=False)


def scene_windmills(p, c, rng):
    sky(p, c.ground, c.light, 700)
    disc(p, c.accent, 210, 430, 118)
    ridge(p, rng, mix(c.ground, c.ink, 0.3), 690, 60, 200, jagged=False)
    for x, y, s in ((430, 640, 1.25), (120, 672, 0.62), (250, 684, 0.42)):
        p.save()
        p.translate(x, y)
        p.scale(s, s)
        shape(p, c.light, (-34, 80), (-26, -56), (26, -56), (34, 80))
        shape(p, c.accent, (-34, -54), (0, -100), (34, -54))
        p.fillRect(QRectF(-8, 36, 16, 44), QColor(c.ink))
        p.translate(0, -62)
        p.rotate(18)
        for _ in range(4):
            p.rotate(90)
            p.fillRect(QRectF(-2, -130, 4, 130), QColor(c.ink))
            p.fillRect(QRectF(2, -128, 22, 96), colour(c.ink, 0.72))
        disc(p, c.ink, 0, 0, 7)
        p.restore()
    ridge(p, rng, c.ink, 800, 50, 190, jagged=False)
    p.save()  # a rider and his squire on the hill
    p.translate(170, 762)
    for dx, tall in ((0, 1.0), (74, 0.78)):
        p.save()
        p.translate(dx, 0)
        p.scale(tall, tall)
        solid(p, c.ink, (-26, -22), (-10, -34, 14, -32, 24, -26), (34, -52), (46, -46), (32, -14), (28, 30), (20, 30),
              (18, -4), (-12, -4), (-16, 30), (-24, 30))
        p.fillRect(QRectF(-4, -66, 11, 36), QColor(c.ink))
        disc(p, c.ink, 2, -74, 9)
        if dx == 0:
            stroke(p, c.ink, 3.5, curve((22, 20), (34, -128)))
        p.restore()
    p.restore()


def scene_city(p, c, rng):
    sky(p, c.second, mix(c.ground, c.accent, 0.35), 760)
    disc(p, c.light, 430, 320, 72)
    for layer in range(3):
        fill = mix(mix(c.ground, c.accent, 0.25), c.second, 0.35 + layer * 0.32)
        x = -10.0
        while x < W:
            w, h = rng.uniform(46, 92), rng.uniform(120, 260) - layer * 26
            top = 780 + layer * 40 - h
            shape(p, fill, (x, H), (x, top), (x + w / 2, top - rng.choice((0, 34, 60))), (x + w, top), (x + w, H))
            if layer:
                p.fillRect(QRectF(x + w * 0.68, top - 34, 9, 44), QColor(fill))
            for wx in range(int(x) + 12, int(x + w) - 14, 20):
                for wy in range(int(top) + 22, 860, 32):
                    if rng.random() < 0.28:
                        p.fillRect(QRectF(wx, wy, 8, 13), colour(c.accent, 0.95 if layer else 0.55))
            x += w
    p.fillRect(QRectF(92, 520, 9, 380), QColor(c.second))
    disc(p, mix(c.second, c.accent, 0.45), 96, 494, 62)
    shape(p, c.light, (74, 478), (118, 478), (110, 524), (82, 524))
    shape(p, c.second, (68, 478), (96, 450), (124, 478))


def scene_moor(p, c, rng):
    sky(p, c.second, mix(c.ground, c.light, 0.35), 620)
    disc(p, c.light, 300, 380, 150)
    ridge(p, rng, mix(c.ground, c.light, 0.12), 640, 80, 150, jagged=False)
    p.save()
    p.translate(290, 590)
    p.scale(1.2, 1.2)
    ink = mix(c.second, "#000000", 0.4)
    solid(p, ink, (-92, -30), (-108, -50, -122, -74, -140, -80), (-124, -88, -104, -72, -86, -50),
          (-50, -58, -10, -48, 26, -58),
          (42, -72, 48, -94, 62, -106), (66, -122), (76, -108), (88, -104, 92, -98), (106, -92, 122, -88), (124, -76),
          (110, -70, 90, -68), (80, -50, 72, -34), (72, -14, 62, 0), (62, 34), (60, 70), (44, 70), (46, 34), (38, 2),
          (30, 36), (24, 70), (10, 70), (16, 34), (18, 0), (-10, -8, -42, -14), (-46, 6, -62, 18), (-64, 30, -56, 70),
          (-72, 70), (-82, 34), (-80, 16), (-88, 30, -98, 42), (-94, 70), (-110, 70), (-114, 38), (-98, 14, -102, -8),
          (-100, -22, -92, -30))
    disc(p, c.accent, 88, -92, 3.4)
    p.restore()
    ridge(p, rng, ink, 700, 46, 130, jagged=False)
    for _ in range(90):
        x = rng.uniform(0, W)
        stroke(p, ink, 2, curve((x, 700), (x + 2, 670, x + rng.uniform(-12, 12), 640 + rng.uniform(0, 30))))


def scene_forest(p, c, rng):
    sky(p, c.ground, mix(c.ground, c.light, 0.55), 700)
    disc(p, c.accent, 300, 350, 100)
    for layer in range(4):
        fill = mix(mix(c.ground, c.light, 0.35), c.second, layer / 3)
        for i in range(-1, 13 - layer * 2):
            x = i * (52 + layer * 14) + rng.uniform(-14, 14)
            h = rng.uniform(170, 260) + layer * 34
            base = 690 + layer * 80
            for k in range(4):
                w = (20 + k * 13) * (0.8 + layer * 0.16)
                y = base - h + k * h * 0.21
                shape(p, fill, (x, y), (x + w, y + h * 0.36), (x - w, y + h * 0.36))
            p.fillRect(QRectF(x - 4, base - 40, 8, 260), QColor(fill))


def scene_depths(p, c, rng):
    sky(p, mix(c.ground, c.ink, 0.45), c.second, 820)
    for x, w in ((90, 60), (230, 90), (400, 70)):
        p.setBrush(colour(c.light, 0.08))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x, 0), QPointF(x + w, 0), QPointF(x + w * 3, H), QPointF(x + w, H)]))
    p.save()
    p.translate(300, 470)
    glow = QRadialGradient(QPointF(150, 0), 260)
    glow.setColorAt(0, colour(c.accent, 0.5))
    glow.setColorAt(1, colour(c.accent, 0))
    p.fillRect(QRectF(-300, -260, 600, 520), QBrush(glow))
    solid(p, c.ink, (-190, 0), (-120, -72, 120, -72, 190, 0), (120, 72, -120, 72, -190, 0))
    shape(p, c.ink, (-176, 0), (-228, -44), (-214, 0), (-228, 44))
    solid(p, c.ink, (-50, -50), (-34, -92, 34, -92, 50, -50))
    for x in (-70, 0, 70):
        disc(p, c.second, x, 0, 23)
        disc(p, c.accent, x, 0, 16)
    disc(p, c.accent, 142, 0, 12)
    p.restore()
    for _ in range(26):
        ring = QPainterPath()
        r = rng.uniform(3, 11)
        ring.addEllipse(QPointF(rng.uniform(40, 220), rng.uniform(560, 860)), r, r)
        stroke(p, mix(c.ground, c.ink, 0.6), 2, ring)
    for i in range(9):  # seaweed
        x = 20 + i * 70 + rng.uniform(-16, 16)
        h = rng.uniform(70, 190)
        stroke(p, mix(c.second, c.ink, 0.22), 11, curve((x, H), (x - 30, H - h * 0.4, x + 34, H - h * 0.6, x, H - h)))


def scene_road(p, c, rng):
    sky(p, c.ground, c.light, 640)
    p.save()
    p.translate(300, 520)
    for i in range(24):
        p.save()
        p.rotate(i * 15)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour(c.accent, 0.32))
        p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(-30, -700), QPointF(30, -700)]))
        p.restore()
    p.restore()
    city = mix(c.ground, c.second, 0.6)
    for x, h, w in ((300, 250, 52), (240, 180, 40), (360, 190, 40), (196, 120, 34), (404, 128, 34)):
        p.fillRect(QRectF(x - w / 2, 600 - h, w, h + 20), QColor(city))
        shape(p, c.accent, (x - w / 2 - 5, 600 - h), (x, 600 - h - w * 1.7), (x + w / 2 + 5, 600 - h))
        for y in range(int(600 - h) + 20, 580, 36):
            solid(p, c.accent, (x - 5, y + 16), (x - 5, y + 4), (x, y - 5, x + 5, y + 4), (x + 5, y + 16))
    ridge(p, rng, mix(c.ground, c.second, 0.35), 640, 40, 170, jagged=False)
    solid(p, c.accent, (292, 612), (308, 612), (400, 690, 220, 730, 460, H), (90, H), (90, 740, 350, 690, 292, 612))
    ridge(p, rng, c.second, 880, 40, 150, jagged=False)


def scene_island(p, c, rng):
    sky(p, c.ground, c.light, 600)
    disc(p, c.accent, 420, 380, 90)
    p.fillRect(QRectF(0, 600, W, 300), QColor(c.second))
    for i in range(16):
        y = 620 + i * 17
        x = 420 + rng.uniform(-70, 40)
        p.fillRect(QRectF(x - 40, y, rng.uniform(40, 120), 4), colour(c.light, 0.55))
    solid(p, c.ink, (40, 690), (120, 590, 250, 600, 360, 690))
    for x, lean, h in ((180, 50, 260), (220, -46, 190)):
        top = (x + lean, 640 - h)
        stroke(p, c.ink, 11, curve((x, 650), (x - lean * 0.3, 640 - h * 0.5, *top)))
        for angle in (-160, -125, -80, -35, 0, 30, 200):
            a = math.radians(angle)
            tip = (top[0] + math.cos(a) * 110, top[1] + math.sin(a) * 60 + 44)
            solid(p, c.ink, top, (top[0] + math.cos(a) * 60, top[1] + math.sin(a) * 64 - 14, *tip),
                  (top[0] + math.cos(a) * 50, top[1] + math.sin(a) * 34 + 14, *top))
    stroke(p, c.accent, 7, curve((288, 640), (312, 664)))
    stroke(p, c.accent, 7, curve((312, 640), (288, 664)))


def scene_globe(p, c, rng):
    sky(p, c.ground, mix(c.ground, c.light, 0.5), 760)
    p.save()
    p.translate(300, 600)
    p.scale(0.86, 0.86)
    disc(p, c.second, 0, 0, 230)
    for i in range(-3, 4):
        ring = QPainterPath()
        ring.addEllipse(QPointF(0, 0), abs(i) * 76, 230)
        stroke(p, mix(c.second, c.light, 0.35), 2.5, ring)
        y = i * 62
        half = math.sqrt(230 ** 2 - y ** 2)
        stroke(p, mix(c.second, c.light, 0.35), 2.5, curve((-half, y), (half, y)))
    p.setPen(QPen(QColor(c.accent), 7, Qt.PenStyle.DashLine))
    p.drawPath(curve((-222, 60), (-90, -80, 60, 120, 214, -84)))
    p.restore()
    p.save()
    p.translate(420, 345)
    p.scale(0.9, 0.9)
    balloon(p, c.accent, c.light)
    p.restore()
    for x, y, s in ((120, 370, 1.0), (520, 560, 0.7), (270, 330, 0.6)):
        for dx, r in ((-30, 18), (0, 27), (32, 20)):
            disc(p, c.light, x + dx * s, y, r * s)
        p.fillRect(QRectF(x - 46 * s, y + 6 * s, 94 * s, 15 * s), QColor(c.light))


def scene_cave(p, c, rng):
    tones = [mix(c.accent, c.second, i / 6) for i in range(7)]
    p.fillRect(QRectF(0, 0, W, H), QColor(c.second))
    for i in range(6, -1, -1):
        r = 70 + i * 74
        points = [(300 + math.cos(k / 22 * math.tau) * r * 0.82 * rng.uniform(0.88, 1.1),
                   540 + math.sin(k / 22 * math.tau) * r * rng.uniform(0.88, 1.1)) for k in range(22)]
        shape(p, tones[i], *points)
    disc(p, c.light, 300, 540, 44)
    ink = mix(c.second, "#000000", 0.3)
    shape(p, ink, (0, H), (0, 800), (180, 770), (250, 720), (350, 724), (430, 780), (W, 800), (W, H))
    for x, tall in ((272, 58), (300, 66), (326, 54)):
        solid(p, ink, (x - 8, 724), (x - 9, 724 - tall * 0.7, x, 724 - tall * 0.78),
              (x + 9, 724 - tall * 0.7, x + 8, 724))
        disc(p, ink, x, 724 - tall, 7.5)


# --- Patterns -------------------------------------------------------------------------------------------------------

def pattern_scallops(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for row in range(-1, 26):
        for col in range(-1, 9):
            x, y = col * 75 + (37.5 if row % 2 else 0), row * 37.5
            for r, fill in ((37.5, c.accent), (32, c.ground), (24, c.ink), (18, c.ground), (9, c.accent)):
                disc(p, fill, x, y, r)


def pattern_tiles(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.light))
    for row in range(9):
        for col in range(6):
            p.save()
            p.translate(col * 100 + 50, row * 100 + 50)
            for turn in range(4):
                p.save()
                p.rotate(turn * 90)
                solid(p, c.ground, (0, 0), (-34, -20, 0, -46), (34, -20, 0, 0))
                solid(p, c.accent, (50, -50), (50, -20), (22, -22, 20, -50))
                p.restore()
            disc(p, c.second, 0, 0, 9)
            p.restore()


def pattern_leaves(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for col in range(5):
        x = 60 + col * 120
        stroke(p, c.ink, 3, curve((x, -10), (x, H + 10)))
        for row in range(13):
            y = row * 74 + (37 if col % 2 else 0)
            for side in (-1, 1):
                fill = c.accent if (row + col) % 3 == 0 else c.ink
                solid(p, fill, (x, y), (x + side * 10, y - 46, x + side * 52, y - 50), (x + side * 46, y - 4, x, y))


def pattern_waves(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for row in range(-1, 24):
        y = row * 40
        path = QPainterPath(QPointF(-40, y))
        for i in range(8):
            path.cubicTo(-40 + i * 100 + 30, y - 40, -40 + i * 100 + 70, y + 40, 60 + i * 100, y)
        stroke(p, (c.ink, c.accent, c.second)[row % 3], 9, path)


def pattern_stars(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for row in range(13):
        for col in range(9):
            p.save()
            p.translate(col * 75 + (37 if row % 2 else 0), row * 75)
            p.scale(0.26, 0.26)
            if (row + col) % 2:
                star(p, c.accent, c.ground)
            else:
                disc(p, c.ink, 0, 0, 22)
            p.restore()


def pattern_diamonds(p, c, rng):
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for row in range(-1, 20):
        for col in range(-1, 9):
            x, y = col * 80 + (40 if row % 2 else 0), row * 50
            shape(p, (c.second, c.accent)[(row // 2 + col) % 2], (x, y - 46), (x + 36, y), (x, y + 46), (x - 36, y))
            shape(p, c.ink, (x, y - 15), (x + 12, y), (x, y + 15), (x - 12, y))


# --- Layouts --------------------------------------------------------------------------------------------------------

def place(p: QPainter, emblem: Callable, x: float, y: float, size: float, ink: str, cut: str) -> None:
    p.save()
    p.translate(x, y)
    p.scale(size / 200, size / 200)
    emblem(p, ink, cut)
    p.restore()


def cloth(p, c, title, author, art, rng):
    """Cloth binding with gold stamping."""
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    for i in range(0, H, 3):
        p.fillRect(QRectF(0, i, W, 1), colour("#000000", rng.uniform(0.03, 0.12)))
    for i in range(0, W, 3):
        p.fillRect(QRectF(i, 0, 1, H), colour("#ffffff", rng.uniform(0.0, 0.07)))
    for inset, width in ((44, 5), (56, 1.6)):
        p.setPen(QPen(QColor(c.ink), width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(inset, inset, W - 2 * inset, H - 2 * inset))
    for x, y, turn in ((56, 56, 0), (W - 56, 56, 90), (W - 56, H - 56, 180), (56, H - 56, 270)):
        p.save()
        p.translate(x, y)
        p.rotate(turn)
        for r in (62, 50):
            path = QPainterPath()
            path.arcMoveTo(QRectF(-r, -r, 2 * r, 2 * r), 270)
            path.arcTo(QRectF(-r, -r, 2 * r, 2 * r), 270, 90)
            stroke(p, c.ink, 1.8, path)
        solid(p, c.ink, (8, 8), (12, 34, 36, 36), (34, 12, 8, 8))
        p.restore()
    text(p, QRectF(96, 132, W - 192, 220), title, PALATINO, c.ink, size=62, weight=QFont.Weight.Bold, middle=True)
    place(p, art, 300, 530, 250, c.ink, c.ground)
    p.fillRect(QRectF(250, 712, 100, 2), QColor(c.ink))
    text(p, QRectF(90, 746, W - 180, 60), author, PALATINO, c.ink, size=37, spacing=2, lines=2)


def poster(p, c, title, author, art, rng):
    """A landscape that fills the cover."""
    art(p, c, rng)
    ink = c.light if QColor(c.ground).lightnessF() < 0.55 else c.ink
    text(p, QRectF(44, 58, W - 88, 190), title, GOTHIC, ink, size=74, weight=QFont.Weight.DemiBold, leading=1.04,
         lines=4)
    shade = QLinearGradient(0, 720, 0, H)  # the author must be readable over any landscape
    dark = mix(darkest(c), "#000000", 0.3)
    shade.setColorAt(0, colour(dark, 0))
    shade.setColorAt(0.75, colour(dark, 0.88))
    p.fillRect(QRectF(0, 720, W, H - 720), QBrush(shade))
    text(p, QRectF(44, 812, W - 88, 44), author.upper(), GOTHIC, c.light, size=30, spacing=10,
         weight=QFont.Weight.DemiBold, lines=1, bottom=True)


def swiss(p, c, title, author, art, rng):
    """A grid of quarter circles with a heavy title aligned to the left."""
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    cell = 120
    fills = [c.ink, c.accent, c.second, c.light]
    previous = None
    for row in range(4):
        for col in range(5):
            x, y = col * cell, row * cell
            back, front = rng.sample(fills, 2)
            if back == previous:
                back, front = front, back
            previous = back
            p.fillRect(QRectF(x, y, cell + 1, cell + 1), QColor(back))
            kind = rng.randrange(5)
            p.save()
            p.setClipRect(QRectF(x, y, cell, cell))
            if kind < 2:
                cx, cy = x + rng.choice((0, cell)), y + rng.choice((0, cell))
                disc(p, front, cx, cy, cell)
                if kind:
                    disc(p, back, cx, cy, cell / 2)
            elif kind == 2:
                disc(p, front, x + cell / 2, y + cell / 2, cell / 2)
            elif kind == 3:
                shape(p, front, (x, y), (x + cell, y + cell), (x, y + cell))
            else:
                for k in range(4):
                    p.fillRect(QRectF(x, y + k * 30, cell, 15), QColor(front))
            p.restore()
    x, y = rng.choice((1, 2)) * cell, cell
    p.fillRect(QRectF(x, y, 2 * cell, 2 * cell), QColor(c.ground))
    place(p, art, x + cell, y + cell, 190, c.ink, c.ground)
    text(p, QRectF(40, 524, W - 80, 260), title, GROTESK, c.ink, size=84, align=LEFT, weight=QFont.Weight.Black,
         leading=1.0, spacing=-2)
    p.fillRect(QRectF(40, 806, W - 80, 4), QColor(c.ink))
    text(p, QRectF(40, 830, W - 80, 34), author, GROTESK, c.ink, size=34, align=LEFT, weight=QFont.Weight.DemiBold,
         lines=1)


def label(p, c, title, author, art, rng):
    """Patterned paper with a pasted label."""
    art[0](p, c, rng)
    box = QRectF(92, 250, W - 184, 400)
    p.fillRect(box.translated(5, 7), colour("#000000", 0.28))
    p.fillRect(box, QColor(c.light))
    dark = next((tone for tone in (c.ink, c.second) if QColor(tone).lightnessF() < 0.45), c.ground)
    p.setPen(QPen(QColor(dark), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(box.adjusted(13, 13, -13, -13))
    p.setPen(QPen(QColor(dark), 1))
    p.drawRect(box.adjusted(19, 19, -19, -19))
    place(p, art[1], 300, 336, 92, dark, c.light)
    text(p, QRectF(box.left() + 40, 408, box.width() - 80, 130), title, GARAMOND, dark, size=56,
         weight=QFont.Weight.Bold, middle=True, lines=4)
    p.fillRect(QRectF(270, 560, 60, 2), QColor(dark))
    text(p, QRectF(box.left() + 34, 582, box.width() - 68, 44), author, GARAMOND, dark, size=33, italic=True, lines=2)


def deco(p, c, title, author, art, rng):
    """Art deco arch with a sunburst."""
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    arch = curve((96, 590), (96, 300), (96, 30, 504, 30, 504, 300), (504, 590), (96, 590))
    p.save()
    p.setClipPath(arch)
    p.fillRect(QRectF(0, 0, W, H), QColor(c.second))
    p.translate(300, 590)
    for i in range(-9, 10):
        p.save()
        p.rotate(i * 10)
        shape(p, c.ground if i % 2 else c.accent, (0, 0), (-62, -700), (62, -700))
        p.restore()
    p.restore()
    disc(p, c.second, 300, 350, 146)
    ring = QPainterPath()
    ring.addEllipse(QPointF(300, 350), 134, 134)
    stroke(p, c.ink, 3, ring)
    place(p, art, 300, 350, 186, c.ink, c.second)
    for grow, width in ((0, 6), (14, 2)):
        p.save()
        p.translate(300, 590)
        p.scale(1 + grow / 204, 1 + grow / 480)
        p.translate(-300, -590)
        stroke(p, c.ink, width, arch)
        p.restore()
    for y in (628, 636):
        p.fillRect(QRectF(82, y, 436, 3), QColor(c.ink))
    text(p, QRectF(60, 664, W - 120, 124), title.upper(), GOTHIC, c.ink, size=50, spacing=5,
         weight=QFont.Weight.DemiBold, middle=True, leading=1.14)
    text(p, QRectF(60, 820, W - 120, 32), author, GOTHIC,
         c.light if QColor(c.ground).lightnessF() < 0.55 else c.ink, size=31, spacing=3, lines=1)


def band(p, c, title, author, art, rng):
    """One big figure above a paper band."""
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    disc(p, mix(c.ground, c.accent, 0.85), 300, 292, 214)
    place(p, art, 300, 292, 350, c.ink, mix(c.ground, c.accent, 0.85))
    p.fillRect(QRectF(0, 574, W, H - 574), QColor(c.light))
    p.fillRect(QRectF(0, 574, W, 12), QColor(c.ink))
    dark = c.ink if QColor(c.ink).lightnessF() < 0.45 else c.second
    text(p, QRectF(48, 620, W - 96, 170), title, CENTURY, dark, size=66, align=LEFT, weight=QFont.Weight.Bold,
         leading=1.06, spacing=-1)
    text(p, QRectF(48, 824, W - 96, 34), author, CENTURY, mix(dark, c.accent, 0.35), size=34, align=LEFT, italic=True,
         lines=1)


def type_only(p, c, title, author, art, rng):
    """Each word of the title as wide as the cover."""
    p.fillRect(QRectF(0, 0, W, H), QColor(c.ground))
    words = title.upper().split()
    lines: list[str] = []
    for word in words:  # short words share a line with the next one
        if lines and len(lines[-1]) <= 3:
            lines[-1] += " " + word
        else:
            lines.append(word)
    sizes = []
    for line in lines:
        width = QFontMetricsF(make_font(MONTSERRAT, 100, QFont.Weight.Black)).horizontalAdvance(line)
        sizes.append(min(100 * (W - 96) / width, 210))
    total = sum(s * 0.86 for s in sizes)
    shrink = min(1, 430 / total)
    y = 56.0
    for i, (line, size) in enumerate(zip(lines, sizes, strict=True)):
        size *= shrink
        font = make_font(MONTSERRAT, size, QFont.Weight.Black)
        p.setFont(font)
        p.setPen(QColor(c.accent if i % 2 else c.ink))
        y += QFontMetricsF(font).capHeight()
        p.drawText(QPointF(48 - size * 0.05, y), line)
        y += size * 0.15
    room = 800 - y
    size = min(room, 500) * 0.94
    place(p, art, W / 2, y + room / 2, size, c.accent, c.ground)
    p.fillRect(QRectF(48, 806, 56, 6), QColor(c.accent))
    text(p, QRectF(48, 832, W - 96, 30), author, MONTSERRAT, c.ink, size=33, align=LEFT, weight=QFont.Weight.Bold,
         lines=1)


def finish(p: QPainter) -> None:
    """The light on the hinge and a very soft vignette make a flat drawing look like a book."""
    hinge = QLinearGradient(0, 0, 34, 0)
    for at, tone, alpha in ((0, "#ffffff", 0.16), (0.35, "#000000", 0.05), (0.6, "#000000", 0.2),
                            (0.75, "#ffffff", 0.12), (1, "#ffffff", 0)):
        hinge.setColorAt(at, colour(tone, alpha))
    p.fillRect(QRectF(0, 0, 34, H), QBrush(hinge))
    light = QLinearGradient(0, 0, W, H)
    light.setColorAt(0, colour("#ffffff", 0.07))
    light.setColorAt(0.5, colour("#ffffff", 0))
    light.setColorAt(1, colour("#000000", 0.1))
    p.fillRect(QRectF(0, 0, W, H), QBrush(light))


def draw(title: str, author: str, layout: str, art: str, palette: str) -> QImage:
    """`art` is the name of an emblem or a scene; for the label layout, "pattern+emblem"."""
    names = globals()
    figure = tuple(names[n] for n in art.split("+")) if "+" in art else names[art]
    image = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    names[layout](p, PALETTES[palette], title, author, figure, random.Random(title))
    finish(p)
    p.end()
    return image


def to_jpeg(image: QImage, quality: int = 88) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPEG", quality)
    return bytes(data)
