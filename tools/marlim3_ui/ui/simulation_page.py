"""Simulação (spec §7): Simular | Lote | Logs and the status of executions."""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from .live import Retranslatable
from ..core import results as results_mod
from ..core.i18n import tr
from ..core.jobs import Job, path_key
from ..core.results import LOG_TAIL_BYTES, read_tail
from . import icons
from .launcher import launch
from ..app.services import services
from .theme import mono_font, tokens
from .components.search_field import SearchField
from .table_tools import TableTools
from .widgets import FlowLayout, Panel, context_menu

LOG_REFRESH_MS = 1000
STATUS_FILTERS = ("runningOrFailed", "all") + results_mod.JOB_STATES
_LOG_RE = re.compile(r"\.(?:log|txt)$", re.IGNORECASE)


class EngineChecks(QWidget):
    """Engine checkboxes; the default enabled engine (or the first enabled one) starts checked."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.lay = FlowLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.boxes: dict[str, QCheckBox] = {}
        self.hint = QLabel(objectName="muted")
        self.hint.setWordWrap(True)
        services().settingsChanged.connect(self.reload)
        self.reload()

    def reload(self) -> None:
        checked = {k for k, b in self.boxes.items() if b.isChecked()}
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w is not None and w is not self.hint:
                w.deleteLater()
        self.boxes = {}
        s = services().settings
        enabled = [e for e in s.engines if e.enabled]
        default = s.default_engine()
        for e in enabled:
            cb = QCheckBox(e.name + ("  (WSL)" if e.kind == "wsl" else ""))
            cb.setToolTip(e.executable)
            cb.setChecked(e.id in checked if checked else (default is not None and e.id == default.id))
            self.boxes[e.id] = cb
            self.lay.addWidget(cb)
        self.hint.setText("" if enabled else tr("sim.noEngines"))
        self.lay.addWidget(self.hint)

    def selected(self):
        ids = {k for k, b in self.boxes.items() if b.isChecked()}
        return [e for e in services().settings.engines if e.id in ids and e.enabled]


class BatchList(QListWidget):
    """Batch files; accepts dropped files and folders (non-recursive)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setWordWrap(True)

    delete_pressed = None

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.delete_pressed:
            self.delete_pressed()
            return
        super().keyPressEvent(e)

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        files: list[Path] = []
        for p in paths:
            files += sorted(p.glob("*.mr3")) + sorted(p.glob("*.json")) if p.is_dir() else [p]
        n = services().add_to_batch(files)
        if n == 0 and files:
            services().notice.emit(tr("batch.nothingAdded"))
        e.acceptProposedAction()


class SimulationPage(Retranslatable, QWidget):
    def __init__(self, docs, window, parent: QWidget | None = None):
        super().__init__(parent)
        self.docs = docs
        self.window_ = window
        self.svc = services()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        engines_row = QHBoxLayout()
        self.engines_label = QLabel(tr("sim.engines"))
        engines_row.addWidget(self.engines_label)
        self.engines = EngineChecks()
        engines_row.addWidget(self.engines, 1)
        lay.addLayout(engines_row)

        # Lote (with the single case on top) | Execuções over the log of the selected run
        self.batch_panel = Panel(tr("sim.tab.batch"))
        bp = QVBoxLayout()
        bp.setContentsMargins(0, 0, 0, 0)
        bp.setSpacing(0)
        bp.addWidget(self._single_tab())
        bp.addWidget(self._batch_tab(), 1)
        self.batch_panel.body_layout.addLayout(bp)
        self.log_panel = Panel(tr("sim.tab.logs"))
        self.log_panel.body_layout.addWidget(self._logs_tab())
        right = QSplitter(Qt.Vertical)
        right.setChildrenCollapsible(False)
        right.addWidget(self._status_panel())
        right.addWidget(self.log_panel)
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 2)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.batch_panel)
        self.split.addWidget(right)
        self.split.setStretchFactor(0, 2)
        self.split.setStretchFactor(1, 3)
        self.split.setSizes([480, 800])
        lay.addWidget(self.split, 1)

        self._log_timer = QTimer(self, interval=LOG_REFRESH_MS)
        self._log_timer.timeout.connect(self._refresh_log)
        self.svc.jobsChanged.connect(lambda _j: self._refresh_jobs())
        self.svc.batchChanged.connect(self._refresh_batch)
        docs.pathChanged.connect(self._doc_path)
        self.case_edit.textChanged.connect(self._refresh_buttons)
        self._doc_path()
        self._refresh_batch()
        self._refresh_jobs()

    # ---------------------------------------------------------------- Simular

    def _single_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(8, 8, 8, 0)
        row = QHBoxLayout()
        self.case_edit = QLineEdit()
        self.case_edit.setPlaceholderText(tr("sim.case.placeholder"))
        self.case_btn = QPushButton(tr("common.browse"))
        self.case_btn.clicked.connect(self._pick_case)
        row.addWidget(self.case_edit, 1)
        row.addWidget(self.case_btn)
        f.addRow(tr("sim.case"), row)
        buttons = QHBoxLayout()
        self.run_btn = QPushButton(icons.icon("run", "accent_text"), tr("sim.run"))
        self.run_btn.setProperty("role", "primary")
        self.run_btn.clicked.connect(self.run_single)
        self.stop_btn = QPushButton(icons.icon("stop", "error"), tr("sim.stop"))
        self.stop_btn.clicked.connect(self.stop_single)
        self.single_note = QLabel(objectName="muted")
        self.single_note.setWordWrap(True)
        buttons.addWidget(self.run_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addWidget(self.single_note, 1)
        f.addRow("", buttons)
        return w

    def _doc_path(self) -> None:
        doc = self.docs.doc
        if doc is not None and doc.path is not None:
            self.case_edit.setText(str(doc.path))

    def _pick_case(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("dialog.open.title"), self.case_edit.text() or str(Path.home()),
                                              tr("dialog.open.filter"))
        if path:
            self.case_edit.setText(path)

    def _case(self) -> Path | None:
        text = self.case_edit.text().strip()
        if not text:
            self.svc.error.emit(tr("bar.run.noFile"))
            return None
        p = Path(text)
        if not p.is_file():
            self.svc.error.emit(tr("sim.case.missing", path=p))
            return None
        return p

    def run_single(self) -> None:
        case = self._case()
        if case is not None:
            launch(self.window_, [case], self.engines.selected())

    def stop_single(self) -> None:
        case = self._case()
        if case is None:
            return
        for job in self.svc.jobs.active_for(case):
            self.svc.jobs.stop(job.id)

    def _refresh_buttons(self) -> None:
        """Rodar needs a case; Interromper and Interromper lote are enabled only while their runs are active."""
        case = self.case_edit.text().strip()
        active = self.svc.jobs.active_inputs()
        self.run_btn.setEnabled(bool(case))
        self.stop_btn.setEnabled(bool(case) and path_key(Path(case)) in active)
        self.stop_batch_btn.setEnabled(any(path_key(Path(f)) in active for f in self.svc.batch()))

    # ---------------------------------------------------------------- Lote

    def _batch_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        row = QHBoxLayout()
        self.add_files_btn = QPushButton(tr("batch.addFiles"))
        self.add_files_btn.clicked.connect(self._add_files)
        self.add_folder_btn = QPushButton(tr("batch.addFolder"))
        self.add_folder_btn.clicked.connect(self._add_folder)
        self.path_edit = QLineEdit(placeholderText=tr("batch.path.placeholder"))
        self.path_edit.returnPressed.connect(self._add_path)
        self.add_path_btn = QPushButton(tr("batch.addPath"))
        self.add_path_btn.clicked.connect(self._add_path)
        for b in (self.add_files_btn, self.add_folder_btn):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        path_row = QHBoxLayout()
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.add_path_btn)
        lay.addLayout(path_row)
        self.batch_list = BatchList()
        lay.addWidget(self.batch_list, 1)
        self.batch_count = QLabel(objectName="muted")  # a row of its own: it wraps as a sentence
        self.batch_count.setWordWrap(True)
        lay.addWidget(self.batch_count)
        bottom = QHBoxLayout()
        self.run_batch_btn = QPushButton(icons.icon("run", "accent_text"), tr("batch.run"))
        self.run_batch_btn.setProperty("role", "primary")
        self.run_batch_btn.clicked.connect(self.run_batch)
        self.stop_batch_btn = QPushButton(icons.icon("stop", "error"), tr("batch.stop"))
        self.stop_batch_btn.clicked.connect(self.stop_batch)
        self.remove_batch_btn = QPushButton(tr("batch.remove"))
        self.remove_batch_btn.clicked.connect(self._remove_selected)
        self.batch_list.delete_pressed = self._remove_selected
        context_menu(self.batch_list, self.build_batch_menu)
        bottom.addWidget(self.remove_batch_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.run_batch_btn)
        bottom.addWidget(self.stop_batch_btn)
        lay.addLayout(bottom)
        return w

    def _refresh_batch(self) -> None:
        self.batch_list.clear()
        files = self.svc.batch()
        for f in files:
            item = QListWidgetItem(f)
            item.setToolTip(f)
            item.setData(Qt.UserRole, f)
            self.batch_list.addItem(item)
        self.batch_count.setText(tr("batch.count", count=len(files)) if files else tr("batch.empty"))
        self.run_batch_btn.setEnabled(bool(files))
        self.remove_batch_btn.setEnabled(bool(files))
        self._refresh_buttons()

    def _remove_selected(self) -> None:
        for item in self.batch_list.selectedItems():
            self.svc.remove_from_batch(item.data(Qt.UserRole))

    def _add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("batch.addFiles"), str(Path.home()), tr("dialog.open.filter"))
        if paths:
            self._report_added(self.svc.add_to_batch(paths), len(paths))

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("batch.addFolder"), str(Path.home()))
        if folder:
            files = sorted(Path(folder).glob("*.mr3")) + sorted(Path(folder).glob("*.json"))  # not recursive
            self._report_added(self.svc.add_to_batch(files), len(files))

    def _add_path(self) -> None:
        text = self.path_edit.text().strip().strip('"')
        if not text:
            return
        p = Path(text)
        if not p.is_file() or p.suffix.lower() not in (".mr3", ".json"):
            self.svc.error.emit(tr("batch.badPath", path=p))
            return
        self._report_added(self.svc.add_to_batch([p]), 1)
        self.path_edit.clear()

    def _report_added(self, added: int, offered: int) -> None:
        if added < offered:
            self.svc.notice.emit(tr("batch.added", added=added, skipped=offered - added))

    def run_batch(self) -> None:
        files = [Path(f) for f in self.svc.batch()]
        missing = [f for f in files if not f.is_file()]
        if missing:
            self.svc.error.emit(tr("batch.missing", files="\n".join(map(str, missing[:10]))))
            files = [f for f in files if f.is_file()]
        launch(self.window_, files, self.engines.selected())

    def build_batch_menu(self, pos) -> QMenu | None:
        item = self.batch_list.itemAt(pos)
        if item is not None and not item.isSelected():
            self.batch_list.setCurrentItem(item)
        selected = [Path(i.data(Qt.UserRole)) for i in self.batch_list.selectedItems()]
        menu = QMenu(self)
        menu.addAction(tr("batch.menu.runSelected"), lambda: self.run_files(selected)).setEnabled(bool(selected))
        menu.addAction(tr("batch.menu.open"), lambda: [self.window_.open_path(p) for p in selected]).setEnabled(
            any(p.is_file() for p in selected))
        menu.addAction(tr("doc.reveal"), lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(selected[0].parent)))).setEnabled(bool(selected))
        menu.addSeparator()
        menu.addAction(tr("batch.remove"), self._remove_selected).setEnabled(bool(selected))
        menu.addAction(tr("batch.menu.clear"), self.svc.clear_batch).setEnabled(self.batch_list.count() > 0)
        return menu

    def run_files(self, files: list[Path]) -> None:
        files = [f for f in files if f.is_file()]
        if files:
            launch(self.window_, files, self.engines.selected())

    def stop_batch(self) -> None:
        for f in self.svc.batch():
            for job in self.svc.jobs.active_for(Path(f)):
                self.svc.jobs.stop(job.id)

    # ---------------------------------------------------------------- Logs

    def _logs_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        row = QHBoxLayout()
        self.log_job = QComboBox()
        self.log_job.currentIndexChanged.connect(self._fill_log_files)
        self.log_file = QComboBox()
        self.log_file.currentIndexChanged.connect(self._refresh_log)
        self.log_file.activated.connect(lambda _i: setattr(self, "_log_file_chosen", True))
        self.log_job.activated.connect(lambda _i: setattr(self, "_log_file_chosen", False))
        self._log_file_chosen = False  # keep the user's file; otherwise the preferred log as it appears
        self.log_filter = SearchField(tr("logs.filter"))
        self.log_filter.textChanged.connect(self._refresh_log)
        self.autoscroll = QCheckBox(tr("logs.autoscroll"), checked=True)
        self.open_log_btn = QPushButton(tr("logs.open"))
        self.open_log_btn.clicked.connect(self._open_log)
        for combo in (self.log_job, self.log_file):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        row.addWidget(self.log_job, 2)
        row.addWidget(self.log_file, 1)
        lay.addLayout(row)
        filter_row = QHBoxLayout()
        filter_row.addWidget(self.log_filter, 1)
        filter_row.addWidget(self.autoscroll)
        filter_row.addWidget(self.open_log_btn)
        lay.addLayout(filter_row)
        self.log_view = QPlainTextEdit(readOnly=True)
        self.log_view.setFont(mono_font())
        self.log_view.setMaximumBlockCount(20000)
        lay.addWidget(self.log_view, 1)
        return w

    def showEvent(self, e) -> None:  # noqa: N802 - Qt API
        super().showEvent(e)
        self._fill_log_jobs()
        self._log_timer.start()  # the log tail refreshes while the page is shown

    def hideEvent(self, e) -> None:  # noqa: N802 - Qt API
        self._log_timer.stop()
        super().hideEvent(e)

    def focus_batch(self) -> None:
        self.batch_list.setFocus()

    def _fill_log_jobs(self) -> None:
        current = self.log_job.currentData()
        self.log_job.blockSignals(True)
        self.log_job.clear()
        for job in self.svc.jobs.visible():
            name, role, key = results_mod.DISPLAY.get(job.state, results_mod.DISPLAY["pending"])
            self.log_job.addItem(icons.icon(name, role), f"{Path(job.input).name} · {job.engine.get('name')} · {tr(key)}",
                                 job.id)
        if current is not None:
            i = self.log_job.findData(current)
            if i >= 0:
                self.log_job.setCurrentIndex(i)
        self.log_job.blockSignals(False)
        self._fill_log_files()

    def _fill_log_files(self) -> None:
        job = self.svc.jobs.jobs.get(self.log_job.currentData())
        current = self.log_file.currentData()
        self.log_file.blockSignals(True)
        self.log_file.clear()
        if job is not None:
            folder = Path(job.logDirectory or job.output)
            names = []
            try:
                names = sorted(e.name for e in os.scandir(folder) if e.is_file() and _LOG_RE.search(e.name))
            except OSError:
                pass
            first = ("simulacao.log", "stdout.log", "stderr.log")
            names.sort(key=lambda n: (first.index(n) if n in first else len(first), n))
            for n in names:
                self.log_file.addItem(n, str(folder / n))
            i = self.log_file.findData(current) if self._log_file_chosen else -1
            self.log_file.setCurrentIndex(i if i >= 0 else 0)
        self.log_file.blockSignals(False)
        self._refresh_log()

    def _refresh_log(self) -> None:
        path = self.log_file.currentData()
        if not path:
            self.log_view.setPlainText(tr("logs.none") if self.log_job.count() else tr("logs.noJobs"))
            return
        try:
            text = read_tail(Path(path), LOG_TAIL_BYTES)
        except OSError as e:
            text = str(e)
        flt = self.log_filter.text().strip().lower()
        if flt:
            text = "\n".join(line for line in text.splitlines() if flt in line.lower())
        if text == self.log_view.toPlainText():
            return
        bar = self.log_view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        keep = bar.value()
        self.log_view.setPlainText(text)
        if self.autoscroll.isChecked() or at_end:
            self.log_view.moveCursor(QTextCursor.End)
        else:
            bar.setValue(keep)

    def _open_log(self) -> None:
        path = self.log_file.currentData()
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ---------------------------------------------------------------- status

    def _status_panel(self) -> QWidget:
        panel = Panel(tr("sim.status"))
        self.status_panel = panel
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(8, 8, 8, 8)
        row = FlowLayout()
        self.filter = QComboBox()
        for key in STATUS_FILTERS:
            self.filter.addItem(tr("sim.filter." + key), key)
        self.filter.currentIndexChanged.connect(self._refresh_jobs)
        self.results_btn = QPushButton(tr("sim.openResults"))
        self.results_btn.clicked.connect(self._open_results)
        self.stop_job_btn = QPushButton(icons.icon("stop", "error"), tr("sim.stop"))
        self.stop_job_btn.clicked.connect(self._stop_job)
        self.recover_btn = QPushButton(tr("run.recover.button"))
        self.recover_btn.clicked.connect(self._recover)
        self.clear_btn = QPushButton(tr("sim.clear"))
        self.clear_btn.clicked.connect(self._clear)
        filter_box = QWidget()
        fl = QHBoxLayout(filter_box)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(QLabel(tr("sim.filter")))
        fl.addWidget(self.filter)
        row.addWidget(filter_box)
        for b in (self.results_btn, self.stop_job_btn, self.recover_btn, self.clear_btn):
            row.add_trailing(b)
        lay.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.table = QTableWidget(0, 5)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._show_job)
        self.table.cellDoubleClicked.connect(lambda *_: self._open_results())
        context_menu(self.table, self.build_job_menu)
        self.table_tools = TableTools(self.table, "status")
        self.details = QPlainTextEdit(readOnly=True)
        self.details.setFont(mono_font())
        split.addWidget(self.table)
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)
        panel.body_layout.addWidget(content)
        return panel

    def _filtered(self) -> list[Job]:
        key = self.filter.currentData()
        jobs = self.svc.jobs.visible()
        if key == "runningOrFailed":
            return [j for j in jobs if j.state in ("running", "failed") or j.unreconciled]
        if key == "all":
            return jobs
        return [j for j in jobs if j.state == key]

    def _refresh_jobs(self) -> None:
        self.table.setHorizontalHeaderLabels([tr("sim.col.input"), tr("sim.col.engine"), tr("sim.col.state"),
                                              tr("sim.col.output"), tr("sim.col.started")])
        selected = self._selected_job()
        jobs = self._filtered()
        self.table.setRowCount(len(jobs))
        t = tokens()
        for r, job in enumerate(jobs):
            state = "unreconciled" if job.unreconciled else job.state
            name, role, key = results_mod.DISPLAY.get(state, results_mod.DISPLAY["pending"])
            cells = [Path(job.input).name, job.engine.get("name", ""), tr(key), job.output,
                     (job.startedAt or "").replace("T", " ")[:19]]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, job.id)
                item.setToolTip(job.input if c == 0 else text)
                if c == 2:
                    item.setForeground(QColor(t.status(role)))
                    item.setIcon(icons.icon(name, role))
                self.table.setItem(r, c, item)
            if selected is not None and job.id == selected.id:
                self.table.selectRow(r)
        self.table.resizeColumnsToContents()
        if self.isVisible():
            self._fill_log_jobs()
        self._show_job()
        self._refresh_buttons()

    def _selected_job(self) -> Job | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return self.svc.jobs.jobs.get(item.data(Qt.UserRole)) if item else None

    def _show_job(self) -> None:
        job = self._selected_job()
        if job is not None and self.log_job.currentData() != job.id:
            self.show_log(job.id)
        self.results_btn.setEnabled(job is not None)
        self.stop_job_btn.setEnabled(bool(job and results_mod.is_active(job.state)))
        self.recover_btn.setEnabled(bool(job and job.unreconciled))
        if job is None:
            self.details.setPlainText("")
            return
        lines = [f"{tr('sim.col.input')}: {job.input}", f"{tr('sim.col.engine')}: {job.engine.get('name')} "
                 f"({job.engine.get('version') or '—'})", f"{tr('sim.col.output')}: {job.output}"]
        if job.error:
            lines.append(f"{tr('sim.error')}: {job.error}")
        if job.exitCode is not None or job.signal:
            lines.append(f"exit: {job.exitCode} {job.signal or ''}".rstrip())
        if job.schemaWarnings:
            lines.append("")
            lines.append(tr("sim.schemaWarnings", count=len(job.schemaWarnings)))
            lines += ["  " + w for w in job.schemaWarnings[:50]]
        for ch in ("stdout", "stderr"):
            text = self.svc.jobs.tail(job.id, ch)
            if not text:
                p = Path(job.output) / f"{ch}.log"
                try:
                    text = read_tail(p, 16 * 1024) if p.is_file() else ""
                except OSError:
                    text = ""
            if text:
                lines += ["", f"── {ch} ──", text[-6000:]]
        self.details.setPlainText("\n".join(lines))

    def build_job_menu(self, pos) -> QMenu | None:
        index = self.table.indexAt(pos)
        if not index.isValid():
            return None
        self.table.selectRow(index.row())
        job = self._selected_job()
        if job is None:
            return None
        output = Path(job.output)
        menu = QMenu(self)
        menu.addAction(tr("jobs.stop"), self._stop_job).setEnabled(results_mod.is_active(job.state))
        menu.addAction(tr("jobs.viewLog"), lambda: self.show_log(job.id))
        menu.addAction(tr("jobs.openResults"), self._open_results).setEnabled(output.is_dir())
        menu.addAction(tr("jobs.openFolder"),
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(output)))).setEnabled(output.is_dir())
        menu.addAction(tr("jobs.copyCommand"), lambda: QGuiApplication.clipboard().setText(job_command(job)))
        menu.addSeparator()
        menu.addAction(tr("run.recover.button"), self._recover).setEnabled(job.unreconciled)
        menu.addAction(tr("jobs.hide"), lambda: (self.svc.jobs.hide(job.id), self._refresh_jobs())).setEnabled(
            job.state in results_mod.TERMINAL and not job.unreconciled)
        return menu

    def show_log(self, job_id: str) -> None:
        if job_id != self.log_job.currentData():
            self._log_file_chosen = False
        self._fill_log_jobs()
        i = self.log_job.findData(job_id)
        if i >= 0:
            self.log_job.setCurrentIndex(i)

    def _open_results(self) -> None:
        job = self._selected_job()
        if job is not None:
            self.window_.show_results([Path(job.output)])

    def _stop_job(self) -> None:
        job = self._selected_job()
        if job is not None:
            self.svc.jobs.stop(job.id)

    def _recover(self) -> None:
        job = self._selected_job()
        if job is None or not job.unreconciled:
            return
        answer = QMessageBox.warning(self, tr("run.recover.button"),
                                     tr("run.recover.confirm", input=job.input, output=job.output),
                                     QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Yes:
            self.svc.jobs.recover(job.id)

    def _clear(self) -> None:
        answer = QMessageBox.question(self, tr("sim.clear"), tr("sim.clear.confirm"))
        if answer == QMessageBox.Yes:
            self.svc.jobs.clear_finished()
            self._refresh_jobs()

    def retranslate(self) -> None:
        self.engines_label.setText(tr("sim.engines"))
        self.batch_panel.set_title(tr("sim.tab.batch"))
        self.log_panel.set_title(tr("sim.tab.logs"))
        self.status_panel.set_title(tr("sim.status"))
        for i, key in enumerate(STATUS_FILTERS):
            self.filter.setItemText(i, tr("sim.filter." + key))
        self.run_btn.setText(tr("sim.run"))
        self.stop_btn.setText(tr("sim.stop"))
        self.engines.reload()
        self._refresh_batch()
        self._refresh_jobs()


def job_command(job: Job) -> str:
    """The command line of a job, quoted for a shell."""
    args = [str(a) for a in job.args]
    exe = str(job.engine.get("executable") or "")
    if exe and (not args or args[0] != exe):
        args.insert(0, exe)
    return shlex.join(args)
