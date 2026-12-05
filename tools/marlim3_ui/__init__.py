"""Marlim 3 desktop interface (PySide6).

``core`` is pure Python (no Qt) and holds the documents, schema, domain and
services; ``app`` holds the Qt state without widgets; ``ui`` holds the widgets.
Run with ``python -m marlim3_ui``.

The version is the product's, from ``_version.py`` at the repository root (the
single source, also used for the Windows version resource and the installer).
"""

from .resources import marlim3_version

__all__ = ["__version__"]
__version__ = marlim3_version()
