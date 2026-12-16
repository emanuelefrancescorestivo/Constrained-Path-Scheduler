"""
Match, the first mini-game (DECISIONS.md D257): the student's own flashcards in two shuffled columns,
paired against the clock; the best score per course kept; no card's memory changed, no points given.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import cards, service

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _plan(tmp_path) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    where = service._store(tmp_path)
    cards.add(where, sub.token, "Algebra 3", [(f"Question {n}?", f"Answer {n}") for n in range(8)], NOW)
    cards.add(where, sub.token, "Algebra 3", [("A very long question " + "x" * 120, "Short")], NOW)
    cards.add(where, sub.token, "Analysis 3", [("Limit?", "Epsilon")], NOW)
    return sub


def test_a_round_pairs_up_to_six_short_cards_of_a_course_with_enough(tmp_path):
    sub = _plan(tmp_path)
    view = service.match_view(tmp_path, sub, NOW)
    # Analysis 3 has one card: not enough for a round, so it is not offered.
    assert view["courses"] == ["Algebra 3"] and view["course"] == "Algebra 3"
    assert view["ready"] and view["pairs"] == service.MATCH_PAIRS == len(view["fronts"]) == len(view["backs"])
    assert {f["key"] for f in view["fronts"]} == {b["key"] for b in view["backs"]}
    pairs = {f["key"]: f["text"] for f in view["fronts"]}
    for b in view["backs"]:
        assert pairs[b["key"]].replace("Question", "Answer").rstrip("?") == b["text"]
    assert all(len(f["text"]) <= service.MATCH_SIDE_MOST for f in view["fronts"])
    assert service.match_view(tmp_path, sub, NOW, course="Analysis 3")["course"] == "Algebra 3"


def test_the_best_score_is_kept_and_a_round_changes_no_card(tmp_path):
    sub = _plan(tmp_path)
    before = [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)]
    first, result = service.finish_match(sub, "Algebra 3", 20.0, 2, 6)
    assert result == {"score": 30.0, "best": 30.0, "new_best": True, "played": 1}
    second, result = service.finish_match(first, "Algebra 3", 31.0, 0, 6)
    assert result == {"score": 31.0, "best": 30.0, "new_best": False, "played": 2}
    third, result = service.finish_match(second, "algebra 3", 12.25, 0, 6)
    assert result["new_best"] and result["best"] == 12.2
    assert service.match_view(tmp_path, third, NOW)["best"] == 12.2
    assert [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)] == before
    for bad in ((0.0, 0, 6), (10.0, 0, 2), (10.0, -1, 6)):
        with pytest.raises(service.InvalidInput):
            service.finish_match(sub, "Algebra 3", *bad)


def test_the_page_draws_the_board_and_keeps_a_round(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/match").text)
        assert page.count('class="match-tile"') == 6 and page.count('class="match-tile is-answer"') == 6
        assert "play.js" in page and "gives no points" in page
        # D264: Flashcards offers the mix and the games' page, which has Match.
        assert f'href="/p/{sub.token}/play"' in unescape(web.get(f"/p/{sub.token}/cards").text)
        assert f'href="/p/{sub.token}/play/match"' in unescape(web.get(f"/p/{sub.token}/play").text)
        kept = web.post(
            f"/p/{sub.token}/play/match",
            data={"course": "Algebra 3", "seconds": "18.4", "mistakes": "1", "pairs": "6"},
        )
        assert kept.json() == {"score": 23.4, "best": 23.4, "new_best": True, "played": 1}
        assert (
            web.post(f"/p/{sub.token}/play/match", data={"course": "Algebra 3", "seconds": "x"}).status_code
            == 400
        )
        assert "Your best" in web.get(f"/p/{sub.token}/play/match").text
