"""
What a semester leaves (DECISIONS.md D395): the map of its courses kept when the next one starts, the
moment a course ends, its cards and "Your story". What must hold: nothing is offered before the exam, nor
of a course with too little behind it; the figure on a card is the forecast the app already gives; no mark
is ever on a card; what is drawn is drawn on the device and only its kind is told to the server; the map
outlives the plan it came from, which the next semester puts away.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import replace
from datetime import date, datetime, timedelta
from html import unescape
from itertools import pairwise
from pathlib import Path

import pytest

from cps import i18n, service, story
from cps.memory import FSRS_4_5, Grade, MemoryState
from tests.test_recap import EXAMPLES, START

STATIC = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static"
SCRIPTS = ("storycards.js", "storysky.js", "storyfilm.js", "trace.js", "handover.js")


@pytest.fixture(scope="module")
def ended() -> tuple[service.Subscription, datetime]:
    """A semester of two courses with every self-test answered, one in four "I forgot", two days after its
    last exam. Made once: a report plans again, and there are about a hundred."""
    sub = service.new_subscription(
        subjects=[
            service.SubjectSpec("Algebra 3", None, familiarity=3),
            service.SubjectSpec("Advanced Statistics", None, familiarity=3),
        ],
        start=START.date(),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    done: set[str] = set()
    while True:
        plan = service.PlanReport.from_dict(sub.plan)
        todo = [s for s in (*plan.history, *plan.sessions) if s.kind in ("review", "first review")]
        todo = sorted((s for s in todo if service.session_id(s) not in done), key=lambda s: s.start)
        if not todo:
            break
        done.add(service.session_id(todo[0]))
        end = datetime.fromisoformat(todo[0].end) + timedelta(minutes=1)
        said = "forgot" if len(done) % 4 == 0 else "most"
        sub = service.report_session(sub, service.session_id(todo[0]), said, now=end)
    after = max(datetime.fromisoformat(s.exam) for s in plan.subjects) + timedelta(days=2)
    return service.refresh_subscription(sub, now=after, reread=False), after


@pytest.fixture
def semester(ended, tmp_path) -> tuple[service.Subscription, datetime]:
    service.save_subscription(tmp_path, ended[0])
    return service.load_subscription(tmp_path, ended[0].token), ended[1]


def _exam(sub: service.Subscription, course: str) -> datetime:
    plan = service.PlanReport.from_dict(sub.plan)
    return next(datetime.fromisoformat(s.exam) for s in plan.subjects if s.name == course)


# -- the numbers and what is worth a word ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "en", "it", "fr", "es"),
    [
        (0, "zero", "zero", "zéro", "cero"),
        (1, "one", "uno", "un", "un"),
        (11, "eleven", "undici", "onze", "once"),
        (16, "sixteen", "sedici", "seize", "dieciséis"),
        (21, "twenty-one", "ventuno", "vingt et un", "veintiún"),
        (23, "twenty-three", "ventitré", "vingt-trois", "veintitrés"),
        (28, "twenty-eight", "ventotto", "vingt-huit", "veintiocho"),
        (35, "thirty-five", "trentacinque", "trente-cinq", "treinta y cinco"),
        (41, "forty-one", "quarantuno", "quarante et un", "cuarenta y un"),
        (70, "seventy", "settanta", "soixante-dix", "setenta"),
        (71, "seventy-one", "settantuno", "soixante et onze", "setenta y un"),
        (80, "eighty", "ottanta", "quatre-vingts", "ochenta"),
        (81, "eighty-one", "ottantuno", "quatre-vingt-un", "ochenta y un"),
        (99, "ninety-nine", "novantanove", "quatre-vingt-dix-neuf", "noventa y nueve"),
        (104, "104", "104", "104", "104"),
    ],
)
def test_a_theorem_writes_its_numbers_in_words(n, en, it, fr, es):
    assert [story.in_words(n, lang) for lang in ("en", "it", "fr", "es")] == [en, it, fr, es]


def test_no_two_numbers_are_said_the_same_and_volumes_are_in_roman():
    for lang in i18n.LANGUAGES:
        assert len({story.in_words(n, lang) for n in range(100)}) == 100, lang
    assert [story.roman(n) for n in (1, 3, 4, 9, 12)] == ["I", "III", "IV", "IX", "XII"]


def test_a_pause_a_return_and_a_stubborn_topic():
    monday = date(2026, 11, 2)
    days = [monday + timedelta(days=n) for n in (0, 1, 9, 10, 11, 12, 20)]
    exam = monday + timedelta(days=24)
    assert story.widest_gap(days, exam) == (monday + timedelta(days=2), monday + timedelta(days=8))
    assert story.widest_gap(days[:2], monday + timedelta(days=4)) is None  # two days off are no pause
    back = story.comeback(days)
    assert back == {"day": monday + timedelta(days=9), "empty": 7, "run": 4}
    assert story.comeback(days[:3]) is None  # a day after a pause is not yet a return

    def topic(name: str, answers: str) -> dict:
        log = [[(monday + timedelta(days=i)).isoformat(), int(a == "1")] for i, a in enumerate(answers)]
        return {"name": name, "log": log}

    hard = story.stubborn([topic("a", "0011"), topic("b", "000101"), topic("c", "00000")])
    assert hard == {"topic": "b", "missed": 4, "day": "2026-11-07"}
    course = {"topics": [topic("a", "11"), topic("b", "1"), topic("c", "01")]}
    assert story.can_prove(course) and not story.can_prove({"topics": course["topics"][:2]})


def test_the_curve_is_the_memory_models_own():
    """Two topics, one of three weeks of lectures: by hand, from the model's own steps."""
    topics = [story.Topic("a", 0.0, 2.0, 5.0, 0.0), story.Topic("b", 4.0, 3.0, 5.0, 4.0, weight=3.0)]
    answers = [story.Answer("a", 3.0, Grade.GOOD), story.Answer("b", 6.0, Grade.AGAIN)]
    after = FSRS_4_5.review(MemoryState(2.0, 5.0), 3.0, Grade.GOOD)
    lapsed = FSRS_4_5.review(MemoryState(3.0, 5.0), 2.0, Grade.AGAIN)
    r = FSRS_4_5.retrievability
    want = [
        r(2.0, 2.0) / 4,  # b is not taught yet, and counts all the same
        (r(2.0, after.stability) + 3 * r(1.0, 3.0)) / 4,
        (r(5.0, after.stability) + 3 * r(2.0, lapsed.stability)) / 4,
    ]
    got = story.curve(topics, answers, FSRS_4_5, [2.0, 5.0, 8.0])
    assert got == [round(100 * x) for x in want]
    held = story.held(topics, answers, FSRS_4_5, 5.0)
    assert set(held) == {"a", "b"} and held["a"][1] == pytest.approx(after.stability)
    assert set(story.held(topics, answers, FSRS_4_5, 2.0)) == {"a"}


# -- the map of a semester -------------------------------------------------------------------------------


def test_the_map_is_the_courses_topic_by_topic_and_agrees_with_the_forecast(semester, tmp_path):
    sub, after = semester
    plan = service.PlanReport.from_dict(sub.plan)
    volume = service.semester_volume(tmp_path, sub, after)
    recap = service.recap_view(tmp_path, sub, after)
    assert volume["n"] == 1 and volume["from"] == "2026-09-28" and volume["to"] == after.date().isoformat()
    assert len(volume["days"]) == recap["days"] and round(volume["minutes"] / 60) == recap["hours"]
    assert [c["name"] for c in volume["courses"]] == [s.name for s in plan.subjects]
    for course in volume["courses"]:
        exam = datetime.fromisoformat(course["exam"])
        assert course["topics"] == sorted(course["topics"], key=lambda t: t["week"])
        assert all(date.fromisoformat(d) <= exam.date() for t in course["topics"] for d, _ok in t["log"])
        # A value a day from the first lecture to the exam, and the last is what the app forecast for it.
        assert len(course["curve"]) == (exam.date() - date.fromisoformat(course["from"])).days + 1
        assert course["curve"][-1] == round(100 * service.recall_predicted(plan, course["name"]))
        assert all(0 <= v <= 100 for v in course["curve"])
    said = json.dumps(volume)
    assert sub.token not in said and "http" not in said


def test_a_missed_lecture_is_not_known_until_it_is_learned(semester, tmp_path):
    sub, after = semester
    before = service.semester_volume(tmp_path, sub, after)["courses"][0]
    specs = [dict(s) for s in sub.plan["specs"]]
    for s in specs:
        if s["subject"] == before["name"]:
            s["missed"] = True
    missed = replace(sub, plan={**sub.plan, "specs": specs})
    course = service.semester_volume(tmp_path, missed, after, sky=False)["courses"][0]
    assert course["topics"] == [] and set(course["curve"]) == {0}
    assert before["topics"] and before["curve"][-1] > 0


def test_the_map_outlives_the_plan_and_only_the_last_ones_are_kept(semester, tmp_path):
    sub, after = semester
    volume = service.semester_volume(tmp_path, sub, after)
    kinds = [c["kind"] for c in service.story_cards(tmp_path, sub, after)]
    ics = (EXAMPLES / "sample-semester.ics").read_bytes()
    nxt = service.start_next_semester(sub, ics=ics, now=after, volume=volume)
    assert nxt.options["volumes"] == [volume]
    # The same cards, from the map alone; and the new semester's exams are ahead: it adds none.
    assert [c["kind"] for c in service.story_cards(tmp_path, nxt, after)] == kinds
    assert service.finished_course(tmp_path, nxt, after) is None
    many = nxt
    for n in range(story.VOLUMES_KEPT + 1):
        many = service.start_next_semester(many, ics=ics, now=after, volume={**volume, "n": n})
    assert [v["n"] for v in many.options["volumes"]] == [*range(1, story.VOLUMES_KEPT + 1)]
    # Without one given (a plan with nothing studied) those kept stay.
    assert service.start_next_semester(nxt, ics=ics, now=after).options["volumes"] == [volume]
    assert service.semester_volume(tmp_path, replace(sub, plan=None), after) is None


# -- the cards -------------------------------------------------------------------------------------------


def test_no_card_before_an_exam_and_two_for_each_course_after(semester, tmp_path):
    sub, after = semester
    first = min((_exam(sub, c), c) for c in ("Algebra 3", "Advanced Statistics"))
    before = first[0] - timedelta(hours=1)
    # Before it, only the semester's sky, as far as it has come, and each course's constellation (D397, D398).
    kinds = ["sky", "skies", "atlas", "atlas"]
    assert [c["kind"] for c in service.story_cards(tmp_path, sub, before)] == kinds
    assert service.finished_course(tmp_path, sub, before) is None
    cards = service.story_cards(tmp_path, sub, after)
    kinds = ["theorem", "figure", "atlas"] * 2 + ["annals", "sky", "skies"]
    assert [c["kind"] for c in cards] == kinds
    assert [c["number"] for c in cards if c["kind"] == "theorem"] == ["Theorem 2.", "Theorem 1."]
    assert cards[3]["title"] == first[1]  # the first to end is the first theorem
    theorem, figure, atlas, annals = cards[3:7]
    assert atlas["title"] == first[1] and atlas["count"].startswith(f"{len(theorem['rows'])} stars of ")
    tested = [t for v in [service.semester_volume(tmp_path, sub, after)] for c in v["courses"]
              if c["name"] == first[1] for t in c["topics"] if t["log"]]  # fmt: skip
    assert len(theorem["rows"]) == len(tested)
    assert theorem["claim"].startswith(story.in_words(len(tested), "en").capitalize() + " topics")
    assert all(0 <= d <= theorem["span"] for row in theorem["rows"] for d, _ok in row["log"])
    assert figure["value"] % 5 == 0 and abs(figure["value"] - figure["curve"][-1]) <= 2
    assert "Estimated" in figure["foot"] and "measured" in theorem["time"]
    assert annals["volume"] == "Volume I" and len(annals["courses"]) == 2
    assert len({c["id"] for c in cards}) == len(cards)


def test_a_course_little_studied_or_little_held_has_nothing_to_show(semester, tmp_path):
    sub, after = semester
    volume = service.semester_volume(tmp_path, sub, after)
    course = volume["courses"][0]
    bare = {**course, "topics": [{**t, "log": []} for t in course["topics"]]}
    weak = {**volume["courses"][1], "curve": [*volume["courses"][1]["curve"][:-1], 40]}
    kept = replace(sub, plan=None, options={**sub.options, "volumes": [{**volume, "courses": [bare, weak]}]})
    kinds = [c["kind"] for c in service.story_cards(tmp_path, kept, after)]
    assert kinds == ["theorem", "atlas", "annals", "sky", "skies", "atlas"]


def test_a_mark_is_never_on_a_card(semester, tmp_path):
    sub, after = semester
    course = service.exam_questions(sub, after)[0]["course"]
    answered = service.answer_exam(sub, course, {"result": "passed", "mark": "27/30"}, now=after)
    for view in (
        service.story_cards(tmp_path, answered, after),
        service.story_view(tmp_path, answered, after),
        service.semester_volume(tmp_path, answered, after),
    ):
        assert "27/30" not in str(view) and "passed" not in str(view).lower()


def test_the_longest_session_is_a_card_at_once(semester, tmp_path):
    sub, after = semester
    now = after - timedelta(days=40)
    form = {"course": "Algebra 3", "title": "Exercises", "effort": "5", "progress": "4", "visibility": "me"}
    for minutes in ("50", "130"):
        sub, post = service.log_session(tmp_path, sub, {**form, "minutes": minutes}, now=now)
        with service._store(tmp_path).connection() as db:
            data = json.dumps({**post.data, "timed": minutes == "130" or minutes == "50"})
            db.execute("UPDATE posts SET data = ? WHERE id = ?", (data, post.id))
    cards = service.story_cards(tmp_path, sub, now)
    # No exam behind yet: what is of the semester so far.
    assert [c["kind"] for c in cards] == ["sky", "skies", "atlas", "atlas", "plate"]
    plate = cards[-1]
    assert plate["title"] == "2 h 10" and plate["minutes"] == 130 and plate["seed"] == post.id
    view = service.story_view(tmp_path, sub, now)
    assert view["figures"][0] == {"value": "2 h 10", "label": "longest focus"}
    assert view["next"]["course"] in ("Algebra 3", "Advanced Statistics")


def test_a_sheet_with_too_many_frames_thins_them_evenly_and_keeps_those_that_count():
    assert story.thinned(4, {3}, 35) == [0, 1, 2, 3]
    shown = story.thinned(100, {40, 41, 99}, 35)
    assert len(shown) == 35 and {40, 41, 99} <= set(shown) and shown == sorted(set(shown))
    assert max(b - a for a, b in pairwise(shown)) <= 5  # nowhere a stretch without a frame


def _spent(where, sub, now, sessions):
    """Sessions of made-up minutes, each (days before `now`, course, place, moments seen)."""
    for days, course, scene, seen in sessions:
        form = {
            "course": course,
            "title": "Exercises",
            "minutes": "50",
            "effort": "5",
            "progress": "4",
            "visibility": "me",
        }
        sub, post = service.log_session(where, sub, form, now=now - timedelta(days=days))
        with service._store(where).connection() as db:
            data = json.dumps({**post.data, "timed": True, "scene": scene, "moments": seen})
            db.execute("UPDATE posts SET data = ? WHERE id = ?", (data, post.id))
    return sub


def test_a_semester_is_a_contact_sheet_of_the_places_it_was_spent_in(semester, tmp_path):
    sub, after = semester
    first, last = sorted(_exam(sub, c) for c in ("Algebra 3", "Advanced Statistics"))
    one, two = ("Algebra 3", "Advanced Statistics")
    if _exam(sub, one) > _exam(sub, two):
        one, two = two, one
    before = [(after - exam).days + 1 for exam in (first, last)]
    # Nine sessions with a place: not enough for two strips, however many exams are behind.
    sub = _spent(tmp_path, sub, after, [(60 - k, one if k % 2 else two, "library", k % 4) for k in range(9)])
    assert not [c for c in service.story_cards(tmp_path, sub, after) if c["kind"] == "film"]
    sub = _spent(
        tmp_path, sub, after, [(before[0], one, "forest", 2), (before[1], two, "cafe", 3), (0, two, "sea", 0)]
    )
    film = next(c for c in service.story_cards(tmp_path, sub, after) if c["kind"] == "film")
    assert film["note"] == "two exams" and film["count"] == "12 sessions" and film["season"] == "Winter 2027"
    assert len(film["frames"]) == 12 and [f for f in film["frames"] if f[1]] == [
        ["places/forest-2.webp", 1],
        ["places/cafe-3.webp", 1],
    ]  # the last before each exam, and not the one after them
    assert film["frames"][0] == ["places/library-0.webp", 0] and film["frames"][-1] == [
        "places/sea-0.webp",
        0,
    ]
    assert all((STATIC / picture).is_file() for picture, _counts in film["frames"])
    # In the story beside the last exam circled, with its card; before any exam there is none.
    moment = next(m for m in service.story_view(tmp_path, sub, after)["moments"] if m["card"] == film["id"])
    assert moment["title"] == "Two exams" and moment["at"] == film["day"]
    early = service.story_cards(tmp_path, sub, first - timedelta(days=1))
    assert not [c for c in early if c["kind"] == "film"]


def test_a_contact_sheet_says_how_many_it_shows_and_outlives_the_plan(semester, tmp_path):
    sub, after = semester
    days = [(70 - k, ("Algebra 3", "Advanced Statistics")[k % 2], "stars", 1) for k in range(60)]
    sub = _spent(tmp_path, sub, after, days)
    volume = service.semester_volume(tmp_path, sub, after)
    assert "frames" not in volume  # nothing more is kept of a semester: they are the diary's
    film = next(c for c in service.story_cards(tmp_path, sub, after) if c["kind"] == "film")
    assert len(film["frames"]) == service.FILM_FRAMES and film["legend"].startswith("35 of 60 sessions")
    assert sum(counts for _picture, counts in film["frames"]) == 2
    ics = (EXAMPLES / "sample-semester.ics").read_bytes()
    nxt = service.start_next_semester(sub, ics=ics, now=after, volume=volume)
    again = next(c for c in service.story_cards(tmp_path, nxt, after) if c["kind"] == "film")
    assert again["frames"] == film["frames"] and again["id"] == film["id"]
    for lang, note in (("it", "due esami"), ("fr", "deux examens"), ("es", "dos exámenes")):
        with i18n.use(lang):
            in_it = replace(sub, options={**sub.options, "lang": lang})
            said = next(c for c in service.story_cards(tmp_path, in_it, after) if c["kind"] == "film")
        assert said["note"] == note and said["legend"] != film["legend"]


def test_every_card_is_said_in_every_language(semester, tmp_path):
    sub, after = semester
    seen = {}
    for lang in i18n.LANGUAGES:
        with i18n.use(lang):
            in_it = replace(sub, options={**sub.options, "lang": lang})
            cards = service.story_cards(tmp_path, in_it, after)
            seen[lang] = {c["kind"]: c for c in cards}
    for key in ("number", "claim", "proof", "qed", "legend"):
        assert len({seen[lang]["theorem"][key] for lang in seen}) >= 3, key
    assert seen["it"]["theorem"]["qed"] == "c.v.d." and seen["fr"]["theorem"]["qed"] == "C.Q.F.D."
    assert re.fullmatch(r"\w+ argomenti si imparano in [\w ]+ giorni\.", seen["it"]["theorem"]["claim"])
    assert seen["it"]["annals"]["season"] == "Inverno 2027"


# -- the moment and the pages ----------------------------------------------------------------------------


def test_the_moment_is_offered_after_the_exam_until_it_is_seen(semester, tmp_path):
    sub, after = semester
    offered = service.finished_course(tmp_path, sub, after)
    done = service.finished_view(tmp_path, sub, offered["id"], after)
    assert done["course"] == offered["course"] and done["card"]["kind"] == "theorem"
    assert [s["name"] for s in done["stars"]] == [r["name"] for r in done["card"]["rows"]]
    assert service.finished_view(tmp_path, sub, "1-nothing", after) is None
    seen = service.see_finished(sub, offered["id"])
    second = service.finished_course(tmp_path, seen, after)
    assert second and second["id"] != offered["id"]  # the other course's
    assert service.finished_course(tmp_path, service.see_finished(seen, second["id"]), after) is None
    late = after + timedelta(days=service.FINISHED_DAYS)
    assert service.finished_course(tmp_path, sub, late) is None


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi", reason="the web extra is not installed")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    clock = {"now": START}
    config = Config(
        store=tmp_path, clock=lambda: clock["now"], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as client:
        client.clock = clock
        yield client


def test_from_today_to_the_star_to_the_card(web, semester, tmp_path):
    sub, after = semester
    at = f"/p/{sub.token}"
    web.clock["now"] = after
    way = re.search(r'finished-way" href="([^"]+)"', web.get(at).text).group(1)
    page = web.get(way)
    assert page.status_code == 200 and 'data-top="night"' in page.text
    done = json.loads(unescape(re.search(r"data-finish='([^']*)'", page.text).group(1)))
    assert done["stars"] and done["card"]["qed"] == "Q.E.D."
    assert way in web.get(at).text  # looking does not light it
    assert web.post(way, headers={"X-Requested-With": "fetch"}).status_code == 204
    assert way not in web.get(at).text
    # Without the page's script the button leads to the course's card.
    answer = web.post(way, follow_redirects=False)
    assert answer.status_code == 303 and answer.headers["location"] == f"{at}/story/{done['card']['id']}"
    card = web.get(answer.headers["location"])
    assert card.status_code == 200 and "<noscript>" in card.text
    beside = json.loads(unescape(re.search(r"data-cards='([^']*)'", card.text).group(1)))
    assert [c["kind"] for c in beside] == ["theorem", "figure", "atlas"]
    for wrong in ("/story/theorem-9-x", "/story/done/9-x"):
        assert web.get(at + wrong, follow_redirects=False).headers["location"] == f"{at}/story"


def test_your_story_is_a_page_under_you_and_empty_before_anything_is_done(web, semester, tmp_path):
    sub, after = semester
    at = f"/p/{sub.token}"
    web.clock["now"] = after
    page = web.get(f"{at}/story").text
    assert f'href="{at}/story"' in web.get(f"{at}/you").text
    dates = re.findall(r'<time datetime="([\d-]+)">', page)
    assert dates and dates == sorted(dates, reverse=True)
    assert page.count('<li class="is-square">') == 3  # two courses and the semester
    assert len(re.findall(r"data-small=", page)) == 3
    new = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        now=START,
    )
    service.save_subscription(tmp_path, new)
    web.clock["now"] = START
    empty = web.get(f"/p/{new.token}/story").text
    assert "Your story starts with what you do" in unescape(empty) and "data-story " not in empty
    assert web.get("/p/nobody/story").status_code == 404


def test_the_next_semester_keeps_the_map_from_its_own_page(web, semester, tmp_path):
    sub, after = semester
    web.clock["now"] = after
    ics = (EXAMPLES / "sample-semester.ics").read_bytes()
    started = web.post(
        f"/p/{sub.token}/semester", files={"file": ("t.ics", ics, "text/calendar")}, follow_redirects=False
    )
    assert started.status_code == 303
    kept = service.load_subscription(tmp_path, sub.token)
    assert [c["name"] for c in kept.options["volumes"][0]["courses"]] == ["Algebra 3", "Advanced Statistics"]
    assert "Volume I" in web.get(f"/p/{sub.token}/story").text
    # The next is volume two, and its courses' addresses are not the first's.
    first, second = (service._semester_number(s) for s in (sub, kept))
    assert (first, second) == (1, 2)
    assert service._story_id(first, "Algebra 3") != service._story_id(second, "Algebra 3")
    lost = replace(kept, options={**kept.options, "semesters": []})  # a plan from before they were kept
    assert service._semester_number(lost) == 2


def test_only_the_kind_of_a_card_is_told_and_the_owner_reads_totals(web, semester, tmp_path):
    sub, after = semester
    web.clock["now"] = after
    where = f"/p/{sub.token}/story/kept"
    assert web.post(where, data={"kind": "theorem", "name": "Alex"}).status_code == 204
    assert web.post(where, data={"kind": "a poem"}).status_code == 404
    events = [e for e in service._store(tmp_path).events(sub.token) if e["kind"] == "story card"]
    assert [e["detail"] for e in events] == ["theorem"]
    told = service.metrics_view(tmp_path, after)["story"]
    assert told == {
        "finished": 1,
        "lit": 0,
        "kept": 1,
        "cards": {kind: int(kind == "theorem") for kind in service.STORY_KINDS},
    }
    for name in SCRIPTS:  # drawn on the device: nothing leaves it
        assert not re.search(r"\bfetch\(|sendBeacon|XMLHttpRequest", (STATIC / name).read_text("utf-8")), name
    sent = re.findall(r"fetch\([^;]*;", (STATIC / "story.js").read_text("utf-8"))
    assert len(sent) == 1 and "new URLSearchParams({ kind })" in sent[0]


def test_the_privacy_page_says_what_is_kept_of_a_semester(web):
    text = unescape(web.get("/privacy").text)
    assert "When a new semester starts, the map of the one before" in text
    assert "the server notes its kind and nothing else" in text


# -- the drawing -----------------------------------------------------------------------------------------


def test_the_letters_have_a_name_of_their_own_and_their_licence():
    fonts = STATIC / "fonts"
    css = (STATIC / "story.css").read_text(encoding="utf-8")
    files = set(re.findall(r'url\("fonts/([\w-]+\.woff2)"\)', css))
    assert files == {p.name for p in fonts.glob("repetita-modern-*.woff2")} and len(files) == 6
    manifest = (fonts / "MANIFEST-Repetita-Modern.txt").read_text(encoding="utf-8")
    assert all(name in manifest for name in files) and "GUST Font License" in manifest
    assert "Latin Modern" not in css  # the licence asks a derived font for another name
    assert sum((fonts / name).stat().st_size for name in files) < 140_000
    # Only the story's pages load them.
    templates = STATIC.parent / "templates"
    loads = {p.name for p in templates.glob("*.html") if "story.css" in p.read_text(encoding="utf-8")}
    assert loads == {"story.html", "story_card.html", "finished.html"}


# -- the semester's sky, on its cards (D397) ----------------------------------------------------------------


def _lit(courses, moment):
    return sum(1 for c in courses for t in c["topics"] if t["then"][moment])


def test_the_sky_on_a_card_is_the_maps_own_and_was_so_at_each_moment(semester, tmp_path):
    sub, after = semester
    first = min(_exam(sub, c) for c in ("Algebra 3", "Advanced Statistics"))
    now = first - timedelta(hours=1)
    view = service.chart_view(tmp_path, sub, now)
    sky = service.semester_volume(tmp_path, sub, now)["sky"]
    assert [c["name"] for c in sky["courses"]] == [c["course"] for c in view["courses"]]
    for course, drawn in zip(sky["courses"], view["courses"], strict=True):
        for topic, star in zip(course["topics"], drawn["stars"], strict=True):
            assert topic["week"] == star["week"]
            assert topic["name"] == (star["name"] if star["named"] else "")
            # As the map has it now: lit or not, how much would be recalled, for how long it holds.
            lit = star["state"] in ("held", "fading")
            assert topic["then"][-1] == ([star["recall"], star["holds"]] if lit else None)
    moments = [date.fromisoformat(day) for day in sky["moments"]]
    assert len(moments) == service.SKY_MOMENTS and moments[-1] == now.date()
    apart = {(b - a).days for a, b in pairwise(moments)}
    assert max(apart) - min(apart) <= 1 and min(apart) >= service.SKY_APART
    lit = [_lit(sky["courses"], k) for k in range(len(moments))]
    assert lit == sorted(lit) and lit[0] < lit[-1] == view["lit"]
    # A course that is over stays as it was on the day of its exam.
    end = service.semester_volume(tmp_path, sub, after)
    month = service.semester_volume(tmp_path, sub, after + timedelta(days=30))
    assert [c["topics"][0]["then"][-1] for c in end["sky"]["courses"]] == [
        c["topics"][0]["then"][-1] for c in month["sky"]["courses"]
    ]


def test_the_same_sky_waits_until_there_is_a_change_to_see(semester, tmp_path):
    sub, _after = semester
    plan = service.PlanReport.from_dict(sub.plan)
    begun = min(datetime.fromisoformat(s.end) for s in plan.history if s.grade)
    early = replace(
        sub,
        plan={**sub.plan, "history": [s for s in sub.plan["history"] if s["end"] <= begun.isoformat()]},
    )
    soon = begun + timedelta(hours=1)
    assert service.semester_volume(tmp_path, early, soon)["sky"]["moments"] == [soon.date().isoformat()]
    assert [c["kind"] for c in service.story_cards(tmp_path, early, soon)] == ["sky"]
    # Before anything was answered there is no sky to share, and the page says what the story starts with.
    none = replace(sub, plan={**sub.plan, "history": []})
    assert service.story_cards(tmp_path, none, soon) == []


def test_a_semester_kept_before_its_sky_was_has_one_from_its_topics(semester, tmp_path):
    sub, after = semester
    volume = service.semester_volume(tmp_path, sub, after)
    old = {key: value for key, value in volume.items() if key != "sky"}
    kept = replace(sub, plan=None, options={**sub.options, "volumes": [old]})
    cards = {c["kind"]: c for c in service.story_cards(tmp_path, kept, after)}
    assert "skies" not in cards and cards["sky"]["count"].startswith(cards["annals"]["topics"])
    tested = sum(1 for c in volume["courses"] for t in c["topics"] if t["log"])
    assert _lit(cards["sky"]["sky"], -1) == _lit(cards["annals"]["sky"], -1) == tested


def test_the_card_is_given_the_places_the_map_has(web, semester, tmp_path):
    from cps.web import starchart

    sub, _after = semester
    now = min(_exam(sub, c) for c in ("Algebra 3", "Advanced Statistics")) - timedelta(hours=1)
    web.clock["now"] = now
    page = web.get(f"/p/{sub.token}/story/sky").text
    sky, skies = json.loads(unescape(re.search(r"data-cards='([^']*)'", page).group(1)))
    assert (sky["kind"], skies["kind"]) == ("sky", "skies") and sky["chart"] == skies["chart"]
    onmap = web.get(f"/p/{sub.token}/sky").text
    for side, course in zip(sky["chart"]["sides"], sky["sky"], strict=True):
        assert len(side["stars"]) == len(course["topics"])
        for x, y in side["stars"]:
            at = [round(starchart.MIDDLE + starchart.RADIUS * n, 1) for n in (x, y)]
            assert f'transform="translate({at[0]} {at[1]})"' in onmap
    story = web.get(f"/p/{sub.token}/story").text
    assert 'class="is-open"' in story and f'href="/p/{sub.token}/story/sky-1"' in story


DRAWN = """
import { names, random, semester, star } from %s;
const shapes = [70, 30, 8, 1].map((days) => star(0, 0, days).split("L").length);
// A canvas that keeps how often it was asked for each thing, and is as wide as its letters.
const asked = {};
const known = {
  measureText: (w) => ({ width: 11 * w.length }),
  createRadialGradient: () => ({ addColorStop() {} }),
};
const c = new Proxy(known, {
  get: (o, key) => o[key] ?? ((...a) => void (asked[key] = [...(asked[key] || []), a])),
  set: () => true,
});
globalThis.Path2D = class {};
const [chart, sky] = %s;
const at = { x: 540, y: 958, r: 432, u: 1.55 };
const lit = [0, -1].map((moment) => semester(c, { chart, sky }, { ...at, moment }).length);
const stars = semester(c, { chart, sky }, at).map((s, i) => ({ ...s, name: `A topic called ${i}` }));
const said = names(c, stars, { ...at, size: 23, most: 16 }).map((n) => ({ ...n, wide: 11 * n.name.length }));
console.log(JSON.stringify({ shapes, lit, said, same: random("a")() === random("a")() }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_a_card_draws_each_star_there_is_and_no_name_over_another(semester, tmp_path):
    from cps.web import starchart

    sub, after = semester
    sky = service.semester_volume(tmp_path, sub, after)["sky"]["courses"]
    chart = starchart.layout(tuple((c["name"], tuple(t["week"] for t in c["topics"])) for c in sky))
    script = DRAWN % (json.dumps((STATIC / "storysky.js").as_uri()), json.dumps([chart, sky]))
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    said = json.loads(ran.stdout)
    assert said["shapes"] == [16, 12, 10, 8]  # the longer a topic holds, the more rays its star has
    assert said["lit"] == [_lit(sky, 0), _lit(sky, -1)] and said["same"]
    assert 5 <= len(said["said"]) <= 16
    boxes = []
    for n in said["said"]:
        left = n["x"] - {"left": 0, "right": n["wide"], "center": n["wide"] / 2}[n["align"]]
        box = (left, n["y"] - 17, left + n["wide"], n["y"] + 5)
        assert all(box[0] >= o[2] or box[2] <= o[0] or box[1] >= o[3] or box[3] <= o[1] for o in boxes), n[
            "name"
        ]
        boxes.append(box)


# -- a course as a plate of a star atlas (D398) --------------------------------------------------------------


def test_every_figure_is_drawn_named_and_chosen_from_the_courses_words():
    keys = {key for key, _name, _said in service.STORY_FIGURES}
    drawn = (STATIC / "storyfigures.js").read_text("utf-8")
    table = drawn[drawn.index("const DRAWN = {") : drawn.index("export const FIGURES")]
    assert set(re.findall(r"^  (\w+)(?:,|:)", table, re.M)) == keys
    assert {key for key, _words in story._FIGURES} | {story.FIGURE_ELSE} == keys
    for _key, name, said in service.STORY_FIGURES:
        for lang in ("it", "fr", "es"):
            words = __import__(f"cps.locales.{lang}", fromlist=["MESSAGES"]).MESSAGES
            assert words[name] and words[said] != said
    # A course that says nothing of itself has what most of its topics are about, or the key.
    assert story.figure_of("UE 4.12", ["Bayesian inference", "Random walks", "Poetry"]) == "bell"
    assert story.figure_of("Seminar") == "key"


def test_a_courses_constellation_is_shared_from_its_page_once_there_is_enough_of_it(web, semester, tmp_path):
    sub, _after = semester
    now = min(_exam(sub, c) for c in ("Algebra 3", "Advanced Statistics")) - timedelta(hours=1)
    web.clock["now"] = now
    page = web.get(f"/p/{sub.token}/courses/0").text
    where = re.search(r'href="/p/[^"/]+/story/(atlas-1-x[0-9a-f]+)"', page).group(1)
    card = web.get(f"/p/{sub.token}/story/{where}", follow_redirects=False)
    assert card.status_code == 200
    (own,) = json.loads(unescape(re.search(r"data-cards='([^']*)'", card.text).group(1)))
    view = service.chart_view(tmp_path, sub, now)
    course = next(c for c in view["courses"] if c["course"] == own["title"])
    lit = [s["state"] in ("held", "fading") for s in course["stars"]]
    assert [t["at"] is not None for t in own["topics"]] == lit
    assert f'<option value="{own["figure"]}"' in card.text
    assert card.text.count("data-said=") == len(service.STORY_FIGURES)
    # With two topics answered there is no card yet, nor a way to one.
    history = [s for s in sub.plan["history"] if s["grade"]][:2]
    little = replace(sub, plan={**sub.plan, "history": history})
    assert not any(c["kind"] == "atlas" for c in service.story_cards(tmp_path, little, now))
