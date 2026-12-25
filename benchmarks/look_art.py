"""
The drawings of the eight looks with a place of their own (DECISIONS.md D349): the scene in Today's header, the
quiet sky in every other page's, the faint marks a page's whole ground lies on, and the corner of Today's next
step.

    python benchmarks/look_art.py [folder]

Thirty-two SVG files in src/cps/web/static/themes/, four a look. The seeds are fixed, so a second run writes the
same files. A header is a tile of 1200 by 300, its middle on the page's middle: a phone shows 393 of it, a laptop
about a thousand. Today writes a title and one button on its header, always in the same places, and what the scene
draws stands clear of them at every width (`WORDS`). The other pages write whole lines there: their sky is the
light, the hills or the sea of the scene and pale marks, with nothing a word could be lost on. A ground or a sea
fades out before the tile ends, so that no edge shows.
"""

from __future__ import annotations

import math
import random
import sys
from collections.abc import Callable
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/cps/web/static/themes"
WIDE, HIGH = 1200, 300
# Where Today writes on its header, from 360 to 1920 px wide: the title and the date, on a phone its bar and
# "Edit Today" under it, on a laptop "Edit Today" at the right. Measured in Chromium, with a little room around.
WORDS = (
    (112, 50, 656, 148),
    (866, 76, 1200, 106),
    (0, 50, 166, 148),
    (400, 0, 800, 47),
    (656, 112, 690, 142),
)


def n(value: float) -> str:
    """A number as short as it can be written."""
    text = f"{value:.1f}".removesuffix(".0")
    return text.replace("0.", ".", 1) if text.startswith(("0.", "-0.")) else text


def clear(x: float, y: float, r: float) -> bool:
    """Whether a mark this large is off a page's words, wherever its tile falls."""
    return all(not (a - r < x < c + r and b - r < y < d + r) for a, b, c, d in WORDS)


def scatter(
    seed: int,
    count: int,
    box: tuple[float, float, float, float],
    gap: float,
    size: tuple[float, float],
    words: bool = True,
) -> list[tuple[float, float, float, random.Random]]:
    """Places for `count` marks, none nearer than `gap` to another, and off the words where `words` says so."""
    rng, found = random.Random(seed), []
    for _ in range(count * 60):
        x, y, r = rng.uniform(box[0], box[2]), rng.uniform(box[1], box[3]), rng.uniform(*size)
        if (not words or clear(x, y, r)) and all(math.hypot(x - a, y - b) > gap for a, b, *_ in found):
            found.append((x, y, r, rng))
        if len(found) == count:
            break
    return found


def picture(width: int, height: int, body: str, defs: str = "") -> str:
    head = f"<defs>{defs}</defs>" if defs else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'fill="none" stroke-linecap="round" stroke-linejoin="round">{head}{body}</svg>\n'
    )


def at(x: float, y: float, turn: float, size: float, body: str) -> str:
    return f'<g transform="translate({n(x)} {n(y)}) rotate({n(turn)}) scale({size:.2f})">{body}</g>'


def fading(key: str, colour: str, strong: float, top: float, bottom: float) -> str:
    """A colour that thins out downwards, from `top` to nothing at `bottom`."""
    return (
        f'<linearGradient id="{key}" gradientUnits="userSpaceOnUse" x1="0" y1="{n(top)}" x2="0" y2="{n(bottom)}">'
        f'<stop stop-color="{colour}" stop-opacity="{strong}"/><stop offset=".45" stop-color="{colour}" '
        f'stop-opacity="{strong * 0.8:.2f}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient>'
    )


def rolling(seed: int, y: float, tall: float, step: int) -> str:
    """Hills or a swell across the tile, its two ends meeting."""
    rng = random.Random(seed)
    tops = [y + rng.uniform(-tall, tall) for _ in range(WIDE // step)]
    tops.append(tops[0])
    line = f"M0 {HIGH}V{n(tops[0])}"
    for i in range(1, len(tops)):
        a, b = (i - 1) * step, i * step
        line += f"C{n(a + step / 2)} {n(tops[i - 1])} {n(b - step / 2)} {n(tops[i])} {b} {n(tops[i])}"
    return line + f"V{HIGH}Z"


def ridge(seed: int, y: float, tall: float, step: int) -> str:
    """A line of peaks across the tile, its two ends meeting."""
    rng = random.Random(seed)
    tops = [y + rng.uniform(-tall, tall) for _ in range(WIDE // step)]
    tops.append(tops[0])
    return (
        f"M0 {HIGH}V{n(tops[0])}"
        + "".join(f"L{i * step} {n(t)}" for i, t in enumerate(tops) if i)
        + f"V{HIGH}Z"
    )


def dots(
    seed: int, count: int, colour: str, low: float, box: tuple[float, float, float, float], gap: float
) -> str:
    """Round marks of a few sizes, those of a size in one path: a dot is a line of no length."""
    sizes: dict[str, list[str]] = {}
    for x, y, r, _rng in scatter(seed, count, box, gap, (0.5, 1.5), words=False):
        r = min(r, 0.8) if not clear(x, y, 0) else r
        sizes.setdefault(n(round(r * 4) / 2), []).append(f"M{n(x)} {n(y)}h.01")
    return "".join(
        f'<path stroke="{colour}" stroke-opacity="{min(1, low + float(size) / 5):.2f}" stroke-width="{size}" d="{"".join(marks)}"/>'
        for size, marks in sorted(sizes.items())
    )


# -- the marks -------------------------------------------------------------------------------------------------


def petal(x: float, y: float, r: float, turn: float, colour: str, seen: float) -> str:
    shape = (
        f'<path fill="{colour}" fill-opacity="{seen}" d="M0-10C6-6 7 4 1.6 10L0 7.6-1.6 10C-7 4-6-6 0-10Z"/>'
    )
    return at(x, y, turn, r / 10, shape)


def blossom(x: float, y: float, r: float, turn: float, colour: str, deep: str) -> str:
    five = "".join(
        f'<path transform="rotate({72 * k})" d="M0 0C-5.4-2.6-6-8.8-1.5-10.4L0-8.9 1.5-10.4C6-8.8 5.4-2.6 0 0Z"/>'
        for k in range(5)
    )
    threads = "".join(f'<path transform="rotate({72 * k + 36})" d="M0-1V-4.6"/>' for k in range(5))
    return at(
        x, y, turn, r / 10,
        f'<g fill="{colour}">{five}</g><g stroke="{deep}" stroke-width=".8">{threads}</g><circle r="1.7" fill="{deep}"/>',
    )  # fmt: skip


def leaf(x: float, y: float, r: float, turn: float, colour: str, vein: str, seen: float) -> str:
    return at(
        x, y, turn, r / 10,
        f'<path fill="{colour}" fill-opacity="{seen}" d="M0-11C7-6 7 5 0 11-7 5-7-6 0-11Z"/>'
        f'<path stroke="{vein}" stroke-opacity=".7" stroke-width=".9" d="M0-8V11M0-2 3.4-5M0 3 3.8 0M0-2-3.4-5M0 3-3.8 0"/>',
    )  # fmt: skip


def boat(x: float, y: float, size: float, sail: str, second: str, hull: str) -> str:
    return at(
        x, y, 0, size,
        f'<path fill="{sail}" d="M1.5-27C11-19 15-9 15 0H1.5Z"/><path fill="{second}" d="M-1.5-23C-8-15-10.5-7-10.5 0H-1.5Z"/>'
        f'<path stroke="{hull}" stroke-width="1.6" d="M0-29V3"/><path fill="{hull}" d="M-16 3H19C17 9 13 11.4 8.6 11.4H-7.4C-12 11.4-15 8.4-16 3Z"/>',
    )  # fmt: skip


def bean(x: float, y: float, r: float, turn: float, colour: str, seam: str, seen: float) -> str:
    return at(
        x, y, turn, r / 10,
        f'<ellipse rx="6.8" ry="10" fill="{colour}" fill-opacity="{seen}"/>'
        f'<path stroke="{seam}" stroke-opacity=".85" stroke-width="1.6" d="M0-9C3.4-4-3.4 4 0 9"/>',
    )  # fmt: skip


def cup(x: float, y: float, size: float, china: str = "#fffaf2", under: str = "#a87447") -> str:
    return at(
        x, y, 0, size,
        f'<ellipse cy="25" rx="40" ry="5.4" fill="{under}" fill-opacity=".35"/><path fill="{china}" d="M-34 21C-34 26 34 26 34 21Z"/>'
        f'<path stroke="{china}" stroke-width="6" d="M25-9C42-12 42 11 20 10"/>'
        f'<path fill="{china}" d="M-28-18H28C28 8 19 20 0 20S-28 8-28-18Z"/><path fill="#7a4419" d="M-24-18H24C22-12.4 12-10.4 0-10.4S-22-12.4-24-18Z"/>'
        '<path fill="#c98b56" d="M-9-16.6C-5-12.6 5-12.6 9-16.6Z"/>'
        f'<path stroke="{china}" stroke-opacity=".95" stroke-width="3" d="M-9-27C-14-35-4-40-9-49M7-27C2-35 12-40 7-49"/>',
    )  # fmt: skip


def flake(x: float, y: float, r: float, turn: float, colour: str, seen: float, wide: float) -> str:
    arm = (
        f"M0 0V-{n(r)}M0-{n(r * 0.6)}L-{n(r * 0.28)}-{n(r * 0.88)}M0-{n(r * 0.6)}L{n(r * 0.28)}-{n(r * 0.88)}"
    )
    six = "".join(f'<path transform="rotate({60 * k})" d="{arm}"/>' for k in range(6))
    return (
        f'<g transform="translate({n(x)} {n(y)}) rotate({n(turn)})" stroke="{colour}" stroke-opacity="{seen}" '
        f'stroke-width="{wide}">{six}</g>'
    )


def fir(x: float, y: float, size: float, colour: str, snow: str = "") -> str:
    white = (
        f'<path fill="{snow}" d="M0-46 7-33C3-30.6-3-30.6-7-33ZM-9-25C-3-21.4 3-21.4 9-25L11.4-20.6C4-17-4-17-11.4-20.6Z"/>'
        if snow
        else ""
    )
    return at(
        x, y, 0, size,
        f'<rect x="-2.6" y="-4" width="5.2" height="8" rx="1" fill="#7b5a44"/><path fill="{colour}" d="M0-46 14-22H8L20-3H-20L-8-22H-14Z"/>{white}',
    )  # fmt: skip


def snowman(x: float, y: float, size: float) -> str:
    return at(
        x, y, 0, size,
        '<path stroke="#7b5a44" stroke-width="2.2" d="M-15-26-28-34M-24-32-27-28M15-26 28-35M24-33 28-29"/>'
        '<circle cy="-13" r="18" fill="#ffffff" stroke="#9cc3da" stroke-width="1.4"/><circle cy="-41" r="13" fill="#ffffff" stroke="#9cc3da" stroke-width="1.4"/>'
        '<path fill="#c8403a" d="M-11.6-33C-6-28.4 6-28.4 11.6-33L13-28.6C6-23.6-6-23.6-13-28.6ZM5-27.6 12-29 13.6-15.4 7.4-14.8Z"/>'
        '<path fill="#22384a" d="M-9-52H9V-66C9-68-9-68-9-66ZM-15-53H15V-50H-15Z"/><path fill="#c8403a" d="M-9-56H9V-52H-9Z"/>'
        '<path fill="#f0862e" d="M0-41 12-38.4 0-37Z"/><g fill="#22384a"><circle cx="-4.6" cy="-44" r="1.5"/><circle cx="4.6" cy="-44" r="1.5"/><circle cy="-18" r="1.5"/><circle cy="-10" r="1.5"/></g>',
    )  # fmt: skip


def jelly(x: float, y: float, size: float, colour: str, glow: str) -> str:
    return at(
        x, y, 0, size,
        f'<circle r="36" fill="url(#{glow})"/><g stroke="{colour}" stroke-opacity=".75" stroke-width="1.8"><path d="M-12 7C-16 19-8 25-12 39M-4 7C-8 21 2 29-3 45M5 7C10 21 0 27 6 43M12 7C16 17 9 25 14 35"/></g>'
        f'<path fill="{colour}" d="M-18 4C-18-12-10-20 0-20S18-12 18 4C12 8 8 2 4 6 0 9-4 2-8 6-12 9-14 4-18 4Z"/>'
        '<path stroke="#ffffff" stroke-opacity=".55" stroke-width="2" d="M-11-3C-10-9-7-13-2-14.6"/><g fill="#0b2331"><circle cx="-4.6" cy="-4" r="1.5"/><circle cx="4.6" cy="-4" r="1.5"/></g><path stroke="#0b2331" stroke-width="1.3" d="M-2.4-.6C-1 .8 1 .8 2.4-.6"/>',
    )  # fmt: skip


def fish(x: float, y: float, size: float, colour: str, seen: float) -> str:
    return at(
        x,
        y,
        0,
        size,
        f'<path fill="{colour}" fill-opacity="{seen}" d="M-9 0C-4-5.4 4-5.4 8.4-1L14-4.6V4.6L8.4 1C4 5.4-4 5.4-9 0Z"/>',
    )


def weed(x: float, y: float, tall: float, colour: str, wide: float) -> str:
    return f'<path stroke="{colour}" stroke-width="{n(wide)}" d="M{n(x)} {n(y)}C{n(x - 9)} {n(y - tall * 0.3)} {n(x + 9)} {n(y - tall * 0.6)} {n(x)} {n(y - tall)}"/>'


def palm(x: float, y: float, size: float, colour: str) -> str:
    return at(
        x, y, 0, size,
        f'<g stroke="{colour}"><path stroke-width="5" d="M0 2C-4-26 1-50 8-72"/><path stroke-width="6" d="M8-72C-6-86-22-86-33-75M8-72C-3-92-18-99-31-95M8-72C10-91 23-100 37-98M8-72C23-84 38-82 47-69M8-72C-5-70-18-61-22-50M8-72C21-68 32-59 36-48"/></g>',
    )  # fmt: skip


def tent(x: float, y: float, size: float) -> str:
    return at(
        x, y, 0, size,
        '<ellipse cy="1" rx="46" ry="8" fill="#ffcf7a" fill-opacity=".22"/><path fill="#e88b45" d="M0-31 33 0H-33Z"/><path fill="#ffd98e" d="M0-31 10 0H-10Z"/><path stroke="#8a4a22" stroke-width="1.6" d="M0-31V0"/>',
    )  # fmt: skip


# -- the looks -------------------------------------------------------------------------------------------------

Drawn = tuple[str, str, str, str]  # Today's scene, the other pages' sky, the ground, the corner of a card


def drawn(
    scene: str, quiet: str, ground: str, corner: str, defs: str = "", calm: str = "", near: str = ""
) -> Drawn:
    return (
        picture(WIDE, HIGH, scene, defs), picture(WIDE, HIGH, quiet, calm or defs),
        picture(640, 820, ground), picture(240, 130, corner, near),
    )  # fmt: skip


def bands(*those: tuple[str, str, float, float, float]) -> str:
    return "".join(fading(*band) for band in those)


def sakura() -> Drawn:
    colours = ("#f08fb0", "#f7b3c8", "#ffffff", "#e9799f")
    fall = "".join(
        petal(x, y, r, rng.uniform(0, 360), rng.choice(colours), round(rng.uniform(0.5, 0.95), 2))
        for x, y, r, rng in scatter(4, 40, (14, 8, 1186, 214), 60, (4.5, 9.5))
    )
    branch = (
        '<g stroke="#8a4a56" stroke-opacity=".8"><path stroke-width="4.6" d="M862 22C842 54 812 62 782 72"/>'
        '<path stroke-width="3" d="M784 71C754 82 734 80 706 104 694 114 684 114 672 126"/>'
        '<path stroke-width="1.9" d="M742 84C738 98 730 106 722 118M790 69C784 86 782 94 776 106M812 60C822 74 826 82 828 96"/></g>'
    )
    flowers = "".join(
        blossom(x, y, r, turn, colour, "#c2476f")
        for x, y, r, turn, colour in (
            (672, 126, 12.5, 10, "#f7a8c1"), (697, 108, 10, 40, "#fbd3df"), (721, 122, 13.5, 0, "#f9b9cd"), (722, 88, 9, 20, "#fbd3df"),
            (748, 80, 12, 50, "#f7a8c1"), (775, 108, 13, 15, "#f9b9cd"), (786, 70, 10, 30, "#fbd3df"), (829, 100, 11, 5, "#f7a8c1"), (822, 56, 11, 60, "#f9b9cd"),
        )
    )  # fmt: skip
    ground = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#e9799f", 0.17)
        for x, y, r, rng in scatter(41, 30, (12, 250, 628, 808), 88, (3, 5), words=False)
    )
    corner = (
        '<g stroke="#8a4a56" stroke-opacity=".75"><path stroke-width="4" d="M246 104C222 96 206 104 184 92"/><path stroke-width="2.4" d="M185 92C170 84 160 92 146 88M214 100C208 84 212 74 204 62"/></g>'
        + "".join(
            blossom(x, y, r, turn, colour, "#c2476f")
            for x, y, r, turn, colour in ((146, 88, 9, 0, "#fbd3df"), (182, 90, 13, 20, "#f7a8c1"), (204, 60, 12, 45, "#f9b9cd"), (216, 104, 15, 10, "#fbd3df"), (232, 78, 9, 0, "#f7a8c1"))
        )
        + petal(166, 114, 6, 70, "#f08fb0", 0.8) + petal(120, 108, 5, 130, "#f7b3c8", 0.9)
    )  # fmt: skip
    pale = "".join(
        petal(
            x, y, r, rng.uniform(0, 360), rng.choice(("#ffffff", "#fde3ea")), round(rng.uniform(0.6, 0.9), 2)
        )
        for x, y, r, rng in scatter(24, 34, (14, 8, 1186, 214), 74, (4, 8.5), words=False)
    )
    return drawn(fall + branch + flowers, pale, ground, corner)


def riviera() -> Drawn:
    defs = bands(
        ("a", "#c3edee", 0.95, 118, 250), ("b", "#8fd3d8", 0.85, 134, 268), ("c", "#5fb7c1", 0.6, 156, 288)
    )
    calm = bands(
        ("a", "#e0f6f6", 0.95, 118, 250), ("b", "#c4eaec", 0.85, 134, 268), ("c", "#b3e2e5", 0.7, 156, 288)
    )
    sun = '<circle cx="716" cy="98" r="42" fill="#ffd9a0" fill-opacity=".5"/><circle cx="716" cy="98" r="27" fill="#ffbd70"/>'
    sea = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, 3.5, 100)}"/>'
        for key, seed, y in (("a", 8, 122), ("b", 9, 138), ("c", 10, 160))
    )
    light = '<path stroke="#fff4dc" stroke-opacity=".9" stroke-width="2" d="M700 129H732M706 135H726M711 141H721"/>'
    boats = boat(766, 132, 0.86, "#ff8a66", "#fff4e4", "#7a4b32") + boat(
        890, 142, 1.05, "#fff4e4", "#ffb199", "#7a4b32"
    )
    gulls = "".join(
        f'<path stroke="#3c6d78" stroke-opacity=".7" stroke-width="1.7" d="M{x} {y}q{s}-{s * 1.1:.1f} {2 * s} 0q{s}-{s * 1.1:.1f} {2 * s} 0"/>'
        for x, y, s in ((668, 66, 4), (690, 58, 3), (846, 72, 4), (870, 62, 3))
    )
    ground = "".join(
        f'<path stroke="#0b6477" stroke-opacity=".11" stroke-width="1.6" d="M{n(x)} {n(y)}q8-7 16 0t16 0"/>'
        for x, y, _r, _rng in scatter(42, 26, (10, 250, 596, 808), 98, (1, 2), words=False)
    )
    corner = (
        '<path fill="#8fd3d8" fill-opacity=".55" d="M96 130C112 112 128 118 144 110S178 104 196 108 226 100 240 104V130Z"/><path fill="#5fb7c1" fill-opacity=".5" d="M76 130C100 120 122 126 146 120S206 122 240 116V130Z"/>'
        + boat(200, 102, 1.55, "#ff8a66", "#ffe3c4", "#7a4b32")
    )
    return drawn(sun + sea + light + gulls + boats, sea, ground, corner, defs, calm)


def matcha() -> Drawn:
    defs = bands(
        ("a", "#d8e6b4", 1, 112, 236), ("b", "#b7cf88", 0.95, 128, 262), ("c", "#97b663", 0.85, 150, 290)
    )
    calm = bands(
        ("a", "#eaf3d3", 1, 112, 236), ("b", "#dce9bb", 0.95, 128, 262), ("c", "#d2e2ab", 0.85, 150, 290)
    )
    sun = '<circle cx="736" cy="86" r="31" fill="#fff3c4" fill-opacity=".95"/>'
    fields = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, tall, 150)}"/>'
        for key, seed, y, tall in (("a", 6, 120, 11), ("b", 14, 142, 11), ("c", 15, 172, 9))
    )
    leaves = "".join(
        leaf(x, y, r, rng.uniform(-80, 80), rng.choice(("#7ea043", "#a5c26a", "#5f8330")), "#f4f9e4", 0.85)
        for x, y, r, rng in scatter(23, 22, (14, 10, 1186, 150), 84, (6, 11))
    )
    ground = "".join(
        leaf(x, y, r, rng.uniform(0, 360), "#5f8330", "#fbfcf6", 0.14)
        for x, y, r, rng in scatter(43, 25, (14, 250, 626, 806), 98, (5, 7), words=False)
    )
    corner = (
        '<path stroke="#6f9038" stroke-width="2.6" d="M246 124C214 118 190 96 172 60"/>'
        + "".join(
            leaf(x, y, r, turn, colour, "#eef5d8", 0.95)
            for x, y, r, turn, colour in ((168, 44, 17, -14, "#8fb14f"), (161, 76, 14, -72, "#a5c26a"), (197, 74, 15, 48, "#7ea043"), (184, 104, 15, -84, "#7ea043"), (222, 98, 16, 30, "#a5c26a"))
        )
    )  # fmt: skip
    pale = "".join(
        leaf(x, y, r, rng.uniform(-80, 80), "#eef5d8", "#cddbab", 0.85)
        for x, y, r, rng in scatter(26, 26, (14, 10, 1186, 120), 84, (6, 10), words=False)
    )
    return drawn(sun + fields + leaves, fields + pale, ground, corner, defs, calm)


def cafe() -> Drawn:
    rings = "".join(
        f'<circle cx="{x}" cy="{y}" r="{r}" stroke="#a87447" stroke-opacity="{seen}" stroke-width="{wide}"{gap}/>'
        for x, y, r, wide, seen, gap in (
            (838, 96, 36, 6, 0.26, ' stroke-dasharray="176 26 12 14"'), (842, 98, 30, 1.6, 0.22, ""), (1040, 146, 44, 7, 0.2, ' stroke-dasharray="210 40 20 12"'),
        )
    )  # fmt: skip
    beans = "".join(
        bean(
            x,
            y,
            r,
            rng.uniform(0, 360),
            rng.choice(("#8a5a33", "#a87447", "#6d4525")),
            "#fcf3e6",
            round(rng.uniform(0.55, 0.9), 2),
        )
        for x, y, r, rng in scatter(12, 34, (16, 12, 1184, 220), 68, (6.5, 11))
        if math.hypot(x - 730, y - 100) > 62
    )
    ground = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#7a4419", "#fdfaf5", 0.11)
        for x, y, r, rng in scatter(44, 23, (14, 250, 626, 806), 102, (5, 7), words=False)
    )
    corner = (
        cup(186, 92, 1.12, "#dcb184", "#a87447")
        + bean(120, 112, 9, 60, "#8a5a33", "#fcf3e6", 0.9)
        + bean(136, 119, 8, 10, "#a87447", "#fcf3e6", 0.9)
        + bean(228, 116, 8, 100, "#6d4525", "#fcf3e6", 0.9)
    )
    pale = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#fbeeda", "#dcc3a3", 0.8)
        for x, y, r, rng in scatter(32, 30, (16, 12, 1184, 190), 78, (6, 9.5), words=False)
    )
    return drawn(rings + beans + cup(730, 112, 0.95), pale, ground, corner)


def snow() -> Drawn:
    defs = fading("a", "#ffffff", 0.8, 118, 262) + fading("b", "#ffffff", 0.98, 138, 292)
    hill, bank = (
        f'<path fill="url(#a)" d="{rolling(9, 126, 9, 150)}"/>',
        f'<path fill="url(#b)" d="{rolling(19, 148, 6, 150)}"/>',
    )
    far = "".join(
        fir(x, y, size, "#5f9bb3", "#ffffff")
        for x, y, size in ((694, 134, 0.62), (712, 131, 0.8), (846, 133, 0.72), (990, 134, 0.7))
    )
    near = "".join(
        fir(x, y, size, "#2f6b80", "#ffffff")
        for x, y, size in ((752, 146, 1.02), (780, 150, 0.74), (872, 148, 0.92), (1020, 150, 1))
    )
    falling = dots(29, 90, "#ffffff", 0.5, (6, 6, 1194, 236), 32) + "".join(
        flake(x, y, r, rng.uniform(0, 60), "#ffffff", 0.95, 1.5)
        for x, y, r, rng in scatter(39, 17, (18, 12, 1182, 104), 92, (6, 12))
    )
    ground = "".join(
        flake(x, y, r, rng.uniform(0, 60), "#22587a", 0.13, 1.1)
        for x, y, r, rng in scatter(45, 24, (14, 250, 626, 806), 100, (6, 9.5), words=False)
    )
    corner = (
        '<path fill="#e4f1f9" d="M72 130C104 108 140 116 168 108S220 112 240 106V130Z"/>'
        + fir(148, 116, 1.05, "#4a8799", "#ffffff") + fir(226, 116, 1.5, "#2f6b80", "#ffffff") + snowman(188, 121, 1.02)
        + flake(116, 76, 7, 10, "#9cc3da", 0.9, 1.4) + flake(168, 44, 6, 30, "#9cc3da", 0.9, 1.3)
    )  # fmt: skip
    return drawn(hill + far + bank + near + falling, hill + bank + falling, ground, corner, defs)


def aurora() -> Drawn:
    def lit(key: str, colour: str, strong: float) -> str:
        return (
            f'<linearGradient id="{key}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{colour}" stop-opacity="0"/>'
            f'<stop offset=".62" stop-color="{colour}" stop-opacity="{strong}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient>'
        )

    # Dimmer where a page writes its title, brighter beside it.
    def veil(*stops: tuple[float, float]) -> str:
        seen = "".join(f'<stop offset="{o}" stop-color="#fff" stop-opacity="{s}"/>' for o, s in stops)
        return (
            lit("g", "#4fe3ae", 0.72) + lit("t", "#48c9d8", 0.5) + lit("v", "#a274f5", 0.62)
            + f'<linearGradient id="w">{seen}</linearGradient><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="1200" height="300"><rect width="1200" height="300" fill="url(#w)"/></mask>'
        )  # fmt: skip

    defs, calm = (
        veil((0, 0.42), (0.53, 0.42), (0.6, 1), (0.74, 1), (0.84, 0.5), (1, 0.42)),
        veil((0, 0.2), (1, 0.2)),
    )

    def curtain(key: str, y: float, tall: float, turn: float, waves: int, swing: float) -> str:
        def low(x: float) -> float:
            return (
                y
                + swing * math.sin(2 * math.pi * waves * x / WIDE + turn)
                + swing * 0.45 * math.sin(4 * math.pi * waves * x / WIDE + 2 * turn)
            )

        top = "L".join(f"{x} {n(low(x))}" for x in range(0, WIDE + 1, 24))
        end = "L".join(f"{x} {n(low(x) + tall)}" for x in range(WIDE, -1, -24))
        return f'<path fill="url(#{key})" d="M{top}L{end}Z"/>'

    lights = f'<g mask="url(#m)">{curtain("v", 4, 104, 1.2, 3, 15)}{curtain("t", 26, 96, 3.6, 2, 14)}{curtain("g", 40, 92, 0.2, 2, 17)}</g>'
    hills = f'<path fill="#0f3340" fill-opacity=".92" d="{ridge(3, 140, 15, 60)}"/><path fill="#0a212b" d="{ridge(33, 164, 8, 75)}"/>'
    trees = "".join(
        fir(x, y, size, "#0a212b")
        for x, y, size in (
            (668, 162, 0.7),
            (688, 164, 0.95),
            (706, 164, 0.62),
            (772, 164, 0.86),
            (790, 166, 0.6),
            (880, 164, 1),
            (900, 166, 0.7),
            (1040, 166, 1),
            (1062, 167, 0.7),
        )
    )
    ground = dots(46, 84, "#bff5e4", 0.14, (6, 240, 634, 814), 44)
    corner = (
        '<path fill="#4fe3ae" fill-opacity=".2" d="M92 60C128 40 150 74 184 52S226 44 240 36V70C220 80 206 78 186 88S130 74 92 92Z"/>'
        '<path fill="#0a212b" d="M70 130C96 112 124 120 150 112S206 116 240 108V130Z"/>'
        + fir(150, 118, 1.1, "#1d4a55") + fir(228, 116, 1.45, "#1d4a55") + fir(130, 121, 0.72, "#1d4a55") + tent(188, 120, 0.92)
    )  # fmt: skip
    stars = dots(3, 110, "#ffffff", 0.35, (4, 4, 1196, 150), 24)
    return drawn(stars + lights + hills + trees, stars + lights + hills, ground, corner, defs, calm)


GLOW = '<radialGradient id="j"><stop stop-color="#ffc4e8" stop-opacity=".55"/><stop offset="1" stop-color="#ff8fd0" stop-opacity="0"/></radialGradient><radialGradient id="k"><stop stop-color="#c8d2ff" stop-opacity=".5"/><stop offset="1" stop-color="#8f9dff" stop-opacity="0"/></radialGradient>'


def deepsea() -> Drawn:
    def light(strong: float) -> str:
        return f'<linearGradient id="l" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#9fe6ff" stop-opacity="{strong}"/><stop offset="1" stop-color="#9fe6ff" stop-opacity="0"/></linearGradient>'

    beams = "".join(
        f'<path fill="url(#l)" d="M{x} 0H{x + w}L{x + w + lean} 250H{x + lean - 20}Z"/>'
        for x, w, lean in (
            (396, 34, -60),
            (640, 60, -14),
            (724, 26, 34),
            (776, 46, 84),
            (60, 44, -40),
            (900, 34, -30),
            (1010, 46, 40),
            (250, 26, 24),
        )
    )
    swim = "".join(
        fish(x, y, size, "#c8f1ff", seen)
        for x, y, size, seen in (
            (668, 74, 0.8, 0.75),
            (690, 62, 0.62, 0.6),
            (694, 84, 0.66, 0.65),
            (846, 66, 0.8, 0.6),
            (866, 56, 0.6, 0.5),
        )
    )
    jellies = jelly(748, 92, 1.02, "#ff9fd6", "j") + jelly(918, 126, 0.66, "#a9b8ff", "k")

    def bubbles(places: list[tuple[float, float, float, random.Random]], seen: float) -> str:
        return "".join(
            f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" stroke="#c8f1ff" stroke-opacity="{seen}" stroke-width="1.2" fill="#c8f1ff" fill-opacity=".1"/>'
            for x, y, r, _rng in places
            if math.hypot(x - 748, y - 100) > 46
        )

    floor = "".join(
        weed(x, 300, tall, colour, wide)
        for x, tall, colour, wide in (
            (408, 128, "#125a63", 7),
            (392, 104, "#1b6c74", 6),
            (798, 132, "#125a63", 7),
            (812, 110, "#1b6c74", 6),
            (1050, 140, "#125a63", 8),
            (1068, 116, "#1b6c74", 6),
        )
    )
    ground = "".join(
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" stroke="#7fd6f2" stroke-opacity=".17"/>'
        for x, y, r, _rng in scatter(47, 34, (10, 240, 630, 810), 82, (2, 6), words=False)
    )
    corner = (
        "".join(weed(x, 134, tall, colour, wide) for x, tall, colour, wide in ((232, 84, "#1b6c74", 7), (218, 58, "#125a63", 6), (128, 42, "#1b6c74", 5), (140, 28, "#125a63", 5)))
        + '<path fill="#e27a6b" d="M150 130C150 112 144 108 148 100 153 104 154 110 157 114 158 106 160 100 166 98 167 106 164 112 164 118 169 114 172 112 177 113 175 120 170 124 169 130Z"/>'
        + jelly(192, 62, 1.12, "#ff9fd6", "j")
        + "".join(f'<circle cx="{x}" cy="{y}" r="{r}" stroke="#c8f1ff" stroke-opacity=".7" stroke-width="1.2"/>' for x, y, r in ((158, 60, 3), (150, 44, 2), (166, 34, 4), (226, 30, 3)))
    )  # fmt: skip
    rising = bubbles(scatter(5, 22, (10, 52, 1190, 226), 52, (2, 6)), 0.7)
    faint = bubbles(scatter(25, 26, (10, 6, 1190, 226), 56, (2, 6), words=False), 0.3)
    return drawn(
        beams + swim + jellies + rising + floor,
        beams + faint,
        ground,
        corner,
        GLOW + light(0.34),
        light(0.15),
        GLOW,
    )


def neon() -> Drawn:
    def setting(key: str, x: float, y: float, r: float) -> tuple[str, str]:
        cuts, top = [], y - r - 2
        for part, gap in ((1.24, 0.06), (0.2, 0.07), (0.16, 0.09), (0.11, 0.11), (0.07, 0.13)):
            cuts.append(f"M{n(x - r - 2)} {n(top)}H{n(x + r + 2)}V{n(top + part * r)}H{n(x - r - 2)}Z")
            top += (part + gap) * r
        defs = f'<linearGradient id="{key}s" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ffd45e"/><stop offset=".55" stop-color="#ff6fb5"/><stop offset="1" stop-color="#b14bff"/></linearGradient><clipPath id="{key}c"><path d="{"".join(cuts)}"/></clipPath>'
        return (
            defs,
            f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="url(#{key}s)" clip-path="url(#{key}c)"/>',
        )

    sun_defs, sun = setting("a", 724, 104, 42)
    far = '<linearGradient id="f" gradientUnits="userSpaceOnUse" x1="0" y1="140" x2="0" y2="290"><stop stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><mask id="g" maskUnits="userSpaceOnUse" x="0" y="130" width="1200" height="170"><rect y="130" width="1200" height="170" fill="url(#f)"/></mask>'
    lines = "".join(f"M0 {y}H1200" for y in (141, 147, 155, 166, 181, 201, 228, 262))
    away = "".join(f"M{600 + k * 34} 141L{600 + k * 176} 300" for k in range(-18, 19))
    grid = f'<g mask="url(#g)"><rect y="141" width="1200" height="159" fill="#1a0c2c"/><path stroke="#7a6bff" stroke-opacity=".7" stroke-width="1.2" d="{away}"/><path stroke="#ff6fb5" stroke-opacity=".8" stroke-width="1.3" d="{lines}"/></g>'
    palms = palm(668, 146, 0.82, "#0d0618") + palm(784, 148, 0.96, "#0d0618") + palm(880, 148, 1, "#0d0618")
    rng, ground = random.Random(48), ""
    for x, y, _r, _rng in scatter(48, 32, (12, 246, 628, 808), 84, (1, 2), words=False):
        ground += f'<path stroke="{rng.choice(("#ff6fb5", "#7a6bff"))}" stroke-opacity=".17" stroke-width="1.4" d="M{n(x - 4)} {n(y)}h8M{n(x)} {n(y - 4)}v8"/>'
    small_defs, small = setting("b", 188, 74, 38)
    corner = (
        small + '<g stroke-width="1.2"><path stroke="#7a6bff" stroke-opacity=".75" d="M188 108V130M164 108 142 130M212 108 236 130M140 108 96 130M118 108 50 130M236 108 262 122"/><path stroke="#ff6fb5" stroke-opacity=".8" d="M96 108H240M84 113H240M68 121H240"/></g>'
        + palm(150, 110, 0.86, "#0a0413") + palm(222, 112, 1, "#0a0413")
    )  # fmt: skip
    stars = dots(2, 74, "#ffffff", 0.3, (4, 4, 1196, 134), 28)
    return drawn(
        stars + sun + grid + palms,
        stars + f'<g opacity=".4">{grid}</g>',
        ground,
        corner,
        sun_defs + far,
        far,
        small_defs,
    )


LOOKS: dict[str, Callable[[], Drawn]] = {
    "sakura": sakura, "riviera": riviera, "matcha": matcha, "cafe": cafe, "snow": snow,
    "aurora": aurora, "deepsea": deepsea, "neon": neon,
}  # fmt: skip


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    for name, draw in LOOKS.items():
        sizes = []
        for part, picture_ in zip(("scene", "sky", "dust", "spray"), draw(), strict=True):
            (out / f"{name}-{part}.svg").write_text(picture_, encoding="utf-8", newline="\n")
            sizes.append(f"{part} {len(picture_) / 1024:.1f} KB")
        print(f"{name:8}", *sizes)


if __name__ == "__main__":
    main()
