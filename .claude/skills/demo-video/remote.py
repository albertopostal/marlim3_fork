"""The app, taking orders: runs each cmd.py that shows up in DEMO_WORK in its interface thread and answers in out.txt."""
import contextlib
import io
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import marlim3_ui.__main__ as entry

WORK = Path(os.environ["DEMO_WORK"])
(WORK / "app.pid").write_text(str(os.getpid()))
names: dict = {}
run_app = QApplication.exec


def run(*_args):
    timer = QTimer()

    def look():
        order = WORK / "cmd.py"
        if not order.exists():
            return
        code = order.read_text(encoding="utf-8")
        order.unlink()
        from marlim3_ui.ui.main_window import windows

        names.update(w=windows()[0] if windows() else None, app=QApplication.instance())
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            try:
                exec(code, names)
            except Exception:
                traceback.print_exc(file=said)
        (WORK / "out.tmp").write_text(said.getvalue(), encoding="utf-8")
        os.replace(WORK / "out.tmp", WORK / "out.txt")

    timer.timeout.connect(look)
    timer.start(50)
    names["_orders"] = timer
    return run_app()


QApplication.exec = staticmethod(run)
sys.exit(entry.main(sys.argv[1:]))
