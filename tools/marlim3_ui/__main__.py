"""Entry point: ``python -m marlim3_ui [model.mr3 ...]``.

Only one Marlim 3 runs per user: a later launch hands its files to the
running instance, which opens them as tabs (``--new-instance`` opts out).
"""

from __future__ import annotations

import argparse
import logging
import os
import platform
import sys

LOGGER = "marlim3_ui.main"  # not __name__: run with -m, that is "__main__", outside the package logger


def _active_window(fallback):
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import windows

    active = QApplication.activeWindow()
    if active in windows():
        return active
    return windows()[-1] if windows() else fallback


def open_request(window, models: list[str], batch: list[str]) -> None:
    """Open ``models`` as tabs and add ``batch`` to the batch (start-up or a later launch)."""
    for m in models:
        window.open_path(m)
    if batch:
        from .app.services import services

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
    parser.add_argument("--theme", choices=("system", "dark", "light"), help="override the saved theme")
    parser.add_argument("--lang", choices=("pt-BR", "en"), help="override the interface language")
    parser.add_argument("--add-to-batch", nargs="+", metavar="MODEL", help="add models to the batch and open Simulação")
    parser.add_argument("--new-instance", action="store_true",
                        help="do not hand the files over to a running Marlim 3")
    args = parser.parse_args(argv)

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from .app import preferences as pref
    from .app.context import AppContext, install
    from .ui import live, theme
    from .ui.main_window import MainWindow, windows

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

    _start_diagnostics(app)
    ctx = install(AppContext())  # the composition root, on the GUI thread before any background work
    prefs = ctx.prefs  # migrated to the current version when the services start
    theme_name = args.theme or prefs.get(pref.THEME)  # follows the system by default
    theme.apply(app, theme_name, prefs.get(pref.FONT_SIZE), prefs.get(pref.DENSITY))
    live.set_language(args.lang or prefs.get(pref.LANGUAGE))  # Qt's standard buttons too
    ctx.services.ensure_local_engine()  # first start: the engine in <UI folder>/engine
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

        QTimer.singleShot(800, lambda: association.offer_once(_active_window(window), prefs) if windows() else None)
    code = app.exec()
    if server is not None:
        server.close()
    ctx.tasks.shutdown()
    logging.getLogger(LOGGER).info("exiting with code %s", code)
    from . import diagnostics

    diagnostics.uninstall_hooks()
    return code


def _start_diagnostics(app) -> None:
    """Log to the app data folder (never fatal); unhandled errors are logged and shown in a dialog."""
    import PySide6
    from PySide6.QtCore import qVersion

    from . import __version__, diagnostics
    from .ui import errors

    path = diagnostics.setup_logging(errors.log_folder())
    errors.install_qt_message_handler()
    reporter = errors.ErrorReporter(app)  # kept alive by the app and by the hooks
    diagnostics.install_hooks(reporter.report)
    logging.getLogger(LOGGER).info("Marlim 3 UI %s starting (Python %s, PySide6 %s, Qt %s, %s); log: %s",
                                     __version__, sys.version.split()[0], PySide6.__version__, qVersion(),
                                     platform.platform(), path or "the console only")


if __name__ == "__main__":
    sys.exit(main())
