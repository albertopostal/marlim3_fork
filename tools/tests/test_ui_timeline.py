"""Tramo › Linha do tempo: the changes of a model over time and the progress of a run.

Run: ``QT_QPA_PLATFORM=offscreen pytest tools/tests/test_ui_timeline.py``
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from marlim3_ui.core import timeline as tl

REPO = Path(__file__).resolve().parents[2]
SHUTDOWN = (REPO / "demos" / "extended-shutdown-combined-ESP-CGL-PIG-complete"
            / "parada-longo-Combinado-BCS-GLC-PIG-completo.mr3")


# ---------------------------------------------------------------- core (no Qt)


def test_changes_are_rows_that_differ_from_the_row_before():
    doc = {
        "tempo": {"tempoFinal": 100, "tempos": [0, 50], "dtmax": [1, 1]},  # constant: no track
        "master1": {"comprimentoMedido": 10, "tempo": [0, 40, 45, 80], "abertura": [1, 1, 0, 0]},
        "chokeSup": {"tempo": [0, 10, 10], "abertura": [0.3, 0.3, 0.1], "modelo": 0},
        "bcs": [{"ativo": False, "tempo": [0, 5], "frequencia": [60, 0]},  # inactive
                {"tempo": [0, 5], "frequencia": [60, 0]}],
        "bcs_reserva": [{"tempo": [0, 5], "frequencia": [60, 0]}],  # ignored by the engine
        "perfilProducao": {"tempo": [0, 10, 20]},  # output request
        "separador": {"tempo": [0, 10], "pressao": [10, 10]},  # never changes
        "pig": [{"tempo": 30, "lancador": 100, "recebedor": 900}],
    }
    t = tl.build(doc)
    assert t.final_time == 100.0 and t.span == 100.0
    assert [k.label for k in t.tracks] == ["master1", "chokeSup", "bcs[1]", "pig[0]"]
    master = t.tracks[0]
    assert master.pointer == "/master1" and master.icon == "_Master1.svg"
    assert master.columns == ("abertura",)  # comprimentoMedido is not a schedule column
    assert master.changes == (tl.Change(2, 40.0, 45.0, (("abertura", 1, 0),)),)
    assert master.changes[0].ramp
    step = t.tracks[1].changes[0]
    assert (step.start, step.end, step.ramp) == (10.0, 10.0, False)
    assert t.tracks[2].pointer == "/bcs/1"
    pig = t.tracks[3]
    assert pig.event and pig.times == (30.0,) and dict(pig.details) == {"lancador": 100, "recebedor": 900}
    assert t.change_count == 4


def test_time_step_table_nested_conditions_and_bad_input():
    doc = {
        "tempo": {"tempoFinal": 10, "tempos": [0, 5], "dtmax": [1, 0.1]},
        "configuracaoInicial": {"condicaoPressao": {"tempo": [0, 2], "pressao": [5, 6]}},
        "valvula": [{"tempo": [0, "x"], "abertura": [1, 0]}],
    }
    t = tl.build(doc)
    assert [k.pointer for k in t.tracks] == ["/tempo", "/configuracaoInicial/condicaoPressao"]
    assert t.issues == ("valvula[0]: tempo",)
    assert tl.build(None).tracks == () and tl.build([]).final_time is None
    # no final time: the axis covers the last instant
    assert tl.build({"master1": {"tempo": [0, 70], "abertura": [1, 0]}}).span == 70.0


def test_demo_has_the_expected_changes():
    t = tl.build(json.loads(SHUTDOWN.read_text(encoding="utf-8")))
    labels = [k.label for k in t.tracks]
    assert labels == ["gasInj", "fonteGas[0]", "bcs[0]", "master1", "master2", "separador", "chokeSup", "pig[0]"]
    assert t.final_time == 50001.0 and t.change_count == 18
    master = next(k for k in t.tracks if k.key == "master1")
    assert [(c.start, c.end) for c in master.changes] == [(7000.0, 7065.0), (35000.0, 35060.0)]
    assert tl.changes_near(master, 7050, 7100) == [master.changes[0]]


def test_last_time_reads_complete_engine_lines():
    out = "Tempo= 12.5\nResiduo= 1; norma0= 2\nTempo= 1.25e3\n////\nTempo= 99"
    assert tl.last_time(out) == 1250.0  # the last line is not finished yet
    assert tl.last_time("tempo= 3\n") == 3.0  # the permanent-regime solver prints it in lower case
    assert tl.last_time("") is None and tl.last_time("Residuo= 1\n") is None
    assert tl.last_time("iterTempo= 4\n") is None  # another counter
    assert tl.fraction(25, 100) == 0.25 and tl.fraction(200, 100) == 1.0
    assert tl.fraction(None, 100) is None and tl.fraction(1, 0) is None
    assert tl.last_time_in_file(Path("/nonexistent/stdout.log")) is None


def test_last_time_in_file_reads_the_end_of_a_long_log(tmp_path):
    log = tmp_path / "stdout.log"
    log.write_text("".join(f"Tempo= {t}\nResiduo= 0\n" for t in range(20000)), encoding="utf-8")
    assert log.stat().st_size > tl.SCAN_BYTES
    assert tl.last_time_in_file(log) == 19999.0
    assert tl.format_clock(7065) == "1:57:45" and tl.format_clock(65) == "1:05" and tl.format_clock(-1) == ""


# ---------------------------------------------------------------- widgets

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def qt():
    pytest.importorskip("PySide6")
    pytest.importorskip("pytestqt")
    pytest.importorskip("pyqtgraph")


@pytest.fixture
def prefs(qt, tmp_path):
    from PySide6.QtCore import QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication

    from marlim3_ui.app.context import AppContext, install
    from marlim3_ui.ui import theme
    from marlim3_ui.ui.main_window import MainWindow, windows
    from marlim3_ui.ui.services import Services, services

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance()
    app.setOrganizationName("Marlim3Test")
    app.setApplicationName(f"timeline-{tmp_path.name}")
    theme.apply(app, theme.DARK)
    p = QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat)
    ctx = install(AppContext())
    ctx.set_services(Services(p, tmp_path / "storage", tmp_path / "settings.json", tasks=ctx.tasks))
    yield p
    services().jobs.stop_all()
    for w in list(windows()):
        for t in w.documents.all_tabs():
            t.docs.doc = None
    ctx.workspace.clear()
    for w in QApplication.topLevelWidgets():
        if isinstance(w, MainWindow):
            w.deleteLater()


@pytest.fixture
def window(qtbot, prefs):
    # Not registered with qtbot: closing it would ask about the unsaved tabs before the ``prefs``
    # teardown discards the documents (and deletes the window).
    from marlim3_ui.ui.main_window import MainWindow

    w = MainWindow(prefs)
    w.resize(1700, 1000)
    w.show()
    return w


@pytest.fixture
def model(tmp_path):
    folder = tmp_path / "case"
    shutil.copytree(SHUTDOWN.parent, folder)  # with the files the model refers to
    return folder / SHUTDOWN.name


def _timeline(window, model, qtbot):
    from PySide6.QtWidgets import QApplication

    tab = window.open_path(model)
    QApplication.processEvents()
    panel = tab.xy.timeline
    tab.xy.split.setSizes([200, 100, 500])
    qtbot.waitUntil(lambda: bool(panel.canvas.markers), timeout=5000)
    return tab, panel


def test_pane_shows_one_row_per_object_with_merged_symbols(window, model, qtbot):
    tab, panel = _timeline(window, model, qtbot)
    canvas = panel.canvas
    assert tab.xy.split.panes["timeline"] is panel and panel.isVisible()
    assert len(canvas.timeline.tracks) == 8
    assert "18" in panel.summary.text() and "8" in panel.summary.text()
    # every change is drawn, alone or merged with the ones close to it
    assert sum(len(m.changes) for m in canvas.markers) == canvas.timeline.change_count
    choke = next(r for r, k in enumerate(canvas.timeline.tracks) if k.key == "chokeSup")
    merged = [m for m in canvas.markers if m.row == choke and len(m.changes) > 1]
    assert merged  # 7000 → 7065 and 8000 → 8065 are closer than a symbol at the full view
    # zooming in on them separates them
    canvas.view = (6900.0, 8200.0)
    canvas._layout()
    assert all(len(m.changes) == 1 for m in canvas.markers if m.row == choke)
    canvas.fit()
    assert canvas.view[0] < 0 < 50001 < canvas.view[1]


def test_hover_shows_the_whole_schedule_at_once_and_click_selects(window, model, qtbot):
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QToolTip

    tab, panel = _timeline(window, model, qtbot)
    canvas = panel.canvas
    row = next(r for r, k in enumerate(canvas.timeline.tracks) if k.key == "master1")
    marker = next(m for m in canvas.markers if m.row == row)
    tip = canvas.tooltip_at(QPointF(marker.x, canvas.row_y(row)))
    assert "master1" in tip and "abertura" in tip and "35060" in tip  # every row of the schedule
    assert "7000" in tip and "7065" in tip and "background" in tip  # the hovered change is marked
    assert "abertura" in canvas.tooltip_at(QPointF(40, canvas.row_y(row)))  # the row label too
    assert canvas.tooltip_at(QPointF(marker.x, 2)) == ""  # the axis: nothing
    pos = QPoint(int(marker.x), int(canvas.row_y(row)))
    qtbot.mouseMove(canvas, pos)
    qtbot.waitUntil(lambda: QToolTip.isVisible() and "master1" in QToolTip.text(), timeout=2000)
    # the hovered symbol is highlighted (sent to the canvas: offscreen, the tooltip opens under the pointer)
    move = QMouseEvent(QEvent.Type.MouseMove, QPointF(pos), canvas.mapToGlobal(QPointF(pos)), Qt.MouseButton.NoButton,
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(canvas, move)
    assert canvas.hover == (row, canvas.markers.index(marker))
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=pos)
    assert tab.docs.selection == "/master1"
    pig = next(r for r, k in enumerate(canvas.timeline.tracks) if k.key == "pig")
    m = next(m for m in canvas.markers if m.row == pig)
    assert "20000" in canvas.tooltip_at(QPointF(m.x, canvas.row_y(pig)))


def test_wheel_and_keys_zoom_and_pan(window, model, qtbot):
    from PySide6.QtCore import Qt

    _tab, panel = _timeline(window, model, qtbot)
    canvas = panel.canvas
    width = canvas.view[1] - canvas.view[0]
    canvas.zoom(0.5, canvas.x_at(10000))
    assert canvas.view[1] - canvas.view[0] == pytest.approx(width / 2)
    assert canvas.t_at(canvas.x_at(10000)) == pytest.approx(10000)
    before = canvas.view
    canvas.setFocus()
    qtbot.keyClick(canvas, Qt.Key.Key_Right)
    assert canvas.view[0] > before[0]
    qtbot.keyClick(canvas, Qt.Key.Key_0)
    assert canvas.view[1] - canvas.view[0] == pytest.approx(width)
    panel.fit_btn.click()
    assert canvas.view[1] - canvas.view[0] == pytest.approx(width)


def test_edits_update_and_english_keys_explain(window, model, qtbot):
    from marlim3_ui.core import jsonpointer as jp

    tab, panel = _timeline(window, model, qtbot)
    before = panel.canvas.timeline.change_count
    tab.docs.replace(jp.join(["master1", "abertura"]), [1, 1, 1, 1, 1])  # no longer closes
    qtbot.waitUntil(lambda: panel.canvas.timeline.change_count == before - 2, timeout=5000)
    assert "master1" not in [k.key for k in panel.canvas.timeline.tracks]
    english = model.with_name("en.mr3")
    english.write_text(json.dumps({"system": "MULTIFASICO", "time": {"finalTime": 10}}), encoding="utf-8")
    tab2 = window.open_path(english)
    qtbot.waitUntil(lambda: tab2.xy.timeline.summary.kind() == "info", timeout=5000)
    assert not tab2.xy.timeline.canvas.timeline.tracks


FAKE = """#!{python}
import os, sys, time
args = sys.argv[1:]
if "-h" in args:
    print("Marlim3 versao 9.9\\n -i entrada\\n -d saida\\n -o log\\n -p deps")
    sys.exit(0)
opt = dict(zip(args[::2], args[1::2]))
open(opt["-o"], "w").write("ok\\n")
for t in (100, 12500.5, 25000):
    print("Tempo= %s" % t)
    print("Residuo= 1; norma0= 0")
    sys.stdout.flush()
    time.sleep(0.3)
time.sleep(float(os.environ.get("FAKE_SLEEP", "1.5")))
open(os.path.join(opt["-d"], "TENDP-1.dat"), "w").write("Tempo (s);P (bar) F\\n0;1\\n")
"""


def test_run_progress_follows_the_engine_output(window, model, qtbot, tmp_path):
    if sys.platform.startswith("win"):
        pytest.skip("POSIX fake engine")
    from marlim3_ui.core import settings as settings_mod
    from marlim3_ui.ui.services import services

    exe = tmp_path / "eng" / "Marlim3"
    exe.parent.mkdir()
    exe.write_text(FAKE.format(python=sys.executable))
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    services().apply_settings(settings_mod.Settings(engines=[settings_mod.Engine("a", "A", str(exe), default=True)]))
    tab, panel = _timeline(window, model, qtbot)
    assert panel.canvas.run is None
    tab.runs.run(window)
    qtbot.waitUntil(lambda: panel.canvas.run is not None and panel.canvas.run.time == 25000.0, timeout=20000)
    assert panel.canvas.run.state == "running"
    assert "50%" in panel.progress.text() and panel.progress.kind() == "info"
    job = tab.runs.current_job()
    qtbot.waitUntil(lambda: services().jobs.jobs[job.id].state == "completed", timeout=20000)
    qtbot.waitUntil(lambda: panel.canvas.run is not None and panel.canvas.run.state == "completed", timeout=5000)
    assert panel.canvas.run.time == 25000.0 and panel.progress.kind() == "success"
