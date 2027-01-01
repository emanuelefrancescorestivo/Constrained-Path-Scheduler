"""
Memory ranks (DECISIONS.md D217), after a gym log's ranks per exercise: how long a topic
holds 90 % without a review, in the crests' metals. What must hold: a rank is the
topic's FSRS stability against stated floors; a topic is ranked only once a self-test
on it is answered, never from the starting guess; a course's rank is its ranked weeks'
median and the student's own appears after ten ranked topics; an answer says the rank it
gave (first), raised (up, a new metal celebrated once) or lowered (down, after a recall
forgotten); Progress shows the ranks above the fold and Courses each course's.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import learning, service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("days", "tier", "division"),
    [
        (2.9, None, None),
        (3, "bronze", 1),
        (6.9, "bronze", 2),
        (7, "bronze", 3),
        (13.9, "silver", 1),
        (20, "silver", 2),
        (30, "gold", 1),
        (59, "gold", 2),
        (90, "ice", 1),
        (179, "ice", 2),
        (180, "ice", 3),
        (365, "mastery", 0),
        (4000, "mastery", 0),
    ],
)
def test_a_rank_is_the_topic_s_stability_against_the_floors(days, tier, division):
    found = learning.rank(days)
    assert (found.tier if found else None, found.division if found else None) == (tier, division)
    if found and found.next_floor is not None:
        assert learning.rank(found.next_floor).step == found.step + 1


def _topic(course, name, stability):
    return learning.Topic(course=course, name=name, recall=0.9, stability=stability)


def test_only_answered_topics_are_ranked_and_the_student_s_rank_comes_after_ten():
    topics = [_topic("Algebra", f"Algebra · week {i}", 4.0 + 3 * i) for i in range(6)]
    topics += [_topic("Analysis", f"Analysis · week {i}", 40.0) for i in range(6)]
    answered = {t.name for t in topics[:4]} | {t.name for t in topics[6:11]}
    found = learning.ranks(topics, answered)
    algebra, analysis = found["courses"]
    # Algebra's answered weeks hold 4, 7, 10 and 13 days: their median, 8.5, is bronze III.
    assert (algebra["rank"].tier, algebra["rank"].division, algebra["ranked"]) == ("bronze", 3, 4)
    assert [t["rank"] is not None for t in algebra["topics"]] == [True, True, True, True, False, False]
    assert (analysis["rank"].tier, analysis["ranked"]) == ("gold", 5)
    assert found["ranked"] == 9 and found["overall"] is None  # nine: not yet the student's own
    found = learning.ranks(topics, answered | {topics[4].name})
    assert found["ranked"] == 10 and found["overall"] is not None
    assert learning.ranks(topics, set())["courses"][0]["rank"] is None  # the guess alone ranks nothing


def test_an_answer_says_the_rank_it_gave_raised_or_lowered():
    """A rank is a magnitude (D403); inside one the star only grows, and nothing is celebrated."""
    first = service._rank_change({"added": 5.0, "ranked_before": False}, 6.0)
    assert (first["name"], first["change"], first["new_tier"]) == ("Fifth magnitude", "first", False)
    assert (first["said"], first["next"], first["next_days"]) == ("fifth magnitude", "Fourth magnitude", 10)
    brighter = service._rank_change({"added": 3.0, "ranked_before": True}, 8.0)
    assert (brighter["name"], brighter["change"], brighter["moved"]) == ("Fifth magnitude", "up", False)
    assert brighter["step"] > first["step"] and not brighter["new_tier"]
    magnitude = service._rank_change({"added": 9.0, "ranked_before": True}, 15.0)
    assert (magnitude["name"], magnitude["change"], magnitude["new_tier"], magnitude["next"]) == (
        "Fourth magnitude",
        "up",
        True,
        "Third magnitude",
    )
    down = service._rank_change({"added": -12.0, "ranked_before": True}, 8.0)
    assert (down["name"], down["change"], down["moved"]) == ("Fifth magnitude", "down", True)
    fainter = service._rank_change({"added": -3.0, "ranked_before": True}, 5.5)
    assert (fainter["change"], fainter["moved"], fainter["new_tier"]) == ("down", False, False)
    assert service._rank_change({"added": 0.2, "ranked_before": True}, 8.0) is None  # the same rank
    assert service._rank_change({"added": 1.0, "ranked_before": False}, 2.0) is None  # still unranked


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


def test_self_tests_answered_rank_their_topics_and_the_course():
    sub = _plan()
    plan = service.PlanReport.from_dict(sub.plan)
    tests = [s for s in plan.sessions if s.kind in ("review", "first review")][:2]
    assert service.memory_ranks(sub, START) is None  # nothing taught yet
    before = service.memory_ranks(sub, datetime.fromisoformat(tests[0].start))
    assert before["courses"][0]["rank"] is None and before["ranked"] == 0  # taught, not yet answered
    changes = []
    for test in tests:
        after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
        sub = service.report_session(sub, service.session_id(test), "most", now=after)
        changes.append(service.session_card(sub, service.session_id(test), after)["memory"]["rank"])
    assert tests[0].title == tests[1].title  # the plan's first two self-tests: the first week twice
    assert changes[0]["change"] == "first" and changes[1]["change"] == "up"
    assert changes[1]["step"] > changes[0]["step"]
    ranks = service.memory_ranks(sub, after)
    algebra = ranks["courses"][0]
    assert algebra["rank"]["name"] == changes[1]["name"] and algebra["ranked"] == 1
    assert ranks["overall"] is None and ranks["least"] == learning.RANK_OVERALL_LEAST
    # The ladder has each magnitude once, from the days it starts at.
    assert [(r["name"], r["floor"]) for r in ranks["ladder"]] == [
        ("Fifth magnitude", 3),
        ("Fourth magnitude", 10),
        ("Third magnitude", 30),
        ("Second magnitude", 90),
        ("First magnitude", 365),
    ]


def test_progress_and_courses_show_the_ranks(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = service.finish_first_run(_plan())
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    service.save_subscription(tmp_path, sub)
    config = Config(
        store=tmp_path, clock=lambda: after, background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        progress = unescape(web.get(f"/p/{sub.token}/you").text)
        assert "Memory ranks" in progress and "Your rank comes after 10 topics" in progress
        assert "1 of 10 so far" in progress and "</svg>Fifth magnitude</span>" in progress
        assert progress.index('id="ranks"') < progress.index('id="more"')  # above the fold
        assert "How ranks work" in progress
        courses = unescape(web.get(f"/p/{sub.token}/courses").text)
        assert "</svg>Fifth magnitude</span>" in courses
        card = unescape(web.get(f"/s/{sub.token}/{service.session_id(test)}").text)
        assert "First rank: fifth magnitude." in card and "Fourth magnitude at 10 days." in card
