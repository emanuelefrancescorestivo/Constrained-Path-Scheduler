"""
D156: themes for light and dark, and an accent (the owner, 2026-11-19: "allow the user to pick
from a colour palette, maintaining as primary objective to make frictionless using the app,
comfortable to navigate the sections and look at the screen"). What must hold: every theme's
text, secondary text and accent keep 4.5:1 against its page and its cards, and so does every
accent on every theme of its mode, a tinted button included; a choice is one tap and is kept;
the page carries it; a flat theme needs no sky.
"""

from __future__ import annotations

import re
import runpy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "cps" / "web" / "static"
THEMES = STATIC / "themes"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
BLOCK = CSS[
    CSS.index("/* -- D156: themes and accents") : CSS.index("/* -- end of D156's themes and accents */")
]
NOW = datetime(2026, 9, 29, 7, 0, tzinfo=UTC)
# The themes there were before D156, which the accents also sit on: the sky's light page and
# cards, and the app's dark page and cards (style.css's tokens).
SKY = {"bg": "#eef5ff", "surface": "#ffffff"}
NIGHT = {"bg": "#0e1015", "surface": "#1a1c23"}


def _lum(colour: str) -> float:
    h = colour.lstrip("#")
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix(top: str, under: str, share: float) -> str:
    t, u = top.lstrip("#"), under.lstrip("#")
    return "#" + "".join(
        f"{round(int(t[i : i + 2], 16) * share + int(u[i : i + 2], 16) * (1 - share)):02x}" for i in (0, 2, 4)
    )


def _tokens(selector: str) -> dict[str, str]:
    """The tokens one rule of the block sets, by its first selector."""
    found = re.search(re.escape(selector) + r"[^{]*\{([^}]*)\}", BLOCK)
    assert found, selector
    return dict(re.findall(r"--([\w-]+):\s*([^;]+);", found.group(1)))


def _theme(kind: str, name: str) -> dict[str, str]:
    return _tokens(f':root[data-{kind}="{name}"][data-theme="{"light" if kind == "light" else "dark"}"]')


def _accent(name: str, mode: str) -> dict[str, str]:
    return _tokens(f':root[data-accent="{name}"][data-theme="{mode}"]')


def _pairs() -> list[tuple[float, str]]:
    """Every text against what it sits on, in every theme and with every accent of its mode."""
    out = []
    themes = [("light", k) for k, _n, _l in service.LIGHT_THEMES if k != "sky"]
    themes += [("dark", k) for k, _n, _l in service.DARK_THEMES if k != "night"]
    # Since D222 Spark and Evening, flat pages that keep the sky in the header; D300 Star and Star night;
    # D349, D354, D364 six looks by day and six by night with a place of their own.
    assert len(themes) == 22
    for kind, name in themes:
        t = _theme(kind, name)
        for ground in (t["bg"], t["surface"]):
            out += [
                (_ratio(t[ink], ground), f"{name} {ink} on {ground}")
                for ink in ("text", "muted", "accent-ink")
            ]
        out.append((_ratio(t["accent"], t["on-accent"]), f"{name} button"))
        soft = _mix(t["accent"], t["surface"], 0.12 if kind == "light" else 0.22)
        out.append((_ratio(t["accent-ink"], soft), f"{name} tinted button"))
    lights = [SKY] + [_theme("light", k) for k, _n, _l in service.LIGHT_THEMES if k != "sky"]
    darks = [NIGHT] + [_theme("dark", k) for k, _n, _l in service.DARK_THEMES if k != "night"]
    for name in [k for k, _n in service.ACCENTS if k != "auto"]:
        for mode, grounds in (("light", lights), ("dark", darks)):
            a = _accent(name, mode)
            out.append((_ratio(a["accent"], a["on-accent"]), f"{name} {mode} button"))
            for g in grounds:
                out += [
                    (_ratio(a["accent-ink"], ground), f"{name} {mode} on {ground}")
                    for ground in (g["bg"], g["surface"])
                ]
                soft = _mix(a["accent"], g["surface"], 0.12 if mode == "light" else 0.22)
                out.append((_ratio(a["accent-ink"], soft), f"{name} {mode} tinted on {g['surface']}"))
    return out


def test_every_text_is_readable_in_every_theme_with_every_accent():
    pairs = _pairs()
    # Twenty-two themes, eight pairs each; twelve accents (D426), on eleven light grounds and thirteen
    # dark (D364).
    assert len(pairs) == 22 * 8 + 12 * ((1 + 11 * 3) + (1 + 13 * 3))
    assert all(ratio >= 4.5 for ratio, _label in pairs), [p for p in pairs if p[0] < 4.5]
    # D156 quotes the lowest: Paper's secondary text on its page (Soft day's, 4.66, until AUDIT 273).
    lowest = min(pairs)
    assert round(lowest[0], 2) == 5.35 and lowest[1] == "paper muted on #f2f2f7"
    accents = [k for k, _n in service.ACCENTS if k != "auto"]
    # Red stays for exams and today.
    wheel = ["amber", "lime", "green", "teal", "azure", "blue", "indigo", "violet", "fuchsia", "rose"]
    assert accents == ["orange", *wheel, "ink"]


def _over(top: tuple[float, ...], share: float, under: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(t * share + u * (1 - share) for t, u in zip(top, under, strict=True))


def _hex(colour: tuple[float, ...]) -> str:
    return "#" + "".join(f"{round(c):02x}" for c in colour)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_words_read_on_the_sky_itself_at_every_hour(mode):
    """AUDIT 273: Sky and Night sky paint the hour's sky behind the whole page, and a page's words, its
    links and its buttons stand on it, not only its cards. In the middle of each of its four lights, at each
    of the day's hundred skies: the secondary text, the hour's own accent, and every accent there is."""
    selector = {"light": "body[data-sky] {", "dark": ':root[data-theme="dark"] body[data-sky] {'}[mode]
    said = r" --sky-high: (\d+)%; --sky-low: (\d+)%; --muted: rgb\(([^)]+)\); \}"
    high, low, ink = re.search(r"\n" + re.escape(selector) + said, CSS).groups()
    *muted, share = (float(x) for x in re.findall(r"\d+", ink))
    # The rule that paints them, each light by its own share.
    painted = CSS[CSS.index("\nbody[data-sky]::before {") :].split("}")[0]
    assert re.findall(r"rgb\(var\(--sky-(\d)\) / var\(--sky-(high|low)\)\)", painted) == [
        ("1", "high"), ("2", "low"), ("3", "low"), ("4", "low"),
    ]  # fmt: skip
    skies = (STATIC / "skies.css").read_text(encoding="utf-8")
    hours = re.findall(r':root\[data-hour="\d+"\] \{([^}]*)\}', skies)
    assert len(hours) == 100
    accents = [_accent(name, mode)["accent-ink"] for name, _word in service.ACCENTS if name != "auto"]
    pairs = []
    for hour in hours:
        c = {k: tuple(map(float, v.split())) for k, v in re.findall(r"--(\w+):([\d ]+)", hour)}
        own = _hex(c[mode[0] + "i"])
        base = c[mode[0] + "0"]
        for n, strength in enumerate((high, low, low, low), start=1):
            ground = _over(c[f"{mode[0]}{n}"], float(strength) / 100, base)
            pairs.append((_ratio(_hex(_over(tuple(muted), share / 100, ground)), _hex(ground)), "muted"))
            pairs += [(_ratio(link, _hex(ground)), link) for link in (own, *accents)]
    assert min(pairs)[0] >= 4.5, min(pairs)


def test_a_tint_lies_on_a_card_s_colour_whatever_is_behind_the_button():
    """AUDIT 273: a tinted button and the way back on the open sky read at 2.4:1. `_pairs` measures the tint
    on a card: that is what is painted wherever they stand."""
    for rule in (".btn-tinted {", ".back a {", ".play-strip a {"):
        body = CSS[CSS.index("\n" + rule) :].split("}")[0]
        assert "background: linear-gradient(var(--accent-soft) 0 0) var(--surface);" in body, rule


def test_the_accent_keeps_the_contrast_of_amber_on_the_evening_sky():
    """D288 (the owner, on amber over the evening's dark blue: "I want every theme, light and dark, and
    every colour chosen to keep this contrast"): accent text 7:1 on every page and card, a button's
    label 7:1 on its colour, accent text 6:1 on its tint, and in the dark a button 5:1 against the card
    it sits on, for every theme's own accent and every accent on every theme of its mode."""
    pairs: list[tuple[float, float, str]] = []  # (ratio, floor, what)
    themes = [("light", k) for k, _n, _l in service.LIGHT_THEMES if k != "sky"]
    themes += [("dark", k) for k, _n, _l in service.DARK_THEMES if k != "night"]
    lights = [SKY] + [_theme("light", k) for k, _n, _l in service.LIGHT_THEMES if k != "sky"]
    darks = [NIGHT] + [_theme("dark", k) for k, _n, _l in service.DARK_THEMES if k != "night"]
    sets = [(f"{name} own", kind, _theme(kind, name), [_theme(kind, name)]) for kind, name in themes]
    for name in [k for k, _n in service.ACCENTS if k != "auto"]:
        sets += [
            (name, mode, _accent(name, mode), lights if mode == "light" else darks)
            for mode in ("light", "dark")
        ]
    for name, mode, a, grounds in sets:
        pairs.append((_ratio(a["accent"], a["on-accent"]), 7.0, f"{name} {mode} button"))
        for g in grounds:
            for ground in (g["bg"], g["surface"]):
                pairs.append((_ratio(a["accent-ink"], ground), 7.0, f"{name} {mode} text on {ground}"))
            soft = _mix(a["accent"], g["surface"], 0.12 if mode == "light" else 0.22)
            pairs.append((_ratio(a["accent-ink"], soft), 6.0, f"{name} {mode} tinted on {g['surface']}"))
            if mode == "dark":
                pairs.append((_ratio(a["accent"], g["surface"]), 5.0, f"{name} button on {g['surface']}"))
    low = [p for p in pairs if p[0] < p[1]]
    assert not low, low
    # The reference: amber's label on its button, as the owner's screenshot.
    amber = _accent("amber", "dark")
    assert round(_ratio(amber["accent"], amber["on-accent"]), 1) == 9.7


def _plan(root: Path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(root, service.finish_first_run(sub))
    return service.load_subscription(root, sub.token)


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def test_a_choice_is_one_tap_kept_and_carried_by_every_page(web, tmp_path):
    sub = _plan(tmp_path)
    # A plan from before D356 with no look kept: Spark, Evening and orange, the sky of the hour in the header.
    assert service.palette_of(sub) == {"light": "spark", "dark": "evening", "accent": "orange"}
    page = unescape(web.get(f"/p/{sub.token}/settings/look").text)
    # D364: twenty-four themes, and seven whole looks above them.
    assert page.count('class="swatch-btn"') == 24 + 7 and page.count('class="accent-btn"') == 13
    assert re.search(r'value="spark" class="swatch-btn" aria-pressed="true"', page)
    today = web.get(f"/p/{sub.token}").text
    assert 'data-light="spark" data-dark="evening" data-accent="orange"' in today
    assert "/skies.css" in today
    for part, value in (("light", "paper"), ("dark", "graphite"), ("accent", "teal")):
        answer = web.post(
            f"/p/{sub.token}/palette", data={"part": part, "value": value}, follow_redirects=False
        )
        assert answer.status_code == 303 and answer.headers["location"].endswith(
            "/settings/look?saved=theme#themes"
        )
    stored = service.load_subscription(tmp_path, sub.token)
    assert service.palette_of(stored) == {"light": "paper", "dark": "graphite", "accent": "teal"}
    today = web.get(f"/p/{sub.token}").text
    assert 'data-light="paper" data-dark="graphite" data-accent="teal"' in today
    assert "/skies.css" not in today  # both themes flat: no sky to fetch
    web.post(f"/p/{sub.token}/palette", data={"part": "dark", "value": "night"})
    assert "/skies.css" in web.get(f"/p/{sub.token}").text  # the night's sky is back in dark
    look = web.get(f"/p/{sub.token}/settings/look").text
    assert re.search(r'value="teal" class="accent-btn" aria-pressed="true"', look)
    # D354: who wore one of the two looks taken away has the app's own night, and may choose again.
    for gone in ("deepsea", "neon"):
        worn = {**stored.options, "palette": {"light": "riviera", "dark": gone, "accent": "auto"}}
        kept = service.palette_of(replace(stored, options=worn))
        assert kept == {"light": "riviera", "dark": "evening", "accent": "auto"}
    # Anything not shown is refused, and nothing changes.
    for part, value in (("light", "neon"), ("light", "plaid"), ("accent", "red"), ("font", "paper")):
        assert web.post(f"/p/{sub.token}/palette", data={"part": part, "value": value}).status_code == 400
    assert service.palette_of(service.load_subscription(tmp_path, sub.token))["accent"] == "teal"


def test_the_star_look_is_one_tap_and_draws_its_own_stars(web, tmp_path):
    """D300: Star and Star night with their own blue, in one tap; their header a drawing of the app's own."""
    sub = _plan(tmp_path)
    answer = web.post(f"/p/{sub.token}/palette/preset", data={"preset": "star"}, follow_redirects=False)
    assert answer.status_code == 303
    assert service.palette_of(service.load_subscription(tmp_path, sub.token)) == {
        "light": "star",
        "dark": "starnight",
        "accent": "auto",
    }
    page = web.get(f"/p/{sub.token}").text
    assert 'data-light="star"' in page and 'data-dark="starnight"' in page
    assert web.post(f"/p/{sub.token}/palette/preset", data={"preset": "nonsense"}).status_code == 400
    for what in ("sky", "dust"):
        for mode in ("light", "dark"):
            art = (THEMES / f"star-{what}-{mode}.svg").read_text(encoding="utf-8")
            assert art.startswith("<svg") and "<script" not in art and "href" not in art
            assert f'--star-{what}: url("themes/star-{what}-{mode}.svg");' in CSS


def test_the_star_look_is_a_night_full_of_stars():
    """D328: hundreds of stars in its header, some behind the whole page, the real Big Dipper on the gifts'
    page; all of it drawn by benchmarks/star_sky.py, whose seeds are fixed."""
    drawn = runpy.run_path(str(ROOT / "benchmarks" / "star_sky.py"))
    for mode, look in drawn["LOOKS"].items():
        art = dict(drawn["pictures"](mode, look))
        for what, picture in art.items():
            assert (THEMES / f"star-{what}-{mode}.svg").read_text(encoding="utf-8") == picture, (what, mode)
        # A dot is a line of no length: the header has over three hundred, the page's ground fifty or more.
        assert art["sky"].count("h.01") > 300 and art["dust"].count("h.01") >= 50
        assert ("dipper" in art) == (mode == "dark") and art.get("dipper", "Z" * 7).count("Z") == 7
    # The Dipper as it stands in the sky: the two stars of its bowl's end point north, the handle bends down.
    at = {name: (ra, dec) for name, ra, dec, _bright in drawn["DIPPER"]}
    assert abs(at["Dubhe"][0] - at["Merak"][0]) < 1 and 5 < at["Dubhe"][1] - at["Merak"][1] < 6
    assert at["Alkaid"][1] < at["Mizar"][1] < at["Alioth"][1] < at["Megrez"][1]


PLACES = (
    "sakura", "riviera", "matcha", "cafe", "snow", "neurons", "aurora",
    "neuronsnight", "sakuranight", "rivieranight", "matchanight", "cafenight",
)  # fmt: skip


def test_the_looks_with_a_place_of_their_own_are_the_drawings_of_the_generator():
    """D349: a quiet sky for a page's header and a ground each, drawn by benchmarks/look_art.py, whose seeds
    are fixed; pictures only, nothing that runs or is fetched."""
    art = runpy.run_path(str(ROOT / "benchmarks" / "look_art.py"))
    assert tuple(art["LOOKS"]) == PLACES
    for name, draw in art["LOOKS"].items():
        for part, picture in zip(("sky", "dust"), draw(), strict=True):
            assert (THEMES / f"{name}-{part}.svg").read_text(encoding="utf-8") == picture, (name, part)
            assert picture.startswith("<svg") and "<script" not in picture and "href" not in picture
            assert CSS.count(f'--star-{part}: url("themes/{name}-{part}.svg");') == 2, (name, part)


def test_each_of_those_looks_has_its_two_things_in_glass():
    """D394: what stands by Today's title and in the corner of its next step is a picture of glass, clear all
    round, rendered by benchmarks/glass_art.py (Blender's own module, which the app does not need)."""
    made = (ROOT / "benchmarks" / "glass_art.py").read_text(encoding="utf-8")
    weigh = 0
    for name in ("star", "starnight", *PLACES):
        for part, size in (("scene", (480, 412)), ("spray", (540, 378))):
            picture = (THEMES / f"{name}-{part}.webp").read_bytes()
            assert picture[:4] == b"RIFF" and picture[8:16] == b"WEBPVP8X" and picture[20] & 0x10, name
            wide, high = (int.from_bytes(picture[k : k + 3], "little") + 1 for k in (24, 27))
            assert (wide, high) == size and len(picture) < 36_000, (name, part, len(picture))
            assert CSS.count(f'--star-{part}: url("themes/{name}-{part}.webp");') == 2, (name, part)
            assert f"def {name}_{part}():" in made
            weigh += len(picture)
    # A page fetches the two of its own look, by day or by night, some fifty kilobytes; the scene only Today.
    assert weigh / 14 < 60_000
    assert "body[data-sky] .look-scene { display: var(--scene, none); }" in CSS
    shown = [
        p.name for p in (STATIC.parent / "templates").rglob("*.html") if "look-scene" in p.read_text("utf-8")
    ]
    assert shown == ["_panel.html"]
    # With Spark's line under the title it is as small as on a laptop: it stood behind the words (AUDIT 338).
    small = "@media (max-width: 599.98px) { .hello.is-first .look-scene { width: 116px; right: 2px; } }"
    assert small in CSS and "@media (min-width: 600px) { .look-scene { width: 116px;" in CSS


def _shares_of(selector: str, holds: str = "--g-top:") -> dict[str, float]:
    """What one rule says in per cent, as parts of one: how much glass there is, how strong a light (D394)."""
    plain = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    rules = re.findall(r"([^{}]*)\{([^{}]*)\}", plain)
    block = next(body for sel, body in rules if sel.strip() == selector and holds in body)
    return {name: float(share) / 100 for name, share in re.findall(r"--([a-z-]+): ([\d.]+)%;", block)}


def _lights_of(mode: str, look: str) -> list[tuple[tuple[float, ...], float]]:
    """The lights behind a look's page, each with how strong it is in its middle."""
    t, chosen = _theme(mode, look), {"light": ":root", "dark": ':root[data-theme="dark"]'}[mode]
    if look in service.SKY_THEMES:  # the notebook's are the hour's (D222), a hundred skies
        skies = (STATIC / "skies.css").read_text(encoding="utf-8")
        hours = [
            {k: tuple(map(float, v.split())) for k, v in re.findall(r"--(\w+):([\d ]+)", hour)}
            for hour in re.findall(r':root\[data-hour="\d+"\] \{([^}]*)\}', skies)
        ]
        assert len(hours) == 100
        lights = [[hour[f"{mode[0]}{n}"] for n in (1, 2, 3, 4)] for hour in hours]
    else:
        lights = [[tuple(map(float, t[f"sky-{n}"].split())) for n in (1, 2, 3, 4)]]
    if look in service.DRAWN_THEMES or look in service.SKY_THEMES:
        shares, high, low = _shares_of(chosen), "lit-high", "lit-low"
        own = re.search(
            rf':root\[data-{mode}="{look}"\]\[data-theme="{mode}"\] \{{[^}}]*--lit-high: (\d+)%', CSS
        )
        shares[high] = float(own.group(1)) / 100 if own else shares[high]
    else:  # behind a plain look the page itself paints them, at the sky's own strength (AUDIT 273)
        rule = {"light": "body[data-sky]", "dark": ':root[data-theme="dark"] body[data-sky]'}[mode]
        shares, high, low = _shares_of(rule, "--sky-high:"), "sky-high", "sky-low"
        shares |= {k: float(t[k].rstrip("%")) / 100 for k in (high, low) if k in t}
    return [(light, shares[low if n else high]) for four in lights for n, light in enumerate(four)]


def test_words_read_on_the_glass_of_every_look_over_its_strongest_lights():
    """D394: a pane is a part of its look's own card colour, and the look's four lights come through. In the
    middle of each light, at the top of a pane, at its foot, where it is thinnest, and on the page itself:
    the look's ink, its secondary text and its links. Then the same under the light a touch leaves,
    behind the panes since AUDIT 330: white by day, by night the accent's own, whichever of them it is."""

    def rgb(colour: str, under: tuple[float, ...] = ()) -> tuple[float, ...]:
        if colour.startswith("#"):
            return tuple(int(colour[i : i + 2], 16) for i in (1, 3, 5))
        r, g, b, share = (float(x) for x in re.findall(r"[\d.]+", colour))
        return _over((r, g, b), share / 100, under)

    assert re.findall(r"--beam: ([^;]+);", CSS) == ["rgb(255 255 255)", "var(--accent)", "var(--accent)"]
    clear, worst = _shares_of(':root[data-glass="clear"]'), {}
    looks = [("light", k) for k, _n, _l in service.LIGHT_THEMES if k != "sky"]  # the sky's and the night's
    looks += [("dark", k) for k, _n, _l in service.DARK_THEMES if k != "night"]  # words are the test above's
    for mode, look in looks:
        t, tinted = (
            _theme(mode, look),
            _shares_of({"light": ":root", "dark": ':root[data-theme="dark"]'}[mode]),
        )
        accents = [t] + [_accent(name, mode) for name, _word in service.ACCENTS if name != "auto"]
        for light, strong in _lights_of(mode, look):
            ground = _over(light, strong, rgb(t["bg"]))
            pages = [("rest", ground, a) for a in accents]
            for a in accents:
                beam = (255.0,) * 3 if mode == "light" else rgb(a["accent"])
                pages.append(("touched", _over(beam, tinted["spot"], ground), a))
            for how, page, a in pages:
                grounds = [("page", page)]
                for glass, shares in (("tinted", tinted), ("clear", clear)):
                    grounds += [
                        (glass, _over(rgb(t["surface"]), shares[x], page)) for x in ("g-top", "g-low")
                    ]
                for where, under in grounds:
                    for ink in (t["text"], t["muted"], a["accent-ink"]):
                        seen = _ratio(_hex(rgb(ink, under)), _hex(under)), f"{look} {ink} over {light}"
                        worst[where, how] = min(worst.get((where, how), seen), seen)
    assert min(worst[where, "rest"][0] for where in ("page", "tinted", "clear")) >= 4.5, worst
    assert min(worst[glass, "touched"][0] for glass in ("tinted", "clear")) >= 4.5, worst
    assert worst["page", "touched"][0] >= 3.9, worst  # in the middle of the light, for a moment


def test_whole_looks_come_in_pairs_and_in_their_own_colour(web, tmp_path):
    """D349: a day and a night that go together, in one tap; and one look alone brings its own colour, until
    the student has chosen one."""
    sub = _plan(tmp_path)
    page = unescape(web.get(f"/p/{sub.token}/settings/look").text)
    assert re.findall(r'name="preset" value="(\w+)"', page) == list(service.PALETTE_PRESETS)
    web.post(f"/p/{sub.token}/palette/preset", data={"preset": "riviera"})
    stored = service.load_subscription(tmp_path, sub.token)
    assert service.palette_of(stored) == {"light": "riviera", "dark": "rivieranight", "accent": "auto"}
    page = web.get(f"/p/{sub.token}/settings/look").text
    assert re.search(r'value="riviera" class="swatch-btn" aria-pressed="true"', page)
    assert service.icon_colours(stored) == ("azure", "orange")
    for (
        key,
        pair,
    ) in service.PALETTE_PRESETS.items():  # each part is a theme there is, and D364: its own night
        assert pair["dark"] == {"star": "starnight", "snow": "aurora"}.get(key, f"{key}night")
        assert pair["light"] in dict((k, n) for k, n, _l in service.LIGHT_THEMES)
        assert pair["dark"] in dict((k, n) for k, n, _l in service.DARK_THEMES)
    # The orange the app starts with gives way to Sakura's own; a colour chosen, orange too, does not.
    fresh = service.set_palette(sub, "light", "sakura")
    assert service.palette_of(fresh)["accent"] == "auto"
    assert service.palette_of(service.set_palette(sub, "light", "paper"))["accent"] == "orange"
    for chosen in ("teal", "orange"):
        kept = service.set_palette(service.set_palette(sub, "accent", chosen), "dark", "aurora")
        assert service.palette_of(kept)["accent"] == chosen


def test_a_course_s_mark_is_a_star_in_the_star_look_and_a_dot_in_the_others():
    """D328: one rule for every mark; the look alone gives it its shape."""
    mark = next(line for line in CSS.splitlines() if line.startswith(".dot {"))
    assert "clip-path: var(--dot-shape, none); scale: var(--dot-scale, 1);" in mark
    given = [line for line in CSS.splitlines() if re.search(r"--dot-shape: (polygon|ellipse)\(", line)]
    # D349: a flower, a sail, a leaf, a bean, a snow star; each look twice, as its other tokens.
    shaped = (
        "star", "starnight", "sakura", "riviera", "matcha", "cafe", "snow",
        "sakuranight", "rivieranight", "matchanight", "cafenight",
    )  # fmt: skip
    assert len(given) == 2 * len(shaped) and all(sum(f'"{k}"]' in x for x in given) == 2 for k in shaped)
    hidden = next(line for line in CSS.splitlines() if "D328: a star has no ring" in line)
    assert all(
        f'="{k}"]' in hidden for k in shaped
    )  # a course turned off is paler, not a ring cut to a shape
    # The bar's own ground stays one plain colour, which iOS 26 reads for the band behind the clock (D315):
    # its stars are a layer over it.
    assert ".topbar::before { content: var(--star-on); position: absolute; inset: 0; z-index: -1;" in CSS


def test_today_s_next_step_takes_the_look_s_colour_and_an_icon_of_the_student_s(tmp_path):
    """D302: the next step in the look's accent by default, its course's colour a choice away and kept on
    its dot either way; its icon one of `NEXT_ICONS`, chosen in Appearance."""
    sub = _plan(tmp_path)
    later = NOW + timedelta(days=3)  # past the first day's band, which has Spark's picture (D106)
    web = TestClient(
        create_app(
            Config(store=tmp_path, clock=lambda: later, background=False, sweep_every=None, remind_every=None)
        )
    )
    assert service.next_look(sub)["colour"] == "look" and service.next_look(sub)["icon"] == "target"
    today = web.get(f"/p/{sub.token}").text
    assert "next-step nx-look" in today and today.count('class="art art-sm nx-icon"') == 1
    assert ".nx.nx-look" in CSS and "var(--accent) 12%" in CSS

    look = unescape(web.get(f"/p/{sub.token}/settings/look").text)
    assert 'id="next-step"' in look and look.count('class="icon-btn"') == len(service.NEXT_ICONS)
    web.post(f"/p/{sub.token}/look/next", data={"icon": "flame"})
    web.post(f"/p/{sub.token}/look/next", data={"colour": "course"})
    kept = service.next_look(service.load_subscription(tmp_path, sub.token))
    assert (kept["colour"], kept["icon"]) == ("course", "flame")
    today = web.get(f"/p/{sub.token}").text
    assert "nx-look" not in today and "next-step c" in today  # its course's colour, as before D302
    assert web.post(f"/p/{sub.token}/look/next", data={"icon": "rocket"}).status_code == 400
    assert web.post(f"/p/{sub.token}/look/next", data={"colour": "pink"}).status_code == 400


def test_automatic_light_and_dark_draw_what_the_chosen_light_and_dark_draw():
    """AUDIT 206: a device's own light or dark (Automatic) takes each theme's and accent's tokens from a
    rule under `prefers-color-scheme`, a twin of the rule for light or dark chosen by hand. The twins
    once differed: every accent's automatic light carried its dark colours, light peach on white. The
    contrast tests read the rules chosen by hand, so each twin must say the same."""
    twins = 0
    for kind, name, mode, decls in re.findall(
        r'^:root\[data-(light|dark|accent)="([\w-]+)"\]\[data-theme="(light|dark)"\], '
        r"[^{]*body\[data-sky\] \{([^}]*)\}",
        BLOCK,
        re.M,
    ):
        other = "dark" if mode == "light" else "light"
        auto = re.search(
            rf"@media \(prefers-color-scheme: {mode}\) \{{ "
            rf':root\[data-{kind}="{name}"\]:not\(\[data-theme="{other}"\]\), '
            rf"[^{{]*body\[data-sky\] \{{([^}}]*)\}} \}}",
            BLOCK,
        )
        assert auto, (kind, name, mode)
        assert auto.group(1).strip() == decls.strip(), (kind, name, mode)
        twins += 1
    # Every theme of D156, D222, D300 and D349, and twelve accents in two modes.
    assert twins == len(service.LIGHT_THEMES) + len(service.DARK_THEMES) - 2 + 12 * 2
