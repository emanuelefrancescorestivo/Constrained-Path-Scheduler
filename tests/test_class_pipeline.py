"""
A whole class on Moodle, one of whom asks (DECISIONS.md D263, D369; benchmarks/class_pipeline.py).
The owner: "show me it is reliable: if a student uses it today and connects Moodle, the app on its own
downloads the material and makes the quizzes, the flashcards and so on for the whole class, so we do not
spend too much".

And on 2026-12-27: "can't the student start with no flash cards nor games and only create the ones they need
then they are sent to their class".

What must hold, through the server itself and its hourly look: nobody has a summary, a card or a
question until one is asked for; once one student who said yes to AI has asked, every classmate has the
week's summary, its cards to take and, on its lecture, a quiz and a mix to play, the same day; the
models are called once a course for each kind (plan, summary, cards, their check, the lecture's
questions), however many students; and as many calls when all of them said yes.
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
    assert result["unasked"] == 0
    assert result["days"][0] == everything  # the same day
    kinds = ("study-plan", "auto-summary", "auto-cards", "auto-cards-check", "games")
    assert {feature: n for feature, (n, _cost) in result["calls"].items()} == dict.fromkeys(kinds, 2)
    # The worst case of ten calls, whoever made them: the class's material by Opus 5.5 (D270) from lectures as
    # long as real ones, their questions a call of their own (D360). DECISIONS.md D360 and docs/LIMITS.md
    # quote it.
    assert round(result["total_cost"], 3) == 1.866
