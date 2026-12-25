"""Drawings of linear algebra, sets, maps and groups (DECISIONS.md D345)."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from contextlib import nullcontext
from itertools import pairwise

from ..i18n import _
from .registry import scene
from .sheet import Drawing, Plane, Point, Sheet, among, choose, polar, said, small, turned

# The letter F: turned, flipped or slanted, it says so at a glance, as a square does not.
F = [(0, 0), (0, 2), (1.2, 2), (1.2, 1.6), (0.4, 1.6), (0.4, 1.2), (1, 1.2), (1, 0.8), (0.4, 0.8), (0.4, 0)]
Matrix = tuple[Point, Point]  # its rows


def times(m: Matrix, p: Point) -> Point:
    return m[0][0] * p[0] + m[0][1] * p[1], m[1][0] * p[0] + m[1][1] * p[1]


def written(m: Matrix) -> str:
    (a, b), (c, d) = m
    return rf"$\begin{{pmatrix}}{a:g}&{b:g}\\{c:g}&{d:g}\end{{pmatrix}}$"


@scene("linear-map", "Linear maps of the plane", "algebra maths")
def linear_map(rng: random.Random) -> Drawing:
    plane = Plane((-3.6, 3.6), (-2.3, 3.1))
    plane.axes()
    turn = rng.choice((math.pi / 2, -math.pi / 2, math.pi * 3 / 4))
    k = rng.choice((-1, 1))
    kinds: dict[str, tuple[Matrix, str, str]] = {
        "rotation": (
            ((math.cos(turn), -math.sin(turn)), (math.sin(turn), math.cos(turn))),
            _("A rotation"),
            _("A rotation turns the F without flipping it: lengths and angles stay the same."),
        ),
        "reflection": (
            rng.choice((((-1, 0), (0, 1)), ((1, 0), (0, -1)), ((0, 1), (1, 0)))),
            _("A reflection"),
            _("A reflection flips the F over a line, as a mirror does: its determinant is −1."),
        ),
        "shear": (
            rng.choice((((1, k), (0, 1)), ((1, 0), (k * 0.8, 1)))),
            _("A shear"),
            _("A shear slides one side along: lines stay lines, and the area stays the same."),
        ),
        "projection": (
            rng.choice((((1, 0), (0, 0)), ((0, 0), (0, 1)), ((0.5, 0.5), (0.5, 0.5)))),
            _("A projection"),
            _("A projection flattens the plane onto a line: what it sends to 0 is its kernel."),
        ),
        "scaling": (
            rng.choice((((2, 0), (0, 0.6)), ((0.5, 0), (0, 0.5)), ((1.4, 0), (0, 1.4)))),
            _("A scaling"),
            _("A scaling stretches or shrinks along the axes, which keep their directions."),
        ),
    }
    named = rng.random() < 0.5
    if named:
        kind = rng.choice(list(kinds))
        matrix, right, why = kinds[kind]
        ask = _("The dashed F becomes the coloured one. What does this linear map do?")
        wrong = [kinds[k][1] for k in rng.sample([k for k in kinds if k != kind], 3)]
    else:
        every: list[Matrix] = [
            ((0, -1), (1, 0)), ((0, 1), (-1, 0)), ((-1, 0), (0, -1)), ((1, 0), (0, -1)), ((-1, 0), (0, 1)),
            ((0, 1), (1, 0)), ((1, 1), (0, 1)), ((1, 0), (1, 1)), ((2, 0), (0, 1)), ((1, 0), (0, 0)),
        ]  # fmt: skip
        matrix, *others = rng.sample(every, 4)
        right, wrong = written(matrix), [written(m) for m in others]
        ask = _("Which matrix turns the dashed F into the coloured one?")
        why = _("The columns of the matrix are where it sends (1, 0) and (0, 1).")
    before = [(0.95 * x, 0.95 * y) for x, y in F]
    after = [times(matrix, p) for p in before]
    if abs(matrix[0][0] * matrix[1][1] - matrix[0][1] * matrix[1][0]) < 1e-9:  # flat: a piece of a line
        ends = sorted(after)
        plane.line(ends[0], ends[-1], "ln ka thick")
    else:
        plane.path(after, "wash ka", close=True)
        plane.path(after, "ln ka", close=True)
    plane.path(before, "ln km dash", close=True)
    plane.dot((0, 0), "fl kt", 3)
    return choose(rng, ask, plane.svg(_("Linear maps of the plane")), right, wrong, why, matrix=matrix)


def _arrows(plane: Plane, v: Point, w: Point, names: tuple[str, str]) -> None:
    """Two arrows from 0, the longer first, so that both show when one lies on the other."""
    both = sorted(((v, "ka", names[0]), (w, "kb", names[1])), key=lambda x: -math.hypot(*x[0]))
    for p, cls, _name in both:
        plane.arrow((0, 0), p, cls)
    same = abs(v[0] * w[1] - v[1] * w[0]) < 0.35 and v[0] * w[0] + v[1] * w[1] > 0
    for i, (p, _cls, name) in enumerate(both):
        angle = math.atan2(p[1], p[0])
        side = -1 if same and i else 1  # one name on each side of the line they share
        off = polar(0.42, angle + side * math.pi / 2)
        tip = (p[0] * 0.82, p[1] * 0.82)
        plane.text((tip[0] + off[0], tip[1] + off[1]), name, 14, "it")


@scene("eigenvectors", "Eigenvectors", "algebra maths")
def eigenvectors(rng: random.Random) -> Drawing:
    if rng.random() < 0.5:

        def picture(v: Point, w: Point) -> str:
            plane = small((-2.35, 2.35))
            plane.axes()
            _arrows(plane, v, w, ("v", "Av"))
            return plane.svg()

        def pair(own: bool) -> tuple[Point, Point]:
            v = polar(1.0, rng.uniform(0, math.tau))
            if own:
                k = rng.choice((1.6, -1, -1.5))
                return v, (k * v[0], k * v[1])
            off = rng.choice((-1, 1)) * math.radians(rng.uniform(40, 140))
            return v, turned((1.5 * v[0], 1.5 * v[1]), off)

        right, *wrong = pair(True), pair(False), pair(False), pair(False)
        ask = _("In which drawing is v an eigenvector of A?")
        why = _("A only stretches an eigenvector: Av lies on the same line as v, even if it points back.")
        return among(rng, ask, picture(*right), [picture(*w) for w in wrong], why, good=right, bad=wrong)
    values = {3: "$3$", 2: "$2$", 0.5: r"$\frac{1}{2}$", -1: "$-1$", -2: "$-2$", -0.5: r"$-\frac{1}{2}$"}
    k = rng.choice((3, 2, -1, -2, 0.5))
    plane = Plane((-3.7, 3.7), (-2.1, 2.1))
    plane.axes()
    angle = math.radians(rng.choice((14, 20, 26)) * rng.choice((-1, 1)))
    if rng.random() < 0.5:
        angle += math.pi
    u = polar(1.1, angle)
    plane.line((-3.3 * u[0], -3.3 * u[1]), (3.3 * u[0], 3.3 * u[1]), "ln km thin")
    for tick in range(-3, 4):
        x, y = tick * u[0], tick * u[1]
        off = polar(0.13, angle + math.pi / 2)
        plane.line((x - off[0], y - off[1]), (x + off[0], y + off[1]), "ln km thin")
    _arrows(plane, u, (k * u[0], k * u[1]), ("v", "Av"))
    others = [values[x] for x in rng.sample([x for x in values if x != k], 5)]
    others.sort(key=lambda x: x != values.get(-k))  # its opposite among them: the way it points is asked too
    return choose(
        rng,
        _("v is an eigenvector of A, and a tick is one length of v. What is its eigenvalue?"),
        plane.svg(_("Eigenvectors")),
        values[k],
        others,
        _(r"$Av = \lambda v$: count the lengths of v in Av, with a minus when it points the other way."),
        value=k,
    )


@scene("determinant", "The determinant", "algebra maths")
def determinant(rng: random.Random) -> Drawing:
    while True:
        a = (rng.randint(-2, 3), rng.randint(-2, 3))
        b = (rng.randint(-2, 3), rng.randint(-2, 3))
        det = a[0] * b[1] - a[1] * b[0]
        far = (a[0] + b[0], a[1] + b[1])
        fits = all(-3 <= x <= 4 and -2 <= y <= 3 for x, y in (a, b, far))
        long = math.hypot(*a) * math.hypot(*b)
        if 2 <= abs(det) <= 7 and fits and abs(det) / long > 0.45:
            break
    plane = Plane((-3.5, 4.5), (-2.5, 3.5))
    plane.grid()
    plane.axes()
    plane.path([(0, 0), a, far, b], "wash ka", close=True)
    plane.path([a, far, b], "ln ka dash")
    for p, cls, name in ((a, "ka", "A(1, 0)"), (b, "kb", "A(0, 1)")):
        plane.arrow((0, 0), p, cls)
        side = "start" if p[0] >= 0 else "end"
        plane.text(p, name, 13, "", side, dx=7 if p[0] >= 0 else -7, dy=-9 if p[1] > 0 else 12)
    crossed = a[0] * b[1] + a[1] * b[0]
    wrong = [-det, *(x for x in (crossed, det + 1, det - 1, a[0] * b[1], abs(det) + 2) if abs(x) != abs(det))]
    return choose(
        rng,
        _("The unit square becomes this parallelogram. What is the determinant of A?"),
        plane.svg(_("The determinant")),
        said(det),
        [said(x) for x in wrong],
        _(
            "Its size is the area, {area} squares. Its sign says the way round: positive when the second "
            "arrow is to the left of the first, as (0, 1) is of (1, 0).",
            area=abs(det),
        ),
        a=a,
        b=b,
        det=det,
    )


@scene("basis", "Bases of the plane", "algebra maths")
def basis(rng: random.Random) -> Drawing:
    def picture(vectors: Sequence[Point]) -> str:
        plane = small((-2.6, 2.6))
        plane.axes()
        for v, cls in zip(vectors, ("ka", "kb", "kc"), strict=False):
            plane.arrow((0, 0), v, cls)
        return plane.svg()

    start = rng.uniform(0, math.tau)
    good = [polar(1.7, start), polar(1.4, start + math.radians(rng.uniform(40, 80)) * rng.choice((-1, 1)))]
    along = rng.uniform(0, math.tau)
    wrong = [
        [polar(1.75, along), polar(1.25, along + math.pi)],
        [polar(1.7, along + 2)],
        [polar(1.6, start + 1), polar(1.6, start + 3), polar(1.6, start + 5)],
    ]
    return among(
        rng,
        _("Which of these families is a basis of the plane?"),
        picture(good),
        [picture(w) for w in wrong],
        _(
            "A basis of the plane is two vectors on different lines: one alone reaches a line only, and "
            "with three, one is made of the others."
        ),
        good=good,
        bad=wrong,
    )


@scene("subspace", "Subspaces", "algebra")
def subspace(rng: random.Random) -> Drawing:
    angle = math.radians(rng.choice((-1, 1)) * rng.uniform(20, 60))
    u, n = polar(4, angle), polar(rng.choice((-0.9, 0.9)), angle + math.pi / 2)

    def picture(kind: str) -> str:
        plane = small((-2.6, 2.6))
        plane.axes()
        ends = [(-u[0], -u[1]), u]
        if kind == "line":
            plane.trace(_between(*ends), "ln ka thick")
        elif kind == "off":
            plane.trace(_between(*((p[0] + n[0], p[1] + n[1]) for p in ends)), "ln ka thick")
        elif kind == "cross":
            plane.trace(_between(*ends), "ln ka thick")
            plane.trace(_between((-u[0], u[1]), (u[0], -u[1])), "ln ka thick")
        elif kind == "disc":
            plane.oval((0, 0), 1.3 * plane.sx, 1.3 * plane.sy, "wash ka")
            plane.oval((0, 0), 1.3 * plane.sx, 1.3 * plane.sy, "ln ka")
        else:
            corner = [(0, 0), (2.6, 0), (2.6, 1.95), (0, 1.95)]
            plane.path(corner, "wash ka", close=True)
            plane.path([(0, 1.95), (0, 0), (2.6, 0)], "ln ka")
        plane.dot((0, 0), "fl kt", 3)
        return plane.svg()

    wrong = rng.sample(("off", "cross", "disc", "quarter"), 3)
    return among(
        rng,
        _("Which of these is a vector subspace of the plane?"),
        picture("line"),
        [picture(k) for k in wrong],
        _(
            "A subspace has 0, and every sum and every multiple of its vectors: in the plane that is 0 alone, "
            "a line through 0, or all of it."
        ),
        kinds=wrong,
    )


def _between(p: Point, q: Point) -> list[Point]:
    return [(p[0] + (q[0] - p[0]) * k / 60, p[1] + (q[1] - p[1]) * k / 60) for k in range(61)]


@scene("projection", "Orthogonal projection", "algebra maths")
def projection(rng: random.Random) -> Drawing:
    while True:
        line, off = math.radians(rng.uniform(10, 30)), math.radians(rng.uniform(46, 62))
        long = 3.05
        foot, drop = long * math.cos(off), long * math.cos(line + off) / math.cos(line)
        places = sorted((foot, drop, long, -1.15))
        if all(b - a >= 0.88 for a, b in pairwise(places)):
            break
    flip = rng.choice((-1, 1))

    def on(t: float, angle: float = line) -> Point:
        x, y = polar(t, angle)
        return flip * x, y

    plane = Plane((-3.6, 3.6), (-1.6, 3.4))
    plane.line(on(-3.6), on(3.6), "ln km")
    plane.text(on(3.42), "D", 14, "it", dy=20)
    v = on(long, line + off)
    plane.arrow((0, 0), v, "ka")
    plane.text(v, "v", 15, "it", dx=12 * flip, dy=-4)
    for t in places:
        with plane.spot(t == foot, _("A point")):
            plane.touch(on(t), 18)
            plane.dot(on(t), "fl kb", 5)
            plane.ring(on(t))
    with plane.after():
        p = on(foot)
        plane.line(v, p, "ln kb dash")
        a, b = on(foot - 0.26), on(0.26, line + math.pi / 2)
        plane.path([a, (a[0] + b[0], a[1] + b[1]), (p[0] + b[0], p[1] + b[1])], "ln kb thin")
    return Drawing(
        _("Tap the orthogonal projection of v onto the line D."),
        _("From it to v the way is at a right angle to D: it is the point of D nearest to v."),
        plane.svg(_("Orthogonal projection")),
        facts={"line": line, "v": v, "foot": on(foot), "flip": flip, "others": [on(t) for t in places]},
    )


@scene("quadratic-form", "Quadratic forms", "algebra")
def quadratic_form(rng: random.Random) -> Drawing:
    turn = math.radians(rng.uniform(15, 75))
    plane = Plane((-3.3, 3.3), (-2.3, 2.3))
    plane.axes()
    kind = rng.choice(("(2, 0)", "(0, 2)", "(1, 1)", "(1, 0)"))
    sign = -1 if kind == "(0, 2)" else 1
    a, b = 1.05, 0.62
    if kind in ("(2, 0)", "(0, 2)"):
        for k in (1, 2, 3):
            curve = [turned((k * a * math.cos(t), k * b * math.sin(t)), turn) for t in _round()]
            plane.trace(curve, "ln ka")
            x, y = turned((0, k * b), turn)
            if plane.inside((x, y)):
                plane.text((x, y), sign * k * k, 13)
        plane.dot((0, 0), "fl kt", 3)
        why = (
            _("Closed curves, with q growing away from 0: it is positive everywhere else, positive definite.")
            if sign > 0
            else _("Closed curves, with q falling away from 0: it is negative everywhere else.")
        )
    elif kind == "(1, 1)":
        for level in (1, -1):
            for side in (1, -1):
                far = [(-2.2 + 4.4 * k / 60) for k in range(61)]
                curve = [
                    turned(
                        (side * a * math.cosh(t), b * math.sinh(t))
                        if level > 0
                        else (a * math.sinh(t), side * b * math.cosh(t)),
                        turn,
                    )
                    for t in far
                ]
                plane.trace(curve, "ln ka" if level > 0 else "ln kb")
            plane.text(turned((a, 0) if level > 0 else (0, b), turn), level, 13)
        for side in (1, -1):
            end = turned((6 * a, 6 * side * b), turn)
            plane.trace(_between((-end[0], -end[1]), end), "ln km thin dash")
        why = _("Hyperbolas: q is positive in one direction and negative in another.")
    else:
        for k in (-2, -1, 0, 1, 2):
            p, q = turned((-6, k * 0.8), turn), turned((6, k * 0.8), turn)
            plane.trace(_between(p, q), "ln ka" if k else "ln km thin")
            plane.text(turned((0.25, k * 0.8), turn), k * k, 13)
        why = _("Parallel lines: along them q does not change, so one direction counts for nothing.")
    others = [f"${x}$" for x in ("(2, 0)", "(0, 2)", "(1, 1)", "(1, 0)") if x != kind]
    return choose(
        rng,
        _("Level curves of a quadratic form, each with its value. Its signature, (how many +, how many −)?"),
        plane.svg(_("Quadratic forms")),
        f"${kind}$",
        others,
        why,
        kind=kind,
    )


def _round(n: int = 72) -> list[float]:
    return [k * math.tau / n for k in range(n + 1)]


@scene("matrices", "Kinds of matrices", "algebra maths")
def matrices(rng: random.Random) -> Drawing:
    n = 4

    def filled() -> list[list[int]]:
        return [[rng.randint(1, 9) for _c in range(n)] for _r in range(n)]

    def made(kind: str) -> list[list[int]]:
        m = filled()
        for i in range(n):
            for j in range(n):
                if (kind == "upper" and i > j) or (kind == "lower" and i < j) or (kind == "anti" and i == j):
                    m[i][j] = 0
                elif i > j and kind == "symmetric":
                    m[i][j] = m[j][i]
                elif i > j and kind == "anti":
                    m[i][j] = -m[j][i]
        return m

    def picture(m: list[list[int]]) -> str:
        sheet = Sheet(150, 120)
        cell, left, top = 27, 21, 6
        for i, row in enumerate(m):
            for j, x in enumerate(row):
                if x:
                    sheet.box(left + j * cell, top + i * cell, cell, cell, "wash ka")
                sheet.text((left + (j + 0.5) * cell, top + (i + 0.5) * cell), x, 14, "" if x else "km")
        for x, side in ((left - 5, 1), (left + n * cell + 5, -1)):
            sheet.path([(x + 6 * side, top - 2), (x, top - 2), (x, top + n * cell + 2),
                        (x + 6 * side, top + n * cell + 2)], "ln kt thin")  # fmt: skip
        return sheet.svg()

    asks = {
        "symmetric": (
            _("Which matrix is symmetric?"),
            _("Symmetric: each number is found again across the diagonal, so $A^T = A$."),
        ),
        "upper": (
            _("Which matrix is upper triangular?"),
            _("Upper triangular: only zeros under the diagonal, and its eigenvalues are on it."),
        ),
        "lower": (
            _("Which matrix is lower triangular?"),
            _("Lower triangular: only zeros above the diagonal, and its eigenvalues are on it."),
        ),
        "anti": (
            _("Which matrix is antisymmetric?"),
            _("Antisymmetric: across the diagonal the sign turns, so $A^T = -A$ and the diagonal is zero."),
        ),
    }
    kind = rng.choice(list(asks))
    grids = {k: made(k) for k in asks}
    ask, why = asks[kind]
    others = [picture(grids[k]) for k in grids if k != kind]
    return among(rng, ask, picture(grids[kind]), others, why, kind=kind, grids=grids)


@scene("linear-system", "Systems of linear equations", "algebra maths")
def linear_system(rng: random.Random) -> Drawing:
    plane = Plane((-3.6, 3.6), (-2.4, 2.4))
    plane.axes()
    turn = math.radians(rng.uniform(15, 50)) * rng.choice((-1, 1))

    def straight(angle: float, off: float, cls: str) -> None:
        u, n = polar(6, angle), polar(off, angle + math.pi / 2)
        plane.trace(_between((n[0] - u[0], n[1] - u[1]), (n[0] + u[0], n[1] + u[1])), cls)

    kind = rng.choice(("cross", "parallel", "same", "triangle", "meet"))
    one, none, many = _("Exactly one"), _("None at all"), _("Infinitely many")
    if kind == "cross":
        lines = [(turn, 0.6, "ln ka"), (turn + math.radians(rng.uniform(55, 110)), -0.5, "ln kb")]
        right = one
    elif kind == "parallel":
        lines, right = [(turn, 0.9, "ln ka"), (turn, -0.7, "ln kb")], none
    elif kind == "same":
        lines, right = [(turn, 0.5, "ln ka thick"), (turn, 0.5, "ln kb dash thick")], many
    else:
        off = 0.95 if kind == "triangle" else 0.0
        lines = [
            (turn + k * math.pi / 3 + (math.pi if k == 1 else 0), off, cls)
            for k, cls in enumerate(("ln ka", "ln kb", "ln kc"))
        ]
        right = none if kind == "triangle" else one
    for angle, away, cls in lines:
        straight(angle, away, cls)
    if kind == "same":
        x, y = polar(1.0, turn + math.pi / 2)
        plane.text((x + 0.4, y + (0.45 if y > 0 else 0)), _("two equations, one line"), 13)
    wrong = [x for x in (one, none, many, _("Three") if len(lines) == 3 else _("Exactly two")) if x != right]
    return choose(
        rng,
        _("Each line is an equation. How many solutions does the system have?"),
        plane.svg(_("Systems of linear equations")),
        right,
        wrong,
        _("A solution is a point on all the lines at once."),
        kind=kind,
        lines=[(a, d) for a, d, _c in lines],
    )


@scene("kernel-image", "Kernel and image", "algebra")
def kernel_image(rng: random.Random) -> Drawing:
    form = rng.choice(("kernel", "image", "sizes", "sizes"))
    sheet = Sheet(320, 226)
    left, right = (86.0, 118.0), (234.0, 118.0)
    small_e, small_f, zero = (86.0, 160.0), (234.0, 110.0), (234.0, 142.0)
    parts = [
        ("E", left, 72.0, 92.0, "ka", "wash ka touchable"),
        ("F", right, 72.0, 92.0, "kb", "wash kb touchable"),
        ("ker", small_e, 40.0, 27.0, "ka", "zone ka"),
        ("im", small_f, 40.0, 54.0, "kb", "zone kb"),
    ]
    for name, at, rx, ry, cls, full in parts:
        with (
            sheet.spot(name == {"kernel": "ker", "image": "im"}.get(form), name)
            if form != "sizes"
            else nullcontext()
        ):
            sheet.oval(at, rx, ry, full)
            sheet.oval(at, rx, ry, f"ln {cls}")
    # E's edges go to the edges of what f reaches; the lower part of E to 0 alone.
    for p, q, cls in (
        ((92, 28), (228, 58), "ln km thin dash"),
        ((112, 200), (229, 146), "ln km thin dash"),
        ((90, 134), (227, 139), "ln km thin dash"),
    ):
        sheet.line(p, q, cls)
    sheet.dot(zero, "fl kt", 4)
    sheet.text(zero, "0", 14, dx=13)
    sheet.text((30, 26), "E", 16, "it")
    sheet.text((290, 26), "F", 16, "it")
    sheet.arrow((134, 14), (186, 14), "kt", head=9)
    sheet.text((160, 14), "f", 15, "it", dy=-1)
    title = _("Kernel and image")
    if form != "sizes":
        kernel = form == "kernel"
        return Drawing(
            _("f sends E into F. Tap the kernel of f.")
            if kernel
            else _("f sends E into F. Tap the image of f."),
            _("The kernel is what f sends to 0: it is a part of E.")
            if kernel
            else _("The image is what f reaches: it is a part of F."),
            sheet.svg(title),
            facts={"form": form},
        )
    n, k, more = rng.randint(4, 9), rng.randint(1, 3), rng.randint(1, 4)
    rank = n - k
    for at, words in (((86, 78), n), (small_e, k), ((234, 92), "?"), ((234, 190), rank + more)):
        sheet.text(at, f"dim {words}", 15)
    return choose(
        rng,
        _("f is linear, from E into F. What is the dimension of its image?"),
        sheet.svg(title),
        str(rank),
        [str(x) for x in (k, n, rank + more, rank + 1, rank - 1) if x > 0],
        _("dim E = dim ker f + dim im f: here {n} − {k} = {rank}.",
          n=n, k=k, rank=rank),
        form=form, n=n, k=k, f=rank + more,
    )  # fmt: skip


@scene("injective", "Injective, surjective, bijective", "algebra discrete maths")
def injective(rng: random.Random) -> Drawing:
    kind = rng.choice(("injective", "surjective", "both", "neither"))
    while True:
        n, m = {"injective": (3, 4), "surjective": (4, 3), "both": (4, 4), "neither": (4, 4)}[kind]
        arrows = [rng.randrange(m) for _i in range(n)]
        one = len(set(arrows)) == n
        onto = len(set(arrows)) == m
        if (one, onto) == (kind in ("injective", "both"), kind in ("surjective", "both")):
            break
    sheet = Sheet(320, 208)
    sheet.oval((74, 104), 50, 98, "ln km thin")
    sheet.oval((246, 104), 50, 98, "ln km thin")
    left = [(80.0, 104 + (i - (n - 1) / 2) * 44) for i in range(n)]
    right = [(240.0, 104 + (j - (m - 1) / 2) * 44) for j in range(m)]
    for i, j in enumerate(arrows):
        sheet.arrow(left[i], right[j], "ka", gap=8, head=9)
    for p, name in zip(left, "1234", strict=False):
        sheet.dot(p, "fl kt", 4)
        sheet.text(p, name, 14, dx=-15)
    for p, name in zip(right, "abcd", strict=False):
        sheet.dot(p, "fl kt", 4)
        sheet.text(p, name, 14, "it", dx=15)
    names = {
        "injective": _("Injective, not surjective"),
        "surjective": _("Surjective, not injective"),
        "both": _("Bijective"),
        "neither": _("Neither injective nor surjective"),
    }
    return choose(
        rng,
        _("Each point on the left has its arrow. What kind of function is this?"),
        sheet.svg(_("Injective, surjective, bijective")),
        names[kind],
        [names[k] for k in names if k != kind],
        _("Injective: no point on the right gets two arrows. Surjective: none is left without one."),
        arrows=arrows,
        m=m,
        kind=kind,
    )


@scene("divisors", "Orders and divisors", "discrete algebra")
def divisors(rng: random.Random) -> Drawing:
    n = rng.choice((12, 18, 20, 28, 45, 50, 30, 42))
    primes = [p for p in (2, 3, 5, 7) if n % p == 0]
    every = [d for d in range(1, n + 1) if n % d == 0]
    if len(primes) == 3:
        spread = {primes[0]: -86, primes[1]: 0, primes[2]: 86}
        across = {
            **{1: 0, n: 0},
            **spread,
            primes[0] * primes[1]: -86,
            primes[0] * primes[2]: 0,
            primes[1] * primes[2]: 86,
        }
    else:
        p, q = primes if n % primes[0] ** 2 == 0 else primes[::-1]  # p² q

        def exponent(d: int, prime: int) -> int:
            k = 0
            while d % prime == 0:
                d, k = d // prime, k + 1
            return k

        across = {d: round(56 * (exponent(d, q) * 2 - 1) - 34 * (exponent(d, p) - 1)) for d in every}
    level = {d: sum(1 for x in _factors(d)) for d in every}
    top = max(level.values())
    sheet = Sheet(320, 46 * top + 48)
    at = {d: (160.0 + across[d], sheet.h - 24 - 46.0 * level[d]) for d in every}
    for d in every:
        for e in every:
            if e % d == 0 and level[e] == level[d] + 1:
                sheet.line(at[d], at[e], "ln km")
    pairs = [(a, b) for a in every for b in every if a < b and b % a and math.lcm(a, b) != n]
    pairs = pairs or [(a, b) for a in every for b in every if a < b and b % a]
    a, b = rng.choice(pairs)
    up = rng.random() < 0.6
    right = math.lcm(a, b) if up else math.gcd(a, b)
    for d in every:
        with sheet.spot(d == right, str(d)):
            sheet.touch(at[d], 21)
            sheet.node(at[d], d, 16)
    return Drawing(
        _("The divisors of {n}, each line going up to a multiple. Tap the least upper bound of {a} and {b}.", n=n, a=a, b=b)
        if up
        else _("The divisors of {n}, each line going up to a multiple. Tap the greatest lower bound of {a} and {b}.", n=n, a=a, b=b),
        _("The lowest number that is above both: their least common multiple, {x}.", x=right)
        if up
        else _("The highest number that is under both: their greatest common divisor, {x}.", x=right),
        sheet.svg(_("Orders and divisors")),
        facts={"n": n, "a": a, "b": b, "up": up, "right": right},
    )  # fmt: skip


def _factors(n: int) -> list[int]:
    out, p = [], 2
    while n > 1:
        while n % p == 0:
            out.append(p)
            n //= p
        p += 1
    return out


@scene("modular", "Counting round a clock", "discrete algebra")
def modular(rng: random.Random) -> Drawing:
    form = rng.choice(("sum", "product", "inverse"))
    n = rng.choice((5, 7)) if form == "inverse" else rng.choice((5, 6, 7, 8, 9))
    if form == "sum":
        a = rng.randint(2, n - 1)
        b = rng.randint(n - a, n - 1)  # once round the clock, at least to 0
        total = a + b
    elif form == "product":
        while True:
            a, b = rng.randint(2, n - 1), rng.randint(2, n - 1)
            if a * b > n and a * b % n:
                break
        total = a * b
    else:
        a = rng.randint(2, n - 2)
        b = pow(a, -1, n)
        total = a * b
    right = b if form == "inverse" else total % n
    sheet = Sheet(320, 232)
    centre = (160.0, 116.0)
    sheet.dot(centre, "ln km thin", 90)
    for k in range(n):
        x, y = polar(90, math.pi / 2 - k * math.tau / n)
        p = (centre[0] + x, centre[1] - y)
        with sheet.spot(k == right, str(k)):
            sheet.touch(p, 21)
            sheet.node(p, k, 16)
    asks = {
        "sum": _("Counting modulo {n}, tap {a} + {b}.", n=n, a=a, b=b),
        "product": _("Counting modulo {n}, tap {a} × {b}.", n=n, a=a, b=b),
        "inverse": _("Counting modulo {n}, tap the inverse of {a}: what makes 1 when multiplied by it.", n=n, a=a),
    }  # fmt: skip
    sign = "+" if form == "sum" else "×"
    sheet.text(centre, "?" if form == "inverse" else f"{a} {sign} {b}", 20, "km")
    return Drawing(
        asks[form],
        _("{sum} = {total}, and {total} is {times} × {n} and {rest}.", sum=f"{a} {sign} {b}", total=total,
          times=total // n, n=n, rest=total % n),
        sheet.svg(_("Counting round a clock")),
        facts={"n": n, "a": a, "b": b, "form": form, "right": right},
    )  # fmt: skip


@scene("sets", "Sets", "discrete maths chance")
def sets(rng: random.Random) -> Drawing:
    r, gap, y = 64.0, 36.0, 98.0
    top = y - math.sqrt(r * r - gap * gap)
    low = 2 * y - top
    a, b = 160 - gap, 160 + gap
    arc = f"A{r} {r} 0"
    parts = {
        "both": f"M160 {top:.1f} {arc} 0 1 160 {low:.1f} {arc} 0 1 160 {top:.1f} Z",
        "a": f"M160 {top:.1f} {arc} 1 0 160 {low:.1f} {arc} 0 1 160 {top:.1f} Z",
        "b": f"M160 {top:.1f} {arc} 1 1 160 {low:.1f} {arc} 0 0 160 {top:.1f} Z",
        "out": f"M10 10 H310 V186 H10 Z M160 {top:.1f} {arc} 1 0 160 {low:.1f} {arc} 1 0 160 {top:.1f} Z",
    }
    named = {
        r"$A \cap B$": ("both",),
        r"$A \cup B$": ("a", "both", "b"),
        r"$A \setminus B$": ("a",),
        r"$B \setminus A$": ("b",),
        r"$A \triangle B$": ("a", "b"),
        r"$\overline{A \cup B}$": ("out",),
        r"$\overline{A \cap B}$": ("a", "b", "out"),
        r"$\overline{A}$": ("b", "out"),
    }
    right, *wrong = rng.sample(list(named), 4)
    sheet = Sheet(320, 196)
    for part in named[right]:
        sheet.shape(parts[part], "zone ka")
    sheet.box(10, 10, 300, 176, "ln km thin", 8)
    sheet.dot((a, y), "ln kt", r)
    sheet.dot((b, y), "ln kt", r)
    sheet.text((a - 52, y - 58), "A", 16, "it")
    sheet.text((b + 52, y - 58), "B", 16, "it")
    return choose(
        rng,
        _("Which set is coloured?"),
        sheet.svg(_("Sets")),
        right,
        wrong,
        _(r"Read $\cap$ as “and”, $\cup$ as “or”, $\setminus$ as “but not”, and a bar as “not”."),
        parts=named[right],
        name=right,
    )


@scene("complex-numbers", "Complex numbers", "algebra analysis maths")
def complex_numbers(rng: random.Random) -> Drawing:
    z = complex(*polar(1.95, math.radians(rng.choice((rng.uniform(21, 33), rng.uniform(57, 69))))))
    asks = {
        "$iz$": (z * 1j, _("Multiplying by i turns the plane by a quarter turn, to the left.")),
        "$-z$": (-z, _("−z is across 0, as far from it as z.")),
        r"$\overline{z}$": (z.conjugate(), _("The conjugate is the reflection in the real axis: b becomes −b.")),
        r"$\frac{z}{i}$": (z / 1j, _("Dividing by i turns the plane by a quarter turn, to the right.")),
    }  # fmt: skip
    others = {**{k: v[0] for k, v in asks.items()}, "mirror": -z.conjugate()}
    asked = rng.choice(list(asks))
    plane = Plane((-3.2, 3.2), (-2.35, 2.35))
    plane.axes()
    plane.text((3.2, 0), "Re", 13, "km", dx=-10, dy=13)
    plane.text((0, 2.35), "Im", 13, "km", dx=14, dy=7)
    plane.dot((0, 0), "ln km thin dash", plane.sx)
    plane.text((1, 0), "1", 13, "km", dx=8, dy=12)
    plane.arrow((0, 0), (z.real, z.imag), "ka")
    plane.text((z.real, z.imag), "z", 16, "it", dx=12, dy=-6)
    for name, w in others.items():
        with plane.spot(name == asked, _("A point")):
            plane.touch((w.real, w.imag), 20)
            plane.dot((w.real, w.imag), "fl kb", 5)
            plane.ring((w.real, w.imag))
    return Drawing(
        _("z is a complex number. Tap {what}.", what=asked),
        asks[asked][1],
        plane.svg(_("Complex numbers")),
        facts={"z": z, "asked": asked, "right": asks[asked][0]},
    )


@scene("symmetries", "Symmetries of a shape", "algebra discrete")
def symmetries(rng: random.Random) -> Drawing:
    def regular(n: int, r: float = 82) -> list[Point]:
        return [polar(r, math.pi / 2 + k * math.tau / n) for k in range(n)]

    def blades(n: int) -> list[Point]:
        out: list[Point] = []
        for k in range(n):
            at = math.pi / 2 + k * math.tau / n
            out += [polar(24, at), polar(84, at), polar(84, at - 0.62), polar(24, at - math.tau / n)]
        return out

    shapes: dict[str, tuple[list[Point], int, int]] = {
        "triangle": (regular(3), 3, 3),
        "square": ([(-66, -66), (66, -66), (66, 66), (-66, 66)], 4, 4),
        "rectangle": ([(-100, -54), (100, -54), (100, 54), (-100, 54)], 2, 2),
        "rhombus": ([(-104, 0), (0, -62), (104, 0), (0, 62)], 2, 2),
        "pentagon": (regular(5), 5, 5),
        "hexagon": (regular(6), 6, 6),
        "isosceles": ([(-52, -66), (52, -66), (0, 80)], 1, 1),
        "parallelogram": ([(-104, -54), (44, -54), (104, 54), (-44, 54)], 2, 0),
        "three blades": (blades(3), 3, 0),
        "four blades": (blades(4), 4, 0),
    }
    name = rng.choice(list(shapes))
    corners, turns, flips = shapes[name]
    sheet = Sheet(320, 190)
    points = [(160 + x, 95 - y) for x, y in corners]
    sheet.path(points, "wash ka", close=True)
    sheet.path(points, "ln ka", close=True)
    n = turns + flips
    near = [x for x in (2 * n, turns if flips else 2 * turns, n + 1, n + 2, n - 1, 1) if x > 0 and x != n]
    return choose(
        rng,
        _("How many symmetries has this shape? Turns and flips, and staying as it is counts for one."),
        sheet.svg(_("Symmetries of a shape")),
        str(n),
        [str(x) for x in near],
        _("{turns} turns, staying as it is among them, and {flips} flips.", turns=turns, flips=flips)
        if flips
        else _("{turns} turns, staying as it is among them, and no flip: its mirror image is another shape.", turns=turns),
        turns=turns,
        flips=flips,
        points=corners,
    )  # fmt: skip


def cycles(sigma: Sequence[int]) -> str:
    """A permutation of 1 to n (`sigma[i]` where i + 1 goes) as its cycles: "(1 3 2)(4 5)"."""
    left, out = set(range(len(sigma))), ""
    while left:
        first = min(left)
        cycle, i = [], first
        while i in left:
            left.discard(i)
            cycle.append(i + 1)
            i = sigma[i] - 1
        if len(cycle) > 1:
            out += "(" + " ".join(map(str, cycle)) + ")"
    return out


@scene("permutations", "Permutations", "algebra discrete")
def permutations(rng: random.Random) -> Drawing:
    n = 5

    def one() -> tuple[int, ...]:
        return tuple(rng.sample(range(1, n + 1), n))

    while True:
        sigma = one()
        inverse = tuple(sigma.index(k) + 1 for k in range(1, n + 1))
        if inverse != sigma and sum(s == i + 1 for i, s in enumerate(sigma)) <= 1:
            break
    wrong = [cycles(inverse)]
    while len(wrong) < 3:
        other = cycles(one())
        if (
            other
            and other != cycles(sigma)
            and other not in wrong
            and other.count("(") == wrong[0].count("(")
        ):
            wrong.append(other)
    sheet = Sheet(320, 196)
    top, low = [(44.0 + 58 * k, 40.0) for k in range(n)], [(44.0 + 58 * k, 156.0) for k in range(n)]
    for i, to in enumerate(sigma):
        (a, b), (c, d) = top[i], low[to - 1]
        sheet.shape(f"M{a:.1f} {b + 10:.1f} C{a:.1f} 105 {c:.1f} 91 {c:.1f} {d - 16:.1f}",
                    f"ln {('ka', 'kb', 'kc', 'kd', 'km')[i]}")  # fmt: skip
        sheet._head(c, d - 10, 0, 1, ("ka", "kb", "kc", "kd", "km")[i], 9)
    for k in range(n):
        sheet.text(top[k], str(k + 1), 16, dy=-8)
        sheet.text(low[k], str(k + 1), 16, dy=10)
    chain, i = ["1"], sigma[0]
    while i != 1:
        chain.append(str(i))
        i = sigma[i - 1]
    return choose(
        rng,
        _("How is this permutation written as cycles? The arrows go down."),
        sheet.svg(_("Permutations")),
        cycles(sigma),
        wrong,
        _("Follow the arrows from 1: {chain}, and you are back. Then the same from what is left.",
          chain=" → ".join([*chain, "1"])) if len(chain) > 1
        else _("1 stays where it is; follow the arrows from the others until you are back."),
        sigma=sigma,
    )  # fmt: skip
