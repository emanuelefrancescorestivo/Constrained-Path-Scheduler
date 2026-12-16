"""
An achievement announced (DECISIONS.md D267). The owner: "I would love to have animations for achievements
when a student gets them, like Duolingo, with sound effects, animation sparks and motion and haptic
feedback: a rotating emblem with the achievement, then boom, it lands on the screen and says well done".

What must hold: a badge earned since the last look is announced once, on Today, with its name and tier
and a tap to reveal it; the next visit announces nothing; on a plan's first look, badges earned more than
two days ago are taken as known and not announced; several at once are one moment, the others counted.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _plan(root: Path) -> service.Subscription:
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
    return sub


def _first_session(root: Path, sub: service.Subscription) -> service.Subscription:
    first = service.PlanReport.from_dict(sub.plan).sessions[0]
    done = datetime.fromisoformat(first.end) + timedelta(hours=1)
    return service.update_subscription(
        root, sub.token, lambda s: service.report_session(s, service.session_id(first), "done", now=done)
    )


def test_a_first_session_is_announced_once_and_old_badges_are_not(tmp_path):
    sub = _plan(tmp_path)
    # Nothing earned yet: nothing to announce, and the plan's first look is kept.
    cheer, changed = service.achievement_cheer(tmp_path, sub, NOW)
    assert cheer is None and changed is not None and changed.options["cheered"] == []
    sub = _first_session(tmp_path, replace(sub, options=changed.options))
    service.save_subscription(tmp_path, sub)
    later = NOW + timedelta(days=3)
    cheer, changed = service.achievement_cheer(tmp_path, sub, later)
    assert (
        cheer is not None and cheer["name"] == "First step" and cheer["rare"] and cheer["metal"] == "aurora"
    )
    assert "rare-first" in changed.options["cheered"]
    again, unchanged = service.achievement_cheer(tmp_path, changed, later)
    assert again is None and unchanged is None
    # A plan looked at for the first time long after: what is old is known, not announced.
    fresh = replace(sub, options={k: v for k, v in sub.options.items() if k != "cheered"})
    old, kept = service.achievement_cheer(tmp_path, fresh, later + timedelta(days=30))
    assert old is None and "rare-first" in kept.options["cheered"]


def test_today_shows_the_moment_once(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    service.update_subscription(
        tmp_path, sub.token, lambda s: replace(s, options={**s.options, "cheered": []})
    )
    sub = _first_session(tmp_path, service.load_subscription(tmp_path, sub.token))
    later = NOW + timedelta(days=3)
    config = Config(
        store=tmp_path, clock=lambda: later, background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert today.count("data-cheer ") == 1 and "Tap to reveal" in today and "First step" in today
        assert "Achievement unlocked!" in today and "Well done!" in today and "cheer.js" in today
        assert "data-cheer " not in web.get(f"/p/{sub.token}").text  # once
