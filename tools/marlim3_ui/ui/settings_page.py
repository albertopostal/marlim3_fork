"""Preferências (spec §11): the settings form in sections, with a shared, persisted draft."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QDialog, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QRadioButton, QScrollArea, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from ..core import engines_local
from ..core import jobs as jobs_mod
from ..core import settings as settings_mod
from ..core.i18n import tr
from ..core.settings import Engine, Settings
from . import association, icons, tasks, theme
from .components.icon_label import IconLabel
from .services import services


def bundled_engine() -> Path | None:
    """Engine shipped with the interface: ``<UI folder>/engine`` first, then the tools tree."""
    local = engines_local.find_local_engine()
    if local is not None:
        return local
    name = "Marlim3.exe" if sys.platform.startswith("win") else "Marlim3"
    roots = [Path(__file__).resolve().parents[2]]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.insert(0, Path(meipass))
    for root in roots:
        p = root / "marlim3" / name
        if p.is_file():
            return p
    return None


class EngineRow:
    def __init__(self, page: SettingsPage, engine: Engine, row: int):
        self.page = page
        self.engine = engine
        g = page.engine_grid
        self.name = QLineEdit(engine.name)
        self.name.setPlaceholderText(tr("settings.engine.name"))
        self.exe = QLineEdit(engine.executable)
        self.exe.setPlaceholderText(tr("settings.engine.exe"))
        self.browse = QPushButton(tr("common.browse"))
        self.wsl = QCheckBox("WSL")
        self.wsl.setChecked(engine.kind == "wsl")
        self.dist = QLineEdit(engine.distribution or "")
        self.dist.setPlaceholderText(tr("settings.engine.dist"))
        self.dist.setMaximumWidth(140)
        self.enabled = QCheckBox(tr("settings.engine.enabled"))
        self.enabled.setChecked(engine.enabled)
        self.default = QRadioButton(tr("settings.engine.default"))
        self.default.setChecked(engine.default)
        page.default_group.addButton(self.default)
        self.verify = QPushButton(tr("engine.verify"))
        self.remove = QPushButton()
        self.remove.setIcon(icons.icon("remove"))
        self.remove.setToolTip(tr("settings.engine.remove"))
        self.remove.setAccessibleName(tr("settings.engine.remove") + " " + engine.name)
        self.result = IconLabel(objectName="muted", wrap=True)
        widgets = (self.name, self.exe, self.browse, self.wsl, self.dist, self.enabled, self.default, self.verify,
                   self.remove)
        for col, w in enumerate(widgets):
            g.addWidget(w, row * 2, col)
        g.addWidget(self.result, row * 2 + 1, 0, 1, len(widgets))
        self.widgets = widgets + (self.result,)
        self.dist.setVisible(self.wsl.isChecked())
        for w in (self.name, self.exe, self.dist):
            w.textChanged.connect(page.changed)
        for w in (self.wsl, self.enabled, self.default):
            w.toggled.connect(page.changed)
        self.wsl.toggled.connect(self.dist.setVisible)
        # The name follows the executable's version until the user types another one.
        current = engines_local.suggest_engine_name(engine.executable, engine.kind == "wsl")
        self._suggested = engine.name if engine.name and engine.name == current else None
        self.exe.textChanged.connect(self.suggest_name)
        self.wsl.toggled.connect(self.suggest_name)
        self.browse.clicked.connect(self._browse)
        self.verify.clicked.connect(self._verify)
        self.remove.clicked.connect(lambda: page.remove_engine(self))

    def suggest_name(self, *_a) -> None:
        name = self.name.text().strip()
        if name and name != self._suggested:
            return  # typed by the user: kept
        new = engines_local.suggest_engine_name(self.exe.text(), self.wsl.isChecked())
        if not new:
            return
        new = engines_local.unique_name(new, [r.name.text() for r in self.page.rows if r is not self])
        self._suggested = new
        self.name.setText(new)

    def _browse(self) -> None:
        start = self.exe.text() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self.page, tr("settings.engine.exe"), start)
        if path:
            self.exe.setText(path)

    def value(self) -> Engine:
        e = self.engine
        return Engine(e.id, self.name.text().strip(), self.exe.text().strip(),
                      "wsl" if self.wsl.isChecked() else "native", self.enabled.isChecked(),
                      self.default.isChecked(), self.dist.text().strip() or None)

    def _verify(self) -> None:
        engine = self.value()
        self.result.setText(tr("engine.verifying"))

        def done(check: jobs_mod.EngineCheck) -> None:
            if check.ok:
                self.result.set_message("success", tr("engine.verified", version=check.version))
            else:
                self.result.set_message("error", check.message)

        tasks.run(lambda: jobs_mod.check_engine(engine), done, lambda e: self.result.set_message("error", str(e)))

    def dispose(self) -> None:
        self.page.default_group.removeButton(self.default)
        for w in self.widgets:
            w.setParent(None)
            w.deleteLater()


SECTIONS = ("general", "engines", "execution", "python", "mr2")


class SettingsPage(QWidget):
    """The settings form, split into sections (side list); the draft is shared by every window."""

    def __init__(self, docs, window, parent: QWidget | None = None):
        super().__init__(parent)
        self.docs = docs
        self.window_ = window
        self.svc = services()
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.title = QLabel(tr("settings.title"), self, objectName="panelTitle")
        self.title.hide()  # the dialog title says it
        self.draft_note = QLabel(objectName="muted")
        body = QHBoxLayout()
        body.setSpacing(12)
        self.sections = QListWidget(objectName="toolsNav")
        self.sections.setFixedWidth(200)
        self.pages = QStackedWidget()
        self.sections.currentRowChanged.connect(self.pages.setCurrentIndex)
        body.addWidget(self.sections)
        body.addWidget(self.pages, 1)
        outer.addLayout(body, 1)

        def section(name: str) -> QVBoxLayout:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(4, 0, 4, 0)
            lay.setSpacing(12)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
            self.sections.addItem(QListWidgetItem())
            return lay

        # Geral
        lay = section("general")
        form = QFormLayout()
        self.language = QComboBox()
        self.language.addItem("Português (Brasil)", "pt-BR")
        self.language.addItem("English", "en")
        form.addRow(tr("settings.language"), self.language)
        # Interface font size: a window preference (not in the settings JSON), applied at once
        self.font_size = QComboBox()  # first item: the default (its size shown); then fixed sizes
        self._fill_font_sizes()
        try:
            saved = float(window.prefs.value("ui/fontSize", 0) or 0) if hasattr(window, "prefs") else 0
        except (TypeError, ValueError):
            saved = 0
        i = self.font_size.findData(saved) if saved else 0
        if saved and i < 0:  # a size saved by hand outside the list
            self.font_size.addItem(f"{saved:g} pt", saved)
            i = self.font_size.count() - 1
        self.font_size.setCurrentIndex(max(0, i))
        self.font_size.currentIndexChanged.connect(self._font_size_changed)
        self.font_size_label = QLabel(tr("settings.fontSize"))
        form.addRow(self.font_size_label, self.font_size)
        # Theme and density: window preferences too, applied at once
        self.theme_mode = QComboBox()
        self.theme_label = QLabel(tr("settings.theme"))
        form.addRow(self.theme_label, self.theme_mode)
        self.density = QComboBox()
        self.density_label = QLabel(tr("settings.density"))
        form.addRow(self.density_label, self.density)
        self._fill_appearance()
        self.theme_mode.currentIndexChanged.connect(self._theme_mode_changed)
        self.density.currentIndexChanged.connect(self._density_changed)
        lay.addLayout(form)
        self.assoc_btn = QPushButton(tr("menu.associate"))
        self.assoc_btn.clicked.connect(lambda: association.apply(self))
        self.assoc_note = QLabel(tr("settings.associate.note"), objectName="muted")
        self.assoc_note.setWordWrap(True)
        arow = QHBoxLayout()
        arow.addWidget(self.assoc_btn)
        arow.addStretch(1)
        lay.addLayout(arow)
        lay.addWidget(self.assoc_note)
        for w in (self.assoc_btn, self.assoc_note):  # Windows and Linux desktops only
            w.setVisible(sys.platform.startswith(("win", "linux")))
        lay.addStretch(1)

        # Motores
        lay = section("engines")
        guide = QLabel(tr("settings.engines.guide"), objectName="muted")  # shown once, above the list
        guide.setWordWrap(True)
        lay.addWidget(guide)
        self.engine_box = QWidget()
        self.engine_grid = QGridLayout(self.engine_box)
        self.engine_grid.setContentsMargins(0, 0, 0, 0)
        self.default_group = QButtonGroup(self)
        self.default_group.setExclusive(True)
        lay.addWidget(self.engine_box)
        erow = QHBoxLayout()
        self.add_btn = QPushButton("+ " + tr("settings.engine.add"))
        self.add_btn.clicked.connect(lambda: self.add_engine())
        self.bundled_btn = QPushButton(tr("engine.bundled"))
        self.bundled_btn.setVisible(bundled_engine() is not None)
        self.bundled_btn.clicked.connect(self._add_bundled)
        self.releases_btn = QPushButton(tr("settings.releases"))
        self.releases_btn.setToolTip(settings_mod.RELEASES_URL)
        self.releases_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(settings_mod.RELEASES_URL)))
        erow.addWidget(self.add_btn)
        erow.addWidget(self.bundled_btn)
        self.scan_btn = QPushButton(tr("settings.engines.scan"))
        self.scan_btn.setToolTip(tr("settings.engines.scan.tip", folder=str(engines_local.engine_folder() or "engine")))
        self.scan_btn.clicked.connect(self.add_folder_engines)
        erow.addWidget(self.scan_btn)
        erow.addStretch(1)
        erow.addWidget(self.releases_btn)
        lay.addLayout(erow)
        lay.addStretch(1)

        # Execução
        lay = section("execution")
        form = QFormLayout()
        self.output = QLineEdit()
        self.output.setPlaceholderText(tr("engine.outputHint"))
        form.addRow(tr("engine.output"), self.output)
        self.parallelism = QSpinBox(minimum=1, maximum=256)
        self.parallelism.setToolTip(tr("settings.parallelism.note"))
        form.addRow(tr("settings.parallelism"), self.parallelism)
        lay.addLayout(form)
        self.parallelism_note = QLabel(tr("settings.parallelism.note"), objectName="muted")
        self.parallelism_note.setWordWrap(True)
        lay.addWidget(self.parallelism_note)
        self.confirm_replace = QCheckBox(tr("settings.confirmReplace"))
        self.confirm_replace_note = QLabel(tr("settings.confirmReplace.note"), objectName="muted")
        self.confirm_replace_note.setWordWrap(True)
        lay.addWidget(self.confirm_replace)
        lay.addWidget(self.confirm_replace_note)
        lay.addStretch(1)

        # Python e conversores
        lay = section("python")
        form = QFormLayout()
        self.python = QLineEdit()
        self.python.setPlaceholderText("python")
        form.addRow(tr("settings.python"), self._with_browse(self.python))
        lay.addLayout(form)
        self.python_note = QLabel(tr("settings.python.note"), objectName="muted")
        self.python_note.setWordWrap(True)
        self.python_note.setTextFormat(Qt.RichText)
        lay.addWidget(self.python_note)
        lay.addStretch(1)

        # Marlim2 legado
        lay = section("mr2")
        form = QFormLayout()
        self.mr2 = QLineEdit()
        form.addRow(tr("settings.mr2"), self._with_browse(self.mr2))
        lay.addLayout(form)
        self.mr2_note = QLabel(tr("settings.mr2.note"), objectName="muted")
        self.mr2_note.setWordWrap(True)
        lay.addWidget(self.mr2_note)
        lay.addStretch(1)

        self.problems = IconLabel(wrap=True)
        outer.addWidget(self.problems)
        outer.addWidget(self.draft_note)
        brow = QHBoxLayout()
        self.apply_btn = QPushButton(tr("settings.apply"))
        self.apply_btn.setProperty("role", "primary")
        self.apply_btn.clicked.connect(self.apply)
        self.discard_btn = QPushButton(tr("settings.discard"))
        self.discard_btn.clicked.connect(self.discard)
        self.export_btn = QPushButton(tr("settings.export"))
        self.export_btn.clicked.connect(self.export)
        self.import_btn = QPushButton(tr("settings.import"))
        self.import_btn.clicked.connect(self.import_)
        for b in (self.export_btn, self.import_btn):
            brow.addWidget(b)
        brow.addStretch(1)
        for b in (self.discard_btn, self.apply_btn):
            brow.addWidget(b)
        outer.addLayout(brow)
        self._label_sections()
        self.sections.setCurrentRow(0)

        self.rows: list[EngineRow] = []
        for w in (self.output, self.python, self.mr2):
            w.textChanged.connect(self.changed)
        self.language.currentIndexChanged.connect(self.changed)
        self.parallelism.valueChanged.connect(self.changed)
        self.confirm_replace.toggled.connect(self.changed)
        self.svc.draftChanged.connect(self._external_draft)
        self.svc.settingsChanged.connect(self._external_draft)
        self.load(self.svc.draft())

    def _with_browse(self, edit: QLineEdit) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(edit, 1)
        b = QPushButton(tr("common.browse"))
        b.clicked.connect(lambda: self._browse_into(edit))
        h.addWidget(b)
        return w

    def _browse_into(self, edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "", edit.text() or str(Path.home()))
        if path:
            edit.setText(path)

    # ---- draft <-> form

    def load(self, s: Settings) -> None:
        self._loading = True
        try:
            self.language.setCurrentIndex(max(0, self.language.findData(s.language)))
            self.output.setText(s.outputDirectory)
            self.parallelism.setValue(max(1, s.parallelism))
            self.python.setText(s.python)
            self.mr2.setText(s.mr2Executable)
            self.confirm_replace.setChecked(s.confirmReplace)
            self._hide_panel_on_focus = s.hidePanelOnFocus  # kept in the JSON, not shown
            for r in self.rows:
                r.dispose()
            self.rows = []
            for e in s.engines:
                self._append(e)
        finally:
            self._loading = False
        self._validate()

    def _append(self, e: Engine) -> None:
        self.rows.append(EngineRow(self, e, len(self.rows)))
        self.add_btn.setEnabled(len(self.rows) < settings_mod.MAX_ENGINES)

    def value(self) -> Settings:
        engines = [r.value() for r in self.rows]
        if engines and not any(e.default and e.enabled for e in engines):
            first = next((e for e in engines if e.enabled), None)
            if first is not None:
                first.default = True  # without an explicit default, the first enabled one
        return Settings(self.language.currentData(), engines, self.output.text().strip(), self.parallelism.value(),
                        self.python.text().strip() or "python", self.mr2.text().strip(),
                        getattr(self, "_hide_panel_on_focus", True), self.confirm_replace.isChecked())

    def changed(self, *_a) -> None:
        if self._loading:
            return
        self._loading = True  # our own draft signal must not reload the form
        try:
            self.svc.save_draft(self.value())
        finally:
            self._loading = False
        self._validate()

    def _external_draft(self) -> None:
        if not self._loading:
            self.load(self.svc.draft())

    def _validate(self) -> list[str]:
        problems = settings_mod.validate(self.value())
        self.problems.set_message("warning", "\n".join(problems))
        self.draft_note.setText(tr("settings.draftPending") if self.svc.has_draft else "")
        return problems

    # ---- engines

    def add_engine(self, name: str = "", exe: str = "") -> None:
        if len(self.rows) >= settings_mod.MAX_ENGINES:
            return
        taken = [r.engine.id for r in self.rows]
        e = Engine(settings_mod.make_engine_id(name or "motor", taken), name, exe, default=not self.rows)
        self._append(e)
        if exe and not name:
            self.rows[-1].suggest_name()
        self.changed()

    def _add_bundled(self) -> None:
        p = bundled_engine()
        if p is not None:
            self.add_engine("", str(p))

    def _fill_font_sizes(self) -> None:
        current = self.font_size.currentData()
        self.font_size.blockSignals(True)
        self.font_size.clear()
        self.font_size.addItem(tr("settings.fontSize.default", size=f"{theme.default_points():g}"), 0.0)
        for pt in theme.FONT_SIZES:
            self.font_size.addItem(f"{pt} pt", float(pt))
        i = self.font_size.findData(current) if current is not None else 0
        self.font_size.setCurrentIndex(max(0, i))
        self.font_size.blockSignals(False)

    def _fill_appearance(self) -> None:
        """Theme and density choices, in the current language, with the current values selected."""
        for combo, items, current in (
            (self.theme_mode, ((theme.SYSTEM, "menu.theme.system"), (theme.DARK, "menu.theme.dark"),
                               (theme.LIGHT, "menu.theme.light")), theme.mode()),
            (self.density, ((theme.COMFORTABLE, "settings.density.comfortable"),
                            (theme.COMPACT, "settings.density.compact")), theme.metrics().density),
        ):
            combo.blockSignals(True)
            combo.clear()
            for value, key in items:
                combo.addItem(tr(key), value)
            combo.setCurrentIndex(max(0, combo.findData(current)))
            combo.blockSignals(False)
        self.density.setToolTip(tr("settings.density.note"))

    def _theme_mode_changed(self, _index: int) -> None:
        if hasattr(self.window_, "set_theme"):
            self.window_.set_theme(self.theme_mode.currentData())

    def _density_changed(self, _index: int) -> None:
        if hasattr(self.window_, "set_density"):
            self.window_.set_density(self.density.currentData())

    def _font_size_changed(self, _index: int) -> None:
        points = float(self.font_size.currentData() or 0)  # 0: the default size
        if hasattr(self.window_, "set_font_size"):
            self.window_.set_font_size(points)

    def add_folder_engines(self) -> int:
        """Add every engine of ``<UI folder>/engine`` that is not configured yet; returns how many."""
        folder = engines_local.engine_folder()
        found = engines_local.list_local_engines(folder)
        known = {str(Path(r.value().executable)).casefold() for r in self.rows}
        added = 0
        for p in found:
            if str(p).casefold() in known or len(self.rows) >= settings_mod.MAX_ENGINES:
                continue
            self.add_engine("", str(p))
            added += 1
        if added:
            self.svc.notice.emit(tr("settings.engines.scan.added", count=added))
        else:
            self.svc.notice.emit(tr("settings.engines.scan.none", folder=str(folder or "engine")))
        return added

    def remove_engine(self, row: EngineRow) -> None:
        values = [r.value() for r in self.rows if r is not row]
        self._loading = True
        try:
            for r in self.rows:
                r.dispose()
            self.rows = []
            for e in values:
                self._append(e)
        finally:
            self._loading = False
        self.changed()

    # ---- actions

    def remove_empty_engines(self) -> int:
        """Drop engine rows with neither name nor executable (on apply and when Preferências closes)."""
        empty = [r for r in self.rows if settings_mod.is_empty_engine(r.value())]
        if not empty:
            return 0
        values = settings_mod.without_empty_engines(self.value()).engines
        self._loading = True
        try:
            for r in self.rows:
                r.dispose()
            self.rows = []
            for e in values:
                self._append(e)
        finally:
            self._loading = False
        self.changed()
        return len(empty)

    def apply(self) -> None:
        self.remove_empty_engines()
        s = self.value()
        # Ids generated from the name for engines never saved; kept stable afterwards.
        saved = {e.id for e in self.svc.settings.engines}
        taken = [e.id for e in s.engines if e.id in saved]
        for e in s.engines:
            if e.id not in saved and e.name:
                e.id = settings_mod.make_engine_id(e.name, taken)
            taken.append(e.id)
        if self._validate_for(s):
            return
        try:
            self.svc.apply_settings(s)
        except (settings_mod.SettingsError, OSError) as e:
            self.svc.error.emit(str(e))
            return
        self.window_.set_language(s.language) if s.language != self.window_.language() else None
        self.svc.notice.emit(tr("settings.applied", path=self.svc.settings_path))

    def _validate_for(self, s: Settings) -> list[str]:
        problems = settings_mod.validate(s)
        if problems:
            self.svc.error.emit("\n".join(problems))
        return problems

    def discard(self) -> None:
        self.svc.discard_draft()
        self.load(self.svc.draft())

    def export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("settings.export"), "marlim3-settings.json", "JSON (*.json)")
        if not path:
            return
        protected = [c.doc.path for c in _open_docs() if c.doc is not None]
        try:
            self.svc.export_settings(self.value(), Path(path), protected)
        except (settings_mod.SettingsError, OSError) as e:
            self.svc.error.emit(str(e))
            return
        self.svc.notice.emit(tr("settings.exported", path=path))

    def import_(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("settings.import"), str(Path.home()), "JSON (*.json)")
        if not path:
            return  # cancelling keeps the current state
        try:
            s = self.svc.import_settings(Path(path))
        except (settings_mod.SettingsError, OSError) as e:
            QMessageBox.warning(self, tr("settings.import"), tr("settings.importFailed", error=e))
            return
        self.load(s)
        self.svc.notice.emit(tr("settings.imported", path=path))

    def show_section(self, name: str) -> None:
        self.sections.setCurrentRow(SECTIONS.index(name))

    def current_section(self) -> str:
        return SECTIONS[self.sections.currentRow()]

    def _label_sections(self) -> None:
        for i, name in enumerate(SECTIONS):
            self.sections.item(i).setText(tr("prefs.section." + name))

    def retranslate(self) -> None:
        self.title.setText(tr("settings.title"))
        self._label_sections()
        self.assoc_btn.setText(tr("menu.associate"))
        for label, key in ((self.assoc_note, "settings.associate.note"),
                           (self.parallelism_note, "settings.parallelism.note"),
                           (self.python_note, "settings.python.note"), (self.mr2_note, "settings.mr2.note")):
            label.setText(tr(key))
        self.parallelism.setToolTip(tr("settings.parallelism.note"))
        self.scan_btn.setText(tr("settings.engines.scan"))
        self.font_size_label.setText(tr("settings.fontSize"))
        self._fill_font_sizes()
        self.theme_label.setText(tr("settings.theme"))
        self.density_label.setText(tr("settings.density"))
        self._fill_appearance()
        self.confirm_replace.setText(tr("settings.confirmReplace"))
        self.confirm_replace_note.setText(tr("settings.confirmReplace.note"))


class PreferencesDialog(QDialog):
    """Preferências (Ctrl+,): the settings form in a window of its own."""

    def __init__(self, docs, window, parent: QWidget | None = None):
        super().__init__(parent or window)
        self.setObjectName("preferences")
        self.page = SettingsPage(docs, window, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(self.page, 1)
        self.close_btn = QPushButton(tr("prefs.close"))
        self.close_btn.clicked.connect(self.close)
        self.page.layout().itemAt(self.page.layout().count() - 1).layout().addWidget(self.close_btn)
        self.resize(860, 560)
        self.retranslate()

    def done(self, result: int) -> None:  # Fechar, Esc and the window's close button
        self.page.remove_empty_engines()
        super().done(result)

    def closeEvent(self, e) -> None:  # noqa: N802 - Qt API
        self.page.remove_empty_engines()
        super().closeEvent(e)

    def open_section(self, name: str | None = None) -> None:
        if name:
            self.page.show_section(name)
        self.show()
        self.raise_()
        self.activateWindow()

    def retranslate(self) -> None:
        self.setWindowTitle(tr("prefs.title"))
        self.close_btn.setText(tr("prefs.close"))
        self.page.retranslate()


def _open_docs():
    from .launcher import OPEN_CONTROLLERS

    return list(OPEN_CONTROLLERS)
