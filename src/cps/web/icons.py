"""
The app's icons (DECISIONS.md D139): Lucide's, drawn inline by the server.

The owner found the hand-drawn icons imprecise (2026-11-16: the ticks of Tasks against
their box, a Settings that read as a sun). Lucide is an open set (ISC licence, with a
part from Feather under MIT; `static/vendor/lucide/LICENSE`) drawn on one 24-unit grid
with one stroke width and round ends, so every icon in the app has the same weight.
Only the icons the app uses are shipped, copied unchanged from lucide-static 0.460.0.

Rejected: an icon font (a request and a flash of letters before it loads), a sprite
read by `<use href>` (one more request, and an icon missing until it arrives), the
whole set (1,500 files nobody asked for). Inline, an icon is part of the page and is
there without a script, under the Content-Security-Policy, offline and in print.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from markupsafe import Markup

from cps import service

from . import emblems

ICONS = Path(__file__).resolve().parent / "static" / "vendor" / "lucide"

# Each place's picture (D99) by the Lucide icon drawn on its tile (D139); since D403 those in `OWN_TILES`
# have a drawing of their own, and Lucide's is the study tips' alone.
ART: dict[str, str] = {
    # Under You (D99), and the explaining pages (D113, D116).
    "progress": "chart-column",
    "cards": "layers",
    "tasks": "list-checks",
    "focus": "timer",
    "tips": "lightbulb",
    "place": "map-pin",
    "spark": "sparkles",  # the first day on Today (D171)
    "science": "flask-conical",
    "garden": "sprout",
    "calendar": "calendar",
    "feedback": "message-square-heart",
    "connections": "link",  # D175
    "phone": "smartphone",  # the sessions in the phone's own calendar
    "rewards": "gift",  # D206
    # Settings' rows (D103).
    "week": "calendar-days",
    "key": "key-round",
    "bell": "bell",
    "palette": "palette",
    "shield": "shield-check",
    # The insights (D80).
    "pace": "gauge",
    "alarm": "alarm-clock",
    "target": "target",
    "daytime": "sun-moon",
    "crystal": "telescope",
    # Study tips' topics, the coach and the weekly note (D91, D65, D64).
    "group": "users-round",
    "cap": "graduation-cap",
    "brain": "brain",
    "trophy": "trophy",
    "repeat": "repeat",
    "hourglass": "hourglass",
    "moon": "moon",
    "coach": "message-circle-question",
    "letter": "mail",
    # What a diary session was, read from its title (D100).
    "paper": "file-text",
    "exercises": "pencil-line",
    "summary": "notebook-pen",
    "reading": "book-open-text",
    "lecture": "presentation",
    "project": "folder-kanban",
    "study": "book-marked",
}

# The crests' pictures (D189): each badge's own icon, as `service` lists them.
CRESTS: frozenset[str] = service.CREST_ICONS

# The focus page's sounds (D207), each with its icon as `service` lists them.
SOUNDS: frozenset[str] = frozenset(icon for _key, _name, icon in service.FOCUS_SOUNDS)

# The bars, the sidebar and the buttons.
PLACES: tuple[str, ...] = (
    "sun",
    "calendar",
    "timer",
    "layers",
    "list-checks",
    "sigma",  # Fill the gap (D307)
    "image",  # Figures (D308)
    "chart-column",
    "book-open",
    "users",
    "map-pin",
    "lightbulb",
    "circle-user",
    "settings",
    "share",  # at the head of You (D332)
    "plus",
    "arrow-up",  # a message sent to Spark (D374)
    "pause",
    "chevron-left",
    "chevron-right",
    "thumbs-up",
    "message-circle",
    "upload",
    "calendar-range",
    "calendar-cog",  # the week set before the plan (D414)
    "play",
    "circle-check",
    "graduation-cap",
    "globe",  # the front page's language (D193)
    "menu",  # the public pages' menu, and a first run's (D378)
    "trash-2",  # a to-do line's bin (D202)
    "grip-vertical",  # a to-do line's grip, to drag it
    "table",  # the to-do page's views
    "kanban",
    "layout-template",  # the to-do page's templates
    "lock",  # a reward still locked (D206)
    "smartphone",  # where a timetable is, and what to tap in its pictures (D333)
    "monitor",
    "clipboard-paste",
    "copy",
    "mouse-pointer-click",
    "pause",  # the focus page's sound, playing or not (D207)
    "music",
    "volume-2",
    "volume-x",
    "lamp-desk",  # a session's Studio (D416)
    "picture-in-picture-2",  # a session kept over the other apps (D358)
    "scan-face",  # a new plan saved with a face or a finger (D419)
    "minus",  # a course's file seen smaller (D422)
    # D403: `sparkles` is what AI writes, and nothing else.
    "dices",  # a round or an avatar by surprise
    "paintbrush",  # decorating the map
    "send",  # a comet left in a friend's sky
    "zap",  # the points of a review
    # The tips' stories (D404): instead of this, that.
    "x",
    "heart",  # D409: on a comment
    "check",
)

_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_INNER = re.compile(r"<svg\b[^>]*>(.*)</svg>", re.S)


@functools.cache
def _drawing(name: str) -> str:
    """The inside of one shipped icon: its paths, circles and rects, as Lucide wrote them."""
    if not _NAME.fullmatch(name):
        raise ValueError(f"not an icon name: {name!r}")
    found = _INNER.search((ICONS / f"{name}.svg").read_text(encoding="utf-8"))
    if found is None:
        raise ValueError(f"not an SVG: {name}")
    return re.sub(r"\s*\n\s*", "", re.sub(r"<!--.*?-->", "", found.group(1), flags=re.S)).strip()


def icon(name: str, cls: str = "") -> Markup:
    """One icon, inline. Decoration: hidden from screen readers, the words beside it say
    the same. Stroked in the text's colour, 2 units wide on Lucide's 24-unit grid."""
    css = f' class="{cls}"' if cls else ""
    return Markup(
        f'<svg{css} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        f"{_drawing(name)}</svg>"
    )


# D174: each kind of a course's materials, as the page it came from says it.
MATERIAL: dict[str, str] = {
    "file": "file-text",
    "folder": "folder",
    "page": "book-open-text",
    "link": "link",
    "quiz": "list-checks",
}


# How a day was, as its weather, and each part of it (D405): the templates ask for them by these names.
DAY_SKY: dict[int, str] = {1: "cloud-rain", 2: "cloud", 3: "cloud-sun", 4: "sun"}
DAY_SIGNS: dict[str, str] = {
    "sleep": "moon",
    "focus": "timer",
    "classes": "graduation-cap",
    "sport": "dumbbell",
    "people": "users",
    "screens": "smartphone",
}


def shipped() -> set[str]:
    """Every icon the app may draw."""
    days = {*DAY_SKY.values(), *DAY_SIGNS.values()}
    return set(ART.values()) | set(CRESTS) | set(PLACES) | set(MATERIAL.values()) | set(SOUNDS) | days


# D403: the app's own places, each with an icon of its own on Lucide's grid: a line, one plane of glass, and
# one lit star, always one. What one does (close, add, share) stays Lucide's. (plane, line, the star's middle
# and its size)
OWN: dict[str, tuple[str, str, tuple[float, float, float]]] = {
    "map": (
        "M5 17 9 9.5 14.5 13 19 6V17.5A2 2 0 0 1 17 19.5H7A2 2 0 0 1 5 17.5Z",
        "M5.8 15.5 8.3 11M10.5 10.5 13 12M15.5 11.5 17.7 8M3.4 17A1.6 1.6 0 1 1 6.6 17"
        "A1.6 1.6 0 1 1 3.4 17ZM7.4 9.5A1.6 1.6 0 1 1 10.6 9.5A1.6 1.6 0 1 1 7.4 9.5ZM12.9 13"
        "A1.6 1.6 0 1 1 16.1 13A1.6 1.6 0 1 1 12.9 13Z",
        (19, 5.6, 3.6),
    ),
    "league": (
        "M6.5 12.8A5 5 0 1 1 16.5 12.8A5 5 0 1 1 6.5 12.8Z",
        "M6.5 12.8A5 5 0 1 1 16.5 12.8A5 5 0 1 1 6.5 12.8ZM6.9 13.7"
        "C4 15.6 2.4 17.4 2.9 18.2 3.8 19.7 9.2 17.9 14.6 14.7S23.6 7.7 22.7 6.2"
        "C22.2 5.4 19.7 5.7 16.3 7",
        (18.6, 17.6, 2.7),
    ),
    "badges": (
        "M5.6 10A6.4 6.4 0 1 1 18.4 10A6.4 6.4 0 1 1 5.6 10Z",
        "M5.6 10A6.4 6.4 0 1 1 18.4 10A6.4 6.4 0 1 1 5.6 10ZM4.3 14.8A9.6 9.6 0 0 0 6.3 17.5"
        "M17.7 17.5A9.6 9.6 0 0 0 19.7 14.8M8.3 19.3A0.9 0.9 0 1 1 10.1 19.3A0.9 0.9 0 1 1 8.3 19.3Z"
        "M11.1 19.9A0.9 0.9 0 1 1 12.9 19.9A0.9 0.9 0 1 1 11.1 19.9ZM13.9 19.3"
        "A0.9 0.9 0 1 1 15.7 19.3A0.9 0.9 0 1 1 13.9 19.3Z",
        (12, 10, 3.6),
    ),
    "rewards": (
        "M5 11H19V18A2 2 0 0 1 17 20H7A2 2 0 0 1 5 18Z",
        "M5 11.3V18A2 2 0 0 0 7 20H17A2 2 0 0 0 19 18V11.3M4.8 8H19.2A1 1 0 0 1 20.2 9V10.3"
        "A1 1 0 0 1 19.2 11.3H4.8A1 1 0 0 1 3.8 10.3V9A1 1 0 0 1 4.8 8ZM12 8V20",
        (12, 4.4, 3.4),
    ),
    "cards": (
        "M6.4 7.5H12.6A2.4 2.4 0 0 1 15 9.9V18.1A2.4 2.4 0 0 1 12.6 20.5H6.4A2.4 2.4 0 0 1 4 18.1"
        "V9.9A2.4 2.4 0 0 1 6.4 7.5Z",
        "M6.4 7.5H12.6A2.4 2.4 0 0 1 15 9.9V18.1A2.4 2.4 0 0 1 12.6 20.5H6.4A2.4 2.4 0 0 1 4 18.1"
        "V9.9A2.4 2.4 0 0 1 6.4 7.5ZM8.7 4.9 9 4.3A2.2 2.2 0 0 1 11.8 3.1L18.6 5.3"
        "A2.2 2.2 0 0 1 20 8L17.9 15.4",
        (9.5, 14, 3.4),
    ),
    "story": (
        "M12 6.8C10 5 7 4.5 3.8 4.8V17.8C7 17.5 10 18 12 19.8Z",
        "M12 6.8C10 5 7 4.5 3.8 4.8V17.8C7 17.5 10 18 12 19.8 14 18 17 17.5 20.2 17.8V4.8"
        "C17 4.5 14 5 12 6.8ZV19.8",
        (16.2, 11, 2.7),
    ),
    "trends": (
        "M7.5 15.6C10.5 15.2 11 10.2 13.5 9.8S16.5 8 17.3 7.2V19.5H7.5Z",
        "M4 4.5V17A2.5 2.5 0 0 0 6.5 19.5H20M7.5 15.6C10.5 15.2 11 10.2 13.5 9.8 15 9.5 16 8.5 16.8 7.6",
        (18.6, 5.4, 3.4),
    ),
    "activities": (
        "M3.5 12A8.5 8.5 0 1 1 20.5 12A8.5 8.5 0 1 1 3.5 12Z",
        "M3.5 12.5H7L9.6 6.5 13.2 17.5 15.3 12.5H16",
        (19, 12.5, 3),
    ),
    "days": (
        "M12 4.2A7.8 7.8 0 0 1 12 19.8Z",
        "M4.2 12A7.8 7.8 0 1 1 19.8 12A7.8 7.8 0 1 1 4.2 12ZM12 4.2V19.8",
        (8, 11.6, 2.5),
    ),
    "methods": (
        "M4 12A8 8 0 1 1 20 12A8 8 0 1 1 4 12Z",
        "M14.6 4.5A8 8 0 0 1 19.6 14.4M17.7 17.6A8 8 0 0 1 6 17.3M4.3 14.2A8 8 0 0 1 9.4 4.5M12 8.5"
        "V12L14.4 13.6",
        (12, 4, 2.9),
    ),
    "tips": (
        "M12 3.5A6.3 6.3 0 0 0 8.1 14.7C8.8 15.3 9.1 16 9.1 17H14.9C14.9 16 15.2 15.3 15.9 14.7"
        "A6.3 6.3 0 0 0 12 3.5Z",
        "M12 3.5A6.3 6.3 0 0 0 8.1 14.7C8.8 15.3 9.1 16 9.1 17H14.9C14.9 16 15.2 15.3 15.9 14.7"
        "A6.3 6.3 0 0 0 12 3.5ZM10 20.3H14",
        (12, 9.8, 3.1),
    ),
    "focus": (
        "M5.4 12A6.6 6.6 0 1 1 18.6 12A6.6 6.6 0 1 1 5.4 12Z",
        "M5.4 12A6.6 6.6 0 1 1 18.6 12A6.6 6.6 0 1 1 5.4 12ZM12 2.8V6.6M12 17.4V21.2M2.8 12H6.6M17.4 12H21.2",
        (12, 12, 3.3),
    ),
    "todo": (
        "M6.6 3.4H17.4A3.4 3.4 0 0 1 17.4 12H6.6A3.4 3.4 0 0 1 6.6 3.4Z",
        "M4.4 7.8 6.4 9.8 10 5.6M13.4 7.8H20.4M13.4 16.6H18.4",
        (7.2, 16.6, 3.4),
    ),
    "spark": (
        "M12 7C15.6 7 19 9.9 19 14A7 7 0 0 1 5 14C5 9.9 8.4 7 12 7Z",
        "M12 7C15.6 7 19 9.9 19 14A7 7 0 0 1 5 14C5 9.9 8.4 7 12 7ZM9.5 13.2V14.4M14.5 13.2V14.4",
        (12, 3.9, 3),
    ),
    "week": (
        "M4 8.5A3 3 0 0 1 7 5.5H17A3 3 0 0 1 20 8.5V10.2H4Z",
        "M7 5.5H17A3 3 0 0 1 20 8.5V17A3 3 0 0 1 17 20H7A3 3 0 0 1 4 17V8.5A3 3 0 0 1 7 5.5ZM4 10.2"
        "H20M8.5 3.5V7M15.5 3.5V7",
        (15.2, 15, 2.9),
    ),
    "exams": (
        "M6.5 3.5H14V8H18.5V18.5A2 2 0 0 1 16.5 20.5H6.5A2 2 0 0 1 4.5 18.5V5.5A2 2 0 0 1 6.5 3.5Z",
        "M18.5 11V8L14 3.5H6.5A2 2 0 0 0 4.5 5.5V18.5A2 2 0 0 0 6.5 20.5H12M14 3.5V6.5"
        "A1.5 1.5 0 0 0 15.5 8H18.5M8 12H12M8 15.5H11",
        (16.8, 16.6, 3.5),
    ),
    "account": (
        "M3.5 15.6A4.8 4.8 0 1 1 13.1 15.6A4.8 4.8 0 1 1 3.5 15.6Z",
        "M3.5 15.6A4.8 4.8 0 1 1 13.1 15.6A4.8 4.8 0 1 1 3.5 15.6ZM11.8 12.2 19.7 4.3M16.2 7.8 18.9 10.5",
        (8.3, 15.6, 2.5),
    ),
    "reminders": (
        "M6 16.3V11A6 6 0 0 1 18 11V16.3L19.5 17.8H4.5Z",
        "M14.7 5.6A6 6 0 0 0 6 11V16.3L4.5 17.8H19.5L18 16.3V12M10 20.6H14",
        (18.4, 6.2, 3.2),
    ),
    "look": (
        "M12 3.5C15.6 7.5 18.2 10.7 18.2 14.2A6.2 6.2 0 0 1 5.8 14.2C5.8 10.7 8.4 7.5 12 3.5Z",
        "M12 3.5C15.6 7.5 18.2 10.7 18.2 14.2A6.2 6.2 0 0 1 5.8 14.2C5.8 10.7 8.4 7.5 12 3.5Z",
        (11.2, 14.4, 2.9),
    ),
    "data": (
        "M12 3.5 19 6V11.5C19 16 16 19 12 20.5 8 19 5 16 5 11.5V6Z",
        "M12 3.5 19 6V11.5C19 16 16 19 12 20.5 8 19 5 16 5 11.5V6Z",
        (12, 11.8, 3.6),
    ),
    "links": (
        "M2.9 16A3.6 3.6 0 1 1 10.1 16A3.6 3.6 0 1 1 2.9 16ZM13.9 8A3.6 3.6 0 1 1 21.1 8"
        "A3.6 3.6 0 1 1 13.9 8Z",
        "M2.9 16A3.6 3.6 0 1 1 10.1 16A3.6 3.6 0 1 1 2.9 16ZM13.9 8A3.6 3.6 0 1 1 21.1 8"
        "A3.6 3.6 0 1 1 13.9 8ZM9.4 13.9 10.3 13.2M13.7 10.8 14.6 10.1",
        (12, 12, 2.6),
    ),
    "hq": (  # the headquarters (D410): a base's flag, and the star it is there to reach
        "M5.5 4.2H18.6L15.8 8.4 18.6 12.6H5.5Z",
        "M5.5 2.8V21M5.5 4.2H18.6L15.8 8.4 18.6 12.6H5.5M3 21H11",
        (18, 18.4, 3.9),
    ),
}

# The tiles (`ART`) that stand for one of those places.
OWN_TILES: dict[str, str] = {
    "progress": "trends",
    "cards": "cards",
    "tasks": "todo",
    "focus": "focus",
    "tips": "tips",
    "spark": "spark",
    "calendar": "week",
    "connections": "links",
    "rewards": "rewards",
    "week": "week",
    "paper": "exams",
    "key": "account",
    "bell": "reminders",
    "palette": "look",
    "shield": "data",
    "daytime": "days",
}


@functools.cache
def place(name: str) -> Markup:
    """A place's own icon (D403). Said by the words beside it, so it is hidden from a screen reader."""
    plane, line, (x, y, r) = OWN[name]
    return Markup(
        f'<svg class="place-icon" viewBox="0 0 24 24" aria-hidden="true"><path class="ic-plane" d="{plane}"/>'
        f'<path class="ic-line" d="{line}"/><path class="ic-star" d="{emblems.star(r, x, y)}"/></svg>'
    )


def tile(name: str) -> Markup:
    """What a tile (`ART`) draws: the place's own icon where it has one, else Lucide's."""
    return place(OWN_TILES[name]) if name in OWN_TILES else icon(ART[name])
