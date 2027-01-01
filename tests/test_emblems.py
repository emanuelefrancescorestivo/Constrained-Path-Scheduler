"""D403: what a student has reached, drawn as the sky has it. A level has as many stars as its number, where
the sky has them; a league's body is a file that loads nothing, with an outline for before it is reached.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

from cps import crests, service

pytest.importorskip("fastapi")
from cps.web import emblems, icons


@pytest.mark.parametrize("number", range(1, 9))
def test_a_level_has_as_many_stars_as_its_number(number):
    drawn = emblems.level(number)
    assert len(drawn["stars"]) == number
    for star in drawn["stars"]:
        x, y, r = (float(star[k]) for k in ("x", "y", "r"))
        assert r <= x <= emblems.SIDE - r and r <= y <= emblems.SIDE - r
    # Every star is on a thread, but for the one that has nobody to be joined to.
    _stars, pairs = emblems.LEVELS[number - 1]
    assert len(drawn["threads"]) == len(pairs)
    assert {k for pair in pairs for k in pair} == (set(range(number)) if number > 1 else set())
    assert any(star["ray"] for star in drawn["stars"])


def test_above_the_eighth_level_orion_stays_and_the_number_grows():
    assert len(crests.LEVEL_NAMES) == len(emblems.LEVELS)
    assert emblems.level(9) == emblems.level(8) == emblems.level(40) and len(emblems.level(40)["stars"]) == 8
    assert emblems.level(0) == emblems.level(1)


def test_the_stars_are_where_the_sky_has_them():
    """Checked against what anyone can see: in the Big Dipper, the line from Merak to Dubhe leads to the Pole
    Star; Orion's belt is three stars in a row, and his shoulders are over his feet; Cassiopeia is a W."""
    (dubhe, merak, *_), _pairs = emblems.LEVELS[6]
    (pole,), _none = emblems.LEVELS[0]

    def place(star):
        ra, dec = math.radians(star[0] * 15), math.radians(star[1])
        return (math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec))

    def apart(a, b):
        return math.degrees(math.acos(sum(p * q for p, q in zip(place(a), place(b), strict=True))))

    assert 5.2 < apart(merak, dubhe) < 5.6  # the Pointers, a little over five degrees
    assert 5 < apart(dubhe, pole) / apart(merak, dubhe) < 5.6  # and five times as far again, the Pole Star
    belt = [emblems.LEVELS[7][0][k] for k in (2, 3, 4)]
    assert apart(belt[0], belt[2]) == pytest.approx(
        apart(belt[0], belt[1]) + apart(belt[1], belt[2]), abs=0.05
    )
    at = [(float(s["x"]), float(s["y"])) for s in emblems.level(8)["stars"]]
    assert max(at[0][1], at[1][1]) < min(at[5][1], at[6][1])  # Betelgeuse and Bellatrix over Saiph and Rigel
    assert at[0][0] < at[1][0]  # east on the left, as one sees it looking up
    w = [float(s["y"]) for s in emblems.level(5)["stars"]]
    turns = [(b - a) * (c - b) < 0 for a, b, c in zip(w, w[1:], w[2:], strict=False)]
    assert turns == [True, True, True]


def test_every_league_has_a_body_that_loads_nothing_and_an_outline():
    assert [key for key, _name in service.league_ladder()] == list(crests.LEAGUES)
    for league in crests.LEAGUES:
        text = (emblems.BODIES / f"{league}.svg").read_text(encoding="utf-8")
        ElementTree.fromstring(text)
        assert not re.search(
            r"<(?:image|script|style|foreignObject)|https?://(?!www\.w3\.org/2000/svg)", text
        )
        assert len(text) < 12_000  # a page shows it many times; a phone keeps it
        ids = set(re.findall(r'id="(\w+)"', text))
        assert set(re.findall(r"url\(#(\w+)\)", text)) <= ids, league
        ElementTree.fromstring(f"<svg>{emblems.outline(league)}</svg>")
        assert str(emblems.body(league)) in text


def test_a_star_is_as_wide_as_asked():
    assert emblems.star(6) == "M0 -6Q0.6 -0.6 6 0Q0.6 0.6 0 6Q-0.6 0.6 -6 0Q-0.6 -0.6 0 -6Z"


def test_every_decoration_of_the_sky_is_a_file_that_loads_nothing():
    """D231: what a student may put in their sky, drawn round its middle, lit as the leagues' bodies."""
    folder = emblems.BODIES.parent / "decor"
    assert {p.stem for p in folder.iterdir()} == {key for key, _name, _level in service.SKY_DECORATIONS}
    for file in folder.iterdir():
        text = file.read_text(encoding="utf-8")
        drawing = ElementTree.fromstring(text)
        assert drawing.get("viewBox") == "-34 -34 68 68", file.name
        assert not re.search(
            r"<(?:image|script|style|foreignObject)|https?://(?!www\.w3\.org/2000/svg)", text
        )
        assert len(text) < 2_500, file.name
        assert set(re.findall(r"url\(#(\w+)\)", text)) <= set(re.findall(r'id="(\w+)"', text)), file.name


def _lens(badge, **how) -> str:
    """`badge_lens` of _crest.html, drawn on its own."""
    from jinja2 import Environment, FileSystemLoader

    pages = Path(emblems.__file__).parent / "templates"
    env = Environment(loader=FileSystemLoader(pages), autoescape=True)
    env.globals.update(emblems=emblems, lucide=icons.icon, asset=str, _=str, _n=str)
    env.filters["hours"] = str
    return str(env.get_template("_crest.html").module.badge_lens(badge, **how))


def test_a_badge_says_its_group_round_it_and_its_tier_in_lit_satellites():
    """Earned, a lens of glass with as many satellites lit as its tier; still to earn, its outline with an arc
    for how far it is, and nothing lit; a rare one has its corona and no satellites."""
    family = next(f for f in crests.FAMILIES if f.key == "streak")
    for tier in range(5):
        drawn = _lens(service._badge_look(family, tier), percent=40)
        assert drawn.count('class="bd-sat') == 4 and drawn.count("is-on") == tier
        assert ("is-lit" in drawn) == (tier > 0) == ("bd-off" not in drawn) == ("bd-way" not in drawn)
        assert str(emblems.RINGS["habit"]) in drawn
    for got in (0, 1):
        drawn = _lens(service._badge_look(crests.RARES[0], got))
        assert "bd-sat" not in drawn and str(emblems.RINGS[""]) in drawn and ("is-lit" in drawn) == bool(got)
    assert len({str(ring) for ring in emblems.RINGS.values()}) == len(crests.GROUPS) + 1


def test_what_is_earned_lights_up_and_nothing_falls():
    """D403: a few stars round what was earned, for a second and a half, and none where motion is reduced. No
    paper bits anywhere: the word is left in one comment, which says what was there before."""
    static = emblems.BODIES.parent
    motion = (static / "motion.js").read_text(encoding="utf-8")
    light = motion[motion.index("export function celebrate(node) {") :]
    assert light.split("\n")[1].strip().startswith("if (still()")
    assert "canvas" not in motion and 'class: "lit-sky"' in motion
    for script in static.glob("*.js"):
        assert not re.search(r"\bconfetti\(", script.read_text(encoding="utf-8")), script.name
    css = (static / "style.css").read_text(encoding="utf-8")
    assert ".confetti" not in css and ".gift-bit" not in css and ".lit-sky" in css


@pytest.mark.parametrize("minutes", [(10, 15, 20, 5), (30, 10), (59, 1), (1, 1, 118), (25, 5, 25, 5, 60)])
def test_a_methods_ring_has_an_arc_as_long_as_each_steps_minutes(minutes):
    """Phase 7: clockwise from the star at the top, each arc where the one before ends, with the same air
    between any two and never over the next."""

    def turn(x: str, y: str) -> float:
        return (math.degrees(math.atan2(float(y) - 60, float(x) - 60)) + 90) % 360

    drawn = emblems.ring(minutes)
    assert len(drawn["arcs"]) == len(minutes) and drawn["star"].startswith("M60 6.5")
    at = 0.0
    for one, d in zip(minutes, drawn["arcs"], strict=True):
        sweep = 360 * one / sum(minutes)
        x1, y1, large, x2, y2 = re.fullmatch(r"M(\S+) (\S+)A45 45 0 ([01]) 1 (\S+) (\S+)", d).groups()
        start, end = turn(x1, y1), turn(x2, y2)
        air = min(5.5, 0.45 * sweep)
        assert start == pytest.approx(at + air, abs=0.2) and end == pytest.approx(at + sweep - air, abs=0.2)
        assert int(large) == (end - start > 180)
        at += sweep
    assert emblems.ring(()) == {"arcs": [], "star": drawn["star"]}
