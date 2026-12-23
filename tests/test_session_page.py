"""
The session's page (DECISIONS.md D298).

What must hold. A self-test's page shows, before it is answered, the recall the model gives it now, and
the topic's forgetting to exam day with the session and without it, ending at the same two numbers as the
sentence under it (FSRS's curves on an axis from 0 to 100 %); its instructions as numbered steps; Start
focus first while the session is to come, and how it went first once it has begun. Nothing the page's
style policy would block.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _page(root: Path, sub: service.Subscription, sid: str, now: datetime) -> str:
    config = Config(store=root, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        return unescape(web.get(f"/s/{sub.token}/{sid}").text)


def test_a_self_test_shows_why_now_as_the_model_sees_it(tmp_path):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    sid = service.session_id(test)
    card = service.session_card(sub, sid, NOW)
    gain, curve = card["gain"], card["curve"]
    assert curve is not None and curve["days"] >= 1
    # The curves' ends are the gain's numbers, to the nearest 5.
    assert (
        abs((100 - curve["with_y"]) - gain["with"]) <= 2.5
        and abs((100 - curve["without_y"]) - gain["without"]) <= 2.5
    )
    assert len(card["todo"]) >= 2 and all(step[:1].isupper() for step in card["todo"])
    before = _page(tmp_path, sub, sid, NOW)
    assert before.index("Start focus") < before.index("Why now") < before.index("What to do")
    assert 'class="gauge-fill"' in before and f'stroke-dasharray="{gain["chance"]} 100"' in before
    assert 'class="curve-with"' in before and 'class="curve-without"' in before
    assert before.count("<li>") >= len(card["todo"]) and "style=" not in before.split("<main")[1]
    assert "How did it go?" not in before and "once it has started" in before

    begun = _page(tmp_path, sub, sid, datetime.fromisoformat(test.end).astimezone(UTC) + timedelta(minutes=5))
    assert begun.index("How did it go?") < begun.index("Why now")  # what to answer, first
    assert 'name="outcome" value="most"' in begun


def test_steps_come_from_the_sentences_and_one_sentence_is_no_list():
    assert service._todo_steps("Read the chapter; then write a summary. Redo one example.") == [
        "Read the chapter",
        "Then write a summary",
        "Redo one example",
    ]
    assert service._todo_steps("Solve the past paper in the exam's time.") == []
    assert service._todo_steps("") == []
