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

import re
from datetime import UTC, datetime, timedelta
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
            # D292: each round carries its key, for what was missed.
            assert (
                page.count("data-round") == 10
                and len(re.findall(r'data-round data-key="[^"]*" hidden', page)) == 9
            )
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


# --------------------------------------------------------------------------- #
# AUDIT 201: every question in turn, not the latest week's ten every round
# --------------------------------------------------------------------------- #


def _written(n: int, lean: bool = False) -> list[dict]:
    """The model's questions as `_week_questions` gives them: four answers, the first right."""
    rounds = []
    for i in range(n):
        texts = [f"Right {i}", f"Wrong {i}a", f"Wrong {i}b", "All of the above" if lean else f"Wrong {i}c"]
        options = [{"text": t, "right": k == 0} for k, t in enumerate(texts)]
        rounds.append(
            {"kind": "quiz", "front": f"Week question {i}?", "options": options, "back": "Why", "ai": True}
        )
    return rounds


def _model_only(monkeypatch, written: list[dict]) -> None:
    monkeypatch.setattr(service, "topic_courses", lambda sub: ["Algebra 3"])
    monkeypatch.setattr(service, "_week_questions", lambda store, sub, course: [dict(q) for q in written])


def test_rounds_give_every_question_before_one_comes_back(tmp_path, monkeypatch):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _model_only(monkeypatch, _written(18))  # three weeks of six
    given: list[str] = []
    for minute in range(2):
        view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")
        fronts = [r["front"] for r in view["rounds"]]
        assert len(fronts) == len(set(fronts)) == service.TRUTH_ROUNDS  # never twice in a round
        given += fronts
        sub = service.games_served(sub, [r["key"] for r in view["rounds"]], NOW + timedelta(minutes=minute))
    assert len(set(given[:18])) == 18  # the eighteen before any again
    again = {r["front"] for r in service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")["rounds"]}
    assert set(given[:10]) - set(given[10:]) <= again  # then the ones given longest ago


def test_mix_plays_the_models_questions_as_true_or_false_too(tmp_path, monkeypatch):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _model_only(monkeypatch, _written(12))
    seen_truth = set()
    for _ in range(6):
        view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3", kind="mix")
        fronts = [r["front"] for r in view["rounds"]]
        assert len(fronts) == len(set(fronts))  # one question at most once a round, either way
        for r in view["rounds"]:
            if r["kind"] == "truth":
                n = r["front"].split()[-1].rstrip("?")
                assert r["back"] == f"Right {n}" and r["true"] is (r["shown"] == f"Right {n}")
                seen_truth.add(r["shown"])
        sub = service.games_served(sub, [r["key"] for r in view["rounds"]], NOW)
    assert any(s.startswith("Wrong") for s in seen_truth) and any(s.startswith("Right") for s in seen_truth)


def test_an_answer_that_leans_on_the_others_is_not_played_alone(tmp_path, monkeypatch):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _model_only(monkeypatch, _written(8, lean=True))
    for _ in range(5):
        view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3", kind="mix")
        assert {r["kind"] for r in view["rounds"]} == {"quiz"}  # "All of the above" means nothing alone


def test_the_page_remembers_what_it_gave_and_forgets_the_oldest(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert web.get(f"/p/{sub.token}/play/quiz").status_code == 200
    seen = service.load_subscription(tmp_path, sub.token).options["games_seen"]
    assert len(seen) == 6  # Algebra's six cards, then four again: nothing new to remember
    many = service.games_served(sub, [f"k{i}" for i in range(service.GAMES_SEEN_KEPT + 50)], NOW)
    assert len(many.options["games_seen"]) == service.GAMES_SEEN_KEPT


# --------------------------------------------------------------------------- #
# D292: a week of the course, what was missed first, a wrong answer waits
# --------------------------------------------------------------------------- #


def _weeks_of(monkeypatch, weeks: dict[str, int]) -> None:
    """The model's questions over several weeks, `weeks` giving each Monday its number of questions."""
    written = []
    for monday, n in weeks.items():
        for q in _written(n):
            written.append({**q, "front": f"{monday} {q['front']}", "week": monday})
    _model_only(monkeypatch, written)


def test_a_round_can_be_one_week_and_a_week_too_small_is_not_offered(tmp_path, monkeypatch):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _weeks_of(monkeypatch, {"2026-09-14": 6, "2026-09-21": 8, "2026-09-28": 2})
    view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")
    assert [w["value"] for w in view["weeks"]] == ["2026-09-14", "2026-09-21"]  # two questions are no round
    assert all(w["label"] for w in view["weeks"]) and view["week"] == ""
    assert {r["front"][:10] for r in view["rounds"]} >= {"2026-09-14", "2026-09-21"}
    one = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3", week="2026-09-21")
    assert one["week"] == "2026-09-21" and one["count"] == 8
    assert {r["front"][:10] for r in one["rounds"]} == {"2026-09-21"}
    assert service.quiz_view(tmp_path, sub, NOW, course="Algebra 3", week="2026-09-28")["week"] == ""
    # One week holding everything offers no choice.
    _weeks_of(monkeypatch, {"2026-09-14": 12})
    assert service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")["weeks"] == []


def test_what_a_round_missed_comes_back_first(tmp_path, monkeypatch):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _model_only(monkeypatch, _written(30))
    first = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")
    sub = service.games_served(sub, [r["key"] for r in first["rounds"]], NOW)
    wrong = [r["key"] for r in first["rounds"][:3]]
    sub = service.games_missed(sub, [*wrong, "never-given"])
    assert "never-given" not in sub.options["games_seen"]
    second = {r["key"] for r in service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")["rounds"]}
    assert set(wrong) <= second  # ahead of the twenty never given; the seven right ones wait


def test_the_page_offers_the_weeks_and_takes_what_was_missed(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    _weeks_of(monkeypatch, {"2026-09-14": 6, "2026-09-21": 8})
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/quiz?course=Algebra 3&week=2026-09-14").text)
        assert "week-chips" in page and "Everything" in page and 'week=2026-09-21"' in page
        assert 'aria-current="page">' + "Week" in page or "2026-09-14" in page
        assert page.count("data-round") == 6 and page.count('data-key="') == 6
        assert "data-quiz-missed" in page and 'data-next="Next"' in page
        assert '&week=2026-09-14">Play again' in page  # the same week again
        key = page.split('data-key="')[1].split('"')[0]
        kept = web.post(
            f"/p/{sub.token}/play/quiz",
            data={
                "kind": "quiz",
                "course": "Algebra 3",
                "right": "5",
                "rounds": "6",
                "seconds": "20",
                "missed": key,
            },
        )
        assert kept.status_code == 200
    assert service.load_subscription(tmp_path, sub.token).options["games_seen"][key] == ""
