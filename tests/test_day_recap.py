"""
The day's recap (DECISIONS.md D252). The owner, 2026-12-11, with a gym log's recaps after a workout:
"we need agreed upon metrics for studying effort more than time spent on it". What must hold: a day
counts its answers (flashcards and self-tests), the ones recalled, the memory days they added (the
memory model's stability after an answer less before, never below zero, as `cards.schedule` gives
it) and its hardest recall (the lowest chance of an answer then recalled); each card is drawn as an
SVG of 1080 by 1920 on each ground and in each lettering, the words escaped; a card with nothing to
say is not offered; an empty day offers none.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from html import unescape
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
    assert (recap["answers"], recap["recalled"], recap["rate"]) == (7, 5, 71)
    assert [c["course"] for c in recap["courses"]] == ["Algebra 3", "Ethics <&> AI"]
    assert [c["answers"] for c in recap["courses"]] == [4, 3] and sum(
        c["share"] for c in recap["courses"]
    ) == 100
    # Each answer's chance and gain are the model's, as answering gave them (`cards.schedule`).
    zone = service._zone("Europe/Paris")
    first = datetime.combine(DAY2.astimezone(zone).date(), datetime.min.time(), tzinfo=zone)
    answered = cards.day_answers(
        Store(where), sub.token, first, first + timedelta(days=1), cards.model_for(Store(where), sub.token)
    )
    assert len(answered) == 7 and all(a.chance is not None and 0 < a.chance < 1 for a in answered)
    assert recap["added"] == round(sum(a.added for a in answered)) and recap["added"] > 0
    # AUDIT 184: the courses' days add up to the day's, each rounded by its largest remainder.
    assert sum(c["added"] for c in recap["courses"]) == recap["added"]
    assert service._rounded_parts([2.6, 2.6]) == [3, 2] and service._rounded_parts([]) == []
    assert service._rounded_parts([100 / 3] * 3) == [34, 33, 33]
    assert all(a.added == 0 for a in answered if not a.recalled)  # a lapse adds nothing
    hardest = min((a for a in answered if a.recalled), key=lambda a: a.chance)
    assert recap["hardest"] == {
        "what": hardest.front,
        "course": hardest.course,
        "chance": round(100 * hardest.chance),
    }
    assert len(recap["curve"]) == 7 and [p["recalled"] for p in recap["curve"]] == [
        a.recalled for a in answered
    ]
    # A card's state after the day's answer is the one the replay reaches.
    one = cards.get(Store(where), sub.token, cards.of(Store(where), sub.token, "Algebra 3")[0].id)
    assert one is not None and one.stability is not None
    # The first day: ten cards seen for the first time, no chance before, all of it new memory.
    before = service.day_recap(where, sub, DAY1 + timedelta(hours=1))
    assert (
        before["answers"] == 10
        and before["curve"] == []
        and before["hardest"] is None
        and before["added"] > 0
    )
    for kind, ready in (
        ("curve", False),
        ("hardest", False),
        ("receipt", True),
        ("tiles", True),
        ("split", True),
    ):
        assert service.recap_ready(before, kind) is ready, kind


def test_every_card_is_drawn_on_every_ground_and_lettering_its_words_escaped(day):
    where, sub = day
    config = Config(store=where, clock=lambda: DAY2 + timedelta(hours=1), background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        # D272: the recap is Show off's first part; its old address leads there, choices kept.
        old = web.get(f"/p/{sub.token}/day-recap?bg=ember&font=serif", follow_redirects=False)
        assert old.status_code == 303
        assert old.headers["location"] == f"/p/{sub.token}/show?rbg=ember&font=serif#day"
        page = web.get(f"/p/{sub.token}/show").text
        assert 'id="day"' in page and page.index('id="day"') < page.index('id="session"')
        # D254: a photo of one's own behind the cards, put together on the device by the script.
        assert "data-recap-photo hidden" in page and 'accept="image/*"' in page
        for kind in service.RECAP_KINDS:
            assert f"/p/{sub.token}/day-recap/{kind}.svg?bg=ink&amp;font=sans" in page, kind
        # A ground chosen for the recap keeps the session's style and the other cards' ground.
        chosen = unescape(web.get(f"/p/{sub.token}/show?rbg=ember&style=receipt&bg=night").text)
        assert f"/p/{sub.token}/day-recap/tiles.svg?bg=ember&font=sans" in chosen
        assert f"/p/{sub.token}/show?bg=night&style=receipt&rbg=ember&font=serif#day" in chosen
        assert f"/p/{sub.token}/show?bg=sky&style=receipt&rbg=ember&font=sans#more" in chosen
        for kind in service.RECAP_KINDS:
            for ground in service.RECAP_BACKGROUNDS:
                for font in service.RECAP_FONTS:
                    answer = web.get(f"/p/{sub.token}/day-recap/{kind}.svg?bg={ground}&font={font}")
                    assert answer.status_code == 200 and answer.headers["content-type"].startswith(
                        "image/svg+xml"
                    )
                    root = ET.fromstring(answer.text)  # well formed: every word escaped
                    assert root.get("viewBox") == "0 0 1080 1920", (kind, ground, font)
                    assert "<&>" not in answer.text
                    if kind in ("split", "receipt"):  # the cards that list the courses by name
                        assert "Ethics &lt;&amp;&gt; AI" in answer.text, (kind, ground, font)
                    assert ('<rect width="1080" height="1920"' in answer.text) is (ground != "clear")
        assert web.get(f"/p/{sub.token}/day-recap/nothing.svg").status_code == 404
        # The end of a review leads to it (and so does the end of a timed session: test_log).


def test_an_empty_day_offers_no_card(tmp_path):
    sub = _plan(tmp_path)
    recap = service.day_recap(tmp_path, sub, DAY1)
    assert recap["empty"] and not any(service.recap_ready(recap, k) for k in service.RECAP_KINDS)
    config = Config(store=tmp_path, clock=lambda: DAY1, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        assert "Nothing to recap yet today" in web.get(f"/p/{sub.token}/day-recap").text
        assert web.get(f"/p/{sub.token}/day-recap/tiles.svg").status_code == 404
        assert web.get(f"/p/{sub.token}/day-recap?day=not-a-day").status_code == 200
        assert web.get(f"/p/{sub.token}/show?day=not-a-day&rbg=nope&font=nope").status_code == 200
