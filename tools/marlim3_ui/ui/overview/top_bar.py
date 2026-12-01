"""Overview top bar (spec §4.2): run, status, results path, TPL/PPL, save."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QToolButton, QVBoxLayout, QWidget

from ...core import results as results_mod
from ...core.i18n import tr
from ..theme import tokens
from ..widgets import ElidedLabel, ghost_button


class StatusChip(QLabel):
    """Symbol + colour + text, never colour alone."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setTextFormat(Qt.PlainText)
        self.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)

    def set_state(self, state: str, error: str | None = None) -> None:
        symbol, role, key = results_mod.DISPLAY.get(state, results_mod.DISPLAY["pending"])
        text = f"{symbol}  {tr(key)}"
        color = tokens().status(role)
        self.setText(text)
        self.setAccessibleName(tr(key))
        tip = tr(key) + (f"\n{tr('status.error', error=error)}" if error else "")
        self.setToolTip(tip)
        self.setStyleSheet(
            f"QLabel {{ color: {color}; border: 1px solid {color}; border-radius: 11px;"
            f" padding: 2px 10px; font-weight: 600; background: transparent; }}"
        )


RESULT_MENU_STATES = ("completed", "failed", "cancelled", "results")  # the chip gets a ▾ menu


class TopBar(QFrame):
    def __init__(self, docs, runs, window: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("topBar")
        self.docs, self.runs, self.window_ = docs, runs, window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 8)
        outer.setSpacing(4)
        lay = QHBoxLayout()
        lay.setSpacing(12)
        path_row = QHBoxLayout()
        path_row.setSpacing(4)
        outer.addLayout(lay)
        outer.addLayout(path_row)

        self.run_btn = QPushButton()
        self.run_btn.setProperty("role", "primary")
        self.run_btn.clicked.connect(lambda: runs.run(window))
        self.stop_btn = QPushButton()
        self.stop_btn.setProperty("role", "danger")
        self.stop_btn.clicked.connect(runs.stop)
        self.status = StatusChip()
        # Concluída / falhou: a menu beside the chip (log, Resultados, folder, TPL/PPL, copy…)
        self.result_btn = ghost_button("▾", "")
        self.result_btn.setObjectName("statusMenu")
        self.result_btn.setPopupMode(QToolButton.InstantPopup)
        self.result_menu = QMenu(self.result_btn)
        self.result_menu.aboutToShow.connect(self._fill_result_menu)
        self.result_btn.setMenu(self.result_menu)
        self.results_label = ElidedLabel(objectName="muted")
        self.open_folder = ghost_button("↗", tr("bar.openFolder"))
        self.open_folder.clicked.connect(self._open_folder)
        self.tpl_btn = QPushButton()
        self.tpl_btn.clicked.connect(lambda: runs.export_tplppl(window))
        self.tpl_cancel = QPushButton()
        self.tpl_cancel.clicked.connect(runs.cancel_tplppl)
        self.save_btn = QPushButton()
        self.save_btn.clicked.connect(lambda: docs.save())

        # Two lines so a long results path never widens the window: actions, then the path.
        for w in (self.run_btn, self.stop_btn):
            lay.addWidget(w)
        chip = QHBoxLayout()
        chip.setSpacing(2)
        chip.addWidget(self.status)
        chip.addWidget(self.result_btn)
        lay.addLayout(chip)
        lay.addStretch(1)
        lay.addWidget(self.tpl_btn)
        lay.addWidget(self.tpl_cancel)
        lay.addWidget(self.save_btn)
        path_row.addWidget(self.results_label, 1)
        path_row.addWidget(self.open_folder)

        docs.changed.connect(self.update_state)
        docs.pathChanged.connect(self.update_state)
        runs.statusChanged.connect(self.update_state)
        runs.jobsChanged.connect(self.update_state)
        runs.settingsChanged.connect(self.update_state)
        runs.tplpplChanged.connect(self.update_state)
        self.retranslate()

    def retranslate(self) -> None:
        self.run_btn.setText(tr("bar.run"))  # no engine name on the button
        self.stop_btn.setText(tr("bar.stop"))
        self.tpl_btn.setText(tr("bar.tplppl"))
        self.tpl_cancel.setText(tr("bar.tplpplCancel"))
        self.save_btn.setText(tr("bar.save"))
        self.open_folder.setToolTip(tr("bar.openFolder"))
        self.result_btn.setToolTip(tr("bar.resultMenu"))
        self.result_btn.setAccessibleName(tr("bar.resultMenu"))
        self.update_state()

    def update_state(self) -> None:
        docs, runs = self.docs, self.runs
        ok, why = runs.can_run()
        self.run_btn.setEnabled(ok)
        self.run_btn.setToolTip(why or (runs.engine.name if runs.engine else ""))
        job = runs.current_job()
        running = bool(job and results_mod.is_active(job.state))
        self.stop_btn.setVisible(running)
        self.stop_btn.setEnabled(running and job.state != "stopping")
        self.status.set_state(runs.state if docs.has_document else "pending", runs.status_error)
        self.status.setVisible(docs.has_document)
        self.result_btn.setVisible(docs.has_document and runs.state in RESULT_MENU_STATES)
        folder = runs.result_folder()
        if not docs.has_document:
            self.results_label.setText("")
        elif folder is not None:
            self.results_label.setText(f"{tr('bar.results')} {folder}")
        else:
            self.results_label.setText(tr("bar.noResults"))
        self.results_label.setToolTip(self.results_label.text())
        self.open_folder.setEnabled(bool(runs.folder and runs.inspection and runs.inspection.exists))
        busy = runs.tplppl_busy
        self.tpl_btn.setEnabled(folder is not None and not busy)
        self.tpl_btn.setToolTip(tr("bar.tplppl.busy") if busy else ("" if folder else tr("bar.tplppl.noFolder")))
        self.tpl_cancel.setVisible(busy)
        self.save_btn.setEnabled(bool(docs.doc and docs.doc.dirty and docs.doc.path))

    def _open_folder(self) -> None:
        if self.runs.folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.runs.folder)))

    # ---- ▾ menu of a finished simulation

    def _main_window(self):
        return self.window_.window()

    def _fill_result_menu(self) -> None:
        self.build_result_menu(self.result_menu)

    def build_result_menu(self, menu: QMenu) -> QMenu:
        """Log, results and copy actions for the simulation shown by the chip."""
        from ..simulation_page import job_command

        menu.clear()
        runs = self.runs
        job = runs.current_job()
        main = self._main_window()
        folder = runs.folder if runs.folder and runs.inspection and runs.inspection.exists else None
        if job is None or job.state != "failed":
            folder = folder or (Path(job.output) if job and Path(job.output).is_dir() else None)
        menu.addAction(tr("jobs.viewLog"), lambda: self._show_log(job.id) if job else None).setEnabled(
            job is not None and hasattr(main, "simulation"))
        menu.addAction(tr("jobs.openResults"), lambda: main.show_results([folder])).setEnabled(
            folder is not None and hasattr(main, "show_results"))
        menu.addAction(tr("jobs.openFolder"),
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))).setEnabled(
            folder is not None)
        menu.addAction(tr("bar.tplppl"), lambda: runs.export_tplppl(self.window_)).setEnabled(
            self.tpl_btn.isEnabled())
        menu.addSeparator()
        error = (job.error if job else None) or runs.status_error
        if error:
            menu.addAction(tr("bar.copyError"), lambda: QGuiApplication.clipboard().setText(error))
        menu.addAction(tr("bar.copyResultsPath"),
                       lambda: QGuiApplication.clipboard().setText(str(folder))).setEnabled(folder is not None)
        menu.addAction(tr("jobs.copyCommand"),
                       lambda: QGuiApplication.clipboard().setText(job_command(job))).setEnabled(job is not None)
        menu.addSeparator()
        ok, _why = runs.can_run()
        menu.addAction(tr("bar.runAgain"), lambda: runs.run(self.window_)).setEnabled(ok)
        return menu

    def _show_log(self, job_id: str) -> None:
        main = self._main_window()
        main.show_page("simulation")
        main.simulation.show_log(job_id)
