"""
The app's own files as they are sent (DECISIONS.md D279). What must hold: the stylesheet is sent without
its comments and spare spaces, and with every rule as written: the same characters in the same order,
white space aside, strings untouched, a space that is a combinator kept; it is what the pages name, kept
for a year under its version; and the calendar's script is fetched only where there is a calendar.
"""

from __future__ import annotations

import gzip
import re
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps.web import Config, create_app
from cps.web.assets import minify_css

WEB = Path(__file__).resolve().parent.parent / "src" / "cps" / "web"


def _no_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.S)


def test_minifying_keeps_every_rule_as_written():
    assert (
        minify_css(".a :hover , .b>c { color : red ; }\n/* gone */ .d{x:y}")
        == ".a :hover , .b>c{color : red}.d{x:y}"
    )
    assert minify_css('a::after { content: "  /* kept */  "; }') == 'a::after{content: "  /* kept */  "}'
    assert minify_css(".x { width: calc(100% - 2px); }") == ".x{width: calc(100% - 2px)}"
    css = (WEB / "static" / "style.css").read_text(encoding="utf-8")
    sent = minify_css(css)
    assert re.sub(r"\s", "", _no_comments(css)).replace(";}", "}") == re.sub(r"\s", "", sent).replace(
        ";}", "}"
    )
    assert "/*" not in sent and len(sent) < 0.85 * len(css)
    assert len(gzip.compress(sent.encode(), 6)) < 0.75 * len(gzip.compress(css.encode(), 6))


def test_the_pages_get_the_lean_stylesheet_and_today_no_calendar_script():
    with TestClient(create_app(Config(store=tempfile.mkdtemp(), background=False, sweep_every=None))) as web:
        page = web.get("/").text
        named = re.search(r'href="(/static/v/[0-9a-f]+/style\.css)"', page).group(1)
        sent = web.get(named)
        assert sent.headers["content-type"].startswith("text/css")
        assert "immutable" in sent.headers["cache-control"] and "/*" not in sent.text
    script = (WEB / "static" / "app.js").read_text(encoding="utf-8")
    assert 'import { Calendar } from "./calendar.js"' not in script
    assert 'board ? (await import("./calendar.js")).Calendar : null' in script
