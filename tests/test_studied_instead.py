"""
What was studied, where it was studied (DECISIONS.md D370), and lunch day by day (D371).

The owner, after a day of one course where the plan had two others: "the calendar should update and
show the sessions i have worked instead and re-plan accordingly. also, maybe i want to change lunch for
today, or for a week of holidays but there is no option to delete". What must hold: a session timed on a
course of the student's own choosing is counted as the next one the plan has of it, once its minutes are
two thirds of it, those of the same day added up; its old time is free again, a self-test still asks how
much came back, and a tap says it was something else; a session of another course that it took the place
of is planned again; what the plan has nothing of is on the calendar all the same. Lunch changes for a
day, up to another or every day, or goes, and the plan follows.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")

from test_focus_saved import _plan, _sessions, _timed, _web

from cps import service


def _sessions_of(sub: service.Subscription) -> list[service.SessionView]:
    return list(service.PlanReport.from_dict(sub.plan).sessions)


def _begun(session: service.SessionView) -> datetime:
    return datetime.fromisoformat(session.start).astimezone(UTC)


def _taught(sub: service.Subscription) -> tuple[service.SessionView, datetime]:
    """The first self-test of the plan, and an hour free the day before it, its lectures given."""
    first = next(s for s in _sessions_of(sub) if s.kind in ("review", "first review"))
    return first, _begun(first) - timedelta(hours=3)


def test_a_course_of_one_s_own_choosing_is_the_plan_s_next_session_of_it(tmp_path):
    sub = _plan(tmp_path)
    ahead, at = _taught(sub)
    sid = service.session_id(ahead)
    length = (datetime.fromisoformat(ahead.end) - datetime.fromisoformat(ahead.start)).seconds // 60
    with _web(tmp_path) as web:
        web.clock["now"] = at
        _timed(web, sub.token, length)
        now = web.clock["now"]
        kept = service.load_subscription(tmp_path, sub.token)
        plan = service.PlanReport.from_dict(kept.plan)
        moved = next(s for s in plan.history if s.title == ahead.title and _begun(s) == at)
        assert sid not in {service.session_id(s) for s in plan.sessions}  # its time is free again
        # The diary's entry is that session's, and how much came back is asked, not guessed.
        (post,) = _sessions(tmp_path, sub.token)
        assert post.data["sid"] == service.session_id(moved) not in kept.outcomes
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert "Counted as" in page and "How much could you recall, without your notes?" in page
        day = at.astimezone(service._zone("Europe/Paris")).date()
        view = service.calendar_view(
            kept, day, 1, now, apart=service.studied_apart(tmp_path, kept, day, 1, now)
        )
        shown = [i for i in view["items"] if i["kind"] in ("study", "studied")]
        assert post.data["sid"] in {i.get("id") for i in shown}
        assert not [i for i in shown if i["kind"] == "studied"]  # once, not twice
        # It was something else: the plan has it ahead again, the diary keeps the hour as it was.
        web.post(f"/p/{sub.token}/focus/apart")
        kept = service.load_subscription(tmp_path, sub.token)
        assert ahead.title in {s.title for s in _sessions_of(kept)}
        assert ahead.title not in {s.title for s in service.PlanReport.from_dict(kept.plan).history}
        (post,) = _sessions(tmp_path, sub.token)
        assert post.data["sid"] == "" and "Counted as" not in unescape(web.get(f"/p/{sub.token}/log").text)
        (alone,) = service.studied_apart(tmp_path, kept, day, 1, now)
        assert alone["course"] == "Algebra 3" and alone["at"] == at


def test_minutes_of_a_day_add_up_and_a_few_count_as_nothing(tmp_path):
    sub = _plan(tmp_path)
    ahead, at = _taught(sub)
    length = (datetime.fromisoformat(ahead.end) - datetime.fromisoformat(ahead.start)).seconds // 60
    with _web(tmp_path) as web:
        web.clock["now"] = at - timedelta(minutes=length)
        _timed(web, sub.token, length // 3)
        kept = service.load_subscription(tmp_path, sub.token)
        assert service.session_id(ahead) in {service.session_id(s) for s in _sessions_of(kept)}
        assert "instead" not in kept.options["focus_draft"]
        web.clock["now"] += timedelta(minutes=10)
        _timed(web, sub.token, length // 3 + 5)
        kept = service.load_subscription(tmp_path, sub.token)
        assert service.session_id(ahead) not in {service.session_id(s) for s in _sessions_of(kept)}


def test_a_session_whose_place_was_taken_is_planned_again_and_taken_back_with_the_entry(tmp_path):
    sub = _plan(tmp_path)
    taken = next(s for s in _sessions_of(sub) if s.kind in ("review", "first review"))
    sid = service.session_id(taken)
    length = (datetime.fromisoformat(taken.end) - datetime.fromisoformat(taken.start)).seconds // 60
    with _web(tmp_path) as web:
        web.clock["now"] = _begun(taken)
        _timed(web, sub.token, length, course="Philosophy")  # a course the plan does not have
        now = web.clock["now"]
        kept = service.load_subscription(tmp_path, sub.token)
        assert kept.outcomes[sid] == "skipped" and taken.title in {s.title for s in _sessions_of(kept)}
        assert "It took the place of" in unescape(web.get(f"/p/{sub.token}/log").text)
        day = _begun(taken).astimezone(service._zone("Europe/Paris")).date()
        answer = web.get(f"/p/{sub.token}/calendar.json?start={day.isoformat()}&days=1").json()
        (studied,) = [i for i in answer["items"] if i["kind"] == "studied"]
        assert studied["course"] == "Philosophy" and studied["minutes"] == length
        assert studied["post"] == _sessions(tmp_path, sub.token)[0].id
        web.post(f"/p/{sub.token}/focus/cancel", data={"post": studied["post"]})
        kept = service.load_subscription(tmp_path, sub.token)
        assert sid not in kept.outcomes and service.studied_apart(tmp_path, kept, day, 1, now) == []


def _lunches(sub: service.Subscription) -> dict[str, tuple[str, str]]:
    events = service.PlanReport.from_dict(sub.plan).events
    return {e.start[:10]: (e.start[11:16], e.end[11:16]) for e in events if e.source == "lunch"}


def test_lunch_for_a_day_a_holiday_or_every_day(tmp_path):
    sub = _plan(tmp_path)
    now = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)
    free = {"lunch": "free", "lunch_start": "12:30", "lunch_end": "13:30"}
    sub = service.change_routine(sub, free, now=now)
    assert set(_lunches(sub).values()) == {("12:30", "13:30")}
    days = sorted(_lunches(sub))
    # One day at another time.
    late = {"lunch": "free", "lunch_start": "14:00", "lunch_end": "15:00"}
    sub = service.change_routine(sub, {**late, "on": days[1]}, now=now)
    assert _lunches(sub)[days[1]] == ("14:00", "15:00") and _lunches(sub)[days[2]] == ("12:30", "13:30")
    # A week without.
    last = (date.fromisoformat(days[3]) + timedelta(days=6)).isoformat()
    sub = service.change_routine(sub, {"lunch": "study", "on": days[3], "until": last}, now=now)
    assert sorted(set(days) - set(_lunches(sub))) == days[3:10]
    view = service.calendar_view(sub, date.fromisoformat(days[1]), 1, now)
    assert view["routine"]["lunch_apart"] == 8 and view["routine"]["lunch_start"] == "12:30"
    # Every day at a new time, said from one day's lunch: the days without one stay without.
    sub = service.change_routine(sub, {**late, "on": ""}, now=now)
    assert set(_lunches(sub).values()) == {("14:00", "15:00")} and days[3] not in _lunches(sub)
    sub = service.change_routine(sub, {"lunch_back": True}, now=now)
    assert sorted(_lunches(sub)) == days
    for wrong in ({"on": "soon"}, {"on": days[4], "until": days[3]}, {"on": days[0], "until": "2027-09-29"}):
        with pytest.raises(service.InvalidInput):
            service.change_routine(sub, {"lunch": "study", **wrong}, now=now)
