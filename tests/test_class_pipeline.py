"""
A whole class on Moodle, with no one opening the app (DECISIONS.md D263; benchmarks/class_pipeline.py).
The owner: "show me it is reliable: if a student uses it today and connects Moodle, the app on its own
downloads the material and makes the quizzes, the flashcards and so on for the whole class, so we do not
spend too much".

What must hold, through the server itself and its hourly look: with one student of the class saying yes
to AI, every classmate has each course's plan, the week's summary, its cards and a quiz and a mix to play
the same day; the models are called once a course for each kind (plan, summary, cards, their check),
however many students; and as many calls when all of them said yes.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

ROOT = Path(__file__).resolve().parent.parent


def _benchmark():
    spec = importlib.util.spec_from_file_location("class_pipeline", ROOT / "benchmarks" / "class_pipeline.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("yes", [1, 5])
def test_one_reading_gives_the_whole_class_its_plan_summary_cards_and_quizzes(yes):
    bench = _benchmark()
    result = bench.run(yes, size=5)
    everything = {
        f"{course}: {what}": 5 for course in bench.COURSES for what in ("summary", "cards", "quiz and mix")
    }
    assert result["days"][0] == everything  # the same day
    two_courses = {"study-plan": 2, "auto-summary": 2, "auto-cards": 2, "auto-cards-check": 2}
    assert {feature: n for feature, (n, _cost) in result["calls"].items()} == two_courses
    # The worst case of eight calls, whoever made them; D270: the class's material by Opus 5.5; D289: twelve
    # questions a week, the summary's cap 7000 tokens. DECISIONS.md D270 and docs/LIMITS.md quote it.
    assert round(result["total_cost"], 3) == 1.118
