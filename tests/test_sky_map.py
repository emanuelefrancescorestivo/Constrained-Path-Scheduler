"""
The map of what is known (DECISIONS.md D226), the owner's pick of four: each course a
constellation, each taught week a star. What must hold: a star is lit only once a self-test on
its week is answered, in its memory rank's metal (D217); it rests on few answers below
`SKY_FEW`, is pale below `SKY_PALE` today, and says its week's Monday, cards and next self-test;
the map checks the model against what the student recalled (D80's measure); the sky's geometry
is the same from one visit to the next, every star inside its course's part and inside the box;
the page works without its scripts, each star a link to its week's row; the map is a card to
share once a star is lit.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service
from cps.web import charts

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
    sky = service.sky_view(tmp_path, sub, at)
    assert page.count('class="sky-star') == sky["total"]
    for href in re.findall(r'<a href="#(w-\d+-\d+)" class="sky-star', page):
        assert f'id="{href}"' in page  # each star leads to its week's row
    assert f'href="/p/{sub.token}/show#sky"' in page
    assert f'href="/p/{sub.token}/sky"' in client.get(f"/p/{sub.token}/you").text
    week = client.get(f"/p/{sub.token}/sky?week=1").text
    assert 'class="sky-map is-week"' in week
    card = client.get(f"/p/{sub.token}/show/sky.svg")
    assert card.status_code == 200 and card.headers["content-type"].startswith("image/svg+xml")
    assert card.text.startswith("<svg") and 'viewBox="0 0 1080 1920"' in card.text
    assert 'id="sky"' in client.get(f"/p/{sub.token}/show").text
