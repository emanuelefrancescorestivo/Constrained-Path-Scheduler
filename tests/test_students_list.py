"""
The owner's list of students, one by one (DECISIONS.md D334).

What must hold. Each student is a number, in the order they joined, theirs for as long as their plan is
there and never given to another. The list says the days they opened the app and studied, how much, what
they have set up and where setting up stopped; it holds no name, address, course or word of theirs, nor what
was promised as totals: which parts of the app one uses (D96) and what AI cost for one (D312). The privacy
page says so in every language, and a student finds their number in the copy of their data.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service, social

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = (ROOT / "examples" / "sample-semester.ics").read_bytes()
NOW = datetime(2026, 11, 20, 18, 0, tzinfo=UTC)
ADMIN = "the-owners-key-for-these-tests"


def _student(store, *, joined: int, opened=(), step: str = "", **options) -> service.Subscription:
    """A plan made `joined` days ago and opened on those days before now."""
    made = NOW - timedelta(days=joined)
    plan = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=made)
    state = {"step": step} if step else {"step": "today", "finished": True}
    plan = replace(plan, options={**plan.options, "first_run": state, **options})
    service.save_subscription(store, plan)
    with service._store(store).connection() as db:
        for back in opened:
            at = (NOW - timedelta(days=back)).isoformat(timespec="seconds")
            db.execute("INSERT INTO events (token, at, kind) VALUES (?, ?, 'visit')", (plan.token, at))
    return plan


def _studied(store, plan: service.Subscription, back: int) -> service.Subscription:
    """That plan's sessions of the day `back` days ago, reported done."""
    day = (NOW - timedelta(days=back)).date()
    sessions = service.PlanReport.from_dict(plan.plan).sessions
    for s in [s for s in sessions if datetime.fromisoformat(s.start).date() == day]:
        plan = service.report_session(plan, service.session_id(s), "done", now=NOW)
    service.save_subscription(store, plan)
    return plan


def _rows(view: dict) -> dict[int, dict]:
    return {row["n"]: {**row, "group": g["key"]} for g in view["groups"] for row in g["rows"]}


def test_a_number_is_a_student_s_for_good_in_the_order_they_joined(tmp_path):
    late, early, middle = (_student(tmp_path, joined=n) for n in (2, 9, 5))
    store = service._store(tmp_path)
    assert store.numbers() == {early.token: 1, middle.token: 2, late.token: 3}
    # Somebody leaves: nobody else's number moves, and theirs is not given again.
    assert store.delete(middle.token)
    fourth = _student(tmp_path, joined=0)
    assert store.numbers() == {early.token: 1, late.token: 3, fourth.token: 4}
    assert store.export(late.token)["number_on_the_owners_list"] == [{"n": 3}]
    assert store.delete(fourth.token)  # the last one too
    again = _student(tmp_path, joined=0)
    assert store.numbers()[again.token] == 5


def test_each_line_says_how_it_goes_for_one_student(tmp_path):
    keen = _student(tmp_path, joined=12, opened=range(13), moodle_key="sealed")
    plan = service.PlanReport.from_dict(keen.plan)
    back = next(
        n
        for n in range(1, 6)
        if any(s.start[:10] == f"{(NOW - timedelta(days=n)).date()}" for s in plan.sessions)
    )
    keen = _studied(tmp_path, keen, back)
    looker = _student(tmp_path, joined=6, opened=(6, 3), joined_class="abc")
    gone = _student(tmp_path, joined=9, opened=(9, 7), step="moodle")
    view = service.students_view(tmp_path, looker.token, NOW)
    rows = _rows(view)
    assert view["total"] == 3 and view["unplanned"] == 0
    one, two, three = rows[1], rows[2], rows[3]
    assert [one["group"], two["group"], three["group"]] == ["studied", "away", "opened"]
    assert re.match(r"\d+ sessions? · ", one["did"]) and one["seen"] == "Seen today"
    assert "this week · opened on 13 days of 13" in one["facts"] and "Moodle" not in one["lacks"]
    assert one["days"].count("studied") == 1 and one["days"][-1 - back] == "studied"
    assert (
        one["days"][0] == "before" and one["days"].count("opened") == 12
    )  # two weeks, the last square today
    # Seven days ago is not this week, today being its seventh day (AUDIT 271).
    assert two["seen"] == "Seen 7 days ago" and two["did"] == "Setting up: at Moodle"
    assert two["lacks"] == "Without: Moodle, reminders, friends"
    assert three["did"] == "No session yet" and three["joined"] == "Joined Sat 14 Nov from a class link"
    assert three["you"] and not one["you"] and not two["you"]
    assert gone.token not in str(view) and keen.token not in str(view)


def test_a_week_is_seven_days_on_every_page_of_the_owner_s(tmp_path):
    """AUDIT 271: "active this week" counted eight days, so a list by day did not add up to it."""
    for opened in ((0,), (6,), (7,)):
        _student(tmp_path, joined=8, opened=opened)
    view = service.metrics_view(tmp_path, NOW)
    groups = {g["key"]: len(g["rows"]) for g in service.students_view(tmp_path, now=NOW)["groups"]}
    assert view["active_7"] == groups["studied"] + groups["opened"] == 2 and groups["away"] == 1
    assert view["funnel"]["timetable"] == 3 and view["funnel"]["moodle"] == view["funnel"]["met"] == 0


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        accounts=True,
        admin_token=ADMIN,
        mailer=[].append,
    )
    return TestClient(create_app(config))


def test_the_page_names_nobody_and_holds_nothing_promised_as_totals(web, tmp_path):
    plan = _student(tmp_path, joined=4, opened=(4, 1))
    social.set_profile(
        service._store(tmp_path),
        plan.token,
        handle="marta.studies",
        university="Université PSL",
        programme="Mathematics",
        old_enough=True,
        now=NOW,
    )
    service.log_session(
        tmp_path,
        plan,
        {"course": "Algebra 3", "effort": "6", "progress": "3", "minutes": "50", "title": "My own words"},
        now=NOW,
    )
    with closing(sqlite3.connect(service._store(tmp_path).path)) as db, db:
        db.execute(
            "INSERT INTO usage (token, day, part, n) VALUES (?, '2026-11-19', 'cards', 77)", (plan.token,)
        )
        db.execute(
            "INSERT INTO ai_usage (token, created, feature, model, input_tokens, output_tokens, cost, ok) "
            "VALUES (?, '2026-11-19T10:00:00+00:00', 'coach', 'm', 1, 1, 3.21, 1)",
            (plan.token,),
        )
    web.post("/account/signup", data={"email": "nora@example.org", "password": "violet tram winter pencil"})
    page = unescape(web.get(f"/admin/{ADMIN}/students").text)
    said = page[page.index("<h1") : page.index('<p class="hint">The privacy page')]
    assert "1 session · 50 min" in said and "1 more made an account and has not said when" in said
    courses = [s["name"] for s in plan.subjects]
    assert courses
    for word in (plan.token, "marta", "PSL", "Mathematics", "nora", "example.org", "My own words", *courses):
        assert word not in said, word
    assert "77" not in said and "3.21" not in said
    assert web.get("/admin/not-the-key/students").status_code == 404


@pytest.mark.parametrize(
    "lang, number", [("en", "number"), ("fr", "numéro"), ("it", "numero"), ("es", "número")]
)
def test_students_are_told_of_the_list(web, lang, number):
    page = unescape(web.get("/privacy", params={"lang": lang}).text)
    log = next(line for line in page.split("<li>") if "2026" in line and number in line)
    assert "Moodle" in log and log.count(number) == 2  # what each is there, and where to find one's own
