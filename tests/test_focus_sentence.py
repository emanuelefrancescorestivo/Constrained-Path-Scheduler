"""
D169: Focus as one sentence (the owner's B, 2026-11-20: "i like B"). What must hold: the
page starts a session with one form, a sentence whose course and length are words to tap
(the plan's session first, the other courses, "Other…" with a field), the places and their
sound (D320), one button; today's minutes out of the plan's, and the streak; the tip as one row
with its research in place. Choosing another course starts a session of its own, not the plan's.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 20, 7, 0, tzinfo=UTC)


@pytest.fixture
def plan(tmp_path):
    sub = service.new_subscription(
        subjects=[
            service.SubjectSpec("Algebra 3", date(2027, 1, 26), familiarity=3),
            service.SubjectSpec("Analysis 3", date(2027, 1, 28), familiarity=2),
        ],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(tmp_path, sub)
    return sub


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def test_the_days_line_is_the_plans_own_goal(web, plan, tmp_path):
    """D320: "45 min of 1 h 30 today" is what the plan holds for the day, never a number of ours."""
    day = service.focus_day(tmp_path, plan, NOW)
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    line = page[page.index('class="start-day"') : page.index("</p>", page.index('class="start-day"'))]
    if day["planned"]:
        assert f"0 min of {day['planned_words']}" in line and "today" in line
    else:
        assert "first session of the day" in line


def test_the_page_is_one_sentence_a_place_and_one_button(web, plan):
    view = service.focus_view(plan, NOW)
    suggested = view["suggested"]
    assert suggested and view["verb"].endswith("{course} for {length}.")
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    assert page.count('action="/p/' + plan.token + '/focus/start"') == 1  # one form starts a session
    assert page.count('<details class="pick" name="focus">') == 2  # the course and the length
    assert f'name="course_pick" value="plan" checked><span>{suggested["course"]}</span>' in page
    assert 'name="course_pick" value="__other__"' in page and 'name="course_other"' in page
    assert f'name="goal" value="{suggested["goal"]}" checked' in page and "Let's go" in page
    form = page[page.index('class="card focus-start"') : page.index("</form>")]
    # One button to start, and since D418 a small one to start with somebody. Enter in a field presses a
    # form's first button: an unseen one, so that nobody opens a room by typing a course.
    assert form.count('type="submit"') == 0 and form.count("<button") - form.count('class="chip"') == 3
    first, second, last = re.findall(r"<button([^>]*)>", form)
    assert 'aria-hidden="true"' in first and "name=" not in first
    assert 'name="room" value="1"' in second and "focus-go" in last
    assert form.count('name="scene"') == 7 and form.count('name="sound"') == 8  # D320, D347
    assert page.count("data-why=") == 1 and '<details class="card why-row section"' in page


def test_another_course_is_a_session_of_its_own(web, plan, tmp_path):
    base = f"/p/{plan.token}"
    sid = service.focus_view(plan, NOW)["suggested"]["id"]
    web.post(f"{base}/focus/start", data={"sid": sid, "course_pick": "plan", "goal": "45"})
    running = service.load_subscription(tmp_path, plan.token).options["focus"]
    assert running["sid"] == sid
    web.post(f"{base}/focus/cancel")
    web.post(f"{base}/focus/start", data={"sid": sid, "course_pick": "Analysis 3", "goal": "45"})
    running = service.load_subscription(tmp_path, plan.token).options["focus"]
    assert running["sid"] == "" and running["course"] == "Analysis 3"
    web.post(f"{base}/focus/cancel")
    web.post(
        f"{base}/focus/start",
        data={"sid": sid, "course_pick": "__other__", "course_other": "Reading", "goal": "0"},
    )
    running = service.load_subscription(tmp_path, plan.token).options["focus"]
    assert running["sid"] == "" and running["course"] == "Reading" and running["goal"] == 0
