"""What the commands that make something new run: a model, equipment in the open one (see ``command_targets.py``)."""

from __future__ import annotations

from pathlib import Path

from ..edit.equipment_dialog import open_equipment
from ..new_model import NewModelDialog
from .host import Window as _Window


class CreateTargets(_Window):
    """New models and equipment."""

    def new_model(self) -> None:
        """A new model from a template, written where the user says and opened in a tab."""
        recent = self.recent_files()
        folder = Path(recent[0]).parent if recent else Path.home()
        dialog = NewModelDialog(folder if folder.is_dir() else Path.home(), self)
        if dialog.exec() and dialog.created is not None:
            self.open_path(dialog.created)
        dialog.deleteLater()

    def add_equipment(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            open_equipment(tab.docs, self)
