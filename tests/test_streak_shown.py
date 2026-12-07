"""
The streak shown (DECISIONS.md D220), after a gym log's flame over a row of days and its
streak on friends' posts. What must hold: the day's first timed session ends on the week,
Monday to Sunday, each day as Progress judges it, today lit as studied once it counts; the
streak is shown beside the student's name only with their yes, off until then: on their
profile, and on the sessions they share, with that session counted.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import progress, service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)  # a Monday


def _plan(where):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    service.save_profile(
        where,
        sub.token,
        {"handle": "ada", "university": "University of Bologna", "year": "2", "old_enough": "1"},
    )
    return sub


def test_the_week_has_each_day_as_progress_judges_it():
    days = (
        progress.Day(date(2026, 9, 28), "studied", 1, 1),
        progress.Day(date(2026, 9, 29), "forgiven", 1, 0),
        progress.Day(date(2026, 9, 30), "rest", 0, 0),
        progress.Day(date(2026, 10, 1), "today", 1, 0),
    )
    run = progress.Streak(current=1, best=1, today_planned=1, today_done=False, goal=3, days=days)
    week = service._streak_week(run, date(2026, 10, 1))
    assert [d["state"] for d in week] == [
        "studied",
        "forgiven",
        "rest",
        "today",
        "future",
        "future",
        "future",
    ]
    assert [d["letter"] for d in week] == ["M", "T", "W", "T", "F", "S", "S"]
    assert week[1]["words"] == "forgiven: the week's first miss"
    done = progress.Streak(current=2, best=2, today_planned=1, today_done=True, goal=3, days=days)
    assert service._streak_week(done, date(2026, 10, 1))[3]["state"] == "studied"


def test_the_day_s_first_session_ends_on_its_week_today_counted(tmp_path):
    sub = _plan(tmp_path)
    now = START + timedelta(days=2, hours=10)  # Wednesday noon
    sub = service.start_focus(sub, "Algebra 3", goal=25, now=now)
    sub = service.finish_focus(sub, now=now + timedelta(minutes=26))
    done = service.session_done_view(tmp_path, sub, now + timedelta(minutes=26))
    assert done["streak_new"] and len(done["week"]) == 7
    assert done["week"][2]["state"] == "studied"  # Wednesday, counted as the log will be saved
    assert [d["state"] for d in done["week"][3:]] == ["future"] * 4


def test_the_streak_is_shown_beside_the_name_only_with_a_yes(tmp_path):
    sub = _plan(tmp_path)
    assert not service.streak_shown(sub)
    now = START + timedelta(days=2, hours=10)
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "visibility": "everyone"}
    sub, hidden = service.log_session(tmp_path, sub, form, now=now)
    assert "streak" not in hidden.data
    sub = service.set_streak_shown(sub, True)
    service.save_subscription(tmp_path, sub)
    sub, shown = service.log_session(tmp_path, sub, form, now=now + timedelta(hours=1))
    assert shown.data["streak"] >= 1
    card = service.post_card(shown, viewer=None, now=now, zone=service.ZoneInfo("Europe/Paris"))
    assert card["streak"] == shown.data["streak"]
    assert service.set_streak_shown(sub, False).options.get("streak_shown") is None


def test_the_profile_switch_and_the_profile_page(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    now = START + timedelta(days=2, hours=10)
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "visibility": "me"}
    service.log_session(tmp_path, sub, form, now=now)
    config = Config(store=tmp_path, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        edit = unescape(web.get(f"/p/{sub.token}/profile").text)
        assert 'name="streak_shown" value="1">' in edit  # off until ticked
        assert "days in a row" not in unescape(web.get(f"/p/{sub.token}/u/ada").text)
        fields = {
            "handle": "ada",
            "university": "University of Bologna",
            "year": "2",
            "old_enough": "1",
            "league": "1",
            "streak_shown": "1",
        }
        assert web.post(f"/p/{sub.token}/profile", data=fields, follow_redirects=False).status_code == 303
        assert service.streak_shown(service.load_subscription(tmp_path, sub.token))
        assert 'name="streak_shown" value="1" checked' in unescape(web.get(f"/p/{sub.token}/profile").text)
        page = unescape(web.get(f"/p/{sub.token}/u/ada").text)
        assert "1 day in a row" in page
