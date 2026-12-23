"""What's new (DECISIONS.md D286): the changes worth telling students about, as the owner
writes them, newest last.

Each entry is told once: on Today, as the day's one message (D97), until the student taps
"Got it" or opens the What's new page; and, to a student whose phone has reminders on and
who has not turned it off, as one notification for the newest entry, in the two days after
it goes live, never at night (`service.send_due_reminders`). A student who joined after an
entry's day is not told about it: to them it is how the app always was.

Rejected: telling every change (the CHANGELOG is for that; a student wants the few that
change what they can do); a model writing the entries from the CHANGELOG (an entry must say
only what is true, in words the owner chose, D229); an e-mail for each (most students gave
none, D94, and a mail for a feature is the kind people unsubscribe from).

To add one: append an `Entry` with the next number and the day it goes live, then its
words in `locales/{it,fr,es}.py` (`tests/test_i18n.py` asks for them). The path is under
the plan's address and must open a page of the plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Entry:
    number: int  # its order: a student has seen every entry up to the number they last saw
    day: date  # the day it went live; a student who joined after it is not told
    title: str
    says: str
    path: str  # under /p/<token>
    button: str


ENTRIES: tuple[Entry, ...] = (
    Entry(
        1,
        date(2026, 12, 17),
        "Move today's session",
        "A session planned for today can be moved later in the day, even once its time has come, "
        "as long as you have not said how it went.",
        "/week",
        "Open the calendar",
    ),
    Entry(
        2,
        date(2026, 12, 17),
        "Your friends' feed on Today",
        "The sessions your friends finished, their records and their badges, with cheers and comments, "
        "right under your next step.",
        "/community",
        "Find people to follow",
    ),
    Entry(
        3,
        date(2026, 12, 17),
        "Badges and flashcards in the feed",
        "A badge you earn and a day of flashcards reviewed go to your followers' feed, if you share your "
        "sessions with them.",
        "/rewards",
        "See your badges",
    ),
    Entry(
        4,
        date(2026, 12, 17),
        "A smoother avatar",
        "Your avatar is drawn in smooth curves now, and Surprise me tries a new look in one tap.",
        "/avatar",
        "Try Surprise me",
    ),
    Entry(
        5,
        date(2026, 12, 17),
        "Invite your class",
        "Send your class link to the group chat: a classmate who opens it starts with your courses and "
        "their topics, without typing them.",
        "/courses#class",
        "Invite your class",
    ),
    Entry(
        6,
        date(2026, 12, 23),
        "A calendar that feels like your phone's",
        "Swipe for the next days, tap an empty hour and tap again to add, hold a session to drag it, "
        "pinch with two fingers to make the hours taller.",
        "/week",
        "Open the calendar",
    ),
    Entry(
        7,
        date(2026, 12, 23),
        "Quiz a single week",
        "Play the whole course or one week of it. A wrong answer waits for you to read why, and what you "
        "missed comes back first next round.",
        "/play/quiz",
        "Play a quiz",
    ),
    Entry(
        8,
        date(2026, 12, 23),
        "Spark tells you more",
        "When a friend studies, someone reacts or asks to follow you, your streak is about to end, or new "
        "material is ready. Each kind can be turned off, and never at night.",
        "/settings/phone#nudges",
        "Choose what you hear",
    ),
    Entry(
        9,
        date(2026, 12, 23),
        "The Star look",
        "Blue gradients and stars, by day and by night, and a session's page that shows why now, as the "
        "memory model sees it.",
        "/settings/look#themes",
        "Try the Star look",
    ),
    Entry(
        10,
        date(2026, 12, 23),
        "Spark in your feed",
        "A tip with its evidence, this week's note, and now and then: how is a course going? Your answer "
        "leads to what helps, and only you see it.",
        "/tips",
        "All the tips",
    ),
    Entry(
        11,
        date(2026, 12, 23),
        "See what friends earned",
        "Tap a session's rewards to see each one and that day's badges, then aim for the same. And invite "
        "the people you follow into your groups in one tap.",
        "/groups",
        "Your groups",
    ),
    Entry(
        12,
        date(2026, 12, 23),
        "Flashcards from your phone",
        "Keys that write formulas, a preview of how the card will look, and a photo on the question or the "
        "answer: a graph from the lecture, a page of notes.",
        "/cards#c-front",
        "Make a card",
    ),
    Entry(
        13,
        date(2026, 12, 23),
        "A calendar that bends",
        "Pull a session's lower edge to make it longer or shorter, see holidays and deadlines in a row above "
        "the hours, and change lunch, your trip or your day right there.",
        "/week",
        "Open the calendar",
    ),
    Entry(
        14,
        date(2026, 12, 23),
        "Tasks that come back",
        "A problem sheet every week, planned again by itself; a reminder before anything is due; its steps "
        "written with it.",
        "/tasks",
        "Your tasks",
    ),
    Entry(
        15,
        date(2026, 12, 23),
        "Your own calendar counts",
        "Link Google, Apple or Outlook Calendar: when you are busy there, nothing is planned here. Only the "
        "times are read, never what they are.",
        "/connections#cx-calendar",
        "Link your calendar",
    ),
    Entry(
        16,
        date(2026, 12, 23),
        "Answers that light up",
        "Say how a self-test went and a neuron fires as much as you recalled, then sends its spark to the "
        "day your memory reaches.",
        "/week",
        "Open the calendar",
    ),
    Entry(
        17,
        date(2026, 12, 23),
        "A game for formulas",
        "A formula from your cards with a piece missing: choose it among four, or type it with the formula "
        "keys, written your way.",
        "/play/gap",
        "Fill the gap",
    ),
    Entry(
        18,
        date(2026, 12, 23),
        "Your lectures' figures, as a game",
        "Hidden words, titles to match: a game made of the graphs and diagrams in your own courses' PDFs. "
        "Yours alone, and your classmates' with the same file.",
        "/play/figures",
        "Play with figures",
    ),
)


def sentences() -> set[str]:
    """Every entry's words, for the translation test: they are kept here and translated
    where they are shown."""
    return {words for e in ENTRIES for words in (e.title, e.says, e.button)}
