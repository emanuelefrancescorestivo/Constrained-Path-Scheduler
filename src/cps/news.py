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

D311: `CHAPTERS` are the changes that make a season's story, each a colour, a few words and
real screens, to scroll on the What's new page and on /new, the same page for someone without
a plan, which a student sends to a chat. They are rewritten when there is a new story to tell,
with their pictures (`benchmarks/news_shots.mjs`); the entries stay.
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


@dataclass(frozen=True)
class Chapter:
    key: str  # its colour in style.css (`.ns-<key>`)
    title: str
    says: str
    small: str  # what keeps it honest: a limit, or who sees what
    pictures: tuple[tuple[str, str], ...]  # static/news/<language>/<name>.webp, and what it shows
    path: str = ""  # under /p/<token>, where to try it; "" for what only a new student meets
    button: str = ""


CHAPTERS_DAY = date(2026, 12, 25)  # the day the story was last written, its month on the page
CHAPTERS: tuple[Chapter, ...] = (
    Chapter(
        "plan",
        "Tick your exams, see your plan",
        "Drop in your timetable, or tap the half-days you are in class. Short study sessions fit into the "
        "gaps, never on top of a class. Gentle, normal or intense: you choose, and the week changes in "
        "front of you.",
        "",
        (("plan", "Your first plan, before you connect anything"),),
    ),
    # D352: what D344 brings to who begins after the lectures, in the weeks before the January exams.
    Chapter(
        "catch",
        "Skipped some lectures? Say which",
        "Tap what you missed, by its topic, or the last three, five or ten. You learn those first, with the "
        "lecture's own files, then the plan tests you on them as on the rest. If there is not time for "
        "everything before an exam, it says what stays out.",
        "",
        (("missed", "Tap what you never studied"),),
        "/missed",
        "Say what you skipped",
    ),
    # D326: the places of D320, alive on the page itself (`_news_window.html`), then the app's own screens.
    Chapter(
        "focus",
        "Study by the fire, or by the sea",
        "Pick a place and put the phone down. It moves, it has its own sound, and the longer you stay the "
        "more happens in it. A bell says when to rest, and the session leaves you a postcard.",
        "",
        (("focus", "Almost done, and it snows outside"), ("pause", "A pause says one way to rest")),
        "/focus",
        "Pick your place",
    ),
    Chapter(
        "games",
        "Your slides, as six games",
        "Connect Moodle once, whatever you study: what your lectures say becomes a quiz, pairs to match, "
        "true or false. Their graphs, and drawings with new numbers every time, are there to tap. With AI on "
        "you also get flashcards and formulas with a missing piece.",
        "AI is off until you turn it on. It can get things wrong: check its cards against the slides.",
        (
            ("figures", "A drawing on your lecture: tap the answer"),
            ("words", "A definition, a word to find"),
            ("gap", "A formula with a gap"),
            ("quiz", "Ten questions, your misses first"),
        ),
        "/play",
        "Play a game",
    ),
    # D352: the gifts and the avatar's new things (D350, D351), under the tree with the rest.
    Chapter(
        "gifts",
        "Spark wraps you a surprise",
        "Finish your first focus session and a box waits for you, then after the third, then the sixth. In "
        "each there is something new for your avatar: a fox, a space helmet, the northern lights behind you.",
        "You always know when the next one comes. Nothing comes twice, and nothing is sold.",
        (("gift", "What was in the first one"), ("avatar", "Every choice, on your own face")),
        "/rewards#gifts",
        "See your gifts",
    ),
    Chapter(
        "look",
        "Dress it as you like",
        "Cherry blossom, the Riviera, tea fields, a warm café or snow for the day; for the night the "
        "northern lights, the deep sea, a neon beach or the stars. Take a pair in one tap, or let it "
        "surprise you at each opening.",
        "",
        (
            ("snow", "Snow, by day"),
            ("deepsea", "Deep sea, by night"),
            ("sakura", "Sakura"),
            ("neon", "Neon"),
        ),
        "/settings/look#looks",
        "Choose your look",
    ),
    Chapter(
        "memory",
        "Review it just before you forget",
        "After each self-test, tap how much came back. A neuron fires that much, and you see the day your "
        "memory holds until. The next review is planned from there, and each course shows where you would "
        "be on exam day.",
        "A memory model's estimate, not a promise.",
        (("session", "How long it holds now"), ("path", "Your path to the exam")),
        "/courses",
        "See your path to an exam",
    ),
    Chapter(
        "calendar",
        "It bends when your week does",
        "Drag a session, stretch it, take a day off: the plan moves the rest. Link Google, Apple or Outlook "
        "Calendar and nothing lands on your real life. Only the times are kept, never what they are.",
        "",
        (("week", "Classes, sessions and deadlines together"),),
        "/week",
        "Open the calendar",
    ),
    Chapter(
        "friends",
        "One link, and your class is in",
        "Send it to the group chat: whoever opens it finds your courses and their topics already there. Then "
        "see what your friends studied, cheer them on, play the week's league, or drop a focus room's link "
        "and study together live.",
        "You choose what you share, and who sees it.",
        (("league", "The week's league"), ("feed", "Friends and Spark in your feed")),
        "/courses#class",
        "Invite your class",
    ),
)


# D313 (the owner: "can we make the update page Christmas-themed?"): every year from the first of
# December to Epiphany the story comes as a gift to open; then the page is itself again.
GIFT_FROM, GIFT_TO = (12, 1), (1, 6)


def is_gift(day: date) -> bool:
    return (day.month, day.day) >= GIFT_FROM or (day.month, day.day) <= GIFT_TO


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
    Entry(
        19,
        date(2026, 12, 24),
        "Your class starts with the topics in",
        "A classmate who opens your class link finds each course's topics already in their plan, with "
        "nothing to tick.",
        "/courses#class",
        "Invite your class",
    ),
    Entry(
        20,
        date(2026, 12, 24),
        "Play your own lecture",
        "Choose a course, then one of its lectures: its own graphs, and drawings of what it is about. Its "
        "definitions and theorems, each with a word to find, are in Fill the gap. The app finds them on your "
        "Moodle by itself.",
        "/play/figures",
        "Choose a lecture",
    ),
    Entry(
        21,
        date(2026, 12, 24),
        "Every screen at once",
        "The app keeps today's screens on your phone and brings them up to date behind you: a tap no longer "
        "waits for the network.",
        "",
        "Open Today",
    ),
    Entry(
        22,
        date(2026, 12, 24),
        "Pauses when you want them",
        "Stop the clock, add ten minutes, or choose the rhythm: 25 and 5, 50 and 10, or none. Each pause "
        "says one way to rest, and what a study found about it.",
        "/focus",
        "Start a session",
    ),
    Entry(
        23,
        date(2026, 12, 24),
        "Study by the sea",
        "Or by the fire, in the rain, in a library at night: seven places that move, each with its sound. "
        "Finish, and one leaves you its postcard.",
        "/focus",
        "Pick your place",
    ),
    Entry(
        24,
        date(2026, 12, 24),
        "Focus and your to-do, a tap away",
        "Focus is in the middle of the bar, on every page, and your to-do is always on Today: write a line, "
        "tick another. You opens on your numbers, with all you did beside them. Community counts what is new "
        "for you, and your courses are the book at the top.",
        "",
        "Open Today",
    ),
)


def sentences() -> set[str]:
    """Every entry's and chapter's words, for the translation test: they are kept here and
    translated where they are shown."""
    entries = {words for e in ENTRIES for words in (e.title, e.says, e.button)}
    story = {words for c in CHAPTERS for words in (c.title, c.says, c.small, c.button) if words}
    return entries | story | {shows for c in CHAPTERS for _name, shows in c.pictures}
