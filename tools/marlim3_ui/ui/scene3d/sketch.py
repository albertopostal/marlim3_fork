"""Draws the 3D scene with QPainter: where there is no OpenGL 3.3, and where the user prefers it.

The camera, the line and what flows in it are the same as in ``renderer``, and so are the calls. Only the looks are
plainer: flat colours in place of light and textures, and the pipe as a strip with the shapes of each pattern on it.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF, QRegion

from ...core import flow_patterns as fp
from ...core import flow_scene as fs
from ..design.flow import FlowColors, SceneColors, flow_colors, scene_colors
from .camera import Camera
from .scenery import CASING, LAYERS, RESERVOIR, RING_SPACING, SUN, VERTEX, Relief, Scenery, rgb

BED = (44, 9)  # cells of the sea bed
MOST = 1400  # samples of the line in a picture
THIN = 2.2  # pixels: a pipe with a smaller radius only shows how much liquid it holds
_NONE = Qt.PenStyle.NoPen
_LIQUID, _GAS, _BUBBLE, _SLUG, _STRATIFIED, _ANNULAR, _MIST, _TRANSITION, _UNKNOWN = range(len(fs.KINDS))
_CHANCE = np.random.default_rng(3).random((61, 40, 4))  # of the small bubbles of each slug unit


def _color(color: Sequence[float] | np.ndarray, alpha: float = 1.0) -> QColor:
    r, g, b = (min(max(float(c), 0.0), 1.0) for c in color)
    return QColor.fromRgbF(r, g, b, alpha)


def _lit(color: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """As the shaders light a surface."""
    d = normal @ (np.array(SUN) / np.linalg.norm(SUN)) * 0.5 + 0.5
    return np.asarray(color * (0.34 + 0.78 * d * d)[..., None])


class _View:
    """From the scene to a picture."""

    def __init__(self, camera: Camera, width: int, height: int):
        self.camera, self.width, self.height = camera, width, height
        self.matrix = camera.matrix(width / height).T
        self.near = 0.03 * camera.distance

    def clip(self, points: np.ndarray) -> np.ndarray:
        return np.column_stack((points, np.ones(len(points)))) @ self.matrix

    def pixels(self, clip: np.ndarray) -> np.ndarray:
        w = clip[:, 3:]
        return np.column_stack(((clip[:, :1] / w + 1) / 2 * self.width, (1 - clip[:, 1:2] / w) / 2 * self.height))

    def outline(self, points: Sequence[Sequence[float]] | np.ndarray) -> QPolygonF:
        """An outline in the scene, without what is behind the eye."""
        clip = self.clip(np.asarray(points, float))
        ahead = clip[:, 3] - self.near
        if (ahead < 0).any():
            kept = []
            for i, (a, da) in enumerate(zip(clip, ahead)):
                b, db = clip[i - 1], ahead[i - 1]
                if (da < 0) != (db < 0):
                    kept.append(a + (b - a) * da / (da - db))
                if da >= 0:
                    kept.append(a)
            if len(kept) < 3:
                return QPolygonF()
            clip = np.array(kept)
        return _polygon(self.pixels(clip))


def _polygon(points: np.ndarray) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points.tolist()])


@dataclass(frozen=True)
class _Tube:
    """The pipe on the picture: for each sample its drawn length, its centre, the way across it (up in a level pipe)
    and its radius, all in pixels, and how level it is."""

    along: np.ndarray
    centre: np.ndarray
    across: np.ndarray
    radius: np.ndarray
    level: np.ndarray
    shown: np.ndarray  # is it in the picture

    @classmethod
    def of(cls, drawing: fs.Drawing, view: _View) -> _Tube:
        points = np.column_stack((drawing.x, drawing.y, drawing.z))
        way = np.gradient(points, axis=0)
        level = np.sqrt(np.clip(1 - (way[:, 1] / np.maximum(np.linalg.norm(way, axis=1), 1e-12)) ** 2, 0, 1))
        clip = view.clip(points)
        ahead = clip[:, 3] > view.near
        clip[~ahead, 3] = view.near
        at = view.pixels(clip)
        radius = np.maximum(drawing.radius / (clip[:, 3] * view.camera.pixel(view.height)), 0.9)
        margin = 4 * radius + 20
        shown = (ahead & (at[:, 0] > -margin) & (at[:, 0] < view.width + margin) & (at[:, 1] > -margin)
                 & (at[:, 1] < view.height + margin))
        inside = np.flatnonzero(shown)
        if not len(inside):
            none = np.empty(0)
            return cls(none, np.empty((0, 2)), np.empty((0, 2)), none, none, np.empty(0, dtype=bool))
        first, last = max(int(inside[0]) - 1, 0), min(int(inside[-1]) + 2, len(at))
        pick = np.unique(np.linspace(first, last - 1, min(last - first, MOST)).astype(int))
        at, radius = at[pick], radius[pick]
        run = np.gradient(at, axis=0) if len(at) > 1 else np.array([[1.0, 0.0]])
        run /= np.maximum(np.linalg.norm(run, axis=1, keepdims=True), 1e-9)
        across = np.column_stack((run[:, 1], -run[:, 0])) * _sides(run[:, 0])[:, None]
        return cls(drawing.along[pick], at, across, radius, level[pick], shown[pick])

    def at(self, along: np.ndarray, v: np.ndarray | float) -> np.ndarray:
        """Pixels at the drawn lengths ``along``, ``v`` radii across."""
        cx, cy, nx, ny, r = (np.interp(along, self.along, a) for a in (
            self.centre[:, 0], self.centre[:, 1], self.across[:, 0], self.across[:, 1], self.radius))
        return np.column_stack((cx + nx * r * v, cy + ny * r * v))

    def band(self, start: float, end: float, low: float | np.ndarray = -1.0, high: float | np.ndarray = 1.0,
             steps: int = 0) -> QPolygonF:
        """The strip from ``start`` to ``end`` between two heights across; the heights can change along it, given at
        ``steps`` places."""
        if steps:
            along = np.linspace(start, end, steps)
        else:
            along = np.concatenate(([start], self.along[(self.along > start) & (self.along < end)], [end]))
        return _polygon(np.concatenate((self.at(along, high), self.at(along[::-1], np.flip(low)))))


def _sides(right: np.ndarray) -> np.ndarray:
    """1 where the line goes to the right of the picture and -1 where it goes to the left, by its direction
    ``right`` (-1 to 1): an upright stretch keeps the side of what comes before it, or after it at the start."""
    sure = np.flatnonzero(np.abs(right) > 0.25)
    if not len(sure):
        return np.ones(len(right))
    last = np.maximum.accumulate(np.where(np.abs(right) > 0.25, np.arange(len(right)), sure[0]))
    return np.sign(right[last])


class Sketch:
    """Same calls as ``renderer.Renderer``."""

    device = "simple drawing"

    def __init__(self) -> None:
        self.flow = flow_colors("")
        self.colors = scene_colors("")
        self.scenery: Scenery | None = None
        self.drawing: fs.Drawing | None = None
        self.stage: fs.Stage | None = None
        self.stations: fs.Stations | None = None
        self.with_scenery = True
        self.version = 0
        #: what stands still, as last drawn: what it was drawn for, what is behind the pipe and what is over it
        self.still: tuple[tuple[object, ...], QImage, QImage | None] | None = None

    def set_colors(self, flow: FlowColors, scene: SceneColors) -> None:
        self.flow, self.colors = flow, scene
        self.version += 1

    def set_scene(self, scenery: Scenery, drawing: fs.Drawing, stage: fs.Stage) -> None:
        self.scenery, self.drawing, self.stage = scenery, drawing, stage
        self.version += 1

    def set_stations(self, found: fs.Stations) -> None:
        self.stations = found

    def set_scenery(self, shown: bool) -> None:
        self.with_scenery = shown
        self.version += 1

    def release(self) -> None:
        self.still = None

    def image(self, camera: Camera, width: int, height: int, shift: float, dot: float = 1.0) -> QImage:
        if self.drawing is None or self.stage is None or self.stations is None or self.scenery is None:
            return QImage()
        view = _View(camera, width, height)
        key = (camera, width, height, self.version)
        if self.still is None or self.still[0] != key:
            self.still = key, *self._stand(view)
        _key, behind, over = self.still
        out = behind.copy()
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tube = _Tube.of(self.drawing, view)
        self._line(p, tube, shift)
        if over is not None:
            p.drawImage(0, 0, over)
            dry = self.drawing.along[self.drawing.y > (self.stage.surface or 0.0)]
            if len(dry) and len(tube.along) > 1:  # the end of the line comes out of the sea
                p.setClipRegion(_region(tube.band(float(dry[0]), float(dry[-1]), -1.2, 1.2)))
                self._line(p, tube, shift)
        p.end()
        return out

    def _stand(self, view: _View) -> tuple[QImage, QImage | None]:
        """What stands still behind the pipe, and what is over it: the sea, when it is seen from above."""
        assert self.drawing is not None and self.stage is not None and self.scenery is not None
        behind = QImage(view.width, view.height, QImage.Format.Format_RGB32)
        p = QPainter(behind)
        _backdrop(p, view, self.colors)
        above = self.stage.surface is not None and view.camera.eye[1] > self.stage.surface
        if not self.with_scenery:
            p.end()
            return behind, None
        radius = float(self.drawing.radius.max())
        _surroundings(p, view, self.stage, self.scenery, radius, self.colors, under=above)
        p.end()
        if self.stage.surface is None:
            return behind, None
        over = QImage(view.width, view.height, QImage.Format.Format_ARGB32_Premultiplied)
        over.fill(Qt.GlobalColor.transparent)
        p = QPainter(over)
        p.setPen(_NONE)
        if above:
            _surface(p, view, self.stage, self.colors)
            _solids(p, view, self.scenery, self.stage.surface, 1.0)
        _ends(p, view, self.stage, self.colors)
        p.end()
        return behind, over

    def _line(self, p: QPainter, tube: _Tube, shift: float) -> None:
        assert self.drawing is not None and self.stage is not None and self.stations is not None
        if len(tube.along) > 1:
            _casing(p, tube, self.drawing, self.stage, self.colors)
            _pipe(p, tube, self.stations, shift, self.flow, self.colors)
            _rings(p, tube, self.drawing, self.colors)


# ---------------------------------------------------------------- what stands still


def _backdrop(p: QPainter, view: _View, colors: SceneColors) -> None:
    sky = QLinearGradient(0, 0, 0, view.height)
    sky.setColorAt(0, QColor(colors.sky_top))
    sky.setColorAt(1, QColor(colors.sky_bottom))
    p.fillRect(0, 0, view.width, view.height, sky)


def _surroundings(p: QPainter, view: _View, stage: fs.Stage, scenery: Scenery, radius: float,
                  colors: SceneColors, under: bool) -> None:
    """The block; ``under``: only what is under the sea (the rest goes over it)."""
    p.setPen(_NONE)
    relief = Relief(stage, radius)
    eye = view.camera.eye
    if stage.surface is not None:
        if not under:
            _solids(p, view, scenery, stage.surface, 1.0)
        low = float(stage.ground_y.min()) - 0.02
        for x0, z0, x1, z1 in ((stage.left, 0, stage.left, stage.back), (stage.right, 0, stage.right, stage.back),
                               (stage.left, stage.back, stage.right, stage.back)):
            if x0 == x1 and (eye[0] < x0) == (x0 == stage.left):
                continue  # an end seen from outside: drawn over the pipe
            _wall(p, view, (x0, z0), (x1, z1), low, stage.surface, colors, 1.0)
        if not under:
            _surface(p, view, stage, colors)
    _bed(p, view, stage, relief, colors)
    _solids(p, view, scenery, stage.surface, -1.0)
    if scenery.ropes.size:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ropes = scenery.ropes.reshape(-1, 6, VERTEX)
        clip = view.clip(ropes[:, (0, 1), :3].reshape(-1, 3))
        ends = view.pixels(clip).reshape(-1, 2, 2)
        p.setPen(QPen(QColor(colors.mooring), max(view.height / 700, 0.9)))
        for (a, b), w in zip(ends, clip[:, 3].reshape(-1, 2)):
            if w.min() > view.near:
                p.drawLine(QPointF(*a), QPointF(*b))
        p.setPen(_NONE)
    _layers(p, view, stage, eye, colors)


def _solids(p: QPainter, view: _View, scenery: Scenery, surface: float | None, side: float) -> None:
    """The rocks, the wellhead and the platform: what is over the ``surface`` (``side`` 1) or under it (-1)."""
    faces = scenery.solid.reshape(-1, 3, VERTEX)
    if surface is not None:
        faces = faces[(faces[:, :, 1].mean(axis=1) - surface) * side > 0]
    clip = view.clip(faces[:, :, :3].reshape(-1, 3)).reshape(-1, 3, 4)
    seen = (clip[..., 3] > view.near).all(axis=1)
    faces, clip = faces[seen], clip[seen]
    corners = view.pixels(clip.reshape(-1, 4)).reshape(-1, 3, 2)
    inside = ((corners.max(axis=1) > 0) & (corners.min(axis=1) < (view.width, view.height))).all(axis=1)
    faces, clip, corners = faces[inside], clip[inside], corners[inside]
    normal = faces[:, 0, 3:6]
    turned = np.sign(np.einsum("ij,ij->i", normal, view.camera.eye - faces[:, 0, :3]))[:, None]
    shades = _lit(faces[:, 0, 6:9], normal * turned)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)  # faces that touch would show a seam
    for i in np.argsort(-clip[..., 3].mean(axis=1)):
        p.setBrush(_color(shades[i]))
        p.drawConvexPolygon(_polygon(corners[i]))


def _wall(p: QPainter, view: _View, start: tuple[float, float], end: tuple[float, float], low: float, high: float,
          colors: SceneColors, alpha: float) -> None:
    """A wall of water from ``start`` to ``end`` (x, z), dark at the bottom."""
    outline = view.outline([(start[0], high, start[1]), (end[0], high, end[1]), (end[0], low, end[1]),
                            (start[0], low, start[1])])
    if outline.isEmpty():
        return
    box = outline.boundingRect()
    water = QLinearGradient(box.topLeft(), box.bottomLeft())
    for at, color in ((0.0, colors.water_top), (0.45, colors.water_middle), (0.95, colors.water_deep)):
        water.setColorAt(at, _color(rgb(color), alpha))
    p.setBrush(QBrush(water))
    p.drawPolygon(outline)


def _bed(p: QPainter, view: _View, stage: fs.Stage, relief: Relief, colors: SceneColors) -> None:
    x = np.linspace(stage.left, stage.right, BED[0] + 1)
    z = stage.back * np.linspace(0, 1, BED[1] + 1) ** 1.4
    gx, gz = np.meshgrid(x, z, indexing="ij")
    gy = relief.height(gx, gz)
    points = np.stack((gx, gy, gz), axis=-1)
    a, b, c, d = points[:-1, :-1], points[1:, :-1], points[1:, 1:], points[:-1, 1:]
    normal = np.cross(b - a, d - a)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    shades = _lit(np.array(rgb(colors.sand)), normal * np.sign(normal[..., 1:2]))
    quads = np.stack((a, b, c, d), axis=2)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for j in range(BED[1] - 1, -1, -1):  # from the back to the front
        for i in range(BED[0]):
            p.setBrush(_color(shades[i, j]))
            p.drawPolygon(view.outline(quads[i, j]))


def _layers(p: QPainter, view: _View, stage: fs.Stage, eye: np.ndarray, colors: SceneColors) -> None:
    """The cut in front of the block, and the end of it that is seen."""
    wide = stage.right - stage.left
    x = np.linspace(stage.left, stage.right, 161)
    bed = np.interp(x, stage.ground_x, stage.ground_y)
    tall = np.maximum(bed - (stage.bottom + 0.06), 1e-3)
    u = (x - stage.left) / wide
    arch = 0.115 * np.exp(-(((u - 0.56) / 0.27) ** 2)) - 0.030

    def fault(depth: float) -> float:  # an inclined line, with the layers on its right lower
        return stage.left + (0.585 - 0.16 * (depth - 0.12) * float(tall.mean()) / wide) * wide

    drop = 0.055
    edges = [np.column_stack((x, bed, np.zeros_like(x)))]
    for k, depth in enumerate(LAYERS):
        y = bed + (arch * min(max((depth - 0.04) / 0.26, 0.0), 1.0) + 0.010 * np.sin(u * (17 + 5 * (k % 3)) + 2.1 * k)
                   - depth) * tall
        lower = y - drop * tall * (depth > 0.1)
        left, right = x < fault(depth), x > fault(depth + drop)
        edge = np.concatenate((np.column_stack((x, y))[left], np.column_stack((x, lower))[right]))
        edges.append(np.column_stack((edge[:, 0], np.maximum(edge[:, 1], stage.bottom), np.zeros(len(edge)))))
    edges.append(np.column_stack((x, np.full_like(x, stage.bottom), np.zeros_like(x))))
    ends = [(stage.left, 0)] if eye[0] < stage.left else [(stage.right, -1)] if eye[0] > stage.right else []
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for k, color in enumerate(colors.strata):
        shade = np.array(rgb(color))
        above, below = edges[k], edges[k + 1]
        shapes = [(np.concatenate((above, below[::-1])), 0.95)]
        shapes += [(np.array([above[i], (ex, above[i][1], stage.back), (ex, below[i][1], stage.back), below[i]]), 0.78)
                   for ex, i in ends]
        for face, light in shapes:
            outline = view.outline(face)
            p.setBrush(_color(shade * light))
            p.drawPolygon(outline)
            if k == RESERVOIR:
                p.setBrush(QBrush(QColor(colors.grain), Qt.BrushStyle.Dense5Pattern))
                p.drawPolygon(outline)
    trace = view.outline([(fault(d), float(np.interp(fault(d), x, bed - d * tall)), 0) for d in (0.12, 0.6, 1.0)])
    p.setPen(QPen(QColor(colors.grain), 1.2, Qt.PenStyle.DashLine))
    p.drawPolyline(trace)
    p.setPen(_NONE)


def _surface(p: QPainter, view: _View, stage: fs.Stage, colors: SceneColors) -> None:
    """The sea from below, or from above: what is under it shows through."""
    assert stage.surface is not None
    under = view.camera.eye[1] < stage.surface
    p.setBrush(_color(rgb(colors.wave_dark if under else colors.water_top), 1.0 if under else 0.55))
    p.drawPolygon(view.outline([(stage.left, stage.surface, 0), (stage.right, stage.surface, 0),
                                (stage.right, stage.surface, stage.back), (stage.left, stage.surface, stage.back)]))


def _ends(p: QPainter, view: _View, stage: fs.Stage, colors: SceneColors) -> None:
    """The end of the sea that is seen from outside."""
    assert stage.surface is not None
    low = float(stage.ground_y.min()) - 0.02
    x = view.camera.eye[0]
    for at, outside in ((stage.left, x < stage.left), (stage.right, x > stage.right)):
        if outside:
            _wall(p, view, (at, 0), (at, stage.back), low, stage.surface, colors, 0.22)


# ---------------------------------------------------------------- the pipe


def _casing(p: QPainter, tube: _Tube, drawing: fs.Drawing, stage: fs.Stage, colors: SceneColors) -> None:
    layout = drawing.layout
    if layout.well is None:
        return
    well = drawing.between(layout.well)
    head = drawing.at(layout.well[0] if layout.top_first else layout.well[1])
    well &= drawing.y <= float(np.interp(head[0], stage.ground_x, stage.ground_y))
    if well.sum() < 2:
        return
    ends = np.clip(drawing.along[well][[0, -1]], tube.along[0], tube.along[-1])
    p.setPen(_NONE)
    middle = (tube.along >= ends[0]) & (tube.along <= ends[1])
    left = bool(middle.any() and tube.across[middle, 0].mean() < 0)  # the way across goes to the left
    for low, high, color in ((0.0, CASING, colors.casing_dark if left else colors.casing_light),
                             (-CASING, 0.0, colors.casing_light if left else colors.casing_dark)):
        p.setBrush(QColor(color))
        p.drawPolygon(tube.band(float(ends[0]), float(ends[1]), low, high))


def _stretches(kind: np.ndarray, along: np.ndarray) -> Iterator[tuple[int, float, float]]:
    """The stretches of the line with one drawing."""
    cuts = np.flatnonzero(np.diff(kind)) + 1
    starts, ends = np.concatenate(([0], cuts)), np.concatenate((cuts, [len(kind)]))
    for a, b in zip(starts, ends):
        yield int(kind[a]), float(along[a]), float(along[min(b, len(along) - 1)])


def _pipe(p: QPainter, tube: _Tube, stations: fs.Stations, shift: float, flow: FlowColors, colors: SceneColors) -> None:
    p.setPen(_NONE)
    liquid, gas = np.array(rgb(flow.liquid)), np.array(rgb(flow.gas))
    seen = tube.along[tube.shown]
    first, last = float(seen[0]), float(seen[-1])
    thin = float(np.median(tube.radius)) < THIN
    if thin:
        held = np.interp(tube.along, stations.along, stations.holdup)
        for a, b, h in _shades(held, tube.along):
            p.setBrush(_color(gas * (1 - h) + liquid * h))
            p.drawPolygon(tube.band(a, b))
        return
    for kind, start, end in _stretches(stations.kind, stations.along):
        a, b = max(start, first), min(end, last)
        if b <= a:
            continue
        p.setBrush(_color(gas if kind in (_GAS, _MIST) else liquid))
        p.drawPolygon(tube.band(a, b))
        p.save()
        p.setClipRegion(_region(tube.band(a, b)))
        _fill(p, kind, _Stretch(tube, stations, a, b, shift, _color(liquid), _color(gas)))
        p.restore()
    edge = float(np.median(tube.radius)) * 0.07
    p.setBrush(Qt.BrushStyle.NoBrush)
    for v in (-1.0, 1.0):
        p.setPen(QPen(QColor(colors.glow), max(edge, 1.0)))
        p.drawPolyline(_polygon(tube.centre + tube.across * (tube.radius * v)[:, None]))
    p.setPen(_NONE)


def _region(outline: QPolygonF) -> QRegion:
    return QRegion(outline.toPolygon())


def _shades(held: np.ndarray, along: np.ndarray) -> Iterator[tuple[float, float, float]]:
    """The line in pieces of about the same holdup."""
    step = max(len(along) // 120, 1)
    for i in range(0, len(along) - 1, step):
        j = min(i + step, len(along) - 1)
        yield float(along[i]), float(along[j]), float(held[i:j + 1].mean())


@dataclass(frozen=True)
class _Stretch:
    """A piece of the pipe with one pattern, in the picture."""

    tube: _Tube
    stations: fs.Stations
    start: float
    end: float
    shift: float
    liquid: QColor
    gas: QColor

    def units(self) -> range:
        """The slug units in it."""
        a, b = np.interp((self.start, self.end), self.stations.along, self.stations.phase) - self.shift
        return range(int(np.floor(a)), int(np.floor(b)) + 1)

    def along(self, phase: np.ndarray | float) -> np.ndarray:
        """The drawn length at some slug units from the start of the line, as the flow is now."""
        return np.asarray(np.interp(np.asarray(phase) + self.shift, self.stations.phase, self.stations.along))

    def value(self, name: str, along: np.ndarray | float) -> np.ndarray:
        return np.asarray(np.interp(along, self.stations.along, getattr(self.stations, name)))


def _fill(p: QPainter, kind: int, at: _Stretch) -> None:
    if kind == _SLUG:
        for unit in at.units():
            _dots(p, at, unit, 14, at.gas, 0.11)
            _long_bubble(p, at, unit)
    elif kind == _BUBBLE:
        for unit in at.units():
            _dots(p, at, unit, 40, at.gas, 0.13)
    elif kind == _STRATIFIED:
        steps = int(np.clip((at.end - at.start) / float(at.stations.unit.mean()) * 40, 8, 600))
        along = np.linspace(at.start, at.end, steps)
        x = at.value("phase", along) - at.shift
        level = at.value("level", along) + 0.03 * np.sin(x * 9) + 0.02 * np.sin(x * 17 + 1)
        p.setBrush(at.gas)
        p.drawPolygon(at.tube.band(at.start, at.end, level, 1.0, steps))
    elif kind == _ANNULAR:
        steps = int(np.clip((at.end - at.start) / float(at.stations.unit.mean()) * 40, 8, 600))
        along = np.linspace(at.start, at.end, steps)
        x = at.value("phase", along) - at.shift
        core = np.clip(at.value("core", along), 0.2, 0.95)
        p.setBrush(at.gas)
        p.drawPolygon(at.tube.band(at.start, at.end, -core - 0.03 * np.sin(x * 11), core + 0.03 * np.sin(x * 13 + 1), steps))
        for unit in at.units():
            _dots(p, at, unit, 8, at.liquid, 0.13)
    elif kind == _MIST:
        for unit in at.units():
            _dots(p, at, unit, 26, at.liquid, 0.14)
    elif kind == _TRANSITION:
        for unit in at.units():
            _dots(p, at, unit, 10, at.gas, 0.14)
            _torn_pocket(p, at, unit)
    elif kind == _UNKNOWN:
        held = float(at.value("holdup", (at.start + at.end) / 2))
        outline = at.tube.band(at.start, at.end)
        gas, liquid = (np.array((c.redF(), c.greenF(), c.blueF())) for c in (at.gas, at.liquid))
        p.setBrush(_color(gas * (1 - held) + liquid * held))
        p.drawPolygon(outline)
        p.setBrush(QBrush(QColor(0, 0, 0, 90), Qt.BrushStyle.BDiagPattern))
        p.drawPolygon(outline)


def _long_bubble(p: QPainter, at: _Stretch, unit: int) -> None:
    """A bullet of gas: round nose downstream, against the top of a level pipe."""
    middle = float(at.along(unit + 0.3))
    size = float(at.value("bubble", middle))
    diameters = float(at.value("unit", middle)) * size / max(2 * float(np.interp(middle, at.tube.along, _drawn(at))), 1e-9)
    nose = min(0.75 / max(diameters, 0.2), 0.85)  # of its length, about three quarters of a diameter
    t = np.concatenate((np.linspace(0, 1 - nose, 6), 1 - nose + nose * np.sin(np.linspace(0, np.pi / 2, 12)[1:])))
    q = np.clip((1 - t) / nose, 0, 1)
    along = at.along(unit + t * size)
    lift = np.clip((np.interp(along, at.tube.along, at.tube.level) - 0.1) / 0.5, 0, 1)
    radius = (0.84 - 0.04 * lift) * np.sqrt(q * (2 - q))
    centre = np.maximum(1 - radius - 0.03, 0) * lift
    p.setBrush(at.gas)
    p.drawPolygon(_polygon(np.concatenate((at.tube.at(along, centre + radius),
                                           at.tube.at(along[::-1], (centre - radius)[::-1])))))


def _drawn(at: _Stretch) -> np.ndarray:
    """The radius of the pipe in the units of the scene, at the samples of the picture: a unit is a known number of
    diameters long."""
    units = at.value("unit", at.tube.along)
    spaced = np.clip(fs.SLUG_LENGTH / (1.0 - at.value("bubble", at.tube.along)), *fs.UNIT)
    return np.asarray(units / spaced / 2)


def _dots(p: QPainter, at: _Stretch, unit: int, count: int, color: QColor, size: float) -> None:
    """The small bubbles, or drops, of a slug unit."""
    chance = _CHANCE[unit % len(_CHANCE)][:count]
    along = at.along(unit + chance[:, 0])
    inside = (along > at.start) & (along < at.end)
    if not inside.any():
        return
    along, chance = along[inside], chance[inside]
    radius = np.interp(along, at.tube.along, at.tube.radius) * size * (0.35 + 0.65 * chance[:, 2])
    p.setBrush(color)
    for (x, y), r in zip(at.tube.at(along, 1.6 * chance[:, 1] - 0.8).tolist(), radius.tolist()):
        p.drawEllipse(QPointF(x, y), r, r)


def _torn_pocket(p: QPainter, at: _Stretch, unit: int) -> None:
    """A pocket of gas with no shape of its own."""
    chance = _CHANCE[(unit + 17) % len(_CHANCE)]
    turn = np.linspace(0, 2 * np.pi, 15)[:-1]
    reach = 0.55 + 0.45 * chance[:14, 0]
    p.setBrush(at.gas)
    p.drawPolygon(_polygon(at.tube.at(at.along(unit + 0.5 + 0.36 * reach * np.cos(turn)),
                                      0.72 * reach * np.sin(turn) + 0.12)))


def _rings(p: QPainter, tube: _Tube, drawing: fs.Drawing, colors: SceneColors) -> None:
    """The joints of the pipe."""
    if float(np.median(tube.radius)) < 2 * THIN:
        return
    spacing = RING_SPACING * float(drawing.radius.mean())
    well = drawing.along[drawing.between(drawing.layout.well)]
    first, last = float(tube.along[0]), float(tube.along[-1])
    for a in np.arange(np.ceil(first / spacing), last / spacing) * spacing:
        cased = bool(len(well)) and well[0] <= a <= well[-1]
        reach = 1.0 if cased else 1.12
        ends = tube.at(np.array([a, a]), np.array([-reach, reach]))
        width = float(np.interp(a, tube.along, tube.radius)) * (0.3 if cased else 0.2)
        p.setPen(QPen(QColor(colors.joint if cased else colors.ring), max(width, 1.0), Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.FlatCap))
        p.drawLine(QPointF(*ends[0]), QPointF(*ends[1]))
    p.setPen(_NONE)


assert fs.KINDS[_UNKNOWN] == fp.UNKNOWN
