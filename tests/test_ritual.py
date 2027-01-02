"""
What comes before the timer (DECISIONS.md D377). What must hold: a session opens on one screen, an
aim, a way to work, a minute of breathing, and its clock starts after it, from zero; every part can
be skipped, and it stops asking when the student says so or starts at once three times in a row; it
never holds back a first run, a room studied in together, or a session that went on without it; at
the end the aim is answered in one tap, kept in the diary; and those answers become an insight,
which compares two ways of working only when each has enough sessions and the difference is clear.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import insights, service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)


def _plan(where, *, finished=True):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub) if finished else service.begin_first_run(sub)
    service.save_subscription(where, sub)
    return sub


def _started(sub, now=NOW):
    return service.start_focus(sub, "Algebra 3", goal=45, ritual=service.ritual_on(sub), now=now)


def test_the_clock_starts_after_the_aim_and_the_breath(tmp_path):
    sub = _started(_plan(tmp_path))
    before = service.focus_view(sub, NOW + timedelta(seconds=90))
    assert before["ritual"]["ideas"] and before["ritual"]["hows"][0]["key"] == "recall"
    begun = NOW + timedelta(seconds=90)
    sub = service.begin_focus(sub, aim="  exercises   3 to 5 ", how="problems", breathed=True, now=begun)
    view = service.focus_view(sub, begun + timedelta(minutes=10))
    assert view["ritual"] is None and view["elapsed"] == 600
    assert view["aim"] == "exercises 3 to 5" and view["how_words"] == "Doing exercises"
    # A second tap changes nothing.
    again = service.begin_focus(sub, aim="other", now=begun + timedelta(minutes=1))
    assert service.focus_view(again, begun + timedelta(minutes=10))["aim"] == "exercises 3 to 5"
    done = service.finish_focus(sub, now=begun + timedelta(minutes=45))
    assert done.options["focus_draft"]["minutes"] == 45 and done.options["focus_draft"]["how"] == "problems"


def test_a_page_left_open_loses_no_time_and_a_made_up_way_is_none(tmp_path):
    sub = _started(_plan(tmp_path))
    late = NOW + timedelta(minutes=30)
    sub = service.begin_focus(sub, how="nonsense", now=late)
    view = service.focus_view(sub, late)
    assert view["elapsed"] == 1800 and view["how_words"] == ""
    # Finished without a tap on it: a session like any other.
    never = service.finish_focus(_started(_plan(tmp_path)), now=late)
    assert never.options["focus_draft"]["minutes"] == 30
    with pytest.raises(service.InvalidInput):
        service.begin_focus(never, now=late)


def test_it_stops_asking_when_told_or_when_it_is_never_used(tmp_path):
    plan = _plan(tmp_path)
    assert service.ritual_on(plan)
    assert not service.ritual_on(service.begin_focus(_started(plan), never=True, now=NOW))
    sub = plan
    for k in range(service.RITUAL_SKIPS):
        assert service.ritual_on(sub), k
        sub = service.finish_focus(service.begin_focus(_started(sub), now=NOW), now=NOW)
    assert not service.ritual_on(sub)
    assert service.ritual_on(service.set_ritual(sub, True))
    # One used in between, if only for the breath, and the count starts again.
    sub = plan
    for used in (False, False, True, False, False):
        sub = service.finish_focus(service.begin_focus(_started(sub), breathed=used, now=NOW), now=NOW)
    assert service.ritual_on(sub)
    assert not service.ritual_on(_plan(tmp_path, finished=False))  # a first run goes straight to its session


def test_the_aims_become_an_insight(tmp_path):
    def aims(*given):
        return [insights.Aim(date(2026, 9, 29), answer, how) for answer, how in given]

    assert insights.aims_met(aims(("yes", ""), ("no", "")))["need"] == 4
    few = insights.aims_met(aims(("yes", "recall"), ("no", "read"), ("partly", ""), ("yes", "recall")))
    assert few["unlocked"] and (few["met"], few["of"]) == (2, 4) and few["ways"] == {} and few["best"] is None
    clear = insights.aims_met(
        aims(*[("yes", "problems")] * 3, ("no", "read"), ("no", "read"), ("yes", "read"))
    )
    assert clear["best"] == "problems" and clear["ways"]["read"] == {"n": 3, "percent": 33}
    close = insights.aims_met(aims(*[("yes", "problems")] * 3, *[("yes", "read")] * 3))
    assert close["best"] is None and len(close["ways"]) == 2


def test_the_pages_ask_before_and_after_and_the_diary_keeps_the_answer(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    clock = [NOW]
    config = Config(store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        at = f"/p/{sub.token}"
        web.post(f"{at}/focus/start", data={"course": "Algebra 3", "goal": "45", "aim": "chapter 4"})
        page = unescape(web.get(f"{at}/focus").text)
        assert '<main class="live is-arriving"' in page and 'value="chapter 4"' in page
        assert "Reading, with questions to answer" in page and "Don't ask before sessions" in page
        clock[0] = NOW + timedelta(minutes=2)
        form = {"aim": "chapter 4", "how": "explain", "breathed": "1"}
        sent = web.post(f"{at}/focus/begin", data=form, follow_redirects=False)
        assert sent.status_code == 303 and sent.headers["location"] == f"{at}/focus"
        page = unescape(web.get(f"{at}/focus").text)
        assert "is-arriving" not in page and 'id="focus-timer" aria-live="off">0:00<' in page
        assert '<span id="live-aim">chapter 4</span>' in page  # under the course; the way is in the Studio
        assert '<p class="studio-way">Explaining it aloud</p>' in page
        clock[0] = NOW + timedelta(minutes=30)
        web.post(f"{at}/focus/finish")
        page = unescape(web.get(f"{at}/log").text)
        assert "<p>chapter 4</p>" in page and "Did you finish it?" in page
        web.post(f"{at}/log/aim", data={"finished": "partly"})
        page = unescape(web.get(f"{at}/log").text)
        assert 'value="partly" class="btn btn-sm btn-primary" aria-pressed="true"' in page
        [post] = service.social.posts_of(service.Store(tmp_path), sub.token, "session")
        assert post.data["finished"] == "partly" and post.data["how"] == "explain"
        assert web.post(f"{at}/log/aim", data={"finished": "maybe"}).status_code == 400
        # Said on the focus page to start at once: no screen before the next clock, until asked again.
        web.post(f"{at}/focus/start", data={"course": "Algebra 3", "ritual": "never"})
        assert "is-arriving" not in web.get(f"{at}/focus").text
        web.post(f"{at}/focus/finish")
        assert 'name="ritual" value="never" checked' in web.get(f"{at}/focus").text
        web.post(f"{at}/focus/start", data={"course": "Algebra 3", "ritual": "ask"})
        assert "is-arriving" in web.get(f"{at}/focus").text
