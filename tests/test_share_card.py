"""
What was studied as one card to share (DECISIONS.md D376). What must hold: the last session, its
day, its week and the courses studied two hours or more each have a card, whose figures are the
app's own and whose drawing has as many minutes and lights as were studied and recalled; the line
in gold is there only when it is true; a session written by hand is study, not focus; the page
says the same without its script, and asks nothing of the server to draw; the neuron is the same
each time for the same session, a segment a minute, and never the same for another.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

ROOT = Path(__file__).resolve().parent.parent
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)  # a Monday
STATIC = ROOT / "src" / "cps" / "web" / "static"


def _plan(where):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    return sub


def _timed(where, sub, minutes, at, course="Algebra 3"):
    sub = service.start_focus(sub, course, goal=25, now=at)
    done = at + timedelta(minutes=minutes)
    sub = service.finish_focus(sub, now=done)
    form = {"effort": "5", "progress": "3", "visibility": "me"}
    return service.log_session(where, sub, form, now=done)[0]


def _cards(where, sub, now):
    return {c["what"]: c for c in service.share_view(where, sub, now)["cards"]}


def _figures(card):
    return {s["key"]: s["value"] for s in card["stats"]}


def test_a_session_a_day_and_a_week_each_have_a_card_with_the_apps_own_figures(tmp_path):
    sub = _plan(tmp_path)
    assert service.share_view(tmp_path, sub, START) == {"cards": []}  # nothing studied, nothing to share
    monday = START + timedelta(hours=8)
    sub = _timed(tmp_path, sub, 30, monday)
    sub = _timed(tmp_path, sub, 45, monday + timedelta(hours=2), "Statistics")
    sub = _timed(tmp_path, sub, 50, monday + timedelta(days=2))
    now = monday + timedelta(days=2, hours=3)
    cards = _cards(tmp_path, sub, now)
    assert set(cards) >= {"session", "day", "week"}
    session = cards["session"]
    assert session["title"] == "Algebra 3" and session["day"] == "Wednesday 30 September"
    assert session["arms"] == [50] and _figures(session)["focus"] == "50 min"
    assert session["note"] == "Longest session yet"  # two others, both shorter
    assert cards["day"]["arms"] == [50]
    week = cards["week"]
    assert week["arms"] == [75, 0, 50, 0, 0, 0, 0] and _figures(week)["days"] == "2"
    assert week["day"] == "28 Sept – 4 Oct" or week["day"] == "28 Sep – 4 Oct"
    assert week["note"] == ""  # the first of them: nothing to be better than
    # A shorter one after it is not the longest, and the page a session ends on asks for it alone.
    sub = _timed(tmp_path, sub, 25, now)
    alone = service.share_view(tmp_path, sub, now + timedelta(hours=1), whole=False)["cards"]
    assert [c["what"] for c in alone] == ["session"] and alone[0]["note"] == ""
    assert alone[0]["seed"] != session["seed"]
    assert _cards(tmp_path, sub, now + timedelta(hours=1))["day"]["arms"] == [50, 25]


def test_what_was_recalled_lights_the_card_and_a_course_has_its_way_to_the_exam(tmp_path):
    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    for k in range(3):
        sub = _timed(tmp_path, sub, 45, after + timedelta(minutes=50 * k))
    cards = _cards(tmp_path, sub, after + timedelta(hours=3))
    assert _figures(cards["day"])["recalled"] == "1/1" and cards["day"]["lit"] == 1
    course = next(c for what, c in cards.items() if what.startswith("course-"))
    assert course["name"] == "Algebra 3" and sum(course["arms"]) == 135 and course["lit"] == 1
    assert _figures(course)["focus"] == "2 h 15" and _figures(course)["sessions"] == "3"
    # What the memory model expected of an answer is the student's: a card to share says only what came back.
    assert "chance" not in json.dumps(cards)


def test_a_session_written_by_hand_is_study_not_focus(tmp_path):
    sub = _plan(tmp_path)
    at = START + timedelta(hours=9)
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "visibility": "me"}
    sub, _post = service.log_session(tmp_path, sub, form, now=at)
    labels = {s["key"]: s["label"] for s in _cards(tmp_path, sub, at)["session"]["stats"]}
    assert labels["focus"] == "Study"


def test_the_page_gives_the_cards_to_its_script_and_says_them_without_it(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    clock = [START]
    config = Config(store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        empty = web.get(f"/p/{sub.token}/show").text
        assert "Your card grows from your first session" in empty and "data-share " not in empty
        web.post(f"/p/{sub.token}/focus/start", data={"course": "L'<b>algebra</b>", "goal": "25"})
        clock[0] = START + timedelta(minutes=26)
        web.post(f"/p/{sub.token}/focus/finish")
        page = web.get(f"/p/{sub.token}/show?what=week").text
        assert 'data-what="week"' in page
        cards = json.loads(unescape(re.search(r"data-cards='([^']*)'", page).group(1)))
        assert cards[0]["title"] == "L'<b>algebra</b>" and cards[0]["arms"] == [26]
        assert "<b>algebra" not in page and "26 min" in page.split("data-share-plain")[1]
        # D420: the posters come first, this card after them, the session as a link last, closed.
        assert (
            page.index('id="session"')
            < page.index('id="neuron"')
            < page.index('class="share-more" id="link">')
        )
        # The end of the session: the same card, and a way to share it without the script.
        ended = web.get(f"/p/{sub.token}/log").text
        card = json.loads(unescape(re.search(r"data-trace-card='([^']*)'", ended).group(1)))
        assert card == cards[0] and f'href="/p/{sub.token}/show?what=session"' in ended
    for name in ("trace.js", "sharecard.js", "share.js"):  # drawn on the device: nothing leaves it
        assert not re.search(r"\bfetch\(|sendBeacon|XMLHttpRequest", (STATIC / name).read_text("utf-8"))


GROW = """
import { grow } from %s;
const say = (t) => ({n: t.segments.length, lit: t.lit.length, each: t.each, one: JSON.stringify(t)});
const all = {
  hour: say(grow("a", [60], 9)), again: say(grow("a", [60], 9)), other: say(grow("b", [60], 9)),
  week: say(grow("w", [75, 0, 50, 0, 0, 20, 0], 4)), oneday: say(grow("w", [0, 75, 0, 0, 0, 0, 0], 0)),
  long: say(grow("c", [900, 300], 2000)), minute: say(grow("m", [1], 3)),
};
console.log(JSON.stringify(all));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_the_neuron_has_a_segment_a_minute_and_is_its_sessions_own():
    script = GROW % json.dumps((STATIC / "trace.js").as_uri())
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    all_ = json.loads(ran.stdout)
    assert all_["hour"]["n"] == 60 and all_["hour"]["lit"] == 9 and all_["hour"]["each"] == 1
    assert all_["hour"] == all_["again"] and all_["hour"]["one"] != all_["other"]["one"]
    assert all_["week"]["n"] == 145 and all_["oneday"]["n"] == 75
    assert (
        all_["long"]["each"] == 3 and all_["long"]["n"] == all_["long"]["lit"] == 400
    )  # as many as there are
    assert all_["minute"]["n"] == 1 and all_["minute"]["lit"] == 1
