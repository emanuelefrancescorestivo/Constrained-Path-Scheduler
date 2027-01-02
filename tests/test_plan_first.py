"""
The plan before the account (DECISIONS.md D357; the owner, 2026-12-26, a few hours after the app's link
went to a class of 172 and nobody had made a plan: "prima il piano").

What must hold. Whoever opens the invitation says their exams, a name and a day, and sees their plan: no
account, no timetable, one page. The plan opens in the browser that made it and nowhere else, says on each
page that it is not saved, and goes a week after it was last opened; an e-mail and a password save it where
it is, or in the account that address already has if that one never made a plan. Nobody else's plan opens,
or goes, because of it. And the owner reads how many times the pages before a plan were opened, never by whom.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from cps import accounts, service
from cps.store import Store
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
HOLIDAY = datetime(2026, 12, 26, 14, 30, tzinfo=UTC)  # the lectures are over, the exams in January
EXAMS = {
    "exams": "1",
    "tz": "Europe/Paris",
    "s0_name": "Algebra 3",
    "s0_exam": "2027-01-07",
    "s1_name": "Statistics",
    "s1_exam": "2027-01-11",
}
EMAIL, PASSWORD = "ana@example.org", "violet tram winter pencil"
NOTHING = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nEND:VCALENDAR\r\n"


class Clock:
    def __init__(self, now: datetime = HOLIDAY) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def mails():
    return []


@pytest.fixture
def app(tmp_path, clock, mails):
    return create_app(
        Config(
            store=tmp_path,
            clock=clock,
            accounts=True,
            background=False,
            sweep_every=None,
            remind_every=None,
            mailer=mails.append,
        )
    )


@pytest.fixture
def web(app):
    with TestClient(app) as client:
        yield client


def _begin(web, **answers) -> str:
    """The first question answered: the address of what comes next."""
    done = web.post("/start", data={**EXAMS, **answers}, follow_redirects=False)
    assert done.status_code == 303, unescape(done.text)[:600]
    return done.headers["location"]


def _save(web, token, email=EMAIL, password=PASSWORD):
    return web.post(f"/p/{token}/save", data={"email": email, "password": password}, follow_redirects=False)


def _all(tmp_path, sql, *args):
    with closing(sqlite3.connect(Store(tmp_path).path)) as db:
        return db.execute(sql, args).fetchall()


# -- from the invitation to the plan ------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["en", "fr", "it", "es"])
def test_the_invitation_leads_to_one_question_with_nothing_before_it(web, lang):
    invitation = web.get(f"/new?lang={lang}").text
    assert f'class="nw-start" href="/start?lang={lang}"' in invitation
    page = unescape(web.get(f"/start?lang={lang}").text)
    assert f'<html lang="{lang}"' in page and page.count("<h1") == 1
    assert 'id="story"' not in page and "data-fire" not in page  # no pitch, no drawing over the question
    form = page[page.index('class="start-exams"') :]
    form = form[: form.index("</form>")]
    assert re.findall(r'name="(s\d_\w+)"', form)[:4] == ["s0_name", "s0_exam", "s1_name", "s1_exam"]
    assert form.count("required") == 2 and 'min="2026-12-27"' in form  # one exam is enough; none is past
    # The timetable is still there, after it, and nothing asks for an account.
    assert page.index('class="start-exams"') < page.index('id="way-pegasus"')
    assert "/account/signup" not in page and 'type="password"' not in page


def test_exams_typed_are_a_plan_at_once_without_an_account(web, tmp_path):
    where = _begin(web)
    token = where.split("/")[2]
    assert where == f"/p/{token}/start/plan"
    page = unescape(web.get(where).text)
    assert "Here is your plan" in page and "Algebra 3" in page and "Made back from your exams." in page
    assert "not one session over a class" not in page  # no class is known: nothing to boast of
    # Their week was not asked: the steps do not say it was.
    steps = page[page.index('class="steps') :]
    assert "Your week" not in steps[: steps.index("</ol>")] and "step 2 of 3" in page
    stored = service.load_subscription(tmp_path, token)
    assert [(s["name"], str(s["exam"])[:10]) for s in stored.subjects] == [
        ("Algebra 3", "2027-01-07"),
        ("Statistics", "2027-01-11"),
    ]
    assert stored.plan and stored.ics_text is None
    # No class is known, so nothing would keep a session from eight in the morning, in the holidays.
    starts = [datetime.fromisoformat(b["start"]) for b in stored.plan["sessions"]]
    assert starts and min(s.hour for s in starts) == 10


def test_the_day_of_rest_goes_when_an_exam_leaves_no_other(web, tmp_path):
    """It is Saturday afternoon: an exam on Monday leaves only the Sunday, which is kept free."""
    monday = _begin(web, s0_exam="2026-12-28", s1_name="").split("/")
    assert monday[3:] == ["start", "plan"]  # there is one to see
    stored = service.load_subscription(tmp_path, monday[2])
    assert {s["start"][:10] for s in stored.plan["sessions"]} == {"2026-12-27"}
    later = _begin(TestClient(web.app)).split("/")[2]  # with days enough, it stays
    stored = service.load_subscription(tmp_path, later)
    assert stored.options["preferences"]["rest_days"] == ["Sun"]
    assert not {s["start"][:10] for s in stored.plan["sessions"]} & {"2026-12-27", "2027-01-03"}


@pytest.mark.parametrize(
    "answers, says, why",
    [
        ({"s0_name": "", "s1_name": ""}, "Type at least one exam: a name and a day.", "Nothing was given"),
        (
            {"s1_exam": ""},
            "Statistics: give the exam's date",
            "An exam without its day, or with one that is past",
        ),
        ({"s1_name": "algebra 3"}, "two subjects have the same name", "Something else"),
        (
            {"s0_exam": "2026-12-20"},
            "Algebra 3: its exam is on 20 December 2026. Give a day after 26 December 2026",
            "An exam without its day, or with one that is past",
        ),
    ],
)
def test_a_mistake_is_said_above_the_exams_as_they_were_typed(web, tmp_path, answers, says, why):
    typed = {**EXAMS, **answers}
    failed = web.post("/start", data=typed)
    page = unescape(failed.text)
    assert failed.status_code == 400 and says in page
    assert page.index('role="alert"') < page.index('name="s0_name"')
    for field in ("s0_exam", "s1_exam"):
        if typed["s0_name"]:
            assert f'name="{field}" type="date" value="{typed[field]}"' in page
    assert "set-cookie" not in failed.headers and not _all(tmp_path, "SELECT id FROM accounts")
    assert [b["whys"] for b in service.brought_view(tmp_path, HOLIDAY)] == [[(why, 1)]]  # for the owner


# -- whose it is --------------------------------------------------------------------------------------


def test_it_opens_in_the_browser_that_made_it_and_nowhere_else(app, web):
    token = _begin(web).split("/")[2]
    assert web.get(f"/p/{token}").status_code == 200
    assert (
        web.get("/", follow_redirects=False).headers["location"] == f"/p/{token}/open"
    )  # come back: there it is
    assert web.get("/start", follow_redirects=False).headers["location"] == f"/p/{token}/open"
    other = TestClient(app)
    refused = other.get(f"/p/{token}/courses", follow_redirects=False)
    assert refused.status_code == 303
    assert refused.headers["location"] == f"/account/signin?next=/p/{token}/courses&unsaved=1"
    said = unescape(other.get(refused.headers["location"]).text)
    assert "it opens only in the browser that made it" in said
    # No password opens it, whatever stands for its address.
    for email in (f"guest:{token}", "guest:", ""):
        answer = other.post("/account/signin", data={"email": email, "password": ""})
        assert answer.status_code == 400 and "cps_session" not in answer.headers.get("set-cookie", "")


def test_each_page_says_it_is_not_saved_but_the_whole_screens_and_the_first_steps(web):
    token = _begin(web).split("/")[2]
    for place in ("", "/courses", "/tasks", "/you", "/community", "/settings", "/settings/account"):
        page = unescape(web.get(f"/p/{token}{place}").text)
        assert page.count("Not saved yet: deleted on 2 January.") == 1, place
        assert f'href="/p/{token}/save"' in page, place
    for place in ("/week", "/focus", "/start/plan", "/save"):
        assert "Not saved yet" not in web.get(f"/p/{token}{place}").text, place
    # An iPhone's home screen has cookies of its own: the app is not offered for it before it is saved.
    assert "data-install-card" not in web.get(f"/p/{token}").text


# -- saved --------------------------------------------------------------------------------------------


def test_a_face_or_a_finger_saves_it_before_any_password(app, web, tmp_path, device):
    """D419: one look at the phone where a password of twelve letters was asked; the e-mail can come later."""
    token = _begin(web).split("/")[2]
    web.post(f"/p/{token}/start/plan", data={"pace": "normal"})
    page = unescape(web.get(f"/p/{token}/save").text)
    assert f'data-passkey-save="/p/{token}/passkeys?then=save"' in page
    assert page.index("data-passkey-add") < page.index('name="password"')
    # Hidden until the page knows that this device has one (passkeys.js): without it, the e-mail alone.
    assert page.count("data-passkey-first hidden") == 2
    options = web.post(f"/p/{token}/passkeys/options").json()
    kept = web.post(f"/p/{token}/passkeys?then=save", json=device.create(options)).json()
    assert kept["go"] == f"/p/{token}/start/moodle?saved=face"  # the first run goes on where it was
    assert "Your plan is saved." in unescape(web.get(kept["go"]).text)
    assert token not in accounts.unsaved(Store(tmp_path))  # not deleted after a week
    assert "Not saved yet" not in web.get(f"/p/{token}").text
    # On another phone that has it, the plan opens; with its address alone, it does not.
    other = TestClient(app)
    assert "/account/signin" in other.get(f"/p/{token}", follow_redirects=False).headers["location"]
    signing = other.post("/signin/options").json()
    assert other.post("/signin", json=device.get(signing)).json() == {"go": f"/p/{token}/open"}
    assert other.get(f"/p/{token}").status_code == 200
    # The e-mail, from the account's page, whenever they like.
    account = unescape(web.get(f"/p/{token}/settings/account").text)
    assert f'href="/p/{token}/save">Add an e-mail and a password</a>' in account
    later = unescape(web.get(f"/p/{token}/save").text)
    assert "data-passkey-first" not in later and 'name="password"' in later
    assert _save(web, token).headers["location"].startswith(f"/p/{token}")
    assert EMAIL in web.get(f"/p/{token}/settings/account").text


def test_the_account_is_asked_once_the_plan_is_seen_and_the_first_run_goes_on(app, web, mails, tmp_path):
    token = _begin(web).split("/")[2]
    liked = web.post(f"/p/{token}/start/plan", data={"pace": "normal"}, follow_redirects=False)
    assert liked.headers["location"] == f"/p/{token}/save"
    page = unescape(web.get(f"/p/{token}/save").text)
    assert "Save your plan" in page and "stays in this browser until 2 January" in page
    assert re.search(rf'<a [^>]*href="/p/{token}">Look around first</a>', page)
    saved = _save(web, token)
    assert saved.status_code == 303 and saved.headers["location"] == f"/p/{token}/start/moodle?saved=kept"
    assert "Your plan is saved." in web.get(saved.headers["location"]).text
    assert [m.to for m in mails] == [EMAIL] and mails[0].subject == "Confirm your e-mail address"
    # Saved: no line about it, and it opens with the password wherever they are.
    assert "Not saved yet" not in web.get(f"/p/{token}").text
    assert web.get(f"/p/{token}/save", follow_redirects=False).headers["location"] == f"/p/{token}"
    phone = TestClient(app)
    entered = phone.post(
        "/account/signin", data={"email": EMAIL, "password": PASSWORD}, follow_redirects=False
    )
    assert entered.headers["location"] == f"/p/{token}/open" and phone.get(f"/p/{token}").status_code == 200
    settings = unescape(web.get(f"/p/{token}/settings/account").text)
    assert EMAIL in settings and "guest:" not in settings
    assert _all(tmp_path, "SELECT COUNT(*) FROM accounts") == [(1,)]


def test_looking_around_first_leaves_everything_open_and_saving_for_later(web):
    token = _begin(web).split("/")[2]
    web.post(f"/p/{token}/start/plan", data={"pace": "normal"})
    today = unescape(web.get(f"/p/{token}").text)
    assert "Algebra 3" in today and "Save it" in today
    settings = unescape(web.get(f"/p/{token}/settings/account").text)
    assert "guest:" not in settings and "its address is its key" not in settings  # it is not, for a guest's
    assert "Change your password" not in settings and "Sign out" not in settings  # it would lose the plan
    out = web.post("/account/signout", follow_redirects=False)
    assert out.headers["location"] == f"/p/{token}/save" and web.get(f"/p/{token}").status_code == 200
    assert web.post(f"/p/{token}/account/confirm").status_code == 404  # no address to write to
    assert "guest:" not in web.get(f"/p/{token}/export").text  # nor in the copy of what is kept
    assert _save(web, token).headers["location"].startswith(f"/p/{token}/start/")


@pytest.mark.parametrize(
    "email, password, says",
    [
        ("ana", PASSWORD, "does not look like an e-mail address"),
        (EMAIL, "short", "at least 12 characters"),
        ("guest:x", PASSWORD, "does not look like an e-mail address"),
    ],
)
def test_a_refused_address_or_password_leaves_the_plan_as_it_was(web, email, password, says):
    token = _begin(web).split("/")[2]
    refused = _save(web, token, email, password)
    page = unescape(refused.text)
    assert refused.status_code == 400 and says in page and f'value="{email}"' in page
    assert "Not saved yet" in web.get(f"/p/{token}").text


def test_an_address_that_looks_like_a_guest_is_an_address(web, tmp_path):
    """What stands for a guest's address has no @; "guest:me@example.org" is somebody's, and is kept."""
    token = _begin(web).split("/")[2]
    assert _save(web, token, "guest:me@example.org").status_code == 303
    assert "Not saved yet" not in web.get(f"/p/{token}").text and accounts.unsaved(Store(tmp_path)) == set()


def test_an_address_with_an_account_and_no_plan_takes_this_one(app, web, tmp_path):
    """Who made an account before D357 and stopped at the timetable: they say their exams now."""
    TestClient(app).post("/account/signup", data={"email": EMAIL, "password": PASSWORD})
    token = _begin(web).split("/")[2]
    wrong = _save(web, token, password="another long password")
    assert wrong.status_code == 400 and "exists already" in wrong.text
    taken = _save(web, token)
    assert taken.status_code == 303 and web.get(f"/p/{token}").status_code == 200
    assert _all(tmp_path, "SELECT email, token FROM accounts") == [(EMAIL, token)]
    # The same by signing in, with the plan already made here.
    other, email = TestClient(app), "ben@example.org"
    TestClient(app).post("/account/signup", data={"email": email, "password": PASSWORD})
    plan = _begin(other).split("/")[2]
    entered = other.post(
        "/account/signin", data={"email": email, "password": PASSWORD}, follow_redirects=False
    )
    assert entered.headers["location"] == f"/p/{plan}/open"


def test_an_address_with_a_plan_keeps_its_own(app, web, tmp_path):
    first = _begin(web).split("/")[2]
    _save(web, first)
    other = TestClient(app)
    second = _begin(other).split("/")[2]
    refused = _save(other, second)
    assert refused.status_code == 400 and "There is a plan with this address already" in refused.text
    assert web.get(f"/p/{first}").status_code == 200 and other.get(f"/p/{second}").status_code == 200
    assert dict(_all(tmp_path, "SELECT token, email FROM accounts"))[first] == EMAIL
    # Nobody saves, or reads, another's.
    assert _save(other, first, "eve@example.org").status_code in (303, 404)
    assert dict(_all(tmp_path, "SELECT token, email FROM accounts"))[first] == EMAIL


# -- back, and gone -----------------------------------------------------------------------------------


def test_back_from_the_first_plan_the_next_one_takes_its_place(web, tmp_path):
    first = _begin(web).split("/")[2]
    assert web.post("/start", data={**EXAMS, "s1_exam": ""}).status_code == 400  # a slip takes nothing away
    assert (
        service.load_subscription(tmp_path, first) is not None and web.get(f"/p/{first}").status_code == 200
    )
    second = _begin(web, s1_name="Programming").split("/")[2]
    assert first != second and service.load_subscription(tmp_path, first) is None
    assert [t for (t,) in _all(tmp_path, "SELECT token FROM accounts")] == [second]
    # Once the first run is over it is a plan in use: the first question leads to it.
    service.update_subscription(
        tmp_path,
        second,
        lambda now: service.replace(
            now, options={**now.options, "first_run": {**now.options["first_run"], "finished": True}}
        ),
    )
    assert _begin(web) == f"/p/{second}/open" and service.load_subscription(tmp_path, second) is not None


def test_a_plan_nobody_saved_goes_a_week_after_it_was_last_opened(app, web, tmp_path, clock):
    token = _begin(web).split("/")[2]
    kept = TestClient(app)
    saved = _begin(kept).split("/")[2]
    _save(kept, saved)
    coded = TestClient(app)
    with_code = _begin(coded).split("/")[2]
    service.make_recovery_code(tmp_path, with_code, clock.now)  # a way back to it, so it is kept
    clock.now += timedelta(days=6)
    service.sweep_subscriptions(tmp_path, clock.now)
    assert web.get(f"/p/{token}").status_code == 200  # opened: a week from now
    clock.now += timedelta(days=6)
    service.sweep_subscriptions(tmp_path, clock.now)
    assert service.load_subscription(tmp_path, token) is not None
    clock.now += timedelta(days=2)
    assert service.sweep_subscriptions(tmp_path, clock.now) == 1
    assert service.load_subscription(tmp_path, token) is None
    assert {t for (t,) in _all(tmp_path, "SELECT token FROM accounts")} == {saved, with_code}
    assert web.get("/", follow_redirects=False).status_code == 200  # a newcomer again
    assert accounts.unsaved(Store(tmp_path)) == set()


# -- a timetable with nothing in it, in the holidays ---------------------------------------------------


def test_an_empty_timetable_is_no_dead_end(web):
    """AUDIT 303: "No class was found in it. Bring it again", and nothing else to do."""
    done = web.post(
        "/start",
        data={"tz": "Europe/Paris"},
        files={"file": ("t.ics", NOTHING, "text/calendar")},
        follow_redirects=False,
    )
    page = unescape(web.get(done.headers["location"]).text)
    assert "No class was found in it. In the holidays a timetable can be empty" in page
    assert page.index("are enough for a plan") < page.index('name="s0_name"')
    over = TestClient(web.app).post(
        "/start",
        data={"tz": "Europe/Paris"},
        files={"file": ("t.ics", SEMESTER.read_bytes(), "text/calendar")},
    )
    assert over.status_code == 200


# -- what the owner reads ------------------------------------------------------------------------------


def test_the_pages_before_a_plan_are_counted_and_never_whose_they_were(web, tmp_path):
    going = {"sec-fetch-mode": "navigate"}
    for _again in range(3):
        web.get("/new", headers=going)
    web.get("/start", headers=going)
    web.get("/", headers=going)
    # A chat reading the link for its preview, a page fetched ahead, a script: not somebody coming.
    web.get("/new")
    web.get("/new", headers={**going, "sec-purpose": "prefetch"})
    web.get("/start", headers={"sec-fetch-mode": "cors"})
    token = _begin(web).split("/")[2]
    mine = web.get("/2027", headers=going).text  # and nor is who has a plan, whom the page sends to it (D400)
    assert mine.count('class="nw-start" href="/">Open my plan</a>') == 2
    assert token not in mine and 'class="nw-start" href="/start' not in mine
    rows = {b["name"]: b["well"] for b in service.brought_view(tmp_path, HOLIDAY)}
    assert rows == {
        "Page opened · The invitation": 3,
        "Page opened · The first question": 1,
        "Page opened · The front page": 1,
        "Timetable · Exams typed": 1,
    }
    lacks = "Without: account, timetable, Moodle, reminders, friends"
    assert [
        r["lacks"] for g in service.students_view(tmp_path, now=HOLIDAY)["groups"] for r in g["rows"]
    ] == [lacks]
    _save(web, token)
    assert [
        r["lacks"] for g in service.students_view(tmp_path, now=HOLIDAY)["groups"] for r in g["rows"]
    ] == [lacks.replace("account, ", "")]
    assert {b["name"] for b in service.brought_view(tmp_path, HOLIDAY)} >= {"A new account"}
    columns = [row[1] for row in _all(tmp_path, "PRAGMA table_info(brought)")]
    assert columns == ["day", "step", "way", "why", "times"]
    privacy = unescape(web.get("/privacy").text)
    assert "How many times the pages before a plan were opened each day" in privacy
    assert "is deleted 7 days after you last open it" in privacy
    assert "A plan you have not saved yet opens only in the browser" in unescape(web.get("/terms").text)
