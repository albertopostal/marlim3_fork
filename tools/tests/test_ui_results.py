"""Resultados: Caso atual (linked to the open model) and Pastas e casos, in panes with the timeline;
Perfis with a fixed scale over the whole simulation; importing folders.

Run: ``QT_QPA_PLATFORM=offscreen pytest tools/tests/test_ui_results.py``
"""

from __future__ import annotations

import math
import os
import shutil
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("pyqtgraph")

from PySide6.QtCore import QSettings, QStandardPaths  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from marlim3_ui.app import preferences as pref  # noqa: E402
from marlim3_ui.app.context import AppContext, install  # noqa: E402
from marlim3_ui.core import results_service as rs  # noqa: E402
from marlim3_ui.core.jobs import Job  # noqa: E402
from marlim3_ui.ui import theme  # noqa: E402
from marlim3_ui.ui.main_window import MainWindow, windows  # noqa: E402
from marlim3_ui.ui.results_page import ResultsWorkspace, case_run  # noqa: E402
from marlim3_ui.ui.services import Services, services  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEMO = (REPO / "demos" / "extended-shutdown-combined-ESP-CGL-PIG-complete"
        / "parada-longo-Combinado-BCS-GLC-PIG-completo.mr3")
INSTANTS = range(0, 50001, 5000)


def _write_results(out: Path) -> Path:
    """A trend and a profile whose pressure moves with time (so its axis would move too)."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "TENDP-1.dat").write_text(
        "# Rotulo = PDG\n# Comprimento (m) = 100\nTempo (s);Pressao (bar) F;\n"
        + "".join(f"{t};{100 + 20 * math.sin(t / 5000)};\n" for t in range(0, 50001, 500)))
    rows = "".join(f"{s};{s + 5};{t};{150 - s / 50 + 10 * math.sin(t / 7000)};\n"
                   for t in INSTANTS for s in range(0, 5000, 250))
    (out / "PERFISP-0.dat").write_text("Comprimento (m) F;Comprimento (m) C;Tempo (s);Pressao (bar) C;\n" + rows)
    (out / "resumoPermanente.dat").write_text("Q (m3/d);P (bar);\n1;2;\nRGO = 150\n")
    return out


@pytest.fixture
def prefs(tmp_path):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance()
    app.setOrganizationName("Marlim3Test")
    app.setApplicationName(f"results-{tmp_path.name}")
    theme.apply(app, theme.LIGHT)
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
def window(prefs):
    w = MainWindow(prefs)
    w.resize(1600, 900)
    w.show()
    yield w
    w.hide()


@pytest.fixture
def model(tmp_path):
    folder = tmp_path / "case"
    shutil.copytree(DEMO.parent, folder)
    path = folder / DEMO.name
    _write_results(folder / path.stem)  # where a run of the model writes (the sibling folder)
    return path


def _settle(ms: int = 400) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


# ---------------------------------------------------------------- core


def test_profile_ranges_cover_every_instant(tmp_path):
    out = _write_results(tmp_path / "r")
    ranges = rs.profile_ranges(out / "PERFISP-0.dat")
    values = [150 - s / 50 + 10 * math.sin(t / 7000) for t in INSTANTS for s in range(0, 5000, 250)]
    assert ranges["Pressao (bar) C"] == pytest.approx((min(values), max(values)))
    assert ranges["Tempo (s)"] == (0, 50000)
    cache = rs.ProfileRanges()
    assert cache.get(out / "PERFISP-0.dat") is cache.get(out / "PERFISP-0.dat")  # read once
    assert cache.get(tmp_path / "missing.dat") == {}


# ---------------------------------------------------------------- the two tabs


def test_caso_atual_follows_the_open_model_with_its_cases_pane_hidden(window, model, qtbot):
    page = window.results
    assert page.workspaces.count() == 2 and page.workspace() is page.current
    current, folders = page.current, page.folders
    assert current.split.is_collapsed("cases") and not folders.split.is_collapsed("cases")
    assert current.cases_panel.rail.isVisibleTo(current) or not current.isVisible()  # a small button to show it
    assert current.views.currentWidget() is current.no_model  # nothing open yet
    window.open_path(model)
    window.show_page("results")
    qtbot.waitUntil(lambda: [c.path for c in current.results.cases] == [model.parent / model.stem], timeout=5000)
    assert current.views.currentWidget() is current.tabs
    assert not folders.results.cases  # the other tab is not linked
    other = model.with_name("outro.mr3")
    shutil.copy(model, other)
    window.open_path(other)  # another model: its case (never run) replaces the first one
    qtbot.waitUntil(lambda: not current.results.cases, timeout=5000)
    assert "outro" in current.cases_hint.text()
    window.documents.setCurrentIndex(0)  # back to the first model's tab
    qtbot.waitUntil(lambda: len(current.results.cases) == 1, timeout=5000)


def test_a_finished_run_reloads_the_linked_case(window, model, qtbot):
    window.open_path(model)
    current = window.results.current
    qtbot.waitUntil(lambda: len(current.results.cases) == 1, timeout=5000)
    case = current.results.cases[0]
    (case.path / "TENDP-2.dat").write_text("# Rotulo = WH\nTempo (s);Pressao (bar) F;\n0;1;\n")
    job = Job(id="j", input=str(model), output=str(case.path), engine={"id": "x"}, state="completed")
    current.link._job_changed(job)
    assert len(current.results.cases[0].files) == 4


def test_pastas_e_casos_takes_folders_and_shows_their_model_timeline(window, model, qtbot):
    page = window.results
    folder = model.parent / model.stem
    window.show_page("results")
    page.show_folders([folder])  # folders dropped on the window, or sent from elsewhere
    assert page.workspace() is page.folders and [c.path for c in page.folders.results.cases] == [folder]
    assert case_run(folder)[0] == model  # the model beside the folder (no manifest)
    timeline = page.folders.timeline
    qtbot.waitUntil(lambda: bool(timeline.canvas.timeline.tracks), timeout=5000)
    assert timeline.canvas.timeline.change_count == 18  # the parada-longo schedule


def test_both_tabs_are_panes_with_the_timeline_and_one_view_switch(window, model, qtbot):
    page = window.results
    window.open_path(model)
    window.show_page("results")
    for ws in (page.current, page.folders):
        assert isinstance(ws, ResultsWorkspace) and ws.top.panes["timeline"].bar is ws.timeline
        for view in (ws.trends, ws.profiles):
            assert set(view.stack.panes) == {"chart", "details"}
            assert {"production", "service", "options"} <= set(view.panes.panes)
    current = page.current
    current.trends.stack.set_collapsed("details", True)  # Dados hidden: Gráfico takes its height
    _settle(100)
    assert current.trends.details_panel.isHidden() and current.trends.details_panel.rail.isVisible()
    page.view_switch.buttons["profiles"].click()
    assert current.current_view() == "profiles" and current.tabs.currentWidget() is current.profiles
    page.workspaces.setCurrentWidget(page.folders)
    assert page.view_switch.value() == "trends"  # each tab keeps its own view
    page.workspaces.setCurrentWidget(current)
    assert page.view_switch.value() == "profiles"
    qtbot.waitUntil(lambda: current.timeline.canvas.cursor_time is not None, timeout=5000)
    assert current.timeline.canvas.cursor_time == current.profiles.times[current.profiles.slider.value()]
    page.view_switch.buttons["trends"].click()
    assert current.timeline.canvas.cursor_time is None  # the instant mark belongs to Perfis


# ---------------------------------------------------------------- Perfis: fixed scale


def test_profiles_fixed_scale_holds_the_whole_run_range(window, model, qtbot):
    window.open_path(model)
    window.show_page("results")
    current = window.results.current
    window.results.view_switch.buttons["profiles"].click()
    profiles = current.profiles
    qtbot.waitUntil(lambda: len(profiles.times) == len(INSTANTS), timeout=5000)

    def y_range():
        return tuple(round(v, 6) for v in profiles.plot.getPlotItem().getViewBox().viewRange()[1])

    def at(index: int):
        profiles.slider.setValue(index)
        _settle(500)
        return y_range()

    assert at(0) != at(3)  # fitting each instant, the axis moves
    profiles.fixed_range.setChecked(True)
    _settle(500)
    fixed = y_range()
    assert at(0) == fixed == at(7)  # held while the instant moves
    lo, hi = rs.profile_ranges(current.results.cases[0].path / "PERFISP-0.dat")["Pressao (bar) C"]
    assert fixed[0] < lo and fixed[1] > hi and fixed[1] - fixed[0] < (hi - lo) * 1.2  # the run's span, padded
    assert services().prefs.get(pref.RESULTS_FIXED_RANGE)  # remembered
    profiles.fixed_range.setChecked(False)
    _settle(500)
    assert at(3) != fixed


# ---------------------------------------------------------------- Importar pasta…


def test_import_folder_dialog_opens_on_pyside_6_11(window, monkeypatch, tmp_path):
    """``findChildren`` with a tuple of types raised TypeError on PySide6 6.11 (Windows report)."""
    chosen = _write_results(tmp_path / "picked")
    seen = []

    def exec_(dlg):
        seen.append(dlg.findChildren(type(dlg)))  # the dialog was built and its views set up
        dlg.selectFile(str(chosen))
        return 1

    monkeypatch.setattr(QFileDialog, "exec", exec_)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda dlg: [str(chosen)])
    window.results.folders._import_folders()
    assert seen and [c.path for c in window.results.folders.results.cases] == [chosen]
    window.tools.tplppl._add_folders()  # Ferramentas › Marlim3 → TPL/PPL had the same call
    assert len(seen) == 2
