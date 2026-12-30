"""
Texts made to be slow, or to make the page fall (AUDIT 328): marks left open, thousands of times.

What must hold. Each reader of a text somebody else can write takes a time that grows with its length and not
with its square or its cube: the texts below took the old rules from half a minute to hours, and take these a
part of a second, so the seconds allowed here say which of the two it is on the slowest machine. A formula of
groups inside groups is drawn as its signs, never as an error on the page of whoever sees it. And what the
rules read in an ordinary text is what they read before.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("fastapi")

from cps import anki, cardmaker, formulas, passages
from cps.web import app as web_app
from cps.web import mathml

SECONDS = 8.0


def _within(read, text: str):
    began = time.perf_counter()
    found = read(text)
    took = time.perf_counter() - began
    assert took < SECONDS, f"{took:.1f} s for {len(text)} characters of {text[:12]!r}"
    return found


@pytest.mark.parametrize("mark", ["\\[", "\\(", "$$ \\[", "\\begin{a}", "\\[ \\]\\[ \\("])
def test_formulas_left_open_are_looked_for_once(mark):
    text = mark * (120_000 // len(mark))
    assert "".join(part for _kind, part in _within(formulas.segments, text)).count("\\") > 1000


@pytest.mark.parametrize("sign", ["(", "[", "(]", "(a)", ")("])
def test_brackets_are_paired_once(sign):
    drawn = _within(mathml.to_mathml, "x_1" + sign * (24_000 // len(sign)))
    assert drawn.count("<mo") >= 24_000 // len(sign)


@pytest.mark.parametrize("sign", ["{{c1::", "{{c1::a::", "{{c1::a", "{{c12"])
def test_gaps_left_open_are_no_cards(sign):
    assert _within(anki.read_text, "#separator:tab\n" + sign * (4_900 // len(sign)) + "\tback\n") is not None
    _within(cardmaker.read, sign * (60_000 // len(sign)))


@pytest.mark.parametrize("sign", ["<style", "<style>", "<", "[sound:", "\n", " \n "])
def test_a_field_of_anki_is_made_plain_in_one_reading(sign):
    _within(anki._plain, sign * (400_000 // len(sign)))


def test_groups_inside_groups_are_drawn_as_signs_and_never_fall():
    for deep in ("\\frac{}", "\\sqrt{", "{", "x^{", "\\left(", "\\text{a}_{"):
        text = deep * (5_000 // len(deep))
        assert web_app._maths(text)  # the page is drawn, whatever it makes of it
    with pytest.raises(mathml.Unreadable):
        mathml.to_mathml("\\frac{}" * 200)
    fine = "\\frac{1}{1 + \\frac{1}{1 + \\frac{1}{1 + \\frac{1}{1 + \\frac{1}{x}}}}}"
    assert mathml.to_mathml(fine).count("<mfrac>") == 5


def test_what_is_ordinary_reads_as_before():
    assert formulas.segments("so \\[ a \\\\[2pt] b \\] ends") == [
        ("prose", "so "),
        ("block", " a \\\\[2pt] b "),
        ("prose", " ends"),
    ]
    assert formulas.segments("$5 and $10, but $x$ and \\(y\\)") == [
        ("prose", "$5 and $10, but "),
        ("inline", "x"),
        ("prose", " and "),
        ("inline", "y"),
    ]
    matrix = "\\begin{pmatrix}1 & 2 \\\\ 3 & 4\\end{pmatrix}"
    assert formulas.segments(f"Let A = {matrix}.")[-2:] == [("inline", f"A = {matrix}"), ("prose", ".")]
    cards = anki.read_text("#separator:tab\nThe {{c1::kernel::which?}} of a {{c2::map}}\tback\n")
    assert [front for front, *_rest in cards] == ["The [which?] of a map", "The kernel of a […]"]
    assert anki._plain("<style>.a{}</style>a <b>b</b><br>c[sound:x.mp3]") == "a b\nc"


def test_a_file_of_nothing_but_spaces_is_no_passage():
    assert passages.fitted(" \n" * 5_000, "what is a kernel", 400) == ("", True)


@pytest.mark.parametrize("line", ["\n\t", "\t\t", "a\tb\n\t\t", "–\n", "#a:b\n"])
def test_a_deck_longer_than_any_is_read_as_far_as_it_can_matter(line):
    deck = "#separator:tab\n#html:true\n" + line * (4_000_000 // len(line))
    assert len(_within(anki.read_text, deck)) <= anki.ROWS_MOST
