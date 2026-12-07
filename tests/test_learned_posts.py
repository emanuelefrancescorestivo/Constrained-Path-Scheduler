"""
The session post with what it taught (DECISIONS.md D218), after a gym log's sets and
records on a finished workout. What must hold: a day's self-tests of a course give how
many were answered and recalled, the memory days they added and the best rank they gave
or raised; a session saved keeps them as they were (its readers see the rank in their own
language); the end of a timed session says them; "Study like this" starts the reader's own
Focus on the classmate's course, matched to the reader's course of the same name, with its
length, aim and steps; a post the reader may not see cannot be copied.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service, social
from cps.i18n import use

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
PARIS = service.ZoneInfo("Europe/Paris")


def _plan(courses=("Algebra 3",), exam=None):
    return service.new_subscription(
        subjects=[service.SubjectSpec(c, exam, familiarity=3) for c in courses],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )


def _answered(sub, answers=("most",)):
    """The plan's first self-tests answered; the subscription and the last one's moment."""
    plan = service.PlanReport.from_dict(sub.plan)
    tests = [s for s in plan.sessions if s.kind in ("review", "first review")][: len(answers)]
    for test, answer in zip(tests, answers, strict=True):
        after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
        sub = service.report_session(sub, service.session_id(test), answer, now=after)
    return sub, tests[-1], after


def test_a_day_s_self_tests_say_what_was_recalled_added_and_ranked():
    sub, test, _after = _answered(_plan())
    day = datetime.fromisoformat(test.start).astimezone(PARIS).date()
    learned = service.learned_on(sub, "Algebra 3", day)
    assert learned["answered"] == 1 and learned["recalled"] == 1 and learned["added"] >= 1
    assert learned["rank"]["tier"] == "bronze"  # a first rank (D217)
    assert service.learned_on(sub, "algebra 3", day) == learned  # the course as typed, any case
    assert service.learned_on(sub, "Analysis 3", day) is None
    assert service.learned_on(sub, "Algebra 3", day + timedelta(days=1)) is None
    forgot, test, _after = _answered(_plan(), ("forgot",))
    gone = service.learned_on(
        forgot, "Algebra 3", datetime.fromisoformat(test.start).astimezone(PARIS).date()
    )
    assert gone["recalled"] == 0 and gone["added"] == 0


def test_a_session_saved_keeps_what_it_taught_and_says_it_in_the_reader_s_language(tmp_path):
    sub, _test, after = _answered(_plan())
    service.save_subscription(tmp_path, sub)
    service.save_profile(
        tmp_path,
        sub.token,
        {"handle": "marco", "university": "Polytechnic Institute of Turin", "year": "2", "old_enough": "1"},
    )
    sub = service.start_focus(sub, "Algebra 3", goal=25, now=after)
    sub = service.finish_focus(sub, now=after + timedelta(minutes=26))
    done = service.session_done_view(tmp_path, sub, after + timedelta(minutes=26))
    assert done["learned"]["recalled"] == 1 and done["learned"]["rank"]["name"].startswith("Bronze")
    sub, post = service.log_session(
        tmp_path,
        sub,
        {"effort": "5", "progress": "3", "visibility": "everyone"},
        now=after + timedelta(minutes=27),
    )
    assert post.data["learned"]["answered"] == 1 and "name" not in post.data["learned"]["rank"]
    with use("it"):
        card = service.post_card(post, viewer=None, now=after, zone=PARIS)
    assert card["learned"]["rank"]["name"].startswith("Bronzo")  # named when shown, in Italian


def test_study_like_this_starts_the_reader_s_own_focus_with_the_classmate_s_aim_and_steps(tmp_path):
    reader = _plan(("Algebra 3 (MATH-301)",), exam=date(2027, 1, 26))  # named so, its exam given
    service.save_subscription(tmp_path, reader)
    author = _plan()
    service.save_subscription(tmp_path, author)
    where = service._store(tmp_path)
    data = {
        "course": "Algebra 3",
        "minutes": "50",
        "effort": "5",
        "progress": "3",
        "aim": "Chapter 4 exercises",
        "steps": [{"text": "Read the proofs", "done": True}, {"text": "Do 4.1 to 4.6", "done": False}],
    }
    post = social.create_post(
        where, author.token, "session", day="2026-10-01", visibility="everyone", data=data
    )
    started = service.study_like(tmp_path, reader, post.id, now=START)
    focus = started.options["focus"]
    assert focus["course"] == "Algebra 3 (MATH-301)"  # the reader's own course of that name
    assert focus["goal"] == 45 and focus["aim"] == "Chapter 4 exercises"
    assert [s["text"] for s in focus["steps"]] == ["Read the proofs", "Do 4.1 to 4.6"]
    hidden = social.create_post(where, author.token, "session", day="2026-10-01", visibility="me", data=data)
    with pytest.raises(service.InvalidInput):
        service.study_like(tmp_path, reader, hidden.id, now=START)
    with pytest.raises(service.InvalidInput):
        service.study_like(tmp_path, reader, "nothing", now=START)


def test_the_feed_shows_what_a_session_taught_and_study_like_this(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    author, _test, after = _answered(_plan())
    service.save_subscription(tmp_path, author)
    reader = service.finish_first_run(_plan())
    service.save_subscription(tmp_path, reader)
    for token, handle in ((author.token, "marco"), (reader.token, "giulia")):
        service.save_profile(
            tmp_path,
            token,
            {
                "handle": handle,
                "university": "Polytechnic Institute of Turin",
                "year": "2",
                "old_enough": "1",
            },
        )
    _sub, post = service.log_session(
        tmp_path,
        author,
        {"course": "Algebra 3", "minutes": "45", "effort": "5", "progress": "4", "visibility": "everyone"},
        now=after,
    )
    config = Config(
        store=tmp_path, clock=lambda: after, background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        feed = unescape(web.get(f"/p/{reader.token}/community?tab=explore").text)
        assert "1/1</b> recalled" in feed and "memory day" in feed and "Up to Bronze" in feed
        assert "Study like this" in feed
        answer = web.post(f"/p/{reader.token}/post/{post.id}/study-like", follow_redirects=False)
        assert answer.status_code == 303 and answer.headers["location"] == f"/p/{reader.token}/focus"
        assert service.load_subscription(tmp_path, reader.token).options["focus"]["course"] == "Algebra 3"
        # The end of a timed session says today's numbers too.
        timed = service.start_focus(
            service.load_subscription(tmp_path, author.token), "Algebra 3", goal=25, now=after
        )
        service.save_subscription(tmp_path, service.finish_focus(timed, now=after + timedelta(minutes=26)))
        ended = unescape(web.get(f"/p/{author.token}/log").text)
        assert "Session complete!" in ended and "1/1</b> recalled today" in ended
        own = unescape(web.get(f"/p/{author.token}/community?tab=explore").text)
        assert "Study like this" not in own.split(f'id="post-{post.id}"')[1].split("</article>")[0]
