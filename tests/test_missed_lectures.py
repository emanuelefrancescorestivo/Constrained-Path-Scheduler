"""
Lectures the student missed (DECISIONS.md D343). The owner, 2026-12-25: "yesterday night knowing
that i skipped the last 5 algebra lectures i realised a student could not be able to follow the what
to do from the sessions page and recall the lecture notes".

What a student would notice: a lecture they say they missed is studied first and tested after, never
the other way round; it takes every other block until they have caught up, and every block only when
half would not be enough; what does not fit before the exam is said, with the lectures to start from;
and until it is learned nothing on any page counts it as known.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from html import unescape
from itertools import pairwise
from pathlib import Path

import pytest

from cps import service
from cps.assistant import Exam, Pin, Preferences, Quiz, Task, Topic, schedule
from cps.memory import MemoryState
from cps.plan import Block

MONDAY = 0
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SEMESTER = (EXAMPLES / "sample-semester.ics").read_bytes()
BEGUN = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)  # the semester's first Monday, 08:00 in Paris
LATE = datetime(2026, 12, 19, 8, 0, tzinfo=UTC)  # the Saturday after its last lecture
COURSE = "Algebra 3"  # Mondays 14:00 to 15:30, its tutorial Thursdays 16:00 to 17:30


def evenings(days: int, per_day: int = 2) -> list[Block]:
    """`per_day` blocks each evening from 18:00, `days` days from a Monday."""
    return [
        Block(slot=d * 48 + 36 + 3 * k, day=d, start_day=d + 0.75 + k / 16)
        for d in range(days)
        for k in range(per_day)
    ]


def topic(name: str, taught: float, exam: float = 60.0, course: str = "Algebra", **more) -> Topic:
    return Topic(name, course, MemoryState(1.4, 6.0), taught, taught, exam, f"week {name}", **more)


def fading(n: int, exam: float = 60.0, course: str = "Ethics") -> list[Topic]:
    """Weeks followed long ago: something to self-test in every block."""
    return [
        Topic(f"{course}-{k}", course, MemoryState(0.4, 6.0), -20.0, -20.0, exam, f"week {k}")
        for k in range(n)
    ]


def kinds(result, course: str | None = None) -> list[str]:
    return [s.kind for s in result.sessions if course is None or s.course == course]


# --------------------------------------------------------------------------- #
# The rules (`cps.assistant`)
# --------------------------------------------------------------------------- #


def test_a_missed_lecture_is_learned_before_it_is_tested():
    [learnt, *tests] = schedule(
        evenings(20), first_weekday=MONDAY, topics=[topic("w1", -3.0, learn=1, missed="Mon 7 Dec")]
    ).sessions
    assert learnt.kind == "learn" and learnt.title == "w1" and learnt.course == "Algebra"
    assert learnt.recall == 0.0 and learnt.stability_before == 0.0 and learnt.stability_after == 1.4
    assert "Mon 7 Dec" in learnt.what
    # Its memory starts when it is learned: the first self-test comes once that fades, not before.
    assert tests and all(s.kind in ("first review", "review") for s in tests)
    assert tests[0].kind == "first review" and tests[0].block.start_day > learnt.block.start_day + 0.9
    assert tests[0].recall <= 0.9


def test_nothing_not_learned_yet_is_tested_whatever_the_rule():
    """Not by the exam-day rule nor by a quiz's: a lecture never seen has nothing to recall."""
    one = topic("w1", -3.0, 3.9, learn=9)
    result = schedule(
        evenings(4),
        first_weekday=MONDAY,
        topics=[one],
        exams=[Exam("Algebra", 3.9, practice_blocks=1)],
        quizzes=[Quiz("Algebra, quiz", "Algebra", 2.9, 2)],
    )
    assert not {"first review", "review"} & set(kinds(result))
    assert result.learn_left == {"w1": 9 - kinds(result).count("learn")}


def test_catching_up_takes_every_other_block_while_there_is_time():
    """The other courses go on meanwhile: five lectures missed are not a week of nothing else."""
    late = [topic(f"w{k}", -30.0 + k, learn=1) for k in range(5)]
    result = schedule(evenings(8), first_weekday=MONDAY, topics=[*fading(9), *late])
    first_ten = kinds(result)[:10]
    assert first_ten[::2] == ["learn"] * 5 and "learn" not in first_ten[1::2]
    # In the order they were taught: each one builds on those before it.
    assert [s.title for s in result.sessions if s.kind == "learn"] == [f"w{k}" for k in range(5)]


def test_a_block_nothing_else_needs_is_not_left_free_while_there_is_a_lecture_to_learn():
    late = [topic(f"w{k}", -9.0 + k, learn=1) for k in range(4)]
    result = schedule(evenings(2), first_weekday=MONDAY, topics=late)
    assert kinds(result) == ["learn"] * 4


def test_every_block_goes_to_it_once_half_would_not_be_enough():
    """Six to learn and ten blocks before the exam, one of them its practice's: one block in two
    would take eleven."""
    late = [topic(f"w{k}", -30.0 + k, 4.9, learn=1) for k in range(6)]
    result = schedule(
        evenings(5),
        first_weekday=MONDAY,
        topics=[*fading(9), *late],
        exams=[Exam("Algebra", 4.9, practice_blocks=1)],
    )
    learnt = [i for i, kind in enumerate(kinds(result)) if kind == "learn"]
    assert len(learnt) == 6 and result.learn_left == {} and result.practice_left == {}
    # The exam's day is its practice's, which comes after what it asks about.
    assert learnt[-1] < 8 and kinds(result).index("practice") == 8


def test_when_not_everything_fits_one_block_of_practice_is_kept_and_the_first_taught_are_learned():
    late = [topic(f"w{k}", -30.0 + k, 3.4, learn=1) for k in range(8)]
    result = schedule(
        evenings(3),
        first_weekday=MONDAY,
        topics=late,
        exams=[Exam("Algebra", 3.4, practice_blocks=3)],
    )
    assert kinds(result) == ["learn"] * 5 + ["practice"]
    assert [s.title for s in result.sessions if s.kind == "learn"] == ["w0", "w1", "w2", "w3", "w4"]
    assert result.learn_left == {"w5": 1, "w6": 1, "w7": 1} and result.practice_left == {"Algebra": 2}


def test_no_exam_is_left_without_practice_for_a_course_behind():
    """Three exams in three days, one course with more to learn than there is time for."""
    late = [topic(f"w{k}", -30.0 + k, 5.4, course="Algebra", learn=1) for k in range(20)]
    exams = [Exam(c, 5.4 + k, practice_blocks=3) for k, c in enumerate(("Algebra", "Ethics", "Law"))]
    result = schedule(evenings(8), first_weekday=MONDAY, topics=late, exams=exams)
    before = [s for s in result.sessions if s.block.start_day < 5.4]
    assert {s.course for s in before if s.kind == "practice"} >= {"Algebra"}
    for exam in exams:
        assert [s for s in result.sessions if s.kind == "practice" and s.course == exam.course], exam.course
    # One done already: nothing more is kept for it while there is so much to learn.
    done = [replace(e, rehearsed=True) for e in exams]
    result = schedule(evenings(8), first_weekday=MONDAY, topics=late, exams=done)
    assert kinds(result)[:10] == ["learn"] * 10


def test_practice_waits_for_the_lectures_its_exam_asks_about_but_not_another_exams():
    late = [topic(f"w{k}", -30.0 + k, 12.8, learn=1) for k in range(3)]
    exams = [Exam("Algebra", 12.8, practice_blocks=2), Exam("Ethics", 13.8, practice_blocks=2)]
    result = schedule(evenings(14), first_weekday=MONDAY, topics=late, exams=exams)
    order = [(s.kind, s.course) for s in result.sessions]
    last = max(i for i, x in enumerate(order) if x[0] == "learn")
    assert order.index(("practice", "Algebra")) > last
    assert order.index(("practice", "Ethics")) < last
    assert result.practice_left == {}


def test_the_exam_with_most_to_learn_per_day_goes_first():
    near = [topic(f"n{k}", -9.0 + k, 6.9, course="Near", learn=1) for k in range(2)]
    far = [topic(f"f{k}", -20.0 + k, 40.0, course="Far", learn=1) for k in range(3)]
    learnt = [
        s.title
        for s in schedule(evenings(8), first_weekday=MONDAY, topics=[*far, *near]).sessions
        if s.kind == "learn"
    ]
    assert learnt == ["n0", "n1", "f0", "f1", "f2"]


def test_a_deadline_close_and_a_day_off_come_before_catching_up():
    late = [topic(f"w{k}", -9.0 + k, learn=1) for k in range(3)]
    result = schedule(
        evenings(7),
        first_weekday=MONDAY,
        topics=late,
        tasks=[Task("report", 1.0, 2)],
        preferences=Preferences(rest_weekdays=(2,), weekly_blocks=4),
    )
    assert kinds(result)[:2] == ["task", "task"]
    assert all(s.block.day != 2 for s in result.sessions)
    assert len(result.sessions) == 4  # the week's budget counts it like any session


def test_the_block_after_one_of_catching_up_goes_to_something_else():
    """The plan is made again at every answer: without the last session's kind, each time it would
    start with the lecture, and catching up would take every block after all."""
    topics = [*fading(6), topic("w1", -9.0, learn=2), topic("w2", -8.0, learn=1)]
    fresh = schedule(evenings(4), first_weekday=MONDAY, topics=topics)
    after = schedule(evenings(4), first_weekday=MONDAY, topics=topics, since_catch_up=0)
    assert kinds(fresh)[0] == "learn" and kinds(after)[:2] != ["learn", "learn"]
    assert kinds(after)[0] != "learn" and kinds(after)[1] == "learn"


def test_two_blocks_to_learn_are_known_only_after_the_second():
    long = topic("w1", -3.0, learn=2, learn_of=2)
    result = schedule(evenings(12), first_weekday=MONDAY, topics=[long])
    assert kinds(result)[:2] == ["learn", "learn"]
    first_test = next(s for s in result.sessions if s.kind != "learn")
    second = result.sessions[1]
    assert first_test.block.start_day > second.block.start_day
    assert result.learned["w1"] == second.block.start_day + 90 / 1440
    assert "Part 1 of 2." in result.sessions[0].what and "Part 2 of 2." in second.what


def test_a_class_to_come_the_student_will_not_attend_is_learned_from_its_start_on():
    """Its time is the student's: the catch-up may take it, and the topic waits for the week's
    other lectures before it is tested."""
    ahead = topic("w1", 4.9, learn=1, learn_day=2.75)
    result = schedule(evenings(12), first_weekday=MONDAY, topics=[ahead])
    assert result.sessions[0].kind == "learn" and result.sessions[0].block.start_day == 2.75
    assert next(s for s in result.sessions if s.kind != "learn").block.start_day > 4.9


def test_a_catch_up_the_student_moved_stays_there_and_counts():
    blocks = evenings(10)
    chosen = Block(slot=-1, day=5, start_day=5.5)
    pin = Pin(chosen, "learn", "w1", "Algebra", hold_from=0.75, hold_to=5.5)
    result = schedule(blocks, first_weekday=MONDAY, topics=[topic("w1", -3.0, learn=1)], pins=[pin])
    [learnt] = [s for s in result.sessions if s.kind == "learn"]
    assert learnt.pinned and learnt.block.start_day == 5.5
    assert all(s.block.start_day > 5.5 for s in result.sessions if s.kind != "learn")


def test_a_self_test_moved_by_the_student_becomes_the_catch_up_of_a_lecture_since_missed():
    """The time stays the one they chose; what they do then is what they need. Learned already, a
    catch-up they had placed is a self-test."""
    chosen = Block(slot=-1, day=0, start_day=0.5)
    pin = Pin(chosen, "first review", "w1", "Algebra", hold_from=0.5, hold_to=0.5)
    [first, *_rest] = schedule(
        evenings(4), first_weekday=MONDAY, topics=[topic("w1", -3.0, learn=1)], pins=[pin]
    ).sessions
    assert first.kind == "learn" and first.pinned and first.block.start_day == 0.5
    pin = Pin(chosen, "learn", "w1", "Algebra", hold_from=0.5, hold_to=0.5)
    [first, *_rest] = schedule(
        evenings(4), first_weekday=MONDAY, topics=[topic("w1", -3.0)], pins=[pin]
    ).sessions
    assert first.kind == "first review" and first.pinned


def test_a_quiz_on_a_lecture_missed_is_prepared_for_by_learning_it():
    result = schedule(
        evenings(5),
        first_weekday=MONDAY,
        topics=[topic("w0", -9.0, learn=0), topic("w1", -2.0, learn=1), *fading(4)],
        quizzes=[Quiz("Algebra, quiz of Thu", "Algebra", 2.9, 2)],
    )
    before = [s for s in result.sessions if s.course == "Algebra" and s.block.start_day < 2.9]
    assert before[0].kind == "learn" and before[0].title == "w1"
    assert before[1].kind == "first review"  # and the second is a self-test, on another day
    assert before[1].block.day > before[0].block.day


def test_a_plan_without_missed_lectures_is_what_it_was():
    topics = [topic(f"w{k}", 7 * k + 0.5) for k in range(5)]
    exams = [Exam("Algebra", 60.0, practice_blocks=3)]
    plain = schedule(evenings(60), first_weekday=MONDAY, topics=topics, exams=exams)
    again = schedule(evenings(60), first_weekday=MONDAY, topics=topics, exams=exams, since_catch_up=0)
    assert plain.sessions == again.sessions and plain.learned == {} and plain.learn_left == {}


# --------------------------------------------------------------------------- #
# The plan (`cps.service`)
# --------------------------------------------------------------------------- #


def plan_of(subscription: service.Subscription) -> service.PlanReport:
    return service.PlanReport.from_dict(subscription.plan)


def followed(subscription: service.Subscription, until: datetime) -> service.Subscription:
    """The plan followed until then, week by week, each self-test recalled as it expects."""
    now = BEGUN
    while now < until:
        now = min(now + timedelta(days=7), until)
        said = {
            service.session_id(s): "most" if "review" in s.kind else "done"
            for s in plan_of(subscription).history + plan_of(subscription).sessions
            if datetime.fromisoformat(s.end) <= now
        }
        subscription = replace(subscription, outcomes={**said, **subscription.outcomes})
        subscription = service.refresh_subscription(subscription, now=now, reread=False)
    return subscription


@pytest.fixture(scope="module")
def october():
    """A plan begun with the semester, eight weeks in: Monday 23 November, 07:00 in Paris."""
    start = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=BEGUN)
    return followed(start, datetime(2026, 11, 23, 6, 0, tzinfo=UTC))


NOVEMBER = datetime(2026, 11, 23, 6, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def december():
    """A plan begun once the lectures are over: every one of them was before it."""
    return service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=LATE)


def index_of(subscription: service.Subscription, course: str = COURSE) -> int:
    return service.topic_courses(subscription).index(course)


def last_lectures(subscription: service.Subscription, n: int, now: datetime) -> list[str]:
    view = service.missed_view(subscription, index_of(subscription), now)
    return [x["at"] for w in (*view["weeks"], *view["earlier"]) for x in reversed(w["lectures"])][:n]


def test_the_last_five_lectures_missed_are_learned_first_and_the_forecast_says_so(december):
    """The owner's own case, on the day the lectures end: five of algebra missed, an exam a month
    away. In the order taught, one block in two, each before any self-test on it."""
    five = last_lectures(december, 5, LATE)
    marked = service.set_missed(december, index_of(december), five, now=LATE)
    plan = plan_of(marked)
    learnt = [s for s in plan.sessions if s.kind == "learn"]
    assert [s.topic for s in learnt] == [
        f"{COURSE} · week of 30 Nov",  # its Thursday's tutorial alone was missed
        *[f"{COURSE} · week of 07 Dec"] * 2,
        *[f"{COURSE} · week of 14 Dec"] * 2,
    ]
    order = [s for s in plan.sessions if s.start_day <= learnt[-1].start_day]
    assert all(a.kind != "learn" or b.kind != "learn" for a, b in pairwise(order))
    for topic in {s.topic for s in learnt}:
        ours = [s for s in plan.sessions if s.topic == topic]
        last = max(s.start_day for s in ours if s.kind == "learn")
        assert all(s.start_day > last for s in ours if s.kind != "learn") and len(ours) > 1
    # What the student would know on exam day if they stopped now: less than the app said before.
    was = service.exam_path(december, COURSE, LATE)
    now = service.exam_path(marked, COURSE, LATE)
    assert now["stopped"] < was["stopped"] < now["planned"]
    # And at the end of the plan it is where the others are: nothing of the course is left out (D344).
    assert was["left"] is None and now["left"] is None and now["planned"] >= 90
    # And "I was there after all" gives back exactly the plan there was.
    back = service.set_missed(marked, index_of(marked), [], now=LATE)
    assert back.plan == december.plan and back.options["lecture_changes"] == []


def test_a_lecture_not_learned_yet_is_known_on_no_page(october):
    """Not in the week's recall, the map, the ranks, the memory of Progress nor the coach's list."""
    weeks = {w["monday"]: w for w in service.missed_view(october, index_of(october), NOVEMBER)["weeks"]}
    week = weeks["2026-11-16"]
    marked = service.set_missed(october, index_of(october), [x["at"] for x in week["lectures"]], now=NOVEMBER)
    topic = f"{COURSE} · week of 16 Nov"
    assert topic in service._recalls_now(october, NOVEMBER)
    assert topic not in service._recalls_now(marked, NOVEMBER)

    def known(sub: service.Subscription) -> int:
        return service.learning_view(Path("unused"), sub, NOVEMBER)["topics"]

    with pytest.MonkeyPatch.context() as patch:  # the cards are the store's: none here
        patch.setattr(service, "_card_reps", lambda *a: [])
        assert known(marked) == known(october) - 1
    # A forecast of the exam counts it for nothing until it is learned, and says so with the plan.
    before = {f["name"]: f for f in service.forecast(plan_of(october), NOVEMBER)}[COURSE]
    after = {f["name"]: f for f in service.forecast(plan_of(marked), NOVEMBER)}[COURSE]
    assert after["if_stopped"] < before["if_stopped"]
    spec = next(s for s in plan_of(marked).specs if s["name"] == topic)
    learnt = next(s for s in plan_of(marked).sessions if s.kind == "learn")
    assert spec["available_day"] == pytest.approx(
        [s for s in plan_of(marked).sessions if s.kind == "learn"][-1].start_day + 90 / 1440
    )
    assert learnt.recall == 0.0 and learnt.subject == COURSE and "Mon 16 Nov, Thu 19 Nov" in learnt.detail


def first_test(subscription: service.Subscription, course: str = COURSE) -> service.SessionView:
    return next(
        s for s in plan_of(subscription).sessions if "review" in s.kind and s.subject == course and s.topic
    )


def test_said_during_a_self_test_that_session_is_the_one_that_learns_it(october):
    """Its address stays: the page the student has open is the session they now do."""
    test = first_test(october)
    during = datetime.fromisoformat(test.start) + timedelta(minutes=5)
    sid = service.session_id(test)
    marked = service.miss_session(october, sid, now=during)
    turned = service.find_session(marked, sid)
    assert turned.kind == "learn" and turned.start == test.start and turned.topic == test.topic
    assert service.next_catch_up(marked, test.topic, during) == sid
    # A week of a lecture and a tutorial is three hours: a second session finishes it.
    assert next(s.kind for s in plan_of(marked).sessions if s.topic == test.topic) == "learn"
    back = service.was_there(marked, sid, now=during)
    assert service.find_session(back, sid).kind == "first review"
    assert not any(s.kind == "learn" for s in plan_of(back).sessions)
    assert 0.5 < service.find_session(back, sid).recall < 1


def test_said_after_its_time_that_self_test_did_not_happen(october):
    test = first_test(october)
    evening = datetime.fromisoformat(test.end) + timedelta(hours=1)
    marked = service.miss_session(october, service.session_id(test), now=evening)
    assert marked.outcomes[service.session_id(test)] == "skipped"
    following = service.next_catch_up(marked, test.topic, evening)
    assert datetime.fromisoformat(service.find_session(marked, following).start) > evening


def test_said_of_one_to_come_it_is_learned_as_soon_as_the_plan_can(october):
    later = [s for s in plan_of(october).sessions if "review" in s.kind and s.subject == COURSE][-1]
    marked = service.miss_session(october, service.session_id(later), now=NOVEMBER)
    first = next(s for s in plan_of(marked).sessions if s.kind == "learn")
    assert first.topic == later.topic and first.start < later.start
    # The very next session long enough to learn it in: a gap between classes is for a self-test.
    assert next(s for s in plan_of(marked).sessions if service.session_minutes(s) >= 90) == first


def test_what_the_student_answers_decides_when_it_is_known(october):
    """ "Learned" on the first of two sessions ends it; "More to do" asks for one more; and a session
    nobody answered for a day taught nothing."""
    marked = service.miss_session(october, service.session_id(first_test(october)), now=NOVEMBER)
    learnt = next(s for s in plan_of(marked).sessions if s.kind == "learn")
    topic, sid = learnt.topic, service.session_id(learnt)
    over = datetime.fromisoformat(learnt.end) + timedelta(minutes=5)

    def left(sub: service.Subscription) -> list[service.SessionView]:
        return [s for s in plan_of(sub).sessions if s.kind == "learn" and s.topic == topic]

    def spec(sub: service.Subscription) -> dict:
        return next(s for s in plan_of(sub).specs if s["name"] == topic)

    unsaid = service.refresh_subscription(marked, now=over, reread=False)
    assert len(left(unsaid)) == 1 and not spec(unsaid)["learned"]  # one of the two behind
    done = service.report_session(marked, sid, "done", now=over)
    assert left(done) == [] and spec(done)["learned"]
    assert spec(done)["available_day"] == pytest.approx(learnt.start_day + 90 / 1440)
    tests = [s for s in plan_of(done).sessions if s.topic == topic]
    assert tests and tests[0].kind == "first review"
    more = service.report_session(marked, sid, "struggled", now=over)
    assert len(left(more)) == 1 and service.find_session(more, sid).outcome == "lapsed"
    second = left(more)[0]
    again = service.report_session(
        more, service.session_id(second), "struggled", now=datetime.fromisoformat(second.end)
    )
    assert len(left(again)) == 1 and spec(again)["learn_of"] == 3  # said twice: a third session
    forgotten = service.refresh_subscription(marked, now=over + timedelta(days=2), reread=False)
    assert service.find_session(forgotten, sid).outcome == "unknown" and len(left(forgotten)) == 2
    with pytest.raises(service.InvalidInput, match="only a self-test asks"):
        service.report_session(marked, sid, "most", now=over)


def test_self_tests_answered_before_it_was_learned_were_on_nothing(october):
    """Answered "Nothing" in October, missed all along: the memory starts when it is learned."""
    plan = plan_of(october)
    tested = next(s for s in plan.history if "review" in s.kind and s.subject == COURSE)
    lectures = next(s for s in plan.specs if s["name"] == tested.topic)["lectures"]
    marked = service.set_missed(october, index_of(october), lectures, now=NOVEMBER)
    [session, *_rest] = [s for s in plan_of(marked).sessions if s.kind == "learn"]
    learned = service.report_session(
        marked, service.session_id(session), "done", now=datetime.fromisoformat(session.end)
    )
    states = service._replay(plan_of(learned).specs, plan_of(learned).history, service.FSRS_6)
    start = next(s for s in plan_of(learned).specs if s["name"] == tested.topic)
    assert states[tested.topic][0].stability == start["stability"]
    assert states[tested.topic][1] == start["available_day"] > tested.start_day
    assert service.session_id(tested) not in service.session_gains(plan_of(learned))
    # The session itself stays in the student's history: they were there, and answered.
    assert tested.title in {s.title for s in plan_of(learned).history if "review" in s.kind}


def test_a_second_lecture_of_the_same_week_said_later_is_learned_too(october):
    week = next(s for s in plan_of(october).specs if s["name"] == f"{COURSE} · week of 16 Nov")
    [monday, thursday] = week["lectures"]
    index = index_of(october)
    first = service.set_missed(october, index, [monday], now=NOVEMBER)
    [session] = [s for s in plan_of(first).sessions if s.kind == "learn"]  # an hour and a half: one
    after = datetime.fromisoformat(session.end) + timedelta(minutes=1)
    learned = service.report_session(first, service.session_id(session), "done", now=after)
    both = service.set_missed(learned, index, [monday, thursday], now=after)
    [again] = [s for s in plan_of(both).sessions if s.kind == "learn"]
    assert "Thu 19 Nov" in again.detail and "Mon 16 Nov" not in again.detail


def test_what_does_not_fit_before_the_exam_is_said_with_those_to_start_from(december):
    """Every lecture of the semester, a week before the exam."""
    now = datetime(2027, 1, 19, 8, 0, tzinfo=UTC)  # the exam is on Tuesday 26 January
    index = index_of(december)
    everything = last_lectures(december, 99, now)
    marked = service.set_missed(december, index, everything, now=now)
    view = service.missed_view(marked, index, now)
    assert view["count"] == view["todo"] == len(everything) == 22
    assert 0 < view["fit"] < 22 and [x["fits"] for x in view["learning"]] == sorted(
        (x["fits"] for x in view["learning"]), reverse=True
    )  # the first ones taught
    plan = plan_of(marked)
    said = next(w for w in plan.warnings if "you missed" in w)
    assert f"{22 - view['fit']} lectures you missed do not fit before the exam" in said
    assert "Start from Mon 28 Sep, in the order they were taught." in said
    out = {s["name"] for s in plan.specs if s.get("missed") and s["available_day"] >= s["exam_day"]}
    assert out and not any(s.topic in out and "review" in s.kind for s in plan.sessions)
    assert not any(s["name"].startswith(f"{COURSE} · taught before") for s in plan.specs)
    # No exam's practice is given up for it: one block each at least, done already or to come.
    rehearsed = {s.subject for s in plan.history + plan.sessions if s.kind == "practice"}
    assert rehearsed == {s.name for s in plan.subjects}


def test_a_class_to_come_the_student_will_not_attend_is_learned_not_only_put_in_a_list(october):
    """D60 made a task of it, and the plan went on as if they had been in class."""
    monday = "2026-11-23T14:00+01:00"
    ahead = service.change_lecture(
        october, monday, "Algebra 3, Grp: CM ., Salle: Salle 2", "self", now=NOVEMBER
    )
    [change] = ahead.options["lecture_changes"]
    assert change["action"] == "self" and "task" not in change and not ahead.options["tasks"]
    learnt = next(s for s in plan_of(ahead).sessions if s.kind == "learn")
    assert learnt.start_day >= 56 + 14 / 24 and learnt.topic == f"{COURSE} · week of 23 Nov"
    tests = [s for s in plan_of(ahead).sessions if s.topic == learnt.topic and "review" in s.kind]
    assert all(s.start_day > learnt.start_day for s in tests)
    back = service.change_lecture(ahead, monday, change["summary"], "restore", now=NOVEMBER)
    assert back.plan == october.plan


def test_a_class_of_the_past_is_marked_from_the_calendar_too(october):
    monday = "2026-11-16T14:00+01:00"
    [summary] = {
        e.summary for e in plan_of(october).events if e.start == monday and e.summary.startswith(COURSE)
    }
    marked = service.change_lecture(october, monday, summary, "self", now=NOVEMBER)
    assert [s.topic for s in plan_of(marked).sessions if s.kind == "learn"] == [f"{COURSE} · week of 16 Nov"]
    with pytest.raises(service.InvalidInput, match="already begun"):
        service.change_lecture(october, monday, summary, "skip", now=NOVEMBER)
    with pytest.raises(service.InvalidInput, match="already skipped"):
        service.change_lecture(marked, monday, summary, "self", now=NOVEMBER)


def test_a_class_skipped_every_week_can_be_caught_up_on_afterwards(october):
    """It stays skipped the other weeks, and "I was there" gives that week back to the rule."""
    ahead = "2026-10-05T14:00+02:00"
    start = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=BEGUN)
    [summary] = {
        e.summary for e in plan_of(start).events if e.start == ahead and e.summary.startswith(COURSE)
    }
    weekly = service.change_lecture(start, ahead, summary, "skip", every_week=True, now=BEGUN)
    later = datetime(2026, 10, 14, 6, 0, tzinfo=UTC)
    weekly = service.refresh_subscription(weekly, now=later, reread=False)
    marked = service.set_missed(weekly, index_of(weekly), [ahead], now=later)
    assert [c["action"] for c in marked.options["lecture_changes"]] == ["skip", "self"]
    assert {s.topic for s in plan_of(marked).sessions if s.kind == "learn"} == {f"{COURSE} · week of 05 Oct"}
    back = service.set_missed(marked, index_of(marked), [], now=later)
    assert back.options["lecture_changes"] == weekly.options["lecture_changes"]


def test_marking_a_lecture_keeps_the_names_of_the_weeks_and_what_was_reported(october):
    """A topic's name is what its sessions are kept by: a week keeps it whichever lectures of it are
    marked, and so its history."""
    names = {s["name"] for s in plan_of(october).specs}
    index = index_of(october)
    for n in (1, 2, 5, 99):
        marked = service.set_missed(october, index, last_lectures(october, n, NOVEMBER), now=NOVEMBER)
        assert {s["name"] for s in plan_of(marked).specs} == names
        assert len(plan_of(marked).history) == len(plan_of(october).history)


def test_what_was_taught_before_the_plan_counts_for_its_weeks(december):
    """Ten weeks followed, two to a topic, and a missed one count as eleven in the course's recall, not as
    the six topics they are (AUDIT 280)."""
    one = last_lectures(december, 1, LATE)
    marked = service.set_missed(december, index_of(december), one, now=LATE)
    *followed, week = (s for s in plan_of(marked).specs if s["subject"] == COURSE)
    assert [s["weeks"] for s in followed] == [2] * 5 and week["missed"] and week.get("weeks", 1) == 1
    was, now = (service.exam_path(x, COURSE, LATE)["stopped"] for x in (december, marked))
    assert was - 10 <= now < was


def test_a_catch_up_can_be_moved_but_not_a_self_test_before_it(october):
    marked = service.miss_session(october, service.session_id(first_test(october)), now=NOVEMBER)
    plan = plan_of(marked)
    last = [s for s in plan.sessions if s.kind == "learn"][-1]
    test = next(s for s in plan.sessions if s.topic == last.topic and "review" in s.kind)
    early = datetime.fromisoformat(plan.sessions[0].end).replace(hour=20, minute=0)
    with pytest.raises(service.InvalidInput, match="not have caught up"):
        service.move_session(marked, service.session_id(test), early, now=NOVEMBER)
    sunday = "2026-11-29T10:00"
    moved = service.move_session(marked, service.session_id(last), sunday, now=NOVEMBER)
    [there] = [s for s in plan_of(moved).sessions if s.start.startswith(sunday)]
    assert there.kind == "learn" and there.pinned
    assert all(
        s.start > there.start
        for s in plan_of(moved).sessions
        if s.topic == there.topic and "review" in s.kind
    )


def test_once_its_exam_is_over_a_course_is_not_asked_about(october):
    """Algebra's exam is on 26 January: the day after, its classes are the past's; those of a course
    with its exam to come can still be caught up on."""
    now = datetime(2027, 1, 27, 8, 0, tzinfo=UTC)
    later = service.refresh_subscription(october, now=now, reread=False)
    ahead = service._exams_ahead(plan_of(later), now)
    assert ahead and COURSE.casefold() not in ahead
    assert service.missed_view(later, index_of(later), now) is None
    for index, course in enumerate(service.topic_courses(later)):
        assert (service.missed_view(later, index, now) is not None) == (course.casefold() in ahead), course
    listed = service.agenda(later, -8, now)["days"]  # the first week of December
    asked = {e["label"].split(" · ")[0] for d in listed for e in d["entries"] if e.get("catchable")}
    assert asked and asked <= {s.name for s in plan_of(later).subjects if s.name.casefold() in ahead}


def test_only_a_week_of_lectures_can_be_missed_from_its_session(december):
    """A self-test on two weeks from before the plan (D344) says nothing of which of them was missed: that
    is asked on the course's page; and a course the plan has no exam of keeps its catch-up as a task."""
    two = next(s for s in plan_of(december).sessions if "review" in s.kind and s.subject == COURSE)
    assert service.session_card(december, service.session_id(two), LATE)["missable"]["some"]
    with pytest.raises(service.InvalidInput, match="on the course's page"):
        service.miss_session(december, service.session_id(two), now=LATE)
    practice = next(s for s in plan_of(december).sessions if s.kind == "practice")
    with pytest.raises(service.InvalidInput, match="on the course's page"):
        service.miss_session(december, service.session_id(practice), now=LATE)
    with pytest.raises(service.InvalidInput, match="not in your timetable"):
        service.set_missed(december, index_of(december), ["nonsense"], now=LATE)


def test_a_lecture_in_two_halves_is_one_to_tap():
    """A long lecture is often two classes of the timetable with a break between them: one tap, and one
    lecture in every count. Half of it said missed in the calendar, each half is itself, with its hour."""
    text = SEMESTER.decode()
    for lecture in text.split("BEGIN:VEVENT"):
        if f"SUMMARY:{COURSE}, Grp: CM" in lecture:  # Mondays at 14:00; again a quarter of an hour after
            second = lecture.replace("T140000", "T154500").replace("T153000", "T171500")
            text = text.replace(lecture, f"{lecture}BEGIN:VEVENT{second.replace('UID:', 'UID:second-')}")
    begun = service.start_subscription(tz="Europe/Paris", ics=text.encode(), now=BEGUN)
    now = datetime(2026, 10, 14, 6, 0, tzinfo=UTC)
    here = service.refresh_subscription(begun, now=now, reread=False)
    index = index_of(here)
    view = service.missed_view(here, index, now)
    [halves, tutorial] = view["weeks"][1]["lectures"]
    assert halves["day"] == "Mon 5 Oct" and len(halves["at"].split()) == 2 and not halves["timed"]
    assert tutorial["day"] == "Thu 8 Oct" and tutorial["kind"] == "tutorial"
    marked = service.set_missed(here, index, halves["at"].split(), now=now)
    after = service.missed_view(marked, index, now)
    assert after["todo"] == after["fit"] == after["count"] == 1
    assert [x["lectures"] for x in after["learning"]] == ["Mon 5 Oct"]
    # Three hours of class, so two sessions of an hour and a half.
    assert sum(s.kind == "learn" for s in plan_of(marked).sessions) == 2
    half = service.set_missed(here, index, halves["at"].split()[1:], now=now)
    told = service.missed_view(half, index, now)["weeks"][1]["lectures"]
    assert [(x["time"], x["timed"], x["missed"]) for x in told] == [
        ("14:00", True, False),
        ("15:45", True, True),
        ("16:00", False, False),
    ]
    assert service.missed_view(half, index, now)["todo"] == 1


# --------------------------------------------------------------------------- #
# The pages
# --------------------------------------------------------------------------- #

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from cps import cards  # noqa: E402
from cps.web import Config, create_app  # noqa: E402


@contextmanager
def open_app(store: Path, now: datetime) -> Iterator[TestClient]:
    """The web app with its clock held at `now`."""
    config = Config(store=store, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config), follow_redirects=False) as web:
        yield web


def read(web: TestClient, path: str) -> str:
    answer = web.get(path)
    assert answer.status_code == 200, (path, answer.status_code)
    return unescape(answer.text)


def main_of(html: str) -> str:
    return html.split("<main", 1)[1].split("</main>", 1)[0]


def test_the_page_of_a_self_test_becomes_the_one_that_teaches_the_lecture(tmp_path, october):
    """The owner: "a student could not be able to follow the what to do from the sessions page and
    recall the lecture notes". One tap, and the page has the week's own questions, files and parts."""
    test = first_test(october)
    week = service._topic_monday(test.topic.removeprefix(f"{COURSE} · "), NOVEMBER.date())
    index = index_of(october)
    ours = october
    for title, monday in (("Slides of that week", week), ("Slides of this week", "2026-11-23")):
        link = {"title": title, "url": f"https://moodle.example.org/{monday}", "week": monday}
        ours = service.add_course_link(ours, index, link)
    service.save_subscription(tmp_path, ours)
    pairs = [(f"Question {k}", f"Answer {k}") for k in range(5)]
    cards.add(service._store(tmp_path), ours.token, COURSE, pairs, NOVEMBER, week=week)
    sid = service.session_id(test)
    at = f"/s/{ours.token}/{sid}"
    with open_app(tmp_path, datetime.fromisoformat(test.start) + timedelta(minutes=5)) as web:
        before = main_of(read(web, at))
        assert "I missed these lectures" in before and f'action="{at}/missed"' in before
        assert "Learned" not in before and before.count('<details class="sess-try"') == 0
        said = web.post(f"{at}/missed")
        assert said.status_code == 303 and said.headers["location"] == at  # the page they have open
        page = main_of(read(web, at))
        assert "Catch-up" in page and "Self-test" not in page
        # A gap of 45 minutes between two classes, then the two sessions as long as the classes were.
        assert "Part 1 of 3" in page
        # What to do before how it went, while the session runs; the questions first, then the notes.
        assert page.index("What to do") < page.index("How did it go?") < page.index("Why now")
        assert page.index("Try three questions") < page.index("Question 0") < page.index("Read one section")
        assert page.index("Read one section") < page.index("Slides of that week") < page.index("Redo one")
        assert page.count('<details class="sess-try"') == 3 and "Slides of this week" not in page
        assert "you learn it first, then the plan tests you on it" in page
        assert re.findall(r'name="outcome" value="(\w+)"', page) == ["struggled", "done", "skipped"]
        assert "style=" not in page and "How much could you recall" not in page
        back = web.post(f"{at}/missed", data={"there": "1"})
        assert back.status_code == 303 and back.headers["location"] == at
        assert "I missed these lectures" in main_of(read(web, at))


def test_what_learning_a_lecture_did_is_said_on_its_page(tmp_path, october):
    marked = service.miss_session(october, service.session_id(first_test(october)), now=NOVEMBER)
    service.save_subscription(tmp_path, marked)
    learnt = next(s for s in plan_of(marked).sessions if s.kind == "learn")
    at = f"/s/{marked.token}/{service.session_id(learnt)}"
    with open_app(tmp_path, datetime.fromisoformat(learnt.end) + timedelta(minutes=5)) as web:
        assert web.post(at, data={"outcome": "struggled", "next": at}).status_code == 303
        more = main_of(read(web, at))
        assert "More to do" in more and "One more session is planned for it." in more
        assert web.post(at, data={"outcome": "done", "next": at}).status_code == 303
        done = main_of(read(web, at))
        assert "Learned" in done and "Its first self-test: " in done
        assert "I was there after all" not in done  # it is learned: nothing to undo here


def test_todays_card_says_it_without_leaving_the_page(tmp_path, october):
    service.save_subscription(tmp_path, october)
    test = first_test(october)
    home = f"/p/{october.token}"
    with open_app(tmp_path, datetime.fromisoformat(test.start) + timedelta(minutes=5)) as web:
        [form] = re.findall(r'<form[^>]*class="sess-missed"[^>]*>.*?</form>', read(web, home), re.S)
        assert f'name="next" value="{home}"' in form and "data-async" in form
        action = re.search(r'action="([^"]+)"', form)[1]
        said = web.post(action, data={"next": home})
        assert said.status_code == 303 and said.headers["location"] == f"{home}?saved=missed"
        page = read(web, said.headers["location"])
        assert "You learn it first, then the plan tests you on it." in page and "Catch-up" in page
        assert 'class="sess-missed"' not in page


def test_a_course_s_list_takes_several_lectures_and_keeps_them(tmp_path, october):
    service.save_subscription(tmp_path, october)
    at = f"/p/{october.token}/courses/{index_of(october)}"
    with open_app(tmp_path, NOVEMBER) as web:
        came = main_of(read(web, f"{at}?missed=1"))
        listed = came.split('id="missed"')[1].split('id="missed-plan"')[0]
        assert '<details class="missed-fold" open>' in listed and "Earlier weeks" in listed
        assert " checked" not in listed
        two = re.findall(r'name="at" value="([^"]+)"', listed)[:2]
        assert web.post(f"{at}/missed", data={"at": two}).status_code == 303
        page = main_of(read(web, at))
        assert '<details class="missed-fold">' in page  # the list folds away again
        assert page.count(" checked") == 2 and "2 lectures to catch up on" in page
        plan = page.split('id="missed-plan"')[1].split("</ol>")[0]
        assert re.search(r'href="/s/[^"]+/\w+"', plan) and "does not fit" not in plan
        assert web.post(f"{at}/missed").status_code == 303  # none ticked: all attended
        assert "to catch up on" not in main_of(read(web, at))
        assert web.post(f"{at}/missed", data={"at": "nonsense"}).status_code == 400


def test_a_student_who_came_to_say_it_has_no_tour_over_the_list(tmp_path, october):
    """Spark's tour of a course's page, on its first visit, stood over the lectures to tap; it waits for
    the next visit."""
    service.save_subscription(tmp_path, october)
    at = f"/p/{october.token}/courses/0"
    with open_app(tmp_path, NOVEMBER) as web:
        assert 'id="tour"' not in read(web, f"{at}?missed=1")
        assert 'id="tour"' in read(web, at)


def test_the_calendar_says_it_of_a_self_test_and_of_a_class_of_the_past(tmp_path, october):
    service.save_subscription(tmp_path, october)
    test = first_test(october)
    api, range_ = f"/p/{october.token}", "start=2026-11-16&days=14"
    with open_app(tmp_path, NOVEMBER) as web:
        items = web.get(f"{api}/calendar.json?{range_}").json()["items"]
        [box] = [x for x in items if x.get("id") == service.session_id(test)]
        assert box["missable"]["n"] == 2
        past = [x for x in items if x["kind"] == "calendar" and x.get("catchable")]
        assert past and all(x["past"] for x in past)
        said = web.post(f"{api}/sessions/{box['id']}/missed?{range_}", json={"there": False})
        learnt = [x for x in said.json()["items"] if x.get("session_kind") == "learn"]
        assert said.status_code == 200 and learnt and learnt[0]["label"] == f"Catch up: {COURSE}"
        attended = web.post(f"{api}/sessions/{learnt[0]['id']}/missed?{range_}", json={"there": True})
        assert attended.status_code == 200
        assert not [x for x in attended.json()["items"] if x.get("session_kind") == "learn"]
        # A class of last week, from its own sheet: when it is learned, and its session.
        one = next(x for x in past if x["course"] == COURSE)
        ask = {"at": one["at"], "ref": one["ref"], "action": "self"}
        now = web.post(f"{api}/lecture.json?{range_}", json=ask).json()["items"]
        [there] = [x for x in now if x.get("at") == one["at"] and x["kind"] == "skipped"]
        assert there["missed"]["says"] and there["missed"]["sid"] in {x.get("id") for x in now}


def test_the_week_s_list_says_it_without_scripts(tmp_path, october):
    service.save_subscription(tmp_path, october)
    with open_app(tmp_path, NOVEMBER) as web:
        page = main_of(read(web, f"/p/{october.token}/agenda?w=-1"))
        forms = re.findall(r'<form[^>]*class="lecture-form">.*?</form>', page, re.S)
        ask = next(f for f in forms if "I missed this lecture" in f)
        sent = dict(re.findall(r'name="(at|ref|w)" value="([^"]*)"', ask))
        said = web.post(f"/p/{october.token}/lecture", data={**sent, "action": "self"})
        assert said.status_code == 303 and said.headers["location"].endswith("/agenda?w=-1")
        after = main_of(read(web, said.headers["location"]))
        assert "Missed" in after and "I was there after all" in after


def test_focus_on_a_lecture_to_learn_has_its_own_steps_and_its_own_week_s_files(tmp_path, october):
    """AUDIT 281: focus on a session about an earlier week showed this week's files."""
    test = first_test(october)
    week = service._topic_monday(test.topic.removeprefix(f"{COURSE} · "), NOVEMBER.date())
    marked = october
    for title, monday in (("Slides of that week", week), ("Slides of this week", "2026-11-23")):
        link = {"title": title, "url": f"https://moodle.example.org/{monday}", "week": monday}
        marked = service.add_course_link(marked, index_of(marked), link)
    marked = service.miss_session(marked, service.session_id(test), now=NOVEMBER)
    learnt = next(s for s in plan_of(marked).sessions if s.kind == "learn")
    during = datetime.fromisoformat(learnt.start) + timedelta(minutes=5)
    running = service.start_focus(marked, COURSE, sid=service.session_id(learnt), now=during)
    view = service.focus_view(running, during)
    assert [s["text"] for s in view["steps"]] == [
        "Three questions, before you read",
        "Read one section at a time, say each one back",
        "Redo one worked example, notes closed",
    ]
    assert [x["title"] for x in view["materials"]] == ["Slides of that week"]


def test_only_a_self_test_on_lectures_asks_whether_the_student_was_there(tmp_path, october):
    """Not a session of exercises, nor exam practice, nor work on a deadline."""
    sheet = service.TaskSpec("Sheet 7", "2026-11-27", 2, COURSE)
    ours = service.add_task(october, sheet, now=NOVEMBER)
    service.save_subscription(tmp_path, ours)
    others = {s.kind: s for s in plan_of(ours).sessions if "review" not in s.kind}
    assert {"task", "practice"} <= set(others)
    for session in others.values():
        with open_app(tmp_path, datetime.fromisoformat(session.start) + timedelta(minutes=5)) as web:
            page = main_of(read(web, f"/s/{ours.token}/{service.session_id(session)}"))
        assert "I missed" not in page, session.kind
