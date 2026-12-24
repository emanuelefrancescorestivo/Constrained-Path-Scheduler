"""
The geometry of the Trends page's charts (DECISIONS.md D22): numbers in, SVG
coordinates out. Layout only; what the numbers are is `cps.service`'s.

The plots are drawn in a fixed box and stretched to the page's width
(`preserveAspectRatio="none"`); lines keep their width through the stylesheet's
`vector-effect: non-scaling-stroke`, and every text (axis, values, legend) is HTML
beside the SVG, so nothing written is stretched. The Content-Security-Policy allows
no inline style: positions are SVG attributes, colours are classes.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

WIDTH = 600
HEIGHT = 160
MAX_BAR = 24  # the widest column, in the box's units (marks-and-anatomy: <= 24 px)
RADIUS = 4  # the rounded end of a column; its baseline end stays square


def nice_top(value: float) -> float:
    """The axis's top: the value rounded up to 1, 2 or 5 times a power of ten."""
    if value <= 0:
        return 1.0
    power = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 5, 10):
        if value <= step * power:
            return float(step * power)
    return float(10 * power)


def _column(x: float, width: float, height: float) -> str:
    """A column from the baseline up, its top corners rounded."""
    top = HEIGHT - height
    r = min(RADIUS, width / 2, height)
    return (
        f"M{x:.1f},{HEIGHT} V{top + r:.1f} Q{x:.1f},{top:.1f} {x + r:.1f},{top:.1f} "
        f"H{x + width - r:.1f} Q{x + width:.1f},{top:.1f} {x + width:.1f},{top + r:.1f} V{HEIGHT} Z"
    )


def _y(value: float, top: float) -> float:
    return HEIGHT - HEIGHT * max(0.0, value) / top


def _path(points: Sequence[tuple[float, float | None]], top: float) -> str:
    """A line through the points, broken where a value is missing."""
    parts, pen = [], "M"
    for x, value in points:
        if value is None:
            pen = "M"
            continue
        parts.append(f"{pen}{x:.1f},{_y(value, top):.1f}")
        pen = "L"
    return " ".join(parts)


def _labels(labels: Sequence[str]) -> list[str]:
    """At most about seven labels under the axis; the others left blank."""
    every = max(1, math.ceil(len(labels) / 7))
    last = len(labels) - 1
    return [x if (last - i) % every == 0 else "" for i, x in enumerate(labels)]


def _spare(labels: Sequence[str]) -> list[bool]:
    """Which of them a narrow chart leaves out, so that no two dates touch on a phone: from five on, every
    other one, counted from the last."""
    named = [i for i, label in enumerate(labels) if label]
    left_out = set(named[-2::-2]) if len(named) > 4 else set()
    return [i in left_out for i in range(len(labels))]


def columns(
    values: Sequence[float],
    labels: Sequence[str],
    *,
    current: Sequence[bool] = (),
    average: Sequence[float] | None = None,
    limit: float | None = None,
) -> dict:
    """Columns per week, the current one marked, with a trailing average and a limit
    on the same axis (never a second axis)."""
    n = max(len(values), 1)
    top = nice_top(max([*values, *(average or ()), limit or 0.0, 0.0]) * 1.08)
    slot = WIDTH / n
    width = min(MAX_BAR, slot * 0.62)
    bars = []
    for i, value in enumerate(values):
        x = slot * i + (slot - width) / 2
        height = HEIGHT * max(0.0, value) / top
        bars.append(
            {
                "d": _column(x, width, height) if height > 0.5 else "",
                "slot_x": round(slot * i, 1),
                "slot_w": round(slot, 1),
                "current": bool(current[i]) if i < len(current) else False,
            }
        )
    centres = [slot * i + slot / 2 for i in range(len(values))]
    return {
        "w": WIDTH,
        "h": HEIGHT,
        "top": top,
        "bars": bars,
        "average": _path(list(zip(centres, average, strict=True)), top) if average else "",
        "limit": round(_y(limit, top), 1) if limit else None,
        "labels": _labels(labels),
        "spare": _spare(_labels(labels)),
        "grid": [0.0, HEIGHT / 2, float(HEIGHT)],
    }


def line(values: Sequence[float | None], labels: Sequence[str], *, top: float = 100.0) -> dict:
    """A line over weeks, broken where a week has no value, with a wash under it."""
    n = max(len(values), 1)
    slot = WIDTH / n
    centres = [slot * i + slot / 2 for i in range(len(values))]
    d = _path(list(zip(centres, values, strict=True)), top)
    area = ""
    if len(values) >= 2 and all(v is not None for v in values):  # a wash only under an unbroken line
        area = f"{d} L{centres[-1]:.1f},{HEIGHT} L{centres[0]:.1f},{HEIGHT} Z"
    return {
        "w": WIDTH,
        "h": HEIGHT,
        "top": top,
        "d": d,
        "area": area,
        "slots": [{"x": round(slot * i, 1), "w": round(slot, 1)} for i in range(len(values))],
        "labels": _labels(labels),
        "spare": _spare(_labels(labels)),
        "grid": [0.0, HEIGHT / 2, float(HEIGHT)],
    }


def sparkline(values: Sequence[float], *, top: float = 100.0) -> dict:
    """A small line of a few points, for the exam forecast's path."""
    n = len(values)
    if n == 0:
        return {"d": "", "w": WIDTH, "h": HEIGHT}
    if n == 1:
        y = _y(values[0], top)
        return {"d": f"M0,{y:.1f} L{WIDTH},{y:.1f}", "w": WIDTH, "h": HEIGHT}
    step = WIDTH / (n - 1)
    return {"d": _path([(step * i, v) for i, v in enumerate(values)], top), "w": WIDTH, "h": HEIGHT}


# D100: the climb on Progress. Its line is drawn in a box stretched to the card's width
# only: the height is in pixels, so flags and words placed at a share of the width and
# a number of pixels down keep their shape at every width.
CLIMB_W = 1000
CLIMB_H = 150
CLIMB_TOP = 40  # room above the highest point for a flag
CLIMB_BASE = 142
FLAGS_SHOWN = 4  # the latest flags; older ones are counted, not drawn
FLAG_GAP = 9.0  # per cent of the width: a flag closer than this to the next is left out


def climb(totals: Sequence[float], passed: Sequence[tuple[int, float]], next_flag: int | None) -> dict:
    """The running total rising from nothing at the start, a wash under it, the latest
    flags passed where they were passed, the next flag's level and the summit, now."""
    n = max(len(totals), 1)
    top = float(max([next_flag or 0, *totals, 1]))

    def y(value: float) -> float:
        return round(CLIMB_BASE - (CLIMB_BASE - CLIMB_TOP) * max(0.0, value) / top, 1)

    points = [(0.0, y(0.0)), *((CLIMB_W * (i + 1) / n, y(t)) for i, t in enumerate(totals))]
    d = "M" + " L".join(f"{x:.1f},{v}" for x, v in points)
    shown: list[dict] = []
    for m, at in reversed(passed[-FLAGS_SHOWN * 2 :]):
        x = round(100 * at / n, 1)
        if len(shown) == FLAGS_SHOWN or (shown and shown[-1]["x"] - x < FLAG_GAP):
            continue
        shown.append({"m": m, "x": x, "y": y(m), "end": x > 82})
    return {
        "w": CLIMB_W,
        "h": CLIMB_H,
        "base": CLIMB_BASE,
        "d": d,
        "area": f"{d} L{CLIMB_W},{CLIMB_BASE} L0,{CLIMB_BASE} Z",
        "flags": list(reversed(shown)),
        "summit": y(totals[-1]) if totals else y(0.0),
        "next": {"m": next_flag, "y": y(next_flag)} if next_flag else None,
        "hits": [{"x": round(CLIMB_W * i / n, 1), "w": round(CLIMB_W / n, 1)} for i in range(len(totals))],
    }


# D179 (the owner's B, "l'anello è il rampicante"): the focus clock's ring is the vine. It
# starts at the top and grows clockwise with the minutes on the page; a full turn is the
# session's stem (its length, or an hour when none was chosen, `service._focus_stem`). The
# drawing is a square of 200 units, the ring's radius 92 round (100, 100).
VINE_R = 92.0
VINE_CLEAR = 0.035  # no leaf this close (a share of the ring) to a bud


def _on_ring(share: float) -> tuple[float, float]:
    turn = 2 * math.pi * share
    return 100 + VINE_R * math.sin(turn), 100 - VINE_R * math.cos(turn)


def vine(stem: dict) -> dict:
    """Where the vine's buds and its leaves sit on the ring (D179), from a running session's
    stem: each bud at its moment's share of the turn (the last at the top, where the vine
    starts); each leaf at its share, turned along the ring, out and in by turns, none on a bud."""
    buds = []
    for bud in stem["buds"]:
        x, y = _on_ring(float(bud["share"]))
        buds.append({**bud, "x": round(x, 1), "y": round(y, 1)})
    leaves = []
    for leaf in stem["leaves"]:
        share = float(leaf["share"])
        if any(abs(share - float(b["share"])) < VINE_CLEAR for b in stem["buds"]):
            continue
        x, y = _on_ring(share)
        angle = 360 * share + (-45 if leaf["side"] else 45)
        leaves.append({**leaf, "x": round(x, 1), "y": round(y, 1), "angle": round(angle, 1)})
    return {"buds": buds, "leaves": leaves, "percent": stem["percent"]}


# --------------------------------------------------------------------------- #
# D226: the map of what is known, each course a constellation. Each course has a part of the
# sky (one column for one course, two for up to four, three beyond); its stars, one per taught
# week in order, run back and forth along rows, each nudged from its cell's middle by a fixed
# amount drawn from the course's name and the star's place, so a course keeps its shape from
# one visit to the next; lines join the stars that are lit. A star is larger the longer its
# rank holds (D217's tiers). The sky's dust is drawn the same way.
# --------------------------------------------------------------------------- #

SKY_WIDTH = 360
SKY_ROW = 150  # the height of a course's part of the sky
SKY_PAD = 14
SKY_TOP = 24  # room for the course's name
SKY_NUDGE = 0.6  # how far a star may stray from its cell's middle, in cells
SKY_DUST = 70
STAR_R = {None: 2.6, "bronze": 3.2, "silver": 3.8, "gold": 4.6, "ice": 5.4, "mastery": 6.2}
SKY_LABEL_CHARS = {1: 44, 2: 22, 3: 14}  # a course's name kept within its part, by columns


def _unit(*parts: object) -> tuple[float, float]:
    """Two numbers in [0, 1] fixed by `parts` (not Python's hash, which changes per run)."""
    digest = hashlib.md5(":".join(map(str, parts)).encode(), usedforsecurity=False).digest()
    return digest[0] / 255, digest[1] / 255


def _short(name: str, most: int) -> str:
    return name if len(name) <= most else name[: most - 1].rstrip() + "…"


def sky_columns(n: int) -> int:
    """How many courses side by side: one alone, two up to four, three beyond."""
    return 1 if n <= 1 else 2 if n <= 4 else 3


def sky_rows(n: int) -> int:
    return math.ceil(max(n, 1) / sky_columns(n))


def constellations(courses: Sequence[dict], *, scale: float = 1.0) -> dict:
    """The sky's geometry for `courses` (each a course name and its stars, lit or not, with
    a tier): the box, the dust, and each course's name, place and stars (x, y, r) with the
    line through its lit ones. `scale` multiplies every length, for a share card."""
    n = max(len(courses), 1)
    cols, rows = sky_columns(n), sky_rows(n)
    width, height = SKY_WIDTH * scale, rows * SKY_ROW * scale
    pad, top = SKY_PAD * scale, SKY_TOP * scale
    out = []
    for i, course in enumerate(courses):
        stars = course["stars"]
        k = max(len(stars), 1)
        row_of = i // cols
        part = width / min(cols, n - row_of * cols)  # a last row with fewer courses shares its width
        x0, y0 = (i % cols) * part, row_of * SKY_ROW * scale
        inner_w, inner_h = part - 2 * pad, SKY_ROW * scale - top - pad
        across = max(1, min(k, round(math.sqrt(k * inner_w / inner_h))))
        down = math.ceil(k / across)
        cw, ch = inner_w / across, inner_h / down
        drawn = []
        for j, star in enumerate(stars):
            row, col = divmod(j, across)
            if row % 2:
                col = across - 1 - col  # back along the next row: one line, no jump
            jx, jy = _unit(course["course"], j)
            x = x0 + pad + (col + 0.5 + (jx - 0.5) * SKY_NUDGE) * cw
            y = y0 + top + (row + 0.5 + (jy - 0.5) * SKY_NUDGE) * ch
            r = STAR_R[star["tier"]] if star["tested"] else STAR_R[None]
            drawn.append({"x": round(x, 1), "y": round(y, 1), "r": round(r * scale, 1)})
        lit = [d for d, s in zip(drawn, stars, strict=True) if s["tested"]]
        out.append(
            {
                "name": _short(course["course"], SKY_LABEL_CHARS[round(width / part)]),
                "label": (round(x0 + pad, 1), round(y0 + 16 * scale, 1)),
                "stars": drawn,
                "line": " ".join(f"{d['x']},{d['y']}" for d in lit) if len(lit) > 1 else "",
            }
        )
    dust = [
        (round(a * width, 1), round(b * height, 1))
        for a, b in (_unit("dust", i) for i in range(SKY_DUST * rows))
    ]
    return {
        "width": round(width, 1),
        "height": round(height, 1),
        "courses": out,
        "dust": dust,
        "scale": scale,
    }


# --------------------------------------------------------------------------- #
# D230 (the owner, 2026-12-08, of the map's proposals: "A for the whole view and C for the focus
# on one course with its topics"): the map as a galaxy and each course as a solar system. The
# galaxy is a bounded disc: each course an arm turning out from the core, its taught weeks stars
# along it in order, the first nearest the core. A course's system is its weeks as planets, one
# orbit each in order, placed round the sun by the golden angle so neighbours never line up, and
# each week's topics as moons round it. Every place comes from the course's name and the star's
# place (`_unit`), so a map keeps its shape from one visit to the next.
# --------------------------------------------------------------------------- #

GALAXY = 1000  # the universe's side, in its own units: it ends here, and the map pans within it
GALAXY_CORE = 70
GALAXY_EDGE = 430
GALAXY_TWIST = 1.7  # how far an arm turns from the core to its end, in radians
GALAXY_STAR = 2.6  # a star's radius in the galaxy is its D226 radius times this
GALAXY_DUST = 170
GALAXY_LABEL_CHARS = 18
GALAXY_LABEL_GAP = 40  # from an arm's end to its name
SYSTEM = 1000
SYSTEM_SUN = 44
SYSTEM_FIRST = 120  # the first week's orbit
SYSTEM_LAST = 455  # the last week's
SYSTEM_PLANET = 3.4  # a planet's radius is its star's D226 radius times this
SYSTEM_MOON = 7
SYSTEM_MOON_GAP = 18  # between a planet's edge and its moons' middles
GOLDEN = math.radians(137.508)


def galaxy(courses: Sequence[dict]) -> dict:
    """The galaxy's geometry for `courses` (each a course and its stars, as for
    `constellations`): each arm's path, its stars (x, y, r), its name and where it is
    written (inside the disc, anchored towards the core so it never runs off the edge); and
    the dust, all within the disc."""
    n = max(len(courses), 1)
    middle = GALAXY / 2
    arms = []
    for i, course in enumerate(courses):
        stars = course["stars"]
        start = 2 * math.pi * i / n - math.pi / 2

        def at(t: float, start: float = start) -> tuple[float, float]:
            r = GALAXY_CORE + (GALAXY_EDGE - GALAXY_CORE) * t
            angle = start + GALAXY_TWIST * t
            return round(middle + r * math.cos(angle), 1), round(middle + r * math.sin(angle), 1)

        points = [at(0.0)] + [at((j + 1) / (len(stars) + 1)) for j in range(len(stars))] + [at(1.0)]
        drawn = [
            {
                "x": x,
                "y": y,
                "r": round((STAR_R[star["tier"]] if star["tested"] else STAR_R[None]) * GALAXY_STAR, 1),
            }
            for (x, y), star in zip(points[1:-1], stars, strict=True)
        ]
        end_x, end_y = points[-1]
        # The name just past the arm's end, away from the core, and written back towards it.
        away = math.hypot(end_x - middle, end_y - middle) or 1
        label_x = end_x + GALAXY_LABEL_GAP * (end_x - middle) / away
        label_y = end_y + GALAXY_LABEL_GAP * (end_y - middle) / away + 12
        anchor = "end" if end_x > middle + 60 else "start" if end_x < middle - 60 else "middle"
        arms.append(
            {
                "name": _short(course["course"], GALAXY_LABEL_CHARS),
                "path": "M" + " L".join(f"{x} {y}" for x, y in points),
                "stars": drawn,
                "label": (round(label_x, 1), round(label_y, 1)),
                "anchor": anchor,
            }
        )
    dust = []
    for i in range(GALAXY_DUST):
        a, b = _unit("galaxy", i)
        r, angle = (GALAXY / 2 - 12) * math.sqrt(a), 2 * math.pi * b
        dust.append((round(middle + r * math.cos(angle), 1), round(middle + r * math.sin(angle), 1)))
    return {"size": GALAXY, "middle": middle, "arms": arms, "dust": dust}


def solar_system(course: str, stars: Sequence[dict]) -> dict:
    """A course's system (D230): the sun in the middle, each star (a taught week) a planet on
    its own orbit, the first nearest, at the golden angle from the last, and each week's
    topics (`moons`, titles) as moons round its planet."""
    middle = SYSTEM / 2
    step = (SYSTEM_LAST - SYSTEM_FIRST) / max(len(stars) - 1, 1)
    first = 2 * math.pi * _unit(course, "orbit")[0]
    planets = []
    for j, star in enumerate(stars):
        orbit = SYSTEM_FIRST + j * step
        angle = first + j * GOLDEN
        x, y = middle + orbit * math.cos(angle), middle + orbit * math.sin(angle)
        r = (STAR_R[star["tier"]] if star["tested"] else STAR_R[None]) * SYSTEM_PLANET
        k = len(star.get("moons") or ())
        turn = 2 * math.pi * _unit(course, j)[1]
        moons = [
            {
                "x": round(x + (r + SYSTEM_MOON_GAP) * math.cos(turn + 2 * math.pi * q / k), 1),
                "y": round(y + (r + SYSTEM_MOON_GAP) * math.sin(turn + 2 * math.pi * q / k), 1),
                "r": SYSTEM_MOON,
            }
            for q in range(k)
        ]
        planets.append(
            {"x": round(x, 1), "y": round(y, 1), "r": round(r, 1), "orbit": round(orbit, 1), "moons": moons}
        )
    return {"size": SYSTEM, "middle": middle, "sun": SYSTEM_SUN, "planets": planets}


GALAXY_COMET = 462  # D232: how far from the core a friend's comet crosses, near the rim


def comet_places(keys: Sequence[str]) -> list[dict]:
    """D232: where each comet a friend left crosses the galaxy, near its rim, the same place on
    every visit (`_unit` of its key), turned to fly along the rim."""
    middle = GALAXY / 2
    out = []
    for key in keys:
        angle = 2 * math.pi * _unit("comet", key)[0]
        out.append(
            {
                "x": round(middle + GALAXY_COMET * math.cos(angle), 1),
                "y": round(middle + GALAXY_COMET * math.sin(angle), 1),
                "turn": round(math.degrees(angle) + 90, 1),
            }
        )
    return out
