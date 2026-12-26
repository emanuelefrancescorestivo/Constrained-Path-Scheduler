"""
What AI costs, for the owner, and what a student reads when a limit stops it (DECISIONS.md D312).

What must hold. A call a limit stopped is noted, with the limit: the month's cap, the share of it for
what is made on its own, or the student's own day; the same class's files count as one call, whoever
asked. The owner's page adds a month up: what was spent and where, the day the cap stopped the first
request or will at this pace, what the unanswered would have cost, what the same calls would cost on
another model, and what was made for one student only or never studied. Its file numbers the students
and holds nothing else about them. A student told by the rules because the month's AI is over reads so,
with the day it comes back. A plan deleted takes its refusals with it.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import ai, ai_costs, service
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ADMIN = "a-review-key-long-enough-to-be-secret"
NOW = datetime(2026, 10, 14, 9, 0, tzinfo=UTC)
OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"


class Fake:
    """A provider that answers with what it is given, and counts its calls."""

    def __init__(self, data: dict | None, model: str = HAIKU) -> None:
        self.data, self.model, self.calls = data, model, 0

    def ask(self, system: str, prompt: str, schema: dict, max_tokens: int) -> ai.Answer:
        self.calls += 1
        return ai.Answer(self.data, self.model, 1000, 200)


def _plan(root: Path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=datetime(2026, 9, 29, 6, 0, tzinfo=UTC),
    )
    sub = service.set_ai(service.finish_first_run(sub), True)
    service.save_subscription(root, sub)
    return sub


def _web(root: Path, now: datetime = NOW) -> TestClient:
    config = Config(
        store=root,
        clock=lambda: now,
        background=False,
        sweep_every=None,
        remind_every=None,
        admin_token=ADMIN,
    )
    return TestClient(create_app(config))


def _call(store: Store, at: datetime, token: str, feature: str, model: str, tokens: tuple[int, int], ok=1):
    with store.connection() as db:
        db.execute(
            "INSERT INTO ai_usage (created, token, feature, model, input_tokens, output_tokens, cost, ok) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (at.isoformat(timespec="seconds"), token, feature, model, *tokens, ai.cost(model, *tokens), ok),
        )


def _ask(store: Store, token: str, feature: str, prompt: str, **limits) -> dict | None:
    return ai.ask(
        store, token, Fake({"x": 1}, OPUS), feature,
        system="s", prompt=prompt, schema={}, max_tokens=1000, now=NOW, **limits,
    )  # fmt: skip


def test_a_stopped_call_is_noted_with_its_limit_and_one_file_counts_once(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "1")
    assert _ask(store, "ada", "auto-cards", "the files", cap=0.5) == {"x": 1}
    _call(store, NOW, "", "check", OPUS, (100_000, 5_000))  # half a dollar: the share is gone, not the cap
    assert _ask(store, "ada", "auto-cards", "the files", cap=0.5) is None
    assert _ask(store, "ben", "auto-cards", "the files", cap=0.5) is None  # a classmate, the same files
    assert _ask(store, "ben", "auto-cards", "other files", cap=0.5) is None
    assert _ask(store, "ben", "task", "essay") == {"x": 1}  # what a student asks goes on
    assert _ask(store, "ben", "task", "essay", daily=1) is None
    _call(store, NOW, "", "check", OPUS, (120_000, 0))
    assert _ask(store, "ben", "task", "essay") is None
    with store.connection() as db:
        rows = db.execute(
            "SELECT token, feature, reason, what, times FROM ai_refused ORDER BY rowid"
        ).fetchall()
    assert [(t, f, r) for t, f, r, _w, _n in rows] == [
        ("ada", "auto-cards", "share"),
        ("ben", "auto-cards", "share"),
        ("ben", "auto-cards", "share"),
        ("ben", "task", "day"),
        ("ben", "task", "month"),
    ]
    assert rows[0][3] == rows[1][3] != rows[2][3]  # the files' digest tells the same from another
    assert rows[3][3] == rows[4][3] == ""  # nothing is kept of what a student wrote, not even a digest
    r = ai_costs.report(store, date(2026, 10, 1), NOW, 1.0)
    assert {m["feature"]: m["calls"] for m in r["more"]} == {"auto-cards": 2, "task": 1}
    assert r["more_students"] == 2 and r["own_limit"] == {"students": 1, "times": 1}
    assert r["ended"] == r["paused"] == NOW.date()
    each = ai.cost(OPUS, 1000, 200)  # what a call of these parts cost: the fake's tokens
    assert r["more_dollars"] == pytest.approx(3 * each)


def test_the_owner_reads_where_the_money_goes(tmp_path):
    ada = _plan(tmp_path)
    store = Store(tmp_path)
    for day in range(1, 11):  # ten days, 0.20 $ a day on Opus, one call in ten with nothing usable
        at = datetime(2026, 10, day, 9, tzinfo=UTC)
        _call(store, at, ada.token, "auto-cards", OPUS, (25_000, 5_000), ok=int(day != 3))
    for day in range(11, 15):
        _call(store, datetime(2026, 10, day, 9, tzinfo=UTC), "ben", "auto-cards", OPUS, (25_000, 5_000))
    _call(store, datetime(2026, 9, 30, 9, tzinfo=UTC), "ben", "coach", HAIKU, (2_000, 300))  # last month's
    with store.connection() as db:
        for key, uses in (("k1", 0), ("k2", 29)):
            cards = json.dumps([[f"What is {key} {n}?", "a", ""] for n in range(12)])
            db.execute(
                "INSERT INTO file_cards (key, token, model, checked, cards, created, uses) "
                "VALUES (?, ?, ?, 1, ?, ?, ?)",
                (key, ada.token, OPUS, cards, "", uses),
            )
            for n in range(12):  # a quarter of them studied
                db.execute(
                    "INSERT INTO cards (id, token, course, front, back, created, reps) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (f"{key}-{n}", ada.token, "Algebra", f"What is {key}  {n}?", "a", "", int(n < 3)),
                )
    view = service.ai_costs_view(tmp_path, "", NOW)
    assert view["spent"] == pytest.approx(14 * 0.20) and view["cap"] == 10.0
    part = view["parts"][0]
    assert part["label"] == "A class's flashcards, made on their own" and part["students"] == 2
    assert part["each"] == pytest.approx(0.20) and part["share"] == 1.0 and part["ok"] == 13
    assert part["other"][SONNET] == pytest.approx(1.40) and part["other"][HAIKU] == pytest.approx(0.07)
    # 0.20 $ a day for the last seven: 7.20 $ left would last 36 days, so the month ends under the cap.
    assert view["pace"] == pytest.approx(0.20) and view["ends"] is None
    assert view["whole"] == pytest.approx(2.80 + 17 * 0.20)
    assert view["cards"] == {"written": 24, "copies": 24, "studied": 6}
    assert view["material"][0]["alone"] == 1 and view["material"][0]["given"] == 29
    look = " ".join(view["look"])
    assert "100 % of it, $0.20 a call" in look and "Sonnet 5.5 alone would have cost $1.40" in look
    assert "1 call gave nothing usable, $0.20 paid for nothing" in look
    assert "75 % of the flashcards" in look and "1 of the 2 things made" in look
    assert view["before"] == "2026-09" and view["after"] is None
    fast = service.ai_costs_view(tmp_path, "2026-10", NOW)
    assert fast["say"] == ["At this week's pace the month ends at $6.20, under the cap."]
    assert service.ai_costs_view(tmp_path, "2031-01", NOW)["slug"] == "2026-10"  # not ahead of today

    with _web(tmp_path) as web:
        assert web.get("/admin/not-the-key-at-all-not-at-all/ai").status_code == 404
        assert web.get("/admin/not-the-key-at-all-not-at-all/ai.csv").status_code == 404
        page = unescape(web.get(f"/admin/{ADMIN}/ai").text)
        assert "$2.80" in page and "Where to look first" in page and ada.token not in page
        assert "Questions to Spark" in unescape(web.get(f"/admin/{ADMIN}/ai?month=2026-09").text)
        for linked in ("", "/metrics"):
            assert f'href="/admin/{ADMIN}/ai"' in web.get(f"/admin/{ADMIN}{linked}").text


def test_the_day_it_ends_is_said_at_this_weeks_pace(tmp_path):
    store = Store(tmp_path)
    for day in range(8, 15):
        _call(store, datetime(2026, 10, day, 9, tzinfo=UTC), "ada", "cards", OPUS, (25_000, 45_000))  # 1 $
    view = service.ai_costs_view(tmp_path, "", NOW)
    assert view["ends"] == date(2026, 10, 17)  # 3 $ left at 1 $ a day
    assert view["say"] == ["At this week's pace, $1.00 a day, the month's AI ends on 17 October."]


def test_the_file_numbers_the_students_and_says_nothing_else_of_them(tmp_path):
    ada, store = _plan(tmp_path), Store(tmp_path)
    _call(store, NOW - timedelta(hours=1), ada.token, "coach", HAIKU, (2_000, 300))
    _call(store, NOW, ada.token, "coach", HAIKU, (2_000, 300), ok=0)
    ai.refused(store, "ben", "cards", SONNET, "month", NOW)
    with _web(tmp_path) as web:
        got = web.get(f"/admin/{ADMIN}/ai.csv")
    assert (
        got.headers["content-type"].startswith("text/csv")
        and 'filename="ai-2026-10.csv"' in (got.headers["content-disposition"])
    )
    rows = list(csv.DictReader(io.StringIO(got.text)))
    assert len(rows) == 3 and ada.token not in got.text and "ben" not in got.text
    assert rows[0]["student"] == rows[1]["student"] != rows[2]["student"]
    assert [r["usable"] for r in rows] == ["1", "0", ""] and rows[2]["stopped_by"] == "month"
    assert float(rows[0]["dollars"]) == pytest.approx(ai.cost(HAIKU, 2_000, 300), abs=1e-6)


def test_a_student_reads_that_the_months_ai_is_over_and_when_it_is_back(tmp_path, monkeypatch):
    sub = _plan(tmp_path)
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "0")
    model = Fake({"cards": []}, SONNET)
    over = "This month's AI, shared by everyone here, is used up. It comes back on 1 November."
    view = service.card_maker_view(
        tmp_path, sub, text="Entropy: a measure of disorder.", course="Algebra 3", use_ai=True, now=NOW,
        provider=model,
    )  # fmt: skip
    assert view["ai_failed"] and view["ai_stopped"] == over and view["candidates"] and model.calls == 0
    answer = service.coach(tmp_path, sub, "how do I revise for an exam?", now=NOW, provider=Fake({}))
    assert answer["by"] == "rules" and answer["stopped"] == over
    # Any other failure is not called the month's end.
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "10")
    later = NOW + timedelta(minutes=5)
    answer = service.coach(tmp_path, sub, "how do I revise for an exam?", now=later, provider=Fake({}))
    assert answer["by"] == "rules" and answer["stopped"] is None


def test_a_course_says_why_its_week_has_nothing_yet(tmp_path):
    sub, store = _plan(tmp_path), Store(tmp_path)
    assert service.ai_paused_note(tmp_path, sub, NOW) is None
    ai.refused(store, sub.token, "auto-summary", OPUS, "share", NOW - timedelta(hours=3), "files")
    note = service.ai_paused_note(tmp_path, sub, NOW)
    assert note and "until 1 November" in note and "You can still ask for cards yourself." in note
    with _web(tmp_path) as web:
        assert "until 1 November" in web.get(f"/p/{sub.token}/courses/0").text
    ai.refused(store, sub.token, "auto-cards", OPUS, "month", NOW - timedelta(hours=1), "files")
    note = service.ai_paused_note(tmp_path, sub, NOW)
    assert note and "is used up. It comes back on 1 November." in note
    # Past the month, or with AI off, nothing is waiting for it.
    assert service.ai_paused_note(tmp_path, sub, datetime(2026, 11, 1, 9, tzinfo=UTC)) is None
    assert service.ai_paused_note(tmp_path, service.set_ai(sub, False), NOW) is None


def test_deleting_a_plan_takes_its_refusals(tmp_path):
    sub, store = _plan(tmp_path), Store(tmp_path)
    ai.refused(store, sub.token, "coach", HAIKU, "day", NOW)
    assert service.delete_subscription(tmp_path, sub.token)
    with store.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM ai_refused").fetchone()[0] == 0
