"""
Busy now, in one tap (DECISIONS.md D275). The owner, of an interview the day it was planned: "I want
to remove the sessions from that time"; their yes to "I'm busy" on Today. What must hold: a tap
blocks the time from now (an hour, two, the rest of the day, or until a time), a one-off block as one
drawn on the calendar, and no session is planned in it; a time already gone is refused.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 12, 2, tzinfo=UTC)  # 14:02 in Paris, the semester's first Tuesday


def _plan(root: Path) -> service.Subscription:
    sub = service.finish_first_run(
        service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    )
    service.save_subscription(root, sub)
    return sub


def _today_sessions(sub: service.Subscription) -> list[service.SessionView]:
    plan = service.PlanReport.from_dict(sub.plan)
    return [s for s in plan.sessions if s.start.startswith("2026-09-29")]


def test_busy_now_blocks_from_now_and_the_plan_moves_around_it(tmp_path):
    sub = _plan(tmp_path)
    rest = service.busy_now(sub, "day", now=NOW)
    row = rest.busy_rows[-1]
    assert row == {
        "label": "Busy",
        "start": "14:00",
        "end": "24:00",
        "weekday": None,
        "date": "2026-09-29",
        "kind": "other",
    }
    assert not [s for s in _today_sessions(rest) if s.end > "2026-09-29T14:00"]
    hour = service.busy_now(sub, "60", now=NOW).busy_rows[-1]
    assert (hour["start"], hour["end"]) == ("14:00", "15:00")
    until = service.busy_now(sub, "until", "18:30", now=NOW).busy_rows[-1]
    assert (until["start"], until["end"]) == ("14:00", "18:30")
    with pytest.raises(service.InvalidInput, match="already passed"):
        service.busy_now(sub, "until", "09:00", now=NOW)
    with pytest.raises(service.InvalidInput):
        service.busy_now(sub, "forever", now=NOW)
    late = service.busy_now(sub, "120", now=NOW + timedelta(hours=9))  # 23:02: to midnight
    assert (late.busy_rows[-1]["start"], late.busy_rows[-1]["end"]) == ("23:00", "24:00")


def test_today_offers_it_in_one_tap(tmp_path):
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert f'action="/p/{sub.token}/busy"' in today and 'name="for" value="120"' in today
        tapped = web.post(f"/p/{sub.token}/busy", data={"for": "120"}, follow_redirects=False)
        assert tapped.status_code == 303 and tapped.headers["location"] == f"/p/{sub.token}"
        assert web.post(f"/p/{sub.token}/busy", data={"for": "until", "until": "08:00"}).status_code == 400
    kept = service.load_subscription(tmp_path, sub.token).busy_rows
    assert [(r["start"], r["end"], r["date"]) for r in kept] == [("14:00", "16:00", "2026-09-29")]
