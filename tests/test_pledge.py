"""
The pledge that ends the first run (DECISIONS.md D227), after Symmetry's "make a promise to
yourself". What must hold: the number promised is the plan's own sessions for the week from
now, or next week's when none is left; when to start is the plan's own moments (now for the
timer's shortest length, its next session later today, its first tomorrow, after a class when
one ends just before it); signing keeps the week, the sessions, the moment and the start; the
week after, Today says how it went on its first days, counting from the signature, the plan's
reported sessions and the diary's once each, without reproach; "Start now" opens Focus; the
pledge's one claim is a checked source's; the page works without its script, one tap signing.

Since D419 (the owner: "l'avvio accorciato") it does not end the first run any more: Today asks for the
first one from the third day, once.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from itertools import pairwise
from pathlib import Path

import pytest
from test_tips import _numbers, entries

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
MONDAY = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)  # 08:00 in Paris
PARIS = service.ZoneInfo("Europe/Paris")


def _plan(now=MONDAY):
    return service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=now,
    )


def _planned(sub, first, last):
    """The plan's sessions starting in [first, last), local."""
    return [s for s in service.progress_sessions(sub) if s.planned and first <= s.start < last]


def test_the_number_is_the_plan_s_sessions_left_this_week():
    sub = _plan()
    view = service.pledge_view(sub, MONDAY)
    local = MONDAY.astimezone(PARIS)
    sunday_end = datetime(2026, 10, 5, tzinfo=PARIS)
    assert view["sessions"] == len(_planned(sub, local, sunday_end)) > 0
    assert view["week"] == "2026-09-28" and view["this_week"] and view["signed"] is None
    first = view["starts"][0]
    assert first["key"] == "now" and f"{service.PLEDGE_START_MINUTES} minutes" in first["label"]
    assert service.PLEDGE_START_MINUTES in service.FOCUS_GOALS  # a length the timer offers
    assert [s["key"] for s in view["starts"]] == [
        k for k in service.PLEDGE_STARTS if k in {s["key"] for s in view["starts"]}
    ]


def test_a_sunday_evening_pledges_next_week():
    sub = _plan()
    sunday = datetime(2026, 10, 4, 20, 30, tzinfo=UTC)  # 22:30 in Paris
    view = service.pledge_view(sub, sunday)
    assert view["week"] == "2026-10-05" and not view["this_week"]
    monday, next_monday = datetime(2026, 10, 5, tzinfo=PARIS), datetime(2026, 10, 12, tzinfo=PARIS)
    assert view["sessions"] == len(_planned(sub, monday, next_monday))


def test_when_to_start_is_the_plan_s_own_moments():
    sub = _plan()
    plan = service.PlanReport.from_dict(sub.plan)
    view = service.pledge_view(sub, MONDAY)
    local = MONDAY.astimezone(PARIS)
    upcoming = sorted(
        (s for s in plan.sessions if datetime.fromisoformat(s.start) > MONDAY), key=lambda s: s.start
    )
    labels = {s["key"]: s["label"] for s in view["starts"]}
    today = [s for s in upcoming if datetime.fromisoformat(s.start).astimezone(PARIS).date() == local.date()]
    if today:
        start = datetime.fromisoformat(today[0].start).astimezone(PARIS)
        assert f"{start:%H:%M}" in labels["later"] and today[0].subject in labels["later"]
    else:
        assert "later" not in labels
    tomorrow = [
        s
        for s in upcoming
        if datetime.fromisoformat(s.start).astimezone(PARIS).date() == local.date() + timedelta(days=1)
    ]
    assert bool(tomorrow) == ("tomorrow" in labels)
    if tomorrow:
        start = datetime.fromisoformat(tomorrow[0].start).astimezone(PARIS)
        after = service._after_class(plan, start)
        if after:
            assert labels["tomorrow"] == f"Tomorrow after {after}"
        else:
            assert f"{start:%H:%M}" in labels["tomorrow"]


def test_after_a_class_is_a_class_that_ends_just_before():
    sub = _plan()
    plan = service.PlanReport.from_dict(sub.plan)
    lecture = next(e for e in plan.events if e.source == "calendar")
    end = datetime.fromisoformat(lecture.end).astimezone(PARIS)
    assert service._after_class(plan, end + timedelta(minutes=30)) == service.course_of(lecture.summary)
    late = end + timedelta(minutes=service.PLEDGE_AFTER_CLASS + 1)
    found = service._after_class(plan, late)
    assert found != service.course_of(lecture.summary) or any(
        timedelta(0)
        <= late - datetime.fromisoformat(e.end).astimezone(PARIS)
        <= timedelta(minutes=service.PLEDGE_AFTER_CLASS)
        for e in plan.events
        if e.source == "calendar"
    )


def test_a_weekend_with_nothing_planned_offers_the_next_session_on_its_day():
    """AUDIT 300: on a Saturday, with the plan's sessions from Monday, "Start now" was all there was."""
    sub = _plan()
    starts = sorted(datetime.fromisoformat(s.start) for s in service.PlanReport.from_dict(sub.plan).sessions)
    days = [t.astimezone(PARIS).date() for t in starts]
    after = starts[next(i for i, (a, b) in enumerate(pairwise(days), 1) if (b - a).days > 2)]
    at = after - timedelta(days=2)
    view = service.pledge_view(sub, at)
    assert [s["key"] for s in view["starts"]] == ["now", "next"]
    said, there = view["starts"][1]["label"], after.astimezone(PARIS)
    assert said.startswith(f"{there:%A} at {there:%H:%M} · ")
    assert service.sign_pledge(sub, "next", at).options["pledge"]["start"] == "next"


def test_signing_keeps_the_pledge_and_refuses_a_start_not_offered():
    sub = _plan()
    signed = service.sign_pledge(sub, "now", MONDAY)
    pledge = signed.options["pledge"]
    view = service.pledge_view(sub, MONDAY)
    assert pledge == {
        "week": "2026-09-28",
        "sessions": view["sessions"],
        "signed": "2026-09-28T06:00:00+00:00",
        "start": "now",
    }
    assert service.pledge_view(signed, MONDAY)["signed"] == pledge
    assert signed.options["pledges"] == [pledge]
    again = service.sign_pledge(signed, "now", MONDAY + timedelta(hours=1))
    assert len(again.options["pledges"]) == 1  # a week has one pledge, the last signed
    with pytest.raises(service.InvalidInput):
        service.sign_pledge(sub, "someday", MONDAY)


def test_the_week_after_today_says_how_it_went_from_the_signature(tmp_path):
    sub = service.sign_pledge(_plan(), "now", MONDAY)
    service.save_subscription(tmp_path, sub)
    promised = sub.options["pledge"]["sessions"]
    monday = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)
    nothing = service.pledge_result(tmp_path, sub, monday)
    assert nothing == {"sessions": promised, "done": 0, "kept": False}
    plan = service.PlanReport.from_dict(sub.plan)
    week_end = datetime(2026, 10, 5, tzinfo=PARIS)
    for s in [s for s in plan.sessions if datetime.fromisoformat(s.start) < week_end][:promised]:
        sub = service.report_session(sub, service.session_id(s), "done", now=datetime.fromisoformat(s.end))
    kept = service.pledge_result(tmp_path, sub, monday)
    assert kept["done"] >= promised and kept["kept"]
    # Said on the new week's first days only, and never for a week without a pledge.
    assert service.pledge_result(tmp_path, sub, monday + timedelta(days=service.PLEDGE_SAID_DAYS)) is None
    assert service.pledge_result(tmp_path, sub, monday + timedelta(days=7)) is None


def test_the_one_claim_is_its_source_s():
    found = entries()[service.PLEDGE_SOURCE]
    assert found["status"] == "checked"
    stated = _numbers(re.sub(r"\d{4}-\d{2}-\d{2}", " ", found["checked against"]))
    for n in _numbers(service.PLEDGE_WHY):
        assert any(abs(x - n) <= 0.05 * n for x in stated), n


def _web(tmp_path, at):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_a_first_run_left_on_the_pledge_still_ends_on_it_and_start_now_opens_focus(tmp_path):
    # Whoever was at this step when D419 took it out of the first run finds it where they left it.
    sub = service.first_run_at(service.begin_first_run(_plan()), "pledge")
    service.save_subscription(tmp_path, sub)
    web = _web(tmp_path, MONDAY)
    page = unescape(web.get(f"/p/{sub.token}/start/pledge").text)
    assert "A promise to yourself" in page and 'data-hold="1500"' in page
    # D356: the page opens on the plan's own moment, not on now, and "Not now" is an answer to it.
    first = next(s["key"] for s in service.pledge_view(sub, MONDAY)["starts"] if s["key"] != "now")
    assert re.findall(r'name="start" value="(\w+)" checked', page) == [first]
    assert re.search(r'<button type="submit" form="pledge-later"[^>]*><span><b>Not now</b>', page)
    later = page[page.index('<form id="pledge-later"') :].split("</form>")[0]
    assert f'action="/p/{sub.token}/start/pledge"' in later and 'name="skip" value="1"' in later
    assert ">Sign</span>" in page  # without the script one tap signs; the script asks to hold
    assert "Gollwitzer &amp; Sheeran" in page or "Gollwitzer & Sheeran" in page
    answer = web.post(f"/p/{sub.token}/start/pledge", data={"start": "now"}, follow_redirects=False)
    assert answer.headers["location"] == f"/p/{sub.token}/focus"
    after = service.load_subscription(tmp_path, sub.token)
    assert after.options["pledge"]["start"] == "now"
    assert after.options["focus"]["goal"] == service.PLEDGE_START_MINUTES
    assert service.first_run(after)["step"] == "today"


def test_the_first_promise_waits_for_the_third_day_and_is_asked_once(tmp_path):
    sub = service.first_run_at(service.begin_first_run(_plan()), "today")
    days = {n: MONDAY + timedelta(days=n) for n in (0, 1, 2, 5)}
    asked = {n: service.promise_ask(sub, at) for n, at in days.items()}
    assert asked[0] is None and asked[1] is None
    assert asked[2]["sessions"] == service.pledge_view(sub, days[2])["sessions"] > 0 and asked[5]
    # Signed, or put off, it does not come again; a plan whose first run asked it, or with none, never has it.
    assert service.promise_ask(service.sign_pledge(sub, "now", days[2]), days[2]) is None
    assert service.promise_ask(service.promise_put_off(sub, days[2]), days[5]) is None
    # Nor on a day that has had its question already.
    answered = service.answer_fit(sub, "week", False, days[2])
    assert service.promise_ask(answered, days[2]) is None and service.promise_ask(answered, days[5])
    assert service.promise_ask(_plan(), days[2]) is None
    before = {**sub.options["first_run"]}
    before.pop("promise")
    asked_then = service.replace(sub, options={**sub.options, "first_run": before})
    assert service.promise_ask(asked_then, days[2]) is None
    assert service.promise_put_off(asked_then) is asked_then


def test_today_asks_for_it_and_not_now_is_an_answer(tmp_path):
    sub = service.finish_first_run(service.first_run_at(service.begin_first_run(_plan()), "today"))
    service.save_subscription(tmp_path, sub)
    early = unescape(_web(tmp_path, MONDAY).get(f"/p/{sub.token}").text)
    assert "promise-card" not in early
    web = _web(tmp_path, MONDAY + timedelta(days=2))
    page = unescape(web.get(f"/p/{sub.token}").text)
    card = page[page.index("promise-card") :].split("</form>")[0]
    assert "This week has" in card and f'href="/p/{sub.token}/pledge"' in card and "Not now" in card
    gone = web.post(f"/p/{sub.token}/promise/later", follow_redirects=False)
    assert gone.headers["location"] == f"/p/{sub.token}"
    assert "promise-card" not in web.get(f"/p/{sub.token}").text
    assert web.post("/p/" + "x" * 32 + "/promise/later").status_code == 404


def test_a_start_later_goes_to_today_and_a_wrong_one_says_why(tmp_path):
    sub = service.first_run_at(service.begin_first_run(_plan()), "pledge")
    service.save_subscription(tmp_path, sub)
    # The day before a session of the plan, so that "tomorrow" is offered.
    plan = service.PlanReport.from_dict(sub.plan)
    starts = sorted(datetime.fromisoformat(s.start) for s in plan.sessions)
    at = max(next(t for t in starts if t > MONDAY) - timedelta(days=1), MONDAY)
    web = _web(tmp_path, at)
    wrong = web.post(f"/p/{sub.token}/start/pledge", data={"start": "someday"}, follow_redirects=False)
    assert wrong.status_code == 400 and "choose when you will start" in unescape(wrong.text)
    assert service.first_run(service.load_subscription(tmp_path, sub.token))["step"] == "pledge"
    later = next(s["key"] for s in service.pledge_view(sub, at)["starts"] if s["key"] != "now")
    answer = web.post(f"/p/{sub.token}/start/pledge", data={"start": later}, follow_redirects=False)
    assert answer.headers["location"] == f"/p/{sub.token}"
    assert "focus" not in service.load_subscription(tmp_path, sub.token).options


def test_today_says_last_week_s_pledge_and_leads_to_this_week_s(tmp_path):
    sub = service.finish_first_run(service.sign_pledge(_plan(), "now", MONDAY))
    service.save_subscription(tmp_path, sub)
    monday = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)
    web = _web(tmp_path, monday)
    web.post(f"/p/{sub.token}/week/not-now")  # what the week holds is asked before it (D414)
    today = unescape(web.get(f"/p/{sub.token}").text)
    assert "Last week's pledge" in today and f'href="/p/{sub.token}/pledge"' in today
    page = unescape(web.get(f"/p/{sub.token}/pledge").text)
    assert "This week I study" in page and f'action="/p/{sub.token}/pledge"' in page
    answer = web.post(f"/p/{sub.token}/pledge", data={"start": "now"}, follow_redirects=False)
    assert answer.headers["location"] == f"/p/{sub.token}/focus"
    signed = unescape(web.get(f"/p/{sub.token}/pledge").text)
    assert "Signed:" in signed and "Hold to sign" not in signed
