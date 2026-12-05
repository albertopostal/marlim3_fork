"""Resultados (spec §8): case folders, Tendências, Perfis, Resumo permanente, CSV and images.

Loading runs in the background; every request carries an id and a response
older than the current selection is dropped (A32).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListView, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSlider, QSplitter,
    QStackedWidget, QTableView, QTabWidget, QTreeView, QVBoxLayout, QWidget,
)

from .live import Retranslatable, Themed
from ..app import preferences as pref
from ..core import dat
from ..core import results as results_mod
from ..core import results_service as rs
from ..core.i18n import tr
from . import tasks
from .charts import MultiAxisPlot, series_style
from .plotting import save_image_dialog
from .run_controller import export_tplppl
from ..app.services import services
from .components.search_field import SearchField
from .table_tools import TableTools
from .components.icon_label import IconLabel
from .results_parts import OptionsDrawer, ResultsEmpty, swatch
from .widgets import ElidingComboBox, PaneSplitter, Panel, alive, context_menu

LINES = ("production", "service")
SERIES_COLOURS = 6  # ``design.charts``: the colours repeat past six, with another dash


# ---------------------------------------------------------------- shared pieces


class DatasetModel(QAbstractTableModel):
    """Read-only numeric table, paged lazily by Qt.

    ``transposed`` lists one variable per row (Variável, one value column per
    data row, Unidade), which reads better for the steady-state summary.
    """

    def __init__(self, parent=None, transposed: bool = False):
        super().__init__(parent)
        self.ds: dat.Dataset | None = None
        self.transposed = transposed

    def set_dataset(self, ds: dat.Dataset | None) -> None:
        self.beginResetModel()
        self.ds = ds
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self.ds is None:
            return 0
        return len(self.ds.columns) if self.transposed else len(self.ds.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        if parent.isValid() or self.ds is None:
            return 0
        return len(self.ds.rows) + 2 if self.transposed else len(self.ds.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole or self.ds is None:
            return None
        if self.transposed:
            if orientation == Qt.Vertical:
                return str(section + 1)
            last = len(self.ds.rows) + 1
            if section == 0:
                return tr("results.col.variable")
            if section == last:
                return tr("results.col.unit")
            return tr("results.col.value") if len(self.ds.rows) == 1 else f"{tr('results.col.value')} {section}"
        if orientation == Qt.Horizontal:
            return self.ds.columns[section].name if section < len(self.ds.columns) else None
        return str(section + 1)

    def data(self, index, role=Qt.DisplayRole):
        if self.ds is None or role not in (Qt.DisplayRole, Qt.ToolTipRole):
            return None
        if self.transposed:
            col = self.ds.columns[index.row()]
            if role == Qt.ToolTipRole:
                return col.name
            if index.column() == 0:
                return dat.variable_name(col)
            if index.column() == len(self.ds.rows) + 1:
                return col.unit
            row = self.ds.rows[index.column() - 1]
            return f"{row[index.row()]:.10g}" if index.row() < len(row) else ""
        if role == Qt.DisplayRole:
            v = self.ds.rows[index.row()][index.column()]
            return f"{v:.10g}"
        return None


class DatasetDetails(QWidget):
    """Metadata, partial warning, read-only table and CSV export under a chart."""

    def __init__(self, parent: QWidget | None = None, transposed: bool = False):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.meta = QLabel(objectName="muted")
        self.meta.setWordWrap(True)
        self.meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.partial = IconLabel(wrap=True)
        self.csv_btn = QPushButton(tr("results.csv"))
        self.csv_btn.clicked.connect(self._csv)
        row.addWidget(self.meta, 1)
        row.addWidget(self.csv_btn)
        lay.addLayout(row)
        lay.addWidget(self.partial)
        self.model = DatasetModel(self, transposed)
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.view.horizontalHeader().setDefaultSectionSize(130)
        # Data files have many columns: they keep their widths and scroll unless "fit to width" is chosen.
        self.tools = TableTools(self.view, "results.summary" if transposed else "results.data", dynamic=True,
                                fit=transposed)
        lay.addWidget(self.view, 1)
        self.set_dataset(None)

    def set_dataset(self, ds: dat.Dataset | None, state_note: str = "") -> None:
        self.model.set_dataset(ds)
        self.csv_btn.setEnabled(ds is not None and bool(ds.columns or ds.metrics))
        if ds is None:
            self.meta.setText("")
            self.partial.hide()
            return
        md = ds.metadata
        bits = [Path(ds.file).name]
        if md.label:
            bits.append(f"{tr('results.label')}: {md.label}")
        if md.length is not None:
            bits.append(f"{tr('results.length')}: {md.length:g} m")
        if md.cell_index is not None:
            bits.append(f"{tr('results.cell')}: {md.cell_index:g}")
        if md.version:
            bits.append(f"{tr('results.version')}: {md.version}")
        if md.input_path:
            bits.append(f"{tr('results.input')}: {md.input_path}")
        if ds.encoding != "utf-8":
            bits.append(ds.encoding)
        self.meta.setText("  ·  ".join(bits))
        self.meta.setToolTip(ds.file + "\n" + "\n".join(md.lines[:20]))
        if ds.partial or ds.error:
            text = tr("results.partial", rows=ds.incomplete_rows)
            if ds.error:
                text += f" — {ds.error}"
            if state_note:
                text += f" — {state_note}"
            self.partial.set_message("warning", text)
            self.partial.show()
        else:
            self.partial.hide()

    def _csv(self) -> None:
        ds = self.model.ds
        if ds is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("results.csv"), Path(ds.file).with_suffix(".csv").name,
                                              "CSV (*.csv)")
        if path:
            try:
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(dat.to_csv(ds))  # the whole file, not just the visible curve/instant
            except OSError as e:
                services().error.emit(str(e))


def _job_note(folder: Path) -> str:
    """When the folder's last job did not complete, say so next to partial data."""
    for job in services().jobs.visible():
        if Path(job.output) == folder and job.state != "completed":
            _icon, _r, key = results_mod.DISPLAY.get(job.state, results_mod.DISPLAY["pending"])
            return tr(key)
    return ""


def _variables(columns: list[dat.Column], skip) -> list[dat.Column]:
    return [c for c in columns if not skip(c.name)]


def _default_variable(names: list[str]) -> list[str]:
    for n in names:
        if dat.fold(n).startswith(("pressao", "pressure")):
            return [n]
    return names[:1]


# ---------------------------------------------------------------- page


class ResultsPage(Retranslatable, Themed, QWidget):
    def __init__(self, docs, window, parent: QWidget | None = None):
        super().__init__(parent)
        self.docs = docs
        self.window_ = window
        self.svc = services()
        self.results = rs.ResultSet()
        self.cache = rs.ProfileCache()
        self._auto_added: set[str] = set()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        self.import_files_btn = QPushButton(tr("results.importFiles"))
        self.import_files_btn.clicked.connect(self._import_files)
        self.import_folder_btn = QPushButton(tr("results.importFolder"))
        self.import_folder_btn.clicked.connect(self._import_folders)
        self.folder_edit = QLineEdit(placeholderText=tr("results.folder.placeholder"))
        self.folder_edit.returnPressed.connect(self._add_typed)
        self.pick_btn = QPushButton(tr("results.pick"))
        self.pick_btn.clicked.connect(self._pick)
        self.refresh_btn = QPushButton(tr("results.refresh"))
        self.refresh_btn.clicked.connect(self.refresh)
        self.tplppl_btn = QPushButton(tr("results.tplppl"))
        self.tplppl_btn.clicked.connect(self._tplppl)
        self.cancel_tplppl_btn = QPushButton(tr("bar.tplpplCancel"))
        self.cancel_tplppl_btn.clicked.connect(self.svc.cancel_tplppl)
        for w in (self.import_files_btn, self.import_folder_btn):
            bar.addWidget(w)
        path_row = QHBoxLayout()
        path_row.addWidget(self.folder_edit, 1)
        path_row.addWidget(self.pick_btn)
        tools_row = QHBoxLayout()
        for w in (self.refresh_btn, self.tplppl_btn, self.cancel_tplppl_btn):
            tools_row.addWidget(w)
        tools_row.addStretch(1)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.trends = TrendsView(self)
        self.profiles = ProfilesView(self)
        self.summary = SummaryResultsView(self)
        self.tabs.addTab(self.trends, tr("results.tab.trends"))
        self.tabs.addTab(self.profiles, tr("results.tab.profiles"))
        self.tabs.addTab(self.summary, tr("results.tab.summary"))
        self.tabs.currentChanged.connect(lambda _i: self.update_views())
        self.empty = ResultsEmpty(self._import_folders, self._import_files)
        self.empty.foldersChosen.connect(self.add_folders)
        self.empty.filesChosen.connect(self._add_files)
        self.views = QStackedWidget()
        self.views.addWidget(self.empty)
        self.views.addWidget(self.tabs)

        self.cases_panel = Panel(tr("results.cases"))
        self.cases_list = QListWidget()
        self.cases_list.setWordWrap(True)  # paths wrap; no horizontal scrolling
        self.cases_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cases_list.itemChanged.connect(self._case_toggled)
        context_menu(self.cases_list, self.build_case_menu)
        self.cases_hint = QLabel(objectName="muted")
        self.cases_hint.setWordWrap(True)
        cp = QWidget()
        cl = QVBoxLayout(cp)
        cl.setContentsMargins(8, 8, 8, 8)
        cl.addLayout(bar)
        cl.addLayout(path_row)
        cl.addLayout(tools_row)
        cl.addWidget(self.cases_list, 1)
        self.remove_case_btn = QPushButton(tr("results.removeCase"))
        self.remove_case_btn.clicked.connect(self._remove_current)
        cl.addWidget(self.remove_case_btn)
        cl.addWidget(self.cases_hint)
        self.cases_panel.body_layout.addWidget(cp)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.cases_panel)
        self.split.addWidget(self.views)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 4)
        self.split.setSizes([340, 1100])
        self.cases_panel.setMinimumWidth(280)
        lay.addWidget(self.split, 1)

        self.svc.toolStateChanged.connect(self._tool_state)
        docs.pathChanged.connect(self._doc_opened)
        self._tool_state()
        self._render_cases()

    # ---- folders

    def _doc_opened(self) -> None:
        """Initial discovery: the open model's last job output, else its sibling ``<case>`` folder."""
        doc = self.docs.doc
        if doc is None or doc.path is None or str(doc.path) in self._auto_added:
            return
        self._auto_added.add(str(doc.path))
        engine = self.svc.settings.default_engine()
        job = self.svc.jobs.latest_for(doc.path, engine.id if engine else None)
        folder = Path(job.output) if job else results_mod.output_base(doc.path, self.svc.settings.outputDirectory)
        self.folder_edit.setText(str(folder))
        if folder.is_dir():
            self.add_folders([folder], quiet=True)
        elif job is None:  # never run: nothing is missing, the results do not exist yet
            self.cases_hint.setText(tr("results.notRunYet", path=folder))
        else:
            self.cases_hint.setText(tr("results.missingFolder", path=folder))

    def add_folders(self, folders: list[Path], quiet: bool = False) -> None:
        missing = [f for f in folders if not Path(f).is_dir()]
        if missing and not quiet:
            self.svc.error.emit(tr("results.missingFolder", path=", ".join(map(str, missing))))
        found = 0
        recent = list(self.svc.prefs.get(pref.RESULTS_RECENT))
        for f in folders:
            if Path(f).is_dir():
                found += len(self.results.add_folder(Path(f)))
                self.folder_edit.setText(str(f))
                recent = [str(f)] + [r for r in recent if r != str(f)]
        self.svc.prefs.set(pref.RESULTS_RECENT, recent[:pref.MAX_RECENT])
        if not found and not missing and not quiet:
            self.svc.notice.emit(tr("results.noDat"))
        self.cache.clear()
        self._render_cases()

    def show_folders(self, folders: list[Path]) -> None:
        self.add_folders(folders)
        self.tabs.setCurrentIndex(0)

    def _import_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("results.importFiles"), self.folder_edit.text(),
                                                "DAT (*.dat *.DAT)")
        if paths:
            self._add_files([Path(p) for p in paths])

    def _add_files(self, paths: list[Path]) -> None:
        self.results.add_files(paths)
        self._render_cases()

    def _import_folders(self) -> None:
        dlg = QFileDialog(self, tr("results.importFolder"), self.folder_edit.text() or str(Path.home()))
        dlg.setFileMode(QFileDialog.FileMode.Directory)
        dlg.setOption(QFileDialog.Option.ShowDirsOnly, True)
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)  # the native dialog picks one folder only
        for view in dlg.findChildren((QListView, QTreeView)):
            view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        if dlg.exec():
            self.add_folders([Path(p) for p in dlg.selectedFiles()])

    def _pick(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("results.pick"), self.folder_edit.text() or str(Path.home()))
        if folder:
            self.folder_edit.setText(folder)
            self.add_folders([Path(folder)])

    def _add_typed(self) -> None:
        text = self.folder_edit.text().strip().strip('"')
        if text:
            self.add_folders([Path(text)])

    def refresh(self) -> None:
        self.results.refresh()
        self.cache.clear()  # "Atualizar" invalidates loaded profiles
        self._render_cases()

    def _tplppl(self) -> None:
        text = self.folder_edit.text().strip()
        if not text or not Path(text).is_dir():
            self.svc.error.emit(tr("results.missingFolder", path=text))
            return
        export_tplppl(self.window_, [Path(text)], on_done=lambda _rows: self.refresh())

    def _tool_state(self) -> None:
        busy = self.svc.tplppl_busy
        self.tplppl_btn.setEnabled(not busy)
        self.cancel_tplppl_btn.setVisible(busy)

    def _render_cases(self) -> None:
        self.cases_list.blockSignals(True)
        current = self.cases_list.currentItem().data(Qt.ItemDataRole.UserRole) if self.cases_list.currentItem() else None
        self.cases_list.clear()
        names = rs.case_names(self.results.cases)
        for n, case in enumerate(self.results.cases):
            text = f"{names[rs.case_key(case)]}\n{case.path}\n{tr('results.files', count=len(case.files))}"
            item = QListWidgetItem(swatch(n), text)  # the case's colour on the charts when cases are compared
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if case.checked else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, rs.case_key(case))
            item.setToolTip("\n".join(f.name for f in case.files[:40]))
            self.cases_list.addItem(item)
            if rs.case_key(case) == current:
                self.cases_list.setCurrentItem(item)
        self.cases_list.blockSignals(False)
        self.remove_case_btn.setEnabled(bool(self.results.cases))
        self.views.setCurrentWidget(self.tabs if self.results.cases else self.empty)
        if not self.results.cases:
            self.empty.set_recent(self.svc.prefs.get(pref.RESULTS_RECENT))
        if self.results.cases:
            self.cases_hint.setText(tr("results.selectedCount", count=len(self.results.selected()),
                                       total=len(self.results.cases)))
        elif not self.cases_hint.text():
            self.cases_hint.setText(tr("results.empty"))
        self.update_views()

    def _remove_current(self) -> None:
        item = self.cases_list.currentItem()
        if item is None:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        for case in list(self.results.cases):
            if rs.case_key(case) == key:
                self._remove(case)

    def _case(self, key) -> rs.CaseFolder | None:
        return next((c for c in self.results.cases if rs.case_key(c) == key), None)

    def build_case_menu(self, pos) -> QMenu | None:
        item = self.cases_list.itemAt(pos)
        if item is None:
            return None
        self.cases_list.setCurrentItem(item)
        case = self._case(item.data(Qt.ItemDataRole.UserRole))
        if case is None:
            return None
        model = case_model(case.path)
        menu = QMenu(self)
        shown = item.checkState() == Qt.CheckState.Checked
        menu.addAction(tr("results.menu.hide") if shown else tr("results.menu.show"),
                       lambda: item.setCheckState(Qt.CheckState.Unchecked if shown else Qt.CheckState.Checked))
        menu.addAction(tr("results.menu.only"), lambda: self.only_case(case))
        menu.addAction(tr("results.menu.all"), self.all_cases)
        menu.addSeparator()
        menu.addAction(tr("jobs.openModel"), lambda: self.window_.open_path(model)).setEnabled(model is not None)
        menu.addAction(tr("doc.reveal"),
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(case.path))))
        menu.addAction(tr("bar.tplppl"),
                       lambda: export_tplppl(self.window_, [case.path], on_done=lambda _rows: self.refresh()))
        menu.addSeparator()
        menu.addAction(tr("results.menu.remove"), lambda: self._remove(case))
        return menu

    def only_case(self, case: rs.CaseFolder) -> None:
        for c in self.results.cases:
            c.checked = c is case
        self._render_cases()

    def all_cases(self) -> None:
        for c in self.results.cases:
            c.checked = True
        self._render_cases()

    def _case_toggled(self, item: QListWidgetItem) -> None:
        key = item.data(Qt.ItemDataRole.UserRole)
        for case in self.results.cases:
            if rs.case_key(case) == key:
                case.checked = item.checkState() == Qt.CheckState.Checked
        self.cases_hint.setText(tr("results.selectedCount", count=len(self.results.selected()),
                                   total=len(self.results.cases)))
        self.update_views()

    def _remove(self, case: rs.CaseFolder) -> None:
        self.results.remove(case)
        self._render_cases()

    def update_views(self) -> None:
        w = self.tabs.currentWidget()
        if hasattr(w, "reload"):
            w.reload()

    def case_name(self, case: rs.CaseFolder) -> str:
        return rs.case_names(self.results.cases).get(rs.case_key(case), case.path.name)

    def case_index(self, case: rs.CaseFolder) -> int:
        """The case's place in the list: its colour (``swatch``) when cases are compared."""
        key = rs.case_key(case)
        return next((i for i, c in enumerate(self.results.cases) if rs.case_key(c) == key), 0)

    def retranslate(self) -> None:
        for b, k in ((self.import_files_btn, "results.importFiles"), (self.import_folder_btn, "results.importFolder"),
                     (self.pick_btn, "results.pick"), (self.refresh_btn, "results.refresh"),
                     (self.tplppl_btn, "results.tplppl"), (self.cancel_tplppl_btn, "bar.tplpplCancel")):
            b.setText(tr(k))
        for i, k in enumerate(("results.tab.trends", "results.tab.profiles", "results.tab.summary")):
            self.tabs.setTabText(i, tr(k))
        self.cases_panel.set_title(tr("results.cases"))
        self._render_cases()

    def apply_theme(self) -> None:
        self._render_cases()  # swatches in the new colours; the charts redraw their curves


class _ChartTab(Retranslatable, QWidget):
    """Common layout: chart (+ details below) on the left, the Controles panel on the right.

    Tendências and Perfis can plot Produção and Serviço together: on one chart
    (Serviço dashed) or on two stacked charts with linked X axes (``display``).
    """

    def __init__(self, page: ResultsPage, legend_top: bool = False, transposed: bool = False):
        super().__init__()
        self.page = page
        self._request = 0
        self._load = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        self.status = QLabel(objectName="muted")
        self.status.setWordWrap(True)
        self.status_row = QHBoxLayout()
        self.status_row.addWidget(self.status, 1)
        lay.addLayout(self.status_row)
        self.controls_panel = Panel(tr("results.controls"))
        self.controls_panel.setMinimumWidth(260)
        controls = QWidget()
        self.controls = QVBoxLayout(controls)
        self.controls.setContentsMargins(12, 8, 12, 12)
        self.controls.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(controls)
        self.controls_panel.body_layout.addWidget(scroll)
        split = QSplitter(Qt.Orientation.Vertical)
        self.chart = QWidget()
        cl = QVBoxLayout(self.chart)
        cl.setContentsMargins(0, 0, 0, 0)
        key = type(self).__name__  # each chart remembers its own axis units
        self.plot = MultiAxisPlot(legend_top=legend_top, log_y=True, export_name="grafico", units_key=key)
        self.plot2 = MultiAxisPlot(legend_top=legend_top, log_y=True, export_name="grafico-servico",
                                   units_key=key + ".2")
        self.plot2.setXLink(self.plot)
        self.plot2.hide()
        cl.addWidget(self.plot, 1)
        cl.addWidget(self.plot2, 1)
        self.details = DatasetDetails(transposed=transposed)
        split.addWidget(self.chart)
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(split)
        self.split.addWidget(self.controls_panel)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([900, 290])
        lay.addWidget(self.split, 1)
        self.image_btn = QPushButton(tr("export.image"))
        self.image_btn.clicked.connect(self.export_image)
        self.display = ElidingComboBox(self)  # placed by Tendências and Perfis; owned here in any case
        for key in DISPLAYS:
            self.display.addItem(tr("results.display." + key), key)
        saved = services().prefs.get(pref.RESULTS_DISPLAY)
        self.display.setCurrentIndex(max(0, self.display.findData(saved)))
        self.display.currentIndexChanged.connect(self._display_changed)
        self.markers = QCheckBox(tr("results.markers"), self)
        self.markers.setChecked(services().prefs.get(pref.RESULTS_MARKERS))
        self.markers.toggled.connect(self._markers_changed)
        self.boxes: dict[str, LinePane] = {}
        self.panes: PaneSplitter | None = None
        self.options_panel: Panel | None = None
        self.options: QVBoxLayout | None = None
        self.options_body: QWidget | None = None
        self.option_labels: list[tuple[QLabel, str]] = []
        self.options_drawer: OptionsDrawer | None = None

    # ---- Produção / Serviço / Opções

    def add_line_boxes(self, with_position: bool) -> None:
        """Replace the Controles panel by three resizable panes: Produção, Serviço and Opções.

        A line is drawn when some of its variables are selected; there is no on/off box.
        """
        self.panes = PaneSplitter(Qt.Orientation.Vertical)
        self.panes.setMinimumWidth(260)
        for line in LINES:
            box = LinePane(line, with_position)
            self.boxes[line] = box
            self.panes.add_pane(line, box, 1)
            box.variables.itemSelectionChanged.connect(self.draw)
            if box.position is not None:
                box.position.currentIndexChanged.connect(self.draw)
        self.options_panel = Panel(tr("results.options"))
        body = QWidget()
        self.options = QVBoxLayout(body)
        self.options.setContentsMargins(12, 8, 12, 12)
        self.options.setSpacing(10)
        self.options_body = body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # the controls narrow with the pane
        scroll.setWidget(body)
        self.options_panel.body_layout.addWidget(scroll)
        self.panes.add_pane("options", self.options_panel, 0)
        self.split.replaceWidget(1, self.panes)
        self.controls_panel.hide()
        self.controls_panel.setParent(self)  # kept (unused) so retranslate stays simple
        key = type(self).__name__
        prefs = services().prefs
        self.panes.restore(prefs.get(pref.PANE_SIZES.of(f"results.{key}")),
                           prefs.get(pref.PANE_COLLAPSED.of(f"results.{key}")))
        self.options_drawer = OptionsDrawer(self.panes, "options", self.chart)  # over the chart, when asked
        self.status_row.addWidget(self.options_drawer.button, 0, Qt.AlignmentFlag.AlignTop)
        self.panes.splitterMoved.connect(lambda *_a: self._save_panes())
        self.panes.collapsedChanged.connect(lambda *_a: self._save_panes())

    def _save_panes(self) -> None:
        if self.panes is None:
            return
        st = self.panes.state()
        key = type(self).__name__
        services().prefs.set(pref.PANE_SIZES.of(f"results.{key}"), st["sizes"])
        services().prefs.set(pref.PANE_COLLAPSED.of(f"results.{key}"), st["collapsed"])

    def finish_options(self, *rows: tuple[str, QWidget]) -> None:
        """Opções: the view's rows (``(label key, field)``, e.g. Eixo X), then Exibição, markers and the image.

        Labels sit beside their fields (below them when the pane is too narrow), so the pane stays short.
        """
        form = _form()
        for key, field in (*rows, ("results.display", self.display)):
            label = QLabel(tr(key), objectName="muted")
            label.setBuddy(field)
            self.option_labels.append((label, key))
            form.addRow(label, field)
        self.options.addLayout(form)
        self.options.addWidget(self.markers)
        self.options.addStretch(1)
        self.options.addWidget(self.image_btn)

    def enabled_lines(self) -> list[str]:
        return [line for line, box in self.boxes.items() if box.variables.selectedItems()]

    def selected_variables(self, line: str) -> list[str]:
        return [i.text() for i in self.boxes[line].variables.selectedItems()]

    def symbol(self) -> str | None:
        return "o" if self.markers.isChecked() else None

    def _markers_changed(self, on: bool) -> None:
        services().prefs.set(pref.RESULTS_MARKERS, bool(on))
        self.draw()

    def stacked(self) -> bool:
        return self.display.currentData() == "stacked"

    def target(self, line: str) -> MultiAxisPlot:
        return self.plot2 if self.stacked() and line == "service" else self.plot

    def _display_changed(self) -> None:
        services().prefs.set(pref.RESULTS_DISPLAY, self.display.currentData())
        self.draw()

    def reset_plots(self, x_label: str = "", x_unit: str = "") -> None:
        self.plot.reset(x_label, x_unit)
        self.plot2.reset(x_label, x_unit)
        self.plot2.setVisible(self.stacked() and "service" in self.enabled_lines()
                              and "production" in self.enabled_lines())

    def finish_plots(self) -> None:
        self.plot.finish()
        self.plot2.finish()

    def curve_style(self, n: int, case, k: int, comparing: bool):
        """Comparing cases, a curve takes its case's colour (the swatch) and its ``k``-th dash within the case;
        otherwise the ``n``-th series style."""
        return series_style(self.page.case_index(case) % SERIES_COLOURS + SERIES_COLOURS * k if comparing else n)

    def curve_name(self, line: str, parts: list[str]) -> str:
        return " · ".join([tr("xy." + line)] + parts)

    def export_image(self) -> None:
        if not self.plot2.isVisible():
            save_image_dialog(self, self.plot.getPlotItem(), "grafico.png")
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("export.image"), "grafico.png", "PNG (*.png)")
        if path and not self.chart.grab().save(path):  # both stacked charts in one image
            services().error.emit(tr("plot.saveFailed", path=path))

    def retranslate(self) -> None:
        self.controls_panel.set_title(tr("results.controls"))
        if self.options_panel is not None:
            self.options_panel.set_title(tr("results.options"))
        for label, key in self.option_labels:
            label.setText(tr(key))
        if self.panes is not None:
            self.panes.refresh_labels()
        self.markers.setText(tr("results.markers"))
        for i, key in enumerate(DISPLAYS):
            self.display.setItemText(i, tr("results.display." + key))

    def variables_list(self) -> QListWidget:
        return _variables_list()

    @staticmethod
    def fill_variables(lw: QListWidget, names: list[str], default: bool = True) -> None:
        """New names keep the current selection; ``default`` picks a first variable when nothing was kept."""
        keep = {i.text() for i in lw.selectedItems()}
        lw.blockSignals(True)
        lw.clear()
        for n in names:
            lw.addItem(n)
        wanted = [n for n in names if n in keep] or (_default_variable(names) if default else [])
        for i in range(lw.count()):
            if lw.item(i).text() in wanted:
                lw.item(i).setSelected(True)
        lw.blockSignals(False)

    def fill_line(self, line: str, names: list[str]) -> None:
        """Produção starts with a variable selected; Serviço starts empty (not drawn) until chosen."""
        box = self.boxes[line]
        if not names:
            return
        had = bool(box.variables.selectedItems())
        # Produção falls back to a first variable when its choice vanished; Serviço stays as the user left it.
        self.fill_variables(box.variables, names, default=line == "production" and (had or not box.filled))
        box.filled = True
        box.apply_filter()

    def next_request(self) -> int:
        self._request += 1
        return self._request

    def next_load(self) -> int:
        """Loads (file indexes) have their own counter, so a redraw never drops a pending load."""
        self._load += 1
        return self._load

    def draw(self) -> None:  # pragma: no cover - overridden
        pass


DISPLAYS = ("same", "stacked")


def _variables_list() -> QListWidget:
    lw = QListWidget()
    lw.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)  # Ctrl/Cmd+click for several
    lw.setMinimumHeight(60)
    return lw


def _form() -> QFormLayout:
    """Label beside its field; the field moves below the label when the pane is too narrow for both."""
    form = QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(8)
    form.setVerticalSpacing(8)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return form


class LinePane(Retranslatable, Panel):
    """One line (Produção or Serviço): filter, variables and (Tendências) position.

    Selecting variables draws the line; clearing the selection hides it.
    """

    def __init__(self, line: str, with_position: bool, parent: QWidget | None = None):
        super().__init__(tr("xy." + line), parent)
        self.line = line
        self.filled = False
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        self.position: QComboBox | None = None
        self.position_label: QLabel | None = None
        if with_position:
            self.position = ElidingComboBox(chars=12)
            self.position_label = QLabel(objectName="muted")
            self.position_label.setBuddy(self.position)
            form = _form()
            form.addRow(self.position_label, self.position)
            lay.addLayout(form)
        self.filter = SearchField()
        self.filter.textChanged.connect(self.apply_filter)
        lay.addWidget(self.filter)
        self.variables = _variables_list()
        lay.addWidget(self.variables, 1)
        self.clear_btn = QPushButton()
        self.clear_btn.clicked.connect(self.variables.clearSelection)
        row = QHBoxLayout()
        self.count_label = QLabel(objectName="muted")
        self.count_label.setWordWrap(True)  # never cut off beside Limpar
        row.addWidget(self.count_label, 1)
        row.addWidget(self.clear_btn)
        lay.addLayout(row)
        self.variables.itemSelectionChanged.connect(self._update_count)
        self.body_layout.addWidget(body)
        self.retranslate()

    def apply_filter(self, *_a) -> None:
        words = self.filter.text().casefold().split()
        for i in range(self.variables.count()):
            item = self.variables.item(i)
            text = item.text().casefold()
            item.setHidden(not all(w in text for w in words))
        self._update_count()

    def _update_count(self) -> None:
        n = len(self.variables.selectedItems())
        self.count_label.setText(tr("results.variablesChosen", n=n) if n else tr("results.noneChosen"))
        self.count_label.setToolTip("" if n else tr("results.noneChosen.tip"))
        self.clear_btn.setEnabled(n > 0)

    def retranslate(self) -> None:
        self.set_title(tr("xy." + self.line))
        self.filter.set_placeholder(tr("results.filterVariables"))
        self.filter.setAccessibleName(tr("results.filterVariables"))
        self.variables.setAccessibleName(tr("results.variables"))
        self.variables.setToolTip(tr("results.variables"))
        self.clear_btn.setText(tr("results.clearSelection"))
        if self.position_label is not None:
            self.position_label.setText(tr("results.position"))
        self._update_count()


# ---------------------------------------------------------------- Tendências


class TrendsView(_ChartTab):
    def __init__(self, page: ResultsPage):
        super().__init__(page)
        self.add_line_boxes(with_position=True)
        self.x_axis = ElidingComboBox()
        self.finish_options(("results.xaxis", self.x_axis))
        self.x_axis.currentIndexChanged.connect(self.draw)
        self.positions: dict[str, list[list[rs.TrendPosition]]] = {line: [] for line in LINES}
        self.loaded: dict[str, dat.Dataset] = {}

    def reload(self) -> None:
        cases = self.page.results.selected()
        req = self.next_load()
        self.status.setText(tr("results.loading") if cases else tr("results.noneSelected"))

        def work():
            return {line: [rs.trend_positions(c, line) for c in cases] for line in LINES}

        def done(per_line) -> None:
            if req != self._load or not alive(self):
                return  # stale response
            self.positions = per_line
            self.loaded = {}
            found = False
            for line, box in self.boxes.items():
                first = next((p for p in per_line[line] if p), [])
                found = found or bool(first)
                current = box.position.currentData()
                box.position.blockSignals(True)
                box.position.clear()
                if first:
                    box.position.addItem(tr("results.allPositions"), "*")
                for i, p in enumerate(first):
                    length = f"{p.length:g} m" if p.length is not None else "—"
                    box.position.addItem(f"{p.label} · {length} · {p.file.name}", i)
                idx = box.position.findData(current)
                box.position.setCurrentIndex(idx if idx >= 0 else (1 if first else -1))
                box.position.blockSignals(False)
            self.status.setText("" if found else tr("results.noTrends"))
            self.draw()

        tasks.run(work, done, lambda e: self.status.setText(str(e)), owner=self)

    def _datasets(self, positions: list[rs.TrendPosition]) -> list[dat.Dataset]:
        out = []
        for p in positions:
            key = str(p.file)
            if key not in self.loaded:
                self.loaded[key] = dat.read(p.file)
            out.append(self.loaded[key])
        return out

    def draw(self) -> None:
        req = self.next_request()
        groups = []
        comparing = False
        for line in LINES:  # both lines load, so their variable lists fill; only chosen variables are drawn
            per_case = self.positions.get(line, [])
            first = next((p for p in per_case if p), [])
            choice = self.boxes[line].position.currentData()
            if not first or choice is None:
                continue
            chosen = first if choice == "*" else [first[choice]]
            groups += [(line, p, rs.match_positions(per_case, p)) for p in chosen]
            comparing = comparing or sum(1 for c in per_case if c) > 1
        if not groups:
            self.reset_plots()
            self.details.set_dataset(None)
            return

        def work():
            return [(line, p, self._datasets(matches), matches) for line, p, matches in groups]

        def done(loaded) -> None:
            if req != self._request or not alive(self):
                return
            self._render(loaded, comparing)

        tasks.run(work, done, lambda e: self.status.setText(str(e)), owner=self)

    def _update_choices(self, loaded) -> str:
        """Variables per line and the shared X axis from what was loaded; returns the X column name."""
        by_line: dict[str, list[str]] = {line: [] for line in LINES}
        columns: list[str] = []
        for line, _p, dss, _m in loaded:
            for ds in dss:
                for c in ds.columns:
                    if dat.is_time_column(c.name):
                        continue
                    if c.name not in by_line[line]:
                        by_line[line].append(c.name)
                    if c.name not in columns:
                        columns.append(c.name)
        for line, names in by_line.items():
            self.fill_line(line, names)
        x_current = self.x_axis.currentData()
        self.x_axis.blockSignals(True)
        self.x_axis.clear()
        self.x_axis.addItem(tr("results.xauto"), "")
        for c in columns:
            self.x_axis.addItem(c, c)
        i = self.x_axis.findData(x_current)
        self.x_axis.setCurrentIndex(i if i >= 0 else 0)
        self.x_axis.blockSignals(False)
        return self.x_axis.currentData() or ""

    def _render(self, loaded, comparing: bool) -> None:
        x_name = self._update_choices(loaded)
        self.reset_plots(x_name or "Tempo")
        n = 0
        for line, _pos, dss, matches in loaded:
            wanted = self.selected_variables(line)
            multiple = len(wanted) > 1
            plot = self.target(line)
            dashed = line == "service" and not self.stacked()
            for ds, match in zip(dss, matches):
                xi = ds.column_index(lambda name: name == x_name) if x_name else ds.column_index(dat.is_time_column)
                if xi < 0:
                    continue
                if not x_name:
                    xc = ds.columns[xi]  # unit apart, so the axis can switch units (s → h)
                    plot.getPlotItem().setLabel("bottom", dat.variable_name(xc), units=xc.unit or None)
                for k, var in enumerate(wanted):
                    yi = ds.column_index(lambda name, v=var: name == v)
                    if yi < 0:
                        continue
                    parts = [match.label]
                    if comparing:
                        parts.append(self.page.case_name(match.case))
                    if multiple:
                        parts.append(dat.variable_name(ds.columns[yi]))
                    xs = [r[xi] for r in ds.rows]  # original samples, no temporal interpolation
                    ys = [r[yi] for r in ds.rows]
                    style = self.curve_style(n, match.case, k, comparing)  # past six series: dashes, then markers
                    plot.add_curve(xs, ys, ds.columns[yi].unit, self.curve_name(line, parts), style.color,
                                   dashed="dash" if dashed else style.dash, symbol=self.symbol() or style.symbol)
                    n += 1
        self.finish_plots()
        drawn = self.enabled_lines()
        first = next((dss[0] for line, _p, dss, _m in loaded if dss and line in drawn), None)
        first = first or next((dss[0] for _l, _p, dss, _m in loaded if dss), None)
        note = _job_note(Path(first.file).parent) if first else ""
        self.details.set_dataset(first, note)
        self.status.setText("" if n else tr("results.nothingToPlot"))


# ---------------------------------------------------------------- Perfis


class ProfilesView(_ChartTab):
    def __init__(self, page: ResultsPage):
        super().__init__(page, legend_top=True)
        self.add_line_boxes(with_position=False)
        self.finish_options()
        # The time slider sits above the chart, where the eye already is.
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(tr("results.time"))
        self.time_label = QLabel()
        self.time_label.setMinimumWidth(80)
        self.time_title = QLabel(tr("results.time"), objectName="muted")
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(8, 0, 8, 4)
        row.addWidget(self.time_title)
        row.addWidget(self.slider, 1)
        row.addWidget(self.time_label)
        self.chart.layout().insertWidget(0, bar)
        self._slider_timer = QTimer(self, singleShot=True, interval=150)
        self._slider_timer.timeout.connect(self.draw)
        self.slider.valueChanged.connect(self._slider_moved)
        self.indexes: dict[str, list[tuple[rs.CaseFolder, dict[str, dat.ProfileIndex]]]] = {
            line: [] for line in LINES}
        self.times: list[float] = []

    def retranslate(self) -> None:
        super().retranslate()
        self.time_title.setText(tr("results.time"))
        self.slider.setAccessibleName(tr("results.time"))

    def _slider_moved(self, _v: int) -> None:
        if self.times:
            self.time_label.setText(f"{self.times[self.slider.value()]:.1f} s")
        self._slider_timer.start()

    def reload(self) -> None:
        cases = self.page.results.selected()
        req = self.next_load()
        self.status.setText(tr("results.indexing") if cases else tr("results.noneSelected"))

        def work():
            # headers + instants of both lines, no body
            return {line: [(c, rs.index_profiles(c.of("profile", line))) for c in cases] for line in LINES}

        def done(per_line) -> None:
            if req != self._load or not alive(self):
                return
            self.indexes = per_line
            # One slider for both lines; each line then uses its own nearest instant.
            times = sorted({i.time for line in LINES for _c, idx in per_line[line]
                            for pi in idx.values() for i in pi.instants})
            current = self.times[self.slider.value()] if self.times else None
            self.times = times
            self.slider.blockSignals(True)
            self.slider.setRange(0, max(0, len(times) - 1))
            if times:
                self.slider.setValue(times.index(rs.nearest_instant(times, current)) if current is not None else 0)
            self.slider.blockSignals(False)
            self.time_label.setText(f"{times[self.slider.value()]:.1f} s" if times else "")
            for line in self.boxes:
                cols: list[str] = []
                for _c, idx in per_line[line]:
                    for pi in idx.values():
                        for c in pi.columns:
                            if (not dat.is_time_column(c.name) and not dat.is_length_column(c.name)
                                    and c.name not in cols):
                                cols.append(c.name)
                self.fill_line(line, cols)
            self.status.setText("" if times else tr("results.noProfiles"))
            self.draw()

        tasks.run(work, done, lambda e: self.status.setText(str(e)), owner=self)

    def draw(self) -> None:
        req = self.next_request()
        if not self.times:
            self.reset_plots()
            self.details.set_dataset(None)
            return
        wanted_time = self.times[self.slider.value()]
        wanted = {line: self.selected_variables(line) for line in self.enabled_lines()}
        comparing = any(len(self.indexes.get(line, [])) > 1 for line in wanted)
        self.status.setText(tr("results.loading"))
        indexes = {line: list(self.indexes.get(line, [])) for line in wanted}

        def work():
            out = []
            for line, per_case in indexes.items():
                for case, idx in per_case:
                    pairs = [(f, i.time) for f, pi in idx.items() for i in pi.instants]
                    if not pairs:
                        continue
                    t = rs.nearest_instant(sorted({p[1] for p in pairs}), wanted_time)  # per case and line
                    f = next(Path(p) for p, tt in pairs if tt == t)
                    out.append((line, case, t, self.page.cache.get(f, t)))  # only the requested instant
            return out

        def done(loaded) -> None:
            if req != self._request or not alive(self):
                return  # an older, slower answer never replaces the current selection (A32)
            self._render(loaded, wanted_time, wanted, comparing)

        tasks.run(work, done, lambda e: self.status.setText(str(e)), owner=self)

    def _render(self, loaded, wanted_time, wanted, comparing) -> None:
        self.reset_plots(tr("results.lengthAxis"), "m")
        n = 0
        notes = []
        for line, case, t, ds in loaded:
            variables = wanted.get(line, [])
            multiple = len(variables) > 1
            plot = self.target(line)
            dashed = line == "service" and not self.stacked()
            for k, var in enumerate(variables):
                yi = ds.column_index(lambda name, v=var: name == v)
                if yi < 0:
                    continue
                loc = ds.columns[yi].location
                # Boundary (F) variables against the boundary length, centre (C) against the centre one.
                xi = next((i for i, c in enumerate(ds.columns) if dat.is_length_column(c.name) and c.location == loc),
                          -1)
                if xi < 0:
                    xi = next((i for i, c in enumerate(ds.columns) if dat.is_length_column(c.name)), -1)
                    if xi >= 0 and loc and ds.columns[xi].location and ds.columns[xi].location != loc:
                        notes.append(tr("results.noMatchingAxis", var=var))
                        continue
                if xi < 0:
                    continue
                parts = []
                if comparing:
                    parts.append(self.page.case_name(case))
                if multiple:
                    parts.append(dat.variable_name(ds.columns[yi]))
                if abs(t - wanted_time) > 1e-9:
                    parts.append(tr("results.timeUsed", time=f"{t:.1f}", diff=f"{t - wanted_time:+.1f}"))
                xs = [r[xi] for r in ds.rows]
                ys = [r[yi] for r in ds.rows]
                style = self.curve_style(n, case, k, comparing)  # past six series: dashes, then markers
                plot.add_curve(xs, ys, ds.columns[yi].unit, self.curve_name(line, parts), style.color,
                               dashed="dash" if dashed else style.dash, symbol=self.symbol() or style.symbol)
                n += 1
        self.finish_plots()
        first = loaded[0][3] if loaded else None
        note = _job_note(Path(first.file).parent) if first else ""
        self.details.set_dataset(first, note)
        self.status.setText("; ".join(notes) if notes else ("" if n else tr("results.nothingToPlot")))


# ---------------------------------------------------------------- Resumo permanente


class SummaryResultsView(_ChartTab):
    def __init__(self, page: ResultsPage):
        super().__init__(page, transposed=True)  # one variable per row
        self.file = QComboBox()
        box = QVBoxLayout()
        box.setAlignment(Qt.AlignmentFlag.AlignTop)
        box.addWidget(QLabel(tr("results.file"), objectName="muted"))
        box.addWidget(self.file)
        self.controls.addLayout(box)
        self.metrics = QLabel()
        self.metrics.setWordWrap(True)
        self.metrics.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.controls.addWidget(self.metrics)
        self.controls.addStretch(1)
        self.controls.addWidget(self.image_btn)
        self.file.currentIndexChanged.connect(self.draw)
        self.plot.hide()
        self.image_btn.hide()

    def reload(self) -> None:
        current = self.file.currentData()
        self.file.blockSignals(True)
        self.file.clear()
        for case in self.page.results.selected():
            for f in case.of("summary"):
                self.file.addItem(f"{self.page.case_name(case)} · {f.name}", str(f))
        i = self.file.findData(current)
        self.file.setCurrentIndex(i if i >= 0 else 0)
        self.file.blockSignals(False)
        self.status.setText("" if self.file.count() else tr("results.noSummary"))
        self.draw()

    def draw(self) -> None:
        path = self.file.currentData()
        req = self.next_request()
        if not path:
            self.details.set_dataset(None)
            self.metrics.setText("")
            return

        def done(ds: dat.Dataset) -> None:
            if req != self._request or not alive(self):
                return
            self.details.set_dataset(ds, _job_note(Path(path).parent))
            rows = "".join(f"<tr><td style='padding-right:12px;opacity:.7'>{m.label}</td>"
                           f"<td>{m.value:.10g} {m.unit}</td></tr>" for m in ds.metrics)
            self.metrics.setText(f"<table>{rows}</table>" if rows else "")

        tasks.run(lambda: dat.read(path), done, lambda e: self.status.setText(str(e)), owner=self)


def case_model(folder: Path) -> Path | None:
    """The model a result folder came from: ``<name>.mr3`` (or ``.json``) beside the folder."""
    for suffix in (".mr3", ".json"):
        p = folder.parent / (folder.name + suffix)
        if p.is_file():
            return p
    return None
