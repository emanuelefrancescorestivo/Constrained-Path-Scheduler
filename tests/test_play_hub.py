"""
Revise and play at hand (DECISIONS.md D262). The owner: "where can one access the games? … the user
must have at their fingertips the occasion to revise and play".

What must hold: once a course has enough short cards, Today offers the games one tap away under the
cards to review, as does the end of a review; the games' page lists each game with its best round by
course and is in the sidebar; with no cards, Today offers no game.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import cards, service
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _web(tmp_path) -> TestClient:
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_today_and_the_end_of_a_review_offer_the_games_once_there_are_cards(tmp_path):
    ics = SEMESTER.read_bytes()
    for name in service.topic_courses(service.start_subscription(tz="Europe/Paris", ics=ics, now=NOW)):
        ics = ics.replace(name.encode(), b"History of Art")
    law = service.start_subscription(tz="Europe/Paris", ics=ics, now=NOW)
    service.save_subscription(tmp_path, law)
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    with _web(tmp_path) as web:
        assert 'class="play-strip"' not in web.get(f"/p/{law.token}").text  # no cards, no game
        assert service.games_view(tmp_path, law) == {
            "match": [],
            "truth": [],
            "quiz": [],
            "mix": [],
            "gap": [],  # D307
            "figures": [],  # D308
            "any": False,
            "consent": False,  # D360: no lecture either, whose questions would wait for a yes to AI
        }
        # D345: a course of mathematics, statistics, programming or machine learning has drawings to play on
        # from the first day, by its name.
        games = service.games_view(tmp_path, sub)
        assert {g["course"] for g in games["figures"]} == set(service.topic_courses(sub)) and games["any"]
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert f'href="/p/{sub.token}/play/figures"' in today and "/play/quiz" not in today
        cards.add(
            service._store(tmp_path), sub.token, "Algebra 3", [(f"Q{n}?", f"A{n}") for n in range(3)], NOW
        )
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert f'href="/p/{sub.token}/play"' in today  # three cards: Match, on the games' page
        assert f'href="/p/{sub.token}/play/quiz' not in today  # Quiz and Mix need four
        cards.add(service._store(tmp_path), sub.token, "Algebra 3", [("Q3?", "A3")], NOW)
        today = unescape(web.get(f"/p/{sub.token}").text)
        # D264: the mix first, then the quiz, then every game.
        assert today.index(f'href="/p/{sub.token}/play/quiz?kind=mix"') < today.index(
            f'href="/p/{sub.token}/play/quiz"'
        )
        # A review done: play on.
        for card in cards.of(service._store(tmp_path), sub.token):
            service.answer_card(tmp_path, sub, card.id, "good", now=NOW)
        done = unescape(web.get(f"/p/{sub.token}/cards/review").text)
        assert "All done for now" in done and "course=" not in done.split('class="play-strip"')[1][:600]
        assert f'href="/p/{sub.token}/play/quiz?kind=mix"' in done and f'href="/p/{sub.token}/play"' in done


def test_the_games_page_lists_each_game_with_its_best_by_course(tmp_path):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    cards.add(service._store(tmp_path), sub.token, "Algebra 3", [(f"Q{n}?", f"A{n}") for n in range(5)], NOW)
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.finish_match(s, "Algebra 3", 14.0, 1, 5)[0]
    )
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.finish_truth(s, "Algebra 3", 9, 10, 7.0)[0]
    )
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.finish_quiz(s, "mix", "Algebra 3", 8, 10, 21.0)[0]
    )
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}/play").text)
    assert "Games" in page and "Algebra 3: 19.0 s" in page and "Algebra 3: 9/10 · 7.0 s" in page
    assert "Algebra 3: 8/10 · 21.0 s" in page and f'href="/p/{sub.token}/play/quiz?kind=mix"' in page
    assert "they give no points" in page
