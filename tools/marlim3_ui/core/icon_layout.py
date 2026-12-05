"""De-overlapping of fixed-size icons in screen space (spec §6.4).

Icons near each other are pushed diagonally at 45° (right and up on screen)
until each overlaps every already-placed icon by at most ``MAX_OVERLAP`` of a
square's area. Physical coordinates never change, only the drawn position.
"""

from __future__ import annotations

import math

ICON_SIZE = 30.0
MAX_OVERLAP = 0.10


def overlap_area(dx: float, dy: float, size: float = ICON_SIZE) -> float:
    return max(0.0, size - abs(dx)) * max(0.0, size - abs(dy))


def layout(points: list[tuple[float, float]], size: float = ICON_SIZE,
           max_overlap: float = MAX_OVERLAP) -> list[tuple[float, float]]:
    """Return screen positions (pixel coordinates, y grows downward).

    ``points`` are icon centres in pixels, in drawing order.
    """
    step = size * (1 - math.sqrt(max_overlap))
    limit = max_overlap * size * size
    placed: list[tuple[float, float]] = []
    for x, y in points:
        offset = 0.0
        # Each placed icon blocks an interval of the diagonal shorter than
        # 2·size·(1-√overlap) = 2 steps, so 3 steps per icon always suffice.
        for _ in range(3 * len(placed) + 3):
            px, py = x + offset, y - offset
            if all(overlap_area(px - qx, py - qy, size) <= limit + 1e-9 for qx, qy in placed):
                break
            offset += step
        placed.append((x + offset, y - offset))
    return placed
