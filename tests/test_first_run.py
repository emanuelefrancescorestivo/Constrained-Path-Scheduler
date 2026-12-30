"""
A new student's first run (DECISIONS.md D107), lighter since D309: the account and the week;
the exams, the plan itself, Moodle, the first session with its promise; Today with Spark's one
line and, since D170, the tour; the first session's summary; then the question about reminders
and, now that there is a session to share, who is studying, the classmates and who sees the
sessions. What must hold: every step can be skipped and leads to the next; a class link opened
before the plan existed is offered at the class step, which only then comes before the first
session; the default chosen for sessions is the diary's; a plan made before D107, and a new
semester, go as they went; and the first day's short session is not offered again once a
session is logged that day (AUDIT 90). The plan's page is in tests/test_first_plan.py.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = ROOT / "examples" / "sample-semester.ics"
EVENING = datetime(2026, 9, 29, 20, 0, tzinfo=UTC)  # 22:00 in Paris: nothing left that day
MORNING = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris, a Tuesday


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _web(tmp_path, clock, **extra):
    config = Config(
        store=tmp_path, clock=clock, background=False, sweep_every=None, remind_every=None, **extra
    )
    client = TestClient(create_app(config))
    client.root = tmp_path
    return client


def _start(web, **data) -> str:
    files = {"file": ("t.ics", SEMESTER.read_bytes(), "text/calendar")}
    answer = web.post("/start", data={"tz": "Europe/Paris", **data}, files=files, follow_redirects=False)
    assert answer.status_code == 303, answer.text
    return answer.headers["location"]


def _form(html: str) -> dict:
    """Setting up's form as a browser submits it untouched (checkboxes ticked only)."""
    form: dict = {}
    for tag in re.findall(r"<input[^>]*>", html):
        name = re.search(r'name="([^"]+)"', tag)
        if not name:
            continue
        value = re.search(r'value="([^"]*)"', tag)
        if 'type="checkbox"' in tag:
            if " checked" in tag:
                form.setdefault(name.group(1), []).append(unescape(value.group(1)))
            continue
        if 'type="radio"' in tag:  # only the chosen one is sent
            if " checked" in tag:
                form[name.group(1)] = unescape(value.group(1))
            continue
        form[name.group(1)] = unescape(value.group(1)) if value else ""
    for name, body in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', html, re.S):
        chosen = re.search(r'<option(?: value="([^"]*)")? selected>([^<]*)', body)
        form[name] = (chosen.group(2) if chosen.group(1) is None else chosen.group(1)) if chosen else ""
    return form


def _courses(web, token: str) -> str:
    page = web.get(f"/p/{token}/settings?new=1").text
    answer = web.post(f"/p/{token}/settings", data={**_form(page), "new": "1"}, follow_redirects=False)
    assert answer.status_code == 303, answer.text
    return answer.headers["location"]


ALEX = {"handle": "alex", "university": "Politecnico di Torino", "year": "2", "old_enough": "1"}


def test_a_plan_made_on_the_home_page_begins_its_first_run():
    made = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=MORNING)
    assert service.first_run(made) is None  # a plan made before D107 has none
    begun = service.begin_first_run(made, "Ab3_dE-fG9hK")
    assert service.first_run(begun) == {"step": "exams", "class": "Ab3_dE-fG9hK"}
    assert service.first_run(service.begin_first_run(made, "../../etc"))["class"] == ""  # not a code
    assert service.share_default(begun) == "followers"
    with pytest.raises(service.InvalidInput):
        service.set_share_default(begun, "the world")
    over = service.finish_first_run(service.first_run_at(begun, "today"))
    # Its end leaves Today's tour to show (D170; before, it was marked seen: AUDIT 116).
    assert service.first_run(over) is None and "today" not in service.tours_seen(over)
    assert service.first_run_at(made, "class") == made  # no first run: nothing to move


def test_the_first_run_goes_step_by_step_to_today(tmp_path):
    clock = Clock(EVENING)
    with _web(tmp_path, clock) as web:
        where = _start(web)
        token = where.split("/")[2]
        # D309: five steps, the week done; the exams are ticked, nothing else is asked with them.
        assert where == f"/p/{token}/settings?new=1"
        exams = unescape(web.get(where).text)
        assert "Which exams do you have?" in exams and "Setting up, step 2 of 5" in exams
        assert "Go on" in exams and "Your week, as the plan sees it" not in exams
        assert _courses(web, token) == f"/p/{token}/start/plan"
        plan = unescape(web.get(f"/p/{token}/start/plan").text)
        assert "Here is your plan" in plan and "Setting up, step 3 of 5" in plan
        answer = web.post(f"/p/{token}/start/plan", data={"pace": "normal"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/moodle"  # D216
        moodle = unescape(web.get(f"/p/{token}/start/moodle").text)
        assert "Are your courses on Moodle?" in moodle and "Setting up, step 4 of 5" in moodle
        answer = web.post(f"/p/{token}/start/moodle", data={"skip": "1"}, follow_redirects=False)
        # D227: the pledge last, the plan's sessions this week and when to start; "Not now" skips it.
        # Without a class link, no page about the class before it (D309).
        assert answer.headers["location"] == f"/p/{token}/start/pledge"
        pledge = unescape(web.get(f"/p/{token}/start/pledge").text)
        assert "A promise to yourself" in pledge and "Setting up, step 5 of 5" in pledge
        answer = web.post(f"/p/{token}/start/pledge", data={"skip": "1"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}"
        today = unescape(web.get(f"/p/{token}").text)
        # Spark's one line, the tour of Today (D170), and the first day's short session.
        assert "Your plan is ready. One session today is enough" in today and 'id="tour"' in today
        assert 'class="nx-main first-day"' in today and "Your first day · 25 minutes" in today
        # The session, timed, then its summary: the diary's page, with the default chosen.
        web.post(f"/p/{token}/focus/start", data={"course": "Algebra 3", "goal": "25"})
        clock.now = EVENING + timedelta(minutes=26)
        assert (
            web.post(f"/p/{token}/focus/finish", follow_redirects=False).headers["location"]
            == f"/p/{token}/log"
        )
        log = unescape(web.get(f"/p/{token}/log").text)
        assert "First session done!" in log and "Day 1" in log
        saved = web.post(
            f"/p/{token}/log",
            data={"course": "Algebra 3", "minutes": "26", "effort": "5", "progress": "3", "visibility": "me"},
            follow_redirects=False,
        )
        assert saved.headers["location"] == f"/p/{token}/start/remind"
        remind = unescape(web.get(f"/p/{token}/start/remind").text)
        assert "Same time tomorrow?" in remind and f'data-save="/p/{token}/push?then=first-run"' in remind
        # Until it is answered, Today asks; and the first day's session is not offered again.
        today = unescape(web.get(f"/p/{token}").text)
        assert "Your first session is done" in today and 'class="nx-main first-day"' not in today
        answer = web.post(f"/p/{token}/start/remind", data={"answer": "later"}, follow_redirects=False)
        # D309: now that there is a session to share, the people: who is studying, then the
        # classmates, then who sees the sessions; the bar of steps is over.
        assert answer.headers["location"] == f"/p/{token}/start/you"
        you = unescape(web.get(f"/p/{token}/start/you").text)
        assert "Who’s studying?" in you and "formnovalidate" in you and "Setting up, step" not in you
        answer = web.post(f"/p/{token}/start/you", data=ALEX, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/class"
        assert service.profile_of(web.root, token)["handle"] == "alex"
        assert "Study with your class" in unescape(web.get(f"/p/{token}/start/class").text)
        answer = web.post(f"/p/{token}/start/class", follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/sharing"
        sharing = unescape(web.get(f"/p/{token}/start/sharing").text)
        assert "Who sees your sessions?" in sharing and 'value="followers" checked' in sharing
        answer = web.post(
            f"/p/{token}/start/sharing", data={"visibility": "everyone"}, follow_redirects=False
        )
        assert answer.headers["location"] == f"/p/{token}"
        after = unescape(web.get(f"/p/{token}").text)
        assert "Your first session is done" not in after and "Your plan is ready" not in after
        assert 'value="everyone" checked' in unescape(web.get(f"/p/{token}/log").text)
        # Answered, none of it comes back.
        for step in ("you", "class", "sharing", "moodle"):
            there = web.get(f"/p/{token}/start/{step}", follow_redirects=False)
            assert there.headers["location"] == f"/p/{token}", step


def test_every_step_can_be_skipped(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        _courses(web, token)
        web.post(f"/p/{token}/start/plan")  # no pace said: the one it has
        web.post(f"/p/{token}/start/moodle", data={"skip": "1"})
        assert service.first_run(service.load_subscription(web.root, token))["step"] == "pledge"
        web.post(f"/p/{token}/start/pledge", data={"skip": "1"})
        state = service.first_run(service.load_subscription(web.root, token))
        assert state is not None and state["step"] == "today"
        assert "pledge" not in service.load_subscription(web.root, token).options
        # The people's questions, passed once, are passed for good (D309).
        answer = web.post(f"/p/{token}/start/remind", data={"answer": "later"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/you"
        answer = web.post(f"/p/{token}/start/you", data={"skip": "1"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}" and service.profile_of(web.root, token) is None
        again = web.get(f"/p/{token}/start/you", follow_redirects=False)
        assert again.headers["location"] == f"/p/{token}"


def test_the_class_page_without_a_handle_says_where_to_choose_one(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        mates = unescape(web.get(f"/p/{token}/start/class").text)
        assert "choose a handle</a> first" in mates and f'href="/p/{token}/start/you"' in mates
        sharing = unescape(web.get(f"/p/{token}/start/sharing").text)
        assert "Until you choose a handle, your sessions stay in your diary" in sharing


def test_a_handle_chosen_from_the_class_step_comes_back_to_it(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        web.post(f"/p/{token}/start/you", data={"skip": "1"})
        _courses(web, token)
        answer = web.post(f"/p/{token}/start/you", data=ALEX, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/class"


def test_a_wrong_profile_shows_the_step_again(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        answer = web.post(f"/p/{token}/start/you", data={**ALEX, "handle": "x"})
        assert answer.status_code == 400 and "Who’s studying?" in unescape(answer.text)


def test_the_class_step_offers_classmates_to_follow(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        mate = _start(web).split("/")[2]
        web.post(f"/p/{mate}/start/you", data={**ALEX, "handle": "giulia"})
        token = _start(web).split("/")[2]
        web.post(f"/p/{token}/start/you", data=ALEX)
        _courses(web, token)
        page = unescape(web.get(f"/p/{token}/start/class").text)
        assert "@giulia" in page and f'action="/p/{token}/u/giulia/follow"' in page
        assert f'name="next" value="/p/{token}/start/class"' in page
        answer = web.post(
            f"/p/{token}/u/giulia/follow", data={"next": f"/p/{token}/start/class"}, follow_redirects=False
        )
        assert answer.headers["location"] == f"/p/{token}/start/class"
        followed = unescape(web.get(f"/p/{token}/start/class").text)
        assert f'action="/p/{token}/u/giulia/follow"' not in followed


def test_a_class_link_opened_before_the_plan_brings_the_class(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        maker = _start(web).split("/")[2]
        web.post(f"/p/{maker}/start/you", data=ALEX)
        lines = "\n".join(f"Week {n}: topic {n}" for n in range(1, 5))
        service.update_subscription(
            web.root, maker, lambda now: service.save_course_topics(web.root, now, 0, lines, share=False)
        )
        code = service.make_class_link(web.root, service.load_subscription(web.root, maker))
        public = unescape(web.get(f"/c/{code}").text)
        assert f'href="/start?class={code}"' in public
        for place in ("/start", "/"):
            assert f'name="class" value="{code}"' in web.get(f"{place}?class={code}").text
        # D357: the class's courses wait there for their day alone.
        shared = [c["course"] for c in service.class_page_view(web.root, code)["courses"]]
        begun = unescape(web.get(f"/start?class={code}").text)
        assert shared and all(f'maxlength="80" value="{name}"' in begun for name in shared)
        assert begun.count('_suggested" value="1"') == len(shared)  # one left without a day is left out
        token = _start(web, **{"class": code}).split("/")[2]
        web.post(f"/p/{token}/start/you", data={"skip": "1"})
        _courses(web, token)
        # D309: the class comes in the first run for whoever came by its link, before the pledge.
        web.post(f"/p/{token}/start/plan")
        answer = web.post(f"/p/{token}/start/moodle", data={"skip": "1"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/start/class"
        page = unescape(web.get(f"/p/{token}/start/class").text)
        assert "Setting up, step 5 of 6" in page
        # D322: the class comes with its link, as the link's page says: nothing to tap, what came is said.
        assert "Your class" in page and "4 topics" in page and "Take the topics" not in page
        came = service.load_subscription(web.root, token)
        (entry,) = [t for t in came.options["topics"].values() if t["from"] == f"class:{code}"]
        assert len(entry["items"]) == 4
        assert service.class_link_view(web.root, service.load_subscription(web.root, maker))["uses"] == 1
        after = web.post(f"/p/{token}/start/class", follow_redirects=False)
        assert after.headers["location"] == f"/p/{token}/start/pledge"
        take = unescape(web.get(f"/p/{token}/class/{code}?next=/p/{token}/start/class").text)
        assert f'name="next" value="/p/{token}/start/class"' in take
        # Somewhere else than the plan's own pages is never followed.
        other = unescape(web.get(f"/p/{token}/class/{code}?next=https://example.org").text)
        assert 'name="next"' not in other


def test_the_class_code_survives_the_account(tmp_path):
    with _web(tmp_path, Clock(MORNING), accounts=True) as web:
        code = "Ab3_dE-fG9hK"
        assert f'name="class" value="{code}"' in web.get(f"/?class={code}").text
        made = web.post(
            "/account/signup",
            data={"email": "alex@example.org", "password": "a long walk in the park", "class": code},
            follow_redirects=False,
        )
        assert made.status_code == 303 and f"class={code}" in made.headers["location"]


def test_the_story_is_the_first_visit_of_every_screen(tmp_path):
    """D107 showed a phone three cards to swipe before the account; D188 replaced them
    with the front page's story, the first look on every screen, the demo's included
    (tests/test_landing.py has the rest)."""
    with _web(tmp_path, Clock(MORNING)) as web:
        home = unescape(web.get("/").text)
        assert 'class="welcome"' not in home and 'id="story"' in home
        assert "See my plan" in home and 'href="#start"' in home
        # After a failed start there is no pitch at all: the question, with what went wrong (D357).
        failed = unescape(web.post("/start", data={"tz": "Europe/Paris"}).text)
        assert 'id="story"' not in failed and 'class="fr-hero' not in failed and 'role="alert"' in failed
    with _web(tmp_path, Clock(MORNING), demo=lambda year: "") as demo:
        assert 'id="story"' in demo.get("/").text
    css = (ROOT / "src/cps/web/static/style.css").read_text(encoding="utf-8")
    assert ".welcome-card" not in css


@pytest.mark.parametrize("step", ["plan", "moodle", "you", "class", "sharing", "pledge", "remind"])
def test_each_step_has_one_main_heading_and_no_id_twice(tmp_path, step):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        html = web.get(f"/p/{token}/start/{step}").text
    assert html.count("<h1") == 1, step
    levels = [int(n) for n in re.findall(r"<h([1-6])\b", html)]
    assert all(b <= a + 1 for a, b in itertools.pairwise(levels)), (step, levels)
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), step


def test_a_plan_made_before_d107_and_a_new_semester_go_as_they_went(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]

        def old(current):
            return service.Subscription(
                **{
                    **current.__dict__,
                    "options": {k: v for k, v in current.options.items() if k != "first_run"},
                }
            )

        service.update_subscription(web.root, token, old)
        for step in ("you", "plan", "sharing"):
            there = web.get(f"/p/{token}/start/{step}", follow_redirects=False)
            assert there.headers["location"] == f"/p/{token}"
        assert _courses(web, token) == f"/p/{token}/week?new=1"
        page = unescape(web.get(f"/p/{token}/settings?new=1").text)
        assert "Your exams" in page and "Setting up, step 2 of 3" in page
        today = unescape(web.get(f"/p/{token}").text)
        assert "Your plan is ready" not in today


def test_reminders_turned_on_from_the_first_run_end_it(tmp_path):
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        device = {
            "endpoint": "https://fcm.googleapis.com/fcm/send/abc123",
            "keys": {"p256dh": "B" * 87, "auth": "A" * 22},
        }
        answer = web.post(f"/p/{token}/push?then=first-run", json=device)
        assert answer.status_code == 200, answer.text
        assert answer.json()["go"] == f"/p/{token}/start/you"  # the people come after (D309)
        assert service.first_run(service.load_subscription(web.root, token)) is None


def test_the_first_days_session_stops_once_a_session_is_logged(tmp_path):
    """AUDIT 90: after the first day's short session was timed and logged, Today
    offered it again that evening."""
    clock = Clock(EVENING)
    with _web(tmp_path, clock) as web:
        token = _start(web).split("/")[2]
        sub = service.load_subscription(web.root, token)
        assert service.first_day(sub, EVENING, web.root) is not None
        web.post(
            f"/p/{token}/log",
            data={"course": "Algebra 3", "minutes": "25", "effort": "5", "progress": "3", "visibility": "me"},
        )
        sub = service.load_subscription(web.root, token)
        assert service.first_day(sub, EVENING, web.root) is None
        assert service.first_day(sub, EVENING) is not None  # without the diary, as before
        # AUDIT 324: nor is it the first day of who has sessions behind them, as the demo's students do.
        tomorrow = EVENING + timedelta(days=1)
        begun = replace(sub, created=tomorrow.isoformat())
        assert service.first_day(begun, tomorrow) is not None
        assert service.first_day(begun, tomorrow, web.root) is None


def test_tours_wait_for_the_first_run_to_reach_today_and_are_not_lost_before(tmp_path):
    """AUDIT 116: a first run stood in for every tour (D107) and its end marked Today's
    seen, while a section opened during it was recorded as visited, its tour unseen: a
    new student never had one. Since D170 the tours wait for Today, then show."""
    made = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=MORNING)
    begun = service.begin_first_run(made)
    for tab in ("today", *service.SECTION_TOURS):
        assert service.tour_for(begun, tab) is None
        assert service.section_hint(begun, tab) is None  # not recorded as visited
    there = service.first_run_at(begun, "today")
    assert service.tour_for(there, "today") == "today"
    assert all(service.tour_for(there, tab) == tab for tab in service.SECTION_TOURS)
    with _web(tmp_path, Clock(MORNING)) as web:
        token = _start(web).split("/")[2]
        web.get(f"/p/{token}/week")  # opened while the first run's steps are ahead
        assert "calendar" not in service.tours_seen(service.load_subscription(web.root, token))
        service.update_subscription(web.root, token, lambda current: service.first_run_at(current, "today"))
        week = web.get(f"/p/{token}/week").text
        assert 'id="tour"' in week and 'data-name="calendar"' in week
