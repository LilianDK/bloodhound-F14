"""Pixel-art bloodhound logo in cyan, drawn from a character grid."""

from __future__ import annotations

import base64
from collections.abc import Iterable

from bloodhound_f14 import theme

# Y = body (cyan), D = darker saddle, E = droopy ear, K = eye / nose, T = tail (first wag frame)
GRID = (
    ".................YYYY.....",
    "................YYYYYY....",
    "...............EYYYKYYYY..",
    "T..............EEYYYYYYYYK",
    "T..............EEYYYYYYYYY",
    ".T.............EEYYDYYYYD.",
    ".T............YEEYYYDYYD..",
    "..T..........YYEEYYYYYD...",
    "..Y.........YYYEEYYYY.....",
    "..YDDDDDDDDDDYYYEE........",
    "..YDDDDDDDDDDDYYY.........",
    "..YYDDDDDDDDDDYYY.........",
    "...YYYYYYYYYYYYYY.........",
    "...YYYYYYYYYYYYYY.........",
    "...YY.YY.....YY.YY........",
    "...YY.YY.....YY.YY........",
    "...YY.YY.....YY.YY........",
    "...YY.YY.....YY.YY........",
    "..YYY.YYY...YYY.YYY.......",
)
COLORS = {
    "Y": theme.CYAN,
    "D": theme.BLUE,
    "E": theme.NAVY_LINE,
    "K": theme.NAVY_DEEP,
    "T": theme.CYAN,
}
# Second wag frame: the tail swings up towards the back. (x, y) pixel positions.
TAIL_B = ((2, 7), (2, 6), (3, 5), (3, 4), (4, 3), (4, 2))
WAG = "2.4s"  # one cycle: a few quick wags, then a pause
# Panting: the tongue hangs out of the mouth and moves in and out.
TONGUE = theme.WHITE
TONGUE_SHORT = ((21, 8), (22, 8))
TONGUE_LONG = ((21, 8), (22, 8), (22, 9))
PANT = "0.5s"
# Drool: a drop forms at the tongue tip and falls to the ground.
DROOL = theme.ICE
DROOL_X, DROOL_FROM, DROOL_TO = 22, 10, 18
DROOL_CYCLE = "4s"

# ---- Poses for the header: sitting, and lying down asleep with floating "z"s -------------
SIT_GRID = (
    ".................YYYY.....",
    "................YYYYYY....",
    "...............EYYYKYYYY..",
    "...............EEYYYYYYYYK",
    "...............EEYYYYYYYYY",
    "...............EEYYDYYYYD.",
    "..............YEEYYYDYYD..",
    ".............YYEEYYYYYD...",
    "............YYYEEYYYY.....",
    "...........YYYYYEE........",
    "..........YDDDDYYY........",
    ".........YDDDDDYYY........",
    "........YDDDDDDYYY........",
    ".......YYDDDDDYYYY........",
    "......YYYYYYYYYY.YY.......",
    "......YYYYYYYYY..YY.......",
    "......YYYYYYYYY..YY.......",
    "TTT...YYYYYYY....YY.......",
    "..TYYYYYYYYYY...YYY.......",
)
SLEEP_GRID = (
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    "..................YYYY....",
    ".................YYYYYY...",
    "................EYYYYYYYY.",
    "................EEKKYYYYYK",
    "T...............EEYYYYYYYY",
    ".T.............YEEYYYYYYD.",
    "..T.YYYYYYYYYYYYEEYYYYD...",
    "..YYDDDDDDDDDDDYYEE.......",
    "..YDDDDDDDDDDDDDYYY.......",
    "..YYDDDDDDDDDDDYYYY.......",
    "...YYYYYYYYYYYYYYYYYYYY...",
    "..YYYYY.......YYYYYYYYY...",
)
Z_PIXELS = ((0, 0), (1, 0), (2, 0), (2, 1), (1, 2), (0, 3), (1, 3), (2, 3))  # a 3x4 "z"
Z_COLOR = theme.ICE
Z_SPOTS = ((26, 6), (29, 3), (32, 0))  # three z's rising up and to the right of the head


# ---- building blocks -------------------------------------------------------------------------
def _pixels(spots: Iterable[tuple[int, int]], pixel: int, color: str) -> str:
    """One square per (x, y) grid position."""
    return "".join(
        f'<rect x="{x * pixel}" y="{y * pixel}" width="{pixel}" height="{pixel}" fill="{color}"/>'
        for x, y in spots
    )


def _grid(grid: tuple[str, ...], pixel: int, letters: str = "YDEKT") -> str:
    """The pixels of a character grid, limited to some of its letters."""
    return "".join(
        _pixels([(x, y)], pixel, COLORS[c])
        for y, row in enumerate(grid)
        for x, c in enumerate(row)
        if c in letters
    )


def _svg(columns: int, pixel: int, content: str) -> str:
    """A crisp SVG as high as the grids and `columns` pixels wide."""
    width, height = columns * pixel, len(GRID) * pixel
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" shape-rendering="crispEdges">{content}</svg>'
    )


def _data_uri(svg: str) -> str:
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


# ---- animations ------------------------------------------------------------------------------
def _wag(frame: int) -> str:
    """Discrete opacity animation: the two tail frames alternate quickly, then rest."""
    a, b = ("1", "0") if frame == 0 else ("0", "1")
    values = f"{a};{b};{a};{b};{a};{b};{a};{a}"
    return (
        f'<animate attributeName="opacity" values="{values}" dur="{WAG}" '
        'calcMode="discrete" repeatCount="indefinite"/>'
    )


def _pant(pixel: int) -> str:
    """The tip of the tongue appears and disappears."""
    tip = _pixels([spot for spot in TONGUE_LONG if spot not in TONGUE_SHORT], pixel, TONGUE)
    return (
        f'<g opacity="0">{tip}<animate attributeName="opacity" values="0;1" '
        f'dur="{PANT}" calcMode="discrete" repeatCount="indefinite"/></g>'
    )


def _drool(pixel: int) -> str:
    """A drop that forms at the tongue, falls in pixel steps and vanishes."""
    steps = list(range(DROOL_FROM, DROOL_TO + 1))
    ys = ";".join(str(y * pixel) for y in [DROOL_FROM, DROOL_FROM, *steps])
    n = len(steps) + 1
    times = ";".join(["0", "0.5"] + [f"{0.5 + 0.4 * k / (n - 1):.3f}" for k in range(1, n)])
    return (
        f'<rect x="{DROOL_X * pixel}" y="{DROOL_FROM * pixel}" width="{pixel}" '
        f'height="{pixel}" fill="{DROOL}" opacity="0">'
        f'<animate attributeName="y" values="{ys}" keyTimes="{times}" dur="{DROOL_CYCLE}" '
        'calcMode="discrete" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;0.5;0.92" '
        f'dur="{DROOL_CYCLE}" calcMode="discrete" repeatCount="indefinite"/>'
        "</rect>"
    )


def _snore(pixel: int) -> str:
    """Three z's that float up one after another."""
    return "".join(
        f'<g opacity="0">{_pixels([(zx + x, zy + y) for x, y in Z_PIXELS], pixel, Z_COLOR)}'
        '<animate attributeName="opacity" values="0;1;1;0" '
        f'keyTimes="0;0.15;0.75;1" dur="3s" begin="{n}s" repeatCount="indefinite"/></g>'
        for n, (zx, zy) in enumerate(Z_SPOTS)
    )


# ---- images ----------------------------------------------------------------------------------
def logo_svg(pixel: int = 4, animated: bool = True) -> str:
    """The logo as a crisp SVG (one rect per pixel). The tail wags when `animated`."""
    body = _grid(GRID, pixel, letters="YDEK")
    tail = _grid(GRID, pixel, letters="T")
    tongue = _pixels(TONGUE_SHORT, pixel, TONGUE)
    if animated:
        tail_up = _pixels(TAIL_B, pixel, COLORS["T"])
        tails = f'<g>{tail}{_wag(0)}</g><g opacity="0">{tail_up}{_wag(1)}</g>'
        content = body + tails + tongue + _pant(pixel) + _drool(pixel)
    else:
        content = f"{body}<g>{tail}</g>{tongue}"
    return _svg(len(GRID[0]), pixel, content)


def pose_svg(pose: str, pixel: int = 4) -> str:
    """ "sit" or "sleep" (lying down, eyes closed, z's floating up one after another).
    Same canvas as logo_svg plus room on the right for the z's, so poses can be swapped."""
    dog = _grid(SIT_GRID, pixel) if pose == "sit" else _grid(SLEEP_GRID, pixel)
    return _svg(len(GRID[0]) + 10, pixel, dog + (_snore(pixel) if pose == "sleep" else ""))


def logo_data_uri(pixel: int = 4) -> str:
    """The animated logo as a data: URI for <img> tags."""
    return _data_uri(logo_svg(pixel))


def pose_data_uri(pose: str, pixel: int = 4) -> str:
    """A pose ("sit" or "sleep") as a data: URI for <img> tags."""
    return _data_uri(pose_svg(pose, pixel))
