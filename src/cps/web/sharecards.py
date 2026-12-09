"""D224: the last session's share card, 1080 by 1920 as stories ask, in the scenes the owner chose
from a board: a desk, a library, a night, a receipt, the numbers alone; and "photo", the words
alone over a clear ground that the device lays on the student's own picture (the picture never
leaves it).

Every scene keeps one plan, so nothing overlaps by construction: the words in one band (y 250 to
about 1040), the scene's objects only below it, and nothing where a story's own buttons sit (the
top 250 and the bottom 340). What the card says comes from `service.showoff_view`; every word goes
through `_()`. An SVG drawn as a picture loads no font, so the phone draws it in its own sans.
"""

from __future__ import annotations

from collections.abc import Mapping

from markupsafe import escape

from cps import service

# Invariant 11: the web package reaches the rest of the app through `service` alone.
_ = service.translate
_n = service.translate_plural

W, H = 1080, 1920
FONT = "Plus Jakarta Sans, Helvetica Neue, Arial, sans-serif"
FLAME = (
    "M12 2c2.6 3.6 6 6.4 6 11a6 6 0 0 1-12 0c0-2.6 1.4-4.4 2.6-5.6.2 2 1.2 3.2 2.4 3.6C10.6 8.2 11.2 5 12 2z",
    "M12 12c1.3 1.6 2.6 2.8 2.6 4.6a2.6 2.6 0 0 1-5.2 0c0-1.2.8-2 1.4-2.6.4 1 .8 1.3 1.2 1.4 0-1.2 0-2.2 0-3.4z",
)


def fit(text: str, width: float, size: int, least: int = 28) -> int:
    """The font size at which `text` fits `width`: a sans's letters average a little over half
    its size, so a long course name is drawn smaller rather than cut."""
    return max(least, min(size, int(width / (0.56 * max(1, len(text))))))


def _flame(x: float, y: float, size: float, colour: str) -> str:
    scale = size / 24
    return (
        f'<g transform="translate({x} {y}) scale({scale:.3f})"><path d="{FLAME[0]}" fill="{colour}"/>'
        f'<path d="{FLAME[1]}" fill="#ffd27a"/></g>'
    )


def _stats(card: Mapping) -> list[tuple[str, str]]:
    out = [(_("Time"), card["duration"])]
    if card["answered"]:
        out.append((_("Recalled"), f"{card['recalled']}/{card['answered']}"))
    if card["added"]:
        out.append((_("Memory"), _n("+{n} day", "+{n} days", card["added"])))
    return out


def _what(card: Mapping) -> str:
    if card["rank"]:
        return _("Memory rank: {rank}", rank=card["rank"]["name"])
    return _("Timed with Focus") if card["timed"] else _("From the diary")


def _signature(handle: str) -> str:
    return f"@{handle} · {service.APP_NAME}" if handle else service.APP_NAME


def _band(
    card: Mapping, handle: str, streak: int, ink: str, soft: str, accent: str, x: int = 90, y: int = 300
) -> str:
    """The words every scene shares, from `y` down to about `y` + 690."""
    course = card["course"] or _("Study")
    kicker = f"{_('Study session')} · {card['day']}".upper()
    cols = []
    for i, (label, value) in enumerate(_stats(card)):
        cx = x + i * 310
        cols.append(
            f'<text x="{cx}" y="{y + 330}" font-size="30" font-weight="600" fill="{soft}">{escape(label)}</text>'
            f'<text x="{cx}" y="{y + 410}" font-size="{fit(value, 290, 76)}" font-weight="800" fill="{ink}">{escape(value)}</text>'
        )
    foot = ""
    if streak:
        foot += _flame(x, y + 560, 44, accent) + (
            f'<text x="{x + 58}" y="{y + 596}" font-size="36" font-weight="800" fill="{ink}">'
            f"{escape(_n('{n} day in a row', '{n} days in a row', streak))}</text>"
        )
    foot += (
        f'<text x="{x + 900}" y="{y + 596}" font-size="32" font-weight="600" fill="{soft}" text-anchor="end">'
        f"{escape(_signature(handle))}</text>"
    )
    return (
        f'<g font-family="{FONT}"><text x="{x}" y="{y + 10}" font-size="30" font-weight="800" fill="{accent}">'
        f"{escape(kicker)}</text>"
        f'<text x="{x}" y="{y + 130}" font-size="{fit(course, 900, 104)}" font-weight="800" fill="{ink}">{escape(course)}</text>'
        f'<text x="{x}" y="{y + 200}" font-size="{fit(_what(card), 900, 38)}" font-weight="500" fill="{soft}">'
        f"{escape(_what(card))}</text>{''.join(cols)}{foot}</g>"
    )


def _scrim(colour: str) -> str:
    return (
        '<defs><linearGradient id="scrim" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{colour}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/>'
        f'</linearGradient></defs><rect width="{W}" height="1150" fill="url(#scrim)"/>'
    )


def _desk(card, handle, streak):
    lines = "".join(
        f'<path d="M0 {1200 + i * 90}C300 {1190 + i * 90} 700 {1215 + i * 90} 1080 {1200 + i * 90}" '
        'stroke="#000" stroke-opacity=".08" stroke-width="4" fill="none"/>'
        for i in range(8)
    )
    rules = "".join(
        f'<line x1="180" y1="{1310 + i * 36}" x2="540" y2="{1310 + i * 36}" stroke="#466eb4" stroke-opacity=".28" stroke-width="3"/>'
        for i in range(13)
    )
    return (
        '<defs><linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#cdb18c"/>'
        '<stop offset="1" stop-color="#b8935f"/></linearGradient><linearGradient id="wood" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#8b6440"/><stop offset="1" stop-color="#6e4c2e"/></linearGradient>'
        '<radialGradient id="lamp" cx=".8" cy=".05" r=".6"><stop offset="0" stop-color="#fff0cd" stop-opacity=".75"/>'
        '<stop offset="1" stop-color="#fff0cd" stop-opacity="0"/></radialGradient></defs>'
        f'<rect width="{W}" height="{H}" fill="url(#wall)"/><rect width="{W}" height="{H}" fill="url(#lamp)"/>'
        f'<rect y="1140" width="{W}" height="{H - 1140}" fill="url(#wood)"/>{lines}'
        f'<g transform="rotate(-8 360 1520)"><rect x="150" y="1250" width="420" height="540" rx="10" fill="#fbf7ee"/>{rules}</g>'
        '<ellipse cx="820" cy="1420" rx="150" ry="150" fill="#f2efe9"/><ellipse cx="820" cy="1420" rx="104" ry="104" fill="#3b2418"/>'
        '<path d="M960 1400c40 0 60 30 40 60" stroke="#f2efe9" stroke-width="22" fill="none" stroke-linecap="round"/>'
        + _scrim("#28180a")
        + _band(card, handle, streak, "#ffffff", "#fff5ea", "#ffd2a8")
    )


def _library(card, handle, streak):
    colours = [
        "#a14a3a",
        "#3a6a8a",
        "#c9a24a",
        "#4a7a4a",
        "#7a4a8a",
        "#d4d0c4",
        "#8a5a3a",
        "#2f5a74",
        "#b5753a",
    ]
    books = []
    for row, base in enumerate((1440, 1800)):
        x, i = 60, row * 3
        while x < 1000:
            w, h = 64 + (i * 37) % 40, 210 + (i * 53) % 90
            books.append(
                f'<rect x="{x}" y="{base - h}" width="{w}" height="{h}" rx="6" fill="{colours[i % len(colours)]}"/>'
            )
            books.append(
                f'<rect x="{x + 10}" y="{base - h + 30}" width="{w - 20}" height="10" fill="#fff" fill-opacity=".35"/>'
            )
            x += w + 8
            i += 1
    shelves = "".join(f'<rect x="0" y="{y}" width="{W}" height="26" fill="#5b4433"/>' for y in (1440, 1800))
    return (
        '<defs><linearGradient id="lw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3d2f25"/>'
        '<stop offset="1" stop-color="#2a201a"/></linearGradient></defs>'
        f'<rect width="{W}" height="{H}" fill="url(#lw)"/>{shelves}{"".join(books)}'
        + _band(card, handle, streak, "#ffffff", "#efe6dc", "#f0b98a")
    )


def _night(card, handle, streak):
    rules = "".join(
        f'<line x1="140" y1="{1350 + i * 34}" x2="540" y2="{1350 + i * 34}" stroke="#466eb4" stroke-opacity=".3" stroke-width="3"/>'
        for i in range(10)
    )
    return (
        '<defs><linearGradient id="nw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b1a2a"/>'
        '<stop offset="1" stop-color="#0e0d16"/></linearGradient><radialGradient id="ng" cx=".85" cy=".08" r=".55">'
        '<stop offset="0" stop-color="#ffce82" stop-opacity=".6"/><stop offset="1" stop-color="#ffce82" stop-opacity="0"/>'
        "</radialGradient></defs>"
        f'<rect width="{W}" height="{H}" fill="url(#nw)"/><rect width="{W}" height="{H}" fill="url(#ng)"/>'
        f'<rect y="1200" width="{W}" height="{H - 1200}" fill="#241a12"/>'
        f'<g transform="rotate(-6 330 1500)"><rect x="110" y="1300" width="460" height="400" rx="10" fill="#efe9dc"/>{rules}</g>'
        '<rect x="640" y="1280" width="380" height="260" rx="18" fill="#141a2a"/><rect x="660" y="1300" width="340" height="220" rx="8" fill="#2a3550"/>'
        '<rect x="600" y="1540" width="460" height="26" rx="10" fill="#3a3f4a"/>'
        + _band(card, handle, streak, "#ffffff", "#d9dbe6", "#ffc98a")
    )


def _receipt(card, handle, streak):
    rows = [(card["course"] or _("Study"), card["duration"])]
    if card["answered"]:
        rows.append((_("Self-tests recalled"), f"{card['recalled']}/{card['answered']}"))
    if card["added"]:
        rows.append((_("Memory days"), f"+{card['added']}"))
    if card["rank"]:
        rows.append((_("Memory rank"), card["rank"]["name"]))
    y0 = 560
    lines = "".join(
        f'<text x="230" y="{y0 + i * 80}" font-size="{fit(a, 400, 44)}" font-weight="600" fill="#1f1e1c">{escape(a)}</text>'
        f'<text x="850" y="{y0 + i * 80}" font-size="44" font-weight="700" fill="#1f1e1c" text-anchor="end">{escape(b)}</text>'
        for i, (a, b) in enumerate(rows)
    )
    end = y0 + len(rows) * 80 - 20
    total = ""
    if streak:
        total = (
            f'<text x="230" y="{end + 90}" font-size="54" font-weight="800" fill="#1f1e1c">{escape(_("Streak"))}</text>'
            f'<text x="850" y="{end + 90}" font-size="54" font-weight="800" fill="#cc420c" text-anchor="end">'
            f"{escape(_n('{n} day', '{n} days', streak))}</text>"
        )
    # The receipt is as long as what it lists: the barcode under the last line, the tear under it.
    bars_y = end + (170 if streak else 80)
    bars = "".join(
        f'<rect x="{240 + i * 15}" y="{bars_y}" width="{(4, 8, 4, 12, 4, 6)[i % 6]}" height="110" fill="#1f1e1c"/>'
        for i in range(40)
    )
    tear = bars_y + 270
    teeth = " ".join(f"{920 - i * 38},{tear + (18 if i % 2 else 0)}" for i in range(21))
    return (
        '<defs><linearGradient id="rbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff8a52"/>'
        '<stop offset="1" stop-color="#cc420c"/></linearGradient></defs>'
        f'<rect width="{W}" height="{H}" fill="url(#rbg)"/>'
        f'<g transform="rotate(-2 540 900)" font-family="{FONT}"><polygon points="160,260 920,260 {teeth}" fill="#fbfaf6"/>'
        f'<text x="540" y="370" font-size="50" font-weight="800" fill="#1f1e1c" text-anchor="middle">{escape(service.APP_NAME.upper())}</text>'
        f'<text x="540" y="430" font-size="34" fill="#74726c" text-anchor="middle">{escape(_("Study session"))} · {escape(card["day"])}</text>'
        '<line x1="230" y1="480" x2="850" y2="480" stroke="#b9b5ab" stroke-width="4" stroke-dasharray="14 10"/>'
        f'{lines}<line x1="230" y1="{end}" x2="850" y2="{end}" stroke="#b9b5ab" stroke-width="4" stroke-dasharray="14 10"/>'
        f'{total}{bars}<text x="540" y="{bars_y + 180}" font-size="34" fill="#74726c" text-anchor="middle">{escape(_signature(handle))}</text></g>'
    )


def _numbers(card, handle, streak):
    course = _("of {course}", course=card["course"]) if card["course"] else _("of study")
    out = [
        f'<rect width="{W}" height="{H}" fill="#0e1013"/><g font-family="{FONT}">',
        f'<text x="90" y="420" font-size="44" font-weight="600" fill="#a3a7af">{escape(card["day"])}</text>',
        f'<text x="84" y="660" font-size="{fit(card["duration"], 900, 250)}" font-weight="800" fill="#ff6a2b">{escape(card["duration"])}</text>',
        f'<text x="90" y="740" font-size="{fit(course, 900, 44)}" font-weight="600" fill="#a3a7af">{escape(course)}</text>',
    ]
    y = 740  # each block under the one before, so a session without self-tests leaves no hole
    if card["answered"]:
        out.append(
            f'<text x="84" y="{y + 270}" font-size="200" font-weight="800" fill="#f1f2f4">{card["recalled"]}/{card["answered"]}</text>'
            f'<text x="90" y="{y + 350}" font-size="44" font-weight="600" fill="#a3a7af">{escape(_("self-tests recalled"))}</text>'
        )
        y += 350
    if streak:
        out.append(
            _flame(90, y + 120, 92, "#ff6a2b")
            + f'<text x="200" y="{y + 200}" font-size="96" font-weight="800" fill="#ff8a52">{streak}</text>'
            + f'<text x="{200 + 62 * len(str(streak)) + 24}" y="{y + 200}" font-size="44" font-weight="600" fill="#a3a7af">'
            f"{escape(_n('day in a row', 'days in a row', streak))}</text>"
        )
        y += 200
    out.append(
        f'<text x="990" y="{max(y + 130, 1100)}" font-size="32" font-weight="600" fill="#a3a7af" text-anchor="end">{escape(_signature(handle))}</text></g>'
    )
    return "".join(out)


def _photo(card, handle, streak):
    """The words on a light card over a clear ground: the device draws the student's picture
    under it, so the words read over any photo, a page of notes as well as a view."""
    return (
        '<rect x="60" y="250" width="960" height="720" rx="40" fill="#fffdf5" fill-opacity=".92"/>'
        + _band(card, handle, streak, "#1f1e1c", "#55524c", "#cc420c", x=110, y=320)
    )


SCENES = {
    "desk": _desk,
    "library": _library,
    "night": _night,
    "receipt": _receipt,
    "numbers": _numbers,
    "photo": _photo,
}


def session_card(card: Mapping, style: str, handle: str, streak: int) -> str:
    """The session's card as an SVG document, in `style` (one of `service.SHOW_STYLES`)."""
    body = SCENES.get(style, _desk)(card, handle, streak)
    label = escape(f"{_('Study session')} · {card['course']} · {card['duration']}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-label="{label}">{body}</svg>'
    )


# D226: the map as a card, "My sky": the words in the band, the constellations under them, as
# the page draws them (`charts.constellations`, given here at the card's scale), in the metals'
# and the courses' colours of the dark look, since an SVG drawn as a picture reads no stylesheet.
SKY_TOP = 640  # where the constellations start, under the words
SKY_ROOM = 1580 - SKY_TOP  # their height at most, above the story's buttons
STAR_INK = {
    "bronze": "#e0a877",
    "silver": "#d5dce6",
    "gold": "#f2c14e",
    "ice": "#7dd3fc",
    "mastery": "#c4b5fd",
    None: "#9aa0ad",
}
COURSE_INK = ("#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9")


def sky_card(sky: Mapping, geo: Mapping, handle: str, streak: int) -> str:
    """The map as an SVG document of 1080 by 1920."""
    dx = (W - geo["width"]) / 2
    s = geo["width"] / 360
    dust = "".join(
        f'<circle cx="{x + dx:.0f}" cy="{y + SKY_TOP:.0f}" r="{0.8 * s:.1f}" fill="#ffffff" fill-opacity=".35"/>'
        for x, y in geo["dust"]
    )
    figs = []
    for course, g in zip(sky["courses"], geo["courses"], strict=True):
        ink = COURSE_INK[course["color"] % len(COURSE_INK)] if course["color"] is not None else "#9aa0ad"
        if g["line"]:
            points = " ".join(
                f"{float(a) + dx:.1f},{float(b) + SKY_TOP:.1f}"
                for a, b in (p.split(",") for p in g["line"].split())
            )
            figs.append(
                f'<polyline points="{points}" fill="none" stroke="{ink}" stroke-width="{1.2 * s:.1f}" stroke-opacity=".7"/>'
            )
        for star, p in zip(course["stars"], g["stars"], strict=True):
            x, y, r = p["x"] + dx, p["y"] + SKY_TOP, p["r"]
            if not star["tested"]:
                figs.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="none" stroke="#ffffff" stroke-opacity=".35" stroke-width="{s:.1f}"/>'
                )
                continue
            colour = STAR_INK[star["tier"]]
            core = ".55" if star["pale"] else "1"
            if star["few"]:
                figs.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 2.6 * s:.1f}" fill="none" stroke="{colour}" '
                    f'stroke-width="{s:.1f}" stroke-dasharray="{2 * s:.1f} {2 * s:.1f}" stroke-opacity=".85"/>'
                )
            else:
                figs.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 2.6:.1f}" fill="{colour}" fill-opacity=".18"/>'
                )
            figs.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{colour}" fill-opacity="{core}"/>'
            )
        lx, ly = g["label"]
        figs.append(
            f'<text x="{lx + dx:.1f}" y="{ly + SKY_TOP:.1f}" font-size="{13 * s:.0f}" font-weight="800" '
            f'fill="#e9eaf2">{escape(g["name"])}</text>'
        )
    lit = _("{lit} stars lit of {total}", lit=sky["lit"], total=sky["total"])
    words = (
        f'<text x="90" y="330" font-size="34" font-weight="800" fill="#ffb08a" letter-spacing="3">'
        f"{escape(_('My sky').upper())}</text>"
        f'<text x="90" y="430" font-size="{fit(lit, 900, 84, 48)}" font-weight="800" fill="#f1f2f4">{escape(lit)}</text>'
    )
    if streak:
        words += _flame(90, 474, 44, "#ff6a2b") + (
            f'<text x="148" y="510" font-size="38" font-weight="700" fill="#f1f2f4">'
            f"{escape(_n('{n} day in a row', '{n} days in a row', streak))}</text>"
        )
    words += f'<text x="90" y="580" font-size="32" font-weight="600" fill="#c9cbd6">{escape(_signature(handle))}</text>'
    body = (
        '<defs><radialGradient id="sk" cx=".5" cy=".35" r=".9"><stop offset="0" stop-color="#1d1f44"/>'
        '<stop offset="1" stop-color="#07080f"/></radialGradient></defs>'
        f'<rect width="{W}" height="{H}" fill="url(#sk)"/>{dust}<g font-family="{FONT}">{"".join(figs)}{words}</g>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-label="{escape(_("My sky"))} · {escape(lit)}">{body}</svg>'
    )
