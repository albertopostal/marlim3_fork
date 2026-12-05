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
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from .. import __version__
from ..core import i18n
from ..core import results as results_mod
from ..core.i18n import tr
from ..core.jobs import path_key
from ..resources import app_icon_path
from . import errors, theme
from .active_document import ActiveDocument
from .bottom_panel import BottomPanel
from .document_tab import DocumentTab, reveal_in_folder
from .document_tabs import DocumentTabWidget
from .icons import icon
from .components.buttons import SplitButton
from .components.status_chip import StatusChip
from .components.toast import Toast
from .plotting import submenu
from .results_page import ResultsPage
from .run_controller import RunController
from .services import services
from .settings_page import PreferencesDialog
from .simulation_page import SimulationPage
from .tools_page import ToolsPage
from .widgets import Banner

log = logging.getLogger(__name__)
MAX_RECENT = 10
MAX_CLOSED = 20
WINDOWS: list[MainWindow] = []
_THEME_WATCHED = False  # theme_changed is connected once for the app
CLOSED: list[str] = []  # recently closed tabs, application-wide (Reabrir aba fechada)
QUITTING = False  # Sair closes every window; the session is saved once, before

# (page name, icon, label key)
PAGES = (
    ("models", "home", "nav.models"),
    ("simulation", "simulation", "app.tab.simulation"),
    ("results", "results", "app.tab.results"),
    ("tools", "tools", "app.tab.tools"),
)
SETTINGS_PAGE = ("settings", "preferences", "prefs.title")  # opens the Preferências dialog
MODEL_SUFFIXES = (".mr3", ".json")


def _bool(value, default: bool) -> bool:
    if value is None:
        return default
    return value if isinstance(value, bool) else str(value).lower() not in ("false", "0")


def _same_file(a: Path, b: Path) -> bool:
    return path_key(Path(a)) == path_key(Path(b))


def find_tab(path: Path) -> tuple[MainWindow, DocumentTab] | None:
    """The window and tab that already show ``path``, in any window."""
    for w in WINDOWS:
        for t in w.documents.all_tabs():
            if t.path is not None and _same_file(t.path, path):
                return w, t
    return None


def theme_changed() -> None:
    """Restyle every window after the theme, font size or density changed (or the OS scheme did)."""
    for w in WINDOWS:
        for name, action in getattr(w, "theme_actions", {}).items():
            action.setChecked(name == theme.mode())
        w.apply_theme()


class ActivityBar(QFrame):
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


class StartPage(QWidget):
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


class MainWindow(QMainWindow):
    def __init__(self, prefs: QSettings):
        super().__init__()
        self.prefs = prefs
        self.svc = services()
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
        sizes = prefs.value("layout/bottomSplitter")
        try:
            self.vsplit.setSizes([int(x) for x in sizes] if sizes else [700, 200])
        except (TypeError, ValueError):
            self.vsplit.setSizes([700, 200])
        self.vsplit.splitterMoved.connect(
            lambda *_: self.prefs.setValue("layout/bottomSplitter", self.vsplit.sizes()))
        self.bottom.setVisible(_bool(prefs.value("layout/bottom"), False))
        col.addWidget(self.vsplit, 1)
        self.setCentralWidget(central)
        for name, b in self.activity.buttons.items():
            b.clicked.connect(lambda _c=False, n=name: self.show_page(n))

        self._build_toolbar()
        self._build_status_bar()
        self._build_menus()
        self._build_shortcuts()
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
        geometry = prefs.value("window/geometry")
        if geometry is None or not self.restoreGeometry(geometry):
            self._fit_to_screen()
        self.show_page("simulation")  # without a document the window opens on Simulação
        self._update_all()
        global _THEME_WATCHED
        if not _THEME_WATCHED:  # once for the app: the OS scheme changed while following the system
            theme.notifier().changed.connect(theme_changed)
            _THEME_WATCHED = True
        WINDOWS.append(self)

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
        self.tb_open = tb.addAction("", self.open_dialog)
        self.tb_save = tb.addAction("", self.save)
        self.tb_undo = tb.addAction("", lambda: self.docs.undo())
        self.tb_redo = tb.addAction("", lambda: self.docs.redo())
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
        mb = self.menuBar()
        for old in mb.findChildren(QMenu, options=Qt.FindDirectChildrenOnly):
            old.deleteLater()  # menus of the previous language
        mb.clear()
        f = submenu(mb, tr("menu.file"))
        self.act_open = self._action(f, tr("menu.open"), self.open_dialog, QKeySequence.Open)
        self.recent_menu = submenu(f, tr("menu.recent"))
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self.demos_menu = submenu(f, tr("menu.demos"))
        self.demos_menu.aboutToShow.connect(self._fill_demos)
        self.act_reopen = self._action(f, tr("menu.reopenClosed"), self.reopen_closed, "Ctrl+Shift+T")
        self._action(f, tr("menu.newWindow"), self.new_window, QKeySequence.New)
        f.addSeparator()
        self.act_save = self._action(f, tr("menu.save"), self.save, QKeySequence.Save)
        self.act_save_as = self._action(f, tr("menu.saveAs"), self.save_as, QKeySequence.SaveAs)
        self.act_save_all = self._action(f, tr("menu.saveAll"), self.save_all, "Ctrl+Alt+S")
        self.act_reload = self._action(f, tr("menu.reload"), lambda: self.docs.reload())
        f.addSeparator()
        self.act_close_tab = self._action(f, tr("menu.closeTab"), self.close_current_tab, QKeySequence.Close)
        self.act_move = self._action(f, tr("tab.moveToWindow"), lambda: self.detach_tab(self.current_tab()))
        f.addSeparator()
        self._action(f, tr("prefs.menu"), self.open_preferences, QKeySequence.Preferences)
        if QKeySequence(QKeySequence.Preferences).isEmpty():
            f.actions()[-1].setShortcut(QKeySequence("Ctrl+,"))
        f.addSeparator()
        self._action(f, tr("menu.quit"), self.quit_all, QKeySequence.Quit)

        e = submenu(mb, tr("menu.edit"))
        self.act_undo = self._action(e, tr("menu.undo"), lambda: self.docs.undo(), QKeySequence.Undo)
        self.act_redo = self._action(e, tr("menu.redo"), lambda: self.docs.redo(), QKeySequence.Redo)
        e.addSeparator()
        self.act_sort = self._action(e, tr("edit.sort"), lambda: self.docs.sort_by_schema())

        v = submenu(mb, tr("menu.view"))
        tm = submenu(v, tr("menu.theme"))
        group = QActionGroup(self)
        current = theme.mode()
        self.theme_actions: dict[str, QAction] = {}
        for name, key in ((theme.SYSTEM, "menu.theme.system"), (theme.DARK, "menu.theme.dark"),
                          (theme.LIGHT, "menu.theme.light")):
            a = QAction(tr(key), self, checkable=True, checked=current == name)
            a.triggered.connect(lambda _c=False, n=name: self.set_theme(n))
            group.addAction(a)
            tm.addAction(a)
            self.theme_actions[name] = a
        lm = submenu(v, tr("menu.language"))
        lgroup = QActionGroup(self)
        for code, label in (("pt-BR", "Português (Brasil)"), ("en", "English")):
            a = QAction(label, self, checkable=True, checked=i18n.language() == code)
            a.triggered.connect(lambda _c=False, c=code: self.set_language(c))
            lgroup.addAction(a)
            lm.addAction(a)
        v.addSeparator()
        self.act_explorer = self._action(v, tr("tree.title"), lambda on: self._toggle_panel("explorer", on), "Ctrl+B")
        self.act_inspector = self._action(v, tr("inspector.title"), lambda on: self._toggle_panel("inspector", on),
                                          "Ctrl+Alt+B")
        self.act_bottom = self._action(v, tr("bottom.title"), lambda on: self.set_bottom_visible(on), "Ctrl+J")
        for a in (self.act_explorer, self.act_inspector, self.act_bottom):
            a.setCheckable(True)
        v.addSeparator()
        restore = QAction(tr("menu.restoreSession"), self, checkable=True, checked=self.restore_enabled())
        restore.toggled.connect(lambda on: self.prefs.setValue("ui/restoreSession", bool(on)))
        v.addAction(restore)
        self._action(v, tr("menu.fullScreen"), self._toggle_full_screen, QKeySequence.FullScreen)

        m = submenu(mb, tr("menu.model"))
        self.act_run = self._action(m, tr("bar.run"), self.run_current, "F5")
        self.act_batch = self._action(m, tr("menu.addToBatch"), self.add_current_to_batch)
        self.act_tplppl = self._action(m, tr("bar.tplppl"), lambda: self.runs.export_tplppl(self))
        self.act_results = self._action(m, tr("menu.openResults"), self.open_current_results)
        m.addSeparator()
        self.act_external = self._action(m, tr("doc.openExternal"), lambda: self._on_tab("open_external"))
        self.act_reveal = self._action(m, tr("doc.reveal"), lambda: self._on_tab("reveal"))

        s = submenu(mb, tr("menu.simulation"))
        self._action(s, tr("menu.center"), lambda: self.show_page("simulation"))
        self._action(s, tr("menu.engine"), self.configure_engine)
        s.addSeparator()
        self._action(s, tr("menu.stopAll"), self.svc.jobs.stop_all)
        hm = submenu(mb, tr("menu.help"))
        self._action(hm, tr("menu.openLogs"), errors.open_log_folder)
        self._action(hm, tr("menu.copyDiagnostics"), self.copy_diagnostics)
        hm.addSeparator()
        self._action(hm, tr("menu.about"), self._about)
        self._update_actions()

    def _build_shortcuts(self) -> None:
        """Window shortcuts with no menu entry: page switching and tab cycling."""
        for i, (name, _ico, _key) in enumerate(PAGES, start=1):
            a = QAction(self)
            a.setShortcut(QKeySequence(f"Ctrl+{i}"))
            a.triggered.connect(lambda _c=False, n=name: self.show_page(n))
            self.addAction(a)
        for seq, step in (("Ctrl+Tab", 1), ("Ctrl+Shift+Tab", -1), ("Ctrl+PgDown", 1), ("Ctrl+PgUp", -1)):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(lambda _c=False, s=step: self._cycle_tab(s))
            self.addAction(a)

    def _cycle_tab(self, step: int) -> None:
        n = self.documents.count()
        if n:
            self.documents.setCurrentIndex((self.documents.currentIndex() + step) % n)

    def _action(self, menu, text: str, slot, shortcut=None) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(slot)
        menu.addAction(action)
        return action

    def _on_tab(self, method: str) -> None:
        tab = self.current_tab()
        if tab is not None:
            getattr(tab, method)()

    def _toggle_full_screen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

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
        value = self.prefs.value("files/recent", [])
        return [value] if isinstance(value, str) else list(value or [])

    def _remember(self, path: Path) -> None:
        recent = [str(path)] + [p for p in self.recent_files() if p != str(path)]
        self.prefs.setValue("files/recent", recent[:MAX_RECENT])
        for w in WINDOWS:
            w.start.refresh()

    def forget_recent(self, path: str) -> None:
        self.prefs.setValue("files/recent", [p for p in self.recent_files() if p != path])
        for w in WINDOWS:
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
        if not hasattr(self, "act_save"):
            return
        tab = self.current_tab()
        doc = tab.docs.doc if tab else None
        has = doc is not None
        for a in (self.act_save, self.act_save_as, self.act_reload, self.act_close_tab, self.act_tplppl):
            a.setEnabled(has)
        self.act_move.setEnabled(has)
        self.act_save_all.setEnabled(any(t.is_dirty_now() for t in self.documents.all_tabs()))
        self.act_reopen.setEnabled(bool(CLOSED))
        for a in (self.act_batch, self.act_external, self.act_reveal):
            a.setEnabled(bool(doc and doc.path))
        self.act_undo.setEnabled(bool(doc and doc.can_undo))
        self.act_redo.setEnabled(bool(doc and doc.can_redo))
        self.act_sort.setEnabled(bool(doc and doc.visual_ok and tab.docs.schema))
        self.act_results.setEnabled(bool(tab and tab.runs.result_folder()))
        self.tb_save.setEnabled(bool(doc and doc.dirty))
        self.tb_undo.setEnabled(bool(doc and doc.can_undo))
        self.tb_redo.setEnabled(bool(doc and doc.can_redo))
        for name, act in (("explorer", self.act_explorer), ("inspector", self.act_inspector)):
            act.setEnabled(tab is not None)
            act.setChecked(tab.panel_visible(name) if tab else False)
        self.act_bottom.setChecked(self.bottom.isVisible() if hasattr(self, "bottom") else False)

    def _update_toolbar(self) -> None:
        if not hasattr(self, "run_btn"):
            return
        tab = self.current_tab()
        runs = self.runs
        ok, why = runs.can_run()
        self.run_btn.setEnabled(tab is not None)
        self.run_btn.setToolTip(why or (runs.engine.name if runs.engine else ""))
        self.act_run.setEnabled(ok)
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
        self.tb_open.setText(tr("toolbar.open"))
        self.tb_save.setText(tr("toolbar.save"))
        self.tb_undo.setText(tr("menu.undo").replace("&", ""))
        self.tb_redo.setText(tr("menu.redo").replace("&", ""))
        self.problems_btn.setToolTip(tr("bottom.toggleProblems"))
        self.run_btn.setText(tr("bar.run"))
        self.stop_btn.setText(tr("bar.stop"))
        self.start.retranslate()
        self._apply_icons()

    def _apply_icons(self) -> None:
        self.run_btn.setIcon(icon("run", "success", active="success"))
        self.stop_btn.setIcon(icon("stop", "error", active="error"))
        self.problems_btn.setIcon(icon("warning", "warning", active="warning"))
        self.activity.apply_theme()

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

    def _toggle_panel(self, name: str, visible: bool) -> None:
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
        self.prefs.setValue("layout/bottom", bool(visible))
        if hasattr(self, "act_bottom"):
            self.act_bottom.setChecked(visible)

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
            path = str(tab.path)
            if path in CLOSED:
                CLOSED.remove(path)
            CLOSED.append(path)
            del CLOSED[:-MAX_CLOSED]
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
        while CLOSED:
            path = CLOSED.pop()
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
        has_path = tab.path is not None
        menu = QMenu(self)
        menu.addAction(tr("menu.save").replace("&", ""), tab.save).setEnabled(tab.is_dirty_now())
        menu.addSeparator()
        menu.addAction(tr("bar.run"), lambda: self._run_tab(tab)).setEnabled(tab.runs.can_run()[0])
        menu.addAction(tr("menu.addToBatch").replace("&", ""), lambda: self._add_to_batch(tab)).setEnabled(has_path)
        menu.addSeparator()
        menu.addAction(tr("doc.copyPath"),
                       lambda: QApplication.clipboard().setText(str(tab.path))).setEnabled(has_path)
        menu.addAction(tr("doc.reveal"), tab.reveal).setEnabled(has_path)
        menu.addAction(tr("doc.openExternal"), tab.open_external).setEnabled(has_path)
        menu.addSeparator()
        menu.addAction(tr("tab.moveToWindow"), lambda: self.detach_tab(tab)).setEnabled(self.documents.count() > 1)
        menu.addSeparator()
        menu.addAction(tr("tab.close"), lambda: self.close_tab(tab))
        menu.addAction(tr("tab.closeOthers"), lambda: self.close_others(tab)).setEnabled(self.documents.count() > 1)
        menu.addAction(tr("tab.closeRight"), lambda: self.close_right(tab)).setEnabled(
            index < self.documents.count() - 1)
        return menu

    # ---- messages

    def _global(self, message: str, error: bool) -> None:
        """Application-wide messages go to the active window (or the only one)."""
        if not (self.isActiveWindow() or len(WINDOWS) <= 1 or QApplication.activeWindow() is None):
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
            self._run_tab(tab)

    def _run_tab(self, tab: DocumentTab) -> None:
        ok, why = tab.runs.can_run()
        if not ok:
            tab.banner.show_message("error", why)
            return
        tab.runs.run(tab)

    def _add_to_batch(self, tab: DocumentTab) -> None:
        if tab.path is None:
            return
        n = self.svc.add_to_batch([tab.path])
        self.svc.notice.emit(tr("batch.addedOne", path=tab.path) if n else tr("batch.already", path=tab.path))
        self.show_batch()

    def add_current_to_batch(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            self._add_to_batch(tab)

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
        self.prefs.setValue("ui/theme", name)
        self._reapply_theme()

    def set_font_size(self, points: float) -> None:
        """Interface font size in points (0 = system default), for every window, at once."""
        self.prefs.setValue("ui/fontSize", points)
        self._reapply_theme()

    def set_density(self, density: str) -> None:
        """``theme.COMFORTABLE`` or ``theme.COMPACT``, for every window, at once."""
        self.prefs.setValue("ui/density", density)
        self._reapply_theme()

    def _reapply_theme(self) -> None:
        theme.apply(QApplication.instance(), self.prefs.value("ui/theme", theme.SYSTEM),
                    self.prefs.value("ui/fontSize", 0), self.prefs.value("ui/density", theme.COMFORTABLE))
        theme_changed()

    def apply_theme(self) -> None:
        self._apply_icons()
        self.settings_page._fill_appearance()  # the menu and Preferências show the same choice
        for t in self.documents.all_tabs():
            t.apply_theme()
        self.results.apply_theme()
        self.bottom.problems.refresh()
        self._update_toolbar()

    def set_language(self, code: str) -> None:
        i18n.set_language(code)
        self.prefs.setValue("ui/language", code)
        for w in WINDOWS:
            w._retranslate()

    def _retranslate(self) -> None:
        self._build_menus()
        self._retranslate_chrome()
        for t in self.documents.all_tabs():
            t.retranslate()
        for page in (self.simulation, self.results, self.tools, self.preferences, self.bottom):
            page.retranslate()
        self._update_all()

    def copy_diagnostics(self) -> None:
        """Versions, platform, engines and the log file, for a bug report."""
        QApplication.clipboard().setText(errors.diagnostic_text())
        self.notify(tr("notice.diagnosticsCopied"), "success")

    def notify(self, message: str, kind: str = "info") -> None:
        """A notice that needs no action, as a toast over the window (errors use the banner instead)."""
        Toast.for_window(self).show_message(message, kind)

    def _about(self) -> None:
        QMessageBox.about(self, tr("menu.about"), f"<b>Marlim 3</b> · {__version__}<br>{tr('about.text')}")

    # ---- session

    def restore_enabled(self) -> bool:
        value = self.prefs.value("ui/restoreSession", True)
        return value if isinstance(value, bool) else str(value).lower() not in ("false", "0")

    def save_session(self, paths: list[str] | None = None) -> None:
        if paths is None:
            paths = [str(t.path) for w in WINDOWS for t in w.documents.all_tabs() if t.path is not None]
        self.prefs.setValue("files/session", paths)

    def restore_session(self) -> int:
        """Reopen the tabs of the previous session. Returns how many opened."""
        if not self.restore_enabled():
            return 0
        value = self.prefs.value("files/session", [])
        paths = [value] if isinstance(value, str) else list(value or [])
        opened = 0
        for p in paths:
            if Path(p).is_file() and self.open_path(p, focus=False) is not None:
                opened += 1
        if opened:
            self.documents.setCurrentIndex(self.documents.count() - 1)
            self.show_page("models")
        return opened

    def quit_all(self) -> None:
        global QUITTING
        self.save_session()
        QUITTING = True
        try:
            QApplication.closeAllWindows()
        finally:
            QUITTING = False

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
        last = len(WINDOWS) == 1
        if last:
            active = [j for j in self.svc.jobs.jobs.values() if j.state in ("queued", "preparing", "running")]
            if active:
                answer = QMessageBox.question(self, tr("app.title"), tr("app.closeWithJobs", count=len(active)),
                                              QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
                if answer != QMessageBox.Yes:
                    event.ignore()
                    return
            if not QUITTING:
                self.save_session([str(t.path) for t in self.documents.all_tabs() if t.path is not None])
        self.prefs.setValue("window/geometry", self.saveGeometry())
        for t in self.documents.all_tabs():
            t.shutdown()
        self._idle_runs.shutdown()
        if self in WINDOWS:
            WINDOWS.remove(self)
        if not WINDOWS:
            self.svc.shutdown()  # cancel operations and stop jobs when the last window closes
        event.accept()
