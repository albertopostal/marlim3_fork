"""Language and theme changes as events: every widget updates itself, no hand-written chains.

* **Language.** ``broadcast_language()`` sends Qt's own ``QEvent.LanguageChange`` to each
  top-level widget; Qt forwards it to the children, parent first. A widget that mixes in
  ``Retranslatable`` has its ``retranslate()`` called.
* **Theme.** ``broadcast_theme()`` sends ``THEME_CHANGE`` down the same tree (after
  ``theme.apply``, or when the OS scheme changed). A widget that mixes in ``Themed`` has its
  ``apply_theme()`` called.

Put the mixin first: ``class TopBar(Retranslatable, QFrame)``. A widget updates only itself
and the non-widget objects it owns (a syntax highlighter, say): its child widgets get their
own event. Calling ``retranslate()`` once in ``__init__`` is still how a widget fills its texts.
"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QWidget

THEME_CHANGE = QEvent.Type(QEvent.registerEventType())


class Retranslatable:
    """Mixin for a QWidget with ``retranslate()``: called on every language change."""

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        if event.type() == QEvent.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class Themed:
    """Mixin for a QWidget with ``apply_theme()``: called on every theme change."""

    def event(self, event: QEvent) -> bool:
        if event.type() == THEME_CHANGE:
            self.apply_theme()
            return True
        return super().event(event)

    def apply_theme(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


def _alive(obj: QObject) -> bool:
    from shiboken6 import isValid

    return isValid(obj)


def _roots() -> list[QWidget]:
    """Windows without a parent: a dialog with one hears from its parent, so it is told once."""
    return [w for w in QApplication.topLevelWidgets() if w.parentWidget() is None and _alive(w)]


def broadcast_language() -> None:
    """Tell every widget that the language changed (``Retranslatable.retranslate``)."""
    for top in _roots():
        QCoreApplication.sendEvent(top, QEvent(QEvent.LanguageChange))


def _send_theme(widget: QWidget) -> None:
    QCoreApplication.sendEvent(widget, QEvent(THEME_CHANGE))
    for child in widget.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
        if _alive(child):
            _send_theme(child)


def broadcast_theme() -> None:
    """Tell every widget that the theme changed (``Themed.apply_theme``), parents first."""
    for top in _roots():
        _send_theme(top)
