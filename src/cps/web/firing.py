"""
A neuron that fires as much as was recalled (DECISIONS.md D306, D330): the picture on each
answer to "How much could you recall?", and what the answer did.

Spark is the signal one neuron passes to the next, so an answer is a neuron: asleep, in
pencil, when nothing came back; more of its arms in ink the more did; all of them for
everything. One cell grown once and drawn with a pen (`benchmarks/neuron_ink.py`), kept as
a strip of pictures with one arm more in ink each time, by day and by night
(`static/neuron/`); the stylesheet shows the one the class names (`.nrn`).

Rejected: a drop that fills (the owner: "it shouldn't look like a drop of water"), and a
cell put together from arcs and discs (D306's own: "geometric shapes nested and stacked").
"""

from __future__ import annotations

from markupsafe import Markup

FULL = 6  # its arms
STRIP = (0, 1, 2, 3, 4, FULL)  # how many are in ink in each picture of a strip, from the left
# How much of it fires for each answer: a self-test's (D25), then the others'.
LEVELS = {"forgot": 0, "some": 2, "most": 4, "all": FULL, "struggled": 3, "done": FULL}


def neuron(level: int | str, large: bool = False) -> Markup:
    """The neuron with `level` of its arms lit (0 to 6), or as an answer lights it; `large` when alone."""
    lit = LEVELS[level] if isinstance(level, str) else level
    shown = max((n for n in STRIP if n <= lit), default=0)
    return Markup(f'<i class="nrn nrn-{shown}{" nrn-large" if large else ""}" aria-hidden="true"></i>')
