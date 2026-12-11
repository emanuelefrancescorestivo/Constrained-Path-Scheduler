"""D252: the day's recap cards, 1080 by 1920 as stories ask, after a gym log's recaps of a workout:
a receipt, the memory days in one number, the hardest recall as a record, the chance at each answer
as a curve, four tiles, and the answers split by course. Each on a ground to choose (a dark one,
three skies, or none, to lay over a photo in the story itself) and in a face to choose (a sans, a
mono, a serif: an SVG drawn as a picture loads no font, so each is a family every phone has).

Every card keeps one plan, so nothing overlaps by construction: the title and the day from y 300,
what the card says from y 620 to 1560, the app's name at 1740, nothing in a story's own top 250 and
bottom 140. What a card says comes from `service.day_recap`; every word goes through `_()` and is
escaped.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from markupsafe import escape

from cps import service

# Invariant 11: the web package reaches the rest of the app through `service` alone.
_ = service.translate
_n = service.translate_plural

W, H = 1080, 1920
FONTS = {
    "sans": "Helvetica Neue, Helvetica, Arial, sans-serif",
    "mono": "SF Mono, Menlo, Consolas, DejaVu Sans Mono, monospace",
    "serif": "Georgia, Times New Roman, serif",
}
MONO = FONTS["mono"]
GROUNDS = {
    "ink": ("#121318", "#1b1d24", "#121318"),
    "sky": ("#2f6fd0", "#76b8ff", "#ffd3a1"),
    "night": ("#0d1230", "#2c2670", "#6d4fc7"),
    "ember": ("#9a3412", "#ea580c", "#fdba74"),
}
INK = "#ffffff"
SOFT = "#ffffffb3"
GOLD = "#f6b93b"
BLUE = "#7fb0ff"
RED = "#ff7b7b"
SWAPS = {
    "sky": {BLUE: INK, GOLD: "#fff3c4"},
    "ember": {BLUE: INK, GOLD: "#fff3c4"},
    "clear": {BLUE: INK, SOFT: INK},
}
COURSE_INK = ("#7fb0ff", "#ff9f6b", "#5fd3a5", "#f6c453", "#f28dbb", "#9be36b", "#b4a7ff")


def _fit(text: str, width: float, size: int, least: int = 30, mono: bool = False) -> int:
    """The size at which `text` fits `width`: letters average a little over half their size in a
    sans, three fifths in a mono, so a long title is drawn smaller rather than cut."""
    per = 0.62 if mono else 0.56
    return max(least, min(size, int(width / (per * max(1, len(text))))))


def _wrap(text: str, chars: int, lines: int) -> list[str]:
    """`text` in at most `lines` lines of about `chars` letters, the last ending in "…" if cut."""
    words, out, line = text.split(), [], ""
    for word in words:
        if len(line) + len(word) + (1 if line else 0) <= chars or not line:
            line = f"{line} {word}".strip()
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: max(1, chars - 1)].rstrip() + "…"
    return [w if len(w) <= chars + 4 else w[: chars + 3] + "…" for w in out]


def _short(text: str, chars: int) -> str:
    return text if len(text) <= chars else text[: chars - 1].rstrip() + "…"


def _t(
    x: float,
    y: float,
    text: str,
    size: int,
    *,
    weight: int = 400,
    fill: str = INK,
    anchor: str = "start",
    family: str = "",
    spacing: float = 0,
) -> str:
    font = f' font-family="{family}"' if family else ""
    tracking = f' letter-spacing="{spacing}"' if spacing else ""
    return (
        f'<text x="{x:.0f}" y="{y:.0f}"{font} font-size="{size}" font-weight="{weight}" fill="{fill}"'
        f' text-anchor="{anchor}"{tracking}>{escape(text)}</text>'
    )


def _line(x1: float, y1: float, x2: float, y2: float, opacity: float, width: int = 3, dash: str = "") -> str:
    dashes = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#ffffff"'
        f' stroke-opacity="{opacity}" stroke-width="{width}"{dashes}/>'
    )


def _panel(x: float, y: float, w: float, h: float, opacity: float = 0.1) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="44" fill="#ffffff" opacity="{opacity}"/>'


def _head(recap: Mapping, kicker: str = "") -> str:
    """The title, up to two lines, and the day under it, from y 300."""
    lines = _wrap(recap["title"].upper(), 18, 2)
    size = min(_fit(max(lines, key=len), 900, 96), 96)
    out = [_t(90, 330 + i * (size + 8), line, size, weight=800) for i, line in enumerate(lines)]
    below = 330 + len(lines) * (size + 8) + 24
    out.append(
        _t(90, below, (kicker or recap["day"]).upper(), 34, weight=600, fill=BLUE, family=MONO, spacing=2)
    )
    return "".join(out)


def _foot(recap: Mapping) -> str:
    who = f"@{recap['handle']} · {service.APP_NAME}" if recap["handle"] else service.APP_NAME
    return _t(540, 1740, who, 40, weight=700, anchor="middle", fill=SOFT) + _t(
        540, 1790, _("a memory model's estimate"), 28, anchor="middle", fill=SOFT
    )


def _receipt(recap: Mapping) -> str:
    """A till's receipt (a gym log's "BBD BEN BACK DAY" slip): a row a course, its answers and
    memory days, the day's sums, the total, and a barcode of the answers, on a strip of paper as
    long as what it says, its two ends torn."""
    x0, x1, top = 150, 930, 300
    out: list[str] = []
    lines = _wrap(recap["title"].upper(), 20, 2)
    y = top + 100
    for line in lines:
        out.append(_t(540, y, line, _fit(line, 760, 76, mono=True), weight=700, anchor="middle", family=MONO))
        y += 82
    out.append(_t(540, y, recap["day"].upper(), 30, anchor="middle", fill=BLUE, family=MONO))
    y += 60

    def rule(y: float) -> str:
        return _line(x0, y, x1, y, 0.45, dash="12 10")

    out.append(rule(y))
    y += 64
    out.append(_t(x0, y, _("ANSWERS"), 28, fill=BLUE, family=MONO))
    out.append(_t(x0 + 190, y, _("COURSE"), 28, fill=BLUE, family=MONO))
    out.append(_t(x1, y, _("DAYS"), 28, fill=BLUE, family=MONO, anchor="end"))
    for c in recap["courses"][:6]:
        y += 58
        out.append(_t(x0, y, str(c["answers"]), 34, family=MONO))
        out.append(_t(x0 + 190, y, _short(c["course"], 20), 34, family=MONO))
        out.append(_t(x1, y, f"+{c['added']}", 34, family=MONO, anchor="end"))
    y += 50
    out.append(rule(y))
    rows = []
    if recap["answers"]:
        rows.append((_("RECALLED"), f"{recap['recalled']}/{recap['answers']} · {recap['rate']}%"))
    if recap["minutes"]:
        rows.append((_("FOCUS"), recap["focus"].upper()))
    if recap["hardest"]:
        rows.append((_("HARDEST"), f"{recap['hardest']['chance']}%"))
    for label, value in rows:
        y += 56
        out.append(_t(x0, y, label, 32, family=MONO))
        out.append(_t(x1, y, value, 32, family=MONO, anchor="end"))
    y += 80
    out.append(_t(x0, y, _("TOTAL"), 46, weight=800, family=MONO))
    total = _n("+{n} DAY", "+{n} DAYS", recap["added"])
    out.append(_t(x1, y, total, 46, weight=800, family=MONO, anchor="end"))
    y += 46
    out.append(rule(y))
    # A barcode of the day's answers, in turn: a thick bar a recall, a thin one a miss, the run
    # repeated to the strip's width.
    marks = list(recap["marks"]) or [True]
    bx, k = 200, 0
    while bx < 880:
        width = 10 if marks[k % len(marks)] else 4
        out.append(f'<rect x="{bx}" y="{y + 50}" width="{width}" height="110" fill="#ffffff"/>')
        bx += width + (6 if k % 3 else 10)
        k += 1
    y += 210
    out.append(
        _t(540, y, _("THANK YOU FOR STUDYING"), 26, anchor="middle", fill=SOFT, family=MONO, spacing=3)
    )
    bottom = min(y + 60, 1640)
    # The paper: its sides straight, its ends torn in teeth of 20 px.
    teeth = 43
    upper = " ".join(f"{110 + 20 * i} {top + (0 if i % 2 else 12)}" for i in range(teeth + 1))
    lower = " ".join(f"{970 - 20 * i} {bottom - (0 if i % 2 else 12)}" for i in range(teeth + 1))
    paper = f'<polygon points="{upper} {lower}" fill="#ffffff" opacity="0.09"/>'
    return paper + "".join(out)


def _total(recap: Mapping) -> str:
    out = [_head(recap)]
    number = f"+{recap['added']}"
    out.append(_t(90, 820, number, _fit(number, 760, 280, mono=True), weight=800, family=MONO))
    out.append(
        _t(90, 900, _n("memory day gained", "memory days gained", recap["added"]), 52, weight=600, fill=SOFT)
    )
    top = 990
    shown = recap["courses"][:5]
    out.append(_panel(90, top, 900, 140 + 80 * len(shown), 0.1))
    y = top + 90
    for c in shown:
        out.append(_t(140, y, _short(c["course"], 26), 40, fill=SOFT))
        out.append(_t(940, y, f"+{c['added']}", 44, weight=700, anchor="end", family=MONO))
        y += 80
    out.append(_line(140, y - 46, 940, y - 46, 0.35, dash="10 10"))
    out.append(_t(140, y + 6, _("TOTAL"), 42, weight=800, family=MONO))
    out.append(_t(940, y + 6, f"+{recap['added']}", 46, weight=800, anchor="end", family=MONO))
    return "".join(out)


def _hardest(recap: Mapping) -> str:
    h = recap["hardest"]
    out = [_head(recap, _("The hardest recall").upper())]
    number = f"{h['chance']}%"
    out.append(_t(90, 940, number, 300, weight=800, fill=GOLD, family=MONO))
    out.append(_t(90, 1020, _("recalled when the model gave it this chance"), 42, fill=GOLD))
    lines = _wrap(h["what"], 30, 4)
    out.append(_panel(90, 1090, 900, 130 + 66 * len(lines), 0.1))
    out.append(_t(140, 1170, _short(h["course"], 34).upper(), 30, fill=SOFT, family=MONO, spacing=2))
    for i, line in enumerate(lines):
        out.append(_t(140, 1240 + i * 66, line, 46, weight=600))
    return "".join(out)


def _curve(recap: Mapping) -> str:
    points = recap["curve"][:60]
    out = [_head(recap)]
    out.append(_panel(90, 640, 900, 860, 0.1))
    out.append(_t(140, 730, _("CHANCE OF RECALL AT EACH ANSWER"), 30, fill=SOFT, family=MONO, spacing=1))
    out.append(_t(140, 850, str(recap["answers"]), 110, weight=800, family=MONO))
    out.append(
        _t(
            940,
            840,
            _("{recalled} of {n} recalled", recalled=recap["recalled"], n=recap["answers"]),
            34,
            fill=SOFT,
            anchor="end",
        )
    )
    left, right, top, bottom = 150, 930, 940, 1340
    out.append(_line(left, bottom, right, bottom, 0.4))
    out.append(_line(left, top, right, top, 0.15, 2, "8 10"))
    out.append(_t(left, top - 16, "100%", 26, fill=SOFT, family=MONO))
    out.append(_t(left, bottom + 44, "0%", 26, fill=SOFT, family=MONO))
    step = (right - left) / max(1, len(points) - 1)
    xy = [(left + i * step, bottom - (bottom - top) * p["chance"]) for i, p in enumerate(points)]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}" for i, (x, y) in enumerate(xy))
    out.append(
        f'<path d="{path}" fill="none" stroke="{BLUE}" stroke-width="7"'
        ' stroke-linejoin="round" stroke-linecap="round"/>'
    )
    for (x, y), p in zip(xy, points, strict=True):
        if p["recalled"]:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="{BLUE}"/>')
        else:
            out.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="#121318" stroke="{RED}" stroke-width="6"/>'
            )
    out.append(_t(left, 1440, _("● recalled   ○ forgotten"), 30, fill=SOFT))
    return "".join(out)


def _tiles(recap: Mapping) -> str:
    out = [_head(recap)]
    tiles = [
        (str(recap["answers"]), _("answers")),
        (f"{recap['rate']}%", _("recalled")),
        (recap["focus"], _("of focus"))
        if recap["focus"]
        else (f"{recap['hardest']['chance']}%", _("hardest recall"))
        if recap["hardest"]
        else (str(len(recap["courses"])), _n("course", "courses", len(recap["courses"]))),
        (f"+{recap['added']}", _("memory days")),
    ]
    for i, (value, label) in enumerate(tiles):
        x = 90 + (i % 2) * 460
        y = 660 + (i // 2) * 420
        out.append(_panel(x, y, 440, 390, 0.11))
        out.append(
            _t(
                x + 220,
                y + 215,
                value,
                _fit(value, 380, 130, mono=True),
                weight=800,
                anchor="middle",
                family=MONO,
            )
        )
        out.append(_t(x + 220, y + 300, label, 40, anchor="middle", fill=SOFT))
    if recap["streak"]:
        out.append(
            _t(
                90,
                1560,
                _n("{n} day in a row", "{n} days in a row", recap["streak"]),
                44,
                weight=700,
                fill=GOLD,
            )
        )
    return "".join(out)


def _split(recap: Mapping) -> str:
    out = [_head(recap)]
    cx, cy, r = 540, 960, 250
    total = sum(c["answers"] for c in recap["courses"]) or 1
    angle = -math.pi / 2
    for i, c in enumerate(recap["courses"][:7]):
        sweep = 2 * math.pi * c["answers"] / total
        end = angle + max(sweep - 0.06, 0.01)
        x0, y0 = cx + r * math.cos(angle), cy + r * math.sin(angle)
        x1, y1 = cx + r * math.cos(end), cy + r * math.sin(end)
        large = 1 if end - angle > math.pi else 0
        out.append(
            f'<path d="M{x0:.1f} {y0:.1f} A{r} {r} 0 {large} 1 {x1:.1f} {y1:.1f}" fill="none"'
            f' stroke="{COURSE_INK[i % len(COURSE_INK)]}" stroke-width="56" stroke-linecap="butt"/>'
        )
        angle += sweep
    out.append(_t(cx, cy + 20, str(recap["answers"]), 120, weight=800, anchor="middle", family=MONO))
    out.append(_t(cx, cy + 80, _("answers"), 40, anchor="middle", fill=SOFT))
    y = 1300
    for i, c in enumerate(recap["courses"][:4]):
        out.append(f'<circle cx="112" cy="{y - 14}" r="14" fill="{COURSE_INK[i % len(COURSE_INK)]}"/>')
        out.append(_t(146, y, _short(c["course"], 26), 40))
        out.append(_t(990, y, f"{c['share']}%", 44, weight=800, anchor="end", family=MONO))
        y += 66
    return "".join(out)


CARDS = {
    "receipt": _receipt,
    "total": _total,
    "hardest": _hardest,
    "curve": _curve,
    "tiles": _tiles,
    "split": _split,
}


def recap_card(recap: Mapping, kind: str, ground: str, font: str) -> str:
    """One recap card as an SVG document: `kind` of `service.RECAP_KINDS`, on `ground`, in `font`."""
    family = FONTS.get(font, FONTS["sans"])
    if ground == "clear":
        # No ground: a sticker to lay over the student's own photo in the story; the words keep a
        # soft shadow so they read on any picture.
        back = (
            '<defs><filter id="lift" x="-10%" y="-10%" width="120%" height="120%">'
            '<feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#000000" flood-opacity="0.55"/>'
            "</filter></defs>"
        )
        style = ' filter="url(#lift)"'
    else:
        stops = GROUNDS.get(ground, GROUNDS["ink"])
        back = (
            '<defs><linearGradient id="g" x1="0" y1="0" x2="0.35" y2="1">'
            f'<stop offset="0" stop-color="{stops[0]}"/><stop offset="0.55" stop-color="{stops[1]}"/>'
            f'<stop offset="1" stop-color="{stops[2]}"/></linearGradient></defs>'
            f'<rect width="{W}" height="{H}" fill="url(#g)"/>'
        )
        style = ""
    body = CARDS.get(kind, _tiles)(recap) + _foot(recap)
    # On a light ground the blue and the gold read poorly: they turn white and pale gold there.
    for ink, instead in SWAPS.get(ground, {}).items():
        body = body.replace(f'"{ink}"', f'"{instead}"')
    label = escape(f"{recap['title']} · {recap['day']}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"'
        f' aria-label="{label}">{back}<g font-family="{family}"{style}>{body}</g></svg>'
    )


def kinds_ready(recap: Mapping, kinds: Sequence[str]) -> list[str]:
    return [k for k in kinds if service.recap_ready(recap, k)]
