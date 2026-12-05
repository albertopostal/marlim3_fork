"""Design tokens and Qt styling. Dark is the default theme.

Layout follows one spacing scale (4 / 8 / 12 / 16 px, see ``SPACE``). Panels
are told apart by background tone (``bg`` behind, ``surface`` for panels,
``raised`` for cards), with hairline separators only where content meets.
Every focusable control shows an accent-coloured focus ring.

Every colour used by the widgets and plots comes from ``tokens()`` so a
theme switch restyles everything consistently. Status colours are always
paired with a symbol and text (never colour alone).

Contrast (WCAG 2.2 AA, checked by the tests): ``text``, ``muted`` and
``text_subtle`` reach 4.5:1 on every background; ``control_border`` reaches
3:1, so the edge of a field, combo box or checkbox stays visible. ``border``
is only for decorative separators and ``disabled`` only for disabled items.

A styled combo box or spin box loses the arrows Qt draws, so ``apply()``
writes themed chevrons (SVG) to the user's cache folder and the stylesheet
points at them.
"""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

log = logging.getLogger(__name__)

DARK = "dark"
LIGHT = "light"
SPACE = (4, 8, 12, 16)  # the only margins and gaps the widgets use


@dataclass(frozen=True)
class Tokens:
    name: str
    bg: str
    surface: str
    raised: str
    sunken: str
    border: str
    border_strong: str
    control_border: str
    text: str
    muted: str
    text_subtle: str
    disabled: str
    accent: str
    accent_text: str
    selection: str
    production: str
    service: str
    success: str
    warning: str
    error: str
    info: str
    neutral: str
    grid: str

    def status(self, role: str) -> str:
        return {
            "success": self.success, "warning": self.warning, "error": self.error,
            "info": self.info, "neutral": self.neutral,
        }.get(role, self.neutral)


_DARK = Tokens(
    name=DARK,
    bg="#121418", surface="#181b21", raised="#20242c", sunken="#0f1115",
    border="#2a2f39", border_strong="#3a4150", control_border="#667081",
    text="#e4e7ed", muted="#9199a8", text_subtle="#848d9c", disabled="#646c7b",
    accent="#5b9cff", accent_text="#0b1220", selection="#24406e",
    production="#4f9dff", service="#f2c14e",
    success="#46c07a", warning="#e5b647", error="#f2665c", info="#64b0ff", neutral="#8f98a8",
    grid="#262b34",
)

_LIGHT = Tokens(
    name=LIGHT,
    bg="#f4f5f7", surface="#ffffff", raised="#eef0f3", sunken="#e7e9ee",
    border="#d8dce3", border_strong="#c2c8d2", control_border="#7a8496",
    text="#1b2130", muted="#586173", text_subtle="#616877", disabled="#8a92a1",
    accent="#2563eb", accent_text="#ffffff", selection="#cfe0ff",
    production="#1f6feb", service="#b7791f",
    success="#1a7f37", warning="#9a6700", error="#cf222e", info="#0969da", neutral="#5f6b7c",
    grid="#e6e8ec",
)

_current = _DARK


def tokens() -> Tokens:
    return _current


def tokens_for(name: str) -> Tokens:
    """The tokens of theme ``name`` (dark for an unknown name)."""
    return _LIGHT if name == LIGHT else _DARK


def _palette(t: Tokens) -> QPalette:
    p = QPalette()
    c = QColor
    p.setColor(QPalette.Window, c(t.bg))
    p.setColor(QPalette.WindowText, c(t.text))
    p.setColor(QPalette.Base, c(t.surface))
    p.setColor(QPalette.AlternateBase, c(t.raised))
    p.setColor(QPalette.ToolTipBase, c(t.raised))
    p.setColor(QPalette.ToolTipText, c(t.text))
    p.setColor(QPalette.PlaceholderText, c(t.text_subtle))
    p.setColor(QPalette.Text, c(t.text))
    p.setColor(QPalette.Button, c(t.raised))
    p.setColor(QPalette.ButtonText, c(t.text))
    p.setColor(QPalette.BrightText, c(t.error))
    p.setColor(QPalette.Highlight, c(t.selection))
    p.setColor(QPalette.HighlightedText, c(t.text))
    p.setColor(QPalette.Link, c(t.accent))
    p.setColor(QPalette.Mid, c(t.border))
    p.setColor(QPalette.Dark, c(t.sunken))
    p.setColor(QPalette.Light, c(t.border_strong))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, c(t.disabled))
    return p


BASE_POINTS = 9.5  # stylesheet pixel sizes are designed for this size
MIN_SYSTEM_POINTS = 9.5  # a smaller system font is raised to this
DEFAULT_EXTRA = 2.0  # the default interface font is 2 points above the system one
FONT_MIN, FONT_MAX = 8, 24
FONT_SIZES = (8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22, 24)
_system_points: float | None = None
_points: float = BASE_POINTS
_app_style = None  # the AppStyle installed by apply()


def _px(n: int) -> int:
    """Pixel sizes in the stylesheet follow the chosen font size."""
    return round(n * _points / BASE_POINTS)


def indicator_px() -> int:
    """Side of a checkbox or radio indicator: 16 px at the default font size, scaled with it."""
    return max(12, _px(13))


_CHEVRONS = {"down": "M4 6 L8 10 L12 6", "up": "M4 10 L8 6 L12 10"}
_image_folder: Path | None = None


def chevron_svg(direction: str, color: str) -> str:
    """A 16 × 16 chevron (``up`` or ``down``) stroked in ``color``."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
        f'<path d="{_CHEVRONS[direction]}" fill="none" stroke="{color}" stroke-width="1.75" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


def image_folder() -> Path:
    """Where the stylesheet's images are written: the user's cache folder, else a temporary one."""
    global _image_folder
    if _image_folder is None or not _image_folder.is_dir():
        cache = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
        try:
            if not cache:
                raise OSError("no cache folder")
            folder = Path(cache) / "theme"
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = Path(tempfile.mkdtemp(prefix="marlim3-ui-theme-"))
        _image_folder = folder
    return _image_folder


def _image(name: str, svg: str) -> str:
    """``svg`` saved as ``name`` in ``image_folder()`` (rewritten only when it differs); the path for url()."""
    path = image_folder() / name
    try:
        if not path.is_file() or path.read_text(encoding="utf-8") != svg:
            part = path.with_name(f"{path.name}.{os.getpid()}.part")
            part.write_text(svg, encoding="utf-8")
            os.replace(part, path)  # another instance never reads a half-written file
    except OSError as e:
        log.warning("could not write the theme image %s: %s", path, e)
    return path.as_posix()


def _arrows(t: Tokens) -> dict[str, str]:
    """Chevron images for combo and spin boxes: ``up``, ``down`` and their ``_off`` (disabled) versions."""
    images = {}
    for direction in _CHEVRONS:
        for key, color in ((direction, t.muted), (f"{direction}_off", t.disabled)):
            images[key] = _image(f"chevron-{direction}-{color.lstrip('#')}.svg", chevron_svg(direction, color))
    return images


def _stylesheet(t: Tokens, arrows: dict[str, str]) -> str:
    a = arrows
    return f"""
QWidget {{ color: {t.text}; }}
QMainWindow, QDialog {{ background: {t.bg}; }}
QToolTip {{ background: {t.raised}; color: {t.text}; border: 1px solid {t.border_strong};
            padding: 6px 8px; border-radius: 6px; }}
QMenuBar {{ background: {t.bg}; border-bottom: 1px solid {t.border}; padding: 2px 4px; }}
QMenuBar::item {{ padding: 4px 10px; border-radius: 4px; background: transparent; }}
QMenuBar::item:selected {{ background: {t.raised}; }}
QMenu {{ background: {t.surface}; border: 1px solid {t.border_strong}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
QMenu::item:disabled {{ color: {t.disabled}; }}
QMenu::item:selected {{ background: {t.selection}; }}
QMenu::separator {{ height: 1px; background: {t.border}; margin: 4px 6px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 8px 16px; border: none;
                border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; }}
QTabBar::tab:hover {{ color: {t.text}; }}

QPushButton, QToolButton {{ background: {t.raised}; border: 1px solid {t.border_strong};
    border-radius: 6px; padding: 5px 12px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {t.accent}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {t.sunken}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {t.disabled}; border-color: {t.border}; background: {t.surface}; }}
QPushButton:focus, QToolButton:focus {{ outline: none; border-color: {t.accent}; }}
QPushButton[role="primary"] {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; font-weight: 600; }}
QPushButton[role="primary"]:disabled {{ background: {t.raised}; color: {t.disabled}; border-color: {t.border}; }}
QPushButton[role="danger"] {{ color: {t.error}; }}
QToolButton[role="ghost"] {{ background: transparent; border: 1px solid transparent; padding: 2px 6px; color: {t.muted}; }}
QToolButton[role="ghost"]:hover {{ color: {t.text}; border-color: {t.border_strong}; }}
QToolButton[role="ghost"]:focus {{ border-color: {t.accent}; }}
QToolButton[role="ghost"]:disabled {{ color: {t.disabled}; border-color: transparent; background: transparent; }}

QLineEdit {{ background: {t.sunken}; border: 1px solid {t.control_border}; border-radius: 6px; padding: 5px 8px;
             selection-background-color: {t.selection}; }}
QLineEdit:focus {{ border-color: {t.accent}; }}
QLineEdit:disabled {{ color: {t.disabled}; border-color: {t.border}; background: {t.surface}; }}

QComboBox, QAbstractSpinBox {{ background: {t.sunken}; border: 1px solid {t.control_border}; border-radius: 6px;
    padding: 4px 8px; selection-background-color: {t.selection}; }}
QComboBox:hover, QAbstractSpinBox:hover {{ border-color: {t.muted}; }}
QComboBox:focus, QComboBox:on, QAbstractSpinBox:focus {{ border-color: {t.accent}; }}
QComboBox:disabled, QAbstractSpinBox:disabled {{ color: {t.disabled}; border-color: {t.border}; background: {t.surface}; }}
QComboBox {{ padding-right: 0; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none;
    width: {_px(20)}px; }}
QComboBox::down-arrow {{ image: url("{a['down']}"); width: {_px(13)}px; height: {_px(13)}px; }}
QComboBox::down-arrow:on {{ image: url("{a['up']}"); }}
QComboBox::down-arrow:disabled {{ image: url("{a['down_off']}"); }}
QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.border_strong}; padding: 4px;
    selection-background-color: {t.selection}; selection-color: {t.text}; outline: 0; }}
QComboBox QLineEdit, QAbstractSpinBox QLineEdit {{ background: transparent; border: none; padding: 0; border-radius: 0; }}
QAbstractSpinBox {{ padding-right: 0; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ background: transparent; border: none;
    width: {_px(18)}px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {t.raised}; }}
QAbstractSpinBox::up-arrow {{ image: url("{a['up']}"); width: {_px(11)}px; height: {_px(11)}px; }}
QAbstractSpinBox::down-arrow {{ image: url("{a['down']}"); width: {_px(11)}px; height: {_px(11)}px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url("{a['up_off']}"); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: url("{a['down_off']}"); }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {t.disabled}; }}

QTreeView, QTableView, QListView {{ background: {t.surface}; alternate-background-color: {t.raised};
    border: 1px solid transparent; border-radius: 4px; selection-background-color: {t.selection};
    selection-color: {t.text}; gridline-color: {t.border}; outline: 0; }}
QTreeView:focus, QTableView:focus, QListView:focus {{ border-color: {t.accent}; }}
QTreeView::item, QListView::item {{ padding: 3px 2px; }}
QTreeView::item:hover {{ background: {t.raised}; }}
QTableView QLineEdit {{ border-radius: 0; padding: 2px 4px; }}
QHeaderView::section {{ background: {t.raised}; color: {t.muted}; border: none;
    border-right: 1px solid {t.border}; border-bottom: 1px solid {t.border}; padding: 5px 8px; font-weight: 600; }}
QTableCornerButton::section {{ background: {t.raised}; border: none; border-bottom: 1px solid {t.border}; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {t.border_strong}; border-radius: 4px; min-height: 28px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {t.border_strong}; border-radius: 4px; min-width: 28px; margin: 2px; }}
QScrollBar::handle:hover {{ background: {t.control_border}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSplitter::handle {{ background: {t.bg}; }}
QSplitter::handle:hover {{ background: {t.accent}; }}

QFrame#panel {{ background: {t.surface}; border: none; border-radius: 8px; }}
QFrame#panelHeader {{ background: transparent; border: none; border-bottom: 1px solid {t.border};
                      border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QLabel#panelTitle {{ color: {t.muted}; font-weight: 700; letter-spacing: 0.4px; }}
QFrame#topBar {{ background: {t.surface}; border: none; border-radius: 8px; }}
QFrame#helpCard {{ background: {t.raised}; border: none; border-radius: 8px; }}
QLabel#helpLabel {{ color: {t.muted}; }}
QLabel#muted {{ color: {t.muted}; }}
QLabel#docPath {{ color: {t.muted}; }}
QLabel#unsaved {{ color: {t.warning}; font-weight: 600; }}
QTextBrowser {{ background: transparent; border: none; }}
QFrame#banner {{ border-radius: 8px; border: 1px solid {t.border_strong}; background: {t.raised}; }}
QFrame#banner[kind="error"] {{ border-color: {t.error}; }}
QFrame#banner[kind="warning"] {{ border-color: {t.warning}; }}
QFrame#banner[kind="info"] {{ border-color: {t.info}; }}
QFrame#banner[kind="success"] {{ border-color: {t.success}; }}
QLabel#emptyTitle {{ color: {t.text}; font-size: {_px(18)}px; font-weight: 600; }}
QLabel#emptyHint {{ color: {t.muted}; }}
QLabel#errorSummary {{ color: {t.error}; font-size: {_px(14)}px; font-weight: 600; }}

/* Application shell: activity bar, toolbar, document tabs, start page */
QFrame#activityBar {{ background: {t.sunken}; border: none; border-right: 1px solid {t.border}; }}
QToolButton#activity {{ background: transparent; border: none; border-left: 2px solid transparent;
    border-radius: 0; padding: 0; }}
QToolButton#activity:hover {{ background: {t.surface}; }}
QToolButton#activity:checked {{ border-left: 2px solid {t.accent}; background: {t.bg}; }}
QToolButton#activity:focus {{ background: {t.surface}; }}
QToolBar#mainToolbar {{ background: {t.bg}; border: none; border-bottom: 1px solid {t.border};
    padding: 4px 8px; spacing: 4px; }}
QToolBar#mainToolbar::separator {{ background: {t.border}; width: 1px; margin: 4px 8px; }}
QToolBar#mainToolbar QToolButton {{ background: transparent; border: 1px solid transparent; padding: 4px 10px; }}
QToolBar#mainToolbar QToolButton:hover {{ background: {t.raised}; border-color: {t.border}; }}
QToolBar#mainToolbar QToolButton:disabled {{ background: transparent; border-color: transparent; }}
QToolButton#runButton {{ font-weight: 600; padding-right: 22px; }}
QToolButton#runButton::menu-button {{ border: none; border-left: 1px solid {t.border}; width: 18px; }}
QToolButton#stopButton {{ color: {t.error}; }}
QStatusBar {{ background: {t.sunken}; border-top: 1px solid {t.border}; color: {t.muted}; }}
QStatusBar QLabel {{ padding: 0 8px; }}
QStatusBar::item {{ border: none; }}

QTabWidget#documentTabs > QTabBar {{ background: {t.sunken}; }}
QTabWidget#documentTabs > QTabBar::tab {{ background: {t.sunken}; color: {t.muted}; font-weight: 500;
    padding: 8px 8px 8px 16px; border: none; border-right: 1px solid {t.border};
    border-top: 2px solid transparent; min-width: 80px; max-width: 260px; }}
QTabWidget#documentTabs > QTabBar::tab:selected {{ background: {t.bg}; color: {t.text};
    border-top: 2px solid {t.accent}; }}
QTabWidget#documentTabs > QTabBar::tab:hover:!selected {{ background: {t.surface}; color: {t.text}; }}

QToolButton#tabClose {{ background: transparent; border: none; border-radius: 4px; color: {t.text_subtle};
    padding: 0; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; font-size: {_px(15)}px; }}
QToolButton#tabClose:hover {{ background: {t.raised}; color: {t.text}; }}
QWidget#viewBar {{ background: {t.bg}; }}
QToolButton#segment {{ background: {t.surface}; color: {t.muted}; border: 1px solid {t.border};
    border-radius: 0; padding: 4px 16px; font-weight: 600; }}
QToolButton#segment[position="first"] {{ border-top-left-radius: 6px; border-bottom-left-radius: 6px; }}
QToolButton#segment[position="last"] {{ border-top-right-radius: 6px; border-bottom-right-radius: 6px;
    border-left: none; }}
QToolButton#segment[position="middle"] {{ border-left: none; }}
QToolButton#segment:hover {{ color: {t.text}; }}
QToolButton#segment:focus, QToolButton#panelToggle:focus {{ border-color: {t.accent}; }}
QToolButton#activity:focus {{ border-left: 2px solid {t.accent}; }}
QToolButton#segment:checked {{ background: {t.selection}; color: {t.text}; border-color: {t.accent}; }}

QToolButton#panelToggle {{ background: transparent; color: {t.text_subtle}; border: 1px solid transparent;
    border-radius: 6px; padding: 4px 8px; font-weight: 600; }}
QToolButton#panelToggle:hover {{ color: {t.text}; background: {t.raised}; }}
QToolButton#panelToggle:checked {{ color: {t.text}; }}
QFrame#bottomPanel {{ background: {t.surface}; border-top: 1px solid {t.border}; }}
QTabWidget#bottomTabs > QTabBar::tab {{ padding: 8px 16px; font-weight: 600; }}
QToolButton#statusButton {{ background: transparent; border: none; color: {t.muted}; padding: 0 8px; }}
QToolButton#statusButton:hover {{ color: {t.text}; background: {t.raised}; }}

QListWidget#toolsNav {{ background: transparent; border: 1px solid transparent; }}
QListWidget#toolsNav::item {{ padding: 8px 12px; border-radius: 6px; color: {t.muted}; }}
QListWidget#toolsNav::item:hover {{ background: {t.raised}; color: {t.text}; }}
QListWidget#toolsNav::item:selected {{ background: {t.selection}; color: {t.text}; }}

QLabel#startTitle {{ color: {t.text}; font-size: {_px(26)}px; font-weight: 600; }}
QLabel#sectionTitle {{ color: {t.muted}; font-weight: 700; letter-spacing: 0.4px; }}
QListWidget#recentList {{ background: transparent; }}
QListWidget#recentList::item {{ padding: 8px; border-radius: 6px; }}
QListWidget#recentList::item:hover {{ background: {t.raised}; }}
"""


def font_points(choice=None) -> float:
    """Size used for ``choice`` (points; 0/None = the system size, at least 9.5)."""
    try:
        chosen = float(choice or 0)
    except (TypeError, ValueError):
        chosen = 0
    if chosen > 0:
        return max(FONT_MIN, min(FONT_MAX, chosen))
    return default_points()


def default_points() -> float:
    """The default size: the system font (at least 9.5 pt) plus 2 points."""
    return max(MIN_SYSTEM_POINTS, _system_points or MIN_SYSTEM_POINTS) + DEFAULT_EXTRA


def apply(app: QApplication, name: str = DARK, font_size=None) -> Tokens:
    """Theme and interface font size (``font_size`` in points; 0/None = system default)."""
    from shiboken6 import isValid

    from .style import AppStyle

    global _current, _system_points, _points, _app_style
    if _system_points is None:
        _system_points = app.font().pointSizeF()
    _current = tokens_for(name)
    _points = font_points(font_size)
    font = app.font()
    font.setPointSizeF(_points)
    app.setFont(font)
    if _app_style is None or not isValid(_app_style):  # installed once: it reads the tokens when drawing
        _app_style = AppStyle()
        app.setStyle(_app_style)  # the application owns it from here on
    app.setPalette(_palette(_current))
    app.setStyleSheet(_stylesheet(_current, _arrows(_current)))
    return _current


def mono_font() -> QFont:
    f = QFont("JetBrains Mono")
    f.setStyleHint(QFont.Monospace)
    f.setFamilies(["JetBrains Mono", "Cascadia Mono", "Consolas", "SF Mono", "DejaVu Sans Mono", "monospace"])
    return f
