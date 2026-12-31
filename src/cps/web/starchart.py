"""The map as the chart of a semester (DECISIONS.md D396): a course is a side of the sky, a week a ring, the
first in the middle, and a topic a star, joined to one taught shortly before it. Where the stars stand depends
on what is taught and when, never on what is remembered: as a semester goes on they light where they already
were. It is worked out once and kept."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache

SIZE = 1000  # the drawing's side, in its own units, as decorations are kept (`service.SKY_DECOR_SIZE`)
MIDDLE = SIZE / 2
RADIUS = 428  # of the sky the stars are in; round it a scale of ticks, and the courses' names
FIRST, LAST = 0.235, 0.96  # the first week's ring and the last one's, of that radius
LEAST_WEEKS = 6  # rings, for a semester of fewer
GAP = 0.16  # between two courses, in radians
APART = 0.17  # what a star keeps from another
CLEAR = 0.06  # and from a thread that is not its own
TRIED = 13  # places tried for each star
BAND = (1.066, 1.12)  # where a course's name is written, read from inside and, at the foot, from outside
LETTER = 22  # how wide a letter of it is, as they come
DUST = 260  # faint stars, in the sky and round it

Point = tuple[float, float]


def _crossing(a: Point, b: Point, c: Point, d: Point) -> bool:
    def side(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _off(p: Point, a: Point, b: Point) -> float:
    """How far `p` is from the thread between `a` and `b`."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1e-9)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _near(far: float, least: float, weight: float) -> float:
    return weight * max(0.0, least - far) ** 2


def _parent(p: Point, stars: list[Point], threads: list[tuple[int, int]]) -> tuple[float, int]:
    """Which of the three stars before it `p` is best joined to, and at what cost: a long thread, one that
    crosses another or one that passes by a star."""
    i = len(stars)

    def cost(j: int) -> float:
        q = stars[j]
        out = 1.1 * (math.dist(p, q) * (0.8 if j == i - 1 else 1)) ** 2
        out += 0.35 * sum(_crossing(p, q, stars[m], stars[n]) for m, n in threads[-9:])
        return out + sum(_near(_off(stars[n], p, q), CLEAR, 120) for n in range(max(0, i - 9), i) if n != j)

    return min((cost(j), j) for j in range(max(0, i - 3), i))


def _side(name: str, taught: Sequence[int], start: float, end: float, weeks: int) -> tuple[list, list]:
    """One course's stars, in the order they were taught, and its threads: of a few places on its ring each
    star has the one where it stands clear of the others and its thread is short and crosses none."""
    draw = random.Random(name)
    of_week = Counter(taught)
    seen: Counter[int] = Counter()
    crowded = max(of_week.values(), default=0) > 3  # many topics in one week: their order is their ring
    stars: list[Point] = []
    threads: list[tuple[int, int]] = []
    turning, angle = draw.choice((-1, 1)), draw.uniform(start, end)
    for i, week in enumerate(taught):
        far = i / (len(taught) - 1) * (weeks - 1) if crowded else week + 0.7 * seen[week] / of_week[week]
        seen[week] += 1
        r = min(LAST, FIRST + (LAST - FIRST) * far / (weeks - 1))
        low, high = start + 0.055 / r, end - 0.055 / r
        # It wanders from side to side as it goes out, so that the course fills its part of the sky.
        step = draw.uniform(0.12, 0.27) / r
        if not low <= angle + turning * step <= high or draw.random() < (0.16 if high - low < 4 else 0.05):
            turning = -turning
        angle = max(low, min(high, angle + turning * step))
        tried = []
        for k in range(TRIED):
            a = max(low, min(high, angle + (k + draw.uniform(-0.4, 0.4) - TRIED // 2) * 0.05 / r))
            p = (r * math.cos(a), r * math.sin(a))
            cost, to = _parent(p, stars, threads) if stars else (0.0, -1)
            cost += 0.9 * ((a - angle) * r) ** 2 + sum(_near(math.dist(p, q), APART, 36) for q in stars)
            cost += sum(_near(_off(p, stars[m], stars[n]), CLEAR, 120) for m, n in threads[-9:])
            tried.append((cost, a, p, to))
        _cost, angle, place, parent = min(tried)
        stars.append(place)
        if parent >= 0:
            threads.append((parent, i))
    return stars, threads


@lru_cache(maxsize=512)
def layout(courses: tuple[tuple[str, tuple[int, ...]], ...]) -> dict:
    """The sky of `courses`, each a name and the weeks (from 0) its topics were taught in, in order: in a
    circle of radius one, each course's side, its stars and the threads between them."""
    weeks = max([LEAST_WEEKS, *(week + 1 for _name, taught in courses for week in taught)])
    whole = sum(7 + len(taught) for _name, taught in courses) or 1
    gap = GAP if len(courses) > 1 else 0.0
    at = -math.pi / 2 - math.pi * (7 + len(courses[0][1])) / whole if courses else 0.0
    sides = []
    for name, taught in courses:
        wide = 2 * math.pi * (7 + len(taught)) / whole
        start, end = at + gap / 2, at + wide - gap / 2
        at += wide
        stars, threads = _side(name, taught, start, end, weeks)
        sides.append({"from": start, "to": end, "stars": stars, "threads": threads})
    return {"weeks": weeks, "sides": sides}


def _joined(points: Sequence[Point]) -> list[tuple[int, int]]:
    """Each joined to the nearest of the three before it, where that crosses nothing."""
    threads: list[tuple[int, int]] = []
    for i, p in enumerate(points[1:], 1):
        last = range(max(0, i - 3), i)
        near = sorted((math.dist(p, points[j]) * (0.8 if j == i - 1 else 1), j) for j in last)
        for _far, j in near:
            if not any(_crossing(p, points[j], points[m], points[n]) for m, n in threads):
                break
        else:
            j = near[0][1]
        threads.append((j, i))
    return threads


def _at(angle: float, r: float) -> str:
    return f"{MIDDLE + r * math.cos(angle):.1f} {MIDDLE + r * math.sin(angle):.1f}"


def _arc(start: float, end: float, r: float, back: bool = False) -> str:
    """An arc from `start` to `end`; `back`, the other way, for what is read at the foot of the circle."""
    a, b = (end, start) if back else (start, end)
    return f"M{_at(a, r)}A{r:.1f} {r:.1f} 0 {int(end - start > math.pi)} {int(not back)} {_at(b, r)}"


def _part(start: float, end: float) -> str:
    """A course's part of the sky, as a shape: from the middle's circle to the rim."""
    end = min(end, start + 2 * math.pi - 1e-3)
    inner, outer = RADIUS * 0.1, RADIUS * 1.035
    back = f"A{inner:.1f} {inner:.1f} 0 {int(end - start > math.pi)} 0 {_at(start, inner)}Z"
    return f"{_arc(start, end, outer)}L{_at(end, inner)}{back}"


def _name(name: str, wide: float) -> str:
    """A course's name, no longer than the arc it is written on: whole words, where they are enough to tell
    it."""
    most = int(min(wide, math.pi) * RADIUS * BAND[0] / LETTER)
    if len(name) <= most:
        return name
    words = name[:most].split()[: None if name[most - 1 : most + 1].isspace() else -1]
    while words and words[-1].islower() and len(words[-1]) <= 3:  # "Philosophy of"
        words.pop()
    kept = " ".join(words)
    return (kept if len(kept) >= most / 2 else name[: most - 1].rstrip()) + "…"


def chart(courses: Sequence[Mapping], *, weekly: bool = False) -> dict:
    """The drawing of `courses`, each a `name` and the `weeks` (from 0) its topics were taught in, in order:
    the weeks' rings, and for each course its part of the sky, the arc its name is written on, its stars and
    their threads, in units of a square of `SIZE`. With `weekly` a course has one star a week, where the first
    of that week's stands: what a friend who visits is shown."""
    sky = layout(tuple((c["name"], tuple(c["weeks"])) for c in courses))
    sides = []
    for course, side in zip(courses, sky["sides"], strict=True):
        start, end, weeks = side["from"], side["to"], course["weeks"]
        kept = [i for i, week in enumerate(weeks) if not weekly or week not in weeks[:i]]
        points = [side["stars"][i] for i in kept]
        stars = [(round(MIDDLE + RADIUS * x, 1), round(MIDDLE + RADIUS * y, 1)) for x, y in points]
        low = math.sin((start + end) / 2) > 0.25
        sides.append(
            {
                "name": _name(course["name"], end - start),
                "arc": _arc(start, min(end, start + 2 * math.pi - 1e-3), RADIUS * BAND[low], low),
                "part": _part(start, end),
                "edge": f"M{_at(start - GAP / 2, RADIUS * 0.1)}L{_at(start - GAP / 2, RADIUS * 1.035)}"
                if len(courses) > 1
                else "",
                "stars": stars,
                "threads": [
                    {"from": a, "to": b, "d": f"M{stars[a][0]} {stars[a][1]}L{stars[b][0]} {stars[b][1]}"}
                    for a, b in (_joined(points) if weekly else side["threads"])
                ],
            }
        )
    rings = (FIRST + (LAST - FIRST) * week / (sky["weeks"] - 1) for week in range(sky["weeks"]))
    return {
        "size": SIZE,
        "middle": MIDDLE,
        "radius": RADIUS,
        "rings": [{"r": round(RADIUS * r, 1), "strong": week % 4 == 0} for week, r in enumerate(rings)],
        "sides": sides,
        "dust": dust(),
        "corridors": [side["from"] - GAP / 2 for side in sky["sides"]],
    }


@lru_cache(maxsize=1)
def dust() -> list[str]:
    """The faint stars, from the smallest: each size is one line of dots. Past the square too, as a phone's
    page is taller and a computer's wider."""
    draw = random.Random("dust")
    lines = ["", "", ""]
    for i in range(DUST):
        x, y = draw.uniform(-620, SIZE + 620), draw.uniform(-620, SIZE + 620)
        lines[0 if i % 8 < 5 else 1 if i % 8 < 7 else 2] += f"M{x:.0f} {y:.0f}h0"
    return lines


def comet_places(keys: Sequence[str], corridors: Sequence[float]) -> list[dict]:
    """D232: where each comet a friend left crosses the sky: between two courses, where no star is, the same
    place at every visit, turned to fly outwards."""
    out = []
    for key in keys:
        draw = random.Random(f"comet {key}")
        angle, r = draw.choice(list(corridors) or [0.0]), RADIUS * draw.uniform(0.45, 0.9)
        out.append(
            {
                "x": round(MIDDLE + r * math.cos(angle), 1),
                "y": round(MIDDLE + r * math.sin(angle), 1),
                "turn": round(math.degrees(angle) + 135, 1),
            }
        )
    return out
