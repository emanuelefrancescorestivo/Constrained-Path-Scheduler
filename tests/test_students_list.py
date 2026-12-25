"""
The owner's list of students, one by one (DECISIONS.md D334), and the name a student may put there (D335).

What must hold. Each student is a number, in the order they joined, theirs for as long as their plan is
there and never given to another. The list says the days they opened the app and studied, how much, what
they have set up and where setting up stopped; it holds no name, address, course or word of theirs, nor what
was promised as totals: which parts of the app one uses (D96) and what AI cost for one (D312). The privacy
page says so in every language, and a student finds their number in the copy of their data.

A name is there only with its student's yes, which is the name itself: asked once on Today from the day
after they joined, never in the way of the other questions, with a no as near as the yes. It is changed or
taken back in Settings, and taken back it is deleted. The list does not say who said no. The question says
what the name is for, the data analysis of the project the server names, and what comes with it (D337): how
the student's self-tests went is on the list with a name and not without.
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


TOLD = [
    ("en", "number", "name", "asks once", "data analysis of a project at"),
    ("fr", "numéro", "nom", "une seule fois", "l'analyse des données d'un projet à"),
    ("it", "numero", "nome", "una volta", "l'analisi dei dati di un progetto a"),
    ("es", "número", "nombre", "una sola vez", "el análisis de datos de un proyecto en"),
]


@pytest.mark.parametrize("lang, number, name, once, project", TOLD)
def test_students_are_told_of_the_list(web, lang, number, name, once, project):
    page = unescape(web.get("/privacy", params={"lang": lang}).text)
    log = next(line for line in page.split("<li>") if "2026" in line and number in line)
    assert "Moodle" in log and log.count(number) == 2  # what each is there, and where to find one's own
    assert name in log and project not in page  # with a yes only, and this server asks for no name


# --------------------------------------------------------------------------- #
# The name, with a yes (D335)
# --------------------------------------------------------------------------- #

WHO = "Nadia Example"  # who runs the server, named on the privacy page and not in the question
PROJECT = "Example University"  # what the name is asked for (D337)
ASK = "Can the app's creator see your name?"


def test_the_name_is_asked_for_once_from_the_day_after_and_never_in_the_way(tmp_path):
    plan = _student(tmp_path, joined=0)
    days = [NOW + timedelta(days=n) for n in range(6)]
    asked = [service.fit_question(plan, day, project=PROJECT) for day in days]
    assert asked[0] is None  # not on the first day
    # Every other day, so that who leaves it there still meets what makes the plan fit.
    assert [q["key"] for q in asked[1:]] == ["name", "moodle", "name", "moodle", "name"]
    # It says who sees it, what for, what comes with it and how it is taken back (D337).
    assert asked[1]["title"] == ASK
    for word in (f"data analysis of a project at {PROJECT}", "days you open", "self-tests", "Settings"):
        assert word in asked[1]["says"], word
    # Where it is for nothing, it is not asked.
    assert service.fit_question(plan, days[1])["key"] == "moodle"
    # Answered either way it does not come back, and the day's question comes next.
    yes, no = service.show_name(plan, "  Marta   R. ", days[1]), service.show_name(plan, "", days[1])
    for answered in (yes, no):
        assert service.fit_question(answered, days[1], project=PROJECT)["key"] == "moodle"
        assert service.fit_question(answered, days[3], project=PROJECT)["key"] == "moodle"
    assert service.owner_sees_name(yes) == "Marta R." and service.owner_sees_name(no) == ""
    assert "owner_name" not in no.options  # a no keeps nothing but that it was answered
    # Taken back: the name is gone, and the question does not come again.
    back = service.show_name(yes, "", days[3])
    assert "Marta" not in str(back.options)
    assert service.fit_question(back, days[5], project=PROJECT)["key"] == "moodle"
    assert len(service.owner_sees_name(service.show_name(plan, "x" * 500, NOW))) == service.NAME_MOST


def test_the_list_shows_a_name_only_with_a_yes_and_not_who_said_no(tmp_path):
    marta, said_no, not_asked = (_student(tmp_path, joined=4, opened=(4, 1)) for _ in range(3))
    service.save_subscription(tmp_path, service.show_name(marta, "Marta <b>R.</b>", NOW))
    service.save_subscription(tmp_path, service.show_name(said_no, "", NOW))
    numbers = service._store(tmp_path).numbers()
    rows = _rows(service.students_view(tmp_path, now=NOW))
    assert rows[numbers[marta.token]]["name"] == "Marta <b>R.</b>"
    no, silent = ({**rows[numbers[x.token]], "n": 0} for x in (said_no, not_asked))
    assert no == silent and no["name"] == ""
    assert service.students_view(tmp_path, now=NOW)["named"] == 1


def test_self_tests_are_on_the_list_with_a_name_and_not_without(tmp_path):
    """D337: how the self-tests went, as the student's own Progress scores them, the first half of them
    beside the last once there are enough."""
    plan = _student(tmp_path, joined=30, opened=(1,))
    number = service._store(tmp_path).numbers()[plan.token]
    report = service.PlanReport.from_dict(plan.plan)
    tests = [s for s in report.history + report.sessions if s.kind == "review"]
    said = ["forgot", "some", "some", "most", "all", "all", "all"]  # 0, 33, 33 | 67 | 100, 100, 100
    assert len(tests) >= len(said)

    def line(name: str, answers: list[str]) -> str:
        answered = plan
        for s, answer in zip(tests, answers, strict=False):
            answered = service.report_session(
                answered, service.session_id(s), answer, now=NOW + timedelta(days=90)
            )
        service.save_subscription(tmp_path, service.show_name(answered, name, NOW))
        return _rows(service.students_view(tmp_path, now=NOW))[number]["tests"]

    assert line("Marta R.", []) == ""
    assert line("Marta R.", said[:1]) == "1 self-test: 0 % recalled"
    assert line("Marta R.", said[:4]) == "4 self-tests: 33 % recalled"
    assert line("Marta R.", said) == "7 self-tests: 22 % recalled in the first half, 100 % in the second"
    assert line("", said) == ""


@pytest.fixture
def named(tmp_path):
    """The app of a server with accounts that says who runs it, and a way for a student to join it."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    clock, mails = {"now": NOW}, []
    config = Config(
        store=tmp_path,
        clock=lambda: clock["now"],
        background=False,
        sweep_every=None,
        remind_every=None,
        accounts=True,
        controller=WHO,
        project=PROJECT,
        contact="runs.it@example.org",
        admin_token=ADMIN,
        mailer=mails.append,
    )
    app = create_app(config)

    def join(email: str) -> tuple[TestClient, str]:
        web = TestClient(app)
        web.post("/account/signup", data={"email": email, "password": "violet tram winter pencil"})
        files = {"file": ("timetable.ics", SEMESTER, "text/calendar")}
        start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
        token = start.headers["location"].split("/")[2]
        service.update_subscription(tmp_path, token, service.finish_first_run)
        service.answer_usage(tmp_path, token, False, NOW)  # the questions before this one
        service.update_subscription(
            tmp_path, token, lambda sub: service.answer_fit(sub, "skipped", False, NOW)
        )
        return web, token

    return join, clock, mails, config


def test_today_asks_settings_changes_it_and_the_owner_sees_it(named):
    join, clock, _mails, _config = named
    web, token = join("marta@example.org")
    clock["now"] = NOW + timedelta(days=1)
    today = unescape(web.get(f"/p/{token}").text)
    assert ASK in today and "No, stay a number" in today and "Yes, show it" in today
    # What it is for, and nobody's name in the question but the one the student writes (D337).
    assert f"data analysis of a project at {PROJECT}" in today and WHO not in today
    field = re.search(r'<input name="name"[^>]*>', today).group(0)
    assert "value=" not in field and f'maxlength="{service.NAME_MOST}"' in field
    # The yes is the name; both answers go back to Today.
    yes = web.post(
        f"/p/{token}/fit", data={"key": "name", "go": "1", "name": "Marta"}, follow_redirects=False
    )
    assert yes.status_code == 303 and yes.headers["location"] == f"/p/{token}?saved=name"
    after = unescape(web.get(yes.headers["location"]).text)
    assert "your name is beside your number" in after and ASK not in after
    students = unescape(web.get(f"/admin/{ADMIN}/students").text)
    assert '<p class="each-top"><b>Marta</b>' in students and "said yes: 1 so far" in students
    data = unescape(web.get(f"/p/{token}/settings/data").text)
    assert "The app's creator sees your name beside your number." in data and 'value="Marta"' in data
    assert f"data analysis of a project at {PROJECT}" in data and WHO not in data
    changed = web.post(f"/p/{token}/name", data={"name": "Marta R."}, follow_redirects=False)
    assert changed.headers["location"] == f"/p/{token}/settings/data?saved=name#name"
    assert "Marta R." in unescape(web.get(f"/admin/{ADMIN}/students").text)
    gone = web.post(f"/p/{token}/name", data={"forget": "1", "name": "Marta R."}, follow_redirects=False)
    assert gone.headers["location"] == f"/p/{token}/settings/data?saved=noname#name"
    assert "Marta" not in unescape(web.get(f"/admin/{ADMIN}/students").text)
    assert "Marta" not in web.get(f"/p/{token}/export").text
    said = unescape(web.get(f"/p/{token}/settings/data?saved=noname").text)
    assert "creator sees you as a number, with no name." in said and "the name is deleted" in said


def test_a_no_is_one_tap_and_goes_back_to_today(named):
    join, clock, _mails, _config = named
    web, token = join("marta@example.org")
    clock["now"] = NOW + timedelta(days=1)
    no = web.post(f"/p/{token}/fit", data={"key": "name", "go": "0", "name": "Marta"}, follow_redirects=False)
    assert no.headers["location"] == f"/p/{token}"
    page = unescape(web.get(f"/p/{token}").text)
    assert "see your name?" not in page and "Connect your Moodle" in page  # the day's own question
    assert "Marta" not in unescape(web.get(f"/admin/{ADMIN}/students").text)


@pytest.mark.parametrize("lang, number, name, once, project", TOLD)
def test_the_privacy_page_says_what_the_name_is_for(named, lang, number, name, once, project):
    """D337, in every language: the purpose, the project, who sees it (named at the top) and the way back."""
    join, _clock, _mails, _config = named
    web, _token = join("marta@example.org")
    page = unescape(web.get("/privacy", params={"lang": lang}).text)
    assert WHO in page
    said = next(p for p in page.split("<p>") if f"{project} {PROJECT}" in p)
    assert once in said and name in said and number in said


def test_who_runs_the_app_is_not_asked_and_a_server_with_no_project_does_not_ask(named):
    join, clock, mails, config = named
    owner, own = join("runs.it@example.org")
    value = re.search(r"/account/confirm/(\S+)", mails[-1].body).group(1)
    owner.post(f"/account/confirm/{value}")
    marta, hers = join("marta@example.org")
    clock["now"] = NOW + timedelta(days=1)
    assert "see your name?" in unescape(marta.get(f"/p/{hers}").text)
    assert "see your name?" not in unescape(owner.get(f"/p/{own}").text)
    assert 'id="name"' not in owner.get(f"/p/{own}/settings/data").text
    # Nor where the name would be for nothing, or nobody is said to answer for it.
    for missing in ("project", "controller"):
        kept = getattr(config, missing)
        setattr(config, missing, None)
        assert "see your name?" not in unescape(marta.get(f"/p/{hers}").text)
        assert 'id="name"' not in marta.get(f"/p/{hers}/settings/data").text
        assert "data analysis" not in marta.get("/privacy").text
        setattr(config, missing, kept)
