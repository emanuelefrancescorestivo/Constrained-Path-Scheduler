"""
The rounds a class plays on the same questions (DECISIONS.md D379, D380). The owner: "you forgot the daily
challenges, the surprise challenges when the new material comes out by itself" (translated), and "competitions
like BeReal: a random notification when the new games are out, so students from the same program can compete".

What must hold: two classmates are asked the same, in the same order, and another day other things; the
server judges, once, and what it judges is what the page showed; a surprise round opens at an hour of the day
that nothing gives away, for two hours, one a day; everybody is told, never in a class, and never who had the
questions written; a classmate is not named, a friend of the league is; two points an answer right.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import _student
from test_nudges import Phone

from cps import cards, dares, service, showcase, social
from cps.store import Store
from cps.web import Config, create_app
from tests.test_news import _phone

COURSE = "Algebra 3"
PARIS = ZoneInfo("Europe/Paris")
WRITTEN = datetime(2026, 10, 5, 9, 0, tzinfo=UTC)


def _written(root, sub, at: datetime = WRITTEN, *, quiz: int = 8, said: int = 6, nth: int = 0) -> None:
    """A lecture's questions, as a classmate had them written."""
    lecture = service._game_lectures(root, sub, service.course_key(COURSE))[0]
    made = {
        "quiz": [
            {
                "id": f"q{nth}{n}",
                "question": f"What is notion {n}?",
                "right": f"Meaning {n}",
                "wrong": [f"Slip {n}{x}" for x in "abc"],
                "why": f"Because {n}.",
            }
            for n in range(quiz)
        ],
        "statements": [
            {"id": f"s{nth}{n}", "statement": f"Fact {n} holds.", "true": n % 2 == 0, "why": f"So it is {n}."}
            for n in range(said)
        ],
        "pairs": [],
        "gaps": [],
    }
    with Store(root).connection() as db:
        db.execute(
            "INSERT INTO file_games (key, sign, token, model, made, quiz, statements, pairs, gaps, created) "
            "VALUES (?, ?, ?, 'stand-in', ?, ?, ?, 0, 0, ?)",
            (
                f"{nth}{lecture['key']}", lecture["sign"], sub.token, json.dumps(made), quiz, said,
                at.isoformat(timespec="seconds"),
            ),
        )  # fmt: skip


def _web(root, at: datetime) -> TestClient:
    config = Config(
        store=root, clock=lambda: at, background=False, sweep_every=None, remind_every=None,
        moodle_inline=True, moodle_call=showcase.demo_moodle_call, fetch_file=showcase.demo_fetch_file,
    )  # fmt: skip
    return TestClient(create_app(config))


def _right(view) -> list[int]:
    return [
        int(r["true"]) if r["kind"] == "truth" else [o["right"] for o in r["options"]].index(True)
        for r in view["rounds"]
    ]


def test_two_classmates_are_asked_the_same_and_tomorrow_other_things(tmp_path):
    first, _ = _student(tmp_path)
    second, _ = _student(tmp_path, ai_on=False)
    _written(tmp_path, first)
    now = datetime(2026, 10, 7, 7, 0, tzinfo=UTC)
    one, two = (service.class_round(tmp_path, s, "day", now) for s in (first, second))
    assert one == two and one["count"] == dares.DAY_ASKS and one["of_class"] and one["course"] == COURSE
    assert [r["kind"] for r in one["rounds"]] == ["quiz", "quiz", "truth"]
    later = [service.class_round(tmp_path, first, "day", now + timedelta(days=k)) for k in range(1, 6)]
    assert len({r["id"] for r in (one, *later)}) == 6
    # What is written today is asked from tomorrow: nobody is asked other things for playing later.
    _written(tmp_path, first, now + timedelta(hours=1), nth=1)
    assert service.class_round(tmp_path, first, "day", now + timedelta(hours=9)) == one


def test_the_server_judges_once_what_the_page_showed(tmp_path):
    first, _ = _student(tmp_path)
    second, _ = _student(tmp_path)
    _written(tmp_path, first)
    now = datetime(2026, 10, 7, 7, 0, tzinfo=UTC)
    with _web(tmp_path, now) as web:
        address = f"/p/{first.token}/play/day"
        assert "Questions of the day" in web.get(f"/p/{first.token}").text
        shown = web.get(address).text
        mark = re.search(r'data-with-class="(\w+)"', shown)[1]
        cards_shown = re.split(r"<div class=\"truth-card", shown)[1:]
        assert len(cards_shown) == dares.DAY_ASKS and "No use as a question" not in shown
        # The place of the right button of each, as the page has them; the last one wrong on purpose.
        picks = [re.findall(r'data-pick data-right="(\d)"', c).index("1") for c in cards_shown]
        picks[-1] = 1 - picks[-1]
        body = {"round": mark, "picks": ",".join(map(str, picks)), "seconds": "31.5"}
        assert web.post(address, data={**body, "round": "another"}).json() == {"kept": "changed"}
        assert web.post(address, data={**body, "picks": "1"}).status_code == 400
        assert web.post(address, data={**body, "seconds": "nan"}).status_code == 400
        assert web.post(address, data=body).json() == {"kept": "kept"}
        assert web.post(address, data={**body, "picks": "0,0,0"}).json() == {"kept": "again"}
        end = unescape(web.get(address).text)
        assert "2 of 3 right" in end and "+4 points" in end and "You are the first of your class" in end
        assert "%F0%9F%9F%A9%F0%9F%9F%A9%E2%AC%9C" in end  # the squares, sent on WhatsApp
        assert "What was asked" in end and "Because" in end
    day = date(2026, 10, 7)
    assert service.round_points(tmp_path, first) == {day: 4} and service.round_points(tmp_path, second) == {}
    assert service._week_points(tmp_path, first, date(2026, 10, 5)) == (4, 0)  # points, not a day studied
    assert service._week_points(tmp_path, first, date(2026, 9, 28))[0] == 0


def test_begun_before_midnight_it_counts_for_its_day(tmp_path):
    sub, _ = _student(tmp_path)
    _written(tmp_path, sub)
    before = datetime(2026, 10, 7, 23, 58, tzinfo=PARIS)
    asked = service.class_round(tmp_path, sub, "day", before)
    after = before + timedelta(minutes=5)
    assert service.play_round(tmp_path, sub, "day", asked["id"], _right(asked), 60, after) == "kept"
    assert service._round_played(tmp_path, sub.token, "day", date(2026, 10, 7))["marks"] == "111"
    today = service.rounds_today(tmp_path, sub, after)
    assert today["marks"] == "" and today["run"] == 1  # still to play today; yesterday's holds the run


def test_without_written_questions_a_deck_asks_and_with_neither_nothing_shows(tmp_path):
    sub, _ = _student(tmp_path)
    now = datetime(2026, 10, 7, 7, 0, tzinfo=UTC)
    assert service.rounds_today(tmp_path, sub, now) == {}
    with _web(tmp_path, now) as web:
        assert "Questions of the day" not in web.get(f"/p/{sub.token}").text
        assert str(web.get(f"/p/{sub.token}/play/day").url).endswith("/play")
    many = [(f"Question {n}?", f"Answer {n}") for n in range(6)]
    cards.add(Store(tmp_path), sub.token, COURSE, many, WRITTEN)
    asked = service.class_round(tmp_path, sub, "day", now)
    assert not asked["of_class"] and asked["count"] == dares.DAY_ASKS
    assert asked == service.class_round(tmp_path, sub, "day", now + timedelta(hours=8))
    assert service.play_round(tmp_path, sub, "day", asked["id"], _right(asked), 20, now) == "kept"


def test_a_course_whose_exam_is_over_is_not_asked(tmp_path):
    sub, _ = _student(tmp_path)
    _written(tmp_path, sub)
    last = max(s["exam"] for s in sub.plan["specs"] if s["subject"] == COURSE)
    over = datetime.fromisoformat(last).astimezone(PARIS) + timedelta(days=1)
    assert service.class_round(tmp_path, sub, "day", over - timedelta(days=2)) is not None
    assert service.class_round(tmp_path, sub, "day", over) is None


def test_a_surprise_opens_in_the_day_and_never_before_it_can(tmp_path):
    for n in range(300):
        at = datetime(2026, 10, 5, tzinfo=PARIS) + timedelta(minutes=37 * n)
        opens = dares.opens(f"key{n}", at)
        assert at + dares.HEADS_UP - timedelta(minutes=1) <= opens <= at + timedelta(days=2)
        assert dares.OPENS_FROM <= opens.time() <= dares.OPENS_BY
        assert opens == dares.opens(f"key{n}", at)
    hours = {dares.opens(f"key{n}", datetime(2026, 10, 5, 8, tzinfo=PARIS)).hour for n in range(300)}
    assert hours >= set(range(10, 20))  # any hour of the day


def test_a_surprise_round_is_told_to_all_when_it_opens_and_gives_nothing_away(tmp_path):
    first, _ = _student(tmp_path)
    second, _ = _student(tmp_path, ai_on=False)
    _written(tmp_path, first)
    found = service.surprise_of(tmp_path, first, WRITTEN.date()) or service.surprise_of(
        tmp_path, first, WRITTEN.date() + timedelta(days=1)
    )
    for sub in (first, second):
        service.add_push_device(tmp_path, sub.token, _phone(), now=WRITTEN)
    before, phone = found["opens"] - timedelta(minutes=1), Phone()
    assert service.class_round(tmp_path, first, "surprise", before) is None
    assert service.rounds_today(tmp_path, first, before).get("kind") != "surprise"
    service.send_due_reminders(tmp_path, before, send=phone)
    assert not [p for _e, p in phone.sent if p["tag"] in ("surprise", "material")]
    # Told once each, also who had them written, at the first minute they are not in a class.
    at = found["opens"]
    while at < found["closes"]:
        service.send_due_reminders(tmp_path, at, send=phone)
        at += timedelta(minutes=5)
    told = [p for _e, p in phone.sent if p["tag"] == "surprise"]
    assert sorted(p["url"] for p in told) == sorted(f"/p/{s.token}/play/surprise" for s in (first, second))
    assert all(p["title"] == f"Surprise round: {COURSE}" and "whole class" in p["body"] for p in told)
    # Turned off, it is not told, and what a classmate had written is said as before.
    off = service.set_nudge(service.load_subscription(tmp_path, second.token), "surprise", False)
    service.save_subscription(tmp_path, off)
    phone = Phone()
    service.send_due_reminders(tmp_path, found["opens"] + timedelta(minutes=1), send=phone)
    assert not [p for _e, p in phone.sent if p["tag"] == "surprise"]


def test_never_told_in_a_class(tmp_path, monkeypatch):
    sub, _ = _student(tmp_path)
    _written(tmp_path, sub)
    days = [WRITTEN.date() + timedelta(days=k) for k in (0, 1)]
    found = next(f for d in days if (f := service.surprise_of(tmp_path, sub, d)))
    now = found["opens"] + timedelta(minutes=10)
    monkeypatch.setattr(service, "day_agenda", lambda *_: [{"state": "now", "kind": "class"}])
    assert service._nudge_surprise(tmp_path, Store(tmp_path), sub, now) == []
    monkeypatch.setattr(service, "day_agenda", lambda *_: [{"state": "now", "kind": "study"}])
    assert len(service._nudge_surprise(tmp_path, Store(tmp_path), sub, now)) == 1


def test_a_friend_is_named_a_classmate_is_not_and_who_was_in_time_comes_first(tmp_path):
    people = [_student(tmp_path)[0] for _ in range(4)]
    me, friend, other, late = people
    where = Store(tmp_path)
    for n, sub in enumerate(people):
        social.set_profile(
            where, sub.token, handle=f"student{n}", university="Dauphine", programme="Maths", old_enough=True
        )
    for a, b in ((me, friend), (friend, me)):
        social.ask_to_follow(where, a.token, b.token)
        social.answer_request(where, b.token, a.token, True)
    _written(tmp_path, me)
    days = [WRITTEN.date() + timedelta(days=k) for k in (0, 1)]
    found = next(f for d in days if (f := service.surprise_of(tmp_path, me, d)))
    asked = service.class_round(tmp_path, me, "surprise", found["opens"])
    assert asked["count"] == dares.SURPRISE_ASKS and not asked["late"]
    good = _right(asked)
    bad = [good[0], good[1], good[2], good[3], 1 - good[4]]
    for sub, picks, seconds, at in (
        (me, good, 50, found["opens"]),
        (friend, good, 40, found["opens"]),
        (other, bad, 10, found["opens"]),
        (late, good, 5, found["closes"]),
    ):
        assert service.play_round(tmp_path, sub, "surprise", asked["id"], picks, seconds, at) == "kept"
    result = service.round_view(tmp_path, me, "surprise", found["closes"])["result"]
    assert (result["rank"], result["players"], result["points"]) == (2, 4, 10)
    assert [(r["who"] or {}).get("handle") for r in result["table"]] == ["student1", None, None, None]
    assert [r["late"] for r in result["table"]] == [False, False, False, True]
    with _web(tmp_path, found["closes"]) as web:
        page = unescape(web.get(f"/p/{me.token}/play/surprise").text)
        assert "@student1" in page and "student2" not in page and "student3" not in page
        assert page.count("A classmate") == 2 and "number 2 of 4" in page


def test_deleting_the_plan_takes_its_rounds(tmp_path):
    sub, _ = _student(tmp_path)
    _written(tmp_path, sub)
    now = datetime(2026, 10, 7, 7, 0, tzinfo=UTC)
    asked = service.class_round(tmp_path, sub, "day", now)
    service.play_round(tmp_path, sub, "day", asked["id"], _right(asked), 20, now)
    service.delete_subscription(tmp_path, sub.token)
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT count(*) FROM class_rounds").fetchone() == (0,)


def test_the_days_in_a_row():
    today = date(2026, 10, 7)
    back = [today - timedelta(days=k) for k in range(5)]
    assert dares.run_of(back, today) == 5 and dares.run_of(back[1:], today) == 4
    assert dares.run_of(back[2:], today) == 0 and dares.run_of([], today) == 0


@pytest.mark.parametrize(
    ("quiz", "said", "kinds"), [(9, 9, "qqs"), (1, 9, "qss"), (0, 9, "sss"), (9, 0, "qqq")]
)
def test_a_round_is_filled_with_what_there_is(quiz, said, kinds):
    asked = dares.ask([f"q{n}" for n in range(quiz)], [f"s{n}" for n in range(said)], 3, "a day")
    assert "".join(a[0] for a in asked) == kinds
