"""
D315: the app over the whole phone screen, the clock's band included (the owner, 2026-12-23). The
phone paints that band itself, in the colour the page asks for or in its bar's. What must hold: the
server, the style sheet and the bar say one colour for every theme and every hour, from the first
paint; the clock reads on it; and nothing on a phone turns the bar see-through again (AUDIT 225).
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app, sky
from tests.test_palette import CSS, NOW, _plan, _tokens

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "cps" / "web" / "static"
PLAIN = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
BLACK, WHITE = (0, 0, 0), (255, 255, 255)


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def _metas(page: str) -> list[tuple[str, str, bool]]:
    """Each colour a page asks the phone for: the mode it is for ("" for any), whether the sky moves it on."""
    found = re.findall(r'<meta name="theme-color" content="([^"]+)"([^>]*)>', page)
    return [
        (
            re.search(r"prefers-color-scheme: (\w+)", rest).group(1) if "media=" in rest else "",
            colour,
            "data-live-top" in rest,
        )
        for colour, rest in found
    ]


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def _themes() -> list[tuple[str, str]]:
    named = (("light", service.LIGHT_THEMES), ("dark", service.DARK_THEMES))
    return [(kind, key) for kind, table in named for key, _name, _line in table]


@pytest.mark.parametrize("kind", ["light", "dark"])
def test_the_server_and_the_style_sheet_say_the_same_top(kind):
    tops = sky.LIGHT_TOPS if kind == "light" else sky.DARK_TOPS
    themes = service.LIGHT_THEMES if kind == "light" else service.DARK_THEMES
    assert set(tops) == {name for name, _word, _line in themes}
    base = re.search(r":root \{\s*color-scheme: light;.*?--bg: (#\w+);", CSS, flags=re.S).group(1)
    night = re.search(
        r':root\[data-theme="dark"\] \{\s*color-scheme: dark;.*?--bg: (#\w+);', CSS, flags=re.S
    ).group(1)
    for name, top in tops.items():
        if name in ("sky", "night"):  # no rule of its own: the app's page
            assert top == (base if kind == "light" else night), name
            continue
        t = _tokens(f':root[data-{kind}="{name}"][data-theme="{kind}"]')
        if name in sky.OF_THE_HOUR:  # the hour's sky sets it; with no sky, the page's own
            assert "top" not in t and top == t["bg"], name
        else:  # a drawn header has its own colour there (D300, D349), a flat theme its page's
            drawn = name in service.DRAWN_THEMES
            assert t["top"] == (top if drawn else "var(--bg)"), name
            assert drawn or t["bg"] == top, name


def test_a_drawn_look_s_top_is_its_header_s_own_top_edge():
    # Along the edge: the header's first colour under one of its two glows; one colour stands for it.
    themes = [(kind, k) for kind, k in _themes() if k in service.DRAWN_THEMES]
    assert len(themes) == 14
    for kind, name in themes:
        t = _tokens(f':root[data-{kind}="{name}"][data-theme="{kind}"]')
        top, first = _rgb(t["top"]), _rgb(t["star-top"])
        glows = [re.match(r"rgb\((\d+) (\d+) (\d+) / \d+%\)", t[f"star-glow-{i}"]) for i in (1, 2)]
        assert any(
            all(
                min(sky_colour, lit) <= own <= max(sky_colour, lit) + 8
                for own, sky_colour, lit in zip(top, first, (int(x) for x in glow.groups()), strict=True)
            )
            for glow in glows
        ), (name, t["top"])


def test_the_hour_s_top_is_in_its_sheet_and_the_clock_reads_on_it():
    for step in range(sky.STEPS):
        light, dark = sky.tops(step)
        assert sky.contrast(BLACK, _rgb(light)) >= 7 and sky.contrast(WHITE, _rgb(dark)) >= 7, step
    sheet = sky.stylesheet(120)
    light, dark = sky.tops(120)
    said = [f"--top: rgb({r} {g} {b});" for r, g, b in (_rgb(light), _rgb(dark))]
    assert sheet.count(said[0]) == 1 and sheet.count(said[1]) == 2  # dark by the device, dark by choice
    assert f":root {{ {said[0]} }}" in sheet and f':root[data-theme="dark"] {{ {said[1]} }}' in sheet
    for top in (sky.LIGHT_TOPS["star"], sky.LIGHT_TOPS["softday"]):
        assert sky.contrast(BLACK, _rgb(top)) >= 7
    for top in sky.DARK_TOPS.values():
        assert sky.contrast(WHITE, _rgb(top)) >= 7


def test_a_page_asks_for_the_colour_it_has_at_its_top(web, tmp_path):
    sub = _plan(tmp_path)
    page = web.get(f"/p/{sub.token}").text
    sun = int(re.search(r'data-sun="(\d+)"', page).group(1))
    light, dark = sky.tops(sun, service.palette_of(sub))
    assert _metas(page) == [("light", light, True), ("dark", dark, True)]
    # A page left open is told the new ones with the new sky.
    assert web.get(f"/look/{sub.token}").json()["top"] == [light, dark]
    # A flat theme's own, whatever the hour; one mode chosen, one colour.
    web.post(f"/p/{sub.token}/palette", data={"part": "light", "value": "paper"})
    assert _metas(web.get(f"/p/{sub.token}").text)[0] == ("light", "#f2f2f7", True)
    web.post(f"/p/{sub.token}/appearance", data={"theme": "dark"})
    assert _metas(web.get(f"/p/{sub.token}").text) == [("", dark, True)]
    web.post(f"/p/{sub.token}/appearance", data={"theme": "light"})
    assert _metas(web.get(f"/p/{sub.token}").text) == [("", "#f2f2f7", True)]
    # The front page and the first question wear a look of the app's (D365, D378); elsewhere no plan is no
    # sky: the page's own ground.
    front = (sky.LIGHT_TOPS[service.FRONT_LOOK["light"]], sky.DARK_TOPS[service.FRONT_LOOK["dark"]])
    for path in ("/", "/start"):
        assert _metas(web.get(path).text) == [("light", front[0], True), ("dark", front[1], True)], path
    assert _metas(web.get("/privacy").text) == [("light", "#f2f2f7", True), ("dark", "#0e1015", True)]
    assert [c for _m, c, _l in _metas(web.get("/shared/nothing").text)] == ["#f2f2f7", "#0e1015"]


def test_the_map_s_night_goes_on_behind_the_clock_in_the_dark_only(web, tmp_path):
    sub = _plan(tmp_path)
    page = web.get(f"/p/{sub.token}/sky").text
    if "is-immersive" not in page:  # no lecture taught yet: the page with no map keeps the hour's top
        assert 'data-top="night"' not in page
    template = (ROOT / "src/cps/web/templates/sky_system.html").read_text(encoding="utf-8")
    assert ' data-top="night"' in template and "is-immersive" in template
    base = (ROOT / "src/cps/web/templates/base.html").read_text(encoding="utf-8")
    night = re.search(r"--sky-night: (#\w+);", CSS).group(1)
    assert (
        f'"{night}" if night else tops[1]' in base
    )  # the dark's; the light keeps the hour's (a black clock)
    dark = re.findall(r':root\[data-top="night"\][^{]*\{([^}]*)\}', PLAIN)
    assert sum("--top: var(--sky-night) !important" in rule for rule in dark) == 2


def test_on_a_phone_the_bar_wears_the_top_and_the_sky_begins_under_it():
    phone = PLAIN[PLAIN.rindex("@media (max-width: 1099.98px) {\n  .topbar, body[data-sky] .topbar {") :]
    bar = phone[: phone.index("@supports")]
    assert "background: var(--top);" in bar and "backdrop-filter: none" in bar
    line = re.search(r"@keyframes bar-line \{(.*?)\}\s*\}", phone, flags=re.S).group(1)
    assert "border-bottom-color: transparent" in line and "background" not in line
    # Clear at the top of the page, on wide screens only: a phone painted white behind the clock then.
    for rule in (
        ":root body[data-sky] .topbar {",
        ':root[data-bar="js"] body[data-sky]:not(.has-sidebar) .topbar {',
    ):
        before = PLAIN[: PLAIN.index(rule)]
        assert before.rstrip().endswith("@media (min-width: 1100px) {"), rule
    # Behind the page is its top's colour, then near its end the page's own.
    assert re.search(r"html \{[^}]*background-color: var\(--top\);", PLAIN)
    assert ":root[data-low] { background-color: var(--bg); }" in PLAIN
    heads = re.findall(r"body\[data-sky\]::before \{(.*?)\n\}", PLAIN, flags=re.S)
    assert len(heads) == 8  # the whole sky, Spark and Evening three times, Star and Star night four
    assert all("var(--sky-fade)" in h or "var(--top-fade)" in h for h in heads)
    grounds = re.findall(r"body\[data-sky\] \{ position: relative; ([^}]*)\}", PLAIN)
    # A drawn look's with its faint drawing on it (D328) once the glass is off: the same colour under it.
    # Under the glass the drawing is on the sheet of its lights (AUDIT 330).
    dust = "background: var(--bg) var(--page-dust, none) 50% 0 / 640px 820px;"
    assert len(grounds) == 7 and sum(dust in g for g in grounds) == 4
    assert all(
        "isolation: isolate; background: var(--bg);" in g.replace(dust, "background: var(--bg);")
        for g in grounds
    )


def test_the_scripts_keep_the_band_with_the_page(web):
    ui, motion, tour, calendar = (
        (STATIC / f"{name}.js").read_text(encoding="utf-8") for name in ("ui", "motion", "tour", "calendar")
    )
    assert "meta[data-live-top]" in ui and "now.top[" in ui and "matchStatusBar" not in ui
    assert "export function dimTop(share)" in motion and '"data-low"' in motion
    assert tour.count("dimTop(") == 2 and calendar.count("dimTop(") == 2
    # Never drawn behind the clock: iOS writes it white there, and shortens the page (D315).
    base = (ROOT / "src/cps/web/templates/base.html").read_text(encoding="utf-8")
    assert 'status-bar-style" content="default"' in base
    meta = re.search(r'<meta name="viewport" content="([^"]*)">', web.get("/").text)
    assert "viewport-fit=cover" in meta[1]


def test_the_app_opens_on_its_look_s_own_ground(web, tmp_path):
    assert web.get("/manifest.webmanifest").json()["background_color"] == "#f2f2f7"
    assert web.get("/manifest.webmanifest?look=dark").json()["theme_color"] == "#0e1015"
    sub = _plan(tmp_path)
    web.post(f"/p/{sub.token}/palette", data={"part": "light", "value": "softday"})
    assert web.get(f"/p/{sub.token}/manifest.webmanifest").json()["background_color"] == "#ebe8e3"


def test_the_floating_bar_stands_near_the_screen_s_end_and_the_calendar_runs_under_it():
    assert "--floor: max(0px, calc(env(safe-area-inset-bottom, 0px) - 22px));" in PLAIN
    bar = re.search(r"body\[data-sky\] \.tabbar \{([^}]*)\}", PLAIN).group(1)
    assert "bottom: calc(12px + var(--floor));" in bar
    rule = re.search(r'body\.has-tabs > \.plan\[data-tab="calendar"\] \{([^}]*)\}', PLAIN).group(1)
    assert "height: calc(100dvh - var(--topbar));" in rule
    inside = re.search(
        r"\.plan\[data-tab=\"calendar\"\] :is\(\.cal-scroll, \.cal-month, \.board-fallback\) \{([^}]*)\}",
        PLAIN,
    )
    assert "padding-bottom: calc(var(--tabbar) + var(--floor));" in inside.group(1)


def test_nothing_of_the_calendar_waits_under_the_floating_bar():
    """The owner's screenshot (AUDIT 255): the courses' switches, at the calendar's foot, lay under it."""
    script = (STATIC / "calendar.js").read_text(encoding="utf-8")
    frame = script[script.index("  frame(kind, legend, ...rest) {") :].split("\n  }", 1)[0]
    assert "narrow() ? [legend, ...rest] : [...rest, legend]" in frame and "show-legend" in frame
    drawn = re.findall(r"this\.root\.replaceChildren\((.*)\);", script)
    assert len(drawn) >= 2 and sum("this.frame(" in x and "legend" in x for x in drawn) == 2  # hours, month
    phone = PLAIN[PLAIN.index(".legend-toggle { display: inline-flex; }") :].split("\n}", 1)[0]
    assert "border-top: 0;" in phone and "border-bottom: 0.5px solid var(--line);" in phone
    # The clock's label was cut at the side of the hours' column: its sun goes on a phone, and the
    # column is as wide as it on a laptop; the days snap beside the column.
    assert ".cal-now-label .sunmark { display: none; }" in phone
    wide = re.search(r"gutterWidth = \(\) => \(narrow\(\) \? (\d+) : (\d+)\);", script)
    assert re.findall(r"scroll-padding-left: (\d+)px;", PLAIN) == [wide.group(2), wide.group(1)]


# --------------------------------------------------------------------------- #
# AUDIT 227: the spaces on every page; 228, 229
# --------------------------------------------------------------------------- #


def test_the_back_button_answers_over_44_px_without_growing():
    touch = PLAIN[PLAIN.index("@media (pointer: coarse) {\n  :where(.btn") :]
    band, padded = (
        touch.split("::after {", 1)[0],
        re.search(r"([^{}]*)\{\s*padding-block: 13px;", touch).group(1),
    )
    assert band.count(".back a") == 2 and ".back" not in padded
    assert "min-height: 36px" in re.search(r"\.back a \{([^}]*)\}", PLAIN).group(1)


def test_an_arrow_at_a_row_s_end_stays_there_under_a_finger_s_band():
    drawn = {
        sel.strip().removesuffix(" > summary::after")
        for sel in re.findall(r"([^{}]+)\{\s*content: \"›\"", PLAIN)
        if sel.strip().endswith("> summary::after")
    }
    kept = re.search(r":is\(([^)]*)\) > summary::after \{ position: static; \}", PLAIN).group(1).split(", ")
    # Today's "More" is left out of the band itself: `details:not(.more) > summary`.
    assert drawn - {".more"} == set(kept)


def test_every_kind_of_field_has_the_same_ground_in_a_card():
    rule = re.search(
        r":is\(\.card, fieldset\) :is\((.*?)\) \{\s*background-color: var\(--surface-2\);", PLAIN
    )
    assert rule and rule.group(1).endswith("select, textarea")


def test_a_holiday_is_all_day_and_no_class_to_miss(web, tmp_path):
    """AUDIT 228: a bank holiday read "00:00-00:00", with "Can't go?" and "Is it a test?" under it."""
    lines = (
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//t//t//EN",
        "BEGIN:VEVENT", "UID:a", "DTSTAMP:20260901T000000Z", "DTSTART;VALUE=DATE:20260930",
        "DTEND;VALUE=DATE:20261001", "SUMMARY:Bank holiday", "END:VEVENT",
        "BEGIN:VEVENT", "UID:b", "DTSTAMP:20260901T000000Z", "DTSTART:20261001T070000Z",
        "DTEND:20261001T083000Z", "SUMMARY:Algebra - CM", "END:VEVENT",
        "BEGIN:VEVENT", "UID:c", "DTSTAMP:20260901T000000Z", "DTSTART:20261201T070000Z",
        "DTEND:20261201T090000Z", "SUMMARY:Algebra - Examen", "END:VEVENT", "END:VCALENDAR", "",
    )  # fmt: skip
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra", "2026-12-01T08:00", familiarity=3)],
        start=NOW.date(),
        tz="Europe/Paris",
        ics="\r\n".join(lines).encode(),
        now=NOW,
    )
    service.save_subscription(tmp_path, service.finish_first_run(sub))
    days = service.agenda(sub, 0, NOW)["days"]
    holiday = next(e for day in days for e in day["entries"] if e["label"] == "Bank holiday")
    lecture = next(e for day in days for e in day["entries"] if e["kind"] == "calendar" and e["upcoming"])
    assert holiday["all_day"] and not holiday["upcoming"] and not lecture["all_day"]
    page = unescape(web.get(f"/p/{sub.token}/agenda").text)
    row = page[page.index('<li><span class="meta agenda-when">All day') :].split("</li>", 1)[0]
    assert "Bank holiday" in row and "Can't go?" not in row and "00:00" not in row
    assert "Can't go?" in page  # a lecture still asks


def test_no_exam_yet_is_nothing_wrong(tmp_path):
    """AUDIT 229: a student whose exams are not out read a red "add a subject with an exam" on Today, and
    Spark beside it: "Your plan is ready"."""
    now = datetime(2026, 9, 29, 7, 0, tzinfo=UTC)
    config = Config(store=tmp_path, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    fresh = service.new_subscription(
        subjects=[], start=now.date(), tz="Europe/Paris", require_plan=False, blank=True, now=now
    )
    assert fresh.plan is None and fresh.error is None
    service.save_subscription(tmp_path, fresh)
    with TestClient(create_app(config)) as web:
        today = unescape(web.get(f"/p/{fresh.token}").text)
    assert "Nothing to plan yet" in today
    assert 'class="alert"' not in today and "Your plan is ready" not in today
    # With a plan from before, why it stays as it was is still said.
    sub = _plan(tmp_path)
    emptied = service.refresh_subscription(
        replace(sub, subjects=(), options={**sub.options, "tasks": []}), now=now, reread=False
    )
    assert emptied.plan is not None and "add a subject with an exam" in emptied.error
