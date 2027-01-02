"""
The card of the day (DECISIONS.md D425): the trials there are, which one a day deals, and the decks they fill.

A covered card on Today, turned in a tap: a few minutes of what the plan asks already, in another way. Twelve
taken in a month complete its deck and bring the thirteenth, in gold. What makes it leave a student free is
here: twelve in thirty, so that a day without one spoils nothing; a deck of a month gone by can be finished
later; a card waits until midnight and is then only another card; nothing is bought, lost or given for
studying more than the plan. A day with nothing to study has no card.

Nothing here knows the store, the page or the plan: `service` says what a student can do today, and when a
trial was done.
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

OF_A_DECK = 12  # cards that complete a month's deck
LATELY = 3  # a trial is not dealt again within so many cards, while there are others
MONTHS_KEPT = 24  # decks a plan keeps
CLEAN_MINUTES = 25  # of a Focus without leaving it
BLANK_MINUTES = 3  # before a blank page
QUESTIONS = {"cold": 3, "faint": 5, "mix": 6, "sure": 5, "back": 4}  # of the trials that are a round
MIX_COURSES = 3


@dataclass(frozen=True)
class Trial:
    key: str
    name: str
    says: str
    minutes: int


TRIALS = {
    t.key: t
    for t in (
        Trial(
            "cold",
            "Cold start",
            "Three questions on a lecture you have not had yet. Getting them wrong is fine: you notice the "
            "answer when it comes.",
            2,
        ),
        Trial(
            "faint",
            "The faintest star",
            "The topic you remember least, by the model's estimate. Five questions, before it goes out.",
            3,
        ),
        Trial(
            "mix",
            "All mixed up",
            "Six questions from your courses, out of order. Harder, and that is the point.",
            3,
        ),
        Trial(
            "blank",
            "Blank page",
            "Close everything. Three minutes to write what you remember, then see what is missing.",
            5,
        ),
        Trial(
            "explain",
            "Explain it to Spark",
            "Study as if you had to explain it, for you do: at the end, a minute in your own words.",
            25,
        ),
        Trial(
            "sure",
            "Know it or think so?",
            "Five true or false, and you say whether you know or guess. What you were sure of and got wrong "
            "comes back in a week.",
            2,
        ),
        Trial(
            "clean",
            "Twenty-five, clean",
            "A Focus of twenty-five minutes with the phone face down, from start to end.",
            25,
        ),
        # The second of the two: for who has been away some days. Not one of those a day deals.
        Trial("back", "Here you are", "Four questions to pick up the thread, and a gift from Spark.", 3),
    )
}
DEALT = tuple(k for k in TRIALS if k != "back")
# The thirteenth card of each month from January: a constellation of its evening sky (`web/monthsky.py`).
SKIES = (
    "Orion",
    "The Twins",
    "The Lion",
    "The Big Dipper",
    "The Maiden",
    "The Northern Crown",
    "The Scorpion",
    "The Swan",
    "Pegasus",
    "Andromeda",
    "Perseus",
    "The Bull",
)


def dealt(possible: Collection[str], lately: Sequence[str], seed: str) -> str | None:
    """Which of today's possible trials the card is: one not dealt lately while there are others, drawn by the
    day and the plan, so that the same card turns on every device. None with nothing possible."""
    there = [k for k in DEALT if k in possible]
    if not there:
        return None
    least = min(LATELY, len(there) - 1)
    old = set([k for k in reversed(lately) if k in there][:least]) if least else set()
    left = [k for k in there if k not in old]
    return left[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(left)]


Months = Mapping[str, Sequence[Sequence[str]]]


def month_of(day: date) -> str:
    return f"{day:%Y-%m}"


def filling(months: Months, day: date) -> str:
    """The deck a card taken on `day` goes to: the month's; with that one complete, the latest left begun."""
    now = month_of(day)
    if len(months.get(now, ())) < OF_A_DECK:
        return now
    return max((m for m, cards in months.items() if m < now and 0 < len(cards) < OF_A_DECK), default=now)


def taken(months: Months, day: date, key: str) -> tuple[dict[str, list[list[str]]], str]:
    """The decks with a card more, and which one it went to. A complete one stays as it is."""
    out = {m: [list(c) for c in cards] for m, cards in months.items()}
    to = filling(months, day)
    deck = out.setdefault(to, [])
    if len(deck) < OF_A_DECK:
        deck.append([day.isoformat(), key])
    return dict(sorted(out.items())[-MONTHS_KEPT:]), to


def first_monday(
    since: date,
    until: date,
    teaching: Collection[date],
    exams: Collection[date],
    *,
    fresh: bool,
    always: bool,
) -> date | None:
    """The Monday from which a student has the card, of those from `since` to `until`: the first of a new
    semester, with classes in its week (`teaching`, the Mondays with some; `always` for a plan that has no
    timetable) and no exam in its two weeks. A semester is new when the plan began with it (`fresh`), or once
    an exam of the plan is behind."""
    day = since + timedelta(days=-since.weekday() % 7)
    while day <= until:
        ahead = any(day <= e < day + timedelta(days=14) for e in exams)
        begun = fresh or any(e < day for e in exams)
        if begun and not ahead and (always or day in teaching):
            return day
        day += timedelta(days=7)
    return None
