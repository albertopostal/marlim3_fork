"""Design tokens and Qt styling. Dark is the default theme.

Layout follows one spacing scale (4 / 8 / 12 / 16 px, see ``SPACE``). Panels
are told apart by background tone (``bg`` behind, ``surface`` for panels,
``raised`` for cards), with hairline separators only where content meets.
Every focusable control shows an accent-coloured focus ring.

Every colour used by the widgets and plots comes from ``tokens()`` so a
theme switch restyles everything consistently. Status colours are always
paired with a symbol and text (never colour alone).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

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
    text: str
    muted: str
    faint: str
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
    border="#2a2f39", border_strong="#3a4150",
    text="#e4e7ed", muted="#9199a8", faint="#646c7b",
    accent="#5b9cff", accent_text="#0b1220", selection="#24406e",
    production="#4f9dff", service="#f2c14e",
    success="#46c07a", warning="#e5b647", error="#f2665c", info="#64b0ff", neutral="#8f98a8",
    grid="#262b34",
)

_LIGHT = Tokens(
    name=LIGHT,
    bg="#f4f5f7", surface="#ffffff", raised="#eef0f3", sunken="#e7e9ee",
    border="#d8dce3", border_strong="#c2c8d2",
    text="#1b2130", muted="#586173", faint="#8a92a1",
    accent="#2563eb", accent_text="#ffffff", selection="#cfe0ff",
    production="#1f6feb", service="#b7791f",
    success="#1a7f37", warning="#9a6700", error="#cf222e", info="#0969da", neutral="#5f6b7c",
    grid="#e6e8ec",
)

_current = _DARK


def tokens() -> Tokens:
    return _current


def _palette(t: Tokens) -> QPalette:
    p = QPalette()
    c = QColor
    p.setColor(QPalette.Window, c(t.bg))
    p.setColor(QPalette.WindowText, c(t.text))
    p.setColor(QPalette.Base, c(t.surface))
    p.setColor(QPalette.AlternateBase, c(t.raised))
    p.setColor(QPalette.ToolTipBase, c(t.raised))
    p.setColor(QPalette.ToolTipText, c(t.text))
    p.setColor(QPalette.PlaceholderText, c(t.faint))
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
        p.setColor(QPalette.Disabled, role, c(t.faint))
    return p


BASE_POINTS = 9.5  # stylesheet pixel sizes are designed for this size
MIN_SYSTEM_POINTS = 9.5  # a smaller system font is raised to this
DEFAULT_EXTRA = 2.0  # the default interface font is 2 points above the system one
FONT_MIN, FONT_MAX = 8, 24
FONT_SIZES = (8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22, 24)
_system_points: float | None = None
_points: float = BASE_POINTS


def _px(n: int) -> int:
    """Pixel sizes in the stylesheet follow the chosen font size."""
    return round(n * _points / BASE_POINTS)


def _stylesheet(t: Tokens) -> str:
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
QMenu::item:disabled {{ color: {t.faint}; }}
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
QPushButton:disabled, QToolButton:disabled {{ color: {t.faint}; border-color: {t.border}; background: {t.surface}; }}
QPushButton:focus, QToolButton:focus {{ outline: none; border-color: {t.accent}; }}
QPushButton[role="primary"] {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; font-weight: 600; }}
QPushButton[role="primary"]:disabled {{ background: {t.raised}; color: {t.faint}; border-color: {t.border}; }}
QPushButton[role="danger"] {{ color: {t.error}; }}
QToolButton[role="ghost"] {{ background: transparent; border: 1px solid transparent; padding: 2px 6px; color: {t.muted}; }}
QToolButton[role="ghost"]:hover {{ color: {t.text}; border-color: {t.border_strong}; }}
QToolButton[role="ghost"]:focus {{ border-color: {t.accent}; }}
QToolButton[role="ghost"]:disabled {{ color: {t.faint}; border-color: transparent; background: transparent; }}

QLineEdit {{ background: {t.sunken}; border: 1px solid {t.border}; border-radius: 6px; padding: 5px 8px;
             selection-background-color: {t.selection}; }}
QLineEdit:focus {{ border-color: {t.accent}; }}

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
QScrollBar::handle:hover {{ background: {t.faint}; }}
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

QToolButton#tabClose {{ background: transparent; border: none; border-radius: 4px; color: {t.faint};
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

QToolButton#panelToggle {{ background: transparent; color: {t.faint}; border: 1px solid transparent;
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
    global _current, _system_points, _points
    if _system_points is None:
        _system_points = app.font().pointSizeF()
    _current = _LIGHT if name == LIGHT else _DARK
    _points = font_points(font_size)
    font = app.font()
    font.setPointSizeF(_points)
    app.setFont(font)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_palette(_current))
    app.setStyleSheet(_stylesheet(_current))
    return _current


def mono_font() -> QFont:
    f = QFont("JetBrains Mono")
    f.setStyleHint(QFont.Monospace)
    f.setFamilies(["JetBrains Mono", "Cascadia Mono", "Consolas", "SF Mono", "DejaVu Sans Mono", "monospace"])
    return f
