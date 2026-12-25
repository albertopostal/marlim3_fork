# flake8: noqa: F821 - it runs inside the app, which gives it the names it does not define (remote.py)
# Run in the app by app.sh: the window as the camera wants it, the engine and the recent models.
import os
from dataclasses import replace
from PySide6.QtCore import Qt
from marlim3_ui.core.settings import Engine

w.setWindowFlag(Qt.FramelessWindowHint, True)
w.setGeometry(0, 0, 1707, 875)  # 2560 x 1312 at a scale of 1.5
w.show()
w.svc.apply_settings(replace(w.svc.settings, language="en", engines=[Engine("marlim3", "Marlim3", os.environ["DEMO_ENGINE"], default=True)]))


def load():
    """The director and the scenes, read again: they can change while the app is open."""
    for name in ("director.py", "scenes.py"):
        exec(open(f"{os.environ['KIT']}/{name}", encoding="utf-8").read(), globals())


load()
for model in ("simplifiedProduction/simplifiedProduction.mr3", "VFP-parallel/VFP-parallel.mr3", "MultiESP/MultiESP.mr3",
              "subsea/subsea-shutdown.mr3"):
    w.open_path(MODELS + model)
while w.documents.all_tabs():
    w.commands.action("tab.closeCurrent").trigger()
prepare_library()
w.show_page("models")
