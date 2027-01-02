"""
Where the hosted product keeps its students: one SQLite file (docs/ROADMAP.md, D2).

A student is a subscription (`service.Subscription`), stored as one JSON document
under its secret token, plus a log of what happened to it (a feedback tap, a
refresh), which is what a pilot measures. This module knows nothing about plans: it
stores documents, so that `service` can use it without an import cycle.

Three properties matter more than speed:

* **No lost update.** A feedback tap and a background refresh can touch the same
  student at once. Every document carries a version; `update` reads, computes
  outside any lock (a refresh may read a timetable from the network), and writes
  only if the version is unchanged, retrying otherwise.
* **Deletion is deletion.** `delete` removes the document and its log; `sweep`
  removes what has expired (12 months after the student last opened it, D36).
* **Safe to copy while running.** `backup` uses SQLite's online backup, so a copy
  taken while students are being served is consistent.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

TOKEN = re.compile(r"[A-Za-z0-9_-]{22,64}")
FILENAME = "cps.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    token   TEXT PRIMARY KEY,
    data    TEXT NOT NULL,
    version INTEGER NOT NULL,
    updated TEXT NOT NULL,
    expires TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    token  TEXT NOT NULL,
    at     TEXT NOT NULL,
    kind   TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_by_token ON events (token);

-- The study network (DECISIONS.md D16 to D20). Rows belong to a plan's token and
-- go with it (`delete`, `sweep`). Post and comment ids are random.
CREATE TABLE IF NOT EXISTS profiles (
    token      TEXT PRIMARY KEY,
    handle     TEXT NOT NULL UNIQUE COLLATE NOCASE,
    university TEXT NOT NULL DEFAULT '',
    programme  TEXT NOT NULL DEFAULT '',
    bio        TEXT NOT NULL DEFAULT '',
    created    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posts (
    id         TEXT PRIMARY KEY,
    token      TEXT NOT NULL,
    kind       TEXT NOT NULL,
    created    TEXT NOT NULL,
    day        TEXT NOT NULL,
    visibility TEXT NOT NULL,
    data       TEXT NOT NULL,
    hidden     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS posts_by_token ON posts (token, created);
CREATE INDEX IF NOT EXISTS posts_by_visibility ON posts (visibility, created);
CREATE TABLE IF NOT EXISTS photos (
    name TEXT PRIMARY KEY,
    post TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS follows (
    follower TEXT NOT NULL,
    followed TEXT NOT NULL,
    status   TEXT NOT NULL,
    created  TEXT NOT NULL,
    PRIMARY KEY (follower, followed)
);
CREATE TABLE IF NOT EXISTS kudos (
    post    TEXT NOT NULL,
    token   TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (post, token)
);
CREATE TABLE IF NOT EXISTS comments (
    id      TEXT PRIMARY KEY,
    post    TEXT NOT NULL,
    token   TEXT NOT NULL,
    created TEXT NOT NULL,
    body    TEXT NOT NULL,
    hidden  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS comments_by_post ON comments (post, created);
-- D409: what people say to each other. A heart on a comment, one a person; who a comment or a session's
-- words name (`comment` is '' for the session's own), so that they are told once; who a session was spent
-- with, on its post only by their own yes ('asked', 'yes', or 'no', kept so that they are not asked again
-- and that nobody is told);
-- and a challenge between two, minutes of Focus each in the week from the yes (`starts` NULL until then).
CREATE TABLE IF NOT EXISTS comment_likes (
    comment TEXT NOT NULL,
    token   TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (comment, token)
);
CREATE TABLE IF NOT EXISTS names (
    post    TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    token   TEXT NOT NULL,
    by      TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (post, comment, token)
);
CREATE INDEX IF NOT EXISTS names_by_token ON names (token, created);
CREATE TABLE IF NOT EXISTS companions (
    post     TEXT NOT NULL,
    token    TEXT NOT NULL,
    state    TEXT NOT NULL,
    created  TEXT NOT NULL,
    answered TEXT,
    PRIMARY KEY (post, token)
);
CREATE INDEX IF NOT EXISTS companions_by_token ON companions (token, state);
CREATE TABLE IF NOT EXISTS focus_challenges (
    id      TEXT PRIMARY KEY,
    asker   TEXT NOT NULL,
    asked   TEXT NOT NULL,
    minutes INTEGER NOT NULL,
    created TEXT NOT NULL,
    starts  TEXT,
    ends    TEXT,
    refused INTEGER NOT NULL DEFAULT 0 -- its asker sees it wait as before: a no is told to nobody
);
-- D141: a reader's "It's right" on an explanation or notes, one per person per post.
CREATE TABLE IF NOT EXISTS checks (
    post    TEXT NOT NULL,
    token   TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (post, token)
);
CREATE TABLE IF NOT EXISTS reports (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    target   TEXT NOT NULL,
    kind     TEXT NOT NULL,
    reporter TEXT NOT NULL,
    reason   TEXT NOT NULL,
    created  TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    UNIQUE (target, reporter)
);
CREATE TABLE IF NOT EXISTS ai_usage (
    created       TEXT NOT NULL,
    token         TEXT NOT NULL,
    feature       TEXT NOT NULL,
    model         TEXT NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost          REAL NOT NULL,
    ok            INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_usage_by_time ON ai_usage (created);
-- D312: what was asked of a model and not answered, since a limit was reached: the month's cap for
-- everyone ("month"), the share of it kept for what is made on its own ("share"), or a student's own
-- day ("day"). One row per plan, day, part and reason, with how many times it was asked. `what` is a
-- digest of the class's files for what a class is given once, so classmates asking for the same thing
-- count as one call; "" for anything a student wrote. It goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS ai_refused (
    day     TEXT NOT NULL,
    token   TEXT NOT NULL,
    feature TEXT NOT NULL,
    model   TEXT NOT NULL,
    reason  TEXT NOT NULL,
    what    TEXT NOT NULL,
    times   INTEGER NOT NULL,
    first   TEXT NOT NULL,
    last    TEXT NOT NULL,
    PRIMARY KEY (day, token, feature, reason, what)
);
CREATE TABLE IF NOT EXISTS blocks (
    blocker TEXT NOT NULL,
    blocked TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (blocker, blocked)
);
-- Study groups (D28): a few students and a shared weekly goal, in minutes. The
-- owner is the member who set it up, then the longest-standing member.
CREATE TABLE IF NOT EXISTS study_groups (
    id      TEXT PRIMARY KEY,
    name    TEXT NOT NULL,
    goal    INTEGER NOT NULL,
    owner   TEXT,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_members (
    grp        TEXT NOT NULL,
    token      TEXT NOT NULL,
    invited_by TEXT NOT NULL,
    invited    TEXT NOT NULL,
    joined     TEXT,
    PRIMARY KEY (grp, token)
);
CREATE INDEX IF NOT EXISTS group_members_by_token ON group_members (token);
-- A study group's list (D204): lines its members write and tick off for all of them.
-- done_by is who ticked a line off: NULL while open, '' once their plan is deleted.
CREATE TABLE IF NOT EXISTS group_lines (
    id      TEXT PRIMARY KEY,
    grp     TEXT NOT NULL,
    token   TEXT NOT NULL,
    text    TEXT NOT NULL,
    day     TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL,
    done_by TEXT,
    done    TEXT
);
CREATE INDEX IF NOT EXISTS group_lines_by_group ON group_lines (grp);
-- Flashcards (D29): a student's own, private; FSRS-4.5 state per card, NULL until
-- its first review, and every review kept.
CREATE TABLE IF NOT EXISTS cards (
    id         TEXT PRIMARY KEY,
    token      TEXT NOT NULL,
    course     TEXT NOT NULL,
    front      TEXT NOT NULL,
    back       TEXT NOT NULL,
    created    TEXT NOT NULL,
    stability  REAL,
    difficulty REAL,
    last       TEXT,
    due        TEXT,
    reps       INTEGER NOT NULL DEFAULT 0,
    lapses     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS cards_by_token ON cards (token, due);
CREATE TABLE IF NOT EXISTS card_reviews (
    card    TEXT NOT NULL,
    token   TEXT NOT NULL,
    at      TEXT NOT NULL,
    grade   INTEGER NOT NULL,
    elapsed REAL
);
CREATE INDEX IF NOT EXISTS card_reviews_by_token ON card_reviews (token, at);
-- A student's own FSRS-6 parameters for their cards (D53), once their answers are
-- enough: 21 numbers as JSON, the scored answers they were fitted to, when, and the
-- mean log loss there of theirs and of the population's.
CREATE TABLE IF NOT EXISTS card_fits (
    token        TEXT PRIMARY KEY,
    weights      TEXT NOT NULL,
    reviews      INTEGER NOT NULL,
    at           TEXT NOT NULL,
    loss         REAL NOT NULL,
    default_loss REAL NOT NULL
);
-- Accounts that last (D35): a plan's passkeys, of which only the public half is
-- kept, and the digest of its recovery code. A passkey ceremony's challenge waits
-- here a few minutes and is used once.
CREATE TABLE IF NOT EXISTS passkeys (
    id         TEXT PRIMARY KEY,
    token      TEXT NOT NULL,
    public_key BLOB NOT NULL,
    alg        INTEGER NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    device     TEXT NOT NULL DEFAULT '',
    created    TEXT NOT NULL,
    used       TEXT
);
CREATE INDEX IF NOT EXISTS passkeys_by_token ON passkeys (token);
CREATE TABLE IF NOT EXISTS recovery_codes (
    token   TEXT PRIMARY KEY,
    digest  TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS challenges (
    value   TEXT PRIMARY KEY,
    purpose TEXT NOT NULL,
    token   TEXT NOT NULL DEFAULT '',
    expires TEXT NOT NULL
);
-- Reminders (D38): the devices where a plan's reminders are on (the address the
-- browser's push service gave each, and the keys to encrypt for it), which sessions
-- were reminded (kept three days, so none is reminded twice), and the server's own
-- key pair that signs every push.
CREATE TABLE IF NOT EXISTS push_devices (
    endpoint TEXT PRIMARY KEY,
    token    TEXT NOT NULL,
    p256dh   TEXT NOT NULL,
    auth     TEXT NOT NULL,
    device   TEXT NOT NULL DEFAULT '',
    created  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS push_devices_by_token ON push_devices (token);
CREATE TABLE IF NOT EXISTS push_sent (
    token TEXT NOT NULL,
    sid   TEXT NOT NULL,
    at    TEXT NOT NULL,
    PRIMARY KEY (token, sid)
);
CREATE TABLE IF NOT EXISTS server_keys (
    name    TEXT PRIMARY KEY,
    value   TEXT NOT NULL,
    created TEXT NOT NULL
);
-- Premium codes (D176): made by the owner, kept as the code's digest, with how many
-- plans may use it and how many have. Which plan used one is kept with the plan.
CREATE TABLE IF NOT EXISTS premium_codes (
    digest  TEXT PRIMARY KEY,
    label   TEXT NOT NULL,
    uses    INTEGER NOT NULL DEFAULT 0,
    most    INTEGER NOT NULL,
    created TEXT NOT NULL
);
-- What reaches the owner (D43): students' messages from the feedback form, which
-- belong to the plan that sent them and go with it; and the error log, one row per
-- kind of error with how often and when it last happened, which names no plan.
CREATE TABLE IF NOT EXISTS feedback (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    token   TEXT NOT NULL,
    created TEXT NOT NULL,
    kind    TEXT NOT NULL,
    page    TEXT NOT NULL DEFAULT '',
    lang    TEXT NOT NULL DEFAULT '',
    body    TEXT NOT NULL,
    seen    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS feedback_by_time ON feedback (created);
-- A course's topics a student shared with classmates (D81): one list per plan,
-- university and course, offered to the others of that course; it goes with the
-- plan (`_FORGET`). `course` is the name in lower case with single spaces.
CREATE TABLE IF NOT EXISTS course_topics (
    id         TEXT PRIMARY KEY,
    token      TEXT NOT NULL,
    university TEXT NOT NULL,
    course     TEXT NOT NULL,
    name       TEXT NOT NULL,
    topics     TEXT NOT NULL,
    created    TEXT NOT NULL,
    updated    TEXT NOT NULL,
    uses       INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS course_topics_by_plan ON course_topics (token, university, course);
CREATE INDEX IF NOT EXISTS course_topics_by_course ON course_topics (university, course);
-- D208: the text read from a course's files on Moodle, with the student's own key: each
-- file's text, cut at its first pages (`studyplan.TEXT_PER_FILE`); the file itself is not
-- kept. "item" is the file's address on Moodle, without the key; "week" its Monday, or
-- "course" or "exams". It goes with the plan (`_FORGET`) and comes in its copy (`_EXPORT`).
CREATE TABLE IF NOT EXISTS course_texts (
    token  TEXT NOT NULL,
    course TEXT NOT NULL,
    item   TEXT NOT NULL,
    title  TEXT NOT NULL,
    week   TEXT NOT NULL DEFAULT '',
    text   TEXT NOT NULL,
    read   TEXT NOT NULL,
    PRIMARY KEY (token, course, item)
);
-- D211: how far the reading of a course's files on Moodle is, while the server reads them
-- after the page has answered: the files read of all, or Moodle's refusal, and when. Kept
-- apart from the plan's document, so that writing it every few files never races the
-- student's own changes to their plan. The row goes once the course is read; it is not in
-- the plan's copy (it says nothing the plan does not), and goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS moodle_reading (
    token  TEXT NOT NULL,
    course TEXT NOT NULL,
    done   INTEGER NOT NULL DEFAULT 0,
    total  INTEGER NOT NULL DEFAULT 0,
    error  TEXT NOT NULL DEFAULT '',
    at     TEXT NOT NULL,
    PRIMARY KEY (token, course)
);
-- D392: a class known by its lectures. Of a course linked to Moodle, each lecture in the student's timetable
-- as digests (`cps.classmarks`) with its moment, under the course's page on Moodle (`class`, a digest): who
-- has the same lectures and no Moodle here is in the same class. With `mark` '' a student who said yes to
-- that. It is not in the plan's copy (it says nothing the plan does not), and goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS class_lectures (
    token  TEXT NOT NULL,
    course TEXT NOT NULL,
    class  TEXT NOT NULL,
    mark   TEXT NOT NULL,
    at     TEXT NOT NULL,
    PRIMARY KEY (token, course, mark)
);
CREATE INDEX IF NOT EXISTS class_lectures_by_mark ON class_lectures (mark);
CREATE INDEX IF NOT EXISTS class_lectures_by_class ON class_lectures (class);
-- A class's link (D104): what a student's courses hold (their topics, and what a
-- course page or the semester's program said of them), offered to whoever has the
-- link, read from the plan when the link is opened. One per plan; a new one replaces
-- it and the old link stops working. It goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS class_links (
    code    TEXT PRIMARY KEY,
    token   TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL,
    uses    INTEGER NOT NULL DEFAULT 0
);
-- D381: a student's day by their own answers: how it was (1 heavy to 4 great) and, in minutes, what they
-- tapped, NULL for not said; `classes` and the first `sport` are the calendar's. Only the student sees it. It
-- goes with the plan (`_FORGET`), or alone when they ask, and comes in its copy (`_EXPORT`).
CREATE TABLE IF NOT EXISTS day_notes (
    token   TEXT NOT NULL,
    day     TEXT NOT NULL,
    score   INTEGER,
    sleep   INTEGER,
    sport   INTEGER,
    people  INTEGER,
    screens INTEGER,
    classes INTEGER,
    at      TEXT NOT NULL,
    PRIMARY KEY (token, day)
);
-- D379, D380: a round played on the same questions as the class: the three of the day ("day") or a surprise
-- one ("surprise"), one of each a day. `round` is a digest of what was asked, the same for who was asked the
-- same; `marks` which answers were right, "1" or "0" each; `late` whether it had closed. No question is kept.
-- It goes with the plan (`_FORGET`) and comes in its copy (`_EXPORT`).
CREATE TABLE IF NOT EXISTS class_rounds (
    token   TEXT NOT NULL,
    kind    TEXT NOT NULL,
    day     TEXT NOT NULL,
    round   TEXT NOT NULL,
    course  TEXT NOT NULL,
    marks   TEXT NOT NULL,
    seconds REAL NOT NULL,
    late    INTEGER NOT NULL DEFAULT 0,
    at      TEXT NOT NULL,
    PRIMARY KEY (token, kind, day)
);
CREATE INDEX IF NOT EXISTS class_rounds_by_round ON class_rounds (round);
-- D321: the address a student's phone asks whether a session runs, by its code; one per plan,
-- made when its page is first opened, replaced by a new one. It goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS shields (
    code    TEXT PRIMARY KEY,
    token   TEXT NOT NULL UNIQUE,
    created TEXT NOT NULL
);
-- A session shared as a link with a preview (D233): its card's words as they were shared,
-- on a public page anyone with the link can open, without the student's name, until it
-- expires (`social.SHARED_CARD_DAYS`) or is taken down. One per session post, shared again
-- with its link kept. It goes with the plan (`_FORGET`).
CREATE TABLE IF NOT EXISTS shared_cards (
    code    TEXT PRIMARY KEY,
    token   TEXT NOT NULL,
    post    TEXT NOT NULL,
    data    TEXT NOT NULL,
    created TEXT NOT NULL,
    expires TEXT NOT NULL,
    UNIQUE (token, post)
);
-- D248: flashcards the model made from a course's files on Moodle, kept for each classmate
-- who makes cards from the same files, in the same language: one row per key, the digest of
-- the files' texts and of the instructions (`service._file_cards_key`), so only someone who
-- read those very files from Moodle is given them. Cards of notes are never kept here. A
-- stronger model's cards replace a weaker's. It goes with the plan of who made it (`_FORGET`).
CREATE TABLE IF NOT EXISTS file_cards (
    key     TEXT PRIMARY KEY,
    token   TEXT NOT NULL,
    model   TEXT NOT NULL,
    checked INTEGER NOT NULL,
    cards   TEXT NOT NULL,
    created TEXT NOT NULL,
    uses    INTEGER NOT NULL DEFAULT 0
);
-- D260: a week's summary of a course's files, written once for the classmates who read the same
-- files (the key is a digest of their texts and of the instructions, as `file_cards`'), each
-- given it again without a call. It goes with the plan of who made it (`_FORGET`).
CREATE TABLE IF NOT EXISTS file_summaries (
    key     TEXT PRIMARY KEY,
    token   TEXT NOT NULL,
    model   TEXT NOT NULL,
    summary TEXT NOT NULL,
    created TEXT NOT NULL,
    uses    INTEGER NOT NULL DEFAULT 0
);
-- D263: a course's plan from its files on Moodle (D247), asked once for the classmates whose
-- reading sends the model the same thing (the key is a digest of the model, the instructions and
-- the input: the files' texts by week, the course's name and the language), each given it again
-- without a call. It goes with the plan of who made it (`_FORGET`).
CREATE TABLE IF NOT EXISTS file_plans (
    key     TEXT PRIMARY KEY,
    token   TEXT NOT NULL,
    model   TEXT NOT NULL,
    plan    TEXT NOT NULL,
    created TEXT NOT NULL,
    uses    INTEGER NOT NULL DEFAULT 0
);
-- D360: the whole text of a course's file, kept once for everybody whose course has it, under its digest:
-- each student's row (`course_texts`) has its first pages, for the plan, and names this one (`whole`) when
-- there is more. What writes questions, cards and summaries reads it all. It names no student, and goes when
-- no course has the file any more (`drop_figures`).
CREATE TABLE IF NOT EXISTS whole_texts (
    sign    TEXT PRIMARY KEY,
    text    TEXT NOT NULL,
    created TEXT NOT NULL
);
-- D360: the games' questions, written by the model from one lecture, or a part of a long one, once for
-- everybody whose course has the same file: `sign` is that file's (`course_texts.whole`), `made` the
-- questions as JSON (`cps.questions`), the four numbers how many of each, to be counted without reading
-- them. It goes with the plan of who had it written (`_FORGET`), and with the course (D359).
CREATE TABLE IF NOT EXISTS file_games (
    key        TEXT PRIMARY KEY,
    sign       TEXT NOT NULL,
    token      TEXT NOT NULL,
    model      TEXT NOT NULL,
    made       TEXT NOT NULL,
    quiz       INTEGER NOT NULL,
    statements INTEGER NOT NULL,
    pairs      INTEGER NOT NULL,
    gaps       INTEGER NOT NULL,
    created    TEXT NOT NULL,
    uses       INTEGER NOT NULL DEFAULT 0,
    class      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS file_games_by_sign ON file_games (sign);
-- D387: the open questions of a lecture for a mock exam, with the points of a full answer, written once for
-- everybody whose course has the same file. No answer of a student's is kept anywhere. It goes with the
-- plan of who had it written (`_FORGET`).
CREATE TABLE IF NOT EXISTS file_open (
    key       TEXT PRIMARY KEY,
    sign      TEXT NOT NULL,
    token     TEXT NOT NULL,
    model     TEXT NOT NULL,
    made      TEXT NOT NULL,
    questions INTEGER NOT NULL,
    created   TEXT NOT NULL,
    uses      INTEGER NOT NULL DEFAULT 0,
    class     TEXT NOT NULL DEFAULT ''
);
-- D399: what a course's topics rest on, read once by the small model for every student whose course has the
-- same ones, in the same order (`key`, a digest of their names): `threads` as JSON, each from a topic to one
-- taught before it. It goes with the plan of who had it read (`_FORGET`), and with the course (D359).
CREATE TABLE IF NOT EXISTS file_threads (
    key     TEXT PRIMARY KEY,
    token   TEXT NOT NULL,
    model   TEXT NOT NULL,
    threads TEXT NOT NULL,
    created TEXT NOT NULL,
    class   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS file_threads_by_class ON file_threads (class, created);
-- D399: what a student says of a thread, that it is there (1) or that it is not (-1): theirs at once, the
-- class's once two agree, and never with a name. `class` is the course's on Moodle, or a digest of the
-- student's own where there is none. It goes with the plan (`_FORGET`) and comes in its copy (`_EXPORT`).
CREATE TABLE IF NOT EXISTS thread_votes (
    class TEXT NOT NULL,
    topic TEXT NOT NULL,
    rests TEXT NOT NULL,
    token TEXT NOT NULL,
    says  INTEGER NOT NULL,
    at    TEXT NOT NULL,
    PRIMARY KEY (class, topic, rests, token)
);
-- D276: a class's deck, the cards its students chose to share, each kept as its words, not its
-- memory: a classmate who wants them gets their own copies, scheduled for them. `class` is a digest
-- of the course's page on Moodle (its site and number), so only its own students meet; `token` who
-- shared it, never shown ("a classmate"); `flags` the digests of the classmates who said it is
-- wrong: at `CLASS_FLAGS_HIDE` it is no longer given. It goes with the plan of who shared it.
CREATE TABLE IF NOT EXISTS class_cards (
    id      TEXT PRIMARY KEY,
    class   TEXT NOT NULL,
    token   TEXT NOT NULL,
    card    TEXT NOT NULL,
    course  TEXT NOT NULL,
    front   TEXT NOT NULL,
    back    TEXT NOT NULL,
    week    TEXT,
    topic   TEXT,
    created TEXT NOT NULL,
    flags   TEXT NOT NULL DEFAULT '[]'
);
CREATE UNIQUE INDEX IF NOT EXISTS class_cards_by_card ON class_cards (token, card);
CREATE INDEX IF NOT EXISTS class_cards_by_class ON class_cards (class);
-- D308: which files a student's own Moodle key read, for the figures cut from them: `file` is a digest
-- of the file itself, so classmates whose Moodle has the very same file meet, and nobody else is shown
-- its figures. It goes with the plan (`_FORGET`), and with the course.
CREATE TABLE IF NOT EXISTS course_files (
    token  TEXT NOT NULL,
    course TEXT NOT NULL,
    item   TEXT NOT NULL,
    file   TEXT NOT NULL,
    title  TEXT NOT NULL,
    week   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (token, course, item)
);
CREATE INDEX IF NOT EXISTS course_files_by_file ON course_files (file);
-- D308: the files whose figures were looked for, once for the class, and how many were found; and the
-- figures, each a picture in `figures/` beside the database, with its page, what the page calls it and
-- the words written in it (their places in thousandths). `flags`: digests of who said it is no use. No
-- student is named here. Both go once no student has the file any more (`_drop_figures`).
CREATE TABLE IF NOT EXISTS cut_files (
    file  TEXT PRIMARY KEY,
    found INTEGER NOT NULL,
    at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS file_figures (
    id      TEXT PRIMARY KEY,
    file    TEXT NOT NULL,
    page    INTEGER NOT NULL,
    caption TEXT NOT NULL,
    labels  TEXT NOT NULL,
    width   INTEGER NOT NULL,
    height  INTEGER NOT NULL,
    flags   TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS file_figures_by_file ON file_figures (file);
-- D359: the courses kept out because whoever teaches them asked: each course's page on Moodle, by its
-- site and number (`class` their digest, as `class_cards`'), its name there and since when. Nothing of
-- these is read for anybody. No student is named, nor who asked.
CREATE TABLE IF NOT EXISTS courses_out (
    class  TEXT PRIMARY KEY,
    site   TEXT NOT NULL,
    number INTEGER NOT NULL,
    name   TEXT NOT NULL,
    at     TEXT NOT NULL
);
-- E-mail accounts (D94): one per student, made before the plan, the password kept
-- only as its scrypt digest. A plan made while signed in belongs to its account
-- (`token`) and opens only for that account. A session is a device signed in: only
-- the SHA-256 of the cookie's random value is kept, as for the links sent by e-mail
-- (to confirm the address, to choose a new password), which work once.
CREATE TABLE IF NOT EXISTS accounts (
    id        TEXT PRIMARY KEY,
    email     TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password  TEXT NOT NULL,
    token     TEXT UNIQUE,
    created   TEXT NOT NULL,
    confirmed TEXT,
    failures  INTEGER NOT NULL DEFAULT 0,
    failed    TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    digest  TEXT PRIMARY KEY,
    account TEXT NOT NULL,
    created TEXT NOT NULL,
    seen    TEXT NOT NULL,
    device  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS sessions_by_account ON sessions (account);
CREATE TABLE IF NOT EXISTS mail_links (
    digest  TEXT PRIMARY KEY,
    account TEXT NOT NULL,
    purpose TEXT NOT NULL,
    expires TEXT NOT NULL
);
-- What a student uses, counted only with their yes (DECISIONS.md D96): the answer,
-- and per day the parts of the app opened or used, by name, with how many times.
CREATE TABLE IF NOT EXISTS usage_consent (
    token  TEXT PRIMARY KEY,
    answer TEXT NOT NULL,
    at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    token TEXT NOT NULL,
    day   TEXT NOT NULL,
    part  TEXT NOT NULL,
    n     INTEGER NOT NULL,
    PRIMARY KEY (token, day, part)
);
-- A student's number on the owner's list (DECISIONS.md D334), in the order they joined: theirs for
-- good, so that who comes after does not change number when somebody leaves, and never given again.
-- It goes with the plan (`_FORGET`) and is in its copy (`_EXPORT`).
CREATE TABLE IF NOT EXISTS student_numbers (
    n     INTEGER PRIMARY KEY AUTOINCREMENT,
    token TEXT NOT NULL UNIQUE
);
-- Studying now (DECISIONS.md D108): while a focus session runs, for a student who said
-- yes, the course and since when, seen by those who follow them; the row goes when
-- the session ends, and is not shown past `until` if it never said so.
CREATE TABLE IF NOT EXISTS presence (
    token   TEXT PRIMARY KEY,
    course  TEXT NOT NULL,
    started TEXT NOT NULL,
    until   TEXT NOT NULL
);
-- The study map (D133): public places to study (a library, a café), added by students,
-- each a name and a point; who added one is kept only to let them export or forget it.
CREATE TABLE IF NOT EXISTS places (
    id       TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    lat      REAL NOT NULL,
    lon      REAL NOT NULL,
    added_by TEXT,
    created  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS places_by_lat ON places (lat);
-- Studying together (D127): a pair of students, the ask and when it was accepted.
CREATE TABLE IF NOT EXISTS buddies (
    asker    TEXT NOT NULL,
    asked    TEXT NOT NULL,
    created  TEXT NOT NULL,
    accepted TEXT,
    PRIMARY KEY (asker, asked)
);
CREATE INDEX IF NOT EXISTS buddies_by_asked ON buddies (asked);
-- A cheer to someone studying now (D178): who, to whom, when; kept a day.
CREATE TABLE IF NOT EXISTS cheers (
    sender   TEXT NOT NULL,
    receiver TEXT NOT NULL,
    at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cheers_by_receiver ON cheers (receiver, at);
-- D241: a focus session studied together from its link: the room, who opened it, its
-- course and until when, and who joined; a member who left keeps the row, with when.
CREATE TABLE IF NOT EXISTS study_rooms (
    code    TEXT PRIMARY KEY,
    host    TEXT NOT NULL,
    course  TEXT NOT NULL,
    started TEXT NOT NULL,
    until   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS room_members (
    code   TEXT NOT NULL,
    token  TEXT NOT NULL,
    joined TEXT NOT NULL,
    left   TEXT,
    PRIMARY KEY (code, token)
);
-- D428: the questions those in a room asked each other, as they were asked, and what each chose, until the
-- room is over (`social.tidy_rooms`).
CREATE TABLE IF NOT EXISTS room_asks (
    code    TEXT NOT NULL,
    n       INTEGER NOT NULL,
    token   TEXT NOT NULL,
    lecture TEXT NOT NULL,
    label   TEXT NOT NULL,
    asked   TEXT NOT NULL,
    at      TEXT NOT NULL,
    PRIMARY KEY (code, n)
);
CREATE TABLE IF NOT EXISTS room_picks (
    code  TEXT NOT NULL,
    n     INTEGER NOT NULL,
    token TEXT NOT NULL,
    picks TEXT NOT NULL,
    at    TEXT NOT NULL,
    PRIMARY KEY (code, n, token)
);
CREATE TABLE IF NOT EXISTS brought (
    day   TEXT NOT NULL,
    step  TEXT NOT NULL,
    way   TEXT NOT NULL,
    why   TEXT NOT NULL,
    times INTEGER NOT NULL,
    PRIMARY KEY (day, step, way, why)
);
CREATE TABLE IF NOT EXISTS errors (
    key     TEXT PRIMARY KEY,
    source  TEXT NOT NULL,
    route   TEXT NOT NULL,
    kind    TEXT NOT NULL,
    message TEXT NOT NULL,
    detail  TEXT NOT NULL DEFAULT '',
    first   TEXT NOT NULL,
    last    TEXT NOT NULL,
    count   INTEGER NOT NULL DEFAULT 1
);
"""

# Columns added after their table was first made: a store from before gets them
# when it is opened (D39, D40), with the table's other rows unchanged.
_ADDED_COLUMNS = (
    ("profiles", "year", "TEXT NOT NULL DEFAULT ''"),
    ("cut_files", "rules", "INTEGER NOT NULL DEFAULT 1"),  # which `figures.RULES` cut the file (D327)
    (
        "course_files",
        "kind",
        "TEXT NOT NULL DEFAULT ''",
    ),  # a lecture, a book, the syllabus (D342); "": not yet
    ("profiles", "country", "TEXT NOT NULL DEFAULT ''"),
    ("study_groups", "invite", "TEXT"),
    ("cards", "week", "TEXT"),  # the Monday of the week of lectures a card belongs to (D87)
    ("cards", "topic", "TEXT"),  # the topic a card is on, the student's or the model's (D239)
    # D244: what a message points at on its page, as JSON (where, its words, the screen); "" for none.
    ("feedback", "target", "TEXT NOT NULL DEFAULT ''"),
    # A reaction to a session (D108); the kudos given before it stay kudos.
    ("kudos", "kind", "TEXT NOT NULL DEFAULT 'kudos'"),
    ("profiles", "studying_now", "INTEGER NOT NULL DEFAULT 0"),  # the yes to Studying now (D108)
    ("presence", "place", "TEXT"),  # where, if the student chose a place on the map (D133)
    # D141: a comment that suggests a fix to an explanation or notes, and whether the
    # post's author accepted it.
    ("comments", "kind", "TEXT NOT NULL DEFAULT 'comment'"),
    ("comments", "accepted", "INTEGER NOT NULL DEFAULT 0"),
    # D409: the comment this one answers, "" for none; and whether the people a student follows may name them.
    ("comments", "answers", "TEXT NOT NULL DEFAULT ''"),
    ("profiles", "named", "INTEGER NOT NULL DEFAULT 1"),
    # D143: where the student is from, a flag they chose for their avatar; "" for none.
    ("profiles", "flag", "TEXT NOT NULL DEFAULT ''"),
    # D153: the avatar a student made, its parts' names as JSON, shown on their posts; "" for none.
    ("profiles", "avatar", "TEXT NOT NULL DEFAULT ''"),
    # D291: a photo on a card's question or answer side, the file's name in `photos/`; None for none.
    ("cards", "front_photo", "TEXT"),
    ("cards", "back_photo", "TEXT"),
    # D345: which of the app's drawings a file is about, after the rules that said so; "" for not yet.
    ("course_texts", "drawn", "TEXT NOT NULL DEFAULT ''"),
    # D346: what a file says that the games can ask, after the rules that read it; "" for not yet.
    ("course_texts", "facts", "TEXT NOT NULL DEFAULT ''"),
    # D348: which copy of the file was read, as Moodle says it, and by which way of reading; "" unknown.
    ("course_texts", "copy", "TEXT NOT NULL DEFAULT ''"),
    ("course_files", "copy", "TEXT NOT NULL DEFAULT ''"),  # the same, for one that gave no text
    # D359: the course on Moodle whose files each was made from (`class_cards.class`), so that they go when
    # the course is kept out; "" for one made before this was kept.
    ("file_cards", "class", "TEXT NOT NULL DEFAULT ''"),
    ("file_summaries", "class", "TEXT NOT NULL DEFAULT ''"),
    ("file_plans", "class", "TEXT NOT NULL DEFAULT ''"),
    # D360: the digest of a file's whole text, its own or `whole_texts`'; "" for a file of which only the
    # first pages were read, before that.
    ("course_texts", "whole", "TEXT NOT NULL DEFAULT ''"),
)
_AFTER_COLUMNS = """
CREATE UNIQUE INDEX IF NOT EXISTS study_groups_by_invite ON study_groups (invite);
CREATE INDEX IF NOT EXISTS course_texts_by_copy ON course_texts (item, copy);
CREATE INDEX IF NOT EXISTS course_files_by_copy ON course_files (item, copy);
"""

# Leaving every group (D28): the next member in line owns a group its owner left,
# and a group nobody is left in goes, with its invitations.
LEAVE_GROUPS = (
    "DELETE FROM group_members WHERE token = :t",
    "UPDATE study_groups SET owner = (SELECT m.token FROM group_members m WHERE m.grp = study_groups.id "
    "AND m.joined IS NOT NULL ORDER BY m.joined, m.rowid LIMIT 1) WHERE owner = :t",
    "DELETE FROM group_members WHERE grp IN (SELECT id FROM study_groups WHERE owner IS NULL)",
    "DELETE FROM study_groups WHERE owner IS NULL",
    # D204: a group that went takes its list.
    "DELETE FROM group_lines WHERE grp NOT IN (SELECT id FROM study_groups)",
)

# D409: what hangs from the posts and the comments that go goes first, while they say whose they are; a
# comment that answered one that went stands on its own, since it is somebody else's words.
LEAVE_TALK = (
    "DELETE FROM comment_likes WHERE token = :t OR comment IN (SELECT c.id FROM comments c "
    "JOIN posts p ON p.id = c.post WHERE c.token = :t OR p.token = :t)",
    "DELETE FROM names WHERE token = :t OR by = :t OR post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM companions WHERE token = :t OR post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM focus_challenges WHERE asker = :t OR asked = :t",
    "UPDATE comments SET answers = '' WHERE answers IN (SELECT id FROM comments WHERE token = :t)",
)

# What deleting a plan removes from the network: its own rows, and what others
# left on its posts (comments, kudos, reports on them).
_FORGET = (
    *LEAVE_TALK,
    "DELETE FROM reports WHERE target IN (SELECT c.id FROM comments c JOIN posts p ON p.id = c.post "
    "WHERE p.token = :t)",
    "DELETE FROM comments WHERE post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM kudos WHERE post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM checks WHERE post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM reports WHERE target IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM reports WHERE target IN (SELECT id FROM comments WHERE token = :t)",
    "DELETE FROM photos WHERE post IN (SELECT id FROM posts WHERE token = :t)",
    "DELETE FROM posts WHERE token = :t",
    "DELETE FROM comments WHERE token = :t",
    "DELETE FROM kudos WHERE token = :t",
    "DELETE FROM checks WHERE token = :t",
    "DELETE FROM presence WHERE token = :t",
    "DELETE FROM cheers WHERE sender = :t OR receiver = :t",  # D178
    # A place a student added stays on the map for others; it no longer names who (D133).
    "UPDATE places SET added_by = NULL WHERE added_by = :t",
    "DELETE FROM reports WHERE reporter = :t",
    "DELETE FROM follows WHERE follower = :t OR followed = :t",
    "DELETE FROM blocks WHERE blocker = :t OR blocked = :t",
    "DELETE FROM profiles WHERE token = :t",
    # D204: the lines a student wrote on a group's list go; a line they ticked off stays ticked.
    "DELETE FROM group_lines WHERE token = :t",
    "UPDATE group_lines SET done_by = '' WHERE done_by = :t",
    *LEAVE_GROUPS,
    "DELETE FROM buddies WHERE asker = :t OR asked = :t",
    "DELETE FROM card_reviews WHERE token = :t",
    "DELETE FROM card_fits WHERE token = :t",
    "DELETE FROM cards WHERE token = :t",
    "DELETE FROM passkeys WHERE token = :t",
    "DELETE FROM recovery_codes WHERE token = :t",
    "DELETE FROM challenges WHERE token = :t",
    "DELETE FROM push_devices WHERE token = :t",
    "DELETE FROM push_sent WHERE token = :t",
    "DELETE FROM feedback WHERE token = :t",
    "DELETE FROM course_topics WHERE token = :t",
    "DELETE FROM course_texts WHERE token = :t",  # D208
    "DELETE FROM moodle_reading WHERE token = :t",  # D211
    "DELETE FROM class_links WHERE token = :t",
    "DELETE FROM class_lectures WHERE token = :t",  # D392
    "DELETE FROM shared_cards WHERE token = :t",  # D233
    "DELETE FROM shields WHERE token = :t",  # D321
    "DELETE FROM file_cards WHERE token = :t",  # D248
    "DELETE FROM file_summaries WHERE token = :t",  # D260
    "DELETE FROM file_plans WHERE token = :t",  # D263
    "DELETE FROM file_games WHERE token = :t",  # D360
    "DELETE FROM file_open WHERE token = :t",  # D387
    "DELETE FROM file_threads WHERE token = :t",  # D399
    "DELETE FROM thread_votes WHERE token = :t",  # D399
    "DELETE FROM class_cards WHERE token = :t",  # D276
    "DELETE FROM class_rounds WHERE token = :t",  # D379, D380
    "DELETE FROM day_notes WHERE token = :t",  # D381
    "DELETE FROM course_files WHERE token = :t",  # D308; the figures nobody has the file of, after
    # D428: what one chose in a room, and the questions one asked there; all of them, of a room one opened.
    "DELETE FROM room_picks WHERE token = :t OR code IN (SELECT code FROM study_rooms WHERE host = :t)",
    "DELETE FROM room_asks WHERE token = :t OR code IN (SELECT code FROM study_rooms WHERE host = :t)",
    # D241: the rooms one opened go with their members' rows; one's own place in others' goes.
    "DELETE FROM room_members WHERE token = :t OR code IN (SELECT code FROM study_rooms WHERE host = :t)",
    "DELETE FROM study_rooms WHERE host = :t",
    "DELETE FROM usage WHERE token = :t",
    "DELETE FROM usage_consent WHERE token = :t",
    "DELETE FROM student_numbers WHERE token = :t",  # D334
    # The account the plan belongs to (D94), with its devices signed in and its links.
    "DELETE FROM sessions WHERE account IN (SELECT id FROM accounts WHERE token = :t)",
    "DELETE FROM mail_links WHERE account IN (SELECT id FROM accounts WHERE token = :t)",
    "DELETE FROM accounts WHERE token = :t",
    # The AI ledger keeps what each call cost, for the month's cap, and forgets whose
    # plan it was (D12).
    "UPDATE ai_usage SET token = '' WHERE token = :t",
    "DELETE FROM ai_refused WHERE token = :t",  # D312
)


# A plan's copy of its data (D43): the plan's own rows of each table, column by
# column, beside what `_FORGET` deletes. Left out are the secrets of the server and
# of a device, which say nothing about the student: a passkey's public key, a push
# address and its keys, the recovery code's digest, a ceremony's challenge, which
# sessions were reminded, a password's digest and the links sent by e-mail.
_EXPORT = {
    "events": "SELECT at, kind, detail FROM events WHERE token = :t ORDER BY id",
    "profile": "SELECT handle, university, programme, year, country, flag, bio, created FROM profiles "
    "WHERE token = :t",
    "posts": "SELECT id, kind, created, day, visibility, data, hidden FROM posts WHERE token = :t "
    "ORDER BY created",
    "comments": "SELECT id, post, created, body, hidden, kind, accepted, answers FROM comments "
    "WHERE token = :t ORDER BY created",
    # D409: hearts given; who named the student and whom they named; sessions spent with others; challenges.
    "comment_likes": "SELECT comment, created FROM comment_likes WHERE token = :t ORDER BY created",
    "names": "SELECT CASE WHEN n.by = :t THEN 'you named' ELSE 'named you' END AS direction, "
    "COALESCE(p.handle, '') AS handle, n.post, n.created FROM names n LEFT JOIN profiles p "
    "ON p.token = CASE WHEN n.by = :t THEN n.token ELSE n.by END "
    "WHERE n.by = :t OR n.token = :t ORDER BY n.created",
    "studied_with": "SELECT CASE WHEN c.token = :t THEN 'they say with you' ELSE 'you say with' END "
    "AS direction, COALESCE(h.handle, '') AS handle, c.post, c.state, c.created FROM companions c "
    "JOIN posts p ON p.id = c.post LEFT JOIN profiles h "
    "ON h.token = CASE WHEN c.token = :t THEN p.token ELSE c.token END "
    "WHERE (c.token = :t OR p.token = :t) AND (c.state != 'no' OR c.token = :t) ORDER BY c.created",
    "challenges": "SELECT CASE WHEN d.asker = :t THEN 'you challenged' ELSE 'challenged you' END "
    "AS direction, COALESCE(p.handle, '') AS handle, d.minutes, d.created, d.starts, d.ends "
    "FROM focus_challenges d LEFT JOIN profiles p "
    "ON p.token = CASE WHEN d.asker = :t THEN d.asked ELSE d.asker END "
    "WHERE d.asker = :t OR d.asked = :t ORDER BY d.created",
    "kudos": "SELECT post, kind, created FROM kudos WHERE token = :t ORDER BY created",
    "checks": "SELECT post, created FROM checks WHERE token = :t ORDER BY created",  # D141
    "studying_now": "SELECT x.course, x.started, x.until, COALESCE(p.name, '') AS place FROM presence x "
    "LEFT JOIN places p ON p.id = x.place WHERE x.token = :t",
    "places_added": "SELECT name, lat, lon, created FROM places WHERE added_by = :t ORDER BY created, rowid",
    # D178: cheers sent and received, with the other's handle, for the day they are kept.
    "cheers": "SELECT CASE WHEN c.sender = :t THEN 'you cheered' ELSE 'cheered you' END AS direction, "
    "COALESCE(p.handle, '') AS handle, c.at FROM cheers c LEFT JOIN profiles p "
    "ON p.token = CASE WHEN c.sender = :t THEN c.receiver ELSE c.sender END "
    "WHERE c.sender = :t OR c.receiver = :t ORDER BY c.at",
    "follows": "SELECT CASE WHEN f.follower = :t THEN 'you follow' ELSE 'follows you' END AS direction, "
    "COALESCE(p.handle, '') AS handle, f.status, f.created FROM follows f LEFT JOIN profiles p "
    "ON p.token = CASE WHEN f.follower = :t THEN f.followed ELSE f.follower END "
    "WHERE f.follower = :t OR f.followed = :t ORDER BY f.created",
    "blocks": "SELECT COALESCE(p.handle, '') AS handle, b.created FROM blocks b "
    "LEFT JOIN profiles p ON p.token = b.blocked WHERE b.blocker = :t ORDER BY b.created",
    "reports": "SELECT target, kind, reason, created FROM reports WHERE reporter = :t ORDER BY created",
    "groups": "SELECT g.name, g.goal, m.invited, m.joined, g.owner = :t AS owner FROM group_members m "
    "JOIN study_groups g ON g.id = m.grp WHERE m.token = :t ORDER BY m.invited",
    # D204: the lines one wrote on a group's list, under the group's name.
    "group_lines": "SELECT g.name AS grp, l.text, l.day, l.created, l.done FROM group_lines l "
    "JOIN study_groups g ON g.id = l.grp WHERE l.token = :t ORDER BY l.created, l.rowid",
    # D127: who one studies together with (their handle), who asked, and when.
    "studying_together": "SELECT CASE WHEN b.asker = :t THEN 'you asked' ELSE 'asked you' END AS ask, "
    "COALESCE(p.handle, '') AS handle, b.created, b.accepted FROM buddies b LEFT JOIN profiles p "
    "ON p.token = CASE WHEN b.asker = :t THEN b.asked ELSE b.asker END "
    "WHERE b.asker = :t OR b.asked = :t ORDER BY b.created, b.rowid",
    "cards": "SELECT id, course, front, back, created, stability, difficulty, last, due, reps, lapses, "
    "week, topic, front_photo, back_photo FROM cards WHERE token = :t ORDER BY created",
    "card_reviews": "SELECT card, at, grade, elapsed FROM card_reviews WHERE token = :t ORDER BY at",
    "card_fit": "SELECT weights, reviews, at, loss, default_loss FROM card_fits WHERE token = :t",
    "passkeys": "SELECT device, created, used FROM passkeys WHERE token = :t ORDER BY created",
    "recovery_code": "SELECT created FROM recovery_codes WHERE token = :t",
    "reminder_devices": "SELECT device, created FROM push_devices WHERE token = :t ORDER BY created",
    "ai_usage": "SELECT created, feature, model, input_tokens, output_tokens, cost, ok FROM ai_usage "
    "WHERE token = :t ORDER BY created",
    # D312: asked of a model after a limit was reached, so not answered.
    "ai_refused": "SELECT day, feature, model, reason, times, first, last FROM ai_refused "
    "WHERE token = :t ORDER BY first",
    "feedback": "SELECT created, kind, page, body, target FROM feedback WHERE token = :t ORDER BY id",
    "shared_topics": "SELECT university, name, topics, created, updated, uses FROM course_topics "
    "WHERE token = :t ORDER BY created",
    # D233: the sessions shared as a link, their words and how long each link works; not its code.
    "shared_links": "SELECT post, data, created, expires FROM shared_cards WHERE token = :t ORDER BY created",
    # D321: when the address a phone asks was made; not its code, which is the address itself.
    "shield": "SELECT created FROM shields WHERE token = :t",
    # D241: the study rooms one joined (one's own included), their course, and when.
    "study_rooms": "SELECT r.course, r.started, r.until, m.joined, m.left FROM room_members m "
    "JOIN study_rooms r ON r.code = m.code WHERE m.token = :t ORDER BY m.joined",
    # D428: what one chose when those in a room asked each other, while the room lasts.
    "asked_in_rooms": "SELECT a.label, a.at AS asked, p.picks, p.at FROM room_picks p "
    "JOIN room_asks a ON a.code = p.code AND a.n = p.n WHERE p.token = :t ORDER BY p.at",
    # D248: the cards made from a course's files and given to classmates who read the same files;
    # not the key, which is a digest of those files.
    "cards_made_for_classmates": "SELECT model, checked, cards, created, uses FROM file_cards "
    "WHERE token = :t ORDER BY created",
    # D260: the weeks' summaries made from a course's files, given to classmates with the same files.
    "summaries_made_for_classmates": "SELECT model, summary, created, uses FROM file_summaries "
    "WHERE token = :t ORDER BY created",
    # D263: the courses' plans made from their files, given to classmates whose reading was the same.
    "cards_shared_with_the_class": "SELECT course, front, back, week, topic, created FROM class_cards "
    "WHERE token = :t ORDER BY created",  # D276
    "plans_made_for_classmates": "SELECT model, plan, created, uses FROM file_plans "
    "WHERE token = :t ORDER BY created",
    # D360: the games' questions written from a course's lectures, given to classmates with the same files.
    "questions_made_for_classmates": "SELECT model, made, created, uses FROM file_games "
    "WHERE token = :t ORDER BY created",
    # D387: the open questions of a mock exam written from a course's files, given to classmates.
    "exam_questions_made_for_classmates": "SELECT model, made, created, uses FROM file_open "
    "WHERE token = :t ORDER BY created",
    # D399: what a course's topics rest on, read for the class; and what the student said of it.
    "threads_read_for_classmates": "SELECT model, threads, created FROM file_threads "
    "WHERE token = :t ORDER BY created",
    "threads_put_right": "SELECT topic, rests, says, at FROM thread_votes WHERE token = :t ORDER BY at",
    # D381: the days as the student said them, in minutes.
    "days": "SELECT day, score, sleep, sport, people, screens, classes, at FROM day_notes "
    "WHERE token = :t ORDER BY day",
    # D379, D380: the rounds played on the same questions as the class.
    "rounds_with_the_class": "SELECT kind, day, course, marks, seconds, late, at FROM class_rounds "
    "WHERE token = :t ORDER BY day, kind",
    # D208: the text read from each course's files on Moodle.
    "course_texts": "SELECT course, title, week, read, text FROM course_texts WHERE token = :t "
    "ORDER BY course, rowid",
    # D308: the files whose figures the games may ask about; the figures are the course's own.
    "files_with_figures": "SELECT c.course, c.title, c.week, count(f.id) AS figures FROM course_files c "
    "LEFT JOIN file_figures f ON f.file = c.file WHERE c.token = :t GROUP BY c.course, c.item "
    "ORDER BY c.course, c.rowid",
    # D104: when the class's link was made and how many plans took it; not its code,
    # which is the link itself.
    "class_link": "SELECT created, uses FROM class_links WHERE token = :t",
    # D94: the address and when it was confirmed, not the password's digest; the
    # devices signed in, not their cookies' digests. A plan not saved yet has no address (D357).
    "account": "SELECT email, created, confirmed FROM accounts WHERE token = :t AND instr(email, '@') > 0",
    "signed_in": "SELECT s.device, s.created, s.seen FROM sessions s JOIN accounts a ON a.id = s.account "
    "WHERE a.token = :t ORDER BY s.created",
    # D96: the answer about counting what is used, and what was counted.
    "usage_answer": "SELECT answer, at FROM usage_consent WHERE token = :t",
    "usage": "SELECT day, part, n FROM usage WHERE token = :t ORDER BY day, part",
    # D334: the number the student is on the owner's list, which names nobody.
    "number_on_the_owners_list": "SELECT n FROM student_numbers WHERE token = :t",
}


class Conflict(Exception):
    """The document kept changing under an update; the caller may try again."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class _Kept:
    """The connections one request has opened and is done with for now, to be used again (D325)."""

    def __init__(self) -> None:
        self._idle: dict[Path, list[sqlite3.Connection]] = {}
        self._lock = threading.Lock()
        self._ended = False
        # The plans read so far, each with the version it was read at (`Store.get`).
        self.documents: dict[tuple[Path, str], tuple[int, dict]] = {}

    def take(self, path: Path) -> sqlite3.Connection | None:
        with self._lock:
            idle = self._idle.get(path)
            return idle.pop() if idle else None

    def give(self, path: Path, db: sqlite3.Connection) -> None:
        db.row_factory = None  # as a new one has it
        with self._lock:
            if not self._ended:
                self._idle.setdefault(path, []).append(db)
                return
        db.close()

    def end(self) -> None:
        with self._lock:
            self._ended = True
            idle, self._idle = self._idle, {}
        for connections in idle.values():
            for db in connections:
                db.close()


_KEPT: ContextVar[_Kept | None] = ContextVar("cps_connections_kept", default=None)


@contextmanager
def connections_kept() -> Iterator[None]:
    """While a request is answered, a connection it is done with waits for its next need (D325): Today
    opened more than a hundred, and each reads the whole schema again before its first answer. Every use
    is still a transaction of its own, a use inside another still gets a connection of its own, and all
    are closed as the request ends, so nothing is open between two requests (a file put back from a copy,
    a folder deleted on Windows). Work a request leaves for after its answer opens its own."""
    kept = _Kept()
    mark = _KEPT.set(kept)
    try:
        yield
    finally:
        _KEPT.reset(mark)
        kept.end()


class Store:
    """One SQLite file. `path` may be the file, or a directory to keep it in."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        path = Path(path)
        if path.suffix == "" or path.is_dir():
            path = path / FILENAME
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_SCHEMA)
            for table, column, declaration in _ADDED_COLUMNS:
                if column not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
            db.executescript(_AFTER_COLUMNS)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # A connection per operation: safe across the server's threads. Within a request those it
        # is done with are used again (`connections_kept`), perhaps from another of its threads.
        kept = _KEPT.get()
        db = kept.take(self.path) if kept else None
        if db is None:
            db = sqlite3.connect(self.path, timeout=10, check_same_thread=kept is None)
        try:
            with db:
                yield db
        finally:
            if kept is None:
                db.close()
            else:
                kept.give(self.path, db)

    def healthy(self) -> bool:
        """Whether the database answers a read: what `/health` reports, so Docker and an
        uptime monitor notice a store that is missing, locked or damaged (AUDIT 88)."""
        try:
            with self._connect() as db:
                db.execute("SELECT count(*) FROM subscriptions LIMIT 1").fetchone()
        except sqlite3.Error:
            return False
        return True

    @property
    def photos(self) -> Path:
        """Where posts' photos are kept, next to the database (DECISIONS.md D18)."""
        return self.path.parent / "photos"

    def connection(self) -> contextlib.AbstractContextManager[sqlite3.Connection]:
        """A connection in a transaction, for the modules that keep their own tables
        here (`cps.social`)."""
        return self._connect()

    def _forget(self, db: sqlite3.Connection, token: str) -> None:
        photos = [
            name
            for (data,) in db.execute("SELECT data FROM posts WHERE token = ?", (token,))
            for name in json.loads(data).get("photos", [])
            + [f["name"] for f in json.loads(data).get("pdfs", [])]  # a set of notes' PDFs (D95)
        ]
        # D291: the photos on the student's cards.
        photos += [
            name
            for row in db.execute("SELECT front_photo, back_photo FROM cards WHERE token = ?", (token,))
            for name in row
            if name
        ]
        for statement in _FORGET:
            db.execute(statement, {"t": token})
        for name in photos:
            (self.photos / name).unlink(missing_ok=True)
        self.drop_figures(db)

    @property
    def figures(self) -> Path:
        """Where the figures cut from lectures are kept, next to the database (DECISIONS.md D308)."""
        return self.path.parent / "figures"

    def drop_figures(self, db: sqlite3.Connection) -> None:
        """The figures of files no student has any more, their rows and their pictures (D308), and the whole
        texts of such files (D360)."""
        db.execute("DELETE FROM whole_texts WHERE sign NOT IN (SELECT whole FROM course_texts)")
        orphan = "file NOT IN (SELECT file FROM course_files)"
        gone = [row[0] for row in db.execute(f"SELECT id FROM file_figures WHERE {orphan}")]
        db.execute(f"DELETE FROM file_figures WHERE {orphan}")
        db.execute(f"DELETE FROM cut_files WHERE {orphan}")
        for name in gone:
            (self.figures / f"{name}.png").unlink(missing_ok=True)

    @staticmethod
    def valid(token: str) -> bool:
        return bool(TOKEN.fullmatch(token))

    def get(self, token: str) -> dict | None:
        """A plan's document. Within one request, asked for again while nobody has written it, the same
        one is given, not read anew (D325): nothing changes a saved form in place (AUDIT 170)."""
        if not self.valid(token):
            return None
        kept = _KEPT.get()
        known = kept.documents.get((self.path, token)) if kept else None
        with self._connect() as db:
            if known is not None:
                row = db.execute("SELECT version FROM subscriptions WHERE token = ?", (token,)).fetchone()
                if row is not None and row[0] == known[0]:
                    return known[1]
            row = db.execute("SELECT data, version FROM subscriptions WHERE token = ?", (token,)).fetchone()
        if row is None:
            return None
        data = json.loads(row[0])
        if kept is not None:
            kept.documents[self.path, token] = (row[1], data)
        return data

    def _get_versioned(self, token: str) -> tuple[dict, int] | None:
        with self._connect() as db:
            row = db.execute("SELECT data, version FROM subscriptions WHERE token = ?", (token,)).fetchone()
        return (json.loads(row[0]), row[1]) if row else None

    def put(self, token: str, data: dict, expires: str | None = None) -> None:
        """Create or replace a document."""
        if not self.valid(token):
            raise ValueError("not a token")
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO subscriptions (token, data, version, updated, expires) VALUES (?, ?, 1, ?, ?)
                ON CONFLICT (token) DO UPDATE SET
                    data = excluded.data, version = version + 1,
                    updated = excluded.updated, expires = excluded.expires
                """,
                (token, json.dumps(data), _now(), expires),
            )

    def update(
        self,
        token: str,
        change: Callable[[dict], tuple[dict, str | None]],
        attempts: int = 3,
    ) -> dict | None:
        """Apply `change` (document -> new document, its expiry) without losing a
        concurrent write. None if the document does not exist (or was deleted
        meanwhile, which is not undone)."""
        if not self.valid(token):
            return None
        for _ in range(attempts):
            current = self._get_versioned(token)
            if current is None:
                return None
            data, version = current
            new, expires = change(data)
            with self._connect() as db:
                done = db.execute(
                    """
                    UPDATE subscriptions SET data = ?, version = version + 1, updated = ?, expires = ?
                    WHERE token = ? AND version = ?
                    """,
                    (json.dumps(new), _now(), expires, token, version),
                ).rowcount
            if done:
                return new
        raise Conflict(f"the document changed {attempts} times during an update")

    def delete(self, token: str) -> bool:
        if not self.valid(token):
            return False
        with self._connect() as db:
            gone = db.execute("DELETE FROM subscriptions WHERE token = ?", (token,)).rowcount
            db.execute("DELETE FROM events WHERE token = ?", (token,))
            self._forget(db, token)
        return bool(gone)

    def log(self, token: str, kind: str, detail: str = "") -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO events (token, at, kind, detail) VALUES (?, ?, ?, ?)",
                (token, _now(), kind, detail),
            )

    def log_daily(self, token: str, kind: str, detail: str = "") -> bool:
        """Log `kind` once per token per day (UTC); True if this was the first
        today. A page's visits count as one a day (DECISIONS.md, D15)."""
        stamp = _now()
        with self._connect() as db:
            added = db.execute(
                """
                INSERT INTO events (token, at, kind, detail)
                SELECT ?, ?, ?, ? WHERE NOT EXISTS (
                    SELECT 1 FROM events WHERE token = ? AND kind = ? AND substr(at, 1, 10) = ?
                )
                """,
                (token, stamp, kind, detail, token, kind, stamp[:10]),
            ).rowcount
        return bool(added)

    def export(self, token: str) -> dict[str, list[dict]]:
        """Every row kept for a plan outside its document, table by table (`_EXPORT`)."""
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            return {
                name: [dict(row) for row in db.execute(sql, {"t": token})] for name, sql in _EXPORT.items()
            }

    def events(self, token: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT at, kind, detail FROM events WHERE token = ? ORDER BY id", (token,)
            ).fetchall()
        return [{"at": at, "kind": kind, "detail": detail} for at, kind, detail in rows]

    def sweep(self, now: datetime | None = None, expiry: Callable[[dict], str | None] | None = None) -> int:
        """Delete every document whose expiry has passed, with its log.

        With `expiry` (document -> its expiry, ISO), a document is checked again
        before it goes, and one without an expiry is checked too: a document saved
        under an older rule gets the current one (D36), and is deleted only if that
        has passed as well."""
        stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
        gone = 0
        with self._connect() as db:
            db.execute("DELETE FROM challenges WHERE expires < ?", (stamp,))
            db.execute("DELETE FROM mail_links WHERE expires < ?", (stamp,))
            db.execute("DELETE FROM shared_cards WHERE expires < ?", (stamp,))  # D233
            rows = db.execute(
                "SELECT token, data, expires FROM subscriptions WHERE expires < ?"
                + (" OR expires IS NULL" if expiry is not None else ""),
                (stamp,),
            ).fetchall()
            for token, data, expires in rows:
                current = expiry(json.loads(data)) if expiry is not None else None
                if current is not None and current >= stamp:
                    db.execute("UPDATE subscriptions SET expires = ? WHERE token = ?", (current, token))
                    continue
                if current is None and expires is None:
                    continue  # nothing says when: kept, as before
                db.execute("DELETE FROM subscriptions WHERE token = ?", (token,))
                db.execute("DELETE FROM events WHERE token = ?", (token,))
                self._forget(db, token)
                gone += 1
        return gone

    def tokens(self) -> list[str]:
        with self._connect() as db:
            return [t for (t,) in db.execute("SELECT token FROM subscriptions ORDER BY token")]

    def numbers(self) -> dict[str, int]:
        """Every plan's number on the owner's list (DECISIONS.md D334), the first who joined first. A
        plan without one takes the next as the list is asked for."""
        with self._connect() as db:
            db.execute(
                "INSERT INTO student_numbers (token) SELECT s.token FROM subscriptions s WHERE NOT EXISTS "
                "(SELECT 1 FROM student_numbers n WHERE n.token = s.token) "
                "ORDER BY json_extract(s.data, '$.created'), s.token"
            )
            return dict(db.execute("SELECT token, n FROM student_numbers ORDER BY n").fetchall())

    def all_events(self, since: str) -> list[tuple[str, str, str, str]]:
        """(token, at, kind, detail) since an ISO time, for the pilot's measures."""
        with self._connect() as db:
            return db.execute(
                "SELECT token, at, kind, detail FROM events WHERE at >= ? ORDER BY id", (since,)
            ).fetchall()

    def count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0])

    def backup_rotating(self, directory: str | Path, keep_days: int = 7, now: datetime | None = None) -> Path:
        """A dated copy in `directory`, and the copies older than `keep_days`
        deleted: the privacy page promises that deleted data leaves backups
        within a week."""
        now = now or datetime.now(UTC)
        directory = Path(directory)
        target = self.backup(directory / f"cps-{now:%Y%m%d-%H%M%S}.sqlite")
        cutoff = now.timestamp() - keep_days * 86400
        for old in directory.glob("cps-*.sqlite"):
            if old != target and old.stat().st_mtime < cutoff:
                old.unlink()
        return target

    def backup(self, destination: str | Path) -> Path:
        """A consistent copy of the whole file, taken while it is in use. It is
        written under a name of its own and moved to `destination` once complete,
        so whatever finds `destination` finds a whole copy (AUDIT 79)."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(destination.name + ".part")
        source = sqlite3.connect(self.path)
        target = sqlite3.connect(partial)
        try:
            source.backup(target)
        except BaseException:
            target.close()
            partial.unlink(missing_ok=True)
            raise
        finally:
            target.close()
            source.close()
        os.replace(partial, destination)
        return destination
