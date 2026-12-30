"""A student's flashcards as the package Anki opens, and Anki's as they come here (DECISIONS.md D391):
nobody has to stay for their cards, and nobody starts again from none.

One tap on the file, on a phone or a computer with Anki, and each course is a deck, with its cards'
questions, answers, photos, topics (as Anki's tags) and formulas, and what is remembered of each: when it
comes back, FSRS's stability and difficulty, and every answer given, so that Anki goes on from there. A card
keeps its name between two exports, so a second one brings the first up to date instead of doubling it.

The package is the older of Anki's two: a zip with an SQLite database (`collection.anki2`, its schema 11),
the photos, and the list of their names. Read off a package Anki 26.11 wrote and opened again with it. The
other way is the text Anki exports (`read_text`), whose first lines say how it is written. Everything here
is rows in, bytes or rows out: nothing knows the store.
"""

from __future__ import annotations

import csv
import functools
import hashlib
import html
import io
import itertools
import json
import re
import sqlite3
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import BinaryIO

from .formulas import segments

NOTE_TYPE = 1767052800391  # one note type for every export, so that Anki does not add another each time
EPOCH = datetime(2020, 1, 1, 4, tzinfo=UTC)  # day 0 of the package: before any card here was answered
FACTOR = 2500  # the ease of Anki's own scheduler, which FSRS does not use: its default

_TABLES = """
CREATE TABLE col (id integer primary key, crt integer not null, mod integer not null, scm integer not null,
 ver integer not null, dty integer not null, usn integer not null, ls integer not null, conf text not null,
 models text not null, decks text not null, dconf text not null, tags text not null);
CREATE TABLE notes (id integer primary key, guid text not null, mid integer not null,
 mod integer not null, usn integer not null, tags text not null, flds text not null, sfld integer not null,
 csum integer not null, flags integer not null, data text not null);
CREATE TABLE cards (id integer primary key, nid integer not null, did integer not null,
 ord integer not null, mod integer not null, usn integer not null, type integer not null,
 queue integer not null, due integer not null, ivl integer not null, factor integer not null,
 reps integer not null, lapses integer not null, left integer not null, odue integer not null,
 odid integer not null, flags integer not null, data text not null);
CREATE TABLE revlog (id integer primary key, cid integer not null, usn integer not null,
 ease integer not null, ivl integer not null, lastIvl integer not null, factor integer not null,
 time integer not null, type integer not null);
CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
"""
_CSS = (
    ".card { font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; font-size: 21px; line-height: 1.5; "
    "text-align: center; }\nimg { max-width: 100%; }\n"
)


@dataclass(frozen=True)
class Memory:
    """What is remembered of a card: FSRS's stability and difficulty, its last answer and when it comes back.
    `answers`: when, the grade from 1 (again) to 4 (easy), the days since the one before."""

    stability: float
    difficulty: float
    last: datetime
    due: datetime
    reps: int = 0
    lapses: int = 0
    answers: Sequence[tuple[datetime, int, float | None]] = ()


@dataclass(frozen=True)
class Note:
    """A card as it leaves: `front` and `back` as kept here, a photo's name on either side, and its memory,
    None for one never answered."""

    id: str
    deck: str
    front: str
    back: str
    created: datetime
    topic: str = ""
    front_photo: str = ""
    back_photo: str = ""
    memory: Memory | None = None


def _html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def side(text: str, photo: str = "") -> str:
    """One side as Anki reads it: HTML, its mathematics between the marks of Anki's MathJax."""
    out = []
    for kind, part in segments(text):
        if kind == "prose":
            out.append(_html(part))
        else:
            start, end = (r"\[", r"\]") if kind == "block" else (r"\(", r"\)")
            out.append(start + _html(" ".join(part.split())) + end)
    if photo:
        out.append(f'<br><img src="{photo}">')
    return "".join(out)


def tag(topic: str) -> str:
    """A topic as one of Anki's tags, which end at a space."""
    return re.sub(r"\s+", "_", topic.strip()).replace('"', "").replace("::", ":")


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def _number(name: str) -> int:
    """A deck's number, the same each time for the same name."""
    return 1_000_000_000_000 + int(hashlib.sha256(name.encode()).hexdigest()[:10], 16)


def _collection(notes: Sequence[Note], now: datetime) -> bytes:
    stamp, ms = int(now.timestamp()), _ms(now)
    decks = {1: "Default", **{_number(n.deck): n.deck.replace("::", ": ") for n in notes}}
    deck = {"desc": "", "dyn": 0, "conf": 1, "usn": 0, "mod": stamp, "extendNew": 0, "extendRev": 0}
    deck |= {k: [0, 0] for k in ("lrnToday", "revToday", "newToday", "timeToday")} | {"collapsed": False}
    field = {"sticky": False, "rtl": False, "font": "Arial", "size": 20, "media": []}
    model = {
        "id": NOTE_TYPE,
        "name": "Repetita",
        "type": 0,
        "mod": 0,  # always the same note type, never a newer one
        "usn": 0,
        "sortf": 0,
        "did": 1,
        "tmpls": [
            {
                "name": "Card 1",
                "ord": 0,
                "qfmt": "{{Front}}",
                "afmt": "{{FrontSide}}\n\n<hr id=answer>\n\n{{Back}}",
                "bqfmt": "",
                "bafmt": "",
                "did": None,
            }
        ],
        "flds": [{"name": name, "ord": i, **field} for i, name in enumerate(("Front", "Back"))],
        "css": _CSS,
        "latexPre": "\\documentclass[12pt]{article}\n\\usepackage{amssymb,amsmath}\n\\begin{document}\n",
        "latexPost": "\\end{document}",
        "req": [[0, "any", [0]]],
        "tags": [],
        "vers": [],
    }
    conf = {"nextPos": len(notes) + 1, "curDeck": 1, "activeDecks": [1], "curModel": str(NOTE_TYPE)}
    conf |= {"estTimes": True, "sortType": "noteFld", "sortBackwards": False, "addToCur": True, "timeLim": 0}
    conf |= {"newSpread": 0, "dueCounts": True, "collapseTime": 1200, "schedVer": 2}
    options = {
        "id": 1,
        "name": "Default",
        "mod": 0,
        "usn": 0,
        "maxTaken": 60,
        "autoplay": True,
        "timer": 0,
        "replayq": True,
        "dyn": False,
        "new": {
            "bury": False,
            "delays": [1.0, 10.0],
            "initialFactor": FACTOR,
            "ints": [1, 4, 0],
            "order": 1,
            "perDay": 20,
        },
        "rev": {"bury": False, "ease4": 1.3, "ivlFct": 1.0, "maxIvl": 36500, "perDay": 200},
        "lapse": {"delays": [10.0], "leechAction": 1, "leechFails": 8, "minInt": 1, "mult": 0.0},
    }
    kept: list[tuple] = []
    cards: list[tuple] = []
    log: dict[int, tuple] = {}  # by its moment, which is how Anki tells one answer from another
    for i, n in enumerate(sorted(notes, key=lambda n: (n.deck.casefold(), n.created, n.id))):
        number = ms + i
        front, back = side(n.front, n.front_photo), side(n.back, n.back_photo)
        first = re.sub(r"<[^>]*>", "", front)
        checksum = int(hashlib.sha1(first.encode()).hexdigest()[:8], 16)  # Anki's own, to find doubles
        topic = f" {tag(n.topic)} " if n.topic.strip() else ""
        text = f"{front}\x1f{back}"
        kept.append((number, f"repetita-{n.id}", NOTE_TYPE, stamp, -1, topic, text, first, checksum, 0, ""))
        state, when = "{}", (0, 0, i + 1, 0, 0, 0, 0)  # new: its place in the queue
        if n.memory is not None:
            m = n.memory
            days = max(1, round((m.due - m.last) / timedelta(days=1)))
            state = json.dumps({"s": round(m.stability, 4), "d": round(m.difficulty, 3)})
            when = (2, 2, (m.due - EPOCH).days, days, FACTOR, m.reps, m.lapses)
            for at, grade, since in m.answers:
                key = _ms(at)
                while key in log:
                    key += 1
                before = 0 if since is None else max(1, round(since))
                kind = 0 if since is None else 1  # learned, or reviewed
                log[key] = (key, number, -1, grade, before, before, FACTOR, 0, kind)
        cards.append((number, number, _number(n.deck), 0, stamp, -1, *when, 0, 0, 0, 0, state))
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(_TABLES)
        db.execute(
            "INSERT INTO col VALUES (1, ?, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, '{}')",
            (
                int(EPOCH.timestamp()),
                ms,
                ms,
                json.dumps(conf),
                json.dumps({str(NOTE_TYPE): model}),
                json.dumps({str(k): {"id": k, "name": name, **deck} for k, name in decks.items()}),
                json.dumps({"1": options}),
            ),
        )
        for table, rows in (("notes", kept), ("cards", cards), ("revlog", [*log.values()])):
            if rows:
                db.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(rows[0]))})", rows)
        db.commit()
        return db.serialize()
    finally:
        db.close()


def package(out: BinaryIO, notes: Sequence[Note], photo: Callable[[str], bytes | None], now: datetime) -> int:
    """The package of `notes`, written to `out`; how many photos are in it. `photo` gives a photo by its
    name, or None for one that is not there: its card then goes without."""
    names: dict[str, str] = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        wanted = dict.fromkeys(name for n in notes for name in (n.front_photo, n.back_photo) if name)
        for name in wanted:
            data = photo(name)
            if data is not None:
                key = str(len(names))
                z.writestr(zipfile.ZipInfo(key, date_time=now.timetuple()[:6]), data)
                names[key] = name
        there = {name: name for name in names.values()}
        ready = [
            replace(n, front_photo=there.get(n.front_photo, ""), back_photo=there.get(n.back_photo, ""))
            for n in notes
        ]
        z.writestr("collection.anki2", _collection(ready, now))
        z.writestr("media", json.dumps(names))
    return len(names)


# -- the text Anki exports ("Notes in Plain Text"), pasted here
# ------------------------------------------------

_HEADER = re.compile(r"#([a-z ]+):(.*)")
_SEPARATORS = {"comma": ",", "semicolon": ";", "tab": "\t", "space": " ", "pipe": "|", "colon": ":"}
# A gap goes as far as its "::", its end or another one's beginning, never past them: looked for to the end of
# the text from each of many left open, a page of them held the server for minutes (AUDIT 328).
_CLOZE = re.compile(r"\{\{c(\d{1,3})::((?:(?!::|\}\}|\{\{c\d).)*)(?:::((?:(?!\}\}|\{\{c\d).)*))?\}\}", re.S)
SENTENCE_MOST = 5000  # characters of a side with gaps in it: a longer one is no card, whatever its marks
ROWS_MOST = 20_000  # lines read of a deck: ten times the cards one student keeps
FIELDS_MOST = 100  # of a line: Anki's own notes have a few


def _plain(text: str) -> str:
    """A field of HTML as its words: a line for each line, nothing of a picture or of a style."""
    text = text.replace("\n", " ")
    text = re.sub(r"<br\s*/?>|</(?:div|p|li|h\d|tr)>", "\n", text, flags=re.I)
    # None looks past the beginning of another one (AUDIT 328).
    text = re.sub(r"<style(?:(?!<style).)*?</style>|<[^<>]+>|\[sound:[^\[\]]*\]", "", text, flags=re.S | re.I)
    lines = [" ".join(line.split()) for line in html.unescape(text).replace("\xa0", " ").split("\n")]
    return "\n".join(line for line in lines if line)


def _clozes(front: str, back: str) -> list[tuple[str, str]]:
    """A sentence with gaps (`{{c1::answer::hint}}`): a card for each number, as Anki makes them."""
    out: list[tuple[str, str]] = []
    if len(front) > SENTENCE_MOST:
        return out

    def shown(m: re.Match[str], hidden: int) -> str:
        return f"[{m[3] or '…'}]" if int(m[1]) == hidden else str(m[2])

    for number in sorted({int(m[1]) for m in _CLOZE.finditer(front)}):
        gap = [m[2] for m in _CLOZE.finditer(front) if int(m[1]) == number]
        asked = _CLOZE.sub(functools.partial(shown, hidden=number), front)
        out.append((asked, "\n".join([", ".join(gap), *([back] if back else [])])))
    return out


def read_text(text: str) -> list[tuple[str, str, str]] | None:
    """The cards of a text Anki exported: question, answer and topic (its first tag, "" for none), a side
    empty when it was a picture alone. None for a text that does not start with Anki's own lines
    (`#separator:tab`)."""
    says: dict[str, str] = {}
    body = text.replace("\0", "").lstrip("\ufeff \r\n")
    at = 0
    while at < len(body):
        end = body.find("\n", at)
        end = len(body) if end < 0 else end
        m = _HEADER.fullmatch(body, at, end)
        if not m:
            break
        says[m[1].strip()] = m[2].strip()
        at = end + 1
    body = body[at:]
    if "separator" not in says:
        return None
    mark = _SEPARATORS.get(says["separator"].lower(), says["separator"][:1] or "\t")
    apart = {int(v) - 1 for k, v in says.items() if k.endswith(" column") and v.isdigit()}
    tagged = int(says["tags column"]) - 1 if says.get("tags column", "").isdigit() else -1
    word = _plain if says.get("html", "").lower() == "true" else str.strip
    out: list[tuple[str, str, str]] = []
    csv.field_size_limit(max(csv.field_size_limit(), len(body) + 1))  # a picture written inside a field
    for row in itertools.islice(csv.reader(io.StringIO(body, newline=""), delimiter=mark), ROWS_MOST):
        fields = [word(field) for i, field in enumerate(row[:FIELDS_MOST]) if i not in apart]
        if not any(fields):
            continue
        front, back = (*fields, "")[:2]
        tags = row[tagged].split() if 0 <= tagged < len(row) else []
        topic = tags[0].split("::")[-1].replace("_", " ").strip() if tags else ""
        out.extend((f, b, topic) for f, b in (_clozes(front, back) or [(front, back)]))
    return out
