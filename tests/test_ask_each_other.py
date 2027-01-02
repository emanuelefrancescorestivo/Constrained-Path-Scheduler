"""
"Ask each other" in a study room (DECISIONS.md D428): at the pause, five questions on the same lecture; each
answers, then they see what the others chose and talk it over. The owner, of the ideas from the research on
learning, this one among them: it "is the very point of the app" (translated).

What must hold: those in a room who have the same lecture are asked the same, in the same order, and nobody
sees what another chose before having answered; where they differ the right answer waits for a tap; whoever
has other lectures, or no plan, is neither asked nor waited for, since a class's questions stay in the class;
nothing is asked twice in a room; and all of it goes with the room.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import _student
from test_class_rounds import COURSE, _web, _written

from cps import service, social
from cps.store import Store

AT = datetime(2026, 10, 7, 14, 0, tzinfo=UTC)


def _named(root, token: str, handle: str) -> None:
    social.set_profile(
        Store(root), token, handle=handle, university="PSL", programme="", old_enough=True, now=AT
    )


def _plan(root, token: str) -> service.Subscription:
    return service.load_subscription(root, token)


def _room(root, *, goal: int = 60) -> tuple[str, str]:
    """Two classmates, @ada and @noa, in a room of an hour that @ada opened."""
    ada, noa = (_student(root, ai_on=on)[0].token for on in (True, False))
    _named(root, ada, "ada")
    _named(root, noa, "noa")
    _written(root, _plan(root, ada))
    begun = lambda s: service.open_study_room(root, service.start_focus(s, COURSE, goal=goal, now=AT), AT)  # noqa: E731
    code = service.update_subscription(root, ada, begun).options["focus"]["room"]
    service.update_subscription(root, noa, lambda s: service.join_study_room(root, s, code, AT))
    return ada, noa


def _view(root, token: str, at: datetime = AT) -> dict:
    return service.room_asks_view(root, _plan(root, token), at)


def _right(asked: list[dict]) -> list[int]:
    return [
        int(q["true"]) if q["kind"] == "truth" else [o["right"] for o in q["options"]].index(True)
        for q in asked
    ]


def test_both_are_asked_the_same_and_see_the_other_s_answers_only_after_their_own(tmp_path):
    ada, noa = _room(tmp_path)
    assert _view(tmp_path, ada)["offer"] and _view(tmp_path, noa)["offer"]
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 0, AT)
    hers, theirs = _view(tmp_path, ada), _view(tmp_path, noa)
    assert hers["asked"] == theirs["asked"] and len(hers["asked"]) == service.ROOM_ASKS
    assert hers["open"] and theirs["open"] and (hers["by"], theirs["by"]) == ("", "@ada")
    assert not hers["offer"] and hers["told"] == []  # first these

    right = _right(hers["asked"])
    other = [
        (pick + 1) % (2 if q["kind"] == "truth" else 4) for pick, q in zip(right, hers["asked"], strict=True)
    ]
    service.answer_in_room(tmp_path, _plan(tmp_path, ada), 1, right, AT)
    hers, theirs = _view(tmp_path, ada), _view(tmp_path, noa)
    assert hers["done"] and not hers["compared"] and hers["waits"] == ["@noa"] and not hers["offer"]
    assert (
        theirs["open"] and theirs["told"] == [] and not theirs["compared"]
    )  # not told that there is one to copy

    service.answer_in_room(tmp_path, _plan(tmp_path, noa), 1, [other[0], *right[1:]], AT)
    hers, theirs = _view(tmp_path, ada), _view(tmp_path, noa)
    assert hers["compared"] and theirs["compared"] and hers["same"] == theirs["same"] == service.ROOM_ASKS - 1
    first = hers["told"][0]
    assert [a["who"] for a in first["answers"]] == ["You", "@noa"] and not first["same"] and first["good"]
    assert [a["who"] for a in theirs["told"][0]["answers"]] == ["You", "@ada"] and not theirs["told"][0][
        "good"
    ]
    assert first["right"] == first["answers"][0]["text"] and hers["offer"]  # five more


def test_an_answer_is_given_once_and_whole_and_only_while_the_room_is_open(tmp_path):
    ada, noa = _room(tmp_path)
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 0, AT)
    right = _right(_view(tmp_path, ada)["asked"])
    for picks in (right[:-1], [*right, 0], [9, *right[1:]], [-1, *right[1:]]):
        with pytest.raises(service.InvalidInput, match="answer all of them"):
            service.answer_in_room(tmp_path, _plan(tmp_path, ada), 1, picks, AT)
    for n in (0, 2):
        with pytest.raises(service.InvalidInput, match="no longer being asked"):
            service.answer_in_room(tmp_path, _plan(tmp_path, ada), n, right, AT)
    service.answer_in_room(tmp_path, _plan(tmp_path, ada), 1, right, AT)
    service.answer_in_room(
        tmp_path, _plan(tmp_path, ada), 1, [0] * len(right), AT
    )  # seen by the others: kept
    service.answer_in_room(tmp_path, _plan(tmp_path, noa), 1, right, AT)
    assert _view(tmp_path, noa)["same"] == len(right)
    after = AT + timedelta(hours=1)
    assert _view(tmp_path, ada, after)["state"] == ""
    with pytest.raises(service.InvalidInput, match="has ended"):
        service.ask_each_other(tmp_path, _plan(tmp_path, ada), 1, after)
    with pytest.raises(service.InvalidInput, match="no longer being asked"):
        service.answer_in_room(tmp_path, _plan(tmp_path, noa), 1, right, after)


def test_two_who_ask_at_once_ask_once_and_nothing_is_asked_twice(tmp_path):
    ada, noa = _room(tmp_path)
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 0, AT)
    service.ask_each_other(tmp_path, _plan(tmp_path, noa), 0, AT)
    assert _view(tmp_path, ada)["n"] == 1
    service.ask_each_other(tmp_path, _plan(tmp_path, noa), 1, AT)
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 2, AT)  # fourteen were written: five, five, four
    asked = social.room_asked(Store(tmp_path), _plan(tmp_path, ada).options["focus"]["room"])
    keys = [q["key"] for x in asked for q in x["asked"]]
    assert [len(x["asked"]) for x in asked] == [5, 5, 4] and len(set(keys)) == 14
    with pytest.raises(service.InvalidInput, match="no other questions"):
        service.ask_each_other(tmp_path, _plan(tmp_path, ada), 3, AT)


def test_who_has_other_lectures_is_neither_asked_nor_waited_for(tmp_path):
    ada, noa = _room(tmp_path)
    code = _plan(tmp_path, ada).options["focus"]["room"]
    guest = service.start_in_room(
        tmp_path, code, tz="Europe/Paris", now=AT
    ).token  # from the link, with no plan
    _named(tmp_path, guest, "guest")
    assert not _view(tmp_path, guest)["offer"]
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 0, AT)
    theirs = _view(tmp_path, guest)
    assert not theirs["open"] and not theirs["told"] and "asked" not in theirs
    with pytest.raises(service.InvalidInput, match="no longer being asked"):
        service.answer_in_room(tmp_path, _plan(tmp_path, guest), 1, [0] * 5, AT)
    service.answer_in_room(tmp_path, _plan(tmp_path, ada), 1, _right(_view(tmp_path, ada)["asked"]), AT)
    assert _view(tmp_path, ada)["waits"] == ["@noa"]
    # Left alone with them: there is nobody to wait for, and nobody else to ask.
    service.update_subscription(tmp_path, noa, lambda s: service.leave_study_room(tmp_path, s, AT))
    alone = _view(tmp_path, ada)
    assert alone["done"] and not alone["compared"] and not alone["waits"] and not alone["offer"]
    assert all(t["same"] for t in alone["told"])


def test_it_goes_with_the_room_and_with_a_plan(tmp_path):
    ada, noa = _room(tmp_path)
    service.ask_each_other(tmp_path, _plan(tmp_path, ada), 0, AT)
    right = _right(_view(tmp_path, ada)["asked"])
    for token in (ada, noa):
        service.answer_in_room(tmp_path, _plan(tmp_path, token), 1, right, AT)
    where = Store(tmp_path)
    assert [x["picks"] for x in where.export(noa)["asked_in_rooms"]] == [str(right)]

    def count() -> list[int]:
        with where.connection() as db:
            return [
                db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("room_asks", "room_picks")
            ]

    assert count() == [1, 2]
    service.delete_subscription(tmp_path, noa)
    assert count() == [1, 1]  # the other's stay with the room
    service.sweep_subscriptions(tmp_path, AT + timedelta(minutes=90))
    assert count() == [1, 1]
    service.sweep_subscriptions(tmp_path, AT + timedelta(minutes=121))
    assert count() == [0, 0]


def test_the_page_asks_waits_and_compares(tmp_path):
    ada, noa = _room(tmp_path)
    with _web(tmp_path, AT) as web:

        def page(token: str) -> str:
            return unescape(web.get(f"/p/{token}/focus").text)

        def mark(token: str) -> str:
            return web.post(f"/p/{token}/focus/beat").json()["room"]["asks"]

        before = page(ada)
        assert (
            before.count('action="/p/' + ada + '/focus/room/ask"') == 2
        )  # in the pause, and among who is in
        assert "Ask each other" in before and mark(ada) == "2.0.0" and 'data-state="2.0.0"' in before
        asked = web.post(f"/p/{ada}/focus/room/ask", data={"after": "0"}, follow_redirects=False)
        assert asked.headers["location"] == f"/p/{ada}/focus#live-asks" and mark(noa) == "2.1.0"
        theirs = page(noa)
        assert theirs.count("@ada asks you") == 3 and 'name="a4"' in theirs  # over the keys too: @ada waits
        part = unescape(web.get(f"/p/{noa}/focus/room/asks").text)
        assert all(f'id="{x}"' in part for x in ("room-asks", "asks-pause", "asks-call", "asks-room"))
        assert (
            "data-right" not in part and "Because" not in part
        )  # not what is right, even to who looks for it

        right = _right(_view(tmp_path, ada)["asked"])
        body = {"n": "1", **{f"a{i}": str(pick) for i, pick in enumerate(right)}}
        assert web.post(f"/p/{ada}/focus/room/answer", data={**body, "a0": "7"}).status_code == 400
        web.post(f"/p/{ada}/focus/room/answer", data=body)
        hers = page(ada)
        assert "Waiting for @noa" in hers and "data-waits" in hers and "Don't wait" in hers
        web.post(f"/p/{noa}/focus/room/answer", data={**body, "a0": str((right[0] + 1) % 4)})
        both = page(ada)
        assert mark(ada) == "2.1.2" and "The same on 4 of 5" in both and "talk it over first" in both
        sheet = re.search(r'id="room-asks".*?</div>\s*</div>', both, re.S)[0]
        assert sheet.count("<details") == 1 and sheet.count("is-good") == 4 and "Smith et al., 2009" in sheet
        assert 'name="after" value="1"' in sheet  # five more
        # Who is in no room has none of it.
        web.post(f"/p/{noa}/focus/room/leave")
        alone = page(noa)
        assert "asks-key" not in alone and 'data-state=""' in alone
        assert web.get("/p/nobody/focus/room/asks").status_code == 404
        assert web.post("/p/nobody/focus/room/ask").status_code == 404
