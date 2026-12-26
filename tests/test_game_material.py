"""AUDIT 279, D342: what the game on the lectures is made of, on files as courses really have them: words
whose joined letters lost their name, slides with formulas in them, empty frames, two columns, scanned pages,
the course's own papers, and one lecture in several versions. The files here are made up."""

from __future__ import annotations

import io
import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pypdfium2")
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from fastapi.testclient import TestClient

from cps import coursefiles, figures, notefiles, pdftext, service, showcase, statements
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
COURSE = "Algebra 3"


def _drawn(*steps: str, size: tuple[int, int] = (960, 540)) -> bytes:
    """A page of its own: each step is what a PDF draws."""
    return showcase._pdf(["\n".join(["2 w", *steps])], size)


def _at(x: int, y: int, size: int, words: str, font: str = "F") -> str:
    said = words.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {size} Tf {x} {y} Td ({said}) Tj ET"


def _title_of(data: bytes, page: int = 0) -> str | None:
    sheet = pdfium.PdfDocument(data)[page]
    rows = statements.rows(statements.signs(sheet, raw, figures._upright(sheet)))
    title = figures._title(rows, sheet.get_size()[1])
    return title and title.text


# -- letters joined in one sign ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lost", "whole"),
    [
        (
            "De\x1cnition 2: the coe\x1ecient of a classi\x1cer",
            "Definition 2: the coefficient of a classifier",
        ),
        (
            "an a\x1ene map, a su\x1ecient and di\x1berent one",
            "an affine map, a sufficient and different one",
        ),
        ("the \x1crst \x1dow, \x1cxed; \x1cnd it", "the first flow, fixed; find it"),
        (
            "a De\x0cnition in TeX's older alphabet, e\x0bects",
            "a Definition in TeX's older alphabet, effects",
        ),
        ("une a\x1enité, a\x1cn de véri\x1cer l'e\x1bet", "une affinité, afin de vérifier l'effet"),
        ("la de\x1cnizione, il coe\x1eciente, in\x1cne", "la definizione, il coefficiente, infine"),
        ("la de\x1cnición, un \x1dujo su\x1cciente", "la definición, un flujo suficiente"),
        ("die De\x1cnition, die Grenz\x1däche", "die Definition, die Grenzfläche"),
        ("the pay-o\x1b, a trade-o\x1b and a co\x1bee", "the pay-off, a trade-off and a coffee"),
    ],
)
def test_letters_joined_in_one_sign_are_read_again(lost, whole):
    assert pdftext.mended(lost) == whole


@pytest.mark.parametrize("formula", ["n \x1c m", "|\x0cx - a\x0c", "sup\x1cf", "σ\x1cn", "\x1cx", "e^i\x0b"])
def test_the_same_codes_in_a_formula_are_left_as_they_are(formula):
    assert pdftext.mended(formula) == formula


def test_a_file_that_lost_them_is_read_whole_by_the_cards_and_by_the_game():
    notes = [
        "**De\x1cnition 1.** A family is *su\x1eciently free* when none of its vectors is made of the\n"
        "others, which is what the coe\x1ecients of a sum have to say.",
        "**De\x1cnition 2.** A map is called *a\x1ene* when it is a linear one followed by a translation,\n"
        "and the \x1crst of the two is its linear part.",
    ]
    data = showcase.notes_pdf(notes)
    for quick in (True, False):  # the course's plan, and the cards with their formulas
        text = notefiles.text("lecture.pdf", data, quick=quick).text
        assert "Definition 1" in text and "coefficients" in text and "affine" in text, quick
        assert not re.search(r"[\x0b-\x1f\uf700-\uf71f]", text.replace("\n", "")), quick
    found = figures.cut(data)
    assert found is not None
    assert [f.labels[0][0] for f in found] == ["sufficiently free", "affine"]


def test_texts_read_before_are_mended_when_the_server_starts(tmp_path):
    with service._store(tmp_path).connection() as db:
        for item, text in (("a", "the coe\x1ecients"), ("b", "x \x1c y"), ("c", "nothing lost")):
            db.execute(
                "INSERT INTO course_texts (token, course, item, title, week, text, read) "
                "VALUES ('t', 'algebra', ?, ?, '', ?, '')",
                (item, item, text),
            )
    assert service.mend_texts(tmp_path) == 1 and service.mend_texts(tmp_path) == 0
    with service._store(tmp_path).connection() as db:
        kept = dict(db.execute("SELECT item, text FROM course_texts").fetchall())
    assert kept == {"a": "the coefficients", "b": "x \x1c y", "c": "nothing lost"}


# -- a slide's title ---------------------------------------------------------------------------------


def test_a_title_is_told_by_its_letters_not_by_the_height_of_its_line():
    tall = [
        _at(60, 480, 26, "Markov chains"),
        # A line with an index over it and one under it: taller than the title, in smaller letters.
        _at(60, 420, 22, "For a chain of states of size n"),
        _at(345, 436, 14, "T"),
        _at(300, 410, 14, "k"),
        _at(60, 380, 22, "the mean is taken one by one."),
    ]
    assert _title_of(_drawn(*tall)) == "Markov chains"
    over_two = [_at(60, 490, 28, "Economies of scale,"), _at(60, 456, 28, "and what they cost"), *tall[1:]]
    assert _title_of(_drawn(*over_two)) == "Economies of scale, and what they cost"
    # A line with two texts far apart: the course's name on the right is no part of the title.
    apart = [_at(60, 480, 28, "Bagging and boosting"), _at(700, 480, 28, "Course 3"), *tall[1:]]
    assert _title_of(_drawn(*apart)) == "Bagging and boosting"


def test_a_sentence_of_the_text_is_no_title():
    page = [
        _at(60, 470, 20, "the test accuracy is shown for ten seeds,"),
        _at(60, 440, 20, "and it moves a lot."),
    ]
    assert _title_of(_drawn(*page)) is None


def test_the_head_every_page_has_is_no_title():
    titles = ["Least squares", "Ridge regression", "The lasso", "Cross-validation", "Model choice"]
    text = [
        ("text", 80, 330 - 40 * k, 18, w) for k, w in enumerate(["some words that say something here"] * 3)
    ]
    deck = showcase.slides_pdf(
        [
            ("4. Linear models", [("text", 80, 430, 25, title), *text, ("text", 80, 210, 18, "more of them")])
            for title in titles
        ]
    )
    found = figures.cut(deck)
    assert found is not None and [f.caption for f in found] == titles


# What a slide's text often is: long lines in letters nearly as large as its title's, which pass for one.
BODY = (
    "Usually the model is taken to be a good one",
    "and what is left is to find the value it was made with",
    "from a sample of a size as large as one can pay for",
)


def _series(title: str, *counts: str) -> list[tuple[str, list[tuple]]]:
    """A title over several slides, as its author counts them."""
    lines = [("text", 80, 400 - 44 * k, 26, line) for k, line in enumerate(BODY)]
    return [(f"{title} {count}".strip(), lines) for count in counts]


@pytest.mark.parametrize(
    "counts",
    [
        ("(1)", "(2)", "(3)"),
        ("(1/3)", "(2/3)", "(3/3)"),
        ("1/3", "2/3", "3/3"),
        ("", "(II)", "(III)"),
        ("", "(cont'd)", "(cont.)"),
        ("", "(suite)", "(suite et fin)"),
        ("(parte 1)", "(parte 2)", "(segue)"),
    ],
)
def test_a_title_over_several_slides_is_one_title(counts):
    """AUDIT 302: its count ran as a page's number does, so the title was the head of three pages, and the
    slide was asked by the first line of its text; two slides of a series were asked one against the other."""
    titles = ["Statistical model", "Confidence intervals", "Heuristics", "Likelihood"]
    found = figures.cut(showcase.slides_pdf([slide for title in titles for slide in _series(title, *counts)]))
    assert found is not None and [(f.page, f.caption) for f in found] == [
        (3 * (k + 1), title) for k, title in enumerate(titles)
    ]


def test_a_count_that_runs_through_the_document_is_its_pages():
    titles = ["Least squares", "Ridge regression", "The lasso", "Cross-validation", "Model choice"]
    slides = [
        (f"Section 1A  {k + 4}", [("text", 80, 430, 25, t), *_series("", "")[0][1]])
        for k, t in enumerate(titles)
    ]
    found = figures.cut(showcase.slides_pdf([("Linear models", []), *slides]))
    assert found is not None and [f.caption for f in found] == titles


def test_a_title_that_says_nothing_of_its_slide_is_not_asked():
    """ "What is new today" stood among the answers for a slide on something."""
    real = [
        "Statistical model",
        "Confidence intervals",
        "What is a likelihood?",
        "Heuristics",
        "Why it converges",
    ]
    none = [
        "What is new today",
        "Examples",
        "Definition 2",
        "Quoi de neuf ?",
        "Che cosa sono?",
        "¿Qué es?",
        "Why?",
    ]
    deck = showcase.slides_pdf([slide for title in [*real, *none] for slide in _series(title, "")])
    found = figures.cut(deck)
    assert found is not None and [f.caption for f in found] == real


def test_a_line_that_leaves_a_bracket_open_is_no_title():
    """A sentence of the text, cut where its formula begins or its line ends."""
    after = [_at(60, 400 - 44 * k, 26, line) for k, line in enumerate(BODY)]
    assert (
        _title_of(_drawn(_at(60, 480, 30, "The rule of the last lecture gives h, namely h("), *after)) is None
    )
    assert _title_of(_drawn(_at(60, 480, 30, "What a sample says (and what it"), *after)) is None
    for whole in (
        "1) What a sample says",
        "The uniform law on (0, 1]",
        "Fonctions sur ]0, 1[",
        "The group SO(3)",
    ):
        assert _title_of(_drawn(_at(60, 480, 30, whole), *after)) == whole
    over_two = [_at(60, 490, 30, "The law of large numbers (weak"), _at(60, 454, 30, "and strong)"), *after]
    assert _title_of(_drawn(*over_two)) == "The law of large numbers (weak and strong)"


def test_the_course_s_own_slides_and_formulas_are_not_asked():
    said = [("text", 80, 400 - 40 * k, 20, "some words that say something here") for k in range(4)]
    real = ["Momentum", "Weight decay", "Learning rates", "Batch normalisation"]
    papers = [
        "Continuous assessment",
        "Course objectives",
        "Class schedule",
        "Prérequis",
        "Objectifs du cours",
    ]
    deck = showcase.slides_pdf([(t, said) for t in [*papers, *real, "V = E(X) + 2 + W"]])
    found = figures.cut(deck)
    assert found is not None and [f.caption for f in found] == real


# -- what is a figure --------------------------------------------------------------------------------


def _frame(x0: int, y0: int, x1: int, y1: int) -> str:
    return f"{x0} {y0} {x1 - x0} {y1 - y0} re S"


def test_an_empty_frame_is_no_figure_and_an_algorithm_in_one_is():
    head = _at(60, 490, 30, "Which of them is unbiased?")
    inside = [
        _frame(80, 90, 880, 420),
        _frame(80, 420, 880, 450),
        "80 300 m 880 300 l S",
        "80 200 m 880 200 l S",
    ]
    empty = [head, *inside, _frame(84, 94, 876, 416), _at(100, 428, 18, "Quick check")]
    assert figures.cut(_drawn(*empty)) == []
    steps = [
        "put s into the bag",
        "while the bag is not empty",
        "take v from the bag",
        "if v is unmarked",
        "mark v",
    ]
    listing = [_at(120 + 40 * k, 380 - 50 * k, 20, step) for k, step in enumerate(steps)]
    found = figures.cut(_drawn(head, *inside, _frame(84, 94, 876, 416), *listing))
    assert found is not None and [f.kind for f in found] == ["figure"]
    # A curve in the frame, and it is a graph.
    curve = "100 120 m 300 380 500 380 860 130 c S"
    found = figures.cut(_drawn(head, *inside, _frame(84, 94, 876, 416), curve))
    assert found is not None and [f.kind for f in found] == ["figure"]


def test_two_graphs_alike_far_apart_are_two_and_one_that_builds_up_is_one():
    def slide(n: int, more: bool = False) -> tuple[str, list[tuple]]:
        graph: list[tuple] = [
            ("line", 200, 80, 800, 80),
            ("line", 200, 80, 200, 420),
            ("oval", 480, 240, 180, 90),
        ]
        graph += [("line", 200, 80 + 60 * k, 215, 80 + 60 * k) for k in range(1, 5)]
        return f"Loss number {n}", [*graph, *([("line", 700, 330, 740, 350)] if more else [])]

    empty = [(f"Words {k}", [("text", 80, 300, 20, "only words on this one")]) for k in range(4)]
    far = figures.cut(showcase.slides_pdf([slide(1), *empty, slide(2)]))
    near = figures.cut(showcase.slides_pdf([slide(1), slide(1, more=True), *empty]))
    assert [f.page for f in far or [] if f.kind == "figure"] == [1, 6]
    assert [f.page for f in near or [] if f.kind == "figure"] == [2]


# AUDIT 293: "Which figure is it? How precise", and the answers were the cover's teacher at a blackboard, an
# empty frame of dashes and a text with a highlighter's strokes.

ONLY_WORDS = [(f"Words {k}", [("text", 80, 300, 20, "only words on this one")]) for k in range(11)]
CURVE = [("line", 200, 80, 800, 80), ("line", 200, 80, 200, 420), ("oval", 480, 240, 180, 90)]
CURVE += [("line", 200, 80 + 60 * k, 215, 80 + 60 * k) for k in range(1, 5)]


def _figures(data: bytes) -> list[tuple[int, str]]:
    return [(f.page, f.caption) for f in figures.cut(data) or [] if f.kind == "figure"]


def _picture(kind: str) -> np.ndarray:
    """A picture put on a slide as it is: a graph with its axes, or a face that only dresses it."""
    y, x = np.mgrid[0:300, 0:400]
    out = np.full((300, 400, 3), 255, dtype=np.uint8)
    if kind == "graph":
        out[(abs(x - 40) < 2) & (y < 270)] = 0
        out[(abs(y - 270) < 2) & (x > 40)] = 0
        out[(abs(y - (250 - (x - 40) ** 2 / 600)) < 3) & (x > 40)] = (200, 30, 30)
        return out
    out[(x - 200) ** 2 + (y - 150) ** 2 < 120**2] = (250, 210, 60)
    out[(abs(x - 200) - 45) ** 2 + (y - 120) ** 2 < 14**2] = 0
    out[(abs((x - 200) ** 2 + (y - 150) ** 2 - 70**2) < 700) & (y > 170)] = 0
    return out


def _dressed(data: bytes, page: int, kind: str) -> bytes:
    """The same pages, and on one of them a picture."""
    book = pdfium.PdfDocument(data)
    pixels = _picture(kind)
    bitmap = pdfium.PdfBitmap.new_native(pixels.shape[1], pixels.shape[0], raw.FPDFBitmap_BGR)
    bitmap.to_numpy()[:] = pixels[..., ::-1]
    image = pdfium.PdfImage.new(book)
    image.set_bitmap(bitmap)
    image.set_matrix(pdfium.PdfMatrix(420, 0, 0, 315, 270, 90))
    sheet = book[page]
    sheet.insert_obj(image)
    sheet.gen_content()
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_what_a_deck_s_cover_is_dressed_with_is_not_asked():
    assert _figures(showcase.slides_pdf([("How precise", CURVE), *ONLY_WORDS])) == []
    told = [*CURVE, ("text", 300, 50, 18, "Figure 1. The error by the size of the sample")]
    named = _figures(showcase.slides_pdf([("How precise", told), *ONLY_WORDS]))
    assert named == [(1, "The error by the size of the sample")]
    # A few slides have no cover, and what is drawn further on is the lecture's.
    assert _figures(showcase.slides_pdf([("How precise", CURVE), *ONLY_WORDS[:4]])) == [(1, "How precise")]
    later = showcase.slides_pdf([*ONLY_WORDS, ("How precise", CURVE)])
    assert _figures(later) == [(12, "How precise")]


def test_a_frame_of_dashes_to_fill_in_and_a_text_a_pen_went_over_are_no_figures():
    head = _at(60, 490, 30, "Comparing two estimators")
    dashes = [f"{x} {y} m {x + 9} {y} l S" for x in range(90, 860, 16) for y in (100, 400)]
    dashes += [f"{x} {y} m {x} {y + 9} l S" for x in (90, 860) for y in range(100, 400, 16)]
    idea = _at(120, 340, 20, "Idea. Compare each weight with the one before it, and keep the larger.")
    assert _figures(_drawn(head, *dashes, idea)) == []
    assert _figures(_drawn(head, *dashes)) == []
    said = [
        "The observed information is minus the second derivative of the log",
        "likelihood, taken at the estimate itself. Its inverse is close to the",
        "variance of the estimate when the sample is large enough for it.",
    ]
    text = [_at(110, 330 - 40 * k, 20, line) for k, line in enumerate(said)]
    strokes = [
        f"1 0.9 0.4 rg {110 + 60 * k} {286 - 40 * (k % 3)} m {180 + 71 * k} {292 - 40 * (k % 3)} l "
        f"{182 + 71 * k} {306 - 40 * (k % 3)} l {111 + 60 * k} {303 - 40 * (k % 3)} l f 0 g"
        for k in range(8)
    ]
    boxed = [head, _frame(90, 200, 870, 400), *strokes, *text]
    assert _figures(_drawn(*boxed)) == []
    # The same frame of dashes around a graph is a graph's.
    curve = "150 130 m 300 380 500 380 800 140 c S"
    assert _figures(_drawn(head, *dashes, curve)) == [(1, "Comparing two estimators")]


def test_a_teacher_s_handwriting_is_no_figure():
    def stroke(k: int) -> str:
        x, y = 120 + 19 * k, 200 + 37 * (k % 5)
        bends = f"{x + 11} {y - 4 - k % 9} {x + 13 + k % 11} {y + 7 + k % 6}"
        return f"{x} {y} m {x + 6 + k % 7} {y + 14} {bends} c S"

    head = _at(60, 490, 30, "Comparing two estimators")
    assert _figures(_drawn(head, *map(stroke, range(38)))) == []


def test_a_picture_that_dresses_a_slide_is_not_asked_by_its_title():
    plain = showcase.slides_pdf([*ONLY_WORDS[:3], ("The learning rate", [])])
    assert _figures(_dressed(plain, 3, "face")) == []
    assert _figures(_dressed(plain, 3, "graph")) == [(4, "The learning rate")]


def test_a_title_that_says_only_what_kind_of_slide_it_is_names_no_figure():
    parts = [
        ("text", 220, 300, 18, "training"),
        ("text", 420, 340, 18, "test"),
        ("text", 600, 120, 18, "loss"),
    ]
    for title in (
        "Examples",
        "Example 3",
        "Rappel",
        "Recap: the loss",
        "Definizione",
        "Next lecture",
        "Ideas",
    ):
        assert _figures(showcase.slides_pdf([(title, CURVE)])) == [], title
        # What is written in it can be asked all the same.
        [found] = [f for f in figures.cut(showcase.slides_pdf([(title, [*CURVE, *parts])])) or []]
        assert found.caption == "" and {x[0] for x in found.labels} == {"training", "test", "loss"}
    for title in ("Examples of a convex loss", "The loss", "k-means"):
        assert _figures(showcase.slides_pdf([(title, [*CURVE, *parts])])) == [(1, title)]


# -- what is asked -----------------------------------------------------------------------------------


def test_the_cells_of_a_table_are_not_read_across():
    """Two columns set to their edges, a letter's height apart: seen in a real deck, where the game read the
    two cells of a row as one sentence."""
    rows = [
        ("**Convex function.** Its graph is under each", "a sum of two of them is one again, and so"),
        ("of its chords, so that a point where it does", "is the larger of the two at every point of"),
        ("not go down is the lowest of all its points.", "the line, which is seen from the chords."),
    ]

    def cell(k: int, left: str, x: float) -> str:
        bold, plain = re.fullmatch(r"(?:\*\*(.+)\*\*)?(.*)", left).groups()  # type: ignore[union-attr]
        said = f"/B 10 Tf ({bold}) Tj " if bold else ""
        return f"BT {x:.2f} {700 - 14 * k} Td {said}/F 10 Tf ({plain}) Tj ET"

    drawn = []
    for k, (left, right) in enumerate(rows):
        sheet = pdfium.PdfDocument(_drawn(cell(0, left, 0.5), size=(595, 842)))[0]
        wide = max(s.box[2] for s in statements.signs(sheet, raw, figures._upright(sheet)))
        drawn += [cell(k, left, 273 - wide), _at(285, 700 - 14 * k, 10, right)]
    sheet = pdfium.PdfDocument(_drawn(*drawn, size=(595, 842)))[0]
    lines = statements.rows(statements.signs(sheet, raw, figures._upright(sheet)))
    assert len(lines) == 3 and statements._columns(lines)
    assert statements.said(lines, 1, sheet.get_size(), []) == []
    # A list's marks, each a letter's height before its text, make no column.
    items = [
        f"({n}) a point of the list, long enough to go on for most of its line" for n in ("i", "ii", "iii")
    ]
    marks = [
        step
        for k, x in enumerate(items)
        for step in (_at(60, 700 - 14 * k, 10, x[:4].strip()), _at(84, 700 - 14 * k, 10, x[5:]))
    ]
    sheet = pdfium.PdfDocument(_drawn(*marks, size=(595, 842)))[0]
    assert not statements._columns(statements.rows(statements.signs(sheet, raw, figures._upright(sheet))))


@pytest.mark.parametrize(
    "paper",
    [
        "**Course description:** the course follows the structures that algebra, geometry and symmetry\n"
        "have in common, from the integers to the rings of polynomials.",
        "**Learning objectives.** By the end of the course the student will be able to follow a proof\n"
        "and to write one, on groups and on rings.",
        "**Objectifs du cours :** suivre une preuve et en écrire une, sur les groupes et les anneaux, et\n"
        "savoir quand un résultat s'applique.",
        "**Obiettivi formativi:** seguire una dimostrazione e scriverne una, sui gruppi e sugli anelli, e\n"
        "sapere quando un risultato si applica.",
        "**Objetivos del curso:** seguir una demostración y escribir una, sobre los grupos y los anillos, y\n"
        "saber cuándo se aplica un resultado.",
        "**Before the session.** Each of you needs an account and the tools on their own laptop, ready\n"
        "before the first exercise of the afternoon.",
    ],
)
def test_what_a_course_says_of_itself_is_not_asked(paper):
    real = (
        "**Definition 1.** A group is *cyclic* when one of its elements makes all of the others, by itself."
    )
    found = figures.cut(showcase.notes_pdf([paper, real + "\nIt may have many such elements."]))
    assert found is not None and [f.labels[0][0] for f in found] == ["cyclic"]


def test_a_term_is_asked_without_the_verb_beside_it():
    for said, term in {
        "is normal": "normal",
        "are abelian": "abelian",
        "ring with unity contains": "ring with unity",
        "est continue": "continue",
        "è iniettiva": "iniettiva",
    }.items():
        assert statements._clean(said) == term
    for weak in ("four", "very few", "Key idea", "Takeaway", "regola", "regla", "règle", "two easy examples"):
        assert not statements._worth(weak), weak


# -- scanned pages -----------------------------------------------------------------------------------


def _with_a_picture(data: bytes, alpha: int) -> bytes:
    """The same pages with a picture over each: opaque, as a scan with its words under it, or clear, as the
    strokes of a pen."""
    book = pdfium.PdfDocument(data)
    for page in book:
        wide, high = page.get_size()
        bitmap = pdfium.PdfBitmap.new_native(60, 80, raw.FPDFBitmap_BGRA)
        bitmap.fill_rect((255, 255, 255, alpha), 0, 0, 60, 80)
        image = pdfium.PdfImage.new(book)
        image.set_bitmap(bitmap)
        image.set_matrix(pdfium.PdfMatrix(0.9 * wide, 0, 0, 0.9 * high, 0.05 * wide, 0.05 * high))
        page.insert_obj(image)
        page.gen_content()
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_a_scanned_page_is_known_and_what_a_machine_misread_is_not_asked():
    plain = showcase.notes_pdf(
        [
            "**Definition 1.** A class is called *closedUnder* unions, or *monotone*, when the union of a\n"
            "sequence of its sets is one of its sets too.",
            "**Definition 2.** A field is what is called *IfQo* here, by a machine that read the page, and\n"
            "nothing else is said to be one in this chapter.",
        ]
    )
    for data, scanned in (
        (plain, False),
        (_with_a_picture(plain, 255), True),
        (_with_a_picture(plain, 0), False),
    ):
        page = pdfium.PdfDocument(data)[0]
        assert figures._scanned(page, raw) is scanned
    words = [[label[0] for label in f.labels] for f in figures.cut(_with_a_picture(plain, 255)) or []]
    assert words == [["monotone"]]


# -- one lecture, once -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "names",
    [
        ("cm 06-students", "cm 06-solutions", "cm 06"),
        ("Slides S1", "Slides S1 - Annotated"),
        ("TD 3", "TD 3 corrigé"),
        ("Esercizi 2", "Esercizi 2 (soluzioni)"),
        ("Hoja 4", "Hoja 4 resuelta"),
        ("Blatt 5", "Blatt 5 Lösungen"),
        ("Lecture_05", "Lecture_05_final"),
    ],
)
def test_the_versions_of_a_lecture_are_known_for_one(names: Sequence[str]):
    assert len({coursefiles.version_of(n) for n in names}) == 1
    assert coursefiles.version_of("Solutions of differential equations") != coursefiles.version_of(
        "Equations"
    )


FILES = {
    "cm 01-students.pdf": ("cm 01-students", "notes"),
    "cm 01-solutions.pdf": ("cm 01-solutions", "solved"),
    "drawings.pdf": ("cm 02", "drawings"),
    "syllabus.pdf": ("Syllabus", "syllabus"),
    "book.pdf": ("Textbook", "book"),
}
SYLLABUS = [
    f"**Definition {n}.** What the course calls a *{word} grade* is the mark given at its end, out of\n"
    "twenty, by those who teach it."
    for n, word in enumerate(("final", "partial", "written", "oral", "second", "third"), 1)
]
BOOK = [
    f"**Definition {n}.** A set is called *{word}* when every sequence of its points has what the chapter\n"
    "before asks of it, whatever the space it lies in."
    for n, word in enumerate(("compact", "connected", "complete", "bounded", "separable", "perfect"), 1)
]


def _file(kind: str) -> bytes:
    if kind in ("notes", "solved"):  # another file, with the same statements and one more
        more = [
            "**Definition 20.** A map is *nilpotent* when done often enough it sends every vector to\nzero."
        ]
        notes = showcase.NOTES.strip().split("\n\n")[:9]
        return showcase.notes_pdf(["# Linear maps", *notes, *(more if kind == "solved" else [])])
    if kind == "drawings":
        return showcase.demo_drawings()
    return showcase.notes_pdf(SYLLABUS if kind == "syllabus" else BOOK)


def _contents() -> list[dict]:
    at = f"{showcase.DEMO_MOODLE}/webservice/pluginfile.php/9"
    modules = [
        {
            "id": 70 + n,
            "modname": "resource",
            "name": title,
            "url": f"{showcase.DEMO_MOODLE}/mod/resource/view.php?id={70 + n}",
            "contents": [{"type": "file", "filename": name, "filesize": 9000, "fileurl": f"{at}/{name}"}],
        }
        for n, (name, (title, _kind)) in enumerate(FILES.items())
    ]
    return [{"id": 1, "section": 1, "name": "Week 1", "modules": modules}]


def _student(root: Path) -> service.Subscription:
    def call(site: str, key: str, function: str, params: dict | None = None) -> object:
        if function == "core_course_get_contents":
            return _contents()
        return showcase.demo_moodle_call(site, key, function, params)

    def fetch(url: str, *, limit: int) -> bytes:
        return _file(
            next(
                kind
                for name, (_t, kind) in FILES.items()
                if f"/{name.replace(' ', '%20')}" in url or name in url
            )
        )

    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    index = service.topic_courses(sub).index(COURSE)
    address = f"{showcase.DEMO_MOODLE}/course/view.php?id=4021"
    sub = service.link_moodle_course(sub, index, {"address": address})
    sub = service.connect_moodle_key(sub, showcase.DEMO_KEY, call=showcase.demo_moodle_call, now=NOW)
    sub, _summary = service.read_moodle_course(root, sub, index, call=call, fetch=fetch, now=NOW, ai=False)
    service.save_subscription(root, sub)
    return sub


def test_a_lecture_is_listed_once_by_what_it_is_about_and_never_the_syllabus(tmp_path):
    sub = _student(tmp_path)
    view = service.lectures_view(tmp_path, sub, NOW, COURSE)
    titles = [x["title"] for x in view["lectures"]]
    assert not any("yllabus" in t or "solutions" in t for t in titles)
    [first] = [t for t in titles if t.startswith("cm 01")]
    assert first.startswith("cm 01 · ") and len(titles) == len(set(titles))
    # What the two versions of the first lecture both say is asked once.
    pieces = service._figure_rows(tmp_path, sub)
    asked = [(f["title"], f["labels"][0][0]) for f in pieces if f["title"] == first]
    assert len(asked) == len(set(asked)) == 10
    # A round on what the whole course says leaves its book and its syllabus aside (in Fill the gap, D345).
    for _again in range(6):
        everything = service.gap_view(tmp_path, sub, NOW, COURSE)
        assert everything["count"] == 10
        assert not {r["figure"]["title"] for r in everything["rounds"]} & {"Textbook", "Syllabus"}
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/figures?course={COURSE}").text)
        assert f"<b>{first}</b>" in page and "Syllabus" not in page


def test_what_was_said_no_use_in_one_version_is_not_asked_from_the_other(tmp_path):
    sub = _student(tmp_path)
    before = {f["id"]: f["labels"][0][0] for f in service._figure_rows(tmp_path, sub) if f["kind"] == "said"}
    name, word = next(iter(before.items()))
    service.flag_figure(tmp_path, sub, name)
    after = [f["labels"][0][0] for f in service._figure_rows(tmp_path, sub) if f["kind"] == "said"]
    assert word not in after and len(after) == len(before) - 1


def test_a_file_cut_again_leaves_nothing_of_the_rules_before(tmp_path, monkeypatch):
    """The rules before gave a file more pieces, and numbered them otherwise: the ones they alone cut stayed
    in the game, and who had said one was no use had said it of another."""
    sub = _student(tmp_path)
    book = next(f for f in service._figure_rows(tmp_path, sub) if f["title"] == "Textbook")
    digest = book["id"][:24]
    pictures = tmp_path / "figures"
    with service._store(tmp_path).connection() as db:
        [file] = db.execute("SELECT DISTINCT file FROM file_figures WHERE id = ?", (book["id"],)).fetchone()
        rows = db.execute("SELECT * FROM file_figures WHERE file = ? ORDER BY id", (file,)).fetchall()
        db.execute("DELETE FROM file_figures WHERE file = ?", (file,))
        for n, row in enumerate(rows):  # one number later each, after one that is no question
            db.execute(
                "INSERT INTO file_figures VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (f"{digest}-s{n + 1:02d}", *row[1:]),
            )
        odd = json.dumps([["IfQo", 1, 1, 9, 9]])
        db.execute(
            "INSERT INTO file_figures VALUES (?, ?, 1, '', ?, 780, 90, '[]')", (f"{digest}-s00", file, odd)
        )
        db.execute("UPDATE cut_files SET rules = 1")
    for n in range(len(rows) + 1):
        (pictures / f"{digest}-s{n:02d}.png").write_bytes(b"\x89PNG")
    service.flag_figure(tmp_path, sub, f"{digest}-s02")  # the second of them: "connected"
    service._cut_figures(
        tmp_path, sub.token, service.course_key(COURSE), "again", _file("book"), "Textbook", "", NOW
    )
    with service._store(tmp_path).connection() as db:
        now = db.execute(
            "SELECT id, labels, flags FROM file_figures WHERE file = ? ORDER BY id", (file,)
        ).fetchall()
    assert [json.loads(row[1])[0][0] for row in now] == [
        "compact",
        "connected",
        "complete",
        "bounded",
        "separable",
        "perfect",
    ]
    assert [row[2] != "[]" for row in now] == [False, True, False, False, False, False]
    assert {p.stem for p in pictures.glob(f"{digest}-*.png")} == {row[0] for row in now}


def test_a_figure_the_rules_before_named_is_asked_only_by_the_words_in_it(tmp_path):
    """AUDIT 293: until its file is cut again, whatever stood on a slide was called by the slide's title."""
    sub = _student(tmp_path)
    now = {f["id"]: f for f in service._figure_rows(tmp_path, sub)}
    drawn = [f for f in now.values() if f["kind"] == "figure"]
    assert len([f for f in drawn if f["caption"]]) >= 3
    asked = {kind for kind, _f in service._figure_questions(drawn)}
    assert asked == {"word", "which", "what"}
    with service._store(tmp_path).connection() as db:
        db.execute("UPDATE cut_files SET rules = 4")
    then = service._figure_rows(tmp_path, sub)
    assert {f["id"] for f in then} == set(now)
    drawn = [f for f in then if f["kind"] == "figure"]
    assert {f["caption"] for f in drawn} == {""}
    assert {kind for kind, _f in service._figure_questions(drawn)} == {"word"}
    # A statement is named by its own words, as it always was.
    assert all(f["caption"] == now[f["id"]]["caption"] for f in then if f["kind"] != "figure")


def test_a_title_the_first_rules_took_is_not_asked(tmp_path):
    """AUDIT 302: a line with a hat or a sum in it was taller than the title, and passed for it. The rules
    read letters since (AUDIT 279), but a file that was not read again kept what they had cut."""
    sub = _student(tmp_path)
    titles = ["Statistical model", "Confidence intervals", "Heuristics", "Likelihood"]
    deck = showcase.slides_pdf([slide for title in titles for slide in _series(title, "")])
    key = service.course_key(COURSE)
    service._cut_figures(tmp_path, sub.token, key, "deck", deck, "Lecture 9", "2026-11-09", NOW)
    now = service._figure_rows(tmp_path, sub)
    slides = [f for f in now if f["kind"] == "slide"]
    assert [f["caption"] for f in slides] == titles
    for rules, asked in ((3, []), (4, slides)):
        with service._store(tmp_path).connection() as db:
            db.execute("UPDATE cut_files SET rules = ?", (rules,))
        then = service._figure_rows(tmp_path, sub)
        assert [f["id"] for f in then if f["kind"] == "slide"] == [f["id"] for f in asked]
        assert {f["id"] for f in then if f["kind"] == "said"} == {f["id"] for f in now if f["kind"] == "said"}


def test_files_read_before_they_had_a_name_get_it_when_the_game_is_opened(tmp_path):
    sub = _student(tmp_path)
    named = {x["title"] for x in service.lectures_view(tmp_path, sub, NOW, COURSE)["lectures"]}
    key = service.course_key(COURSE)
    with service._store(tmp_path).connection() as db:  # as the release before left them
        for item, title in db.execute(
            "SELECT item, title FROM course_texts WHERE course = ?", (key,)
        ).fetchall():
            db.execute("UPDATE course_files SET title = ?, kind = '' WHERE item = ?", (title, item))
    assert "Syllabus" not in {
        f["title"] for f in service._figure_rows(tmp_path, sub)
    }  # known by its name alone
    assert {x["title"] for x in service.lectures_view(tmp_path, sub, NOW, COURSE)["lectures"]} == named
    with service._store(tmp_path).connection() as db:
        kinds = dict(db.execute("SELECT title, kind FROM course_files").fetchall())
    assert kinds["Syllabus"] == "course" and kinds["Textbook"] == "book"
