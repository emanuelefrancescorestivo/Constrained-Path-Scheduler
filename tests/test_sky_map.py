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
from dataclasses import replace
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
    # D230: the galaxy, every star on its course's arm, each arm a link to its course's system.
    assert page.count('class="sky-star') == sky["total"]
    arms = re.findall(rf'<a href="/p/{sub.token}/sky/(\d+)" class="galaxy-arm', page)
    assert arms == [str(i) for i in range(len(sky["courses"]))]
    # AUDIT 158: the page's own sky of the hour, not the map, on its body.
    assert re.search(r'<body[^>]* data-sky="(morning|afternoon|evening|night)"', page)
    assert 'data-zoom-for="galaxy" hidden' in page  # the zoom buttons wait for the script
    assert f'href="/p/{sub.token}/show#sky"' in page
    # D280: the map is one of Progress's tabs, reached from there and drawn on the map itself.
    assert f'href="/p/{sub.token}/sky"' in client.get(f"/p/{sub.token}/progress").text
    assert re.search(rf'<a href="/p/{sub.token}/sky" aria-current="page">', page)
    week = client.get(f"/p/{sub.token}/sky?week=1").text
    assert 'class="map-svg is-week"' in week
    # A course's system: each week a planet, a link to its numbers, the one asked for picked.
    course = sky["courses"][0]
    last = len(course["stars"]) - 1
    system = unescape(client.get(f"/p/{sub.token}/sky/0?w={last}").text)
    assert system.count(f'href="/p/{sub.token}/sky/0?w=') == len(course["stars"])
    assert system.count('aria-current="true"') == 1
    assert re.search(rf'href="/p/{sub.token}/sky/0\?w={last}#week" class="[^"]*is-chosen', system)
    assert system == unescape(client.get(f"/p/{sub.token}/sky/0?w=99").text)  # else the last week
    assert client.get(f"/p/{sub.token}/sky/{len(sky['courses'])}").status_code == 404
    card = client.get(f"/p/{sub.token}/show/sky.svg")
    assert card.status_code == 200 and card.headers["content-type"].startswith("image/svg+xml")
    assert card.text.startswith("<svg") and 'viewBox="0 0 1080 1920"' in card.text
    assert 'id="sky"' in client.get(f"/p/{sub.token}/show").text


# D230: the galaxy and a course's system.


@pytest.mark.parametrize("sizes", [[1], [6], [6, 7], [12, 11, 12], [5, 5, 5, 5], [8, 3, 9, 4, 6], [14] * 7])
def test_the_galaxy_keeps_every_star_and_name_inside_its_rim(sizes):
    courses = _courses(sizes)
    geo = charts.galaxy(courses)
    assert geo == charts.galaxy(courses)  # the same galaxy on every visit
    rim = geo["size"] / 2
    for course, arm in zip(courses, geo["arms"], strict=True):
        assert len(arm["stars"]) == len(course["stars"])
        for p in arm["stars"]:
            assert ((p["x"] - rim) ** 2 + (p["y"] - rim) ** 2) ** 0.5 <= charts.GALAXY_EDGE + 0.1
        x, y = arm["label"]
        assert ((x - rim) ** 2 + (y - rim) ** 2) ** 0.5 < rim  # the name is written inside the rim
        # Written back towards the core, so it never runs off the edge.
        assert arm["anchor"] == ("end" if x > rim else "start") or rim - 80 < x < rim + 80
    for x, y in geo["dust"]:
        assert ((x - rim) ** 2 + (y - rim) ** 2) ** 0.5 <= rim


def test_a_system_puts_each_week_on_its_own_orbit_with_its_moons():
    stars = [
        {"tested": True, "tier": "gold", "moons": ["Eigenvalues", "Diagonalization"]},
        {"tested": False, "tier": None, "moons": []},
        {"tested": True, "tier": None, "moons": ["Inner products"]},
    ]
    geo = charts.solar_system("Algebra 3", stars)
    assert geo == charts.solar_system("Algebra 3", stars)
    orbits = [p["orbit"] for p in geo["planets"]]
    assert orbits == sorted(orbits) and orbits[0] == charts.SYSTEM_FIRST and orbits[-1] == charts.SYSTEM_LAST
    assert [len(p["moons"]) for p in geo["planets"]] == [2, 0, 1]
    for p in geo["planets"]:
        assert abs(((p["x"] - 500) ** 2 + (p["y"] - 500) ** 2) ** 0.5 - p["orbit"]) < 0.2
        for m in p["moons"]:
            assert 0 < m["x"] < geo["size"] and 0 < m["y"] < geo["size"]


def test_a_week_s_moons_come_from_its_program_and_its_plan_once():
    monday = date(2026, 10, 5)
    label = service._week_label(monday)
    key = service.course_key("Algebra 3")
    sub = _plan()
    plans = {
        key: {
            "weeks": [
                {
                    "monday": monday.isoformat(),
                    "topics": [{"title": "Lecture 4 · Eigenvalues"}, {"title": "Diagonalization"}],
                }
            ]
        }
    }
    sub = replace(sub, options={**sub.options, "study_plans": plans})
    moons = service._week_moons(
        sub, "Algebra 3", f"Algebra 3 · week of {label}", monday.isoformat(), {(key, label): ["Eigenvalues"]}
    )
    assert moons == [
        "Eigenvalues",
        "Diagonalization",
    ]  # the file's "Lecture 4 · Eigenvalues" is the same topic
    assert service._week_moons(sub, "Algebra 3", "Algebra 3 · week of x", "", {}) == []
