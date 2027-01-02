"""
Study rooms (DECISIONS.md D241): a running focus session opened as a room has a link to
send; a classmate who opens it joins with their own plan, their own session in the room;
everyone sees who is in and the minutes left, the same end for all; leaving, finishing or
cancelling takes one out. Anyone with the link sees how many are in, never who.

Since D418 (the owner: "focus insieme facile") nobody needs a plan first: who opens the link studies at
once, in a plan of their own with nothing in it yet, and is asked for their exams once the session has
ended; who has a plan elsewhere signs in and comes back to the room; and a session can start in a room from
the focus page.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import accounts, service, social
from cps.store import Store

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris
COURSE = "Algebra 3"


def _student(where: Path, handle: str = "") -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(COURSE, None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    if handle:
        social.set_profile(
            Store(where),
            sub.token,
            handle=handle,
            university="Université Lyon 1",
            programme="Maths",
            old_enough=True,
        )
    return service.load_subscription(where, sub.token)


def _running(where: Path, sub: service.Subscription, goal: int = 60, course: str = COURSE):
    sub = service.start_focus(sub, course, goal=goal, now=NOW)
    service.save_subscription(where, sub)
    return sub


def test_a_session_opened_as_a_room_is_joined_with_one_s_own_plan(tmp_path):
    ada, bob = _student(tmp_path, "ada_x"), _student(tmp_path, "bob")
    with pytest.raises(service.InvalidInput, match="start a focus session first"):
        service.open_study_room(tmp_path, ada, NOW)
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada), NOW)
    code = ada.options["focus"]["room"]
    assert service.open_study_room(tmp_path, ada, NOW) is ada  # the room it is in already
    room = social.get_room(Store(tmp_path), code)
    assert room.until == (NOW + timedelta(minutes=60)).isoformat(timespec="seconds")
    # Bob has no session running: one starts on the room's course, as long as what is left of it (D418).
    later = NOW + timedelta(minutes=10)
    bob = service.join_study_room(tmp_path, bob, code, later)
    focus = bob.options["focus"]
    assert focus["course"] == COURSE and focus["goal"] == 50 and focus["room"] == code
    view = service.study_room_view(tmp_path, bob, later)
    assert [p["handle"] for p in view["people"]] == ["ada_x", "bob"]
    assert view["left"] == 50 and view["ends"] == "09:00" and view["open"] and not view["host"]
    # Anyone with the link: the course, how many and the minutes left; never who.
    public = service.study_room_public(tmp_path, code, later)
    seen = {"code": code, "course": COURSE, "people": 2, "left": 50, "open": True}
    assert public == {**seen, "timed": True, "full": False, "scene": "sea"}


def test_a_running_session_goes_in_and_ending_it_leaves_the_room(tmp_path):
    ada, cy = _student(tmp_path, "ada_x"), _student(tmp_path, "cyd")
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada, goal=0), NOW)
    code = ada.options["focus"]["room"]
    room = social.get_room(Store(tmp_path), code)
    assert room.until == (NOW + social.ROOM_MOST).isoformat(timespec="seconds")  # no length chosen
    bob = service.join_study_room(tmp_path, _student(tmp_path, "bob"), code, NOW)
    assert bob.options["focus"]["goal"] == 0  # nor has who joins: the room's three hours are not a length
    social.leave_room(Store(tmp_path), bob.token, code, NOW)
    cy = service.join_study_room(tmp_path, _running(tmp_path, cy, goal=25, course="Analysis 3"), code, NOW)
    assert cy.options["focus"]["course"] == "Analysis 3" and cy.options["focus"]["goal"] == 25
    assert len(social.room_people(Store(tmp_path), code)) == 2
    service.sync_presence(tmp_path, service.cancel_focus(cy), NOW)  # cancelled: out of the room
    assert social.room_people(Store(tmp_path), code) == [ada.token]
    ada = service.leave_study_room(tmp_path, ada, NOW)
    assert "room" not in ada.options["focus"] and social.room_people(Store(tmp_path), code) == []
    assert service.study_room_view(tmp_path, ada, NOW) is None


def test_an_ended_a_full_or_a_blocked_room_is_refused(tmp_path):
    ada = _student(tmp_path, "ada_x")
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada, goal=25), NOW)
    code = ada.options["focus"]["room"]
    late = _student(tmp_path, "lat")
    with pytest.raises(service.InvalidInput, match="has ended"):
        service.join_study_room(tmp_path, late, code, NOW + timedelta(minutes=26))
    with pytest.raises(service.InvalidInput, match="has ended"):
        service.join_study_room(tmp_path, late, "nosuchroomxx", NOW)
    blocked = _student(tmp_path, "blk")
    social.block(Store(tmp_path), ada.token, blocked.token)
    with pytest.raises(service.InvalidInput, match="not open to you"):
        service.join_study_room(tmp_path, blocked, code, NOW)
    for _ in range(social.ROOM_PEOPLE - 1):
        service.join_study_room(tmp_path, _student(tmp_path), code, NOW)
    with pytest.raises(service.InvalidInput, match="full"):
        service.join_study_room(tmp_path, late, code, NOW)


def test_a_deleted_plan_takes_its_rooms_with_it(tmp_path):
    ada, bob = _student(tmp_path, "ada_x"), _student(tmp_path, "bob")
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada), NOW)
    service.join_study_room(tmp_path, bob, ada.options["focus"]["room"], NOW)
    assert service.delete_subscription(tmp_path, ada.token)
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT COUNT(*) FROM study_rooms").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM room_members").fetchone()[0] == 0


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def test_the_link_on_whatsapp_and_the_room_on_the_focus_page(web, tmp_path):
    ada, bob = _student(tmp_path, "ada_x"), _student(tmp_path, "bob")
    _running(tmp_path, ada)
    before = unescape(web.get(f"/p/{ada.token}/focus").text)
    assert "Open a room" in before
    opened = web.post(f"/p/{ada.token}/focus/room", follow_redirects=False)
    assert opened.headers["location"].endswith("/focus#room")
    code = service.load_subscription(tmp_path, ada.token).options["focus"]["room"]
    page = unescape(web.get(f"/p/{ada.token}/focus").text)
    assert "Send the link: who opens it is in at once" in page and f"/r/{code}" in page
    assert "https://wa.me/?text=" in page
    public = web.get(f"/r/{code}")
    shown = unescape(public.text)
    assert public.headers["x-robots-tag"] == "noindex, nofollow" and "Study Algebra 3 together" in shown
    assert "1 student is studying it now" in shown and "<b>60</b> min left" in shown and "ada_x" not in shown
    assert 'data-join-path="room"' in shown
    mine = unescape(web.get(f"/p/{bob.token}/room/{code}").text)
    assert "Join and start studying" in mine
    joined = web.post(f"/p/{bob.token}/room/{code}/join", follow_redirects=False)
    assert joined.headers["location"].endswith("/focus#room")
    beat = web.post(f"/p/{bob.token}/focus/beat").json()
    assert beat["room"] == {"people": ["ada_x", "bob"], "left": 60, "asks": "2.0.0"}
    assert web.get(f"/p/{bob.token}/room/{code}", follow_redirects=False).status_code == 303  # in it already
    web.post(f"/p/{bob.token}/focus/room/leave")
    assert social.room_people(Store(tmp_path), code) == [ada.token]
    assert web.get("/r/nosuchroomxx").status_code == 404


# -- with no plan (D418) -------------------------------------------------------------------


def _plans(where: Path) -> int:
    with Store(where).connection() as db:
        return int(db.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0])


def test_who_has_no_plan_studies_at_once_and_is_asked_for_exams_after(tmp_path):
    ada = service.set_focus_scene(_student(tmp_path, "ada_x"), scene="forest")
    service.save_subscription(tmp_path, ada)
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada), NOW)
    service.save_subscription(tmp_path, ada)
    code, later = ada.options["focus"]["room"], NOW + timedelta(minutes=20)
    assert service.study_room_public(tmp_path, code, later)["scene"] == "forest"
    new = service.start_in_room(tmp_path, code, tz="Europe/Rome", lang="it", now=later)
    focus = new.options["focus"]
    assert (focus["course"], focus["goal"], focus["room"]) == (COURSE, 40, code)  # the same end as Ada's
    place = service.focus_scene(new)
    assert place["key"] == focus["scene"] == "forest" and place["sound"] == "off"  # silent until asked
    assert new.options["tz"] == "Europe/Rome" and not new.plan and not new.subjects
    assert social.room_people(Store(tmp_path), code) == [ada.token, new.token]
    # Their exams are asked after, the course they studied among them, waiting for its day.
    assert service.came_by_room(new) == COURSE
    assert COURSE in service.first_run_exams(tmp_path, new)["suggested"]
    assert service.came_by_room(service.first_run_at(new, "plan")) == "" == service.came_by_room(ada)


def test_an_ended_or_a_full_room_makes_no_plan(tmp_path):
    ada = service.open_study_room(tmp_path, _running(tmp_path, _student(tmp_path, "ada_x"), goal=25), NOW)
    code = ada.options["focus"]["room"]
    before = _plans(tmp_path)
    for when, which in ((NOW + timedelta(minutes=26), code), (NOW, "nosuchroomxx")):
        with pytest.raises(service.InvalidInput, match="has ended"):
            service.start_in_room(tmp_path, which, tz="Europe/Paris", now=when)
    for _ in range(social.ROOM_PEOPLE - 1):
        service.start_in_room(tmp_path, code, tz="Europe/Paris", now=NOW)
    assert service.study_room_public(tmp_path, code, NOW)["full"]
    with pytest.raises(service.InvalidInput, match="full"):
        service.start_in_room(tmp_path, code, tz="Europe/Paris", now=NOW)
    assert _plans(tmp_path) == before + social.ROOM_PEOPLE - 1


class Clock:
    now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def app(tmp_path, clock):
    pytest.importorskip("fastapi")
    from cps.web import Config, create_app

    return create_app(
        Config(
            store=tmp_path,
            clock=clock,
            accounts=True,
            background=False,
            sweep_every=None,
            remind_every=None,
            start_limit=(3, 3600.0),
        )
    )


def _room(where: Path, goal: int = 60) -> str:
    ada = service.open_study_room(where, _running(where, _student(where, "ada_x"), goal=goal), NOW)
    service.save_subscription(where, ada)
    return str(ada.options["focus"]["room"])


def test_one_tap_from_the_link_and_the_plan_offered_at_the_end(app, tmp_path, clock):
    from fastapi.testclient import TestClient

    code = _room(tmp_path)
    with TestClient(app) as friend:
        door = unescape(friend.get(f"/r/{code}", headers={"sec-fetch-mode": "navigate"}).text)
        assert f'action="/r/{code}/in"' in door and "Study with them now" in door
        assert f"/account/signin?next=/r/{code}" in door  # whoever has a plan on another device
        assert _plans(tmp_path) == 1  # opening the link makes nothing
        came = friend.post(f"/r/{code}/in", data={"tz": "Europe/Rome"}, follow_redirects=False)
        assert came.status_code == 303 and came.headers["location"].endswith("/focus#room")
        token = came.headers["location"].split("/")[2]
        live = unescape(friend.get(f"/p/{token}/focus").text)
        assert COURSE in live and "@ada_x, a classmate" in live and 'data-goal="3600"' in live
        # Community's questions, passed by, leave their exams still to ask (D419).
        passed = friend.post(f"/p/{token}/start/you", data={"skip": "1"}, follow_redirects=False)
        assert passed.headers["location"] == f"/p/{token}/community"
        # The link opened again in the same browser is their own plan's now, and they are in it already.
        again = friend.get(f"/r/{code}", follow_redirects=False)
        assert again.headers["location"] == f"/p/{token}/room/{code}"
        clock.now = NOW + timedelta(minutes=30)
        friend.post(f"/p/{token}/focus/finish")
        end = unescape(friend.get(f"/p/{token}/log").text)
        assert "First session done!" in end and "Make my plan" in end
        assert f'href="/p/{token}/settings?new=1"' in end
        kept = {"course": COURSE, "minutes": "30"}
        saved = friend.post(f"/p/{token}/log", data=kept, follow_redirects=False)
        assert saved.headers["location"] == f"/p/{token}/settings?new=1&saved=room"  # no reminders of no plan
        asked = unescape(friend.get(saved.headers["location"]).text)
        assert "Your session is in your diary." in asked and f'value="{COURSE}"' in asked
        # Its exam said, the plan goes on as anyone's first one.
        exam = {"new": "1", "s0_name": COURSE, "s0_suggested": "1", "s0_exam": "2026-10-20"}
        plan = friend.post(f"/p/{token}/settings", data=exam, follow_redirects=False)
        assert plan.headers["location"] == f"/p/{token}/start/plan"
    with TestClient(app) as other:  # nobody else opens it with its address
        assert "/account/signin" in other.get(f"/p/{token}/focus", follow_redirects=False).headers["location"]
    opened = [r["well"] for r in service.brought_view(tmp_path, clock.now) if "A study room" in r["name"]]
    assert opened == [1]  # the page, counted for the owner; not once it is theirs


def test_too_many_new_plans_are_refused_and_an_ended_room_says_so(app, tmp_path, clock):
    from fastapi.testclient import TestClient

    code = _room(tmp_path)
    for _ in range(3):
        with TestClient(app) as friend:
            assert friend.post(f"/r/{code}/in", follow_redirects=False).status_code == 303
    with TestClient(app) as friend:
        assert friend.post(f"/r/{code}/in").status_code == 429
        clock.now = NOW + timedelta(hours=2)
        ended = unescape(friend.get(f"/r/{code}").text)
        assert "This study room has ended." in ended and "/in" not in ended.split("<main")[1]
        assert friend.post("/r/nosuchroomxx/in").status_code == 404


def test_who_has_a_plan_elsewhere_signs_in_and_comes_back_to_the_room(app, tmp_path):
    from fastapi.testclient import TestClient

    code = _room(tmp_path)
    bob = _student(tmp_path, "bob")
    store = Store(tmp_path)
    account = accounts.create_account(store, "bob@example.org", "violet tram winter pencil", NOW)
    accounts.give_plan(store, account.id, bob.token)
    with TestClient(app) as web:
        form = unescape(web.get(f"/account/signin?next=/r/{code}").text)
        assert f'name="next" value="/r/{code}"' in form
        said = {"email": "bob@example.org", "password": "violet tram winter pencil", "next": f"/r/{code}"}
        back = web.post("/account/signin", data=said, follow_redirects=False)
        assert back.headers["location"] == f"/p/{bob.token}/room/{code}"
        assert web.get(f"/r/{code}", follow_redirects=False).headers["location"] == back.headers["location"]
    with TestClient(app) as web:  # an address of no room is not a way back
        assert 'name="next" value=""' in web.get("/account/signin?next=/r/elsewhere").text


def test_a_session_starts_in_a_room_with_its_link_ready(web, tmp_path):
    ada = _student(tmp_path, "ada_x")
    assert service.ritual_on(ada)
    page = unescape(web.get(f"/p/{ada.token}/focus").text)
    assert 'name="room" value="1"' in page and "With someone: a link to send" in page
    web.post(f"/p/{ada.token}/focus/start", data={"course": COURSE, "goal": "45", "room": "1"})
    focus = service.load_subscription(tmp_path, ada.token).options["focus"]
    assert focus["room"] and not focus.get("ritual")  # who waits for the link does not wait for a breath
    live = unescape(web.get(f"/p/{ada.token}/focus").text)
    assert " data-calls" in live and f"/r/{focus['room']}" in live  # the sheet with the link opens by itself
    bob = _student(tmp_path, "bob")
    web.post(f"/p/{bob.token}/room/{focus['room']}/join")
    assert " data-calls" not in web.get(f"/p/{ada.token}/focus").text  # not once somebody is in
    web.post(f"/p/{bob.token}/focus/cancel")
    web.post(f"/p/{bob.token}/focus/start", data={"course": COURSE, "goal": "45"})
    alone = service.load_subscription(tmp_path, bob.token).options["focus"]
    assert alone["ritual"] and "room" not in alone
