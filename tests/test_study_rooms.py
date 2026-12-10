"""
Study rooms (DECISIONS.md D241): a running focus session opened as a room has a link to
send; a classmate who opens it joins with their own plan, their own session in the room;
everyone sees who is in and the minutes left, the same end for all; leaving, finishing or
cancelling takes one out. Anyone with the link sees how many are in, never who.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service, social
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
    # Bob has no session running: one starts on the room's course, its end the room's.
    later = NOW + timedelta(minutes=10)
    bob = service.join_study_room(tmp_path, bob, code, later)
    focus = bob.options["focus"]
    assert focus["course"] == COURSE and focus["goal"] == 0 and focus["room"] == code
    view = service.study_room_view(tmp_path, bob, later)
    assert [p["handle"] for p in view["people"]] == ["ada_x", "bob"]
    assert view["left"] == 50 and view["ends"] == "09:00" and view["open"] and not view["host"]
    # Anyone with the link: the course, how many and the minutes left; never who.
    public = service.study_room_public(tmp_path, code, later)
    assert public == {"code": code, "course": COURSE, "people": 2, "left": 50, "open": True}


def test_a_running_session_goes_in_and_ending_it_leaves_the_room(tmp_path):
    ada, cy = _student(tmp_path, "ada_x"), _student(tmp_path, "cyd")
    ada = service.open_study_room(tmp_path, _running(tmp_path, ada, goal=0), NOW)
    code = ada.options["focus"]["room"]
    room = social.get_room(Store(tmp_path), code)
    assert room.until == (NOW + social.ROOM_MOST).isoformat(timespec="seconds")  # no length chosen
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
    assert "Studying together" in page and f"/r/{code}" in page and "https://wa.me/?text=" in page
    public = web.get(f"/r/{code}")
    shown = unescape(public.text)
    assert public.headers["x-robots-tag"] == "noindex, nofollow" and "Study Algebra 3 together" in shown
    assert "1 student is studying it now; 60 min left." in shown and "ada_x" not in shown
    assert 'data-join-path="room"' in shown
    mine = unescape(web.get(f"/p/{bob.token}/room/{code}").text)
    assert "Join and start studying" in mine
    joined = web.post(f"/p/{bob.token}/room/{code}/join", follow_redirects=False)
    assert joined.headers["location"].endswith("/focus#room")
    beat = web.post(f"/p/{bob.token}/focus/beat").json()
    assert beat["room"] == {"people": ["ada_x", "bob"], "left": 60}
    assert web.get(f"/p/{bob.token}/room/{code}", follow_redirects=False).status_code == 303  # in it already
    web.post(f"/p/{bob.token}/focus/room/leave")
    assert social.room_people(Store(tmp_path), code) == [ada.token]
    assert web.get("/r/nosuchroomxx").status_code == 404
