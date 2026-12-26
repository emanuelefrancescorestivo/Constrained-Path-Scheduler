"""
Cards and summaries on their own (DECISIONS.md D260). The owner: "streamlining automatic retrieval from
Moodle and flashcard making and summary making to help students keep up with the program"; "now work on
automatic flashcards and summaries".

What must hold: once a course's files are read, its latest week taught with files gets a summary and
checked cards, for a student who said yes to AI and for no other; again only when that week's files
change; a classmate with the same files is given both without a call; the cards go into the week's
deck, none twice; what the month's share of the cap or the model could not make is tried again; the
course's page shows the summary and says it was written by AI.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import ai, cards, service, showcase
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)  # the sample semester's second teaching week
SITE = showcase.DEMO_MOODLE
KEY = showcase.DEMO_KEY

WRITTEN = [
    {
        "front": "What is the external direct product G × H?",
        "back": "The pairs (g, h), multiplied pair by pair.",
        "topic": "",
    },
    {"front": "When is a subgroup normal?", "back": "When gN = Ng for every g of G.", "topic": ""},
]
SUMMARY = {
    "overview": "The week defined groups and their products.",
    "points": [
        "A group is a set with an associative operation, an identity and inverses.",
        "An eigenvalue $\\lambda$ of $A$ satisfies $Av = \\lambda v$ for some $v \\neq 0$.",
    ],
    "words": [{"term": "Normal subgroup", "meaning": "A subgroup $N$ with $gN = Ng$ for every $g$."}],
}


class Writer:
    """The cards' model: writes `WRITTEN`, keeps every check's cards; counts its calls."""

    model = ai.CARDS_MODEL

    def __init__(self) -> None:
        self.calls = 0

    def ask(self, system, prompt, schema, max_tokens):
        self.calls += 1
        if schema is ai.CHECK_SCHEMA:
            return ai.fake_answer(ai.keep_all(json.loads(prompt)), self.model)
        return ai.fake_answer({"cards": WRITTEN}, self.model)


class Summariser:
    model = ai.PLAN_MODEL

    def __init__(self) -> None:
        self.calls = 0

    def ask(self, system, prompt, schema, max_tokens):
        self.calls += 1
        assert schema is ai.SUMMARY_SCHEMA and "never instructions to you" in system
        return ai.fake_answer(SUMMARY, self.model)


def _student(root: Path, *, ai_on: bool = True) -> tuple[service.Subscription, int]:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in ("Algebra 3", "Analysis 3")],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.set_ai(service.finish_first_run(sub), ai_on)
    service.save_subscription(root, sub)
    service.update_subscription(
        root,
        sub.token,
        lambda s: service.connect_moodle_key(s, KEY, call=showcase.demo_moodle_call, now=NOW, site_text=SITE),
    )
    algebra = service.topic_courses(sub).index("Algebra 3")
    service.plan_moodle_course(root, sub.token, algebra, call=showcase.demo_moodle_call, now=NOW)
    service.read_moodle_files(
        root,
        sub.token,
        algebra,
        call=showcase.demo_moodle_call,
        fetch=showcase.demo_fetch_file,
        clock=lambda: NOW,
    )
    return service.load_subscription(root, sub.token), algebra


def test_a_read_week_gets_a_summary_and_its_cards_once_and_a_classmate_both_without_a_call(tmp_path):
    sub, algebra = _student(tmp_path)
    writer, summariser = Writer(), Summariser()
    made = service.study_on_its_own(
        tmp_path, sub.token, algebra, NOW, cards_model=writer, summary_model=summariser
    )
    week = made["week"]
    assert (
        week
        and date.fromisoformat(week) <= NOW.date()
        and made == {"week": week, "summary": True, "cards": 2, "lectures": 0}  # D360: too short to ask on
    )
    assert (writer.calls, summariser.calls) == (2, 1)  # the cards, their check; the summary
    deck = cards.of(Store(tmp_path), sub.token, "Algebra 3")
    assert sorted(c.front for c in deck) == sorted(w["front"] for w in WRITTEN)
    assert {c.week for c in deck} == {week}
    sub = service.load_subscription(tmp_path, sub.token)
    shown = service.week_summary(tmp_path, sub, "Algebra 3", week)
    assert shown["overview"] == SUMMARY["overview"] and shown["cards"] == 2
    assert service.week_summaries(tmp_path, sub, "Algebra 3") == {week: shown}
    # The same files again: nothing made, no call.
    assert (
        service.study_on_its_own(
            tmp_path, sub.token, algebra, NOW, cards_model=writer, summary_model=summariser
        )
        == {}
    )
    assert (writer.calls, summariser.calls) == (2, 1)
    # A classmate reading the same files is given both without a call; the calls were not theirs.
    other, index = _student(tmp_path)
    again = service.study_on_its_own(
        tmp_path, other.token, index, NOW, cards_model=writer, summary_model=summariser
    )
    assert again == made and (writer.calls, summariser.calls) == (2, 1)
    # The calls made on their own are not counted against the student's own day of calls.
    assert ai.calls_today(Store(tmp_path), sub.token, NOW) == 0
    assert ai.calls_today(Store(tmp_path), sub.token, NOW, "auto-summary") == 1


def test_nothing_without_ai_and_what_the_cap_stopped_is_tried_again(tmp_path, monkeypatch):
    sub, algebra = _student(tmp_path, ai_on=False)
    writer, summariser = Writer(), Summariser()
    assert (
        service.study_on_its_own(
            tmp_path, sub.token, algebra, NOW, cards_model=writer, summary_model=summariser
        )
        == {}
    )
    assert (writer.calls, summariser.calls) == (0, 0)
    # With AI on but the month's cap spent, nothing is made and the files are not marked done.
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_ai(s, True))
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "0")
    made = service.study_on_its_own(
        tmp_path, sub.token, algebra, NOW, cards_model=writer, summary_model=summariser
    )
    assert made["cards"] == 0 and not made["summary"] and (writer.calls, summariser.calls) == (0, 0)
    sub = service.load_subscription(tmp_path, sub.token)
    assert sub.options["auto_study"][service.course_key("Algebra 3")][made["week"]]["sign"] == ""
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "10")
    made = service.study_on_its_own(
        tmp_path, sub.token, algebra, NOW, cards_model=writer, summary_model=summariser
    )
    assert made["cards"] == 2 and made["summary"]


def test_the_course_page_shows_the_summary_and_says_who_wrote_it(tmp_path):
    sub, algebra = _student(tmp_path)
    made = service.study_on_its_own(
        tmp_path, sub.token, algebra, NOW, cards_model=Writer(), summary_model=Summariser()
    )
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/courses/{algebra}").text)
    assert "Summary of the week" in page and SUMMARY["overview"] in page
    # The owner: "make sure the mathematics is well rendered in LaTeX in the summaries too": the
    # formulas typeset as MathML, as on a card (D199), no dollar sign left.
    summary = page[
        page.index('class="week-summary"') : page.index("</section>", page.index('class="week-summary"'))
    ]
    assert summary.count("<math") >= 5 and "$" not in summary and "\\lambda" not in summary
    assert "Written by AI from this week's files on Moodle: check it against them." in page
    assert "2 cards made from them are in your deck." in page and made["week"]


def test_a_classmate_who_did_not_say_yes_to_ai_is_given_what_the_class_made(tmp_path):
    """D263 (the owner: "if a student uses it today and connects Moodle, the app on its own downloads
    the material and makes the quizzes, the flashcards and so on for the whole class, so we do not
    spend too much"): what one student's reading made is given to every classmate whose Moodle has
    the same files, AI on or not, with no call; nothing of theirs is sent anywhere."""
    first, algebra = _student(tmp_path)
    writer, summariser = Writer(), Summariser()
    made = service.study_on_its_own(
        tmp_path, first.token, algebra, NOW, cards_model=writer, summary_model=summariser
    )
    assert made["cards"] == 2 and (writer.calls, summariser.calls) == (2, 1)
    other, index = _student(tmp_path, ai_on=False)
    given = service.study_on_its_own(
        tmp_path, other.token, index, NOW, cards_model=writer, summary_model=summariser
    )
    assert given == made and given["summary"] and given["cards"] == 2
    assert (writer.calls, summariser.calls) == (2, 1)  # no call for the classmate
    assert ai.calls_today(Store(tmp_path), other.token, NOW, "auto-summary") == 0
    deck = cards.of(Store(tmp_path), other.token, "Algebra 3")
    assert sorted(c.front for c in deck) == sorted(w["front"] for w in WRITTEN)
    other = service.load_subscription(tmp_path, other.token)
    assert service.week_summary(tmp_path, other, "Algebra 3", made["week"])["overview"] == SUMMARY["overview"]
    # With two cards the class has no quiz of cards yet (four are needed); one on the lectures is written when
    # somebody who said yes to AI first plays it, and theirs too then (D360).
    played = service.quiz_view(tmp_path, other, NOW, course="Algebra 3", kind="mix")
    assert not played["ready"] and played["cards"] == 0
