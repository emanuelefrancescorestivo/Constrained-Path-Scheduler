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
    hour: int = 0  # no notification of it before this hour of its day, by the student's clock (D400)
    greets: bool = False  # its notification says the title alone, not "What's new: …" (D400)
    quiet: bool = False  # told on Today and on the page, by no notification: one went out for the same story


@dataclass(frozen=True)
class Chapter:
    key: str  # its place on the page (`_news_story.html`) and its colours (news.css, `.ns-<key>`)
    title: str
    says: str
    small: str  # what keeps it honest: a limit, or who sees what
    pictures: tuple[tuple[str, str], ...]  # static/news/<language>/<name>.webp, and what it shows
    path: str = ""  # under /p/<token>, where to try it; "" for what only a new student meets
    button: str = ""


@dataclass(frozen=True)
class Screen:
    """One page of the app as it was and as it is: static/news/<language>/was-<key>.webp and is-<key>.webp."""

    key: str
    name: str
    says: str
    path: str  # under /p/<token>


# D400: the look changed page by page for three weeks. The story opens on the same made-up student's pages in
# the version of the app's first week online (merge 55e8760) and in today's (`benchmarks/news_shots.mjs`).
WAS = date(2026, 12, 11)
SCREENS: tuple[Screen, ...] = (
    Screen("today", "Today", "Your next step, on a pane that gives under your finger.", ""),
    Screen(
        "map",
        "Your map",
        "It was a galaxy. Now it is the chart of your semester: a ring is a week, a star is a topic.",
        "/sky",
    ),
    Screen(
        "course",
        "A course",
        "It was a list of weeks. Now its topics are a constellation, and it says which one to start from.",
        "/courses",
    ),
    Screen(
        "you",
        "You",
        "It was a menu. Now it opens on where you are: your level, your league, your sky.",
        "/you",
    ),
    Screen(
        "league",
        "The league",
        "It was a podium for three. Now everyone stands at the height of their week.",
        "/community#league",
    ),
    Screen(
        "badges",
        "Badges",
        "They were medals. Now each is a lens of glass, and one still to earn is its outline.",
        "/you?more=1#badges",
    ),
    Screen("week", "Calendar", "The same hours, on panes over the colours of your look.", "/week"),
)

# The looks to try on the page itself, each a picture of Today (look-<key>.webp), by day or by night.
DRESSES = ("cafe", "sakura", "riviera", "matcha", "snow", "starnight", "aurora")

# A made-up student's semester, to go through week by week on the page: each course and the week each of its
# topics was taught in, in order. The map draws it (`web.starchart`).
SEMESTER: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("Algebra", (1, 1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10)),
    ("Analysis", (1, 2, 2, 3, 4, 5, 5, 6, 7, 8, 10, 11)),
    ("Statistics", (1, 2, 3, 4, 4, 6, 7, 8, 9, 9, 11)),
)

CHAPTERS_DAY = date(2027, 1, 1)  # the day the story was last written, its month on the page
CHAPTERS: tuple[Chapter, ...] = (
    Chapter(
        "glass",
        "Every look is glass now",
        "Panes let your look's light through, buttons give under your finger, and your next step is lit from "
        "inside. Each look has things of its own in glass: a cup, a sail, blossoms, a tent. Try one.",
        "Rather not? Settings turns the glass off in one tap. High contrast stays without it, on purpose.",
        (),
        "/settings/look#looks",
        "Choose your look",
    ),
    Chapter(
        "sky",
        "Your semester is a sky",
        "Each topic you are taught is a star. Test yourself and it lights; the longer you will remember it, "
        "the larger it is. Leave it too long and it turns red: that is the day to go back to it.",
        "An example: three courses of a made-up student.",
        (),
        "/sky",
        "Open your map",
    ),
    Chapter(
        "reached",
        "What you reach is up there too",
        "Your level is a real constellation with as many stars as its number, from the Pole Star to Orion. "
        "Your league is a body of the same sky, and every week it can rise.",
        "Points and levels are the ones you had: only the drawing is new.",
        (),
        "/you",
        "See where you are",
    ),
    Chapter(
        "face",
        "Your face, in a better light",
        "The same hair, glasses and hats, drawn again in light and shade. With a friend beside you and a "
        "place behind you, if you like.",
        "These are made up. Of yours, only the names of its pieces are kept.",
        (),
        "/avatar",
        "Make yours",
    ),
    Chapter(
        "spark",
        "Ask Spark about your own lectures",
        "It answers from your course's files and names the one it read. It can quiz you, explain a formula "
        "with examples you like, or set up a project with its steps.",
        "Spark is an AI, off until you turn it on. It can be wrong: check it against the slides.",
        (),
        "/coach",
        "Ask Spark",
    ),
    Chapter(
        "exam",
        "Sit the exam before the exam",
        "Open questions from your lectures, 20, 45 or 90 minutes, with the clock running. Then your answers "
        "beside a full one, point by point, and the lectures to go back to.",
        "The questions are written once for the whole class, with AI on. Your answers are not kept.",
        (("paper", "The clock runs, you write"), ("marks", "Tick what was there, see what was missing")),
        "/play/exam",
        "Try a mock exam",
    ),
    # D404: the tips as they are in the app, one a screen (`_news_sky.html`, `stories`).
    Chapter(
        "tips",
        "A study tip at a glance",
        "What one does by habit, what works better, and a button that does it now. Tap for the next one.",
        "Each comes from research. Why, its limits and its sources are one tap away.",
        (),
        "/tips",
        "All the tips",
    ),
    # D326: the places of D320, alive on the page itself (`_news_window.html`).
    Chapter(
        "focus",
        "Study by the sea, and keep it in sight",
        "Pick a place and put the phone down. It moves, it has its own sound, and the longer you stay the "
        "more happens in it. Need another app? The time stays in a small window over it.",
        "Which window depends on the browser: Chrome on a computer has the best one.",
        (),
        "/focus",
        "Pick your place",
    ),
    Chapter(
        "class",
        "Three questions a day, the same for your class",
        "One round a day, and now and then a surprise one, for whoever is there. Then you see how your class "
        "did.",
        "Others see “a classmate”: names are only between friends of your league.",
        (("day", "Today's three"),),
        "/play/day",
        "Play today's round",
    ),
    # D405: a day to fill on the page itself, with the app's own questions (`_news_sky.html`, `pour`).
    Chapter(
        "days",
        "Your day, in a glass",
        "Sleep, sport, company, screens: a few taps in the evening, and the day fills up. After a few weeks "
        "it says what your better days had.",
        "Only you see your days. What you tap here is kept nowhere.",
        (),
        "/you/days",
        "Fill in today",
    ),
    Chapter(
        "keep",
        "What you finish stays yours",
        "A course you finish becomes a theorem, proved by every test you took. Your longest session is a "
        "plate of an anatomy book, your semester a chart of stars. Yours to keep, or to send.",
        "Drawn on your phone, never with a mark on them. Nothing leaves it until you share it.",
        (
            ("card-theorem", "A course you finished"),
            ("card-sky", "Your semester"),
            ("card-atlas", "One course's stars"),
            ("card-plate", "Your longest session"),
        ),
        "/story",
        "Open your story",
    ),
)

# Faces to tap on the page itself (D403), made-up ones: each the names of an avatar's parts, as a student's
# are kept; a part left out is as the maker starts.
FACES: tuple[dict[str, str], ...] = (
    {
        "skin": "s2",
        "hair": "waves",
        "colour": "auburn",
        "eyes": "lashes",
        "outfit": "sweater",
        "top": "c2",
        "bg": "b3",
    },
    {
        "skin": "s6",
        "hair": "locs",
        "colour": "black",
        "mouth": "grin",
        "outfit": "hoodie",
        "top": "c3",
        "bg": "b5",
    },
    {
        "skin": "s1",
        "hair": "fringe",
        "colour": "blonde",
        "eyes": "happy",
        "glasses": "round",
        "top": "c0",
        "bg": "b1",
        "pal": "cat",
    },
    {"skin": "s4", "hair": "scarf", "colour": "purple", "top": "c4", "bg": "b2"},
    {
        "skin": "s3",
        "hair": "curly",
        "eyes": "wide",
        "mouth": "grin",
        "head": "cap",
        "top": "c5",
        "bg": "b4",
        "scene": "sea",
    },
    {
        "skin": "s7",
        "hair": "afro",
        "colour": "black",
        "glasses": "cateye",
        "top": "c1",
        "bg": "b4",
        "pal": "fox",
    },
    {
        "skin": "s2",
        "hair": "topknot",
        "colour": "brown",
        "face": "moustache",
        "head": "headphones",
        "top": "k0",
        "bg": "b6",
    },
    {
        "skin": "s5",
        "hair": "braids",
        "colour": "dark",
        "head": "crown",
        "outfit": "labcoat",
        "top": "c2",
        "bg": "b4",
        "scene": "stars",
    },
)

# The tips shown on the page (`tips.STORIES`), and the made-up day it starts from, in minutes.
TIPS = ("self-test", "spacing", "caffeine", "interleave", "sleep-after", "exercise")
DAY = {"sleep": 480, "focus": 120, "classes": 240, "sport": 60, "people": 120, "screens": 60}

# What else changed, a line each: an icon (static/vendor/lucide), the words, and where it is.
ALSO: tuple[tuple[str, str, str], ...] = (
    (
        "message-circle",
        "Reply to a comment, name a friend with @, challenge them to a week of Focus.",
        "/community",
    ),
    (
        "calendar-cog",
        "Set up your week, a tap for each thing you have on, and the plan is made around it.",
        "/week",
    ),
    (
        "calendar-range",
        "Drag a class or an exam to when it really is: the rest of your plan stays put.",
        "/week",
    ),
    ("folder-kanban", "Your exams and projects in the order you want, and a to-do list of your own.", "/hq"),
    ("smartphone", "On a phone, swipe sideways to go from one page to the next.", ""),
    ("telescope", "Each star of a course says what it rests on, and why.", "/courses"),
    ("palette", "Surprise me: another look each time you open the app.", "/settings/look"),
    ("layers", "Flashcards go to Anki, and come from it.", "/cards"),
    ("list-checks", "An assignment's PDF becomes its steps, day by day.", "/tasks"),
    ("history", "Skipped some lectures? Say which, and you learn them first.", "/missed"),
    ("target", "Six questions, and the plan is more yours.", "/yours"),
    ("calendar-days", "A page for each timetable: Pegasus, ADE, Hyperplanning, Italy's.", ""),
    ("timer", "A study method is a ring: each arc as long as its minutes.", "/methods"),
    ("chart-column", "Where an exam would go today, and where your plan takes it.", "/trends"),
    ("trophy", "What you earn lights up. Nothing falls from above any more.", "/rewards"),
    ("flask-conical", "The science behind the app, told in three pictures.", "/science"),
)

# What the app already did, for someone who meets it now: on /new and /2027 alone.
ALREADY: tuple[tuple[str, str], ...] = (
    ("plan", "Your exams and your classes make a plan"),
    ("figures", "Your slides become six games"),
    ("path", "Each course says where you would be on exam day"),
    ("today", "Every day, one next step"),
)


# D313 (the owner: "can we make the update page Christmas-themed?"): every year from the first of December
# the story comes as a gift to open. D400 (the owner: "a new page of updates … for the new year"): from New
# Year's Eve to the end of January it opens on the year to come, written in stars. Then it is itself again.
GIFT_FROM, GIFT_TO = (12, 1), (12, 30)
YEAR_FROM, YEAR_TO = (12, 31), (1, 31)


def is_gift(day: date) -> bool:
    return GIFT_FROM <= (day.month, day.day) <= GIFT_TO


def new_year(day: date) -> int | None:
    """The year the page greets on this day, None outside New Year's Eve and January, and None in a year this
    story was not written for: its words are of what changed in one December."""
    year = day.year + ((day.month, day.day) >= YEAR_FROM)
    greeted = (day.month, day.day) >= YEAR_FROM or (day.month, day.day) <= YEAR_TO
    return year if greeted and year == CHAPTERS_DAY.year else None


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
    # D400: everything since Christmas, told on New Year's Day, and one notification for it all.
    Entry(
        25,
        date(2027, 1, 1),
        "Everything is glass",
        "Every look, its panes and its buttons, with things of its own in glass: a cup, a sail, blossoms, "
        "a tent. Settings turns it off in one tap.",
        "/settings/look#looks",
        "Choose your look",
    ),
    Entry(
        26,
        date(2027, 1, 1),
        "Your semester is a sky",
        "Your map is a star chart now, and each course a constellation: a topic is a star, larger the "
        "longer you will remember it.",
        "/sky",
        "Open your map",
    ),
    Entry(
        27,
        date(2027, 1, 1),
        "Spark answers from your lectures",
        "Ask it anything about a course: it looks through all its files and names the one it read. AI has "
        "to be on.",
        "/coach",
        "Ask Spark",
    ),
    Entry(
        28,
        date(2027, 1, 1),
        "Mock exams",
        "Open questions from your lectures, against the clock, then your answers beside a full one.",
        "/play/exam",
        "Try a mock exam",
    ),
    Entry(
        29,
        date(2027, 1, 1),
        "Three questions a day",
        "The same for your whole class, once a day, and now and then a surprise round.",
        "/play/day",
        "Play today's round",
    ),
    Entry(
        30,
        date(2027, 1, 1),
        "Your story",
        "A course you finished, your longest session, your semester's sky: each becomes a card to keep or to "
        "send, drawn on your phone.",
        "/story",
        "Open your story",
    ),
    Entry(
        31,
        date(2027, 1, 1),
        "Flashcards to and from Anki",
        "One file takes a course's cards to Anki, with what you remember of each. The other way, paste "
        "what Anki exports.",
        "/cards",
        "Your flashcards",
    ),
    Entry(
        32,
        date(2027, 1, 1),
        "A diary of your days",
        "Sleep, sport, company, screens: a few taps a day, and only you see them.",
        "/you/days",
        "Your days",
    ),
    Entry(
        33,
        date(2027, 1, 1),
        "An assignment becomes steps",
        "Give the app an assignment's PDF and its steps are spread over the days before it is due.",
        "/tasks",
        "Your tasks",
    ),
    Entry(
        34,
        date(2027, 1, 1),
        "A session you never lose sight of",
        "The time stays in a small window while you use other apps, where your browser can show one.",
        "/focus",
        "Start a session",
    ),
    Entry(
        35,
        date(2027, 1, 1),
        "Make the plan more yours",
        "Six questions on how you study. Each says what your answer changes, and can be undone.",
        "/yours",
        "Answer one",
    ),
    Entry(
        36,
        date(2027, 1, 1),
        "Happy 2027! Repetita is new too",
        "Redrawn from top to bottom: everything is glass, your semester is a sky, and Spark answers from "
        "your lectures. Come and see how it changed.",
        "/news",
        "See what changed",
        hour=11,
        greets=True,
    ),
    Entry(
        37,
        date(2027, 1, 1),
        "Study tips at a glance",
        "One tip a screen: what one does by habit, what works better, and a button that does it now.",
        "/tips",
        "All the tips",
        quiet=True,
    ),
    Entry(
        38,
        date(2027, 1, 1),
        "Headquarters in your own order",
        "Drag an exam, a project or a piece to where you want it. Your to-do list holds what you write, and "
        "the pieces wait under their exam.",
        "/hq",
        "Open Headquarters",
        quiet=True,
    ),
    Entry(
        39,
        date(2027, 1, 1),
        "A calendar you move by hand",
        "Drag a class, a session or an exam to when it really is: the rest of your plan stays put, and Undo "
        "takes it back.",
        "/week",
        "Open the calendar",
        quiet=True,
    ),
    Entry(
        40,
        date(2027, 1, 1),
        "Talk to each other in Community",
        "Reply to a comment, put a heart on it, name a friend with @. Say who you studied with, and "
        "challenge them to a week of Focus.",
        "/community",
        "Open Community",
        quiet=True,
    ),
    Entry(
        41,
        date(2027, 1, 1),
        "Your week first, then the plan",
        "Put in training, work and dinners, a tap each, while the plan waits. Then it is made around them.",
        "/week",
        "Open the calendar",
        quiet=True,
    ),
    Entry(
        42,
        date(2027, 1, 1),
        "A calmer Focus",
        "The clock leads and one bar holds the rest: steps, files, Spark and the place are in the Studio. "
        "At the end, your session at a glance.",
        "/focus",
        "Open Focus",
        quiet=True,
    ),
    Entry(
        43,
        date(2027, 1, 2),
        "Your class, with no Moodle to connect",
        "One of you links Moodle, and who has the same lectures in their timetable has the topics, "
        "flashcards and questions too. You are asked first, in one tap.",
        "/courses",
        "Open your courses",
        quiet=True,
    ),
    Entry(
        44,
        date(2027, 1, 2),
        "Study together with a link",
        "Start Focus with someone and send it: who opens it is in at once, even without a plan, and your "
        "clocks end together. A session you did not mean can be thrown away at its end.",
        "/focus",
        "Open Focus",
        quiet=True,
    ),
    Entry(
        45,
        date(2027, 1, 2),
        "Posters for your stories",
        "Your session in the place you studied in, your days in a row as a flame of stars, your day as a "
        "receipt. One tap and your phone shares it.",
        "/show",
        "See yours",
        quiet=True,
    ),
    Entry(
        46,
        date(2027, 1, 2),
        "Your course's files, here",
        "Tap a lecture in the Studio or on a course's page and it opens in the app, with no sign-in to "
        "Moodle. Your session's clock goes on.",
        "/courses",
        "Open your courses",
        quiet=True,
    ),
    Entry(
        47,
        date(2027, 1, 2),
        "Sure, or a guess?",
        "In the quizzes, tap the ? beside an answer when you are guessing. What you were sure of and got "
        "wrong comes back in a week, when the correction may be forgotten.",
        "/play",
        "Open the games",
        quiet=True,
    ),
    Entry(
        48,
        date(2027, 1, 2),
        "Explain it to Spark",
        "Promise it before the timer, and at the end tell Spark in a minute what you studied: it asks one "
        "question, then shows what was missing. It is knowing it beforehand that helps.",
        "/focus",
        "Open Focus",
        quiet=True,
    ),
    Entry(
        49,
        date(2027, 1, 2),
        "The card of the day",
        "From the first Monday of your new semester, a covered card on Today: a few minutes of what the plan "
        "asks, done another way. Twelve in a month bring the thirteenth, in gold.",
        "",
        "Open Today",
        quiet=True,
    ),
    Entry(
        50,
        date(2027, 1, 2),
        "Five more colours, and a number on the icon",
        "Lime, azure, indigo, fuchsia and ink, for the app and its icon. And on the installed icon, how many "
        "of today's sessions are left, where your device shows it.",
        "/settings/look",
        "Choose yours",
        quiet=True,
    ),
    Entry(
        51,
        date(2027, 1, 2),
        "Ask each other",
        "Studying together? At the pause, five questions on the same lecture: answer apart, see where you "
        "differ, talk it over, then open the answer.",
        "/focus",
        "Open Focus",
        quiet=True,
    ),
)


def sentences() -> set[str]:
    """Every entry's, chapter's and screen's words, for the translation test: they are kept here and
    translated where they are shown."""
    entries = {words for e in ENTRIES for words in (e.title, e.says, e.button)}
    story = {words for c in CHAPTERS for words in (c.title, c.says, c.small, c.button) if words}
    screens = {words for s in SCREENS for words in (s.name, s.says)}
    shown = {shows for c in CHAPTERS for _name, shows in c.pictures} | {shows for _name, shows in ALREADY}
    return entries | story | screens | shown | {says for _icon, says, _path in ALSO}
