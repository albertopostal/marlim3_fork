"""Run blocking work off the GUI thread and deliver results back on it."""

from __future__ import annotations

import logging
import sys
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from typing import Any
from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal, Slot

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="marlim3-ui")


class _Bridge(QObject):
    """Lives on the GUI thread; a queued connection runs callbacks there."""

    deliver = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.deliver.connect(self._invoke, Qt.QueuedConnection)

    @Slot(object)
    def _invoke(self, fn: Callable[[], Any]) -> None:
        fn()


_bridge: _Bridge | None = None


def bridge() -> _Bridge:
    global _bridge
    if _bridge is None:
        _bridge = _Bridge()
    return _bridge


def call_soon(fn: Callable[[], Any]) -> None:
    """Schedule ``fn`` on the GUI thread (safe from any thread)."""
    bridge().deliver.emit(fn)


def run(fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None) -> Future:
    b = bridge()

    def finished(fut: Future) -> None:
        try:
            result = fut.result()
        except CancelledError:
            return  # the pool shut down before the work started
        except BaseException as e:  # noqa: BLE001 - errors are reported, never swallowed
            err = e  # ``e`` is unbound when the except block ends
            if on_error:
                log.warning("background task failed: %s", err, exc_info=err)
                b.deliver.emit(lambda: on_error(err))
            else:  # nobody handles it: the unhandled-error hook logs and shows it
                b.deliver.emit(lambda: sys.excepthook(type(err), err, err.__traceback__))
            return
        if on_done:
            b.deliver.emit(lambda: on_done(result))

    fut = _pool.submit(fn)
    fut.add_done_callback(finished)
    return fut


def shutdown() -> None:
    _pool.shutdown(wait=False, cancel_futures=True)
