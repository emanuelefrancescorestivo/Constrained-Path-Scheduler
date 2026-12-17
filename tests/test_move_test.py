"""
A test moved to when it really is (DECISIONS.md D277). The owner, of a partial exam on the calendar:
"i cant move the quiz to when it actually is". What must hold: a test the student added takes its new
day and hours; a class marked as a test becomes an ordinary class again and the test, of the same kind,
goes to the new time under the class's course; the plan is made again; a time gone or backwards is
refused.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cps import service

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
MORNING = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris, the semester's first Tuesday
ALGEBRA = ("2026-10-01T16:00+02:00", "Algebra 3, Grp: TD ., Salle: Salle 2")  # Thu 16:00-17:30


@pytest.fixture(scope="module")
def plan_now():
    return service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=MORNING)


def _tests(sub: service.Subscription) -> list[tuple[str, str, str]]:
    plan = service.PlanReport.from_dict(sub.plan)
    return [(e.start, e.end, e.source) for e in plan.events if e.source in service.TEST_KINDS]


def test_an_added_test_takes_its_new_day_and_hours(plan_now):
    added = service.add_test(plan_now, "Algebra 3", "2026-10-20", "09:00", until="11:00", now=MORNING)
    at = added.options["lecture_changes"][-1]["at"]
    moved = service.move_test(added, at, "Algebra 3", "2026-10-22", "15:30", "17:00", now=MORNING)
    change = moved.options["lecture_changes"][-1]
    assert (change["at"], change["end"], change["action"]) == (
        "2026-10-22T15:30+02:00",
        "2026-10-22T17:00+02:00",
        "partial",
    )
    assert ("2026-10-22T15:30+02:00", "2026-10-22T17:00+02:00", "partial") in _tests(moved)
    assert not [t for t in _tests(moved) if t[0].startswith("2026-10-20")]
    with pytest.raises(service.InvalidInput, match="ends after"):
        service.move_test(added, at, "Algebra 3", "2026-10-22", "17:00", "15:30", now=MORNING)
    with pytest.raises(service.InvalidInput, match="behind you"):
        service.move_test(added, at, "Algebra 3", "2026-09-28", "15:30", "17:00", now=MORNING)


def test_a_class_marked_as_a_test_hands_the_test_to_its_real_time(plan_now):
    at, summary = ALGEBRA
    marked = service.change_lecture(plan_now, at, summary, "partial", exempt=True, now=MORNING)
    assert (at, "2026-10-01T17:30+02:00", "partial") in _tests(marked)
    moved = service.move_test(
        marked, at, service.lecture_ref(summary), "2026-10-02", "10:00", "12:00", now=MORNING
    )
    plan = service.PlanReport.from_dict(moved.plan)
    assert next(e.source for e in plan.events if e.start == at and e.summary == summary) == "calendar"
    change = moved.options["lecture_changes"][-1]
    assert change == {
        "at": "2026-10-02T10:00+02:00",
        "end": "2026-10-02T12:00+02:00",
        "summary": "Algebra 3",
        "action": "partial",
        "exempt": True,
        "added": True,
    }
    assert ("2026-10-02T10:00+02:00", "2026-10-02T12:00+02:00", "partial") in _tests(moved)
    with pytest.raises(service.InvalidInput, match="not in your plan"):
        service.move_test(plan_now, at, summary, "2026-10-02", "10:00", "12:00", now=MORNING)
