"""Resultados › 3D: the production line through the ground and the sea at one instant, with the flow pattern of each
stretch drawn inside the pipe as its shape: long bubbles, small ones, layers, a film on the wall.

The line comes from the model of the case and what flows in it from its profiles (``core.flow_scene``); the patterns
are read as in the legend of the charts (``core.flow_patterns``). A real line is thousands of times longer than its
diameter, so two sliders set the scales of the drawing: how many times larger than its length the diameter is drawn,
and how many times taller than its width the line is. The picture says both.

The scenery and the speed of the flow are illustrative: the results are the patterns, the liquid holdup that shapes
them and the numbers of the labels. The time slider, and its button that plays the simulation, only show recorded
instants.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from ..app import preferences as pref
from ..app.services import services
from ..core import dat
from ..core import flow_patterns as fp
from ..core import flow_scene as fs
from ..core import lithology
from ..core import results_service as rs
from ..core import unit_system as us
from ..core.case_model import CaseModel, ModelStore, read_model, shown_patterns
from ..core.i18n import tr
from . import icons, tasks
from .design.flow import scene_colors
from .live import Retranslatable, UnitAware
from .pattern_legend import PatternLegendBar
from .plotting import report
from .results_page import ResultsWorkspace, SliderFollow, profile_picks, show_instants
from .results_parts import unread_notes
from .scene3d import drawer
from .scene3d.canvas import Scene, SceneCanvas
from .scene3d.controls import RatioSlider, TimeBar
from .scene3d.labels import ABOVE, RIGHT, Label
from .scene3d.scenery import Shown, build
from .theme import tokens
from .widgets import ElidingComboBox, FlowLayout, Panel, PaneSplitter, alive, remember_panes

LINE = "production"  # the engine writes the flow pattern of this line only
SAMPLED = 60  # instants of a run read to know what they have in common
PACE = 0.5  # slug units a second, at the fastest instant of the run
#: the buttons that go to a part of the line: how much of it is seen, in radii of the pipe, and from what height
VIEWS = {"well": (20.0, 2.0), "line": (22.0, 16.0), "riser": (26.0, -2.0)}
#: the labels that get their place first
PRIORITY = (fs.HEAD, fs.CHOKE, fs.TOP, fs.BOTTOM, fs.START, fs.END, fs.TREND)


@dataclass(frozen=True)
class Found:
    """A case, as this view reads it."""

    case: rs.CaseFolder
    profiles: rs.ProfileSet
    model: CaseModel
    layout: fs.Layout
    run: fs.Run


def read_case(store: rs.ProfileStore, models: ModelStore, case: rs.CaseFolder) -> Found | None:
    """The line of ``case`` and what its instants have in common (in a worker); ``None``: nothing to draw."""
    profiles = store.profiles(case, LINE)
    if not profiles.times:
        return None
    model = models.get(case)
    flows, layout = [], None
    for t in profiles.times[::max(1, len(profiles.times) // SAMPLED)]:
        ds = store.get(case, profiles.where[t], t)
        if layout is None:
            layout = fs.layout_for(read_model(model.path), ds)
        flow = fs.flow_of(ds, model.criteria, t)
        if flow is not None:
            flows.append(flow)
    return Found(case, profiles, model, layout, fs.run_of(flows)) if layout is not None and flows else None


# ---------------------------------------------------------------- texts


def ratio_text(value: float) -> str:
    """The X:Y ratio: ``1:2.4`` is drawn 2.4 times taller."""
    return f"1:{value:g}" if value >= 1 else f"{fs.round_ratio(1 / value):g}:1"


def thickness_text(value: float) -> str:
    return f"{value:,.0f}×".replace(",", " ") if value >= 10 else f"{value:g}×"


def shown_value(flow: fs.Flow, key: str, s: float) -> str:
    """A variable at the measured length ``s``, in the unit shown; empty when the profile does not have it."""
    value = flow.value(key, s)
    return us.measure(value, flow.units[key], key, 2 if key in ("gas", "liquid") else 1) if value is not None else ""


def place_labels(drawing: fs.Drawing, flow: fs.Flow, unit: bool = True) -> tuple[Label, ...]:
    """The places of the line with their pressure and temperature, the most important first. ``unit``: the
    production unit is drawn, and they go over it."""
    layout, out = drawing.layout, []
    past = 2.2 * float(drawing.radius.max())  # the casing
    for mark in sorted(layout.marks, key=lambda m: PRIORITY.index(m.kind)):
        on_land = layout.place == fs.LAND and mark.kind in (fs.HEAD, fs.TOP)
        name = mark.name or tr(f"results.scene.mark.{mark.kind}{'.land' if on_land else ''}")
        in_well = layout.well is not None and layout.well[0] <= mark.s <= layout.well[1] and mark.kind != fs.HEAD
        out.append(Label(drawing.at(mark.s), name, shown_value(flow, "pressure", mark.s),
                         shown_value(flow, "temperature", mark.s), RIGHT if in_well else ABOVE, drawing.over(mark, unit),
                         past))
    return tuple(out)


def rock_name(rock: str) -> str:
    return tr(f"results.scene.rock.{rock}")


def rock_note(layout: fs.Layout) -> str:
    """The formations of the model, from the top: the rock chosen for each, and the properties that chose it."""
    lines = []
    for bed in layout.beds:
        k, rho = bed.formation.conductivity, bed.formation.density
        known = ([us.measure(k, "W/(m.K)", "conductivity", 2)] if k is not None else []) + (
            [us.measure(rho, "kg/m3", "density", 0)] if rho is not None else [])
        lines.append(" · ".join([rock_name(bed.rock), *known]))
    return "\n".join(dict.fromkeys(lines)) or tr("results.scene.rock.none")


def readout(flow: fs.Flow, s: float, layout: fs.Layout | None = None) -> list[str]:
    """What the results say at the measured length ``s``, for the pointer, and the diameter there."""
    pattern, holdup = flow.pattern_at(s), flow.value("holdup", s)
    lines = [" · ".join([us.measure(s, "m", "length", 1)] + ([fp.name(pattern)] if pattern is not None else []))]
    if holdup is not None:
        lines.append(tr("results.scene.holdup", value=f"{holdup:.2f}"))
    if layout is not None and layout.from_model:
        lines.append(tr("results.scene.diameter", value=us.measure(layout.diameter_at(s), "m", "diameter", 4)))
    pressure, temperature, gas, liquid = (shown_value(flow, k, s) for k in ("pressure", "temperature", "gas", "liquid"))
    if pressure or temperature:
        lines.append(" · ".join(text for text in (pressure, temperature) if text))
    if gas and liquid:
        lines.append(tr("results.scene.velocities", gas=gas, liquid=liquid))
    return lines


def part_of(layout: fs.Layout, view: str) -> tuple[float, float] | None:
    """The part of the line a view (``VIEWS``) goes to, if there is one."""
    return {"well": layout.well, "line": layout.lying, "riser": layout.riser}[view]


# ---------------------------------------------------------------- the view


class Message(QLabel):
    """A line of text that takes no room while there is nothing to say."""

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API
        super().setText(text)
        self.setVisible(bool(text))


class FlowSceneView(UnitAware, Retranslatable, QWidget):
    def __init__(self, page: ResultsWorkspace):
        super().__init__()
        self.page = page
        self._request = self._load = 0
        self.found: Found | None = None
        self.flow: fs.Flow | None = None  # at the instant shown
        prefs = services().prefs
        self.status = Message(self, objectName="muted")
        self.status.setWordWrap(True)
        self.time = TimeBar(prefs)
        self.follow = SliderFollow(self.draw)
        self.time.moved.connect(self.follow.moved)
        self.canvas = SceneCanvas()
        self.canvas.describe = lambda s: readout(
            self.flow, s, self.found.layout if self.found is not None else None) if self.flow is not None else []
        self.canvas.playPressed.connect(self.time.toggle)
        self.canvas.drawerChosen.connect(self._drawer_chosen)
        self.canvas.menuFilled.connect(self._fill_menu)
        self.legend = PatternLegendBar()
        self.scene_panel = Panel("")
        self.scene_panel.header.hide()
        body = self.scene_panel.body_layout
        body.setContentsMargins(0, 6, 0, 0)
        body.addWidget(self.time)
        body.addWidget(self.canvas, 1)
        body.addWidget(self.legend)
        self.controls_panel = Panel(tr("results.controls"))
        self.controls_panel.setMinimumWidth(260)
        self._controls(prefs)
        self.split = PaneSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(self.scene_panel)
        self.split.add_pane("controls", self.controls_panel, 0, scroll=True)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([900, 290])
        remember_panes(self.split, prefs, f"results.{type(self).__name__}.split")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(self.status)
        lay.addWidget(self.split, 1)
        self._parts_changed()
        self.retranslate()

    def _controls(self, prefs: pref.Preferences) -> None:
        self.case_label, self.view_label, self.parts_label, self.hint = (QLabel(objectName="muted") for _ in range(4))
        self.simple_note = Message(self, objectName="muted")
        for label in (self.simple_note, self.hint):
            label.setWordWrap(True)
        self.cases = ElidingComboBox(self)
        self.cases.currentIndexChanged.connect(lambda _i: self._read())
        self.case_label.setBuddy(self.cases)
        self.thickness = RatioSlider(thickness_text)
        self.thickness.changed.connect(self.rebuild)
        self.ratio = RatioSlider(ratio_text)
        self.ratio.changed.connect(self._ratio_changed)
        self.view_buttons = {view: QPushButton() for view in ("overview", *VIEWS)}
        views = QWidget()
        row = FlowLayout(views)
        row.setContentsMargins(0, 0, 0, 0)
        for view, button in self.view_buttons.items():
            button.clicked.connect(partial(self.go, view))
            row.addWidget(button)
        self.parts = {key: QCheckBox() for key in (
            pref.RESULTS_3D_UNIT, pref.RESULTS_3D_WATER, pref.RESULTS_3D_FORMATION, pref.RESULTS_3D_LABELS,
            pref.RESULTS_3D_MOVEMENT)}
        for key, part in self.parts.items():
            part.setChecked(prefs.get(key))
            part.toggled.connect(self._parts_changed)
        self.rock_label = QLabel(objectName="muted")
        self.rock_note = Message(self, objectName="muted")  # why the automatic one is what it is
        self.rock_note.setWordWrap(True)
        self.rocks = ElidingComboBox(self)  # stays for the next cases, as the ratios do
        for rock in ("", *lithology.ROCKS):
            self.rocks.addItem("", rock)
        self.rocks.currentIndexChanged.connect(lambda _i: self.rebuild())
        self.rock_label.setBuddy(self.rocks)
        self.simple = QCheckBox()
        self.simple.setChecked(prefs.get(pref.RESULTS_3D_DRAWING) == drawer.SIMPLE)
        self.simple.clicked.connect(self._simple_clicked)
        self.image_btn = QPushButton(icons.icon("image"), "")
        self.image_btn.clicked.connect(self.save_image)
        lay = self.controls_panel.body_layout
        lay.setContentsMargins(12, 8, 12, 12)
        lay.setSpacing(16)
        case_row = QHBoxLayout()
        case_row.addWidget(self.case_label)
        case_row.addWidget(self.cases, 1)
        lay.addLayout(case_row)
        for group in ((self.thickness,), (self.ratio,), (self.view_label, views),
                      (self.parts_label, *self.parts.values(), self.simple, self.simple_note),
                      (self.rock_label, self.rocks, self.rock_note), (self.hint,)):
            column = QVBoxLayout()
            column.setSpacing(8)
            for w in group:
                column.addWidget(w)
            lay.addLayout(column)
        lay.addStretch(1)
        lay.addWidget(self.image_btn)

    # ---- the case

    def reload(self) -> None:
        """The cases checked, those with profiles of the production line in the list."""
        cases = [c for c in self.page.results.selected() if c.of("profile", LINE)]
        current = self.cases.currentData()
        self.cases.blockSignals(True)
        self.cases.clear()
        for case in cases:
            self.cases.addItem(self.page.case_name(case), case.key)
        self.cases.setCurrentIndex(max(0, self.cases.findData(current)) if cases else -1)
        self.cases.blockSignals(False)
        for w in (self.case_label, self.cases):
            w.setVisible(len(cases) > 1)
        self._read()

    def _read(self) -> None:
        self._load += 1
        req, key = self._load, self.cases.currentData()
        case = next((c for c in self.page.results.selected() if c.key == key), None)
        if case is None:
            self._show_case(None)
            return
        store, models = self.page.store, self.page.models
        if self.found is None or self.found.case.key != case.key:
            self.status.setText(tr("results.loading"))

        def done(found: Found | None, error: str = "") -> None:
            if req == self._load and alive(self):
                self._show_case(found, error)

        tasks.run(lambda: read_case(store, models, case), done, lambda e: done(None, str(e)), owner=self)

    def _show_case(self, found: Found | None, error: str = "") -> None:
        old, self.found = self.found, found
        self.time.set_times(found.profiles.times if found is not None else [])
        if found is None:
            self.status.setText(error or tr("results.noProfiles" if self.page.results.selected() else "results.noneSelected"))
            self.canvas.set_scene(None)
            self._set_legend(())
            self._sync()
            self.draw()
        elif old is None or old.layout != found.layout:
            self.ratio.set_range(fs.ratio_range(found.layout), fs.natural_ratio(found.layout))  # another line
            self._ratio_changed()
        else:  # the same line with other results: the scales and the camera stay
            self.draw()

    def _sync(self) -> None:
        """What can be used, for the line there is."""
        layout = self.found.layout if self.found is not None else None
        for view, button in self.view_buttons.items():
            button.setVisible(view == "overview" or (layout is not None and part_of(layout, view) is not None))
        for w in (self.thickness, self.ratio, self.rocks, *self.view_buttons.values(), self.image_btn):
            w.setEnabled(layout is not None)
        self._name_rocks()

    def _name_rocks(self) -> None:
        """The rocks to choose from; the automatic one says what it took for the model at hand."""
        layout = self.found.layout if self.found is not None else fs.Layout((0.0, 1.0), (0.0, 1.0), (0.0, 0.0), (0.1,))
        taken = dict.fromkeys([bed.rock for bed in layout.beds] or [lithology.DEFAULT])
        for i in range(self.rocks.count()):
            rock = self.rocks.itemData(i)
            self.rocks.setItemText(i, rock_name(rock) if rock else tr(
                "results.scene.rock.auto", rocks=", ".join(map(rock_name, taken))))
        self.rock_label.setText(tr("results.scene.rock"))
        self.rocks.setAccessibleName(tr("results.scene.rock"))
        self.rock_label.setToolTip(tr("results.scene.rock.tip"))
        self.rock_note.setToolTip(tr("results.scene.rock.tip"))
        self.rock_note.setText(rock_note(layout) if self.found is not None and not self.rocks.currentData() else "")

    # ---- the scales

    def _ratio_changed(self) -> None:
        """The lengths are drawn in another scale: the diameter follows them, unless the user chose its own."""
        if self.found is None:
            return
        layout, ratio = self.found.layout, self.ratio.value
        self.thickness.set_range(fs.thickness_range(layout, ratio), fs.natural_thickness(layout, ratio))
        self.rebuild()

    def rebuild(self) -> None:
        """The line and what is around it, with the ratios of the sliders."""
        if self.found is None:
            return
        drawing = fs.draw(self.found.layout, self.ratio.value, self.thickness.value)
        stage = fs.stage(drawing, self.rocks.currentData() or None)
        self.canvas.set_scene(Scene(drawing, stage, build(drawing, stage, scene_colors(tokens().name))))
        self._sync()
        self.draw()

    # ---- the instant

    def draw(self) -> None:
        self._request += 1
        req, wanted = self._request, self.time.time
        if self.found is None or wanted is None or self.canvas.scene is None:
            self.follow.drawing(req, reading=False)
            self.flow = None
            return
        if self.page.tabs.currentWidget() is self:
            self.page.timeline.canvas.set_cursor(wanted)
        picks = profile_picks({LINE: [(self.found.case, self.found.profiles)]}, wanted)
        show_instants(self, req, picks, self._show, notice=False)  # a line that comes and goes would move the picture

    def _show(self, datasets: list[dat.Dataset]) -> None:
        found, scene = self.found, self.canvas.scene
        if found is None or scene is None or not datasets:
            return
        ds = datasets[0]
        flow = fs.flow_of(ds, found.model.criteria, self.time.time or 0.0)
        if flow is None:  # an instant without cells: the picture stays as it was
            self.status.setText(tr("results.nothingToPlot"))
            return
        self.flow = flow
        self.canvas.set_flow(fs.stations(scene.drawing, flow, found.run.holdup),
                             place_labels(scene.drawing, flow, self.canvas.shown.unit),
                             PACE * fs.movement(flow, found.run))
        column = ds.column_index(fp.is_pattern_column)
        shown = [shown_patterns(self.page.case_name(found.case), found.model, ds, column)] if column >= 0 else []
        self._set_legend(fp.legend(shown))
        self.canvas.caption = self._caption()
        missing = [] if flow.patterns is not None else [tr("results.scene.noPattern")]
        unread = [note + "." for note in unread_notes(found.profiles.unread)]
        self.status.setText(" ".join(missing + ([] if found.layout.from_model else [tr("results.scene.noModel")])
                                     + unread))

    def _set_legend(self, blocks: tuple[fp.Block, ...]) -> None:
        self.legend.set_blocks(blocks)
        self.canvas.footer = self.legend.sheet  # under the exported picture too

    def _caption(self) -> str:
        parts = [self.cases.currentText()] if self.cases.count() > 1 else []
        parts += [f"t = {self.time.time:.1f} s"] if len(self.time.times) > 1 else []
        return " · ".join([*parts, tr("results.scene.caption", ratio=ratio_text(self.ratio.value),
                                      thickness=thickness_text(self.thickness.value))])

    # ---- the views and the options

    def go(self, view: str, _checked: bool = False) -> None:
        """See the whole scene (``overview``) or a part of the line closely (``VIEWS``)."""
        scene = self.canvas.scene
        part = part_of(scene.drawing.layout, view) if scene is not None and view in VIEWS else None
        if scene is None or part is None:
            self.canvas.look(None)
            return
        middle = int(np.argmin(np.abs(scene.drawing.s - (part[0] + part[1]) / 2)))
        self.canvas.look(scene.close_up(middle, *VIEWS[view]))

    def _parts_changed(self) -> None:
        for key, part in self.parts.items():
            services().prefs.set(key, part.isChecked())
        unit, water, formation, labels, moving = (part.isChecked() for part in self.parts.values())
        self.canvas.show_parts(Shown(unit, water, formation), labels, moving)
        self.apply_units()  # the labels go over the production unit, or right over the line

    def _simple_clicked(self, on: bool) -> None:
        services().prefs.set(pref.RESULTS_3D_DRAWING, drawer.SIMPLE if on else drawer.OPENGL)
        self.canvas.reopen()

    def _drawer_chosen(self) -> None:
        """The drawing in use, and why it is the simple one when that was not asked for."""
        if self.canvas.kept.drawer is None:
            return  # about a drawing already given up: the next one says its own
        why = self.canvas.why_simple
        self.simple.setChecked(bool(why))
        self.simple.setEnabled(why != drawer.MISSING)
        self.simple_note.setText(tr(f"results.scene.simple.{why}") if why in (drawer.CLOSED, drawer.MISSING) else "")

    def _fill_menu(self, menu: QMenu) -> None:
        if self.canvas.scene is None:
            return
        for view, button in self.view_buttons.items():
            if view != "overview" and not button.isHidden():
                menu.addAction(button.text(), partial(self.go, view))
        menu.addSeparator()
        menu.addAction(tr("plot.copyImage"), self.copy_image)
        menu.addAction(tr("plot.saveImage"), self.save_image)

    def copy_image(self) -> None:
        QGuiApplication.clipboard().setImage(self.canvas.export())
        report(self, tr("results.scene.copied"))

    def save_image(self) -> None:
        name = f"{self.found.case.path.name if self.found is not None else '3d'}.png"
        path, _ = QFileDialog.getSaveFileName(self, tr("plot.saveImage"), name, "PNG (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if not self.canvas.export().save(path):
            report(self, tr("plot.saveFailed", path=path))

    # ---- texts

    def apply_units(self) -> None:
        self._name_rocks()
        if self.flow is not None and self.canvas.scene is not None:
            self.canvas.labels = place_labels(self.canvas.scene.drawing, self.flow, self.canvas.shown.unit)
            self.canvas.redraw()

    def retranslate(self) -> None:
        self.controls_panel.set_title(tr("results.controls"))
        self.case_label.setText(tr("results.scene.case"))
        self.thickness.set_texts(tr("results.scene.thickness"), tr("results.scene.thickness.tip"))
        self.ratio.set_texts(tr("results.scene.ratio"), tr("results.scene.ratio.tip"))
        self.view_label.setText(tr("results.scene.view"))
        self.parts_label.setText(tr("results.scene.parts"))
        for view, button in self.view_buttons.items():
            button.setText(tr(f"results.scene.view.{view}"))
        names = ("unit", "water", "formation", "labels", "movement", "simple")
        for box, key in zip((*self.parts.values(), self.simple), names):
            box.setText(tr(f"results.scene.{key}"))
            box.setToolTip(tr(f"results.scene.{key}.tip"))
        self.hint.setText(tr("results.scene.hint"))
        self.image_btn.setText(tr("plot.saveImage"))
        self.canvas.setAccessibleName(tr("results.tab.flow3d"))
        self.canvas.setAccessibleDescription(tr("results.scene.hint"))
        self._drawer_chosen()
        self.canvas.caption = self._caption()
        self.apply_units()
