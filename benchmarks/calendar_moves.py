"""
Something moved by hand on the calendar (DECISIONS.md D412): how much of the plan moves with it.

The sample semester (`examples/sample-semester.ics`, six courses), planned by the product as a
new student's plan is made, on the first day of the semester, and followed until NOW, five weeks
in, every session done. Then, one at a time and each from the same plan, every session of the
next two weeks is put at WHERE: some hours earlier or later, on its day and on the next two.
A place the calendar refuses (a class there, the night, a time gone) is left out.

Of the plan's other sessions of those two weeks, how many are at another time afterwards: with
the whole plan made again around the one moved, as before D412, and with the plan kept where it
was. And what keeping it costs: the mean over the courses of the predicted recall on the exam's
day, against the plan made again.

    python benchmarks/calendar_moves.py

Deterministic: one run, every review assumed to succeed; no student was measured.
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps import service  # noqa: E402

FIRST = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 2, 6, 0, tzinfo=UTC)  # the Monday five weeks later, 07:00 in Paris
WHERE = [(day, hours) for day in (0, 1, 2) for hours in (-3, -1, 2, 4)]
NEAR = NOW + timedelta(days=service.STAY_DAYS)


def followed() -> service.Subscription:
    """A new student's plan, NOW, with every session before it done."""
    ics = (ROOT / "examples" / "sample-semester.ics").read_bytes()
    plan = service.start_subscription(tz="Europe/Paris", ics=ics, now=FIRST)
    return service.refresh_subscription(plan, now=NOW, reread=False)


def near(plan: service.Subscription) -> Counter[tuple[str, str]]:
    """Its sessions of the next two weeks."""
    sessions = service.PlanReport.from_dict(plan.plan).sessions
    return Counter((s.title, s.start) for s in sessions if NOW < datetime.fromisoformat(s.start) < NEAR)


def recall(plan: service.Subscription) -> float:
    """The mean, over the courses, of the predicted recall on the exam's day."""
    return mean(s.recall_at_exam for s in service.PlanReport.from_dict(plan.plan).subjects)


def main() -> None:
    plan = followed()
    before = near(plan)
    again: list[int] = []
    kept: list[int] = []
    cost: list[float] = []
    for s in service.PlanReport.from_dict(plan.plan).sessions:
        start = datetime.fromisoformat(s.start)
        if not NOW < start < NEAR:
            continue
        for day, hours in WHERE:
            to = start + timedelta(days=day, hours=hours)
            try:
                moved = service.move_session(plan, service.session_id(s), f"{to:%Y-%m-%dT%H:%M}", now=NOW)
            except service.InvalidInput:
                continue
            whole = service.plan_again(moved, now=NOW)
            others = before - Counter([(s.title, s.start)])
            kept.append(sum((others - near(moved)).values()))
            again.append(sum((others - near(whole)).values()))
            cost.append(100 * (recall(whole) - recall(moved)))
    others = sum(before.values()) - 1
    print(f"{len(kept)} moves of {others + 1} sessions planned in the two weeks from {NOW:%d %B}")
    for what, counts in (("the whole plan made again", again), ("the plan kept where it was", kept)):
        none = sum(1 for n in counts if n == 0)
        print(
            f"  {what}: {mean(counts):.1f} of the {others} others moved too on average, "
            f"at most {max(counts)}; none in {none} moves of {len(counts)}"
        )
    print(
        "  recall on the exams' days lost by keeping it: "
        f"{mean(cost):.2f} points on average, at most {max(cost):.2f}"
    )


if __name__ == "__main__":
    main()
