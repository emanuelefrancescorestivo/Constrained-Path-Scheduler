"""
The first run, lighter (DECISIONS.md D309), after the onboarding a friend of the owner drew: the
half-days in class tapped instead of drawn, the exams ticked or given a name and a day, the plan
shown with a pace that changes it before the student's eyes, and a neuron on the front page that
fades until it is tapped.

What must hold: a half-day is a class with no course's name, busy to the planner and offered as
no exam; the plan shown at each pace is the planner's own, its sessions over no class, its recall
`exam_path`'s and never "100 %"; the pace chosen is the one planned; an exam given its day alone
is kept without an hour made up for it; "I don't know them yet" goes on without a plan and
without an error, while a day that cannot be read as one to plan for is said; and the days the
neuron tells are the memory model's.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_first_run import MORNING, SEMESTER, Clock, _form, _start, _web

from cps import i18n, service
from cps.memory import FSRS_6, Grade


def _tapped(web, *halves: str, **data) -> str:
    answer = web.post(
        "/start",
        data={"tz": "Europe/Rome", "tap": "1", "half": list(halves), **data},
        follow_redirects=False,
    )
    assert answer.status_code == 303, answer.text
    assert answer.headers["location"].endswith("/settings?new=1")  # no drawing in between
    return answer.headers["location"].split("/")[2]


def _exams(web, token: str, *exams: tuple[str, str], **data):
    form = _form(web.get(f"/p/{token}/settings?new=1").text)
    blank = [k for k in form if k.endswith("_name") and not form[k]]
    for key, (name, day) in zip(blank, exams, strict=False):
        form[key], form[key.replace("_name", "_exam")] = name, day
    return web.post(f"/p/{token}/settings", data={**form, "new": "1", **data}, follow_redirects=False)


# --------------------------------------------------------------------------- #
# The half-days
# --------------------------------------------------------------------------- #


def test_half_days_become_classes_with_no_course(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _tapped(web, "0am", "0pm", "3am", "3am")
        kept = service.load_subscription(web.root, token)
        assert [(r["weekday"], r["start"], r["end"], r["kind"]) for r in kept.busy_rows] == [
            (0, "08:30", "12:30", "class"),
            (0, "14:00", "18:00", "class"),
            (3, "08:30", "12:30", "class"),
        ]
        assert service.drawn_courses(kept) == []  # "Class" is no course to give an exam
        assert _exams(web, token, ("Analisi 1", "2027-01-20")).headers["location"].endswith("/start/plan")
        kept = service.load_subscription(web.root, token)
        assert len(kept.busy_rows) == 3 and {r["kind"] for r in kept.busy_rows} == {"class"}
        # Given its course's name on the calendar, it is one.
        named = service.revise_subscription(
            kept, busy_rows=[{**kept.busy_rows[0], "label": "Fisica 2"}], now=MORNING
        )
        assert service.drawn_courses(named) == ["Fisica 2"]


@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_a_class_with_no_name_is_no_course_in_any_language(lang):
    with i18n.use(lang):
        rows = service.half_day_rows(["6pm"])
        made = service.start_subscription(tz="Europe/Rome", now=MORNING, draw=True, halves=["6pm"])
    assert rows[0]["weekday"] == service.WEEKDAY_NAMES[6] and rows[0]["label"]
    assert service.drawn_courses(made) == []


@pytest.mark.parametrize("junk", ["7am", "am", "", "0xx", "-1am", "0am;"])
def test_what_is_no_half_day_is_refused(junk):
    with pytest.raises(service.InvalidInput):
        service.half_day_rows([junk])


def test_no_half_day_tapped_is_a_week_without_classes(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        kept = service.load_subscription(web.root, _tapped(web))
        assert kept.busy_rows == () and service.first_run(kept)["step"] == "exams"


# --------------------------------------------------------------------------- #
# The exams
# --------------------------------------------------------------------------- #


def test_an_exam_given_its_day_alone_has_no_hour_made_up(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _tapped(web, "1am")
        _exams(web, token, ("Analisi 1", "2027-01-20"), ("Fisica 2", "2027-02-02"))
        kept = service.load_subscription(web.root, token)
        assert [(s["name"], s["exam"]) for s in kept.subjects] == [
            ("Analisi 1", "2027-01-20 00:00"),
            ("Fisica 2", "2027-02-02 00:00"),
        ]
        # Nothing is planned on the day itself.
        last = max(s.end for s in service.PlanReport.from_dict(kept.plan).sessions if "Analisi" in s.title)
        assert datetime.fromisoformat(last).date() < date(2027, 1, 20)
        # Shown again as a day, and in Settings with the day alone.
        again = unescape(web.get(f"/p/{token}/settings?new=1").text)
        assert 'type="date" value="2027-01-20"' in again
        shown = unescape(web.get(f"/p/{token}/settings/exams").text)
        assert "20 Jan 2027" in shown and "20 Jan 2027, 00:00" not in shown


def test_an_exam_of_the_timetable_is_left_out_by_its_tick(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        page = web.get(f"/p/{token}/settings?new=1").text
        ticked = re.findall(r'name="(s\d+)_keep" value="1" checked', page)
        assert len(ticked) == 6
        form = {**_form(page), "new": "1"}
        out = next(k for k in ticked if form[f"{k}_name"] == "Algebra 3")
        del form[f"{out}_keep"]
        web.post(f"/p/{token}/settings", data=form)
        names = [s["name"] for s in service.load_subscription(web.root, token).subjects]
        assert len(names) == 5 and "Algebra 3" not in names
        # Offered again, not ticked, if the student comes back.
        again = web.get(f"/p/{token}/settings?new=1").text
        assert "Algebra 3" in again and len(re.findall(r'_keep" value="1" checked', again)) == 5


def test_not_knowing_the_exams_yet_goes_on_and_a_wrong_day_is_said(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _tapped(web, "0am")
        past = _exams(web, token, ("Analisi 1", "2025-01-20"))
        assert past.status_code == 400 and 'value="Analisi 1"' in past.text  # kept as typed
        nameless = _exams(web, token, ("Analisi 1", ""))
        assert nameless.status_code == 400 and "give the exam's date" in unescape(nameless.text)
        # No plan to show and none to promise: Moodle, then Today.
        answer = _exams(web, token, skip="1")
        assert answer.headers["location"] == f"/p/{token}/start/moodle"
        answer = web.get(f"/p/{token}/start/plan", follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/moodle"
        answer = web.post(f"/p/{token}/start/moodle", data={"skip": "1"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}"
        assert web.get(f"/p/{token}").status_code == 200


# --------------------------------------------------------------------------- #
# The plan, and its pace
# --------------------------------------------------------------------------- #


def _plan():
    made = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=MORNING)
    return service.begin_first_run(made)


def test_the_plan_shown_at_each_pace_is_the_planner_s():
    sub = _plan()
    view = service.first_plan_view(sub, MORNING)
    assert [p["key"] for p in view["paces"]] == ["light", "normal", "intense"]
    assert [p["chosen"] for p in view["paces"]] == [False, True, False]
    assert view["today"] and [d["date"] for d in view["days"]] == [29, 30, 1, 2, 3, 4, 5]
    end = MORNING + timedelta(days=7)
    for pace in view["paces"]:
        made = service.set_pace(sub, pace["key"], MORNING)
        assert made.options["blocks_per_day"] == pace["blocks"]
        plan = service.PlanReport.from_dict(made.plan)
        near = [s for s in plan.sessions if datetime.fromisoformat(s.start) < end.replace(hour=0)]
        assert pace["sessions"] == len(near) == sum(b["study"] for b in pace["boxes"])
        assert pace["total"] == len(plan.sessions) and pace["clear"]
        said = [service.exam_path(made, s.name, MORNING)["planned"] for s in plan.subjects]
        assert pace["recall"] == (min(95, min(said)), min(95, max(said)))
        assert pace["recall"][1] <= service.RECALL_SAID < 100
    light, normal, intense = view["paces"]
    assert light["sessions"] < normal["sessions"] and light["recall"][0] < normal["recall"][0]
    # Three a day are more hours a week, or they were two under another name (AUDIT 284).
    assert [p["up_to"] for p in view["paces"]] == [15.0, 15.0, 27.0]
    assert intense["total"] > normal["total"] and intense["recall"][0] >= normal["recall"][0]


def test_a_pace_has_the_hours_it_takes_and_the_student_s_own_stay_theirs():
    """AUDIT 284: "Intense", three sessions a day, kept to the 15 hours a week of two; begun two weeks
    before the exams it was the same plan, and the page said that no more was needed."""
    late = datetime(2027, 1, 11, 8, 0, tzinfo=UTC)
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=late)
    light, normal, intense = service.first_plan_view(sub, late)["paces"]
    assert light["left"] > normal["left"] > intense["left"]  # weeks of lectures with no self-test
    assert not intense["same"] and intense["sessions"] > normal["sessions"]
    chosen = service.set_pace(sub, "intense", late)
    assert (chosen.options["blocks_per_day"], chosen.options["preferences"]["weekly_hours"]) == (3, 27.0)
    # And back: the hours were the pace's, not the student's.
    back = service.set_pace(chosen, "normal", late)
    assert (back.options["blocks_per_day"], back.options["preferences"]["weekly_hours"]) == (2, 15.0)
    # Hours they wrote are kept at any pace; a plan with no more to give at them says nothing false.
    wrote = service.revise_subscription(sub, preferences={"weekly_hours": 9.0}, now=late)
    paces = service.first_plan_view(wrote, late)["paces"]
    assert [p["up_to"] for p in paces] == [9.0] * 3
    kept = service.set_pace(wrote, "intense", late)
    assert kept.options["preferences"]["weekly_hours"] == 9.0
    # Two days off: three sessions of an hour and a half on five days.
    rested = service.revise_subscription(sub, preferences={"rest_days": ["Sat", "Sun"]}, now=late)
    assert service.set_pace(rested, "intense", late).options["preferences"]["weekly_hours"] == 22.5


def test_a_session_over_a_class_would_not_be_called_clear():
    """The page says "not one session over a class" from what it draws, not on trust."""
    sub = _plan()
    plan = service.PlanReport.from_dict(sub.plan)
    assert service._pace_week(sub, plan, date(2026, 9, 29))["clear"]
    first = plan.sessions[0]
    lab = replace(plan.events[0], start=first.start, end=first.end, summary="Lab", source="calendar")
    assert not service._pace_week(sub, replace(plan, events=(*plan.events, lab)), date(2026, 9, 29))["clear"]


def test_the_week_is_drawn_as_a_calendar_whose_words_keep_their_size(tmp_path):
    """D356: drawn to scale with the page, its letters were 22 pixels high on a laptop, with one hour named,
    boxes that touched and one three-coloured square for every course."""
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        _exams(web, token)
        page = unescape(web.get(f"/p/{token}/start/plan").text)
        view = service.first_plan_view(service.load_subscription(web.root, token), MORNING)
        week = page[page.index('<section class="card fp-view fp-normal">') :]
        week = week[: week.index("</section>")]
        boxes = view["paces"][1]["boxes"]
        assert "viewBox" not in week and week.count('class="is-today"') == 1
        first, last = view["hours"]
        assert view["marks"][0] == first and len(view["marks"]) >= 4 and view["marks"][-1] <= last
        said = re.findall(r'<text x="33"[^>]*>(\d\d:00)</text>', week)
        assert said == [f"{h:02d}:00" for h in view["marks"]]
        # A box for each, those of study named and edged in their course's colour; the key names each once.
        assert week.count('class="fp-fill"') == len(boxes)
        assert week.count('class="fp-edge"') == sum(b["study"] for b in boxes) > 0
        key = week[week.index('class="fp-key"') :]
        for course, color in {(b["course"], b["color"]) for b in boxes if b["study"]}:
            assert key.count(f'c{color % 7}"></i>{course}</li>') == 1
        assert "Classes and busy times" in key
    # An hour's height keeps a short day from being a strip and a long one from being a wall.
    assert 18 <= view["hour"] <= 44 and 150 <= view["hour"] * (last - first) <= 460
    assert [d["off"] for d in view["days"]] == [False] * 5 + [True, False]  # Sunday, unless told otherwise


def test_a_course_s_name_in_a_box_ends_at_a_word():
    for name, said in (
        ("Analysis 1", "Analysis 1"),
        ("Computer Programming 1", "Computer…"),
        ("Droit des obligations", "Droit des…"),
        ("Microeconomics", "Microecono…"),
    ):
        assert service._in_a_box(name) == said and len(said) <= 11


def test_the_pace_chosen_is_planned_and_the_week_can_be_corrected_under_it(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        _exams(web, token)
        page = unescape(web.get(f"/p/{token}/start/plan").text)
        assert page.count('class="fp-week"') == 3 and 'id="pace-normal" data-blocks="2" checked' in page
        assert "not one session over a class" in page and "Your week, as the plan sees it" in page
        assert "not a promise" in page and " style=" not in page
        before = service.load_subscription(web.root, token)
        # The sentence (D154), under the plan it changes: back to the plan, made again.
        inner = page[page.index('class="fp-adjust"') :]
        form = _form(inner[: inner.index("</form>")])
        assert form["back"] == "plan"
        answer = web.post(
            f"/p/{token}/settings",
            data={**form, "wake": "10:00", "q0_days": ["Monday"]},
            follow_redirects=False,
        )
        assert answer.headers["location"] == f"/p/{token}/start/plan"
        after = service.load_subscription(web.root, token)
        assert after.options["wake"] == "10:00" and len(after.busy_rows) == len(before.busy_rows) + 1
        assert [s["name"] for s in after.subjects] == [s["name"] for s in before.subjects]
        # A mistake in it is said there, with what was chosen.
        wrong = web.post(f"/p/{token}/settings", data={**form, "wake": "22:00", "bed": "22:30"})
        assert wrong.status_code == 400
        assert "Here is your plan" in wrong.text and '<details class="fp-adjust" open>' in wrong.text
        web.post(f"/p/{token}/start/plan", data={"pace": "light"})
        kept = service.load_subscription(web.root, token)
        assert kept.options["blocks_per_day"] == 1 and service.first_run(kept)["step"] == "moodle"
        assert web.post(f"/p/{token}/start/plan", data={"pace": "frantic"}).status_code == 400


def test_the_class_link_s_courses_wait_for_their_day_alone(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        maker = _start(web).split("/")[2]
        service.update_subscription(
            web.root,
            maker,
            lambda now: service.save_course_topics(
                web.root, now, 0, "Week 1: sets\nWeek 2: maps", share=False
            ),
        )
        code = service.make_class_link(web.root, service.load_subscription(web.root, maker))
        course = service.class_page_view(web.root, code)["courses"][0]["course"]
        token = _tapped(web, "0am", **{"class": code})
        page = unescape(web.get(f"/p/{token}/settings?new=1").text)
        assert f"<b>{course}</b>" in page and "Setting up, step 2 of 6" in page
        # Left without a day, it is left out; nothing is guessed.
        _exams(web, token, ("Analisi 1", "2027-01-20"))
        assert [s["name"] for s in service.load_subscription(web.root, token).subjects] == ["Analisi 1"]


# --------------------------------------------------------------------------- #
# The front page's neuron
# --------------------------------------------------------------------------- #


def test_the_neuron_tells_the_model_s_own_days(tmp_path):
    state, days = FSRS_6.initial_state(Grade.GOOD), []
    for _again in range(4):
        days.append(round(FSRS_6.interval(state.stability)))
        state = FSRS_6.review(state, days[-1], Grade.GOOD)
    assert service.firing_days() == days == [2, 11, 46, 163]
    with _web(tmp_path, Clock(MORNING), accounts=True) as web:
        home = unescape(web.get("/").text)
        for n in days:
            assert f"{n} days" in home
        assert "data-fire-tap" in home and home.count("data-fire-say=") == 5
        assert "Monday's lecture" in unescape(home) and "data-fire-bar" in home  # it says what it is (D314)
        # Signed in, the first question alone: no pitch, no neuron, one heading.
        web.post("/account/signup", data={"email": "alex@example.org", "password": "a long walk in the park"})
        start = unescape(web.get("/").text)
        assert "data-fire" not in start and 'id="story"' not in start and start.count("<h1") == 1
        assert "Which exams do you have?" in start and 'name="s0_exam" type="date"' in start  # D357
