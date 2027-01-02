"""
Each tip said in two small drawings (DECISIONS.md D404): what one does by habit, and what the research found works
better, side by side in the tips' stories. The owner, on 2027-01-01: the tips had "lost their purpose of being
understood at a glance", and of three ideas drawn the one chosen was a tip a screen "because it takes in the other
two": instead of this, that; and do it now.

Each is drawn on a 120 by 100 grid, with its ground at 90, from the same pieces and the same colours as the covers
(D164, D168): whole objects in filled colours, never outlined, and no words or numbers to translate. The first of a
pair is greyed by the style sheet (`.tip-not`), never by a filter: a phone repaints a filter at every frame.
Where the two are of one kind (a week, a row of nights, a cup), only what changes is drawn apart, so the eye finds it.
"""

from __future__ import annotations

import math

from markupsafe import Markup

from .covers import (
    _arrow,
    _book_closed,
    _book_open,
    _check,
    _clock,
    _cloud,
    _lines,
    _moon,
    _n,
    _pencil,
    _person,
    _plant,
    _question,
    _shadow,
    _sheet,
    _sparkle,
    _star,
    _sun,
)


def _at(x: float, y: float, s: float, inner: str) -> str:
    """A piece moved and scaled."""
    return f'<g transform="translate({_n(x)} {_n(y)}) scale({_n(s)})">{inner}</g>'


def _week(filled: str, head: str = "a", arcs: str = "") -> str:
    """A week's page of five days: `filled` gives each day's sessions, "00005" or "11010"."""
    out = [_shadow(60, 92, 48), _sheet(10, 20, 100, 68, 9)]
    out.append(f'<path d="M10 29a9 9 0 0 1 9-9h82a9 9 0 0 1 9 9v8H10z" class="{head}"/>')
    out.append('<path d="M34 14v12M86 14v12" class="tl" stroke-width="5"/>')
    for i, n in enumerate(map(int, filled)):
        x = 15.5 + i * 18.5
        out.append(f'<rect x="{_n(x)}" y="46" width="15" height="36" rx="4.5" class="p2"/>')
        if n == 1:
            out.append(f'<circle cx="{_n(x + 7.5)}" cy="66" r="5.6" class="a"/>')
        out += [
            f'<rect x="{_n(x + 2)}" y="{_n(75.5 - 6.6 * k)}" width="11" height="5" rx="2" class="r"/>'
            for k in range(n)
            if n > 1
        ]
    return "".join(out) + (f'<path d="{arcs}" class="al" stroke-width="2.4"/>' if arcs else "")


def _shapes(row: str) -> str:
    """Exercises by their kind: rounds, squares and triangles, three to a row."""
    out = [_shadow(60, 91, 44, 3)]
    for i, kind in enumerate(row):
        x, y = 24 + (i % 3) * 36, 32 + (i // 3) * 40
        out.append(
            {
                "o": f'<circle cx="{x}" cy="{y}" r="14" class="a"/>',
                "s": f'<rect x="{x - 13}" y="{y - 13}" width="26" height="26" rx="5.5" class="r"/>',
                "t": f'<path d="M{x} {y - 15.5}l16.500 28.500h-33z" class="y"/>'.replace("500", "5"),
            }[kind]
        )
    return "".join(out)


def _card(inner: str, back: str = "a3") -> str:
    """A flashcard with another behind it."""
    return (
        _shadow(58, 92, 42)
        + f'<rect x="20" y="16" width="84" height="62" rx="9" transform="rotate(7 62 46)" class="{back}"/>'
        + _sheet(14, 22, 88, 64, 10)
        + inner
    )


def _screen(x: float, y: float, w: float, h: float) -> str:
    """A lecture's screen on its legs."""
    return (
        f'<path d="M{_n(x + w * 0.34)} {_n(y + h)}l-8 16M{_n(x + w * 0.66)} {_n(y + h)}l8 16" class="tl" stroke-width="3"/>'
        + _sheet(x, y, w, h, 4)
        + f'<rect x="{_n(x - 4)}" y="{_n(y - 5)}" width="{_n(w + 8)}" height="6" rx="3" class="tf"/>'
    )


def _bubble(x: float, y: float, w: float, h: float, cls: str = "a") -> str:
    """Something said, its tail down to the left."""
    return (
        f'<path d="M{_n(x + 10)} {_n(y)}h{_n(w - 20)}a10 10 0 0 1 10 10v{_n(h - 20)}a10 10 0 0 1-10 10H{_n(x + 26)}l-12 12V{_n(y + h)}'
        f'h-4a10 10 0 0 1-10-10V{_n(y + 10)}a10 10 0 0 1 10-10z" class="{cls}"/>'
    )


def _nights(tops: tuple[int, ...]) -> str:
    """Nights side by side, each as long as it was slept."""
    out = ['<path d="M8 84h104" class="ln" stroke-width="2.4"/>']
    for i, top in enumerate(tops):
        x = 13 + i * 20
        out.append(f'<rect x="{x}" y="{top}" width="14" height="{84 - top}" rx="7" class="nt"/>')
        if 84 - top > 30:
            out.append(
                f'<circle cx="{x + 5}" cy="{top + 12}" r="1.5" class="wf"/><circle cx="{x + 9}" cy="{top + 22}" r="1.1" class="wf"/>'
            )
    return "".join(out)


def _cup(cx: float, top: float) -> str:
    """A mug seen from the side, steaming."""
    x = cx - 24
    return (
        _shadow(cx, top + 53, 32)
        + f'<path d="M{_n(x + 46)} {_n(top + 11)}h7a11 11 0 0 1 0 22h-7" class="p2l" stroke-width="6.5"/>'
        + f'<path d="M{_n(x)} {_n(top)}h48v32a18 18 0 0 1-18 18h-12a18 18 0 0 1-18-18z" class="p"/>'
        + f'<path d="M{_n(x)} {_n(top + 13)}h48v8H{_n(x)}z" class="a"/>'
        + f'<ellipse cx="{_n(cx)}" cy="{_n(top)}" rx="24" ry="5.5" class="br2"/>'
        + "".join(
            f'<path d="M{_n(cx + d)} {_n(top - 9)}c-3.500-4.500 3.500-8 0-12.500" class="ln" stroke-width="2.6"/>'.replace(
                "500", "5"
            )
            for d in (-11, 0, 11)
        )
    )


def _blocks(y: float, parts: tuple[tuple[int, str], ...]) -> str:
    """Work and its breaks along a line, each as long as it lasts."""
    x, out = 8.0, []
    for w, cls in parts:
        out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{w}" height="16" rx="6" class="{cls}"/>')
        x += w + 3
    return "".join(out)


def _brain(cx: float, cy: float, s: float) -> str:
    """A brain from above, its two halves."""
    return _at(
        cx - 83 * s,
        cy - 51 * s,
        s,
        '<path d="M70 64c-6-2-8-12-1-15 0-7 8-10 14-6 5-4 13-1 13 5 7 2 7 12 1 16-4 3-10 3-14 1-4 2-9 2-13-1z" class="pk"/>'
        '<path d="M83 43v21M76 51c3 1 5 0 7-3M90 51c-3 1-5 0-7-3M75 59c3-2 6-2 8 0M91 59c-3-2-6-2-8 0" class="pk2l" stroke-width="1.8"/>',
    )


def _cell(spots: str) -> str:
    """A nerve cell with its long arm, and the signals that reach it."""
    cx, cy, arms = 82, 48, []
    for deg, length in ((-95, 25), (-45, 25), (5, 21), (55, 25), (110, 25)):
        t = math.radians(deg)
        x, y = cx + length * math.cos(t), cy + length * math.sin(t)
        arms.append(f"M{cx} {cy}L{_n(x)} {_n(y)}")
        for turn in (-30, 30):
            u = math.radians(deg + turn)
            arms.append(f"M{_n(x)} {_n(y)}l{_n(8 * math.cos(u))} {_n(8 * math.sin(u))}")
    return (
        '<path d="M6 54C30 54 56 54 74 50" class="pkl" stroke-width="6"/>'
        + f'<path d="{"".join(arms)}" class="pkl" stroke-width="4.5"/>'
        + f'<circle cx="{cx}" cy="{cy}" r="15" class="pk"/><circle cx="{cx + 1}" cy="{cy - 1}" r="6.5" class="a2"/>'
        + spots
    )


def _boards(rows: tuple[tuple[float, str, int], ...]) -> str:
    """A post with its signs: each at a height, in a colour, to the right or the left."""
    out = [_shadow(60, 93, 22, 3), '<rect x="56" y="12" width="8" height="81" rx="3" class="br2"/>']
    for y, cls, way in rows:
        x, tip = (38, 92) if way > 0 else (82, 28)
        out.append(
            f'<path d="M{x} {_n(y)}H{tip}L{tip + way * 11} {_n(y + 9)}L{tip} {_n(y + 18)}H{x}z" class="{cls}"/>'
        )
        out.append(f'<path d="M{x + way * 10} {_n(y + 9)}h{way * 30}" class="wl" stroke-width="2.6"/>')
    return "".join(out)


def _knot(x: float, y: float) -> str:
    """A thought going round and round."""
    return f'<path d="M{_n(x)} {_n(y)}c8-14 28-10 24 2s-22 8-16-4 30-12 30 2-20 12-14 0 14-12 24-4" class="inkl" stroke-width="2.8"/>'


def _house() -> str:
    return (
        _shadow(60, 93, 42)
        + '<path d="M24 46h72v44a3 3 0 0 1-3 3H27a3 3 0 0 1-3-3z" class="p"/>'
        + '<path d="M78 46h18v44a3 3 0 0 1-3 3H78z" class="p2"/>'
        + '<path d="M60 12L14 48a4 4 0 0 0 3 6h86a4 4 0 0 0 3-6z" class="r"/>'
        + '<path d="M60 12l46 36a4 4 0 0 1-3 6H78z" class="r2"/>'
        + '<rect x="50" y="64" width="20" height="29" rx="3" class="br"/><circle cx="65.5" cy="79" r="1.8" class="y"/>'
        + '<rect x="31" y="62" width="13" height="13" rx="2" class="sk"/><rect x="76" y="62" width="13" height="13" rx="2" class="sk"/>'
    )


def _class() -> str:
    """The board, and you among the others."""
    return (
        _shadow(60, 94, 50, 3)
        + '<rect x="20" y="8" width="80" height="34" rx="4" class="br"/><rect x="24" y="12" width="72" height="26" rx="2" class="bd"/>'
        + '<path d="M32 20h26M32 28h18M74 20l9 9m0-9l-9 9" class="wl m" stroke-width="2.4"/>'
        + _person(25, 62, "pu", 1.15)
        + _person(95, 62, "sk", 1.15)
        + _person(60, 59, "a", 1.4)
        + '<rect x="6" y="82" width="108" height="10" rx="5" class="br"/><rect x="6" y="89" width="108" height="4" rx="2" class="br2"/>'
    )


def _bed() -> str:
    return (
        _moon(98, 20, 11)
        + _star(74, 14, 3.6)
        + _shadow(60, 94, 54)
        + '<rect x="6" y="40" width="9" height="52" rx="3.5" class="br"/><rect x="106" y="62" width="8" height="30" rx="3" class="br"/>'
        + '<rect x="10" y="74" width="100" height="12" rx="4" class="br2"/><rect x="13" y="63" width="96" height="13" rx="6" class="p"/>'
        + '<ellipse cx="29" cy="60" rx="13" ry="6.5" class="p2"/><circle cx="32" cy="52" r="8.5" class="sn"/>'
        + '<path d="M23.6 51a8.5 8.5 0 0 1 16.6-3c-5 .8-11 1.800-16.6 3z" class="hr"/>'.replace("800", "8")
        + '<path d="M42 61c14-11 38-10 66-2v16a4 4 0 0 1-4 4H46c-4 0-6-3-6-6z" class="a"/>'
        + '<path d="M40 68h68v7a4 4 0 0 1-4 4H46c-4 0-6-3-6-6z" class="a2"/>'
        + '<path d="M46 38h9l-9 9h9M62 24h7l-7 7h7" class="al" stroke-width="2.8"/>'
    )


def _shoe() -> str:
    return (
        _shadow(64, 92, 46)
        + _at(
            -8,
            -14,
            1.05,
            '<path d="M36 92c0-6 2-10 8-12l20-6 10-16c2-3 6-4 9-2l7 5c4 3 8 4 12 2l6-2c4 6 6 14 6 22v9z" class="a"/>'
            '<path d="M36 88h78v4c0 3-2 5-5 5H40c-2 0-4-2-4-4z" class="p"/><path d="M36 92h78" class="ln" stroke-width="2"/>'
            '<path d="M72 66l8 3M68 72l8 3M64 78l8 3" class="wl" stroke-width="2.4"/>',
        )
        + '<path d="M8 50h20M4 62h16M12 74h12" class="al m" stroke-width="3"/>'
    )


def _armchair() -> str:
    return (
        _shadow(60, 92, 42)
        + '<path d="M36 84v7M84 84v7" class="tl" stroke-width="5"/>'
        + '<path d="M32 30a14 14 0 0 1 14-14h28a14 14 0 0 1 14 14v36H32z" class="r"/>'
        + '<path d="M74 16a14 14 0 0 1 14 14v36H76V30c0-6-1-11-4-14z" class="r2"/>'
        + '<rect x="30" y="56" width="60" height="22" rx="6" class="r2"/><rect x="34" y="52" width="52" height="15" rx="7" class="r"/>'
        + '<rect x="18" y="46" width="18" height="38" rx="9" class="r"/><rect x="84" y="46" width="18" height="38" rx="9" class="r2"/>'
    )


def _burst(cx: float, cy: float, r: float) -> str:
    points = []
    for k in range(16):
        t = -math.pi / 2 + k * math.pi / 8
        rr = r if k % 2 == 0 else r * 0.64
        points.append(f"{_n(cx + rr * math.cos(t))} {_n(cy + rr * math.sin(t))}")
    d = f"M{'L'.join(points)}Z"
    return (
        f'<path d="{d}" class="y"/><path d="{d}" class="y2" transform="translate({_n(cx)} {_n(cy)}) scale(.62) translate({_n(-cx)} {_n(-cy)})"/>'
        f'<path d="M{_n(cx)} {_n(cy - r * 0.42)}v{_n(r * 0.4)}" class="wl" stroke-width="{_n(r * 0.17)}"/>'
        f'<circle cx="{_n(cx)}" cy="{_n(cy + r * 0.3)}" r="{_n(r * 0.11)}" class="wf"/>'
    )


def _cake() -> str:
    """A treat: a small cake in its paper."""
    return (
        _shadow(60, 93, 30)
        + '<path d="M36 58h48l-6 32a4 4 0 0 1-4 3H46a4 4 0 0 1-4-3z" class="br"/><path d="M66 58h18l-6 32a4 4 0 0 1-4 3h-9z" class="br2"/>'
        + '<path d="M30 58a12 12 0 0 1 7-20 24 24 0 0 1 46 0 12 12 0 0 1 7 20 8 8 0 0 1-8 4H38a8 8 0 0 1-8-4z" class="pk"/>'
        + '<path d="M44 46c4 4 10 4 14 0M60 36c4 3 9 3 12 0M66 52c4 3 9 3 12-1" class="pk2l" stroke-width="2.6"/>'
        + '<circle cx="60" cy="18" r="6.5" class="r"/><path d="M61 12c1-4 4-6 8-6" class="gr2l" stroke-width="2.4"/>'
    )


def _bar() -> str:
    """How far you are, and the flag at the point reached."""
    return (
        _shadow(60, 90, 50, 3)
        + '<rect x="8" y="62" width="104" height="22" rx="11" class="p2"/><rect x="8" y="62" width="74" height="22" rx="11" class="a"/>'
        + "".join(f'<circle cx="{x}" cy="73" r="2.8" class="wf"/>' for x in (24, 42, 60))
        + '<path d="M80 62V20" class="tl" stroke-width="3.4"/><path d="M81 20h30l-8 9 8 9H81z" class="r"/>'
        + _sparkle(30, 36, 8)
        + _sparkle(54, 22, 5)
    )


def _medal() -> str:
    return (
        _shadow(60, 93, 24, 3)
        + '<path d="M46 52l-14 36 15-5 8 10 9-32zM74 52l14 36-15-5-8 10-9-32z" class="r"/>'
        + '<circle cx="60" cy="38" r="28" class="y2"/><circle cx="60" cy="35" r="28" class="y"/><circle cx="60" cy="35" r="20" class="y2"/>'
        + _star(60, 36, 14, "wf")
    )


def _mountain() -> str:
    return (
        _sun(20, 24, 8, reach=5, gap=3.5)
        + '<path d="M62 92l28-36 26 36z" class="a3"/><path d="M6 92L58 24l46 68z" class="a"/><path d="M58 24l46 68H80z" class="a2"/>'
        + '<path d="M58 24L44 42l8 6 7-7 8 7 4-5z" class="wf"/>'
        + '<path d="M28 88l24-9-13-10 22-11-8-12" class="wl m" stroke-width="2.6" stroke-dasharray="1 6"/>'
        + '<path d="M58 26V5" class="tl" stroke-width="3"/><path d="M59 5h22l-6 6.500 6 6.500H59z" class="r"/>'.replace(
            "500", "5"
        )
    )


def _slope() -> str:
    """Easy: a ball going down by itself."""
    return (
        '<path d="M6 30c26 2 34 52 108 58v4H6z" class="p2"/><path d="M6 30c26 2 34 52 108 58" class="ln" stroke-width="3"/>'
        + '<circle cx="54" cy="44" r="13" class="a"/><path d="M26 14c10 2 16 8 20 14M14 20c5 1 9 3 12 6" class="al m" stroke-width="2.6"/>'
    )


def _steps() -> str:
    """Hard: a ball brought up, a step at a time, and it stays there."""
    return (
        '<path d="M6 92V78h27V62h27V46h27V30h27v62z" class="a3"/><path d="M6 78h27M33 62h27M60 46h27M87 30h27" class="al" stroke-width="3.4"/>'
        + '<circle cx="100" cy="17" r="11.5" class="a"/>'
        + _arrow(24, 62, 78, 24, -10)
        + _check(28, 30, 11)
    )


def _sign(x: float, y: float, cls: str = "r") -> str:
    """A place on a map."""
    return (
        f'<path d="M{_n(x)} {_n(y)}s-15-14-15-26a15 15 0 0 1 30 0c0 12-15 26-15 26z" class="{cls}"/>'
        f'<path d="M{_n(x)} {_n(y)}s15-14 15-26a15 15 0 0 0-15-15z" class="r2"/><circle cx="{_n(x)}" cy="{_n(y - 26)}" r="5.5" class="wf"/>'
    )


def _month(marked: int, head: str = "r", w: float = 74) -> str:
    """A month's page with one day marked, or none (-1)."""
    step = (w - 12) / 3
    return (
        _shadow(6 + w / 2, 91, w / 2)
        + _sheet(6, 24, w, 62, 9)
        + f'<path d="M6 33a9 9 0 0 1 9-9h{_n(w - 18)}a9 9 0 0 1 9 9v8H6z" class="{head}"/>'
        + f'<path d="M{_n(6 + w * 0.27)} 18v12M{_n(6 + w * 0.73)} 18v12" class="tl" stroke-width="5"/>'
        + "".join(
            f'<rect x="{_n(13 + (k % 3) * step)}" y="{48 + (k // 3) * 18}" width="{_n(step - 5)}" height="13" rx="3.5" class="{"a" if k == marked else "p2"}"/>'
            for k in range(6)
        )
    )


def _wilted() -> str:
    return (
        _shadow(56, 93, 26)
        + '<path d="M56 66c0-22 4-36 18-40 12-3 18 6 17 16" class="gr2l" stroke-width="4"/>'
        + '<path d="M91 40c9 5 11 16 5 27-10-5-13-17-5-27zM66 32c-9 0-18 8-19 20 11 1 20-8 19-20z" class="gr"/>'
        + '<path d="M36 64h40l-5 29H41z" class="br"/><rect x="33" y="60" width="46" height="10" rx="3" class="br2"/>'
        + '<ellipse cx="96" cy="90" rx="8" ry="3.400" class="gr2"/>'.replace("400", "4")
    )


def _again() -> str:
    """A day missed among the others, and the plant that grows all the same."""
    return (
        _shadow(60, 74, 24, 3)
        + _plant(60, 74, 1.55)
        + "".join(
            f'<circle cx="{14 + i * 18.4:g}" cy="88" r="7" class="gr"/>'
            if i != 2
            else f'<circle cx="{14 + i * 18.4:g}" cy="88" r="6.2" class="lnd" stroke-width="2.4" stroke-dasharray="2.8 2.8"/>'
            for i in range(6)
        )
        + _sparkle(98, 26, 7)
        + _sparkle(22, 40, 5)
    )


def _marked(x: float, y: float) -> str:
    """A mark out of ten in a teacher's red ring."""
    return (
        f'<circle cx="{_n(x)}" cy="{_n(y)}" r="19" class="rl" stroke-width="4"/>'
        f'<path d="M{_n(x - 10)} {_n(y - 4)}l5-5v18" class="rl" stroke-width="4"/>'
        f'<ellipse cx="{_n(x + 6)}" cy="{_n(y)}" rx="5" ry="8.5" class="rl" stroke-width="4"/>'
    )


def _eye() -> str:
    return (
        _sheet(18, 54, 84, 32, 7)
        + _lines(28, 64, [64, 52], gap=11, width=3.4)
        + '<path d="M18 30c12-20 72-20 84 0-12 20-72 20-84 0z" class="p"/><circle cx="60" cy="30" r="13" class="a"/>'
        + '<circle cx="60" cy="30" r="6.5" class="ink"/><circle cx="64.5" cy="25.5" r="2.6" class="wf"/>'
        + '<path d="M18 30c12-20 72-20 84 0" class="tl" stroke-width="3.4"/>'
    )


def _clear() -> str:
    """Brought back to mind: a mind, and what comes out of it."""
    return (
        _shadow(60, 93, 32, 3)
        + _brain(60, 62, 1.95)
        + '<path d="M60 24V8M36 30L26 18M84 30l10-12M20 46L8 40M100 46l12-6" class="yl" stroke-width="4"/>'
    )


def _reading(up: bool) -> str:
    """A closed book; or one opened by a question."""
    if not up:
        return (
            _shadow(60, 93, 36)
            + '<rect x="28" y="12" width="64" height="80" rx="6" class="a2"/><rect x="34" y="82" width="56" height="7" rx="2" class="p"/>'
            + '<path d="M34 12h52a6 6 0 0 1 6 6v64H34a6 6 0 0 0-6 4V18a6 6 0 0 1 6-6z" class="a"/>'
            + '<rect x="42" y="28" width="38" height="18" rx="3" class="p"/><path d="M49 37h24" class="ln" stroke-width="3.4"/>'
        )
    return (
        _shadow(60, 94, 46, 3)
        + _book_open(24, 50, 72)
        + '<circle cx="60" cy="25" r="21" class="y"/>'
        + _question(60, 20, 1.05, "wl", 4.6)
        + '<path d="M20 30l-9-6M100 30l9-6M26 12l-5-7M94 12l5-7" class="yl" stroke-width="3.4"/>'
    )


def _page(starred: bool) -> str:
    """A page of notes, all alike; or with what matters marked."""
    out = [_shadow(60, 93, 38), _sheet(24, 10, 72, 80, 8)]
    if starred:
        out.append('<rect x="31" y="34" width="58" height="15" rx="4" class="y"/>')
    out.append(_lines(36, 24, [48, 46, 48, 40, 46], gap=14, width=3.6, cls="ln"))
    if starred:
        out.append(_star(96, 40, 17))
    return "".join(out)


def _listed(ticks: int) -> str:
    """A list, its first lines ticked off."""
    return "".join(
        _check(30, 34 + i * 20, 7.5)
        if i < ticks
        else f'<circle cx="30" cy="{34 + i * 20}" r="7.5" class="p2"/>'
        for i in range(3)
    ) + _lines(45, 34, [40, 32, 36], gap=20, width=3.6)


def _pad(inner: str, x: float = 12, w: float = 78) -> str:
    """A pad on its rings."""
    return (
        _shadow(x + w / 2, 93, w / 2)
        + _sheet(x, 16, w, 74, 9)
        + "".join(
            f'<path d="M{_n(x + w * k)} 10v12" class="tl" stroke-width="5"/>' for k in (0.2, 0.4, 0.6, 0.8)
        )
        + inner
    )


PAIRS: dict[str, tuple[str, str]] = {
    # How to study
    "self-test": (
        _shadow(60, 92, 46) + _book_open(16, 28, 88),
        _card(_question(56, 46, 1.35, width=5.4) + _check(98, 82, 13)),
    ),
    "spacing": (_week("00005"), _week("11010", arcs="M23 58Q32.3 48 41.5 58M41.5 58Q60 42 78.5 58")),
    "class-quizzes": (
        _shadow(60, 93, 36)
        + _sheet(26, 10, 68, 80, 8)
        + _marked(60, 36)
        + _lines(40, 68, [40, 30], gap=11, width=3.6),
        _shadow(52, 93, 36)
        + _sheet(18, 10, 68, 80, 8)
        + _at(0, -4, 1, _listed(2))
        + _pencil(78, 92, -58, 66),
    ),
    "exam-first": (
        _shadow(60, 94, 44) + _knot(34, 20) + _book_open(18, 38, 84),
        _shadow(48, 93, 36) + _sheet(12, 10, 72, 80, 8) + _at(-7, -4, 1, _listed(3)) + _clock(92, 64, 20),
    ),
    "interleave": (_shapes("ooosss"), _shapes("osttos")),
    "pretest": (
        _shadow(60, 94, 34, 3) + _screen(16, 16, 88, 56) + _lines(28, 32, [44, 56, 36], gap=12, width=3.6),
        _shadow(70, 94, 34, 3)
        + _screen(38, 34, 74, 42)
        + _lines(72, 50, [30, 22], gap=12, width=3.4)
        + _bubble(4, 6, 58, 44)
        + _question(33, 23, 1.05, "wl", 4.6),
    ),
    "attend": (_house(), _class()),
    # How the brain learns
    "recall-strengthens": (_eye(), _clear()),
    "surprise": (
        _card(_lines(30, 42, [56, 44], gap=14, width=3.6) + _check(84, 70, 12)),
        _shadow(70, 94, 36, 3)
        + _burst(74, 52, 40)
        + _bubble(2, 2, 44, 36, "a")
        + _question(24, 16, 0.8, "wl", 4),
    ),
    "spacing-cells": (
        _cell('<rect x="14" y="43" width="42" height="22" rx="11" class="a"/>'),
        _cell(
            "".join(f'<circle cx="{x}" cy="54" r="6.4" class="a"/>' for x in (12, 25, 41, 58))
            + '<path d="M12 41q6.5-9 13 0M25 41q8-11 16 0M41 41q8.5-12 17 0" class="al" stroke-width="2.4"/>'
        ),
    ),
    "curiosity": (_reading(False), _reading(True)),
    "reward-memory": (_page(False), _page(True)),
    # Motivation and reward
    "rewards": (_cake(), _bar()),
    "choice": (_boards(((32, "a", 1),)), _boards(((16, "a", 1), (40, "r", -1), (64, "y", 1)))),
    "effort-feels": (_slope(), _steps()),
    "effort-reward": (_medal(), _mountain()),
    "mindset": (
        _cloud(6, 74, 1.42)
        + _brain(53, 46, 1)
        + '<circle cx="28" cy="84" r="5" class="p"/><circle cx="18" cy="94" r="3" class="p"/>',
        _shadow(60, 94, 42)
        + _book_closed(22, 76, 78, 16, "r", "r2")
        + _book_closed(28, 60, 66, 16, "gr", "gr2")
        + _book_closed(24, 44, 74, 16, "a", "a2")
        + _brain(61, 25, 1.15),
    ),
    # Habits
    "track": (
        _cloud(8, 72, 1.42)
        + _question(52, 40, 1.15, width=5)
        + '<circle cx="28" cy="83" r="5" class="p"/><circle cx="18" cy="94" r="3" class="p"/>',
        _shadow(56, 93, 40) + _sheet(16, 14, 80, 76, 9) + _listed(2) + _pencil(84, 92, -58, 62),
    ),
    "if-then": (
        _month(-1, w=96) + '<circle cx="92" cy="78" r="17" class="a"/>' + _question(92, 73, 0.85, "wl", 4),
        _month(1) + _clock(96, 32, 19, 120, 0) + _sign(96, 94),
    ),
    "plan-it": (
        _cloud(6, 74, 1.42)
        + _knot(28, 50)
        + '<circle cx="28" cy="84" r="5" class="p"/><circle cx="18" cy="94" r="3" class="p"/>',
        _month(1, "a", 96)
        + '<rect x="42" y="66" width="72" height="27" rx="8" class="p2"/><rect x="42" y="63" width="72" height="27" rx="8" class="p"/>'
        + _check(56, 76.5, 7.5)
        + '<path d="M70 72h34M70 81h24" class="ln" stroke-width="3.4"/>',
    ),
    "habit": (_wilted(), _again()),
    # Breaks
    "breaks": (
        _clock(60, 30, 25, 120, 0) + _blocks(72, ((18, "a"), (4, "gr"), (46, "a"), (13, "gr"), (11, "a"))),
        _clock(60, 30, 25, 120, 0)
        + '<path d="M60 30V11a19 19 0 0 1 16.5 9.5z" class="a"/>'
        + _blocks(72, ((26, "a"), (6, "gr"), (26, "a"), (6, "gr"), (26, "a"))),
    ),
    # Sleep, movement and coffee
    "sleep-after": (
        _moon(24, 20, 11) + _clock(92, 24, 18, 90, 0) + _shadow(60, 93, 42) + _book_open(24, 48, 72),
        _bed(),
    ),
    "sleep-regular": (_nights((66, 72, 62, 70, 24)), _nights((30, 30, 30, 30, 30)) + _moon(60, 14, 9)),
    "bedtime-list": (
        _cloud(4, 68, 1.35)
        + "".join(f'<circle cx="28" cy="{38 + i * 10}" r="2.6" class="a"/>' for i in range(3))
        + _lines(36, 38, [26, 20, 24], gap=10, width=2.8)
        + _shadow(74, 94, 38, 3)
        + _at(
            46,
            36,
            0.62,
            '<ellipse cx="29" cy="78" rx="22" ry="11" class="p2"/><circle cx="32" cy="64" r="14" class="sn"/><path d="M18.5 62a14 14 0 0 1 27-5c-8 1.5-18 3-27 5z" class="hr"/><path d="M48 80c16-14 40-12 60-4v16H46z" class="a"/>',
        )
        + _moon(104, 20, 9),
        _pad(
            "".join(f'<circle cx="27" cy="{38 + i * 17}" r="4.4" class="a"/>' for i in range(3))
            + _lines(38, 38, [38, 30, 34], gap=17, width=3.6)
        )
        + _pencil(76, 92, -56, 52)
        + _moon(106, 20, 10),
    ),
    "exercise": (_armchair(), _shoe()),
    "caffeine": (
        _moon(98, 20, 12) + _star(78, 12, 3.6) + _cup(48, 40),
        _sun(98, 22, 9, reach=5, gap=3.5) + _cup(48, 40),
    ),
}


def picture(key: str, better: bool) -> Markup:
    """One of a tip's two drawings, inline: what works better, or what it takes the place of."""
    pair = PAIRS.get(key)
    if pair is None:
        return Markup("")
    return Markup(
        f'<svg class="tip-cover {"tip-do" if better else "tip-not"}" viewBox="0 0 120 100" fill="none" '
        'stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true" focusable="false">{pair[better]}</svg>'
    )
