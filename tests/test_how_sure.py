"""
How sure of an answer (DECISIONS.md D423). In a quiz an answer is tapped when one knows it, and its "?" when
one guesses. A wrong answer one was sure of is usually put right by reading the correction, but it is also
the kind that comes back once the correction is forgotten (Butler, Fazio and Marsh, 2011): a week later the
question is asked again, first.

What must hold: a wrong answer given as sure comes back a week later and not before, says so, and leaves when
it is right and sure; nothing is counted until the "?" has been used once, as before then a tap says nothing
of how sure one is; the end of a round says how many sure answers and how many guesses were right; the rounds
with the class, whose questions are judged by the server, do not ask it.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import cards, service

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)
COURSE = "Algebra 3"


def _plan(tmp_path, n: int = 30) -> tuple[service.Subscription, list[str]]:
    """A student with a deck of `n` cards, every question of it given once, and the questions' keys."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    where = service._store(tmp_path)
    cards.add(where, sub.token, COURSE, [(f"Question {i}?", f"Answer {i}") for i in range(n)], NOW)
    keys = [f"c{c.id}q" for c in cards.of(where, sub.token)]
    return service.games_served(sub, keys, NOW), keys


def _said(sub, answers, now=NOW):
    return service.games_said(sub, answers, COURSE, now)


def test_a_wrong_answer_given_as_sure_comes_back_after_a_week(tmp_path):
    sub, keys = _plan(tmp_path)
    sure, guessed, known = keys[3], keys[4], keys[5]
    sub, told = _said(sub, [(sure, True, False), (guessed, False, False), (known, True, True)])
    assert told[:2] == ["Sure answers: 1 of 2 right.", "Guesses: 0 of 1 right."]
    assert told[2:] == ["1 question comes back in a week."]

    def first(now: datetime) -> dict:
        return service.quiz_view(tmp_path, sub, now)["rounds"][0]

    for day in range(1, 7):  # six days later it is a question like the others
        rounds = service.quiz_view(tmp_path, sub, NOW + timedelta(days=day))["rounds"]
        assert not any(r["again"] for r in rounds)
        assert service.sure_back(tmp_path, sub, NOW + timedelta(days=day)) == []
    for later in (7, 8, 30):  # from the seventh it is the first asked, until it is known
        asked = first(NOW + timedelta(days=later))
        assert asked["key"] == sure and asked["again"]
        back = service.sure_back(tmp_path, sub, NOW + timedelta(days=later))
        assert back == [{"course": COURSE, "n": 1, "on": "cards"}]


def test_it_leaves_when_it_is_right_and_sure_and_waits_a_week_more_otherwise(tmp_path):
    sub, keys = _plan(tmp_path)
    key, week = keys[0], NOW + timedelta(days=7)
    sub, _told = _said(sub, [(key, True, False), (keys[1], False, True)])
    # Right the day after: still to be asked when the correction may be forgotten.
    early, _told = _said(sub, [(key, True, True)], NOW + timedelta(days=1))
    assert service.quiz_view(tmp_path, early, week)["rounds"][0]["key"] == key
    left, told = _said(sub, [(key, True, True)], week)
    assert service.sure_back(tmp_path, left, week + timedelta(days=60)) == []
    assert told == ["Sure answers: 1 of 1 right."]
    for how in ((False, True), (True, False), (False, False)):  # by a guess, or wrong again
        still, told = _said(sub, [(key, *how)], week)
        assert told[-1] == "1 question comes back in a week."
        assert service.sure_back(tmp_path, still, week + timedelta(days=6)) == []
        assert service.sure_back(tmp_path, still, week + timedelta(days=7))[0]["n"] == 1


def test_nothing_is_counted_until_an_answer_is_called_a_guess(tmp_path):
    sub, keys = _plan(tmp_path)
    same, told = _said(sub, [(k, True, False) for k in keys[:5]])
    assert same is sub and told == []
    assert not service.quiz_view(tmp_path, sub, NOW)["guessed"]
    used, told = _said(sub, [(keys[0], True, True), (keys[1], False, True)])
    assert told == ["Sure answers: 1 of 1 right.", "Guesses: 1 of 1 right."]
    assert service.quiz_view(tmp_path, used, NOW)["guessed"]
    _later, told = _said(used, [(keys[2], True, False)])  # from then on a tap is an answer given as known
    assert told == ["Sure answers: 0 of 1 right.", "1 question comes back in a week."]
    # A question never given to this student is not counted.
    assert _said(used, [("c999999q", True, False)]) == (used, [])


@pytest.mark.parametrize(
    ("sure_right", "guess_right", "said"),
    [
        (19, 2, ["So far, of every 100 sure answers 95 were right."]),
        (
            12,
            2,
            [
                "So far, of every 100 sure answers 60 were right. "
                "Before you give one as sure, try to say why it is right."
            ],
        ),
        (
            19,
            8,
            [
                "So far, of every 100 sure answers 95 were right.",
                "You know more than you think: of every 100 guesses 80 were right.",
            ],
        ),
    ],
)
def test_after_enough_answers_it_says_how_often_one_is_right(tmp_path, sure_right, guess_right, said):
    sub, keys = _plan(tmp_path)
    sure = [(k, True, i < sure_right) for i, k in enumerate(keys[:20])]
    guesses = [(k, False, i < guess_right) for i, k in enumerate(keys[20:30])]
    _sub, told = _said(sub, [*sure, *guesses])
    assert told[2 : 2 + len(said)] == said
    _few, told = _said(sub, [*sure[:19], *guesses[:9]])  # one short of each
    assert not any("100" in line for line in told)


def test_old_answers_fade_and_the_list_has_an_end(tmp_path):
    sub, keys = _plan(tmp_path)
    sub, _told = _said(sub, [(keys[0], False, False)])
    for _ in range(11):
        sub, _told = _said(sub, [(k, True, False) for k in keys[:20]])
    right, of = sub.options["games_calibration"]["sure"]
    assert right == 0 and of < service.SURE_FADES
    many = [f"c{n}q" for n in range(1, 400)]
    sub = service.games_served(sub, many, NOW)
    sub, _told = _said(sub, [(k, True, False) for k in many])
    kept = sub.options["games_sure"]
    assert len(kept) == service.SURE_KEPT and list(kept)[-1] == many[-1]


def test_the_page_asks_it_in_one_tap_and_the_round_tells_it(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub, _keys = _plan(tmp_path)
    service.save_subscription(tmp_path, sub)
    clock = [NOW]
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    how = "Tap the answer if you know it, its ? if you are guessing."
    with TestClient(create_app(config)) as web:
        for kind in ("quiz", "mix"):
            page = unescape(web.get(f"/p/{sub.token}/play/quiz?kind={kind}").text)
            assert page.count("data-maybe") == page.count("data-pick") and page.count(how) == 1
            assert "data-guessed" not in page
        page = unescape(web.get(f"/p/{sub.token}/play/quiz").text)
        keys = re.findall(r'data-round data-key="([^"]*)"', page)
        said = [f"{keys[0]}.10", f"{keys[1]}.00", *(f"{k}.11" for k in keys[2:])]
        play = {"kind": "quiz", "course": COURSE, "right": "8", "rounds": "10", "seconds": "31"}
        kept = web.post(f"/p/{sub.token}/play/quiz", data={**play, "missed": keys[0], "said": ",".join(said)})
        assert kept.json()["said"] == [
            "Sure answers: 8 of 9 right.",
            "Guesses: 0 of 1 right.",
            "1 question comes back in a week.",
        ]
        # The line that says how goes once the "?" has been used; a round without answers is one as before.
        page = unescape(web.get(f"/p/{sub.token}/play/quiz").text)
        assert how not in page and "data-guessed" in page
        assert web.post(f"/p/{sub.token}/play/quiz", data=play).json()["said"] == []
        assert "is back" not in unescape(web.get(f"/p/{sub.token}/play").text)
        clock[0] = NOW + timedelta(days=7)
        hub = unescape(web.get(f"/p/{sub.token}/play").text)
        assert "1 question you were sure of is back" in hub
        there = re.search(r'href="([^"]*)"><span class="game-icon">.{0,400}?you were sure of', hub, re.S)
        for _ in range(12):  # Mix draws whether a question or a statement opens the round
            rounds = unescape(web.get(there[1]).text).split("data-round")[1:3]
            back = [r for r in rounds if "Back after a week: you gave it as sure." in r]
            assert len(back) == 1 and f'data-key="{keys[0]}"' in back[0]
