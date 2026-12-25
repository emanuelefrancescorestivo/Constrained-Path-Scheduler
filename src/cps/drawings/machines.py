"""Drawings of machine learning, neural networks and what they do to people (DECISIONS.md D345)."""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Callable, Sequence
from itertools import pairwise

from ..i18n import _
from .registry import scene
from .sheet import Drawing, Plane, Point, Sheet, among, choose, polar, said, small, turned

Function = Callable[[float], float]


def _layers(
    sheet: Sheet, sizes: Sequence[int], x0: float, x1: float, h: float, r: float
) -> list[list[Point]]:
    gap = (x1 - x0) / (len(sizes) - 1)
    out = []
    for i, n in enumerate(sizes):
        step = min(h / max(sizes), 2.9 * r)
        out.append([(x0 + gap * i, h / 2 + (k - (n - 1) / 2) * step) for k in range(n)])
    return out


@scene("network", "Layers and weights", "learning")
def network(rng: random.Random) -> Drawing:
    sizes = [rng.randint(2, 4), rng.randint(3, 5), rng.randint(2, 4), rng.randint(1, 3)]
    if rng.random() < 0.5:
        sizes = [sizes[0], sizes[1], sizes[3]]
    sheet = Sheet(320, 190)
    at = _layers(sheet, sizes, 36, 284, 190, 12)
    for a, b in pairwise(at):
        for p in a:
            for q in b:
                sheet.line(p, q, "ln km thin")
    for i, column in enumerate(at):
        for p in column:
            sheet.dot(p, f"node {'ka-edge' if i == 0 else 'kb-edge' if i == len(at) - 1 else ''}".strip(), 12)
    pairs = list(pairwise(sizes))
    weights = sum(a * b for a, b in pairs)
    biases = rng.random() < 0.4
    right = weights + (sum(sizes[1:]) if biases else 0)
    worked = " + ".join(f"{a} × {b}" for a, b in pairs)
    near = [sum(sizes), weights + sum(sizes[1:]) if not biases else weights, math.prod(sizes), right + sizes[-1], right - sizes[0], right + 2]  # fmt: skip
    return choose(
        rng,
        _("How many numbers does this network learn, its biases counted?")
        if biases
        else _("How many weights does this network have, without its biases?"),
        sheet.svg(_("Layers and weights")),
        str(right),
        [str(x) for x in near if x > 0 and x != right],
        _("Each line is a weight, {weights}; each circle after the first layer has a bias, {biases} more.",
          weights=worked, biases=sum(sizes[1:])) if biases
        else _("Each line is a weight, and every circle is joined to all of the next layer: {weights}.", weights=worked),
        sizes=sizes,
        biases=biases,
        right_one=right,
    )  # fmt: skip


ACTIVATIONS: dict[str, Function] = {
    "ReLU": lambda x: max(0.0, x),
    "Sigmoid": lambda x: 1 / (1 + math.exp(-2.2 * x)),
    "Tanh": lambda x: math.tanh(1.4 * x),
    "Leaky ReLU": lambda x: x if x > 0 else 0.18 * x,
}


@scene("activations", "Activation functions", "learning")
def activations(rng: random.Random) -> Drawing:
    whys = {
        "ReLU": _("ReLU: 0 for what is negative, and x itself for the rest."),
        "Sigmoid": _("Sigmoid: from 0 to 1. Flat at both ends, where its gradient all but vanishes."),
        "Tanh": _("Tanh: from −1 to 1, through 0. Flat at both ends, as the sigmoid is."),
        "Leaky ReLU": _("Leaky ReLU: a small slope for what is negative, so that no neuron stops learning."),
        "Step": _(
            "The step of the first perceptron: 0 or 1. Its slope is 0, so there is nothing to descend."
        ),
    }

    def plot(plane: Plane, name: str) -> str:
        plane.axes()
        plane.line((plane.x[0], 1), (plane.x[1], 1), "ln km thin dash")
        plane.text((plane.x[0], 1), "1", 12, "km", dx=7, dy=-8)
        if name == "Step":
            plane.path([(-3, 0), (0, 0), (0, 1), (3, 1)], "ln ka")
        else:
            plane.graph(ACTIVATIONS[name], "ln ka", n=180)
        return plane.svg(_("Activation functions") if plane.w > 200 else "")

    names = {k: k for k in whys} | {"Sigmoid": _("Sigmoid"), "Step": _("Step")}
    asked, *others = rng.sample(list(names), 4)
    if rng.random() < 0.5:
        return choose(
            rng,
            _("Which activation function is this?"),
            plot(Plane((-3, 3), (-1.3, 2.1), h=180), asked),
            names[asked],
            [names[k] for k in others],
            whys[asked],
            asked=asked,
        )
    return among(
        rng,
        _("Which of these is called {name}?", name=names[asked]),
        plot(small((-3, 3), (-1.3, 2.1), h=112), asked),
        [plot(small((-3, 3), (-1.3, 2.1), h=112), k) for k in others],
        whys[asked],
        asked=asked,
        others=others,
    )


@scene("learning-rate", "Gradient descent", "learning optimisation")
def learning_rate(rng: random.Random) -> Drawing:
    a, b = 1.0, 6.0  # f = (a x² + b y²) / 2: a long valley
    rates = {"small": 0.03, "right": 0.24, "large": 0.34}
    kind = rng.choice(list(rates))
    turn = math.radians(rng.uniform(-20, 20))
    plane = Plane((-3.5, 3.5), (-2.05, 2.05))
    for k in (0.6, 1.3, 2.1, 3.0, 4.0):
        points = [
            turned((k * math.cos(t * math.tau / 90), k * math.sin(t * math.tau / 90) / math.sqrt(b)), turn)
            for t in range(91)
        ]
        plane.trace(points, "ln km thin")
    x, y = -3.0, 0.78 * rng.choice((-1, 1))
    walk = [(x, y)]
    for _k in range(10):
        x, y = x - rates[kind] * a * x, y - rates[kind] * b * y
        walk.append((x, y))
    drawn = [turned(p, turn) for p in walk]
    for p, q in pairwise(drawn):
        if plane.inside(q) and plane.inside(p) and math.dist(p, q) > 0.05:
            plane.line(p, q, "ln kb")
    for p in drawn:
        if plane.inside(p):
            plane.dot(p, "fl kb", 3.4)
    plane.dot((0, 0), "fl kt", 4)
    plane.text(drawn[0], _("start"), 13, dx=16, dy=-14 if drawn[0][1] > 0 else 15)
    names = {"small": _("Too small"), "right": _("About right"), "large": _("Too large")}
    whys = {
        "small": _("Each step is tiny: it goes the right way, and after ten it is still far."),
        "right": _("It comes down the valley and settles near the lowest point in a few steps."),
        "large": _(
            "Each step jumps over the valley's floor and lands higher up on the other side: it never settles."
        ),
    }
    return choose(
        rng,
        _("Ten steps of gradient descent, towards the dot in the middle. The learning rate is:"),
        plane.svg(_("Gradient descent")),
        names[kind],
        [names[k] for k in names if k != kind],
        whys[kind],
        kind=kind,
        walk=walk,
    )


def _polynomial(points: Sequence[Point], degree: int) -> Function:
    """The least squares polynomial of a degree, by its normal equations."""
    n = degree + 1
    rows = [
        [sum(x ** (i + j) for x, _y in points) for j in range(n)] + [sum(y * x**i for x, y in points)]
        for i in range(n)
    ]
    for i in range(n):
        best = max(range(i, n), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        for r in range(n):
            if r != i:
                k = rows[r][i] / rows[i][i]
                rows[r] = [u - k * v for u, v in zip(rows[r], rows[i], strict=True)]
    coefficients = [rows[i][n] / rows[i][i] for i in range(n)]
    return lambda x: sum(c * x**i for i, c in enumerate(coefficients))


@scene("overfitting", "Overfitting", "learning chance")
def overfitting(rng: random.Random) -> Drawing:
    if rng.random() < 0.5:
        while True:
            points = [
                (x := -1.75 + 0.5 * k, 0.55 * x * x - 0.7 + 0.42 * (-1) ** k * rng.uniform(0.5, 1))
                for k in range(8)
            ]
            fits = {
                "line": _polynomial(points, 1),
                "curve": _polynomial(points, 2),
                "wild": _polynomial(points, 6),
            }
            fits["flat"] = _polynomial(points, 0)
            swing = max(
                abs(fits["wild"](-1.75 + 3.5 * k / 60) - fits["curve"](-1.75 + 3.5 * k / 60))
                for k in range(61)
            )
            if 0.45 < swing < 1.6:
                break

        def picture(kind: str) -> str:
            plane = small((-2.1, 2.1), (-1.75, 2.0), h=112)
            plane.graph(fits[kind], "ln kb", n=160)
            for p in points:
                plane.dot(p, "fl ka", 3.6)
            return plane.svg()

        return among(
            rng,
            _("Four models of the same points. Which one overfits?"),
            picture("wild"),
            [picture(k) for k in ("line", "curve", "flat")],
            _("It bends to pass by every point, noise and all: on new points it will be wrong."),
            points=points,
            fits=fits,
        )
    low = rng.uniform(3.6, 4.6)

    def train(x: float) -> float:
        return 0.35 + 2.75 * math.exp(-0.42 * x)

    def held(x: float) -> float:
        return train(x) + 0.22 + 0.045 * max(0.0, x - low + 2.6) ** 1.62

    best = min((k / 100 for k in range(20, 960)), key=held)
    plane = Plane((0, 10), (0, 3.6), h=200)
    plane.line((0, 0), (10, 0), "ln km thin")
    plane.line((0, 0), (0, 3.6), "ln km thin")
    plane.graph(train, "ln ka")
    plane.graph(held, "ln kb")
    plane.text((9.9, train(8.4)), _("training loss"), 13, "", "end", dy=12)
    plane.text((9.0, held(7.5)), _("validation loss"), 13, "", "end", dy=-34)
    places = sorted((best - 2.7, best, best + 2.2, 9.4))
    for x in places:
        with plane.spot(x == best, _("A point")):
            plane.touch((x, held(x)), 20)
            plane.dot((x, held(x)), "fl kb", 5)
            plane.ring((x, held(x)))
    return Drawing(
        _("The losses of a network as it trains. Tap where to stop."),
        _(
            "After it the network does better on what it has seen and worse on what it has not: it learns by heart."
        ),
        plane.svg(_("Overfitting")),
        facts={"held": held, "best": best, "places": places},
    )


@scene("backpropagation", "Backpropagation", "learning")
def backpropagation(rng: random.Random) -> Drawing:
    values = [k for k in range(-5, 7) if k not in (0, 1, -1)]
    while True:
        x, y, z = rng.sample(values, 3)
        first_sum = rng.random() < 0.5
        q = x + y if first_sum else x * y
        out = q * z if first_sum else q + z
        slopes = {"x": z, "y": z, "z": q} if first_sum else {"x": y, "y": x, "z": 1}
        asked = rng.choice("xyz" if first_sum else "xy")
        right = slopes[asked]
        wrong = [w for w in (q, z, x, y, 1, out, -right) if w != right]
        if q not in (0, 1) and len(dict.fromkeys(wrong)) >= 3 and abs(out) < 40:
            break
    sheet = Sheet(320, 176)
    at = {
        "x": (30.0, 34.0),
        "y": (30.0, 100.0),
        "z": (118.0, 146.0),
        "q": (132.0, 67.0),
        "out": (218.0, 104.0),
    }
    worth = {"x": x, "y": y, "z": z, "q": q, "out": out}
    for a, b in (("x", "q"), ("y", "q"), ("q", "out"), ("z", "out")):
        sheet.arrow(at[a], at[b], "km", gap=19)
    sheet.arrow(at["out"], (300, 104), "km", gap=0)
    sheet.text((268, 104), out, 16, dy=-13)
    sheet.text(((at["q"][0] + at["out"][0]) / 2, (at["q"][1] + at["out"][1]) / 2), q, 15, dx=6, dy=-13)
    for name in "xyz":
        sheet.node(at[name], name, 18, "ka-edge", 16)
        sheet.text(at[name], worth[name], 15, dx=33 if name != "z" else -32, dy=-13 if name != "z" else 0)
    sheet.node(at["q"], "+" if first_sum else "×", 18, size=19)
    sheet.node(at["out"], "×" if first_sum else "+", 18, size=19)
    return choose(
        rng,
        _("The numbers are the values going forward. What gradient comes back to {name}?", name=asked),
        sheet.svg(_("Backpropagation")),
        said(right),
        [said(w) for w in wrong],
        _("A sum passes the gradient on as it is; a product passes it on times the other input."),
        x=x, y=y, z=z, first_sum=first_sum, asked=asked, right_one=right,
    )  # fmt: skip


@scene("convolution", "Convolution", "learning")
def convolution(rng: random.Random) -> Drawing:
    if rng.random() < 0.5:
        n, k, s = rng.choice(
            ((5, 3, 1), (6, 3, 1), (5, 3, 2), (7, 3, 2), (6, 2, 2), (6, 2, 1), (7, 3, 1), (7, 3, 4))
        )
        right = (n - k) // s + 1
        cell = 168 / n
        sheet = Sheet(320, 184)
        left, top = 76.0, 8.0
        for i in range(n):
            for j in range(n):
                sheet.box(left + j * cell, top + i * cell, cell, cell, "grid open")
        sheet.box(left, top, cell * n, cell * n, "ln km")
        sheet.box(left + s * cell, top, k * cell, k * cell, "wash ka")
        sheet.box(left + s * cell, top, k * cell, k * cell, "ln ka dash")
        sheet.box(left, top, k * cell, k * cell, "wash kb")
        sheet.box(left, top, k * cell, k * cell, "ln kb")
        every = [
            f"{x} × {x}"
            for x in dict.fromkeys((n - k + 1, n - k, n, n // s, right + 1, right - 1, k))
            if x > 0
        ]
        size = f"{right} × {right}"
        return choose(
            rng,
            _("A {k} × {k} filter on a {n} × {n} image, stride {s}, no padding. What size comes out?", k=k, n=n, s=s),
            sheet.svg(_("Convolution")),
            size,
            [x for x in every if x != size],
            _("The filter has {right} places in each direction: ({n} − {k}) / {s} + 1.", right=right, n=n, k=k, s=s),
            n=n, k=k, s=s, right_one=right,
        )  # fmt: skip
    kernels = ([[1, 0], [0, 1]], [[1, -1], [1, -1]], [[1, 1], [-1, -1]], [[0, 1], [1, 0]], [[2, 0], [0, -1]])
    while True:
        image = [[rng.randint(0, 4) for _c in range(4)] for _r in range(4)]
        kernel = rng.choice(kernels)
        r, c = rng.randrange(3), rng.randrange(3)
        patch = [[image[r + i][c + j] for j in range(2)] for i in range(2)]
        value = sum(patch[i][j] * kernel[i][j] for i in range(2) for j in range(2))
        flat = sum(map(sum, patch))
        crossed = sum(patch[i][j] * kernel[j][i] for i in range(2) for j in range(2))
        wrong = [w for w in (flat, crossed, -value, value + 1, value - 1, value + 2) if w != value]
        if len(dict.fromkeys(wrong)) >= 3 and value != 0:
            break
    sheet = Sheet(320, 152)

    def grid(x: float, y: float, rows: Sequence[Sequence[int | str]], size: float) -> None:
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                sheet.box(x + j * size, y + i * size, size, size, "ln km thin")
                sheet.text((x + (j + 0.5) * size, y + (i + 0.5) * size), v, 15)

    sheet.box(8 + c * 30, 16 + r * 30, 60, 60, "wash kb")
    grid(8, 16, image, 30)
    sheet.box(8 + c * 30, 16 + r * 30, 60, 60, "ln kb")
    sheet.text((143, 76), "∗", 20)
    grid(156, 46, kernel, 30)
    sheet.text((228, 76), "=", 20)
    sheet.box(242 + c * 24, 40 + r * 24, 24, 24, "zone kb")
    for i in range(3):
        for j in range(3):
            sheet.box(242 + j * 24, 40 + i * 24, 24, 24, "ln km thin")
    sheet.text((254 + c * 24, 52 + r * 24), "?", 15)
    worked = " + ".join(
        f"{patch[i][j]}×{said(kernel[i][j]) if kernel[i][j] >= 0 else f'({said(kernel[i][j])})'}"
        for i in range(2)
        for j in range(2)
    )
    return choose(
        rng,
        _("An image, a filter, and what comes out. What goes in place of the question mark?"),
        sheet.svg(_("Convolution")),
        said(value),
        [said(w) for w in wrong],
        _("Lay the filter on the orange square, multiply cell by cell, add up: {sum}.", sum=worked),
        image=image, kernel=kernel, at=(r, c), value=value,
    )  # fmt: skip


@scene("pooling", "Max pooling", "learning")
def pooling(rng: random.Random) -> Drawing:
    while True:
        image = [[rng.randint(0, 9) for _c in range(4)] for _r in range(4)]
        r, c = rng.randrange(2), rng.randrange(2)
        block = [image[2 * r + i][2 * c + j] for i in range(2) for j in range(2)]
        whole = max(map(max, image))
        mean = sum(block) / 4
        wrong = [w for w in (whole, min(block), round(mean), sorted(block)[2], sum(block)) if w != max(block)]
        if len(set(block)) == 4 and len(dict.fromkeys(wrong)) >= 3:
            break
    sheet = Sheet(320, 158)
    size = 35.0
    for i in range(4):
        for j in range(4):
            sheet.box(10 + j * size, 9 + i * size, size, size, "grid open")
            sheet.text((10 + (j + 0.5) * size, 9 + (i + 0.5) * size), image[i][j], 16)
    for i in range(2):
        for j in range(2):
            sheet.box(10 + 2 * j * size, 9 + 2 * i * size, 2 * size, 2 * size, "ln km")
            here = (i, j) == (r, c)
            sheet.box(212 + j * 48, 31 + i * 48, 48, 48, "ln km")
            sheet.text(
                (236 + j * 48, 55 + i * 48),
                "?" if here else max(image[2 * i + u][2 * j + v] for u in range(2) for v in range(2)), 17,
            )  # fmt: skip
    sheet.arrow((162, 79), (202, 79), "kt")
    return choose(
        rng,
        _("Max pooling, two by two. What goes in place of the question mark?"),
        sheet.svg(_("Max pooling")),
        str(max(block)),
        [str(w) for w in dict.fromkeys(wrong)],
        _("The largest of its four cells: {cells}.", cells=", ".join(map(str, block))),
        image=image,
        at=(r, c),
    )


@scene("separable", "What a line can separate", "learning")
def separable(rng: random.Random) -> Drawing:
    turn = rng.uniform(0, math.tau)

    def spread(p: Point, n: int, r: float) -> list[Point]:
        out: list[Point] = []
        while len(out) < n:
            q = (p[0] + rng.uniform(-r, r), p[1] + rng.uniform(-r, r))
            if math.dist(p, q) <= r and all(math.dist(q, o) > 0.42 for o in out):
                out.append(q)
        return out

    u = polar(1.0, turn)
    clouds: dict[str, tuple[list[Point], list[Point]]] = {
        "line": (spread(u, 6, 0.78), spread((-u[0], -u[1]), 6, 0.78)),
        "xor": (spread((1.15, 0.85), 3, 0.55) + spread((-1.15, -0.85), 3, 0.55),
                spread((-1.15, 0.85), 3, 0.55) + spread((1.15, -0.85), 3, 0.55)),
        "ring": (spread((0, 0), 5, 0.62), [polar(1.55, turn + k * math.tau / 9) for k in range(9)]),
        "between": ([(x, y) for x in (-1.7, 1.7) for y in (-0.9, 0, 0.9)], spread((0, 0), 6, 0.85)),
    }  # fmt: skip

    def picture(kind: str) -> str:
        plane = small((-2.4, 2.4))
        for p in clouds[kind][0]:
            plane.dot(p, "fl ka", 4)
        for p in clouds[kind][1]:
            plane.square(p, "fl kb", 3.8)
        return plane.svg()

    return among(
        rng,
        _("Circles or squares: which of these can a single neuron tell apart?"),
        picture("line"),
        [picture(k) for k in ("xor", "ring", "between")],
        _("A single neuron draws one straight line: each kind has to be on its own side of it."),
        clouds=clouds,
    )


@scene("support-vectors", "Support vectors", "learning")
def support_vectors(rng: random.Random) -> Drawing:
    turn = math.radians(rng.uniform(-40, 40))
    margin = 0.72

    def on(along: float, off: float) -> Point:
        u, n = polar(along, turn), polar(off, turn + math.pi / 2)
        return u[0] + n[0], u[1] + n[1]

    def fits(p: Point, others: Sequence[Point]) -> bool:
        return abs(p[0]) < 3.1 and abs(p[1]) < 1.95 and all(math.dist(p, q) > 0.86 for q in others)

    every: list[Point] = []
    while len(every) < 10:
        a, b = rng.uniform(-2.0, -0.6), rng.uniform(0.6, 2.0)
        # The third across the road from between the two: were it past one of them, a tilted road would be wider.
        c = rng.uniform(max(a, -0.9) + 0.15, min(b, 0.9) - 0.15)
        every = [on(a, margin), on(b, margin), on(c, -margin)]
        if not all(fits(p, every[:i]) for i, p in enumerate(every)):
            every = []
            continue
        for side in (1, 1, 1, -1, -1, -1, -1):
            tries = (on(rng.uniform(-2.8, 2.8), side * rng.uniform(margin + 0.6, 2.2)) for _k in range(60))
            every += itertools.islice((p for p in tries if fits(p, every)), 1)
    held, free = every[:3], every[3:]
    plane = Plane((-3.5, 3.5), (-2.3, 2.3))
    for off, cls in ((0.0, "ln kt"), (margin, "ln km thin dash"), (-margin, "ln km thin dash")):
        plane.trace([on(t / 10, off) for t in range(-60, 61)], cls)
    for p in every:
        above = turned(p, -turn)[1] > 0
        with plane.spot(p in held, _("A point")):
            plane.touch(p, 18)
            if above:
                plane.dot(p, "fl ka", 6)
            else:
                plane.square(p, "fl kb", 5.5)
            plane.ring(p, 12)
    return Drawing(
        _("The widest road between circles and squares. Tap a support vector."),
        _(
            "A point on the edge of the road. Move any of the others a little, and the road stays where it is."
        ),
        plane.svg(_("Support vectors")),
        facts={"held": held, "free": free, "turn": turn, "margin": margin},
    )


CIRCLE, SQUARE = "●", "■"


@scene("nearest-neighbours", "Nearest neighbours", "learning")
def nearest_neighbours(rng: random.Random) -> Drawing:
    while True:
        points: list[tuple[Point, bool]] = []
        while len(points) < 11:
            p = polar(rng.uniform(0.5, 2.2), rng.uniform(0, math.tau))
            if abs(p[1]) < 1.8 and all(math.dist(p, q) > 0.5 for q, _s in points):
                points.append((p, rng.random() < 0.5))
        points.sort(key=lambda x: math.hypot(*x[0]))
        far = [math.hypot(*p) for p, _s in points]
        if far[1] - far[0] > 0.18 and far[5] - far[4] > 0.22:
            break
    one = points[0][1]
    five = sum(s for _p, s in points[:5]) >= 3
    plane = Plane((-3.0, 3.0), (-2.05, 2.05))
    for p, round_ in points:
        if round_:
            plane.dot(p, "fl ka", 6)
        else:
            plane.square(p, "fl kb", 5.5)
    plane.dot((0, 0), "node", 11)
    plane.text((0, 0), "?", 15, "in")
    with plane.after():
        plane.dot((0, 0), "ln km thin dash", (far[4] + far[5]) / 2 * plane.sx)
        plane.dot((0, 0), "ln km thin dash", (far[0] + far[1]) / 2 * plane.sx)

    def words(a: bool, b: bool) -> str:
        return f"{CIRCLE if a else SQUARE}  →  {CIRCLE if b else SQUARE}"

    n = sum(s == five for _p, s in points[:5])
    return choose(
        rng,
        _("What does the question mark become with 1 nearest neighbour, and then with 5?"),
        plane.svg(_("Nearest neighbours")),
        words(one, five),
        [words(a, b) for a in (True, False) for b in (True, False) if (a, b) != (one, five)],
        _("The nearest is {one}. Of the five nearest, {n} are {five}, and the majority wins.",
          one=CIRCLE if one else SQUARE, n=n, five=CIRCLE if five else SQUARE),
        points=points,
        one=one,
        five=five,
    )  # fmt: skip


@scene("k-means", "k-means", "learning chance")
def k_means(rng: random.Random) -> Drawing:
    while True:
        side = rng.choice((-1, 1))
        group = [(side * -1.6 + rng.uniform(-0.75, 0.75), rng.uniform(-1.4, 1.4)) for _k in range(4)]
        group += [(side * 2.3 + rng.uniform(-0.3, 0.3), rng.uniform(-1.2, 1.2)) for _k in range(2)]
        n = len(group)
        mean = (sum(x for x, _y in group) / n, sum(y for _x, y in group) / n)
        most = (sum(x for x, _y in group[:4]) / 4, sum(y for _x, y in group[:4]) / 4)
        few = (sum(x for x, _y in group[4:]) / 2, sum(y for _x, y in group[4:]) / 2)
        now = (rng.uniform(-2.4, 2.4), rng.choice((-1, 1)) * rng.uniform(1.75, 1.9))
        places = [mean, most, few]
        near = min(math.dist(p, q) for i, p in enumerate([*places, now]) for q in [*places, now][:i])
        clear = min(math.dist(p, q) for p in places for q in group)
        apart = min(math.dist(p, q) for i, p in enumerate(group) for q in group[:i])
        if near > 1.0 and clear > 0.42 and apart > 0.45:
            break
    plane = Plane((-3.3, 3.3), (-2.2, 2.2))
    for p in group:
        plane.dot(p, "fl ka", 6)
    x, y = plane.at(now)
    for s in (1, -1):
        plane.shape(f"M{x - 7:.1f} {y - 7 * s:.1f} L{x + 7:.1f} {y + 7 * s:.1f}", "ln kt thick")
    for p in places:
        with plane.spot(p == mean, _("A point")):
            plane.touch(p, 20)
            plane.dot(p, "node dash", 12)
            plane.ring(p, 12)
    with plane.after():
        plane.arrow(now, mean, "kt", gap=13)
    return Drawing(
        _("The cross is the centre of the blue points, one step of k-means ago. Tap where it goes now."),
        _("To the average of all its points, those far away included: they pull it off the crowd."),
        plane.svg("k-means"),
        facts={"group": group, "mean": mean},
    )


@scene("decision-tree", "Decision trees", "learning")
def decision_tree(rng: random.Random) -> Drawing:
    by_x = rng.random() < 0.5
    a, b = rng.choice((3, 4, 6, 7)), rng.choice((3, 4, 6, 7))
    left_splits = rng.random() < 0.5
    # First question: x < a (or y < a). One side is a leaf, the other asks y < b (or x < b).
    leaves = [CIRCLE, SQUARE, "▲"]
    rng.shuffle(leaves)
    first, second = ("x", "y") if by_x else ("y", "x")
    sheet = Sheet(320, 176)
    root = (70.0, 22.0)
    kids = [(32.0, 88.0), (108.0, 88.0)]
    deep = kids[0] if left_splits else kids[1]
    ends = [
        (deep[0] - 26 + (6 if left_splits else 0), 152.0),
        (deep[0] + 26 + (6 if left_splits else 0), 152.0),
    ]
    for p, q in ((root, kids[0]), (root, kids[1]), (deep, ends[0]), (deep, ends[1])):
        sheet.line(p, q, "ln km")
    sheet.box(root[0] - 32, root[1] - 14, 64, 28, "node", 6)
    sheet.text(root, f"{first} < {a} ?", 14, "in")
    sheet.box(deep[0] - 30, deep[1] - 14, 60, 28, "node", 6)
    sheet.text(deep, f"{second} < {b} ?", 14, "in")
    lone = kids[1] if left_splits else kids[0]
    for p, sign in ((lone, leaves[0]), (ends[0], leaves[1]), (ends[1], leaves[2])):
        sheet.node(p, sign, 13, size=14)
    sheet.text((root[0] - 27, 57), _("yes"), 12, "km", dx=-7)
    sheet.text((root[0] + 27, 57), _("no"), 12, "km", dx=6)
    ox, oy, size = 164.0, 14.0, 140.0

    def region(x0: float, x1: float, y0: float, y1: float) -> tuple[float, float, float, float]:
        return ox + x0 * size / 10, oy + (10 - y1) * size / 10, (x1 - x0) * size / 10, (y1 - y0) * size / 10

    near = (0, a) if left_splits else (a, 10)  # where the second question is asked
    far = (a, 10) if left_splits else (0, a)
    if by_x:
        parts = [(*far, 0, 10), (*near, 0, b), (*near, b, 10)]
    else:
        parts = [(0, 10, *far), (0, b, *near), (b, 10, *near)]
    asked = rng.randrange(3)
    for k, part in enumerate(parts):
        x, y, w, h = region(*part)
        with sheet.spot(k == asked, _("An area")):
            sheet.box(x, y, w, h, "wash ka touchable")
            sheet.box(x, y, w, h, "ln ka thin")
    sheet.text((ox + size / 2, oy + size), "x", 14, "it", dy=13)
    sheet.text((ox, oy + size / 2), "y", 14, "it", dx=-10)
    for k in (a,) if a == b else (a, b):
        on_x = (k == a and by_x) or (k == b and not by_x)
        on_y = (k == a and not by_x) or (k == b and by_x)
        if on_x:
            sheet.text((ox + k * size / 10, oy + size), k, 12, "km", dy=11)
        if on_y:
            sheet.text((ox, oy + size - k * size / 10), k, 12, "km", dx=-9)
    return Drawing(
        _("Tap the part of the square where this tree answers {sign}.", sign=leaves[asked]),
        _("Each question cuts along an axis: on one side of the cut it is yes, on the other no."),
        sheet.svg(_("Decision trees")),
        facts={"a": a, "b": b, "by_x": by_x, "left_splits": left_splits, "leaves": leaves, "asked": asked,
               "part": parts[asked]},
    )  # fmt: skip


@scene("principal-components", "Principal components", "learning chance algebra")
def principal_components(rng: random.Random) -> Drawing:
    turn = math.radians(rng.choice((25, 35, 50, 125, 140, 155)))
    points = [turned((1.42 * rng.gauss(0, 1), 0.42 * rng.gauss(0, 1)), turn) for _k in range(60)]
    points = [p for p in points if abs(p[0]) < 3.2 and abs(p[1]) < 2.1]
    n = len(points)
    mx, my = sum(x for x, _y in points) / n, sum(y for _x, y in points) / n
    points = [(x - mx, y - my) for x, y in points]
    sxx, syy = sum(x * x for x, _y in points) / n, sum(y * y for _x, y in points) / n
    sxy = sum(x * y for x, y in points) / n
    best = math.atan2(2 * sxy, sxx - syy) / 2
    plane = Plane((-3.4, 3.4), (-2.3, 2.3))
    for p in points:
        if plane.inside(p):
            plane.dot(p, "fl ka soft", 3.4)
    for k in range(4):
        angle = best + k * math.pi / 4
        tip = polar(1.75, angle)
        if tip[1] < 0:
            tip = (-tip[0], -tip[1])
        with plane.spot(k == 0, _("An arrow")):
            plane.touch(tip, 20)
            plane.arrow((0, 0), tip, "kb", head=12)
            plane.ring(tip, 13)
    return Drawing(
        _("Tap the first principal component of these points."),
        _("The direction in which the points spread the most; the second is at a right angle to it."),
        plane.svg(_("Principal components")),
        facts={"points": points, "best": best},
    )


@scene("confusion-matrix", "The confusion matrix", "learning chance ethics")
def confusion_matrix(rng: random.Random) -> Drawing:
    while True:
        tp, tn = 10 * rng.randint(3, 8), 10 * rng.randint(4, 9)
        fn, fp = 5 * rng.randint(1, 5), 5 * rng.randint(1, 6)
        cells = {"tp": tp, "fn": fn, "fp": fp, "tn": tn}
        shares = {
            "recall": (tp, tp + fn),
            "precision": (tp, tp + fp),
            "accuracy": (tp + tn, tp + tn + fp + fn),
            "specificity": (tn, tn + fp),
        }
        # No two of the same worth: 80 / 110 and 120 / 165 would both be right.
        if len(set(cells.values())) == 4 and len({round(p / q, 6) for p, q in shares.values()}) == 4:
            break
    asks = {
        "fp": (_("Tap the false positives."), _("The model said yes, and the truth was no: a false alarm.")),
        "fn": (_("Tap the false negatives."), _("The model said no, and the truth was yes: a miss.")),
        "tp": (_("Tap the true positives."), _("The model said yes, and it was right.")),
    }
    tapped = rng.random() < 0.5
    asked = rng.choice(list(asks))
    sheet = Sheet(320, 186)
    left, top, w, h = 120.0, 52.0, 92.0, 62.0
    sheet.text((left + w, 12), _("The model says"), 14)
    sheet.text((left + w / 2, 36), _("yes"), 14, "km")
    sheet.text((left + 1.5 * w, 36), _("no"), 14, "km")
    sheet.text((8, top - 16), _("The truth"), 14, "", "start")
    sheet.text((left - 14, top + h / 2), _("yes"), 14, "km", "end")
    sheet.text((left - 14, top + 1.5 * h), _("no"), 14, "km", "end")
    for k, (name, value) in enumerate(cells.items()):
        x, y = left + (k % 2) * w, top + (k // 2) * h

        def cell(x: float = x, y: float = y, value: int = value) -> None:
            sheet.box(x + 2, y + 2, w - 4, h - 4, "node", 8)
            sheet.text((x + w / 2, y + h / 2), value, 19, "in")

        if tapped:
            with sheet.spot(name == asked, str(value)):
                cell()
        else:
            cell()
    if tapped:
        return Drawing(
            *asks[asked], sheet.svg(_("The confusion matrix")), facts={"cells": cells, "asked": asked}
        )
    recall = rng.random() < 0.5
    ratios = {k: f"{p} / {q}" for k, (p, q) in shares.items()}
    kind = "recall" if recall else "precision"
    return choose(
        rng,
        _("What is the recall?") if recall else _("What is the precision?"),
        sheet.svg(_("The confusion matrix")),
        ratios[kind],
        [ratios[k] for k in ratios if k != kind],
        _("Of the {n} that are really yes, it found {found}.", n=tp + fn, found=tp)
        if recall
        else _("Of the {n} it called yes, {right} really are.", n=tp + fp, right=tp),
        cells=cells,
        kind=kind,
    )


@scene("roc-curve", "ROC curves", "learning chance")
def roc_curve(rng: random.Random) -> Drawing:
    powers = {"best": 0.12, "fair": 0.42, "chance": 1.0}
    letters = dict(zip(powers, rng.sample("ABC", 3), strict=True))
    plane = Plane((-0.42, 1.38), (-0.12, 1.02))
    plane.path([(0, 0), (1, 0), (1, 1), (0, 1)], "ln km thin", close=True)
    for name, k in powers.items():
        points = [(t / 80, (t / 80) ** k) for t in range(81)]
        plane.path(points, "ln ka" if name != "chance" else "ln km dash")
        at = {"best": 0.085, "fair": 0.3, "chance": 0.6}[name]
        plane.dot((at, at**k), "node", 11)
        plane.text((at, at**k), letters[name], 14, "in")
    plane.text((0.5, 0), _("false alarms"), 13, "km", dy=13)
    plane.text((0, 1), _("found"), 13, "km", "end", dx=-7, dy=6)
    best = rng.random() < 0.6
    made = choose(
        rng,
        _("Three classifiers. Which one is the best?") if best else _("Three classifiers. Which one is no better than a coin?"),
        plane.svg(_("ROC curves")),
        letters["best" if best else "chance"],
        [letters[k] for k in powers if k != ("best" if best else "chance")],
        _("The nearer to the top left corner the better: much found, few false alarms.")
        if best
        else _("On the diagonal it finds as many as it raises false alarms: that is guessing."),
        powers=powers,
        letters=letters,
        best=best,
    )  # fmt: skip

    return Drawing(
        made.ask, made.why, made.svg, tuple(sorted(made.options, key=lambda o: o.text)), made.facts
    )


@scene("attention-mask", "Attention masks", "learning")
def attention_mask(rng: random.Random) -> Drawing:
    n = 6
    rules: dict[str, Callable[[int, int], bool]] = {
        "causal": lambda i, j: j <= i,
        "all": lambda i, j: True,
        "reversed": lambda i, j: j >= i,
        "window": lambda i, j: abs(i - j) <= 1,
    }

    def picture(kind: str) -> str:
        sheet = Sheet(150, 122)
        cell = 17.0
        for i in range(n):
            for j in range(n):
                x, y = 24 + j * cell, 10 + i * cell
                if rules[kind](i, j):
                    sheet.box(x, y, cell, cell, "zone ka")
                sheet.box(x, y, cell, cell, "grid open")
        return sheet.svg()

    causal = rng.random() < 0.7
    asked = "causal" if causal else "all"
    return among(
        rng,
        _("Each row is a word, and colours the words it sees. Which is the mask of a model that writes, like GPT?")
        if causal
        else _("Each row is a word, and colours the words it sees. Which is the mask of a model that reads, like BERT?"),
        picture(asked),
        [picture(k) for k in rules if k != asked],
        _("Each word sees itself and those before it: it must not look at the words it is about to write.")
        if causal
        else _("Each word sees every other, before and after it: the sentence is all there."),
        asked=asked,
        seen={k: [[rules[k](i, j) for j in range(n)] for i in range(n)] for k in rules},
    )  # fmt: skip


@scene("architectures", "Kinds of networks", "learning")
def architectures(rng: random.Random) -> Drawing:
    def picture(kind: str) -> str:
        sheet = Sheet(150, 118)
        if kind == "residual":
            for y in (40, 78):
                sheet.box(52, y - 12, 46, 24, "wash ka", 5)
                sheet.box(52, y - 12, 46, 24, "ln ka", 5)
            sheet.arrow((75, 6), (75, 27), "kt", head=8)
            sheet.arrow((75, 52), (75, 65), "kt", head=8)
            sheet.arrow((75, 90), (75, 114), "kt", head=8)
            sheet.shape("M75 14 C128 14 128 100 84 101", "ln kb")
            sheet.dot((75, 101), "node", 7)
            sheet.text((75, 101), "+", 13, "in")
        elif kind == "recurrent":
            sheet.dot((75, 62), "wash ka", 20)
            sheet.dot((75, 62), "ln ka", 20)
            sheet.arrow((75, 114), (75, 84), "kt", head=8)
            sheet.arrow((75, 40), (75, 6), "kt", head=8)
            sheet.loop((75, 62), 0, 20, "kb")
        elif kind == "autoencoder":
            for x, n in ((21, 5), (48, 3), (75, 2), (102, 3), (129, 5)):
                high = 17.0 * n
                sheet.box(x - 7, 59 - high / 2, 14, high, "wash ka", 4)
                sheet.box(x - 7, 59 - high / 2, 14, high, "ln ka", 4)
            for x in (28, 55, 82, 109):
                sheet.arrow((x + 1, 59), (x + 12.5, 59), "kt", head=6)
        else:  # dropout
            columns = [(28.0, 3), (75.0, 4), (122.0, 3)]
            off = {(1, 1), (1, 3), (0, 2)}
            at = {
                (i, k): (x, 59 + (k - (n - 1) / 2) * 27) for i, (x, n) in enumerate(columns) for k in range(n)
            }
            for (i, a), p in at.items():
                for (j, b), q in at.items():
                    if j == i + 1 and (i, a) not in off and (j, b) not in off:
                        sheet.line(p, q, "ln km thin")
            for key, p in at.items():
                sheet.dot(p, "node dash" if key in off else "node ka-edge", 8)
                if key in off:
                    a_, b_ = p
                    sheet.shape(
                        f"M{a_ - 5} {b_ - 5} L{a_ + 5} {b_ + 5} M{a_ - 5} {b_ + 5} L{a_ + 5} {b_ - 5}",
                        "ln kb",
                    )
        return sheet.svg()

    asks = {
        "residual": (_("Which is a residual block?"), _("The input skips the layers and is added at the end: the gradient has a short way back.")),
        "recurrent": (_("Which is a recurrent network?"), _("What it worked out at one step comes back in at the next: that is its memory.")),
        "autoencoder": (_("Which is an autoencoder?"), _("It squeezes its input through a narrow middle and builds it up again: the middle is its code.")),
        "dropout": (_("Which drawing shows dropout?"), _("At each training step some neurons are switched off by chance, so none can be relied on alone.")),
    }  # fmt: skip
    asked = rng.choice(list(asks))
    return among(
        rng,
        asks[asked][0],
        picture(asked),
        [picture(k) for k in asks if k != asked],
        asks[asked][1],
        asked=asked,
    )


@scene("embeddings", "Word vectors", "learning")
def embeddings(rng: random.Random) -> Drawing:
    stories = [
        (_("man"), _("king"), _("woman"), _("queen")),
        (_("France"), _("Paris"), _("Italy"), _("Rome")),
        (_("walk"), _("walked"), _("swim"), _("swam")),
    ]
    a, b, c, _d = rng.choice(stories)
    while True:
        p = (rng.uniform(-2.6, -1.6), rng.uniform(-1.5, -0.7))
        step = polar(rng.uniform(1.7, 2.2), math.radians(rng.uniform(25, 60)))
        across = polar(rng.uniform(1.8, 2.3), math.radians(rng.uniform(-20, 5)))
        q, r = (p[0] + step[0], p[1] + step[1]), (p[0] + across[0], p[1] + across[1])
        right = (r[0] + step[0], r[1] + step[1])
        wrong = [(r[0] - step[0] * 0.55, r[1] - step[1] * 0.55), ((q[0] + r[0]) / 2, (q[1] + r[1]) / 2),
                 (right[0] + across[0] * 0.55, right[1] + across[1] * 0.55 - 0.9)]  # fmt: skip
        every = [p, q, r, right, *wrong]
        if (
            all(abs(x) < 3.05 and abs(y) < 1.75 for x, y in every)
            and min(math.dist(u, v) for i, u in enumerate(every) for v in every[:i]) > 0.95
        ):
            break
    plane = Plane((-3.5, 3.5), (-2.15, 2.15))
    for at, name in ((p, a), (q, b), (r, c)):
        plane.dot(at, "fl ka", 5)
        plane.text(at, name, 14, dy=-14 if at == q else 16)  # clear of the arrow, which goes up
    plane.arrow(p, q, "ka", gap=8)
    for at in (right, *wrong):
        with plane.spot(at == right, _("A point")):
            plane.touch(at, 20)
            plane.dot(at, "fl kb", 5)
            plane.ring(at)
    with plane.after():
        plane.arrow(r, right, "kb", gap=8)
    return Drawing(
        _("Words as points. Tap where “{b} − {a} + {c}” lands.", a=a, b=b, c=c),
        _(
            "The step from {a} to {b}, taken again from {c}: the fourth corner of a parallelogram.",
            a=a,
            b=b,
            c=c,
        ),
        plane.svg(_("Word vectors")),
        facts={"p": p, "q": q, "r": r, "right_one": right, "wrong_ones": wrong},
    )


@scene("penalties", "Ridge and lasso", "learning chance optimisation")
def penalties(rng: random.Random) -> Drawing:
    lasso = rng.random() < 0.5
    size = 1.05
    centre = (rng.uniform(0.5, 0.75), rng.choice((1, 1)) * 2.35) if lasso else (1.5, 2.1)
    a, b = 1.25, 0.72
    turn = math.radians(rng.uniform(-18, 18)) if lasso else math.radians(rng.uniform(20, 50))
    if lasso:
        edge = [(size, 0.0), (0.0, size), (-size, 0.0), (0.0, -size), (size, 0.0)]
        ring = [
            (p[0] + (q[0] - p[0]) * t / 60, p[1] + (q[1] - p[1]) * t / 60)
            for p, q in pairwise(edge)
            for t in range(60)
        ]
    else:
        ring = [polar(size, k * math.tau / 360) for k in range(360)]

    def level(p: Point) -> float:
        x, y = turned((p[0] - centre[0], p[1] - centre[1]), -turn)
        return math.hypot(x / a, y / b)

    touch = min(ring, key=level)
    plane = Plane((-2.7, 3.5), (-1.45, 3.05))
    plane.axes()
    plane.text((3.5, 0), "w₁", 14, "it", dx=-10, dy=13)
    plane.text((0, 3.05), "w₂", 14, "it", dx=-14, dy=8)
    plane.path(ring, "wash kb", close=True)
    plane.path(ring, "ln kb", close=True)
    for k in (0.33, 0.66, 1.0):
        r = level(touch) * k
        points = [
            turned((r * a * math.cos(t * math.tau / 90), r * b * math.sin(t * math.tau / 90)), turn)
            for t in range(91)
        ]
        plane.trace([(centre[0] + x, centre[1] + y) for x, y in points], "ln ka")
    plane.dot(centre, "fl ka", 4)
    plane.dot(touch, "fl kt", 5)
    names = {
        "lasso": _("Lasso: $|w_1| + |w_2|$ is kept small"),
        "ridge": _("Ridge: $w_1^2 + w_2^2$ is kept small"),
        "largest": _("The larger of $|w_1|$ and $|w_2|$ is kept small"),
        "none": _("No penalty"),
    }
    kind = "lasso" if lasso else "ridge"
    return choose(
        rng,
        _("Blue: levels of the loss. Orange: where the weights may be. Which penalty is it?"),
        plane.svg(_("Ridge and lasso")),
        names[kind],
        [names[k] for k in names if k != kind],
        _(
            "The loss touches the square at a corner, on an axis: one weight is exactly 0, which is why lasso picks."
        )
        if lasso
        else _("The loss touches the circle anywhere: the weights get small, and hardly ever exactly 0."),
        kind=kind,
        touch=touch,
    )


@scene("grid-world", "The next step of an agent", "learning")
def grid_world(rng: random.Random) -> Drawing:
    rows, columns = 4, 5
    while True:
        goal = (rng.randrange(rows), rng.choice((0, columns - 1)))
        walls = set(rng.sample([(r, c) for r in range(rows) for c in range(columns) if (r, c) != goal], 3))
        steps = {goal: 0}
        line = [goal]
        for here in line:
            for dr, dc in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                there = (here[0] + dr, here[1] + dc)
                if (
                    0 <= there[0] < rows
                    and 0 <= there[1] < columns
                    and there not in walls
                    and there not in steps
                ):
                    steps[there] = steps[here] + 1
                    line.append(there)
        value = {p: round(0.8**d, 2) for p, d in steps.items()}
        starts = []
        for p, d in steps.items():
            around = [q for q in value if abs(q[0] - p[0]) + abs(q[1] - p[1]) == 1]
            better = [q for q in around if steps[q] == d - 1]
            corner = [q for q in value if abs(q[0] - p[0]) == 1 == abs(q[1] - p[1]) and steps[q] < d - 1]
            if d >= 3 and len(around) >= 2 and len(better) == 1 and corner:
                starts.append((p, better[0]))
        if len(value) == rows * columns - 3 and starts:
            break
    agent, right = rng.choice(starts)
    sheet = Sheet(320, 200)
    w, h, left, top = 58.0, 45.0, 15.0, 10.0
    for r in range(rows):
        for c in range(columns):
            x, y = left + c * w, top + r * h
            middle = (x + w / 2, y + h / 2)
            if (r, c) in walls:
                sheet.box(x + 2, y + 2, w - 4, h - 4, "fl km wall", 6)
            elif (r, c) == agent:
                sheet.box(x + 2, y + 2, w - 4, h - 4, "node ka-edge", 6)
                sheet.dot(middle, "fl ka", 9)
            else:
                with sheet.spot((r, c) == right, said(value[r, c])):
                    sheet.box(x + 2, y + 2, w - 4, h - 4, "node", 6)
                    sheet.text(middle, "★" if (r, c) == goal else said(value[r, c]), 14, "in")
    return Drawing(
        _("The blue dot takes one step, greedily. Each number says how good a place is. Tap where it goes."),
        _("Greedy is one step of looking: the best of the places next to it, not the best it can see."),
        sheet.svg(_("The next step of an agent")),
        facts={"value": value, "agent": agent, "right_one": right},
    )  # fmt: skip


@scene("fairness", "Fair to both groups?", "ethics learning")
def fairness(rng: random.Random) -> Drawing:
    # In each group: (qualified and chosen, qualified and not, not qualified and chosen, not and not).
    cases = {
        "parity": ((4, 2, 1, 3), (2, 2, 3, 3)),
        "opportunity": ((4, 2, 1, 3), (2, 1, 0, 7)),
        "precision": ((3, 3, 1, 3), (6, 0, 2, 2)),
    }
    kind = rng.choice(list(cases))
    groups = list(cases[kind])
    if rng.random() < 0.5:
        groups.reverse()
    sheet = Sheet(320, 176)
    for g, (yes, missed, wrong, no) in enumerate(groups):
        x0 = 8.0 + 156 * g
        sheet.text((x0 + 74, 12), "AB"[g], 16)
        people = (
            [(True, True)] * yes + [(False, True)] * wrong + [(True, False)] * missed + [(False, False)] * no
        )
        chosen = yes + wrong
        for k, (good, picked) in enumerate(people):
            row, column = divmod(k if picked else k - chosen, 5)
            y = (46.0 if picked else 122.0) + row * 26
            at = (x0 + 16 + 29 * column, y)
            sheet.dot(at, "fl ka" if good else "node", 9)
        sheet.box(x0, 28, 148, 62, "ln kb dash", 8)
    names = {
        "parity": _("The share chosen (demographic parity)"),
        "opportunity": _("The share of the qualified who are chosen (equal opportunity)"),
        "precision": _("The share of the chosen who are qualified (predictive parity)"),
        "none": _("None of these"),
    }
    whys = {
        "parity": _("Half of each group is chosen, though not the same share of the qualified: the measures disagree."),
        "opportunity": _("Two thirds of the qualified are chosen in both groups, though more of one group is chosen."),
        "precision": _("Three in four of the chosen are qualified in both groups, though more of one group is chosen."),
    }  # fmt: skip
    return choose(
        rng,
        _("Two groups of ten. Full: qualified. In the dashed box: chosen. What is the same for both?"),
        sheet.svg(_("Fair to both groups?")),
        names[kind],
        [names[k] for k in names if k != kind],
        whys[kind],
        kind=kind,
        groups=groups,
    )  # fmt: skip
