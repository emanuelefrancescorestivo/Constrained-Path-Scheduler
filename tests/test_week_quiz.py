"""
The class's material by the strongest model, and a week's quiz and curiosities (DECISIONS.md D270, D271).
The owner: "se dici che possiamo creare le flashcard etc solo una volta per tutta la classe possiamo usare
opus5.5 ... possiamo generare anche quiz e curiosita' sui materiali?"

What must hold: what is made once for a class from its files (the week's summary, its cards, its lectures'
questions) is written by `CLASS_MODEL` unless the server names another; the summary keeps at most
`SUMMARY_CURIOSITIES` curiosities and asks no question any more (D360: each lecture has its own, written
from all of it, `test_lecture_questions.py`); the course's page shows the curiosities and leads to a quiz
on the week's lecture; Quiz plays the model's questions, the right answer not always in the same place, with
its why, and a round shorter than ten counts.
"""

from __future__ import annotations

from collections import Counter
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, SUMMARY, Writer, _student
from test_lecture_questions import Teacher as Examiner
from test_lecture_questions import _long

from cps import ai, service, showcase
from cps.web import Config, create_app

CURIOSITIES = ["Galois wrote down group theory the night before a duel.", "The Rubik cube is a group."]
FULL = {**SUMMARY, "curiosities": CURIOSITIES}
ASKED = {  # as the week's summary held it before D360
    "question": "Question 1 on groups?",
    "options": ["Right", "Wrong a", "Wrong b", "Wrong c"],
    "answer": 0,
    "why": "Because of the definition.",
}


class Teacher:
    """The class's model: writes the full summary, with its curiosities."""

    model = ai.CLASS_MODEL

    def __init__(self) -> None:
        self.calls = 0

    def ask(self, system, prompt, schema, max_tokens):
        self.calls += 1
        assert schema is ai.SUMMARY_SCHEMA and max_tokens == ai.SUMMARY_MAX_TOKENS
        assert "curiosities" in system and "quiz" not in system
        return ai.fake_answer(FULL, self.model)


def test_the_class_material_is_written_by_the_strongest_model_unless_the_server_says(monkeypatch):
    assert ai.CLASS_MODEL == "claude-opus-5-5"
    assert "curiosities" in ai.SUMMARY_SCHEMA["required"] and "quiz" not in ai.SUMMARY_SCHEMA["properties"]
    seen = []
    monkeypatch.setattr(ai, "_provider", lambda env, default, timeout: seen.append((env, default)))
    ai.class_from_env.cache_clear()
    try:
        ai.class_from_env()
    finally:
        ai.class_from_env.cache_clear()  # the next caller reads the real environment again
    assert seen == [("CPS_AI_CLASS_MODEL", ai.CLASS_MODEL)]


def test_the_counts_are_capped_and_a_summary_of_before_is_still_one():
    kept = ai.summary_from_answer({**SUMMARY, "quiz": [ASKED], "curiosities": CURIOSITIES * 3 + ["  "]})
    assert kept is not None and "quiz" not in kept  # what a question must be, in `cps.questions`
    assert kept["curiosities"] == (CURIOSITIES * 3)[: ai.SUMMARY_CURIOSITIES]
    # An older summary, without either, is still a summary.
    assert ai.summary_from_answer(SUMMARY)["curiosities"] == []


def test_the_course_page_shows_the_curiosities_and_quiz_plays_the_questions(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    examiner = Examiner(6)
    monkeypatch.setattr(ai, "class_from_env", lambda: examiner)
    sub, algebra = _student(tmp_path)
    teacher = Teacher()
    made = service.make_week(tmp_path, sub.token, algebra, NOW, cards_model=Writer(), summary_model=teacher)
    assert made["summary"] and teacher.calls == 1 and not examiner.read  # its questions are asked for apart
    asked = service.week_questions(tmp_path, sub, "Algebra 3")[made["week"]]
    assert asked["n"] == 0
    lectures = service._game_lectures(tmp_path, sub, service.course_key("Algebra 3"))
    [lecture] = [x["key"] for x in lectures if x["id"] == asked["on"]]
    assert service.write_questions(tmp_path, sub.token, "Algebra 3", lecture, NOW)
    sub = service.load_subscription(tmp_path, sub.token)
    shown = service.week_summary(tmp_path, sub, "Algebra 3", made["week"])
    assert shown["curiosities"] == CURIOSITIES and "quiz" not in shown

    # Quiz: a lecture's six questions alone make a round, the right answer moved.
    lecture = service.week_questions(tmp_path, sub, "Algebra 3")[made["week"]]["on"]
    firsts: Counter[int] = Counter()
    for _ in range(12):
        view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3", on=lecture)
        assert view["course"] == "Algebra 3" and view["ready"] and view["on"] == lecture
        assert len(view["rounds"]) == 6 and all(r["ai"] for r in view["rounds"])
        assert all(sum(o["right"] for o in r["options"]) == 1 for r in view["rounds"])
        firsts.update(next(i for i, o in enumerate(r["options"]) if o["right"]) for r in view["rounds"])
    assert len(firsts) > 1  # 72 rounds: the right answer is not always first
    assert service.QUIZ_LEAST <= 6

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/courses/{algebra}").text)
        assert "Did you know?" in page and CURIOSITIES[0] in page
        assert (
            "Quiz on this lecture" in page and f"/play/quiz?course=Algebra%203&kind=mix&on={lecture}" in page
        )
        quiz = unescape(web.get(f"/p/{sub.token}/play/quiz?course=Algebra%203&on={lecture}").text)
        assert "Written by Claude from your lectures" in quiz and "Because of" in quiz
        # A round of six of the model's questions is counted, though shorter than ten.
        saved = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "quiz", "course": "Algebra 3", "right": "5", "rounds": "6", "seconds": "40"},
        )
        assert saved.status_code == 200, saved.text
    best = service.load_subscription(tmp_path, sub.token).options["games"]["quiz"]
    assert next(iter(best.values()))["right"] == 5
