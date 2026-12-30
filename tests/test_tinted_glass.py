"""
Calm glass (DECISIONS.md D132): the glass is tinted unless the student chooses
See-through, and nothing on the app's own pages moves as a page scrolls; only the
explaining pages keep their scenes, and only with motion on. Movement tied to scrolling
is what brings on dizziness and nausea (WCAG 2.3.3).
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "src/cps/web/static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
PLAIN = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
# The explaining pages' figures and scenes (D109, D112, D113), and the front page's
# story, which explains the app as it is scrolled (D188): the only things that may
# follow the scroll, each under :root:not([data-motion="reduce"]).
EXPLAINING = (".scroll-fig", ".code-", ".science-block", ".sci-figure", ".landing-")


def _rules() -> list[tuple[str, str]]:
    """Every innermost rule of the style sheet: its selector and its declarations."""
    return [(" ".join(sel.split()), body) for sel, body in re.findall(r"([^{}]*)\{([^{}]*)\}", PLAIN)]


def test_only_the_explaining_pages_move_with_the_scroll():
    tied = [sel for sel, body in _rules() if re.search(r"(animation|view)-timeline\s*:\s*(?!none)", body)]
    assert tied
    for selector in tied:
        if selector.endswith(".topbar"):
            # The top bar's colour comes in as the page scrolls under it (D37), over a sky too
            # (D255): a colour, its glass, nothing that moves.
            for name in ("bar-solid", "bar-over-sky"):
                frames = re.search(rf"@keyframes {name}\s*\{{(.*?)\}}\s*\}}", PLAIN, flags=re.S).group(1)
                assert "transform" not in frames and "translate" not in frames, name
            continue
        assert any(name in selector for name in EXPLAINING), selector
        assert ':root:not([data-motion="reduce"])' in selector, selector


def test_over_a_sky_the_bar_turns_as_the_sky_scrolls_away():
    # AUDIT 182: in the page's first 28 px the bar went from sky blue to grey at once.
    rules = dict(_rules())
    assert "animation-range: 0 96px;" in rules[":root body[data-sky] .topbar"]
    # Beside the pages of a plan it is the sidebar's head, one pane with it at every height of the page
    # (AUDIT 330): nothing to follow the scroll with, and no edge between the two.
    assert rules[":root body[data-sky].has-sidebar > .topbar"].strip() == "animation: none;"
    assert "background: var(--glass-bar);" in rules["body[data-sky].has-sidebar :is(.topbar, .sidebar)"]
    assert "body[data-sky]:not(.has-sidebar) .topbar" in (STATIC / "motion.js").read_text(encoding="utf-8")


def test_pages_fade_into_each_other_without_moving():
    frames = re.search(r"@keyframes vt-in\s*\{([^}]*)\}", PLAIN).group(1)
    assert "opacity" in frames and "transform" not in frames and "translate" not in frames


def _shares(block: str) -> dict[str, float]:
    """How much of its look's own card colour each part of the glass is (D394)."""
    return {name: float(share) / 100 for name, share in re.findall(r"--g-([a-z]+): ([\d.]+)%;", block)}


def test_the_glass_is_tinted_unless_see_through_is_chosen():
    blocks = {sel: _shares(body) for sel, body in _rules() if "--g-bar:" in body}
    root, by_device, chosen = ":root", ':root:not([data-theme="light"])', ':root[data-theme="dark"]'
    # What a page scrolls under barely shows through a bar, a sheet or the calendar's own head: clear glass
    # there made the owner nauseous (D132). Under a pane nothing scrolls, only the look's still lights.
    for sel in (root, by_device, chosen):
        shares = blocks.pop(sel)
        assert shares["bar"] >= 0.74 and shares["sheet"] >= 0.86 and shares["head"] >= 0.95, (sel, shares)
        assert shares["top"] >= 0.74 and shares["low"] >= 0.5, (sel, shares)
    # D73's clear glass is still there, for those who choose See-through; Solid and High contrast have none.
    assert blocks.pop(':root[data-glass="clear"]')["top"] < 0.6
    solid = [shares for sel, shares in blocks.items() if 'data-glass="solid"' in sel or '"contrast"' in sel]
    assert len(solid) == len(blocks) == 3
    assert all(shares[k] == 1 for shares in solid for k in ("top", "low", "bar", "sheet", "board", "head"))


def test_only_what_a_page_scrolls_under_blurs_it():
    """D93, AUDIT 188: a blur behind every card is work on every frame, and Safari left words unpainted under
    one. A pane has nothing sharp behind it (D394), so only the bars and what opens over a page blur."""
    blurs = [sel for sel, body in _rules() if re.search(r"backdrop-filter:(?!\s*none)", body)]
    assert blurs
    panes = re.compile(
        r"\.(card|stat|tile|crest-tile|sheet-group|cards-due|nx|ev|board|sidebar)\b(?!-)|fieldset"
    )
    over_a_sky = [sel for sel in blurs if "data-sky" in sel]
    assert over_a_sky and not [sel for sel in over_a_sky if panes.search(sel)], over_a_sky


def test_the_glass_costs_a_device_little():
    """AUDIT 330 (the owner: "the app is considerably slower"): the look's lights drifted behind the whole
    page for six seconds after every touch, and each pane was painted again at every step of the mouse. What
    is as large as the screen holds still and lets nothing through, a pane is one flat colour with light at
    two of its corners and one soft shadow, and
    the light a touch leaves is put there and goes out by the compositor alone."""
    sheet = next(body for sel, body in _rules() if sel == "body[data-sky]::after" and "--lit" in body)
    assert "inset: 0;" in sheet and sheet.rstrip().endswith("var(--bg);")
    sky = [(sel, body) for sel, body in _rules() if re.search(r"body\[data-sky\][^,]*::(before|after)", sel)]
    assert sky and not [sel for sel, body in sky if re.search(r"(animation|transition)\s*:(?!\s*none)", body)]
    pane, light = (re.search(rf"--{name}: ([^;]+);", PLAIN).group(1) for name in ("pane", "pane-light"))
    assert pane == "var(--sheen), var(--glass-bottom)" and len(re.split(r",\s*(?![^()]*\))", light)) == 3
    sheens = re.findall(r"--sheen: ([^;]+);", PLAIN)
    assert len(sheens) == 3  # by day, and by night twice
    for sheen in sheens:  # two corners, neither taller than a hand's width
        assert [int(h) for h in re.findall(r"/ \d+% (\d+)px no-repeat", sheen)] == [116, 84]
    drops = re.findall(r"--glass-drop: ([^;]+);", PLAIN)
    assert len(drops) == 3 and not [d for d in drops if re.search(r"\),", d)]
    beam = dict(_rules())[".beam"]
    assert "transition: opacity" in beam and "z-index: -1;" in beam
    script = (STATIC / "motion.js").read_text(encoding="utf-8")
    follow = script[script.index("// D394: light gathers behind the glass") :]
    assert "beam.style.transform = " in follow and "setProperty(" not in follow
    assert "pointerdown" in follow and "pointermove" not in follow  # not for as long as the mouse moves


def test_turned_off_the_glass_leaves_nothing_to_draw():
    """The owner, 2026-12-30: "the user can turn on and off the liquid glass remember". Off is flat cards on
    the page's own colour: no lights behind it, no light under the finger, no sheen, no blur."""
    rules, off = dict(_rules()), ':root[data-glass="solid"]'
    assert rules[f"{off} body[data-sky]::after"].strip() == "content: none;"
    assert rules[f"{off} .beam"].strip() == "display: none;"
    shares = next(body for sel, body in _rules() if sel == off and "--g-bar:" in body)
    for name in ("--glass-sheen: none", "--drop-shine: none", "--glass-hi: transparent"):
        assert f"{name};" in shares, name
    assert "backdrop-filter: none !important;" in rules[f"{off} :is(*, *::before, *::after)"]
    # What a device measured of the heavier glass is not held against this one, and turning it on asks again.
    script = (STATIC / "motion.js").read_text(encoding="utf-8")
    assert '"cps-glass-light"' in script and '"cps-glass"' not in script
    assert "localStorage.removeItem(GLASS)" in script


def test_spark_is_of_glass_too():
    """D394 (the owner: "make spark liquid glass too"): his body is one small picture over the drawn one,
    which shows until the picture has come and where the glass is off. No filter: a device would work it out
    again at each frame he moves, on every page."""
    drawing = (STATIC.parent / "templates/_mascot.html").read_text(encoding="utf-8")
    assert "<filter" not in drawing and "filter=" not in drawing
    drawn = drawing.index('fill="url(#{{ uid }}-body)"')
    assert (
        drawn
        < drawing.index("<image href=\"{{ asset('spark-body.webp') }}\"")
        < drawing.index('class="eyes"')
    )
    assert (STATIC / "spark-body.webp").stat().st_size < 12_000
    assert ':root[data-glass="solid"] .mascot image { display: none; }' in PLAIN
