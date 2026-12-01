"""Tramo › XY (spec §6.2, §6.4, §6.5): controls, projections, colouring, ambient chart, PNG/SVG."""

from __future__ import annotations

import math
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ...core import ambient, geometry
from ...core.i18n import tr
from ..charts import MultiAxisPlot
from ..overview.xy_view import XYOptions, XYPanel
from ..plotting import save_image_dialog, submenu
from ..widgets import FlowLayout, LazyRefresh, Panel, PaneSplitter

_AXIS_COLORS = ("#e8915c", "#4c9be8", "#5cc489", "#e76f8a", "#a98be8", "#3fc1c9", "#f2b134", "#9aa5b1", "#c47fd6")


def _pair(label: QLabel, field: QWidget) -> QWidget:
    """A label and its field, kept on the same line when the bar wraps."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(label)
    lay.addWidget(field)
    return w


class AmbientChart(LazyRefresh, Panel):
    """Second chart, always against measured length, one Y axis per unit (service dashed)."""

    def __init__(self, controller, parent: QWidget | None = None):
        super().__init__(tr("ambient.title"), parent)
        self.controller = controller
        self.selected = set(ambient.DEFAULT_SELECTION)
        self.boxes: dict[str, QCheckBox] = {}
        box_row = QWidget()
        bl = FlowLayout(box_row)
        bl.setContentsMargins(8, 4, 8, 0)
        for key in ambient.AMBIENT_FIELDS + ambient.WALL_FIELDS:
            cb = QCheckBox(tr("ambient." + key))
            cb.setChecked(key in self.selected)
            cb.toggled.connect(lambda on, k=key: self._toggle(k, on))
            self.boxes[key] = cb
            bl.addWidget(cb)
        self.export_btn = QPushButton(tr("export.image"))
        self.export_btn.clicked.connect(lambda: save_image_dialog(self, self.plot.getPlotItem(), "ambiente.png"))
        bl.add_trailing(self.export_btn)
        self.plot = MultiAxisPlot(export_name="ambiente")
        self.note = QLabel(objectName="muted")
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(8, 0, 8, 8)
        lay.addWidget(box_row)
        lay.addWidget(self.plot, 1)
        lay.addWidget(self.note)
        self.body_layout.addWidget(content)

    def apply_theme(self) -> None:
        self.plot.apply_theme()

    def _toggle(self, key: str, on: bool) -> None:
        (self.selected.add if on else self.selected.discard)(key)
        self.rebuild()

    def rebuild(self) -> None:
        self.request_refresh()

    def refresh(self) -> None:
        self.plot.reset(tr("xy.axis.md"), "m")
        self.note.setText("")
        c = self.controller
        value = c.value if c.has_document and c.doc.visual_ok else None
        if not isinstance(value, dict):
            return
        prod = geometry.build_line(value, geometry.PRODUCTION)
        serv = geometry.build_line(value, geometry.SERVICE)
        issues = []
        keys = [k for k in ambient.AMBIENT_FIELDS + ambient.WALL_FIELDS if k in self.selected]
        for n, key in enumerate(keys):
            color = _AXIS_COLORS[n % len(_AXIS_COLORS)]
            for line in (prod, serv):
                if not line.usable:
                    continue
                s = ambient.series(line, key)
                issues += s.issues
                if not any(not math.isnan(v) for v in s.values):
                    continue
                name = f"{tr('ambient.' + key)} · {tr('xy.production') if line is prod else tr('xy.service')}"
                self.plot.add_curve(s.s, s.values, ambient.UNITS.get(key, ""), name, color, dashed=line is serv)
        self.plot.finish()
        if issues:
            self.note.setText("⚠ " + "; ".join(issues[:4]))


class FullXYView(QWidget):
    """XY with its controls above the plot, and the ambient chart below; both panes collapse."""

    def __init__(self, controller, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.options = XYOptions()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        b = FlowLayout(bar)
        b.setContentsMargins(8, 4, 8, 0)
        self.prod_cb = QCheckBox(tr("xy.production"), checked=True)
        self.serv_cb = QCheckBox(tr("xy.service"), checked=True)
        self.projection = QComboBox()
        for key in ("xy", "md", "tvd"):
            self.projection.addItem(tr("xy.proj." + key), key)
        self.xref = QDoubleSpinBox(minimum=-1e9, maximum=1e9, decimals=3, prefix="Xref ")
        self.yref = QDoubleSpinBox(minimum=-1e9, maximum=1e9, decimals=3, prefix="Yref ")
        self.mirror_cb = QCheckBox(tr("xy.mirror"))
        self.cells_cb = QCheckBox(tr("xy.cells"))
        self.equal_cb = QCheckBox(tr("xy.equal"))
        self.color = QComboBox()
        for key in ("line", "section", "temperature", "roughness", "diameter"):
            self.color.addItem(tr("xy.color." + key), key)
        self.export_btn = QPushButton(tr("export.image"))
        for w in (self.prod_cb, self.serv_cb, _pair(QLabel(tr("xy.projection")), self.projection), self.xref,
                  self.yref, self.mirror_cb, self.cells_cb, self.equal_cb, _pair(QLabel(tr("xy.colorBy")), self.color)):
            b.addWidget(w)
        b.add_trailing(self.export_btn)
        self.xy = XYPanel(controller, options=self.options)
        self.xy.body_layout.insertWidget(0, bar)
        self.bar = bar
        self.ambient = AmbientChart(controller)
        self.split = PaneSplitter(Qt.Vertical)
        self.split.add_pane("xy", self.xy, 3)
        self.split.add_pane("ambient", self.ambient, 2)
        lay.addWidget(self.split, 1)
        for w in (self.prod_cb, self.serv_cb, self.mirror_cb, self.cells_cb, self.equal_cb):
            w.toggled.connect(self._changed)
        for w in (self.projection, self.color):
            w.currentIndexChanged.connect(self._changed)
        for w in (self.xref, self.yref):
            w.valueChanged.connect(self._changed)
        self.export_btn.clicked.connect(lambda: save_image_dialog(self, self.xy.plot.getPlotItem(), "xy.png"))
        controller.changed.connect(self.ambient.rebuild)
        self.xy.plot.add_menu_extender(self._extend_menu)
        self._changed()

    def _extend_menu(self, menu, _scene_pos) -> None:
        """Projeção, Coloração and the cell boundaries, the same choices as the bar above."""
        for title_key, combo in (("xy.projection", self.projection), ("xy.colorBy", self.color)):
            sub = submenu(menu, tr(title_key).rstrip(": "))
            for i in range(combo.count()):
                a = sub.addAction(combo.itemText(i), lambda i=i, c=combo: c.setCurrentIndex(i))
                a.setCheckable(True)
                a.setChecked(i == combo.currentIndex())
        cells = menu.addAction(tr("xy.cells"), lambda: self.cells_cb.toggle())
        cells.setCheckable(True)
        cells.setChecked(self.cells_cb.isChecked())

    def apply_theme(self) -> None:
        self.xy.apply_theme()
        self.ambient.apply_theme()
        self.ambient.rebuild()

    def _changed(self, *_a) -> None:
        tvd = self.projection.currentData() == "tvd"
        self.xref.setVisible(tvd)
        self.yref.setVisible(tvd)
        self.options = replace(
            self.options, show_production=self.prod_cb.isChecked(), show_service=self.serv_cb.isChecked(),
            projection=self.projection.currentData(), xref=self.xref.value(), yref=self.yref.value(),
            mirror_service=self.mirror_cb.isChecked(), cell_bounds=self.cells_cb.isChecked(),
            equal_scale=self.equal_cb.isChecked(), color=self.color.currentData())
        self.xy.color_note = ""
        self.xy.set_options(self.options)
        self.ambient.rebuild()
