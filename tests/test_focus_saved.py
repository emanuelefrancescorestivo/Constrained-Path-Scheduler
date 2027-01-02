"""
A finished session is in the diary from the tap on Finish (DECISIONS.md D318, AUDIT 236).

Before, Finish only prepared the diary's page: a student who closed the app there lost the session,
its minutes and the day of the streak, and starting another one threw it away. What must hold: Finish
keeps the session at once, for its student alone unless they said sessions go to their followers
(D278); the diary's questions only add to it, none of them owed; another session, by the timer or by
hand, never takes its place; the end still celebrates what the session did (the streak's new day, a
record, the first session); a plan's session counts as done, a self-test excepted, whose answer is the
student's and is asked on the same page; a session under five minutes waits for Save, as a timer
started by mistake is not a day studied, and one over four hours is shown to nobody on its own; "Don't
keep this session" takes back all that Finish did. The words of its aim are the student's: nobody else
reads them before the diary's page is saved.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, social
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
STATIC = Path(__file__).resolve().parent.parent / "src" / "cps" / "web" / "static"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris, the plan's first day
ENDED = "In your diary<"  # said at the top of the page a session ends on


def _plan(root: Path, handle: str = "", tasks: tuple = (), first_run: bool = False) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=list(tasks),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.begin_first_run(sub) if first_run else service.finish_first_run(sub)
    service.save_subscription(root, sub)
    if handle:
        profile = {"handle": handle, "university": "Università di Bologna", "old_enough": "1"}
        service.save_profile(root, sub.token, profile)
    return service.load_subscription(root, sub.token)


@contextlib.contextmanager
def _web(root: Path):
    clock = {"now": NOW}
    config = Config(
        store=root, clock=lambda: clock["now"], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as web:
        web.clock = clock
        web.root = root
        yield web


def _sessions(root: Path, token: str) -> list[social.Post]:
    return social.posts_of(Store(root), token, "session")


def _timed(web, token: str, minutes: int, *, finish: bool = True, beats: bool = False, **form) -> None:
    """A session of `minutes` without pauses, ended with Finish; with `beats`, the page open throughout."""
    data = {"course": "Algebra 3", "rhythm_set": "1", **form}
    assert web.post(f"/p/{token}/focus/start", data=data, follow_redirects=False).status_code == 303
    begun = web.clock["now"]
    for minute in range(1, minutes + 1) if beats else ():
        web.clock["now"] = begun + timedelta(minutes=minute)
        web.post(f"/p/{token}/focus/beat")
    web.clock["now"] = begun + timedelta(minutes=minutes)
    if finish:
        web.post(f"/p/{token}/focus/finish", follow_redirects=False)


def test_finish_is_enough_the_page_closed_right_after(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50, finish=False)
        done = web.post(f"/p/{sub.token}/focus/finish", follow_redirects=False)
        assert done.headers["location"] == f"/p/{sub.token}/log"
        # The app closed here: nothing more was sent.
        (post,) = _sessions(tmp_path, sub.token)
        assert post.visibility == "me" and post.data["timed"] and post.data["minutes"] == 50
        assert post.data["effort"] == 0 and post.data["progress"] == 0  # not guessed
        kept = service.load_subscription(tmp_path, sub.token)
        today = service.focus_day(tmp_path, kept, web.clock["now"])
        assert today["minutes"] == 50 and today["streak"] == 1 and today["today_done"]
        diary = unescape(web.get(f"/p/{sub.token}/you/activities").text)
        assert f'id="post-{post.id}"' in diary and "50 min" in diary and "Effort" not in diary
        # AUDIT 245: outside the plan's own sessions it is still said, beside how many of those are done.
        week = unescape(web.get(f"/p/{sub.token}/you").text)
        assert "You also logged 1 focus session (0.8\u00a0h)." in week


def test_another_session_never_takes_the_first_one_s_place(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50)
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 30)
        assert sorted(p.data["minutes"] for p in _sessions(tmp_path, sub.token)) == [30, 50]
        # The page's answers belong to the last one.
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "effort": "7", "progress": "4"})
        by = {p.data["minutes"]: p.data for p in _sessions(tmp_path, sub.token)}
        assert set(by) == {30, 50} and by[30]["effort"] == 7 and by[50]["effort"] == 0


def test_the_page_adds_to_the_session_and_owes_nothing(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50)
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert ENDED in page and "Two taps say how it went, if you like." in page
        assert 'name="effort" value="1">' in page and 'name="progress" value="1">' in page  # none required
        # Saved with nothing said: the same session, still one, nothing made up.
        saved = web.post(
            f"/p/{sub.token}/log",
            data={"course": "Algebra 3", "minutes": "50", "visibility": "me"},
            follow_redirects=False,
        )
        assert saved.status_code == 303 and saved.headers["location"].endswith("/you/activities?saved=logged")
        (post,) = _sessions(tmp_path, sub.token)
        assert post.data["effort"] == 0 and post.data["progress"] == 0 and not post.data.get("auto")
        assert post.data["timed"] and "focus_draft" not in _options(tmp_path, sub)
        # Said, it is there, and a mistake is still a mistake.
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 40)
        wrong = web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "effort": "12"})
        assert wrong.status_code == 400 and "Effort is a number from 1 to 10" in unescape(wrong.text)
        assert len(_sessions(tmp_path, sub.token)) == 2
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "minutes": "35", "effort": "6"})
        full = next(p for p in _sessions(tmp_path, sub.token) if p.data["effort"])
        assert full.data["minutes"] == 35 and not full.data["timed"] and full.data["progress"] == 0
        assert len(_sessions(tmp_path, sub.token)) == 2
        # A session typed in by hand still says both.
        typed = web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "minutes": "45"})
        assert typed.status_code == 400 and len(_sessions(tmp_path, sub.token)) == 2


def _options(root: Path, sub: service.Subscription) -> dict:
    return service.load_subscription(root, sub.token).options


def test_the_end_celebrates_what_the_session_did_kept_already_or_not(tmp_path):
    """AUDIT 236: for whoever shared sessions on their own, the end had lost the streak's new day
    and the record, counted against the session itself."""
    for handle, share in (("ada_b", "followers"), ("", None)):
        sub = _plan(tmp_path, handle)
        if share:
            service.save_subscription(tmp_path, service.set_auto_share(sub, share))
        with _web(tmp_path) as web:
            _timed(web, sub.token, 50, beats=True, goal="45")
            now = web.clock["now"]
            view = service.session_done_view(tmp_path, service.load_subscription(tmp_path, sub.token), now)
            assert view["streak_new"] and view["streak"] == 1 and view["record"], handle
            assert view["minutes"] == 50 and view["goal"] == "45 min" and view["whole"]
            assert next(d for d in view["week"] if d["is_today"])["state"] == "studied"
            page = unescape(web.get(f"/p/{sub.token}/log").text)
            assert "Session complete!" in page and "New record: your longest focus session." in page
            # A shorter one the same day: neither the streak's day nor a record again.
            web.clock["now"] = now + timedelta(hours=1)
            _timed(web, sub.token, 25)
            again = service.session_done_view(
                tmp_path, service.load_subscription(tmp_path, sub.token), web.clock["now"]
            )
            assert not again["streak_new"] and again["streak"] == 1 and not again["record"]


def test_what_a_session_unlocks_is_said_by_the_one_that_unlocks_it(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        for _k in range(4):
            _timed(web, sub.token, 25, beats=True)
            web.clock["now"] += timedelta(hours=1)
        assert "This session unlocks" not in unescape(web.get(f"/p/{sub.token}/log").text)
        _timed(web, sub.token, 25, beats=True)
        assert "This session unlocks: Gold" in unescape(web.get(f"/p/{sub.token}/log").text)
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 25, beats=True)
        assert "This session unlocks" not in unescape(web.get(f"/p/{sub.token}/log").text)


def test_shown_to_followers_only_by_the_student_s_yes(tmp_path):
    sam = _plan(tmp_path, "sam_c")
    with _web(tmp_path) as web:
        _timed(web, sam.token, 30)
        (post,) = _sessions(tmp_path, sam.token)
        assert post.visibility == "me"
        # Not asked yet, the page proposes what is so: a "Save" in passing shows it to nobody new.
        assert 'value="me" checked' in unescape(web.get(f"/p/{sam.token}/log").text)
        web.post(f"/p/{sam.token}/log", data={"course": "Algebra 3", "minutes": "30"})
        assert [p.visibility for p in _sessions(tmp_path, sam.token)] == ["me"]
        web.post(f"/p/{sam.token}/posts/{_sessions(tmp_path, sam.token)[0].id}/delete")
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sam.token, 30)
        (post,) = _sessions(tmp_path, sam.token)
        web.post(f"/p/{sam.token}/share-sessions", data={"share": "followers"})
        (shown,) = _sessions(tmp_path, sam.token)
        assert shown.id == post.id and shown.visibility == "followers"  # the same one, shown now
        assert 'value="followers" checked' in unescape(web.get(f"/p/{sam.token}/log").text)
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sam.token, 30)
        assert [p.visibility for p in _sessions(tmp_path, sam.token)] == ["followers", "followers"]
        # "Only me", said later: the next one stays with the student, and so does the page's choice.
        service.update_subscription(tmp_path, sam.token, lambda s: service.set_auto_share(s, "me"))
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sam.token, 30)
        assert [p.visibility for p in _sessions(tmp_path, sam.token)] == ["me", "followers", "followers"]
        assert 'value="me" checked' in unescape(web.get(f"/p/{sam.token}/log").text)


def test_nobody_else_reads_the_aim_before_the_page_is_saved(tmp_path):
    """The question asked once says "the course, the time, how focused you were", and that the diary's
    words go out only if saved: the aim and its steps are such words."""
    sam, lea = _plan(tmp_path, "sam_c"), _plan(tmp_path, "lea_m")
    service.follow(tmp_path, lea.token, "sam_c")
    social.answer_request(Store(tmp_path), sam.token, lea.token, True)
    service.save_subscription(
        tmp_path, service.set_auto_share(service.load_subscription(tmp_path, sam.token), "followers")
    )
    with _web(tmp_path) as web:
        _timed(web, sam.token, 30, finish=False, aim="catch up on what I failed")
        web.post(f"/p/{sam.token}/focus/step", data={"step": "the sheet I hid"})
        web.post(f"/p/{sam.token}/focus/finish")
        (post,) = _sessions(tmp_path, sam.token)
        assert post.data["aim"] and post.data["steps"]  # in the student's own diary
        assert "catch up on what I failed" in unescape(web.get(f"/p/{sam.token}/you/activities").text)
        theirs = unescape(web.get(f"/p/{lea.token}/post/{post.id}").text)
        assert "@sam_c" in theirs and "catch up on what I failed" not in theirs
        web.post(f"/p/{lea.token}/post/{post.id}/study-like")
        focus = _options(tmp_path, lea)["focus"]
        assert focus["course"] == "Algebra 3" and not focus["aim"] and not focus["steps"]
        # Saved for the followers, it is said.
        web.post(
            f"/p/{sam.token}/log",
            data={"course": "Algebra 3", "minutes": "30", "visibility": "followers"},
        )
        (said,) = _sessions(tmp_path, sam.token)
        assert "catch up on what I failed" in unescape(web.get(f"/p/{lea.token}/post/{said.id}").text)


def test_a_short_session_waits_for_save_and_a_long_one_is_shown_to_nobody_on_its_own(tmp_path):
    sub = _plan(tmp_path, "sam_c")
    service.save_subscription(tmp_path, service.set_auto_share(sub, "followers"))
    with _web(tmp_path) as web:
        _timed(web, sub.token, service.FOCUS_KEPT_LEAST - 1)
        assert _sessions(tmp_path, sub.token) == []
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        # D419: it waits for a tap, and for nothing else: how it went is asked, not owed.
        assert ENDED not in page and '<button type="submit" form="log-form" class="btn btn-plain">' in page
        assert "Save it anyway" in page and 'name="effort" value="1" required' not in page
        data = {"course": "Algebra 3", "effort": "5", "progress": "3", "visibility": "me"}
        web.post(f"/p/{sub.token}/log", data=data)
        assert [p.data["minutes"] for p in _sessions(tmp_path, sub.token)] == [service.FOCUS_KEPT_LEAST - 1]
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 9 * 60)  # left on
        long = next(p for p in _sessions(tmp_path, sub.token) if p.data["minutes"] == 540)
        assert long.visibility == "me"
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert ENDED in page and "if the timer was left on, change the minutes" in page
        assert 'value="me" checked' in page  # the page proposes no more than what is so


def test_a_plan_s_session_is_done_and_a_self_test_is_asked(tmp_path):
    sub = _plan(tmp_path, tasks=(service.TaskSpec("Stats report", "2026-10-10 18:00", 6.0, "Statistics"),))
    plan = service.PlanReport.from_dict(sub.plan)
    work = next(s for s in plan.sessions if s.kind == "task")
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    with _web(tmp_path) as web:
        web.clock["now"] = datetime.fromisoformat(work.start).astimezone(UTC)
        _timed(web, sub.token, 45, sid=service.session_id(work), course="")
        kept = service.load_subscription(tmp_path, sub.token)
        assert kept.outcomes[service.session_id(work)] == "done"
        view = service.session_done_view(tmp_path, kept, web.clock["now"])
        assert view["points"] == service.POINTS_DONE and view["test"] is None and view["streak_new"]
        # A self-test: Finish does not answer for the student, the page asks.
        web.clock["now"] = max(datetime.fromisoformat(test.start).astimezone(UTC), web.clock["now"])
        sid = service.session_id(test)
        _timed(web, sub.token, 45, sid=sid, course="")
        kept = service.load_subscription(tmp_path, sub.token)
        assert sid not in kept.outcomes
        view = service.session_done_view(tmp_path, kept, web.clock["now"])
        assert view["test"]["id"] == sid and view["points"] == 0  # its points come with the answer
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert "How much could you recall, without your notes?" in page and 'value="most"' in page
        answered = web.post(
            f"/s/{sub.token}/{sid}",
            data={"outcome": "most", "next": f"/p/{sub.token}/log"},
            follow_redirects=False,
        )
        assert answered.headers["location"] == f"/p/{sub.token}/log?fired=1"
        page = unescape(web.get(f"/p/{sub.token}/log?fired=1").text)
        assert "You recalled" in page and f"<b>+{service.POINTS_DONE}</b>" in page
        assert "How much could you recall, without your notes?" not in page
        # The diary saved after it leaves the answer as given.
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "effort": "5", "progress": "3"})
        assert service.load_subscription(tmp_path, sub.token).outcomes[sid] == "most"


def test_only_this_plan_s_own_pages_are_gone_back_to(tmp_path):
    sub = _plan(tmp_path)
    test = service.PlanReport.from_dict(sub.plan).sessions[0]
    with _web(tmp_path) as web:
        web.clock["now"] = datetime.fromisoformat(test.end).astimezone(UTC)
        answered = web.post(
            f"/s/{sub.token}/{service.session_id(test)}",
            data={"outcome": "most", "next": "https://example.org/"},
            follow_redirects=False,
        )
        assert answered.headers["location"] == f"/p/{sub.token}?reported=most"


def test_a_make_up_session_repairs_its_day_at_finish(tmp_path):
    sub = _plan(tmp_path)
    missed = date(2026, 9, 28)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 26, repair=missed.isoformat())
        assert _options(tmp_path, sub)["repairs"] == {missed.isoformat(): "2026-09-29"}
        # Fewer minutes said after: it was not the make-up's length.
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "minutes": "10"})
        assert _options(tmp_path, sub).get("repairs", {}) == {}


def test_a_session_not_worth_keeping_goes_with_all_that_finish_did(tmp_path):
    sub = _plan(tmp_path, tasks=(service.TaskSpec("Stats report", "2026-10-10 18:00", 6.0, "Statistics"),))
    work = next(s for s in service.PlanReport.from_dict(sub.plan).sessions if s.kind == "task")
    sid = service.session_id(work)
    with _web(tmp_path) as web:
        web.clock["now"] = datetime.fromisoformat(work.start).astimezone(UTC)
        day = web.clock["now"].date()
        yesterday = (day - timedelta(days=1)).isoformat()
        _timed(web, sub.token, 45, sid=sid, course="", repair=yesterday)
        kept = service.load_subscription(tmp_path, sub.token)
        assert kept.outcomes[sid] == "done" and yesterday in kept.options["repairs"]
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        (post,) = _sessions(tmp_path, sub.token)
        assert page.count(">Discard</button>") == 2 and f'name="post" value="{post.id}"' in page
        gone = web.post(f"/p/{sub.token}/log/drop", data={"post": post.id}, follow_redirects=False)
        assert gone.status_code == 303 and gone.headers["location"] == f"/p/{sub.token}/focus?dropped=1"
        after = service.load_subscription(tmp_path, sub.token)
        assert _sessions(tmp_path, sub.token) == [] and sid not in after.outcomes
        assert after.options.get("repairs", {}) == {} and "focus_draft" not in after.options
        # Deleted from the diary, the entry is gone from the page's questions too.
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 30)
        (post,) = _sessions(tmp_path, sub.token)
        web.post(f"/p/{sub.token}/posts/{post.id}/delete")
        assert "focus_draft" not in _options(tmp_path, sub)


def test_not_kept_from_an_old_page_the_running_session_goes_on(tmp_path):
    sub, other = _plan(tmp_path), _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, other.token, 30)
        (theirs,) = _sessions(tmp_path, other.token)
        _timed(web, sub.token, 30)
        (post,) = _sessions(tmp_path, sub.token)
        _timed(web, sub.token, 10, finish=False)  # another one, its page open beside the old one
        web.post(f"/p/{sub.token}/focus/cancel", data={"post": post.id})
        assert _sessions(tmp_path, sub.token) == [] and _options(tmp_path, sub).get("focus")
        web.post(f"/p/{sub.token}/focus/cancel", data={"post": theirs.id})
        assert [p.id for p in _sessions(tmp_path, other.token)] == [theirs.id]  # nobody else's


def test_a_link_sent_before_the_page_is_saved_stays_the_session_s(tmp_path):
    """Show off (D233) is a button of the page: the link it makes follows the session when its page
    is saved, and goes with it when it is not kept."""
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50)
        now, kept = web.clock["now"], service.load_subscription(tmp_path, sub.token)
        code = service.share_session_link(tmp_path, kept, "desk", now)
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "minutes": "50", "effort": "5"})
        saved = service.load_subscription(tmp_path, sub.token)
        assert service.share_links_view(tmp_path, saved, now)["current"]["code"] == code
        assert service.shared_session_view(tmp_path, code, now)["card"]["minutes"] == 50
        (post,) = _sessions(tmp_path, sub.token)
        web.post(f"/p/{sub.token}/posts/{post.id}/delete")
        assert service.shared_session_view(tmp_path, code, now) is None


def test_a_first_session_is_done_once_it_is_kept(tmp_path):
    """AUDIT 341, walking in as a newcomer: "First session done! Day 1 of your streak" stood over a form still
    blank, and over a timer stopped after four seconds, which nothing had kept."""
    said = {}
    for minutes in (None, 4 / 60, 3, 26):
        store = tmp_path / str(minutes)
        sub = _plan(store, first_run=True)
        service.save_subscription(store, service.first_run_at(sub, "today"))
        with _web(store) as web:
            if minutes is not None:
                _timed(web, sub.token, minutes)
            page = unescape(web.get(f"/p/{sub.token}/log{'' if minutes else '?new=1'}").text)
        said[minutes] = [
            x for x in ("First session done!", "Session complete!", "Day 1", "postcard") if x in page
        ]
        assert "How was it?" in page and len(_sessions(store, sub.token)) == (minutes == 26)
    assert said[None] == said[4 / 60] == []
    assert said[3] == ["Session complete!", "postcard"]  # where it was spent, and no day of a streak
    assert said[26] == ["First session done!", "Day 1", "postcard"]


def test_a_short_session_of_the_plan_promises_no_points_yet(tmp_path):
    """The page said "+10 points" of a session of the plan that Finish had not kept (AUDIT 341)."""
    sub = _plan(tmp_path, tasks=(service.TaskSpec("Stats report", "2026-10-10 18:00", 6.0, "Statistics"),))
    work = next(s for s in service.PlanReport.from_dict(sub.plan).sessions if s.kind == "task")
    for minutes, points in ((3, 0), (26, service.POINTS_DONE)):
        draft = {
            "course": "Statistics",
            "sid": service.session_id(work),
            "started": "2026-09-30T08:00:00+00:00",
            "ended": f"2026-09-30T08:{minutes:02d}:00+00:00",
            "minutes": minutes,
            "timed": True,
            "post": "kept" if points else "",
        }
        ended = replace(sub, options={**sub.options, "focus_draft": draft}, outcomes={draft["sid"]: "done"})
        done = service.session_done_view(tmp_path, ended, datetime(2026, 9, 30, 8, 30, tzinfo=UTC))
        assert done["points"] == points and bool(done["streak"]) == bool(points), minutes
        assert done["record"] == bool(points) and (points or not (done["gift"] or done["unlocks"]))


def test_a_first_run_s_first_session_is_still_its_first(tmp_path):
    sub = _plan(tmp_path, first_run=True)
    service.save_subscription(tmp_path, service.first_run_at(sub, "today"))
    with _web(tmp_path) as web:
        _timed(web, sub.token, 26)
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert "First session done!" in page and "Day 1" in page
        # Left without a word, Today goes on with the question about reminders.
        assert "Your first session is done" in unescape(web.get(f"/p/{sub.token}").text)
        saved = web.post(
            f"/p/{sub.token}/log", data={"course": "Algebra 3", "minutes": "26"}, follow_redirects=False
        )
        assert saved.headers["location"] == f"/p/{sub.token}?saved=logged"  # Today asks for it (D419)
        assert len(_sessions(tmp_path, sub.token)) == 1


def test_a_session_written_by_hand_is_another_one(tmp_path):
    sub = _plan(tmp_path)
    test = service.PlanReport.from_dict(sub.plan).sessions[0]
    with _web(tmp_path) as web:
        assert f'href="/p/{sub.token}/log?new=1"' in web.get(f"/p/{sub.token}/focus").text
        web.clock["now"] = datetime.fromisoformat(test.end).astimezone(UTC) + timedelta(hours=1)
        _timed(web, sub.token, 50)
        # By hand, with the one just timed still open to its answers.
        page = unescape(web.get(f"/p/{sub.token}/log?new=1").text)
        assert "Session complete!" not in page and 'value="60"' in page and 'name="new" value="1"' in page
        form = {"course": "Statistics", "minutes": "20", "effort": "4", "progress": "3", "new": "1"}
        web.post(f"/p/{sub.token}/log", data=form)
        assert sorted(p.data["minutes"] for p in _sessions(tmp_path, sub.token)) == [20, 50]
        assert _options(tmp_path, sub)["focus_draft"]["minutes"] == 50
        # Shared from the calendar (D158): that session's form, not the one just timed.
        sid = service.session_id(test)
        shared = unescape(web.get(f"/p/{sub.token}/log?sid={sid}").text)
        assert f'name="sid" value="{sid}"' in shared and "Session complete!" not in shared
        proof = {"sid": sid, "course": "Algebra 3", "effort": "5", "progress": "3", "note": "all of it"}
        web.post(f"/p/{sub.token}/log", data=proof)
        assert len(_sessions(tmp_path, sub.token)) == 3


def test_an_effort_not_said_is_in_no_average(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50)
        web.post(f"/p/{sub.token}/log", data={"course": "Algebra 3", "effort": "8", "progress": "4"})
        web.clock["now"] += timedelta(hours=1)
        _timed(web, sub.token, 30)
        now, kept = web.clock["now"], service.load_subscription(tmp_path, sub.token)
        view = service.trends_view(tmp_path, kept, now=now, span="4")
        assert view["weeks"][-1]["effort"] == 8 and view["weeks"][-1]["progress"] == 4
        assert view["weeks"][-1]["load"] == 400 and view["focus"]["effort"] == 8


def test_finish_asked_twice_is_one_session_and_the_same_page(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 30)
        again = web.post(f"/p/{sub.token}/focus/finish", follow_redirects=False)
        assert again.status_code == 303 and again.headers["location"] == f"/p/{sub.token}/log"
        assert len(_sessions(tmp_path, sub.token)) == 1


def test_the_day_s_minutes_are_counted_once_on_show_off(tmp_path):
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 50)
        kept = service.load_subscription(tmp_path, sub.token)
        assert service.day_recap(tmp_path, kept, web.clock["now"])["minutes"] == 50


def test_a_session_waiting_from_an_older_version_is_not_thrown_away(tmp_path):
    """Drafts left by the version before: ended, never saved, their student gone."""
    sub = _plan(tmp_path)
    begun = service.start_focus(sub, "Algebra 3", now=NOW)
    service.save_subscription(tmp_path, service.finish_focus(begun, now=NOW + timedelta(minutes=40)))
    with _web(tmp_path) as web:
        web.clock["now"] = NOW + timedelta(days=1)
        _timed(web, sub.token, 25)
        days = {(p.day, p.data["minutes"]) for p in _sessions(tmp_path, sub.token)}
        assert days == {("2026-09-29", 40), ("2026-09-30", 25)}


def test_finish_is_sent_at_the_tap_not_after_the_moment():
    """The page showed Spark for two seconds and a half before it told the server: a phone locked
    in that time left the session running."""
    script = (STATIC / "focus.js").read_text(encoding="utf-8")
    finish = script[script.index('document.querySelectorAll("form[data-finish]")') :]
    sent, moment = finish.index("fetch(finishForm.action"), finish.index("finish.hidden = false")
    assert sent < moment and "keepalive: true" in finish and "finishForm.submit()" in finish


def test_a_session_thrown_away_by_mistake_comes_back_whole(tmp_path):
    """D417: one tap throws it away, one brings it back with what Finish did for it: the same entry in the
    diary, the plan's session done, the day repaired. For a quarter of an hour, if nothing else did since."""
    sub = _plan(tmp_path, tasks=(service.TaskSpec("Stats report", "2026-10-10 18:00", 6.0, "Statistics"),))
    work = next(s for s in service.PlanReport.from_dict(sub.plan).sessions if s.kind == "task")
    sid = service.session_id(work)
    with _web(tmp_path) as web:
        web.clock["now"] = datetime.fromisoformat(work.start).astimezone(UTC)
        yesterday = (web.clock["now"].date() - timedelta(days=1)).isoformat()
        _timed(web, sub.token, 45, sid=sid, course="", repair=yesterday)
        before = service.load_subscription(tmp_path, sub.token)
        (post,) = _sessions(tmp_path, sub.token)
        page = web.post(f"/p/{sub.token}/log/drop", data={"post": post.id}).text
        assert "Session discarded." in page and "/log/undrop" in page and _sessions(tmp_path, sub.token) == []
        ended = web.post(f"/p/{sub.token}/log/undrop")
        assert ended.url.path == f"/p/{sub.token}/log" and "In your diary" in unescape(ended.text)
        after = service.load_subscription(tmp_path, sub.token)
        assert _sessions(tmp_path, sub.token) == [post]
        for what in ("outcomes", "plan"):
            assert getattr(after, what) == getattr(before, what), what
        assert {**after.options, "tours_seen": 0} == {**before.options, "tours_seen": 0}  # pages were seen
        # Once; and not after a while, nor when something else was done since.
        assert web.post(f"/p/{sub.token}/log/undrop").status_code == 400
        web.post(f"/p/{sub.token}/log/drop", data={"post": post.id})
        web.clock["now"] += timedelta(minutes=16)
        assert "Session discarded." not in web.get(f"/p/{sub.token}/focus?dropped=1").text
        assert web.post(f"/p/{sub.token}/log/undrop").status_code == 400
        assert _sessions(tmp_path, sub.token) == []


def test_a_session_of_a_minute_says_it_waits_and_is_thrown_away_at_once(tmp_path):
    """The owner's picture of 2 January 2027: a minute, "Session complete!", and no way out but to leave."""
    sub = _plan(tmp_path)
    with _web(tmp_path) as web:
        _timed(web, sub.token, 1)
        page = unescape(web.get(f"/p/{sub.token}/log").text)
        assert _sessions(tmp_path, sub.token) == [] and "Too short to go in your diary by itself." in page
        assert page.count('form="drop-session"') == 2 and "In your diary" not in page
        ended = re.search(r'name="ended" value="([^"]+)"', page).group(1)
        _timed(web, sub.token, 10, finish=False)  # another one runs, the old page still open beside it
        web.post(f"/p/{sub.token}/log/drop", data={"post": "", "ended": "2026-09-29T00:00:00+00:00"})
        assert _options(tmp_path, sub).get("focus")  # a page that is no longer true stops nothing
        web.post(f"/p/{sub.token}/log/drop", data={"post": "", "ended": ended})
        assert _options(tmp_path, sub).get("focus") and "focus_draft" not in _options(tmp_path, sub)
