"""
Drawings of what a lecture says, whatever its subject (DECISIONS.md D346): its dates on a line of time, a title
and the points under it as the branches of a tree, a point to put under its own title. Made of the facts read
from the lecture's text (`cps.facts`), in its own words, so a course of history or of biology has pictures too;
the answer is where the lecture puts a thing. Nothing here knows any history or biology.

The words are the lecture's, of any length: each is set in lines of a box's width, and what needs more lines
than a phone's screen has room for is not drawn.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

from ..i18n import _
from .sheet import WIDE, Drawing, Sheet

EVENTS_SHOWN = 4  # on the line, beside the one to place
EVENTS_LEAST = 4  # of different years, with the one to place
BRANCHES = 4  # drawn from a title, one of them another title's
ROOTS = 3  # titles to choose from
LINES_MOST = 3  # of a box

_THIN = frozenset("iljtfrI.,;:'’|!()[] ")
_BROAD = frozenset("mwMWŒœ@%—")


def _long(words: str, size: float) -> float:
    """About how wide some words are drawn, in the sheet's points."""
    wide = sum(0.31 if c in _THIN else 0.9 if c in _BROAD else 0.69 if c.isupper() else 0.56 for c in words)
    return wide * size


def lines(words: str, wide: float, size: float, most: int = LINES_MOST) -> list[str] | None:
    """Words set in lines of `wide` points; None when they need more than `most`."""
    out: list[str] = []
    for word in words.split():
        if _long(word, size) > wide:
            return None
        if out and _long(f"{out[-1]} {word}", size) <= wide:
            out[-1] += f" {word}"
        else:
            out.append(word)
    return out if 0 < len(out) <= most else None


def _set(sheet: Sheet, said: Sequence[str], x: float, y: float, size: float, step: float, **how: str) -> None:
    """Lines of words around the height `y`."""
    top = y - step * (len(said) - 1) / 2
    for k, line in enumerate(said):
        sheet.text((x, top + k * step), line, size, how.get("cls", "in"), how.get("anchor", "middle"))


# --------------------------------------------------------------------------------------------- #
# When
# --------------------------------------------------------------------------------------------- #


def on_time(asked: tuple[int, str], events: Sequence[tuple[int, str]], rng: random.Random) -> Drawing | None:
    """A line of time with some events of a lecture, and one more to put in its place: before, between, after."""
    year, what = asked
    size, step, at = 14.0, 18.0, 62.0
    room = WIDE - at - 24
    of_year: dict[int, list[str]] = {}
    for when, said in events:
        if when != year and said != what and lines(said, room, size) is not None:
            of_year.setdefault(when, []).append(said)
    if len(of_year) < EVENTS_LEAST - 1:
        return None
    # The nearest years first, or the place is seen from afar; not always the same ones.
    near = sorted(of_year, key=lambda y: abs(y - year) * rng.uniform(0.6, 1.4))
    years = sorted(near[:EVENTS_SHOWN])
    shown = [(y, rng.choice(of_year[y])) for y in years]
    place = sum(y < year for y in years)

    gap, sheet = 30.0, Sheet(WIDE, 0)
    y, marks = 6.0, []
    for k in range(len(shown) + 1):
        marks.append(("gap", k, y + gap / 2))
        y += gap
        if k < len(shown):
            high = len(lines(shown[k][1], room, size) or [""]) * step + 8
            marks.append(("event", k, y + high / 2))
            y += high
    sheet.h = y + 6
    sheet.line((at, 8), (at, sheet.h - 8), "ln km")
    for what_, k, mid in marks:
        if what_ == "event":
            when, said_ = shown[k]
            sheet.dot((at, mid), "fl ka", 5)
            sheet.text((at - 14, mid), str(when), 15, "", "end")
            _set(sheet, lines(said_, room, size) or [], at + 16, mid, size, step, cls="", anchor="start")
            continue
        named = (
            _("before {year}", year=years[0])
            if k == 0
            else _("after {year}", year=years[-1])
            if k == len(years)
            else _("between {a} and {b}", a=years[k - 1], b=years[k])
        )
        with sheet.spot(k == place, named):
            sheet.box(0, mid - gap / 2, WIDE, gap, "touch")
            sheet.box(at + 14, mid - 10, room - 6, 20, "node slot", 10)
            sheet.dot((at, mid), "node", 6)
    with sheet.after():
        mid = next(m for kind, k, m in marks if kind == "gap" and k == place)
        sheet.text((at - 14, mid), str(year), 15, "kb", "end")
    return Drawing(
        _("Tap where it goes on the line of time: “{event}”", event=what),
        _("{year}: {event}.", year=year, event=what.rstrip(".")),
        sheet.svg(_("A line of time, from {a} to {b}", a=years[0], b=years[-1])),
        facts={"year": year, "years": years, "place": place},
    )


# --------------------------------------------------------------------------------------------- #
# Under which title
# --------------------------------------------------------------------------------------------- #


def branches(
    title: str, points: Sequence[str], stranger: str, its_title: str, rng: random.Random
) -> Drawing | None:
    """A title and some of the points under it, one of them another title's: the branch to cut."""
    size, step, left = 14.0, 18.0, 34.0
    room = WIDE - left - 24
    own = [p for p in points if lines(p, room, size) is not None]
    head = lines(title, WIDE - 28, 15)
    if head is None or lines(stranger, room, size) is None or len(own) < BRANCHES - 1:
        return None
    drawn = [(p, False) for p in rng.sample(own, BRANCHES - 1)] + [(stranger, True)]
    rng.shuffle(drawn)
    sheet = Sheet(WIDE, 0)
    high = len(head) * 19 + 16
    tops, y = [], high + 14.0
    for point, _odd in drawn:
        tall = len(lines(point, room, size) or [""]) * step + 14
        tops.append((y, tall))
        y += tall + 10
    sheet.h = y - 6
    trunk = 14.0
    sheet.line((trunk, high - 2), (trunk, tops[-1][0] + tops[-1][1] / 2), "ln ka")
    sheet.box(2, 2, WIDE - 4, high - 4, "node ka-edge", 10)
    _set(sheet, head, WIDE / 2, high / 2, 15, 19)
    for (point, odd), (top, tall) in zip(drawn, tops, strict=True):
        mid = top + tall / 2
        sheet.line((trunk, mid), (left, mid), "ln ka")
        with sheet.spot(odd, point):
            sheet.box(left, top, WIDE - left - 2, tall, "node", 10)
            _set(sheet, lines(point, room, size) or [], left + 12, mid, size, step, anchor="start")
    return Drawing(
        _("One of these is not under “{title}” in your lecture. Which one?", title=title),
        _("“{point}” is under “{title}”.", point=stranger, title=its_title),
        sheet.svg(_("“{title}” and four branches", title=title)),
        facts={"stranger": stranger, "drawn": [p for p, _odd in drawn]},
    )


def roots(
    point: str,
    title: str,
    others: Sequence[tuple[str, Sequence[str]]],
    mine: Sequence[str],
    rng: random.Random,
) -> Drawing | None:
    """A point to put under its title, among other titles of the same course, each with two of its own."""
    size, step = 13.0, 17.0
    room = WIDE - 40

    def beside(points: Sequence[str]) -> list[str]:
        fit = [p for p in points if p != point and lines(p, room, size, 2) is not None]
        return rng.sample(fit, min(2, len(fit)))

    trees = [
        (t, beside(points)) for t, points in others if t != title and lines(t, WIDE - 28, 15) is not None
    ]
    trees = [(t, shown) for t, shown in trees if len(shown) == 2][: ROOTS - 1]
    own = beside(mine)
    if len(trees) < ROOTS - 1 or len(own) < 2 or lines(title, WIDE - 28, 15) is None:
        return None
    drawn = [(title, own, True), *((t, shown, False) for t, shown in trees)]
    rng.shuffle(drawn)
    sheet, y = Sheet(WIDE, 0), 2.0
    for name, shown, right in drawn:
        head = lines(name, WIDE - 28, 15) or []
        under = [lines(p, room, size, 2) or [] for p in shown]
        tall = 12 + 19 * len(head) + sum(step * len(p) + 5 for p in under) + 8
        with sheet.spot(right, name):
            sheet.box(2, y, WIDE - 4, tall, "node", 10)
            _set(sheet, head, 14, y + 10 + 19 * len(head) / 2, 15, 19, anchor="start")
            at = y + 14 + 19 * len(head)
            for said in under:
                high = step * len(said)
                sheet.dot((19, at + step / 2), "fl ka", 2.6)
                _set(sheet, said, 28, at + high / 2, size, step, anchor="start", cls="in km")
                at += high + 5
        y += tall + 10
    sheet.h = y - 8
    return Drawing(
        _("Where in your lecture is it? “{point}”", point=point),
        _("“{point}” is under “{title}”.", point=point, title=title),
        sheet.svg(_("Three titles, two points under each")),
        facts={"title": title, "titles": [name for name, _shown, _right in drawn]},
    )
