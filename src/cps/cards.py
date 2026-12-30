"""
Flashcards (DECISIONS.md D29): a student's own cards, by course, private, and
scheduled by FSRS-6 (`cps.memory.FSRS_6`, D52), the model the product's plans use,
one card at a time. Before D52 it was FSRS-4.5; a card's stored stability and
difficulty carry over, and the next answer updates them with FSRS-6.

A card's first answer sets its memory state (`MODEL.initial_state`); each later
answer updates it with the time since the last review (`MODEL.review`). The card
comes back when its predicted recall falls to `RETENTION`, which is FSRS's own
interval (`MODEL.interval`). Two stated choices sit on top of the model and are not
FSRS:

- "Again" brings the card back `RELEARN` later in the same sitting, as Anki and
  py-fsrs do with their relearning steps; the answer then, under a day after the
  last, uses FSRS-6's same-day update.
- At most `NEW_PER_DAY` cards are shown for the first time each day, so a deck
  pasted at once does not become a wall of reviews the next week.

Intervals follow FSRS-6's population defaults until the student has given
`fitting.MIN_REVIEWS` answers a day or more after the one before; from then on,
parameters fitted to their own answers (`refit`, D53), fitted again each time those
answers have grown by a quarter (`REFIT_GROWTH`).
"""

from __future__ import annotations

import bisect
import json
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import fitting, memory
from .i18n import _
from .store import Store

MODEL = memory.FSRS_6  # D52: until the student's own parameters (D53)
REFIT_GROWTH = 1.25  # fit again once the scored answers have grown by a quarter
FIT_CARDS = 1000  # a fit reads the cards answered most recently, so it stays quick

RETENTION = 0.9  # the recall a card is scheduled for, FSRS's usual default
RELEARN = timedelta(minutes=10)  # "Again": back in the same sitting
NEW_PER_DAY = 20
MAX_CARDS = 2000  # one student's cards, all courses
MAX_PASTE = 200  # cards added in one paste
LIMITS = {"course": 80, "front": 300, "back": 600, "topic": 80}
GRADES = {
    "again": memory.Grade.AGAIN,
    "hard": memory.Grade.HARD,
    "good": memory.Grade.GOOD,
    "easy": memory.Grade.EASY,
}


class CardError(ValueError):
    """A card or an answer that cannot be kept, said for the student."""


@dataclass(frozen=True)
class Card:
    id: str
    token: str
    course: str
    front: str
    back: str
    created: str
    stability: float | None
    difficulty: float | None
    last: str | None
    due: str | None
    reps: int
    lapses: int
    # The Monday of the week of lectures the card belongs to (D87), ISO; None for a
    # card of the whole course.
    week: str | None = None
    # The topic it is on (D239): a lecture, a chapter, a subject; None for none.
    topic: str | None = None
    # D291: a photo on the question's side and one on the answer's, the files' names; None for none.
    front_photo: str | None = None
    back_photo: str | None = None

    @property
    def new(self) -> bool:
        return self.stability is None

    @property
    def has_photo(self) -> bool:
        return bool(self.front_photo or self.back_photo)

    def state(self) -> memory.MemoryState | None:
        if self.stability is None or self.difficulty is None:
            return None
        return memory.MemoryState(self.stability, self.difficulty)


_COLUMNS = (
    "id, token, course, front, back, created, stability, difficulty, last, due, reps, lapses, week, topic, "
    "front_photo, back_photo"
)
SIDES = ("front", "back")  # D291: the sides a photo can be on


def _stamp(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="seconds")


def _text(value: object, field: str) -> str:
    text = str(value or "").strip()
    if field == "course":
        text = " ".join(text.split())
    if not text:
        raise CardError(
            {
                "course": _("say which course it is for"),
                "front": _("write the question"),
                "back": _("write the answer"),
            }[field]
        )
    if len(text) > LIMITS[field]:
        raise CardError(_("at most {n} characters here", n=LIMITS[field]))
    return text


def _count(store: Store, token: str) -> int:
    with store.connection() as db:
        return int(db.execute("SELECT COUNT(*) FROM cards WHERE token = ?", (token,)).fetchone()[0])


_KEEP = object()  # `edit`: leave the card's week as it is


def _week(value: object) -> str | None:
    """A week's Monday as the cards keep it, or None: anything else is refused."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        monday = date.fromisoformat(text)
    except ValueError:
        raise CardError(_("choose a week of the course, or none")) from None
    if monday.weekday() != 0:
        raise CardError(_("choose a week of the course, or none"))
    return monday.isoformat()


def topic_of(value: object) -> str | None:
    """A topic as the cards keep it (D239): its words on one line, or None for none."""
    text = " ".join(str(value or "").split())
    if len(text) > LIMITS["topic"]:
        raise CardError(_("at most {n} characters here", n=LIMITS["topic"]))
    return text or None


def _as_known(store: Store, token: str, topic: str | None) -> str | None:
    """`topic` as the student's cards already spell it, when one does in another case:
    "groups" typed again goes under "Groups", not beside it."""
    if topic is None:
        return None
    with store.connection() as db:
        row = db.execute(
            "SELECT topic FROM cards WHERE token = ? AND topic = ? COLLATE NOCASE ORDER BY rowid LIMIT 1",
            (token, topic),
        ).fetchone()
    return str(row[0]) if row else topic


def add(
    store: Store,
    token: str,
    course: str,
    pairs: list[tuple[str, str]],
    now: datetime,
    week: str | None = None,
    topic: str | None = None,
    topics: Sequence[str] = (),
    most: int = MAX_PASTE,
) -> list[Card]:
    """New cards for `course` (and one of its weeks, D87, and a topic, D239), from
    (question, answer) pairs; all checked before any is kept. `topics`: each card's own,
    where it has one (D391); the others go under `topic`."""
    course = _text(course, "course")
    week = _week(week)
    topic = _as_known(store, token, topic_of(topic))
    known = {t: _as_known(store, token, topic_of(t)) for t in {*topics} if t}
    own = [known.get(t) or topic for t in topics] or [topic] * len(pairs)
    if not pairs:
        raise CardError(_("write the question"))
    if len(pairs) > most and most < MAX_CARDS:
        raise CardError(_("at most {n} cards at a time", n=most))
    if _count(store, token) + len(pairs) > MAX_CARDS:
        raise CardError(_("at most {n} cards in all", n=MAX_CARDS))
    made = [
        Card(
            secrets.token_urlsafe(9),
            token,
            course,
            _text(f, "front"),
            _text(b, "back"),
            _stamp(now),
            None,
            None,
            None,
            None,
            0,
            0,
            week,
            on,
        )
        for (f, b), on in zip(pairs, own, strict=True)
    ]
    with store.connection() as db:
        db.executemany(
            f"INSERT INTO cards ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    c.id,
                    token,
                    c.course,
                    c.front,
                    c.back,
                    c.created,
                    *(None,) * 4,
                    0,
                    0,
                    c.week,
                    c.topic,
                    None,
                    None,
                )
                for c in made
            ],
        )
    return made


def parse_paste(text: str) -> list[tuple[str, str]]:
    """Cards pasted one per line, the question and the answer separated by a tab
    (as spreadsheets and Anki's text export give them) or by " | ". Empty lines are
    skipped; a line without a separator is refused, with its number."""
    pairs = []
    for number, line in enumerate(str(text or "").splitlines(), start=1):
        if not line.strip():
            continue
        if "\t" in line:
            front, back = line.split("\t", 1)
        elif " | " in line:
            front, back = line.split(" | ", 1)
        else:
            raise CardError(_("line {n}: put a tab or ' | ' between the question and the answer", n=number))
        pairs.append((front.strip(), back.strip()))
    return pairs


def fits(front: str, back: str) -> bool:
    """Whether two sides can be a card here: neither empty nor too long."""
    return bool(front.strip() and back.strip()) and (
        len(front.strip()) <= LIMITS["front"] and len(back.strip()) <= LIMITS["back"]
    )


def answers_of(store: Store, token: str) -> dict[str, list[tuple[str, int, float | None]]]:
    """Every answer kept to each card (D391): when, its grade, the days since the one before."""
    out: dict[str, list[tuple[str, int, float | None]]] = {}
    with store.connection() as db:
        for card, at, grade, elapsed in db.execute(
            "SELECT card, at, grade, elapsed FROM card_reviews WHERE token = ? ORDER BY at, rowid", (token,)
        ):
            out.setdefault(card, []).append((at, int(grade), elapsed))
    return out


def get(store: Store, token: str, card_id: str) -> Card | None:
    """One of the student's own cards; nobody else's."""
    with store.connection() as db:
        row = db.execute(
            f"SELECT {_COLUMNS} FROM cards WHERE id = ? AND token = ?", (card_id, token)
        ).fetchone()
    return Card(*row) if row else None


def of(store: Store, token: str, course: str = "") -> list[Card]:
    query = f"SELECT {_COLUMNS} FROM cards WHERE token = ?"
    args: list = [token]
    if course:
        query += " AND course = ? COLLATE NOCASE"
        args.append(course)
    with store.connection() as db:
        rows = db.execute(query + " ORDER BY course COLLATE NOCASE, created, rowid", args).fetchall()
    return [Card(*r) for r in rows]


def edit(
    store: Store,
    token: str,
    card_id: str,
    course: str,
    front: str,
    back: str,
    week: object = _KEEP,
    topic: object = _KEEP,
) -> Card:
    """Change a card; its week and its topic only when given (None takes it off)."""
    card = get(store, token, card_id)
    if card is None:
        raise CardError(_("this card is not, or no longer, there"))
    course, front, back = _text(course, "course"), _text(front, "front"), _text(back, "back")
    kept = card.week if week is _KEEP else _week(week)
    on = card.topic if topic is _KEEP else _as_known(store, token, topic_of(topic))
    with store.connection() as db:
        db.execute(
            "UPDATE cards SET course = ?, front = ?, back = ?, week = ?, topic = ? "
            "WHERE id = ? AND token = ?",
            (course, front, back, kept, on, card_id, token),
        )
    return replace(card, course=course, front=front, back=back, week=kept, topic=on)


def delete(store: Store, token: str, card_id: str) -> bool:
    return delete_many(store, token, [card_id]) > 0


def delete_many(store: Store, token: str, card_ids: Sequence[str]) -> int:
    """The student's own cards among `card_ids` gone, with their answers (D239) and their
    photos (D291): how many."""
    ids = list(dict.fromkeys(str(i) for i in card_ids))[:MAX_CARDS]
    if not ids:
        return 0
    marks = ", ".join("?" * len(ids))
    with store.connection() as db:
        photos = [
            name
            for row in db.execute(
                f"SELECT front_photo, back_photo FROM cards WHERE token = ? AND id IN ({marks})",
                (token, *ids),
            )
            for name in row
            if name
        ]
        db.execute(f"DELETE FROM card_reviews WHERE token = ? AND card IN ({marks})", (token, *ids))
        gone = db.execute(f"DELETE FROM cards WHERE token = ? AND id IN ({marks})", (token, *ids)).rowcount
    for name in photos:
        (store.photos / name).unlink(missing_ok=True)
    return int(gone)


def set_photo(store: Store, token: str, card_id: str, side: str, name: str | None) -> str | None:
    """D291: `name` (a photo already kept in `photos/`) on the card's `side`, or none; the name of
    the photo it replaces, whose file the caller removes."""
    if side not in SIDES:
        raise CardError(_("this card is not, or no longer, there"))
    card = get(store, token, card_id)
    if card is None:
        raise CardError(_("this card is not, or no longer, there"))
    with store.connection() as db:
        db.execute(f"UPDATE cards SET {side}_photo = ? WHERE id = ? AND token = ?", (name, card_id, token))
    old: str | None = getattr(card, f"{side}_photo")
    return old if old != name else None


def photo_owner(store: Store, name: str) -> str | None:
    """D291: whose card a photo is on, or None when it is on none."""
    with store.connection() as db:
        row = db.execute(
            "SELECT token FROM cards WHERE front_photo = ? OR back_photo = ? LIMIT 1", (name, name)
        ).fetchone()
    return str(row[0]) if row else None


def move_many(store: Store, token: str, card_ids: Sequence[str], topic: object) -> int:
    """The student's own cards among `card_ids` put under `topic`, or under none (D239)."""
    on = _as_known(store, token, topic_of(topic))
    ids = list(dict.fromkeys(str(i) for i in card_ids))[:MAX_CARDS]
    if not ids:
        return 0
    marks = ", ".join("?" * len(ids))
    with store.connection() as db:
        return db.execute(
            f"UPDATE cards SET topic = ? WHERE token = ? AND id IN ({marks})", (on, token, *ids)
        ).rowcount


def _day_start(now: datetime, zone: ZoneInfo) -> datetime:
    local = now.astimezone(zone)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def new_today(store: Store, token: str, now: datetime, zone: ZoneInfo) -> int:
    """Cards seen for the first time since local midnight."""
    since = _stamp(_day_start(now, zone))
    with store.connection() as db:
        return int(
            db.execute(
                "SELECT COUNT(DISTINCT card) FROM card_reviews WHERE token = ? AND at >= ? "
                "AND elapsed IS NULL",  # a first answer has no time since the last
                (token, since),
            ).fetchone()[0]
        )


def queue(store: Store, token: str, now: datetime, zone: ZoneInfo, course: str = "") -> list[Card]:
    """What to review now: the cards due, the longest overdue first, then new cards
    in the order they were written, up to what is left of today's `NEW_PER_DAY`."""
    cards = of(store, token, course)
    stamp = _stamp(now)
    due = sorted((c for c in cards if c.due is not None and c.due <= stamp), key=lambda c: c.due or "")
    room = max(0, NEW_PER_DAY - new_today(store, token, now, zone))
    fresh = [c for c in cards if c.new][:room]
    return due + fresh


def of_week(store: Store, token: str, course: str, week: str) -> list[Card]:
    """A course's cards of one week (D87), in the order they were written; of several, their Mondays
    joined by commas (a self-test on two, D344)."""
    weeks = set(week.split(","))
    return [c for c in of(store, token, course) if c.week in weeks]


def week_practice(
    store: Store, token: str, now: datetime, zone: ZoneInfo, course: str, week: str
) -> list[Card]:
    """A week's cards to practise now (D87): each not yet answered today, the due
    and the longest overdue first, then the rest by when they come back, then the
    new ones. Answering them early is a review like any other: FSRS counts the days
    since the last one, so a card practised before it is due gains less."""
    return practice_of(of_week(store, token, course, week), now, zone)


def of_topic(store: Store, token: str, course: str, topic: str) -> list[Card]:
    """A course's cards on one topic (D239), "" for those on none, in the order they were written."""
    key = (topic_of(topic) or "").casefold()
    return [c for c in of(store, token, course) if (c.topic or "").casefold() == key]


def topic_practice(
    store: Store, token: str, now: datetime, zone: ZoneInfo, course: str, topic: str
) -> list[Card]:
    """A topic's cards to practise now (D239), as a week's are (`week_practice`)."""
    return practice_of(of_topic(store, token, course, topic), now, zone)


def practice_of(cards: list[Card], now: datetime, zone: ZoneInfo) -> list[Card]:
    """`cards` to practise now: those not answered today, the due first (D87, D239)."""
    today = _stamp(_day_start(now, zone))
    left = [c for c in cards if c.last is None or c.last < today]
    seen = sorted((c for c in left if not c.new), key=lambda c: c.due or "")
    return seen + [c for c in left if c.new]


def schedule(
    card: Card, grade: memory.Grade, now: datetime, model: memory.Model = MODEL
) -> tuple[memory.MemoryState, datetime, float | None]:
    """The card's state after this answer, when it comes back, and the days since
    its last review (None for a first answer)."""
    state = card.state()
    if state is None or card.last is None:
        after, elapsed = model.initial_state(grade), None
    else:
        elapsed = max(0.0, (now - datetime.fromisoformat(card.last)) / timedelta(days=1))
        after = model.review(state, elapsed, grade)
    if grade == memory.Grade.AGAIN:
        due = now + RELEARN
    else:
        due = now + timedelta(days=model.interval(after.stability, RETENTION))
    return after, due, elapsed


@dataclass(frozen=True)
class Personal:
    """A student's own parameters (D53): the scored answers they were fitted to,
    when, and the model they make."""

    reviews: int
    at: str
    model: memory.Model


def personal(store: Store, token: str) -> Personal | None:
    with store.connection() as db:
        row = db.execute("SELECT weights, reviews, at FROM card_fits WHERE token = ?", (token,)).fetchone()
    if row is None:
        return None
    weights = memory.Weights6.from_vector(json.loads(row[0]))
    return Personal(int(row[1]), str(row[2]), memory.Model("FSRS-6, fitted", weights))


def model_for(store: Store, token: str) -> memory.Model:
    """The student's own parameters once fitted, else the population's."""
    found = personal(store, token)
    return found.model if found else MODEL


def scored(store: Store, token: str) -> int:
    """The answers a fit learns from: a day or more after the card's previous one
    (a first answer has no time since the last)."""
    with store.connection() as db:
        return int(
            db.execute(
                "SELECT COUNT(*) FROM card_reviews WHERE token = ? AND elapsed >= 1", (token,)
            ).fetchone()[0]
        )


def answer_log(
    store: Store, token: str, cards: int = FIT_CARDS
) -> list[list[tuple[str, float | None, memory.Grade]]]:
    """Each card's answers in order, (when, days since the previous, grade), for
    the `cards` answered most recently."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT card, at, grade, elapsed FROM card_reviews WHERE token = ? AND card IN ("
            "SELECT card FROM card_reviews WHERE token = ? GROUP BY card ORDER BY MAX(at) DESC LIMIT ?) "
            "ORDER BY card, at, rowid",
            (token, token, cards),
        ).fetchall()
    by_card: dict[str, list[tuple[str, float | None, memory.Grade]]] = {}
    for card, at, grade, elapsed in rows:
        by_card.setdefault(card, []).append((at, elapsed, memory.Grade(grade)))
    # A history starts with a first answer; a card whose first answer is not kept
    # (it cannot happen today, but a copy of the store might) is left out.
    return [log for log in by_card.values() if log[0][1] is None]


def histories(store: Store, token: str, cards: int = FIT_CARDS) -> list[fitting.History]:
    """Each card's answers in order, for the `cards` answered most recently."""
    return [[(e, g) for _, e, g in log] for log in answer_log(store, token, cards)]


def refit(store: Store, token: str, now: datetime) -> fitting.Fit | None:
    """Fit the student's own parameters when they have enough answers and none
    were fitted yet, or the answers have grown by `REFIT_GROWTH` since; the new fit,
    or None when nothing was due."""
    count = scored(store, token)
    if count < fitting.MIN_REVIEWS:
        return None
    found = personal(store, token)
    if found is not None and count < found.reviews * REFIT_GROWTH:
        return None
    result = fitting.fit(histories(store, token))
    with store.connection() as db:
        db.execute(
            "INSERT INTO card_fits (token, weights, reviews, at, loss, default_loss) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(token) DO UPDATE SET weights = excluded.weights, reviews = excluded.reviews, "
            "at = excluded.at, loss = excluded.loss, default_loss = excluded.default_loss",
            (
                token,
                json.dumps(list(result.weights.as_vector())),
                count,
                _stamp(now),
                result.loss,
                result.default_loss,
            ),
        )
    return result


def answer(store: Store, token: str, card_id: str, grade: str, now: datetime) -> Card:
    """Record how well the card was recalled and schedule it again."""
    card = get(store, token, card_id)
    if card is None:
        raise CardError(_("this card is not, or no longer, there"))
    if grade not in GRADES:
        raise CardError(_("choose how well you recalled it"))
    after, due, elapsed = schedule(card, GRADES[grade], now, model_for(store, token))
    lapse = GRADES[grade] == memory.Grade.AGAIN and not card.new
    with store.connection() as db:
        db.execute(
            "UPDATE cards SET stability = ?, difficulty = ?, last = ?, due = ?, reps = reps + 1, "
            "lapses = lapses + ? WHERE id = ? AND token = ?",
            (after.stability, after.difficulty, _stamp(now), _stamp(due), int(lapse), card_id, token),
        )
        db.execute(
            "INSERT INTO card_reviews (card, token, at, grade, elapsed) VALUES (?, ?, ?, ?, ?)",
            (card_id, token, _stamp(now), int(GRADES[grade]), elapsed),
        )
    found = get(store, token, card_id)
    assert found is not None
    return found


def reviews_since(store: Store, token: str, since: datetime) -> int:
    with store.connection() as db:
        return int(
            db.execute(
                "SELECT COUNT(*) FROM card_reviews WHERE token = ? AND at >= ?", (token, _stamp(since))
            ).fetchone()[0]
        )


def answers_by_week(store: Store, token: str, mondays: Sequence[date], zone: ZoneInfo) -> dict[date, int]:
    """How many answers fell in each week that starts on one of `mondays` (local midnight to
    local midnight a week later), in one query (AUDIT.md item 170: two a week before)."""
    if not mondays:
        return {}
    bounds = {
        first: (_stamp(start), _stamp(start + timedelta(days=7)))
        for first in mondays
        for start in [datetime.combine(first, datetime.min.time(), tzinfo=zone)]
    }
    with store.connection() as db:
        stamps = [
            r[0]
            for r in db.execute(
                "SELECT at FROM card_reviews WHERE token = ? AND at >= ? ORDER BY at",
                (token, min(lo for lo, _hi in bounds.values())),
            )
        ]
    return {
        first: bisect.bisect_left(stamps, hi) - bisect.bisect_left(stamps, lo)
        for first, (lo, hi) in bounds.items()
    }


def answered_by_day(
    store: Store, token: str, zone: ZoneInfo, since: datetime | None = None
) -> dict[date, tuple[int, int, list[str]]]:
    """D249: each local day's flashcards, since `since`: how many cards were answered (each
    once, however often it came back that day), how many of them were recalled at their first
    answer of the day, and their courses, most answered first."""
    query = "SELECT r.at, r.card, r.grade, c.course FROM card_reviews r LEFT JOIN cards c ON c.id = r.card"
    query += " WHERE r.token = ?"
    args: list = [token]
    if since is not None:
        query += " AND r.at >= ?"
        args.append(_stamp(since))
    with store.connection() as db:
        rows = db.execute(query + " ORDER BY r.at", args).fetchall()
    days: dict[date, dict[str, tuple[int, str]]] = {}
    for at, card, grade, course in rows:
        day = datetime.fromisoformat(at).astimezone(zone).date()
        days.setdefault(day, {}).setdefault(card, (int(grade), str(course or "")))
    out: dict[date, tuple[int, int, list[str]]] = {}
    for day, first in days.items():
        courses: dict[str, int] = {}
        for _grade, course in first.values():
            if course:
                courses[course] = courses.get(course, 0) + 1
        recalled = sum(1 for grade, _course in first.values() if grade != memory.Grade.AGAIN)
        out[day] = (len(first), recalled, sorted(courses, key=lambda c: -courses[c]))
    return out


def reviewed_today(store: Store, token: str, now: datetime, zone: ZoneInfo) -> int:
    """Answers given since local midnight."""
    return reviews_since(store, token, _day_start(now, zone))


def next_due(store: Store, token: str, now: datetime, course: str = "") -> datetime | None:
    """When the next card already reviewed comes back, if after `now`."""
    stamp = _stamp(now)
    later = [c.due for c in of(store, token, course) if c.due and c.due > stamp]
    return datetime.fromisoformat(min(later)) if later else None


# --------------------------------------------------------------------------- #
# D248: cards the model made from a course's files, kept for the classmates who make
# cards from the same files, so that a class pays for a file once
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Made:
    """Cards made once from files: by which model, whether the check read them, and each
    card's front, back and the title of the topic it was filed under ("" for none)."""

    model: str
    checked: bool
    cards: list[tuple[str, str, str]]


def made_from_files(store: Store, key: str) -> Made | None:
    """The cards kept under `key` (`service._file_cards_key`), None when there are none."""
    with store.connection() as db:
        row = db.execute("SELECT model, checked, cards FROM file_cards WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    try:
        cards = [(str(f), str(b), str(t)) for f, b, t in json.loads(row[2])]
    except (ValueError, TypeError):
        return None
    return Made(str(row[0]), bool(row[1]), cards)


def keep_made(
    store: Store,
    key: str,
    token: str,
    model: str,
    checked: bool,
    cards: Sequence[tuple[str, str, str]],
    now: datetime,
    klass: str = "",
) -> None:
    """Keep the cards made under `key`, in place of any kept before (a stronger model's); `klass`, the
    course on Moodle their files are of (D359)."""
    with store.connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO file_cards (key, token, model, checked, cards, created, uses, class)"
            " VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (
                key,
                token,
                model,
                int(checked),
                json.dumps([list(c) for c in cards], ensure_ascii=False),
                _stamp(now),
                klass,
            ),
        )


def made_used(store: Store, key: str) -> None:
    """One more classmate given the cards kept under `key`."""
    with store.connection() as db:
        db.execute("UPDATE file_cards SET uses = uses + 1 WHERE key = ?", (key,))


# --------------------------------------------------------------------------- #
# D252: a day's answers, each with what it took and what it gave, for the day's recap
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Answered:
    """One answer of a day: when, the card's course and front, whether it was recalled, the
    chance the model gave of recalling it then (None for a card seen the first time), and the
    memory days it added (stability after less before, never below 0, as D82 counts them)."""

    at: datetime
    course: str
    front: str
    recalled: bool
    chance: float | None
    added: float


def day_answers(
    store: Store, token: str, first: datetime, last: datetime, model: memory.Model
) -> list[Answered]:
    """The answers given from `first` to `last`, in order. Each card answered then is replayed
    from its first answer with `model` (the student's own parameters when fitted, D53), so each
    answer has the chance and the gain the model gives it today, as `schedule` would."""
    with store.connection() as db:
        answered = [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT card FROM card_reviews WHERE token = ? AND at >= ? AND at < ?",
                (token, _stamp(first), _stamp(last)),
            )
        ]
        if not answered:
            return []
        marks = ",".join("?" * len(answered))
        rows = db.execute(
            f"SELECT card, at, grade FROM card_reviews WHERE token = ? AND card IN ({marks})"
            " ORDER BY card, at, rowid",
            (token, *answered),
        ).fetchall()
        faces = {
            r[0]: (str(r[1]), str(r[2]))
            for r in db.execute(
                f"SELECT id, course, front FROM cards WHERE token = ? AND id IN ({marks})", (token, *answered)
            )
        }
    out: list[Answered] = []
    state: memory.MemoryState | None = None
    previous: datetime | None = None
    card_id = ""
    for card, at, grade in rows:
        if card != card_id:
            card_id, state, previous = card, None, None
        when = datetime.fromisoformat(at)
        mark = memory.Grade(grade)
        if state is None or previous is None:
            after, chance, before = model.initial_state(mark), None, 0.0
        else:
            elapsed = max(0.0, (when - previous) / timedelta(days=1))
            after, chance, before = (
                model.review(state, elapsed, mark),
                model.retrievability(elapsed, state.stability),
                state.stability,
            )
        if first <= when < last:
            course, front = faces.get(card, ("", ""))
            out.append(
                Answered(
                    when,
                    course,
                    front,
                    mark != memory.Grade.AGAIN,
                    chance,
                    max(0.0, after.stability - before),
                )
            )
        state, previous = after, when
    return sorted(out, key=lambda a: a.at)
