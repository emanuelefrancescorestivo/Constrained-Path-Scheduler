"""
The places side by side (D401; the owner, 2026-12-31: "to make it feel like an app we should have it scroll
left and right to go from a page to the other"). What must hold: a finger that reads on does not turn the
page, one that goes across does, and only past a point or fast; the pages lie in the bar's order, You's three
at its end; where there is no bar there is no swipe; the bar says where a running session is spent. With a
finger, in a browser: benchmarks/place_swipes.mjs.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "cps" / "web" / "static"
NOW = datetime(2026, 10, 14, 8, 0, tzinfo=UTC)
ASKED = re.compile(r'<script type="module" src="[^"]*/swipe\.js"></script>')

FINGERS = """
import { goes, lasts, meant, shows } from %s;
const on = [[-160, -0.1], [-120, -0.1], [-30, -0.5], [-160, 0.2], [30, 0.5], [30, -0.5], [0, 0]];
console.log(JSON.stringify({
  meant: [[3, 2], [-20, 4], [20, -4], [4, 20], [14, 10], [-15, 9]].map(([dx, dy]) => meant(dx, dy)),
  goes: on.map(([dx, speed]) => goes(dx, speed, 393)),
  lasts: [[250, 0], [250, 4], [40, 1.2]].map(([left, speed]) => lasts(left, speed)),
  shows: [0, 0.6, 120, 248.7, 249].map((at) => shows({ scrollLeft: at, clientWidth: 371, scrollWidth: 620 })),
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_a_finger_across_turns_the_page_and_one_that_reads_on_does_not():
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", FINGERS % json.dumps((STATIC / "swipe.js").as_uri())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    said = json.loads(ran.stdout)
    # Too little to tell; to the left; to the right; down; slanted, twice: reading unless clearly across.
    assert said["meant"] == ["", "across", "across", "along", "along", "across"]
    # Past a third of the screen, or fast; not when it was coming back, nor for a touch that went nowhere.
    assert said["goes"] == [True, False, True, False, True, False, False]
    assert said["lasts"] == [227, 150, 150]  # ms for what is left of the way: never a crawl, never a jump
    # A row under the finger keeps it only the way it has more to show (AUDIT 342): at its start not to the
    # right, at its end not to the left, whatever part of a pixel it stopped at.
    ways = [(w["back"], w["on"]) for w in said["shows"]]
    assert ways == [(False, True), (False, True), (True, True), (True, False), (True, False)]


@pytest.fixture
def student(tmp_path):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        yield web, tmp_path, sub


def test_where_there_is_a_bar_there_is_a_swipe_and_nowhere_else(student):
    web, store, sub = student
    root = f"/p/{sub.token}"
    for path in ("/timetable", "/week?new=1"):  # setting up: one way forward and nothing else
        page = web.get(root + path).text
        assert 'class="tabbar"' not in page and not ASKED.search(page), path
    service.save_subscription(store, service.finish_first_run(sub))
    for path in ("", "/week", "/focus", "/community", "/you", "/you/activities", "/you/days", "/courses"):
        page = web.get(root + path).text
        assert 'class="tabbar"' in page and len(ASKED.findall(page)) == 1, path
    assert not ASKED.search(web.get("/").text)
    assert '/swipe.js",' in web.get("/sw.js").text  # there with no network too
    # A page a finger is moving is not loaded again under it, nor on its way to the next (fresh.js).
    assert '"swipe" in root.dataset) return true;' in web.get("/static/fresh.js").text
    # While a session runs its page is the place it is spent in: no bar, and nothing to swipe away.
    web.post(f"{root}/focus/start", data={"course": "Algebra 3", "goal": "45", "scene": "forest"})
    running = web.get(f"{root}/focus").text
    assert "is-live" in running and not ASKED.search(running)


def test_the_pages_lie_in_the_bars_order_with_yous_three_at_its_end(student):
    web, store, sub = student
    service.save_subscription(store, service.finish_first_run(sub))
    root = f"/p/{sub.token}"
    page = web.get(f"{root}/you").text
    bar = page.split('<nav class="tabbar"', 1)[1].split("</nav>", 1)[0]
    places = re.findall(r'<a href="([^"]*)"', bar)
    assert places == [root, f"{root}/week", f"{root}/focus", f"{root}/community", f"{root}/you"]
    yours = page.split("you-tabs", 1)[1].split("</nav>", 1)[0]
    assert re.findall(r'<a href="([^"]*)"', yours) == [
        f"{root}/{x}" for x in ("you", "you/activities", "you/days")
    ]
    # On Focus's own page its place in the bar is the button that starts, not a link: swipe.js names it.
    focus = web.get(f"{root}/focus").text.split('<nav class="tabbar"', 1)[1].split("</nav>", 1)[0]
    assert len(re.findall(r'<a href="|<button type="submit"', focus)) == 5 and "is-go" in focus
    assert "tab.pathname || `${plan}/focus`" in (STATIC / "swipe.js").read_text(encoding="utf-8")


def test_the_place_of_a_running_session_is_what_comes_in(student):
    """The copy of Focus a phone has kept is of before the session began: the bar says where it is spent."""
    web, store, sub = student
    service.save_subscription(store, service.finish_first_run(sub))
    root = f"/p/{sub.token}"
    web.post(f"{root}/focus/start", data={"course": "Algebra 3", "goal": "45", "scene": "forest"})
    shown = re.search(r'id="live-scene" data-scene="([^"]*)"', web.get(f"{root}/focus").text).group(1)
    told = service.focus_now(service.load_subscription(store, sub.token), NOW)
    assert shown == told["scene"]
    assert f'data-scene="{shown}"' in re.search(
        r'class="tab-focus is-running"[^>]*>', web.get(root).text
    ).group(0)


def test_the_calendar_beside_is_drawn_from_its_own_days():
    """Two calendars in one page: the picture coming in takes its days, and the hour it was kept at, from the
    page it is part of, and listens to nothing."""
    calendar = (STATIC / "calendar.js").read_text(encoding="utf-8")
    assert (
        '(this.picture ? this.root.closest(".plan") : document).querySelector("#calendar-days")' in calendar
    )
    assert 'this.root.closest("[data-kept]")?.dataset.kept' in calendar
    before, after = calendar.split("if (picture) return;", 1)
    built = before.split("constructor(", 1)[1]
    assert "addEventListener" not in built and "setInterval" not in built
    assert "addEventListener" in after
