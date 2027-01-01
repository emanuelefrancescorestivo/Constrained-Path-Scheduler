"""
The end of a session at a glance (DECISIONS.md D416). What must hold: its time stands against the length
chosen, with what it was for and its steps; how much of it was understood is asked in one tap, can be
skipped and taken back, is kept in the diary at once and read by nobody but its student; a self-test, a
session too short to be kept and one without a timer are not asked; and the steps of a session that had
no aim are kept with it (AUDIT 355).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service, social

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)


def _plan(where):
    made = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    plan = service.finish_first_run(made)
    service.save_subscription(where, plan)
    return plan


def _ended(where, plan, minutes=40, goal=45, aim="", steps=(), done=0):
    """A session of `minutes` finished and kept, as Finish does it."""
    sub = service.start_focus(plan, "Algebra 3", goal=goal, aim=aim, now=NOW)
    for step in steps:
        sub = service.add_focus_step(sub, step)
    for at in range(done):
        sub = service.tick_focus_step(sub, at, True)
    end = NOW + timedelta(minutes=minutes)
    sub = service.keep_finished_session(where, service.finish_focus(sub, now=end), end)
    service.save_subscription(where, sub)
    return sub


def _post(where, plan):
    [post] = social.posts_of(service.Store(where), plan.token, "session")
    return post


def test_a_session_at_a_glance(tmp_path):
    sub = _ended(tmp_path, _plan(tmp_path), aim="Sheet 4", steps=("Read it", "Do it", "Check it"), done=2)
    seen = service.session_done_view(tmp_path, sub, NOW + timedelta(minutes=41))["sum"]
    assert seen["time"] == "40 min" and seen["of"] == "45 min" and seen["share"] == 89
    assert seen["steps"] == [True, True, False] and seen["done"] == 2
    assert [g["words"] for g in seen["grasp"]] == ["Not yet", "In part", "Mostly", "All of it"]
    assert not any(g["said"] for g in seen["grasp"]) and seen["said"] == 0


def test_no_length_chosen_is_a_whole_one(tmp_path):
    sub = _ended(tmp_path, _plan(tmp_path), goal=0)
    seen = service.session_done_view(tmp_path, sub, NOW + timedelta(minutes=41))["sum"]
    assert seen["of"] == "" and seen["share"] == 100 and seen["steps"] == []


def test_what_was_understood_is_kept_at_once_and_taken_back(tmp_path):
    sub = service.say_grasp(tmp_path, _ended(tmp_path, _plan(tmp_path)), "3")
    assert _post(tmp_path, sub).data["grasp"] == 3
    said = service.session_done_view(tmp_path, sub, NOW + timedelta(minutes=41))["sum"]
    assert [g["key"] for g in said["grasp"] if g["said"]] == [3] and said["said"] == 3
    # The page of the diary, saved after, says the session in full and keeps the answer.
    fresh, post = service.log_session(tmp_path, sub, {"title": "Sheet 4"}, now=NOW + timedelta(minutes=50))
    assert post.data["grasp"] == 3 and post.data["title"] == "Sheet 4"
    assert service.say_grasp(tmp_path, fresh, "1") is fresh  # its page is closed: nothing to answer
    again = service.say_grasp(tmp_path, sub, "0")
    assert service.session_done_view(tmp_path, again, NOW + timedelta(minutes=41))["sum"]["said"] == 0
    for made_up in ("5", "", "yes"):
        with pytest.raises(service.InvalidInput):
            service.say_grasp(tmp_path, sub, made_up)


def test_nobody_else_is_told_what_was_understood(tmp_path):
    """The owner's yes was for a question whose answer its student alone sees, whoever sees the session."""
    sub = service.say_grasp(tmp_path, _ended(tmp_path, _plan(tmp_path)), "1")
    post = _post(tmp_path, sub)
    told = {"now": NOW, "zone": service._zone("Europe/Paris")}
    assert service.post_card(post, viewer=sub.token, **told)["grasp"] == "Not yet"
    for other in ("somebody-else", None):
        assert service.post_card(post, viewer=other, **told)["grasp"] == ""
    template = (Path(service.__file__).parent / "web/templates/_post.html").read_text(encoding="utf-8")
    assert re.search(r"\{% if p\.grasp %\}.*for you only", template)


def test_a_self_test_and_a_short_session_are_not_asked(tmp_path):
    plan = _plan(tmp_path)
    short = _ended(tmp_path, plan, minutes=service.FOCUS_KEPT_LEAST - 1)
    assert service.session_done_view(tmp_path, short, NOW + timedelta(minutes=5))["sum"]["grasp"] == []
    assert service.say_grasp(tmp_path, short, "2") is short and not social.posts_of(
        service.Store(tmp_path), plan.token, "session"
    )
    assert service._session_sum({"minutes": 30}, asks=False)["grasp"] == []


def test_the_steps_of_a_session_without_an_aim_are_kept(tmp_path):
    """AUDIT 355: written in the running session, where nothing asks for an aim, they were lost at its end."""
    sub = _ended(tmp_path, _plan(tmp_path), steps=("Read it", "Do it"), done=1)
    post = _post(tmp_path, sub)
    assert post.data["steps"] == [{"text": "Read it", "done": True}, {"text": "Do it", "done": False}]
    assert post.data["aim"] == "" and post.data["finished"] == "partly"
    _fresh, saved = service.log_session(tmp_path, sub, {"title": "x"}, now=NOW + timedelta(minutes=50))
    assert len(saved.data["steps"]) == 2


def test_the_page_asks_in_a_tap_and_answers_usefully(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _ended(tmp_path, _plan(tmp_path), aim="Sheet 4", steps=("Read it", "Do it"), done=1)
    at, clock = f"/p/{sub.token}", NOW + timedelta(minutes=41)
    config = Config(store=tmp_path, clock=lambda: clock, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"{at}/log").text)
        assert '<section class="card run-sum">' in page and "<h2>Algebra 3</h2>" in page
        assert 'aria-label="40 min of 45 min"' in page and "1 of 2 steps ticked" in page
        assert "How much of it did you understand?" in page and "Only you see it" in page
        # Without the script the answer comes back to the page; with it, its own part is drawn again.
        sent = web.post(f"{at}/log/grasp", data={"grasp": "1"}, follow_redirects=False)
        assert sent.status_code == 303 and sent.headers["location"] == f"{at}/log#run-grasp"
        page = unescape(web.get(f"{at}/log").text)
        asked = page[page.index('id="run-grasp"') :].split("</form>")[0]
        assert 'name="grasp" value="0" class="btn btn-sm btn-primary" aria-pressed="true">Not yet<' in asked
        assert "data-spark" in asked and "Ask me one question at a time" in asked
        web.post(f"{at}/log/grasp", data={"grasp": "4"})
        assert "a self-test in a few days will tell" in unescape(web.get(f"{at}/log").text)
        assert web.post(f"{at}/log/grasp", data={"grasp": "9"}).status_code == 400
        assert "All of it" in unescape(web.get(f"{at}/you/activities").text)
        private = unescape(web.get("/privacy").text)
        assert "How much of it you say you understood is always yours alone." in private
