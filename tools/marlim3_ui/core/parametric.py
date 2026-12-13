"""Parametric analysis (VFP) results: ``tabelaGenericaAP.dat`` and the wellhead-temperature table.

A VFP run (``tipoAP`` 1 in the parametric-analysis file) writes, whatever its ``vfp`` format:

* ``tabelaGenericaAP.dat``: a header naming the swept parameters (``Pressao Separador ; BSW fluido 0 ;
  …``), then one row per case: the parameter values and the bottomhole pressure (kgf/cm2 absolute),
  separated by ``;``. The engine writes the first row on the header's line, and ``-1e10`` for a case
  that failed;
* beside it, in the format chosen by ``vfp`` (IMEX ``whtsIMEX.imx``, Eclipse ``thtsEclipse.ecp`` and
  their ``new`` variants), the wellhead temperature (°C) of every case, in the same order as the rows
  of the table once the index columns are left out.

``read`` never raises for data problems: the table carries ``error`` and ``partial`` instead.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import dat

TABLE_FILE = "tabelaGenericaAP.dat"
#: per ``vfp`` value (0 IMEX, 1 Eclipse, 2 IMEX new, 3 Eclipse new): the wellhead-temperature file
TEMPERATURE_FILES = ("whtsIMEX.imx", "thtsEclipse.ecp", "whtsIMEXnew.imx", "thtsEclipsenew.ecp")
#: the bottomhole-pressure file of the same format, named in the interface
PRESSURE_FILES = ("bhpsIMEX.imx", "bhpsEclipse.ecp", "bhpsIMEXnew.imx", "bhpsEclipsenew.ecp")
FORMATS = ("IMEX", "Eclipse", "IMEX (new)", "Eclipse (new)")
FAILED_BELOW = -1e9  # the engine writes -1e10 for the result of a failed case
RESULTS = (("bhp", "kgf/cm2"), ("wht", "C"))  # result key, unit
_RESULT_COLUMN_RE = re.compile(r"^(?:BHP|WHT|THT)\d+$", re.IGNORECASE)
_INDEX_RE = re.compile(r"^indice\s+(.+?)\s*=\s*(\d+)\s+(.*)$", re.IGNORECASE)

# (a word the folded name starts with, unit): the first match gives a parameter's unit; none, no unit.
# Correction factors ("Corr Pres Hidro") and anything else stay without one.
_UNITS: tuple[tuple[str, str], ...] = (
    ("corr", ""), ("bsw", "-"), ("rgo", "Sm3/Sm3"), ("abertura", "-"), ("cd", "-"), ("beta", "-"),
    ("titulo", "-"), ("frequencia", "Hz"), ("temp", "C"), ("pres", "kgf/cm2"),
)


@dataclass
class Parameter:
    name: str  # as the interface shows it: "Fonte Liquido 0 · Vazao de Liquido"
    raw: str  # as the file writes it
    unit: str
    values: list[float] = field(default_factory=list)  # the distinct values swept, ascending


@dataclass
class ParametricTable:
    file: str
    parameters: list[Parameter] = field(default_factory=list)
    rows: list[list[float]] = field(default_factory=list)  # per case: the value of each parameter
    results: dict[str, list[float]] = field(default_factory=dict)  # "bhp", "wht" -> per case (nan: failed)
    failed: list[bool] = field(default_factory=list)
    format: str = ""  # IMEX, Eclipse… (from the files beside the table)
    partial: bool = False  # an incomplete last row (a run still writing)
    error: str | None = None

    @property
    def cases(self) -> int:
        return len(self.rows)

    def columns(self) -> list[tuple[str, str]]:
        """``(name, unit)`` of every column of ``table_rows``: the case, the parameters, the results."""
        return ([("#", "")] + [(p.name, p.unit) for p in self.parameters]
                + [(key, unit) for key, unit in RESULTS if key in self.results])

    def table_rows(self) -> list[list[float]]:
        """One row per case: its number, the parameter values and the results (nan where it failed)."""
        keys = [key for key, _u in RESULTS if key in self.results]
        return [[float(i)] + row + [self.results[k][i] for k in keys] for i, row in enumerate(self.rows)]


@dataclass(frozen=True)
class Curve:
    """The cases of one curve: every parameter but the X one held at ``fixed`` (index -> value)."""

    fixed: tuple[tuple[int, float], ...]
    xs: list[float]
    ys: list[float]


def clean_name(raw: str) -> str:
    """``indice Fonte Liquido = 0 Vazao de Liquido`` -> ``Fonte Liquido 0 · Vazao de Liquido``."""
    text = " ".join(raw.split())
    m = _INDEX_RE.match(text)
    return f"{m.group(1)} {m.group(2)} · {m.group(3)}" if m else text


def unit_of(name: str) -> str:
    """The unit of a parameter, from its name (the file gives none); "" when not known for sure."""
    words = re.findall(r"[a-z]+", dat.fold(name.rpartition(" · ")[2]))
    if words and words[0].startswith("vaz") and any(w.startswith(("liq", "gas")) for w in words[1:]):
        return "Sm3/d"  # liquid and gas rates of the sources, at standard conditions
    for word in words:
        for key, unit in _UNITS:
            if word.startswith(key):
                return unit
    return ""


def _number(text: str) -> float | None:
    return dat.to_number(text.strip())


def parse_table(text: str, file: str = "") -> ParametricTable:
    """The header and the rows of ``tabelaGenericaAP.dat`` (see the module's note)."""
    table = ParametricTable(file)
    fields = [f.strip() for f in text.replace("\r", "").replace("\n", ";").split(";")]
    names: list[str] = []
    numbers: list[float] = []
    for f in fields:
        if not f:
            continue
        value = _number(f)
        if value is None:
            if numbers:  # text after the data: not this format
                table.error = f"unexpected text: {f[:40]}"
                break
            names.append(f)
        else:
            numbers.append(value)
    if not names:
        table.error = table.error or "no header"
        return table
    width = len(names) + 1
    complete = len(numbers) // width
    table.partial = len(numbers) % width != 0
    bhp: list[float] = []
    for i in range(complete):
        row = numbers[i * width:(i + 1) * width]
        table.rows.append(row[:-1])
        failed = not math.isfinite(row[-1]) or row[-1] <= FAILED_BELOW
        table.failed.append(failed)
        bhp.append(math.nan if failed else row[-1])
    table.results["bhp"] = bhp
    for k, raw in enumerate(names):
        name = clean_name(raw)
        values = sorted({r[k] for r in table.rows})
        table.parameters.append(Parameter(name, raw, unit_of(name), values))
    return table


def parse_vfp_values(text: str) -> list[float]:
    """The result values of an IMEX or Eclipse table (``BHP1 BHP2 …`` or ``WHT1 …`` columns), in the order
    written: per data row, the last values (as many as the header names result columns)."""
    out: list[float] = []
    width = 0
    for line in text.replace("\r", "").split("\n"):
        tokens = line.replace("/", " ").split()
        if not tokens:
            continue
        if tokens[0].startswith(("**", "--")):
            named = [t for t in tokens if _RESULT_COLUMN_RE.match(t)]
            if named:
                width = len(named)
            continue
        if not width:
            continue
        values = [_number(t) for t in tokens]
        if len(values) < width or any(v is None for v in values):
            continue
        out.extend(float(v) for v in values[-width:] if v is not None)
    return out


def _vfp_format(folder: Path) -> int | None:
    for i, (bhp, wht) in enumerate(zip(PRESSURE_FILES, TEMPERATURE_FILES)):
        if (folder / bhp).is_file() or (folder / wht).is_file():
            return i
    return None


def read(path: str | Path) -> ParametricTable:
    """The table at ``path`` and, when the file beside it has one value per case, the wellhead temperature."""
    path = Path(path)
    try:
        text, _enc = dat.decode(path.read_bytes())
    except OSError as e:
        return ParametricTable(str(path), error=str(e))
    table = parse_table(text, str(path))
    fmt = _vfp_format(path.parent)
    if fmt is None:
        return table
    table.format = FORMATS[fmt]
    try:
        temps, _enc = dat.decode((path.parent / TEMPERATURE_FILES[fmt]).read_bytes())
    except OSError:
        return table
    values = parse_vfp_values(temps)
    if len(values) == table.cases and table.cases:
        table.results["wht"] = [math.nan if failed else v for v, failed in zip(values, table.failed)]
    return table


def curves(table: ParametricTable, x: int, result: str,
           chosen: dict[int, list[float]] | None = None) -> list[Curve]:
    """The curves of ``result`` against parameter ``x``: one per combination of the other parameters'
    values (``chosen[k]`` limits parameter ``k`` to some values), each with its cases sorted by X.
    Failed cases leave a gap (nan)."""
    ys_all = table.results.get(result)
    if ys_all is None or not 0 <= x < len(table.parameters):
        return []
    others = [k for k in range(len(table.parameters)) if k != x]
    groups: dict[tuple[float, ...], list[tuple[float, float]]] = {}
    for row, y in zip(table.rows, ys_all):
        if chosen and any(k in chosen and row[k] not in chosen[k] for k in others):
            continue
        groups.setdefault(tuple(row[k] for k in others), []).append((row[x], y))
    out = []
    for key in sorted(groups):
        points = sorted(groups[key], key=lambda p: p[0])
        out.append(Curve(tuple(zip(others, key)), [p[0] for p in points], [p[1] for p in points]))
    return out


def combinations(table: ParametricTable, x: int, chosen: dict[int, list[float]]) -> int:
    """How many curves ``curves`` would draw for ``chosen``."""
    sizes = [len(chosen.get(k, p.values)) for k, p in enumerate(table.parameters) if k != x]
    return math.prod(sizes) if sizes else 1


def curve_label(table: ParametricTable, curve: Curve, only: set[int] | None = None) -> str:
    """``BSW fluido 0 = 0.5 · RGO fluido 0 = 100 Sm3/Sm3``: the values the curve holds (short names), only
    of the parameters in ``only`` when given (those that change from one curve to the next)."""
    bits = []
    for k, value in curve.fixed:
        if only is not None and k not in only:
            continue
        p = table.parameters[k]
        unit = f" {p.unit}" if p.unit and p.unit != "-" else ""
        bits.append(f"{short_name(p.name)} = {value:g}{unit}")
    return " · ".join(bits)


def short_name(name: str) -> str:
    """The last part of a cleaned name (``Vazao de Liquido``), with its object's index when there is one."""
    head, sep, tail = name.partition(" · ")
    if not sep:
        return name
    index = head.split()[-1] if head.split() and head.split()[-1].isdigit() else ""
    return f"{tail} {index}".strip() if index else tail


def first_varying(table: ParametricTable) -> int:
    """The first parameter swept over more than one value (the default X axis)."""
    return next((k for k, p in enumerate(table.parameters) if len(p.values) > 1), 0)


__all__ = ["Curve", "ParametricTable", "Parameter", "TABLE_FILE", "clean_name", "combinations", "curve_label",
           "curves", "first_varying", "parse_table", "parse_vfp_values", "read", "short_name", "unit_of"]
