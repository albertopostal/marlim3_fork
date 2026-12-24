"""The scene of Resultados › 3D (no Qt): where the line is, what is around it and what flows in it.

``Layout`` is the production line in its vertical plane, in flow order, and its parts: the well, the line on the
seabed (or the ground) and the riser. It comes from the model of the run; when there is none, or its length is no
longer the results', from the lengths and elevations written in the profile.

``Flow`` is the line at one instant: the pattern the engine wrote at each cell boundary, and what gives the pattern
its shape (liquid holdup, velocity).

``Drawing`` is the line as the view draws it: the horizontal and the vertical scaled by the X:Y ratio, the corners
rounded, and the pipe thicker than its length by the diameter : length ratio. Its unit is the larger side of the
box around the line. ``Stage`` is the block of ground, and the sea over it, that this line crosses, and
``Stations`` what is inside the pipe, evenly along it.

In the scene x goes across, y up and z towards the viewer, with the front of the block at z = 0: the well is cut open
by it, and the rest of the line lies on the ground a little behind.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from . import dat, equipment, output, summary
from . import flow_patterns as fp
from .geometry import PRODUCTION, SERVICE, Line, build_line
from .model import is_active, is_injector, is_obj

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    Array = NDArray[np.float64]

SEA, LAND = "sea", "land"
#: kinds of mark: the ends of the line, the wellhead, the top of the line (the platform, on the sea), the surface
#: choke at the end of the line and the trend positions the user named
BOTTOM, HEAD, TOP, START, END, CHOKE, TREND = "bottom", "head", "top", "start", "end", "choke", "trend"
SAME_LENGTH = 0.01  # the model and the profile are of the same line when their lengths differ by less (1 %)
ELBOW = 0.15  # how far below the straight way to the top a point must be to be the foot of a riser
NOMINAL_DIAMETER = 0.15  # m, of a line whose diameter is not known
PIPE = 0.03  # the thickness of the pipe chosen for it: of the drawing's side
PIPES = (0.002, 0.10)  # the thinnest and the thickest that can be asked for
BEHIND = 2.6  # how far behind the front of the block the line lies, in radii
TREE, DECK = 4.6, 0.10  # how far what stands there goes over the wellhead (radii) and over a riser (scene units)
FLAT = 0.35  # height : width under which the X:Y ratio is chosen to raise the line to it


# ---------------------------------------------------------------- where the line is


@dataclass(frozen=True)
class Mark:
    """A position with a label."""

    s: float
    kind: str
    name: str = ""  # of a trend position, as the user named it; the others are named by their kind


@dataclass(frozen=True)
class Layout:
    s: tuple[float, ...]  # measured length of each vertex, m
    x: tuple[float, ...]
    y: tuple[float, ...]  # elevation, m
    diameter: tuple[float, ...]  # inner diameter from each vertex to the next, m (as many as stretches)
    well: tuple[float, float] | None = None
    riser: tuple[float, float] | None = None
    place: str = SEA
    sea_level: float | None = None  # elevation of the surface, when the ducts tell it
    marks: tuple[Mark, ...] = ()
    from_model: bool = True

    @property
    def length(self) -> float:
        return self.s[-1]

    @property
    def outside(self) -> tuple[float, float] | None:
        """The line out of the well, in flow order; ``None``: the well takes it all."""
        if self.well is None:
            return self.s[0], self.length
        a, b = (self.well[1], self.length) if self.well[0] <= self.s[0] else (self.s[0], self.well[0])
        return (a, b) if b - a > 1e-6 * self.length else None

    @property
    def lying(self) -> tuple[float, float] | None:
        """The line on the sea bed (or the ground): out of the well, without the riser."""
        if self.outside is None or self.riser is None:
            return self.outside
        a, b = (self.riser[1], self.outside[1]) if self.top_first else (self.outside[0], self.riser[0])
        return (a, b) if b - a > 0.01 * self.length else None

    @property
    def top_first(self) -> bool:
        """The flow starts at the top of the line and ends in the well (an injector)."""
        return self.well is not None and self.well[0] > self.s[0]


def _foot(s: Sequence[float], x: Sequence[float], y: Sequence[float]) -> int | None:
    """Where the riser starts, in vertices ordered from the wellhead to the top: the one farthest below the
    straight way between them; ``None`` when there is no such elbow (one slope, or no climb)."""
    dx, dy = abs(x[-1] - x[0]), y[-1] - y[0]
    if dy <= 0 or dy < 0.02 * (s[-1] - s[0]):
        return None  # it does not climb
    if dx < 0.05 * dy:
        return 0  # straight up from the wellhead
    below = [abs(xi - x[0]) / dx - (yi - y[0]) / dy for xi, yi in zip(x, y)]
    i = max(range(len(below)), key=below.__getitem__)
    return i if below[i] > ELBOW else None


def _riser(layout: Layout) -> tuple[float, float] | None:
    out = layout.outside
    if out is None:
        return None
    path = [(s, x, y) for s, x, y in zip(layout.s, layout.x, layout.y) if out[0] - 1e-6 <= s <= out[1] + 1e-6]
    if len(path) < 2:
        return None
    if layout.top_first:
        path = [(-s, x, y) for s, x, y in reversed(path)]  # from the wellhead up
    foot = _foot(*zip(*path))
    if foot is None:
        return None
    ends = sorted((abs(path[foot][0]), abs(path[-1][0])))
    return ends[0], ends[1]


def _surroundings(line: Line, riser: tuple[float, float] | None) -> tuple[str, float | None]:
    """Sea or land, from the environment of the ducts out of the well (else from the shape: a riser is at sea),
    and the elevation of the sea level when the line goes on above it."""
    outside = [seg for seg in line.segments if not summary.in_well(seg)]
    codes = [seg.config.get("ambienteExterno") for seg in outside]
    if 1 not in codes:
        return (SEA if riser is not None and 2 not in codes else LAND), None
    joint = next((a.end.y for a, b, k, n in zip(outside, outside[1:], codes, codes[1:]) if (k, n) == (1, 2)), None)
    if joint is None:  # an injector goes down into the sea
        joint = next((a.end.y for a, k, n in zip(outside, codes, codes[1:]) if (k, n) == (2, 1)), None)
    return SEA, joint


def _has_choke(doc: dict[str, Any]) -> bool:
    raw = doc.get("chokeSup")
    return any(is_obj(choke) and is_active(choke) for choke in (raw if isinstance(raw, list) else [raw]))


def _clean(label: str) -> str:
    """The name of a trend without the quotes around its words (``'POSITION:' 'Tubing_bottom'``)."""
    return " ".join(label.replace("'", " ").replace('"', " ").split())


def _marks(layout: Layout, doc: dict[str, Any] | None) -> tuple[Mark, ...]:
    """The ends of the line and the wellhead, then the trend positions with a name that are not at one of them."""
    s0, s1 = layout.s[0], layout.length
    if layout.well is None:
        marks = [Mark(s0, START), Mark(s1, TOP if layout.riser else END)]
    elif layout.top_first:
        marks = [Mark(s0, TOP), Mark(layout.well[0], HEAD), Mark(s1, BOTTOM)]
    else:
        marks = [Mark(s0, BOTTOM), Mark(layout.well[1], HEAD), Mark(s1, TOP)]
    if doc is not None and marks[-1].kind in (TOP, END) and _has_choke(doc):
        marks[-1] = Mark(s1, CHOKE)
    named = [Mark(point.length, TREND, _clean(point.label)) for point in output.trend_points(doc, "production")
             if point.active and point.length is not None and s0 <= point.length <= s1] if doc is not None else []
    kept: list[Mark] = []
    for mark in [*marks, *(m for m in named if m.name)]:
        if not any(abs(mark.s - other.s) < 0.01 * layout.length for other in kept):
            kept.append(mark)
    return tuple(sorted(kept, key=lambda m: m.s))


def _finished(layout: Layout, line: Line | None, doc: dict[str, Any] | None) -> Layout:
    riser = _riser(layout)
    place, level = _surroundings(line, riser) if line is not None else (SEA if riser else LAND, None)
    found = replace(layout, riser=riser, place=place, sea_level=level)
    return replace(found, marks=_marks(found, doc))


def from_model(doc: Any) -> Layout | None:
    """The production line of the model ``doc`` (Portuguese keys); ``None`` when it has none to draw."""
    if not is_obj(doc):
        return None
    line, service = build_line(doc, PRODUCTION), build_line(doc, SERVICE)
    if not line.usable or line.total_length <= 0:
        return None
    points: list[tuple[float, float, float]] = []
    diameters: list[float] = []
    for seg in line.segments:
        if seg.length <= 0:
            continue
        if not points:
            points.append((seg.s_start, seg.start.x, seg.start.y))
        points.append((seg.s_end, seg.end.x, seg.end.y))
        d = seg.inner_diameter
        diameters.append(float(d) if d is not None and d > 0 else 0.0)
    known = [d for d in diameters if d > 0]
    diameters = [d or (sum(known) / len(known) if known else NOMINAL_DIAMETER) for d in diameters]
    head = summary.wellhead(line, equipment.place(doc, line, service if service.usable else None), is_injector(doc))
    s, x, y = zip(*points)
    return _finished(Layout(s, x, y, tuple(diameters), head.well(line.total_length)), line, doc)


def from_profile(ds: dat.Dataset, well: tuple[float, float] | None = None) -> Layout | None:
    """The line rebuilt from the boundary lengths and elevations of a profile, always going the same way; the
    diameters are not in the file."""
    si, yi = _column(ds, LENGTH_NAMES, "F"), _column(ds, ELEVATION_NAMES, "F")
    if si < 0:
        return None
    points: list[tuple[float, float, float]] = []
    for row in ds.rows:
        s, y = row[si], row[yi] if yi >= 0 else 0.0
        if not (math.isfinite(s) and math.isfinite(y)) or (points and s <= points[-1][0]):
            continue
        across = math.sqrt(max((s - points[-1][0]) ** 2 - (y - points[-1][2]) ** 2, 0.0)) if points else 0.0
        points.append((s, points[-1][1] + across if points else 0.0, y))
    if len(points) < 2:
        return None
    ss, xs, ys = zip(*points)
    return _finished(Layout(ss, xs, ys, (NOMINAL_DIAMETER,) * (len(points) - 1), well, from_model=False), None, None)


def layout_for(doc: Any, ds: dat.Dataset) -> Layout | None:
    """The line of the profile ``ds``: the model's when it has the length of the results, else the profile's."""
    found = from_model(doc)
    written = from_profile(ds)
    if found is None or written is None:
        return found or written
    last = ds.rows[-1][_column(ds, LENGTH_NAMES, "F")]
    step = written.s[-1] - written.s[-2]  # the profile ends at the start of its last cell, or at its end
    same = -SAME_LENGTH * found.length <= found.length - last <= SAME_LENGTH * found.length + 1.5 * step
    return found if same else written


# ---------------------------------------------------------------- what flows in it

LENGTH_NAMES = ("comprimento", "length")
ELEVATION_NAMES = ("elevacao", "elevation")
HOLDUP_NAMES = ("holdup de liquido", "liquid holdup")
GAS_NAMES = ("velocidade superficial de gas", "velocidade superficial do gas", "gas superficial velocity")
LIQUID_NAMES = ("velocidade superficial do liquido", "liquid superficial velocity")


def _column(ds: dat.Dataset, names: tuple[str, ...], where: str = "") -> int:
    """The column called one of ``names``, at ``where`` ("F" boundary, "C" centre) when there is a choice."""
    found = [i for i, c in enumerate(ds.columns) if dat.fold(dat.variable_name(c)).startswith(names)]
    return next((i for i in found if ds.columns[i].location == where), found[0] if found else -1)


@dataclass(frozen=True)
class Flow:
    """The line at one instant, a value per cell. The engine writes the pattern and the velocities at the start of
    each cell, the holdup, the pressure and the temperature at its centre. What the file does not have is ``None``."""

    time: float
    start: tuple[float, ...]  # m
    centre: tuple[float, ...]
    patterns: tuple[str, ...] | None  # ``flow_patterns`` names
    holdup: tuple[float, ...] | None = None
    gas: tuple[float, ...] | None = None  # superficial velocities, m/s
    liquid: tuple[float, ...] | None = None
    pressure: tuple[float, ...] | None = None
    temperature: tuple[float, ...] | None = None
    units: dict[str, str] = field(default_factory=dict)  # of the pressure, the temperature, and both velocities

    def mixture_velocity(self) -> float | None:
        """The mean over the line of the superficial velocities of the gas and the liquid together, m/s."""
        if self.gas is None or self.liquid is None:
            return None
        both = [g + w for g, w in zip(self.gas, self.liquid) if math.isfinite(g + w)]
        return sum(both) / len(both) if both else None

    def pattern_at(self, s: float) -> str | None:
        """The pattern written nearest to ``s``."""
        if self.patterns is None:
            return None
        return self.patterns[min(range(len(self.start)), key=lambda i: abs(self.start[i] - s))]

    def value(self, key: str, s: float) -> float | None:
        """``key`` (holdup, pressure…) at ``s``, between the two nearest places it is written at."""
        values: tuple[float, ...] | None = getattr(self, key)
        if values is None:
            return None
        at = self.start if key in ("gas", "liquid") else self.centre
        if s <= at[0]:
            v = values[0]
        elif s >= at[-1]:
            v = values[-1]
        else:
            i = next(k for k in range(1, len(at)) if at[k] >= s)
            f = (s - at[i - 1]) / (at[i] - at[i - 1])
            v = values[i - 1] + f * (values[i] - values[i - 1])
        return v if math.isfinite(v) else None


def flow_of(ds: dat.Dataset, criteria: fp.LineCriteria, time: float = 0.0) -> Flow | None:
    """The cells of ``ds``, a profile at ``time``, whose pattern numbers mean what ``criteria`` says."""
    si, ci = _column(ds, LENGTH_NAMES, "F"), _column(ds, LENGTH_NAMES, "C")
    if si < 0 or not ds.rows:
        return None
    rows = [r for r in ds.rows if len(r) > max(si, ci) and math.isfinite(r[si])]
    rows = [r for i, r in enumerate(rows) if i == 0 or r[si] > rows[i - 1][si]]
    if not rows:
        return None

    def values(i: int) -> tuple[float, ...] | None:
        return tuple(r[i] if len(r) > i else math.nan for r in rows) if i >= 0 else None

    start = [r[si] for r in rows]
    centre = [r[ci] for r in rows] if ci >= 0 and ds.columns[ci].location == "C" else [
        (a + b) / 2 for a, b in zip(start, [*start[1:], start[-1]])]
    holdup = values(_column(ds, HOLDUP_NAMES, "C"))
    numbers = values(ds.column_index(fp.is_pattern_column))
    where = {"gas": _column(ds, GAS_NAMES, "F"), "liquid": _column(ds, LIQUID_NAMES, "F"),
             "pressure": _column(ds, dat.PRESSURE_NAMES, "C"), "temperature": _column(ds, dat.TEMPERATURE_NAMES, "C")}
    return Flow(time, tuple(start), tuple(centre),
                None if numbers is None else tuple(fp.decode(criteria, start, numbers, holdup)), holdup,
                values(where["gas"]), values(where["liquid"]), values(where["pressure"]), values(where["temperature"]),
                {key: ds.columns[i].unit for key, i in where.items() if i >= 0})


@dataclass(frozen=True)
class Run:
    """What the instants of a run have in common, to draw each of them in the same terms."""

    holdup: tuple[float, ...] | None = None  # of each cell, on average: it spaces the slugs
    fastest: float = 0.0  # m/s: the highest of the mean mixture velocities; 0 when no file has them


def run_of(flows: Iterable[Flow]) -> Run:
    """The run of ``flows``, some of its instants."""
    held: list[tuple[float, ...]] = []
    fastest = 0.0
    for flow in flows:
        if flow.holdup is not None and (not held or len(flow.holdup) == len(held[0])):
            held.append(flow.holdup)
        fastest = max(fastest, abs(flow.mixture_velocity() or 0.0))
    if not held:
        return Run(None, fastest)
    means = []
    for cell in zip(*held):
        known = [h for h in cell if math.isfinite(h)]
        means.append(sum(known) / len(known) if known else math.nan)
    return Run(tuple(means), fastest)


def movement(flow: Flow, run: Run) -> float:
    """How fast the drawing of ``flow`` moves, beside the fastest instant of the run (1); negative against the
    line. 1 when the files have no velocities."""
    velocity = flow.mixture_velocity()
    if velocity is None or run.fastest <= 0:
        return 1.0 if velocity is None else 0.0
    return max(-1.0, min(1.0, velocity / run.fastest))


# ---------------------------------------------------------------- the line as drawn


def natural_ratio(layout: Layout) -> float:
    """The X:Y ratio chosen for ``layout``: how many times taller than true the line is drawn. 1 unless its rises
    and falls are too small beside its length to be seen."""
    width, height = max(layout.x) - min(layout.x), max(layout.y) - min(layout.y)
    if height >= FLAT * width or height <= 1e-3 * width:
        return 1.0  # they are seen, or there are none
    return round_ratio(FLAT * width / height)


def round_ratio(value: float) -> float:
    """``value`` with two significant digits, as the sliders show it."""
    return float(f"{value:.2g}") if value > 0 and math.isfinite(value) else 1.0


@dataclass(frozen=True)
class Drawing:
    """The line in the units of the scene, sampled finely from the start of the flow."""

    layout: Layout
    ratio: float  # vertical over horizontal scale
    thickness: float  # diameter over length scale
    scale: tuple[float, float]  # scene units per metre, across and up
    origin: tuple[float, float]  # the position (m) at the scene's origin
    s: Array  # measured length, m
    x: Array
    y: Array
    z: Array
    along: Array  # drawn length from the start
    radius: Array  # drawn

    def place(self, x: float, y: float) -> tuple[float, float]:
        """A position of the model (m) in the scene."""
        return (x - self.origin[0]) * self.scale[0], (y - self.origin[1]) * self.scale[1]

    def at(self, s: float) -> tuple[float, float, float]:
        """Where the measured length ``s`` is drawn."""
        import numpy as np

        x, y, z = (float(np.interp(s, self.s, v)) for v in (self.x, self.y, self.z))
        return x, y, z

    def over(self, mark: Mark) -> float:
        """How far what stands at ``mark`` goes over it: the frame of the wellhead, the platform, or the pipe."""
        layout, radius = self.layout, float(self.radius.max())
        if mark.kind == HEAD:
            return TREE * radius
        platform = mark.kind in (TOP, CHOKE) and layout.place == SEA and layout.riser is not None
        return max(DECK, 1.5 * radius) if platform else 2.2 * radius

    def between(self, part: tuple[float, float] | None) -> NDArray[np.bool_]:
        """The samples in ``part`` of the line (measured lengths)."""
        import numpy as np

        if part is None:
            return np.zeros(len(self.s), dtype=np.bool_)
        slack = 1e-6 * self.layout.length
        return np.asarray((self.s >= part[0] - slack) & (self.s <= part[1] + slack), dtype=np.bool_)


def length_scale(layout: Layout, ratio: float) -> float:
    """Scene units per metre along the line, on average, when the line is drawn with the X:Y ``ratio``."""
    ax, ay = _scales(layout, ratio)
    drawn = sum(math.hypot((x1 - x0) * ax, (y1 - y0) * ay)
                for x0, x1, y0, y1 in zip(layout.x, layout.x[1:], layout.y, layout.y[1:]))
    return drawn / (layout.length - layout.s[0])


def _scales(layout: Layout, ratio: float) -> tuple[float, float]:
    width, height = max(layout.x) - min(layout.x), max(layout.y) - min(layout.y)
    across = 1.0 / max(width, height * ratio, 1e-9)
    return across, across * ratio


def ratio_range(layout: Layout) -> tuple[float, float]:
    """The X:Y ratios that can be asked for: ten times either way of the true shape and of the one chosen."""
    natural = natural_ratio(layout)
    return min(0.1, natural / 10), max(10.0, natural * 10)


def _whole_side(layout: Layout, ratio: float) -> float:
    """The diameter : length ratio that draws the pipe as thick as the side of the drawing."""
    spans = [b - a for a, b in zip(layout.s, layout.s[1:])]
    mean = sum(d * w for d, w in zip(layout.diameter, spans)) / sum(spans)
    return 1.0 / (mean * length_scale(layout, ratio))


def natural_thickness(layout: Layout, ratio: float) -> float:
    """The diameter : length ratio chosen for ``layout``: how many times thicker than true its pipe is drawn."""
    return max(1.0, round_ratio(PIPE * _whole_side(layout, ratio)))


def thickness_range(layout: Layout, ratio: float) -> tuple[float, float]:
    """The diameter : length ratios that can be asked for: from a line of a few pixels (or the true diameter) to a
    pipe that still fits its surroundings."""
    whole = _whole_side(layout, ratio)
    thinnest = max(1.0, PIPES[0] * whole)
    return thinnest, max(PIPES[1] * whole, 2 * thinnest)


def draw(layout: Layout, ratio: float | None = None, thickness: float | None = None) -> Drawing:
    """``layout`` drawn with the two ratios (by default the natural ones)."""
    import numpy as np

    ratio = natural_ratio(layout) if ratio is None else ratio
    thickness = natural_thickness(layout, ratio) if thickness is None else thickness
    ax, ay = _scales(layout, ratio)
    origin = ((max(layout.x) + min(layout.x)) / 2, (max(layout.y) + min(layout.y)) / 2)
    s, x, y = np.array(layout.s), (np.array(layout.x) - origin[0]) * ax, (np.array(layout.y) - origin[1]) * ay
    along = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))))
    keep = np.concatenate(([True], np.diff(along) > 0))
    s, x, y, along = s[keep], x[keep], y[keep], along[keep]
    radius = np.array(layout.diameter)[keep[1:]] * thickness * length_scale(layout, ratio) / 2
    total = float(along[-1])
    fine = max(float(radius.min()) / 2, total / 6000)  # a corner takes a dozen samples or more
    at = np.linspace(0.0, total, int(np.clip(total / fine, 400, 6000)) + 1)
    r = radius[np.clip(np.searchsorted(along, at, side="right") - 1, 0, len(radius) - 1)]
    sx, sy = np.interp(at, along, x), np.interp(at, along, y)
    half = int(round(2 * float(r.mean()) / (at[1] - at[0])))  # corners are rounded over about four radii
    sx, sy, r = _smooth(sx, half), _smooth(sy, half), _smooth(r, max(half // 2, 1))
    measured = np.interp(at, along, s)
    thick = float(r.max())
    sz = np.full(len(at), -BEHIND * thick)
    if layout.well is not None:  # the well is cut open by the front of the block; the pipe goes back once out of it
        sz[(measured >= layout.well[0]) & (measured <= layout.well[1])] = 1.05 * thick
        sz = _smooth(sz, 2 * half)
    drawn = np.concatenate(([0.0], np.cumsum(np.sqrt(np.diff(sx) ** 2 + np.diff(sy) ** 2 + np.diff(sz) ** 2))))
    return Drawing(layout, ratio, thickness, (ax, ay), origin, measured, sx, sy, sz, drawn, r)


def _smooth(values: Array, half: int) -> Array:
    """A moving average of ``half`` samples to each side, narrower near the ends, which stay where they are."""
    import numpy as np

    if half < 1:
        return values
    total = np.concatenate(([0.0], np.cumsum(values)))
    i = np.arange(len(values))
    k = np.minimum(np.minimum(i, len(values) - 1 - i), half)
    return np.asarray((total[i + k + 1] - total[i - k]) / (2 * k + 1), dtype=np.float64)


# ---------------------------------------------------------------- the block it crosses


@dataclass(frozen=True)
class Stage:
    """The block of ground, and the sea over it, in the units of the scene."""

    left: float
    right: float
    bottom: float
    back: float  # z of its back; the front is at 0
    surface: float | None  # height of the sea; ``None`` on land
    ground_x: Array  # the ground the line lies on, from left to right
    ground_y: Array
    lying: tuple[float, float]  # from where to where, across, the line lies on it

    @property
    def top(self) -> float:
        """The highest of the ground and the sea."""
        ground = float(self.ground_y.max())
        return ground if self.surface is None else max(ground, self.surface)


def stage(drawing: Drawing) -> Stage:
    """The block around ``drawing``: the ground under the line out of the well (level beside it), deep enough for
    the well, and the sea up to where the line reaches its platform."""
    import numpy as np

    layout = drawing.layout
    x, y, r = drawing.x, drawing.y, drawing.radius
    head = layout.outside or (layout.length, layout.length) if not layout.top_first else (layout.s[0], layout.s[0])
    lying = drawing.between(layout.outside) & ~drawing.between(layout.riser)
    if not lying.any():  # straight up from the wellhead, or all in the well
        foot = layout.riser or head
        near = foot[1] if layout.top_first else foot[0]
        lying = drawing.s == drawing.s[int(np.argmin(np.abs(drawing.s - near)))]
    top_side = -1 if (x[0] if layout.top_first else x[-1]) < float(x.min() + x.max()) / 2 else 1
    # room beside the line: more at its top, for the platform and its moorings
    pads = (0.14, 0.26) if top_side > 0 else (0.26, 0.14)
    left, right = float(x.min()) - pads[0], float(x.max()) + pads[1]
    height = float(y.max() - y.min())
    narrow = 0.8 * height - (right - left)
    if narrow > 0:
        left, right = left - narrow * 0.4, right + narrow * 0.6
    grid = np.linspace(left, right, 257)
    where = np.clip(np.searchsorted(grid, x[lying]), 0, len(grid) - 1)
    lowest = np.full(len(grid), np.inf)
    np.minimum.at(lowest, where, y[lying] - r[lying])
    known = np.isfinite(lowest)
    ground = np.interp(grid, grid[known], lowest[known])
    if layout.well is None:
        bottom = min(float(y.min()), float(ground.min())) - 0.22
    else:
        deep = float(ground.max()) - float(y.min())
        bottom = min(float(y.min()) - min(max(0.14 * deep, 0.03), 0.07), float(ground.min()) - 0.12)
    surface: float | None = None
    if layout.place == SEA:
        if layout.sea_level is not None:
            surface = drawing.place(0.0, layout.sea_level)[1]
        else:
            surface = float(y.max()) - 0.03 if layout.riser is not None else float(ground.max()) + 0.35
        surface = max(surface, float(ground.max()) + 0.05)
    return Stage(left, right, bottom, -min(0.42 * (right - left), 0.62), surface, grid, ground,
                 (float(x[lying].min()), float(x[lying].max())))


# ---------------------------------------------------------------- what is drawn inside the pipe

#: the drawings of ``flow_patterns.DRAWN`` the pipe can hold, by number (one phase alone is liquid or gas)
KINDS = (fp.LIQUID, fp.GAS, fp.BUBBLE, fp.SLUG, fp.STRATIFIED, fp.ANNULAR, fp.MIST, fp.TRANSITION, fp.UNKNOWN)
SLUG_LENGTH = 1.7  # diameters of liquid between two long bubbles
UNIT = (2.4, 9.0)  # shortest and longest slug unit (a long bubble and its liquid), in diameters
FILM, BODY = 0.80, 0.10  # void fraction around a long bubble, and of the liquid between two
SHORTEST, LONGEST = 0.16, 0.86  # of the unit a long bubble takes, whatever the holdup
TAKES = 1.0  # diameters over which a pattern counts: a shorter stretch is lost among its neighbours
THINNEST = 0.14  # radii of the film of an annular flow, for it to be seen
BLEND = 0.45  # diameters on each side of a change of pattern over which one turns into the other


@dataclass(frozen=True)
class Stations:
    """What is inside the pipe, evenly along its drawn length."""

    along: Array
    kind: NDArray[np.int_]  # number of the drawing (``KINDS``)
    other: NDArray[np.int_]  # the drawing on the other side of the nearest change
    mix: Array  # how much of it shows (at most half: the rest is seen from the other side)
    holdup: Array
    phase: Array  # slug units from the start of the line
    unit: Array  # drawn length of a unit
    bubble: Array  # fraction of the unit its long bubble takes
    level: Array  # height of the liquid in a stratified section, in radii from its axis
    core: Array  # radius of the gas in an annular section, in radii


def bubble_fraction(holdup: Array) -> Array:
    """The part of a slug unit its long bubble takes for the unit to hold as much liquid as the cell."""
    import numpy as np

    return np.asarray(np.clip((1.0 - holdup - BODY) / (FILM - BODY), SHORTEST, LONGEST), dtype=np.float64)


def stratified_level(holdup: Array) -> Array:
    """The height, in radii from the axis, of a liquid that fills ``holdup`` of a round section."""
    import numpy as np

    level = np.linspace(-1.0, 1.0, 401)
    filled = (np.pi - np.arccos(level) + level * np.sqrt(1.0 - level**2)) / np.pi
    return np.asarray(np.interp(holdup, filled, level), dtype=np.float64)


def kind_of(pattern: str, holdup: float) -> int:
    """The number of the drawing of ``pattern`` where the liquid takes ``holdup`` of the pipe."""
    drawn = fp.DRAWN.get(pattern, fp.UNKNOWN)
    if drawn == fp.SINGLE:
        drawn = fp.GAS if holdup < 0.5 else fp.LIQUID
    return KINDS.index(drawn)


def stations(drawing: Drawing, flow: Flow, usual: Sequence[float] | None = None, count: int = 4096) -> Stations:
    """What to draw inside the pipe at the instant of ``flow``. ``usual`` is the holdup of the cells over the whole
    run, which spaces the slugs: the units then keep their places while the instant moves."""
    import numpy as np

    along = np.linspace(0.0, float(drawing.along[-1]), count)
    s = np.interp(along, drawing.along, drawing.s)
    diameter = 2 * np.interp(along, drawing.along, drawing.radius)
    start, centre = np.array(flow.start), np.array(flow.centre)
    nearest = np.clip(np.searchsorted((start[1:] + start[:-1]) / 2, s), 0, len(start) - 1)

    def cells(values: Sequence[float] | None, default: float) -> Array:
        if values is None or len(values) != len(centre):
            return np.full(len(centre), default)
        found = np.array(values, dtype=np.float64)
        return np.where(np.isfinite(found), found, default)

    held = np.clip(cells(flow.holdup, 0.5), 0.0, 1.0)
    holdup = np.interp(s, centre, held)
    spaced = np.interp(s, centre, np.clip(cells(usual, 0.5), 0.0, 1.0)) if usual is not None else holdup
    names = flow.patterns or (fp.UNKNOWN,) * len(start)
    at_boundary = np.interp(start, centre, held)
    per_cell = np.array([kind_of(name, float(h)) for name, h in zip(names, at_boundary)])
    kind = _majority(per_cell[nearest], along, diameter * TAKES)
    other, mix = _changes(kind, along, diameter * BLEND)
    unit = diameter * np.clip(SLUG_LENGTH / (1.0 - bubble_fraction(spaced)), *UNIT)
    step = float(along[1] - along[0])
    phase = np.concatenate(([0.0], np.cumsum(step * 2 / (unit[1:] + unit[:-1]))))
    core = np.minimum(np.sqrt(1.0 - np.clip(holdup, 0.0, 0.75)), 1.0 - THINNEST)
    return Stations(along, kind, other, mix, holdup, phase, unit, bubble_fraction(holdup),
                    stratified_level(np.clip(holdup, 0.03, 0.97)), core)


def _majority(kind: NDArray[np.int_], along: Array, window: Array) -> NDArray[np.int_]:
    """At each station, the kind that takes most of the ``window`` around it (its own, when it ties)."""
    import numpy as np

    low = np.searchsorted(along, along - window / 2)
    high = np.searchsorted(along, along + window / 2, side="right")
    best, most = kind.copy(), np.zeros(len(kind))
    for k in np.unique(kind):
        total = np.concatenate(([0], np.cumsum(kind == k)))
        share = (total[high] - total[low]) + np.where(kind == k, 0.5, 0.0)
        better = share > most
        best[better], most[better] = k, share[better]
    return best


def _changes(kind: NDArray[np.int_], along: Array, reach: Array) -> tuple[NDArray[np.int_], Array]:
    """For each station, the kind beyond the nearest change of kind and how much of it shows there."""
    import numpy as np

    other, mix = kind.copy(), np.zeros(len(kind))
    for i in np.flatnonzero(np.diff(kind)):
        at = (along[i] + along[i + 1]) / 2
        near = np.abs(along - at) < reach
        share = 0.5 * (1.0 - np.abs(along[near] - at) / reach[near])
        beyond = np.where(along[near] < at, kind[i + 1], kind[i])
        closer = share > mix[near]
        found = np.flatnonzero(near)[closer]
        other[found], mix[found] = beyond[closer], share[closer]
    return other, mix
