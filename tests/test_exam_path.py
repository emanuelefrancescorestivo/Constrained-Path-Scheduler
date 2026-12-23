"""
The path to the exam (DECISIONS.md D297).

What must hold. A course's page shows its sessions from now to its exam and, after each, what its topics
would recall on exam day if the student stopped there: it starts at what stopping today keeps and ends at
what the whole plan gives, the same two numbers as Progress's forecast (`service.forecast`), and it never
falls along planned sessions. Four sessions are named and the rest counted. The forecasts are checked
against the student's own self-tests only once ten are answered. No call to a model.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import service

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def sub() -> service.Subscription:
    return service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)


def test_the_path_runs_from_stopping_today_to_the_plan_as_the_forecast_says(sub):
    plan = service.PlanReport.from_dict(sub.plan)
    forecast = {f["name"]: f for f in service.forecast(plan, NOW)}
    checked = 0
    for course in service.topic_courses(sub):
        path = service.exam_path(sub, course, NOW)
        if path is None:
            continue
        checked += 1
        assert path["stopped"] == forecast[course]["if_stopped"]
        assert path["planned"] == forecast[course]["with_plan"]
        afters = [st["after"] for st in path["steps"]]
        assert afters == sorted(afters) and all(path["stopped"] <= a <= path["planned"] for a in afters)
        assert len(path["steps"]) <= service.PATH_STEPS_SHOWN
        assert path["sessions"] == len(path["steps"]) + path["more"]
        assert path["line"].startswith("0.0,") and path["floor"] < path["stopped"]
    assert checked >= 3


def test_a_session_of_the_path_is_said_in_the_student_s_language(sub):
    """AUDIT 233: exam practice was called "Exam practice: Algebra 3", its id, in every language."""
    late = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
    with service.use("fr"):
        paths = [service.exam_path(sub, course, late) for course in service.topic_courses(sub)]
    steps = [step for path in paths if path for step in path["steps"]]
    practice = [step for step in steps if step["kind"] == "Entraînement à l'examen"]
    assert practice and not any(step["topic"] for step in practice)


def test_no_path_without_a_plan_or_after_the_exam(sub):
    course = service.topic_courses(sub)[0]
    assert service.exam_path(replace(sub, plan=None), course, NOW) is None
    assert service.exam_path(sub, "A course nobody takes", NOW) is None
    assert service.exam_path(sub, course, datetime(2027, 12, 1, tzinfo=UTC)) is None


def test_the_forecasts_are_checked_once_ten_self_tests_are_answered(sub):
    assert service.forecast_check(sub) is None
    reviews = [s for s in sub.plan["sessions"] if s["kind"] in ("review", "first review")]
    answered = [
        {**s, "grade": "again" if k % 4 == 0 else "good", "outcome": "recalled"}
        for k, s in enumerate(reviews[:12])
    ]
    nine = replace(sub, plan={**sub.plan, "history": answered[:9]})
    assert service.forecast_check(nine) is None
    twelve = replace(sub, plan={**sub.plan, "history": answered})
    check = service.forecast_check(twelve)
    assert check is not None and check["n"] == 12 and check["recalled"] == 75  # 9 of 12, to the nearest 5
    assert check["predicted"] == service._five(sum(s["recall"] for s in answered) / 12)


def test_the_course_page_shows_the_path(tmp_path, sub):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    service.save_subscription(tmp_path, sub)
    index = next(i for i, c in enumerate(service.topic_courses(sub)) if service.exam_path(sub, c, NOW))
    path = service.exam_path(sub, service.topic_courses(sub)[index], NOW)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/courses/{index}").text)
    assert 'id="path"' in page and "Your path to the exam" in page
    assert (
        f"recalling about {path['planned']} % of this course. Stopping today, about {path['stopped']} %."
        in page
    )
    assert page.count('class="path-after"') == len(path["steps"]) and 'class="path-line"' in page
