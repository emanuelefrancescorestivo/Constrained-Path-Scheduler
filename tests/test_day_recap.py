"""
The day's recap (DECISIONS.md D252). The owner, 2026-12-11, with a gym log's recaps after a workout:
"we need agreed upon metrics for studying effort more than time spent on it". What must hold: a day
counts its answers (flashcards and self-tests), the ones recalled, the memory days they added (the
memory model's stability after an answer less before, never below zero, as `cards.schedule` gives
it) and its hardest recall (the lowest chance of an answer then recalled); since D420 it is said by a
till's receipt and, for the hardest recall, by a poster of its own; an empty day has neither.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import cards, service
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
DAY1 = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # a Tuesday, 18:00 in Paris
DAY2 = DAY1 + timedelta(days=3)


def _plan(where):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", date(2027, 1, 26), familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=DAY1,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    return sub


def _deck(where, sub, course, n):
    paste = "\n".join(f"{course} question {k}? | Answer {k}." for k in range(n))
    service.add_cards(where, sub, {"course": course, "paste": paste}, now=DAY1 - timedelta(days=1))
    return [c.id for c in cards.of(Store(where), sub.token, course)]


@pytest.fixture
def day(tmp_path):
    """Six cards of Algebra and four of a course whose name must be escaped, all seen on day 1;
    on day 2, seven of them again: two forgotten, five recalled."""
    sub = _plan(tmp_path)
    algebra = _deck(tmp_path, sub, "Algebra 3", 6)
    odd = _deck(tmp_path, sub, "Ethics <&> AI", 4)
    for k, card in enumerate(algebra + odd):
        service.answer_card(tmp_path, sub, card, "good", now=DAY1 + timedelta(seconds=k))
    grades = ["good", "again", "hard", "good", "easy", "again", "good"]
    for k, (card, grade) in enumerate(zip(algebra[:4] + odd[:3], grades, strict=True)):
        service.answer_card(tmp_path, sub, card, grade, now=DAY2 + timedelta(minutes=k))
    return tmp_path, sub


def test_a_day_counts_answers_recalls_memory_days_and_its_hardest_recall(day):
    where, sub = day
    recap = service.day_recap(where, sub, DAY2 + timedelta(hours=1))
    assert (recap["answers"], recap["recalled"]) == (7, 5)
    assert recap["courses"] == [("Algebra 3", 4), ("Ethics <&> AI", 3)]
    # Each answer's chance and gain are the model's, as answering gave them (`cards.schedule`).
    zone = service._zone("Europe/Paris")
    first = datetime.combine(DAY2.astimezone(zone).date(), datetime.min.time(), tzinfo=zone)
    answered = cards.day_answers(
        Store(where), sub.token, first, first + timedelta(days=1), cards.model_for(Store(where), sub.token)
    )
    assert len(answered) == 7 and all(a.chance is not None and 0 < a.chance < 1 for a in answered)
    assert recap["added"] == round(sum(a.added for a in answered)) and recap["added"] > 0
    assert all(a.added == 0 for a in answered if not a.recalled)  # a lapse adds nothing
    hardest = min((a for a in answered if a.recalled), key=lambda a: a.chance)
    assert recap["hardest"] == {
        "what": hardest.front,
        "course": hardest.course,
        "chance": round(100 * hardest.chance),
    }
    assert recap["marks"] == [a.recalled for a in answered]
    # A card's state after the day's answer is the one the replay reaches.
    one = cards.get(Store(where), sub.token, cards.of(Store(where), sub.token, "Algebra 3")[0].id)
    assert one is not None and one.stability is not None
    # The first day: ten cards seen for the first time, no chance before, all of it new memory.
    before = service.day_recap(where, sub, DAY1 + timedelta(hours=1))
    assert before["answers"] == 10 and before["hardest"] is None and before["added"] > 0


def test_the_day_is_a_receipt_and_its_hardest_recall_a_poster(day):
    where, sub = day
    posters = {p["kind"]: p for p in service.posters_view(where, sub, DAY2 + timedelta(hours=1))}
    recap = service.day_recap(where, sub, DAY2 + timedelta(hours=1))
    receipt = posters["receipt"]
    assert receipt["rows"] == [
        ["Algebra 3", "4 answers"],
        ["Ethics <&> AI", "3 answers"],
        ["Recalled", "5/7"],
    ]
    assert receipt["total"] == ["TOTAL", f"+{recap['added']} days"] and receipt["of"] == "of memory"
    assert receipt["marks"] == [1, 0, 1, 1, 1, 0, 1]  # a bar an answer, in the order they were given
    hard = recap["hardest"]
    assert receipt["hard"] == ["The hardest", f"{hard['chance']} %"] and "hardest" not in posters  # no feat
    poster = service._hardest_poster({**recap, "hardest": {**hard, "chance": 31}}, "seed")
    assert poster["what"] == f"“{hard['what']}”" and poster["label"] == hard["course"]
    config = Config(store=where, clock=lambda: DAY2 + timedelta(hours=1), background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        # The day's own page of once leads to its poster (D272), and so does the end of a review.
        old = web.get(f"/p/{sub.token}/day-recap?bg=ember&font=serif", follow_redirects=False)
        assert old.status_code == 303 and old.headers["location"] == f"/p/{sub.token}/show#day"
        page = web.get(f"/p/{sub.token}/show").text
        assert 'id="day"' in page and "<&>" not in page and "Ethics \\u003c\\u0026\\u003e AI" in page
        # Another day's receipt, by its date.
        first = web.get(f"/p/{sub.token}/show?day=2026-09-29").text
        assert "Tuesday 29 September" in first and "10/10" in first


def test_an_answer_that_was_likely_is_no_feat_and_an_unlikely_one_says_so(day):
    where, sub = day
    recap = service.day_recap(where, sub, DAY2 + timedelta(hours=1))
    said = {}
    for chance in (31, 50, 80, 81):
        poster = service._hardest_poster({**recap, "hardest": {**recap["hardest"], "chance": chance}}, "seed")
        said[chance] = poster and poster["then"]
    assert said == {31: "and yet, I did!", 50: "and I did!", 80: "and I did!", 81: None}


def test_a_question_with_a_formula_or_a_long_one_is_not_quoted(day):
    where, sub = day
    recap = service.day_recap(where, sub, DAY2 + timedelta(hours=1))
    for asked in ("What is $x^2$?", "Say \\(a\\)", "![a](b.png)", "why " * 40):
        hard = {**recap["hardest"], "what": asked}
        assert service._hardest_poster({**recap, "hardest": {**hard, "chance": 40}}, "seed")["what"] == ""


def test_an_empty_day_has_no_poster(tmp_path):
    sub = _plan(tmp_path)
    assert service.day_recap(tmp_path, sub, DAY1)["empty"]
    assert service.posters_view(tmp_path, sub, DAY1) == []
    config = Config(store=tmp_path, clock=lambda: DAY1, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        page = web.get(f"/p/{sub.token}/day-recap").text
        assert "Your card grows from your first session" in page and "data-poster" not in page
        for odd in ("day-recap?day=not-a-day", "show?day=not-a-day", "show?day=2031-01-01"):
            assert web.get(f"/p/{sub.token}/{odd}").status_code == 200
