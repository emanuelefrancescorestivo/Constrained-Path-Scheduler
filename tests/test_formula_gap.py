"""D307: Fill the gap, a formula of the course's cards with a piece left out, chosen or typed."""

from __future__ import annotations

import random
import re
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import formulas, service
from cps.web import create_app, mathml
from cps.web.app import Config

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)

FORMULAS = (
    r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i",
    r"P(A \mid B) = \frac{P(B \mid A)P(A)}{P(B)}",
    r"\hat{\beta} = (X^T X)^{-1} X^T y",
    r"\operatorname{Var}(X) = \mathbb{E}[X^2] - \mathbb{E}[X]^2",
    r"H(X) = -\sum_{x} p(x)\log p(x)",
    r"f(x) = \frac{1}{\sigma\sqrt{2\pi}} e^{-\frac{(x-\mu)^2}{2\sigma^2}}",
    r"\int_a^b f(x)\,dx = F(b) - F(a)",
    r"|\langle x, y\rangle| \le \|x\|\,\|y\|",
    r"x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}",
    r"E = mc^2",
)


@pytest.mark.parametrize(
    "piece, typed",
    [
        (r"2(a+b)", "2a+2b"),
        (r"\frac{1}{2}x", "x/2"),
        (r"\frac{n(n+1)}{2}", "n(n+1)/2"),
        (r"\left(\frac{x-\mu}{\sigma}\right)^2", "(x-mu)^2/sigma^2"),
        (r"\lambda e^{-\lambda x}", "lambda exp(-lambda x)"),
        (r"\sqrt{x}", "sqrt(x)"),
        (r"\sum_{i=1}^{n} x_i", r"\sum_{i=1}^n x_{i}"),
        (r"P(A \mid B)", "P(A|B)"),
        (r"(X^T X)^{-1}X^T y", r"(X^{\top}X)^{-1} X^T y"),
        (r"\mathbb{E}[X]^2", "E[X]^2"),
        (r"-\log p(x)", "-ln p(x)"),
        (r"\frac{\partial f}{\partial x}", r"\partial f/\partial x"),
        (r"a \geq b", "b <= a"),
        (r"mc^2", "$c^2 m$"),
    ],
)
def test_a_piece_is_right_however_it_is_written(piece, typed):
    assert service.gap_answer(piece, typed)["right"]


@pytest.mark.parametrize(
    "piece, typed",
    [
        (r"P(A \mid B)", "P(B|A)"),
        (r"X^T X", "X X^T"),  # matrices do not commute
        (r"x^2", "x"),
        (r"a-b", "b-a"),
        (r"\sum_{i=1}^{n} x_i", r"\sum_{i=0}^{n} x_i"),
        (r"a \le b", r"b \le a"),
        (r"x_i", "x_j"),
        (r"\sigma", "sigma^2"),
        (r"n", ""),
        (r"n", "\\frac{"),  # what cannot be read is not right
    ],
)
def test_another_piece_is_wrong(piece, typed):
    assert not service.gap_answer(piece, typed)["right"]


def test_every_gap_can_be_shown_and_its_wrong_pieces_are_wrong():
    """Over ten formulas and every piece of each: the gap is drawn, the piece put back gives the formula,
    and no wrong answer is the right one, or another wrong one, written in a different way."""
    rng = random.Random(7)
    asked = 0
    for latex in FORMULAS:
        found = formulas.gaps(latex)
        assert found, latex
        for gap in found:
            assert gap.shown.replace(f"{{{formulas.GAP}}}", gap.piece) == latex
            assert mathml.to_mathml(gap.shown).count('class="gap"') == 1
            wrong = formulas.near_misses(gap, latex, [], rng)
            asked += len(wrong)
            for i, text in enumerate(wrong):
                mathml.to_mathml(text)  # drawn, not shown as typed
                assert not formulas.same(text, gap.piece), (latex, gap.piece, text)
                assert not any(formulas.same(text, other) for other in wrong[:i])
    assert asked > 200


def test_what_is_defined_and_what_says_nothing_are_not_left_out():
    pieces = [g.piece for g in formulas.gaps(r"f(x) = \int_a^b g(t)\,dt")]
    assert "f(x)" not in pieces and "dt" not in pieces
    assert formulas.gaps("x = 1") == ()  # nothing to go by
    assert formulas.gaps(r"\frac{a}{b") == ()  # a brace left open
    # An index is part of its letter's name.
    assert "KL" not in [g.piece for g in formulas.gaps(r"D_{KL}(p\|q) = \sum_x p(x)\log\frac{p(x)}{q(x)}")]


def _with_formulas(root: Path, many: int = 6) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(root, sub)
    course = service.course_names(sub)[0]
    paste = "\n".join(f"Formula number {i}\t${f}$" for i, f in enumerate(FORMULAS[:many]))
    service.add_cards(root, sub, {"course": course, "paste": paste}, now=NOW)
    return sub


def test_a_round_is_played_from_the_cards(tmp_path):
    sub = _with_formulas(tmp_path)
    view = service.gap_view(tmp_path, sub, NOW)
    assert view["ready"] and view["count"] == 6 and len({r["key"] for r in view["rounds"]}) == 6
    for r in view["rounds"]:
        assert sum(o["right"] for o in r["options"]) == 1 and 3 <= len(r["options"]) <= 4
        assert formulas.GAP in r["shown"]
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert f"/p/{sub.token}/play/gap" in web.get(f"/p/{sub.token}/play").text
        shown = unescape(web.get(f"/p/{sub.token}/play/gap").text)
        assert shown.count("data-round ") == 6 and shown.count('class="gap"') == 6
        assert "style=" not in shown.split("<main")[1]
        assert '<div class="math-keys" id="gap-1-keys" data-math-keys="gap-1">' in shown
        said = web.post(f"/p/{sub.token}/play/gap/check", data={"piece": r"\frac{a}{b}", "text": "a/b"})
        assert said.json()["right"] is True and said.json()["html"].startswith("<math>")
        odd = web.post(f"/p/{sub.token}/play/gap/check", data={"piece": "n", "text": "<script>1</script>"})
        assert odd.json()["right"] is False and "<script" not in odd.json()["html"]
        kept = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "gap", "course": view["course"], "right": "5", "rounds": "6", "seconds": "40"},
        )
        assert kept.json()["new_best"]
        assert "5/6" in web.get(f"/p/{sub.token}/play/gap").text
        assert re.search(r"5/10", web.get(f"/p/{sub.token}/play").text) is None  # its own number of rounds


def test_words_photos_and_few_formulas_make_no_round(tmp_path):
    sub = _with_formulas(tmp_path, many=3)
    assert not service.gap_view(tmp_path, sub, NOW)["ready"]
    assert service.games_view(tmp_path, sub)["gap"] == []
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = web.get(f"/p/{sub.token}/play/gap").text
        assert "Not enough to play on yet" in page and "Link your Moodle" in page


def test_a_plan_changed_meanwhile_does_not_cost_the_round(tmp_path, monkeypatch):
    """AUDIT 216: two devices opening a game at once; remembering its questions lost the race, and
    the page with it."""
    sub = _with_formulas(tmp_path)

    def busy(*_args: object) -> None:
        raise service.Conflict

    monkeypatch.setattr(service, "update_subscription", busy)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert web.get(f"/p/{sub.token}/play/gap").status_code == 200
        assert web.get(f"/p/{sub.token}/play/quiz").status_code == 200


def test_bare_brackets_keep_a_letters_size_beside_something_tall():
    """AUDIT 214: MathML's brackets grow to their row, LaTeX's bare ones do not."""
    drawn = mathml.to_mathml(r"\int_a^b u = [uv]_a^b + f(x)")
    assert '<mo stretchy="false">[</mo>' in drawn and '<mo stretchy="false">(</mo>' in drawn
    # A fraction typed between bare brackets still has them as tall as itself.
    assert "<mo>(</mo><mfrac>" in mathml.to_mathml(r"(\frac{a}{b})")
    assert '<mo stretchy="false" lspace="0" rspace="0">|</mo>' in mathml.to_mathml("|q| < 1")


def test_a_norm_has_its_two_bars():
    """AUDIT 305: "\\|x\\|" was drawn as the absolute value |x|: a question that asks to tell the two apart
    had two answers alike."""

    def bars(formula: str) -> str:
        return "".join(re.findall(r">([|‖])<", mathml.to_mathml(formula)))

    for norm in (r"\|x\|", r"\lVert x \rVert", r"\Vert x \Vert", r"\left\| x \right\|", r"\bigl\| x \bigr\|"):
        assert bars(norm) == "‖‖", norm
    for size in (r"|x|", r"\lvert x \rvert", r"\vert x \vert", r"\left| x \right|"):
        assert bars(size) == "||", size
    assert '<mo stretchy="false" lspace="0" rspace="0">‖</mo>' in mathml.to_mathml(r"\|x\| < 1")


def test_arrows_with_words_over_them_and_marks_over_a_sign():
    # AUDIT 314: a summary read "\xrightarrowdN(0, 1)".
    drawn = mathml.to_mathml(r"\sqrt{n}(\hat\theta-\theta)\xrightarrow{d}N(0,1)")
    assert "xrightarrow" not in drawn and '<mover><mo stretchy="true">→</mo>' in drawn
    both = mathml.to_mathml(r"X_n\xrightarrow[n\to\infty]{P}X")
    assert "<munderover>" in both and "∞" in both
    assert "<mover><mrow><mo>=</mo></mrow>" in mathml.to_mathml(r"X\overset{d}{=}Y")
    assert "<munder><mi>arg min</mi>" in mathml.to_mathml(r"\operatorname*{arg\,min}_\theta f")
    assert "⏟" in mathml.to_mathml(r"\underbrace{a+b}_{c}") and "ℕ" in mathml.to_mathml(r"\mathbbm{N}")
    assert "≜" in mathml.to_mathml(r"a \triangleq b") and "⟹" in mathml.to_mathml(r"a \Longrightarrow b")
