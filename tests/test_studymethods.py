"""
Study methods (DECISIONS.md D225): a session's shape to try, after a gym's workout plans. What
must hold: every method has steps, minutes, its evidence's strength, its limits and its sources;
every source is an entry of docs/REFERENCES.md marked checked, and every number in a method's
words is one its sources state, as for the tips (D62); a method no study tests says so; Focus
started with a method takes its name as the aim and its steps, each with what to do; the diary
keeps the method of a timed session; the one that works best for the student is said only once
enough of its sessions came with self-tests answered; the pages work without their scripts.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest
from test_tips import _numbers, entries

from cps import service, social, studymethods, tips
from cps.i18n import use
from cps.locales.it import MESSAGES as ITALIAN

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


def _plan():
    return service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )


def test_every_method_has_steps_evidence_limits_and_sources():
    keys = [m.key for m in studymethods.METHODS]
    assert len(keys) == len(set(keys)) >= 5
    for m in studymethods.METHODS:
        assert re.fullmatch(r"[a-z]+(-[a-z]+)*", m.key), m.key  # a page's address
        assert 2 <= len(m.steps) <= service.FOCUS_STEPS_MOST, m.key
        assert all(s.minutes > 0 and s.what.endswith(".") for s in m.steps), m.key
        assert m.strength in studymethods.STRENGTHS, m.key
        assert m.why.strip() and m.limits.strip(), m.key
        assert m.sources and all(k in tips.SOURCES for k in m.sources), m.key
    assert {m.strength for m in studymethods.METHODS} == set(studymethods.STRENGTHS)


def test_every_source_is_checked_and_every_number_is_one_its_sources_state():
    found = entries()
    for m in studymethods.METHODS:
        read = " ".join(
            f"{found[s]['year']} {found[s]['title']} "
            + re.sub(r"\d{4}-\d{2}-\d{2}", " ", found[s]["checked against"])
            for s in m.sources
        )
        for s in m.sources:
            assert found[s]["status"] == "checked", (m.key, s)
        stated = _numbers(read)
        for n in _numbers(f"{m.why} {m.limits}"):
            assert any(abs(x - n) <= 0.05 * n for x in stated), (m.key, n)


def test_a_method_no_study_tests_says_so():
    for m in studymethods.METHODS:
        if m.strength == "anecdotal":
            assert "No study tests" in m.limits, m.key


def test_focus_with_a_method_takes_its_name_its_steps_and_what_to_do():
    sub = service.start_focus(_plan(), "Algebra 3", goal=45, method="try-first", now=START)
    focus = sub.options["focus"]
    assert focus["method"] == "try-first" and focus["aim"] == "Try, find the gaps, try again"
    assert [s["text"] for s in focus["steps"]] == [
        "Try · 15 min",
        "Find the gaps · 15 min",
        "Try again · 15 min",
    ]
    assert focus["steps"][0]["what"].startswith("Do the exercises before") and not focus["steps"][0]["done"]
    own = service.start_focus(_plan(), "Algebra 3", aim="Chapter 4", method="explain", now=START)
    assert own.options["focus"]["aim"] == "Chapter 4"  # the student's own aim is kept
    with use("it"):
        italian = service.start_focus(_plan(), "Algebra 3", method="explain", now=START)
    assert italian.options["focus"]["aim"] == ITALIAN["Explain it simply"]
    plain = service.start_focus(_plan(), "Algebra 3", method="nothing", now=START)
    assert plain.options["focus"]["method"] == "" and plain.options["focus"]["steps"] == []


def test_the_diary_keeps_the_method_of_a_timed_session(tmp_path):
    sub = _plan()
    service.save_subscription(tmp_path, sub)
    sub = service.start_focus(sub, "Algebra 3", goal=25, method="interleave", now=START)
    sub = service.finish_focus(sub, now=START + timedelta(minutes=26))
    _sub, post = service.log_session(
        tmp_path, sub, {"effort": "5", "progress": "3", "visibility": "me"}, now=START + timedelta(minutes=27)
    )
    assert post.data["method"] == "interleave"
    _sub, typed = service.log_session(
        tmp_path, _sub, {"course": "Algebra 3", "minutes": "30", "effort": "5", "progress": "3"}, now=START
    )
    assert "method" not in typed.data  # a session typed in the diary followed no method


def _session(store, sub, method, day, answered=0, recalled=0):
    """A session of the diary with `method` and its day's self-tests, as D218 keeps them."""
    data = {"course": "Algebra 3", "minutes": "45", "effort": "5", "progress": "3", "method": method}
    if answered:
        data["learned"] = {"answered": answered, "recalled": recalled}
    social.create_post(service._store(store), sub.token, "session", day=day, visibility="me", data=data)


def test_the_one_that_works_best_is_said_after_enough_sessions_with_self_tests(tmp_path):
    sub = _plan()
    service.save_subscription(tmp_path, sub)
    days = (f"2026-10-{d:02d}" for d in range(1, 30))
    for _ in range(service.METHOD_LEAST - 1):
        _session(tmp_path, sub, "recall-first", next(days), answered=2, recalled=2)
    view = service.methods_view(tmp_path, sub)
    assert view["best"] is None  # two are not enough
    used = {m["key"]: m["used"] for m in view["methods"]}
    assert used["recall-first"] == 2 and used["explain"] == 0
    _session(tmp_path, sub, "recall-first", next(days), answered=2, recalled=1)
    for _ in range(service.METHOD_LEAST):
        _session(tmp_path, sub, "interleave", next(days), answered=2, recalled=1)
    _session(tmp_path, sub, "explain", next(days))  # no self-test: used, never best
    _session(tmp_path, sub, "made-up", next(days), answered=5, recalled=5)  # not a method
    view = service.methods_view(tmp_path, sub)
    assert view["best"]["key"] == "recall-first" and view["best"]["percent"] == 83  # 5 of 6
    assert view["best"]["tested"] == 3
    assert {m["key"]: m["used"] for m in view["methods"]}["explain"] == 1
    assert service.method_view(tmp_path, sub, "explain")["used"] == 1
    assert service.method_view(tmp_path, sub, "nothing") is None


@pytest.mark.parametrize("lang", ["en", "fr", "it", "es"])
def test_the_pages_without_their_scripts(tmp_path, lang):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = service.finish_first_run(service.set_language(_plan(), lang, now=START))
    service.save_subscription(tmp_path, sub)
    at = START + timedelta(hours=2)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    client = TestClient(create_app(config))
    with use(lang):
        name = service.translate("Recall, fill the gaps, practise")
        sure = service.translate("Strong evidence")
    library = client.get(f"/p/{sub.token}/methods").text
    assert library.count('class="card method-card"') == len(studymethods.METHODS)
    # D403: each method is a ring, on its card and its page, with an arc and a dot for each step.
    assert library.count('class="ring-arc ') == sum(len(m.steps) for m in studymethods.METHODS)
    assert library.count('<i class="tone-') == library.count('class="ring-arc ')
    assert library.count('class="method-ring"') == len(studymethods.METHODS)
    for m in studymethods.METHODS:
        assert 'class="method-ring is-lg"' in client.get(f"/p/{sub.token}/methods/{m.key}").text, m.key
    assert name in unescape(library) and sure in unescape(library)
    page = client.get(f"/p/{sub.token}/methods/recall-first").text
    assert f'href="/p/{sub.token}/focus?method=recall-first"' in page
    assert "https://doi.org/" in page
    assert client.get(f"/p/{sub.token}/methods/nothing").status_code == 404
    focus = client.get(f"/p/{sub.token}/focus?method=recall-first").text
    assert '<input type="hidden" name="method" value="recall-first">' in focus
    assert f'href="/p/{sub.token}/methods"' in client.get(f"/p/{sub.token}/you").text
    data = {"method": "recall-first", "goal": "45", "course_pick": "Algebra 3"}
    client.post(f"/p/{sub.token}/focus/start", data=data)
    running = client.get(f"/p/{sub.token}/focus").text
    assert running.count('class="aim-what"') == 1  # what to do, under the current step only
