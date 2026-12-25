"""
Lectures the student missed (DECISIONS.md D343): what learning them first buys, and how large a
share of the study time it should take.

The sample semester (`examples/sample-semester.ics`, six courses, exams at the end of January),
planned by the product (the assistant on FSRS-6, Sundays off) from its first day and followed as
planned, each self-test recalled as the plan expects, until the student says that they missed the
last lectures of one course. Each course in turn, its last 5 or 10 classes missed, said on one of
three days: in November with a month of lectures still to come, on the Saturday the lectures end, and
in January, ten days before the first exam; at 15 hours a week and at 10.

What is compared, for the same student:

- "as followed": the plan before D343, which takes those lectures for seen and goes on testing them.
  The student has nothing to recall, so the first self-test left of each week is counted as the time
  they learn it, which is generous to that plan; a week with none left is never learned.
- one study block in 1, 2, 3 or 4 for catching up, while there is time for it (`CATCH_UP_EVERY`; the
  product's is 2).

What the student would recall on exam day, by the memory model: the weeks missed; the whole course;
every course together, and the lowest; how many of the 66 weeks are at 90 % or more. Beside it, the
missed weeks never learned, the days until the last of the others is, and the blocks of exam practice
planned, over the six exams. Means over the six courses.

    python benchmarks/missed_lectures.py
    python benchmarks/missed_lectures.py --courses   # each course on its own

Deterministic: one run, every review assumed to succeed, recall the model's estimate with average
weights; no student was measured.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps import service  # noqa: E402
from cps.memory import FSRS_6, Grade, MemoryState  # noqa: E402

BEGUN = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
SAID = {
    "23 Nov": datetime(2026, 11, 23, 6, 0, tzinfo=UTC),
    "19 Dec": datetime(2026, 12, 19, 8, 0, tzinfo=UTC),
    "15 Jan": datetime(2027, 1, 15, 7, 0, tzinfo=UTC),
}
MISSED = (5, 10)
HOURS = (15.0, 10.0)
SHARES = {"1 in 1": 1, "1 in 2": 2, "1 in 3": 3, "1 in 4": 4}
REVIEWS = ("review", "first review")


def followed(hours: float) -> dict[str, service.Subscription]:
    """The plan followed from the semester's first day to each of the days it is said on."""
    ics = (ROOT / "examples" / "sample-semester.ics").read_bytes()
    plan = service.start_subscription(tz="Europe/Paris", ics=ics, now=BEGUN)
    plan = service.revise_subscription(plan, preferences={"weekly_hours": hours}, now=BEGUN)
    now, out = BEGUN, {}
    for name, day in SAID.items():
        while now < day:
            now = min(now + timedelta(days=7), day)
            report = service.PlanReport.from_dict(plan.plan)
            said = {
                service.session_id(s): "most" if s.kind in REVIEWS else "done"
                for s in report.history + report.sessions
                if datetime.fromisoformat(s.end) <= now
            }
            plan = replace(plan, outcomes={**said, **plan.outcomes})
            plan = service.refresh_subscription(plan, now=now, reread=False)
        out[name] = plan
    return out


def recalled(plan: service.PlanReport, missed: set[str], now: datetime) -> dict[str, float]:
    """Each week's recall on its exam's day: by the plan's own reviews, a missed week known only
    from the first session on it after `now`."""
    after = service._days_after(plan.settings.start, now.astimezone(service._zone(plan.settings.tz)))
    out = {}
    for spec in plan.specs:
        memory, last = MemoryState(spec["stability"], spec["difficulty"]), spec["last_review_day"]
        known = spec["name"] not in missed
        for s in sorted(plan.history + plan.sessions, key=lambda x: x.start_day):
            if s.topic != spec["name"] or s.kind not in (*REVIEWS, "learn"):
                continue
            if not known:
                if s.start_day <= after:
                    continue
                if s.kind == "learn" and spec.get("available_day", 0.0) > s.start_day + 0.07:
                    continue  # not the last of the sessions it takes
                known, last = True, s.start_day + 90 / 1440
            elif s.kind in REVIEWS:
                memory, last = FSRS_6.review(memory, max(s.start_day - last, 0.0), Grade.GOOD), s.start_day
        out[spec["name"]] = (
            FSRS_6.retrievability(max(spec["exam_day"] - last, 0.0), memory.stability) if known else 0.0
        )
    return out


def measure(plan: service.PlanReport, course: str, missed: set[str], now: datetime) -> dict[str, float]:
    recall = recalled(plan, missed, now)
    of = {s["name"]: s["subject"] for s in plan.specs}
    courses = {c: mean(r for n, r in recall.items() if of[n] == c) for c in set(of.values())}
    learnt = [
        max(
            (s.start_day for s in plan.sessions if s.topic == name and s.kind == "learn"),
            default=min((s.start_day for s in plan.sessions if s.topic == name), default=None),
        )
        for name in missed
        if recall[name] > 0
    ]
    after = service._days_after(plan.settings.start, now.astimezone(service._zone(plan.settings.tz)))
    return {
        "missed": mean(recall[n] for n in missed),
        "week_mean": courses[course],
        "all": mean(recall.values()),
        "lowest": min(courses.values()),
        "at_90": float(sum(r >= 0.9 for r in recall.values())),
        "never": float(sum(recall[n] == 0 for n in missed)),
        "days": max((d - after for d in learnt if d is not None), default=0.0),
        "practice": float(sum(s.kind == "practice" for s in plan.sessions)),
    }


def run() -> list[dict]:
    rows = []
    kept = service.CATCH_UP_EVERY
    try:
        for hours in HOURS:
            for day, base in followed(hours).items():
                now = SAID[day]
                before = service.PlanReport.from_dict(base.plan)
                for n in MISSED:
                    for index, course in enumerate(service.topic_courses(base)):
                        view = service.missed_view(base, index, now)
                        assert view is not None
                        weeks = (*view["weeks"], *view["earlier"])
                        last = [x["at"] for w in weeks for x in reversed(w["lectures"])][:n]
                        missed = {
                            s["name"]
                            for s in before.specs
                            if s["subject"] == course and set(s.get("lectures", ())) & set(last)
                        }
                        where = {"hours": hours, "day": day, "n": n, "course": course}
                        rows.append({**where, "plan": "as followed", **measure(before, course, missed, now)})
                        for name, every in SHARES.items():
                            service.CATCH_UP_EVERY = every
                            told = service.set_missed(base, index, last, now=now)
                            plan = service.PlanReport.from_dict(told.plan)
                            rows.append({**where, "plan": name, **measure(plan, course, missed, now)})
                        service.CATCH_UP_EVERY = kept
    finally:
        service.CATCH_UP_EVERY = kept
    return rows


def main() -> None:
    rows = run()
    head = f"{'plan':<12}{'missed':>8}{'course':>8}{'all':>8}{'lowest':>8}{'at 90 %':>9}{'never':>7}"
    head += f"{'days':>6}{'practice':>10}"
    keys = ("missed", "week_mean", "all", "lowest", "at_90", "never", "days", "practice")
    if "--courses" in sys.argv:
        for r in rows:
            print(
                f"{r['hours']:.0f} h  {r['day']}  {r['n']:>2}  {r['course']:<26}{r['plan']:<12}"
                f"missed {r['missed']:>4.0%}  course {r['week_mean']:>4.0%}  all {r['all']:.1%}  "
                f"never {r['never']:.0f}  days {r['days']:>2.0f}  practice {r['practice']:.0f}"
            )
        return
    for hours in HOURS:
        for day in SAID:
            for n in MISSED:
                print(f"\n{hours:.0f} hours a week, the last {n} lectures of a course missed, said on {day}")
                print(head)
                for plan in ("as followed", *SHARES):
                    mine = [
                        r for r in rows if (r["hours"], r["day"], r["n"], r["plan"]) == (hours, day, n, plan)
                    ]
                    v = {k: mean(r[k] for r in mine) for k in keys}
                    print(
                        f"{plan:<12}{v['missed']:>8.1%}{v['week_mean']:>8.1%}{v['all']:>8.1%}"
                        f"{v['lowest']:>8.1%}{v['at_90']:>9.1f}{v['never']:>7.1f}{v['days']:>6.1f}"
                        f"{v['practice']:>10.1f}"
                    )


if __name__ == "__main__":
    main()
