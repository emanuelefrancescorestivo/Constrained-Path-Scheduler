"""
The student's own calendar, read as busy times (DECISIONS.md D305): linked by the address Google,
Apple or Outlook gives out, planned around, its times kept and nothing of what they are. And one
time of a weekly event moved alone, which was busy at both its hours (AUDIT 212).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.calendar_io import expand_events, own_busy_times
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
TZ = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # Tuesday, 08:00 in Paris
SECRET = "https://calendar.google.com/calendar/ical/ada%40gmail.com/private-0123456789abcdef/basic.ics"


def _event(uid: str, start: str, end: str, title: str, *more: str) -> str:
    lines = [f"UID:{uid}", f"DTSTART{start}", f"DTEND{end}", f"SUMMARY:{title}", *more]
    return "BEGIN:VEVENT\r\n" + "".join(f"{x}\r\n" for x in lines) + "END:VEVENT\r\n"


def _google(*events: str) -> bytes:
    head = "BEGIN:VCALENDAR\r\nPRODID:-//Google Inc//Google Calendar 70.9054//EN\r\nVERSION:2.0\r\n"
    return (head + "".join(events) + "END:VCALENDAR\r\n").encode()


def _at(day: int, hour: int, month: int = 10) -> str:
    return f";TZID=Europe/Paris:2026{month:02d}{day:02d}T{hour:02d}0000"


TENNIS = (
    _event("t@google.com", _at(5, 18), _at(5, 20), "Tennis with Zoe", "RRULE:FREQ=WEEKLY;COUNT=4")
    + _event("t@google.com", _at(13, 20), _at(13, 22), "Tennis with Zoe", f"RECURRENCE-ID{_at(12, 18)}")
    + _event(
        "t@google.com", _at(19, 18), _at(19, 20), "Tennis", f"RECURRENCE-ID{_at(19, 18)}", "STATUS:CANCELLED"
    )
)
MINE = _google(
    TENNIS,
    _event("d@google.com", _at(6, 14), _at(6, 15), "Doctor Martin"),
    _event("e@google.com", _at(6, 14), _at(6, 16), "Call with the bank"),  # over the doctor's hour
    _event("f@google.com", _at(7, 14), _at(7, 16), "Maybe the cinema", "TRANSP:TRANSPARENT"),
    _event("cps-abcd1234-20-x@constrained-path-scheduler", _at(8, 14), _at(8, 16), "Study: Algebra 3"),
    _event("h@google.com", ";VALUE=DATE:20261009", ";VALUE=DATE:20261010", "Day out"),
    _event("n@google.com", _at(29, 20, 9), _at(29, 21, 9), "Dinner with Zoe"),  # today
)


@pytest.fixture(scope="module")
def plan() -> service.Subscription:
    return service.finish_first_run(
        service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    )


def test_one_time_moved_or_cancelled_alone_leaves_its_old_hour_free():
    """AUDIT 212: Google writes a moved time of a series as an event of its own, beside the
    series' rule, which still gave the old hour."""
    window = (datetime(2026, 10, 1, tzinfo=TZ), datetime(2026, 11, 1, tzinfo=TZ))
    found = expand_events(_google(TENNIS).decode(), *window, TZ)
    assert [f"{e.start:%d %H}" for e in found] == ["05 18", "13 20", "26 18"]


def test_only_when_the_student_is_busy_is_read():
    window = (datetime(2026, 10, 5, tzinfo=TZ), datetime(2026, 10, 12, tzinfo=TZ))
    busy = own_busy_times(MINE.decode(), *window, TZ)
    # Two events over each other are one stretch; free time and this app's own sessions are none.
    assert [(f"{a:%d %H}", f"{b:%d %H}") for a, b in busy] == [
        ("05 18", "05 20"),
        ("06 14", "06 16"),
        ("09 00", "10 00"),
    ]


def test_linked_the_plan_goes_around_it_and_keeps_no_word_of_it(plan):
    linked = service.link_own_calendar(plan, SECRET, now=NOW, fetch=lambda url: MINE)
    made = service.PlanReport.from_dict(linked.plan)
    busy = [e for e in made.events if e.source == "personal"]
    assert busy and {e.summary for e in busy} == {"Busy"}
    for s in made.sessions:
        lo, hi = datetime.fromisoformat(s.start), datetime.fromisoformat(s.end)
        assert all(hi <= datetime.fromisoformat(e.start) or datetime.fromisoformat(e.end) <= lo for e in busy)
        assert lo.astimezone(TZ).date() != date(2026, 10, 9)  # the day out
    kept = json.dumps(linked.to_dict())
    # With a space where they are short: the plan's keys are random letters (AUDIT 326).
    for word in ("Tennis", "with Zoe", "Martin", "the bank", "cinema", "Day out", "private-0123456789abcdef"):
        assert word not in kept
    view = service.calendar_view(linked, date(2026, 10, 5), 7, NOW)
    boxes = [(i["day"], i["start"], i["end"]) for i in view["items"] if i["kind"] == "personal"]
    assert boxes == [(0, 1080, 1200), (1, 840, 960)]
    assert [(x["kind"], x["day"]) for x in view["all_day"] if x["kind"] == "personal"] == [("personal", 4)]
    with pytest.raises(service.InvalidInput, match="taken: Busy"):
        session = next(s for s in made.sessions if s.day > 1)
        service.move_session(
            linked, service.session_id(session), datetime(2026, 10, 5, 18, 30, tzinfo=TZ), now=NOW
        )
    free = service.forget_own_calendar(linked, now=NOW)
    assert "own_calendar" not in free.options
    assert not [e for e in service.PlanReport.from_dict(free.plan).events if e.source == "personal"]


def test_a_class_kept_in_both_is_drawn_once(plan):
    lecture = next(e for e in service.PlanReport.from_dict(plan.plan).events if e.source == "calendar")
    start, end = (datetime.fromisoformat(x).astimezone(UTC) for x in (lecture.start, lecture.end))
    copy = _google(_event("c@google.com", f":{start:%Y%m%dT%H%M%SZ}", f":{end:%Y%m%dT%H%M%SZ}", "Copy"))
    linked = service.link_own_calendar(plan, SECRET, now=NOW, fetch=lambda url: copy)
    events = service.PlanReport.from_dict(linked.plan).events
    assert not [e for e in events if e.source == "personal"]


def test_read_again_with_the_timetable_and_kept_when_it_cannot_be(plan):
    linked = service.link_own_calendar(plan, SECRET, now=NOW, fetch=lambda url: MINE)
    moved = _google(_event("d@google.com", _at(6, 9), _at(6, 10), "Doctor"))
    later = NOW + timedelta(hours=6)
    fresh = service.refresh_subscription(linked, now=later, fetch=lambda url: moved)
    assert [a[:16] for a, _b in service.own_busy_of(fresh.options)] == ["2026-10-06T09:00"]

    def down(url: str) -> bytes:
        raise service.UnreadableLink("the server did not answer")

    stale = service.refresh_subscription(fresh, now=later + timedelta(hours=6), fetch=down)
    assert service.own_busy_of(stale.options) == service.own_busy_of(fresh.options)
    shown = service.own_calendar_view(stale, later)
    assert shown["error"] == "the server did not answer" and shown["host"] == "calendar.google.com"


def test_connections_links_it_and_says_what_is_wrong(plan, tmp_path):
    service.save_subscription(tmp_path, plan)
    answers = {SECRET: MINE, "https://example.org/page": b"<!doctype html><p>Sign in</p>"}
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        fetch=answers.__getitem__,
        background=False,
        sweep_every=None,
        remind_every=None,
    )
    at = f"/p/{plan.token}/own-calendar"
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{plan.token}/connections").text)
        assert "Your calendar in your plan" in page and "secret address in iCal format" in page
        for wrong, why in (("https://example.org/page", "does not give a calendar"), (" ", "paste your")):
            refused = web.post(at, data={"action": "link", "url": wrong})
            assert refused.status_code == 400 and why in unescape(refused.text)
        assert "own_calendar" not in service.load_subscription(tmp_path, plan.token).options
        done = web.post(at, data={"action": "link", "url": SECRET})
        shown = unescape(done.text)
        assert "calendar.google.com" in shown and "busy 2 times in the next 7 days" in shown
        assert "private-0123456789abcdef" not in shown and 'value="forget"' in shown
        # Every page that draws the day has it, and none its words.
        for path in ("", "/week", "/agenda", "/todo", "/you", "/focus", "/recap", "/settings/week"):
            drawn = web.get(f"/p/{plan.token}{path}")
            assert drawn.status_code == 200 and "with Zoe" not in drawn.text, path
        assert "20:00" in web.get(f"/p/{plan.token}").text
        assert web.post(at, data={"action": "read"}).status_code == 200
        web.post(at, data={"action": "forget"})
        assert "own_calendar" not in service.load_subscription(tmp_path, plan.token).options
        assert "with no title, place or person" in unescape(web.get("/privacy").text)
