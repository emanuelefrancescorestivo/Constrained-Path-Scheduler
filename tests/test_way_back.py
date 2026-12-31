"""
The way back (AUDIT 337). The owner: "a volte faccio «indietro» da una pagina come «la scienza dietro» e mi
torna a oggi" ("sometimes I go back from a page like «the science behind it» and it takes me to Today").

What must hold: the arrow at a page's head leads to the page one came from, by that page's name; two pages
that link to each other do not send one back and forth for ever; a page left by sending its form is not gone
back to; without a page before it, the arrow leads where its template says, in the same branch of the menu
(tests/test_pages_speak.py, which opens every page).
"""

from __future__ import annotations

import json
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

WALKS = """
import { short, walked } from %s;
// A walk: the pages in order, "+" for one with an arrow, "!" for one left by its form or over.
const page = (said) => {
  const at = said.replace(/[+!]/g, "");
  return { at, query: "", name: at, arrow: said.includes("+"), over: said.includes("!") };
};
const walk = (...steps) => steps.reduce((trail, said) => walked(trail, page(said)), []).map((p) => p.at);
console.log(JSON.stringify({
  science: walk("today", "you", "+science", "+how"),
  back: walk("you", "+science", "+how", "+science"),
  round: walk("community", "+post", "+ada", "+post", "+ada", "+post"),
  place: walk("you", "+science", "today", "+science"),
  written: walk("you", "+methods", "+!write", "+method"),
  refused: walk("you", "+methods", "+!write", "+write", "+method"),
  over: walk("today", "+!review", "+cards"),
  sent: walk("!today", "+course"),
  same: walk("courses", "+algebra", "+sky", "sky", "+sky"),
  many: walk("you", ...Array.from({ length: 30 }, (_, i) => `+p${i}`)).length,
  alone: walk("+science"),
  names: ["Today", "Introduction to the theory of measure", `Mécanique ${"🙂".repeat(20)}`].map(short),
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_the_trail_is_the_way_one_came():
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", WALKS % json.dumps((STATIC / "trail.js").as_uri())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    said = json.loads(ran.stdout)
    assert said["science"] == ["you", "science", "how"]  # each arrow leads to the one before
    assert said["back"] == ["you", "science"]
    assert said["round"] == ["community", "post"]  # not back and forth between two that link to each other
    assert said["place"] == ["today", "science"]  # a page with no arrow starts it again
    assert said["written"] == ["you", "methods", "method"]  # not back to the form just sent
    assert said["refused"] == ["you", "methods", "write", "method"]  # shown again, then left by a link
    assert said["over"] == ["today", "cards"]
    assert said["sent"] == ["today", "course"]  # a place is gone back to, whatever was sent from it
    assert said["same"] == ["courses", "algebra", "sky"]  # the map while it is decorated has its own arrow
    assert said["many"] == 12 and said["alone"] == ["science"]
    today, measure, mechanics = said["names"]
    assert today == "Today" and measure == "Introduction to the theory…"
    assert mechanics == "Mécanique " + "🙂" * 17 + "…"  # cut between letters, never inside one


def test_every_page_of_a_plan_and_no_other_asks_for_it(tmp_path):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(tmp_path, service.finish_first_run(sub))
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert "trail.js" in web.get(f"/p/{sub.token}/science").text
        assert "trail.js" not in web.get("/science").text  # its arrow leads to the front page
        # A plan's address is not what the tab keeps: the paths after it are.
        script = web.get("/static/trail.js").text
        assert "location.pathname.slice(root.length)" in script and "localStorage" not in script
        assert '/trail.js",' in web.get("/sw.js").text  # there with no network too
