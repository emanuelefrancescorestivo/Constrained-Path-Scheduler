"""
The passages of a course's files that a question is about (DECISIONS.md D386).

A semester's files are longer than what Spark is given with a message, and what was left out was left out
without a word. Here a text is cut into passages, about a slide or two each; those that hold the question's
words are found by how rare each word is in the files (BM25), no model and no index asked; and a text too long
to be given whole is given as its passages, in their order, with a mark where something is missing.

Words are compared by their first letters, accents taken off, so "varianza", "variance" and "variances" are
one: a student asks in Italian about slides in English. Nothing here knows the store or the page.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

PASSAGE = 1200  # characters a passage is about, cut between two paragraphs
STEM = 5  # letters by which two words are the same
COMMON = 0.25  # a word in more than this share of the passages says nothing of which one is meant
FEW = 8  # with fewer passages than this no word is called common
SKIPPED = "[…]"  # where something is missing
_WORD = re.compile(r"[a-z]{3,}|\d+")
_K, _B = 1.2, 0.6  # BM25's usual settings: how soon a word repeated stops counting, and what length costs


@dataclass(frozen=True)
class Passage:
    file: int  # which of the texts it is of
    start: int
    end: int


def stems(text: str) -> list[str]:
    """The words of a text as they are compared; a number whole."""
    plain = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return [w if w.isdigit() else w[:STEM] for w in _WORD.findall(plain)]


def split(text: str, file: int = 0) -> list[Passage]:
    """A text in passages: whole paragraphs together up to `PASSAGE` characters, one that is longer cut at
    a line's end."""
    out: list[Passage] = []
    start = 0
    while start < len(text):
        end = len(text)
        if end - start > 1.5 * PASSAGE:
            most = start + int(1.5 * PASSAGE)
            least = start + PASSAGE // 3
            for mark in ("\n\n", "\n", " "):
                near = text.find(mark, start + PASSAGE, most)
                near = near if near > 0 else text.rfind(mark, least, start + PASSAGE)
                if near > 0:
                    end = near + len(mark)
                    break
            else:
                end = most
        if text[start:end].strip():
            out.append(Passage(file, start, end))
        start = end
    return out


def ranked(question: str, texts: Sequence[str]) -> list[Passage]:
    """The passages of the texts that hold the question's words, the best first. Two of its words, or the
    only one of them that the texts have; a word that is everywhere in them does not count."""
    asked = set(stems(question))
    every = [
        (p, Counter(s for s in stems(texts[p.file][p.start : p.end])))
        for n, t in enumerate(texts)
        for p in split(t, n)
    ]
    if not asked or not every:
        return []
    having = Counter(s for _p, counts in every for s in asked & counts.keys())
    if len(every) >= FEW:
        having = Counter({s: n for s, n in having.items() if n <= max(1, COMMON * len(every))})
    needed = min(2, len(having))
    if not needed:
        return []
    worth = {s: math.log(1 + (len(every) - n + 0.5) / (n + 0.5)) for s, n in having.items()}
    mean = sum(c.total() for _p, c in every) / len(every) or 1
    found = []
    for order, (passage, counts) in enumerate(every):
        there = [s for s in worth if counts[s]]
        if len(there) < needed:
            continue
        long = _K * (1 - _B + _B * counts.total() / mean)
        found.append(
            (-sum(worth[s] * counts[s] * (_K + 1) / (counts[s] + long) for s in there), order, passage)
        )
    return [passage for _score, _order, passage in sorted(found, key=lambda x: x[:2])]


def fitted(text: str, question: str, most: int) -> tuple[str, bool]:
    """A text within `most` characters, and whether that is all of it: whole, or its beginning, which says
    what it is about, and the passages the question is about, in their order; its first pages when the
    question names none of it."""
    if len(text) <= most:
        return text, True
    every = split(text)
    if not every:  # nothing but spaces
        return "", True
    kept: set[int] = {0}
    size = every[0].end - every[0].start
    best = [p.start for p in ranked(question, [text])]
    at = {p.start: i for i, p in enumerate(every)}
    # Each passage found, then the ones after them, for an idea goes on over the page; then from its start.
    order = [at[s] for s in best] + [at[s] + 1 for s in best if at[s] + 1 < len(every)]
    for i in order + list(range(1, len(every))):
        long = every[i].end - every[i].start + len(SKIPPED) + 4
        if i not in kept and size + long <= most:
            kept.add(i)
            size += long
    return joined(text, [every[i] for i in sorted(kept)])[:most], False


def joined(text: str, chosen: Sequence[Passage]) -> str:
    """Passages of one text, in the order given, with the mark where something between two is missing."""
    out, last = [], 0
    for p in chosen:
        if p.start > last:
            out.append(f"\n\n{SKIPPED}\n\n")
        out.append(text[p.start : p.end].strip("\n") if p.start > last else text[p.start : p.end])
        last = p.end
    if last < len(text.rstrip()):
        out.append(f"\n\n{SKIPPED}")
    return "".join(out).strip()
