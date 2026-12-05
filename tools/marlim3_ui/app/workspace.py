"""Workspace: what is open across the application (windows, recently closed tabs, open documents).

One per application (``AppContext.workspace``). The windows themselves are widgets; this
module only keeps the registry and the rules that span windows, so it holds them without
importing ``QtWidgets``.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

MAX_CLOSED = 20


class Workspace(QObject):
    windowsChanged = Signal()
    closedChanged = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.windows: list[Any] = []  # MainWindow, in the order they opened
        self.closed: list[str] = []  # paths of recently closed tabs, most recent last (Reabrir aba fechada)
        self.controllers: list[Any] = []  # every open DocumentController (each tab's document)
        self.quitting = False  # Sair closes every window; the session is saved once, before

    # ---- windows

    def add_window(self, window: Any) -> None:
        if window not in self.windows:
            self.windows.append(window)
            self.windowsChanged.emit()

    def remove_window(self, window: Any) -> None:
        if window in self.windows:
            self.windows.remove(window)
            self.windowsChanged.emit()

    # ---- recently closed tabs

    def remember_closed(self, path: str) -> None:
        if path in self.closed:
            self.closed.remove(path)
        self.closed.append(path)
        del self.closed[:-MAX_CLOSED]
        self.closedChanged.emit()

    def pop_closed(self) -> str | None:
        if not self.closed:
            return None
        path = self.closed.pop()
        self.closedChanged.emit()
        return path

    def clear(self) -> None:
        """Forget every window, closed tab and controller (tests)."""
        self.windows.clear()
        self.closed.clear()
        self.controllers.clear()
        self.quitting = False

    # ---- documents

    def add_controller(self, controller: QObject) -> None:
        self.controllers.append(controller)
        controller.destroyed.connect(lambda *_: self.controllers.remove(controller)
                                     if controller in self.controllers else None)
