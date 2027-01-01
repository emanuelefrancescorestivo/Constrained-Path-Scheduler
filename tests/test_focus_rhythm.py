"""
Focus, the owner's picks (DECISIONS.md D178): the aim and its steps (1A, 1B), what staying earns
as a stem (2C), a 5-minute pause by itself after every 25 minutes of work (3A), and the
classmates studying too, each with a cheer (4C).

What must hold: with the rhythm, the clock stops during each pause and the minutes saved
are the work's; a pause comes after each 25 minutes, but never over the end of the length chosen
(AUDIT 244), and is never time away; going back early counts the pause as it lasted;
a page without its script shows the pause when it is due; without the rhythm nothing
changes. The aim is the diary's "What did you do?", its steps are added and ticked (five at
most), and the diary asks whether it was finished, its answer already given by the steps.
The stem's buds are the session's moments (D320), open once reached. A cheer reaches only a classmate who
is seen studying now, once a pair in ten minutes, and the one cheered sees who.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris


def _plan(root: Path, handle: str | None = None) -> service.Subscription:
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
    service.save_subscription(root, sub)
    if handle:
        form = {"handle": handle, "university": "Université Lyon 1", "old_enough": "1"}
        service.save_profile(root, sub.token, form)
    return service.load_subscription(root, sub.token)


def _beats(sub: service.Subscription, minutes: range) -> service.Subscription:
    for m in minutes:
        sub = service.focus_beat(sub, now=NOW + timedelta(minutes=m))
    return sub


def test_the_rhythm_pauses_by_itself_and_the_minutes_saved_are_the_works(tmp_path):
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=60, rhythm=True, now=NOW)
    working = _beats(sub, range(1, 27))
    view = service.focus_view(working, NOW + timedelta(minutes=26))
    assert view["pausing"] and view["pause_left"] == 240 and view["elapsed"] == 25 * 60
    assert view["round"] == 1 and view["rounds"] == 3
    # The phone put down for the pause: no heartbeat from 26 to 30, and no time away.
    back = service.focus_beat(working, now=NOW + timedelta(minutes=30))
    focus = back.options["focus"]
    assert focus["away"] == 0 and focus["interruptions"] == 0 and focus["rest"] == 300
    after = service.focus_view(back, NOW + timedelta(minutes=31))
    assert not after["pausing"] and after["round"] == 2 and after["elapsed"] == 26 * 60
    # Back a minute after the pause ended: that minute, less a heartbeat's, is away.
    late = service.focus_beat(working, now=NOW + timedelta(minutes=31)).options["focus"]
    assert late["away"] == 30 and late["interruptions"] == 1
    done = service.finish_focus(_beats(back, range(31, 41)), now=NOW + timedelta(minutes=40))
    assert done.options["focus_draft"]["minutes"] == 35 and done.options["focus_draft"]["rounds"] == 1
    # Back to work two minutes into the pause: the pause counts two minutes.
    early = service.resume_focus(_beats(sub, range(1, 28)), now=NOW + timedelta(minutes=27))
    assert early.options["focus"]["rest"] == 120 and not early.options["focus"]["pause_from"]
    finished = service.finish_focus(_beats(early, range(28, 41)), now=NOW + timedelta(minutes=40))
    assert finished.options["focus_draft"]["minutes"] == 38
    # Time away at work still counts, as before (D17): ten minutes off the page.
    gone = service.focus_beat(_beats(sub, range(1, 6)), now=NOW + timedelta(minutes=15))
    assert gone.options["focus"]["away"] == 570 and gone.options["focus"]["interruptions"] == 1


def test_a_pause_comes_at_25_minutes_however_many_heartbeats(tmp_path):
    """AUDIT 244: each heartbeat lost the fraction of its second, and a pause came 18 to 32 seconds early."""
    at = NOW + timedelta(milliseconds=900)
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=60, rhythm=True, now=at)
    while not sub.options["focus"]["pause_from"]:
        at += timedelta(seconds=30, milliseconds=70)
        sub = service.focus_beat(sub, now=at)
    focus = sub.options["focus"]
    worked = datetime.fromisoformat(focus["pause_from"]) - datetime.fromisoformat(focus["started"])
    assert worked == timedelta(minutes=25) and focus["rounds"] == 1
    assert service.focus_view(sub, at)["elapsed"] == 25 * 60  # the clock stands at 25:00, not before


def test_no_pause_covers_the_end_of_the_length_chosen(tmp_path):
    """AUDIT 244: 25 minutes, the first session's length, ended under a pause, before its last moment."""
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=25, rhythm=True, now=NOW)
    working = _beats(sub, range(1, 26))
    for running in (working, sub):  # with the page's heartbeats, and without
        end = service.focus_view(running, NOW + timedelta(minutes=25, seconds=10))
        assert not end["pausing"] and end["goal_reached"] and end["elapsed"] == 1510
        assert end["scene"]["seen"] == 3 and end["rounds"] == 0  # one round is nothing to count
    draft = service.finish_focus(working, now=NOW + timedelta(minutes=26)).options["focus_draft"]
    assert draft["minutes"] == 26 and draft["moments"] == 3 and draft["rounds"] == 1
    # Who stays has a pause after a round more, with no "Round 2 of 1" over it.
    later = service.focus_view(working, NOW + timedelta(minutes=51))
    assert later["pausing"] and later["pause_left"] == 240 and later["goal_reached"] and later["rounds"] == 0
    # The other lengths end inside a round: 45 minutes have one pause, and two rounds to count.
    longer = service.start_focus(_plan(tmp_path), "Algebra 3", goal=45, rhythm=True, now=NOW)
    assert service.focus_view(longer, NOW + timedelta(minutes=31))["round"] == 2
    assert service.focus_view(longer, NOW + timedelta(minutes=49))["rounds"] == 2
    # The apps kept away wait as long: the length, the pauses within it, a quarter of an hour more.
    for running, minutes in ((sub, 25 + 15), (longer, 45 + 5 + 15)):
        until = datetime.fromisoformat(service.focus_until(running, NOW))
        assert until == NOW + timedelta(minutes=minutes)


def test_without_a_script_or_without_the_rhythm(tmp_path):
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=45, rhythm=True, now=NOW)
    # No heartbeat at all (a page without its script): the pause is shown when it is due.
    assert service.focus_view(sub, NOW + timedelta(minutes=27))["pausing"]
    assert not service.focus_view(sub, NOW + timedelta(minutes=31))["pausing"]
    assert service.finish_focus(sub, now=NOW + timedelta(minutes=40)).options["focus_draft"]["minutes"] == 35
    # Without the rhythm, nothing pauses: forty minutes are forty.
    plain = service.start_focus(_plan(tmp_path), "Algebra 3", goal=45, now=NOW)
    assert not service.focus_view(plain, NOW + timedelta(minutes=27))["pausing"]
    assert (
        service.finish_focus(plain, now=NOW + timedelta(minutes=40)).options["focus_draft"]["minutes"] == 40
    )


def test_the_aim_its_steps_and_whether_it_was_finished_reach_the_diary(tmp_path):
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=25, aim="  the   exercises 3–5 ", now=NOW)
    assert sub.options["focus"]["aim"] == "the exercises 3–5"
    for step in ("Exercise 3", "Exercise 4", "Exercise 5"):
        sub = service.add_focus_step(sub, step)
    with pytest.raises(service.InvalidInput):
        service.add_focus_step(sub, "   ")
    sub = service.tick_focus_step(service.tick_focus_step(sub, 0, True), 1, True)
    with pytest.raises(service.InvalidInput):
        service.tick_focus_step(sub, 7, True)
    full = sub
    for extra in ("a", "b"):
        full = service.add_focus_step(full, extra)
    with pytest.raises(service.InvalidInput, match="at most 5"):
        service.add_focus_step(full, "c")
    view = service.focus_view(sub, NOW + timedelta(minutes=10))
    assert view["aim"] == "the exercises 3–5" and view["steps_done"] == 2 and len(view["steps"]) == 3
    draft = service.finish_focus(sub, now=NOW + timedelta(minutes=26)).options["focus_draft"]
    assert draft["title"] == "the exercises 3–5" and draft["finished"] == "partly"
    assert service._finished_guess([{"done": True}]) == "yes" and service._finished_guess([]) == ""


def test_the_stem_opens_a_bud_at_each_moment(tmp_path):
    sub = service.start_focus(_plan(tmp_path), "Algebra 3", goal=25, now=NOW)
    stem = service.focus_view(sub, NOW + timedelta(minutes=17))["stem"]
    assert [(b["at"], b["open"], b["last"]) for b in stem["buds"]] == [
        (500, True, False),
        (1000, True, False),
        (1500, False, True),
    ]
    assert stem["percent"] == 68 and stem["horizon"] == 1500
    long = service.focus_view(service.start_focus(sub, "Algebra 3", goal=90, now=NOW), NOW)["stem"]
    assert [b["at"] for b in long["buds"]] == [1800, 3600, 5400]
    free = service.focus_view(service.start_focus(sub, "Algebra 3", now=NOW), NOW)["stem"]
    assert [b["at"] for b in free["buds"]] == [1200, 2400, 3600]  # no length: an hour's


def test_a_cheer_reaches_a_classmate_studying_now_once_in_ten_minutes(tmp_path):
    ada, ben, cam = _plan(tmp_path, "ada"), _plan(tmp_path, "ben"), _plan(tmp_path, "cam")
    service.follow(tmp_path, ben.token, "ada")
    service.answer_follow(tmp_path, ada.token, "ben", accept=True)
    with pytest.raises(service.InvalidInput, match="not studying now"):
        service.cheer_classmate(tmp_path, ben, "ada", NOW)  # not studying yet
    service.set_studying_now(tmp_path, ada.token, True)
    ada = service.update_subscription(
        tmp_path, ada.token, lambda s: service.start_focus(s, "Algebra 3", goal=45, now=NOW)
    )
    service.sync_presence(tmp_path, ada, NOW)
    assert service.cheer_classmate(tmp_path, ben, "@ada", NOW + timedelta(minutes=5))
    assert not service.cheer_classmate(tmp_path, ben, "ada", NOW + timedelta(minutes=9))  # too soon
    with pytest.raises(service.InvalidInput):
        service.cheer_classmate(tmp_path, cam, "ada", NOW)  # cam does not follow her
    assert [p["handle"] for p in service.cheers_view(tmp_path, ada)] == ["ben"]

    clock = [NOW + timedelta(minutes=12)]
    config = Config(store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{ada.token}/focus").text)
        assert "@ben is cheering you on." in page and 'data-cheers="ben"' in page
        assert web.post(f"/p/{ada.token}/focus/beat").json()["cheers"] == ["ben"]
        sent = web.post(f"/p/{ben.token}/cheer", data={"handle": "ada"}, follow_redirects=False)
        assert sent.status_code == 303 and sent.headers["location"] == f"/p/{ben.token}/focus?cheered=ada"
        refused = web.post(f"/p/{cam.token}/cheer", data={"handle": "ada"})
        assert refused.status_code == 400


def test_the_pages_start_with_an_aim_and_the_rhythm_and_show_the_pause(tmp_path):
    sub = _plan(tmp_path)
    clock = [NOW]
    config = Config(store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        start = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert 'name="rhythm" value="25" checked' in start
        # The aim is asked before the timer now (D377), unless the student starts at once.
        assert 'name="ritual" value="ask" checked' in start and 'name="aim"' not in start
        form = {"course": "Algebra 3", "goal": "60", "aim": "chapter 4", "rhythm": "1", "rhythm_set": "1"}
        web.post(f"/p/{sub.token}/focus/start", data=form)
        web.post(f"/p/{sub.token}/focus/begin", data={"aim": "chapter 4"})
        web.post(f"/p/{sub.token}/focus/step", data={"step": "Read 4.1"})
        web.post(f"/p/{sub.token}/focus/step/0", data={"done": "1"})
        clock[0] = NOW + timedelta(minutes=10)
        running = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert "chapter 4" in running and "1 of 1" in running and 'class="aim-step is-done"' in running
        assert '<main class="live"' in running and 'id="focus-pause" hidden' in running
        # D179: the stem is the vine round the clock now, its first flower at a third of the hour.
        assert 'class="vine-bud is-open' not in running and "In 10 min a sail goes by" in running
        assert 'id="focus-timer" aria-live="off">10:00<' in running
        clock[0] = NOW + timedelta(minutes=27)
        pausing = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert '<main class="live is-pausing"' in pausing and 'id="focus-pause">' in pausing
        assert "Round 1 of 3" in pausing and "3:00" in pausing
        # AUDIT 244: the page stays open from the first round to the last, so each heartbeat says which it is.
        beat = web.post(f"/p/{sub.token}/focus/beat").json()
        assert (beat["round"], beat["rounds"], beat["begun"], beat["more"]) == (1, 3, 1500, 0)
        assert 'data-words=" · Round {n} of {total}"' in pausing
        assert 'data-done="Your length is reached: a pause, or finish here">Pause</p>' in pausing
        resumed = web.post(f"/p/{sub.token}/focus/resume", follow_redirects=False)
        assert resumed.status_code == 303
        clock[0] = NOW + timedelta(minutes=40)
        web.post(f"/p/{sub.token}/focus/finish")
        log = unescape(web.get(f"/p/{sub.token}/log").text)
        assert "<p>chapter 4</p>" in log and "Did you finish it?" in log and 'value="chapter 4"' in log
        # One tap where the end is celebrated (D377), the ticked steps' guess already pressed.
        assert re.search(r'value="yes" class="btn btn-sm btn-primary" aria-pressed="true"', log)
        assert "1 of 1 step ticked" in log
        saved = web.post(
            f"/p/{sub.token}/log",
            data={
                "course": "Algebra 3",
                "title": "chapter 4",
                "effort": "5",
                "progress": "4",
                "finished": "partly",
                "minutes": "38",
                "visibility": "me",
            },
            follow_redirects=False,
        )
        assert saved.status_code == 303
    post = service.social.posts_of(service._store(tmp_path), sub.token, "session")[0]
    assert post.data["aim"] == "chapter 4" and post.data["finished"] == "partly"
    assert post.data["steps"] == [{"text": "Read 4.1", "done": True}]


def test_the_weeks_garden_has_a_plant_a_day(tmp_path):
    """The owner's 2B: from Monday a plant a day, the day's best session kept; today's also
    the running session's, a sprout until its length is reached."""
    sub = _plan(tmp_path)  # NOW is a Tuesday

    def log(day: str, minutes: int, goal: int, *, timed: bool = True) -> None:
        data = {
            "course": "Algebra 3",
            "effort": 5,
            "progress": 3,
            "minutes": minutes,
            "goal": goal,
            "timed": timed,
        }
        service.social.create_post(
            service._store(tmp_path), sub.token, "session", day=day, visibility="me", data=data, now=NOW
        )

    log("2026-09-28", 50, 45)  # Monday: its length reached
    log("2026-09-28", 10, 45)  # a short one the same day does not undo it
    log("2026-09-27", 60, 45)  # last week
    log("2026-09-29", 10, 45)  # today: stopped before half
    log("2026-09-29", 90, 45, timed=False)  # typed by hand: not the timer's
    garden = service.focus_garden(tmp_path, sub, NOW)
    assert [d["state"] for d in garden["days"]] == ["bloom", "wilt"] + ["seed"] * 5
    assert garden["flowers"] == 1 and garden["days"][0]["colour"] == "c0"
    assert garden["days"][1]["today"] and garden["days"][1]["label"] == "today" and garden["days"][6]["ahead"]
    running = service.start_focus(sub, "Algebra 3", goal=25, now=NOW)
    growing = service.focus_garden(
        tmp_path, sub, NOW, service.focus_view(running, NOW + timedelta(minutes=10))
    )
    assert growing["days"][1]["state"] == "sprout"
    reached = service.focus_garden(
        tmp_path, sub, NOW, service.focus_view(running, NOW + timedelta(minutes=30))
    )
    assert reached["days"][1]["state"] == "bloom" and reached["flowers"] == 2

    service.save_subscription(tmp_path, running)
    clock = [NOW + timedelta(minutes=5)]
    config = Config(store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/focus").text)
    assert '<ol class="garden-week">' in page and "c0 is-bloom" in page and "Monday: in flower" in page


def test_nothing_on_the_running_page_slides_over_its_neighbour():
    """AUDIT 118: a line with a negative margin from an earlier layout slid under the card above it.
    The line and the card are gone since D320; what replaced them has no negative margin up or down."""
    css = (Path(__file__).resolve().parent.parent / "src/cps/web/static/style.css").read_text(
        encoding="utf-8"
    )
    rules = re.findall(r"^\s*(\.live[^{]*)\{([^}]*)\}", css, re.M)
    assert len(rules) > 30
    assert not [s for s, body in rules if re.search(r"margin(?:-top|-bottom)?:[^;]*(?<![\w)])-\d", body)]


def test_a_mistyped_step_is_put_right_not_ticked(tmp_path):
    """D273 (the owner: "i mistyped something and id like to change it but instead i get it done by
    clicking on it"): the box ticks, the words are a field; emptied, the step stays as it was."""
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        web.post(
            f"/p/{sub.token}/focus/start", data={"course": "Algebra 3", "goal": "60", "aim": "chapter 4"}
        )
        web.post(f"/p/{sub.token}/focus/step", data={"step": "Read 4.1"})
        web.post(f"/p/{sub.token}/focus/step", data={"step": "Raed 4.2"})
        web.post(f"/p/{sub.token}/focus/step/0", data={"done": "1"})
        web.post(f"/p/{sub.token}/focus/step/1", data={"text": "  Read   4.2 "})
        web.post(f"/p/{sub.token}/focus/step/1", data={"text": "   "})
        steps = service.load_subscription(tmp_path, sub.token).options["focus"]["steps"]
        assert steps == [{"text": "Read 4.1", "done": True}, {"text": "Read 4.2", "done": False}]
        assert web.post(f"/p/{sub.token}/focus/step/7", data={"text": "x"}).status_code == 400
        running = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert "1 of 2" in running and 'aria-label="Done: Read 4.1"' in running
        assert 'name="text" value="Read 4.2"' in running and 'class="aim-edit" data-autosave' in running
