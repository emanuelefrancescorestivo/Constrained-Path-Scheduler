"""
The drawings of the looks with a place of their own (DECISIONS.md D349, D354, D364): the scene in Today's header, the
quiet sky in every other page's, the faint marks a page's whole ground lies on, and the corner of Today's next
step.

    python benchmarks/look_art.py [folder]

Four SVG files a look in src/cps/web/static/themes/. The seeds are fixed, so a second run writes the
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
from itertools import pairwise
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


def tent(x: float, y: float, size: float) -> str:
    return at(
        x, y, 0, size,
        '<ellipse cy="1" rx="46" ry="8" fill="#ffcf7a" fill-opacity=".22"/><path fill="#e88b45" d="M0-31 33 0H-33Z"/><path fill="#ffd98e" d="M0-31 10 0H-10Z"/><path stroke="#8a4a22" stroke-width="1.6" d="M0-31V0"/>',
    )  # fmt: skip


def glow(key: str, colour: str, strong: float) -> str:
    """A light that thins out around itself: a moon's, a lamp's."""
    return (
        f'<radialGradient id="{key}"><stop stop-color="{colour}" stop-opacity="{strong}"/><stop offset=".45" '
        f'stop-color="{colour}" stop-opacity="{strong * 0.4:.2f}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></radialGradient>'
    )


def moon(x: float, y: float, r: float, colour: str, shade: str, around: str = "h") -> str:
    """A full moon with its seas, in the light `around` it."""
    seas = "".join(
        f'<ellipse cx="{n(x + r * a)}" cy="{n(y + r * b)}" rx="{n(r * c)}" ry="{n(r * d)}"/>'
        for a, b, c, d in ((-0.3, -0.28, 0.26, 0.2), (0.3, 0.02, 0.2, 0.26), (-0.22, 0.42, 0.3, 0.16))
    )
    return (
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r * 2.6)}" fill="url(#{around})"/><circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{colour}"/>'
        f'<g fill="{shade}" fill-opacity=".35">{seas}</g>'
    )


def lantern(x: float, y: float, size: float, paper: str = "#ff9d6b") -> str:
    return at(
        x, y, 0, size,
        f'<circle cy="12" r="26" fill="url(#l)"/><path stroke="#8a5a62" stroke-width="1.4" d="M0-12V1M0 23V31"/>'
        f'<path fill="{paper}" d="M-6 1H6C13 6 13 18 6 23H-6C-13 18-13 6-6 1Z"/>'
        '<path fill="#ffe3b0" fill-opacity=".75" d="M-3 3H3C6.6 8 6.6 16 3 21H-3C-6.6 16-6.6 8-3 3Z"/>'
        '<path stroke="#b5523d" stroke-opacity=".5" stroke-width=".9" d="M-10.4 8H10.4M-11 12H11M-10.4 16H10.4"/><path fill="#6d3140" d="M-6-1H6V2H-6ZM-6 22H6V25H-6Z"/>',
    )  # fmt: skip


def lighthouse(x: float, y: float, size: float) -> str:
    return at(
        x, y, 0, size,
        '<path fill="url(#b)" d="M-4-50-84-74V-40Z"/><circle cy="-49" r="16" fill="url(#l)"/>'
        '<path fill="#e6eef2" d="M-6-42H6L9 0H-9Z"/><path fill="#d9705a" d="M-7-29H7L7.8-19H-7.8ZM-8.4-10H8.4L9 0H-9Z"/>'
        '<path fill="#23404f" d="M-8-44H8V-41H-8ZM-5-56 0-61 5-56Z"/><path fill="#ffe08a" d="M-4.4-56H4.4V-44H-4.4Z"/>',
    )  # fmt: skip


def bulbs(line: tuple[tuple[float, float], ...], each: int) -> str:
    """A string of lights hung between nails, a bulb at every even step of each sag."""
    wire, lit = "", ""
    for (ax, ay), (bx, by) in pairwise(line):
        cx, cy = (ax + bx) / 2, max(ay, by) + 26
        wire += f"M{n(ax)} {n(ay)}Q{n(cx)} {n(cy)} {n(bx)} {n(by)}"
        for k in range(1, each + 1):
            t = k / (each + 1)
            x = (1 - t) ** 2 * ax + 2 * t * (1 - t) * cx + t * t * bx
            y = (1 - t) ** 2 * ay + 2 * t * (1 - t) * cy + t * t * by
            lit += f'<circle cx="{n(x)}" cy="{n(y + 5)}" r="13" fill="url(#l)"/><path fill="#ffd98e" d="M{n(x - 2.6)} {n(y + 2)}h5.2c1.8 4-.2 8-2.6 8.6-2.4-.6-4.4-4.6-2.6-8.6Z"/>'
    return f'<path stroke="#8a6748" stroke-width="1.4" d="{wire}"/>{lit}'


def cell(
    seed: int, x: float, y: float, reach: float, ink: str, seen: float = 1, nib: float = 1, arms: int = 6, fire: str = "", heart: str = "", forks: int = 3
) -> str:  # fmt: skip
    """A neuron as Ramón y Cajal drew his, by one pen: a body drawn out into its arms, which wander, thin out and
    fork until they are hairs; `fire` is the colour of the ends that are lit."""
    rng = random.Random(seed)
    lines: dict[str, list[str]] = {}
    ends: list[tuple[float, float]] = []
    roots: list[tuple[float, float]] = []

    def grow(px: float, py: float, way: float, long: float, wide: float, forks: int) -> None:
        bend = rng.uniform(-0.5, 0.5)
        ax, ay = px + math.cos(way + bend) * long * 0.4, py + math.sin(way + bend) * long * 0.4
        way += rng.uniform(-0.22, 0.22)
        bx, by = px + math.cos(way) * long, py + math.sin(way) * long
        lines.setdefault(n(max(0.5, wide)), []).append(f"M{n(px)} {n(py)}Q{n(ax)} {n(ay)} {n(bx)} {n(by)}")
        if not forks:
            ends.append((bx, by))
            return
        spread = rng.uniform(0.32, 0.6)
        for side, share in ((-1, rng.uniform(0.62, 0.8)), (1, rng.uniform(0.5, 0.72))):
            grow(bx, by, way + side * spread, long * share, wide * 0.6, forks - 1)

    body = reach * 0.15
    for k in range(arms):
        way = math.tau * (k + rng.uniform(-0.2, 0.2)) / arms
        roots.append((way, body * rng.uniform(1.7, 2.3)))
        grow(
            math.cos(way) * body, math.sin(way) * body, way, reach * rng.uniform(0.34, 0.42), nib * 2.6, forks
        )
    outline = ""
    for k, (way, far) in enumerate(roots):
        after = roots[(k + 1) % arms][0] + (math.tau if k == arms - 1 else 0)
        mid = (way + after) / 2
        tip, low = (math.cos(way) * far, math.sin(way) * far), body * 0.8
        outline += f"{'L' if outline else 'M'}{n(tip[0])} {n(tip[1])}Q{n(math.cos(mid) * low)} {n(math.sin(mid) * low)} "
        outline += (
            f"{n(math.cos(after) * roots[(k + 1) % arms][1])} {n(math.sin(after) * roots[(k + 1) % arms][1])}"
        )
    drawn_ = "".join(
        f'<path stroke-width="{w}" d="{"".join(d)}"/>' for w, d in sorted(lines.items(), reverse=True)
    )
    core = f'<circle r="{n(body * 0.42)}" fill="{heart}"/>' if heart else ""
    lit = ""
    if fire:
        for ex, ey in ends[:: max(1, len(ends) // 9)]:
            lit += f'<circle cx="{n(ex)}" cy="{n(ey)}" r="4.6" fill="{fire}" fill-opacity=".25"/><circle cx="{n(ex)}" cy="{n(ey)}" r="1.7" fill="{fire}"/>'
    return (
        f'<g transform="translate({n(x)} {n(y)})"><g stroke="{ink}" stroke-opacity="{seen}">{drawn_}</g>'
        f'<path fill="{ink}" fill-opacity="{seen}" d="{outline}Z"/>{core}{lit}</g>'
    )


def axon(way: str, ink: str, sheath: str, fire: str, seen: float = 1) -> str:
    """The long arm from one cell to the next: a line in its sheath, and a signal on its way."""
    return (
        f'<g stroke-opacity="{seen}"><path stroke="{ink}" stroke-width="1.4" d="{way}"/><path stroke="{sheath}" stroke-width="5" stroke-dasharray="15 10" d="{way}"/></g>'
        f'<path stroke="{fire}" stroke-opacity=".3" stroke-width="10" pathLength="100" stroke-dasharray="1 200" stroke-dashoffset="-58" d="{way}"/>'
        f'<path stroke="{fire}" stroke-width="4" pathLength="100" stroke-dasharray="3 200" stroke-dashoffset="-57" d="{way}"/>'
    )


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


def neurons(night: bool) -> Drawn:
    """D364: the app's own subject. By day in teal ink on paper, by night in pale ink on a violet sky; what is lit
    is gold in both, as in the pictures of an answer (D330)."""
    ink, sheath, pale, fire, heart = (
        ("#e4e2ff", "#a7a3e6", "#a7a3e6", "#ffcf5c", "#2a2c63") if night else ("#0e5a60", "#4f9aa0", "#2f7f86", "#e39a12", "#f7e2ad")
    )  # fmt: skip
    far = "".join(
        cell(seed, x, y, reach, pale, seen, 0.62)
        for seed, x, y, reach, seen in (
            (11, 70, 186, 62, 0.3), (12, 250, 206, 48, 0.24), (13, 440, 192, 54, 0.24), (14, 610, 206, 44, 0.3), (15, 1096, 168, 66, 0.34),
        )
    )  # fmt: skip
    links = "".join(
        f'<path stroke="{pale}" stroke-opacity=".28" stroke-width="1.1" d="{way}"/>'
        for way in ("M70 186C130 150 190 236 250 206S380 172 440 192 560 236 610 206", "M1096 168C1140 190 1170 196 1200 190M0 190C24 186 44 180 70 186")
    )  # fmt: skip
    main = (
        axon("M744 98C770 122 800 152 838 146S886 118 912 136", ink, sheath, fire)
        + cell(5, 738, 94, 50, ink, 1, 0.95, 7, fire, heart)
        + cell(8, 922, 140, 40, ink, 0.95, 0.8, 6, fire, heart)
    )
    specks = dots(71, 60, "#ffffff" if night else "#0e5a60", 0.3 if night else 0.08, (6, 6, 1194, 236), 40)
    ground = "".join(
        cell(80 + k, x, y, r, pale, 0.13 if night else 0.12, 0.6, 5, forks=2)
        for k, (x, y, r, _rng) in enumerate(scatter(47, 11, (40, 270, 600, 790), 150, (26, 40), words=False))
    )
    corner = (
        axon("M118 122C140 100 150 118 176 92", ink, sheath, fire, 0.9)
        + cell(5, 190, 72, 46, ink, 0.95, 0.95, 7, fire, heart)
        + cell(9, 104, 126, 22, ink, 0.8, 0.6, 5)
    )
    return drawn(specks + links + far + main, specks + links + far, ground, corner)


def front(night: bool) -> str:
    """D365: the ground of the front page's first screen, 1600 by 1000: two large cells and the axon between them."""
    ink, sheath, pale, fire, heart = (
        ("#cfccff", "#8f8bdc", "#8f8bdc", "#ffcf5c", "#2a2c63") if night else ("#0e5a60", "#4f9aa0", "#2f7f86", "#e39a12", "#f7e2ad")
    )  # fmt: skip
    seen = 0.62 if night else 0.55
    far = "".join(
        cell(seed, x, y, reach, pale, 0.2, 1, 6)
        for seed, x, y, reach in ((21, 110, 150, 150), (22, 520, 60, 120), (23, 900, 900, 170), (24, 60, 640, 130), (25, 1540, 860, 170), (26, 820, 330, 90))
    )  # fmt: skip
    return picture(
        1600, 1000,
        far + axon("M1180 330C1130 560 1050 780 860 880S420 1000 130 915", ink, sheath, fire, seen)
        + cell(5, 1200, 300, 270, ink, seen, 2.6, 7, fire, heart, 4) + cell(8, 95, 900, 170, ink, seen * 0.8, 1.8, 6, fire, heart, 4),
    )  # fmt: skip


def sakura_night() -> Drawn:
    defs = glow("h", "#ffe3ea", 0.5) + glow("l", "#ffb27a", 0.6)
    colours = ("#f7a8c1", "#d9799c", "#fbd3df", "#b95f86")
    fall = "".join(
        petal(x, y, r, rng.uniform(0, 360), rng.choice(colours), round(rng.uniform(0.45, 0.9), 2))
        for x, y, r, rng in scatter(5, 34, (14, 8, 1186, 214), 66, (4, 8.5))
    )
    branch = (
        '<g stroke="#6d3a4a"><path stroke-width="4.6" d="M862 22C842 54 812 62 782 72"/><path stroke-width="3" d="M784 71C754 82 734 80 706 104 694 114 684 114 672 126"/>'
        '<path stroke-width="1.9" d="M742 84C738 98 730 106 722 118M790 69C784 86 782 94 776 106M812 60C822 74 826 82 828 96"/></g>'
    )
    flowers = "".join(
        blossom(x, y, r, turn, colour, "#a83a63")
        for x, y, r, turn, colour in (
            (672, 126, 11, 10, "#f7a8c1"), (706, 102, 11, 40, "#fbd3df"), (722, 88, 9, 20, "#f29bb8"), (748, 80, 12, 50, "#fbd3df"),
            (786, 70, 10, 30, "#f7a8c1"), (806, 62, 9, 12, "#fbd3df"), (829, 52, 11, 60, "#f29bb8"),
        )
    )  # fmt: skip
    lights = lantern(776, 118, 0.95) + lantern(722, 130, 0.8, "#ff8a80") + lantern(829, 108, 0.85, "#ffb27a")
    sky = dots(6, 70, "#ffffff", 0.25, (4, 4, 1196, 130), 34)
    ground = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#f7a8c1", 0.13)
        for x, y, r, rng in scatter(41, 30, (12, 250, 628, 808), 88, (3, 5), words=False)
    )
    corner = (
        '<g stroke="#7d4557"><path stroke-width="4" d="M246 40C222 32 206 44 184 34"/><path stroke-width="2.4" d="M185 34C170 28 160 38 146 34"/></g>'
        + "".join(
            blossom(x, y, r, turn, colour, "#a83a63")
            for x, y, r, turn, colour in ((146, 34, 9, 0, "#fbd3df"), (178, 32, 12, 20, "#f7a8c1"), (206, 40, 10, 45, "#fbd3df"), (232, 36, 12, 10, "#f29bb8"))
        )
        + lantern(166, 62, 1.15) + lantern(214, 70, 1.35, "#ff8a80") + petal(120, 96, 6, 70, "#f7a8c1", 0.7) + petal(136, 118, 5, 130, "#d9799c", 0.8)
    )  # fmt: skip
    pale = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#f7a8c1", round(rng.uniform(0.25, 0.5), 2))
        for x, y, r, rng in scatter(24, 30, (14, 8, 1186, 214), 78, (4, 8), words=False)
    )
    return drawn(
        sky + moon(904, 128, 25, "#ffeef2", "#e6b9c8") + fall + branch + lights + flowers,
        sky + pale,
        ground,
        corner,
        defs,
        "",
        glow("l", "#ffb27a", 0.55),
    )


def riviera_night() -> Drawn:
    def sea_of(strong: float) -> str:
        return bands(
            ("a", "#1d5a74", strong, 118, 250),
            ("b", "#164a62", strong, 134, 268),
            ("c", "#0f3a50", strong, 156, 288),
        )

    lights = glow("h", "#fff0cf", 0.5) + glow("l", "#ffd58a", 0.75)
    defs, calm = sea_of(0.9) + lights, sea_of(0.6)
    sky = dots(7, 90, "#ffffff", 0.3, (4, 4, 1196, 112), 28)
    sea = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, 3.5, 100)}"/>'
        for key, seed, y in (("a", 8, 122), ("b", 9, 138), ("c", 10, 160))
    )
    path = '<g stroke="#ffeec7" stroke-width="2"><path stroke-opacity=".9" d="M700 127H730M705 134H725"/><path stroke-opacity=".6" d="M697 141H717M712 148H736"/><path stroke-opacity=".35" d="M703 156H722M711 163H728"/></g>'
    # A village on its hill: windows lit, and their light on the water.
    coast = '<path fill="#0b2534" d="M962 126C986 104 1014 110 1036 92S1092 84 1120 104 1176 112 1200 126ZM0 126C18 118 30 116 46 122L58 126Z"/>'
    rng = random.Random(51)
    windows = "".join(
        f'<path fill="#ffd58a" fill-opacity="{rng.uniform(0.6, 1):.2f}" d="M{n(x)} {n(y)}h2.6v3.4h-2.6Z"/>'
        for x, y in ((rng.uniform(996, 1150), rng.uniform(106, 120)) for _ in range(26))
    )
    boats = boat(772, 134, 0.86, "#ff9d7d", "#ffe9cf", "#3b2a2a") + boat(
        872, 146, 1.02, "#ffe9cf", "#ffb199", "#3b2a2a"
    )
    ground = "".join(
        f'<path stroke="#8fd3e6" stroke-opacity=".12" stroke-width="1.6" d="M{n(x)} {n(y)}q8-7 16 0t16 0"/>'
        for x, y, _r, _rng in scatter(42, 26, (10, 250, 596, 808), 98, (1, 2), words=False)
    )
    corner = (
        '<path fill="#1d5a74" fill-opacity=".9" d="M96 112C112 100 128 106 144 100S178 96 196 100 226 94 240 97V130H84Z"/><path fill="#134a62" d="M66 130C90 114 122 120 146 114S206 116 240 110V130Z"/>'
        '<path fill="#0b2534" d="M186 104C198 92 216 90 240 88V130H172C176 118 180 110 186 104Z"/>'
        + lighthouse(216, 92, 1.05) + boat(140, 108, 1.1, "#ff9d7d", "#ffe9cf", "#3b2a2a")
    )  # fmt: skip
    beam = (
        '<linearGradient id="b" gradientUnits="userSpaceOnUse" x1="-4" y1="0" x2="-84" y2="0"><stop stop-color="#fff0c2" stop-opacity=".5"/>'
        '<stop offset="1" stop-color="#fff0c2" stop-opacity="0"/></linearGradient>'
    )
    return drawn(
        sky + moon(716, 90, 24, "#fff4dc", "#e0cda2") + coast + windows + sea + path + boats,
        sky + sea,
        ground,
        corner,
        defs,
        calm,
        glow("l", "#ffe3a3", 0.8) + beam,
    )


def matcha_night() -> Drawn:
    def hills(strong: float) -> str:
        return bands(
            ("a", "#3b5a2c", strong, 112, 236),
            ("b", "#2d4a22", strong, 128, 262),
            ("c", "#20381a", strong, 150, 290),
        )

    lights = glow("h", "#eaf3c4", 0.45) + glow("l", "#e8f58a", 0.8)
    defs, calm = hills(1) + lights, hills(0.7) + lights
    sky = dots(8, 70, "#f4f9e4", 0.28, (4, 4, 1196, 110), 32)
    fields = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, tall, 150)}"/>'
        for key, seed, y, tall in (("a", 6, 120, 11), ("b", 14, 142, 11), ("c", 15, 172, 9))
    )
    # The rows of bushes, by the moon.
    rows = "".join(
        f'<path stroke="#a5c26a" stroke-opacity="{seen}" stroke-width="1.6" stroke-dasharray="1 7" d="M0 {y}C200 {y - 14} 400 {y + 12} 600 {y}S1000 {y - 12} 1200 {y}"/>'
        for y, seen in ((146, 0.34), (160, 0.3), (176, 0.24), (194, 0.18))
    )
    flies = "".join(
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r * 4)}" fill="url(#l)"/><circle cx="{n(x)}" cy="{n(y)}" r="{n(r * 0.6)}" fill="#f6ffc0"/>'
        for x, y, r, _rng in scatter(27, 26, (14, 60, 1186, 206), 70, (2, 3.4))
    )
    leaves = "".join(
        leaf(x, y, r, rng.uniform(-80, 80), rng.choice(("#6f9038", "#8fb14f", "#557a2c")), "#dbe8b6", 0.8)
        for x, y, r, rng in scatter(23, 12, (14, 10, 1186, 130), 110, (6, 10))
    )
    ground = "".join(
        leaf(x, y, r, rng.uniform(0, 360), "#a5c26a", "#0c130b", 0.12)
        for x, y, r, rng in scatter(43, 25, (14, 250, 626, 806), 98, (5, 7), words=False)
    )
    corner = (
        '<path stroke="#7ea043" stroke-width="2.6" d="M246 124C214 118 190 96 172 60"/>'
        + "".join(
            leaf(x, y, r, turn, colour, "#dbe8b6", 0.95)
            for x, y, r, turn, colour in ((168, 44, 17, -14, "#8fb14f"), (161, 76, 14, -72, "#6f9038"), (197, 74, 15, 48, "#7ea043"), (184, 104, 15, -84, "#6f9038"), (222, 98, 16, 30, "#8fb14f"))
        )
        + "".join(f'<circle cx="{x}" cy="{y}" r="{r * 5}" fill="url(#l)"/><circle cx="{x}" cy="{y}" r="{r}" fill="#f6ffc0"/>' for x, y, r in ((128, 58, 2.2), (146, 112, 1.8), (214, 52, 2.4), (106, 98, 1.6)))
    )  # fmt: skip
    return drawn(
        sky + moon(736, 88, 25, "#f4f7dc", "#c9d3a0") + fields + rows + leaves + flies,
        sky + fields + rows,
        ground,
        corner,
        defs,
        calm,
        glow("l", "#e8f58a", 0.8),
    )


def cafe_night() -> Drawn:
    lights = glow("l", "#ffc26b", 0.7) + glow("h", "#ffc26b", 0.34)
    hung = bulbs(((656, 40), (760, 48), (866, 34), (990, 34), (1120, 34), (1230, 34)), 4)
    warm = '<ellipse cx="730" cy="118" rx="96" ry="66" fill="url(#h)"/>'
    beans = "".join(
        bean(
            x,
            y,
            r,
            rng.uniform(0, 360),
            rng.choice(("#a87447", "#8a5a33", "#c98b56")),
            "#2a1c12",
            round(rng.uniform(0.4, 0.75), 2),
        )
        for x, y, r, rng in scatter(12, 26, (16, 120, 1184, 224), 72, (6, 10))
        if math.hypot(x - 730, y - 116) > 62
    )
    ground = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#c98b56", "#15100c", 0.12)
        for x, y, r, rng in scatter(44, 23, (14, 250, 626, 806), 102, (5, 7), words=False)
    )
    corner = (
        '<ellipse cx="184" cy="78" rx="70" ry="60" fill="url(#h)"/>' + bulbs(((128, 4), (190, 10), (250, 2)), 2)
        + cup(186, 92, 1.12, "#e7c39a", "#a87447") + bean(120, 112, 9, 60, "#a87447", "#2a1c12", 0.95)
        + bean(136, 119, 8, 10, "#8a5a33", "#2a1c12", 0.95) + bean(228, 116, 8, 100, "#c98b56", "#2a1c12", 0.95)
    )  # fmt: skip
    pale = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#c98b56", "#4b3220", 0.3)
        for x, y, r, rng in scatter(32, 30, (16, 12, 1184, 190), 78, (6, 9.5), words=False)
    )
    return drawn(
        warm + hung + beans + cup(730, 118, 0.9, "#e7c39a", "#a87447"),
        pale,
        ground,
        corner,
        lights,
        "",
        lights,
    )


LOOKS: dict[str, Callable[[], Drawn]] = {
    "sakura": sakura, "riviera": riviera, "matcha": matcha, "cafe": cafe, "snow": snow,
    "neurons": lambda: neurons(False), "aurora": aurora, "neuronsnight": lambda: neurons(True),
    "sakuranight": sakura_night, "rivieranight": riviera_night, "matchanight": matcha_night, "cafenight": cafe_night,
}  # fmt: skip

FRONTS = {"neurons": False, "neuronsnight": True}


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    for name, night in FRONTS.items():
        (out / f"{name}-front.svg").write_text(front(night), encoding="utf-8", newline="\n")
    for name, draw in LOOKS.items():
        sizes = []
        for part, picture_ in zip(("scene", "sky", "dust", "spray"), draw(), strict=True):
            (out / f"{name}-{part}.svg").write_text(picture_, encoding="utf-8", newline="\n")
            sizes.append(f"{part} {len(picture_) / 1024:.1f} KB")
        print(f"{name:8}", *sizes)


if __name__ == "__main__":
    main()
