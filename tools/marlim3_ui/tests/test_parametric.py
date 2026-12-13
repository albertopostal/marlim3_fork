"""Parametric analysis (VFP) results (``core/parametric.py``): the files a VFP run of the engine writes."""

from __future__ import annotations

import math
from pathlib import Path

from marlim3_ui.core import dat, results
from marlim3_ui.core import parametric as pm

# As the engine writes it: the first row on the header's line, -1e10 for a failed case.
TABLE = (" Pressao Separador ; BSW fluido 0 ; indice Fonte Liquido = 0 Vazao de Liquido ;20 ;0 ;2000 ;382.382\n"
         "70 ;0 ;2000 ;468.379\n"
         "20 ;0.5 ;2000 ;451.004\n"
         "70 ;0.5 ;2000 ;-1e+10\n"
         "20 ;0 ;4000 ;427.997\n"
         "70 ;0 ;4000 ;502.032\n"
         "20 ;0.5 ;4000 ;484.969\n"
         "70 ;0.5 ;4000 ;555.338\n")
IMEX_WHT = """** Relatorio do IMEX gerado pelo Marlim 3

*WCUT
0 0.5
*WHT
**   WCUT   QLIQ  WHT1    WHT2    [C]
    1       1     30.3   34.5
    2       1     47.5   49.0
    1       2     42.5   46.2
    2       2     56.0   57.3
"""
ECLIPSE_THT = """-- nthp  nwc   nalq    THT1      THT2
---------------------------------------------
     1     1     1     30.3   42.5   /
"""


def test_the_table_reads_with_the_first_row_on_the_header_line():
    t = pm.parse_table(TABLE, "tabelaGenericaAP.dat")
    assert t.error is None and not t.partial and t.cases == 8
    assert [p.name for p in t.parameters] == ["Pressao Separador", "BSW fluido 0",
                                              "Fonte Liquido 0 · Vazao de Liquido"]
    assert [p.unit for p in t.parameters] == ["kgf/cm2", "-", "Sm3/d"]
    assert t.parameters[2].values == [2000, 4000]
    assert t.rows[0] == [20, 0, 2000] and t.results["bhp"][0] == 382.382
    assert t.failed == [False, False, False, True, False, False, False, False]
    assert math.isnan(t.results["bhp"][3])  # a failed case leaves a gap, not -1e10


def test_a_row_still_being_written_is_left_out_and_said():
    t = pm.parse_table(TABLE + "20 ;0 ;", "x")
    assert t.partial and t.cases == 8


def test_text_that_is_not_the_table_is_an_error():
    assert pm.parse_table("", "x").error
    assert pm.parse_table("a ; b ;1 ;2 ;3 ;oops", "x").error


def test_result_columns_of_imex_and_eclipse_tables():
    assert pm.parse_vfp_values(IMEX_WHT) == [30.3, 34.5, 47.5, 49.0, 42.5, 46.2, 56.0, 57.3]
    assert pm.parse_vfp_values(ECLIPSE_THT) == [30.3, 42.5]


def test_read_adds_the_wellhead_temperature_beside_the_table(tmp_path: Path):
    (tmp_path / pm.TABLE_FILE).write_text(TABLE)
    assert "wht" not in pm.read(tmp_path / pm.TABLE_FILE).results  # no file beside it
    (tmp_path / "whtsIMEX.imx").write_text(IMEX_WHT)
    t = pm.read(tmp_path / pm.TABLE_FILE)
    assert t.format == "IMEX" and t.results["wht"][:3] == [30.3, 34.5, 47.5]
    assert math.isnan(t.results["wht"][3])  # the failed case
    (tmp_path / "whtsIMEX.imx").write_text(ECLIPSE_THT)  # one value per case or none
    assert "wht" not in pm.read(tmp_path / pm.TABLE_FILE).results
    assert pm.read(tmp_path / "missing.dat").error


def test_curves_hold_the_other_parameters_and_sort_by_x():
    t = pm.parse_table(TABLE, "x")
    family = pm.curves(t, 2, "bhp")
    assert len(family) == 4 == pm.combinations(t, 2, {})
    first = family[0]
    assert first.fixed == ((0, 20.0), (1, 0.0)) and first.xs == [2000, 4000] and first.ys == [382.382, 427.997]
    some = pm.curves(t, 2, "bhp", {0: [70.0], 1: [0.0, 0.5]})
    assert [c.fixed for c in some] == [((0, 70.0), (1, 0.0)), ((0, 70.0), (1, 0.5))]
    assert math.isnan(some[1].ys[0])
    assert pm.combinations(t, 2, {0: [70.0]}) == 2
    assert pm.curve_label(t, some[1]) == "Pressao Separador = 70 kgf/cm2 · BSW fluido 0 = 0.5"
    assert pm.curve_label(t, some[1], only={1}) == "BSW fluido 0 = 0.5"
    assert pm.curves(t, 9, "bhp") == [] and pm.curves(t, 0, "wht") == []


def test_names_and_units():
    assert pm.clean_name("indice  IPR = 1 P Estatica") == "IPR 1 · P Estatica"
    assert pm.short_name("Fonte Gas 0 · Vazao Gas") == "Vazao Gas 0"
    assert pm.unit_of("Temp Injecao") == "C" and pm.unit_of("RGO fluido 0") == "Sm3/Sm3"
    assert pm.unit_of("Corr Pres Hidro 0 · Corr Pres Hidro") == ""  # a factor, not a pressure
    assert pm.unit_of("Secao Transversal 0 · Rugosidade") == ""


def test_the_table_is_a_result_file():
    assert dat.classify("tabelaGenericaAP.dat") == dat.Identity("parametric", "unknown", "")
    assert results.classify_dat("tabelaGenericaAP.dat") == ("parametric", "unknown")
