"""Theme tokens, the application style and the stylesheet's images (pytest-qt, offscreen).

Run: ``QT_QPA_PLATFORM=offscreen uv run --group ui --group dev pytest tools/tests/test_ui_theme.py``
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QSpinBox, QStyle  # noqa: E402

from marlim3_ui.ui import style, theme  # noqa: E402

BACKGROUNDS = ("bg", "surface", "raised", "sunken")
THEMES = (theme.DARK, theme.LIGHT)


def contrast(a: str, b: str) -> float:
    """WCAG 2.2 contrast ratio of two ``#rrggbb`` colours."""
    def luminance(colour: str) -> float:
        c = QColor(colour)
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in (c.redF(), c.greenF(), c.blueF())]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.fixture
def app(qapp):
    """The application with the dark theme at the default size; restored afterwards."""
    theme.apply(qapp, theme.DARK)
    yield qapp
    theme.apply(qapp, theme.DARK)


@pytest.mark.parametrize("name", THEMES)
def test_text_reaches_4_5_to_1_on_every_background(name):
    t = theme.tokens_for(name)
    for fg in ("text", "muted", "text_subtle"):
        for bg in BACKGROUNDS:
            assert contrast(getattr(t, fg), getattr(t, bg)) >= 4.5, f"{name}: {fg} on {bg}"
    assert contrast(t.accent_text, t.accent) >= 4.5, f"{name}: primary button text"
    assert contrast(t.text, t.selection) >= 4.5, f"{name}: selected text"


@pytest.mark.parametrize("name", THEMES)
def test_control_edges_focus_and_status_reach_3_to_1(name):
    t = theme.tokens_for(name)
    for fg in ("control_border", "accent", "success", "warning", "error", "info"):
        for bg in BACKGROUNDS:
            assert contrast(getattr(t, fg), getattr(t, bg)) >= 3.0, f"{name}: {fg} on {bg}"


def test_indicator_size_follows_the_font_size(app):
    sizes = {}
    for points in (8, 11.5, 20):
        theme.apply(app, theme.DARK, points)
        sizes[points] = theme.indicator_px()
        # Through the stylesheet wrapper: the AppStyle installed by apply() answers.
        assert app.style().pixelMetric(QStyle.PM_IndicatorWidth) == sizes[points]
        assert app.style().pixelMetric(QStyle.PM_ExclusiveIndicatorHeight) == sizes[points]
    assert sizes[8] == 12 and sizes[11.5] == 16 and sizes[20] > sizes[11.5]


def test_switching_themes_keeps_the_style_working(app):
    for name in (theme.LIGHT, theme.DARK, theme.LIGHT):
        assert theme.apply(app, name) is theme.tokens_for(name)
        assert app.style().pixelMetric(QStyle.PM_IndicatorWidth) == theme.indicator_px()


def test_indicator_colours_by_state(app):
    t = theme.tokens()
    on, enabled = QStyle.State_On, QStyle.State_Enabled
    assert style.indicator_colors(enabled | QStyle.State_Off) == (t.sunken, t.control_border, None)
    assert style.indicator_colors(enabled | QStyle.State_MouseOver)[1] == t.accent
    assert style.indicator_colors(enabled | on) == (t.accent, t.accent, t.accent_text)
    assert style.indicator_colors(enabled | QStyle.State_NoChange)[2] == t.accent_text
    assert style.indicator_colors(QStyle.State_Off) == (t.surface, t.border, None)
    assert style.indicator_colors(on) == (t.border_strong, t.border_strong, t.disabled)


def _colours(widget) -> dict[str, int]:
    """How many pixels of each colour ``widget`` shows (``#rrggbb``)."""
    image = widget.grab().toImage()
    counts: dict[str, int] = {}
    for y in range(image.height()):
        for x in range(image.width()):
            name = image.pixelColor(x, y).name()
            counts[name] = counts.get(name, 0) + 1
    return counts


@pytest.mark.parametrize("name", THEMES)
def test_checkboxes_are_drawn_from_the_tokens(app, qtbot, name):
    t = theme.apply(app, name)
    checked, unchecked = QCheckBox(), QCheckBox()
    checked.setChecked(True)
    for box in (checked, unchecked):
        qtbot.addWidget(box)
        box.resize(box.sizeHint())
    on, off = _colours(checked), _colours(unchecked)
    assert on.get(t.accent, 0) > 20, "accent fill"
    assert on.get(t.accent_text, 0) > 0, "check mark (state is never shown by colour alone)"
    assert off.get(t.control_border, 0) > 8, "visible edge"
    assert t.accent not in off


def _stylesheet_images(app) -> list[str]:
    return re.findall(r'url\("([^"]+)"\)', app.styleSheet())


@pytest.mark.parametrize("name", THEMES)
def test_arrows_are_themed_images(app, name):
    t = theme.apply(app, name)
    images = _stylesheet_images(app)
    assert images, "combo and spin boxes need arrow images"
    expected = {f"chevron-{d}-{c.lstrip('#')}.svg" for d in ("up", "down") for c in (t.muted, t.disabled)}
    assert {Path(p).name for p in images} == expected
    for path in images:
        assert Path(path).is_file()
        assert QSvgRenderer(path).isValid()


def _arrow_pixels(widget, background: str, width: int) -> int:
    """Pixels in the ``width`` px at the right of ``widget`` (inside its border) that differ from ``background``."""
    image = widget.grab().toImage()
    bg = QColor(background)
    count = 0
    for y in range(3, image.height() - 3):
        for x in range(image.width() - width, image.width() - 3):
            c = image.pixelColor(x, y)
            if abs(c.red() - bg.red()) + abs(c.green() - bg.green()) + abs(c.blue() - bg.blue()) > 60:
                count += 1
    return count


def test_arrows_are_drawn_from_a_folder_with_spaces(app, qtbot, tmp_path, monkeypatch):
    folder = tmp_path / "Marlim3 UI" / "theme"
    folder.mkdir(parents=True)
    monkeypatch.setattr(theme, "_image_folder", folder)
    t = theme.apply(app, theme.DARK)
    assert all(Path(p).parent == folder for p in _stylesheet_images(app))
    combo, spin = QComboBox(), QSpinBox()
    combo.addItems(["", "b"])
    for w in (combo, spin):
        qtbot.addWidget(w)
        w.resize(160, w.sizeHint().height())
        w.show()
    qtbot.waitExposed(spin)
    assert _arrow_pixels(combo, t.sunken, theme._px(20)) > 5
    assert _arrow_pixels(spin, t.sunken, theme._px(18)) > 5


def test_a_damaged_image_is_rewritten(app, tmp_path, monkeypatch):
    monkeypatch.setattr(theme, "_image_folder", tmp_path)
    t = theme.apply(app, theme.DARK)
    path = tmp_path / f"chevron-down-{t.muted.lstrip('#')}.svg"
    path.write_text("<svg", encoding="utf-8")
    theme.apply(app, theme.DARK)
    assert path.read_text(encoding="utf-8") == theme.chevron_svg("down", t.muted)
    assert not list(tmp_path.glob("*.part"))


def test_the_stylesheet_survives_an_unwritable_folder(app, tmp_path, monkeypatch, caplog):
    blocked = tmp_path / "file"
    blocked.write_text("not a folder", encoding="utf-8")
    monkeypatch.setattr(theme, "image_folder", lambda: blocked)
    with caplog.at_level("WARNING", logger="marlim3_ui"):
        theme.apply(app, theme.LIGHT)
    assert "could not write the theme image" in caplog.text
    assert QApplication.instance().styleSheet()
