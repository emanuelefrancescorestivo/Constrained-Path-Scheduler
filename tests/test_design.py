"""D222: one look, "Il quaderno di Spark", kept by the tokens rather than by each rule.

A new plan starts on Spark (light), Evening (dark) and the orange accent; their pages carry the
sky of the hour in the header only, and their cards are solid. Rules use the tokens (`var(--…)`):
the ratchet below counts the values typed by hand in rules (not in token definitions) and fails
when a change adds one, so the look cannot drift a value at a time. A change that removes some
lowers the ceiling in the same commit; one that needs a new value adds a token for it instead.
"""

from __future__ import annotations

import re
from pathlib import Path

from cps import service

STATIC = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static"
STYLE = STATIC / "style.css"

# Counted on D222's style.css and again on D403's, when the sizes of text became nine and the corners six;
# lower them as values become tokens, never raise them.
CEILINGS = {
    "hex colours": 93,
    "rgb colours": 36,
    "font sizes": 36,
    "corner radii": 3,
    "shadows": 16,
}


def rule_declarations() -> list[tuple[str, str]]:
    """Every declaration of the style sheet that is not a token's definition."""
    css = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)
    return [(p, v) for p, v in re.findall(r"([-\w]+)\s*:\s*([^;{}]+)", css) if not p.startswith("--")]


def hand_typed() -> dict[str, set[str]]:
    rules = rule_declarations()

    def distinct(prop: str) -> set[str]:
        return {re.sub(r"\s+", " ", v.strip()) for p, v in rules if p == prop and "var(" not in v}

    return {
        "hex colours": {h.lower() for _, v in rules for h in re.findall(r"#[0-9a-fA-F]{3,8}\b", v)},
        "rgb colours": {
            re.sub(r"\s+", " ", m)
            for _, v in rules
            for m in re.findall(r"rgba?\([^)]*\)", v)
            if "var(" not in m
        },
        "font sizes": distinct("font-size"),
        "corner radii": distinct("border-radius"),
        "shadows": distinct("box-shadow"),
    }


def test_no_new_value_typed_by_hand():
    counts = {kind: len(values) for kind, values in hand_typed().items()}
    over = {kind: (counts[kind], CEILINGS[kind]) for kind in CEILINGS if counts[kind] > CEILINGS[kind]}
    assert not over, f"values typed by hand in rules, (now, ceiling): {over}; use a token"


def test_the_scales_are_one_ladder_each_and_every_sheet_stands_on_them():
    """D403: nine sizes of text, none under 12 px, and the corners from a mark to a sheet. A sheet of the app
    asks for a step of them by name, and a name that is not a step would silently be no size at all."""
    css = STYLE.read_text(encoding="utf-8")
    sizes = [float(v) * 16 for v in re.findall(r"^  --type-\d: ([\d.]+)rem;", css, flags=re.M)]
    assert sizes == [12, 13, 14, 15, 16, 17, 20, 24, 30]
    names = ("-mark", "-xs", "-sm", "", "-lg", "-xl")
    corners = [float(re.search(rf"^  --radius{n}: ([\d.]+)px;", css, flags=re.M).group(1)) for n in names]
    assert corners == sorted(corners)
    # A corner is each element's own, and what a browser gives an element that sets none is the same step.
    for name, px in zip(names[1:], corners[1:], strict=True):
        own = f'{{ syntax: "<length>"; inherits: false; initial-value: {px:g}px; }}'
        assert f"@property --radius{name} {own}" in css
    steps = {f"--type-{n}" for n in range(1, 10)} | {f"--radius{n}" for n in (*names, "-full")}
    for sheet in STATIC.glob("*.css"):
        used = set(re.findall(r"var\((--(?:type-\w+|radius[\w-]*))\)", sheet.read_text(encoding="utf-8")))
        assert used <= steps, (sheet.name, used - steps)


def test_a_new_plan_wears_the_front_page_and_one_from_before_keeps_the_notebook():
    """D378: the neurons of the front page by day and by night, as the device is set, for whoever comes now;
    the sky on the pages without a plan (D356). The choice is kept with the plan as it begins, so one from
    before with none kept stays on D222's notebook: its look does not change by itself."""
    sky = {"light": "sky", "dark": "night", "accent": "auto"}
    assert service.PALETTE_START == service.palette_of(None) == sky

    def plan(options: dict) -> service.Subscription:
        return service.Subscription("t", "2026-12-26", None, None, (), (), options)

    new = service.begin_first_run(plan({}))
    assert service.palette_of(new) == service.FRONT_LOOK and service.theme_of(new) == "auto"
    assert service.icon_colours(new) == ("teal", "amber")  # the icon in the look's own colours (D339)
    before = service.palette_of(plan({}))
    assert before == service.PALETTE_BEFORE == {"light": "spark", "dark": "evening", "accent": "orange"}
    # The sky and the notebook keep the sky of the hour, the notebook in its header only.
    assert {*sky.values(), *before.values()} - {"auto", "orange"} <= service.SKY_THEMES


def test_a_plan_that_chose_keeps_its_look():
    """Choosing any one part stored all three (D156's `set_palette`), so a plan that chose
    before D222 keeps the sky, the night and the accent it had."""

    def plan(options: dict) -> service.Subscription:
        return service.Subscription("t", "2026-12-07", None, None, (), (), options)

    before = {"light": "sky", "dark": "night", "accent": "auto"}
    assert service.palette_of(plan({"palette": before})) == before
    assert service.palette_of(plan({})) == service.PALETTE_BEFORE
    chose = service.set_palette(plan({}), "accent", "teal")
    assert service.palette_of(chose) == {"light": "spark", "dark": "evening", "accent": "teal"}


def test_the_notebook_page_in_both_modes_and_both_ways():
    css = STYLE.read_text(encoding="utf-8")
    start = css.index('/* -- D222: "Il quaderno di Spark", the page itself.')
    block = css[start : css.index("/* Each choice's swatch on Appearance", start)]
    # Followed from the device, and chosen outright, light and dark.
    for selector in (
        ':root[data-light="spark"]:not([data-theme="dark"])',
        ':root[data-dark="evening"]:not([data-theme="light"])',
        ':root:is([data-light="spark"][data-theme="light"], [data-dark="evening"][data-theme="dark"])',
    ):
        rules = [line for line in block.splitlines() if line.startswith(selector)]
        assert any("body[data-sky]::before" in line for line in rules), selector  # the header's sky
        assert not any(".card" in line for line in rules), selector  # its panes are every look's (D394)
    # The header is a band of the page, not the whole background, and has the grid.
    assert "height: 300px" in block and "var(--grid-line)" in block


def test_every_theme_and_accent_has_its_swatch():
    css = STYLE.read_text(encoding="utf-8")
    for key, _, _ in service.LIGHT_THEMES + service.DARK_THEMES:
        assert f".swatch.sw-{key} " in css, key
    for key, _ in service.ACCENTS:
        if key != "auto":
            assert f".accent-dot.sw-{key} " in css, key


def test_a_bare_fieldset_is_no_pane_of_its_own():
    """AUDIT 157: the notebook's solid panes (D222) gave every fieldset a border and a background,
    the bare ones too, which group a few controls inside a card (AUDIT 80): the course's chips on
    the share forms, a study method's steps (D229). One rule makes every look's panes since D394."""
    css = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)
    panes = [
        rule
        for rule in re.findall(r"([^{}]*\{[^{}]*\})", css)
        if re.search(r"fieldset[^{}]*\{[^}]*background:[^;]*var\(--(pane|glass-field)\)", rule)
    ]
    assert len(panes) == 2, "a pane, and one inside another"
    assert all(rule.split("{")[0].count("fieldset:not(.bare)") == 1 for rule in panes), panes


def test_rows_of_choices_keep_no_form_labels_margin_and_a_posts_numbers_wrap():
    # AUDIT 166 (the owner: "the paddings are still off"): measured in Chromium at 390 px.
    css = STYLE.read_text(encoding="utf-8")
    assert ".cc-steps label, .run-choice, .widget-row, .check-row, .focus-rhythm { margin: 0; }" in css
    assert ".post-stats { display: flex; flex-wrap: wrap;" in css
    assert (
        "body[data-sky][data-garden] .garden .g-vine, "
        "body[data-sky][data-garden] .garden .g-flower { display: none; }" in css
    )


def test_a_link_to_a_point_of_a_page_and_a_long_word_stay_in_sight():
    """AUDIT 264: what a link leads to on a page lands under the bar at the top, not behind it; AUDIT 265: on
    a narrow phone what does not fit takes a line of its own. benchmarks/spaces.mjs measures both."""
    css = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)
    assert ":where(.has-tabs [id]) { scroll-margin-top: calc(var(--topbar) + 12px); }" in css
    sky = (STATIC / "skymap.css").read_text(encoding="utf-8")  # the map's own sheet since D396
    assert ".map-foot { flex-wrap: wrap; } .map-foot > .map-hint { flex: 1 0 100%; }" in sky
    narrow = css[css.index("@media (max-width: 340px) {\n  .btn") :]
    assert "white-space: normal" in narrow[: narrow.index("\n}")]


def test_every_picture_a_style_sheet_names_is_there():
    """AUDIT 331: the Star look's screen of What's new asked for a drawing that D394 had replaced, and showed
    none; nothing said so but a 404 in the browser's log."""
    asked = 0
    for sheet in sorted(STATIC.glob("*.css")):
        for name in re.findall(r"url\(\"?([^\")]+)\"?\)", sheet.read_text(encoding="utf-8")):
            if not name.startswith(("data:", "#")):
                asked += 1
                assert (STATIC / name.removeprefix("/static/")).is_file(), f"{sheet.name}: {name}"
    assert asked > 60


def test_what_is_fixed_to_the_screen_has_a_name_of_its_own():
    """AUDIT 333: Spark's line under the bar took the name his answers had in the feed, and they were fixed to
    the screen too: over the buttons under them, and cut by the edge of their card."""
    plain = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)
    fixed = set(re.findall(r"(?m)^\s*\.([\w-]+)\s*\{[^{}]*position:\s*fixed", plain))
    assert "spark-line" in fixed and len(fixed) > 10
    pages = [p.read_text(encoding="utf-8") for p in (STATIC.parent / "templates").glob("*.html")]
    for name in fixed:
        word = re.compile(rf'class="[^"]*(?<![\w-]){re.escape(name)}(?![\w-])')
        assert sum(bool(word.search(page)) for page in pages) <= 1, name


def test_nothing_in_the_semester_hides_the_glass_it_stands_on():
    """AUDIT 333: the column of the courses' names had a flat ground, to hide the weeks that passed under
    it."""
    plain = re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)
    names = " ".join(re.findall(r"\.sem-grid tbody th \{([^}]*)\}", plain))
    assert "position: sticky" in names and "display: block" in names and "background" not in names


def test_no_class_is_laid_out_in_two_ways():
    """AUDIT 354: a new button took the name of a form already there, and its later rule made the form 32 px
    wide. One class, alone in its selector, has one `display` outside the rules for a kind of screen, in the
    sheet of every page and in each page's own beside it."""
    inside = r"[^{}]*"
    block = rf"\{{(?:{inside}\{{(?:{inside}\{{{inside}\}})*{inside}\}})*{inside}\}}"
    found: dict[str, dict[str, set[str]]] = {}
    for sheet in STATIC.glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", sheet.read_text(encoding="utf-8"), flags=re.S)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(rf"@[^{{}};]+{block}", "", css)):
            shown = re.search(r"(?:^|;)\s*display:\s*([a-z-]+)", body)
            if shown is None or "(" in selector:
                continue
            for one in selector.split(","):
                if re.fullmatch(r"\s*\.[\w-]+\s*", one):
                    found.setdefault(one.strip(), {}).setdefault(sheet.name, set()).add(shown.group(1))
    assert len(found) > 300  # the sheets are read
    for name, sheets in found.items():
        for sheet, ways in sheets.items():
            assert len(ways | sheets.get("style.css", set())) == 1, f"{name} in {sheet}: {sorted(ways)}"
