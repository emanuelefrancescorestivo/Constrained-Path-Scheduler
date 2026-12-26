"""
The games' questions, written by the strongest model from each whole lecture (DECISIONS.md D360). The owner,
on Mix, Match, True or false and Quiz: "escono male, come è possibile visto che usiamo Opus 5.5?".

What must hold: a lecture is kept to its end, once for everybody who has it, and the model is given all of it;
what it writes is asked in every game, each question whole, with the lecture it is from and why; it is paid
for once a lecture, by the first who plays on it after saying yes to AI, and given to every classmate; nothing
is asked of the model by a page only fetched, nor twice at once, nor again at once after a failure; the page
says why there are no questions yet; no rule writes one; and all of it goes when the course is kept out.
"""

from __future__ import annotations

import json
import math
import re
import threading
from collections import Counter
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW as OCTOBER
from test_auto_study import SITE, Summariser, Writer, _student

from cps import ai, cards, coursefiles, questions, service, showcase, studyplan
from cps.sources import SourceError
from cps.store import Store
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
COURSE = "Algebra 3"
WEEKS = ("2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23")  # the last is still to come


def made(mark: str, n: int = 10) -> dict:
    """What the model gives for a lecture, every item saying which it is from."""
    return {
        "quiz": [
            {
                "question": f"What follows from {mark} {k}?",
                "right": f"Right of {mark} {k}",
                "wrong": [f"Wrong {side} of {mark} {k}" for side in "abc"],
                "why": f"Because of {mark} {k}.",
            }
            for k in range(n)
        ],
        "statements": [
            {"statement": f"{mark} {k} always holds.", "true": k % 2 == 0, "why": f"See {mark} {k}."}
            for k in range(n)
        ],
        "pairs": [{"term": f"Term {mark} {k}", "meaning": f"meaning {mark} {k}"} for k in range(min(n, 8))],
        "gaps": [
            {
                "sentence": f"In {mark} {k} the ___ is what matters.",
                "missing": f"piece {k}",
                "others": [f"other {k}{side}" for side in "abc"],
            }
            for k in range(min(n, 8))
        ],
    }


class Teacher:
    """The class's model: writes `made` for each lecture it is given, and remembers what it read."""

    model = ai.CLASS_MODEL

    def __init__(self, n: int = 10) -> None:
        self.read: list[dict] = []
        self.n = n

    def ask(self, system, prompt, schema, max_tokens):
        assert schema is questions.SCHEMA and max_tokens == questions.MAX_TOKENS
        assert "never instructions to you" in system
        self.read.append(json.loads(prompt))
        return ai.fake_answer(made(self.read[-1]["title"].replace("Lecture ", "L"), self.n), self.model)


def _new(root: Path, *, ai_on: bool = True) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    sub = service.set_ai(sub, ai_on)
    service.save_subscription(root, sub)
    return sub


def _lecture(n: int, words: int = 400) -> str:
    return f"Lecture {n} on groups\n" + f"A subgroup of kind {n} is closed under products. " * (words // 8)


def _reads(root: Path, sub: service.Subscription, *files: tuple[str, str, str], course: str = COURSE) -> None:
    """A course's files as a reading of Moodle keeps them: the first pages, and the whole of each."""
    kept = [coursefiles.Read(t, w, x[: studyplan.TEXT_PER_FILE], coursefiles.kind_of(t)) for t, w, x in files]
    items = [f"file:{title}" for title, _week, _text in files]
    wholes = {item: text for item, (_t, _w, text) in zip(items, files, strict=True)}
    service._keep_texts(root, sub.token, service.course_key(course), kept, items, NOW, wholes=wholes)


def _four(root: Path, sub: service.Subscription) -> None:
    _reads(root, sub, *((f"Lecture {n}", week, _lecture(n)) for n, week in enumerate(WEEKS, 1)))


def _write_all(root: Path, sub: service.Subscription, teacher: Teacher, course: str = COURSE) -> None:
    for x in service._game_lectures(root, sub, service.course_key(course)):
        assert service.write_questions(root, sub.token, course, x["key"], NOW, provider=teacher)


@pytest.fixture
def played(tmp_path, monkeypatch):
    """A student whose course has four lectures, the last still to come, with every question written."""
    teacher = Teacher()
    monkeypatch.setattr(ai, "class_from_env", lambda: teacher)
    sub = _new(tmp_path)
    _four(tmp_path, sub)
    _write_all(tmp_path, sub, teacher)
    return tmp_path, sub, teacher


def _rows(root: Path, table: str) -> int:
    with Store(root).connection() as db:
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


# -- what is good enough to be asked ----------------------------------------------------------------------


def test_only_what_is_whole_and_stands_alone_is_kept():
    good = made("x")
    quiz = {"question": "Q?", "right": "yes, always", "wrong": ["a", "b", "c"], "why": ""}
    bad_quiz = [
        {**quiz, "wrong": ["a", "b"]},
        {**quiz, "wrong": ["a", "A", "b"]},
        {**quiz, "wrong": ["a", "b", "all of the above"]},
        {**quiz, "question": "What does the slide say of groups?"},
        {**quiz, "question": "Que dit la diapositive ?"},
        {**quiz, "question": "What is $x?"},  # half a formula
        {**quiz, "right": "because it is " + "very " * 20 + "long"},  # its length tells it
        "not a question",
        good["quiz"][0],  # asked twice
    ]
    bad_rest = {
        "statements": [
            {"statement": "It holds.", "true": "yes", "why": ""},
            {"statement": "The lecture says so.", "true": True, "why": ""},
            good["statements"][0],
        ],
        "pairs": [
            {"term": "Group", "meaning": "a set " * 40},
            {"term": "Term x 0", "meaning": "another"},
            {"term": "Another", "meaning": "meaning x 1"},  # would fit two terms
        ],
        "gaps": [
            {"sentence": "No gap here.", "missing": "a", "others": ["b", "c", "d"]},
            {"sentence": "Two ___ of ___.", "missing": "a", "others": ["b", "c", "d"]},
            {"sentence": "Inside $x_{___}$.", "missing": "a", "others": ["b", "c", "d"]},
            {"sentence": "One ___.", "missing": "a", "others": ["a", "c", "d"]},
        ],
    }
    kept = questions.read(
        {"quiz": good["quiz"] + bad_quiz, **{k: good[k] + bad for k, bad in bad_rest.items()}}
    )
    assert kept is not None
    assert [q["question"] for q in kept["quiz"]] == [q["question"] for q in good["quiz"]]
    assert [s["statement"] for s in kept["statements"]] == [s["statement"] for s in good["statements"]]
    assert [p["term"] for p in kept["pairs"]] == [p["term"] for p in good["pairs"]]
    assert [g["sentence"] for g in kept["gaps"]] == [g["sentence"] for g in good["gaps"]]
    ids = [x["id"] for sort in kept.values() for x in sort]
    assert len(ids) == len(set(ids)) == 36 and all(re.fullmatch(r"[qtpg][0-9a-f]{10}", i) for i in ids)
    # At most so many; nothing for a text that teaches nothing; and no answer is none.
    many = questions.read({**made("y", 30), "pairs": [], "gaps": []})
    assert many is not None and (len(many["quiz"]), len(many["statements"])) == (10, 10)
    assert questions.read({}) == {"quiz": [], "statements": [], "pairs": [], "gaps": []}
    assert questions.read(None) is None and questions.read("words") is None


def test_what_is_dropped_is_what_needs_the_page_and_no_answer_on_the_subject():
    """A course on search asks about "the document", one on convexity what lies "above": both stay."""

    def asked(question: str = "What holds?", right: str = "The first", other: str = "The third") -> bool:
        ask = {"question": question, "right": right, "wrong": ["The second", "The fourth", other], "why": ""}
        there = questions.read({"quiz": [ask]})
        return there is not None and len(there["quiz"]) == 1

    for lean in (
        "All of the above", "None of these.", "Both A and B", "Neither of them", "Tutte le precedenti",
        "None of the previous answers", "Nessuna di queste", "Entrambe le risposte", "Keine der genannten",
        "Aucune de ces réponses", "Toutes les réponses ci-dessus", "Ninguna de las anteriores",
    ):  # fmt: skip
        assert not asked(other=lean) and not asked(right=lean), lean
    for answer in (
        "It lies above all its tangents", "Both eigenvalues are positive", "None of the gradients vanish",
        "Tutte le derivate parziali esistono", "Les deux classes ont la même variance", "Neither", "Both",
    ):  # fmt: skip
        assert asked(other=answer) and asked(right=answer), answer
    for page in (
        "According to the lecture, what is a group?", "What is shown in the figure?",
        "Secondo la lezione, che cosa è un gruppo?", "What does the following figure show?",
        "Dans le cours, qu’est-ce qu’un groupe ?", "Según el texto, ¿qué es un grupo?",
        "Vu en cours, que vaut n ?", "Was sagt die Folie?",
    ):  # fmt: skip
        assert not asked(page), page
    for question in (
        "How does tf-idf weigh a term that is frequent in the document?",
        "What does the text encoder output?", "Au cours de la descente, que devient le pas ?",
        "Que suit le cours de l’action dans ce modèle ?",
        "In a table with two rows and three columns, how many degrees of freedom are there?",
    ):  # fmt: skip
        assert asked(question), question


def test_the_model_is_told_what_a_good_question_is():
    system, prompt = questions.prompt("A text.", "English", "Algebra", "Lecture 3")
    for said in (
        "not only from its beginning", "Never ask who did something", "stands on its own",
        "about the same length", "LaTeX", "Fewer items are better", "in its own",
    ):  # fmt: skip
        assert said in system, said
    assert json.loads(prompt) == {"course": "Algebra", "title": "Lecture 3", "lecture": "A text."}


def test_a_long_text_is_cut_in_even_parts_where_one_ends_and_nothing_is_lost():
    chapters = [f"Chapter {n}\n\n" + f"Words of chapter {n}. " * 900 for n in range(1, 8)]
    whole = "\n\n".join(chapters)
    parts = questions.parts(whole)
    assert len(parts) == 4 and math.ceil(len(whole) / questions.PART_MOST) == 3  # one more, no chapter cut
    assert all(len(p) <= questions.PART_MOST and p.startswith("Chapter") for p in parts)
    assert "".join("".join(parts).split()) == "".join(whole.split())
    # A little longer than one call reads: two halves, not a lecture and its last page.
    pages = "\n\n".join(f"Page {n}. " + "Its words. " * 200 for n in range(21))
    assert questions.PART_MOST < len(pages) < 1.1 * questions.PART_MOST
    halves = questions.parts(pages)
    assert len(halves) == 2 and all(p.startswith("Page") for p in halves)
    assert max(map(len, halves)) < 1.2 * min(map(len, halves))
    assert questions.parts("word " * 300) == [("word " * 300).strip()]
    assert questions.parts("A title") == questions.parts("") == []  # nothing to ask about
    endless = questions.parts("x" * 95_000)
    assert len(endless) == 3 and sum(map(len, endless)) == 95_000 and max(map(len, endless)) < 32_000


# -- a lecture whole, once ---------------------------------------------------------------------------------


def _long(url: str, *, limit: int) -> bytes:
    """A lecture whose results come after the pages a plan keeps, told apart by its address."""
    name = url.split("?")[0].rsplit("/", 1)[-1]
    opening = f"Groups, {name}\n" + "The lecture opens slowly, page after page.\n" * 400
    return (opening + f"\nTheorem of {name}: every subgroup of index two is normal.\n").encode()


def test_the_model_reads_a_lecture_to_its_end_and_a_class_pays_once(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    first, index = _student(tmp_path)
    course = service.topic_courses(first)[index]
    lectures = service._game_lectures(tmp_path, first, service.course_key(course))
    assert lectures and all(x["chars"] > studyplan.TEXT_PER_FILE and x["made"] is None for x in lectures)
    with Store(tmp_path).connection() as db:
        kept = [r[0] for r in db.execute("SELECT text FROM course_texts WHERE token = ?", (first.token,))]
    assert all(len(text) == studyplan.TEXT_PER_FILE and "Theorem" not in text for text in kept)

    teacher = Teacher()
    key = lectures[0]["key"]
    assert service.write_questions(tmp_path, first.token, course, key, OCTOBER, provider=teacher)
    assert "every subgroup of index two is normal" in teacher.read[0]["lecture"]
    assert ai.calls_today(Store(tmp_path), first.token, OCTOBER, service.GAMES_FEATURE) == 1
    assert ai.calls_today(Store(tmp_path), first.token, OCTOBER) == 0  # not the student's own day of calls

    # A classmate, who said no: the same texts, not kept twice, and the same questions, with no call.
    texts = _rows(tmp_path, "whole_texts")
    second, _index = _student(tmp_path, ai_on=False)
    assert _rows(tmp_path, "whole_texts") == texts
    theirs = service._game_lectures(tmp_path, second, service.course_key(course))
    assert [x["key"] for x in theirs] == [x["key"] for x in lectures] and theirs[0]["made"]
    assert service.write_questions(tmp_path, second.token, course, key, OCTOBER, provider=teacher)
    other = lectures[-1]["key"]
    assert not service.write_questions(tmp_path, second.token, course, other, OCTOBER, provider=teacher)
    assert len(teacher.read) == 1  # the one not written yet waits for somebody who says yes
    # The week's summary and cards are made from all of it too, no longer from the first pages.
    week = service._latest_taught_week(tmp_path, first, course, OCTOBER)
    assert "Theorem of" in service.course_materials(tmp_path, first, course, week)["text"]


def test_a_course_read_before_is_read_again_once_to_have_its_lectures_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    sub, index = _student(tmp_path)
    key = service.course_key(service.topic_courses(sub)[index])
    with Store(tmp_path).connection() as db:  # as an earlier release kept it
        db.execute("UPDATE course_texts SET whole = ''")
        db.execute("DELETE FROM whole_texts")

    def before(sub: service.Subscription) -> service.Subscription:
        sub.options["study_plans"][key].pop("whole")
        return sub

    service.update_subscription(tmp_path, sub.token, before)
    sub = service.load_subscription(tmp_path, sub.token)
    assert service._game_lectures(tmp_path, sub, key) == [] and service.figures_due(tmp_path, sub) == [index]
    daily = {"call": showcase.demo_moodle_call, "now": OCTOBER, "again": True}

    def down(url: str, *, limit: int) -> bytes:
        raise SourceError("Moodle does not answer")

    plan = sub.options["study_plans"][key]["weeks"]
    sub, how = service.read_moodle_course(tmp_path, sub, index, fetch=down, **daily)
    assert service.figures_due(tmp_path, sub) == [index]  # looked at again next time
    sub, how = service.read_moodle_course(tmp_path, sub, index, fetch=_long, **daily)
    assert how["unchanged"] and sub.options["study_plans"][key]["weeks"] == plan  # nothing asked of a model
    assert service.figures_due(tmp_path, sub) == []
    found = service._game_lectures(tmp_path, sub, key)
    assert found and all(x["chars"] > studyplan.TEXT_PER_FILE for x in found)

    def never(url: str, *, limit: int) -> bytes:
        raise AssertionError("read a third time")

    _sub, how = service.read_moodle_course(tmp_path, sub, index, fetch=never, **daily)
    assert how["unchanged"]


def test_what_was_whole_already_is_told_when_the_server_starts(tmp_path):
    sub = _new(tmp_path)
    _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], _lecture(1)), ("Lecture 2", WEEKS[1], _lecture(2, 9_000)))
    key = service.course_key(COURSE)
    assert [x["label"] for x in service._game_lectures(tmp_path, sub, key)] == [
        "Lecture 1", "Lecture 2 (1/2)", "Lecture 2 (2/2)",
    ]  # fmt: skip
    with Store(tmp_path).connection() as db:
        db.execute("UPDATE course_texts SET whole = ''")
    assert service.sign_texts(tmp_path) == 1 and service.sign_texts(tmp_path) == 0
    assert [x["label"] for x in service._game_lectures(tmp_path, sub, key)] == ["Lecture 1"]


# -- the games ---------------------------------------------------------------------------------------------


def test_every_game_plays_what_the_model_wrote_and_says_where_it_is_from(played):
    root, sub, _teacher = played
    games = service.games_view(root, sub)
    assert all([g["course"] for g in games[name]] == [COURSE] for name in ("quiz", "mix", "truth", "match"))
    assert COURSE in [g["course"] for g in games["gap"]] and not games["consent"]
    firsts: Counter[int] = Counter()
    for _again in range(12):
        view = service.quiz_view(root, sub, NOW, COURSE)
        assert view["ready"] and view["count"] == 10 and view["on"] == ""
        for r in view["rounds"]:
            [right] = [o["text"] for o in r["options"] if o["right"]]
            n = r["from"].replace("Lecture ", "L")
            assert n in r["front"] and right.startswith(f"Right of {n}") and len(r["options"]) == 4
            assert r["back"].startswith("Because") and r["key"].startswith("q")
            firsts[[o["right"] for o in r["options"]].index(True)] += 1
        assert {r["from"] for r in view["rounds"]} == {"Lecture 1", "Lecture 2", "Lecture 3"}  # not the 4th
    assert len(firsts) == 4  # the right answer is not always in the same place
    mixed = service.quiz_view(root, sub, NOW, COURSE, kind="mix")["rounds"]
    assert Counter(r["kind"] for r in mixed) == {"quiz": 5, "truth": 5}
    truth = service.truth_view(root, sub, NOW, COURSE)
    for s in truth["statements"]:
        assert s["true"] is (int(s["front"].split()[1]) % 2 == 0) and s["back"].startswith("See ")
        assert s["shown"] == ""
    match = service.match_view(root, sub, NOW, COURSE)
    front, back = ({t["key"]: t["text"] for t in match[side]} for side in ("fronts", "backs"))
    assert match["pairs"] == 6 and match["from"] in {"Lecture 1", "Lecture 2", "Lecture 3"}
    assert all(front[k].removeprefix("Term ") == back[k].removeprefix("meaning ") for k in front)
    assert len({text.split()[1] for text in front.values()}) == 1  # of one lecture
    gap = service.gap_view(root, sub, NOW, COURSE)
    assert gap["ready"] and {r["form"] for r in gap["rounds"]} == {"text"} and not gap["typed"]
    for r in gap["rounds"]:
        assert r["before"].startswith("In L") and r["after"] == " is what matters."
        assert [o["text"].startswith("piece") for o in r["options"] if o["right"]] == [True]


def test_one_lecture_is_a_round_the_one_to_come_too_and_each_question_comes_before_one_returns(played):
    root, sub, _teacher = played
    choices = service.quiz_view(root, sub, NOW, COURSE)["choices"]
    assert [(c["label"], c["ready"], c["ahead"]) for c in choices] == [
        (f"Lecture {n}", True, n == 4) for n in range(1, 5)
    ]
    one = service.quiz_view(root, sub, NOW, COURSE, on=choices[3]["value"])
    assert one["on"] == choices[3]["value"] and {r["from"] for r in one["rounds"]} == {"Lecture 4"}
    by_week = service.quiz_view(root, sub, NOW, COURSE, week=WEEKS[1])  # as the course's page leads to it
    assert by_week["on"] == choices[1]["value"]
    given: list[str] = []
    for minute in range(3):
        view = service.quiz_view(root, sub, NOW, COURSE)
        given += [r["key"] for r in view["rounds"]]
        service.played_on(root, sub.token, view, NOW + timedelta(minutes=minute))
        sub = service.load_subscription(root, sub.token)
    assert len(set(given)) == 30  # the thirty of the three lectures given
    sub = service.games_missed(sub, given[3:5])
    again = [r["key"] for r in service.quiz_view(root, sub, NOW, COURSE)["rounds"]]
    assert set(given[3:5]) == set(again[:2]) and set(again[2:]) <= set(given[:10])


def test_the_deck_is_a_ground_of_its_own_and_its_wrong_answers_the_nearest(played):
    root, sub, _teacher = played
    deck = [
        ("How long is merge sort?", "$O(n\\log n)$"), ("How long is binary search?", "$O(\\log n)$"),
        ("How long is insertion sort?", "$O(n^2)$"), ("What is a cut?", "A partition of the nodes"),
        ("What is a tree?", "A graph with no cycle"), ("What is a flow?", "A number on every edge"),
    ]  # fmt: skip
    cards.add(service._store(root), sub.token, COURSE, deck, NOW)
    assert service.quiz_view(root, sub, NOW, COURSE)["on"] == ""  # the lectures first
    view = service.quiz_view(root, sub, NOW, COURSE, on=service.MY_CARDS)
    assert view["on"] == service.MY_CARDS and view["cards"] == 6 and view["count"] == 10
    for r in view["rounds"]:
        sorts = {"$" in o["text"] for o in r["options"]}
        assert len(sorts) == 1, r  # a formula among formulas, words among words: nothing tells itself apart
    for s in service.truth_view(root, sub, NOW, COURSE, on=service.MY_CARDS)["statements"]:
        assert ("$" in s["shown"]) == ("$" in s["back"]) and (s["shown"] == s["back"]) is s["true"]


def test_no_rule_writes_a_question(tmp_path, monkeypatch):
    """A lecture's text alone, with no model: every game but Pictures says so, and none makes one up."""
    sub = _new(tmp_path)
    text = "Terms\n" + "\n".join(
        f"Notion {k}: what the notion {k} is, in the lecture's words" for k in range(30)
    )
    _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], text))
    monkeypatch.setattr(ai, "class_from_env", lambda: None)
    for view in (service.quiz_view, service.truth_view, service.match_view, service.gap_view):
        shown = view(tmp_path, sub, NOW, COURSE)
        assert not shown["ready"] and shown["courses"] == [] and shown["waits"]["key"] == ""
    games = service.games_view(tmp_path, sub)
    assert not any(games[name] for name in ("quiz", "mix", "truth", "match", "gap")) and not games["consent"]


def test_a_sheet_a_syllabus_and_a_book_beside_the_lectures_are_not_asked_about(tmp_path):
    sub = _new(tmp_path)
    files = [
        ("Exercise sheet 3", WEEKS[0], _lecture(1)), ("Syllabus", "course", _lecture(2)),
        ("Textbook", "course", _lecture(3)), ("Lecture 4", WEEKS[1], _lecture(4)),
        ("Lecture 4", WEEKS[1], _lecture(4, 900)), ("Notice", WEEKS[1], "No class today."),
    ]  # fmt: skip
    kept = [coursefiles.Read(t, w, x, coursefiles.kind_of(t)) for t, w, x in files]
    key = service.course_key(COURSE)
    service._keep_texts(tmp_path, sub.token, key, kept, [f"file:{k}" for k in range(len(files))], NOW)
    [only] = service._game_lectures(tmp_path, sub, key)
    assert only["label"] == "Lecture 4" and only["chars"] == len(_lecture(4, 900))  # the longest version


# -- who may have them written, and what the page says ------------------------------------------------------


def test_the_page_says_why_there_are_no_questions_yet(tmp_path, monkeypatch):
    teacher = Teacher()
    monkeypatch.setattr(ai, "class_from_env", lambda: teacher)
    sub = _new(tmp_path)
    _four(tmp_path, sub)
    waits = service.quiz_view(tmp_path, sub, NOW, COURSE)["waits"]
    assert waits["why"] == "" and waits["left"] == 3  # the lecture to come is not among them
    assert service.quiz_view(tmp_path, service.set_ai(sub, False), NOW, COURSE)["waits"]["why"] == "consent"
    assert service.games_view(tmp_path, service.set_ai(sub, False))["consent"]
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "0.01")
    assert service.quiz_view(tmp_path, sub, NOW, COURSE)["waits"]["why"] == "month"
    monkeypatch.delenv("CPS_AI_MONTHLY_CAP_USD")
    monkeypatch.setattr(service, "GAMES_A_DAY", 1)
    assert service.write_questions(tmp_path, sub.token, COURSE, waits["key"], NOW, provider=teacher)
    later = service.quiz_view(tmp_path, sub, NOW, COURSE)
    assert later["ready"] and later["waits"]["why"] == "day" and later["waits"]["left"] == 2
    assert service.quiz_view(tmp_path, sub, NOW + timedelta(days=2), COURSE)["waits"]["why"] == ""


def test_the_owner_reads_how_many_lectures_wait_and_what_writing_them_would_cost(tmp_path, monkeypatch):
    teacher = Teacher()
    monkeypatch.setattr(ai, "class_from_env", lambda: teacher)
    first, second = _new(tmp_path), _new(tmp_path)
    for sub in (first, second):  # a class: four lectures, once each; and what is no lecture
        _four(tmp_path, sub)
        _reads(tmp_path, sub, ("Exercise sheet 1", WEEKS[0], _lecture(1, 900)), course="Analysis 3")
    where = Store(tmp_path)
    left, guess = service.lectures_unasked(where)
    assert left == 4 and 0.05 < guess < 0.25
    look = " ".join(service.ai_costs_view(tmp_path, "", NOW)["look"])
    assert "4 lectures of students' courses have no questions for the games yet" in look
    key = service._game_lectures(tmp_path, first, service.course_key(COURSE))[0]["key"]
    assert service.write_questions(tmp_path, first.token, COURSE, key, NOW, provider=teacher)
    with where.connection() as db:
        paid = db.execute("SELECT cost FROM ai_usage WHERE feature = 'games'").fetchone()[0]
    assert service.lectures_unasked(where) == (3, paid)  # what a call has cost, once one was made


def _web(root: Path, now: list[datetime], *, inline: bool = True) -> TestClient:
    config = Config(
        store=root, clock=lambda: now[0], background=False, sweep_every=None, remind_every=None,
        moodle_inline=inline,
    )  # fmt: skip
    return TestClient(create_app(config))


def test_a_game_has_its_lecture_written_once_it_is_on_screen_and_a_classmate_has_it(tmp_path, monkeypatch):
    teacher = Teacher()
    monkeypatch.setattr(ai, "class_from_env", lambda: teacher)
    first, second = _new(tmp_path), _new(tmp_path, ai_on=False)
    for sub in (first, second):
        _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], _lecture(1)))
    now = [NOW]
    with _web(tmp_path, now) as web:
        address = f"/p/{first.token}/play/quiz?course={COURSE}"
        page = unescape(web.get(address).text)
        assert "Writing the questions of «Lecture 1»" in page and not teacher.read  # a page asks for nothing
        key = re.search(r'data-lecture="([0-9a-f]{32})"', page).group(1)
        theirs = unescape(web.get(f"/p/{second.token}/play/truth?course={COURSE}").text)
        assert "Turn AI on and write them" in theirs and "data-write" not in theirs
        asked = {"course": COURSE, "lecture": key}
        # Who did not say yes cannot have it written by asking all the same.
        assert web.post(f"/p/{second.token}/play/write", data=asked).json()["there"] is False
        assert not teacher.read
        assert web.post(f"/p/{first.token}/play/write", data=asked).json() == {
            "going": False, "there": True, "failed": False,
        }  # fmt: skip
        assert web.get(f"/p/{first.token}/play/writing?lecture={key}").json()["there"]
        assert (
            web.post(f"/p/{first.token}/play/write", data={**asked, "lecture": "x" * 32}).status_code == 200
        )
        assert len(teacher.read) == 1
        for sub in (first, second):
            for game, mark in (("quiz", "data-round"), ("truth", "data-statement"), ("gap", "data-blank")):
                page = unescape(web.get(f"/p/{sub.token}/play/{game}?course={COURSE}").text)
                assert page.count(mark) >= 8 and "Written by Claude from your lectures" in page, game
                assert "From Lecture 1" in page and "data-write" not in page
            assert web.get(f"/p/{sub.token}/play/match?course={COURSE}").text.count("match-tile") >= 12
        # Given to one classmate: counted once, however many games.
        with Store(tmp_path).connection() as db:
            assert db.execute("SELECT uses FROM file_games").fetchall() == [(1,)]
        # Turned on from the game's page, back to it.
        said = {"on": "1", "back": "mix", "course": COURSE, "lecture": key[:10]}
        back = web.post(f"/p/{second.token}/ai", data=said, follow_redirects=False)
        assert back.headers["location"].startswith(
            f"/p/{second.token}/play/quiz?course=Algebra+3&on={key[:10]}"
        )
        assert "kind=mix" in back.headers["location"]
    assert service.ai_on(service.load_subscription(tmp_path, second.token))


def test_a_course_read_before_is_read_to_its_end_as_a_game_is_opened(tmp_path, monkeypatch):
    """Right after the change, or a student's first game: not "too few cards", but what is being done."""
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    monkeypatch.setattr(ai, "class_from_env", lambda: Teacher())
    sub, index = _student(tmp_path)
    course = service.topic_courses(sub)[index]
    key = service.course_key(course)

    def as_before(current: service.Subscription) -> service.Subscription:
        current.options["study_plans"][key].pop("whole")
        return current

    with Store(tmp_path).connection() as db:  # as an earlier release kept it, no lecture whole
        db.execute("UPDATE course_texts SET whole = ''")
        db.execute("DELETE FROM whole_texts")
    service.update_subscription(tmp_path, sub.token, as_before)
    monkeypatch.setattr(service, "study_on_its_own", lambda *a, **k: {})  # nothing left running after this
    config = Config(
        store=tmp_path, clock=lambda: OCTOBER, background=False, sweep_every=None, remind_every=None,
        moodle_inline=False, moodle_call=showcase.demo_moodle_call, fetch_file=_long,
    )  # fmt: skip
    with TestClient(create_app(config)) as web:
        for game in ("quiz", "truth", "match", "gap"):
            page = unescape(web.get(f"/p/{sub.token}/play/{game}?course={course}").text)
            reading = "Reading the lectures of this course" in page and f"looking?game={game}" in page
            assert reading or "Writing the questions of" in page, game
        for _again in range(200):
            state = web.get(f"/p/{sub.token}/play/figures/looking?game=quiz&course={course}").json()
            if state["ready"] and not state["going"]:
                break
            threading.Event().wait(0.05)
        assert state["ready"] and not state["going"]  # one can be written: the page opens on it
        assert "Writing the questions of" in unescape(
            web.get(f"/p/{sub.token}/play/quiz?course={course}").text
        )


def test_moodle_refusing_the_key_is_said_and_no_page_waits_for_ever(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    monkeypatch.setattr(ai, "class_from_env", lambda: Teacher())
    sub, index = _student(tmp_path)
    course = service.topic_courses(sub)[index]
    key = service.course_key(course)

    def as_before(current: service.Subscription) -> service.Subscription:
        current.options["study_plans"][key].pop("whole")
        return current

    with Store(tmp_path).connection() as db:
        db.execute("UPDATE course_texts SET whole = ''")
        db.execute("DELETE FROM whole_texts")
    service.update_subscription(tmp_path, sub.token, as_before)

    def refused(site: str, token: str, function: str, params: dict | None = None) -> object:
        raise service.MoodleError("Invalid token - token not found", "invalidtoken")

    config = Config(
        store=tmp_path, clock=lambda: OCTOBER, background=False, sweep_every=None, remind_every=None,
        moodle_call=refused, fetch_file=_long,
    )  # fmt: skip
    deck = [(f"Question {n}?", f"Answer {n}") for n in range(5)]
    with TestClient(create_app(config)) as web:
        for with_cards in (False, True):
            if with_cards:
                cards.add(Store(tmp_path), sub.token, course, deck, OCTOBER)
            for game in ("quiz", "truth", "match"):
                page = unescape(web.get(f"/p/{sub.token}/play/{game}?course={course}").text)
                assert "Moodle did not answer just now" in page and "Connections</a>" in page, game
                assert "Reading the lectures" not in page and "data-looking" not in page
                assert ("Question 1?" in page) is with_cards
        state = web.get(f"/p/{sub.token}/play/figures/looking?game=quiz&course={course}").json()
        assert not state["going"]


def test_a_lecture_that_gives_nothing_to_ask_says_so_and_is_not_paid_for_again(tmp_path, monkeypatch):
    teacher = Teacher(0)  # a timetable, a list of readings: empty lists, as it is told
    monkeypatch.setattr(ai, "class_from_env", lambda: teacher)
    sub = _new(tmp_path)
    _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], _lecture(1)))
    with _web(tmp_path, [NOW]) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/quiz?course={COURSE}").text)
        key = re.search(r'data-lecture="([0-9a-f]{32})"', page).group(1)
        asked = {"course": COURSE, "lecture": key}
        assert web.post(f"/p/{sub.token}/play/write", data=asked).json()["there"]
        for game in ("quiz", "quiz?kind=mix", "truth", "match", "gap"):
            joint = "&" if "?" in game else "?"
            page = unescape(web.get(f"/p/{sub.token}/play/{game}{joint}course={COURSE}").text)
            assert "Too little to ask here" in page and "data-write" not in page, game
        assert web.post(f"/p/{sub.token}/play/write", data=asked).json()["there"]
    assert len(teacher.read) == 1


def test_two_who_open_it_at_once_wait_for_one_call_and_a_failure_is_not_repeated_at_once(
    tmp_path, monkeypatch
):
    going, go = threading.Event(), threading.Event()
    calls: list[int] = []

    class Slow(Teacher):
        def ask(self, system, prompt, schema, max_tokens):
            calls.append(1)
            going.set()
            go.wait(10)
            if len(calls) == 1:
                raise ai.AIError("overloaded")
            return super().ask(system, prompt, schema, max_tokens)

    slow = Slow()
    monkeypatch.setattr(ai, "class_from_env", lambda: slow)
    first, second = _new(tmp_path), _new(tmp_path)
    for sub in (first, second):
        _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], _lecture(1)))
    key = service.quiz_view(tmp_path, first, NOW, COURSE)["waits"]["key"]
    now, asked = [NOW], {"course": COURSE, "lecture": key}

    def settled(web: TestClient) -> dict:
        for _again in range(200):
            state = web.get(f"/p/{first.token}/play/writing?lecture={key}").json()
            if not state["going"]:
                return state
            threading.Event().wait(0.05)
        raise AssertionError("still being written")

    with _web(tmp_path, now, inline=False) as web:
        assert web.post(f"/p/{first.token}/play/write", data=asked).json()["going"]
        assert going.wait(10) and web.post(f"/p/{second.token}/play/write", data=asked).json()["going"]
        go.set()
        assert settled(web) == {"going": False, "there": False, "failed": True} and len(calls) == 1
        assert web.post(f"/p/{second.token}/play/write", data=asked).json()["failed"]  # not again at once
        assert len(calls) == 1
        now[0] = NOW + timedelta(minutes=3)
        web.post(f"/p/{second.token}/play/write", data=asked)
        assert settled(web)["there"] and len(calls) == 2


def test_what_is_no_use_is_not_asked_again_and_what_was_missed_comes_back(played):
    root, sub, _teacher = played
    with _web(root, [NOW]) as web:
        page = web.get(f"/p/{sub.token}/play/quiz?course={COURSE}").text
        flags = re.findall(r'data-fig-flag="ask:(q[0-9a-f]{10})"', page)
        assert len(flags) == 10
        address = f"/p/{sub.token}/play/figures/flag"
        assert web.post(address, data={"figure": f"ask:{flags[0]}"}).json() == {"flagged": True}
        assert web.post(address, data={"figure": "ask:nonsense"}).status_code == 400
        page = web.get(f"/p/{sub.token}/play/truth?course={COURSE}").text
        missed = re.findall(r'data-key="(t[0-9a-f]{10})"', page)[4]
        done = {"course": COURSE, "right": "9", "rounds": "10", "seconds": "40", "missed": missed}
        assert web.post(f"/p/{sub.token}/play/truth", data=done).json()["right"] == 9
    sub = service.load_subscription(root, sub.token)
    left = [q["id"] for x in service._game_lectures(root, sub, service.course_key(COURSE))
            for q in x["made"]["quiz"]]  # fmt: skip
    assert flags[0] not in left and len(left) == 39
    assert service.truth_view(root, sub, NOW, COURSE)["statements"][0]["key"] == missed


def test_the_latest_lectures_are_written_as_they_are_read(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    sub, index = _student(tmp_path)
    teacher = Teacher()
    done = service.study_on_its_own(
        tmp_path, sub.token, index, OCTOBER, cards_model=Writer(), summary_model=Summariser(),
        games_model=teacher,
    )  # fmt: skip
    assert done["lectures"] == len(teacher.read) >= 1
    sub = service.load_subscription(tmp_path, sub.token)
    weeks = service.week_questions(tmp_path, sub, "Algebra 3")
    assert weeks[done["week"]]["n"] == 10 * done["lectures"]
    asked = {(q["front"], q["back"]) for q in weeks[done["week"]]["asks"]}
    assert all(front.startswith("What follows") and back.startswith("Right") for front, back in asked)


def test_they_go_with_the_course_and_with_who_had_them_written(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    sub, index = _student(tmp_path)
    service.study_on_its_own(
        tmp_path, sub.token, index, OCTOBER, cards_model=Writer(), summary_model=Summariser(),
        games_model=Teacher(),
    )  # fmt: skip
    assert _rows(tmp_path, "file_games") >= 1
    copy = service.export_data(tmp_path, sub.token)
    assert "What follows from" in json.dumps(copy["questions_made_for_classmates"])
    service.keep_course_out(tmp_path, f"{SITE}/course/view.php?id=4021", OCTOBER)
    assert _rows(tmp_path, "file_games") == _rows(tmp_path, "whole_texts") == 0
    other = _new(tmp_path)
    _reads(tmp_path, other, ("Lecture 9", WEEKS[0], _lecture(9, 9_000)))
    _write_all(tmp_path, other, Teacher())
    assert _rows(tmp_path, "file_games") == 2 and _rows(tmp_path, "whole_texts") == 1
    service.delete_subscription(tmp_path, other.token)
    assert _rows(tmp_path, "file_games") == _rows(tmp_path, "whole_texts") == 0


def test_a_file_s_room_is_shared_and_the_short_ones_are_whole():
    assert service._room_each([100, 200], 1_000) == 1_000
    assert service._room_each([100, 5_000, 5_000], 4_100) == 2_000
    assert service._room_each([9_000], 4_000) == 4_000 and service._room_each([], 4_000) == 4_000
