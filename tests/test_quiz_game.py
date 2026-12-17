"""
Quiz and Mix (DECISIONS.md D264). The owner: "yes, quizzes made automatically, and the user can choose
which to train on or to mix the kinds of games; great for definitions, but of course it does not replace
real study sessions".

What must hold: a quiz round is ten questions from a course with four cards, each with four answers of
which one, its own, is right; a mix round holds quiz questions and true-or-false statements; the page
marks the one right button of each round; the best round is the most right then the fastest, kept per
course and per kind; no card's memory changes; the page says it does not replace a study session.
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
    cards.add(where, sub.token, "Algebra 3", [(f"Question {n}?", f"Answer {n}") for n in range(6)], NOW)
    cards.add(where, sub.token, "Analysis 3", [(f"Limit {n}?", f"Epsilon {n}") for n in range(3)], NOW)
    return sub


def test_a_quiz_round_is_ten_questions_with_four_answers_one_right(tmp_path):
    sub = _plan(tmp_path)
    view = service.quiz_view(tmp_path, sub, NOW)
    assert view["kind"] == "quiz" and view["courses"] == ["Algebra 3"] and view["ready"]
    assert view["count"] == len(view["rounds"]) == service.TRUTH_ROUNDS
    for r in view["rounds"]:
        assert r["kind"] == "quiz" and len(r["options"]) == service.QUIZ_OPTIONS
        texts = [o["text"] for o in r["options"]]
        assert len(set(texts)) == service.QUIZ_OPTIONS  # four different answers
        right = [o["text"] for o in r["options"] if o["right"]]
        assert right == [r["back"]] == [r["front"].replace("Question", "Answer").rstrip("?")]
    # A course with three cards cannot give three wrong answers: not offered.
    assert service.quiz_view(tmp_path, sub, NOW, course="Analysis 3")["course"] == "Algebra 3"
    assert service.quiz_view(tmp_path, sub, NOW, kind="anything")["kind"] == "quiz"


def test_a_mix_round_holds_both_kinds(tmp_path):
    sub = _plan(tmp_path)
    rounds = [r for _ in range(10) for r in service.quiz_view(tmp_path, sub, NOW, kind="mix")["rounds"]]
    kinds = {r["kind"] for r in rounds}
    assert kinds == {"quiz", "truth"}
    for _ in range(5):
        for r in service.quiz_view(tmp_path, sub, NOW, kind="mix")["rounds"]:
            if r["kind"] == "truth":
                own = r["front"].replace("Question", "Answer").rstrip("?")
                assert r["back"] == own and (r["shown"] == own) is r["true"]


def test_the_best_is_kept_per_kind_and_no_card_changes(tmp_path):
    sub = _plan(tmp_path)
    before = [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)]
    first, result = service.finish_quiz(sub, "quiz", "Algebra 3", 8, 10, 20.0)
    assert result["new_best"] and result["best"] == {"right": 8, "time": 20.0}
    second, result = service.finish_quiz(first, "mix", "Algebra 3", 6, 10, 30.0)
    assert result["new_best"]  # its own record, apart from the quiz's
    assert service.quiz_view(tmp_path, second, NOW)["best"] == {"right": 8, "time": 20.0, "played": 1}
    assert service.quiz_view(tmp_path, second, NOW, kind="mix")["best"]["right"] == 6
    assert [(c.id, c.due, c.reps) for c in cards.of(service._store(tmp_path), sub.token)] == before
    # D271: a round of the model's questions alone has four to ten; fewer or more is not a round.
    for kind, right, rounds in (("truth", 5, 10), ("quiz", 11, 10), ("mix", 2, 3), ("mix", 5, 11)):
        with pytest.raises(service.InvalidInput):
            service.finish_quiz(sub, kind, "Algebra 3", right, rounds, 10.0)


def test_the_page_marks_one_right_button_a_round_and_keeps_a_round(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        for kind in ("quiz", "mix"):
            page = unescape(web.get(f"/p/{sub.token}/play/quiz?kind={kind}").text)
            assert page.count("data-round") == 10 and page.count("data-round hidden") == 9
            rounds = page.split("data-round")[1:]
            for r in rounds:
                body = r.split("data-quiz-end")[0]
                assert body.count('data-right="1"') == 1
            assert "does not replace a study session" in page
        page = unescape(web.get(f"/p/{sub.token}/play/quiz?kind=quiz").text)
        assert page.count('class="quiz-option"') == 40
        kept = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "mix", "course": "Algebra 3", "right": "7", "rounds": "10", "seconds": "25.04"},
        )
        assert kept.json()["new_best"] and kept.json()["best"] == {"right": 7, "time": 25.0}
        bad = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "truth", "course": "Algebra 3", "right": "7", "rounds": "10", "seconds": "5"},
        )
        assert bad.status_code == 400
        assert "Your best: 7/10" in unescape(web.get(f"/p/{sub.token}/play/quiz?kind=mix").text)
        # Flashcards offers the mix in one tap.
        assert f'href="/p/{sub.token}/play/quiz?kind=mix"' in unescape(web.get(f"/p/{sub.token}/cards").text)
