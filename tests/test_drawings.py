"""
The app's own drawings (DECISIONS.md D345), each made many times over: one right answer among others that are
not, worked out here again another way from what was drawn, never from the rule that drew it. A drawing that
teaches something false is worse than none.
"""

from __future__ import annotations

import itertools
import math
import random
import re
import statistics
import time
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import pytest

from cps import drawings, i18n
from cps.drawings import analysis
from cps.drawings.sheet import Drawing

KEYS = sorted(drawings.SCENES)
TIMES = 40
Point = tuple[float, float]


def made(key: str, times: int = TIMES) -> Iterator[Drawing]:
    for k in range(times):
        yield drawings.SCENES[key].draw(random.Random(f"{key} {k}"))


# --------------------------------------------------------------------------------------------- #
# Reading a drawing back
# --------------------------------------------------------------------------------------------- #


def spots(d: Drawing) -> list[ET.Element]:
    return [g for g in ET.fromstring(d.svg).iter("g") if g.get("class") == "spot"]


def tapped(d: Drawing) -> list[str]:
    """What the places to tap that are right are called."""
    return [g.get("aria-label", "") for g in spots(d) if g.get("data-right") == "1"]


def right(d: Drawing) -> str:
    """The words of the right answer."""
    return next(o.text for o in d.options if o.right)


def picture(d: Drawing) -> str:
    """The drawing that is the right answer."""
    return next(o.svg for o in d.options if o.right)


def points(d: str) -> list[Point]:
    numbers = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]
    return list(zip(numbers[::2], numbers[1::2], strict=True))


def lines(svg: str, cls: str) -> list[list[Point]]:
    """The lines drawn with a class, each as its points."""
    return [points(p.get("d", "")) for p in ET.fromstring(svg).iter("path") if p.get("class") == cls]


def texts(svg: str) -> list[tuple[str, float, float]]:
    """The words written on a drawing, and where."""
    found = ET.fromstring(svg).iter("text")
    return [("".join(t.itertext()), float(t.get("x", 0)), float(t.get("y", 0))) for t in found]


def value(text: str) -> float:
    """A number as the app writes it."""
    return float(text.replace("−", "-").replace("%", "").strip())


def back(p: Point, x: Point, y: Point, w: float = 320, h: float | None = None, pad: float = 8) -> Point:
    """A place on the sheet as the point of the plane it stands for."""
    sx = (w - 2 * pad) / (x[1] - x[0])
    sy = sx if h is None else (h - 2 * pad) / (y[1] - y[0])
    return x[0] + (p[0] - pad) / sx, y[1] - (p[1] - pad) / sy


def turned(p: Point, angle: float) -> Point:
    c, s = math.cos(angle), math.sin(angle)
    return c * p[0] - s * p[1], s * p[0] + c * p[1]


# --------------------------------------------------------------------------------------------- #
# Every one of them
# --------------------------------------------------------------------------------------------- #


@pytest.mark.parametrize("key", KEYS)
def test_a_drawing_asks_one_thing_with_one_answer_and_stays_on_its_sheet(key):
    seen = set()
    rights = {"support-vectors": {3}, "extrema": {1, 2}}.get(key, {1})
    for d in made(key):
        for words in (d.ask, d.why, *(o.text for o in d.options)):
            outside = re.sub(r"\$[^$]*\$", "", words)
            assert "{" not in outside and "}" not in outside and "nan" not in outside.split()
        assert d.ask.strip() and d.why.strip()
        if d.tap:
            answers = [g.get("data-right") for g in spots(d)]
            assert answers.count("1") in rights and answers.count("0") >= 2
        else:
            assert 3 <= len(d.options) <= 4 and sum(o.right for o in d.options) == 1
            assert len({(o.text, o.svg) for o in d.options}) == len(d.options)
            assert all(bool(o.text) != bool(o.svg) for o in d.options) and not (d.svg and spots(d))
        for svg in (d.svg, *(o.svg for o in d.options)):
            if not svg:
                continue
            root = ET.fromstring(svg)  # well written, or this raises
            assert not re.search(r"\b(nan|inf)\b", svg)
            _x, _y, w, h = map(float, root.get("viewBox", "").split())
            for e in root.iter():
                for across, down in (("cx", "cy"), ("x", "y"), ("x1", "y1"), ("x2", "y2")):
                    if e.get(across) is not None:
                        x, y = float(e.get(across, 0)), float(e.get(down, 0))
                        assert -3 <= x <= w + 3 and -3 <= y <= h + 3, (key, e.tag, e.attrib)
        assert d.svg == "" or 'aria-label="' in d.svg.split(">", 1)[0]
        seen.add((d.ask, d.svg, tuple(o.svg or o.text for o in d.options)))
    assert len(seen) > TIMES // 5, "new numbers each time"


@pytest.mark.parametrize("lang", ["it", "fr", "es"])
def test_a_drawing_is_the_same_in_each_language_but_for_its_words(lang):
    for key in KEYS:
        for d, again in zip(made(key, 3), made(key, 3), strict=True):
            assert (d.ask, d.svg) == (again.ask, again.svg)  # the same numbers, from the same place to start
        with i18n.use(lang):
            said = list(made(key, 3))
            name = i18n._(drawings.SCENES[key].name)
        for d, other in zip(made(key, 3), said, strict=True):
            assert other.ask != d.ask and other.why != d.why, key
            assert [o.right for o in d.options] == [o.right for o in other.options]
            if d.tap:
                assert [g.get("data-right") for g in spots(d)] == [g.get("data-right") for g in spots(other)]
        assert name


# --------------------------------------------------------------------------------------------- #
# The answers, worked out again
# --------------------------------------------------------------------------------------------- #

CHECKS: dict[str, Callable[[Drawing, dict[str, Any]], None]] = {}


def checks(key: str) -> Callable[[Callable[[Drawing, dict[str, Any]], None]], None]:
    def kept(check: Callable[[Drawing, dict[str, Any]], None]) -> None:
        CHECKS[key] = check

    return kept


def test_no_drawing_goes_unchecked():
    assert sorted(CHECKS) == KEYS


@pytest.mark.parametrize("key", KEYS)
def test_the_answer_worked_out_another_way_is_the_one_marked_right(key):
    for d in made(key):
        CHECKS[key](d, d.facts)


# -- algebra ------------------------------------------------------------------------------------


def _matrix(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


@checks("linear-map")
def _(d, f):
    (a, b), (c, e) = f["matrix"]
    if "pmatrix" in right(d):
        assert _matrix(right(d)) == [a, b, c, e]
        assert all(_matrix(o.text) != [a, b, c, e] for o in d.options if not o.right)
        return
    det = a * e - b * c
    keeps = abs(a * a + c * c - 1) < 1e-9 and abs(b * b + e * e - 1) < 1e-9 and abs(a * b + c * e) < 1e-9
    kind = ("rotation" if det > 0 else "reflection") if keeps else "projection" if abs(det) < 1e-9 else \
        "shear" if abs(det - 1) < 1e-9 else "scaling" if b == c == 0 else "?"  # fmt: skip
    assert right(d) == f"A {kind}"


@checks("eigenvectors")
def _(d, f):
    def across(pair):
        (x, y), (u, v) = pair
        return abs(x * v - y * u) / math.hypot(x, y) / math.hypot(u, v)

    if "good" in f:
        assert across(f["good"]) < 1e-9 and all(across(w) > 0.5 for w in f["bad"])
    else:
        said = right(d).strip("$").replace(r"\frac{1}{2}", "0.5")
        assert float(said) == f["value"]


@checks("determinant")
def _(d, f):
    a, b = f["a"], f["b"]
    corners = [(0, 0), a, (a[0] + b[0], a[1] + b[1]), b]
    area = sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(corners, corners[1:] + corners[:1], strict=True)) / 2
    assert value(right(d)) == area and all(value(o.text) != area for o in d.options if not o.right)


@checks("basis")
def _(d, f):
    def spans(vectors):
        (x, y), *rest = vectors
        return len(vectors) == 2 and abs(x * rest[0][1] - y * rest[0][0]) > 0.5

    assert spans(f["good"]) and not any(spans(w) for w in f["bad"])


@checks("subspace")
def _(d, f):
    inside = {
        "line": lambda p: abs(p[1] - 0.7 * p[0]) < 1e-9,
        "off": lambda p: abs(p[1] - 0.7 * p[0] - 1) < 1e-9,
        "cross": lambda p: abs(abs(p[1]) - 0.7 * abs(p[0])) < 1e-9,
        "disc": lambda p: math.hypot(*p) <= 1.3,
        "quarter": lambda p: p[0] >= 0 and p[1] >= 0,
    }
    some = [(x / 2, x / 2 * s * 0.7 + up) for x in range(-4, 5) for s in (-1, 1) for up in (0, 1)]
    some += [(x / 2, y / 2) for x in range(-4, 5) for y in range(-4, 5)]

    def closed(kind):
        mine = [p for p in some if inside[kind](p)]
        return all(inside[kind]((p[0] + q[0], p[1] + q[1])) for p in mine for q in mine) and all(
            inside[kind]((-3 * p[0], -3 * p[1])) for p in mine
        )

    assert closed("line") and not any(closed(k) for k in f["kinds"]) and len(set(f["kinds"])) == 3


@checks("projection")
def _(d, f):
    u = (f["flip"] * math.cos(f["line"]), math.sin(f["line"]))
    along = f["v"][0] * u[0] + f["v"][1] * u[1]
    assert math.dist(f["foot"], (along * u[0], along * u[1])) < 1e-9
    near = sorted(math.dist(p, f["v"]) for p in f["others"])
    assert math.dist(f["foot"], f["v"]) == near[0] < near[1] - 0.05


@checks("quadratic-form")
def _(d, f):
    levels = [value(t) for t, _x, _y in texts(d.svg) if re.fullmatch(r"−?\d+", t)]
    signs = {x > 0 for x in levels if x} | {None for x in levels if not x}
    drawn = {(True,): "(2, 0)", (False,): "(0, 2)", (False, True): "(1, 1)", (True, None): "(1, 0)"}
    assert right(d) == f"${drawn[tuple(sorted(signs, key=lambda s: (s is None, s or False)))]}$"


@checks("matrices")
def _(d, f):
    def is_(kind, m):
        pairs = [(i, j) for i in range(4) for j in range(4)]
        return {
            "symmetric": all(m[i][j] == m[j][i] for i, j in pairs),
            "anti": all(m[i][j] == -m[j][i] for i, j in pairs),
            "upper": all(m[i][j] == 0 for i, j in pairs if i > j),
            "lower": all(m[i][j] == 0 for i, j in pairs if i < j),
        }[kind]

    assert [k for k, m in f["grids"].items() if is_(f["kind"], m)] == [f["kind"]]
    shown = [value(t) for t, _x, _y in texts(picture(d))]
    assert shown == [x for row in f["grids"][f["kind"]] for x in row]


@checks("linear-system")
def _(d, f):
    normals = [((-math.sin(a), math.cos(a)), off) for a, off in f["lines"]]
    (n, p), (m, q) = normals[:2]
    det = n[0] * m[1] - n[1] * m[0]
    if abs(det) < 1e-9:
        many = "Infinitely many" if abs(p - q) < 1e-9 else "None at all"
    else:
        x, y = (p * m[1] - q * n[1]) / det, (n[0] * q - m[0] * p) / det
        on = all(abs(u[0] * x + u[1] * y - r) < 1e-9 for u, r in normals)
        many = "Exactly one" if on else "None at all"
    assert right(d) == many


@checks("kernel-image")
def _(d, f):
    if f["form"] == "sizes":
        # A map with that kernel, made of rows of 0 and 1: how many of them say something new.
        assert int(right(d)) == len([k for k in range(f["n"]) if k >= f["k"]]) and int(right(d)) <= f["f"]
        shown = [t for t, _x, _y in texts(d.svg) if t.startswith("dim")]
        assert shown == [f"dim {f['n']}", f"dim {f['k']}", "dim ?", f"dim {f['f']}"]
    else:
        assert tapped(d) == [{"kernel": "ker", "image": "im"}[f["form"]]] and f["form"] in d.ask


@checks("injective")
def _(d, f):
    hit = [f["arrows"].count(j) for j in range(f["m"])]
    one, onto = max(hit) <= 1, min(hit) >= 1
    assert (
        right(d)
        == {
            (True, False): "Injective, not surjective",
            (False, True): "Surjective, not injective",
            (True, True): "Bijective",
            (False, False): "Neither injective nor surjective",
        }[one, onto]
    )


@checks("divisors")
def _(d, f):
    every = [x for x in range(1, f["n"] + 1) if f["n"] % x == 0]
    a, b = f["a"], f["b"]
    assert a % b and b % a  # neither above the other, or there would be nothing to look for
    if f["up"]:
        above = [x for x in every if x % a == 0 and x % b == 0]
        best = [x for x in above if all(y % x == 0 for y in above)]
    else:
        below = [x for x in every if a % x == 0 and b % x == 0]
        best = [x for x in below if all(x % y == 0 for y in below)]
    assert tapped(d) == [str(x) for x in best]


@checks("modular")
def _(d, f):
    at, n = 0, f["n"]
    if f["form"] == "inverse":
        [x] = [k for k in range(n) if sum(f["a"] for _k in range(k)) % n == 1]
        assert tapped(d) == [str(x)]
        return
    for _step in range(f["a"] + f["b"] if f["form"] == "sum" else f["a"] * f["b"]):
        at = 0 if at == n - 1 else at + 1
    assert tapped(d) == [str(at)]


@checks("sets")
def _(d, f):
    rules = {
        r"$A \cap B$": lambda a, b: a and b,
        r"$A \cup B$": lambda a, b: a or b,
        r"$A \setminus B$": lambda a, b: a and not b,
        r"$B \setminus A$": lambda a, b: b and not a,
        r"$A \triangle B$": lambda a, b: a != b,
        r"$\overline{A \cup B}$": lambda a, b: not (a or b),
        r"$\overline{A \cap B}$": lambda a, b: not (a and b),
        r"$\overline{A}$": lambda a, b: not a,
    }
    where = {"a": (True, False), "b": (False, True), "both": (True, True), "out": (False, False)}
    same = [o for o in d.options if {k for k, v in where.items() if rules[o.text](*v)} == set(f["parts"])]
    assert [o.right for o in same] == [True]


@checks("complex-numbers")
def _(d, f):
    x, y = f["z"].real, f["z"].imag
    said = {"$iz$": (-y, x), "$-z$": (-x, -y), r"$\overline{z}$": (x, -y), r"$\frac{z}{i}$": (y, -x)}
    assert math.dist((f["right"].real, f["right"].imag), said[f["asked"]]) < 1e-9 and f["asked"] in d.ask
    [spot] = [g for g in spots(d) if g.get("data-right") == "1"]
    dot = next(c for c in spot.iter("circle") if c.get("class") == "fl kb")
    p = back((float(dot.get("cx")), float(dot.get("cy"))), (-3.2, 3.2), (-2.35, 2.35))
    assert math.dist(p, said[f["asked"]]) < 0.02


@checks("symmetries")
def _(d, f):
    corners = f["points"]
    n = len(corners)
    middle = (sum(x for x, _y in corners) / n, sum(y for _x, y in corners) / n)
    away = [(x - middle[0], y - middle[1]) for x, y in corners]
    first = max(range(n), key=lambda i: math.hypot(*away[i]))
    kept = {"turn": 0, "flip": 0}
    for to in away:
        if abs(math.hypot(*to) - math.hypot(*away[first])) > 1e-6:
            continue
        for kind, sign in (("turn", 1), ("flip", -1)):
            angle = math.atan2(to[1], to[0]) - sign * math.atan2(away[first][1], away[first][0])
            moved = [turned((x, sign * y), angle) for x, y in away]
            kept[kind] += all(min(math.dist(p, q) for q in away) < 1e-6 for p in moved)
    assert (kept["turn"], kept["flip"]) == (f["turns"], f["flips"])
    assert int(right(d)) == kept["turn"] + kept["flip"]


@checks("permutations")
def _(d, f):
    def read(text):
        to = {k: k for k in range(1, 6)}
        for cycle in re.findall(r"\(([\d ]+)\)", text):
            inside = [int(x) for x in cycle.split()]
            to |= dict(zip(inside, inside[1:] + inside[:1], strict=True))
        return tuple(to[k] for k in range(1, 6))

    assert [read(o.text) == f["sigma"] for o in d.options] == [o.right for o in d.options]


# -- analysis -----------------------------------------------------------------------------------


@checks("derivative")
def _(d, f):
    slopes = [(b - a) / (2 * f["step"]) for a, b in zip(f["f"], f["f"][2:], strict=False)]
    shown = f["derivative"][1:-1]
    top = max(map(abs, shown))
    assert max(abs(a - b) for a, b in zip(slopes, shown, strict=True)) < 0.08 * top
    for wrong in f["wrong_ones"]:
        assert max(abs(a - b) for a, b in zip(slopes, wrong[1:-1], strict=True)) > 0.3 * top


class _Heard:
    """What a function's drawing says of it around 0, heard without drawing it."""

    def __init__(self) -> None:
        self.sides: dict[str, Callable[[float], float]] = {}
        self.dots: dict[str, float] = {}

    def graph(self, g, _cls, a=None, b=None, n=0):
        if a is None:
            self.sides["left"] = g
        if b is None:
            self.sides["right"] = g

    def dot(self, p, cls, _r):
        self.dots[cls] = p[1]


@checks("continuity")
def _(d, f):
    def what(kind):
        heard = _Heard()
        analysis._broken(kind, heard, 1.0)
        left, after = heard.sides["left"], heard.sides["right"]
        low, high = left(-1e-6), after(1e-6)
        if abs(low) > 1e3 and abs(high) > 1e3:
            assert low * high > 0  # the same way on both sides: it does not jump from one to the other
            return "It goes off to infinity"
        if abs(low - high) > 0.1:
            return "It jumps: left and right have different limits"
        if abs(heard.dots.get("fl ka", low) - low) > 0.1:
            return "It has a limit there, which is not its value"
        slopes = (left(0) - left(-1e-4)) / 1e-4, (after(1e-4) - after(0)) / 1e-4
        if abs(slopes[0] - slopes[1]) > 0.1:
            return "It is continuous there, but has no derivative"
        return "Nothing: it has a derivative there"

    if "kind" in f:
        assert right(d) == what(f["kind"])
    else:
        found = [what(k) for k in ("corner", *f["kinds"])]
        assert found.count("It is continuous there, but has no derivative") == 1 and len(set(found)) == 4


@checks("sequences")
def _(d, f):
    def kind(terms):
        end = terms[-12:]
        if max(end) - min(end) < 1e-3:
            return "converges"
        return "bounded" if max(map(abs, terms)) < 2 else "not bounded"

    kinds = {k: kind(v) for k, v in f["terms"].items()}
    asked = "converges" if "converges" in d.ask else "bounded"
    assert [k for k, v in kinds.items() if v == asked] == [f["kind"]]


@checks("integral")
def _(d, f):
    if "total" in f:
        assert value(right(d)) == sum(a if s > 0 else -a for a, s in zip(f["areas"], f["signs"], strict=True))
        return
    h = f["values"]  # at 0, 0.5, 1, …
    corners = [points(p.get("d")) for p in ET.fromstring(d.svg).iter("path") if p.get("class") == "wash kb"]
    tops = [[back(p, (-0.35, 5.35), (-0.25, 3.0), h=190)[1] for p in c[1:3]] for c in corners]
    where = {
        "At the left end": [(h[2 * i], h[2 * i]) for i in range(5)],
        "At the right end": [(h[2 * i + 2], h[2 * i + 2]) for i in range(5)],
        "In the middle": [(h[2 * i + 1], h[2 * i + 1]) for i in range(5)],
        "At both ends: trapezoids": [(h[2 * i], h[2 * i + 2]) for i in range(5)],
    }
    fits = [k for k, v in where.items() if all(math.dist(a, b) < 0.02 for a, b in zip(v, tops, strict=True))]
    assert fits == [right(d)]


@checks("taylor")
def _(d, f):
    exact = {"sin": lambda k: (0, 1, 0, -1)[k % 4], "cos": lambda k: (1, 0, -1, 0)[k % 4], "exp": lambda k: 1}
    order = int(right(d))
    for x in (-1.5, -0.4, 0.7, 2.0):
        terms = [exact[f["name"]](k) * x**k / math.factorial(k) for k in range(order + 1)]
        assert abs(f["polynomial"](x) - sum(terms)) < 1e-9
    assert exact[f["name"]](order) != 0  # or it would be the order before's too


@checks("extrema")
def _(d, f):
    g, h = f["f"], 1e-3
    for x, kind in f["kinds"].items():
        slope = (g(x + h) - g(x - h)) / (2 * h)
        left, after = g(x) - g(x - 0.1), g(x) - g(x + 0.1)
        if abs(slope) > 0.1:
            assert kind == "steep"
        else:
            assert kind == ("max" if min(left, after) > 0 else "min" if max(left, after) < 0 else "flat")
    answers = [g.get("data-right") == "1" for g in spots(d)]
    assert answers == [kind == f["asked"] for kind in f["kinds"].values()]


@checks("convexity")
def _(d, f):
    def bends(v):
        second = [a - 2 * b + c for a, b, c in zip(v, v[1:], v[2:], strict=False)]
        return "convex" if min(second) > 0 else "concave" if max(second) < 0 else "neither"

    assert [k for k, v in f["values"].items() if bends(v) == f["asked"]] == [f["asked"]] and f[
        "asked"
    ] in d.ask


@checks("gradient")
def _(d, f):
    def g(p):
        x, y = turned((p[0] - f["centre"][0], p[1] - f["centre"][1]), -f["turn"])
        return (1 if f["upward"] else -1) * math.hypot(x / f["a"], y / f["b"])

    x, y = f["p"]
    slope = (g((x + 1e-5, y)) - g((x - 1e-5, y))) / 2e-5, (g((x, y + 1e-5)) - g((x, y - 1e-5))) / 2e-5
    long = math.hypot(*slope)
    assert math.dist((slope[0] / long, slope[1] / long), f["right"]) < 1e-4


@checks("critical-points")
def _(d, f):
    shown = [
        (value(t), turned(back((x, y), (-3.3, 3.3), (-2.2, 2.2)), -f["turn"])) for t, x, y in texts(d.svg)
    ]
    away = [(math.hypot(x / 0.85, y / 0.52), v) for v, (x, y) in shown]
    levels = [v for _r, v in sorted(away)]
    if right(d) in ("A minimum", "A maximum"):
        assert levels == sorted(levels, reverse=right(d) == "A maximum") and len(levels) >= 3
    elif right(d) == "A saddle point":
        assert all((v > 5) == (abs(x) > abs(y)) for v, (x, y) in shown) and {v > 5 for v in levels} == {
            True,
            False,
        }
    else:
        assert all(abs((v - 5) * 0.85 - y) < 0.05 for v, (_x, y) in shown) and len(shown) >= 3


@checks("function-convergence")
def _(d, f):
    g, n = f["f"], 3000
    close = [k / (40 * n) for k in range(200)]  # where a bump that thin would be
    highest = max(abs(g(n, x)) for x in (*(k / 400 for k in range(401)), *close))
    at_each = all(abs(g(m, k / 100)) < 0.05 for k in range(101) for m in range(n, n + 8))
    assert right(d) == (
        "Uniformly" if highest < 0.05 else "At each point, but not uniformly" if at_each else "Not at all"
    )


SETS = {  # what each drawn set is, by hand
    "open": {"open", "convex", "bounded", "connected"},
    "closed": {"closed", "convex", "bounded", "connected"},
    "half": {"bounded", "connected", "convex"},
    "dot": {"bounded"},
    "plane": {"closed", "convex", "connected"},
    "ring": {"bounded", "connected"},
    "solid ring": {"closed", "bounded", "connected"},
    "two": {"closed", "bounded"},
    "ell": {"closed", "bounded", "connected"},
    "leaf": {"closed", "bounded", "connected", "convex"},
}


@checks("open-closed")
def _(d, f):
    def fits(kind):
        return {
            "open": "open" in SETS[kind],
            "closed": "closed" in SETS[kind],
            "compact": {"closed", "bounded"} <= SETS[kind],
            "convex": "convex" in SETS[kind],
            "connected": "connected" not in SETS[kind],
        }[f["form"]]

    assert fits(f["good"]) and not any(fits(k) for k in f["bad"])


@checks("norms")
def _(d, f):
    ball = f["points"]
    norms = {
        "$|x| + |y|$": lambda x, y: abs(x) + abs(y),
        r"$\sqrt{x^2 + y^2}$": math.hypot,
        r"$\max(|x|, |y|)$": lambda x, y: max(abs(x), abs(y)),
    }
    fits = [k for k, g in norms.items() if all(abs(g(x, y) - 1) < 1e-9 for x, y in ball)]
    if len(ball) == 4:  # the square's corners alone: its sides are at 1 too
        fits = [k for k in fits if abs(norms[k](1.0, 0.3) - 1) < 1e-9]
    assert fits == ([right(d)] if "$" in right(d) else [])
    if not fits:
        p, q = (1.0, 0.0), (0.0, 1.0)
        middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        assert math.sqrt(abs(middle[0])) + math.sqrt(abs(middle[1])) > 1  # between two of its points, outside


@checks("phase-portrait")
def _(d, f):
    a, b, c, e = f["matrix"]
    trace, det = a + e, a * e - b * c
    if det < 0:
        kind = "A saddle"
    elif trace == 0:
        kind = "A centre"
    else:
        turns = trace * trace < 4 * det
        kind = (
            f"A{'' if trace < 0 else 'n un'}{' ' if trace < 0 else ''}stable {'spiral' if turns else 'node'}"
        )
    assert right(d) == kind


@checks("slope-field")
def _(d, f):
    rules = {
        "$y' = y$": lambda x, y: y, "$y' = -y$": lambda x, y: -y, "$y' = x$": lambda x, y: x,
        "$y' = -x$": lambda x, y: -x, "$y' = x + y$": lambda x, y: x + y, "$y' = xy$": lambda x, y: x * y,
        "$y' = 1 - y$": lambda x, y: 1 - y, "$y' = y - x$": lambda x, y: y - x,
    }  # fmt: skip
    drawn = []
    for e in ET.fromstring(d.svg).iter("line"):
        if e.get("class") == "ln ka short":
            p = back((float(e.get("x1")), float(e.get("y1"))), (-3.3, 3.3), (-2.3, 2.3))
            q = back((float(e.get("x2")), float(e.get("y2"))), (-3.3, 3.3), (-2.3, 2.3))
            drawn.append(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, math.atan2(q[1] - p[1], q[0] - p[0])))
    assert len(drawn) == 13 * 9
    fits = [o for o in d.options if all(abs(math.atan(rules[o.text](x, y)) - a) < 0.04 for x, y, a in drawn)]
    assert [o.right for o in fits] == [True]


@checks("fourier")
def _(d, f):
    [curve] = lines(d.svg, "ln ka")
    step = [back(p, (-0.4, 3 * math.pi), (-1.5, 1.5), h=170) for p in curve]
    first = [y for x, y in step if 0 < x < math.pi]
    bumps = [k for k in range(6, len(first) - 6) if first[k - 1] < first[k] == max(first[k - 6 : k + 7])]
    assert str(len(bumps)) == right(d)


@checks("power-series")
def _(d, f):
    kinds = [
        "in" if math.hypot(*p) < 1.45 else "out" if math.hypot(*p) > 1.55 else "edge" for p, _k in f["places"]
    ]
    assert kinds == [k for _p, k in f["places"]] and kinds.count(f["form"]) == 1
    words = {"in": "surely converges", "out": "surely diverges", "edge": "does not tell"}
    assert words[f["form"]] in d.ask


@checks("mean-value")
def _(d, f):
    g, a, b = f["f"], f["a"], f["b"]
    chord = (g(b) - g(a)) / (b - a)
    off = [abs((g(x + 1e-5) - g(x - 1e-5)) / 2e-5 - chord) for x in (f["c"], *f["others"])]
    assert off[0] < 2e-3 and min(off[1:]) > 0.05 and a < f["c"] < b


@checks("known-graphs")
def _(d, f):
    rules = {
        r"$y = \ln x$": lambda x: math.log(x) if x > 0 else math.nan, "$y = e^x$": math.exp,
        r"$y = \sqrt{x}$": lambda x: math.sqrt(x) if x >= 0 else math.nan,
        r"$y = \frac{1}{x}$": lambda x: 1 / x if x else math.nan, "$y = x^3$": lambda x: x**3,
        r"$y = \arctan x$": math.atan, r"$y = |x|$": abs, r"$y = \sin x$": math.sin,
    }  # fmt: skip

    def on(svg, name):
        seen = [back(p, (-3.2, 3.2), (-2.4, 2.4), w=150, pad=5) for line in lines(svg, "ln ka") for p in line]
        inner = [
            p for p in seen if abs(p[1]) < 2.2 and abs(rules[name](p[0] + 1e-3) - rules[name](p[0])) < 0.02
        ]
        return len(inner) > 8 and all(abs(rules[name](x) - y) < 0.12 for x, y in inner)

    assert [on(o.svg, f["asked"]) for o in d.options] == [o.right for o in d.options]


@checks("lagrange")
def _(d, f):
    heights = [-f["level"](f["on"](t)) for t in f["places"]]
    assert f["places"][heights.index(max(heights))] == f["best"]
    around = [-f["level"](f["on"](f["best"] + k / 50)) for k in range(-60, 61)]
    assert max(around) - max(heights) < 1e-3


# -- probability --------------------------------------------------------------------------------


def _bell(x: float, mean: float = 0, sd: float = 1) -> float:
    return statistics.NormalDist(mean, sd).pdf(x)


@checks("distributions")
def _(d, f):
    bars = [points(p.get("d")) for p in ET.fromstring(d.svg).iter("path") if p.get("class") == "wash ka"]
    if len(bars) > 1:
        high = [c[0][1] - c[1][1] for c in bars]
        shares = [b / a for a, b in itertools.pairwise(high) if a > 12 and b > 12]
        kind = "Geometric" if max(shares) < 1 and max(shares) - min(shares) < 0.12 else "Binomial"
        assert kind == right(d) and (kind == "Geometric" or max(shares) > 1.2 > 0.8 > min(shares))
        return
    [curve] = [max(lines(d.svg, "ln ka"), key=len)]
    shown = [back(p, (-0.9, 10.9), (-0.06, 1.08), h=160) for p in curve]
    if len(shown) < 8:
        assert right(d) == "Uniform"
    elif shown[0][1] > 0.9:
        logs = [(x, math.log(y)) for x, y in shown if y > 0.1]
        assert abs(statistics.correlation(*zip(*logs, strict=True))) > 0.999 and right(d) == "Exponential"
    else:
        top = max(shown, key=lambda p: p[1])[0]
        sides = [[p for p in shown if (p[0] - top) * s > 0 and p[1] > 0.3] for s in (-1, 1)]
        assert abs(len(sides[0]) - len(sides[1])) <= 2 and right(d) == "Normal (Gaussian)"


@checks("normal-areas")
def _(d, f):
    standard = statistics.NormalDist()
    share = 100 * (standard.cdf(f["zone"][1]) - standard.cdf(f["zone"][0]))
    off = {o.text: abs(value(o.text) - share) for o in d.options}
    assert min(off, key=off.get) == right(d) and off[right(d)] < 0.55


@checks("box-plot")
def _(d, f):
    at = f["at"]
    low, high = sorted((at["q1"], at["q3"]))
    reach = 1.5 * (high - low)
    assert low < at["median"] < high
    assert not low - reach <= at["far"] <= high + reach  # an outlier by the rule for one
    assert all(low - reach <= at[k] <= high + reach for k in ("low", "high"))
    wanted = {"median": at["median"], "far": at["far"], "q1": low, "q3": high}[f["asked"]]
    assert at[f["target"]] == wanted
    [spot] = [g for g in spots(d) if g.get("data-right") == "1"]
    ring = next(c for c in spot.iter("circle") if c.get("class") == "mark")
    assert abs(float(ring.get("cx")) - wanted) < 0.1


@checks("correlation")
def _(d, f):
    found = statistics.correlation(*zip(*f["points"], strict=True))
    off = {o.text: abs(value(o.text) - found) for o in d.options}
    assert min(off, key=off.get) == right(d) and off[right(d)] < 0.02


@checks("test-errors")
def _(d, f):
    [spot] = [g for g in spots(d) if g.get("data-right") == "1"]
    edge = [back(p, (-4.4, 4.4), (-0.055, 0.485), h=196) for p in points(next(spot.iter("path")).get("d"))]
    middle = [p for p in edge if p[1] > 0.01]
    under = "H1" if all(abs(_bell(x, 1.45) - y) < 0.01 for x, y in middle) else "H0"
    assert under == "H1" or all(abs(_bell(x, -1.45) - y) < 0.01 for x, y in middle)
    past = statistics.fmean(x for x, _y in edge) > f["cut"]
    assert {"alpha": ("H0", True), "beta": ("H1", False), "power": ("H1", True)}[f["asked"]] == (under, past)


@checks("confidence-intervals")
def _(d, f):
    misses = [k for k, x in enumerate(f["centres"]) if not x - f["half"] <= 160 <= x + f["half"]]
    assert misses == [f["miss"]] == [k for k, g in enumerate(spots(d)) if g.get("data-right") == "1"]


@checks("probability-tree")
def _(d, f):
    a, b, c = f["a"], f["b"], f["c"]
    leaves = {
        ("A", "B"): a * b,
        ("A", "-"): a * (1 - b),
        ("-", "B"): (1 - a) * c,
        ("-", "-"): (1 - a) * (1 - c),
    }
    in_b = sum(p for k, p in leaves.items() if k[1] == "B")
    found = {"$P(B)$": in_b, "$P(A | B)$": leaves["A", "B"] / in_b, r"$P(A \cap B)$": leaves["A", "B"]}
    [asked] = [k for k in found if k in d.ask]
    off = {o.text: abs(value(o.text) - found[asked]) for o in d.options}
    assert min(off, key=off.get) == right(d) and off[right(d)] < 0.0051


@checks("distribution-function")
def _(d, f):
    density = f["densities"][f["kind"]]
    step, total, summed = 0.005, 0.0, {}
    for k in range(1200):
        x = -3 + k * step
        total += density(x + step / 2) * step
        summed[x + step] = total

    def off(g):
        return max(abs(g(x) - y) for x, y in summed.items())

    assert {k: off(g) < 0.02 for k, g in f["functions"].items()} == {
        k: k == f["kind"] for k in f["functions"]
    }


@checks("central-limit")
def _(d, f):
    n = int(right(d))
    faces = [k / n for k in range(n, 6 * n + 1)]
    mean = sum(t / n * p for t, p in f["chances"].items())
    spread = sum((t / n - mean) ** 2 * p for t, p in f["chances"].items())
    assert sorted(t / n for t in f["chances"]) == faces
    assert abs(mean - 3.5) < 1e-9 and abs(spread - 35 / 12 / n) < 1e-9


@checks("markov-chain")
def _(d, f):
    for name in {a for a, _b, _s in f["arrows"]}:
        assert abs(sum(s for a, _b, s in f["arrows"] if a == name) - 1) < 1e-9
    if "hidden" in f:
        name, to, _s = f["hidden"]
        rest = 1 - sum(s for a, b, s in f["arrows"] if a == name and b != to)
        assert abs(value(right(d)) - rest) < 1e-9
        assert all(abs(value(o.text) - rest) > 0.04 for o in d.options if not o.right)
    else:
        stays = [n for n in "ABCD" if all(b == n for a, b, _s in f["arrows"] if a == n)]
        assert tapped(d) == stays and len(stays) == 1


@checks("bias-variance")
def _(d, f):
    def kind(cloud):
        mx, my = (statistics.fmean(p[i] for p in cloud) for i in (0, 1))
        return math.hypot(mx, my) > 15, statistics.fmean(math.dist(p, (mx, my)) for p in cloud) > 12

    assert {k: kind(v) for k, v in f["clouds"].items()} == {k: k for k in f["clouds"]}
    said = tuple("high" in part for part in re.search(r"has a (.*) bias and a (.*) variance", d.ask).groups())
    assert said == f["asked"]


@checks("least-squares")
def _(d, f):
    xs, ys = zip(*f["points"], strict=True)
    slope, start = statistics.linear_regression(xs, ys)
    away = [abs(y - slope * x - start) for x, y in f["points"]]
    assert away.index(max(away)) == f["far"] and sorted(away)[-1] - sorted(away)[-2] > 0.4
    assert [k for k, g in enumerate(spots(d)) if g.get("data-right") == "1"] == [f["far"]]


@checks("mean-median")
def _(d, f):
    sd = f["sd"]

    def density(x):
        return math.exp(-((math.log(x) / sd) ** 2) / 2) / (x * sd * math.sqrt(math.tau))

    xs = [(k + 0.5) / 200 for k in range(20000)]
    weights = [density(x) / 200 for x in xs]
    half = next(x for x, w in zip(xs, itertools.accumulate(weights), strict=True) if w >= sum(weights) / 2)
    found = {
        "mean": sum(x * w for x, w in zip(xs, weights, strict=True)) / sum(weights),
        "median": half,
        "mode": max(xs, key=density),
    }
    assert all(abs(found[k] - x) < 0.02 for k, x in f["places"].items())
    in_order = sorted(found, key=found.get, reverse=f["left"])
    assert [f["letters"][k] for k in in_order] == ["A", "B", "C"]
    assert f["asked"] in d.ask and right(d) == f["letters"][f["asked"]]


@checks("posterior")
def _(d, f):
    xs = [-6 + 12 * k / 4000 for k in range(4001)]
    both = [_bell(x, *f["curves"]["prior"]) * _bell(x, *f["curves"]["data"]) for x in xs]
    mean = sum(x * w for x, w in zip(xs, both, strict=True)) / sum(both)
    sd = math.sqrt(sum((x - mean) ** 2 * w for x, w in zip(xs, both, strict=True)) / sum(both))
    assert math.dist((mean, sd), f["curves"]["posterior"]) < 0.01


# -- computing ----------------------------------------------------------------------------------


@checks("search-tree")
def _(d, f):
    # A new number hangs from whichever of its two neighbours in order was put in the tree last.
    values, new = f["values"], f["new"]
    beside = [
        max((v for v in values if v < new), default=None),
        min((v for v in values if v > new), default=None),
    ]
    parent = max((v for v in beside if v is not None), key=values.index)
    assert f["way"][-1] == parent and f"{new}" in d.ask
    [spot] = [g for g in spots(d) if g.get("data-right") == "1"]
    x = float(next(spot.iter("circle")).get("cx"))
    at = {t: u for t, u, _v in texts(d.svg)}
    assert (beside[0] is None or at[str(beside[0])] < x) and (beside[1] is None or x < at[str(beside[1])])


@checks("tree-walk")
def _(d, f):
    shape, letters = f["shape"], f["letters"]

    def go(kind):
        out, left = [], [(1, False)]
        while left:
            node, ready = left.pop()
            if node is None:
                continue
            a, b = shape.get(node, (None, None))
            if ready:
                out.append(letters[node])
            elif kind == "pre":
                left += [(b, False), (a, False), (node, True)]
            elif kind == "in":
                left += [(b, False), (node, True), (a, False)]
            else:
                left += [(node, True), (b, False), (a, False)]
        return " ".join(out)

    high = {node: y for node in letters for t, _x, y in texts(d.svg) if t == letters[node]}
    across = {node: x for node in letters for t, x, _y in texts(d.svg) if t == letters[node]}
    levels = " ".join(letters[n] for n in sorted(letters, key=lambda n: (high[n], across[n])))
    assert right(d) == (levels if f["kind"] == "level" else go(f["kind"]))
    names = {"pre": "pre-order", "in": "in-order", "post": "post-order", "level": "breadth-first"}
    assert names[f["kind"]] in d.ask


@checks("heap")
def _(d, f):
    tree = f["tree"]
    breaks = [k for k in range(1, 7) if (tree[k] > tree[(k - 1) // 2]) == f["most"]]
    assert breaks == [f["wrong_one"]] and tapped(d) == [str(tree[breaks[0]])] and len(set(tree)) == 7


@checks("graph-distance")
def _(d, f):
    away = [[0 if i == j else 99 for j in range(9)] for i in range(9)]
    for a, b in f["edges"]:
        away[a][b] = away[b][a] = 1
    for k, i, j in itertools.product(range(9), repeat=3):
        away[i][j] = min(away[i][j], away[i][k] + away[k][j])
    row = away[f["start"]]
    assert [n for n in range(9) if row[n] == max(row)] == f["last"] and max(row) < 99
    assert tapped(d) == [n for n in tapped(d) if f"{n} is {max(row)} steps away" in d.why] != []


@checks("shortest-path")
def _(d, f):
    best = dict.fromkeys("ABCDEF", 999) | {"A": 0}
    for _round in range(6):
        for (a, b), cost in f["cost"].items():
            best[b] = min(best[b], best[a] + cost)
    assert int(right(d)) == best["F"] and all(int(o.text) != best["F"] for o in d.options if not o.right)


@checks("bridge")
def _(d, f):
    def pieces(edges):
        group = list(range(10))
        for a, b in edges:
            group = [group[a] if g == group[b] else g for g in group]
        return len(set(group))

    cuts = [e for e in f["edges"] if pieces([x for x in f["edges"] if x != e]) > 1]
    assert cuts == [f["link"]] and pieces(f["edges"]) == 1
    assert [k for k, g in enumerate(spots(d)) if g.get("data-right") == "1"] == [f["edges"].index(f["link"])]


@checks("growth")
def _(d, f):
    n = 40.0
    cost = {r"$\log n$": math.log(n), "$n$": n, r"$n \log n$": n * math.log(n), "$n^2$": n * n, "$2^n$": 2**n}
    slowest_first = sorted(f["shown"], key=cost.__getitem__)
    ends = {
        t: (x, y) for t, x, y in texts(d.svg)
    }  # the later a curve leaves, or the lower it stays, the slower
    seen = sorted(f["shown"], key=lambda k: -ends[f["letters"][k]][0] + ends[f["letters"][k]][1] / -1)
    assert right(d) == f["letters"][f["asked"]] and set(seen) == set(slowest_first)
    high = [ends[f["letters"][k]] for k in slowest_first]
    assert all(q[0] < p[0] - 5 or q[1] < p[1] - 5 for p, q in itertools.pairwise(high))


@checks("stack-queue")
def _(d, f):
    line = deque(f["letters"])
    assert tapped(d) == [line.pop() if f["stack"] else line.popleft()] and ("stack" in d.ask) == f["stack"]


@checks("references")
def _(d, f):
    names: dict[str, Any] = {}
    exec("\n".join(f["code"]), {}, names)  # the program itself, as Python runs it
    assert right(d) == str(names["a"]) and [t for t, _x, _y in texts(d.svg)][:3] == f["code"]


@checks("slices")
def _(d, f):
    def of(text):
        a, b, *step = (int(x) for x in re.findall(r"\d+", text))
        return list(range(f["n"]))[a : b : step[0] if step else 1]

    assert [of(o.text) == f["chosen"] for o in d.options] == [o.right for o in d.options]


@checks("automaton")
def _(d, f):
    state = 0
    for letter in f["word"]:
        state = f["moves"][state, letter]
    assert tapped(d) == [str(state + 1)] and f["word"] in d.ask


@checks("recursion")
def _(d, f):
    calls: list[int] = []

    def fib(n):
        calls.append(n)
        return n if n < 2 else fib(n - 1) + fib(n - 2)

    fib(f["top"])
    assert int(right(d)) == calls.count(f["asked"])
    assert sorted(t for t, _x, _y in texts(d.svg)) == sorted(map(str, calls))  # each call drawn


@checks("hash-table")
def _(d, f):
    assert tapped(d) == [str(f["new"] % f["m"])] and str(f["new"]) in d.ask


@checks("logic")
def _(d, f):
    rules = {
        "x AND y": lambda x, y: x & y, "x OR y": lambda x, y: x | y, "x XOR y": lambda x, y: x ^ y,
        "NOT (x AND y)": lambda x, y: 1 - (x & y), "NOT (x OR y)": lambda x, y: 1 - (x | y),
        "x → y": lambda x, y: 0 if (x, y) == (1, 0) else 1, "x = y": lambda x, y: int(x == y),
    }  # fmt: skip
    shown = {
        (round((x - 110) / 100), round((134 - y) / 92)): int(t) for t, x, y in texts(d.svg) if t in ("0", "1")
    }
    assert len(shown) == 4
    fits = [o for o in d.options if all(rules[o.text](x, y) == v for (x, y), v in shown.items())]
    assert [o.right for o in fits] == [True]


@checks("sorting")
def _(d, f):
    before, n = f["before"], len(f["before"])
    v = list(before)
    for k in range(3):
        i = v.index(min(v[k:]))
        v[k], v[i] = v[i], v[k]
    w = list(before)
    for _k in range(3):
        for j in range(n - 1):
            w[j : j + 2] = sorted(w[j : j + 2])
    after = {"Insertion sort": sorted(before[:4]) + before[4:], "Selection sort": v, "Bubble sort": w}
    assert [k for k, x in after.items() if x == f["after"]] == [right(d)]


@checks("inheritance")
def _(d, f):
    classes: dict[str, type] = {}
    for key in "ABCDE":
        base = (classes[f["parent"][key]],) if key in f["parent"] else ()
        body = {"speak": lambda self, key=key: key} if key in f["speaks"] else {}
        classes[key] = type(key, base, body)
    names = dict(zip("ABCDE", ("Animal", "Dog", "Cat", "Husky", "Poodle"), strict=True))
    assert tapped(d) == [names[classes[f["of"]]().speak()]] and names[f["of"]] in d.ask


# -- machine learning ---------------------------------------------------------------------------


@checks("network")
def _(d, f):
    sizes = f["sizes"]
    drawn = [e for e in ET.fromstring(d.svg).iter("line")]
    biases = sum(1 for layer in sizes[1:] for _n in range(layer)) if f["biases"] else 0
    assert int(right(d)) == len(drawn) + biases and ("biases counted" in d.ask) == bool(f["biases"])


@checks("activations")
def _(d, f):
    def kind(svg, w):
        [curve] = lines(svg, "ln ka")
        shown = [
            back(p, (-3, 3), (-1.3, 2.1), w=w, h=180 if w == 320 else 112, pad=8 if w == 320 else 5)
            for p in curve
        ]
        ends, top = shown[0], max(y for _x, y in shown)
        if len(shown) == 4:
            return "Step"
        if ends[1] < -0.9:
            return "Tanh"
        if top < 1.1:
            return "Sigmoid"
        return "Leaky ReLU" if ends[1] < -0.2 else "ReLU"

    if d.svg:
        assert kind(d.svg, 320) == right(d)
    else:
        assert [kind(o.svg, 150) == f["asked"] for o in d.options] == [o.right for o in d.options]
        assert f["asked"] in d.ask


@checks("learning-rate")
def _(d, f):
    walk = f["walk"]
    assert len(walk) == 11
    loss = [(x * x + 6 * y * y) / 2 for x, y in walk]
    if right(d) == "Too large":
        assert all(p[1] * q[1] < 0 and abs(q[1]) > abs(p[1]) for p, q in itertools.pairwise(walk))
    elif right(d) == "Too small":
        assert all(b < a for a, b in itertools.pairwise(loss)) and loss[-1] > 0.3 * loss[0]
    else:
        assert loss[-1] < 0.01 * loss[0]


@checks("overfitting")
def _(d, f):
    if "held" in f:
        losses = [f["held"](x) for x in f["places"]]
        assert f["places"][losses.index(min(losses))] == f["best"] and sorted(losses)[1] - min(losses) > 0.05
        return
    seen, unseen = {}, {}
    for name, fit in f["fits"].items():
        seen[name] = sum((fit(x) - y) ** 2 for x, y in f["points"])
        unseen[name] = max(
            abs(fit(-1.75 + 3.5 * k / 60) - 0.55 * (-1.75 + 3.5 * k / 60) ** 2 + 0.7) for k in range(61)
        )
    assert min(seen, key=seen.get) == "wild" and unseen["wild"] > unseen["curve"]


@checks("backpropagation")
def _(d, f):
    def out(x, y, z):
        return (x + y) * z if f["first_sum"] else x * y + z

    at = {k: f[k] for k in "xyz"}
    up, down = at | {f["asked"]: at[f["asked"]] + 1e-3}, at | {f["asked"]: at[f["asked"]] - 1e-3}
    slope = (out(**up) - out(**down)) / 2e-3
    assert abs(value(right(d)) - slope) < 1e-6
    assert all(abs(value(o.text) - slope) > 0.5 for o in d.options if not o.right)


@checks("convolution")
def _(d, f):
    if "image" in f:
        r, c = f["at"]
        total = sum(f["image"][r + i][c + j] * f["kernel"][i][j] for i in (0, 1) for j in (0, 1))
        assert value(right(d)) == total and all(value(o.text) != total for o in d.options if not o.right)
        return
    fits = len([k for k in range(0, f["n"], f["s"]) if k + f["k"] <= f["n"]])
    assert right(d) == f"{fits} × {fits}"


@checks("pooling")
def _(d, f):
    r, c = f["at"]
    block = [f["image"][i][j] for i in range(4) for j in range(4) if (i // 2, j // 2) == (r, c)]
    assert int(right(d)) == max(block)


def _parted(ones: Sequence[Point], others: Sequence[Point]) -> bool:
    """Whether some straight line has all of the ones on one side and all the others on the other."""
    for k in range(360):
        u = (math.cos(k * math.pi / 360), math.sin(k * math.pi / 360))
        a, b = ([p[0] * u[0] + p[1] * u[1] for p in side] for side in (ones, others))
        if max(a) < min(b) or max(b) < min(a):
            return True
    return False


@checks("separable")
def _(d, f):
    assert {k: _parted(*v) for k, v in f["clouds"].items()} == {k: k == "line" for k in f["clouds"]}


@checks("support-vectors")
def _(d, f):
    n = (-math.sin(f["turn"]), math.cos(f["turn"]))
    every = [*f["held"], *f["free"]]
    ones = [p for p in every if p[0] * n[0] + p[1] * n[1] > 0]
    others = [p for p in every if p not in ones]

    def road(angle):
        u = (math.cos(angle), math.sin(angle))
        return min(p[0] * u[0] + p[1] * u[1] for p in ones) - max(p[0] * u[0] + p[1] * u[1] for p in others)

    best = max((k * math.tau / 14400 for k in range(14400)), key=road)
    assert abs(road(best) - 2 * f["margin"]) < 0.002  # no road is wider than the one drawn
    assert math.dist((math.cos(best), math.sin(best)), n) < 0.01


@checks("nearest-neighbours")
def _(d, f):
    near = sorted(f["points"], key=lambda p: math.hypot(*p[0]))
    signs = ["●" if round_ else "■" for _p, round_ in near[:5]]
    assert right(d) == f"{signs[0]}  →  {statistics.mode(signs)}"


@checks("k-means")
def _(d, f):
    mean = tuple(statistics.fmean(p[i] for p in f["group"]) for i in (0, 1))
    [spot] = [g for g in spots(d) if g.get("data-right") == "1"]
    dot = next(spot.iter("circle"))
    p = back((float(dot.get("cx")), float(dot.get("cy"))), (-3.3, 3.3), (-2.2, 2.2))
    assert math.dist(p, mean) < 0.01


@checks("decision-tree")
def _(d, f):
    x0, x1, y0, y1 = f["part"]
    for tx, ty in ((0.5, 0.5), (0.05, 0.95), (0.95, 0.05)):
        x, y = x0 + (x1 - x0) * tx, y0 + (y1 - y0) * ty
        one, two = (x, y) if f["by_x"] else (y, x)
        yes = one < f["a"]
        if yes == f["left_splits"]:  # the side that asks again
            sign = f["leaves"][1] if two < f["b"] else f["leaves"][2]
        else:
            sign = f["leaves"][0]
        assert sign == f["leaves"][f["asked"]] and sign in d.ask


@checks("principal-components")
def _(d, f):
    def spread(angle):
        return statistics.fmean((x * math.cos(angle) + y * math.sin(angle)) ** 2 for x, y in f["points"])

    widest = max((k * math.pi / 720 for k in range(720)), key=spread)
    assert abs(math.sin(widest - f["best"])) < 0.006


@checks("confusion-matrix")
def _(d, f):
    n = f["cells"]
    if "asked" in f:
        words = {"fp": "false positives", "fn": "false negatives", "tp": "true positives"}
        assert tapped(d) == [str(n[f["asked"]])] and words[f["asked"]] in d.ask
        return
    whole = n["tp"] + (n["fn"] if "recall" in d.ask else n["fp"])
    worth = {o.text: int(o.text.split(" / ")[0]) / int(o.text.split(" / ")[1]) for o in d.options}
    assert right(d) == f"{n['tp']} / {whole}" and len({round(x, 6) for x in worth.values()}) == 4


@checks("roc-curve")
def _(d, f):
    under = {k: 1 / (1 + p) for k, p in f["powers"].items()}  # the area under t to the p
    asked = max(under, key=under.get) if f["best"] else min(under, key=lambda k: abs(under[k] - 0.5))
    assert right(d) == f["letters"][asked] and ("best" in d.ask) == f["best"]


@checks("attention-mask")
def _(d, f):
    n = 6
    seen = {
        "GPT": [[j <= i for j in range(n)] for i in range(n)],
        "BERT": [[True] * n for _i in range(n)],
    }["GPT" if "GPT" in d.ask else "BERT"]
    assert [k for k, rows in f["seen"].items() if rows == seen] == [f["asked"]]
    drawn = [e for e in ET.fromstring(picture(d)).iter("rect") if e.get("class") == "zone ka"]
    assert len(drawn) == sum(map(sum, seen))


@checks("architectures")
def _(d, f):
    words = {
        "residual": "residual",
        "recurrent": "recurrent",
        "autoencoder": "autoencoder",
        "dropout": "dropout",
    }
    assert words[f["asked"]] in d.ask
    svg = picture(d)
    marks = {
        "residual": "+" in [t for t, _x, _y in texts(svg)],
        "dropout": 'class="node dash"' in svg,
        "autoencoder": svg.count('class="ln ka"') == 5 and "<circle" not in svg,
        "recurrent": svg.count("<circle") == 2,
    }
    assert [k for k, v in marks.items() if v] == [f["asked"]]


@checks("embeddings")
def _(d, f):
    p, q, r, there = f["p"], f["q"], f["r"], f["right_one"]
    assert math.dist((q[0] - p[0] + r[0], q[1] - p[1] + r[1]), there) < 1e-9
    assert all(math.dist(there, w) > 0.9 for w in f["wrong_ones"])


@checks("penalties")
def _(d, f):
    x, y = map(abs, f["touch"])
    if min(x, y) < 1e-9:
        assert right(d).startswith("Lasso") and abs(x + y - 1.05) < 1e-9
    else:
        assert right(d).startswith("Ridge") and abs(math.hypot(x, y) - 1.05) < 1e-9 and min(x, y) > 0.15


@checks("grid-world")
def _(d, f):
    r, c = f["agent"]
    beside = {p: v for p, v in f["value"].items() if abs(p[0] - r) + abs(p[1] - c) == 1}
    best = [p for p, v in beside.items() if v == max(beside.values())]
    assert best == [f["right_one"]]


@checks("fairness")
def _(d, f):
    def shares(group):
        yes, missed, wrong, no = group
        return {
            "demographic parity": (yes + wrong) / (yes + missed + wrong + no),
            "equal opportunity": yes / (yes + missed),
            "predictive parity": yes / (yes + wrong),
        }

    one, other = map(shares, f["groups"])
    same = [k for k in one if abs(one[k] - other[k]) < 1e-9]
    assert len(same) == 1 and same[0] in right(d) and all(sum(g) == 10 for g in f["groups"])


# --------------------------------------------------------------------------------------------- #
# What a lecture is about
# --------------------------------------------------------------------------------------------- #

SAID = [
    ("eigenvectors", "Eigenvalues and eigenvectors. An eigenvector of A keeps its line. Every eigenvector…"),
    ("eigenvectors", "Valeurs propres et vecteurs propres : un vecteur propre garde sa droite."),
    ("eigenvectors", "Autovalori e autovettori: un autovettore resta sulla sua retta."),
    ("eigenvectors", "Autovalores y autovectores: un autovector se queda en su recta."),
    ("taylor", "Développement limité à l'ordre 3 et formule de Taylor"),
    ("markov-chain", "Catene di Markov: matrice di transizione, stati assorbenti"),
    ("search-tree", "Árboles binarios de búsqueda: inserción y borrado"),
    ("convolution", "Convolutional neural networks: kernels, stride and padding"),
    ("attention-mask", "Self-attention, multi-head attention and the transformer architecture"),
]


@pytest.mark.parametrize(("key", "text"), SAID)
def test_a_lecture_is_told_by_its_own_words_in_the_four_languages(key, text):
    assert key in drawings.about(text)
    assert key in drawings.about(text.upper())


OTHERS = [
    "Diritto delle successioni: la successione legittima, il testamento, le serie di atti tra coniugi.",
    "The determinants of health: income, housing and education. Social determinants of health in Europe.",
    "Derivatives and hedging: futures, options and swaps on the financial markets, and their settlement.",
    "Kant, Critique of Pure Reason: a priori and a posteriori judgments, analytic and synthetic.",
    "La Révolution française : causes, convergence des crises, la Convention et la Terreur.",
    "The economics of trade: comparative advantage, tariffs, terms of trade and welfare.",
    "Le poisson : biologie, pêche et chaîne du froid. Recettes de poisson et valeurs nutritives.",
    "Economic integration in Europe: the single market, borders and the customs union.",
    "Histoire de l'art : la perspective, la composition, les images et leur réception.",
    "Anatomía: el corazón, las arterias y el sistema nervioso; la función de cada órgano.",
    # AUDIT 287: words that public lectures of history, genetics, neuroscience and accounting share with ours.
    "Continuità e discontinuità nello Stato italiano dal 1943 al 1948: la discontinuità delle istituzioni.",
    "The product rule and the sum rule: the probability of an aabb offspring in a dihybrid cross.",
    "Receptive fields of the retina: a ganglion cell's receptive field, its centre and its surround.",
    "Valutazione delle rimanenze: LIFO, FIFO e costo medio ponderato; le scritture di assestamento.",
    "Il punto di equilibrio del mercato; i punti critici della riforma; il diritto penale, extrema ratio.",
    "L'œuvre dérivée et l'œuvre composite ; la loi uniforme de Genève ; la France transpose la directive.",
    "Les accords ACP : une relation d'ordre économique, dans le pire cas une série de fonctions déléguées.",
    "Los experimentos de Morgan, el campo receptivo y las normas equivalentes de otros países.",
    "Colon sigmoïde, nerf médian et sous-classes d'anticorps. La sottoclasse dei teri. Subclass Theria.",
    "Dihedral angles of a protein's backbone, its embedding in the membrane; the contour line of a map.",
]


@pytest.mark.parametrize("text", OTHERS)
def test_a_lecture_on_something_else_gets_no_drawing_of_mathematics(text):
    # Rejected on the way: matching any word a drawing's subject uses. "Successioni" is a law course too.
    long = " ".join([text] * 40)
    assert drawings.about(text) == [] and drawings.about(long) == []
    assert drawings.about("", text) == [] and drawings.about(long, text) == []


@pytest.mark.parametrize(
    ("key", "title", "course"),
    [
        ("derivative", "Dérivées", "analyse 1"),
        ("extrema", "Punti critici", "analisi matematica 2"),
        ("stack-queue", "LIFO et FIFO", "structures de données"),
        ("recursion", "Recursion", "introduction to programming"),
        ("known-graphs", "Funciones elementales", ""),  # a phrase no other subject says needs no course
    ],
)
def test_a_word_other_subjects_say_too_counts_in_a_course_of_mathematics(key, title, course):
    assert key in drawings.about("", title, course)
    assert drawings.about("", title, "histoire de l'art") == ([] if course else drawings.about("", title))
    # So does it beside the general words of its subject, whatever the course is called.
    assert key in drawings.about("", f"{title} : théorème, fonction")


def test_a_book_is_not_about_what_it_names_in_passing():
    body = "The economics of trade and of tariffs, of welfare and of growth in the long run. " * 1200
    assert drawings.about(body + "An eigenvector is met once, and once more: eigenvector.") == []
    title = drawings.about(
        "Exercises for this week, with their solutions. " * 60, "Eigenvalues and eigenvectors"
    )
    assert title[0] == "eigenvectors"
    assert len(drawings.about("; ".join(s.terms.replace("|", "; ") for s in drawings.SCENES.values()))) == 8


@pytest.mark.parametrize(
    ("course", "some"),
    [
        ("Algebra 3", "eigenvectors"),
        ("Analyse fonctionnelle", "derivative"),
        ("Analisi matematica 2", "integral"),
        ("Probabilités et statistiques", "distributions"),
        ("Estadística", "distributions"),
        ("Introduction to machine learning", "network"),
        ("Informatica", "stack-queue"),
        ("Ethics of artificial intelligence", "fairness"),
        ("Financial Analysis", None),
        ("Diritto privato", None),
        ("Histoire de l'art", None),
        ("Philosophy of mind", None),
        ("Text analysis", None),
    ],
)
def test_a_course_nobody_has_read_yet_is_told_by_its_name(course, some):
    found = drawings.of_subject(course)
    assert some in found if some else found == []


def test_a_whole_book_is_read_in_a_moment():
    pages = (
        " ".join(s.terms.replace("|", " ") for s in drawings.SCENES.values()) * 12
        + " the theory of it" * 60_000
    )
    start = time.perf_counter()
    drawings.about(pages)
    assert time.perf_counter() - start < 5  # half a second here; a server at work may be slower
