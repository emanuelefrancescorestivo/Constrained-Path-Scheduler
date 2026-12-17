"""
The class's material by the strongest model, and a week's quiz and curiosities (DECISIONS.md D270, D271).
The owner: "se dici che possiamo creare le flashcard etc solo una volta per tutta la classe possiamo usare
opus5.5 ... possiamo generare anche quiz e curiosita' sui materiali?"

What must hold: what is made once for a class from its files (the week's summary and its cards) is
written by `CLASS_MODEL` unless the server names another; the summary's answer keeps a question only
whole (four different options, the index of the right one) and at most `SUMMARY_QUIZ` of them, and at
most `SUMMARY_CURIOSITIES` curiosities; the course's page shows the curiosities and leads to the week's
quiz; Quiz plays the model's questions, the right answer not always in the same place, with its why.
"""

from __future__ import annotations

from collections import Counter
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, SUMMARY, Writer, _student

from cps import ai, service
from cps.web import Config, create_app

QUIZ = [
    {
        "question": f"Question {n} on groups?",
        "options": [f"Right {n}", f"Wrong {n}a", f"Wrong {n}b", f"Wrong {n}c"],
        "answer": 0,  # always first, as a model may write it: the page must not show it so
        "why": f"Because of the definition {n}.",
    }
    for n in range(6)
]
CURIOSITIES = ["Galois wrote down group theory the night before a duel.", "The Rubik cube is a group."]
FULL = {**SUMMARY, "quiz": QUIZ, "curiosities": CURIOSITIES}


class Teacher:
    """The class's model: writes the full summary, with its quiz and curiosities."""

    model = ai.CLASS_MODEL

    def __init__(self) -> None:
        self.calls = 0

    def ask(self, system, prompt, schema, max_tokens):
        self.calls += 1
        assert schema is ai.SUMMARY_SCHEMA and max_tokens == ai.SUMMARY_MAX_TOKENS
        assert "quiz" in system or "quiz" in prompt
        return ai.fake_answer(FULL, self.model)


def test_the_class_material_is_written_by_the_strongest_model_unless_the_server_says(monkeypatch):
    assert ai.CLASS_MODEL == "claude-opus-5-5"
    assert {"quiz", "curiosities"} <= set(ai.SUMMARY_SCHEMA["required"])
    seen = []
    monkeypatch.setattr(ai, "_provider", lambda env, default, timeout: seen.append((env, default)))
    ai.class_from_env.cache_clear()
    try:
        ai.class_from_env()
    finally:
        ai.class_from_env.cache_clear()  # the next caller reads the real environment again
    assert seen == [("CPS_AI_CLASS_MODEL", ai.CLASS_MODEL)]


def test_a_question_is_kept_only_whole_and_the_counts_are_capped():
    broken = [
        {"question": "Three options?", "options": ["a", "b", "c"], "answer": 0, "why": ""},
        {"question": "Twice the same?", "options": ["a", "A", "b", "c"], "answer": 1, "why": ""},
        {"question": "No index?", "options": ["a", "b", "c", "d"], "answer": "0", "why": ""},
        {"question": "Out of range?", "options": ["a", "b", "c", "d"], "answer": 4, "why": ""},
        {"question": "A boolean?", "options": ["a", "b", "c", "d"], "answer": True, "why": ""},
        {"question": "", "options": ["a", "b", "c", "d"], "answer": 0, "why": ""},
        "not a question",
    ]
    many = QUIZ + QUIZ  # twelve whole ones
    kept = ai.summary_from_answer({**SUMMARY, "quiz": broken + many, "curiosities": CURIOSITIES * 3 + ["  "]})
    assert kept is not None and len(kept["quiz"]) == ai.SUMMARY_QUIZ
    assert all(q["question"].startswith("Question") for q in kept["quiz"])
    assert kept["quiz"][0] == QUIZ[0]
    assert kept["curiosities"] == (CURIOSITIES * 3)[: ai.SUMMARY_CURIOSITIES]
    # An older summary, without either, is still a summary.
    assert (
        ai.summary_from_answer(SUMMARY)["quiz"] == [] and ai.summary_from_answer(SUMMARY)["curiosities"] == []
    )


def test_the_course_page_shows_the_curiosities_and_quiz_plays_the_questions(tmp_path):
    sub, algebra = _student(tmp_path)
    teacher = Teacher()
    made = service.study_on_its_own(
        tmp_path, sub.token, algebra, NOW, cards_model=Writer(), summary_model=teacher
    )
    assert made["summary"] and teacher.calls == 1
    sub = service.load_subscription(tmp_path, sub.token)
    shown = service.week_summary(tmp_path, sub, "Algebra 3", made["week"])
    assert shown["curiosities"] == CURIOSITIES and len(shown["quiz"]) == 6

    # Quiz: the model's questions alone make a round (more than QUIZ_LEAST), the right answer moved.
    firsts = Counter()
    for _ in range(12):
        view = service.quiz_view(tmp_path, sub, NOW, course="Algebra 3")
        assert view["course"] == "Algebra 3" and view["ready"]
        written = [r for r in view["rounds"] if r.get("ai")]
        assert len(written) == 6 and all(sum(o["right"] for o in r["options"]) == 1 for r in written)
        firsts.update(next(i for i, o in enumerate(r["options"]) if o["right"]) for r in written)
    assert len(firsts) > 1  # 72 rounds: the right answer is not always first
    assert service.QUIZ_LEAST <= 6

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/courses/{algebra}").text)
        assert "Did you know?" in page and CURIOSITIES[0] in page
        assert "The week's quiz: 6 questions" in page and "/play/quiz?course=Algebra%203" in page
        quiz = unescape(web.get(f"/p/{sub.token}/play/quiz?course=Algebra%203").text)
        assert "From the week's files" in quiz and "Because of the definition" in quiz
        # A round of six of the model's questions is counted, though shorter than ten.
        saved = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "quiz", "course": "Algebra 3", "right": "5", "rounds": "6", "seconds": "40"},
        )
        assert saved.status_code == 200, saved.text
    best = service.load_subscription(tmp_path, sub.token).options["games"]["quiz"]
    assert next(iter(best.values()))["right"] == 5
