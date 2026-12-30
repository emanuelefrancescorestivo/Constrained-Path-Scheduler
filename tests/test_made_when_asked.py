"""
Made when somebody asks, for the whole class (DECISIONS.md D369). The owner: "can't the student start with no
flash cards nor games and only create the ones they need then they are sent to their class [...] so once they
are created then they are shared by the class".

What must hold: reading a course's files makes no summary, card or question; its page offers to, week by week,
and says yes to AI in the same tap; what one student had made is offered to every classmate with the same
files at once, the cards in one tap and no deck filling by itself, and to who joins later; the classmates'
phones are told, never the one who asked; files that change are said; and a failure can be tried again.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, SUMMARY, WRITTEN, Summariser, Writer, _student
from test_lecture_questions import _long
from test_nudges import Phone

from cps import ai, cards, questions, service, showcase
from cps.store import Store
from cps.web import Config, create_app
from tests.test_news import _phone

COURSE = "Algebra 3"
ASKED = "SELECT COUNT(*) FROM ai_usage"


class Everything:
    """The class's model: the cards, their check and the summary, as asked; or nothing at all."""

    model = ai.CLASS_MODEL

    def __init__(self) -> None:
        self.cards, self.summary, self.down = Writer(), Summariser(), False

    def ask(self, system, prompt, schema, max_tokens):
        if self.down:
            raise ai.AIError("overloaded")
        assert schema is not questions.SCHEMA  # a lecture's questions are asked for apart
        who = self.summary if schema is ai.SUMMARY_SCHEMA else self.cards
        return who.ask(system, prompt, schema, max_tokens)


@pytest.fixture
def model(monkeypatch):
    model = Everything()
    monkeypatch.setattr(ai, "class_from_env", lambda: model)
    return model


def _web(root, at: datetime = NOW) -> TestClient:
    config = Config(
        store=root, clock=lambda: at, background=False, sweep_every=None, remind_every=None,
        moodle_inline=True, moodle_call=showcase.demo_moodle_call, fetch_file=showcase.demo_fetch_file,
    )  # fmt: skip
    return TestClient(create_app(config))


def _count(root, sql: str = ASKED) -> int:
    with Store(root).connection() as db:
        return int(db.execute(sql).fetchone()[0])


def _week(root, token: str) -> str:
    sub = service.load_subscription(root, token)
    return service._latest_taught_week(root, sub, COURSE, NOW)


def test_nothing_is_made_until_the_page_is_asked_and_yes_is_said_in_the_same_tap(tmp_path, model):
    sub, index = _student(tmp_path, ai_on=False)
    week = _week(tmp_path, sub.token)
    with _web(tmp_path) as web:
        assert web.app.state.moodle_round() is not False  # the server's own look
        assert _count(tmp_path, "SELECT COUNT(*) FROM file_summaries") == 0
        assert not cards.of(Store(tmp_path), sub.token, COURSE)
        address = f"/p/{sub.token}/courses/{index}"
        page = unescape(web.get(address).text)
        assert "Turn AI on and create summary and flashcards" in page and "Summary of the week" not in page
        assert web.post(f"{address}/create", data={"week": "2020-01-06"}).status_code == 200  # no such week
        assert _count(tmp_path) == 0 and not service.ai_on(service.load_subscription(tmp_path, sub.token))
        page = unescape(web.post(f"{address}/create", data={"week": week, "on": "1"}).text)
        assert "Summary of the week" in page and SUMMARY["overview"] in page
        assert "2 cards made from them are in your deck." in page
        assert f'id="m{week}"' not in page  # nothing left to make of this one
    assert service.ai_on(service.load_subscription(tmp_path, sub.token))
    assert len(cards.of(Store(tmp_path), sub.token, COURSE)) == len(WRITTEN)


def test_the_class_has_it_at_once_and_takes_the_cards_in_one_tap(tmp_path, model):
    first, index = _student(tmp_path)
    second, _ = _student(tmp_path, ai_on=False)
    week = _week(tmp_path, first.token)
    service.make_week(tmp_path, first.token, index, NOW, week=week)
    paid = _count(tmp_path)
    late, _ = _student(tmp_path, ai_on=False)  # joins once it was made: offered as their files are read
    assert service.offers_of_class(tmp_path, late.token, index, NOW) == 1
    assert service.offers_of_class(tmp_path, late.token, index, NOW) == 0  # not twice
    with _web(tmp_path) as web:
        for mate in (second, late):
            assert not cards.of(Store(tmp_path), mate.token, COURSE)
            address = f"/p/{mate.token}/courses/{index}"
            page = unescape(web.get(address).text)
            assert SUMMARY["overview"] in page and "Take the class's 2 flashcards" in page
            page = unescape(web.post(f"{address}/create", data={"week": week}).text)
            assert "Take the class's" not in page
            assert len(cards.of(Store(tmp_path), mate.token, COURSE)) == len(WRITTEN)
            assert not service.ai_on(service.load_subscription(tmp_path, mate.token))
    assert _count(tmp_path) == paid  # nobody was paid for twice
    assert _count(tmp_path, "SELECT uses FROM file_summaries") == 2


def test_the_classmates_are_told_and_never_who_asked(tmp_path, model, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    first, index = _student(tmp_path)
    second, _ = _student(tmp_path, ai_on=False)
    at = datetime(2026, 10, 7, 13, 0, tzinfo=UTC)
    for sub in (first, second):
        service.add_push_device(tmp_path, sub.token, _phone(), now=at)
    service.make_week(tmp_path, first.token, index, at, cards_model=Writer(), summary_model=Summariser())
    phone = Phone()
    service.send_due_reminders(tmp_path, at, send=phone)
    told = [p for _e, p in phone.sent if p["tag"] == "material"]
    assert [p["url"] for p in told] == [f"/p/{second.token}/courses/{index}"]
    assert "A classmate had a week's summary and flashcards made" in told[0]["body"]
    # And a lecture's questions, once, to who has no surprise round tell of them (D380): it opens them.
    service.update_subscription(tmp_path, second.token, lambda s: service.set_nudge(s, "surprise", False))
    lecture = service._game_lectures(tmp_path, first, service.course_key(COURSE))[0]
    with Store(tmp_path).connection() as db:
        db.execute(
            "INSERT INTO file_games (key, sign, token, model, made, quiz, statements, pairs, gaps, created) "
            "VALUES (?, ?, ?, ?, ?, 10, 10, 0, 0, ?)",
            (
                lecture["key"], lecture["sign"], first.token, ai.CLASS_MODEL,
                json.dumps({"quiz": [], "statements": [], "pairs": [], "gaps": []}), at.isoformat(),
            ),
        )  # fmt: skip
    phone, later = Phone(), at + timedelta(hours=7)
    service.send_due_reminders(tmp_path, later, send=phone)
    service.send_due_reminders(tmp_path, later + timedelta(minutes=5), send=phone)
    told = [p for _e, p in phone.sent if p["tag"] == "material"]
    assert len(told) == 1 and lecture["label"] in told[0]["body"]
    assert re.fullmatch(
        rf"/p/{second.token}/play/quiz\?course=Algebra\+3&kind=mix&on=[0-9a-f]{{10}}", told[0]["url"]
    )


def test_a_failure_is_said_and_can_be_tried_again(tmp_path, model):
    sub, index = _student(tmp_path)
    week = _week(tmp_path, sub.token)
    model.down = True
    address = f"/p/{sub.token}/courses/{index}"
    with _web(tmp_path) as web:
        page = unescape(web.post(f"{address}/create", data={"week": week}).text)
        assert "They could not be made now." in page and "Create summary and flashcards" in page
        assert web.get(f"{address}/creating?week={week}").json() == {"going": False}
        model.down = False
        assert SUMMARY["overview"] in unescape(web.post(f"{address}/create", data={"week": week}).text)


def test_files_that_changed_since_are_said(tmp_path, model):
    sub, index = _student(tmp_path)
    week = _week(tmp_path, sub.token)
    service.make_week(tmp_path, sub.token, index, NOW, week=week)
    kept = service.load_subscription(tmp_path, sub.token)
    assert week not in service.weeks_to_make(tmp_path, kept, COURSE)
    with Store(tmp_path).connection() as db:
        db.execute(
            "UPDATE course_texts SET whole = 'another', text = text || ' More.' WHERE token = ? AND week = ?",
            (sub.token, week),
        )
    assert service.weeks_to_make(tmp_path, kept, COURSE)[week]["kind"] == "again"
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}/courses/{index}").text)
    assert "Its files have changed: make them again" in page


def test_a_day_of_weeks_has_an_end_and_what_the_class_made_does_not_count(tmp_path, model, monkeypatch):
    monkeypatch.setattr(service, "WEEKS_A_DAY", 1)
    sub, index = _student(tmp_path)
    week = _week(tmp_path, sub.token)
    assert service.make_week(tmp_path, sub.token, index, NOW, week=week)["cards"] == 2
    others = [w for w in service._week_marks(Store(tmp_path), sub.token, COURSE) if w != week]
    assert others and service.make_week(tmp_path, sub.token, index, NOW, week=others[0]) == {}
    mate, _ = _student(tmp_path)
    assert service.offers_of_class(tmp_path, mate.token, index, NOW) == 1
    assert service.make_week(tmp_path, mate.token, index, NOW, week=week)["cards"] == 2
