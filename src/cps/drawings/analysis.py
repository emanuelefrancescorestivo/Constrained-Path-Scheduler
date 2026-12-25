"""Drawings of analysis: functions, limits, integrals, several variables, equations (DECISIONS.md D345)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import partial
from itertools import pairwise

from ..i18n import _
from .registry import scene
from .sheet import Drawing, Plane, Point, among, choose, polar, said, small, turned

Function = Callable[[float], float]


@scene("derivative", "A function and its derivative", "analysis maths")
def derivative(rng: random.Random) -> Drawing:
    k, s = rng.uniform(1.3, 1.7), rng.uniform(-0.5, 0.5)
    pairs: list[tuple[Function, Function, Function]] = [
        (lambda x: 0.8 * (x**3 / 3 - x), lambda x: 0.8 * (x * x - 1), lambda x: 1.6 * x),
        (lambda x: 0.5 * (x - s) ** 2 - 1, lambda x: x - s, lambda x: 1.0),
        (lambda x: math.sin(k * x), lambda x: k * math.cos(k * x), lambda x: -k * k * math.sin(k * x)),
        (
            lambda x: 1.9 * math.exp(-x * x),
            lambda x: -3.8 * x * math.exp(-x * x),
            lambda x: (7.6 * x * x - 3.8) * math.exp(-x * x),
        ),
        (
            lambda x: 1.2 * math.atan(1.7 * x),
            lambda x: 2.04 / (1 + 2.89 * x * x),
            lambda x: -11.79 * x / (1 + 2.89 * x * x) ** 2,
        ),
    ]
    f, f1, f2 = rng.choice(pairs)
    if rng.random() < 0.5:
        g, g1, g2 = f, f1, f2
        f, f1, f2 = (lambda x: -g(x)), (lambda x: -g1(x)), (lambda x: -g2(x))
    steps = [-2.4 + 4.8 * i / 60 for i in range(61)]
    top = max(abs(f1(x)) for x in steps) * 1.12

    def off(a: Function, b: Function) -> float:
        return max(abs(a(x) - b(x)) for x in steps) / top

    candidates: list[Function] = [lambda x: -f1(x), lambda x: f1(x - 1.1), lambda x: f(x), lambda x: f2(x)]
    wrong: list[Function] = []
    for c in candidates:
        if off(c, f1) > 0.45 and all(off(c, w) > 0.45 for w in wrong):
            wrong.append(c)
    for more in (lambda x: f1(x) + 0.8 * top, lambda x: 0.6 * top):
        if len(wrong) < 3:
            wrong.append(more)

    def picture(g: Function) -> str:
        plane = small((-2.4, 2.4), (-top, top), h=100)
        plane.axes()
        plane.graph(g, "ln kb")
        return plane.svg()

    high = max(max(abs(f(x)) for x in steps) * 1.1, 1.0)
    plane = Plane((-2.4, 2.4), (-high, high), h=150)
    plane.axes()
    plane.graph(f)
    plane.text((2.4, f(2.4) if abs(f(2.4)) < high * 0.9 else high * 0.8), "f", 16, "it", dx=-12, dy=-12)
    return among(
        rng,
        _("This is f. Which is its derivative?"),
        picture(f1),
        [picture(w) for w in wrong],
        _("Where f goes up its derivative is above zero, where f goes down it is below, and it is zero where f turns."),
        plane.svg(_("A function and its derivative")),
        f=[f(x) for x in steps],
        derivative=[f1(x) for x in steps],
        step=0.08,
        wrong_ones=[[w(x) for x in steps] for w in wrong[:3]],
    )  # fmt: skip


def _broken(kind: str, plane: Plane, side: float) -> None:
    """A function around 0 that is broken there in one of the ways a function can be."""
    if kind == "corner":
        plane.graph(lambda x: 0.75 * abs(x) * side - 0.45 * side, "ln ka", n=120)
    elif kind == "jump":
        plane.graph(lambda x: 0.35 * x - 0.7 * side, "ln ka", b=0)
        plane.graph(lambda x: 0.35 * x + 0.8 * side, "ln ka", a=0)
        plane.dot((0, -0.7 * side), "fl ka", 4)
        plane.dot((0, 0.8 * side), "node", 4)
    elif kind == "hole":
        plane.graph(lambda x: 0.22 * x * x * side - 0.6 * side, "ln ka")
        plane.dot((0, -0.6 * side), "node", 4)
        plane.dot((0, 0.75 * side), "fl ka", 4)
    elif kind == "smooth":
        plane.graph(lambda x: 0.8 * math.sin(1.1 * x + 0.5) * side, "ln ka")
    else:  # it goes off to infinity
        plane.graph(lambda x: 0.3 * side / (x * x) - 0.5 * side if x else math.inf, "ln ka", b=-0.02)
        plane.graph(lambda x: 0.3 * side / (x * x) - 0.5 * side if x else math.inf, "ln ka", a=0.02)


@scene("continuity", "Continuous, differentiable", "analysis maths")
def continuity(rng: random.Random) -> Drawing:
    says = {
        "corner": _("It is continuous there, but has no derivative"),
        "jump": _("It jumps: left and right have different limits"),
        "hole": _("It has a limit there, which is not its value"),
        "smooth": _("Nothing: it has a derivative there"),
        "pole": _("It goes off to infinity"),
    }
    side = rng.choice((-1.0, 1.0))
    if rng.random() < 0.5:
        kind = rng.choice(list(says))
        plane = Plane((-2.8, 2.8), (-1.7, 1.7))
        plane.line((-2.8, -1.5), (2.8, -1.5), "ln km thin")
        plane.line((0, -1.7), (0, 1.7), "ln km thin dash")
        plane.text((0, -1.5), "a", 15, "it", dx=11, dy=-9)
        _broken(kind, plane, side)
        whys = {
            "corner": _("A corner: no jump, so it is continuous, but two slopes, so no derivative."),
            "jump": _("The limit from the left and the limit from the right differ: no limit, so not continuous."),
            "hole": _("The full dot is the value, the empty one the limit: they differ, so it is not continuous."),
            "smooth": _("One tangent, the same from the left and from the right: it has a derivative there."),
            "pole": _("It has no finite limit there: no value at the point a would make it continuous."),
        }  # fmt: skip
        others = rng.sample([k for k in says if k != kind], 3)
        return choose(
            rng,
            _("What happens to this function at the point a?"),
            plane.svg(_("Continuous, differentiable")),
            says[kind],
            [says[k] for k in others],
            whys[kind],
            kind=kind,
        )

    def picture(kind: str) -> str:
        plane = small((-2.2, 2.2))
        plane.line((-2.2, 0), (2.2, 0), "ln km thin")
        plane.line((0, -1.65), (0, 1.65), "ln km thin dash")
        _broken(kind, plane, side)
        return plane.svg()

    wrong = rng.sample(("jump", "hole", "pole"), 2)
    return among(
        rng,
        _("Which function is continuous at the dashed line, but has no derivative there?"),
        picture("corner"),
        [picture(k) for k in ("smooth", *wrong)],
        _("A corner: no jump, so it is continuous, but two slopes, so no derivative."),
        kinds=("smooth", *wrong),
    )


@scene("sequences", "Sequences", "analysis maths")
def sequences(rng: random.Random) -> Drawing:
    limit = rng.uniform(-0.3, 0.3)
    up = rng.choice((-1, 1))
    every: dict[str, Callable[[int], float]] = {
        "converges": lambda n: limit + up * 1.5 * (-0.76) ** n,
        "swings": lambda n: 0.95 * (-1) ** n * up,
        "grows": lambda n: up * (0.21 * n - 1.4),
        "swings wider": lambda n: up * 0.24 * (-1.18) ** n,
    }

    def picture(kind: str) -> str:
        plane = small((-0.4, 13), (-1.7, 1.7), h=112)
        plane.line((-0.4, 0), (13, 0), "ln km thin")
        for n in range(13):
            if abs(every[kind](n)) <= 1.7:
                plane.dot((n, every[kind](n)), "fl ka", 3.4)
        return plane.svg()

    if rng.random() < 0.5:
        kind, ask = "converges", _("These sequences go on in the same way. Which one converges?")
        why = _("From some term on, all of them stay as near to the limit as you like.")
    else:
        kind, ask = (
            "swings",
            _("These sequences go on in the same way. Which one is bounded, but does not converge?"),
        )
        why = _(
            "It stays between two bounds and never settles: two of its subsequences have different limits."
        )
    others = [picture(k) for k in every if k != kind]
    return among(rng, ask, picture(kind), others, why, kind=kind,
                 terms={k: [f(n) for n in range(60)] for k, f in every.items()})  # fmt: skip


@scene("integral", "The integral", "analysis maths")
def integral(rng: random.Random) -> Drawing:
    if rng.random() < 0.5:
        rising = rng.random() < 0.5

        def f(x: float) -> float:
            t = x if rising else 5 - x
            return 0.75 + 0.34 * t + 0.28 * math.sin(1.15 * t - 0.6)

        plane = Plane((-0.35, 5.35), (-0.25, 3.0), h=190)
        kinds = {
            "left": _("At the left end"),
            "right": _("At the right end"),
            "middle": _("In the middle"),
            "trapezoids": _("At both ends: trapezoids"),
        }
        kind = rng.choice(list(kinds))
        for i in range(5):
            if kind == "trapezoids":
                corners = [(i, 0), (i, f(i)), (i + 1, f(i + 1)), (i + 1, 0)]
            else:
                high = f(i + {"left": 0.0, "right": 1.0, "middle": 0.5}[kind])
                corners = [(i, 0), (i, high), (i + 1, high), (i + 1, 0)]
            plane.path(corners, "wash kb", close=True)
            plane.path(corners, "ln kb thin", close=True)
        plane.line((-0.35, 0), (5.35, 0), "ln km thin")
        plane.graph(f, "ln ka", 0, 5)
        whys = {
            "left": _("Each rectangle touches the curve at its left corner: the value is taken there."),
            "right": _("Each rectangle touches the curve at its right corner: the value is taken there."),
            "middle": _("The curve goes through the middle of each top: the value is taken there."),
            "trapezoids": _("The tops lean from one point of the curve to the next: trapezoids."),
        }
        return choose(
            rng,
            _("The area under the curve is worked out in five pieces. Where is each height taken?"),
            plane.svg(_("The integral")),
            kinds[kind],
            [kinds[k] for k in kinds if k != kind],
            whys[kind],
            kind=kind,
            values=[f(k / 2) for k in range(11)],
        )
    while True:
        areas = [rng.randint(2, 7), rng.randint(1, 5), rng.randint(1, 6)]
        first = rng.choice((1, -1))
        signs = [first, -first, first]
        total = sum(s * a for s, a in zip(signs, areas, strict=True))
        if total not in (0, sum(areas)):
            break
    plane = Plane((0, 6), (-1.75, 1.75), h=180)
    plane.line((0, 0), (6, 0), "ln km thin")
    ends = (0.3, 2.3, 4.0, 5.7)
    for k in range(3):
        a, b = ends[k], ends[k + 1]
        high = signs[k] * (0.75 + 0.1 * areas[k])

        def g(x: float, a: float = a, b: float = b, high: float = high) -> float:
            return high * math.sin(math.pi * (x - a) / (b - a))

        plane.under(g, a, b, "wash ka" if signs[k] > 0 else "wash kb")
        plane.graph(g, "ln kt", a, b)
        plane.text(((a + b) / 2, high * 0.48), areas[k], 17)
    plane.text((ends[0], 0), "a", 15, "it", dy=-first * -12)
    plane.text((ends[-1], 0), "b", 15, "it", dy=-first * -12)
    wrong = [sum(areas), -total, areas[0] - areas[1] - areas[2], total + 2 * areas[2] * -first, total + 1]
    sums = " ".join(f"{'+' if s > 0 else '−'} {a}" for s, a in zip(signs, areas, strict=True))
    return choose(
        rng,
        _("The numbers are areas. What is the integral of f from a to b?"),
        plane.svg(_("The integral")),
        said(total),
        [said(x) for x in wrong if x != total],
        _("What is under the axis counts as negative: {sum}.", sum=sums.removeprefix("+ ")),
        areas=areas,
        signs=signs,
        total=total,
    )


@scene("taylor", "Taylor polynomials", "analysis maths")
def taylor(rng: random.Random) -> Drawing:
    name = rng.choice(("sin", "cos", "exp"))
    terms: dict[str, dict[int, tuple[float, str]]] = {
        "sin": {1: (1, "$x$"), 3: (-1 / 6, r"$-\frac{x^3}{6}$"), 5: (1 / 120, r"$\frac{x^5}{120}$"), 7: (0, "")},
        "cos": {2: (-1 / 2, r"$-\frac{x^2}{2}$"), 4: (1 / 24, r"$\frac{x^4}{24}$"), 6: (-1 / 720, r"$-\frac{x^6}{720}$"), 1: (0, "")},
        "exp": {1: (1, "$x$"), 2: (1 / 2, r"$\frac{x^2}{2}$"), 3: (1 / 6, r"$\frac{x^3}{6}$"), 5: (0, "")},
    }  # fmt: skip
    f = {"sin": math.sin, "cos": math.cos, "exp": math.exp}[name]
    known = terms[name]
    order = rng.choice([k for k, v in known.items() if v[1]])
    start = 0.0 if name == "sin" else 1.0

    def polynomial(x: float) -> float:
        return start + sum(c * x**k for k, (c, _w) in known.items() if k <= order)

    plane = (
        Plane((-3.3, 2.3), (-1.4, 4.6), h=200) if name == "exp" else Plane((-4.6, 4.6), (-2.3, 2.3), h=190)
    )
    plane.axes()
    plane.graph(f, "ln ka", n=140)
    plane.graph(polynomial, "ln kb dash", n=140)
    plane.dot((0, start), "fl kt", 3)
    asks = {
        "sin": _("The curve is sin x, the dashed one its Taylor polynomial at 0. Of which order?"),
        "cos": _("The curve is cos x, the dashed one its Taylor polynomial at 0. Of which order?"),
        "exp": _("The curve is $e^x$, the dashed one its Taylor polynomial at 0. Of which order?"),
    }
    return choose(
        rng,
        asks[name],
        plane.svg(_("Taylor polynomials")),
        str(order),
        [str(k) for k in known if k != order],
        _("Far from 0 a polynomial goes where its last term does: here {term}.", term=known[order][1]),
        name=name,
        order=order,
        polynomial=polynomial,
    )


@scene("extrema", "Maxima, minima, flat points", "analysis maths")
def extrema(rng: random.Random) -> Drawing:
    knots = [
        (-0.9, 0.0, 1.0),
        (1.0, 2.5, 0.0),
        (2.7, 0.5, 0.0),
        (4.4, 1.55, 0.0),
        (6.1, 2.95, 0.0),
        (7.6, 1.0, -1.6),
    ]
    if rng.random() < 0.5:
        knots = [(6.9 - x, y, -m) for x, y, m in knots[::-1]]
    upside = rng.random() < 0.5
    if upside:
        knots = [(x, 3.3 - y, -m) for x, y, m in knots]

    def f(x: float) -> float:
        for (a, p, m), (b, q, n) in pairwise(knots):
            if a <= x <= b:
                h, t = b - a, (x - a) / (b - a)
                return (
                    (2 * t**3 - 3 * t * t + 1) * p
                    + (t**3 - 2 * t * t + t) * h * m
                    + (-2 * t**3 + 3 * t * t) * q
                    + (t**3 - t * t) * h * n
                )
        return math.nan

    inner = [x for x, _y, _m in knots[1:-1]]
    kinds: dict[float, str] = {}
    for x in inner:
        left, right = f(x - 0.25), f(x + 0.25)
        kinds[x] = "max" if max(left, right) < f(x) else "min" if min(left, right) > f(x) else "flat"
    ends = sorted(inner)
    pair = next((a, b) for a, b in pairwise(ends) if {kinds[a], kinds[b]} == {"max", "min"})
    kinds[(pair[0] + pair[1]) / 2] = "steep"
    asks = {
        "max": (_("Tap a local maximum."), _("Higher than everything near it, and the slope there is zero.")),
        "min": (_("Tap a local minimum."), _("Lower than everything near it, and the slope there is zero.")),
        "flat": (
            _("Tap the point where the slope is zero, but there is neither a maximum nor a minimum."),
            _("The curve goes flat for a moment and goes on the same way: a zero derivative is not enough."),
        ),
        "steep": (
            _("Tap the point that is not a critical point."),
            _("The slope is not zero there; at all the others it is, whatever they are."),
        ),
    }
    asked = rng.choice(list(asks))
    plane = Plane((-0.4, 7.3), (-0.45, 3.75), h=190)
    plane.graph(f, "ln ka", n=160)
    for x, kind in kinds.items():
        with plane.spot(kind == asked, _("A point")):
            plane.touch((x, f(x)), 18)
            plane.dot((x, f(x)), "fl kb", 5)
            plane.ring((x, f(x)))
    return Drawing(
        *asks[asked],
        plane.svg(_("Maxima, minima, flat points")),
        facts={"f": f, "asked": asked, "kinds": kinds},
    )


@scene("convexity", "Convex functions", "analysis optimisation maths")
def convexity(rng: random.Random) -> Drawing:
    lean = rng.uniform(-0.35, 0.35)
    flip = rng.choice((-1, 1))
    every: dict[str, Function] = {
        "convex": rng.choice(
            (lambda x: 0.42 * x * x + lean * x - 1.1, lambda x: 0.32 * math.exp(0.85 * flip * x) - 1.2)
        ),
        "concave": lambda x: -0.42 * x * x + lean * x + 1.1,
        "cubic": lambda x: flip * (0.16 * x**3 - 0.1 * x),
        "wave": lambda x: 0.85 * math.sin(1.9 * x + lean),
    }
    asked = rng.choice(("convex", "concave"))

    def picture(kind: str) -> str:
        plane = small((-2.3, 2.3), (-1.65, 1.65), h=112)
        plane.axes()
        plane.graph(every[kind])
        return plane.svg()

    return among(
        rng,
        _("Which function is convex?") if asked == "convex" else _("Which function is concave?"),
        picture(asked),
        [picture(k) for k in every if k != asked],
        _("Every chord lies above the graph: a convex function would hold water.")
        if asked == "convex"
        else _("Every chord lies under the graph: a concave function would spill water."),
        asked=asked,
        values={k: [f(-2.3 + 4.6 * i / 80) for i in range(81)] for k, f in every.items()},
    )


def _ring(plane: Plane, centre: Point, a: float, b: float, turn: float, cls: str = "ln ka") -> None:
    points = [
        turned((a * math.cos(k * math.tau / 90), b * math.sin(k * math.tau / 90)), turn) for k in range(91)
    ]
    plane.trace([(centre[0] + x, centre[1] + y) for x, y in points], cls)


@scene("gradient", "The gradient", "analysis optimisation learning maths")
def gradient(rng: random.Random) -> Drawing:
    turn = math.radians(rng.uniform(-35, 35))
    a, b, size = 1.15, 0.68, 1.05
    plane = Plane((-3.6, 3.6), (-2.5, 2.5))
    upward = rng.random() < 0.5  # whether the levels grow as one goes out
    centre = (rng.choice((-0.5, 0.5)), rng.choice((-0.35, 0.35)))
    while True:
        where = math.radians(rng.uniform(0, 360))
        x, y = 2 * a * math.cos(where), 2 * b * math.sin(where)
        normal = (x / a**2, y / b**2)
        long = math.hypot(*normal)
        out = turned((normal[0] / long, normal[1] / long), turn)
        p0 = turned((x, y), turn)
        p = (centre[0] + p0[0], centre[1] + p0[1])
        if abs(p[0]) < 2.3 and abs(p[1]) < 1.15:  # room for its four arrows
            break
    for k in (1, 2, 3, 4):
        _ring(plane, centre, k * a, k * b, turn)
        level = k if upward else 5 - k
        for t in (where + math.pi, where + math.pi / 2, where - math.pi / 2):
            q = turned((k * a * math.cos(t), k * b * math.sin(t)), turn)
            at = (centre[0] + q[0], centre[1] + q[1])
            if abs(at[0]) < 3.3 and abs(at[1]) < 2.2:
                plane.text(at, level, 13)
                break
    right = out if upward else (-out[0], -out[1])
    for d in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        u = (right[0] * d[0] - right[1] * d[1], right[1] * d[0] + right[0] * d[1])
        q = (p[0] + size * u[0], p[1] + size * u[1])
        with plane.spot(d == (1, 0), _("An arrow")):
            plane.touch(q, 19)
            plane.line(p, q, "ln touch-line")
            plane.arrow(p, q, "kb")
            plane.ring(q, 11)
    plane.dot(p, "fl kt", 5)
    plane.text(p, "P", 15, "it", dx=-13 * right[0] - 9 * right[1], dy=13 * right[1] - 9 * right[0])
    return Drawing(
        _("Level curves of f, each with its value. Tap the gradient of f at P."),
        _("The gradient is at a right angle to the level curve, on the side where f grows."),
        plane.svg(_("The gradient")),
        facts={"turn": turn, "a": a, "b": b, "centre": centre, "p": p, "upward": upward, "right": right},
    )


@scene("critical-points", "Minimum, maximum or saddle", "analysis optimisation learning")
def critical_points(rng: random.Random) -> Drawing:
    plane = Plane((-3.3, 3.3), (-2.2, 2.2))
    turn = math.radians(rng.uniform(-60, 60))
    kind = rng.choice(("min", "max", "saddle", "none"))
    if kind in ("min", "max"):
        for k in (1, 2, 3, 4):
            _ring(plane, (0, 0), k * 0.85, k * 0.52, turn)
            for t in (0.5, 2.6, 3.9, 5.6, 0.0, 1.5, 3.1, 4.7):
                q = turned((k * 0.85 * math.cos(t), k * 0.52 * math.sin(t)), turn)
                if abs(q[0]) < 3 and abs(q[1]) < 1.95:
                    plane.text(q, k if kind == "min" else 9 - k, 13)
                    break
    elif kind == "saddle":
        for level in (1, 2, -1, -2):
            r = 0.62 * math.sqrt(2.2 * abs(level))
            for side in (1, -1):
                far = [-2.6 + 5.2 * i / 80 for i in range(81)]
                curve = [
                    turned(
                        (side * r * math.cosh(t), r * math.sinh(t))
                        if level > 0
                        else (r * math.sinh(t), side * r * math.cosh(t)),
                        turn,
                    )
                    for t in far
                ]
                plane.trace(curve, "ln ka" if level > 0 else "ln kb")
            tip = turned((r, 0) if level > 0 else (0, r), turn)
            tip = tip if abs(tip[0]) < 3 and abs(tip[1]) < 1.95 else (-tip[0], -tip[1])
            if abs(tip[1]) < 1.95:
                plane.text(tip, 5 + level, 13)
        for side in (1, -1):
            u = turned((6, 6 * side), turn)
            plane.trace([(u[0] * t / 60, u[1] * t / 60) for t in range(-60, 61)], "ln km thin dash")
    else:
        for k in range(-3, 4):
            u, n = polar(7, turn), polar(0.85 * k, turn + math.pi / 2)
            plane.trace([(n[0] + u[0] * t / 60, n[1] + u[1] * t / 60) for t in range(-60, 61)], "ln ka")
            along = polar(-0.7, turn)
            q = (n[0] + along[0], n[1] + along[1])
            if abs(q[0]) < 3.1 and abs(q[1]) < 2.0:
                plane.text(q, 5 + k, 13)
    plane.dot((0, 0), "fl kb", 6)
    names = {
        "min": _("A minimum"),
        "max": _("A maximum"),
        "saddle": _("A saddle point"),
        "none": _("Not a critical point"),
    }
    whys = {
        "min": _("Closed curves, and the values grow as you leave the point, whichever way you go."),
        "max": _("Closed curves, and the values fall as you leave the point, whichever way you go."),
        "saddle": _("The curves cross there: f goes up one way and down the other, as on a mountain pass."),
        "none": _("The values go straight through it from one side to the other: the gradient is not zero."),
    }
    return choose(
        rng,
        _("Level curves of f, each with its value. What is the dot?"),
        plane.svg(_("Minimum, maximum or saddle")),
        names[kind],
        [names[k] for k in names if k != kind],
        whys[kind],
        kind=kind,
        turn=turn,
    )


@scene("function-convergence", "Convergence of functions", "analysis")
def function_convergence(rng: random.Random) -> Drawing:
    kind = rng.choice(("uniform", "pointwise", "none"))
    every: dict[str, Callable[[int, float], float]] = {
        "uniform": lambda n, x: 1.25 * math.sin(7 * x) / n**0.95,
        "pointwise": lambda n, x: 1.25 * (1.6 * n * x * math.exp(1 - 1.6 * n * x)) ** 3,
        "none": lambda n, x: 1.05 * math.sin((2 + 1.35 * n) * x + 0.4),
    }
    f = every[kind]
    plane = Plane((0, 1.0), (-1.5, 1.5), h=200)
    plane.path([(0, 0.24), (1, 0.24), (1, -0.24), (0, -0.24)], "wash kc", close=True)
    plane.line((0, 0), (1, 0), "ln kt dash")
    for n, cls in ((1, "ln ka thin"), (3, "ln ka"), (9, "ln kb")):
        plane.graph(partial(f, n), cls, n=220)
    for k, (n, cls) in enumerate(((1, "ka"), (3, "ka"), (9, "kb"))):
        x = 0.1 + 0.3 * k
        plane.line((x - 0.06, -1.42), (x - 0.01, -1.42), f"ln {cls}{' thin' if n == 1 else ''}")
        plane.text((x + 0.06, -1.42), f"n = {n}", 13)
    names = {
        "uniform": _("Uniformly"),
        "pointwise": _("At each point, but not uniformly"),
        "none": _("Not at all"),
    }
    whys = {
        "uniform": _("From some n on, the whole graph is inside the band: one n does for every x."),
        "pointwise": _("Each x ends up in the band, but the bump keeps its height: at every n some x is outside."),
        "none": _("At most points the values go on swinging: they approach nothing."),
    }  # fmt: skip
    return choose(
        rng,
        _("How do these functions go to 0, the dashed line, as n grows? The band is ε above and below it."),
        plane.svg(_("Convergence of functions")),
        names[kind],
        [names[k] for k in names if k != kind],
        whys[kind],
        kind=kind,
        f=f,
    )


@scene("open-closed", "Open, closed, compact", "analysis")
def open_closed(rng: random.Random) -> Drawing:
    def disc(plane: Plane, p: Point, r: float, edge: str, hollow: bool = False) -> None:
        plane.dot(p, "node" if hollow else "wash ka", r * plane.sx)
        plane.dot(p, f"ln ka{' dash' if edge == 'open' else ''}", r * plane.sx)

    def picture(kind: str) -> str:
        plane = small((-2.4, 2.4))
        if kind in ("open", "closed"):
            disc(plane, (0, 0), 1.35, kind)
        elif kind == "half":
            plane.dot((0, 0), "wash ka", 1.35 * plane.sx)
            for a, cls in ((0, "ln ka"), (math.pi, "ln ka dash")):
                plane.trace([polar(1.35, a + k * math.pi / 40) for k in range(41)], cls)
        elif kind == "dot":
            disc(plane, (-0.4, 0), 1.2, "open")
            plane.dot((1.7, 0.9), "fl ka", 4)
        elif kind == "plane":
            plane.path([(-2.4, -0.5), (2.4, -0.5), (2.4, 1.8), (-2.4, 1.8)], "wash ka", close=True)
            plane.line((-2.4, -0.5), (2.4, -0.5), "ln ka")
            for x in (-1.6, 0, 1.6):
                plane.arrow((x, 0.7), (x, 1.6), "ka", head=8)
        elif kind == "ring":
            plane.shape(_annulus(plane, 1.5, 0.7), "wash ka")
            plane.dot((0, 0), "ln ka", 1.5 * plane.sx)
            plane.dot((0, 0), "ln ka dash", 0.7 * plane.sx)
        elif kind == "solid ring":
            plane.shape(_annulus(plane, 1.5, 0.7), "wash ka")
            plane.dot((0, 0), "ln ka", 1.5 * plane.sx)
            plane.dot((0, 0), "ln ka", 0.7 * plane.sx)
        elif kind == "two":
            disc(plane, (-1.05, 0.2), 0.8, "closed")
            disc(plane, (1.15, -0.2), 0.8, "closed")
        elif kind == "ell":
            corners = [(-1.4, 1.4), (-0.5, 1.4), (-0.5, -0.5), (1.4, -0.5), (1.4, -1.4), (-1.4, -1.4)]
            plane.path(corners, "wash ka", close=True)
            plane.path(corners, "ln ka", close=True)
        else:  # leaf: an ellipse on its side
            plane.oval((0, 0), 1.7 * plane.sx, 0.95 * plane.sx, "wash ka", 25)
            plane.oval((0, 0), 1.7 * plane.sx, 0.95 * plane.sx, "ln ka", 25)
        return plane.svg()

    edge = _("A full edge belongs to the set, a dashed one does not.")
    forms = {
        "open": (
            _("Which of these sets is open?"), "open", ("closed", "half", "dot", "ring"),
            _("Around each of its points there is room for a small disc: it has none of its edge."),
        ),
        "closed": (
            _("Which of these sets is closed?"), rng.choice(("closed", "plane")), ("open", "half", "dot", "ring"),
            _("It has all of its edge: a sequence in it cannot converge to a point outside."),
        ),
        "compact": (
            _("Which of these sets is compact?"), rng.choice(("closed", "solid ring", "two")), ("open", "plane", "ring", "half"),
            _("In the plane, compact is closed and bounded: all of its edge, and no way to infinity."),
        ),
        "convex": (
            _("Which of these sets is convex?"), "leaf", ("solid ring", "two", "ell"),
            _("The segment between any two of its points stays inside it."),
        ),
        "connected": (
            _("Which of these sets is not connected?"), "two", ("solid ring", "ell", "leaf"),
            _("It is in two pieces: no path in it goes from one to the other."),
        ),
    }  # fmt: skip
    form = rng.choice(list(forms))
    ask, right, wrong, why = forms[form]
    picked = rng.sample([w for w in wrong if w != right], 3)
    if form in ("open", "closed", "compact"):
        ask = f"{ask} {edge}"
    return among(
        rng, ask, picture(right), [picture(w) for w in picked], why, form=form, good=right, bad=picked
    )


def _annulus(plane: Plane, big: float, little: float) -> str:
    x, y = plane.at((0, 0))
    out = ""
    for r in (big * plane.sx, little * plane.sx):
        out += f"M{x - r:.1f} {y:.1f} A{r:.1f} {r:.1f} 0 1 0 {x + r:.1f} {y:.1f} A{r:.1f} {r:.1f} 0 1 0 {x - r:.1f} {y:.1f} Z "
    return out  # the page fills it by the even-odd rule


@scene("norms", "Unit balls", "analysis algebra")
def norms(rng: random.Random) -> Drawing:
    kind = rng.choice(("1", "2", "inf", "half"))
    plane = Plane((-2.1, 2.1), (-1.4, 1.4))
    plane.axes()
    power = {"1": 1.0, "2": 2.0, "half": 0.5}.get(kind)
    if power is None:
        points = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    else:
        points = [
            (
                math.copysign(abs(math.cos(t)) ** (2 / power), math.cos(t)),
                math.copysign(abs(math.sin(t)) ** (2 / power), math.sin(t)),
            )
            for t in (k * math.tau / 160 for k in range(160))
        ]
    plane.path(points, "wash ka", close=True)
    plane.path(points, "ln ka", close=True)
    plane.text((1, 0), "1", 14, dx=9, dy=13)
    plane.text((0, 1), "1", 14, dx=10, dy=-10)
    names = {
        "1": "$|x| + |y|$",
        "2": r"$\sqrt{x^2 + y^2}$",
        "inf": r"$\max(|x|, |y|)$",
        "half": _("Of none: it is not one"),
    }
    whys = {
        "1": _("$|x| + |y| = 1$ is a square standing on a corner."),
        "2": _("$x^2 + y^2 = 1$ is the circle, the usual distance."),
        "inf": _("The larger of $|x|$ and $|y|$ is 1 all along this square."),
        "half": _("The unit ball of a norm is convex, by the triangle inequality, and this one caves in."),
    }
    return choose(
        rng,
        _("Of which norm of the plane is this the unit ball?"),
        plane.svg(_("Unit balls")),
        names[kind],
        [names[k] for k in names if k != kind],
        whys[kind],
        kind=kind,
        points=points,
    )


@scene("phase-portrait", "Equilibria", "analysis")
def phase_portrait(rng: random.Random) -> Drawing:
    kind = rng.choice(("saddle", "sink", "source", "spiral in", "spiral out", "centre"))
    turn = math.radians(rng.uniform(-40, 40))
    way = rng.choice((-1, 1))
    m = {
        "saddle": (0.8, 0, 0, -0.8),
        "sink": (-0.5, 0, 0, -1.1),
        "source": (0.5, 0, 0, 1.1),
        "spiral in": (-0.22, -way, way, -0.22),
        "spiral out": (0.22, -way, way, 0.22),
        "centre": (0, -way * 1.5, way * 0.7, 0),
    }[kind]

    def flow(p: Point) -> Point:
        x, y = turned(p, -turn)
        return turned((m[0] * x + m[1] * y, m[2] * x + m[3] * y), turn)

    plane = Plane((-3.3, 3.3), (-2.2, 2.2))

    def follow(p: Point, dt: float, n: int) -> list[Point]:
        out = [p]
        for _i in range(n):
            k1 = flow(p)
            k2 = flow((p[0] + dt / 2 * k1[0], p[1] + dt / 2 * k1[1]))
            p = (p[0] + dt * k2[0], p[1] + dt * k2[1])
            out.append(p)
            if max(abs(p[0]) / 3.3, abs(p[1]) / 2.2) > 1.1 or math.hypot(*p) < 0.06:
                break
        return out

    if kind == "centre":
        starts = [polar(r, turn) for r in (0.6, 1.2, 1.8)]
        n = 156
    elif kind.startswith("spiral"):
        out = kind == "spiral out"
        starts = [polar(0.16 if out else 2.6, turn + k * math.pi) for k in range(2)]
        n = 700
    else:
        edge = 0.14 if kind == "source" else 2.35
        starts = [polar(edge, turn + k * math.pi / 5 + 0.3) for k in range(10)]
        if kind == "saddle":
            starts = [
                turned((sx * d, sy * 2.6), turn) for sx in (1, -1) for sy in (1, -1) for d in (0.22, 0.7)
            ]
        n = 400
    for start in starts:
        path = follow(start, 0.04, n)
        plane.trace(path, "ln ka")
        seen = [p for p in path if plane.inside(p)]
        if len(seen) > 12:
            at = (
                min(seen, key=lambda p: abs(math.hypot(*p) - 1.35))
                if kind != "centre"
                else seen[len(seen) // 2]
            )
            v = flow(at)
            long = math.hypot(*v) or 1
            tip = (at[0] + 0.17 * v[0] / long, at[1] + 0.17 * v[1] / long)
            plane.arrow((at[0] - 0.33 * v[0] / long, at[1] - 0.33 * v[1] / long), tip, "ka", head=13)
    if kind == "saddle":
        for angle, back in ((0, False), (math.pi, False), (math.pi / 2, True), (-math.pi / 2, True)):
            far, near = polar(2.1, turn + angle), polar(0.25, turn + angle)
            plane.arrow(*((far, near) if back else (near, far)), "kb")
    plane.dot((0, 0), "fl kt", 5)
    names = {
        "saddle": _("A saddle"),
        "sink": _("A stable node"),
        "source": _("An unstable node"),
        "spiral in": _("A stable spiral"),
        "spiral out": _("An unstable spiral"),
        "centre": _("A centre"),
    }
    whys = {
        "saddle": _("In along one line, out along the other: one negative eigenvalue and one positive."),
        "sink": _("Everything comes in without turning round: two negative eigenvalues."),
        "source": _("Everything goes out without turning round: two positive eigenvalues."),
        "spiral in": _("It turns and comes in: complex eigenvalues, their real part negative."),
        "spiral out": _("It turns and goes out: complex eigenvalues, their real part positive."),
        "centre": _("It turns for ever on closed curves: purely imaginary eigenvalues."),
    }
    twin = {"sink": "source", "source": "sink", "spiral in": "spiral out", "spiral out": "spiral in"}.get(
        kind
    )
    rest = [k for k in names if k not in (kind, twin)]
    others = ([twin] if twin else []) + rng.sample(rest, 2 if twin else 3)
    return choose(
        rng,
        _("The solutions of X′ = AX follow the arrows. What is the equilibrium at 0?"),
        plane.svg(_("Equilibria")),
        names[kind],
        [names[k] for k in others],
        whys[kind],
        kind=kind,
        matrix=m,
    )


@scene("slope-field", "Differential equations", "analysis maths")
def slope_field(rng: random.Random) -> Drawing:
    every: dict[str, Callable[[float, float], float]] = {
        "$y' = y$": lambda x, y: y,
        "$y' = -y$": lambda x, y: -y,
        "$y' = x$": lambda x, y: x,
        "$y' = -x$": lambda x, y: -x,
        "$y' = x + y$": lambda x, y: x + y,
        "$y' = xy$": lambda x, y: x * y,
        "$y' = 1 - y$": lambda x, y: 1 - y,
        "$y' = y - x$": lambda x, y: y - x,
    }
    name = rng.choice(list(every))
    f = every[name]
    plane = Plane((-3.3, 3.3), (-2.3, 2.3))
    plane.axes()
    for i in range(-6, 7):
        for j in range(-4, 5):
            x, y = i * 0.5, j * 0.5
            angle = math.atan(f(x, y))
            dx, dy = polar(0.18, angle)
            plane.line((x - dx, y - dy), (x + dx, y + dy), "ln ka short")
    with plane.after():
        for start in ((-1.0, 0.4), (1.0, -0.8)):
            for way in (1, -1):
                x, y = start
                run = [(x, y)]
                for _i in range(160):
                    s = f(x, y)
                    x, y = x + way * 0.025, y + way * 0.025 * s
                    run.append((x, y))
                plane.trace(run, "ln kb")
    wrong = rng.sample([k for k in every if k != name], 3)
    return choose(
        rng,
        _("The short lines are the slopes of the solutions. Of which equation?"),
        plane.svg(_("Differential equations")),
        name,
        wrong,
        _("At each point the equation gives the slope: try it on the axes, where x or y is 0."),
        name=name,
    )


@scene("fourier", "Fourier series", "analysis")
def fourier(rng: random.Random) -> Drawing:
    n = rng.choice((1, 2, 3, 5))
    plane = Plane((-0.4, 3 * math.pi), (-1.5, 1.5), h=170)
    plane.line((-0.4, 0), (3 * math.pi, 0), "ln km thin")
    for k in range(3):
        level = 1 if k % 2 == 0 else -1
        plane.line((k * math.pi, level), ((k + 1) * math.pi, level), "ln km dash")
        if k:
            plane.line((k * math.pi, -1), (k * math.pi, 1), "ln km dash thin")
    plane.graph(
        lambda x: 4 / math.pi * sum(math.sin((2 * k + 1) * x) / (2 * k + 1) for k in range(n)), "ln ka", n=400
    )
    return choose(
        rng,
        _("The sum of the first terms of the square wave's Fourier series. How many terms?"),
        plane.svg(_("Fourier series")),
        str(n),
        [str(k) for k in (1, 2, 3, 4, 5) if k != n][:: rng.choice((-1, 1))],
        _("Count the bumps on one step: as many as the terms. Those by the jump never go away (Gibbs)."),
        n=n,
    )


@scene("power-series", "Power series", "analysis")
def power_series(rng: random.Random) -> Drawing:
    plane = Plane((-3.6, 3.6), (-2.35, 2.35))
    plane.axes()
    r = 1.5
    plane.dot((0, 0), "wash ka", r * plane.sx)
    plane.dot((0, 0), "ln ka", r * plane.sx)
    start = rng.uniform(0, math.tau)
    form = rng.choice(("in", "out", "edge"))
    spread = {"in": (0.78, "in"), "out": (2.45, "out"), "edge": (r, "edge")}
    kinds = [form, *rng.sample([k for k in spread if k != form] * 2, 3)]
    places = []
    for k, kind in enumerate(kinds):
        angle = start + k * math.tau / 4 + rng.uniform(-0.25, 0.25)
        p = polar(spread[kind][0], angle)
        if abs(p[1]) > 1.95:
            p = (
                math.copysign(math.sqrt(max(spread[kind][0] ** 2 - 1.95**2, 0)), p[0]),
                math.copysign(1.95, p[1]),
            )
        places.append((p, kind))
    for p, kind in places:
        with plane.spot(kind == form, _("A point")):
            plane.touch(p, 19)
            plane.dot(p, "fl kb", 5)
            plane.ring(p)
    plane.arrow((0, 0), polar(r, 0.35 + math.pi), "kt", head=8)
    plane.text(polar(r * 0.5, 0.35 + math.pi), "R", 14, "it", dy=-11)
    asks = {
        "in": _(
            "A power series around 0 has radius of convergence R. Tap a point where it surely converges."
        ),
        "out": _(
            "A power series around 0 has radius of convergence R. Tap a point where it surely diverges."
        ),
        "edge": _(
            "A power series around 0 has radius of convergence R. Tap the point where R alone does not tell."
        ),
    }
    return Drawing(
        asks[form],
        _("Inside the disc it converges, outside it diverges; on the circle it depends on the series."),
        plane.svg(_("Power series")),
        facts={"r": r, "form": form, "places": places},
    )


@scene("mean-value", "The mean value theorem", "analysis maths")
def mean_value(rng: random.Random) -> Drawing:
    a, b = 0.35, 5.65
    mirror, upside = rng.random() < 0.5, rng.random() < 0.5
    rate = rng.uniform(0.55, 0.75)

    def f(x: float) -> float:
        t = 6 - x if mirror else x
        y = 3.4 * (1 - math.exp(-rate * t))
        return 3.4 - y if upside else y

    slope = (f(b) - f(a)) / (b - a)

    def steep(x: float) -> float:
        return (f(x + 1e-4) - f(x - 1e-4)) / 2e-4

    c = min((a + (b - a) * k / 4000 for k in range(1, 4000)), key=lambda x: abs(steep(x) - slope))
    others = [x for x in (c - 1.25, c + 1.25, c + 2.5, c - 2.5, c + 3.6, c - 3.6) if a + 0.35 < x < b - 0.35]
    plane = Plane((0, 6), (-0.35, 3.75), h=200)
    plane.line((a, f(a)), (b, f(b)), "ln km dash")
    plane.graph(f, "ln ka", a, b)
    for x, name in ((a, "A"), (b, "B")):
        plane.dot((x, f(x)), "fl kt", 5)
        plane.text((x, f(x)), name, 15, "it", dy=-15 if f(x) < 3 else 16)
    for x in [c, *others[:3]]:
        with plane.spot(x == c, _("A point")):
            plane.touch((x, f(x)), 19)
            plane.dot((x, f(x)), "fl kb", 5)
            plane.ring((x, f(x)))
    with plane.after():
        plane.trace([(c + t / 10, f(c) + slope * t / 10) for t in range(-14, 15)], "ln kb")
    return Drawing(
        _("Tap the point c that the mean value theorem promises between A and B."),
        _(r"There the tangent is parallel to the chord: $f'(c) = \frac{f(b) - f(a)}{b - a}$."),
        plane.svg(_("The mean value theorem")),
        facts={"f": f, "a": a, "b": b, "c": c, "others": others[:3]},
    )


@scene("known-graphs", "Graphs to know", "analysis maths")
def known_graphs(rng: random.Random) -> Drawing:
    every: dict[str, tuple[Function, float, float, str]] = {
        r"$y = \ln x$": (math.log, 0.02, 3.2, _("ln x starts from x = 0, is 0 at 1, and grows slower and slower.")),
        "$y = e^x$": (math.exp, -3.2, 3.2, _("$e^x$ is always positive, 1 at 0, and grows faster and faster.")),
        r"$y = \sqrt{x}$": (math.sqrt, 0, 3.2, _("√x starts at 0, straight up, then bends: it has no value for negative x.")),
        r"$y = \frac{1}{x}$": (lambda x: 1 / x if x else math.inf, -3.2, 3.2, _("1/x has two branches, and goes off to infinity at 0.")),
        "$y = x^3$": (lambda x: x**3, -3.2, 3.2, _("$x^3$ keeps the sign of x, and is flat at 0 without turning.")),
        r"$y = \arctan x$": (math.atan, -3.2, 3.2, _("arctan x levels off at π/2 on the right and at −π/2 on the left.")),
        r"$y = |x|$": (abs, -3.2, 3.2, _("|x| is x without its sign: two straight lines and a corner at 0.")),
        r"$y = \sin x$": (math.sin, -3.2, 3.2, _("sin x goes up and down between −1 and 1, and is 0 at 0.")),
    }  # fmt: skip
    asked, *others = rng.sample(list(every), 4)

    def picture(name: str) -> str:
        f, a, b, _why = every[name]
        plane = small((-3.2, 3.2), (-2.4, 2.4))
        plane.axes()
        if name == r"$y = \frac{1}{x}$":
            plane.graph(f, "ln ka", a, -0.05, 200)
            plane.graph(f, "ln ka", 0.05, b, 200)
        else:
            plane.graph(f, "ln ka", a, b, 200)
        return plane.svg()

    return among(
        rng,
        _("Which is the graph of {function}?", function=asked),
        picture(asked),
        [picture(k) for k in others],
        every[asked][3],
        asked=asked,
        others=others,
    )


@scene("lagrange", "Lagrange multipliers", "analysis optimisation")
def lagrange(rng: random.Random) -> Drawing:
    a, b = 1.0, 0.62
    turn = math.radians(rng.uniform(-25, 25))
    lean = math.radians(rng.choice((-1, 1)) * rng.uniform(12, 28))
    centre = (rng.uniform(-0.7, 0.7), 1.15)
    d, p0 = polar(1, lean), (0.0, -0.85)

    def level(p: Point) -> float:
        x, y = turned((p[0] - centre[0], p[1] - centre[1]), -turn)
        return (x / a) ** 2 + (y / b) ** 2

    def on(t: float) -> Point:
        return p0[0] + t * d[0], p0[1] + t * d[1]

    best = min((k / 500 for k in range(-1700, 1701)), key=lambda t: level(on(t)))
    plane = Plane((-3.5, 3.5), (-2.35, 2.35))
    lowest = math.sqrt(level(on(best)))
    for k, scale in enumerate((lowest / 3, lowest * 2 / 3, lowest, lowest * 4 / 3)):
        _ring(plane, centre, scale * a, scale * b, turn)
        for angle in (1.57, 2.6, 0.55, 3.3, -0.15, 3.8, -0.7):
            at = turned((scale * a * math.cos(angle), scale * b * math.sin(angle)), turn)
            q = (centre[0] + at[0], centre[1] + at[1])
            from_line = (q[1] - p0[1]) * d[0] - (q[0] - p0[0]) * d[1]
            if q[1] < 2.1 and abs(q[0]) < 3.2 and from_line > 0.55:
                plane.text(q, 9 - 2 * k, 13)
                break
    plane.trace([on(t / 20) for t in range(-90, 91)], "ln kt thick")
    places = [t for t in (best - 1.9, best - 0.95, best, best + 0.95, best + 1.9) if abs(on(t)[0]) < 3.1]
    for t in places:
        with plane.spot(t == best, _("A point")):
            plane.touch(on(t), 19)
            plane.dot(on(t), "fl kb", 5)
            plane.ring(on(t))
    return Drawing(
        _("The curves are the levels of f. Tap the highest point of f on the thick line."),
        _(
            r"There the line only touches a level curve: the gradients are parallel, $\nabla f = \lambda \nabla g$."
        ),
        plane.svg(_("Lagrange multipliers")),
        facts={"level": level, "on": on, "best": best, "places": places},
    )
