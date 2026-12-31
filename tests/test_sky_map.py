"""
The map of what is known (DECISIONS.md D226, D396): the semester as the chart of a sky. What must hold: a
star is lit only once a self-test on its week is answered; the stars are those of the courses' own pages,
all those to come with them, and each leads to its card there; where they stand depends on what is taught
and never on what is remembered, the same from one visit to the next, inside their course's part of the sky,
no thread crossing another; the page works without its scripts; the map checks the model against what the
student recalled (D80's measure); and the card to share, one star a week, says each week's numbers
(`sky_view`).
"""

from __future__ import annotations

import inspect
import math
import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service
from cps.web import charts, starchart

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


def _plan(courses=("Algebra 3", "Analysis 3")):
    return service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in courses],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )


def _answered(sub, answers):
    """The plan's first self-tests answered with `answers`; the plan and the moment after."""
    plan = service.PlanReport.from_dict(sub.plan)
    tests = [s for s in plan.sessions if s.kind in ("review", "first review")][: len(answers)]
    after = START
    for test, answer in zip(tests, answers, strict=True):
        after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
        sub = service.report_session(sub, service.session_id(test), answer, now=after)
    return sub, tests, after


def test_a_star_lights_only_with_a_self_test_answered(tmp_path):
    sub = _plan()
    at = START + timedelta(days=21)
    sky = service.sky_view(tmp_path, sub, at)
    assert sky["lit"] == 0 and sky["total"] > 0  # taught weeks, none tried
    assert all(
        not s["tested"] and s["rank"] is None and not s["few"] for c in sky["courses"] for s in c["stars"]
    )
    sub, _tests, after = _answered(sub, ("most",))
    sky = service.sky_view(tmp_path, sub, after)
    lit = [s for c in sky["courses"] for s in c["stars"] if s["tested"]]
    assert sky["lit"] == len(lit) == 1
    star = lit[0]
    assert star["answers"] == 1 and star["few"]  # one answer rests on little
    assert star["tier"] == (star["rank"]["tier"] if star["rank"] else None)
    assert star["monday"] and date.fromisoformat(star["monday"]).weekday() == 0
    assert star["new"] and sky["new"] == 1  # answered this week


def test_pale_and_few_follow_their_thresholds(tmp_path):
    sub, _tests, after = _answered(_plan(), ("most", "most", "most", "most", "most", "most"))
    later = after + timedelta(days=40)  # recall fades without the later reviews reported
    sky = service.sky_view(tmp_path, sub, later)
    for c in sky["courses"]:
        for s in c["stars"]:
            if s["tested"]:
                assert s["few"] == (s["answers"] < service.SKY_FEW)
                assert s["pale"] == (s["recall"] < 100 * service.SKY_PALE)
    assert any(s["pale"] for c in sky["courses"] for s in c["stars"])


def test_the_map_checks_the_model_against_what_was_recalled(tmp_path):
    sub, _tests, after = _answered(_plan(), ("most",) * 3)
    forecast = service.sky_view(tmp_path, sub, after)["forecast"]
    assert not forecast["unlocked"] and forecast["have"] == 3 and forecast["need"] == 5
    sub, _tests, after = _answered(_plan(), ("most", "most", "forgot", "most", "some"))
    forecast = service.sky_view(tmp_path, sub, after)["forecast"]
    assert forecast["unlocked"] and forecast["have"] == 5 and forecast["remembered"] == 80


def test_no_map_before_a_plan_or_a_topic():
    assert service.sky_view("unused", service.Subscription("t", "2026-12-08", None, None, (), (), {})) is None


def _courses(sizes):
    return [
        {"course": f"Course {i}", "stars": [{"tested": j % 3 != 2, "tier": "gold"} for j in range(k)]}
        for i, k in enumerate(sizes)
    ]


@pytest.mark.parametrize("sizes", [[1], [6], [6, 7], [12, 11, 12], [5, 5, 5, 5], [8, 3, 9, 4, 6], [14] * 7])
def test_the_sky_keeps_every_star_in_its_course_s_part_and_its_shape(sizes):
    courses = _courses(sizes)
    geo = charts.constellations(courses)
    assert geo == charts.constellations(courses)  # the same sky on every visit
    cols = charts.sky_columns(len(sizes))
    assert geo["height"] == charts.sky_rows(len(sizes)) * charts.SKY_ROW
    for i, (course, drawn) in enumerate(zip(courses, geo["courses"], strict=True)):
        row = i // cols
        in_row = min(cols, len(sizes) - row * cols)
        part = charts.SKY_WIDTH / in_row
        x0, y0 = (i % cols) * part, row * charts.SKY_ROW
        assert len(drawn["stars"]) == len(course["stars"])
        for p in drawn["stars"]:
            assert x0 + charts.SKY_PAD / 2 <= p["x"] <= x0 + part - charts.SKY_PAD / 2
            assert y0 + charts.SKY_TOP / 2 <= p["y"] <= y0 + charts.SKY_ROW
        lit = sum(s["tested"] for s in course["stars"])
        assert (len(drawn["line"].split()) if drawn["line"] else 0) == (lit if lit > 1 else 0)
    scaled = charts.constellations(courses, scale=3)
    assert scaled["width"] == pytest.approx(3 * geo["width"])
    first, big = geo["courses"][0]["stars"][0], scaled["courses"][0]["stars"][0]
    assert big["r"] == pytest.approx(3 * first["r"], abs=0.05)


def test_a_long_course_name_is_cut_to_its_part():
    geo = charts.constellations([{"course": "Advanced Statistical Inference and Learning", "stars": []}] * 3)
    first, second, alone = (c["name"] for c in geo["courses"])
    assert len(first) <= charts.SKY_LABEL_CHARS[2] and first.endswith("…") and first == second
    assert alone == "Advanced Statistical Inference and Learning"  # alone on its row, it has room


@pytest.mark.parametrize("lang", ["en", "it"])
def test_the_page_without_its_scripts_and_the_card(tmp_path, lang):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub, _tests, after = _answered(service.set_language(_plan(), lang, now=START), ("most", "some"))
    sub = service.finish_first_run(sub)
    service.save_subscription(tmp_path, sub)
    at = after + timedelta(hours=1)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    client = TestClient(create_app(config))
    page = unescape(client.get(f"/p/{sub.token}/sky").text)
    view = service.chart_view(tmp_path, sub, at)
    # D396: every topic a star, each course's part of the sky a link to its page and a star to its card there.
    assert page.count('class="sky-star') == sum(len(c["stars"]) for c in view["courses"])
    for c in view["courses"]:
        assert f'<a class="sky-part" href="/p/{sub.token}/courses/{c["index"]}">' in page
        course = client.get(f"/p/{sub.token}/courses/{c['index']}")
        assert course.status_code == 200
        cards = [s["card"] for s in c["stars"] if s["card"]]
        assert cards == list(range(1, len(cards) + 1)) and len(cards) == course.text.count(
            'class="card cs-card'
        )
        assert f'href="/p/{sub.token}/courses/{c["index"]}#t{cards[-1]}"' in page
    assert (
        view["lit"] == sum(s["state"] in ("held", "fading") for c in view["courses"] for s in c["stars"]) > 0
    )
    # AUDIT 158: the page's own sky of the hour, not the map, on its body.
    assert re.search(r'<body[^>]* data-sky="(morning|afternoon|evening|night)"', page)
    assert 'data-zoom-for="sky" hidden' in page  # the zoom buttons wait for the script
    assert f'href="/p/{sub.token}/show#sky"' in page
    # D280: the map is one of Progress's tabs, reached from there and drawn on the map itself.
    assert f'href="/p/{sub.token}/sky"' in client.get(f"/p/{sub.token}/you").text
    assert re.search(rf'<a href="/p/{sub.token}/sky" aria-current="page">', page)
    week = client.get(f"/p/{sub.token}/sky?week=1").text
    assert 'class="map-svg is-week"' in week and week.count(" is-fresh") == view["fresh"] > 0
    # The page a course had of its own on the map leads to the course's.
    old = client.get(f"/p/{sub.token}/sky/0?w=2", follow_redirects=False)
    assert old.status_code == 303 and old.headers["location"].endswith(
        f"/courses/{view['courses'][0]['index']}"
    )
    assert client.get(f"/p/{sub.token}/sky/{len(view['courses'])}").status_code == 404
    card = client.get(f"/p/{sub.token}/show/sky.svg")
    assert card.status_code == 200 and card.headers["content-type"].startswith("image/svg+xml")
    assert card.text.startswith("<svg") and 'viewBox="0 0 1080 1920"' in card.text
    assert 'id="sky"' in client.get(f"/p/{sub.token}/show").text


# D396: the chart.


def _semester(*sizes, weeks=12):
    return [
        {"name": f"Course {i}", "weeks": sorted((7 * j + 3 * i) % weeks for j in range(k))}
        for i, k in enumerate(sizes)
    ]


SEMESTERS = [_semester(1), _semester(6), _semester(6, 7), _semester(12, 11, 12), _semester(8, 3, 9, 4, 6)]
SEMESTERS += [_semester(*[14] * 7), _semester(24, 24, 24, weeks=13), [{"name": "Late", "weeks": [0] * 9}]]


def _away(x, y):
    return ((x - 500) ** 2 + (y - 500) ** 2) ** 0.5


@pytest.mark.parametrize("courses", SEMESTERS)
def test_every_star_stands_in_its_course_s_part_and_no_thread_crosses_another(courses):
    geo = starchart.chart(courses)
    starchart.layout.cache_clear()
    assert geo == starchart.chart(courses)  # the same sky on every visit
    sky = starchart.layout(tuple((c["name"], tuple(c["weeks"])) for c in courses))
    threads = []
    for course, side, drawn in zip(courses, sky["sides"], geo["sides"], strict=True):
        assert len(drawn["stars"]) == len(course["weeks"])
        for (x, y), (px, py) in zip(side["stars"], drawn["stars"], strict=True):
            turn = (math.atan2(y, x) - side["from"]) % (2 * math.pi)
            assert turn <= side["to"] - side["from"] and _away(px, py) <= starchart.RADIUS
        # One figure: each star after the first is joined to one of the three taught before it.
        assert [b for _a, b in side["threads"]] == list(range(1, len(course["weeks"])))
        assert all(0 < b - a <= 3 for a, b in side["threads"])
        threads += [(side["stars"][a], side["stars"][b]) for a, b in side["threads"]]
    if len(courses) < 7 and len(threads) < 50:  # fuller than any semester, a thread may cross another
        assert not any(
            starchart._crossing(*one, *other) for i, one in enumerate(threads) for other in threads[:i]
        )


def test_the_weeks_are_rings_and_a_star_stands_where_it_stood_as_the_semester_goes_on():
    courses = _semester(9, 9)
    rings = starchart.chart(courses)["rings"]
    assert [r["r"] for r in rings] == sorted(r["r"] for r in rings)
    for course, side in zip(courses, starchart.chart(courses)["sides"], strict=True):
        for week, star in zip(course["weeks"], side["stars"], strict=True):
            outer = rings[week + 1]["r"] if week + 1 < len(rings) else starchart.RADIUS
            assert rings[week]["r"] - 0.2 <= _away(*star) < outer
    # What is remembered changes nothing: the chart is given what is taught and when, and no more.
    assert set(inspect.signature(starchart.chart).parameters) == {"courses", "weekly"}


def test_a_name_on_the_rim_is_no_longer_than_its_arc():
    long = [{"name": f"Advanced Statistical Inference and Learning {i}", "weeks": [1, 2]} for i in range(8)]
    for side in starchart.chart(long)["sides"]:
        assert side["name"].endswith("…") and len(side["name"]) * starchart.LETTER < 2 * math.pi * 460 / 8
    alone = starchart.chart(long[:1])["sides"][0]
    assert alone["name"] == long[0]["name"]  # alone it has the whole circle


def test_the_map_has_the_stars_of_the_courses_pages_and_those_to_come(tmp_path):
    sub, _tests, after = _answered(_plan(), ("most", "some"))
    view = service.chart_view(tmp_path, sub, after)
    for c in view["courses"]:
        own = service.course_view(tmp_path, sub, c["index"], after)["sky"]
        shown = [(s["name"], s["state"], s["size"]) for s in own["stars"]]
        assert [(s["name"], s["state"], s["size"]) for s in c["stars"]][: len(shown)] == shown
        assert all(s["state"] == "ahead" and s["card"] is None for s in c["stars"][len(shown) :])
        assert [s["week"] for s in c["stars"]] == sorted(s["week"] for s in c["stars"])
        assert c["lit"] + c["dark"] + c["later"] == len(c["stars"])
    assert min(s["week"] for c in view["courses"] for s in c["stars"]) == 0
    assert view["lit"] == 2 and view["later"] > 0  # two answers, on two weeks of lectures
    assert service.chart_view(tmp_path, replace(sub, plan=None), after) is None
