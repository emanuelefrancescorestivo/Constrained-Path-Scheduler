"""The five leagues as bodies of the sky (DECISIONS.md D403): a ringed planet for bronze, the Moon for silver, the
Sun for gold, a comet for ice and the northern lights for aurora; and the eight decorations of the map (D231). Each
is a file of its own, drawn here and kept in src/cps/web/static/league/ and decor/: a page shows the same one many
times, and a phone keeps it.

A body has its own colours in every look, as the sky does; its light comes from the upper left, as the glass's.
What is not reached yet is its outline, in `web/emblems.py`, in the colour of the words beside it.

    python benchmarks/emblems.py            # writes them; run when a drawing here changes
"""

from __future__ import annotations

import math
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static"


def polar(r: float, degrees: float, x: float = 60, y: float = 60) -> tuple[float, float]:
    turn = math.radians(degrees)
    return x + r * math.cos(turn), y + r * math.sin(turn)


def n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".").replace("-0.", "-.").removeprefix("0") or "0"


def at(point: tuple[float, float]) -> str:
    return f"{n(point[0])} {n(point[1])}"


def arc(r: float, start: float, sweep: float, x: float = 60, y: float = 60) -> str:
    return f"M{at(polar(r, start, x, y))}A{n(r)} {n(r)} 0 0 1 {at(polar(r, start + sweep, x, y))}"


def stops(*pairs: tuple[float, str] | tuple[float, str, float]) -> str:
    return "".join(
        f'<stop offset="{n(p[0])}" stop-color="{p[1]}"'
        + (f' stop-opacity="{n(p[2])}"' if len(p) > 2 else "")
        + "/>"
        for p in pairs
    )


def bronze() -> str:
    """A planet with its rings, one half of them behind it, and a small moon."""
    bands = (
        (58, 3.2, "#7a3d18", 0.34),
        (66, 5, "#ffd9b0", 0.32),
        (74, 2.4, "#6b3414", 0.36),
        (81, 4.4, "#ffcf9f", 0.2),
        (50, 2, "#6b3414", 0.2),
        (88, 2.6, "#5e2c10", 0.34),
    )
    clouds = "".join(
        f'<path d="M30 {y}C44 {y - 7} 74 {y - 15} 92 {y - 18}" stroke="{c}" stroke-width="{w}" opacity="{o}"/>'
        for y, w, c, o in bands
    )
    body = stops((0, "#ffeeda"), (0.28, "#eeb27c"), (0.62, "#b8683a"), (1, "#582a12"))
    ring = stops((0, "#8b4b26"), (0.3, "#ffd8ae"), (0.62, "#c77f4b"), (1, "#ffe6c9"))
    return f"""<defs><radialGradient id="a" cx=".34" cy=".28" r=".82">{body}</radialGradient>
<linearGradient id="r" x1="0" y1=".8" x2="1" y2=".1">{ring}</linearGradient>
<clipPath id="c"><circle cx="60" cy="62" r="26"/></clipPath><clipPath id="b"><path d="M0 0H120V47L0 92Z"/></clipPath></defs>
<g clip-path="url(#b)" fill="none" stroke="url(#r)" transform="rotate(-23 60 62)" opacity=".62">
<ellipse cx="60" cy="62" rx="49" ry="12.6" stroke-width="4"/><ellipse cx="60" cy="62" rx="41.6" ry="10" stroke-width="1.2"/></g>
<circle cx="60" cy="62" r="26" fill="url(#a)"/><g clip-path="url(#c)" fill="none" stroke-linecap="round">{clouds}
<ellipse cx="60" cy="62" rx="45" ry="11.4" transform="rotate(-23 60 62) translate(0 -4.6)" stroke="#3d1b09"
 stroke-width="4.4" opacity=".3"/></g>
<ellipse cx="49" cy="48" rx="8.6" ry="4.6" transform="rotate(-36 49 48)" fill="#fff" opacity=".5"/>
<g transform="rotate(-23 60 62)" fill="none" stroke="url(#r)"><path d="M11 62A49 12.6 0 0 0 109 62" stroke-width="4.2"
 stroke-linecap="round"/><path d="M18.4 62A41.6 10 0 0 0 101.6 62" stroke-width="1.3"/></g>
<circle cx="97" cy="30" r="4.4" fill="url(#a)"/>"""


def silver() -> str:
    """The Moon: its seas, and craters lit on the side away from the light, as hollows are."""
    craters = (
        (47, 45, 5.4),
        (70, 38, 3.4),
        (76, 56, 6.6),
        (54, 66, 4),
        (66, 76, 5),
        (41, 61, 2.6),
        (60, 51, 2),
        (83, 70, 2.8),
        (49, 79, 2.6),
        (61, 33, 1.8),
        (36, 50, 1.5),
        (69, 65, 1.6),
    )
    holes = "".join(
        f'<circle cx="{x}" cy="{y}" r="{r}" fill="#7f8da2" opacity=".5"/>'
        f'<path d="{arc(r, 140, 160, x, y)}" stroke="#5b6880" stroke-width="{n(max(0.7, r * 0.2))}" opacity=".7"/>'
        f'<path d="{arc(r, -20, 130, x, y)}" stroke="#fff" stroke-width="{n(max(0.7, r * 0.2))}" opacity=".85"/>'
        for x, y, r in craters
    )
    body = stops((0, "#fff"), (0.45, "#e2e9f2"), (0.8, "#a9b6c8"), (1, "#6d7b90"))
    shade = stops((0.6, "#26314a", 0), (0.84, "#26314a", 0.5), (1, "#1a2338", 0.82))
    seas = (
        "M34 40C44 30 60 34 62 44S52 62 42 60 28 48 34 40ZM66 58C76 50 90 56 90 66S78 82 70 78 58 66 66 58Z"
    )
    return f"""<defs><radialGradient id="a" cx=".34" cy=".3" r=".8">{body}</radialGradient>
<radialGradient id="t" cx=".26" cy=".26" r=".98">{shade}</radialGradient>
<radialGradient id="h">{stops((0.62, "#b9cbe6", 0.55), (1, "#b9cbe6", 0))}</radialGradient>
<clipPath id="c"><circle cx="60" cy="58" r="32"/></clipPath></defs>
<circle cx="60" cy="58" r="47" fill="url(#h)"/><circle cx="60" cy="58" r="32" fill="url(#a)"/>
<g clip-path="url(#c)" fill="none"><path d="{seas}" fill="#9aa8bc" opacity=".32"/>{holes}</g>
<circle cx="60" cy="58" r="32" fill="url(#t)"/>"""


def gold() -> str:
    """The Sun: long rays and short ones, and the grain of its face."""
    rays = ""
    for i in range(32):
        angle, long = i * 360 / 32, i % 2 == 0
        tip, wide = ((49 if i % 4 == 0 else 44), 2.6) if long else (35.5, 1.8)
        rays += (
            f"M{at(polar(27, angle - wide * 1.7))}Q{at(polar(33, angle - wide * 0.5))} {at(polar(tip, angle))}"
            f"Q{at(polar(33, angle + wide * 0.5))} {at(polar(27, angle + wide * 1.7))}Z"
        )
    grain = ((17, 20, 60), (17, 150, 46), (12, 60, 80), (12, 210, 60), (18.6, 250, 50), (7, 300, 120))
    lines = "".join(arc(*g) for g in (*grain, (14.6, 330, 40), (9.4, 110, 70)))
    body = stops((0, "#fffdf0"), (0.34, "#ffe99a"), (0.72, "#f8b830"), (1, "#d27c08"))
    light = stops((0.5, "#ffcf4d"), (0.78, "#eb9412"), (1, "#e88a0c", 0.35))
    return f"""<defs><radialGradient id="a" cx=".38" cy=".34" r=".74">{body}</radialGradient>
<radialGradient id="r" gradientUnits="userSpaceOnUse" cx="60" cy="60" r="50">{light}</radialGradient>
<radialGradient id="h">{stops((0.3, "#ffd566", 0.6), (1, "#ffd566", 0))}</radialGradient></defs>
<circle cx="60" cy="60" r="56" fill="url(#h)"/><path d="{rays}" fill="url(#r)"/>
<circle cx="60" cy="60" r="24.5" fill="url(#a)"/>
<path d="{lines}" fill="none" stroke="#c77405" stroke-linecap="round" opacity=".42"/>
<ellipse cx="51" cy="48" rx="8" ry="4.4" transform="rotate(-38 51 48)" fill="#fff" opacity=".72"/>"""


def ice() -> str:
    """A comet: a head cut as a crystal, and two tails of light."""
    faces = (
        ("M38 68 50 74 38 82Z", "#dff5ff"),
        ("M50 74 51 88 38 82Z", "#9ad6f7"),
        ("M51 88 41 96 38 82Z", "#5aa9e0"),
        ("M41 96 27 92 38 82Z", "#3f8cca"),
        ("M27 92 25 78 38 82Z", "#7cc4ee"),
        ("M25 78 38 68 38 82Z", "#fff"),
    )
    cut = "".join(f'<path d="{d}" fill="{c}"/>' for d, c in faces)
    dust = stops((0, "#8fdcff", 0.95), (0.45, "#5cb4ee", 0.6), (1, "#4a8fe0", 0))
    gas = stops((0, "#fff"), (0.5, "#bfeaff", 0.75), (1, "#9ddcff", 0))
    haze = stops((0, "#e9faff", 0.95), (0.5, "#93dcff", 0.62), (1, "#6cc4f5", 0))
    return f"""<defs><linearGradient id="d" gradientUnits="userSpaceOnUse" x1="38" y1="82" x2="104" y2="16">{dust}</linearGradient>
<linearGradient id="i" gradientUnits="userSpaceOnUse" x1="38" y1="82" x2="92" y2="10">{gas}</linearGradient>
<radialGradient id="c">{haze}</radialGradient></defs>
<path d="M27 72C38 44 66 22 108 11 90 34 74 62 52 95 40 98 27 88 27 72Z" fill="url(#d)"/>
<path d="M33 74C44 48 62 26 86 9 78 34 66 60 47 89Z" fill="url(#i)" opacity=".8"/>
<g stroke="#fff" stroke-linecap="round" fill="none" opacity=".75"><path d="M45 66C54 48 64 34 78 21" stroke-width="1.1"/>
<path d="M53 74C64 56 76 40 94 23" stroke-width=".9" opacity=".8"/><path d="M40 60C46 48 54 38 63 29" stroke-width=".8"
 opacity=".7"/></g><circle cx="38" cy="82" r="24" fill="url(#c)"/>
<g stroke="#eafaff" stroke-width=".7" stroke-linejoin="round">{cut}</g>
<path d="M74 62l1 2.9 2.9 1-2.9 1-1 2.9-1-2.9-2.9-1 2.9-1Z" fill="#7ccdf6"/>
<path d="M96 38l1.3 3.6 3.6 1.3-3.6 1.3-1.3 3.6-1.3-3.6-3.6-1.3 3.6-1.3Z" fill="#8ed4f8"/>"""


def aurora() -> str:
    """The northern lights: a curtain hung in the sky and folded twice. Narrow strips along a line that turns back
    on itself, those of the folds behind in darker colours."""
    many = 92

    def hem(t: float) -> tuple[float, float]:
        x = 60 + 44 * (2 * t - 1) + 13.5 * math.sin(2 * math.pi * 1.62 * t + 0.5)
        y = 78 + 8.5 * math.sin(2 * math.pi * 1.16 * t + 0.9) + 3 * math.sin(2 * math.pi * 3.1 * t)
        return x, y

    strips: dict[bool, str] = {True: "", False: ""}
    for i in range(many):
        t = (2 * i + 1.35) / (2 * many)
        (x0, y0), (x1, y1) = hem(i / many), hem((i + 1.35) / many)
        ahead = x1 >= x0
        high = 46 + 9 * math.sin(2 * math.pi * 1.4 * t + 2.2) + 5 * math.sin(2 * math.pi * 7.3 * t)
        high *= min(1, 0.42 + 3.4 * min(t, 1 - t))
        lean = (x0 - 60) * 0.1
        seen = (0.92 if ahead else 0.6) * (0.74 + 0.26 * math.sin(i * 1.9))
        corners = ((x0, y0), (x1, y1), (x1 + lean, y1 - high), (x0 + lean, y0 - high))
        strips[ahead] += f'<path d="M{"L".join(at(c) for c in corners)}Z" opacity="{n(seen)}"/>'
    line = "M" + "L".join(at(hem(i / 60)) for i in range(61))
    front = stops((0, "#22d3a2"), (0.3, "#1fb5c4"), (0.62, "#6a6cf0", 0.8), (1, "#b45cff", 0))
    back = stops((0, "#0d8f86"), (0.4, "#2c62b8"), (1, "#7a3fd0", 0))
    glow = stops((0, "#38e0b4", 0.42), (0.55, "#6a7bf5", 0.2), (1, "#8a6bff", 0))
    return f"""<defs><linearGradient id="l" gradientUnits="userSpaceOnUse" x1="0" y1="90" x2="0" y2="20">{front}</linearGradient>
<linearGradient id="k" gradientUnits="userSpaceOnUse" x1="0" y1="90" x2="0" y2="22">{back}</linearGradient>
<radialGradient id="h">{glow}</radialGradient></defs><ellipse cx="60" cy="58" rx="58" ry="46" fill="url(#h)"/>
<g fill="url(#k)">{strips[False]}</g><g fill="url(#l)">{strips[True]}</g>
<g fill="none" stroke-linejoin="round" stroke-linecap="round"><path d="{line}" stroke="#7dffd8" stroke-width="2.6"
 opacity=".95"/><path d="{line}" stroke="#fff" stroke-width=".9" opacity=".85"/></g>
<g fill="#8f7bff"><path d="M94 14l1.5 4.3 4.3 1.5-4.3 1.5-1.5 4.3-1.5-4.3-4.3-1.5 4.3-1.5Z"/>
<circle cx="24" cy="24" r="1.7"/><circle cx="104" cy="36" r="1.2"/></g>"""


# -- the sky's decorations (D231) ------------------------------------------------------------------------
# What a student puts in the sky of their semester, each drawn round its own middle, 68 units across, in the light
# of the bodies above.


def radial(key: str, where: str, *pairs: tuple) -> str:
    return f'<radialGradient id="{key}"{where}>{stops(*pairs)}</radialGradient>'


def linear(key: str, where: str, *pairs: tuple) -> str:
    return f'<linearGradient id="{key}" {where}>{stops(*pairs)}</linearGradient>'


def planet() -> str:
    """A planet with two rings, their far half behind it."""
    body = radial(
        "a", ' cx=".34" cy=".28" r=".82"', (0, "#f1e9ff"), (0.3, "#b79bff"), (0.68, "#6f4fd6"), (1, "#2d1a72")
    )
    ring = linear(
        "r",
        'x1="0" y1="1" x2="1" y2="0"',
        (0, "#8d76e8"),
        (0.35, "#f3ecff"),
        (0.7, "#a68cf2"),
        (1, "#efe6ff"),
    )
    return f"""<defs>{body}{ring}<clipPath id="c"><circle r="16"/></clipPath></defs>
<g transform="rotate(-20)" fill="none" stroke="url(#r)" opacity=".6"><path d="M-30 0A30 8 0 0 1 30 0" stroke-width="2.8"/>
<path d="M-25 0A25 6.2 0 0 1 25 0" stroke-width=".9"/></g><circle r="16" fill="url(#a)"/>
<g clip-path="url(#c)" fill="none" stroke-linecap="round" transform="rotate(-20)">
<path d="M-17-7Q0-3 17-7M-17 7Q0 12 17 7" stroke="#3b2392" stroke-width="2" opacity=".34"/>
<path d="M-17-2Q0 3 17-2" stroke="#fff" stroke-width="2.6" opacity=".2"/>
<path d="M-28 3A28 7.5 0 0 0 28 3" stroke="#1d0f52" stroke-width="3" opacity=".34"/></g>
<ellipse cx="-6.5" cy="-8.5" rx="5" ry="2.7" transform="rotate(-36 -6.5 -8.5)" fill="#fff" opacity=".6"/>
<g transform="rotate(-20)" fill="none" stroke="url(#r)"><path d="M-30 0A30 8 0 0 0 30 0" stroke-width="3"
 stroke-linecap="round"/><path d="M-25 0A25 6.2 0 0 0 25 0" stroke-width="1"/></g>"""


def moon() -> str:
    """A crescent, lit from the left, with its craters and its halo."""
    face = radial("a", ' cx=".22" cy=".34" r=".95"', (0, "#fffdf2"), (0.5, "#ffe6a6"), (1, "#d59f45"))
    pale = "#ffe7a8"
    halo = radial("h", "", (0, pale, 0), (0.5, pale, 0.04), (0.6, pale, 0.34), (1, pale, 0))
    return f"""<defs>{face}{halo}<mask id="m"><circle r="19" fill="#fff"/><circle cx="9.5" cy="-4" r="17" fill="#000"/>
</mask></defs><circle r="32" fill="url(#h)"/><g mask="url(#m)"><circle r="19" fill="url(#a)"/>
<g fill="#b98632" opacity=".34"><circle cx="-12" cy="-2" r="2.6"/><circle cx="-7.5" cy="9.5" r="3.2"/>
<circle cx="1" cy="15" r="1.8"/><circle cx="-11" cy="-10" r="1.5"/></g></g>"""


def comet() -> str:
    """A head of ice and a tail that fades upwards."""
    tail = linear(
        "t",
        'gradientUnits="userSpaceOnUse" x1="-14" y1="14" x2="26" y2="-26"',
        (0, "#c9f1ff", 0.9),
        (0.5, "#7cc7ff", 0.42),
        (1, "#7c9bff", 0),
    )
    head = radial("c", "", (0, "#fff"), (0.3, "#dff7ff", 0.9), (1, "#7cc7ff", 0))
    return f"""<defs>{tail}{head}</defs>
<path d="M-20 10C-10-6 6-22 30-29 20-12 6 6-9 20-17 23-23 17-20 10Z" fill="url(#t)"/>
<path d="M-15 12C-6-4 6-15 19-22 11-8 2 4-9 16Z" fill="#fff" opacity=".28"/>
<g stroke="#fff" stroke-linecap="round" fill="none" opacity=".7"><path d="M-10 9C-2-3 7-12 17-19" stroke-width=".9"/>
<path d="M-5 13C5 1 14-9 23-17" stroke-width=".7"/></g><circle cx="-14" cy="14" r="13" fill="url(#c)"/>
<circle cx="-14" cy="14" r="4.6" fill="#fff"/>"""


def nebula() -> str:
    """Four clouds of light over one another, and a few stars in them."""
    clouds = (
        ("a", "#ff7fc2", -9, -3, 24, 15),
        ("b", "#8a7bff", 11, 3, 24, 16),
        ("c", "#4fd6e8", -2, 10, 19, 10),
        ("d", "#ffc27a", 4, -8, 13, 8),
    )
    lights = "".join(radial(key, "", (0, c, 0.85), (0.5, c, 0.34), (1, c, 0)) for key, c, *_at in clouds)
    shapes = "".join(
        f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="url(#{key})" transform="rotate(-14 {x} {y})"/>'
        for key, _c, x, y, a, b in clouds
    )
    small = (
        (-14, -7, 1.2),
        (-5, 4, 0.8),
        (9, -6, 1.3),
        (17, 6, 0.9),
        (3, 12, 0.7),
        (-19, 5, 0.7),
        (21, -5, 0.6),
    )
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="{n(r)}"/>' for x, y, r in small)
    return f"""<defs>{lights}</defs>{shapes}
<path d="M-22 4C-12-8-2 6 8-4S22-6 27-12" fill="none" stroke="#fff" stroke-width=".8" opacity=".3"/>
<g fill="#fff">{stars}<path d="M0-6.6Q.5-2.5 4.6-2 .5-1.5 0 2.6-.5-1.5-4.6-2-.5-2.5 0-6.6Z"/></g>"""


def flag() -> str:
    """A flag on a small world."""
    ground = radial("a", ' cx=".34" cy=".2" r=".95"', (0, "#dfe7f7"), (0.45, "#8b99bb"), (1, "#333e5e"))
    cloth = linear(
        "f",
        'x1="0" y1="0" x2="1" y2=".35"',
        (0, "#ffb27d"),
        (0.45, "#ff7f3f"),
        (0.7, "#e65a1c"),
        (1, "#ff9a5e"),
    )
    return f"""<defs>{ground}{cloth}</defs>
<path d="M-23 17C-22 10-14 7-6 8 3 5 15 7 21 13 25 18 21 24 13 26 3 30-11 29-18 25-22 23-24 20-23 17Z" fill="url(#a)"/>
<g fill="#2f3a5a" opacity=".45"><ellipse cx="-11" cy="17" rx="4" ry="2.2"/><ellipse cx="6" cy="21" rx="3" ry="1.6"/>
<ellipse cx="13" cy="14.5" rx="2.2" ry="1.2"/></g>
<path d="M-3 12V-27" stroke="#eef2ff" stroke-width="1.8" stroke-linecap="round"/>
<path d="M-2-26C4-30 10-22 17-25.5 20-27 22-26 22-26L18-18 22-10C14-6 9-14-2-10Z" fill="url(#f)"/>
<circle cx="-3" cy="-28" r="1.7" fill="#fff"/>"""


def panel(x: float, y: float, w: float, h: float) -> str:
    """A solar panel, in cells."""
    lines = (
        "".join(f"M{n(x + w * i / 4)} {n(y)}v{n(h)}" for i in (1, 2, 3)) + f"M{n(x)} {n(y + h / 2)}h{n(w)}"
    )
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.2" fill="url(#p)" stroke="#dbe7ff" stroke-width=".7"/>'
        f'<path d="{lines}" stroke="#cfe0ff" stroke-width=".4" opacity=".7"/>'
    )


def station() -> str:
    """A space station, its four panels open and its windows lit."""
    cells = linear("p", 'x1="0" y1="0" x2="1" y2="1"', (0, "#8fc2ff"), (0.5, "#3d74d6"), (1, "#1d3f92"))
    hull = linear("b", 'x1="0" y1="0" x2="1" y2="0"', (0, "#7f8ca8"), (0.35, "#fbfdff"), (1, "#76839f"))
    wings = "".join(panel(x, y, 11, 9) for x in (-31, 20) for y in (-11, 2))
    return f"""<defs>{cells}{hull}</defs><g transform="rotate(-14)">
<path d="M-30 0H30" stroke="#b9c5dd" stroke-width="1.4"/>{wings}
<rect x="-6" y="-18" width="12" height="36" rx="5" fill="url(#b)"/>
<rect x="-13" y="-4.5" width="26" height="9" rx="4" fill="url(#b)"/>
<g fill="#ffd36e"><circle cy="-11" r="1.5"/><circle cy="-6.5" r="1.1"/><circle cx="-8" r="1.1"/><circle cx="8" r="1.1"/>
<circle cy="11" r="1.5"/></g><path d="M0-18V-24" stroke="#dbe4f5" stroke-width="1.2"/>
<circle cy="-25" r="1.5" fill="#ff8a6a"/></g>"""


def satellite() -> str:
    """A satellite in gold foil, its dish calling."""
    cells = linear("p", 'x1="0" y1="0" x2="1" y2="1"', (0, "#8fe3ff"), (0.5, "#2f8fd6"), (1, "#174f96"))
    foil = linear("b", 'x1="0" y1="0" x2="1" y2="1"', (0, "#fff0c2"), (0.5, "#e3ab45"), (1, "#8f5e18"))
    dish = radial("d", ' cx=".4" cy=".3"', (0, "#fff"), (1, "#8f9dba"))
    return f"""<defs>{cells}{foil}{dish}</defs><g transform="rotate(38)">
<path d="M-12 0H-9M9 0H12" stroke="#dbe4f5" stroke-width="1.6"/>{panel(-31, -6, 19, 12)}{panel(12, -6, 19, 12)}
<rect x="-8" y="-9" width="16" height="18" rx="2.4" fill="url(#b)"/>
<path d="M-8-3H8M-8 3.5H8" stroke="#fff" stroke-width=".7" opacity=".5"/>
<path d="M-7-13A7.4 5 0 0 0 7-13Z" fill="url(#d)"/><path d="M0-13V-19" stroke="#dbe4f5"/>
<circle cy="-19.5" r="1.4" fill="#fff"/></g>
<g fill="none" stroke="#9fe6ff" stroke-linecap="round" opacity=".8"><path d="M16-17.5A9 9 0 0 1 21-11"/>
<path d="M18-22.5A14 14 0 0 1 26-12"/></g>"""


def blackhole() -> str:
    """A black hole, the light bent round it and its disc across."""
    disc = linear(
        "a",
        'x1="0" y1="0" x2="1" y2="0"',
        (0, "#ff8a3c", 0),
        (0.22, "#ffb35e"),
        (0.5, "#fff6dc"),
        (0.78, "#ff9a45"),
        (1, "#ff6b2c", 0),
    )
    halo = radial("h", "", (0.45, "#ff9a45", 0.5), (1, "#ff6b2c", 0))
    return f"""<defs>{disc}{halo}</defs><circle r="29" fill="url(#h)"/><g transform="rotate(-12)">
<path d="M-17.5 0A17.5 17.5 0 0 1 17.5 0" fill="none" stroke="url(#a)" stroke-width="5"/><circle r="14.6" fill="#020206"/>
<circle r="15" fill="none" stroke="#ffe9c4" stroke-width="1.1"/>
<path d="M-14 6A15.2 15.2 0 0 0 14 6" fill="none" stroke="#ffb35e" stroke-width="1.6" opacity=".6"/>
<ellipse rx="33" ry="5.4" fill="url(#a)"/><ellipse rx="22" ry="1.5" fill="#fff" opacity=".75"/></g>"""


BODIES = {"bronze": bronze, "silver": silver, "gold": gold, "ice": ice, "aurora": aurora}
DECORATIONS = {
    "planet": planet,
    "moon": moon,
    "comet": comet,
    "nebula": nebula,
    "flag": flag,
    "station": station,
    "satellite": satellite,
    "blackhole": blackhole,
}


def main() -> None:
    for folder, box, drawings in (("league", "0 0 120 120", BODIES), ("decor", "-34 -34 68 68", DECORATIONS)):
        (STATIC / folder).mkdir(parents=True, exist_ok=True)
        side = box.split()[-1]
        for name, draw in drawings.items():
            inside = re.sub(r">\s+<", "><", draw()).replace("\n", "")
            text = (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" width="{side}" height="{side}">'
                f"{inside}</svg>\n"
            )
            (STATIC / folder / f"{name}.svg").write_text(text, encoding="utf-8")
            print(f"{folder}/{name}: {len(text)} bytes")


if __name__ == "__main__":
    main()
