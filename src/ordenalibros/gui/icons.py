"""Line icons drawn on a 24 px grid, recoloured on demand."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ICONS = {
    "books": '<path d="M4 4.5h4v15H4zM8 7h4v12.5H8zM13 7.6l3.9-1 3.3 12.2-3.9 1z"/><path d="M4 8h4M8 16h4"/>',
    "bookmark": '<path d="M7 4h10v16l-5-4-5 4z"/>',
    "person-off": '<circle cx="11" cy="8" r="3.5"/><path d="M4.5 19.5c.6-3.6 3-5.5 6.5-5.5 1 0 2 .2 2.8.5"/>'
                  '<path d="M15.5 16l4 4M19.5 16l-4 4"/>',
    "copies": '<rect x="8" y="8" width="11.5" height="12" rx="1.5"/>'
              '<path d="M16 8V5.5A1.5 1.5 0 0 0 14.5 4H6A1.5 1.5 0 0 0 4.5 5.5V15A1.5 1.5 0 0 0 6 16.5h2"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>',
    "grid": '<rect x="4.5" y="4" width="6" height="7" rx="1"/><rect x="13.5" y="4" width="6" height="7" rx="1"/>'
            '<path d="M4 14.5h16M4.5 20h16" opacity="0"/><rect x="4.5" y="13.5" width="6" height="7" rx="1"/>'
            '<rect x="13.5" y="13.5" width="6" height="7" rx="1"/>',
    "table": '<path d="M4 6.5h16M4 12h16M4 17.5h16"/>',
    "undo": '<path d="M8 5L4 9l4 4"/><path d="M4.5 9H14a5 5 0 0 1 0 10h-4"/>',
    "redo": '<path d="M16 5l4 4-4 4"/><path d="M19.5 9H10a5 5 0 0 0 0 10h4"/>',
    "refresh": '<path d="M19.5 11a7.6 7.6 0 0 0-14-3.2M4.5 13a7.6 7.6 0 0 0 14 3.2"/>'
               '<path d="M5.2 3.8v4.4h4.4M18.8 20.2v-4.4h-4.4"/>',
    "star": '<path d="M12 4l2.5 5.1 5.6.8-4 4 .9 5.6-5-2.7-5 2.7.9-5.6-4-4 5.6-.8z"/>',
    "star-full": '<path fill="currentColor" d="M12 4l2.5 5.1 5.6.8-4 4 .9 5.6-5-2.7-5 2.7.9-5.6-4-4 5.6-.8z"/>',
    "export": '<path d="M12 15V4M8 8l4-4 4 4"/><path d="M5 13v5.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V13"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "folder": '<path d="M3.5 18V6.5A1.5 1.5 0 0 1 5 5h4.5l2 2.5H19A1.5 1.5 0 0 1 20.5 9v9a1.5 1.5 0 0 1-1.5 '
              '1.5H5A1.5 1.5 0 0 1 3.5 18z"/>',
    "file": '<path d="M7 3.5h6.5L18 8v12.5H7z"/><path d="M13 4v4.5h4.5"/>',
    "open": '<path d="M13.5 4.5h6v6M19.5 4.5l-9 9"/><path d="M17 14v5.5H4.5V7H10"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "down": '<path d="M6.5 9.5l5.5 5.5 5.5-5.5"/>',
    "right": '<path d="M9.5 6.5l5.5 5.5-5.5 5.5"/>',
    "left": '<path d="M14.5 6.5L9 12l5.5 5.5"/>',
    "up": '<path d="M6.5 14.5L12 9l5.5 5.5"/>',
    "globe": '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c5 5 5 11 0 16M12 4c-5 5-5 11 0 16"/>',
    "alert": '<path d="M12 4.5L20.5 19h-17z"/><path d="M12 10v4.5M12 16.6v.1"/>',
    "pause": '<path d="M9 6v12M15 6v12"/>',
    "play": '<path d="M8 5.5l10 6.5-10 6.5z"/>',
    "sidebar": '<rect x="4" y="5" width="16" height="14" rx="1.5"/><path d="M9.5 5v14"/>',
    "panel": '<rect x="4" y="5" width="16" height="14" rx="1.5"/><path d="M14.5 5v14"/>',
    "chart": '<path d="M5 20v-7M10 20V5M15 20v-9M20 20V9"/>',
    "skip": '<circle cx="12" cy="12" r="8"/><path d="M6.5 6.5l11 11"/>',
    "more": '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="2.6"/>',
    "disk": '<rect x="4" y="13.5" width="16" height="6" rx="1.5"/><path d="M4.4 14l2.4-8.4A1.5 1.5 0 0 1 8.2 4.5h7.6'
            'a1.5 1.5 0 0 1 1.4 1.1l2.4 8.4M16 16.5h.01"/>',
    "shield": '<path d="M12 3.5l7 2.5v5.5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2.2 2.2L15.2 10"/>',
}


@lru_cache(maxsize=512)
def _render(name: str, rgba: int, size: int, dpr: float) -> QPixmap:
    c = QColor.fromRgba(rgba)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c.name()}" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        f'{_ICONS[name].replace("currentColor", c.name())}</svg>'
    )
    pix = QPixmap(round(size * dpr), round(size * dpr))
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setOpacity(c.alphaF())
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(pix.rect()))
    p.end()
    pix.setDevicePixelRatio(dpr)
    return pix


def pixmap(name: str, color: QColor, size: int = 20, dpr: float = 1.0) -> QPixmap:
    return _render(name, color.rgba(), size, dpr)


def density(p: QPainter) -> float:
    """Device pixels per point where p is painting, right also when a widget is rendered into an image."""
    return max(1.0, round(abs(p.deviceTransform().m11()), 3))


def draw(p: QPainter, name: str, rect, color: QColor) -> None:
    """Paint the icon centred in rect."""
    r = QRectF(rect)
    size = round(min(r.width(), r.height()))
    pix = pixmap(name, color, size, density(p))
    p.drawPixmap(round(r.center().x() - size / 2), round(r.center().y() - size / 2), pix)


def icon(name: str, color: QColor) -> QIcon:
    out = QIcon()
    for dpr in (1.0, 2.0):
        out.addPixmap(pixmap(name, color, 18, dpr))
    return out
