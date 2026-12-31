"""
What was taught before a plan began (DECISIONS.md D344). The owner, 2026-12-25, about whoever starts once
the lectures are over (translated): "maybe we should ask which topics they skipped instead of which weeks,
because reasonably nobody remembers the weeks they skipped".

What such a student would notice: each course is its weeks of lectures and not one lump, two in a session at
most and never more than it has time for; the courses take turns; what the plan has no time for is said by
name, on the first plan and on the course's page; and what they skipped is asked once, by what the lectures
were on, or as the last few of them. A plan begun with the lectures is what it was.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import i18n, service
from cps.assistant import Exam, Preferences, Quick, Quiz, Topic, schedule
from cps.memory import MemoryState
from cps.plan import Block

SEMESTER = (Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics").read_bytes()
LATE = datetime(2026, 12, 25, 13, 0, tzinfo=UTC)  # the lectures over, the exams a few weeks away
COURSE = "Algebra 3"  # Mondays 14:00 to 15:30, its tutorial Thursdays 16:00 to 17:30, eleven weeks
WEEKS = 66  # of lectures in the timetable, over its six courses
ON = [
    "Groups and subgroups",
    "Vector spaces",
    "Bases and dimension",
    "Linear maps",
    "Matrices",
    "Determinants",
    "Eigenvalues",
    "Diagonalisation",
    "Bilinear forms",
    "Inner products",
    "Spectral theorem",
]


def begun(now: datetime = LATE, **options) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=now)
    return service.revise_subscription(sub, now=now, **options) if options else sub


def plan_of(sub: service.Subscription) -> service.PlanReport:
    return service.PlanReport.from_dict(sub.plan)


def index_of(sub: service.Subscription, course: str = COURSE) -> int:
    return service.topic_courses(sub).index(course)


def ours(sub: service.Subscription, course: str = COURSE) -> list[dict]:
    return [s for s in plan_of(sub).specs if s["subject"] == course]


def taught(sub: service.Subscription, course: str = COURSE) -> list[date]:
    return list(service._teaching(sub, course)[0])


def named(sub: service.Subscription, course: str = COURSE, titles: list[str] = ON) -> service.Subscription:
    """The course with a topic a week, as its Moodle or a classmate's list gives them."""
    items = [
        {"title": title, "week": n, "lecture": None, "monday": monday.isoformat()}
        for n, (monday, title) in enumerate(zip(taught(sub, course), titles, strict=False), start=1)
    ]
    return service.with_course_topics(sub, {"course": course, "items": items, "from": None, "facts": {}})


def reviews_in(sub: service.Subscription) -> list[service.SessionView]:
    return sorted((s for s in plan_of(sub).sessions if "review" in s.kind), key=lambda s: s.start_day)


@pytest.fixture(scope="module")
def late() -> service.Subscription:
    return begun()


# --------------------------------------------------------------------------- #
# The weeks behind a plan are its topics
# --------------------------------------------------------------------------- #


def test_the_weeks_behind_a_plan_are_topics_two_at_a_time_and_every_one_is_there(late):
    assert [s["topic"] for s in ours(late)] == [
        "weeks of 28 Sep, 05 Oct",
        "weeks of 12 Oct, 19 Oct",
        "weeks of 02 Nov, 09 Nov",  # the autumn break between them is nobody's week
        "weeks of 16 Nov, 23 Nov",
        "weeks of 30 Nov, 07 Dec",
        "week of 14 Dec",
    ]
    for course in service.topic_courses(late):
        specs = ours(late, course)
        weeks = [w for s in specs for w in service._topic_weeks(s["topic"])]
        assert weeks == [service._week_label(m) for m in taught(late, course)]  # each once, in order
        assert [s["weeks"] for s in specs] == [len(service._topic_weeks(s["topic"])) for s in specs]
    # Every lecture of the timetable is in one of them, and none of them was seen by the app being taught.
    assert sum(len(s["lectures"]) for s in plan_of(late).specs) == len(late_lectures(late))
    assert all(s["behind"] and s["available_day"] == 0.0 and s["taught_day"] < 0 for s in ours(late))


def late_lectures(sub: service.Subscription) -> list:
    report = service.analyse_calendar(SEMESTER, start=plan_of(sub).settings.start, tz="Europe/Paris")
    courses = {c.casefold() for c in service.topic_courses(sub)}
    return [x for x in report.lectures if x.course.casefold() in courses]


def test_a_session_too_short_for_two_weeks_has_one():
    """An hour is long enough for one week's self-test, three quarters of an hour the least (D48)."""
    short = ours(begun(block_minutes=60))
    assert [s["topic"] for s in short] == [f"week of {service._week_label(m)}" for m in taught(begun())]
    assert all(s["weeks"] == 1 for s in short)
    # Longer than two weeks need, it has no third: three names are not read at a glance.
    assert max(s["weeks"] for s in ours(begun(block_minutes=180))) == service.WEEKS_A_SESSION


def test_a_week_of_many_hours_keeps_to_itself():
    """A week whose lectures are two topics of their own (D50) is a session on it all, not one half of it
    with half of the next week's: six hours a week of algebra are a self-test a week."""
    text = SEMESTER.decode()
    for lecture in text.split("BEGIN:VEVENT"):
        if f"SUMMARY:{COURSE}, Grp: CM" in lecture:  # Mondays at 14:00: again at 8:00, for three hours
            more = lecture.replace("T140000", "T080000").replace("T153000", "T110000")
            text = text.replace(lecture, f"{lecture}BEGIN:VEVENT{more.replace('UID:', 'UID:more-')}")
    sub = service.start_subscription(tz="Europe/Paris", ics=text.encode(), now=LATE)
    topics = [s["topic"] for s in ours(sub)]
    assert topics[:3] == ["week of 28 Sep", "week of 05 Oct", "week of 12 Oct"]
    assert all(len(service._topic_weeks(t)) == 1 for t in topics) and len(topics) == 11
    behind = service._behind(
        [
            (date(2026, 9, 28), [["a"], ["b"], ["c"]]),
            (date(2026, 10, 5), [["d"]]),
            (date(2026, 10, 12), [["e"]]),
            (date(2026, 10, 19), [["f"], ["g"]]),
        ],
        90,
    )
    # What is left over of a longer week goes with the next one, when that is of one part.
    assert [[u.label for u in group] for group in behind] == [
        ["28 Sep (1 of 3)", "28 Sep (2 of 3)"],
        ["28 Sep (3 of 3)", "05 Oct"],
        ["12 Oct"],
        ["19 Oct (1 of 2)", "19 Oct (2 of 2)"],
    ]


def test_a_plan_begun_with_the_lectures_is_what_it_was():
    """Nothing behind it, or a few lectures of the week it begins in: as before (AUDIT 280)."""
    monday = begun(datetime(2026, 9, 28, 6, 0, tzinfo=UTC))
    assert not any(s.get("behind") for s in plan_of(monday).specs)
    wednesday = begun(datetime(2026, 9, 30, 6, 0, tzinfo=UTC))
    assert [s["topic"] for s in ours(wednesday)][:2] == ["taught before 30 Sep", "week of 28 Sep"]


def test_begun_in_the_middle_of_the_term_only_the_weeks_behind_are_grouped():
    """On a Wednesday of November: the weeks over are two at a time, and Monday's lecture is with the rest
    of its week, not a topic of its own."""
    sub = begun(datetime(2026, 11, 4, 9, 0, tzinfo=UTC))
    topics = [s["topic"] for s in ours(sub)]
    assert topics[:4] == [
        "weeks of 28 Sep, 05 Oct",
        "weeks of 12 Oct, 19 Oct",
        "week of 02 Nov",
        "week of 09 Nov",
    ]
    this_week = ours(sub)[2]
    assert len(this_week["lectures"]) == 2 and not this_week.get("behind")
    assert not any("taught before" in s["topic"] for s in plan_of(sub).specs)


def test_a_lecture_missed_takes_its_week_out_and_the_others_keep_their_names(late):
    [spectral] = [x["at"] for x in service.missed_view(late, index_of(late), LATE)["weeks"][2]["lectures"]][
        :1
    ]
    marked = service.set_missed(late, index_of(late), [spectral], now=LATE)  # one of 30 November's
    before, after = ([s["topic"] for s in ours(x)] for x in (late, marked))
    assert "week of 30 Nov" in after and "week of 07 Dec" in after
    assert set(before) - set(after) == {"weeks of 30 Nov, 07 Dec"}  # that group alone was made again
    assert sum(s.get("weeks", 1) for s in ours(marked)) == 11


# --------------------------------------------------------------------------- #
# The courses in turn, and what there is no time for
# --------------------------------------------------------------------------- #


def test_the_courses_take_turns_and_no_week_is_tested_twice_before_every_one_once(late):
    """Begun on 25 December, all of it as faded: before, the course of the first exam took every block."""
    tests = reviews_in(late)
    seen: Counter[str] = Counter()
    for s in tests:
        seen[s.subject] += 1
        waiting = [c for c in service.topic_courses(late) if exam_day(late, c) > s.start_day]
        assert max(seen[c] for c in waiting) - min(seen[c] for c in waiting) <= 2, s.topic
        if len(seen) == 6 and sum(seen.values()) == 12:
            break
    firsts = [s.topic for s in tests]
    assert len(set(firsts[:12])) == 12  # twelve self-tests, twelve different topics


def exam_day(sub: service.Subscription, course: str) -> float:
    return next(s["exam_day"] for s in plan_of(sub).specs if s["subject"] == course)


def test_it_tests_more_and_promises_less_than_one_topic_a_course(late):
    """The lump had two or three self-tests a course and "about 100 %" at the exam (AUDIT 283)."""
    tests = reviews_in(late)
    covered = {(s.subject, w) for s in tests for w in service._topic_weeks(s.topic.split(" · ")[-1])}
    assert len(tests) >= 30 and len(covered) >= 55
    planned = [service.exam_path(late, c, LATE)["planned"] for c in service.topic_courses(late)]
    assert min(planned) >= 80 and max(planned) <= 95
    for course in service.topic_courses(late):
        assert sum(s.subject == course for s in tests) >= 4, course


def test_what_the_plan_has_no_time_for_is_said_by_name(late):
    """On the course's page: exactly the topics with no self-test before the exam and under the target on
    its day, by what their lectures were on, or by their weeks where nobody gave them names."""
    sub = named(late)
    left = 0
    for course in service.topic_courses(sub):
        path = service.exam_path(sub, course, LATE)
        tested = {s.title for s in reviews_in(sub)}
        without = [s for s in ours(sub, course) if s["name"] not in tested]
        weeks = [w for s in without for w in service._topic_weeks(s["topic"])]
        left += len(weeks)
        if not without:
            assert path["left"] is None
            continue
        assert path["left"]["weeks"] == len(weeks)
        if course == COURSE:
            known = dict(zip([service._week_label(m) for m in taught(sub)], ON, strict=True))
            assert path["left"]["names"] == [known[w] for w in weeks][: service.PATH_LEFT_SHOWN]
        else:
            assert all(name.startswith("week") for name in path["left"]["names"])
    assert 0 < left < WEEKS / 4
    # The first plan says how many, at each pace, before one is chosen: a gentler one leaves more out.
    paces = {p["key"]: p["left"] for p in service.first_plan_view(sub, LATE)["paces"]}
    assert paces[next(p["key"] for p in service.first_plan_view(sub, LATE)["paces"] if p["chosen"])] == left
    assert paces["light"] >= paces["normal"] >= paces["intense"]
    # As it is said there: of ten lectures (AUDIT 339). "50 weeks of lectures" were every course's, added up.
    view = service.first_plan_view(sub, LATE)
    time = {p["key"]: p["time"] for p in view["paces"]}
    assert time["normal"] == service._in_ten(1 - paces["normal"] / WEEKS) and time["light"] < time["normal"]
    assert [service._in_ten(share) for share in (0, 0.01, 0.34, 0.99, 1)] == [0, 1, 3, 9, 10]
    # More hours a week make room, as the page says.
    roomy = service.revise_subscription(sub, preferences={"weekly_hours": 25.0}, blocks_per_day=3, now=LATE)
    paths = [service.exam_path(roomy, c, LATE) for c in service.topic_courses(roomy)]
    assert sum(p["left"]["weeks"] for p in paths if p["left"]) < left


def test_the_steps_to_the_exam_are_named_by_what_their_lectures_were_on(late):
    path = service.exam_path(named(late), COURSE, LATE)
    reviews = [s["topic"] for s in path["steps"] if s["now"] is not None]
    assert reviews[0] == "Groups and subgroups · Vector spaces" and COURSE not in " ".join(reviews)
    unnamed = [s["topic"] for s in service.exam_path(late, COURSE, LATE)["steps"] if s["now"] is not None]
    assert unnamed[0] == "weeks of 28 Sep and 5 Oct"


def test_a_plan_that_has_time_for_everything_says_nothing():
    monday = begun(datetime(2026, 12, 21, 7, 0, tzinfo=UTC), preferences={"weekly_hours": 30.0})
    paths = [service.exam_path(monday, c, LATE) for c in service.topic_courses(monday)]
    assert all(p["left"] is None for p in paths)


# --------------------------------------------------------------------------- #
# Quizzes in class ask about what is recent
# --------------------------------------------------------------------------- #


def blocks(days: int) -> list[Block]:
    return [Block(slot=d * 48 + 36, day=d, start_day=d + 0.75) for d in range(days)]


def test_a_quiz_next_week_is_not_prepared_for_with_the_first_lectures():
    """All that is behind a plan is as faded: the quiz's self-tests take the latest of it."""
    old = [
        Topic(
            f"w{k}", "Algebra", MemoryState(6.0, 5.0), 0.0, 0.0, 40.0, f"week {k}", taught_day=-60.0 + 10 * k
        )
        for k in range(6)
    ]
    result = schedule(
        blocks(39), first_weekday=0, topics=old, quizzes=[Quiz("Algebra, quiz", "Algebra", 4.9, 2)]
    )
    prepared = [s.title for s in result.sessions if "quiz" in s.why]
    assert prepared == ["w5", "w4"]


def test_only_the_recent_weeks_are_kept_ready_for_a_course_with_quizzes():
    """Begun on 4 November: 19 October's lectures are two weeks old and held above the quizzes' recall,
    28 September's are tested when they fade, as any others."""
    now = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
    quizzed = service.set_quizzes(begun(now), COURSE, True, now=now)
    first = {s.topic.split(" · ")[1]: s for s in reversed(reviews_in(quizzed)) if s.subject == COURSE}
    recent, old = first["weeks of 12 Oct, 19 Oct"], first["weeks of 28 Sep, 05 Oct"]
    assert recent.recall > 0.9 >= old.recall and recent.start_day < old.start_day


# --------------------------------------------------------------------------- #
# Who had a plan already
# --------------------------------------------------------------------------- #


def answered(sub: service.Subscription, topic: str, day: int, grade: str = "good") -> service.SessionView:
    """A self-test on the 90 minutes from 08:00 of a day of the plan, answered."""
    start = datetime(2026, 12, 25, 7, 0, tzinfo=UTC) + timedelta(days=day)
    model = plan_of(sub).sessions[0]
    return replace(
        model,
        kind="review",
        subject=COURSE,
        topic=f"{COURSE} · {topic}",
        start=service._iso(start),
        end=service._iso(start + timedelta(minutes=90)),
        start_day=day + 8 / 24,
        day=day,
        grade=grade,
        outcome="recalled",
    )


def test_the_self_tests_of_the_lump_count_for_the_weeks_in_turn(late):
    """Two done on "taught before 25 Dec" before the app was brought up to date: they are kept, and are the
    first two groups' of its weeks, so that nothing the student did is lost or asked again at once."""
    plan = plan_of(late)
    old = [answered(late, "taught before 25 Dec", 1), answered(late, "taught before 25 Dec", 3)]
    names = [s["name"] for s in ours(late)]
    counted = service._reviews(plan.specs, old)
    assert [name for _s, name in counted] == names[:2]
    history = replace(plan, history=tuple(old))
    states = service._replay(plan.specs, old, service.model_of(plan.settings))
    assert states[names[0]][1] == old[0].start_day and states[names[1]][1] == old[1].start_day
    assert states[names[2]][1] == 0.0
    had = replace(late, plan=history.to_dict(), outcomes={service.session_id(x): "most" for x in old})
    later = LATE + timedelta(days=4)
    again = service.refresh_subscription(had, now=later, reread=False)
    kept = [s for s in plan_of(again).history if "taught before" in s.topic]
    assert len(kept) == 2 and all(s.grade == "good" for s in kept)
    following = [s.title for s in reviews_in(again) if s.subject == COURSE]
    assert following[0] == names[2]  # what was not tested yet comes first


def test_a_self_test_on_weeks_grouped_otherwise_since_still_counts(late):
    """Sessions made an hour long: the weeks are one a topic, and the self-test on two is the first's."""
    plan = plan_of(begun(block_minutes=60))
    names = [s["name"] for s in plan.specs if s["subject"] == COURSE]
    [(_s, name)] = service._reviews(plan.specs, [answered(late, "weeks of 12 Oct, 19 Oct", 1)])
    assert name == names[2] == f"{COURSE} · week of 12 Oct"
    # On weeks nobody has in a topic any more, it counts for none.
    assert service._reviews(plan.specs, [answered(late, "weeks of 01 Jun, 08 Jun", 1)]) == []


def test_a_self_test_answered_stays_done_when_both_its_weeks_are_said_missed_after(late):
    """There was nothing to recall, so it counts for no topic; but the student was there, that day."""
    first = next(s for s in reviews_in(late) if s.subject == COURSE)
    sid = service.session_id(first)
    after = datetime.fromisoformat(first.end) + timedelta(hours=1)
    told = service.report_session(late, sid, "forgot", now=after)
    index = index_of(told)
    both = [x["at"] for w in service.missed_view(told, index, after)["earlier"][-2:] for x in w["lectures"]]
    marked = service.set_missed(told, index, both, now=after)
    assert first.topic not in {s["name"] for s in plan_of(marked).specs}
    [kept] = [s for s in plan_of(marked).history if s.topic == first.topic]
    assert service.session_id(kept) == sid and kept.grade == "again" and marked.outcomes[sid] == "forgot"
    counted = {service.session_id(s) for s, _name in service._reviews(plan_of(marked).specs, [kept])}
    assert sid not in counted
    learnt = [s.topic for s in plan_of(marked).sessions if s.kind == "learn"]
    assert set(learnt) == {f"{COURSE} · week of 28 Sep", f"{COURSE} · week of 05 Oct"}
    # And back: said to have been there after all, it counts again.
    back = service.set_missed(marked, index, [], now=after)
    [(_s, name)] = service._reviews(plan_of(back).specs, [kept])
    assert name == first.topic


# --------------------------------------------------------------------------- #
# Its names, its cards and its files
# --------------------------------------------------------------------------- #


def test_two_weeks_are_named_in_each_language():
    said = {
        "en": "Algebra 3 · weeks of 28 Sep and 5 Oct",
        "it": "Algebra 3 · settimane del 28 set e 5 ott",
        "fr": "Algebra 3 · semaines du 28 sept. et 5 oct.",
        "es": "Algebra 3 · semanas del 28 sept y 5 oct",
    }
    for lang, words in said.items():
        with i18n.use(lang):
            assert service.topic_words("Algebra 3 · weeks of 28 Sep, 05 Oct") == words
    part = service.topic_words("weeks of 16 Nov (2 of 2), 23 Nov")
    assert part == "weeks of 16 Nov (2 of 2) and 23 Nov"


def test_a_session_on_two_weeks_has_the_cards_the_files_and_the_plan_of_both(tmp_path, late):
    from cps import cards

    sub = named(late)
    [first, second] = [m.isoformat() for m in taught(sub)[:2]]
    for n, monday in enumerate(taught(sub)[:3], start=1):
        link = {"title": f"Slides {n}", "url": f"https://example.org/{n}", "week": monday.isoformat()}
        sub = service.add_course_link(sub, index_of(sub), link)
    service.save_subscription(tmp_path, sub)
    where = service._store(tmp_path)
    for front, week in (("G", first), ("V", second), ("B", taught(sub)[2].isoformat())):
        cards.add(where, sub.token, COURSE, [(front, "answer")], LATE, week=week)
    session = next(s for s in reviews_in(sub) if s.subject == COURSE)
    sid = service.session_id(session)
    assert service._session_weeks(sub, sid) == [first, second]
    card = service.session_card(sub, sid, LATE)
    assert card["week"] == f"{first},{second}" and card["about"] == "Groups and subgroups · Vector spaces"
    assert card["syllabus"] == ON[:2]
    review = service.card_review_view(tmp_path, sub, LATE, course=COURSE, week=card["week"])
    assert review["week_cards"] == 2 and review["week_label"] == "weeks of 28 Sep and 5 Oct"
    files = service.week_materials(sub, COURSE, LATE, [first, second])
    assert [f["title"] for f in files] == ["Slides 1", "Slides 2"]
    # Its weeks on the course's page: both reviewed once it is done, both with the one ahead of it.
    states = service._week_states(sub, COURSE, taught(sub), date(2026, 12, 25), LATE)
    assert [w["ahead"] for w in states[:2]] == [states[0]["ahead"]] * 2 and states[0]["ahead"] >= 1


# --------------------------------------------------------------------------- #
# What was skipped, by name
# --------------------------------------------------------------------------- #


def rows(view: dict) -> list[tuple[str, str, bool]]:
    return [
        (r["name"], r["days"], r["missed"]) for w in (*view["weeks"], *view["earlier"]) for r in w["rows"]
    ]


def test_a_course_with_names_is_asked_about_by_them(late):
    """A row a week by what its lectures were on, the latest first, its days beside it; one tap is all of
    that week's lectures, and what the plan does with them is said by the same name."""
    sub = named(late)
    view = service.missed_view(sub, index_of(sub), LATE)
    assert view["named"] and view["last"] == [] and view["lectures"] == 22
    assert [name for name, _days, _missed in rows(view)] == ON[::-1]
    assert rows(view)[0] == ("Spectral theorem", "Mon 14 Dec, Thu 17 Dec", False)
    [spectral] = view["weeks"][0]["rows"]
    marked = service.set_missed(sub, index_of(sub), spectral["at"].split(), now=LATE)
    after = service.missed_view(marked, index_of(sub), LATE)
    assert rows(after)[0][2] and sum(missed for *_x, missed in rows(after)) == 1
    [learning] = after["learning"]
    assert learning["name"] == "Spectral theorem" and learning["lectures"] == "Mon 14 Dec, Thu 17 Dec"
    assert after["todo"] == 2 and learning["when"]


def test_a_week_of_which_one_lecture_was_missed_says_which_and_stays_so(late):
    """Said of one class in the calendar: the week's row is on, for that one only, and sending the list
    back as it is shown does not add the other."""
    sub = named(late)
    index = index_of(sub)
    tutorial = service.missed_view(sub, index, LATE)["weeks"][0]["lectures"][1]["at"]
    marked = service.set_missed(sub, index, [tutorial], now=LATE)
    view = service.missed_view(marked, index, LATE)
    assert rows(view)[0] == ("Spectral theorem", "only Thu 17 Dec", True)
    shown = [at for w in view["weeks"] for r in w["rows"] if r["missed"] for at in r["at"].split()]
    assert shown == [tutorial]
    assert service.set_missed(marked, index, shown, now=LATE) is marked


def test_a_name_for_each_lecture_is_a_row_for_each():
    """Two lectures in the week and two topics: each its own, in the order taught, then the tutorial."""
    lectures = [
        {"at": "a", "day": "Mon 7 Dec", "time": "14:00", "kind": "", "missed": False, "timed": False},
        {"at": "b", "day": "Wed 9 Dec", "time": "10:00", "kind": "", "missed": True, "timed": False},
        {
            "at": "c",
            "day": "Thu 10 Dec",
            "time": "16:00",
            "kind": "tutorial",
            "missed": False,
            "timed": False,
        },
    ]
    found = service._missed_rows(["Inner_products", "Orthogonal bases"], lectures)
    assert [(r["name"], r["days"], r["at"], r["missed"]) for r in found] == [
        ("Inner products", "Mon 7 Dec", "a", False),
        ("Orthogonal bases", "Wed 9 Dec", "b", True),
        ("Tutorial", "Thu 10 Dec", "c", False),
    ]
    # Three topics over two lectures say nothing of which was which: one row, the whole week.
    [week] = service._missed_rows(["A", "B", "C"], [{**x, "missed": False} for x in lectures])
    assert week["name"] == "A · B · C" and week["at"] == "a b c"
    assert service._missed_rows([], lectures) == []


def test_without_names_the_last_few_are_a_tap(late):
    """Who stopped going knows how many, not which days (the owner's own case: "the last 5 algebra
    lectures"): ten, then five, then none again, and one marked before that run stays."""
    index = index_of(late)
    view = service.missed_view(late, index, LATE)
    assert not view["named"] and [x["n"] for x in view["last"]] == [3, 5, 10]
    assert all(not w["rows"] for w in view["weeks"])
    october = view["earlier"][-1]["lectures"][0]["at"]
    sub = service.set_missed(late, index, [october], now=LATE)

    def missed(x: service.Subscription) -> list[bool]:
        return [y.missed for y in service._lectures_so_far(x, COURSE, LATE)]

    ten = service.miss_last(sub, index, 10, now=LATE)
    assert missed(ten) == [True] + [False] * 11 + [True] * 10
    assert [x["on"] for x in service.missed_view(ten, index, LATE)["last"]] == [False, False, True]
    five = service.miss_last(ten, index, 5, now=LATE)
    assert missed(five) == [True] + [False] * 16 + [True] * 5
    back = service.miss_last(five, index, 5, now=LATE)
    assert missed(back) == [True] + [False] * 21 and back.plan == sub.plan
    for wrong in (0, 4, -5, 1000):
        with pytest.raises(service.InvalidInput, match="how many"):
            service.miss_last(sub, index, wrong, now=LATE)


def test_every_course_is_on_one_page_in_the_order_of_their_exams(tmp_path, late):
    view = service.skipped_view(tmp_path, named(late), LATE)
    assert {v["course"] for v in view} == set(service.topic_courses(late)) and len(view) == 6
    days = [exam_day(late, v["course"]) for v in view]
    assert days == sorted(days)
    assert [v["named"] for v in view].count(True) == 1
    # Once an exam is over its course is not asked about.
    after = LATE + timedelta(days=int(min(days)) + 1)
    assert len(service.skipped_view(tmp_path, late, after)) < 6


def test_today_asks_it_once_and_only_of_who_started_after_the_lectures(late):
    asked = service.skipped_question(late, LATE)
    assert asked["key"] == "skipped" and asked["href"] == "/missed" == service.fit_target("skipped")
    # From the first day, when nothing else that makes the plan fit is asked; and never among those.
    assert service.fit_question(late, LATE) is None
    assert service.fit_question(late, LATE + timedelta(days=1))["key"] != "skipped"
    for go in (True, False):
        settled = service.answer_fit(late, "skipped", go, LATE)
        assert service.skipped_question(settled, LATE + timedelta(days=9)) is None
    # Said already, from a session or the calendar: not asked.
    said = service.miss_last(late, index_of(late), 3, now=LATE)
    assert service.skipped_question(said, LATE) is None
    # Begun with the lectures: none of them was before the plan.
    assert service.skipped_question(begun(datetime(2026, 9, 28, 6, 0, tzinfo=UTC)), LATE) is None
    # The exams over, there is nothing left to learn.
    last = max(exam_day(late, c) for c in service.topic_courses(late))
    assert service.skipped_question(late, LATE + timedelta(days=int(last) + 1)) is None


# --------------------------------------------------------------------------- #
# The pages
# --------------------------------------------------------------------------- #

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from cps.web import Config, create_app  # noqa: E402


@contextmanager
def open_app(store: Path, *subs: service.Subscription, now: datetime = LATE) -> Iterator[TestClient]:
    for sub in subs:
        service.save_subscription(store, sub)
    config = Config(store=store, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config), follow_redirects=False) as web:
        yield web


def read(web: TestClient, path: str) -> str:
    answer = web.get(path)
    assert answer.status_code == 200, (path, answer.status_code)
    return unescape(answer.text)


def test_each_pace_says_beside_it_how_much_there_is_time_for(tmp_path, late):
    """Found walking in as a newcomer on New Year's Eve (AUDIT 339): the first plan said, at its foot, that
    "50 weeks of lectures" got no self-test, in a semester of fifteen."""
    begun_now = replace(late, options={**late.options, "first_run": {"step": "plan"}})
    with open_app(tmp_path, begun_now) as web:
        page = read(web, f"/p/{late.token}/start/plan")
        for pace in service.first_plan_view(late, LATE)["paces"]:
            beside = page.split(f'<section class="card fp-view fp-{pace["key"]}">')[1]
            beside = beside.split('<p class="hint fp-most">')[1].split("</p>")[0]
            says = f"There is time to go over about {pace['time']} lecture"
            assert (says in beside) == bool(pace["left"]), pace["key"]
        assert "weeks of lectures get" not in page
        service.save_subscription(
            tmp_path, replace(begun_now, options={**begun_now.options, "lang": "fr"})
        )  # "cours" is a course there too: said of what was taught, by tens in a hundred
        in_french = read(web, f"/p/{late.token}/start/plan")
        assert re.search(r"revoir environ \d0 % de ce que tu as vu en cours", in_french)


def ticks(card: str) -> list[tuple[str, bool]]:
    return [(at, bool(on)) for at, on in re.findall(r'name="at" value="([^"]+)"( checked)?', card)]


def test_the_question_leads_to_the_page_and_a_topic_tapped_there_is_learned_first(tmp_path, late):
    sub = service.finish_first_run(named(late))
    here = f"/p/{sub.token}"
    with open_app(tmp_path, sub) as web:
        today = read(web, here)
        # Under the first day's session, which is there too, and before the rest of the page.
        assert "Skipped some lectures?" in today and "No, I followed them" in today
        assert today.index("Skipped some lectures?") < today.index('id="todo-title"')
        went = web.post(f"{here}/fit", data={"key": "skipped", "go": "1"})
        assert went.headers["location"] == f"{here}/missed"
        page = read(web, f"{here}/missed")
        assert page.count('class="card missed"') == 6 and "Last 5" in page  # five courses have no names
        card = page.split(f'id="missed-{index_of(sub)}"')[1].split('class="missed-plan"')[0]
        assert "Spectral theorem" in card and "Tap what you never studied." in card and "Last 5" not in card
        at, on = ticks(card)[0]
        assert not on and len(at.split()) == 2
        back = {"at": at, "next": f"{here}/missed?open={index_of(sub)}"}
        sent = web.post(f"{here}/courses/{index_of(sub)}/missed", data=back)
        assert sent.headers["location"] == back["next"]  # to the same page, that course open
        after = read(web, sent.headers["location"])
        card = after.split(f'id="missed-{index_of(sub)}"')[1].split("</ol>")[0]
        assert " open>" in card.split("<summary>")[0] and ticks(card)[0][1]
        assert "2 lectures to catch up on" in card and card.count("Spectral theorem") == 2
        assert "Skipped some lectures?" not in read(web, here)  # answered
    kept = plan_of(service.load_subscription(tmp_path, sub.token))
    learnt = [s for s in kept.sessions if s.kind == "learn"]
    assert learnt and {s.topic for s in learnt} == {f"{COURSE} · week of 14 Dec"}


def test_no_is_one_tap_and_the_day_goes_on(tmp_path, late):
    sub = service.finish_first_run(late)
    with open_app(tmp_path, sub) as web:
        said = web.post(f"/p/{sub.token}/fit", data={"key": "skipped", "go": "0"})
        assert said.headers["location"] == f"/p/{sub.token}"
        assert "Skipped some lectures?" not in read(web, f"/p/{sub.token}")
        # It can still be said later, from Courses or on the course's page.
        assert f'href="/p/{sub.token}/missed"' in read(web, f"/p/{sub.token}/courses")
        assert "Missed some lectures?" in read(web, f"/p/{sub.token}/courses/{index_of(sub)}")


def test_the_last_five_in_a_tap_and_a_wrong_number_is_refused(tmp_path, late):
    index, here = index_of(late), f"/p/{late.token}"
    with open_app(tmp_path, late) as web:
        page = read(web, f"{here}/courses/{index}?missed=1")
        assert page.count('name="last"') == 3 and 'aria-pressed="true">Last' not in page
        web.post(f"{here}/courses/{index}/missed", data={"last": "5"})
        page = read(web, f"{here}/courses/{index}?missed=1")
        card = page.split('id="missed"')[1].split('id="missed-plan"')[0]
        assert (
            sum(on for _at, on in ticks(card)) == 5
            and 'value="5" class="btn btn-sm" aria-pressed="true"' in card
        )
        for wrong in ("7", "x", "-5", "5.0"):
            assert web.post(f"{here}/courses/{index}/missed", data={"last": wrong}).status_code == 400
        # `next` is one of the plan's own pages, or nothing.
        out = web.post(f"{here}/courses/{index}/missed", data={"last": "3", "next": "https://example.org"})
        assert out.headers["location"] == f"{here}/courses/{index}?missed=1#missed"


def test_the_course_s_page_says_what_the_plan_has_no_time_for(tmp_path, late):
    sub = named(service.revise_subscription(late, preferences={"weekly_hours": 10.0}, now=LATE))
    left = service.exam_path(sub, COURSE, LATE)["left"]
    with open_app(tmp_path, sub) as web:
        page = read(web, f"/p/{sub.token}/courses/{index_of(sub)}")
    assert "Skipped some topics?" in page
    said = page.split('class="notice path-left"')[1].split("</p>")[0]
    assert all(name in said for name in left["names"]) and f"/p/{sub.token}/settings/week" in said


def test_a_classmate_s_topics_give_the_names_in_a_tap(tmp_path, late):
    """Where a course has no names and someone of the same university shared its topics: taken from here,
    and back to the list, by name."""
    sharer = replace(begun(), token="sharer-" + "x" * 25)
    reader = replace(late, token="reader-" + "y" * 25)
    index, here = index_of(late), f"/p/{reader.token}"
    with open_app(tmp_path, sharer, reader) as web:
        for sub in (sharer, reader):
            joined = web.post(
                f"/p/{sub.token}/profile",
                data={"handle": sub.token[:6], "university": "Example University", "old_enough": "1"},
            )
            assert joined.status_code == 303, joined.text[:300]
        listed = "\n".join(f"Week {n}: {title}" for n, title in enumerate(ON, start=1))
        web.post(f"/p/{sharer.token}/topics/{index}", data={"text": listed, "share": "1", "save": "1"})
        page = read(web, f"{here}/courses/{index}?missed=1")
        card = page.split('id="missed"')[1].split('id="missed-plan"')[0]
        assert "A classmate shared this course's topics: Groups and subgroups" in card
        list_id = re.search(r'name="list" value="([^"]+)"', card).group(1)
        back = re.search(r'name="next" value="([^"]+)"', card).group(1)
        assert back == f"{here}/courses/{index}?missed=1#missed"
        taken = web.post(f"{here}/topics/{index}/take", data={"list": list_id, "next": back})
        assert taken.headers["location"] == back
        page = read(web, back.partition("#")[0])
    assert "Skipped some topics?" in page and "Tap what you never studied." in page
    assert "A classmate shared" not in page and "Last 5" not in page


# --------------------------------------------------------------------------- #
# Close to the exams: the topics first, then the past papers
# --------------------------------------------------------------------------- #


def behind(course: str, n: int, exam: float, **more) -> list[Topic]:
    """`n` topics of a course from before the plan, two weeks of lectures each, none gone over yet."""
    return [
        Topic(
            f"{course}-{k}",
            course,
            MemoryState(3.0, 5.0),
            0.0,
            0.0,
            exam,
            f"weeks {2 * k + 1} and {2 * k + 2}",
            taught_day=-14.0 * (n - k),
            whole=True,
            **more,
        )
        for k in range(n)
    ]


def two_a_day(days: int, first: int = 0) -> list[Block]:
    return [
        Block(slot=d * 48 + 16 + 3 * k, day=d, start_day=d + (8 + 1.5 * k) / 24)
        for d in range(first, days)
        for k in range(2)
    ]


def test_past_papers_wait_for_the_topics_and_still_come_before_each_exam():
    """Two weeks before the first exam everything is in its last days: the past papers took every block,
    and most of each course never had one. Now each course is gone over, as far as there is time, and its
    papers are in the days before its exam, all of them, with a session to spare."""
    courses = {"Algebra": 12.9, "Analysis": 14.9, "Statistics": 16.9}
    topics = [t for course, exam in courses.items() for t in behind(course, 5, exam)]
    exams = [Exam(course, day, practice_blocks=4) for course, day in courses.items()]
    plan = schedule(
        two_a_day(17),
        first_weekday=0,
        topics=topics,
        exams=exams,
        preferences=Preferences(weekly_blocks=None),
    )
    order = [(s.course, s.kind) for s in plan.sessions]
    assert plan.practice_left == {}
    for course, exam in courses.items():
        ours = [s for s in plan.sessions if s.course == course]
        papers = [s.block.start_day for s in ours if s.kind == "practice"]
        first_papers = min(papers)
        gone_over = {s.title for s in ours if s.kind != "practice" and s.block.start_day < first_papers}
        assert len(papers) == 4 and max(papers) < exam and len(gone_over) >= 3, course
    # The courses in turn meanwhile, none of them ahead of another by more than a topic or two.
    first = [course for course, kind in order[:9] if kind != "practice"]
    assert set(first) == set(courses) and max(first.count(c) for c in courses) <= 4


def test_when_the_papers_just_fit_they_come_first():
    """Four days and eight blocks before an exam with six of practice: one may still go to a topic, and
    one is spare; none of the papers is lost for it."""
    plan = schedule(
        two_a_day(4),
        first_weekday=0,
        topics=behind("Algebra", 5, 3.99),
        exams=[Exam("Algebra", 3.99, practice_blocks=6)],
        preferences=Preferences(weekly_blocks=None),
    )
    kinds = [s.kind for s in plan.sessions]
    assert plan.practice_left == {} and kinds.count("practice") == 6 and len(kinds) == 8


def test_who_began_with_the_lectures_has_the_past_papers_when_they_did():
    """Topics the plan saw being taught do not hold their exam's practice back (D46)."""
    late = [replace(t, taught_day=None) for t in behind("Algebra", 5, 12.9)]
    plan = schedule(
        two_a_day(13),
        first_weekday=0,
        topics=late,
        exams=[Exam("Algebra", 12.9, practice_blocks=4)],
        preferences=Preferences(weekly_blocks=None),
    )
    assert [s.kind for s in plan.sessions][:4] == ["practice"] * 4


def test_a_block_is_not_left_free_while_a_topic_may_never_have_its_turn():
    """Nothing has faded on the first morning. With time for every topic later, the block is left free,
    since a self-test does more once some of it is forgotten; without, it takes the first of them."""
    few, many = (
        schedule(
            two_a_day(8),
            first_weekday=0,
            topics=behind("Algebra", n, 7.9),
            preferences=Preferences(weekly_blocks=None),
        )
        for n in (3, 20)
    )
    assert few.sessions[0].block.day > 0 and len(few.sessions) >= 3
    assert many.sessions[0].block.day == 0 and many.sessions[0].title == "Algebra-0"
    assert many.sessions[0].recall > 0.9 and "there is not time for everything" in many.sessions[0].why
    assert len(many.sessions) == 16  # every block there is


def test_how_far_on_a_course_is_counts_its_weeks_and_not_its_topics():
    """A course with lectures missed has weeks that are topics of their own (D343). Three of those gone
    over are three weeks of nine, not half of its six topics: it goes before one that is half done."""

    def topic(course: str, k: int, done: bool, whole: bool) -> Topic:
        last = 0.5 if done else 0.0  # gone over on the plan's first day, or not yet
        return Topic(
            f"{course}-{k}", course, MemoryState(1.4, 6.0), last, 0.0, 30.0, taught_day=k - 90.0, whole=whole
        )

    missed = [topic("Algebra", k, k < 3, k >= 3) for k in range(6)]
    others = [topic("Ethics", k, k < 3, True) for k in range(6)]
    [first, *_rest] = schedule(two_a_day(4, first=3), first_weekday=0, topics=[*others, *missed]).sessions
    assert first.title == "Algebra-3"


def test_two_weeks_of_lectures_never_fit_a_quick_self_test():
    """Forty-five minutes between two classes are one week's (D48); a week alone still takes them."""
    gaps = [Quick(Block(slot=d * 48 + 24, day=d, start_day=d + 0.5), 45) for d in range(5, 9)]
    two = behind("Algebra", 2, 30.0)
    one = [replace(t, whole=False) for t in two]
    prefs = Preferences(weekly_blocks=None)
    assert not schedule([], first_weekday=0, topics=two, quick=gaps, preferences=prefs).sessions
    assert schedule([], first_weekday=0, topics=one, quick=gaps, preferences=prefs).sessions


def test_begun_two_weeks_before_the_exams_every_course_is_gone_over_and_rehearsed():
    """The whole way: the sample semester begun on 11 January, its exams from the 25th."""
    now = datetime(2027, 1, 11, 8, 0, tzinfo=UTC)
    sub = service.set_pace(service.begin_first_run(begun(now)), "intense", now)
    sessions = sorted(plan_of(sub).sessions, key=lambda s: s.start_day)
    for course in service.topic_courses(sub):
        own = [s for s in sessions if s.subject == course]
        papers = [s.start_day for s in own if s.kind == "practice"]
        assert papers and max(papers) < exam_day(sub, course), course
        before = {s.topic for s in own if "review" in s.kind and s.start_day < min(papers)}
        assert len(before) >= 3, course  # of its six topics
    left = [service.exam_path(sub, c, now)["left"] for c in service.topic_courses(sub)]
    assert sum(x["weeks"] for x in left if x) <= 6
