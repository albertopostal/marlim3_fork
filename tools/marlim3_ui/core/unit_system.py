"""The units the interface shows: the engine reads and writes fixed units; the interface converts.

The model file, the files handed to the engine and the engine's results stay in the engine's units (each
input's unit is the ``unit`` of its schema entry; each result column carries its own). Between them and the
screen sits one ``UnitSystem``: a **preset** (``engine``: every value as the engine has it; ``si``: metric;
``field``: oilfield units) and per-quantity **overrides** (pressure in bar, everything else SI…).

* A value is shown converted (``to_display``) and converted back only when it is edited (``from_display``),
  so untouched values keep the file's exact text; a converted value is tidied to 12 significant digits.
* A typed value may carry its own unit (``parse``: ``"10 bar"``, ``"50 °F"``), converted from it.
* ``sm3/d`` measures liquid and gas alike: the quantity follows the name of what it measures (``hint``).
* Pressures are absolute. Units the engine uses with no common alternative (a valve's Cv, ppm, a salinity)
  are shown as they are.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import units

# quantity -> its family of units (``core.units.FAMILIES``); the order of the Preferences table
QUANTITIES: dict[str, str] = {
    "length": "length", "pressure": "pressure", "temperature": "temperature", "time": "time",
    "velocity": "velocity", "massflow": "massflow", "volflow": "volflow", "stdliquid": "stdflow",
    "stdgas": "stdflow", "gor": "gor", "fraction": "fraction", "density": "density", "viscosity": "viscosity",
    "power": "power", "frequency": "frequency", "angle": "angle", "volume": "volume", "mass": "mass",
    "gradient": "gradient", "conductivity": "conductivity", "specificheat": "specificheat",
    "expansion": "expansion", "compressibility": "compressibility", "productivity": "productivity",
    "surfacetension": "surfacetension", "permeability": "permeability",
}
ENGINE, SI, FIELD = "engine", "si", "field"
PRESETS: dict[str, dict[str, str]] = {
    ENGINE: {},  # every value in the engine's own unit
    SI: {"length": "m", "pressure": "bar", "temperature": "C", "time": "s", "velocity": "m/s", "massflow": "kg/s",
         "volflow": "m3/d", "stdliquid": "Sm3/d", "stdgas": "Sm3/d", "gor": "Sm3/Sm3", "fraction": "m3/m3",
         "density": "kg/m3", "viscosity": "cP", "power": "kW", "frequency": "Hz", "angle": "degree",
         "volume": "m3", "mass": "kg", "gradient": "bar/m", "conductivity": "W/(m.K)",
         "specificheat": "J/(kg.K)", "expansion": "1/K", "compressibility": "1/bar",
         "productivity": "(Sm3/d)/bar", "surfacetension": "N/m", "permeability": "mD"},
    FIELD: {"length": "ft", "pressure": "psi", "temperature": "F", "time": "s", "velocity": "ft/s",
            "massflow": "lb/s", "volflow": "bbl/d", "stdliquid": "STB/d", "stdgas": "Mscf/d", "gor": "scf/STB",
            "fraction": "m3/m3", "density": "lb/ft3", "viscosity": "cP", "power": "hp", "frequency": "Hz",
            "angle": "degree", "volume": "bbl", "mass": "lb", "gradient": "psi/ft",
            "conductivity": "Btu/(h.ft.F)", "specificheat": "Btu/(lb.F)", "expansion": "1/F",
            "compressibility": "1/psi", "productivity": "(STB/d)/psi", "surfacetension": "dyn/cm",
            "permeability": "mD"},
}
DIGITS = 12  # significant digits a converted value keeps
NOISE = 1e-13  # below this a converted value is zero (32 °F is 0 °C, not 7e-15)
_GAS = re.compile(r"g[aá]s", re.IGNORECASE)
_TYPED = re.compile(r"^\s*([+-]?(?:\d+[.,]?\d*|[.,]\d+)(?:[eEdD][+-]?\d+)?)\s*(\S.*?)?\s*$")


class UnitError(ValueError):
    """A typed unit the interface does not know, or one of another quantity."""


def quantity_of(unit: str | None, hint: str = "") -> str | None:
    """The quantity ``unit`` measures (``hint``: the name of the value, for standard flow rates)."""
    fam = units.family(unit)
    if fam is None:
        return None
    if fam == "stdflow":
        return "stdgas" if _GAS.search(hint or "") else "stdliquid"
    return next((q for q, f in QUANTITIES.items() if f == fam), None)


def tidy(value: float) -> float | int:
    """A converted value without the noise of the conversion (12 significant digits)."""
    if not math.isfinite(value):
        return value
    if abs(value) < NOISE:
        return 0
    r = float(f"{value:.{DIGITS}g}")
    return int(r) if r.is_integer() and abs(r) < 1e15 else r


@dataclass
class UnitSystem:
    preset: str = ENGINE
    overrides: dict[str, str] = field(default_factory=dict)  # quantity -> unit

    def unit_for(self, quantity: str) -> str | None:
        """The unit chosen for ``quantity`` (None: as the engine has it)."""
        unit = self.overrides.get(quantity) or PRESETS.get(self.preset, {}).get(quantity)
        return unit if unit and units.canonical(unit) else None

    def display_unit(self, engine_unit: str | None, hint: str = "") -> str | None:
        """The unit a value in ``engine_unit`` is shown in; None when it is shown as it is."""
        q = quantity_of(engine_unit, hint)
        unit = self.unit_for(q) if q else None
        if unit is None or units.canonical(unit) == units.canonical(engine_unit):
            return None
        return unit

    def shown(self, engine_unit: str | None, hint: str = "") -> str:
        """The unit's text on screen (with its symbol: °C for degC)."""
        unit = self.display_unit(engine_unit, hint)
        return units.label(unit or engine_unit)

    def to_display(self, value: float, engine_unit: str | None, hint: str = "") -> float | int:
        unit = self.display_unit(engine_unit, hint)
        if unit is None or engine_unit is None:
            return value
        return tidy(units.convert(float(value), engine_unit, unit))

    def from_display(self, value: float, engine_unit: str | None, hint: str = "",
                     typed: str | None = None) -> float | int:
        """A value typed on screen (in ``typed``, else in the unit shown) in the engine's unit."""
        if engine_unit is None or not units.canonical(engine_unit):
            if typed:
                raise UnitError(typed)
            return value
        source = typed or self.display_unit(engine_unit, hint)
        if source is None:
            return value
        if units.canonical(source) is None or units.family(source) != units.family(engine_unit):
            raise UnitError(source)
        return tidy(units.convert(float(value), source, engine_unit))

    @property
    def converts(self) -> bool:
        return bool(self.overrides) or bool(PRESETS.get(self.preset))


def parse(text: str) -> tuple[str, str | None]:
    """``"10 bar"`` → ``("10", "bar")``; a plain number → ``(text, None)``. The number is still text (the
    caller parses it, in its own locale and type)."""
    m = _TYPED.match(text or "")
    if not m or not m.group(2):
        return text, None
    return m.group(1), m.group(2)


_current = UnitSystem()


def current() -> UnitSystem:
    return _current


def set_current(system: UnitSystem) -> None:
    global _current
    _current = system


__all__ = ["ENGINE", "FIELD", "PRESETS", "QUANTITIES", "SI", "UnitError", "UnitSystem", "current", "parse",
           "quantity_of", "set_current", "tidy"]
