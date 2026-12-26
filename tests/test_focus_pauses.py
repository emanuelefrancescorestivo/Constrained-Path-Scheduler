"""
The pauses of a focus session (DECISIONS.md D323; the owner's yes to the plan of Focus, 2026-12-24):
one when the student wants it, a rhythm to choose, ten minutes more at the end, a bell, one way to rest
at a time, and what to do instead of reaching for the phone.

What must hold: the clock worked out from what was written is the one a second at a time would give,
whatever was tapped and whenever it is looked at; a pause asked for stops it, and the stretch after it is
whole; no pause comes that is longer than what is left to do, nor in the ten minutes more; a session from
before goes on as it was; the notification comes once, only for who is not on the page, never late and
never when the bell is off; a line on the student's own lengths only once there is enough to say it; every
way to rest names its study.
"""

from __future__ import annotations

import random
import re
from datetime import UTC, datetime, timedelta
from html import unescape
from itertools import product
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import focusrhythm, service, shield, tips
from cps.store import Store
from cps.web import Config, create_app
from tests.test_news import _phone
from tests.test_nudges import Phone

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris


def _after(minutes: float) -> datetime:
    return NOW + timedelta(seconds=round(60 * minutes))


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def plan(tmp_path):
    sub = service.start_subscription(
        tz="Europe/Paris", ics=(ROOT / "examples/sample-semester.ics").read_bytes(), now=NOW
    )
    service.save_subscription(tmp_path, sub)
    return sub


@pytest.fixture
def web(tmp_path, clock):
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    return TestClient(create_app(config))


def _change(root, sub, change):
    return service.update_subscription(root, sub.token, change)


def _started(root, sub, at=NOW, **how):
    return _change(root, sub, lambda s: service.start_focus(s, "Algebra 3", now=at, **how))


# -- the clock ---------------------------------------------------------------------------------


def _by_the_second(goal: int, rhythm: int, taps: dict[int, list[str]], upto: int) -> list[tuple[int, ...]]:
    """The same rules, one second after another: at each second, the work done, the stretches done, where
    this one began, the seconds of pause so far and those left of the pause under way."""
    work, pause, length = rhythm * 60, 60 * focusrhythm.RHYTHMS.get(rhythm, 5), goal * 60
    done = begun = rounds = rest = left = more = 0
    seen = []
    for second in range(upto + 1):
        for tap in taps.get(second, ()):
            if tap == "hold" and not left:
                rounds += bool(work) and done > begun
                begun, left = done, pause
            elif tap == "resume":
                left = 0
            elif tap == "further":
                more = done + 600
        seen.append((done, rounds, begun, rest, left))
        if left:
            left, rest = left - 1, rest + 1
            continue
        done += 1
        edge = begun + work
        if 0 < length - edge < pause:
            edge = length
        if work and done == edge:
            begun, rounds = done, rounds + 1
            if begun != length and begun > more:
                left = pause
    return seen


def test_the_clock_is_the_one_a_second_at_a_time_would_give():
    rng = random.Random(323)
    for _ in range(60):
        goal, rhythm = rng.choice([0, 25, 45, 60, 90, 120]), rng.choice([0, 25, 50])
        upto = rng.choice([4000, 9000])
        taps: dict[int, list[str]] = {}
        for _tap in range(rng.randrange(6)):
            taps.setdefault(rng.randrange(1, upto), []).append(rng.choice(["hold", "resume", "further"]))
        seen = _by_the_second(goal, rhythm, taps, upto)
        focus: dict = {"started": NOW.isoformat(), "goal": goal, "rhythm": rhythm, "rounds": 0, "rest": 0}
        for second in sorted({*taps, *(rng.randrange(upto) for _look in range(30)), upto}):
            now = NOW + timedelta(seconds=second)
            here = focusrhythm.bring(focus, now)
            paused = focusrhythm.paused(here, now)
            left = here["pause_for"] - paused if here["pause_from"] else 0
            got = (focusrhythm.worked(here, now), here["rounds"], here["begun"], here["rest"] + paused, left)
            assert second in taps or got == seen[second], (goal, rhythm, taps, second)
            for tap in taps.get(second, ()):
                focus = getattr(focusrhythm, tap)(focus, now)
            if rng.random() < 0.5:  # a heartbeat, or none
                focus = focusrhythm.bring(focus, now)


def test_when_a_session_ends_is_said_from_its_first_minute():
    """What the shield and the browser's extension go by, pauses to come counted."""
    for goal, rhythm, hold in product((25, 45, 60, 90, 120), (0, 25, 50), (0, 10, 24, 40)):
        focus: dict = {"started": NOW.isoformat(), "goal": goal, "rhythm": rhythm, "rounds": 0, "rest": 0}
        if hold and hold < goal:
            focus = focusrhythm.hold(focus, _after(hold))
        ends = focusrhythm.ends(focus, _after(hold or 1))
        assert ends is not None
        before = ends - timedelta(seconds=1)
        case = (goal, rhythm, hold)
        assert focusrhythm.worked(focusrhythm.bring(focus, before), before) == 60 * goal - 1, case
        assert focusrhythm.worked(focusrhythm.bring(focus, ends), ends) == 60 * goal, case
        assert not focusrhythm.bring(focus, ends)["pause_from"], case  # and nothing covers it (AUDIT 244)


def test_no_pause_is_longer_than_what_is_left_to_do(tmp_path, plan):
    """A pause taken at 19:50 of 45 minutes brought the next one at 44:50, ten seconds from the end."""
    sub = service.start_focus(plan, "Algebra 3", goal=45, rhythm=25, now=NOW)
    sub = service.pause_focus(sub, now=_after(19 + 50 / 60))
    last = service.focus_view(sub, _after(24 + 50 / 60 + 25))  # the rhythm's minutes after that pause
    assert last["elapsed"] == 44 * 60 + 50 and not last["pausing"]
    assert (last["round"], last["rounds"]) == (2, 2)
    assert service.focus_view(sub, _after(50))["over"]


def test_a_session_from_before_goes_on_with_its_rhythm(plan):
    """What was written before D323: the rhythm a yes or a no, and neither where the stretch began, nor how
    long the pause lasts, nor the minutes more."""
    sub = service.start_focus(plan, "Algebra 3", goal=90, now=NOW)
    old = {k: v for k, v in sub.options["focus"].items() if k not in ("begun", "pause_for", "more")}
    old.update(rhythm=True, rounds=1, rest=300, block=0)
    was = service.replace(sub, options={**sub.options, "focus": old, "focus_rhythm": True})
    view = service.focus_view(was, _after(40))
    assert view["elapsed"] == 35 * 60 and view["round"] == 2 and view["begun"] == 25 * 60
    old.update(rounds=1, rest=0, pause_from=_after(25).isoformat())
    assert service.focus_view(was, _after(27))["pause_left"] == 180
    assert service.focus_rhythm_default(was) == 25
    none = {**sub.options, "focus": {**old, "rhythm": False}, "focus_rhythm": False}
    assert service.focus_rhythm_default(service.replace(sub, options=none)) == 0


# -- on the page -------------------------------------------------------------------------------


def test_a_pause_when_the_student_wants_one(tmp_path, plan, web, clock):
    _started(tmp_path, plan, goal=45, rhythm=25)
    clock[0] = _after(10)
    web.post(f"/p/{plan.token}/focus/pause")
    page = web.get(f"/p/{plan.token}/focus").text
    assert "is-pausing" in page and '<span class="pause-clock" id="pause-clock" aria-live="off">5:00' in page
    clock[0] = _after(12)
    web.post(f"/p/{plan.token}/focus/pause")  # a second tap starts no other
    running = service.load_subscription(tmp_path, plan.token)
    view = service.focus_view(running, clock[0])
    assert view["pausing"] and view["pause_left"] == 180 and view["elapsed"] == 600
    clock[0] = _after(13)
    web.post(f"/p/{plan.token}/focus/resume")
    clock[0] = _after(14)
    said = web.post(f"/p/{plan.token}/focus/beat").json()
    assert (said["elapsed"], said["begun"], said["round"], said["rounds"]) == (660, 600, 2, 3)
    # The browser's extension is told the new end: 45 minutes, this pause's three, the next one's five.
    assert said["until"] == (_after(45 + 3 + 5) + service.FOCUS_BLOCK_SLACK).isoformat()
    # Without a tap it ends by itself, and the next one of the rhythm comes 25 minutes of work later.
    view = service.focus_view(service.load_subscription(tmp_path, plan.token), _after(13 + 26))
    assert view["pausing"] and view["elapsed"] == 35 * 60


def test_ten_minutes_more_once_the_length_is_reached(tmp_path, plan, web, clock):
    _started(tmp_path, plan, goal=25, rhythm=25)
    assert "data-does hidden>" in web.get(f"/p/{plan.token}/focus").text  # not before
    clock[0] = _after(26)
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    assert re.search(r'id="focus-more" class="live-more" data-does>', page) and "10 more minutes" in page
    web.post(f"/p/{plan.token}/focus/more")
    sub = service.load_subscription(tmp_path, plan.token)
    for minute in (27, 30, 35.9):
        view = service.focus_view(sub, _after(minute))
        assert not view["over"] and not view["pausing"] and view["more"] == 36 * 60
    assert view["scene"]["say"] == "1 min more"
    done = service.focus_view(sub, _after(37))
    assert done["over"] and done["scene"]["say"] == "36 min done: finish whenever you like"
    assert service.focus_until(sub, _after(27)) == (_after(36) + service.FOCUS_BLOCK_SLACK).isoformat()
    kept = service.finish_focus(sub, now=_after(37)).options["focus_draft"]
    assert kept["minutes"] == 37


def test_the_rhythm_the_bell_and_the_pact_are_chosen_once(tmp_path, plan, web, clock):
    page = unescape(web.get(f"/p/{plan.token}/focus").text)
    assert re.findall(r'name="rhythm" value="\d+"[^>]*><span>([^<]+)</span>', page) == [
        "25 + 5",
        "50 + 10",
        "No pauses",
    ]
    assert 'name="rhythm" value="25" checked' in page and 'name="bell" value="sound" checked' in page
    assert 'name="pact" value="" checked' in page  # nothing is chosen for them
    form = {"course": "Algebra 3", "goal": "120", "rhythm_set": "1", "rhythm": "50"}
    web.post(f"/p/{plan.token}/focus/start", data={**form, "bell": "always", "pact": "water"})
    clock[0] = _after(52)
    sub = service.load_subscription(tmp_path, plan.token)
    view = service.focus_view(sub, clock[0])
    assert view["pausing"] and view["pause_left"] == 8 * 60 and view["rounds"] == 3
    web.post(f"/p/{plan.token}/focus/scene", data={"bell": "never"})  # while it runs
    assert service.focus_bell(service.load_subscription(tmp_path, plan.token)) == "never"
    web.post(f"/p/{plan.token}/focus/cancel")
    page = web.get(f"/p/{plan.token}/focus").text
    for kept in ('name="rhythm" value="50" checked', 'name="bell" value="never" checked'):
        assert kept in page
    assert 'name="pact" value="water" checked' in page
    # A session started in one tap elsewhere has the same rhythm; a choice that is not one is refused.
    assert service.start_focus(sub, "Algebra 3", rhythm=service.focus_rhythm_default(sub), now=NOW)
    assert service.focus_rhythm_default(sub) == 50
    for wrong in ({"bell": "gong"}, {"pact": "chocolate"}):
        assert web.post(f"/p/{plan.token}/focus/start", data={**form, **wrong}).status_code == 400
    assert service.start_focus(sub, "Algebra 3", rhythm=37, now=NOW).options["focus"]["rhythm"] == 0


def test_the_phone_says_what_the_student_chose_to_do_instead(tmp_path, plan, web, clock):
    code = shield.code_of(Store(tmp_path), plan.token)
    _change(tmp_path, plan, lambda s: service.set_focus_ways(s, pact="water"))
    _started(tmp_path, plan, goal=25)
    clock[0] = _after(5)
    assert web.get(f"/shield/{code}").text.endswith("20 minutes to go. Take a sip of water.")
    clock[0] = _after(26)
    assert web.get(f"/shield/{code}").text.endswith("your 25 min are done. Finish first.")
    _change(tmp_path, plan, lambda s: service.prolong_focus(s, now=clock[0]))
    assert "10 minutes to go. Take" in web.get(f"/shield/{code}").text


def test_one_way_to_rest_at_a_time_each_with_its_study(tmp_path, plan, web, clock):
    refs = (ROOT / "docs/REFERENCES.md").read_text(encoding="utf-8")
    _started(tmp_path, plan, goal=90, rhythm=25)
    firsts = []
    for minute in (26, 56):
        clock[0] = _after(minute)
        page = web.get(f"/p/{plan.token}/focus").text
        ways = re.findall(r'<div class="pause-rest( is-off)?" data-rest="(\w+)">(.*?)</div>', page, re.S)
        assert [off for off, _key, _says in ways] == ["", *[" is-off"] * (len(tips.RESTS) - 1)]
        assert sorted(key for _off, key, _says in ways) == sorted(r.key for r in tips.RESTS)
        for _off, key, says in ways:
            assert re.search(r'<a href="https://[^"]+" target="_blank" [^>]+>[^<]+, \d{4}</a>', says), key
        firsts.append(ways[0][1])
    assert firsts[0] != firsts[1]  # another at each pause
    for rest in tips.RESTS:
        assert f"### {rest.source}" in refs or f"`{rest.source}`" in refs or f"[{rest.source}]" in refs


# -- the bell for who is not on the page -------------------------------------------------------


def _look(root, at: datetime) -> list[tuple[str, str]]:
    phone = Phone()
    service.send_due_reminders(root, at, send=phone)
    return [(p["title"], p["body"]) for _device, p in phone.sent if p.get("tag") == "focus"]


@pytest.fixture
def away(tmp_path, plan):
    """A session of 45 minutes on 25 + 5, its page seen for a minute and then left, a phone that is told."""
    service.add_push_device(tmp_path, plan.token, _phone(), now=NOW)
    _started(tmp_path, plan, goal=45, rhythm=25)
    for seconds in (0, 30, 60):
        _change(tmp_path, plan, lambda s, at=seconds: service.focus_beat(s, now=NOW + timedelta(seconds=at)))
    return plan


def test_who_left_the_page_is_told_of_each_edge_once(tmp_path, away):
    assert _look(tmp_path, _after(24)) == []
    [(title, body)] = _look(tmp_path, _after(25.5))
    assert title == "Pause: 5 minutes" and body.endswith("The clock starts again by itself.")
    assert "phone" not in body  # the line that lit it up does not say to leave it alone
    assert _look(tmp_path, _after(26.5)) == []  # once
    assert _look(tmp_path, _after(30.5)) == [("Back to work", "Algebra 3 · Round 2 of 2")]
    assert _look(tmp_path, _after(50.5)) == [("45 min done", "Algebra 3: finish whenever you like")]
    assert _look(tmp_path, _after(51.5)) == []
    # Who goes on has the rhythm still; a quarter of an hour past the length nothing more is said.
    assert [t for t, _b in _look(tmp_path, _after(55.5))] == ["Pause: 5 minutes"]
    assert _look(tmp_path, _after(60.5)) == [("Back to work", "Algebra 3")]
    assert _look(tmp_path, _after(85.5)) == [] == _look(tmp_path, _after(120))


def test_a_session_left_running_does_not_ring_all_night(tmp_path, plan):
    service.add_push_device(tmp_path, plan.token, _phone(), now=NOW)
    _started(tmp_path, plan, goal=0, rhythm=25)
    assert len(_look(tmp_path, _after(25.5))) == 1 == len(_look(tmp_path, _after(175.5)))
    assert _look(tmp_path, _after(205.5)) == [] == _look(tmp_path, _after(385.5))


def test_no_notification_on_the_page_nor_late_nor_when_the_bell_is_off(tmp_path, away):
    assert _look(tmp_path, _after(29)) == []  # the pause began four minutes ago
    _change(tmp_path, away, lambda s: service.set_focus_ways(s, bell="never"))
    assert _look(tmp_path, _after(30.5)) == []
    _change(tmp_path, away, lambda s: service.set_focus_ways(s, bell="sound"))
    _change(tmp_path, away, lambda s: service.focus_beat(s, now=_after(49.9)))  # back on the page
    assert _look(tmp_path, _after(50.5)) == []


def test_a_page_out_of_sight_sends_no_heartbeat_at_an_edge():
    """Its sound keeps its clock going: a heartbeat then would keep back the notification above."""
    script = (ROOT / "src/cps/web/static/focus.js").read_text(encoding="utf-8")
    steps = script[script.index("function pausesStep()") : script.index("const horizon")]
    # D358: nor is it out of sight while the small window is over the other apps, which says the edge itself.
    assert "const away = () => document.hidden && clockwork === window;" in script
    assert "const atEdge = () => away() || beat();" in script
    assert steps.count("atEdge()") == 2 and "beat()" not in steps


# -- the student's own lengths -----------------------------------------------------------------


def _sessions(root, sub, goal: int, minutes: list[int], days_ago: int = 9) -> None:
    """Sessions of that length chosen, each stopped after so long, kept as Finish keeps them."""
    at = NOW - timedelta(days=days_ago)
    for m in minutes:
        _started(root, sub, at=at, goal=goal)
        at += timedelta(minutes=m)
        done = _change(root, sub, lambda s, end=at: service.finish_focus(s, now=end))
        _change(root, sub, lambda _s, d=done, end=at: service.keep_finished_session(root, d, end))
        at += timedelta(minutes=5)


def test_the_lengths_a_student_finishes_are_said_once_there_is_enough(tmp_path, plan, web):
    _sessions(tmp_path, plan, 25, [25, 27, 25])
    _sessions(tmp_path, plan, 90, [40, 35, 90, 50], days_ago=10)
    assert service.focus_lengths(tmp_path, plan, NOW) == ""  # three of 25 are too few
    _sessions(tmp_path, plan, 25, [26, 10], days_ago=8)
    said = "Of your sessions of 25 min you finish 4 in 5; of those of 1 h 30, 1 in 4."
    assert service.focus_lengths(tmp_path, plan, NOW) == said
    assert said in unescape(web.get(f"/p/{plan.token}/focus").text)
    assert service.focus_lengths(tmp_path, plan, NOW + timedelta(weeks=9)) == ""  # of long ago


def test_lengths_that_do_not_differ_are_not_said(tmp_path, plan):
    _sessions(tmp_path, plan, 25, [25, 25, 25, 25])
    _sessions(tmp_path, plan, 60, [60, 60, 60, 30], days_ago=10)
    assert service.focus_lengths(tmp_path, plan, NOW) == ""
