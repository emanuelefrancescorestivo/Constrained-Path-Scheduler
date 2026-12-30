"""The class a course is of, told by its lectures (DECISIONS.md D392).

Two students of one class have the same lectures in their timetables: the same events, where the university's
system gives each a name of its own (its UID), else the same title and room at the same hour, read from the
same university's address or said by two students of one university. Each lecture is kept as digests and never
as words, for the courses linked to Moodle alone; a timetable with enough of them is the class's, course by
course, as two classmates seldom have every course in common.

Digests and counts in, digests and a yes or no out: nothing here knows the store.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

UID, HOST, SAID = "u", "h", "s"  # how a lecture is told: by its own name, or by its words at a place
UID_LEAST = 8  # characters of a name: a shorter one ("12") is a number that any calendar gives
LEAST = 3  # lectures in common
SHARE = 1 / 3  # of the lectures both could have: the others may be the tutorials of another group
SHARE_SAID = 0.8  # where the place is only what the two students typed


@dataclass(frozen=True)
class Lecture:
    """A lecture as its calendar writes it: when, its title, its room, and its name (UID)."""

    start: datetime
    title: str = ""
    room: str = ""
    uid: str = ""


def moment(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="minutes")


def _mark(sort: str, *parts: str) -> str:
    said = "\x1f".join(" ".join(x.casefold().split()) for x in parts)
    return sort + hashlib.sha256(said.encode()).hexdigest()[:20]


def marks(lecture: Lecture, places: Iterable[tuple[str, str]]) -> list[str]:
    """A lecture's digests, each beginning with its sort: by its own name, and by its title, room and hour at
    each of `places` (`HOST` and an address, `SAID` and a university's name). The name goes with the title: a
    calendar that numbers its events gives one name to two students' different lectures."""
    at = moment(lecture.start)
    out = [_mark(UID, lecture.uid, lecture.title, at)] if len(lecture.uid) >= UID_LEAST else []
    if lecture.title.strip():
        out += [_mark(sort, place, lecture.title, lecture.room, at) for sort, place in places]
    return out


def named_alike(met: Mapping[str, int]) -> bool:
    """Whether the system of two timetables names each event alike for everybody: `met`, how many lectures of
    any course they have in common by each sort of mark."""
    named = met.get(UID, 0)
    return named >= LEAST and named >= SHARE * max(met.get(HOST, 0), met.get(SAID, 0))


def common(mine: Iterable[str], theirs: Iterable[str]) -> int:
    """How many lectures two courses could have in common: the fewer of the two's, by their moments, in the
    time both timetables cover (one may have been taken in September, the other in December)."""
    a, b = sorted(set(mine)), sorted(set(theirs))
    if not a or not b:
        return 0
    first, last = max(a[0], b[0]), min(a[-1], b[-1])
    return min(sum(first <= x <= last for x in of) for of in (a, b))


def same(met: Mapping[str, int], could: int, alike: bool) -> bool:
    """Whether two courses are one class: `met`, how many lectures they have in common by each sort of mark,
    of the `could` they could have (`common`). `alike`: the system names each event alike for everybody
    (`named_alike`), so that one that only looks the same is another group's lecture at the same hour."""
    if could < LEAST:
        return False

    def enough(sort: str, share: float) -> bool:
        return met.get(sort, 0) >= max(LEAST, math.ceil(share * could))

    if alike:
        return enough(UID, SHARE)
    return enough(HOST, SHARE) or enough(SAID, SHARE_SAID)
