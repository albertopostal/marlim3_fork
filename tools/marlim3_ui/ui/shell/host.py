"""The ``MainWindow`` its mixins see, for the type checker: at run time ``Window`` is ``object``.

The mixins (``CommandTargets`` and its parts) use the window's widgets and services; declaring them
here lets mypy check the mixins without importing ``MainWindow`` (which imports them).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PySide6.QtWidgets import QMainWindow

if TYPE_CHECKING:
    class Window(QMainWindow):
        """What the mixins use of ``MainWindow``."""

        prefs: Any
        svc: Any
        docs: Any
        workspace: Any
        documents: Any
        runs: Any
        banner: Any
        preferences: Any
        simulation: Any
        results: Any
        recent_files: Any
        current_tab: Any
        add_tab: Any
        show_page: Any
        notify: Any
        open_preferences: Any
        restore_enabled: Any
        _remember: Any
        _idle_runs: Any
        _update_toolbar: Any
        _update_status_bar: Any
else:
    Window = object
