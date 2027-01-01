"""
Seven places to study in (DECISIONS.md D320; the owner's yes to the prototype, 2026-12-24).

What must hold: each place has its picture, its sound and three moments, one at each third of
the length chosen, whatever the length; the page says the next one and when; the place, its
music and whether it is heard are the student's last choice, and the sound chosen before the
places keeps its meaning; the session's post keeps the place and the moments seen, and never
more than the timer saw; the album counts them; every place is open to everyone from the first
session, the rings alone are earned; the day's goal is what the plan holds today.
"""

from __future__ import annotations

import gzip
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import focusplaces, service, social
from cps.store import Store
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
EXAMPLES = ROOT / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def plan(tmp_path):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(tmp_path, sub)
    return service.load_subscription(tmp_path, sub.token)


@pytest.fixture
def web(tmp_path, clock):
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as client:
        yield client


def _again(tmp_path, sub):
    return service.load_subscription(tmp_path, sub.token)


# -- the places --------------------------------------------------------------------------


def test_each_place_has_its_pictures_its_sound_and_three_moments():
    sounds = {key for key, _name, _icon in service.FOCUS_SOUNDS}
    script = (STATIC / "places.js").read_text(encoding="utf-8")
    for scene in focusplaces.SCENES:
        assert scene.sound in sounds and len(set(scene.moments)) == focusplaces.MOMENTS
        assert re.search(rf"\b{scene.key}(\(w, h\)|: )", script), scene.key
        assert (STATIC / "places" / f"{scene.key}.webp").is_file()
        for seen in range(focusplaces.MOMENTS + 1):
            assert (STATIC / focusplaces.picture(scene.key, seen)).is_file()
    assert set(focusplaces.MUSIC) - {""} <= sounds
    assert set(focusplaces.WAS_SOUND) | (set(focusplaces.MUSIC) - {""}) == sounds  # none is lost


@pytest.mark.parametrize("goal", [0, *service.FOCUS_GOALS])
def test_a_moment_comes_at_each_third_of_the_length_whatever_it_is(goal):
    length = (goal or 60) * 60
    first, second, last = focusplaces.moments_at(goal)
    assert last == length and first == pytest.approx(length / 3, abs=1)
    assert second == pytest.approx(2 * length / 3, abs=1)
    assert [focusplaces.moments_seen(goal, s) for s in (0, first - 1, first, second, last, 10 * last)] == [
        0,
        0,
        1,
        2,
        3,
        3,
    ]


# -- the choice --------------------------------------------------------------------------


def test_the_last_choice_is_kept_and_an_unknown_one_refused(plan):
    first = service.focus_scene(plan)
    assert (first["key"], first["music"], first["on"], first["volume"]) == ("sea", "", True, 50)
    assert [p["key"] for p in first["places"]] == [s.key for s in focusplaces.SCENES]
    kept = service.set_focus_scene(plan, scene="cafe", sound="jazz", volume="35")
    now = service.focus_scene(kept)
    assert (now["key"], now["sound"], now["music"], now["volume"]) == ("cafe", "jazz", "jazz", 35)
    # Only what is said changes; silence keeps the music for when it is heard again.
    again = service.focus_scene(service.set_focus_scene(kept, scene="rain", sound="off"))
    assert (again["key"], again["sound"], again["music"], again["volume"]) == ("rain", "off", "jazz", 35)
    assert not again["on"] and [m["key"] for m in again["musics"]] == [*focusplaces.MUSIC, "off"]
    assert service.focus_scene(service.set_focus_scene(kept, volume=140))["volume"] == 100
    for wrong in ({"scene": "beach"}, {"sound": "techno"}, {"volume": "loud"}):
        with pytest.raises(service.InvalidInput):
            service.set_focus_scene(plan, **wrong)
    odd = service.replace(plan, options={**plan.options, "focus_scene": {"scene": "x", "volume": "y"}})
    assert service.focus_scene(odd)["key"] == "sea" and service.focus_scene(odd)["volume"] == 50


@pytest.mark.parametrize(
    ("was", "scene", "music"),
    [
        ({"key": "rain", "volume": 20}, "rain", ""),
        ({"key": "nature", "volume": 20}, "forest", ""),
        ({"key": "fireplace", "volume": 20}, "fire", ""),
        ({"key": "lofi", "volume": 20}, "sea", "lofi"),
        ({"key": "binaural", "volume": 20}, "sea", "binaural"),
    ],
)
def test_a_sound_chosen_before_the_places_keeps_its_meaning(plan, was, scene, music):
    old = service.replace(plan, options={**plan.options, "focus_sound": was})
    now = service.focus_scene(old)
    assert (now["key"], now["music"], now["on"], now["volume"]) == (scene, music, True, 20)


# -- a session in a place ------------------------------------------------------------------


def test_a_session_says_its_next_moment_and_keeps_those_it_saw(tmp_path, plan):
    sub = service.set_focus_scene(plan, scene="forest")
    sub = service.start_focus(sub, "Algebra 3", goal=45, now=NOW)
    view = service.focus_view(sub, NOW + timedelta(minutes=13))
    assert view["scene"]["key"] == "forest" and view["scene"]["seen"] == 0
    assert view["scene"]["say"] == "In 2 min birds fly by"
    assert [b["at"] for b in view["stem"]["buds"]] == [15 * 60, 30 * 60, 45 * 60]
    assert service.focus_view(sub, NOW + timedelta(minutes=15, seconds=5))["scene"]["say"] == (
        "Here it is: birds fly by"
    )
    later = service.focus_view(sub, NOW + timedelta(minutes=17))["scene"]
    assert later["say"] == "In 13 min a deer looks out"
    done = service.focus_view(sub, NOW + timedelta(minutes=50))["scene"]
    assert done["seen"] == 3 and done["say"] == "45 min done: finish whenever you like"
    # The place is changed while the timer runs, for this session and the next.
    sub = service.set_focus_scene(sub, scene="stars")
    assert service.focus_view(sub, NOW + timedelta(minutes=31))["scene"]["key"] == "stars"
    sub = service.finish_focus(sub, now=NOW + timedelta(minutes=31))
    draft = sub.options["focus_draft"]
    assert (draft["scene"], draft["moments"]) == ("stars", 2)
    sub = service.keep_finished_session(tmp_path, sub, NOW + timedelta(minutes=31))
    post = social.posts_of(Store(tmp_path), sub.token, "session")[0]
    assert (post.data["scene"], post.data["moments"]) == ("stars", 2)
    done = service.session_done_view(tmp_path, sub, NOW + timedelta(minutes=31))
    card = done["postcard"]
    assert card["words"] == "31 minutes of Algebra 3, under the stars" and card["seen"] == 2
    assert card["picture"] == "places/stars-2.webp"


def test_minutes_changed_by_hand_never_add_a_moment(tmp_path, plan):
    sub = service.set_focus_scene(plan, scene="rain")
    sub = service.start_focus(sub, "Algebra 3", goal=45, now=NOW)
    end = NOW + timedelta(minutes=31)
    sub = service.keep_finished_session(tmp_path, service.finish_focus(sub, now=end), end)
    longer, post = service.log_session(tmp_path, sub, {"minutes": "45"}, now=end)
    assert (post.data["scene"], post.data["moments"]) == ("rain", 2) and not post.data["timed"]
    sub = service.start_focus(longer, "Algebra 3", goal=45, now=NOW)
    sub = service.keep_finished_session(tmp_path, service.finish_focus(sub, now=end), end)
    _shorter, post = service.log_session(tmp_path, sub, {"minutes": "16"}, now=end)
    assert post.data["moments"] == 1  # the timer was left on: what 16 minutes see


def test_a_post_shows_what_was_seen_and_an_older_one_its_rewards(tmp_path, plan):
    zone = service.ZoneInfo("Europe/Paris")
    base = {"course": "Algebra 3", "effort": 5, "progress": 3, "minutes": 95, "timed": True, "checked": True}
    where = Store(tmp_path)

    def card(**data):
        post = social.create_post(
            where, plan.token, "session", day="2026-09-29", visibility="me", data={**base, **data}, now=NOW
        )
        return service.post_card(post, viewer=plan.token, now=NOW, zone=zone)

    old = card(goal=90)
    assert old["rewards"] == 3 and "postcard" not in old
    new = card(goal=90, scene="fire", moments=3)
    assert new["postcard"]["key"] == "fire" and new["postcard"]["words"] == "1 h 35 of Algebra 3, by the fire"
    assert [r["label"] for r in new["reward_list"]] == [
        "The fire catches",
        "The cat arrives",
        "It snows outside",
    ]
    assert new["rewards"] == 3 and new["reward_list"][-1]["at"] == "1 h 30"
    # What a post cannot say is not kept.
    odd = card(scene="beach", moments=9)
    assert "scene" not in odd and "postcard" not in odd
    assert card(scene="sea", moments=9)["postcard"]["seen"] == 3


def test_the_album_counts_each_place_once_at_its_best(tmp_path, plan):
    where = Store(tmp_path)
    for scene, moments, minutes in (("sea", 1, 25), ("sea", 3, 45), ("sea", 0, 10), ("cafe", 2, 60)):
        social.create_post(
            where,
            plan.token,
            "session",
            day="2026-09-28",
            visibility="me",
            data={
                "course": "Algebra 3",
                "effort": 5,
                "progress": 3,
                "minutes": minutes,
                "timed": True,
                "checked": True,
                "scene": scene,
                "moments": moments,
            },
            now=NOW,
        )
    album = service.rewards_view(tmp_path, plan, NOW)["album"]
    assert (album["seen"], album["of"]) == (5, 21)
    sea = album["places"][0]
    assert (sea["seen"], sea["sessions"], sea["time"]) == (3, 3, "1 h 20")
    assert sea["picture"] == "places/sea-3.webp" and all(m["seen"] for m in sea["moments"])
    rain = album["places"][1]
    assert (rain["seen"], rain["sessions"]) == (0, 0) and not any(m["seen"] for m in rain["moments"])


def test_every_place_is_open_from_the_first_session_and_rings_are_earned(tmp_path, plan):
    view = service.rewards_view(tmp_path, plan, NOW)
    assert "backdrops" not in view and view["rings"][1]["needs"] == 5
    with pytest.raises(service.InvalidInput):
        service.choose_look(tmp_path, plan, "backdrop", "dawn", NOW)
    assert service.focus_look(plan) == {"ring": "vine"}


def test_the_days_goal_is_what_the_plan_holds_today(tmp_path, plan):
    today = [
        s
        for s in service.progress_sessions(plan)
        if s.start.date() == NOW.astimezone(service.ZoneInfo("Europe/Paris")).date()
    ]
    day = service.focus_day(tmp_path, plan, NOW)
    assert day["planned"] == sum(s.minutes for s in today)
    assert day["planned_words"] == (service.duration_words(day["planned"]) if day["planned"] else "")


# -- the pages -----------------------------------------------------------------------------


def test_the_start_page_shows_the_places_and_starts_in_the_one_chosen(web, plan, tmp_path):
    answer = web.get(f"/p/{plan.token}/focus")
    page = unescape(answer.text)
    assert page.count('name="scene" value="') == len(focusplaces.SCENES)
    assert 'name="scene" value="sea" checked' in page and 'name="sound" value="" checked' in page
    assert "media-src blob:" in answer.headers["content-security-policy"]  # the sound starts at the tap
    assert "What you earn by staying" not in page
    web.post(
        f"/p/{plan.token}/focus/start",
        data={
            "course_pick": "Algebra 3",
            "goal": "25",
            "scene": "library",
            "sound": "off",
        },
    )
    sub = _again(tmp_path, plan)
    assert sub.options["focus"]["scene"] == "library"
    assert service.focus_scene(sub)["sound"] == "off"  # silence: nothing is heard at the tap


def test_the_running_page_is_the_place_with_its_dock(web, plan, clock, tmp_path):
    service.save_subscription(tmp_path, service.set_focus_scene(plan, scene="rain"))
    web.post(f"/p/{plan.token}/focus/start", data={"course": "Algebra 3", "goal": "25"})
    clock[0] = NOW + timedelta(minutes=5)
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    assert '<body class=" is-live"' in page and 'class="tabbar"' not in page and 'class="topbar"' not in page
    assert 'data-scene="rain"' in page and "<canvas" in page and "places/rain-0.webp" in page
    assert f'content="{focusplaces.BY_KEY["rain"].top}"' in page  # the phone's own bar
    assert "In 4 min the rain eases" in page
    for key in ("Studio", "Finish"):  # D416: three keys, the pause in the middle
        assert f"<span>{key}</span>" in page, key
    assert '<span class="visually-hidden">Pause</span>' in page
    assert 'data-studio="place"><b id="live-place">Rain</b>' in page  # where, under the clock
    # The place changed from the Studio, with or without the script.
    answer = web.post(f"/p/{plan.token}/focus/scene", data={"scene": "fire"}, follow_redirects=False)
    assert answer.status_code == 303
    assert _again(tmp_path, plan).options["focus"]["scene"] == "fire"
    assert web.post(f"/p/{plan.token}/focus/scene", data={"scene": "beach"}).status_code == 400


def test_the_end_shows_the_postcard_and_the_diary_keeps_it(web, plan, clock, tmp_path):
    web.post(f"/p/{plan.token}/focus/start", data={"course": "Algebra 3", "goal": "25", "scene": "cafe"})
    clock[0] = NOW + timedelta(minutes=26)
    web.post(f"/p/{plan.token}/focus/finish")
    page = unescape(web.get(f"/p/{plan.token}/log").text)
    assert "26 minutes of Algebra 3, at the café" in page and "places/cafe-3.webp" in page  # AUDIT 244
    assert "Send the postcard" in page and "3 of 3" in page
    diary = unescape(web.get(f"/p/{plan.token}/you/activities").text)
    assert "places/cafe-3.webp" in diary
    album = unescape(web.get(f"/p/{plan.token}/rewards").text)
    assert "3 of 21" in album and "Focus backdrops" not in album


# -- what the page's scripts must keep to --------------------------------------------------


def test_the_places_are_light_to_send():
    # DECISIONS.md D320 says 14 KB; the pictures are asked for one or a few at a time.
    assert len(gzip.compress((STATIC / "places.js").read_bytes(), 9)) < 14_600
    pictures = list((STATIC / "places").glob("*.webp"))
    assert len(pictures) == 5 * len(focusplaces.SCENES)
    assert max(p.stat().st_size for p in pictures) < 25_000


def test_no_form_of_a_running_session_opens_its_page_again():
    """AUDIT 240: each did, and the sound stopped there; on a phone it starts only from another tap."""
    templates = ROOT / "src/cps/web/templates"
    page = "".join((templates / f"{name}.html").read_text(encoding="utf-8") for name in ("_live", "_studio"))
    forms = re.findall(r"<form [^>]*>", page)
    assert len(forms) > 12
    leaving = [f for f in forms if not re.search("data-(async|autosave|does)", f)]
    # Those the page's own script sends (the place, Finish; `data-does`, a pause and back), and the one that
    # ends it all.
    for form in leaving:
        assert "data-finish" in form or re.search(r'id="place-form"|/focus/cancel"', form), form
    script = (STATIC / "focus.js").read_text(encoding="utf-8")
    assert 'querySelectorAll("form[data-does]")' in script and 'redirect: "manual"' in script


def test_the_sound_starts_in_the_tap_and_the_page_never_changes():
    """A phone plays a sound only from a tap, and stops it when its page is left."""
    script = (STATIC / "focusstart.js").read_text(encoding="utf-8")
    tap = script[script.index('addEventListener("submit"') :]
    assert tap.index("hear(mix(") < tap.index("await ")  # before anything is waited for
    assert "document.body.replaceChildren" in tap and "location" not in tap


def test_a_message_is_seen_over_an_open_sheet_and_above_a_keyboard():
    """AUDIT 242: a sheet is in the browser's top layer, and the messages stayed under it."""
    script = (STATIC / "ui.js").read_text(encoding="utf-8")
    made = script[script.index("export function toast(") : script.index("function leave(")]
    assert made.index("document.body.append(node)") < made.index("node.showPopover()")  # on the page first
    assert 'node.popover = "manual"' in made  # an "auto" one would close the sheet under it
    assert "visualViewport" in made
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    rule = re.search(r"\n\.toast \{(.*?)\}", css, re.S)
    assert rule and "inset: auto auto 28px 50%" in rule[1] and "margin: 0; border: 0" in rule[1]


def test_a_running_session_says_what_no_network_means_for_it():
    """The line at the top of the other pages would push the clock and the keys off the screen."""
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".is-live > .offline-banner { display: none; }" in css
    script = (STATIC / "focus.js").read_text(encoding="utf-8")
    assert 't("You are offline: the clock goes on, and Finish waits for the network.")' in script
