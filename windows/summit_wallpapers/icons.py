"""The app's icons: Summit's mountain, as a tray glyph and as the app icon.

The tray glyph is drawn the way Windows 11 draws its own tray icons: one colour, white on a dark taskbar and
black on a light one; an outline while the gallery is closed, filled while it is open. The app icon (Start
menu, Settings window, notifications, the .exe) is the Summit logo from store/images, shipped beside the app.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
LOGO_CANDIDATES = (HERE / "assets" / "summit-logo.png", HERE.parent.parent / "store" / "images" / "summit-logo.png")
TRAY_SIZES = (16, 20, 24, 32, 40, 48, 64)

# On a 20 x 20 grid, after the Summit logo: the main peak with a notched snowcap, and a second peak behind it.
_PEAK = "M2 16 L8.5 4.5 L15 16 Z"
_BACK = "M11.45 9.72 L13.4 6.4 L18 16 L15 16 Z"
_SNOW_LINE = "M6.35 8.3 L7.4 9.2 L8.5 8.4 L9.6 9.2 L10.65 8.3"
_SNOW_CAP = "M8.5 4.5 L10.34 7.75 L9.6 8.65 L8.5 7.85 L7.4 8.65 L6.66 7.75 Z"
_BODY = "M6.04 8.85 L7.4 9.75 L8.5 8.95 L9.6 9.75 L10.96 8.85 L15 16 L2 16 Z"


def mountain_svg(colour: str, filled: bool) -> str:
    if filled:
        shapes = (f'<path d="{_BACK}" fill="{colour}" fill-opacity="0.5"/>'
                  f'<path d="{_SNOW_CAP}" fill="{colour}"/><path d="{_BODY}" fill="{colour}"/>')
    else:
        stroke = f'fill="none" stroke="{colour}" stroke-linejoin="round" stroke-linecap="round"'
        shapes = (f'<path d="M11.45 9.72 L13.4 6.4 L18 16 L15 16" {stroke} stroke-width="1.3" stroke-opacity="0.6"/>'
                  f'<path d="{_PEAK}" {stroke} stroke-width="1.4"/>'
                  f'<path d="{_SNOW_LINE}" {stroke} stroke-width="1.1"/>')
    # scaled up and centred, so it fills the tray slot the way Windows' own icons do
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
            f'<g transform="translate(10 9.4) scale(1.12) translate(-10 -10)">{shapes}</g></svg>')


def _render(svg: str, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def tray_icon(dark_taskbar: bool, open_: bool = False) -> QIcon:
    colour = "#ffffff" if dark_taskbar else "#1b1b1b"
    icon = QIcon()
    for size in TRAY_SIZES:
        icon.addPixmap(_render(mountain_svg(colour, open_), size))
    return icon


def menu_icon(glyph: str, size: int = 32) -> QPixmap:
    """One of the gallery's glyphs, for the menu of the button on the taskbar: in the logo's teal, dark enough for a
    light menu and light enough for a dark one (3:1 on both)."""
    glyphs = (HERE / "qml" / "Summit" / "Kit" / "glyphs.js").read_text(encoding="utf-8")
    path = re.search(rf'"{glyph}": "(M[^"]+)"', glyphs).group(1)
    return _render('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
                   f'<path fill="#12998a" d="{path}"/></svg>', size)


def logo_path() -> Path | None:
    return next((p for p in LOGO_CANDIDATES if p.exists()), None)


def app_icon() -> QIcon:
    path = logo_path()
    return QIcon(str(path)) if path else tray_icon(True, True)


def write_ico(out: os.PathLike, sizes=(16, 20, 24, 32, 40, 48, 64, 128, 256)) -> None:
    """A Windows .ico of the logo at every size Explorer asks for, each stored as PNG (Windows Vista and later)."""
    logo = QImage(str(logo_path()))
    images = []
    for size in sizes:
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        logo.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buffer, "PNG")
        images.append((size, bytes(buffer.data())))
    offset = 6 + 16 * len(images)
    header = struct.pack("<HHH", 0, 1, len(images))
    entries, blobs = b"", b""
    for size, png in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset + len(blobs))
        blobs += png
    Path(out).write_bytes(header + entries + blobs)
