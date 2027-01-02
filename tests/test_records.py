"""
Personal records (DECISIONS.md D221), after a gym log's records per exercise. What must hold: the
records are what the app already counts at its best (the longest timed session, the longest streak,
the week whose self-tests added the most memory days, the topic that holds longest), each absent
until there is one; a timed session longer than every one before ends on a new record. What was
studied is shared as posters since D420 (`test_posters.py`).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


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
    return sub


def _timed(where, sub, minutes, at):
    sub = service.start_focus(sub, "Algebra 3", goal=25, now=at)
    sub = service.finish_focus(sub, now=at + timedelta(minutes=minutes))
    return sub


def test_records_are_what_the_app_counts_at_its_best(tmp_path):
    sub = _plan(tmp_path)
    empty = service.records_view(tmp_path, sub, START)
    assert empty == {"focus": None, "streak": None, "week": None, "topic": None}
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    sub = _timed(tmp_path, sub, 40, after)
    sub, _post = service.log_session(
        tmp_path, sub, {"effort": "5", "progress": "3", "visibility": "me"}, now=after
    )
    found = service.records_view(tmp_path, sub, after + timedelta(hours=1))
    assert found["focus"]["minutes"] == 40 and found["streak"] >= 1
    assert found["week"]["days"] >= 1 and found["topic"]["days"] >= 3
    assert "week of" in found["topic"]["label"]


def test_a_session_longer_than_every_one_before_is_a_new_record(tmp_path):
    sub = _plan(tmp_path)
    at = START + timedelta(days=1, hours=8)
    sub = _timed(tmp_path, sub, 30, at)
    assert service.session_done_view(tmp_path, sub, at)["record"]  # the first is a record
    sub, _post = service.log_session(
        tmp_path, sub, {"effort": "5", "progress": "3", "visibility": "me"}, now=at
    )
    sub = _timed(tmp_path, sub, 20, at + timedelta(hours=2))
    assert not service.session_done_view(tmp_path, sub, at)["record"]
    sub = service.finish_focus(
        service.start_focus(sub, "Algebra 3", goal=25, now=at + timedelta(hours=3)),
        now=at + timedelta(hours=3, minutes=50),
    )
    assert service.session_done_view(tmp_path, sub, at)["record"]


def test_a_topic_is_named_in_the_students_language(tmp_path):
    """AUDIT 149: the memory map's tiles, the ranks' and the record's topic said "week of 26 Oct"
    in every language; a topic's name is an identifier, shown through `topic_words`."""
    from cps import i18n

    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    later = after + timedelta(hours=1)
    with i18n.use("fr"):
        record = service.records_view(tmp_path, sub, later)["topic"]["label"]
        tiles = [
            t["label"]
            for c in service.learning_view(tmp_path, sub, later)["map"]["courses"]
            for t in c["topics"]
        ]
        ranked = [t["label"] for c in service.memory_ranks(sub, later)["courses"] for t in c["topics"]]
    assert record.startswith("Algebra 3 · semaine du ")
    assert any(label.startswith("semaine du ") for label in tiles)
    assert any(label.startswith("semaine du ") for label in ranked)
    assert not any("week of" in label for label in tiles + ranked)
