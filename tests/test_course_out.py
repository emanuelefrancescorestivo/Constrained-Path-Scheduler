"""
A course kept out because whoever teaches it asked (DECISIONS.md D359). The owner, about to write to the
teachers of their university: "Costruisci il tasto", to "a button only for you, that stops reading that
course and deletes what was made from it".

What must hold: kept out by its address on Moodle, a course is read for nobody, now or later, and nothing is
asked of Moodle for it; what was taken from it goes for every student (the text of its files, the pieces cut
from them, its plan by week and its topics, its links, and what was made of it once for the class), and
nothing else does: not what a student wrote or added, not another course's, not a file another course holds
too. Its students read why, in their language, with no way to try again. Let back, it is read as before. The
page is the owner's alone, and tells totals, never who.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, SITE, Summariser, Writer, _student
from test_owner_dashboard import ADMIN, OWNER, STUDENT, _app, _join

from cps import ai, service, showcase
from cps.store import Store
from cps.web import Config, create_app

COURSE = "Algebra 3"
ADDRESS = f"{SITE}/course/view.php?id=4021"
MADE = ("file_cards", "file_summaries", "file_plans")
WHY = "Whoever teaches this course asked that its files not be used here"


class Planner:
    """The plan's model: a week and its topic."""

    model = ai.PLAN_MODEL

    def ask(self, system, prompt, schema, max_tokens):
        assert schema is ai.PLAN_SCHEMA
        week = {
            "week": 1,
            "topics": [{"title": "Groups", "points": ["What a group is"]}],
            "needs": [],
            "how": [],
        }
        return ai.fake_answer({"weeks": [week], "order": ""}, self.model)


def _rows(root, table: str, where: str = "1 = 1", *values: object) -> int:
    with Store(root).connection() as db:
        return db.execute(f"SELECT count(*) FROM {table} WHERE {where}", values).fetchone()[0]


def _never(*_args: object, **_more: object) -> object:
    raise AssertionError("Moodle was asked for a course kept out")


def _read(root, token: str, index: int, **options) -> dict | None:
    options = {"call": showcase.demo_moodle_call, "fetch": showcase.demo_fetch_file, **options}
    return service.read_moodle_files(root, token, index, clock=lambda: NOW, **options)


@pytest.fixture
def two(tmp_path):
    """Two students of the course, its files read, and all that is made of them once for the class."""
    first, index = _student(tmp_path)
    second, _ = _student(tmp_path, ai_on=False)
    _read(tmp_path, first.token, index, provider=Planner())
    service.study_on_its_own(
        tmp_path, first.token, index, NOW, cards_model=Writer(), summary_model=Summariser()
    )
    first = service.load_subscription(tmp_path, first.token)
    service.share_with_class(tmp_path, first, COURSE, NOW)
    return tmp_path, first, second, index


def test_what_was_taken_from_it_goes_and_nothing_else(two):
    root, first, second, index = two
    key = service.course_key(COURSE)
    assert first.options["topics"][key]["source"] == "moodle" and first.options["auto_study"][key]
    assert first.options["materials"][key] and first.options["study_plans"][key]["files"]
    assert all(_rows(root, table) == 1 for table in MADE) and _rows(root, "class_cards") == 2
    pictures = root / "figures"
    assert _rows(root, "file_figures") and len(list(pictures.glob("*.png"))) == _rows(root, "file_figures")
    deck = [(c.front, c.back) for c in service.flashcards.of(Store(root), first.token)]
    assert len(deck) == 2
    # What the students added themselves: a document, a link, topics typed by hand.
    service.add_course_document(
        root, first, index, "my-notes.txt", b"My own summary of groups, by hand.", now=NOW
    )
    mine = {"id": "a1", "title": "A video", "url": "https://example.org/v", "week": "", "kind": "link"}

    def by_hand(plan: service.Subscription) -> service.Subscription:
        links = {**plan.options["materials"], key: [*plan.options["materials"][key], mine]}
        typed = {"course": COURSE, "items": [{"title": "Rings", "monday": "2026-10-05"}], "from": None}
        plan.options.update(materials=links, topics={**plan.options["topics"], key: typed})
        return plan

    service.update_subscription(root, second.token, by_hand)
    held = service.courses_out_view(root, ADDRESS)["asked"]
    assert held["name"] and next(h["n"] for h in held["held"]) == 2 and not held["out"]
    assert all(h["n"] > 0 for h in held["held"])

    service.keep_course_out(root, ADDRESS, NOW)

    for token in (first.token, second.token):
        options = service.load_subscription(root, token).options
        assert key not in options["study_plans"] and key not in options["auto_study"]
        assert not [x for x in options["materials"][key] if x.get("source")]
        assert not options["material_sources"][key]
    assert key not in service.load_subscription(root, first.token).options["topics"]
    kept = service.load_subscription(root, second.token).options
    assert kept["materials"][key] == [mine] and kept["topics"][key]["items"][0]["title"] == "Rings"
    assert _rows(root, "course_texts") == 1 and _rows(root, "course_texts", "item LIKE 'upload:%'") == 1
    assert not any(_rows(root, table) for table in (*MADE, "class_cards", "course_files", "file_figures"))
    assert not list(pictures.glob("*.png"))
    assert [(c.front, c.back) for c in service.flashcards.of(Store(root), first.token)] == deck
    # Not a word of its topics is left in the plan's document, where there was before.
    assert "Groups" in json.dumps(first.to_dict())
    assert "Groups" not in json.dumps(service.load_subscription(root, first.token).to_dict())
    after = service.courses_out_view(root, ADDRESS)
    assert after["asked"]["out"] and [h["n"] for h in after["asked"]["held"]] == [2, 0, 0, 0]


def test_nobody_reads_it_again_until_it_is_let_back(two):
    root, first, _second, index = two
    klass = service.keep_course_out(root, ADDRESS, NOW)
    with pytest.raises(service.MoodleKeptOut, match=WHY):
        service.plan_moodle_course(root, first.token, index, call=_never, fetch=_never, now=NOW)
    assert _read(root, first.token, index, call=_never, fetch=_never) is None
    # The server's own round leaves it, days later too; a student who links it now is told as well.
    late = NOW + timedelta(days=3)
    assert not any(
        index in look.first + look.again for look in service.moodle_round(root, late, call=_listed)
    )
    new, _ = _student_of_it(root)
    said = service.moodle_reading(root, new, COURSE, NOW)
    assert said["out"] and said["error"].startswith(WHY)
    guide = service.moodle_guide_view(new, store=root, now=NOW)
    assert index not in [c["index"] for c in guide["to_plan"]] and guide["to_read"]["index"] != index
    hub = service.plan_hub(root, new, NOW)
    assert hub["courses"][index]["out"] and hub["courses"][index]["state"] == "linked"
    # No deck of its class either: those cards were made of its files.
    assert service.class_deck_view(root, new, COURSE) is None
    with pytest.raises(service.MoodleKeptOut):
        service.share_with_class(root, first, COURSE, NOW)
    # Its page saved from the browser, or its address: not read in by that door.
    with pytest.raises(service.MoodleKeptOut):
        service.import_course_materials(new, index, address=ADDRESS, out=service.courses_out(root))
    # Said in the language of whoever reads it.
    chosen = service.activate_language("fr")
    try:
        assert "séances" in service.moodle_reading(root, new, COURSE, NOW)["error"]
    finally:
        service.deactivate_language(chosen)

    service.let_course_back(root, klass)
    assert not service.courses_out(root) and service.moodle_reading(root, new, COURSE, NOW) is None
    looks = {look.token: look.first for look in service.moodle_round(root, late, call=_listed)}
    assert index in looks[new.token] and index in looks[first.token]
    assert (
        service.plan_moodle_course(root, first.token, index, call=showcase.demo_moodle_call, now=NOW)["files"]
        == 0
    )


def _listed(site: str, key: str, function: str, params: dict | None = None) -> object:
    """Moodle, asked for a student's list of courses and nothing more."""
    assert function != "core_course_get_contents"
    return showcase.demo_moodle_call(site, key, function, params)


def _student_of_it(root) -> tuple[service.Subscription, int]:
    """A student who links the course after it was kept out: their first reading is refused."""
    first, index = None, 0
    try:
        first, index = _student(root)
    except service.MoodleKeptOut as refusal:
        token = max(Store(root).tokens(), key=lambda t: service.load_subscription(root, t).created)
        plan = service.load_subscription(root, token)
        index = service.topic_courses(plan).index(COURSE)
        service.keep_moodle_refusal(root, token, index, service.moodle_refusal(refusal), NOW)
        first = service.load_subscription(root, token)
    return first, index


def test_kept_out_while_it_is_being_read_nothing_of_it_is_left(tmp_path):
    sub, index = _student(tmp_path)
    once = threading.Lock()  # the files are fetched several at a time: the owner presses once

    def midway(url: str, *, limit: int) -> bytes:
        if once.acquire(blocking=False):
            service.keep_course_out(tmp_path, ADDRESS, NOW)
        return showcase.demo_fetch_file(url, limit=limit)

    with Store(tmp_path).connection() as db:  # the files not known yet, so that each is asked for
        db.execute("DELETE FROM course_texts")
        db.execute("DELETE FROM course_files")
    assert _read(tmp_path, sub.token, index, fetch=midway) is None
    assert not any(_rows(tmp_path, t) for t in ("course_texts", "course_files", "file_figures", "file_plans"))
    plan = service.load_subscription(tmp_path, sub.token)
    assert service.course_key(COURSE) not in plan.options["study_plans"]
    assert service.moodle_reading(tmp_path, plan, COURSE, NOW)["out"]


def test_a_file_that_another_course_holds_keeps_its_pieces_there(tmp_path):
    _student(tmp_path)
    other = service.course_key("Analysis 3")
    with Store(tmp_path).connection() as db:
        db.execute(
            "INSERT INTO course_files (token, course, item, file, title, week, copy) "
            "SELECT token, ?, item, file, title, week, copy FROM course_files WHERE course = ?",
            (other, service.course_key(COURSE)),
        )
    before = _rows(tmp_path, "file_figures")
    service.keep_course_out(tmp_path, ADDRESS, NOW)
    assert before and _rows(tmp_path, "file_figures") == before
    assert _rows(tmp_path, "course_files", "course = ?", other) == _rows(tmp_path, "course_files")


def test_what_was_made_before_each_kept_its_course_goes_too(two):
    root, _first, _second, _index = two
    with Store(root).connection() as db:
        for table in MADE:
            db.execute(f"UPDATE {table} SET class = ''")
        db.execute(
            "INSERT INTO file_summaries (key, token, model, summary, created) VALUES (?, ?, ?, ?, ?)",
            ("a key", "another student", "a model", "{}", NOW.isoformat()),
        )
    service.keep_course_out(root, ADDRESS, NOW)
    # Every one that a student of the course made; another student's stay.
    assert [_rows(root, table) for table in MADE] == [0, 1, 0]


def test_the_address_must_be_a_course_s(tmp_path):
    for address in ("https://moodle.example.edu", "https://example.org/course", "algebra"):
        with pytest.raises(service.InvalidInput, match=r"course/view\.php\?id=123"):
            service.keep_course_out(tmp_path, address, NOW)
    # Kept out before anybody links it: nothing to delete, and it stays out.
    service.keep_course_out(tmp_path, ADDRESS, NOW)
    view = service.courses_out_view(tmp_path, ADDRESS)
    assert view["asked"]["held"] == [] and view["asked"]["name"] == "Course 4021"
    assert [c["address"] for c in view["out"]] == [ADDRESS]


def test_the_student_reads_why_and_the_owner_does_it_from_their_page(tmp_path):
    student, index = _student(tmp_path)
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        admin_token=ADMIN,
        moodle_call=showcase.demo_moodle_call,
        fetch_file=showcase.demo_fetch_file,
    )
    root = f"/admin/{ADMIN}/courses"
    with TestClient(create_app(config)) as web:
        assert "Courses kept out" in web.get(f"/admin/{ADMIN}").text
        assert web.get("/admin/not-the-key-at-all-but-long-enough/courses").status_code == 404
        assert web.post("/admin/not-the-key-at-all-but-long-enough/courses").status_code == 404
        wrong = unescape(web.get(root, params={"address": "algebra"}).text)
        assert "course/view.php?id=123" in wrong and 'value="algebra"' in wrong
        asked = unescape(web.get(root, params={"address": ADDRESS}).text)
        assert "Keep this course out" in asked and "<dt>Students</dt><dd>1</dd>" in asked
        assert student.token not in asked  # totals, never who
        done = web.post(root, data={"action": "out", "address": ADDRESS}, follow_redirects=False)
        assert done.status_code == 303 and done.headers["location"] == f"{root}?saved=out"
        after = unescape(web.get(done.headers["location"]).text)
        assert "nothing of it is read any more" in after and "Let it back" in after
        for path in (f"/p/{student.token}/courses/{index}", f"/p/{student.token}/courses"):
            page = unescape(web.get(path).text)
            assert WHY in page and "Write its topics yourself" in page, path
            card = page[page.index(WHY) - 400 : page.index(WHY) + 1200]
            assert "Read it again" not in card and 'class="error"' not in card, path
            # Not in the box of a refusal, and no button there that would only be refused.
            assert "cc-refused" not in page and 'class="sem-error"' not in page, path
            for button in ("Read its materials and plan the study", "Plan this course from Moodle"):
                assert button not in page, path
        # Asked all the same: refused again, and still nothing read.
        web.post(f"/p/{student.token}/courses/{index}/moodle/read")
        assert not _rows(tmp_path, "course_texts")
        klass = re.search(r'name="class" value="(\w+)"', after).group(1)
        back = web.post(root, data={"action": "back", "class": klass}, follow_redirects=False)
        assert back.headers["location"] == f"{root}?saved=back" and not service.courses_out(tmp_path)
        assert WHY not in unescape(web.get(f"/p/{student.token}/courses/{index}").text)


def test_inside_the_app_it_is_the_owner_s_alone(tmp_path):
    mails: list = []
    app = _app(tmp_path, mails)
    web, token = _join(app, OWNER, mails, confirm=True)
    ana, hers = _join(app, STUDENT, mails, confirm=True)
    service.update_subscription(
        tmp_path, token, lambda plan: service.link_moodle_course(plan, 0, {"address": ADDRESS})
    )
    root = f"/p/{token}/dashboard/courses"
    page = unescape(web.get(root).text)
    # The owner's own courses are there to tap, their addresses not to look for.
    assert (
        f'href="{root}?address={ADDRESS.replace(":", "%3A").replace("?", "%3F").replace("=", "%3D")}"' in page
    )
    assert (
        web.post(root, data={"action": "out", "address": ADDRESS}, follow_redirects=False).status_code == 303
    )
    assert len(service.courses_out(tmp_path)) == 1
    for who, path in ((ana, f"/p/{hers}/dashboard/courses"), (ana, root)):
        refused = who.post(path, data={"action": "back", "class": "x"}, follow_redirects=False)
        assert refused.status_code == 404 or refused.headers["location"].startswith("/account/signin")
    assert len(service.courses_out(tmp_path)) == 1


def test_the_privacy_page_tells_a_teacher_what_to_do(tmp_path):
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        contact=OWNER,
    )
    with TestClient(create_app(config)) as web:
        page = unescape(web.get("/privacy").text)
        assert "If you teach a course" in page and OWNER in page[page.index("If you teach a course") :]
