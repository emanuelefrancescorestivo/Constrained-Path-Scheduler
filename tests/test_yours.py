"""
Six questions that make the plan more the student's (DECISIONS.md D382). The owner: "do you want the plans and
studying to be more personalised to you? and ask them relevant questions".

What must hold: every answer changes what it says it does, counted on the plan before and the plan after; its
undo gives back exactly the plan there was, and nothing the student changed since; one question a day, after
three sessions studied, never what Settings says already; the way to a timetable and to Moodle come first;
Spark knows the answers.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, social
from cps.store import Store
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 10, 12, 6, 0, tzinfo=UTC)
LATER = NOW + timedelta(days=1)  # Today, once the plan's first day is over


@pytest.fixture(scope="module")
def sub() -> service.Subscription:
    return service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)


def _sessions(sub) -> list[tuple]:
    plan = service.PlanReport.from_dict(sub.plan)
    return [(x.start, x.end, x.kind, x.subject) for x in plan.sessions]


def _apart(sub) -> dict:
    return {k: v for k, v in sub.options.items() if k not in ("yours", "fit")}


def _says(sub) -> str:
    return sub.options["yours"]["last"]["says"]


ANSWERS = [(key, [v]) for key, _q, answers in service.YOURS for v, _w, _d in answers]


@pytest.mark.parametrize(("key", "values"), [*ANSWERS, ("matters", ["Algebra 3", "Deep Learning 1"])])
def test_every_answer_can_be_undone_exactly(sub, key, values):
    answered = service.answer_yours(sub, key, values, NOW)
    assert _says(answered)
    undone = service.undo_yours(answered, key, NOW)
    assert _apart(undone) == _apart(sub) and _sessions(undone) == _sessions(sub)


def test_what_it_says_is_what_the_plan_did(sub):
    evening = service.answer_yours(sub, "when", ["evening"], NOW)
    late = sum(int(start[11:13]) >= 18 for start, *_rest in _sessions(evening))
    before = sum(int(start[11:13]) >= 18 for start, *_rest in _sessions(sub))
    assert _says(evening) == f"{late} sessions in the evening, {before} before." and late > 50 > before
    assert _says(service.answer_yours(sub, "when", ["morning"], NOW)) == "Your plan was like this already."
    # An hour with pauses keeps the hours of study there were, nearly: sessions of half an hour would not.
    short = service.answer_yours(sub, "span", ["25"], NOW)

    def hours(s) -> float:
        plan = service.PlanReport.from_dict(s.plan)
        return sum(service.session_minutes(x) for x in plan.sessions) / 60

    assert service.focus_rhythm_default(short) == 25 and short.options["block_minutes"] == 60
    assert 0.95 * hours(sub) <= hours(short) <= hours(sub)
    halves = service.revise_subscription(sub, now=NOW, block_minutes=30, blocks_per_day=6)
    assert hours(halves) < 0.7 * hours(sub)

    def first_practice(s) -> str:
        return min(start for start, _end, kind, _course in _sessions(s) if kind == "practice")

    late_one = service.answer_yours(sub, "exam", ["late"], NOW)
    gained = datetime.fromisoformat(first_practice(sub)) - datetime.fromisoformat(first_practice(late_one))
    assert timedelta(days=5) <= gained <= timedelta(days=9)

    def of(s, kind: str = "", course: str = "") -> int:
        return sum(k == kind if kind else c == course for _s, _e, k, c in _sessions(s))

    assert of(service.answer_yours(sub, "exam", ["worried"], NOW), "practice") > of(late_one, "practice")
    assert of(service.answer_yours(sub, "block", ["forget"], NOW), "review") > of(sub, "review")
    mattering = service.answer_yours(sub, "matters", ["Algebra 3"], NOW)
    assert of(mattering, course="Algebra 3") > of(sub, course="Algebra 3")


def test_another_answer_takes_the_place_of_the_first_and_settings_are_the_student_s(sub):
    phone = service.answer_yours(sub, "block", ["phone"], NOW)
    assert service.focus_pact(phone) == "breath"
    where = service.answer_yours(phone, "block", ["where"], NOW)
    assert service.focus_pact(where) == "" and where.options["steps_open"]
    # Two answers write in the same preferences: undoing one leaves the other, and what was changed since.
    both = service.answer_yours(sub, "matters", ["Algebra 3"], NOW)
    both = service.answer_yours(both, "exam", ["worried"], NOW)
    both = service.revise_subscription(both, preferences={"practice_hours": 8.0}, now=NOW)
    undone = service.undo_yours(both, "exam", NOW).options["preferences"]
    assert undone["weights"] == {"Algebra 3": 2.0} and undone["practice_hours"] == 8.0
    assert "practice_days" not in undone


def test_answers_that_are_not_ones_are_refused(sub):
    for key, values in (
        ("when", ["noon"]), ("when", []), ("span", ["25", "50"]), ("matters", []), ("matters", ["Nothing"]),
        ("matters", ["Algebra 3", "Analysis 3", "Deep Learning 1"]), ("colour", ["red"]),
    ):  # fmt: skip
        with pytest.raises(service.InvalidInput):
            service.answer_yours(sub, key, values, NOW)


def test_a_refusal_says_why_and_the_page_never_offers_one(tmp_path, sub):
    """AUDIT 329 (the owner, four courses turned on: "non funziona"): the answer was refused, two at most, and
    the reason lost on the way, for this form and for every other sent without leaving its page."""
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert f'data-most="{service.YOURS_COURSES}"' in web.get(f"/p/{sub.token}/yours").text
        chosen = {"key": "matters", "value": ["Algebra 3", "Analysis 3", "Deep Learning 1"]}
        answer = web.post(f"/p/{sub.token}/yours", data=chosen)
    assert answer.status_code == 400
    assert "<p data-why>Choose one course, or two.</p>" in unescape(answer.text)
    script = (Path(service.__file__).parent / "web" / "static" / "ui.js").read_text(encoding="utf-8")
    send = script[script.index("async function send(") : script.index("// A card's menu opened low")]
    assert 'page.querySelector(".alert, .error") || page.querySelector("[data-why]")' in send


def _studied(root, sub, n: int) -> None:
    for k in range(n):
        data = {"course": "Algebra 3", "minutes": 50, "timed": True, "effort": 5, "progress": 5}
        day = (NOW - timedelta(days=k + 1)).date().isoformat()
        social.create_post(Store(root), sub.token, "session", data=data, visibility="me", day=day)


def test_one_a_day_after_three_sessions_and_not_what_is_said_already(tmp_path, sub):
    _studied(tmp_path, sub, 2)
    assert service.yours_today(tmp_path, sub, NOW) is None
    _studied(tmp_path, sub, 1)
    now, asked = NOW, []
    current = sub
    while (card := service.yours_today(tmp_path, current, now)) is not None:
        asked.append(card["key"])
        current = service.later_yours(current, card["key"], now)
        assert service.yours_today(tmp_path, current, now + timedelta(hours=3)) is None
        assert service.fit_question(current, now + timedelta(hours=3)) is None  # nor one of D98's
        now += timedelta(days=1)
    assert asked == [key for key, *_rest in service.YOURS]
    settled = service.revise_subscription(sub, study_time="evening", block_minutes=60, now=NOW)
    assert service.yours_today(tmp_path, settled, NOW)["key"] == "block"


def _web(root, at: datetime) -> TestClient:
    config = Config(store=root, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_today_asks_says_what_changed_and_undoes_it(tmp_path, sub):
    service.save_subscription(tmp_path, sub)
    _studied(tmp_path, sub, 3)
    today = f"/p/{sub.token}"

    def settled(s: service.Subscription) -> service.Subscription:
        s = service.answer_fit(service.finish_first_run(s), "skipped", False, NOW)
        for key in ("moodle", "timetable"):  # what brings the courses in is asked first
            s = service.answer_fit(s, key, False, NOW)
        s = service.answer_holiday(s, service.holiday_ask(s, LATER)["from"], "study", now=LATER)
        return service.mark_news_seen(s, LATER)

    service.update_subscription(tmp_path, sub.token, settled)
    service.answer_usage(tmp_path, sub.token, False, LATER)
    before = _sessions(service.refresh_subscription(sub, now=LATER, reread=False))
    with _web(tmp_path, LATER) as web:
        web.post(f"{today}/week/not-now")  # what the week holds is asked before it (D414)
        page = unescape(web.get(today).text)
        assert "When is your head clearest?" in page and "Make it more yours" in page
        page = unescape(
            web.post(f"{today}/yours", data={"key": "when", "value": "evening", "back": "today"}).text
        )
        assert "sessions in the evening" in page and "/yours/undo" in page
        assert _sessions(service.load_subscription(tmp_path, sub.token)) != _sessions(sub)
        page = unescape(web.post(f"{today}/yours/undo", data={"key": "when", "back": "today"}).text)
        assert "sessions in the evening" not in page and "When is your head clearest?" not in page
        assert _sessions(service.load_subscription(tmp_path, sub.token)) == before
        # Their page has them all, with the answers; two courses at most.
        answered = web.post(f"{today}/yours", data={"key": "matters", "value": ["Algebra 3", "Analysis 3"]})
        page = unescape(answered.text)
        assert page.count('class="card nudge-card yours-card"') == 6 and "Algebra 3 + Analysis 3" in page
        assert "Algebra 3 + Analysis 3" not in unescape(web.post(f"{today}/yours/seen").text)
        assert web.post(f"{today}/yours", data={"key": "matters"}).status_code == 400


def test_who_finds_it_hard_to_start_is_asked_for_fifteen_minutes_once_a_day(tmp_path, sub):
    service.save_subscription(tmp_path, service.answer_yours(sub, "block", ["start"], NOW))
    today = f"/p/{sub.token}"
    sid = service.today_view(service.load_subscription(tmp_path, sub.token), LATER)["next"][0]["id"]
    _studied(tmp_path, sub, 1)
    with _web(tmp_path, LATER) as web:
        assert "15 minutes are enough" in web.get(today).text
        web.post(f"{today}/focus/start", data={"sid": sid})
        assert service.load_subscription(tmp_path, sub.token).options["focus"]["goal"] == 15
    data = {"course": "Algebra 3", "minutes": 15, "timed": True, "effort": 5, "progress": 5}
    social.create_post(
        Store(tmp_path), sub.token, "session", data=data, visibility="me", day=LATER.date().isoformat()
    )
    assert service.easy_start(tmp_path, service.load_subscription(tmp_path, sub.token), LATER) == 0


def test_spark_is_told_the_answers_and_only_them(sub):
    told = service.yours_said(service.answer_yours(sub, "block", ["start"], NOW))
    assert told == ["What holds you back the most? Starting"] and service.yours_said(sub) == []
