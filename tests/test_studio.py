"""
A session running, redrawn (DECISIONS.md D416): the clock, one dock, the two colours each place lends, and the
Studio, the one panel that took the place of "Tools" and "Where" and has Spark in it.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import focusplaces, service

ROOT = Path(__file__).resolve().parents[1]
STYLE = (ROOT / "src/cps/web/static/style.css").read_text(encoding="utf-8")
SCRIPT = (ROOT / "src/cps/web/static/focus.js").read_text(encoding="utf-8")
CLOCK = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris
PARTS = ("path", "stuff", "spark", "place")


@pytest.fixture
def plan(tmp_path):
    made = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples/sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=CLOCK,
    )
    made = service.start_focus(service.finish_first_run(made), "Algebra 3", goal=45, aim="Sheet 4", now=CLOCK)
    for step in ("Read the two definitions", "Exercises 1 to 4"):
        made = service.add_focus_step(made, step)
    service.save_subscription(tmp_path, made)
    return service.load_subscription(tmp_path, made.token)


@pytest.fixture
def web(tmp_path, plan):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(
        store=tmp_path,
        clock=lambda: CLOCK + timedelta(minutes=5),
        background=False,
        sweep_every=None,
        remind_every=None,
    )
    with TestClient(create_app(config)) as client:
        yield client


def _page(web, plan) -> str:
    return unescape(web.get(f"/p/{plan.token}/focus").text)


def _part(page: str, part: str) -> str:
    """What one of the Studio's parts holds."""
    start = page.index(f'<section class="studio-part is-{part}"')
    after = [page.index(f'<section class="studio-part is-{p}"') for p in PARTS[PARTS.index(part) + 1 :]]
    return page[start : after[0] if after else page.index('id="live-people"')]


# -- the Studio -----------------------------------------------------------------------------------


def test_the_studio_shows_one_part_at_a_time_without_a_script(web, plan):
    page = _page(web, plan)
    picks = re.findall(r'<input type="radio" name="studio" id="studio-(\w+)"[^>]*?(checked)?>', page)
    assert [key for key, _on in picks] == list(PARTS)
    assert [on for _key, on in picks] == ["checked", "", "", ""]
    for part in PARTS:
        assert f'<label for="studio-{part}">' in page
        # The choice is before what it shows, in the same box: a style sheet is all it takes.
        assert page.index(f'id="studio-{part}"') < page.index(f'<section class="studio-part is-{part}"')
        assert re.search(rf"#studio-{part}:checked ~ \.is-{part}\b", STYLE), part
    assert re.search(r"\.studio-part \{ display: none; \}", STYLE)


def test_everything_the_sheets_before_it_held_is_in_the_studio(web, plan):
    page = _page(web, plan)
    path, stuff, spark, place = (_part(page, p) for p in PARTS)
    assert "Sheet 4" in path and path.count('class="aim-row') == 2 and 'name="step"' in path
    assert "Your garden" in path and "Stop without saving" in path and "Started at" in path
    assert "Flashcards" in stuff and "All of Algebra 3" in stuff
    assert "Ask your own AI" in spark and "data-chat-log" in spark and "data-chat-bar" in spark
    assert place.count('name="scene"') == len(focusplaces.SCENES) and 'id="sound-volume"' in place
    for name in ("sound", "bell", "motion", "glass"):
        assert f'name="{name}"' in place, name
    assert 'id="focus-full"' in place and "Where the recordings come from" in place


def test_each_door_opens_the_studio_on_its_own_part(web, plan):
    page = _page(web, plan)
    doors = re.findall(r'popovertarget="live-studio" data-studio="(\w*)"', page)
    assert doors == ["place", "path", ""]  # the place under the clock, the step to do, the dock's key
    assert set(doors) - {""} <= set(PARTS)


def test_the_dock_says_the_step_to_do_and_how_far_the_steps_are(web, plan):
    page = _page(web, plan)
    dock = page[page.index('id="live-step"') : page.index('class="live-keys"')]
    assert "<span>Read the two definitions</span><small>1 of 2</small>" in dock
    assert len(re.findall(r"<i[ >]", dock)) == 2 and 'class="is-now"' in dock and "is-done" not in dock
    web.post(f"/p/{plan.token}/focus/step/0", data={"done": "1"})
    page = _page(web, plan)
    dock = page[page.index('id="live-step"') : page.index('class="live-keys"')]
    assert "<span>Exercises 1 to 4</span><small>2 of 2</small>" in dock
    assert dock.index('class="is-done"') < dock.index('class="is-now"')
    assert '<span id="live-aim">Sheet 4</span>' in page  # what for, under the course's name


# -- where, and what is heard there -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("scene", "sound", "heard"),
    [
        ("sea", "", ""),  # the place's name says it already
        ("library", "", "Brown noise"),
        ("sea", "lofi", "Lo-fi"),
        ("library", "off", "Silence"),
    ],
)
def test_what_is_heard_is_said_beside_the_place(plan, scene, sound, heard):
    assert service.focus_scene(service.set_focus_scene(plan, scene=scene, sound=sound))["heard"] == heard


def test_the_app_s_motion_and_glass_change_from_a_session_too(web, plan, tmp_path):
    for name, value in (("motion", "reduce"), ("glass", "solid")):
        answer = web.post(f"/p/{plan.token}/focus/scene", data={name: value}, follow_redirects=False)
        assert answer.status_code == 303
    kept = service.load_subscription(tmp_path, plan.token)
    assert (service.motion_of(kept), service.glass_of(kept)) == ("reduce", "solid")
    assert kept.options["focus"]["scene"] == plan.options["focus"].get("scene", "sea")
    page = _page(web, plan)
    assert 'data-motion="reduce" data-glass="solid"' in page
    assert web.post(f"/p/{plan.token}/focus/scene", data={"glass": "rose"}).status_code == 400


# -- its colours ------------------------------------------------------------------------------------


def _luminance(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(one: str, other: str) -> float:
    a, b = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_each_place_lends_two_colours_that_can_be_read_on_each_other():
    found = dict(
        (key, (hue, deep))
        for key, hue, deep in re.findall(
            r'\[data-scene="(\w+)"\] \{ --place-hue: (#\w{6}); --place-deep: (#\w{6}); \}', STYLE
        )
    )
    assert set(found) == set(focusplaces.BY_KEY) and len(set(found.values())) == len(found)
    for key, (hue, deep) in found.items():
        assert _contrast("#ffffff", deep) > 10, key  # every word on the glass, once it is opaque
        assert _contrast(hue, deep) > 7, key  # what is done, the clock in the Studio
    act = re.search(r"--place-act: (#\w{6});", STYLE)
    assert act and _contrast("#ffffff", act[1]) >= 4.5  # what is pressed


def test_a_place_chosen_brings_its_colours_and_the_small_window_has_them(web, plan):
    page = _page(web, plan)
    assert re.search(r'<main class="live" data-scene="sea"', page)
    assert '<main class="float" data-scene="sea"' in page
    assert "section.dataset.scene = target.value" in SCRIPT
    small = (ROOT / "src/cps/web/static/float.js").read_text(encoding="utf-8")
    assert "root.dataset.scene = scene()" in small


def test_the_blur_goes_where_the_glass_is_turned_off():
    """The whole of a session is over a picture that moves: a device that cannot keep up gets flat panes."""
    flat = re.search(r':root\[data-glass="solid"\] \{ (--place-veil: [^}]*)\}', STYLE)
    assert flat and re.findall(r"(--place-[\w-]+): 100%", flat[1]) == [
        "--place-veil",
        "--place-veil-small",
        "--place-veil-sheet",
    ]
    off = ':root[data-glass="solid"] :is(*, *::before, *::after) { -webkit-backdrop-filter: none !important'
    assert off in STYLE
    # The app's own sheets become their card's colour there, which over a place is a veil: the panel's own is
    # said at least as strongly, and after it.
    theirs = STYLE.index(':root[data-glass="solid"] body[data-sky] :is(.card')
    assert (
        STYLE.index(":root body[data-sky] .live-sheet.sheet[popover] { background: var(--place-sheet); }")
        > theirs
    )


def test_only_the_dock_and_what_comes_over_it_blur_the_place():
    """Each blurred pane is drawn again at every step of the place under it: the small ones have none."""
    blurred = re.findall(r"^([^\n{}]*)\{[^{}]*backdrop-filter: var\(--place-blur\)", STYLE, re.M)
    assert [s.strip() for s in blurred] == [
        ":is(.live-dock, .live-pane)",
        ".live-sheet[popover], body[data-sky] .live-sheet[popover]",
    ]


# -- Spark ------------------------------------------------------------------------------------------


def test_spark_is_offered_the_step_and_told_nothing_of_it(plan, tmp_path):
    """What the student wrote of their session leaves only in a message of theirs (D383, D416)."""
    path = f"/p/{plan.token}/focus"
    hello = service.spark_hello(tmp_path, plan, path, {}, CLOCK)
    assert hello["words"] == "I am here while you study Algebra 3. Stuck on something?"
    assert hello["chips"][0] == "Help me with this: Read the two definitions"
    here = service.spark_here(tmp_path, plan, path, {})
    told = service._spark_context(tmp_path, plan, here, "Quiz me", CLOCK)["here"]
    assert told == {"page": "focus", "course": "Algebra 3"}
    done = service.tick_focus_step(service.tick_focus_step(plan, 0, True), 1, True)
    assert service.spark_hello(tmp_path, done, path, {}, CLOCK)["chips"][0] == "Help me with this: Sheet 4"


def test_spark_s_conversation_settles_where_the_page_has_it():
    """A session's page takes the place of the one before it without being opened: the script is there."""
    spark = (ROOT / "src/cps/web/static/spark.js").read_text(encoding="utf-8")
    assert "export function settle(place)" in spark and 'getElementById("spark-help")' not in spark
    assert "spark.settle(chatting)" in SCRIPT
    assert "chat.settle(sparkSheet)" in (ROOT / "src/cps/web/static/ui.js").read_text(encoding="utf-8")
