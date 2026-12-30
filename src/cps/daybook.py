"""The diary of a student's days (DECISIONS.md D381): how long each went to focus, classes, sport, people,
screens and sleep, how the day was by their own word, and what the better days had that the others had not.

Two weeks of days are few, and six things are looked at. So a difference is said only when it is `CLEAR`
standard errors away and at least `WORTH` minutes: on days drawn at random it then says something about one
time in ten (tests/test_daybook.py measures it). What is said is what went together, never what caused what.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from math import sqrt
from statistics import fmean, variance

PARTS = ("sleep", "focus", "classes", "sport", "people", "screens")
# What is asked, in minutes, each answer one tap; the rest is read from the plan and the timer.
ASKED: dict[str, tuple[int, ...]] = {
    "sleep": (300, 360, 420, 480, 540),
    "sport": (0, 30, 60, 90, 120),
    "people": (0, 60, 120, 180, 240),
    "screens": (0, 60, 120, 180, 240),
}
SCORES = (1, 2, 3, 4)  # heavy, so-so, good, great
GOOD = 3  # from here on, a better day
SIDE = 5  # days on each side before they are compared
CLEAR = 2.6  # standard errors
WORTH = 20.0  # minutes


@dataclass(frozen=True)
class Day:
    day: date
    score: int | None = None
    minutes: Mapping[str, float] = field(default_factory=dict)  # a part not known is left out


def means(days: Sequence[Day]) -> dict[str, float]:
    """The mean minutes of each part, over the days that say it."""
    out = {}
    for part in PARTS:
        known = [d.minutes[part] for d in days if part in d.minutes]
        if known:
            out[part] = fmean(known)
    return out


def better(days: Sequence[Day]) -> dict:
    """What the better days had: `more`, the clear differences, the strongest first, as the means on either
    side; or how many days of each kind it still needs (`good`, `other`), 0 and 0 once it compares."""
    good = [d for d in days if d.score is not None and d.score >= GOOD]
    other = [d for d in days if d.score is not None and d.score < GOOD]
    need = {"good": max(0, SIDE - len(good)), "other": max(0, SIDE - len(other))}
    if any(need.values()):
        return {**need, "more": []}
    found = []
    for part in PARTS:
        a, b = ([d.minutes[part] for d in side if part in d.minutes] for side in (good, other))
        if len(a) < SIDE or len(b) < SIDE:
            continue
        apart, spread = fmean(a) - fmean(b), sqrt(variance(a) / len(a) + variance(b) / len(b))
        if abs(apart) >= WORTH and abs(apart) >= CLEAR * spread:
            found.append((abs(apart) / max(spread, 1.0), {"part": part, "good": fmean(a), "other": fmean(b)}))
    return {**need, "more": [f for _strength, f in sorted(found, key=lambda x: -x[0])]}
