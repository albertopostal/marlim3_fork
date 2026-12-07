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
WATCH_DELAY_MS = 250  # changes on disk settle (editors write in steps) before the file is compared
SAVE_QUIET_MS = 300  # our own save does not count as a change on disk


def _command(name: str):
    """A controller method that applies the drafts, then runs ``Editor.<name>(*args, revision)``."""

    def run(self, *args) -> bool:
        self.flush()
        return self._guard(lambda: getattr(self.editor, name)(*args, self.doc.revision))

    run.__name__ = run.__qualname__ = name
    run.__doc__ = f"``Editor.{name}`` at the current revision, after the drafts are applied; False if rejected."
    return run


class FileWatch(QObject):
    """Watches the document's file: reloads a clean document changed elsewhere, asks when it is dirty."""

    def __init__(self, docs: DocumentController):
        super().__init__(docs)
        self.docs = docs
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._changed)
        self.timer = QTimer(self, singleShot=True, interval=WATCH_DELAY_MS)
        self.timer.timeout.connect(self.check)
        self.quiet = False  # while saving

    def watch(self, path: Path | None) -> None:
        if self.watcher.files():
            self.watcher.removePaths(self.watcher.files())
        if path:
            self.watcher.addPath(str(path))

    def hush(self) -> None:
        """Our own save is under way: ignore the change it makes (until ``settle``)."""
        self.quiet = True

    def settle(self) -> None:
        """The save is over: changes on disk count again once its own have been seen."""
        QTimer.singleShot(SAVE_QUIET_MS, self._end_quiet)

    def _end_quiet(self) -> None:
        self.quiet = False

    def _changed(self, _path: str) -> None:
        self.timer.start()

    def check(self) -> None:
        doc = self.docs.doc
        if not doc or not doc.path:
            return
        # Editors that save by replacing the file drop the watch; re-arm it.
        if doc.path.exists() and str(doc.path) not in self.watcher.files():
            self.watcher.addPath(str(doc.path))
        if self.quiet or not doc.disk_changed():
            return
        if not doc.dirty:
            self.docs.reload()
            self.docs.notice.emit(tr("notice.reloaded"))
        else:
            self.docs.externalChange.emit()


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
        self.file_watch = FileWatch(self)
        from ..app.context import context

        context().workspace.add_controller(self)  # unsaved inputs are found across windows before a run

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
        self.doc = doc
        self._refresh_schema()
        self.editor = Editor(doc, self.schema)
        self.file_watch.watch(doc.path)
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
        self.file_watch.hush()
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
            self.file_watch.settle()
        self.file_watch.watch(self.doc.path)
        self.pathChanged.emit()
        self.changed.emit()
        self.notice.emit(tr("notice.saved", path=self.doc.path))
        return True

    def reload(self) -> None:
        if not self.doc or not self.doc.path:
            return
        try:
            self.doc.reload()
        except (OSError, UnicodeDecodeError) as e:
            self.error.emit(str(e))
            return
        self._after_edit()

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

    add_row = _command("add_row")  # (array pointer)
    remove_row = _command("remove_row")  # (array pointer, index)
    insert = _command("insert")  # (parent pointer, key or None, value)
    replace = _command("replace")  # (pointer, value)
    set_values = _command("set_values")  # ([(pointer, value), …]): one write, one undo step
    remove = _command("remove")  # (pointer)
    toggle_active = _command("toggle_active")  # (pointer)
    sort_by_schema = _command("sort_by_schema")  # ()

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
