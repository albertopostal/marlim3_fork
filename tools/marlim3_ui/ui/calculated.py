"""The calculated variables of Resultados (``core.calculated``): the hydrate curve they use, the window where the user
writes calculations, and how a workspace gets them.

Both are in Opções of Tendências and Perfis. The hydrate curve is one for the whole program: the one chosen here is the
one Perfis pT draws.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from ..app import preferences as pref
from ..app.services import RESULTS, services
from ..core import calculated as calc
from ..core import dat
from ..core import library as lib
from ..core import unit_system as us
from ..core import units
from ..core.i18n import tr
from . import icons
from .components.icon_label import IconLabel
from .components.number_field import DecimalBox
from .components.search_field import SearchField
from .library_page import default_library
from .live import Retranslatable, UnitAware
from .widgets import ElidingComboBox

if TYPE_CHECKING:
    from .results_page import ResultsWorkspace

NAME = Qt.ItemDataRole.UserRole
DIFFERENCE = "delta T"  # tells ``core.unit_system`` a difference from a temperature
FLOORS = (-500.0, 0.0)  # °C: what the lowest subcooling can be


def library_folder() -> Path:
    value = services().prefs.get(pref.LIBRARY_FOLDER)
    return Path(value) if value else default_library()


def fill_hydrates(combo: ElidingComboBox) -> None:
    """The hydrate curves of the library in ``combo``, the one in use chosen."""
    combo.blockSignals(True)
    combo.clear()
    combo.addItem(tr("results.pt.hydrateNone"), "")
    for path in lib.profile_files(library_folder(), "hydrate"):
        combo.addItem(path.stem, str(path))
    combo.setCurrentIndex(max(0, combo.findData(services().prefs.get(pref.RESULTS_PT_HYDRATE))))
    combo.blockSignals(False)


def refresh_calculator(ws: ResultsWorkspace) -> None:
    """Give ``ws`` the calculations in use and the hydrate envelope chosen, read again from the library."""
    problems: list[str] = []
    own: tuple[calc.Calculation, ...] = ()
    envelope: tuple[tuple[float, float], ...] = ()
    try:
        own = calc.load(library_folder())
    except (OSError, ValueError) as e:
        problems.append(str(e))
    path = services().prefs.get(pref.RESULTS_PT_HYDRATE)
    if path:
        try:
            envelope = tuple(lib.load_profile(Path(path)).points())
        except (OSError, ValueError) as e:
            problems.append(tr("results.pt.hydrateError", error=str(e)))
    titles = {dat.fold(c.title) for c in own}  # written before the interface brought one with its name: it stays
    brought = [c for c in calc.BUILT_INS if dat.fold(c.title) not in titles]
    ws.store.calculator = calc.Calculator((*brought, *own), envelope,
                                          services().prefs.get(pref.RESULTS_SUBCOOLING_FLOOR))
    ws.calculator_problem = "; ".join(problems)


def notes(ws: ResultsWorkspace, drawn: Iterable[tuple[str, dat.Dataset]]) -> list[str]:
    """What is missing for the calculated variables among ``drawn`` (column, its file)."""
    out = [ws.calculator_problem] if ws.calculator_problem else []
    calculator = ws.store.calculator
    for name, ds in drawn:
        found = calculator.of(name)
        if found is None or not found.uses_envelope:
            continue
        if len(calculator.envelope) < 2:
            return [*out, tr("results.calc.noHydrate")]
        if calculator.outside(ds):
            pressures = [p for _t, p in calculator.envelope]
            return [*out, tr("results.calc.outside", low=f"{min(pressures):g}", high=f"{max(pressures):g}")]
    return out


class CalculatedOptions(Retranslatable, UnitAware, QWidget):
    """The rows of Opções: the hydrate curve, the lowest subcooling, and the button that opens the calculations."""

    changed = Signal()

    def __init__(self, names: Callable[[], list[str]], parent: QWidget | None = None):
        super().__init__(parent)
        self.names = names  # the variables of the results open
        self.label = QLabel(objectName="muted")
        self.hydrate = ElidingComboBox(self)
        self.hydrate.currentIndexChanged.connect(self._chosen)
        self.label.setBuddy(self.hydrate)
        self.floor_label = QLabel(objectName="muted")
        self.floor = DecimalBox(self)  # a difference of temperatures, in the unit shown; saved in °C
        self.floor.setDecimals(1)
        self.floor.setKeyboardTracking(False)  # once typed, not at each key
        self.floor.valueChanged.connect(self._floor_changed)
        self.floor_label.setBuddy(self.floor)
        self.button = QPushButton()
        self.button.clicked.connect(self.edit)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for w in (self.label, self.hydrate, self.floor_label, self.floor, self.button):
            lay.addWidget(w)
        self.fill()
        self.retranslate()

    def fill(self) -> None:
        """The curves in the library, and what is chosen, maybe in another view; the units may have changed too."""
        fill_hydrates(self.hydrate)
        self.floor.blockSignals(True)
        self.floor.setRange(*(us.display_value(t, "C", DIFFERENCE) for t in FLOORS))
        self.floor.setSuffix(" " + units.label(us.current().display_unit("C", DIFFERENCE) or "C"))
        self.floor.setValue(us.display_value(services().prefs.get(pref.RESULTS_SUBCOOLING_FLOOR), "C", DIFFERENCE))
        self.floor.blockSignals(False)

    def apply_units(self) -> None:
        self.fill()

    def _floor_changed(self, value: float) -> None:
        floor = us.engine_number(repr(value), "C", DIFFERENCE)
        if floor is not None:
            services().prefs.set(pref.RESULTS_SUBCOOLING_FLOOR, float(floor))
            self.changed.emit()

    def _chosen(self, _i: int) -> None:
        services().prefs.set(pref.RESULTS_PT_HYDRATE, self.hydrate.currentData() or "")
        self.changed.emit()

    def edit(self) -> None:
        try:
            own = calc.load(library_folder())
        except (OSError, ValueError) as e:  # never written over: the user puts it right first
            services().problem.emit(RESULTS, str(e))
            return
        dialog = CalculationsDialog(own, self.names(), self.window())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            calc.save(library_folder(), dialog.calculations())
        except OSError as e:
            services().problem.emit(RESULTS, str(e))
            return
        self.changed.emit()

    def retranslate(self) -> None:
        self.label.setText(tr("results.pt.hydrate"))
        self.hydrate.setToolTip(tr("results.calc.hydrate.tip"))
        if self.hydrate.count():
            self.hydrate.setItemText(0, tr("results.pt.hydrateNone"))
        self.floor_label.setText(tr("results.calc.floor"))
        self.floor.setToolTip(tr("results.calc.floor.tip"))
        self.button.setText(tr("results.calc.edit"))
        self.button.setToolTip(tr("results.calc.edit.tip"))


class CalculationsDialog(QDialog):
    """The calculations: those of the interface, to be read, and those of the user, to be changed."""

    def __init__(self, own: Iterable[calc.Calculation], names: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("results.calc.title"))
        self.resize(920, 680)
        self.rows = [*calc.BUILT_INS, *own]
        self.known = {calc.key_of(dat.variable_name(dat.make_column(name))) for name in names}
        if names:  # in every file, and in no list
            self.known |= {calc.key_of("Length"), calc.key_of("Time")}
        self.list = QListWidget()
        self.list.setAccessibleName(tr("results.calc.title"))
        self.list.currentRowChanged.connect(self._show)
        self.add_btn = QPushButton(icons.icon("add"), tr("results.calc.add"), clicked=self.add)
        self.copy_btn = QPushButton(tr("results.calc.copy"), clicked=self.copy)
        self.remove_btn = QPushButton(icons.icon("remove"), tr("results.calc.remove"), clicked=self.remove)
        buttons = QHBoxLayout()
        for b in (self.add_btn, self.copy_btn, self.remove_btn):
            buttons.addWidget(b)
        left = QVBoxLayout()
        left.addWidget(self.list, 1)
        left.addLayout(buttons)

        self.name, self.unit = QLineEdit(), QLineEdit()
        self.unit.setPlaceholderText(tr("results.calc.unit.hint"))
        self.expression = QPlainTextEdit()
        self.expression.setTabChangesFocus(True)
        self.expression.setFixedHeight(92)
        for field, key in ((self.name, "name"), (self.unit, "unit"), (self.expression, "expression")):
            field.setAccessibleName(tr(f"results.calc.{key}"))
            field.textChanged.connect(self._changed)
        self.unit.setToolTip(tr("results.calc.unit.tip"))
        form = QFormLayout()
        form.addRow(tr("results.calc.name"), self.name)
        form.addRow(tr("results.calc.unit"), self.unit)
        form.addRow(tr("results.calc.expression"), self.expression)
        self.said = IconLabel(wrap=True)
        self.help = QLabel(tr("results.calc.help"), objectName="muted")
        self.help.setTextFormat(Qt.TextFormat.PlainText)
        self.help.setWordWrap(True)
        self.filter = SearchField(tr("results.filterVariables"))
        self.filter.textChanged.connect(self._filter)
        self.variables = QListWidget()
        self.variables.setAccessibleName(tr("results.variables"))
        self.variables.setToolTip(tr("results.calc.insert.tip"))
        self.variables.itemActivated.connect(self.insert)
        for name in names:
            column = dat.make_column(name)
            item = QListWidgetItem(name)
            item.setData(NAME, dat.variable_name(column))
            self.variables.addItem(item)
        self.variables_label = QLabel(tr("results.calc.variables" if names else "results.calc.noVariables"),
                                      objectName="muted")
        self.variables_label.setWordWrap(True)
        right = QVBoxLayout()
        right.addLayout(form)
        right.addWidget(self.said)
        right.addWidget(self.help)
        right.addWidget(self.variables_label)
        right.addWidget(self.filter)
        right.addWidget(self.variables, 1)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left, 2)
        body.addLayout(right, 3)
        self.box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.box.accepted.connect(self.accept)
        self.box.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addLayout(body, 1)
        lay.addWidget(self.box)
        for row in self.rows:
            self.list.addItem(row.title)
        self.list.setCurrentRow(len(self.rows) - 1)

    def calculations(self) -> list[calc.Calculation]:
        return [row for row in self.rows if not row.key]

    # ---- the list

    def _add(self, row: calc.Calculation) -> None:
        self.rows.append(row)
        self.list.addItem(row.title)
        self.list.setCurrentRow(len(self.rows) - 1)
        self.name.setFocus()
        self.name.selectAll()

    def _free(self, name: str) -> str:
        taken = {dat.fold(row.title) for row in self.rows}
        n, out = 2, name
        while dat.fold(calc.MARK + out) in taken:
            n, out = n + 1, f"{name} {n}"
        return out

    def add(self, *_a: Any) -> None:
        self._add(calc.Calculation(self._free(tr("results.calc.new")), "", ""))

    def copy(self, *_a: Any) -> None:
        row = self.rows[self.list.currentRow()]
        self._add(replace(row, name=self._free(row.title.removeprefix(calc.MARK)), key=""))

    def remove(self, *_a: Any) -> None:
        i = self.list.currentRow()
        if i >= 0 and not self.rows[i].key:
            del self.rows[i]
            self.list.takeItem(i)

    def _show(self, i: int) -> None:
        if not 0 <= i < len(self.rows):
            return
        row = self.rows[i]
        for field in (self.name, self.unit, self.expression):
            field.blockSignals(True)
            field.setReadOnly(bool(row.key))
        self.name.setText(row.title.removeprefix(calc.MARK))
        self.unit.setText(row.unit)
        self.expression.setPlainText(row.expression)
        for field in (self.name, self.unit, self.expression):
            field.blockSignals(False)
        self.remove_btn.setEnabled(not row.key)
        self.variables.setEnabled(not row.key)
        self._say(i)

    # ---- the one shown

    def _changed(self, *_a: Any) -> None:
        i = self.list.currentRow()
        if i < 0 or self.rows[i].key:
            return
        self.rows[i] = calc.Calculation(self.name.text(), self.unit.text(), self.expression.toPlainText())
        self.list.item(i).setText(self.rows[i].title)
        self._say(i)

    def problem(self, i: int) -> str:
        """Why the calculation of row ``i`` cannot be used."""
        return "" if self.rows[i].key else calc.problem(self.rows[i], [
            row for k, row in enumerate(self.rows) if k != i and not row.key])

    def _say(self, i: int) -> None:
        """What is wrong with the one shown, or what the results open do not have for it."""
        problem = self.problem(i)
        if problem:
            self.said.set_message("error", problem)
            return
        unknown = [v for v in calc.read(self.rows[i].expression).variables if calc.key_of(v) not in self.known]
        if unknown and self.known and self.rows[i].key:
            self.said.set_message("warning", tr("results.calc.unrecorded", names=", ".join(f"[{v}]" for v in unknown)))
        elif self.rows[i].key:
            self.said.set_message("info", tr("results.calc.builtIn"))
        elif unknown and self.known:
            self.said.set_message("warning", tr("results.calc.unknown", names=", ".join(f"[{v}]" for v in unknown)))
        else:
            self.said.set_message("success", tr("results.calc.good"))

    def _filter(self, text: str) -> None:
        words = text.casefold().split()
        for i in range(self.variables.count()):
            item = self.variables.item(i)
            item.setHidden(not all(w in item.text().casefold() for w in words))

    def insert(self, item: QListWidgetItem) -> None:
        """The variable, between brackets, where the cursor is."""
        cursor: QTextCursor = self.expression.textCursor()
        cursor.insertText(f"[{item.data(NAME)}]")
        self.expression.setFocus()

    def accept(self) -> None:
        for i in range(len(self.rows)):  # the first that cannot be used is shown instead of saving
            if self.problem(i):
                self.list.setCurrentRow(i)
                return
        super().accept()
