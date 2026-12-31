"""
People one tap from following, and a profile's achievements (DECISIONS.md D269). The owner: "put the follow
button and the profile button next to users: you can explore their profiles with their achievements, logs,
photos and notes"; "need a back button, like an arrow".

What must hold: each person in the lists to discover has a Profile and a Follow button, and one already
followed says so; a profile has a way back, to the page it came from; a profile shows its owner's earned
badges to them and to the people they accepted as followers, and to nobody else.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _plan(root: Path, handle: str) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(root, sub)
    form = {"handle": handle, "university": "Università di Bologna", "year": "2", "old_enough": "1"}
    service.save_profile(root, sub.token, form, tz=sub.options["tz"])
    return sub


def test_follow_and_profile_buttons_a_way_back_and_badges_for_followers_only(tmp_path):
    ada, bea, cal = _plan(tmp_path, "ada"), _plan(tmp_path, "bea"), _plan(tmp_path, "cal")
    first = service.PlanReport.from_dict(bea.plan).sessions[0]
    done = datetime.fromisoformat(first.end) + timedelta(hours=1)
    service.update_subscription(
        tmp_path, bea.token, lambda s: service.report_session(s, service.session_id(first), "done", now=done)
    )
    service.follow(tmp_path, ada.token, "bea")
    service.answer_follow(tmp_path, bea.token, "ada", accept=True)
    later = NOW + timedelta(days=3)
    config = Config(
        store=tmp_path, clock=lambda: later, background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        people = unescape(web.get(f"/p/{cal.token}/people").text)
        for handle in ("ada", "bea"):
            assert f'href="/p/{cal.token}/u/{handle}">Profile</a>' in people
            assert f'action="/p/{cal.token}/u/{handle}/follow"' in people
        mine = unescape(web.get(f"/p/{ada.token}/people").text)
        assert f'action="/p/{ada.token}/u/bea/follow"' not in mine and "Following" in mine
        # A friend sees the badges; a stranger does not.
        friend = unescape(web.get(f"/p/{ada.token}/u/bea").text)
        assert "Achievements" in friend and "First step" in friend
        # By the page's name; from elsewhere in the app, that page's (static/trail.js, AUDIT 337).
        assert f'<p class="back"><a href="/p/{ada.token}/people">People</a></p>' in friend
        stranger = unescape(web.get(f"/p/{cal.token}/u/bea").text)
        assert "Achievements" not in stranger
        assert f'<p class="back"><a href="/p/{cal.token}/people">' in stranger
        # Another site's page is not a way back.
        elsewhere = web.get(f"/p/{cal.token}/u/bea", headers={"referer": "https://example.org/x"}).text
        assert "example.org" not in elsewhere
        own = unescape(web.get(f"/p/{bea.token}/u/bea").text)
        assert "First step" in own and f'<p class="back"><a href="/p/{bea.token}/you">You</a></p>' in own
