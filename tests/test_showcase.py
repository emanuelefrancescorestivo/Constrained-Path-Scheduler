"""
`cps demo` (cps.showcase, DECISIONS.md D31): the hosted app on a made-up class, on
one's own computer (@alex) or public (a fresh student for each visitor). Fast checks
of the moved timetable and the drawn pages; slow runs of both commands, then the app
on the store each made.
"""

from __future__ import annotations

import json
import random
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from zoneinfo import ZoneInfo

import pytest

from cps import calendar_io, service, showcase, social
from cps.cli import main

PARIS = ZoneInfo("Europe/Paris")


def test_today_falls_in_the_eighth_week_of_the_moved_semester():
    for today in (date(2026, 11, 18), date(2026, 10, 9), date(2027, 3, 1), date(2031, 1, 5)):
        weeks = showcase.weeks_for(today)
        eighth = showcase.EIGHTH + timedelta(weeks=weeks)
        assert eighth <= today < eighth + timedelta(days=7)
    assert showcase.weeks_for(date(2026, 11, 22)) == 0  # the semester as written
    assert (showcase.EIGHTH - showcase.FIRST).days == 7 * 7 and showcase.FIRST.weekday() == 0


SMALL = b"""BEGIN:VCALENDAR\r
VERSION:2.0\r
PRODID:-//test//EN\r
BEGIN:VEVENT\r
UID:lecture@test\r
SUMMARY:Lineare Algebra Vorlesung\r
DTSTART;TZID=Europe/Paris:20261005T101500\r
DTEND;TZID=Europe/Paris:20261005T114500\r
RRULE:FREQ=WEEKLY;UNTIL=20261102T235959Z\r
EXDATE;TZID=Europe/Paris:20261019T101500,20261026T101500\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:exam@test\r
SUMMARY:Examen final - Algebra\r
DTSTART;TZID=Europe/Paris:20270118T090000\r
DTEND;TZID=Europe/Paris:20270118T120000\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:utc@test\r
SUMMARY:Seminar\r
DTSTART:20261007T130000Z\r
DTEND:20261007T140000Z\r
END:VEVENT\r
END:VCALENDAR\r
"""


def _occurrences(ics: bytes, weeks: int = 0) -> list[tuple[datetime, datetime, str]]:
    start = datetime(2026, 9, 1, tzinfo=PARIS) + timedelta(weeks=weeks)
    found = calendar_io.expand_events(calendar_io.decode_ics(ics), start, start + timedelta(days=200), PARIS)
    return sorted((e.start, e.end, e.summary) for e in found)


@pytest.mark.parametrize("weeks", [3, -2, 60])
def test_moving_a_calendar_keeps_weekdays_times_repetitions_and_exams(weeks):
    moved = showcase.shifted(SMALL, weeks)
    before, after = _occurrences(SMALL), _occurrences(moved, weeks)
    # Five Mondays, two of them excepted; the exam; the seminar.
    assert [t for _s, _e, t in after].count("Lineare Algebra Vorlesung") == 3
    assert len(before) == len(after) == 5
    for (s0, e0, t0), (s1, e1, t1) in zip(before, after, strict=True):
        assert t1 == t0 and s1.date() == s0.date() + timedelta(weeks=weeks)
        if t0 != "Seminar":  # local wall-clock times stay; a UTC time stays in UTC
            assert (s1.time(), e1.time()) == (s0.time(), e0.time())
        else:
            assert s1.astimezone(UTC).time() == s0.astimezone(UTC).time()
    exams = calendar_io.find_deadlines([calendar_io.BusyEvent(s, e, t) for s, e, t in after])
    assert [d.when.date() for d in exams] == [date(2027, 1, 18) + timedelta(weeks=weeks)]


# What the first `cps demo` wrote (AUDIT item 50): its marker has a field this
# version does not know.
EARLIER = {"people": {"marco": "t0"}, "you": "t1", "group": "g1", "admin": "demo-review-0", "offset_days": 0}


def test_a_demo_store_from_an_earlier_version_is_recognised(tmp_path):
    (tmp_path / showcase.MARKER).write_text(json.dumps(EARLIER), encoding="utf-8")
    with pytest.raises(showcase.Outdated):
        showcase.Showcase.load(tmp_path)
    assert showcase.Showcase.load(tmp_path / "none") is None


def test_the_first_year_s_sample_keeps_its_classes_and_nothing_of_its_people():
    """D182: examples/sample-year1.ics is a real first year's timetable with only its
    courses, kinds of class, hours, exams and cancelled classes kept."""
    text = showcase.sample_path("sample-year1.ics").read_text(encoding="utf-8")
    for line in text.splitlines():
        key = line.split(":", 1)[0].split(";", 1)[0]
        assert key in {"BEGIN", "END", "VERSION", "PRODID", "UID", "DTSTART", "DTEND", "SUMMARY", "STATUS"}, (
            line
        )
        if key == "UID":
            assert re.fullmatch(r"UID:y1-\d{3}@example", line), line
        if key == "SUMMARY":  # a course, the kind of class and a room by kind: no teacher, campus or code
            kinds = r", Grp: (CM|TD|EXAMEN) \., Salle: (Salle 1|Salle 2|Amphi)(, COURS ANNULE)?"
            assert re.fullmatch(r"SUMMARY:[A-Za-z0-9 ]+" + kinds, line), line
    events = calendar_io.expand_events(
        calendar_io.decode_ics(text.encode()),
        datetime(2026, 9, 1, tzinfo=PARIS),
        datetime(2027, 2, 15, tzinfo=PARIS),
        PARIS,
    )
    exams = calendar_io.find_deadlines(events)
    assert len(exams) == 7 and min(d.when.date() for d in exams) == date(2027, 1, 15)
    assert showcase.YEARS["1"].first == date(2026, 9, 7) and showcase.YEARS["1"].first.weekday() == 0


def test_the_drawn_pages_of_notes_are_images_the_network_keeps():
    page = showcase.page_png(random.Random(1))
    kept, kind = social.clean_photo(page)
    assert kind == "png" and kept.startswith(b"\x89PNG") and len(page) < social.MAX_PHOTO_BYTES
    assert showcase.page_png(random.Random(1)) == page  # deterministic


def _app(store, admin, demo=None):
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=store, background=False, sweep_every=None, admin_token=admin, demo=demo)
    return TestClient(create_app(config))


def _student_pages(web, token):
    for path in ("", "/you", "/trends", "/community", "/notes", "/groups", "/cards/review", "/focus"):
        assert web.get(f"/p/{token}{path}").status_code == 200, path
    # D209: the algebra course read from the made-up Moodle and planned, the guide all done.
    guide = unescape(web.get(f"/p/{token}/guide/moodle").text)
    assert "3 of 3 steps done" in guide and "See the plan" in guide


@pytest.mark.slow
def test_cps_demo_makes_a_store_to_look_around_and_serves_it(tmp_path, capsys):
    store = tmp_path / "demo"
    assert main(["demo", "--store", str(store), "--no-serve"]) == 0
    said = capsys.readouterr().out
    found = showcase.Showcase.load(store)
    assert found is not None and f"/p/{found.you}" in said and "@lena" in said and found.admin in said
    assert "everyone in it is made up" in said
    # Run again: the same store, not a new one.
    assert main(["demo", "--store", str(store), "--no-serve"]) == 0
    assert showcase.Showcase.load(store) == found
    # Never a directory it did not make.
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine" / "thesis.tex").write_text("keep me")
    assert main(["demo", "--store", str(tmp_path / "mine"), "--no-serve"]) == 2
    assert (tmp_path / "mine" / "thesis.tex").exists()

    # D182: @sam, a first-year student on the first year's sample, beside @alex.
    assert found.first_year and f"/p/{found.first_year}" in said and "(first year)" in said
    sam = service.load_subscription(store, found.first_year)
    assert sam is not None and len(sam.outcomes) > 20
    assert service.topic_courses(sam) == ["Algebra 1", "Analysis 1", "Probability Theory"]
    assert service.cards_due(store, sam, found.clock()) > 0
    # D209: each year's algebra course read from the made-up Moodle and planned by the rules,
    # its slides with drawings (D308) among the files.
    assert service.study_plan_view(sam, 0, found.clock())["files"] == 26

    you = service.load_subscription(store, found.you)
    assert you is not None and you.outcomes  # the semester so far, reported
    now = found.clock()
    view = service.progress_view(you, now, logged=service.logged_sessions(store, you))
    assert view["streak"]["current"] > 0 and view["week"]["planned"] > 0
    # AUDIT 324: in the evening, the day's sessions over, Today read "Your first day" to who had weeks of them
    assert service.first_day(you, now.replace(hour=22), store) is None
    assert service.cards_due(store, you, now) > 0
    assert len(service.library_view(store, you, now=now)["notes"]) == 4
    assert len(service.groups_view(store, you, now)["invitations"]) == 1
    assert service.group_view(store, you, found.group, now)["size"] == 4
    # AUDIT 332: something being prepared, so that Today has the row that a phone found too wide.
    assert [c["days"] for c in service.hq_today(you, now)] == [9]

    with _app(store, found.admin) as web:
        _student_pages(web, found.you)
        assert "@alex" in unescape(web.get(f"/p/{found.people['marco']}/u/alex").text)
        assert web.get(f"/admin/{found.admin}").status_code == 200
        home = web.get("/").text
        assert 'action="/demo' not in home and web.post("/demo").status_code == 404


@pytest.mark.slow
def test_cps_demo_makes_an_earlier_versions_store_again(tmp_path, capsys):
    store = tmp_path / "demo"
    store.mkdir()
    (store / showcase.MARKER).write_text(json.dumps(EARLIER), encoding="utf-8")
    (store / "cps.sqlite").write_bytes(b"an earlier demo")
    for flags in ([], ["--fresh"]):  # the owner's crash came with --fresh (AUDIT 50)
        assert main(["demo", "--public", "--store", str(store), "--no-serve", *flags]) == 0
        if not flags:
            assert "made by an earlier version; making it again" in capsys.readouterr().out
            assert showcase.Showcase.load(store) is not None
            (store / showcase.MARKER).write_text(json.dumps(EARLIER), encoding="utf-8")
    assert showcase.Showcase.load(store).you is None  # a public demo's world


@pytest.mark.slow
def test_the_public_demo_gives_each_visitor_a_student_of_their_own(tmp_path, capsys):
    store = tmp_path / "public"
    assert main(["demo", "--public", "--store", str(store), "--no-serve"]) == 0
    said = capsys.readouterr().out
    world = showcase.Showcase.load(store)
    assert world is not None and world.you is None and "Each visitor" in said
    template = store / showcase.TEMPLATE
    made = template.read_text(encoding="utf-8")

    # Each student is a copy of the semester made once, with a diary, a group and
    # cards of their own; the model is not made again for the next one.
    one, two = showcase.add_student(store, world), showcase.add_student(store, world)
    assert template.read_text(encoding="utf-8") == made
    assert one.token != two.token and one.handle != two.handle and one.group != two.group
    a, b = service.load_subscription(store, one.token), service.load_subscription(store, two.token)
    assert a is not None and b is not None and a.plan == b.plan and a.outcomes == b.outcomes
    assert len(a.outcomes) > 20
    now = datetime.now(UTC)
    for student, sub in ((one, a), (two, b)):
        assert service.group_view(store, sub, student.group, now)["size"] == 4
        assert service.cards_due(store, sub, now) > 0
    # D231, D232: two classmates opened their galaxy, lit and decorated; the others did not,
    # and a new student's stays closed until they say yes.
    for handle in ("sofia", "lena"):
        visit = service.sky_visit_view(store, a, handle, now)
        assert visit is not None and visit["lit"] > 0 and len(visit["decor"]) >= 2
    assert service.sky_visit_view(store, a, "marco", now) is None and not service.sky_open(a)

    def start(year):
        return showcase.add_student(store, world, year=year).token

    with _app(store, world.admin, demo=start) as web:
        home = web.get("/").text
        assert 'action="/demo?lang=en"' in home and "Start the demo" in home
        assert 'name="year" value="1"' in home and 'name="year" value="2"' in home  # D182
        first = web.post("/demo", data={"year": "1"}, follow_redirects=False)
        freshman = first.headers["location"].split("/p/")[1].split("/")[0]
        made = service.load_subscription(store, freshman)
        assert made is not None and service.topic_courses(made)[0] == "Algebra 1"
        assert (store / showcase.YEARS["1"].template).exists()  # made with the world, not by a visitor
        started = web.post("/demo", follow_redirects=False)
        assert started.status_code == 303 and started.headers["location"].endswith("/open?saved=demo")
        token = started.headers["location"].split("/p/")[1].split("/")[0]
        # D124: the demo opens on Today, as every plan does; the feed is one tap away.
        door = web.get(started.headers["location"], follow_redirects=False)
        assert door.headers["location"] == f"/p/{token}?saved=demo"
        page = unescape(web.get(door.headers["location"]).text)
        assert "This student is yours" in page and 'id="panel"' in page
        assert 'class="feed"' in web.get(f"/p/{token}/community").text
        assert "everything starts again when it restarts" in web.get(f"/p/{token}/you").text
        _student_pages(web, token)
        # After a restart, an old link says what happened instead of a bare 404.
        gone = web.get("/p/" + "x" * 32)
        assert gone.status_code == 404 and "starts again from scratch" in unescape(gone.text)
