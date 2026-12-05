"""Tramo › Linha do tempo: the model's changes over simulated time, and the progress of a run.

One row per object whose schedule changes (``core.timeline``), with its XY symbol on the left
and the same symbol at each change, a bar for the ramp the engine follows between two rows of
the schedule. Hovering a symbol shows at once (no tooltip delay) the object's whole schedule,
the rows of the hovered change marked. Symbols closer than their size merge into one with a
count; the wheel zooms the time axis around the pointer, a drag pans it, a double click fits.

While the case runs, the time the engine has reached (``Tempo=`` on its standard output) fills
the rows up to a line; after the run the line stays where it stopped, with the outcome (read from
the run's ``stdout.log`` when its output is no longer in memory).
"""

from __future__ import annotations

import html
import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from ..live import Retranslatable, Themed
from ...core import results as results_mod
from ...core import timeline as tl
from ...core.i18n import tr
from ...core.schema import detect_language
from .. import icons
from ..components.icon_label import IconLabel
from ..overview.xy_view import _renderer  # the XY's symbol cache: the same drawings
from ..theme import tokens
from ..widgets import LazyRefresh, Panel, icon_button

LABEL_W = 132
AXIS_H = 24
ROW_H = 30
ICON = 22
PAD = 10
MAX_TIP_ROWS = 24
THROTTLE_MS = 250
STDOUT_LOG = "stdout.log"  # written by the job service in the output folder

def _num(v) -> str:
    if isinstance(v, bool) or v is None:
        return "—" if v is None else str(v).lower()
    if isinstance(v, float):
        return f"{v:.6g}"
    return html.escape(str(v))


def _seconds(t: float) -> str:
    clock = tl.format_clock(t)
    return f"{t:g} s" + (f" ({clock})" if clock and t >= 60 else "")


def nice_step(span: float, target: int) -> float:
    """A round tick step (1, 2 or 5 × 10ⁿ) giving about ``target`` ticks over ``span``."""
    if span <= 0 or target < 1:
        return 1.0
    raw = span / target
    base = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * base:
            return m * base
    return 10 * base


@dataclass
class Marker:
    """One drawn symbol: a change, or several close together in the same row."""

    row: int
    x: float
    changes: list[tl.Change]


@dataclass
class RunMark:
    time: float | None  # simulated time reached; None while nothing was printed yet
    state: str  # a job state


def track_tooltip(track: tl.Track, hovered: list[tl.Change] | None = None) -> str:
    """The object's schedule as rich text; the rows of ``hovered`` marked and the changed cells bold."""
    t = tokens()
    title = f"<b>{html.escape(track.label)}</b>"
    if track.event:
        rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{_num(v)}</td></tr>" for k, v in track.details)
        return (f"<qt>{title}<br>{html.escape(tr('timeline.tip.event', time=_seconds(track.times[0])))}"
                f"{'<table cellspacing=0 cellpadding=2>' + rows + '</table>' if rows else ''}</qt>")
    marked = {i for c in hovered or () for i in (c.index - 1, c.index) if i >= 0}  # from and to
    lines = []
    for c in hovered or ():
        what = ", ".join(f"{html.escape(f)}: {_num(a)} → {_num(b)}" for f, a, b in c.fields)
        when = (tr("timeline.tip.ramp", start=_seconds(c.start), end=_seconds(c.end)) if c.ramp
                else tr("timeline.tip.step", time=_seconds(c.end)))
        lines.append(f"{html.escape(when)}: {what}")
    changed = {(c.index, f) for c in track.changes for f, _a, _b in c.fields}
    n = len(track.times)
    keep = set(range(n))
    if n > MAX_TIP_ROWS:  # the rows around the hovered changes, then the first ones
        keep = {j for i in marked for j in (i - 2, i - 1, i, i + 1) if 0 <= j < n}
        for j in range(n):
            if len(keep) >= MAX_TIP_ROWS:
                break
            keep.add(j)
    head = "".join(f"<th align=right>{html.escape(c)}</th>" for c in (tr("timeline.tip.time"),) + track.columns)
    body = []
    previous = -1
    for i in sorted(keep):
        if i != previous + 1:
            body.append(f"<tr><td colspan={len(track.columns) + 1}>…</td></tr>")
        previous = i
        style = f" style='background:{t.selection}'" if i in marked else ""
        cells = [f"<td align=right>{track.times[i]:g}</td>"]
        for j, col in enumerate(track.columns):
            v = _num(track.rows[i][j])
            cells.append(f"<td align=right>{f'<b>{v}</b>' if (i, col) in changed else v}</td>")
        body.append(f"<tr{style}>{''.join(cells)}</tr>")
    if previous != n - 1:
        body.append(f"<tr><td colspan={len(track.columns) + 1}>…</td></tr>")
    summary = tr("timeline.tip.count", count=len(track.changes))
    return (f"<qt>{title} · {html.escape(summary)}{'<br>' + '<br>'.join(lines) if lines else ''}"
            f"<table cellspacing=0 cellpadding=2><tr>{head}</tr>{''.join(body)}</table></qt>")


class TimelineCanvas(QWidget):
    """The rows, the time axis, the symbols and the run line; zoom and pan on the time axis."""

    activated = Signal(str)  # pointer of the object whose symbol or row was clicked

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.timeline = tl.Timeline(None)
        self.run: RunMark | None = None
        self.view = (0.0, 1.0)  # visible time window
        self.markers: list[Marker] = []
        self.hover: tuple[int, int] | None = None  # (row, marker index) under the pointer; (row, -1): the label
        self._drag: tuple[float, tuple[float, float]] | None = None
        self._moved = False
        self.setAccessibleName(tr("timeline.title"))

    # ---- data

    def set_timeline(self, timeline: tl.Timeline) -> None:
        refit = self.timeline.span != timeline.span or not self.timeline.tracks
        self.timeline = timeline
        if refit:
            self.fit()
        self.updateGeometry()
        self._layout()

    def set_run(self, run: RunMark | None) -> None:
        if run != self.run:
            self.run = run
            self.update()

    def full_span(self) -> float:
        span = self.timeline.span
        if self.run is not None and self.run.time is not None:
            span = max(span, self.run.time)
        return span if span > 0 else 1.0

    def fit(self) -> None:
        span = self.full_span()
        margin = span * 0.02
        self.view = (-margin, span + margin)
        self._layout()

    def zoom(self, factor: float, at_x: float | None = None) -> None:
        a, b = self.view
        pivot = self.t_at(at_x) if at_x is not None else (a + b) / 2
        width = max((b - a) * factor, 1e-3)
        limit = self.full_span() * 1.5
        width = min(width, limit)
        ratio = (pivot - a) / (b - a) if b > a else 0.5
        self.view = (pivot - ratio * width, pivot + (1 - ratio) * width)
        self._layout()

    def pan(self, dt: float) -> None:
        a, b = self.view
        self.view = (a + dt, b + dt)
        self._layout()

    # ---- geometry

    def plot_rect(self) -> QRectF:
        return QRectF(LABEL_W, AXIS_H, max(1.0, self.width() - LABEL_W - PAD), ROW_H * len(self.timeline.tracks))

    def x_at(self, t: float) -> float:
        r = self.plot_rect()
        a, b = self.view
        return r.left() + (t - a) / (b - a) * r.width() if b > a else r.left()

    def t_at(self, x: float) -> float:
        r = self.plot_rect()
        a, b = self.view
        return a + (x - r.left()) / r.width() * (b - a)

    def row_y(self, row: int) -> float:
        return AXIS_H + row * ROW_H + ROW_H / 2

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(600, AXIS_H + ROW_H * max(1, len(self.timeline.tracks)) + 8)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(LABEL_W + 120, AXIS_H + ROW_H * max(1, len(self.timeline.tracks)) + 8)

    def _layout(self) -> None:
        """Symbols in screen space: changes closer than a symbol merge into one."""
        self.markers = []
        left, right = self.plot_rect().left(), self.plot_rect().right()
        for row, track in enumerate(self.timeline.tracks):
            current: Marker | None = None
            for change in sorted(track.changes, key=lambda c: c.start):
                x = self.x_at(change.start)
                if x < left - ICON or x > right + ICON:
                    current = None
                    continue
                if current is not None and x - current.x < ICON + 2:
                    current.changes.append(change)
                    continue
                current = Marker(row, x, [change])
                self.markers.append(current)
        if self.hover is not None and (self.hover[0] >= len(self.timeline.tracks)
                                       or self.hover[1] >= len(self.markers)):
            self.hover = None
        self.update()

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(e)
        self._layout()

    def hit(self, pos: QPointF) -> tuple[int, int] | None:
        row = int((pos.y() - AXIS_H) // ROW_H)
        if pos.y() < AXIS_H or not 0 <= row < len(self.timeline.tracks):
            return None
        if pos.x() < LABEL_W:
            return (row, -1)
        for i, m in enumerate(self.markers):
            if m.row == row and abs(pos.x() - m.x) <= ICON / 2 + 2:
                return (row, i)
        return None

    # ---- painting

    def paintEvent(self, _e) -> None:  # noqa: N802 - Qt API
        t = tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.plot_rect()
        p.fillRect(self.rect(), QColor(t.surface))
        tracks = self.timeline.tracks
        fm = QFontMetrics(self.font())
        # rows
        for row, track in enumerate(tracks):
            y0 = AXIS_H + row * ROW_H
            if row % 2:
                p.fillRect(QRectF(0, y0, self.width(), ROW_H), QColor(t.sunken))
            hovered = self.hover is not None and self.hover[0] == row
            draw_symbol(p, track, QRectF(6, y0 + (ROW_H - 18) / 2, 18, 18))
            p.setPen(QColor(t.text if hovered else t.muted))
            label = fm.elidedText(track.label, Qt.TextElideMode.ElideRight, LABEL_W - 34)
            p.drawText(QRectF(30, y0, LABEL_W - 34, ROW_H), Qt.AlignmentFlag.AlignVCenter, label)
        p.setPen(QPen(QColor(t.separator), 1))
        p.drawLine(QPointF(LABEL_W - 0.5, 0), QPointF(LABEL_W - 0.5, rect.bottom()))
        p.save()
        p.setClipRect(QRectF(LABEL_W, 0, rect.width() + PAD, self.height()))
        draw_axis(self, p, rect)
        draw_run(self, p, rect)
        # ramps, then the symbols over them
        for row, track in enumerate(tracks):
            y = self.row_y(row)
            for c in track.changes:
                if c.ramp:
                    x0, x1 = self.x_at(c.start), self.x_at(c.end)
                    p.fillRect(QRectF(x0, y - 2, max(1.0, x1 - x0), 4), QColor(t.accent))
        for i, m in enumerate(self.markers):
            draw_marker(self, p, m, self.hover == (m.row, i))
        p.restore()
        p.end()

    # ---- interaction

    def tooltip_at(self, pos: QPointF) -> str:
        h = self.hit(pos)
        if h is None:
            return ""
        row, i = h
        track = self.timeline.tracks[row]
        return track_tooltip(track, self.markers[i].changes if i >= 0 else None)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt API
        pos = e.position()
        if self._drag is not None:
            x0, (a, b) = self._drag
            if abs(pos.x() - x0) > 3:
                self._moved = True
            r = self.plot_rect()
            dt = (pos.x() - x0) / r.width() * (b - a)
            self.view = (a - dt, b - dt)
            self._layout()
            return
        h = self.hit(pos)
        if h != self.hover:
            self.hover = h
            self.update()
        text = self.tooltip_at(pos)
        if text:  # at once, not after the usual tooltip delay
            QToolTip.showText(e.globalPosition().toPoint(), text, self)
        else:
            QToolTip.hideText()
        self.setCursor(Qt.CursorShape.PointingHandCursor if h is not None else Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, e) -> None:  # noqa: N802 - Qt API
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())):  # the tooltip opened under the pointer
            return super().leaveEvent(e)
        self.hover = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt API
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = (e.position().x(), self.view)
            self._moved = False
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt API
        drag, self._drag = self._drag, None
        if e.button() == Qt.MouseButton.LeftButton and drag is not None and not self._moved:
            h = self.hit(e.position())
            if h is not None:
                self.activated.emit(self.timeline.tracks[h[0]].pointer)
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802 - Qt API
        if self.hit(e.position()) is None:
            self.fit()
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802 - Qt API
        steps = e.angleDelta().y() / 120 or e.angleDelta().x() / 120
        if not steps:
            return super().wheelEvent(e)
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            a, b = self.view
            self.pan(-steps * (b - a) * 0.1)
        else:
            self.zoom(0.8 ** steps, e.position().x())
        e.accept()

    def keyPressEvent(self, e) -> None:  # noqa: N802 - Qt API
        a, b = self.view
        key = e.key()
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(0.8)
        elif key == Qt.Key.Key_Minus:
            self.zoom(1.25)
        elif key == Qt.Key.Key_0:
            self.fit()
        elif key == Qt.Key.Key_Left:
            self.pan(-(b - a) * 0.1)
        elif key == Qt.Key.Key_Right:
            self.pan((b - a) * 0.1)
        else:
            super().keyPressEvent(e)


def draw_axis(canvas: TimelineCanvas, p: QPainter, rect: QRectF) -> None:
    """Ticks and their times, the grid, and the final time dashed."""
    t = tokens()
    a, b = canvas.view
    step = nice_step(b - a, max(2, int(rect.width() // 90)))
    first = math.ceil(a / step) * step
    grid = QPen(QColor(t.grid), 1)
    n = 0
    tick = first
    while tick <= b and n < 200:
        x = canvas.x_at(tick)
        p.setPen(grid)
        p.drawLine(QPointF(x, AXIS_H - 4), QPointF(x, rect.bottom()))
        p.setPen(QColor(t.muted))
        text = f"{tick:g}"
        p.drawText(QRectF(x - 60, 0, 120, AXIS_H - 6), Qt.AlignmentFlag.AlignCenter, text)
        n += 1
        tick = first + n * step
    p.setPen(QPen(QColor(t.separator), 1))
    p.drawLine(QPointF(rect.left(), AXIS_H - 0.5), QPointF(rect.right() + PAD, AXIS_H - 0.5))
    final = canvas.timeline.final_time
    if final is not None:  # the end of the simulation, dashed
        pen = QPen(QColor(t.muted), 1, Qt.PenStyle.DashLine)
        p.setPen(pen)
        x = canvas.x_at(final)
        p.drawLine(QPointF(x, AXIS_H), QPointF(x, rect.bottom()))


def draw_run(canvas: TimelineCanvas, p: QPainter, rect: QRectF) -> None:
    """The rows filled up to the time the run reached, a line and a flag there."""
    run = canvas.run
    if run is None:
        return
    t = tokens()
    color = QColor(t.error if run.state == "failed" else t.success if run.state == "completed" else t.accent)
    reached = run.time if run.time is not None else 0.0
    x0, x = canvas.x_at(0.0), canvas.x_at(reached)
    fill = QColor(color)
    fill.setAlpha(36)
    p.fillRect(QRectF(x0, AXIS_H, max(0.0, x - x0), rect.height()), fill)
    p.setPen(QPen(color, 2))
    p.drawLine(QPointF(x, AXIS_H - 6), QPointF(x, rect.bottom()))
    path = QPainterPath()  # a small flag on the axis
    path.moveTo(x - 5, 0)
    path.lineTo(x + 5, 0)
    path.lineTo(x, 6)
    path.closeSubpath()
    p.fillPath(path, color)


def draw_symbol(p: QPainter, track: tl.Track, box: QRectF) -> None:
    """The object's XY symbol; the time step gets the Árvore's clock, anything else a ring."""
    renderer = _renderer(track.icon)
    if renderer is not None:
        renderer.render(p, box)
        return
    ico = icons.icon("tempo") if track.key == tl.TIME_KEY else None
    if ico is not None and not ico.isNull():
        ico.paint(p, box.toRect())
        return
    t = tokens()
    p.setPen(QPen(QColor(t.accent), 2))
    p.setBrush(QColor(t.surface))
    p.drawEllipse(box.adjusted(4, 4, -4, -4))


def draw_marker(canvas: TimelineCanvas, p: QPainter, m: Marker, hovered: bool) -> None:
    """A symbol on its row, framed; a count when several changes merged into it."""
    t = tokens()
    y = canvas.row_y(m.row)
    box = QRectF(m.x - ICON / 2, y - ICON / 2, ICON, ICON)
    p.setPen(QPen(QColor(t.accent if hovered else t.border_strong), 2 if hovered else 1))
    p.setBrush(QColor(t.raised))
    p.drawRoundedRect(box.adjusted(-1, -1, 1, 1), 5, 5)
    draw_symbol(p, canvas.timeline.tracks[m.row], box.adjusted(2, 2, -2, -2))
    if len(m.changes) > 1:  # merged symbols: how many
        badge = QRectF(box.right() - 7, box.top() - 6, 14, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.accent))
        p.drawRoundedRect(badge, 6, 6)
        p.setPen(QColor(t.accent_text))
        f = QFont(canvas.font())
        f.setPointSizeF(max(6.0, f.pointSizeF() * 0.7))
        p.setFont(f)
        p.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(len(m.changes)))
        p.setFont(canvas.font())


class TimelinePanel(Retranslatable, Themed, LazyRefresh, Panel):
    """The timeline pane: a summary line, the canvas, and the run of the current case."""

    def __init__(self, controller, runs=None, parent: QWidget | None = None):
        super().__init__(tr("timeline.title"), parent)
        self.controller = controller
        self.runs = runs
        self.canvas = TimelineCanvas()
        self.canvas.activated.connect(lambda ptr: self.controller.select(ptr, reveal=True))
        self.summary = IconLabel(objectName="muted", wrap=True)
        self.progress = IconLabel(objectName="muted")
        self.fit_btn = icon_button("fit", tr("timeline.fit"))
        self.fit_btn.clicked.connect(self.canvas.fit)
        bar = QWidget()
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(8, 4, 8, 0)
        bl.addWidget(self.summary, 1)
        bl.addWidget(self.progress)
        bl.addWidget(self.fit_btn, 0, Qt.AlignmentFlag.AlignTop)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(8, 0, 8, 8)
        lay.addWidget(bar)
        lay.addWidget(self.canvas, 1)
        self.body_layout.addWidget(content)
        self._job_id: str | None = None
        self._run_timer = QTimer(self, singleShot=True, interval=THROTTLE_MS)
        self._run_timer.timeout.connect(self.update_run)
        controller.changed.connect(self.request_refresh)
        if runs is not None:
            runs.jobsChanged.connect(self.update_run)
            runs.statusChanged.connect(self.update_run)
            runs.svc.jobOutput.connect(self._output)

    def retranslate(self) -> None:
        self.set_title(tr("timeline.title"))
        self.fit_btn.setToolTip(tr("timeline.fit"))
        self.fit_btn.setAccessibleName(tr("timeline.fit"))
        self.canvas.setAccessibleName(tr("timeline.title"))
        self.request_refresh()

    def apply_theme(self) -> None:
        self.canvas.update()

    def refresh(self) -> None:
        c = self.controller
        value = c.value if c.has_document and c.doc.visual_ok else None
        if isinstance(value, dict) and detect_language(value) == "en":
            self.canvas.set_timeline(tl.Timeline(None))
            self.summary.set_message("info", tr("timeline.englishKeys"))
        else:
            timeline = tl.build(value)
            self.canvas.set_timeline(timeline)
            if not timeline.tracks:
                self.summary.set_message("info", tr("timeline.empty"))
            else:
                final = timeline.final_time
                self.summary.setText(tr("timeline.summary", changes=timeline.change_count,
                                        objects=len(timeline.tracks),
                                        final=_seconds(final) if final is not None else "—"))
        self.canvas.setVisible(bool(self.canvas.timeline.tracks) or self.canvas.run is not None)
        self.update_run()

    # ---- run of the current case

    def _output(self, job_id: str, channel: str, _text: str) -> None:
        if channel == "stdout" and job_id == self._job_id and not self._run_timer.isActive():
            self._run_timer.start()

    def update_run(self) -> None:
        job = self.runs.current_job() if self.runs is not None else None
        if job is None:
            self._job_id = None
            self._show_run(None)
            return
        self._job_id = job.id
        tail = self.runs.jobs.tail(job.id, "stdout")
        # not in memory (a run of an earlier session): the end of its stdout.log
        reached = tl.last_time(tail) if tail else tl.last_time_in_file(Path(job.output) / STDOUT_LOG)
        if not results_mod.is_active(job.state) and reached is None:
            self._show_run(None)
            return
        self._show_run(RunMark(reached, job.state))

    def _show_run(self, run: RunMark | None) -> None:
        self.canvas.set_run(run)
        if run is None:
            self.progress.setText("")
            self.progress.setToolTip("")
            return
        final = self.canvas.timeline.final_time
        share = tl.fraction(run.time, final)
        at = _seconds(run.time) if run.time is not None else "—"
        percent = f" · {share * 100:.0f}%" if share is not None else ""
        kind = {"failed": "error", "completed": "success", "cancelled": "warning"}.get(run.state, "info")
        key = "timeline.run." + (run.state if run.state in results_mod.TERMINAL else "active")
        if run.time is None and run.state not in results_mod.TERMINAL:
            text = tr("timeline.run.waiting")
        else:
            text = tr(key, time=at) + percent
        self.progress.set_message(kind, text)
        self.progress.setToolTip(text)
        self.canvas.setVisible(True)
