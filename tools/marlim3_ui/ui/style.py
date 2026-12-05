"""The application's Qt style: Fusion, with checkboxes and radio buttons drawn from the theme.

Fusion draws the indicator edge in a colour close to the panel, so an
unchecked checkbox almost disappears in the dark theme. Here the indicators of
``QCheckBox``, ``QRadioButton`` and the check boxes inside lists, trees and
tables use the theme tokens: the edge is ``control_border`` (3:1 on every
panel), the checked state adds a mark to the accent fill (never colour alone),
and the size follows the interface font size.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QProxyStyle, QStyle

from .theme import indicator_px, tokens

_SIZE_METRICS = (
    QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight,
    QStyle.PM_ExclusiveIndicatorWidth, QStyle.PM_ExclusiveIndicatorHeight,
)
_CHECKS = (QStyle.PE_IndicatorCheckBox, QStyle.PE_IndicatorItemViewItemCheck)


class AppStyle(QProxyStyle):
    def __init__(self) -> None:
        super().__init__("Fusion")

    def pixelMetric(self, metric, option=None, widget=None) -> int:  # noqa: N802 - Qt API
        if metric in _SIZE_METRICS:
            return indicator_px()
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None) -> None:  # noqa: N802 - Qt API
        if element in _CHECKS:
            _draw_indicator(option, painter, round_box=False)
        elif element == QStyle.PE_IndicatorRadioButton:
            _draw_indicator(option, painter, round_box=True)
        else:
            super().drawPrimitive(element, option, painter, widget)


def indicator_colors(state) -> tuple[str, str, str | None]:
    """(fill, edge, mark) for an indicator in ``state``; ``mark`` is None when nothing is drawn inside."""
    t = tokens()
    enabled = bool(state & QStyle.State_Enabled)
    marked = bool(state & (QStyle.State_On | QStyle.State_NoChange))
    if not enabled:
        return (t.border_strong, t.border_strong, t.disabled) if marked else (t.surface, t.border, None)
    if marked:
        return t.accent, t.accent, t.accent_text
    edge = t.accent if state & QStyle.State_MouseOver else t.control_border
    return t.sunken, edge, None


def _draw_indicator(option, painter: QPainter, round_box: bool) -> None:
    fill, edge, mark = indicator_colors(option.state)
    r = option.rect
    side = max(8, min(r.width(), r.height()))
    # Whole-pixel corners: the 1 px edge, inset by half a pixel, then covers exactly one pixel row (crisp).
    box = QRectF(r.x() + (r.width() - side) // 2, r.y() + (r.height() - side) // 2, side, side)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(edge), 1.0))
    painter.setBrush(QColor(fill))
    if round_box:
        painter.drawEllipse(box.adjusted(0.5, 0.5, -0.5, -0.5))
    else:
        radius = side * 0.22
        painter.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    if mark is not None:
        x, y, s = box.x(), box.y(), side
        if round_box:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(mark))
            dot = QRectF(0, 0, s * 0.4, s * 0.4)
            dot.moveCenter(box.center())
            painter.drawEllipse(dot)
        else:
            pen = QPen(QColor(mark), max(1.5, s * 0.13))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            if option.state & QStyle.State_NoChange:  # partly checked: a dash
                path.moveTo(QPointF(x + s * 0.27, y + s * 0.5))
                path.lineTo(QPointF(x + s * 0.73, y + s * 0.5))
            else:
                path.moveTo(QPointF(x + s * 0.24, y + s * 0.52))
                path.lineTo(QPointF(x + s * 0.43, y + s * 0.70))
                path.lineTo(QPointF(x + s * 0.77, y + s * 0.32))
            painter.drawPath(path)
    painter.restore()
