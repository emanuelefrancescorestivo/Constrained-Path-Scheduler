"""
A plan's screens at once (D325; the owner, 2026-12-24: "make the app drastically faster"). What must hold:
a screen is named by what it says, so a phone that shows its own copy first learns whether it changed; what
is asked for before anyone opens it changes nothing and is not counted; the calendar comes with its days;
one request opens the database once and reads a plan once; and the service worker plays its part.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from cps import service
from cps import store as stores
from cps.web import Config, create_app
from cps.web import app as web_app
from tests.test_spark_feed import _person

MADE = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)  # a Monday
SCENES = Path(__file__).with_name("worker_scenes.mjs")
STATIC = Path(web_app.__file__).parent / "static"


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return Clock(MADE + timedelta(days=2, hours=5))


@pytest.fixture
def web(tmp_path, clock):
    config = Config(store=tmp_path, clock=clock, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the worker's script")
def test_the_worker_keeps_the_screens_and_drops_them_when_it_must():
    done = subprocess.run(["node", str(SCENES)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr


PLACES = ("", "/week", "/courses", "/community", "/you")


def test_a_screen_has_the_same_name_until_it_says_something_else(web, tmp_path, clock):
    sub = _person(tmp_path, "ada")
    for place in PLACES:
        web.get(f"/p/{sub.token}{place}")  # the first visit of each is not kept: its tour is shown once
    for place in (*PLACES, "/cards", "/play", "/focus", "/courses/0", "/settings", "/todo"):
        path = f"/p/{sub.token}{place}"
        web.get(path)
        first = web.get(path)
        name = first.headers.get("x-page")
        assert name and f'<html data-page="{name}" ' in first.text, path
        # Asked again by a phone that has it: nothing to send. A minute on, too, though the sky has moved.
        clock.now += timedelta(minutes=2)
        same = web.get(path, headers={"X-Renew": name})
        assert (same.status_code, same.content, same.headers["x-page"]) == (204, b"", name), path
        clock.now -= timedelta(minutes=2)
    today = web.get(f"/p/{sub.token}").headers["x-page"]
    due = (clock.now + timedelta(days=4)).date().isoformat()
    web.post(f"/p/{sub.token}/tasks", data={"name": "Buy paper", "due": due, "hours": "1"})
    changed = web.get(f"/p/{sub.token}", headers={"X-Renew": today})
    assert changed.status_code == 200 and changed.headers["x-page"] != today and "Buy paper" in changed.text


def test_what_moves_by_itself_is_no_change_and_a_new_release_is_one():
    page = (
        '<html data-hour="96" lang="en"><meta name="theme-color" content="#f5d2e0"><body data-sky="morning" '
        'data-sun="97" data-on-icon="2026-10-05 2"><img src="/icon/week-4-96-auto.svg">'
        '<link href="/static/v/0123456789/style.css">'
        '<span class="dl-now dl-x13"></span><script>{"now":{"date":"2026-10-05","minute":500}}</script>'
        '<g fill="url(#lv563)"></g><span data-passing>Algebra · for 12 minutes</span>{more}'
    )
    later = page
    for was, now in {
        '"96"': '"100"', "f5d2e0": "fad4d7", "morning": "afternoon", '"97"': '"101"', "4-96": "4-100",
        "dl-x13": "dl-x14", "500": "505", "lv563": "lv999", "12 min": "17 min", "05 2": "05 1",
    }.items():  # fmt: skip
        assert was in later
        later = later.replace(was, now)
    assert web_app.page_name(page) == web_app.page_name(later)
    assert web_app.page_name(page) != web_app.page_name(page.replace("{more}", "a new post"))
    # AUDIT 258: told that nothing had changed, a phone went on showing the last release's look and scripts.
    assert web_app.page_name(page) != web_app.page_name(page.replace("0123456789", "abcdef0123"))


def test_a_screen_says_which_release_it_is_of(web, tmp_path):
    sub = _person(tmp_path, "ada")
    web.get(f"/p/{sub.token}/you")  # its first visit is not kept
    you = web.get(f"/p/{sub.token}/you")
    release = you.headers["x-release"]
    assert f"/static/v/{release}/style.css" in you.text
    assert f'const VERSION = "v7-{release}";' in web.get("/sw.js").text  # what the worker compares it with
    # In a phone's words: this screen under another release's name is not this one.
    before = you.text.replace(release, "0123456789")
    assert web.get(f"/p/{sub.token}/you", headers={"X-Renew": web_app.page_name(before)}).status_code == 200


def test_what_is_shown_once_waits_for_someone_to_see_it(web, tmp_path):
    sub = _person(tmp_path, "ada")
    path = f"/p/{sub.token}/courses"
    ahead = web.get(path, headers={"X-Ahead": "1"})
    assert ahead.status_code == 200 and "x-page" not in ahead.headers  # a first visit: not to be kept
    assert "courses" not in service.tours_seen(service.load_subscription(tmp_path, sub.token))
    opened = web.get(path)
    assert 'class="tour' in opened.text and "x-page" not in opened.headers
    assert "courses" in service.tours_seen(service.load_subscription(tmp_path, sub.token))
    # A badge to announce: neither to a copy kept ahead nor to one asked for again behind it.
    web.get(f"/p/{sub.token}")
    cheer = {
        "name": "First",
        "how": "",
        "icon": "flame",
        "group": "habit",
        "tier": 1,
        "roman": "I",
        "rare": False,
        "lit": True,
    }
    told = []

    def announce(store, subscription, now=None):
        if subscription.options.get("cheered") == ["streak-1"]:
            return None, None
        told.append(1)
        options = {**subscription.options, "cheered": ["streak-1"]}
        return {**cheer, "key": "streak-1", "more": 0}, service.replace(subscription, options=options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(service, "achievement_cheer", announce)
        for header in ({"X-Ahead": "1"}, {"X-Renew": "0123456789abcdef"}):
            quiet = web.get(f"/p/{sub.token}", headers=header)
            assert quiet.status_code == 200 and "x-page" not in quiet.headers
        assert service.load_subscription(tmp_path, sub.token).options.get("cheered") != ["streak-1"]
        assert "data-cheer" in web.get(f"/p/{sub.token}").text
        after = web.get(f"/p/{sub.token}")
        assert "data-cheer" not in after.text and "x-page" in after.headers
    assert len(told) == 3


def test_a_screen_asked_for_ahead_is_not_counted_and_gives_way(web, tmp_path, clock, monkeypatch):
    sub = _person(tmp_path, "ada")
    service.answer_usage(tmp_path, sub.token, True, clock.now)
    used = lambda: service.usage_view(tmp_path, sub.token)  # noqa: E731
    before = used()
    assert web.get(f"/p/{sub.token}/courses", headers={"X-Ahead": "1"}).status_code == 200
    assert used() == before
    web.get(f"/p/{sub.token}/courses", headers={"X-Ahead": "tap"})  # touched: about to be opened
    assert used() != before
    monkeypatch.setattr(web_app, "AHEAD_ROOM", 0)  # as when others are being answered
    assert web.get(f"/p/{sub.token}/courses", headers={"X-Ahead": "1"}).status_code == 503
    assert web.get(f"/p/{sub.token}/courses", headers={"X-Ahead": "tap"}).status_code == 200


def test_the_calendar_comes_with_the_days_it_opens_on(web, tmp_path, clock):
    sub = _person(tmp_path, "ada")
    page = web.get(f"/p/{sub.token}/week").text
    given = json.loads(
        re.search(r'<script type="application/json" id="calendar-days">(.*?)</script>', page)[1]
    )
    first = clock.now.date() - timedelta(days=7)
    asked = web.get(f"/p/{sub.token}/calendar.json?start={first}&days=21").json()
    assert given == asked and len(given["days"]) == 21 and given["items"]
    # What any screen asks for first is within them: 1, 3 or 7 days with a week on each side, or a week.
    assert 'id="calendar-days"' not in web.get(f"/p/{sub.token}").text
    # A label cannot end the element it is in.
    web.post(f"/p/{sub.token}/tasks", data={"name": "</script><b>x", "due": "2026-10-09", "hours": "1"})
    page = web.get(f"/p/{sub.token}/week").text
    assert "</script><b>x" not in unescape(page.split('id="calendar-days">', 1)[1].split("</script>", 1)[0])


def test_a_page_opens_the_database_once_and_reads_a_plan_once(web, tmp_path, monkeypatch):
    sub = _person(tmp_path, "ada")
    web.get(f"/p/{sub.token}")
    made, read = [], []
    connect, loads = sqlite3.connect, json.loads
    monkeypatch.setattr(stores.sqlite3, "connect", lambda *a, **k: made.append(connect(*a, **k)) or made[-1])
    plan = service._store(tmp_path).get(sub.token)
    size = len(json.dumps(plan))
    monkeypatch.setattr(
        stores.json, "loads", lambda text: (len(text) >= size - 200 and read.append(1), loads(text))[1]
    )
    made.clear()
    read.clear()
    assert web.get(f"/p/{sub.token}").status_code == 200
    assert 1 <= len(made) <= 3  # one, or as many as were open at once
    assert len(read) == 1
    for connection in made:  # and none is left open
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")


def test_connections_kept_for_a_request_are_used_one_at_a_time(tmp_path):
    store = stores.Store(tmp_path)
    store.put("a" * 24, {"n": 1})
    with stores.connections_kept():
        with store.connection() as outer:
            outer.row_factory = sqlite3.Row
            with store.connection() as inner:
                assert inner is not outer  # a use inside another is a transaction of its own
        with store.connection() as again:
            assert again in (outer, inner) and again.row_factory is None
        read = store.get("a" * 24)
        assert store.get("a" * 24) is read
        stores.Store(tmp_path).update("a" * 24, lambda data: ({"n": data["n"] + 1}, None))
        assert store.get("a" * 24) == {"n": 2}  # written meanwhile: read again
        with pytest.raises(RuntimeError), store.connection() as failed:
            failed.execute("DELETE FROM subscriptions")
            raise RuntimeError
        assert store.get("a" * 24) == {"n": 2}  # undone, as before
    with pytest.raises(sqlite3.ProgrammingError):
        outer.execute("SELECT 1")


def test_a_page_follows_its_copy_on_the_phone_only(web, tmp_path):
    sub = _person(tmp_path, "ada")
    assert re.search(r'src="/static/v/[0-9a-f]{10}/fresh\.js"', web.get(f"/p/{sub.token}").text)
    assert "fresh.js" not in web.get("/").text
    # A page that follows a job asks for itself again when it is done: not kept meanwhile.
    marks = {re.search(r"data-\w+", mark)[0] for mark in web_app.FOLLOWING}
    templates = "".join(p.read_text(encoding="utf-8") for p in (STATIC.parent / "templates").glob("*.html"))
    assert all(f"{mark}=" in templates for mark in marks)
    names = {f"{name.stem}.html" for name in (STATIC.parent / "templates").glob("*.html")}
    assert names >= web_app.KEPT_PAGES
