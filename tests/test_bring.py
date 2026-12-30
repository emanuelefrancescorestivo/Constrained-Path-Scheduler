"""
The timetable and Moodle, brought by the student (DECISIONS.md D333).

The owner, 2026-12-24: "let them import the calendar and Moodle themselves, with a tutorial done well".
What must hold: the first question is where the timetable is, and each answer has the taps that bring its
address, with the field to paste it as the last of them; an address that is not a calendar's comes back to
the steps of the system it is from, with why; what was found is said at once, and that it may stop before
the exams; a student who tapped their half-days brings the real timetable later (AUDIT 268) without losing
what they studied (AUDIT 269); the same steps are a page to send to a class; and a university is found by its
short name (AUDIT 267).
"""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import i18n, service, social, universities
from cps.service import SubjectSpec
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = (ROOT / "examples" / "sample-semester.ics").read_bytes()
NOW = datetime(2026, 12, 17, 8, 20, tzinfo=UTC)
WAYS = service.TIMETABLE_WAYS
ADE = "https://ade.example.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?resources=5&projectId=4&calType=ical"


def _ics(*events: tuple[str, datetime, float]) -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//EN"]
    for i, (title, start, hours) in enumerate(events):
        end = start + timedelta(hours=hours)
        lines += ["BEGIN:VEVENT", f"UID:{i}@test", "DTSTAMP:20261201T080000Z"]
        lines += [f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}", f"SUMMARY:{title}"]
        lines += ["END:VEVENT"]
    return ("\r\n".join([*lines, "END:VCALENDAR"]) + "\r\n").encode()


def _web(tmp_path, **extra):
    config = Config(
        store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None, **extra
    )
    client = TestClient(create_app(config))
    client.root = tmp_path
    return client


# -- the question and its answers -----------------------------------------------------------------


def test_the_first_question_is_where_the_timetable_is_and_each_answer_ends_in_its_field(tmp_path):
    with _web(tmp_path) as web:
        home = unescape(web.get("/").text)
    assert home.index("Where is your timetable?") < home.index("Tap your half-days")  # it comes first
    answers = re.findall(r'<details class="bring-way" name="bring" id="way-(\w+)">(.*?)</form>', home, re.S)
    assert [key for key, _ in answers] == list(WAYS)
    for key, inside in answers:
        assert f'name="way" value="{key}"' in inside and 'name="link"' in inside, key
        assert 'action="/start"' in inside and "data-paste-send" in inside, key
        if key == "have":
            assert 'id="file"' in inside and "data-send" in inside
            continue
        # The last step is to paste, and the field is in it.
        steps = re.search(r'<ol class="how">(.*)</ol>', inside, re.S).group(1)
        last = steps.split("<li>")[-1]
        assert "Paste it here" in last and 'name="link"' in last, key
        assert steps.count("<li>") >= 3, key
    # What to tap is drawn, no logo and no screenshot, and unseen by a screen reader, which has the words.
    assert home.count('class="mk') >= 5 and all(
        "aria-hidden" in m for m in re.findall(r'<div class="mk[ "].*?>', home)
    )


def test_pegasus_comes_first_with_its_own_taps_and_takes_a_link_or_a_file(tmp_path):
    """D336: the portal of PSL's students. The taps are those of its own pages, in their words."""
    page = "https://psl-etud.helvetius.net/pegasus/index.php"
    link = "https://psl-etud.helvetius.net/pegasus/ical.php?v1=MadeUpForThisTest%3D"
    asked: list[str] = []

    def fetch(url):
        asked.append(url)
        if url != link:
            raise service.ServiceError("this is not a calendar")
        return SEMESTER

    with _web(tmp_path, fetch=fetch) as web:
        home = unescape(web.get("/").text)
        first = re.search(r'<details class="bring-way" name="bring" id="way-(\w+)">(.*?)</form>', home, re.S)
        steps = first.group(2)
        assert (
            first.group(1) == "pegasus" and steps.count('class="mk ') == 2
        )  # its menu, the page of the link
        taps = [
            steps.index(x)
            for x in ("psl-etud.helvetius.net/pegasus/", "«Vie Académique»", "«Copier le lien»")
        ]
        assert taps == sorted(taps) and "«Mon Emploi du Temps ICAL»" in steps
        assert "do not send it to your class" in steps and 'id="file-pegasus"' in steps
        # The portal's own page, pasted under another answer, opens Pegasus's steps.
        wrong = unescape(web.post("/start", data={"way": "google", "link": page}).text)
        assert 'id="way-pegasus" open' in wrong and "this is not a calendar" in wrong.lower()
        # The link its page gives, pasted as it is, starts the plan, and is what is asked again for changes.
        pasted = web.post("/start", data={"way": "pegasus", "link": link}, follow_redirects=False)
        assert pasted.status_code == 303 and "/p/" in pasted.headers["location"] and asked[-1] == link
        files = {"file": ("export.ics", SEMESTER, "text/calendar")}
        sent = web.post("/start", data={"way": "pegasus", "link": ""}, files=files, follow_redirects=False)
        assert sent.status_code == 303 and "/p/" in sent.headers["location"]


def test_every_answer_reads_in_the_words_the_student_sees_there(tmp_path):
    """The labels are Google's, Apple's and Microsoft's own, from their help in each language."""
    said = {
        "fr": (
            "Adresse secrète au format iCal",
            "Calendrier public",
            "Envoyer le lien",
            "Publier un calendrier",
        ),
        "it": (
            "Indirizzo segreto in formato iCal",
            "Calendario pubblico",
            "Condividi link",
            "Pubblica un calendario",
        ),
        "es": (
            "Dirección secreta en formato iCal",
            "Calendario público",
            "Compartir enlace",
            "Publicar un calendario",
        ),
        "en": ("Secret address in iCal format", "Public Calendar", "Share Link", "Publish a calendar"),
    }
    with _web(tmp_path) as web:
        for lang, labels in said.items():
            home = unescape(web.get(f"/?lang={lang}").text)
            for label in labels:
                assert label in home, (lang, label)
            assert "«Générer URL»" in home.replace("\u00a0", "").replace("« ", "«").replace(
                " »", "»"
            )  # ADE's own


@pytest.mark.parametrize(
    ("link", "way"),
    [
        (ADE, "ade"),
        ("https://adeweb.univ.example/direct/index.jsp?data=1", "ade"),
        ("https://ade-planning.univ.example/home", "ade"),
        ("https://edt.univ.example/jsp/custom/modules/plannings/x", "ade"),
        ("https://calendar.google.com/calendar/u/0/r", "google"),
        ("https://calendar.app.google/Ab12", "google"),
        ("https://outlook.live.com/calendar/0/view/month", "outlook"),
        ("https://outlook.office365.com/owa/calendar/a/b/calendar.html", "outlook"),
        ("webcal://p63-caldav.icloud.com/published/2/abc", "iphone"),
        ("https://school.hyperplanning.fr/hp/etudiant", "hyperplanning"),
        ("https://psl-etud.helvetius.net/pegasus/index.php", "pegasus"),
        ("https://psl-week-etudiant.psl.eu/pegasus/index.php", "pegasus"),
        # Another country's, and what only looks like one of them.
        ("https://cloud.timeedit.net/uu/web/schema/x.ics", ""),
        ("https://www.adelaide.edu.au/timetable", ""),
        ("https://timetable.unibo.example/cal.ics", ""),
        ("https://[broken", ""),
        ("", ""),
    ],
)
def test_an_address_says_which_system_it_is_from(link, way):
    assert service.timetable_way(link) == way
    assert service.timetable_way_shown(link, "outlook") == (way or "outlook")  # else the one that was open
    assert service.timetable_way_shown(link, "../x") == (way or "have")


@pytest.mark.parametrize("link", ["https://[broken", "https://x:99999/cal.ics", "https://a..b/cal.ics"])
def test_what_is_no_address_is_said_in_words(tmp_path, link):
    """AUDIT 310: each of these was an error page."""
    with _web(tmp_path) as web:
        answer = web.post("/start", data={"way": "site", "link": link})
        page = unescape(answer.text)
    assert answer.status_code == 400 and page.count('role="alert"') == 1
    assert "That is not an address: copy it again, whole." in page or "could not be found" in page


def test_an_address_refused_comes_back_to_its_own_steps_with_why(tmp_path):
    def fetch(url):
        raise service.InvalidCalendar("the link opens a sign-in page, not a calendar")

    with _web(tmp_path, fetch=fetch) as web:
        # Pasted under Google, but ADE's: ADE's steps open, the address kept, and nothing is made.
        answer = web.post("/start", data={"way": "google", "link": "https://ade.example.fr/direct/index.jsp"})
        page = unescape(answer.text)
        assert answer.status_code == 400
        opened = re.findall(
            r'<details class="bring-way" name="bring" id="way-(\w+)" open>(.*?)</details>', page, re.S
        )
        assert [key for key, _ in opened] == ["ade"]
        assert (
            "The link opens a sign-in page, not a calendar. These steps give the right address."
            in opened[0][1]
        )
        assert 'value="https://ade.example.fr/direct/index.jsp"' in opened[0][1]
        assert page.count('role="alert"') == 1
        # Nothing given: said where the link or the file goes.
        empty = unescape(web.post("/start", data={"way": "have"}).text)
        assert 'id="way-have" open' in empty and "Paste your timetable's link, or choose its file." in empty


def test_outlooks_page_is_taken_for_its_calendar():
    asked = []

    def fetch(url):
        asked.append(url)
        return SEMESTER

    page = "https://outlook.office365.com/owa/calendar/a@b/c/calendar.html"
    body, link = service.read_timetable(f"  {page} ", fetch)
    assert body == SEMESTER and link == page.replace(".html", ".ics") and asked == [link]
    other = "https://timetable.example.org/calendar.html"
    assert service.read_timetable(other, fetch)[1] == other  # only Outlook's has the other beside it


def test_a_link_is_read_once_and_kept(tmp_path):
    asked = []

    def fetch(url):
        asked.append(url)
        return SEMESTER

    with _web(tmp_path, fetch=fetch) as web:
        answer = web.post("/start", data={"way": "ade", "link": f" {ADE} "}, follow_redirects=False)
        assert answer.status_code == 303 and asked == [ADE]
        token = answer.headers["location"].split("/")[2]
    assert service.load_subscription(tmp_path, token).source_url == ADE


# -- what was found, said at once -----------------------------------------------------------------


def test_what_the_timetable_holds_is_said_with_when_it_stops():
    plan = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=NOW)
    assert service.timetable_found(plan, NOW) == {
        "state": "fine",
        "courses": 7,
        "says": "7 courses found, up to Friday 29 January.",
    }
    # Two weeks before its last day it may stop before the exams; after it, it is last semester's.
    assert service.timetable_found(plan, NOW + timedelta(days=30))["state"] == "short"
    over = service.timetable_found(plan, NOW + timedelta(days=90))
    assert over["state"] == "over" and "last semester's" in over["says"]
    # ADE's export left at its next two weeks: one course, no exam, and it stops soon.
    weeks = _ics(("Geometry", NOW + timedelta(days=5), 2), ("Geometry", NOW + timedelta(days=12), 2))
    brief = service.start_subscription(tz="Europe/Paris", ics=weeks, now=NOW)
    assert service.timetable_found(brief, NOW)["says"] == "1 course found, up to Tuesday 29 December."
    assert service.timetable_found(brief, NOW)["state"] == "short"
    with i18n.use("fr"):
        assert service.timetable_found(brief, NOW)["says"] == "1 cours trouvé, jusqu'au mardi 29 décembre."
    nothing = service.start_subscription(tz="Europe/Paris", ics=_ics(), now=NOW)
    assert service.timetable_found(nothing, NOW)["state"] == "none"
    tapped = service.start_subscription(tz="Europe/Paris", draw=True, halves=["0am"], now=NOW)
    assert service.timetable_found(tapped, NOW) is None


def test_the_exams_step_says_it_and_leads_back_to_the_question(tmp_path):
    weeks = _ics(("Geometry", NOW + timedelta(days=5), 2))
    with _web(tmp_path, fetch=lambda url: SEMESTER if "good" in url else weeks) as web:
        where = web.post("/start", data={"link": "https://x.example/good.ics"}, follow_redirects=False)
        page = unescape(web.get(where.headers["location"]).text)
        token = where.headers["location"].split("/")[2]
        assert "7 courses found, up to Friday 29 January." in page and "Not yours?" in page
        assert f'href="/p/{token}/bring"' in page
        where = web.post("/start", data={"link": "https://x.example/short.ics"}, follow_redirects=False)
        page = unescape(web.get(where.headers["location"]).text)
        token = where.headers["location"].split("/")[2]
        assert (
            f'Exams after that? <a href="/p/{token}/bring">Bring it again</a> with a later last day.' in page
        )
        # Brought again while still setting up: back to the exams, now found.
        again = web.post(
            f"/p/{token}/bring", data={"link": "https://x.example/good.ics"}, follow_redirects=False
        )
        assert again.headers["location"] == f"/p/{token}/settings?new=1"
        assert "Deep Learning 1" in unescape(web.get(again.headers["location"]).text)


# -- brought later (AUDIT 268) --------------------------------------------------------------------


def _tapped(now=NOW) -> service.Subscription:
    plan = service.start_subscription(tz="Europe/Paris", draw=True, halves=["0am", "1pm"], now=now)
    sport = {"label": "Gym", "kind": "training", "weekday": "Wed", "start": "18:00", "end": "19:30"}
    return service.revise_subscription(
        plan,
        subjects=[
            SubjectSpec("Algebra 3", "2027-01-20", familiarity=2),
            SubjectSpec("Cooking", "2027-01-25", familiarity=3),
        ],
        busy_rows=[*plan.busy_rows, sport],
        now=now,
    )


def test_the_real_timetable_takes_the_place_of_the_half_days_and_nothing_else():
    tapped = _tapped()
    first = service.PlanReport.from_dict(tapped.plan).sessions[0]
    later = datetime.fromisoformat(first.end) + timedelta(hours=1)
    reported = service.report_session(tapped, service.session_id(first), "done", now=later)
    brought = service.bring_timetable(reported, ics=SEMESTER, source_url=f" {ADE} ", now=later)
    assert brought.error is None and brought.source_url == ADE and brought.token == tapped.token
    # The half-days gave way to the classes; the sport stays.
    assert [r["label"] for r in brought.busy_rows] == ["Gym"]
    exams = {s["name"]: s for s in brought.subjects}
    assert list(exams)[:2] == ["Algebra 3", "Cooking"]  # the plan's own first, so their colours stay
    # The day typed by guess gives way to the timetable's; how well it is known is the student's.
    assert exams["Algebra 3"]["exam"] is None and exams["Algebra 3"]["familiarity"] == 2
    assert exams["Cooking"]["exam"] == "2027-01-25"  # not in the timetable: as typed
    assert {"Deep Learning 1", "Analysis 3"} <= set(exams)
    plan = service.PlanReport.from_dict(brought.plan)
    assert {s.name: s.exam[:10] for s in plan.subjects}["Algebra 3"] == "2027-01-26"
    # What was studied counts as it did.
    assert brought.outcomes == reported.outcomes
    before, after = (service.progress_view(x, later)["week"] for x in (reported, brought))
    assert before["done"] == after["done"] == 1 and before["hours_done"] == after["hours_done"] > 0


def test_what_was_studied_for_an_exam_taken_out_still_counts():
    """AUDIT 269: the streak, the hours and the week's count forgot it with the exam."""
    plan = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=NOW)
    first = service.PlanReport.from_dict(plan.plan).sessions[0]
    later = datetime.fromisoformat(first.end) + timedelta(hours=1)
    studied = service.report_session(plan, service.session_id(first), "done", now=later)
    others = [
        SubjectSpec(s["name"], s["exam"], familiarity=s["familiarity"])
        for s in studied.subjects
        if s["name"] != first.subject
    ]
    out = service.revise_subscription(studied, subjects=others, now=later)
    assert first.subject not in {s.name for s in service.PlanReport.from_dict(out.plan).subjects}
    assert service.progress_view(out, later)["week"]["done"] == 1
    # Once, however often the plan is made again, and with the exam back in it.
    again = service.refresh_subscription(out, now=later, reread=False)
    back = service.revise_subscription(
        again, subjects=[*others, SubjectSpec(first.subject, None, familiarity=3)], now=later
    )
    kept = [s for s in service.progress_sessions(back) if s.sid == service.session_id(first)]
    assert len(kept) == 1 and kept[0].report == "done"
    # The next semester takes it along with the rest.
    next_one = service.start_next_semester(back, ics=SEMESTER, now=later)
    assert "apart" not in next_one.options
    assert [p["sid"] for p in next_one.options["past"]].count(service.session_id(first)) == 1


def test_an_exam_that_was_not_the_student_s_leaves_nothing_behind():
    """Found in the timetable and taken out some days later: what was planned for it and never
    studied waits for no word, and its days are not missed ones."""
    plan = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=NOW)
    first = service.PlanReport.from_dict(plan.plan).sessions[0]
    later = datetime.fromisoformat(first.end) - timedelta(minutes=1)  # before the next one begins
    assert service.progress_view(plan, later)["week"]["waiting"] == 1
    others = [
        SubjectSpec(s["name"], s["exam"], familiarity=s["familiarity"])
        for s in plan.subjects
        if s["name"] != first.subject
    ]
    out = service.revise_subscription(plan, subjects=others, now=later)
    assert service.progress_view(out, later)["week"]["waiting"] == 0 and "apart" not in out.options


def test_a_better_timetable_keeps_the_days_the_student_typed_and_the_exams_it_lost():
    plan = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=NOW)
    typed = service.revise_subscription(
        plan,
        subjects=[
            SubjectSpec("Algebra 3", "2027-01-15", familiarity=3),  # "Different date"
            SubjectSpec("Analysis 3", None, familiarity=3),
        ],
        now=NOW,
    )
    fresh = _ics(
        ("Algebra 3", NOW + timedelta(days=20), 2),
        ("Exam Algebra 3", datetime(2027, 1, 26, 8, tzinfo=UTC), 3),
    )
    brought = service.bring_timetable(typed, ics=fresh, now=NOW)
    exams = {s["name"]: s["exam"] for s in brought.subjects}
    assert exams["Algebra 3"] == "2027-01-15"
    assert exams["Analysis 3"].startswith("2027-01-28")  # gone from it: the day it had is kept
    assert brought.source_url is None and brought.error is None


def test_settings_and_connections_lead_to_it_and_it_says_what_it_did(tmp_path):
    plan = _tapped()
    service.save_subscription(tmp_path, plan)
    token = plan.token
    with _web(tmp_path, fetch=lambda url: SEMESTER) as web:
        assert f'href="/p/{token}/bring">Bring your timetable' in unescape(
            web.get(f"/p/{token}/settings/exams").text
        )
        assert f'href="/p/{token}/bring">Bring it' in unescape(web.get(f"/p/{token}/connections").text)
        page = unescape(web.get(f"/p/{token}/bring").text)
        assert "take the place of the ones you tapped or drew" in page
        assert page.count(f'action="/p/{token}/bring"') == len(WAYS)
        answer = web.post(f"/p/{token}/bring", data={"way": "ade", "link": ADE}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{token}/settings/exams?saved=timetable"
        said = unescape(web.get(answer.headers["location"]).text)
        assert "Your timetable is in. Check the exams found in it." in said and "Deep Learning 1" in said
        assert "Change it" in said and "It takes the place of the one you have" in unescape(
            web.get(f"/p/{token}/bring").text
        )
        # A file does as well, and what is not a calendar changes nothing.
        kept = service.load_subscription(tmp_path, token)
        files = {"file": ("notes.ics", b"not a calendar", "text/calendar")}
        wrong = web.post(f"/p/{token}/bring", data={"way": "have"}, files=files)
        assert wrong.status_code == 400 and 'id="way-have" open' in wrong.text
        assert service.load_subscription(tmp_path, token).ics_text == kept.ics_text
        assert web.get("/p/nobody/bring").status_code == 404
        assert web.post("/p/nobody/bring", data={"link": ADE}).status_code == 404


def test_whoever_put_them_off_is_shown_the_way_again_from_the_day_after():
    tapped = _tapped()
    tomorrow = NOW + timedelta(days=1)
    assert service.fit_question(tapped, NOW) is None
    asked = service.fit_question(tapped, tomorrow)
    assert asked["key"] == "timetable" and asked["href"] == "/bring"
    later = service.answer_fit(tapped, "timetable", False, tomorrow)
    assert service.fit_question(later, tomorrow + timedelta(days=1))["key"] == "moodle"
    brought = service.bring_timetable(tapped, ics=SEMESTER, now=NOW)
    assert service.fit_question(brought, tomorrow)["key"] == "moodle"  # never one already in place


# -- the page to send to a class ------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["en", "fr", "it", "es"])
def test_the_guide_is_for_anyone_and_asks_for_nothing(tmp_path, lang):
    with _web(tmp_path) as web:
        answer = web.get(f"/guide?lang={lang}")
    page = unescape(answer.text)
    assert answer.status_code == 200 and f'<html lang="{lang}"' in page
    ways = re.findall(r'id="way-(\w+)"', page)
    first = ["italy"] if lang == "it" else []  # D363: its students' own comes first
    assert ways == first + [
        w for w in WAYS if w not in ("have", *first)
    ]  # who has the address needs no steps
    assert "<form" not in page and "<input" not in page  # nothing to paste here
    assert (
        page.count(f'href="/start?lang={lang}"') == len(ways) + 2
    )  # each ends in the app, and the menu's (D378)
    assert 'id="moodle"' in page and "Moodle mobile web service" in page
    assert f'property="og:url" content="http://testserver/guide?lang={lang}"' in page
    assert re.search(r'og:image" content="http://testserver/static/news/\w\w/cover\.jpg"', page)
    assert "https://wa.me/?text=" in page
    headings = re.findall(r"<h1", page)
    assert len(headings) == 1


# -- a university by its short name (AUDIT 267) ---------------------------------------------------


def test_the_universities_the_list_lacked_are_in_it():
    names = {u.name for u in universities.search("universite", "FR", 400)} | {
        u.name for u in universities.search("sorbonne", "FR", 20)
    }
    assert {"Université PSL", "Université Paris Cité", "Sorbonne Université", "Université de Lille"} <= names
    assert universities.search("psl", "FR")[0].name == "Université PSL"
    # Each is there once, and none took a name the list had.
    listed = [u.name for u, *_ in universities._all()]
    for _country, name, _domains in universities.MORE:
        assert listed.count(name) == 1, name
    assert set(universities.SHARED) <= set(listed)


@pytest.mark.parametrize(
    ("typed", "country", "name"),
    [
        ("PSL", "FR", "Université PSL"),
        ("psl", "IT", "Université PSL"),  # a student home for the holidays
        ("unibo", "IT", "Università di Bologna"),
        ("polimi", "IT", "Politecnico di Milano"),
        ("Dauphine", "FR", "Université Paris-Dauphine (Paris IX)"),
        ("université psl", "FR", "Université PSL"),
        ("mines", "FR", None),  # several schools' word
        ("sorbonne", "FR", None),
        ("", "FR", None),
        ("nowhere", "FR", None),
    ],
)
def test_a_short_name_is_the_one_university_it_can_be(typed, country, name):
    found = universities.called(typed, country)
    assert (found.name if found else None) == name


OPEN = {"enablewebservices": 1, "enablemobilewebservice": 1, "sitename": "Moodle"}


def test_psl_finds_its_moodle_and_so_do_its_schools():
    def probe(site):
        if site == "https://moodle.psl.eu":
            return OPEN
        raise service.SourceError("no answer")

    for typed in ("PSL", "Université PSL", "Dauphine", "Ecole Normale Supérieure de Paris"):
        found = service.moodle_of_university(typed, "Europe/Paris", probe)
        assert found["site"] == "https://moodle.psl.eu", typed
        assert found["says"].startswith("Found from your university: «Moodle, moodle.psl.eu».")  # which one
    # Words that many names have: the first of them are asked, in the student's country.
    asked = []

    def silent(site):
        asked.append(site)
        raise service.SourceError("no answer")

    assert not service.moodle_of_university("sorbonne", "Europe/Paris", silent)["found"]
    assert "https://moodle.sorbonne-universite.fr" in asked and len(asked) <= 16
    assert service.moodle_of_university("my university", "Europe/Paris", silent) is None


def test_an_address_that_hangs_is_not_waited_for(monkeypatch):
    monkeypatch.setattr(service, "GUESS_GRACE", 0.05)

    def probe(site):
        if site == "https://slow.example":
            time.sleep(1.5)
            return OPEN
        return {**OPEN, "sitename": "Quick"}

    began = time.monotonic()
    found = service.moodle_guess(["https://slow.example", "https://quick.example"], probe)
    assert found["site"] == "https://quick.example" and time.monotonic() - began < 1.2
    # Both quick: the first of the list is the one meant.
    both = service.moodle_guess(["https://a.example", "https://b.example"], lambda site: OPEN)
    assert both["site"] == "https://a.example"


def test_a_profile_keeps_the_name_the_list_has(tmp_path):
    plan = _tapped()
    service.save_subscription(tmp_path, plan)
    form = {"handle": "alex", "university": "PSL", "year": "1", "old_enough": "1"}
    kept = service.save_profile(tmp_path, plan.token, form, tz="Europe/Paris")
    assert kept["university"] == "Université PSL"  # as every classmate's


def test_a_profile_from_before_takes_the_lists_name_and_finds_its_classmates(tmp_path):
    old, new = _tapped(), _tapped()
    for plan, handle in ((old, "ada"), (new, "bob")):
        service.save_subscription(tmp_path, plan)
        form = {"handle": handle, "university": "Université PSL", "year": "1", "old_enough": "1"}
        service.save_profile(tmp_path, plan.token, form, tz="Europe/Paris")
    kept = service._store(tmp_path)
    with kept.connection() as db:  # as it was written before the list had it
        db.execute("UPDATE profiles SET university = 'PSL', country = '' WHERE handle = 'ada'")
        db.execute("UPDATE profiles SET university = 'My own school', country = '' WHERE handle = 'bob'")
    assert social.settle_universities(kept) == 1 and social.settle_universities(kept) == 0
    assert service.profile_of(tmp_path, old.token)["university"] == "Université PSL"
    assert service.profile_of(tmp_path, new.token)["university"] == "My own school"  # not one of the list


# -- Moodle's steps, in order ---------------------------------------------------------------------


def test_moodles_steps_come_in_the_order_they_are_done(tmp_path):
    plan = service.begin_first_run(_tapped())
    service.save_subscription(tmp_path, plan)
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{plan.token}/start/moodle").text)
    steps = (
        re.search(r'<ol class="how moodle-key-steps" data-moodle>(.*?)</ol>', page, re.S)
        .group(1)
        .split("<li")[1:]
    )
    assert len(steps) == 5
    for step, words in zip(
        steps,
        (
            "Your university, or your Moodle's address",
            "Open the page «Security keys»",
            "tap «Reset» and confirm",
            "shows the new key at the top of the page",
            "Paste it here",
        ),
        strict=True,
    ):
        assert words in step, words
    assert "data-moodle-find" in steps[0] and "data-moodle-open" in steps[1]
    assert 'class="mk"' in steps[2] and 'class="mk"' in steps[3]  # what to tap, drawn
    assert 'data-paste-send="key"' in steps[4]


def test_a_button_s_words_while_it_reads_are_not_an_address_to_ask(tmp_path):
    """AUDIT 276: the plan's own script asks the address in `data-reading` how far the files are, and these
    buttons kept there what they say while the app reads."""
    plan = service.begin_first_run(_tapped())
    service.save_subscription(tmp_path, plan)
    with _web(tmp_path) as web:
        for place in ("start/moodle", "bring", "connections"):
            page = unescape(web.get(f"/p/{plan.token}/{place}").text)
            assert re.search(r'<button type="submit"[^>]* data-while="Reading your [^"]+…"', page), place
            assert "data-reading=" not in page, place
    script = (ROOT / "src/cps/web/static/bring.js").read_text(encoding="utf-8")
    assert "button[data-while]" in script and "dataset.reading" not in script


def test_arriving_at_the_start_does_not_run_through_the_page():
    """AUDIT 275: a link that ends in #start opens there; what glides is a page already open."""
    css = (ROOT / "src/cps/web/static/style.css").read_text(encoding="utf-8")
    assert re.findall(r"([^{}\n]+)\{ scroll-behavior: smooth; \}", css) == [
        '  :root.settled:not([data-motion="reduce"]) '
    ]
    assert 'setTimeout(() => root.classList.add("settled"), 1400)' in (
        ROOT / "src/cps/web/static/motion.js"
    ).read_text(encoding="utf-8")


def test_a_french_line_does_not_begin_with_its_marks(tmp_path):
    """AUDIT 270: the space before : ; ? ! and inside « » does not break, on a page in French only."""
    with _web(tmp_path) as web:
        french = unescape(web.get("/guide?lang=fr").text)
        english = unescape(web.get("/guide?lang=en").text)
    words = re.sub(r"<[^>]+>", "", french[french.index("<main") : french.index("</main>")])
    assert "« Moodle mobile web service »" in words.replace("\u00a0", " ")
    assert not re.search(r"\S [:;?!»]|« ", words)
    assert "\u00a0" not in english[english.index("<main") : english.index("</main>")]


def test_the_scripts_paste_and_send():
    script = (ROOT / "src/cps/web/static/bring.js").read_text(encoding="utf-8")
    assert "navigator.clipboard.readText()" in script and "requestSubmit()" in script
    home = (ROOT / "src/cps/web/static/home.js").read_text(encoding="utf-8")
    # The time zone's fold alone is renamed: it wiped out the name of each answer (seen on 2026-12-24).
    assert 'closest(".bring-zone")' in home and 'closest("details")' not in home
