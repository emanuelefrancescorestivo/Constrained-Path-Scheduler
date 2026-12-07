"""
Head to head with a friend (DECISIONS.md D219), after a gym log's "Compare". What must
hold: only a friend of the student's league (both follow each other and both play) can be
compared with; the courses they share are matched by the words of their names, each with
both memory ranks and a trophy for the higher; the week's rows are the league's own numbers
and the streak; a tie has no trophy; leaving the league closes it; the profile and the
league's table lead to it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


def _plan(where, courses):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, date(2027, 1, 26), familiarity=3) for c in courses],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    return sub


def _join(where, sub, handle):
    form = {"handle": handle, "university": "University of Bologna", "year": "2", "old_enough": "1"}
    service.save_profile(where, sub.token, form, tz=sub.options["tz"])


def _friends(where, a, b, handle_a, handle_b):
    service.follow(where, a.token, handle_b)
    service.answer_follow(where, b.token, handle_a, accept=True)
    service.follow(where, b.token, handle_a)
    service.answer_follow(where, a.token, handle_b, accept=True)


def _answer(where, sub, n, answer="most"):
    """The plan's first `n` self-tests answered; the subscription, saved, and the last moment."""
    plan = service.PlanReport.from_dict(sub.plan)
    tests = [s for s in plan.sessions if s.kind in ("review", "first review")][:n]
    for test in tests:
        after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
        sub = service.report_session(sub, service.session_id(test), answer, now=after)
    service.save_subscription(where, sub)
    return sub, after


@pytest.fixture
def pair(tmp_path):
    ada = _plan(tmp_path, ("Algebra 3", "Analysis 3"))
    bea = _plan(tmp_path, ("Algebra 3 (MATH-301)", "Probability"))
    _join(tmp_path, ada, "ada")
    _join(tmp_path, bea, "bea")
    return tmp_path, ada, bea


def test_only_a_friend_of_the_league_can_be_compared_with(pair):
    where, ada, bea = pair
    assert service.compare_view(where, ada, "bea", START) is None  # not friends yet
    service.follow(where, ada.token, "bea")
    service.answer_follow(where, bea.token, "ada", accept=True)
    assert service.compare_view(where, ada, "bea", START) is None  # one way only
    service.follow(where, bea.token, "ada")
    service.answer_follow(where, ada.token, "bea", accept=True)
    assert service.compare_view(where, ada, "bea", START) is not None
    gone = service.set_league(service.load_subscription(where, bea.token), False)
    service.save_subscription(where, gone)
    assert service.compare_view(where, ada, "bea", START) is None  # bea left the league
    assert service.compare_view(where, service.set_league(ada, False), "bea", START) is None


def test_the_courses_they_share_carry_both_ranks_and_a_trophy_for_the_higher(pair):
    where, ada, bea = pair
    _friends(where, ada, bea, "ada", "bea")
    ada, at_ada = _answer(where, ada, 3)
    bea, at_bea = _answer(where, bea, 1)
    at = max(at_ada, at_bea)
    view = service.compare_view(where, ada, "bea", at)
    assert [r["label"] for r in view["courses"]] == [
        "Algebra 3"
    ]  # "Analysis 3" and "Probability" are not shared
    algebra = view["courses"][0]
    me, them = algebra["me"], algebra["them"]
    assert me and them  # both answered a self-test of it: both ranked
    expected = "" if me["step"] == them["step"] else "me" if me["step"] > them["step"] else "them"
    assert algebra["crown"] == expected
    labels = [r["label"] for r in view["week"]]
    assert labels == ["points this week", "days studied this week", "days in a row", "memory rank"]
    rank_row = view["week"][3]
    assert rank_row["me"] is None and rank_row["crown"] == ""  # under ten topics: no rank, no trophy
    assert view["crowns"]["me"] >= 1 and view["them"]["handle"] == "bea"
    # Seen from the other side, the trophy changes sides.
    other = service.compare_view(where, bea, "ada", at)
    flipped = {"me": "them", "them": "me", "": ""}[expected]
    assert other["courses"][0]["crown"] == flipped and other["courses"][0]["label"] == "Algebra 3 (MATH-301)"


def test_a_tie_has_no_trophy():
    row = service._crowned("days in a row", {"value": 4}, {"value": 4})
    assert row["crown"] == ""
    assert service._crowned("x", {"value": 5}, {"value": 4})["crown"] == "me"
    assert service._crowned("x", None, {"value": 4})["crown"] == ""


def test_the_profile_and_the_league_lead_to_the_head_to_head(pair):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    where, ada, bea = pair
    config = Config(store=where, clock=lambda: START, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        closed = web.get(f"/p/{ada.token}/u/bea/compare")
        assert closed.status_code == 404 and "when you both play the league" in unescape(closed.text)
        assert "Compare with me" not in unescape(web.get(f"/p/{ada.token}/u/bea").text)
        _friends(where, ada, bea, "ada", "bea")
        profile = unescape(web.get(f"/p/{ada.token}/u/bea").text)
        assert f'href="/p/{ada.token}/u/bea/compare"' in profile and "Compare with me" in profile
        page = unescape(web.get(f"/p/{ada.token}/u/bea/compare").text)
        assert "You and @bea" in page and "Courses you share" in page and "Algebra 3" in page
        assert "never a mark, an exam, a plan or a note" in page
        community = unescape(web.get(f"/p/{ada.token}/community").text)
        assert f'href="/p/{ada.token}/u/bea/compare"' in community  # the league's table
