"""
You (DECISIONS.md D265, D332) and the terms brought up to date (D266). The owner: "it should be like strava";
"repetita.eu/terms … need to update this".

What must hold: You opens on the student's numbers (D332), its two tabs lit each on its own page, Settings and
sharing beside the name, and the pages reached from it lead back; the terms are dated 26 December 2026 and
say how Moodle is read and what AI makes for a class; the privacy page says that what is made from a course's
files is given to classmates without a name, and that nothing of a student's is sent for what they are given.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _web(tmp_path) -> TestClient:
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_you_opens_on_the_students_numbers_with_its_tabs(tmp_path):
    """D332 (the owner: "instead of having progress as a sub page it should be like strava with immediately
    your activities stats progress"): who they are, sharing and Settings beside it, the level and the league
    (D403), Progress, Activities and the days (D381) as tabs with an address each, then the week, the days,
    the sky, the exams, the badges, the rest."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    base = f"/p/{sub.token}"
    with _web(tmp_path) as web:
        pages = {
            path: unescape(web.get(base + path).text) for path in ("/you", "/you/activities", "/you/days")
        }
        for path, page in pages.items():
            strip = re.search(
                r'<nav class="segmented seg-links you-tabs"[^>]*>(.*?)</nav>', page, re.S
            ).group(1)
            links = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', strip)
            assert [(href, word) for href, _on, word in links] == [
                (f"{base}/you", "Progress"),
                (f"{base}/you/activities", "Activities"),
                (f"{base}/you/days", "Your days"),
            ]
            assert [href for href, on, _word in links if on] == [base + path]
            head = page[page.index('<div class="you-head">') : page.index("you-tabs")]
            assert re.findall(r'class="you-do" href="([^"]+)"', head) == [f"{base}/show", f"{base}/settings"]
            assert f'href="{base}/profile"' in head and f'href="{base}/avatar"' in head
        you = pages["/you"]
        order = ["you-head", "you-level", "you-league", "you-tabs", "you-week", "you-days", "sky-card"]
        order += ["you-exams", "you-shelf", "you-more", "you-foot"]
        places = [re.search(rf'class="[^"]*\b{name}\b', you).start() for name in order]
        assert places == sorted(places)
        # Where each place went (D403): the map is the sky's card, the rest a list with icons of their own.
        cols = you[you.index('class="you-cols"') : you.index("you-foot")]
        for path in ("trends", "sky", "you?more=1#badges", "story", "rewards", "cards"):
            assert f'href="{base}/{path}"' in cols, path
        for step in ("you-week", "you-tabs", "you-settings"):  # Spark's tour of it
            assert you.count(f'data-tour="{step}"') == 1
        # The map, the rewards and Share have the way back to it, and a title of their own.
        for path, title in (("rewards", "Rewards"), ("show", "Share"), ("trends", "Trends")):
            page = unescape(web.get(f"{base}/{path}").text)
            assert f'<p class="back"><a href="{base}/you">You</a></p>' in page, path
            assert f"<h1>{title}</h1>" in page, path
        # The games live in Flashcards: no row of their own in the sidebar, lit as Flashcards there.
        play = web.get(f"{base}/play").text
        side = re.search(r'<aside class="sidebar".*?</aside>', play, re.S).group(0)
        assert f'href="{base}/play"' not in side and f'<a href="{base}/cards" aria-current="page">' in side


def test_the_activities_are_all_there_a_dozen_at_a_time_and_by_course(tmp_path):
    """D332: the diary as Strava's Activities. A week's sum is the week's, however many of its posts are
    shown; "Show more" adds a dozen and lands on the first; a course is chosen among those with one."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    for n in range(15):
        course = "Algebra 3" if n % 5 else "Physics"
        form = {"course": course, "title": f"Sheet {n}", "effort": "5", "progress": "3", "minutes": "60"}
        service.log_session(tmp_path, sub, form, now=NOW + timedelta(minutes=n))
    now = NOW + timedelta(hours=1)
    view = service.activities_view(tmp_path, sub, now)
    (week,) = view["weeks"]
    assert (week["sessions"], week["hours"], len(week["posts"])) == (15, "15", 12)
    assert (view["sessions"], view["hours"], view["more"]) == (15, "15", 24)
    assert [c["name"] for c in view["courses"]] == ["Algebra 3", "Physics"]
    everything = service.activities_view(tmp_path, sub, now, shown=24)
    assert everything["more"] == 0 and everything["weeks"][0]["posts"][12]["id"] == view["next"]
    physics = service.activities_view(tmp_path, sub, now, course="  physics ")
    assert (physics["course"], physics["sessions"], physics["more"]) == ("Physics", 3, 0)
    assert service.activities_view(tmp_path, sub, now, course="Chemistry")["sessions"] == 15  # none such: all
    base = f"/p/{sub.token}/you/activities"
    with _web(tmp_path) as web:
        web.get(base)  # the first visit has Spark's tour, and is not to be kept
        answer = web.get(base)
        page = unescape(answer.text)
        assert page.count('<article class="card post"') == 12
        assert f'href="{base}?n=24#post-{view["next"]}"' in page and "15 sessions</b> · 15\u00a0h" in page
        assert f'href="{base}?course=Physics"' in page
        assert answer.headers.get("x-page")  # a phone shows it at once (D325)
        more = web.get(f"{base}?n=24")
        assert more.text.count('<article class="card post"') == 15 and "x-page" not in more.headers
        one = unescape(web.get(f"{base}?course=Physics").text)
        assert one.count('<article class="card post"') == 3
        assert f'href="{base}?course=Physics" aria-current="true"' in one
        assert web.get(f"{base}?n=0").status_code == 200


def test_a_year_of_sessions_is_counted_whole(tmp_path):
    """AUDIT 266: posts were read two hundred at a time, so the oldest sessions of who logs most went out of
    the hours studied, of the streak and of the records."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    for n in range(203):
        form = {"course": "Algebra 3", "title": "Sheet", "effort": "5", "progress": "3", "minutes": "60"}
        service.log_session(tmp_path, sub, form, now=NOW - timedelta(hours=9 * n))
    view = service.activities_view(tmp_path, sub, NOW)
    assert (view["sessions"], view["hours"]) == (203, "203")
    assert len(service.logged_sessions(tmp_path, sub)) == 203
    climb = service.climb_view(service.trends_view(tmp_path, sub, NOW, "all"))
    assert climb["total"] == 203


def test_the_terms_and_the_privacy_page_say_what_the_app_does_today(tmp_path):
    with _web(tmp_path) as web:
        terms = unescape(web.get("/terms").text)
        privacy = unescape(web.get("/privacy").text)
        italian = unescape(web.get("/terms?lang=it").text)
    assert "A draft of 26 December 2026" in terms and "13 October" not in terms
    assert "There is no account with a password" not in terms
    assert "Your Moodle" in terms and "also on its own about once a day" in terms
    assert "does not publish them" in terms
    assert "What AI makes for your class" in terms and "their AI on or off" in terms
    assert "given, without your name, to classmates whose Moodle has the same files" in privacy
    assert "nothing of yours is sent for it" in privacy
    assert "Una bozza del 26 dicembre 2026" in italian and "Cosa crea l'IA per la tua classe" in italian


def test_the_head_leaves_the_name_the_width_beside_the_ring():
    """AUDIT 345: in one row the ring and three buttons (the dashboard's is the third) left the name two
    letters of a half card. The name has every column beside the ring, and the buttons the row under it."""
    css = (Path(service.__file__).parent / "web/static/style.css").read_text(encoding="utf-8")
    assert re.search(
        r"\.you-hero \.you-head \{ display: grid; grid-template-columns: auto repeat\(3, 44px\)", css
    )
    assert ".you-hero .you-head > .grow { grid-column: 2 / -1;" in css
    assert ".you-hero .you-do { grid-row: 2; }" in css
