"""
A class's deck (DECISIONS.md D276). The owner: "a deck per class with the possibility for a user to
add cards to the deck if others allow too". What must hold: a student shares their own cards of a
course with the students of the same course's page on Moodle, never named; a classmate gets copies
only once they switch "Cards from classmates" on, each card once, scheduled for them; a card three
classmates say is wrong is no longer given, and leaves the deck of whoever said so; taken out, the
cards are no longer given and the copies stay; without the course linked to Moodle, no deck.
"""

from __future__ import annotations

from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, _student

from cps import cards, service
from cps.store import Store
from cps.web import Config, create_app


def _algebra(root: Path, sub: service.Subscription) -> list[cards.Card]:
    return [c for c in cards.of(Store(root), sub.token) if c.course == "Algebra 3"]


def test_a_class_deck_is_shared_taken_said_wrong_and_taken_out(tmp_path):
    first, _ = _student(tmp_path, ai_on=False)
    second, _ = _student(tmp_path, ai_on=False)
    others = [_student(tmp_path, ai_on=False)[0] for _ in range(2)]
    service.add_cards(
        tmp_path,
        first,
        {
            "course": "Algebra 3",
            "front": "What is a group?",
            "back": "A set with an associative operation, an identity and inverses.",
        },
        now=NOW,
    )
    service.add_cards(
        tmp_path,
        first,
        {"course": "Algebra 3", "front": "Normal subgroup?", "back": "gN = Ng for every g."},
        now=NOW,
    )
    assert service.share_with_class(tmp_path, first, "Algebra 3", NOW) == 2
    assert service.share_with_class(tmp_path, first, "Algebra 3", NOW) == 2  # brought up to date, not twice
    view = service.class_deck_view(tmp_path, second, "Algebra 3")
    assert view == {
        "linked": True,
        "on": False,
        "mine": 0,
        "shared": 0,
        "others": 2,
        "waiting": 2,
        "received": 0,
    }
    # Off, nothing is given; on, each card once, as a card of the student's own.
    assert service.take_class_cards(tmp_path, second, "Algebra 3", NOW)[1] == 0
    second = service.set_class_cards(second, "Algebra 3", True)
    second, given = service.take_class_cards(tmp_path, second, "Algebra 3", NOW)
    assert given == 2 and service.take_class_cards(tmp_path, second, "Algebra 3", NOW)[1] == 0
    copies = _algebra(tmp_path, second)
    assert sorted(c.front for c in copies) == ["Normal subgroup?", "What is a group?"]
    assert all(c.new for c in copies)  # scheduled for this student, from the start
    # A copy is not the student's own to share again.
    assert service.class_deck_view(tmp_path, second, "Algebra 3")["mine"] == 0
    # Said wrong by three classmates, a card is no longer given; each who said so loses it.
    wrong = next(c for c in copies if c.front == "Normal subgroup?")
    assert service.card_view(tmp_path, second, wrong.id)["from_class"]
    second = service.flag_class_card(tmp_path, second, wrong.id)
    assert [c.front for c in _algebra(tmp_path, second)] == ["What is a group?"]
    for other in others:
        other = service.set_class_cards(other, "Algebra 3", True)
        other, _ = service.take_class_cards(tmp_path, other, "Algebra 3", NOW)
        mine = next(c for c in _algebra(tmp_path, other) if c.front == "Normal subgroup?")
        service.flag_class_card(tmp_path, other, mine.id)
    late, _ = _student(tmp_path, ai_on=False)
    late, given = service.take_class_cards(
        tmp_path, service.set_class_cards(late, "Algebra 3", True), "Algebra 3", NOW
    )
    assert given == 1 and [c.front for c in _algebra(tmp_path, late)] == ["What is a group?"]
    # Taken out: no longer given; the copies stay.
    assert service.unshare_from_class(tmp_path, first, "Algebra 3") == 2
    assert service.class_deck_view(tmp_path, late, "Algebra 3")["others"] == 0
    assert [c.front for c in _algebra(tmp_path, late)] == ["What is a group?"]
    # A course not linked to Moodle has no class deck.
    assert service.class_deck_view(tmp_path, first, "History of Art") == {"linked": False}
    with pytest.raises(service.InvalidInput, match="Moodle"):
        service.share_with_class(tmp_path, first, "History of Art", NOW)


def test_the_cards_page_shares_and_gives_in_one_tap_never_naming_who(tmp_path):
    first, _ = _student(tmp_path, ai_on=False)
    second, _ = _student(tmp_path, ai_on=False)
    service.save_profile(
        tmp_path, first.token, {"handle": "sam_c", "university": "University of Bologna", "old_enough": "1"}
    )
    service.add_cards(
        tmp_path,
        first,
        {"course": "Algebra 3", "front": "Order of a group?", "back": "Its number of elements."},
        now=NOW,
    )
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{first.token}/cards?course=Algebra%203").text)
        assert 'id="class-deck"' in page and "Share your 1 card" in page
        shared = web.post(
            f"/p/{first.token}/cards/class",
            data={"course": "Algebra 3", "action": "share"},
            follow_redirects=False,
        )
        assert shared.status_code == 303
        theirs = unescape(web.get(f"/p/{second.token}/cards?course=Algebra%203").text)
        assert "1 card from classmates" in theirs and "Get cards from classmates" in theirs
        web.post(f"/p/{second.token}/cards/class", data={"course": "Algebra 3", "action": "on"})
        theirs = unescape(web.get(f"/p/{second.token}/cards?course=Algebra%203").text)
        assert (
            "Order of a group?" in theirs and "Cards from classmates: on" in theirs and "sam_c" not in theirs
        )
        copy = _algebra(tmp_path, second)[0]
        card = unescape(web.get(f"/p/{second.token}/cards/{copy.id}").text)
        assert "It's wrong: tell the class" in card and "sam_c" not in card
        assert web.post(f"/p/{second.token}/cards/{copy.id}/wrong", follow_redirects=False).status_code == 303
        assert _algebra(tmp_path, second) == []
        own = _algebra(tmp_path, first)[0]
        assert "It's wrong" not in unescape(web.get(f"/p/{first.token}/cards/{own.id}").text)
        assert web.post(f"/p/{first.token}/cards/{own.id}/wrong").status_code == 400


def test_a_card_with_a_photo_stays_its_student_s(tmp_path):
    """D291: the class's deck gives words; a card that needs its picture is not in it."""
    from tests.test_focus import _png

    first, _ = _student(tmp_path, ai_on=False)
    second, _ = _student(tmp_path, ai_on=False)
    card = {"course": "Algebra 3", "front": "What does this graph show?", "back": "A cyclic group."}
    service.add_cards(tmp_path, first, card, now=NOW, photos={"front": _png()})
    assert service.class_deck_view(tmp_path, first, "Algebra 3")["mine"] == 0
    with pytest.raises(service.InvalidInput):
        service.share_with_class(tmp_path, first, "Algebra 3", NOW)
    words = {"course": "Algebra 3", "front": "What is a group?", "back": "A set and a law."}
    service.add_cards(tmp_path, first, words, now=NOW)
    assert service.share_with_class(tmp_path, first, "Algebra 3", NOW) == 1
    assert service.class_deck_view(tmp_path, second, "Algebra 3")["others"] == 1
