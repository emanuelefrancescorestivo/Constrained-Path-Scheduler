"""
The calendar moved by hand (DECISIONS.md D412, D413). The owner: "the calendar should work like a
calendar, there are still many things one cant do here, like simply dragging events without
changing the plan". What must hold: what is moved leaves the rest of the next two weeks where it
was, but for what had no place left; a deadline's room and an exam's practice are still worth more
than that; the last change is taken back whole; a class of the timetable, and an exam the student
gave the day of, are put where they are, this time only. And what was found on the way: a class at
the hour of another course's exam was drawn as the exam (AUDIT 351).
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app
from cps.web.undo import KEPT, Undo

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = (ROOT / "examples" / "sample-semester.ics").read_bytes()
FIRST = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 2, 6, 0, tzinfo=UTC)  # a Monday, 07:00 in Paris
NEAR = NOW + timedelta(days=service.STAY_DAYS)
ALGEBRA = ("2026-11-05T16:00+01:00", "Algebra 3, Grp: TD ., Salle: Salle 2")  # Thu 16:00-17:30


@pytest.fixture(scope="module")
def plan():
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=FIRST)
    return service.refresh_subscription(sub, now=NOW, reread=False)


def _sessions(sub: service.Subscription) -> list[service.SessionView]:
    return [
        s
        for s in service.PlanReport.from_dict(sub.plan).sessions
        if NOW < datetime.fromisoformat(s.start) < NEAR
    ]


def _places(sub: service.Subscription) -> Counter:
    return Counter((s.title, s.start) for s in _sessions(sub))


def _events(sub: service.Subscription, day: str, title: str = "") -> list[tuple[str, str, str]]:
    found = service.PlanReport.from_dict(sub.plan).events
    return [(e.start, e.end, e.source) for e in found if e.start.startswith(day) and title in e.summary]


def _free_hour(sub: service.Subscription, s: service.SessionView) -> str:
    """A time the calendar takes for `s` where no other session is."""
    start, length = datetime.fromisoformat(s.start), _length(s)
    taken = [(datetime.fromisoformat(x.start), datetime.fromisoformat(x.end)) for x in _sessions(sub)]
    for hours in range(1, 120):
        at = start + timedelta(hours=hours)
        if any(lo < at + length and at < hi for lo, hi in taken):
            continue
        try:
            service.move_session(sub, service.session_id(s), f"{at:%Y-%m-%dT%H:%M}", now=NOW)
        except service.InvalidInput:
            continue
        return f"{at:%Y-%m-%dT%H:%M}"
    raise AssertionError("no free hour")


def _length(s: service.SessionView) -> timedelta:
    return datetime.fromisoformat(s.end) - datetime.fromisoformat(s.start)


# -- the rest of the plan stays where it was (D412) ---------------------------------


def test_a_session_moved_to_a_free_time_moves_nothing_else(plan):
    first = _sessions(plan)[0]
    to = _free_hour(plan, first)
    moved = service.move_session(plan, service.session_id(first), to, now=NOW)
    others = _places(plan) - Counter([(first.title, first.start)])
    assert not others - _places(moved)
    assert service.stays(moved, NOW) and not service.stays(plan, NOW)
    assert service.made_room(plan, moved, NOW, {service.session_id(first)}) == 0
    assert any(s.title == first.title and s.start.startswith(to) and s.pinned for s in _sessions(moved))
    # What stays is not the student's to have placed: it has no pin, and says why it is there.
    still = next(s for s in _sessions(moved) if (s.title, s.start) in others)
    assert not still.pinned


def test_a_session_put_on_another_moves_that_one_alone(plan):
    sessions = _sessions(plan)
    first, other = next(
        (a, b)
        for a in sessions
        for b in sessions
        if a.start[:10] != b.start[:10] and _length(a) == _length(b)
    )
    moved = service.move_session(plan, service.session_id(first), other.start[:16], now=NOW)
    gone = _places(plan) - Counter([(first.title, first.start)]) - _places(moved)
    assert set(gone) <= {(other.title, other.start)} | {
        (s.title, s.start) for s in sessions if s.title == other.title
    }
    assert service.made_room(plan, moved, NOW, {service.session_id(first)}) == sum(gone.values()) >= 1
    assert any(s.title == other.title for s in _sessions(moved))  # it is elsewhere, not lost


def test_a_busy_time_moves_only_what_is_under_it(plan):
    under = _sessions(plan)[0]
    day, start, end = under.start[:10], under.start[11:16], under.end[11:16]
    row = {"label": "Dentist", "kind": "other", "date": day, "start": start, "end": end}
    busy = service.revise_subscription(service.stay_put(plan, NOW), busy_rows=[row], now=NOW, strict=False)
    gone = _places(plan) - _places(busy)
    assert (under.title, under.start) in gone
    assert {title for title, _ in gone} == {under.title}


def test_busy_from_now_moves_only_what_is_under_it(plan):
    """ "I'm busy", from Today: the hours ahead are blocked, and the rest of the two weeks is as it was."""
    first = _sessions(plan)[0]
    now = datetime.fromisoformat(first.start) - timedelta(minutes=30)
    busy = service.busy_now(service.refresh_subscription(plan, now=now, reread=False), "120", now=now)
    gone = {(t, at) for t, at in _places(plan) - _places(busy) if datetime.fromisoformat(at) > now}
    assert (first.title, first.start) in gone
    assert {t for t, _ in gone} <= {s.title for s in _sessions(plan) if s.start[:10] == first.start[:10]}


def test_the_plan_is_made_again_when_asked_and_when_its_settings_change(plan):
    first = _sessions(plan)[0]
    moved = service.move_session(plan, service.session_id(first), _free_hour(plan, first), now=NOW)
    whole = service.plan_again(moved, now=NOW)
    assert not service.stays(whole, NOW)
    assert any(s.title == first.title and s.pinned for s in _sessions(whole))  # what they placed stays
    fewer = {**moved.options["preferences"], "weekly_hours": 5.0}
    assert not service.stays(service.revise_subscription(moved, preferences=fewer, now=NOW), NOW)
    assert not service.stays(moved, NEAR + timedelta(days=1))  # two weeks later it is over by itself


def test_what_is_due_takes_the_room_it_needs(plan):
    """A report due soon, whose hours only the plan made again can find: it is made again."""
    due = service.TaskSpec("Report", "2026-11-04 20:00", 8.0, "Algebra 3")
    put = service.stay_put(plan, NOW)
    with_report = service.revise_subscription(put, tasks=[due], now=NOW, strict=False)
    whole = service.revise_subscription(plan, tasks=[due], now=NOW, strict=False)

    def worked(sub: service.Subscription) -> timedelta:
        return sum((_length(s) for s in _sessions(sub) if s.kind == "task"), timedelta())

    assert worked(whole) > timedelta()
    assert worked(with_report) == worked(whole)


def test_an_answer_about_a_topic_lets_that_topic_move(plan):
    """What is recalled changes when a topic comes back: a session kept in its place would not know."""
    put = service.stay_put(plan, NOW)
    first = _sessions(plan)[0]
    later = datetime.fromisoformat(first.end) + timedelta(minutes=5)
    put = service.refresh_subscription(put, now=later, reread=False)
    said = service.report_session(put, service.session_id(first), "forgot", now=later)
    others = {
        (s.title, s.start)
        for s in _sessions(put)
        if s.title != first.title and datetime.fromisoformat(s.start) > later
    }
    after = {(s.title, s.start) for s in _sessions(said)}
    assert len(others - after) <= 1  # the topic that comes back sooner may take one's place


# -- a class, and an exam, put where they are (D413) --------------------------------


def test_a_class_is_moved_this_time_only_and_put_back(plan):
    at, summary = ALGEBRA
    moved = service.move_class(plan, at, service.lecture_ref(summary), "2026-11-06T10:00", now=NOW)
    assert ("2026-11-06T10:00+01:00", "2026-11-06T11:30+01:00", "calendar") in _events(
        moved, "2026-11-06", "Algebra"
    )
    assert not _events(moved, "2026-11-05T16:00", "Algebra")
    assert _events(moved, "2026-11-12T16:00", "Algebra")  # the week after, as the timetable has it
    change = moved.options["lecture_changes"][-1]
    assert (change["at"], change["to"], change["action"]) == (at, "2026-11-06T10:00+01:00", "moved")
    # Longer, from where it is now.
    longer = service.move_class(moved, change["to"], summary, change["to"], 120, now=NOW)
    assert ("2026-11-06T10:00+01:00", "2026-11-06T12:00+01:00", "calendar") in _events(
        longer, "2026-11-06", "Algebra"
    )
    # Dragged back where it was, nothing is kept; and put back by its button.
    back = service.move_class(longer, change["to"], summary, at[:16], 90, now=NOW)
    assert not back.options["lecture_changes"]
    again = service.change_lecture(longer, change["to"], summary, "restore", now=NOW)
    assert not again.options["lecture_changes"]
    assert _events(again, "2026-11-05T16:00", "Algebra") == _events(plan, "2026-11-05T16:00", "Algebra")


def test_a_class_marked_as_a_test_stays_where_it_was_put(plan):
    at, summary = ALGEBRA
    moved = service.move_class(plan, at, summary, "2026-11-06T10:00", now=NOW)
    quiz = service.change_lecture(moved, "2026-11-06T10:00+01:00", summary, "quiz", now=NOW)
    assert ("2026-11-06T10:00+01:00", "2026-11-06T11:30+01:00", "quiz") in _events(quiz, "2026-11-06")
    plain = service.change_lecture(quiz, "2026-11-06T10:00+01:00", summary, "restore", now=NOW)
    assert ("2026-11-06T10:00+01:00", "2026-11-06T11:30+01:00", "calendar") in _events(plain, "2026-11-06")
    skipped = service.change_lecture(moved, "2026-11-06T10:00+01:00", summary, "skip", now=NOW)
    assert ("2026-11-06T10:00+01:00", "2026-11-06T11:30+01:00", "skipped") in _events(skipped, "2026-11-06")


@pytest.mark.parametrize(
    ("at", "to", "minutes", "why"),
    [
        (ALGEBRA[0], "2026-11-01T10:00", None, "already past"),
        (ALGEBRA[0], "2026-11-06T23:30", None, "midnight"),
        (ALGEBRA[0], "2026-11-06T10:00", 5, "midnight"),
        ("2026-11-05T15:00+01:00", "2026-11-06T10:00", None, "not in your timetable"),
        ("2026-10-22T16:00+02:00", "2026-11-06T10:00", None, "already begun"),
        ("nonsense", "2026-11-06T10:00", None, "not in your timetable"),
    ],
)
def test_a_class_that_cannot_go_there_says_why(plan, at, to, minutes, why):
    with pytest.raises(service.InvalidInput, match=why):
        service.move_class(plan, at, ALGEBRA[1], to, minutes, now=NOW)


def test_an_exam_the_student_gave_is_moved_and_one_of_the_timetable_is_not(plan):
    mine = service.new_subscription(
        subjects=[service.SubjectSpec("Chemistry", "2026-11-12 09:00", familiarity=3)],
        start=date(2026, 11, 2),
        tz="Europe/Paris",
        ics=SEMESTER,
        engine="assistant",
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    moved = service.move_exam(mine, "chemistry", "2026-11-13T14:00", now=NOW)
    assert moved.subjects[0]["exam"] == "2026-11-13 14:00"
    with pytest.raises(service.InvalidInput, match="behind you"):
        service.move_exam(mine, "Chemistry", "2026-11-01T14:00", now=NOW)
    exam = next(s for s in service.PlanReport.from_dict(plan.plan).subjects)
    with pytest.raises(service.InvalidInput, match="in your timetable"):
        service.move_exam(plan, exam.name, "2026-11-13T14:00", now=NOW)


# -- what the calendar draws --------------------------------------------------------


def _drawn(sub: service.Subscription, first: date, count: int = 7, now: datetime = NOW) -> list[dict]:
    view = service.calendar_view(sub, first, count, now)
    return [{**x, "date": view["days"][x["day"]]["date"]} for x in view["items"]]


def test_the_calendar_says_what_may_be_moved(plan):
    monday = date(2026, 11, 2)
    drawn = _drawn(plan, monday)
    classes = [x for x in drawn if x["kind"] == "calendar"]
    assert classes and all(x["movable"] and not x["put"] for x in classes if not x["past"])
    now = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
    assert all(
        not x["movable"] for x in _drawn(plan, monday, now=now) if x["kind"] == "calendar" and x["past"]
    )
    at, summary = ALGEBRA
    moved = service.move_class(plan, at, summary, "2026-11-06T10:00", now=NOW)
    there = next(x for x in _drawn(moved, monday) if x.get("put"))
    assert (there["date"], there["start"], there["end"]) == ("2026-11-06", 600, 690)
    assert service.calendar_view(moved, monday, 7, NOW)["stays"] is True
    assert service.calendar_view(plan, monday, 7, NOW)["stays"] is False


def test_a_class_skipped_says_what_its_time_does(plan):
    """AUDIT 352: its time stays busy unless it is given to the plan (D275); its sheet always said free."""
    at, summary = ALGEBRA
    for free in (False, True):
        sub = service.change_lecture(plan, at, summary, "skip", free=free, now=NOW)
        skipped = next(x for x in _drawn(sub, date(2026, 11, 5), 1) if x["kind"] == "skipped")
        assert skipped["busy"] is not free


def test_a_class_at_the_hour_of_another_course_s_exam_is_still_a_class():
    """AUDIT 351: two exams at one hour, the second took the first's place; and the class there was red."""
    sub = service.new_subscription(
        subjects=[
            service.SubjectSpec("Chemistry", "2026-11-05 16:00", familiarity=3),
            service.SubjectSpec("Botany", "2026-11-05 16:00", familiarity=3),
        ],
        start=date(2026, 11, 2),
        tz="Europe/Paris",
        ics=SEMESTER,
        engine="assistant",
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    then = [x for x in _drawn(sub, date(2026, 11, 5), 1) if x["start"] == 960 and x["kind"] != "study"]
    assert sorted((x["kind"], x["course"]) for x in then) == [
        ("calendar", "Algebra 3"),
        ("exam", "Botany"),
        ("exam", "Chemistry"),
    ]
    assert all(x["given"] and x["movable"] for x in then if x["kind"] == "exam")


# -- taken back ---------------------------------------------------------------------


def test_the_last_change_is_taken_back_whole_and_once(plan):
    first = _sessions(plan)[0]
    moved = service.move_session(plan, service.session_id(first), _free_hour(plan, first), now=NOW)
    undo = Undo()
    undo.keep("t", plan, moved, NOW)
    kept = undo.take("t", NOW)
    assert kept is not None and undo.take("t", NOW) is None  # once
    back = undo.back(moved, *kept)
    assert _places(back) == _places(plan) and back.options == plan.options
    # Something else changed since, or time went by: what was kept is of another plan.
    with pytest.raises(service.InvalidInput, match="nothing to undo"):
        undo.back(service.plan_again(moved, now=NOW), *kept)
    undo.keep("t", plan, moved, NOW)
    assert undo.take("t", NOW + KEPT) is None


@pytest.fixture
def web(tmp_path, plan):
    store = tmp_path / "plans.sqlite"
    service.save_subscription(store, plan)
    with TestClient(create_app(Config(store=store, clock=lambda: NOW, background=False))) as client:
        yield client, plan.token


def test_a_box_dragged_says_what_made_room_and_ctrl_z_takes_it_back(web, plan):
    client, token = web
    days = "start=2026-11-02&days=14"
    first = _sessions(plan)[0]
    to = _free_hour(plan, first)
    was = client.get(f"/p/{token}/calendar.json?{days}").json()
    sid = service.session_id(first)
    moved = client.post(f"/p/{token}/sessions/{sid}/move?{days}", json={"to": to}).json()
    assert (moved["made_room"], moved["undo"], moved["stays"]) == (0, True, True)
    back = client.post(f"/p/{token}/undo.json?{days}", json={})
    assert back.status_code == 200 and back.json()["items"] == was["items"] and not back.json()["stays"]
    gone = client.post(f"/p/{token}/undo.json?{days}", json={})
    assert gone.status_code == 400 and "nothing to undo" in gone.json()["message"]
    # A class, then the whole plan made again around it.
    at, summary = ALGEBRA
    body = {"at": at, "ref": service.lecture_ref(summary), "to": "2026-11-06T10:00", "minutes": 90}
    put = client.post(f"/p/{token}/lecture/move.json?{days}", json=body).json()
    assert put["undo"] and any(x.get("put") for x in put["items"])
    again = client.post(f"/p/{token}/again.json?{days}", json={}).json()
    assert not again["stays"] and any(x.get("put") for x in again["items"])


def test_every_change_the_calendar_sends_has_its_route(web):
    """A class's route was another page's: the calendar said 404 and nothing in the tests did."""
    client, token = web
    script = (ROOT / "src" / "cps" / "web" / "static" / "calendar.js").read_text(encoding="utf-8")
    sent = set(re.findall(r'(?:byHand|change)\(\s*["`]([^"`]+)["`]', script))
    assert {"lecture/move.json", "exam/move.json", "undo.json", "again.json", "activities"} <= sent
    for path in sent:
        named = re.sub(r"\$\{[^}]+\}", "x", path)
        answer = client.post(f"/p/{token}/{named}", json={})
        assert answer.headers["content-type"].startswith("application/json"), path
        assert {"message", "days"} & set(answer.json()), path  # the calendar, or why not
