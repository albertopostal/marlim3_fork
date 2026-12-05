"""One open model: its controller, its run state and its views.

Layout (Tramo)::

    banner (parse errors, run messages; only while there is one)
    ┌XY (controls + plot)──┐┌Árvore──┐┌Edição───┐
    │                      ││        ││         │
    ├Ambiente──────────────┤├────────┴┴─────────┤
    │                      ││ Ajuda Contextual  │
    └──────────────────────┘└───────────────────┘

The view switcher (Tramo · Tabela · Resumo · Texto · Seções, ▥ and ⋯) is ``view_bar``: the
window's tab strip shows the current tab's bar beside the tabs (``DocumentTabWidget``), so it
takes no row of its own, and it moves with the tab to another window. Running, the run state
and the results live in the window's command bar.

The right block (Árvore | Edição over Ajuda Contextual) is one widget, the
*workbench*. Tabela shows the same workbench at full size: it moves between
the two views, so tree expansion, cell drafts and splitter sizes carry over.
Every pane collapses from its header (see ``PaneSplitter``); the ▥ button
lists the panes of the current view to show or hide them. Texto has its own
Árvore for navigation.

A ``DocumentTab`` owns everything that belongs to one file, so it can move
between windows (detach) without losing undo history, drafts or run state.
Widgets inside it use the tab, never the window, for saving and as the
parent of their dialogs.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QMenu, QMessageBox, QPushButton, QSplitter,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .live import Retranslatable, Themed
from ..app import preferences as pref
from ..app.preferences import Preferences
from ..core.i18n import tr
from .controller import DocumentController
from .edit.text_view import TextView
from .edit.views import SectionsView, SummaryView
from .edit.xy_full import FullXYView
from .inspector import InspectorPanel
from .overview.table_view import TablePanel
from .overview.tree_view import TreePanel
from .run_controller import RunController
from .tree_actions import build_menu
from . import icons
from .components.segmented import SegmentedControl
from .overview.responsive import MEDIUM, NARROW, WIDE, TramoLayout
from .widgets import Banner, BannerSlot, PaneSplitter, Rail, ghost_button, icon_button

VIEWS = ("overview", "table", "summary", "text", "sections")
VIEW_KEYS = {"overview": "app.tab.overview", "table": "edit.tab.table", "summary": "edit.tab.summary",
             "text": "edit.tab.text", "sections": "edit.tab.sections"}
DEFAULT_VIEW = "overview"
WORKBENCH_VIEWS = ("overview", "table")  # views that show Árvore, Edição and Ajuda Contextual
PANEL_KEYS = {"explorer": ("work_top", "tree"), "inspector": ("work", "help")}  # toggle name -> splitter, pane
DEFAULT_SIZES = {"overview": [620, 820], "xy": [520, 320], "work": [560, 260], "work_top": [300, 480],
                 "text": [280, 900]}
# Panes the ▥ button offers per view: (splitter attribute, pane key)
VIEW_PANES = {
    "overview": (("xy_split", "xy"), ("xy_split", "ambient"), ("work_top", "tree"), ("work_top", "table"),
                 ("work", "help")),
    "table": (("work_top", "tree"), ("work_top", "table"), ("work", "help")),
    "text": (("text_split", "tree"),),
}


def reveal_in_folder(path: Path) -> None:
    """Open the folder that holds ``path`` in the system file manager."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))


class OverviewView(Retranslatable, QWidget):
    """Tramo: XY + Ambiente on the left and the workbench slot on the right."""

    def __init__(self, docs, runs, tab: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.full = FullXYView(docs)
        self.xy = self.full.xy
        self.slot = _Slot()
        self.split = QSplitter(Qt.Horizontal)
        self.split.setHandleWidth(6)
        self.split.addWidget(self.full)
        self.split.addWidget(self.slot)
        self.split.setCollapsible(1, False)  # the XY column can be dragged closed; the workbench cannot
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 1)
        # narrow windows: the two columns as tabs; medium: the rail that opens Ajuda Contextual
        self.columns = SegmentedControl((("plot", tr("tramo.plot")), ("model", tr("tramo.model"))), "plot",
                                        accessible=tr("tramo.columns"))
        self.columns.hide()
        self.rail = Rail()
        self.rail.hide()
        lay.addWidget(self.columns, 0, Qt.AlignLeft)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.split, 1)
        row.addWidget(self.rail)
        lay.addLayout(row, 1)

    def retranslate(self) -> None:
        self.full.split.refresh_labels()
        self.columns.set_text("plot", tr("tramo.plot"))
        self.columns.set_text("model", tr("tramo.model"))
        self.columns.setAccessibleName(tr("tramo.columns"))
        self.rail.setText(tr("inspector.title"))
        self.rail.setToolTip(tr("panel.expand", name=tr("inspector.title")))


class _Slot(QWidget):
    """Holds the workbench while its view is shown."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)


class DocumentTab(Retranslatable, Themed, QWidget):
    titleChanged = Signal()  # name, unsaved marker or path changed
    remember = Signal(object)  # Path to add to the recent files
    panelToggled = Signal(str, bool)  # "explorer" | "inspector", visible
    viewChanged = Signal(str)  # the view now shown

    def __init__(self, prefs: Preferences | QSettings | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.prefs = Preferences.of(prefs) if prefs is not None else None
        self.docs = DocumentController(self)
        self.docs.confirm = self._confirm
        self.runs = RunController(self.docs, self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.view_bar = self._view_bar()  # shown in the window's tab strip while this tab is current
        self.view_bar.setParent(self)
        self.view_bar.hide()

        self.banner = Banner()
        lay.addWidget(BannerSlot(self.banner, (12, 8, 12, 0)))

        # Workbench: Árvore | Edição over Ajuda Contextual (Visão Geral and Tabela)
        self.tree = TreePanel(self.docs)
        self.tree.menu_provider = lambda ptr: build_menu(self, self.docs, ptr, overview=False,
                                                         goto_text=self.goto_text)
        # Revealing from Tramo/Tabela opens a collapsed Árvore there; from Texto, the Texto tree opens.
        self.tree.revealing.connect(
            lambda: self.current_view() in WORKBENCH_VIEWS and self.set_panel_visible("explorer", True))
        self.table = TablePanel(self.docs, compact_help=False)
        self.table.goto_text = self.goto_text
        self.table.show_help = lambda: self.set_panel_visible("inspector", True)
        self.inspector = InspectorPanel(self.docs)
        self.work_top = PaneSplitter(Qt.Horizontal)
        self.work_top.add_pane("tree", self.tree, 0)
        self.work_top.add_pane("table", self.table, 1)
        self.tree.setMinimumWidth(200)
        self.table.setMinimumWidth(280)
        self.work = PaneSplitter(Qt.Vertical)
        self.work.addWidget(self.work_top)
        self.work.setStretchFactor(0, 1)
        self.work.add_pane("help", self.inspector, 0)
        self.workbench = self.work

        # Views
        self.overview = OverviewView(self.docs, self.runs, self)
        self.xy = self.overview.full
        self.overview.xy.open_table = self.focus_edit  # double click: edit beside the plot
        self.overview.xy.menu_open_table = self.open_table
        self.overview.xy.menu_goto_text = self.goto_text
        self.table_view = _Slot()
        self.summary = SummaryView(self.docs, self.open_table)
        self.text = TextView(self.docs)
        self.sections = SectionsView(self.docs, self.open_table)
        self.text.reveal_in_tree = lambda ptr: self.docs.select(ptr, reveal=True)
        # Texto: an Árvore of its own beside the text, for navigation
        self.text_tree = TreePanel(self.docs)
        self.text_tree.setMinimumWidth(200)
        self.text_tree.menu_provider = lambda ptr: build_menu(self, self.docs, ptr, overview=False,
                                                              goto_text=self.goto_text)
        self.text_tree.revealing.connect(lambda: self.text_split.set_collapsed("tree", False))
        self.text_split = PaneSplitter(Qt.Horizontal)
        self.text_split.add_pane("tree", self.text_tree, 0)
        self.text_split.addWidget(self.text)
        self.text_split.setStretchFactor(1, 1)
        self.views = QStackedWidget()
        for name in VIEWS:
            self.views.addWidget(self.view(name))
        self.overview.slot.layout().addWidget(self.workbench)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 8, 12, 12)
        bl.addWidget(self.views)
        lay.addWidget(body, 1)

        self.xy_split = self.xy.split
        self._splitters = {"overview": self.overview.split, "xy": self.xy.split, "work": self.work,
                           "work_top": self.work_top, "text": self.text_split}
        for name, sp in self._splitters.items():
            sp.splitterMoved.connect(self._save_sizes)
            if isinstance(sp, PaneSplitter):
                sp.collapsedChanged.connect(lambda key, on, name=name: self._collapsed(key, on, name))
        self._restore_layout()
        self.overview.retranslate()
        self.tramo = TramoLayout(self)
        self.view_group.idClicked.connect(self.show_view_index)
        self.show_view(DEFAULT_VIEW)

        self.docs.changed.connect(self._changed)
        self.docs.pathChanged.connect(self.titleChanged)
        self.docs.selectionChanged.connect(self._selection)
        self.docs.error.connect(lambda m: self.banner.show_message("error", m))
        self.docs.notice.connect(self._notice)
        self.docs.externalChange.connect(self._external_change)
        self.runs.jobsChanged.connect(self.check_unreconciled)
        self._label()

    def _view_bar(self) -> QWidget:
        bar = QWidget(objectName="viewBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 2, 8, 2)
        bl.setSpacing(0)
        self.view_group = QButtonGroup(self)
        self.view_group.setExclusive(True)
        self.view_buttons: dict[str, QToolButton] = {}
        for i, name in enumerate(VIEWS):
            b = QToolButton(objectName="segment", checkable=True)
            b.setProperty("position", "first" if i == 0 else ("last" if i == len(VIEWS) - 1 else "middle"))
            self.view_group.addButton(b, i)
            self.view_buttons[name] = b
            bl.addWidget(b)
        bl.addSpacing(8)
        self.panels_btn = ghost_button("", "")
        self.panels_btn.setObjectName("panelsButton")
        self.panels_btn.setPopupMode(QToolButton.InstantPopup)
        self.panels_btn.setIconSize(icons.icon_size(18))
        self.panels_menu = QMenu(self.panels_btn)
        self.panels_menu.aboutToShow.connect(self._fill_panels)
        self.panels_btn.setMenu(self.panels_menu)
        self.panels_btn.setIcon(icons.icon("panes", "muted", active="text"))
        bl.addWidget(self.panels_btn)
        bl.addSpacing(4)
        self.more_btn = icon_button("more", tr("doc.more"))
        self.more_btn.setPopupMode(QToolButton.InstantPopup)
        self.more_menu = QMenu(self.more_btn)
        self.more_menu.aboutToShow.connect(self._fill_more)
        self.more_btn.setMenu(self.more_menu)
        bl.addWidget(self.more_btn)
        return bar

    def view_panes(self, view: str | None = None) -> list[tuple[PaneSplitter, str]]:
        """The (splitter, pane key) pairs the ▥ button offers in ``view`` (the current one by default)."""
        return [(getattr(self, sp), key) for sp, key in VIEW_PANES.get(view or self.current_view(), ())]

    def _fill_panels(self) -> None:
        menu = self.panels_menu
        menu.clear()
        panes = self.view_panes()
        for sp, key in panes:
            act = menu.addAction(sp.panes[key].raw_title)
            act.setCheckable(True)
            act.setChecked(not sp.is_collapsed(key))
            act.toggled.connect(lambda on, sp=sp, key=key: self.set_pane_visible(sp, key, on))
        if panes:
            menu.addSeparator()
            menu.addAction(tr("panel.showAll"), self.show_all_panes)

    def set_pane_visible(self, sp: PaneSplitter, key: str, visible: bool) -> None:
        if not visible:
            self.docs.flush()  # drafts are applied before Edição hides (spec §4.1)
        sp.set_collapsed(key, not visible)

    def show_all_panes(self) -> None:
        for sp, key in self.view_panes():
            sp.set_collapsed(key, False)

    # ---- identity

    @property
    def path(self) -> Path | None:
        doc = self.docs.doc
        return doc.path if doc else None

    @property
    def dirty(self) -> bool:
        self.docs.flush()
        return bool(self.docs.doc and self.docs.doc.dirty)

    def title(self) -> str:
        doc = self.docs.doc
        return doc.path.name if doc and doc.path else "—"

    def is_dirty_now(self) -> bool:
        """Unsaved state without flushing drafts (for repaints)."""
        return bool(self.docs.doc and self.docs.doc.dirty)

    # ---- views and panels

    def view(self, name: str) -> QWidget:
        return {"table": self.table_view, "text": self.text_split}.get(name) or getattr(self, name)

    def show_view(self, name: str) -> None:
        self.show_view_index(VIEWS.index(name))

    def show_view_index(self, index: int) -> None:
        self.docs.flush()  # drafts of the view being left are consolidated first (spec §3.2)
        name = VIEWS[index]
        if name in WORKBENCH_VIEWS:
            slot = self.overview.slot if name == "overview" else self.table_view
            if self.workbench.parent() is not slot:
                slot.layout().addWidget(self.workbench)
                self.workbench.show()
        self.views.setCurrentIndex(index)
        self.view_buttons[name].setChecked(True)
        self.panels_btn.setVisible(bool(VIEW_PANES.get(name)))
        if name == "text":
            self.text.reveal(self.docs.selection)
        if hasattr(self, "tramo"):
            self.tramo.update()
        self.viewChanged.emit(name)

    def current_view(self) -> str:
        return VIEWS[self.views.currentIndex()]

    def panel_visible(self, name: str) -> bool:
        splitter, key = PANEL_KEYS[name]
        return not getattr(self, splitter).is_collapsed(key)

    def set_panel_visible(self, name: str, visible: bool) -> None:
        """Expand or collapse Árvore ("explorer") or Ajuda Contextual ("inspector")."""
        splitter, key = PANEL_KEYS[name]
        if not visible:
            self.docs.flush()  # apply drafts before hiding (spec §4.1)
        getattr(self, splitter).set_collapsed(key, not visible)

    def _collapsed(self, key: str, collapsed: bool, splitter: str = "") -> None:
        name = next((n for n, (sp, k) in PANEL_KEYS.items() if k == key and sp == splitter), None)
        if collapsed and key == "table":
            self.docs.flush()
        if name is not None:
            if self.prefs is not None and not getattr(self, splitter).is_detached(key):  # a drawer: not saved
                self.prefs.set(pref.PANEL_VISIBLE.of(name), not collapsed)
            self.panelToggled.emit(name, not collapsed)
        self._save_sizes()

    def _restore_layout(self) -> None:
        p = self.prefs
        self._pending_layout = {}
        for name, sp in self._splitters.items():
            sizes = p.get(pref.PANE_SIZES.of(name)) if p is not None else None
            collapsed = list(p.get(pref.PANE_COLLAPSED.of(name)) if p is not None else [])
            if isinstance(sp, PaneSplitter):
                for panel_name, (s_name, key) in PANEL_KEYS.items():  # the View menu toggles win
                    if s_name == name:
                        visible = p.get(pref.PANEL_VISIBLE.of(panel_name)) if p is not None else True
                        collapsed = [k for k in collapsed if k != key] + ([] if visible else [key])
            self._pending_layout[name] = (sizes or DEFAULT_SIZES[name], collapsed)
        self._restoring = True
        for name, (_sizes, collapsed) in self._pending_layout.items():  # collapse now, sizes once shown
            sp = self._splitters[name]
            if isinstance(sp, PaneSplitter):
                for key in sp.panes:
                    sp.set_collapsed(key, key in collapsed)
        self._restoring = False

    def showEvent(self, e) -> None:  # noqa: N802 - Qt API
        super().showEvent(e)
        if self._pending_layout:
            pending, self._pending_layout = self._pending_layout, {}
            self._restoring = True
            for name, (sizes, collapsed) in pending.items():
                sp = self._splitters[name]
                if isinstance(sp, PaneSplitter):
                    sp.restore(sizes, collapsed)
                else:
                    try:
                        sizes = [int(v) for v in sizes]
                    except (TypeError, ValueError):
                        sizes = DEFAULT_SIZES[name]
                    if len(sizes) == sp.count():
                        sp.setSizes(sizes)
            self._restoring = False

    def _save_sizes(self, *_a) -> None:
        if self.prefs is None or getattr(self, "_restoring", True) or self._pending_layout:
            return
        if getattr(self, "tramo", None) is not None and self.tramo.applying:
            return
        for name, sp in self._splitters.items():
            if isinstance(sp, PaneSplitter):
                state = sp.state()
                self.prefs.set(pref.PANE_SIZES.of(name), state["sizes"])
                self.prefs.set(pref.PANE_COLLAPSED.of(name), state["collapsed"])
            elif name == "overview" and getattr(self, "tramo", None) is not None and self.tramo.mode == NARROW:
                continue  # one column shown: nothing to remember
            else:
                self.prefs.set(pref.PANE_SIZES.of(self._size_key(name)), sp.sizes())

    def _size_key(self, name: str, mode: str | None = None) -> str:
        """The XY/workbench split is remembered per width class (``overview/responsive.py``)."""
        mode = mode or (self.tramo.mode if getattr(self, "tramo", None) is not None else WIDE)
        return f"{name}.{mode}" if name == "overview" and mode == MEDIUM else name

    def layout_changed(self, old: str, new: str) -> None:
        """Tramo changed width class: the split takes the sizes remembered for the new one."""
        if self.prefs is None or new == NARROW:
            return
        sizes = self.prefs.get(pref.PANE_SIZES.of(self._size_key("overview", new)))
        if sizes and len(sizes) == 2 and sum(sizes) > 0:
            self.overview.split.setSizes([int(x) for x in sizes])

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(e)
        if hasattr(self, "tramo"):
            self.tramo.update()

    # ---- navigation

    def open_table(self, pointer: str) -> None:
        self.docs.select(pointer)
        self.show_view("table")

    def focus_edit(self, pointer: str) -> None:
        """Select ``pointer`` and put the focus on Edição without leaving the current view."""
        self.docs.select(pointer)
        self.work_top.set_collapsed("table", False)
        self.table.view.setFocus()

    def goto_text(self, pointer: str) -> None:
        self.docs.select(pointer, reveal=False)
        self.show_view("text")
        self.text.reveal(pointer)

    def goto_issue(self, pointer: str, offset: int | None) -> None:
        self.show_view("text")
        if offset is not None:
            self.text.reveal_offset(offset)
        else:
            self.text.reveal(pointer)

    def open_text(self) -> None:
        """Text view at the first parse problem."""
        doc = self.docs.doc
        issue = doc.parsed.issues[0] if doc and doc.parsed.issues else None
        self.goto_issue(issue.pointer if issue else "", issue.offset if issue else None)

    def _selection(self, pointer: str, _reveal: bool) -> None:
        if self.current_view() == "text" and not self.text.has_pending:
            self.text.reveal(pointer)

    # ---- file commands (also used by the views inside the tab)

    def open(self, path: str | Path) -> bool:
        ok = self.docs.open(path)
        if ok:
            self.remember.emit(self.docs.doc.path)
        return ok

    def save(self) -> bool:
        if self.docs.doc and self.docs.doc.path is None:
            return self.save_as()
        return self.docs.save()

    def save_as(self) -> bool:
        if not self.docs.doc:
            return False
        start = str(self.docs.doc.path or Path.home())
        path, _ = QFileDialog.getSaveFileName(self, tr("dialog.saveAs.title"), start, tr("dialog.open.filter"))
        if not path:
            return False
        ok = self.docs.save(path)
        if ok:
            self.remember.emit(self.docs.doc.path)
        return ok

    def maybe_close(self) -> bool:
        """True when the tab may close: saved, discarded, or nothing to lose."""
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, tr("dialog.unsaved.title"), tr("dialog.unsaved.text", name=self.title()),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def open_external(self) -> None:
        """Open the saved file in the system's default application for it."""
        path = self.path
        if path is None:
            return
        if self.dirty:
            self.docs.notice.emit(tr("doc.openExternal.unsaved"))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def reveal(self) -> None:
        if self.path is not None:
            reveal_in_folder(self.path)

    def copy_path(self) -> None:
        if self.path is not None:
            QApplication.clipboard().setText(str(self.path))

    def shutdown(self) -> None:
        self.runs.shutdown()

    def file_menu(self, menu: QMenu) -> QMenu:
        """Items about the file itself (⋯ menu and the parse-error banner)."""
        has = self.path is not None
        menu.addAction(tr("doc.openExternal"), self.open_external).setEnabled(has)
        menu.addAction(tr("doc.reveal"), self.reveal).setEnabled(has)
        menu.addAction(tr("doc.copyPath"), self.copy_path).setEnabled(has)
        return menu

    def _fill_more(self) -> None:
        self.more_menu.clear()
        doc = self.docs.doc
        self.more_menu.addAction(tr("edit.sort"), self.docs.sort_by_schema).setEnabled(
            bool(doc and doc.visual_ok and self.docs.schema))
        self.more_menu.addSeparator()
        self.file_menu(self.more_menu)

    # ---- messages

    def _confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def _changed(self) -> None:
        self.titleChanged.emit()
        doc = self.docs.doc
        if doc is not None and not doc.visual_ok and doc.parsed.issues:
            self._show_parse_issues()

    def _notice(self, message: str) -> None:
        win = self.window()
        if hasattr(win, "notify"):
            win.notify(message)  # a toast: the status bar holds state, not messages
        if self.banner.isVisible() and self.banner.property("kind") == "info":
            self.banner.hide()

    def _show_parse_issues(self) -> None:
        doc = self.docs.doc
        lines = []
        for issue in doc.parsed.issues[:5]:
            where = ""
            if issue.offset is not None:
                line = doc.text.count("\n", 0, issue.offset) + 1
                col = issue.offset - (doc.text.rfind("\n", 0, issue.offset) + 1) + 1
                where = f" ({line}:{col})"
            lines.append(f"{issue.pointer or '/'}{where}: {issue.message}")
        text_btn = QPushButton(tr("doc.gotoText"))
        text_btn.clicked.connect(self.open_text)
        more = icon_button("more", tr("doc.more"))
        more.setPopupMode(QToolButton.InstantPopup)
        more.setMenu(self.file_menu(QMenu(more)))
        self.banner.show_message("error", tr("table.invalidDoc") + "\n" + "\n".join(lines), [text_btn, more])

    def check_unreconciled(self) -> None:
        job = self.runs.current_job()
        if job is None or not job.unreconciled:
            return
        btn = QPushButton(tr("run.recover.button"))

        def confirm() -> None:
            answer = QMessageBox.warning(self, tr("run.recover.button"),
                                         tr("run.recover.confirm", input=job.input, output=job.output),
                                         QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if answer == QMessageBox.Yes:
                self.runs.recover(job)
                self.banner.hide()

        btn.clicked.connect(confirm)
        self.banner.show_message("warning", tr("run.recover.text", input=job.input, output=job.output), [btn])

    def _external_change(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("dialog.external.title"))
        box.setText(tr("dialog.external.text", name=self.title()))
        reload_btn = box.addButton(tr("dialog.external.reload"), QMessageBox.DestructiveRole)
        box.addButton(tr("dialog.external.keep"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is reload_btn:
            self.docs.reload()

    # ---- theme and language

    def apply_theme(self) -> None:
        self.tree.view.viewport().update()  # domain icons follow the theme
        self.text_tree.view.viewport().update()
        self.table.refresh(keep_page=True)
        self.sections.refresh()  # icons and drawing follow the theme

    def _label(self) -> None:
        for name, b in self.view_buttons.items():
            b.setText(tr(VIEW_KEYS[name]))
        self.panels_btn.setToolTip(tr("panel.choose"))
        self.panels_btn.setAccessibleName(tr("panel.choose"))
        self.table.set_title(tr("table.title"))
        for sp in (self.work, self.work_top, self.text_split):
            sp.refresh_labels()
        self.more_btn.setToolTip(tr("doc.more"))
        self.more_btn.setAccessibleName(tr("doc.more"))

    def retranslate(self) -> None:
        self._label()
        self.summary.refresh()
        for sp in (self.work, self.work_top, self.xy.split):
            sp.refresh_labels()
