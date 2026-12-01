"""Interface icons (``resources/icons/ui``), recoloured from the theme tokens.

The SVGs are drawn in one ink colour (``#323334``) with white knock-outs.
At load time the ink becomes the token colour and the knock-outs become
the background behind the icon, so one file serves both themes and every
state (normal, active, disabled).
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..resources import ICONS
from .theme import tokens

UI_ICONS = ICONS / "ui"
INK = "#323334"
KNOCKOUT = "#ffffff"
SIZES = (16, 20, 24, 32, 48)


def names() -> list[str]:
    return sorted(p.stem for p in UI_ICONS.glob("*.svg"))


@lru_cache(maxsize=None)
def _source(name: str) -> str:
    return (UI_ICONS / f"{name}.svg").read_text(encoding="utf-8")


@lru_cache(maxsize=512)
def pixmap(name: str, size: int, color: str, knockout: str) -> QPixmap:
    svg = _source(name).replace(INK, color).replace(KNOCKOUT, knockout).replace(KNOCKOUT.upper(), knockout)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


def icon(name: str, color: str | None = None, active: str | None = None, knockout: str | None = None) -> QIcon:
    """A themed icon: ``color`` normally, ``active`` when checked/selected, faint when disabled."""
    t = tokens()
    color = color or t.muted
    active = active or t.text
    knockout = knockout or t.bg
    ico = QIcon()
    for s in SIZES:
        ico.addPixmap(pixmap(name, s, color, knockout), QIcon.Normal, QIcon.Off)
        ico.addPixmap(pixmap(name, s, active, knockout), QIcon.Normal, QIcon.On)
        ico.addPixmap(pixmap(name, s, active, knockout), QIcon.Active, QIcon.Off)
        ico.addPixmap(pixmap(name, s, active, knockout), QIcon.Active, QIcon.On)
        ico.addPixmap(pixmap(name, s, active, knockout), QIcon.Selected, QIcon.Off)
        ico.addPixmap(pixmap(name, s, t.faint, knockout), QIcon.Disabled, QIcon.Off)
    return ico


def icon_size(px: int = 20) -> QSize:
    return QSize(px, px)
