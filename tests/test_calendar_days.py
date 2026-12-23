"""
The calendar, second part (DECISIONS.md D303): a session made longer or shorter counts for what it
is; whole days leave the hours for a row of their own, with deadlines and pauses; the student's day
is changed where it is drawn. And what was found on the way: 45-minute sessions that lasted 30
(AUDIT 208), and a holiday marked as free that took the day's study with it (AUDIT 209).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from icalendar import Calendar, Event

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.assistant import Exam, Pin, Preferences, Task, schedule
from cps.plan import Block
from cps.web import Config, create_app

TZ = ZoneInfo("Europe/Paris")
START = date(2026, 9, 28)  # a Monday
NOW = datetime(2026, 9, 28, 5, 0, tzinfo=UTC)  # 07:00 in Paris
DUE = "2026-10-09 18:00"


def _calendar(days: list[tuple[str, date, int, bool]] = (), timed_free: bool = False) -> bytes:
    """A class every day from 8:00 to 11:00, and whole days: (title, first, how many, marked free)."""
    cal = Calendar()
    cal.add("prodid", "-//test//calendar days//EN")
    cal.add("version", "2.0")
    lecture = Event()
    lecture.add("summary", "Algebra 3 - CM")
    lecture.add("dtstart", datetime(2026, 9, 28, 8, 0, tzinfo=TZ))
    lecture.add("dtend", datetime(2026, 9, 28, 11, 0, tzinfo=TZ))
    lecture.add("rrule", {"freq": "daily", "count": 40})
    lecture.add("uid", "algebra@test")
    if timed_free:
        lecture.add("transp", "TRANSPARENT")
    cal.add_component(lecture)
    for i, (title, first, many, free) in enumerate(days):
        event = Event()
        event.add("summary", title)
        event.add("dtstart", first)
        event.add("dtend", first + timedelta(days=many))
        event.add("uid", f"day-{i}@test")
        if free:
            event.add("transp", "TRANSPARENT")
        cal.add_component(event)
    return cal.to_ical()


def _sub(ics: bytes | None = None, minutes: int = 90, hours: float = 6.0, weekly: float | None = None):
    return service.new_subscription(
        subjects=[],
        start=START,
        tz="Europe/Paris",
        ics=ics or _calendar(),
        engine="assistant",
        block_minutes=minutes,
        tasks=[service.TaskSpec("Report", DUE, hours, "Algebra 3")],
        preferences={**service.DEFAULT_PREFERENCES, "weekly_hours": weekly},
        now=NOW,
    )


def _plan(sub: service.Subscription) -> service.PlanReport:
    return service.PlanReport.from_dict(sub.plan)


def _work(sub: service.Subscription) -> list[service.SessionView]:
    plan = _plan(sub)
    return [s for s in plan.history + plan.sessions if s.kind == "task"]


def _minutes(sub: service.Subscription) -> list[int]:
    return [service.session_minutes(s) for s in _work(sub)]


def _local(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(TZ)


def _roomy(sub: service.Subscription) -> service.SessionView:
    """A session of a later day, its day's last: the hours after it are free."""
    return next(s for s in _work(sub) if _local(s.start).strftime("%H:%M") == "12:30" and s.day > 0)


# -- a session's length ------------------------------------------------------------------------


def test_a_session_twice_as_long_is_two_blocks_of_the_work():
    sub = _sub()
    assert _minutes(sub) == [90] * 4  # six hours, in blocks of an hour and a half
    session = _roomy(sub)
    longer = service.move_session(sub, service.session_id(session), session.start, minutes=180, now=NOW)
    assert sorted(_minutes(longer)) == [90, 90, 180]  # still six hours: one session less elsewhere
    kept = next(s for s in _work(longer) if s.pinned)
    assert kept.start == session.start and service.session_minutes(kept) == 180
    # Moved later, it keeps the length the student gave it.
    target = _local(kept.start) + timedelta(days=1)
    moved = service.move_session(longer, service.session_id(kept), target, now=NOW)
    assert next(service.session_minutes(s) for s in _work(moved) if s.pinned) == 180
    # Given back to the plan, it is a block like the others.
    back = service.unpin_session(longer, service.session_id(kept), now=NOW)
    assert _minutes(back) == [90] * 4


def test_a_session_made_shorter_leaves_the_rest_of_its_work_to_plan():
    sub = _sub()
    session = _roomy(sub)
    shorter = service.move_session(sub, service.session_id(session), session.start, minutes=30, now=NOW)
    # Half an hour is not a block done: four blocks are still planned beside it, never fewer
    # hours than the task needs.
    assert sorted(_minutes(shorter)) == [30, 90, 90, 90, 90]


def test_two_sessions_made_shorter_add_up():
    """Three times 30 minutes are one block of 90, not three nor none."""
    blocks = [Block(slot=48 * d + 20, day=d, start_day=d + 20 / 48) for d in range(1, 8)]
    pins = [Pin(blocks[i], "task", "Report", blocks=1 / 3) for i in range(3)]
    made = schedule(blocks[3:], first_weekday=0, tasks=[Task("Report", 9.0, 4)], pins=pins)
    assert sum(1 for s in made.sessions if s.kind == "task" and not s.pinned) == 3
    # What was done beyond whole blocks counts with them: 60 minutes done and 30 placed.
    part = schedule(blocks[1:], first_weekday=0, tasks=[Task("Report", 9.0, 4, part=2 / 3)], pins=[pins[0]])
    assert sum(1 for s in part.sessions if s.kind == "task" and not s.pinned) == 3
    exam = [Exam("Algebra", 9.0, 2)]
    twice = [Pin(blocks[0], "practice", "Exam practice: Algebra", "Algebra", blocks=2.0)]
    done = schedule(blocks[1:], first_weekday=0, exams=exam, pins=twice)
    assert [s.pinned for s in done.sessions if s.kind == "practice"] == [True]


def test_the_week_s_hours_count_a_longer_session_whole():
    blocks = [Block(slot=48 * d + 20, day=d, start_day=d + 20 / 48) for d in range(6)]
    prefs = Preferences(weekly_blocks=3)
    task = [Task("Report", 20.0, 9)]
    usual = schedule(
        blocks[1:], first_weekday=0, tasks=task, preferences=prefs, pins=[Pin(blocks[0], "task", "Report")]
    )
    assert len(usual.sessions) == 3
    longer = schedule(
        blocks[1:],
        first_weekday=0,
        tasks=task,
        preferences=prefs,
        pins=[Pin(blocks[0], "task", "Report", blocks=2.0)],
    )
    assert len(longer.sessions) == 2  # two blocks' worth, and one more


def test_a_length_that_cannot_be_is_refused_with_its_reason():
    sub = _sub()
    session = _roomy(sub)
    sid = service.session_id(session)
    with pytest.raises(service.InvalidInput, match="at least 15 minutes"):
        service.move_session(sub, sid, session.start, minutes=10, now=NOW)
    evening = _local(session.start).replace(hour=22, minute=0)
    with pytest.raises(service.InvalidInput, match="ends by midnight"):
        service.move_session(sub, sid, evening, minutes=180, now=NOW)
    morning = _local(session.start).replace(hour=6, minute=0) + timedelta(days=1)
    with pytest.raises(service.InvalidInput, match="taken: Algebra 3"):  # into the class at 8:00
        service.move_session(sub, sid, morning, minutes=150, now=NOW)


def test_a_session_under_way_can_go_on_longer():
    """Half an hour more when it goes well: it keeps its place, its name and its report, and the
    session that would have come right after makes room."""
    sub = _sub(hours=9.0)
    session = _roomy(sub)
    sid = service.session_id(session)
    inside = datetime.fromisoformat(session.start).astimezone(UTC) + timedelta(minutes=80)
    going = service.refresh_subscription(sub, now=inside, reread=False)
    longer = service.move_session(going, sid, session.start, minutes=180, now=inside)
    now_one = service.find_session(longer, sid)
    assert now_one is not None and service.session_minutes(now_one) == 180 and not now_one.pinned
    assert not longer.options.get("pins")
    assert sum(_minutes(longer)) == 540  # nine hours still, one session less to come
    end = datetime.fromisoformat(now_one.end)
    ahead = [s for s in _plan(longer).sessions if service.session_id(s) != sid]
    assert ahead and all(datetime.fromisoformat(s.start) >= end for s in ahead)
    # And nothing else can be put on it while it lasts.
    with pytest.raises(service.InvalidInput, match="taken by another session: Work on: Report"):
        service.move_session(longer, service.session_id(ahead[0]), inside + timedelta(minutes=30), now=inside)
    # Reported, its length is history.
    told = service.report_session(longer, sid, "done", now=inside)
    with pytest.raises(service.InvalidInput, match="already said how this session went"):
        service.move_session(told, sid, session.start, minutes=90, now=inside)


@pytest.mark.parametrize("minutes", service.MINUTE_CHOICES)
def test_a_session_lasts_what_the_student_chose(minutes):
    """AUDIT 208: at 45 minutes every session lasted 30, and three hours of work were called
    planned with two."""
    sub = _sub(minutes=minutes, hours=3.0)
    assert set(_minutes(sub)) == {minutes}
    assert sum(_minutes(sub)) >= 180
    ics = service.export_ics(_plan(sub))
    events = Calendar.from_ical(ics).walk("VEVENT")
    assert {(e["DTEND"].dt - e["DTSTART"].dt) / timedelta(minutes=1) for e in events} == {minutes}


# -- whole days ----------------------------------------------------------------------------------


def _blocks_on(ics: bytes, day: date) -> int:
    report = service.analyse_calendar(ics, start=START, tz="Europe/Paris", days=14)
    return sum(1 for b in report.blocks if _local(b.start).date() == day)


def test_a_day_marked_free_stays_open_to_study_and_any_other_does_not():
    """AUDIT 209: a public holiday or a birthday, which a calendar app marks as free time, took
    the whole day."""
    wednesday = START + timedelta(days=2)
    usual = _blocks_on(_calendar(), wednesday)
    assert usual > 0
    assert _blocks_on(_calendar([("Bank holiday", wednesday, 1, True)]), wednesday) == usual
    assert _blocks_on(_calendar([("Family visit", wednesday, 1, False)]), wednesday) == 0
    # A class an export marks as free is a class all the same: only whole days are read so.
    report = service.analyse_calendar(_calendar(timed_free=True), start=START, tz="Europe/Paris", days=7)
    assert report.blocks and all(_local(b.start).hour >= 11 for b in report.blocks)
    # An exam on a day marked free is found, and its day stays busy.
    exam = _calendar([("Algebra 3 - Exam", wednesday, 1, True)])
    assert _blocks_on(exam, wednesday) == 0
    found = service.analyse_calendar(exam, start=START, tz="Europe/Paris", days=14).assessments
    assert [_local(a.when).date() for a in found] == [wednesday]


def test_whole_days_deadlines_and_pauses_have_a_row_of_their_own():
    days = [
        ("Project week", START + timedelta(days=1), 3, True),
        ("Family visit", START + timedelta(days=5), 1, False),
    ]
    sub = service.set_pause(_sub(_calendar(days)), "today", now=NOW)
    view = service.calendar_view(sub, START, 14, NOW)
    row = {x["label"]: x for x in view["all_day"]}
    assert (row["Project week"]["day"], row["Project week"]["days"], row["Project week"]["free"]) == (
        1,
        3,
        True,
    )
    assert (row["Family visit"]["day"], row["Family visit"]["days"], row["Family visit"]["free"]) == (
        5,
        1,
        False,
    )
    assert (row["Pause"]["day"], row["Pause"]["days"]) == (0, 1)
    due = row["Report"]
    assert (due["kind"], due["day"], due["time"], due["done"], due["late"]) == (
        "due",
        11,
        "18:00",
        False,
        False,
    )
    # Nor Today's strip, which would run from midnight to midnight; an exam's day still does.
    assert "Project week" in {e.summary for e in _plan(sub).events}
    tuesday = service.day_agenda(sub, NOW + timedelta(days=1))
    assert tuesday and "Project week" not in {i["label"] for i in tuesday}
    # They no longer fill the hours of their days.
    assert not [i for i in view["items"] if i["end"] - i["start"] == 1440]
    # Seen from the middle, a bar starts at the first day shown.
    later = service.calendar_view(sub, START + timedelta(days=2), 7, NOW)
    bar = next(x for x in later["all_day"] if x["label"] == "Project week")
    assert (bar["day"], bar["days"]) == (0, 2)
    # Free or not, a session can be put on a day marked free, not on one taken.
    session = _roomy(sub)
    free = datetime(2026, 9, 30, 15, 0, tzinfo=TZ)
    assert service.move_session(sub, service.session_id(session), free, now=NOW).error is None
    with pytest.raises(service.InvalidInput, match="taken: Family visit"):
        service.move_session(sub, service.session_id(session), free + timedelta(days=3), now=NOW)
    # Unless the student gives it to the plan, from its sheet; it stays in the row.
    visit = row["Family visit"]
    given = service.change_lecture(sub, visit["at"], visit["ref"], "skip", free=True, now=NOW)
    assert service.move_session(given, service.session_id(session), free + timedelta(days=3), now=NOW)
    kinds = {x["label"]: x["kind"] for x in service.calendar_view(given, START, 14, NOW)["all_day"]}
    assert kinds["Family visit"] == "skipped"


# -- the student's day, where it is drawn -----------------------------------------------------------


def test_only_what_is_changed_of_the_day_is_changed():
    sub = _sub()
    before = service.calendar_view(sub, START, 7, NOW)["routine"]
    assert before["lunch"] == "study"  # never asked for: nothing is kept free yet
    fed = service.change_routine(
        sub, {"lunch": "free", "lunch_start": "13:00", "lunch_end": "14:00"}, now=NOW
    )
    after = service.calendar_view(fed, START, 7, NOW)
    assert after["routine"] == {**before, "lunch": "free", "lunch_start": "13:00", "lunch_end": "14:00"}
    assert [(i["start"], i["end"]) for i in after["items"] if i["kind"] == "lunch"] == [(780, 840)] * 7
    # Lunch dragged on the calendar sends its hours alone, and stays kept free.
    moved = service.change_routine(fed, {"lunch_start": "12:00", "lunch_end": "12:45"}, now=NOW)
    assert service.lunch_hours(moved.options) == ("12:00", "12:45")
    trip = service.change_routine(fed, {"commute": 30, "on_the_way": True}, now=NOW)
    assert trip.options["commute_minutes"] == 30 and trip.options["study_on_the_way"] is True
    assert trip.options["lunch"] == fed.options["lunch"]
    early = service.change_routine(fed, {"wake": "06:00", "bed": "22:00", "study_time": "morning"}, now=NOW)
    assert (early.options["wake"], early.options["bed"]) == ("06:00", "22:00")
    assert early.options["study_time"] == "morning" and early.options["lunch"] == fed.options["lunch"]
    for wrong in ({"commute": "far"}, {"commute": 1000}, {"lunch_start": "15:00"}, {"study_time": "noon"}):
        with pytest.raises(service.InvalidInput):
            service.change_routine(fed, wrong, now=NOW)


def test_the_calendar_page_sends_a_length_the_day_and_a_tick(tmp_path):
    sub = service.finish_first_run(_sub())
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    session = _roomy(sub)
    at = _local(session.start).strftime("%Y-%m-%dT%H:%M")
    with TestClient(create_app(config)) as web:
        page = web.get(f"/p/{sub.token}/week").text
        assert 'data-go="day"' in page
        where = f"/p/{sub.token}/{{}}?start={START}&days=14"
        sid = service.session_id(session)
        longer = web.post(where.format(f"sessions/{sid}/move"), json={"to": at, "minutes": 180}).json()
        mine = next(i for i in longer["items"] if i.get("pinned"))
        assert (mine["end"] - mine["start"], mine["at"]) == (180, session.start)
        assert (
            web.post(where.format(f"sessions/{sid}/move"), json={"to": at, "minutes": "long"}).status_code
            == 400
        )
        lunch = {"lunch": "free", "lunch_start": "13:00", "lunch_end": "14:00"}
        assert web.post(where.format("routine.json"), json=lunch).json()["routine"]["lunch_start"] == "13:00"
        assert web.post(where.format("routine.json"), json={"commute": 1000}).status_code == 400
        ticked = web.post(where.format("task.json"), json={"name": "Report", "done": True}).json()
        assert next(x for x in ticked["all_day"] if x["kind"] == "due")["done"] is True
        assert not [i for i in ticked["items"] if i["kind"] == "study"]
        again = web.post(where.format("task.json"), json={"name": "Report", "done": False}).json()
        assert next(x for x in again["all_day"] if x["kind"] == "due")["done"] is False
