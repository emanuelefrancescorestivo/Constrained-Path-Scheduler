"""
A task ticked off in place (AUDIT 189). The owner: "when I tick a task it refreshes the whole page, not
good".

What must hold: on Today a task's tick and the lines On your mind name the parts they change (the tasks or
the notes, and the day), so the page's script puts only those in place, at once; on Tasks, its list; the
tick still works without the script, as a plain form that comes back to the page.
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

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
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
    # D280: On your mind is a switch away since four widgets start; this test turns it on.
    sub = service.set_today_widgets(sub, [*service.TODAY_START, "mind"])
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        today = unescape(web.get(f"/p/{sub.token}").text)
        tasks = unescape(web.get(f"/p/{sub.token}/tasks").text)
        ticks = re.findall(r'<form method="post" action="/p/[^"]+/tasks/done"([^>]*)>', today)
        assert ticks and all('data-quiet data-region=".w-tasks,.w-day"' in t for t in ticks)
        assert re.findall(r'action="/p/[^"]+/tasks/done"([^>]*)>', tasks)[0].endswith('data-region="#tasks"')
        mind = re.findall(r'action="/p/[^"]+/mind[^"]*"[^>]*>', today)
        assert mind and all('data-region=".w-mind,.w-day"' in m for m in mind)
        # Without the script: a plain form, back to Today.
        done = web.post(
            f"/p/{sub.token}/tasks/done",
            data={"name": "Stats report", "done": "1", "back": "today"},
            follow_redirects=False,
        )
        assert done.status_code == 303 and done.headers["location"].startswith(f"/p/{sub.token}")
