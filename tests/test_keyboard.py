"""
The phone's bar and its keyboard (AUDIT 311). Since iOS 26 an iPhone may keep the keyboard's height off the
screen once it has closed, and what is fixed at the bottom stands that much too high. What must hold: the bar
is moved by what the numbers say is missing, never for a browser's own bars, and each page with it has the
script.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static"
WHOLE, KEYBOARD, GAP = 852, 336, 12
# (the bar's lower edge, the part in view: its top and height, the whole height) -> how far down to move it
CASES = {
    "all is well": ((WHOLE - GAP, 0, WHOLE, WHOLE), 0),
    "the part in view slid by a keyboard": ((WHOLE - GAP, KEYBOARD, WHOLE - KEYBOARD, WHOLE), KEYBOARD),
    "slid part of the way, as the page scrolls": ((WHOLE - GAP, 100, WHOLE - KEYBOARD, WHOLE), 100),
    "the window itself left short": ((WHOLE - KEYBOARD - GAP, 0, WHOLE - KEYBOARD, WHOLE), KEYBOARD),
    "a browser's own bar coming and going": ((WHOLE - 80 - GAP, 0, WHOLE - 80, WHOLE), 0),
    "a page pulled past its end": ((WHOLE - GAP, 40, WHOLE, WHOLE), 0),
}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_bar_is_moved_by_what_is_missing_and_only_then():
    run = (
        "globalThis.window = globalThis; globalThis.matchMedia = () => ({ matches: false });"
        "globalThis.document = { documentElement: {}, querySelector: () => null };"
        f"const {{ stranded }} = await import({json.dumps((STATIC / 'keyboard.js').as_uri())});"
        f"const cases = {json.dumps([given for given, _down in CASES.values()])};"
        f"const down = ([edge, top, tall, whole]) => stranded({{ edge, gap: {GAP}, top, tall, whole }});"
        "console.log(JSON.stringify(cases.map(down)));"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", run],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert dict(zip(CASES, json.loads(done.stdout), strict=True)) == {
        k: down for k, (_g, down) in CASES.items()
    }


def test_every_page_with_the_bar_has_the_script_and_the_bar_its_rules(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps import service
    from cps.web import Config, create_app

    now = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", date(2026, 12, 1), familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(STATIC.parents[3] / "examples" / "sample-semester.ics").read_bytes(),
        now=now,
    )
    service.save_subscription(tmp_path, service.finish_first_run(sub))
    config = Config(store=tmp_path, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        for where in ("", "/settings/look", "/todo"):
            page = web.get(f"/p/{sub.token}{where}").text
            assert 'class="tabbar"' in page and "keyboard.js" in page, where
        assert "keyboard.js" not in web.get("/").text
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".tabbar { translate: 0 var(--bar-down, 0px); }" in css
    assert ":root[data-typing] .tabbar { visibility: hidden; }" in css
