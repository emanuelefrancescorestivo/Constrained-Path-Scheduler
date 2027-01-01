"""
What a student has reached, drawn as the sky has it (DECISIONS.md D403). One shape for each idea, so that
none is taken for another: how well a topic is remembered is a star, a level is a constellation with as many
stars as its number, a league is a body of the sky. What is reached is light; what is not yet is its
outline.

- **The levels' stars are where they are.** Right ascension, declination (J2000) and brightness of the real
  ones, from Wikipedia's lists of each constellation's stars, seen from the ground: east is on the left.
- **The leagues' bodies** are files (`static/league/`, drawn by `benchmarks/emblems.py`), the same in every
  look.

Only places and lengths are worked out here; the pages draw them (`templates/_crest.html`, `_rank.html`), in
the look's own colours.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path

from markupsafe import Markup

BODIES = Path(__file__).resolve().parent / "static" / "league"
SIDE = 120  # the side of a drawing, in its own units
REACH = 41  # how far from its middle a constellation's stars go

# (right ascension in hours, declination in degrees, magnitude), and the pairs a thread joins.
LEVELS: tuple[tuple[tuple[tuple[float, float, float], ...], tuple[tuple[int, int], ...]], ...] = (
    (((2.5303, 89.264, 1.98),), ()),  # the Pole Star
    (((7.6550, 5.225, 0.34), (7.4525, 8.289, 2.9)), ((0, 1),)),  # Canis Minor: Procyon, Gomeisa
    (  # Triangulum
        ((1.8847, 29.579, 3.42), (2.1591, 34.987, 3.0), (2.2886, 33.847, 4.0)),
        ((0, 1), (1, 2), (2, 0)),
    ),
    (  # the Southern Cross
        (
            (12.4433, -63.099, 0.77),
            (12.7953, -59.689, 1.25),
            (12.5194, -57.113, 1.63),
            (12.2525, -58.749, 2.8),
        ),
        ((0, 2), (1, 3)),
    ),
    (  # Cassiopeia
        (
            (0.1530, 59.150, 2.27),
            (0.6751, 56.537, 2.24),
            (0.9451, 60.717, 2.15),
            (1.4303, 60.235, 2.68),
            (1.9066, 63.670, 3.35),
        ),
        ((0, 1), (1, 2), (2, 3), (3, 4)),
    ),
    (  # Lyra, from Vega
        (
            (18.6156, 38.784, 0.03),
            (18.7390, 39.670, 4.6),
            (18.7462, 37.605, 4.3),
            (18.9084, 36.899, 4.2),
            (18.9824, 32.690, 3.25),
            (18.8347, 33.363, 3.5),
        ),
        ((0, 1), (1, 2), (2, 0), (2, 3), (3, 4), (4, 5), (5, 2)),
    ),
    (  # the Big Dipper
        (
            (11.0621, 61.751, 1.8),
            (11.0307, 56.382, 2.4),
            (11.8972, 53.695, 2.4),
            (12.2571, 57.033, 3.3),
            (12.9005, 55.960, 1.8),
            (13.3988, 54.925, 2.2),
            (13.7923, 49.313, 1.85),
        ),
        ((0, 1), (1, 2), (2, 3), (3, 0), (3, 4), (4, 5), (5, 6)),
    ),
    (  # Orion
        (
            (5.9195, 7.407, 0.45),
            (5.4189, 6.350, 1.64),
            (5.5334, -0.299, 2.25),
            (5.6036, -1.202, 1.69),
            (5.6793, -1.943, 1.74),
            (5.7959, -9.670, 2.07),
            (5.2423, -8.202, 0.18),
            (5.5856, 9.934, 3.4),
        ),
        ((0, 4), (1, 2), (2, 3), (3, 4), (4, 5), (2, 6), (5, 6), (0, 7), (7, 1)),
    ),
)

# A league's outline, before it is reached.
OUTLINES = {
    "bronze": '<circle cx="60" cy="62" r="26"/>'
    '<path transform="rotate(-23 60 62)" d="M34 58A49 12.6 0 1 0 86 58"/>',
    "silver": '<circle cx="60" cy="58" r="32"/><circle cx="47" cy="46" r="5"/>'
    '<circle cx="75" cy="57" r="6"/><circle cx="56" cy="73" r="4"/>',
    "gold": '<circle cx="60" cy="60" r="23"/><path d="M60 30V14M60 90v16M30 60H14M90 60h16'
    'M39 39 29 29M81 39l10-10M39 81 29 91M81 81l10 10"/>',
    "ice": '<path d="M38 68 50 74 51 88 41 96 27 92 25 78Z"/>'
    '<path d="M34 62C46 42 66 24 104 13M56 80C70 62 82 44 104 28M46 62C56 47 68 35 84 24"/>',
    "aurora": '<path d="M14 82C24 64 38 62 48 74S72 94 84 80 100 66 108 72'
    'M14 74V46M31 60V26M48 66V32M66 78V40M84 72V34M108 64V44"/>',
}


def n(value: float) -> str:
    """A number as a drawing writes it, to a tenth of its unit."""
    return f"{round(value, 1) + 0.0:g}"


@lru_cache(maxsize=256)
def star(r: float, x: float = 0, y: float = 0) -> str:
    """A star's path: four points and the light between them, `r` from its middle to a point."""
    c = r * 0.1
    at = ((x, y - r), (x + r, y), (x, y + r), (x - r, y), (x, y - r))
    bend = ((x + c, y - c), (x + c, y + c), (x - c, y + c), (x - c, y - c))
    return f"M{n(at[0][0])} {n(at[0][1])}" + "".join(
        f"Q{n(b[0])} {n(b[1])} {n(p[0])} {n(p[1])}" for b, p in zip(bend, at[1:], strict=True)
    ) + "Z"  # fmt: skip


def ring(minutes: Sequence[int]) -> dict:
    """A session's steps round a ring of 45 in a square of `SIDE`, from the star at the top: an arc for each,
    as long as its minutes, with air for the round ends. A minute among many is a dot, not nothing."""
    whole, at, arcs = sum(minutes), -90.0, []
    for one in minutes:
        sweep = 360 * one / whole if whole else 0.0
        air = min(5.5, sweep * 0.45)
        (x1, y1), (x2, y2) = _round(at + air), _round(at + sweep - air)
        arcs.append(f"M{n(x1)} {n(y1)}A45 45 0 {int(sweep - 2 * air > 180)} 1 {n(x2)} {n(y2)}")
        at += sweep
    return {"arcs": arcs, "star": star(8.5, 60, 15)}


def _round(degrees: float) -> tuple[float, float]:
    return 60 + 45 * math.cos(math.radians(degrees)), 60 + 45 * math.sin(math.radians(degrees))


@lru_cache(maxsize=16)
def level(number: int) -> dict:
    """A level's constellation in a square of `SIDE`: its stars, the brightest with rays, and its threads,
    which stop short of them. Above the eighth level it stays Orion, and the number grows."""
    found, pairs = LEVELS[min(max(number, 1), len(LEVELS)) - 1]
    middle = SIDE / 2
    if len(found) == 1:
        return {
            "stars": [{"x": "60", "y": "60", "glow": "27", "r": "4.5", "ray": star(19, 60, 60)}],
            "threads": [],
        }
    narrow = math.cos(math.radians(sum(s[1] for s in found) / len(found)))
    places = [(-s[0] * 15 * narrow, -s[1]) for s in found]
    left, top = (min(p[k] for p in places) for k in (0, 1))
    right, foot = (max(p[k] for p in places) for k in (0, 1))
    x0, y0 = (left + right) / 2, (top + foot) / 2
    wide = REACH / max(math.hypot(x - x0, y - y0) for x, y in places)
    at = [(middle + (x - x0) * wide, middle + (y - y0) * wide) for x, y in places]
    bright = sorted(s[2] for s in found)[: 3 if len(found) == 4 else 2]
    stars = []
    for (x, y), (_ra, _dec, magnitude) in zip(at, found, strict=True):
        size, rays = max(2.9, 6.2 - magnitude * 0.95), magnitude in bright
        ray = star(round(size * 2.05, 1), round(x, 1), round(y, 1)) if rays else ""
        stars.append(
            {"x": n(x), "y": n(y), "glow": n(size * 2.5), "r": n(size * (0.62 if rays else 0.8)), "ray": ray}
        )
    threads = []
    for a, b in pairs:
        (x1, y1), (x2, y2) = at[a], at[b]
        far = math.hypot(x2 - x1, y2 - y1)
        dx, dy = ((x2 - x1) * min(7.5, far * 0.28) / far, (y2 - y1) * min(7.5, far * 0.28) / far)
        threads.append(f"M{n(x1 + dx)} {n(y1 + dy)}L{n(x2 - dx)} {n(y2 - dy)}")
    return {"stars": stars, "threads": threads}


def outline(league: str) -> Markup:
    return Markup(OUTLINES[league])


@lru_cache(maxsize=8)
def body(league: str) -> Markup:
    """What a league's file holds, to be drawn inside another picture: one kept as an image loads no other."""
    text = (BODIES / f"{league}.svg").read_text(encoding="utf-8")
    found = re.fullmatch(r"\s*<svg[^>]*>(.*)</svg>\s*", text, flags=re.S)
    return Markup(found.group(1) if found else "")


# A badge is a lens of glass (the style sheet's), and what goes round it says its group: ticks like days for
# Habit, stars for Memory, a cross-hair for Focus, two orbits for Together; a rare one has a corona. Its tier
# is how many of its four satellites are lit.
LENS, ORBIT = 41, 52  # the lens's radius and its orbit's, in a square of `SIDE`


def _polar(r: float, degrees: float) -> tuple[float, float]:
    turn = math.radians(degrees)
    return SIDE / 2 + r * math.cos(turn), SIDE / 2 + r * math.sin(turn)


def _spokes(far: float, near: float, degrees: Iterable[float]) -> str:
    at = ((_polar(far, a), _polar(near, a)) for a in degrees)
    return "".join(f"M{n(p[0])} {n(p[1])}L{n(q[0])} {n(q[1])}" for p, q in at)


def _rings() -> dict[str, Markup]:
    (x0, y0), (x1, y1) = _polar(ORBIT, -220), _polar(ORBIT, 40)
    around = f"M{n(x0)} {n(y0)}A{ORBIT} {ORBIT} 0 1 1 {n(x1)} {n(y1)}"
    orbit = f'<path class="bd-orbit" d="{around}"/>'
    stars = "".join(
        star(4.6, round(x, 1), round(y, 1)) for x, y in (_polar(ORBIT, a) for a in (-160, -90, -20))
    )
    rays = _spokes(58, 47, range(0, 360, 20)) + _spokes(53, 47, range(10, 360, 20))
    both = "".join(
        f'<ellipse class="bd-orbit" cx="60" cy="60" rx="56" ry="47" transform="rotate({turn} 60 60)"/>'
        for turn in (-24, 24)
    )
    return {
        "habit": Markup(f'<path class="bd-tick" d="{_spokes(55, 51, range(-220, 41, 10))}"/>'),
        "memory": Markup(f'{orbit}<path class="bd-point" d="{stars}"/>'),
        "focus": Markup(f'{orbit}<path class="bd-cross" d="{_spokes(57, 46, (-180, -90, 0))}"/>'),
        "together": Markup(both),
        "": Markup(f'<path class="bd-ray" d="{rays}"/>'),
    }


RINGS = _rings()
SATELLITES = tuple((n(x), n(y)) for x, y in (_polar(ORBIT, 121 - 20.6 * k) for k in range(4)))


# The week's ranking as a skyline: each at the height of their points. Heights are steps, since a page
# carries no style of its own; the thread between the faces is drawn on the same box.
STEPS = 20
HIGH, FACE, GROUND = 150, 36, 36  # px: the sky, a face, and the names under the horizon
RISE = 4.7  # px a step


def skyline(rows: Sequence[Mapping]) -> dict:
    """Where each of `rows` has their face, the first on the right; the height from which one moves up, and
    the drawing behind them."""
    most = max((int(r["points"]) for r in rows), default=0)
    steps = [round(STEPS * int(r["points"]) / most) if most else 0 for r in rows]
    rising = [s for r, s in zip(rows, steps, strict=True) if r.get("zone") == "up"]
    wide = 20 * len(rows)
    places = [(wide - 20 * i - 10, HIGH - FACE / 2 - RISE * s) for i, s in enumerate(steps)]
    land = f"M0 {HIGH + 3}Q{wide / 2:g} {HIGH - 11} {wide} {HIGH + 3}"
    return {
        "steps": steps,
        "line": min(rising) if rising else 6,
        "box": f"0 0 {wide} {HIGH + GROUND}",
        "land": land,
        "ground": f"{land}V{HIGH + GROUND}H0Z",
        "way": "M" + "L".join(f"{x:g} {n(y)}" for x, y in places) if len(places) > 1 else "",
        "stems": [f"M{x:g} {n(y + FACE / 2)}V{HIGH - 2}" for x, y in places if HIGH - y > FACE / 2 + 6],
    }
