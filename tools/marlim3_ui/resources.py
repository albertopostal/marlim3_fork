"""Locates packaged resources: icons, app icon and the canonical input schemas.

Schemas are not duplicated in the package source: in development they are
read from ``docs/schemas`` (the canonical copy); a frozen build copies them to
``marlim3_ui/resources/schemas``. Nothing is ever downloaded.
"""

from __future__ import annotations

from typing import Any

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
RESOURCES = PACKAGE_DIR / "resources"
ICONS = RESOURCES / "icons"


def _schema_dirs() -> list[Path]:
    dirs = []
    override = os.environ.get("MARLIM3_UI_SCHEMA_DIR")
    if override:
        dirs.append(Path(override))
    dirs.append(RESOURCES / "schemas")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass) / "marlim3_ui" / "resources" / "schemas")
    dirs.append(PACKAGE_DIR.parents[1] / "docs" / "schemas")
    return dirs


def schema_path(language: str) -> Path | None:
    """``branch.pt.json`` or ``branch.en.json``, or ``None`` when not shipped."""
    name = f"branch.{'en' if language == 'en' else 'pt'}.json"
    for d in _schema_dirs():
        p = d / name
        if p.is_file():
            return p
    return None


def schema_file(name: str) -> Path | None:
    """Another shipped schema by file name (``leituraAP.pt.json``), or ``None``."""
    for d in _schema_dirs():
        p = d / name
        if p.is_file():
            return p
    return None


def icon_path(file_name: str) -> Path | None:
    p = ICONS / file_name
    return p if p.is_file() else None


def app_icon_path() -> Path:
    return RESOURCES / "app-icon.png"


def marlim3_tools_dir() -> Path | None:
    """The ``marlim3`` tools package folder holding the TPL/PPL converter."""
    candidates = [PACKAGE_DIR.parent / "marlim3"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.insert(0, Path(meipass) / "marlim3")
    for d in candidates:
        if (d / "_conversores" / "_conversor_marlim3_tplppl.py").is_file() and (d / "_output_headers.py").is_file():
            return d
    return None


def marlim3_version() -> str:
    """The product version: ``_version.py`` (repository root, or the frozen bundle), else the installed
    distribution's metadata, else ``0+unknown``."""
    meipass = getattr(sys, "_MEIPASS", None)
    f = Path(meipass) / "_version.py" if meipass else PACKAGE_DIR.parents[1] / "_version.py"
    try:
        ns: dict[str, Any] = {}
        exec(compile(f.read_text(encoding="utf-8"), str(f), "exec"), ns)
        return str(ns["__version__"])
    except (OSError, KeyError, SyntaxError):
        pass
    try:
        from importlib.metadata import version

        return version("marlim3")
    except Exception:  # noqa: BLE001 - not installed as a distribution
        return "0+unknown"
