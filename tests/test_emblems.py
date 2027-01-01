"""D403: what a student has reached, drawn as the sky has it. A level has as many stars as its number, where
the sky has them; a league's body is a file that loads nothing, with an outline for before it is reached.
"""

from __future__ import annotations

import math
import re
from xml.etree import ElementTree

import pytest

from cps import crests, service

pytest.importorskip("fastapi")
from cps.web import emblems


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
