"""
Calm glass (DECISIONS.md D132): the glass is tinted unless the student chooses
See-through, and nothing on the app's own pages moves as a page scrolls; only the
explaining pages keep their scenes, and only with motion on. Movement tied to scrolling
is what brings on dizziness and nausea (WCAG 2.3.3).
"""

from __future__ import annotations

import re
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "src/cps/web/static/style.css").read_text(encoding="utf-8")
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
    # AUDIT 182: in the page's first 28 px the sidebar's head went from sky blue to grey at once.
    ranges = {sel: re.search(r"animation-range\s*:\s*([^;]+)", body) for sel, body in _rules()}
    assert ranges[":root body[data-sky] .topbar"].group(1).strip() == "0 96px"
    assert ranges[":root body[data-sky].has-sidebar > .topbar"].group(1).strip() == "0 240px"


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
