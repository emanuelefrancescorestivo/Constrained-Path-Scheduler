"""
A page for each thing a student is preparing (DECISIONS.md D375): what kind of thing it is, read from its
words; the pieces it usually comes in; and how far it is.

Nothing here knows the store, the plan or the page: `service` gathers an exam's weeks and a project's lines,
and keeps what is written.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

NAME_MOST = 80  # characters of a page's name
NOTE_MOST = 5000  # characters of its notes, as those of the diary for others (D373)
PAGES_MOST = 40  # the pages a student keeps, the ones put away included
STEPS = (0, 25, 50, 75, 100)  # how far a piece is: four taps to its end


@dataclass(frozen=True)
class Kind:
    """A kind of thing to prepare: its name, its icon, and the words of its usual pieces (English, marked
    for translation where `service` says them)."""

    key: str
    label: str
    icon: str
    pieces: tuple[str, ...]


# The usual pieces are written on a new page, each the student's to change or take away: a page that opens
# empty asks for a plan before it gives one.
KINDS: tuple[Kind, ...] = (
    Kind(
        "presentation",
        "Presentation",
        "presentation",
        (
            "Read what is asked", "The story in five lines", "Slides", "Rehearse aloud, timed",
            "The questions they may ask",
        ),
    ),
    Kind(
        "report",
        "Report",
        "file-text",
        ("Read what is asked", "Sources read", "Outline", "First draft", "Read it all again and hand it in"),
    ),
    Kind(
        "code",
        "Code",
        "folder-kanban",
        (
            "Read what is asked", "It runs from start to end", "Every step explained",
            "Run it all again and hand it in",
        ),
    ),
    Kind(
        "oral",
        "Oral exam",
        "message-circle",
        ("List the topics", "Each topic aloud, without notes", "Questions with a classmate"),
    ),
    Kind(
        "exam",
        "Exam",
        "graduation-cap",
        ("Gather past exam papers", "Go through the course, chapter by chapter", "A timed mock exam"),
    ),
    Kind("other", "Something else", "folder", ()),
)  # fmt: skip
BY_KEY: Mapping[str, Kind] = {k.key: k for k in KINDS}

# What each kind is called, in the four languages of the app, without accents. The first that a name holds:
# "a presentation of the notebook" is a presentation, an "oral exam" is spoken before it is an exam.
_WORDS: tuple[tuple[str, str], ...] = (
    ("oral", r"oral|orale|orali|viva|colloquio|soutenance|khollen?|colles?"),
    (
        "presentation",
        r"presentation|presentations|presentazione|presentazioni|presentacion|presentaciones|expose|exposes|"
        r"exposicion|slides?|deck|powerpoint|pitch|diapo\w*|poster|talk|seminar|seminario",
    ),
    (
        "code",
        r"notebook|notebooks|code|coding|codice|codigo|programme|github|repo|repository|app|script|jupyter|"
        r"software|colab|kaggle",
    ),
    (
        "report",
        r"report|reports|essay|essays|paper|dissertation|thesis|rapport|memoire|compte[ -]rendu|devoir|dm|"
        r"relazione|relazioni|tesina|tesi|saggio|elaborato|informe|ensayo|trabajo|tesis|homework|assignment|"
        r"problem set|case study|literature review",
    ),
    (
        "exam",
        r"exam|exams|examen|examens|esame|esami|partiel|partiels|midterm|final|test|quiz|parcial|appello",
    ),
)
_KIND_OF = tuple((key, re.compile(rf"(?<!\w)(?:{words})(?!\w)")) for key, words in _WORDS)


def kind_of(name: str) -> str:
    """The kind of thing a name says: its key in `BY_KEY`, "other" when it says none."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
    return next((key for key, words in _KIND_OF if words.search(plain)), "other")


def far_of(line: Mapping, steps: Sequence[Mapping] = ()) -> int:
    """How far a piece is, from 0 to 100: done, or as the student said, or else by its steps done."""
    if line.get("done"):
        return 100
    said = int(line.get("far") or 0)
    if said or not steps:
        return said if said in STEPS else 0
    return round(100 * sum(1 for s in steps if s.get("done")) / len(steps))


def pieces(lines: Iterable[Mapping]) -> list[tuple[Mapping, int]]:
    """The pieces among a page's lines, each with how far it is: its to-dos, their steps counted in them."""
    out: list[tuple[Mapping, list[Mapping]]] = []
    for x in lines:
        if x.get("kind", "todo") != "todo":
            continue
        if x.get("indent") and out:
            out[-1][1].append(x)
        else:
            out.append((x, []))
    return [(x, far_of(x, steps)) for x, steps in out]


def progress(fars: Sequence[int], weeks: int = 0, reviewed: int = 0) -> dict | None:
    """How far the whole is: every piece counts one, and so does every week of an exam's course; None with
    nothing to count. Whole pieces done are said beside it, so the share is never the only number."""
    n = len(fars) + weeks
    if not n:
        return None
    done = sum(1 for f in fars if f == 100) + reviewed
    share = (sum(fars) / 100 + reviewed) / n
    # Never "100 %" with something left, nor "0 %" with something begun.
    percent = 100 if done == n else min(99, max(1 if share else 0, round(100 * share)))
    return {"of": n, "done": done, "percent": percent}


def sentences() -> set[str]:
    """What is translated where it is shown."""
    return {k.label for k in KINDS} | {p for k in KINDS for p in k.pieces}
