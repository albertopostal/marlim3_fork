"""Gerador de casos (spec §10).

The grid holds only values (one column per key); a column inspector holds its
path, relation, key/value matching and sequence filler. The preview and the
generation share ``study.plan``. The base is a copy of the current revision,
unsaved edits included; it is never modified or run.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from PySide6.QtCore import QEvent, QSortFilterProxyModel, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QRadioButton,
    QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from .live import Retranslatable
from ..core import jsonpointer as jp
from ..core import study as st
from ..core.i18n import tr
from ..core.presentation import format_cell
from . import icons, tasks
from .components.icon_label import IconLabel
from .overview.table_view import tsv_escape, tsv_parse
from ..app.services import services
from .table_tools import TableTools
from .widgets import context_menu

MAX_SUGGESTIONS = 20000


def _pointers(value, limit: int = MAX_SUGGESTIONS) -> list[str]:
    out: list[str] = []

    def visit(node, ptr: str) -> None:
        if len(out) >= limit:
            return
        if ptr:
            out.append(ptr)
        if isinstance(node, dict):
            for k, v in node.items():
                visit(v, jp.child(ptr, k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                visit(v, jp.child(ptr, i))

    visit(value, "")
    return out


class PathField(QWidget):
    """Caminho: a line edit with a filtered list of the base model's paths drawn right below it.

    The list lives inside the panel (no popup window), so filtering does not
    depend on focus or on how the platform shows popups. Typing filters by
    every word (contains, any case); a click, Enter or Tab on an item picks it.
    """

    committed = Signal()

    def __init__(self, model: QStringListModel, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(2)
        self.edit = QLineEdit()
        self.edit.setClearButtonEnabled(True)
        self.edit.setMinimumWidth(320)
        self.toggle = QToolButton()
        self.toggle.setIcon(icons.icon("menu", "muted", active="text"))
        self.toggle.setToolTip(tr("gen.path.all"))
        self.toggle.setAccessibleName(tr("gen.path.all"))
        self.toggle.setFocusPolicy(Qt.NoFocus)
        self.toggle.clicked.connect(self._toggle_all)
        row.addWidget(self.edit, 1)
        row.addWidget(self.toggle)
        lay.addLayout(row)
        self.proxy = _WordsFilter(self)
        self.proxy.setSourceModel(model)
        self.list = QListView()
        self.list.setModel(self.proxy)
        self.list.setFocusPolicy(Qt.NoFocus)  # clicking the list keeps the focus (and the text) in the edit
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.setMaximumHeight(180)
        self.list.setUniformItemSizes(True)
        self.list.clicked.connect(self._pick)
        self.list.hide()
        lay.addWidget(self.list)
        self.edit.textEdited.connect(self._typed)  # only the user's typing, not setText
        self.edit.returnPressed.connect(self._enter)
        self.edit.editingFinished.connect(self._finished)
        self.edit.installEventFilter(self)

    # combo-like API used by the page
    def lineEdit(self) -> QLineEdit:  # noqa: N802 - mirrors QComboBox
        return self.edit

    def currentText(self) -> str:  # noqa: N802
        return self.edit.text()

    def setEditText(self, text: str) -> None:  # noqa: N802
        self.edit.setText(text)
        self.list.hide()

    def matches(self) -> list[str]:
        return [self.proxy.index(r, 0).data() for r in range(self.proxy.rowCount())]

    def _typed(self, text: str) -> None:
        self.proxy.set_words(text)
        self._show_list()

    def _show_list(self) -> None:
        has = self.proxy.rowCount() > 0
        self.list.setVisible(has)
        if has:
            self.list.setCurrentIndex(self.proxy.index(0, 0))

    def _toggle_all(self) -> None:
        if self.list.isVisible():
            self.list.hide()
            return
        self.proxy.set_words("")
        self._show_list()
        self.edit.setFocus()

    def _pick(self, index) -> None:
        if index.isValid():
            self.edit.setText(index.data())
            self.list.hide()
            self.committed.emit()

    def _enter(self) -> None:
        if self.list.isVisible() and self.list.currentIndex().isValid():
            self._pick(self.list.currentIndex())
        else:
            self.committed.emit()

    def _finished(self) -> None:
        if not self.edit.hasFocus():  # focus left for good (not Enter): keep what was typed
            self.list.hide()
            self.committed.emit()

    def eventFilter(self, obj, e) -> bool:  # noqa: N802 - Qt API
        if obj is self.edit and e.type() == QEvent.KeyPress and self.list.isVisible():
            key = e.key()
            if key in (Qt.Key_Down, Qt.Key_Up, Qt.Key_PageDown, Qt.Key_PageUp):
                step = {Qt.Key_Down: 1, Qt.Key_Up: -1, Qt.Key_PageDown: 8, Qt.Key_PageUp: -8}[key]
                row = max(0, min(self.proxy.rowCount() - 1, self.list.currentIndex().row() + step))
                self.list.setCurrentIndex(self.proxy.index(row, 0))
                return True
            if key == Qt.Key_Escape:
                self.list.hide()
                return True
            if key == Qt.Key_Tab and self.list.currentIndex().isValid():
                self._pick(self.list.currentIndex())
                return True
        return super().eventFilter(obj, e)


class _WordsFilter(QSortFilterProxyModel):
    """Keeps the rows that contain every typed word (any case)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.words: list[str] = []

    def set_words(self, text: str) -> None:
        self.words = text.casefold().split()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent) -> bool:  # noqa: N802 - Qt API
        text = (self.sourceModel().index(row, 0, parent).data() or "").casefold()
        return all(w in text for w in self.words)


class _Grid(QTableWidget):
    def __init__(self, page: GeneratorPage):
        super().__init__()
        self.page = page

    def keyPressEvent(self, e) -> None:
        if e.matches(QKeySequence.Copy):
            self.page.copy_cells()
            return
        if e.matches(QKeySequence.Paste):
            self.page.paste_cells()
            return
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self.state() == QAbstractItemView.EditingState:
            for it in self.selectedItems():
                it.setText("")
            return
        super().keyPressEvent(e)


class GeneratorPage(Retranslatable, QWidget):
    def __init__(self, docs, window, parent: QWidget | None = None):
        super().__init__(parent)
        self.docs = docs
        self.window_ = window
        self.svc = services()
        self.columns: list[dict] = []
        self.page_index = 0
        self._loading = False
        self._last_cols = 1

        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 8, 4, 4)
        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.base_label = QLabel(objectName="muted")
        self.base_label.setWordWrap(True)
        form.addRow(tr("gen.base"), self.base_label)
        self.directory = QLineEdit()
        form.addRow(tr("gen.directory"), self.directory)
        self.template = QLineEdit()
        form.addRow(tr("gen.template"), self.template)
        self.syntax = QLabel(st.NAME_SYNTAX, objectName="muted")  # shown exactly as specified
        self.syntax.setWordWrap(True)
        form.addRow("", self.syntax)
        mode_row = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        for key in st.MODES:
            rb = QRadioButton(tr("gen.mode." + key))
            self.mode_group.addButton(rb)
            self.mode_buttons[key] = rb
            mode_row.addWidget(rb)
        self.mode_buttons["combination"].setChecked(True)
        mode_row.addStretch(1)
        form.addRow(tr("gen.mode"), mode_row)
        size_row = QHBoxLayout()
        self.n_cols = QSpinBox(minimum=1, maximum=64, value=1)
        self.n_rows = QSpinBox(minimum=1, maximum=st.SEQUENCE_LIMIT, value=5)
        size_row.addWidget(QLabel(tr("gen.keys")))
        size_row.addWidget(self.n_cols)
        size_row.addSpacing(16)
        size_row.addWidget(QLabel(tr("gen.rows")))
        size_row.addWidget(self.n_rows)
        size_row.addStretch(1)
        form.addRow("", size_row)
        ll.addLayout(form)

        self.grid = _Grid(self)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.horizontalHeader().setDefaultSectionSize(170)
        self.grid.verticalHeader().setDefaultSectionSize(24)
        self.grid.currentCellChanged.connect(lambda r, c, *_: self._select_column(c))
        self.grid.itemChanged.connect(lambda _i: self._schedule())
        context_menu(self.grid, self.build_grid_menu)
        # Column items (sequence, duplicate, remove) first, then show/hide, fit and wrap; copy/paste stay the grid's.
        self.grid_tools = TableTools(self.grid, "generator", copy=False, header_menu=self.build_header_menu)
        ll.addWidget(self.grid, 3)

        ll.addWidget(self._inspector(), 2)

        buttons = QHBoxLayout()
        self.generate_btn = QPushButton(icons.icon("run", "accent_text"), tr("gen.generate"))
        self.generate_btn.setProperty("role", "primary")
        self.generate_btn.clicked.connect(self.generate)
        self.save_btn = QPushButton(tr("gen.saveConfig"))
        self.save_btn.clicked.connect(self.save_config)
        self.open_btn = QPushButton(tr("gen.openConfig"))
        self.open_btn.clicked.connect(self.open_config)
        self.cancel_btn = QPushButton(tr("common.cancel"))
        self.cancel_btn.clicked.connect(lambda: self.svc.cancel_tool("study"))
        self.cancel_btn.hide()
        self.progress = QLabel(objectName="muted")
        for b in (self.generate_btn, self.save_btn, self.open_btn, self.cancel_btn):
            buttons.addWidget(b)
        buttons.addWidget(self.progress, 1)
        ll.addLayout(buttons)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.total_label = IconLabel(wrap=True)
        rl.addWidget(self.total_label)
        self.preview = QListWidget()  # independent scroll
        context_menu(self.preview, self.build_preview_menu)
        self.preview.setWordWrap(True)
        self.preview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rl.addWidget(self.preview, 1)
        nav = QHBoxLayout()
        self.prev_btn = QPushButton(icons.icon("collapse-left"), tr("table.prev"))
        self.next_btn = QPushButton(icons.icon("collapse-right"), tr("table.next"))
        self.next_btn.setLayoutDirection(Qt.RightToLeft)  # the arrow after the word
        self.prev_btn.clicked.connect(lambda: self._page(-1))
        self.next_btn.clicked.connect(lambda: self._page(1))
        self.page_label = QLabel(objectName="muted")
        nav.addWidget(self.page_label, 1)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.next_btn)
        rl.addLayout(nav)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)

        self._timer = QTimer(self, singleShot=True, interval=300)
        self._timer.timeout.connect(self.update_preview)
        self.n_cols.valueChanged.connect(self._resize)
        self.n_rows.valueChanged.connect(self._resize)
        self.mode_group.buttonToggled.connect(lambda *_: self._mode_changed())
        for w in (self.directory, self.template):
            w.textChanged.connect(self._schedule)
        self.svc.toolStateChanged.connect(self._tool_state)
        docs.pathChanged.connect(self._base_changed)
        docs.changed.connect(self._schedule)
        self._resize()
        self._base_changed()

    # ---------------------------------------------------------------- inspector

    def _inspector(self) -> QWidget:
        self.insp = QGroupBox()
        f = QVBoxLayout(self.insp)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("gen.path")))
        self._suggest = QStringListModel(self)
        self.path = PathField(self._suggest)  # the arrow button lists every path; typing filters them in place
        self.path.committed.connect(self._path_edited)
        row.addWidget(self.path, 1)
        row.setAlignment(Qt.AlignTop)
        f.addLayout(row)
        rel = QHBoxLayout()
        self.rel_group = QButtonGroup(self)
        self.rel_grouped = QRadioButton(tr("gen.rel.grouped"))
        self.rel_combine = QRadioButton(tr("gen.rel.combination"))
        self.rel_combine.setChecked(True)
        for rb in (self.rel_grouped, self.rel_combine):
            self.rel_group.addButton(rb)
            rel.addWidget(rb)
        rel.addStretch(1)
        self.rel_box = QWidget()
        self.rel_box.setLayout(rel)
        f.addWidget(self.rel_box)
        self.rel_group.buttonToggled.connect(lambda *_: self._relation_changed())

        self.match_cb = QCheckBox(tr("gen.match"))
        self.match_cb.toggled.connect(self._match_toggled)
        f.addWidget(self.match_cb)
        self.match_box = QWidget()
        mb = QVBoxLayout(self.match_box)
        mb.setContentsMargins(16, 0, 0, 0)
        mrow = QHBoxLayout()
        self.match_key = QLineEdit(placeholderText=tr("gen.match.key"))
        self.match_value = QLineEdit(placeholderText=tr("gen.match.value"))
        self.match_btn = QPushButton(tr("gen.match.search"))
        self.match_btn.clicked.connect(self._search)
        self.match_key.returnPressed.connect(self._search)
        self.match_value.returnPressed.connect(self._search)
        mrow.addWidget(self.match_key, 1)
        mrow.addWidget(self.match_value, 1)
        mrow.addWidget(self.match_btn)
        mb.addLayout(mrow)
        self.match_list = QListWidget()
        self.match_list.setMaximumHeight(120)
        self.match_list.itemChanged.connect(self._match_item_changed)
        mb.addWidget(self.match_list)
        mrow2 = QHBoxLayout()
        self.match_all = QPushButton(tr("gen.match.all"))
        self.match_all.clicked.connect(self._select_all)
        self.match_count = QLabel(objectName="muted")
        mrow2.addWidget(self.match_all)
        mrow2.addWidget(self.match_count, 1)
        mb.addLayout(mrow2)
        f.addWidget(self.match_box)
        self.match_box.hide()

        self.seq_toggle = QToolButton(text=tr("gen.seq"))
        self.seq_toggle.setCheckable(True)
        self.seq_toggle.setIcon(icons.icon("collapsed", "muted", active="text"))
        self.seq_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.seq_toggle.toggled.connect(self._seq_toggled)
        f.addWidget(self.seq_toggle)
        self.seq_box = QWidget()
        sb = QHBoxLayout(self.seq_box)
        sb.setContentsMargins(16, 0, 0, 0)
        self.seq = {}
        for key in ("start", "end", "count", "step"):
            e = QLineEdit()
            e.setPlaceholderText(tr("gen.seq." + key))
            e.setMaximumWidth(120)
            self.seq[key] = e
            sb.addWidget(e)
        self.seq_btn = QPushButton(tr("gen.seq.fill"))
        self.seq_btn.clicked.connect(self._fill_sequence)
        sb.addWidget(self.seq_btn)
        sb.addStretch(1)
        f.addWidget(self.seq_box)
        self.seq_box.hide()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.insp)
        return scroll

    # ---------------------------------------------------------------- base / grid

    def _base(self):
        doc = self.docs.doc
        return doc.value if doc is not None and doc.visual_ok and isinstance(doc.value, dict) else None

    def _base_changed(self) -> None:
        doc = self.docs.doc
        base = self._base()
        if doc is None:
            self.base_label.setText(tr("gen.noBase"))
        else:
            self.base_label.setText(tr("gen.baseText", path=doc.path or "—"))
            if doc.path is not None:
                self.directory.setPlaceholderText(st.default_directory(doc.path.name))
        self._suggest.setStringList(_pointers(base) if base is not None else [])
        if self.columns:  # a new list resets the combo's text: give the current column its path back
            self._loading = True
            try:
                self.path.setEditText(self.columns[self._current()]["path"])
            finally:
                self._loading = False
        self._schedule()

    def _new_column(self) -> dict:
        return {"path": "", "relation": "combination", "match": False, "key": "", "value": "",
                "found": [], "selected": set()}

    def _resize(self) -> None:
        if self._loading:
            return
        cols, rows = self.n_cols.value(), self.n_rows.value()
        while len(self.columns) < cols:
            self.columns.append(self._new_column())
        del self.columns[cols:]
        self.grid.blockSignals(True)
        self.grid.setColumnCount(cols)
        self.grid.setRowCount(rows)
        self.grid.blockSignals(False)
        self._headers()
        added = cols > self._last_cols
        self._last_cols = cols
        if added:  # the new key is the one the user is about to fill in
            self.grid.setCurrentCell(max(0, self.grid.currentRow()), cols - 1)
        elif self.grid.currentColumn() < 0:
            self.grid.setCurrentCell(0, 0)
        self._select_column(max(0, self.grid.currentColumn()))
        self._schedule()

    def _headers(self) -> None:
        labels = []
        for i, c in enumerate(self.columns):
            name = st.key_name([c["path"]]) if c["path"] else "—"
            tag = "≈" if c["match"] else ""
            grouped = bool(i and self._mode() == "mixed" and c["relation"] == "grouped")
            labels.append((f"{i + 1}. {tag}{name}", grouped))
        self.grid.setHorizontalHeaderLabels([text for text, _g in labels])
        for i, (_text, grouped) in enumerate(labels):  # varies together with the column before it
            item = self.grid.horizontalHeaderItem(i)
            item.setIcon(icons.icon("link", "accent") if grouped else QIcon())
            item.setToolTip(tr("gen.rel.grouped") if grouped else "")

    def _mode(self) -> str:
        return next(k for k, b in self.mode_buttons.items() if b.isChecked())

    def _mode_changed(self) -> None:
        self._select_column(max(0, self.grid.currentColumn()))
        self._headers()
        self._schedule()

    def cells(self, col: int) -> list[str]:
        out = []
        for r in range(self.grid.rowCount()):
            it = self.grid.item(r, col)
            out.append(it.text() if it else "")
        return out

    def set_cell(self, r: int, c: int, text: str) -> None:
        it = self.grid.item(r, c)
        if it is None:
            self.grid.setItem(r, c, QTableWidgetItem(text))
        else:
            it.setText(text)

    # ---------------------------------------------------------------- column inspector

    def _current(self) -> int:
        return max(0, min(self.grid.currentColumn(), len(self.columns) - 1))

    def _select_column(self, col: int) -> None:
        if not self.columns or col < 0:
            return
        c = self.columns[min(col, len(self.columns) - 1)]
        self._loading = True
        try:
            self.insp.setTitle(tr("gen.column", n=col + 1))
            self.path.setEditText(c["path"])
            self.rel_box.setVisible(self._mode() == "mixed" and col > 0)
            (self.rel_grouped if c["relation"] == "grouped" else self.rel_combine).setChecked(True)
            self.match_cb.setChecked(c["match"])
            self.match_box.setVisible(c["match"])
            self.match_key.setText(c["key"])
            self.match_value.setText(c["value"])
            self._render_matches(c)
        finally:
            self._loading = False

    def _path_edited(self) -> None:
        if self._loading:
            return
        col = self._current()
        c = self.columns[col]
        raw = self.path.currentText().strip()
        p = st.normalize_path(raw)
        if p is None:
            self.svc.error.emit(tr("gen.err.path", path=raw))
            return
        if p == c["path"]:
            return
        c["path"] = p
        base = self._base()
        ok, value = st.lookup(base, p) if base is not None and p else (False, None)
        if ok and not self.cells(col)[0].strip():
            self.set_cell(0, col, format_cell(value))  # the first value is the base value
        self._headers()
        self._schedule()

    def _relation_changed(self) -> None:
        if self._loading:
            return
        self.columns[self._current()]["relation"] = "grouped" if self.rel_grouped.isChecked() else "combination"
        self._headers()
        self._schedule()

    def _match_toggled(self, on: bool) -> None:
        self.match_box.setVisible(on)
        if self._loading:
            return
        self.columns[self._current()]["match"] = on
        self._headers()
        self._schedule()

    def _search(self) -> None:
        c = self.columns[self._current()]
        c["key"], c["value"] = self.match_key.text(), self.match_value.text()
        base = self._base()
        if base is None:
            self.svc.error.emit(tr("gen.noBase"))
            return
        try:
            found = st.find_matches(base, c["key"], c["value"])  # in the base, never in generated cases
        except st.StudyError as e:
            self.match_count.setText(str(e))
            c["found"], c["selected"] = [], set()
            self._render_matches(c)
            self._schedule()
            return
        c["found"], c["selected"] = found, set(found)  # a new search selects all
        if found and not c["path"]:
            c["path"] = found[0]
            self.path.setEditText(found[0])
        if found and not self.cells(self._current())[0].strip():
            self.set_cell(0, self._current(), format_cell(json.loads(c["value"])))
        self._render_matches(c)
        self._headers()
        self._schedule()

    def _render_matches(self, c: dict) -> None:
        self.match_list.blockSignals(True)
        self.match_list.clear()
        for p in c["found"]:
            item = QListWidgetItem(jp.display(p))
            item.setData(Qt.UserRole, p)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if p in c["selected"] else Qt.Unchecked)
            self.match_list.addItem(item)
        self.match_list.blockSignals(False)
        if c["found"] or not c["match"]:
            self.match_count.setText(tr("gen.match.count", selected=len(c["selected"]), total=len(c["found"])))

    def _match_item_changed(self, item: QListWidgetItem) -> None:
        c = self.columns[self._current()]
        p = item.data(Qt.UserRole)
        (c["selected"].add if item.checkState() == Qt.Checked else c["selected"].discard)(p)
        self.match_count.setText(tr("gen.match.count", selected=len(c["selected"]), total=len(c["found"])))
        self._schedule()

    def _select_all(self) -> None:
        c = self.columns[self._current()]
        c["selected"] = set(c["found"])
        self._render_matches(c)
        self._schedule()

    # ---------------------------------------------------------------- context menus

    def build_grid_menu(self, pos) -> QMenu:
        idx = self.grid.indexAt(pos)
        if idx.isValid() and not self.grid.selectionModel().isSelected(idx):
            self.grid.setCurrentCell(idx.row(), idx.column())
        menu = QMenu(self)
        menu.addAction(tr("table.copy"), self.copy_cells)
        menu.addAction(tr("table.paste"), self.paste_cells)
        menu.addAction(tr("gen.menu.clear"), self.clear_cells)
        menu.addSeparator()
        self._column_items(menu, self._current())
        return menu

    def build_header_menu(self, pos) -> QMenu | None:
        col = self.grid.horizontalHeader().logicalIndexAt(pos)
        if col < 0:
            return None
        self.grid.setCurrentCell(max(0, self.grid.currentRow()), col)
        menu = QMenu(self)
        self._column_items(menu, col)
        return menu

    def _column_items(self, menu: QMenu, col: int) -> None:
        menu.addAction(tr("gen.menu.sequence"), self.show_sequence)
        menu.addAction(tr("gen.menu.duplicate"), lambda: self.duplicate_column(col)).setEnabled(
            len(self.columns) < self.n_cols.maximum())
        menu.addAction(tr("gen.menu.remove"), lambda: self.remove_column(col)).setEnabled(len(self.columns) > 1)

    def build_preview_menu(self, pos) -> QMenu | None:
        item = self.preview.itemAt(pos)
        if item is None:
            return None
        menu = QMenu(self)
        menu.addAction(tr("gen.menu.copyName"), lambda: QGuiApplication.clipboard().setText(
            item.text().split("\n", 1)[0].split(". ", 1)[-1]))
        menu.addAction(tr("gen.menu.copyAll"), lambda: QGuiApplication.clipboard().setText(
            "\n".join(self.preview.item(i).text() for i in range(self.preview.count()))))
        return menu

    def clear_cells(self) -> None:
        self.grid.blockSignals(True)
        for it in self.grid.selectedItems():
            it.setText("")
        self.grid.blockSignals(False)
        self._schedule()

    def show_sequence(self) -> None:
        self.seq_toggle.setChecked(True)
        self.seq["start"].setFocus()

    def _column_values(self) -> list[list[str]]:
        return [self.cells(c) for c in range(self.grid.columnCount())]

    def duplicate_column(self, col: int) -> None:
        if not 0 <= col < len(self.columns) or len(self.columns) >= self.n_cols.maximum():
            return
        values = self._column_values()
        self.columns.insert(col + 1, copy.deepcopy(self.columns[col]))
        values.insert(col + 1, list(values[col]))
        self._set_columns(values, col + 1)

    def remove_column(self, col: int) -> None:
        if not 0 <= col < len(self.columns) or len(self.columns) <= 1:
            return
        values = self._column_values()
        del self.columns[col]
        del values[col]
        self._set_columns(values, min(col, len(self.columns) - 1))

    def _set_columns(self, values: list[list[str]], current: int) -> None:
        self._loading = True
        try:
            self.n_cols.setValue(len(self.columns))
            self._last_cols = len(self.columns)
        finally:
            self._loading = False
        self.grid.blockSignals(True)
        self.grid.setColumnCount(len(self.columns))
        for c, column in enumerate(values):
            for r, text in enumerate(column):
                self.set_cell(r, c, text)
        self.grid.blockSignals(False)
        self._headers()
        self.grid.setCurrentCell(max(0, self.grid.currentRow()), current)
        self._select_column(current)
        self._schedule()

    def _seq_toggled(self, on: bool) -> None:
        self.seq_box.setVisible(on)
        self.seq_toggle.setIcon(icons.icon("expand" if on else "collapsed", "muted", active="text"))
        self.seq_toggle.setText(tr("gen.seq"))

    def _fill_sequence(self) -> None:
        try:
            values, field, computed = st.solve_sequence(*(self.seq[k].text() for k in ("start", "end", "count",
                                                                                       "step")))
        except st.StudyError as e:
            self.svc.error.emit(str(e))
            return
        self.seq[field].setText(format_cell(st.as_number(computed)))  # 2, not 2.0
        col = self._current()
        if len(values) > self.grid.rowCount():
            self.n_rows.setValue(len(values))
        self.grid.blockSignals(True)
        for r in range(self.grid.rowCount()):  # only this column changes
            self.set_cell(r, col, format_cell(values[r]) if r < len(values) else "")
        self.grid.blockSignals(False)
        self._schedule()

    # ---------------------------------------------------------------- clipboard

    def copy_cells(self) -> None:
        ranges = self.grid.selectedRanges()
        if not ranges:
            return
        r = ranges[0]
        lines = []
        for row in range(r.topRow(), r.bottomRow() + 1):
            lines.append("\t".join(tsv_escape(self.grid.item(row, c).text() if self.grid.item(row, c) else "")
                                   for c in range(r.leftColumn(), r.rightColumn() + 1)))
        QGuiApplication.clipboard().setText("\r\n".join(lines))

    def paste_cells(self) -> None:
        text = QGuiApplication.clipboard().text()
        block = tsv_parse(text.rstrip("\r\n")) if text else []
        if not block:
            return
        r0, c0 = max(0, self.grid.currentRow()), max(0, self.grid.currentColumn())
        ncols = max(len(r) for r in block)
        if c0 + ncols > self.grid.columnCount():
            self.svc.error.emit(tr("gen.err.pasteCols"))  # rows may grow, columns never
            return
        if r0 + len(block) > self.grid.rowCount():
            self.n_rows.setValue(r0 + len(block))
        if len(block) * ncols > 1 and QMessageBox.question(
                self, tr("table.paste"), tr("table.pasteConfirm", rows=len(block), cols=ncols)) != QMessageBox.Yes:
            return
        self.grid.blockSignals(True)
        for dr, row in enumerate(block):
            for dc, value in enumerate(row):
                self.set_cell(r0 + dr, c0 + dc, value)
        self.grid.blockSignals(False)
        self._schedule()

    # ---------------------------------------------------------------- configuration

    def build_config(self) -> st.StudyConfig:
        base = self._base()
        if base is None:
            raise st.StudyError(tr("gen.noBase"))
        schema = self.docs.schema
        cols = []
        for i, c in enumerate(self.columns):
            path = c["path"]
            match = None
            targets = None
            if c["match"]:
                try:
                    match = st.Match(c["key"].strip(), json.loads(c["value"]))
                except ValueError:
                    raise st.StudyError(tr("gen.err.matchValue", n=i + 1)) from None
                targets = [p for p in c["found"] if p in c["selected"]]
                if not targets:
                    raise st.StudyError(tr("gen.err.noTargets", n=i + 1))
                path = path or targets[0]
            ok, previous = st.lookup(base, targets[0] if targets else path) if (targets or path) else (False, None)
            sub = schema.subschema(path) if schema and path else None
            try:
                values = st.column_values(self.cells(i), previous if ok else ..., sub)
            except st.StudyError as e:
                raise st.StudyError(tr("gen.column", n=i + 1) + f": {e}") from None
            cols.append(st.StudyColumn(path, values, c["relation"] if i else "combination", match, targets))
        return st.StudyConfig(self.directory.text().strip(), self._mode(), self.template.text(), cols)

    def load_config(self, cfg: st.StudyConfig) -> None:
        self._loading = True
        try:
            self.directory.setText(cfg.directory)
            self.template.setText(cfg.nameTemplate)
            self.mode_buttons[cfg.mode].setChecked(True)
            self.n_cols.setValue(max(1, len(cfg.columns)))
            self.n_rows.setValue(max([len(c.values) for c in cfg.columns] + [1]))
            self._last_cols = self.n_cols.value()
        finally:
            self._loading = False
        self.columns = []
        for c in cfg.columns:
            col = self._new_column()
            col.update(path=c.path, relation=c.relation)
            if c.match is not None:
                col.update(match=True, key=c.match.key, value=json.dumps(c.match.value, ensure_ascii=False),
                           found=list(c.targets or []), selected=set(c.targets or []))
            self.columns.append(col)
        self._resize()
        self.grid.blockSignals(True)
        self.grid.clearContents()
        for ci, c in enumerate(cfg.columns):
            for r, v in enumerate(c.values):
                self.set_cell(r, ci, format_cell(v))
        self.grid.blockSignals(False)
        self._select_column(0)
        self._schedule()

    def save_config(self) -> None:
        doc = self.docs.doc
        if doc is None or doc.path is None:
            self.svc.error.emit(tr("gen.noBasePath"))
            return
        try:
            path = st.save_config(self.build_config(), doc.path)
        except (st.StudyError, OSError) as e:
            self.svc.error.emit(str(e))
            return
        self.svc.notice.emit(tr("gen.saved", path=path))

    def open_config(self) -> None:
        doc = self.docs.doc
        start = str(doc.path.parent) if doc and doc.path else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, tr("gen.openConfig"), start, "JSON (*.json)")
        if not path:
            return
        try:
            self.load_config(st.load_config(Path(path)))
        except st.StudyError as e:
            self.svc.error.emit(str(e))

    # ---------------------------------------------------------------- preview

    def _schedule(self) -> None:
        if not self._loading:
            self._timer.start()

    def update_preview(self) -> None:
        self.preview.clear()
        base = self._base()
        doc = self.docs.doc
        if base is None:
            self.total_label.setText(tr("gen.noBase"))
            self._nav(0)
            return
        try:
            cfg = self.build_config()
            plan = st.plan(cfg, base, doc.path.name if doc and doc.path else "base.mr3")
            pages = max(1, -(-plan.total // st.PREVIEW_PAGE))
            self.page_index = min(self.page_index, pages - 1)
            cases = plan.page(self.page_index * st.PREVIEW_PAGE)
        except st.StudyError as e:
            self.total_label.set_message("error", str(e))
            self._nav(0)
            return
        self.total_label.setText(tr("gen.total", total=f"{plan.total:,}".replace(",", ".")))
        for case in cases:
            summary = "; ".join(f"{plan.keys[i] or '?'}={format_cell(v)}" for i, v in enumerate(case.values))
            item = QListWidgetItem(f"{case.ordinal + 1}. {case.name}\n    {summary}")
            item.setToolTip(summary)
            self.preview.addItem(item)
        self._nav(plan.total)

    def _nav(self, total: int) -> None:
        pages = max(1, -(-total // st.PREVIEW_PAGE)) if total else 0
        self.page_label.setText(tr("table.page", page=self.page_index + 1, pages=pages) if pages > 1 else "")
        self.prev_btn.setEnabled(self.page_index > 0)
        self.next_btn.setEnabled(self.page_index < pages - 1)

    def _page(self, delta: int) -> None:
        self.page_index = max(0, self.page_index + delta)
        self.update_preview()

    # ---------------------------------------------------------------- generation

    def _tool_state(self) -> None:
        busy = self.svc.tool_busy("study")
        self.generate_btn.setEnabled(not busy)
        self.cancel_btn.setVisible(busy)
        for w in (self.grid, self.insp, self.save_btn, self.open_btn):
            w.setEnabled(not busy)

    def generate(self) -> None:
        """No generic confirmation before generating (spec §10.5)."""
        self.docs.flush()
        doc = self.docs.doc
        if doc is None or doc.path is None or not doc.visual_ok:
            self.svc.error.emit(tr("gen.noBasePath"))
            return
        try:
            cfg = self.build_config()
            st.plan(cfg, doc.value, doc.path.name)
        except st.StudyError as e:
            self.svc.error.emit(str(e))
            return
        try:
            cancel = self.svc.begin_tool("study")
        except RuntimeError as e:
            self.svc.error.emit(str(e))
            return
        base, text, path, schema = copy.deepcopy(doc.value), doc.text, doc.path, self.docs.schema

        def progress(i: int, n: int, name: str) -> None:
            tasks.call_soon(lambda: self.progress.setText(tr("gen.progress", i=i, n=n, name=name)))

        def done(res: st.GenerationResult) -> None:
            self.svc.end_tool("study")
            if res.files:
                self.svc.add_to_batch([res.destination / f for f in res.files])
            msg = tr("gen.result." + res.state, count=len(res.files), path=res.destination, error=res.error or "")
            self.progress.setText(msg)
            (self.svc.error if res.state == "failed" else self.svc.notice).emit(msg)

        def failed(e: BaseException) -> None:
            self.svc.end_tool("study")
            self.progress.setText(str(e))
            self.svc.error.emit(str(e))

        tasks.run(lambda: st.generate(cfg, base, text, path, schema, cancel, progress), done, failed)

    def retranslate(self) -> None:
        self._base_changed()
        self._headers()
