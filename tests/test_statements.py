"""D327: what a lecture says, cut from its PDF: definitions with the word they define, theorems with their
name, slides with their title; set again in a column a phone shows large enough to read; and the game on
them, a course and then a lecture. The files here are made up (`showcase.notes_pdf`)."""

from __future__ import annotations

import random
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pypdfium2")
from fastapi.testclient import TestClient

from cps import figures, service, showcase, statements
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
COURSE = "Algebra 3"


def _words(found: Sequence[figures.Figure] | None) -> list[tuple[str, list[str]]]:
    assert found is not None
    return [(f.caption, list(dict.fromkeys(label[0] for label in f.labels))) for f in found]


# -- cutting -----------------------------------------------------------------------------------------


def test_notes_give_the_words_they_define_and_the_names_of_their_theorems():
    found = figures.cut(showcase.demo_notes())
    assert found is not None and {f.kind for f in found} == {"said"}
    assert _words(found) == [
        ("", ["linear map"]),
        ("", ["kernel"]),
        ("", ["image"]),
        ("", ["rank"]),
        ("Rank theorem", ["Rank theorem"]),
        ("", ["linearly independent"]),
        ("", ["basis"]),
        ("Spectral theorem", ["Spectral theorem"]),
        ("Cayley-Hamilton theorem", ["Cayley-Hamilton theorem"]),
        ("", ["eigenvector", "eigenvalue"]),
        ("", ["similar"]),
        ("Steinitz exchange lemma", ["Steinitz exchange lemma"]),
    ]
    # Said twice, hidden twice: seeing the other would give it away.
    assert sum(label[0] == "similar" for label in found[10].labels) == 2


@pytest.mark.parametrize(
    "definition, theorem, word, name",
    [
        (
            "**Définition 2.1.** Une suite est dite *majorée* s'il existe un réel plus grand que tous\n"
            "ses termes, et *minorée* s'il en existe un plus petit.",
            "**Théorème 2.2 (Bolzano-Weierstrass).** *De toute suite bornée de réels on peut extraire*\n"
            "*une suite qui converge.*",
            "majorée",
            "Bolzano-Weierstrass",
        ),
        (
            "**Definizione 3.** Una funzione si dice *iniettiva* se valori diversi hanno sempre\n"
            "immagini diverse, qualunque siano i due valori.",
            "**Teorema 4 (di Rolle).** Una funzione continua e derivabile che prende lo stesso valore\n"
            "agli estremi ha un punto in cui la derivata si annulla.",
            "iniettiva",
            "Rolle",
        ),
        (
            "**Definición 1.** Un número entero se llama *primo* si solo lo dividen el uno y él\n"
            "mismo, y es mayor que uno.",
            "**Teorema 2 (Teorema de Lagrange).** El orden de un subgrupo divide el orden del grupo,\n"
            "cuando el grupo es finito.",
            "primo",
            "Teorema de Lagrange",
        ),
    ],
)
def test_in_the_languages_courses_are_written_in(definition, theorem, word, name):
    found = _words(figures.cut(showcase.notes_pdf([definition, theorem])))
    assert word in found[0][1] and found[1][0] == name


def test_what_no_author_marked_gives_nothing():
    sheet = [
        "**Exercise 1.** Show that the sum of two even numbers is even, and that the product\n"
        "of two odd numbers is odd.",
        "**Exercise 2.** Compute the determinant of the matrix, and say for which values of a it\n"
        "can be inverted.",
        "**Proof.** Take a vector of the kernel. It is *not* zero, and *then* the family is not free,\n"
        "which is what was to be shown.",
        "Theorem 3 says that the sum converges, and so does the one of its squares, as seen in\n"
        "the first chapter of these notes.",
    ]
    assert figures.cut(showcase.notes_pdf(sheet)) == []


def test_a_deck_without_figures_is_asked_by_its_titles():
    lines = "the first point of the slide|and another one, a little longer|a third, to have enough words"
    text = [("text", 80, 400 - 40 * k, 20, f"- {x}") for k, x in enumerate(lines.split("|"))]
    titles = ["Gradient descent", "Learning rates", "Momentum", "Batch normalisation", "Weight decay"]
    found = figures.cut(showcase.slides_pdf([(t, text) for t in [*titles, "Questions?", "Outline"]]))
    assert found is not None and [(f.kind, f.caption) for f in found] == [("slide", t) for t in titles]
    word, x, y, w, h = found[0].labels[0]
    assert word == "Gradient descent" and x < 80 and y + h < 200 and w > 150
    assert figures.cut(showcase.slides_pdf([(t, text) for t in titles[:3]])) == []  # too few to choose from


def test_the_fonts_say_what_stands_out():
    for font, style in {
        "ABCDEF+CMBX12": "b",
        "CMTI10": "i",
        "CMMI10": "m",
        "CMSY8": "m",
        "NimbusRomNo9L-Medi": "b",
        "NimbusRomNo9L-MediItal": "bi",
        "LMSans10-Bold": "b",
        "Calibri-Bold": "b",
        "Arial-ItalicMT": "i",
        "CharterBT-Roman": "",
        "Helvetica": "",
        "": "",
    }.items():
        assert statements.style_of(font) == style, font
    assert statements._clean("de la loi interne") == "loi interne"
    assert statements._clean("sous-anneau de") == "sous-anneau"
    assert statements._clean("Euclidean) ball") == ""
    assert statements._worth("strictement croissante") and statements._worth("kernel")
    for voice in ("not", "Attention", "n'implique pas", "aikbk = 1", "II. Modules", "the", "Exercice 3"):
        assert not statements._worth(voice), voice


# -- set again for a phone ---------------------------------------------------------------------------


def _type(text: str, x: float, y: float, size: float = 10, style: str = "") -> list[statements.Sign]:
    """A line as the page writes it, each sign half as wide as it is tall."""
    out, apart = [], False
    for k, ch in enumerate(text):
        at = x + k * size / 2
        if ch != " ":
            low, top = y - statements.DOWN * size, y + statements.UP * size
            if style == "m":  # a formula's signs have boxes as tight as their ink
                low, top = y, y + 0.7 * size
            out.append(statements.Sign(ch, style, (at, low, at + size / 2, top), y, apart, size))
        apart = ch == " "
    return out


def _read(lines: Sequence[statements.Row], new: statements.Setting) -> list[int]:
    """The piece each sign of some lines went with, in the order the page is read."""
    out = []
    for r in lines:
        for s in r.signs:
            x, y = (s.box[0] + s.box[2]) / 2, (s.box[1] + s.box[3]) / 2
            there = [
                k for k, p in enumerate(new.pieces) if p.box[0] <= x <= p.box[2] and p.box[1] <= y <= p.box[3]
            ]
            assert len(there) == 1, s.text
            out += there
    return out


def _lines(new: statements.Setting, lines: Sequence[statements.Row]) -> list[str]:
    """What the new setting's lines say."""
    signs = [s for r in lines for s in r.signs]
    read = _read(lines, new)
    out: list[list[str]] = []
    left = 1e9
    for k, p in enumerate(new.pieces):
        if p.left <= left:
            out.append([])
        out[-1].append("".join(s.text for s, at in zip(signs, read, strict=True) if at == k))
        left = p.left
    return [" ".join(words) for words in out]


FILL = "some words that make a line of the page as long as its lines are in a book"


def test_what_belongs_to_a_word_goes_with_it():
    """A limit under its sum, a power, a matrix between its brackets, a hat: none is a line of its own."""
    text = [
        *_type(FILL, 60, 700),
        *_type("the sum", 60, 686),
        statements.Sign("S", "m", (99, 683, 108, 693), 686, True, 10),  # a sum hangs about its line
        *_type("n=0", 98, 677.5, 6, "m"),
        *_type("of x", 112, 686),
        *_type("k", 132, 690, 6, "m"),
        *_type("is said to be finite when all of its terms are there and small", 142, 686),
        *_type(FILL, 60, 664),
    ]
    lines = statements.rows(text)
    new = statements.setting(lines)
    assert new is not None
    said = _lines(new, lines)
    assert any("sum Sn=0 of xk is" in x for x in said), said


def test_a_line_of_formulas_is_not_what_stands_under_the_line_before():
    """It is as large as the text, and a line lower: read after it, not among it."""
    lines = statements.rows(
        [
            *_type(FILL, 60, 700),
            *_type("u+v=w.", 60, 688, 10, "m"),
            *_type("In the end the sum of the two is the third, and it is the only one there", 60, 676),
        ]
    )
    new = statements.setting(lines)
    assert new is not None
    read = _read(lines, new)
    assert read == sorted(read)
    assert _lines(new, lines)[1].endswith("book") and _lines(new, lines)[2].startswith("u+v=w.")


def test_a_formula_is_broken_where_tex_breaks_it():
    first = [*_type("One says that a map is", 60, 700), *_type("f : E", 180, 700, 10, "m")]
    first += [*_type("→ F", 210, 700, 10, "m"), *_type("when f", 235, 700), *_type("2", 265, 704, 6, "m")]
    first += [*_type("= f and that it is one of those of the page", 274, 700)]
    lines = statements.rows([*first, *_type(FILL, 60, 686)])
    new = statements.setting(lines)
    assert new is not None
    for line in _lines(new, lines):
        assert line[0] not in ":=→2,.)", line


def test_a_frame_goes_with_its_formula_and_a_wide_one_is_drawn_smaller():
    formula = _type("a+b+c+d+e+f+g+h+i+j+k+l+m+n+o+p+q+r+s+t+u+v+w+x+y+z=0", 90, 680, 10, "m")
    lines = statements.rows([*_type(FILL, 60, 700), *formula, *_type(FILL, 60, 660)])
    frame = (86.0, 674.0, 360.0, 692.0)
    new = statements.setting(lines, [frame, (40.0, 640.0, 50.0, 720.0)])  # and a bar down the side
    assert new is not None
    [framed] = [p for p in new.pieces if p.scale < 1]
    assert framed.box[0] <= 86 and framed.box[3] >= 692  # the frame too
    assert framed.left >= 0 and framed.left + (framed.box[2] - framed.box[0]) * framed.scale <= new.width
    # A frame around some words of a line keeps them together.
    lines = statements.rows([*_type(FILL, 60, 700), *_type(FILL, 60, 686)])
    around = (lines[1].signs[4].box[0] - 1, 681.0, lines[1].signs[12].box[2] + 1, 698.0)
    new = statements.setting(lines, [around])
    assert new is not None and any(p.box[0] <= around[0] and p.box[2] >= around[2] for p in new.pieces)
    # What is drawn among the words and holds none of them is a drawing: the page keeps it as it is.
    assert statements.setting(lines, [(200.0, 660.0, 260.0, 720.0)]) is None


def test_letters_are_as_large_as_their_font_says_and_accents_go_with_them():
    drawn = [*_type("D", 60, 700), *_type("´", 65, 700, 10, "m"), *_type("efinition", 65, 700)]
    said = statements._composed(drawn)
    assert "".join(s.text for s in said) == "Définition"
    hat = statements._composed([*_type("ˆ", 60, 700, 10, "m"), *_type("φ", 60, 700, 10, "m")])
    assert "".join(s.text for s in hat) == "ˆφ"  # a formula's, not a letter with an accent
    assert statements.size([statements.Row(700, said)]) == 10


def test_a_statement_ends_where_its_italics_end():
    page = [
        "**Theorem 7 (Pythagoras).** *In a triangle with a right angle the square of the longest*\n"
        "*side is the sum of the squares of the two others.*\n"
        "The next chapter uses it for vectors, where the angle is the one between the two of them.",
    ]
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    sheet = pdfium.PdfDocument(showcase.notes_pdf(page))[0]
    lines = statements.rows(statements.signs(sheet, raw, figures._upright(sheet)))
    [found] = statements.said(lines, 1, sheet.get_size(), [])
    assert found.name == "Pythagoras" and found.lines[-1].text.endswith("two others.")


def test_a_bibliography_and_an_exercise_ask_nothing():
    sheet = [
        "C. Szegedy, W. Liu and Y. Jia. **Going deeper with convolutions.** In the proceedings of a\n"
        "conference on computer vision and pattern recognition, 2015.",
        "**Mini-exercises.** Take the plane, and call the map that keeps one line and turns the other\n"
        "around a **symmetry**. Show that done twice it changes nothing.",
        "**Properties.** They follow from the definition, and are all that will be used of it in the\n"
        "chapters that come after this one.",
    ]
    assert figures.cut(showcase.notes_pdf(sheet)) == []


def test_a_word_is_hidden_with_its_other_endings_and_where_a_line_breaks_in_it():
    """Seen in a real lecture: the word was hidden, and stood a line below, broken over two."""
    page = [
        "**Definition 2.** A group is of *finite type* when some of its elements, finite in number, make\n"
        "all of the others. A group inside another need not be of finite\n"
        "type, nor is every one of them commutative. Two *orthogonal vectors* are apart.",
        "**Definition 3.** An *orthogonal* family has all its vectors apart: two by two, orthogonally, as\n"
        "the ones of the page before. There are other orthogonals than these.",
    ]
    found = figures.cut(showcase.notes_pdf(page))
    assert found is not None
    first, then = found
    # Once whole, once in two halves at the lines' ends (as many as the new setting leaves apart).
    assert 2 <= sum(label[0] == "finite type" for label in first.labels) <= 4
    assert sum(label[0] == "orthogonal" for label in then.labels) == 3  # orthogonally, orthogonals


def test_small_print_is_left_out_when_there_is_enough_else(monkeypatch):
    whole = figures.find(showcase.demo_notes())
    real, seen = figures._set_again, []

    def fails(some):
        def again(page, said, marks):
            seen.append(said)
            return None if len(seen) <= some else real(page, said, marks)

        return again

    monkeypatch.setattr(figures, "SMALL", 20)
    monkeypatch.setattr(figures, "_set_again", fails(3))
    assert len(whole) == 12 and len(figures.find(showcase.demo_notes())) == 9
    seen.clear()
    monkeypatch.setattr(figures, "_set_again", fails(12))
    kept = figures.find(showcase.demo_notes())
    assert len(kept) == 12 and all(f.width > figures.SET_WIDE for f in kept)  # small, but all there is


def test_a_statement_is_set_again_with_every_sign_and_its_words_where_they_went():
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    page = pdfium.PdfDocument(showcase.demo_notes())[0]
    lines = statements.rows(statements.signs(page, raw, figures._upright(page)))
    found = statements.said(lines, 1, page.get_size(), [])
    assert len(found) == 12
    for said in found:
        new = statements.setting(said.lines)
        assert new is not None
        wide = said.box[2] - said.box[0]
        assert new.width < 0.9 * wide and new.height > said.box[3] - said.box[1]
        # Every sign goes with one piece, in the order it is read, and none over another.
        read = _read(said.lines, new)
        assert read == sorted(read) and set(read) == set(range(len(new.pieces)))
        for a, b in zip(new.pieces, new.pieces[1:], strict=False):
            right = a.left + a.box[2] - a.box[0]
            assert b.left >= right - 0.01 or b.top > a.top + 5
        for p in new.pieces:
            assert p.left >= 0 and p.left + p.box[2] - p.box[0] <= new.width + 0.01
        # What is hidden is as wide as the words are, on one line or two.
        for _word, places in said.words:
            for place in places:
                there = new.places(place)
                assert 1 <= len(there) <= 2
                across = sum(right - left for left, _t, right, _b in there)
                assert 0.8 < across / (place[2] - place[0]) < 1.1
    for f in figures.cut(showcase.demo_notes()) or []:
        assert f.width == figures.SET_WIDE and len(f.png) < figures.WEIGHT


# -- the game ----------------------------------------------------------------------------------------


def _student(root: Path) -> service.Subscription:
    """A student whose course was read from the made-up Moodle: its drawings and its notes."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    index = service.topic_courses(sub).index(COURSE)
    address = f"{showcase.DEMO_MOODLE}/course/view.php?id={showcase.DEMO_COURSES['2']}"
    sub = service.link_moodle_course(sub, index, {"address": address})
    sub = service.connect_moodle_key(sub, showcase.DEMO_KEY, call=showcase.demo_moodle_call, now=NOW)
    sub, _summary = service.read_moodle_course(
        root, sub, index, call=showcase.demo_moodle_call, fetch=showcase.demo_fetch_file, now=NOW, ai=False
    )
    service.save_subscription(root, sub)
    return sub


def test_a_word_is_hidden_wherever_it_stands_and_asked_among_others_of_its_kind(tmp_path):
    sub = _student(tmp_path)
    found = service._figure_rows(tmp_path, sub)
    rng = random.Random(3)
    named = {"Rank theorem", "Spectral theorem", "Cayley-Hamilton theorem", "Steinitz exchange lemma"}
    asked = 0
    for piece in (f for f in found if f["kind"] == "said"):
        made = service._said_round(piece, 0, found, rng)
        assert made is not None and len(made["options"]) == 4
        [right] = [o["text"] for o in made["options"] if o["right"]]
        assert right.casefold() == piece["labels"][0][0].casefold()
        others = {o["text"] for o in made["options"]} - {right}
        assert (others <= named) == bool(piece["caption"])  # a name among names, a word among words
        places = [x for x in piece["labels"] if x[0].casefold() == right.casefold()]
        assert len(made["masks"]) == len(places) and all(m["asked"] for m in made["masks"])
        asked += 1
    assert asked == 12


def test_the_course_then_the_lecture_then_the_round(tmp_path):
    """The owner: "it should ask you the course and then from the course the topic, or lecture, and then
    go and retrieve from that"."""
    sub = _student(tmp_path)
    view = service.lectures_view(tmp_path, sub, NOW)
    assert view["course"] == COURSE and view["ready"] and not view["waiting"]
    by_title = {x["title"]: x for x in view["lectures"]}
    assert {"The lectures' drawings", "Lecture notes on linear maps"} <= set(by_title)
    assert not any("sheet" in t or "exam" in t for t in by_title)  # they are on what the lectures were on
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        at = f"/p/{sub.token}/play/figures"
        page = unescape(web.get(at).text)
        assert "data-round " not in page and "Everything in this course" in page
        notes = by_title["Lecture notes on linear maps"]["key"]
        for title, x in by_title.items():
            assert f"<b>{title}</b>" in page and f"&lecture={x['key']}" in page
        page = unescape(web.get(f"{at}?course={COURSE}&lecture={notes}").text)
        assert page.count("data-round ") >= 4 and "<h1>Lecture notes on linear maps</h1>" in page
        # D345 (the owner: "literally the same as fill the gap"): not a word of its text is hidden here.
        assert "What goes in place of the question mark?" not in page.replace("/fig/", "")
        assert not re.search(r"/fig/[0-9a-f]{24}-[st]", page) and 'class="dw"' in page
        page = unescape(web.get(f"{at}?course={COURSE}&lecture=all").text)
        assert page.count("data-round ") == 10 and "<h1>Everything in this course</h1>" in page
        # That is Fill the gap, from the same lectures, without a card.
        page = unescape(web.get(f"/p/{sub.token}/play/gap?course={COURSE}").text)
        assert page.count("data-round ") == 10 and "of Lecture notes on linear maps" in page
        assert page.count("What goes in place of the question mark?") == 10 and "data-gap-modes" not in page
        name = next(f["id"] for f in service._figure_rows(tmp_path, sub) if f["kind"] == "said")
        assert name[25] == "s" and web.get(f"/p/{sub.token}/fig/{name}.png").status_code == 200


def test_a_file_cut_by_the_rules_before_is_cut_again_and_keeps_who_said_no_use(tmp_path):
    sub = _student(tmp_path)
    drawing = next(f["id"] for f in service._figure_rows(tmp_path, sub) if f["kind"] == "figure")
    service.flag_figure(tmp_path, sub, drawing)
    with service._store(tmp_path).connection() as db:  # as the version before left them
        db.execute("DELETE FROM file_figures WHERE id LIKE '%-s%'")
        db.execute("UPDATE cut_files SET rules = 1")
    key = service.course_key(COURSE)
    plans = {**sub.options["study_plans"]}
    plans[key] = {k: v for k, v in plans[key].items() if k != "cut"}
    old = service.update_subscription(
        tmp_path, sub.token, lambda s: service.replace(s, options={**s.options, "study_plans": plans})
    )
    assert old is not None
    index = service.topic_courses(old).index(COURSE)
    assert service.figures_due(tmp_path, old) == [index]
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    config.moodle_call, config.fetch_file = showcase.demo_moodle_call, showcase.demo_fetch_file
    with TestClient(create_app(config)) as web:
        assert "Lecture notes on linear maps" in web.get(f"/p/{sub.token}/play/figures").text
    now = service.load_subscription(tmp_path, sub.token)
    assert now is not None and service.figures_due(tmp_path, now) == []
    found = service._figure_rows(tmp_path, now)
    assert sum(f["kind"] == "said" for f in found) == 12 and drawing not in {f["id"] for f in found}


def test_a_file_that_could_not_be_cut_is_tried_at_the_next_look(tmp_path, monkeypatch):
    """AUDIT 253: the look that failed on a file marked its course done, so nobody tried again."""
    real, fails = figures.cut, [True]
    monkeypatch.setattr(service._figures, "cut", lambda data: None if fails[0] else real(data))
    sub = _student(tmp_path)
    index = service.topic_courses(sub).index(COURSE)
    assert service.figures_due(tmp_path, sub) == [index]
    fails[0] = False
    read, summary = service.read_moodle_course(
        tmp_path,
        sub,
        index,
        call=showcase.demo_moodle_call,
        fetch=showcase.demo_fetch_file,
        now=NOW,
        ai=False,
        again=True,
    )
    assert summary["unchanged"] and service.figures_due(tmp_path, read) == []
    assert service.lectures_view(tmp_path, read, NOW)["ready"]
