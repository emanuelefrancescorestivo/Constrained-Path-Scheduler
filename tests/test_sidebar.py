"""
D136: the sidebar on a laptop, as Notion Calendar's. What must hold: this month's days
from a Monday, today marked, a day with a session or an exam marked from the plan, each
day a link that opens the calendar on it (today still today); every section one click
away, the one open marked; the courses with their colours and the days to their exams;
on every page of a plan but not while setting up.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 14, 8, 0, tzinfo=UTC)  # 10:00 in Paris, a Wednesday


def _plan(where: Path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(where, service.finish_first_run(sub))
    return service.load_subscription(where, sub.token)


def test_the_month_marks_today_study_and_exams(tmp_path):
    sub = _plan(tmp_path)
    view = service.sidebar_view(tmp_path, sub, NOW)
    assert view["month"] == "October 2026"
    days = [d for week in view["weeks"] for d in week]
    assert all(len(week) == 7 for week in view["weeks"])
    assert date.fromisoformat(days[0]["date"]).weekday() == 0  # from a Monday
    assert days[0]["date"] == "2026-09-28" and not days[0]["in_month"]
    assert [d["date"] for d in days if d["today"]] == ["2026-10-14"]
    plan = service.PlanReport.from_dict(sub.plan)
    zone = service._zone("Europe/Paris")
    planned = {
        datetime.fromisoformat(s.start).astimezone(zone).date().isoformat()
        for s in plan.sessions + plan.history
        if s.outcome != "skipped"
    }
    shown = {d["date"] for d in days}
    assert {d["date"] for d in days if d["study"]} == planned & shown
    tests = [d for d in days if d["exam"]]
    for d in tests:
        assert "exam:" in d["label"]
    assert [w["letter"] for w in view["weekdays"]] == ["M", "T", "W", "T", "F", "S", "S"]


def test_the_courses_with_their_colours_and_exams(tmp_path):
    sub = _plan(tmp_path)
    view = service.sidebar_view(tmp_path, sub, NOW)
    courses = service.courses_view(tmp_path, sub, NOW)
    assert [(c["index"], c["name"], c["color"]) for c in view["courses"]] == [
        (c["index"], c["course"], c["color"]) for c in courses
    ]
    algebra = next(c for c in view["courses"] if c["name"] == "Algebra 3")
    exam = next(c for c in courses if c["course"] == "Algebra 3")["exam"]
    assert algebra["exam"] == exam["says"] and algebra["soon"] == (0 <= exam["days"] <= 14)


def test_the_courses_come_in_the_order_of_their_exams(tmp_path):
    """D362 (the owner: "sort by deadline"): the soonest first, on every page that lists the courses; one
    whose exam is over, or that has none, after them; each still opens its own page."""
    far, soon, over = datetime(2026, 12, 10, 9), datetime(2026, 10, 27, 9), datetime(2026, 10, 13, 9)
    subjects = [("Far", far), ("Over", over), ("Soon", soon), ("Between", datetime(2026, 11, 20, 9))]
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(name, exam, familiarity=3) for name, exam in subjects],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        preferences=service.DEFAULT_PREFERENCES,
        blank=True,
        now=datetime(2026, 10, 1, 8, tzinfo=UTC),
    )
    service.save_subscription(tmp_path, service.finish_first_run(sub))
    sub = service.load_subscription(tmp_path, sub.token)
    ordered = ["Soon", "Between", "Far", "Over"]
    side = service.sidebar_view(tmp_path, sub, NOW)["courses"]
    assert [c["name"] for c in side] == ordered
    assert [c["exam"] for c in side] == ["in 13 days", "in 37 days", "in 57 days", ""] and side[0]["soon"]
    assert [c["course"] for c in service.courses_view(tmp_path, sub, NOW)] == ordered
    assert [r["course"] for r in service.semester_view(tmp_path, sub, NOW)["rows"]] == ordered
    # The number in the address is the course's place in the plan, which has not moved.
    assert [service.topic_courses(sub)[c["index"]] for c in side] == ordered


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


# D195: the to-do page took Tasks' place in the sidebar; Tasks' page is reached from it.
# D242 (the owner's F): the sidebar's places are the phone's; each page marks the place it lives in: the
# flashcards in Courses, the map in Community, the rest in You. D331: the to-do and Focus each a row.
PLACES = ("", "/todo", "/focus", "/week", "/courses", "/community", "/you")
SECTIONS = {
    "": "",
    "/week": "/week",
    "/focus": "/focus",
    "/cards": "/courses",
    "/todo": "/todo",
    "/tasks": "/todo",
    "/progress": "/you",
}
SECTIONS |= {
    "/community": "/community",
    "/map": "/community",
    "/tips": "/you",
    "/you": "/you",
    "/settings": "/you",
}


def test_every_page_of_a_plan_has_the_sidebar_with_its_section_marked(web, tmp_path):
    token = _plan(tmp_path).token
    for path, place in SECTIONS.items():
        page = unescape(web.get(f"/p/{token}{path}").text)
        assert "has-sidebar" in page and '<aside class="sidebar"' in page, path
        opens = page.index('<aside class="sidebar"')
        side = page[opens : page.index("</aside>", opens)]
        for other in PLACES:
            assert f'href="/p/{token}{other}"' in side, (path, other)
        current = side.split('aria-current="page"')[0].rsplit("<a ", 1)[1]
        assert f'href="/p/{token}{place}"' in current, path
    course = unescape(web.get(f"/p/{token}/courses/0").text)
    side = course[course.index('<aside class="sidebar"') :]
    assert f'href="/p/{token}/courses/0" class="c' in side
    assert 'aria-current="page"><span class="dot">' in side


def test_a_day_of_the_month_opens_the_calendar_on_it(web, tmp_path):
    token = _plan(tmp_path).token
    page = web.get(f"/p/{token}").text
    assert f'href="/p/{token}/week?day=2026-10-21"' in page
    day = web.get(f"/p/{token}/week?day=2026-10-21").text
    assert 'data-first="2026-10-21" data-today="2026-10-14"' in day
    for wrong in ("tomorrow", "2026-13-40"):
        assert 'data-first="2026-10-14"' in web.get(f"/p/{token}/week?day={wrong}").text


def test_no_sidebar_while_setting_up_or_without_a_plan(web, tmp_path):
    files = {"file": ("timetable.ics", (EXAMPLES / "sample-semester.ics").read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    token = start.headers["location"].split("/")[2]
    assert '<aside class="sidebar"' not in web.get(f"/p/{token}/week?new=1").text
    assert '<aside class="sidebar"' not in web.get("/").text


def test_a_place_with_more_in_it_is_a_fold_and_the_page_s_place_is_open(web, tmp_path):
    """D251 (the owner: "only the five main things, but they could be toggles for what is nested
    inside"): each place a fold, its name a link to its page, what lives in it under it; the
    place of the page open, the others closed until opened. D331, D375: Today, the headquarters, the
    to-do and Focus have nothing under them, and are a row each; the to-do's counts its open lines for
    today."""
    token = _plan(tmp_path).token
    for line in ("Call the library today", "Print the notes today", "Read chapter 4 tomorrow", "A note"):
        web.post(f"/p/{token}/todo", data={"line": line})
    for path, row in (("", "Today"), ("/focus", "Focus"), ("/todo", "To-do"), ("/hq", "Headquarters")):
        page = unescape(web.get(f"/p/{token}{path}").text)
        side = page[page.index('<aside class="sidebar"') : page.index("</aside>")]
        assert not re.findall(r'<details class="side-group" data-side="([a-z]+)" open>', side), path
        rows = re.findall(r'<a class="side-row"[^>]*?( aria-current="page")?>(.*?)</a>', side, re.S)
        words = [re.sub(r"<[^>]+>", " ", inside).split() for _, inside in rows]
        assert words == [["Today"], ["Headquarters"], ["To-do", "2"], ["Focus"]], path
        assert [w[0] for (here, _), w in zip(rows, words, strict=True) if here] == [row], path
    for path, opened, inside in (
        ("/week", "calendar", 'class="mini-month"'),
        ("/cards", "courses", f'href="/p/{token}/courses/0"'),
        ("/settings", "you", f'href="/p/{token}/connections"'),
    ):
        page = unescape(web.get(f"/p/{token}{path}").text)
        side = page[page.index('<aside class="sidebar"') : page.index("</aside>")]
        folds = re.findall(r'<details class="side-group" data-side="([a-z]+)"( open)?>', side)
        assert [name for name, _ in folds] == ["calendar", "courses", "community", "you"], path
        assert [name for name, is_open in folds if is_open] == [opened], path
        fold = side.split(f'data-side="{opened}"', 1)[1].split("</details>", 1)[0]
        assert inside in fold, path
    community = unescape(web.get(f"/p/{token}/community").text)
    for nested in ("/community?tab=explore", "/notes", "/groups"):
        assert f'href="/p/{token}{nested}"' in community


def _under_you(page: str) -> list[str]:
    opens = page.index('data-side="you"')
    # The place's own name is a link beside its fold, not inside what opens it (AUDIT 357).
    beside = page[page.rindex('<div class="side-fold">', 0, opens) : opens]
    assert re.findall(r'<a [^>]*>.*?<span class="grow">([^<]+)</span>', beside, re.S) == ["You"]
    return re.findall(r'<span class="grow">([^<]+)</span>', page[opens : page.index("</details>", opens)])


def test_each_row_under_you_is_shown_or_hidden_from_settings(web, tmp_path):
    """D362 (the owner: "toggle from settings")."""
    token = _plan(tmp_path).token
    every = [
        "Activities",
        "Trends",
        "Map",
        "Rewards",
        "Study methods",
        "Study tips",
        "Connections",
        "Settings",
    ]
    assert _under_you(web.get(f"/p/{token}").text) == every
    page = web.get(f"/p/{token}/settings/look").text
    rows = page[page.index('id="sidebar"') :].split("</ul>")[0]
    # The owner's dashboard is not offered to a student, and Settings, the way back, to nobody.
    assert re.findall(r'<span class="grow">([^<]+)</span>', rows) == every[:-1]
    assert rows.count('aria-pressed="true"') == len(every) - 1

    done = web.post(f"/p/{token}/sidebar", data={"row": "map", "on": "0"}, follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"].endswith("/settings/look?saved=1#sidebar")
    web.post(f"/p/{token}/sidebar", data={"row": "tips", "on": "0"})
    web.post(f"/p/{token}/sidebar", data={"row": "tips", "on": "0"})  # the same tap sent twice says the same
    without = [name for name in every if name not in ("Map", "Study tips")]
    for path in ("", "/week", "/settings/look"):
        assert _under_you(web.get(f"/p/{token}{path}").text) == without, path
    assert web.get(f"/p/{token}/sky").status_code == 200  # its page is still there
    page = web.get(f"/p/{token}/settings/look").text
    assert page[page.index('id="sidebar"') :].split("</ul>")[0].count("Hidden") == 2

    web.post(f"/p/{token}/sidebar", data={"row": "map", "on": "1"})
    assert "Map" in _under_you(web.get(f"/p/{token}").text)
    for wrong in ("settings", "nothing", ""):
        assert web.post(f"/p/{token}/sidebar", data={"row": wrong, "on": "0"}).status_code == 400
    assert "Settings" in _under_you(web.get(f"/p/{token}").text)
