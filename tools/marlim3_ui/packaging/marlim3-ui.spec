# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the PySide6 Marlim 3 UI (one-folder build).

    uv run --group ui --group desktop pyinstaller tools/marlim3_ui/packaging/marlim3-ui.spec --noconfirm

The engine is not bundled by default. Put it in ``dist/Marlim3-UI/engine/``
(or set ``MARLIM3_ENGINE=<path to the engine executable>`` when building and
the spec copies it there): at first start, with no engine configured, the app
uses it as the default engine, named from its version.
"""

import os
import shutil
import sys
from pathlib import Path

tools = Path(SPECPATH).resolve().parents[1]
repo = tools.parent
pkg = tools / "marlim3_ui"
converter = tools / "marlim3"

datas = [
    (str(pkg / "resources"), "marlim3_ui/resources"),
    (str(repo / "docs" / "schemas" / "branch.pt.json"), "marlim3_ui/resources/schemas"),
    (str(repo / "docs" / "schemas" / "branch.en.json"), "marlim3_ui/resources/schemas"),
    (str(repo / "docs" / "schemas" / "leituraAP.pt.json"), "marlim3_ui/resources/schemas"),
    (str(repo / "_version.py"), "."),
    # TPL/PPL converter, loaded from source at runtime (see core/tplppl.py).
    (str(converter / "_output_headers.py"), "marlim3"),
    (str(converter / "_conversores" / "_conversor_marlim3_tplppl.py"), "marlim3/_conversores"),
    # English-key models read with Portuguese keys, from the engine's own table (core/translation.py).
    (str(converter / "translations.json"), "marlim3"),
]
missing = [src for src, _ in datas if not Path(src).exists()]
if missing:
    raise FileNotFoundError("Missing build inputs: " + ", ".join(missing))

from PyInstaller.utils.hooks import collect_data_files  # noqa: E402

# jsonschema imports rfc3987_syntax when it is installed, and that package reads
# its grammar file at import time: without it the bundled app stops at start-up.
datas += collect_data_files("rfc3987_syntax")

a = Analysis(
    [str(pkg / "packaging" / "launch.py")],
    pathex=[str(tools)],
    datas=datas,
    # Imported only by the converter, which PyInstaller does not analyse.
    hiddenimports=["decimal", "glob", "functools", "PySide6.QtSvg", "PySide6.QtNetwork"],
    excludes=[
        "tkinter", "_tkinter", "IPython", "pytest", "scipy", "matplotlib", "pandas",
        "streamlit", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
        "PySide6.QtPdf",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

# One version source (_version.py): the Windows version resource and the installer read it too.
sys.path.insert(0, str(tools))
from marlim3_ui.resources import marlim3_version  # noqa: E402

version = marlim3_version()
numbers = tuple((list(int(p) for p in version.split("+")[0].split(".") if p.isdigit()) + [0, 0, 0, 0])[:4])
version_file = Path(workpath) / "version_info.txt"
version_file.parent.mkdir(parents=True, exist_ok=True)
version_file.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "Marlim 3"),
      StringStruct("FileDescription", "Marlim 3"),
      StringStruct("FileVersion", "{version}"),
      StringStruct("InternalName", "Marlim3-UI"),
      StringStruct("OriginalFilename", "Marlim3-UI.exe"),
      StringStruct("ProductName", "Marlim 3"),
      StringStruct("ProductVersion", "{version}")])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])
  ]
)
""", encoding="utf-8")
icon = tools / "marlim3_desktop" / "assets" / "icons" / (
    "app-icon.ico" if sys.platform.startswith("win") else "app-icon.icns")

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Marlim3-UI",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(icon) if icon.is_file() and sys.platform != "linux" else None,
    version=str(version_file) if sys.platform.startswith("win") else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Marlim3-UI")

# Demo models beside the executable (Arquivo › Demos): each demo folder's files, without results.
demos_src = repo / "demos"
if demos_src.is_dir():
    demos_dest = Path(DISTPATH) / "Marlim3-UI" / "demos"
    if demos_dest.exists():
        shutil.rmtree(demos_dest)
    demos_dest.mkdir(parents=True)
    for item in demos_src.iterdir():
        if item.is_file():
            shutil.copy2(item, demos_dest / item.name)
        elif item.is_dir():
            (demos_dest / item.name).mkdir()
            for f in item.iterdir():
                if f.is_file():  # sub-folders hold reference results
                    shutil.copy2(f, demos_dest / item.name / f.name)

engine = os.environ.get("MARLIM3_ENGINE")
if engine:
    src = Path(engine)
    if not src.is_file():
        raise FileNotFoundError(f"MARLIM3_ENGINE does not point to a file: {src}")
    dest = Path(DISTPATH) / "Marlim3-UI" / "engine"  # beside the executable, not inside _internal
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest / src.name)
