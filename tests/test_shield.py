"""
The shield (DECISIONS.md D321; the owner's yes to the plan of Focus, 2026-12-24): the apps a student
chose wait while a session runs, because their iPhone asks.

What must hold: the address a phone reads says whether a session runs and how long is left, and
nothing else; it is not the plan's, and a new one ends the old; asked with no session, nothing is
kept; during one, each app opened counts once, for the student alone, up to the diary; the apps open
again at the session's end, for the minutes asked for, and when a session was left running; the trial
answers as a session would; the steps are not shown to students before the shortcut has its link.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service, shield, social
from cps.store import Store
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
LINK = "https://www.icloud.com/shortcuts/0123456789abcdef"


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def plan(tmp_path):
    sub = service.start_subscription(
        tz="Europe/Paris", ics=(ROOT / "examples/sample-semester.ics").read_bytes(), now=NOW
    )
    service.save_subscription(tmp_path, sub)
    return sub


@pytest.fixture
def web(tmp_path, clock):
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    return TestClient(create_app(config))


@pytest.fixture
def code(tmp_path, plan):
    return shield.code_of(Store(tmp_path), plan.token)


def _change(tmp_path, plan, change):
    return service.update_subscription(tmp_path, plan.token, change)


def _started(tmp_path, plan, at=NOW, **how):
    return _change(tmp_path, plan, lambda s: service.start_focus(s, "Algebra 3", now=at, **how))


def test_the_address_says_how_long_is_left_and_nothing_else(web, plan, code, tmp_path, clock):
    before = service.load_subscription(tmp_path, plan.token)
    assert web.get(f"/shield/{code}").text == "free"
    assert service.load_subscription(tmp_path, plan.token) == before  # asked with no session: nothing kept
    _started(tmp_path, plan, goal=45)
    clock[0] = NOW + timedelta(minutes=27, seconds=40)
    told = web.get(f"/shield/{code}")
    assert told.text == "Repetita: 18 minutes to go."  # the clock's own minutes
    assert told.headers["cache-control"] == "no-store" and told.headers["x-robots-tag"] == "noindex"
    assert "Algebra" not in told.text and "text/plain" in told.headers["content-type"]
    # Past its length, until the session is ended or taken to be over (`focus_until`).
    clock[0] = NOW + timedelta(minutes=50)
    assert web.get(f"/shield/{code}").text == "Repetita: your 45 min are done. Finish first."
    clock[0] = NOW + timedelta(minutes=61)
    assert web.get(f"/shield/{code}").text == "free"
    # Nobody's address, and anything that is no address, let the app open.
    for other in ("AAAAAAAAAAAA", "short", plan.token[:40]):
        assert web.get(f"/shield/{other}").text == "free"


@pytest.mark.parametrize("lang, says", [("it", "mancano 45 minuti"), ("fr", "encore 45 minutes")])
def test_the_phone_is_answered_in_the_plans_language(web, plan, code, tmp_path, lang, says):
    _change(tmp_path, plan, lambda s: service.set_language(s, lang))
    _started(tmp_path, plan, goal=45)
    told = web.get(f"/shield/{code}", headers={"accept-language": "en"}).text
    assert says in told and "Repetita" in told  # the word the shortcut looks for


def test_without_a_length_and_in_a_pause_the_apps_wait_too(web, plan, code, tmp_path, clock):
    _started(tmp_path, plan, goal=0)
    clock[0] = NOW + timedelta(minutes=12)
    assert web.get(f"/shield/{code}").text == "Repetita: 12 minutes in. This app waits for the end."
    _change(tmp_path, plan, service.cancel_focus)
    _started(tmp_path, plan, at=clock[0], goal=45, rhythm=True)
    clock[0] += timedelta(minutes=27)  # two minutes into the pause after 25: the clock stands at 25
    assert web.get(f"/shield/{code}").text == "Repetita: 20 minutes to go."


def test_each_app_turned_away_counts_once_up_to_the_diary(web, plan, code, tmp_path, clock):
    _started(tmp_path, plan, goal=45)
    for seconds in (60, 61, 63, 70, 200):  # the first three are one tap on one app
        clock[0] = NOW + timedelta(seconds=seconds)
        assert "to go" in web.get(f"/shield/{code}").text
    beat = web.post(f"/p/{plan.token}/focus/beat").json()
    assert beat["turned"] == 3 and beat["turned_words"] == "3 temptations turned away"
    clock[0] = NOW + timedelta(minutes=46)
    web.post(f"/p/{plan.token}/focus/finish")
    assert web.get(f"/shield/{code}").text == "free"  # Finish opens the apps at once
    page = unescape(web.get(f"/p/{plan.token}/log").text)
    assert "<b>3</b><small>temptations turned away</small>" in page
    post = social.posts_of(Store(tmp_path), plan.token, "session", limit=1)[0]
    assert post.data["turned"] == 3
    # The student's own page says it; nobody else's does.
    zone = service._zone("Europe/Paris")
    mine = service.post_card(post, viewer=plan.token, now=clock[0], zone=zone)
    theirs = service.post_card(post, viewer="someone-else", now=clock[0], zone=zone)
    assert mine["turned"] == "3 temptations turned away" and not theirs["turned"]


def test_a_message_that_cannot_wait_opens_the_apps_for_five_minutes(web, plan, code, tmp_path, clock):
    _started(tmp_path, plan, goal=45)
    assert "to go" in web.get(f"/shield/{code}").text
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    assert 'id="live-shield"' in page and "Open my apps for 5 minutes" in page
    web.post(f"/p/{plan.token}/focus/shield/open")
    assert web.get(f"/shield/{code}").text == "free"
    assert "Your apps are open until 18:05" in unescape(web.get(f"/p/{plan.token}/focus").text)
    clock[0] = NOW + timedelta(minutes=5)
    assert "to go" in web.get(f"/shield/{code}").text
    _change(tmp_path, plan, service.cancel_focus)
    assert web.post(f"/p/{plan.token}/focus/shield/open").status_code == 400  # no session to open them in


def test_the_trial_answers_as_a_session_would(web, plan, code, tmp_path, clock, monkeypatch):
    monkeypatch.setattr(shield, "SHORTCUT", LINK)
    state = f"/p/{plan.token}/focus/shield/state"
    assert web.get(state).json() == {"trying": False, "proved": False}
    page = web.post(f"/p/{plan.token}/focus/shield/try", headers={"user-agent": IPHONE}).text
    assert f'data-waiting="{state}"' in page and "Now open Instagram." in page
    clock[0] = NOW + timedelta(seconds=20)
    assert web.get(f"/shield/{code}").text == "Repetita: it works. While you study, this app waits."
    assert web.get(state).json() == {"trying": True, "proved": True}
    page = web.get(f"/p/{plan.token}/focus/shield", headers={"user-agent": IPHONE}).text
    assert "It works." in page and "data-waiting" not in page
    assert "Your apps wait while you study" in web.get(f"/p/{plan.token}/focus").text  # Focus says so too
    clock[0] = NOW + timedelta(minutes=3)
    assert web.get(f"/shield/{code}").text == "free" and web.get(state).json()["trying"] is False
    # A trial is no temptation: a session started within its minutes begins from none.
    web.post(f"/p/{plan.token}/focus/shield/try")
    _started(tmp_path, plan, at=clock[0], goal=45)
    web.get(f"/shield/{code}")
    assert not service.load_subscription(tmp_path, plan.token).options["focus"].get("turned")


def test_the_steps_wait_for_the_shortcuts_link_but_for_the_owner(web, plan, tmp_path, monkeypatch):
    """A step that does not work on a real iPhone is worse than none: the owner tries them first."""
    monkeypatch.setattr(shield, "SHORTCUT", "")
    there = f"/p/{plan.token}/focus/shield"
    page = unescape(web.get(there, headers={"user-agent": IPHONE}).text)
    assert "shield-address" not in page and "Settings › Focus" in page  # the phone's own way, as before
    view = service.shield_view(tmp_path, plan, "iphone", "https://x", owner=True)
    assert view["shown"] and view["draft"] and view["address"].startswith("https://x/shield/")
    assert not service.shield_view(tmp_path, plan, "windows", "https://x", owner=True)["shown"]
    monkeypatch.setattr(shield, "SHORTCUT", LINK)
    page = unescape(web.get(there, headers={"user-agent": IPHONE}).text)
    assert f'href="{LINK}" data-copy-then="#shield-address"' in page and "Only you see" not in page
    code = shield.code_of(Store(tmp_path), plan.token)
    assert f'value="http://testserver/shield/{code}"' in page and plan.token not in code
    assert "/shield/" not in web.get(there).text.split("<main", 1)[1].split("lock-name")[0]  # not on a laptop


def test_a_new_address_ends_the_old_and_goes_with_the_plan(web, plan, code, tmp_path):
    _started(tmp_path, plan, goal=45)
    assert "to go" in web.get(f"/shield/{code}").text
    web.post(f"/p/{plan.token}/focus/shield/new")
    kept = Store(tmp_path)
    fresh = shield.code_of(kept, plan.token)
    assert fresh != code and web.get(f"/shield/{code}").text == "free"
    assert "to go" in web.get(f"/shield/{fresh}").text
    assert shield.code_of(kept, plan.token) == fresh  # asked for again, the same
    assert fresh not in str(service.export_data(tmp_path, plan.token))  # its student's copy: not the key
    service.delete_subscription(tmp_path, plan.token)
    assert shield.owner_of(kept, fresh) is None


def test_the_address_is_copied_in_the_tap_that_opens_the_shortcut():
    script = (STATIC / "shield.js").read_text(encoding="utf-8")
    tap = script[script.index('addEventListener("click"') :]
    assert tap.index("writeText(") < tap.index("let asking") and "await" not in tap[: tap.index("let asking")]
    # Back from the app opened, the page asks at once whether it worked.
    assert 'addEventListener("visibilitychange", look)' in script
