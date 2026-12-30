"""
The skies of the looks with a place of their own (DECISIONS.md D349, D354, D364): the quiet one behind a page's header and
the faint marks its whole ground lies on. What stands beside Today's title and in the corner of its next step is glass
since D394 (`benchmarks/glass_art.py`).

    python benchmarks/look_art.py [folder]

Two SVG files a look in src/cps/web/static/themes/. The seeds are fixed, so a second run writes the
same files. A header is a tile of 1200 by 300, its middle on the page's middle: a phone shows 393 of it, a laptop
about a thousand. A page writes whole lines there, so a sky is light, hills or a sea and pale marks, with nothing a
word could be lost on. A ground or a sea fades out before the tile ends, so that no edge shows.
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


def leaf(x: float, y: float, r: float, turn: float, colour: str, vein: str, seen: float) -> str:
    return at(
        x, y, turn, r / 10,
        f'<path fill="{colour}" fill-opacity="{seen}" d="M0-11C7-6 7 5 0 11-7 5-7-6 0-11Z"/>'
        f'<path stroke="{vein}" stroke-opacity=".7" stroke-width=".9" d="M0-8V11M0-2 3.4-5M0 3 3.8 0M0-2-3.4-5M0 3-3.8 0"/>',
    )  # fmt: skip


def bean(x: float, y: float, r: float, turn: float, colour: str, seam: str, seen: float) -> str:
    return at(
        x, y, turn, r / 10,
        f'<ellipse rx="6.8" ry="10" fill="{colour}" fill-opacity="{seen}"/>'
        f'<path stroke="{seam}" stroke-opacity=".85" stroke-width="1.6" d="M0-9C3.4-4-3.4 4 0 9"/>',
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


def glow(key: str, colour: str, strong: float) -> str:
    """A light that thins out around itself: a moon's, a lamp's."""
    return (
        f'<radialGradient id="{key}"><stop stop-color="{colour}" stop-opacity="{strong}"/><stop offset=".45" '
        f'stop-color="{colour}" stop-opacity="{strong * 0.4:.2f}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></radialGradient>'
    )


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


# -- the looks -------------------------------------------------------------------------------------------------

Drawn = tuple[str, str]  # the header's sky, the ground


def drawn(sky: str, ground: str, defs: str = "") -> Drawn:
    return picture(WIDE, HIGH, sky, defs), picture(640, 820, ground)


def bands(*those: tuple[str, str, float, float, float]) -> str:
    return "".join(fading(*band) for band in those)


def sakura() -> Drawn:
    ground = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#e9799f", 0.17)
        for x, y, r, rng in scatter(41, 30, (12, 250, 628, 808), 88, (3, 5), words=False)
    )
    pale = "".join(
        petal(
            x, y, r, rng.uniform(0, 360), rng.choice(("#ffffff", "#fde3ea")), round(rng.uniform(0.6, 0.9), 2)
        )
        for x, y, r, rng in scatter(24, 34, (14, 8, 1186, 214), 74, (4, 8.5), words=False)
    )
    return drawn(pale, ground)


def riviera() -> Drawn:
    calm = bands(
        ("a", "#e0f6f6", 0.95, 118, 250), ("b", "#c4eaec", 0.85, 134, 268), ("c", "#b3e2e5", 0.7, 156, 288)
    )
    sea = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, 3.5, 100)}"/>'
        for key, seed, y in (("a", 8, 122), ("b", 9, 138), ("c", 10, 160))
    )
    ground = "".join(
        f'<path stroke="#0b6477" stroke-opacity=".11" stroke-width="1.6" d="M{n(x)} {n(y)}q8-7 16 0t16 0"/>'
        for x, y, _r, _rng in scatter(42, 26, (10, 250, 596, 808), 98, (1, 2), words=False)
    )
    return drawn(sea, ground, calm)


def matcha() -> Drawn:
    calm = bands(
        ("a", "#eaf3d3", 1, 112, 236), ("b", "#dce9bb", 0.95, 128, 262), ("c", "#d2e2ab", 0.85, 150, 290)
    )
    fields = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, tall, 150)}"/>'
        for key, seed, y, tall in (("a", 6, 120, 11), ("b", 14, 142, 11), ("c", 15, 172, 9))
    )
    ground = "".join(
        leaf(x, y, r, rng.uniform(0, 360), "#5f8330", "#fbfcf6", 0.14)
        for x, y, r, rng in scatter(43, 25, (14, 250, 626, 806), 98, (5, 7), words=False)
    )
    pale = "".join(
        leaf(x, y, r, rng.uniform(-80, 80), "#eef5d8", "#cddbab", 0.85)
        for x, y, r, rng in scatter(26, 26, (14, 10, 1186, 120), 84, (6, 10), words=False)
    )
    return drawn(fields + pale, ground, calm)


def cafe() -> Drawn:
    ground = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#7a4419", "#fdfaf5", 0.11)
        for x, y, r, rng in scatter(44, 23, (14, 250, 626, 806), 102, (5, 7), words=False)
    )
    pale = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#fbeeda", "#dcc3a3", 0.8)
        for x, y, r, rng in scatter(32, 30, (16, 12, 1184, 190), 78, (6, 9.5), words=False)
    )
    return drawn(pale, ground)


def snow() -> Drawn:
    defs = fading("a", "#ffffff", 0.8, 118, 262) + fading("b", "#ffffff", 0.98, 138, 292)
    hill, bank = (
        f'<path fill="url(#a)" d="{rolling(9, 126, 9, 150)}"/>',
        f'<path fill="url(#b)" d="{rolling(19, 148, 6, 150)}"/>',
    )
    falling = dots(29, 90, "#ffffff", 0.5, (6, 6, 1194, 236), 32) + "".join(
        flake(x, y, r, rng.uniform(0, 60), "#ffffff", 0.95, 1.5)
        for x, y, r, rng in scatter(39, 17, (18, 12, 1182, 104), 92, (6, 12))
    )
    ground = "".join(
        flake(x, y, r, rng.uniform(0, 60), "#22587a", 0.13, 1.1)
        for x, y, r, rng in scatter(45, 24, (14, 250, 626, 806), 100, (6, 9.5), words=False)
    )
    return drawn(hill + bank + falling, ground, defs)


def aurora() -> Drawn:
    def lit(key: str, colour: str, strong: float) -> str:
        return (
            f'<linearGradient id="{key}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{colour}" stop-opacity="0"/>'
            f'<stop offset=".62" stop-color="{colour}" stop-opacity="{strong}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient>'
        )

    def veil(*stops: tuple[float, float]) -> str:
        seen = "".join(f'<stop offset="{o}" stop-color="#fff" stop-opacity="{s}"/>' for o, s in stops)
        return (
            lit("g", "#4fe3ae", 0.72) + lit("t", "#48c9d8", 0.5) + lit("v", "#a274f5", 0.62)
            + f'<linearGradient id="w">{seen}</linearGradient><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="1200" height="300"><rect width="1200" height="300" fill="url(#w)"/></mask>'
        )  # fmt: skip

    calm = veil((0, 0.2), (1, 0.2))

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
    ground = dots(46, 84, "#bff5e4", 0.14, (6, 240, 634, 814), 44)
    stars = dots(3, 110, "#ffffff", 0.35, (4, 4, 1196, 150), 24)
    return drawn(stars + lights + hills, ground, calm)


def neurons(night: bool) -> Drawn:
    """D364: the app's own subject. By day in teal ink on paper, by night in pale ink on a violet sky."""
    pale = "#a7a3e6" if night else "#2f7f86"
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
    specks = dots(71, 60, "#ffffff" if night else "#0e5a60", 0.3 if night else 0.08, (6, 6, 1194, 236), 40)
    ground = "".join(
        cell(80 + k, x, y, r, pale, 0.13 if night else 0.12, 0.6, 5, forks=2)
        for k, (x, y, r, _rng) in enumerate(scatter(47, 11, (40, 270, 600, 790), 150, (26, 40), words=False))
    )
    return drawn(specks + links + far, ground)


def sakura_night() -> Drawn:
    defs = glow("h", "#ffe3ea", 0.5) + glow("l", "#ffb27a", 0.6)
    sky = dots(6, 70, "#ffffff", 0.25, (4, 4, 1196, 130), 34)
    ground = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#f7a8c1", 0.13)
        for x, y, r, rng in scatter(41, 30, (12, 250, 628, 808), 88, (3, 5), words=False)
    )
    pale = "".join(
        petal(x, y, r, rng.uniform(0, 360), "#f7a8c1", round(rng.uniform(0.25, 0.5), 2))
        for x, y, r, rng in scatter(24, 30, (14, 8, 1186, 214), 78, (4, 8), words=False)
    )
    return drawn(sky + pale, ground, defs)


def riviera_night() -> Drawn:
    calm = bands(
        ("a", "#1d5a74", 0.6, 118, 250), ("b", "#164a62", 0.6, 134, 268), ("c", "#0f3a50", 0.6, 156, 288)
    )
    sky = dots(7, 90, "#ffffff", 0.3, (4, 4, 1196, 112), 28)
    sea = "".join(
        f'<path fill="url(#{key})" d="{rolling(seed, y, 3.5, 100)}"/>'
        for key, seed, y in (("a", 8, 122), ("b", 9, 138), ("c", 10, 160))
    )
    ground = "".join(
        f'<path stroke="#8fd3e6" stroke-opacity=".12" stroke-width="1.6" d="M{n(x)} {n(y)}q8-7 16 0t16 0"/>'
        for x, y, _r, _rng in scatter(42, 26, (10, 250, 596, 808), 98, (1, 2), words=False)
    )
    return drawn(sky + sea, ground, calm)


def matcha_night() -> Drawn:
    calm = bands(
        ("a", "#3b5a2c", 0.7, 112, 236), ("b", "#2d4a22", 0.7, 128, 262), ("c", "#20381a", 0.7, 150, 290)
    )
    calm += glow("h", "#eaf3c4", 0.45) + glow("l", "#e8f58a", 0.8)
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
    ground = "".join(
        leaf(x, y, r, rng.uniform(0, 360), "#a5c26a", "#0c130b", 0.12)
        for x, y, r, rng in scatter(43, 25, (14, 250, 626, 806), 98, (5, 7), words=False)
    )
    return drawn(sky + fields + rows, ground, calm)


def cafe_night() -> Drawn:
    lights = glow("l", "#ffc26b", 0.7) + glow("h", "#ffc26b", 0.34)
    ground = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#c98b56", "#15100c", 0.12)
        for x, y, r, rng in scatter(44, 23, (14, 250, 626, 806), 102, (5, 7), words=False)
    )
    pale = "".join(
        bean(x, y, r, rng.uniform(0, 360), "#c98b56", "#4b3220", 0.3)
        for x, y, r, rng in scatter(32, 30, (16, 12, 1184, 190), 78, (6, 9.5), words=False)
    )
    return drawn(pale, ground, lights)


LOOKS: dict[str, Callable[[], Drawn]] = {
    "sakura": sakura, "riviera": riviera, "matcha": matcha, "cafe": cafe, "snow": snow,
    "neurons": lambda: neurons(False), "aurora": aurora, "neuronsnight": lambda: neurons(True),
    "sakuranight": sakura_night, "rivieranight": riviera_night, "matchanight": matcha_night, "cafenight": cafe_night,
}  # fmt: skip


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    for name, draw in LOOKS.items():
        sizes = []
        for part, picture_ in zip(("sky", "dust"), draw(), strict=True):
            (out / f"{name}-{part}.svg").write_text(picture_, encoding="utf-8", newline="\n")
            sizes.append(f"{part} {len(picture_) / 1024:.1f} KB")
        print(f"{name:8}", *sizes)


if __name__ == "__main__":
    main()
