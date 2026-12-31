"""
A whole class on Moodle, one of whom asks (DECISIONS.md D259, D260, D263, D264, D360, D369).

    python benchmarks/class_pipeline.py

The owner: "show me it is reliable: if a student uses it today and connects Moodle, the app on its own
downloads the material and makes the quizzes, the flashcards and so on for the whole class, so we do not
spend too much".

What runs is the server itself (`cps.web.create_app`, its reading inline): a class of students of the
same two courses, each with the demo Moodle's key (`cps.showcase`); then the server's hourly look
(`app.state.moodle_round`, D259) at the start of the second teaching week, which makes a course's plan and
nothing else (D369). Then whoever said yes to AI asks, in each course, for the week's summary and flashcards
and for the questions on its lecture; nobody else taps anything but to take what the class has. The look
comes again a day later. Each lecture's file is as long as the middle one of the public slides that
`benchmarks/lecture_pieces.py --read` reads. The models are stand-ins that count their calls and bill each
one as the worst case: its whole prompt at two characters a token (this project's assumption, the dense end
of `benchmarks/syllabus_cost.py`'s range) and its whole answer cap, priced by `ai.cost` like a real call.
They write the same cards, summary and questions every time, so what is measured is the pipeline (who
calls, how often, who is given what), not the quality of what a real model writes.

Two cases: one student of the class said yes to AI, and all of them did. Then what the class pays for the
questions of a whole course, each lecture's written when somebody first plays on it (D360), and for what its
topics rest on (D399).
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps import ai, cards, questions, service, showcase, syllabus, threads  # noqa: E402
from cps.console import ensure_utf8_output  # noqa: E402
from cps.store import Store  # noqa: E402

CLASS = 30  # students of the same two courses (an example; the pilot's classes were 19 and 50)
COURSES_A_SEMESTER = 6  # a full-time semester of 30 ECTS in 5-ECTS courses (an example, as syllabus_cost.py)
WEEKS_A_MONTH = 52 / 12
COURSES = ("Algebra 3", "Analysis 3")
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)  # the sample semester's second teaching week
CHARS_PER_TOKEN = 2.0  # the dense end of syllabus_cost.py's assumed range: the most tokens
LECTURE = (
    24_000  # characters of a lecture's file (lecture_pieces.py --read: the middle one of 26 public ones)
)
LECTURES = 12  # of a course (an example)

CARDS = [
    {"front": f"Definition {n}: what is a {word}?", "back": f"A {word}, in the week's words.", "topic": ""}
    for n, word in enumerate(
        ("group", "subgroup", "coset", "normal subgroup", "quotient", "homomorphism", "kernel", "image"), 1
    )
]
SUMMARY = {
    "overview": "The week's main ideas, in a few lines.",
    "points": ["A first point.", "A second point."],
    "words": [{"term": "Group", "meaning": "A set with an associative operation, an identity and inverses."}],
    "curiosities": ["A memorable point the files make."],
}

# D360: a lecture's questions for the four games of words, a call of their own.
ASKED = {
    "quiz": [
        {
            "question": f"What follows from result {n}?",
            "right": f"The right answer {n}",
            "wrong": [f"A wrong answer {n}{side}" for side in "abc"],
            "why": "Its conditions hold.",
        }
        for n in range(questions.QUIZ)
    ],
    "statements": [
        {"statement": f"Result {n} always holds.", "true": n % 2 == 0, "why": "Its conditions say so."}
        for n in range(questions.STATEMENTS)
    ],
    "pairs": [{"term": f"Notion {n}", "meaning": f"what identifies {n}"} for n in range(questions.PAIRS)],
    "gaps": [
        {"sentence": f"Result {n} needs ___.", "missing": f"this {n}", "others": ["a", "b", "c"]}
        for n in range(questions.GAPS)
    ],
}
PLAN = {
    "weeks": [
        {"week": n, "topics": [{"title": f"Week {n}'s topic", "points": []}], "needs": [], "how": []}
        for n in (1, 2)
    ],
    "order": "",
}


class Model:
    """A model that answers every kind of call the reading makes, and bills it as the worst case."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.calls = 0

    def ask(self, system, prompt, schema, max_tokens):
        self.calls += 1
        if schema is ai.CHECK_SCHEMA:
            data = ai.keep_all(json.loads(prompt))
        elif schema is ai.SUMMARY_SCHEMA:
            data = SUMMARY
        elif schema is ai.CARDS_SCHEMA or schema is ai.MATERIALS_SCHEMA:
            data = {"cards": CARDS}
        elif schema is questions.SCHEMA:
            data = ASKED
        else:  # the course's plan from its files (D247)
            data = PLAN
        text = system + (prompt if isinstance(prompt, str) else json.dumps(prompt))
        return ai.Answer(data, self.model, round(len(text) / CHARS_PER_TOKEN), max_tokens)


def fetch_file(url: str, *, limit: int) -> bytes:
    """A file of the made-up Moodle, a lecture's as long as a real one."""
    body = showcase.demo_fetch_file(url, limit=limit)
    if "/lecture-" not in url:
        return body
    more = f"\nThe lecture goes on, in {url.rsplit('/', 1)[-1]}: a definition, a theorem, its proof.\n"
    return (body + more.encode() * (1 + LECTURE // len(more)))[:LECTURE]


# D293: a class in Paris speaks several languages; what the class's files give is made once for all of them.
LANGUAGES = ("en", "it", "fr", "es")


def _student(root: Path, says_yes: bool, lang: str = "en") -> str:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in COURSES],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW - timedelta(hours=2),
    )
    sub = service.set_language(sub, lang, now=NOW - timedelta(hours=2))
    sub = service.set_ai(service.finish_first_run(sub), says_yes)
    service.save_subscription(root, sub)
    service.update_subscription(
        root,
        sub.token,
        lambda s: service.connect_moodle_key(
            s, showcase.DEMO_KEY, call=showcase.demo_moodle_call, now=NOW, site_text=showcase.DEMO_MOODLE
        ),
    )
    return sub.token


def run(yes: int, size: int = CLASS, class_model: str = ai.CLASS_MODEL) -> dict:
    """A class of `size`, the first `yes` of whom said yes to AI, after the server's look on the first
    day and a day later: the calls by kind, their worst-case cost, and what each student has. What is
    made once for the class (the week's summary and curiosities, its cards, its lectures' questions) is
    written by `class_model` (D270: Opus 5.5)."""
    from cps.web import Config, create_app

    writers = {m: Model(m) for m in (ai.CARDS_MODEL, ai.PLAN_MODEL, ai.DEFAULT_MODEL, class_model)}
    saved = ai.cards_from_env, ai.plan_from_env, ai.from_env, ai.class_from_env
    ai.cards_from_env = lambda: writers[ai.CARDS_MODEL]  # type: ignore[assignment]
    ai.plan_from_env = lambda: writers[ai.PLAN_MODEL]  # type: ignore[assignment]
    ai.from_env = lambda: writers[ai.DEFAULT_MODEL]  # type: ignore[assignment]
    ai.class_from_env = lambda: writers[class_model]  # type: ignore[assignment]
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # Those who said no first: the class's reading must reach them even so.
            # The last student, the one who says yes when one does, writes in Italian; the others in turn.
            tokens = [
                _student(root, i >= size - yes, LANGUAGES[(i + 1) % len(LANGUAGES)]) for i in range(size)
            ]
            clock = {"now": NOW}
            config = Config(
                store=root,
                clock=lambda: clock["now"],
                background=False,
                sweep_every=None,
                remind_every=None,
                moodle_call=showcase.demo_moodle_call,
                fetch_file=fetch_file,
            )
            app = create_app(config)
            days = []
            unasked = 0
            for day in range(2):
                clock["now"] = NOW + timedelta(days=day, minutes=5)
                app.state.moodle_round()
                if not day:
                    unasked = sum(_outcome(root, tokens, clock["now"]).values())
                    for token in tokens[size - yes :]:
                        _asks(root, token, clock["now"])
                days.append(_outcome(root, tokens, clock["now"]))
            with Store(root).connection() as db:
                rows = db.execute(
                    "SELECT feature, COUNT(*), COALESCE(SUM(cost), 0) FROM ai_usage GROUP BY feature"
                ).fetchall()
    finally:
        ai.cards_from_env, ai.plan_from_env, ai.from_env, ai.class_from_env = saved  # type: ignore[assignment]
    by_feature = {feature: (n, cost) for feature, n, cost in rows}
    return {
        "size": size,
        "yes": yes,
        "class_model": class_model,
        "unasked": unasked,  # what anybody had before anybody asked
        "days": days,
        "calls": by_feature,
        "total_calls": sum(n for n, _ in by_feature.values()),
        "total_cost": sum(c for _, c in by_feature.values()),
    }


def _asks(root: Path, token: str, now: datetime) -> None:
    """One student's taps: in each course, the latest week's summary and cards, and its questions."""
    sub = service.load_subscription(root, token)
    assert sub is not None
    for course in COURSES:
        index = service.topic_courses(sub).index(course)
        week = service.make_week(root, token, index, now).get("week")
        for lecture in service._game_lectures(root, sub, service.course_key(course)):
            if lecture["week"] == week or (week is None and lecture["made"] is not None):
                service.write_questions(root, token, course, lecture["key"], now)


def _outcome(root: Path, tokens: list[str], now: datetime) -> dict:
    """How many students have, for each course, the week's summary, its cards, in their deck or the class's to
    take, and a quiz to play."""
    have: Counter = Counter()
    for token in tokens:
        sub = service.load_subscription(root, token)
        assert sub is not None
        for course in COURSES:
            if service.week_summaries(root, sub, course):
                have[f"{course}: summary"] += 1
            waiting = sum(m["cards"] for m in service.weeks_to_make(root, sub, course).values())
            if len(cards.of(Store(root), token, course)) + waiting >= service.QUIZ_OPTIONS:
                have[f"{course}: cards"] += 1
            played = service.quiz_view(root, sub, now, course=course, kind="mix")
            if played["ready"] and all(r["ai"] for r in played["rounds"]):  # on the lecture, not on the cards
                have[f"{course}: quiz and mix"] += 1
    return dict(have)


def main() -> None:
    ensure_utf8_output()
    print(__doc__.strip().splitlines()[0])
    print()
    for yes in (1, CLASS):
        result = run(yes)
        print(
            f"A class of {result['size']}, {yes} of whom said yes to AI,"
            f" the class's material by {result['class_model']}:"
        )
        for day, have in enumerate(result["days"], 1):
            shown = ", ".join(f"{what} {n}/{result['size']}" for what, n in sorted(have.items())) or "nothing"
            print(f"  after the server's look on day {day}: {shown}")
        for feature, (n, cost) in sorted(result["calls"].items()):
            print(f"  {feature}: {n} calls, at most {cost:.3f} $")
        each = result["total_cost"] / result["size"]
        print(
            f"  in all: {result['total_calls']} calls, at most {result['total_cost']:.3f} $"
            f" ({each:.4f} $ a student)"
        )
        print()
    # D270: the same class with the middle model writing the class's material, for comparison.
    for model in (ai.CARDS_MODEL, ai.CLASS_MODEL):
        result = run(1, class_model=model)
        week = result["total_cost"] / len(COURSES)
        month = week * COURSES_A_SEMESTER * WEEKS_A_MONTH
        print(
            f"With {model}: at most {result['total_cost']:.3f} $ for the class's two course-weeks,"
            f" {week:.3f} $ a course-week, whatever the class's size;"
            f" a month of a class of {COURSES_A_SEMESTER} courses at most {month:.2f} $"
        )
    # D360: a course's questions, each lecture's written once for the class, when somebody first plays on it.
    system = len(questions.prompt("", "English", "", "")[0])
    for model in (ai.CARDS_MODEL, ai.CLASS_MODEL):
        one = ai.cost(model, round((system + LECTURE) / CHARS_PER_TOKEN), questions.MAX_TOKENS)
        cap = ai.DEFAULT_MONTHLY_CAP
        print(
            f"The games' questions with {model}: at most {one:.3f} $ a lecture,"
            f" {LECTURES * one:.2f} $ a course of {LECTURES};"
            f" the month's cap, {cap:.0f} $ unless set, is {cap / one:.0f} lectures at least"
        )
    # D399: what a course's topics rest on, read once for the class: their names and three points of each.
    points = ["x" * threads.POINT_MOST] * threads.POINTS
    for many in (LECTURES, syllabus.MAX_TOPICS):
        asked = threads.prompt("Algebra 3", [{"title": "x" * 40, "points": points}] * many)
        one = ai.cost(ai.PLAN_MODEL, round(sum(map(len, asked)) / CHARS_PER_TOKEN), threads.MAX_TOKENS)
        print(
            f"What a course's {many} topics rest on with {ai.PLAN_MODEL}: at most {one:.4f} $, once a class"
        )


if __name__ == "__main__":
    main()
