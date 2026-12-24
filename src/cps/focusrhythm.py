"""
The clock of a focus session (DECISIONS.md D178, D323): its work, its pauses and its end.

A session has the rhythm chosen before it starts, a pause by itself after so many minutes of
work, or none; and a pause of the student's own whenever they like. The clock counts work only.
Everything is worked out from the session's start and from what was written at its last event (a
pause begun or ended, ten minutes more asked for), never added up from one heartbeat to the next:
a heartbeat's instant is kept to the second, and the fractions lost brought each pause half a
minute early (AUDIT 244).

A session is the mapping kept in the subscription's options as `focus`. Read and written here:

- `started`: when it began, an instant to the second;
- `goal`: the length chosen, in minutes, or 0;
- `rhythm`: the minutes of work before a pause, or 0 (True, in a session from before D323, is 25);
- `rounds`: the stretches of work done;
- `begun`: the seconds of work at which the stretch under way began;
- `rest`: the seconds of the pauses that ended;
- `pause_from`, `pause_for`: when the pause under way began, or "", and how many seconds it lasts;
- `more`: the seconds of work at which the ten minutes more asked for end, or 0.

Pure: every function takes a session and an instant and gives a session or a number back.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

# Minutes of work, and of the pause that follows by itself. 25 and 5 are the "Pomodoro" technique's
# usual lengths, 50 and 10 the same shape twice as long: conventions, not measured optima.
RHYTHMS = {25: 5, 50: 10}
WORK = 25 * 60  # seconds: the first rhythm's, and that of every session from before D323
BREAK = 5 * 60  # seconds of a pause in a session without a rhythm
MORE = 10 * 60  # seconds more, asked for once the length is reached


def instant(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def work_of(focus: Mapping) -> int:
    """The seconds of work before a pause comes by itself; 0 without a rhythm."""
    rhythm = focus.get("rhythm") or 0
    if rhythm is True:
        return WORK
    return 60 * int(rhythm) if int(rhythm) in RHYTHMS else 0


def pause_of(focus: Mapping) -> int:
    """The seconds a pause of this session lasts."""
    return 60 * RHYTHMS.get(work_of(focus) // 60, BREAK // 60)


def _goal(focus: Mapping) -> int:
    return 60 * int(focus.get("goal") or 0)


def _stretch(focus: Mapping, begun: int) -> int:
    """The seconds of work at which the stretch that begins at `begun` ends: the rhythm's minutes later,
    or where the length chosen ends, if less than a pause would be left to do by then."""
    end = begun + work_of(focus)
    return _goal(focus) if 0 < _goal(focus) - end < pause_of(focus) else end


def _seconds(focus: Mapping, now: datetime) -> int:
    return int((now - datetime.fromisoformat(focus["started"])).total_seconds())


def bring(focus: Mapping, now: datetime) -> dict:
    """The session brought to `now`: its stretches and pauses gone by counted, and the seconds of the
    stretch under way (`block`). A pause comes after each stretch but where the length chosen ends:
    there is nothing to pause from there, so its last moment comes, the page says that the time is
    done, and who stays has a stretch more. None comes in the minutes more asked for either, nor one
    longer than what is left to do (`_stretch`)."""
    started = datetime.fromisoformat(focus["started"])
    work, goal, more = work_of(focus), _goal(focus), int(focus.get("more") or 0)
    rounds, rest = int(focus.get("rounds") or 0), int(focus.get("rest") or 0)
    begun = int(focus.get("begun", rounds * WORK))
    pause, lasts = str(focus.get("pause_from") or ""), int(focus.get("pause_for") or pause_of(focus))
    block = 0
    while True:
        if pause:
            if now < datetime.fromisoformat(pause) + timedelta(seconds=lasts):
                break
            rest, pause, lasts = rest + lasts, "", pause_of(focus)
        block = _seconds(focus, now) - rest - begun
        end = _stretch(focus, begun)
        if not work or begun + block < end:
            break
        block, begun, rounds = 0, end, rounds + 1
        if begun != goal and begun > more:
            pause = instant(started + timedelta(seconds=rest + begun))
    return {
        **focus,
        "rounds": rounds,
        "begun": begun,
        "block": max(0, block),
        "rest": rest,
        "pause_from": pause,
        "pause_for": lasts if pause else 0,
    }


def paused(focus: Mapping, now: datetime) -> int:
    """The seconds of the pause under way in a session brought to `now`; 0 at work."""
    if not focus.get("pause_from"):
        return 0
    gone = int((now - datetime.fromisoformat(focus["pause_from"])).total_seconds())
    return max(0, min(int(focus.get("pause_for") or pause_of(focus)), gone))


def worked(focus: Mapping, now: datetime) -> int:
    """The seconds of work of a session brought to `now`: what its clock shows."""
    return max(0, _seconds(focus, now) - int(focus.get("rest") or 0) - paused(focus, now))


def hold(focus: Mapping, now: datetime) -> dict:
    """A pause of the student's own, from now, as long as the rhythm's; the stretch it cuts short is
    done, and the next one is whole. In a pause already, nothing changes."""
    here = bring(focus, now)
    if here["pause_from"]:
        return here
    done = worked(here, now)
    cut = bool(work_of(here)) and done > here["begun"]
    return {
        **here,
        "rounds": here["rounds"] + cut,
        "begun": done,
        "block": 0,
        "pause_from": instant(now),
        "pause_for": pause_of(here),
    }


def resume(focus: Mapping, now: datetime) -> dict:
    """Back to work before the pause ends: it counts as long as it lasted."""
    here = bring(focus, now)
    if here["pause_from"]:
        here.update(rest=here["rest"] + paused(here, now), pause_from="", pause_for=0, block=0)
    return here


def further(focus: Mapping, now: datetime) -> dict:
    """Ten minutes more from now, for a session whose length is reached."""
    here = bring(focus, now)
    return {**here, "more": worked(here, now) + MORE}


def end_of(focus: Mapping) -> int:
    """The seconds of work the session is meant to last, the minutes more counted; 0 without a length."""
    goal = _goal(focus)
    return max(goal, int(focus.get("more") or 0)) if goal else 0


def ends(focus: Mapping, now: datetime) -> datetime | None:
    """When it will have lasted that, pauses to come counted too; None without a length."""
    end = end_of(focus)
    if not end:
        return None
    here = bring(focus, now)
    to_come = 0 if here.get("more") else rounds_of(here) - here["rounds"]
    rest = here["rest"] + here["pause_for"] + max(0, to_come - 1) * pause_of(here)
    return datetime.fromisoformat(here["started"]) + timedelta(seconds=end + rest)


def rounds_of(focus: Mapping) -> int:
    """The stretches the length chosen makes, in a session brought to an instant: those done and those
    still to come. 0 without a rhythm or a length, and once the length is behind."""
    rounds, at = int(focus["rounds"]), int(focus["begun"])
    if not work_of(focus) or at >= _goal(focus):
        return 0
    while at < _goal(focus):
        rounds, at = rounds + 1, _stretch(focus, at)
    return rounds
