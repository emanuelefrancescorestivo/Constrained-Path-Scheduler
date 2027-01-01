"""
The demo (`cps demo`): the hosted app on a made-up class, to look around and give
feedback. A shared world of five classmates at other universities (sessions,
explanations, notes, kudos, a study group), and students added to it: @alex for a
demo on one's own computer, or one fresh student per visitor on the public demo
(`cps demo --public`, DECISIONS.md D31). A student comes with weeks of history on
a sample timetable, follows and a follow request, a study group with three teammates,
an invitation, and flashcards due.

Two years of study (D182): a second year on `examples/sample-semester.ics`, made up, and
a first year on `examples/sample-year1.ics`, a real first year's courses, kinds of class,
hours, exams and cancelled classes with everything else taken out (no teacher, room,
campus, course code or group). Both are the autumn semester 2026-27. The demo moves them
by whole weeks (dates only: weekdays, times, titles and exams stay) so that today always
falls in their week of 16 November, with history behind and exams ahead, on the real
clock: a visitor who tries their own timetable on the same server sees it planned for
today.

Every person is invented, and everything is made through `cps.service`, as the pages
would make it; nothing in it is a fixture for a number in the documents.
"""

from __future__ import annotations

import contextlib
import functools
import json
import math
import random
import re
import secrets
import struct
import threading
import zlib
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import service, social, talk
from .store import Store

MARKER = "showcase.json"
TEMPLATE = "semester.json"  # every new student's semester so far, made once (D31)
FIRST = date(2026, 9, 28)  # the second year's sample's first Monday
EIGHTH = date(2026, 11, 16)  # the Monday of its eighth week: where today falls, in both samples
COURSES = ("Algebra 3", "Advanced Statistics", "Analysis 3")
PEOPLE = (
    ("marco", "Politecnico di Milano", "Ingegneria Fisica", "Fisica 2", ""),
    ("lena", "TU München", "B.Sc. Informatik", "Algorithmen und Datenstrukturen", "Algorithms are my thing."),
    ("sofia", "Universidad de Salamanca", "Grado en Historia", "Historia Medieval", ""),
    ("noah", "KU Leuven", "Bachelor Psychologie", "Cognitive Psychology", ""),
    ("chloe", "Sorbonne Université", "Licence Physique", "Mécanique quantique", "Coffee, then quanta."),
)
# D153: the avatar each classmate made, so that Community shows them drawn; the flag is
# their university's country.
FACES = {
    "marco": {"skin": "s3", "hair": "curtains", "colour": "dark", "face": "stubble", "outfit": "jacket"}
    | {"top": "c2", "bg": "b2", "flag": "it"},
    "lena": {"skin": "s1", "hair": "ponytail", "colour": "blonde", "glasses": "round", "outfit": "turtleneck"}
    | {"top": "k1", "bg": "b4", "flag": "de"},
    "sofia": {"skin": "s4", "hair": "curly", "colour": "black", "detail": "earrings", "mouth": "grin"}
    | {"top": "c5", "bg": "b1", "flag": "es"},
    "noah": {"skin": "s6", "hair": "fade", "colour": "black", "head": "headphones", "outfit": "hoodie"}
    | {"top": "c4", "bg": "b5", "flag": "be"},
    "chloe": {"skin": "s2", "hair": "bob", "colour": "auburn", "detail": "freckles", "eyes": "happy"}
    | {"top": "c1", "bg": "b3", "flag": "fr"},
}
TEAMMATES = ("maya", "tom", "ines")
# What the new student has written on their own list, beside the plan's task (D331): in their words, so in
# their language, unlike the courses, which a timetable names.
ERRANDS = {
    "en": ("E-mail the tutor about exercise 4 today", "Print the past paper tomorrow"),
    "fr": ("Écrire au tuteur, exercice 4 aujourd'hui", "Imprimer l'annale demain"),
    "it": ("Scrivere al tutor per l'esercizio 4 oggi", "Stampare la prova d'esame domani"),
    "es": ("Escribir al tutor por el ejercicio 4 hoy", "Imprimir el examen de práctica mañana"),
}
# What they are preparing beside the exams, nine days away: its page in Headquarters, its tab on Today (D375).
PROJECT = {
    "en": "Group presentation",
    "fr": "Présentation en groupe",
    "it": "Presentazione di gruppo",
    "es": "Presentación en grupo",
}
ADJECTIVES = ("calm", "brave", "quick", "bright", "keen", "bold", "wise", "sunny", "clever", "merry")
ANIMALS = ("otter", "fox", "owl", "lynx", "panda", "heron", "koala", "tiger", "whale", "robin")


def sample_path(name: str = "sample-semester.ics") -> Path:
    """A sample timetable: next to the package in a checkout (an editable install),
    or in the working directory (a host that installs the package and starts the
    command from the repository)."""
    for root in (Path(__file__).resolve().parents[2], Path.cwd()):
        found = root / "examples" / name
        if found.exists():
            return found
    raise FileNotFoundError(f"the demo needs the repository's examples/{name}")


@dataclass(frozen=True)
class Showcase:
    """What `cps demo` prints and runs on: the classmates, the review page's key, how
    far the timetable was moved, and the student made for this computer, if any."""

    people: dict[str, str]  # handle -> token
    crew: str  # chloe's group, which invites each new student while it has room
    admin: str  # the review page's key, for this demo store only
    weeks: int  # the sample timetable moved by this many weeks
    you: str | None = None  # @alex's plan token, on a demo of one's own
    group: str | None = None  # @alex's study group
    first_year: str | None = None  # @sam's plan token, a first-year student (D182)

    def clock(self) -> datetime:
        return datetime.now(UTC)

    @property
    def first(self) -> date:
        return FIRST + timedelta(weeks=self.weeks)

    def first_of(self, year: Year) -> date:
        """The first Monday of `year`'s sample, as moved here (D182)."""
        return year.first + timedelta(weeks=self.weeks)

    def save(self, where: Path) -> None:
        (where / MARKER).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, where: Path) -> Showcase | None:
        """The demo in `where`; None if there is none; `Outdated` if the marker was
        written by another version of this command (AUDIT item 50)."""
        marker = where / MARKER
        if not marker.exists():
            return None
        try:
            return cls(**json.loads(marker.read_text(encoding="utf-8")))
        except (TypeError, ValueError) as error:
            raise Outdated(f"{marker} was written by another version of cps demo") from error


class Outdated(Exception):
    """A demo store made by another version of `cps demo`: its own, so safe to make
    again, but not readable as this version's."""


def weeks_for(today: date) -> int:
    """Whole weeks to move the sample timetable so that `today` is in its eighth week."""
    monday = today - timedelta(days=today.weekday())
    return (monday - EIGHTH).days // 7


_DATED = re.compile(rb"^(DTSTART|DTEND|EXDATE|RDATE|RECURRENCE-ID)([^:\r\n]*):([0-9TZ,]+)", re.MULTILINE)
_UNTIL = re.compile(rb"UNTIL=(\d{8})")


def shifted(ics: bytes, weeks: int) -> bytes:
    """The calendar with every event date moved by `weeks` whole weeks: weekdays,
    times as written (local with a TZID, UTC with a Z), time zones and titles
    unchanged. Repetitions end later by as much (UNTIL), and so do their exceptions."""

    def move(stamp: bytes) -> bytes:
        day = datetime.strptime(stamp[:8].decode(), "%Y%m%d").date() + timedelta(weeks=weeks)
        return day.strftime("%Y%m%d").encode() + stamp[8:]

    def line(found: re.Match[bytes]) -> bytes:
        values = b",".join(move(v) for v in found.group(3).split(b","))
        return found.group(1) + found.group(2) + b":" + values

    moved = _DATED.sub(line, ics)
    return _UNTIL.sub(lambda m: b"UNTIL=" + move(m.group(1)), moved)


# --------------------------------------------------------------------------- #
# Pages of notes, drawn without an image library: lined paper and "handwriting"
# --------------------------------------------------------------------------- #


def page_png(rng: random.Random, width: int = 480, height: int = 640) -> bytes:
    """A photo-like page of notes: ruled paper, a red margin, a title underlined in
    red, and lines of ink in word-sized strokes. A valid PNG, made with zlib."""
    paper, rule, margin = b"\xfb\xfa\xf4", b"\xcf\xdc\xef", b"\xe9\xa3\xa3"
    ink, red = b"\x1c\x2a\x6b", b"\xb0\x30\x2f"
    rows = [bytearray(paper * width) for _ in range(height)]
    for y in range(40, height, 32):
        rows[y][:] = rule * width
    for row in rows:
        row[56 * 3 : 58 * 3] = margin * 2

    def stroke(x0: int, x1: int, y: int, colour: bytes, thick: int = 2) -> None:
        for dy in range(thick):
            if 0 <= y + dy < height:
                rows[y + dy][x0 * 3 : x1 * 3] = colour * (x1 - x0)

    title_end = 80 + rng.randint(140, 260)
    stroke(72, title_end, 24, red, 3)
    stroke(72, title_end, 32, red, 1)
    for line in range(1, (height - 40) // 32):
        if rng.random() < 0.18:
            continue  # a blank line
        x = 72 + (24 if rng.random() < 0.25 else 0)
        end = width - 30 - rng.randint(0, 200)
        y = 40 + line * 32 - 11
        while x < end:
            word = rng.randint(14, 58)
            stroke(x, min(x + word, end), y + rng.randint(-2, 2), ink, 2)
            x += word + rng.randint(6, 12)
    raw = b"".join(b"\x00" + bytes(row) for row in rows)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


# --------------------------------------------------------------------------- #
# The store
# --------------------------------------------------------------------------- #

# What a classmate's session says was done, every other one (D158: what can be vouched
# for); chosen by the session's place in turn, so the seeded draws stay as they were.
DONE_LINES = (
    "Exercises 1 to 6 of the sheet; stuck on the fifth.",
    "Went through the lecture again and rewrote the two proofs.",
    "One past paper, timed, then marked against the solutions.",
    "Read the chapter and wrote a one-page summary.",
)
SIMPLE = (
    "A matrix can stretch some directions without turning them; those are its eigenvectors.",
    "A p-value is how surprising the data would be if nothing were going on.",
    "A series converges when its terms shrink fast enough for the sum to settle.",
)
CARDS = (
    ("What is an eigenvalue of A?", "A number λ such that Av = λv for some vector v other than zero."),
    ("How do you find the eigenvalues?", "Solve det(A − λI) = 0, the characteristic polynomial."),
    ("When is A diagonalisable?", "When it has n linearly independent eigenvectors."),
    ("Trace of A in eigenvalues?", "The sum of the eigenvalues, with multiplicity."),
    ("Determinant of A in eigenvalues?", "The product of the eigenvalues."),
    ("A symmetric real matrix is…", "Orthogonally diagonalisable: A = Q D Qᵀ."),
)
# D101: Algebra 3's program as a syllabus lists it, and a teammate's notes as text, so
# a course in the demo has materials to make cards from. Made up for the demo.
ALGEBRA_PROGRAM = "\n".join(
    f"Week {n}: {topic}"
    for n, topic in enumerate(
        (
            "Vector spaces, subspaces, bases",
            "Linear maps, kernel and image",
            "Rank-nullity theorem",
            "Matrices of a linear map, change of basis",
            "Determinants",
            "Eigenvalues and eigenvectors",
            "Diagonalisation",
            "Inner products and orthogonality",
            "Gram-Schmidt and orthogonal projections",
            "Symmetric matrices, the spectral theorem",
            "Quadratic forms",
            "Revision",
        ),
        1,
    )
)
# D399: what those topics rest on, as the small model would say it of a class's course: written for the demo,
# which asks no model anything.
ALGEBRA_RESTS = (
    ("Linear maps, kernel and image", "Vector spaces, subspaces, bases", "kernel and image are subspaces"),
    ("Rank-nullity theorem", "Linear maps, kernel and image", "it counts the dimensions of the two"),
    (
        "Matrices of a linear map, change of basis",
        "Linear maps, kernel and image",
        "a matrix writes a linear map in a basis",
    ),
    (
        "Determinants",
        "Matrices of a linear map, change of basis",
        "it tells whether a matrix can be inverted",
    ),
    ("Eigenvalues and eigenvectors", "Determinants", "eigenvalues are where a determinant is zero"),
    ("Eigenvalues and eigenvectors", "Linear maps, kernel and image", "an eigenvector lies in a kernel"),
    ("Diagonalisation", "Eigenvalues and eigenvectors", "a basis made of eigenvectors"),
    (
        "Diagonalisation",
        "Matrices of a linear map, change of basis",
        "changing basis makes the matrix diagonal",
    ),
    (
        "Inner products and orthogonality",
        "Vector spaces, subspaces, bases",
        "lengths and angles on a vector space",
    ),
    (
        "Gram-Schmidt and orthogonal projections",
        "Inner products and orthogonality",
        "each step takes away a projection",
    ),
    ("Symmetric matrices, the spectral theorem", "Diagonalisation", "a symmetric matrix can be diagonalised"),
    (
        "Symmetric matrices, the spectral theorem",
        "Inner products and orthogonality",
        "its eigenvectors are orthogonal",
    ),
    ("Quadratic forms", "Symmetric matrices, the spectral theorem", "each has a symmetric matrix"),
)
GROUP_NOTES = """Kernel: the vectors that A sends to zero
Image: the vectors Av for every v
Rank = the dimension of the image

Q: What does the rank-nullity theorem say?
A: rank(A) + dim ker(A) = number of columns.

Eigenvalue: a number λ such that Av = λv for some vector v other than zero
A matrix is **diagonalisable** when it has a basis of eigenvectors.
"""
CARDS_ANALYSIS = (
    ("ε-δ definition of a limit", "For every ε > 0 there is δ > 0 with 0 < |x − a| < δ ⇒ |f(x) − L| < ε."),
    ("When does Σ 1/n^α converge?", "When α > 1."),
    ("Ratio test", "If |u(n+1)/u(n)| → ℓ < 1 the series converges; if ℓ > 1 it diverges."),
    # D307: formulas, for the game that leaves a piece of one out.
    ("Taylor's formula at 0, to order two", r"$f(x) = f(0) + f'(0)x + \frac{f''(0)}{2}x^2 + o(x^2)$"),
    ("Integration by parts", r"$\int_a^b u'v\,dx = [uv]_a^b - \int_a^b uv'\,dx$"),
    ("Derivative of a quotient", r"$\left(\frac{u}{v}\right)' = \frac{u'v - uv'}{v^2}$"),
    ("Sum of a geometric series", r"When $|q| < 1$, $\sum_{n=0}^{\infty} q^n = \frac{1}{1-q}$"),
    ("Length of a graph", r"$L = \int_a^b \sqrt{1 + f'(x)^2}\,dx$"),
    ("Cauchy-Schwarz inequality", r"$|\langle x, y\rangle| \le \|x\|\,\|y\|$"),
)


# D182: a first-year student's made-up material. The program and the cards are a generic
# first course in linear algebra, written for the demo, not taken from any school's text.
ALGEBRA_1_PROGRAM = "\n".join(
    f"Week {n}: {topic}"
    for n, topic in enumerate(
        (
            "Vectors in the plane and in space",
            "Systems of linear equations",
            "Gaussian elimination",
            "Matrices and their operations",
            "Vector spaces and subspaces",
            "Linear independence, bases and dimension",
            "Linear maps",
            "Kernel and image",
            "The matrix of a linear map",
            "Determinants",
            "Eigenvalues and eigenvectors",
            "Revision",
        ),
        1,
    )
)
ALGEBRA_1_RESTS = (
    ("Gaussian elimination", "Systems of linear equations", "row operations keep the solutions"),
    ("Matrices and their operations", "Systems of linear equations", "a system written as a matrix"),
    ("Vector spaces and subspaces", "Vectors in the plane and in space", "the same two operations"),
    (
        "Linear independence, bases and dimension",
        "Vector spaces and subspaces",
        "a basis is of a space or a subspace",
    ),
    (
        "Linear independence, bases and dimension",
        "Gaussian elimination",
        "elimination finds the independent ones",
    ),
    ("Linear maps", "Vector spaces and subspaces", "a map between two spaces"),
    ("Kernel and image", "Linear maps", "what the map sends to zero, and what it reaches"),
    ("Kernel and image", "Gaussian elimination", "the kernel is a system to solve"),
    ("The matrix of a linear map", "Linear maps", "the map written in a basis"),
    ("The matrix of a linear map", "Linear independence, bases and dimension", "coordinates in a basis"),
    ("Determinants", "Matrices and their operations", "a number made of a matrix"),
    ("Eigenvalues and eigenvectors", "Determinants", "eigenvalues are where a determinant is zero"),
    ("Eigenvalues and eigenvectors", "Kernel and image", "an eigenvector lies in a kernel"),
)
CARDS_ALGEBRA_1 = (
    ("What is a linear combination of v and w?", "A vector av + bw, for numbers a and b."),
    (
        "When are vectors linearly independent?",
        "When the only combination giving zero has every coefficient zero.",
    ),
    ("What do row operations keep?", "The solutions of the system."),
    ("When is a square matrix invertible?", "When its determinant is not zero."),
    ("The dimension of a vector space?", "The number of vectors in any of its bases."),
    (
        "The rank of a matrix?",
        "The number of its linearly independent columns, as many as its independent rows.",
    ),
)


@dataclass(frozen=True)
class Year:
    """A year of study a demo student is in (D182): its sample timetable, the courses the
    student plans, and the made-up material for them."""

    key: str
    sample: str  # the timetable in examples/, and its name in the store, moved
    first: date  # the sample's first Monday
    courses: tuple[str, ...]  # the courses the student's plan has
    algebra: str  # the course with topics, cards and the group's notes
    analysis: str  # the course with the second set of cards
    other: str  # a third course, which a classmate is studying now
    task: tuple[str, str]  # a task due soon, and its course
    program: str  # the algebra course's topics
    rests: tuple[tuple[str, str, str], ...]  # what they rest on: a topic, one before it, why (D399)
    cards: tuple[tuple[str, str], ...]  # the algebra course's cards
    programme: str  # the student's programme on their profile
    template: str  # the model semester's file in the store


YEARS = {
    "2": Year(
        "2",
        "sample-semester.ics",
        FIRST,
        COURSES,
        "Algebra 3",
        "Analysis 3",
        "Advanced Statistics",
        ("Statistics report", "Advanced Statistics"),
        ALGEBRA_PROGRAM,
        ALGEBRA_RESTS,
        CARDS,
        "L2 Mathématiques",
        TEMPLATE,
    ),
    "1": Year(
        "1",
        "sample-year1.ics",
        date(2026, 9, 7),
        ("Algebra 1", "Analysis 1", "Probability Theory"),
        "Algebra 1",
        "Analysis 1",
        "Probability Theory",
        ("Probability problem set", "Probability Theory"),
        ALGEBRA_1_PROGRAM,
        ALGEBRA_1_RESTS,
        CARDS_ALGEBRA_1,
        "L1 Mathématiques",
        "semester-1.json",
    ),
}
DEFAULT_YEAR = "2"  # the demo as it was before D182, for a start that names no year


def year_of(key: str | None) -> Year:
    """The year a start asked for; the default for anything else."""
    return YEARS.get(str(key or ""), YEARS[DEFAULT_YEAR])


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=UTC)


def _free_handle(where: Path, base: str) -> str:
    """`base`, or `base` with the first number that makes it free."""
    store = Store(where)
    for n in range(1, 1000):
        handle = base if n == 1 else f"{base}{n}"
        if social.profile_by_handle(store, handle) is None:
            return handle
    return f"{base}{secrets.randbelow(10**6)}"


def _drawn(face: dict[str, str], current: service.Subscription) -> service.Subscription:
    """A classmate's avatar (D153), kept as a student keeps theirs."""
    return service.set_avatar(current, face)


def _join(where: Path, token: str, handle: str, university: str, programme: str, bio: str = "") -> str:
    form = {"handle": handle, "university": university, "programme": programme, "bio": bio, "old_enough": "1"}
    return str(service.save_profile(where, token, form)["handle"])


def _logged(
    where: Path,
    sub: service.Subscription,
    course: str,
    days: tuple[date, date],
    rng: random.Random,
    share: tuple[str, ...],
    rate: float = 0.45,
) -> tuple[service.Subscription, list[social.Post]]:
    """Sessions logged on about `rate` of the days, shared as `share` says."""
    posts: list[social.Post] = []
    day, end = days
    while day < end:
        if rng.random() < rate:
            form = {
                "course": course,
                "title": rng.choice(["Exercises", "Lecture notes, again", "Past paper", "Reading"]),
                "effort": str(rng.randint(3, 9)),
                "progress": str(rng.randint(2, 5)),
                "minutes": str(rng.choice([40, 50, 60, 90, 120])),
                "visibility": rng.choice(share),
                "note": DONE_LINES[len(posts) // 2 % len(DONE_LINES)] if len(posts) % 2 == 0 else "",
            }
            sub, post = service.log_session(where, sub, form, now=_at(day, rng.randint(8, 18)))
            posts.append(post)
        day += timedelta(days=1)
    service.save_subscription(where, sub)
    return sub, posts


def _semester(ics: bytes, first: date, now: datetime, year: Year) -> service.Subscription:
    """A student's plan with the semester so far reported (done, hard, skipped, or how
    much a self-test recalled), the last two sessions left to answer. Not saved: it is
    the model every new student is copied from (`_template`)."""
    rng = random.Random(2026)
    you = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in year.courses],
        start=first,
        tz="Europe/Paris",
        ics=ics,
        now=_at(first, 6),
        tasks=[
            service.TaskSpec(
                year.task[0],
                (now + timedelta(days=9)).strftime("%Y-%m-%d 18:00"),
                6.0,
                year.task[1],
            )
        ],
        preferences={**service.DEFAULT_PREFERENCES, "weekly_hours": 12.0},
    )
    self_tests = ("review", "first review")
    answered: set[str] = set()
    day = first
    while day < now.date():
        assert you.plan is not None
        plan = service.PlanReport.from_dict(you.plan)
        waiting = [s for s in plan.sessions if datetime.fromisoformat(s.end) < now]
        for s in plan.sessions:
            end = datetime.fromisoformat(s.end)
            sid = service.session_id(s)
            if sid in answered or end.date() != day or s in waiting[-2:]:
                continue
            answered.add(sid)
            draw = rng.random()
            if draw < 0.17:
                outcome = "skipped"
            elif s.kind in self_tests:
                outcome = rng.choice(["some", "most", "most", "all", "forgot"])
            else:
                outcome = "struggled" if draw > 0.88 else "done"
            try:
                you = service.report_session(you, sid, outcome, now=end + timedelta(minutes=10))
            except service.ServiceError:
                continue
        day += timedelta(days=1)
    return you


_MAKING = threading.Lock()


def _template(
    where: Path, first: date, now: datetime, year: Year | None = None
) -> tuple[service.Subscription, service.Subscription]:
    """The models new students and their teammates are copied from, made once and kept
    in the store for half a day: reporting a semester session by session plans it
    again some sixty times, seconds a visitor should not wait for each time. After
    half a day the model is made again, so that the sessions left to answer stay the
    last two. One model per year (D182)."""
    year = year or YEARS[DEFAULT_YEAR]
    path = where / year.template
    with _MAKING:
        if path.exists():
            kept = json.loads(path.read_text(encoding="utf-8"))
            if timedelta(0) <= now - datetime.fromisoformat(kept["made"]) < timedelta(hours=12):
                return (
                    service.Subscription.from_dict(kept["student"]),
                    service.Subscription.from_dict(kept["mate"]),
                )
        sample = where / year.sample
        if not sample.exists():  # a store made before D182 has the second year's only
            sample.write_bytes(shifted(sample_path(year.sample).read_bytes(), (first - year.first).days // 7))
        ics = sample.read_bytes()
        student = _semester(ics, first, now, year)
        mate = service.new_subscription(
            subjects=[service.SubjectSpec(year.algebra, None, familiarity=3)],
            start=first,
            tz="Europe/Paris",
            ics=ics,
            now=_at(first, 6),
            preferences=service.DEFAULT_PREFERENCES,
        )
        made = {"made": now.isoformat(), "student": student.to_dict(), "mate": mate.to_dict()}
        path.write_text(json.dumps(made), encoding="utf-8")
        return student, mate


def _copy(where: Path, model: service.Subscription) -> service.Subscription:
    """`model` as a plan of its own: a new token, made now, everything else the same. Its first day is behind
    it, as its weeks of sessions say, whatever the hour it is looked at (AUDIT 324)."""
    now = datetime.now(UTC)
    copy = replace(model, token=secrets.token_urlsafe(24), created=now.isoformat(timespec="seconds"))
    copy = service.first_day_later(copy, now)
    service.save_subscription(where, copy)
    return copy


def _diary(
    where: Path,
    you: service.Subscription,
    first: date,
    now: datetime,
    rng: random.Random,
    courses: tuple[str, ...] = COURSES,
) -> service.Subscription:
    """Focus sessions logged two or three times a week, shared as the student chose."""
    day = first
    while day < now.date():
        if day.weekday() in (1, 3, 5) and rng.random() < 0.7:
            form = {
                "course": rng.choice(courses),
                "title": rng.choice(["Problem sheet", "Past paper", "Chapter summary", "Exercises"]),
                "effort": str(rng.randint(4, 8)),
                "progress": str(rng.randint(2, 5)),
                "minutes": str(rng.choice([35, 45, 50, 60, 75, 90])),
                "visibility": rng.choice(["followers", "everyone", "me"]),
                "simple": "" if rng.random() < 0.6 else rng.choice(SIMPLE),
            }
            you, _ = service.log_session(where, you, form, now=_at(day, 15, rng.randint(0, 59)))
        day += timedelta(days=1)
    service.save_subscription(where, you)
    return you


def seed_world(where: Path, real_now: datetime | None = None) -> Showcase:
    """The shared world in `where` (an empty directory): five classmates with five
    weeks of sessions, two explanations, four sets of notes marked helpful, kudos
    and comments, and chloe's group, which invites new students."""
    rng = random.Random(2026)
    now = real_now or datetime.now(UTC)
    weeks = weeks_for(now.date())
    first = FIRST + timedelta(weeks=weeks)
    for year in YEARS.values():  # what every student here is planned on, one per year
        (where / year.sample).write_bytes(shifted(sample_path(year.sample).read_bytes(), weeks))
    store = Store(where)
    # Made now, so that no visitor waits for them: each year's model (D182).
    _student, mate = _template(where, first, now)
    _template(where, YEARS["1"].first + timedelta(weeks=weeks), now, YEARS["1"])

    people: dict[str, str] = {}
    subs: dict[str, service.Subscription] = {}
    for handle, university, programme, _course, bio in PEOPLE:
        plan = _copy(where, mate)
        _join(where, plan.token, handle, university, programme, bio)
        drawn = service.update_subscription(where, plan.token, functools.partial(_drawn, FACES[handle]))
        assert drawn is not None
        service.share_flag(where, drawn)
        plan = drawn
        people[handle] = plan.token
        subs[handle] = plan
    posts = []
    for handle, _uni, _prog, course, _bio in PEOPLE:
        days = (max(first, now.date() - timedelta(weeks=5)), now.date())
        subs[handle], made = _logged(where, subs[handle], course, days, rng, ("everyone", "followers"))
        posts += made

    explain = [
        service.post_explanation(
            where,
            subs["sofia"],
            {
                "concept": "Why the Black Death raised wages",
                "course": "Historia Medieval",
                "text": "Imagine half the workers in your town disappear overnight. The fields still need "
                "harvesting, so the ones left can ask for more. Landlords competed for workers, and in many "
                "places wages rose for a generation.",
                "visibility": "everyone",
            },
            now=now - timedelta(hours=26),
        ),
        service.post_explanation(
            where,
            subs["lena"],
            {
                "concept": "Big-O notation",
                "course": "Algorithmen und Datenstrukturen",
                "text": "It says how the work grows when the input grows, not how long it takes. Twice the "
                "names in an unsorted list, twice the work: O(n). In a sorted phone book you halve the pages "
                "each time: twice the names, one more step, O(log n).",
                "visibility": "everyone",
            },
            now=now - timedelta(hours=50),
        ),
    ]

    def notes(who: str, course: str, title: str, note: str, pages: int, hours: int) -> social.Post:
        return service.post_notes(
            where,
            subs[who],
            {"course": course, "title": title, "note": note, "own_work": "1"},
            [page_png(rng) for _ in range(pages)],
            now=now - timedelta(hours=hours),
        )

    library = [
        notes("marco", "Analysis 3", "Limits and series: the definitions", "ε-δ and every test.", 2, 70),
        notes("lena", "Algebra 3", "Diagonalise: the method in 4 steps", "", 1, 30),
        notes("chloe", "Algebra 3", "Eigenvalues on one page", "Definitions and one worked example.", 2, 40),
        notes("sofia", "Historia Medieval", "Peste negra y salarios", "Fechas y causas.", 1, 20),
    ]
    helpful = {
        0: ("lena", "chloe", "noah"),
        1: ("marco", "sofia"),
        2: ("marco", "lena", "sofia"),
        3: ("noah",),
    }
    for index, who in helpful.items():
        for handle in who:
            service.toggle_kudos(where, people[handle], library[index].id, now=now - timedelta(hours=2))
    for post in [*explain, *rng.sample(posts, min(14, len(posts)))]:
        for handle in rng.sample(list(people), 3):
            if people[handle] != social.get_post(store, post.id).token:  # type: ignore[union-attr]
                with contextlib.suppress(service.InvalidInput):  # not visible to them, or their own
                    if post.kind == "session":  # a session's reactions (D108)
                        kind = rng.choice(social.REACTIONS)
                        service.react(where, people[handle], post.id, kind, now=now - timedelta(hours=1))
                    else:
                        service.toggle_kudos(where, people[handle], post.id, now=now - timedelta(hours=1))
    service.add_comment(
        where, people["noah"], explain[0].id, "I study psychology and this made complete sense."
    )
    service.add_comment(
        where, people["marco"], library[2].id, "The trace and determinant check saved me today."
    )

    # D231, D232: two of them opened their sky to friends and decorated it, so a student here
    # can visit one and leave a comet. The others' stay closed until they say yes.
    for handle, kinds in (("sofia", ("planet", "moon", "comet")), ("lena", ("moon", "planet"))):
        _decorated(where, people[handle], kinds, now)

    crew = service.create_group(
        where, people["chloe"], {"name": "Exam crew", "goal": "15"}, now=now - timedelta(days=3)
    )
    showcase = Showcase(
        people=people, crew=crew.id, admin=f"demo-review-{secrets.token_hex(12)}", weeks=weeks
    )
    showcase.save(where)
    return showcase


def _decorated(where: Path, token: str, kinds: tuple[str, ...], now: datetime) -> None:
    """A classmate's sky opened to friends (D232), its past self-tests answered so that its
    weeks are lit (D226), with `kinds` placed in its empty space (D231), clear of its stars as
    the map draws them; one their level has not unlocked is left out."""
    from .web import starchart  # where the map draws each star, pure arithmetic

    rng = random.Random(token)
    current = service.load_subscription(where, token)
    assert current is not None and current.plan is not None
    for s in service.PlanReport.from_dict(current.plan).sessions:
        end = datetime.fromisoformat(s.end)
        if s.kind in ("review", "first review") and end < now - timedelta(days=1):
            with contextlib.suppress(service.ServiceError):
                recalled = rng.choice(("some", "most", "most", "all"))
                current = service.report_session(
                    current, service.session_id(s), recalled, now=end + timedelta(minutes=10)
                )
    service.save_subscription(where, current)
    view = service.chart_view(where, current, now)
    named = (
        [{"name": c["course"], "weeks": [s["week"] for s in c["stars"]]} for c in view["courses"]]
        if view
        else []
    )
    taken = [star for side in starchart.chart(named)["sides"] for star in side["stars"]]
    spots = service.decor_spots(current, taken)
    for kind, at in zip(kinds, spots[3::5], strict=False):

        def place(
            sub: service.Subscription, kind: str = kind, at: tuple[int, int] = at
        ) -> service.Subscription:
            return service.place_decoration(where, sub, kind, *at, taken=taken)

        with contextlib.suppress(service.InvalidInput):
            service.update_subscription(where, token, place)
    service.update_subscription(where, token, lambda sub: service.set_sky_open(sub, True))


@dataclass(frozen=True)
class Student:
    token: str
    handle: str
    group: str


# D209: a made-up Moodle, so the demo shows a course already read and planned (D208) and
# "Read it again" works: the algebra course of each year, a section a week with its
# lecture's notes and exercise sheet, and a past paper. Its files are short Markdown, read
# by the same rules as a student's own. Any other site goes to the real web service.
DEMO_MOODLE = "https://moodle.example.edu"
DEMO_KEY = "feedfacecafebeefdeadbeef00c0ffee"  # made up; the demo's students already gave it
DEMO_COURSES = {"2": 4021, "1": 1011}  # the algebra course's number, by year
_DEMO_FILE = re.compile(r"/webservice/pluginfile\.php/(\d+)/mod_resource/content/0/([a-z0-9-]+\.(?:md|pdf))")


# D211: the made-up Moodle's other courses, so a key finds a student's whole list and "Plan all
# my courses" has something to plan: both years', as a second-year student's Moodle still lists
# their first year. Their topics are a course's usual ones, written for the demo.
_DEMO_OTHERS: dict[int, tuple[str, tuple[str, ...]]] = {
    4022: (
        "Advanced Statistics",
        (
            "Estimators and their bias",
            "Confidence intervals",
            "Hypothesis tests",
            "Linear regression",
            "Analysis of variance",
            "Non-parametric tests",
        ),
    ),
    4023: (
        "Analysis 3",
        (
            "Metric spaces",
            "Continuity and compactness",
            "Differentiation in several variables",
            "Implicit functions",
            "Multiple integrals",
            "Change of variables",
        ),
    ),
    1012: (
        "Analysis 1",
        (
            "Real numbers",
            "Sequences and limits",
            "Series",
            "Continuous functions",
            "Derivatives",
            "Integrals",
        ),
    ),
    1013: (
        "Probability Theory",
        (
            "Events and probability",
            "Conditional probability",
            "Random variables",
            "Expectation and variance",
            "Common distributions",
            "The law of large numbers",
        ),
    ),
}
DEMO_USER = 7  # the student's number on the made-up Moodle, as its site information gives it
# D212: two of them kept as many teachers keep theirs, a section per topic and no week named,
# so the demo shows a course planned in its order and spread over its weeks of lectures.
DEMO_IN_ORDER = frozenset({4022, 1013})


def _demo_topics(number: int) -> list[str]:
    if number in _DEMO_OTHERS:
        return list(_DEMO_OTHERS[number][1])
    study = next(y for key, y in YEARS.items() if DEMO_COURSES[key] == number)
    return [line.split(": ", 1)[1] for line in study.program.splitlines()]


def _demo_list() -> list[dict]:
    """What `core_enrol_get_users_courses` answers on the made-up Moodle: every course, with
    a name and a code as a university's Moodle writes them."""
    names = {DEMO_COURSES[key]: y.algebra for key, y in YEARS.items()}
    names.update({number: name for number, (name, _topics) in _DEMO_OTHERS.items()})
    return [
        {"id": number, "fullname": f"{name} · 2026–27", "shortname": f"MATH-{number}", "visible": 1}
        for number, name in sorted(names.items())
    ]


def _demo_contents(number: int) -> list[dict]:
    """What `core_course_get_contents` answers for the made-up course."""

    files = f"{DEMO_MOODLE}/webservice/pluginfile.php"

    def resource(cmid: int, name: str, filename: str, size: int) -> dict:
        return {
            "id": cmid,
            "name": name,
            "modname": "resource",
            "url": f"{DEMO_MOODLE}/mod/resource/view.php?id={cmid}",
            "contents": [
                {
                    "type": "file",
                    "filename": filename,
                    "filesize": size,
                    "fileurl": f"{files}/{number}/mod_resource/content/0/{filename}",
                }
            ],
        }

    # D308: the algebra courses' drawings, a PDF whose figures the games ask about.
    drawings = (
        [
            resource(number * 100 + 2, "The lectures' drawings", "drawings.pdf", len(demo_drawings())),
            resource(number * 100 + 3, "Lecture notes on linear maps", "notes.pdf", len(demo_notes())),
        ]
        if number in DEMO_COURSES.values()
        else []
    )
    general = {
        "id": 0,
        "name": "General",
        "section": 0,
        "modules": [
            {
                "id": number * 100,
                "name": "Announcements",
                "modname": "forum",
                "url": f"{DEMO_MOODLE}/mod/forum/view.php?id={number * 100}",
            },
            {
                "id": number * 100 + 1,
                "name": "Course guide",
                "modname": "page",
                "url": f"{DEMO_MOODLE}/mod/page/view.php?id={number * 100 + 1}",
            },
            *drawings,
        ],
    }
    out = [general]
    topics = _demo_topics(number)
    by_topic = number in DEMO_IN_ORDER
    for n, topic in enumerate(topics, 1):
        cmid = number * 100 + n * 10
        lecture = f"Slides · {topic}" if by_topic else f"Lecture {n} · {topic}"
        modules = [resource(cmid, lecture, f"lecture-{n:02d}.md", 2400)]
        if n < len(topics):
            sheet = f"Exercises · {topic}" if by_topic else f"Exercise sheet {n}"
            modules.append(resource(cmid + 1, sheet, f"exercises-{n:02d}.md", 1200))
        out.append(
            {"id": n, "name": topic if by_topic else f"Week {n} · {topic}", "section": n, "modules": modules}
        )
    out.append(
        {
            "id": len(topics) + 1,
            "name": "Exams",
            "section": len(topics) + 1,
            "modules": [resource(number * 100 + 99, "Past exam 2025", "past-exam-2025.md", 1800)],
        }
    )
    return out


def slides_pdf(slides: Sequence[tuple[str, Sequence[tuple]]]) -> bytes:
    """A small PDF of slides, each a title and what is drawn on it, for the demo and the tests of the
    figures (D308): ("line", x0, y0, x1, y1), ("arrow", …), ("oval", x, y, half width, half height) and
    ("text", x, y, size, words), on a page 960 wide and 540 high, from its lower left corner."""

    def draw(step: tuple) -> str:
        kind, *v = step
        if kind == "text":
            x, y, size, words = v
            said = str(words).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            return f"BT /F {size} Tf {x} {y} Td ({said}) Tj ET"
        if kind == "oval":
            x, y, a, b = v
            points = [
                (x + a * math.cos(k * math.pi / 24), y + b * math.sin(k * math.pi / 24)) for k in range(48)
            ]
            path = " ".join(f"{px:.1f} {py:.1f} {'l' if k else 'm'}" for k, (px, py) in enumerate(points))
            return f"{path} s"
        x0, y0, x1, y1 = v
        line = f"{x0} {y0} m {x1} {y1} l S"
        if kind == "arrow":
            turn = math.atan2(y1 - y0, x1 - x0)
            for side in (2.6, -2.6):
                px, py = x1 + 16 * math.cos(turn + side), y1 + 16 * math.sin(turn + side)
                line += f" {x1} {y1} m {px:.1f} {py:.1f} l S"
        return line

    return _pdf(
        [
            "\n".join(["3 w", *(draw(step) for step in [("text", 50, 480, 30, title), *steps])])
            for title, steps in slides
        ],
        (960, 540),
    )


def notes_pdf(paragraphs: Sequence[str]) -> bytes:
    """A small PDF of lecture notes, as LaTeX sets them, for the demo and the tests of what a lecture says
    (D327): its paragraphs, each of a few lines, **bold** and *italic*, twelve to a page."""
    pages = []
    for first in range(0, len(paragraphs), 12):
        steps, y = [], 770
        for paragraph in paragraphs[first : first + 12]:
            for line in paragraph.split("\n"):
                runs = []
                for k, part in enumerate(re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", line.strip())):
                    if part:
                        font = "F" if not k % 2 else "B" if part.startswith("**") else "I"
                        said = part.strip("*") if k % 2 else part
                        said = said.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                        runs.append(f"/{font} 11 Tf ({said}) Tj")
                steps.append(f"BT 72 {y} Td {' '.join(runs)} ET")
                y -= 14
            y -= 16
        pages.append("\n".join(steps))
    return _pdf(pages, (595, 842))


def _pdf(drawn: Sequence[str], size: tuple[int, int]) -> bytes:
    """A PDF of pages, each what it draws, in Helvetica (F), its bold (B) and its italic (I)."""
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>"
    bodies: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",  # the pages' list, once they are numbered
        *(font % name for name in (b"Helvetica", b"Helvetica-Bold", b"Helvetica-Oblique")),
    ]
    pages = []
    for page in drawn:
        content = page.encode("cp1252")
        bodies.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
        pages.append(len(bodies) + 1)
        bodies.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
            b"/Resources << /Font << /F 3 0 R /B 4 0 R /I 5 0 R >> >> >>" % (*size, len(bodies))
        )
    kids = " ".join(f"{n} 0 R" for n in pages)
    bodies[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode()
    out = b"%PDF-1.4\n"
    places = []
    for n, body in enumerate(bodies, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    table = "".join(f"{at:010d} 00000 n \n" for at in places)
    start = len(out)
    out += f"xref\n0 {len(bodies) + 1}\n0000000000 65535 f \n{table}".encode()
    return out + f"trailer << /Size {len(bodies) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()


NOTES = """
**Definition 1.** A *linear map* is a map between two vector spaces that keeps
sums and multiples: f(au + bv) = a f(u) + b f(v).

**Definition 2.** The *kernel* of a linear map f is the set of the vectors that f sends
to the zero vector.

**Definition 3.** The *image* of a linear map f is the set of the vectors f(v), for every v
of the space it starts from.

**Definition 4.** The *rank* of a linear map is the dimension of the set of its values.

**Theorem 5 (Rank theorem).** For a linear map that starts from a space of finite
dimension, that dimension is the one of its kernel plus the one of its image.

**Definition 6.** A family of vectors is *linearly independent* if the only combination
of them that gives zero has all its coefficients zero.

**Definition 7.** A *basis* of a space is a family that generates it, and in which no vector
is a combination of the others.

**Theorem 8 (Spectral theorem).** A real symmetric matrix is diagonal in some
orthonormal family of its eigenvectors.

**Theorem 9 (Cayley-Hamilton theorem).** Every square matrix is a zero of its own
characteristic polynomial.

**Definition 10.** An *eigenvector* of f is a vector v, not zero, that f only stretches:
f(v) = av. The number a is the *eigenvalue* that goes with it.

Two square matrices are **similar** when they are the same map written in two
families of vectors, and similar matrices have the same determinant.

**Theorem 11 (Steinitz exchange lemma).** In a space generated by n vectors, no family
of more than n vectors is free.
"""


def demo_notes() -> bytes:
    """The demo's lecture notes: the first definitions and theorems of a course in linear algebra."""
    return notes_pdf(NOTES.strip().split("\n\n"))


DRAWINGS = """
# Adding two vectors
arrow 300 100 560 160 | arrow 300 100 400 330 | arrow 300 100 660 390
line 560 160 660 390 | line 400 330 660 390
text 575 135 20 first vector | text 255 340 20 second vector | text 675 385 20 their sum
# Projection onto a line
line 240 80 760 260 | arrow 300 101 480 400 | arrow 300 101 590 201 | line 480 400 590 201
line 575 228 552 215 | line 552 215 566 193
text 330 410 20 the vector | text 600 170 20 its projection | text 560 310 20 the error
# Kernel and image of a linear map
oval 330 250 130 170 | oval 330 200 60 70 | oval 670 250 130 170 | oval 670 270 80 100
arrow 400 340 600 320 | arrow 385 200 655 170
text 290 385 20 domain | text 302 195 20 kernel | text 625 385 20 codomain | text 642 275 20 image
# An eigenvector keeps its direction
arrow 260 100 720 100 | arrow 300 60 300 420
arrow 300 100 440 190 | arrow 300 100 620 306 | arrow 300 100 350 300 | arrow 300 100 520 380
text 450 165 20 eigenvector | text 635 300 20 its image, longer
text 310 315 20 another vector | text 535 385 20 its image, turned
# One, none or infinitely many solutions
line 90 120 310 360 | line 90 340 310 140 | line 380 120 560 320 | line 420 100 600 300
line 670 120 880 350 | line 672 118 882 348 | line 330 230 350 230
text 130 85 20 lines that cross | text 420 70 20 parallel lines | text 700 85 20 the same line
# The determinant as an area
arrow 260 100 720 100 | arrow 300 60 300 420
line 300 100 520 150 | line 300 100 380 300 | line 520 150 600 350 | line 380 300 600 350
text 530 130 20 first column | text 310 325 20 second column | text 400 215 20 area
"""


@functools.lru_cache(maxsize=1)
def demo_drawings() -> bytes:
    """The demo's lecture drawings: six usual pictures of a first course in linear algebra."""
    slides: list[tuple[str, list[tuple]]] = []
    for row in DRAWINGS.strip().splitlines():
        if row.startswith("# "):
            slides.append((row[2:], []))
            continue
        for step in row.split("|"):
            kind, *rest = step.split()
            numbers = 3 if kind == "text" else 4
            words = [" ".join(rest[3:])] if kind == "text" else []
            slides[-1][1].append((kind, *map(int, rest[:numbers]), *words))
    return slides_pdf(slides)


def _demo_text(number: int, filename: str) -> str:
    topics = _demo_topics(number)
    if filename == "past-exam-2025.md":
        return "# Past exam 2025\n\n" + "\n".join(
            f"{n}. A question on {t.lower()}." for n, t in enumerate(topics[:-1], 1)
        )
    kind, n = filename[:-3].rsplit("-", 1)
    topic = topics[int(n) - 1]
    if kind == "exercises":
        return f"# Exercise sheet {int(n)}\n\n1. Exercises on {topic.lower()}.\n2. One more, harder."
    parts = [p.strip() for p in re.split(r",|\band\b", topic) if p.strip()]
    body = [f"# {parts[0][0].upper()}{parts[0][1:]}", "", f"What {topic.lower()} are, with examples."]
    for part in parts[1:]:
        body += ["", f"## {part[0].upper()}{part[1:]}", "", "A definition, a theorem and its proof."]
    body += ["", "## Worked example", "", "One example solved step by step."]
    return "\n".join(body)


def demo_moodle_call(site: str, key: str, function: str, params: dict | None = None) -> object:
    """Moodle's web service for the made-up Moodle; any other site's is the real one."""
    if site.rstrip("/") != DEMO_MOODLE:
        return service.moodle_call(site, key, function, params)
    if key != DEMO_KEY:
        raise service.MoodleError("Invalid token - token not found", "invalidtoken")
    if function == "core_webservice_get_site_info":
        names = ("core_webservice_get_site_info", "core_course_get_contents", "core_enrol_get_users_courses")
        return {
            "sitename": "Moodle (made up for the demo)",
            "userid": DEMO_USER,
            "functions": [{"name": n} for n in names],
        }
    if function == "core_enrol_get_users_courses" and (params or {}).get("userid") == DEMO_USER:
        return _demo_list()
    number = int((params or {}).get("courseid") or 0)
    known = {*DEMO_COURSES.values(), *_DEMO_OTHERS}
    if function != "core_course_get_contents" or number not in known:
        raise service.MoodleError("Course or activity not accessible.", "requireloginerror")
    return _demo_contents(number)


def demo_moodle_probe(site: str) -> object:
    """D216: what the made-up Moodle says about itself before any sign-in (D175), so a new
    student on the demo sees it found, as a real one is; any other site is asked for real."""
    if site.rstrip("/") != DEMO_MOODLE:
        return service.moodle_public_config(site)
    return {
        "wwwroot": DEMO_MOODLE,
        "httpswwwroot": DEMO_MOODLE,
        "sitename": "Moodle (made up for the demo)",
        "typeoflogin": 1,
        "enablewebservices": 1,
        "enablemobilewebservice": 1,
    }


def demo_fetch_file(url: str, *, limit: int) -> bytes:
    """A file of the made-up Moodle; any other site's is fetched for real."""
    found = _DEMO_FILE.search(url)
    if not url.startswith(DEMO_MOODLE + "/") or found is None:
        return service.fetch_file(url, limit=limit)
    if found.group(2) == "drawings.pdf":
        return demo_drawings()
    if found.group(2) == "notes.pdf":
        return demo_notes()
    return _demo_text(int(found.group(1)), found.group(2)).encode()


def _demo_moodle(where: Path, token: str, study: Year, now: datetime) -> None:
    """The algebra course linked to the made-up Moodle, the key given, the course read and
    planned by the rules (D209)."""
    you = service.load_subscription(where, token)
    if you is None or study.algebra not in service.topic_courses(you):
        return
    index = service.topic_courses(you).index(study.algebra)
    address = f"{DEMO_MOODLE}/course/view.php?id={DEMO_COURSES[study.key]}"
    you = service.link_moodle_course(you, index, {"address": address})
    you = service.connect_moodle_key(you, DEMO_KEY, call=demo_moodle_call, now=now - timedelta(days=3))
    you, _summary = service.read_moodle_course(
        where, you, index, call=demo_moodle_call, fetch=demo_fetch_file, now=now - timedelta(days=3), ai=False
    )
    service.save_subscription(where, you)


def add_student(
    where: Path,
    world: Showcase,
    handle: str | None = None,
    real_now: datetime | None = None,
    seed: int | None = None,
    lang: str | None = None,
    year: str | None = None,
) -> Student:
    """A new student in the world: their plan on the moved sample timetable with the
    semester so far, a profile (`handle`, or a made-up one such as "calm_otter27"),
    three classmates followed and following back, a follow request, kudos and a
    comment on what they shared, a study group with three teammates of their own,
    chloe's invitation while her group has room, and flashcards, some due; in
    `lang`, the visitor's language, when given; in `year`, the first or the second (D182),
    the second when none is named."""
    rng = random.Random(seed if seed is not None else secrets.randbits(32))
    now = real_now or datetime.now(UTC)
    study = year_of(year)
    first = world.first_of(study)
    model, mate_model = _template(where, first, now, study)
    you = _copy(where, model)
    if lang and lang != service.language_of(you):
        # The model is planned in English; a visitor reading French or Italian gets
        # their student planned again in it (D34), what to do in each session included.
        you = service.set_language(you, lang, now=now)
    for line in ERRANDS[service.language_of(you)]:
        you = service.add_todo(you, line, now=now)
    due = now.astimezone(ZoneInfo(you.options["tz"])).date() + timedelta(days=9)
    you, _page = service.add_page(you, f"{PROJECT[service.language_of(you)]} {due.isoformat()}", now=now)
    service.save_subscription(where, you)
    wanted = handle or f"{rng.choice(ADJECTIVES)}_{rng.choice(ANIMALS)}{rng.randint(10, 99)}"
    handle = _join(where, you.token, _free_handle(where, wanted), "Université Lyon 1", study.programme)
    you = _diary(where, you, first, now, rng, study.courses)

    people = world.people
    for other in ("marco", "lena", "sofia"):
        service.follow(where, you.token, other)
        service.answer_follow(where, people[other], handle, accept=True)
        service.follow(where, people[other], handle)
        service.answer_follow(where, you.token, other, accept=True)
    service.follow(where, people["noah"], handle)
    shared = [p for p in social.posts_of(Store(where), you.token, "session") if p.visibility != "me"]
    for post in shared[:4]:
        for other in rng.sample(("marco", "lena", "sofia"), 2):
            kind = rng.choice(social.REACTIONS)  # a session's reactions (D108)
            service.react(where, people[other], post.id, kind, now=now - timedelta(hours=3))
    # Two of them studying now (D108), as the new student arrives: said yes, timer running.
    for other, course, minutes in (("marco", study.algebra, 18), ("lena", study.other, 7)):
        social.set_studying_now(Store(where), people[other], True)
        started = now - timedelta(minutes=minutes)
        social.mark_present(Store(where), people[other], course, started, started + timedelta(minutes=70))
    if shared:
        nice = "Nice one. Same sheet tomorrow for me."
        line = service.add_comment(where, people["marco"], shared[0].id, nice, now=now - timedelta(hours=2))
        # D409: answered, liked, lena was there too, and marco has a challenge for them, while he has room.
        service.add_comment(where, you.token, shared[0].id, "At ten, at the library?", answers=line, now=now)
        service.like_comment(where, people["lena"], line, now)
        talk.say_with(Store(where), you.token, shared[0], ["lena"], now - timedelta(hours=1))
        service.answer_with(where, people["lena"], shared[0].id, True, now)
        with contextlib.suppress(service.InvalidInput):
            service.challenge(where, people["marco"], handle, 120, now)
    # Proof of work (D158): two of their sessions that say what was done, vouched for, on
    # days the plan had a session of their course, so the calendar shows them proven.
    latest = service.load_subscription(where, you.token)
    plan = latest.plan if latest is not None else None
    planned = (
        {(x.start[:10], x.subject) for x in service.PlanReport.from_dict(plan).history} if plan else set()
    )
    said = [p for p in shared if social.says_what_was_done(p)]
    for post in sorted(said, key=lambda p: (p.day, str(p.data.get("course"))) not in planned)[:2]:
        with contextlib.suppress(service.InvalidInput):
            service.toggle_check(where, people["marco"], post.id, now=now - timedelta(hours=2))

    # A study group of their own, four weeks old, with three teammates who keep their
    # sessions to themselves; its goal is what the group usually does, so some weeks
    # are met and some are not.
    since = now - timedelta(weeks=4)
    group = service.create_group(where, you.token, {"name": "Thursday library", "goal": "10"}, now=since)
    mates = []
    for name in TEAMMATES:
        mate = _copy(where, mate_model)
        mates.append(mate)
        mate_handle = _join(
            where, mate.token, _free_handle(where, name), "Université Lyon 1", study.programme
        )
        _logged(where, mate, study.algebra, (since.date(), now.date()), rng, ("me",), rate=0.4)
        service.invite_to_group(where, you.token, group.id, mate_handle, now=since)
        service.answer_group(where, mate.token, group.id, True, now=since)
    weeks = service.group_view(where, you, group.id, now)["weeks"]  # type: ignore[index]
    done = sorted(w["hours"] for w in weeks[:-1]) or [10.0]
    goal = max(1.0, round(done[len(done) // 2] * 2) / 2)
    service.change_group(where, you.token, group.id, {"name": "Thursday library", "goal": str(goal)})
    # D204: the group's list, a few lines its members wrote this week, one already ticked off.
    tomorrow = (now + timedelta(days=1)).date().isoformat()
    written = now - timedelta(hours=5)
    for who, text, day in (
        (mates[0], "Book a room in the library for Thursday", tomorrow),
        (you, f"Bring the {study.algebra} past paper", ""),
        (mates[1], "Ask about exercise 4 of the tutorial", ""),
        (mates[2], "Share the **summary** of last week's lecture", ""),
    ):
        line = service.add_group_line(where, who.token, group.id, {"text": text, "day": day}, now=written)
    service.change_group_line(where, mates[0].token, group.id, line, "tick", now=now - timedelta(hours=1))
    with contextlib.suppress(service.InvalidInput):  # her group is full
        service.invite_to_group(where, people["chloe"], world.crew, handle, now=now - timedelta(days=1))

    service.add_cards(
        where,
        you,
        {"course": study.algebra, "paste": "\n".join(f"{q}\t{a}" for q, a in study.cards)},
        now=now - timedelta(days=12),
    )
    service.add_cards(
        where,
        you,
        {"course": study.analysis, "paste": "\n".join(f"{q}\t{a}" for q, a in CARDS_ANALYSIS)},
        now=now - timedelta(days=2),
    )
    # D101: the algebra course's topics and a teammate's notes for the group, its materials.
    if study.algebra in service.topic_courses(you):
        index = service.topic_courses(you).index(study.algebra)
        service.update_subscription(
            where,
            you.token,
            lambda s: service.save_course_topics(where, s, index, study.program, share=False, now=now),
        )
        service.write_threads(where, you.token, study.algebra, study.rests, now)
        form = {
            "course": study.algebra,
            "title": "Kernel, rank, eigenvalues",
            "body": GROUP_NOTES,
            "own_work": "1",
            "visibility": "group",
            "group": group.id,
        }
        service.post_notes(where, mates[0], form, now=now - timedelta(days=2))
    from . import cards as flashcards

    for card in flashcards.of(Store(where), you.token, study.algebra)[:4]:
        service.answer_card(where, you, card.id, "good", now=now - timedelta(days=11))
        service.answer_card(where, you, card.id, rng.choice(["good", "hard"]), now=now - timedelta(days=6))
    _demo_moodle(where, you.token, study, now)  # D209
    return Student(you.token, handle, group.id)


def seed(where: Path, real_now: datetime | None = None) -> Showcase:
    """A demo of one's own: the world, @alex in the second year and @sam in the first."""
    world = seed_world(where, real_now)
    alex = add_student(where, world, "alex", real_now, seed=2026)
    sam = add_student(where, world, "sam", real_now, seed=2027, year="1")
    showcase = Showcase(
        people=world.people,
        crew=world.crew,
        admin=world.admin,
        weeks=world.weeks,
        you=alex.token,
        group=alex.group,
        first_year=sam.token,
    )
    showcase.save(where)
    return showcase
