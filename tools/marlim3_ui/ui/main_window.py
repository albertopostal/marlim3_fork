"""Main window: activity bar, document tabs, toolbar, menus and status bar.

Layout::

    ┌──┬──────────────────────────────────────────────┐
    │▣ │ toolbar: Abrir Salvar │ ▶ Rodar ▾ ■ │ status    │
    │▶ ├──────────────────────────────────────────────┤
    │📈│ caso1.mr3 ● × │ caso2.mr3 × │                  │
    │🛠│ page (Modelos · Simulação · Resultados · …)   │
    │⚙ │                                              │
    └──┴──────────────────────────────────────────────┘

Several models stay open as tabs; a tab can move to a new window. The pages
that serve the whole window read the current tab through ``ActiveDocument``.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QPoint, QSettings, QSize, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from . import live
from .live import Retranslatable, Themed, broadcast_theme
from .. import __version__
from ..app import preferences as pref
from ..app.commands import DEMOS, RECENT, TOOLBAR, AppState
from ..app.context import context
from ..app.preferences import MAX_RECENT, Preferences
from ..core import i18n
from ..core import results as results_mod
from ..core.i18n import tr
from ..core.jobs import path_key
from ..resources import app_icon_path
from . import errors, theme
from .active_document import ActiveDocument
from .bottom_panel import BottomPanel
from .command_actions import CommandActions
from .document_tab import DocumentTab, reveal_in_folder
from .document_tabs import DocumentTabWidget
from .icons import icon
from .components.buttons import SplitButton
from .components.status_chip import StatusChip
from .components.toast import Toast
from .results_page import ResultsPage
from .run_controller import RunController
from ..app.services import services
from .settings_page import PreferencesDialog
from .simulation_page import SimulationPage
from .tools_page import ToolsPage
from .widgets import Banner

log = logging.getLogger(__name__)


def windows() -> list[MainWindow]:
    """Every open window, in the order they opened (``context().workspace``)."""
    return context().workspace.windows

# (page name, icon, label key)
PAGES = (
    ("models", "home", "nav.models"),
    ("simulation", "simulation", "app.tab.simulation"),
    ("results", "results", "app.tab.results"),
    ("tools", "tools", "app.tab.tools"),
)
SETTINGS_PAGE = ("settings", "preferences", "prefs.title")  # opens the Preferências dialog
MODEL_SUFFIXES = (".mr3", ".json")


def _same_file(a: Path, b: Path) -> bool:
    return path_key(Path(a)) == path_key(Path(b))


def find_tab(path: Path) -> tuple[MainWindow, DocumentTab] | None:
    """The window and tab that already show ``path``, in any window."""
    for w in windows():
        for t in w.documents.all_tabs():
            if t.path is not None and _same_file(t.path, path):
                return w, t
    return None


class ActivityBar(Themed, QFrame):
    """Slim vertical navigation: one icon per page, the settings at the bottom."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("activityBar")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(8, 8, 8, 8)
        self.lay.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QToolButton] = {}
        self.icons: dict[str, str] = {}
        for name, ico, _key in PAGES:
            self._add(name, ico)
        self.lay.addStretch(1)
        self._add(*SETTINGS_PAGE[:2], page=False)

    def _add(self, name: str, ico: str, page: bool = True) -> None:
        b = QToolButton(objectName="activity", checkable=page)
        b.setIconSize(QSize(24, 24))
        b.setFixedSize(QSize(44, 44))
        b.setAutoRaise(True)
        if page:
            self.group.addButton(b)
        self.buttons[name] = b
        self.icons[name] = ico
        self.lay.addWidget(b, 0, Qt.AlignHCenter)

    def apply_theme(self) -> None:
        for name, b in self.buttons.items():
            b.setIcon(icon(self.icons[name], color="text_subtle", active="text"))


class StartPage(Retranslatable, QWidget):
    """Shown when no model is open: open, add results and the recent files."""

    def __init__(self, window: MainWindow):
        super().__init__()
        self.window_ = window
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        col = QVBoxLayout()
        col.addStretch(1)
        self.title = QLabel(objectName="startTitle")
        self.subtitle = QLabel(objectName="emptyHint")
        self.subtitle.setWordWrap(True)
        col.addWidget(self.title)
        col.addWidget(self.subtitle)
        col.addSpacing(16)
        row = QHBoxLayout()
        self.open_btn = QPushButton()
        self.open_btn.setProperty("role", "primary")
        self.open_btn.clicked.connect(window.open_dialog)
        self.results_btn = QPushButton()
        self.results_btn.clicked.connect(window.add_results_dialog)
        row.addWidget(self.open_btn)
        row.addWidget(self.results_btn)
        row.addStretch(1)
        col.addLayout(row)
        col.addSpacing(20)
        self.recent_title = QLabel(objectName="sectionTitle")
        col.addWidget(self.recent_title)
        self.recent = QListWidget(objectName="recentList")
        self.recent.setMinimumWidth(520)
        self.recent.setMaximumHeight(320)
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._menu)
        self.recent.itemActivated.connect(lambda item: window.open_path(item.data(Qt.UserRole)))
        col.addWidget(self.recent)
        col.addStretch(2)
        outer.addLayout(col, 3)
        outer.addStretch(1)
        self.retranslate()

    def refresh(self) -> None:
        self.recent.clear()
        for p in self.window_.recent_files():
            if not Path(p).exists():
                continue
            item = QListWidgetItem(f"{Path(p).name}\n{Path(p).parent}")
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self.recent.addItem(item)
        has = self.recent.count() > 0
        self.recent.setVisible(has)
        self.recent_title.setVisible(has)

    def _menu(self, pos) -> None:
        item = self.recent.itemAt(pos)
        if item is None:
            return
        path = item.data(Qt.UserRole)
        menu = QMenu(self)
        menu.addAction(tr("toolbar.open"), lambda: self.window_.open_path(path))
        menu.addAction(tr("doc.reveal"), lambda: reveal_in_folder(Path(path)))
        menu.addAction(tr("doc.copyPath"), lambda: QApplication.clipboard().setText(path))
        menu.addSeparator()
        menu.addAction(tr("start.removeRecent"), lambda: self.window_.forget_recent(path))
        menu.exec(self.recent.viewport().mapToGlobal(pos))

    def retranslate(self) -> None:
        self.title.setText(tr("start.title"))
        self.subtitle.setText(tr("start.subtitle"))
        self.open_btn.setText(tr("app.openButton"))
        self.results_btn.setText(tr("start.addResults"))
        self.recent_title.setText(tr("start.recent"))
        self.refresh()

    def showEvent(self, e) -> None:  # noqa: N802 - Qt API
        self.refresh()
        super().showEvent(e)


class MainWindow(Retranslatable, Themed, QMainWindow):
    def __init__(self, prefs: Preferences | QSettings | None = None):
        super().__init__()
        self.prefs = Preferences.of(prefs) if prefs is not None else services().prefs
        self.svc = services()
        self.workspace = context().workspace
        self.docs = ActiveDocument(self)
        self._idle_runs = RunController(self.docs, self)  # stands in when no tab is open
        self.engine_id: str | None = None  # this window's engine choice (None = default)
        self._connections: dict[DocumentTab, list] = {}
        self._last_tab: DocumentTab | None = None
        self.setWindowIcon(QIcon(str(app_icon_path())))
        self.setAcceptDrops(True)
        self.resize(1480, 900)

        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.activity = ActivityBar()
        row.addWidget(self.activity)
        right = QWidget(objectName="workspace")
        col = QVBoxLayout(right)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        row.addWidget(right, 1)

        self.banner = Banner()  # application-wide messages (documents have their own)
        banner_wrap = QWidget()
        bw = QVBoxLayout(banner_wrap)
        bw.setContentsMargins(12, 8, 12, 0)
        bw.addWidget(self.banner)
        col.addWidget(banner_wrap)

        self.documents = DocumentTabWidget()
        self.start = StartPage(self)
        self.models = QStackedWidget()
        self.models.addWidget(self.start)
        self.models.addWidget(self.documents)
        self.simulation = SimulationPage(self.docs, self)
        self.results = ResultsPage(self.docs, self)
        self.tools = ToolsPage(self.docs, self)
        self.preferences = PreferencesDialog(self.docs, self)
        self.settings_page = self.preferences.page
        self.pages = QStackedWidget()
        self._page_widgets = {"models": self.models, "simulation": self.simulation, "results": self.results,
                              "tools": self.tools}
        for w in self._page_widgets.values():
            self.pages.addWidget(w)
        self.bottom = BottomPanel(self)
        self.bottom.closed.connect(lambda: self.set_bottom_visible(False))
        self.vsplit = QSplitter(Qt.Vertical)
        self.vsplit.setChildrenCollapsible(False)
        self.vsplit.setHandleWidth(5)
        self.vsplit.addWidget(self.pages)
        self.vsplit.addWidget(self.bottom)
        self.vsplit.setStretchFactor(0, 1)
        self.bottom.setMinimumHeight(90)
        sizes = self.prefs.get(pref.BOTTOM_SPLITTER)
        try:
            self.vsplit.setSizes([int(x) for x in sizes] if sizes else [700, 200])
        except (TypeError, ValueError):
            self.vsplit.setSizes([700, 200])
        self.vsplit.splitterMoved.connect(
            lambda *_: self.prefs.set(pref.BOTTOM_SPLITTER, self.vsplit.sizes()))
        self.bottom.setVisible(self.prefs.get(pref.BOTTOM_VISIBLE))
        col.addWidget(self.vsplit, 1)
        self.setCentralWidget(central)
        for name, b in self.activity.buttons.items():
            b.clicked.connect(lambda _c=False, n=name: self.show_page(n))

        self.commands = CommandActions(self)  # every action, its shortcut, icon and enabled state
        self._build_toolbar()
        self._build_status_bar()
        self._build_menus()
        self.activity.apply_theme()
        self._retranslate_chrome()

        self.docs.changed.connect(self._update_status_bar)  # after the Problemas list refreshed
        self.documents.currentChanged.connect(self._current_changed)
        self.documents.bar.closeRequested.connect(lambda i: self.close_tab(self.documents.tab(i)))
        self.documents.bar.detachRequested.connect(self._detach_index)
        self.documents.bar.menuRequested.connect(self._tab_menu)
        self.svc.error.connect(lambda m: self._global(m, True))
        self.svc.notice.connect(lambda m: self._global(m, False))
        self.svc.progress.connect(lambda _tool, m: self.statusBar().showMessage(m, 6000))
        self.svc.jobsChanged.connect(lambda *_: self._update_status_bar())
        self.svc.settingsChanged.connect(self._update_status_bar)
        self.svc.settingsChanged.connect(self._update_toolbar)
        if self.svc.settings_error:
            self.banner.show_message("error", tr("settings.invalidFile", error=self.svc.settings_error))
        geometry = self.prefs.get(pref.WINDOW_GEOMETRY)
        if geometry is None or not self.restoreGeometry(geometry):
            self._fit_to_screen()
        self.show_page("simulation")  # without a document the window opens on Simulação
        self._update_all()
        self.workspace.add_window(self)

    def _fit_to_screen(self) -> None:
        """First run: the default size, shrunk to the work area (taskbar excluded) and centred."""
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        w = min(1480, int(area.width() * 0.95))
        h = min(900, int(area.height() * 0.9))
        self.resize(w, h)
        self.move(area.x() + (area.width() - w) // 2, area.y() + (area.height() - h) // 2)

    # ---- current tab

    def current_tab(self) -> DocumentTab | None:
        return self.documents.current()

    @property
    def runs(self) -> RunController:
        tab = self.current_tab()
        return tab.runs if tab else self._idle_runs

    def _current_changed(self, _index: int) -> None:
        if self._last_tab is not None and self._last_tab in self._connections:
            self._last_tab.docs.flush()  # drafts of the tab being left (spec §3.2)
        tab = self.current_tab()
        self._last_tab = tab
        self.docs.set_controller(tab.docs if tab else None)
        self.models.setCurrentIndex(1 if tab else 0)
        self._update_all()

    # ---- pages

    def show_page(self, name: str) -> None:
        if name == "settings":
            self.open_preferences()
            return
        self.docs.flush()
        self.pages.setCurrentWidget(self._page_widgets[name])
        self.activity.buttons[name].setChecked(True)

    def current_page(self) -> str:
        w = self.pages.currentWidget()
        return next(n for n, p in self._page_widgets.items() if p is w)

    # ---- toolbar, status bar, menus

    def _build_toolbar(self) -> None:
        tb = QToolBar(objectName="mainToolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        tb.setContextMenuPolicy(Qt.PreventContextMenu)
        self.addToolBar(Qt.TopToolBarArea, tb)
        self.toolbar = tb
        self.commands.fill_toolbar(tb, TOOLBAR)
        tb.addSeparator()
        self.run_btn = SplitButton(objectName="runButton")  # run; the arrow picks the engine
        self.engine_menu = self.run_btn.menu_
        self.engine_menu.aboutToShow.connect(self._fill_engine_menu)
        self.run_btn.clicked.connect(self.run_current)
        self.run_action = tb.addWidget(self.run_btn)
        self.stop_btn = QToolButton(objectName="stopButton")
        self.stop_btn.clicked.connect(lambda: self.runs.stop())
        self.stop_action = tb.addWidget(self.stop_btn)
        self.status_chip = StatusChip()
        chip_wrap = QWidget()
        cl = QHBoxLayout(chip_wrap)
        cl.setContentsMargins(12, 0, 0, 0)
        cl.addWidget(self.status_chip)
        self.chip_action = tb.addWidget(chip_wrap)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)

    def _fill_engine_menu(self) -> None:
        self.engine_menu.clear()
        group = QActionGroup(self.engine_menu)
        default = self.svc.settings.default_engine()
        title = self.engine_menu.addAction(tr("toolbar.engine"))
        title.setEnabled(False)
        a = self.engine_menu.addAction(tr("toolbar.engine.default", name=default.name if default else "—"))
        a.setCheckable(True)
        a.setChecked(self.engine_id is None)
        a.triggered.connect(lambda: self.set_engine(None))
        group.addAction(a)
        for e in self.svc.settings.engines:
            if not e.enabled:
                continue
            a = self.engine_menu.addAction(e.name)
            a.setCheckable(True)
            a.setChecked(self.engine_id == e.id)
            a.triggered.connect(lambda _c=False, i=e.id: self.set_engine(i))
            group.addAction(a)
        self.engine_menu.addSeparator()
        self.engine_menu.addAction(tr("menu.engine"), self.configure_engine)

    def set_engine(self, engine_id: str | None) -> None:
        self.engine_id = engine_id
        for t in self.documents.all_tabs():
            t.runs.set_engine(engine_id)
        self._idle_runs.set_engine(engine_id)
        self._update_toolbar()
        self._update_status_bar()

    def _build_status_bar(self) -> None:
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.sb_running = QLabel(objectName="muted")
        self.sb_engine = QLabel(objectName="muted")
        self.problems_btn = QToolButton(objectName="statusButton")
        self.problems_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.problems_btn.setIconSize(QSize(14, 14))
        self.problems_btn.setAutoRaise(True)
        self.problems_btn.clicked.connect(self.toggle_problems)
        sb.addPermanentWidget(self.problems_btn)  # permanent: never drawn over the messages
        sb.addPermanentWidget(self.sb_running)
        sb.addPermanentWidget(self.sb_engine)

    def _build_menus(self) -> None:
        """The menu bar, generated from ``app/commands.py`` (relabelled in place on a language change)."""
        dynamic = self.commands.build_menu_bar(self.menuBar())
        self.recent_menu, self.demos_menu = dynamic[RECENT], dynamic[DEMOS]
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self.demos_menu.aboutToShow.connect(self._fill_demos)
        self._update_actions()

    def _action(self, menu, text: str, slot) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(slot)
        menu.addAction(action)
        return action

    # ---- command targets (app/commands.py names these methods)

    def state(self, tab: DocumentTab | None = None) -> AppState:
        """What the commands' enabled and checked states depend on, for ``tab`` (default: the current one)."""
        tab = tab if tab is not None else self.current_tab()
        doc = tab.docs.doc if tab is not None else None
        runs = tab.runs if tab is not None else self.runs
        job = runs.current_job() if tab is not None else None
        bottom = getattr(self, "bottom", None)
        return AppState(
            has_tab=tab is not None, has_doc=doc is not None, has_path=bool(tab is not None and tab.path),
            dirty=bool(tab is not None and tab.is_dirty_now()),
            any_dirty=any(t.is_dirty_now() for t in self.documents.all_tabs()),
            can_undo=bool(doc and doc.can_undo), can_redo=bool(doc and doc.can_redo),
            can_sort=bool(doc and doc.visual_ok and tab.docs.schema), can_run=bool(runs.can_run()[0]),
            running=bool(job and results_mod.is_active(job.state) and job.state != "stopping"),
            has_results=bool(tab is not None and tab.runs.result_folder()), has_closed=bool(self.workspace.closed),
            tab_count=self.documents.count(), tab_index=self.documents.indexOf(tab) if tab is not None else -1,
            explorer=bool(tab is not None and tab.panel_visible("explorer")),
            inspector=bool(tab is not None and tab.panel_visible("inspector")),
            bottom=bool(bottom is not None and bottom.isVisibleTo(self)), theme=theme.mode(),
            language=i18n.language(), restore_session=self.restore_enabled(), full_screen=self.isFullScreen())

    def undo(self) -> None:
        self.docs.undo()

    def redo(self) -> None:
        self.docs.redo()

    def sort_by_schema(self) -> None:
        self.docs.sort_by_schema()

    def reload_current(self) -> None:
        self.docs.reload()

    def move_current_tab(self) -> None:
        self.detach_tab(self.current_tab())

    def set_restore_enabled(self, on: bool) -> None:
        self.prefs.set(pref.RESTORE_SESSION, bool(on))

    def toggle_full_screen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def cycle_tab(self, step: int) -> None:
        n = self.documents.count()
        if n:
            self.documents.setCurrentIndex((self.documents.currentIndex() + step) % n)

    def stop_current(self) -> None:
        self.runs.stop()

    def stop_all(self) -> None:
        self.svc.jobs.stop_all()

    def export_tplppl_current(self) -> None:
        self.runs.export_tplppl(self)

    def open_current_external(self) -> None:
        if self.current_tab() is not None:
            self.current_tab().open_external()

    def reveal_current(self) -> None:
        if self.current_tab() is not None:
            self.current_tab().reveal()

    def open_logs(self) -> None:
        errors.open_log_folder()

    def save_tab(self, tab: DocumentTab) -> None:
        tab.save()

    def copy_tab_path(self, tab: DocumentTab) -> None:
        QApplication.clipboard().setText(str(tab.path))

    def reveal_tab(self, tab: DocumentTab) -> None:
        tab.reveal()

    def open_tab_external(self, tab: DocumentTab) -> None:
        tab.open_external()

    # ---- recent files

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        recent = [p for p in self.recent_files() if Path(p).exists()]
        if not recent:
            a = self.recent_menu.addAction(tr("menu.recent.empty"))
            a.setEnabled(False)
        for p in recent:
            self._action(self.recent_menu, p, lambda _c=False, path=p: self.open_path(path))

    def _fill_demos(self) -> None:
        """Every demo model in ``<UI folder>/demos``: one submenu per demo folder."""
        from ..core import demos

        self.demos_menu.clear()
        groups = demos.list_demos()
        if not groups:
            folder = demos.demos_folder()
            a = self.demos_menu.addAction(tr("menu.demos.empty", folder=str(folder or demos.DEMOS_DIR)))
            a.setEnabled(False)
            return
        for group, files in groups:
            target = self.demos_menu
            if group:  # an explicit parent keeps the submenu alive once this loop moves on
                target = QMenu(group, self.demos_menu)
                self.demos_menu.addMenu(target)
            for p in files:
                act = target.addAction(p.name, lambda _c=False, path=p: self.open_path(path))
                act.setToolTip(str(p))
            target.setToolTipsVisible(True)
        self.demos_menu.addSeparator()
        folder = demos.demos_folder()
        self.demos_menu.addAction(tr("menu.demos.openFolder"),
                                  lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))

    def recent_files(self) -> list[str]:
        return self.prefs.get(pref.RECENT_FILES)

    def _remember(self, path: Path) -> None:
        recent = [str(path)] + [p for p in self.recent_files() if p != str(path)]
        self.prefs.set(pref.RECENT_FILES, recent[:MAX_RECENT])
        for w in windows():
            w.start.refresh()

    def forget_recent(self, path: str) -> None:
        self.prefs.set(pref.RECENT_FILES, [p for p in self.recent_files() if p != path])
        for w in windows():
            w.start.refresh()

    # ---- state shown in the chrome

    def _update_all(self) -> None:
        self._update_title()
        self._update_actions()
        self._update_toolbar()
        self._update_status_bar()

    def _update_title(self) -> None:
        tab = self.current_tab()
        if tab is None:
            self.setWindowTitle(tr("app.title"))
        else:
            mark = "• " if tab.is_dirty_now() else ""
            self.setWindowTitle(f"{mark}{tab.title()} — {tr('app.title')}")

    def _update_actions(self) -> None:
        if hasattr(self, "commands") and hasattr(self, "run_btn"):
            self.commands.update(self.state())

    def _update_toolbar(self) -> None:
        if not hasattr(self, "run_btn"):
            return
        tab = self.current_tab()
        runs = self.runs
        ok, why = runs.can_run()
        self.run_btn.setEnabled(tab is not None)
        self.run_btn.setToolTip(why or (runs.engine.name if runs.engine else ""))
        self._update_actions()
        job = runs.current_job() if tab else None
        running = bool(job and results_mod.is_active(job.state))
        self.stop_action.setVisible(running)
        self.stop_btn.setEnabled(running and job.state != "stopping")
        self.chip_action.setVisible(tab is not None)
        if tab is not None:
            self.status_chip.set_state(runs.state, runs.status_error)

    def _update_status_bar(self) -> None:
        if not hasattr(self, "sb_engine"):
            return
        engine = self.runs.engine
        self.sb_engine.setText(tr("status.engine", name=engine.name) if engine else tr("status.noEngine"))
        active = [j for j in self.svc.jobs.jobs.values() if j.state in ("queued", "preparing", "running")]
        self.sb_running.setText(tr("status.runningCount", count=len(active)) if active else "")
        if hasattr(self, "bottom"):
            n = self.bottom.problem_count
            self.problems_btn.setText(str(n) if self.current_tab() else "")
            self.problems_btn.setVisible(self.current_tab() is not None)

    def _retranslate_chrome(self) -> None:
        for name, _ico, key in PAGES + (SETTINGS_PAGE,):
            b = self.activity.buttons[name]
            b.setToolTip(tr(key))
            b.setAccessibleName(tr(key))
        self.problems_btn.setToolTip(tr("bottom.toggleProblems"))
        self.run_btn.setText(tr("bar.run"))
        self.stop_btn.setText(tr("bar.stop"))
        self._apply_icons()

    def _apply_icons(self) -> None:
        self.run_btn.setIcon(icon("run", "success", active="success"))
        self.stop_btn.setIcon(icon("stop", "error", active="error"))
        self.problems_btn.setIcon(icon("warning", "warning", active="warning"))

    # ---- tabs

    def add_tab(self, tab: DocumentTab, focus: bool = True) -> None:
        conns = [
            (tab.titleChanged, lambda t=tab: self._tab_title_changed(t)),
            (tab.remember, self._remember),
            (tab.runs.statusChanged, self._tab_state_changed),
            (tab.runs.jobsChanged, self._tab_state_changed),
            (tab.docs.changed, self._tab_state_changed),
            (tab.panelToggled, self._panel_toggled),
        ]
        for sig, slot in conns:
            sig.connect(slot)
        self._connections[tab] = conns
        tab.runs.set_engine(self.engine_id)
        index = self.documents.addTab(tab, "")
        self.documents.refresh_title(tab)
        if focus:
            self.documents.setCurrentIndex(index)
            self.show_page("models")
        self._update_actions()

    def _take(self, tab: DocumentTab) -> None:
        """Remove ``tab`` from this window without destroying it."""
        for sig, slot in self._connections.pop(tab, []):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        if self._last_tab is tab:
            self._last_tab = None
        index = self.documents.indexOf(tab)
        if index >= 0:
            self.documents.removeTab(index)
        self._current_changed(self.documents.currentIndex())

    def _tab_title_changed(self, tab: DocumentTab) -> None:
        self.documents.refresh_title(tab)
        if tab is self.current_tab():
            self._update_title()
        self._update_actions()

    def _tab_state_changed(self, *_a) -> None:
        self._update_toolbar()
        self._update_actions()
        self._update_status_bar()

    # ---- panels

    def set_panel_visible(self, name: str, visible: bool) -> None:
        tab = self.current_tab()
        if tab is not None:
            tab.set_panel_visible(name, visible)

    def _panel_toggled(self, name: str, visible: bool) -> None:
        """A panel shown or hidden in one tab follows in the window's other tabs."""
        for t in self.documents.all_tabs():
            t.set_panel_visible(name, visible)
        self._update_actions()

    def set_bottom_visible(self, visible: bool) -> None:
        if not visible:
            self.docs.flush()
        self.bottom.setVisible(visible)
        self.prefs.set(pref.BOTTOM_VISIBLE, bool(visible))
        self._update_actions()

    def toggle_problems(self) -> None:
        showing = self.bottom.isVisible() and self.bottom.tabs.currentWidget() is self.bottom.problems
        if showing:
            self.set_bottom_visible(False)
        else:
            self.set_bottom_visible(True)
            self.bottom.show_problems()

    def focus_tab(self, tab: DocumentTab) -> None:
        self.documents.setCurrentWidget(tab)
        self.show_page("models")
        self.raise_()
        self.activateWindow()

    def close_tab(self, tab: DocumentTab | None, ask: bool = True) -> bool:
        if tab is None:
            return False
        if ask and not tab.maybe_close():
            return False
        if tab.path is not None:
            self.workspace.remember_closed(str(tab.path))
        self._take(tab)
        tab.shutdown()
        tab.setParent(None)
        tab.deleteLater()
        self._update_actions()
        return True

    def close_current_tab(self) -> None:
        self.close_tab(self.current_tab())

    def close_others(self, keep: DocumentTab) -> None:
        for t in [t for t in self.documents.all_tabs() if t is not keep]:
            if not self.close_tab(t):
                return

    def close_right(self, of: DocumentTab) -> None:
        index = self.documents.indexOf(of)
        for t in self.documents.all_tabs()[index + 1:]:
            if not self.close_tab(t):
                return

    def reopen_closed(self) -> None:
        while (path := self.workspace.pop_closed()) is not None:
            if Path(path).is_file():
                self.open_path(path)
                break
        self._update_actions()

    def _detach_index(self, index: int, pos: QPoint) -> None:
        tab = self.documents.tab(index)
        if tab is not None and self.documents.count() > 1:
            self.detach_tab(tab, pos)

    def detach_tab(self, tab: DocumentTab | None, pos: QPoint | None = None) -> MainWindow | None:
        """Move ``tab`` to a new window. The document, its undo history and drafts move with it."""
        if tab is None:
            return None
        tab.docs.flush()
        self._take(tab)
        w = MainWindow(self.prefs)
        w.setAttribute(Qt.WA_DeleteOnClose)
        w.set_engine(self.engine_id)
        w.resize(self.size())
        if pos is not None:
            w.move(pos - QPoint(120, 30))
        else:
            w.move(self.pos() + QPoint(40, 40))
        w.add_tab(tab)
        w.show()
        return w

    def _tab_menu(self, index: int, pos: QPoint) -> None:
        menu = self.build_tab_menu(index)
        if menu is not None:
            menu.exec(pos)

    def build_tab_menu(self, index: int) -> QMenu | None:
        tab = self.documents.tab(index)
        if tab is None:
            return None
        return self.commands.build_tab_menu(self, self.state(tab), tab)

    # ---- messages

    def _global(self, message: str, error: bool) -> None:
        """Application-wide messages go to the active window (or the only one)."""
        if not (self.isActiveWindow() or len(windows()) <= 1 or QApplication.activeWindow() is None):
            return
        if error:
            log.warning("error shown: %s", message)
            self.banner.show_message("error", message)
        else:
            self.notify(message)
            if self.banner.isVisible() and self.banner.property("kind") == "info":
                self.banner.hide()

    # ---- drag and drop: models open as tabs, DAT folders go to Resultados

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        models = [p for p in paths if p.suffix.lower() in MODEL_SUFFIXES and p.is_file()]
        folders = [p for p in paths if p.is_dir()]
        for p in models:
            self.open_path(p)
        if folders:
            self.show_results(folders)

    # ---- commands

    def open_dialog(self) -> None:
        recent = self.recent_files()
        start = str(Path(recent[0]).parent) if recent else str(Path.home())
        paths, _ = QFileDialog.getOpenFileNames(self, tr("dialog.open.title"), start, tr("dialog.open.filter"))
        for p in paths:
            self.open_path(p)

    def open_path(self, path: str | Path, focus: bool = True) -> DocumentTab | None:
        """Open ``path`` in a new tab, or focus the tab (in any window) that already shows it."""
        p = Path(path).expanduser()
        p = p.resolve() if p.exists() else p
        found = find_tab(p)
        if found is not None:
            w, tab = found
            if focus:
                w.focus_tab(tab)
            return tab
        tab = DocumentTab(self.prefs)
        errors: list[str] = []

        def collect(message: str) -> None:
            errors.append(message)

        tab.docs.error.connect(collect)
        if not tab.open(p):
            self.banner.show_message("error", "\n".join(errors) or str(p))
            tab.shutdown()
            tab.deleteLater()
            return None
        tab.docs.error.disconnect(collect)
        self._remember(tab.path)
        self.add_tab(tab, focus=focus)
        tab.check_unreconciled()
        return tab

    def add_results_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("start.addResults"), str(Path.home()))
        if folder:
            self.show_results([Path(folder)])

    def new_window(self, path: str | Path | None = None) -> MainWindow:
        w = MainWindow(self.prefs)
        w.setAttribute(Qt.WA_DeleteOnClose)
        w.show()
        if path:
            w.open_path(path)
        return w

    def save(self) -> bool:
        tab = self.current_tab()
        return tab.save() if tab else False

    def save_as(self) -> bool:
        tab = self.current_tab()
        return tab.save_as() if tab else False

    def save_all(self) -> bool:
        for t in self.documents.all_tabs():
            if t.dirty and not t.save():
                return False
        return True

    def run_current(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            self.run_tab(tab)

    def run_tab(self, tab: DocumentTab) -> None:
        ok, why = tab.runs.can_run()
        if not ok:
            tab.banner.show_message("error", why)
            return
        tab.runs.run(tab)

    def add_tab_to_batch(self, tab: DocumentTab) -> None:
        if tab.path is None:
            return
        n = self.svc.add_to_batch([tab.path])
        self.svc.notice.emit(tr("batch.addedOne", path=tab.path) if n else tr("batch.already", path=tab.path))
        self.show_batch()

    def add_current_to_batch(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            self.add_tab_to_batch(tab)

    def show_batch(self) -> None:
        self.show_page("simulation")
        self.simulation.focus_batch()

    def open_current_results(self) -> None:
        folder = self.runs.result_folder()
        if folder is not None:
            self.show_results([folder])

    def show_results(self, folders: list[Path]) -> None:
        self.show_page("results")
        self.results.show_folders(folders)

    def configure_engine(self) -> None:
        self.open_preferences("engines")

    def open_preferences(self, section: str | None = None) -> None:
        self.docs.flush()
        self.preferences.open_section(section)

    def language(self) -> str:
        return i18n.language()

    def set_theme(self, name: str) -> None:
        """Theme mode (``theme.SYSTEM``, ``DARK`` or ``LIGHT``), for every window, at once."""
        self.prefs.set(pref.THEME, name)
        self._reapply_theme()

    def set_font_size(self, points: float) -> None:
        """Interface font size in points (0 = system default), for every window, at once."""
        self.prefs.set(pref.FONT_SIZE, float(points or 0))
        self._reapply_theme()

    def set_density(self, density: str) -> None:
        """``theme.COMFORTABLE`` or ``theme.COMPACT``, for every window, at once."""
        self.prefs.set(pref.DENSITY, density)
        self._reapply_theme()

    def _reapply_theme(self) -> None:
        theme.apply(QApplication.instance(), self.prefs.get(pref.THEME), self.prefs.get(pref.FONT_SIZE),
                    self.prefs.get(pref.DENSITY))
        broadcast_theme()  # every window and widget restyles itself

    def apply_theme(self) -> None:
        self._update_actions()  # the theme choice in the menu
        self._apply_icons()
        self.settings_page._fill_appearance()  # the menu and Preferências show the same choice
        self.bottom.problems.refresh()
        self._update_toolbar()

    def set_language(self, code: str) -> None:
        self.prefs.set(pref.LANGUAGE, code)
        live.set_language(code)  # every window and widget relabels itself, Qt's dialogs too

    def retranslate(self) -> None:
        self.commands.retranslate()  # menus and actions relabel in place
        self._retranslate_chrome()
        self._update_all()

    def copy_diagnostics(self) -> None:
        """Versions, platform, engines and the log file, for a bug report."""
        QApplication.clipboard().setText(errors.diagnostic_text())
        self.notify(tr("notice.diagnosticsCopied"), "success")

    def notify(self, message: str, kind: str = "info") -> None:
        """A notice that needs no action, as a toast over the window (errors use the banner instead)."""
        Toast.for_window(self).show_message(message, kind)

    def about(self) -> None:
        QMessageBox.about(self, tr("menu.about"), f"<b>Marlim 3</b> · {__version__}<br>{tr('about.text')}")

    # ---- session

    def restore_enabled(self) -> bool:
        return self.prefs.get(pref.RESTORE_SESSION)

    def save_session(self, paths: list[str] | None = None) -> None:
        if paths is None:
            paths = [str(t.path) for w in windows() for t in w.documents.all_tabs() if t.path is not None]
        self.prefs.set(pref.SESSION_FILES, paths)

    def restore_session(self) -> int:
        """Reopen the tabs of the previous session. Returns how many opened."""
        if not self.restore_enabled():
            return 0
        paths = self.prefs.get(pref.SESSION_FILES)
        opened = 0
        for p in paths:
            if Path(p).is_file() and self.open_path(p, focus=False) is not None:
                opened += 1
        if opened:
            self.documents.setCurrentIndex(self.documents.count() - 1)
            self.show_page("models")
        return opened

    def quit_all(self) -> None:
        self.save_session()
        self.workspace.quitting = True
        try:
            QApplication.closeAllWindows()
        finally:
            self.workspace.quitting = False

    def _confirm_unsaved(self) -> bool:
        """One prompt for every unsaved tab of this window. ``True`` when closing may go on."""
        tabs = self.documents.all_tabs()
        for t in tabs:
            t.docs.flush()
        dirty = [t for t in tabs if t.is_dirty_now()]
        if not dirty:
            return True
        if len(dirty) == 1:
            self.focus_tab(dirty[0])
            return dirty[0].maybe_close()
        listing = "\n".join(f"• {t.title()}" for t in dirty)
        answer = QMessageBox.warning(self, tr("dialog.unsavedMany.title"),
                                     tr("dialog.unsavedMany.text", list=listing),
                                     QMessageBox.SaveAll | QMessageBox.Discard | QMessageBox.Cancel,
                                     QMessageBox.SaveAll)
        if answer == QMessageBox.SaveAll:
            return all(t.save() for t in dirty)
        return answer == QMessageBox.Discard

    def closeEvent(self, event) -> None:
        if not self._confirm_unsaved():
            event.ignore()
            return
        last = len(windows()) == 1
        if last:
            active = [j for j in self.svc.jobs.jobs.values() if j.state in ("queued", "preparing", "running")]
            if active:
                answer = QMessageBox.question(self, tr("app.title"), tr("app.closeWithJobs", count=len(active)),
                                              QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
                if answer != QMessageBox.Yes:
                    event.ignore()
                    return
            if not self.workspace.quitting:
                self.save_session([str(t.path) for t in self.documents.all_tabs() if t.path is not None])
        self.prefs.set(pref.WINDOW_GEOMETRY, self.saveGeometry())
        for t in self.documents.all_tabs():
            t.shutdown()
        self._idle_runs.shutdown()
        self.workspace.remove_window(self)
        if not windows():
            self.svc.shutdown()  # cancel operations and stop jobs when the last window closes
        event.accept()
