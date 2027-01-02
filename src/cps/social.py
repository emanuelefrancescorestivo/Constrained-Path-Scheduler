"""
The study network (DECISIONS.md D16 to D20): profiles, posts, photos, follows,
kudos, comments, reports and blocks, in the store's SQLite file.

This module stores and reads; it knows nothing of plans. `cps.service` composes it
with a student's plan (a focus session reports the plan's session; the streak counts
logged sessions) and the web app only calls `cps.service`.

What a post is: a focus session ("session": a course, what was done, minutes,
perceived effort 1 to 10, progress 1 to 5, a note, photos, whether the focus was
checked and how often the student left) or an explanation ("explain": a concept, a
course, an explanation for someone outside the field). Who may see it is the post's
own choice: "me", "followers" or "everyone".
"""

from __future__ import annotations

import contextlib
import json
import re
import secrets
import sqlite3
import struct
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from . import focusplaces, pdftext, shield, universities
from .i18n import _
from .store import LEAVE_GROUPS, LEAVE_TALK, Store

VISIBILITIES = ("me", "followers", "everyone")
# Notes may also go to one study group (D85): its members only, while the author is one.
GROUP = "group"
KINDS = ("session", "explain", "notes", "method", "question", "cards", "badge")  # badge: D282
MAX_PHOTOS = 4
MAX_NOTE_PHOTOS = 8  # a page of notes per photo; a set of notes has more pages (D26)
MAX_PHOTO_BYTES = 3 * 1024 * 1024
MAX_PHOTO_SIDE = 8000
# PDFs of notes (D95), beside or instead of the photos: a few files, each within
# pdftext's bounds; kept without their metadata, and their text kept for flashcards.
MAX_NOTE_PDFS = 3
MAX_PDF_BYTES = pdftext.MAX_BYTES
MAX_PDF_TEXT = 50_000  # characters of a set's PDFs kept for flashcards; the card maker reads 20,000
LIMITS = {"course": 80, "title": 120, "note": 3000, "concept": 120, "text": 5000, "simple": 5000}
LIMITS["body"] = 20_000  # notes written as text (D85)
# D229: a study method a student writes, in the shape of the app's own (D225, `studymethods`): a
# name, two to five steps, each with its minutes and what to do in it, and why it works for them.
LIMITS.update(name=60, step=40, what=160, why=400)
# D240: a question to a course's classmates: its lecture or topic, and the question.
LIMITS.update(lecture=80, question=600)
TUTOR_POINTS, TUTOR_CHECKS, TUTOR_SOURCES = 10, 5, 6  # the tutor's first answer, as the coach gives it
METHOD_STEPS = (2, 5)  # the fewest and the most steps; Focus ticks off five at most (D178)
METHOD_STEP_MINUTES = 120
# The method a session followed (D225): one of the app's by its key, or a student's (D229), "c-" and
# its post's id; anything else is not kept.
METHOD_KEY = re.compile(r"[a-z]+(-[a-z]+)*|c-[A-Za-z0-9_-]{6,24}")
GRASPS = ("1", "2", "3", "4")  # D416: how much of a session its student says they understood, least first


class SocialError(ValueError):
    """Something a student asked for that cannot be done; the message says why."""


def _now(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")


def _new_id() -> str:
    return secrets.token_urlsafe(9)


# --------------------------------------------------------------------------- #
# Photos (D18): JPEG or PNG, metadata removed, stored under a random name
# --------------------------------------------------------------------------- #

_PNG = b"\x89PNG\r\n\x1a\n"
# PNG chunks a picture needs; the rest (text, time, EXIF, ...) is metadata.
_PNG_KEEP = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"sBIT"}


def _clean_jpeg(data: bytes) -> tuple[bytes, int, int]:
    """The JPEG without its APP1 to APP15 and comment segments (where EXIF, GPS
    positions and editing history live), and its size in pixels."""
    if not data.startswith(b"\xff\xd8"):
        raise SocialError(_("a photo must be a JPEG or a PNG"))
    out = bytearray(b"\xff\xd8")
    i, width, height = 2, 0, 0
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise SocialError(_("this photo could not be read"))
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        length = struct.unpack(">H", data[i + 2 : i + 4])[0]
        segment = data[i : i + 2 + length]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC) and length >= 7:
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
        if marker == 0xDA:  # start of scan: the image data follows, to the end
            out += data[i:]
            break
        if not (0xE1 <= marker <= 0xEF or marker == 0xFE):
            out += segment
        i += 2 + length
    else:
        raise SocialError(_("this photo could not be read"))
    return bytes(out), width, height


def _clean_png(data: bytes) -> tuple[bytes, int, int]:
    out = bytearray(_PNG)
    i, width, height = len(_PNG), 0, 0
    while i + 8 <= len(data):
        length = struct.unpack(">I", data[i : i + 4])[0]
        kind = data[i + 4 : i + 8]
        chunk = data[i : i + 12 + length]
        if len(chunk) < 12 + length:
            raise SocialError(_("this photo could not be read"))
        if kind == b"IHDR":
            width, height = struct.unpack(">II", data[i + 8 : i + 16])
        if kind in _PNG_KEEP:
            out += chunk
        i += 12 + length
        if kind == b"IEND":
            break
    else:
        raise SocialError(_("this photo could not be read"))
    return bytes(out), width, height


def clean_photo(data: bytes) -> tuple[bytes, str]:
    """A photo ready to keep: JPEG or PNG only, at most `MAX_PHOTO_BYTES`, its
    metadata removed; returns the bytes and the extension."""
    if len(data) > MAX_PHOTO_BYTES:
        raise SocialError(_("a photo can be at most {mb} MB", mb=MAX_PHOTO_BYTES // (1024 * 1024)))
    if data.startswith(_PNG):
        cleaned, width, height = _clean_png(data)
        ext = "png"
    else:
        cleaned, width, height = _clean_jpeg(data)
        ext = "jpg"
    if not (0 < width <= MAX_PHOTO_SIDE and 0 < height <= MAX_PHOTO_SIDE):
        raise SocialError(_("this photo could not be read"))
    return cleaned, ext


def save_photo(store: Store, data: bytes) -> str:
    return _keep_photo(store, *clean_photo(data))


def keep_clean_photo(store: Store, cleaned: bytes, ext: str) -> str:
    """A photo `clean_photo` already checked, kept under a new name (D291: a card's)."""
    return _keep_photo(store, cleaned, ext)


def _keep_photo(store: Store, cleaned: bytes, ext: str) -> str:
    store.photos.mkdir(parents=True, exist_ok=True)
    name = f"{_new_id()}.{ext}"
    (store.photos / name).write_bytes(cleaned)
    return name


PHOTO_NAME = re.compile(r"[A-Za-z0-9_-]{12}\.(jpg|png|pdf)")


def _pdf_refusal(reason: str) -> SocialError:
    if reason == "large":
        return SocialError(
            _(
                "A PDF of notes can be at most {mb} MB and {pages} pages.",
                mb=MAX_PDF_BYTES // (1024 * 1024),
                pages=pdftext.NOTE_PAGES,
            )
        )
    if reason == "locked":
        return SocialError(_("That PDF is locked with a password: save a copy without one, then add it."))
    if reason == "missing":
        return SocialError(_("PDFs cannot be read on this server."))
    if reason == "not_pdf":
        return SocialError(_("That file is neither a photo nor a PDF."))
    return SocialError(_("That PDF could not be read."))


def clean_pdf(data: bytes) -> pdftext.Cleaned:
    """A PDF of notes ready to keep (D95): written again without its metadata (often
    its author's name) and without anything that runs when it is opened."""
    try:
        return pdftext.clean(data)
    except pdftext.PdfError as error:
        raise _pdf_refusal(error.reason) from error


def _file_title(name: str) -> str:
    """A PDF's name as uploaded, shown on the post: the last part of the path, without
    ".pdf", in at most 80 characters."""
    base = re.split(r"[\\/]", name)[-1]
    base = re.sub(r"\.pdf$", "", base, flags=re.I).strip()
    return base[:80] or _("Notes")


# --------------------------------------------------------------------------- #
# Posts
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Post:
    id: str
    token: str
    kind: str
    created: str
    day: str  # the local date the work was done
    visibility: str
    data: dict
    hidden: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "created": self.created,
            "day": self.day,
            "visibility": self.visibility,
            "hidden": self.hidden,
            **self.data,
        }


def _row(row: tuple) -> Post:
    pid, token, kind, created, day, visibility, data, hidden = row
    return Post(pid, token, kind, created, day, visibility, json.loads(data), bool(hidden))


_COLUMNS = "id, token, kind, created, day, visibility, data, hidden"


def _text(value: str, field: str, required: bool = False) -> str:
    """A field's text, checked: one line, except a note, an explanation or why a method works."""
    lines = field in ("note", "text", "simple", "why", "question")
    value = str(value or "").strip() if lines else " ".join(str(value or "").split())
    if required and not value:
        empty = _("say what you studied") if field in ("course", "concept") else _("write something")
        raise SocialError(empty)
    if len(value) > LIMITS[field]:
        raise SocialError(_("at most {n} characters here", n=LIMITS[field]))
    return value


def _scale(value: object, low: int, high: int, what: str) -> int:
    wrong = SocialError(_("{what} is a number from {low} to {high}", what=what, low=low, high=high))
    try:
        number = int(str(value))
    except ValueError:
        raise wrong from None
    if not low <= number <= high:
        raise wrong
    return number


def create_post(
    store: Store,
    token: str,
    kind: str,
    *,
    day: str,
    visibility: str,
    data: dict,
    photos: Iterable[bytes] = (),
    pdfs: Iterable[tuple[str, bytes]] = (),
    now: datetime | None = None,
) -> Post:
    """Check a post's fields, keep its photos (and a set of notes' PDFs, D95), and
    store it."""
    if kind not in KINDS:
        raise SocialError(f"unknown kind of post {kind!r}")
    if visibility not in VISIBILITIES and not (kind == "notes" and visibility == GROUP):
        raise SocialError(_("choose who sees it: only you, your followers, or everyone"))
    photos = [p for p in photos if p]
    most = MAX_NOTE_PHOTOS if kind == "notes" else MAX_PHOTOS
    if len(photos) > most:
        raise SocialError(_("at most {n} photos", n=most))
    pdfs = [(name, data) for name, data in pdfs if data]
    if pdfs and kind != "notes":
        raise SocialError(_("That file is neither a photo nor a PDF."))
    if len(pdfs) > MAX_NOTE_PDFS:
        raise SocialError(_("at most {n} PDFs", n=MAX_NOTE_PDFS))
    clean: dict = {}
    if kind == "session":
        clean["course"] = _text(data.get("course", ""), "course", required=True)
        clean["title"] = _text(data.get("title", ""), "title")
        clean["note"] = _text(data.get("note", ""), "note")
        # What was done, said so a student of another subject would follow it: the
        # owner's notebook asks for it as part of logging, not as a second post.
        clean["simple"] = _text(data.get("simple", ""), "simple")
        # D278, D318: a session kept on its own when the timer ends (`auto`) says no effort or
        # progress until its student does (0, not shown), and its page saved with neither
        # (`kept`) leaves them unsaid; a guess would put words in the student's mouth.
        auto = bool(data.get("auto"))
        owed = not (auto or data.get("kept"))
        clean["effort"] = _scale(data.get("effort"), 1, 10, _("Effort")) if owed or data.get("effort") else 0
        clean["progress"] = (
            _scale(data.get("progress"), 1, 5, _("Progress")) if owed or data.get("progress") else 0
        )
        if auto:
            clean["auto"] = True
        minutes = _scale(data.get("minutes"), 1, 16 * 60, _("Minutes"))
        clean.update(
            minutes=minutes,
            timed=bool(data.get("timed")),
            checked=bool(data.get("checked")),
            away_minutes=int(data.get("away_minutes") or 0),
            interruptions=int(data.get("interruptions") or 0),
        )
        if data.get("goal"):
            # The length chosen before starting the timer (D67), in minutes.
            clean["goal"] = _scale(data["goal"], 1, 16 * 60, _("Minutes"))
        if data.get("sid"):
            clean["sid"] = str(data["sid"])[:32]
        if data.get("started"):
            # When the timer started (D80), for "starting on time": an instant, or nothing.
            with contextlib.suppress(ValueError):
                clean["started"] = datetime.fromisoformat(str(data["started"])).isoformat(timespec="seconds")
        if data.get("aim") or data.get("steps"):
            # D178: what the session meant to finish, its steps, and whether it was finished; steps written
            # without an aim are kept as well (AUDIT 355).
            clean["aim"] = " ".join(str(data.get("aim") or "").split())[:120]
            clean["finished"] = (
                str(data.get("finished") or "")
                if data.get("finished")
                in (
                    "yes",
                    "partly",
                    "no",
                )
                else ""
            )
            clean["steps"] = [
                {"text": " ".join(str(x.get("text", "")).split())[:80], "done": bool(x.get("done"))}
                for x in (data.get("steps") or [])[:5]
                if isinstance(x, dict) and str(x.get("text", "")).strip()
            ]
        if METHOD_KEY.fullmatch(str(data.get("method", ""))[:40]):
            # D225: the study method the session followed, by its key (`studymethods`), or a
            # student's own, by its post (D229).
            clean["method"] = str(data["method"])[:40]
        if re.fullmatch(r"[a-z]{1,12}", str(data.get("how", ""))):
            clean["how"] = data["how"]  # D377: the way of working chosen before the timer, for its student
        if str(data.get("grasp", "")) in GRASPS:
            clean["grasp"] = int(data["grasp"])  # D416: how much they say they understood, for them alone
        spent = focusplaces.of(data)
        if spent is not None:
            # D320: the place the session was spent in and the moments seen there, its postcard.
            clean.update(scene=spent[0].key, moments=spent[1])
        if str(data.get("turned", "")).isdigit() and int(data["turned"]):
            # D321: the apps turned away during the session, shown to its student alone.
            clean["turned"] = min(int(data["turned"]), shield.MOST)
        if str(data.get("streak", "")).isdigit():
            # D220: the author's streak, kept when they show it beside their name.
            clean["streak"] = min(int(data["streak"]), 10_000)
        learned = data.get("learned")
        if isinstance(learned, dict) and learned.get("answered"):
            # D218: what the day's self-tests of the course showed: counts, and the place on
            # the ladder of the best rank they gave (named when shown, in the reader's words).
            try:
                answered = max(0, min(int(learned["answered"]), 99))
                rank = learned.get("rank") if isinstance(learned.get("rank"), dict) else None
                step = int(rank["step"]) if rank and str(rank.get("step", "")).isdigit() else None
                clean["learned"] = {
                    "answered": answered,
                    "recalled": max(0, min(int(learned.get("recalled", 0)), answered)),
                    "added": max(0, min(int(learned.get("added", 0)), 10_000)),
                    "rank": {"step": step, "tier": str(rank.get("tier", ""))[:12]}
                    if step is not None and rank
                    else None,
                }
            except (TypeError, ValueError):
                pass
    elif kind == "notes":
        # A student's own notes, for the library (D26): a course and a title, a few
        # words about them, the pages as photos, and the student's word that they
        # are their own.
        clean["course"] = _text(data.get("course", ""), "course", required=True)
        clean["title"] = _text(data.get("title", ""), "title", required=True)
        clean["note"] = _text(data.get("note", ""), "note")
        # D85: the notes themselves as text, beside or instead of the photos; the
        # text is what flashcards can be made from (D84).
        clean["body"] = str(data.get("body") or "").replace("\r\n", "\n").strip()
        if len(clean["body"]) > LIMITS["body"]:
            raise SocialError(_("at most {n} characters", n=LIMITS["body"]))
        if not data.get("own_work"):
            raise SocialError(_("say that these are your own notes, in your own words"))
        if not photos and not pdfs and not clean["body"]:
            raise SocialError(_("add your notes: photos of the pages, a PDF, or the text"))
        clean["own_work"] = True
        if visibility == GROUP:
            group = str(data.get("group") or "")
            member = membership(store, token, group) if group else None
            if member is None or member.joined is None:
                raise SocialError(_("choose one of your study groups"))
            clean["group"] = group
    elif kind == "method":
        # D229: a study method of the student's own, to follow in Focus and to share: no photos,
        # no group; what it rests on is the author's experience, which its card says.
        if photos:
            raise SocialError(_("a study method has no photos"))
        clean["name"] = _text(data.get("name", ""), "name", required=True)
        steps = []
        for step in data.get("steps") or []:
            if not isinstance(step, dict) or not " ".join(str(step.get("name", "")).split()):
                continue  # a row left empty
            steps.append(
                {
                    "name": _text(step.get("name", ""), "step"),
                    "minutes": _scale(step.get("minutes"), 1, METHOD_STEP_MINUTES, _("Minutes")),
                    "what": _text(step.get("what", ""), "what"),
                }
            )
        least, most = METHOD_STEPS
        if not least <= len(steps) <= most:
            raise SocialError(_("a method has from {least} to {most} steps", least=least, most=most))
        clean["steps"] = steps
        clean["why"] = _text(data.get("why", ""), "why")
    elif kind == "question":
        # D240: a question to the course's classmates, on one of its lectures or topics, and
        # the tutor's first answer when AI wrote one (`_tutor_answer`). Asked of others only.
        if photos:
            raise SocialError(_("a question has no photos"))
        if visibility not in ("everyone", "followers"):
            raise SocialError(_("a question is asked of your classmates or of your followers"))
        clean.update(question_fields(data))
        tutor = _tutor_answer(data.get("tutor"))
        if tutor:
            clean["tutor"] = tutor
    elif kind == "cards":
        if photos:
            raise SocialError(_("a day's flashcards have no photos"))
        clean.update(cards_fields(data))
    elif kind == "badge":
        # D282: a badge earned, as the app counted it; its name and how it is earned are drawn
        # from its key in each reader's language, never stored as words.
        if photos:
            raise SocialError(_("a badge has no photos"))
        clean.update(badge_fields(data))
    else:
        clean["concept"] = _text(data.get("concept", ""), "concept", required=True)
        clean["course"] = _text(data.get("course", ""), "course")
        clean["text"] = _text(data.get("text", ""), "text", required=True)
    cleaned = [clean_photo(p) for p in photos]  # all checked before any is kept
    files = [(_file_title(name), clean_pdf(data)) for name, data in pdfs]
    names = [_keep_photo(store, *c) for c in cleaned]
    clean["photos"] = names
    if files:
        kept = [(title, f, _keep_photo(store, f.data, "pdf")) for title, f in files]
        clean["pdfs"] = [{"name": name, "title": title, "pages": f.pages} for title, f, name in kept]
        clean["pdf_text"] = "\n\n".join(f.text for _title, f, _name in kept if f.text.strip())[:MAX_PDF_TEXT]
        names = [*names, *(name for _title, _f, name in kept)]
    post = Post(_new_id(), token, kind, _now(now), day, visibility, clean)
    with store.connection() as db:
        db.execute(
            f"INSERT INTO posts ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (post.id, token, kind, post.created, day, visibility, json.dumps(clean)),
        )
        db.executemany("INSERT INTO photos (name, post) VALUES (?, ?)", [(n, post.id) for n in names])
    return post


CARDS_COURSES = 3  # the courses a day's flashcards post names, most answered first (D249)


def cards_fields(data: Mapping[str, object]) -> dict:
    """D249: a day's flashcards, as the app counted them (never typed): the cards answered,
    those recalled at their first answer of the day, the points they gave, and the courses."""
    answered = _scale(data.get("answered"), 1, 100_000, _("Flashcards"))
    given = data.get("courses")
    courses = list(given) if isinstance(given, list) else []
    return {
        "answered": answered,
        "recalled": _scale(data.get("recalled", 0), 0, answered, _("Flashcards")),
        "points": _scale(data.get("points", 0), 0, 1000, _("points")),
        "courses": [_text(str(c), "course") for c in courses[:CARDS_COURSES] if str(c).strip()],
    }


BADGE_KEY = re.compile(r"(?:[a-z_]{2,40}-[1-4]|rare-[a-z_]{2,40})")


def badge_fields(data: Mapping[str, object]) -> dict:
    """D282: a badge's key, as `crests` names it: a family and its tier ("streak-2"), or a
    rare one ("rare-first"). Whether it was posted on its own is kept too."""
    key = str(data.get("key") or "")
    if not BADGE_KEY.fullmatch(key):
        raise SocialError(_("that is not one of the app's badges"))
    return {"key": key, "auto": bool(data.get("auto"))}


def renew_cards_post(store: Store, token: str, post_id: str, data: Mapping[str, object]) -> bool:
    """D249: the day's flashcards post with the day's counts as they are now, its kudos and
    comments kept. False when it is not the student's own post of that kind."""
    clean = {**cards_fields(data), "photos": []}
    with store.connection() as db:
        changed = db.execute(
            "UPDATE posts SET data = ? WHERE id = ? AND token = ? AND kind = 'cards'",
            (json.dumps(clean), post_id, token),
        ).rowcount
    return bool(changed)


def question_fields(data: Mapping[str, object]) -> dict:
    """D240: a question's course, lecture or topic, and words, checked."""
    question = _text(str(data.get("question") or ""), "question", required=True)
    if len(question) < 3:
        raise SocialError(_("ask a question in a few words"))
    return {
        "course": _text(str(data.get("course") or ""), "course", required=True),
        "lecture": _text(str(data.get("lecture") or ""), "lecture"),
        "question": question,
    }


def _tutor_answer(given: object) -> dict | None:
    """D240: the tutor's first answer to a question as a post keeps it: its answer, its
    points, its questions to test oneself and the files it read, cut to the coach's limits."""
    if not isinstance(given, dict) or not str(given.get("answer") or "").strip():
        return None

    def words(value: object, most: int) -> str:
        return " ".join(str(value or "").split())[:most]

    return {
        "answer": words(given.get("answer"), 1200),
        "points": [words(p, 300) for p in list(given.get("points") or [])[:TUTOR_POINTS] if words(p, 300)],
        "check": [
            {"question": words(c.get("question"), 300), "answer": words(c.get("answer"), 600)}
            for c in list(given.get("check") or [])[:TUTOR_CHECKS]
            if isinstance(c, dict) and words(c.get("question"), 300) and words(c.get("answer"), 600)
        ],
        "sources": [words(x, 120) for x in list(given.get("sources") or [])[:TUTOR_SOURCES] if words(x, 120)],
    }


def carry_over(store: Store, token: str, old_id: str, new_id: str) -> bool:
    """D278: what an activity posted on its own received (kudos and reactions, comments, checks,
    reports, and the link it was sent with, D233) moved to the full post the diary made of it, and
    the first post gone. False when the first is not the student's own."""
    with store.connection() as db:
        if db.execute("SELECT 1 FROM posts WHERE id = ? AND token = ?", (old_id, token)).fetchone() is None:
            return False
        for table in ("kudos", "comments", "checks", "shared_cards", "names", "companions"):
            db.execute(f"UPDATE {table} SET post = ? WHERE post = ?", (new_id, old_id))
        db.execute("UPDATE reports SET target = ? WHERE target = ?", (new_id, old_id))
    return delete_post(store, token, old_id)


def change_data(store: Store, token: str, post_id: str, **values: object) -> bool:
    """Some of what the student's own post holds, changed (D370); the rest as it is."""
    post = get_post(store, post_id)
    if post is None or post.token != token:
        return False
    data = json.dumps({**post.data, **values}, ensure_ascii=False)
    with store.connection() as db:
        db.execute("UPDATE posts SET data = ? WHERE id = ? AND token = ?", (data, post_id, token))
    return True


def get_post(store: Store, post_id: str) -> Post | None:
    with store.connection() as db:
        row = db.execute(f"SELECT {_COLUMNS} FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row(row) if row else None


def posts_of(store: Store, token: str, kind: str | None = None, limit: int = -1) -> list[Post]:
    """A student's own posts, newest first: the diary. All of them unless told how many: read two hundred at a
    time, it let the oldest out of the hours, the streak and the records of who logs most (AUDIT 266)."""
    query = f"SELECT {_COLUMNS} FROM posts WHERE token = ?"
    args: list = [token]
    if kind:
        query += " AND kind = ?"
        args.append(kind)
    with store.connection() as db:
        rows = db.execute(query + " ORDER BY day DESC, created DESC LIMIT ?", (*args, limit)).fetchall()
    return [_row(r) for r in rows]


def restore_post(store: Store, post: Post) -> None:
    """One's own entry put back as it was, a moment after it was thrown away (D417): with its words, not with
    photos nor with what others left on it, which a session just ended has not had the time for."""
    with store.connection() as db:
        db.execute(
            f"INSERT OR IGNORE INTO posts ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                post.id,
                post.token,
                post.kind,
                post.created,
                post.day,
                post.visibility,
                json.dumps(post.data),
                int(post.hidden),
            ),
        )


def delete_post(store: Store, token: str, post_id: str) -> bool:
    """Delete one's own post, with what others left on it, its photos and the link it was sent
    with (D318: a session taken back is taken back from there too)."""
    post = get_post(store, post_id)
    if post is None or post.token != token:
        return False
    with store.connection() as db:
        db.execute("DELETE FROM reports WHERE target IN (SELECT id FROM comments WHERE post = ?)", (post_id,))
        db.execute(
            "DELETE FROM comment_likes WHERE comment IN (SELECT id FROM comments WHERE post = ?)", (post_id,)
        )
        db.execute("DELETE FROM names WHERE post = ?", (post_id,))
        db.execute("DELETE FROM companions WHERE post = ?", (post_id,))
        db.execute("DELETE FROM comments WHERE post = ?", (post_id,))
        db.execute("DELETE FROM kudos WHERE post = ?", (post_id,))
        db.execute("DELETE FROM checks WHERE post = ?", (post_id,))
        db.execute("DELETE FROM reports WHERE target = ?", (post_id,))
        db.execute("DELETE FROM photos WHERE post = ?", (post_id,))
        db.execute("DELETE FROM shared_cards WHERE post = ?", (post_id,))
        db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    for name in [*post.data.get("photos", []), *(f["name"] for f in post.data.get("pdfs", []))]:
        (store.photos / name).unlink(missing_ok=True)
    return True


def set_visibility(store: Store, token: str, post_id: str, visibility: str) -> bool:
    if visibility == GROUP:
        # Back to the group it was shared with, while its author is still a member.
        post = get_post(store, post_id)
        if post is None or post.token != token or not _joined(store, token, post.data.get("group", "")):
            raise SocialError(_("choose one of your study groups"))
    elif visibility not in VISIBILITIES:
        raise SocialError(_("choose who sees it: only you, your followers, or everyone"))
    with store.connection() as db:
        return bool(
            db.execute(
                "UPDATE posts SET visibility = ? WHERE id = ? AND token = ?", (visibility, post_id, token)
            ).rowcount
        )


def photo_post(store: Store, name: str) -> Post | None:
    """The post a photo belongs to, to decide who may see it."""
    if not PHOTO_NAME.fullmatch(name):
        return None
    with store.connection() as db:
        row = db.execute("SELECT post FROM photos WHERE name = ?", (name,)).fetchone()
    return get_post(store, row[0]) if row else None


def may_see(store: Store, viewer: str | None, post: Post) -> bool:
    """Whether `viewer` (a token, or None for someone without a plan) may see
    `post`: its author always; anyone for "everyone"; accepted followers for
    "followers"; and never across a block, nor a hidden post except its author."""
    if viewer == post.token:
        return True
    if post.hidden or post.visibility == "me":
        return False
    if viewer is not None and blocked_between(store, viewer, post.token):
        return False
    if post.visibility == "everyone":
        return True
    if post.visibility == GROUP:
        group = post.data.get("group", "")
        return viewer is not None and in_group(store, post) and _joined(store, viewer, group)
    return viewer is not None and follows(store, viewer, post.token)


def _joined(store: Store, token: str, group_id: str) -> bool:
    with store.connection() as db:
        return (
            db.execute(
                "SELECT 1 FROM group_members WHERE grp = ? AND token = ? AND joined IS NOT NULL",
                (group_id, token),
            ).fetchone()
            is not None
        )


def in_group(store: Store, post: Post) -> bool:
    """Whether a note shared with a group still reaches it: its author is still a
    member (D85). A note leaves the group with its author."""
    return post.visibility == GROUP and _joined(store, post.token, post.data.get("group", ""))


def follows(store: Store, follower: str, followed: str) -> bool:
    with store.connection() as db:
        row = db.execute(
            "SELECT 1 FROM follows WHERE follower = ? AND followed = ? AND status = 'accepted'",
            (follower, followed),
        ).fetchone()
    return row is not None


def mutual_follows(store: Store, token: str) -> list[str]:
    """The people `token` follows who follow them back, both follows accepted: the friends
    a weekly league is played with (D189)."""
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT a.followed FROM follows a
            JOIN follows b ON b.follower = a.followed AND b.followed = a.follower AND b.status = 'accepted'
            WHERE a.follower = ? AND a.status = 'accepted'
            """,
            (token,),
        ).fetchall()
    return [r[0] for r in rows]


def blocked_between(store: Store, a: str, b: str) -> bool:
    with store.connection() as db:
        row = db.execute(
            "SELECT 1 FROM blocks WHERE (blocker = ? AND blocked = ?) OR (blocker = ? AND blocked = ?)",
            (a, b, b, a),
        ).fetchone()
    return row is not None


# --------------------------------------------------------------------------- #
# Profiles (D16)
# --------------------------------------------------------------------------- #

HANDLE = re.compile(r"[a-z0-9_.]{3,20}")
RESERVED = frozenset(
    {"admin", "administrator", "moderator", "support", "help", "staff", "official", "studyplan"}
)
PROFILE_LIMITS = {"university": 120, "programme": 80, "bio": 280}
# The year of study, as a code; the pages say it in words (D39). Countries name
# their years differently: these are broad on purpose.
YEARS = ("1", "2", "3", "4", "master", "phd", "other")


@dataclass(frozen=True)
class Profile:
    token: str
    handle: str
    university: str
    programme: str
    bio: str
    created: str
    year: str = ""
    country: str = ""  # ISO 3166 code, when the university was chosen from the list
    flag: str = ""  # D143: where the student is from, as they chose it ("" for none)
    avatar: str = ""  # D153: the avatar they made, its parts' names as JSON ("" for none)

    def public(self) -> dict:
        """What anyone in the network may see: never the token."""
        return {
            "handle": self.handle,
            "university": self.university,
            "programme": self.programme,
            "bio": self.bio,
            "year": self.year,
            "flag": "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in self.country if "A" <= c <= "Z"),
            # D143: the round badge on their initial, the country they chose as theirs.
            "badge": self.flag,
            # The avatar: the handle's first letter on one of the seven colours, or since D153
            # the avatar the student made, drawn where their initial was.
            "initial": self.handle[:1].upper(),
            "hue": f"c{sum(self.handle.encode()) % 7}",
            "face": _face(self.avatar),
        }


def _face(saved: str) -> dict[str, str] | None:
    """An avatar kept on a profile (D153): its parts' names, letters, digits and dashes
    only (they become class names), or None."""
    try:
        parts = json.loads(saved) if saved else None
    except ValueError:
        return None
    if not isinstance(parts, dict):
        return None
    clean = {str(k): str(v) for k, v in parts.items() if re.fullmatch(r"[a-z0-9-]{1,20}", str(v))}
    return clean or None


_PROFILE = "token, handle, university, programme, bio, created, year, country, flag, avatar"


def settle_universities(store: Store) -> int:
    """AUDIT 267: a university written its short way before the list knew it ("PSL") takes the
    list's name, so that its students and those who join now are at the same one; so does one the
    list has by another name since ("University of Bologna", D363); and so do the topics they
    shared. How many profiles changed: none, once done."""
    changed = 0
    with store.connection() as db:
        written = db.execute("SELECT DISTINCT university, country FROM profiles").fetchall()
        for name, country in written:
            listed = universities.called(name, country or None)
            if listed is None or (listed.name, listed.country) == (name, country):
                continue
            changed += db.execute(
                "UPDATE profiles SET university = ?, country = ? WHERE university = ? AND country = ?",
                (listed.name, listed.country, name, country),
            ).rowcount
            db.execute(
                "UPDATE OR IGNORE course_topics SET university = ? WHERE university = ?", (listed.name, name)
            )
    return changed


def get_profile(store: Store, token: str) -> Profile | None:
    with store.connection() as db:
        row = db.execute(f"SELECT {_PROFILE} FROM profiles WHERE token = ?", (token,)).fetchone()
    return Profile(*row) if row else None


def set_flag(store: Store, token: str, code: str, avatar: str = "") -> None:
    """The flag a student chose for their avatar (D143), on their profile so that others
    see it on their initial, and since D153 the avatar itself, as JSON of its parts'
    names; nothing without a profile. Both are checked by the caller."""
    with store.connection() as db:
        db.execute("UPDATE profiles SET flag = ?, avatar = ? WHERE token = ?", (code, avatar, token))


def profile_by_handle(store: Store, handle: str) -> Profile | None:
    with store.connection() as db:
        row = db.execute(
            f"SELECT {_PROFILE} FROM profiles WHERE handle = ?", (handle.lstrip("@"),)
        ).fetchone()
    return Profile(*row) if row else None


def set_profile(
    store: Store,
    token: str,
    *,
    handle: str,
    university: str,
    programme: str,
    bio: str = "",
    year: str = "",
    country: str | None = None,
    old_enough: bool,
    now: datetime | None = None,
) -> Profile:
    """Create or change a profile. The handle is unique (ignoring case), the
    student says they are 15 or older (D16). A university typed as the list writes
    it (D39) is kept as the list writes it, with its country; `country` is the
    student's own, which the list prefers when two have the same name."""
    handle = handle.strip().lstrip("@").lower()
    if not HANDLE.fullmatch(handle):
        raise SocialError(_("a handle is 3 to 20 letters, digits, _ or ."))
    if handle in RESERVED:
        raise SocialError(_("that handle is reserved; choose another"))
    if not old_enough:
        raise SocialError(_("the network is for people aged 15 or older"))
    values = {
        "university": " ".join(university.split()),
        "programme": " ".join(programme.split()),
        "bio": bio.strip(),
    }
    for field, limit in PROFILE_LIMITS.items():
        if len(values[field]) > limit:
            raise SocialError(_("at most {n} characters here", n=limit))
    if not values["university"]:
        raise SocialError(_("say which university you are at"))
    if year not in ("", *YEARS):
        raise SocialError(_("choose a year from the list"))
    listed = universities.called(values["university"], country)  # "PSL" too (AUDIT 267)
    if listed is not None:
        values["university"] = listed.name
    values["year"] = year
    values["country"] = listed.country if listed is not None else ""
    taken = profile_by_handle(store, handle)
    if taken is not None and taken.token != token:
        raise SocialError(_("@{handle} is taken; choose another", handle=handle))
    with store.connection() as db, contextlib.suppress(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT INTO profiles (token, handle, university, programme, bio, created, year, country)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (token) DO UPDATE SET
                handle = excluded.handle, university = excluded.university,
                programme = excluded.programme, bio = excluded.bio,
                year = excluded.year, country = excluded.country
            """,
            (
                token,
                handle,
                values["university"],
                values["programme"],
                values["bio"],
                _now(now),
                values["year"],
                values["country"],
            ),
        )
    profile = get_profile(store, token)
    if profile is None or profile.handle != handle:  # taken between the check and the write
        raise SocialError(_("@{handle} is taken; choose another", handle=handle))
    return profile


def search_profiles(store: Store, viewer: str, query: str, limit: int = 20) -> list[Profile]:
    """People by handle, university or programme, not counting those blocked
    either way."""
    like = f"%{query.strip().lstrip('@').lower()}%"
    if len(like) < 4:
        return []
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {_PROFILE} FROM profiles
            WHERE token != :v AND (handle LIKE :q OR LOWER(university) LIKE :q OR LOWER(programme) LIKE :q)
              AND token NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
              AND token NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
            ORDER BY handle LIMIT :n
            """,
            {"v": viewer, "q": like, "n": limit},
        ).fetchall()
    return [Profile(*r) for r in rows]


def classmates(store: Store, viewer: str, limit: int = 30) -> list[Profile]:
    """People at the viewer's university (D39), those of the same programme and
    year first, not counting those blocked either way. Universities are compared
    as written, ignoring case: choosing from the list makes them match."""
    me = get_profile(store, viewer)
    if me is None or not me.university:
        return []
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {_PROFILE} FROM profiles
            WHERE token != :v AND LOWER(university) = LOWER(:u)
              AND token NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
              AND token NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
            ORDER BY LOWER(programme) != LOWER(:p), year != :y, handle LIMIT :n
            """,
            {"v": viewer, "u": me.university, "p": me.programme, "y": me.year, "n": limit},
        ).fetchall()
    return [Profile(*r) for r in rows]


# --------------------------------------------------------------------------- #
# Follows: asked for, accepted by the person followed (D16)
# --------------------------------------------------------------------------- #


def follow_status(store: Store, follower: str, followed: str) -> str | None:
    """ "accepted", "pending" or None."""
    with store.connection() as db:
        row = db.execute(
            "SELECT status FROM follows WHERE follower = ? AND followed = ?", (follower, followed)
        ).fetchone()
    return row[0] if row else None


def ask_to_follow(store: Store, follower: str, followed: str, now: datetime | None = None) -> str:
    if follower == followed:
        raise SocialError(_("you cannot follow yourself"))
    if get_profile(store, follower) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    if blocked_between(store, follower, followed):
        raise SocialError(_("you cannot follow this person"))
    with store.connection() as db:
        db.execute(
            "INSERT OR IGNORE INTO follows (follower, followed, status, created) VALUES (?, ?, 'pending', ?)",
            (follower, followed, _now(now)),
        )
    return follow_status(store, follower, followed) or "pending"


def answer_request(
    store: Store, followed: str, follower: str, accept: bool, now: datetime | None = None
) -> None:
    """D295: an accepted follow is dated when it was accepted, so the one who asked can be told."""
    with store.connection() as db:
        if accept:
            db.execute(
                "UPDATE follows SET status = 'accepted', created = ? "
                "WHERE follower = ? AND followed = ? AND status = 'pending'",
                (_now(now), follower, followed),
            )
        else:
            db.execute("DELETE FROM follows WHERE follower = ? AND followed = ?", (follower, followed))


def unfollow(store: Store, follower: str, followed: str) -> None:
    """Stop following, withdraw a request, or (called the other way round) remove
    a follower."""
    with store.connection() as db:
        db.execute("DELETE FROM follows WHERE follower = ? AND followed = ?", (follower, followed))


def relations(store: Store, token: str) -> dict[str, list[Profile]]:
    """Who asks to follow, who follows, who is followed: for the student only."""
    out: dict[str, list[Profile]] = {}
    queries = {
        "requests": "SELECT follower FROM follows WHERE followed = ? AND status = 'pending'",
        "followers": "SELECT follower FROM follows WHERE followed = ? AND status = 'accepted'",
        "following": "SELECT followed FROM follows WHERE follower = ? AND status = 'accepted'",
        "asked": "SELECT followed FROM follows WHERE follower = ? AND status = 'pending'",
    }
    with store.connection() as db:
        for name, query in queries.items():
            tokens = [t for (t,) in db.execute(query, (token,))]
            rows = [
                db.execute(f"SELECT {_PROFILE} FROM profiles WHERE token = ?", (t,)).fetchone()
                for t in tokens
            ]
            out[name] = sorted((Profile(*r) for r in rows if r), key=lambda p: p.handle)
    return out


# D295: what a notification tells, since a moment: requests to follow the student, their requests
# accepted, reactions and comments on their posts, and newcomers at their university. Never anyone
# blocked either way.
_NOT_BLOCKED = """
    AND {who} NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
    AND {who} NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
"""


def _profiles_by(store: Store, query: str, args: Mapping[str, object]) -> list[Profile]:
    with store.connection() as db:
        tokens = [t for (t,) in db.execute(query, args)]
        rows = [
            db.execute(f"SELECT {_PROFILE} FROM profiles WHERE token = ?", (t,)).fetchone() for t in tokens
        ]
    return [Profile(*r) for r in rows if r]


def requests_since(store: Store, token: str, since: datetime) -> list[Profile]:
    """Who asked to follow the student since `since`, newest first."""
    query = (
        "SELECT follower FROM follows WHERE followed = :v AND status = 'pending' AND created >= :s"
        + _NOT_BLOCKED.format(who="follower")
        + " ORDER BY created DESC"
    )
    return _profiles_by(store, query, {"v": token, "s": _now(since)})


def accepted_since(store: Store, token: str, since: datetime) -> list[Profile]:
    """Whose answer let the student follow them, since `since`, newest first."""
    query = (
        "SELECT followed FROM follows WHERE follower = :v AND status = 'accepted' AND created >= :s"
        + _NOT_BLOCKED.format(who="followed")
        + " ORDER BY created DESC"
    )
    return _profiles_by(store, query, {"v": token, "s": _now(since)})


def newcomers_since(store: Store, token: str, since: datetime, limit: int = 20) -> list[Profile]:
    """Who joined the network at the student's university since `since`, newest first."""
    me = get_profile(store, token)
    if me is None or not me.university:
        return []
    query = (
        "SELECT token FROM profiles WHERE token != :v AND LOWER(university) = LOWER(:u) AND created >= :s"
        + _NOT_BLOCKED.format(who="token")
        + " ORDER BY created DESC LIMIT :n"
    )
    return _profiles_by(store, query, {"v": token, "u": me.university, "s": _now(since), "n": limit})


@dataclass(frozen=True)
class Reply:
    """A reaction or a comment someone left on one of the student's posts (D295)."""

    key: str  # what it is, once: told about once
    kind: str  # "reaction" or "comment"
    who: Profile
    post: str
    created: str
    body: str = ""


def replies_since(store: Store, token: str, since: datetime) -> list[Reply]:
    """Reactions and comments others left on the student's posts since `since`, newest first."""
    args = {"v": token, "s": _now(since)}
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT 'reaction', k.post || ':' || k.token, k.token, k.post, k.created, '' FROM kudos k
            JOIN posts p ON p.id = k.post
            WHERE p.token = :v AND k.token != :v AND k.created >= :s"""
            + _NOT_BLOCKED.format(who="k.token")
            + """
            UNION ALL
            SELECT 'comment', c.id, c.token, c.post, c.created, c.body FROM comments c
            JOIN posts p ON p.id = c.post
            WHERE p.token = :v AND c.token != :v AND c.hidden = 0 AND c.created >= :s"""
            + _NOT_BLOCKED.format(who="c.token")
            + " ORDER BY 5 DESC",
            args,
        ).fetchall()
    out = []
    for kind, key, who, post, created, body in rows:
        profile = get_profile(store, who)
        if profile is not None:
            out.append(Reply(f"{kind}-{key}", kind, profile, post, created, body))
    return out


def happened_since(store: Store, token: str, since: datetime) -> list[tuple[str, str, str, str, str]]:
    """What others did towards the student since `since`, newest first, as (kind, post, who, words, when): a
    "comment" or a "reaction" on one of their posts, an "asked" to follow them, an "accepted" of theirs
    (D331). Names are left to whoever shows it: a number on every page needs none."""
    query = (
        """
        SELECT 'reaction', k.post, k.token, '', k.created FROM kudos k JOIN posts p ON p.id = k.post
        WHERE p.token = :v AND k.token != :v AND k.created >= :s"""
        + _NOT_BLOCKED.format(who="k.token")
        + """
        UNION ALL
        SELECT 'comment', c.post, c.token, c.body, c.created FROM comments c JOIN posts p ON p.id = c.post
        WHERE p.token = :v AND c.token != :v AND c.hidden = 0 AND c.created >= :s"""
        + _NOT_BLOCKED.format(who="c.token")
        + """
        UNION ALL
        SELECT 'asked', '', follower, '', created FROM follows
        WHERE followed = :v AND status = 'pending' AND created >= :s"""
        + _NOT_BLOCKED.format(who="follower")
        + """
        UNION ALL
        SELECT 'accepted', '', followed, '', created FROM follows
        WHERE follower = :v AND status = 'accepted' AND created >= :s"""
        + _NOT_BLOCKED.format(who="followed")
        + " ORDER BY 5 DESC"
    )
    with store.connection() as db:
        return [tuple(r) for r in db.execute(query, {"v": token, "s": _now(since)}).fetchall()]


# --------------------------------------------------------------------------- #
# Feeds, kudos and comments
# --------------------------------------------------------------------------- #

_VISIBLE_TO_FOLLOWERS = """
    p.hidden = 0
    AND p.token NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
    AND p.token NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
"""


def feed_following(store: Store, viewer: str, limit: int = 30, before: str | None = None) -> list[Post]:
    """One's own shared posts and those of people one follows (accepted) that
    they show to followers or everyone, newest first. Posts kept for oneself stay
    in the diary."""
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT p.id, p.token, p.kind, p.created, p.day, p.visibility, p.data, p.hidden FROM posts p
            WHERE ((p.token = :v AND p.visibility != 'me') OR (
                    p.visibility IN ('followers', 'everyone')
                    AND p.token IN (SELECT followed FROM follows WHERE follower = :v AND status = 'accepted')
                    AND {_VISIBLE_TO_FOLLOWERS}))
              AND (:before IS NULL OR p.created < :before)
            ORDER BY p.created DESC LIMIT :n
            """,
            {"v": viewer, "before": before, "n": limit},
        ).fetchall()
    return [_row(r) for r in rows]


def feed_explore(
    store: Store,
    viewer: str,
    *,
    university: str = "",
    programme: str = "",
    course: str = "",
    kind: str = "",
    author: str | None = None,
    limit: int = 30,
    before: str | None = None,
) -> list[Post]:
    """Everyone-posts across universities and programmes, newest first, filtered
    by the author's university and programme, the post's course and kind."""
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT p.id, p.token, p.kind, p.created, p.day, p.visibility, p.data, p.hidden
            FROM posts p JOIN profiles a ON a.token = p.token
            WHERE p.visibility = 'everyone' AND {_VISIBLE_TO_FOLLOWERS}
              AND (:uni = '' OR LOWER(a.university) LIKE :uni)
              AND (:prog = '' OR LOWER(a.programme) LIKE :prog)
              AND (:course = '' OR LOWER(json_extract(p.data, '$.course')) LIKE :course)
              AND (:kind = '' OR p.kind = :kind)
              AND (:author IS NULL OR p.token = :author)
              AND (:before IS NULL OR p.created < :before)
            ORDER BY p.created DESC LIMIT :n
            """,
            {
                "v": viewer,
                "uni": f"%{university.lower()}%" if university else "",
                "prog": f"%{programme.lower()}%" if programme else "",
                "course": f"%{course.lower()}%" if course else "",
                "kind": kind if kind in KINDS else "",
                "author": author,
                "before": before,
                "n": limit,
            },
        ).fetchall()
    return [_row(r) for r in rows]


def posts_by(store: Store, viewer: str, author: str, limit: int = 30) -> list[Post]:
    """What `viewer` may see of `author`'s posts, newest first."""
    with store.connection() as db:
        rows = db.execute(
            f"SELECT {_COLUMNS} FROM posts WHERE token = ? ORDER BY created DESC LIMIT ?", (author, limit * 3)
        ).fetchall()
    return [p for p in map(_row, rows) if may_see(store, viewer, p)][:limit]


def questions_on(store: Store, viewer: str, course: str, limit: int = 20) -> list[Post]:
    """D240: the questions asked on a course (its name, ignoring case and spaces) that
    `viewer` may see, their own among them: those of the viewer's university first,
    then the newest; never hidden, nor across a block."""
    me = get_profile(store, viewer)
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {", ".join("p." + c.strip() for c in _COLUMNS.split(","))} FROM posts p
            LEFT JOIN profiles a ON a.token = p.token
            WHERE p.kind = 'question'
              AND LOWER(TRIM(json_extract(p.data, '$.course'))) = LOWER(TRIM(:course))
              AND (p.token = :v OR (p.hidden = 0 AND p.visibility != 'me'))
            ORDER BY (:uni != '' AND LOWER(COALESCE(a.university, '')) = LOWER(:uni)) DESC, p.created DESC
            LIMIT :n
            """,
            {
                "v": viewer,
                "course": " ".join(course.split()),
                "uni": me.university if me else "",
                "n": limit * 3,
            },
        ).fetchall()
    return [p for p in map(_row, rows) if may_see(store, viewer, p)][:limit]


def methods_for(store: Store, viewer: str, limit: int = 60) -> list[Post]:
    """D229: the study methods students wrote that `viewer` may see, their own among them, newest
    first: shared with everyone, or with followers and followed, never hidden nor across a block."""
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {_COLUMNS} FROM posts
            WHERE kind = 'method' AND (token = ? OR (hidden = 0 AND visibility != 'me'))
            ORDER BY created DESC LIMIT ?
            """,
            (viewer, limit * 3),
        ).fetchall()
    return [p for p in map(_row, rows) if may_see(store, viewer, p)][:limit]


def toggle_kudos(store: Store, token: str, post: Post, now: datetime | None = None) -> bool:
    """Give kudos, or take them back; True if given. One per person per post."""
    if not may_see(store, token, post):
        raise SocialError(_("this post is not, or no longer, visible to you"))
    if get_profile(store, token) is None and post.token != token:
        raise SocialError(_("choose a handle first, in your profile"))
    if post.kind == "notes" and post.token == token:
        raise SocialError(_("others mark your notes helpful; you cannot mark your own"))
    if post.kind == "method" and post.token == token:
        raise SocialError(_("others mark your method helpful; you cannot mark your own"))
    with store.connection() as db:
        gone = db.execute("DELETE FROM kudos WHERE post = ? AND token = ?", (post.id, token)).rowcount
        if not gone:
            db.execute(
                "INSERT INTO kudos (post, token, created) VALUES (?, ?, ?)", (post.id, token, _now(now))
            )
    return not gone


def kudos_of(store: Store, post_ids: Iterable[str], viewer: str) -> dict[str, tuple[int, bool]]:
    """Per post: how many kudos, and whether `viewer` gave one."""
    ids = list(post_ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        counts = dict(
            db.execute(f"SELECT post, COUNT(*) FROM kudos WHERE post IN ({marks}) GROUP BY post", ids)
        )
        mine = {
            p
            for (p,) in db.execute(
                f"SELECT post FROM kudos WHERE token = ? AND post IN ({marks})", [viewer, *ids]
            )
        }
    return {i: (counts.get(i, 0), i in mine) for i in ids}


# A session's reactions (D108): kudos, and three more. Notes keep their one "helpful"
# mark and explanations their "I got it" (both `toggle_kudos`): the notes library
# ranks by them (D26), and a reaction that only says "helpful" in four ways would not
# rank fairly. Kudos given before D108 are the first reaction.
REACTIONS = ("kudos", "fire", "strong", "brain")


def react(store: Store, token: str, post: Post, kind: str, now: datetime | None = None) -> str | None:
    """React to a session, or take the reaction back: the same one again takes it
    back, another replaces it; one per person per post. Returns the reaction kept."""
    if kind not in REACTIONS:
        raise SocialError(_("choose a reaction from the list"))
    if post.kind != "session" and kind != "kudos":
        raise SocialError(_("only a study session takes these reactions"))
    if post.kind == "session" and post.token == token:
        raise SocialError(_("others react to your sessions; you cannot react to your own"))
    if not may_see(store, token, post):
        raise SocialError(_("this post is not, or no longer, visible to you"))
    if get_profile(store, token) is None and post.token != token:
        raise SocialError(_("choose a handle first, in your profile"))
    if post.kind == "notes" and post.token == token:
        raise SocialError(_("others mark your notes helpful; you cannot mark your own"))
    with store.connection() as db:
        row = db.execute("SELECT kind FROM kudos WHERE post = ? AND token = ?", (post.id, token)).fetchone()
        if row is not None and row[0] == kind:
            db.execute("DELETE FROM kudos WHERE post = ? AND token = ?", (post.id, token))
            return None
        db.execute(
            "INSERT INTO kudos (post, token, created, kind) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (post, token) DO UPDATE SET kind = excluded.kind, created = excluded.created",
            (post.id, token, _now(now), kind),
        )
    return kind


def reactors_of(
    store: Store, post_ids: Iterable[str], viewer: str, limit: int | None = None
) -> dict[str, list[tuple[str, str]]]:
    """D287: per post, who reacted and with what (kudos, a session's reactions, a helpful mark), the
    newest first, `limit` of them if given; never someone across a block with `viewer`, as comments."""
    ids = list(post_ids)
    out: dict[str, list[tuple[str, str]]] = {i: [] for i in ids}
    if not ids:
        return out
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT post, token, kind FROM kudos k
            WHERE post IN ({marks})
              AND k.token NOT IN (SELECT blocked FROM blocks WHERE blocker = ?)
              AND k.token NOT IN (SELECT blocker FROM blocks WHERE blocked = ?)
            ORDER BY created DESC
            """,
            [*ids, viewer, viewer],
        ).fetchall()
    for post, token, kind in rows:
        if limit is None or len(out[post]) < limit:
            out[post].append((token, kind or "kudos"))
    return out


def reactions_of(store: Store, post_ids: Iterable[str], viewer: str) -> dict[str, dict]:
    """Per post: how many of each reaction, and `viewer`'s own (None if none)."""
    ids = list(post_ids)
    out: dict[str, dict] = {i: {"counts": dict.fromkeys(REACTIONS, 0), "mine": None} for i in ids}
    if not ids:
        return out
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        for post, kind, n in db.execute(
            f"SELECT post, kind, COUNT(*) FROM kudos WHERE post IN ({marks}) GROUP BY post, kind", ids
        ):
            if kind in REACTIONS:
                out[post]["counts"][kind] = n
        for post, kind in db.execute(
            f"SELECT post, kind FROM kudos WHERE token = ? AND post IN ({marks})", [viewer, *ids]
        ):
            out[post]["mine"] = kind
    return out


# Studying now (D108): while a focus session runs, the people who follow a student see
# that they are studying, the course and since when, if the student said yes; nobody
# else, and never anyone blocked either way. A row lasts until the session ends, and
# is not shown past its `until` if the session never said it ended.
PRESENCE_SHOWN = 8


def studying_now_on(store: Store, token: str) -> bool:
    with store.connection() as db:
        row = db.execute("SELECT studying_now FROM profiles WHERE token = ?", (token,)).fetchone()
    return bool(row and row[0])


def set_studying_now(store: Store, token: str, on: bool) -> None:
    """The student's yes, or no, to Studying now; a no takes the row away at once."""
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    with store.connection() as db:
        db.execute("UPDATE profiles SET studying_now = ? WHERE token = ?", (int(bool(on)), token))
        if not on:
            db.execute("DELETE FROM presence WHERE token = ?", (token,))


def mark_present(
    store: Store, token: str, course: str, started: datetime, until: datetime, place: str | None = None
) -> bool:
    """A focus session running: shown to followers if the student said yes; True if so.
    `place` is where the student chose to be seen on the map (D133), if anywhere."""
    if not studying_now_on(store, token):
        clear_presence(store, token)
        return False
    with store.connection() as db:
        db.execute(
            "INSERT INTO presence (token, course, started, until, place) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (token) DO UPDATE SET course = excluded.course, started = excluded.started, "
            "until = excluded.until, place = excluded.place",
            (token, course[: LIMITS["course"]], _now(started), _now(until), place or None),
        )
    return True


def clear_presence(store: Store, token: str) -> None:
    with store.connection() as db:
        db.execute("DELETE FROM presence WHERE token = ?", (token,))


def present_followed(
    store: Store, viewer: str, now: datetime | None = None, limit: int = PRESENCE_SHOWN
) -> list[tuple[Profile, str, datetime]]:
    """The people `viewer` follows who are studying now, newest first: each with the
    course and when they started. Rows past their `until` go."""
    stamp = _now(now)
    with store.connection() as db:
        db.execute("DELETE FROM presence WHERE until < ?", (stamp,))
        rows = db.execute(
            """
            SELECT x.token, x.course, x.started FROM presence x
            JOIN follows f ON f.followed = x.token AND f.follower = :v AND f.status = 'accepted'
            JOIN profiles p ON p.token = x.token AND p.studying_now = 1
            WHERE x.token != :v AND NOT EXISTS (
                SELECT 1 FROM blocks b
                WHERE (b.blocker = :v AND b.blocked = x.token) OR (b.blocker = x.token AND b.blocked = :v)
            )
            ORDER BY x.started DESC LIMIT :n
            """,
            {"v": viewer, "n": limit},
        ).fetchall()
    out = []
    for token, course, started in rows:
        profile = get_profile(store, token)
        if profile is not None:
            out.append((profile, course, datetime.fromisoformat(started)))
    return out


# A cheer (D178, the owner's 4C): a follower who sees a student in Studying now taps to
# cheer them on, and the student sees who on their focus page while it runs. One a pair
# every `CHEER_EVERY`; a cheer is kept a day, then swept.
CHEER_EVERY = timedelta(minutes=10)
CHEER_KEPT = timedelta(days=1)


def cheer(store: Store, sender: str, receiver: str, now: datetime | None = None) -> bool:
    """A cheer from `sender` to `receiver`, who must be studying now and seen by the sender
    as Studying now shows them (followed, their yes, no block either way). False when the
    pair's last cheer is too recent: it is not sent twice."""
    moment = now or datetime.now(UTC)
    stamp = _now(moment)
    with store.connection() as db:
        seen = db.execute(
            """
            SELECT 1 FROM presence x
            JOIN follows f ON f.followed = x.token AND f.follower = :s AND f.status = 'accepted'
            JOIN profiles p ON p.token = x.token AND p.studying_now = 1
            WHERE x.token = :r AND x.until >= :now AND x.token != :s AND NOT EXISTS (
                SELECT 1 FROM blocks b
                WHERE (b.blocker = :s AND b.blocked = :r) OR (b.blocker = :r AND b.blocked = :s)
            )
            """,
            {"s": sender, "r": receiver, "now": stamp},
        ).fetchone()
        if seen is None:
            raise SocialError(_("they are not studying now"))
        db.execute("DELETE FROM cheers WHERE at < ?", (_now(moment - CHEER_KEPT),))
        recent = db.execute(
            "SELECT 1 FROM cheers WHERE sender = ? AND receiver = ? AND at >= ?",
            (sender, receiver, _now(moment - CHEER_EVERY)),
        ).fetchone()
        if recent is not None:
            return False
        db.execute("INSERT INTO cheers (sender, receiver, at) VALUES (?, ?, ?)", (sender, receiver, stamp))
    return True


def cheers_for(store: Store, receiver: str, since: datetime) -> list[Profile]:
    """Who cheered `receiver` since `since`, the latest first, each once; nobody blocked."""
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT c.sender, MAX(c.at) AS last FROM cheers c
            WHERE c.receiver = :r AND c.at >= :since AND NOT EXISTS (
                SELECT 1 FROM blocks b
                WHERE (b.blocker = :r AND b.blocked = c.sender) OR (b.blocker = c.sender AND b.blocked = :r)
            )
            GROUP BY c.sender ORDER BY last DESC LIMIT 8
            """,
            {"r": receiver, "since": _now(since)},
        ).fetchall()
    out = []
    for token, _last in rows:
        profile = get_profile(store, token)
        if profile is not None:
            out.append(profile)
    return out


# The study map (D133): public places to study (a library, a café), added by students,
# each a name and the point they tapped on the map; the server never learns where a
# student is, only the place they chose. While a focus session runs at a place, the
# people who follow the student see them there by name; everyone else only counts them;
# nobody blocked either way sees or is seen.
PLACE_NAME = 60
PLACES_A_DAY = 10
PLACE_SAME = 0.00045  # degrees, 50 m north to south: a place of the same name this close is that place


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    lat: float
    lon: float


def _point(lat: object, lon: object) -> tuple[float, float]:
    try:
        y, x = float(str(lat)), float(str(lon))
    except ValueError:
        raise SocialError(_("choose the place on the map")) from None
    if not (-85.0 <= y <= 85.0 and -180.0 <= x <= 180.0):
        raise SocialError(_("choose the place on the map"))
    return round(y, 5), round(x, 5)


def add_place(
    store: Store, token: str, name: str, lat: object, lon: object, now: datetime | None = None
) -> Place:
    """A public place to study, or the one of that name already there (within about
    50 m). It needs a handle, as a post does (D16), and a student adds ten a day at most."""
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    name = " ".join(str(name or "").split())[:PLACE_NAME]
    if len(name) < 2:
        raise SocialError(_("give the place a name"))
    y, x = _point(lat, lon)
    stamp = _now(now)
    with store.connection() as db:
        same = db.execute(
            "SELECT id, name, lat, lon FROM places WHERE lower(name) = lower(?) "
            "AND abs(lat - ?) < ? AND abs(lon - ?) < ?",
            (name, y, PLACE_SAME, x, PLACE_SAME),
        ).fetchone()
        if same:
            return Place(*same)
        day_ago = _now((now or datetime.now(UTC)) - timedelta(days=1))
        (added,) = db.execute(
            "SELECT COUNT(*) FROM places WHERE added_by = ? AND created > ?", (token, day_ago)
        ).fetchone()
        if added >= PLACES_A_DAY:
            raise SocialError(_("that is enough new places for today"))
        place = Place(_new_id(), name, y, x)
        db.execute(
            "INSERT INTO places (id, name, lat, lon, added_by, created) VALUES (?, ?, ?, ?, ?, ?)",
            (place.id, place.name, place.lat, place.lon, token, stamp),
        )
    return place


def get_place(store: Store, place_id: str | None) -> Place | None:
    if not place_id:
        return None
    with store.connection() as db:
        row = db.execute("SELECT id, name, lat, lon FROM places WHERE id = ?", (place_id,)).fetchone()
    return Place(*row) if row else None


def places_around(store: Store, lat: float, lon: float, span: float, limit: int = 200) -> list[Place]:
    """The places within `span` degrees of a point, the nearest first."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT id, name, lat, lon FROM places WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? "
            "ORDER BY (lat - ?) * (lat - ?) + (lon - ?) * (lon - ?) LIMIT ?",
            (lat - span, lat + span, lon - span * 1.5, lon + span * 1.5, lat, lat, lon, lon, limit),
        ).fetchall()
    return [Place(*r) for r in rows]


def who_is_where(store: Store, viewer: str, now: datetime | None = None) -> dict[str, dict]:
    """For each place someone studies at now (D133), as `viewer` may see it: the people
    they follow there by profile and course, how many others, and whether the viewer
    is there. Only students who said yes to Studying now (D108) are at a place."""
    stamp = _now(now)
    with store.connection() as db:
        db.execute("DELETE FROM presence WHERE until < ?", (stamp,))
        rows = db.execute(
            "SELECT x.token, x.course, x.place FROM presence x JOIN profiles p ON p.token = x.token "
            "AND p.studying_now = 1 WHERE x.place IS NOT NULL ORDER BY x.started DESC"
        ).fetchall()
        followed = {
            r[0]
            for r in db.execute(
                "SELECT followed FROM follows WHERE follower = ? AND status = 'accepted'", (viewer,)
            )
        }
        blocked = {
            r[0]
            for r in db.execute(
                "SELECT blocked FROM blocks WHERE blocker = :v "
                "UNION SELECT blocker FROM blocks WHERE blocked = :v",
                {"v": viewer},
            )
        }
    out: dict[str, dict] = {}
    for token, course, place in rows:
        here = out.setdefault(place, {"named": [], "others": 0, "me": False})
        if token == viewer:
            here["me"] = True
        elif token in blocked:
            continue
        elif token in followed:
            profile = get_profile(store, token)
            if profile is not None:
                here["named"].append((profile, course))
        else:
            here["others"] += 1
    return out


MAX_COMMENT = 600


@dataclass(frozen=True)
class Comment:
    id: str
    post: str
    token: str
    created: str
    body: str
    hidden: bool
    kind: str = "comment"  # or "fix": a correction suggested to its author (D141)
    accepted: bool = False  # a fix the post's author accepted (D141)
    answers: str = ""  # the comment this one stands under, as an answer to it or to another there (D409)


# Peer checks (D141): a reader of an explanation or of notes says "It's right" with one
# tap, or suggests a fix, a comment its author may accept. A session is vouched for
# instead (D158): a reader who saw what it says or shows was done believes it happened,
# its proof of work, worth points to its author. Both are the same mark, in `checks`.
CHECKED = ("explain", "notes")
VOUCHED = ("session",)


def says_what_was_done(post: Post) -> bool:
    """Whether a session post can be vouched for (D158): it says what was done, in its
    note or its line for anyone, or shows it, in a photo. Minutes alone prove nothing."""
    data = post.data
    return bool(
        str(data.get("simple") or "").strip() or str(data.get("note") or "").strip() or data.get("photos")
    )


COMMENT_KINDS = ("comment", "fix")


def add_comment(
    store: Store,
    token: str,
    post: Post,
    body: str,
    now: datetime | None = None,
    *,
    kind: str = "comment",
    answers: str = "",
) -> Comment:
    """A comment, a fix to suggest (D141), or an answer under a comment of the same post (D409): one level, so
    an answer to an answer stands beside it, under the same comment."""
    if kind not in COMMENT_KINDS:
        raise SocialError(_("a comment, or a fix to suggest"))
    if not may_see(store, token, post):
        raise SocialError(_("this post is not, or no longer, visible to you"))
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    if kind == "fix" and post.kind not in CHECKED:
        raise SocialError(_("fixes are suggested to explanations and notes"))
    if kind == "fix" and post.token == token:
        raise SocialError(_("others suggest fixes to your posts; change your own by posting again"))
    body = body.strip()
    if not body:
        raise SocialError(_("write something"))
    if len(body) > MAX_COMMENT:
        raise SocialError(_("at most {n} characters here", n=MAX_COMMENT))
    with store.connection() as db:
        if answers:
            row = db.execute(
                "SELECT id, answers, token FROM comments WHERE id = ? AND post = ?", (answers, post.id)
            ).fetchone()
            if row is None or blocked_between(store, token, row[2]):
                raise SocialError(_("this comment is not, or no longer, there"))
            answers = row[1] or row[0]
        comment = Comment(_new_id(), post.id, token, _now(now), body, False, kind, False, answers)
        db.execute(
            "INSERT INTO comments (id, post, token, created, body, hidden, kind, answers) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (comment.id, post.id, token, comment.created, body, kind, answers),
        )
    return comment


def comments_on(store: Store, viewer: str, post: Post) -> list[Comment]:
    """A post's comments, oldest first, without hidden ones (except one's own) and
    without those across a block."""
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT id, post, token, created, body, hidden, kind, accepted, answers FROM comments c
            WHERE c.post = :p AND (c.hidden = 0 OR c.token = :v)
              AND c.token NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
              AND c.token NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
            ORDER BY c.created
            """,
            {"p": post.id, "v": viewer},
        ).fetchall()
    return [Comment(i, p, t, c, b, bool(h), k, bool(a), to) for i, p, t, c, b, h, k, a, to in rows]


def comment_counts(store: Store, post_ids: Iterable[str]) -> dict[str, int]:
    ids = list(post_ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        return dict(
            db.execute(
                f"SELECT post, COUNT(*) FROM comments WHERE hidden = 0 AND post IN ({marks}) GROUP BY post",
                ids,
            )
        )


def helped_answers(store: Store, post_ids: Iterable[str]) -> set[str]:
    """D240: the questions among `post_ids` whose asker marked an answer that helped."""
    ids = list(post_ids)
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        rows = db.execute(
            f"SELECT DISTINCT post FROM comments WHERE hidden = 0 AND accepted = 1 AND post IN ({marks})", ids
        ).fetchall()
    return {r[0] for r in rows}


def delete_comment(store: Store, token: str, comment_id: str) -> bool:
    """A comment goes when its author deletes it, or the author of the post, with its hearts and who it
    named; what answered it stays, on its own: it is somebody else's words (D409)."""
    with store.connection() as db:
        row = db.execute(
            "SELECT c.token, p.token FROM comments c JOIN posts p ON p.id = c.post WHERE c.id = ?",
            (comment_id,),
        ).fetchone()
        if row is None or token not in row:
            return False
        db.execute("DELETE FROM reports WHERE target = ?", (comment_id,))
        db.execute("DELETE FROM comment_likes WHERE comment = ?", (comment_id,))
        db.execute("DELETE FROM names WHERE comment = ?", (comment_id,))
        db.execute("UPDATE comments SET answers = '' WHERE answers = ?", (comment_id,))
        db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    return True


def toggle_check(store: Store, token: str, post: Post, now: datetime | None = None) -> bool:
    """Say an explanation or notes are right, or vouch for a session (D158), or take it
    back; True if said (D141). One per person per post; not one's own."""
    if post.kind not in CHECKED + VOUCHED:
        raise SocialError(_("explanations and notes are checked; a session is not"))
    if post.kind in VOUCHED and not says_what_was_done(post):
        raise SocialError(_("a session is vouched for when its post says or shows what was done"))
    if not may_see(store, token, post):
        raise SocialError(_("this post is not, or no longer, visible to you"))
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    if post.token == token:
        raise SocialError(_("others check your posts; you cannot check your own"))
    with store.connection() as db:
        gone = db.execute("DELETE FROM checks WHERE post = ? AND token = ?", (post.id, token)).rowcount
        if not gone:
            db.execute(
                "INSERT INTO checks (post, token, created) VALUES (?, ?, ?)", (post.id, token, _now(now))
            )
    return not gone


def checks_of(store: Store, post_ids: Iterable[str], viewer: str) -> dict[str, tuple[int, bool]]:
    """Per post: how many said it is right, and whether `viewer` did (D141). Someone
    blocked either way is not counted, as their comments are not shown."""
    ids = list(post_ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        counts = dict(
            db.execute(
                f"SELECT post, COUNT(*) FROM checks WHERE post IN ({marks}) "
                "AND token NOT IN (SELECT blocked FROM blocks WHERE blocker = ?) "
                "AND token NOT IN (SELECT blocker FROM blocks WHERE blocked = ?) GROUP BY post",
                [*ids, viewer, viewer],
            )
        )
        mine = {
            p
            for (p,) in db.execute(
                f"SELECT post FROM checks WHERE token = ? AND post IN ({marks})", [viewer, *ids]
            )
        }
    return {i: (counts.get(i, 0), i in mine) for i in ids}


def fixes_of(store: Store, post_ids: Iterable[str]) -> dict[str, tuple[int, int]]:
    """Per post: the fixes suggested and not hidden, and how many its author accepted (D141)."""
    ids = list(post_ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    with store.connection() as db:
        rows = db.execute(
            f"SELECT post, COUNT(*), SUM(accepted) FROM comments WHERE kind = 'fix' AND hidden = 0 "
            f"AND post IN ({marks}) GROUP BY post",
            ids,
        ).fetchall()
    return {post: (n, int(accepted or 0)) for post, n, accepted in rows}


def accept_fix(store: Store, token: str, comment_id: str) -> bool:
    """The post's author accepts a fix suggested to it, or takes the acceptance back;
    True if accepted (D141). Accepting changes nothing in the post: it shows readers
    the correction stands, above the other comments. D240: on a question, its asker
    marks an answer that helped the same way."""
    with store.connection() as db:
        row = db.execute(
            "SELECT c.kind, c.accepted, c.hidden, p.token, p.kind, c.token FROM comments c "
            "JOIN posts p ON p.id = c.post WHERE c.id = ?",
            (comment_id,),
        ).fetchone()
        if row is None or row[3] != token:
            raise SocialError(_("only the post's author accepts a fix to it"))
        kind, accepted, hidden, _author, post_kind, writer = row
        answer = post_kind == "question" and kind == "comment" and writer != token
        if (kind != "fix" and not answer) or hidden:
            raise SocialError(_("only a fix suggested to your post can be accepted"))
        db.execute("UPDATE comments SET accepted = ? WHERE id = ?", (0 if accepted else 1, comment_id))
    return not accepted


def leave(store: Store, token: str) -> None:
    """Leave the network and keep the diary: the profile, follows both ways,
    kudos, checks and comments given go; one's own posts stay, visible only to oneself,
    with what others left on them removed."""
    with store.connection() as db:
        for statement in (
            *LEAVE_TALK,  # hearts, names, sessions spent with others and challenges (D409)
            "DELETE FROM reports WHERE target IN (SELECT c.id FROM comments c JOIN posts p ON p.id = c.post "
            "WHERE p.token = :t)",
            "DELETE FROM comments WHERE post IN (SELECT id FROM posts WHERE token = :t)",
            "DELETE FROM kudos WHERE post IN (SELECT id FROM posts WHERE token = :t)",
            "DELETE FROM checks WHERE post IN (SELECT id FROM posts WHERE token = :t)",
            "UPDATE posts SET visibility = 'me' WHERE token = :t",
            "DELETE FROM comments WHERE token = :t",
            "DELETE FROM kudos WHERE token = :t",
            "DELETE FROM checks WHERE token = :t",
            "DELETE FROM presence WHERE token = :t",
            "DELETE FROM follows WHERE follower = :t OR followed = :t",
            "DELETE FROM profiles WHERE token = :t",
            *LEAVE_GROUPS,  # a group is for people with a handle (D28)
            "DELETE FROM buddies WHERE asker = :t OR asked = :t",  # and so is a pair (D127)
        ):
            db.execute(statement, {"t": token})


# --------------------------------------------------------------------------- #
# Moderation (D20): reports, hiding at three reporters, blocks, the owner's review
# --------------------------------------------------------------------------- #

REPORT_REASONS = {
    "spam": "Spam or advertising",
    "unkind": "Insulting or harassing",
    "copied": "Not their own work",
    "exam": "Exam papers or answers",
    "private": "Someone's private information",
    "other": "Something else against the guidelines",
}
HIDE_AFTER = 3  # different people reporting the same thing hide it until reviewed


def _target(store: Store, kind: str, target_id: str) -> tuple[Post, Comment | None] | None:
    """The post reported, or the comment and its post."""
    if kind == "post":
        post = get_post(store, target_id)
        return (post, None) if post else None
    if kind == "comment":
        with store.connection() as db:
            row = db.execute(
                "SELECT id, post, token, created, body, hidden FROM comments WHERE id = ?", (target_id,)
            ).fetchone()
        if row is None:
            return None
        comment = Comment(row[0], row[1], row[2], row[3], row[4], bool(row[5]))
        post = get_post(store, comment.post)
        return (post, comment) if post else None
    return None


def report(
    store: Store, reporter: str, kind: str, target_id: str, reason: str, now: datetime | None = None
) -> bool:
    """Report a post or a comment one can see and did not write. One report per
    person per item; the item is hidden once `HIDE_AFTER` people have reported it
    and nobody has reviewed it. Returns whether it is now hidden."""
    if reason not in REPORT_REASONS:
        raise SocialError(_("choose a reason"))
    found = _target(store, kind, target_id)
    if found is None or not may_see(store, reporter, found[0]):
        raise SocialError(_("this post is not, or no longer, visible to you"))
    post, comment = found
    author = comment.token if comment else post.token
    if author == reporter:
        raise SocialError(_("you cannot report what you wrote; delete it instead"))
    table = "comments" if comment else "posts"
    with store.connection() as db:
        db.execute(
            "INSERT OR IGNORE INTO reports (target, kind, reporter, reason, created) VALUES (?, ?, ?, ?, ?)",
            (target_id, kind, reporter, reason, _now(now)),
        )
        (count,) = db.execute(
            "SELECT COUNT(DISTINCT reporter) FROM reports WHERE target = ? AND resolved = 0", (target_id,)
        ).fetchone()
        if count >= HIDE_AFTER:
            db.execute(f"UPDATE {table} SET hidden = 1 WHERE id = ?", (target_id,))
    return count >= HIDE_AFTER


def block(store: Store, blocker: str, blocked: str, now: datetime | None = None) -> None:
    """Neither sees the other's posts or comments any more, and follows between
    them end. The blocked person is not told."""
    if blocker == blocked:
        raise SocialError(_("you cannot block yourself"))
    with store.connection() as db:
        db.execute(
            "INSERT OR IGNORE INTO blocks (blocker, blocked, created) VALUES (?, ?, ?)",
            (blocker, blocked, _now(now)),
        )
        db.execute(
            "DELETE FROM follows WHERE (follower = ? AND followed = ?) OR (follower = ? AND followed = ?)",
            (blocker, blocked, blocked, blocker),
        )
        # Invitations between them to a group go too (D28); shared groups stay, and
        # each is left out of the other's view of the group.
        db.execute(
            "DELETE FROM group_members WHERE joined IS NULL AND "
            "((token = ? AND invited_by = ?) OR (token = ? AND invited_by = ?))",
            (blocker, blocked, blocked, blocker),
        )
        # D409: who was on the other's session is not any more, and a challenge between them goes.
        db.execute(
            "DELETE FROM companions WHERE (token = ? AND post IN (SELECT id FROM posts WHERE token = ?)) "
            "OR (token = ? AND post IN (SELECT id FROM posts WHERE token = ?))",
            (blocker, blocked, blocked, blocker),
        )
        db.execute(
            "DELETE FROM focus_challenges WHERE (asker = ? AND asked = ?) OR (asker = ? AND asked = ?)",
            (blocker, blocked, blocked, blocker),
        )
        # Studying together ends, and an ask between them goes (D127).
        db.execute(
            "DELETE FROM buddies WHERE (asker = ? AND asked = ?) OR (asker = ? AND asked = ?)",
            (blocker, blocked, blocked, blocker),
        )


def unblock(store: Store, blocker: str, blocked: str) -> None:
    with store.connection() as db:
        db.execute("DELETE FROM blocks WHERE blocker = ? AND blocked = ?", (blocker, blocked))


def blocked_by(store: Store, token: str) -> list[Profile]:
    with store.connection() as db:
        rows = db.execute(
            f"SELECT {_PROFILE} FROM profiles WHERE token IN (SELECT blocked FROM blocks WHERE blocker = ?) "
            "ORDER BY handle",
            (token,),
        ).fetchall()
    return [Profile(*r) for r in rows]


@dataclass(frozen=True)
class Reported:
    """An item waiting for the owner's review: what it is, who wrote it, why it was
    reported and by how many people."""

    kind: str
    target: str
    post: Post
    comment: Comment | None
    author: str
    reasons: dict[str, int]
    reporters: int
    first: str


def pending_reports(store: Store) -> list[Reported]:
    """Every reported item not yet reviewed, the most reported first."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT target, kind, reason, reporter, created FROM reports WHERE resolved = 0 ORDER BY created"
        ).fetchall()
    grouped: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
    for target, kind, reason, reporter, created in rows:
        grouped.setdefault((target, kind), []).append((reason, reporter, created))
    out = []
    for (target, kind), reports in grouped.items():
        found = _target(store, kind, target)
        if found is None:
            continue
        post, comment = found
        reasons: dict[str, int] = {}
        for reason, _reporter, _created in reports:
            reasons[reason] = reasons.get(reason, 0) + 1
        out.append(
            Reported(
                kind=kind,
                target=target,
                post=post,
                comment=comment,
                author=comment.token if comment else post.token,
                reasons=reasons,
                reporters=len({r for _, r, _ in reports}),
                first=reports[0][2],
            )
        )
    return sorted(out, key=lambda r: (-r.reporters, r.first))


def review(store: Store, kind: str, target_id: str, keep: bool) -> str | None:
    """The owner's decision on a reported item: keep it (shown again, its reports
    closed) or remove it (deleted, with its photos, comments and kudos). Returns
    the author's token, or None if the item is gone."""
    found = _target(store, kind, target_id)
    if found is None:
        return None
    post, comment = found
    author = comment.token if comment else post.token
    with store.connection() as db:
        db.execute("UPDATE reports SET resolved = 1 WHERE target = ?", (target_id,))
        if keep:
            table = "comments" if comment else "posts"
            db.execute(f"UPDATE {table} SET hidden = 0 WHERE id = ?", (target_id,))
        elif comment:
            db.execute("DELETE FROM comments WHERE id = ?", (target_id,))
    if not keep and comment is None:
        delete_post(store, post.token, post.id)
    return author


# --------------------------------------------------------------------------- #
# The notes library (D26): own notes by course, "helpful" marks, the month's top
# --------------------------------------------------------------------------- #

TOP_NOTES = 3  # recognised per course and month
TOP_MIN_MARKS = 2  # and only with at least this many helpful marks that month


@dataclass(frozen=True)
class LibraryNote:
    post: Post
    marks: int  # helpful marks in all
    month: int  # helpful marks this month


def notes_library(
    store: Store,
    viewer: str,
    *,
    month_start: str,
    course: str = "",
    university: str = "",
    programme: str = "",
    sort: str = "helpful",
    limit: int = 60,
) -> list[LibraryNote]:
    """Notes the viewer may see (everyone's, followed people's, their own), found by
    course, university and programme, the most helpful this month first, or the
    newest."""
    order = "month DESC, marks DESC, p.created DESC" if sort == "helpful" else "p.created DESC"
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {", ".join("p." + c.strip() for c in _COLUMNS.split(","))},
                   (SELECT COUNT(*) FROM kudos k WHERE k.post = p.id) AS marks,
                   (SELECT COUNT(*) FROM kudos k WHERE k.post = p.id AND k.created >= :month) AS month
            FROM posts p LEFT JOIN profiles a ON a.token = p.token
            WHERE p.kind = 'notes'
              AND (p.token = :v OR (p.hidden = 0
                   AND p.token NOT IN (SELECT blocked FROM blocks WHERE blocker = :v)
                   AND p.token NOT IN (SELECT blocker FROM blocks WHERE blocked = :v)
                   AND (p.visibility = 'everyone' OR (p.visibility = 'followers' AND p.token IN
                        (SELECT followed FROM follows WHERE follower = :v AND status = 'accepted')))))
              AND (:course = '' OR LOWER(json_extract(p.data, '$.course')) LIKE :course)
              AND (:uni = '' OR LOWER(COALESCE(a.university, '')) LIKE :uni)
              AND (:prog = '' OR LOWER(COALESCE(a.programme, '')) LIKE :prog)
            ORDER BY {order} LIMIT :n
            """,
            {
                "v": viewer,
                "month": month_start,
                "course": f"%{course.strip().lower()}%" if course.strip() else "",
                "uni": f"%{university.strip().lower()}%" if university.strip() else "",
                "prog": f"%{programme.strip().lower()}%" if programme.strip() else "",
                "n": limit,
            },
        ).fetchall()
    return [LibraryNote(_row(r[:8]), int(r[8]), int(r[9])) for r in rows]


def top_notes(store: Store, month_start: str) -> dict[str, int]:
    """The month's most helpful notes shared with everyone, per course (its name,
    ignoring case): post id -> rank, 1 to `TOP_NOTES`, for notes with at least
    `TOP_MIN_MARKS` helpful marks this month. Notes are ranked, never people."""
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT p.id, LOWER(TRIM(json_extract(p.data, '$.course'))) AS course, COUNT(k.post) AS month
            FROM posts p JOIN kudos k ON k.post = p.id AND k.created >= ?
            WHERE p.kind = 'notes' AND p.visibility = 'everyone' AND p.hidden = 0
            GROUP BY p.id HAVING month >= ?
            ORDER BY course, month DESC, MIN(k.created)
            """,
            (month_start, TOP_MIN_MARKS),
        ).fetchall()
    ranks: dict[str, int] = {}
    seen: dict[str, int] = {}
    for post_id, course, _month in rows:
        seen[course] = seen.get(course, 0) + 1
        if seen[course] <= TOP_NOTES:
            ranks[post_id] = seen[course]
    return ranks


def notes_recognition(store: Store, token: str) -> tuple[int, int]:
    """(notes shared with others, helpful marks they received): the one line of
    recognition a profile shows (D26)."""
    with store.connection() as db:
        shared, marks = db.execute(
            """
            SELECT COUNT(DISTINCT p.id), (SELECT COUNT(*) FROM kudos k JOIN posts q ON q.id = k.post
                                          WHERE q.token = :t AND q.kind = 'notes' AND q.visibility != 'me')
            FROM posts p WHERE p.token = :t AND p.kind = 'notes' AND p.visibility != 'me' AND p.hidden = 0
            """,
            {"t": token},
        ).fetchone()
    return int(shared), int(marks or 0)


# --------------------------------------------------------------------------- #
# Study groups (D28): a few students, a shared weekly goal, nobody ranked
# --------------------------------------------------------------------------- #

GROUP_SIZE = 8  # members and invitations together
GROUPS_EACH = 3  # groups a student belongs to at most
GOAL_HOURS = (1, 200)  # a group's weekly goal, all members together
GROUP_NAME = 40


@dataclass(frozen=True)
class Group:
    id: str
    name: str
    goal: int  # minutes a week, all members together
    owner: str | None
    created: str

    @property
    def goal_hours(self) -> float:
        return self.goal / 60


@dataclass(frozen=True)
class Member:
    token: str
    invited_by: str
    invited: str
    joined: str | None  # None while the invitation waits


def _goal(hours: object) -> int:
    low, high = GOAL_HOURS
    try:
        value = float(str(hours).replace(",", "."))
    except ValueError:
        value = -1.0
    if not low <= value <= high:
        raise SocialError(_("a weekly goal is from {low} to {high} hours", low=low, high=high))
    return round(value * 60)


def _group_name(name: str) -> str:
    clean = " ".join(str(name or "").split())
    if not clean:
        raise SocialError(_("give the group a name"))
    if len(clean) > GROUP_NAME:
        raise SocialError(_("at most {n} characters here", n=GROUP_NAME))
    return clean


def get_group(store: Store, group_id: str) -> Group | None:
    with store.connection() as db:
        row = db.execute(
            "SELECT id, name, goal, owner, created FROM study_groups WHERE id = ?", (group_id,)
        ).fetchone()
    return Group(*row) if row else None


def members(store: Store, group_id: str) -> list[Member]:
    """Members first, in the order they joined, then the invitations waiting."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT token, invited_by, invited, joined FROM group_members WHERE grp = ? "
            "ORDER BY joined IS NULL, joined, rowid",
            (group_id,),
        ).fetchall()
    return [Member(*r) for r in rows]


def membership(store: Store, token: str, group_id: str) -> Member | None:
    found = [m for m in members(store, group_id) if m.token == token]
    return found[0] if found else None


def groups_of(store: Store, token: str) -> list[Group]:
    """The groups a student belongs to, the oldest first."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT g.id, g.name, g.goal, g.owner, g.created FROM study_groups g "
            "JOIN group_members m ON m.grp = g.id WHERE m.token = ? AND m.joined IS NOT NULL "
            "ORDER BY m.joined",
            (token,),
        ).fetchall()
    return [Group(*r) for r in rows]


def invitations_of(store: Store, token: str) -> list[tuple[Group, Member]]:
    with store.connection() as db:
        rows = db.execute(
            "SELECT g.id, g.name, g.goal, g.owner, g.created, m.token, m.invited_by, m.invited, m.joined "
            "FROM study_groups g JOIN group_members m ON m.grp = g.id "
            "WHERE m.token = ? AND m.joined IS NULL ORDER BY m.invited",
            (token,),
        ).fetchall()
    return [(Group(*r[:5]), Member(*r[5:])) for r in rows]


def create_group(
    store: Store, token: str, name: str, goal_hours: object, now: datetime | None = None
) -> Group:
    """A group with its creator as its first member and owner. A group is for
    people with a handle: its members see each other's."""
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    if len(groups_of(store, token)) >= GROUPS_EACH:
        raise SocialError(_("you are in {n} groups already, the most there can be", n=GROUPS_EACH))
    group = Group(_new_id(), _group_name(name), _goal(goal_hours), token, _now(now))
    with store.connection() as db:
        db.execute(
            "INSERT INTO study_groups (id, name, goal, owner, created) VALUES (?, ?, ?, ?, ?)",
            (group.id, group.name, group.goal, token, group.created),
        )
        db.execute(
            "INSERT INTO group_members (grp, token, invited_by, invited, joined) VALUES (?, ?, ?, ?, ?)",
            (group.id, token, token, group.created, group.created),
        )
    return group


def _member_of(store: Store, token: str, group_id: str) -> Group:
    group = get_group(store, group_id)
    mine = membership(store, token, group_id) if group else None
    if group is None or mine is None or mine.joined is None:
        raise SocialError(_("this group is not, or no longer, yours"))
    return group


def invite(store: Store, token: str, group_id: str, handle: str, now: datetime | None = None) -> Profile:
    """Any member may invite someone with a handle; the invited person sees the
    invitation and chooses, as with a follow (D16)."""
    _member_of(store, token, group_id)
    person = profile_by_handle(store, handle.strip())
    if person is None or blocked_between(store, token, person.token):
        raise SocialError(_("there is nobody called @{handle}", handle=handle.strip().lstrip("@")[:40]))
    if membership(store, person.token, group_id) is not None:
        raise SocialError(_("@{handle} is already in this group, or invited", handle=person.handle))
    if len(members(store, group_id)) >= GROUP_SIZE:
        raise SocialError(_("a group has {n} people at most, invitations included", n=GROUP_SIZE))
    with store.connection() as db:
        db.execute(
            "INSERT INTO group_members (grp, token, invited_by, invited, joined) VALUES (?, ?, ?, ?, NULL)",
            (group_id, person.token, token, _now(now)),
        )
    return person


def answer_invitation(
    store: Store, token: str, group_id: str, accept: bool, now: datetime | None = None
) -> bool:
    """Join the group, or decline (the invitation goes; nobody is told)."""
    mine = membership(store, token, group_id)
    if mine is None or mine.joined is not None:
        raise SocialError(_("this invitation is not, or no longer, there"))
    if not accept:
        with store.connection() as db:
            db.execute("DELETE FROM group_members WHERE grp = ? AND token = ?", (group_id, token))
        return False
    if len(groups_of(store, token)) >= GROUPS_EACH:
        raise SocialError(_("you are in {n} groups already, the most there can be", n=GROUPS_EACH))
    with store.connection() as db:
        db.execute(
            "UPDATE group_members SET joined = ? WHERE grp = ? AND token = ?", (_now(now), group_id, token)
        )
    return True


def leave_group(store: Store, token: str, group_id: str) -> None:
    """Leave one group (or take back one's invitation). The next member in line
    owns a group its owner left; a group with nobody left goes."""
    where = {"t": token, "g": group_id}
    with store.connection() as db:
        db.execute("DELETE FROM group_members WHERE grp = :g AND token = :t", where)
        db.execute(
            "UPDATE study_groups SET owner = (SELECT m.token FROM group_members m WHERE m.grp = :g "
            "AND m.joined IS NOT NULL ORDER BY m.joined, m.rowid LIMIT 1) WHERE id = :g AND owner = :t",
            where,
        )
        db.execute(
            "DELETE FROM group_members WHERE grp = :g "
            "AND :g IN (SELECT id FROM study_groups WHERE owner IS NULL)",
            where,
        )
        db.execute("DELETE FROM study_groups WHERE id = :g AND owner IS NULL", where)
        db.execute(
            "DELETE FROM group_lines WHERE grp = :g AND :g NOT IN (SELECT id FROM study_groups)", where
        )


def group_notes(store: Store, viewer: str, group_id: str, limit: int = 60) -> list[Post]:
    """The notes shared with a group by its members (D85), the newest first, for a
    member to read; nothing for anyone else. Never across a block."""
    if not _joined(store, viewer, group_id):
        return []
    with store.connection() as db:
        rows = db.execute(
            f"""
            SELECT {", ".join("p." + c.strip() for c in _COLUMNS.split(","))} FROM posts p
            WHERE p.kind = 'notes' AND p.visibility = :group AND json_extract(p.data, '$.group') = :g
              AND p.token IN (SELECT token FROM group_members WHERE grp = :g AND joined IS NOT NULL)
              AND (p.token = :v OR ({_VISIBLE_TO_FOLLOWERS}))
            ORDER BY p.created DESC LIMIT :n
            """,
            {"group": GROUP, "g": group_id, "v": viewer, "n": limit},
        ).fetchall()
    return [_row(r) for r in rows]


def remove_member(store: Store, owner: str, group_id: str, handle: str) -> None:
    """The owner removes a member or withdraws an invitation."""
    group = _member_of(store, owner, group_id)
    if group.owner != owner:
        raise SocialError(_("only the group's owner can do this"))
    person = profile_by_handle(store, handle)
    if person is None or person.token == owner or membership(store, person.token, group_id) is None:
        raise SocialError(_("there is nobody called @{handle} in this group", handle=handle.lstrip("@")[:40]))
    with store.connection() as db:
        db.execute("DELETE FROM group_members WHERE grp = ? AND token = ?", (group_id, person.token))


# -- the group's list (D204) -------------------------------------------------
# Lines the members write for all of them (bring the slides, book a room, ask about
# exercise 4) and tick off for all of them. Who wrote a line and who ticked it are
# shown to the members, as their handles are on the group's page.

GROUP_LINES = 100  # lines a group keeps, ticked ones included
GROUP_LINE = 200  # characters a line


@dataclass(frozen=True)
class GroupLine:
    id: str
    group: str
    token: str  # who wrote it
    text: str
    day: str  # "" or YYYY-MM-DD
    created: str
    done_by: str | None  # who ticked it off, None while open (or "" after their plan went)
    done: str | None


def _line_text(text: str) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        raise SocialError(_("write a line first"))
    if len(clean) > GROUP_LINE:
        raise SocialError(_("at most {n} characters here", n=GROUP_LINE))
    return clean


def _line_day(day: str) -> str:
    day = str(day or "").strip()
    if not day:
        return ""
    try:
        return datetime.strptime(day, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise SocialError(_("this is not a day")) from None


def group_lines(store: Store, viewer: str, group_id: str) -> list[GroupLine]:
    """The group's list for a member, open lines first (by day, then as written),
    then those ticked off, the latest first; nothing for anyone else."""
    if not _joined(store, viewer, group_id):
        return []
    with store.connection() as db:
        rows = db.execute(
            "SELECT id, grp, token, text, day, created, done_by, done FROM group_lines WHERE grp = ? "
            "ORDER BY done IS NOT NULL, CASE WHEN done IS NULL THEN day = '' END, "
            "CASE WHEN done IS NULL THEN day END, CASE WHEN done IS NULL THEN created END, done DESC, rowid",
            (group_id,),
        ).fetchall()
    return [GroupLine(*r) for r in rows]


def _group_line(store: Store, token: str, group_id: str, line_id: str) -> tuple[Group, GroupLine]:
    group = _member_of(store, token, group_id)
    with store.connection() as db:
        row = db.execute(
            "SELECT id, grp, token, text, day, created, done_by, done FROM group_lines "
            "WHERE id = ? AND grp = ?",
            (line_id, group_id),
        ).fetchone()
    if row is None:
        raise SocialError(_("this line is no longer on the list"))
    return group, GroupLine(*row)


def add_group_line(
    store: Store, token: str, group_id: str, text: str, day: str = "", now: datetime | None = None
) -> GroupLine:
    """A line on the group's list, written by one of its members."""
    _member_of(store, token, group_id)
    line = GroupLine(_new_id(), group_id, token, _line_text(text), _line_day(day), _now(now), None, None)
    with store.connection() as db:
        (count,) = db.execute("SELECT COUNT(*) FROM group_lines WHERE grp = ?", (group_id,)).fetchone()
        if count >= GROUP_LINES:
            raise SocialError(_("the list is full: clear the lines ticked off first"))
        db.execute(
            "INSERT INTO group_lines (id, grp, token, text, day, created) VALUES (?, ?, ?, ?, ?, ?)",
            (line.id, group_id, token, line.text, line.day, line.created),
        )
    return line


def tick_group_line(
    store: Store, token: str, group_id: str, line_id: str, now: datetime | None = None
) -> bool:
    """Tick a line off for the whole group, or open it again; whether it is now done."""
    _group, line = _group_line(store, token, group_id, line_id)
    done = line.done is None
    with store.connection() as db:
        db.execute(
            "UPDATE group_lines SET done_by = ?, done = ? WHERE id = ?",
            (token if done else None, _now(now) if done else None, line.id),
        )
    return done


def drop_group_line(store: Store, token: str, group_id: str, line_id: str) -> None:
    """Take a line off the list: its author, or the group's owner, may."""
    group, line = _group_line(store, token, group_id, line_id)
    if token not in (line.token, group.owner):
        raise SocialError(_("only whoever wrote it, or the group's owner, can take it off"))
    with store.connection() as db:
        db.execute("DELETE FROM group_lines WHERE id = ?", (line.id,))


def clear_group_lines(store: Store, token: str, group_id: str) -> int:
    """Take the lines ticked off off the list, for everyone; how many went."""
    _member_of(store, token, group_id)
    with store.connection() as db:
        cursor = db.execute("DELETE FROM group_lines WHERE grp = ? AND done IS NOT NULL", (group_id,))
    return cursor.rowcount


# -- invitation links (D40) ----------------------------------------------------

INVITE_CODE = re.compile(r"[A-Za-z0-9_-]{12}")


def invite_code(store: Store, token: str, group_id: str, *, renew: bool = False) -> str:
    """The group's invitation link's code: made when a member first asks for it;
    the owner may replace it, and the old link stops working."""
    group = _member_of(store, token, group_id)
    if renew and group.owner != token:
        raise SocialError(_("only the group's owner can do this"))
    with store.connection() as db:
        (current,) = db.execute("SELECT invite FROM study_groups WHERE id = ?", (group_id,)).fetchone()
        if current and not renew:
            return str(current)
        code = secrets.token_urlsafe(9)  # 12 characters, 72 bits
        db.execute("UPDATE study_groups SET invite = ? WHERE id = ?", (code, group_id))
    return code


def current_invite(store: Store, group_id: str) -> str | None:
    with store.connection() as db:
        row = db.execute("SELECT invite FROM study_groups WHERE id = ?", (group_id,)).fetchone()
    return str(row[0]) if row and row[0] else None


def group_by_code(store: Store, code: str) -> Group | None:
    if not INVITE_CODE.fullmatch(code):
        return None
    with store.connection() as db:
        row = db.execute(
            "SELECT id, name, goal, owner, created FROM study_groups WHERE invite = ?", (code,)
        ).fetchone()
    return Group(*row) if row else None


def join_by_code(store: Store, token: str, code: str, now: datetime | None = None) -> Group:
    """Join the group an invitation link names. Whoever has the link may join, as
    with a chat group's link, within the group's size; not someone blocked by a
    member, or who blocked one (the link then says it does not work)."""
    group = group_by_code(store, code)
    gone = SocialError(_("this invitation link does not work any more"))
    if group is None:
        raise gone
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    people = members(store, group.id)
    mine = next((m for m in people if m.token == token), None)
    if mine is not None and mine.joined is not None:
        return group
    if any(blocked_between(store, token, m.token) for m in people if m.token != token):
        raise gone
    if mine is None and len(people) >= GROUP_SIZE:
        raise SocialError(_("a group has {n} people at most, invitations included", n=GROUP_SIZE))
    if len(groups_of(store, token)) >= GROUPS_EACH:
        raise SocialError(_("you are in {n} groups already, the most there can be", n=GROUPS_EACH))
    stamp = _now(now)
    with store.connection() as db:
        if mine is not None:  # an invitation was waiting: the link accepts it
            db.execute(
                "UPDATE group_members SET joined = ? WHERE grp = ? AND token = ?", (stamp, group.id, token)
            )
        else:
            db.execute(
                "INSERT INTO group_members (grp, token, invited_by, invited, joined) VALUES (?, ?, ?, ?, ?)",
                (group.id, token, group.owner or token, stamp, stamp),
            )
    return group


# --------------------------------------------------------------------------- #
# Studying together (D127): two students who agree see the days in a row both
# studied. Asked by handle, accepted or declined as a follow is (D16); either ends it.
# --------------------------------------------------------------------------- #

BUDDIES_EACH = 3  # the pairs one student is in, asks waiting included


@dataclass(frozen=True)
class Buddy:
    asker: str
    asked: str
    created: str
    accepted: str | None  # None while the ask waits

    def other(self, token: str) -> str:
        return self.asked if self.asker == token else self.asker


def buddies_of(store: Store, token: str) -> list[Buddy]:
    """Every pair a student is in, asks waiting included, the oldest first."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT asker, asked, created, accepted FROM buddies WHERE asker = ? OR asked = ? "
            "ORDER BY created, rowid",
            (token, token),
        ).fetchall()
    return [Buddy(*r) for r in rows]


def buddy_between(store: Store, a: str, b: str) -> Buddy | None:
    with store.connection() as db:
        row = db.execute(
            "SELECT asker, asked, created, accepted FROM buddies "
            "WHERE (asker = ? AND asked = ?) OR (asker = ? AND asked = ?)",
            (a, b, b, a),
        ).fetchone()
    return Buddy(*row) if row else None


def ask_buddy(store: Store, token: str, handle: str, now: datetime | None = None) -> Profile:
    """Ask someone with a handle to study together; they see the ask and choose."""
    if get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    person = profile_by_handle(store, handle.strip())
    if person is None or person.token == token or blocked_between(store, token, person.token):
        raise SocialError(_("there is nobody called @{handle}", handle=handle.strip().lstrip("@")[:40]))
    if buddy_between(store, token, person.token) is not None:
        raise SocialError(_("you already study with @{handle}, or one of you asked", handle=person.handle))
    for who in (token, person.token):
        if len(buddies_of(store, who)) >= BUDDIES_EACH:
            raise SocialError(_("one studies together with {n} people at most", n=BUDDIES_EACH))
    with store.connection() as db:
        db.execute(
            "INSERT INTO buddies (asker, asked, created, accepted) VALUES (?, ?, ?, NULL)",
            (token, person.token, _now(now)),
        )
    return person


def answer_buddy(store: Store, token: str, asker: str, accept: bool, now: datetime | None = None) -> bool:
    """Accept an ask to study together, or decline it (it goes; nobody is told)."""
    pair = buddy_between(store, token, asker)
    if pair is None or pair.asked != token or pair.accepted is not None:
        raise SocialError(_("this request is not, or no longer, there"))
    with store.connection() as db:
        if not accept:
            db.execute("DELETE FROM buddies WHERE asker = ? AND asked = ?", (asker, token))
            return False
        db.execute("UPDATE buddies SET accepted = ? WHERE asker = ? AND asked = ?", (_now(now), asker, token))
    return True


def end_buddy(store: Store, token: str, other: str) -> None:
    """Stop studying together, or take back an ask: either of the two may."""
    with store.connection() as db:
        db.execute(
            "DELETE FROM buddies WHERE (asker = ? AND asked = ?) OR (asker = ? AND asked = ?)",
            (token, other, other, token),
        )


def set_group(store: Store, owner: str, group_id: str, name: str, goal_hours: object) -> Group:
    """The owner renames the group or changes its weekly goal."""
    group = _member_of(store, owner, group_id)
    if group.owner != owner:
        raise SocialError(_("only the group's owner can do this"))
    changed = Group(group.id, _group_name(name), _goal(goal_hours), group.owner, group.created)
    with store.connection() as db:
        db.execute(
            "UPDATE study_groups SET name = ?, goal = ? WHERE id = ?", (changed.name, changed.goal, group.id)
        )
    return changed


# --------------------------------------------------------------------------- #
# A course's topics shared with classmates (D81)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SharedTopics:
    """A course's topics as a classmate shared them: no name, only the list."""

    id: str
    name: str  # the course as their timetable writes it
    topics: list[dict]  # `syllabus.Topic.to_dict()`s
    updated: str
    uses: int  # plans that took the list


def share_topics(
    store: Store,
    token: str,
    university: str,
    course: str,
    name: str,
    topics: list[dict],
    now: datetime | None = None,
) -> str:
    """Offer a plan's topics for a course to the others of its university who take
    it (one list per plan and course, replaced when shared again); its id."""
    stamp = _now(now)
    with store.connection() as db:
        row = db.execute(
            "SELECT id FROM course_topics WHERE token = ? AND university = ? AND course = ?",
            (token, university, course),
        ).fetchone()
        if row is not None:
            db.execute(
                "UPDATE course_topics SET name = ?, topics = ?, updated = ? WHERE id = ?",
                (name, json.dumps(topics), stamp, row[0]),
            )
            return str(row[0])
        new = _new_id()
        db.execute(
            "INSERT INTO course_topics (id, token, university, course, name, topics, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (new, token, university, course, name, json.dumps(topics), stamp, stamp),
        )
    return new


def unshare_topics(store: Store, token: str, course: str) -> None:
    """Stop offering a plan's topics for a course, at any university."""
    with store.connection() as db:
        db.execute("DELETE FROM course_topics WHERE token = ? AND course = ?", (token, course))


def shared_by(store: Store, token: str) -> set[str]:
    """The courses (`course` keys) a plan offers topics for."""
    with store.connection() as db:
        return {c for (c,) in db.execute("SELECT course FROM course_topics WHERE token = ?", (token,))}


def classmates_topics(
    store: Store, token: str, university: str, course: str, limit: int = 3
) -> list[SharedTopics]:
    """Lists other plans shared for a course at a university, the most taken
    first, then the latest. Universities are compared as written, ignoring case,
    as classmates are (D39)."""
    if not university:
        return []
    with store.connection() as db:
        rows = db.execute(
            "SELECT id, name, topics, updated, uses FROM course_topics "
            "WHERE LOWER(university) = LOWER(?) AND course = ? AND token != ? "
            "ORDER BY uses DESC, updated DESC LIMIT ?",
            (university, course, token, limit),
        ).fetchall()
    return [SharedTopics(i, n, json.loads(t), u, uses) for i, n, t, u, uses in rows]


def take_topics(store: Store, token: str, list_id: str, counted: bool) -> SharedTopics:
    """A classmate's list, taken by a plan: counted as one more use unless
    `counted` (the plan took it before)."""
    with store.connection() as db:
        row = db.execute(
            "SELECT id, name, topics, updated, uses, token FROM course_topics WHERE id = ?", (list_id,)
        ).fetchone()
        if row is None or row[5] == token:
            raise SocialError(_("This list of topics is no longer shared."))
        if not counted:
            db.execute("UPDATE course_topics SET uses = uses + 1 WHERE id = ?", (list_id,))
    return SharedTopics(row[0], row[1], json.loads(row[2]), row[3], row[4] + (0 if counted else 1))


# --------------------------------------------------------------------------- #
# A class's link (D104): one plan's courses, offered to whoever has the link
# --------------------------------------------------------------------------- #


def class_link(store: Store, token: str, *, renew: bool = False, now: datetime | None = None) -> str:
    """The code of a plan's class link: made when first asked for; a new one replaces
    it, and the old link stops working."""
    with store.connection() as db:
        row = db.execute("SELECT code FROM class_links WHERE token = ?", (token,)).fetchone()
        if row is not None and not renew:
            return str(row[0])
        code = secrets.token_urlsafe(9)  # 12 characters, 72 bits, as a group's link
        db.execute("DELETE FROM class_links WHERE token = ?", (token,))
        db.execute(
            "INSERT INTO class_links (code, token, created) VALUES (?, ?, ?)", (code, token, _now(now))
        )
    return code


def current_class_link(store: Store, token: str) -> tuple[str, int] | None:
    """A plan's class link, if it has one: its code and how many plans took it."""
    with store.connection() as db:
        row = db.execute("SELECT code, uses FROM class_links WHERE token = ?", (token,)).fetchone()
    return (str(row[0]), int(row[1])) if row else None


def stop_class_link(store: Store, token: str) -> None:
    with store.connection() as db:
        db.execute("DELETE FROM class_links WHERE token = ?", (token,))


def class_link_owner(store: Store, code: str) -> str | None:
    """The plan whose courses a class link offers; None for a link that does not
    work (any more)."""
    if not INVITE_CODE.fullmatch(code):
        return None
    with store.connection() as db:
        row = db.execute("SELECT token FROM class_links WHERE code = ?", (code,)).fetchone()
    return str(row[0]) if row else None


def count_class_use(store: Store, code: str) -> None:
    with store.connection() as db:
        db.execute("UPDATE class_links SET uses = uses + 1 WHERE code = ?", (code,))


# --------------------------------------------------------------------------- #
# D233: a session shared as a link, so that WhatsApp shows a preview
# --------------------------------------------------------------------------- #

# How long a shared session's link works: long enough for a chat to come back to it, short
# enough that a page about a student does not stay up for good. A choice.
SHARED_CARD_DAYS = 30


def share_card(store: Store, token: str, post: str, data: dict, now: datetime | None = None) -> str:
    """The code of the link that shows a session post's card: made the first time, kept when
    the same session is shared again (its words and its month brought up to date)."""
    moment = now or datetime.now(UTC)
    expires = _now(moment + timedelta(days=SHARED_CARD_DAYS))
    words = json.dumps(data, ensure_ascii=False, sort_keys=True)
    with store.connection() as db:
        row = db.execute(
            "SELECT code FROM shared_cards WHERE token = ? AND post = ?", (token, post)
        ).fetchone()
        if row is not None:
            db.execute(
                "UPDATE shared_cards SET data = ?, created = ?, expires = ? WHERE code = ?",
                (words, _now(moment), expires, row[0]),
            )
            return str(row[0])
        code = secrets.token_urlsafe(9)  # 12 characters, 72 bits, as a class's link
        db.execute(
            "INSERT INTO shared_cards (code, token, post, data, created, expires) VALUES (?, ?, ?, ?, ?, ?)",
            (code, token, post, words, _now(moment), expires),
        )
    return code


def shared_card(store: Store, code: str, now: datetime | None = None) -> tuple[str, dict, str] | None:
    """The plan, the words and the expiry of a shared session's link; None for a link that does
    not work (any more)."""
    if not INVITE_CODE.fullmatch(code):
        return None
    with store.connection() as db:
        row = db.execute(
            "SELECT token, data, expires FROM shared_cards WHERE code = ? AND expires >= ?", (code, _now(now))
        ).fetchone()
    return (str(row[0]), json.loads(row[1]), str(row[2])) if row else None


def shared_cards_of(store: Store, token: str, now: datetime | None = None) -> list[dict]:
    """A plan's links that still work, newest first: each one's code, session post and expiry."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT code, post, expires FROM shared_cards WHERE token = ? AND expires >= ? "
            "ORDER BY created DESC",
            (token, _now(now)),
        ).fetchall()
    return [{"code": str(code), "post": str(post), "expires": str(expires)} for code, post, expires in rows]


def stop_shared_cards(store: Store, token: str, code: str | None = None) -> int:
    """Take down one of a plan's links, or all of them: they stop working at once."""
    with store.connection() as db:
        if code is None:
            return db.execute("DELETE FROM shared_cards WHERE token = ?", (token,)).rowcount
        return db.execute("DELETE FROM shared_cards WHERE token = ? AND code = ?", (token, code)).rowcount


# --------------------------------------------------------------------------- #
# Study rooms (D241): a focus session studied together from its link
# --------------------------------------------------------------------------- #

ROOM_MOST = timedelta(hours=3)  # a room without a length chosen lasts this long at most
ROOM_PEOPLE = 12  # who may be in a room at once, its host among them
ROOM_ASKS_KEPT = timedelta(hours=1)  # after a room's end, what those in it asked each other (D428)
ROOM_CODE = re.compile(r"[A-Za-z0-9_-]{12}")


@dataclass(frozen=True)
class Room:
    code: str
    host: str
    course: str
    started: str
    until: str

    def open_at(self, now: datetime) -> bool:
        return datetime.fromisoformat(self.until) > now

    @property
    def timed(self) -> bool:
        """Whether its end is that of a session with a length, and not the most a room lasts."""
        return datetime.fromisoformat(self.until) - datetime.fromisoformat(self.started) < ROOM_MOST


def open_room(store: Store, token: str, course: str, started: datetime, until: datetime) -> Room:
    """A room for the session `token` is running, until it ends: its host is its first member."""
    room = Room(
        _new_id(), token, course[: LIMITS["course"]], _now(started), _now(min(until, started + ROOM_MOST))
    )
    with store.connection() as db:
        db.execute(
            "INSERT INTO study_rooms (code, host, course, started, until) VALUES (?, ?, ?, ?, ?)",
            (room.code, token, room.course, room.started, room.until),
        )
        db.execute(
            "INSERT INTO room_members (code, token, joined) VALUES (?, ?, ?)",
            (room.code, token, room.started),
        )
    return room


def get_room(store: Store, code: str) -> Room | None:
    if not ROOM_CODE.fullmatch(code or ""):
        return None
    with store.connection() as db:
        row = db.execute(
            "SELECT code, host, course, started, until FROM study_rooms WHERE code = ?", (code,)
        ).fetchone()
    return Room(*row) if row else None


def room_people(store: Store, code: str) -> list[str]:
    """Who is in a room now, by when they came: the members who have not left."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT token FROM room_members WHERE code = ? AND left IS NULL ORDER BY joined, rowid", (code,)
        ).fetchall()
    return [r[0] for r in rows]


def join_room(store: Store, token: str, code: str, now: datetime | None = None) -> Room:
    """`token` in the room, again if they had left; refused once it ended or is full."""
    room = get_room(store, code)
    moment = datetime.fromisoformat(_now(now))
    if room is None or not room.open_at(moment):
        raise SocialError(_("this study room has ended"))
    people = room_people(store, code)
    if token not in people and len(people) >= ROOM_PEOPLE:
        raise SocialError(_("this study room is full: {n} people", n=ROOM_PEOPLE))
    if blocked_between_any(store, token, people):
        raise SocialError(_("this study room is not open to you"))
    with store.connection() as db:
        db.execute(
            "INSERT INTO room_members (code, token, joined) VALUES (?, ?, ?) "
            "ON CONFLICT (code, token) DO UPDATE SET left = NULL",
            (code, token, _now(now)),
        )
    return room


def leave_room(store: Store, token: str, code: str, now: datetime | None = None) -> None:
    with store.connection() as db:
        db.execute(
            "UPDATE room_members SET left = ? WHERE code = ? AND token = ? AND left IS NULL",
            (_now(now), code, token),
        )


def ask_room(
    store: Store,
    code: str,
    n: int,
    token: str,
    lecture: str,
    label: str,
    asked: Sequence[Mapping],
    now: datetime,
) -> bool:
    """D428: the `n`-th questions of a room, as they are asked. Of two who ask at once, one is kept."""
    row = (code, n, token, lecture, label, json.dumps(asked, ensure_ascii=False), _now(now))
    with store.connection() as db:
        return db.execute("INSERT OR IGNORE INTO room_asks VALUES (?, ?, ?, ?, ?, ?, ?)", row).rowcount == 1


def room_asked(store: Store, code: str) -> list[dict]:
    """What those in a room have been asked there, first to last: by whom, on which lecture, the questions."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT token, lecture, label, asked FROM room_asks WHERE code = ? ORDER BY n", (code,)
        ).fetchall()
    return [{"by": t, "lecture": key, "label": label, "asked": json.loads(q)} for t, key, label, q in rows]


def pick_in_room(store: Store, code: str, n: int, token: str, picks: Sequence[int], now: datetime) -> bool:
    """What one chose, once: seen by the others, it is not changed."""
    row = (code, n, token, json.dumps(list(picks)), _now(now))
    with store.connection() as db:
        return db.execute("INSERT OR IGNORE INTO room_picks VALUES (?, ?, ?, ?, ?)", row).rowcount == 1


def room_picks(store: Store, code: str, n: int) -> dict[str, list[int]]:
    """What each chose of a room's `n`-th questions, by when they had answered them all."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT token, picks FROM room_picks WHERE code = ? AND n = ? ORDER BY at, rowid", (code, n)
        ).fetchall()
    return {token: json.loads(picks) for token, picks in rows}


def room_asks_mark(store: Store, code: str) -> str:
    """How far the questions of a room are, for a page to tell that something has changed: which ones, and how
    many have answered them."""
    with store.connection() as db:
        (n,) = db.execute("SELECT COALESCE(MAX(n), 0) FROM room_asks WHERE code = ?", (code,)).fetchone()
        (said,) = db.execute("SELECT COUNT(*) FROM room_picks WHERE code = ? AND n = ?", (code, n)).fetchone()
    return f"{n}.{said}"


def tidy_rooms(store: Store, now: datetime | None = None) -> None:
    """What those in a room asked each other goes once the room is over."""
    until = _now((now or datetime.now(UTC)) - ROOM_ASKS_KEPT)
    with store.connection() as db:
        for table in ("room_asks", "room_picks"):
            db.execute(
                f"DELETE FROM {table} WHERE code NOT IN (SELECT code FROM study_rooms WHERE until > ?)",
                (until,),
            )


def blocked_between_any(store: Store, token: str, others: Iterable[str]) -> bool:
    """Whether `token` blocked, or was blocked by, any of `others`."""
    return any(blocked_between(store, token, other) for other in others if other != token)
