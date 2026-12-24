"""
Spark's notifications (DECISIONS.md D295).

What must hold. A phone with reminders on is told, once each: a request to follow and a request accepted,
reactions and comments on the student's posts (several as one), a followed friend's activity, newcomers at
the student's university, new material from a course's files, a streak about to end (from 8 pm, only on a
day with something planned and nothing done), coming back after two days away, and last week's league.
Never between going to bed and getting up, never a kind the student turned off, never more than
`NUDGES_A_DAY` in their day, and never anything from or about someone blocked either way. The words are
translated (tests/test_i18n.py).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from cps import service, social
from tests.test_news import _phone, _plan, _web

# A Wednesday at 15:00 in Paris: awake, before the streak's hour and the comeback's.
NOW = datetime(2026, 10, 14, 13, 0, tzinfo=UTC)


class Phone:
    """Every notification sent, as the push service would get it."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []

    def __call__(self, device: dict, payload: dict, key: object, *, subject: str, ttl: int) -> int:
        self.sent.append((device["endpoint"], payload))
        return 201

    def titles(self) -> list[str]:
        return [p["title"] for _e, p in self.sent]


def _student(root: Path, handle: str, university: str = "PSL", at: datetime = NOW) -> service.Subscription:
    sub = _plan(root)
    social.set_profile(
        service._store(root),
        sub.token,
        handle=handle,
        university=university,
        programme="",
        old_enough=True,
        now=at,
    )
    service.add_push_device(root, sub.token, _phone(), now=at)
    return service.load_subscription(root, sub.token)


def _look(root: Path, now: datetime = NOW) -> Phone:
    phone = Phone()
    service.send_due_reminders(root, now, send=phone)
    return phone


def test_follows_reactions_and_comments_are_told_once_each(tmp_path):
    where = service._store(tmp_path)
    ada = _student(tmp_path, "ada", at=NOW - timedelta(days=5))
    bo = _student(tmp_path, "boris", at=NOW - timedelta(days=5))
    cy = _student(tmp_path, "cyril", at=NOW - timedelta(days=5))
    social.ask_to_follow(where, bo.token, ada.token, now=NOW - timedelta(minutes=5))
    phone = _look(tmp_path)
    assert "@boris asks to follow you" in phone.titles()
    assert _look(tmp_path, NOW + timedelta(minutes=1)).sent == []  # never twice

    social.answer_request(where, ada.token, bo.token, True, now=NOW + timedelta(minutes=40))
    assert "@ada accepted your request" in _look(tmp_path, NOW + timedelta(minutes=41)).titles()

    post = social.create_post(
        where, ada.token, "badge", day="2026-10-14", visibility="everyone", data={"key": "streak-1"}, now=NOW
    )
    for who, minute in ((bo, 50), (cy, 51)):
        social.toggle_kudos(where, who.token, post, now=NOW + timedelta(minutes=minute))
    told = [t for t in _look(tmp_path, NOW + timedelta(minutes=90)).titles() if "reacted" in t]
    assert told == ["@cyril and 1 more reacted to your post"]  # two reactions, one notification
    social.add_comment(where, cy.token, post, "Well done!", now=NOW + timedelta(minutes=100))
    assert _look(tmp_path, NOW + timedelta(minutes=120)).sent == []  # an hour between two of the kind
    later = _look(tmp_path, NOW + timedelta(minutes=151))
    assert later.titles() == ["@cyril commented on your post"] and later.sent[0][1]["body"] == "Well done!"


def test_a_friend_who_studied_and_newcomers_at_the_university(tmp_path):
    where = service._store(tmp_path)
    ada = _student(tmp_path, "ada", at=NOW - timedelta(days=5))
    bo = _student(tmp_path, "boris", at=NOW - timedelta(days=5))
    social.ask_to_follow(where, ada.token, bo.token, now=NOW - timedelta(days=4))
    social.answer_request(where, bo.token, ada.token, True, now=NOW - timedelta(days=4))
    social.create_post(
        where,
        bo.token,
        "badge",
        day="2026-10-14",
        visibility="followers",
        data={"key": "streak-1"},
        now=NOW - timedelta(minutes=10),
    )
    _student(tmp_path, "dee", at=NOW - timedelta(hours=2))  # joined at PSL today
    _student(tmp_path, "eve", university="Sorbonne", at=NOW - timedelta(hours=2))  # elsewhere
    phone = _look(tmp_path)
    ada_saw = [
        p["title"] for e, p in phone.sent if e in {d["endpoint"] for d in _devices(tmp_path, ada.token)}
    ]
    assert "@boris just earned a badge" in ada_saw
    assert "@dee from Université PSL joined" in ada_saw
    assert not any("eve" in t for t in ada_saw)


def _devices(root: Path, token: str) -> list[dict]:
    from cps import reminders

    return reminders.devices(service._store(root), token)


def test_never_at_night_never_a_kind_turned_off_never_past_the_day_cap(tmp_path):
    where = service._store(tmp_path)
    ada = _student(tmp_path, "ada", at=NOW - timedelta(days=5))
    night = datetime(2026, 10, 14, 1, 0, tzinfo=UTC)  # 3 am in Paris
    askers = [_student(tmp_path, f"peer{k}", at=NOW - timedelta(days=5)) for k in range(6)]
    social.ask_to_follow(where, askers[0].token, ada.token, now=night - timedelta(minutes=1))
    assert _look(tmp_path, night).sent == []

    service.update_subscription(tmp_path, ada.token, lambda s: service.set_nudge(s, "follows", False))
    social.ask_to_follow(where, askers[1].token, ada.token, now=NOW - timedelta(minutes=1))
    assert not any("follow" in t for t in _look(tmp_path).titles())
    with pytest.raises(service.InvalidInput):
        service.set_nudge(ada, "everything", False)

    service.update_subscription(tmp_path, ada.token, lambda s: service.set_nudge(s, "follows", True))
    told = 0
    for k, asker in enumerate(askers[2:]):
        at = NOW + timedelta(hours=1 + k)
        social.ask_to_follow(where, asker.token, ada.token, now=at - timedelta(minutes=1))
        told += sum(1 for t in _look(tmp_path, at).titles() if "follow" in t)
    assert told <= service.NUDGES_A_DAY


def test_a_streak_about_to_end_and_coming_back_after_two_days(tmp_path, monkeypatch):
    ada = _student(tmp_path, "ada", at=NOW - timedelta(days=5))
    evening = datetime(2026, 10, 14, 19, 0, tzinfo=UTC)  # 9 pm in Paris
    day = {"streak": 4, "today_done": False, "today_planned": 2, "minutes": 0}
    monkeypatch.setattr(service, "focus_day", lambda store, sub, now=None: dict(day))
    monkeypatch.setattr(service, "_last_visit", lambda where, token: evening - timedelta(days=3))
    titles = _look(tmp_path, evening).titles()
    assert "Your 4-day streak ends tonight" in titles and "Spark kept your plan warm" in titles
    assert _look(tmp_path, evening + timedelta(minutes=5)).sent == []  # once a day
    day.update(today_done=True)
    assert _look(tmp_path, evening + timedelta(days=1)).titles().count("Your 4-day streak ends tonight") == 0
    assert service.nudges_view(ada)["cap"] == service.NUDGES_A_DAY


def test_the_settings_switch_each_kind(tmp_path):
    ada = _student(tmp_path, "ada", at=NOW - timedelta(days=5))
    with _web(tmp_path, NOW) as web:
        page = web.get(f"/p/{ada.token}/settings/phone").text
        assert page.count('action="/p/' + ada.token + '/nudges"') == len(service.NUDGE_KINDS)
        assert web.post(f"/p/{ada.token}/nudges", data={"kind": "league", "on": "0"}).status_code == 200
        assert not service.nudge_on(service.load_subscription(tmp_path, ada.token), "league")
        assert web.post(f"/p/{ada.token}/nudges", data={"kind": "nonsense", "on": "0"}).status_code == 400
