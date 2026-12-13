"""Units shown by the interface: Preferências › Unidades, and every view that shows or takes a value.

Run: ``QT_QPA_PLATFORM=offscreen uv run pytest tests/test_ui_units.py``
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

from marlim3_ui.app import preferences as pref  # noqa: E402
from marlim3_ui.app.preferences import Preferences  # noqa: E402
from marlim3_ui.core import unit_system as us  # noqa: E402
from marlim3_ui.ui import unit_prefs  # noqa: E402
from marlim3_ui.ui.live import UnitAware  # noqa: E402


class Probe(UnitAware, QWidget):
    def __init__(self):
        super().__init__()
        self.heard = 0

    def apply_units(self) -> None:
        self.heard += 1


@pytest.fixture
def prefs(tmp_path):
    yield Preferences(QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat))
    us.set_current(us.UnitSystem())  # the next test starts as the engine


def test_the_units_card_saves_the_system_makes_it_current_and_tells_every_widget(prefs, qtbot):
    card = unit_prefs.UnitsCard(prefs)
    probe = Probe()
    qtbot.addWidget(card)
    qtbot.addWidget(probe)
    assert card.preset.currentData() == us.ENGINE and not us.current().converts
    card.preset.setCurrentIndex(card.preset.findData(us.SI))
    assert prefs.get(pref.UNIT_SYSTEM) == us.SI and us.current().shown("kgf/cm2") == "bar"
    assert probe.heard == 1
    pressure = card.combos["pressure"]
    assert pressure.itemText(0).endswith("(bar)")  # the preset's unit, named
    pressure.setCurrentIndex(pressure.findData("psi"))
    assert prefs.get(pref.UNIT_OVERRIDES) == ["pressure=psi"] and us.current().shown("kgf/cm2") == "psi"
    assert probe.heard == 2
    again = unit_prefs.load(prefs)  # the next start
    assert again == us.UnitSystem(us.SI, {"pressure": "psi"})


def test_saved_overrides_of_unknown_quantities_or_units_are_ignored(prefs):
    prefs.set(pref.UNIT_OVERRIDES, ["pressure=m", "nothing=bar", "temperature=F"])
    assert unit_prefs.read(prefs) == us.UnitSystem(us.ENGINE, {"temperature": "F"})
