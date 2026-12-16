"""
Flashcards by topic (DECISIONS.md D239): a card is on a topic (a lecture, a chapter), the
student's or the model's; a course's cards are listed and reviewed by topic, and the
cards ticked on its list are put under another topic or deleted, with their answers.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import ai, cards, service
from cps.store import Store

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris
COURSE = "Algebra 3"


def _plan(where: Path, *, ai_on: bool = False) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(COURSE, None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.set_ai(service.finish_first_run(sub), ai_on)
    service.save_subscription(where, sub)
    return service.load_subscription(where, sub.token)


def _add(where, sub, front, topic=""):
    service.add_cards(
        where, sub, {"course": COURSE, "front": front, "back": "An answer.", "topic": topic}, NOW
    )
    return next(c for c in cards.of(Store(where), sub.token) if c.front == front)


def test_a_course_s_cards_are_listed_and_reviewed_by_topic(tmp_path):
    sub = _plan(tmp_path)
    one = _add(tmp_path, sub, "What is a group?", "Groups")
    again = _add(tmp_path, sub, "What is a subgroup?", "  groups ")  # the same topic, typed again
    assert again.topic == "Groups"  # spelt as the cards already spell it
    _add(tmp_path, sub, "What is a ring?", "Rings")
    _add(tmp_path, sub, "What is a field?")
    view = service.cards_view(tmp_path, sub, NOW, course=COURSE)
    assert [(g["label"], len(g["cards"]), g["practice"]) for g in view["groups"]] == [
        ("Groups", 2, 2),
        ("Rings", 1, 1),
        ("No topic", 1, 0),  # the deck's own review covers the cards on none
    ]
    assert view["topics"][:2] == ["Groups", "Rings"] and view["cards"][0]["topic"] == "Groups"
    review = service.card_review_view(tmp_path, sub, NOW, course=COURSE, topic="Groups")
    assert review["topic"] == "Groups" and review["left"] == 2 and review["topic_cards"] == 2
    assert review["card"]["topic"] == "Groups"
    service.answer_card(tmp_path, sub, one.id, "good", now=NOW)
    assert service.card_review_view(tmp_path, sub, NOW, course=COURSE, topic="Groups")["left"] == 1
    # A card's page changes its topic; a form without the field leaves it.
    service.edit_card(
        tmp_path, sub, one.id, {"course": COURSE, "front": one.front, "back": "x", "topic": "Rings"}
    )
    service.edit_card(tmp_path, sub, one.id, {"course": COURSE, "front": one.front, "back": "y"})
    assert cards.get(Store(tmp_path), sub.token, one.id).topic == "Rings"
    assert "Groups" in service.card_view(tmp_path, sub, one.id)["topics"]
    with pytest.raises(service.InvalidInput, match="at most 80 characters"):
        _add(tmp_path, sub, "What is a module?", "x" * 81)


def test_the_cards_ticked_are_moved_or_deleted_and_nobody_else_s(tmp_path):
    sub, other = _plan(tmp_path), _plan(tmp_path)
    a, b = _add(tmp_path, sub, "What is a group?"), _add(tmp_path, sub, "What is a ring?")
    theirs = _add(tmp_path, other, "What is a field?")
    service.answer_card(tmp_path, sub, a.id, "good", now=NOW)
    assert service.manage_cards(tmp_path, sub, "move", [a.id, b.id, theirs.id], "Lecture 1") == 2
    assert {c.topic for c in cards.of(Store(tmp_path), sub.token)} == {"Lecture 1"}
    assert cards.get(Store(tmp_path), other.token, theirs.id).topic is None
    assert service.manage_cards(tmp_path, sub, "move", [a.id], "") == 1  # under none again
    assert service.manage_cards(tmp_path, sub, "delete", [a.id, theirs.id]) == 1
    assert [c.id for c in cards.of(Store(tmp_path), sub.token)] == [b.id]
    assert cards.get(Store(tmp_path), other.token, theirs.id) is not None
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT COUNT(*) FROM card_reviews WHERE card = ?", (a.id,)).fetchone()[0] == 0
    with pytest.raises(service.InvalidInput, match="tick the cards first"):
        service.manage_cards(tmp_path, sub, "delete", [])
    with pytest.raises(service.InvalidInput, match="choose what to do"):
        service.manage_cards(tmp_path, sub, "archive", [b.id])


class Titled:
    """A model that names the notes and writes one card; the check keeps it."""

    model = ai.CARDS_MODEL

    def __init__(self, title):
        self.title, self.calls = title, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append((system, schema))
        if schema is ai.CHECK_SCHEMA:
            return ai.fake_answer(ai.keep_all(json.loads(prompt)), self.model)
        card = {"front": "What does attention compute?", "back": "A weighted sum of the values."}
        return ai.fake_answer({"title": self.title, "topics": ["Attention"], "cards": [card]}, self.model)


def test_cards_from_notes_go_under_the_notes_subject_or_the_file_s_name(tmp_path):
    sub = service.set_ai(_plan(tmp_path), True)
    model = Titled("Transformers and attention")
    view = service.card_maker_view(
        tmp_path, sub, text="Attention. " * 40, course=COURSE, use_ai=True, provider=model
    )
    system, schema = model.calls[0]
    assert "give the notes a title" in system and schema["required"] == ["title", "topics", "cards"]
    assert view["ai_used"] and view["topic"] == "Transformers and attention"
    assert ai.notes_title({"title": "x"}) == "" and ai.notes_title(None) == ""
    # By the rules, the file's name; the topic written on the form comes first.
    assert service.file_topic("C:\\notes\\L10_transformers-v2.pdf") == "L10 transformers v2"
    plain = service.card_maker_view(tmp_path, sub, text="Kernel: the vectors sent to zero.", file_title="L10")
    assert plain["topic"] == "L10"
    typed = service.card_maker_view(tmp_path, sub, text="Kernel: the vectors sent to zero.", topic="Mine")
    assert typed["topic"] == "Mine"
    added = service.add_made_cards(
        tmp_path, sub, COURSE, ["One?", "Two?"], ["1", "2"], ["0", "1"], NOW, topic="L10", topics=["", "Own"]
    )
    assert added == 2
    assert {c.front: c.topic for c in cards.of(Store(tmp_path), sub.token)} == {"One?": "L10", "Two?": "Own"}


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def test_the_page_lists_topics_and_its_ticks_move_and_delete(web, tmp_path):
    sub = _plan(tmp_path)
    a = _add(tmp_path, sub, "What is a group?", "Groups")
    b = _add(tmp_path, sub, "What is a ring?")
    page = unescape(web.get(f"/p/{sub.token}/cards?course={COURSE}").text)
    assert '<h3 class="grow">Groups</h3>' in page and "No topic" in page
    assert f'name="card" value="{a.id}"' in page and 'value="move"' in page and 'value="delete"' in page
    assert (
        "/cards/review?course=Algebra%203&amp;topic=Groups"
        in web.get(f"/p/{sub.token}/cards?course={COURSE}").text
    )
    review = unescape(web.get(f"/p/{sub.token}/cards/review?course={COURSE}&topic=Groups").text)
    assert "Algebra 3 · Groups" in review and 'name="topic" value="Groups"' in review
    answered = web.post(
        f"/p/{sub.token}/cards/{a.id}/answer",
        data={"course": COURSE, "topic": "Groups", "grade": "good"},
        follow_redirects=False,
    )
    # The topic's cards go on; D258 adds the run of answers recalled and the point just earned.
    assert answered.headers["location"].endswith("&topic=Groups&combo=1&gain=1")
    moved = web.post(
        f"/p/{sub.token}/cards/manage",
        data={"course": COURSE, "action": "move", "topic": "Rings", "card": [b.id]},
    )
    assert "1 card moved." in moved.text
    gone = web.post(
        f"/p/{sub.token}/cards/manage", data={"course": COURSE, "action": "delete", "card": [a.id, b.id]}
    )
    assert "2 cards deleted." in gone.text and cards.of(Store(tmp_path), sub.token) == []
    refused = web.post(f"/p/{sub.token}/cards/manage", data={"course": COURSE, "action": "delete"})
    assert refused.status_code == 400 and "tick the cards first" in unescape(refused.text)
