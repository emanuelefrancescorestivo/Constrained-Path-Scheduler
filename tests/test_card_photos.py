"""
Flashcards made on a phone (DECISIONS.md D291): a photo on either side of a card, and the keys and
preview that write and show its mathematics.

What must hold. A card keeps a photo per side, cleaned of its metadata as a post's (D18); only the
card's own student fetches it; a new photo replaces the old one and removes its file, as taking it off
and deleting the card do, and deleting the plan removes them all. Something that is not a photo is
refused and no card is kept. The review shows each side's photo with its side. The form sends files,
has the keys (each writing LaTeX) and a preview address, and the preview typesets a side as the review
does, its words escaped.
"""

from __future__ import annotations

import base64
from html import unescape

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from cps import cards, service
from cps.store import Store
from cps.web import Config, create_app
from tests.test_cards_topics import COURSE, NOW, _plan
from tests.test_focus import _jpeg, _png


def _web(root) -> TestClient:
    return TestClient(
        create_app(
            Config(store=root, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
        )
    )


def _card(root, sub) -> cards.Card:
    return next(c for c in cards.of(Store(root), sub.token) if c.front == "What does this graph show?")


def test_a_card_keeps_a_photo_per_side_for_its_own_student_alone(tmp_path):
    sub, other = _plan(tmp_path), _plan(tmp_path)
    web = _web(tmp_path)
    answer = web.post(
        f"/p/{sub.token}/cards",
        data={"course": COURSE, "front": "What does this graph show?", "back": "Recall falling with time."},
        files={
            "front_photo": ("graph.png", _png(), "image/png"),
            "back_photo": ("note.jpg", _jpeg(), "image/jpeg"),
        },
        follow_redirects=False,
    )
    assert answer.status_code == 303
    card = _card(tmp_path, sub)
    assert card.front_photo and card.front_photo.endswith(".png") and card.back_photo.endswith(".jpg")
    kept = (Store(tmp_path).photos / card.back_photo).read_bytes()
    assert b"GPSLatitude" not in kept and b"Somebody Real" not in kept  # cleaned, as a post's (D18)

    mine = web.get(f"/p/{sub.token}/m/{card.front_photo}")
    assert mine.status_code == 200 and mine.headers["content-type"] == "image/png"
    assert web.get(f"/p/{other.token}/m/{card.front_photo}").status_code == 404
    assert web.get(f"/m/{card.front_photo}").status_code == 404

    review = web.get(f"/p/{sub.token}/cards/review?course={COURSE}").text
    assert f'class="flash-photo" src="/p/{sub.token}/m/{card.front_photo}"' in review
    assert f'src="/p/{sub.token}/m/{card.back_photo}"' in review
    listed = unescape(web.get(f"/p/{sub.token}/cards?course={COURSE}").text)
    assert 'class="card-has-photo" title="With a photo"' in listed


def test_a_photo_replaced_taken_off_or_its_card_deleted_leaves_no_file(tmp_path):
    sub = _plan(tmp_path)
    where = Store(tmp_path)
    service.add_cards(
        tmp_path,
        sub,
        {"course": COURSE, "front": "What does this graph show?", "back": "Recall falling with time."},
        NOW,
        photos={"front": _png(), "back": _jpeg()},
    )
    first = _card(tmp_path, sub)
    form = {"course": COURSE, "front": first.front, "back": first.back}
    service.edit_card(tmp_path, sub, first.id, form, photos={"front": _jpeg()})
    edited = _card(tmp_path, sub)
    assert edited.front_photo != first.front_photo and edited.front_photo.endswith(".jpg")
    assert not (where.photos / first.front_photo).exists()
    service.edit_card(tmp_path, sub, first.id, {**form, "remove_back_photo": "1"})
    assert _card(tmp_path, sub).back_photo is None and not (where.photos / first.back_photo).exists()

    service.delete_card(tmp_path, sub, first.id)
    assert not (where.photos / edited.front_photo).exists()

    service.add_cards(
        tmp_path,
        sub,
        {"course": COURSE, "front": "What does this graph show?", "back": "A."},
        NOW,
        photos={"front": _png()},
    )
    name = _card(tmp_path, sub).front_photo
    assert where.delete(sub.token) and not (where.photos / name).exists()


def test_something_that_is_not_a_photo_is_refused_and_no_card_is_kept(tmp_path):
    sub = _plan(tmp_path)
    with pytest.raises(service.InvalidInput):
        service.add_cards(
            tmp_path,
            sub,
            {"course": COURSE, "front": "Q?", "back": "A."},
            NOW,
            photos={"front": b"%PDF-1.4 not a photo"},
        )
    assert cards.of(Store(tmp_path), sub.token) == []


def test_the_form_has_the_keys_and_the_preview_typesets_a_side(tmp_path):
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    page = unescape(web.get(f"/p/{sub.token}/cards").text)
    assert 'enctype="multipart/form-data"' in page and f'data-preview="/p/{sub.token}/cards/preview"' in page
    assert (
        'data-insert="\\frac{|}{}"' in page and 'name="front_photo"' in page and 'name="back_photo"' in page
    )
    assert "cardedit.js" in page
    drawn = web.post(f"/p/{sub.token}/cards/preview", data={"text": "Half: $\\frac{1}{2}$ <b>"}).text
    assert "<math" in drawn and "<mfrac>" in drawn and "&lt;b&gt;" in drawn
    assert web.post("/p/not-a-plan/cards/preview", data={"text": "x"}).status_code == 404


def test_the_games_and_the_class_leave_a_card_with_a_photo_out_and_the_copy_of_the_data_has_it(tmp_path):
    """Both show words alone, and "What does this graph show?" asks nothing without its graph; the
    student's copy of their data has the picture itself, not only its name (D43)."""
    sub = _plan(tmp_path)
    words = {"course": COURSE, "front": "What does this graph show?", "back": "Recall falling with time."}
    service.add_cards(tmp_path, sub, words, NOW, photos={"front": _png()})
    service.add_cards(tmp_path, sub, {"course": COURSE, "front": "A group?", "back": "A set and a law."}, NOW)
    every = cards.of(Store(tmp_path), sub.token)
    assert [c.front for c in service._match_usable(every)] == ["A group?"]
    assert [c.has_photo for c in every] == [True, False]

    copy = service.export_data(tmp_path, sub.token, NOW)
    name = _card(tmp_path, sub).front_photo
    assert base64.b64decode(copy["photos"][name]) == (Store(tmp_path).photos / name).read_bytes()
