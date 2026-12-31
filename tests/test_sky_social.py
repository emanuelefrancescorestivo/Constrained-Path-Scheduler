"""
Decorations and visits of the map's sky (DECISIONS.md D231, D232, D396). What must hold: a decoration is
placed only in empty space (inside the rim, off the core, clear of every star and of other decorations),
only once its level is reached, a dozen at most, and taken away again; when the sky has changed since, it is
drawn in the nearest empty place; a page without its script offers numbered empty places. A sky is visited
only by a friend who follows back, with no block between them, once its owner said yes; a visitor sees which
weeks are lit, how bright, and the decorations, never a topic, a percentage, a date or a number of answers,
and no way into a course; a comet is left once a day and its owner sees it for a week; the pages work
without their scripts.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service
from cps.web import starchart

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


def _plan(where, handle):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", date(2027, 1, 26), familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    form = {"handle": handle, "university": "Università di Bologna", "year": "2", "old_enough": "1"}
    service.save_profile(where, sub.token, form, tz=sub.options["tz"])
    return sub


def _level(where, sub, n):
    """The plan with points enough for level `n`, as the crests' bonus counts them (D189)."""
    from cps import crests

    points = crests.level_start(n)
    sub = replace(sub, options={**sub.options, "crest": {"bonus": points}})
    service.save_subscription(where, sub)
    return sub


def test_a_decoration_goes_only_in_empty_space_at_its_level(tmp_path):
    sub = _level(tmp_path, _plan(tmp_path, "ada"), 1)
    taken = [(600.0, 340.0)]
    assert service.decorations_view(tmp_path, sub)["level"] == 1
    sub = service.place_decoration(tmp_path, sub, "planet", 300, 300, taken=taken)
    assert sub.options["sky_decor"] == [{"kind": "planet", "x": 300, "y": 300}]
    for x, y in [(500, 500), (980, 500), (605, 345), (310, 305)]:  # the core, the rim, a star, a decoration
        with pytest.raises(service.InvalidInput):
            service.place_decoration(tmp_path, sub, "moon", x, y, taken=taken)
    with pytest.raises(service.InvalidInput, match="level 8"):
        service.place_decoration(tmp_path, sub, "blackhole", 200, 200, taken=taken)
    with pytest.raises(service.InvalidInput):
        service.place_decoration(tmp_path, sub, "unicorn", 200, 200, taken=taken)
    high = _level(tmp_path, sub, 8)
    high = service.place_decoration(tmp_path, high, "blackhole", 220, 240, taken=taken)
    assert len(high.options["sky_decor"]) == 2
    assert service.remove_decoration(high, 0).options["sky_decor"] == [
        {"kind": "blackhole", "x": 220, "y": 240}
    ]


def test_a_decoration_stays_clear_of_a_sky_that_has_changed(tmp_path):
    """A course's topics are given their names, and it has more stars; until D396 the map was a galaxy, and a
    decoration could be put where the courses' names are written now."""
    kept = [{"kind": "moon", "x": 300, "y": 300}, {"kind": "planet", "x": 940, "y": 500}]
    kept += [{"kind": "flag", "x": 700, "y": 640}]
    stars = [(300.0, 310.0), (320.0, 280.0), (640.0, 700.0)]
    drawn = service.decor_drawn(kept, stars)
    assert drawn[2] == kept[2]  # its place is empty still
    for d in drawn:
        assert all(math.dist((d["x"], d["y"]), star) >= service.SKY_DECOR_CLEAR - 1 for star in stars)
        assert math.dist((d["x"], d["y"]), (500, 500)) <= 500 - service.SKY_DECOR_RIM + 1
    assert math.dist((drawn[0]["x"], drawn[0]["y"]), (300, 300)) < 80
    # Where they were put is kept as it was, and a new one keeps clear of where they are drawn.
    sub = _level(tmp_path, _plan(tmp_path, "ada"), 3)
    sub = replace(sub, options={**sub.options, "sky_decor": kept})
    with pytest.raises(service.InvalidInput):
        service.place_decoration(tmp_path, sub, "moon", drawn[0]["x"], drawn[0]["y"], taken=stars)
    assert sub.options["sky_decor"] == kept


def test_a_sky_holds_a_dozen_and_offers_numbered_empty_places(tmp_path):
    sub = _level(tmp_path, _plan(tmp_path, "ada"), 8)
    taken = starchart.chart([{"name": "Algebra 3", "weeks": list(range(10))}])["sides"][0]["stars"]
    spots = service.decor_spots(sub, taken)
    assert len(spots) == service.SKY_DECOR_SPOTS
    for x, y in spots[: service.SKY_DECOR_MOST]:  # the lattice's places are farther apart than the gap
        sub = service.place_decoration(tmp_path, sub, "moon", x, y, taken=taken)
    assert len(sub.options["sky_decor"]) == service.SKY_DECOR_MOST
    x, y = service.decor_spots(sub, taken)[0]
    with pytest.raises(service.InvalidInput, match="12"):
        service.place_decoration(tmp_path, sub, "moon", x, y, taken=taken)


def _friends(where, a, b, ha, hb):
    service.follow(where, a.token, hb)
    service.answer_follow(where, b.token, ha, accept=True)
    service.follow(where, b.token, ha)
    service.answer_follow(where, a.token, hb, accept=True)


def test_a_sky_is_visited_by_a_friend_once_its_owner_said_yes(tmp_path):
    ada, bea, cleo = _plan(tmp_path, "ada"), _plan(tmp_path, "bea"), _plan(tmp_path, "cleo")
    _friends(tmp_path, ada, bea, "ada", "bea")
    service.follow(tmp_path, cleo.token, "bea")  # cleo follows bea; bea does not follow back
    service.answer_follow(tmp_path, bea.token, "cleo", accept=True)
    now = START + timedelta(days=30)
    assert service.sky_visit_view(tmp_path, ada, "bea", now) is None  # bea has not said yes
    service.update_subscription(tmp_path, bea.token, lambda s: service.set_sky_open(s, True))
    view = service.sky_visit_view(tmp_path, ada, "bea", now)
    assert view is not None and view["person"]["handle"] == "bea"
    for course in view["courses"]:
        assert set(course) == {"course", "color", "rings", "weeks"}  # `rings` is for the drawing alone
        assert len(course["weeks"]) == len(set(course["rings"]))  # one star a week, whatever its topics
        for week in course["weeks"]:
            assert set(week) == {"state", "size"}  # no topic, recall, days, answers nor dates
    assert service.sky_visit_view(tmp_path, cleo, "bea", now) is None  # not a mutual follow
    service.block(tmp_path, bea.token, "ada")
    assert service.sky_visit_view(tmp_path, ada, "bea", now) is None


def test_a_comet_is_left_once_a_day_and_seen_for_a_week(tmp_path):
    ada, bea = _plan(tmp_path, "ada"), _plan(tmp_path, "bea")
    _friends(tmp_path, ada, bea, "ada", "bea")
    service.update_subscription(tmp_path, bea.token, lambda s: service.set_sky_open(s, True))
    now = START + timedelta(days=30)
    service.leave_comet(tmp_path, ada, "bea", now)
    with pytest.raises(service.InvalidInput, match="one a day"):
        service.leave_comet(tmp_path, ada, "bea", now + timedelta(hours=2))
    assert service.sky_visit_view(tmp_path, ada, "bea", now)["comet_today"]
    bea = service.load_subscription(tmp_path, bea.token)
    seen = service.sky_comets(tmp_path, bea, now)
    assert [c["handle"] for c in seen] == ["ada"] and seen[0]["today"]
    assert service.sky_comets(tmp_path, bea, now + timedelta(days=service.SKY_COMETS_DAYS)) == []
    service.leave_comet(tmp_path, ada, "bea", now + timedelta(days=1))  # the next day, again
    assert len(service.load_subscription(tmp_path, bea.token).options["comets"]) == 2


def test_comets_cross_between_the_courses_in_the_same_place_each_visit():
    courses = [{"name": f"Course {i}", "weeks": [j for j in range(12) for _ in (0, 1)]} for i in range(3)]
    geo = starchart.chart(courses)
    keys = [f"ada:2026-10-{day}" for day in range(10, 30)]
    places = starchart.comet_places(keys, geo["corridors"])
    assert places == starchart.comet_places(keys, geo["corridors"])
    stars = [star for side in geo["sides"] for star in side["stars"]]
    for p in places:
        assert all(math.dist((p["x"], p["y"]), star) > 24 for star in stars)
        assert math.dist((p["x"], p["y"]), (500, 500)) < starchart.RADIUS
    assert starchart.comet_places(keys[:1], ())  # a sky with nothing taught yet


@pytest.mark.parametrize("lang", ["en", "it"])
def test_the_pages_without_their_scripts(tmp_path, lang):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    ada = _level(tmp_path, _plan(tmp_path, "ada"), 3)
    ada = service.set_language(ada, lang, now=START)
    service.save_subscription(tmp_path, ada)
    bea = _plan(tmp_path, "bea")
    _friends(tmp_path, ada, bea, "ada", "bea")
    at = START + timedelta(days=30)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    client = TestClient(create_app(config))
    page = unescape(client.get(f"/p/{ada.token}/sky?decorate=1").text)
    assert 'id="decor-form"' in page and page.count('class="decor-spot"') == service.SKY_DECOR_SPOTS
    stage = page.split('id="sky"')[1].split("</svg>")[0]
    assert "sky-star" in stage and 'href="/p/' not in stage  # nothing is a link here: a tap places
    placed = client.post(
        f"/p/{ada.token}/sky/decor", data={"kind": "comet", "spot": "1"}, follow_redirects=False
    )
    assert placed.status_code == 303
    assert unescape(client.get(f"/p/{ada.token}/sky").text).count('class="decor"') == 1
    locked = client.post(f"/p/{ada.token}/sky/decor", data={"kind": "station", "spot": "2"})
    assert locked.status_code == 400
    # Visits: closed until said yes, then the friend's profile leads there; the page keeps its sky.
    assert client.get(f"/p/{bea.token}/u/ada/sky").status_code == 404
    client.post(f"/p/{ada.token}/sky/open", data={"open": "1"})
    profile = client.get(f"/p/{bea.token}/u/ada").text
    assert f'href="/p/{bea.token}/u/ada/sky"' in profile
    assert re.search(r'<body[^>]* data-sky="(morning|afternoon|evening|night)"', profile)  # AUDIT 158
    visit = unescape(client.get(f"/p/{bea.token}/u/ada/sky").text)
    stage = visit.split('class="map-stage"')[1].split("</section>")[0]
    assert "%" not in re.sub(r"<[^>]+>", " ", stage) and f"/p/{bea.token}/courses/" not in stage
    assert "data-name" not in stage and "sky-star is-lit" not in stage  # nothing answered yet, no topic named
    assert 'class="decor"' in stage
    client.post(f"/p/{bea.token}/u/ada/sky/comet")
    assert "comet-left" in client.get(f"/p/{ada.token}/sky").text
