"""
The student's trajectory (DECISIONS.md D22, D23): week-by-week series computed from
the plan's sessions with their reports and from the focus sessions logged. Pure
functions; `cps.service` gathers the inputs and the web pages draw the result.

Hours count what was done: planned sessions reported done or hard, and focus
sessions logged, a logged session timed from a planned one counted once, as that
planned session (AUDIT item 47). A week's "kept" share is the planned sessions done among those
already past, so a week in progress is not counted against the student for the days
still to come. Study load (D23) is minutes times perceived effort, and exists only
for logged sessions, the only ones with an effort. A session the timer kept and nobody
said more of (D318) has none, 0: it adds its hours, no load, and is in no average.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import accumulate

from .progress import Session, monday, part_of_day

AVERAGE_WEEKS = 4  # the "your 4-week average" every comparison uses
PARTS = ("morning", "afternoon", "evening")
# How much a self-test recalled, as the student answered (DECISIONS.md D25), on a
# scale from nothing to all.
RECALL_SCORE = {"forgot": 0.0, "some": 1 / 3, "most": 2 / 3, "all": 1.0}


@dataclass(frozen=True)
class Logged:
    """A logged focus session's numbers, as the diary keeps them."""

    start: datetime  # local
    minutes: int
    effort: int  # 1 to 10, 0 when not said (D318)
    progress: int  # 1 to 5, 0 when not said
    course: str
    timed: bool
    checked: bool
    interruptions: int
    sid: str = ""  # the planned session it was timed from, if any (AUDIT item 47)

    @property
    def load(self) -> int:
        return self.minutes * self.effort


@dataclass(frozen=True)
class Week:
    first: date  # the Monday
    current: bool  # the week in progress
    hours: float  # done and logged
    hours_planned: float
    planned_past: int
    done: int
    load: int
    logged: int
    effort: float | None  # mean perceived effort of the logged sessions that said it
    progress: float | None
    answers: int = 0  # self-tests answered with how much was recalled
    recall: int | None = None  # their mean, from nothing (0) to all (100)

    @property
    def kept(self) -> int | None:
        """Planned sessions done among those already past, in percent."""
        return round(100 * self.done / self.planned_past) if self.planned_past else None


def said(values: Iterable[int]) -> float | None:
    """The mean of the answers given, leaving out those not said (0); None without one."""
    given = [v for v in values if v]
    return sum(given) / len(given) if given else None


def _counted(sessions: Sequence[Session]) -> set[str]:
    """The planned sessions confirmed: a logged session timed from one of them is
    already in the hours (AUDIT item 47). Never the empty id."""
    return {s.sid for s in sessions if s.planned and s.confirmed and s.sid}


def mondays(first: date, today: date, weeks: int | None) -> list[date]:
    """The Mondays shown: the last `weeks` up to this one, or all since `first`."""
    last = monday(today)
    start = monday(first) if weeks is None else max(monday(first), last - timedelta(weeks=weeks - 1))
    out = []
    day = start
    while day <= last:
        out.append(day)
        day += timedelta(weeks=1)
    return out


def weekly(
    sessions: Sequence[Session], logged: Sequence[Logged], weeks: Sequence[date], now: datetime
) -> list[Week]:
    out = []
    counted = _counted(sessions)
    for first in weeks:
        end = first + timedelta(days=7)
        planned = [s for s in sessions if s.planned and first <= s.start.date() < end]
        past = [s for s in planned if s.start <= now]
        mine = [x for x in logged if first <= x.start.date() < end]
        answered = [RECALL_SCORE[s.report] for s in past if s.report in RECALL_SCORE]
        minutes = sum(s.minutes for s in planned if s.confirmed) + sum(
            x.minutes for x in mine if x.sid not in counted
        )
        out.append(
            Week(
                first=first,
                current=first <= now.date() < end,
                hours=minutes / 60,
                hours_planned=sum(s.minutes for s in planned) / 60,
                planned_past=len(past),
                done=sum(s.confirmed for s in past),
                load=sum(x.load for x in mine),
                logged=len(mine),
                effort=said(x.effort for x in mine),
                progress=said(x.progress for x in mine),
                answers=len(answered),
                recall=round(100 * sum(answered) / len(answered)) if answered else None,
            )
        )
    return out


def rolling(values: Sequence[float], n: int = AVERAGE_WEEKS) -> list[float]:
    """Each value's trailing mean over at most `n` values, itself included."""
    return [
        sum(values[max(0, i - n + 1) : i + 1]) / len(values[max(0, i - n + 1) : i + 1])
        for i in range(len(values))
    ]


def against_average(weeks: Sequence[Week], field: str) -> tuple[float, float | None]:
    """This week's value and the mean of the `AVERAGE_WEEKS` full weeks before it
    (None when there is no earlier week)."""
    if not weeks:
        return 0.0, None
    now = float(getattr(weeks[-1], field))
    before = [float(getattr(w, field)) for w in weeks[:-1]][-AVERAGE_WEEKS:]
    return now, (sum(before) / len(before) if before else None)


def direction(recent: Sequence[float], earlier: Sequence[float], tolerance: float = 0.1) -> str | None:
    """ "up", "down" or "steady": the mean of `recent` against that of `earlier`,
    steady within `tolerance` (10 %) of it. None without both."""
    if not recent or not earlier:
        return None
    a, b = sum(recent) / len(recent), sum(earlier) / len(earlier)
    if b == 0:
        return "up" if a > 0 else "steady"
    change = (a - b) / b
    return "up" if change > tolerance else "down" if change < -tolerance else "steady"


# D100: the climb on Progress. The hours add up week by week, and a flag marks each
# of these totals passed; the first come close together, so that a student meets one
# in their first week. The totals are a choice, not a result.
MILESTONES = (1, 5, 10, 25, 50, 75, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000)


def climb(hours: Sequence[float]) -> list[float]:
    """The running total of hours, week by week: it only ever goes up."""
    return list(accumulate(max(0.0, h) for h in hours))


def flags(totals: Sequence[float]) -> list[tuple[int, float]]:
    """Each milestone the running total passed, with where it was passed: in weeks
    from the start, 0 to `len(totals)`, between the ends of two weeks in proportion."""
    passed, before = [], 0.0
    for i, total in enumerate(totals):
        for m in MILESTONES:
            if before < m <= total:
                passed.append((m, i + (m - before) / (total - before)))
        before = max(before, total)
    return passed


def next_milestone(total: float) -> int | None:
    """The next milestone after `total`, or None past the last."""
    return next((m for m in MILESTONES if m > total), None)


def by_course(
    sessions: Sequence[Session], logged: Sequence[Logged], first: date, now: datetime, known: Iterable[str]
) -> list[tuple[str, float]]:
    """Hours per course from `first` to now, most first. A logged session names its
    course in the student's words; one that matches no known course (ignoring case)
    is kept under its own name."""
    names = {k.casefold(): k for k in known}
    counted = _counted(sessions)
    hours: dict[str, float] = {}
    for s in sessions:
        if s.planned and s.confirmed and first <= s.start.date() and s.start <= now:
            hours[s.course] = hours.get(s.course, 0.0) + s.minutes / 60
    for x in logged:
        if first <= x.start.date() and x.sid not in counted:
            name = names.get(x.course.strip().casefold(), x.course.strip() or "?")
            hours[name] = hours.get(name, 0.0) + x.minutes / 60
    return sorted(hours.items(), key=lambda kv: (-kv[1], kv[0].casefold()))


def by_part_of_day(sessions: Sequence[Session], first: date, now: datetime) -> list[tuple[str, int, int]]:
    """(part of day, planned sessions done, planned sessions past) from `first`."""
    out = []
    for part in PARTS:
        past = [
            s
            for s in sessions
            if s.planned and first <= s.start.date() and s.start <= now and part_of_day(s.start) == part
        ]
        out.append((part, sum(s.confirmed for s in past), len(past)))
    return out
