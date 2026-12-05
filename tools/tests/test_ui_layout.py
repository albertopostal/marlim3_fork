"""The shell's layout (phase 3): where content starts, what fits small screens, where controls live.

Run: ``QT_QPA_PLATFORM=offscreen uv run --group ui --group dev pytest tools/tests/test_ui_layout.py``
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPoint, QSettings, QStandardPaths, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from marlim3_ui.app.context import AppContext, install  # noqa: E402
from marlim3_ui.app.services import Services  # noqa: E402
from marlim3_ui.ui import theme  # noqa: E402
from marlim3_ui.ui.main_window import MainWindow, windows  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "demos" / "simplifiedProduction" / "producaoSimplificado.mr3"


@pytest.fixture
def window(qtbot, tmp_path):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance()
    theme.apply(app, theme.LIGHT, 0, theme.COMFORTABLE)
    prefs = QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat)
    ctx = install(AppContext())
    ctx.set_services(Services(prefs, tmp_path / "storage", tmp_path / "settings.json", tasks=ctx.tasks))
    w = MainWindow(prefs)
    w.resize(1480, 900)
    w.show()
    yield w
    ctx.services.jobs.stop_all()
    for win in list(windows()):
        for t in win.documents.all_tabs():
            t.docs.doc = None
        win.close()
        win.deleteLater()
    ctx.workspace.clear()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    ctx.tasks.shutdown()
    install(AppContext())


def _settle(qtbot):
    for _ in range(5):
        QApplication.processEvents()
    qtbot.wait(20)


def test_tramo_content_starts_within_150_px_at_900_px(window, qtbot):
    tab = window.open_path(DEMO)
    _settle(qtbot)
    assert window.height() == 900
    top = tab.overview.split.mapTo(window, QPoint(0, 0)).y()
    assert top <= 150, f"Tramo content starts at {top} px"


def test_the_view_switcher_sits_in_the_tab_strip_and_follows_the_tab(window, qtbot, tmp_path):
    other = tmp_path / "b.mr3"
    other.write_bytes(DEMO.read_bytes())
    a = window.open_path(DEMO)
    b = window.open_path(other)
    corner = window.documents.corner
    assert corner.isAncestorOf(b.view_bar) and not corner.isAncestorOf(a.view_bar)
    window.documents.setCurrentWidget(a)
    assert corner.isAncestorOf(a.view_bar) and b.isAncestorOf(b.view_bar) and b.view_bar.isHidden()
    moved = window.detach_tab(a)  # the switcher goes with its tab
    assert moved.documents.corner.isAncestorOf(a.view_bar)
    assert corner.isAncestorOf(b.view_bar)


def test_the_run_controls_and_the_path_are_in_the_command_bar(window, qtbot):
    tab = window.open_path(DEMO)
    bar = window.command_bar
    bar.update_state()
    assert not hasattr(tab.overview, "top_bar")  # the Tramo bar is gone
    tab.docs.select("/dutosProducao/0")
    assert bar.crumb.parts() == [DEMO.name, "dutosProducao", "0"]
    from marlim3_ui.ui.shell.command_bar import crumbs

    labels, targets = crumbs("m.mr3", "/a/b~1c/d/e/f")
    assert labels == ["m.mr3", "…", "b/c", "d", "e", "f"] and targets[1] == "/a" and targets[2] == "/a/b~1c"
    bar._crumb_clicked(1)
    assert tab.docs.selection == "/dutosProducao"


# ---- status bar


def test_cursor_item_shows_line_and_column_only_in_the_text_view(window, qtbot):
    tab = window.open_path(DEMO)
    _settle(qtbot)
    item = window.status_items
    assert item.isHidden()
    tab.show_view("text")
    _settle(qtbot)
    assert not item.isHidden()
    edit = tab.text.edit
    cursor = edit.textCursor()
    cursor.movePosition(cursor.MoveOperation.Start)
    cursor.movePosition(cursor.MoveOperation.Down)
    cursor.movePosition(cursor.MoveOperation.Right, n=2)
    edit.setTextCursor(cursor)
    assert item.text() in ("Lin 2, Col 3", "Ln 2, Col 3")
    tab.show_view("overview")
    assert item.isHidden()


def test_activity_item_counts_titled_tasks_and_cancels_them(window, qtbot):
    import threading

    item = window.status_items.activity
    assert item.isHidden()
    release = threading.Event()

    def work(handle=None):
        release.wait(5)

    handle = window.svc.tasks.submit(work, title="Lendo malha", cancellable=True)
    _settle(qtbot)
    assert not item.isHidden()
    assert item.text().startswith("1 ")
    item.open_popover()
    popover = item.popover
    assert len(popover.rows) == 1
    from PySide6.QtWidgets import QPushButton
    stop = popover.rows[0].findChild(QPushButton)
    stop.click()
    assert handle.cancelled
    release.set()
    qtbot.waitUntil(lambda: item.isHidden(), timeout=3000)
    popover.close()


def test_activity_popover_empty_state(window, qtbot):
    item = window.status_items.activity
    item.open_popover()
    from PySide6.QtWidgets import QLabel
    assert len(item.popover.rows) == 1 and isinstance(item.popover.rows[0], QLabel)
    item.popover.close()


# ---- command palette


def test_palette_lists_commands_tabs_and_paths_and_runs_them(window, qtbot):
    tab = window.open_path(DEMO)
    _settle(qtbot)
    window.commands.action("view.palette").trigger()
    palette = window.command_palette
    assert palette.isVisible() and palette.edit.text() == ">"
    kinds = {palette.list.item(i).data(0x0100).kind for i in range(palette.list.count())}
    assert kinds == {"command"}
    palette.edit.setText("/dutosProducao/0")
    assert palette.current().kind == "path"
    palette.accept()
    assert not palette.isVisible()
    assert tab.docs.selection == "/dutosProducao/0"
    window.show_palette("zzzzqqq")
    assert window.command_palette.list.isHidden() and not window.command_palette.empty.isHidden()
    window.command_palette.close()


def test_palette_command_entry_runs_its_action(window, qtbot):
    window.open_path(DEMO)
    _settle(qtbot)
    window.show_palette(">")
    palette = window.command_palette
    keys = [palette.list.item(i).data(0x0100).key for i in range(palette.list.count())]
    assert "file.saveAs" in keys and "view.palette" not in keys and "edit.undo" not in keys  # disabled: hidden
    palette.edit.setText(">painel inferior")
    before = window.bottom.isVisible()
    for i in range(palette.list.count()):
        if palette.list.item(i).data(0x0100).key == "view.bottom":
            palette.list.setCurrentRow(i)
    palette.accept()
    assert window.bottom.isVisible() != before


# ---- small screens and the responsive Tramo


def test_window_minimum_is_1024_by_640_and_it_fits_small_laptops(window, qtbot):
    window.open_path(DEMO)
    _settle(qtbot)
    assert window.minimumSize().toTuple() == (1024, 640)
    assert window.minimumSizeHint().height() <= 640  # every page, even with stacked panes
    for size in ((1366, 768), (1280, 720)):
        window.resize(*size)
        _settle(qtbot)
        assert window.size().toTuple() == size


def test_width_classes():
    from marlim3_ui.ui.overview import responsive as r

    assert r.width_class(1920) == r.WIDE and r.width_class(1600) == r.WIDE
    assert r.width_class(1599) == r.MEDIUM and r.width_class(1200) == r.MEDIUM
    assert r.width_class(1199) == r.NARROW


def test_medium_width_moves_ajuda_contextual_to_a_drawer(window, qtbot):
    window.resize(1700, 900)
    tab = window.open_path(DEMO)
    _settle(qtbot)
    assert tab.tramo.mode == "wide" and not tab.work.is_detached("help")
    window.resize(1366, 800)
    _settle(qtbot)
    drawer, rail = tab.tramo.drawer, tab.overview.rail
    assert tab.tramo.mode == "medium" and tab.work.is_detached("help")
    assert not drawer.isVisible() and rail.isVisible()
    rail.click()
    assert drawer.isVisible() and not rail.isVisible()
    assert window.commands.action("view.inspector").isChecked()
    qtbot.keyClick(drawer, Qt.Key_Escape)
    assert not drawer.isVisible() and rail.isVisible()
    tab.show_view("table")  # Tabela has the width: Ajuda Contextual back in place
    assert not tab.work.is_detached("help") and tab.inspector.parent() is tab.work
    tab.show_view("overview")
    window.resize(1700, 900)
    _settle(qtbot)
    assert not tab.work.is_detached("help") and tab.work.count() == 2


def test_narrow_width_shows_the_columns_as_tabs(window, qtbot):
    tab = window.open_path(DEMO)
    window.resize(1100, 700)
    _settle(qtbot)
    ov = tab.overview
    assert tab.tramo.mode == "narrow" and not ov.columns.isHidden()
    assert not ov.full.isHidden() and ov.slot.isHidden()
    ov.columns.buttons["model"].click()
    assert ov.full.isHidden() and not ov.slot.isHidden()
    window.resize(1700, 900)
    _settle(qtbot)
    assert ov.columns.isHidden() and not ov.full.isHidden() and not ov.slot.isHidden()


def test_tramo_split_is_remembered_per_width_class(window, qtbot):
    from marlim3_ui.app import preferences as pref

    tab = window.open_path(DEMO)
    window.resize(1700, 900)
    _settle(qtbot)
    tab.overview.split.setSizes([900, 600])
    tab.memory.save()
    wide = window.prefs.get(pref.PANE_SIZES.of("overview"))
    window.resize(1366, 800)
    _settle(qtbot)
    tab.overview.split.setSizes([400, 800])
    tab.memory.save()
    assert window.prefs.get(pref.PANE_SIZES.of("overview")) == wide  # the wide sizes are kept
    medium = window.prefs.get(pref.PANE_SIZES.of("overview.medium"))
    assert medium[0] < medium[1]
    window.resize(1700, 900)
    _settle(qtbot)
    a, b = tab.overview.split.sizes()
    assert a > b  # back to the wide split


def test_series_picker_chips(window, qtbot):
    tab = window.open_path(DEMO)
    _settle(qtbot)
    amb = tab.xy.ambient
    picker = amb.series
    assert set(picker.chips) == picker.selected() == amb.selected
    picker.actions_["rugosidade"].setChecked(True)
    assert "rugosidade" in picker.chips and "rugosidade" in amb.selected
    picker.chips["rugosidade"].click()
    assert "rugosidade" not in picker.chips and "rugosidade" not in amb.selected
    picker.set_selected(set())
    assert not picker.chips and amb.selected == set()


# ---- start page


def test_start_page_lists_pinned_files_first_and_pins_from_the_menu_or_the_row(window, qtbot, tmp_path):
    from marlim3_ui.app import preferences as pref

    a, b = tmp_path / "a.mr3", tmp_path / "b.mr3"
    for f in (a, b):
        f.write_text("{}")
    window.prefs.set(pref.RECENT_FILES, [str(a), str(b)])
    window.show_page("models")
    start = window.start
    start.refresh()
    assert [start.recent.item(i).data(Qt.UserRole) for i in range(2)] == [str(a), str(b)]
    start.toggle_pin(str(b))
    assert [start.recent.item(i).data(Qt.UserRole) for i in range(2)] == [str(b), str(a)]
    assert start.recent.item(0).data(Qt.UserRole + 1) is True
    window.prefs.set(pref.RECENT_FILES, [str(a)])  # pushed out of the recent list: a pin stays
    start.refresh()
    assert start.recent.count() == 2
    window.forget_recent(str(b))
    assert window.prefs.get(pref.PINNED_FILES) == []
    rect = start.recent.visualItemRect(start.recent.item(0))  # the pin at the end of the row
    qtbot.mouseClick(start.recent.viewport(), Qt.LeftButton, pos=start.recent.itemDelegate().pin_rect(rect).center())
    assert window.prefs.get(pref.PINNED_FILES) == [str(a)]


def test_start_page_demo_cards_and_engine_card(window, qtbot):
    window.show_page("models")
    start = window.start
    start.refresh()
    from marlim3_ui.core import demos

    groups = [g for g in demos.list_demos() if g[1]]
    cards = [start.demos.itemAt(i).widget() for i in range(start.demos.count())]
    cards = [c for c in cards if c.objectName() == "demoCard"]
    assert len(cards) == min(len(groups), 6)
    assert start.more_demos.isHidden() == (len(groups) <= 6)
    assert start.engine_name.text()


def test_drop_overlay_shows_while_dragging(window, qtbot):
    _settle(qtbot)
    overlay = window.drop_overlay
    assert overlay.isHidden()
    overlay.cover()
    assert overlay.isVisible() and overlay.geometry() == overlay.parentWidget().rect()
    overlay.hide()


# ---- the window module stays small (phase 3: behaviour lives in ui/shell and app/workspace)


def test_main_window_and_shell_modules_stay_under_300_lines():
    ui = Path(__file__).resolve().parents[1] / "marlim3_ui" / "ui"
    for f in [ui / "main_window.py", *sorted((ui / "shell").glob("*.py"))]:
        n = len(f.read_text(encoding="utf-8").splitlines())
        assert n < 300, f"{f.name}: {n} lines"


def test_workspace_keeps_recent_and_pinned_files(tmp_path):
    from marlim3_ui.app import preferences as pref
    from marlim3_ui.app.preferences import Preferences
    from marlim3_ui.app.workspace import Workspace

    prefs = Preferences.of(QSettings(str(tmp_path / "p.ini"), QSettings.IniFormat))
    ws = Workspace()
    seen = []
    ws.recentChanged.connect(lambda: seen.append(1))
    for i in range(pref.MAX_RECENT + 2):
        ws.remember(prefs, f"/m/{i}.mr3")
    ws.remember(prefs, "/m/3.mr3")
    recent = ws.recent(prefs)
    assert recent[0] == "/m/3.mr3" and len(recent) == pref.MAX_RECENT and recent.count("/m/3.mr3") == 1
    ws.toggle_pin(prefs, "/m/5.mr3")
    assert prefs.get(pref.PINNED_FILES) == ["/m/5.mr3"]
    ws.forget(prefs, "/m/5.mr3")
    assert "/m/5.mr3" not in ws.recent(prefs) and prefs.get(pref.PINNED_FILES) == []
    assert len(seen) == pref.MAX_RECENT + 5
    assert ws.find_tab("/nowhere.mr3") is None and ws.session_paths() == []
