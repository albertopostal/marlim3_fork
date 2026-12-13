"""Resultados › Análise paramétrica: the cases of a parametric analysis (VFP) run, ``core.parametric``.

Chart: a result (bottomhole pressure, wellhead temperature) against one swept parameter (X), one curve per
combination of the values chosen for the other parameters. By default X is the liquid rate when it is swept
(else the first swept parameter), the next swept parameter draws all its values (the family of curves) and
the others hold their first value. Data: every case, with its parameters and results (failed cases empty).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLabel, QListWidget, QListWidgetItem, QWidget

from ..core import dat
from ..core import parametric as pm
from ..core.i18n import tr
from . import tasks
from .results_page import _ChartTab, _form
from .widgets import ElidingComboBox, alive

MAX_CURVES = 48  # more would hide each other; the rest wait for a narrower choice
LIST_ROWS = 4  # rows a value list shows before it scrolls


def as_dataset(table: pm.ParametricTable) -> dat.Dataset:
    """The table as a ``dat.Dataset``, so Dados shows it (and exports it as CSV) like any result file."""
    names = {"bhp": tr("parametric.result.bhp"), "wht": tr("parametric.result.wht"), "#": tr("parametric.case")}
    columns = [dat.Column(f"{names.get(n, n)} ({u})" if u and u != "-" else names.get(n, n), u, "")
               for n, u in table.columns()]
    ds = dat.Dataset(table.file, Path(table.file).name, "parametric", "unknown", columns, table.table_rows())
    ds.partial, ds.error = table.partial, table.error
    return ds


def default_x(table: pm.ParametricTable) -> int:
    """The liquid rate when it is swept (the X of a VFP curve), else the first swept parameter."""
    swept = [k for k, p in enumerate(table.parameters) if len(p.values) > 1]
    liquid = [k for k in swept if "liq" in dat.fold(table.parameters[k].name.rpartition(" · ")[2])]
    return (liquid or swept or [0])[0]


class ParametricView(_ChartTab):
    def __init__(self, page):
        super().__init__(page, legend_top=True)
        self.display.hide()  # one chart: Exibição (same chart or stacked) does not apply
        self.table: pm.ParametricTable | None = None
        self.lists: dict[int, QListWidget] = {}
        self.file = ElidingComboBox(self)  # several tables when cases are compared
        self.file.currentIndexChanged.connect(self._read)
        self.result = ElidingComboBox(self)
        self.result.currentIndexChanged.connect(self.draw)
        self.x_axis = ElidingComboBox(self)
        self.x_axis.currentIndexChanged.connect(self._x_changed)
        self.count = QLabel(objectName="muted")
        self.count.setWordWrap(True)
        self.labels: list[tuple[QLabel, str]] = []
        form = _form()
        for key, field in (("results.file", self.file), ("parametric.result", self.result),
                           ("parametric.x", self.x_axis)):
            label = QLabel(tr(key), objectName="muted")
            label.setBuddy(field)
            self.labels.append((label, key))
            form.addRow(label, field)
        self.controls.addLayout(form)
        self.curves_title = QLabel(tr("parametric.curves"), objectName="muted")
        self.curves_title.setWordWrap(True)
        self.controls.addWidget(self.curves_title)
        self.values_form = _form()
        self.values_host = QWidget()
        self.values_host.setLayout(self.values_form)
        self.controls.addWidget(self.values_host)
        self.controls.addWidget(self.count)
        self.controls.addWidget(self.markers)
        self.controls.addStretch(1)
        self.controls.addWidget(self.image_btn)
        self.retranslate()

    # ---- loading

    def reload(self) -> None:
        current = self.file.currentData()
        self.file.blockSignals(True)
        self.file.clear()
        for case in self.page.results.selected():
            for f in case.of("parametric"):
                self.file.addItem(f"{self.page.case_name(case)} · {f.name}", str(f))
        i = self.file.findData(current)
        self.file.setCurrentIndex(i if i >= 0 else 0)
        self.file.blockSignals(False)
        for label, key in self.labels:
            if key == "results.file":
                label.setVisible(self.file.count() > 1)
        self.file.setVisible(self.file.count() > 1)
        self._read()

    def _read(self) -> None:
        path = self.file.currentData()
        req = self.next_load()
        if not path:
            self.table = None
            self._fill()
            return

        def done(table: pm.ParametricTable) -> None:
            if req != self._load or not alive(self):  # ``_load``: the counter of ``next_load``
                return
            same = self.table is not None and [p.raw for p in self.table.parameters] == [
                p.raw for p in table.parameters]
            self.table = table
            self._fill(keep=same)

        tasks.run(lambda: pm.read(path), done, lambda e: self.status.setText(str(e)), owner=self)

    def _fill(self, keep: bool = False) -> None:
        """Result and X choices, and the value lists, for the table loaded (kept when its parameters are)."""
        table = self.table
        for combo in (self.result, self.x_axis):
            combo.blockSignals(True)
        result, x = self.result.currentData(), self.x_axis.currentData()
        self.result.clear()
        self.x_axis.clear()
        if table is not None:
            for key, unit in pm.RESULTS:
                if key in table.results:
                    self.result.addItem(f"{tr('parametric.result.' + key)} ({unit})", key)
            for k, p in enumerate(table.parameters):
                self.x_axis.addItem(f"{p.name} ({p.unit})" if p.unit and p.unit != "-" else p.name, k)
            self.result.setCurrentIndex(max(0, self.result.findData(result)) if keep else 0)
            wanted = x if keep and x is not None else default_x(table)
            self.x_axis.setCurrentIndex(max(0, self.x_axis.findData(wanted)))
        for combo in (self.result, self.x_axis):
            combo.blockSignals(False)
        self._value_lists(keep)
        self.details.set_dataset(as_dataset(table) if table is not None else None)
        self.draw()

    def _x_changed(self) -> None:
        self._value_lists(keep=True)
        self.draw()

    def _value_lists(self, keep: bool) -> None:
        """One check list per swept parameter other than X: its values drawn (the first one with all values)."""
        kept = {k: self.chosen_values(k) for k in self.lists} if keep else {}
        while self.values_form.rowCount():
            self.values_form.removeRow(0)
        self.lists = {}
        table, x = self.table, self.x_axis.currentData()
        if table is None or x is None:
            return
        family = True
        for k, p in enumerate(table.parameters):
            if k == x or len(p.values) < 2:
                continue
            lw = QListWidget()
            lw.setAccessibleName(p.name)
            wanted = kept.get(k) or (p.values if family else p.values[:1])
            family = False
            for v in p.values:
                item = QListWidgetItem(f"{v:g}")
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if v in wanted else Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, v)
                lw.addItem(item)
            lw.setMaximumHeight(lw.sizeHintForRow(0) * min(LIST_ROWS, len(p.values)) + 2 * lw.frameWidth() + 2)
            lw.itemChanged.connect(lambda _i: self.draw())
            unit = f" ({p.unit})" if p.unit and p.unit != "-" else ""
            label = QLabel(p.name + unit, objectName="muted")
            label.setWordWrap(True)
            label.setBuddy(lw)
            self.values_form.addRow(label, lw)
            self.lists[k] = lw
        self.values_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.curves_title.setVisible(bool(self.lists))

    def chosen_values(self, k: int) -> list[float]:
        lw = self.lists[k]
        return [lw.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lw.count())
                if lw.item(i).checkState() == Qt.CheckState.Checked]

    # ---- drawing

    def draw(self) -> None:
        table, x, result = self.table, self.x_axis.currentData(), self.result.currentData()
        if table is None or x is None or result is None:
            self.reset_plots()
            error = table.error if table is not None else None
            self.status.setText(tr("parametric.none") if not self.file.count() else error or "")
            self.count.setText("")
            self.finish_plots()
            return
        p = table.parameters[x]
        self.reset_plots(p.name, p.unit if p.unit != "-" else "")
        chosen = {k: self.chosen_values(k) for k in self.lists}
        curves = pm.curves(table, x, result, chosen)
        unit = dict(pm.RESULTS)[result]
        varying = {k for k, values in chosen.items() if len(values) > 1}  # the legend names only these
        for n, curve in enumerate(curves[:MAX_CURVES]):
            style = self.curve_style(n, None, 0, False)
            label = pm.curve_label(table, curve, only=varying)
            self.plot.add_curve(curve.xs, curve.ys, unit, label or tr("parametric.result." + result), style.color,
                                dashed=style.dash, symbol=self.symbol() or style.symbol)
        self.plot.getPlotItem().setLabel("left", tr("parametric.result." + result), units=unit)
        self.finish_plots()
        failed = sum(table.failed)
        bits = [tr("parametric.cases", count=table.cases, format=table.format or "—")]
        if failed:
            bits.append(tr("parametric.failed", count=failed))
        if table.partial or table.error:
            bits.append(tr("results.partial", rows=1) if table.partial else str(table.error))
        self.status.setText(" · ".join(bits))
        shown = min(len(curves), MAX_CURVES)
        self.count.setText(tr("parametric.curveCount", count=shown) if len(curves) <= MAX_CURVES
                           else tr("parametric.tooMany", count=len(curves), shown=MAX_CURVES))

    def retranslate(self) -> None:
        super().retranslate()
        for label, key in self.labels:
            label.setText(tr(key))
        self.curves_title.setText(tr("parametric.curves"))
        if self.table is not None:
            self._fill(keep=True)


__all__ = ["ParametricView", "as_dataset", "default_x"]
