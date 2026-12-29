"""Small set of line-art SVG icons rendered to QIcon, used in place of emoji glyphs on
buttons/tabs. Each icon is a flat stroke-only shape (viewBox 24x24) so it reads cleanly at
small sizes and stays legible in the app's dark theme."""
from __future__ import annotations

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

TEXT = "#F1F1F7"
ACCENT = "#B49AFF"
MUTED = "#9494AC"

_SVG_WRAP = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
             'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
             'stroke-linejoin="round">{body}</svg>')

_SHAPES: dict[str, str] = {
    "home": '<path d="M4 11.5 12 4l8 7.5"/><path d="M6 10v9h12v-9"/><path d="M10 19v-5h4v5"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 3v2.2M12 18.8V21M21 12h-2.2'
                'M5.2 12H3M18.4 5.6l-1.6 1.6M7.2 16.8l-1.6 1.6M18.4 18.4l-1.6-1.6'
                'M7.2 7.2 5.6 5.6"/>',
    "book": '<path d="M4 5.5c2-1 5-1 8 .5 3-1.5 6-1.5 8-.5v13c-2-1-5-1-8 .5-3-1.5-6-1.5-8-.5z"/>'
            '<path d="M12 6v13"/>',
    "map-pin": '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21Z"/>'
               '<circle cx="12" cy="9.5" r="2.2"/>',
    "pickaxe": '<path d="M4 7c4-3 12-3 16 0-3 2-5 5-7 10-1-4-3-7-5-10"/>'
               '<path d="M9.5 13 4 20M14.5 13 20 20"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v6h8V4"/><path d="M8 20v-6h8v6"/>',
    "lock-closed": '<rect x="5.5" y="11" width="13" height="9" rx="1.6"/>'
                   '<path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "lock-open": '<rect x="5.5" y="11" width="13" height="9" rx="1.6"/>'
                 '<path d="M8 11V8a4 4 0 0 1 7.6-1.8"/>',
    "refresh": '<path d="M4 12a8 8 0 0 1 13.7-5.7L20 8"/><path d="M20 4v4h-4"/>'
               '<path d="M20 12a8 8 0 0 1-13.7 5.7L4 16"/><path d="M4 20v-4h4"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/>'
             '<circle cx="17" cy="8.5" r="2.3"/><path d="M15.5 14.3c2.6.4 4.5 2.7 4.5 5.7"/>',
    "x-circle": '<circle cx="12" cy="12" r="8.5"/><path d="M9.3 9.3l5.4 5.4M14.7 9.3l-5.4 5.4"/>',
    "clipboard": '<rect x="6" y="5" width="12" height="16" rx="1.6"/><path d="M9 5V3.6h6V5"/>'
                 '<path d="M9 11h6M9 15h6"/>',
    "door-exit": '<path d="M13 4H6v16h7"/><path d="M11 12h9"/><path d="M17 8.5 20.5 12 17 15.5"/>',
    "swap": '<path d="M4 8h13"/><path d="M14 4l3 4-3 4"/><path d="M20 16H7"/><path d="M10 12l-3 4 3 4"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r=".6" fill="{color}"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "play": '<path d="M7 4.5v15l13-7.5z"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M19.5 19.5 15 15"/>',
    "star-outline": '<path d="M12 3.5l2.6 5.5 6 .7-4.4 4.1 1.2 6-5.4-3-5.4 3 1.2-6-4.4-4.1 6-.7z"/>',
    "star-filled": '<path d="M12 3.5l2.6 5.5 6 .7-4.4 4.1 1.2 6-5.4-3-5.4 3 1.2-6-4.4-4.1 6-.7z" fill="{color}"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "compass": '<circle cx="12" cy="12" r="8.5"/><path d="M15 9l-2 6-6 2 2-6z"/>',
    "quest": '<rect x="4" y="3" width="16" height="18" rx="2.4"/>'
             '<path d="M12 8.2a2.1 2.1 0 1 1 2.6 2.1c-1.1.3-1.6.9-1.6 1.9v.4" />'
             '<circle cx="12" cy="16.6" r=".65" fill="{color}"/>',
    "skull": '<path d="M12 3.5c-4 0-6.5 2.9-6.5 6.6 0 2.2.9 3.7 2 4.8v2.1c0 .7.5 1.2 1.2 1.2h.8v1.7h1.5v-1.7h2v1.7h1.5v-1.7h.8c.7 0 1.2-.5 1.2-1.2v-2.1c1.1-1.1 2-2.6 2-4.8 0-3.7-2.5-6.6-6.5-6.6Z"/>'
             '<circle cx="9.3" cy="11" r="1.3" fill="{color}"/><circle cx="14.7" cy="11" r="1.3" fill="{color}"/>'
             '<path d="M11.3 13.4h1.4l-.7 1.6z"/>',
}

_cache: dict[tuple[str, str, int], QIcon] = {}


def svg_icon(name: str, color: str = TEXT, size: int = 18) -> QIcon:
    key = (name, color, size)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    body = _SHAPES[name].replace("{color}", color)
    svg = _SVG_WRAP.format(color=color, body=body)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    icon = QIcon(pixmap)
    _cache[key] = icon
    return icon
