"""
A task ticked off in place (AUDIT 189). The owner: "when I tick a task it refreshes the whole page, not
good".

What must hold: on Today every tick of the to-do, a line's or a task's, and the new line name the parts they
change (the list, its count and the day), so the page's script puts only those in place, at once; on Tasks,
its list; the tick still works without the script, as a plain form that comes back to the page.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def test_a_tick_names_the_parts_it_changes(tmp_path):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[service.TaskSpec("Stats report", "2026-10-10 18:00", 6.0, "Advanced Statistics")],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    sub = service.add_todo(sub, "Read chapter 4 tomorrow", now=NOW)
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        today = unescape(web.get(f"/p/{sub.token}").text)
        tasks = unescape(web.get(f"/p/{sub.token}/tasks").text)
        parts = 'data-quiet data-region="#today-todo, #today-todo-all, #today-close, .w-day"'
        tick = r'<form method="post" action="/p/[^"]+/(?:tasks/done|todo/\w+/tick)"([^>]*)>'
        ticks = re.findall(tick, today)
        assert len(ticks) == 2 and all(parts in t for t in ticks)  # the report's and the line's
        assert parts.replace("data-quiet", "data-quiet data-lines") in today  # the new line's
        for part in ("today-todo", "today-todo-all", "today-close"):
            assert today.count(f'id="{part}"') == 1
        assert re.findall(r'action="/p/[^"]+/tasks/done"([^>]*)>', tasks)[0].endswith('data-region="#tasks"')
        # Without the script: a plain form, back to Today.
        done = web.post(
            f"/p/{sub.token}/tasks/done",
            data={"name": "Stats report", "done": "1", "back": "today"},
            follow_redirects=False,
        )
        assert done.status_code == 303 and done.headers["location"].startswith(f"/p/{sub.token}")


def test_a_line_leaves_the_field_free_in_the_instant_it_is_read():
    """AUDIT 261: emptied a moment later, the field still held the line when the next one's first letter came,
    and the two were one; and what is not kept is given back, for want of a connection too."""
    script = (ROOT / "src/cps/web/static/ui.js").read_text(encoding="utf-8")
    sending = script.split('closest("form[data-async]")', 1)[1].split("\n});\n", 1)[0]
    before, after = sending.split("await send(", 1)
    assert before.index("new FormData(form, event.submitter)") < before.index('line.value = ""')
    assert "setTimeout" not in before.split('line.value = ""')[0].split("const line =")[1]
    failed, offline = after.split("} catch {", 1)
    assert "refused();" in failed.split("if (!answer.ok) {", 1)[1].split("return;", 1)[0]
    assert "refused();" in offline.split("} finally {", 1)[0]
