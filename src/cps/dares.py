"""The rounds a class plays on the same questions (DECISIONS.md D379, D380): which questions a day's round
has, when a surprise one opens, how a round is judged and how the players are put in order.

Nothing here is drawn at random at the time it is asked: each choice is the order of digests, so two
classmates with the same files are asked the same without the server keeping what it asked.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, time, timedelta

DAY_ASKS = 3  # the questions of the day
SURPRISE_ASKS = 5
OPEN_FOR = timedelta(hours=2)  # a surprise round, from when it opens
OPENS_FROM, OPENS_BY = time(10, 0), time(20, 0)  # the hours of the day it may open in
HEADS_UP = timedelta(minutes=30)  # at least this long after the questions were written
RIGHT_POINTS = 2  # an answer right, in the week's points
SECONDS_MOST = 3600.0


def mark(*words: object) -> str:
    return hashlib.sha256("\x1f".join(str(w) for w in words).encode()).hexdigest()


def first_of(items: Iterable[str], *salt: object) -> list[str]:
    """`items` in the order the salt gives them: the same for everybody who has the same ones, and for who has
    one more, the same but for that one."""
    return sorted(set(items), key=lambda x: mark(*salt, x))


def ask(quiz: Sequence[str], statements: Sequence[str], n: int, *salt: object) -> list[str]:
    """The `n` questions of a round, by their ids: two in three with four answers, the rest sentences to
    judge, or what there is of either."""
    of_quiz, of_said = first_of(quiz, *salt), first_of(statements, *salt)
    said = min(len(of_said), max(n // 3 + (n % 3 > 1), n - len(of_quiz)))
    return [*of_quiz[: n - said], *of_said[:said]]


def opens(key: str, written: datetime) -> datetime:
    """When the surprise round on a lecture opens, `written` in the student's own time: a moment nobody can
    know, between 10 and 20, that day when there is still one, else the day after."""

    def at_time(clock: time, later: int = 0) -> datetime:
        return datetime.combine(written.date() + timedelta(days=later), clock, tzinfo=written.tzinfo)

    first, last = max(at_time(OPENS_FROM), written + HEADS_UP), at_time(OPENS_BY)
    if first >= last:
        first, last = at_time(OPENS_FROM, 1), at_time(OPENS_BY, 1)
    minutes = int((last - first).total_seconds() // 60)
    at = first + timedelta(minutes=int(mark("opens", key), 16) % (minutes + 1))
    return at.replace(second=0, microsecond=0)


def mixer(*salt: object) -> random.Random:
    """The order of a question's answers, the same for everybody."""
    return random.Random(int(mark("mixed", *salt)[:16], 16))


def judge(rounds: Sequence[Mapping], picks: Sequence[int]) -> str:
    """Which answers were right, "1" or "0" each: a question's pick is the place of the answer chosen; a
    sentence's is 1 for True and 0 for False, as the buttons stand."""
    out = []
    for asked, pick in zip(rounds, picks, strict=True):
        if asked["kind"] == "truth":
            good = pick in (0, 1) and bool(pick) == asked["true"]
        else:
            good = 0 <= pick < len(asked["options"]) and asked["options"][pick]["right"]
        out.append("1" if good else "0")
    return "".join(out)


def points(marks: str) -> int:
    return RIGHT_POINTS * marks.count("1")


def squares(marks: str) -> str:
    """A round as it is sent to a friend: what was right, and nothing of what was asked."""
    return "".join("🟩" if m == "1" else "⬜" for m in marks)


def order(players: Iterable[Mapping]) -> list[Mapping]:
    """Who played while it was open first; then the most right, then the fastest."""
    return sorted(players, key=lambda p: (p["late"], -p["marks"].count("1"), p["seconds"], p["who"]))


def run_of(days: Iterable[date], today: date) -> int:
    """The days in a row played, up to today, or to yesterday while today's is still to play."""
    played = set(days)
    at = today if today in played else today - timedelta(days=1)
    n = 0
    while at in played:
        n, at = n + 1, at - timedelta(days=1)
    return n
