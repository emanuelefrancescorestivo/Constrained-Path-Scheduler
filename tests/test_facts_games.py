"""
D346: the games on what the lectures say, for a course of any subject whose cards nobody has made: Quiz, Mix,
True or false, Match, and in Pictures the line of time and the branches of a title. What is asked is what the
lecture says, one answer is right, and what a student finds of no use is not asked to them again.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import cards, coursefiles, facts, i18n, service, showcase, studyplan
from cps.drawings import told
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
COURSE = "Ethics & Philosophy of AI"
WAR = """The First World War

Dates to know
- 28 June 1914: assassination in Sarajevo
- April 1915: Treaty of London
- 1916: battle of Verdun
- October 1917: defeat of Caporetto
- 11 November 1918: armistice of Compiègne
- 28 June 1919: Treaty of Versailles

The home front
- Women's work in the factories
- Censorship and propaganda
- Rationing of bread and coal

The war at sea
- The blockade of Germany
- Submarines against merchant ships
- The battle of Jutland

The peace
- Reparations asked of Germany
- New states out of the old empires
- The League of Nations

Words of the war
Attrition: wearing the enemy down by losses, year after year
Trench: a ditch dug for soldiers to live and fight in
Armistice: an agreement to stop fighting before a treaty is signed
Conscription: compulsory service in the army for the young
Ultimatum: a last demand whose refusal means war
"""
CELL = """Cell division

Prophase
- The chromosomes condense
- The spindle forms
- The nucleolus dissolves

Telophase
- Two nuclei form
- The cytoplasm pinches in
"""


def _new(root: Path, **options: object) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW, **options)
    service.save_subscription(root, sub)
    return sub


def _read(root: Path, sub: service.Subscription, *files: tuple[str, str, str], course: str = COURSE) -> None:
    texts = [coursefiles.Read(title, week, text, coursefiles.kind_of(title)) for title, week, text in files]
    items = [f"file:{title}" for title, _week, _text in files]
    service._keep_texts(root, sub.token, service.course_key(course), texts, items, NOW)


def _web(root: Path) -> TestClient:
    config = Config(store=root, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


@pytest.fixture
def war(tmp_path):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Lecture 4", "2026-11-02", WAR), ("Lecture 5", "2026-11-09", CELL))
    return tmp_path, sub


SAID = {f.key: f for f in facts.read(WAR)} | {f.key: f for f in facts.read(CELL)}


# -- the questions -------------------------------------------------------------------------------------


def test_a_course_without_a_card_has_every_game(war):
    root, sub = war
    games = service.games_view(root, sub)
    for name in ("quiz", "mix", "truth", "match", "figures"):
        assert COURSE in [g["course"] for g in games[name]], name
    assert not cards.of(service._store(root), sub.token)


def _right(front: str, answer: str) -> bool:
    """Whether the lecture says so, told from its facts by another way than the game's."""
    if front in SAID:
        return answer in SAID[front].said
    return any(f.said == (front,) and f.key == answer for f in SAID.values())  # what is called so


def test_a_quiz_asks_what_the_lecture_says_and_one_answer_is_right(war):
    root, sub = war
    asked: Counter[str] = Counter()
    for _again in range(25):
        view = service.quiz_view(root, sub, NOW, COURSE)
        assert view["ready"] and view["said"] and view["count"] == 10
        assert len({r["fact"] for r in view["rounds"]}) == 10  # a thing once a round
        for r in view["rounds"]:
            rights = [o["text"] for o in r["options"] if o["right"]]
            assert len(rights) == 1 and 3 <= len(r["options"]) <= 4 and rights[0] == r["back"]
            assert [o["text"] for o in r["options"] if _right(r["front"], o["text"])] == rights
            assert len({o["text"] for o in r["options"]}) == len(r["options"]) and r["from"].startswith(
                "Lect"
            )
            asked[r["ask"]] += 1
            if r["ask"] == "In which year?":
                years = [int(o["text"]) for o in r["options"]]
                assert years == sorted(years) and len(years) == 4 and facts.GAP in r["front"]
    assert set(asked) == {
        "What is it?", "What is it called?", "In which year?", "Which of these is under this title?",
    }  # fmt: skip


def test_true_or_false_and_mix_say_true_of_what_is_said_alone(war):
    root, sub = war
    for _again in range(25):
        view = service.truth_view(root, sub, NOW, COURSE)
        assert view["ready"] and view["rounds"] == 10
        mixed = service.quiz_view(root, sub, NOW, COURSE, kind="mix")["rounds"]
        says = [*view["statements"], *(r for r in mixed if r["kind"] == "truth")]
        assert len(says) > 12
        for s in says:
            assert s["true"] == _right(s["front"], s["shown"]), s
            assert set(s["back"].split("; ")) <= set(SAID[s["front"]].said)


def test_match_pairs_terms_and_events_with_no_side_twice(war):
    root, sub = war
    for _again in range(25):
        view = service.match_view(root, sub, NOW, COURSE)
        assert view["ready"] and view["pairs"] == 6
        front, back = ({t["key"]: t["text"] for t in view[side]} for side in ("fronts", "backs"))
        assert len(set(front.values())) == len(set(back.values())) == 6
        events = {f.event: f.said[0] for f in SAID.values() if f.event}
        assert all(events.get(front[k]) == back[k] or _right(front[k], back[k]) for k in front)
        assert 2 <= sum(back[k].isdigit() for k in back) <= 4  # terms and dates in turn


def test_the_students_cards_come_first_and_a_week_is_a_round(war):
    root, sub = war
    store = service._store(root)
    cards.add(store, sub.token, COURSE, [(f"Question {k}", f"Answer {k}") for k in range(5)], NOW)
    view = service.quiz_view(root, sub, NOW, COURSE)
    assert sum("fact" not in r for r in view["rounds"]) == 5 and view["count"] == 10
    assert {w["value"] for w in view["weeks"]} == {"2026-11-02"}  # the other week says too little for one
    one = service.quiz_view(root, sub, NOW, COURSE, week="2026-11-02")
    assert {r["from"] for r in one["rounds"]} == {"Lecture 4"}


def test_what_was_asked_last_comes_back_last(war):
    root, sub = war
    first = service.quiz_view(root, sub, NOW, COURSE)
    keys = [r["key"] for r in first["rounds"]]
    sub = service.games_served(sub, keys, NOW)
    second = service.quiz_view(root, sub, NOW, COURSE)
    assert len({r["key"] for r in second["rounds"]} & set(keys)) < 5


def test_a_syllabus_and_a_sheet_of_exercises_ask_nothing(tmp_path):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Syllabus", "", WAR), ("Exercise sheet 3", "2026-11-02", WAR))
    key = service.course_key(COURSE)
    assert service._lecture_facts(tmp_path, sub, key) == [] and key not in service._fact_counts(tmp_path, sub)
    assert not service.quiz_view(tmp_path, sub, NOW, COURSE)["ready"]


def test_a_general_document_is_of_no_week(tmp_path):
    sub = _new(tmp_path)
    _read(tmp_path, sub, ("Glossary", "course", WAR), ("Lecture 5", "2026-11-09", CELL))
    view = service.quiz_view(tmp_path, sub, NOW, COURSE)
    assert view["ready"] and view["weeks"] == []


def test_the_versions_of_a_lecture_are_counted_once(tmp_path):
    sub = _new(tmp_path)
    twice = [coursefiles.Read("Lecture 4", "2026-11-02", WAR, "slides") for _copy in range(2)]
    key = service.course_key(COURSE)
    service._keep_texts(tmp_path, sub.token, key, twice, ["file:a", "file:b"], NOW)
    found = service._lecture_facts(tmp_path, sub, key)
    count = service._fact_counts(tmp_path, sub)[key]
    assert len(found) == len(facts.read(WAR)) == count["term"] + count["year"] + count["group"]


def test_made_up_years_are_near_and_never_the_right_one():
    rng = random.Random(4)
    for year in (1215, 1492, 1789, 1917, 2019):
        for _again in range(200):
            three = service._other_years(year, [year, year + 1], rng)
            assert len(set(three)) == 3 and year not in three and max(three) < 2030
            assert all(abs(y - year) <= (9 if year >= 1850 else 36 if year >= 1500 else 135) for y in three)


def test_a_course_linked_on_moodle_has_its_games_and_from_more_pages_than_are_kept(tmp_path):
    """The whole way, as a student's own link goes: the files read, no card, no model asked."""
    sub = service.finish_first_run(_new(tmp_path))
    call, now = showcase.demo_moodle_call, datetime(2026, 10, 7, 8, 0, tzinfo=UTC)
    sub = service.connect_moodle_key(
        sub, showcase.DEMO_KEY, call=call, now=now, site_text=showcase.DEMO_MOODLE
    )
    service.save_subscription(tmp_path, sub)
    algebra = service.topic_courses(sub).index("Algebra 3")
    service.plan_moodle_course(tmp_path, sub.token, algebra, call=call, now=now)
    before = "The lecture goes on and on, for a page and for another.\n" * 230
    assert len(before) > studyplan.TEXT_PER_FILE
    service.read_moodle_files(
        tmp_path,
        sub.token,
        algebra,
        call=call,
        fetch=lambda url, *, limit: (before + "\n" + WAR).encode(),
        clock=lambda: now,
    )
    sub = service.load_subscription(tmp_path, sub.token)
    with service._store(tmp_path).connection() as db:
        kept = [r[0] for r in db.execute("SELECT text FROM course_texts WHERE token = ?", (sub.token,))]
    assert kept and all(len(text) == studyplan.TEXT_PER_FILE and "Caporetto" not in text for text in kept)
    view = service.quiz_view(tmp_path, sub, now, "Algebra 3")
    assert view["ready"] and view["said"] and not cards.of(service._store(tmp_path), sub.token)
    assert any("Caporetto" in str(r) or "Verdun" in str(r) for _again in range(20)
               for r in service.quiz_view(tmp_path, sub, now, "Algebra 3")["rounds"])  # fmt: skip


# -- no use, and what was read before --------------------------------------------------------------------


def test_what_is_of_no_use_is_not_asked_again_to_who_said_so(war):
    root, sub = war
    with _web(root) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/quiz?course={COURSE.replace('&', '%26')}").text)
        flags = re.findall(r'data-fig-flag="(fact:[0-9a-f]{10})"', page)
        assert len(flags) == 10 and f'data-flag="/p/{sub.token}/play/figures/flag"' in page
        address = f"/p/{sub.token}/play/figures/flag"
        assert web.post(address, data={"figure": flags[0]}).json() == {"flagged": True}
        assert web.post(address, data={"figure": "fact:nonsense"}).status_code == 400
    now = service.load_subscription(root, sub.token)
    assert now is not None and now.options["facts_off"] == [flags[0].removeprefix("fact:")]
    key = service.course_key(COURSE)
    left = {x["fact"].id for x in service._lecture_facts(root, now, key)}
    assert left == {f.id for f in SAID.values()} - set(now.options["facts_off"])
    assert len(service._lecture_facts(root, _new(root), key)) == 0  # a stranger has none of this course's


def test_a_store_from_before_is_told_when_the_server_starts(war, tmp_path_factory):
    root, sub = war
    with service._store(root).connection() as db:
        db.execute("ALTER TABLE course_texts DROP COLUMN facts")
    path = tmp_path_factory.mktemp("again")
    (path / "cps.sqlite").write_bytes((root / "cps.sqlite").read_bytes())
    assert COURSE not in [g["course"] for g in service.games_view(path, sub)["quiz"]]
    assert service.mark_texts(path) == 2 and service.mark_texts(path) == 0
    assert COURSE in [g["course"] for g in service.games_view(path, sub)["quiz"]]
    assert service.quiz_view(path, sub, NOW, COURSE)["ready"]


# -- pictures of what a lecture says ----------------------------------------------------------------------


def _spots(svg: str) -> list[tuple[bool, str]]:
    found = re.findall(r'<g class="spot"[^>]*data-right="(\d)" aria-label="([^"]*)"', svg)
    return [(r == "1", unescape(name)) for r, name in found]


EVENTS = [(1914, "Sarajevo"), (1915, "Treaty of London"), (1916, "Verdun"), (1917, "Caporetto"),
          (1918, "Compiègne"), (1918, "Vittorio Veneto"), (1919, "Versailles")]  # fmt: skip


def test_an_event_goes_between_the_years_around_it():
    rng = random.Random(7)
    for _again in range(300):
        asked = rng.choice(EVENTS)
        d = told.on_time(asked, [e for e in EVENTS if e != asked], rng)
        assert d is not None and d.tap and asked[1] in d.ask and str(asked[0]) not in d.ask
        years = [
            int(y) for y in re.findall(r'text-anchor="end">(\d{4})</text>', d.svg.split('class="after"')[0])
        ]
        assert years == sorted(years) and len(set(years)) == 4 and asked[0] not in years
        spots = _spots(d.svg)
        assert [right for right, _name in spots].count(True) == 1 and len(spots) == 5
        place = next(k for k, (right, _name) in enumerate(spots) if right)
        assert all(y < asked[0] for y in years[:place]) and all(y > asked[0] for y in years[place:])
        assert d.why.startswith(str(asked[0]))
    assert (
        told.on_time((1914, "Sarajevo"), [(1914, "The ultimatum"), (1915, "London"), (1916, "Verdun")], rng)
        is None
    )


def test_the_branch_to_cut_is_another_title_s():
    rng = random.Random(2)
    mine = ["striatum", "globus pallidus", "subthalamic nucleus", "substantia nigra"]
    for _again in range(100):
        d = told.branches("Basal ganglia", mine, "saccades", "Eye movements", rng)
        assert d is not None and sorted(_spots(d.svg))[-1] == (True, "saccades") and len(_spots(d.svg)) == 4
        assert {name for right, name in _spots(d.svg) if not right} <= set(mine)
        assert "Eye movements" in d.why and "Eye movements" not in d.ask
    assert told.branches("Basal ganglia", mine[:2], "saccades", "Eye movements", rng) is None


def test_a_point_goes_under_its_own_title():
    rng = random.Random(3)
    others = [
        ("Eye movements", ["saccades", "smooth pursuit"]),
        ("Vestibular organs", ["otoliths", "canals"]),
    ]
    d = told.roots("striatum", "Basal ganglia", others, ["striatum", "nucleus accumbens", "pallidum"], rng)
    assert d is not None and [n for right, n in _spots(d.svg) if right] == ["Basal ganglia"]
    assert len(_spots(d.svg)) == 3 and "striatum" not in d.svg.split("</svg>")[0].split(">", 1)[1]
    assert told.roots("striatum", "Basal ganglia", others[:1], ["a", "striatum", "b"], rng) is None


def test_words_are_set_in_lines_a_phone_can_show():
    long = "Umiliazione della Germania, considerata responsabile della guerra e delle sue rovine"
    set_in = told.lines(long, 250, 14)
    assert set_in is not None and " ".join(set_in) == long and 2 <= len(set_in) <= told.LINES_MOST
    assert all(told._long(line, 14) <= 250 for line in set_in)
    assert told.lines(long * 3, 250, 14) is None and told.lines("x" * 80, 250, 14) is None


def test_pictures_draws_a_lecture_that_has_no_graph(war):
    root, sub = war
    choice = service.lectures_view(root, sub, NOW, COURSE)
    assert choice["ready"] and not choice["by_subject"]
    [lecture] = [x for x in choice["lectures"] if x["title"] == "Lecture 4"]
    assert lecture["about"] == ["Its dates", "What is under each title"]
    kinds: Counter[str] = Counter()
    for _again in range(20):
        view = service.figures_view(root, sub, NOW, COURSE, lecture=lecture["key"])
        assert view["ready"] and view["said"] == view["count"] >= 5 and view["graphs"] == 0
        assert len({r["fact"] for r in view["rounds"]}) == view["count"]
        for r in view["rounds"]:
            spots = _spots(r["drawing"].svg)
            assert sum(right for right, _name in spots) == 1 and r["key"][1] in "ebr"
            kinds[r["key"][1]] += 1
    assert set(kinds) == set("ebr")


def test_a_course_with_drawings_of_its_subject_has_half_of_each(tmp_path):
    sub = _new(tmp_path)
    spectral = "An eigenvector of A keeps its line: Av is a multiple of v, and that is its eigenvalue. " * 12
    slides = "\n\n".join(
        "\n- ".join(slide)
        for slide in (
            ("Symmetric matrices", "real eigenvalues", "an orthonormal basis", "the spectral theorem"),
            ("Quadratic forms", "positive definite", "negative definite", "indefinite"),
            ("Orthogonal bases", "Gram-Schmidt", "the QR factorisation", "inner products"),
            ("Projections", "idempotent matrices", "the least squares line", "distance from a plane"),
        )
    )
    _read(tmp_path, sub, ("Lecture 5", "2026-11-09", spectral + "\n\n" + slides), course="Algebra 3")
    for _again in range(10):
        view = service.figures_view(tmp_path, sub, NOW, "Algebra 3", lecture="all")
        assert view["count"] == view["drawn"] + view["said"] and view["graphs"] == 0
        assert view["said"] == 4 and view["drawn"] >= 5


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
def test_the_pages_open_in_each_language(war, lang):
    root, sub = war
    sub = service.set_language(sub, lang, now=NOW)
    service.save_subscription(root, sub)
    course = COURSE.replace("&", "%26")
    with _web(root) as web:
        for page in ("quiz", "quiz?kind=mix", "truth", "match", "figures", "figures?lecture=all"):
            joint = "&" if "?" in page else "?"
            answer = web.get(f"/p/{sub.token}/play/{page}{joint}course={course}")
            assert answer.status_code == 200, page
        page = unescape(answer.text)
        with i18n.use(lang):
            assert i18n._("From {title}", title="Lecture 4") in page
            assert (
                i18n._("The lines of time and the branches are what your lectures say, in their own words.")
                in page
            )


def test_who_has_no_moodle_is_told_where_the_questions_come_from(tmp_path):
    sub = _new(tmp_path)
    with _web(tmp_path) as web:
        for game in ("quiz", "truth", "match"):
            page = unescape(web.get(f"/p/{sub.token}/play/{game}").text)
            assert "Link your Moodle, and the questions come from your lectures too." in page
