"""
Today's feed, as on Strava (DECISIONS.md D278). The owner's pitch: "the community section in Today should
become a feed of what people did, like Strava". What must hold: a session ends and nothing is shown to
anyone until the student says once whom (followers or only them); it is in their own diary meanwhile
(D318); with followers, the session just ended and each one after is an activity in their followers' feed,
without effort or progress until the diary says them; saving the diary completes the same activity, its
reactions kept; Today shows who studies now, the activities with their reactions, and, while the people
followed have shown little, people of the student's university to follow; a post shown to followers reaches
no one else. D282 (the owner: "badges in the feed"): under the same choice, a badge earned is an activity
once, drawn in each reader's language, and the day's flashcards are one, made after ten answers or when none
is left and renewed after, never made again once the student deleted it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import cards, service, social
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
        (kept,) = _sessions(tmp_path, sam.token)
        assert kept.visibility == "me"  # not asked yet: nothing shown to anyone
        log = unescape(web.get(f"/p/{sam.token}/log").text)
        assert "Show your sessions, badges and flashcards to your followers, as on Strava?" in log
        web.post(f"/p/{sam.token}/share-sessions", data={"share": "followers"})
        (auto,) = _sessions(tmp_path, sam.token)
        assert auto.id == kept.id and auto.visibility == "followers"
        assert auto.data["auto"] and auto.data["minutes"] == 30  # AUDIT 244: past the end, no pause by itself
        assert auto.data["effort"] == 0 and auto.data["progress"] == 0  # not guessed
        assert "Show your sessions, badges and flashcards" not in unescape(
            web.get(f"/p/{sam.token}/log").text
        )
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
        (kept,) = _sessions(tmp_path, sam.token)
        assert kept.visibility == "me"  # in the diary alone (D318)
        assert not social.may_see(Store(tmp_path), _plan(tmp_path, "lea_m").token, kept)
        assert web.post(f"/p/{sam.token}/share-sessions", data={"share": "everyone"}).status_code == 400
    assert service.auto_share(service.load_subscription(tmp_path, sam.token)) == "me"


def _sharing(root: Path, sub: service.Subscription) -> service.Subscription:
    shared = service.set_auto_share(sub, "followers")
    service.save_subscription(root, shared)
    return shared


def test_a_badge_earned_is_an_activity_once_in_each_readers_language(tmp_path):
    sam = _sharing(tmp_path, _plan(tmp_path, "sam_c"))
    lea = _plan(tmp_path, "lea_m")
    service.follow(tmp_path, lea.token, "sam_c")
    social.answer_request(Store(tmp_path), sam.token, lea.token, True)
    clock = [NOW]
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    first = service.PlanReport.from_dict(sam.plan).sessions[0]
    with TestClient(create_app(config)) as web:
        # The plan's first session done: the "First step" badge (a session timed off the plan is not one).
        clock[0] = datetime.fromisoformat(first.end).astimezone(UTC) + timedelta(minutes=5)
        done = web.post(
            f"/p/{sam.token}/sessions/{service.session_id(first)}/report", json={"outcome": "done"}
        )
        assert done.status_code == 200
        # Today announces it, and the badge goes to the feed with it.
        web.get(f"/p/{sam.token}")
        web.get(f"/p/{sam.token}")  # announced once, posted once
        badges = social.posts_of(Store(tmp_path), sam.token, "badge")
        assert [b.data["key"] for b in badges] == ["rare-first"]
        assert badges[0].visibility == "followers" and badges[0].data["auto"]
        today = unescape(web.get(f"/p/{lea.token}").text)
        post = today.split(f'id="post-{badges[0].id}"')[1][:4000]
        assert "First step" in post and "Your first session done." in post and 'class="post-badge"' in post
        # A reader in Italian reads it in Italian: its words come from its key, not from the poster.
        loaded = service.load_subscription(tmp_path, lea.token)
        assert loaded is not None
        service.save_subscription(tmp_path, service.set_language(loaded, "it", now=NOW))
        italian = unescape(web.get(f"/p/{lea.token}").text)
        assert "Primo passo" in italian.split(f'id="post-{badges[0].id}"')[1][:4000]
    # Asked again with the same badge: nothing more; a key the app does not have: nothing.
    assert service.share_badges(tmp_path, sam, ["rare-first", "nothing-9"], NOW) == []
    with pytest.raises(social.SocialError):
        social.create_post(
            Store(tmp_path), sam.token, "badge", day="2026-09-29", visibility="me", data={"key": "<b>"}
        )


def test_the_days_flashcards_go_to_the_feed_after_ten_and_not_again_once_deleted(tmp_path):
    sam = _sharing(tmp_path, _plan(tmp_path, "sam_c"))
    kept = _plan(tmp_path, "kim_p")  # shares nothing: its cards stay its own
    pairs = [(f"Question {i}?", f"Answer {i}.") for i in range(14)]
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:

        def answer(sub: service.Subscription, n: int) -> None:
            for card in cards.queue(Store(tmp_path), sub.token, NOW, service._zone("Europe/Paris"))[:n]:
                web.post(f"/p/{sub.token}/cards/{card.id}/answer", data={"course": "", "grade": "good"})

        for sub in (sam, kept):
            cards.add(Store(tmp_path), sub.token, "Algebra 3", pairs, NOW)
        answer(sam, 9)
        assert social.posts_of(Store(tmp_path), sam.token, "cards") == []  # nine: not yet
        answer(sam, 1)
        (post,) = social.posts_of(Store(tmp_path), sam.token, "cards")
        assert post.data["answered"] == 10 and post.visibility == "followers"
        answer(sam, 1)
        (renewed,) = social.posts_of(Store(tmp_path), sam.token, "cards")
        assert renewed.id == post.id and renewed.data["answered"] == 11
        web.post(f"/p/{sam.token}/posts/{post.id}/delete")
        answer(sam, 2)
        assert social.posts_of(Store(tmp_path), sam.token, "cards") == []  # deleted: left so
        answer(kept, 12)
        assert social.posts_of(Store(tmp_path), kept.token, "cards") == []
