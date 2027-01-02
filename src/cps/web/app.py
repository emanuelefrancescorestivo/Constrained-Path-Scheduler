"""
The hosted product: one FastAPI application for the pages, the calendar feeds and
the one-tap reports (docs/ROADMAP.md, W2 to W6).

A student has no account and no password (D5). Starting creates a subscription
with a secret token, and two secret addresses carry it: the page
(`/p/<token>`) and the feed (`/feed/<token>.ics`). That is the security model of
a calendar subscription link, stated on the page: whoever has the address can see
and change the plan. What follows from it:

* **No token in a log or a referrer.** The access log names the route, not the
  path (`/p/{token}`), and every answer says `Referrer-Policy: no-referrer`, so a
  link followed from a page does not carry the address away.
* **A GET never changes anything.** A calendar app, a mail client or a chat
  preview may open a link in an event by itself. The link in each event opens a
  page that asks what happened; only the button on that page (a POST) records it.
* **No cookies, no third parties.** The pages are HTML forms, one stylesheet and
  the week calendar's script, all served from here, under a Content-Security-Policy
  that allows nothing else (no inline script or style). Every page works without
  the script, which only turns the week into a calendar to drag on. Nothing is
  there to consent to, and nothing to track with.
* **Rate limits** on what costs the server something (reading a timetable link for
  a stranger, replanning), per address and per token (`limits.Limiter`).
* **Cross-site forms refused.** A POST that a browser says comes from another site
  (`Sec-Fetch-Site`) is refused.

Every decision about plans is `cps.service`'s; this module reads forms, calls it,
and fills templates (invariant 11).
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import itertools
import json
import logging
import mimetypes
import os
import queue
import re
import secrets
import threading
import time
import traceback
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from html import escape
from pathlib import Path
from types import MappingProxyType
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from cps import service

from . import (
    assets,
    charts,
    covers,
    emblems,
    faces,
    firing,
    forms,
    icon,
    icons,
    mathml,
    monthsky,
    pairs,
    sky,
    starchart,
    yearsky,
)
from .limits import Bounded, Limiter
from .undo import WEEK_KEPT, Undo

HERE = Path(__file__).parent
# The app's type faces (D73) go out as fonts whatever the host's own table says
# (Windows reads it from the registry, which may not know .woff2).
mimetypes.add_type("font/woff2", ".woff2")
# A plan's pages and its sessions' pages: the language is the plan's.
PLAN_PATH = re.compile(r"^/(?:p|s)/([A-Za-z0-9_-]{22,64})(?:/|$)")
# D233: a session shared as a link, its page and its card, in the language it was sent in.
SHARED_PATH = re.compile(r"^/shared/([A-Za-z0-9_-]{12})$")
# Where signing in may lead back to: one of a plan's pages, nothing else (D94).
NEXT_PATH = re.compile(r"/(?:p|s)/[A-Za-z0-9_-]{22,64}(?:/[A-Za-z0-9_./-]*)?|/r/[A-Za-z0-9_-]{12}")
# The cookie a signed-in device keeps (D94): a random value, nothing else.
SESSION_COOKIE = "cps_session"
POINT_COOKIE = "cps_point"  # D268: the owner's devices that point at things
LOG = logging.getLogger("cps.web")
MAX_UPLOAD = 5 * 1024 * 1024  # the same bound as a timetable read from a link
MAX_POST_UPLOAD = 4 * 3 * 1024 * 1024 + 64 * 1024  # four photos of 3 MB, and the fields
# Notes have up to eight photos (D26) and three PDFs (D95), and the fields.
MAX_NOTES_UPLOAD = 8 * 3 * 1024 * 1024 + 3 * 10 * 1024 * 1024 + 64 * 1024
MAX_DECK_TEXT = 8 * 1024 * 1024  # a deck pasted from Anki, its words and their style (D391)
# The longest request of all (AUDIT 327): room for a file that a page refuses in its own words.
MAX_REQUEST = 120 * 1024 * 1024
SWEEP_EVERY = timedelta(hours=6)
REMIND_EVERY = timedelta(minutes=1)  # how often the reminders due are sent (D38)


def asset_version(folder: Path) -> str:
    """The version of the app's own files (D106): a digest of every file under
    `static/`, so it changes whenever one does. Pages name each file under it,
    `/static/v/<version>/style.css`, and browsers keep that copy for a year: a new
    release has a new name, so it is fetched once, and the pages after the first ask
    nothing again (before, every page asked for each file again, AUDIT 67's no-cache)."""
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(folder).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


# D325: a plan's screens that say the same when asked twice while nothing changes, which a phone may show at
# once from its copy while it asks for them again (sw.js, fresh.js): the five places and the pages one goes in
# and out of. Not those that are new at every opening (a game's round, a card), that open once (What's new, a
# weekly note) or that look somewhere else as they open (Connections).
KEPT_PAGES = frozenset(
    f"{name}.html"
    for name in (
        *("plan", "courses", "community", "you", "activities"),
        *("course", "cards", "play", "trends", "show", "garden", "recap", "sky", "focus", "log", "story"),
        *("hq", "hq_page"),
        *("tasks", "todo", "tests", "tips", "methods", "method", "profile", "people", "groups", "settings"),
    )
)
# What moves on by itself on an open page, or is only a name in it: no reason to say a screen has changed.
# One at a time, each from words it begins with: a tenth of the time of all of them in one.
PASSING = tuple(
    re.compile(moving)
    for moving in (
        r'<meta name="theme-color"[^>]*>',
        r" data-looks='[^']*'",
        r' data-(?:hour|sun|sky)="[^"]*"',
        r' data-on-icon="[^"]*"',  # D427: for the icon, not for who reads the page
        r"/icon/week-\d+-[\w.]+-\w+\.svg",
        r'"now":\{[^}]*\}',
        r'id="lv\d+"',  # a constellation's glow (D403), and where its stars ask for it
        r"url\(#lv\d+\)",
        r"<span data-passing[^>]*>[^<]*</span>",
        r"dl-now dl-x\d+",
        r'class="path-line" points="[^"]*"',
    )
)
# A page that follows something being done asks for itself again when it is; nothing to keep meanwhile.
FOLLOWING = ("data-reading=", "data-looking=", "data-waiting=")


def page_name(text: str) -> str:
    """What a page says, in sixteen characters: another when it says something else (D325), or shows it with
    another release's files: a phone told that nothing had changed kept the app as it was (AUDIT 258)."""
    for moving in PASSING:
        text = moving.sub("", text)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


AHEAD_ROOM = (
    3  # requests answered at once, itself among them, over which a screen asked for ahead is not made
)

VERSIONED = re.compile(r"^/static/v/([0-9a-f]{10})/(.+)$")
YEAR_LONG = "public, max-age=31536000, immutable"

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; "
        "img-src 'self'; font-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "manifest-src 'self'; worker-src 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# The study map's page (D133) loads OpenStreetMap's tiles, and may ask the device where
# it is to centre the map (the answer never leaves the device); every other page keeps
# SECURITY_HEADERS as they are.
MAP_HEADERS = {
    "Content-Security-Policy": SECURITY_HEADERS["Content-Security-Policy"].replace(
        "img-src 'self'", f"img-src 'self' {service.MAP_TILE_HOST}"
    ),
    "Permissions-Policy": SECURITY_HEADERS["Permissions-Policy"].replace(
        "geolocation=()", "geolocation=(self)"
    ),
}

# Where a place of a focus session is heard: on an iPhone its sounds are files the page draws in its own
# memory and plays with an <audio> element (D319), and no other page plays any media. The focus page,
# before a session too, since the tap that starts one starts its sound (D320), and What's new, which has
# a window on the places (D326).
SOUND_HEADERS = {
    "Content-Security-Policy": SECURITY_HEADERS["Content-Security-Policy"] + "; media-src blob:",
}

# What a search engine may list (D361): the pages for someone without a plan, which hold nothing of a
# student. The privacy page and the terms are left out: the owner's name and address are on them.
IN_SEARCH = ("/", "/start", "/new", "/guide", *(f"/guide/{way}" for way in service.GUIDED_WAYS))
# The pages whose bar has the languages and the light (D193), beside the account's and each guide.
FRONT_PAGES = ("/", "/new", f"/{service.NEWS_YEAR}", "/guide", "/start")

OUTCOME_WORDS = {
    "done": "Done",
    "skipped": "Skipped",
    "struggled": "Hard",
}
# A lecture missed is learned or not yet (D343).
LEARN_WORDS = {
    "done": "Learned",
    "struggled": "More to do",
    "skipped": "Skipped",
}
# A self-test asks how much was recalled instead (DECISIONS.md D25).
RECALL_WORDS = {
    "forgot": "Nothing",
    "some": "Some",
    "most": "Most",
    "all": "All",
    "skipped": "Skipped",
}

FAMILIARITY = (
    (1, "New to me"),
    (2, "Seen it, shaky"),
    (3, "Know it partly"),
    (4, "Know it well"),
    (5, "Know it very well"),
)


def _script_json(data: object) -> Markup:
    """Data for a page's own script, in the page: nothing in it can end the element it sits in."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return Markup(text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"))


def _sun_colours(positions: list[float]) -> list[dict]:
    """The sky at each hour of today for the calendar (D157): the sky's first light (D76)
    for the ribbon beside the hours, gold at sunrise, blue by day, orange then violet at
    sunset, indigo at night; the accent of the moment (D78) for the line of now and its
    label, under white text at 4.8:1 or more by construction; each for light pages and for
    dark; and whether the sun is up. D78's accent alone stays between blue and purple."""

    def hexed(colour: tuple[int, int, int]) -> str:
        return "#{:02x}{:02x}{:02x}".format(*colour)

    out = []
    for position in positions:
        step = sky.step_of(position)
        out.append(
            {
                "sky_light": hexed(sky.colours(step, "light")[1]),
                "sky_dark": hexed(sky.colours(step, "dark")[1]),
                "light": hexed(sky.accent(step, "light")[0]),
                "dark": hexed(sky.accent(step, "dark")[0]),
                "up": 1 <= position <= 3,
            }
        )
    return out


# A number and the unit after it: "(1 h)" went to the next line after its 1 on a phone (D332).
UNIT = re.compile(r"(?<=\d) (?=(?:h|min)\b)")


def _tie(text: str) -> str:
    """The same words with each number kept on one line with its unit."""
    return UNIT.sub("\u00a0", text)


def _nice_date(value: str) -> str:
    """ "2027-01-25 13:45" as a person reads it: "Mon 25 Jan 2027, 13:45"."""
    try:
        moment = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return str(value)
    day = f"{service.format_day(moment.date(), 'short')} {moment.year}"
    # An exam given its day alone is kept at midnight (D309): no hour is made up for it.
    return day if moment.hour == moment.minute == 0 else f"{day}, {moment:%H:%M}"


# What a task change says once it is done, by the `saved` query parameter.
NETWORK_NOTICES = {
    "joined": "Welcome. Here is what students are sharing; follow the ones you like.",
    "profile": "Profile saved.",
    "posted": "Posted.",
    # D141: an explanation or notes others can see; what they can do with it.
    "shared": "Posted. Classmates can now tell you it's right, or suggest a fix.",
    "method": "Shared. Classmates can follow it in Focus, mark it helpful and comment on it.",
    "challenged": "Challenge sent: its week begins when they say yes.",  # D409
    "challenge_on": "The challenge is on: seven days from now.",
    "fix": "Fix sent. The author can accept it.",
    # D240: a question to a course's classmates.
    "asked": "Asked. Your classmates of this course see it; their answers come here.",
    "left": "You have left the network. Your diary is still here, visible only to you.",
    "reported": "Thank you. The report is with the owner of this service.",
    "blocked": "Blocked. Neither of you sees the other any more; undo it in People.",
    "group": "Group created. Invite your friends by their handle.",
    "invited": "Invitation sent. They choose whether to join.",
    "joined_group": "You joined the group.",
    "left_group": "You left the group.",
    "group_saved": "Saved.",
    "demo": "Welcome. This student is yours: the timetable and the classmates are made up; try anything.",
    # D343: lectures the student was not at, or was after all.
    "missed": "You learn it first, then the plan tests you on it.",
    "attended": "Back to a self-test.",
    # D392
    "class": "Your class's topics, flashcards and questions are on each course's page.",
}
# D103: Settings' rows, each its own page, in order: the plan's own settings first,
# then the account, the phone, the look, AI and the data. Each names the old page's
# anchors that lead to it now, and the setting up form's values its page shows again
# after a mistake.
SETTINGS_PARTS = ("week", "exams", "account", "phone", "look", "data")
SETTINGS_NOTICES = {
    "removed": "Removed from your plan.",
    "timetable": "Your timetable is in. Check the exams found in it.",  # D333
}
WEEK_VALUES = (
    "activities",
    "weekly_hours",
    "rest_days",
    "practice_hours",
    "day",
    "blocks_per_day",
    "block_minutes",
    "commute",
    "study_time",
    "quick_tests",
    "warm_up",
    "study_on_the_way",
)


def settings_rows(signed_in: bool) -> list[dict[str, Any]]:
    return [
        {
            "part": "week",
            "art": "week",
            "title": service.translate("Your week"),
            "line": service.translate("Study hours, days off, your day, when you are not free"),
            "anchors": ["your-week", "busy"],
        },
        {
            "part": "exams",
            "art": "paper",
            "title": service.translate("Exams and deadlines"),
            "line": service.translate("Each exam, deadlines from your learning platform, your timetable"),
            "anchors": ["deadlines", "topics", "timetable", "semester"],
        },
        {
            "part": "account",
            "art": "key",
            "title": service.translate("Your account") if signed_in else service.translate("Keep your plan"),
            "line": service.translate("E-mail, password, passkeys, recovery code")
            if signed_in
            else service.translate("Passkeys and a recovery code, to open it anywhere"),
            "anchors": ["login", "account"],
        },
        {
            "part": "phone",
            "art": "bell",
            "title": service.translate("Reminders and the app"),
            "line": service.translate("A notification before each session, the app on your home screen"),
            "anchors": ["reminders", "app"],
        },
        {
            "part": "look",
            "art": "palette",
            "title": service.translate("Language and appearance"),
            "line": service.translate("Language, light or dark, motion, glass, tips, the sidebar"),
            "anchors": ["language", "appearance", "sidebar", "tour-again"],
        },
        {
            "part": "data",
            "art": "shield",
            "title": service.translate("AI and your data"),
            "line": service.translate("AI, what is counted, a copy of your data, deleting it"),
            "anchors": ["ai", "usage"],
        },
    ]


# The notices of a change to the diary, whose entries are under Progress's "More
# detail" (D103): the fold opens to show them.
DIARY_NOTICES = frozenset({"logged", "deleted", "1", "left"})
# A class link pasted on Courses that is not one (D104).
CLASS_NOTICES = {"bad_class": "That is not a class link."}
CARD_NOTICES = {
    "card_saved": "Saved.",
    "card_deleted": "Deleted.",
    # D138: AI turned on from a card page.
    "ai": "AI is on: cards from your notes are written by Claude, then each is checked against them.",
    # D276: the class's deck.
    "class_shared": "Your cards are in the class's deck, as a classmate's.",
    "class_unshared": "Your cards are out of the class's deck.",
    "class_on": "Cards from classmates are on: theirs come into your deck.",
    "class_off": "Cards from classmates are off. Those you have stay.",
    "class_wrong": "Thank you: that card is out of your deck, and the class is told.",
}
WEEKS_MOST = 21  # characters: the weeks whose cards are practised, one Monday or two and their comma (D344)
# The four answers to a card, as its buttons say them (D29).
CARD_WORDS = {"again": "Again", "hard": "Hard", "good": "Good", "easy": "Easy"}
TASK_NOTICES = {
    "added": "Added. The plan has made room for it.",
    "finished": "Done. Its remaining sessions are free time again.",
    "reopened": "Reopened. What is left is planned again.",
    "deleted": "Deleted.",
}


@dataclass
class Config:
    """Everything the app needs from outside. `from_env` reads a deployment's."""

    store: Path = field(default_factory=lambda: Path(service.FEED_STORE))
    base_url: str | None = None  # the public address, e.g. https://example.onrender.com
    contact: str | None = None  # who to write to, shown on the privacy page
    owner: str | None = None  # D317: whose account opens the dashboard in the app; None: the contact's
    controller: str | None = None  # who runs the service and answers for its data (GDPR), named there too
    # D337: whose project students' names are asked for, as "a project at <this>"; None: not asked.
    project: str | None = None
    host: str | None = None  # who hosts the server, and where, named there too
    sweep_every: timedelta | None = SWEEP_EVERY
    remind_every: timedelta | None = REMIND_EVERY  # None: no reminders sent (tests send by hand)
    # D259: how often the server looks at its students' Moodle on its own; None: never (only when
    # a page is opened, D214). It runs where Moodle is read in the background, not in tests' apps.
    moodle_every: timedelta | None = service.MOODLE_ROUND
    push_send: Callable[..., int] | None = None  # replaces the push sender (tests)
    backup_dir: Path | None = None  # a dated copy of the store every `backup_every`, a week kept
    backup_every: timedelta = timedelta(days=1)
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    fetch: Callable[[str], bytes] = service.fetch_calendar
    # A course's public page or shared document, read for its materials (D174); None:
    # `sources.fetch_page` (tests give their own).
    fetch_page: Callable[[str], tuple[bytes, str]] | None = None
    # What a Moodle says about its sign-in (D175); None: `sources.moodle_public_config`.
    moodle_probe: Callable[[str], Any] | None = None
    # D208: Moodle's web service and a file's download; None: `sources.moodle_call`, `fetch_file`.
    moodle_call: Callable[..., Any] | None = None
    fetch_file: Callable[..., bytes] | None = None
    # D216 (AUDIT 147): whether a course is read from Moodle inside the request that asks; None
    # follows `background` (tests read inline). The demo refreshes no feeds in the background but
    # still reads Moodle in its queue (D215), which it did not.
    moodle_inline: bool | None = None
    moodle_demo: tuple[str, str] | None = None  # D216: the demo's made-up Moodle and key, said there
    background: bool = True  # refresh feeds in a thread (tests turn it off)
    # New plans per address per hour. A class on one university network shares one
    # public address: two hundred lets a whole lecture start together (D94; forty
    # turned away the 41st of a first year of fifty, AUDIT item 85).
    start_limit: tuple[int, float] = (200, 3600.0)
    # Taps and edits per plan per hour: one every three seconds the whole hour, more than a person makes.
    # Each answer to a flashcard is one, and 120 stopped a long review (AUDIT 248).
    change_limit: tuple[int, float] = (1200, 3600.0)
    # Those that cost the server or someone else more: a file, another site read, a model or an e-mail.
    work_limit: tuple[int, float] = (120, 3600.0)
    # Sign-ins (password, passkey, recovery code) per address per hour, for a class
    # behind one address; each account also locks after ten wrong passwords (D94).
    signin_limit: tuple[int, float] = (120, 3600.0)
    admin_token: str | None = None  # the owner's review page, /admin/<token> (D20); none, no page
    # The public demo (D31): makes a fresh made-up student and returns their plan's
    # token; set, the home page offers it and every page says it is a demo.
    demo: Callable[[str], str] | None = None  # the year asked for ("1", "2"), a new student's token
    # E-mail accounts (D94): a student makes one before the plan, and the plan opens
    # only for it. Off, plans are opened by their address alone (D35), as in the
    # tests' own apps; `cps web` and `cps demo` turn it on (CPS_ACCOUNTS=off does not).
    accounts: bool = False
    # New accounts per address per hour, for the same lecture on one network (AUDIT 85).
    signup_limit: tuple[int, float] = (200, 3600.0)
    mailer: Callable[[Any], None] | None = None  # sends a `cps.mail.Message`; None: nothing is sent
    show_mail: bool = False  # `cps demo` only: an e-mail it cannot send is shown on screen
    mail_provider: str | None = None  # who sends the e-mail, named on the privacy page

    @classmethod
    def from_env(cls) -> Config:
        return cls(
            store=Path(os.environ.get("CPS_DB") or service.FEED_STORE),
            # Render sets RENDER_EXTERNAL_URL to the service's public address.
            base_url=os.environ.get("CPS_BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or None,
            contact=os.environ.get("CPS_CONTACT") or None,
            owner=os.environ.get("CPS_OWNER") or None,
            controller=os.environ.get("CPS_CONTROLLER") or None,
            project=os.environ.get("CPS_PROJECT") or None,
            host=os.environ.get("CPS_HOST") or None,
            backup_dir=Path(os.environ["CPS_BACKUP_DIR"]) if os.environ.get("CPS_BACKUP_DIR") else None,
            admin_token=os.environ.get("CPS_ADMIN_TOKEN") or None,
            accounts=(os.environ.get("CPS_ACCOUNTS") or "on").strip().lower() != "off",
            mailer=service.mailer_from_env(),
            mail_provider=os.environ.get("CPS_MAIL_PROVIDER") or None,
        )


class TimetableTooLarge(service.InvalidInput):
    """A timetable's file over `MAX_UPLOAD`."""


def refusal(error: service.ServiceError) -> int:
    """The answer's status when a timetable could not be taken."""
    return 413 if isinstance(error, TimetableTooLarge) else 400


def _viewport(size: str | None) -> str:
    """How a phone is to show a page at a size of text and icons (D329). At any but the standard one there
    is no `width`: the page is then as wide as the screen divided by the scale, so nothing runs off it,
    and what is laid out for a larger or a smaller phone is what is shown."""
    scale = service.SIZES.get(size or "standard", 1.0)
    return ("width=device-width, initial-scale=1" if scale == 1 else f"initial-scale={scale}") + (
        ", viewport-fit=cover"
    )


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()
    store = config.store
    feeds = service.Refresher(store, background=config.background, clock=config.clock, fetch=config.fetch)
    starts = Limiter(*config.start_limit)
    changes = Limiter(*config.change_limit)
    undo = Undo()  # D412: the last change by hand on a calendar
    drops = Undo()  # D417: the focus session thrown away last, with its entry in the diary
    weeks = Undo(WEEK_KEPT)  # D414: the plan as it was before the student began to set their week
    works = Limiter(*config.work_limit)
    errors_in = Limiter(10, 60.0)  # browser errors per address and minute (D43)
    asks = Limiter(60, 60.0)  # a phone's shield asking whether a session runs, per address (D321)
    signins = Limiter(*config.signin_limit)
    signups = Limiter(*config.signup_limit)
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.globals["outcome_words"] = OUTCOME_WORDS
    templates.env.globals["recall_words"] = RECALL_WORDS
    templates.env.globals["learn_words"] = LEARN_WORDS
    templates.env.globals["charts"] = charts
    templates.env.globals["usd"] = service.usd  # D312
    templates.env.globals["familiarity"] = FAMILIARITY
    # Lucide's icons, drawn inline (D139): `lucide(name)`, and each picture's icon.
    templates.env.globals["lucide"] = icons.icon
    templates.env.globals.update(day_sky=icons.DAY_SKY, day_signs=icons.DAY_SIGNS)  # D405
    templates.env.globals["sizes"] = service.SIZES  # of text and icons, on a phone (D329)
    templates.env.globals["viewport"] = _viewport
    templates.env.globals["neuron"] = firing.neuron  # an answer lit as much as was recalled (D306)
    templates.env.globals["emblems"] = emblems  # a league's body, a level's stars, a memory's (D403)
    templates.env.globals["monthsky"] = monthsky  # the gold card of a month (D425)
    templates.env.globals["league_ladder"] = service.league_ladder
    templates.env.globals["place_icon"] = icons.place
    templates.env.globals["APP"] = service.APP_NAME  # the app's name, never translated (D235)
    templates.env.globals["other_course"] = forms.OTHER_COURSE  # the sheet's "Other…" (D159)
    templates.env.globals["task_choices"] = service.task_choices  # a task's repetition and reminder (D304)
    templates.env.globals["busy_groups"] = service.busy_groups  # Settings' busy times (D173)
    templates.env.globals["busy_quick"] = service.quick_busy_view()
    templates.env.globals["tip_cover"] = covers.cover  # each tip's cover (D164)
    templates.env.globals["tip_picture"] = pairs.picture  # and its two drawings, in the stories (D404)
    templates.env.globals["art_icons"] = icons.ART
    templates.env.globals["tile_icon"] = icons.tile
    templates.env.globals["material_icons"] = icons.MATERIAL  # a course's materials (D174)
    templates.env.globals["face_address"] = faces.address  # a student's avatar, a picture (D403)
    # D153: an id no other element of the page has, for what a page draws more than once.
    ids = itertools.count(1)
    templates.env.globals["fresh_id"] = lambda prefix: f"{prefix}{next(ids)}"
    templates.env.filters["nice_date"] = _nice_date
    templates.env.filters["translate_day"] = lambda day: service.translate(str(day))  # "Mon" (D173)
    templates.env.filters["hours"] = service.format_number
    templates.env.filters["tie"] = _tie
    templates.env.globals["_"] = _said
    templates.env.globals["_n"] = _said_of
    templates.env.globals["day_word"] = service.day_word
    templates.env.globals["year_words"] = service.year_words
    templates.env.globals["_h"] = _html
    templates.env.globals["painted"] = sky.painted  # the sky a page wears (D325)
    templates.env.globals["lang"] = service.current_language
    templates.env.globals["languages"] = service.LANGUAGES
    templates.env.globals["front_languages"] = service.FRONT_LANGUAGES  # D193
    templates.env.globals["feedback_kinds"] = service.FEEDBACK_KINDS  # D244: the sheet of every page
    templates.env.globals["demo"] = config.demo is not None
    templates.env.globals["accounts"] = config.accounts
    templates.env.globals["password_min"] = service.PASSWORD_MIN
    templates.env.globals["unsaved_days"] = service.UNSAVED_LIFE.days  # D357
    templates.env.globals["password_max"] = service.PASSWORD_MAX
    templates.env.filters["linkify"] = _linkify
    templates.env.filters["maths"] = _maths
    templates.env.globals["post_limits"] = service.social.LIMITS  # D373
    templates.env.globals["spark_most"] = service.SPARK_SAY_MOST  # D374
    templates.env.filters["maths_inline"] = _maths_inline
    templates.env.globals["name_parts"] = service.talk.parts  # D409: a text, cut where it names somebody
    templates.env.globals["with_most"] = service.talk.WITH_MOST

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        stop = threading.Event()
        if config.sweep_every is not None:
            period = config.sweep_every.total_seconds()

            def sweep() -> None:
                try:  # AUDIT 277: what an earlier release read of the class's marks goes, once
                    service.forget_class_lists(store)
                except Exception:
                    LOG.exception("lists of a class not looked for")
                try:  # AUDIT 279: the words it read without their joined letters, whole again
                    service.mend_texts(store)
                except Exception:
                    LOG.exception("texts read without their joined letters not mended")
                try:  # D345, D346: what the files read before now tell the games
                    service.mark_texts(store)
                except Exception:
                    LOG.exception("texts read before not told to the games")
                try:  # D360: which of them are whole as they are, for questions to be written from them
                    service.sign_texts(store)
                except Exception:
                    LOG.exception("texts read before not signed")
                while not stop.is_set():
                    try:
                        gone = service.sweep_subscriptions(store, config.clock())
                        if gone:
                            LOG.info("deleted %d expired subscriptions", gone)
                    except Exception:  # a failed sweep must not stop the next one
                        LOG.exception("sweep failed")
                    stop.wait(period)

            threading.Thread(target=sweep, name="cps-sweep", daemon=True).start()
        if config.remind_every is not None:
            remind = config.remind_every.total_seconds()

            def reminders() -> None:
                # The first round one period after start, not during it: the app and
                # whatever opens the store at start (a test, a backup) do not race.
                while not stop.wait(remind):
                    try:
                        service.send_due_reminders(store, config.clock(), **push_options())
                    except Exception:  # a failed round must not stop the next one
                        LOG.exception("reminders failed")

            threading.Thread(target=reminders, name="cps-reminders", daemon=True).start()
        if config.moodle_every is not None and not read_inline:
            look_every = config.moodle_every.total_seconds()

            def moodle_rounds() -> None:
                # D259: the first look one period after start, like the reminders' first round.
                while not stop.wait(look_every):
                    try:
                        moodle_round()
                    except Exception:  # a failed look must not stop the next one
                        LOG.exception("the look at Moodle failed")

            threading.Thread(target=moodle_rounds, name="cps-moodle-look", daemon=True).start()
        if config.backup_dir is not None:
            directory, every = config.backup_dir, config.backup_every.total_seconds()

            def backup() -> None:
                # In the server's own process: a host's scheduled job may not see
                # the server's disk. One copy at start, then one per period.
                while not stop.is_set():
                    try:
                        service.backup_subscriptions(store, directory, config.clock())
                    except Exception:
                        LOG.exception("backup failed")
                    stop.wait(every)

            threading.Thread(target=backup, name="cps-backup", daemon=True).start()
        yield
        stop.set()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    # D279: the stylesheet sent without its comments and spare spaces, made once when the app
    # starts; before the folder's mount, so this is what is sent. Rejected: the icons as one
    # file of symbols, measured to save 1.4 KB of a compressed Today, which compression mostly
    # did already (the repeated icons), for a reference the browser resolves on every page.
    style_sent = assets.minify_css((HERE / "static" / "style.css").read_text(encoding="utf-8"))
    # Its tag, as the folder's files have, so a browser asking again is told it is unchanged (AUDIT 67).
    style_tag = '"' + hashlib.sha256(style_sent.encode()).hexdigest()[:16] + '"'

    @app.get("/static/style.css", include_in_schema=False)
    def style_css(request: Request) -> Response:
        if request.headers.get("if-none-match") == style_tag:
            return Response(status_code=304, headers={"ETag": style_tag})
        return Response(style_sent, media_type="text/css; charset=utf-8", headers={"ETag": style_tag})

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    version = asset_version(HERE / "static")
    templates.env.globals["asset"] = lambda name: f"/static/v/{version}/{name}"
    math_font = (
        f'<link rel="preload" href="/static/v/{version}/fonts/latinmodern-math.woff2" as="font" '
        'type="font/woff2" crossorigin>'
    ).encode()
    templates.env.globals["moodle_words"] = service.moodle_export_words  # AUDIT 138

    answering = 0  # requests being answered now

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable) -> Response:
        with service.connections_kept():  # D325
            return await answered(request, call_next)

    app.add_middleware(Bounded, files=MAX_REQUEST, words=MAX_DECK_TEXT, unsaid=MAX_UPLOAD)

    async def answered(request: Request, call_next: Callable) -> Response:
        began = time.perf_counter()
        # A file named under a version (D106) is the file itself; under this release's
        # version it may be kept for a year, under an older one (a page kept offline)
        # it is today's file, asked about again as any other.
        lasting = False
        if found_version := VERSIONED.match(request.scope["path"]):
            lasting = found_version.group(1) == version
            request.scope["path"] = "/static/" + found_version.group(2)
        # The language (D10): a plan's own, else a `lang` asked for in the address,
        # else the browser's. No cookie. The front page and the account's pages speak
        # Spanish too (D193); the app's other pages, its three languages.
        lang = None
        if not request.url.path.startswith("/static/"):
            found = PLAN_PATH.match(request.url.path)
            if found:
                lang = service.plan_language(store, found.group(1))
            elif shared := SHARED_PATH.match(request.url.path):
                lang = service.shared_language(store, shared.group(1), config.clock())
        front = request.url.path == "/" or request.url.path.startswith("/account/")
        chosen = service.activate_language(
            service.pick_language(
                lang,
                request.query_params.get("lang"),
                request.headers.get("accept-language"),
                front=front,
            )
        )
        nonlocal answering
        ahead = request.headers.get("x-ahead")
        answering += 1
        try:
            if request.method == "POST" and not _same_origin(request):
                response: Response = HTMLResponse("Refused: this form was sent from another site.", 403)
            elif ahead == "1" and answering > AHEAD_ROOM:
                response = Response(
                    status_code=503
                )  # D325: a screen nobody waits for gives way to those one does
            elif (refused := gate(request)) is not None:
                response = refused
            else:
                response = await call_next(request)
        except Exception as error:  # a defect: counted in the owner's log (D43), a page for the student
            response = server_error(request, error)
        finally:
            answering -= 1
            service.deactivate_language(chosen)
        if ahead != "1":  # not opened by anyone yet
            counted(request, response)
        cookie = request.cookies.get(SESSION_COOKIE)
        if cookie and getattr(request.state, "renew", False) and "set-cookie" not in response.headers:
            keep_signed_in(response, request, cookie)  # used today: kept for SESSION_LIFE more
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if lasting and response.status_code == 200:
            response.headers["Cache-Control"] = YEAR_LONG
        elif request.scope["path"].startswith("/static/"):
            # The app's own files under their plain names may be kept, but asked about
            # again on every use (a 304 when nothing changed): without this, a browser
            # guessed how long its copy was good, and an update showed only once that
            # guess ran out (AUDIT 67). The pages name them under a version (D106).
            response.headers.setdefault("Cache-Control", "no-cache")
        else:
            response.headers.setdefault("Cache-Control", "no-store")
            if response.status_code != 200 or not in_search(request):
                response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        route = request.scope.get("route")
        LOG.info(
            "%s %s %d %.0fms",
            request.method,
            "/static" if request.url.path.startswith("/static/") else getattr(route, "path", "(no route)"),
            response.status_code,
            (time.perf_counter() - began) * 1000,
        )
        return response

    # ---------------------------------------------------------------- helpers

    def in_search(request: Request) -> bool:
        """D361: whether a search engine may list this page as it is asked for: on the app's own public
        address, not on a demo or a computer at home; as a stranger reads it, with no class's code in its
        address and nobody signed in. Every other page says not to."""
        return (
            config.base_url is not None
            and config.demo is None
            and request.method in ("GET", "HEAD")
            and request.url.path in IN_SEARCH
            and set(request.query_params) <= {"lang", "theme"}
            and SESSION_COOKIE not in request.cookies
        )

    def in_each_language(path: str) -> dict[str, str]:
        """D361: a page's address in each language; the plain one is English, which is what a robot, naming
        no language, is given."""
        here = f"{(config.base_url or '').rstrip('/')}{path}"
        return {code: here if code == "en" else f"{here}?lang={code}" for code in service.LANGUAGES}

    def run_steps(token: str, state: Mapping[str, Any]) -> list[dict[str, str]]:
        """The first run's steps (D107, D309), each with its address (D378), for its progress and its menu."""
        words = service.translate
        found = [
            ("week", words("Your week"), f"/p/{token}/timetable"),
            ("exams", words("Your exams"), f"/p/{token}/settings?new=1"),
            ("plan", words("Your plan"), f"/p/{token}/start/plan"),
            ("moodle", words("Moodle"), f"/p/{token}/start/moodle"),
            ("class", words("Your class"), f"/p/{token}/start/class"),
        ]
        out = {"week"} if state.get("typed") else set()
        out.add("moodle" if state.get("class") else "class")  # D419
        return [{"key": k, "name": n, "href": h} for k, n, h in found if k not in out]

    def page(request: Request, name: str, status: int = 200, **context: Any) -> HTMLResponse:
        token = context.get("token")
        if status == 200 and in_search(request):
            context["found_at"] = in_each_language(request.url.path)
        context.setdefault("can_point", can_point(request))  # D268
        if token:
            context.setdefault("dashboard", dashboard_for(request, token))  # D317: the way in, the owner's
            context.setdefault("unsaved", unsaved_here(request, token))  # D357
            # D422: a course's file opens over the page; one with none to open does not carry what opens them.
            files_here: list[str] = []

            def file_here(file: str) -> Markup:
                if not file:
                    return Markup("")
                files_here.append(file)
                return Markup(' data-file="/p/{}/file/{}"').format(token, file)

            context.update(file_here=file_here, files_here=files_here)
        subscription = None
        if not token:
            # The front page and the account's pages (D193): Spanish among their languages,
            # and light or dark as the top bar's switch asked, carried in the address.
            path = request.url.path
            front = path in FRONT_PAGES or path.startswith(("/account/", "/guide/"))
            context.setdefault("front", front)
            if context["front"]:
                mode = request.query_params.get("theme")
                context.setdefault("theme", mode if mode in ("light", "dark") else "auto")
                # What a chat app shows beside these addresses (AUDIT 308): a whole address, as it asks.
                here = base(request)
                context.setdefault("here", here)
                shown = f"{here}/static/landing/{service.current_language()}/link.jpg"
                context.setdefault("link_picture", shown)
        if token and any(
            key not in context
            for key in ("sheet_courses", "theme", "motion", "glass", "palette", "size", "icon_colours")
        ):
            # Every page of a plan carries the new-task sheet, which suggests courses,
            # and the plan's appearance (D21), motion (D30) and glass (D93).
            subscription = service.load_subscription(store, token)
            names = service.course_names(subscription) if subscription else []
            context["sheet_courses"] = names  # the sheet's own: a page's `courses` may be records (AUDIT 344)
            context.setdefault("courses", names)
            context.setdefault("theme", service.theme_of(subscription))
            context.setdefault("motion", service.motion_of(subscription))
            context.setdefault("glass", service.glass_of(subscription))
            context.setdefault("size", service.size_of(subscription))  # of text and icons, on a phone (D329)
            # A theme for light, one for dark, and an accent (D156).
            context.setdefault("palette", service.palette_of(subscription))
            context.setdefault("icon_colours", service.icon_colours(subscription))  # and the icon's (D339)
            context.setdefault("on_icon", service.icon_number(subscription, config.clock()))  # and its number
            # D198: until when a focus session runs, for the extension that blocks distractions.
            context.setdefault("focus_until", service.focus_until(subscription, config.clock()))
            # The ring around the bar's Focus while one runs (D331).
            context.setdefault("focus_now", service.focus_now(subscription, config.clock()))
        if token and "sky" not in context:
            # The sky of the hour and the garden of the streak behind the page (D73).
            # Decoration: if working it out fails, the page shows without it.
            try:
                subscription = subscription or service.load_subscription(store, token)
                context.update(service.look_of(store, subscription, config.clock()))
                context["sun"] = sky.step_of(context["daylight"])  # the sky's colours (D76)
            except Exception:
                LOG.exception("could not work out the page's sky")
        if token and "tour" not in context:
            # Spark's tour of Today once after setting up (D77, D97), and of each section the
            # first time it is opened (D141); worked out before the section's line below
            # records the visit.
            subscription = subscription or service.load_subscription(store, token)
            context["tour"] = service.tour_for(
                subscription,
                context.get("tab"),
                setup=bool(context.get("setup")),
                new=bool(context.get("new")),
            )
        if token and "sidebar" not in context and not (context.get("setup") or context.get("new")):
            # The laptop's sidebar (D136): the month, the sections, the courses. Shown
            # by the style sheet from 1100px; if working it out fails, the page shows
            # without it.
            try:
                subscription = subscription or service.load_subscription(store, token)
                if subscription is not None:
                    context["sidebar"] = service.sidebar_view(store, subscription, config.clock())
                    # What Community has to say, on its tab (D331).
                    context.setdefault(
                        "community_new", service.community_count(store, subscription, config.clock())
                    )
            except Exception:
                LOG.exception("could not work out the sidebar")
        if (
            token
            and "cheer" not in context
            and (context.get("tab") in ("today", "progress") or name in ("you.html", "cards_review.html"))
        ):
            # D267: a badge earned since the last look, announced once by a moment of its own.
            try:
                subscription = subscription or service.load_subscription(store, token)
                if subscription is not None:
                    cheer, changed = service.achievement_cheer(store, subscription, config.clock())
                    if changed is not None and not (cheer and unseen(request)):
                        service.update_subscription(
                            store,
                            token,
                            lambda s: replace(
                                s, options={**s.options, "cheered": changed.options["cheered"]}
                            ),
                        )
                    context["cheer"] = cheer
                    if changed is not None and "shelf" in context:
                        context["shelf"] = service.badge_shelf(changed)  # D403: with what is announced now
                    if cheer:
                        context["tour"] = None  # one moment at a time: Spark's tour waits for the next page
            except Exception:
                LOG.exception("could not work out the badges to announce")
        if token and "run" not in context:
            # A new student's first run (D107): its steps' bar, Spark's line on Today.
            subscription = subscription or service.load_subscription(store, token)
            state = service.first_run(subscription) if subscription is not None else None
            context["run"] = state is not None
            context["with_class"] = bool(state and state.get("class"))
            # D378: each step with its address; none for the week of who typed their exams (D357).
            context["run_steps"] = run_steps(token, state) if state else []
        if token and "hint" not in context and not (context.get("setup") or context.get("new")):
            # A section's first visit (D97): remembered as the page goes out, so its
            # tour (D141) shows once. Its line is no longer drawn (D152).
            subscription = subscription or service.load_subscription(store, token)
            tab = context.get("tab")
            joined = tab == "community" and service.profile_of(store, token) is not None
            context["hint"] = service.section_hint(subscription, tab, joined=joined)
            if context["hint"] and not unseen(request):
                seen = str(context.get("tab"))
                with contextlib.suppress(service.Conflict):
                    service.update_subscription(store, token, lambda current: service.see_tour(current, seen))
        # The icon to install: its colour on this page's side, and what its files end in (D339).
        dark = context.get("theme") == "dark"
        context["icon_colour"] = (context.get("icon_colours") or ("", ""))[dark]
        context["icon_end"] = icon.tail(context["icon_colour"], dark)
        # What the phone paints behind the clock (D315): the top of the sky the page has, or its theme's.
        context.setdefault(
            "tops", sky.tops(context["sun"] if context.get("sky") else None, context.get("palette"))
        )
        if context.get("theme") == "surprise":  # D338: what the device may draw from
            looks = sky.looks(context["sun"] if context.get("sky") else None)
            accents = [name for name, _word in service.ACCENTS]
            context["looks"] = {
                **looks, "accents": accents, "same": sorted(service.OWN_ACCENT), "own": service.THEME_COLOUR,
            }  # fmt: skip
        response = templates.TemplateResponse(request, name, context, status_code=status)
        with_formulas(response)
        once = any(
            context.get(key) for key in ("cheer", "hint", "setup", "new", "live", "news_here", "waits")
        )
        if token and name in KEPT_PAGES and status == 200 and not request.url.query and not once:
            return kept(request, response)
        if context.get("news_here") and not unseen(request):
            response.headers["X-Changed"] = "1"  # the tab's number is gone from every screen (sw.js)
        return response

    def with_formulas(response: HTMLResponse) -> None:
        """A page with a formula asks for the mathematics font as it starts to arrive: found only once the
        style sheet was read, it came after the first questions, drawn meanwhile in the phone's own
        (AUDIT 256)."""
        body = bytes(response.body)
        sheet = b'<link rel="stylesheet"'
        if b"<math" in body and sheet in body:
            response.body = body.replace(sheet, math_font + b"\n" + sheet, 1)
            response.headers["content-length"] = str(len(response.body))

    def unseen(request: Request) -> bool:
        """Whether the page asked for goes to the phone's copies and not before anyone's eyes (D325): asked
        ahead of a tap, or again behind the copy shown. What is shown once is then not counted as shown, and
        the page is not kept, so that opening it asks for it for good."""
        return "x-ahead" in request.headers or "x-renew" in request.headers

    def kept(request: Request, response: HTMLResponse) -> HTMLResponse:
        """A screen the phone may keep, under its name (`X-Page`); nothing at all to a phone that asks again
        and has the same (`X-Renew`)."""
        text = bytes(response.body).decode()
        if any(mark in text for mark in FOLLOWING):
            return response
        name = page_name(text)
        if request.headers.get("x-renew") == name:
            return HTMLResponse(status_code=204, headers={"X-Page": name})
        named = text.replace("<html ", f'<html data-page="{name}" ', 1)
        # Of which release: its first answer drops the phone's copies of the last one, all together (sw.js).
        return HTMLResponse(named, headers={"X-Page": name, "X-Release": version})

    def base(request: Request) -> str:
        return (config.base_url or str(request.base_url)).rstrip("/")

    def server_error(request: Request, error: Exception) -> Response:
        """An error nothing expected: kept in the owner's error log (D43) by where it
        happened (the route, never the address), its kind, its message and the last
        lines of code it went through, then a page that says so."""
        route = getattr(request.scope.get("route"), "path", "") or service.page_of(request.url.path)
        frames = traceback.extract_tb(error.__traceback__)[-6:]
        detail = "\n".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in frames)
        try:
            service.record_error(
                store,
                source="server",
                route=route,
                kind=type(error).__name__,
                message=str(error),
                detail=detail,
                now=config.clock(),
            )
        except Exception:  # the log itself failing must not hide the page
            LOG.exception("could not record an error")
        LOG.error("%s %s: %s", request.method, route, type(error).__name__)
        found = PLAN_PATH.match(request.url.path)
        token = found.group(1) if found and service.load_subscription(store, found.group(1)) else None
        return templates.TemplateResponse(
            request,
            "message.html",
            {
                "title": service.translate("Something went wrong"),
                "message": service.translate(
                    "This is a mistake in the app, not yours. It has been noted for the person who "
                    "makes it; please try again in a moment."
                ),
                "token": token,
                "theme": "auto",
                "tops": sky.tops(None),
                "motion": "full",
                "courses": [],
            },
            status_code=500,
        )

    def load(token: str) -> service.Subscription | None:
        return service.load_subscription(store, token)

    def brought(step: str, way: str = "", why: str = "") -> None:
        """D353: a step of the first minutes that went well, or why it did not, counted for the owner."""
        service.count_brought(store, step, way, why, config.clock())

    def noted(
        subscription: service.Subscription, change: Callable[[service.Subscription], service.Subscription]
    ) -> service.Subscription:
        """The plan with something written as a page opens. When other changes keep winning the race
        (the same page on two devices, AUDIT 223), the page opens without it: the next one writes it,
        or the other device just has."""
        try:
            return service.update_subscription(store, subscription.token, change) or subscription
        except service.Conflict:
            return load(subscription.token) or subscription

    def settle_league(subscription: service.Subscription, now: datetime) -> service.Subscription:
        """The league's weeks ended since the student last looked, settled (D189): written
        only when one has ended, so most visits write nothing."""
        if not service.league_due(subscription, now):
            return subscription
        return noted(subscription, lambda s: service.settle_league(store, s, now))

    # -- what a student uses, counted with their yes (D96) -----------------------

    def counted(request: Request, response: Response) -> None:
        """One more use of the part of the app this request was, if its plan said
        yes (D96). Only a page or a form that went through (2xx, or a redirect after
        a form), only by the part's name; a failure here never touches the page."""
        found = PLAN_PATH.match(request.url.path)
        if found is None or not (200 <= response.status_code < 400):
            return
        if request.method == "GET" and response.status_code != 200:
            return
        token = found.group(1)
        if request.url.path.startswith("/s/"):
            part = "report" if request.method == "POST" else None
        else:
            part = service.usage_part(request.method, request.url.path[len("/p/") + len(token) :])
        if part is None:
            return
        try:
            service.count_use(store, token, part, config.clock())
        except Exception:
            LOG.exception("could not count a use")

    # -- e-mail accounts (D94) ---------------------------------------------------

    def signed(request: Request) -> service.Account | None:
        """The account this browser is signed in to, looked up once a request."""
        if not hasattr(request.state, "signed"):
            cookie = request.cookies.get(SESSION_COOKIE, "")
            found = service.signed_in(store, cookie, config.clock()) if cookie else None
            request.state.signed = found[0] if found else None
            request.state.renew = bool(found and found[1])
        return request.state.signed

    def unsaved_here(request: Request, token: str) -> dict | None:
        """D357: what a plan its student has not saved yet says of itself; None for any other."""
        return service.unsaved_view(store, signed(request), token) if config.accounts else None

    def came(request: Request, way: str) -> None:
        """D357: one more opening of a page that comes before a plan, counted for the owner with nothing
        of whose it was. A browser that goes to a page says so (Sec-Fetch-Mode); a chat reading a link for
        its preview, a robot and this server's own checks do not; nor is whoever has a plan counted."""
        going = request.headers.get("sec-fetch-mode") == "navigate"
        ahead = "prefetch" in (request.headers.get("sec-purpose") or request.headers.get("purpose") or "")
        if going and not ahead and (not config.accounts or signed(request) is None):
            brought("page", way)

    def gate(request: Request) -> Response | None:
        """A plan that belongs to an account opens only for that account: any other
        visitor, with its address or without, is asked to sign in. Its manifest is
        let through (a browser fetches it without cookies), and the calendar feed is
        not a plan's page: a calendar app reads it by its own secret link."""
        found = PLAN_PATH.match(request.url.path)
        if found is None or request.url.path.endswith("/manifest.webmanifest"):
            return None
        owner = service.plan_owner(store, found.group(1))
        if owner is None:
            return None
        account = signed(request)
        if account is not None and account.id == owner:
            return None
        held = service.account_of(store, owner)
        why = "&unsaved=1" if held is not None and held.guest else ""  # D357: no password opens it
        return RedirectResponse(f"/account/signin?next={quote(request.url.path)}{why}", 303)

    def keep_signed_in(response: Response, request: Request, value: str) -> Response:
        response.set_cookie(
            SESSION_COOKIE,
            value,
            max_age=int(service.SESSION_LIFE.total_seconds()),
            path="/",
            secure=base(request).startswith("https://"),
            httponly=True,
            samesite="lax",
        )
        return response

    def plan_signed_in(answer: Response, request: Request, token: str, owner: str) -> None:
        """A passkey or the recovery code opened a plan of an account: this browser is
        signed in to that account, a session it had before ending first."""
        if previous := request.cookies.get(SESSION_COOKIE):
            service.sign_out(store, previous)
        value = service.plan_for_session(store, token, owner, config.clock(), _device(request))
        keep_signed_in(answer, request, value)

    def signed_in_to(request: Request, account: service.Account, go: str) -> Response:
        """Sign this browser in to the account, and go on to `go`; a session it had
        before (another account's, or this one's) ends first."""
        if previous := request.cookies.get(SESSION_COOKIE):
            service.sign_out(store, previous)
        value = service.open_session(store, account, config.clock(), _device(request))
        return keep_signed_in(RedirectResponse(go, 303), request, value)

    def where_next(account: service.Account, wanted: str = "") -> str:
        if wanted and NEXT_PATH.fullmatch(wanted) and account.token:
            if wanted.startswith("/r/") and load(account.token) is not None:
                return f"/p/{account.token}/room/{wanted.split('/')[2]}"  # D418: the room, with their plan
            if wanted.split("/")[2] == account.token:
                return wanted
        if account.token and load(account.token) is not None:
            return f"/p/{account.token}/open"
        return "/start"

    def send_mail(message: Any) -> str:
        """Hand an e-mail to the mailer: "sent", or "shown" (the demo shows it on
        screen), or "none" (this server sends no e-mail). A failure is kept in the
        owner's error log (D43); the student is told it was sent, as it may still be."""
        mailer = config.mailer
        if mailer is None:
            return "shown" if config.show_mail else "none"

        def deliver() -> None:
            try:
                mailer(message)
            except Exception as error:
                LOG.warning("an e-mail was not sent: %s", type(error).__name__)
                with contextlib.suppress(Exception):
                    service.record_error(
                        store,
                        source="server",
                        route="mail",
                        kind=type(error).__name__,
                        message=str(error)[:300],
                        detail="",
                        now=config.clock(),
                    )

        if config.background:
            threading.Thread(target=deliver, name="cps-mail", daemon=True).start()
        else:
            deliver()
        return "sent"

    def push_options() -> dict[str, Any]:
        """Who the pushes say they are from, and how they are sent (D38)."""
        options: dict[str, Any] = {"contact": config.contact, "base_url": config.base_url}
        if config.push_send is not None:
            options["send"] = config.push_send
        return options

    def missing(request: Request) -> HTMLResponse:
        return page(
            request,
            "message.html",
            404,
            title=service.translate("Not found"),
            message=service.translate(
                "This demo starts again from scratch when it restarts, and this student was in the "
                "one before. Start a new one: it takes a few seconds."
            )
            if config.demo
            else service.translate(
                "This address is not, or no longer, a study plan. Plans are deleted 12 months "
                "after they were last opened, or when their owner deletes them. If you lost your "
                "plan's address, sign in from the home page with your passkey or recovery code."
            ),
        )

    def too_many(request: Request) -> HTMLResponse:
        return page(
            request,
            "message.html",
            429,
            title=service.translate("Slow down"),
            message=service.translate("Too many requests; try later."),
        )

    def client(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    # ---------------------------------------------------------------- pages

    @app.get("/robots.txt")
    def robots(request: Request) -> Response:
        """D361: nothing is shut to a robot here: a page shut in this file can still be listed from a link
        to it, and its own line asking not to be would never be read."""
        if config.base_url is None or config.demo is not None:
            return missing(request)
        said = f"User-agent: *\nDisallow:\n\nSitemap: {base(request)}/sitemap.xml\n"
        return PlainTextResponse(said, headers={"X-Robots-Tag": "noindex"})

    @app.get("/sitemap.xml")
    def sitemap(request: Request) -> Response:
        """D361: the pages to list, in each language: the front page has no link to the others."""
        if config.base_url is None or config.demo is not None:
            return missing(request)
        found = "".join(
            f"<url><loc>{escape(address)}</loc></url>\n"
            for path in IN_SEARCH
            for address in in_each_language(path).values()
        )
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{found}</urlset>\n'
        )
        return Response(body, media_type="application/xml", headers={"X-Robots-Tag": "noindex"})

    @app.get("/health")
    def health() -> Response:
        """Up, and its data readable: Docker's check and an uptime monitor read this (AUDIT 88)."""
        if not service.store_healthy(store):
            return Response("store unavailable\n", status_code=503, media_type="text/plain")
        return Response("ok\n", media_type="text/plain")

    @app.post("/demo")
    async def demo_start(request: Request) -> Response:
        """The public demo (D31): a fresh made-up student, with the semester so far,
        for whoever presses Start; their own address, like any plan's. In the first
        year or the second, as the button pressed says (D182)."""
        if config.demo is None:
            return missing(request)
        if not starts.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        year = str(form.get("year") or "")
        token = await run_in_threadpool(config.demo, year if year in ("1", "2") else "2")
        service.log_event(store, token, "created", "demo")
        if (mode := str(form.get("theme") or "")) in ("light", "dark"):
            # The mode chosen on the front page (D193) is the demo student's appearance.
            service.update_subscription(store, token, lambda current: service.set_theme(current, mode))
        return RedirectResponse(f"/p/{token}/open?saved=demo", 303)

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, made: int = 0) -> Response:
        account = signed(request) if config.accounts else None
        if account is not None and account.token and load(account.token) is not None:
            return RedirectResponse(f"/p/{account.token}/open", 303)  # signed in: straight in (D102)
        came(request, "front")
        # A class link opened with no plan yet (D104) sends its code here, to be
        # carried to the plan's first run (D107).
        code = service.class_code(request.query_params.get("class"))
        answer = page(
            request,
            "home.html",
            tz="Europe/Paris",
            account=account,
            made=made,
            class_code=code,
            landing=service.landing_view(),
            palette=dict(service.FRONT_LOOK),
            **start_choices(),
        )
        answer.headers.update(SOUND_HEADERS)  # D366: a place of a focus session is heard here too
        return answer

    def start_choices() -> dict[str, Any]:
        """D309: the half-days to tap, and what the front page's neuron says at each tap. D357: the rows to
        type exams in."""
        return {
            "halves": service.half_days_view(),
            "firing": service.firing_says(),
            "exam_rows": forms.TYPED_EXAMS,
            # From tomorrow by this server's clock; the plan says what is wrong with a day it cannot take.
            "exams_from": (config.clock().date() + timedelta(days=1)).isoformat(),
        }

    def begin(request: Request, status: int = 200, **context: Any) -> HTMLResponse:
        """D357: the first question alone, before any account: the exams, or where the timetable is."""
        code = str(context.setdefault("class_code", service.class_code(request.query_params.get("class"))))
        if code and "typed" not in context:  # the class's courses wait for their day alone (D309)
            shared = service.class_page_view(store, code)
            courses = shared["courses"] if shared else []
            context["typed"] = [{"name": c["course"], "exam": "", "suggested": True} for c in courses]
        context = {"tz": "Europe/Paris", "palette": dict(service.FRONT_LOOK), **start_choices(), **context}
        account = signed(request) if config.accounts else None
        if account is not None and account.guest:
            account = None  # their plan was deleted from this very browser: as a newcomer
        return page(request, "start.html", status, account=account, **context)

    @app.get("/start", response_class=HTMLResponse)
    def first_question(request: Request, made: int = 0) -> Response:
        account = signed(request) if config.accounts else None
        if account is not None and account.token and load(account.token) is not None:
            return RedirectResponse(f"/p/{account.token}/open", 303)
        came(request, "begin")
        return begin(request, made=made)

    # -- e-mail accounts (D94) ---------------------------------------------------

    def home_with(request: Request, status: int = 200, **context: Any) -> HTMLResponse:
        context = {**start_choices(), **context}
        context.setdefault("tz", "Europe/Paris")
        context.setdefault("landing", service.landing_view())
        context.setdefault("palette", dict(service.FRONT_LOOK))
        return page(
            request, "home.html", status, account=signed(request) if config.accounts else None, **context
        )

    @app.post("/account/signup", response_class=HTMLResponse)
    async def signup(request: Request) -> Response:
        if not config.accounts:
            return missing(request)
        if not signups.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=5)
        email = str(form.get("email") or "")
        code = service.class_code(form.get("class"))
        try:
            account = service.sign_up(store, email, str(form.get("password") or ""), config.clock())
        except service.AccountRefused as error:
            brought("account", why=service.brought_why(error))
            return page(request, "save.html", 400, error=str(error), email=email, class_code=code)
        brought("account")
        sent = send_mail(service.confirmation_mail(store, account, base(request), config.clock()))
        carried = f"&class={code}" if code else ""
        return signed_in_to(request, account, f"/start?made={1 if sent == 'sent' else 2}{carried}")

    @app.get("/p/{token}/save", response_class=HTMLResponse)
    def save_page(request: Request, token: str) -> Response:
        """D357: the account, asked once the plan has been seen."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        owner = owner_here(request, token)
        if owner is None or not owner.guest:
            return RedirectResponse(f"/p/{token}", 303)
        return page(request, "save.html", token=token, tab="settings", new=True)

    def running(subscription: service.Subscription) -> bool:
        return service.first_run(subscription) is not None

    def goes_on(subscription: service.Subscription) -> str:
        """Once saved: the first run where it was; saved later, from the bar, Today."""
        step = (service.first_run(subscription) or {}).get("step", "today")
        here = f"/p/{subscription.token}"
        return f"{here}/start/{step}" if step in FIRST_RUN_PAGES else here

    @app.post("/p/{token}/save", response_class=HTMLResponse)
    async def save_plan(request: Request, token: str) -> Response:
        """The plan saved: its guest gets the address and the password, and stays signed in."""
        subscription, guest = load(token), owner_here(request, token)
        if subscription is None or guest is None:
            return missing(request)
        if not guest.guest:
            return RedirectResponse(f"/p/{token}", 303)  # saved a moment ago, or in another tab
        if not signups.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        email = str(form.get("email") or "")
        try:
            account = await run_in_threadpool(
                service.save_plan, store, guest, email, str(form.get("password") or ""), config.clock()
            )
        except service.AccountRefused as error:
            brought("account", why=service.brought_why(error))
            return page(
                request,
                "save.html",
                400,
                token=token,
                tab="settings",
                new=True,
                error=str(error),
                email=email,
            )
        brought("account")
        sent = "sent"
        if account.confirmed is None:
            sent = send_mail(service.confirmation_mail(store, account, base(request), config.clock()))
        go = f"{goes_on(subscription)}?saved={'kept' if sent == 'sent' else 'kept_only'}"
        if account.id != guest.id:  # the address had an account without a plan: it has this one now
            return signed_in_to(request, account, go)
        return RedirectResponse(go, 303)

    @app.get("/account/signin", response_class=HTMLResponse)
    def signin_page(request: Request, next: str = "", unsaved: int = 0) -> Response:
        account = signed(request)
        if account is not None and not account.guest:
            return RedirectResponse(where_next(account, next), 303)
        wanted = next if NEXT_PATH.fullmatch(next) else ""
        return page(request, "signin.html", next=wanted, unsaved_plan=bool(unsaved))

    @app.post("/account/signin", response_class=HTMLResponse)
    async def signin_password(request: Request) -> Response:
        if not signins.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        email, wanted = str(form.get("email") or ""), str(form.get("next") or "")
        password, here = str(form.get("password") or ""), signed(request)
        try:
            account = service.sign_in_with_password(store, email, password, config.clock())
            if account.token is None and here is not None and here.guest:
                # D357: the plan made here before signing in is their account's first.
                account = service.save_plan(store, here, email, password, config.clock())
        except service.AccountRefused as error:
            return page(
                request,
                "signin.html",
                400,
                error=str(error),
                email=email,
                next=wanted if NEXT_PATH.fullmatch(wanted) else "",
            )
        return signed_in_to(request, account, where_next(account, wanted))

    @app.post("/account/signout", response_class=HTMLResponse)
    def signout(request: Request) -> Response:
        account = signed(request)
        if account is not None and account.guest and account.token:
            return RedirectResponse(f"/p/{account.token}/save", 303)  # out, nothing would open it again
        cookie = request.cookies.get(SESSION_COOKIE, "")
        if cookie:
            service.sign_out(store, cookie)
        answer = page(
            request,
            "message.html",
            forget=account.token
            if account and account.token
            else None,  # this device's offline copies go (D33)
            title=service.translate("Signed out"),
            message=service.translate("This device is signed out. Sign in again to open your plan."),
            link="/account/signin",
            link_text=service.translate("Sign in"),
        )
        answer.delete_cookie(SESSION_COOKIE, path="/")
        return answer

    @app.get("/account/forgot", response_class=HTMLResponse)
    def forgot_page(request: Request) -> HTMLResponse:
        return page(request, "forgot.html", can_send=config.mailer is not None or config.show_mail)

    @app.post("/account/forgot", response_class=HTMLResponse)
    async def forgot(request: Request) -> HTMLResponse:
        if not signins.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2)
        email = str(form.get("email") or "")
        message = service.reset_mail(store, email, base(request), config.clock())
        if config.mailer is None and not config.show_mail:
            return page(request, "forgot.html", 503, email=email, can_send=False, unsent=True)
        sent = send_mail(message) if message is not None else "sent"
        return page(
            request,
            "forgot.html",
            email=email,
            asked=True,
            can_send=True,
            # The demo shows the e-mail it would send: its accounts are made up.
            shown=message if sent == "shown" else None,
            nobody=message is None and config.show_mail,
        )

    @app.get("/account/reset/{value}", response_class=HTMLResponse)
    def reset_page(request: Request, value: str) -> HTMLResponse:
        account = service.link_for(store, value, "reset", config.clock())
        return page(request, "reset.html", 200 if account else 410, value=value, account=account)

    @app.post("/account/reset/{value}", response_class=HTMLResponse)
    async def reset(request: Request, value: str) -> Response:
        if not signins.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2)
        try:
            account = service.reset_password(store, value, str(form.get("password") or ""), config.clock())
        except service.AccountRefused as error:
            known = service.link_for(store, value, "reset", config.clock())
            return page(request, "reset.html", 400, value=value, account=known, error=str(error))
        return signed_in_to(
            request, account, where_next(account) + ("" if "#" in where_next(account) else "?saved=password")
        )

    @app.get("/account/confirm/{value}", response_class=HTMLResponse)
    def confirm_page(request: Request, value: str) -> HTMLResponse:
        # A GET changes nothing (an e-mail scanner opens links): the button confirms.
        account = service.link_for(store, value, "confirm", config.clock())
        return page(request, "confirm.html", 200 if account else 410, value=value, account=account)

    @app.post("/account/confirm/{value}", response_class=HTMLResponse)
    def confirm(request: Request, value: str) -> Response:
        account = service.confirm_address(store, value, config.clock())
        if account is None:
            return page(request, "confirm.html", 410, value=value, account=None)
        here = signed(request)
        if here is not None and here.id == account.id and account.token:
            return RedirectResponse(f"/p/{account.token}/settings/account?saved=confirmed", 303)
        return page(
            request,
            "message.html",
            title=service.translate("Address confirmed"),
            message=service.translate("Thank you: your e-mail address is confirmed."),
            link="/account/signin",
            link_text=service.translate("Sign in"),
        )

    def owner_here(request: Request, token: str) -> service.Account | None:
        """The account signed in here, if it owns the plan `token` (the gate already
        let only its owner in)."""
        account = signed(request)
        return account if account is not None and account.token == token else None

    @app.post("/p/{token}/account/confirm", response_class=HTMLResponse)
    def confirm_again(request: Request, token: str) -> Response:
        account = owner_here(request, token)
        if account is None or account.guest:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        message = service.confirmation_mail(store, account, base(request), config.clock())
        sent = send_mail(message)
        if sent == "shown":
            return page(request, "mail_shown.html", token=token, tab="settings", mail=message)
        return RedirectResponse(
            f"/p/{token}/settings/account?saved={'mail' if sent == 'sent' else 'nomail'}", 303
        )

    @app.post("/p/{token}/account/password", response_class=HTMLResponse)
    async def change_password(request: Request, token: str) -> Response:
        account = owner_here(request, token)
        if account is None:
            return missing(request)
        if not signins.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            service.change_password(
                store,
                account,
                str(form.get("current") or ""),
                str(form.get("password") or ""),
                request.cookies.get(SESSION_COOKIE, ""),
                config.clock(),
            )
        except service.AccountRefused as error:
            return RedirectResponse(f"/p/{token}/settings/account?login_error={quote(str(error))}", 303)
        return RedirectResponse(f"/p/{token}/settings/account?saved=password", 303)

    @app.post("/p/{token}/account/elsewhere", response_class=HTMLResponse)
    def sign_out_elsewhere(request: Request, token: str) -> Response:
        account = owner_here(request, token)
        if account is None:
            return missing(request)
        service.sign_out_elsewhere(store, account, request.cookies.get(SESSION_COOKIE, ""))
        return RedirectResponse(f"/p/{token}/settings/account?saved=elsewhere", 303)

    # -- the app on a home screen (D33) ----------------------------------------

    def manifest(
        start: str, look: str, palette: dict[str, str], opens: str | None = None, colour: str = ""
    ) -> Response:
        """The web app manifest: what a phone needs to install the site as an app.
        A plan's own (`start` its address) opens that plan from the home screen. Its
        icons are the white ones, or the graphite ones for `look` "dark" (D74), or those of a
        colour (D339): the page asks for its look's (`pwa.js`). Their addresses are the files' plain
        ones, the same from one release to the next: Chrome takes another address for another icon.
        It opens on `opens`, the plan's front door (D102), its `id` staying the plan's address so
        that an app installed before stays the same app."""
        colour = colour if colour in icon.COLOURS else ""
        end = icon.tail(colour, look == "dark")
        icons_there = [
            {"src": f"/static/icons/icon-192{end}.png", "sizes": "192x192", "type": "image/png"},
            {"src": f"/static/icons/icon-512{end}.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": f"/static/icons/maskable-512{end}.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ]
        if not colour:  # white or graphite by the device's own mode, whichever manifest asked
            icons_there.append({"src": "/static/icons/icon.svg", "sizes": "any", "type": "image/svg+xml"})
        # The look's own ground as the app opens, before a page says its top's colour (D315).
        background = sky.tops(None, palette)[1 if look == "dark" else 0]
        body = {
            "id": start,
            "name": service.APP_NAME,
            "short_name": service.APP_NAME,
            "description": service.translate("Your timetable, your deadlines, your week"),
            "lang": service.current_language(),
            "start_url": opens or start,
            "scope": "/",
            "display": "standalone",
            "background_color": background,
            "theme_color": background,
            "icons": icons_there,
        }
        return Response(json.dumps(body, ensure_ascii=False), media_type="application/manifest+json")

    @app.get("/manifest.webmanifest")
    def site_manifest(look: str = "light") -> Response:
        return manifest("/", look, dict(service.PALETTE_START))

    @app.get("/p/{token}/open")
    def front_door(request: Request, token: str, saved: str = "") -> Response:
        """Where the app opens (D102): the feed for a student who has joined the
        network, Today otherwise; a notice to show goes along."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        where = "/community" if service.front_door(store, subscription) == "community" else ""
        notice = f"?saved={quote(saved[:40])}" if saved else ""
        return RedirectResponse(f"/p/{token}{where}{notice}", 303)

    @app.get("/p/{token}/manifest.webmanifest")
    def plan_manifest(request: Request, token: str, look: str = "light", colour: str = "") -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return manifest(f"/p/{token}", look, service.palette_of(subscription), f"/p/{token}/open", colour)

    day_long = {"Cache-Control": "public, max-age=86400"}

    @app.get("/icon/week-{day:int}-{shade}-{mode}.svg")
    def week_icon(day: int, shade: str, mode: str) -> Response:
        """The app's live icon (D74): a day of the week at a moment of the sky (D76), or in
        one of the app's colours (D339), for light or dark mode or both ("auto"), "blue.amber"
        where they differ. The same for everyone, so it may be kept a day."""
        shades = [int(one) if re.fullmatch(r"[0-9]{1,3}", one) else one for one in shade.split(".")[:3]]
        try:
            drawing = icon.live(day, shades[0] if len(shades) == 1 else tuple(shades), mode)
        except ValueError:
            return Response(status_code=404)
        return Response(drawing, media_type="image/svg+xml", headers=day_long)

    @app.get("/face/{made}/{code}.svg")
    def student_face(made: str, code: str) -> Response:
        """A student's avatar (D115, D403): its address says what it shows, names of parts and nothing about
        whose it is, so it is kept for good. A page kept from another release's gets this one, for a day."""
        try:
            drawing = faces.drawn(code)
        except ValueError:
            return Response(status_code=404)
        kept = {"Cache-Control": YEAR_LONG} if made == faces.MADE else day_long
        return Response(drawing, media_type="image/svg+xml", headers=kept)

    @app.get("/sky/{step:int}.css")
    def sky_sheet(step: int) -> Response:
        """The sky's colours at a moment of the day, light and dark (D76), for a page kept from before
        D325; the pages since have every sky in skies.css."""
        if not 0 <= step < sky.STEPS:
            return Response(status_code=404)
        return Response(sky.stylesheet(step), media_type="text/css", headers=day_long)

    @app.get("/look/{token}")
    def look(token: str) -> Response:
        """Where a plan's day is now (D73, D74, D76), for a page left open: the part of
        the day, the weekday and the sky's step. Outside /p/ so that the service
        worker does not keep it as a page."""
        subscription = load(token)
        if subscription is None:
            return Response(status_code=404)
        now = service.look_of(store, subscription, config.clock())
        sun = sky.step_of(now["daylight"])
        top = sky.tops(sun, service.palette_of(subscription))
        return Response(
            json.dumps(
                {
                    "sky": now["sky"],
                    "weekday": now["weekday"],
                    "sun": sun,
                    "hour": sky.painted(sun),
                    "top": top,
                }
            ),
            media_type="application/json",
        )

    @app.get("/sw.js")
    def service_worker() -> Response:
        # From the site's root, so that it may keep copies of every page (a worker
        # answers only below its own address); fetched again at each visit.
        # The files it keeps are named under this release's version (D106), and its
        # own version carries it, so a release replaces the copies of the last one.
        text = (HERE / "static" / "sw.js").read_text(encoding="utf-8")
        text = text.replace('"/static/', f'"/static/v/{version}/').replace(
            'const VERSION = "v6";', f'const VERSION = "v7-{version}";'
        )
        return Response(text, media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/offline", response_class=HTMLResponse)
    def offline(request: Request) -> HTMLResponse:
        """What the service worker shows for a page it has no copy of."""
        return page(request, "offline.html")

    @app.get("/privacy", response_class=HTMLResponse)
    def privacy(request: Request) -> HTMLResponse:
        return page(
            request,
            "privacy.html",
            contact=config.contact,
            controller=config.controller,
            project=config.project if config.accounts and config.controller else None,
            host=config.host,
            retention=round(service.RETENTION.days * 12 / 365),
            mail_provider=config.mail_provider,
            sends_mail=config.mailer is not None,
            session_days=service.SESSION_LIFE.days,
        )

    # -- the science behind the engine (D89): for anyone, and inside a plan ----------

    # The explaining pages (How it works, the science, the code) and the guides were on the app's plain grey,
    # without sky or glass (D120, the owner: "starting from removing liquid glass from those pages that
    # explain"), from when the glass was see-through over whatever passed under it. The glass of D394 is not:
    # since D407 a plan's pages wear the plan's look, as every other, the public ones the front page's.
    def dressed() -> dict[str, Any]:
        """What a page without a plan wears: the front page's look, by this hour; no garden of a streak."""
        now = service.look_of(store, None, config.clock())
        return {
            "palette": dict(service.FRONT_LOOK),
            "sky": now["sky"],
            "sun": sky.step_of(now["daylight"]),
            "garden": 0,
        }

    @app.get("/science", response_class=HTMLResponse)
    def science(request: Request) -> HTMLResponse:
        return page(request, "science.html", science=service.science_view(), **dressed())

    @app.get("/p/{token}/science", response_class=HTMLResponse)
    def plan_science(request: Request, token: str) -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        view = service.science_view()
        return page(request, "science.html", token=token, science=view, tab="about")

    # -- How it works (D116): the garden, for everyone; the month planned answered here --

    def garden_page(request: Request, token: str | None, subscription: Any = None) -> HTMLResponse:
        # D121: the month the student plans is a form this page answers: the days ticked
        # ("r", "<course>-<day>", any number) or one of the plan buttons ("plan"). With
        # `part=month` the answer is the planner alone, for the page's script to put in
        # place; without a script the whole page comes back, at the planner.
        ticks = [str(t) for t in request.query_params.getlist("r")][: 3 * service.GARDEN_MONTH_DAYS]
        preset = request.query_params.get("plan") or None
        asked = bool(ticks) or preset is not None or "month" in request.query_params
        error = None
        try:
            month = service.garden_month_view(ticks if asked else None, preset)
        except service.ServiceError as problem:
            month, error = service.garden_month_view(), str(problem)
        context: dict[str, Any] = {"month": month, "error": error, **({} if token else dressed())}
        if token:
            context.update(token=token, my_avatar=service.avatar_of(subscription), tab="about")
        if request.query_params.get("part") == "month":
            return page(request, "_garden_month_part.html", 400 if error else 200, **context)
        return page(request, "garden.html", 400 if error else 200, story=service.garden_view(), **context)

    @app.get("/garden", response_class=HTMLResponse)
    def garden(request: Request) -> HTMLResponse:
        return garden_page(request, None)

    @app.get("/p/{token}/garden", response_class=HTMLResponse)
    def plan_garden(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return garden_page(request, token, subscription)

    # -- how the code works (D109): the research planner on a worked example ----------

    @app.get("/how", response_class=HTMLResponse)
    def how(request: Request) -> HTMLResponse:
        return page(request, "how.html", how=service.code_view(), **dressed())

    @app.get("/p/{token}/how", response_class=HTMLResponse)
    def plan_how(request: Request, token: str) -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        return page(request, "how.html", token=token, how=service.code_view(), tab="about")

    # -- the student's avatar (D115) ----------------------------------------------------

    @app.get("/p/{token}/avatar", response_class=HTMLResponse)
    def avatar_page(request: Request, token: str) -> HTMLResponse:
        """The avatar maker: a part at a time, the preview following each choice."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        mine = service.avatar_of(subscription)
        rewards = service.rewards_view(store, subscription, config.clock())
        # D206: the accessories still locked, each with the level it needs.
        locked = {x["key"]: x["level"] for x in rewards["accessories"] if not x["unlocked"]}
        # D283: "Surprise me" draws a whole avatar, shown to keep with Save or to change; never saved alone.
        surprise = request.query_params.get("surprise") == "1"
        # D350: what is still in one of Spark's gifts is not among the choices; what came out of one can be
        # tried on from there (`?wear=pal:fox`), kept only with Save.
        wrapped = service.still_wrapped(subscription)
        part, _colon, name = request.query_params.get("wear", "").partition(":")
        trying = {part: name} if (part, name) in service.gifts_opened(subscription) else {}
        shown = (
            service.surprise_avatar(mine, locked, wrapped=wrapped)
            if surprise
            else (mine or service.AVATAR_START)
        )
        return page(
            request,
            "avatar.html",
            token=token,
            tab="you",
            my_avatar=mine,
            locked=locked,
            surprise=surprise or bool(trying),
            chosen={**shown, **trying},
            parts={
                part: [n for n in names if (part, n) not in wrapped or shown.get(part) == n]
                for part, names in service.AVATAR_PARTS.items()
            },
            wrapped={part: sum(1 for p, _n in wrapped if p == part) for part in service.AVATAR_PARTS},
            saved=request.query_params.get("saved") == "1",
            # D143: the flag, the countries offered first, then every one.
            flags=service.flag_suggestions(store, subscription),
            countries=service.flag_countries(),
            swatches=faces.SWATCHES,
            has_profile=service.profile_of(store, token) is not None,
        )

    @app.post("/p/{token}/avatar")
    async def avatar_save(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=len(service.AVATAR_PARTS) + 4)
        chosen = {part: str(form.get(part) or "") for part in (*service.AVATAR_PARTS, "flag", "flag_other")}
        try:
            saved = service.update_subscription(
                store,
                token,
                # D206: an accessory needs the level of its crest.
                lambda current: service.set_avatar(
                    current, chosen, level=service.crest_of(store, current)["n"]
                ),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        if saved is not None:
            service.share_flag(store, saved)  # D143: the badge on their initial in Community
        service.log_event(store, token, "avatar")
        return RedirectResponse(f"/p/{token}/avatar?saved=1", 303)

    # -- rewards to unlock (D206) -------------------------------------------------------

    @app.get("/p/{token}/rewards", response_class=HTMLResponse)
    def rewards_page(request: Request, token: str) -> HTMLResponse:
        """Spark's gifts (D350), the album of the places (D320), the focus page's rings, the avatar's
        accessories: what is seen or unlocked, what is in use, how far the rest are."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "rewards.html",
            token=token,
            tab="you",
            view=service.rewards_view(store, subscription, config.clock()),
            has_avatar=service.avatar_of(subscription) is not None,
            just_opened=request.query_params.get("opened") == "1",
            saved=service.translate("Your focus page has its new look.")
            if request.query_params.get("saved") == "look"
            else service.translate("Done: your avatar has it now.")
            if request.query_params.get("worn") == "1"
            else "",
        )

    @app.post("/p/{token}/rewards/{kind}")
    async def rewards_choose(request: Request, token: str, kind: str) -> Response:
        if kind not in ("ring", "gift", "wear"):
            return missing(request)
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        key = str(form.get("key") or "")[:20]
        part = str(form.get("part") or "")[:20]

        def chosen(current: service.Subscription) -> service.Subscription:
            if kind == "gift":  # D350: one of those waiting, opened
                return service.open_gift(store, current, config.clock())
            if kind == "wear":  # and what came out of it, put on
                return service.wear_gift(current, part, key)
            return service.choose_look(store, current, kind, key, config.clock())

        try:
            changed = service.update_subscription(store, token, chosen)
        except service.ServiceError as error:
            return page(
                request,
                "rewards.html",
                400,
                token=token,
                tab="you",
                view=service.rewards_view(store, subscription, config.clock()),
                has_avatar=service.avatar_of(subscription) is not None,
                saved="",
                error=str(error),
            )
        service.log_event(store, token, {"gift": "gift", "wear": "avatar"}.get(kind, "look"))
        if kind == "wear" and changed is not None:
            service.share_flag(store, changed)  # the avatar on their posts, as when it is saved (D153)
        return RedirectResponse(
            f"/p/{token}/rewards?"
            + {"gift": "opened=1#gifts", "wear": "worn=1#gifts"}.get(kind, "saved=look"),
            303,
        )

    @app.get("/guidelines", response_class=HTMLResponse)
    def guidelines(request: Request) -> HTMLResponse:
        return page(request, "guidelines.html", contact=config.contact)

    @app.post("/start")
    async def start(request: Request) -> Response:
        if int(request.headers.get("content-length") or 0) > MAX_UPLOAD + 64 * 1024:
            return home_with(request, 413, error=service.translate("That file is too large for a timetable."))
        # D94 asked for an account first; since D357 the plan comes first, a guest's until it is saved.
        account = signed(request) if config.accounts else None
        before = ""
        if account is not None and account.token and (made := load(account.token)) is not None:
            if not account.guest or not running(made):
                return RedirectResponse(f"/p/{account.token}/open", 303)
            # Back from their first plan to say it otherwise: the one they get now takes its place.
            before = account.token
            account = None
        if not starts.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=27)
        tz = str(form.get("tz") or "Europe/Paris").strip()
        code = service.class_code(form.get("class"))
        # No file: the exams typed (D357), the half-days in class, tapped (D309), or the week drawn (D32).
        typed, draw, tapped = (form.get(k) == "1" for k in ("exams", "draw", "tap"))
        halves = [str(h) for h in form.getlist("half")][:14] if draw or tapped else []
        bare = typed or draw or tapped
        exams = forms.settings_values({k: str(v) for k, v in form.items()}, [])["subjects"] if typed else []
        try:
            if typed and not exams:
                raise service.InvalidInput(service.translate("Type at least one exam: a name and a day."))
            ics, link = (None, None) if bare else await timetable_given(form)
            subscription = await run_in_threadpool(
                service.start_subscription,
                tz=tz,
                source_url=link,
                ics=ics,
                now=config.clock(),
                fetch=config.fetch,
                lang=str(form.get("lang") or "") or None,
                draw=bare,
                halves=halves,
                typed=typed,
            )
            if typed:
                subscription = await run_in_threadpool(
                    service.plan_typed_exams,
                    subscription,
                    forms.exam_revision([], exams),
                    now=config.clock(),
                    fetch=config.fetch,
                )
        except service.ServiceError as error:
            # D333: the answer whose address was refused opens again, with its taps and why.
            given = str(form.get("link") or "").strip()
            way = "" if bare else service.timetable_way_shown(given, form.get("way"))
            by = way or ("exams" if typed else "draw" if draw else "tapped")
            brought("timetable", by, service.brought_why(error))
            return begin(
                request,
                refusal(error),
                error=str(error),
                asked=by,
                way=way,
                link=given,
                shut=service.site_shut(error),
                tz=tz,
                class_code=code,
                typed=exams,
            )
        # A new student's plan goes through the first run (D107): the exams once the timetable
        # is in (a drawn week is drawn first), then the plan itself (D309), at once if they were typed.
        subscription = service.begin_first_run(subscription, code, typed=typed, look=form.get("look"))
        token = subscription.token
        service.save_subscription(store, subscription)
        how = "exams" if typed else "draw" if draw else "tapped" if tapped else "link" if link else "file"
        service.log_event(store, token, "start", how)
        by = how if bare else service.timetable_way_shown(link, form.get("way"))
        brought("timetable", by, service.brought_state(subscription, config.clock()))  # D353
        go = run_on(token, "exams") if typed else f"/p/{token}/{'timetable' if draw else 'settings?new=1'}"
        answer = RedirectResponse(go, 303)
        if account is not None:
            service.give_plan(store, account, token)
        elif config.accounts:
            value = service.start_as_guest(store, token, config.clock(), _device(request))
            keep_signed_in(answer, request, value)
        if before:
            service.delete_subscription(store, before)
        return answer

    def plan_page(
        request: Request,
        subscription: service.Subscription,
        tab: str,
        status: int = 200,
        **context: Any,
    ) -> HTMLResponse:
        """The main screen: the panel (today, reports, deadlines, exams) beside the
        calendar. On a phone the tab decides which of the two shows."""
        token = subscription.token
        if subscription.source_url and service.is_stale(subscription, config.clock()):
            feeds.refresh(token)
        moodle_look(subscription)  # D214: the courses planned from Moodle, once a day
        if service.log_visit(store, token, config.clock()):
            subscription = load(token) or subscription  # a card of theirs for who comes back (D425)
        # D414: they left the week they were setting, and its plan is made; not for a page only asked for
        # ahead of a tap, which the calendar does while they are at it, and which is then not one to keep.
        left = tab == "today" and service.waits(subscription) and request.headers.get("x-ahead") != "1"
        if left:
            subscription = service.settle_week(store, token, config.clock()) or subscription
        today = config.clock().astimezone(ZoneInfo(subscription.options["tz"])).date()
        first = context.pop("first", None) or today.isoformat()
        answer = page(
            request,
            "plan.html",
            status,
            token=token,
            waits=tab == "today" and service.waits(subscription),
            first=first,
            today_iso=today.isoformat(),
            tab=tab,
            # D135: planning's tip, on the calendar.
            why_tip=None,  # the calendar has no tip line (the owner, 2026-11-19)
            # D325: Today's widgets are worked out for Today alone; the calendar comes with the days it
            # opens on, which its script drew only after asking for them.
            **(
                panel_context(request, subscription)
                if tab == "today"
                else {"calendar": first_days(subscription, first)}
            ),
            **context,
        )
        if left:
            answer.headers["X-Changed"] = "1"  # the phone's copies still have the sessions where they were
        return answer

    def first_days(subscription: service.Subscription, first: str) -> str | None:
        """The calendar's first answer, written in its page (D325): the three weeks around the day it opens
        on, which hold what any width of screen asks for first (calendar.js, `given`). None, and the script
        asks as before, if they cannot be made."""
        try:
            view = service.calendar_view(
                subscription,
                date.fromisoformat(first) - timedelta(days=7),
                21,
                config.clock(),
                service.proof_posts(store, subscription.token),
                service.studied_apart(store, subscription, date.fromisoformat(first) - timedelta(days=7), 21),
            )
        except (service.ServiceError, ValueError):
            return None
        return _script_json({**view, "sun": _sun_colours(view["sun"])})

    def panel_context(request: Request, subscription: service.Subscription) -> dict[str, Any]:
        now = config.clock()
        # A week of the friends' league that ended, settled on the first page after it (D189).
        subscription = settle_league(subscription, now)
        logged = service.logged_sessions(store, subscription)
        # The widgets the student keeps on Today (D155); one turned off is not worked out.
        shown = service.today_widgets(subscription)
        context: dict[str, Any] = {
            "shown": shown,
            "next_look": service.next_look(subscription),  # D302: the next step's colour and icon
            "view": service.today_view(subscription, now),
            "progress": service.progress_view(subscription, now, logged=logged),
            "review": service.review_with_ai(
                store, subscription, service.review_for_today(subscription, now, logged=logged), now=now
            ),
            "focus": subscription.options.get("focus"),
            "easy_start": service.easy_start(store, subscription, now),  # D382
            "steps_open": bool(subscription.options.get("steps_open")),
            "cards_due": service.cards_due(store, subscription, now),
            "games": service.games_view(store, subscription),  # D262: revise and play, at hand
            "tip": service.tip_of_the_day(subscription, now),
            "insight": service.insights_view(store, subscription, now)["today"]
            if subscription.plan
            else None,
            "weekly_note": service.note_of_the_week(subscription, now),
            "topics_nudge": service.topics_nudge(store, subscription),
            "account": service.account_view(store, subscription, now),
            "semester_over": service.semester_over(subscription, now),
            # A week without classes ahead: rest or keep studying (D184).
            "holiday": service.holiday_ask(subscription, now),
            "budget": service.budget_offer(subscription, now),
            # The hours that would keep more topics at 90 % by their exams (D147).
            "hours": service.hours_offer(subscription, now),
            "exam_questions": service.exam_questions(subscription, now),
            "finished": service.finished_course(store, subscription, now),  # D395
            "exam_outcome": service.exam_outcomes(subscription, now)["latest"],
            "exam_results": list(service.EXAM_RESULTS.items()),
            "exam_helped": list(service.EXAM_HELPED.items()),
            # Asked once, when there is a plan to use (D96).
            "usage_ask": service.usage_ask(store, subscription, now),
            # A missed day a make-up session can still repair (D126).
            "repair": service.repair_offer(store, subscription, now),
            # Who the student studies together with, and their days in a row (D127).
            "together": service.together_view(store, subscription, now)["pairs"],
            # A first week with every self-test recalled, said the week after (D130).
            "recalled": service.recall_week(subscription, now),
            # Last week's league among friends, said in the week after (D189).
            "league_week": service.league_result(subscription, now),
            # Last week's pledge, said in the week after (D227).
            "pledge_week": service.pledge_result(store, subscription, now),
            # The first one, from the third day (D419).
            "promise": service.promise_ask(subscription, now),
            # What is new in the app, told once (D286).
            "news": service.news_today(subscription, now),
            # A few minutes of what the plan asks, done another way (D425).
            "card": service.card_today(subscription, now),
            # Today as the app's home (D140): the day at a glance, and classmates.
            "day": service.day_agenda(subscription, now),
            # The day as one strip across Today (D171).
            "strip": service.day_strip(subscription, now) if "day" in shown else None,
            # D278: the feed of what people did, as on Strava.
            "classmates": service.today_feed(store, subscription, now) if "friends" in shown else None,
            # D177: Community right under the next step; with nothing to show yet, the way in.
            "community_way": service.community_way(store, subscription) if "friends" in shown else None,
            # The student's time today and attention this week (D140).
            "time": service.time_and_attention(store, subscription, now) if "time" in shown else None,
            # Each course's links and the learning platform, a tap away (D140).
            "workspace": service.workspace_view(subscription, now) if "work" in shown else None,
            # Anything besides the plan's next session, timed in one tap (D144).
            "quick_focus": service.focus_quick(store, subscription) if "focus" in shown else None,
        }
        # The to-do, always there (D331), and tomorrow's first three in the evening (D145).
        view = context["view"]
        tasks = view["tasks"] if view["planned"] else None
        context["todo"] = service.todo_today(subscription, now, tasks=tasks)
        context["hq_near"] = service.hq_today(subscription, now)  # D375
        context["day_note"] = (
            service.day_to_ask(store, subscription, now) if subscription.plan else None
        )  # D381
        context["dare"] = service.rounds_today(store, subscription, now)  # D379, D380
        # One message at a time on Today (D97); a question that makes the plan fit, one
        # a day from the day after it was made (D98).
        tip = context["tip"]
        context["fit"] = service.fit_question(
            subscription, now, project=name_project(request, subscription.token)
        )
        # D382: how the student studies, one question a day too: the way to a timetable and to Moodle first.
        first_fit = context["fit"] and context["fit"]["key"] in ("name", "timetable", "moodle")
        context["yours"] = None if first_fit else service.yours_today(store, subscription, now)
        context["skipped"] = service.skipped_question(subscription, now)  # D344
        context["classes"] = service.classes_found(store, subscription)  # D392
        context["first_day"] = service.first_day(subscription, now, store)
        context["spark_line"] = service.first_run(subscription) is not None and not service.studied_once(
            store, subscription
        )
        context["message"] = service.today_message(
            exam=context["exam_questions"],
            outcome=context["exam_outcome"],
            greeting=context["news"] and context["news"]["greets"],
            repair=context["repair"],
            first=context["first_day"],
            skipped=context["skipped"],
            classes=context["classes"],
            hours=context["hours"],
            remind=service.remind_ask(store, subscription),
            week=service.week_ask(subscription, now),
            recalled=context["recalled"],
            league=context["league_week"],
            pledge=context["pledge_week"],
            promise=context["promise"],
            semester=context["semester_over"],
            holiday=context["holiday"],
            news=context["news"],
            usage=context["usage_ask"],
            yours=context["yours"],
            fit=context["fit"],
            insight=context["insight"],
            tip=tip is not None and bool(tip.get("reason")),
        )
        # A tip to study and one to live well (D140), never the one the message gives.
        context["day_tips"] = (
            service.tips_for_today(
                subscription, now, besides=tip["key"] if tip and context["message"] == "tip" else ""
            )
            if "tips" in shown
            else []
        )
        # D290: Spark's posts among the feed's, never a tip Today already gives; its note there
        # takes the place of the note's link under More.
        given = [t["key"] for t in context["day_tips"]] + (
            [tip["key"]] if tip and context["message"] == "tip" else []
        )
        # D374: Spark speaks first when an exam is near, not over a first run.
        context["spark_says"] = None if context["spark_line"] else service.spark_near(subscription, now)
        context["spark"] = service.spark_feed(subscription, now, besides=given) if "friends" in shown else []
        if any(s["kind"] == "note" for s in context["spark"]):
            context["weekly_note"] = None
        return context

    @app.get("/p/{token}", response_class=HTMLResponse)
    def today(
        request: Request, token: str, reported: str | None = None, saved: str = "", moodle: int = -1
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return plan_page(
            request,
            subscription,
            "today",
            reported=service.translate({**OUTCOME_WORDS, **RECALL_WORDS}[reported])
            if reported in {**OUTCOME_WORDS, **RECALL_WORDS}
            else None,
            saved=_notice(saved),
            moodle=moodle,  # D419: connected in the first run, whose next page is this one
        )

    @app.get("/p/{token}/week", response_class=HTMLResponse)
    def week(request: Request, token: str, new: int = 0, saved: str = "", day: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        # A day of the sidebar's month (D136): the calendar opens on it.
        try:
            first = date.fromisoformat(day[:10]).isoformat() if day else None
        except ValueError:
            first = None
        # D414: from Today's question, the calendar opens ready to take the week's commitments.
        setting = request.query_params.get("set") == "1"
        said = _notice(saved)
        return plan_page(
            request, subscription, "calendar", new=bool(new), saved=said, first=first, set_week=setting
        )

    @app.get("/p/{token}/timetable", response_class=HTMLResponse)
    def timetable(request: Request, token: str) -> HTMLResponse:
        """Drawing a week by hand, for a student with no timetable file (D32): the
        calendar alone, classes first, then on to the exams."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return plan_page(request, subscription, "calendar", setup=True)

    @app.get("/p/{token}/panel", response_class=HTMLResponse)
    def panel(request: Request, token: str) -> HTMLResponse:
        """The panel alone, for the page to redraw after a change."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(request, "_panel.html", token=token, **panel_context(request, subscription))

    @app.get("/p/{token}/progress")
    def progress(request: Request, token: str, saved: str = "") -> Response:
        """What Progress was is You's own page since D332; an old link, a reminder's or a bookmark, leads to
        it, or to the activities, where the diary went, when it brings something saved there."""
        query = f"?{request.url.query}" if request.url.query else ""
        where = "you/activities" if saved in DIARY_NOTICES else "you"
        return RedirectResponse(f"/p/{token}/{where}{query}", 302)

    # A picture that is shared is signed with the address it came from, or the app's name where it has none.
    site = urlsplit(config.base_url).hostname if config.base_url and config.demo is None else None
    byline = site or service.APP_NAME

    @app.get("/p/{token}/show", response_class=HTMLResponse)
    def show(request: Request, token: str, day: str = "", what: str = "") -> HTMLResponse:
        """What was studied, to share: the posters for a story, each one fact (D420), and the card that grows
        from the minutes (D376), all drawn on the device; `day` is the receipt's, else the last one studied;
        `what` is the card's."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        try:
            chosen = date.fromisoformat(day[:10]) if day else None
        except ValueError:
            chosen = None
        return page(
            request,
            "show.html",
            token=token,
            share=service.share_view(store, subscription, now),
            posters=[
                # The gold card's stars, where they are in the sky (D425).
                {**p, "figure": monthsky.month(p["number"])} if p["kind"] == "gold" else p
                for p in service.posters_view(
                    store, subscription, now, chosen if chosen and chosen <= now.date() else None
                )
            ],
            what=what[:20],
            by=byline,
            scenes=service.focus_scene(subscription)["places"],
            links=service.share_links_view(store, subscription, now),  # D233
            here=base(request),
            tab="progress",
        )

    @app.get("/p/{token}/day-recap")
    def day_recap(request: Request, token: str, day: str = "") -> Response:
        """The day's recap (D252) is a poster of the Share page; its old address leads there."""
        if load(token) is None:
            return missing(request)
        keep = f"?{urlencode({'day': day[:10]})}" if day else ""
        return RedirectResponse(f"/p/{token}/show{keep}#day", status_code=303)

    # D233: the newest session sent as a link to a page of its own, so WhatsApp shows a preview.

    @app.post("/p/{token}/show/link")
    async def show_link(request: Request, token: str) -> Response:
        """The newest session's link, made or brought up to date, in the place its poster shows; then WhatsApp
        opened with its words and the link (`send=whatsapp`), or the page again with the link to copy."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        scene = str(form.get("scene") or "")
        code = service.share_session_link(store, subscription, scene, config.clock())
        if code is None:
            return RedirectResponse(f"/p/{token}/show", 303)
        service.log_event(store, token, "share_link")
        if form.get("send") == "whatsapp":
            view = service.shared_session_view(store, code, config.clock())
            words = f"{view['text'] if view else ''} {base(request)}/shared/{code}".strip()
            return RedirectResponse("https://wa.me/?text=" + quote(words, safe=""), 303)
        return RedirectResponse(f"/p/{token}/show#link", 303)

    @app.post("/p/{token}/show/link/stop")
    async def show_link_stop(request: Request, token: str) -> Response:
        """A shared link taken down (`code`), or all of them: they stop working at once."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=4)
        code = str(form.get("code") or "")[:20] or None
        service.stop_share_links(store, subscription, code)
        return RedirectResponse(f"/p/{token}/show#link", 303)

    def unlisted(response: Response) -> Response:
        """A shared session's page: never listed by a search engine, never kept by a cache, so a link taken
        down stops showing at once."""
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/shared/{code}", response_class=HTMLResponse)
    def shared_page(request: Request, code: str) -> Response:
        """A shared session as anyone with its link sees it (D233): its poster, its words, and the
        way to a plan of one's own; its preview's title, words and picture for a chat app."""
        view = service.shared_session_view(store, code, config.clock())
        if view is None:
            return unlisted(
                page(
                    request,
                    "message.html",
                    404,
                    title=service.translate("Not found"),
                    message=service.translate("this link was taken down or has expired"),
                    palette=dict(service.PALETTE_START),
                )
            )
        here = base(request)
        return unlisted(
            page(
                request,
                "shared.html",
                view=view,
                by=byline,
                url=f"{here}/shared/{code}",
                picture=f"{here}/static/icons/icon-512.png",
                palette=dict(service.PALETTE_START),  # the app's own look (D222): it is its shop window
            )
        )

    @app.get("/p/{token}/trends", response_class=HTMLResponse)
    def trends(request: Request, token: str, span: str = "12") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        return page(
            request,
            "trends.html",
            token=token,
            view=service.trends_view(store, subscription, config.clock(), span),
            # The whole semester's weeks, for the climb (D100), here since D332.
            climb=service.climb_view(service.trends_view(store, subscription, config.clock(), "all"))
            if subscription.plan
            else None,
            tab="progress",
        )

    # ------------------------------------------------------------ focus sessions

    def map_page(
        request: Request,
        subscription: service.Subscription,
        *,
        week: bool,
        decorate: bool,
        kind: str,
        error: str = "",
    ) -> HTMLResponse:
        """The map (D396) with the student's decorations (D231); in decorating, the kinds to
        place, the empty places offered by number and what is placed."""
        token = subscription.token
        view = service.chart_view(store, subscription, config.clock())
        geo = _chart_of(view["courses"]) if view else None
        decor = service.decorations_view(store, subscription, _stars_of(geo))
        unlocked = [k["key"] for k in decor["kinds"] if k["unlocked"]]
        chosen = kind if kind in unlocked else (unlocked[0] if unlocked else "")
        spots = service.decor_spots(subscription, _stars_of(geo)) if decorate and geo else []
        comets = service.sky_comets(store, subscription, config.clock())  # D232
        return page(
            request,
            "sky.html",
            400 if error else 200,
            token=token,
            universe=view,
            geo=geo,
            week=week,
            decor=decor,
            decorate=decorate,
            kind=chosen,
            spots=spots,
            comets=comets,
            comet_places=starchart.comet_places([c["key"] for c in comets], geo["corridors"] if geo else ()),
            sky_open=service.sky_open(subscription),
            error=error,
            tab="you",
        )

    def _chart_of(courses: list[dict]) -> dict:
        """D396: where everything on the map stands, from its courses and the week of each topic."""
        return starchart.chart(
            [{"name": c["course"], "weeks": [s["week"] for s in c["stars"]]} for c in courses]
        )

    def _stars_of(geo: dict | None) -> list[tuple[float, float]]:
        """Every star where the map draws it, which a decoration keeps clear of (D231)."""
        return [star for side in (geo or {}).get("sides", ()) for star in side["stars"]]

    @app.get("/p/{token}/sky", response_class=HTMLResponse)
    def sky_map(
        request: Request, token: str, week: str = "", decorate: str = "", kind: str = ""
    ) -> HTMLResponse:
        """D226, D396: the map of what is known, the chart of the semester's sky. Passed as `universe`:
        `sky` is the page's sky of the hour (D76, AUDIT 158). D231: `decorate=1` places decorations."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return map_page(request, subscription, week=week == "1", decorate=decorate == "1", kind=kind[:20])

    @app.post("/p/{token}/sky/decor")
    async def sky_decor(request: Request, token: str) -> Response:
        """D231: a decoration placed where the student tapped (`x`, `y` in the drawing's units),
        or at a numbered empty place (`spot`) without the script."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        kind = str(form.get("kind") or "")[:20]
        view = service.chart_view(store, subscription, config.clock())
        taken = _stars_of(_chart_of(view["courses"]) if view else None)
        x, y = str(form.get("x") or ""), str(form.get("y") or "")
        if not (x and y):
            spots = service.decor_spots(subscription, taken)
            spot = str(form.get("spot") or "")
            if spot.isdigit() and 1 <= int(spot) <= len(spots):
                x, y = (str(v) for v in spots[int(spot) - 1])
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.place_decoration(store, current, kind, x, y, taken=taken),
            )
        except service.ServiceError as error:
            return map_page(request, subscription, week=False, decorate=True, kind=kind, error=str(error))
        service.log_event(store, token, "decor", kind)
        return RedirectResponse(f"/p/{token}/sky?decorate=1&kind={kind}", 303)

    @app.post("/p/{token}/sky/open")
    async def sky_open(request: Request, token: str) -> Response:
        """D232: whether friends may visit the student's sky, said on the map's page."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        on = form.get("open") == "1"
        service.update_subscription(store, token, lambda current: service.set_sky_open(current, on))
        return RedirectResponse(f"/p/{token}/sky#visits", 303)

    @app.get("/p/{token}/u/{handle}/sky", response_class=HTMLResponse)
    def sky_visit(request: Request, token: str, handle: str, saved: str = "") -> HTMLResponse:
        """D232: a friend's sky, visited: its weeks, lit or not, and its decorations, no numbers."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.sky_visit_view(store, subscription, handle[:40], config.clock())
        if view is None:
            return missing(request)
        # Where their own map draws them: clear of every star of theirs, not of a week's first alone.
        named = [{"name": c["course"], "weeks": c["rings"]} for c in view["courses"]]
        view["decor"] = service.decor_drawn(view["decor"], _stars_of(starchart.chart(named)))
        return page(
            request,
            "sky_visit.html",
            token=token,
            visit=view,
            geo=starchart.chart(named, weekly=True),
            saved=saved == "comet",
            tab="community",
        )

    @app.post("/p/{token}/u/{handle}/sky/comet")
    async def sky_comet(request: Request, token: str, handle: str) -> Response:
        """D232: a comet left in a friend's sky, one a day."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        # Already left today, or no longer visitable: the page it lands on says which.
        with contextlib.suppress(service.ServiceError):
            service.leave_comet(store, subscription, handle[:40], config.clock())
        service.log_event(store, token, "comet")
        return RedirectResponse(f"/p/{token}/u/{handle[:40]}/sky?saved=comet", 303)

    @app.post("/p/{token}/sky/decor/{index:int}/remove")
    async def sky_decor_remove(request: Request, token: str, index: int) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        service.update_subscription(store, token, lambda current: service.remove_decoration(current, index))
        return RedirectResponse(f"/p/{token}/sky?decorate=1", 303)

    @app.get("/p/{token}/sky/{n:int}")
    def sky_course(request: Request, token: str, n: int) -> Response:
        """The page a course had of its own on the map until D396: its topics are on the course's page."""
        subscription = load(token)
        view = service.chart_view(store, subscription, config.clock()) if subscription else None
        index = view["courses"][n]["index"] if view and 0 <= n < len(view["courses"]) else None
        return RedirectResponse(f"/p/{token}/courses/{index}", 303) if index is not None else missing(request)

    @app.get("/p/{token}/methods", response_class=HTMLResponse)
    def methods(request: Request, token: str) -> HTMLResponse:
        """D225: the study methods, each with its steps and evidence; the one that works best."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.methods_view(store, subscription, config.clock())
        return page(request, "methods.html", token=token, view=view, tab="you")

    # D229: a study method of the student's own, written in the app's shape and kept as a post:
    # registered before `/methods/{key}`, which would take "new" for a key.
    @app.get("/p/{token}/methods/new", response_class=HTMLResponse)
    def method_new(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "method_new.html",
            token=token,
            draft={},
            rows=service.social.METHOD_STEPS[1],
            profile=service.profile_of(store, token),
            tab="you",
        )

    @app.post("/p/{token}/methods/new", response_class=HTMLResponse)
    async def method_save(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=24)
        fields = {k: str(v)[:2000] for k, v in form.items() if not isinstance(v, UploadFile)}
        try:
            post = service.share_method(store, subscription, fields, now=config.clock())
        except service.ServiceError as error:
            return page(
                request,
                "method_new.html",
                400,
                token=token,
                draft=fields,
                rows=service.social.METHOD_STEPS[1],
                profile=service.profile_of(store, token),
                error=str(error),
                tab="you",
            )
        service.log_event(store, token, "method", post.visibility)
        saved = "posted" if post.visibility == "me" else "method"
        return RedirectResponse(f"/p/{token}/post/{post.id}?saved={saved}", 303)

    @app.get("/p/{token}/methods/{key}", response_class=HTMLResponse)
    def method(request: Request, token: str, key: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        found = service.method_view(store, subscription, key[:40])
        if found is None:
            return missing(request)
        return page(request, "method.html", token=token, m=found, tab="you")

    @app.get("/p/{token}/focus", response_class=HTMLResponse)
    def focus(
        request: Request, token: str, place: str = "", cheered: str = "", method: str = "", dropped: int = 0
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        running = subscription.options.get("focus") or {}
        focus_now = service.focus_view(subscription, config.clock())
        # D320: a session running has the screen to itself, and no tour over it; the band behind
        # the phone's clock goes on with its place.
        own: dict[str, Any] = {}
        if running:
            own = {"live": True, "tour": None, "tops": (focus_now["scene"]["top"],) * 2}
        answer = page(
            request,
            "focus.html",
            token=token,
            focus=focus_now,
            dropped=bool(dropped) and not running and drops.beside(token, config.clock())[0],  # D417
            look=service.focus_look(subscription),  # D206: the ring chosen
            scene=service.focus_scene(subscription),  # D320: the places, and the one last chosen
            # D135: before a session, the tip for it; none while the timer runs.
            why_tip=None
            if running
            else service.tip_here(
                subscription, "focus", config.clock(), suggested=focus_now.get("suggested")
            ),
            # The place on the map a session is studied at, or is about to be (D133).
            place=service.place_info(store, running.get("place") if running else place[:20]),
            question=service.opener_view(
                store, subscription, (subscription.options.get("focus") or {}).get("opener")
            ),
            cards_due=service.cards_due(store, subscription, config.clock()),
            # D169: today's minutes and the streak, under the sentence; in the Studio while it runs (D416).
            day=service.focus_day(store, subscription, config.clock()),
            tip=service.focus_tip(subscription),
            # While the timer runs: who the student follows is studying too (D108), and who
            # cheered them on (D178).
            alongside=service.studying_now_view(store, subscription, config.clock())
            if subscription.options.get("focus")
            else [],
            cheers=service.cheers_view(store, subscription),
            cheered=cheered[:40],
            # D241: the room the session is studied in, with its link to send.
            room=service.study_room_view(store, subscription, config.clock()) if running else None,
            room_url=f"{base(request)}/r/{running.get('room')}" if running.get("room") else "",
            asks=service.room_asks_view(store, subscription, config.clock()) if running else None,  # D428
            ritual=service.ritual_on(subscription),  # D377
            # D225: the study method to start with; D229 a student's, while it may be seen.
            method=service.method_of(method[:40], store, subscription),
            # D323: the rhythm and the pact, as last chosen; what the student's own sessions say.
            rhythm_default=service.focus_rhythm_default(subscription),
            rhythms=service.focus_rhythms(),
            pact=service.focus_pact(subscription),
            pacts=service.focus_pacts(),
            lengths="" if running else service.focus_lengths(store, subscription, config.clock()),
            # D196: what keeps the distracting apps away, for the device the page is on.
            lock=service.lock_view(subscription, service.device_of(request.headers.get("user-agent", ""))),
            # D178 (2B): the week's garden while the timer runs.
            week_garden=service.focus_garden(store, subscription, config.clock(), focus_now)
            if running
            else None,
            tab="focus",
            **own,
        )
        answer.headers.update(SOUND_HEADERS)
        return answer

    @app.get("/p/{token}/tips", response_class=HTMLResponse)
    def tips(request: Request, token: str, topic: str = "") -> HTMLResponse:
        """What research says about studying well, each tip with its evidence (D62),
        one topic at a time (D91)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        service.log_tips(store, token)
        view = service.tips_view(topic[:20] or None, store, subscription, config.clock())
        return page(request, "tips.html", token=token, view=view, tab="tips")

    def coach_page(
        request: Request, token: str, subscription: service.Subscription, **context: Any
    ) -> HTMLResponse:
        by_ai = service.ai_available() and service.ai_on(subscription)
        return page(
            request,
            "coach.html",
            token=token,
            limit=service.COACH_MAX,
            by_ai=by_ai,
            ai_available=service.ai_available(),
            # D176: the answers with AI left today, said under the box.
            allowance=service.coach_allowance(store, subscription, config.clock()) if by_ai else None,
            tab="coach",
            **context,
        )

    @app.get("/p/{token}/coach", response_class=HTMLResponse)
    def coach(request: Request, token: str) -> HTMLResponse:
        """Ask the coach (D65): a question about studying, answered from the tips."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        return coach_page(request, token, subscription)

    @app.post("/p/{token}/coach", response_class=HTMLResponse)
    async def ask_coach(request: Request, token: str) -> HTMLResponse:
        """The answer, on the same page; neither the question nor the answer is kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        asked = str(form.get("question") or "")[: service.COACH_MAX + 100]
        try:
            answer = await run_in_threadpool(service.coach, store, subscription, asked, now=config.clock())
        except service.ServiceError as error:
            return coach_page(request, token, subscription, asked=asked, error=str(error))
        return coach_page(request, token, subscription, asked=asked, answer=answer)

    # D374: the conversation with Spark. The page it is asked from comes as its address (`at`).
    def asked_from(at: str) -> tuple[str, dict[str, str]]:
        parts = urlsplit(at[:500])
        return parts.path, dict(parse_qsl(parts.query)[:10])

    @app.get("/p/{token}/spark/hello")
    def spark_hello(token: str, at: str = "") -> Response:
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        return JSONResponse(service.spark_hello(store, subscription, *asked_from(at), now=config.clock()))

    @app.post("/p/{token}/spark/talk")
    async def spark_talk(request: Request, token: str) -> Response:
        """The answer as it is written, an event at a time; neither it nor the message is kept."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not works.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        if int(request.headers.get("content-length") or 0) > 128 * 1024:
            return JSONResponse({"message": "too long"}, 413)
        try:
            body = await request.json()
            said = service.spark_turns(body.get("turns"))
            before = str(body.get("before") or "")
        except (ValueError, AttributeError):
            said = []
        if not said:
            return JSONResponse({"message": "nothing asked"}, 400)
        path, query = asked_from(str(body.get("at") or ""))
        read: dict[str, str] = {}
        events = service.spark_talk(
            store, token, said, path, query, before=before, read=read, now=config.clock()
        )
        return StreamingResponse(
            _spark_events(events, token, service.language_of(subscription), read),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
        )

    @app.post("/p/{token}/spark/cards")
    async def spark_cards(request: Request, token: str) -> Response:
        """The flashcards Spark wrote, added to the student's deck."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token) or int(request.headers.get("content-length") or 0) > 64 * 1024:
            return JSONResponse({"message": "too many"}, 429)
        try:
            body = await request.json()
            pairs = [(str(f), str(b)) for f, b in body["cards"]][:20]
            words = service.spark_cards(store, subscription, str(body["course"]), pairs, config.clock())
        except (ValueError, TypeError, KeyError):
            return JSONResponse({"message": "not cards"}, 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        service.log_event(store, token, "cardmaker", "spark")
        return JSONResponse({"words": words})

    @app.get("/p/{token}/weekly", response_class=HTMLResponse)
    def weekly(request: Request, token: str) -> HTMLResponse:
        """The weekly notes so far, this week's first (D64)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        view = service.weekly_view(subscription, config.clock())
        return page(request, "weekly.html", token=token, view=view, tab="tips")

    @app.get("/p/{token}/weekly/{key}", response_class=HTMLResponse)
    def weekly_note(request: Request, token: str, key: str) -> HTMLResponse:
        """One weekly note; opening it marks it read (D64)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        note = service.weekly_note(subscription, key, config.clock())
        if note is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        if note["unread"]:
            noted(subscription, lambda current: service.mark_note_read(current, key))
        service.log_event(store, token, "weekly", key)
        answer = page(request, "weekly_note.html", token=token, note=note, tab="tips")
        if note["unread"]:
            answer.headers["X-Changed"] = "1"  # as What's new does (AUDIT 343)
        return answer

    async def focus_change(
        request: Request,
        token: str,
        change: Callable[[service.Subscription, Any], service.Subscription],
        kind: str,
    ) -> Response | service.Subscription:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=20)
        try:
            fresh = service.update_subscription(store, token, lambda current: change(current, form))
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        if fresh is None:
            return missing(request)
        service.sync_presence(store, fresh, config.clock())  # Studying now follows the timer (D108)
        service.log_event(store, token, kind)
        return fresh

    def focus_ways(current: service.Subscription, form: Any) -> service.Subscription:
        """D323: the bell and the pact, if a form says them."""
        said = {k: str(form[k])[:20] for k in ("bell", "pact") if k in form}
        if form.get("ritual") in ("ask", "never"):  # D377
            asked = form["ritual"] == "ask"
            if asked != service.ritual_on(current):
                current = service.set_ritual(current, asked)
        return service.set_focus_ways(current, **said) if said else current

    @app.post("/p/{token}/focus/start")
    async def focus_start(request: Request, token: str) -> Response:
        def change(current: service.Subscription, form: Any) -> service.Subscription:
            sid = str(form.get("sid") or "") or None
            goal = service.focus_goal(form.get("goal"))
            course = str(form.get("course") or "")
            # D169: the sentence's course: the plan's session, another course, or one typed.
            pick = str(form.get("course_pick") or "")
            if pick and pick != "plan":
                sid = None  # another course than the plan's session is a session of its own
                course = str(form.get("course_other") or "") if pick == "__other__" else pick
            # D318: a session that ended and was not kept (one from before Finish kept them) is kept now.
            current = service.keep_finished_session(store, current, config.clock())
            if sid and not goal:  # D382: for who finds it hard to start
                goal = service.easy_start(store, current, config.clock())
            # D320: where it is spent and what is heard there, as the page says, or as last chosen.
            said = {k: str(form[k])[:20] for k in ("scene", "sound") if k in form}
            current = focus_ways(service.set_focus_scene(current, **said) if said else current, form)
            together = form.get("room") == "1"
            begun = service.start_focus(
                current,
                course,
                sid=sid,
                goal=goal,
                repair=str(form.get("repair") or "") or None,
                # A self-test opens with one of its week's cards (D128).
                opener=service.opening_card(store, current, sid, config.clock()),
                # Where, if the student chose a place on the map (D133).
                place=(service.place_info(store, str(form.get("place") or "")[:20]) or {}).get("id"),
                # D178: what the session means to finish, and its rhythm (D323: one of a few). The
                # focus page says it (`rhythm_set`); a session started in one tap elsewhere keeps the
                # student's last choice (D179).
                aim=str(form.get("aim") or ""),
                method=str(form.get("method") or "")[:40],  # D225
                # D229: a student's method, looked up while the student may still see it.
                shared=service.method_of(str(form.get("method") or "")[:40], store, current),
                rhythm=str(form.get("rhythm") or "")[:3]
                if form.get("rhythm_set")
                else service.focus_rhythm_default(current),
                # D377: the aim, the way and a breath, before the clock; none with others (D418), who wait.
                ritual=not together and service.ritual_on(current),
                now=config.clock(),
            )
            return service.open_study_room(store, begun, config.clock()) if together else begun

        done = await focus_change(request, token, change, "focus")
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/begin")
    async def focus_begin(request: Request, token: str) -> Response:
        """The timer, after what comes before it (D377)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.begin_focus(
                current,
                aim=str(form.get("aim") or ""),
                how=str(form.get("how") or ""),
                breathed=form.get("breathed") == "1",
                explain=form.get("explain") == "1",
                never=form.get("never") == "1",
                now=config.clock(),
            ),
            "focus begun",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/promise")
    async def focus_promise(request: Request, token: str) -> Response:
        """The promise to explain the running session at its end, made or taken back (D424)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.promise_to_explain(current, form.get("explain") == "1"),
            "promise to explain",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/log/aim")
    async def log_aim(request: Request, token: str) -> Response:
        """Whether the session just ended finished its aim, in one tap (D377)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.answer_aim(store, current, str(form.get("finished") or "")),
            "aim answered",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/log", 303)

    @app.post("/p/{token}/log/grasp")
    async def log_grasp(request: Request, token: str) -> Response:
        """How much of the session just ended the student says they understood, in one tap (D416)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.say_grasp(store, current, str(form.get("grasp") or "")),
            "grasp said",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/log#run-grasp", 303)

    @app.post("/p/{token}/focus/step")
    async def focus_step(request: Request, token: str) -> Response:
        """A step of the running session (D178)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.add_focus_step(current, str(form.get("step") or "")),
            "focus step",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus#focus-aim", 303)

    @app.post("/p/{token}/focus/step/{index}")
    async def focus_step_tick(request: Request, token: str, index: int) -> Response:
        """A step ticked, or unticked (D178); its words changed (D273)."""

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            if "text" in form:
                return service.edit_focus_step(current, index, str(form.get("text") or ""))
            return service.tick_focus_step(current, index, form.get("done") == "1")

        done = await focus_change(request, token, change, "focus step")
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus#focus-aim", 303)

    @app.post("/p/{token}/focus/pause")
    async def focus_pause(request: Request, token: str) -> Response:
        """A pause when the student wants one (D323)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.pause_focus(current, now=config.clock()),
            "focus pause",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/more")
    async def focus_more(request: Request, token: str) -> Response:
        """Ten minutes more, once the length is reached (D323)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.prolong_focus(current, now=config.clock()),
            "focus more",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/resume")
    async def focus_resume(request: Request, token: str) -> Response:
        """Back to work before the pause ends (D178)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.resume_focus(current, now=config.clock()),
            "focus resume",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/cheer")
    async def cheer(request: Request, token: str) -> Response:
        """A cheer to a classmate studying now (D178), from the focus page or Community."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        handle = str(form.get("handle") or "")[:40]
        try:
            service.cheer_classmate(store, subscription, handle, config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        # Counted for the Cheerleader badge (D189).
        service.update_subscription(store, token, lambda s: service.record_cheer(s, config.clock()))
        service.log_event(store, token, "cheer")
        target = back(form, token, f"/p/{token}/focus")
        return RedirectResponse(
            f"{target}{'&' if '?' in target else '?'}cheered={quote(handle.lstrip('@'))}", 303
        )

    @app.post("/p/{token}/focus/beat")
    def focus_beat(request: Request, token: str) -> Response:
        """The focus page's heartbeat (focus.js): it is open and visible."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        try:
            fresh = service.update_subscription(
                store, token, lambda current: service.focus_beat(current, now=config.clock())
            )
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 409)
        if fresh is not None:
            service.sync_presence(store, fresh, config.clock())
        view = service.focus_view(fresh, config.clock(), brief=True) if fresh else {}
        keys = ("elapsed", "away", "away_minutes", "interruptions", "pausing", "pause_left")
        # D323: which round it is, where the stretch under way began, the minutes more asked for.
        rounds = ("round", "rounds", "begun", "more", "done_words")
        answer = {k: view.get(k) for k in (*keys, *rounds)}
        if fresh:
            answer["turned"] = view["shield"]["turned"]  # D321: the temptations turned away, and in words
            answer["turned_words"] = view["shield"]["words"]
            # D198: until when, for the browser's extension: a pause, or ten minutes more, move it (D323).
            answer["until"] = service.focus_until(fresh, config.clock())
        # D178: who cheered the student during this session, for the page to say.
        answer["cheers"] = [p["handle"] for p in service.cheers_view(store, fresh)] if fresh else []
        # D241: who is in the room now, and its minutes left.
        room = service.study_room_view(store, fresh, config.clock()) if fresh else None
        if room is not None:
            answer["room"] = {
                "people": [p["handle"] for p in room["people"]],
                "left": room["left"],
                "asks": room["asks"],  # D428: another word once somebody has asked, or answered
            }
        return JSONResponse(answer)

    @app.post("/p/{token}/focus/room")
    async def focus_room(request: Request, token: str) -> Response:
        """D241: the running session opened as a room, its link ready to send."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.open_study_room(store, current, config.clock()),
            "room opened",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus#room", 303)

    @app.get("/p/{token}/focus/room/asks", response_class=HTMLResponse)
    def room_asks(request: Request, token: str) -> Response:
        """D428: the parts of the session's page that the room's questions are in, as they are (ask.js)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        asks = service.room_asks_view(store, subscription, config.clock())
        return page(request, "room_asks.html", token=token, asks=asks)

    @app.post("/p/{token}/focus/room/ask")
    @app.post("/p/{token}/focus/room/answer")
    async def room_ask(request: Request, token: str) -> Response:
        """D428: five questions for those in the room, or the student's answers to them."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=20)
        said = {k: str(v)[:4] for k, v in form.items()}
        try:
            if request.url.path.endswith("/ask"):
                service.ask_each_other(store, subscription, int(said.get("after") or 0), config.clock())
            else:
                picks = [int(said[k]) for k in (f"a{i}" for i in range(service.ROOM_ASKS)) if k in said]
                service.answer_in_room(store, subscription, int(said.get("n") or 0), picks, config.clock())
        except ValueError:
            return RedirectResponse(f"/p/{token}/focus", 303)
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/focus#live-asks", 303)

    @app.post("/p/{token}/focus/room/leave")
    async def focus_room_leave(request: Request, token: str) -> Response:
        """D241: out of the room; the session goes on."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.leave_study_room(store, current, config.clock()),
            "room left",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.get("/r/{code}", response_class=HTMLResponse)
    def room_link(request: Request, code: str) -> Response:
        """D241: a study room as anyone with its link sees it: its course, how many are in and the
        minutes left, and the way in: with the plan this device is signed in to or remembers (invite.js),
        or with none (D418)."""
        view = service.study_room_public(store, code[:20], config.clock())
        if view is None:
            return no_room(request)
        account = signed(request) if config.accounts else None
        if account is not None and account.token and load(account.token) is not None:
            return unlisted(RedirectResponse(f"/p/{account.token}/room/{view['code']}", 303))
        came(request, "room")
        return unlisted(door(request, view))

    def no_room(request: Request) -> Response:
        message = service.translate("this link was taken down or has expired")
        return unlisted(
            page(request, "message.html", 404, title=service.translate("Not found"), message=message)
        )

    def door(request: Request, view: dict, status: int = 200, **context: Any) -> HTMLResponse:
        return page(request, "room.html", status, view=view, palette=dict(service.PALETTE_START), **context)

    @app.post("/r/{code}/in")
    async def room_in(request: Request, code: str) -> Response:
        """D418 (the owner: "focus insieme facile"): in the room at once, with no plan and no account. The
        session is a guest's (D357), kept in this browser; its exams are asked when it ends."""
        view = service.study_room_public(store, code[:20], config.clock())
        if view is None:
            return no_room(request)
        account = signed(request) if config.accounts else None
        if account is not None and account.token and load(account.token) is not None:
            return RedirectResponse(f"/p/{account.token}/room/{view['code']}", 303)
        if not starts.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        try:
            subscription = await run_in_threadpool(
                service.start_in_room,
                store,
                view["code"],
                tz=str(form.get("tz") or "Europe/Paris").strip(),
                lang=str(form.get("lang") or "") or None,
                now=config.clock(),
            )
        except service.ServiceError as error:
            seen = service.study_room_public(store, view["code"], config.clock()) or view
            return unlisted(door(request, seen, 400, error=str(error)))
        token = subscription.token
        service.log_event(store, token, "start", "room")
        answer = RedirectResponse(f"/p/{token}/focus#room", 303)
        if config.accounts:
            value = service.start_as_guest(store, token, config.clock(), _device(request))
            keep_signed_in(answer, request, value)
        return answer

    @app.get("/p/{token}/room/{code}", response_class=HTMLResponse)
    def room_page(request: Request, token: str, code: str) -> Response:
        """D241: a room seen from one's own plan, one tap from joining it."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.study_room_public(store, code[:20], config.clock())
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this link was taken down or has expired"),
                token=token,
            )
        if (subscription.options.get("focus") or {}).get("room") == view["code"]:
            return RedirectResponse(f"/p/{token}/focus#room", 303)
        running = (subscription.options.get("focus") or {}).get("course")
        return page(request, "room.html", token=token, view=view, running=running, tab="focus")

    @app.post("/p/{token}/room/{code}/join")
    async def room_join(request: Request, token: str, code: str) -> Response:
        """D241: in the room, with the session running or one started on its course."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.join_study_room(store, current, code[:20], config.clock()),
            "room joined",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus#room", 303)

    @app.post("/p/{token}/focus/finish")
    async def focus_finish(request: Request, token: str) -> Response:
        """D318: the session ends and is in the diary, before anything is asked about it; an activity
        for the student's followers too, when they said so once (D278)."""
        subscription = load(token)
        options = subscription.options if subscription is not None else {}
        if options.get("focus_draft") and not options.get("focus"):
            # Asked twice, by a second tap or on another device: it ended already, its page is there.
            return RedirectResponse(f"/p/{token}/log", 303)
        now = config.clock()
        done = await focus_change(
            request,
            token,
            lambda current, form: service.keep_finished_session(
                store, service.finish_focus(current, now=now), now
            ),
            "focus done",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/log", 303)

    @app.post("/p/{token}/focus/apart")
    async def focus_apart(request: Request, token: str) -> Response:
        """D370: the session just timed was not the plan's session it was counted as."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.plan_apart(store, current, config.clock()),
            "studied apart",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/log", 303)

    @app.post("/p/{token}/share-sessions")
    async def share_sessions(request: Request, token: str) -> Response:
        """D278: whom finished sessions are shown to on their own, asked once; "followers" shows them
        the session just ended at once."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        choice = str(form.get("share") or "")
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.share_finished_session(store, current, choice, config.clock()),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "auto share", choice)
        return RedirectResponse(back(form, token, f"/p/{token}/log"), 303)

    # ------------------------------------------------------------ the study map (D133)

    @app.get("/p/{token}/map", response_class=HTMLResponse)
    def study_map(request: Request, token: str, at: str = "") -> HTMLResponse:
        """Who is studying where: the people followed by name, everyone else counted."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        view = service.map_view(store, subscription, config.clock(), at=at[:20] or None)
        answer = page(request, "map.html", token=token, view=view, tab="community")
        answer.headers.update(MAP_HEADERS)
        return answer

    @app.post("/p/{token}/map/place")
    async def map_add_place(request: Request, token: str) -> Response:
        """A public place to study, named and tapped on the map."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        try:
            added = service.add_place(
                store, subscription, {k: str(v) for k, v in form.items()}, config.clock()
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "place added")
        return RedirectResponse(f"/p/{token}/map?at={added['id']}#places", 303)

    @app.post("/p/{token}/map/here")
    async def map_here(request: Request, token: str) -> Response:
        """Study at a place: the running session moves there; without one, the focus
        page opens with the place chosen."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        place = service.place_info(store, str(form.get("place") or "")[:20])
        if place is None:
            return refused(
                request, token, service.InvalidInput(service.translate("this place is no longer on the map"))
            )
        if not subscription.options.get("focus"):
            return RedirectResponse(f"/p/{token}/focus?place={place['id']}", 303)
        done = await focus_change(
            request,
            token,
            lambda current, _form: service.choose_place(store, current, place["id"]),
            "focus place",
        )
        return (
            done
            if isinstance(done, Response)
            else RedirectResponse(f"/p/{token}/map?at={place['id']}#places", 303)
        )

    @app.post("/p/{token}/map/leave")
    async def map_leave(request: Request, token: str) -> Response:
        done = await focus_change(
            request, token, lambda current, _form: service.leave_place(current), "focus place"
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/map#places", 303)

    @app.post("/p/{token}/focus/question/skip")
    async def focus_skip_question(request: Request, token: str) -> Response:
        """The opening question set aside (D128)."""
        done = await focus_change(
            request, token, lambda current, form: service.skip_opener(current), "focus question skipped"
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/cancel")
    async def focus_cancel(request: Request, token: str) -> Response:
        """The session running stopped without saving; or, named by its entry in the diary, the one
        just ended not kept (D318), whatever runs since."""

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            ended = str(form.get("post") or "")[:32]
            if ended:
                return service.discard_finished_session(store, current, ended, config.clock())
            return service.cancel_focus(current)

        done = await focus_change(request, token, change, "focus off")
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/focus/lock")
    async def focus_lock(request: Request, token: str) -> Response:
        """D196: the name of the iPhone shortcut that toggles the student's Focus."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        name = str(form.get("shortcut") or "")
        try:
            service.update_subscription(
                store, token, lambda current: service.set_focus_shortcut(current, name)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "focus_lock", "set" if name.strip() else "forgotten")
        return RedirectResponse(f"/p/{token}/focus/shield", 303)

    # D321: the shield. The address below is read by the student's own iPhone (a shortcut that runs when
    # one of the apps they chose is opened), so it needs no cookie, says one line, and is never kept.
    @app.get("/shield/{code}")
    def shield_asked(code: str) -> Response:
        often = not asks.allow(code[:40])  # too many at once: the app opens, as without a network
        said = service.SHIELD_FREE if often else service.shield_answer(store, code[:40], config.clock())
        return PlainTextResponse(said, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

    @app.get("/p/{token}/focus/shield", response_class=HTMLResponse)
    def shield_page(request: Request, token: str) -> HTMLResponse:
        """What keeps the distracting apps away, for the device the page is on."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        device = service.device_of(request.headers.get("user-agent", ""))
        view = service.shield_view(
            store,
            subscription,
            device,
            base(request),
            config.clock(),
            owner=dashboard_for(request, token) == "yes",
        )
        lock = service.lock_view(subscription, device)
        return page(request, "shield.html", token=token, shield=view, lock=lock, tab="focus")

    @app.get("/p/{token}/focus/shield/state")
    def shield_state(request: Request, token: str) -> Response:
        """Whether the phone has asked since the trial began: its page waits for it (shield.js)."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        return JSONResponse(
            service.shield_trial(subscription, config.clock()), headers={"Cache-Control": "no-store"}
        )

    @app.post("/p/{token}/focus/shield/{what}")
    async def shield_change(request: Request, token: str, what: str) -> Response:
        """`try`: the trial's minutes; `open`: the apps open for a few minutes; `new`: another address."""
        if what == "new":
            subscription = load(token)
            if subscription is None:
                return missing(request)
            if not changes.allow(token):
                return too_many(request)
            service.new_shield(store, subscription, config.clock())
            return RedirectResponse(f"/p/{token}/focus/shield#shield-get", 303)
        if what not in ("try", "open"):
            return missing(request)

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            done = service.try_shield if what == "try" else service.open_apps
            return done(current, config.clock())

        done = await focus_change(request, token, change, f"shield {what}")
        if isinstance(done, Response):
            return done
        there = "/focus/shield#shield-try" if what == "try" else "/focus"
        return RedirectResponse(f"/p/{token}{there}", 303)

    @app.post("/p/{token}/focus/scene")
    async def focus_scene(request: Request, token: str) -> Response:
        """D320: the place of the running session, its sound and its volume, saved as they change; D416: how
        much the app moves and its glass, which are the whole app's, changed from there too."""

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            said = {k: str(form[k])[:20] for k in ("scene", "sound", "volume") if k in form}
            current = service.set_focus_scene(current, **said)
            for key, keep in (("motion", service.set_motion), ("glass", service.set_glass)):
                if key in form:
                    current = keep(current, str(form[key])[:20])
            return focus_ways(current, form)

        done = await focus_change(request, token, change, "focus place chosen")
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    def session_log(
        request: Request,
        token: str,
        subscription: service.Subscription,
        sid: str = "",
        new: bool = False,
        *,
        told: dict | None = None,
        status: int = 200,
    ) -> HTMLResponse:
        """The diary's form, with the end of the session just timed over it; `told`, what Spark says of it
        (D424), which only the page that asked for it shows."""
        draft = service.log_draft(subscription, config.clock(), sid=sid[:32], new=new)
        timed = bool(draft["timed"])
        return page(
            request,
            "log.html",
            status,
            token=token,
            draft=draft,
            by_hand=new,
            told=told,
            tells_ai=service.ai_on(subscription),
            explain_most=service.EXPLAIN_MOST,
            proof_points=service.POINTS_PROOF,
            lock=service.lock_view(subscription, service.device_of(request.headers.get("user-agent", "")))
            if timed
            else None,
            # The session's opening question, answered now (D128).
            question=service.opener_view(store, subscription, draft.get("opener")),
            profile=service.profile_of(store, token),
            people=service.nameable_view(store, token),  # D409: who it may have been with
            share=service.session_shown_to(store, subscription)
            if timed
            else service.share_default(subscription),
            first=timed and service.first_session(store, subscription),
            after_room=timed and bool(service.came_by_room(subscription)),  # D418
            # D177: every timed session ends celebrated, as a lesson does in Duolingo.
            done=service.session_done_view(store, subscription, config.clock()) if timed else None,
            won=service.card_won(subscription, config.clock()) if timed else None,  # D425
            # D376: the session as the card it can be shared as, growing where its end is celebrated.
            trace=(service.share_view(store, subscription, config.clock(), whole=False)["cards"] or [None])[0]
            if timed and draft.get("post")
            else None,
            today=service.session_day(subscription, draft) if timed else "",  # D320: the postcard's date
            just="fired" in request.query_params,  # D318: the self-test just answered on this page
            auto_share=service.auto_share(subscription),  # D278: asked once, None until then
            tab="focus",
        )

    @app.get("/p/{token}/log", response_class=HTMLResponse)
    def log_form(request: Request, token: str, sid: str = "", new: int = 0) -> HTMLResponse:
        """The diary's form: the session just timed, already kept (D318); or a session of the
        plan (D158), shared from the calendar to prove it; or, with `new`, one done without
        the timer."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return session_log(request, token, subscription, sid, bool(new))

    @app.post("/p/{token}/log/explain", response_class=HTMLResponse)
    async def log_explain(request: Request, token: str) -> Response:
        """D424: the session just ended, explained to Spark. What was written and what Spark says of it are
        in this page alone: nothing of them is kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2, max_part_size=64 * 1024)
        if (subscription.options.get("focus_draft") or {}).get("explain") != "asked":
            return RedirectResponse(f"/p/{token}/log", 303)  # a second tap
        if form.get("skip"):
            service.update_subscription(store, token, lambda s: service.explaining_over(s, False))
            service.log_event(store, token, "told-spark", "no")
            return RedirectResponse(f"/p/{token}/log", 303)
        text, status = str(form.get("text") or ""), 200
        try:
            told = await run_in_threadpool(service.explained, store, subscription, text, config.clock())
        except service.ServiceError as error:
            told, status = {"text": text, "question": "", "why": str(error), "again": True}, 400
        if not told["again"]:
            done = service.update_subscription(store, token, lambda s: service.explaining_over(s, True))
            subscription = done or subscription
            service.log_event(store, token, "told-spark", "ai" if told["question"] else "notes")
        return session_log(request, token, subscription, told=told, status=status)

    @app.post("/p/{token}/log", response_class=HTMLResponse)
    async def log_save(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        if int(request.headers.get("content-length") or 0) > MAX_POST_UPLOAD:
            return page(
                request,
                "log.html",
                413,
                token=token,
                draft=service.log_draft(subscription, config.clock()),
                question=service.opener_view(
                    store, subscription, service.log_draft(subscription).get("opener")
                ),
                profile=service.profile_of(store, token),
                share=service.share_default(subscription),
                first=service.first_session(store, subscription),
                error=service.translate("These photos are too large together; send fewer or smaller ones."),
                tab="focus",
            )
        form = await request.form(max_files=service.social.MAX_PHOTOS, max_fields=60)
        fields = {k: str(v) for k, v in form.items() if not isinstance(v, UploadFile)}
        if "with" in fields:  # D409: each of who it was spent with
            fields["with"] = ",".join(str(x) for x in form.getlist("with"))
        photos = [await f.read() for f in form.getlist("photos") if isinstance(f, UploadFile) and f.filename]
        try:
            holder: dict[str, Any] = {}

            def change(current: service.Subscription) -> service.Subscription:
                fresh, post = service.log_session(store, current, fields, photos, now=config.clock())
                holder["post"] = post
                return fresh

            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            draft = {
                **service.log_draft(
                    subscription, config.clock(), sid=fields.get("sid", "")[:32], new=bool(fields.get("new"))
                ),
                **fields,
            }
            return page(
                request,
                "log.html",
                400,
                token=token,
                draft=draft,
                by_hand=bool(fields.get("new")),
                proof_points=service.POINTS_PROOF,
                question=service.opener_view(store, subscription, draft.get("opener")),
                profile=service.profile_of(store, token),
                people=service.nameable_view(store, token),
                share=service.share_default(subscription),
                first=bool(draft["timed"]) and service.first_session(store, subscription),
                error=str(error),
                tab="focus",
            )
        service.log_event(store, token, "logged", fields.get("visibility", ""))
        if service.came_by_room(subscription):  # D418: studied first, and now the plan
            return RedirectResponse(f"/p/{token}/settings?new=1&saved=room", 303)
        if service.first_run(subscription) is not None:
            # The first session saved: Today, where a line asks about reminders (D107, D419).
            return RedirectResponse(f"/p/{token}?saved=logged", 303)
        return RedirectResponse(f"/p/{token}/you/activities?saved=logged", 303)

    @app.post("/p/{token}/log/drop")
    async def log_drop(request: Request, token: str) -> Response:
        """D417: the session just ended thrown away in a tap, to be taken back for a quarter of an hour."""
        now = config.clock()
        held: dict[str, Any] = {}

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            post, ended = str(form.get("post") or "")[:32], str(form.get("ended") or "")[:40]
            fresh, entry = service.drop_session(store, current, post, ended, now)
            held.update(was=current, entry=entry, gone=fresh is not current)
            return fresh

        done = await focus_change(request, token, change, "session dropped")
        if isinstance(done, Response):
            return done
        if held["gone"]:
            drops.keep(token, held["was"], done, now, held["entry"])
        return RedirectResponse(f"/p/{token}/focus{'?dropped=1' if held['gone'] else ''}", 303)

    @app.post("/p/{token}/log/undrop")
    async def log_undrop(request: Request, token: str) -> Response:
        """D417: thrown away by mistake: the session, its entry and the page that ends it, as they were."""
        entry = drops.beside(token, config.clock())[1]
        kept = drops.take(token, config.clock())

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            if kept is None:
                raise service.nothing_to_undo()
            return drops.back(current, *kept)

        done = await focus_change(request, token, change, "session back")
        if isinstance(done, Response):
            return done
        if entry is not None:
            service.restore_session(store, entry)
        return RedirectResponse(f"/p/{token}/log", 303)

    @app.post("/p/{token}/posts/{post_id}/delete")
    def post_delete(request: Request, token: str, post_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.delete_post(store, token, post_id)
        service.update_subscription(
            store, token, lambda current: service.forget_finished_session(current, post_id)
        )
        return RedirectResponse(f"/p/{token}/you/activities?saved=deleted", 303)

    @app.post("/p/{token}/posts/{post_id}/visibility")
    async def post_visibility(request: Request, token: str, post_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            service.set_post_visibility(store, token, post_id, str(form.get("visibility") or ""))
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        return RedirectResponse(f"/p/{token}/you/activities?saved=1", 303)

    def photo_response(viewer: str | None, name: str) -> Response:
        found = service.photo_for(store, viewer, name)
        if found is None:
            return Response("not found\n", 404, media_type="text/plain")
        data, kind = found
        headers = {"Cache-Control": "private, max-age=86400"}
        if kind == "application/pdf":
            # D95: a PDF is saved, then opened by the device's own viewer, never shown
            # inside a page of this site, so nothing a crafted file holds runs here.
            title = re.sub(r"[^\w .-]", "_", service.pdf_title(store, name))[:80].strip() or "notes"
            headers["Content-Disposition"] = f'attachment; filename="{title}.pdf"'
        return Response(data, media_type=kind, headers=headers)

    @app.get("/p/{token}/m/{name}")
    def own_photo(token: str, name: str) -> Response:
        return photo_response(token if load(token) is not None else None, name)

    @app.get("/m/{name}")
    def public_photo(name: str) -> Response:
        return photo_response(None, name)

    # ---------------------------------------------------------- the study network

    def refused(request: Request, token: str, error: Exception, status: int = 400) -> HTMLResponse:
        return page(
            request,
            "message.html",
            status,
            title=service.translate("Not saved"),
            message=str(error),
            token=token,
        )

    def back(form: Any, token: str, fallback: str) -> str:
        """Where a form asks to return to, if it is one of this plan's own pages."""
        target = str(form.get("next") or "")
        own = f"/p/{token}"
        if (
            target == own or target.startswith(own + "/") or target.startswith(own + "?")
        ) and "//" not in target:
            return target
        return fallback

    @app.get("/p/{token}/community", response_class=HTMLResponse)
    def community(
        request: Request,
        token: str,
        tab: str = "following",
        uni: str = "",
        prog: str = "",
        course: str = "",
        kind: str = "",
        saved: str = "",
        n: int = service.FEED_FIRST,
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        now = config.clock()
        subscription = settle_league(subscription, now)
        view = service.community_view(
            store,
            subscription,
            tab=tab,
            filters={"uni": uni, "prog": prog, "course": course, "kind": kind},
            shown=n,
            now=now,
        )
        league = service.league_view(store, subscription, now)
        # D331: what others did since the last look, said once: seen as the page is opened, not as a phone
        # asks for it ahead.
        news = service.community_news(store, subscription, now)
        if news["new"] and not unseen(request):
            noted(subscription, lambda current: service.see_community(current, now))
        return page(
            request,
            "community.html",
            token=token,
            view=view,
            league=league,
            people_ask=service.people_to_ask(store, subscription),  # D419
            news_here=news if news["lines"] else None,
            asks=service.asks_view(store, subscription, now),  # D409
            community_new=0,
            saved=_notice(saved),
            tab="community",
        )

    @app.get("/p/{token}/league/week", response_class=HTMLResponse)
    def league_week(request: Request, token: str) -> HTMLResponse:
        """D223: the last week of the league, on its own screen: the student on their step."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        subscription = settle_league(subscription, now)
        return page(
            request,
            "league_week.html",
            token=token,
            week=service.league_week_view(store, subscription, now),
            tab="community",
        )

    @app.post("/p/{token}/league")
    async def league_switch(request: Request, token: str) -> Response:
        """Play the weekly league with friends, or leave it (D189)."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        on = str(form.get("on") or "") == "1"
        service.update_subscription(store, token, lambda s: service.set_league(s, on))
        return RedirectResponse(back(form, token, f"/p/{token}/community"), 303)

    @app.get("/p/{token}/post/{post_id}", response_class=HTMLResponse)
    def post_page(
        request: Request, token: str, post_id: str, saved: str = "", answer: str = ""
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.post_view(store, subscription, post_id, config.clock(), answer[:20])
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this post is not, or no longer, visible to you"),
                token=token,
            )
        return page(request, "post.html", token=token, **view, saved=_notice(saved), tab="community")

    @app.post("/p/{token}/post/{post_id}/kudos")
    async def kudos(request: Request, token: str, post_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            service.toggle_kudos(store, token, post_id, now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(back(form, token, f"/p/{token}/post/{post_id}"), 303)

    @app.post("/p/{token}/post/{post_id}/react")
    async def react(request: Request, token: str, post_id: str) -> Response:
        """A reaction to a session (D108): the same one again takes it back."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            service.react(store, token, post_id, form.get("kind"), now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(back(form, token, f"/p/{token}/post/{post_id}"), 303)

    @app.post("/p/{token}/post/{post_id}/study-like")
    def study_like(request: Request, token: str, post_id: str) -> Response:
        """D218: a classmate's session, started again as one's own Focus."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            service.update_subscription(
                store, token, lambda current: service.study_like(store, current, post_id, now=config.clock())
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/focus", 303)

    @app.post("/p/{token}/post/{post_id}/check")
    async def check(request: Request, token: str, post_id: str) -> Response:
        """A reader's "It's right" on an explanation or notes, or taking it back (D141)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            said = service.toggle_check(store, token, post_id, now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        if said:
            service.log_event(store, token, "checked")
        return RedirectResponse(back(form, token, f"/p/{token}/post/{post_id}"), 303)

    @app.post("/p/{token}/post/{post_id}/comments")
    async def comment(request: Request, token: str, post_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=5)
        body = str(form.get("body") or "")
        answers = str(form.get("answers") or "")[:20]
        # D141: the same box sends a comment or a fix, by the button pressed; D409: or an answer to a comment.
        kind = "fix" if form.get("kind") == "fix" else "comment"
        try:
            said = service.add_comment(store, token, post_id, body, kind, answers=answers, now=config.clock())
        except service.ServiceError as error:
            view = service.post_view(store, subscription, post_id, config.clock(), answers)
            if view is None:
                return refused(request, token, error)
            return page(
                request, "post.html", 400, token=token, **view, error=str(error), draft=body, tab="community"
            )
        service.log_event(store, token, "comment", "fix" if kind == "fix" else "answer" if answers else "")
        saved = "?saved=fix" if kind == "fix" else ""
        return RedirectResponse(f"/p/{token}/post/{post_id}{saved}#c-{said}", 303)

    # D409: a heart on a comment, the same again takes it back.
    @app.post("/p/{token}/comments/{comment_id}/like")
    async def comment_like(request: Request, token: str, comment_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            liked, post_id = service.like_comment(store, token, comment_id, config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        if liked:
            service.log_event(store, token, "comment liked")
        return RedirectResponse(f"/p/{token}/post/{post_id}#c-{comment_id}", 303)

    # D409: who the student may name, for what they write (mentions.js).
    @app.get("/p/{token}/names.json")
    def names(token: str) -> Response:
        if load(token) is None:
            return JSONResponse([], 404)
        people = service.nameable_view(store, token)
        kept = ("handle", "initial", "hue", "university")
        return JSONResponse([{k: p[k] for k in kept} for p in people], headers={"Cache-Control": "no-store"})

    # D409: whether the student was there at a session somebody says they spent together, now or later.
    @app.post("/p/{token}/post/{post_id}/with")
    async def post_with(request: Request, token: str, post_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        yes = form.get("there") == "1"
        try:
            service.answer_with(store, token, post_id, yes, config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "studied with", "yes" if yes else "no")
        return RedirectResponse(back(form, token, f"/p/{token}/community"), 303)

    # D409: a challenge between two, so many minutes of Focus each in the week from the yes.
    @app.post("/p/{token}/challenge")
    async def challenge(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        handle = str(form.get("handle") or "")[:40]
        try:
            service.challenge(store, token, handle, form.get("minutes"), config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "challenge", "sent")
        return RedirectResponse(f"/p/{token}/community?saved=challenged#challenges", 303)

    @app.post("/p/{token}/challenge/{challenge_id}")
    async def challenge_answer(request: Request, token: str, challenge_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        says = form.get("answer")
        try:
            if says in ("yes", "no"):
                service.answer_challenge(store, token, challenge_id, says == "yes", config.clock())
            else:
                service.end_challenge(store, token, challenge_id)
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "challenge", str(says) if says in ("yes", "no") else "ended")
        on = "?saved=challenge_on" if says == "yes" else ""
        return RedirectResponse(f"/p/{token}/community{on}#challenges", 303)

    @app.post("/p/{token}/comments/{comment_id}/accept")
    async def comment_accept(request: Request, token: str, comment_id: str) -> Response:
        """The post's author accepts a fix suggested to it, or takes it back (D141)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            accepted, post_id = service.accept_fix(store, token, comment_id)
        except service.ServiceError as error:
            return refused(request, token, error)
        if accepted:
            service.log_event(store, token, "fix accepted")
        return RedirectResponse(f"/p/{token}/post/{post_id}#comments", 303)

    @app.post("/p/{token}/comments/{comment_id}/delete")
    async def comment_delete(request: Request, token: str, comment_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        service.delete_comment(store, token, comment_id)
        return RedirectResponse(back(form, token, f"/p/{token}/community"), 303)

    def safe_next(token: str, value: str) -> str:
        """Where the profile form goes back to: an invitation of this plan (D40), or
        nowhere; never an address taken from a form as it is."""
        return value if re.fullmatch(rf"/p/{re.escape(token)}/join/[A-Za-z0-9_-]{{12}}", value) else ""

    @app.get("/p/{token}/profile", response_class=HTMLResponse)
    def profile(request: Request, token: str, next: str = "", for_class: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        current = service.profile_of(store, token)
        # Coming from a class link (D104): its university and programme, to change.
        shown = service.class_page_view(store, for_class) if for_class and current is None else None
        values = {"university": shown["university"], "programme": shown["programme"]} if shown else {}
        return page(
            request,
            "profile.html",
            token=token,
            profile=current,
            values=current or values,
            years=service.YEAR_WORDS,
            next=safe_next(token, next),
            studying_now=service.studying_now_on(store, token),
            league_on=service.league_on(subscription),
            streak_shown=service.streak_shown(subscription),  # D220
            named=current is None or service.named_ok(store, token),  # D409
            auto_share=service.auto_share(subscription),  # D278
            tab="community",
        )

    @app.get("/p/{token}/universities")
    def universities(token: str, q: str = "") -> Response:
        """Universities as the student types (D39), the plan's country first."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse([], 404)
        return JSONResponse(service.university_suggestions(q[:80], subscription.options["tz"]))

    @app.post("/p/{token}/profile", response_class=HTMLResponse)
    async def profile_save(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        subscription = load(token)
        form = await request.form(max_files=0, max_fields=14)
        fields = {k: str(v) for k, v in form.items()}
        before = service.profile_of(store, token)
        then = safe_next(token, fields.get("next", ""))
        try:
            saved = service.save_profile(
                store, token, fields, tz=subscription.options["tz"] if subscription else None
            )
        except service.ServiceError as error:
            return page(
                request,
                "profile.html",
                400,
                token=token,
                profile=before,
                values=fields,
                years=service.YEAR_WORDS,
                next=then,
                studying_now=fields.get("studying_now") == "1",
                league_on=fields.get("league") == "1",
                streak_shown=fields.get("streak_shown") == "1",
                named=fields.get("named") == "1",
                error=str(error),
                tab="community",
            )
        service.set_studying_now(store, token, fields.get("studying_now") == "1")
        service.set_named_ok(store, token, fields.get("named") == "1")
        playing = fields.get("league") == "1"
        if subscription is not None and service.league_on(subscription) != playing:
            service.update_subscription(store, token, lambda s: service.set_league(s, playing))
        shown = fields.get("streak_shown") == "1"  # D220
        if subscription is not None and service.streak_shown(subscription) != shown:
            service.update_subscription(store, token, lambda s: service.set_streak_shown(s, shown))
        # D278: unticked is "only me" once the box was seen; an unanswered question stays unanswered.
        sharing = "followers" if fields.get("auto_share") == "1" else "me"
        was = service.auto_share(subscription) if subscription is not None else None
        if before is not None and was != sharing and (sharing == "followers" or was is not None):
            service.update_subscription(store, token, lambda s: service.set_auto_share(s, sharing))
        if before is None and subscription is not None:
            service.share_flag(store, subscription)  # D143: an avatar's flag made before the profile
        service.log_event(store, token, "profile", "new" if before is None else "changed")
        if then:
            return RedirectResponse(then, 303)
        if before is None:
            return RedirectResponse(f"/p/{token}/community?tab=explore&saved=joined", 303)
        return RedirectResponse(f"/p/{token}/u/{saved['handle']}?saved=profile", 303)

    @app.post("/p/{token}/profile/leave")
    def profile_leave(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.leave_network(store, token)
        service.log_event(store, token, "profile", "left")
        return RedirectResponse(f"/p/{token}/you/activities?saved=left", 303)

    @app.get("/p/{token}/people", response_class=HTMLResponse)
    def people(request: Request, token: str, q: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "people.html",
            token=token,
            profile=service.profile_of(store, token),
            view=service.people_view(store, subscription, q[:80]),
            tab="community",
        )

    @app.get("/p/{token}/u/{handle}", response_class=HTMLResponse)
    def person(request: Request, token: str, handle: str, saved: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.person_view(store, subscription, handle, config.clock())
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("there is nobody called @{handle}", handle=handle[:40]),
                token=token,
            )
        return page(
            request,
            "person.html",
            token=token,
            **view,
            profile=service.profile_of(store, token),
            saved=_notice(saved),
            tab="progress" if view["me"] else "community",
        )

    @app.get("/p/{token}/u/{handle}/compare", response_class=HTMLResponse)
    def compare(request: Request, token: str, handle: str) -> HTMLResponse:
        """D219: the student and a friend of their league, head to head."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.compare_view(store, subscription, handle[:40], config.clock())
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate(
                    "You can compare with a friend who follows you back, when you both play the league."
                ),
                token=token,
            )
        return page(request, "compare.html", token=token, view=view, tab="community")

    async def circle_change(
        request: Request, token: str, change: Callable[[], Any], fallback: str
    ) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            change()
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(back(form, token, fallback), 303)

    @app.post("/p/{token}/u/{handle}/follow")
    async def follow(request: Request, token: str, handle: str) -> Response:
        return await circle_change(
            request, token, lambda: service.follow(store, token, handle), f"/p/{token}/u/{handle}"
        )

    @app.post("/p/{token}/u/{handle}/unfollow")
    async def unfollow(request: Request, token: str, handle: str) -> Response:
        return await circle_change(
            request, token, lambda: service.unfollow(store, token, handle), f"/p/{token}/u/{handle}"
        )

    @app.post("/p/{token}/requests/{handle}")
    async def answer_request(request: Request, token: str, handle: str) -> Response:
        form = await request.form(max_files=0, max_fields=3)
        accept = form.get("answer") == "accept"
        return await circle_change(
            request, token, lambda: service.answer_follow(store, token, handle, accept), f"/p/{token}/people"
        )

    @app.post("/p/{token}/u/{handle}/together")
    async def together_ask(request: Request, token: str, handle: str) -> Response:
        """Ask @handle to study together (D127)."""
        return await circle_change(
            request,
            token,
            lambda: service.ask_together(store, token, handle, now=config.clock()),
            f"/p/{token}/u/{handle}",
        )

    @app.post("/p/{token}/together/{handle}")
    async def together_answer(request: Request, token: str, handle: str) -> Response:
        """Accept or decline @handle's ask, or stop studying together (D127)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        answer = str(form.get("answer") or "")
        try:
            if answer in ("accept", "decline"):
                service.answer_together(store, token, handle, answer == "accept", now=config.clock())
            else:
                service.end_together(store, token, handle)
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(back(form, token, f"/p/{token}/you#together"), 303)

    @app.post("/p/{token}/followers/{handle}/remove")
    async def remove_follower(request: Request, token: str, handle: str) -> Response:
        return await circle_change(
            request, token, lambda: service.remove_follower(store, token, handle), f"/p/{token}/people"
        )

    def share_draft(subscription: service.Subscription, course: str, **more: str) -> dict:
        """A share form's start (D141): the course asked for by the link that opened it
        (a course's page, a week), else the one being studied, so that sharing takes
        no typing; what else the link carried, cut to the fields' lengths."""
        names = service.course_names(subscription)
        chosen = course[:80] if course in names else service.share_course(subscription, config.clock())
        return {"course": chosen, **{k: v[:120] for k, v in more.items() if v}}

    @app.get("/p/{token}/explain", response_class=HTMLResponse)
    def explain_form(request: Request, token: str, course: str = "", concept: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "explain.html",
            token=token,
            draft=share_draft(subscription, course, concept=concept),
            profile=service.profile_of(store, token),
            tab="community",
        )

    @app.post("/p/{token}/explain", response_class=HTMLResponse)
    async def explain_save(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        profile = service.profile_of(store, token)
        if int(request.headers.get("content-length") or 0) > MAX_POST_UPLOAD:
            error = service.translate("These photos are too large together; send fewer or smaller ones.")
            return page(
                request,
                "explain.html",
                413,
                token=token,
                draft={},
                profile=profile,
                error=error,
                tab="community",
            )
        form = await request.form(max_files=service.social.MAX_PHOTOS, max_fields=10)
        fields = {k: str(v) for k, v in form.items() if not isinstance(v, UploadFile)}
        photos = [await f.read() for f in form.getlist("photos") if isinstance(f, UploadFile) and f.filename]
        try:
            post = service.post_explanation(store, subscription, fields, photos, now=config.clock())
        except service.ServiceError as error:
            return page(
                request,
                "explain.html",
                400,
                token=token,
                draft=fields,
                profile=profile,
                error=str(error),
                tab="community",
            )
        service.log_event(store, token, "explained", post.visibility)
        return RedirectResponse(f"/p/{token}/post/{post.id}?saved={_posted(post)}", 303)

    @app.get("/p/{token}/notes", response_class=HTMLResponse)
    def notes_library(
        request: Request,
        token: str,
        course: str = "",
        uni: str = "",
        prog: str = "",
        sort: str = "helpful",
        saved: str = "",
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        view = service.library_view(
            store,
            subscription,
            filters={"course": course, "uni": uni, "prog": prog},
            sort=sort,
            now=config.clock(),
        )
        return page(request, "notes.html", token=token, view=view, saved=_notice(saved), tab="community")

    @app.get("/p/{token}/notes/new", response_class=HTMLResponse)
    def notes_form(request: Request, token: str, group: str = "", course: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "notes_new.html",
            token=token,
            draft=share_draft(subscription, course, group=group[:40]),
            profile=service.profile_of(store, token),
            groups=service.note_groups(store, token),
            tab="community",
        )

    @app.post("/p/{token}/notes/new", response_class=HTMLResponse)
    async def notes_save(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        profile = service.profile_of(store, token)

        def again(status: int, error: str, draft: dict) -> HTMLResponse:
            return page(
                request,
                "notes_new.html",
                status,
                token=token,
                draft=draft,
                profile=profile,
                groups=service.note_groups(store, token),
                error=error,
                tab="community",
            )

        if int(request.headers.get("content-length") or 0) > MAX_NOTES_UPLOAD:
            return again(
                413,
                service.translate("These files are too large together; send fewer or smaller ones."),
                {},
            )
        most = service.social.MAX_NOTE_PHOTOS + service.social.MAX_NOTE_PDFS
        form = await request.form(max_files=most, max_fields=12)
        fields = {k: str(v) for k, v in form.items() if not isinstance(v, UploadFile)}
        uploads = [
            (str(f.filename), await f.read())
            for f in form.getlist("photos")
            if isinstance(f, UploadFile) and f.filename
        ]
        # One field takes both (D95): a PDF is told by its first bytes, not by its name.
        pdfs = [(name, data) for name, data in uploads if data.startswith(b"%PDF-")]
        photos = [data for _name, data in uploads if not data.startswith(b"%PDF-")]
        try:
            post = await run_in_threadpool(
                service.post_notes, store, subscription, fields, photos, pdfs=pdfs, now=config.clock()
            )
        except service.ServiceError as error:
            return again(400, str(error), fields)
        service.log_event(store, token, "notes", post.visibility)
        return RedirectResponse(f"/p/{token}/post/{post.id}?saved={_posted(post)}", 303)

    # ------------------------------------------------------------ study groups (D28)

    @app.get("/p/{token}/groups", response_class=HTMLResponse)
    def groups(request: Request, token: str, saved: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        view = service.groups_view(store, subscription, config.clock())
        return page(request, "groups.html", token=token, view=view, saved=_notice(saved), tab="community")

    @app.post("/p/{token}/groups", response_class=HTMLResponse)
    async def group_create(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        fields = {k: str(v) for k, v in form.items()}
        try:
            group = service.create_group(store, token, fields, now=config.clock())
        except service.ServiceError as error:
            view = service.groups_view(store, subscription, config.clock())
            return page(
                request,
                "groups.html",
                400,
                token=token,
                view=view,
                error=str(error),
                draft=fields,
                tab="community",
            )
        service.log_event(store, token, "group", "created")
        return RedirectResponse(f"/p/{token}/groups/{group.id}?saved=group", 303)

    def group_page(
        request: Request, token: str, group_id: str, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.group_view(store, subscription, group_id, config.clock())
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this group is not, or no longer, yours"),
                token=token,
            )
        if view.get("invite"):
            view["link"] = invite_link(request, view["invite"])
        return page(request, "group.html", status, token=token, view=view, tab="community", **extra)

    # -- invitation links (D40) ---------------------------------------------------

    def invite_link(request: Request, code: str) -> str:
        return f"{base(request)}/g/{code}"

    @app.get("/g/{code}", response_class=HTMLResponse)
    def invitation(request: Request, code: str) -> HTMLResponse:
        """An invitation link, as anyone who opens it sees it: the group, and how to
        join with one's own plan (this device's, remembered by pwa.js, or another)."""
        view = service.invitation_view(store, code)
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this invitation link does not work any more"),
            )
        return page(request, "invitation.html", invite=view)

    @app.get("/c/{code}", response_class=HTMLResponse)
    def class_page(request: Request, code: str) -> HTMLResponse:
        """A class's link, as anyone who opens it sees it (D104): the courses and their
        topics, and how to take them into one's own plan."""
        view = service.class_page_view(store, code)
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this class link does not work any more"),
            )
        # D285: an opening by a person counted for the class link's maker; a chat app's preview is not.
        service.class_link_opened(store, code, request.headers.get("user-agent", ""))
        here = base(request)
        return page(
            request,
            "class.html",
            view=view,
            url=f"{here}/c/{code}",
            picture=f"{here}/static/icons/icon-512.png",
        )

    @app.get("/p/{token}/join/{code}", response_class=HTMLResponse)
    def join_page(request: Request, token: str, code: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.invitation_view(store, code)
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this invitation link does not work any more"),
                token=token,
            )
        return page(
            request,
            "join.html",
            token=token,
            invite=view,
            profile=service.profile_of(store, token),
            tab="community",
        )

    @app.post("/p/{token}/join/{code}", response_class=HTMLResponse)
    def join_group(request: Request, token: str, code: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            group_id = service.join_group_by_code(store, token, code, now=config.clock())
        except service.ServiceError as error:
            view = service.invitation_view(store, code)
            return page(
                request,
                "join.html" if view else "message.html",
                400,
                token=token,
                invite=view,
                profile=service.profile_of(store, token),
                error=str(error),
                title=service.translate("Not found"),
                message=str(error),
                tab="community",
            )
        service.log_event(store, token, "group", "joined by link")
        return RedirectResponse(f"/p/{token}/groups/{group_id}?saved=joined_group", 303)

    @app.post("/p/{token}/join")
    async def join_pasted(request: Request, token: str) -> Response:
        """An invitation pasted on the Groups page: the link or its code."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        code = service.invite_code_from(str(form.get("code") or ""))
        if not code:
            return RedirectResponse(f"/p/{token}/groups?saved=bad_invite", 303)
        return RedirectResponse(f"/p/{token}/join/{code}", 303)

    @app.post("/p/{token}/groups/{group_id}/link")
    async def group_link(request: Request, token: str, group_id: str) -> Response:
        """Make the group's invitation link, or (the owner) replace it."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        try:
            service.group_invite_code(store, token, group_id, renew=form.get("renew") == "1")
        except service.ServiceError as error:
            return group_page(request, token, group_id, 400, error=str(error))
        return RedirectResponse(f"/p/{token}/groups/{group_id}#invite", 303)

    @app.get("/p/{token}/groups/{group_id}", response_class=HTMLResponse)
    def group(request: Request, token: str, group_id: str, saved: str = "") -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        return group_page(request, token, group_id, saved=_notice(saved))

    async def group_change(
        request: Request, token: str, group_id: str, change: Callable[[dict], Any], done: str
    ) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        fields = {k: str(v) for k, v in form.items()}
        try:
            change(fields)
        except service.ServiceError as error:
            return group_page(request, token, group_id, 400, error=str(error), draft=fields)
        return RedirectResponse(done, 303)

    @app.post("/p/{token}/groups/{group_id}/invite", response_class=HTMLResponse)
    async def group_invite(request: Request, token: str, group_id: str) -> Response:
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.invite_to_group(
                store, token, group_id, f.get("handle", ""), now=config.clock()
            ),
            f"/p/{token}/groups/{group_id}?saved=invited",
        )

    @app.post("/p/{token}/spark")
    async def spark_answer(request: Request, token: str) -> Response:
        """D290: the answer to Spark's question, kept in the plan; Today again, at the question,
        which now shows Spark's reply. In place where scripts run."""
        form = await request.form()
        subscription = load(token)
        if subscription is None:
            return missing(request)
        course, mood = str(form.get("course", ""))[:200], str(form.get("mood", ""))[:10]
        try:
            service.update_subscription(
                store, token, lambda current: service.answer_spark(current, course, mood, config.clock())
            )
        except service.InvalidInput:
            return RedirectResponse(f"/p/{token}", status_code=303)
        return RedirectResponse(f"/p/{token}#spark-checkin", status_code=303)

    @app.post("/p/{token}/groups/{group_id}/settings", response_class=HTMLResponse)
    async def group_settings(request: Request, token: str, group_id: str) -> Response:
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.change_group(store, token, group_id, f),
            f"/p/{token}/groups/{group_id}?saved=group_saved",
        )

    @app.post("/p/{token}/groups/{group_id}/remove/{handle}", response_class=HTMLResponse)
    async def group_remove(request: Request, token: str, group_id: str, handle: str) -> Response:
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.remove_from_group(store, token, group_id, handle),
            f"/p/{token}/groups/{group_id}",
        )

    # D204: the group's list, written and ticked off by its members.
    @app.post("/p/{token}/groups/{group_id}/list", response_class=HTMLResponse)
    async def group_list_add(request: Request, token: str, group_id: str) -> Response:
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.add_group_line(store, token, group_id, f, now=config.clock()),
            f"/p/{token}/groups/{group_id}#list",
        )

    @app.post("/p/{token}/groups/{group_id}/list/clear", response_class=HTMLResponse)
    async def group_list_clear(request: Request, token: str, group_id: str) -> Response:
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.clear_group_lines(store, token, group_id),
            f"/p/{token}/groups/{group_id}#list",
        )

    @app.post("/p/{token}/groups/{group_id}/list/{line_id}/{what}", response_class=HTMLResponse)
    async def group_list_line(
        request: Request, token: str, group_id: str, line_id: str, what: str
    ) -> Response:
        if what not in ("tick", "drop"):
            return missing(request)
        return await group_change(
            request,
            token,
            group_id,
            lambda f: service.change_group_line(store, token, group_id, line_id, what, now=config.clock()),
            f"/p/{token}/groups/{group_id}#list",
        )

    @app.post("/p/{token}/groups/{group_id}/answer", response_class=HTMLResponse)
    async def group_answer(request: Request, token: str, group_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        accept = form.get("answer") == "accept"
        try:
            joined = service.answer_group(store, token, group_id, accept, now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        if joined:
            service.log_event(store, token, "group", "joined")
            return RedirectResponse(f"/p/{token}/groups/{group_id}?saved=joined_group", 303)
        return RedirectResponse(f"/p/{token}/groups", 303)

    @app.post("/p/{token}/groups/{group_id}/leave")
    def group_leave(request: Request, token: str, group_id: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.leave_group(store, token, group_id)
        service.log_event(store, token, "group", "left")
        return RedirectResponse(f"/p/{token}/groups?saved=left_group", 303)

    # ------------------------------------------------------------ flashcards (D29)

    def cards_page(
        request: Request, subscription: service.Subscription, course: str, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        course = course[:80]
        if course and service.class_cards_waiting(store, subscription, course):
            # D276: the class's new cards, given as the course's cards are opened.
            fresh = noted(
                subscription,
                lambda current: service.take_class_cards(store, current, course, config.clock())[0],
            )
            subscription = fresh or subscription
        view = service.cards_view(store, subscription, config.clock(), course=course)
        why_tip = service.tip_here(subscription, "cards", config.clock())  # D135
        return page(
            request,
            "cards.html",
            status,
            token=subscription.token,
            view=view,
            why_tip=why_tip,
            # D138: who writes cards from notes here: the model (checked) or the rules.
            ai_cards=service.cards_by_ai(subscription),
            ai_offer=service.ai_cards_offer(subscription),
            # The owner ("why is it all empty here?"): the games under the decks, where the column was empty.
            games=service.games_view(store, subscription) if not course else None,
            class_deck=service.class_deck_view(store, subscription, course),  # D276
            tab="cards",
            **extra,
        )

    # -- a course's topics, from its syllabus, shared with classmates (D81) ----------

    TOPIC_NOTICES = {
        "saved": "Topics saved.",
        "cleared": "Topics removed.",
        "taken": "Your classmate's topics are now yours. Change them as you like.",
    }

    @app.get("/p/{token}/topics")
    def topics_list(request: Request, token: str) -> Response:
        # The courses' topics live in the Courses section now (D88).
        if load(token) is None:
            return missing(request)
        return RedirectResponse(f"/p/{token}/courses", 302)

    # -- Courses: each course's weeks, workload, cards and materials (D86-D88) -------

    COURSE_NOTICES = {
        "exam": "Saved. The plan has changed to match.",
        "credits": "Credits saved.",
        "link": "Link added.",
        "unlinked": "Link removed.",
        "class": NETWORK_NOTICES["class"],  # D392
        # D163
        "moodle": "Linked to its page on Moodle.",
        "moodle_site": "Your Moodle is saved: now find the course on it.",
        "moodle_off": "No longer linked to Moodle.",
        # D208
        "read": "Read from Moodle: the course's study plan is below.",
        # D256
        "document": "Document read: its text is with the course's files, for flashcards and the tutor.",
        "document_topics": "Document read: its program is on your weeks, its text with the course's files.",
        "document_off": "Document removed.",
    }
    # D174: a course's materials page.
    MATERIAL_NOTICES = {
        "moved": "Moved.",
        "removed": "Removed.",
        "source_off": "Those materials are removed; your own links stay.",
    }

    @app.get("/p/{token}/courses", response_class=HTMLResponse)
    def courses_list(
        request: Request, token: str, imported: int = -1, saved: str = "", view: str = ""
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        moodle_look(subscription)  # D214
        courses = service.courses_view(store, subscription, config.clock())
        notice = (
            service.translate_plural(
                "Program saved for {n} course.", "Program saved for {n} courses.", imported
            )
            if imported >= 0
            else None
        )
        class_link = service.class_link_view(store, subscription)
        return page(
            request,
            "courses.html",
            token=token,
            cards_due=service.cards_due(store, subscription, config.clock()),  # D242: the cards, in Courses
            moodle_guide=service.moodle_guide_view(subscription, store=store, now=config.clock()),  # D209
            hub=service.plan_hub(store, subscription, config.clock()),  # D213
            found=service.classes_found(store, subscription),  # D392
            # D214: this week, course by course (C), or the whole semester (B)
            view="semester" if view == "semester" else "week",
            semester=service.semester_view(store, subscription, config.clock())
            if view == "semester"
            else None,
            moodle_list=service.moodle_list(subscription),
            courses=courses,
            # D217: each course's memory rank on its card
            course_ranks={
                c["course"].casefold(): c["rank"]
                for c in (service.memory_ranks(subscription, config.clock()) or {}).get("courses", [])
                if c["rank"]
            },
            tab="courses",
            saved=notice or (_notice(saved) if saved else None),
            class_link=class_link,
            class_url=f"{base(request)}/c/{class_link['code']}" if class_link["code"] else None,
        )

    # -- a class's link: one student's courses, taken by the whole class (D104) --------

    @app.post("/p/{token}/class-link")
    async def class_link_change(request: Request, token: str) -> Response:
        """Make the plan's class link, make a new one in its place, or stop it."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2)
        action = str(form.get("action") or "make")
        try:
            if action == "whatsapp":
                # D285: the class invited in one tap: the link made if need be, WhatsApp opened with it.
                invite = service.class_invite(store, subscription, lambda code: f"{base(request)}/c/{code}")
                service.log_event(store, token, "class link", action)
                return RedirectResponse(invite, 303)
            if action == "stop":
                service.stop_class_link(store, subscription)
            else:
                service.make_class_link(store, subscription, renew=action == "renew", now=config.clock())
        except service.ServiceError as error:
            return page(
                request,
                "courses.html",
                400,
                token=token,
                courses=service.courses_view(store, subscription, config.clock()),
                tab="courses",
                error=str(error),
                class_link=service.class_link_view(store, subscription),
                class_url=None,
            )
        service.log_event(store, token, "class link", action)
        return RedirectResponse(f"/p/{token}/courses#class", 303)

    @app.post("/p/{token}/class-paste")
    async def class_paste(request: Request, token: str) -> Response:
        """A class link pasted on Courses: the link or its code."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        found = re.search(r"(?:^|/c/)([A-Za-z0-9_-]{12})(?:[/?#]|$)", str(form.get("code") or "").strip())
        if not found:
            return RedirectResponse(f"/p/{token}/courses?saved=bad_class#class", 303)
        return RedirectResponse(f"/p/{token}/class/{found.group(1)}", 303)

    def class_take_page(
        request: Request, subscription: service.Subscription, code: str, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        view = service.class_take_view(store, subscription, code)
        if view is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this class link does not work any more"),
                token=subscription.token,
            )
        return page(
            request, "class_take.html", status, token=subscription.token, view=view, tab="courses", **extra
        )

    @app.get("/p/{token}/class/{code}", response_class=HTMLResponse)
    def class_take(request: Request, token: str, code: str, next: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        # From the first run's class step (D107): back to it once the topics are taken.
        then = back({"next": next}, token, "")
        return class_take_page(request, subscription, code, next=then)

    @app.post("/p/{token}/class/{code}", response_class=HTMLResponse)
    async def class_take_save(request: Request, token: str, code: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=61)
        picks = {int(str(v)) for v in form.getlist("take") if str(v).isdigit()}
        then = back(form, token, "")
        try:
            entries = service.take_class_program(store, subscription, code, picks)
            service.update_subscription(store, token, lambda now: service.with_class_program(now, entries))
        except service.ServiceError as error:
            return class_take_page(request, subscription, code, 400, error=str(error), next=then)
        service.log_event(store, token, "topics", "class")
        return RedirectResponse(then or f"/p/{token}/courses?imported={len(entries)}", 303)

    # -- a semester's program in one document, pasted or as a PDF (D90) --------------

    def program_page(
        request: Request,
        subscription: service.Subscription,
        status: int = 200,
        text: str | None = None,
        note: str | None = None,
        **extra: Any,
    ) -> HTMLResponse:
        view = service.program_view(store, subscription, text, note)
        token = subscription.token
        return page(request, "program.html", status, token=token, view=view, tab="courses", **extra)

    @app.get("/p/{token}/courses/import", response_class=HTMLResponse)
    def program(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return program_page(request, subscription)

    @app.post("/p/{token}/courses/import", response_class=HTMLResponse)
    async def program_read(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=80)
        pasted = form.get("text")
        # A browser sends a text box's line breaks as CRLF: the text is compared, for
        # the save's fingerprint, with them made plain again.
        text = service.program_text(pasted if isinstance(pasted, str) else "")
        upload = form.get("pdf")
        note = None
        if isinstance(upload, UploadFile) and upload.filename:
            data = await upload.read(service.PDF_MOST + 1)
            await upload.close()
            try:
                text, note = await run_in_threadpool(service.pdf_text, data)
            except service.ServiceError as error:
                return program_page(request, subscription, 400, error=str(error))
            text = service.program_text(text)
            del data  # the file is not kept (D90)
        elif form.get("action") == "save" and form.get("digest") == service.digest(text):
            choices = {
                int(key[7:]): int(str(value))
                for key, value in form.items()
                if key.startswith("course-") and key[7:].isdigit() and str(value).isdigit()
            }
            saved = [0]

            def save(current: service.Subscription) -> service.Subscription:
                changed, saved[0] = service.save_program(
                    store, current, text, choices, share=bool(form.get("share")), now=config.clock()
                )
                return changed

            try:
                service.update_subscription(store, token, save)
            except service.ServiceError as error:
                return program_page(request, subscription, 400, text=text, error=str(error))
            service.log_event(store, token, "topics", "semester")
            return RedirectResponse(f"/p/{token}/courses?imported={saved[0]}", 303)
        if not text.strip():
            message = service.translate("Choose the program's PDF or paste its text.")
            return program_page(request, subscription, 400, error=message)
        return program_page(request, subscription, text=text, note=note)

    # D369: a week's summary and flashcards, made because the student asked, after the page has answered; the
    # page follows them. Kept here, not in the store: a server that starts again is asked again.
    making: dict[tuple[str, int, str], datetime | None] = {}  # None while made, else when it failed
    making_lock = threading.Lock()

    def making_weeks(token: str, index: int) -> list[str]:
        with making_lock:
            return [week for who, course, week in making if (who, course) == (token, index)]

    def making_state(token: str, index: int, week: str) -> str:
        """ "going", "failed", or "" for a week that nobody asked for or that is there."""
        with making_lock:
            asked = making.get((token, index, week), "")
        return "" if asked == "" else "going" if asked is None else "failed"

    def make_week(token: str, index: int, week: str) -> None:
        made: dict = {}
        try:
            with writers:
                made = service.make_week(store, token, index, config.clock(), week=week)
        except Exception as error:
            LOG.warning("a week's summary and cards were not made: %s", type(error).__name__)
            service.record_error(
                store,
                source="server",
                route="week",
                kind=type(error).__name__,
                message=str(error)[:300],
                detail="",
                now=config.clock(),
            )
        with making_lock:
            if made.get("summary") or made.get("cards"):
                making.pop((token, index, week), None)
            else:
                making[token, index, week] = config.clock()

    @app.post("/p/{token}/courses/{index}/create")
    async def course_create(request: Request, token: str, index: int) -> Response:
        """D369: a week's summary and cards asked for, or the class's taken; `on` says yes to AI first."""
        subscription = load(token)
        if subscription is None or not 0 <= index < len(service.topic_courses(subscription)):
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        week = str(form.get("week") or "")[:10]
        makes = service.weeks_to_make(store, subscription, service.topic_courses(subscription)[index])
        if week not in makes:
            return RedirectResponse(f"/p/{token}/courses/{index}", 303)
        if form.get("on") == "1":
            service.update_subscription(store, token, lambda current: service.set_ai(current, True))
        with making_lock:
            start = making.get((token, index, week), "") is not None
            if start:
                making[token, index, week] = None
        if start and (read_inline or makes[week]["kind"] == "class"):  # the class's: no call, at once
            await run_in_threadpool(make_week, token, index, week)
        elif start:
            threading.Thread(target=make_week, args=(token, index, week), daemon=True).start()
        return RedirectResponse(f"/p/{token}/courses/{index}?week={week}#m{week}", 303)

    @app.get("/p/{token}/courses/{index}/creating")
    def course_creating(token: str, index: int, week: str = "") -> Response:
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        return JSONResponse({"going": making_state(token, index, week[:10]) == "going"})

    # D399: what a course's topics rest on. Asked of the small model by the first page of the class that is
    # looked at, and by none of the pages after it; the student goes on reading meanwhile.
    def read_threads(token: str, index: int) -> str:
        try:
            with writers:
                return service.read_threads(store, token, index, config.clock())
        except service.ServiceError:
            return ""

    def in_course(token: str, index: int) -> service.Subscription | None:
        subscription = load(token)
        named = subscription is not None and 0 <= index < len(service.topic_courses(subscription))
        return subscription if named else None

    @app.post("/p/{token}/courses/{index}/threads")
    async def course_threads(request: Request, token: str, index: int) -> Response:
        """The constellation with its threads; 202 while another page has them read, 204 for none."""
        if in_course(token, index) is None:
            return JSONResponse({"message": "no such course"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        said = await run_in_threadpool(read_threads, token, index)
        if said != "read":
            return Response(status_code=202 if said == "wait" else 204)
        subscription = load(token)
        assert subscription is not None
        view = service.course_view(store, subscription, index, config.clock())
        asked = service.week_questions(store, subscription, view["course"])
        return page(request, "_constellation_part.html", token=token, view=view, questions=asked)

    @app.get("/p/{token}/courses/{index}/threads/{topic}", response_class=HTMLResponse)
    def course_thread_form(request: Request, token: str, index: int, topic: str) -> HTMLResponse:
        """What one topic rests on, to put right: in its card where there is a script, else a page."""
        subscription = in_course(token, index)
        form = (
            service.thread_form(store, subscription, index, topic[:20], config.clock())
            if subscription
            else None
        )
        if form is None:
            return missing(request)
        part = request.headers.get("x-requested-with") == "fetch"
        name = "_threads_form.html" if part else "threads.html"
        return page(request, name, token=token, form=form, tab="courses")

    @app.post("/p/{token}/courses/{index}/threads/{topic}")
    async def course_thread_say(request: Request, token: str, index: int, topic: str) -> Response:
        subscription = in_course(token, index)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=80)
        on = {str(value)[:20] for value in form.getlist("on")}
        if not service.say_threads(store, subscription, index, topic[:20], on, config.clock()):
            return missing(request)
        if request.headers.get("x-requested-with") == "fetch":
            return Response(status_code=204)
        return RedirectResponse(f"/p/{token}/courses/{index}#constellation", 303)

    def course_page(
        request: Request, subscription: service.Subscription, index: int, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        try:
            view = service.course_view(store, subscription, index, config.clock())
        except service.ServiceError:
            return missing(request)
        # Its exam, changed here (D103): the row the setting up form has for it.
        values = service.setup_view(subscription)
        exam = values["subjects"][index] if index < len(values["subjects"]) else None
        # Its tests the timetable does not show (D194), and where they are changed.
        tests = next(
            (
                {**c, "n": n}
                for n, c in enumerate(service.tests_view(subscription, config.clock())["courses"], 1)
                if c["course"].casefold() == view["course"].casefold()
            ),
            None,
        )
        return page(
            request,
            "course.html",
            status,
            token=subscription.token,
            view=view,
            tests=tests,
            why_tip=service.tip_here(subscription, "course", config.clock(), course=view["course"]),  # D135
            todo=service.todo_view(subscription, config.clock(), course=view["course"]),  # D202
            # D208: the course's study plan read from Moodle, and the key that reads it.
            plan=service.study_plan_view(subscription, index, config.clock(), store=store),
            # D392: the class of its lectures, found or known
            found=[x for x in service.classes_found(store, subscription) if x["index"] == index],
            known=service.class_known(store, subscription, view["course"]),
            moodle_key=service.moodle_key_view(subscription),
            moodle_list=service.moodle_list(subscription),  # D211: the courses the key found
            # D214: why Moodle could not be read for this course, with the ways out; D215: or
            # where its reading stands, queued or under way
            moodle_state=service.moodle_reading(store, subscription, view["course"], config.clock()),
            # D240: the course's room: its classmates, their questions and the tutor.
            room=service.course_room(store, subscription, view["course"], config.clock()),
            documents=service.course_documents(store, subscription, view["course"]),  # D256
            summaries=service.week_summaries(store, subscription, view["course"]),  # D260
            questions=service.week_questions(store, subscription, view["course"]),  # D360
            ai_paused=service.ai_paused_note(store, subscription, config.clock()),  # D312
            makes=service.weeks_to_make(store, subscription, view["course"]),  # D369
            making={
                w: making_state(subscription.token, index, w) for w in making_weeks(subscription.token, index)
            },
            willing=service.ai_on(subscription),
            tab="courses",
            exam_row=exam,
            values=values,
            **extra,
        )

    # D211: a course's files read after the page has answered. D215 (the owner, on the demo's free
    # host with their own Moodle: a 502 on "Plan all my courses"): the page waits for nothing on
    # Moodle. Every course to read, by a tap or by the daily look (D214), goes in one queue that one
    # reader per process works through, a course at a time, each with a few downloads at once, so
    # readings never pile up in a small server's memory and no request waits on a slow Moodle. A
    # course already queued or being read is not queued twice. Tests read at once
    # (`config.moodle_inline`, which follows `config.background` unless set; AUDIT 147: the demo,
    # which turns `background` off for its feeds, read inline too, and still could time out).
    reading_now: set[tuple[str, int]] = set()
    reading_lock = threading.Lock()
    reading_queue: queue.Queue[tuple[str, int, bool, contextvars.Context]] = queue.Queue()
    reader_started = threading.Event()

    def study_after(token: str, index: int) -> None:
        """D369: what the class already had made of a course's weeks, offered once its files are read; nothing
        is made here. A failure is the owner's to read, not a reading that stopped."""
        try:
            service.offers_of_class(store, token, index, config.clock())
        except Exception as error:
            LOG.warning("the class's summaries and cards were not offered: %s", type(error).__name__)
            service.record_error(
                store,
                source="server",
                route="auto-study",
                kind=type(error).__name__,
                message=str(error)[:300],
                detail="",
                now=config.clock(),
            )

    def read_one(token: str, index: int, again: bool) -> None:
        """A course's plan from its files' names, then its files read. A refusal is kept on the
        course, except on the daily look, whose plan then stays as it was."""
        try:
            try:
                summary = service.plan_moodle_course(
                    store,
                    token,
                    index,
                    call=config.moodle_call,
                    fetch=config.fetch_file,
                    now=config.clock(),
                    again=again,
                )
            except service.ServiceError as error:
                if not again:
                    brought("course", why=service.brought_why(error))
                    service.keep_moodle_refusal(
                        store, token, index, service.moodle_refusal(error), config.clock()
                    )
                return
            if not again:
                brought("course")
            if summary["pending"]:
                service.read_moodle_files(
                    store,
                    token,
                    index,
                    call=config.moodle_call,
                    fetch=config.fetch_file,
                    clock=config.clock,
                )
            study_after(token, index)
        except Exception as error:  # kept for the owner; the course says it stopped
            LOG.warning("a course's files were not read: %s", type(error).__name__)
            service.record_error(
                store,
                source="server",
                route="moodle-read",
                kind=type(error).__name__,
                message=str(error)[:300],
                detail="",
                now=config.clock(),
            )
            if not again:
                service.moodle_stopped(store, token, index, config.clock())
        finally:
            with reading_lock:
                reading_now.discard((token, index))

    def reader() -> None:
        while True:
            token, index, again, context = reading_queue.get()
            context.run(read_one, token, index, again)  # in the language of the tap that queued it

    read_inline = config.moodle_inline if config.moodle_inline is not None else not config.background

    def plan_from_moodle(token: str, indices: list[int], *, again: bool = False) -> list[int]:
        """The courses to read from Moodle, queued; each says at once that it waits its turn
        (D213). Returns the courses queued."""
        with reading_lock:
            chosen = [i for i in indices if (token, i) not in reading_now]
            reading_now.update((token, i) for i in chosen)
        if not chosen:
            return []
        if read_inline:
            for index in chosen:
                read_one(token, index, again)
            return chosen
        if not again:
            for index in chosen:
                service.queue_moodle_course(store, token, index, config.clock())
        context = contextvars.copy_context()
        for index in chosen:
            reading_queue.put((token, index, again, context))
        with reading_lock:
            if not reader_started.is_set():
                threading.Thread(target=reader, name="cps-moodle", daemon=True).start()
                reader_started.set()
        return chosen

    def moodle_round() -> int:
        """D259: each plan's courses to read from Moodle, queued without the student, each in its
        plan's language; the number of courses queued."""
        queued = 0
        for look in service.moodle_round(store, config.clock(), call=config.moodle_call):
            chosen = service.activate_language(look.lang)
            try:
                if look.first:
                    queued += len(plan_from_moodle(look.token, look.first))
                if look.again:
                    queued += len(plan_from_moodle(look.token, look.again, again=True))
            finally:
                service.deactivate_language(chosen)
        return queued

    app.state.moodle_round = moodle_round  # the tests' way to run a look at once

    # D214 (AUDIT 144): once a day, when the student opens Today or Courses, the courses planned
    # from Moodle are looked at again, in the queue above, so a teacher's new slides reach the
    # plan without a tap; a course whose files did not change keeps its plan, at no cost.
    looked_at: dict[str, str] = {}

    def moodle_look(subscription: service.Subscription) -> None:
        if read_inline:
            return
        now = config.clock()
        day = now.date().isoformat()
        token = subscription.token
        if looked_at.get(token) == day:
            return
        due = service.moodle_due(subscription, now)
        if not due:
            return
        if len(looked_at) > 10_000:
            looked_at.clear()
        looked_at[token] = day
        plan_from_moodle(token, due, again=True)

    # D308, AUDIT 250: a game opened with courses whose PDFs were never looked at for figures, or whose
    # lectures were read by their first pages alone (D360), starts that look itself, once in ten minutes;
    # and a PDF added by hand is cut after the answer, so that no request waits on it. Both are followed by
    # the page (`play_figures_looking`).
    figures_asked: dict[str, datetime] = {}
    cutting: Counter[str] = Counter()

    def look_for_figures(subscription: service.Subscription, course: str = "") -> None:
        due, token, now = service.figures_due(store, subscription), subscription.token, config.clock()
        names = service.topic_courses(subscription)
        due.sort(key=lambda index: names[index].casefold() != course.casefold())  # D327: the one asked for
        if not due or now - figures_asked.get(token, datetime.min.replace(tzinfo=UTC)) < timedelta(
            minutes=10
        ):
            return
        if len(figures_asked) > 10_000:
            figures_asked.clear()
        figures_asked[token] = now
        plan_from_moodle(token, due, again=True)

    def cut_added(subscription: service.Subscription, course: str, name: str, body: bytes) -> None:
        try:
            service.add_figures_file(store, subscription, course, name, body, config.clock())
        except Exception as error:
            LOG.warning("a PDF added for the figures was not cut: %s", type(error).__name__)
        finally:
            cutting.subtract([subscription.token])

    @app.post("/p/{token}/courses/{index}/moodle/read")
    async def course_moodle_read(request: Request, token: str, index: int) -> Response:
        """D208: the course read from Moodle with the student's key, and its study plan made.
        D211: the plan from the files' names shows at once; the files are read after, in the
        background, the page showing how far."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2)
        if not 0 <= index < len(service.topic_courses(subscription)):
            return missing(request)
        # D214: a refusal stays on the course, with the ways out, not on a page of its own. D215: the
        # course is queued and read in the background; its page follows it, and says a refusal.
        course = service.topic_courses(subscription)[index]
        plan_from_moodle(token, [index])
        if form.get("back") == "guide":
            return RedirectResponse(f"/p/{token}/guide/moodle#step-read", 303)
        if form.get("back") == "courses":
            return RedirectResponse(f"/p/{token}/courses#course-{index}", 303)
        # The plan, once there is one (at once where reading is not in the background); else the
        # course's Moodle card, which follows the reading or says why Moodle refused.
        now_kept = load(token) or subscription
        planned = service.course_key(course) in (now_kept.options.get("study_plans") or {})
        state = service.moodle_reading(store, now_kept, course, config.clock()) or {}
        if state.get("error") or not planned:
            return RedirectResponse(f"/p/{token}/courses/{index}#moodle", 303)
        return RedirectResponse(f"/p/{token}/courses/{index}?saved=read#study-plan", 303)

    @app.post("/p/{token}/courses/{index}/missed")
    async def course_missed(request: Request, token: str, index: int) -> Response:
        """D343: which of a course's lectures so far the student missed, all at once."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=400)
        # A lecture in two halves is one value, its two starts; a week by its topics (D344), all of its.
        wanted = [at[:40] for x in form.getlist("at") for at in str(x)[:1500].split()]
        last, now = str(form.get("last") or ""), config.clock()

        def change(current: service.Subscription) -> service.Subscription:
            if last:
                return service.miss_last(current, index, int(last) if last.isdecimal() else 0, now=now)
            return service.set_missed(current, index, wanted, now=now)

        try:
            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "lecture", "missed")
        return RedirectResponse(back(form, token, f"/p/{token}/courses/{index}?missed=1#missed"), 303)

    @app.get("/p/{token}/missed", response_class=HTMLResponse)
    def skipped(request: Request, token: str, open: int = -1) -> HTMLResponse:
        """D344: every course's lectures so far, for the student to say in one place what they skipped."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        courses = service.skipped_view(store, subscription, config.clock())
        opened = courses[0]["index"] if len(courses) == 1 else open
        return page(request, "missed.html", token=token, tab="courses", courses=courses, opened=opened)

    @app.post("/p/{token}/courses/{index}/steps")
    async def course_steps(request: Request, token: str, index: int) -> Response:
        """D214: the steps of a course's week the student has done, saved as each is ticked."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=12)
        monday = str(form.get("monday") or "")
        kinds = [str(k) for k in form.getlist("step")][:8]
        try:
            service.update_subscription(
                store, token, lambda current: service.tick_unit_steps(current, index, monday, kinds)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/courses#course-{index}", 303)

    @app.post("/p/{token}/moodle/read-all")
    def moodle_read_all(request: Request, token: str) -> Response:
        """D211: every course linked to Moodle and not yet planned from its files, planned
        in one tap (the owner: "all the links from all courses")."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        indices = [
            c["index"]
            for c in service.moodle_guide_view(subscription, store=store, now=config.clock())["to_plan"]
        ]
        try:
            plan_from_moodle(token, indices)
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/guide/moodle#step-read", 303)

    @app.post("/p/{token}/moodle/find")
    def moodle_find(request: Request, token: str) -> Response:
        """D211: the student's courses on Moodle read again with their key, the new ones linked."""
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.find_moodle_courses(
                    current, call=config.moodle_call, now=config.clock()
                ),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/guide/moodle#step-link", 303)

    @app.get("/p/{token}/moodle/reading")
    def moodle_reading_state(request: Request, token: str) -> Response:
        """D211: how far the reading of each course's files is, for the pages that show it."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"courses": [], "reading": False}, status_code=404)
        view = service.moodle_readings(store, subscription, config.clock())  # in the plan's language
        return JSONResponse(view, headers={"Cache-Control": "no-store"})

    # D216 (AUDIT 146): where the student's Moodle is, asked of the Moodle as the address is typed,
    # so the link to its Security keys lands there. Each site's answer is kept ten minutes, a plan
    # asks at most 120 times an hour (a field typed in), and guesses from its university once.
    where_answers: dict[str, tuple[datetime, dict]] = {}
    where_asks = Limiter(120, 3600.0)
    guessed: dict[str, dict | None] = {}

    def moodle_probe(site: str) -> Any:
        return (config.moodle_probe or service.moodle_public_config)(site)

    def where_is(text: str, tz: str) -> dict:
        now = config.clock()
        key = f"{service.current_language()} {tz} {text.strip().lower()}"
        kept = where_answers.get(key)
        if kept and now - kept[0] < timedelta(minutes=10):
            return kept[1]
        # D309: a university's name is an answer too.
        found = service.moodle_of_university(text, tz, moodle_probe) or service.moodle_where(
            text, moodle_probe
        )
        if len(where_answers) > 2_000:
            where_answers.clear()
        where_answers[key] = (now, found)
        return found

    @app.get("/p/{token}/moodle/where")
    def moodle_where(request: Request, token: str, site: str = "", guess: int = 0) -> Response:
        """D216: the student's Moodle from what they typed, checked with the Moodle itself; with
        `guess`, the first Moodle found at the usual addresses of their university's domains."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"found": False}, status_code=404)
        if not where_asks.allow(token):
            return JSONResponse({"found": False}, status_code=429)
        if guess:
            if token not in guessed:
                sites = service.moodle_guesses(store, token, subscription.options["tz"])
                guessed[token] = service.moodle_guess(sites, moodle_probe)
            found = guessed[token] or {"found": False}
        else:
            found = where_is(site[:500], subscription.options["tz"])
        return JSONResponse(found, headers={"Cache-Control": "no-store"})

    @app.post("/p/{token}/moodle/site")
    async def moodle_site_kept(request: Request, token: str) -> Response:
        """D216: the Moodle's address kept before its key, for a page without its script: the
        page comes back with the link to its Security keys, checked with the Moodle."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        text = str(form.get("site") or "")[:500]
        found = await run_in_threadpool(where_is, text, subscription.options["tz"])
        if not found.get("site"):
            return key_refused(request, token, str(form.get("back") or ""), found["says"], text)
        service.update_subscription(
            store, token, lambda current: service.keep_moodle_site(current, str(found["site"]))
        )
        return RedirectResponse(key_back(token, str(form.get("back") or ""), "#moodle-key"), 303)

    def key_back(token: str, back: str, anchor: str = "") -> str:
        """Where a form of the key returns to: a course, the guide, the first run, Connections."""
        if re.fullmatch(r"\d{1,2}", back):
            return f"/p/{token}/courses/{back}#moodle"
        if back == "guide":
            return f"/p/{token}/guide/moodle#step-key"
        if back == "start":
            return f"/p/{token}/start/moodle"
        return f"/p/{token}/connections{anchor or '#moodle-key'}"

    def key_refused(request: Request, token: str, back: str, error: str, site: str) -> HTMLResponse:
        """D216: a key or an address refused, said on the page it was given on with what was typed,
        where that page can say it (the first run, the guide); elsewhere on a page of its own."""
        subscription = load(token)
        if subscription is not None and back == "start" and service.first_run(subscription) is not None:
            return first_run_page(request, subscription, "moodle", 400, key_error=error, key_site=site)
        if subscription is not None and back == "guide":
            guide = service.moodle_guide_view(subscription, store=store, now=config.clock())
            return page(
                request,
                "guide_moodle.html",
                400,
                token=token,
                guide=guide,
                moodle_key=guide["key"],
                key_error=error,
                key_site=site,
                tab="courses",
            )
        return refused(request, token, service.InvalidInput(error))

    @app.post("/p/{token}/moodle/key")
    async def moodle_key(request: Request, token: str) -> Response:
        """D208: the student's Moodle key, kept sealed once Moodle says it reads courses;
        or forgotten. D216: the courses it found and linked are then planned, without another
        tap ("Plan all my courses" stays for the ones linked later)."""
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        if form.get("action") == "forget":
            service.update_subscription(store, token, service.forget_moodle_key)
            service.log_event(store, token, "moodle_key", "forgotten")
            return RedirectResponse(f"/p/{token}/connections?key=forgotten#moodle-key", 303)
        text = str(form.get("key") or "")[:100]
        site = str(form.get("site") or "")[:500]  # D211: the Moodle's address, when not known yet
        back = str(form.get("back") or "")
        try:
            await run_in_threadpool(
                service.update_subscription,
                store,
                token,
                lambda current: service.connect_moodle_key(
                    current, text, call=config.moodle_call, now=config.clock(), site_text=site
                ),
            )
        except service.ServiceError as error:
            brought("moodle", why=service.brought_why(error))
            return key_refused(request, token, back, str(error), site)
        service.log_event(store, token, "moodle_key", "linked")
        brought("moodle")
        current = load(token)
        guide = service.moodle_guide_view(current, store=store, now=config.clock()) if current else None
        queued = plan_from_moodle(token, [c["index"] for c in guide["to_plan"]]) if guide else []
        if back == "start":  # D216: the first run goes on, saying what was found
            service.log_event(store, token, "first run", f"moodle {len(queued)}")
            return RedirectResponse(f"{run_on(token, 'moodle')}?moodle={len(queued)}", 303)
        if re.fullmatch(r"\d{1,2}", back):
            return RedirectResponse(f"/p/{token}/courses/{back}#moodle", 303)
        if back == "guide":  # D209: the guide's own step; D211: on to the courses it found
            return RedirectResponse(f"/p/{token}/guide/moodle#{'step-read' if queued else 'step-link'}", 303)
        return RedirectResponse(f"/p/{token}/connections?key=linked#moodle-key", 303)

    @app.get("/p/{token}/guide/moodle", response_class=HTMLResponse)
    def moodle_guide(request: Request, token: str) -> HTMLResponse:
        """D209: planning a course from Moodle, step by step, where the student is on it."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        guide = service.moodle_guide_view(subscription, store=store, now=config.clock())
        return page(
            request, "guide_moodle.html", token=token, guide=guide, moodle_key=guide["key"], tab="courses"
        )

    @app.post("/p/{token}/courses/{index}/document", response_class=HTMLResponse)
    async def course_document(request: Request, token: str, index: int) -> Response:
        """D256: a document of the course uploaded on its page, read in memory: its text kept
        with the course's files, never the file itself."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=2)
        upload = form.get("document")
        if not isinstance(upload, UploadFile) or not upload.filename:
            message = service.translate("Choose the document to upload.")
            return course_page(request, subscription, index, 400, error=message)
        name = upload.filename
        data = await upload.read(service.NOTES_FILE_MOST + 1)
        await upload.close()
        found: dict = {}

        def add(current: service.Subscription) -> service.Subscription:
            changed, summary = service.add_course_document(
                store, current, index, name, data, now=config.clock()
            )
            found.update(summary)
            return changed

        try:
            saved = await run_in_threadpool(service.update_subscription, store, token, add)
        except service.ServiceError as error:
            return course_page(request, subscription, index, 400, error=str(error))
        if saved is None:
            return missing(request)
        service.log_event(store, token, "document", "topics" if found.get("topics") else "text")
        done = "document_topics" if found.get("topics") else "document"
        return RedirectResponse(f"/p/{token}/courses/{index}?saved={done}#material", 303)

    @app.post("/p/{token}/courses/{index}/document/{doc}/delete")
    async def course_document_delete(request: Request, token: str, index: int, doc: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            service.remove_course_document(store, subscription, index, doc[:40])
        except service.ServiceError:
            return missing(request)
        return RedirectResponse(f"/p/{token}/courses/{index}?saved=document_off#material", 303)

    @app.get("/p/{token}/courses/{index}", response_class=HTMLResponse)
    def course(
        request: Request, token: str, index: int, saved: str = "", missed: str = "", week: str = ""
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        notice = service.translate(COURSE_NOTICES[saved]) if saved in COURSE_NOTICES else None
        # D343: the list of its lectures opened, for a student who came to say which they missed;
        # Spark's tour of the page waits for another visit.
        came: dict[str, Any] = {"open_missed": True, "tour": None, "hint": None} if missed else {}
        return course_page(request, subscription, index, saved=notice, open_week=week[:10] or None, **came)

    async def course_change(
        request: Request, token: str, index: int, change: Callable[..., service.Subscription], done: str
    ) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        fields = {k: str(v) for k, v in form.items()}
        try:
            service.update_subscription(store, token, lambda current: change(current, fields))
        except service.ServiceError as error:
            return course_page(request, subscription, index, 400, error=str(error), draft=fields)
        return RedirectResponse(f"/p/{token}/courses/{index}?saved={done}#{done}", 303)

    @app.post("/p/{token}/courses/{index}/credits")
    async def course_credits(request: Request, token: str, index: int) -> Response:
        return await course_change(
            request,
            token,
            index,
            lambda current, f: service.set_course_credits(current, index, f.get("credits", "")),
            "credits",
        )

    @app.post("/p/{token}/courses/{index}/exam")
    async def course_exam(request: Request, token: str, index: int) -> Response:
        """A course's exam changed on its page (D103): its date, how well it is known,
        its weight and its practice, or no longer planned for."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        courses = service.topic_courses(subscription)
        if not 0 <= index < len(courses):
            return missing(request)
        form = await request.form(max_files=0, max_fields=20)
        rows = forms.settings_values({k: str(v) for k, v in form.items()}, [])["subjects"]

        def revise(current: service.Subscription) -> service.Subscription:
            stored = service.setup_view(current)["subjects"]
            change = forms.exam_revision(stored, rows, course=courses[index])
            return service.revise_subscription(current, now=config.clock(), fetch=config.fetch, **change)

        try:
            service.update_subscription(store, token, revise)
        except service.ServiceError as error:
            return course_page(request, subscription, index, 400, error=str(error))
        service.log_event(store, token, "settings")
        if not rows:
            return RedirectResponse(f"/p/{token}/settings/exams?saved=removed", 303)
        return RedirectResponse(f"/p/{token}/courses/{index}?saved=exam#exam", 303)

    @app.post("/p/{token}/courses/{index}/ask")
    async def course_ask(request: Request, token: str, index: int) -> Response:
        """D240: a question to the course's classmates, the tutor answering first with AI on;
        its own page opens, with the tutor's answer and room for classmates' answers."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=5)
        fields = {k: str(v) for k, v in form.items()}
        try:
            course = service.course_view(store, subscription, index, config.clock())["course"]
            post = service.ask_question(store, subscription, {**fields, "course": course}, now=config.clock())
        except service.ServiceError as error:
            return course_page(request, subscription, index, 400, error=str(error), asked=fields)
        return RedirectResponse(f"/p/{token}/post/{post.id}?saved=asked", 303)

    @app.post("/p/{token}/courses/{index}/links")
    async def course_link(request: Request, token: str, index: int) -> Response:
        return await course_change(
            request, token, index, lambda current, f: service.add_course_link(current, index, f), "link"
        )

    @app.post("/p/{token}/classes")
    async def class_answer(request: Request, token: str) -> Response:
        """D392: whether the classes found by the timetable's lectures are the student's: those ticked are,
        and the others shown are not; "Not my class" says it of them all, and of one said yes to before."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=120)
        shown = {int(x) for x in map(str, form.getlist("shown")) if x.isdecimal()}
        ticked = {int(x) for x in map(str, form.getlist("course")) if x.isdecimal()} & shown
        mine = ticked if form.get("action") == "yes" else set()
        try:
            joined = service.join_classes(store, token, mine, config.clock()) if mine else 0
            for index in sorted(shown - mine):
                service.leave_class(store, token, index)
        except service.ServiceError as error:
            return refused(request, token, error)
        back, first = str(form.get("back") or ""), min(shown, default=0)
        if back == "start":
            return RedirectResponse(run_on(token, "moodle") if joined else f"/p/{token}/start/moodle", 303)
        said = "?saved=class" if joined else ""
        where = {"courses": f"/courses{said}", "course": f"/courses/{first}{said}"}.get(back, said)
        return RedirectResponse(f"/p/{token}{where}", 303)

    @app.post("/p/{token}/courses/{index}/moodle")
    async def course_moodle(request: Request, token: str, index: int) -> Response:
        """A course linked to its page on Moodle, or no longer (D163). The address pasted
        may be the site alone: it is kept, and the course search can then find the course."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        fields = {k: str(v) for k, v in form.items()}
        unlink = fields.get("action") == "unlink"
        try:
            saved = service.update_subscription(
                store,
                token,
                lambda current: (
                    service.unlink_moodle_course(current, index)
                    if unlink
                    else service.link_moodle_course(current, index, fields)
                ),
            )
        except service.ServiceError as error:
            return course_page(request, subscription, index, 400, error=str(error), moodle_draft=fields)
        if saved is None:
            return missing(request)
        service.mark_classes(store, token)  # D392: its classmates are known by it, or no longer
        if fields.get("back") == "guide":  # D211: a course chosen from the list, on the guide
            return RedirectResponse(f"/p/{token}/guide/moodle#step-link", 303)
        linked = service.moodle_course(saved, service.topic_courses(saved)[index])["linked"]
        done = "moodle_off" if unlink else ("moodle" if linked else "moodle_site")
        return RedirectResponse(f"/p/{token}/courses/{index}?saved={done}#moodle", 303)

    @app.post("/p/{token}/courses/{index}/links/{link_id}/delete")
    async def course_unlink(request: Request, token: str, index: int, link_id: str) -> Response:
        return await course_change(
            request,
            token,
            index,
            lambda current, f: service.remove_course_link(current, index, link_id[:20]),
            "unlinked",
        )

    # D422: a course's file opened over the page it was asked from (reader.js), got from Moodle with the
    # student's own key. Four at once: each is in memory until it is sent, and the server is a small one.
    opening = threading.BoundedSemaphore(4)
    openings = Limiter(120, 600.0)  # files opened by a student

    @app.get("/p/{token}/file/{name}")
    def course_file(token: str, name: str, part: int | None = None, save: int = 0) -> Response:
        """A PDF or a picture as it is; any other by its words; what there is to choose, where a link leads,
        or why not, in a few words of JSON. With `save`, the file itself whatever it is, to be kept."""

        def told(words: str, status: int) -> Response:
            return JSONResponse({"error": words}, status)

        gone = service.translate("This file is not among your materials any more.")
        subscription = load(token)
        if subscription is None:
            return told(gone, 404)
        if not openings.allow(token):
            return told(service.translate("Too many requests; try later."), 429)
        if not opening.acquire(timeout=20):
            return told(service.translate("Many files are being opened now. Try again in a moment."), 503)
        try:
            found = service.open_material(
                store,
                subscription,
                name[:40],
                part,
                call=config.moodle_call,
                fetch=config.fetch_file,
                now=config.clock(),
            )
        except service.ServiceError as error:
            return told(str(error), 409)
        finally:
            opening.release()
        if found is None:
            return told(gone, 404)
        if "body" not in found:
            return JSONResponse(found)
        called, body = found["called"], found["body"]
        shown = service.shown_as(body)
        if not shown and not save:
            said = service.file_words(called, body)
            blocks = service.spark_blocks(_HEADED.sub(r"\n**\1**\n", said["words"]))
            html = "".join(_spark_block(block, token, {}) for block in blocks)
            return JSONResponse({"called": called, "html": html, "cut": said["cut"]})
        kind = shown or mimetypes.guess_type(called)[0] or "application/octet-stream"
        way = "attachment" if save else "inline"
        held = {
            "Content-Disposition": f"{way}; filename*=UTF-8''{quote(called, safe='')}",
            "Cache-Control": "private, max-age=600",  # opened again at once, from the student's own device
        }
        return Response(body, media_type=kind, headers=held)

    # D174: a course's materials, read from where its teacher keeps them.
    def materials_page(
        request: Request, subscription: service.Subscription, index: int, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        try:
            view = service.course_materials_view(subscription, index, config.clock())
        except service.ServiceError:
            return missing(request)
        return page(
            request,
            "course_materials.html",
            status,
            token=subscription.token,
            view=view,
            tab="courses",
            **extra,
        )

    @app.get("/p/{token}/courses/{index}/materials", response_class=HTMLResponse)
    def course_materials(request: Request, token: str, index: int, saved: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        notice = service.translate(MATERIAL_NOTICES[saved]) if saved in MATERIAL_NOTICES else None
        return materials_page(request, subscription, index, saved=notice)

    @app.post("/p/{token}/courses/{index}/materials", response_class=HTMLResponse)
    async def course_materials_read(request: Request, token: str, index: int) -> Response:
        """A page saved from Moodle or the teacher's site, or a page's address: its
        materials placed on the course's weeks. The file is read in memory, never
        written anywhere: only its items' names and addresses are kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=4)
        upload = form.get("page")
        address = str(form.get("address") or "").strip()
        data = None
        if isinstance(upload, UploadFile) and upload.filename:
            data = await upload.read(service.MATERIALS_FILE_MOST + 1)
            await upload.close()
        if data is None and not address:
            message = service.translate("Choose the page you saved, or paste its address.")
            return materials_page(request, subscription, index, 400, error=message)
        found: dict = {}

        def read(current: service.Subscription) -> service.Subscription:
            changed, summary = service.import_course_materials(
                current,
                index,
                page=data,
                address=None if data is not None else address,
                fetch=config.fetch_page,
                now=config.clock(),
                out=service.courses_out(store),
            )
            found.update(summary)
            return changed

        try:
            saved = await run_in_threadpool(service.update_subscription, store, token, read)
        except service.ServiceError as error:
            return materials_page(request, subscription, index, 400, error=str(error), draft=address)
        if saved is None:
            return missing(request)
        service.log_event(store, token, "materials")
        return materials_page(request, saved, index, summary=found)

    @app.post("/p/{token}/courses/{index}/materials/{item_id}/move")
    async def course_material_move(request: Request, token: str, index: int, item_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        where = str(form.get("where") or "")
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.move_course_material(current, index, item_id[:20], where),
            )
        except service.ServiceError as error:
            return materials_page(request, subscription, index, 400, error=str(error))
        return RedirectResponse(f"/p/{token}/courses/{index}/materials?saved=moved#m-{item_id[:20]}", 303)

    @app.post("/p/{token}/courses/{index}/materials/{item_id}/delete")
    async def course_material_delete(request: Request, token: str, index: int, item_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            service.update_subscription(
                store, token, lambda current: service.remove_course_link(current, index, item_id[:20])
            )
        except service.ServiceError as error:
            return materials_page(request, subscription, index, 400, error=str(error))
        return RedirectResponse(f"/p/{token}/courses/{index}/materials?saved=removed", 303)

    @app.post("/p/{token}/courses/{index}/materials/source")
    async def course_materials_source(request: Request, token: str, index: int) -> Response:
        """Every item one page gave, removed."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        source = str(form.get("source") or "")[:600]
        try:
            service.update_subscription(
                store, token, lambda current: service.remove_course_materials(current, index, source)
            )
        except service.ServiceError as error:
            return materials_page(request, subscription, index, 400, error=str(error))
        return RedirectResponse(f"/p/{token}/courses/{index}/materials?saved=source_off", 303)

    def course_topics_page(
        request: Request,
        subscription: service.Subscription,
        index: int,
        status: int = 200,
        text: str | None = None,
        **extra: Any,
    ) -> HTMLResponse:
        try:
            view = service.course_topics_view(store, subscription, index, text)
        except service.ServiceError:
            return missing(request)
        token = subscription.token
        return page(request, "course_topics.html", status, token=token, view=view, tab="courses", **extra)

    @app.get("/p/{token}/topics/{index}", response_class=HTMLResponse)
    def course_topics(request: Request, token: str, index: int, saved: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        notice = service.translate(TOPIC_NOTICES[saved]) if saved in TOPIC_NOTICES else None
        return course_topics_page(request, subscription, index, saved=notice)

    @app.post("/p/{token}/topics/{index}", response_class=HTMLResponse)
    async def course_topics_save(request: Request, token: str, index: int) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        text = str(form.get("text") or "")[: service.TOPICS_TEXT_MOST]
        if form.get("action") == "preview":
            return course_topics_page(request, subscription, index, text=text, share=bool(form.get("share")))
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.save_course_topics(
                    store, current, index, text, share=bool(form.get("share")), now=config.clock()
                ),
            )
        except service.ServiceError as error:
            return course_topics_page(request, subscription, index, 400, text=text, error=str(error))
        done = "saved" if text.strip() else "cleared"
        service.log_event(store, token, "topics", done)
        return RedirectResponse(f"/p/{token}/topics/{index}?saved={done}", 303)

    @app.post("/p/{token}/topics/{index}/take")
    async def course_topics_take(request: Request, token: str, index: int) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            chosen = str(form.get("list") or "")[:40]
            entry = service.take_classmates_topics(store, subscription, index, chosen)
            service.update_subscription(store, token, lambda now: service.with_course_topics(now, entry))
        except service.ServiceError as error:
            return course_topics_page(request, subscription, index, 400, error=str(error))
        service.log_event(store, token, "topics", "taken")
        return RedirectResponse(back(form, token, f"/p/{token}/topics/{index}?saved=taken"), 303)

    @app.get("/p/{token}/cards", response_class=HTMLResponse)
    def cards_list(
        request: Request,
        token: str,
        course: str = "",
        saved: str = "",
        added: int = 0,
        deleted: int = 0,
        moved: int = 0,
        left: int = 0,
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        notice = service.translate_plural("{n} card added.", "{n} cards added.", added) if added else None
        if notice and left:
            notice += " " + service.translate(
                "Left out: {n}, with a picture alone or too long for a card here.", n=left
            )
        # D239: what the cards ticked became.
        if deleted:
            notice = service.translate_plural("{n} card deleted.", "{n} cards deleted.", deleted)
        elif moved:
            notice = service.translate_plural("{n} card moved.", "{n} cards moved.", moved)
        if saved in CARD_NOTICES:
            notice = service.translate(CARD_NOTICES[saved])
        return cards_page(request, subscription, course, saved=notice)

    @app.post("/p/{token}/cards", response_class=HTMLResponse)
    async def cards_add(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:  # a deck from Anki is one long field (D391)
            form = await request.form(max_files=2, max_fields=9, max_part_size=MAX_DECK_TEXT)
        except HTTPException:
            said = service.translate("This text is too long. In Anki, export one deck at a time.")
            return cards_page(request, subscription, "", 400, error=said)
        fields = {k: str(v) for k, v in form.items() if not isinstance(v, UploadFile)}
        try:
            added = service.add_cards(
                store, subscription, fields, now=config.clock(), photos=await card_photos(form)
            )
        except service.ServiceError as error:
            return cards_page(
                request, subscription, fields.get("course", ""), 400, error=str(error), draft=fields
            )
        service.log_event(store, token, "cards", str(added))
        course = quote(fields.get("course", "").strip())
        left = service.cards_left_out(fields)  # D391
        rest = f"&left={left}" if left else ""
        return RedirectResponse(f"/p/{token}/cards?course={course}&added={added}{rest}", 303)

    async def card_photos(form: Any) -> dict[str, bytes]:
        """D291: the photos a card's form sends, by side; one past the limit is read up to it and
        refused by the service, as a post's."""
        out = {}
        for side in ("front", "back"):
            upload = form.get(f"{side}_photo")
            if isinstance(upload, UploadFile) and upload.filename:
                out[side] = await upload.read(service.social.MAX_PHOTO_BYTES + 1)
        return out

    @app.get("/p/{token}/cards/anki")
    def cards_for_anki(request: Request, token: str, course: str = "") -> Response:
        """D391: a course's flashcards, or every deck, as the file Anki opens."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            name, data = service.anki_package(store, subscription, course[:80], config.clock())
        except service.ServiceError as error:
            return cards_page(request, subscription, course[:80], 404, error=str(error))
        held = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
        return Response(data, media_type="application/octet-stream", headers=held)

    @app.post("/p/{token}/cards/preview", response_class=HTMLResponse)
    async def card_preview(request: Request, token: str) -> Response:
        """D291: a card's side as the review draws it, its mathematics typeset, for the preview
        under the field while it is typed. Only the plan's own page asks; nothing is kept."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=1)
        text = str(form.get("text") or "")[: max(service.social.LIMITS.values())]
        return HTMLResponse(str(_maths(text)), headers={"Cache-Control": "no-store"})

    @app.post("/p/{token}/cards/manage", response_class=HTMLResponse)
    async def cards_manage(request: Request, token: str) -> Response:
        """D239: the cards ticked on a course's list, deleted or put under a topic."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=service.CARDS_MOST + 6)
        course = str(form.get("course") or "")[:80]
        action = str(form.get("action") or "")
        try:
            done = service.manage_cards(
                store,
                subscription,
                action,
                [str(v)[:40] for v in form.getlist("card")],
                str(form.get("topic") or ""),
            )
        except service.ServiceError as error:
            return cards_page(request, subscription, course, 400, error=str(error))
        said = "deleted" if action == "delete" else "moved"
        return RedirectResponse(f"/p/{token}/cards?course={quote(course.strip())}&{said}={done}", 303)

    # -- flashcards from notes (D84) ---------------------------------------------------

    def cards_make_page(
        request: Request, subscription: service.Subscription, status: int = 200, **kwargs: Any
    ) -> HTMLResponse:
        error = kwargs.pop("error", None)
        notice = kwargs.pop("notice", None)
        view = service.card_maker_view(store, subscription, now=config.clock(), **kwargs)
        why_tip = service.tip_here(subscription, "make", config.clock())  # D135
        return page(
            request,
            "cards_make.html",
            status,
            token=subscription.token,
            view=view,
            error=error,
            saved=notice,
            why_tip=why_tip,
            tab="cards",
        )

    # D257: Match, the first mini-game, from the student's own flashcards.
    @app.get("/p/{token}/play", response_class=HTMLResponse)
    def play_hub(request: Request, token: str) -> HTMLResponse:
        """D262: the mini-games, each with its best rounds by course."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        games = service.games_view(store, subscription)
        cards_due = service.cards_due(store, subscription, config.clock())
        dare = service.rounds_today(store, subscription, config.clock())
        linked = bool(subscription.options.get("moodle_courses"))
        return page(
            request,
            "play.html",
            token=token,
            games=games,
            cards_due=cards_due,
            dare=dare,
            back=service.sure_back(store, subscription, config.clock()),
            linked=linked,
            tab="courses",
        )

    # D387: a mock exam with open questions: asked for, sat, looked at, and what to go back to kept.
    def mock_refused(request: Request, token: str, course: str, error: Exception) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.mock_view(store, subscription, course, config.clock())
        return page(request, "mock.html", 400, token=token, v=view, error=str(error), tab="courses")

    @app.get("/p/{token}/play/exam", response_class=HTMLResponse)
    def mock_exam(request: Request, token: str, course: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.mock_view(store, subscription, course[:200], config.clock())
        return page(request, "mock.html", token=token, v=view, tab="courses")

    @app.post("/p/{token}/play/exam/paper")
    async def mock_make(request: Request, token: str) -> Response:
        """A paper put together, its missing questions written first; then its own page, whose address says
        which questions it has."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        course, asked = str(form.get("course") or "")[:200], str(form.get("minutes") or "")
        minutes = int(asked) if asked.isdecimal() and len(asked) < 4 else 0
        try:
            made = await run_in_threadpool(
                service.make_mock, store, subscription, course, minutes, config.clock()
            )
        except service.ServiceError as error:
            return mock_refused(request, token, course, error)
        service.log_event(store, token, "mock", "start")
        query = urlencode({"course": made["course"], "q": ",".join(q["id"] for q in made["questions"])})
        return RedirectResponse(f"/p/{token}/play/exam/paper?{query}", 303)

    @app.get("/p/{token}/play/exam/paper", response_class=HTMLResponse)
    def mock_paper(request: Request, token: str, course: str = "", q: str = "") -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        try:
            view = service.mock_paper(store, subscription, course[:200], q[:200].split(","), config.clock())
        except service.ServiceError as error:
            return mock_refused(request, token, course[:200], error)
        return page(request, "mock_paper.html", token=token, v=view, tab="courses")

    @app.post("/p/{token}/play/exam/done", response_class=HTMLResponse)
    async def mock_done(request: Request, token: str) -> Response:
        """The answers beside the points of full ones: shown, and not kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=20, max_part_size=64 * 1024)
        course = str(form.get("course") or "")[:200]
        answers = {k[2:]: str(v) for k, v in form.items() if k.startswith("a-")}
        try:
            view = service.mock_answered(store, subscription, course, answers, config.clock())
        except service.ServiceError as error:
            return mock_refused(request, token, course, error)
        service.log_event(store, token, "mock", "done")
        return page(request, "mock_done.html", token=token, v=view, tab="courses")

    @app.get("/p/{token}/play/exam/done")
    def mock_done_again(token: str) -> Response:
        return RedirectResponse(
            f"/p/{token}/play/exam", 303
        )  # what was written is not kept to be shown again

    @app.post("/p/{token}/play/exam/check")
    async def mock_check(request: Request, token: str) -> Response:
        """What Claude says of the answers, asked for by a tap (`static/mock.js`)."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not works.allow(token) or int(request.headers.get("content-length") or 0) > 256 * 1024:
            return JSONResponse({"message": "too many"}, 429)
        try:
            body = await request.json()
            answers = {str(k): str(v) for k, v in body["answers"].items()}
            said = await run_in_threadpool(
                service.check_mock, store, subscription, str(body["course"])[:200], answers, config.clock()
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            return JSONResponse({"message": "not answers"}, 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        service.log_event(store, token, "mock", "claude")
        return JSONResponse({"answers": said})

    @app.post("/p/{token}/play/exam/saw")
    async def mock_saw(request: Request, token: str) -> Response:
        """D387: one more page of answers with a free model in its browser, or without, or that used one:
        counted for the owner, with nothing of whose it was."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        form = await request.form(max_files=0, max_fields=1)
        way = str(form.get("way") or "")
        if way in service.MOCK_WAYS and changes.allow(token):
            brought("mock", way)
        return Response(status_code=204)

    @app.post("/p/{token}/play/exam/keep")
    async def mock_keep(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=80)
        course = str(form.get("course") or "")[:200]
        ticks = {
            str(i): [int(str(n)) for n in form.getlist(f"t-{i}") if str(n).isdecimal()]
            for i in form.getlist("q")
        }
        try:
            service.update_subscription(
                store, token, lambda s: service.keep_mock(store, s, course, ticks, config.clock())
            )
        except service.ServiceError as error:
            return mock_refused(request, token, course, error)
        return RedirectResponse(f"/p/{token}/play/exam?{urlencode({'course': course})}", 303)

    # D360: a lecture's questions are written by the model after the page has answered, a few lectures at once
    # at most, and the page follows them. One call a lecture, whoever asked: two classmates who open a game
    # on the same one wait for the same. Kept here, not in the store: a server that starts again asks again.
    writing: dict[str, datetime | None] = {}  # by the lecture's key: None while written, else when it failed
    writing_lock = threading.Lock()
    writers = threading.BoundedSemaphore(6)

    def write_lecture(token: str, course: str, key: str) -> None:
        there = False
        try:
            with writers:
                there = service.write_questions(store, token, course, key, config.clock())
        except Exception as error:
            LOG.warning("a lecture's questions were not written: %s", type(error).__name__)
            service.record_error(
                store,
                source="server",
                route="games",
                kind=type(error).__name__,
                message=str(error)[:300],
                detail="",
                now=config.clock(),
            )
        with writing_lock:
            if there:
                writing.pop(key, None)
            else:
                writing[key] = config.clock()

    def writing_state(key: str) -> dict:
        with writing_lock:
            going, failed = key in writing and writing[key] is None, writing.get(key) is not None
        there = service.questions_there(store, key)
        return {"going": going, "there": there, "failed": failed and not there}

    @app.post("/p/{token}/play/write")
    async def play_write(request: Request, token: str) -> Response:
        """D360: the questions of a lecture asked for by the page of a game, once it is on screen (a page
        fetched ahead asks for nothing). Where they stand, as JSON."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        form = await request.form(max_files=0, max_fields=2)
        course, key = str(form.get("course") or "")[:200], str(form.get("lecture") or "")[:40]
        now = config.clock()
        if service.questions_wait(store, subscription, course, key, now):
            return JSONResponse(writing_state(key))
        with writing_lock:
            failed = writing.get(key)
            start = key not in writing or (failed is not None and now - failed > timedelta(minutes=2))
            if start:
                if len(writing) > 500:
                    writing.clear()
                writing[key] = None
        if start and read_inline:  # tests: written at once
            write_lecture(token, course, key)
        elif start:
            threading.Thread(target=write_lecture, args=(token, course, key), daemon=True).start()
        return JSONResponse(writing_state(key))

    @app.get("/p/{token}/play/writing")
    def play_writing(token: str, lecture: str = "") -> Response:
        """Whether a lecture's questions are there yet, for the page of a game to follow (D360)."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        return JSONResponse(writing_state(lecture[:40]))

    def how_far(subscription: service.Subscription) -> dict:
        """How far the reading of a student's lectures is (AUDIT 250, D360): `busy` while some are being read,
        the first time too; `unread` where some are still to be and none is being, for Moodle did not answer
        or refused the key, which nothing would say."""
        look = service.figures_looking(store, subscription)
        read = service.moodle_readings(store, subscription, config.clock())
        with reading_lock:
            running = any(token == subscription.token for token, _index in reading_now)
        busy = running or cutting[subscription.token] > 0 or read["reading"]
        said = read["said"] if read["reading"] else service.figures_looking_said(look)
        return {**look, "busy": busy, "unread": bool(look["waiting"]) and not busy, "said": said}

    def looking(subscription: service.Subscription, course: str) -> tuple[service.Subscription, dict]:
        """The student as a game finds them, their lectures being read to their end where they were not."""
        look_for_figures(subscription, course[:200])
        current = load(subscription.token) or subscription  # tests read inline
        return current, how_far(current)

    def given(token: str, view: Mapping, now: datetime) -> None:
        """A round put on a page. Which questions were given is a convenience: a plan changing meanwhile
        (another device on the same page) must not cost the round (AUDIT 216)."""
        with contextlib.suppress(service.Conflict):
            service.played_on(store, token, view, now)

    @app.get("/p/{token}/play/truth", response_class=HTMLResponse)
    def play_truth(request: Request, token: str, course: str = "", on: str = "") -> HTMLResponse:
        """D261: True or false, the second mini-game."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        subscription, look = looking(subscription, course)
        view = service.truth_view(store, subscription, now, course=course[:200], on=on[:12])
        given(token, view, now)
        return page(request, "play_truth.html", token=token, view=view, look=look, tab="courses")

    @app.post("/p/{token}/play/truth")
    async def play_truth_done(request: Request, token: str) -> Response:
        """A round of True or false played, kept as the course's best when better; JSON, for the
        page's script."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        form = await request.form(max_files=0, max_fields=6)
        try:
            course = str(form.get("course") or "")[:200]
            right = int(str(form.get("right") or 0))
            rounds = int(str(form.get("rounds") or 0))
            seconds = float(str(form.get("seconds") or 0))
        except ValueError:
            return JSONResponse({"message": "not a round"}, 400)
        missed = str(form.get("missed") or "")[:400].split(",")  # D292, as Quiz: back first next time
        found: dict = {}

        def done(current: service.Subscription) -> service.Subscription:
            changed, result = service.finish_truth(current, course, right, rounds, seconds)
            found.update(result)
            return service.games_missed(changed, missed)

        try:
            saved = service.update_subscription(store, token, done)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if saved is None:
            return JSONResponse({"message": "no such plan"}, 404)
        service.log_event(store, token, "truth", "best" if found.get("new_best") else "played")
        return JSONResponse(found)

    @app.get("/p/{token}/play/quiz", response_class=HTMLResponse)
    def play_quiz(
        request: Request, token: str, course: str = "", kind: str = "quiz", week: str = "", on: str = ""
    ) -> HTMLResponse:
        """D264: Quiz (four answers to choose from) or Mix (quiz and true or false in one round);
        D292, D360: of the whole course, one of its lectures, or the student's own cards."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        subscription, look = looking(subscription, course)
        view = service.quiz_view(
            store, subscription, now, course=course[:200], kind=kind[:10], week=week[:10], on=on[:12]
        )
        given(token, view, now)
        return page(request, "play_quiz.html", token=token, view=view, look=look, tab="courses")

    @app.get("/p/{token}/play/gap", response_class=HTMLResponse)
    def play_gap(
        request: Request, token: str, course: str = "", week: str = "", on: str = ""
    ) -> HTMLResponse:
        """D307: Fill the gap, a sentence on the course's lectures with a piece missing (D360), a formula of
        its cards with a piece left out, or a definition of its lectures with a word hidden (D345)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        subscription, look = looking(subscription, course)
        view = service.gap_view(store, subscription, now, course=course[:200], week=week[:10], on=on[:12])
        given(token, view, now)
        return page(request, "play_gap.html", token=token, view=view, look=look, tab="courses")

    @app.get("/p/{token}/play/figures", response_class=HTMLResponse)
    def play_figures(
        request: Request, token: str, course: str = "", week: str = "", lecture: str = ""
    ) -> HTMLResponse:
        """D308, D345: Pictures, a game on the graphs of the course's own lectures and on the app's drawings
        of what they are about. D327: the course and the lecture are chosen first; `lecture` is one's key, or
        "all" for the whole course."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        look_for_figures(subscription, course[:200])
        subscription = load(token) or subscription  # tests read inline
        look = service.figures_looking(store, subscription)
        look.update(cutting=cutting[token] > 0, said=service.figures_looking_said(look))
        if not week and not lecture:
            choice = service.lectures_view(store, subscription, now, course=course[:200])
            return page(request, "play_lectures.html", token=token, view=choice, look=look, tab="courses")
        view = service.figures_view(
            store, subscription, now, course=course[:200], week=week[:10], lecture=lecture[:12]
        )
        keys = [r["key"] for r in view["rounds"]]  # AUDIT 201, as Quiz
        with contextlib.suppress(service.Conflict):  # AUDIT 216
            service.update_subscription(
                store, token, lambda current: service.games_served(current, keys, now)
            )
        return page(request, "play_figures.html", token=token, view=view, look=look, tab="courses")

    @app.get("/p/{token}/play/figures/looking")
    def play_figures_looking(token: str, course: str = "", game: str = "") -> Response:
        """How far the look through the lectures is, for the page to follow; whether there is something to
        play on in the course it shows (D327), in Pictures or in another game (`game`, D345), or a lecture
        whose questions can be written now (D360)."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        look = how_far(subscription)
        views: dict[str, Callable[..., dict]] = {
            "gap": service.gap_view,
            "quiz": service.quiz_view,
            "truth": service.truth_view,
            "match": service.match_view,
        }
        choice = views.get(game, service.lectures_view)(
            store, subscription, config.clock(), course=course[:200]
        )
        ready = choice["ready"] or bool((choice.get("waits") or {}).get("key"))
        going = look["busy"] if game else bool(look["waiting"]) or cutting[token] > 0
        return JSONResponse({"going": going, "ready": ready, "said": look["said"]})

    @app.post("/p/{token}/play/figures/add")
    async def play_figures_add(request: Request, token: str, background: BackgroundTasks) -> Response:
        """A lecture's PDF added by hand, its figures cut after the answer."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=2)
        upload = form.get("file")
        if not isinstance(upload, UploadFile) or not upload.filename:
            return refused(request, token, service.InvalidInput(service.translate("Choose the PDF.")))
        body = await upload.read(service.FIGURE_FILE_MOST + 1)
        await upload.close()
        course = str(form.get("course") or "")
        try:
            service.check_figures_file(store, subscription, course, body)
        except service.ServiceError as error:
            return refused(request, token, error)
        cutting.update([token])
        background.add_task(cut_added, subscription, course, upload.filename, body)
        return RedirectResponse(f"/p/{token}/play/figures?course={quote(course)}", 303)

    @app.get("/p/{token}/fig/{name}.png")
    def figure(token: str, name: str) -> Response:
        """A figure cut from a lecture, for a student whose own Moodle has the file (D308)."""
        subscription = load(token)
        found = service.figure_file(store, subscription, name) if subscription else None
        if found is None:
            return Response("not found\n", 404, media_type="text/plain")
        return Response(found, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    @app.post("/p/{token}/play/figures/flag")
    async def figure_flag(request: Request, token: str) -> Response:
        """D308: a figure said to be no use as a question, a thing a lecture says (D346, "fact:" and its
        name) or a question on it (D360, "ask:" and its name); JSON, for the page's script."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        form = await request.form(max_files=0, max_fields=1)
        name = str(form.get("figure") or "")[:80]
        try:
            if name.startswith("ask:"):
                service.leave_out_question(store, token, name.removeprefix("ask:"))
            elif name.startswith("fact:"):
                off = name.removeprefix("fact:")
                service.update_subscription(
                    store, token, lambda current: service.leave_out_fact(current, off)
                )
            else:
                service.flag_figure(store, subscription, name)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        return JSONResponse({"flagged": True})

    @app.post("/p/{token}/play/gap/check")
    async def play_gap_check(request: Request, token: str) -> Response:
        """D307: whether what was typed is the missing piece, and how it reads typeset; JSON, for the
        page's script. Nothing is kept."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        form = await request.form(max_files=0, max_fields=2)
        said = service.gap_answer(str(form.get("piece") or ""), str(form.get("text") or ""))
        return JSONResponse({"right": said["right"], "html": str(_maths_inline(f"${said['latex']}$"))})

    @app.get("/p/{token}/play/day", response_class=HTMLResponse)
    @app.get("/p/{token}/play/surprise", response_class=HTMLResponse)
    def play_with_class(request: Request, token: str) -> Response:
        """D379, D380: the day's questions, or a surprise round, the same for the whole class: played once,
        then how it went."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        kind = request.url.path.rsplit("/", 1)[-1]
        view = service.round_view(store, subscription, kind, config.clock())
        if view is None:
            return RedirectResponse(f"/p/{token}/play", 303)
        return page(request, "play_round.html", token=token, view=view, link=base(request), tab="courses")

    @app.post("/p/{token}/play/day")
    @app.post("/p/{token}/play/surprise")
    async def play_with_class_done(request: Request, token: str) -> Response:
        """The answers of a round with the class, judged by the server and kept once; JSON, for the page's
        script, which then opens the page again on how it went."""
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        form = await request.form(max_files=0, max_fields=4)
        kind = request.url.path.rsplit("/", 1)[-1]
        try:
            picks = [int(p) for p in str(form.get("picks") or "")[:60].split(",") if p]
            seconds = float(str(form.get("seconds") or 0))
        except ValueError:
            return JSONResponse({"message": "not a round"}, 400)
        try:
            mark = str(form.get("round") or "")[:24]
            kept = service.play_round(store, subscription, kind, mark, picks, seconds, config.clock())
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if kept == "kept":
            service.log_event(store, token, f"game-{kind}", "played")
        return JSONResponse({"kept": kept})

    async def answers_of(request: Request) -> tuple[list[str], list[tuple[str, bool, bool]], Any]:
        """A round's answers as its page sends them: the questions missed (D292), and each question given with
        whether its answer was sure, and right (D423); then the rest of what it says."""
        form = await request.form(max_files=0, max_fields=8)
        missed = [k for k in str(form.get("missed") or "")[:2000].split(",") if k]
        said = [x.partition(".") for x in str(form.get("said") or "")[:2000].split(",") if x]
        return missed, [(key, how[:1] == "1", how[1:] == "1") for key, _dot, how in said], form

    @app.post("/p/{token}/play/quiz")
    async def play_quiz_done(request: Request, token: str) -> Response:
        """A round of Quiz or Mix played, kept as the course's best when better; JSON, for the
        page's script."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        missed, answers, form = await answers_of(request)
        try:
            kind = str(form.get("kind") or "")[:10]
            course = str(form.get("course") or "")[:200]
            right = int(str(form.get("right") or 0))
            rounds = int(str(form.get("rounds") or 0))
            seconds = float(str(form.get("seconds") or 0))
        except ValueError:
            return JSONResponse({"message": "not a round"}, 400)
        found: dict = {}

        def done(current: service.Subscription) -> service.Subscription:
            changed, result = service.finish_quiz(current, kind, course, right, rounds, seconds)
            changed = service.games_missed(changed, missed)
            changed, told = service.games_said(changed, answers, course, config.clock())
            found.update(result, said=told)
            return changed

        try:
            saved = service.update_subscription(store, token, done)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if saved is None:
            return JSONResponse({"message": "no such plan"}, 404)
        service.log_event(store, token, f"game-{kind}", "best" if found.get("new_best") else "played")
        return JSONResponse(found)

    # -- the card of the day (D425) -------------------------------------------------

    @app.get("/p/{token}/deck", response_class=HTMLResponse)
    def deck(request: Request, token: str, taken: int = 0) -> Response:
        """Today's card, the month's deck and those before; Today, for who has none yet."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.deck_view(subscription, config.clock())
        if view is None:
            return RedirectResponse(f"/p/{token}", 303)
        return page(request, "deck.html", token=token, view=view, card=view["card"], taken=taken, tab="today")

    @app.post("/p/{token}/card/turn")
    async def card_turn(request: Request, token: str) -> Response:
        """Today's card turned over, or changed for another; its page follows, from which Today takes it."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.turn_card(
                store, current, config.clock(), swap=form.get("swap") == "1"
            ),
            "card turned",
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/deck", 303)

    @app.post("/p/{token}/card/focus")
    async def card_focus(request: Request, token: str) -> Response:
        """The session of Focus that today's card asks for, in one tap."""
        done = await focus_change(
            request, token, lambda current, _form: service.card_focus(store, current, config.clock()), "focus"
        )
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/focus", 303)

    @app.get("/p/{token}/card/play", response_class=HTMLResponse)
    def card_play(request: Request, token: str) -> Response:
        """The trial of today's card: a round of questions, or a blank page."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        view = service.card_play(store, subscription, now)
        if view is None:
            return RedirectResponse(f"/p/{token}/deck", 303)
        given(token, view, now)
        return page(request, "card_play.html", token=token, view=view, tab="today")

    @app.post("/p/{token}/card/blank")
    async def card_blank(request: Request, token: str) -> Response:
        """A blank page filled and compared: what was written on it stays with its writer."""
        won: dict = {}

        def change(current: service.Subscription, _form: Any) -> service.Subscription:
            changed, told = service.card_done(current, {"blank"}, config.clock())
            won.update(told or {})
            return changed

        done = await focus_change(request, token, change, "card done")
        said = "?taken=1" if won else ""
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}/deck{said}", 303)

    @app.post("/p/{token}/card/play")
    async def card_played(request: Request, token: str) -> Response:
        """The round of today's card played; JSON, for the page's script."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        missed, answers, form = await answers_of(request)
        kind, course = str(form.get("kind") or "")[:10], str(form.get("course") or "")[:200]
        found: dict = {}

        def done(current: service.Subscription) -> service.Subscription:
            told: list[str] = []
            if kind != "cold":  # a lecture still to come: nothing of it was known, and nothing was missed
                current = service.games_missed(current, missed)
                current, told = service.games_said(current, answers, course, config.clock())
            current, card = service.card_done(current, {kind} - {"blank", "clean", "explain"}, config.clock())
            found.update(said=told, card=card)
            return current

        try:
            saved = service.update_subscription(store, token, done)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if saved is None:
            return JSONResponse({"message": "no such plan"}, 404)
        service.log_event(store, token, "card done", kind)
        return JSONResponse(found)

    @app.get("/p/{token}/play/match", response_class=HTMLResponse)
    def play_match(request: Request, token: str, course: str = "", on: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        subscription, look = looking(subscription, course)
        view = service.match_view(store, subscription, now, course=course[:200], on=on[:12])
        given(token, view, now)
        return page(request, "play_match.html", token=token, view=view, look=look, tab="courses")

    @app.post("/p/{token}/play/match")
    async def play_match_done(request: Request, token: str) -> Response:
        """A round played: its score kept as the course's best when lower. Answered in JSON,
        for the page's script (the game needs it)."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "too many"}, 429)
        form = await request.form(max_files=0, max_fields=6)
        try:
            course = str(form.get("course") or "")[:200]
            seconds = float(str(form.get("seconds") or 0))
            mistakes = int(str(form.get("mistakes") or 0))
            pairs = int(str(form.get("pairs") or 0))
        except ValueError:
            return JSONResponse({"message": "not a round"}, 400)
        found: dict = {}

        def done(current: service.Subscription) -> service.Subscription:
            changed, result = service.finish_match(current, course, seconds, mistakes, pairs)
            found.update(result)
            return changed

        try:
            saved = service.update_subscription(store, token, done)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if saved is None:
            return JSONResponse({"message": "no such plan"}, 404)
        service.log_event(store, token, "match", "best" if found.get("new_best") else "played")
        return JSONResponse(found)

    @app.get("/p/{token}/cards/make", response_class=HTMLResponse)
    def cards_make(
        request: Request,
        token: str,
        note: str = "",
        course: str = "",
        week: str | None = None,
        source: str = Query("", alias="from"),
        saved: str = "",
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return cards_make_page(
            request,
            subscription,
            notice=service.translate(CARD_NOTICES[saved]) if saved in CARD_NOTICES else None,
            note_id=note[:40],
            course=course[:80],
            week=None if week is None else week[:10],
            # A course's materials, gathered on the server (D101): a week's, from its row.
            from_course=source == "course" and bool(course.strip()),
            of_week=None if week is None or source != "course" else week[:10],
        )

    @app.post("/p/{token}/cards/make", response_class=HTMLResponse)
    async def cards_make_post(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        if int(request.headers.get("content-length") or 0) > service.NOTES_FILE_MOST + 256 * 1024:
            message = service.translate("That file is larger than 10 MB: send a chapter at a time.")
            return cards_make_page(request, subscription, 413, error=message)
        # The cards found travel back with the form: three fields each, at most 200 (D84).
        # Four with a week of its own (D101). One file of notes (D134).
        # D239: five with a topic of its own.
        form = await request.form(max_files=1, max_fields=5 * service.CARDS_MADE_MOST + 12)
        text = str(form.get("text") or "")[: service.CARDS_TEXT_MOST]
        course = str(form.get("course") or "")[:80]
        action = form.get("action")
        from_course = form.get("from") == "course" and bool(course.strip())
        upload = form.get("file")
        read_note = None
        topic = str(form.get("topic") or "")[:80] or None  # D239
        chosen = [str(v)[:40] for v in form.getlist("src")][:200]  # D247: the files picked
        file_title = ""
        if isinstance(upload, UploadFile) and upload.filename and action != "add":
            file_title = service.file_topic(str(upload.filename))
            data = await upload.read(service.NOTES_FILE_MOST + 1)
            await upload.close()
            try:
                text, read_note = await run_in_threadpool(service.notes_file_text, str(upload.filename), data)
            except service.ServiceError as error:
                return cards_make_page(request, subscription, 400, course=course, error=str(error))
            finally:
                del data  # the file is not kept (D134)
            text = text[: service.CARDS_TEXT_MOST]
            from_course = False
            service.log_event(store, token, "cardmaker", "file")
        if action == "add":
            try:
                added = service.add_made_cards(
                    store,
                    subscription,
                    course,
                    [str(v) for v in form.getlist("front")],
                    [str(v) for v in form.getlist("back")],
                    [str(v) for v in form.getlist("pick")],
                    now=config.clock(),
                    week=str(form.get("week") or "")[:10] or None,
                    weeks=[str(v)[:10] for v in form.getlist("cardweek")],
                    topic=topic,
                    topics=[str(v)[:80] for v in form.getlist("cardtopic")],
                )
            except service.ServiceError as error:
                return cards_make_page(
                    request,
                    subscription,
                    400,
                    text=None if from_course else text,
                    course=course,
                    error=str(error),
                    from_course=from_course,
                    of_week=str(form.get("of") or "")[:10] or None,
                    topic=topic,
                )
            service.log_event(store, token, "cards", str(added))
            return RedirectResponse(f"/p/{token}/cards?course={quote(course.strip())}&added={added}", 303)
        # AUDIT 190: the model's cards take seconds; written on a worker thread, not on the loop
        # every other request waits on.
        return await run_in_threadpool(
            cards_make_page,
            request,
            subscription,
            text=None if from_course else text,
            course=course,
            both=bool(form.get("both")),
            read_note=read_note,
            # D138: with AI on, reading notes is the model's, checked; "rules" keeps them here.
            use_ai=action == "ai" or (action == "read" and service.cards_by_ai(subscription)),
            week=str(form.get("week") or "")[:10] if "week" in form else None,
            from_course=from_course,
            of_week=str(form.get("of") or "")[:10] or None,
            topic=topic,
            file_title=file_title,
            chosen=chosen,
        )

    @app.get("/p/{token}/cards/review", response_class=HTMLResponse)
    def cards_review(
        request: Request,
        token: str,
        course: str = "",
        week: str = "",
        topic: str = "",
        combo: str = "",
        gain: str = "",
    ) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.card_review_view(
            store, subscription, config.clock(), course=course[:80], week=week[:WEEKS_MOST], topic=topic[:80]
        )
        why_tip = service.tip_here(subscription, "review", config.clock())  # D135
        games = service.games_view(store, subscription) if view["card"] is None else None  # D262
        # D258: answers recalled in a row, carried from one card to the next in the address
        # (a number of the student's own run, not kept: a new visit starts at none).
        run = int(combo) if combo.isdigit() and len(combo) < 4 else 0
        return page(
            request,
            "cards_review.html",
            token=token,
            view=view,
            words=CARD_WORDS,
            why_tip=why_tip,
            combo=run,
            gained=gain == "1" and view["earned_last"],
            games=games,
            tab="cards",
        )

    @app.post("/p/{token}/cards/{card_id}/answer")
    async def cards_answer(
        request: Request, token: str, card_id: str, background: BackgroundTasks
    ) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        course = str(form.get("course") or "")[:80]
        week = str(form.get("week") or "")[:WEEKS_MOST]
        topic = str(form.get("topic") or "")[:80]  # a topic's own cards (D239)
        grade = str(form.get("grade") or "")
        try:
            service.answer_card(store, subscription, card_id, grade, now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        # D282: the day's cards in the followers' feed, when the student shares; never fails the answer.
        try:
            posted = service.share_cards_on_their_own(store, subscription, config.clock())
            if posted is not None:
                day = posted.options["cards_posted"]
                service.update_subscription(
                    store, token, lambda s: replace(s, options={**s.options, "cards_posted": day})
                )
        except Exception:
            LOG.exception("could not share the day's cards")
        # The student's own parameters, when a fit is due (D53): after the answer.
        background.add_task(service.refit_cards, store, subscription, config.clock())
        practice = f"&week={quote(week)}" if week else ""  # a week's own cards (D87)
        practice += f"&topic={quote(topic)}" if topic and not week else ""
        # D258: the run of answers recalled (all but "again") and the point just earned.
        before = str(form.get("combo") or "")
        run = (int(before) if before.isdigit() and len(before) < 4 else 0) + 1 if grade != "again" else 0
        practice += f"&combo={run}&gain=1"
        return RedirectResponse(f"/p/{token}/cards/review?course={quote(course)}{practice}", 303)

    @app.post("/p/{token}/cards/share")
    def cards_share(request: Request, token: str) -> Response:
        """D249: the day's flashcards as a post, in one tap; then the post."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        try:
            post = service.share_cards_day(store, subscription, now=config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/post/{post.id}", 303)

    @app.post("/p/{token}/cards/class")
    async def cards_class(request: Request, token: str) -> Response:
        """D276: the class's deck: the student's cards shared or taken out, classmates' switched on
        or off (on, theirs are given at once)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        course, action = str(form.get("course") or "")[:80], str(form.get("action") or "")
        try:
            if action == "share":
                current = load(token)
                assert current is not None
                service.share_with_class(store, current, course, config.clock())
            elif action == "unshare":
                current = load(token)
                assert current is not None
                service.unshare_from_class(store, current, course)
            elif action in ("on", "off"):

                def switch(current: service.Subscription) -> service.Subscription:
                    changed = service.set_class_cards(current, course, action == "on")
                    return service.take_class_cards(store, changed, course, config.clock())[0]

                service.update_subscription(store, token, switch)
            else:
                raise service.InvalidInput(service.translate("choose what to do with the class's deck"))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "class deck", action)
        notice = {"share": "class_shared", "unshare": "class_unshared", "on": "class_on", "off": "class_off"}
        return RedirectResponse(
            f"/p/{token}/cards?course={quote(course)}&saved={notice[action]}#class-deck", 303
        )

    @app.post("/p/{token}/cards/{card_id}/wrong")
    async def card_wrong(request: Request, token: str, card_id: str) -> Response:
        """D276: a classmate's card said to be wrong: out of this deck, and counted for the class."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        card = service.card_view(store, subscription, card_id)
        try:
            service.update_subscription(
                store, token, lambda current: service.flag_class_card(store, current, card_id)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        course = quote(card["course"]) if card else ""
        return RedirectResponse(f"/p/{token}/cards?course={course}&saved=class_wrong", 303)

    @app.get("/p/{token}/cards/{card_id}", response_class=HTMLResponse)
    def card_page(request: Request, token: str, card_id: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        card = service.card_view(store, subscription, card_id)
        if card is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this card is not, or no longer, there"),
                token=token,
            )
        return page(request, "card.html", token=token, card=card, draft=card, tab="cards")

    @app.post("/p/{token}/cards/{card_id}", response_class=HTMLResponse)
    async def card_save(request: Request, token: str, card_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        form = await request.form(max_files=2, max_fields=10)
        fields = {k: str(v) for k, v in form.items() if not isinstance(v, UploadFile)}
        card = service.card_view(store, subscription, card_id)
        try:
            service.edit_card(store, subscription, card_id, fields, photos=await card_photos(form))
        except service.ServiceError as error:
            if card is None:
                return refused(request, token, error)
            return page(
                request, "card.html", 400, token=token, card=card, draft=fields, error=str(error), tab="cards"
            )
        return RedirectResponse(
            f"/p/{token}/cards?course={quote(fields.get('course', ''))}&saved=card_saved", 303
        )

    @app.post("/p/{token}/cards/{card_id}/delete")
    def card_delete(request: Request, token: str, card_id: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        card = service.card_view(store, subscription, card_id)
        service.delete_card(store, subscription, card_id)
        course = quote(card["course"]) if card else ""
        return RedirectResponse(f"/p/{token}/cards?course={course}&saved=card_deleted", 303)

    @app.get("/p/{token}/report/{kind}/{target}", response_class=HTMLResponse)
    def report_form(request: Request, token: str, kind: str, target: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        item = service.report_view(store, subscription, kind, target)
        if item is None or item["mine"]:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Not found"),
                message=service.translate("this post is not, or no longer, visible to you"),
                token=token,
            )
        return page(
            request, "report.html", token=token, item=item, reasons=service.REPORT_REASONS, tab="community"
        )

    @app.post("/p/{token}/report/{kind}/{target}", response_class=HTMLResponse)
    async def report_send(request: Request, token: str, kind: str, target: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        item = service.report_view(store, subscription, kind, target)
        try:
            if item is None:
                raise service.InvalidInput(
                    service.translate("this post is not, or no longer, visible to you")
                )
            service.report(store, token, kind, target, str(form.get("reason") or ""))
            if form.get("block") == "1" and item["author"]:
                service.block(store, token, item["author"]["handle"])
        except service.ServiceError as error:
            if item is None:
                return refused(request, token, error)
            return page(
                request,
                "report.html",
                400,
                token=token,
                item=item,
                reasons=service.REPORT_REASONS,
                error=str(error),
                tab="community",
            )
        service.log_event(store, token, "flagged", kind)
        blocked = form.get("block") == "1"
        return RedirectResponse(f"/p/{token}/community?saved={'blocked' if blocked else 'reported'}", 303)

    @app.post("/p/{token}/u/{handle}/block")
    async def block(request: Request, token: str, handle: str) -> Response:
        done = await circle_change(
            request, token, lambda: service.block(store, token, handle), f"/p/{token}/community?saved=blocked"
        )
        return done

    @app.post("/p/{token}/u/{handle}/unblock")
    async def unblock(request: Request, token: str, handle: str) -> Response:
        return await circle_change(
            request, token, lambda: service.unblock(store, token, handle), f"/p/{token}/people"
        )

    # ------------------------------------------------------------ the owner's review

    # D268 (the owner: "I really hope I am the only one who can point at something"): pointing at a part
    # of a page (D244) is the owner's alone, on the devices they mark from the review page. The mark is
    # a digest of the review key: worth nothing without it, and gone when the key changes.
    def point_mark() -> str:
        return hashlib.sha256(f"point-at-something\x1f{config.admin_token or ''}".encode()).hexdigest()

    def can_point(request: Request) -> bool:
        if len(config.admin_token or "") < 24:
            return False
        got = request.cookies.get(POINT_COOKIE, "")
        return bool(got) and secrets.compare_digest(got.encode(), point_mark().encode())

    def admin_key(key: str) -> bool:
        """Whether `key` is the owner's review key (CPS_ADMIN_TOKEN). Without one
        set, or with one too short to be secret, there is no review page."""
        expected = config.admin_token or ""
        return len(expected) >= 24 and secrets.compare_digest(key.encode(), expected.encode())

    @app.get("/admin/{key}", response_class=HTMLResponse)
    def admin(request: Request, key: str, saved: str = "") -> HTMLResponse:
        if not admin_key(key):
            return missing(request)
        notice = service.translate("Done.") if saved else None
        return page(request, "admin.html", key=key, items=service.moderation_view(store), saved=notice)

    @app.post("/admin/{key}/point")
    async def admin_point(request: Request, key: str) -> Response:
        """D268: this device may point at a part of a page, or no longer."""
        if not admin_key(key):
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        answer = RedirectResponse(f"/admin/{key}?saved=1", 303)
        if form.get("stop"):
            answer.delete_cookie(POINT_COOKIE, path="/")
        else:
            answer.set_cookie(
                POINT_COOKIE,
                point_mark(),
                max_age=365 * 24 * 3600,
                path="/",
                secure=base(request).startswith("https://"),
                httponly=True,
                samesite="lax",
            )
        return answer

    @app.get("/admin/{key}/usage", response_class=HTMLResponse)
    def admin_usage(request: Request, key: str) -> HTMLResponse:
        """What students use, over those who said yes (D96)."""
        if not admin_key(key):
            return missing(request)
        return page(request, "admin_usage.html", key=key, report=service.usage_report(store, config.clock()))

    @app.get("/admin/{key}/metrics", response_class=HTMLResponse)
    def admin_metrics(request: Request, key: str) -> HTMLResponse:
        """D284: the owner's measures on one page: activation, returns, classes, invitations, AI."""
        if not admin_key(key):
            return missing(request)
        return page(request, "admin_metrics.html", key=key, view=service.metrics_view(store, config.clock()))

    @app.get("/admin/{key}/students", response_class=HTMLResponse)
    def admin_students(request: Request, key: str) -> HTMLResponse:
        """D334: the students one by one, each a number."""
        if not admin_key(key):
            return missing(request)
        view = service.students_view(store, now=config.clock())
        return page(request, "admin_students.html", key=key, view=view)

    @app.get("/admin/{key}/ai", response_class=HTMLResponse)
    def admin_ai(request: Request, key: str, month: str = "") -> HTMLResponse:
        """D312: what AI costs, a month at a time, and what to look at to make it cost less."""
        if not admin_key(key):
            return missing(request)
        view = service.ai_costs_view(store, month[:7], config.clock())
        return page(request, "admin_ai.html", key=key, view=view)

    @app.get("/admin/{key}/ai.csv")
    def admin_ai_file(request: Request, key: str, month: str = "") -> Response:
        """The month's calls to work on elsewhere: students as numbers, nothing they wrote."""
        if not admin_key(key):
            return missing(request)
        return ai_file(month)

    def ai_file(month: str) -> Response:
        name, text = service.ai_costs_file(store, month[:7], config.clock())
        held = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
        return Response(text, media_type="text/csv; charset=utf-8", headers=held)

    # D317 (the owner: "sì", to opening it from inside the app, from their own account alone): the
    # pages above that only read, under You. What acts on a student (messages, reset links, reports,
    # codes) stays behind the key.
    def dashboard_for(request: Request, token: str) -> str:
        """What `service.owner_access` says of this browser on this plan: "yes", "confirm" or "". An
        e-mail shown on the screen (`cps demo`) proves nothing about who reads that address."""
        if not config.accounts or config.show_mail:
            return ""
        account = owner_here(request, token)
        return service.owner_access(account, config.owner or config.contact, mails=config.mailer is not None)

    def name_project(request: Request, token: str) -> str:
        """The project a student's name is asked for (D335, D337), or "" where it is not: on a server that
        names no project, or nobody who answers for the data; for the owner's own plan; and in the demo,
        whose students are made up."""
        if not (config.accounts and config.controller and config.project) or config.show_mail:
            return ""
        return "" if dashboard_for(request, token) == "yes" else config.project

    def dashboard_page(request: Request, token: str, name: str, **context: Any) -> HTMLResponse:
        # Not a visit (the owner would count themselves by looking), and no tour of You over it.
        return page(request, name, token=token, tab="you", tour=None, hint=None, **context)

    @app.get("/p/{token}/dashboard", response_class=HTMLResponse)
    def dashboard(request: Request, token: str) -> HTMLResponse:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        now = config.clock()
        current = load(token)
        waits = current is not None and service.card_from(current, now) is None
        view = service.metrics_view(store, now)
        return dashboard_page(request, token, "admin_metrics.html", view=view, card_waits=waits)

    @app.post("/p/{token}/dashboard/card")
    def dashboard_card(request: Request, token: str) -> Response:
        """The card of the day on the owner's own plan before its semester (D425): theirs alone."""
        if dashboard_for(request, token) != "yes":
            return missing(request)
        service.update_subscription(store, token, lambda current: service.card_now(current, config.clock()))
        return RedirectResponse(f"/p/{token}/deck", 303)

    @app.get("/p/{token}/dashboard/students", response_class=HTMLResponse)
    def dashboard_students(request: Request, token: str) -> HTMLResponse:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        view = service.students_view(store, token, config.clock())
        return dashboard_page(request, token, "admin_students.html", view=view)

    @app.get("/p/{token}/dashboard/usage", response_class=HTMLResponse)
    def dashboard_usage(request: Request, token: str) -> HTMLResponse:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        report = service.usage_report(store, config.clock())
        return dashboard_page(request, token, "admin_usage.html", report=report)

    @app.get("/p/{token}/dashboard/ai", response_class=HTMLResponse)
    def dashboard_ai(request: Request, token: str, month: str = "") -> HTMLResponse:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        view = service.ai_costs_view(store, month[:7], config.clock())
        return dashboard_page(request, token, "admin_ai.html", view=view)

    # D368: the owner compares who writes the questions, on a lecture of their own: from inside the app alone,
    # for it is their lecture. Minutes long, so it is made while the page waits; kept while the server runs.
    trials: dict[str, dict | None] = {}  # by the owner's plan: None while it is made
    trial_lock = threading.Lock()

    def run_trial(token: str, key: str) -> None:
        found: dict | None = None
        try:
            found = service.try_writers(store, token, key, config.clock())
        except Exception as error:
            LOG.warning("the writers were not compared: %s", type(error).__name__)
        with trial_lock:
            trials[token] = found or {"label": "", "writers": []}

    @app.get("/p/{token}/dashboard/ai/try", response_class=HTMLResponse)
    def dashboard_trial(request: Request, token: str) -> HTMLResponse:
        subscription = load(token) if dashboard_for(request, token) == "yes" else None
        if subscription is None:
            return missing(request)
        with trial_lock:
            going, found = token in trials and trials[token] is None, trials.get(token)
        lectures = service.trial_lectures(store, subscription)
        about = service.trial_cost(max((x["chars"] for x in lectures), default=0))
        shown = {"lectures": lectures, "going": going, "found": found, "about": about}
        return dashboard_page(request, token, "admin_trial.html", **shown, ai_on=service.ai_on(subscription))

    @app.post("/p/{token}/dashboard/ai/try")
    async def dashboard_try(request: Request, token: str) -> Response:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        key = str(form.get("lecture") or "")[:40]
        with trial_lock:
            start = key != "" and not (token in trials and trials[token] is None)
            if start:
                trials[token] = None
        if start and read_inline:  # tests
            run_trial(token, key)
        elif start:
            threading.Thread(target=run_trial, args=(token, key), daemon=True).start()
        return RedirectResponse(f"/p/{token}/dashboard/ai/try", 303)

    @app.get("/p/{token}/dashboard/ai.csv")
    def dashboard_ai_file(request: Request, token: str, month: str = "") -> Response:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        return ai_file(month)

    # D359: a course kept out because whoever teaches it asked. Inside the app too, unlike what acts on a
    # student: the owner answers a teacher from wherever they are, and it can be undone.
    COURSES_OUT_NOTICES = {
        "out": "Kept out: nothing of it is read any more, and what the app had of it is deleted.",
        "back": "Let back: its students' next look at Moodle, within the hour, reads it again.",
    }

    def courses_out_page(
        request: Request,
        token: str = "",
        key: str = "",
        *,
        address: str = "",
        saved: str = "",
        error: str = "",
    ) -> HTMLResponse:
        try:
            view = service.courses_out_view(store, address[:600], token)
        except service.ServiceError as refusal:
            error = error or str(refusal)
            view = {**service.courses_out_view(store, token=token), "address": address[:600]}
        shown: dict[str, Any] = {
            "view": view,
            "error": error,
            "saved": service.translate(COURSES_OUT_NOTICES[saved]) if saved in COURSES_OUT_NOTICES else None,
        }
        if token:
            return dashboard_page(request, token, "admin_courses.html", **shown)
        return page(request, "admin_courses.html", key=key, **shown)

    async def course_out_or_back(request: Request, root: str) -> str:
        """What the page's button asked, done; where to go after."""
        form = await request.form(max_files=0, max_fields=4)
        if form.get("action") == "back":
            await run_in_threadpool(service.let_course_back, store, str(form.get("class") or "")[:40])
            return f"{root}/courses?saved=back"
        address = str(form.get("address") or "")[:600]
        await run_in_threadpool(service.keep_course_out, store, address, config.clock())
        return f"{root}/courses?saved=out"

    @app.get("/admin/{key}/courses", response_class=HTMLResponse)
    def admin_courses(request: Request, key: str, address: str = "", saved: str = "") -> HTMLResponse:
        if not admin_key(key):
            return missing(request)
        return courses_out_page(request, key=key, address=address, saved=saved)

    @app.post("/admin/{key}/courses", response_class=HTMLResponse)
    async def admin_course(request: Request, key: str) -> Response:
        if not admin_key(key):
            return missing(request)
        try:
            return RedirectResponse(await course_out_or_back(request, f"/admin/{key}"), 303)
        except service.ServiceError as error:
            return courses_out_page(request, key=key, error=str(error))

    @app.get("/p/{token}/dashboard/courses", response_class=HTMLResponse)
    def dashboard_courses(request: Request, token: str, address: str = "", saved: str = "") -> HTMLResponse:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        return courses_out_page(request, token, address=address, saved=saved)

    @app.post("/p/{token}/dashboard/courses", response_class=HTMLResponse)
    async def dashboard_course(request: Request, token: str) -> Response:
        if dashboard_for(request, token) != "yes":
            return missing(request)
        try:
            return RedirectResponse(await course_out_or_back(request, f"/p/{token}/dashboard"), 303)
        except service.ServiceError as error:
            return courses_out_page(request, token, error=str(error))

    # D234: before the launch, what the server is set to send and to ask, each tried in one tap.

    def checks_page(request: Request, key: str, status: int = 200, **found: Any) -> HTMLResponse:
        view = service.launch_checks_view(store, config.clock())
        view["mail"]["can_send"] = config.mailer is not None  # the mailer this server really uses
        return page(request, "admin_checks.html", status, key=key, view=view, contact=config.contact, **found)

    @app.get("/admin/{key}/checks", response_class=HTMLResponse)
    def admin_checks(request: Request, key: str) -> HTMLResponse:
        if not admin_key(key):
            return missing(request)
        return checks_page(request, key)

    @app.post("/admin/{key}/checks/mail", response_class=HTMLResponse)
    async def admin_check_mail(request: Request, key: str) -> HTMLResponse:
        """A test e-mail, handed to the SMTP server now: what it answered is on the page."""
        if not admin_key(key):
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        to = str(form.get("to") or config.contact or "")[:254]
        try:
            await run_in_threadpool(service.send_test_mail, config.mailer, to)
        except service.ServiceError as error:
            return checks_page(request, key, 400, mail_error=str(error), mail_to=to)
        return checks_page(request, key, mail_sent=to)

    @app.post("/admin/{key}/checks/ai", response_class=HTMLResponse)
    async def admin_check_ai(request: Request, key: str) -> HTMLResponse:
        """One short question to the coach's model: its words, or why there are none."""
        if not admin_key(key):
            return missing(request)
        try:
            answer = await run_in_threadpool(service.ask_test_question, store, config.clock())
        except service.ServiceError as error:
            return checks_page(request, key, 400, ai_error=str(error))
        return checks_page(request, key, 200 if answer["ok"] else 502, answer=answer)

    @app.get("/admin/{key}/premium", response_class=HTMLResponse)
    def admin_premium(request: Request, key: str) -> HTMLResponse:
        """The owner's premium codes and the month's AI spending (D176)."""
        if not admin_key(key):
            return missing(request)
        view = service.premium_codes_view(store, config.clock())
        return page(request, "admin_premium.html", key=key, view=view)

    @app.post("/admin/{key}/premium", response_class=HTMLResponse)
    async def admin_premium_make(request: Request, key: str) -> HTMLResponse:
        """A new code, shown once on the page that answers (D176)."""
        if not admin_key(key):
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        made, error = None, None
        most = str(form.get("most") or "1").strip()
        try:
            uses = int(most) if most.isdigit() else 0  # anything else is refused below
            made = service.make_premium_code(store, str(form.get("label") or ""), uses, config.clock())
        except service.ServiceError as failed:
            error = str(failed)
        view = service.premium_codes_view(store, config.clock())
        return page(
            request, "admin_premium.html", 400 if error else 200, key=key, view=view, made=made, error=error
        )

    @app.post("/admin/{key}/premium/{ident}/close")
    def admin_premium_close(request: Request, key: str, ident: str) -> Response:
        if not admin_key(key):
            return missing(request)
        service.close_premium_code(store, ident)
        return RedirectResponse(f"/admin/{key}/premium", 303)

    @app.post("/admin/{key}/review")
    async def admin_review(request: Request, key: str) -> Response:
        if not admin_key(key):
            return missing(request)
        form = await request.form(max_files=0, max_fields=4)
        keep = form.get("decision") == "keep"
        service.moderate(store, str(form.get("kind") or ""), str(form.get("target") or ""), keep)
        return RedirectResponse(f"/admin/{key}?saved=1", 303)

    @app.get("/admin/{key}/m/{name}")
    def admin_photo(key: str, name: str) -> Response:
        found = service.admin_photo(store, name) if admin_key(key) else None
        if found is None:
            return Response("not found\n", 404, media_type="text/plain")
        return Response(found[0], media_type=found[1], headers={"Cache-Control": "no-store"})

    @app.post("/p/{token}/review/seen")
    async def review_seen(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        week = str(form.get("week") or "")
        try:
            service.update_subscription(store, token, lambda current: service.hide_review(current, week))
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/language")
    async def language(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        chosen = str(form.get("lang") or "")
        try:
            service.update_subscription(
                store, token, lambda current: service.set_language(current, chosen, now=config.clock())
            )
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        service.log_event(store, token, "language", chosen)
        return RedirectResponse(f"/p/{token}/settings/look?saved=language", 303)

    @app.post("/p/{token}/appearance")
    async def appearance(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        chosen = str(form.get("theme") or "")
        try:
            service.update_subscription(store, token, lambda current: service.set_theme(current, chosen))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "theme", chosen)
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#appearance", 303)

    @app.post("/p/{token}/palette")
    async def palette(request: Request, token: str) -> Response:
        """D156: a theme for light, one for dark, or the accent, one tap each; into the look the device
        has drawn, where looks are drawn (D338)."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=4)
        part, value = str(form.get("part") or ""), str(form.get("value") or "")
        drawn = str(form.get("drawn") or "")[:60]
        try:
            service.update_subscription(
                store, token, lambda current: service.set_palette(current, part, value, drawn)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "palette", f"{part}:{value}")
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#themes", 303)

    @app.post("/p/{token}/look/keep")
    async def look_keep(request: Request, token: str) -> Response:
        """D338: the look the device drew, kept from now on."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        drawn = str(form.get("drawn") or "")[:60]
        try:
            service.update_subscription(store, token, lambda current: service.keep_look(current, drawn))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "palette", f"kept:{drawn}")
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#appearance", 303)

    @app.post("/p/{token}/look/next")
    async def look_next(request: Request, token: str) -> Response:
        """D302: Today's next step in the look's colour or its course's, and its icon, one tap each."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        colour, icon = str(form.get("colour") or "")[:10], str(form.get("icon") or "")[:20]
        try:
            service.update_subscription(
                store, token, lambda current: service.set_next_look(current, colour=colour, icon=icon)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#next-step", 303)

    @app.post("/p/{token}/palette/preset")
    async def palette_preset(request: Request, token: str) -> Response:
        """D300: a whole look in one tap."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        name = str(form.get("preset") or "")[:20]
        try:
            service.update_subscription(
                store, token, lambda current: service.set_palette_preset(current, name)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "palette", f"preset:{name}")
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#themes", 303)

    @app.post("/p/{token}/motion")
    async def motion(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        chosen = str(form.get("motion") or "")
        try:
            service.update_subscription(store, token, lambda current: service.set_motion(current, chosen))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "motion", chosen)
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#appearance", 303)

    @app.post("/p/{token}/size")
    async def size(request: Request, token: str) -> Response:
        """D329: the size of text and icons on a phone; from a game or a card it is changed in place, and
        only kept here."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        chosen = str(form.get("size") or "")[:20]
        in_place = "application/json" in request.headers.get("accept", "")
        try:
            service.update_subscription(store, token, lambda current: service.set_size(current, chosen))
        except service.ServiceError as error:
            return JSONResponse({"error": str(error)}, 400) if in_place else refused(request, token, error)
        service.log_event(store, token, "size", chosen)
        if in_place:
            return JSONResponse({"size": chosen})
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#size", 303)

    @app.post("/p/{token}/glass")
    async def glass(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        chosen = str(form.get("glass") or "")
        try:
            service.update_subscription(store, token, lambda current: service.set_glass(current, chosen))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "glass", chosen)
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#appearance", 303)

    @app.post("/p/{token}/tour")
    async def tour_seen(request: Request, token: str) -> Response:
        """Spark's tour of a section, finished or skipped (D77): tour.js says so, and
        the section shows it no more."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        name = str(form.get("name") or "")
        try:
            service.update_subscription(store, token, lambda current: service.see_tour(current, name))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "tour", name)
        return Response(status_code=204)

    @app.post("/p/{token}/tour/again")
    async def tour_again(request: Request, token: str) -> Response:
        """Every tour shown again, from Settings (D77): Today's first."""
        if load(token) is None:
            return missing(request)
        service.update_subscription(store, token, service.reset_tours)
        service.log_event(store, token, "tour", "again")
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/tip-setting")
    async def tip_setting(request: Request, token: str) -> Response:
        """Tips on Today and Focus, on or off (D63)."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        chosen = str(form.get("tips") or "")
        try:
            service.update_subscription(store, token, lambda current: service.set_tips(current, chosen))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "tips setting", chosen)
        return RedirectResponse(f"/p/{token}/settings/look?saved=theme#appearance", 303)

    @app.get("/p/{token}/agenda", response_class=HTMLResponse)
    def agenda(request: Request, token: str, w: int = 0) -> HTMLResponse:
        """The week as a list of days: the calendar for a browser without scripts."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if subscription.plan is None:
            return RedirectResponse(f"/p/{token}", 303)  # type: ignore[return-value]
        w = max(-8, min(w, 60))
        return page(
            request,
            "agenda.html",
            token=token,
            agenda=service.agenda(subscription, w, config.clock()),
            tab="calendar",
        )

    def days_shown(start: str | None, days: int) -> tuple[date | None, int]:
        try:
            first = date.fromisoformat(start) if start else None
        except ValueError:
            raise service.InvalidInput(f"{start!r} is not a date like 2026-10-05") from None
        return first, max(1, min(days, service.CALENDAR_MOST_DAYS))

    @app.get("/p/{token}/calendar.json")
    def calendar(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        try:
            first, count = days_shown(start, days)
            view = service.calendar_view(
                subscription,
                first,
                count,
                config.clock(),
                service.proof_posts(store, token),
                service.studied_apart(store, subscription, first, count, config.clock()),
            )
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        return JSONResponse({**view, "sun": _sun_colours(view["sun"])})

    @app.post("/p/{token}/busy")
    async def busy_now(request: Request, token: str) -> Response:
        """D275: busy from now, in one tap on Today; the plan made again around it."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        span, until = str(form.get("for") or ""), str(form.get("until") or "")[:5]
        try:
            fresh = service.update_subscription(
                store, token, lambda current: service.busy_now(current, span, until, now=config.clock())
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        if fresh is None:
            return missing(request)
        service.log_event(store, token, "busy now", span)
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/activities")
    async def activities(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        """The calendar's busy times, all of them, as the page holds them after an
        edit; the plan is made again at once and the new calendar returned."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "Too many changes; try again in a while."}, 429)
        if int(request.headers.get("content-length") or 0) > 64 * 1024:
            return JSONResponse({"message": "too many busy times"}, 413)
        was: list[service.Subscription] = []
        now = config.clock()

        def change(current: service.Subscription) -> service.Subscription:
            was[:] = [current]
            # D412: what the plan had stays where it was, but for what has no place left.
            put = service.stay_put(current, now)
            with service.plan_waits(setting_week(request)):
                return service.revise_subscription(put, busy_rows=rows, now=now, strict=False)

        try:
            rows = await request.json()
            if not isinstance(rows, list) or len(rows) > 200 or not all(isinstance(r, dict) for r in rows):
                raise service.InvalidInput("busy times come as a list of at most 200 rows")
            first, count = days_shown(start, days)
            fresh = service.update_subscription(store, token, change)
            if fresh is None:
                return JSONResponse({"message": "no such plan"}, 404)
            undo.keep(token, was[0], fresh, now)
            keep_week(request, was[0], fresh, now)
            view = service.calendar_view(
                fresh,
                first,
                count,
                now,
                service.proof_posts(store, token),
                service.studied_apart(store, fresh, first, count, now),
            )
            view |= {"made_room": service.made_room(was[0], fresh, now), "undo": True}
        except ValueError:  # the body is not JSON
            return JSONResponse({"message": "not a list of busy times"}, 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        service.log_event(store, token, "activities", str(len(rows)))
        return JSONResponse({**view, "sun": _sun_colours(view["sun"])})

    async def session_change(
        request: Request,
        token: str,
        sid: str,
        start: str | None,
        days: int,
        change: Callable[[service.Subscription, dict], service.Subscription],
        kind: str,
        *,
        by_hand: bool = False,
    ) -> Response:
        """A change to one session from the calendar (move, unpin, report): applied
        without losing a concurrent write, answered with the new calendar. One made `by_hand`, a box
        put elsewhere, can be taken back, and says how many other sessions made room for it (D412)."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": "Too many changes; try again in a while."}, 429)
        if int(request.headers.get("content-length") or 0) > 4096:
            return JSONResponse({"message": "too long"}, 413)
        try:
            body = await request.json() if int(request.headers.get("content-length") or 0) else {}
            if not isinstance(body, dict):
                raise service.InvalidInput("not a change to a session")
            first, count = days_shown(start, days)
            was: list[service.Subscription] = []

            def changed(current: service.Subscription) -> service.Subscription:
                was[:] = [current]
                with service.plan_waits(setting_week(request)):
                    return change(current, body)

            fresh = service.update_subscription(store, token, changed)
            if fresh is None:
                return JSONResponse({"message": "no such plan"}, 404)
            view = service.calendar_view(
                fresh,
                first,
                count,
                config.clock(),
                service.proof_posts(store, token),
                service.studied_apart(store, fresh, first, count, config.clock()),
            )
            keep_week(request, was[0], fresh, config.clock())
            if by_hand:
                undo.keep(token, was[0], fresh, config.clock())
                room = service.made_room(was[0], fresh, config.clock(), {sid})
                view |= {"made_room": room, "undo": True}
                if service.waits(was[0]) and not service.waits(fresh):  # the week was set (D414)
                    view["moved"] = service.sessions_moved(was[0], fresh, config.clock())
        except ValueError:
            return JSONResponse({"message": "not a change to a session"}, 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        service.log_event(store, token, kind, str(body.get("outcome", body.get("action", ""))))
        return JSONResponse({**view, "sun": _sun_colours(view["sun"])})

    @app.post("/p/{token}/test/move.json")
    async def test_move(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        """D277: a test moved to when it really is, from its sheet on the calendar."""

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            return service.move_test(
                service.stay_put(current, config.clock()),
                str(body.get("at") or ""),
                str(body.get("ref") or ""),
                str(body.get("day") or ""),
                str(body.get("start") or ""),
                str(body.get("end") or ""),
                now=config.clock(),
            )

        return await session_change(request, token, "", start, days, change, "test move", by_hand=True)

    # D413: a class of the timetable, or an exam the student gave the day of, put where it is.
    @app.post("/p/{token}/lecture/move.json")
    async def class_move(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            minutes = None if body.get("minutes") is None else int(body["minutes"])
            at, ref, to = (str(body.get(k) or "") for k in ("at", "ref", "to"))
            return service.move_class(current, at, ref, to, minutes, now=config.clock())

        return await session_change(request, token, "", start, days, change, "class move", by_hand=True)

    @app.post("/p/{token}/exam/move.json")
    async def exam_move(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            course, to = str(body.get("course") or ""), str(body.get("to") or "")
            return service.move_exam(current, course, to, now=config.clock())

        return await session_change(request, token, "", start, days, change, "exam move", by_hand=True)

    # D412: the last change by hand taken back whole, and the whole plan made again around the calendar.
    @app.post("/p/{token}/undo.json")
    async def undo_last(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        kept = undo.take(token, config.clock())

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            if kept is None:
                raise service.nothing_to_undo()
            return undo.back(current, *kept)

        return await session_change(request, token, "", start, days, change, "undo")

    @app.post("/p/{token}/again.json")
    async def again(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            fresh = service.plan_again(current, now=config.clock())
            return service.week_is_set(fresh, config.clock()) if body.get("week") else fresh

        return await session_change(request, token, "", start, days, change, "plan again", by_hand=True)

    # D414: the week's commitments put in while the plan waits. Each is saved as it is made, by the address
    # that takes it on any other day, asked with `waits=1`; the plan is made by `again.json`, or by leaving.
    def setting_week(request: Request) -> bool:
        return request.query_params.get("waits") == "1"

    def keep_week(
        request: Request, was: service.Subscription, fresh: service.Subscription, now: datetime
    ) -> None:
        """What to go back to, all of it, from the first change made while setting the week."""
        if not service.waits(fresh):
            return
        if setting_week(request) and not service.waits(was):
            weeks.keep(fresh.token, was, fresh, now)
        else:  # one more, or the plan just made taken back
            weeks.follow(fresh.token, fresh)

    @app.post("/p/{token}/week/back.json")
    async def week_back(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        """Out of the setting of the week, as it was before it."""
        kept = weeks.take(token, config.clock())

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            if not service.waits(current):
                return current  # nothing was changed
            if kept is None:
                raise service.nothing_to_undo()
            return undo.back(current, *kept)

        return await session_change(request, token, "", start, days, change, "week back")

    @app.post("/p/{token}/week/not-now")
    async def week_not_now(request: Request, token: str) -> Response:
        """Today's question about the week put away until the next."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        service.update_subscription(store, token, lambda s: service.week_is_set(s, config.clock()))
        service.log_event(store, token, "week", "not now")
        return RedirectResponse(f"/p/{token}", 303)

    # A class of the timetable skipped, caught up on alone, or kept (D60).
    @app.post("/p/{token}/lecture.json")
    async def lecture_json(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        """From the calendar: answered with the calendar as it is after the change."""

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            return service.change_lecture(
                service.stay_put(current, config.clock()),
                str(body.get("at") or ""),
                str(body.get("ref") or ""),
                str(body.get("action") or ""),
                every_week=bool(body.get("every_week")),
                exempt=bool(body.get("exempt")),
                free=bool(body.get("free")),
                now=config.clock(),
            )

        return await session_change(request, token, "", start, days, change, "lecture", by_hand=True)

    @app.post("/p/{token}/lecture")
    async def lecture_form(request: Request, token: str) -> Response:
        """From the week's list, the calendar for a browser without scripts."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        fields = {k: str(v) for k, v in form.items()}
        # One form, one button per choice: "skip-weekly" is a skip every week.
        action = fields.get("action", "")
        weekly = action.endswith("-weekly")
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.change_lecture(
                    current,
                    fields.get("at", ""),
                    fields.get("ref", ""),
                    action.removesuffix("-weekly"),
                    every_week=weekly,
                    exempt=fields.get("exempt") == "1",
                    free=fields.get("free") == "1",
                    now=config.clock(),
                ),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "lecture", fields.get("action", ""))
        week = fields.get("w", "0")
        return RedirectResponse(f"/p/{token}/agenda?w={int(week) if week.lstrip('-').isdigit() else 0}", 303)

    # D195: the to-do page, written a line at a time.
    @app.get("/p/{token}/todo", response_class=HTMLResponse)
    def todo_page(request: Request, token: str, view: str = "") -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "todo.html",
            token=token,
            tab="tasks",
            board=view == "board",  # D202: the open lines by day
            view=service.todo_view(subscription, config.clock()),
            groups=service.todo_groups(store, subscription, config.clock()),  # D204
        )

    def todo_back(token: str, back: str) -> str:
        """Where a to-do form returns: Today, the calendar, a course's page (D202), the
        board, or the to-do page."""
        if re.fullmatch(r"courses/\d{1,3}", back):
            return f"/p/{token}/{back}#todo"
        if re.fullmatch(r"hq(/x?[0-9a-f]{8,10})?", back):  # D375: the headquarters, or a page of it
            return f"/p/{token}/{back}"
        return {
            "today": f"/p/{token}",
            "calendar": f"/p/{token}/week",
            "board": f"/p/{token}/todo?view=board",
        }.get(back, f"/p/{token}/todo")

    @app.post("/p/{token}/todo")
    async def todo_add(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        line, after = str(form.get("line") or ""), str(form.get("after") or "")
        back, course = str(form.get("back") or ""), str(form.get("course") or "")
        sheet = str(form.get("page") or "")
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.add_todo_lines(
                    current, line, after=after, course=course, page=sheet, now=config.clock()
                ),
            )
        except service.ServiceError as error:
            return todo_refused(request, token, error)
        service.log_event(store, token, "todo", "add")
        return RedirectResponse(todo_back(token, back), 303)

    @app.post("/p/{token}/todo/{what}")
    async def todo_clear(request: Request, token: str, what: str) -> Response:
        if load(token) is None or what not in ("clear", "template"):
            return missing(request)
        form = await request.form(max_files=0, max_fields=4)
        fields = {k: str(v) for k, v in form.items()}
        if what == "clear":  # the lines done, or a list just pasted, taken back (D355)
            lines = fields.get("lines", "").split()
            service.update_subscription(
                store,
                token,
                lambda current: (
                    service.drop_todo(current, lines, now=config.clock())
                    if lines
                    else service.clear_done(current)
                ),
            )
        else:  # D202: a template's lines at once
            try:
                service.update_subscription(
                    store,
                    token,
                    lambda current: service.add_template(
                        current, fields.get("template", ""), fields.get("course", ""), now=config.clock()
                    ),
                )
            except service.ServiceError as error:
                return todo_refused(request, token, error)
            service.log_event(store, token, "todo", "template")
        return RedirectResponse(todo_back(token, fields.get("back", "")), 303)

    @app.post("/p/{token}/todo/{item}/{what}")
    async def todo_line(request: Request, token: str, item: str, what: str) -> Response:
        subscription = load(token)
        if subscription is None or what not in ("tick", "edit", "change", "card", "day", "share", "far"):
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        fields = {k: str(v) for k, v in form.items()}
        now = config.clock()
        if what == "share":  # D204: the line on a study group's list too
            try:
                service.share_todo(store, subscription, item, fields.get("group", ""), now=now)
            except service.ServiceError as error:
                return todo_refused(request, token, error)
            service.log_event(store, token, "todo", what)
            return RedirectResponse(todo_back(token, fields.get("back", "")), 303)

        def change(current: service.Subscription) -> service.Subscription:
            if what == "tick":
                return service.tick_todo(current, item, fields.get("done") == "1", now=now)
            if what == "far":  # D375: how far a piece is, in quarters
                return service.set_far(current, item, int(fields.get("far", "")), now=now)
            if what == "edit":
                return service.edit_todo(current, item, fields.get("text", ""), now=now)
            if what == "card":  # D202: a note's flashcard
                return service.todo_card(store, current, item, now)
            if what == "day":  # D202: a card dropped on the board's column
                return service.plan_mind_item(current, item, fields.get("day", ""), now=now)
            return service.change_todo(
                current,
                item,
                fields.get("how", ""),
                to=fields.get("to", ""),
                page=fields.get("page", ""),
                onto=fields.get("onto"),  # D410: dropped on another page's card
                now=now,
            )

        try:
            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            return todo_refused(request, token, error)
        except ValueError:  # how far, not in quarters
            return missing(request)
        service.log_event(store, token, "todo", what)
        return RedirectResponse(todo_back(token, fields.get("back", "")), 303)

    # D375: the headquarters, a page for each thing being prepared.
    @app.get("/p/{token}/hq", response_class=HTMLResponse)
    def hq(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.hq_view(subscription, config.clock())
        return page(request, "hq.html", token=token, tab="hq", view=view)

    @app.get("/p/{token}/hq/{sheet}", response_class=HTMLResponse)
    def hq_page(request: Request, token: str, sheet: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        try:
            view = service.hq_page(subscription, sheet, config.clock())
        except service.InvalidInput:  # taken away, or an exam that is over
            return RedirectResponse(f"/p/{token}/hq", 303)
        way = service.brief_ai(subscription)
        return page(request, "hq_page.html", token=token, tab="hq", v=view, brief_ai=way)

    def hq_refused(request: Request, token: str, error: Exception, typed: str = "") -> HTMLResponse:
        """The headquarters again, with why something was not done."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.hq_view(subscription, config.clock())
        more = {"error": str(error), "typed": typed}
        return page(request, "hq.html", 400, token=token, tab="hq", view=view, **more)

    @app.post("/p/{token}/hq")
    async def hq_add(request: Request, token: str) -> Response:
        """A page from the line that names it, or from a deadline of the plan's; then the page itself. Or the
        pages by their days again (D410)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        if form.get("sort") == "day":
            service.update_subscription(store, token, service.hq_by_day)
            return RedirectResponse(f"/p/{token}/hq", 303)
        line, task, now, made = str(form.get("line") or ""), str(form.get("task") or ""), config.clock(), ""

        def change(current: service.Subscription) -> service.Subscription:
            nonlocal made
            changed, made = (
                service.page_for_task(current, task, now=now)
                if task
                else service.add_page(current, line, str(form.get("kind") or ""), now=now)
            )
            return changed

        try:
            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            return hq_refused(request, token, error, line)
        service.log_event(store, token, "hq", "page")
        return RedirectResponse(f"/p/{token}/hq/{made}", 303)

    @app.post("/p/{token}/hq/{sheet}")
    async def hq_change(request: Request, token: str, sheet: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=8)
        fields = {k: str(v) for k, v in form.items()}
        now = config.clock()
        if "move" in fields:  # D410: its card, among the others
            how, to = fields["move"], fields.get("to", "")
            try:
                service.update_subscription(
                    store, token, lambda current: service.move_page(current, sheet, how, to=to, now=now)
                )
            except service.ServiceError as error:
                return hq_refused(request, token, error)
            return RedirectResponse(f"/p/{token}/hq", 303)
        try:
            service.update_subscription(
                store, token, lambda current: service.change_page(current, sheet, fields, now=now)
            )
        except service.ServiceError as error:
            return hq_again(request, token, sheet, error)
        return RedirectResponse(f"/p/{token}/hq" + ("" if fields.get("done") == "1" else f"/{sheet}"), 303)

    def hq_again(request: Request, token: str, sheet: str, error: Exception) -> Response:
        """The page itself, with why something was refused."""
        subscription = load(token)
        try:
            view = service.hq_page(subscription, sheet, config.clock()) if subscription else None
        except service.InvalidInput:
            view = None
        if subscription is None or view is None:
            return RedirectResponse(f"/p/{token}/hq", 303)
        way = service.brief_ai(subscription)
        return page(
            request, "hq_page.html", 400, token=token, tab="hq", v=view, error=str(error), brief_ai=way
        )

    @app.post("/p/{token}/hq/{sheet}/brief", response_class=HTMLResponse)
    async def hq_brief(request: Request, token: str, sheet: str) -> Response:
        """D385: the project's assignment, a file or its text, read into a proposal; neither is kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=2, max_part_size=1024 * 1024)
        upload, text = form.get("file"), str(form.get("text") or "")
        try:
            if isinstance(upload, UploadFile) and upload.filename:
                data = await upload.read(service.NOTES_FILE_MOST + 1)
                text, _note = await run_in_threadpool(service.notes_file_text, upload.filename, data)
            if isinstance(upload, UploadFile):
                await upload.close()
            view = await run_in_threadpool(
                service.read_brief, store, subscription, sheet, text, config.clock()
            )
        except service.ServiceError as error:
            return hq_again(request, token, sheet, error)
        service.log_event(store, token, "hq", "brief-ai" if view["by_ai"] else "brief")
        return page(request, "hq_brief.html", token=token, tab="hq", v=view)

    @app.get("/p/{token}/hq/{sheet}/brief")
    def hq_brief_again(token: str, sheet: str) -> Response:
        return RedirectResponse(f"/p/{token}/hq/{sheet}", 303)  # a proposal is not kept to be shown again

    @app.post("/p/{token}/hq/{sheet}/brief/add")
    async def hq_brief_add(request: Request, token: str, sheet: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=80)
        take = {str(x) for x in form.getlist("take")}
        steps = [str(s) for i, s in enumerate(form.getlist("step")) if str(i) in take]
        fields = {k: str(form.get(k) or "") for k in ("due", "at", "note")}
        usual = form.get("usual") == "1"
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.add_brief(
                    current, sheet, steps=steps, replace_usual=usual, now=config.clock(), **fields
                ),
            )
        except service.ServiceError as error:
            return hq_again(request, token, sheet, error)
        return RedirectResponse(f"/p/{token}/hq/{sheet}", 303)

    @app.post("/p/{token}/hq/{sheet}/delete")
    def hq_delete(request: Request, token: str, sheet: str) -> Response:
        if load(token) is None:
            return missing(request)
        with contextlib.suppress(service.ServiceError):  # gone already
            service.update_subscription(
                store, token, lambda current: service.drop_page(current, sheet, now=config.clock())
            )
        return RedirectResponse(f"/p/{token}/hq", 303)

    def todo_refused(request: Request, token: str, error: Exception) -> HTMLResponse:
        subscription = load(token)
        view = (
            service.todo_view(subscription, config.clock())
            if subscription
            else {"rows": [], "done": [], "others": [], "open": 0}
        )
        groups = service.todo_groups(store, subscription, config.clock()) if subscription else []
        return page(
            request, "todo.html", 400, token=token, tab="tasks", view=view, groups=groups, error=str(error)
        )

    # D194: tests the timetable does not show, course by course.
    @app.get("/p/{token}/tests", response_class=HTMLResponse)
    def tests_page(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "tests.html",
            token=token,
            tab="courses",
            view=service.tests_view(subscription, config.clock()),
        )

    @app.post("/p/{token}/tests/{what}")
    async def tests_change(request: Request, token: str, what: str) -> Response:
        subscription = load(token)
        if subscription is None or what not in ("quizzes", "add", "remove"):
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=8)
        fields = {k: str(v) for k, v in form.items()}
        course, now = fields.get("course", ""), config.clock()

        def change(current: service.Subscription) -> service.Subscription:
            if what == "quizzes":
                return service.set_quizzes(current, course, fields.get("on") == "1", now=now)
            if what == "add":
                return service.add_test(
                    current,
                    course,
                    fields.get("day", ""),
                    fields.get("time", ""),
                    exempt=fields.get("exempt") == "1",
                    now=now,
                )
            return service.remove_test(current, course, fields.get("when", ""), now=now)

        try:
            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            fresh = load(token) or subscription
            return page(
                request,
                "tests.html",
                400,
                token=token,
                tab="courses",
                view=service.tests_view(fresh, now),
                error=str(error),
            )
        service.log_event(store, token, "tests", what)
        place = fields.get("at", "")
        anchor = f"#{place}" if re.fullmatch(r"t-\d+", place) else ""
        return RedirectResponse(f"/p/{token}/tests{anchor}", 303)

    @app.post("/p/{token}/sessions/{sid}/move")
    async def move(
        request: Request, token: str, sid: str, start: str | None = None, days: int = 7
    ) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            # D303: `minutes` gives it another length too, from its edge or its sheet.
            minutes = None if body.get("minutes") is None else int(body["minutes"])
            return service.move_session(
                current, sid, str(body.get("to") or ""), minutes=minutes, now=config.clock()
            )

        return await session_change(request, token, sid, start, days, change, "move", by_hand=True)

    @app.post("/p/{token}/task.json")
    async def task_tick(request: Request, token: str, start: str | None = None, days: int = 7) -> Response:
        """D303: a task due ticked off, or reopened, from the calendar's all-day row."""

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            name, done = str(body.get("name") or ""), bool(body.get("done", True))
            return service.set_task_done(current, name, done, now=config.clock())

        return await session_change(request, token, "", start, days, change, "finished")

    @app.post("/p/{token}/routine.json")
    async def routine_change(
        request: Request, token: str, start: str | None = None, days: int = 7
    ) -> Response:
        """D303: the student's day, lunch or trip changed on the calendar, only what is sent."""

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            return service.change_routine(current, body, now=config.clock())

        return await session_change(request, token, "", start, days, change, "routine", by_hand=True)

    @app.post("/p/{token}/sessions/{sid}/unpin")
    async def unpin(
        request: Request, token: str, sid: str, start: str | None = None, days: int = 7
    ) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            return service.unpin_session(current, sid, now=config.clock())

        return await session_change(request, token, sid, start, days, change, "unpin")

    @app.post("/p/{token}/sessions/{sid}/missed")
    async def missed_json(
        request: Request, token: str, sid: str, start: str | None = None, days: int = 7
    ) -> Response:
        """D343: a self-test's lectures missed, or attended after all (`there`), from the calendar."""

        def change(current: service.Subscription, body: dict) -> service.Subscription:
            said = service.was_there if body.get("there") else service.miss_session
            return said(current, sid, now=config.clock())

        return await session_change(request, token, sid, start, days, change, "missed")

    @app.post("/p/{token}/sessions/{sid}/report")
    async def report_json(
        request: Request, token: str, sid: str, start: str | None = None, days: int = 7
    ) -> Response:
        def change(current: service.Subscription, body: dict) -> service.Subscription:
            return service.report_session(current, sid, str(body.get("outcome") or ""), now=config.clock())

        return await session_change(request, token, sid, start, days, change, "report")

    @app.get("/p/{token}/settings", response_class=HTMLResponse)
    def settings(request: Request, token: str, new: int = 0, saved: str = "") -> HTMLResponse:
        """Setting up's exams (D98) with `new`, else the list of Settings' pages (D103)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if new:
            running = service.first_run(subscription) is not None
            values = (
                service.first_run_exams(store, subscription) if running else service.setup_view(subscription)
            )
            return page(
                request,
                "settings.html",
                token=token,
                values=values,
                sentence=service.setup_sentence(values),
                new=True,
                empty_rows=forms.EMPTY_ROWS,
                typed_rows=forms.TYPED_EXAMS,
                tab="settings",
                saved=_notice(saved),
                found=service.timetable_found(subscription, config.clock()),  # D333
            )
        owner = owner_here(request, token)
        return page(
            request,
            "settings.html",
            token=token,
            new=False,
            rows=settings_rows(bool(owner and not owner.guest)),
            # D161: what each part is set to, on its card.
            overview=service.settings_overview(
                store,
                subscription,
                login=service.email_account_view(store, owner) if owner and not owner.guest else None,
                now=config.clock(),
            ),
            tab="settings",
            saved=_notice(saved),
        )

    def settings_part(
        request: Request,
        subscription: service.Subscription,
        part: str,
        status: int = 200,
        values: dict | None = None,
        **extra: Any,
    ) -> HTMLResponse:
        token = subscription.token
        owner = owner_here(request, token)
        row = next(r for r in settings_rows(bool(owner and not owner.guest)) if r["part"] == part)
        return page(
            request,
            "settings_part.html",
            status,
            token=token,
            part=part,
            row=row,
            values=values or service.setup_view(subscription),
            new=False,
            empty_rows=forms.EMPTY_ROWS,
            tab="settings",
            ai={"available": service.ai_available(), "on": service.ai_on(subscription)},
            premium=service.premium_view(subscription),
            account=service.account_view(store, subscription, config.clock()),
            login=service.email_account_view(store, owner) if owner and not owner.guest else None,
            show_mail=config.show_mail,
            reminders=service.reminders_view(store, subscription),
            tips_on=service.tips_on(subscription),
            why_tip=service.tip_here(subscription, "week", config.clock()) if part == "week" else None,
            palette_choices=service.palette_view(subscription) if part == "look" else None,
            next_look=service.next_look(subscription) if part == "look" else None,  # D302
            side_you=service.side_you(subscription) if part == "look" else None,  # D362
            usage=service.usage_answer(store, token),
            name_project=name_project(request, token) if part == "data" else "",
            name_shown=service.owner_sees_name(subscription),
            **extra,
        )

    @app.get("/p/{token}/today/edit", response_class=HTMLResponse)
    def today_edit(request: Request, token: str) -> HTMLResponse:
        """D155: Today's widgets, each on or off."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "today_edit.html",
            token=token,
            tab="today",
            widgets=service.today_widgets_view(subscription),
            start=service.TODAY_START,
        )

    @app.post("/p/{token}/today/edit", response_class=HTMLResponse)
    async def today_edit_save(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=len(service.TODAY_WIDGETS) + 2)
        chosen = [str(w) for w in form.getlist("widget")]
        try:
            service.update_subscription(
                store, token, lambda current: service.set_today_widgets(current, chosen)
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "today_widgets", ",".join(chosen))
        return RedirectResponse(f"/p/{token}?saved=today", 303)

    @app.post("/p/{token}/deadlines/preview", response_class=HTMLResponse)
    async def deadlines_preview(request: Request, token: str) -> Response:
        """D154: what a learning platform's link would bring, shown as it is pasted while
        setting up, before anything is saved."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        url = str(form.get("url") or "").strip()
        found = (
            service.deadlines_preview(url, subscription.options["tz"], now=config.clock(), fetch=config.fetch)
            if url
            else None
        )
        return page(request, "_deadlines_found.html", token=token, found=found)

    @app.get("/p/{token}/settings/{part}", response_class=HTMLResponse)
    def settings_page(
        request: Request, token: str, part: str, saved: str = "", login_error: str = ""
    ) -> HTMLResponse:
        """One row of Settings on its own page (D103)."""
        subscription = load(token)
        if subscription is None or part not in SETTINGS_PARTS:
            return missing(request)
        notice = service.translate(SETTINGS_NOTICES[saved]) if saved in SETTINGS_NOTICES else _notice(saved)
        return settings_part(request, subscription, part, saved=notice, login_error=login_error[:300])

    @app.post("/p/{token}/settings", response_class=HTMLResponse)
    async def save_settings(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=400)
        raw = {k: str(v) for k, v in form.items()}
        values = forms.settings_values(raw, [str(d) for d in form.getlist("rest")])
        new = raw.get("new") == "1"
        running = new and service.first_run(subscription) is not None
        from_plan = running and raw.get("back") == "plan"  # D309: the sentence, under the plan
        # D103: a page of Settings saves its part alone; setting up saves it all.
        part = raw.get("part", "")
        try:
            # D173: Settings' weekly busy times, one card each, back to one row a day.
            values["activities"] += forms.weekly_busy(form)
            # D154: the busy times added with their shifts (D172), in setting up's sentence
            # and, since D173, in Settings: one row a day.
            quick = service.routine_rows(forms.quick_busy(form))
            values["activities"] += [{**r, "date": ""} for r in quick]
            if part == "add":
                rows = values["subjects"]

                def revise(current: service.Subscription) -> service.Subscription:
                    stored = service.setup_view(current)["subjects"]
                    return service.revise_subscription(
                        current, now=config.clock(), fetch=config.fetch, **forms.exam_revision(stored, rows)
                    )

            else:
                # The week told before any exam is kept, as on the calendar (AUDIT 219).
                planned = bool(subscription.subjects or subscription.options.get("tasks"))
                change = (
                    {**forms.week_revision(values), "strict": planned}
                    if part == "week"
                    else forms.deadlines_revision(values)
                    if part == "deadlines"
                    # D309: "I don't know them yet": the week as it is, the exams as they were.
                    else {**forms.week_revision(values), "strict": False}
                    if running and raw.get("skip") == "1"
                    # None ticked is an answer too: no exam yet.
                    else {**forms.revision(values), "strict": bool(values["subjects"]) or not running}
                )

                def revise(current: service.Subscription) -> service.Subscription:
                    kept = (
                        {"tasks": service.with_task_marks(current, change["tasks"])}
                        if "tasks" in change
                        else {}
                    )
                    return service.revise_subscription(
                        current, now=config.clock(), fetch=config.fetch, **{**change, **kept}
                    )

            service.update_subscription(store, token, revise)
        except service.ServiceError as error:
            if part in ("week", "deadlines", "add"):
                # The page again, with what was typed in its part (D103).
                stored = service.setup_view(subscription)
                typed = (
                    {k: values[k] for k in WEEK_VALUES if values.get(k) is not None}
                    if part == "week"
                    else {"tasks": values["tasks"], "deadlines_url": values["deadlines_url"] or ""}
                    if part == "deadlines"
                    else {}
                )
                if "day" in typed:
                    typed["day"] = {**stored["day"], **typed["day"]}  # with its choices
                shown_part = "week" if part == "week" else "exams"
                added = values["subjects"][0] if part == "add" and values["subjects"] else None
                return settings_part(
                    request,
                    subscription,
                    shown_part,
                    400,
                    values={**stored, **typed},
                    error=str(error),
                    added=added,
                )
            # The offered exam rows came back as typed rows: not offered twice. Each
            # keeps what its exam practice is when not chosen (D46).
            stored = service.setup_view(subscription)
            defaults = {s["name"]: s["practice_default"] for s in stored["subjects"]}
            shown = {
                **stored,
                **values,
                "subjects": [
                    {**s, "practice_default": defaults.get(s["name"], service.PRACTICE_UNSIZED_HOURS)}
                    for s in values["subjects"]
                ],
                # The rows offered are among the subjects typed now (D32, D185).
                "suggested": [],
                "no_exam": [],
            }
            if not new:  # the whole form, from a page made before Settings had pages
                owner = owner_here(request, token)
                return page(
                    request,
                    "settings.html",
                    400,
                    token=token,
                    new=False,
                    rows=settings_rows(bool(owner and not owner.guest)),
                    overview=service.settings_overview(
                        store,
                        subscription,
                        login=service.email_account_view(store, owner) if owner and not owner.guest else None,
                        now=config.clock(),
                    ),
                    error=str(error),
                )
            if from_plan:
                return first_run_page(request, subscription, "plan", 400, error=str(error), values=shown)
            return page(
                request,
                "settings.html",
                400,
                token=token,
                values=shown,
                sentence=service.setup_sentence({**stored, **shown}),
                new=True,
                empty_rows=forms.EMPTY_ROWS,
                typed_rows=forms.TYPED_EXAMS,
                error=str(error),
                tab="settings",
            )
        service.log_event(store, token, "settings")
        if part in ("week", "deadlines", "add"):
            where = "week" if part == "week" else "exams"
            anchor = "#deadlines" if part == "deadlines" else ""
            return RedirectResponse(f"/p/{token}/settings/{where}?saved=1{anchor}", 303)
        # Setting up goes on to the week with its plan (D98): the questions about the
        # week come later, one a day on Today. A first run goes on to the plan itself (D309).
        if running:
            if raw.get("skip") == "1":
                service.log_event(store, token, "first run", "exams, skipped")
            return RedirectResponse(run_on(token, "exams"), 303)
        return RedirectResponse(f"/p/{token}/week?new=1" if new else f"/p/{token}?saved=1", 303)

    # -- the first run (D107) ----------------------------------------------------

    FIRST_RUN_PAGES = ("plan", "moodle", "class", "pledge", "remind", "you", "sharing")

    def run_on(token: str, step: str) -> str:
        """The first run moved past `step` (D309): the address of what comes next."""
        now = config.clock()

        def onward(current: service.Subscription) -> service.Subscription:
            return service.first_run_at(current, service.first_run_next(current, step, now))

        moved = service.update_subscription(store, token, onward)
        after = ((service.first_run(moved) if moved else None) or {}).get("step", "today")
        if after == "class" and service.bring_class(store, token):  # D322: it comes with its link
            service.log_event(store, token, "topics", "class")
        return f"/p/{token}" if after == "today" else f"/p/{token}/start/{after}"

    def first_run_page(
        request: Request, subscription: service.Subscription, step: str, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        """One step of a new student's first run: the plan with its pace, Moodle, the class, the
        pledge; and, after the first session, reminders and the questions about the people."""
        token = subscription.token
        state = service.first_run(subscription) or {}
        # D419: in the first run's own order, or one of the questions Community opens with.
        context: dict[str, Any] = {"token": token, "step": step, "in_order": setting_up(subscription)}
        if step == "you":
            current = service.profile_of(store, token)
            code = service.class_code(state.get("class"))
            shown = service.class_page_view(store, code) if code and current is None else None
            offered = {"university": shown["university"], "programme": shown["programme"]} if shown else {}
            context.update(profile=current, years=service.YEAR_WORDS)
            context["values"] = extra.pop("values", None) or current or offered
        elif step == "plan":
            # D309: the plan before their eyes, its pace, and the week it was made from.
            values = extra.pop("values", None) or service.setup_view(subscription)
            context.update(
                view=service.first_plan_view(subscription, config.clock()),
                values=values,
                sentence=service.setup_sentence(values),
            )
        elif step == "moodle":
            # D216: the key's form as Connections and the guide have it, its address first.
            context.update(
                moodle_key=service.moodle_key_view(subscription),
                course_count=len(service.topic_courses(subscription)),
                moodle_demo=config.moodle_demo,  # the demo's made-up Moodle and its key, to try it
                found=service.classes_found(store, subscription),  # D392: a class that spares it
            )
        elif step == "class":
            context["view"] = service.first_run_class_view(store, subscription)
        elif step == "pledge":
            context["pledge"] = service.pledge_view(subscription, config.clock())  # D227
        elif step == "sharing":
            context.update(
                chosen=service.share_default(subscription),
                profile=service.profile_of(store, token),
                studying_now=service.studying_now_on(store, token),
            )
        else:
            context["view"] = service.first_run_remind_view(store, subscription, config.clock())
        # One way forward, as setting up has (`new`: no tabs, no "+", no Spark, D98).
        return page(
            request,
            "first_run.html",
            status,
            tab="today" if step == "remind" else "settings",
            new=True,
            **context,
            **extra,
        )

    def sign_and_start(token: str, start: str) -> Response | service.ServiceError:
        """D227: the pledge signed; "Start now" opens Focus on the plan's next course for a
        short session, the other choices go to Today, where the plan already has that moment."""
        now = config.clock()
        try:
            signed = service.update_subscription(
                store, token, lambda current: service.sign_pledge(current, start, now)
            )
        except service.ServiceError as error:
            return error
        if signed is None:
            return RedirectResponse(f"/p/{token}", 303)
        if start == "now":
            view = service.pledge_view(signed, now) or {"starts": [{"course": ""}]}
            course = view["starts"][0]["course"]
            # Without a course to start on, the focus page asks for one.
            with contextlib.suppress(service.ServiceError):
                service.update_subscription(
                    store,
                    token,
                    lambda current: service.start_focus(
                        current, course, goal=service.PLEDGE_START_MINUTES, now=now
                    ),
                )
            return RedirectResponse(f"/p/{token}/focus", 303)
        return RedirectResponse(f"/p/{token}", 303)

    @app.get("/p/{token}/pledge", response_class=HTMLResponse)
    def pledge(request: Request, token: str) -> HTMLResponse:
        """D227: this week's pledge, signed again each week from Today's card."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.pledge_view(subscription, config.clock())
        return page(request, "pledge.html", token=token, pledge=view, tab="today")

    @app.post("/p/{token}/promise/later")
    def promise_later(token: str, request: Request) -> Response:
        """D419: "Not now" to the first promise."""
        now = config.clock()
        if service.update_subscription(store, token, lambda s: service.promise_put_off(s, now)) is None:
            return missing(request)
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/pledge")
    async def pledge_sign(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        done = sign_and_start(token, str(form.get("start") or ""))
        if isinstance(done, service.ServiceError):
            view = service.pledge_view(subscription, config.clock())
            return page(request, "pledge.html", 400, token=token, pledge=view, error=str(done), tab="today")
        return done

    def in_first_run(subscription: service.Subscription, step: str) -> bool:
        """Whether a step's page is open: the run's while it lasts; the people's (D309) once it is
        over, until they are answered or passed."""
        if service.first_run(subscription) is not None:
            return True
        return step in service.FIRST_RUN_PEOPLE and service.first_run_people(subscription)

    def setting_up(subscription: service.Subscription) -> bool:
        """Whether the first run is still before Today: the class is then a step of it, and otherwise one
        of Community's questions about the people (D419). Who came by a study room's link is in the app
        already, their exams not asked yet (D418)."""
        step = (service.first_run(subscription) or {}).get("step", "today")
        return step != "today" and not service.came_by_room(subscription)

    @app.get("/p/{token}/start/{step}", response_class=HTMLResponse)
    def first_run_step(
        request: Request, token: str, step: str, moodle: int = -1, saved: str = ""
    ) -> Response:
        subscription = load(token)
        if subscription is None or step not in FIRST_RUN_PAGES:
            return missing(request)
        if not in_first_run(subscription, step):
            return RedirectResponse(f"/p/{token}", 303)  # over, or a plan made before it
        if step == "plan" and service.first_plan_view(subscription, config.clock()) is None:
            return RedirectResponse(run_on(token, "plan"), 303)  # nothing planned to show yet
        return first_run_page(request, subscription, step, moodle=moodle, saved=_notice(saved))

    @app.post("/p/{token}/start/{step}", response_class=HTMLResponse)
    async def first_run_answer(request: Request, token: str, step: str) -> Response:
        subscription = load(token)
        if subscription is None or step not in FIRST_RUN_PAGES:
            return missing(request)
        if not in_first_run(subscription, step):
            return RedirectResponse(f"/p/{token}", 303)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=12)
        fields = {k: str(v) for k, v in form.items()}
        skipped = fields.get("skip") == "1"
        running = setting_up(subscription)
        if step == "plan":  # D309: the pace, saved as the student goes on
            pace = fields.get("pace", "")
            if pace:
                try:
                    service.update_subscription(
                        store, token, lambda current: service.set_pace(current, pace, config.clock())
                    )
                except service.ServiceError as error:
                    return first_run_page(request, subscription, "plan", 400, error=str(error))
            service.log_event(store, token, "first run", f"plan, {pace}")
            on = run_on(token, "plan")
            # D357: seen, it is worth an account; saving it goes on from here.
            return RedirectResponse(f"/p/{token}/save" if unsaved_here(request, token) else on, 303)
        if step == "you":
            if not skipped:
                before = service.profile_of(store, token)
                try:
                    service.save_profile(store, token, fields, tz=subscription.options["tz"])
                except service.ServiceError as error:
                    return first_run_page(request, subscription, "you", 400, values=fields, error=str(error))
                service.log_event(store, token, "profile", "new" if before is None else "changed")
            service.log_event(store, token, "first run", "you, skipped" if skipped else "you")
            if skipped and not running:  # D309: passed once, the people's questions do not come again
                service.update_subscription(store, token, service.close_first_run_people)
                return RedirectResponse(f"/p/{token}/community", 303)
            return RedirectResponse(f"/p/{token}/start/class", 303)
        if step == "moodle":  # D216: skipped; given, the key's own form goes on
            service.log_event(store, token, "first run", "moodle, skipped")
            return RedirectResponse(run_on(token, "moodle"), 303)
        if step == "class":
            service.log_event(store, token, "first run", "class")
            return RedirectResponse(run_on(token, "class") if running else f"/p/{token}/start/sharing", 303)
        if step == "sharing":
            chosen = fields.get("visibility", "")
            try:
                service.update_subscription(
                    store,
                    token,
                    lambda current: service.close_first_run_people(
                        service.set_share_default(current, chosen)
                    ),
                )
            except service.ServiceError as error:
                return first_run_page(request, subscription, "sharing", 400, error=str(error))
            if service.profile_of(store, token) is not None:
                service.set_studying_now(store, token, fields.get("studying_now") == "1")
            service.log_event(store, token, "first run", f"sharing {chosen}")
            return RedirectResponse(f"/p/{token}/community", 303)
        if step == "pledge":
            answer: Response = RedirectResponse(f"/p/{token}", 303)
            if not skipped:
                done = sign_and_start(token, fields.get("start", ""))
                if isinstance(done, service.ServiceError):
                    return first_run_page(request, subscription, "pledge", 400, error=str(done))
                answer = done
            service.update_subscription(store, token, lambda current: service.first_run_at(current, "today"))
            said = "skipped" if skipped else fields.get("start", "")
            service.log_event(store, token, "first run", f"pledge, {said}")
            return answer
        # Reminders: on (the page's script asked the browser), or not now. Either way the first run
        # is over; the questions about the people are Community's (D419).
        service.update_subscription(store, token, service.finish_first_run)
        service.log_event(store, token, "first run", "reminders" if fields.get("answer") == "on" else "later")
        return RedirectResponse(f"/p/{token}", 303)

    # -- the questions about the week (D42) --------------------------------------

    @app.get("/p/{token}/routine", response_class=HTMLResponse)
    def routine(request: Request, token: str, new: int = 0) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(
            request,
            "routine.html",
            token=token,
            view=service.routine_view(subscription),
            day=service.day_view(subscription),
            new=bool(new),
            typed=[],
            tab="settings",
        )

    @app.post("/p/{token}/routine", response_class=HTMLResponse)
    async def save_routine(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=200)
        new = form.get("new") == "1"
        answers: list[dict] = []
        day = (
            {k: str(form.get(k) or "") for k in ("wake", "bed", "lunch", "lunch_start", "lunch_end")}
            if form.get("wake") is not None
            else None
        )
        try:
            commute, answers = forms.routine_answers(form)
            service.update_subscription(
                store,
                token,
                lambda current: service.answer_routine(
                    current,
                    commute_minutes=commute,
                    answers=answers,
                    now=config.clock(),
                    study_time=str(form.get("study_time") or "") or None,
                    study_on_the_way=bool(form.get("study_on_the_way")) if form.get("way_shown") else None,
                    day=day,
                ),
            )
        except service.ServiceError as error:
            view = service.routine_view(subscription)
            if str(form.get("commute") or "").isdigit():
                view["commute"] = int(str(form.get("commute")))
            if form.get("study_time"):
                view["study_time"] = str(form.get("study_time"))
            if form.get("way_shown"):
                view["study_on_the_way"] = bool(form.get("study_on_the_way"))
            return page(
                request,
                "routine.html",
                400,
                token=token,
                view=view,
                day={**service.day_view(subscription), **(day or {})},
                new=new,
                typed=answers,
                error=str(error),
                tab="settings",
            )
        service.log_event(store, token, "routine", str(sum(1 for a in answers if a["days"])))
        return RedirectResponse(f"/p/{token}/week?new=1" if new else f"/p/{token}/week?saved=1", 303)

    # -- before friends try it (D43): feedback, a copy of one's data, terms, errors --

    @app.get("/p/{token}/feedback", response_class=HTMLResponse)
    def feedback_form(request: Request, token: str, page_from: str = Query("", alias="from")) -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        return page(
            request,
            "feedback.html",
            token=token,
            kinds=service.FEEDBACK_KINDS,
            values={"from": page_from[:200]},
            tab="settings",
        )

    @app.post("/p/{token}/feedback", response_class=HTMLResponse)
    async def feedback_send(request: Request, token: str) -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=10)
        values = {k: str(form.get(k) or "") for k in ("kind", "body", "from")}
        # D244: what the message points at; D268: only from the owner's marked devices.
        pointed = str(form.get("target") or "")[:2000] if can_point(request) else ""
        try:
            service.send_feedback(
                store,
                token,
                kind=values["kind"],
                body=values["body"],
                page=values["from"],
                now=config.clock(),
                target=pointed,
            )
        except service.ServiceError as error:
            return page(
                request,
                "feedback.html",
                400,
                token=token,
                kinds=service.FEEDBACK_KINDS,
                values=values,
                error=str(error),
                tab="settings",
            )
        return page(
            request,
            "message.html",
            token=token,
            title=service.translate("Thank you"),
            message=service.translate(
                "Your message is on its way to the person who makes this app, who reads every one."
            ),
            # D244: what the page it was sent from says, the message sent from its sheet.
            saved=service.translate("Sent: thank you.") if pointed else None,
        )

    @app.get("/p/{token}/export")
    def export(request: Request, token: str) -> Response:
        """A copy of everything kept under the plan's address, as a file (D43)."""
        if load(token) is None:
            return missing(request)
        now = config.clock()
        data = service.export_data(store, token, now)
        return Response(
            json.dumps(data, ensure_ascii=False, indent=1),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="study-plan-{now:%Y-%m-%d}.json"'},
        )

    @app.get("/terms", response_class=HTMLResponse)
    def terms(request: Request) -> HTMLResponse:
        return page(request, "terms.html", contact=config.contact)

    @app.post("/errors")
    async def browser_error(request: Request) -> Response:
        """An error a page's script met in the browser (`ui.js`), for the owner's log
        (D43): where, what, and the line; at most a few per address and minute."""
        if not errors_in.allow(client(request)):
            return Response(status_code=429)
        if int(request.headers.get("content-length") or 0) > 4096:
            return Response(status_code=413)
        try:
            body = json.loads(await request.body())
        except ValueError:
            return Response(status_code=400)
        if not isinstance(body, dict):
            return Response(status_code=400)
        where = f"{body.get('file') or ''}:{body.get('line') or ''}:{body.get('column') or ''}"
        service.record_error(
            store,
            source="browser",
            route=service.page_of(str(body.get("page") or "")),
            kind=str(body.get("kind") or "Error")[:80],
            message=str(body.get("message") or ""),
            detail=f"{where}\n{body.get('stack') or ''}\n{request.headers.get('user-agent', '')[:160]}",
            now=config.clock(),
        )
        return Response(status_code=204)

    @app.get("/admin/{key}/inbox", response_class=HTMLResponse)
    def admin_inbox(request: Request, key: str) -> HTMLResponse:
        if not admin_key(key):
            return missing(request)
        return page(request, "admin_inbox.html", key=key, view=service.inbox_view(store))

    @app.post("/admin/{key}/reset", response_class=HTMLResponse)
    async def admin_reset_link(request: Request, key: str) -> HTMLResponse:
        """A link to choose a new password, for the owner to send a student by hand
        while the server sends no e-mail (D94). Nobody else can ask for one."""
        if not admin_key(key):
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        email = str(form.get("email") or "")
        message = service.reset_mail(store, email, base(request), config.clock())
        return page(
            request,
            "admin_inbox.html",
            key=key,
            view=service.inbox_view(store),
            reset_for=email,
            reset_link=next(iter(re.findall(r"https?://\S+", message.body)), "") if message else "",
        )

    @app.post("/admin/{key}/feedback/seen")
    def admin_feedback_all_seen(request: Request, key: str) -> Response:
        """D244: every message read, once copied for Claude."""
        if not admin_key(key):
            return missing(request)
        service.mark_all_feedback_seen(store)
        return RedirectResponse(f"/admin/{key}/inbox", 303)

    @app.post("/admin/{key}/feedback/{ident}/seen")
    def admin_feedback_seen(request: Request, key: str, ident: int) -> Response:
        if not admin_key(key):
            return missing(request)
        service.mark_feedback_seen(store, ident)
        return RedirectResponse(f"/admin/{key}/inbox", 303)

    # -- accounts that last (D35, D36) -------------------------------------------

    def relying_party(request: Request) -> tuple[str, str]:
        """The origin passkeys are made on, and the relying party's id (its host
        name): the public address when the deployment gives one, else the request's."""
        origin = base(request)
        return origin, urlsplit(origin).hostname or ""

    async def json_body(request: Request, limit: int = 16 * 1024) -> dict:
        if int(request.headers.get("content-length") or 0) > limit:
            raise service.InvalidInput("too long")
        try:
            body = await request.json()
        except ValueError as error:
            raise service.InvalidInput("not JSON") from error
        if not isinstance(body, dict):
            raise service.InvalidInput("not an object")
        return body

    @app.post("/p/{token}/passkeys/options")
    def passkey_options(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not works.allow(token):
            return JSONResponse({"message": service.translate("Too many requests; try later.")}, 429)
        _origin, rp_id = relying_party(request)
        return JSONResponse(service.passkey_options(store, subscription, rp_id=rp_id, now=config.clock()))

    @app.post("/p/{token}/passkeys")
    async def passkey_add(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not works.allow(token):
            return JSONResponse({"message": service.translate("Too many requests; try later.")}, 429)
        origin, rp_id = relying_party(request)
        try:
            service.add_passkey(
                store,
                token,
                await json_body(request),
                origin=origin,
                rp_id=rp_id,
                user_agent=request.headers.get("user-agent", ""),
                now=config.clock(),
            )
        except service.SignInFailed as error:
            LOG.info("passkey refused: %s", error.__cause__)
            return JSONResponse(error.to_dict(), 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if request.query_params.get("then") == "save":  # D419: from the page that saves a new plan
            brought("account")
            return JSONResponse({"go": f"{goes_on(subscription)}?saved=face"})
        return JSONResponse({"go": f"/p/{token}/settings/account?saved=passkey#account"})

    @app.post("/p/{token}/passkeys/{passkey}/remove")
    def passkey_remove(request: Request, token: str, passkey: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.remove_passkey(store, token, passkey)
        return RedirectResponse(f"/p/{token}/settings/account?saved=passkey_removed#account", 303)

    @app.post("/p/{token}/recovery", response_class=HTMLResponse)
    def recovery_code(request: Request, token: str) -> HTMLResponse:
        """A new recovery code, shown once, in the answer to a form: never on a page
        a browser or the service worker would keep."""
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        code = service.make_recovery_code(store, token, config.clock())
        return page(request, "recovery.html", token=token, code=code, recovered=False, tab="settings")

    # -- a weekly budget from what is kept (D47) ---------------------------------

    @app.post("/p/{token}/budget")
    async def take_budget(request: Request, token: str) -> Response:
        """The budget Today offered, taken with one tap: the plan is made again."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        try:
            hours = float(str(form.get("hours") or "").replace(",", "."))
            if not 0 < hours <= 80:
                raise ValueError(hours)
        except ValueError:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=service.translate("the weekly hours must be positive, or left out for no limit"),
            )
        service.update_subscription(
            store,
            token,
            lambda current: service.revise_subscription(
                current, preferences={"weekly_hours": hours}, now=config.clock(), fetch=config.fetch
            ),
        )
        # The same budget route takes the hours offered for the exams (D147).
        service.log_event(store, token, "hours" if form.get("from") == "hours" else "budget")
        return RedirectResponse(f"/p/{token}?saved=1", 303)

    @app.post("/p/{token}/budget/later")
    def budget_later(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.update_subscription(
            store, token, lambda current: service.budget_later(current, config.clock())
        )
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/hours/later")
    def hours_later(request: Request, token: str) -> Response:
        """ "Not now" to the hours offered for the exams (D147)."""
        if load(token) is None:
            return missing(request)
        service.update_subscription(
            store, token, lambda current: service.hours_later(current, config.clock())
        )
        return RedirectResponse(f"/p/{token}", 303)

    # -- how an exam went (D56) ---------------------------------------------------

    @app.post("/p/{token}/exam")
    async def exam_answer(request: Request, token: str) -> Response:
        """How an exam went, asked on Today for three weeks after it; or "Rather
        not say"."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        fields = {k: str(v) for k, v in form.items()}
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.answer_exam(
                    current, fields.get("course", ""), fields, config.clock()
                ),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "exam", "skipped" if fields.get("skip") else "answered")
        return RedirectResponse(f"/p/{token}?saved=exam", 303)

    @app.post("/p/{token}/first-day/later")
    def first_day_later(request: Request, token: str) -> Response:
        """ "Not now" to the first day's short session (D106)."""
        if load(token) is None:
            return missing(request)
        service.update_subscription(
            store, token, lambda current: service.first_day_later(current, config.clock())
        )
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/repair/later")
    def repair_later(request: Request, token: str) -> Response:
        """ "Not now" to repairing a missed day (D126): not again today."""
        if load(token) is None:
            return missing(request)
        service.update_subscription(
            store, token, lambda current: service.repair_later(current, now=config.clock())
        )
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/p/{token}/pause")
    async def pause(request: Request, token: str) -> Response:
        """Pause the streak until a day (D126), or resume (`end`)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        until = " ".join(str(v) for v in form.getlist("until") if str(v).strip()).strip()
        try:
            if form.get("end"):
                service.update_subscription(
                    store, token, lambda current: service.end_pause(current, now=config.clock())
                )
            else:
                service.update_subscription(
                    store, token, lambda current: service.set_pause(current, until, now=config.clock())
                )
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        service.log_event(store, token, "pause", "end" if form.get("end") else until)
        return RedirectResponse(f"/p/{token}/you?saved=pause", 303)

    @app.post("/p/{token}/holiday")
    async def holiday(request: Request, token: str) -> Response:
        """Rest during a week without classes, or keep studying (D184), from Today's
        question or from the pause's row on Progress (`back`)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        first, answer = str(form.get("from", "")), str(form.get("answer", ""))
        try:
            service.update_subscription(
                store,
                token,
                lambda current: service.answer_holiday(current, first, answer, now=config.clock()),
            )
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        service.log_event(store, token, "holiday", answer)
        if form.get("back") == "progress":
            return RedirectResponse(f"/p/{token}/you?saved=pause", 303)
        return RedirectResponse(f"/p/{token}?saved=holiday-{answer}", 303)

    @app.post("/p/{token}/account/later")
    def account_later(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        service.update_subscription(
            store, token, lambda current: service.account_later(current, config.clock())
        )
        return RedirectResponse(f"/p/{token}", 303)

    @app.post("/signin/options")
    def signin_options(request: Request) -> Response:
        if not signins.allow(client(request)):
            return JSONResponse({"message": service.translate("Too many requests; try later.")}, 429)
        _origin, rp_id = relying_party(request)
        return JSONResponse(service.signin_options(store, rp_id=rp_id, now=config.clock()))

    @app.post("/signin")
    async def signin(request: Request) -> Response:
        if not signins.allow(client(request)):
            return JSONResponse({"message": service.translate("Too many requests; try later.")}, 429)
        origin, rp_id = relying_party(request)
        try:
            token = service.sign_in_with_passkey(
                store, await json_body(request), origin=origin, rp_id=rp_id, now=config.clock()
            )
        except service.SignInFailed as error:
            LOG.info("sign-in refused: %s", error.__cause__)
            return JSONResponse(error.to_dict(), 400)
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        answer = JSONResponse({"go": f"/p/{token}/open"})
        owner = service.plan_owner(store, token)
        if owner is not None:  # a plan of an account (D94): this device is signed in to it
            plan_signed_in(answer, request, token, owner)
        return answer

    @app.post("/recover", response_class=HTMLResponse)
    async def recover(request: Request) -> HTMLResponse:
        if not signins.allow(client(request)):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=3)
        try:
            token, code = service.recover(store, str(form.get("code") or ""), config.clock())
        except service.SignInFailed as error:
            return home_with(request, 400, signin_error=str(error))
        answer = page(request, "recovery.html", token=token, code=code, recovered=True)
        owner = service.plan_owner(store, token)
        if owner is not None:  # a plan of an account (D94): this device is signed in to it
            plan_signed_in(answer, request, token, owner)
        return answer

    @app.get("/p/{token}/recap", response_class=HTMLResponse)
    def recap(request: Request, token: str) -> HTMLResponse:
        """The semester in numbers (D131): the one just ended, else the last kept."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        current = service.recap_view(store, subscription, config.clock())
        kept = service.recaps_of(subscription)
        shown = current or (kept[0] if kept else None)
        return page(
            request,
            "recap.html",
            token=token,
            recap=shown,
            share=service.recap_share_text(shown) if shown else "",
            ended=current is not None,
            earlier=kept[1:] if current is None else kept,
            tab="progress",
        )

    # -- what a semester leaves (D395) -------------------------------------------

    def _placed(card: dict) -> dict:
        """A card with a sky on it (D397), with where its stars stand: where they are on the map."""
        if "sky" not in card:
            return card
        sky = starchart.layout(tuple((c["name"], tuple(t["week"] for t in c["topics"])) for c in card["sky"]))
        return {**card, "chart": sky}

    @app.get("/p/{token}/story", response_class=HTMLResponse)
    def story(request: Request, token: str) -> HTMLResponse:
        """Your story (D395): the moments with their dates, each with the card it left."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        shown = service.story_view(store, subscription, config.clock())
        shown["cards"] = [_placed(card) for card in shown["cards"]]
        return page(request, "story.html", token=token, story=shown, tab="progress")

    @app.get("/p/{token}/story/done/{where}", response_class=HTMLResponse)
    def story_done(request: Request, token: str, where: str) -> Response:
        """The moment a course ends (D395): its last star to light, then its card."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        done = service.finished_view(store, subscription, where, config.clock())
        if done is None:
            return RedirectResponse(f"/p/{token}/story", 303)
        named = service.story_name(store, token)
        return page(request, "finished.html", token=token, done=done, whose=named, tab="progress")

    @app.post("/p/{token}/story/done/{where}")
    def story_seen(request: Request, token: str, where: str) -> Response:
        """The star was lit: Today no longer offers it. Without the script, on to the course's card."""
        if load(token) is None:
            return missing(request)
        service.update_subscription(store, token, lambda current: service.see_finished(current, where))
        service.log_event(store, token, "course finished")
        if request.headers.get("x-requested-with") == "fetch":
            return Response(status_code=204)
        return RedirectResponse(f"/p/{token}/story/theorem-{quote(where, safe='')}", 303)

    @app.post("/p/{token}/story/kept")
    async def story_kept(request: Request, token: str) -> Response:
        """A card was shared or saved on the device: its kind is counted, and nothing else is known of it."""
        kind = str((await request.form(max_files=0, max_fields=2)).get("kind") or "")
        if load(token) is None or kind not in service.STORY_KINDS:
            return Response(status_code=404)
        service.log_event(store, token, "story card", kind)
        return Response(status_code=204)

    @app.get("/p/{token}/story/{which}", response_class=HTMLResponse)
    def story_card(request: Request, token: str, which: str) -> Response:
        """One card, large, with the others of the same course and the longest session's beside it. `sky` is
        this semester's (D397), as the map shares it."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        cards = service.story_cards(store, subscription, config.clock())
        card = next((c for c in cards if which in (c["id"], c["kind"] if c["kind"] == "sky" else None)), None)
        if card is None:
            return RedirectResponse(f"/p/{token}/story", 303)
        beside = [_placed(c) for c in cards if c is card or c["tab"] == card["tab"] or c["kind"] == "plate"]
        named = service.story_name(store, token)
        return page(
            request,
            "story_card.html",
            token=token,
            card=card,
            cards=beside,
            figures=service.story_figures(),
            whose=named,
            tab="progress",
        )

    @app.get("/p/{token}/semester", response_class=HTMLResponse)
    def semester(request: Request, token: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(request, "semester.html", token=token, tab="settings", link="")

    async def timetable_given(form: Any) -> tuple[bytes, str | None]:
        """The timetable of a form that asks for it (_bring.html), read: its calendar, and the address
        it is read again from, None for a file. Read here, before the plan is changed, which may be
        tried more than once (`Store.update`). A file goes before a link (AUDIT 292): it is chosen beside
        the field that still has the address its site refused."""
        link, upload = str(form.get("link") or "").strip(), form.get("file")
        if not (isinstance(upload, UploadFile) and upload.filename):
            if link:
                return await run_in_threadpool(service.read_timetable, link, config.fetch)
            raise service.InvalidInput(service.translate("paste your timetable's link, or choose its file"))
        ics = await upload.read(MAX_UPLOAD + 1)
        if len(ics) > MAX_UPLOAD:
            raise TimetableTooLarge(service.translate("That file is too large for a timetable."))
        return ics, None

    def bring_page(
        request: Request, subscription: service.Subscription, status: int = 200, **extra: Any
    ) -> HTMLResponse:
        return page(
            request,
            "bring.html",
            status,
            token=subscription.token,
            tab="settings",
            drawn=subscription.ics_text is None and subscription.source_url is None,
            running=service.first_run(subscription) is not None,
            found=service.timetable_found(subscription, config.clock()),
            **extra,
        )

    @app.get("/p/{token}/bring", response_class=HTMLResponse)
    def bring(request: Request, token: str) -> HTMLResponse:
        """D333: the timetable brought, or changed, once the plan is there: the same question as a new
        student's, whose half-days (or whose first timetable) it takes the place of."""
        subscription = load(token)
        return missing(request) if subscription is None else bring_page(request, subscription)

    @app.post("/p/{token}/bring", response_class=HTMLResponse)
    async def bring_given(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if int(request.headers.get("content-length") or 0) > MAX_UPLOAD + 64 * 1024:
            big = service.translate("That file is too large for a timetable.")
            return bring_page(request, subscription, 413, error=big)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=6)
        try:
            ics, link = await timetable_given(form)
            kept = await run_in_threadpool(
                service.update_subscription,
                store,
                token,
                lambda current: service.bring_timetable(
                    current, ics=ics, source_url=link, now=config.clock()
                ),
            )
        except service.ServiceError as error:
            given = str(form.get("link") or "").strip()
            way = service.timetable_way_shown(given, form.get("way"))
            brought("timetable", way, service.brought_why(error))
            said = {"error": str(error), "link": given, "way": way, "shut": service.site_shut(error)}
            return bring_page(request, subscription, refusal(error), **said)
        if kept is None:
            return missing(request)
        service.log_event(store, token, "timetable", "link" if link else "file")
        by = service.timetable_way_shown(link, form.get("way"))
        brought("timetable", by, service.brought_state(kept, config.clock()))
        running = service.first_run(kept) is not None
        return RedirectResponse(
            f"/p/{token}/settings{'?new=1' if running else '/exams?saved=timetable'}", 303
        )

    @app.post("/p/{token}/semester", response_class=HTMLResponse)
    async def semester_start(request: Request, token: str) -> Response:
        """The next semester (D36): the same address, a new timetable."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if int(request.headers.get("content-length") or 0) > MAX_UPLOAD + 64 * 1024:
            return page(
                request,
                "semester.html",
                413,
                token=token,
                tab="settings",
                error=service.translate("That file is too large for a timetable."),
            )
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=1, max_fields=6)
        draw = form.get("draw") == "1"
        try:
            ics, link = (None, None) if draw else await timetable_given(form)
            fresh = await run_in_threadpool(
                service.update_subscription,
                store,
                token,
                lambda current: service.start_next_semester(
                    current,
                    source_url=link,
                    ics=ics,
                    draw=draw,
                    now=config.clock(),
                    fetch=config.fetch,
                    # The semester just ended, kept to be seen again (D131).
                    recap=service.recap_view(store, current, config.clock()),
                    volume=service.semester_volume(store, current, config.clock()),  # D395
                ),
            )
        except service.ServiceError as error:
            link = str(form.get("link") or "").strip()
            way = "" if draw else service.timetable_way_shown(link, form.get("way"))
            return page(
                request,
                "semester.html",
                400,
                token=token,
                tab="settings",
                error=str(error),
                link=link,
                way=way,
                shut=service.site_shut(error),
            )
        if fresh is None:
            return missing(request)
        drawn = link is None and ics is None
        service.log_event(store, token, "semester", "link" if link else "draw" if drawn else "file")
        if drawn:
            return RedirectResponse(f"/p/{token}/timetable", 303)
        return RedirectResponse(f"/p/{token}/settings?new=1", 303)

    # -- reminders (D38) ---------------------------------------------------------

    @app.post("/p/{token}/push")
    async def push_on(request: Request, token: str) -> Response:
        """A device's push subscription, as the browser gave it (push.js)."""
        if load(token) is None:
            return JSONResponse({"message": "no such plan"}, 404)
        if not changes.allow(token):
            return JSONResponse({"message": service.translate("Too many requests; try later.")}, 429)
        try:
            service.add_push_device(
                store,
                token,
                await json_body(request, 8 * 1024),
                user_agent=request.headers.get("user-agent", ""),
                now=config.clock(),
            )
        except service.ServiceError as error:
            return JSONResponse(error.to_dict(), 400)
        if request.query_params.get("then") == "first-run":
            # Turned on from the question after the first session (D107): that ends it.
            service.update_subscription(store, token, service.finish_first_run)
            service.log_event(store, token, "first run", "reminders")
            return JSONResponse({"go": f"/p/{token}?saved=reminders"})
        return JSONResponse({"go": f"/p/{token}/settings/phone?saved=reminders"})

    @app.post("/p/{token}/push/remove")
    async def push_off(request: Request, token: str) -> Response:
        """A device turned off: from the list (a form, by its id) or from the device
        itself (push.js, by its address)."""
        if load(token) is None:
            return missing(request)
        if request.headers.get("content-type", "").startswith("application/json"):
            try:
                body = await json_body(request, 8 * 1024)
            except service.ServiceError as error:
                return JSONResponse(error.to_dict(), 400)
            service.remove_push_device(store, token, str(body.get("endpoint") or ""))
            return JSONResponse({"go": f"/p/{token}/settings/phone?saved=reminders_off"})
        form = await request.form(max_files=0, max_fields=2)
        service.remove_push_device(store, token, str(form.get("device") or ""))
        return RedirectResponse(f"/p/{token}/settings/phone?saved=reminders_off", 303)

    @app.post("/p/{token}/reminders")
    async def reminders_lead(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        try:
            minutes = int(str(form.get("lead") or "0"))
            service.update_subscription(
                store, token, lambda current: service.set_reminder_lead(current, minutes)
            )
        except (ValueError, service.ServiceError):
            return RedirectResponse(f"/p/{token}/settings/phone", 303)
        service.log_event(store, token, "reminders", f"lead {minutes}")
        return RedirectResponse(f"/p/{token}/settings/phone?saved=1", 303)

    # -- what's new (D286) -------------------------------------------------------

    def drawn(story: dict) -> dict:
        """What the season's story is drawn with (D400): its semester's sky, and the year in stars."""
        return {
            "geo": starchart.chart(story["sky"]),
            "digits": yearsky.of(story["year"]) if story["year"] else None,
        }

    @app.get("/p/{token}/news", response_class=HTMLResponse)
    def news(request: Request, token: str) -> HTMLResponse:
        """Every change worth telling, newest first; opening it tells them all."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        now = config.clock()
        entries = service.news_view(subscription, now)  # marked new before they are told
        told = any(e["new"] for e in entries)
        if told:
            noted(subscription, lambda current: service.mark_news_seen(current, now))
            service.log_event(store, token, "news", "opened")
        story = service.news_story(token, now)
        share = service.translate(
            "What's new in {app}, the app I plan my exams with: {link}",
            app=service.APP_NAME,
            link=f"{base(request)}/{story['year'] or 'new'}?lang={service.current_language()}",
        )
        answer = page(
            request,
            "news.html",
            token=token,
            entries=entries,
            news_push=service.news_push_on(subscription),
            tab="about",
            story=story,
            **drawn(story),
            share=share,
            whatsapp=f"https://wa.me/?text={quote(share, safe='')}",
        )
        answer.headers.update(SOUND_HEADERS)
        if told:
            answer.headers["X-Changed"] = "1"  # the phone's copy of Today still says it (AUDIT 343)
        return answer

    @app.get("/guide", response_class=HTMLResponse)
    def guide_for_anyone(request: Request) -> HTMLResponse:
        """D333: how to bring the timetable and Moodle, step by step, for whoever is sent the link:
        the first run's own steps, without its fields."""
        here = f"{base(request)}/guide?lang={service.current_language()}"
        share = service.translate(
            "How to bring your timetable and your Moodle into {app}, step by step: {link}",
            app=service.APP_NAME,
            link=here,
        )
        return page(
            request,
            "guide.html",
            url=here,
            picture=f"{base(request)}/static/news/{service.current_language()}/cover.jpg",
            words=service.moodle_key_words(),
            whatsapp=f"https://wa.me/?text={quote(share, safe='')}",
            **dressed(),
        )

    @app.get("/guide/{way}", response_class=HTMLResponse)
    def guide_of_one(request: Request, way: str) -> HTMLResponse:
        """D390: one system's timetable, from its link to a phone's calendar and to a plan: the page a
        student finds who looks for how to do it, not for the app."""
        if way not in service.GUIDED_WAYS:
            return missing(request)
        return page(
            request,
            "guide_way.html",
            way=way,
            ways_guided=service.GUIDED_WAYS,
            words=service.moodle_export_words(),
            url=f"{base(request)}/guide/{way}?lang={service.current_language()}",
            picture=f"{base(request)}/static/news/{service.current_language()}/cover.jpg",
            **dressed(),
        )

    @app.get("/new", response_class=HTMLResponse)
    @app.get(f"/{service.NEWS_YEAR}", response_class=HTMLResponse)
    def news_for_anyone(request: Request) -> HTMLResponse:
        """D311: what is new, to scroll, for someone without a plan: the link a student sends. D400: around
        New Year under the year's own address too, which a chat shows with its own picture; then the same."""
        here = base(request)
        came(request, "new")
        story = service.news_story(now=config.clock())
        account = signed(request) if config.accounts else None
        cover = "cover-gift" if story["gift"] else "cover-year" if story["year"] else "cover"  # D313, D400
        answer = page(
            request,
            "news_public.html",
            story=story,
            **drawn(story),
            # Who has the app already and comes from a chat's link goes to their plan ("/" opens it, D102).
            mine=bool(account and account.token and load(account.token)),
            url=f"{here}{request.url.path}?lang={service.current_language()}",
            picture=f"{here}/static/news/{service.current_language()}/{cover}.jpg",
            **dressed(),
        )
        answer.headers.update(SOUND_HEADERS)
        return answer

    @app.post("/p/{token}/news/seen")
    async def news_seen(request: Request, token: str) -> Response:
        """Today's message about what is new: "Got it", or its button, which leads to it."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        now = config.clock()
        service.update_subscription(store, token, lambda current: service.mark_news_seen(current, now))
        go = service.news_path(token, str(form.get("go") or "")) if form.get("go") else None
        service.log_event(store, token, "news", "go" if go else "seen")
        return RedirectResponse(go or f"/p/{token}", 303)

    @app.post("/p/{token}/news/push")
    async def news_push(request: Request, token: str) -> Response:
        """Whether a phone with reminders on is told when something is new."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=1)
        on = form.get("on") == "1"
        service.update_subscription(store, token, lambda current: service.set_news_push(current, on))
        service.log_event(store, token, "news", "push on" if on else "push off")
        return RedirectResponse(f"/p/{token}/settings/phone?saved=1#news", 303)

    @app.post("/p/{token}/icon-number")
    async def icon_number_switch(request: Request, token: str) -> Response:
        """D427: the number on the installed app's icon, shown or hidden, in one tap."""
        if load(token) is None:
            return missing(request)
        on = (await request.form(max_files=0, max_fields=1)).get("on") == "1"
        service.update_subscription(store, token, lambda current: service.set_icon_number(current, on))
        service.log_event(store, token, "reminders", f"number {'on' if on else 'off'}")
        return RedirectResponse(f"/p/{token}/settings/phone?saved=1#icon-number", 303)

    @app.post("/p/{token}/nudges")
    async def nudges_switch(request: Request, token: str) -> Response:
        """D295: one kind of Spark's notifications turned on or off, in one tap."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        kind = str(form.get("kind") or "")[:20]
        on = form.get("on") == "1"
        try:
            service.update_subscription(store, token, lambda current: service.set_nudge(current, kind, on))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "nudges", f"{kind} {'on' if on else 'off'}")
        return RedirectResponse(f"/p/{token}/settings/phone?saved=1#nudges", 303)

    @app.post("/p/{token}/sidebar")
    async def sidebar_switch(request: Request, token: str) -> Response:
        """D362: one row of the sidebar shown or left out, in one tap."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=2)
        key, on = str(form.get("row") or "")[:20], form.get("on") == "1"
        try:
            service.update_subscription(store, token, lambda current: service.set_side_you(current, key, on))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "sidebar", f"{key} {'on' if on else 'off'}")
        return RedirectResponse(f"/p/{token}/settings/look?saved=1#sidebar", 303)

    @app.post("/p/{token}/push/test")
    def push_test(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        reached = service.send_test_reminder(store, subscription, now=config.clock(), **push_options())
        return RedirectResponse(
            f"/p/{token}/settings/phone?saved={'test_sent' if reached else 'test_none'}", 303
        )

    def back_to(token: str, where: str, **query: Any) -> str:
        """Where a task form returns to: the page it was sent from, among the
        plan's own pages only (never an address taken from the form)."""
        path = {"tasks": f"/p/{token}/tasks", "calendar": f"/p/{token}/week"}.get(where, f"/p/{token}")
        extra = "&".join(f"{k}={v}" for k, v in query.items())
        return f"{path}?{extra}" if extra else path

    def tasks_page(
        request: Request, subscription: service.Subscription, status: int = 200, **context: Any
    ) -> HTMLResponse:
        return page(
            request,
            "tasks.html",
            status,
            token=subscription.token,
            view=service.tasks_view(subscription, config.clock()),
            why_tip=service.tip_here(subscription, "tasks", config.clock()),  # D135
            reminders_on=service.reminders_on(store, subscription.token),
            tab="tasks",
            **context,
        )

    @app.get("/p/{token}/tasks", response_class=HTMLResponse)
    def tasks(request: Request, token: str, saved: str | None = None) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return tasks_page(request, subscription, saved=_notice(saved or ""))

    @app.post("/p/{token}/tasks", response_class=HTMLResponse)
    async def add_task(request: Request, token: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=16)
        name = str(form.get("name") or "").strip()
        where = str(form.get("back") or "")
        steps = str(form.get("steps") or "")[:4000].splitlines()
        try:
            other = str(form.get("hours_other") or "").strip()
            hours = forms._number(other or str(form.get("hours") or "2"), name or "the task")
            task = service.TaskSpec(
                name,
                str(form.get("due") or "").replace("T", " ").strip(),
                hours,
                forms.chosen_course(form),
                every=str(form.get("every") or ""),
                remind=forms.whole(form.get("remind")),
            )
            service.update_subscription(
                store, token, lambda current: service.add_task(current, task, steps=steps, now=config.clock())
            )
        except service.ServiceError as error:
            if where == "tasks":
                return tasks_page(request, subscription, 400, task_error=str(error))
            return plan_page(request, subscription, "today", 400, task_error=str(error))
        service.log_event(store, token, "task")
        return RedirectResponse(back_to(token, where, saved="added"), 303)

    async def small_change(
        request: Request,
        token: str,
        change: Callable[[service.Subscription, Any], service.Subscription],
        kind: str,
        where: str = "",
        fields: int = 8,
    ) -> Response:
        """A small change from a form (D145): the day closed, a task's steps. Back to
        the page it was sent from, among the plan's own (`back_to`)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=fields)
        try:
            fresh = service.update_subscription(store, token, lambda current: change(current, form))
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        if fresh is None:
            return missing(request)
        service.log_event(store, token, kind)
        return RedirectResponse(back_to(token, str(form.get("back") or where)), 303)

    def _index(form: Any) -> int:
        try:
            return int(str(form.get("index") or ""))
        except ValueError:
            raise service.InvalidInput(service.translate("this step is no longer there")) from None

    # Tomorrow's first three, asked in the evening (D145).
    @app.post("/p/{token}/mind/close", response_class=HTMLResponse)
    async def mind_close(request: Request, token: str) -> Response:
        def change(current: service.Subscription, form: Any) -> service.Subscription:
            firsts = [] if form.get("skip") else [str(x) for x in form.getlist("first")]
            return service.close_day(current, firsts, now=config.clock())

        return await small_change(request, token, change, "closed")

    @app.post("/p/{token}/tasks/change", response_class=HTMLResponse)
    async def task_repeat(request: Request, token: str) -> Response:
        """D304: how often a task comes back and when it reminds, from its card."""

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            every = form.get("every")
            return service.change_task(
                current,
                str(form.get("name") or ""),
                every=None if every is None else str(every),
                remind=None if form.get("remind") is None else forms.whole(form.get("remind")),
                now=config.clock(),
            )

        return await small_change(request, token, change, "task_choices", "tasks")

    # A task's steps (D145), from its card on Today or on Tasks.
    @app.post("/p/{token}/tasks/steps", response_class=HTMLResponse)
    async def step_add(request: Request, token: str) -> Response:
        return await small_change(
            request,
            token,
            lambda current, form: service.add_step(
                current, str(form.get("name") or ""), str(form.get("text") or "")
            ),
            "step",
        )

    @app.post("/p/{token}/tasks/steps/tick", response_class=HTMLResponse)
    async def step_tick(request: Request, token: str) -> Response:
        return await small_change(
            request,
            token,
            lambda current, form: service.tick_step(
                current, str(form.get("name") or ""), _index(form), str(form.get("done") or "1") == "1"
            ),
            "step_done",
        )

    @app.post("/p/{token}/tasks/steps/drop", response_class=HTMLResponse)
    async def step_drop(request: Request, token: str) -> Response:
        return await small_change(
            request,
            token,
            lambda current, form: service.drop_step(current, str(form.get("name") or ""), _index(form)),
            "step_dropped",
        )

    @app.post("/p/{token}/tasks/understand", response_class=HTMLResponse)
    async def understand_task(request: Request, token: str) -> Response:
        """A task typed in one line, read into the new-task form's fields (D12). The
        sheet's script asks for JSON and fills its fields; without the script the
        answer is a page with the same form, filled in, to check and add."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=12)
        words = str(form.get("words") or "")
        wants_json = "application/json" in request.headers.get("accept", "")
        try:
            read = await run_in_threadpool(
                service.understand_task, store, subscription, words, now=config.clock()
            )
        except service.ServiceError as error:
            if wants_json:
                return JSONResponse(error.to_dict(), 400)
            return tasks_page(request, subscription, 400, task_error=str(error))
        service.log_event(store, token, "understood", read["by"])
        if wants_json:
            return JSONResponse(read)
        return page(request, "task_new.html", token=token, read=read, words=words, tab="tasks")

    def you_head(subscription: service.Subscription) -> dict[str, Any]:
        """What the head of You's two pages says: the student's face and name (D332)."""
        return {
            "tab": "you",
            "my_avatar": service.avatar_of(subscription),
            "me": service.profile_of(store, subscription.token),
        }

    @app.get("/p/{token}/you", response_class=HTMLResponse)
    def you(request: Request, token: str, saved: str = "", more: int = 0) -> HTMLResponse:
        """The student's numbers, as Strava's You (D332): the week and the weeks before it, the days, the
        exams, the level; what Progress held."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        now = config.clock()
        logged = service.logged_sessions(store, subscription)
        planned = subscription.plan is not None
        # D103: "More detail" opens by itself for a link into it. D106: closed, it is a link, and what it
        # holds is neither made nor sent.
        together = service.together_view(store, subscription, now)
        subscription = settle_league(subscription, now)
        sky_map = service.chart_view(store, subscription, now)  # the map, as a picture (D403)
        sky_geo = _chart_of(sky_map["courses"]) if sky_map else None
        badges = None
        if more:
            badges = service.crests_view(store, subscription, now, logged=logged, together=together)
            # The badges' points, kept for the level friends see in the league (D189).
            if not service.crest_kept(subscription, badges):
                subscription = noted(subscription, lambda s: service.keep_crest(s, badges))
        return page(
            request,
            "you.html",
            token=token,
            today=now.astimezone(ZoneInfo(subscription.options["tz"])).date().isoformat(),
            why_tip=service.tip_here(subscription, "progress", now),  # D135
            view=service.progress_view(subscription, now, logged=logged),
            trend=service.trends_view(store, subscription, now) if planned else None,
            together=together,
            crest=service.crest_of(store, subscription) if planned else None,
            league=service.league_view(store, subscription, now, levels=False) if planned else None,
            sky_map=sky_map,
            sky_geo=sky_geo,
            sky_decor=service.decor_placed(subscription, _stars_of(sky_geo)),
            shelf=service.badge_shelf(subscription),
            review=service.review_with_ai(
                store, subscription, service.weekly_review(subscription, now, logged=logged), now=now
            )
            if more
            else None,
            groups=service.groups_view(store, subscription, now)["groups"] if more else [],
            badges=badges,
            insights=service.insights_view(store, subscription, now) if planned else None,
            memory=service.learning_view(store, subscription, now),
            records=service.records_view(store, subscription, now),  # D221
            cards_due=service.cards_due(store, subscription, now),
            gifts_waiting=service.gifts_waiting(store, subscription, now),  # D350
            saved=_notice(saved),
            more=bool(more),
            **you_head(subscription),
        )

    @app.get("/p/{token}/you/activities", response_class=HTMLResponse)
    def you_activities(
        request: Request,
        token: str,
        course: str = "",
        n: int = service.ACTIVITIES_SHOWN,
        saved: str = "",
    ) -> HTMLResponse:
        """You's other tab (D332): the sessions done and what was shared, week by week, one course or all."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        return page(
            request,
            "activities.html",
            token=token,
            view=service.activities_view(store, subscription, config.clock(), course, min(n, 2000)),
            saved=_notice(saved),
            **you_head(subscription),
        )

    @app.get("/p/{token}/you/days", response_class=HTMLResponse)
    def you_days(request: Request, token: str, day: str = "") -> HTMLResponse:
        """You's third tab (D381): how the days went, and what the better ones had."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        service.log_visit(store, token, config.clock())
        view = service.days_view(store, subscription, config.clock(), day)
        return page(request, "days.html", token=token, view=view, **you_head(subscription))

    @app.post("/p/{token}/you/days")
    async def you_day_said(request: Request, token: str) -> Response:
        """One answer about a day, kept as it is tapped (D381)."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        part = next((k for k in ("score", *service.DAY_PARTS) if k in form), "")
        try:
            day = service.note_day(
                store,
                subscription,
                str(form.get("day") or ""),
                part,
                str(form.get(part) or ""),
                config.clock(),
            )
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not saved"),
                message=str(error),
                token=token,
            )
        service.log_event(store, token, "day-note", part)
        if form.get("back") == "today":
            return RedirectResponse(f"/p/{token}#day-note", 303)
        return RedirectResponse(f"/p/{token}/you/days?day={day.isoformat()}#day-note", 303)

    @app.post("/p/{token}/you/days/ask")
    async def you_days_ask(request: Request, token: str) -> Response:
        """Whether Today asks about the day in the evening (D381)."""
        done = await focus_change(
            request,
            token,
            lambda current, form: service.set_day_ask(current, form.get("on") == "1"),
            "day-ask",
        )
        back = "" if (await request.form()).get("back") == "today" else "/you/days"
        return done if isinstance(done, Response) else RedirectResponse(f"/p/{token}{back}", 303)

    @app.post("/p/{token}/you/days/forget")
    async def you_days_forget(request: Request, token: str) -> Response:
        """Every answer about the days deleted (D381)."""
        if load(token) is None:
            return missing(request)
        service.forget_days(store, token)
        return RedirectResponse(f"/p/{token}/you/days", 303)

    @app.post("/p/{token}/fit")
    async def fit_answer(request: Request, token: str) -> Response:
        """A question that makes the plan fit (D98): taken, it leads to its page; put
        off, back to Today. The next one comes tomorrow."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=4)
        key, go = str(form.get("key") or ""), form.get("go") == "1"
        if key == "name":  # D335: the yes is the name itself
            return keep_name(token, str(form.get("name") or "") if go else "", back="today")
        try:
            service.update_subscription(
                store, token, lambda current: service.answer_fit(current, key, go, config.clock())
            )
            target = service.fit_target(key)
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "fit", f"{key} {'go' if go else 'later'}")
        return RedirectResponse(f"/p/{token}{target}" if go else f"/p/{token}", 303)

    @app.get("/p/{token}/yours", response_class=HTMLResponse)
    def yours(request: Request, token: str) -> HTMLResponse:
        """How the student studies (D382): six questions, the answers given and what the last one changed."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        return page(request, "yours.html", token=token, view=service.yours_view(subscription), tab="settings")

    @app.get("/p/{token}/knows", response_class=HTMLResponse)
    def spark_knows(request: Request, token: str) -> HTMLResponse:
        """What Spark is told of the student (D388), and the lines they asked it to keep in mind."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        view = service.spark_knows(store, subscription, config.clock())
        return page(request, "knows.html", token=token, view=view, tab="settings")

    @app.post("/p/{token}/knows")
    async def spark_keeps(request: Request, token: str) -> Response:
        """A line to keep in mind: written, said another way (`was`), or taken away (an empty one)."""
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        line, was = str(form.get("line") or ""), str(form.get("was") or "")
        try:
            service.update_subscription(store, token, lambda s: service.keep_in_mind(s, line, was))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "knows", "line" if line else "drop")
        return RedirectResponse(f"/p/{token}/knows", 303)

    async def yours_change(
        request: Request, token: str, change: Callable[[service.Subscription, Any], service.Subscription]
    ) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=12)
        try:
            service.update_subscription(store, token, lambda current: change(current, form))
        except service.ServiceError as error:
            return refused(request, token, error)
        what, key = request.url.path.rsplit("/", 1)[-1], str(form.get("key") or "")[:10]
        service.log_event(store, token, "yours", f"{key} {what}")
        return RedirectResponse(f"/p/{token}" if form.get("back") == "today" else f"/p/{token}/yours", 303)

    @app.post("/p/{token}/yours")
    async def yours_answered(request: Request, token: str) -> Response:
        """An answer, and the plan made again by it (D382)."""

        def change(current: service.Subscription, form: Any) -> service.Subscription:
            values = [str(v)[:200] for v in form.getlist("value")]
            return service.answer_yours(current, str(form.get("key") or ""), values, config.clock())

        return await yours_change(request, token, change)

    @app.post("/p/{token}/yours/undo")
    async def yours_undone(request: Request, token: str) -> Response:
        """What an answer changed, back as it was."""
        return await yours_change(
            request,
            token,
            lambda current, form: service.undo_yours(current, str(form.get("key") or ""), config.clock()),
        )

    @app.post("/p/{token}/yours/later")
    async def yours_later(request: Request, token: str) -> Response:
        return await yours_change(
            request,
            token,
            lambda current, form: service.later_yours(current, str(form.get("key") or ""), config.clock()),
        )

    @app.post("/p/{token}/yours/seen")
    async def yours_seen(request: Request, token: str) -> Response:
        return await yours_change(request, token, lambda current, _form: service.seen_yours(current))

    def keep_name(token: str, name: str, back: str = "") -> Response:
        """D335: the name the owner sees beside the student's number, or none."""
        kept = service.update_subscription(
            store, token, lambda current: service.show_name(current, name, config.clock())
        )
        shown = kept is not None and bool(service.owner_sees_name(kept))
        service.log_event(store, token, "name", "yes" if shown else "no")
        if back == "today":
            return RedirectResponse(f"/p/{token}{'?saved=name' if shown else ''}", 303)
        return RedirectResponse(f"/p/{token}/settings/data?saved={'name' if shown else 'noname'}#name", 303)

    @app.post("/p/{token}/name")
    async def name_shown(request: Request, token: str) -> Response:
        """The name the owner sees, changed or taken back in Settings (D335)."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        return keep_name(token, "" if form.get("forget") else str(form.get("name") or ""))

    @app.post("/p/{token}/usage")
    async def usage_answer(request: Request, token: str) -> Response:
        """Yes or no to counting what the student uses (D96), from Today's card or
        from Settings; a no deletes what was counted."""
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=3)
        yes = form.get("yes") == "1"
        service.answer_usage(store, token, yes, config.clock())
        if form.get("back") == "today":
            return RedirectResponse(f"/p/{token}?saved={'usage-yes' if yes else 'usage-no'}", 303)
        return RedirectResponse(f"/p/{token}/settings/data?saved=usage#usage", 303)

    @app.get("/p/{token}/usage", response_class=HTMLResponse)
    def usage_page(request: Request, token: str) -> HTMLResponse:
        """What was counted of the student's use, as it is kept (D96)."""
        if load(token) is None:
            return missing(request)
        return page(
            request, "usage.html", token=token, tab="settings", usage=service.usage_view(store, token)
        )

    @app.post("/p/{token}/ai")
    async def ai_setting(request: Request, token: str) -> Response:
        if load(token) is None:
            return missing(request)
        form = await request.form(max_files=0, max_fields=6)
        on = form.get("on") == "1"
        try:
            service.update_subscription(store, token, lambda current: service.set_ai(current, on))
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "ai", "on" if on else "off")
        # D138: turned on from the cards' pages, back where the student was.
        back = {"cards": "cards", "make": "cards/make"}.get(str(form.get("back") or ""))
        if (game := str(form.get("back") or "")) in ("quiz", "mix", "truth", "match", "gap"):
            # D360: said on a game's page, whose lectures wait for it: back there, and they are written.
            on_what = {
                "course": str(form.get("course") or "")[:200],
                "on": str(form.get("lecture") or "")[:12],
            }
            where = "quiz" if game == "mix" else game
            query = urlencode({**on_what, **({"kind": game} if where == "quiz" else {})})
            return RedirectResponse(f"/p/{token}/play/{where}?{query}", 303)
        if back:
            return RedirectResponse(f"/p/{token}/{back}?saved=ai", 303)
        return RedirectResponse(f"/p/{token}/settings/data?saved=ai#ai", 303)

    @app.post("/p/{token}/premium")
    async def premium_code(request: Request, token: str) -> Response:
        """A premium code typed in Settings (D176): the coach's answers with AI a day
        go from the free number to premium's."""
        if load(token) is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=2)
        try:
            service.redeem_premium(store, token, str(form.get("code") or "")[:60], config.clock())
        except service.ServiceError as error:
            return refused(request, token, error)
        service.log_event(store, token, "premium", "code")
        return RedirectResponse(f"/p/{token}/settings/data?saved=premium#premium", 303)

    @app.post("/p/{token}/tasks/done", response_class=HTMLResponse)
    async def task_done(request: Request, token: str) -> Response:
        return await task_change(request, token, "done")

    @app.post("/p/{token}/tasks/delete", response_class=HTMLResponse)
    async def task_delete(request: Request, token: str) -> Response:
        return await task_change(request, token, "delete")

    async def task_change(request: Request, token: str, kind: str) -> Response:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=6)
        name = str(form.get("name") or "")
        where = str(form.get("back") or "")
        finished = str(form.get("done") or "1") == "1"
        try:
            if kind == "delete":
                change = lambda current: service.delete_task(current, name, now=config.clock())  # noqa: E731
            else:
                change = lambda current: service.set_task_done(  # noqa: E731
                    current, name, finished, now=config.clock()
                )
            service.update_subscription(store, token, change)
        except service.ServiceError as error:
            return tasks_page(request, subscription, 400, task_error=str(error))
        notice = "deleted" if kind == "delete" else ("finished" if finished else "reopened")
        service.log_event(store, token, notice)
        return RedirectResponse(back_to(token, where, saved=notice), 303)

    def connections_page(
        request: Request, subscription: service.Subscription, status: int = 200, own_error: str = ""
    ) -> HTMLResponse:
        key_saved = {
            "linked": "Your Moodle key is kept, sealed.",
            "forgotten": "Your Moodle key is forgotten.",
        }
        said = request.query_params.get("key", "")
        return page(
            request,
            "connections.html",
            status,
            token=subscription.token,
            view=service.connections_view(store, subscription, config.clock()),
            tab="you",
            moodle_key=service.moodle_key_view(subscription),  # D208
            key_saved=service.translate(key_saved[said]) if said in key_saved else "",
            own_error=own_error,
        )

    @app.post("/p/{token}/own-calendar", response_class=HTMLResponse)
    async def own_calendar(request: Request, token: str) -> Response:
        """D305: the student's own calendar linked by its address, read again, or unlinked."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        if not works.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        action, url = str(form.get("action") or "link"), str(form.get("url") or "")[:2048]
        now = config.clock()

        def change(current: service.Subscription) -> service.Subscription:
            if action == "forget":
                return service.forget_own_calendar(current, now=now)
            if action == "read":
                read = service.sync_own_calendar(current, now=now, fetch=config.fetch)
                return service.refresh_subscription(read, now=now, reread=False)
            return service.link_own_calendar(current, url, now=now, fetch=config.fetch)

        try:
            # Reading the address waits on another server: not on the page's own thread.
            await run_in_threadpool(service.update_subscription, store, token, change)
        except service.ServiceError as error:
            return connections_page(request, subscription, 400, own_error=str(error))
        service.log_event(store, token, "own calendar", action)
        return RedirectResponse(f"/p/{token}/connections#cx-calendar", 303)

    @app.get("/p/{token}/connections", response_class=HTMLResponse)
    def connections(request: Request, token: str) -> HTMLResponse:
        """Every link the plan keeps with the outside, and its state (D175). The student's
        Moodle is asked how it signs in once a month, here where the answer is shown: a
        public question, no sign-in, the same answer for anyone."""
        subscription = load(token)
        if subscription is None:
            return missing(request)
        now = config.clock()
        site = service.moodle_access_due(subscription, now)
        if site:
            found = service.ask_moodle_access(site, config.moodle_probe or service.moodle_public_config, now)
            subscription = noted(subscription, lambda current: service.keep_moodle_access(current, found))
        return connections_page(request, subscription)

    @app.get("/p/{token}/feed", response_class=HTMLResponse)
    def feed_page(request: Request, token: str, new: int = 0) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        url = service.feed_url(base(request), token)
        return page(
            request,
            "feed.html",
            token=token,
            feed=url,
            webcal="webcal://" + url.split("://", 1)[1],
            page_url=f"{base(request)}/p/{token}",
            new=bool(new),
            planned=subscription.plan is not None,
            tab="connect",
        )

    @app.get("/feed/{name}")
    def feed(request: Request, name: str) -> Response:
        token = name.removesuffix(".ics")
        subscription = load(token) if name.endswith(".ics") else None
        if subscription is None or subscription.plan is None:
            return Response("no such feed\n", 404, media_type="text/plain")
        now = config.clock()
        if service.is_stale(subscription, now) or service.waits(subscription, now, service.WAITS_MOST):
            feeds.refresh(token)
        return Response(
            service.feed_ics(subscription, base(request)),
            media_type="text/calendar; charset=utf-8",
            headers={
                "Content-Disposition": 'inline; filename="study-plan.ics"',
                "Cache-Control": "private, max-age=900",
            },
        )

    @app.get("/s/{token}/{sid}", response_class=HTMLResponse)
    def session(request: Request, token: str, sid: str) -> HTMLResponse:
        subscription = load(token)
        if subscription is None:
            return missing(request)
        card = service.session_card(subscription, sid, config.clock())
        if card is None:
            return page(
                request,
                "message.html",
                404,
                title=service.translate("Session not found"),
                message=service.translate(
                    "This session is no longer in your plan: the plan has changed since. "
                    "Your calendar shows the new one after its next refresh."
                ),
                token=token,
            )
        # D343: a lecture missed has its material at hand.
        work = service.catch_up_view(store, subscription, sid, config.clock()) if card["learn"] else None
        fired = "fired" in request.query_params
        return page(request, "session.html", token=token, card=card, work=work, just=fired)

    @app.post("/s/{token}/{sid}/missed", response_class=HTMLResponse)
    async def missed_lecture(request: Request, token: str, sid: str) -> Response:
        """D343: "I missed this lecture", said of a self-test, or, with `there`, "I was there after all"
        of the session that learns it: the plan is made again, and the student is taken to the session
        that learns it, or back to where they said it (`next`)."""
        before = load(token)
        if before is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=4)
        there, now = bool(form.get("there")), config.clock()
        session = service.find_session(before, sid)
        try:
            done = service.update_subscription(
                store,
                token,
                lambda current: (service.was_there if there else service.miss_session)(current, sid, now=now),
            )
        except service.ServiceError as error:
            return refused(request, token, error)
        if done is None or session is None:
            return missing(request)
        service.log_event(store, token, "lecture", "attended" if there else "missed")
        target = back(form, token, "")
        if target:
            said = "attended" if there else "missed"
            return RedirectResponse(f"{target}{'&' if '?' in target else '?'}saved={said}", 303)
        following = sid if there else service.next_catch_up(done, session.title, now)
        if following and service.find_session(done, following):
            return RedirectResponse(f"/s/{token}/{following}", 303)
        courses = service.topic_courses(done)
        index = courses.index(session.subject) if session.subject in courses else 0
        return RedirectResponse(f"/p/{token}/courses/{index}?missed=1#missed", 303)

    @app.post("/s/{token}/{sid}", response_class=HTMLResponse)
    async def report(request: Request, token: str, sid: str) -> Response:
        if load(token) is None:
            return missing(request)
        if not changes.allow(token):
            return too_many(request)
        form = await request.form(max_files=0, max_fields=5)
        outcome = str(form.get("outcome") or "")
        try:
            done = service.update_subscription(
                store,
                token,
                lambda current: service.report_session(current, sid, outcome, now=config.clock()),
            )
        except service.ServiceError as error:
            return page(
                request,
                "message.html",
                400,
                title=service.translate("Not recorded"),
                message=str(error),
                token=token,
            )
        if done is None:
            return missing(request)
        service.log_event(store, token, "report", outcome)
        if form.get("stay"):  # answered on the session's page: what it did shows there (D306)
            return RedirectResponse(f"/s/{token}/{quote(sid, safe='')}?fired=1#report", 303)
        if back(form, token, "") == f"/p/{token}/log":  # or on the page a session ends on (D318)
            return RedirectResponse(f"/p/{token}/log?fired=1", 303)
        return RedirectResponse(f"/p/{token}?reported={outcome}", 303)

    @app.get("/p/{token}/delete", response_class=HTMLResponse)
    def confirm_delete(request: Request, token: str) -> HTMLResponse:
        if load(token) is None:
            return missing(request)
        return page(request, "delete.html", token=token, tab="settings")

    @app.post("/p/{token}/delete", response_class=HTMLResponse)
    def delete(request: Request, token: str) -> HTMLResponse:
        owned = service.plan_owner(store, token) is not None
        if not service.delete_subscription(store, token):
            return missing(request)
        answer = page(
            request,
            "message.html",
            forget=token,  # this device's offline copies go too (pwa.js, D33)
            title=service.translate("Deleted"),
            message=service.translate(
                "Your account, your plan, your timetable, your deadlines and everything you reported "
                "are deleted. Remove the calendar subscription from your calendar app too: it will "
                "stop updating now."
            )
            if owned
            else service.translate(
                "Your plan, your timetable, your deadlines and everything you reported are "
                "deleted. Remove the calendar subscription from your calendar app too: it will "
                "stop updating now."
            ),
        )
        if owned:
            answer.delete_cookie(SESSION_COOKIE, path="/")
        return answer

    return app


# AUDIT 270: French puts a space before : ; ? ! and inside « », where a line may not break. The
# catalogue types it as a plain one, and on a phone lines began with ":" or "?" and ended with "«".
_FRENCH_MARKS = re.compile(r"(?<=\S) (?=[:;?!»])|(?<=«) ")


def _typeset(text: str) -> str:
    return _FRENCH_MARKS.sub("\u00a0", text) if service.current_language() == "fr" else text


def _said(text: str, /, **values: object) -> str:
    """A page's sentence in its language (`service.translate`), its marks kept to their words."""
    return _typeset(service.translate(text, **values))


def _said_of(one: str, many: str, n: int | float, /, **values: object) -> str:
    return _typeset(service.translate_plural(one, many, n, **values))


def _html(text: str, /, **values: Any) -> Markup:
    """A translated sentence that holds markup (a link, a key in bold): the
    sentence is the catalogue's, trusted; the values are escaped."""
    return Markup(_typeset(service.translate(text))).format(**values)


def _posted(post: Any) -> str:
    """The notice after sharing (D141): seen by others, it can be checked."""
    return "posted" if post.visibility == "me" else "shared"


def _notice(saved: str) -> str | None:
    if saved == "1":
        return service.translate("Saved. The plan has changed to match.")
    if saved == "logged":
        return service.translate("Saved in your diary.")
    if saved == "exam":
        return service.translate("Thank you. Good luck with the next one.")
    if saved == "room":
        return service.translate(
            "Your session is in your diary. With your exams, the app plans the next ones."
        )
    if saved == "kept":
        return service.translate(
            "Your plan is saved. An e-mail to confirm your address is on its way; you can confirm it later."
        )
    if saved == "kept_only":
        return service.translate("Your plan is saved. You can confirm your address later, in Settings.")
    if saved in NETWORK_NOTICES:
        return service.translate(NETWORK_NOTICES[saved])
    if saved in ("ai", "theme", "usage", "pause"):
        return service.translate("Saved.")
    if saved == "premium":
        return service.translate("Premium is on: Spark can answer with AI many more times a day.")
    if saved == "today":
        return service.translate("Today shows what you chose. Edit Today changes it again.")
    if saved == "usage-yes":
        return service.translate(
            "Thank you. What you use is counted from now on; see it or stop in Settings."
        )
    if saved == "holiday-rest":
        return service.translate("Rest well: nothing is planned on those days, and your streak waits.")
    if saved == "holiday-study":
        return service.translate("The plan keeps its sessions on those days.")
    if saved == "name":
        return service.translate("Thank you: your name is beside your number. Settings takes it back.")
    if saved == "noname":
        return service.translate("Taken back: you are a number again, and the name is deleted.")
    if saved == "usage-no":
        return service.translate("All right: nothing is counted. You can change your mind in Settings.")
    if saved == "language":
        return service.translate("Language changed. Your sessions are described in it from now on.")
    if saved == "face":
        return service.translate("Your plan is saved. Add your e-mail whenever you like, in Settings.")
    if saved == "passkey":
        return service.translate(
            "Passkey added. Open your plan with it on the home page, on any device it syncs to."
        )
    if saved == "passkey_removed":
        return service.translate("Passkey removed. Remove it from your device's passwords too.")
    if saved == "bad_invite":
        return service.translate("That is not an invitation link or code.")
    if saved in CLASS_NOTICES:
        return service.translate(CLASS_NOTICES[saved])
    if saved == "password":
        return service.translate("Password changed. Your other devices are signed out.")
    if saved == "elsewhere":
        return service.translate("Your other devices are signed out.")
    if saved == "confirmed":
        return service.translate("Your e-mail address is confirmed.")
    if saved == "mail":
        return service.translate("Sent. Open the link in the e-mail to confirm your address.")
    if saved == "nomail":
        return service.translate("This server cannot send e-mail yet: confirm your address later.")
    if saved == "reminders":
        return service.translate("Reminders are on for this device.")
    if saved == "reminders_off":
        return service.translate("Reminders are off for that device.")
    if saved == "test_sent":
        return service.translate("Sent. It should arrive in a few seconds.")
    if saved == "test_none":
        return service.translate("No device received it. Turn reminders on again on your phone.")
    notice = TASK_NOTICES.get(saved)
    return service.translate(notice) if notice else None


def _linkify(text: str) -> Markup:
    """Plain text on a page: escaped, its line breaks kept, its web links made links
    (the e-mail the demo shows, D94)."""
    parts = re.split(r"(https?://[^\s<>\"]+)", str(text))
    html = Markup("").join(
        Markup('<a href="{0}">{0}</a>').format(part)
        if part.startswith(("http://", "https://"))
        else Markup.escape(part)
        for part in parts
    )
    return Markup(str(html).replace("\n", "<br>"))


# D151: a card's mathematics, as notes read from a LaTeX PDF mark it (`pdftext.maths_text`)
# and as a student may type it: `R^{n}` a superscript, `x_{i}` a subscript, and the two on
# the same sign stacked (`x^{2}_{i}`, a sum's limits). D166: `\\frac{a}{b}` a fraction, its
# numerator over its denominator, a fraction inside another drawn first. Everything else is
# escaped; a mark left open stays as typed.
_SCRIPT = re.compile(r"([\^_])\{([^{}<>]{1,60})\}")
_JOIN = "\u2060"  # a word joiner: a line never breaks between a sign and its script
_STACKED = re.compile(r"\^\{([^{}<>]{1,60})\}_\{([^{}<>]{1,60})\}|_\{([^{}<>]{1,60})\}\^\{([^{}<>]{1,60})\}")
_PART = r"((?:[^{}<>\x00\\]|\\(?!frac)|\x00\d+\x00|\{[^{}<>]{0,60}\}){1,160})"
_FRAC = re.compile(r"\\frac\{" + _PART + r"\}\{" + _PART + r"\}")


def _scripts(html: str) -> str:
    def stacked(m: re.Match[str]) -> str:
        up, down = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(4), m.group(3))
        return f'{_JOIN}<span class="msub-sup"><sup>{up}</sup><sub>{down}</sub></span>'

    def single(m: re.Match[str]) -> str:
        tag = "sup" if m.group(1) == "^" else "sub"
        return f"{_JOIN}<{tag}>{m.group(2)}</{tag}>"

    return _SCRIPT.sub(single, _STACKED.sub(stacked, html))


# D197: the LaTeX a card is likely to hold, read whole: a student types `$x^2$` or `\\alpha`,
# a model writes `\\sum_{i=1}^{n}` or `\\sqrt{2}`. Its delimiters go, its symbols become the
# characters they name, `\\sqrt{…}` a root over its radicand, `\\mathbb{R}` ℝ, `x^2` and `a_n`
# scripts as `x^{2}` and `a_{n}` are. A command it does not know stays as typed.
_GREEK = (
    "alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ iota ι "
    "kappa κ lambda λ mu μ nu ν xi ξ pi π varpi ϖ rho ρ varrho ϱ sigma σ varsigma ς tau τ upsilon υ "
    "phi ϕ varphi φ chi χ psi ψ omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ "
    "Upsilon Υ Phi Φ Psi Ψ Omega Ω"
)
_SIGNS = (
    "cdot · times × div ÷ pm ± mp ∓ ast ∗ star ⋆ circ ∘ le ≤ leq ≤ ge ≥ geq ≥ ne ≠ neq ≠ approx ≈ "
    "equiv ≡ sim ∼ simeq ≃ cong ≅ propto ∝ ll ≪ gg ≫ infty ∞ partial ∂ nabla ∇ sum ∑ prod ∏ int ∫ "
    "iint ∬ oint ∮ to → rightarrow → leftarrow ← Rightarrow ⇒ Leftarrow ⇐ implies ⇒ iff ⇔ "
    "Leftrightarrow ⇔ leftrightarrow ↔ mapsto ↦ uparrow ↑ downarrow ↓ in ∈ notin ∉ ni ∋ subset ⊂ "
    "subseteq ⊆ supset ⊃ supseteq ⊇ cup ∪ cap ∩ setminus ∖ emptyset ∅ varnothing ∅ forall ∀ "
    "exists ∃ nexists ∄ neg ¬ lnot ¬ land ∧ wedge ∧ lor ∨ vee ∨ oplus ⊕ otimes ⊗ perp ⊥ parallel ∥ "
    "angle ∠ ldots … dots … cdots ⋯ vdots ⋮ ddots ⋱ prime ′ degree ° langle ⟨ rangle ⟩ lfloor ⌊ "
    "rfloor ⌋ lceil ⌈ rceil ⌉ mid | hbar ℏ ell ℓ Re ℜ Im ℑ aleph ℵ"
)


def _pairs(words: str) -> dict[str, str]:
    """ "name sign name sign …" as a mapping."""
    parts = words.split()
    return dict(zip(parts[::2], parts[1::2], strict=True))


_SYMBOLS = {
    **_pairs(_GREEK),
    **_pairs(_SIGNS),
    "{": "{",
    "}": "}",
    "%": "%",
    "&amp;": "&amp;",
    "_": "_",
    "#": "#",
}
_FUNCTIONS = frozenset(
    _pairs(
        "sin sin cos cos tan tan cot cot sec sec csc csc arcsin arcsin arccos arccos arctan arctan "
        "sinh sinh cosh cosh tanh tanh log log ln ln exp exp lim lim max max min min sup sup inf inf "
        "det det dim dim ker ker deg deg gcd gcd arg arg Pr Pr mod mod"
    )
)
_SPACES = {",": "\u2009", ";": " ", ":": " ", "!": "", "quad": "\u2003", "qquad": "\u2003\u2003", " ": " "}
_BLACKBOARD = dict(zip("RNZQCPHE", "ℝℕℤℚℂℙℍ𝔼", strict=True))
_BRACED = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
_COMMAND = re.compile(r"\\([A-Za-z]+)(?![A-Za-z])|\\([,;:! ]|[{}%_#]|&amp;)")
_AFTER = r"(?<=[\w)\]}′∑∏∫∬∮|])"


def _latex(html: str) -> str:
    """LaTeX read into characters and the marks `_maths` draws (D197); `html` is escaped."""

    parts, at = [], 0
    for begins, ends, mark, body in service.formula_marks(html):
        # "$5 and $10" is money, not mathematics: a pair holding no mark of it, with a space
        # at an end, stays; "$1$" is a number set as mathematics.
        read = mark != "$" or re.search(r"[\\^_=]", body) or not (body[:1].isspace() or body[-1:].isspace())
        parts += [html[at:begins], body if read else html[begins:ends]]
        at = ends
    html = "".join(parts) + html[at:]
    html = re.sub(r"\\(?:left|right|big|Big|bigg|Bigg)(?![A-Za-z])\s*", "", html)
    html = re.sub(r"\\[dt]frac(?![A-Za-z])", r"\\frac", html)
    html = re.sub(r"\\mathbb\{([A-Z])\}", lambda m: _BLACKBOARD.get(m.group(1), m.group(1)), html)
    html = re.sub(r"\\(?:text|mathrm|textrm|operatorname|mathit|textit)" + _BRACED, r"\1", html)
    html = re.sub(r"\\(?:mathbf|textbf|boldsymbol)" + _BRACED, r"<b>\1</b>", html)
    html = re.sub(r"\\(?:bar|overline)" + _BRACED, r'<span class="mbar">\1</span>', html)
    html = re.sub(r"\\vec" + _BRACED, "\\1\u20d7", html)
    html = re.sub(r"\\hat" + _BRACED, "\\1\u0302", html)
    html = re.sub(r"\\tilde" + _BRACED, "\\1\u0303", html)
    html = re.sub(r"\\dot" + _BRACED, "\\1\u0307", html)
    html = re.sub(
        r"\\sqrt(?:\[([^\]]{1,8})\])?" + _BRACED,
        lambda m: (
            (f"<sup>{m.group(1)}</sup>" if m.group(1) else "")
            + f'{_JOIN}<span class="msqrt">√<span class="mrad">{m.group(2)}</span></span>'
        ),
        html,
    )

    def command(m: re.Match[str]) -> str:
        name = m.group(1)
        if name is None:
            return _SPACES.get(m.group(2), _SYMBOLS.get(m.group(2), m.group(0)))
        if name in _FUNCTIONS:
            return name + "\u2009"
        if name in _SPACES:
            return _SPACES[name]
        return _SYMBOLS.get(name, m.group(0))

    html = _COMMAND.sub(command, html)
    # A function's thin space goes before its argument, not before its limits nor a space.
    html = re.sub("\u2009(?=[ _^])", "", html)
    # `x^2`, `e^x`, `x^{-1}` as typed without braces; `a_n`, `x_1`, but never `snake_case`.
    html = re.sub(_AFTER + r"\^(-?\d+|[A-Za-z]|[α-ω∞*′])", r"^{\1}", html)
    html = re.sub(_AFTER + r"_(\d+|[A-Za-z]|[α-ω])(?![A-Za-z0-9])", r"_{\1}", html)
    return html


def _maths(text: str, block: bool = True) -> Markup:
    """A card's text with its mathematics typeset as MathML (D199): what `$…$` and its kin
    hold, and the runs of signs around a mark of LaTeX; a formula alone on the card set apart
    (`block`). The rest, and what cannot be read, as `_spans` draws it."""
    out: list[str] = []
    glued = ""  # D260: a formula and the stop after it, kept on one line
    for kind, part in mathml.segments(str(text)):
        if kind == "prose":
            if glued:
                stop = re.match(r"[.,;:!?)\]]+", part)
                tail = stop.group(0) if stop else ""
                out.append(f'<span class="math-glue">{glued}{_spans(tail)}</span>' if tail else glued)
                part, glued = part[len(tail) :], ""
            if part:
                out.append(str(_spans(part)))
            continue
        if glued:
            out.append(glued)
            glued = ""
        try:
            drawn = mathml.to_mathml(part, display=block and kind == "block")
        except mathml.Unreadable:
            out.append(str(_spans(part)))
            continue
        if kind == "block" and block:
            # AUDIT 188: a formula wider than the card scrolls inside its own strip; Safari does
            # not scroll a `<math>` element itself, so a long one was cut at the card's edge.
            out.append(f'<span class="math-wide">{drawn}</span>')
        else:
            glued = drawn
    if glued:
        out.append(glued)
    return Markup("".join(out))


def _maths_inline(text: str) -> Markup:
    """The same, every formula in its line: for a list of cards."""
    return _maths(text, block=False)


_TIP_MARK = re.compile(r"\s*\[\[([a-z0-9-]+)\]\]")
_FILE_MARK = re.compile(r"\s*\[\[m\d+\]\]")
_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
_CODE = re.compile(r"`([^`\n]+)`")
_HEADED = re.compile(r"(?m)^#{1,6}\s+(.+)$")  # a heading of a file's words (D422), said in bold


def _spark_line(text: str, token: str, read: Mapping[str, str] = MappingProxyType({})) -> str:
    """A line of Spark's (D374) drawn: its programs' words, its bold ones, its formulas, the tips it rests
    on, each a link to its evidence, and the student's files, each by its name (`read`, D386); everything
    else escaped by `_maths`."""
    kept: list[str] = []

    def aside(html: str) -> str:
        kept.append(html)
        return f"\x02{len(kept) - 1}\x03"

    def tip(m: re.Match[str]) -> str:
        if m.group(1) in read:
            return aside(f' <span class="chat-file">{escape(read[m.group(1)])}</span>')
        found = service.spark_tip(m.group(1))
        if found is None:
            return ""
        href = f"/p/{token}/tips?topic={found['topic']}#tip-{found['key']}"
        return aside(f' <a class="chat-tip" href="{escape(href)}">{escape(found["strength_label"])} ›</a>')

    text = text.replace("\x02", "").replace("\x03", "")  # the marks of what is set aside are ours alone
    text = _CODE.sub(lambda m: aside(f"<code>{escape(m.group(1))}</code>"), text)
    text = _TIP_MARK.sub(tip, text)
    html = "".join(
        f"<b>{_maths_inline(part)}</b>" if n % 2 else str(_maths_inline(part)) if part else ""
        for n, part in enumerate(_BOLD.split(text))
    )
    return re.sub(r"\x02(\d+)\x03", lambda m: kept[int(m.group(1))], html)


def _spark_block(block: Mapping[str, Any], token: str, read: Mapping[str, str]) -> str:
    if block["kind"] == "code":
        return f"<pre><code>{escape(block['text'])}</code></pre>"
    if block["kind"] == "p":
        return f"<p>{_spark_line(block['text'], token, read)}</p>".replace("\n", "<br>")
    items = "".join(f"<li>{_spark_line(x, token, read)}</li>" for x in block["items"])
    return f"<{block['kind']}>{items}</{block['kind']}>"


SPARK_BEAT = 0.07  # seconds between two drawings of an answer being written


def _spark_events(events: Iterator[dict], token: str, lang: str, read: Mapping[str, str]) -> Iterator[str]:
    """What the page is sent of Spark's answer (D374): its words already drawn, the paragraphs that changed
    since the last time, at most every `SPARK_BEAT`; and what it does, in the page's own terms. Each step is
    taken in the student's language: a stream's steps run on different threads, which do not share it."""
    said, drawn, last = "", list[str](), 0.0

    def event(kind: str, **what: Any) -> str:
        return f"data: {json.dumps({'kind': kind, **what}, ensure_ascii=False)}\n\n"

    def words(text: str) -> str:
        nonlocal drawn
        now = [_spark_block(b, token, read) for b in service.spark_blocks(text)]
        first = next((i for i, h in enumerate(now) if i >= len(drawn) or h != drawn[i]), len(now))
        drawn = now
        # A file's mark is of this message alone: the next one numbers its files again.
        if first == len(now):
            return ""
        return event("text", text=_FILE_MARK.sub("", said), **{"from": first}, html=now[first:])

    doing = {
        "quiz": "Writing the questions…",
        "flashcards": "Writing the flashcards…",
        "move_session": "Moving it…",
        "project": "Preparing its page…",
    }

    def step(got: dict) -> str:
        nonlocal said, last
        if "say" in got:
            said += got["say"]
            if time.monotonic() - last < SPARK_BEAT:
                return ""
            last = time.monotonic()
            return words(service.spark_settled(said))
        out = words(said) if said else ""  # all of it, before anything else or the end
        if "begun" in got:
            return out + event(
                "begun", words=service.translate(doing[got["begun"]]) if got["begun"] in doing else ""
            )
        if "quiz" in got:
            questions = [
                {
                    "plain": q["question"],
                    "question": _spark_line(q["question"], token),
                    "options": [_spark_line(o, token) for o in q["options"]],
                    "right": q["right"],
                    "why": _spark_line(q["why"], token),
                }
                for q in got["quiz"]
            ]
            return out + event("quiz", questions=questions)
        if "cards" in got:
            cards = [
                {
                    "front": _spark_line(f, token),
                    "back": _spark_line(b, token),
                    "plain_front": f,
                    "plain_back": b,
                }
                for f, b in got["cards"]
            ]
            return out + event("cards", course=got["course"], cards=cards)
        if "did" in got:
            return out + event("did", words=got["did"], undo=got["undo"], see=got.get("see"))
        if "failed" in got:
            return out + event("failed", words=got["failed"])
        if "open" in got:
            return out + event("open", **got["open"])
        if "tips" in got:
            rows = "".join(
                f'<li><b>{escape(t["advice"])}</b> <a class="chat-tip" '
                f'href="/p/{token}/tips?topic={t["topic"]}#tip-{t["key"]}">'
                f"{escape(t['strength_label'])} ›</a></li>"
                for t in got["tips"]
            )
            return out + event("tips", html=f"<ul>{rows}</ul>" if rows else "")
        return out + event("end", **got["end"])

    while True:
        with service.use(lang):
            got = next(events, None)
            out = step(got) if got is not None else ""
        if got is None:
            return
        if out:
            yield out


def _spans(text: str) -> Markup:
    html = _latex(str(Markup.escape(str(text))))
    drawn: list[str] = []

    def fraction(m: re.Match[str]) -> str:
        drawn.append(
            f'{_JOIN}<span class="mfrac"><span class="mnum">{_scripts(m.group(1))}</span>'
            f'<span class="mden">{_scripts(m.group(2))}</span></span>{_JOIN}'
        )
        return f"\x00{len(drawn) - 1}\x00"

    for _ in range(3):  # a fraction inside a fraction, inside a fraction at most
        html, found = _FRAC.subn(fraction, html)
        if not found:
            break
    html = _scripts(html)
    for _ in range(3):
        html = re.sub(r"\x00(\d+)\x00", lambda m: drawn[int(m.group(1))], html)
    # A prime stays on the line of what it marks: "(u/v)′" was broken before its prime.
    return Markup(re.sub(r"(?<=\S)(?=[′″‴])", _JOIN, html))


def _device(request: Request) -> str:
    """What a signed-in device is, from its browser's description, in a word a student
    recognises in the list of devices signed in (D94); nothing more is kept."""
    agent = request.headers.get("user-agent", "")
    for word in ("iPhone", "iPad", "Android", "Windows", "Mac", "Linux", "CrOS"):
        if word in agent:
            return {"Mac": "Mac", "CrOS": "Chromebook"}.get(word, word)
    return ""


def _same_origin(request: Request) -> bool:
    """Whether a POST comes from this site's own pages.

    Browsers say where a request comes from in `Sec-Fetch-Site`; "cross-site" and
    "same-site" (another app on a shared host domain) are refused. Origin cannot be
    used alone: under `Referrer-Policy: no-referrer` a browser sends `Origin: null`
    with the site's own forms (found in the browser run, AUDIT.md item 37). A client
    that sends neither header (curl, a test) is not a browser a page can abuse."""
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        return site in ("same-origin", "none")
    origin = request.headers.get("origin")
    if origin is None or origin == "null":
        return True
    return urlsplit(origin).netloc == request.headers.get("host", "")
