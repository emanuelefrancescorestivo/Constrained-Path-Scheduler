"""
The app's icon (DECISIONS.md D74): the week as a ring of seven days, Monday at the
top and the days going clockwise. The days before today are filled, today ends in
a gold light, the days to come are faint.

A plan's pages show it live, in the top bar and in the browser's tab: today's
weekday, in the colours of the sky at that moment (`sky.py`, D76), a pale tile in
light mode and a deep one in dark mode, and `ui.js` swaps it as the day goes on. A
colour chosen for the app, or drawn at this opening (D338), is the icon's too (D339).
What a phone keeps on its home screen does not change by itself once installed, so
the files in static/icons/ are this drawing made once, on a Friday: white for light
mode, graphite for dark, and one of each side in each colour. `python -c "from cps.web
import icon; icon.main()"` writes the SVGs there; `benchmarks/app_icons.mjs` has a
browser make the PNGs (`pictures`).

Drawn with SVG attributes only: an SVG shown as an image runs no script and loads
nothing. The one style element is in the drawings that hold both modes (icon.svg,
and a live icon for a plan that follows the device), which picks the light or the
dark drawing by the device's mode.
"""

from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from . import sky

DAYS = range(1, 8)  # Monday 1 ... Sunday 7, as `date.isoweekday()`
STATIC_DAY = 5  # the installed icon is a Friday: four days done, today, two to come
CORNER = 114.5  # the rounded tile's radius on 512, Apple's 22.37 %


@dataclass(frozen=True)
class Look:
    top: str  # the tile, from its top
    bottom: str  # to its bottom
    glow: str  # a soft light in the tile's upper left
    glow_strength: float
    ring: tuple[tuple[float, str], ...]  # the days' colours, Monday (0) to Sunday (1)
    faint: str  # the days to come
    faint_strength: float
    shadow: str  # under the days
    shadow_strength: float


NIGHT_RING = ((0.0, "#4f7bff"), (0.45, "#8e6bff"), (0.78, "#ff7fa8"), (1.0, "#ffc451"))

# The installed icon's two looks; the live ones are made from the sky (`sky_look`).
LOOKS = {
    "light": Look("#ffffff", "#eceef6", "#ffffff", 0.0, NIGHT_RING, "#1d2550", 0.12, "#2a2a60", 0.22),
    "dark": Look("#2c2c30", "#0b0b0d", "#ffffff", 0.12,
                 ((0.0, "#b4b4bc"), (0.6, "#f2f2f5"), (1.0, "#ffe39a")),
                 "#ffffff", 0.12, "#000000", 0.45),
}  # fmt: skip

# D339: the icon in the colour chosen for the app: by day a tile of that colour with white days, by night
# a deep one whose days go from the accent to the text in it, as style.css has both in the dark. Each: the
# tile's top and bottom by day, then the accent and that text by night.
COLOURS = {
    "orange": ("#ff8a54", "#cc420c", "#ff7237", "#ffaf8c"),
    "blue": ("#5ba7ff", "#006ae0", "#5b9eff", "#9dc5ff"),
    "teal": ("#2fb3a4", "#0f766e", "#2dd4bf", "#5eead4"),
    "green": ("#43b869", "#15803d", "#4ade80", "#86efac"),
    "amber": ("#e99e26", "#ad6205", "#f5b544", "#f7c873"),
    "rose": ("#f26ba2", "#be185d", "#f474b7", "#f9acd6"),
    "violet": ("#a486fa", "#6a2be0", "#af93fa", "#ccbdfd"),
    "lime": ("#a0c428", "#567207", "#a0d01c", "#ade11f"),
    "azure": ("#4fc3ec", "#0a7299", "#48c6f3", "#81d8f7"),
    "indigo": ("#908efb", "#413fd1", "#a2a7fd", "#c3c6fd"),
    "fuchsia": ("#dd70e6", "#96189f", "#f28df9", "#f6b4fb"),
    "ink": ("#6c6c77", "#2a2a30", "#cacad4", "#e8e8ee"),
}

CENTRE, RADIUS, WIDTH = 256, 150, 50
SLOT = 360 / 7
GAP = 13  # degrees cut from each end of a day's slot; the round caps take most of it back


def _colour(ring: tuple[tuple[float, str], ...], t: float) -> str:
    """The colour at `t` along the ring's stops."""
    for (t0, c0), (t1, c1) in pairwise(ring):
        if t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            a = [int(c0[i : i + 2], 16) for i in (1, 3, 5)]
            b = [int(c1[i : i + 2], 16) for i in (1, 3, 5)]
            return "#" + "".join(f"{round(x + (y - x) * u):02x}" for x, y in zip(a, b, strict=True))
    return ring[-1][1]


def _point(degrees: float) -> tuple[float, float]:
    a = math.radians(degrees)
    return CENTRE + RADIUS * math.cos(a), CENTRE + RADIUS * math.sin(a)


def _drawing(day: int, look: Look, rounded: bool, ids: str) -> tuple[str, str]:
    """The defs and the body of one drawing; `ids` keeps two drawings in one file apart."""
    rx = f' rx="{CORNER}"' if rounded else ""
    defs = (
        f'<linearGradient id="{ids}bg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{look.top}"/>'
        f'<stop offset="1" stop-color="{look.bottom}"/></linearGradient>'
        f'<radialGradient id="{ids}hl" cx=".3" cy=".08" r=".75">'
        f'<stop offset="0" stop-color="{look.glow}" stop-opacity="{look.glow_strength}"/>'
        f'<stop offset="1" stop-color="{look.glow}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="{ids}gold" cx=".38" cy=".32" r=".75"><stop offset="0" stop-color="#fff6d6"/>'
        f'<stop offset=".45" stop-color="#ffd25c"/><stop offset="1" stop-color="#ff9d1c"/></radialGradient>'
        f'<radialGradient id="{ids}halo"><stop offset="0" stop-color="#ffc94a" stop-opacity=".75"/>'
        f'<stop offset=".45" stop-color="#ffb02e" stop-opacity=".28"/>'
        f'<stop offset="1" stop-color="#ff9d1c" stop-opacity="0"/></radialGradient>'
        f'<filter id="{ids}sh" x="-30%" y="-30%" width="160%" height="170%">'
        f'<feDropShadow dx="0" dy="10" stdDeviation="{12 if look.shadow_strength < 0.3 else 14}" '
        f'flood-color="{look.shadow}" flood-opacity="{look.shadow_strength}"/></filter>'
    )
    days = []
    for i in range(7):
        start = -90 + SLOT * i + GAP
        (x0, y0), (x1, y1) = _point(start), _point(start + SLOT - 2 * GAP)
        arc = f"M{x0:.1f} {y0:.1f}A{RADIUS} {RADIUS} 0 0 1 {x1:.1f} {y1:.1f}"
        if i < day:
            days.append(f'<path d="{arc}" stroke="{_colour(look.ring, i / 6)}"/>')
        else:
            days.append(f'<path d="{arc}" stroke="{look.faint}" stroke-opacity="{look.faint_strength}"/>')
    hx, hy = _point(-90 + SLOT * (day - 1) + SLOT - GAP)
    halo = 2.3 if look.glow_strength else 1.9  # less halo on the white tile, where it reads as a smudge
    body = (
        f'<rect width="512" height="512"{rx} fill="url(#{ids}bg)"/>'
        f'<rect width="512" height="512"{rx} fill="url(#{ids}hl)"/>'
        f'<g filter="url(#{ids}sh)" fill="none" stroke-width="{WIDTH}" stroke-linecap="round">'
        f"{''.join(days)}</g>"
        f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="{27 * halo:.1f}" fill="url(#{ids}halo)"/>'
        f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="27" fill="url(#{ids}gold)"/>'
        f'<circle cx="{hx - 8.1:.1f}" cy="{hy - 8.6:.1f}" r="8.6" fill="#fff" opacity=".85"/>'
    )
    return defs, body


def _hex(rgb: tuple[float, ...]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def _toned(rgb: tuple[int, int, int], lightness: float, saturation: float) -> str:
    """A sky light's hue, at the lightness and saturation a ring needs to stand out."""
    hue, _, _ = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return _hex(tuple(c * 255 for c in colorsys.hls_to_rgb(hue, lightness, saturation)))


def _mixed(a: tuple[int, int, int], b: tuple[int, int, int], u: float) -> str:
    return _hex(tuple(x + (y - x) * u for x, y in zip(a, b, strict=True)))


def sky_look(step: int, mode: str) -> Look:
    """The live icon's look at a moment of the sky (`sky.STEPS`), in "light" or
    "dark" mode: the tile is the sky itself, pale or deep; the days take the sky's
    four lights, made strong enough to read at the size of a tab."""
    base, first, second, third, fourth = sky.colours(step, mode)
    if mode == "light":
        lightness, saturation = 0.56, 0.78
        top, bottom = _toned(first, 0.88, 0.8), _toned(third, 0.76, 0.72)
        glow, glow_strength = "#ffffff", 0.35
        faint, faint_strength, shadow, shadow_strength = "#1d2550", 0.13, "#2a2a60", 0.22
    else:
        lightness, saturation = 0.68, 0.85
        top, bottom = _toned(first, 0.34, 0.62), _mixed(base, (0, 0, 0), 0.2)
        glow, glow_strength = _hex(second), 0.35
        faint, faint_strength, shadow, shadow_strength = "#ffffff", 0.15, "#000000", 0.45
    ring = (
        (0.0, _toned(first, lightness, saturation)),
        (0.45, _toned(second, lightness, saturation)),
        (0.8, _toned(fourth, lightness, saturation)),
        (1.0, "#ffc451"),
    )
    return Look(top, bottom, glow, glow_strength, ring, faint, faint_strength, shadow, shadow_strength)


def colour_look(colour: str, mode: str) -> Look:
    """The icon in one of the app's colours (D339), in "light" or "dark" mode."""
    if colour not in COLOURS or mode not in LOOKS:
        raise ValueError(f"no icon in {colour!r} for {mode!r}")
    top, bottom, accent, ink = COLOURS[colour]
    if mode == "light":
        white = ((0.0, "#ffffff"), (1.0, "#ffffff"))
        return Look(top, bottom, "#ffffff", 0.3, white, "#ffffff", 0.34, _deep(bottom, 0.6), 0.4)
    ring = ((0.0, accent), (1.0, ink))
    return Look(_deep(accent, 0.62), _deep(accent, 0.92), accent, 0.2, ring, "#ffffff", 0.15, "#000000", 0.45)


def _deep(colour: str, u: float) -> str:
    """A colour `u` of the way to black."""
    return _hex(tuple(int(colour[i : i + 2], 16) * (1 - u) for i in (1, 3, 5)))


def _check(day: int, look: str) -> Look:
    if day not in DAYS:
        raise ValueError(f"a day of the week is 1 to 7, not {day!r}")
    if look not in LOOKS:
        raise ValueError(f"no look named {look!r}")
    return LOOKS[look]


def week(day: int, look: str, *, rounded: bool = True, colour: str = "") -> str:
    """The icon for a day (1 Monday ... 7 Sunday) in a look, "light" or "dark": white and
    graphite, or in one of the app's colours (D339). `rounded` draws the tile's corners (a tab,
    the top bar); a phone's home screen cuts its own, so the icons it is given are square."""
    drawn = _check(day, look)
    defs, body = _drawing(day, colour_look(colour, look) if colour else drawn, rounded, "k")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" '
        f'aria-label="{_label(day)}"><defs>{defs}</defs>{body}</svg>\n'
    )


def _label(day: int) -> str:
    return f"The week as a ring of seven days, day {day} lit"


def live(day: int, shade: int | str | tuple[int | str, ...], mode: str) -> str:
    """The icon a plan's pages show: today (1 Monday ... 7 Sunday) at a moment of the
    sky, or in one of the app's colours (D339), for "light" or "dark" mode, or "auto":
    both, the device's mode choosing, each in its own shade where there are two."""
    if day not in DAYS:
        raise ValueError(f"a day of the week is 1 to 7, not {day!r}")
    shades = shade if isinstance(shade, tuple) else (shade, shade)
    if len(shades) != 2:
        raise ValueError(f"a shade by day and one by night, not {shade!r}")

    def look(side: str) -> Look:
        its = shades[side == "dark"]
        return colour_look(its, side) if isinstance(its, str) else sky_look(its, side)

    if mode == "auto":
        return _both(day, look("light"), look("dark"))
    defs, body = _drawing(day, look(mode), True, "k")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" '
        f'aria-label="{_label(day)}"><defs>{defs}</defs>{body}</svg>\n'
    )


def switching() -> str:
    """icon.svg: the installed icon's drawing, white in light mode and graphite in
    dark mode (where an SVG icon is used: a tab, the home page's top bar)."""
    return _both(STATIC_DAY, LOOKS["light"], LOOKS["dark"])


def _both(day: int, light_look: Look, dark_look: Look) -> str:
    """One file with a light and a dark drawing, the device's mode showing one."""
    light_defs, light = _drawing(day, light_look, True, "l")
    dark_defs, dark = _drawing(day, dark_look, True, "d")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" '
        f'aria-label="{_label(day)}">'
        "<style>.dark{display:none}"
        "@media (prefers-color-scheme: dark){.light{display:none}.dark{display:inline}}</style>"
        f'<defs>{light_defs}{dark_defs}</defs><g class="light">{light}</g><g class="dark">{dark}</g></svg>\n'
    )


def tail(colour: str, dark: bool) -> str:
    """What an installed icon's file is called by after its size: nothing for the white one, "-dark" for
    the graphite one, "-rose" and "-rose-dark" for a colour's two (D339). `pwa.js` says the same."""
    return (f"-{colour}" if colour else "") + ("-dark" if dark else "")


def pictures() -> dict[str, tuple[int, str]]:
    """The installed icons: each PNG's name in static/icons, its side in pixels and the drawing it is
    made from. An iPhone takes `apple-touch-icon`, Android and a computer the manifest's three."""
    made = {}
    for colour in ("", *COLOURS):
        for look in LOOKS:
            end = f"{tail(colour, look == 'dark')}.png"
            square = week(STATIC_DAY, look, rounded=False, colour=colour)
            whole = week(STATIC_DAY, look, colour=colour)
            made[f"apple-touch-icon{end}"] = (180, square)
            made[f"maskable-512{end}"] = (512, square)
            made[f"icon-192{end}"] = (192, whole)
            made[f"icon-512{end}"] = (512, whole)
    return made


# The SVG files in static/icons/ this module writes; the PNGs are `pictures`.
STATIC = {
    "icon.svg": switching,
    "maskable.svg": lambda: week(STATIC_DAY, "light", rounded=False),
}


def main(folder: Path | None = None) -> None:
    """Write the static SVGs (into static/icons/ unless told otherwise)."""
    folder = folder or Path(__file__).parent / "static" / "icons"
    for name, draw in STATIC.items():
        (folder / name).write_text(draw(), encoding="utf-8")
