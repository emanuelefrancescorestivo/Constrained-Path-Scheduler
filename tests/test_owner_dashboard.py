"""
The owner's dashboard from inside the app (DECISIONS.md D317).

What must hold. Students' numbers, the list of them (D334, tests/test_students_list.py), what they use and
what AI costs open under You for one account: the one
whose confirmed address is the server's (`CPS_OWNER`, else its contact). For everyone else, a student signed
in to their own plan included, those pages do not exist and nothing speaks of them; an address nobody has
confirmed opens nothing, as anyone could have signed up with it. The pages never name the review key, and
lead to nothing that acts on a student: that stays behind the key. They only read, but for a course that its
teacher asks to keep out (D359, tests/test_course_out.py).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = ROOT / "examples" / "sample-semester.ics"
MORNING = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)
PASSWORD = "violet tram winter pencil"
OWNER, STUDENT = "runs.it@example.org", "ana.rossi@example.org"
ADMIN = "the-owners-key-for-these-tests"
PAGES = {
    "": "Metrics",
    "/students": "Students, one by one",
    "/usage": "What students use",
    "/ai": "What AI costs",
    "/courses": "Courses kept out",
}


def _app(root: Path, mails: list, **options):
    options = {"contact": OWNER, "accounts": True, "mailer": mails.append, **options}
    config = Config(
        store=root,
        clock=lambda: MORNING,
        background=False,
        sweep_every=None,
        remind_every=None,
        admin_token=ADMIN,
        **options,
    )
    return create_app(config)


def _join(app, email: str, mails: list, *, confirm: bool) -> tuple[TestClient, str]:
    """A browser signed in to a new account of that address, and its plan."""
    web = TestClient(app)
    answer = web.post("/account/signup", data={"email": email, "password": PASSWORD}, follow_redirects=False)
    assert answer.status_code == 303
    files = {"file": ("timetable.ics", SEMESTER.read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    token = start.headers["location"].split("/")[2]
    if confirm:
        value = re.search(r"/account/confirm/(\S+)", mails[-1].body).group(1)
        assert web.post(f"/account/confirm/{value}", follow_redirects=False).status_code == 303
    return web, token


@pytest.fixture
def mails() -> list:
    return []


def test_the_owner_s_account_opens_its_pages_from_you(tmp_path, mails):
    web, token = _join(_app(tmp_path, mails), OWNER, mails, confirm=True)
    you = unescape(web.get(f"/p/{token}/you").text)
    assert f'href="/p/{token}/dashboard"' in you and "Dashboard" in you
    for path, title in PAGES.items():
        answer = web.get(f"/p/{token}/dashboard{path}")
        page = unescape(answer.text)
        assert answer.status_code == 200 and f"<h1>{title}</h1>" in page, path
        # In the app: its tabs, a way back, and the pages a tap apart.
        assert f'<p class="back"><a href="/p/{token}/you">' in page and 'class="tabbar"' in page
        assert all(f'href="/p/{token}/dashboard{other}"' in page for other in PAGES), path
        # Nothing of the review page: neither its key nor a way to it.
        assert ADMIN not in page and "/admin/" not in page, path
        assert answer.headers["cache-control"] == "no-store"
    assert "Made a plan" in unescape(web.get(f"/p/{token}/dashboard").text)
    sheet = web.get(f"/p/{token}/dashboard/ai.csv")
    assert sheet.status_code == 200 and sheet.headers["content-type"].startswith("text/csv")
    # The month asked for keeps to the app's own addresses.
    earlier = unescape(web.get(f"/p/{token}/dashboard/ai", params={"month": "2026-08"}).text)
    assert "/admin/" not in earlier and f"/p/{token}/dashboard/ai?month=2026-09" in earlier


def test_the_owner_tries_the_card_of_the_day_before_the_others(tmp_path, mails):
    """D425: it begins with each student's new semester; who made it can have it on their own plan before."""
    app = _app(tmp_path, mails)
    web, token = _join(app, OWNER, mails, confirm=True)
    ana, other = _join(app, STUDENT, mails, confirm=True)
    ask = f"/p/{token}/dashboard/card"
    assert f'action="{ask}"' in web.get(f"/p/{token}/dashboard").text
    assert web.get(f"/p/{token}/deck").url.path == f"/p/{token}"  # not yet: Today
    assert ana.post(f"/p/{other}/dashboard/card").status_code == 404
    assert ana.get(f"/p/{other}/deck").url.path == f"/p/{other}"
    assert web.post(ask).url.path == f"/p/{token}/deck"
    assert f'action="{ask}"' not in web.get(f"/p/{token}/dashboard").text
    assert service.load_subscription(tmp_path, other).options.get("deck") is None


def test_nobody_else_sees_that_there_is_one(tmp_path, mails):
    app = _app(tmp_path, mails)
    _web, owner = _join(app, OWNER, mails, confirm=True)
    ana, token = _join(app, STUDENT, mails, confirm=True)
    assert "/dashboard" not in ana.get(f"/p/{token}/you").text
    for path in (*PAGES, "/ai.csv"):
        gone = ana.get(f"/p/{token}/dashboard{path}")
        assert gone.status_code == 404 and "What AI costs" not in gone.text, path
        # The owner's own address, held by someone else: asked to sign in, as any plan's page.
        refused = ana.get(f"/p/{owner}/dashboard{path}", follow_redirects=False)
        assert refused.status_code == 303 and refused.headers["location"].startswith("/account/signin"), path
        assert TestClient(app).get(f"/p/{owner}/dashboard{path}", follow_redirects=False).status_code == 303


def test_an_address_nobody_confirmed_opens_nothing_and_says_what_to_do(tmp_path, mails):
    web, token = _join(_app(tmp_path, mails), OWNER, mails, confirm=False)
    you = unescape(web.get(f"/p/{token}/you").text)
    assert f"/p/{token}/dashboard" not in you
    assert "Confirm your e-mail address to open it" in you and f'href="/p/{token}/settings/account"' in you
    for path in (*PAGES, "/ai.csv"):
        assert web.get(f"/p/{token}/dashboard{path}").status_code == 404, path


@pytest.mark.parametrize(
    ("options", "opens"),
    [
        ({"contact": None}, ""),
        ({"contact": "write to me"}, ""),
        ({"contact": STUDENT}, ""),
        ({"contact": STUDENT, "owner": OWNER}, "yes"),  # CPS_OWNER names another address than the contact
        ({"contact": OWNER, "owner": STUDENT}, ""),
        ({"contact": f"  {OWNER.upper()} "}, "yes"),  # an address is kept in lower case, trimmed
    ],
)
def test_the_server_names_whose_account_it_is(tmp_path, mails, options, opens):
    web, token = _join(_app(tmp_path, mails, **options), OWNER, mails, confirm=True)
    assert web.get(f"/p/{token}/dashboard").status_code == (200 if opens else 404)


def test_without_accounts_there_is_only_the_key(tmp_path, mails):
    app = _app(tmp_path, mails, accounts=False)
    web = TestClient(app)
    files = {"file": ("timetable.ics", SEMESTER.read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    token = start.headers["location"].split("/")[2]
    assert web.get(f"/p/{token}/dashboard").status_code == 404
    assert "/dashboard" not in web.get(f"/p/{token}/you").text
    assert web.get(f"/admin/{ADMIN}/metrics").status_code == 200


def test_the_settings_name_the_owner(monkeypatch):
    monkeypatch.setenv("CPS_CONTACT", "hello@example.org")
    monkeypatch.delenv("CPS_OWNER", raising=False)
    assert Config.from_env().owner is None and Config.from_env().contact == "hello@example.org"
    monkeypatch.setenv("CPS_OWNER", OWNER)
    assert Config.from_env().owner == OWNER


def test_an_address_this_server_cannot_check_opens_nothing(tmp_path, mails):
    # The demo shows its e-mails on the screen: whoever signs up with the owner's address would confirm it.
    shown, token = _join(_app(tmp_path / "demo", mails, show_mail=True), OWNER, mails, confirm=True)
    # A server that sends no e-mail: the address stays unproven, and nothing promises otherwise.
    silent, other = _join(_app(tmp_path / "silent", mails, mailer=None), OWNER, mails, confirm=False)
    for web, plan in ((shown, token), (silent, other)):
        assert "/dashboard" not in web.get(f"/p/{plan}/you").text
        assert "Confirm your e-mail address to open it" not in web.get(f"/p/{plan}/you").text
        assert web.get(f"/p/{plan}/dashboard").status_code == 404


def test_reading_it_leaves_no_trace_in_what_it_counts(tmp_path, mails):
    web, token = _join(_app(tmp_path, mails), OWNER, mails, confirm=True)
    service.update_subscription(tmp_path, token, lambda s: service.first_run_at(s, "today"))  # tours may show

    def visits() -> int:
        return sum(kind == "visit" for _t, _at, kind, _d in service._store(tmp_path).all_events("2026"))

    before = visits()
    for path in PAGES:
        # Spark's tour of You is about You: not laid over these pages, nor spent by them.
        assert 'id="tour"' not in web.get(f"/p/{token}/dashboard{path}").text, path
    assert visits() == before
    assert 'id="tour" data-name="you"' in web.get(f"/p/{token}/you").text
    assert visits() == before + 1  # as any page a student opens


def test_a_device_keeps_no_copy_of_it():
    """The service worker keeps a plan's pages for a day without a network (D33); not these."""
    worker = (ROOT / "src/cps/web/static/sw.js").read_text(encoding="utf-8")
    assert 'url.pathname.startsWith("/p/") && !UNKEPT.test(url.pathname)' in worker
    unkept = re.compile(re.search(r"const UNKEPT = /(.+)/;", worker).group(1).replace(r"\/", "/"))
    assert all(unkept.search(f"/p/abc/dashboard{path}") for path in (*PAGES, "/ai.csv"))
    assert not any(unkept.search(f"/p/abc{path}") for path in ("", "/you", "/courses/2", "/dashboards"))


def test_the_owner_s_words_are_in_every_language():
    from cps.locales import es, fr, it

    for words in ("Dashboard", "Confirm your e-mail address to open it", "Usage"):
        assert all(words in book.MESSAGES for book in (it, fr, es)), words
    with service.use("it"):
        assert service.translate("Usage") == "Uso"
    # AUDIT 235: the students of a course are not its lectures.
    assert it.MESSAGES["Class groups"] == "Classi" and fr.MESSAGES["Class groups"] == "Classes"
