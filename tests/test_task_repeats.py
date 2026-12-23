"""
Tasks that come back, a reminder before one is due, its steps written with it (DECISIONS.md D304).
And what was found on the way: a list's line that comes back lost the hour it reminds at (AUDIT
210), and saving the deadlines in Settings opened every finished task again (AUDIT 211).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app
from tests.test_news import _phone

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
TZ = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # Tuesday, 08:00 in Paris


@pytest.fixture(scope="module")
def plan() -> service.Subscription:
    return service.finish_first_run(
        service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    )


def _tasks(sub: service.Subscription) -> dict[str, dict]:
    return {t["name"]: t for t in sub.options["tasks"]}


def _sheet(plan, every: str = "weekly", due: str = "2026-10-05 12:00", **more) -> service.Subscription:
    task = service.TaskSpec("Problem sheet", due, 3.0, "Algebra 3", every=every, **more)
    return service.add_task(plan, task, steps=["Read it", "Exercises 1 to 4", ""], now=NOW)


def test_finished_it_comes_back_a_week_later_with_its_steps(plan):
    sub = service.tick_step(_sheet(plan, remind=1440), "Problem sheet", 0)
    done = service.set_task_done(sub, "Problem sheet", now=NOW)
    first, second = _tasks(done)["Problem sheet"], _tasks(done)["Problem sheet (12 Oct)"]
    assert first["done"] and "every" not in first
    assert (second["due"], second["every"], second["remind"]) == ("2026-10-12 12:00", "weekly", 1440)
    assert (second["hours"], second["course"], second["opens"]) == (3.0, "Algebra 3", "2026-10-05 12:00")
    assert [(s["text"], s["done"]) for s in service.task_steps(done, "Problem sheet (12 Oct)")] == [
        ("Read it", False),
        ("Exercises 1 to 4", False),
    ]
    # The next sheet is given out when this one is due: nothing is planned for it before.
    ahead = [
        s for s in service.PlanReport.from_dict(done.plan).sessions if s.title == "Problem sheet (12 Oct)"
    ]
    assert ahead and all(
        datetime.fromisoformat(s.start) >= datetime(2026, 10, 5, 12, 0, tzinfo=TZ) for s in ahead
    )
    # One ahead, never more; and finished in its turn, it is named by its own day.
    assert len(_tasks(service.refresh_subscription(done, now=NOW, reread=False))) == 2
    again = service.set_task_done(done, "Problem sheet (12 Oct)", now=NOW)
    assert "Problem sheet (19 Oct)" in _tasks(again)


def test_a_tick_by_mistake_is_taken_back_whole(plan):
    sub = _sheet(plan)
    back = service.set_task_done(
        service.set_task_done(sub, "Problem sheet", now=NOW), "Problem sheet", False, now=NOW
    )
    assert list(_tasks(back)) == ["Problem sheet"]
    assert _tasks(back)["Problem sheet"]["every"] == "weekly" and not _tasks(back)["Problem sheet"].get(
        "done"
    )
    assert len(service.task_steps(back, "Problem sheet")) == 2
    # Once the next one is begun, reopening the first leaves it alone.
    begun = service.set_task_done(sub, "Problem sheet", now=NOW)
    begun = service.tick_step(begun, "Problem sheet (12 Oct)", 0)
    both = service.set_task_done(begun, "Problem sheet", False, now=NOW)
    assert set(_tasks(both)) == {"Problem sheet", "Problem sheet (12 Oct)"}


def test_missed_it_comes_back_too_and_only_the_last_missed_stays(plan):
    sub = _sheet(plan)
    week = service.refresh_subscription(sub, now=NOW + timedelta(days=7), reread=False)
    assert set(_tasks(week)) == {"Problem sheet", "Problem sheet (12 Oct)"}
    later = service.refresh_subscription(week, now=NOW + timedelta(days=14), reread=False)
    assert set(_tasks(later)) == {"Problem sheet (12 Oct)", "Problem sheet (19 Oct)"}
    # Away for a month: one missed, one to come, not five.
    away = service.refresh_subscription(sub, now=NOW + timedelta(days=30), reread=False)
    assert set(_tasks(away)) == {"Problem sheet", "Problem sheet (2 Nov)"}
    assert _tasks(away)["Problem sheet (2 Nov)"]["opens"] == "2026-10-26 12:00"


def test_two_weeks_a_month_and_a_month_s_last_day():
    at = datetime(2026, 1, 31, 18, 0, tzinfo=TZ)
    assert service._next_due(at, "fortnight") == at + timedelta(days=14)
    assert service._next_due(at, "monthly").date() == date(2026, 2, 28)
    assert service._next_due(at.replace(month=12), "monthly").date() == date(2027, 1, 31)
    assert service._next_due(at.replace(month=11, day=30), "monthly").date() == date(2026, 12, 30)


def test_its_choices_change_from_its_card_and_wrong_ones_are_refused(plan):
    sub = _sheet(plan, every="")
    changed = service.change_task(sub, "Problem sheet", every="fortnight", remind=2880, now=NOW)
    assert (_tasks(changed)["Problem sheet"]["every"], _tasks(changed)["Problem sheet"]["remind"]) == (
        "fortnight",
        2880,
    )
    stopped = service.change_task(changed, "Problem sheet", every="", now=NOW)
    assert (
        "every" not in _tasks(stopped)["Problem sheet"] and _tasks(stopped)["Problem sheet"]["remind"] == 2880
    )
    assert list(_tasks(service.set_task_done(stopped, "Problem sheet", now=NOW))) == ["Problem sheet"]
    for wrong in ({"every": "often"}, {"remind": 7}):
        with pytest.raises(service.InvalidInput):
            service.change_task(sub, "Problem sheet", **wrong, now=NOW)
    # Without them a plan reads as it did: nothing new is written in it.
    plain = service.add_task(plan, service.TaskSpec("Essay", "2026-10-09 18:00", 2.0), now=NOW)
    assert _tasks(plain)["Essay"] == {"name": "Essay", "due": "2026-10-09 18:00", "hours": 2.0, "course": ""}


def _send(root: Path, now: datetime) -> list[dict]:
    got: list[dict] = []

    def sender(device, payload, key, **_):
        got.append(dict(payload))
        return 201

    service.send_due_reminders(root, now, send=sender)
    return [p for p in got if p["tag"].startswith("task-")]


def test_it_says_it_is_nearly_due_once(plan, tmp_path):
    due = datetime(2026, 10, 5, 12, 0, tzinfo=TZ)
    sub = service.set_reminder_lead(_sheet(plan, remind=1440), 0)
    sub = service.add_task(sub, service.TaskSpec("Form", "2026-10-05 12:00", 0.5, remind=60), now=NOW)
    service.save_subscription(tmp_path, sub)
    assert not service.reminders_on(tmp_path, sub.token)
    service.add_push_device(tmp_path, sub.token, _phone(), now=NOW)
    assert service.reminders_on(tmp_path, sub.token)
    # The day before: that morning at nine, not at the hour it is due.
    morning = datetime(2026, 10, 4, 9, 0, tzinfo=TZ)
    assert service.task_reminder_at(sub, service._task_specs(sub)[0]) == morning
    assert _send(tmp_path, morning - timedelta(minutes=1)) == []
    (told,) = _send(tmp_path, morning + timedelta(minutes=2))
    assert told["title"].startswith("Problem sheet: due ") and told["body"] == "0 of 2 steps done."
    assert told["url"] == f"/p/{sub.token}/tasks"
    assert _send(tmp_path, morning + timedelta(minutes=3)) == []  # once
    # An hour before: to the minute; and half an hour late at most.
    assert [p["title"].split(":")[0] for p in _send(tmp_path, due - timedelta(minutes=50))] == ["Form"]
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.change_task(s, "Problem sheet", remind=180, now=NOW)
    )
    assert _send(tmp_path, due - timedelta(minutes=140)) == []
    # A finished task says nothing.
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.set_task_done(s, "Problem sheet", now=NOW)
    )
    assert _send(tmp_path, due - timedelta(minutes=179)) == []


def test_the_pages_offer_them(plan, tmp_path):
    service.save_subscription(tmp_path, plan)
    token = plan.token
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        today = web.get(f"/p/{token}").text
        assert 'name="every" value="weekly"' in today and 'name="remind" value="1440"' in today
        assert 'id="qa-steps"' in today
        typed = web.post(
            f"/p/{token}/tasks/understand",
            data={"words": "Problem sheet every Monday 3 h"},
            headers={"accept": "application/json"},
        ).json()
        assert typed["every"] == "weekly" and typed["due"].startswith("2026-10-05")
        web.post(
            f"/p/{token}/tasks",
            data={
                "name": "Problem sheet",
                "due": "2026-10-05T12:00",
                "hours": "4",
                "every": "weekly",
                "remind": "1440",
                "steps": "Read it\r\n\r\nExercises",
                "back": "tasks",
            },
        )
        page = unescape(web.get(f"/p/{token}/tasks").text)
        assert 'action="/p/' + token + '/tasks/change" class="task-choices" data-async' in page
        assert "↻ Every week" in page and "reminder Sun 4 Oct 09:00" in page and "0 of 2 steps" in page
        assert "A reminder needs a phone or a computer that takes them" in page
        changed = web.post(
            f"/p/{token}/tasks/change",
            data={"name": "Problem sheet", "every": "monthly", "remind": "0", "back": "tasks"},
            follow_redirects=False,
        )
        assert changed.status_code == 303 and changed.headers["location"] == f"/p/{token}/tasks"
        fresh = service.load_subscription(tmp_path, token)
        assert (
            _tasks(fresh)["Problem sheet"]["every"] == "monthly"
            and "remind" not in _tasks(fresh)["Problem sheet"]
        )
        wrong = web.post(f"/p/{token}/tasks/change", data={"name": "Problem sheet", "every": "never"})
        assert wrong.status_code == 400


def test_saving_the_deadlines_in_settings_keeps_what_it_does_not_ask(plan, tmp_path):
    """AUDIT 211: the form has a task's name, date, hours and course; saving it opened finished
    tasks again, and would have stopped every repetition and reminder."""
    sub = service.add_task(plan, service.TaskSpec("Essay", "2026-10-09 18:00", 2.0), now=NOW)
    sub = service.set_task_done(sub, "Essay", now=NOW)
    sub = service.add_task(
        sub, service.TaskSpec("Sheet", "2026-10-05 12:00", 2.0, every="weekly", remind=60), now=NOW
    )
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    rows = {
        "t0_name": "Essay", "t0_due": "2026-10-09T18:00", "t0_hours": "2", "t0_course": "",
        "t1_name": "Sheet", "t1_due": "2026-10-06T12:00", "t1_hours": "3", "t1_course": "",
    }  # fmt: skip
    with TestClient(create_app(config)) as web:
        web.post(f"/p/{sub.token}/settings", data={"part": "deadlines", **rows})
    tasks = _tasks(service.load_subscription(tmp_path, sub.token))
    assert tasks["Essay"]["done"] is True
    assert (tasks["Sheet"]["due"], tasks["Sheet"]["hours"]) == ("2026-10-06 12:00", 3.0)
    assert (tasks["Sheet"]["every"], tasks["Sheet"]["remind"]) == ("weekly", 60)


def test_a_line_that_comes_back_keeps_its_hour(plan):
    """AUDIT 210: "call grandma every Monday at 18:00" reminded the first Monday only."""
    sub = service.add_todo(plan, "Call grandma every Monday at 18:00", now=NOW)
    line = service._mind(sub)[-1]
    assert line["at"] == "2026-10-05T18:00"
    ticked = service.tick_todo(sub, line["id"], True, now=datetime(2026, 10, 5, 17, 0, tzinfo=UTC))
    assert [x.get("at") for x in service._mind(ticked)][-1] == "2026-10-12T18:00"
