"""
The week set on the calendar before the plan is made round it (DECISIONS.md D414). The owner: "maybe you
should let the user enter a planning mode in which they set all commitments they have that week and after
they fill it the plan is shaped around those". What must hold: each commitment is saved as it is put in,
and not one session moves until the student says so; then the plan is made round all of it, and can be
taken back; nobody is left with a plan that ignores what they put in, whichever way they leave.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = (ROOT / "examples" / "sample-semester.ics").read_bytes()
FIRST = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 2, 6, 0, tzinfo=UTC)  # a Monday, 07:00 in Paris
ALGEBRA = ("2026-11-05T16:00+01:00", "Algebra 3, Grp: TD ., Salle: Salle 2")  # Thu 16:00-17:30
SPORT = {"label": "Tennis", "kind": "training", "weekday": None, "date": "2026-11-03"}


@pytest.fixture(scope="module")
def plan():
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=FIRST)
    return service.refresh_subscription(sub, now=NOW, reread=False)


@pytest.fixture
def clock():
    return {"now": NOW}


@pytest.fixture
def web(tmp_path, clock):
    config = Config(store=tmp_path / "s.sqlite", clock=lambda: clock["now"], background=False)
    with TestClient(create_app(config), follow_redirects=False) as client:
        client.root = tmp_path / "s.sqlite"
        yield client


def _report(sub: service.Subscription) -> service.PlanReport:
    return service.PlanReport.from_dict(sub.plan)


def _places(sub: service.Subscription) -> list[tuple[str, str]]:
    return [(s.title, s.start) for s in _report(sub).sessions]


def _over(sub: service.Subscription) -> list[dict]:
    """A busy time on each of the coming week's sessions."""
    week = [s for s in _report(sub).sessions if NOW < datetime.fromisoformat(s.start) < NOW + timedelta(7)]
    assert len(week) > 3
    return [
        {
            **SPORT,
            "date": s.start[:10],
            "start": s.start[11:16],
            "end": s.end[11:16] if s.end[11:13] > "00" else "24:00",
        }
        for s in week
    ]


def _clashes(sub: service.Subscription) -> int:
    busy = [(f"{r['date']}T{r['start']}", f"{r['date']}T{r['end']}") for r in sub.busy_rows if r.get("date")]
    return sum(
        s.start[:16] < end and start < s.end[:16] for s in _report(sub).sessions for start, end in busy
    )


def test_nothing_moves_while_the_week_is_set_and_then_the_plan_is_made_round_it(plan):
    rows = _over(plan)
    with service.plan_waits():
        put = service.revise_subscription(plan, busy_rows=rows, now=NOW, strict=False)
    assert _places(put) == _places(plan) and _clashes(put) == len(rows)
    assert service.waits(put) and not service.waits(plan)
    assert len(put.busy_rows) == len(rows)  # saved, not a draft
    made = service.plan_again(put, now=NOW)
    assert not service.waits(made) and _clashes(made) == 0
    assert service.sessions_moved(put, made, NOW) >= len(rows)
    assert service.sessions_moved(plan, plan, NOW) == 0


def test_the_calendar_changes_under_the_plan_that_waits(plan):
    with service.plan_waits():
        put = service.move_class(plan, *ALGEBRA, "2026-11-06T18:00", now=NOW)
        put = service.change_routine(
            put, {"on": "2026-11-04", "lunch": "free", "lunch_start": "14:00", "lunch_end": "15:00"}, now=NOW
        )
    assert _places(put) == _places(plan)
    there = {(e.source, e.start[:16]) for e in _report(put).events}
    assert ("calendar", "2026-11-06T18:00") in there and ("calendar", ALGEBRA[0][:16]) not in there
    assert ("lunch", "2026-11-04T14:00") in there
    # Every class and lunch up to the plan's last day, as before: not only the calendar's first weeks.
    assert max(e.start for e in _report(put).events) == max(e.start for e in _report(plan).events)


def test_an_exam_moved_is_drawn_where_it_was_put():
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Chemistry", "2026-11-20 09:00", familiarity=3)],
        start=NOW.date(),
        tz="Europe/Paris",
        ics=SEMESTER,
        engine="assistant",
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    with service.plan_waits():
        put = service.move_exam(sub, "Chemistry", "2026-11-21T10:00", now=NOW)
    assert _places(put) == _places(sub)
    shown = service.calendar_view(put, NOW.date(), 28, NOW)["items"]
    assert [(x["day"], x["start"]) for x in shown if x["kind"] == "exam"] == [(19, 600)]


def test_any_other_change_makes_the_whole_plan(plan):
    with service.plan_waits():
        put = service.revise_subscription(
            service.stay_put(plan, NOW), busy_rows=_over(plan), now=NOW, strict=False
        )
    for after in (
        service.revise_subscription(put, preferences={"weekly_hours": 14.0}, now=NOW),
        service.refresh_subscription(put, now=NOW + timedelta(hours=1), reread=False),
    ):
        assert not service.waits(after) and not service.stays(after, NOW) and _clashes(after) == 0


@pytest.mark.parametrize(
    ("at", "asks"),
    [
        ((2026, 10, 31, 12), False),  # Saturday
        ((2026, 11, 1, 12), False),  # Sunday at one in the afternoon
        ((2026, 11, 1, 17), True),  # and at six in the evening
        ((2026, 11, 2, 7), True),
        ((2026, 11, 3, 20), True),
        ((2026, 11, 4, 7), False),  # Wednesday: the week is under way
    ],
)
def test_today_asks_as_a_week_begins(plan, at, asks):
    now = datetime(*at, tzinfo=UTC)
    assert service.week_ask(plan, now) is asks


def test_it_asks_once_a_week(plan):
    sunday = datetime(2026, 11, 1, 18, tzinfo=UTC)
    answered = service.week_is_set(plan, sunday)
    assert not any(service.week_ask(answered, sunday + timedelta(days=k)) for k in range(7))
    assert service.week_ask(answered, sunday + timedelta(days=7))
    with service.plan_waits():  # begun on the calendar is answered too
        put = service.revise_subscription(plan, busy_rows=_over(plan), now=NOW, strict=False)
    assert not service.week_ask(put, NOW)
    first = replace(plan, options={**plan.options, "first_run": {"step": "plan"}})
    assert service.week_ask(plan, NOW) and not service.week_ask(first, NOW)


def _saved(web, plan) -> str:
    service.save_subscription(web.root, plan)
    return f"/p/{plan.token}"


def _put(web, page: str, rows: list[dict], waits: bool = True) -> dict:
    answer = web.post(f"{page}/activities?start=2026-11-02&days=7{'&waits=1' * waits}", json=rows)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _study(view: dict) -> set[str]:
    return {x["id"] for x in view["items"] if x["kind"] == "study"}


def test_the_calendar_saves_each_change_and_makes_the_plan_when_told(web, plan):
    page, rows = _saved(web, plan), _over(plan)
    before = web.get(f"{page}/calendar.json?start=2026-11-02&days=7").json()
    assert before["waits"] is False
    for n in range(1, len(rows) + 1):
        put = _put(web, page, rows[:n])
        assert put["waits"] is True and put["undo"] and _study(put) == _study(before)
    kept = service.load_subscription(web.root, plan.token)
    assert len(kept.busy_rows) == len(rows)
    made = web.post(f"{page}/again.json?start=2026-11-02&days=7", json={"week": True}).json()
    assert made["waits"] is False and made["moved"] >= len(rows) and not _study(made) & _study(before)
    # Taken back: the week as it was put in, its plan waiting again; then all of it, as before.
    back = web.post(f"{page}/undo.json?start=2026-11-02&days=7", json={}).json()
    assert back["waits"] is True and _study(back) == _study(before) and len(back["activities"]) == len(rows)
    out = web.post(f"{page}/week/back.json?start=2026-11-02&days=7", json={}).json()
    assert out["waits"] is False and out["activities"] == [] and _study(out) == _study(before)
    assert service.load_subscription(web.root, plan.token).to_dict()["plan"] == plan.to_dict()["plan"]


def test_leaving_makes_the_plan_whichever_the_way(web, plan, clock):
    page, rows = _saved(web, plan), _over(plan)
    # Nothing changed: out as in, and nothing to go back to is no fault.
    assert web.post(f"{page}/week/back.json", json={}).status_code == 200
    # Today asked for ahead of a tap, as the calendar does meanwhile: nothing is made, and it is not kept.
    _put(web, page, rows)
    ahead = web.get(page, headers={"X-Ahead": "1"})
    assert "x-page" not in ahead.headers and service.waits(service.load_subscription(web.root, plan.token))
    # Today opened, a minute later.
    assert web.get(page).headers["x-changed"] == "1"
    there = service.load_subscription(web.root, plan.token)
    assert not service.waits(there) and _clashes(there) == 0
    # A calendar app's reading, and the reminders' round, once the student has been away for a while.
    service.save_subscription(web.root, plan)
    _put(web, page, rows)
    web.get(f"/feed/{plan.token}.ics")
    assert service.waits(service.load_subscription(web.root, plan.token))  # they may be at it still
    clock["now"] = NOW + service.WAITS_MOST
    web.get(f"/feed/{plan.token}.ics")
    assert not service.waits(service.load_subscription(web.root, plan.token))


def test_the_calendar_opens_on_it_from_today_and_today_lets_go(web, plan):
    page = _saved(web, plan)
    today = web.get(page).text
    assert f'href="{page}/week?set=1"' in today and f'action="{page}/week/not-now"' in today
    assert 'data-set-week="1"' in web.get(f"{page}/week?set=1").text
    assert "data-set-week" not in web.get(f"{page}/week").text
    assert web.post(f"{page}/week/not-now").status_code == 303
    assert "/week?set=1" not in web.get(page).text
