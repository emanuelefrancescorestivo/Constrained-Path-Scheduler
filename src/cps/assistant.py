"""
The assistant: a student's week, scheduled in milliseconds.

Why a rule and not the search
-----------------------------
`rolling.py` plans with AO* over a value function, exactly within each window. On a
semester (`benchmarks/rule_vs_planner.py`) a one-line rule, *study the taught topic
you remember least*, reaches as many topics at their target with a few more
sessions and higher predicted recall at the exams, in a hundredth of a second
instead of half a minute (AUDIT.md item 36). The objective is flat where plans
differ (METHOD.md §5), so the search buys little. What a busy student needs is
elsewhere: deadlines, a workload they choose, days off, and an answer the moment
something changes. So the product schedules with rules whose reasons can be said in
one sentence, and the search stays as the reference that justifies them.

The rules, in the order a block is offered to them
--------------------------------------------------
A block on a rest day, or beyond the week's budget, is left free. Otherwise:

1. **A deadline that is getting close.** Tasks are checked in order of their due
   date: if the blocks left before some deadline barely cover the work due by then
   (all earlier tasks included), the earliest-due task gets the block. This is the
   classical earliest-deadline-first test, and it is what makes "every deadline
   met" hold whenever the calendar allows it.
2. **A test that is close.** First, the day of an exam (D246): a block on an exam's
   day, ending before the exam, goes to that exam: its practice while any is left,
   else a last self-test on its most faded topic, whatever its recall. Without it,
   the morning of a test went to practice for another exam six days away (the owner,
   2026-12-11). It costs other exams a little, as D147's last pass did: on the
   benchmark semester the lowest recall at an exam is lower at 12 and 15 hours a week
   (DECISIONS.md D246 has the numbers). Then a quiz in class in the next `quiz_days`
   (D253): a self-test of its course, the week taught lately it remembers least,
   whatever its recall, `quiz_blocks` of them spaced over those days, one a day at
   most, the nearest quiz first. Any self-test of the course in those days counts
   among them. Before D253 a quiz brought an hour's task due when it began, which
   the deadline rule placed at the last moment, and the days before it went to the
   self-tests of other courses (the owner, 2026-12-12: "next week I have two
   programming quizzes … yet today's plan tells me to study statistics").
3. **A lecture the student missed** (D343). It is learned before it is tested: a topic
   whose lectures they were not at is no topic yet, for any rule, until the blocks it
   takes to learn it are done (`Topic.learn`); from then on it is as a lecture just
   taught. Catching up takes every other block (`catch_up_every`), so that a week is not
   all one course, and every block once half of those left before the exam, its practice
   set aside, would not be enough; and any block nothing else needs. The exam with the
   most left to learn per day before it goes first, and its lectures in the order taught,
   since each builds on those before. Its practice waits for them while it still fits
   after them; when not everything fits, one block of it is kept for every exam, and what
   is left out of the lectures is said (`Schedule.learn_left`). `benchmarks/missed_lectures.py` compares
   the shares: a lecture never seen is worth more on exam day than another review.
4. **Exam practice.** In the last `practice_days` before an exam, past papers or
   exam-style problems, a number of blocks set per exam (`service` sizes it by the
   weeks the course was taught, D46). When several exams are in their last days,
   the one with the most practice left per day before it goes first: exams in the
   same week take turns, and the nearest wins once it falls behind. For a student who
   started after the lectures it waits for the weeks they have not gone over yet, as
   long as it still fits before every exam (D344): a past paper on a course not looked
   at since September came first, and most of that course never.
5. **Self-testing on what is being forgotten.** Among the topics taught so far whose
   exam is still ahead, the one with the lowest predicted recall (FSRS-4.5), if it
   has fallen to `review_below`. A topic just taught is reviewed first when it
   fades, a few days later, which is also what the evidence on spacing says. A
   topic of a course with quizzes in class is held higher while it is recent
   (`ready_below` until `ready_until`, D194): a quiz can come at any class. Of topics just
   as faded, as all that was taught before a plan began is, the first is one of the course
   least far on, in weeks (D344), so that the courses take turns: the one of the nearest exam took
   every block. Rejected: the course with the most left per day before its exam, as with
   practice, which left the last exams' courses with a session or none. When not all of
   what was taught before the plan can be gone over in time, a block nothing else needs
   takes one of its weeks before it has faded.
6. **Working ahead** on the task due soonest.
7. Otherwise the block stays free. A plan that fills every free hour is a plan
   nobody follows; this one uses time only when something needs it.

A session the student moved (a `Pin`) comes before all of these: it happens where
they put it, whatever the rules would say, on a rest day or over the budget
included, and it counts in the week's budget. What it studies is not planned again
between where it was and where it went, or the rules would put it straight back:
moving "Algebra" from 17:00 to 20:00 would otherwise leave Algebra the most faded
topic at 17:00. A pinned block of a task, or of exam practice, before its deadline
counts towards the work due.

Once the student has put something where they want it, the sessions of the coming days
that the plan had stay where they were too (`Pin.stays`, D412): until `stay_until` the
rules place only the work that has no place left, and the self-tests of the topics
something happened to (`stirred`).

Sessions say what to do, not only when: practice testing (recall first, then check)
and distributed practice are the two techniques rated high utility in the review
of ten study techniques by Dunlosky et al. (2013) [ref:dunlosky2013]; rereading and
highlighting were rated low, so no session asks for them. A lecture never seen has to
be read once: its session starts with questions tried before reading, which helped even
when the answers were wrong [ref:richland2009], and reads one section at a time, each
said back with the notes closed [ref:mcdaniel2009].

Every review is assumed to succeed, as in the rest of the project, until the
student reports otherwise; reported sessions are replayed with their outcomes.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from .i18n import _, _n
from .memory import FSRS_4_5, Grade, MemoryState, Model
from .plan import Block

# Topics within this much predicted recall of the most faded count as fading
# together, and an exam's weight chooses among them (D49). 0.03 was tried first: a
# weighted course's recall at its exam went down at 18 hours a week as often as up
# (benchmarks/rule_vs_planner.py); from 0.06 it goes up at every budget measured.
WEIGHT_TIE = 0.06


@dataclass(frozen=True, slots=True)
class Task:
    """Work with a deadline: homework, a report, a project, a reading. Times are
    days from midnight at the start of the plan, like `Block.start_day`."""

    name: str
    due_day: float
    blocks: int  # still to do, in study blocks
    course: str = ""
    available_day: float = 0.0
    part: float = 0.0  # work done beyond its whole blocks, in blocks (D303)


@dataclass(frozen=True, slots=True)
class Topic:
    """Material to keep in memory until its exam: a week of lectures, or what was
    taught before the plan started."""

    name: str
    course: str
    memory: MemoryState
    last_review_day: float
    available_day: float
    exam_day: float
    note: str = ""  # "the lectures of the week of 05 Oct"
    weight: float = 1.0  # its exam's weight (D49): only breaks near ties
    # Its last self-test went poorly (D50): the next one takes a full block, not a
    # quick one.
    full_next: bool = False
    # D194: its course has quizzes in class, announced or not: until this day it is
    # self-tested once its recall falls to `Preferences.ready_below`, not `review_below`.
    ready_until: float = 0.0
    # D343: lectures of it the student missed (`missed`, "Mon 7 Dec, Wed 9 Dec"): `learn` blocks of
    # study, from `learn_day` on, before there is anything to recall; `learn_of`, with those begun.
    learn: int = 0
    learn_day: float = 0.0
    learn_of: int = 0
    missed: str = ""
    # When it was taught, before the plan's start (D344): tested from its first day on, it is not all
    # recent, and a quiz in class asks about what is.
    taught_day: float | None = None
    # Two weeks of lectures (D344): as long as two of the shortest self-tests, never a quick one.
    whole: bool = False

    @property
    def taught(self) -> float:
        return self.available_day if self.taught_day is None else self.taught_day


@dataclass(frozen=True, slots=True)
class Exam:
    course: str
    day: float
    practice_blocks: int = 3
    part: float = 0.0  # practice done beyond its whole blocks, in blocks (D303)
    rehearsed: bool = False  # a block of its practice is done already (D343)


@dataclass(frozen=True, slots=True)
class Quiz:
    """A quiz in class (D61), prepared for in the days before it (D253): `blocks`
    self-tests of `course` still to place, the last counted on `last_day` (one a day
    at most). `key` names a session with no topic to self-test ("Algebra 3, quiz of
    Thu 5 Nov"), as a partial exam's key does."""

    key: str
    course: str
    day: float
    blocks: int
    last_day: int | None = None


@dataclass(frozen=True, slots=True)
class Preferences:
    weekly_blocks: int | None = None  # at most this many study blocks a week
    rest_weekdays: tuple[int, ...] = ()  # 0 = Monday
    practice_days: float = 14.0
    review_below: float = 0.9  # self-test a topic once its recall falls to this
    # D194: a topic kept ready for quizzes in class (`Topic.ready_until`) is self-tested
    # once its recall falls to this instead.
    ready_below: float = 0.95
    # The week's budget in minutes (D48), when quick self-tests share it with
    # blocks of `block_minutes`; without it, `weekly_blocks` blocks.
    weekly_minutes: int | None = None
    block_minutes: int = 90
    # D253: a quiz in class takes `quiz_blocks` self-tests of its course in the
    # `quiz_days` before it, spaced: with n left, the next once the quiz is
    # n * quiz_days / quiz_blocks days away or less; its preparation chooses among
    # the weeks taught in the `quiz_recent` days before it.
    quiz_blocks: int = 2
    quiz_days: float = 4.0
    quiz_recent: float = 14.0
    # D343: catching up on lectures missed takes one block in so many, while there is time for it.
    catch_up_every: int = 2
    # The memory model the rules predict recall with (D52): the product passes
    # FSRS-6; FSRS-4.5 is the research planner's, kept for comparisons with it.
    model: Model = FSRS_4_5

    @property
    def cap(self) -> int | None:
        """The week's budget in minutes."""
        if self.weekly_minutes is not None:
            return self.weekly_minutes
        return None if self.weekly_blocks is None else self.weekly_blocks * self.block_minutes


@dataclass(frozen=True, slots=True)
class Quick:
    """Room for a quick self-test (D48): a gap between classes too short for a
    block ("gap"), or a trip to campus the student can study on ("way"). Only the
    self-testing rule uses it: no deadline work or exam practice fits in it."""

    block: Block
    minutes: int
    where: str = "gap"


# D412: a self-test that stays where it was is moved on if another of its topic, which the student put just
# before it, leaves more than this to recall: nothing would have faded yet.
STILL_FRESH = 0.96


@dataclass(frozen=True, slots=True)
class Pin:
    """A session the student moved to `block`: what it studies (`kind` and `title`,
    as in `Session`) happens there, and is not planned by the rules between
    `hold_from` and `hold_to` (the old and the new time, in days)."""

    block: Block
    kind: str
    title: str
    course: str = ""
    hold_from: float = 0.0
    hold_to: float = 0.0
    # Its length in study blocks (D303): 1 as planned, 1.5 once made half as long again.
    blocks: float = 1.0
    # D412: not the student's, but the plan's own from before, kept where it was.
    stays: bool = False


@dataclass(frozen=True, slots=True)
class Session:
    block: Block
    kind: str  # "task", "practice", "learn", "first review", "review"
    course: str
    title: str  # the task or topic name, or "Exam practice: <course>"
    what: str  # what to do in the block
    why: str  # why this block, in one sentence
    recall: float = 1.0  # predicted recall of a topic at the start of the block
    stability_before: float = 0.0
    stability_after: float = 0.0
    pinned: bool = False


@dataclass
class Schedule:
    sessions: list[Session] = field(default_factory=list)
    topics: dict[str, tuple[MemoryState, float]] = field(default_factory=dict)  # final state
    task_left: dict[str, int] = field(default_factory=dict)  # blocks not scheduled by the due date
    task_finish: dict[str, float] = field(default_factory=dict)  # day the last block starts
    practice_left: dict[str, int] = field(default_factory=dict)
    # D343: when each missed topic is known from, and the blocks that did not fit before its exam.
    learned: dict[str, float] = field(default_factory=dict)
    learn_left: dict[str, int] = field(default_factory=dict)


def schedule(
    blocks: Sequence[Block],
    *,
    first_weekday: int,
    topics: Sequence[Topic] = (),
    tasks: Sequence[Task] = (),
    exams: Sequence[Exam] = (),
    preferences: Preferences | None = None,
    week_used: dict[int, int] | None = None,
    pins: Sequence[Pin] = (),
    quick: Sequence[Quick] = (),
    quizzes: Sequence[Quiz] = (),
    since_catch_up: int | None = None,
    stay_until: float = 0.0,
    stirred: Collection[str] = (),
) -> Schedule:
    """Fill `blocks` by the rules in the module docstring.

    `first_weekday` is the weekday of day 0 (0 = Monday), which places each block in
    its calendar week for the budget. `week_used` counts the minutes already spent
    in each week (by sessions reported before a replan). `pins` are sessions the
    student placed; their blocks must not be among `blocks`. `quick` is room for
    quick self-tests (D48), offered to rule 5 only. `quizzes` are quizzes in class
    still ahead (D253, rule 2). `since_catch_up` is how many sessions there were since the
    last one of catching up (D343), 0 right after it, when the next block is another's
    turn; None when there was none. Before the day `stay_until` no topic is self-tested but where
    it was, unless it is one of `stirred` (D412)."""
    prefs = preferences or Preferences()
    # D343: the topics there is something to recall of, and those still to be learned, with the
    # blocks each still takes.
    known = [t for t in topics if t.learn <= 0]
    waiting = {t.name: t for t in topics if t.learn > 0}
    unlearned = {name: float(t.learn) for name, t in waiting.items()}
    pins = _no_more_than_needed([_pin_as_needed(p, waiting) for p in pins], tasks, exams, waiting)
    pinned = {id(p.block): p for p in pins}
    short = {id(q.block): q for q in quick}
    needs_full = {t.name for t in topics if t.full_next}
    order = sorted([*blocks, *(p.block for p in pins), *(q.block for q in quick)], key=lambda b: b.start_day)
    used = dict(week_used or {})
    cap = prefs.cap
    size = prefs.block_minutes

    loose = set(stirred)
    tested = {t.name for t in topics}

    def held(kind: str, title: str, now: float) -> bool:
        if now < stay_until and kind == "review" and title in tested and title not in loose:
            return True
        return placed(kind, title, now)

    def placed(kind: str, title: str, now: float) -> bool:
        return any(
            p.title == title
            and (p.kind == kind or {p.kind, kind} <= {"review", "first review"})
            and p.hold_from <= now < p.hold_to
            for p in pins
        )

    def week(block: Block) -> int:
        return (first_weekday + block.day) // 7

    def resting(block: Block) -> bool:
        return (first_weekday + block.day) % 7 in prefs.rest_weekdays

    eligible = [b for b in order if not resting(b) and id(b) not in pinned and id(b) not in short]
    left = {t.name: t.blocks for t in tasks}
    finish: dict[str, float] = {}
    practice = {e.course: e.practice_blocks for e in exams}
    # Work already placed by the student before its deadline is work the rules
    # need not find room for.
    due = {t.name: t.due_day for t in tasks}
    exam_day = {e.course: e.day for e in exams}
    # Counted by its length (D303): a session made twice as long is two blocks of the work.
    placed_work = {t.name: t.part for t in tasks}
    placed_practice = {e.course: e.part for e in exams}
    placed_learning = dict.fromkeys(waiting, 0.0)
    for p in pins:
        if p.kind == "learn" and p.title in waiting:
            placed_learning[p.title] += p.blocks
        if p.kind == "task" and p.title in left and p.block.start_day < due[p.title]:
            placed_work[p.title] += p.blocks
        if p.kind == "practice" and p.course in practice and p.block.start_day < exam_day[p.course]:
            placed_practice[p.course] += p.blocks
    left = {name: max(n - whole_blocks(placed_work[name]), 0) for name, n in left.items()}
    practice = {key: max(n - whole_blocks(placed_practice[key]), 0) for key, n in practice.items()}
    # The exams with none of their practice done or placed: one block is kept for each (D343).
    unrehearsed = {
        e.course
        for e in exams
        if practice[e.course] > 0 and not e.rehearsed and placed_practice[e.course] < 1
    }
    # The blocks of catching up the rules find room for: those the student has not placed.
    to_learn = {name: max(t.learn - whole_blocks(placed_learning[name]), 0) for name, t in waiting.items()}
    state = {t.name: (t.memory, t.last_review_day) for t in topics}
    reviewed: set[str] = set()
    result = Schedule()
    quiz_left = {q.key: q.blocks for q in quizzes}
    quiz_last = {q.key: q.last_day for q in quizzes if q.last_day is not None}
    # What stays where it was is counted before the rules begin: its time of the week's budget, and the
    # days it prepares for a quiz (D412). Counted as they came, a free hour on Monday would be filled
    # as if the rest of the week were.
    for p in pins:
        if p.stays:
            used[week(p.block)] = used.get(week(p.block), 0) + round(p.blocks * size)
    for q in quizzes:
        prepares = {
            p.block.day
            for p in pins
            if p.stays
            and 0 < q.day - p.block.start_day <= prefs.quiz_days
            and (p.course == q.key if p.kind == "practice" else p.course.casefold() == q.course.casefold())
            and p.kind != "task"
        }
        quiz_left[q.key] = max(quiz_left[q.key] - len(prepares), 0)
    by_hand = {p.title for p in pins if not p.stays}

    def prepared(session: Session) -> None:
        """A self-test of a quiz's course in the days before it, whichever rule placed
        it, is preparation for that quiz (D253); so is a session named for the quiz."""
        now = session.block.start_day
        for q in quizzes:
            ours = (
                session.kind in ("review", "first review", "learn")
                and session.course.casefold() == q.course.casefold()
            ) or (session.kind == "practice" and session.course == q.key)
            n = quiz_left[q.key]
            turn = n * prefs.quiz_days / max(prefs.quiz_blocks, 1)
            if ours and n > 0 and quiz_last.get(q.key) != session.block.day and 0 < q.day - now <= turn:
                quiz_left[q.key] -= 1
                quiz_last[q.key] = session.block.day

    def quiz_due(q: Quiz, block: Block, after: int) -> bool:
        """Is a block of preparation for `q` due here (D253): some left, the block over
        before the quiz, none yet today, and the quiz near enough for the next one, or
        too little room left to wait (`quiz_room`)? Without the last, a quiz on Monday
        morning lost its second self-test to a Saturday a few hours too early and a
        Sunday off, or to a week's budget spent by other rules on the days before."""
        n, now = quiz_left[q.key], block.start_day
        if n <= 0 or now + size / 1440 > q.day or quiz_last.get(q.key) == block.day:
            return False
        if q.day - now <= n * prefs.quiz_days / max(prefs.quiz_blocks, 1):
            return True
        return q.day - now <= prefs.quiz_days and quiz_room(q, block, after) < n

    def quiz_room(q: Quiz, block: Block, after: int) -> int:
        """The days after `block`'s with a block (from eligible[after] on) over before
        `q`, as many as each week's budget still holds once `block` is spent on something
        else: the earliest-deadline-first test of rule 1, one self-test a day."""
        days: dict[int, set[int]] = {}
        for b in eligible[after:]:
            if b.start_day + size / 1440 > q.day:
                break
            if b.day > block.day:
                days.setdefault(week(b), set()).add(b.day)
        if cap is None:
            return sum(len(d) for d in days.values())
        spent = {week(block): size}
        return sum(
            min(len(d), max(cap - used.get(w, 0) - spent.get(w, 0), 0) // size) for w, d in days.items()
        )

    def tight(after: int, open_tasks: Sequence[Task]) -> bool:
        """Earliest-deadline-first test: do the blocks from eligible[after] on,
        within each week's budget, barely cover the work due by some deadline?
        One pass over the blocks, whatever the number of tasks."""
        per_week: dict[int, int] = {}
        owed, index = 0, 0
        blocks_ahead = eligible[after:]
        for task in open_tasks:
            owed += left[task.name]
            while index < len(blocks_ahead) and blocks_ahead[index].start_day < task.due_day:
                w = week(blocks_ahead[index])
                per_week[w] = per_week.get(w, 0) + 1
                index += 1
            if cap is None:
                capacity = sum(per_week.values())
            else:
                capacity = sum(min(n, max(cap - used.get(w, 0), 0) // size) for w, n in per_week.items())
            if capacity <= owed:
                return True
        return False

    def room_before(day: float, block: Block, after: int) -> int:
        """The blocks from eligible[after] on that are over before `day`, as many as each week's
        budget still holds once `block` is spent."""
        per_week: dict[int, int] = {}
        for b in eligible[after:]:
            if b.start_day + size / 1440 > day:
                break
            per_week[week(b)] = per_week.get(week(b), 0) + 1
        if cap is None:
            return sum(per_week.values())
        spent = {week(block): size}
        return sum(
            min(n, max(cap - used.get(w, 0) - spent.get(w, 0), 0) // size) for w, n in per_week.items()
        )

    def catch_up(block: Block, after: int, *, free: bool = False, quiz: Quiz | None = None) -> Topic | None:
        """The missed topic to learn in `block` (D343), if it is its turn: one block in
        `catch_up_every` while those left before the exam, its practice set aside, are enough for
        that; then every block, but for one of practice kept for each exam; and any block nothing
        else needs (`free`). For a `quiz` in class (D253), the first of the weeks it may ask about,
        whatever the turn."""
        now = block.start_day
        todo = [
            t
            for t in waiting.values()
            if to_learn[t.name] > 0
            and t.learn_day <= now
            and now + size / 1440 <= t.exam_day
            and not held("learn", t.name, now)
        ]
        if quiz is not None:
            asked = [
                t
                for t in todo
                if t.course.casefold() == quiz.course.casefold()
                and t.available_day >= quiz.day - prefs.quiz_recent
            ]
            return min(asked, key=lambda t: t.available_day, default=None)
        if not todo:
            return None
        owed: dict[float, int] = {}
        for t in todo:
            owed[t.exam_day] = owed.get(t.exam_day, 0) + to_learn[t.name]
        exam = max(owed, key=lambda day: (owed[day] / max(day - now, 1 / 24), -day))
        if not free:
            # One block of practice is kept for every exam, whichever course is behind.
            to_keep = sorted(e.day for e in exams if e.course in unrehearsed)
            if any(room_before(day, block, after) < k for k, day in enumerate(to_keep, start=1)):
                return None
            learning = sum(n for day, n in owed.items() if day <= exam)
            practising = sum(practice[e.course] for e in exams if e.day <= exam)
            enough = room_before(exam, block, after) - practising >= prefs.catch_up_every * learning
            if since < prefs.catch_up_every - 1 and enough:
                return None
        return min((t for t in todo if t.exam_day == exam), key=lambda t: t.available_day)

    def not_gone_over(now: float) -> list[Topic]:
        """The weeks from before the plan no session has gone over yet (D344), their exam ahead."""
        return [t for t in known if _new_to_the_plan(t, state) and now < t.exam_day]

    def pressed(block: Block, after: int, also: Sequence[Topic] = ()) -> float | None:
        """The first exam's day before which the practice of the exams up to it, the lectures to learn
        for them (D343) and a session on each topic of `also` do not all fit any more, once `block` is
        spent on something else, with one to spare for a session that slips: rule 1's test, for exams
        (D344). None while they do."""
        now = block.start_day
        for day in sorted(d for d in {e.day for e in exams} | {t.exam_day for t in also} if d > now):
            owed = sum(practice[e.course] for e in exams if now < e.day <= day)
            owed += sum(to_learn[t.name] for t in waiting.values() if t.exam_day <= day)
            owed += sum(t.exam_day <= day for t in also)
            if owed and room_before(day, block, after) <= owed:
                return day
        return None

    def waits(exam: Exam, block: Block, after: int) -> bool:
        """An exam's practice waits for the lectures missed that it asks about (D343), while it still
        fits after them; and for the weeks from before the plan not gone over yet (D344), while every
        exam's practice still fits."""
        ours = [t for t in waiting.values() if abs(t.exam_day - exam.day) < 1e-9]
        owed = sum(to_learn[t.name] for t in ours) + practice[exam.course]
        if ours and room_before(exam.day, block, after) >= owed:
            return True
        if not any(abs(t.exam_day - exam.day) < 1e-9 for t in not_gone_over(block.start_day)):
            return False
        first = pressed(block, after)
        return first is None or exam.day > first

    def study(
        topic: Topic, block: Block, why: str = "", *, blocks: float = 1.0, pinned: bool = False
    ) -> Session:
        """`blocks` of learning a missed topic, in `block` (D343). Once all it takes are done, it is
        known, as a lecture just taught, from the end of this one."""
        name = topic.name
        part = topic.learn_of - math.ceil(unlearned[name] - 1e-9) + 1 if topic.learn_of > 1 else 0
        unlearned[name] -= blocks
        over = unlearned[name] <= 1e-9
        if over:
            day = max(topic.available_day, block.start_day + blocks * size / 1440)
            known.append(replace(topic, available_day=day, last_review_day=day, learn=0))
            state[name] = (topic.memory, day)
            result.learned[name] = day
            del waiting[name]
        return Session(
            block,
            "learn",
            topic.course,
            name,
            learn_text(topic.missed or topic.note or name, part, topic.learn_of),
            why or _("You missed it: you learn it first, then the plan tests you on it."),
            recall=0.0,
            stability_after=topic.memory.stability if over else 0.0,
            pinned=pinned,
        )

    topic_by_name = {t.name: t for t in topics}
    position = 0
    since = len(order) if since_catch_up is None else since_catch_up
    for block in order:
        now = block.start_day
        pin = pinned.get(id(block))
        if pin is not None:
            missed = waiting.get(pin.title) if pin.kind == "learn" else None
            if missed is None and pin.kind == "learn":  # learned in an earlier session of theirs
                pin = replace(pin, kind="review")
            if pin.stays and pin.title in by_hand and pin.title in state and pin.kind != "learn":
                # The student moved another session of this topic just before it: it is still fresh, and
                # goes where it has faded.
                memory, last = state[pin.title]
                if prefs.model.retrievability(max(now - last, 0.0), memory.stability) > STILL_FRESH:
                    used[week(block)] -= round(pin.blocks * size)
                    loose.add(pin.title)
                    continue
            forced = (
                study(
                    missed,
                    block,
                    "" if pin.stays else _("You put it here."),
                    blocks=pin.blocks,
                    pinned=not pin.stays,
                )
                if missed is not None
                else _pinned_session(pin, topic_by_name, state, reviewed, exam_day, prefs.model)
            )
            if forced.kind == "task":
                finish[forced.title] = max(finish.get(forced.title, now), now)
            result.sessions.append(forced)
            if not pin.stays:
                used[week(block)] = used.get(week(block), 0) + round(pin.blocks * size)
                prepared(forced)
            since = 0 if forced.kind == "learn" else since + 1
            continue
        if resting(block):
            continue
        room = short.get(id(block))
        cost = room.minutes if room is not None else size
        if cap is not None and used.get(week(block), 0) + cost > cap:
            if room is None:
                position += 1
            continue
        if room is not None:
            chosen = _self_test(block, known, state, reviewed, prefs, held, room, needs_full)
            if chosen is not None:
                used[week(block)] = used.get(week(block), 0) + cost
                result.sessions.append(chosen)
                prepared(chosen)
            continue
        here = position
        position += 1

        open_tasks = sorted(
            (t for t in tasks if left[t.name] > 0 and t.available_day <= now < t.due_day),
            key=lambda t: t.due_day,
        )
        free_tasks = [t for t in open_tasks if not held("task", t.name, now)]
        choice: Session | None = None

        # 1. A deadline that is getting close: earliest-deadline-first feasibility.
        if free_tasks and tight(here, open_tasks):
            choice = _task_session(block, free_tasks[0], left, _("a deadline is close"))

        # 2. The day of an exam (D246): a block before it, that day, goes to its course.
        if choice is None:
            todays = [e for e in exams if math.floor(e.day) == block.day and now + size / 1440 <= e.day]
            if todays:
                exam = min(todays, key=lambda e: e.day)
                if practice[exam.course] > 0 and not held("practice", f"Exam practice: {exam.course}", now):
                    practice[exam.course] -= 1
                    unrehearsed.discard(exam.course)
                    choice = _practice_session(block, exam, practice[exam.course], now)
                else:
                    choice = _last_look(block, exam, known, state, reviewed, prefs, held)

        # 2. Then a quiz in class in the coming days (D253): its course self-tested.
        if choice is None:
            near = [q for q in quizzes if quiz_due(q, block, here + 1)]
            if near:
                quiz = min(near, key=lambda q: q.day)
                behind = catch_up(block, here + 1, quiz=quiz)
                if behind is not None:  # what the quiz asks about, the student was not there for
                    to_learn[behind.name] -= 1
                    days = max(math.floor(quiz.day) - block.day, 0)
                    choice = study(behind, block, _quiz_learn_why(days))
                else:
                    left_now = quiz_left[quiz.key]
                    choice = _quiz_prep(block, quiz, left_now, known, state, reviewed, prefs, placed)

        # 3. A lecture the student missed, learned before it is tested (D343).
        if choice is None and (missed := catch_up(block, here + 1)) is not None:
            to_learn[missed.name] -= 1
            choice = study(missed, block)

        # 4. Exam practice in the last days before an exam.
        if choice is None:
            due_exams = [
                e
                for e in exams
                if practice[e.course] > 0
                and e.day - prefs.practice_days <= now < e.day
                and not held("practice", f"Exam practice: {e.course}", now)
                and not waits(e, block, here + 1)
            ]
            if due_exams:
                # The most practice left per day before the exam (D46). Rejected:
                # nearest exam first, which did all of one course's practice before
                # the next course's, so the last course's came in one block of days
                # [ref:rohrer2020]: mixed practice beats blocked practice. With lectures still to
                # learn, first the exams with none of it yet, whose block was kept (D343).
                exam = max(
                    due_exams,
                    key=lambda e: (
                        bool(waiting) and e.course in unrehearsed,
                        practice[e.course] / max(e.day - now, 1 / 24),
                        -e.day,
                    ),
                )
                practice[exam.course] -= 1
                unrehearsed.discard(exam.course)
                choice = _practice_session(block, exam, practice[exam.course], now)

        # 5. Self-testing on the taught topic that is being forgotten most.
        if choice is None:
            choice = _self_test(block, known, state, reviewed, prefs, held, None, needs_full)

        # 3. again: a block nothing else needs is not left free while there is a lecture to learn.
        if choice is None and (missed := catch_up(block, here + 1, free=True)) is not None:
            to_learn[missed.name] -= 1
            choice = study(missed, block)

        # 5. again (D344): nor while there is a week from before the plan that may never have its turn.
        if choice is None and pressed(block, here + 1, not_gone_over(now)):
            choice = _self_test(block, known, state, reviewed, prefs, held, None, needs_full, early=True)

        # 6. Working ahead on the task due soonest.
        if choice is None and free_tasks:
            choice = _task_session(block, free_tasks[0], left, _("nothing else needs this block"))

        if choice is None:
            continue  # 7. free time
        if choice.kind == "task":
            finish[choice.title] = now
        used[week(block)] = used.get(week(block), 0) + size
        result.sessions.append(choice)
        prepared(choice)
        since = 0 if choice.kind == "learn" else since + 1

    result.topics = state
    result.task_left = {name: n for name, n in left.items() if n > 0}
    result.task_finish = finish
    result.practice_left = {course: n for course, n in practice.items() if n > 0}
    result.learn_left = {name: math.ceil(unlearned[name] - 1e-9) for name in waiting}
    return result


def _pin_as_needed(pin: Pin, waiting: Mapping[str, Topic]) -> Pin:
    """D343: a self-test the student placed, of lectures they then said they missed, is the session
    that learns them; one of catching up, for a topic known since, is a self-test. The time stays
    theirs."""
    if pin.title in waiting and pin.kind in ("review", "first review"):
        return replace(pin, kind="learn")
    if pin.title not in waiting and pin.kind == "learn":
        return replace(pin, kind="review")
    return pin


def _no_more_than_needed(
    pins: Sequence[Pin], tasks: Sequence[Task], exams: Sequence[Exam], waiting: Mapping[str, Topic]
) -> list[Pin]:
    """The pins, and of what stays where it was (D412) as much as the work still needs: a session the
    student made longer is one less elsewhere, and the one that goes is the last."""
    need = {("task", t.name): t.blocks for t in tasks}
    need |= {("practice", e.course): e.practice_blocks for e in exams}
    need |= {("learn", name): t.learn for name, t in waiting.items()}
    have: dict[tuple[str, str], float] = {("task", t.name): t.part for t in tasks}
    have |= {("practice", e.course): e.part for e in exams}

    def work(p: Pin) -> tuple[str, str]:
        return p.kind, p.course if p.kind == "practice" else p.title

    out = []
    for p in sorted(pins, key=lambda p: (p.stays, p.block.start_day)):
        key = work(p)
        if p.stays and key in need and whole_blocks(have.get(key, 0.0)) >= need[key]:
            continue
        have[key] = have.get(key, 0.0) + p.blocks
        out.append(p)
    return out


def learn_text(what: str, part: int = 0, parts: int = 0) -> str:
    """What to do to learn `what`, lectures missed (D343): questions before reading, one section at a
    time with recall, an example redone; and which of its sessions this is, when it takes several."""
    text = _(
        "Learn what you missed: {what}. Before you read, try to answer three questions on it, even by "
        "guessing. Then read the notes one section at a time, and say each one in your own words with "
        "them closed. Last, redo one worked example without looking.",
        what=what,
    )
    return f"{text} {_('Part {k} of {n}.', k=part, n=parts)}" if part else text


def _quiz_learn_why(days: int) -> str:
    """Why a missed lecture is learned now: a quiz in class asks about it (D253, D343)."""
    if days == 0:
        return _("The quiz is today, and you missed what it may ask about.")
    return _n(
        "The quiz is tomorrow, and you missed what it may ask about.",
        "The quiz is in {n} days, and you missed what it may ask about.",
        days,
    )


def _practice_session(block: Block, exam: Exam, left: int, now: float) -> Session:
    """An exam practice block (rules 2 and 4); `left` is the practice still to place after it."""
    return Session(
        block,
        "practice",
        exam.course,
        f"Exam practice: {exam.course}",
        _(
            "Do a past paper or exam-style problems under exam conditions, timed and "
            "without notes, with the kinds of question mixed as the exam will mix them, "
            "not one chapter at a time. Then mark it and write down what you missed: "
            "that list is what the next sessions are for."
        ),
        _(
            "The exam is today; practice under exam conditions is what prepares for it ({done} of {n}).",
            done=exam.practice_blocks - left,
            n=exam.practice_blocks,
        )
        if math.floor(exam.day) == block.day
        else _(
            "The exam is in {days} days; practice under exam conditions is what "
            "prepares for it ({done} of {n}).",
            days=f"{exam.day - now:.0f}",
            done=exam.practice_blocks - left,
            n=exam.practice_blocks,
        ),
    )


def _last_look(
    block: Block,
    exam: Exam,
    topics: Sequence[Topic],
    state: dict[str, tuple[MemoryState, float]],
    reviewed: set[str],
    prefs: Preferences,
    held: Callable[[str, str, float], bool],
) -> Session | None:
    """Rule 2 (D246), an exam whose practice is done: a self-test on its most faded topic,
    whatever its recall, as the last look before it that day. An exam's topics are those
    whose exam it is (a partial exam's key is not its course's name). None when none is
    taught yet; `state` and `reviewed` are updated."""
    now = block.start_day
    ours = [
        (prefs.model.retrievability(max(now - state[t.name][1], 0.0), state[t.name][0].stability), t)
        for t in topics
        if abs(t.exam_day - exam.day) < 1e-9
        and t.available_day <= now < t.exam_day
        and not held("review", t.name, now)
    ]
    if not ours:
        return None
    recall, topic = min(ours, key=lambda pair: (pair[0], -pair[1].weight))
    memory, last = state[topic.name]
    after = prefs.model.review(memory, max(now - last, 0.0), Grade.GOOD)
    state[topic.name] = (after, now)
    first = topic.name not in reviewed
    reviewed.add(topic.name)
    return Session(
        block,
        "first review" if first else "review",
        topic.course,
        topic.name,
        _review_text(topic, first),
        _(
            "The exam is today: a last self-test of {what}, the part you remember least (about {recall}).",
            what=topic.note or topic.name,
            recall=f"{recall:.0%}",
        ),
        recall=recall,
        stability_before=memory.stability,
        stability_after=after.stability,
    )


def _quiz_prep(
    block: Block,
    quiz: Quiz,
    left: int,
    topics: Sequence[Topic],
    state: dict[str, tuple[MemoryState, float]],
    reviewed: set[str],
    prefs: Preferences,
    held: Callable[[str, str, float], bool],
) -> Session | None:
    """Rule 2 (D253), a quiz in class in the coming days: a self-test of its course,
    the week taught in the `quiz_recent` days before the quiz it remembers least,
    whatever its recall (any week of the course when none is that recent), since a quiz
    asks about what was taught lately. A course with nothing taught to self-test (no
    exam in the plan) gets a session named for the quiz. `left` counts this one; `state`
    and `reviewed` are updated."""
    now = block.start_day
    n = prefs.quiz_blocks
    done = max(n - left + 1, 1)
    days = max(math.floor(quiz.day) - block.day, 0)
    ours = [
        t
        for t in topics
        if t.course.casefold() == quiz.course.casefold()
        and t.available_day <= now < t.exam_day
        and not held("review", t.name, now)
    ]
    recent = [t for t in ours if t.taught >= quiz.day - prefs.quiz_recent] or ours
    if not recent:
        title = _("Quiz prep: {course}", course=quiz.course)
        if held("practice", title, now):
            return None
        return Session(
            block,
            "practice",
            quiz.key,
            title,
            _(
                "Close your notes and write down what the last classes taught, then answer "
                "a few questions on it: the course's exercises or ones you make up. Then "
                "check and go back over what you missed."
            ),
            _quiz_why(days, done, n),
        )
    fading = [
        (prefs.model.retrievability(max(now - state[t.name][1], 0.0), state[t.name][0].stability), t)
        for t in recent
    ]
    recall, topic = min(fading, key=lambda pair: (pair[0], -pair[1].weight, -pair[1].taught))
    memory, last = state[topic.name]
    after = prefs.model.review(memory, max(now - last, 0.0), Grade.GOOD)
    state[topic.name] = (after, now)
    first = topic.name not in reviewed
    reviewed.add(topic.name)
    return Session(
        block,
        "first review" if first else "review",
        topic.course,
        topic.name,
        _review_text(topic, first),
        _quiz_why(days, done, n, topic.note or topic.name, recall),
        recall=recall,
        stability_before=memory.stability,
        stability_after=after.stability,
    )


def _quiz_why(days: int, done: int, n: int, what: str = "", recall: float = 0.0) -> str:
    """Why a block prepares for a quiz in class (D253), in one sentence: what it self-tests,
    the recent part of the course remembered least, when there is one."""
    count = {"done": done, "total": n}
    if not what:
        if days == 0:
            return _(
                "The quiz is today: a self-test of what the course taught lately prepares for it "
                "({done} of {total}).",
                **count,
            )
        return _n(
            "The quiz is tomorrow: a self-test of what the course taught lately prepares for it "
            "({done} of {total}).",
            "The quiz is in {n} days: a self-test of what the course taught lately prepares for it "
            "({done} of {total}).",
            days,
            **count,
        )
    part = {"what": what, "recall": f"{recall:.0%}", **count}
    if days == 0:
        return _(
            "The quiz is today: a self-test of {what}, the recent part you remember least (about {recall}), "
            "prepares for it ({done} of {total}).",
            **part,
        )
    return _n(
        "The quiz is tomorrow: a self-test of {what}, the recent part you remember least (about {recall}), "
        "prepares for it ({done} of {total}).",
        "The quiz is in {n} days: a self-test of {what}, the recent part you remember least "
        "(about {recall}), prepares for it ({done} of {total}).",
        days,
        **part,
    )


def _new_to_the_plan(topic: Topic, state: Mapping[str, tuple[MemoryState, float]]) -> bool:
    """Taught before the plan began, and in no session since (D344)."""
    return topic.taught_day is not None and state[topic.name][1] <= topic.available_day


def _self_test(
    block: Block,
    topics: Sequence[Topic],
    state: dict[str, tuple[MemoryState, float]],
    reviewed: set[str],
    prefs: Preferences,
    held: Callable[[str, str, float], bool],
    room: Quick | None = None,
    needs_full: set[str] | None = None,
    *,
    early: bool = False,
) -> Session | None:
    """Rule 5: a self-test on the taught topic being forgotten most, if one has
    faded to `prefs.review_below`; `state` and `reviewed` are updated. In `room`, a
    quick one (D48). FSRS counts a review, not its length: a quick self-test raises
    the topic's memory as much as a full one in the model, which it does not in a
    student (the limit stated in D48). A topic in `needs_full` waits for a full
    block (D50), and leaves the set when it gets one; one of two weeks (`whole`, D344)
    always does. `early`: one no session has gone over yet, whether or not it has faded, for want
    of time later (D344)."""
    now = block.start_day
    waiting = needs_full if needs_full is not None else set()

    def below(t: Topic) -> float:
        """The recall `t` is self-tested at: higher while it is kept ready for quizzes (D194)."""
        return max(prefs.ready_below, prefs.review_below) if now < t.ready_until else prefs.review_below

    fading = [
        (prefs.model.retrievability(max(now - state[t.name][1], 0.0), state[t.name][0].stability), t)
        for t in topics
        if t.available_day <= now < t.exam_day
        and not held("review", t.name, now)
        and not (room is not None and (t.whole or t.name in waiting))
        and (not early or _new_to_the_plan(t, state))
    ]
    fading = [(r, t) for r, t in fading if early or r <= below(t)]
    if not fading:
        return None
    # Among the topics fading together (within `WEIGHT_TIE` of the most faded), the
    # one whose exam weighs most (D49); then the most faded; then, of those just as
    # faded, one of the course least far on, so that the courses take turns (D344); then the
    # nearest exam. A weight never passes over a topic more faded than that, so no
    # course is left without self-tests. With every weight the same, the most faded, as
    # before.
    lowest = min(r for r, _ in fading)
    close = [(r, t) for r, t in fading if r <= lowest + WEIGHT_TIE]
    courses = {t.course for _, t in close}

    def done(course: str) -> float:
        """The share of a course's weeks gone over so far (D344), a topic of two counting twice: what was
        taught before a plan began fades all together, and the course of the first exam took every block."""
        if len(courses) == 1:
            return 0.0
        weeks = {t.name: 1 + t.whole for t in topics if t.course == course and t.available_day <= now}
        over = sum(n for t in topics if (n := weeks.get(t.name)) and state[t.name][1] > t.available_day)
        return over / sum(weeks.values())

    share = {course: done(course) for course in courses}
    recall, topic = min(
        close, key=lambda pair: (-pair[1].weight, pair[0], share[pair[1].course], pair[1].exam_day)
    )
    memory, last = state[topic.name]
    after = prefs.model.review(memory, max(now - last, 0.0), Grade.GOOD)
    state[topic.name] = (after, now)
    first = topic.name not in reviewed
    reviewed.add(topic.name)
    if room is None:
        waiting.discard(topic.name)
    if early:
        why = _(
            "You have not gone over {what} since they were taught, and there is not time for everything "
            "before the exams.",
            what=topic.note or topic.name,
        )
    elif recall > prefs.review_below:  # held higher for quizzes in class (D194)
        why = _(
            "{course} has quizzes in class: a recent week is kept above {target}, and the recall "
            "of {what} is down to about {recall}.",
            course=topic.course,
            target=f"{below(topic):.0%}",
            what=topic.note or topic.name,
            recall=f"{recall:.0%}",
        )
    else:
        why = _(
            "Predicted recall of {what} is down to about {recall}; testing yourself "
            "now is when it helps most.",
            what=topic.note or topic.name,
            recall=f"{recall:.0%}",
        )
    return Session(
        block,
        "first review" if first else "review",
        topic.course,
        topic.name,
        _review_text(topic, first) if room is None else _quick_text(topic, room),
        why,
        recall=recall,
        stability_before=memory.stability,
        stability_after=after.stability,
    )


def _quick_text(topic: Topic, room: Quick) -> str:
    what = topic.note or topic.name
    if room.where == "way":
        return _(
            "A quick self-test on the way, {minutes} minutes, on {what}: answer the questions "
            "you wrote for it, or your flashcards, from memory; check the answers when you arrive.",
            minutes=room.minutes,
            what=what,
        )
    return _(
        "A quick self-test of {minutes} minutes on {what}: from memory, answer five questions "
        "on it, then check each against your notes.",
        minutes=room.minutes,
        what=what,
    )


def _pinned_session(
    pin: Pin,
    topics: dict[str, Topic],
    state: dict[str, tuple[MemoryState, float]],
    reviewed: set[str],
    exam_day: dict[str, float],
    model: Model = FSRS_4_5,
) -> Session:
    """The session a pin puts in its block. A review updates the topic's memory as
    any review does; the work of a task or practice was counted when the schedule
    began."""
    now = pin.block.start_day
    why = _("It stays where the plan had put it.") if pin.stays else _("You put it here.")
    topic = topics.get(pin.title)
    if pin.kind in ("review", "first review") and topic is not None:
        memory, last = state[topic.name]
        recall = model.retrievability(max(now - last, 0.0), memory.stability)
        after = model.review(memory, max(now - last, 0.0), Grade.GOOD)
        state[topic.name] = (after, now)
        first = topic.name not in reviewed
        reviewed.add(topic.name)
        if pin.stays:
            why = _(
                "Predicted recall of {what} is down to about {recall}; testing yourself "
                "now is when it helps most.",
                what=topic.note or topic.name,
                recall=f"{recall:.0%}",
            )
        return Session(
            pin.block,
            "first review" if first else "review",
            topic.course,
            topic.name,
            _review_text(topic, first),
            why,
            recall=recall,
            stability_before=memory.stability,
            stability_after=after.stability,
            pinned=not pin.stays,
        )
    if pin.kind == "practice":
        days = exam_day.get(pin.course, now) - now
        return Session(
            pin.block,
            "practice",
            pin.course,
            pin.title,
            _(
                "Do a past paper or exam-style problems under exam conditions, timed and "
                "without notes, with the kinds of question mixed as the exam will mix them, "
                "not one chapter at a time. Then mark it and write down what you missed: "
                "that list is what the next sessions are for."
            ),
            _("{why} The exam is in {days} days.", why=why, days=f"{days:.0f}"),
            pinned=not pin.stays,
        )
    what = _("Work on {name}.", name=pin.title)
    return Session(pin.block, pin.kind, pin.course, pin.title, what, why, pinned=not pin.stays)


def _task_session(block: Block, task: Task, left: dict[str, int], reason: str) -> Session:
    left[task.name] -= 1
    remaining = left[task.name]
    days = task.due_day - block.start_day
    return Session(
        block,
        "task",
        task.course,
        task.name,
        _("Work on {name}.", name=task.name)
        + " "
        + (
            _n(
                "{n} more block planned before it is due.",
                "{n} more blocks planned before it is due.",
                remaining,
            )
            if remaining
            else _("This is the last block planned for it.")
        ),
        _n("Due in {n} day; {reason}.", "Due in {n} days; {reason}.", round(days), reason=reason),
    )


def _review_text(topic: Topic, first: bool) -> str:
    what = topic.note or topic.name
    if first:
        return _(
            "First review of {what}. Without your notes, write down the main ideas, definitions "
            "and methods you remember; then check against your notes and fill the gaps. Redo one "
            "worked example.",
            what=what,
        )
    return _(
        "Test yourself on {what}: recall first, from a blank page or by explaining it aloud, "
        "then check. Do one or two exercises from that week's tutorial.",
        what=what,
    )


def weekday_of(day: int, first_weekday: int) -> int:
    return (first_weekday + day) % 7


def whole_blocks(blocks: float) -> int:
    """The whole study blocks in a length of work measured in blocks, rounded down: half a
    block done leaves its block still to do."""
    return math.floor(blocks + 1e-9)


def blocks_for_hours(hours: float, block_minutes: int) -> int:
    """A workload in hours as whole study blocks, rounded up: an estimate of two
    hours in 90-minute blocks is two blocks, not one and a third."""
    return max(1, math.ceil(hours * 60 / block_minutes - 1e-9))
