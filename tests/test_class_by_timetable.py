"""
The class of who has no Moodle here, known by the lectures of the timetable (DECISIONS.md D392). The owner:
what is made for a class goes to it "recognised by where they study and program and year as well as the
calendar matching exactly"; their yes to doing it course by course.

What must hold: two timetables with a course's lectures in common are one class, whatever system wrote them,
and two that only look alike are not (the rules alone, below; more systems in test_generality.py); a student
is asked, once, and then has the class's topics by week, its summaries, flashcards, questions and mock exams,
with no Moodle and no call; the files' own words never reach them, nor anything a classmate wrote or added;
"Not my class" takes it all back; a course its teacher wants out goes for them too; and nobody is named.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import EXAMPLES, NOW, SUMMARY, WRITTEN, Summariser, Writer, _student
from test_nudges import Phone

from cps import ai, cards, classmarks, service, showcase
from cps.store import Store
from cps.web import Config, create_app
from tests.test_lecture_questions import Teacher, _long
from tests.test_news import _phone

COURSE = "Algebra 3"
KEY = "algebra 3"
MONDAY = datetime(2026, 10, 5, 9, 0, tzinfo=UTC)


# -- the rules alone ------------------------------------------------------------------------------


def test_a_lecture_is_told_by_its_name_or_by_its_words_at_a_place():
    ade = [(classmarks.HOST, "ade.example.fr")]
    named = classmarks.marks(classmarks.Lecture(MONDAY, "Algebra", "Room 4", "ADE60323032"), ade)
    assert [m[0] for m in named] == ["u", "h"] and all(re.fullmatch(r"[uh][0-9a-f]{20}", m) for m in named)
    # The same words written otherwise, the same hour in another zone.
    paris = MONDAY.astimezone(service._zone("Europe/Paris"))
    assert classmarks.marks(classmarks.Lecture(paris, " ALGEBRA", "room  4", "ADE60323032"), ade) == named
    # A name that is a number any calendar gives is none, and words are told only at a place.
    assert classmarks.marks(classmarks.Lecture(MONDAY, "Algebra", "", "12"), []) == []
    # A calendar that numbers its events gives one name to two students' different lectures.
    fifth = [
        classmarks.marks(classmarks.Lecture(MONDAY, x, "", "event-5@uni"), []) for x in ("Algebra", "Art")
    ]
    assert fifth[0] != fifth[1]


def test_enough_lectures_in_common_are_a_class_and_a_few_are_not():
    named, host, said = {"u": 6}, {"h": 6}, {"s": 10}
    assert classmarks.same(named, 12, True) and classmarks.same(host, 12, False)
    assert classmarks.same(said, 12, False) and not classmarks.same({"s": 6}, 12, False)  # only typed
    assert not classmarks.same({"u": 2}, 2, True) and not classmarks.same({"h": 3}, 12, False)
    # Where the system names its events alike for everybody, what only looks the same is another group's.
    assert not classmarks.same({"h": 12}, 12, True)
    assert classmarks.named_alike({"u": 10, "h": 20}) and not classmarks.named_alike({"u": 2, "h": 2})
    assert not classmarks.named_alike({"u": 5, "h": 40})  # a few numbers that happen to be the same


def test_only_the_weeks_both_timetables_cover_are_counted():
    whole = [classmarks.moment(MONDAY + timedelta(weeks=k)) for k in range(12)]
    assert classmarks.common(whole, whole[8:]) == 4  # one brought in September, one in December
    assert classmarks.common(whole, []) == 0 and classmarks.common(whole[:3], whole[6:]) == 0


# -- a class on the server ------------------------------------------------------------------------


def _mate(root, *, ics: bytes | None = None, link: str = "", university: str = "") -> service.Subscription:
    """A student with the timetable alone."""
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in (COURSE, "Analysis 3")],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=ics if ics is not None else (EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    if link:
        sub = service.replace(sub, source_url=link)
    service.save_subscription(root, sub)
    if university:
        handle = "s" + re.sub("[^a-z0-9]", "", sub.token.lower())[:8]
        service.save_profile(root, sub.token, {"handle": handle, "university": university, "old_enough": "1"})
    return sub


def _now(root, sub: service.Subscription) -> service.Subscription:
    return service.load_subscription(root, sub.token)


def _calendar(*, uids: str = "", room: str = "", shift: int = 0, drop: str = "") -> bytes:
    """The sample semester as another system writes it: with its own `uids` (none for those there), a room to
    each event, moved by `shift` hours, or without the events before `drop`."""
    text = (EXAMPLES / "sample-semester.ics").read_text(encoding="utf-8")
    out = []
    for n, event in enumerate(re.findall(r"BEGIN:VEVENT.*?END:VEVENT", text, re.S)):
        at = re.search(r"DTSTART[^:]*:(\d{8}T\d{6})", event)[1]
        if at < drop:
            continue
        if uids:
            event = re.sub(r"UID:.*", f"UID:{uids}{n}", event)
        if room:
            event = event.replace("END:VEVENT", f"LOCATION:{room}\nEND:VEVENT")
        if shift:
            event = re.sub(
                r"(DT(?:START|END)[^:]*:)(\d{8}T)(\d\d)",
                lambda m: f"{m[1]}{m[2]}{int(m[3]) + shift:02d}",
                event,
            )
        out.append(event)
    return ("BEGIN:VCALENDAR\nVERSION:2.0\n" + "\n".join(out) + "\nEND:VCALENDAR\n").encode()


ADE = "https://ade.example-univ.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?resources=1"
PLANNER = "https://example.prod.up.cineca.it/calendarioPubblico/linkCalendarioId=1"


@pytest.mark.parametrize(
    ("theirs", "mine", "one"),
    [
        # Events named alike for everybody (ADE, Hyperplanning, a calendar the class shares).
        ({}, {}, True),
        # One student exported the whole semester, the other what was left of it in November.
        ({}, {"ics": {"drop": "20261115"}}, True),
        # A name of its own to each export: told by title, room and hour at the same address...
        ({"link": ADE}, {"link": ADE, "ics": {"uids": "export-of-mine-"}}, True),
        # ...not at another university's, nor at an address anybody's calendar has...
        ({"link": ADE}, {"link": PLANNER, "ics": {"uids": "export-of-mine-"}}, False),
        (
            {"link": "https://calendar.google.com/calendar/ical/a/basic.ics"},
            {"link": "https://calendar.google.com/calendar/ical/b/basic.ics", "ics": {"uids": "mine-mine-"}},
            False,
        ),
        # ...or by the university both students named, from a file of each.
        ({"university": "Sapienza"}, {"university": "Sapienza", "ics": {"uids": "export-of-mine-"}}, True),
        ({"university": "Sapienza"}, {"university": "Bologna", "ics": {"uids": "export-of-mine-"}}, False),
        # The same course at another hour is another channel's, or another year's.
        ({"link": ADE}, {"link": ADE, "ics": {"uids": "export-of-mine-", "shift": 2}}, False),
        # The same titles at the same hours in another room are another group's.
        ({"link": ADE}, {"link": ADE, "ics": {"uids": "export-of-mine-", "room": "Aula 9"}}, False),
    ],
)
def test_who_is_in_a_class_and_who_only_looks_so(tmp_path, theirs, mine, one):
    first, _index = _student(tmp_path)
    if link := theirs.get("link"):
        service.update_subscription(tmp_path, first.token, lambda s: service.replace(s, source_url=link))
    if name := theirs.get("university"):
        service.save_profile(
            tmp_path, first.token, {"handle": "first_one", "university": name, "old_enough": "1"}
        )
    service.mark_classes(tmp_path, first.token)
    ics = _calendar(**mine["ics"]) if "ics" in mine else None
    mate = _mate(tmp_path, ics=ics, link=mine.get("link", ""), university=mine.get("university", ""))
    assert [x["course"] for x in service.classes_found(tmp_path, mate)] == ([COURSE] if one else [])


def test_a_classmate_with_the_timetable_alone_is_asked_and_has_the_class(tmp_path):
    first, index = _student(tmp_path)
    writer, summariser = Writer(), Summariser()
    made = service.make_week(tmp_path, first.token, index, NOW, cards_model=writer, summary_model=summariser)
    mate = _mate(tmp_path)
    found = service.classes_found(tmp_path, mate)
    assert [(x["index"], x["course"]) for x in found] == [(index, COURSE)]
    topics = _now(tmp_path, first).options["topics"][KEY]["items"]
    assert found[0]["topics"] == len(topics) > 5 and found[0]["lectures"] > 0
    assert not (mate.options.get("topics") or {}).get(KEY)  # nothing before their yes
    assert service.join_classes(tmp_path, mate.token, now=NOW) == 1
    mate = _now(tmp_path, mate)
    assert service.classes_found(tmp_path, mate) == []  # asked once
    assert mate.options["topics"][KEY]["items"] == topics and mate.options["topics"][KEY]["source"] == "class"
    # What the class had made of the week, with no call: the summary, and the cards for a tap.
    assert service.week_summary(tmp_path, mate, COURSE, made["week"])["overview"] == SUMMARY["overview"]
    assert service.weeks_to_make(tmp_path, mate, COURSE)[made["week"]] == {"kind": "class", "cards": 2}
    given = service.make_week(tmp_path, mate.token, index, NOW, week=made["week"])
    assert given["cards"] == len(WRITTEN) and (writer.calls, summariser.calls) == (2, 1)
    assert {c.front for c in cards.of(Store(tmp_path), mate.token, COURSE)} == {w["front"] for w in WRITTEN}


def test_their_games_and_mock_exam_are_the_classs(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    first, _index = _student(tmp_path)
    mate = _mate(tmp_path)
    service.join_classes(tmp_path, mate.token, now=NOW)
    mate = _now(tmp_path, mate)
    theirs = [(x["key"], x["label"], x["week"]) for x in service._game_lectures(tmp_path, first, KEY)]
    assert theirs and theirs == [
        (x["key"], x["label"], x["week"]) for x in service._game_lectures(tmp_path, mate, KEY)
    ]
    teacher = Teacher()
    assert not service.write_questions(tmp_path, mate.token, COURSE, theirs[0][0], NOW, provider=teacher)
    service.update_subscription(tmp_path, mate.token, lambda s: service.set_ai(s, True))
    # Asked for by the one with no Moodle, they are the class's: the first student's too, with no call more.
    assert service.write_questions(tmp_path, mate.token, COURSE, theirs[0][0], NOW, provider=teacher)
    assert "every subgroup of index two is normal" in teacher.read[0]["lecture"]
    assert service.write_questions(tmp_path, first.token, COURSE, theirs[0][0], NOW, provider=teacher)
    assert len(teacher.read) == 1
    counts = service._lecture_counts(tmp_path, _now(tmp_path, mate))
    assert counts[KEY]["quiz"] == service._lecture_counts(tmp_path, first)[KEY]["quiz"] > 0
    tomorrow = NOW + timedelta(days=1)
    rounds = [service.class_round(tmp_path, _now(tmp_path, x), "day", tomorrow) for x in (first, mate)]
    assert rounds[0] and rounds[0]["id"] == rounds[1]["id"]  # the day's questions, the same
    monkeypatch.setattr(ai, "spare_from_env", lambda: teacher)  # a server that can write an exam's questions
    exam = service.mock_view(tmp_path, _now(tmp_path, mate), COURSE, NOW)
    assert exam["course"] == COURSE and exam["sources"] > 0


def test_the_files_words_and_what_a_classmate_wrote_or_added_stay_with_them(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "demo_fetch_file", _long)
    first, index = _student(tmp_path)
    secret = "My own summary of the course.\n" + "The orbit of a point is what the group makes of it.\n" * 60
    mine, _read = service.add_course_document(tmp_path, first, index, "mine.txt", secret.encode(), now=NOW)
    service.save_subscription(tmp_path, mine)
    mate = _mate(tmp_path)
    service.join_classes(tmp_path, mate.token, now=NOW)
    mate = _now(tmp_path, mate)
    with Store(tmp_path).connection() as db:
        assert (
            db.execute("SELECT count(*) FROM course_texts WHERE token = ?", (mate.token,)).fetchone()[0] == 0
        )
    assert "mine" not in json.dumps(service._game_lectures(tmp_path, mate, KEY), default=str)
    assert service.course_materials(tmp_path, mate, COURSE)["files"] == 0
    here = {"course": COURSE}
    assert service._spark_materials(tmp_path, mate, here, "what is a normal subgroup?", NOW) == []
    assert service._spark_materials(tmp_path, first, here, "what is a normal subgroup?", NOW)
    # Topics a classmate typed are theirs to share, not the class's.
    typed = service.save_course_topics(
        tmp_path, _now(tmp_path, first), index, "Week 1: Rings\nWeek 2: Fields\nWeek 3: Ideals", share=False
    )
    service.save_subscription(tmp_path, typed)
    late = _mate(tmp_path)
    assert service.classes_found(tmp_path, late)[0]["topics"] == 0
    service.join_classes(tmp_path, late.token, now=NOW)
    assert "Rings" not in json.dumps(_now(tmp_path, late).options)
    # Nobody's plan is named in anybody else's.
    assert first.token not in json.dumps(service.export_data(tmp_path, mate.token, NOW), default=str)


def test_not_my_class_takes_it_back_and_is_not_asked_again(tmp_path):
    first, index = _student(tmp_path)
    service.make_week(tmp_path, first.token, index, NOW, cards_model=Writer(), summary_model=Summariser())
    mate = _mate(tmp_path)
    service.join_classes(tmp_path, mate.token, now=NOW)
    assert service.class_known(tmp_path, _now(tmp_path, mate), COURSE) == {"there": True}
    service.leave_class(tmp_path, mate.token, index)
    mate = _now(tmp_path, mate)
    assert service.class_known(tmp_path, mate, COURSE) is None and service.classes_found(tmp_path, mate) == []
    assert not (mate.options["topics"].get(KEY) or mate.options["auto_study"].get(KEY))
    assert service._game_lectures(tmp_path, mate, KEY) == [] and service._class_of(mate, COURSE) is None
    assert service.offer_class(tmp_path, first.token, COURSE, "2026-10-05", NOW) == 0


def test_a_phone_is_told_once_that_the_class_is_here(tmp_path):
    """Whoever came before the first of the class linked Moodle has no reason to look again: they are told."""
    first, _index = _student(tmp_path)
    mate, out = _mate(tmp_path), _mate(tmp_path)
    service.leave_class(tmp_path, out.token, 0)  # Algebra 3 is not theirs
    for who in (first, mate, out):
        service.add_push_device(tmp_path, who.token, _phone(), now=NOW)

    def told(now: datetime) -> list[tuple[str, dict]]:
        phone = Phone()
        service.send_due_reminders(tmp_path, now, send=phone)
        return [x for x in phone.sent if x[1]["title"] == "Your class is already here"]

    ((_endpoint, said),) = told(NOW)
    assert said["body"].startswith(COURSE) and said["url"] == f"/p/{mate.token}/courses"
    assert not told(NOW + timedelta(minutes=1))  # nor in the same hour, nor when what was sent is forgotten
    assert not told(NOW + timedelta(days=7))
    service.join_classes(tmp_path, mate.token, now=NOW)
    assert service.classes_found(tmp_path, _now(tmp_path, mate)) == []


def test_a_course_its_teacher_wants_out_goes_for_them_too(tmp_path):
    first, _index = _student(tmp_path)
    mate, late = _mate(tmp_path), _mate(tmp_path)
    service.join_classes(tmp_path, mate.token, now=NOW)
    entry = first.options["moodle_courses"][KEY]
    service.keep_course_out(tmp_path, f"{entry['site']}/course/view.php?id={entry['id']}", NOW)
    mate = _now(tmp_path, mate)
    assert not mate.options["class_known"] and not mate.options["topics"].get(KEY)
    assert service.classes_found(tmp_path, late) == [] and service.classes_found(tmp_path, mate) == []
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT count(*) FROM class_lectures WHERE course = ?", (KEY,)).fetchone()[0] == 0


def test_the_servers_round_brings_what_is_new_and_forgets_with_the_plan(tmp_path):
    first, index = _student(tmp_path)
    mate = _mate(tmp_path)
    service.join_classes(tmp_path, mate.token, now=NOW)
    service.make_week(tmp_path, first.token, index, NOW, cards_model=Writer(), summary_model=Summariser())
    # Told at once, as a classmate with the same files is; and a topic that changes comes with the round.
    assert any(
        x["kind"] == "class" for x in service.weeks_to_make(tmp_path, _now(tmp_path, mate), COURSE).values()
    )

    def renamed(current):
        topics = json.loads(json.dumps(current.options["topics"]))
        topics[KEY]["items"][0]["title"] = "Another first topic"
        return service.replace(current, options={**current.options, "topics": topics})

    service.update_subscription(tmp_path, first.token, renamed)
    service.moodle_round(tmp_path, NOW, call=showcase.demo_moodle_call)
    assert _now(tmp_path, mate).options["topics"][KEY]["items"][0]["title"] == "Another first topic"
    # The last classmate with the files gone, the class has none; the topics stay in the student's plan.
    Store(tmp_path).delete(first.token)
    mate = _now(tmp_path, mate)
    assert service.class_known(tmp_path, mate, COURSE) == {"there": False}
    assert service._game_lectures(tmp_path, mate, KEY) == [] and mate.options["topics"][KEY]["items"]


# -- the pages --------------------------------------------------------------------------------------


@pytest.fixture
def web(tmp_path):
    config = Config(
        store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None,
        moodle_inline=True, moodle_call=showcase.demo_moodle_call, fetch_file=showcase.demo_fetch_file,
    )  # fmt: skip
    with TestClient(create_app(config)) as client:
        yield client


def _form(page: str) -> dict[str, list[str]]:
    """What the card of the classes found sends, as it is shown: every course ticked."""
    card = re.search(r'<form [^>]*class="card class-found[^>]*>.*?</form>', page, re.S)
    assert card, "no class found on the page"
    out: dict[str, list[str]] = {}
    for tag in re.findall(r"<input[^>]+>", card[0]):
        name, value = (re.search(rf'{x}="([^"]*)"', tag)[1] for x in ("name", "value"))
        out.setdefault(name, []).append(value)
    return out


def test_the_first_run_finds_the_class_before_it_asks_for_moodle(tmp_path, web):
    _student(tmp_path)
    new = _mate(tmp_path)
    service.save_subscription(tmp_path, service.begin_first_run(new))
    step = f"/p/{new.token}/start/moodle"
    page = unescape(web.get(step).text)
    assert "Your class is already here" in page and "Connect my Moodle too" in page
    assert "Are your courses on Moodle?" not in page
    # A tap: the class is theirs, and the first run goes on past Moodle.
    answer = web.post(f"/p/{new.token}/classes", data={**_form(page), "action": "yes"})
    assert "/start/moodle" not in str(answer.url)
    assert set(_now(tmp_path, new).options["class_known"]) == {KEY}
    # Somebody whose class it is not is asked for Moodle, as before.
    other = _mate(tmp_path)
    service.save_subscription(tmp_path, service.begin_first_run(other))
    form = {**_form(web.get(f"/p/{other.token}/start/moodle").text), "action": "no"}
    page = unescape(web.post(f"/p/{other.token}/classes", data=form).text)
    assert "Are your courses on Moodle?" in page and "class-found" not in page


def test_today_courses_and_the_course_ask_once_and_say_what_came(tmp_path, web):
    first, index = _student(tmp_path)
    service.make_week(tmp_path, first.token, index, NOW, cards_model=Writer(), summary_model=Summariser())
    mate = _mate(tmp_path)
    plan = f"/p/{mate.token}"
    for address in (plan, f"{plan}/courses", f"{plan}/courses/{index}"):
        assert "Your class is already here" in web.get(address).text
    today = web.get(plan).text  # under the next step, where it is met, and not where messages stand
    assert today.index("w-next") < today.index("class-found") < today.index("w-todo")
    form = _form(web.get(f"{plan}/courses").text)
    page = unescape(web.post(f"{plan}/classes", data={**form, "action": "yes"}).text)
    assert "Your class's topics, flashcards and questions are on each course's page." in page
    assert "class-found" not in page and "With your class" in page
    page = unescape(web.get(f"{plan}/courses/{index}").text)
    assert SUMMARY["overview"] in page and "Take the class's 2 flashcards" in page
    assert "Your class, by your timetable" in page and first.token not in page
    # "Not my class" on the course's page.
    back = {"back": "course", "shown": str(index), "action": "no"}
    page = unescape(web.post(f"{plan}/classes", data=back).text)
    assert "Your class, by your timetable" not in page and SUMMARY["overview"] not in page
    assert not web.get(f"{plan}/courses").text.count("class-found")


def test_a_course_unticked_is_not_theirs_and_a_course_not_shown_is_nothing(tmp_path, web):
    _first, index = _student(tmp_path)
    mate = _mate(tmp_path)
    web.post(f"/p/{mate.token}/classes", data={"action": "yes", "course": "7", "back": "today"})
    assert not _now(tmp_path, mate).options.get("class_known")
    web.post(f"/p/{mate.token}/classes", data={"action": "yes", "shown": str(index), "back": "today"})
    assert _now(tmp_path, mate).options["class_off"] == [KEY]
    assert web.post("/p/nobody/classes", data={"action": "yes"}).status_code == 404


def test_a_course_unlinked_from_moodle_is_no_longer_what_a_class_is_known_by(tmp_path, web):
    first, index = _student(tmp_path)
    mate = _mate(tmp_path)
    assert service.classes_found(tmp_path, mate)
    web.post(f"/p/{first.token}/courses/{index}/moodle", data={"action": "unlink"})
    assert service.classes_found(tmp_path, mate) == []


def test_the_privacy_page_and_the_terms_say_it(web):
    page = unescape(web.get("/privacy").text)
    assert "Your class, by its lectures" in page
    assert "whose Moodle has the same files or whose timetable has the same lectures" in page
    assert "the same lectures in their timetable" in unescape(web.get("/terms").text)
