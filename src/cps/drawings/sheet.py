"""
What the app's own drawings are made of (DECISIONS.md D345): points, lines and words on a sheet, as SVG.

A drawing carries no colour, only classes the style sheet gives the look's colours to (`.dw`, style.css):
`ln` a line, `fl` a full shape, `wash` a pale one, with `ka` to `kd` for four things to tell apart, `km` for
what is there to orient oneself and `kt` for the text's own. Nothing is told by colour alone: what a question
is about has a shape, a letter or a place of its own.

`Spot` parts are the places a student can tap; what is in `after` shows once they have answered.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from html import escape
from typing import Any

from ..i18n import number

Point = tuple[float, float]

WIDE = 320.0  # a drawing on its own: as wide as a phone's card, so a size here is about a point there
SMALL = 150.0  # one of four to choose from, two in a row


@dataclass(frozen=True, slots=True)
class Option:
    """An answer to choose: words, a formula between dollar signs among them, or a small drawing."""

    text: str = ""
    svg: str = ""
    right: bool = False


@dataclass(frozen=True, slots=True)
class Drawing:
    """A question on a drawing. Without `options` it is answered by tapping a place in the drawing; `why`
    is what to remember, read after a wrong answer. `facts` is what was drawn, for the tests to work out
    the answer again from it."""

    ask: str
    why: str
    svg: str = ""
    options: tuple[Option, ...] = ()
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def tap(self) -> bool:
        return not self.options


class Sheet:
    """A drawing `w` by `h`, its points counted from the top left."""

    def __init__(self, w: float = WIDE, h: float = 220.0) -> None:
        self.w, self.h = w, h
        self.marks: list[str] = []

    def at(self, p: Point) -> Point:
        return p

    def add(self, mark: str) -> None:
        self.marks.append(mark)

    # -- marks ------------------------------------------------------------------------------

    def line(self, p: Point, q: Point, cls: str = "ln ka") -> None:
        (a, b), (c, d) = self.at(p), self.at(q)
        self.add(f'<line class="{cls}" x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}"/>')

    def path(self, points: Iterable[Point], cls: str = "ln ka", close: bool = False) -> None:
        drawn = [self.at(p) for p in points]
        if len(drawn) > 1:
            d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in drawn) + (" Z" if close else "")
            self.add(f'<path class="{cls}" d="{d}"/>')

    def shape(self, d: str, cls: str = "wash ka") -> None:
        """A path written by hand, in the sheet's own points."""
        self.add(f'<path class="{cls}" d="{d}"/>')

    def arrow(self, p: Point, q: Point, cls: str = "ka", *, head: float = 10, gap: float = 0) -> None:
        """From `p` to `q`, its head at `q`, or `gap` before it (the edge of a circle it points to)."""
        (a, b), (c, d) = self.at(p), self.at(q)
        long = math.hypot(c - a, d - b)
        if long < 1e-6:
            return
        ux, uy = (c - a) / long, (d - b) / long
        a, b = a + ux * gap, b + uy * gap
        c, d = c - ux * gap, d - uy * gap
        head = min(head, long * 0.6)
        x, y = c - ux * head * 0.8, d - uy * head * 0.8
        self.add(f'<line class="ln {cls}" x1="{a:.1f}" y1="{b:.1f}" x2="{x:.1f}" y2="{y:.1f}"/>')
        self._head(c, d, ux, uy, cls, head)

    def _head(self, x: float, y: float, ux: float, uy: float, cls: str, head: float) -> None:
        bx, by = x - ux * head, y - uy * head
        wide = head * 0.42
        self.add(
            f'<path class="fl {cls}" d="M{x:.1f} {y:.1f} L{bx - uy * wide:.1f} {by + ux * wide:.1f} '
            f'L{bx + uy * wide:.1f} {by - ux * wide:.1f} Z"/>'
        )

    def bend(
        self, p: Point, q: Point, by: float, cls: str = "km", *, gap: float = 0, head: float = 9
    ) -> Point:
        """An arrow that bows by `by` to its left, so that two between the same places are two. Its middle."""
        (a, b), (c, d) = self.at(p), self.at(q)
        long = math.hypot(c - a, d - b) or 1.0
        nx, ny = (d - b) / long, -(c - a) / long
        mx, my = (a + c) / 2 + nx * by * 2, (b + d) / 2 + ny * by * 2

        def on(t: float) -> Point:
            u = 1 - t
            return (u * u * a + 2 * u * t * mx + t * t * c, u * u * b + 2 * u * t * my + t * t * d)

        steps = [on(k / 40) for k in range(41)]
        steps = [s for s in steps if math.hypot(s[0] - a, s[1] - b) >= gap]
        steps = [s for s in steps if math.hypot(s[0] - c, s[1] - d) >= gap]
        if len(steps) > 3:
            (x0, y0), (x1, y1) = steps[-3], steps[-1]
            far = math.hypot(x1 - x0, y1 - y0) or 1.0
            body = " L".join(f"{x:.1f} {y:.1f}" for x, y in steps[:-2])
            self.add(f'<path class="ln {cls}" d="M{body}"/>')
            self._head(x1, y1, (x1 - x0) / far, (y1 - y0) / far, cls, head)
        return on(0.5)

    def loop(self, p: Point, angle: float, r: float, cls: str = "km") -> Point:
        """An arrow from a circle of `r` around `p` back to it, out towards `angle`. Its far end."""
        x, y = self.at(p)
        ux, uy = math.cos(angle), -math.sin(angle)
        wide = r * 0.72
        out = r * 1.55
        cx, cy = x + ux * out, y + uy * out
        # Three quarters of a circle and more, open where it meets the one it goes back to.
        towards = math.atan2(y - cy, x - cx)
        turn = [towards + 0.75 + k * (math.tau - 1.5) / 24 for k in range(25)]
        points = [(cx + wide * math.cos(t), cy + wide * math.sin(t)) for t in turn]
        body = " L".join(f"{a:.1f} {b:.1f}" for a, b in points[:-2])
        self.add(f'<path class="ln {cls}" d="M{body}"/>')
        (a, b), (c, d) = points[-3], points[-1]
        far = math.hypot(c - a, d - b) or 1.0
        self._head(c, d, (c - a) / far, (d - b) / far, cls, 8)
        return (x + ux * (out + wide), y + uy * (out + wide))

    def dot(self, p: Point, cls: str = "fl ka", r: float = 4) -> None:
        x, y = self.at(p)
        self.add(f'<circle class="{cls}" cx="{x:.1f}" cy="{y:.1f}" r="{r:g}"/>')

    def oval(self, p: Point, rx: float, ry: float, cls: str = "ln km", turn: float = 0) -> None:
        x, y = self.at(p)
        turned = f' transform="rotate({turn:.1f} {x:.1f} {y:.1f})"' if turn else ""
        self.add(f'<ellipse class="{cls}" cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}"{turned}/>')

    def box(self, x: float, y: float, w: float, h: float, cls: str = "ln km", r: float = 0) -> None:
        round_ = f' rx="{r:g}"' if r else ""
        self.add(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"{round_}/>')

    def square(self, p: Point, cls: str = "fl kb", r: float = 4) -> None:
        x, y = self.at(p)
        self.box(x - r, y - r, 2 * r, 2 * r, cls)

    def text(
        self,
        p: Point,
        words: str | float,
        size: float = 14,
        cls: str = "",
        anchor: str = "middle",
        dx: float = 0,
        dy: float = 0,
    ) -> None:
        x, y = self.at(p)
        said_ = said(words) if isinstance(words, int | float) else escape(words)
        classed = f' class="{cls}"' if cls else ""
        sides = "" if anchor == "middle" else f' text-anchor="{anchor}"'
        self.add(
            f'<text{classed} x="{x + dx:.1f}" y="{y + dy:.1f}" font-size="{size:g}"{sides}>{said_}</text>'
        )

    def node(self, p: Point, words: str | float = "", r: float = 16, cls: str = "", size: float = 14) -> None:
        """A circle with a word in it: a tree's or a graph's."""
        self.dot(p, f"node {cls}".strip(), r)
        if words != "":
            self.text(p, words, size, "in")

    # -- what is tapped, and what shows after ------------------------------------------------

    @contextmanager
    def spot(self, right: bool, label: str = "") -> Iterator[None]:
        """What is drawn meanwhile is one place to tap."""
        kept, self.marks = self.marks, []
        try:
            yield
        finally:
            inside, self.marks = "".join(self.marks), kept
        named = f' aria-label="{escape(label, quote=True)}"' if label else ""
        self.add(
            f'<g class="spot" role="button" tabindex="0" data-pick="" data-right="{int(right)}"{named}>'
            f"{inside}</g>"
        )

    def touch(self, p: Point, r: float = 20) -> None:
        """The room a finger has around a spot."""
        self.dot(p, "touch", r)

    def ring(self, p: Point, r: float = 13) -> None:
        """The circle that says a spot can be tapped, and later that it was, or was the one to."""
        self.dot(p, "mark", r)

    @contextmanager
    def after(self) -> Iterator[None]:
        kept, self.marks = self.marks, []
        try:
            yield
        finally:
            inside, self.marks = "".join(self.marks), kept
        self.add(f'<g class="after">{inside}</g>')

    def svg(self, label: str = "") -> str:
        """The drawing; one of several to choose from has no label of its own."""
        said = f'role="img" aria-label="{escape(label, quote=True)}"' if label else 'aria-hidden="true"'
        if 'class="spot"' in "".join(self.marks):
            said = said.replace('role="img"', 'role="group"')
        return f'<svg class="dw" viewBox="0 0 {self.w:g} {self.h:g}" {said}>{"".join(self.marks)}</svg>'


class Plane(Sheet):
    """A sheet on which a window of the plane is drawn, `x` from left to right and `y` upwards, both at one
    scale unless its height `h` is given."""

    def __init__(self, x: Point, y: Point, w: float = WIDE, h: float | None = None, pad: float = 8) -> None:
        self.x, self.y, self.pad = x, y, pad
        self.sx = (w - 2 * pad) / (x[1] - x[0])
        self.sy = self.sx if h is None else (h - 2 * pad) / (y[1] - y[0])
        super().__init__(w, round((y[1] - y[0]) * self.sy + 2 * pad, 1))

    def at(self, p: Point) -> Point:
        return self.pad + (p[0] - self.x[0]) * self.sx, self.pad + (self.y[1] - p[1]) * self.sy

    def axes(self, cls: str = "ln km thin", names: tuple[str, str] | None = None) -> None:
        if self.y[0] <= 0 <= self.y[1]:
            self.line((self.x[0], 0), (self.x[1], 0), cls)
            if names:
                self.text((self.x[1], 0), names[0], 13, "km", dx=-5, dy=12)
        if self.x[0] <= 0 <= self.x[1]:
            self.line((0, self.y[0]), (0, self.y[1]), cls)
            if names:
                self.text((0, self.y[1]), names[1], 13, "km", dx=11, dy=6)

    def grid(self, step: float = 1) -> None:
        for k in range(math.ceil(self.x[0] / step), math.floor(self.x[1] / step) + 1):
            self.line((k * step, self.y[0]), (k * step, self.y[1]), "grid")
        for k in range(math.ceil(self.y[0] / step), math.floor(self.y[1] / step) + 1):
            self.line((self.x[0], k * step), (self.x[1], k * step), "grid")

    def inside(self, p: Point) -> bool:
        return self.x[0] <= p[0] <= self.x[1] and self.y[0] <= p[1] <= self.y[1]

    def graph(
        self,
        f: Callable[[float], float],
        cls: str = "ln ka",
        a: float | None = None,
        b: float | None = None,
        n: int = 90,
    ) -> None:
        """The graph of `f` from `a` to `b`, cut where it leaves the window."""
        a, b = self.x[0] if a is None else a, self.x[1] if b is None else b
        self.trace([(t, f(t)) for t in (a + (b - a) * k / n for k in range(n + 1))], cls)

    def trace(self, points: Sequence[Point], cls: str = "ln ka") -> None:
        """A line through the points, cut where it leaves the window."""
        low, high = self.y
        run: list[Point] = []
        for i, (x, y) in enumerate(points):
            here = math.isfinite(y) and self.inside((x, y))
            if i:
                (u, v) = points[i - 1]
                there = math.isfinite(v) and self.inside((u, v))
                if here != there and math.isfinite(y) and math.isfinite(v) and y != v:
                    edge = high if max(y, v) > high else low
                    t = (edge - v) / (y - v)
                    if 0 <= t <= 1 and self.x[0] <= u + (x - u) * t <= self.x[1]:
                        run.append((u + (x - u) * t, edge))
                if not here and there:
                    self.path(run, cls)
                    run = []
            if here:
                run.append((x, y))
        self.path(run, cls)

    def under(self, f: Callable[[float], float], a: float, b: float, cls: str = "wash ka") -> None:
        """What is between the graph of `f` and the axis, from `a` to `b`."""
        steps = [a + (b - a) * k / 60 for k in range(61)]
        self.path([(a, 0), *((t, f(t)) for t in steps), (b, 0)], cls, close=True)


def small(x: Point = (-3, 3), y: Point | None = None, h: float | None = None, pad: float = 5) -> Plane:
    """One of four drawings to choose from: four wide, three high."""
    if y is None:
        middle = (x[1] - x[0]) * 0.75 / 2
        y = (-middle, middle)
    return Plane(x, y, SMALL, h, pad)


# --------------------------------------------------------------------------------------------- #
# Questions
# --------------------------------------------------------------------------------------------- #


def choose(
    rng: random.Random, ask: str, svg: str, right: str, wrong: Sequence[str], why: str, **facts: Any
) -> Drawing:
    """A drawing and up to four answers in words, no two the same."""
    others = [w for w in dict.fromkeys(wrong) if w != right]
    options = [Option(right, right=True), *(Option(w) for w in others[:3])]
    rng.shuffle(options)
    return Drawing(ask, why, svg, tuple(options), facts)


def among(
    rng: random.Random, ask: str, right: str, wrong: Sequence[str], why: str, svg: str = "", **facts: Any
) -> Drawing:
    """Up to four drawings, one of them the answer; `svg` one more above them, when they are about it."""
    options = [Option(svg=right, right=True), *(Option(svg=w) for w in wrong[:3])]
    rng.shuffle(options)
    return Drawing(ask, why, svg, tuple(options), facts)


def turned(p: Point, angle: float) -> Point:
    c, s = math.cos(angle), math.sin(angle)
    return c * p[0] - s * p[1], s * p[0] + c * p[1]


def polar(r: float, angle: float) -> Point:
    return r * math.cos(angle), r * math.sin(angle)


def said(value: float, digits: int = 2) -> str:
    """A number as the student's language writes it, with a minus sign."""
    return number(value, digits).replace("-", "−")
