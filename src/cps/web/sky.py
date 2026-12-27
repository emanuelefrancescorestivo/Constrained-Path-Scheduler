"""
The sky's colours along the day (DECISIONS.md D76): a base and four soft lights for
each moment, in light and in dark mode, drawn along `cps.daylight.day_position` (0
deep night, 1 sunrise, 2 the highest sun, 3 sunset, 4 night again) and blended
between moments, so that the sky turns as slowly as the real one.

Every page's skies are in one small style sheet, `static/skies.css` (`sheet`), kept
with the app's other files: a page only says which of them is its own, by the
`data-hour` of its root (`painted`: one step in `PAINTED`, about a quarter of an hour
each). Until D325 a page asked for its own at `/sky/<step>.css`, a new one every few
minutes, and nothing was drawn before it came; that address stays for the pages kept
since. The variables are what the calm-glass rules in style.css paint (D73). The live
icon (`icon.py`) takes its colours from the same moment, so the two always agree.

The accent (buttons, links, what is chosen) follows the sky too (D76): a hue for each
moment, blue by day, indigo at night, violet and purple around sunrise and sunset,
never red or orange (red is for exams and today). Its lightness is solved, not
picked. White text on a button keeps a contrast of 4.8 (WCAG asks 4.5) in both
modes; in light mode so does text in the accent against the sky's base. In dark mode
a button used to keep 3.3, after Apple's own dark blue (3.65); D106 raised it to the
light mode's 4.8, its pressed colour lighter but still 4.5. Text in the accent's hue
is made light enough for 7.5 against the dark sky's base, so a blue link does not
sink into a blue sky.
"""

from __future__ import annotations

import colorsys
import functools
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

STEPS = 400  # 0.01 of the day's position each: a few minutes of a summer's day
PAINTED = 4  # a page wears one sky in this many (D325)

Colour = tuple[int, int, int]
Sky = tuple[Colour, Colour, Colour, Colour, Colour]  # the base, then the four lights


@dataclass(frozen=True)
class Moment:
    at: float  # the day's position, 0 to 4
    light: tuple[str, Colour, Colour, Colour, Colour]
    dark: tuple[str, Colour, Colour, Colour, Colour]


# Each moment: the base, then the four lights (upper left, upper right, lower left,
# lower right). Daytime is blue sky with a little sun in it; the hours around
# sunrise and sunset are warm; twilight is violet and indigo; night is deep blue.
MOMENTS = (
    Moment(0.00, ("#e9e8f6", (176, 178, 236), (200, 186, 240), (156, 190, 222), (214, 202, 240)),
           ("#070b1d", (36, 50, 130), (76, 46, 136), (14, 80, 96), (34, 42, 108))),
    Moment(0.55, ("#eceefb", (168, 182, 242), (206, 190, 246), (188, 214, 246), (234, 200, 232)),
           ("#0a0e26", (48, 62, 156), (102, 62, 152), (36, 84, 146), (118, 62, 112))),
    Moment(0.92, ("#fbeff3", (214, 186, 246), (255, 180, 200), (190, 200, 250), (255, 200, 170)),
           ("#140f22", (96, 64, 160), (150, 62, 98), (52, 70, 150), (150, 84, 60))),
    Moment(1.05, ("#fff2ec", (255, 192, 168), (255, 178, 204), (255, 222, 160), (200, 206, 255)),
           ("#170f1c", (156, 74, 78), (122, 56, 112), (146, 102, 42), (52, 72, 142))),
    Moment(1.25, ("#fff7ee", (255, 224, 168), (182, 214, 255), (255, 204, 184), (198, 236, 224)),
           ("#101a2c", (58, 112, 196), (168, 126, 56), (36, 122, 140), (108, 92, 158))),
    Moment(1.55, ("#eef6ff", (160, 206, 255), (176, 236, 222), (206, 214, 255), (190, 232, 255)),
           ("#0b1830", (32, 104, 196), (20, 132, 150), (70, 88, 184), (40, 120, 170))),
    Moment(2.45, ("#eef6ff", (160, 206, 255), (190, 232, 255), (176, 236, 222), (255, 230, 186)),
           ("#0b1830", (32, 104, 196), (40, 120, 170), (20, 132, 150), (120, 108, 60))),
    Moment(2.70, ("#f6f6fb", (170, 206, 255), (255, 222, 168), (190, 222, 246), (255, 206, 176)),
           ("#0f182c", (40, 98, 190), (176, 122, 46), (30, 116, 152), (150, 92, 60))),
    Moment(2.90, ("#fff4e6", (255, 208, 140), (170, 204, 255), (255, 186, 158), (220, 202, 255)),
           ("#1a1420", (196, 124, 38), (52, 84, 176), (186, 84, 58), (104, 62, 162))),
    Moment(3.03, ("#fdeeef", (255, 164, 128), (255, 170, 200), (190, 166, 255), (255, 204, 138)),
           ("#180e1d", (176, 72, 58), (142, 52, 112), (84, 52, 172), (166, 102, 40))),
    Moment(3.35, ("#efe9fa", (188, 168, 252), (250, 174, 210), (148, 164, 242), (212, 184, 242)),
           ("#0f0c25", (92, 60, 172), (142, 60, 112), (40, 60, 152), (112, 50, 122))),
    Moment(3.70, ("#eae9f8", (172, 172, 240), (204, 184, 244), (150, 176, 232), (216, 196, 242)),
           ("#090c22", (40, 52, 146), (88, 50, 144), (22, 70, 116), (60, 44, 120))),
    Moment(4.00, ("#e9e8f6", (176, 178, 236), (200, 186, 240), (156, 190, 222), (214, 202, 240)),
           ("#070b1d", (36, 50, 130), (76, 46, 136), (14, 80, 96), (34, 42, 108))),
)  # fmt: skip


# The accent's hue (degrees) along the day's position; blended between these.
ACCENT_HUES = (
    (0.00, 238.0),  # night: indigo
    (0.55, 228.0),  # blue hour
    (0.92, 258.0),  # dawn: violet
    (1.05, 266.0),  # sunrise
    (1.25, 218.0),  # morning: blue
    (1.55, 212.0),  # day
    (2.45, 212.0),
    (2.70, 226.0),  # late afternoon
    (2.90, 256.0),  # golden hour: violet against the warm light
    (3.03, 272.0),  # sunset: purple
    (3.35, 262.0),  # dusk
    (3.70, 246.0),  # late dusk
    (4.00, 238.0),
)
WHITE = (255, 255, 255)
ON_DARK = (8, 12, 22)  # D288: the letters on a bright button in the dark, near-black with the night's blue

# D315: the colour at a page's very top, behind a phone's clock, for a look without the sky of the
# hour: its page's own, or, in the Star looks and those with a place of their own (D349), their
# header's. style.css has the same ones (`--top`, where a flat theme says its `--bg`);
# tests/test_whole_screen.py holds the two together. Spark and Evening are here for a page with no
# sky, as a shared session's.
LIGHT_TOPS = {
    "sky": "#f2f2f7", "spark": "#ffffff", "paper": "#f2f2f7", "softday": "#ebe8e3", "star": "#b9c7fa",
    "sakura": "#f6c6d3", "riviera": "#a6dce3", "matcha": "#cddbab", "cafe": "#dcc3a3", "snow": "#b5d5e8",
    "neurons": "#c2dbd0",
}  # fmt: skip
DARK_TOPS = {
    "night": "#0e1015", "evening": "#0e1013", "calm": "#10151e", "graphite": "#161618",
    "dim": "#1c1b19", "contrast": "#000000", "starnight": "#283c8a",
    "aurora": "#134a4d", "neuronsnight": "#2c2d6b", "sakuranight": "#54284e",
    "rivieranight": "#17506b", "matchanight": "#33502a", "cafenight": "#583a24",
}  # fmt: skip
OF_THE_HOUR = {"sky", "spark", "night", "evening"}  # they draw the sky of the hour, whole or in a header


def step_of(position: float) -> int:
    """The step of the day a position falls in (0 .. STEPS - 1)."""
    return round(position / 4 * STEPS) % STEPS


def painted(step: int) -> int:
    """The step whose sky a page wears at a step (D325)."""
    return step // PAINTED * PAINTED


def _hex(color: str) -> Colour:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _mix(a: Colour, b: Colour, u: float) -> Colour:
    return (round(a[0] + (b[0] - a[0]) * u), round(a[1] + (b[1] - a[1]) * u), round(a[2] + (b[2] - a[2]) * u))


def colours(step: int, mode: str) -> Sky:
    """The base and the four lights at a step, in "light" or "dark" mode, blended
    between the two moments around it."""
    if not 0 <= step < STEPS:
        raise ValueError(f"a step of the sky is 0 to {STEPS - 1}, not {step!r}")
    if mode not in ("light", "dark"):
        raise ValueError(f"no sky for mode {mode!r}")
    position = step / STEPS * 4
    for before, after in pairwise(MOMENTS):
        if before.at <= position <= after.at:
            u = (position - before.at) / (after.at - before.at)
            a, b = getattr(before, mode), getattr(after, mode)
            return (
                _mix(_hex(a[0]), _hex(b[0]), u),
                _mix(a[1], b[1], u),
                _mix(a[2], b[2], u),
                _mix(a[3], b[3], u),
                _mix(a[4], b[4], u),
            )
    raise AssertionError("the moments cover the whole day")


def top(step: int, mode: str) -> Colour:
    """The one colour of a page's top edge at a step (D315): the sky's base under its two upper lights,
    each by the share it has along that edge, so that a band of it above the page goes on into the sky."""
    base, left, right, *_ = colours(step, mode)
    return _mix(_mix(base, right, 0.28), left, 0.36)


def tops(step: int | None, palette: dict[str, str] | None = None) -> tuple[str, str]:
    """What a page asks a phone to paint behind the clock, in light and in dark mode (D315): the hour's
    own top for a theme that draws the sky, when the page has one (`step`); the theme's flat one otherwise."""
    light, dark = (palette or {}).get("light", "sky"), (palette or {}).get("dark", "night")

    def of(theme: str, mode: str, flat: dict[str, str]) -> str:
        if step is not None and theme in OF_THE_HOUR:
            return "#{:02x}{:02x}{:02x}".format(*top(step, mode))
        return flat.get(theme, flat["sky" if mode == "light" else "night"])

    return of(light, "light", LIGHT_TOPS), of(dark, "dark", DARK_TOPS)


def looks(step: int | None) -> dict[str, dict[str, str]]:
    """Every theme of each side with its `tops`, for a page whose look the device draws (D338)."""
    return {
        "light": {name: tops(step, {"light": name})[0] for name in LIGHT_TOPS},
        "dark": {name: tops(step, {"dark": name})[1] for name in DARK_TOPS},
    }


def luminance(colour: Colour) -> float:
    """Relative luminance, as WCAG 2 defines it."""

    def channel(c: int) -> float:
        c1 = c / 255
        return c1 / 12.92 if c1 <= 0.03928 else ((c1 + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in colour)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: Colour, b: Colour) -> float:
    """WCAG 2's contrast ratio, from 1 to 21."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _hue(step: int) -> float:
    position = step / STEPS * 4
    for (a, ha), (b, hb) in pairwise(ACCENT_HUES):
        if a <= position <= b:
            return ha + (hb - ha) * (position - a) / (b - a)
    raise AssertionError("the hues cover the whole day")


def _solve(hue: float, saturation: float, against: Colour, ratio: float, lighter: bool) -> Colour:
    """The colour of this hue and saturation, as light (or as dark) as it can be while
    keeping at least `ratio` against `against` (bisection on HLS lightness)."""

    def at(lightness: float) -> Colour:
        r, g, b = colorsys.hls_to_rgb(hue / 360, lightness, saturation)
        return round(r * 255), round(g * 255), round(b * 255)

    ok, bad = (0.0, 1.0) if not lighter else (1.0, 0.0)  # the end that keeps the ratio
    for _ in range(40):
        middle = (ok + bad) / 2
        if contrast(at(middle), against) >= ratio:
            ok = middle
        else:
            bad = middle
    return at(ok)


@functools.lru_cache(maxsize=2 * STEPS)  # solved by halving, twenty-five hours of it for a calendar (D325)
def accent(step: int, mode: str) -> tuple[Colour, Colour, Colour]:
    """The accent at a step: a button's colour, the same pressed or hovered, and the
    colour of text in the accent's hue."""
    base = colours(step, mode)[0]
    hue = _hue(step)
    # D288 (the owner: every theme and colour as readable as amber on the evening sky): a button's
    # label 7:1 on it, accent text 7:1 on the sky. In the light, a deep button under white letters;
    # in the dark, a bright one under near-black letters (`ON_DARK`), as the chosen accents are.
    if mode == "light":
        button = _solve(hue, 0.85, WHITE, 7.0, lighter=False)
        # Text sits on the sky, a little darker than white: solved against its base.
        return (
            button,
            _solve(hue, 0.85, WHITE, 8.0, lighter=False),
            _solve(hue, 0.85, base, 7.0, lighter=False),
        )
    button = _solve(hue, 0.95, ON_DARK, 7.0, lighter=True)
    hover = _solve(hue, 0.95, ON_DARK, 8.0, lighter=True)
    return button, hover, _solve(hue, 0.95, base, 7.5, lighter=True)


def _rules(step: int, mode: str) -> str:
    base, *lights = colours(step, mode)
    values = [f"--sky-base: rgb({base[0]} {base[1]} {base[2]});"]
    values += [f"--sky-{i}: {c[0]} {c[1]} {c[2]};" for i, c in enumerate(lights, 1)]
    button, hover, ink = accent(step, mode)
    soft = 12 if mode == "light" else 22
    label = WHITE if mode == "light" else ON_DARK
    values += [
        f"--on-accent: rgb({label[0]} {label[1]} {label[2]});",
        f"--accent: rgb({button[0]} {button[1]} {button[2]});",
        f"--accent-hover: rgb({hover[0]} {hover[1]} {hover[2]});",
        f"--accent-soft: rgb({button[0]} {button[1]} {button[2]} / {soft}%);",
        f"--accent-ink: rgb({ink[0]} {ink[1]} {ink[2]});",
    ]
    return " ".join(values)


def stylesheet(step: int) -> str:
    """The sky at a step, for both modes, in the same selectors as the app's own
    light and dark rules (the device's mode, or the plan's own setting)."""
    light, dark = _rules(step, "light"), _rules(step, "dark")
    device = ':root:not([data-theme="light"])'
    # The page's top (D315) is said on the root, whose colour shows behind the clock and above a
    # page pulled down.
    above, night = ("--top: rgb({} {} {});".format(*top(step, mode)) for mode in ("light", "dark"))
    return (
        f"/* the sky at step {step} of {STEPS} (cps.web.sky, D76) */\n"
        f":root {{ {above} }}\n"
        f"body[data-sky] {{ {light} }}\n"
        f"@media (prefers-color-scheme: dark) {{ {device} body[data-sky] {{ {dark} }} "
        f"{device} {{ {night} }} }}\n"
        f':root[data-theme="dark"] {{ {night} }}\n'
        f':root[data-theme="dark"] body[data-sky] {{ {dark} }}\n'
    )


def sheet() -> str:
    """Every sky a page may wear (D325), as `static/skies.css`: each one's colours, then what they are
    for in light and in dark, in the selectors `stylesheet` has. The root's `data-hour` says which; under
    `:where`, so that a theme's own rules win over the sky as they always did."""
    triplet = lambda c: f"{c[0]} {c[1]} {c[2]}"  # noqa: E731

    def used(mode: str) -> str:
        m, soft, label = ("l", 12, WHITE) if mode == "light" else ("d", 22, ON_DARK)
        lights = " ".join(f"--sky-{i}: var(--{m}{i});" for i in range(1, 5))
        return (
            f"--sky-base: rgb(var(--{m}0)); {lights} --on-accent: rgb({triplet(label)}); "
            f"--accent: rgb(var(--{m}a)); --accent-hover: rgb(var(--{m}h)); "
            f"--accent-soft: rgb(var(--{m}a) / {soft}%); --accent-ink: rgb(var(--{m}i));"
        )

    device, chosen = (
        ':root:not([data-theme="light"]):where([data-hour])',
        ':root[data-theme="dark"]:where([data-hour])',
    )
    lines = [
        "/* Every sky of the day (D325). Not to be edited: `sky.write()` of cps.web.sky makes it. */",
        ":root:where([data-hour]) { --top: rgb(var(--lt)); }",
        f":where(:root[data-hour]) body[data-sky] {{ {used('light')} }}",
        "@media (prefers-color-scheme: dark) {",
        f"  {device} {{ --top: rgb(var(--dt)); }}",
        f"  {device} body[data-sky] {{ {used('dark')} }}",
        "}",
        f"{chosen} {{ --top: rgb(var(--dt)); }}",
        f"{chosen} body[data-sky] {{ {used('dark')} }}",
    ]
    for step in range(0, STEPS, PAINTED):
        values = []
        for m, mode in (("l", "light"), ("d", "dark")):
            named = [
                *zip("01234", colours(step, mode), strict=True),
                *zip("ahi", accent(step, mode), strict=True),
            ]
            values += [f"--{m}{name}:{triplet(c)}" for name, c in [*named, ("t", top(step, mode))]]
        lines.append(f':root[data-hour="{step}"] {{ {";".join(values)} }}')
    return "\n".join(lines) + "\n"


def write() -> None:
    """The file itself, made again after a change to the colours above."""
    (Path(__file__).parent / "static" / "skies.css").write_bytes(sheet().encode())
