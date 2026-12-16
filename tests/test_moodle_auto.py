"""
Moodle on its own (DECISIONS.md D259). The owner: "streamlining automatic retrieval from Moodle";
"while you wait, work on automatic Moodle".

What must hold: once a day the server reads again the list of a student's courses on Moodle with
their key, and links a course enrolled in later by its name, never one the student unlinked (a link
made by hand lifts that); a course linked and never planned is read for the first time, one planned
and not looked at for a day is read again, one being read is left to its reading; all of it without
the student opening the app, each plan in its own language, and Connections says so with the last
look.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, showcase
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)  # the sample semester's second teaching week
SITE = showcase.DEMO_MOODLE
KEY = showcase.DEMO_KEY
ALGEBRA, ANALYSIS = 4021, 4023  # the demo Moodle's numbers for the two courses


def _plan(root: Path, lang: str = "en") -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in ("Algebra 3", "Analysis 3")],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    if lang != "en":
        sub = service.set_language(sub, lang, now=NOW)
    service.save_subscription(root, sub)
    return sub


class Enrolled:
    """The demo Moodle, its list of the student's courses limited to those enrolled in so far."""

    def __init__(self, *numbers: int) -> None:
        self.numbers = set(numbers)

    def __call__(self, site, token, function, params=None):
        answer = showcase.demo_moodle_call(site, token, function, params)
        if function == "core_enrol_get_users_courses":
            return [c for c in answer if c["id"] in self.numbers]
        return answer


def _key(root: Path, token: str, call, at: datetime = NOW) -> service.Subscription:
    return service.update_subscription(
        root, token, lambda s: service.connect_moodle_key(s, KEY, call=call, now=at, site_text=SITE)
    )


def test_the_server_finds_new_courses_reads_them_and_looks_again_each_day(tmp_path):
    sub = _plan(tmp_path)
    token = sub.token
    algebra = service.topic_courses(sub).index("Algebra 3")
    analysis = service.topic_courses(sub).index("Analysis 3")
    moodle = Enrolled(ALGEBRA)  # Analysis 3 not on the student's Moodle yet
    _key(tmp_path, token, moodle)
    # Algebra 3 linked by its name and never planned: read for the first time.
    [look] = service.moodle_round(tmp_path, NOW + timedelta(minutes=5), call=moodle)
    assert (look.token, look.first, look.again, look.lang) == (token, [algebra], [], "en")
    service.plan_moodle_course(tmp_path, token, algebra, call=moodle, now=NOW + timedelta(minutes=6))
    # Planned and looked at within the day: nothing to do.
    assert service.moodle_round(tmp_path, NOW + timedelta(hours=2), call=moodle) == []
    # The student is enrolled in Analysis 3 on Moodle the next day: the daily look finds it,
    # links it by name and reads it, and looks at Algebra 3 again.
    moodle.numbers.add(ANALYSIS)
    later = NOW + timedelta(days=1, hours=1)
    [look] = service.moodle_round(tmp_path, later, call=moodle)
    assert look.first == [analysis] and look.again == [algebra]
    sub = service.load_subscription(tmp_path, token)
    assert sub.options["moodle_courses"][service.course_key("Analysis 3")]["id"] == ANALYSIS
    assert sub.options["moodle_list"]["at"] == later.isoformat(timespec="seconds")
    # Unlinked by the student, a course stays unlinked at the next daily look...
    service.update_subscription(tmp_path, token, lambda s: service.unlink_moodle_course(s, analysis))
    [look] = service.moodle_round(tmp_path, later + timedelta(days=1), call=moodle)
    assert look.first == [] and look.again == [algebra]
    sub = service.load_subscription(tmp_path, token)
    assert service.course_key("Analysis 3") not in sub.options["moodle_courses"]
    # ...until the student links it again by hand.
    sub = service.link_moodle_course(sub, analysis, {"moodle_id": str(ANALYSIS)})
    assert sub.options["moodle_declined"] == []


def test_a_refused_course_is_tried_again_a_day_later_and_a_plan_without_key_is_left_alone(tmp_path):
    sub = _plan(tmp_path)
    token = sub.token
    algebra = service.topic_courses(sub).index("Algebra 3")
    other = _plan(tmp_path)  # no key: never looked at
    moodle = Enrolled(ALGEBRA)
    _key(tmp_path, token, moodle)
    # Moodle had nothing to read: the refusal is kept, and the course is tried again a day later.
    service.keep_moodle_refusal(tmp_path, token, algebra, "cps:nothing []", NOW)
    assert service.moodle_round(tmp_path, NOW + timedelta(hours=3), call=moodle) == []
    [look] = service.moodle_round(tmp_path, NOW + timedelta(days=1, minutes=1), call=moodle)
    assert look.first == [algebra] and other.token != look.token
    # A course being read now is left to its reading.
    service.queue_moodle_course(tmp_path, token, algebra, NOW + timedelta(days=1, minutes=2))
    assert service.moodle_round(tmp_path, NOW + timedelta(days=1, minutes=3), call=moodle) == []


def test_the_app_reads_without_the_student_in_their_language_and_connections_says_so(tmp_path):
    sub = _plan(tmp_path, lang="it")
    token = sub.token
    _key(tmp_path, token, showcase.demo_moodle_call)  # both courses linked, none planned
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        moodle_call=showcase.demo_moodle_call,
        fetch_file=showcase.demo_fetch_file,
    )
    with TestClient(create_app(config)) as web:
        assert web.app.state.moodle_round() == 2  # read here at once: the tests' apps read inline
        sub = service.load_subscription(tmp_path, token)
        plans = sub.options["study_plans"]
        assert {service.course_key("Algebra 3"), service.course_key("Analysis 3")} <= set(plans)
        assert web.app.state.moodle_round() == 0  # looked at today: nothing more
        page = unescape(web.get(f"/p/{token}/connections").text)
        assert "Guarda da sola i tuoi corsi su Moodle una volta al giorno" in page
        assert "Ultima volta: " in page and "10:00" in page  # 8:00 UTC is 10:00 in Paris
