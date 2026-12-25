"""
A student who starts once the lectures are over (DECISIONS.md D344): what their plan goes over before the
exams, and what it promises, with what was taught before it as one topic a course, as it was, and as its
weeks, as it is.

The sample semester (`examples/sample-semester.ics`, six courses, 66 weeks of lectures between them, exams
from 25 January), planned by the product (the assistant on FSRS-6) for a student who starts on one of four
days: in November, on the Saturday the lectures end, on 25 December and on 5 January; at 15 hours a week, the
app's own, and at 10; every course known as the setting up takes it to be.

- "one topic": the plan before D344. Every week behind the start was one topic, brought back when it faded:
  a course of eleven weeks had two or three self-tests, and the plan said what one topic recalled two or
  three times would keep.
- "a week each": its weeks, one to a session.
- "two weeks": the plan now, two of its weeks to a session of an hour and a half.

For each: the self-tests planned; how many of the weeks taught before the start none of them goes over; what
the plan said its student would recall on exam day (the mean of the courses'); and what they would, were a
session on two weeks of lectures at most: of the one topic, the first two, then the next two (`_reviews`
counts them so for a student who had such a plan).

    python benchmarks/late_start.py
    python benchmarks/late_start.py --courses   # each course on its own, begun on 25 December
    python benchmarks/late_start.py --paces     # the first plan's paces, and "Intense" as it was (AUDIT 284)

Deterministic: one run, every self-test planned done and recalled, recall the model's estimate with average
weights; no student was measured. That a session goes over two weeks of lectures and no more is a choice (45
minutes each, the shortest self-test there is, D48), not a measure.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps import service  # noqa: E402

BEGUN = {
    "4 Nov": datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
    "19 Dec": datetime(2026, 12, 19, 8, 0, tzinfo=UTC),
    "25 Dec": datetime(2026, 12, 25, 13, 0, tzinfo=UTC),
    "5 Jan": datetime(2027, 1, 5, 8, 0, tzinfo=UTC),
}
HOURS = (15.0, 10.0)
by_weeks = service._topics


def lump(report, specs, model=service.FSRS_4_5) -> list[dict]:
    """The topics as they were: what is behind the plan's start as one of each course."""
    out: list[dict] = []
    whole: dict[str, dict] = {}
    for topic in by_weeks(report, specs, model):
        if not topic.get("behind"):
            out.append(topic)
        elif topic["subject"] in whole:
            whole[topic["subject"]]["weeks"] += topic["weeks"]
        else:
            label = f"taught before {report.start:%d %b}"
            one = {k: v for k, v in topic.items() if k not in ("behind", "taught_day", "lectures")}
            whole[topic["subject"]] = {**one, "name": f"{topic['subject']} · {label}", "topic": label}
            out.append(whole[topic["subject"]])
    return out


WAYS = {"one topic": (lump, 2), "a week each": (by_weeks, 1), "two weeks": (by_weeks, 2)}


@contextmanager
def topics(way: str) -> Iterator[None]:
    kept = service._topics, service.WEEKS_A_SESSION
    service._topics, service.WEEKS_A_SESSION = WAYS[way]
    try:
        yield
    finally:
        service._topics, service.WEEKS_A_SESSION = kept


def plan(now: datetime, hours: float, way: str) -> service.PlanReport:
    ics = (ROOT / "examples" / "sample-semester.ics").read_bytes()
    with topics(way):
        sub = service.start_subscription(tz="Europe/Paris", ics=ics, now=now)
        sub = service.revise_subscription(sub, preferences={"weekly_hours": hours}, now=now)
    return service.PlanReport.from_dict(sub.plan)


def recall(specs: list[dict], sessions, course: str, model) -> float:
    """A course's recall on its exam's day once these sessions are done and recalled."""
    members = [s for s in specs if s["subject"] == course]
    exam = members[0]["exam_day"]
    before = [s for s in sessions if s.start_day < exam]
    return 100 * service._recall_at_exam(members, service._replay(specs, before, model), model)


def measured(made: service.PlanReport, weeks: list[dict]) -> dict[str, dict]:
    """By course: the self-tests, the weeks behind the start none goes over, what the plan said, and what
    its student would recall by the topics of `weeks`, the plan's as they are now."""
    model = service.model_of(made.settings)
    out = {}
    for subject in made.subjects:
        course = subject.name
        ours = [s for s in made.sessions if s.subject == course]
        gone_over = service._week_counts(course, (name for _s, name in service._reviews(weeks, ours)))
        behind = [
            week
            for s in weeks
            if s["subject"] == course and s.get("behind")
            for week in service._weeks_named(course, s["name"])
        ]
        out[course] = {
            "tests": sum("review" in s.kind for s in ours),
            "never": sum(week not in gone_over for week in behind),
            "behind": len(behind),
            "said": recall(list(made.specs), made.sessions, course, model),
            "known": recall(weeks, made.sessions, course, model),
        }
    return out


def row(found: dict[str, dict]) -> str:
    rows = found.values()
    never, behind = sum(r["never"] for r in rows), sum(r["behind"] for r in rows)
    return (
        f"{sum(r['tests'] for r in rows):>10}  {f'{never} of {behind}':>12}"
        f"  {mean(r['said'] for r in rows):>6.0f} %  {mean(r['known'] for r in rows):>6.0f} %"
    )


def begun(now: datetime, hours: float) -> dict[str, dict[str, dict]]:
    """What each way gives, by course: the one topic's self-tests counted on the weeks the plan has now."""
    made = {way: plan(now, hours, way) for way in WAYS}
    return {
        way: measured(one, list(made["two weeks" if way == "one topic" else way].specs))
        for way, one in made.items()
    }


def paces() -> None:
    """The weeks of lectures behind the start that no self-test goes over, and what the plan says its
    student would recall, at each pace of the first plan; with "Intense" as it was, in two's hours."""
    ics = (ROOT / "examples" / "sample-semester.ics").read_bytes()
    print(f"{'begun':>8}  {'':>28}  {head_of_paces}")
    for day, moment in {**BEGUN, "11 Jan": datetime(2027, 1, 11, 8, 0, tzinfo=UTC)}.items():
        sub = service.start_subscription(tz="Europe/Paris", ics=ics, now=moment)
        was = service.revise_subscription(sub, blocks_per_day=3, now=moment)
        tried = [("three a day, 15 hours a week", was)]
        tried += [
            (
                f"{name}, {service._pace_hours(sub, a_day):.0f} hours a week",
                service.set_pace(sub, key, moment),
            )
            for key, name, a_day in service.PACES
        ]
        for k, (way, made) in enumerate(tried):
            found = service.PlanReport.from_dict(made.plan)
            paths = [service.exam_path(made, x.name, moment) for x in found.subjects]
            left = sum(p["left"]["weeks"] for p in paths if p["left"])
            said = sorted(p["planned"] for p in paths)
            recalled = f"{said[0]} to {said[-1]} %"
            print(f"{'' if k else day:>8}  {way:>28}  {len(found.sessions):>8}  {left:>12}  {recalled:>12}")


head_of_paces = f"{'sessions':>8}  {'never tested':>12}  {'said':>12}"


def main() -> None:
    if "--paces" in sys.argv:
        paces()
        return
    head = f"{'self-tests':>10}  {'never tested':>12}  {'said':>8}  {'known':>8}"
    if "--courses" in sys.argv:
        for hours in HOURS:
            print(f"\nBegun on 25 December, {hours:.0f} hours a week\n{'':>26}  {'':>11}  {head}")
            found = begun(BEGUN["25 Dec"], hours)
            for course in found["two weeks"]:
                for k, way in enumerate(WAYS):
                    print(f"{'' if k else course:>26}  {way:>11}  {row({course: found[way][course]})}")
        return
    for hours in HOURS:
        print(f"\n{hours:.0f} hours a week\n{'begun':>8}  {'':>11}  {head}")
        for day, moment in BEGUN.items():
            found = begun(moment, hours)
            for k, way in enumerate(WAYS):
                print(f"{'' if k else day:>8}  {way:>11}  {row(found[way])}")


if __name__ == "__main__":
    main()
