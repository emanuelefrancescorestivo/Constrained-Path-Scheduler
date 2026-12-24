"""
The session's page (DECISIONS.md D298).

What must hold. A self-test's page shows, before it is answered, the recall the model gives it now, and
the topic's forgetting to exam day with the session and without it, ending at the same two numbers as the
sentence under it (FSRS's curves on an axis from 0 to 100 %); its instructions as numbered steps; Start
focus first while the session is to come, and how it went first once it has begun. Nothing the page's
style policy would block.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps.web import Config, create_app, firing
from cps.web import app as web_app

STATIC = Path(web_app.__file__).parent / "static"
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


def test_each_answer_is_a_neuron_lit_as_much_as_was_recalled():
    """D306 (the owner: Spark is what neurons fire, and it should not look like a drop of water)."""
    shown = [re.search(r'class="nrn nrn-(\d)"', firing.neuron(x)) for x in ("forgot", "some", "most", "all")]
    assert [int(n[1]) for n in shown if n] == [0, 2, 4, firing.FULL]
    assert set(firing.LEVELS) | {"skipped"} == set(service.REPORTS)
    assert "style=" not in firing.neuron("all")


def test_the_neurons_strips_hold_every_picture_the_app_asks_for():
    """D330: a strip is as many squares as `STRIP` says, and the class of each shows its own."""
    assert set(firing.LEVELS.values()) <= set(firing.STRIP)
    assert [firing.neuron(n) for n in (5, 1)] == [firing.neuron(4), firing.neuron(1)]
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    at = {int(n): int(i) for n, i in re.findall(r"\.nrn-(\d) \{ --at: (\d); \}", css)}
    assert at == {n: i for i, n in enumerate(firing.STRIP) if n}  # the one asleep is the first
    assert f"--at) * {100 // (len(firing.STRIP) - 1)}%) 0 / {len(firing.STRIP)}00% 100%" in css
    strips = set(re.findall(r'url\("/static/neuron/([a-z-]+\.webp)"\)', css))
    assert strips == {path.name for path in (STATIC / "neuron").iterdir()}
    for name in strips:
        head = (STATIC / "neuron" / name).read_bytes()[:30]
        assert head[12:16] == b"VP8X", name
        wide, high = (int.from_bytes(head[i : i + 3], "little") + 1 for i in (24, 27))
        assert wide == high * len(firing.STRIP), name
    pictures = ", ".join(map(str, firing.STRIP))
    assert f"const STRIP = [{pictures}];" in (STATIC / "fire.js").read_text(encoding="utf-8")


def test_the_answer_fires_on_the_sessions_own_page(tmp_path):
    """D306: answered there, the student stays there, and sees the day the memory reaches."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    sid = service.session_id(test)
    later = datetime.fromisoformat(test.end).astimezone(UTC) + timedelta(minutes=5)
    config = Config(
        store=tmp_path, clock=lambda: later, background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        asked = unescape(web.get(f"/s/{sub.token}/{sid}").text)
        assert asked.count('class="nrn-answer"') == 4 and 'name="stay" value="1"' in asked
        # The session is over: the question is the page's one thing, not "Start focus".
        assert 'class="btn btn-sm"' in asked.split("Start focus")[0][-400:]
        assert "Hard" not in asked.split('id="report"')[1].split("</section>")[0]
        told = web.post(f"/s/{sub.token}/{sid}", data={"outcome": "all", "stay": "1"}, follow_redirects=False)
        assert told.headers["location"] == f"/s/{sub.token}/{sid}?fired=1#report"
        just = unescape(web.get(told.headers["location"]).text)
        assert "nrn-fired is-just" in just and 'class="nrn-rain"' in just and "It holds until" in just
        after = unescape(web.get(f"/s/{sub.token}/{sid}").text)
        assert "nrn-fired" in after and "is-just" not in after and "nrn-rain" not in after
        assert 'value="all" aria-pressed="true"' in after and "Change the answer" in after
        # From Today, as before, back to Today.
        again = web.post(f"/s/{sub.token}/{sid}", data={"outcome": "forgot"}, follow_redirects=False)
        assert again.headers["location"] == f"/p/{sub.token}?reported=forgot"
        assert "is-forgot" in web.get(f"/s/{sub.token}/{sid}").text


def test_a_rank_never_says_the_days_it_has_not_reached():
    """AUDIT 213: 9.6 days read "holds 10 days. Silver I at 10 days"."""
    said = service._rank_change({"added": 9.0, "ranked_before": False}, 9.6)
    assert said is not None and said["days"] == 9 < said["next_days"]
