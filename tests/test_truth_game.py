"""
True or false, the second mini-game (DECISIONS.md D261). The owner: "maybe we can make more mini-games!!!";
"now work on more mini-games".

What must hold: a course's cards become ten statements, each a card's question with its own answer or
another card's, and the page knows which; a course needs four cards to play; the best round is the one
with the most right, then the fastest, kept per course; no card's memory changed, no points given. On a
deck here; on the lectures, whose sentences the model writes (D360), in `test_lecture_questions.py`.
"""

from __future__ import annotations

import re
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
    cards.add(where, sub.token, "Algebra 3", [(f"Question {n}?", f"Answer {n}") for n in range(5)], NOW)
    cards.add(where, sub.token, "Analysis 3", [(f"Limit {n}?", f"Epsilon {n}") for n in range(3)], NOW)
    return sub


def test_a_round_is_ten_statements_true_or_false_from_a_course_with_four_cards(tmp_path):
    sub = _plan(tmp_path)
    view = service.truth_view(tmp_path, sub, NOW)
    # Analysis 3 has three cards: not enough for a false answer from three others.
    assert view["courses"] == ["Algebra 3"] and view["ready"]
    assert view["rounds"] == service.TRUTH_ROUNDS == len(view["statements"])
    for st in view["statements"]:
        own = st["front"].replace("Question", "Answer").rstrip("?")
        assert st["back"] == own and (st["shown"] == own) is st["true"]
    # Over many rounds both kinds come up.
    kinds = {st["true"] for _ in range(20) for st in service.truth_view(tmp_path, sub, NOW)["statements"]}
    assert kinds == {True, False}
    assert service.truth_view(tmp_path, sub, NOW, course="Analysis 3")["course"] == "Algebra 3"


def test_the_best_is_the_most_right_then_the_fastest_and_no_card_changes(tmp_path):
    sub = _plan(tmp_path)
    before = [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)]
    first, result = service.finish_truth(sub, "Algebra 3", 8, 10, 12.0)
    assert result["new_best"] and result["best"] == {"right": 8, "time": 12.0} and result["played"] == 1
    second, result = service.finish_truth(first, "Algebra 3", 7, 10, 5.0)  # fewer right, though faster
    assert not result["new_best"] and result["best"] == {"right": 8, "time": 12.0}
    third, result = service.finish_truth(second, "algebra 3", 8, 10, 9.04)  # as many right, faster
    assert result["new_best"] and result["best"] == {"right": 8, "time": 9.0}
    assert service.truth_view(tmp_path, third, NOW)["best"]["right"] == 8
    assert [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)] == before
    # A lecture's statements alone may make a round shorter than ten, of four at least (D271, D360).
    for bad in ((11, 10, 5.0), (5, 11, 5.0), (3, 3, 5.0), (5, 10, 0.0)):
        with pytest.raises(service.InvalidInput):
            service.finish_truth(sub, "Algebra 3", *bad)


def test_the_page_shows_one_statement_and_keeps_a_round(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/truth").text)
        assert page.count("data-statement") == 10
        shown = re.findall(r'data-statement data-key="c[^"]+t" data-true="[01]"( hidden)?', page)
        assert len(shown) == 10 and shown.count(" hidden") == 9
        assert 'data-row="{n} in a row"' in page and "gives no points" in page
        assert f'href="/p/{sub.token}/play/truth"' in unescape(web.get(f"/p/{sub.token}/play").text)
        kept = web.post(
            f"/p/{sub.token}/play/truth",
            data={"course": "Algebra 3", "right": "9", "rounds": "10", "seconds": "7.12"},
        )
        assert kept.json() == {
            "right": 9,
            "rounds": 10,
            "time": 7.1,
            "best": {"right": 9, "time": 7.1},
            "new_best": True,
            "played": 1,
        }
        bad = web.post(f"/p/{sub.token}/play/truth", data={"course": "Algebra 3", "right": "x"})
        assert bad.status_code == 400
        assert "Your best: 9/10" in unescape(web.get(f"/p/{sub.token}/play/truth").text)
