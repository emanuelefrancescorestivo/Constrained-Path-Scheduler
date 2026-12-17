"""
Today's feed, as on Strava (DECISIONS.md D278). The owner's pitch: "the community section in Today should
become a feed of what people did, like Strava". What must hold: a session ends and nothing is shown to
anyone until the student says once whom (followers or only them); with followers, the session just ended
and each one after is an activity in their followers' feed, without effort or progress until the diary
says them; saving the diary completes the same activity, its reactions kept; Today shows who studies now,
the activities with their reactions, and, while the people followed have shown little, people of the
student's university to follow; a post shown to followers reaches no one else.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, social
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris


def _plan(root: Path, handle: str) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(root, sub)
    service.save_profile(
        root, sub.token, {"handle": handle, "university": "University of Bologna", "old_enough": "1"}
    )
    return sub


def _sessions(root: Path, token: str) -> list[social.Post]:
    return social.posts_of(Store(root), token, "session")


def test_a_finished_session_is_an_activity_once_the_student_said_so(tmp_path):
    sam = _plan(tmp_path, "sam_c")
    lea = _plan(tmp_path, "lea_m")
    stranger = _plan(tmp_path, "max_r")
    service.follow(tmp_path, lea.token, "sam_c")
    social.answer_request(Store(tmp_path), sam.token, lea.token, True)
    clock = [NOW]
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        web.post(
            f"/p/{sam.token}/focus/start", data={"course": "Algebra 3", "goal": "25", "aim": "chapter 4"}
        )
        clock[0] = NOW + timedelta(minutes=30)
        web.post(f"/p/{sam.token}/focus/finish")
        assert _sessions(tmp_path, sam.token) == []  # not asked yet: nothing shown to anyone
        log = unescape(web.get(f"/p/{sam.token}/log").text)
        assert "Show each session to your followers, as on Strava?" in log
        web.post(f"/p/{sam.token}/share-sessions", data={"share": "followers"})
        (auto,) = _sessions(tmp_path, sam.token)
        assert auto.visibility == "followers" and auto.data["auto"] and auto.data["minutes"] == 25
        assert auto.data["effort"] == 0 and auto.data["progress"] == 0  # not guessed
        assert "Show each session to your followers" not in unescape(web.get(f"/p/{sam.token}/log").text)
        # A follower sees it on Today and reacts; someone not following does not see it.
        today = unescape(web.get(f"/p/{lea.token}").text)
        assert (
            f'id="post-{auto.id}"' in today
            and "@sam_c" in today
            and "Effort" not in today.split(f'id="post-{auto.id}"')[1][:3000]
        )
        web.post(f"/p/{lea.token}/post/{auto.id}/react", data={"kind": "fire", "next": f"/p/{lea.token}"})
        other = unescape(web.get(f"/p/{stranger.token}").text)
        assert f'id="post-{auto.id}"' not in other and "People to follow" in other and "@sam_c" in other
        # The diary completes the same activity: one post, its reaction kept.
        form = {
            "course": "Algebra 3",
            "minutes": "25",
            "effort": "7",
            "progress": "4",
            "visibility": "followers",
            "finished": "yes",
        }
        web.post(f"/p/{sam.token}/log", data=form)
        (full,) = _sessions(tmp_path, sam.token)
        assert full.id != auto.id and full.data["effort"] == 7 and not full.data.get("auto")
        assert social.reactions_of(Store(tmp_path), [full.id], lea.token)[full.id]
        # Each session after goes on its own, without asking again.
        clock[0] = NOW + timedelta(hours=2)
        web.post(f"/p/{sam.token}/focus/start", data={"course": "Algebra 3", "goal": "25"})
        clock[0] = NOW + timedelta(hours=2, minutes=26)
        web.post(f"/p/{sam.token}/focus/finish")
        web.post(f"/p/{sam.token}/focus/finish")  # asked twice: still one activity
        assert len(_sessions(tmp_path, sam.token)) == 2


def test_only_me_keeps_a_finished_session_off_every_feed(tmp_path):
    sam = _plan(tmp_path, "sam_c")
    clock = [NOW]
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        web.post(f"/p/{sam.token}/focus/start", data={"course": "Algebra 3", "goal": "25"})
        clock[0] = NOW + timedelta(minutes=30)
        web.post(f"/p/{sam.token}/focus/finish")
        web.post(f"/p/{sam.token}/share-sessions", data={"share": "me"})
        assert _sessions(tmp_path, sam.token) == []
        assert web.post(f"/p/{sam.token}/share-sessions", data={"share": "everyone"}).status_code == 400
    assert service.auto_share(service.load_subscription(tmp_path, sam.token)) == "me"
