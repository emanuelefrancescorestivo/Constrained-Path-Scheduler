"""D74, the app's icon: the week as a ring of seven days, live on a plan's pages
(today's weekday in the colours of the sky at that moment, D76, light or dark),
white or graphite where it is installed; both in the colour chosen for the app, or
drawn at an opening, where there is one (D339). Which one a device is given to install,
and when a browser is asked to change it, is played out in `icon_scenes.mjs`."""

from __future__ import annotations

import colorsys
import hashlib
import json
import re
import shutil
import struct
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from cps import daylight, service
from cps.web import Config, create_app, icon, sky
from tests.test_palette import _accent, _theme


def _unversioned(html: str) -> str:
    """A page with its files' plain names: pages name them under the release's
    version (D106, checked in test_full_check)."""
    return re.sub(r"/static/v/[0-9a-f]{10}/", "/static/", html)


SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
ICONS = Path(service.__file__).parent / "web" / "static" / "icons"
SVG = "{http://www.w3.org/2000/svg}"
MORNING = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris, a Tuesday
SCENES = Path(__file__).with_name("icon_scenes.mjs")


def _days(drawing: str) -> list[ElementTree.Element]:
    """The seven days' arcs, Monday first."""
    root = ElementTree.fromstring(drawing)
    ring = next(g for g in root.iter(f"{SVG}g") if g.get("stroke-linecap") == "round")
    return list(ring.iter(f"{SVG}path"))


def _drawings(day: int) -> list[str]:
    """The installed icon's two looks, and the live one at four moments of the sky and in every colour."""
    shades = (0, 104, 236, 300, *icon.COLOURS)
    live = [icon.live(day, shade, mode) for shade in shades for mode in ("light", "dark")]
    return [icon.week(day, "light"), icon.week(day, "dark"), *live]


@pytest.mark.parametrize("day", list(icon.DAYS))
def test_the_days_before_today_are_filled_and_the_days_to_come_are_faint(day):
    for drawing in _drawings(day):
        days = _days(drawing)
        assert len(days) == 7
        faint = [d.get("stroke-opacity") is not None for d in days]
        assert faint == [False] * day + [True] * (7 - day)


@pytest.mark.parametrize("day", list(icon.DAYS))
def test_todays_gold_light_sits_at_the_end_of_today(day):
    drawing = icon.live(day, 236, "dark")
    end = _days(drawing)[day - 1].get("d").split(" ")[-2:]  # the arc's last point
    gold = re.search(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="27"', drawing)
    assert gold is not None
    assert [float(gold[1]), float(gold[2])] == pytest.approx([float(v) for v in end], abs=0.1)


def test_a_day_keeps_its_colour_whatever_the_day_is():
    # Colour follows the day, never how many days are filled: Monday is Monday's colour.
    mondays = {_days(icon.live(day, 300, "light"))[0].get("stroke") for day in icon.DAYS}
    assert len(mondays) == 1


def _hue(rgb: tuple[float, float, float]) -> float:
    return colorsys.rgb_to_hls(*(c / 255 for c in rgb))[0]


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("step", [0, 104, 236, 300, 340])
def test_the_live_icon_takes_the_skys_colours_in_each_mode(step, mode):
    # The days take the hue of the sky's first light at that moment (D76), so the icon
    # and the page agree; the tile is pale in light mode and deep in dark mode.
    drawing = icon.live(7, step, mode)
    monday = _days(drawing)[0].get("stroke")
    first = sky.colours(step, mode)[1]
    assert _hue(tuple(int(monday[i : i + 2], 16) for i in (1, 3, 5))) == pytest.approx(_hue(first), abs=0.01)
    top = re.search(r'id="kbg".*?stop-color="(#[0-9a-f]{6})"', drawing)
    assert top
    lightness = colorsys.rgb_to_hls(*(int(top[1][i : i + 2], 16) / 255 for i in (1, 3, 5)))[1]
    assert lightness > 0.7 if mode == "light" else lightness < 0.4


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def test_every_accent_a_student_can_pick_is_the_icons_too():
    # D339. The accent that follows the day has the sky's icon, which does too.
    assert set(icon.COLOURS) == {name for name, _word in service.ACCENTS} - {"auto"}
    assert len({drawing for _side, drawing in icon.pictures().values()}) == 4 * (1 + len(icon.COLOURS))


@pytest.mark.parametrize("colour", list(icon.COLOURS))
def test_the_icon_in_a_colour_is_the_looks_and_its_days_stand_out(colour):
    day, night = icon.colour_look(colour, "light"), icon.colour_look(colour, "dark")
    # By night the days go from the accent to the text in it, as the style sheet has both in the dark.
    look = _accent(colour, "dark")
    assert [c for _at, c in night.ring] == [look["accent"], look["accent-ink"]]
    # A mark is asked 3:1 against what is around it (WCAG 1.4.11): the days on the middle of their tile.
    for tile, first in ((day, "#ffffff"), (night, night.ring[0][1])):
        top, bottom = _rgb(tile.top), _rgb(tile.bottom)
        middle = tuple((a + b) // 2 for a, b in zip(top, bottom, strict=True))
        assert sky.contrast(_rgb(first), middle) >= 3, (colour, tile)
    # Of the accent's hue on both sides, so that the icon says the colour at a glance.
    hues = [_hue(_rgb(c)) for c in (day.top, day.bottom, night.top, look["accent"])]
    assert max(hues) - min(hues) < 0.06, (colour, hues)


def test_each_theme_s_own_colour_is_the_icon_s_with_automatic():
    # The accent whose hue is nearest to the theme's own, by the style sheet; the sky's and the night's follow
    # the hour, as the live icon does.
    themes = [("light", k) for k, _n, _l in service.LIGHT_THEMES] + [
        ("dark", k) for k, _n, _l in service.DARK_THEMES
    ]
    nearest = {}
    for mode, theme in themes:
        if theme not in ("sky", "night"):
            own = _hue(_rgb(_theme(mode, theme)["accent"]))
            nearest[theme] = min(
                icon.COLOURS, key=lambda c: abs(_hue(_rgb(_accent(c, mode)["accent"])) - own)
            )
    assert nearest == service.THEME_COLOUR


@pytest.mark.parametrize("shade", [236, "teal", ("blue", "amber"), (236, "amber")])
def test_a_plan_that_follows_the_device_gets_both_drawings(shade):
    drawing = icon.live(3, shade, "auto")
    root = ElementTree.fromstring(drawing)
    assert {g.get("class") for g in root.findall(f"{SVG}g")} == {"light", "dark"}
    assert "@media (prefers-color-scheme: dark)" in drawing
    ids = [e.get("id") for e in root.iter() if e.get("id")]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(("day", "look"), [(0, "light"), (8, "dark"), (3, "noon"), (3, "")])
def test_an_icon_that_does_not_exist_is_refused(day, look):
    with pytest.raises(ValueError):
        icon.week(day, look)


@pytest.mark.parametrize(
    ("day", "shade", "mode"),
    [
        (8, 10, "light"),
        (3, 400, "dark"),
        (3, -1, "auto"),
        (3, 10, "sepia"),
        (3, "mauve", "light"),
        (3, "auto", "auto"),
        (3, "rose", "sepia"),
        (3, ("blue", "mauve"), "auto"),
        (3, ("blue", "amber", "rose"), "auto"),
    ],
)
def test_a_live_icon_that_does_not_exist_is_refused(day, shade, mode):
    with pytest.raises(ValueError):
        icon.live(day, shade, mode)


def test_the_installed_icons_drawings_are_the_modules(tmp_path):
    # The files in static/icons/ are written by icon.main(); a change to the
    # drawing that is not written out fails here.
    icon.main(tmp_path)
    for name in icon.STATIC:
        written = (tmp_path / name).read_text(encoding="utf-8")
        assert (ICONS / name).read_text(encoding="utf-8") == written, name


def test_the_tabs_icon_is_white_in_light_mode_and_graphite_in_dark_mode():
    drawing = (ICONS / "icon.svg").read_text(encoding="utf-8")
    root = ElementTree.fromstring(drawing)
    ids = [e.get("id") for e in root.iter() if e.get("id")]
    assert len(ids) == len(set(ids))  # the two drawings do not share a gradient
    looks = {g.get("class") for g in root.findall(f"{SVG}g")}
    assert looks == {"light", "dark"}
    assert "@media (prefers-color-scheme: dark)" in drawing
    assert icon.LOOKS["light"].top in drawing and icon.LOOKS["dark"].top in drawing


def _png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    width, height = struct.unpack(">II", head[16:24])
    return width, height


def test_the_installed_icons_are_pictures_of_todays_drawings_at_their_sizes():
    # benchmarks/app_icons.mjs makes them, and writes down the drawing each was made from: one changed
    # since is a picture to make again.
    made_from = json.loads(Path(__file__).with_name("app_icons.json").read_text(encoding="utf-8"))
    pictures = icon.pictures()
    for name, (size, drawing) in pictures.items():
        assert _png_size(ICONS / name) == (size, size)
        assert made_from[name] == hashlib.sha256(drawing.encode()).hexdigest()[:16], name
    assert made_from.keys() == pictures.keys()
    assert _png_size(ICONS / "favicon-32.png") == (32, 32)
    assert {p.name for p in ICONS.glob("*.png")} == {*pictures, "favicon-32.png"}  # and none besides


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: MORNING, background=False, sweep_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def _start(web) -> str:
    files = {"file": ("timetable.ics", SEMESTER.read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    token = start.headers["location"].split("/")[2]
    # In the sky's look, whose icon follows the hour: a new plan wears the front page's neurons (D378).
    for part, value in service.PALETTE_START.items():
        web.post(f"/p/{token}/palette", data={"part": part, "value": value})
    return token


def test_the_live_icon_is_served_and_may_be_kept_a_day(web):
    answer = web.get("/icon/week-3-120-dark.svg")
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "image/svg+xml"
    assert answer.headers["cache-control"] == "public, max-age=86400"
    assert answer.text == icon.live(3, 120, "dark")
    assert web.get("/icon/week-3-rose-dark.svg").text == icon.live(3, "rose", "dark")
    assert web.get("/icon/week-3-120.amber-auto.svg").text == icon.live(3, (120, "amber"), "auto")
    for missing in (
        "/icon/week-8-120-dark.svg",
        "/icon/week-3-400-dark.svg",
        "/icon/week-3-120-sepia.svg",
        "/icon/week-3-evening.svg",
        "/icon/week-3-mauve-dark.svg",
        "/icon/week-3-blue.amber.rose-auto.svg",
        "/icon/week-3-.-auto.svg",
    ):
        assert web.get(missing).status_code == 404, missing


def test_a_plans_pages_show_todays_icon_in_the_tab_and_the_top_bar(web):
    token = _start(web)
    page = web.get(f"/p/{token}").text
    # 08:00 in Paris on a Tuesday, 29 September: day 2, just after sunrise.
    position = daylight.day_position(*daylight.place("Europe/Paris"), MORNING)
    assert 1.0 < position < 1.1  # the sun has just risen
    step = sky.step_of(position)
    assert 'data-day="2"' in page and f'data-sun="{step}"' in page
    live = f"/icon/week-2-{step}-auto.svg"  # the plan follows the device: both drawings
    assert f'<link rel="icon" href="{live}" type="image/svg+xml" data-live-icon>' in page
    assert re.search(rf'<img class="brand-mark" src="{live}"[^>]*data-live-icon>', page)
    home = web.get("/").text
    assert "/static/icons/icon.svg" in home and "data-live-icon" not in home
    web.post(f"/p/{token}/appearance", data={"theme": "dark"})
    assert f"/icon/week-2-{step}-dark.svg" in web.get(f"/p/{token}").text


def test_a_plan_in_dark_mode_installs_the_graphite_icon(web):
    token = _start(web)
    page = _unversioned(web.get(f"/p/{token}").text)
    assert f'href="/p/{token}/manifest.webmanifest"' in page  # Automatic: pwa.js decides on the device
    assert 'href="/static/icons/apple-touch-icon.png"' in page
    web.post(f"/p/{token}/appearance", data={"theme": "dark"})
    page = _unversioned(web.get(f"/p/{token}").text)
    assert f'href="/p/{token}/manifest.webmanifest?look=dark"' in page
    assert 'href="/static/icons/apple-touch-icon-dark.png"' in page


def test_a_colour_chosen_for_the_app_is_its_icons_at_once(web):
    # The owner, 2026-12-25: "the app's icon must change colour in the logo on the home screen or desktop".
    token = _start(web)

    def head() -> str:
        return _unversioned(web.get(f"/p/{token}").text)

    assert "data-icon-light" not in head()  # the app's own, in the sky's colours, until one is chosen
    web.post(f"/p/{token}/palette", data={"part": "accent", "value": "rose"})
    page = head()
    live = "/icon/week-2-rose-auto.svg"
    assert f'<link rel="icon" href="{live}" type="image/svg+xml" data-live-icon>' in page
    assert re.search(rf'<img class="brand-mark" src="{live}"[^>]*data-live-icon>', page)
    assert 'data-icon-light="rose" data-icon-dark="rose"' in page  # for ui.js, which moves the day on
    assert f'href="/p/{token}/manifest.webmanifest?colour=rose"' in page
    assert 'href="/static/icons/apple-touch-icon-rose.png"' in page
    web.post(f"/p/{token}/appearance", data={"theme": "dark"})
    page = head()
    assert "/icon/week-2-rose-dark.svg" in page
    assert f'href="/p/{token}/manifest.webmanifest?look=dark&amp;colour=rose"' in page
    assert 'href="/static/icons/apple-touch-icon-rose-dark.png"' in page
    # Another theme leaves it. Automatic is each theme's own: Dim's is amber, and the light Sky's the hour's.
    web.post(f"/p/{token}/palette", data={"part": "dark", "value": "dim"})
    assert "/icon/week-2-rose-dark.svg" in head()
    web.post(f"/p/{token}/palette", data={"part": "light", "value": "sky"})
    web.post(f"/p/{token}/palette", data={"part": "accent", "value": "auto"})
    page = head()
    assert "/icon/week-2-amber-dark.svg" in page and "apple-touch-icon-amber-dark.png" in page
    web.post(f"/p/{token}/appearance", data={"theme": "auto"})
    page = head()
    step = re.search(r'data-hour="(\d+)"', page)[1]
    assert f'href="/icon/week-2-{step}.amber-auto.svg"' in page and 'data-icon-dark="amber"' in page
    assert 'href="/static/icons/apple-touch-icon.png"' in page and "data-icon-light" not in page
    # And the Star look, by day and by night, is blue.
    web.post(f"/p/{token}/palette/preset", data={"preset": "star"})
    assert "/icon/week-2-blue-auto.svg" in head()


def test_orange_is_the_icons_once_it_is_chosen(web, tmp_path):
    token = _start(web)
    plan = lambda: service.load_subscription(tmp_path, token)  # noqa: E731
    # A plan from before D356, which began on orange with nothing kept.
    old = lambda s: replace(s, options={k: v for k, v in s.options.items() if k != "palette"})  # noqa: E731
    service.update_subscription(tmp_path, token, old)
    assert service.palette_of(plan())["accent"] == "orange" and service.icon_colours(plan()) == ("", "")
    web.post(f"/p/{token}/palette", data={"part": "light", "value": "paper"})
    assert service.icon_colours(plan()) == ("", "")  # a theme chosen is no colour chosen
    web.post(f"/p/{token}/palette", data={"part": "accent", "value": "orange"})
    assert service.icon_colours(plan()) == ("orange", "orange")
    # A plan from before the choice was kept: any other accent can only have been chosen.
    for accent, by in (("orange", ("", "")), ("violet", ("violet", "violet")), ("auto", ("blue", "amber"))):
        options = {**plan().options, "palette": {"light": "paper", "dark": "dim", "accent": accent}}
        options.pop("app_icon")
        assert service.icon_colours(replace(plan(), options=options)) == by
    # Where looks are drawn the device knows the colour (D338); a look kept is its icon's.
    web.post(f"/p/{token}/appearance", data={"theme": "surprise"})
    assert service.icon_colours(plan()) == ("", "")
    web.post(f"/p/{token}/look/keep", data={"drawn": "dark dim teal"})
    assert service.icon_colours(plan()) == ("teal", "teal")


def test_appearance_shows_the_icon_and_says_how_the_one_on_a_device_changes(web):
    token = _start(web)
    web.post(f"/p/{token}/palette", data={"part": "accent", "value": "green"})
    page = _unversioned(web.get(f"/p/{token}/settings/look").text)
    card = page.split('id="app-icon"')[1].split("</div>")[0]
    assert 'src="/static/icons/icon-192-green.png"' in card and "data-app-icon" in card
    # One line for a device without the app, shown with no script too, and one for each that has it.
    assert re.findall(r'data-icon-how="(\w+)"( hidden)?', card) == [
        ("add", ""), ("again", " hidden"), ("offer", " hidden"), ("drawn", " hidden"),
    ]  # fmt: skip
    assert f'href="/p/{token}/settings/phone#app"' in card


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_a_browser_is_asked_for_another_icon_only_when_the_student_has_chosen_one():
    done = subprocess.run(["node", str(SCENES)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("look", ["light", "dark"])
@pytest.mark.parametrize("colour", ["", "rose", "mauve"])
def test_the_manifest_lists_the_icons_of_its_look_and_they_exist(web, look, colour):
    token = _start(web)
    for path in ("/manifest.webmanifest", f"/p/{token}/manifest.webmanifest"):
        body = web.get(path, params={"look": look, "colour": colour}).json()
        sources = [i["src"] for i in body["icons"]]
        pictures = [s for s in sources if s.endswith(".png")]
        assert len(pictures) == 3, sources
        assert all(s.endswith("-dark.png") == (look == "dark") for s in pictures), sources
        # In the colour asked for where the app has it, on a plan's; and then not the white one by it.
        coloured = colour == "rose" and path.startswith("/p/")
        assert all(("-rose" in s) == coloured for s in sources), sources
        # Under their plain names: another address is another icon to Chrome, which would offer the same one
        # as new at every release (D339).
        assert all(s.startswith("/static/icons/") for s in sources), sources
        for source in sources:
            assert web.get(source).status_code == 200, source
        # The ground of the look the plan wears, the sky, under the icon while the app opens (D315).
        assert body["background_color"] == ("#0e1015" if look == "dark" else "#f2f2f7")
