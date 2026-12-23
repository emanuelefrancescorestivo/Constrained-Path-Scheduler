"""
A neuron that fires as much as was recalled (DECISIONS.md D306): the picture on each
answer to "How much could you recall?", and what the answer did.

Spark is the signal one neuron passes to the next, so an answer is a neuron: asleep
when nothing came back, more of its branches lit the more did, all of them for
everything. Its nucleus is a four-pointed star, as the app's sky has. The geometry is
computed once from the few numbers below; the stylesheet colours it (`.nrn`), for a
card and for the night of the session's page.

Rejected: a drop that fills (the first drawing; the owner: "it shouldn't look like a
drop of water"), and a drawing per answer, which would drift from one another.
"""

from __future__ import annotations

import functools
import math

from markupsafe import Markup

CENTRE = 32.0
# Each branch: its angle, its reach, how much it bends, and its two twigs (the angle off
# the branch, the share of the reach). Uneven on purpose: even ones read as a snowflake.
Branch = tuple[float, float, float, tuple[tuple[float, float], tuple[float, float]]]
BRANCHES: tuple[Branch, ...] = (
    (-118, 28, 2.2, ((-16, 1), (17, 0.84))),
    (-52, 30, -2.4, ((-15, 0.82), (13, 1))),
    (8, 28, 2.0, ((-17, 0.98), (15, 0.8))),
    (62, 29, -2.0, ((-14, 0.8), (14, 1))),
    (122, 29, 2.2, ((-13, 1), (18, 0.8))),
    (186, 29, -2.2, ((-16, 0.8), (13, 1))),
)
FULL = len(BRANCHES)
LIT_FIRST = (1, 4, 2, 5, 0, 3)  # opposite sides in turn, so half a neuron is lit all round
# How much of it fires for each answer: a self-test's (D25), then the others'.
LEVELS = {"forgot": 0, "some": 2, "most": 4, "all": FULL, "struggled": 3, "done": FULL}


def _at(angle: float, reach: float, aside: float = 0.0) -> tuple[float, float]:
    turn = math.radians(angle)
    return (
        CENTRE + math.cos(turn) * reach - math.sin(turn) * aside,
        CENTRE + math.sin(turn) * reach + math.cos(turn) * aside,
    )


def _xy(point: tuple[float, float]) -> str:
    return " ".join(f"{v:.1f}".removesuffix(".0") for v in point)


def _cell(neck: float = 14.5, half: float = 1.35, waist: float = 6.4) -> str:
    """The cell's body: it narrows into each branch and curves in between them."""
    path = ""
    for i, (angle, _reach, bend, _twigs) in enumerate(BRANCHES):
        after, _, its_bend, _ = BRANCHES[(i + 1) % FULL]
        between = angle + ((after - angle) % 360) / 2
        start = "M" + _xy(_at(angle, neck, bend * 0.45 - half)) if not i else ""
        path += (
            f"{start}L{_xy(_at(angle, neck, bend * 0.45 + half))}"
            f"Q{_xy(_at(between, waist))} {_xy(_at(after, neck, its_bend * 0.45 - half))}"
        )
    return path + "Z"


def _branch(branch: Branch, lit: bool) -> str:
    angle, reach, bend, twigs = branch
    fork = _xy(_at(angle, 18.5, bend))
    trunk = f"M{_xy(_at(angle, 13.5, bend * 0.45))}Q{_xy(_at(angle, 16, bend * 0.9))} {fork}"
    lines, ends = "", ""
    for off, share in twigs:
        end = _at(angle + off, reach * share)
        lines += f"M{fork}Q{_xy(_at(angle + off * 0.4, reach * share * 0.82))} {_xy(end)}"
        x, y = _xy(end).split()
        ends += f'<circle cx="{x}" cy="{y}" r="{2.1 if share > 0.9 else 1.5}"/>'
    on = " on" if lit else ""
    return f'<g class="nrn-arm{on}"><path d="{trunk}"/><path class="nrn-twig" d="{lines}"/>{ends}</g>'


def _star(reach: float, waist: float = 0.27) -> str:
    points = [_xy(_at(-90 + 45 * i, reach if i % 2 == 0 else reach * waist)) for i in range(8)]
    return f"M{points[0]}" + "".join(f"Q{points[i + 1]} {points[(i + 2) % 8]}" for i in range(0, 8, 2)) + "Z"


@functools.cache
def neuron(level: int | str, extra: str = "") -> Markup:
    """The neuron with `level` of its branches lit (0 to 6), or as an answer lights it."""
    lit = LEVELS[level] if isinstance(level, str) else max(0, min(FULL, level))
    first = set(LIT_FIRST[:lit])
    branches = "".join(_branch(b, i in first) for i, b in enumerate(BRANCHES))
    name = f"nrn nrn-{lit}{' ' + extra if extra else ''}"
    # The branches and the cell are this module's own numbers: nothing here comes from a page.
    return Markup(
        f'<svg class="{name}" viewBox="0 0 64 64" aria-hidden="true" focusable="false">{branches}'
        f'<path class="nrn-cell" d="{_cell()}"/><path class="nrn-core" d="{_star(5 + lit)}"/></svg>'
    )
