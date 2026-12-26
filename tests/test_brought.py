"""
What new students bring, and what is refused (DECISIONS.md D353, AUDIT 291).

What must hold: a file that is not a calendar is refused in the student's language, with what it is and what
the app needs, never with what its parser said; each step of the first minutes (an account, a timetable by the
system it came from, a Moodle's key, a course read) is counted with whether it went well and else why, in any
language; the owner reads the counts of the last seven days; and nothing kept for it says whose they were.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import i18n, service
from cps.locales import it
from cps.sources import MoodleError, SourceError, not_a_calendar
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
SEMESTER = (ROOT / "examples" / "sample-semester.ics").read_bytes()
NOW = datetime(2026, 10, 1, 8, 20, tzinfo=UTC)
KEY, ADMIN = "0123456789abcdef0123456789abcdef", "the-owners-key-for-these-tests"
SITE = "https://moodle.example.edu"

PDF, PICTURE, FILE, CUT = (
    "this is a PDF, and the app needs the calendar itself: its link, or a file ending in .ics",
    "this is a picture, and the app needs the calendar itself: its link, or a file ending in .ics",
    "this file is not a calendar: the app needs your timetable's link, or a file ending in .ics",
    "the calendar file could not be read to its end: download it again, or paste its link",
)
NO_CALENDARS = {
    "a PDF of the timetable": (b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj", PDF),
    "a screenshot": (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", PICTURE),
    "a photo": (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00", PICTURE),
    "a photo from an iPhone": (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00", PICTURE),
    "a page saved from the browser": (b"<!doctype html><html><body>Mon Emploi du Temps</body></html>", FILE),
    "a spreadsheet": (b"PK\x03\x04\x14\x00\x06\x00\x08\x00", FILE),
    "a table of classes": (b"Subject,Start Date\nAlgebra,01/02/2027\n", FILE),
    "an old document": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", FILE),
    "nothing at all": (b"", CUT),
    "a download that stopped": (SEMESTER[:5000], CUT),
}


def _web(tmp_path, **extra):
    config = Config(
        store=tmp_path,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        admin_token=ADMIN,
        **extra,
    )
    client = TestClient(create_app(config))
    client.root = tmp_path
    return client


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
@pytest.mark.parametrize("given", NO_CALENDARS)
def test_a_file_that_is_no_calendar_is_told_what_it_is(given, lang):
    body, sentence = NO_CALENDARS[given]
    with i18n.use(lang):
        with pytest.raises(service.InvalidCalendar) as refused:
            service.start_subscription(tz="Europe/Paris", ics=body, now=NOW, lang=lang)
        # The sentence alone, in the student's language: nothing of the parser's, nothing of the file's.
        assert str(refused.value) == i18n.catalogue(lang).get(sentence, sentence)
        assert service.brought_why(refused.value) in ("pdf", "picture", "file")


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
def test_a_refusal_is_told_by_its_sentence_in_every_language(lang):
    words = {"answer": "Invalid (token)", "code": 503, "reason": "Service [busy]", "n": 10}
    with i18n.use(lang):
        for why, (_label, sentences) in service.BROUGHT_WHY.items():
            for sentence in sentences:
                assert sentence in it.MESSAGES, sentence  # a sentence the app says, not one like it
                said = i18n._(sentence, **{k: v for k, v in words.items() if "{" + k + "}" in sentence})
                assert service.brought_why(service.InvalidInput(said)) == why, sentence
        assert service.brought_why(service.MoodleNothing({"forum": 2})) == "nothing"
        assert service.brought_why(service.InvalidInput("the moon is not in Leo")) == "other"
        # What a link that is no calendar's answers with, as the module that reads it says it.
        login = service.UnreadableLink(not_a_calendar("https://x.example/cas/login", b"<html>"))
        assert service.brought_why(login) == "sign_in"


def test_each_step_of_the_first_minutes_is_counted_with_why_and_the_owner_reads_it(tmp_path):
    def fetch(url):
        if "ical.php" in url:
            return SEMESTER
        raise service.UnreadableLink(not_a_calendar(url, b"<html><body>Portail</body></html>"))

    refused = {"on": True}

    def call(site, key, function, params=None):
        if refused["on"]:
            raise MoodleError("Invalid token", "invalidtoken")
        names = ("core_course_get_contents", "core_enrol_get_users_courses")
        if function == "core_webservice_get_site_info":
            return {"sitename": "U", "userid": 5, "functions": [{"name": n} for n in names]}
        if function == "core_enrol_get_users_courses":
            return [{"id": 31, "fullname": "Algebra 3"}]
        return [{"id": 1, "section": 1, "name": "News", "modules": [{"modname": "forum", "name": "News"}]}]

    pegasus = "https://x.helvetius.net/pegasus/"
    with _web(tmp_path, fetch=fetch, moodle_call=call) as web:
        # Pegasus: the page's own address, twice, then the calendar's. A PDF; then the half-days.
        for link in ("index.php", "index.php", "ical.php?v1=0"):
            answer = web.post(
                "/start", data={"way": "pegasus", "link": pegasus + link}, follow_redirects=False
            )
        token = answer.headers["location"].split("/")[2]
        pdf = web.post(
            "/start",
            data={"way": "have", "lang": "fr"},
            files={"file": ("edt.pdf", NO_CALENDARS["a PDF of the timetable"][0], "application/pdf")},
            headers={"Accept-Language": "fr"},
        )
        assert pdf.status_code == 400 and "C'est un PDF, et l'appli a besoin du calendrier" in unescape(
            pdf.text
        )
        web.post("/start", data={"tap": "1", "half": ["0am", "2pm"]}, follow_redirects=False)
        # Moodle: a key it refuses, in Italian; then a good one, whose course has nothing to read.
        data = {"key": KEY, "site": SITE}
        web.post(f"/p/{token}/moodle/key?lang=it", data=data, headers={"Accept-Language": "it"})
        refused["on"] = False
        web.post(f"/p/{token}/moodle/key", data=data)
        page = unescape(web.get(f"/admin/{ADMIN}/metrics").text)
    rows = {row["name"]: row for row in service.brought_view(tmp_path, NOW)}
    pegasus_row = rows["Timetable · Pegasus"]
    assert (pegasus_row["well"], pegasus_row["wrong"]) == (1, 2)
    assert pegasus_row["whys"] == [("The address of a page, not of a calendar", 2)]
    assert rows["Timetable · I have its link or its file"]["whys"] == [("A PDF", 1)]
    assert rows["Timetable · Half-days tapped"]["well"] + rows["Timetable · Half-days tapped"]["wrong"] == 1
    key = rows["Moodle's key"]
    assert (key["well"], key["whys"]) == (1, [("Moodle did not accept the key", 1)])
    assert rows["A course read from Moodle"]["whys"] == [("Nothing to read in the course", 1)]
    assert next(iter(rows)).startswith("Timetable")  # in the order they come to a student
    section = page[page.index('id="brought"') :]
    assert "The address of a page, not of a calendar: 2" in section and "A PDF: 1" in section
    # Nothing kept says whose: no plan, no address, no name.
    with sqlite3.connect(tmp_path / "cps.sqlite") as db:
        kept = db.execute("SELECT * FROM brought").fetchall()
    assert len(kept[0]) == 5 and {day for day, *_rest in kept} == {"2026-10-01"}
    assert not re.search(r"helvetius|https?:|" + re.escape(token), str(kept))


def test_an_account_and_a_timetable_with_nothing_in_it_are_counted_and_the_old_days_go(tmp_path):
    for days, why in ((70, "pdf"), (8, "pdf"), (6, ""), (0, "over")):
        service.count_brought(tmp_path, "timetable", "ade", why, NOW - timedelta(days=days))
    with sqlite3.connect(tmp_path / "cps.sqlite") as db:
        assert db.execute("SELECT COUNT(*) FROM brought").fetchone() == (3,)  # sixty days are kept
    # The page's last seven days, today the last.
    assert service.brought_view(tmp_path, NOW) == [
        {"name": "Timetable · ADE", "well": 1, "wrong": 1, "whys": [("Its classes are over", 1)]}
    ]
    empty = service.start_subscription(
        tz="Europe/Paris", ics=b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nEND:VCALENDAR\r\n", now=NOW
    )
    assert service.brought_state(empty, NOW) == "no_class"
    full = service.start_subscription(tz="Europe/Paris", ics=SEMESTER, now=NOW)
    assert service.brought_state(full, NOW) == ""
    assert service.brought_state(full, NOW + timedelta(days=300)) == "over"
    with _web(tmp_path, accounts=True) as web:
        web.post("/account/signup", data={"email": "ana@example.org", "password": "short"})
        web.post(
            "/account/signup", data={"email": "ana@example.org", "password": "violet tram winter pencil"}
        )
    account = service.brought_view(tmp_path, NOW)[0]
    assert account["name"] == "A new account" and account["well"] == 1
    assert account["whys"] == [("The password was refused", 1)]


def test_a_count_that_cannot_be_kept_never_stops_the_step(tmp_path, monkeypatch):
    def broken(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(service._store(tmp_path), "connection", broken)
    service.count_brought(tmp_path, "timetable", "ade", "", NOW)


def test_a_site_that_does_not_answer_is_told_from_one_that_answers_badly():
    for error, why in (
        (SourceError(i18n._("the link could not be read ({reason})", reason="timed out")), "silent"),
        (
            SourceError(i18n._("the link answered with an error ({code} {reason})", code=404, reason="No")),
            "error",
        ),
    ):
        assert service.brought_why(service.UnreadableLink(str(error))) == why


def test_a_site_that_lets_the_app_read_nothing_offers_the_file_instead(tmp_path):
    """The address may be the right one: the steps would give it again, so the student is told the other way,
    and the file goes in the same answer, whichever system it is."""

    def fetch(url):
        raise service.UnreadableLink("the link answered with an error (403 Forbidden)")

    ade = "https://ade.example.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?resources=5"
    with _web(tmp_path, fetch=fetch) as web:
        for way, link in (("pegasus", "https://x.helvetius.net/pegasus/ical.php?v1=0"), ("ade", ade)):
            page = unescape(web.post("/start", data={"way": way, "link": link}).text)
            opened = re.search(rf'id="way-{way}" open>(.*?)</details>', page, re.S)[1]
            assert (
                "The link answered with an error (403 Forbidden). If that address is right, the site is"
                in opened
            )
            assert "These steps give the right address" not in opened
            assert f'id="file-{way}" name="file"' in opened
            assert page.count("If that address is right") == 1
        # The field beside it still has the address that was refused: the file is read, not the address
        # again (AUDIT 292).
        calendar = {"file": ("cal.ics", SEMESTER, "text/calendar")}
        taken = web.post("/start", data={"way": "ade", "link": ade}, files=calendar, follow_redirects=False)
        token = taken.headers["location"].split("/")[2]
        assert taken.status_code == 303
        # The same in a plan, and for the next semester.
        for where in ("bring", "semester"):
            page = unescape(web.post(f"/p/{token}/{where}", data={"way": "ade", "link": ade}).text)
            assert page.count("If that address is right") == 1 and 'id="file-ade" name="file"' in page, where
    ade_row = next(r for r in service.brought_view(tmp_path, NOW) if r["name"] == "Timetable · ADE")
    assert (ade_row["well"], ade_row["whys"]) == (1, [("The site answered with an error", 2)])
