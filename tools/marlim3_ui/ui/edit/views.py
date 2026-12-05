"""Edição › Resumo, Seções transversais and Problemas (spec §5.4)."""

from __future__ import annotations

import html
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHeaderView, QLabel, QMenu,
    QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..live import Retranslatable
from ...core import geometry
from ...core import jsonpointer as jp
from ...core import summary as summary_mod
from ...core.i18n import tr
from ...core.schema import detect_language
from ...core.thermal import active_materials, format_sig3, section_thermal
from ..design import charts as chart_design
from ..theme import tokens
from .. import icons
from ..components.icon_label import IconLabel
from ..table_tools import TableTools
from ..widgets import LazyRefresh, context_menu


def _usable(controller) -> dict | None:
    if not controller.has_document or not controller.doc.visual_ok:
        return None
    value = controller.value
    return value if isinstance(value, dict) and detect_language(value) == "pt" else None


# ---------------------------------------------------------------- Resumo


class SummaryView(LazyRefresh, QScrollArea):
    """System, regime, fluid, service line, lengths and cells with links to extreme ducts."""

    def __init__(self, controller, open_table, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.open_table = open_table
        self.setWidgetResizable(True)
        self.label = QLabel()
        self.label.setTextFormat(Qt.RichText)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.label.setContentsMargins(16, 12, 16, 12)
        self.label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.label.linkActivated.connect(lambda ptr: self.open_table(ptr))
        self.setWidget(self.label)
        controller.changed.connect(self.request_refresh)
        self.request_refresh()

    def refresh(self) -> None:
        value = _usable(self.controller)
        if value is None:
            self.label.setText(f"<p>{html.escape(tr('table.invalidDoc') if self.controller.has_document else '')}</p>")
            return
        s = summary_mod.summarize(value)
        t = tokens()

        def link(ptr: str | None, text: str) -> str:
            if not ptr:
                return html.escape(text)
            return f"<a href='{html.escape(ptr)}' style='color:{t.accent}'>{html.escape(text)}</a>"

        rows = [
            (tr("summary.system"), html.escape(s.system)),
            (tr("summary.regime"), tr("summary.transient") if s.transient else tr("summary.permanent")),
            (tr("summary.fluid"), tr(s.fluid_key)),
            (tr("summary.service"), tr("summary.enabled") if s.service_enabled else tr("summary.disabled")),
        ]
        body = "".join(f"<tr><td style='padding:3px 18px 3px 0;color:{t.muted}'>{k}</td><td>{v}</td></tr>"
                       for k, v in rows)
        lines_html = ""
        for ln in s.lines:
            name = tr("xy.production") if ln.line == geometry.PRODUCTION else tr("xy.service")
            cells = [
                (tr("summary.length"), f"{summary_mod.format_length(ln.total_length)} m"),
                (tr("summary.cells"), f"{ln.cell_count:,}".replace(",", ".")),
                (tr("summary.minCell"), link(ln.min_pointer, f"{summary_mod.format_length(ln.min_cell)} m")),
                (tr("summary.maxCell"), link(ln.max_pointer, f"{summary_mod.format_length(ln.max_cell)} m")),
            ]
            lines_html += f"<h3 style='margin-top:14px'>{html.escape(name)}</h3><table>" + "".join(
                f"<tr><td style='padding:3px 18px 3px 0;color:{t.muted}'>{k}</td><td>{v}</td></tr>"
                for k, v in cells) + "</table>"
        self.label.setText(f"<table>{body}</table>{lines_html}")


# ---------------------------------------------------------------- Seções transversais


class SectionDrawing(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.radii: list[float] = []  # inner radius first, then each layer's outer radius
        self.inner: float | None = None
        self.label = ""
        self.setMinimumSize(220, 220)
        context_menu(self, self.build_context_menu)

    def build_context_menu(self, _pos) -> QMenu:
        menu = QMenu(self)
        menu.addAction(tr("plot.copyImage"), lambda: QGuiApplication.clipboard().setImage(self.grab().toImage()))
        menu.addAction(tr("plot.saveImage"), self.save_image)
        return menu

    def save_image(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("plot.saveImage"), "secao.png", "PNG (*.png)")
        if path:
            self.grab().save(path if path.lower().endswith(".png") else path + ".png")

    def set_section(self, label: str, inner: float | None, radii: list[float]) -> None:
        self.label, self.inner, self.radii = label, inner, radii
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = tokens()
        p.fillRect(self.rect(), QColor(t.surface))
        if not self.radii:
            p.setPen(QColor(t.muted))
            p.drawText(self.rect(), Qt.AlignCenter, tr("sections.none"))
            return
        size = min(self.width(), self.height()) - 40
        rmax = max(self.radii)
        if rmax <= 0:
            return
        c = QPointF(self.width() / 2, self.height() / 2 + 8)
        for i, r in reversed(list(enumerate(self.radii))):
            rr = r / rmax * size / 2
            p.setPen(QPen(QColor(t.border_strong), 1))
            color = QColor(chart_design.color(i - 1, t.name)) if i else QColor(t.sunken)  # the bore, then the layers
            p.setBrush(QBrush(color))
            p.drawEllipse(c, rr, rr)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(0, 4, self.width(), 20), Qt.AlignCenter, self.label)


class SectionsView(Retranslatable, LazyRefresh, QSplitter):
    """Concentric layers + properties (id, label, ID, computed OD, roughness, layers, U, TEC).

    A click on a row draws that section; the table button at the start of the
    row (or a double click / Enter) opens the section in Tabela.
    """

    NARROW_PX = 900

    def __init__(self, controller, open_table, parent: QWidget | None = None):
        super().__init__(Qt.Horizontal, parent)
        self.controller = controller
        self.open_table = open_table
        self.drawing = SectionDrawing()
        self.table = QTableWidget(0, 9)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.currentCellChanged.connect(lambda r, *_: self._draw(r))
        self.table.cellDoubleClicked.connect(self._open)
        self.table.cellClicked.connect(lambda r, _c: self._draw(r))
        self.table.itemActivated.connect(lambda item: self._open(item.row(), item.column()))
        self.tools = TableTools(self.table, "sections", fixed=(0,))
        self.diag = IconLabel(objectName="muted", wrap=True)
        self.diag.setWordWrap(True)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.table, 1)
        rl.addWidget(self.diag)
        self.addWidget(self.drawing)
        self.addWidget(right)
        self.setStretchFactor(1, 2)
        self._data: list = []
        controller.changed.connect(self.request_refresh)
        self.request_refresh()

    def retranslate(self) -> None:
        self.refresh()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        want = Qt.Vertical if self.width() < self.NARROW_PX else Qt.Horizontal  # summary below on narrow screens
        if self.orientation() != want:
            self.setOrientation(want)

    def refresh(self) -> None:
        keys = ("sections.col.id", "sections.col.label", "sections.col.id_inner", "sections.col.od",
                "sections.col.roughness", "sections.col.layers", "sections.col.u", "sections.col.tec")
        headers = [""] + [tr(k) for k in keys]  # first column: the "open in Tabela" button
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().resizeSection(0, 36)  # the "open in Tabela" button
        value = _usable(self.controller)
        self._data = []
        self.table.setRowCount(0)
        if value is None:
            self.drawing.set_section("", None, [])
            self.diag.setText("")
            return
        sections = value.get("secaoTransversal") if isinstance(value.get("secaoTransversal"), list) else []
        materials = active_materials(value)
        diags = []
        for i, _sec in enumerate(sections):
            th = section_thermal(value, i, materials)
            self._data.append(th)
            diags += th.diagnostics
        self.table.setRowCount(len(self._data))

        def fmt(v):
            return "—" if v is None else (f"{v:.6g}" if isinstance(v, float) else str(v))

        for r, th in enumerate(self._data):
            cells = [fmt(th.id), th.label, fmt(th.inner_diameter), fmt(th.outer_diameter), fmt(th.roughness),
                     str(th.layer_count), format_sig3(th.U) if th.U is not None else "—",
                     format_sig3(th.TEC) if th.TEC is not None else "—"]
            for c, text in enumerate([""] + cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, th.pointer)
                if th.diagnostics:
                    item.setToolTip("\n".join(d.message for d in th.diagnostics))
                self.table.setItem(r, c, item)
            self.table.setCellWidget(r, 0, self._open_button(th.pointer))
        self.diag.set_message("warning", "\n".join(f"{jp.display(d.pointer)}: {d.message}" for d in diags[:20]))
        if self._data:
            self.table.selectRow(0)
            self._draw(0)

    def _draw(self, row: int) -> None:
        if not 0 <= row < len(self._data):
            self.drawing.set_section("", None, [])
            return
        th = self._data[row]
        radii = list(th.radii)  # same geometry as the U/TEC computation
        self.drawing.set_section(th.label, radii[0] if radii else None, radii)

    def _open_button(self, pointer: str) -> QToolButton:
        b = QToolButton()
        b.setObjectName("rowAction")
        b.setIcon(icons.icon("table", "text", active="accent"))
        b.setIconSize(QSize(20, 20))
        b.setAutoRaise(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tr("sections.openTable"))
        b.setAccessibleName(tr("sections.openTable"))
        b.clicked.connect(lambda: self.open_table(pointer))
        return b

    def _open(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if item is not None:
            self.open_table(item.data(Qt.UserRole))


# ---------------------------------------------------------------- Problemas


class ProblemsView(Retranslatable, QTreeWidget):
    """Syntax, schema and geometry problems; a click goes to the path in Text."""

    def __init__(self, controller, goto, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.goto = goto  # callable(pointer, offset)
        self.setColumnCount(4)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(True)
        self.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.header().setStretchLastSection(True)
        self.itemActivated.connect(self._go)
        self.itemClicked.connect(self._go)
        self.count = 0
        self.tools = TableTools(self, "problems")
        controller.changed.connect(self.refresh)
        self.refresh()

    def retranslate(self) -> None:
        self.refresh()

    def issues(self):
        doc = self.controller.doc
        if doc is None:
            return []
        schema_issues, geometry_issues = [], []
        if doc.visual_ok:
            value = doc.value
            if self.controller.schema is not None:
                schema_issues = self.controller.schema.validate(value)
            if isinstance(value, dict) and detect_language(value) == "pt":
                prod = geometry.build_line(value, geometry.PRODUCTION)
                serv = geometry.build_line(value, geometry.SERVICE)
                geometry_issues = prod.diagnostics + serv.diagnostics
        return summary_mod.problems(doc.parsed, schema_issues, geometry_issues)

    def refresh(self) -> None:
        self.setHeaderLabels([tr("problems.col.severity"), tr("problems.col.source"), tr("problems.col.path"),
                              tr("problems.col.message")])
        self.clear()
        issues = self.issues()
        self.count = len(issues)
        for issue in issues[:2000]:
            item = QTreeWidgetItem([
                tr("problems.sev." + issue.severity),
                tr("problems.src." + (issue.source or "syntax")), jp.display(issue.pointer), issue.message])
            item.setIcon(0, icons.status_icon(issue.severity))
            item.setData(0, Qt.UserRole, issue.pointer)
            item.setData(0, Qt.UserRole + 1, issue.offset)
            self.addTopLevelItem(item)
        if not issues and self.controller.doc is not None:
            item = QTreeWidgetItem(["", "", "", tr("problems.none")])
            item.setIcon(0, icons.status_icon("success"))
            item.setFlags(Qt.NoItemFlags)
            self.addTopLevelItem(item)

    def _go(self, item: QTreeWidgetItem, _col: int = 0) -> None:
        ptr = item.data(0, Qt.UserRole)
        if ptr is None:
            return
        self.goto(ptr, item.data(0, Qt.UserRole + 1))
