"""
The diary of the days (DECISIONS.md D381). The owner: "in the attention section we want the breakdown of
focus, sports, leisure, social etc for a student to keep a journal of metrics and see what worked best for
them".

What must hold: one tap an answer, taken back by another; what the plan and the timer know is not asked; the
evening's question comes once a student has studied, and can be ended; what the better days had is said only
when chance would seldom make it, and a real difference is found with time; the answers go with the plan, or
alone.
"""

from __future__ import annotations

import random
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import _student

from cps import daybook, service, social
from cps.daybook import Day
from cps.store import Store
from cps.web import Config, create_app

EVENING = datetime(2026, 10, 6, 18, 0, tzinfo=UTC)  # a Tuesday, 20:00 in Paris


def _web(root, at: datetime = EVENING) -> TestClient:
    config = Config(store=root, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def _studied(root, sub, day: date, minutes: int = 50) -> None:
    data = {"course": "Algebra 3", "minutes": minutes, "timed": True, "effort": 5, "progress": 5}
    social.create_post(Store(root), sub.token, "session", data=data, visibility="me", day=day.isoformat())


def _rows(root, columns: str = "*") -> list[tuple]:
    with Store(root).connection() as db:
        return db.execute(f"SELECT {columns} FROM day_notes ORDER BY day").fetchall()


def test_a_tap_is_kept_and_another_takes_it_back(tmp_path):
    sub, _ = _student(tmp_path)
    _studied(tmp_path, sub, EVENING.date())
    with _web(tmp_path) as web:
        address = f"/p/{sub.token}/you/days"
        page = unescape(web.post(address, data={"day": "2026-10-06", "score": "3", "back": "days"}).text)
        assert 'value="" class="day-pick day-s3" aria-pressed="true"' in page  # the next tap takes it back
        assert "focus 50 min" in page
        web.post(address, data={"day": "2026-10-06", "sleep": "480"})
        web.post(address, data={"day": "2026-10-05", "sleep": "360"})
        assert _rows(tmp_path, "day, score, sleep") == [("2026-10-05", None, 360), ("2026-10-06", 3, 480)]
        web.post(address, data={"day": "2026-10-06", "score": ""})
        assert _rows(tmp_path, "score")[1] == (None,)
        for wrong in ({"score": "9"}, {"sleep": "17"}, {"sleep": "x"}, {"classes": "60"}, {"token": "a"}, {}):
            assert web.post(address, data={"day": "2026-10-06", **wrong}).status_code == 400
        assert len(_rows(tmp_path)) == 2


def test_only_the_last_days_can_be_said_and_the_night_is_the_day_before(tmp_path):
    sub, _ = _student(tmp_path)
    assert service.note_day(tmp_path, sub, "2026-09-01", "score", "2", EVENING) == date(2026, 10, 6)
    assert service.note_day(tmp_path, sub, "2027-09-01", "score", "2", EVENING) == date(2026, 10, 6)
    assert service.note_day(tmp_path, sub, "2026-09-30", "score", "2", EVENING) == date(2026, 9, 30)
    night = datetime(2026, 10, 7, 0, 30, tzinfo=UTC)  # 02:30 in Paris
    assert service.note_day(tmp_path, sub, "", "score", "2", night) == date(2026, 10, 6)


def test_classes_and_training_are_read_from_the_calendar(tmp_path):
    sub, _ = _student(tmp_path)
    gym = {"label": "Gym", "kind": "training", "weekday": "Tuesday", "start": "19:00", "end": "20:20"}
    sub = service.revise_subscription(sub, busy_rows=[*sub.busy_rows, gym], now=EVENING, strict=False)
    service.save_subscription(tmp_path, sub)
    note = service.day_note(tmp_path, sub, EVENING)
    sport = next(r for r in note["rows"] if r["part"] == "sport")
    assert [c["value"] for c in sport["choices"] if c["on"]] == [90]
    service.note_day(tmp_path, sub, "", "score", "4", EVENING)
    taught = [i for i in service.day_agenda(sub, EVENING) if i["kind"] == "class"]
    hours = sum(service._span(i["start"], i["end"]) for i in taught)
    assert hours and _rows(tmp_path, "sport, classes") == [(90, round(60 * hours))]
    service.note_day(tmp_path, sub, "", "sport", "0", EVENING)  # not today: corrected
    assert _rows(tmp_path, "sport") == [(0,)]


def test_today_asks_in_the_evening_who_has_studied_until_told_not_to(tmp_path):
    sub, _ = _student(tmp_path)
    today = f"/p/{sub.token}"
    with _web(tmp_path) as web:
        assert "How was today?" not in web.get(today).text  # nothing studied yet
        _studied(tmp_path, sub, EVENING.date())
        page = web.get(today).text
        assert "How was today?" in page and 'name="sleep"' not in page  # the word first
        after = web.post(f"{today}/you/days", data={"score": "2", "back": "today"}).text
        assert 'name="sleep"' in after
        for part in ("sleep", "sport", "people", "screens"):
            assert "Your day is noted" not in after
            data = {part: str(daybook.ASKED[part][1]), "back": "today"}
            after = web.post(f"{today}/you/days", data=data).text
        assert "Your day is noted" in after and 'name="sleep"' not in after  # all said: one line
        assert (
            "How was today?" not in web.post(f"{today}/you/days/ask", data={"on": "0", "back": "today"}).text
        )
        assert "Ask me in the evening" in web.get(f"{today}/you/days").text
    with _web(tmp_path, EVENING - timedelta(hours=8)) as web:
        web.post(f"{today}/you/days/ask", data={"on": "1"})
        assert "How was today?" not in web.get(today).text  # the morning


def test_the_answers_can_go_alone_and_go_with_the_plan(tmp_path):
    first, _ = _student(tmp_path)
    second, _ = _student(tmp_path)
    for sub in (first, second):
        service.note_day(tmp_path, sub, "", "score", "4", EVENING)
    with _web(tmp_path) as web:
        assert "Delete them all" in web.get(f"/p/{first.token}/you/days").text
        assert "Delete them all" not in web.post(f"/p/{first.token}/you/days/forget").text
    assert _rows(tmp_path, "token") == [(second.token,)]
    service.delete_subscription(tmp_path, second.token)
    assert _rows(tmp_path) == []


def _drawn(rng: random.Random, n: int, more_sleep: int = 0) -> list[Day]:
    """Days at random, nothing in them tied to how they were but, if asked, the sleep."""
    out = []
    for k in range(n):
        score = rng.choice((1, 2, 3, 3, 4))
        minutes = {p: float(rng.choice(choices)) for p, choices in daybook.ASKED.items()}
        minutes |= {"focus": max(0.0, rng.gauss(120, 60)), "classes": rng.choice((0.0, 90.0, 180.0, 270.0))}
        minutes["sleep"] += more_sleep if score >= daybook.GOOD else 0
        out.append(Day(date(2026, 1, 1) + timedelta(days=k), score, minutes))
    return out


def _share(n: int, more_sleep: int = 0, runs: int = 1500) -> float:
    rng = random.Random(7)
    found = (daybook.better(_drawn(rng, n, more_sleep))["more"] for _ in range(runs))
    return sum(any(f["part"] == "sleep" for f in x) if more_sleep else bool(x) for x in found) / runs


def test_chance_seldom_says_something_and_a_real_difference_shows_with_time(monkeypatch):
    assert 0.04 < _share(14) < 0.15 and 0.04 < _share(28) < 0.15  # about one in ten
    assert _share(14, 60) < 0.15
    assert 0.42 < _share(56, 60) < 0.58  # an hour more of sleep on the better days: one in two in eight weeks
    monkeypatch.setattr(daybook, "CLEAR", 2.0)
    assert 0.22 < _share(28) < 0.40  # why it is not two standard errors


def test_it_says_how_many_days_it_still_needs_and_then_the_strongest_first():
    monday = date(2026, 10, 5)
    good = [Day(monday, 3, {"sleep": 480.0 + k, "sport": 60.0 + 9 * k}) for k in range(5)]
    poor = [Day(monday, 1, {"sleep": 360.0 + k, "sport": 9.0 * k}) for k in range(5)]
    assert daybook.better(good + poor[:2]) == {"good": 0, "other": 3, "more": []}
    found = daybook.better([*good, *poor, Day(monday, None, {"sleep": 0.0})])
    assert [f["part"] for f in found["more"]] == ["sleep", "sport"]
    assert found["more"][0] == {"part": "sleep", "good": 482.0, "other": 362.0}
    # Ten minutes are not worth saying, however clear; a part said on too few days is not compared.
    close = [Day(d.day, d.score, {"sleep": 480.0 + (10 if d.score == 3 else 0)}) for d in good + poor]
    assert daybook.better(close)["more"] == []
    assert daybook.better([*good, *(Day(monday, 1, {}) for _ in range(5))])["more"] == []


def test_a_part_fills_its_tube_up_to_the_answer_and_a_day_has_its_weather(tmp_path):
    """D405: the choices under the one tapped are in its colour, none of those over it; "none" fills nothing.
    The averages have a bar each, the longest whole, and no column of dashes before there is a week before."""
    sub, _ = _student(tmp_path)
    for part, value in (("score", "4"), ("sleep", "420"), ("people", "0")):
        service.note_day(tmp_path, sub, "", part, value, EVENING)
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}/you/days").text)
        assert re.findall(r'name="sleep" value="(\d*)" class="day-pick( is-in)?"', page) == [
            ("300", " is-in"),
            ("360", " is-in"),
            ("", ""),
            ("480", ""),
            ("540", ""),
        ]
        assert 'name="people" value="" class="day-pick is-none" aria-pressed="true"' in page
        assert 'class="day-sign day-s4"' in page
        assert "Before</th>" not in page
        service.note_day(tmp_path, sub, "", "sleep", "480", EVENING - timedelta(days=8))
        assert "Before</th>" in unescape(web.get(f"/p/{sub.token}/you/days").text)
    means = service.days_view(tmp_path, sub, EVENING)["means"]
    assert max(m["long"] for m in means) == 100 and all(0 <= m["long"] <= 100 for m in means)
