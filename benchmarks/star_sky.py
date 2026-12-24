"""
The Star look's night, drawn from numbers (DECISIONS.md D328): the header's sky with its
Milky Way, the faint stars the whole page lies on, a spray for Today's next step and the Big Dipper
beside a page's title.

    python benchmarks/star_sky.py

Eight SVG files in src/cps/web/static/themes/, by day (`light`) and by night (`dark`). The
seeds are fixed, so a second run writes the same files. The Dipper's seven stars stand where
they do in the sky (right ascension and declination, J2000, to a tenth of a degree) and are
as large as they are bright.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/cps/web/static/themes"
WIDE, HIGH = 1200, 300
# Hours to degrees: 13h47.5m is 206.9. Then the declination, and how bright (smaller is brighter).
DIPPER = (
    ("Alkaid", 206.9, 49.3, 1.9),
    ("Mizar", 201.0, 54.9, 2.3),
    ("Alioth", 193.5, 56.0, 1.8),
    ("Megrez", 183.9, 57.0, 3.3),
    ("Phecda", 178.5, 53.7, 2.4),
    ("Merak", 165.5, 56.4, 2.4),
    ("Dubhe", 165.9, 61.8, 1.8),
)
LOOKS = {
    # dot colours, how strong they are, the sparkles', the Milky Way's glow and its strength
    "dark": {
        "dots": ("#ffffff", "#cfe0ff", "#ffe9c2"),
        "strong": 1.0,
        "spark": "#ffffff",
        "halo": "#a9c6ff",
        "milk": ("#8fb0ff", "#b49cff", "#dfe8ff"),
        "milky": 0.15,
        "dust": 0.62,
        "line": "#cfe0ff",
    },
    "light": {
        "dots": ("#ffffff", "#ffffff", "#ffffff"),
        "strong": 1.0,
        "spark": "#ffffff",
        "halo": "#ffffff",
        "milk": ("#ffffff", "#e4dcff", "#ffffff"),
        "milky": 0.34,
        "dust": 0.3,
        "line": "#1d3f9e",
    },
}


def n(value: float) -> str:
    """A number as short as it can be written."""
    text = f"{value:.1f}".removesuffix(".0")
    return text.replace("0.", ".", 1) if text.startswith(("0.", "-0.")) else text


def star(x: float, y: float, r: float, waist: float = 0.17) -> str:
    """The app's four-pointed star, its sides drawn in."""
    w = r * waist
    return (
        f"M{n(x)} {n(y - r)}Q{n(x + w)} {n(y - w)} {n(x + r)} {n(y)}Q{n(x + w)} {n(y + w)} {n(x)} {n(y + r)}"
        f"Q{n(x - w)} {n(y + w)} {n(x - r)} {n(y)}Q{n(x - w)} {n(y - w)} {n(x)} {n(y - r)}Z"
    )


def dots(stars: list[tuple[float, float, float, float, str]]) -> str:
    """Round stars, those of a size, a strength and a colour in one path: a dot is a line of no length."""
    groups: dict[tuple[str, str, str], list[str]] = {}
    for x, y, r, strength, colour in stars:
        size, seen = n(round(r * 5) / 2.5), n(round(strength * 10) / 10)
        groups.setdefault((size, seen, colour), []).append(f"M{n(x)} {n(y)}h.01")
    return "".join(
        f'<path stroke="{colour}" stroke-opacity="{seen}" stroke-width="{size}" d="{"".join(marks)}"/>'
        for (size, seen, colour), marks in sorted(groups.items())
    )


def picture(width: int, height: int, body: str, defs: str = "") -> str:
    if defs:
        body = f"<defs>{defs}</defs>{body}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" fill="none" stroke-linecap="round">{body}</svg>\n'
    )


def band(x: float) -> float:
    """Where the Milky Way runs: one wave across the picture, so its two ends meet."""
    return 118 + 58 * math.sin(2 * math.pi * x / WIDE + 2.3)


def sky(look: dict) -> str:
    """The header: a Milky Way of soft light, some 340 stars thicker along it, nine that sparkle."""
    rng = random.Random(300)
    defs = "".join(
        f'<radialGradient id="m{i}"><stop stop-color="{c}" stop-opacity="{look["milky"] * k:.2f}"/>'
        f'<stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
        for i, (c, k) in enumerate(zip(look["milk"], (1, 0.8, 0.9), strict=True))
    )
    defs += (
        f'<radialGradient id="h"><stop stop-color="{look["halo"]}" stop-opacity=".55"/>'
        f'<stop offset="1" stop-color="{look["halo"]}" stop-opacity="0"/></radialGradient>'
    )
    milk = ""
    for i in range(22):
        x = i * WIDE / 22 + rng.uniform(-14, 14)
        y, wide, high = band(x) + rng.uniform(-14, 14), rng.uniform(70, 130), rng.uniform(26, 52)
        for shift in (0, WIDE, -WIDE):  # what leaves on one side comes back on the other
            if -wide < x + shift < WIDE + wide:
                at = f'cx="{n(x + shift)}" cy="{n(y)}" rx="{n(wide)}" ry="{n(high)}"'
                milk += f'<ellipse {at} fill="url(#m{i % 3})"/>'
    stars = []
    for _ in range(340):
        x = rng.uniform(2, WIDE - 2)
        y = rng.gauss(band(x), 30) if rng.random() < 0.55 else rng.uniform(2, HIGH - 4)
        if not 1 < y < HIGH - 2:
            continue
        r = min(0.45 + rng.expovariate(3.4), 1.6)
        if 440 < x < 690 and (y < 48 or 68 < y < 156):
            r = min(r, 0.65)  # a phone writes the app's name and a page's title there
        strength = min(0.3 + r * 0.38 + rng.uniform(-0.12, 0.18), 1.0) * look["strong"]
        colour = look["dots"][0 if rng.random() < 0.62 else 1 if rng.random() < 0.7 else 2]
        stars.append((x, y, r, strength, colour))
    sparks = ""
    for x, y, r in (
        (62, 92, 8),
        (214, 40, 6),
        (352, 150, 7),
        (575, 63, 4.5),
        (618, 26, 6),
        (783, 119, 5.5),
        (842, 60, 8),
        (985, 150, 6),
        (1118, 84, 9),
    ):
        sparks += f'<circle cx="{x}" cy="{y}" r="{n(r * 1.9)}" fill="url(#h)"/>'
        sparks += f'<path d="{star(x, y, r)}" fill="{look["spark"]}"/>'
    return picture(WIDE, HIGH, milk + dots(stars) + sparks, defs)


def dust(look: dict, day: bool) -> str:
    """The page's own ground: a few faint stars, so far apart that no one counts them."""
    rng, wide, high, stars = random.Random(41), 640, 820, []
    ink = "#1d3f9e" if day else "#ffffff"
    while len(stars) < (54 if day else 96):
        x, y = rng.uniform(6, wide - 6), rng.uniform(6, high - 6)
        if any(math.hypot(x - a, y - b) < 34 for a, b, *_ in stars):
            continue
        r = min(0.35 + rng.expovariate(6), 0.9)
        stars.append((x, y, r, look["dust"] * rng.uniform(0.55, 1.15), ink))
    small = "".join(
        f'<path d="{star(x, y, r)}" fill="{ink}" fill-opacity="{0.2 if day else 0.5}"/>'
        for x, y, r in (
            (92, 130, 4.5),
            (430, 64, 4),
            (560, 330, 5),
            (214, 420, 4),
            (72, 640, 5),
            (528, 706, 4.5),  # past a phone's side: nearer, it stood on the words under each game
        )
    )
    return picture(wide, high, dots(stars) + small)


def spray(look: dict, day: bool) -> str:
    """The corner of Today's next step: stars over its words and beside them, never behind."""
    rng, wide, high, stars = random.Random(7), 240, 130, []
    ink = "#1d3f9e" if day else "#ffffff"
    while len(stars) < 44:
        if rng.random() < 0.72:  # the strip along the card's top, thinning out to the left
            x, y = wide - 4 - abs(rng.gauss(0, 78)), rng.uniform(4, 17)
        else:  # its right edge, thinning out downwards
            x, y = rng.uniform(223, wide - 4), 8 + abs(rng.gauss(0, 46))
        near = 1 - math.hypot((wide - x) / wide, y / high)
        if near < 0.05 or any(math.hypot(x - a, y - b) < 8 for a, b, *_ in stars):
            continue
        stars.append((x, y, 0.4 + rng.random() * 0.8, (0.2 + 0.55 * near) * (0.7 if day else 1.0), ink))
    big = "".join(
        f'<path d="{star(x, y, r)}" fill="{ink}" fill-opacity="{seen * (0.62 if day else 1):.2f}"/>'
        for x, y, r, seen in (
            (222, 17, 8.5, 0.62),
            (178, 11, 4.5, 0.5),
            (230, 58, 5.5, 0.5),
            (118, 10, 3.6, 0.4),
        )
    )
    return picture(wide, high, dots(stars) + big)


def dipper(look: dict, day: bool) -> str:
    """The Big Dipper, its seven stars joined."""
    wide, high, scale = 94, 54, 3.5
    middle = sum(d[1] for d in DIPPER) / 7, sum(d[2] for d in DIPPER) / 7
    turn = math.cos(math.radians(middle[1]))
    at = [
        (wide / 2 - (ra - 186.4) * turn * scale, high / 2 - (dec - 55.6) * scale, bright)
        for _name, ra, dec, bright in DIPPER
    ]
    path = "M" + "L".join(f"{n(x)} {n(y)}" for x, y, _ in (*at, at[3]))
    ink = look["line"]
    fill = f'fill="{ink}" fill-opacity=".62"' if day else 'fill="#ffffff" fill-opacity=".95"'
    body = f'<path d="{path}" stroke="{ink}" stroke-opacity="{0.34 if day else 0.42}" stroke-width="1"/>'
    for x, y, bright in at:
        r = 5.6 - bright * 1.05
        body += f'<path d="{star(x, y, r)}" {fill}/>'
    return picture(wide, high, body)


def main() -> None:
    for name, look in LOOKS.items():
        day = name == "light"
        for what, art in (
            ("sky", sky(look)),
            ("dust", dust(look, day)),
            ("spray", spray(look, day)),
            ("dipper", dipper(look, day)),
        ):
            path = OUT / f"star-{what}-{name}.svg"
            path.write_text(art, encoding="utf-8", newline="\n")
            print(f"{path.name}: {len(art):,} bytes")


if __name__ == "__main__":
    main()
