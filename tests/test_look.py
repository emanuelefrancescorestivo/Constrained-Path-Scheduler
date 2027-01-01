"""
D139: the look the owner chose (2026-11-16): one type face, Plus Jakarta Sans, shipped
with its licence; every icon Lucide's, shipped with its licence, drawn inline by the
server on one grid and one stroke; each place's picture a line icon on a soft tile of
its colour, not a drawing on a bright gradient. What must hold: the app names only its
own font files; the icons it draws are the files it ships, unchanged, and nothing else;
the sidebar, the tab bar, the pictures and the badges are drawn by the one helper; a name
that is not an icon is refused.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import crests, service
from cps.web import Config, create_app, icons

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "src" / "cps" / "web"
NOW = datetime(2026, 10, 14, 8, 0, tzinfo=UTC)
LUCIDE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def _plan(where: Path) -> str:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(where, service.finish_first_run(sub))
    return sub.token


def test_one_type_face_of_the_apps_own_with_its_licence():
    css = (WEB / "static" / "style.css").read_text(encoding="utf-8")
    faces = set(re.findall(r'@font-face \{\s*font-family: "([^"]+)"', css))
    # D200: and the maths font, for a card's MathML only; D228: Caveat, for what is written by hand.
    assert faces == {"Plus Jakarta Sans", "Latin Modern Math", "Caveat"}
    assert re.search(r'--font-text: "Plus Jakarta Sans"', css) and re.search(
        r'--font-display: "Plus Jakarta Sans"', css
    )
    shipped = sorted(p.name for p in (WEB / "static" / "fonts").iterdir())
    assert shipped == [
        "GUST-FONT-LICENSE.txt",
        "MANIFEST-Latin-Modern-Math.txt",
        "MANIFEST-Repetita-Modern.txt",
        "OFL-Caveat.txt",
        "OFL-PlusJakartaSans.txt",
        "README-Latin-Modern-Math.txt",
        "caveat-latin-ext.woff2",
        "caveat-latin.woff2",
        "latinmodern-math.woff2",
        "plus-jakarta-sans-latin-ext.woff2",
        "plus-jakarta-sans-latin.woff2",
        # D395: the letters of a finished course's cards, loaded by the story's pages alone (test_story).
        *(
            f"repetita-modern-{cut}.woff2"
            for cut in ("bold", "caps", "display", "dunhill", "italic", "regular")
        ),
    ]
    base = (WEB / "templates" / "base.html").read_text(encoding="utf-8")
    assert re.findall(r"asset\('fonts/([^']+)'\)", base) == ["plus-jakarta-sans-latin.woff2"]


def test_the_icons_shipped_are_lucides_unchanged_with_the_licence_and_only_those_drawn():
    folder = icons.ICONS
    licence = (folder / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("ISC License") and "Feather (MIT)" in licence
    files = {p.stem for p in folder.glob("*.svg")}
    assert files == icons.shipped()  # every icon drawn is shipped, and nothing else is
    assert {p.name for p in folder.iterdir()} == {f"{n}.svg" for n in files} | {"LICENSE"}
    for name in files:
        assert "@license lucide-static v0.460.0 - ISC" in (folder / f"{name}.svg").read_text(encoding="utf-8")
        assert str(icons.icon(name)).startswith(LUCIDE)
    # The diary's kinds of work, the crests (D189) and every picture a template names have one.
    assert {kind for kind, _ in service.WORK_WORDS} <= set(icons.ART)
    assert {f.icon for f in crests.FAMILIES} | {r.icon for r in crests.RARES} <= icons.shipped()
    named = set()
    for page in (WEB / "templates").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        named |= set(re.findall(r'\bart\("([a-z]+)"', text))
        for icon in re.findall(r"""lucide\(["']([a-z0-9-]+)["']\)""", text):
            assert icon in icons.shipped(), (page.name, icon)
        for place in re.findall(r"""place_icon\(["']([a-z]+)["']\)""", text):
            assert place in icons.OWN, (page.name, place)
    assert named and named <= set(icons.ART)


def test_a_name_that_is_not_an_icon_is_refused():
    for wrong in ("../app", "Settings", "settings.svg", ""):
        with pytest.raises(ValueError):
            icons.icon(wrong)
    with pytest.raises(FileNotFoundError):
        icons.icon("no-such-icon")


def test_tiles_are_all_in_the_looks_accent_but_the_study_tips():
    """D403: one colour for every place, the look's; they had twenty hues. The study tips keep theirs, by the
    owner's word, so what is coloured there is a topic of theirs."""
    css = (WEB / "static" / "style.css").read_text(encoding="utf-8")
    tile = css[css.index("\n.art {") : css.index("}", css.index("\n.art {"))]
    assert "linear-gradient" not in tile and "--hue" not in tile
    assert "color-mix(in srgb, var(--accent) var(--t-mix), var(--surface))" in tile
    hued = re.findall(r"^(\S*)\.art-([a-z]+) \{ --hue", css, re.M)
    assert hued and {before for before, _name in hued} == {".is-tip"}
    for page in ("tips.html", "_panel.html"):
        text = (WEB / "templates" / page).read_text(encoding="utf-8")
        assert all("tip=true" in call for call in re.findall(r"art\(pictures[^)]*\)", text)), page
    for hue in ("green", "orange", "purple", "pink", "amber", "teal", "indigo", "grey"):
        assert css.count(f"--t-{hue}: #") == 3, hue  # light, and dark twice (device and plan)
    assert "linear-gradient" not in "".join(re.findall(r"\.art-[a-z]+ \{[^}]*\}", css))


def test_a_place_has_an_icon_of_its_own_a_line_a_plane_and_one_star():
    """D403: what one does is Lucide's; where one goes is the app's. Each is on the same grid, says nothing to
    a screen reader and has one star, no more; `sparkles` is what AI writes, and nothing else."""
    for name in icons.OWN:
        drawn = str(icons.place(name))
        assert drawn.startswith('<svg class="place-icon" viewBox="0 0 24 24" aria-hidden="true">'), name
        assert [drawn.count(f'class="ic-{part}"') for part in ("plane", "line", "star")] == [1, 1, 1], name
        numbers = [float(n) for n in re.findall(r"-?\d*\.?\d+", "".join(re.findall(r' d="([^"]+)"', drawn)))]
        assert min(numbers) >= -1 and max(numbers) <= 24, name
    assert set(icons.OWN_TILES.values()) <= set(icons.OWN) and set(icons.OWN_TILES) <= set(icons.ART)
    assert str(icons.tile("cards")) == str(icons.place("cards"))
    assert str(icons.tile("brain")) == str(icons.icon("brain"))
    writes = {
        page.stem
        for page in (WEB / "templates").glob("*.html")
        if re.search(r"""lucide\(["']sparkles["']\)""", page.read_text(encoding="utf-8"))
    }
    # The week's summary, a course's plan and threads, the games' questions, the tutor's answer.
    assert writes == {
        "_constellation",
        "_course_week",
        "_game_on",
        "_post",
        "course",
        "courses",
        "guide_moodle",
        "home",
    }


def test_the_rings_of_methods_leave_the_others_their_colour():
    """AUDIT 356: a method's ring (D403) named its arcs as the ring of a share does, and said their colour for
    both: the week's ring on Today was a grey circle."""
    css = (WEB / "static" / "style.css").read_text(encoding="utf-8")
    assert re.findall(r"^\.ring-arc \{([^}]*)\}", css, re.M) == [
        " stroke: var(--accent); stroke-linecap: round; transition: stroke-dasharray 0.6s"
        " cubic-bezier(0.2, 0.9, 0.3, 1); "
    ]
    assert ".method-ring .ring-arc { fill: none; stroke: var(--tone);" in css


def test_an_icons_line_goes_with_the_size_it_is_seen_at():
    """D403: one line width for every size made a large icon coarse. A rule that sizes one from 22 px gives it
    the pen of that size; a smaller one has the grid's own. A tick in its box is heavier, to be seen."""
    css = re.sub(r"/\*.*?\*/", "", (WEB / "static" / "style.css").read_text(encoding="utf-8"), flags=re.S)
    own = (".tick svg", ".todo-box svg", ".garden-week svg", "body[data-sky] .tabbar svg")
    seen = 0
    for selector, body in re.findall(r"([^{}]*)\{([^{}]*)\}", css):
        wide = re.search(r"(?<![-\w])width: (\d+)px", body)
        if not re.search(r"svg(?![-\w])(?![^,]*\s)", selector.strip()) or not wide:
            continue
        size, line = int(wide.group(1)), re.search(r"stroke-width: ([^;]+)", body)
        drawing = "stroke: none" in body or re.search(r"fill: (?!none|var\(--accent-soft\))", body)
        if not 12 <= size <= 48 or drawing or any(name in selector for name in own):
            continue
        pen = "var(--pen-xl)" if size >= 28 else "var(--pen-lg)" if size >= 22 else "var(--pen)"
        assert (line.group(1) if line else "var(--pen)") == pen, (selector.strip()[-80:], size)
        seen += 1
    assert seen > 60


def test_the_sidebar_the_tab_bar_and_the_pictures_are_lucides_or_the_apps(web, tmp_path):
    token = _plan(tmp_path)
    you = unescape(web.get(f"/p/{token}/you").text)
    side = you[you.index('<aside class="sidebar"') : you.index("</aside>")]
    tabs = you[you.index('<nav class="tabbar"') :]
    tabs = tabs[: tabs.index("</nav>")]
    # D242: the five places and Moodle; the headquarters' flag is the app's own (D410).
    for part, count, own in ((side, 6, 1), (tabs, 5, 0)):
        drawn = re.findall(r"<svg[^>]*>", part)
        lucide = [d for d in drawn if not d.startswith('<svg class="place-icon"')]
        assert len(drawn) >= count and all(d.startswith(LUCIDE[:-1]) for d in lucide), drawn
        assert len(drawn) - len(lucide) == own
    assert str(icons.icon("book-open-text")) in side and str(icons.icon("circle-user")) in side
    settings = unescape(web.get(f"/p/{token}/settings").text)
    pictures = re.findall(r'<span class="art art-[a-z]+" aria-hidden="true">(<svg[^>]*>)', settings)
    # You's rows until D332: Settings' six parts, how you study, what Spark knows (D388), and the three places
    # the plan is linked from.
    assert len(pictures) == 11
    assert all(svg.startswith((LUCIDE[:-1], '<svg class="place-icon"')) for svg in pictures)
    progress = unescape(web.get(f"/p/{token}/you").text)
    assert "badge-art" not in progress or LUCIDE[:40] in progress[progress.index("badge-art") :]
