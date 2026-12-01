"""Entry point: ``python -m marlim3_ui [model.mr3 ...]``.

Only one Marlim 3 runs per user: a later launch hands its files to the
running instance, which opens them as tabs (``--new-instance`` opts out).
"""

from __future__ import annotations

import argparse
import os
import sys


def _active_window(fallback):
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import WINDOWS

    active = QApplication.activeWindow()
    if active in WINDOWS:
        return active
    return WINDOWS[-1] if WINDOWS else fallback


def open_request(window, models: list[str], batch: list[str]) -> None:
    """Open ``models`` as tabs and add ``batch`` to the batch (start-up or a later launch)."""
    for m in models:
        window.open_path(m)
    if batch:
        from .ui.services import services

        services().add_to_batch(batch)
        window.show_batch()
    # Always brought forward: a second launch without files must show the running window.
    if window.isMinimized():
        window.showNormal()
    window.raise_()
    window.activateWindow()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marlim3_ui", description="Marlim 3 desktop interface")
    parser.add_argument("models", nargs="*", metavar="model", help=".mr3 / .json models to open (one tab each)")
    parser.add_argument("--theme", choices=("dark", "light"), help="override the saved theme")
    parser.add_argument("--lang", choices=("pt-BR", "en"), help="override the interface language")
    parser.add_argument("--add-to-batch", nargs="+", metavar="MODEL", help="add models to the batch and open Simulação")
    parser.add_argument("--new-instance", action="store_true",
                        help="do not hand the files over to a running Marlim 3")
    args = parser.parse_args(argv)

    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication

    from .core import i18n
    from .ui import tasks, theme
    from .ui.main_window import WINDOWS, MainWindow
    from .ui.services import services

    app = QApplication(sys.argv[:1])
    app.setOrganizationName("Marlim3")
    app.setApplicationName("Marlim3 UI")
    app.setApplicationDisplayName("Marlim 3")

    server = None
    if not (args.new_instance or os.environ.get("MARLIM3_UI_NO_SINGLE_INSTANCE")):
        from .ui import single_instance

        handed_over, server = single_instance.handle_launch(args.models, args.add_to_batch or [])
        if handed_over:
            return 0

    prefs = QSettings()
    theme_name = args.theme or prefs.value("ui/theme", theme.DARK)  # dark by default
    theme.apply(app, theme_name, prefs.value("ui/fontSize", 0))
    i18n.set_language(args.lang or prefs.value("ui/language", "pt-BR"))
    tasks.bridge()  # created on the GUI thread
    services().ensure_local_engine()  # first start: the engine in <UI folder>/engine
    window = MainWindow(prefs)
    window.setAttribute(Qt.WA_DeleteOnClose)  # closing it while other windows stay open frees it
    window.show()
    window.restore_session()
    open_request(window, args.models, args.add_to_batch or [])
    if server is not None:
        server.on_request = lambda models, batch: open_request(_active_window(window), models, batch)
    if not os.environ.get("MARLIM3_UI_NO_ASSOCIATION"):
        from PySide6.QtCore import QTimer

        from .ui import association

        QTimer.singleShot(800, lambda: association.offer_once(_active_window(window), prefs) if WINDOWS else None)
    code = app.exec()
    if server is not None:
        server.close()
    tasks.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
