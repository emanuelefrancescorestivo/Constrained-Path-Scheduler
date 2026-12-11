"""
Points for flashcards, and the day's cards in the community (DECISIONS.md D249). The owner,
2026-12-11: "reviewing flashcards gives points and shows in the community to other students, so
people are keener to recall definitions in their free time". What must hold: +1 a card answered,
each card once a day, at most `CARD_POINTS_A_DAY` a day; the points count in the level and in
the week's league, and a day of cards is a day studied; at the end of a review the day's points
are said, and one tap shares the day's cards as a post (one a day, renewed, its counts the app's,
shown to followers), which a follower sees in their feed; without a handle there is no share.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import cards, service, social
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # a Tuesday, 18:00 in Paris


def _plan(where):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", date(2027, 1, 26), familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    return sub


def _join(where, sub, handle):
    form = {"handle": handle, "university": "University of Bologna", "year": "2", "old_enough": "1"}
    service.save_profile(where, sub.token, form, tz=sub.options["tz"])


def _deck(where, sub, n, course="Algebra 3"):
    paste = "\n".join(f"Question {k}? | Answer {k}." for k in range(n))
    service.add_cards(where, sub, {"course": course, "paste": paste}, now=NOW - timedelta(days=1))
    return [c.id for c in cards.of(Store(where), sub.token, course)]


def _review(where, sub, ids, grade="good", at=NOW):
    for k, card in enumerate(ids):
        service.answer_card(where, sub, card, grade, now=at + timedelta(seconds=k))


@pytest.fixture
def ada(tmp_path):
    sub = _plan(tmp_path)
    _join(tmp_path, sub, "ada")
    return tmp_path, sub


def test_a_card_answered_is_a_point_once_a_day_up_to_twenty(ada):
    where, sub = ada
    ids = _deck(where, sub, 25)
    _review(where, sub, ids[:3], grade="again")
    _review(where, sub, ids[:3], at=NOW + timedelta(minutes=10))  # the same cards back: no more points
    today = NOW.astimezone(service._zone("Europe/Paris")).date()
    assert service.card_points(where, sub) == {today: 3}
    _review(where, sub, ids[3:], at=NOW + timedelta(minutes=20))
    assert (
        service.card_points(where, sub) == {today: service.CARD_POINTS_A_DAY}
        and service.CARD_POINTS_A_DAY == 20
    )
    answered, recalled, courses = cards.answered_by_day(
        Store(where), sub.token, service._zone("Europe/Paris")
    )[today]
    assert (answered, recalled, courses) == (25, 22, ["Algebra 3"])  # recalled at the day's first answer
    _review(where, sub, ids[:5], at=NOW + timedelta(days=1))
    assert service.card_points(where, sub)[today + timedelta(days=1)] == 5


def test_card_points_count_in_the_level_and_the_league_and_a_day_of_cards_is_a_day_studied(ada):
    where, sub = ada
    bea = _plan(where)
    _join(where, bea, "bea")
    service.follow(where, sub.token, "bea")
    service.answer_follow(where, bea.token, "ada", accept=True)
    service.follow(where, bea.token, "ada")
    service.answer_follow(where, sub.token, "bea", accept=True)
    sub = service.set_league(sub, True)
    service.save_subscription(where, sub)
    bea = service.set_league(bea, True)
    service.save_subscription(where, bea)
    before = service.crest_of(where, sub)["points"]
    _review(where, sub, _deck(where, sub, 12))
    assert service.crest_of(where, sub)["points"] == before + 12
    monday = date(2026, 9, 28)
    assert service._week_points(where, sub, monday) == (12, 1)
    assert service._week_points(where, sub, monday + timedelta(days=7)) == (0, 0)  # not next week's
    view = service.league_view(where, sub, NOW)
    mine = next(r for r in view["rows"] if r["me"])
    assert mine["points"] == 12 and view["rule"]["cards"] == 20


def test_the_day_s_cards_are_shared_in_one_tap_and_a_follower_sees_them(ada):
    where, sub = ada
    bea = _plan(where)
    _join(where, bea, "bea")
    service.follow(where, bea.token, "ada")
    service.answer_follow(where, sub.token, "bea", accept=True)
    ids = _deck(where, sub, 8)
    config = Config(store=where, clock=lambda: NOW + timedelta(hours=1), background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        empty = web.get(f"/p/{sub.token}/cards/review").text
        assert "points today from your cards" not in empty  # nothing answered yet
        assert web.post(f"/p/{sub.token}/cards/share").status_code == 400
        _review(where, sub, ids[:6])
        service.answer_card(where, sub, ids[6], "again", now=NOW + timedelta(minutes=1))
        for card in ids:  # the rest answered, so the queue ends
            service.answer_card(where, sub, card, "easy", now=NOW + timedelta(minutes=30))
        end = web.get(f"/p/{sub.token}/cards/review").text
        assert "+8" in end and "points today from your cards" in end and "Show your followers" in end
        shared = web.post(f"/p/{sub.token}/cards/share", follow_redirects=False)
        assert shared.status_code == 303 and "/post/" in shared.headers["location"]
        post = social.posts_of(Store(where), sub.token, "cards")[0]
        assert post.visibility == "followers" and post.data == {
            "answered": 8,
            "recalled": 7,
            "points": 8,
            "courses": ["Algebra 3"],
            "photos": [],
        }
        assert "Update your post" in web.get(f"/p/{sub.token}/cards/review").text
        # Shared again later that day: the same post, its counts renewed, its kudos kept.
        social.toggle_kudos(Store(where), bea.token, post)
        more = [c for c in _deck(where, sub, 12) if c not in ids]
        _review(where, sub, more, at=NOW + timedelta(minutes=40))
        web.post(f"/p/{sub.token}/cards/share")
        again = social.posts_of(Store(where), sub.token, "cards")
        assert [p.id for p in again] == [post.id] and again[0].data["answered"] == 20
        assert again[0].data["points"] == service.CARD_POINTS_A_DAY
        assert social.kudos_of(Store(where), [post.id], bea.token)[post.id][0] == 1
        feed = web.get(f"/p/{bea.token}/community").text
        assert "@ada" in feed and "cards reviewed" in feed and "+20" in feed


def test_without_a_handle_the_points_are_said_and_nothing_is_shared(tmp_path):
    sub = _plan(tmp_path)
    _review(tmp_path, sub, _deck(tmp_path, sub, 2))
    view = service.card_review_view(tmp_path, sub, NOW + timedelta(hours=1))
    assert view["card"] is None and view["points_today"] == 2 and not view["can_share"]
    with pytest.raises(service.InvalidInput):
        service.share_cards_day(tmp_path, sub, now=NOW + timedelta(hours=1))
