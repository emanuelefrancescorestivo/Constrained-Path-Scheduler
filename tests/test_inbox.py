"""
Before friends try it (DECISIONS.md D43): a message to the owner from any page, a
copy of everything a plan keeps, the terms in draft, and an error log that names no
plan.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import inbox, service
from cps.store import _EXPORT, Store

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps.web import Config, create_app


def _unversioned(html: str) -> str:
    """A page with its files' plain names: pages name them under the release's
    version (D106, checked in test_full_check)."""
    return re.sub(r"/static/v/[0-9a-f]{10}/", "/static/", html)


EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SEMESTER = EXAMPLES / "sample-semester.ics"
MORNING = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)
TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-ab"


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(MORNING)


@pytest.fixture
def web(tmp_path, clock):
    config = Config(
        store=tmp_path,
        clock=clock,
        background=False,
        sweep_every=None,
        contact="owner@example.org",
        admin_token="owner-secret-key-0123456789",
    )
    with TestClient(create_app(config), raise_server_exceptions=False) as client:
        client.path = tmp_path
        yield client


def _start(web, lang: str = "en") -> str:
    files = {"file": ("timetable.ics", SEMESTER.read_bytes(), "text/calendar")}
    answer = web.post(
        "/start", data={"tz": "Europe/Paris", "lang": lang}, files=files, follow_redirects=False
    )
    return answer.headers["location"].split("/")[2]


def _all_text(path: Path, table: str) -> str:
    with closing(sqlite3.connect(Store(path).path)) as db:
        return json.dumps(db.execute(f"SELECT * FROM {table}").fetchall())


# --------------------------------------------------------------------------- #
# The error log
# --------------------------------------------------------------------------- #


def test_a_plan_s_address_and_an_e_mail_are_cut_out_of_what_is_kept():
    text = f"KeyError at /p/{TOKEN}/week for {TOKEN}, from sam@example.org"
    kept = inbox.scrub(text)
    assert TOKEN not in kept and "sam@example.org" not in kept
    assert kept.startswith("KeyError at /p/…/week")
    assert len(inbox.scrub("x" * 1000)) == 300


def test_the_same_error_is_one_row_counted_and_old_ones_go(tmp_path):
    store = Store(tmp_path)
    for minutes in (0, 5, 9):
        inbox.record_error(
            store,
            source="server",
            route=f"/p/{TOKEN}",
            kind="KeyError",
            message="'start'",
            now=MORNING + timedelta(minutes=minutes),
        )
    inbox.record_error(store, source="browser", route="/p/…/week", kind="TypeError", message="x", now=MORNING)
    rows = inbox.errors(store)
    assert [(r["kind"], r["count"]) for r in rows] == [("KeyError", 3), ("TypeError", 1)]
    assert rows[0]["route"] == "/p/…" and rows[0]["last"] > rows[0]["first"]
    assert inbox.errors_since(store, MORNING) == 4
    inbox.record_error(
        store, source="server", route="/", kind="Late", message="y", now=MORNING + timedelta(days=31)
    )
    assert [r["kind"] for r in inbox.errors(store)] == ["Late"]


def test_an_unexpected_server_error_is_logged_and_the_student_gets_a_page(web, monkeypatch):
    token = _start(web)

    def broken(*args, **kwargs):
        raise RuntimeError(f"no luck with /p/{token}")

    monkeypatch.setattr(service, "today_view", broken)
    answer = web.get(f"/p/{token}")
    assert answer.status_code == 500
    page = unescape(answer.text)
    assert "This is a mistake in the app, not yours." in page and f'href="/p/{token}"' in page
    (row,) = inbox.errors(Store(web.path))
    assert (row["source"], row["route"], row["kind"]) == ("server", "/p/{token}", "RuntimeError")
    assert row["message"] == "no luck with /p/…" and "app.py:" in row["detail"]
    assert token not in _all_text(web.path, "errors")


def test_a_browser_error_is_logged_without_the_address_and_not_endlessly(web):
    token = _start(web)
    report = {
        "kind": "TypeError",
        "message": "box is undefined",
        "file": "/static/calendar.js",
        "line": 412,
        "column": 9,
        "stack": "box@/static/calendar.js:412:9",
        "page": f"/p/{token}/week",
    }
    assert web.post("/errors", json=report).status_code == 204
    (row,) = inbox.errors(Store(web.path))
    assert (row["source"], row["route"], row["kind"]) == ("browser", "/p/…/week", "TypeError")
    assert "/static/calendar.js:412:9" in row["detail"]
    assert token not in _all_text(web.path, "errors")
    assert (
        web.post("/errors", content=b"not json", headers={"content-type": "application/json"}).status_code
        == 400
    )
    answers = [web.post("/errors", json=report).status_code for _ in range(12)]
    assert 429 in answers  # ten a minute per address
    assert web.post("/errors", json=report, headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_every_page_hears_its_scripts_errors(web):
    token = _start(web)
    for path in ("/", f"/p/{token}", "/privacy"):
        page = _unversioned(web.get(path).text)
        first = re.search(r'<script type="module" src="([^"]+)"', page)
        assert first and first.group(1) == "/static/errors.js", path
    script = web.get("/static/errors.js").text
    assert 'sendBeacon("/errors"' in script and "location.pathname" in script
    assert "if (abandoned(reason))" in script  # AUDIT 103: a transition the browser gave up is not a fault
    # AUDIT 256: nor is a formula the browser measures again in the next frame, which Match wrote each time.
    assert (
        "/^ResizeObserver loop/.test(event.message)" in script
        and "|| measuredLater(event)) return;" in script
    )


# --------------------------------------------------------------------------- #
# Feedback
# --------------------------------------------------------------------------- #


def test_feedback_from_any_page_reaches_the_owner_without_the_address(web):
    token = _start(web)
    today = web.get(f"/p/{token}").text
    assert f'href="/p/{token}/feedback?from=/p/{token}"' in today  # the Today panel
    trends = web.get(f"/p/{token}/trends").text  # and the footer of every other page
    assert f'href="/p/{token}/feedback?from=/p/{token}/trends"' in trends.replace("%2F", "/")
    form = web.get(f"/p/{token}/feedback?from=/p/{token}/week").text
    assert f'name="from" value="/p/{token}/week"' in form
    sent = web.post(
        f"/p/{token}/feedback",
        data={"kind": "confusing", "body": "  The week view hides Sunday.  ", "from": f"/p/{token}/week"},
    )
    assert sent.status_code == 200 and "Thank you" in sent.text
    (message,) = inbox.feedback(Store(web.path))
    assert (message["kind"], message["body"], message["page"], message["lang"]) == (
        "confusing",
        "The week view hides Sunday.",
        "/p/…/week",
        "en",
    )
    owner = unescape(web.get("/admin/owner-secret-key-0123456789/inbox").text)
    assert "The week view hides Sunday." in owner and "Something is confusing" in owner
    assert token not in owner
    assert web.get("/admin/wrong-key/inbox").status_code == 404
    web.post(f"/admin/owner-secret-key-0123456789/feedback/{message['id']}/seen")
    assert inbox.unseen(Store(web.path)) == 0


def test_a_message_must_say_something_and_what_about(web):
    token = _start(web)
    empty = web.post(f"/p/{token}/feedback", data={"kind": "idea", "body": " "})
    assert empty.status_code == 400 and "write a few words" in empty.text
    unsure = web.post(f"/p/{token}/feedback", data={"kind": "rant", "body": "Kept as typed"})
    assert unsure.status_code == 400 and "Kept as typed" in unsure.text
    assert web.post(f"/p/{token}/feedback", data={"kind": "idea", "body": "x" * 2001}).status_code == 400
    assert inbox.feedback(Store(web.path)) == []


def test_feedback_goes_with_the_plan(web):
    token = _start(web)
    service.send_feedback(web.path, token, kind="like", body="Lovely calendar", now=MORNING)
    assert Store(web.path).delete(token)
    assert inbox.feedback(Store(web.path)) == []


# --------------------------------------------------------------------------- #
# A copy of one's data
# --------------------------------------------------------------------------- #

# Every table, and where a plan's rows of it are in the copy: under its `_EXPORT`
# name, in "plan" (the document), or left out with the reason.
TABLES = {
    "subscriptions": "plan",
    "events": "events",
    "profiles": "profile",
    "posts": "posts",
    "photos": "photos",
    "follows": "follows",
    "kudos": "kudos",
    "comments": "comments",
    "checks": "checks",  # D141: the explanations and notes the student said were right
    "comment_likes": "comment_likes",  # D409: the hearts the student put on comments
    "names": "names",  # D409: who named the student with @, and whom they named
    "companions": "studied_with",  # D409: who a session was spent with, asked and answered
    "focus_challenges": "challenges",  # D409: the challenges between two, never the other's sessions
    "reports": "reports",
    "ai_usage": "ai_usage",
    "ai_refused": "ai_refused",  # D312: asked of a model past a limit, so not answered
    "blocks": "blocks",
    "study_groups": "groups",
    "group_members": "groups",
    "group_lines": "group_lines",  # D204: the lines the student wrote on a group's list
    "cards": "cards",
    "card_reviews": "card_reviews",
    "card_fits": "card_fit",
    "passkeys": "passkeys",
    "recovery_codes": "recovery_code",
    "push_devices": "reminder_devices",
    "feedback": "feedback",
    "course_topics": "shared_topics",
    "course_texts": "course_texts",  # D208: the text read from a course's files on Moodle
    "class_links": "class_link",  # D104: when it was made and its uses, not its code
    "shared_cards": "shared_links",  # D233: a session's words shared as a link, not its code
    "file_cards": "cards_made_for_classmates",  # D248: cards of a course's files, given to classmates
    "file_summaries": "summaries_made_for_classmates",  # D260: a week's summary, given to classmates
    "file_plans": "plans_made_for_classmates",  # D263: a course's plan from its files, given to classmates
    "file_games": "questions_made_for_classmates",  # D360: a lecture's questions for the games, given to them
    "file_open": "exam_questions_made_for_classmates",  # D387: a lecture's open questions, given to them
    "file_threads": "threads_read_for_classmates",  # D399: what a course's topics rest on, given to them
    "thread_votes": "threads_put_right",  # D399: what the student said of it
    "whole_texts": "",  # D360: a lecture's whole text, once for everybody who has it, no student named
    "course_files": "files_with_figures",  # D308: the lectures whose figures the games ask about
    "file_figures": "",  # D308: the course's own figures, no student named
    "cut_files": "",  # D308: which files were looked at for figures, no student named
    "brought": "",  # D353: how many timetables and keys were taken or refused, no plan named
    "courses_out": "",  # D359: the courses kept out at their teacher's request, no student named
    "class_cards": "cards_shared_with_the_class",  # D276: a student's cards in their class's deck
    "day_notes": "days",  # D381: how the student's days were, and where they went
    "class_rounds": "rounds_with_the_class",  # D379, D380: the day's questions and the surprise ones, played
    "accounts": "account",
    "sessions": "signed_in",
    "usage_consent": "usage_answer",
    "usage": "usage",
    "student_numbers": "number_on_the_owners_list",  # D334: which number a student is there
    "presence": "studying_now",  # D108: while a focus timer runs, for a student who said yes
    "buddies": "studying_together",  # D127: the pair, who asked, when; never the other's hours
    "places": "places_added",  # D133: the places the student added to the map
    "cheers": "cheers",  # D178: cheers sent and received, kept a day
    "shields": "shield",  # D321: when the address a phone asks was made; never its code
    "study_rooms": "study_rooms",  # D241: the rooms joined, their course and when; never their code
    "room_members": "study_rooms",
    "room_picks": "asked_in_rooms",  # D428: what one chose in a room, while it lasts
    "room_asks": "asked_in_rooms",
    "mail_links": None,  # a link's random value, used once and gone within a week
    "challenges": None,  # a ceremony's random value, gone in minutes
    "push_sent": None,  # which sessions were reminded, for three days
    "server_keys": None,  # the server's own key
    "errors": None,  # names no plan
    "moodle_reading": None,  # D211: how far a course's files are read, gone once read
    "class_lectures": None,  # D392: digests of lectures that the copy has as they are, in the timetable
    "premium_codes": None,  # the owner's codes, as digests; a plan's premium is in its document (D176)
}


def test_every_table_is_in_the_copy_or_left_out_on_purpose(tmp_path):
    with closing(sqlite3.connect(Store(tmp_path).path)) as db:
        tables = {
            name
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if not name.startswith("sqlite_")
        }
    assert tables <= set(TABLES), (
        f"a new table: add it to the copy (store._EXPORT) or say why not: {tables - set(TABLES)}"
    )
    assert {v for v in TABLES.values() if v} - {"plan", "photos"} == set(_EXPORT)


def test_the_copy_holds_the_plan_and_everything_kept_under_it(web):
    token = _start(web)
    other = _start(web)
    service.save_profile(
        web.path, token, {"handle": "sam_c", "university": "Università di Bologna", "old_enough": "1"}
    )
    service.save_profile(
        web.path, other, {"handle": "lea_m", "university": "Università di Bologna", "old_enough": "1"}
    )
    service.follow(web.path, token, "lea_m")
    subscription = service.load_subscription(web.path, token)
    assert subscription is not None
    service.add_cards(
        web.path, subscription, {"course": "Algebra 3", "front": "Rank?", "back": "dim of image"}, MORNING
    )
    service.send_feedback(web.path, token, kind="idea", body="Dark calendar please", now=MORNING)
    settings = web.get(f"/p/{token}/settings/data").text  # AI and your data (D103)
    assert f'href="/p/{token}/export" download' in settings
    answer = web.get(f"/p/{token}/export")
    assert answer.status_code == 200
    assert answer.headers["content-disposition"] == 'attachment; filename="study-plan-2026-09-29.json"'
    data = answer.json()
    assert data["plan"]["token"] == token and data["plan"]["ics_text"]
    assert [e["kind"] for e in data["events"]][:1] == ["start"]
    assert data["profile"][0]["handle"] == "sam_c"
    assert [(f["direction"], f["handle"]) for f in data["follows"]] == [("you follow", "lea_m")]
    assert [c["front"] for c in data["cards"]] == ["Rank?"]
    assert [f["body"] for f in data["feedback"]] == ["Dark calendar please"]
    assert other not in answer.text  # someone else appears by their handle only
    assert web.get("/p/" + "x" * 32 + "/export").status_code == 404


# --------------------------------------------------------------------------- #
# The terms, in draft
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("lang", "title", "draft"),
    [
        ("en", "Terms of use", "not yet read by a lawyer"),
        ("fr", "Conditions d'utilisation", "pas encore relu par un juriste"),
        ("it", "Condizioni d'uso", "non ancora letta da un avvocato"),
    ],
)
def test_the_terms_say_they_are_a_draft_in_each_language(web, lang, title, draft):
    page = unescape(web.get(f"/terms?lang={lang}").text)
    assert title in page and draft in page and "owner@example.org" in page
    assert 'href="/terms' in unescape(web.get(f"/?lang={lang}").text)


def test_a_message_points_at_a_part_of_its_page_and_the_owner_copies_them_for_claude(web):
    # D244 (the owner: "point you directly, from inside the app, at the things I have doubts about"):
    # a message sent from the sheet keeps what it points at; the inbox gives the unread as one text.
    token = _start(web)
    # D268 (the owner: "I really hope I am the only one who can point at something"): a student's
    # pages have Send feedback, not the pointing; a message's target from them is dropped.
    page = unescape(web.get(f"/p/{token}/courses").text)
    assert 'id="point-sheet"' not in page and "data-point-start" not in page and "point.js" not in page
    assert "Send feedback" in page and 'href="#point"' not in web.get(f"/p/{token}").text
    web.post(
        f"/p/{token}/feedback",
        data={
            "kind": "idea",
            "body": "From a student.",
            "from": "/",
            "target": '{"path": "main", "text": "x"}',
        },
    )
    assert inbox.feedback(Store(web.path))[0]["target"] is None
    # The owner marks this device from the review page; only a valid mark counts.
    web.cookies.set("cps_point", "0" * 64)
    assert "point.js" not in web.get(f"/p/{token}/courses").text
    web.cookies.clear()
    assert web.post("/admin/wrong-key-0123456789abcdefgh/point").status_code == 404
    marked = web.post("/admin/owner-secret-key-0123456789/point", follow_redirects=False)
    assert marked.status_code == 303 and "httponly" in marked.headers["set-cookie"].lower()
    assert "This device can point at a part of a page" in unescape(
        web.get("/admin/owner-secret-key-0123456789").text
    )
    page = unescape(web.get(f"/p/{token}/courses").text)
    assert 'id="point-sheet"' in page and "data-point-start" in page and "point.js" in page
    assert 'href="#point" data-point' in web.get(f"/p/{token}").text  # Today: its panel's foot
    target = {
        "path": "section#study-plan > ol > li:nth-of-type(2)",
        "text": "Week 8 · 14 Dec",
        "size": "1280×900",
        "theme": "dark",
    }
    sent = web.post(
        f"/p/{token}/feedback",
        data={
            "kind": "wrong",
            "body": "Too much space here.",
            "from": f"/p/{token}/courses/0",
            "target": json.dumps({**target, "extra": "x" * 50}),
        },
    )
    assert sent.status_code == 200 and "Sent: thank you." in unescape(sent.text)
    web.post(
        f"/p/{token}/feedback", data={"kind": "idea", "body": "A plain message.", "from": f"/p/{token}/week"}
    )
    newest, pointed = inbox.feedback(Store(web.path))[:2]
    assert pointed["target"] == target and newest["target"] is None  # the rest dropped
    assert inbox.clean_target("not json") == "" == inbox.clean_target('{"text": "no path"}')
    assert inbox.clean_target("[1]") == ""
    owner = unescape(web.get("/admin/owner-secret-key-0123456789/inbox").text)
    text = owner.split('id="for-claude"', 1)[1].split("</textarea>", 1)[0]
    assert "Notes from the app, 3 unread, newest first:" in text
    assert "/p/…/courses/0 on `section#study-plan > ol > li:nth-of-type(2)` («Week 8 · 14 Dec»)" in text
    assert "1280×900, dark, en" in text and "Too much space here." in text and token not in owner
    web.post("/admin/owner-secret-key-0123456789/feedback/seen")
    assert inbox.unseen(Store(web.path)) == 0
    assert 'id="for-claude"' not in web.get("/admin/owner-secret-key-0123456789/inbox").text
