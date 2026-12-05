"""Bridges the core document to the widgets.

* ``flush()`` applies pending cell drafts; it runs before save, run, undo,
  selection changes and row operations (spec §3.2).
* Edits go through ``Editor`` with the current revision; rejections are
  reported, never silently dropped.
* A file watcher reloads clean documents changed elsewhere and asks when
  there are unsaved changes here.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from collections.abc import Callable

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from ..core import jsonpointer as jp
from ..core import references
from ..core import schema as schema_mod
from ..core.editing import Editor
from ..core.i18n import tr
from ..core.jsondoc import Document, EditError
from ..core.schema import PropertyHelp, SchemaIndex

Confirm = Callable[[str, str], bool]
log = logging.getLogger(__name__)


class DocumentController(QObject):
    changed = Signal()  # text / revision / parse changed
    pathChanged = Signal()
    selectionChanged = Signal(str, bool)  # pointer, reveal in tree (forced even if unchanged)
    helpChanged = Signal(str)  # pointer described by the help card
    error = Signal(str)
    notice = Signal(str)
    externalChange = Signal()  # disk changed while dirty: ask the user

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.doc: Document | None = None
        self.refs = references.Resolver()  # ids that point into other lists (indiFluidoPro, idMaterial…)
        self.editor: Editor | None = None
        self.schema: SchemaIndex | None = None
        self.language = "pt"
        self.selection = ""
        self.help_pointer = ""
        self._flushers: list[Callable[[], None]] = []
        self.confirm: Confirm = lambda title, text: False
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._watch_timer = QTimer(self, singleShot=True, interval=250)
        self._watch_timer.timeout.connect(self._check_disk)
        self._suppress_watch = False
        from .launcher import OPEN_CONTROLLERS

        OPEN_CONTROLLERS.append(self)
        self.destroyed.connect(lambda *_: OPEN_CONTROLLERS.remove(self) if self in OPEN_CONTROLLERS else None)

    # ---- drafts

    def register_flusher(self, fn: Callable[[], None]) -> None:
        self._flushers.append(fn)

    def flush(self) -> None:
        for fn in self._flushers:
            fn()

    # ---- open / save

    @property
    def has_document(self) -> bool:
        return self.doc is not None

    @property
    def value(self) -> Any:
        return self.doc.value if self.doc and self.doc.visual_ok else None

    def open(self, path: Path | str) -> bool:
        try:
            doc = Document.load(path)
        except (OSError, UnicodeDecodeError) as e:
            log.warning("could not open %s: %s", path, e)
            self.error.emit(tr("run.err.inputUnreadable", path=path, error=e))
            return False
        self._set_document(doc)
        return True

    def _set_document(self, doc: Document) -> None:
        if self._watcher.files():
            self._watcher.removePaths(self._watcher.files())
        self.doc = doc
        self._refresh_schema()
        self.editor = Editor(doc, self.schema)
        if doc.path:
            self._watcher.addPath(str(doc.path))
        self.selection = ""
        self.help_pointer = ""
        self.pathChanged.emit()
        self.changed.emit()
        self.selectionChanged.emit("", False)
        self.helpChanged.emit("")

    def _refresh_schema(self) -> None:
        value = self.doc.value if self.doc and self.doc.parsed.ok else None
        language = schema_mod.detect_language(value)
        if language != self.language or self.schema is None:
            self.language = language
            self.schema = schema_mod.for_language(language)
            if self.editor:
                self.editor.schema = self.schema

    def save(self, path: Path | str | None = None) -> bool:
        if not self.doc:
            return False
        self.flush()
        target = Path(path) if path else self.doc.path
        if target is None:
            return False
        self._suppress_watch = True
        try:
            try:
                self.doc.save(target)
            except EditError as e:
                if str(e) != "disk-changed":
                    raise
                if not self.confirm(tr("dialog.external.title"), tr("dialog.overwriteDisk.text", name=target.name)):
                    return False
                self.doc.save(target, force=True)
        except (OSError, EditError) as e:
            log.warning("could not save %s: %s", target, e)
            self.error.emit(str(e))
            return False
        finally:
            QTimer.singleShot(300, self._end_suppress)
        if self._watcher.files():
            self._watcher.removePaths(self._watcher.files())
        self._watcher.addPath(str(self.doc.path))
        self.pathChanged.emit()
        self.changed.emit()
        self.notice.emit(tr("notice.saved", path=self.doc.path))
        return True

    def _end_suppress(self) -> None:
        self._suppress_watch = False

    def reload(self) -> None:
        if not self.doc or not self.doc.path:
            return
        try:
            self.doc.reload()
        except (OSError, UnicodeDecodeError) as e:
            self.error.emit(str(e))
            return
        self._after_edit()

    # ---- external changes

    def _on_file_changed(self, _path: str) -> None:
        self._watch_timer.start()

    def _check_disk(self) -> None:
        if not self.doc or not self.doc.path:
            return
        # Editors that save by replacing the file drop the watch; re-arm it.
        if self.doc.path.exists() and str(self.doc.path) not in self._watcher.files():
            self._watcher.addPath(str(self.doc.path))
        if self._suppress_watch or not self.doc.disk_changed():
            return
        if not self.doc.dirty:
            self.reload()
            self.notice.emit(tr("notice.reloaded"))
        else:
            self.externalChange.emit()

    # ---- editing

    def _after_edit(self) -> None:
        self._refresh_schema()
        if self.doc and self.doc.node(self.selection) is None:
            p = self.selection
            while p and self.doc.node(p) is None:
                p = jp.parent(p) or ""
            self.selection = p
            self.selectionChanged.emit(p, False)
        self.changed.emit()

    def _guard(self, fn: Callable[[], Any]) -> bool:
        if not self.doc or not self.editor:
            return False
        try:
            fn()
        except EditError as e:
            self.error.emit(str(e))
            return False
        self._after_edit()
        return True

    def edit_text(self, pointer: str, text: str) -> bool:
        return self._guard(lambda: self.editor.set_text(pointer, text, self.doc.revision))

    def edit_block(self, cells: list[tuple[str, str]]) -> bool:
        return self._guard(lambda: self.editor.set_texts(cells, self.doc.revision))

    def add_row(self, array_pointer: str) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.add_row(array_pointer, self.doc.revision))

    def remove_row(self, array_pointer: str, index: int) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.remove_row(array_pointer, index, self.doc.revision))

    def insert(self, parent: str, key: str | None, value: Any) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.insert(parent, key, value, self.doc.revision))

    def replace(self, pointer: str, value: Any) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.replace(pointer, value, self.doc.revision))

    def remove(self, pointer: str) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.remove(pointer, self.doc.revision))

    def toggle_active(self, pointer: str) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.toggle_active(pointer, self.doc.revision))

    def sort_by_schema(self) -> bool:
        self.flush()
        return self._guard(lambda: self.editor.sort_by_schema(self.doc.revision))

    def set_document_text(self, text: str, expected_revision: int | None = None) -> bool:
        """Whole-text edit from the Text view (allowed even when the JSON is invalid)."""
        if not self.doc:
            return False
        rev = self.doc.revision if expected_revision is None else expected_revision
        if text == self.doc.text:
            return True
        try:
            self.doc.set_text(text, rev)
        except EditError as e:
            self.error.emit(str(e))
            return False
        self._after_edit()
        return True

    def undo(self) -> None:
        self.flush()
        if self.doc and self.doc.undo():
            self._after_edit()

    def redo(self) -> None:
        self.flush()
        if self.doc and self.doc.redo():
            self._after_edit()

    # ---- selection and help

    def select(self, pointer: str, reveal: bool = True) -> None:
        """Select ``pointer``. ``reveal`` re-reveals it in the tree even when unchanged."""
        if not self.doc:
            return
        self.flush()
        if self.doc.node(pointer) is None:
            return
        self.selection = pointer
        self.selectionChanged.emit(pointer, reveal)
        self.set_help(pointer)

    def set_help(self, pointer: str) -> None:
        self.help_pointer = pointer
        self.helpChanged.emit(pointer)

    def reference(self, pointer: str | None, cell: Any) -> references.Reference | None:
        """The item an id at ``pointer`` points to (label shown beside it), or None for other keys."""
        return self.refs.resolve(self.value, pointer, cell)

    def reference_choices(self, pointer: str | None) -> list[references.Target]:
        key = jp.split(pointer)[-1] if pointer and jp.split(pointer) else ""
        return self.refs.choices(self.value, key)

    def help_for(self, pointer: str) -> PropertyHelp | None:
        return self.schema.help(pointer) if self.schema else None
