"""
Repetita in Italy's universities (DECISIONS.md D363, AUDIT 309).

The owner, 2026-12-27: "we have to extend it to the Italian universities". What must hold: a student finds
their university by the name it goes by there, and its Moodle; the page their university shows its timetable
on is enough, where it gives no calendar to find; a page that is not one, or that no longer answers as it
did, says so. No university is asked anything here: the answers are made up, in the shape that the
open-source projects named in `cps/timetables.py` read.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import UTC, date, datetime
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, parse_qsl, urlsplit

import pytest

from cps import calendar_io, service, social, sources, timetables, universities
from cps.sources import SourceError

NOW = datetime(2026, 10, 5, 8, 0, tzinfo=UTC)
STATALE = (
    "https://easystaff.example/PortaleStudenti/index.php?view=easycourse&form-type=corso&include=corso"
    "&txtcurr=1&anno=2026&corso=F1X&anno2%5B%5D=F1X%7C1&visualizzazione_orario=cal&date=05-10-2026"
    "&highlighted_date=0&list=&week_grid_type=-1&ar_codes_=EC1%7CEC2&ar_select_=true%7Cfalse&col_cells=0"
    "&empty_box=0&only_grid=0&all_events=0"
)
BOLOGNA = "https://corsi.unibo.it/laurea/informatica/orario-lezioni?anno=1&curricula=000-000"
PISA = "https://unipi.up.cineca.it/calendarioPubblico/linkCalendarioId=0123456789abcdef01234567"


@pytest.fixture(autouse=True)
def _nothing_kept():
    timetables._kept.clear()


# -- the universities ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("padova", "Università di Padova"),  # found nothing: the list had "University of Padua" alone
        ("statale", "Università degli Studi di Milano"),
        ("bicocca", "Università di Milano-Bicocca"),
        ("la sapienza", "Sapienza Università di Roma"),
        ("tor vergata", "Università di Roma Tor Vergata"),
        ("firenze", "Università di Firenze"),
        ("ca' foscari", "Università Ca' Foscari Venezia"),
        ("Università degli Studi di Genova", "Università di Genova"),
        ("university of padua", "Università di Padova"),  # the name the list had
        ("unipd", "Università di Padova"),
    ],
)
def test_an_italian_university_is_found_by_the_names_it_goes_by(typed, name):
    assert universities.search(typed, "IT")[0].name == name
    assert universities.search(typed, "FR")[0].name == name  # an Italian student in Paris


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("Università degli Studi di Milano-Bicocca", "Università di Milano-Bicocca"),
        ("Università degli Studi di Roma La Sapienza", "Sapienza Università di Roma"),
        ("Politecnico di Torino", "Politecnico di Torino"),
        ("Polytechnic Institute of Turin", "Politecnico di Torino"),
        ("Bocconi", "Università Bocconi"),
        ("Politecnico", None),  # three of them
        ("Roma", None),
    ],
)
def test_an_italian_name_in_full_or_short_is_one_university(typed, name):
    found = universities.called(typed, "IT")
    assert (found.name if found else None) == name


def test_the_italian_list_is_whole_and_no_name_is_two_universities():
    listed = universities._italian()
    assert len(listed) == 99 and len({u.name for u in listed}) == 99
    assert sum(bool(u.moodle) for u in listed) == 8
    named: dict[str, str] = {}
    for uni in listed:
        assert uni.domains and all(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", d) for d in uni.domains), uni.name
        assert re.fullmatch(r"([a-z0-9-]+\.)+it(/[a-z]+)?|", uni.moodle), uni.name
        for name in (uni.name, *uni.also):
            assert named.setdefault(universities.fold(name), uni.name) == uni.name, name
    # The list everyone else is in no longer has them under another name.
    everyone = [u.name for u, *_ in universities._all()]
    assert "University of Bologna" not in everyone and everyone.count("Università di Bologna") == 1


def test_a_known_moodle_is_tried_before_the_usual_addresses():
    asked = []

    def probe(site):
        asked.append(site)
        if site == "https://virtuale.unibo.it":
            return {"enablewebservices": 1, "enablemobilewebservice": 1, "sitename": "Virtuale"}
        raise SourceError("no answer")

    found = service.moodle_of_university("Università di Bologna", "Europe/Rome", probe)
    assert found["site"] == "https://virtuale.unibo.it"
    assert service._university_moodles("Università di Pisa", "Europe/Rome")[0] != "https://"  # none known


def test_who_had_the_lists_old_name_is_at_the_same_university_as_who_joins_now(tmp_path):
    plan = service.start_subscription(tz="Europe/Rome", ics=_lessons(), now=NOW)
    service.save_subscription(tmp_path, plan)
    form = {"handle": "ada", "university": "unibo", "year": "1", "old_enough": "1"}
    service.save_profile(tmp_path, plan.token, form, tz="Europe/Rome")
    kept = service._store(tmp_path)
    with kept.connection() as db:  # as it was written until now
        db.execute("UPDATE profiles SET university = 'University of Bologna', country = 'IT'")
    assert social.settle_universities(kept) == 1 and social.settle_universities(kept) == 0
    assert service.profile_of(tmp_path, plan.token)["university"] == "Università di Bologna"


# -- EasyStaff: the page's address, written as its calendar's ----------------------------------------


def test_an_easystaff_page_gives_its_calendar_with_what_the_student_ticked_then_with_all():
    ticked, dated, whole = timetables.calendar_addresses(STATALE)
    for address in (ticked, dated, whole):
        parts = urlsplit(address)
        assert parts.netloc == "easystaff.example"
        assert parts.path == "/PortaleStudenti/export/ec_download_ical_list.php"
        asked = parse_qs(parts.query, keep_blank_values=True)
        assert asked["corso"] == ["F1X"] and asked["anno"] == ["2026"] and asked["anno2[]"] == ["F1X|1"]
        assert "only_grid" not in asked and "highlighted_date" not in asked  # how it is drawn
    assert "ar_codes_=EC1%7CEC2" in ticked and "ar_codes_" not in whole
    # The week the page was open on would keep the calendar to its semester.
    assert "date=" not in ticked and "date=05-10-2026" in dated and "date=" not in whole


def test_another_address_is_left_as_it_is_and_a_page_with_no_course_is_said():
    for link in (
        "https://x.example/cal.ics",
        "https://ade.example.fr/jsp/custom/x.jsp?resources=5",
        "https://edt.example.fr/index.php?include=group&id=5",  # another's page, with a word in common
        "https://x.example/easycourse.ics",
        "https://[broken",
        "",
    ):
        assert timetables.calendar_addresses(link) == [] and not timetables.is_page(link)
    for link in (
        "https://easystaff.example/PortaleStudenti/",
        "https://easystaff.example/PortaleStudenti",
        "https://easyacademy.example/AgendaStudentiUnitn/index.php?view=home&_lang=it",
        "https://other.example/orari/index.php?view=easycourse&_lang=it",
        "https://easystaff.example/PortaleStudenti/index.php?view=rooms&include=rooms",
    ):
        with pytest.raises(SourceError, match="choose your course and your year"):
            timetables.calendar_addresses(link)


def test_the_first_address_that_answers_is_the_one_kept():
    asked = []

    def fetch(url):
        asked.append(url)
        if "ar_codes_" in url:
            raise service.UnreadableLink("the link answered with an error (500 Server Error)")
        return _lessons()

    body, link = service.read_timetable(STATALE, fetch)
    assert len(asked) == 3 and link == asked[2] and "ar_codes_" not in link and body == _lessons()
    # Both refused: what the last one said.
    with pytest.raises(service.UnreadableLink, match="500"):
        service.read_timetable(STATALE, lambda url: fetch(STATALE))
    with pytest.raises(service.UnreadableLink, match="choose your course"):
        service.read_timetable("https://easystaff.example/PortaleStudenti/", fetch)
    with pytest.raises(service.UnreadableLink):  # no address at all: refused, not an error of the app's
        service.read_timetable("https://[broken")


def test_a_calendar_with_nothing_in_it_gives_way_to_one_with_lessons():
    ticked, dated, whole = timetables.calendar_addresses(STATALE)
    empty = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nEND:VCALENDAR\r\n"
    assert service.read_timetable(STATALE, lambda url: _lessons() if url == dated else empty) == (
        _lessons(),
        dated,
    )
    # In the holidays all are empty: the first is kept, and followed until the lessons are there.
    assert service.read_timetable(STATALE, lambda url: empty) == (empty, ticked)

    def one_refuses(url):
        if url == whole:
            raise service.UnreadableLink("the link answered with an error (500 Server Error)")
        return empty

    assert service.read_timetable(STATALE, one_refuses) == (empty, ticked)
    assert service.read_timetable("https://x.example/cal.ics", lambda url: empty)[0] == empty


# -- Bologna and University Planner: their page's own answers, as a calendar --------------------------


def _seen(ics: bytes) -> list[tuple[str, str]]:
    """What a calendar's file says, by the clock in Rome."""
    begins = datetime(2026, 9, 1, tzinfo=timetables.ROME)
    events = calendar_io.expand_events(ics.decode(), begins, begins.replace(year=2027))
    return [(e.summary, e.start.astimezone(timetables.ROME).strftime("%Y-%m-%d %H:%M")) for e in events]


def _bologna(url, body):
    """What corsi.unibo.it answers: the lessons between two days, each with more than is needed."""
    parts = urlsplit(url)
    asked = dict(parse_qsl(parts.query, keep_blank_values=True))
    assert parts.path == "/laurea/informatica/orario-lezioni/@@orario_reale_json" and body is None
    assert asked["anno"] == "1" and asked["curricula"] == "000-000"
    begins, ends = date.fromisoformat(asked["start"]), date.fromisoformat(asked["end"])
    assert 0 < (ends - begins).days <= 30
    days = (date(2026, 10, 5), date(2026, 10, 12), date(2026, 11, 2), date(2026, 12, 14))
    return [
        {
            "cod_modulo": "00819_1",
            "title": "PROGRAMMAZIONE / (1) Modulo 1",
            "docente": "A Teacher",
            "start": f"{day}T09:00:00",
            "end": f"{day}T11:00:00",
            "aule": [{"des_risorsa": "AULA 1.1", "des_piano": "Piano Terra"}],
        }
        for day in days
        if begins <= day <= ends
    ]


def test_bolognas_page_becomes_a_calendar_a_month_at_a_time_and_is_kept_a_while():
    asked = []

    def ask(url, body):
        asked.append(url)
        return _bologna(url, body)

    made = timetables.read(BOLOGNA, ask, today=date(2026, 10, 5))
    assert timetables.read(BOLOGNA, ask, today=date(2026, 10, 5)) == made
    assert len(asked) == 6  # from September to the end of January, once for a whole class
    assert b"A Teacher" not in made and b"AULA 1.1" in made
    # Rome's clock, before the end of October and after.
    assert _seen(made) == [
        ("PROGRAMMAZIONE / (1) Modulo 1", f"2026-{day} 09:00") for day in ("10-05", "10-12", "11-02", "12-14")
    ]


def test_a_course_with_no_year_chosen_is_said_and_a_changed_page_too():
    with pytest.raises(SourceError, match="choose your course and your year"):
        timetables.read("https://corsi.unibo.it/laurea/informatica", _bologna)
    for changed in ({"error": "gone"}, [{"name": "x"}], None, [{"title": "x", "start": "soon", "end": ""}]):
        with pytest.raises(SourceError, match=r"corsi\.unibo\.it no longer answers as"):
            timetables.read(BOLOGNA, lambda url, body, changed=changed: changed)


def test_a_university_planner_page_becomes_a_calendar():
    def ask(url, body):
        parts = urlsplit(url)
        assert parts.netloc == "unipi.up.cineca.it"
        if parts.path == "/api/Clienti/cercaPerDominio":
            assert parse_qs(parts.query) == {"dominio": ["unipi.up.cineca.it"]} and body is None
            return {"id": "client-1", "nome": "x"}
        assert parts.path == "/api/Impegni/getImpegniCalendarioPubblico"
        assert body["linkCalendarioId"] == "0123456789abcdef01234567" and body["clienteId"] == "client-1"
        assert body["dataInizio"] == "2026-08-31T22:00:00.000Z"  # the first of September in Rome
        return [
            {
                "nome": "ANALISI MATEMATICA 1 - Canale A",
                "dataInizio": "2026-10-06T07:00:00.000Z",
                "dataFine": "2026-10-06T09:00:00.000Z",
                "docenti": [{"cognome": "Teacher"}],
                "aule": [{"descrizione": "Fib M1"}],
            },
            {
                "nome": "FISICA",
                "dataInizio": "2026-11-03T08:00:00.000Z",
                "dataFine": "2026-11-03T10:00:00.000Z",
                "aule": [],
            },
        ]

    made = timetables.read(PISA, ask, today=date(2026, 10, 5))
    assert b"Teacher" not in made and b"Fib M1" in made
    assert _seen(made) == [
        ("ANALISI MATEMATICA 1 - Canale A", "2026-10-06 09:00"),
        ("FISICA", "2026-11-03 09:00"),
    ]


@pytest.mark.parametrize(
    ("today", "begins"),
    [
        (date(2026, 9, 20), "2026-09-01"),
        (date(2027, 1, 10), "2026-09-01"),
        (date(2027, 2, 3), "2027-02-01"),
        (date(2027, 7, 30), "2027-02-01"),
        (date(2027, 8, 20), "2027-09-01"),
    ],
)
def test_the_half_of_the_year_is_read_from_its_start_and_two_months_ahead(today, begins):
    asked = []
    timetables.read(
        BOLOGNA, lambda url, body: asked.append(dict(parse_qsl(urlsplit(url).query))) or [], today
    )
    assert asked[0]["start"] == begins
    assert (date.fromisoformat(asked[-1]["end"]) - max(today, date.fromisoformat(begins))).days >= 60


def test_a_page_is_asked_with_the_refusals_of_a_link(monkeypatch):
    monkeypatch.setattr(service, "_ask", lambda url, body, allow_private: _bologna(url, body))
    assert b"PROGRAMMAZIONE" in service.fetch_calendar(BOLOGNA)

    def refused(url, body, allow_private):
        raise SourceError("the link answered with an error (404 Not Found)")

    timetables._kept.clear()
    monkeypatch.setattr(service, "_ask", refused)
    with pytest.raises(service.UnreadableLink, match="404"):
        service.fetch_calendar(BOLOGNA)


class _Answers(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        kind = self.headers["Accept"]
        self._send(404 if self.path == "/missing" else 200, json.dumps({"asked": kind}).encode())

    def do_POST(self) -> None:
        told = self.rfile.read(int(self.headers["Content-Length"]))
        self._send(200, json.dumps([self.headers["Content-Type"], json.loads(told)]).encode())

    def _send(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


def test_asking_an_address_for_json(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Answers)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_port}"
    try:
        assert sources.ask(f"{site}/x", allow_private=True) == {"asked": "application/json"}
        assert sources.ask(f"{site}/x", {"a": 1}, allow_private=True) == ["application/json", {"a": 1}]
        with pytest.raises(SourceError, match="404"):
            sources.ask(f"{site}/missing", allow_private=True)
        with pytest.raises(SourceError, match="not on the public internet"):
            sources.ask(f"{site}/x")
        monkeypatch.setattr(sources, "MAX_BYTES", 5)
        with pytest.raises(SourceError, match="larger than"):
            sources.ask(f"{site}/x", allow_private=True)
    finally:
        server.shutdown()


# -- the question on the page ----------------------------------------------------------------------


def _lessons() -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//EN"]
    for i, title in enumerate(("ANALISI MATEMATICA 1 (A-L)", "FISICA GENERALE - Turno 1")):
        lines += ["BEGIN:VEVENT", f"UID:{i}@test", "DTSTAMP:20260901T080000Z", f"SUMMARY:{title}"]
        lines += [f"DTSTART:2026100{5 + i}T080000Z", f"DTEND:2026100{5 + i}T100000Z"]
        lines += ["RRULE:FREQ=WEEKLY;COUNT=12", "END:VEVENT"]
    return ("\r\n".join([*lines, "END:VCALENDAR"]) + "\r\n").encode()


def _web(tmp_path, **extra):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(
        store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None, **extra
    )
    return TestClient(create_app(config))


@pytest.mark.parametrize(
    ("link", "way"),
    [
        (STATALE, "italy"),
        ("https://gestionedidattica.example.it/PortaleStudenti/index.php?view=easycourse", "italy"),
        ("https://kairos.example.it/agendaweb/index.php?include=corso", "italy"),
        ("https://easyacademy.example.it/agendastudenti/", "italy"),
        (BOLOGNA, "italy"),
        (PISA, "italy"),
        ("https://example.it/orario.ics", ""),
    ],
)
def test_an_italian_address_says_which_answer_it_is(link, way):
    assert service.timetable_way(link) == way


def test_italy_comes_first_in_italian_and_after_the_others_elsewhere(tmp_path):
    with _web(tmp_path) as web:
        pages = {lang: unescape(web.get(f"/start?lang={lang}").text) for lang in ("en", "fr", "it")}
    ways = {lang: re.findall(r'id="way-(\w+)"', page) for lang, page in pages.items()}
    assert ways["it"][0] == "italy" and ways["it"][1] == "pegasus"
    assert ways["en"] == ways["fr"] == list(service.TIMETABLE_WAYS)
    assert sorted(ways["it"]) == sorted(service.TIMETABLE_WAYS)
    assert "Un'università italiana" in pages["it"] and "copia l'indirizzo della pagina" in pages["it"]


def test_a_plan_is_made_from_the_address_of_the_page(tmp_path):
    asked = []

    def fetch(url):
        asked.append(url)
        return _lessons()

    with _web(tmp_path, fetch=fetch) as web:
        answer = web.post(
            "/start", data={"way": "italy", "link": STATALE, "tz": "Europe/Rome"}, follow_redirects=False
        )
        assert answer.status_code == 303
        token = re.search(r"/p/([\w-]+)", answer.headers["location"])[1]
        assert asked == [timetables.calendar_addresses(STATALE)[0]]  # and it is read from there again
        sub = service.load_subscription(tmp_path, token)
        assert sub.source_url == asked[0]
        # An Italian timetable has no exams in it: its courses are offered, each with a day to give.
        assert service.timetable_found(sub, NOW)["courses"] == 2
        assert sorted(service.setup_view(sub)["no_exam"]) == ["ANALISI MATEMATICA 1", "FISICA GENERALE"]
        # No course chosen on the page yet: its steps again, with why.
        bare = web.post("/start", data={"way": "italy", "link": "https://x.example/PortaleStudenti/"})
        page = unescape(bare.text)
    assert bare.status_code == 400
    opened = re.findall(r'id="way-(\w+)" open>(.*?)</details>', page, re.S)
    assert [key for key, _ in opened] == ["italy"] and "choose your course and your year" in opened[0][1]
