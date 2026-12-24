"""Colours of the flow (no Qt): the liquid, the gas and the pipe, the same in the legend of the charts and in the
3D view, and those of the ground, the sea and the platform around the pipe in the 3D view.

The liquid is the brown of crude oil and the gas is nearly white, so the two stay apart in both themes and for
every colour-vision deficiency (at least 3:1, checked by ``tests/test_ui_flow_patterns.py``). A pattern is told by
its shape and its name, never by a colour of its own.
"""

from __future__ import annotations

from dataclasses import dataclass

from .tokens import DARK, LIGHT


@dataclass(frozen=True)
class FlowColors:
    liquid: str
    gas: str
    wall: str  # the pipe


FLOW: dict[str, FlowColors] = {
    DARK: FlowColors("#b8621f", "#f6efe4", "#9199a8"),
    LIGHT: FlowColors("#ad5a18", "#fdf7ec", "#616877"),
}


def flow_colors(theme: str) -> FlowColors:
    """The colours of ``theme`` (dark for an unknown name)."""
    return FLOW.get(theme, FLOW[DARK])


@dataclass(frozen=True)
class SceneColors:
    """What surrounds the pipe in the 3D view. Only the backdrop and the labels follow the theme: the rest is lit
    by the scene itself."""

    sky_top: str
    sky_bottom: str
    label: str  # the plate of a label and its text
    label_text: str
    water_top: str = "#66aecb"
    water_middle: str = "#24699a"
    water_deep: str = "#141a30"
    wave_light: str = "#a9cbdb"
    wave_dark: str = "#4c6f88"
    sand: str = "#c9c09c"
    sand_dark: str = "#8f8a72"
    #: from the sea bed down: sand, shale, sandstone, marl, limestone, salt, shale, reservoir, basement
    strata: tuple[str, ...] = ("#b9b08e", "#7b8286", "#c78c30", "#42597a", "#b4ad91", "#ece6ee", "#6b6d72", "#b87a2b",
                               "#2b2531")
    salt_shade: str = "#d3c0d4"
    grain: str = "#1d1512"  # between the grains of the reservoir
    rock: str = "#8d7b5f"
    casing_light: str = "#93b4bf"
    casing_dark: str = "#14343b"
    joint: str = "#a3c0c9"
    ring: str = "#a7a59b"
    glow: str = "#c4dcf2"  # the outline of the pipe
    hull: str = "#7e2a1e"
    hull_side: str = "#3b3f46"
    deck: str = "#6d5a48"
    modules: tuple[str, ...] = ("#e9e6da", "#d9a441", "#8f9aa3", "#c9672f")
    frame: str = "#e8b923"
    mooring: str = "#1d232c"


SCENE: dict[str, SceneColors] = {
    DARK: SceneColors("#23252f", "#0c1a30", "#14181f", "#f2f4f7"),
    LIGHT: SceneColors("#d5e0eb", "#f5f7fa", "#1d232c", "#f7f8fa"),
}


def scene_colors(theme: str) -> SceneColors:
    """The colours around the pipe in ``theme`` (dark for an unknown name)."""
    return SCENE.get(theme, SCENE[DARK])
