"""
The posters for a story (DECISIONS.md D420). The owner, 2 January 2027, with four of the older cards: "we
must better these graphics to be share on insta stories so make them look cool". What must hold: each poster
is one fact the app already counts, offered only when there is something to say, in the order of the page;
its words are in the reader's language and one line says them all to who does not see it; the device draws
every kind the server offers and sends nothing; a picture is signed with the address it came from.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import i18n, progress, service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
WEB = Path(service.__file__).parent / "web"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)  # a Monday, 8:00 in Paris


def _plan(where, lang="en"):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    if lang != "en":
        sub = service.set_language(sub, lang, now=START)
    service.save_subscription(where, sub)
    return sub


def _by_hand(where, sub, minutes, at, course="Algebra 3"):
    form = {"course": course, "minutes": str(minutes), "effort": "5", "progress": "3", "visibility": "me"}
    sub, _post = service.log_session(where, sub, form, now=at)
    return sub


def _timed(where, sub, minutes, at, goal=25, scene="fire"):
    sub = service.start_focus(service.set_focus_scene(sub, scene=scene), "Algebra 3", goal=goal, now=at)
    sub = service.finish_focus(sub, now=at + timedelta(minutes=minutes))
    form = {"effort": "5", "progress": "3", "visibility": "me"}
    sub, _post = service.log_session(where, sub, form, now=at + timedelta(minutes=minutes))
    return sub


def _posters(where, sub, at):
    return {
        p["kind"]: p for p in service.posters_view(where, service.load_subscription(where, sub.token), at)
    }


def test_a_plan_with_nothing_done_has_none(tmp_path):
    assert service.posters_view(tmp_path, _plan(tmp_path), START) == []


def test_a_session_is_a_clock_in_the_place_it_was_spent_in(tmp_path):
    sub = _plan(tmp_path)
    at = START + timedelta(hours=9)
    sub = _timed(tmp_path, sub, 25, at, goal=45)
    place = _posters(tmp_path, sub, at + timedelta(hours=1))["place"]
    assert (place["scene"], place["where"]) == ("fire", "by the fire")
    assert (place["big"], place["unit"], place["title"]) == ("25", "minutes", "Algebra 3")
    assert (
        place["share"] == 25 / 45 and place["seen"] == 1
    )  # past the first third of its length, not the second
    # One written by hand was spent in no place: under the stars, its ring an hour's; longer, said in hours.
    sub = _by_hand(tmp_path, sub, 80, at + timedelta(hours=2))
    place = _posters(tmp_path, sub, at + timedelta(hours=3))["place"]
    assert (place["scene"], place["where"], place["big"], place["unit"]) == (
        "stars",
        "of study",
        "1 h 20",
        "",
    )
    assert place["share"] == 1 and place["seen"] == 3 and place["day"] == "28 September"


def test_a_poster_has_room_for_two_facts(tmp_path):
    card = {"course": "", "minutes": 52, "goal": 0, "scene": "", "moments": None, "day": "28 September"}
    card = {**card, "answered": 14, "recalled": 12, "added": 9}
    assert service._place_poster(card, 3)["facts"] == ["12 of 14 recalled", "3 days in a row"]
    assert service._place_poster(card, 1)["facts"] == ["12 of 14 recalled", "+9 memory days"]
    assert service._place_poster(card, 1)["title"] == "Study"


def test_a_flame_has_a_star_for_each_day_studied(tmp_path, monkeypatch):
    sub = _plan(tmp_path)
    at = START + timedelta(hours=9)
    sub = _by_hand(tmp_path, sub, 40, at)
    assert "streak" not in _posters(tmp_path, sub, at)  # one day is no row
    sub = _by_hand(tmp_path, sub, 40, at + timedelta(days=1))
    flame = _posters(tmp_path, sub, at + timedelta(days=1))["streak"]
    assert (flame["count"], flame["stars"], flame["says"]) == (2, 2, "days in a row")
    assert flame["legend"] == "a star for each day studied, since 28 September"
    # Beyond what a flame holds, a star stands for more days than one, and says so.
    days = [progress.Day(date(2025, 9, 1) + timedelta(days=k), "studied", 1, 1) for k in range(400)]
    run = progress.Streak(400, 400, 1, True, 500, tuple(days))
    monkeypatch.setattr(service, "_streak_run", lambda *a: run)
    flame = _posters(tmp_path, sub, at + timedelta(days=1))["streak"]
    assert flame["count"] == 400 and flame["stars"] == 134 <= service.POSTER_STARS
    assert flame["legend"] == "a star for every 3 days studied, since 1 September"


def test_a_week_is_seven_moons_as_full_as_their_days(tmp_path):
    sub = _plan(tmp_path)
    at = START + timedelta(hours=9)
    for day, minutes in ((0, 40), (1, 80), (3, 20)):
        sub = _by_hand(tmp_path, sub, minutes, at + timedelta(days=day))
    week = _posters(tmp_path, sub, at + timedelta(days=3))["week"]
    assert [d["share"] for d in week["days"]] == [0.5, 1, 0, 0.25, 0, 0, 0]
    assert [d["name"] for d in week["days"]][:2] == ["Mon", "Tue"] and week["big"] == "2 h 20"
    assert week["facts"] == ["28 Sep – 4 Oct", "3 sessions"]
    # On the Monday after, with nothing done yet, it is still the last week studied.
    assert _posters(tmp_path, sub, at + timedelta(days=7))["week"] == week


def test_a_rank_says_what_it_is_of_half_the_topics(tmp_path):
    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "all", now=after)
    service.save_subscription(tmp_path, sub)
    found = service.memory_ranks(sub, after)
    assert found["overall"] is None  # too few topics: the best course's instead
    rank = next(c["rank"] for c in found["courses"] if c["rank"])
    poster = _posters(tmp_path, sub, after)["rank"]
    assert poster["title"] == rank["name"] and poster["holds"] == f"{rank['floor']} days"
    assert poster["says"].startswith("Half of my topics of Algebra 3 hold") and poster["tier"] in range(5)
    assert poster["note"] == "a model's estimate"


def test_places_in_an_order_are_written_as_each_language_does():
    said = {
        "en": ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"],
        "fr": ["1er", "2e", "3e", "4e", "11e", "12e", "13e", "21e", "22e"],
        "it": ["1°", "2°", "3°", "4°", "11°", "12°", "13°", "21°", "22°"],
        "es": ["1.º", "2.º", "3.º", "4.º", "11.º", "12.º", "13.º", "21.º", "22.º"],
    }
    for lang, words in said.items():
        with i18n.use(lang):
            assert [i18n.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == words


def test_the_page_offers_them_first_and_says_them_without_its_script(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path, "it")
    at = START + timedelta(days=1, hours=9)
    sub = _timed(tmp_path, _by_hand(tmp_path, sub, 40, at - timedelta(days=1)), 25, at)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/show").text)
    found = [json.loads(x) for x in re.findall(r"data-poster='([^']*)'", page)]
    assert [p["anchor"] for p in found] == ["session", "streak", "day", "week"]
    for p in found:  # its words are in the page, and where an older card's address leads
        assert f'<p class="poster-words">{p["words"]}</p>' in page and f'id="{p["anchor"]}"' in page
    assert "25 · minuti · davanti al camino · Algebra 3 · 29 settembre · 2 giorni di fila" in page
    assert "una stella per ogni giorno di studio, dal 28 settembre" in page
    assert 'data-by="Repetita"' in page  # no public address here: the name
    assert page.count("data-scene=") == 7 and page.count("data-till=") == 4


def test_the_device_draws_every_kind_and_sends_none():
    drawn = (WEB / "static" / "posters.js").read_text(encoding="utf-8")
    shown = (WEB / "static" / "show.js").read_text(encoding="utf-8")
    page = (WEB / "templates" / "show.html").read_text(encoding="utf-8")
    kinds = re.search(r"export const POSTERS = \{ ([^}]*) \}", drawn).group(1).split(", ")
    source = Path(service.__file__).read_text(encoding="utf-8")
    offered = source[source.index("def _place_poster(") : source.index("def posters_view(")]
    assert set(kinds) == set(re.findall(r'"kind": "(\w+)"', offered)) and len(kinds) == 8
    tills = re.search(r"export const TILLS = \{(.*)\};", drawn).group(1)
    assert all(
        f"{key}:" in tills
        for key in re.findall(r'\("(\w+)", _\(', page.split("till-")[0].rsplit("{% for", 1)[1])
    )
    assert not re.search(r"\bfetch\(|sendBeacon|XMLHttpRequest", drawn + shown)
    assert "createImageBitmap(chosen)" in shown  # a photo under the receipt is read here, and stays here
