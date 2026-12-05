"""Tramo at every window width.

=============  ===============================================================================
window width   layout
=============  ===============================================================================
≥ 1600 px      three columns: XY + Ambiente │ Árvore + Edição │ (Ajuda Contextual below them)
1200–1599 px   Ajuda Contextual leaves the workbench for a drawer that slides over the right
               edge; a rail on the edge (and the ▥ menu, Ctrl+Alt+B) opens it
< 1200 px      the two columns become tabs: "Gráfico" (XY + Ambiente) and "Modelo" (workbench)
=============  ===============================================================================

The width classes apply while the workbench is in Tramo; Tabela shows it at full width, with
Ajuda Contextual back in place. The XY/workbench split is remembered per width class
(``LayoutMemory.size_key``).
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QFrame, QGraphicsDropShadowEffect, QVBoxLayout, QWidget

WIDE, MEDIUM, NARROW = "wide", "medium", "narrow"
WIDE_MIN, MEDIUM_MIN = 1600, 1200  # window widths
DRAWER_WIDTH = 420
HELP = "help"  # the pane of ``tab.work`` that moves to the drawer


def width_class(window_width: int) -> str:
    if window_width >= WIDE_MIN:
        return WIDE
    return MEDIUM if window_width >= MEDIUM_MIN else NARROW


class Drawer(QFrame):
    """A panel that slides in over the right edge of ``host`` (not part of its layout); Esc asks to close."""

    closeRequested = Signal()

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setObjectName("drawer")
        self.host = host
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(-4, 0)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.setGraphicsEffect(shadow)
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(140)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.panel: QWidget | None = None
        self.return_focus: QWidget | None = None  # where the focus goes back when the drawer closes
        self.hide()

    def set_panel(self, panel: QWidget | None) -> None:
        if self.panel is not None and self.panel.parent() is self:
            self.layout().removeWidget(self.panel)
        self.panel = panel
        if panel is not None:
            self.layout().addWidget(panel)
            panel.show()

    def _rect(self) -> tuple[int, int, int]:
        width = min(DRAWER_WIDTH, int(self.host.width() * 0.6))
        return width, self.host.height(), self.host.width() - width

    def place(self) -> None:
        width, height, x = self._rect()
        self.resize(width, height)
        if self.isVisible() and self.anim.state() != QPropertyAnimation.State.Running:
            self.move(x, 0)

    def open(self) -> None:
        width, height, x = self._rect()
        self.resize(width, height)
        if not self.isVisible():
            self.move(self.host.width(), 0)
            self.show()
            self.anim.setStartValue(QPoint(self.host.width(), 0))
            self.anim.setEndValue(QPoint(x, 0))
            self.anim.start()
            self._take_focus()
        self.raise_()

    def _take_focus(self) -> None:
        """The keyboard moves into the drawer, so Esc closes it without a click first."""
        focused = QApplication.focusWidget()
        if focused is not None and not self.isAncestorOf(focused):
            self.return_focus = focused
        target = next((w for w in self.findChildren(QWidget)
                       if w.isVisibleTo(self) and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus), None)
        if target is None:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            target = self
        target.setFocus(Qt.FocusReason.PopupFocusReason)

    def keyPressEvent(self, e) -> None:  # noqa: N802 - Qt API
        if e.key() == Qt.Key.Key_Escape:
            self.closeRequested.emit()
            return
        super().keyPressEvent(e)

    def close_(self) -> None:
        focused = QApplication.focusWidget()
        had_focus = focused is not None and self.isAncestorOf(focused)
        self.anim.stop()
        self.hide()
        if had_focus and self.return_focus is not None and self.return_focus.isVisible():
            self.return_focus.setFocus(Qt.FocusReason.PopupFocusReason)
        self.return_focus = None


class TramoLayout(QObject):
    """Applies the width class to one tab's Tramo; ``update`` runs on resize and view changes."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        ov = tab.overview
        self.drawer = Drawer(ov)
        self.mode = WIDE
        self.applying = False  # while switching class nothing is saved (sizes belong to the old class)
        ov.rail.clicked.connect(lambda: tab.set_panel_visible("inspector", True))
        ov.columns.changed.connect(self._column)
        tab.work.collapsedChanged.connect(self._toggled)
        self.drawer.closeRequested.connect(lambda: tab.set_panel_visible("inspector", False))

    def current(self) -> str:
        tab = self.tab
        if tab.current_view() != "overview":
            return WIDE  # Tabela and the other views have the width to themselves
        return width_class(tab.window().width())

    def update(self) -> None:
        mode = self.current()
        if mode != self.mode:
            self._apply(mode)
        self.drawer.place()

    def _apply(self, mode: str) -> None:
        self.applying = True
        try:
            self._switch(mode)
        finally:
            self.applying = False

    def _switch(self, mode: str) -> None:
        tab, ov = self.tab, self.tab.overview
        old, self.mode = self.mode, mode
        work = tab.work
        if mode == MEDIUM and not work.is_detached(HELP):
            self.drawer.set_panel(work.detach(HELP))  # closed at first: it covers Edição when open
        elif mode != MEDIUM and work.is_detached(HELP):
            self.drawer.close_()
            self.drawer.set_panel(None)
            work.attach(HELP)
        ov.rail.setVisible(mode == MEDIUM and not self.drawer.isVisible())
        narrow = mode == NARROW
        ov.columns.setVisible(narrow)
        if narrow:
            self._column(ov.columns.value() or "plot")
        else:
            ov.full.show()
            ov.slot.show()
        tab.memory.layout_changed(old, mode)

    def _toggled(self, key: str, collapsed: bool) -> None:
        if key != HELP or not self.tab.work.is_detached(HELP):
            return
        if collapsed:
            self.drawer.close_()
        else:
            self.drawer.open()
        self.tab.overview.rail.setVisible(collapsed)

    def _column(self, key: str) -> None:
        ov = self.tab.overview
        ov.full.setVisible(key == "plot")
        ov.slot.setVisible(key != "plot")
