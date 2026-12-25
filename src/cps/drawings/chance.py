"""Drawings of probability and statistics (DECISIONS.md D345)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import partial

from ..i18n import _
from .registry import scene
from .sheet import Drawing, Plane, Point, Sheet, among, choose, said, small

Function = Callable[[float], float]


def bell(x: float, mean: float = 0, sd: float = 1) -> float:
    return math.exp(-(((x - mean) / sd) ** 2) / 2) / (sd * math.sqrt(math.tau))


def below(x: float, mean: float = 0, sd: float = 1) -> float:
    return (1 + math.erf((x - mean) / (sd * math.sqrt(2)))) / 2


def bars(plane: Plane, heights: dict[int, float], cls: str = "ka", wide: float = 0.72) -> None:
    for k, high in heights.items():
        corners = [(k - wide / 2, 0), (k - wide / 2, high), (k + wide / 2, high), (k + wide / 2, 0)]
        plane.path(corners, f"wash {cls}", close=True)
        plane.path(corners, f"ln {cls} thin", close=True)


def drawn_spread(rng: random.Random, n: int, r: float) -> list[Point]:
    """`n` points whose correlation is `r`, exactly."""
    xs = [rng.gauss(0, 1) for _k in range(n)]
    ys = [rng.gauss(0, 1) for _k in range(n)]

    def centred(v: list[float]) -> list[float]:
        mean = sum(v) / n
        size = math.sqrt(sum((x - mean) ** 2 for x in v) / n)
        return [(x - mean) / size for x in v]

    xs = centred(xs)
    along = sum(x * y for x, y in zip(xs, ys, strict=True)) / n
    ys = centred([y - along * x for x, y in zip(xs, ys, strict=True)])
    return [(x, r * x + math.sqrt(1 - r * r) * y) for x, y in zip(xs, ys, strict=True)]


@scene("distributions", "Distributions", "chance maths")
def distributions(rng: random.Random) -> Drawing:
    names = {
        "normal": _("Normal (Gaussian)"),
        "uniform": _("Uniform"),
        "exponential": _("Exponential"),
        "binomial": _("Binomial"),
        "geometric": _("Geometric"),
    }
    whys = {
        "normal": _("Normal: a bell, even on both sides, two thirds of it within one standard deviation."),
        "uniform": _("Uniform: between its two ends every value is as likely as any other."),
        "exponential": _("Exponential: highest at 0, then falling by the same share at each step, as waiting times do."),
        "binomial": _("Binomial: a bar for each number of successes, from 0 to n, in n tries."),
        "geometric": _("Geometric: the try of the first success. Each bar is the same share of the one before."),
    }  # fmt: skip
    kind = rng.choice(list(names))
    plane = Plane((-0.9, 10.9), (-0.06, 1.08), h=160)
    plane.line((-0.9, 0), (10.9, 0), "ln km thin")
    if kind in ("binomial", "geometric"):
        if kind == "binomial":
            p = rng.choice((0.4, 0.5, 0.6))
            heights = {k: math.comb(10, k) * p**k * (1 - p) ** (10 - k) for k in range(11)}
        else:
            p = rng.choice((0.3, 0.4))
            heights = {k: p * (1 - p) ** (k - 1) for k in range(1, 11)}
        top = max(heights.values())
        bars(plane, {k: v / top for k, v in heights.items()})
        for k in range(0, 11, 2):
            plane.text((k, 0), k, 12, "km", dy=9)
        plane.h += 12
    else:
        mean, sd = rng.uniform(4.2, 5.8), rng.uniform(1.2, 1.7)
        low, high = rng.uniform(1.4, 2.6), rng.uniform(7.2, 8.6)
        rate = rng.uniform(0.38, 0.55)
        if kind == "normal":
            f: Function = lambda x: bell(x, mean, sd) / bell(mean, mean, sd)  # noqa: E731
            plane.under(f, -0.9, 10.9)
            plane.graph(f, n=160)
        elif kind == "uniform":
            corners = [(low, 0), (low, 0.7), (high, 0.7), (high, 0)]
            plane.path(corners, "wash ka", close=True)
            plane.path([(-0.9, 0), *corners, (10.9, 0)], "ln ka")
        else:
            plane.under(lambda x: math.exp(-rate * x), 0, 10.9)
            plane.path([(-0.9, 0), (0, 0), (0, 1)], "ln ka")
            plane.graph(lambda x: math.exp(-rate * x), a=0)
    others = rng.sample([k for k in names if k != kind], 3)
    return choose(
        rng,
        _("Which distribution is this?"),
        plane.svg(_("Distributions")),
        names[kind],
        [names[k] for k in others],
        whys[kind],
        kind=kind,
    )


@scene("normal-areas", "Under the normal curve", "chance maths")
def normal_areas(rng: random.Random) -> Drawing:
    zones = {
        "68 %": (-1, 1),
        "95 %": (-2, 2),
        "99.7 %": (-3, 3),
        "50 %": rng.choice(((-4, 0), (0, 4))),
        "16 %": rng.choice(((-4, -1), (1, 4))),
        "2.5 %": rng.choice(((-4, -2), (2, 4))),
        "34 %": rng.choice(((-1, 0), (0, 1))),
        "84 %": rng.choice(((-4, 1), (-1, 4))),
    }
    right, *others = rng.sample(list(zones), 4)
    a, b = zones[right]
    plane = Plane((-4, 4), (-0.045, 0.43), h=170)
    plane.under(bell, a, b, "zone ka")
    plane.line((-4, 0), (4, 0), "ln km thin")
    plane.graph(bell, "ln ka", n=140)
    for k in range(-3, 4):
        plane.line((k, 0), (k, bell(k)), "ln km thin dash" if k not in (a, b) else "ln ka thin")
        name = "μ" if k == 0 else f"μ {'+' if k > 0 else '−'} {'' if abs(k) == 1 else abs(k)}σ"
        if k % 2 == 0 or k == 0:
            plane.text((k, 0), name, 12, "km", dy=10)
    return choose(
        rng,
        _("The normal curve, a line at each standard deviation. About how much is coloured?"),
        plane.svg(_("Under the normal curve")),
        _percent(right),
        [_percent(x) for x in others],
        _("Within one standard deviation 68 %, within two 95 %, within three 99.7 %; the rest is shared by the two tails."),
        zone=(a, b),
        share=float(right.split()[0]) / 100,
    )  # fmt: skip


def _percent(text: str) -> str:
    return f"{said(float(text.split()[0]), 1)} %"


@scene("box-plot", "Box plots", "chance maths")
def box_plot(rng: random.Random) -> Drawing:
    order = ["low", "q1", "median", "q3", "high", "far"]
    # The far one past a box and a half, as the rule for an outlier says, the whiskers inside it.
    q1 = 22 + rng.uniform(39, 45)
    median = q1 + rng.uniform(38, 41)
    q3 = median + rng.uniform(38, 41)
    xs = [22.0, q1, median, q3, q3 + rng.uniform(44, 66), q3 + 1.5 * (q3 - q1) + rng.uniform(6, 16)]
    if rng.random() < 0.5:
        xs = [320 - x for x in xs]
    at = dict(zip(order, xs, strict=True))
    sheet = Sheet(320, 130)
    y, half = 56.0, 26.0
    left, right = sorted((at["q1"], at["q3"]))
    sheet.line((at["low"], y), (at["q1"], y), "ln ka")
    sheet.line((at["q3"], y), (at["high"], y), "ln ka")
    sheet.box(left, y - half, right - left, 2 * half, "wash ka")
    sheet.box(left, y - half, right - left, 2 * half, "ln ka")
    sheet.line((10, 112), (310, 112), "ln km thin")
    for k in range(7):
        sheet.line((22 + 46 * k, 108), (22 + 46 * k, 116), "ln km thin")
    sides = {"q1": "q1", "q3": "q3"} if at["q1"] < at["q3"] else {"q1": "q3", "q3": "q1"}
    asks = {
        "median": (_("Tap the median."), _("The line inside the box: half of the values are below it, half above.")),
        "q1": (_("Tap the first quartile."), _("The left edge of the box: a quarter of the values are below it.")),
        "q3": (_("Tap the third quartile."), _("The right edge of the box: three quarters of the values are below it.")),
        "far": (_("Tap the outlier."), _("A value by itself, more than one and a half boxes away from the box.")),
    }  # fmt: skip
    asked = rng.choice(list(asks))
    target = sides.get(asked, asked)
    for name in order:
        x = at[name]
        with sheet.spot(name == target, _("A place on the drawing")):
            sheet.box(x - 19, y - 38, 38, 76, "touch")
            if name == "far":
                sheet.dot((x, y), "fl kb", 5)
            else:
                high = half if name in ("q1", "median", "q3") else 13
                sheet.line((x, y - high), (x, y + high), f"ln {'kb thick' if name == 'median' else 'ka'}")
            sheet.ring((x, y), 11)
    return Drawing(
        *asks[asked], sheet.svg(_("Box plots")), facts={"at": at, "asked": asked, "target": target}
    )


@scene("correlation", "Correlation", "chance maths")
def correlation(rng: random.Random) -> Drawing:
    bent = rng.random() < 0.2
    target = 0.0 if bent else rng.choice((-0.95, -0.6, 0.0, 0.6, 0.95))
    if bent:
        xs = [-1.9 + 3.8 * k / 37 for k in range(38)]
        points = [(x, 0.8 * x * x - 1.2 + rng.gauss(0, 0.16)) for x in xs]
        mean = sum(y for _x, y in points) / len(points)
        tilt = sum(x * (y - mean) for x, y in points) / sum(x * x for x in xs)
        points = [(x, y - tilt * x) for x, y in points]
    else:
        points = drawn_spread(rng, 42, target)
    plane = Plane((-3.1, 3.1), (-3.1, 3.1), h=200)
    plane.line((-3.1, -3.1), (3.1, -3.1), "ln km thin")
    plane.line((-3.1, -3.1), (-3.1, 3.1), "ln km thin")
    for x, y in points:
        plane.dot((max(-3, min(3, x)), max(-3, min(3, y))), "fl ka", 3.6)
    every = (-0.95, -0.6, 0.0, 0.6, 0.95)
    wrong = rng.sample([r for r in every if r != target], 3)
    return choose(
        rng,
        _("What is the correlation of these points, about?"),
        plane.svg(_("Correlation")),
        said(target),
        [said(r) for r in wrong],
        _("They follow a curve, and still the correlation is 0: it sees straight lines only.")
        if bent
        else _("The sign says which way they lean, the size how close to a straight line they are."),
        points=points,
        target=target,
    )


@scene("test-errors", "The errors of a test", "chance")
def test_errors(rng: random.Random) -> Drawing:
    h0, h1 = -1.45, 1.45
    cut = rng.uniform(-0.25, 0.3)
    plane = Plane((-4.4, 4.4), (-0.055, 0.485), h=196)
    asks = {
        "alpha": (
            _("Tap the chance of a false alarm: H₀ is true, and the test rejects it."),
            _("Under the curve of H₀, past the line: the type I error, the level α of the test."),
        ),
        "beta": (
            _("Tap the chance of a miss: H₁ is true, and the test does not see it."),
            _("Under the curve of H₁, before the line: the type II error, β."),
        ),
        "power": (
            _("Tap the power of the test: H₁ is true, and the test sees it."),
            _("Under the curve of H₁, past the line: 1 − β."),
        ),
    }
    asked = rng.choice(list(asks))

    def zone(name: str, mean: float, a: float, b: float, cls: str) -> None:
        with plane.spot(name == asked, _("An area")):
            plane.under(lambda x: bell(x, mean), a, b, cls)
            if name in ("alpha", "beta"):  # thin: room for a finger on its side of the line
                plane.touch((cut + (0.53 if name == "alpha" else -0.53), 0.052), 18)

    zone("confidence", h0, -4.4, cut, "wash ka touchable")
    zone("power", h1, cut, 4.4, "wash kb touchable")
    zone("alpha", h0, cut, 4.4, "zone ka")
    zone("beta", h1, -4.4, cut, "zone kb")
    plane.line((-4.4, 0), (4.4, 0), "ln km thin")
    plane.graph(lambda x: bell(x, h0), "ln ka", n=140)
    plane.graph(lambda x: bell(x, h1), "ln kb", n=140)
    plane.line((cut, 0), (cut, 0.45), "ln kt dash")
    plane.text((h0, 0.4), "H₀", 15, dy=-13)
    plane.text((h1, 0.4), "H₁", 15, dy=-13)
    plane.text((cut, 0), _("reject H₀ →"), 12, "km", "start", dx=2, dy=11)
    return Drawing(*asks[asked], plane.svg(_("The errors of a test")), facts={"cut": cut, "asked": asked})


@scene("confidence-intervals", "Confidence intervals", "chance")
def confidence_intervals(rng: random.Random) -> Drawing:
    n, half = 7, 62.0
    miss = rng.randrange(n)
    sheet = Sheet(320, 30 * n + 34)
    centres = [160 + rng.uniform(-46, 46) for _k in range(n)]
    centres[miss] = 160 + rng.choice((-1, 1)) * rng.uniform(half + 13, half + 26)
    sheet.line((160, 22), (160, sheet.h - 6), "ln kt dash")
    sheet.text((160, 11), "μ", 16, "it")
    for k, x in enumerate(centres):
        y = 36.0 + 30 * k
        with sheet.spot(k == miss, _("An interval")):
            sheet.box(x - half - 12, y - 14.5, 2 * half + 24, 29, "touch")
            sheet.box(x - half - 7, y - 11, 2 * half + 14, 22, "mark faint", 11)
            sheet.line((x - half, y), (x + half, y), "ln ka")
            for end in (x - half, x + half):
                sheet.line((end, y - 5), (end, y + 5), "ln ka")
            sheet.dot((x, y), "fl ka", 4)
    return Drawing(
        _("Seven samples, seven 95 % confidence intervals for μ. Tap the one that misses it."),
        _("95 % is how often such intervals catch μ, sample after sample. In real life nothing says which one missed."),
        sheet.svg(_("Confidence intervals")),
        facts={"centres": centres, "half": half, "miss": miss},
    )  # fmt: skip


@scene("probability-tree", "Conditional probability", "chance maths")
def probability_tree(rng: random.Random) -> Drawing:
    form = rng.choice(("total", "bayes", "leaf"))
    while True:
        a, b, c = rng.choice((0.2, 0.3, 0.4, 0.6, 0.7)), rng.choice((0.5, 0.6, 0.7, 0.8, 0.9)), rng.choice((0.1, 0.2, 0.3))  # fmt: skip
        total = a * b + (1 - a) * c
        right, wrong = {
            "total": (total, [a * b, (b + c) / 2, 1 - total, b]),
            "bayes": (a * b / total, [b, a * b, a, 1 - a * b / total]),
            "leaf": (a * b, [a * (1 - b), b, (a + b) / 2, (1 - a) * c]),
        }[form]
        shown = [said(x) for x in (right, *wrong)]
        if len({said(right), *shown[1:4]}) == 4 and all(0 < x < 1 for x in wrong[:3]):
            break
    sheet = Sheet(320, 212)
    root, up, down = (22.0, 106.0), (140.0, 54.0), (140.0, 158.0)
    leaves = [(262.0, 24.0), (262.0, 82.0), (262.0, 130.0), (262.0, 188.0)]
    for p, q, share, off in (
        (root, up, a, -12), (root, down, 1 - a, 13), (up, leaves[0], b, -11), (up, leaves[1], 1 - b, 13),
        (down, leaves[2], c, -11), (down, leaves[3], 1 - c, 13),
    ):  # fmt: skip
        start = p[0] + (17 if p is not root else 5)
        t = (start - p[0]) / (q[0] - p[0])
        sheet.line(
            (start, p[1] + (q[1] - p[1]) * t), (q[0] - 17, q[1] - (q[1] - p[1]) * 17 / (q[0] - p[0])), "ln km"
        )
        sheet.text(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), said(share), 14, dy=off)
    sheet.dot(root, "fl kt", 4)
    for p, name in ((up, "A"), (down, "Aᶜ"), *zip(leaves, ("B", "Bᶜ", "B", "Bᶜ"), strict=True)):
        sheet.node(p, name, 17, "ka-edge" if name == "A" else "kb-edge" if name == "B" else "", 15)
    asks = {
        "total": (
            "$P(B)$",
            _("Multiply along each path that ends in B, then add the paths: {sum}.",
              sum=f"{said(a)} × {said(b)} + {said(1 - a)} × {said(c)}"),
        ),
        "bayes": (
            "$P(A | B)$",
            _("The path through A, as a share of all the paths that end in B: {share} (Bayes).",
              share=f"{said(a * b)} / {said(total)}"),
        ),
        "leaf": (
            r"$P(A \cap B)$",
            _("Along a path the probabilities multiply: {product}.", product=f"{said(a)} × {said(b)}"),
        ),
    }  # fmt: skip
    return choose(
        rng,
        _("Aᶜ is “not A”. What is {what}?", what=asks[form][0]),
        sheet.svg(_("Conditional probability")),
        shown[0],
        shown[1:],
        asks[form][1],
        a=a,
        b=b,
        c=c,
        form=form,
        right_one=right,
    )


@scene("distribution-function", "Density and distribution function", "chance")
def distribution_function(rng: random.Random) -> Drawing:
    twin, near = 1.55, 0.5
    every: dict[str, tuple[Function, Function]] = {
        "uniform": (
            lambda x: 0.25 if -2 <= x <= 2 else 0.0,
            lambda x: min(max((x + 2) / 4, 0), 1),
        ),
        "bell": (lambda x: bell(x, 0, 0.8), lambda x: below(x, 0, 0.8)),
        "falling": (
            lambda x: 0.8 * math.exp(-0.8 * (x + 2)) if x >= -2 else 0.0,
            lambda x: 1 - math.exp(-0.8 * (x + 2)) if x >= -2 else 0.0,
        ),
        "two bells": (
            lambda x: (bell(x, -twin, near) + bell(x, twin, near)) / 2,
            lambda x: (below(x, -twin, near) + below(x, twin, near)) / 2,
        ),
    }
    kind = rng.choice(list(every))
    density = every[kind][0]
    top = max(density(-3 + k / 50) for k in range(301)) * 1.15
    plane = Plane((-3, 3), (-0.04 * top, top), h=128)
    plane.under(density, -3, 3)
    plane.line((-3, 0), (3, 0), "ln km thin")
    plane.graph(density, "ln ka", n=300)

    def picture(name: str) -> str:
        view = small((-3, 3), (-0.08, 1.12), h=96)
        view.line((-3, 0), (3, 0), "ln km thin")
        view.line((-3, 1), (3, 1), "ln km thin dash")
        view.graph(every[name][1], "ln kb", n=160)
        return view.svg()

    return among(
        rng,
        _("A density. Which is its distribution function, $P(X \\leq x)$?"),
        picture(kind),
        [picture(k) for k in every if k != kind],
        _("It adds up the area from the left: steep where the density is high, flat where it is zero."),
        plane.svg(_("Density and distribution function")),
        kind=kind,
        densities={k: v[0] for k, v in every.items()},
        functions={k: v[1] for k, v in every.items()},
    )


def dice_mean(n: int) -> dict[int, float]:
    """The chance of each total of `n` dice, worked out die by die."""
    chances = {0: 1.0}
    for _k in range(n):
        after: dict[int, float] = {}
        for total, p in chances.items():
            for face in range(1, 7):
                after[total + face] = after.get(total + face, 0) + p / 6
        chances = after
    return chances


@scene("central-limit", "The central limit theorem", "chance")
def central_limit(rng: random.Random) -> Drawing:
    sizes = (1, 2, 5, 30)
    n = rng.choice(sizes)
    chances = dice_mean(n)
    top = max(chances.values())
    plane = Plane((0.7, 6.3), (-0.02, 1.05), h=165)
    wide = 1 / n
    if n <= 5:
        for total, p in chances.items():
            x = total / n
            corners = [(x - wide / 2, 0), (x - wide / 2, p / top), (x + wide / 2, p / top), (x + wide / 2, 0)]
            corners = [(max(0.7, min(6.3, a)), b) for a, b in corners]
            plane.path(corners, "wash ka", close=True)
            plane.path(corners, "ln ka thin", close=True)
    else:
        line = [(t / n, p / top) for t, p in sorted(chances.items())]
        plane.path([(line[0][0], 0), *line, (line[-1][0], 0)], "wash ka", close=True)
        plane.path(line, "ln ka")
    plane.line((0.7, 0), (6.3, 0), "ln km thin")
    for k in range(1, 7):
        plane.text((k, 0), k, 13, "km", dy=11)
    plane.h += 14
    return choose(
        rng,
        _("Roll a die some times, take the average, and do it again and again. How many rolls each time?"),
        plane.svg(_("The central limit theorem")),
        str(n),
        [str(k) for k in sizes if k != n],
        _(
            "One roll is flat, two make a triangle, and the more there are the nearer to a bell, and the narrower."
        ),
        n=n,
        chances=chances,
    )


@scene("markov-chain", "Markov chains", "chance learning")
def markov_chain(rng: random.Random) -> Drawing:
    names = rng.sample("ABCD", 4)
    at = [(62.0, 62.0), (62.0, 172.0), (190.0, 172.0), (258.0, 62.0)]
    if rng.random() < 0.5:
        at = [(320 - x, y) for x, y in at]
    p, q, r = rng.choice((0.4, 0.5, 0.6)), rng.choice((0.3, 0.6, 0.7)), rng.choice((0.2, 0.3, 0.4))
    # 0 → 0, 1;  1 → 0, 2;  2 → 1, 3;  3 → 3: only the last keeps what comes in.
    arrows = [(0, 0, 1 - p), (0, 1, p), (1, 0, 1 - q), (1, 2, q), (2, 1, 1 - r), (2, 3, r), (3, 3, 1.0)]
    hidden = rng.choice(arrows[:-1]) if rng.random() < 0.5 else None
    sheet = Sheet(320, 226)
    side = 1 if at[0][0] < 160 else -1
    for i, j, share in arrows:
        words = "?" if hidden and hidden[:2] == (i, j) else said(share)
        if i == j:
            angle = {0: math.pi / 2 + side * 0.7, 3: math.pi / 2 - side * 0.2}[i]
            end = sheet.loop(at[i], angle, 17)
            sheet.text((end[0], end[1]), words, 14, dx=(-17 if i == 0 else 18) * side, dy=2)
        else:
            mid = sheet.bend(at[i], at[j], 12, gap=18)
            (a, b), (c, d) = at[i], at[j]
            long = math.hypot(c - a, d - b)
            sheet.text(mid, words, 14, dx=(d - b) / long * 13, dy=-(c - a) / long * 13)
    for i, name in enumerate(names):
        if hidden:
            sheet.node(at[i], name, 17, size=15)
        else:
            with sheet.spot(i == 3, name):
                sheet.touch(at[i], 24)
                sheet.node(at[i], name, 17, size=15)
    title = _("Markov chains")
    facts = {"arrows": [(names[i], names[j], s) for i, j, s in arrows], "ends": names[3]}
    if not hidden:
        return Drawing(
            _("Tap the state this chain never leaves once it is in it."),
            _("Its only arrow comes back to it, with probability 1: an absorbing state."),
            sheet.svg(title),
            facts=facts,
        )
    right = hidden[2]
    others = [x for x in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0) if abs(x - right) > 0.05]
    return choose(
        rng,
        _(
            "The arrows of a Markov chain, each with its probability. What goes in place of the question mark?"
        ),
        sheet.svg(title),
        said(right),
        [said(x) for x in rng.sample(others, 3)],
        _("What leaves a state adds up to 1, the arrow back to itself included."),
        hidden=(names[hidden[0]], names[hidden[1]], right),
        **facts,
    )


@scene("bias-variance", "Bias and variance", "chance learning")
def bias_variance(rng: random.Random) -> Drawing:
    every = [(b, v) for b in (False, True) for v in (False, True)]
    asked = rng.choice(every)
    asks = {
        (False, False): _(
            "The orange dot is the truth, the blue ones estimate it. Which has a low bias and a low variance?"
        ),
        (False, True): _(
            "The orange dot is the truth, the blue ones estimate it. Which has a low bias and a high variance?"
        ),
        (True, False): _(
            "The orange dot is the truth, the blue ones estimate it. Which has a high bias and a low variance?"
        ),
        (True, True): _(
            "The orange dot is the truth, the blue ones estimate it. Which has a high bias and a high variance?"
        ),
    }
    clouds: dict[tuple[bool, bool], list[Point]] = {}

    def picture(kind: tuple[bool, bool]) -> str:
        far, wide = kind
        sheet = Sheet(150, 124)
        centre = (75.0, 62.0)
        for r in (56, 38, 20):
            sheet.dot(centre, "ln km thin", r)
        sheet.dot(centre, "fl kb", 5)
        n = 9
        turn, away = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
        size = 19.5 if wide else 5.5
        shots = [
            (size * (0.55 + 0.45 * (k % 3)) * math.cos(turn + k * math.tau / n),
             size * (0.55 + 0.45 * (k % 3)) * math.sin(turn + k * math.tau / n))
            for k in range(n)
        ]  # fmt: skip
        mx, my = sum(x for x, _y in shots) / n, sum(y for _x, y in shots) / n
        off = (28 * math.cos(away), 28 * math.sin(away)) if far else (0.0, 0.0)
        clouds[kind] = [(x - mx + off[0], y - my + off[1]) for x, y in shots]
        for x, y in clouds[kind]:
            sheet.dot((75 + x, 62 + y), "fl ka", 3.4)
        return sheet.svg()

    pictures = {k: picture(k) for k in every}
    return among(
        rng,
        asks[asked],
        pictures[asked],
        [pictures[k] for k in every if k != asked],
        _("Bias is how far from the truth the middle of the estimates is; variance is how spread they are."),
        asked=asked,
        clouds=clouds,
    )


def least_squares(points: list[Point]) -> tuple[float, float]:
    """The slope and the height at 0 of the line nearest to the points, by the squares of the residuals."""
    n = len(points)
    mx, my = sum(x for x, _y in points) / n, sum(y for _x, y in points) / n
    slope = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _y in points)
    return slope, my - slope * mx


@scene("least-squares", "Least squares", "chance learning maths")
def least_squares_line(rng: random.Random) -> Drawing:
    while True:
        lean = rng.choice((-1, 1)) * rng.uniform(0.3, 0.5)
        xs = [0.8 + 1.08 * k + rng.uniform(-0.12, 0.12) for k in range(7)]
        points = [(x, 2.6 + lean * (x - 4) + rng.gauss(0, 0.34)) for x in xs]
        k = rng.randrange(1, 6)
        points[k] = (points[k][0], points[k][1] + rng.choice((-1, 1)) * rng.uniform(1.15, 1.5))
        slope, start = least_squares(points)
        away = [abs(y - slope * x - start) for x, y in points]
        ranked = sorted(away)
        near = min(math.dist(p, q) for i, p in enumerate(points) for q in points[:i])
        if ranked[-1] - ranked[-2] > 0.42 and all(0.45 < y < 4.75 for _x, y in points) and near > 0.8:
            break
    far = away.index(max(away))
    plane = Plane((0, 8.1), (0, 5.15), h=205)
    plane.line((0, 0), (8.1, 0), "ln km thin")
    plane.line((0, 0), (0, 5.15), "ln km thin")
    plane.graph(lambda x: slope * x + start, "ln ka")
    with plane.after():
        for x, y in points:
            plane.line((x, y), (x, slope * x + start), "ln kb")
    for i, p in enumerate(points):
        with plane.spot(i == far, _("A point")):
            plane.touch(p, 18)
            plane.dot(p, "fl kb", 5)
            plane.ring(p, 12)
    return Drawing(
        _("The least squares line. Tap the point with the largest residual."),
        _("A residual is measured straight up or down to the line: what the line does not explain."),
        plane.svg(_("Least squares")),
        facts={"points": points, "far": far},
    )


@scene("mean-median", "Mean, median, mode", "chance maths")
def mean_median(rng: random.Random) -> Drawing:
    sd = rng.uniform(0.62, 0.8)
    places = {"mode": math.exp(-sd * sd), "median": 1.0, "mean": math.exp(sd * sd / 2)}

    def f(x: float) -> float:
        return math.exp(-((math.log(x) / sd) ** 2) / 2) / (x * sd * math.sqrt(math.tau)) if x > 0 else 0.0

    left = rng.random() < 0.5  # the long tail to the left
    plane = Plane((0, 3.8), (0, 1.16), h=190)

    def at(x: float) -> float:
        return 3.8 - x if left else x

    top = f(places["mode"])
    curve = [(at(3.8 * k / 200), f(3.8 * k / 200) / top) for k in range(201)]
    plane.path([(at(0), 0), *curve, (at(3.8), 0)], "wash ka", close=True)
    plane.trace(curve, "ln ka")
    plane.line((0, 0), (3.8, 0), "ln km thin")
    letters = dict(zip(sorted(places, key=lambda k: at(places[k])), "ABC", strict=True))
    for name, x in places.items():
        plane.line((at(x), 0), (at(x), f(x) / top), "ln kb dash")
        plane.text(
            (at(x), 0), letters[name], 15, dy=-14 if name == "median" else -34 if name == "mode" else -50
        )
    asks = {
        "mean": (_("Which line is the mean?"), _("The long tail pulls the mean towards it, more than the median.")),
        "median": (_("Which line is the median?"), _("Half of the area is on each side of it, whatever the tail does.")),
        "mode": (_("Which line is the mode?"), _("The mode is where the curve is highest: the most common value.")),
    }  # fmt: skip
    asked = rng.choice(list(asks))
    drawn = plane.svg(_("Mean, median, mode"))
    made = choose(
        rng,
        asks[asked][0],
        drawn,
        letters[asked],
        [letters[k] for k in letters if k != asked],
        asks[asked][1],
        asked=asked,
        left=left,
        letters=letters,
        places=places,
        sd=sd,
    )
    return Drawing(
        made.ask, made.why, made.svg, tuple(sorted(made.options, key=lambda o: o.text)), made.facts
    )


@scene("posterior", "Prior and posterior", "chance learning")
def posterior(rng: random.Random) -> Drawing:
    m0, s0 = -1.6, rng.uniform(0.85, 1.15)
    m1, s1 = 1.6, rng.uniform(0.85, 1.15)
    if rng.random() < 0.5:
        m0, m1 = m1, m0
    w0, w1 = 1 / s0**2, 1 / s1**2
    m2, s2 = (w0 * m0 + w1 * m1) / (w0 + w1), math.sqrt(1 / (w0 + w1))
    curves = {"prior": (m0, s0), "data": (m1, s1), "posterior": (m2, s2)}
    plane = Plane((-4.6, 4.6), (-0.03, 0.72), h=185)
    plane.line((-4.6, 0), (4.6, 0), "ln km thin")
    letters = dict(zip(curves, rng.sample("ABC", 3), strict=True))
    for name, (m, s) in curves.items():
        with plane.spot(name == "posterior", letters[name]):
            plane.under(partial(bell, mean=m, sd=s), m - 3.2 * s, m + 3.2 * s, "wash ka touchable")
            plane.graph(
                partial(bell, mean=m, sd=s), "ln ka", max(-4.6, m - 3.4 * s), min(4.6, m + 3.4 * s), 140
            )
            plane.text((m, bell(m, m, s)), letters[name], 16, dy=-12)
    return Drawing(
        _("One curve is the prior, one is what the data say, one is the posterior. Tap the posterior."),
        _(
            "It lies between the two, nearer to the surer one, and is narrower than both: what both know together."
        ),
        plane.svg(_("Prior and posterior")),
        facts={"curves": curves},
    )
