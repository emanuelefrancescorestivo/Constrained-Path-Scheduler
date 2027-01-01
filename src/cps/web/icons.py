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

# Each place's picture (D99) by the Lucide icon drawn on its tile (D139).
ART: dict[str, str] = {
    # Under You (D99), and the explaining pages (D113, D116).
    "progress": "chart-column",
    "cards": "layers",
    "tasks": "list-checks",
    "focus": "timer",
    "tips": "lightbulb",
    "place": "map-pin",
    "spark": "sparkles",  # the first day on Today (D171)  # D169: the study map's row on Focus
    "science": "flask-conical",
    "garden": "sprout",
    "calendar": "calendar",
    "feedback": "message-square-heart",
    "connections": "link",  # D175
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
    "picture-in-picture-2",  # a session kept over the other apps (D358)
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


def shipped() -> set[str]:
    """Every icon the app may draw."""
    return set(ART.values()) | set(CRESTS) | set(PLACES) | set(MATERIAL.values()) | set(SOUNDS)


# D403: the app's own places, each with an icon of its own on Lucide's grid: a line, one plane of glass, and
# one lit star, always one. (plane, line, the star's middle and its size)
OWN: dict[str, tuple[str, str, tuple[float, float, float]]] = {
    "story": (
        "M12 6.8C10 5 7 4.5 3.8 4.8V17.8C7 17.5 10 18 12 19.8Z",
        "M12 6.8C10 5 7 4.5 3.8 4.8V17.8C7 17.5 10 18 12 19.8 14 18 17 17.5 20.2 17.8V4.8"
        "C17 4.5 14 5 12 6.8ZV19.8",
        (16.2, 11, 2.7),
    ),
    "rewards": (
        "M5 11H19V18A2 2 0 0 1 17 20H7A2 2 0 0 1 5 18Z",
        "M5 11.3V18A2 2 0 0 0 7 20H17A2 2 0 0 0 19 18V11.3M4.8 8H19.2A1 1 0 0 1 20.2 9V10.3"
        "A1 1 0 0 1 19.2 11.3H4.8A1 1 0 0 1 3.8 10.3V9A1 1 0 0 1 4.8 8ZM12 8V20",
        (12, 4.4, 3.4),
    ),
    "cards": (
        "M6.4 7.5H12.6A2.4 2.4 0 0 1 15 9.9V18.1A2.4 2.4 0 0 1 12.6 20.5H6.4A2.4 2.4 0 0 1 4 18.1V9.9"
        "A2.4 2.4 0 0 1 6.4 7.5Z",
        "M6.4 7.5H12.6A2.4 2.4 0 0 1 15 9.9V18.1A2.4 2.4 0 0 1 12.6 20.5H6.4A2.4 2.4 0 0 1 4 18.1V9.9"
        "A2.4 2.4 0 0 1 6.4 7.5ZM8.7 4.9 9 4.3A2.2 2.2 0 0 1 11.8 3.1L18.6 5.3A2.2 2.2 0 0 1 20 8L17.9 15.4",
        (9.5, 14, 3.4),
    ),
}


@functools.cache
def place(name: str) -> Markup:
    """A place's own icon (D403). Said by the words beside it, so it is hidden from a screen reader."""
    plane, line, (x, y, r) = OWN[name]
    return Markup(
        f'<svg class="place-icon" viewBox="0 0 24 24" aria-hidden="true"><path class="ic-plane" d="{plane}"/>'
        f'<path class="ic-line" d="{line}"/><path class="ic-star" d="{emblems.star(r, x, y)}"/></svg>'
    )
