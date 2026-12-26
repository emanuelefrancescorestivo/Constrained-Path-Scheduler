"""
A look drawn each time the app is opened (DECISIONS.md D338; the owner, 2026-12-25: themes and colours are
many and change at once, so let "random" be a choice, light or dark, colour and kind, "every time you open
the app").

What must hold. It is one more choice in Appearance's first row. The draw is the device's: the page carries
what there is to draw from, every theme and every accent the app has, and a script that runs before anything
is painted; the page itself is the same whatever is drawn, so a phone still shows its own copy at once
(D325). A look that pleases is kept with one tap, and a tap on a theme or a colour settles on the look shown
with that in it. Which opening counts, and that nothing changes under a student's hands, is played out in
`surprise_scenes.mjs`. That every accent reads on every theme is `test_palette.py`'s.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app, sky
from cps.web.app import page_name
from tests.test_palette import NOW, _accent, _plan, _theme

SCENES = Path(__file__).with_name("surprise_scenes.mjs")
WEB = Path(__file__).resolve().parents[1] / "src" / "cps" / "web"
ACCENTS = [name for name, _word in service.ACCENTS]


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


@pytest.fixture
def plan(web, tmp_path):
    """A plan with flat themes of its own, whose looks are drawn."""
    token = _plan(tmp_path).token
    for part, value in (("light", "paper"), ("dark", "graphite"), ("accent", "teal")):
        web.post(f"/p/{token}/palette", data={"part": part, "value": value})
    answer = web.post(f"/p/{token}/appearance", data={"theme": "surprise"}, follow_redirects=False)
    assert answer.status_code == 303 and answer.headers["location"].endswith("#appearance")
    return token


def _now(tmp_path, token: str) -> tuple[str, dict[str, str]]:
    stored = service.load_subscription(tmp_path, token)
    return service.theme_of(stored), service.palette_of(stored)


def _looks(page: str) -> dict:
    return json.loads(re.search(r"data-looks='([^']*)'", page).group(1))


def test_a_page_brings_every_look_there_is_and_the_script_before_the_paint(web, tmp_path):
    token = _plan(tmp_path).token
    assert "surprise.js" not in web.get(f"/p/{token}").text  # nobody else pays for it
    web.post(f"/p/{token}/palette", data={"part": "light", "value": "paper"})
    web.post(f"/p/{token}/palette", data={"part": "dark", "value": "calm"})
    assert "/skies.css" not in web.get(f"/p/{token}").text
    web.post(f"/p/{token}/appearance", data={"theme": "surprise"})
    for place in ("", "/week", "/you", "/settings/look", "/focus"):
        page = web.get(f"/p/{token}{place}").text
        script = re.search(r"<script[^>]*surprise\.js[^>]*>", page)
        assert script and "module" not in script[0] and "defer" not in script[0], place
        # After what it changes in the head, before the style sheets that paint with it.
        head = page[: page.index("</head>")]
        assert head.rindex("<meta") < head.index("data-looks") < head.index('rel="stylesheet"')
        assert head.rindex("data-live-icon") < head.index("data-looks")
        root = re.search(r"<html[^>]*>", page)[0]
        assert "data-theme=" not in root and "data-hour=" in root and "/skies.css" in page  # a sky may come
    looks = _looks(page)
    assert set(looks["light"]) == {k for k, _n, _l in service.LIGHT_THEMES}
    assert set(looks["dark"]) == {k for k, _n, _l in service.DARK_THEMES}
    assert looks["accents"] == ACCENTS and set(looks["same"]) == set(service.OWN_ACCENT)
    assert looks["own"] == service.THEME_COLOUR  # for the app's icon (D339), whose colour is the drawn look's
    assert "data-icon-light" not in page and "data-icon-dark" not in page
    # Each with the colour the page would have asked the phone for, chosen by hand (D315).
    web.post(f"/p/{token}/appearance", data={"theme": "dark"})
    for theme in ("evening", "graphite", "starnight"):
        web.post(f"/p/{token}/palette", data={"part": "dark", "value": theme})
        asked = re.search(r'name="theme-color" content="([^"]+)"', web.get(f"/p/{token}").text).group(1)
        assert asked == looks["dark"][theme], theme


def test_the_page_is_the_same_whatever_is_drawn(web, plan):
    page = web.get(f"/p/{plan}")
    assert page.headers["X-Page"]  # a phone may keep it, and show it in the next look
    later = page.text.replace(_looks(page.text)["light"]["spark"], "#123456")
    assert later != page.text and page_name(later) == page_name(page.text)


def test_appearance_offers_it_beside_automatic_light_and_dark(web, plan):
    page = unescape(web.get(f"/p/{plan}/settings/look").text)
    row = page[page.index('action="/p/' + plan + '/appearance"') :]
    row = row[: row.index("</form>")]
    assert re.findall(r'value="(\w+)"', row) == ["auto", "light", "dark", "surprise"]
    assert re.search(r'value="surprise"[^>]*aria-pressed="true">Surprise me<', row)
    many = (len(service.LIGHT_THEMES) + len(service.DARK_THEMES)) * len(ACCENTS) - len(service.OWN_ACCENT)
    assert many == 139 and f"another look each time you open it: {many} of them, light and dark" in page
    # D349: another one is drawn on two small reels, its theme's and its colour's; only for whoever draws.
    assert re.findall(r'data-reel="(\w+)"', page) == ["theme", "accent"]
    # None of the student's own is shown as the one in use: the script says which is.
    swatches = page[page.index('id="themes"') : page.index('id="next-step"')]
    assert 'aria-pressed="true"' not in swatches
    assert re.search(r"<div[^>]*data-drawn-look hidden>", page) and page.count('name="drawn"') == 4
    # Settings' list says it, and no themes that would not be the ones seen.
    listed = unescape(web.get(f"/p/{plan}/settings").text)
    assert "Surprise me" in listed and "Graphite" not in listed
    for other in ("auto", "light"):
        web.post(f"/p/{plan}/appearance", data={"theme": other})
        page = web.get(f"/p/{plan}/settings/look").text
        assert "data-drawn-look" not in page and 'name="drawn"' not in page and "surprise.js" not in page


def test_only_appearance_s_button_draws_another(web, plan):
    """AUDIT 301: the script listens to the whole page, and the round of Fill the gap had the same name in it:
    each answer was another look. The name is one button's, on one page."""
    script = (WEB / "static" / "surprise.js").read_text("utf-8")
    heard = re.findall(r"closest\?\.\([\"']\[([\w-]+)\]", script)
    assert heard == ["data-draw-look"]
    named = re.compile(rf"\b{heard[0]}\b")
    carry = {p.name: len(named.findall(p.read_text("utf-8"))) for p in (WEB / "templates").glob("*.html")}
    assert {name: n for name, n in carry.items() if n} == {"_set_look.html": 1}
    page = web.get(f"/p/{plan}/settings/look").text
    assert re.search(rf"<button[^>]* {heard[0]}>Draw another<", page)


def test_a_look_that_pleases_is_kept_with_one_tap(web, plan, tmp_path):
    for wrong in ("dark paper rose", "auto dim rose", "dark dim red", "dark dim", "dark dim rose blue", ""):
        assert web.post(f"/p/{plan}/look/keep", data={"drawn": wrong}).status_code == 400, wrong
    assert _now(tmp_path, plan) == ("surprise", {"light": "paper", "dark": "graphite", "accent": "teal"})
    kept = web.post(f"/p/{plan}/look/keep", data={"drawn": "dark dim rose"}, follow_redirects=False)
    assert kept.status_code == 303 and kept.headers["location"].endswith("?saved=theme#appearance")
    assert _now(tmp_path, plan) == ("dark", {"light": "paper", "dark": "dim", "accent": "rose"})
    page = web.get(f"/p/{plan}").text
    assert 'data-theme="dark"' in page and 'data-dark="dim"' in page and "surprise.js" not in page


@pytest.mark.parametrize(
    "drawn, part, value, then",
    [
        # The look shown, with the colour or the theme tapped in its place.
        ("dark dim rose", "accent", "blue", ("dark", {"light": "paper", "dark": "dim", "accent": "blue"})),
        ("dark dim rose", "dark", "calm", ("dark", {"light": "paper", "dark": "calm", "accent": "rose"})),
        # A light theme tapped in a dark look shows, instead of waiting for a light one.
        (
            "dark dim rose",
            "light",
            "star",
            ("light", {"light": "star", "dark": "dim", "accent": "rose"}),
        ),
        # Without the script nothing was drawn: the student's own look, with that in it.
        ("", "accent", "blue", ("auto", {"light": "paper", "dark": "graphite", "accent": "blue"})),
        ("", "dark", "calm", ("dark", {"light": "paper", "dark": "calm", "accent": "teal"})),
    ],
)
def test_a_tap_on_a_swatch_settles_on_what_is_shown(web, plan, tmp_path, drawn, part, value, then):
    answer = web.post(f"/p/{plan}/palette", data={"part": part, "value": value, "drawn": drawn})
    assert answer.status_code == 200 and _now(tmp_path, plan) == then


def test_the_star_look_ends_the_draw_and_follows_the_device(web, plan, tmp_path):
    web.post(f"/p/{plan}/palette/preset", data={"preset": "star"})
    assert _now(tmp_path, plan) == ("auto", {"light": "star", "dark": "starnight", "accent": "auto"})


def test_a_look_under_two_names_is_drawn_and_counted_once():
    """Five of the hundred and sixty are the same as another, pixel by pixel: a theme whose own accent is
    one of the others'. The sky's and the night's own moves with the hour."""
    own = {}
    for kind, themes in (("light", service.LIGHT_THEMES), ("dark", service.DARK_THEMES)):
        for theme, _name, _line in themes:
            if theme in ("sky", "night"):
                continue
            colour = _theme(kind, theme)["accent"]
            for accent in ACCENTS[:1] + ACCENTS[2:]:  # all but "auto", the theme's own
                if _accent(accent, kind)["accent"] == colour:
                    own[theme] = accent
    assert own == service.OWN_ACCENT


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
@pytest.mark.parametrize("step", [None, 150])
def test_the_draw_comes_at_each_opening_and_never_under_a_student_s_hands(step):
    names = {"accents": ACCENTS, "same": list(service.OWN_ACCENT), "own": service.THEME_COLOUR}
    looks = json.dumps({**sky.looks(step), **names})
    done = subprocess.run(
        ["node", str(SCENES), looks], capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "139 looks" in done.stdout
