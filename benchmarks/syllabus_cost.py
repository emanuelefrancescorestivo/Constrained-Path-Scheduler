"""
What reading a syllabus with a model would cost (docs/CURRICULUM.md §3a),
flashcards made from notes by the model at most (DECISIONS.md D84), flashcards
from a whole course's materials (D101) and from one file picked on Moodle, for a
month of the pilot (D247, D248), and an answer of Spark's (D374).

Nothing is called: this multiplies documented token counts by the price list the
app already keeps (`cps.ai.PRICES`, Anthropic's list as cached on 2026-10-06 and
checked against https://platform.claude.com/docs/en/about-claude/pricing on
2026-10-21). The token counts come from Anthropic's documentation, read on
2026-10-21:

- PDF support (build-with-claude/pdf-support): "Each page typically uses
  1,500-3,000 tokens per page depending on content density", and "because each
  page is converted into an image, the same image-based cost calculations are
  applied".
- Vision (build-with-claude/vision): an image costs at most 4,784 visual tokens on
  Claude 4.7 and later models (the high-resolution tier). The size at which a PDF
  page is drawn is not documented, so the PDF route below is an upper bound.
- Pricing: the Batch API is half price on input and output.

The instructions' allowance and the answer's cap are this project's choices, not
measurements; the answer cap is billed in full, as `cps.ai` already counts the
worst case against the monthly cap before a call.

    python benchmarks/syllabus_cost.py

No model answer has been measured: what a syllabus really costs, and how well
each model reads one, wait for real syllabi (CURRICULUM.md §3a).

For a course's materials (D101) the token count of a character is not documented;
two to four characters a token is this project's assumption (dense formulas near
two, prose near four), shown as a range, beside the worst case the cap reserves.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps import (  # noqa: E402
    ai,
    briefs,
    cardmaker,
    explaining,
    mockexam,
    questions,
    service,
    sparktalk,
    studyplan,
    tips,
)
from cps.console import ensure_utf8_output  # noqa: E402

TEXT_PER_PAGE = (1_500, 3_000)  # documented range, text of one PDF page
IMAGE_PER_PAGE = 4_784  # documented ceiling, one page as an image
INSTRUCTIONS = 2_000  # tokens: the instructions and the answer's schema (a choice)
ANSWER = 4_000  # max_tokens: thinking and up to about 40 topics (a choice)
PAGES = (2, 5, 10)
COURSES_A_SEMESTER = 6  # a full-time semester of 30 ECTS in 5-ECTS courses (an example)
SPARK_LINE = 600  # tokens back to one line: a few sentences, and low-effort thinking (a choice)
CHARS_PER_TOKEN = (2.0, 4.0)  # an assumption, not a documented figure (see above)
# D248: the owner's launch, 2026-12-11 ("19+50 students"), taken as two classes with no course
# in common; the files a course puts on Moodle a week are an assumption, not a measure.
PILOT_CLASSES = (19, 50)
FILES_A_WEEK = 3
WEEKS_A_MONTH = 52 / 12


def cost(model: str, input_tokens: int, batch: bool = False) -> float:
    """US dollars for one call that uses its whole answer cap."""
    dollars = ai.cost(model, input_tokens, ANSWER)
    return dollars / 2 if batch else dollars


def routes(pages: int) -> dict[str, tuple[int, int]]:
    """Input tokens, lowest and highest, of each way of giving the model a syllabus."""
    low, high = (INSTRUCTIONS + pages * t for t in TEXT_PER_PAGE)
    return {
        "text (pasted)": (low, high),
        "PDF (at most)": (INSTRUCTIONS + pages * (TEXT_PER_PAGE[1] + IMAGE_PER_PAGE),) * 2,
    }


def table() -> list[tuple[str, int, str, float, float]]:
    rows = []
    for model in ai.PRICES:
        for pages in PAGES:
            for route, (low, high) in routes(pages).items():
                rows.append((model, pages, route, cost(model, low), cost(model, high)))
    return rows


def main() -> None:
    ensure_utf8_output()
    print("One syllabus, one call, the answer cap billed in full (US dollars)\n")
    print(f"{'model':<20}{'pages':>6}  {'route':<15}{'lowest':>9}{'highest':>9}")
    for model, pages, route, low, high in table():
        print(f"{model:<20}{pages:>6}  {route:<15}{low:>9.4f}{high:>9.4f}")
    print("\nThe Batch API halves each figure.")
    print(f"\nWith the default monthly cap ({ai.DEFAULT_MONTHLY_CAP:.0f} USD), 10-page PDFs, at most:")
    worst = routes(10)["PDF (at most)"][1]
    for model in ai.PRICES:
        each = cost(model, worst)
        semester = COURSES_A_SEMESTER * each
        print(
            f"  {model:<20} {each:.4f} USD each: {int(ai.DEFAULT_MONTHLY_CAP // each)} syllabi a month;"
            f" a class's {COURSES_A_SEMESTER} courses, read once and shared, {semester:.2f} USD"
        )
    cards()
    materials()
    file_cards()
    coach()
    explanations()
    study_plan()
    assignments()
    mock_exams()


def materials_cost(model: str) -> tuple[float, float, float]:
    """A course's materials at their cut (D101): the lowest and highest estimate, at
    `CHARS_PER_TOKEN`, with the answer's whole cap; and the worst case the app counts
    against the monthly cap before the call (every byte a token)."""
    topics = [(f"t{n}", "x" * 60) for n in range(1, 25)]
    system, prompt = ai.materials_prompt(
        "x" * service.MATERIALS_MOST, "English", "x" * 80, topics, only_topics=False
    )
    chars = len(system + prompt)
    low, high = (
        ai.cost(model, round(chars / per), ai.MATERIALS_MAX_TOKENS) for per in reversed(CHARS_PER_TOKEN)
    )
    return low, high, ai.cost(model, len((system + prompt).encode()), ai.MATERIALS_MAX_TOKENS)


def materials() -> None:
    print(
        f"\nFlashcards from a course's materials (D101), one call of {service.MATERIALS_MOST:,} characters"
        f" and up to {ai.MATERIALS_CARDS} cards (US dollars):"
    )
    print(f"  {'model':<20}{'lowest':>9}{'highest':>9}{'cap reserves':>14}")
    for model in ai.PRICES:
        low, high, worst = materials_cost(model)
        mark = "  (the cards' model)" if model == ai.CARDS_MODEL else ""
        print(f"  {model:<20}{low:>9.4f}{high:>9.4f}{worst:>14.4f}{mark}")


def file_cards_cost(model: str) -> tuple[float, float]:
    """D247, D248: flashcards from one file picked on Moodle, at its cut
    (`studyplan.TEXT_PER_FILE`), with a course's twelve weekly topics, written and then checked
    with up to `ai.MATERIALS_CARDS` cards at their longest: the lowest and highest estimate at
    `CHARS_PER_TOKEN`, each answer's whole cap billed."""
    text = "x" * studyplan.TEXT_PER_FILE
    topics = [(f"t{n}", "x" * 60) for n in range(1, 13)]
    system, prompt = ai.materials_prompt(text, "English", "x" * 80, topics, only_topics=False)
    cards = [("q" * cardmaker.FRONT_MOST, "a" * cardmaker.BACK_MOST)] * ai.MATERIALS_CARDS
    check_system, check_prompt = ai.check_prompt(text, cards, "English")
    write, check = len(system + prompt), len(check_system + check_prompt)
    low, high = (
        ai.cost(model, round(write / per), ai.MATERIALS_MAX_TOKENS)
        + ai.cost(model, round(check / per), ai.CHECK_MAX_TOKENS)
        for per in reversed(CHARS_PER_TOKEN)
    )
    return low, high


def file_cards() -> None:
    print(
        f"\nFlashcards from one file picked on Moodle (D247), its first {studyplan.TEXT_PER_FILE:,}"
        f" characters, written and checked, up to {ai.MATERIALS_CARDS} cards (US dollars):"
    )
    print(f"  {'model':<20}{'lowest':>9}{'highest':>9}")
    for model in ai.PRICES:
        low, high = file_cards_cost(model)
        mark = (
            "  (the cards' model)"
            if model == ai.CARDS_MODEL
            else "  (with premium)"
            if model == ai.CARDS_PREMIUM_MODEL
            else ""
        )
        print(f"  {model:<20}{low:>9.4f}{high:>9.4f}{mark}")
    students = sum(PILOT_CLASSES)
    files = COURSES_A_SEMESTER * FILES_A_WEEK * WEEKS_A_MONTH  # a class's new files a month
    print(
        f"\nA month of the pilot (D248): {' and '.join(map(str, PILOT_CLASSES))} students in"
        f" {len(PILOT_CLASSES)} classes of {COURSES_A_SEMESTER} courses, {FILES_A_WEEK} new files a"
        f" course a week, cards made from every file by every student (the most use), at the highest"
        f" estimate (US dollars):"
    )
    print(f"  {'model':<20}{'each student pays':>19}{'once a class':>14}")
    for model in ai.PRICES:
        _low, high = file_cards_cost(model)
        alone, shared = students * files * high, len(PILOT_CLASSES) * files * high
        print(f"  {model:<20}{alone:>19.2f}{shared:>14.2f}")


def cards_worst(model: str) -> float:
    """Flashcards from notes by the model (D84), as the app counts a call against the
    monthly cap before making it: a full box of notes, every byte a token, and the
    answer's whole cap."""
    system, prompt = ai.cards_prompt("x" * cardmaker.MAX_TEXT, "English", "x" * 80)
    return ai.cost(model, len((system + prompt).encode()), ai.CARDS_MAX_TOKENS)


def check_worst(model: str) -> float:
    """D138: the check of the cards written, at most: the same notes, every card at the
    flashcards' longest, and the check's whole answer."""
    notes = "x" * cardmaker.MAX_TEXT
    cards = [("q" * cardmaker.FRONT_MOST, "a" * cardmaker.BACK_MOST)] * ai.CARDS_MOST
    system, prompt = ai.check_prompt(notes, cards, "English")
    return ai.cost(model, len((system + prompt).encode()), ai.CHECK_MAX_TOKENS)


def cards() -> None:
    print(
        f"\nFlashcards from notes (D84), one call at most"
        f" ({cardmaker.MAX_TEXT:,} characters, counted as the cap does):"
    )
    for model in ai.PRICES:
        each = cards_worst(model)
        print(
            f"  {model:<20} {each:.4f} USD; {int(ai.DEFAULT_MONTHLY_CAP // each)} calls under the monthly cap"
        )
    print(
        f"\nFlashcards from a file of notes, written and then checked (D138), at most, {ai.CARDS_MOST} cards:"
    )
    for model in ai.PRICES:
        both = cards_worst(model) + check_worst(model)
        print(
            f"  {model:<20} {both:.4f} USD; {int(ai.DEFAULT_MONTHLY_CAP // both)} files under the monthly cap"
        )


def spark_says(most: bool) -> int:
    """The characters sent with a message to Spark (D374): what everyone's is told, the acts it knows, the
    plan's facts at their most; and at its longest (`most`) the materials' whole share and a conversation
    of twelve long turns, else one message of 100 characters on nothing in particular."""
    library = [{"key": t.key, "advice": t.advice, "why": t.why, "limits": t.limits} for t in tips.TIPS]
    context = {
        "today": "2026-10-01 (Thursday)",
        "exams": [
            {"course": "x" * 40, "date": "2027-01-26", "days_left": 117}
            for _ in range(service.COACH_PLAN_EXAMS)
        ],
        "weakest_topics": [
            {"course": "x" * 40, "topic": "week of 05 Oct", "covers": ["x" * 60] * 4, "recall_now": "70 %"}
            for _ in range(service.COACH_PLAN_TOPICS)
        ],
        "sessions": [
            {"id": "s10", "what": "x" * 60, "topics": ["x" * 60] * 4, "start": "x" * 26, "end": "09:30"}
            for _ in range(3 * service.SPARK_SESSIONS_DAYS)
        ],
        "keep_in_mind": ["x" * service.SPARK_KEEPS_LINE] * service.SPARK_KEEPS,
        "to_do": [
            {"what": "x" * 60, "by": "Wednesday 2026-10-07T18:00", "course": "x" * 40, "project": "x" * 40}
            for _ in range(service.SPARK_TODO)
        ],
        "projects": [
            {"name": "x" * 40, "course": "x" * 40, "by": "Wednesday 2026-10-07T18:00"}
            for _ in range(service.SPARK_PROJECTS)
        ],
        "materials": [{"course": "x" * 40, "title": "x" * 60, "text": "x" * service.SPARK_MATERIALS}] * most,
    }
    turns = [{"who": "me", "text": "x" * 100}]
    if most:
        turns = [
            {"who": "me", "text": "x" * sparktalk.SAY_MOST}
            if n % 2
            else {"who": "spark", "text": "x" * sparktalk.TURN_MOST}
            for n in range(sparktalk.TURNS_MOST)
        ]
    told = [sparktalk.rules(library), sparktalk.messages(turns, context), list(sparktalk.TOOLS)]
    return len(json.dumps(told, ensure_ascii=False))


def spark_cost(model: str, chars: int, tokens: int) -> tuple[float, float]:
    """An answer of Spark's: the lowest and the highest estimate at `CHARS_PER_TOKEN`."""
    low, high = (ai.cost(model, round(chars / per), tokens) for per in reversed(CHARS_PER_TOKEN))
    return low, high


def coach() -> None:
    longest, plain = spark_says(True), spark_says(False)
    print(
        f"\nAn answer of Spark's (D374), US dollars, nothing kept between calls: at its longest ({longest:,}"
        f" characters sent, {sparktalk.TALK_MAX_TOKENS:,} tokens back), and to one line about no file"
        f" ({plain:,} sent, {SPARK_LINE:,} back, a choice):"
    )
    print(f"  {'model':<20}{'lowest':>9}{'longest':>9}{'one line':>10}")
    for model in ai.PRICES:
        low, high = spark_cost(model, longest, sparktalk.TALK_MAX_TOKENS)
        line = spark_cost(model, plain, SPARK_LINE)[1]
        mark = "  (Spark's model)" if model == ai.COACH_MODEL else ""
        print(f"  {model:<20}{low:>9.4f}{high:>9.4f}{line:>10.4f}{mark}")
    high = spark_cost(ai.COACH_MODEL, longest, sparktalk.TALK_MAX_TOKENS)[1]
    line = spark_cost(ai.COACH_MODEL, plain, SPARK_LINE)[1]
    month = 30 * service.COACH_FREE_A_DAY
    print(
        f"  Under the {ai.DEFAULT_MONTHLY_CAP:.0f} USD monthly cap: {int(ai.DEFAULT_MONTHLY_CAP // high):,}"
        f" of the longest answers, {int(ai.DEFAULT_MONTHLY_CAP // line):,} to a line; students who take all"
        f" {service.COACH_FREE_A_DAY} answers every day of a month at their longest:"
        f" {int(ai.DEFAULT_MONTHLY_CAP // (high * month))}."
    )


def explained_cost(model: str, files: int) -> float:
    """A session explained to Spark at its end (D424): the explanation at its longest, `files` characters of
    that week's files, the answer's whole cap, at the highest estimate."""
    materials = [{"title": "x" * 60, "text": "x" * files}] if files else []
    system, prompt = explaining.prompt("x" * 40, "x" * 80, "x" * explaining.TEXT_MOST, materials, "English")
    return ai.cost(model, round(len(system + prompt) / min(CHARS_PER_TOKEN)), explaining.MAX_TOKENS)


def explanations() -> None:
    most = service.SPARK_MATERIALS
    print(
        f"\nA session explained to Spark (D424), at most (US dollars): beside {most:,} characters, or none:"
    )
    for model in ai.PRICES:
        mark = "  (Spark's model)" if model == ai.COACH_MODEL else ""
        print(f"  {model:<20}{explained_cost(model, most):>9.4f}{explained_cost(model, 0):>9.4f}{mark}")


def study_plan_cost(model: str) -> tuple[float, float, float]:
    """D208: a course's study plan from its files on Moodle, at its cut
    (`studyplan.TEXT_MOST` characters over twelve weeks of files): the lowest and highest
    estimate at `CHARS_PER_TOKEN`, with the answer's whole cap; and the worst case the
    app counts against the monthly cap before the call (every byte a token)."""
    each = studyplan.TEXT_MOST // 36
    weeks = [
        {"week": n, "files": [{"title": "x" * 40, "kind": "reading", "text": "x" * each}] * 3}
        for n in range(1, 13)
    ]
    system, prompt = ai.plan_prompt("x" * 80, "English", weeks, [])
    chars = len(system + prompt)
    low, high = (ai.cost(model, round(chars / per), ai.PLAN_MAX_TOKENS) for per in reversed(CHARS_PER_TOKEN))
    return low, high, ai.cost(model, len((system + prompt).encode()), ai.PLAN_MAX_TOKENS)


def brief_cost(model: str) -> tuple[float, float, float]:
    """An assignment read for a project's page (D385), at its longest: the lowest and the highest estimate,
    with the answer's whole cap; and what the app counts against the cap before the call."""
    system, prompt = briefs.prompt("x" * briefs.TEXT_MOST, "x" * 80, "English", date(2026, 12, 30))
    chars, most = len(system + prompt), briefs.MAX_TOKENS
    low, high = (ai.cost(model, round(chars / per), most) for per in reversed(CHARS_PER_TOKEN))
    return low, high, ai.cost(model, len((system + prompt).encode()), most)


def assignments() -> None:
    print(
        f"\nAn assignment read for a project's page (D385), one call of up to {briefs.TEXT_MOST:,} characters"
        f" and {briefs.MAX_TOKENS:,} tokens back (US dollars):"
    )
    print(f"  {'model':<20}{'lowest':>9}{'highest':>9}{'cap reserves':>14}")
    for model in ai.PRICES:
        low, high, worst = brief_cost(model)
        mark = "  (the one that reads them)" if model == ai.PLAN_MODEL else ""
        print(f"  {model:<20}{low:>9.4f}{high:>9.4f}{worst:>14.4f}{mark}")


def open_cost(model: str) -> float:
    """The open questions of one lecture for mock exams (D387), at its longest and at the highest estimate."""
    system, prompt = mockexam.prompt("x" * questions.PART_MOST, "English", "x" * 40, "x" * 60)
    return ai.cost(model, round(len(system + prompt) / min(CHARS_PER_TOKEN)), mockexam.MAX_TOKENS)


def mock_check_cost(model: str, minutes: int) -> float:
    """Claude's look at the answers of a paper: a page of 2,000 characters for each ten minutes (a choice),
    every question with its points at their longest, and the answer's whole cap."""
    asked = [
        (
            {"id": "o" * 11, "question": "x" * 500, "points": [{"point": "x" * 160}] * mockexam.POINTS_MOST},
            "x" * 2000,
        )
    ] * min(mockexam.PAPER_MOST, minutes // 10)
    system, prompt = mockexam.check_prompt(asked, "English")
    return ai.cost(model, round(len(system + prompt) / min(CHARS_PER_TOKEN)), mockexam.CHECK_TOKENS)


def mock_exams() -> None:
    print("\nA mock exam (D387), at the highest estimate (US dollars):")
    print(
        f"  {'model':<20}{'a lecture written':>19}"
        + "".join(f"{f'{m} min checked':>16}" for m in mockexam.MINUTES)
    )
    for model in ai.PRICES:
        mark = "  (the one that does)" if model == ai.SPARE_MODEL else ""
        checks = "".join(f"{mock_check_cost(model, m):>16.4f}" for m in mockexam.MINUTES)
        print(f"  {model:<20}{open_cost(model):>19.4f}{checks}{mark}")
    lectures = 12
    once, each = lectures * open_cost(ai.SPARE_MODEL), mock_check_cost(ai.SPARE_MODEL, mockexam.MINUTES[-1])
    print(
        f"A course of {lectures} lectures costs {once:.3f} once for its whole class; then a paper costs "
        f"nothing, or {each:.4f} at most when Claude looks at it: {int(ai.DEFAULT_MONTHLY_CAP // each):,} "
        f"papers under the {ai.DEFAULT_MONTHLY_CAP:.0f} USD cap."
    )


def study_plan() -> None:
    print(
        f"\nA course's study plan from its files on Moodle (D208), one call of up to"
        f" {studyplan.TEXT_MOST:,} characters and {ai.PLAN_MAX_TOKENS:,} tokens back (US dollars):"
    )
    print(f"  {'model':<20}{'lowest':>9}{'highest':>9}{'cap reserves':>14}")
    for model in ai.PRICES:
        low, high, worst = study_plan_cost(model)
        mark = "  (the plan's model)" if model == ai.PLAN_MODEL else ""
        print(f"  {model:<20}{low:>9.4f}{high:>9.4f}{worst:>14.4f}{mark}")
    _low, high, worst = study_plan_cost(ai.PLAN_MODEL)
    print(
        f"  Six courses a student, at the highest estimate: {6 * high:.3f} USD;"
        f" the {ai.DEFAULT_MONTHLY_CAP:.0f} USD monthly cap pays for"
        f" {int(ai.DEFAULT_MONTHLY_CAP // high):,} courses"
        f" ({int(ai.DEFAULT_MONTHLY_CAP // worst):,} at the worst case it reserves)."
    )


if __name__ == "__main__":
    main()
