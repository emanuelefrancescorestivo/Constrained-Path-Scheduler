"""
The size of text and icons on a phone (DECISIONS.md D329). The owner: "give the user the chance to select
the size of text and icons on the phones ... sometimes you want to read the mathematical lines in one
single line".

What must hold: a plan starts at the standard size, whose pages are shown as they were; each other size
is the scale a phone shows every page at, with no width of its own, so nothing runs off the screen; it is
chosen in Appearance or by the "Aa" of a game and of a flashcard, in place, and kept with the plan. And
what the owner's pictures showed: a question and what answers it at one size, right and wrong said by the
card's own edge, the mathematics font asked for as the page arrives (AUDIT 256).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import cards, service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "cps" / "web" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)
STANDARD = '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'


@pytest.fixture
def plan(tmp_path) -> service.Subscription:
    ics = (ROOT / "examples" / "sample-semester.ics").read_bytes()
    sub = service.start_subscription(tz="Europe/Paris", ics=ics, now=NOW)
    service.save_subscription(tmp_path, sub)
    pairs = [(f"What is $x_{n}$?", f"$x_{n} = \\bar X + {n}$") for n in range(8)]
    cards.add(service._store(tmp_path), sub.token, "Algebra 3", pairs, NOW)
    return sub


@pytest.fixture
def web(tmp_path) -> TestClient:
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_a_size_is_the_scale_a_phone_shows_every_page_at(web, plan, tmp_path):
    at = f"/p/{plan.token}"
    assert service.size_of(plan) == service.size_of(None) == "standard"
    assert STANDARD in web.get(at).text and STANDARD in web.get("/").text
    for size, scale in service.SIZES.items():
        answer = web.post(f"{at}/size", data={"size": size}, follow_redirects=False)
        assert answer.status_code == 303 and answer.headers["location"].endswith(
            "/settings/look?saved=theme#size"
        )
        assert service.size_of(service.load_subscription(tmp_path, plan.token)) == size
        for path in ("", "/week", "/courses", "/cards", "/settings/look"):
            meta = re.search(r'<meta name="viewport" content="([^"]*)">', web.get(at + path).text)[1]
            # Without a width: the page is as wide as the screen divided by the scale.
            expected = "width=device-width, initial-scale=1" if scale == 1 else f"initial-scale={scale}"
            assert meta == f"{expected}, viewport-fit=cover", (size, path)
        look = web.get(f"{at}/settings/look").text
        pressed = re.findall(
            r'<button type="submit" name="size" value="(\w+)"[^>]* aria-pressed="true"', look
        )
        assert pressed == [size]
    assert STANDARD in web.get("/").text  # the front page is no plan's
    # What a phone 393 points wide shows is laid out as on one of these widths (DECISIONS.md D329).
    assert [int(393 / scale) for scale in service.SIZES.values()] == [446, 418, 393, 357]
    # As a phone 320 to 430 px wide shows them, the widths every page is checked at: 360 at the largest, 412
    # at the smallest are the common ends.
    assert 360 / max(service.SIZES.values()) >= 320 and 412 / min(service.SIZES.values()) <= 470


def test_the_size_is_changed_in_place_from_a_game_and_a_card(web, plan, tmp_path):
    at = f"/p/{plan.token}"
    for path in (
        "/play/quiz?course=Algebra+3",
        "/play/gap?course=Algebra+3",
        "/play/truth?course=Algebra+3",
        "/play/match?course=Algebra+3",
        "/cards/review?course=Algebra+3",
    ):
        page = web.get(at + path).text
        assert page.count('class="size-key" popovertarget="size-sheet"') == 1, path
        assert page.count('id="size-sheet" popover') == 1 and page.count("data-viewport=") == 4, path
        assert 'data-viewport="initial-scale=0.88, viewport-fit=cover"' in page, path
    kept = web.post(f"{at}/size", data={"size": "small"}, headers={"Accept": "application/json"})
    assert kept.json() == {"size": "small"}
    assert service.size_of(service.load_subscription(tmp_path, plan.token)) == "small"
    for accept, status in (("application/json", 400), ("text/html", 400)):
        assert web.post(f"{at}/size", data={"size": "huge"}, headers={"Accept": accept}).status_code == status
    assert service.size_of(service.load_subscription(tmp_path, plan.token)) == "small"
    script = (STATIC / "ui.js").read_text(encoding="utf-8")
    assert "showAt(button.dataset.viewport);" in script and "maximum-scale=${scale}" in script
    # A computer's browser has its own zoom: no choice is shown that would do nothing.
    assert "@media (hover: hover) and (pointer: fine) { .size-choice, .size-key { display: none; } }" in CSS


def test_what_is_read_is_one_size_and_right_or_wrong_is_the_card_s_edge():
    """AUDIT 256: the gap's formula was larger than its question, and the line that said wrong ran against
    the answers."""
    for rule in (
        ".truth-card .flash-front {",
        ".truth-shown {",
        ".gap-formula {",
    ):
        assert re.search(re.escape(rule) + r"[^}]*font-size: var\(--read\);", CSS), rule
    for rule in (".flashcard-full .flash-front {", ".flashcard-full .flash-back {"):
        assert re.search(re.escape(rule) + r"[^}]*font-size: var\(--read-card\);", CSS), rule
    card = re.search(r"\n\.truth-card \{([^}]*)\}", CSS)[1]
    assert "border" not in card
    assert ":root body[data-sky] .card.truth:has(> .is-wrong:not([hidden]))" in CSS


def test_an_answer_is_never_cut_where_it_differs_from_the_next():
    """AUDIT 256: four long answers side by side showed the same half of a formula."""
    script = (STATIC / "ui.js").read_text(encoding="utf-8")
    # A formula in a button that may break its words anywhere says how wide it is, not how much room it got.
    assert "math { overflow-wrap: normal; }" in CSS
    # Too long for half the card, the answers take a line each; then a formula breaks after its relations.
    assert 'four.classList.add("is-long");' in script and "else long.forEach(breakAfterRelations);" in script
    assert ".gap-options.is-long { grid-template-columns: minmax(0, 1fr); }" in CSS
    assert ".gap-options:not(.is-long) { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }" in CSS
    # Whole in a button, which does not scroll; and measured again when the mathematics font arrives.
    assert 'strip.closest(".gap-formula, button") ? 0.5 : 2 / 3' in script
    assert 'document.fonts?.addEventListener?.("loadingdone"' in script


def test_a_page_with_a_formula_asks_for_its_font_first(web, plan):
    at = f"/p/{plan.token}"
    font = (
        r'<link rel="preload" href="/static/v/\w+/fonts/latinmodern-math\.woff2" '
        r'as="font" type="font/woff2" crossorigin>'
    )
    game = web.get(f"{at}/play/quiz?course=Algebra+3")
    assert "<math" in game.text and len(re.findall(font, game.text)) == 1
    assert game.text.index("latinmodern-math") < game.text.index("style.css")
    assert int(game.headers["content-length"]) == len(game.content)
    today = web.get(f"{at}/settings/look").text
    assert "<math" not in today and "latinmodern-math" not in today


def test_the_largest_size_is_no_wider_than_a_small_phone():
    """AUDIT 257: at the largest size a page is laid out as on a phone of 357 points, where a button that did
    not wrap made the guide to the Moodle key wider than the screen."""
    assert ".moodle-key-steps .btn { max-width: 100%; white-space: normal; text-align: left; }" in CSS
    assert ".moodle-key-form .row-input { flex-wrap: wrap; }" in CSS
    # A phone's calendar says the month of this year by its name: "Novembre 2026" was cut, and so was
    # "Dic 2026 – gen 2027", at the turn of the year (AUDIT 340).
    script = (STATIC / "calendar.js").read_text(encoding="utf-8")
    assert "const phone = window.innerWidth <= 640;" in script
    assert "iso.slice(0, 4) === this.today.slice(0, 4)" in script and "phone && ours(iso) ? {}" in script
    assert "...(ours(first) ? {} : year(last))" in script
    # A look's scene stands by Today's title only (D394): over a review's row, the first run's steps or You's
    # buttons, where the Star look's Dipper once was, there is none.
    assert "look-scene" not in (STATIC.parent / "templates" / "base.html").read_text(encoding="utf-8")
