"""
The headquarters (DECISIONS.md D375). The owner: "I have my mental tabs thinking, okay, I'm halfway through
this, I'm halfway through that [...] like in a Notion style, where a student can create pages and can track
the progress on these".

What must hold: every exam ahead has its page by itself, with its weeks, sessions and forecast; a line makes
a project's, with its day, its course, its kind and that kind's usual pieces; its lines are the to-do
list's, and say how far they are in quarters, the last of which ticks them; hours without a day are for the
page's; the whole is never said done with something left; what has no day crowds neither the list nor Today;
the day moves the pieces that were for it; put away it rests, and taken away it takes its hours in the plan
with it.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import headquarters as hq
from cps import service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2027, 1, 8, 9, 0, tzinfo=UTC)  # a Friday, 10:00 in Paris; the exams are at the month's end
COURSES = ("Algebra 3", "Analysis 3")


@pytest.fixture
def sub(tmp_path) -> service.Subscription:
    made = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in COURSES],
        start=date(2027, 1, 4),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW - timedelta(days=4),
    )
    made = service.finish_first_run(made)
    service.save_subscription(tmp_path, made)
    return made


def _page(sub, line: str, **more) -> tuple[service.Subscription, str]:
    return service.add_page(sub, line, now=NOW, **more)


def _pieces(sub, page: str) -> dict[str, dict]:
    return {r["text"]: r for r in service.hq_page(sub, page, NOW)["list"]["rows"]}


# -- how far a thing is ----------------------------------------------------------------------------------


def test_how_far_a_piece_is():
    step, done = {"done": False}, {"done": True}
    assert hq.far_of({"done": True, "far": 25}) == 100 and hq.far_of({}) == 0
    assert hq.far_of({"far": 50}, [done, done]) == 50  # as said, before its steps
    assert hq.far_of({}, [done, step, step, step]) == 25 and hq.far_of({"far": 33}) == 0
    lines = [
        {"id": 1, "kind": "heading"},
        {"id": 2, "far": 75},
        {"id": 3, "indent": 1, "done": True},
        {"id": 4, "kind": "note"},
        {"id": 5},
        {"id": 6, "indent": 1, "done": True},
        {"id": 7, "indent": 1},
    ]
    assert [(x["id"], far) for x, far in hq.pieces(lines)] == [(2, 75), (5, 50)]


@pytest.mark.parametrize(
    ("fars", "weeks", "reviewed", "said"),
    [
        ([], 0, 0, None),
        ([0, 0], 0, 0, (0, 0)),
        ([100, 100], 0, 0, (2, 100)),
        ([100] * 40 + [75], 11, 11, (51, 99)),  # not whole: never 100
        ([25] + [0] * 60, 0, 0, (0, 1)),  # begun: never 0
        ([50], 3, 1, (1, 38)),
    ],
)
def test_the_whole_is_never_done_with_something_left(fars, weeks, reviewed, said):
    got = hq.progress(fars, weeks, reviewed)
    assert (got and (got["done"], got["percent"])) == said


# -- an exam's page, by itself ---------------------------------------------------------------------------


def test_every_exam_ahead_has_a_page_filled_by_the_plan(sub, tmp_path):
    cards = service.hq_view(sub, NOW)["cards"]
    assert [c["name"] for c in cards] == list(COURSES) and all(c["auto"] and c["due"] for c in cards)
    assert cards[0]["weeks"]["of"] == len(cards[0]["weeks"]["all"]) > 5
    assert cards[0]["progress"]["of"] == cards[0]["weeks"]["of"]
    # The weeks reviewed are those its course's page counts.
    index = service.topic_courses(sub).index("Algebra 3")
    course = service.course_view(tmp_path, sub, index, NOW)
    assert cards[0]["weeks"]["done"] == course["reviewed"] and cards[0]["weeks"]["of"] == len(course["weeks"])
    page = service.hq_page(sub, cards[0]["id"], NOW)
    assert page["path"]["planned"] >= page["path"]["stopped"] and page["sessions"]
    assert page["course_index"] == index and page["name"] == "Algebra 3"
    # A to-do of the course is a piece of it already; notes are kept; nothing else of it is the student's.
    sub = service.add_todo(sub, "Past paper 2024", course="Algebra 3", now=NOW)
    assert list(_pieces(sub, cards[0]["id"])) == ["Past paper 2024"]
    sub = service.change_page(sub, cards[0]["id"], {"note": "Room B", "name": "Mine"}, now=NOW)
    again = service.hq_page(sub, cards[0]["id"], NOW)
    assert (again["name"], again["note"]) == ("Algebra 3", "Room B")
    # Once the exam is over, its page is too.
    after = NOW + timedelta(days=60)
    assert service.hq_view(sub, after)["cards"] == []
    with pytest.raises(service.InvalidInput):
        service.hq_page(sub, cards[0]["id"], after)


# -- a project's, from a line ----------------------------------------------------------------------------


def test_a_line_makes_a_page_with_its_day_its_course_and_its_usual_pieces(sub):
    sub, page = _page(sub, "Algebra presentation 21 January 14:00 https://example.org/brief.pdf")
    card = service.hq_page(sub, page, NOW)
    assert (card["name"], card["kind"], card["course"]) == (
        "Algebra presentation",
        "presentation",
        "Algebra 3",
    )
    assert (card["due"], card["at"], card["days"]) == ("2027-01-21", "14:00", 13)
    pieces = _pieces(sub, page)
    assert set(hq.BY_KEY["presentation"].pieces) < set(pieces)
    assert any(r["links"] for r in pieces.values()) and card["progress"]["percent"] == 0
    # The course's own page does not count them for its exam.
    exam = service.hq_view(sub, NOW)["cards"]
    assert [c["name"] for c in exam] == ["Algebra presentation", *COURSES] and not exam[1]["written"]
    for wrong in ("", "   ", "https://example.org"):
        with pytest.raises(service.InvalidInput):
            _page(sub, wrong)
    full = sub
    for i in range(hq.PAGES_MOST - 1):
        full = service._with_pages(full, [*service._hq_pages(full), {"id": f"{i:08x}", "kind": "other"}])
    with pytest.raises(service.InvalidInput, match="full"):
        _page(full, "One more")


def test_hours_are_planned_before_the_pages_day_and_named_after_it(sub):
    sub, page = _page(sub, "Biology report 20 January 6 h")
    sub = service.add_todo(sub, "Figures 3 h", page=page, now=NOW)
    sub = service.add_todo(sub, "Talk to Ann tomorrow 1 h", page=page, now=NOW)
    tasks = {t["name"]: (str(t["due"])[:10], t["hours"]) for t in sub.options["tasks"]}
    assert tasks == {
        "Biology report": ("2027-01-20", 6.0),
        "Figures · Biology report": ("2027-01-20", 3.0),
        "Talk to Ann · Biology report": ("2027-01-09", 1.0),
    }
    view = service.hq_page(sub, page, NOW)
    assert {s["what"] for s in view["sessions"]} <= {"Biology report", "Figures", "Talk to Ann"}
    assert view["sessions"]
    # A line rewritten with hours takes them for that day too.
    outline = _pieces(sub, page)["Outline"]["id"]
    sub = service.edit_todo(sub, outline, "Outline 2 h", now=NOW)
    assert "Outline · Biology report" in {t["name"] for t in sub.options["tasks"]}
    # The day moves, and what was for it moves with it; what had a day of its own stays.
    sub = service.change_page(sub, page, {"due": "2027-01-25", "at": ""}, now=NOW)
    days = {t["name"]: str(t["due"])[:10] for t in sub.options["tasks"]}
    assert days["Figures · Biology report"] == "2027-01-25"
    assert days["Talk to Ann · Biology report"] == "2027-01-09"
    with pytest.raises(service.InvalidInput):
        service.change_page(sub, page, {"due": "2026-01-25"}, now=NOW)
    with pytest.raises(service.InvalidInput):
        service.change_page(sub, page, {"due": "2027-01-25", "at": "late"}, now=NOW)
    # Taken away, its hours are free again.
    sub = service.drop_page(sub, page, now=NOW)
    assert not sub.options["tasks"] and not service._mind(sub)


def test_a_piece_goes_by_quarters_and_the_last_ticks_it(sub):
    sub, page = _page(sub, "Biology presentation 21 January")
    slides = _pieces(sub, page)["Slides"]["id"]
    sub = service.set_far(sub, slides, 50, now=NOW)
    assert _pieces(sub, page)["Slides"]["far"] == 50
    assert service.hq_page(sub, page, NOW)["progress"] == {"of": 5, "done": 0, "percent": 10}
    sub = service.set_far(sub, slides, 100, now=NOW)
    assert "Slides" not in _pieces(sub, page)  # among those done
    assert service.hq_page(sub, page, NOW)["progress"]["done"] == 1
    sub = service.set_far(sub, slides, 25, now=NOW)
    assert _pieces(sub, page)["Slides"]["far"] == 25
    for wrong in (10, -25, 125):
        with pytest.raises(service.InvalidInput):
            service.set_far(sub, slides, wrong, now=NOW)


def test_the_list_and_today_are_not_crowded_by_the_pages(sub):
    sub, page = _page(sub, "Biology presentation 21 January")
    sub = service.add_todo(sub, "Buy ink", now=NOW)
    sub = service.add_todo(sub, "Book the room tomorrow", page=page, now=NOW)
    assert [r["text"] for r in service.todo_view(sub, NOW)["rows"]] == ["Buy ink"]
    board = {c["key"]: [r["text"] for r in c["rows"]] for c in service.todo_view(sub, NOW)["board"]}
    assert board["tomorrow"] == ["Book the room"] and board["none"] == ["Buy ink"]
    today = service.todo_today(sub, NOW)["entries"]
    assert [(x["text"], x["of"]) for x in today] == [
        ("Book the room", "Biology presentation"),
        ("Buy ink", ""),
    ]
    near = service.hq_today(sub, NOW)
    assert [c["name"] for c in near] == ["Biology presentation", *COURSES]
    # A line goes up past its own page's lines, not past those of another.
    lines = [x["id"] for x in service._mind(sub) if x.get("page") == page]
    sub = service.change_todo(sub, lines[-1], "up", now=NOW)
    assert [x["id"] for x in service._mind(sub) if x.get("page") == page][-2] == lines[-1]
    assert [r["text"] for r in service.todo_view(sub, NOW)["rows"]] == ["Buy ink"]
    # Put away, it rests.
    sub = service.change_page(sub, page, {"done": "1"}, now=NOW)
    assert [x["text"] for x in service.todo_today(sub, NOW)["entries"]] == ["Buy ink"]
    assert page not in {c["id"] for c in service.hq_today(sub, NOW)}
    assert [c["id"] for c in service.hq_view(sub, NOW)["done"]] == [page]


def test_a_deadline_of_the_plan_gets_a_page_and_the_calendar_says_a_projects_day(sub):
    task = service.TaskSpec("Stats homework 4", "2027-01-15 23:59", 3.0, "Analysis 3")
    sub = service.add_task(sub, task, now=NOW)
    assert [o["name"] for o in service.hq_view(sub, NOW)["others"]] == ["Stats homework 4"]
    sub, page = service.page_for_task(sub, "Stats homework 4", now=NOW)
    view = service.hq_view(sub, NOW)
    assert not view["others"] and view["cards"][0]["id"] == page and view["cards"][0]["kind"] == "report"
    assert _pieces(sub, page)["Stats homework 4"]["hours"] == 3.0 and len(sub.options["tasks"]) == 1
    sub, talk = _page(sub, "Biology presentation 14 January 09:00")
    row = service.calendar_view(sub, date(2027, 1, 11), now=NOW)["all_day"]
    assert [(x["label"], x.get("page")) for x in row] == [
        ("Biology presentation", talk),
        ("Stats homework 4", None),  # the task's own, once
    ]


# -- the pages -------------------------------------------------------------------------------------------


def test_the_pages_work_without_a_script(sub, tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        home = f"/p/{sub.token}/hq"
        made = web.post(home, data={"line": "Biology presentation 21 January"}, follow_redirects=False)
        page = made.headers["location"]
        assert re.fullmatch(re.escape(home) + r"/[0-9a-f]{8}", page)
        html = unescape(web.get(page).text)
        assert "Rehearse aloud, timed" in html and 'style="' not in html
        slides = _pieces(service.load_subscription(tmp_path, sub.token), page.rsplit("/", 1)[1])["Slides"][
            "id"
        ]
        back = {"back": page.split(f"{sub.token}/")[1], "page": page.rsplit("/", 1)[1]}
        far = web.post(
            f"/p/{sub.token}/todo/{slides}/far", data={**back, "far": "50"}, follow_redirects=False
        )
        assert far.status_code == 303 and far.headers["location"] == page
        assert web.post(f"/p/{sub.token}/todo/{slides}/far", data={"far": "half"}).status_code == 404
        added = web.post(f"/p/{sub.token}/todo", data={**back, "line": "Ask Ann"}, follow_redirects=False)
        assert added.headers["location"] == page and "Ask Ann" in web.get(page).text
        assert "Ask Ann" not in web.get(f"/p/{sub.token}/todo").text
        kept = web.post(page, data={"note": "$x^2$ <b>"}, follow_redirects=False)
        assert kept.headers["location"] == page and "$x^2$ &lt;b&gt;" in web.get(page).text
        board = unescape(web.get(home).text)
        assert "Biology presentation" in board and "Algebra 3" in board and 'href="' + page in board
        today = web.get(f"/p/{sub.token}").text
        assert 'class="hq-near"' in today and page in today
        # AUDIT 332: the row reaches the sides of a phone's screen, 10 px from the page, and goes no further.
        style = (Path(service.__file__).parent / "web/static/style.css").read_text(encoding="utf-8")
        assert '.plan[data-tab="today"] .panel { padding: 14px 10px 40px; }' in style
        assert ".hq-near { display: flex; gap: 8px; margin: 0 -10px 10px; padding: 2px 10px;" in style
        assert web.post(home, data={"line": " "}).status_code == 400
        assert web.post(page, data={"due": "2020-01-01"}).status_code == 400
        web.post(page, data={"done": "1"})
        assert "Delete it and its pieces" in web.get(page).text
        web.post(f"{page}/delete")
        gone = web.get(page, follow_redirects=False)
        assert gone.status_code == 303 and gone.headers["location"] == home
        assert web.get("/p/nobody/hq").status_code == 404
