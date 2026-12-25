"""
D345: Pictures, the game on drawings alone (the owner: "literally the same as fill the gap game", "perchance
we can make images of our own based on the lectures"): what a course is about, from the lectures the app read,
else from its topics, else from its name; the round; the page. The drawings and their answers are checked in
`test_drawings`.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import cards, coursefiles, drawings, i18n, service, showcase
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
ALGEBRA = "Algebra 3"
SPECTRAL = (
    "Eigenvalues and eigenvectors. A non-zero vector v is an eigenvector of A when Av is a multiple of v; "
    "that multiple is its eigenvalue. The eigenvalues are the roots of the characteristic polynomial. A "
    "symmetric matrix has a basis of eigenvectors that is orthonormal: the spectral theorem. "
)
SEATING = "Where the seminar meets, how it is marked, whom to write to and when the office is open. "


def _new(root: Path) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(root, sub)
    return sub


def _read(root: Path, sub: service.Subscription, *files: tuple[str, str, str], course: str = ALGEBRA) -> None:
    """The texts of a course's files as the app keeps them, from (title, week, text)."""
    texts = [coursefiles.Read(title, week, text, coursefiles.kind_of(title)) for title, week, text in files]
    items = [f"file:{title}" for title, _week, _text in files]
    service._keep_texts(root, sub.token, service.course_key(course), texts, items, NOW)


def _web(root: Path) -> TestClient:
    return TestClient(
        create_app(
            Config(store=root, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
        )
    )


# -- what a course is about --------------------------------------------------------------------------


def test_a_lecture_gives_the_drawings_of_what_it_is_about(tmp_path):
    sub = _new(tmp_path)
    _read(
        tmp_path,
        sub,
        ("Lecture 5", "2026-11-09", SPECTRAL * 4),
        ("Lecture 1: welcome", "2026-09-07", SEATING * 9),
    )
    view = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)
    assert (
        [x["title"] for x in view["lectures"]] == ["Lecture 5"] and view["ready"] and not view["by_subject"]
    )
    assert "Eigenvectors" in view["lectures"][0]["about"] and len(view["lectures"][0]["about"]) <= 3
    assert view["bare"] == 1  # said in a line, so that nobody looks for it
    played = service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture=view["lectures"][0]["key"])
    asked = Counter(r["key"] for r in played["rounds"])
    assert played["ready"] and played["graphs"] == 0 and played["lecture_title"] == "Lecture 5"
    assert (
        set(asked) <= {f"d{k}" for k in drawings.about(SPECTRAL * 4, "Lecture 5")}
        and "deigenvectors" in asked
    )


def test_a_lecture_on_one_thing_is_played_with_what_is_beside_it(tmp_path):
    sub = _new(tmp_path)
    _read(
        tmp_path, sub, ("Heaps", "2026-11-09", "The heap property. A max-heap, a min-heap, and heapify. " * 8)
    )
    [lecture] = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)["lectures"]
    assert lecture["about"] == ["Heaps"]
    for _again in range(5):
        view = service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture=lecture["key"])
        asked = Counter(r["key"] for r in view["rounds"])
        assert view["ready"] and view["count"] == 5 and asked["dheap"] == 3  # new numbers each time
        assert all("computing" in drawings.SCENES[k[1:]].subjects for k in asked)
        assert len({r["drawing"].ask + r["drawing"].svg for r in view["rounds"]}) == 5


def test_a_sheet_of_exercises_is_on_what_the_lectures_were_on(tmp_path):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Exercise sheet 4", "2026-11-09", SPECTRAL * 4))
    view = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)
    assert view["lectures"] == [] and view["bare"] == 0


def test_until_a_lecture_is_read_the_topics_say_it(tmp_path):
    sub = _new(tmp_path)
    index = service.topic_courses(sub).index(ALGEBRA)
    text = (
        "Week 1: Vector subspaces\nWeek 2: Eigenvalues and eigenvectors\nWeek 3: History of the word algebra"
    )
    sub = service.save_course_topics(tmp_path, sub, index, text, share=False)
    service.save_subscription(tmp_path, sub)
    view = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)
    assert {x["title"] for x in view["lectures"]} == {"Vector subspaces", "Eigenvalues and eigenvectors"}
    assert not view["by_subject"] and view["bare"] == 0
    key = next(x["key"] for x in view["lectures"] if x["title"] == "Vector subspaces")
    played = service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture=key)
    asked = Counter(r["key"] for r in played["rounds"])
    # Subspaces are asked one way, so once; then what the course is about besides, then algebra's others.
    assert played["ready"] and asked["dsubspace"] == asked["deigenvectors"] == 1 and len(asked) == 5
    # A lecture read takes the topics' place: what was taught, not what was announced.
    _read(tmp_path, sub, ("Lecture 5", "2026-11-09", SPECTRAL * 4))
    assert [x["title"] for x in service.lectures_view(tmp_path, sub, NOW, ALGEBRA)["lectures"]] == [
        "Lecture 5"
    ]


def test_a_course_known_by_its_name_alone_has_its_subjects_drawings(tmp_path):
    sub = _new(tmp_path)
    view = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)
    assert view["by_subject"] and view["ready"] and view["lectures"] == []
    assert view["pictures"] == len(drawings.of_subject(ALGEBRA))
    played = service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture="all")
    assert played["count"] == 10 and len({r["key"] for r in played["rounds"]}) == 10  # ten different ones
    # Read, the lectures speak for the course and its name no more: ethics is no law of its name.
    _read(tmp_path, sub, ("Lecture 1: welcome", "2026-09-07", SEATING * 9))
    view = service.lectures_view(tmp_path, sub, NOW, ALGEBRA)
    assert view["by_subject"] and view["bare"] == 1


def test_the_game_opens_on_a_course_that_was_read_then_on_one_with_topics(tmp_path):
    sub = _new(tmp_path)
    courses = service.topic_courses(sub)
    named = [g["course"] for g in service.games_view(tmp_path, sub)["figures"]]
    assert named == [c for c in courses if drawings.of_subject(c)]
    last, before = named[-1], named[-2]
    text = "Week 1: Gradient descent\nWeek 2: Hash tables"
    sub = service.save_course_topics(tmp_path, sub, courses.index(before), text, share=False)
    _read(tmp_path, sub, ("Lecture 2", "2026-11-09", SPECTRAL * 4), course=last)
    assert [g["course"] for g in service.games_view(tmp_path, sub)["figures"]][:2] == [last, before]
    assert service.figures_view(tmp_path, sub, NOW)["course"] == last


def test_what_a_file_is_about_is_worked_out_once_and_again_when_the_rules_change(tmp_path, monkeypatch):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Lecture 5", "2026-11-09", SPECTRAL * 4))
    key = service.course_key(ALGEBRA)
    with service._store(tmp_path).connection() as db:
        [(kept,)] = db.execute("SELECT drawn FROM course_texts").fetchall()
        assert kept.startswith(f"{drawings.RULES} ") and " eigenvectors " in kept
        db.execute("UPDATE course_texts SET drawn = ''")  # a file read before there were drawings
    times = []
    about = drawings.about
    monkeypatch.setattr(drawings, "about", lambda *a: times.append(a) or about(*a))
    assert "eigenvectors" in service._told(tmp_path, sub, key)["file:Lecture 5"][0]
    assert "eigenvectors" in service._told(tmp_path, sub, key)["file:Lecture 5"][0] and len(times) == 1
    monkeypatch.setattr(service, "_MARKS_NOW", (f"{drawings.RULES + 1} %", service._MARKS_NOW[1]))
    monkeypatch.setattr(drawings, "RULES", drawings.RULES + 1)
    service._told(tmp_path, sub, key)
    service._told(tmp_path, sub, key)
    assert len(times) == 2


def test_a_store_from_before_the_drawings_opens(tmp_path):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Lecture 5", "2026-11-09", SPECTRAL * 4))
    with service._store(tmp_path).connection() as db:
        db.execute("ALTER TABLE course_texts DROP COLUMN drawn")
    path = tmp_path / "again"  # opened afresh, as a server started on it
    path.mkdir()
    (path / "cps.sqlite").write_bytes((tmp_path / "cps.sqlite").read_bytes())
    assert service.lectures_view(path, sub, NOW, ALGEBRA)["lectures"][0]["about"]


# -- the round and the page --------------------------------------------------------------------------


def test_those_seen_longest_ago_come_first(tmp_path):
    sub = _new(tmp_path)
    every = drawings.of_subject(ALGEBRA)
    first = service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture="all")["rounds"]
    sub = service.games_served(sub, [r["key"] for r in first], NOW)
    then = {r["key"] for r in service.figures_view(tmp_path, sub, NOW, ALGEBRA, lecture="all")["rounds"]}
    assert {f"d{k}" for k in every} - {r["key"] for r in first} <= then


@pytest.mark.parametrize("lang", ["en", "it"])
def test_the_page_shows_the_drawings_and_what_each_teaches(tmp_path, lang):
    sub = service.set_language(_new(tmp_path), lang, now=NOW)
    service.save_subscription(tmp_path, sub)
    with _web(tmp_path) as web:
        at = f"/p/{sub.token}/play/figures?course={ALGEBRA}"
        page = unescape(web.get(at).text)
        with i18n.use(lang):
            assert f"<h1>{i18n._('Pictures')}</h1>" in page and i18n._("Drawings on this subject") in page
        page = web.get(f"{at}&lecture=all").text
        main = unescape(page.split("<main")[1])
        cards = re.split(r'<div class="truth-card[^"]*draw-card', main)[1:]
        assert len(cards) == main.count("data-round ") == 10 and "style=" not in main
        for card in cards:
            assert re.search(r'data-key="d[a-z-]+"', card) and "draw-why" in card
            assert card.count('data-right="1"') in (1, 2, 3) and card.count('data-right="0"') >= 2
            assert ("data-tap" in card) == ('class="spot"' in card)


def test_a_newcomer_has_a_game_to_play_before_any_card(tmp_path):
    sub = _new(tmp_path)
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}").text)
        assert f"/p/{sub.token}/play/figures" in page
        page = unescape(web.get(f"/p/{sub.token}/play").text)
        assert "Pictures" in page and "The games ask what your lectures say: <a href=" in page  # D346


def test_a_course_the_app_cannot_draw_says_so(tmp_path):
    sub = _new(tmp_path)
    law = "The law of contract: offer, acceptance and consideration, and what a court does when one fails. "
    _read(tmp_path, sub, ("Lecture 1", "2026-11-09", law * 9), course="Ethics & Philosophy of AI")
    sub = service.save_course_topics(
        tmp_path,
        sub,
        service.topic_courses(sub).index(ALGEBRA),
        "Week 1: The history of the word",
        share=False,
    )
    key = service.course_key(ALGEBRA)
    assert service._pictures(tmp_path, sub, key, []) == []
    view = service.lectures_view(tmp_path, sub, NOW, "Ethics & Philosophy of AI")
    assert view["lectures"] == [] and view["bare"] == 1
    # Its name says machines and people: what is drawn is that, and it is said that no lecture gave it.
    assert view["by_subject"] and view["pictures"] == len(drawings.of_subject("Ethics & Philosophy of AI"))


def test_formulas_of_the_cards_and_definitions_of_the_lectures_share_fill_the_gap(tmp_path):
    pytest.importorskip("pypdfium2")
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    index = service.topic_courses(sub).index(ALGEBRA)
    address = f"{showcase.DEMO_MOODLE}/course/view.php?id={showcase.DEMO_COURSES['2']}"
    sub = service.link_moodle_course(sub, index, {"address": address})
    sub = service.connect_moodle_key(sub, showcase.DEMO_KEY, call=showcase.demo_moodle_call, now=NOW)
    sub, _summary = service.read_moodle_course(
        tmp_path,
        sub,
        index,
        call=showcase.demo_moodle_call,
        fetch=showcase.demo_fetch_file,
        now=NOW,
        ai=False,
    )
    service.save_subscription(tmp_path, sub)
    alone = service.gap_view(tmp_path, sub, NOW, ALGEBRA)
    assert alone["count"] == 10 and {r["form"] for r in alone["rounds"]} == {"words"} and not alone["typed"]
    pairs = [
        (f"What is the formula of quantity {k}?", f"It is $\\frac{{a^{k}}}{{b_{k}}} + c = d_{k}$.")
        for k in range(2, 9)
    ]
    cards.add(service._store(tmp_path), sub.token, ALGEBRA, pairs, NOW, "2026-11-16")
    both = service.gap_view(tmp_path, sub, NOW, ALGEBRA)
    assert Counter(r["form"] for r in both["rounds"]) == {"words": 5, "formula": 5} and both["typed"]
    assert len({r["key"] for r in both["rounds"]}) == 10
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/gap?course={ALGEBRA}").text)
        assert page.count("data-round ") == 10 and "data-gap-modes" in page  # the formulas may be typed
        assert page.count("What goes in place of the question mark?") == 5
