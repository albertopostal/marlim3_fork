"""The shell's layout (phase 3): where content starts, what fits small screens, where controls live.

Run: ``QT_QPA_PLATFORM=offscreen uv run --group ui --group dev pytest tools/tests/test_ui_layout.py``
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPoint, QSettings, QStandardPaths  # noqa: E402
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
