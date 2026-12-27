"""
A timetable read from the page a university shows it on (DECISIONS.md D363).

Many universities in Italy give a student no calendar's address, or hide the one they have.
What every student has is the page itself, open on their course, and its address at the top
of the browser. Three systems are told from that address alone:

- **EasyStaff's portals** ("Portale Studenti", "Agenda Web", EasyAcademy), each at its own
  university's address. The page has the same lessons as a calendar beside it, at
  `export/ec_download_ical_list.php` with the page's own choices, so the address is only
  written another way (`calendar_addresses`). As two students' projects do it, for two
  universities: github.com/raffaelecalza/unimi-calendar (Milan) and github.com/fgaz/unitncal
  (Trento).
- **The University of Bologna's** courses, `corsi.unibo.it`: the page asks for its lessons as
  JSON, at most a month or so at a time, as github.com/cartabinaria/unibo-go reads them.
- **University Planner**, Cineca's, at `….up.cineca.it/calendarioPubblico/…`: the client's
  number, then its calendar, as github.com/UniPi-Orari/api-wrapper asks for them.

The last two become a calendar here (`read`), kept a few hours since a class shares one page.
A teacher's name in an answer is left where it is: a plan needs the course, the hours, the room.

None of the three is promised by who runs it. What they answer was read in those projects, on
2026-12-27, not asked of any university: a page that changes is refused in words that say so,
and the other ways in are beside it.
"""

from __future__ import annotations

import re
import time as _clock
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event

from . import APP_NAME
from .i18n import _
from .sources import SourceError, parts_of

ROME = ZoneInfo("Europe/Rome")
Ask = Callable[[str, Mapping[str, Any] | None], Any]  # an address, what to send it, its JSON

# -- EasyStaff ------------------------------------------------------------------------------------

_PORTAL = re.compile(
    r"/(?:portalestudenti|agendastudenti|agendaweb|easycourse)\w*(?:/(?:index\.php)?)?$", re.IGNORECASE
)
_ON_THE_PAGE = frozenset(  # how the page draws the lessons, not which
    ("highlighted_date", "list", "col_cells", "empty_box", "only_grid", "week_grid_type", "all_events")
)
# The week the page is open on. A calendar asked with it may stop at that semester, so unitncal leaves it out.
_DATED = _ON_THE_PAGE | {"date"}
_TICKED = _DATED | {"ar_codes_", "ar_select_"}  # and the lessons ticked on the page


def calendar_addresses(link: str) -> list[str]:
    """Where the calendar of an EasyStaff page may be read, best first; [] for any other address: what the
    student ticked on the page, the whole year; the same as the page has it, its week too; all the lessons."""
    parts = parts_of(link)
    asked = parse_qsl(parts.query, keep_blank_values=True)
    said = dict(asked)
    easy = said.get("view") == "easycourse" and parts.path.endswith(("/index.php", "/"))
    if not easy and not _PORTAL.search(parts.path):
        return []
    if "include" not in said or said.get("view", "easycourse") != "easycourse":
        raise SourceError(_not_chosen())
    folder = parts.path.rpartition("/")[0]
    out = []
    for less in (_DATED, _ON_THE_PAGE, _TICKED):
        query = urlencode([(name, value) for name, value in asked if name not in less])
        address = urlunsplit(
            (parts.scheme, parts.netloc, f"{folder}/export/ec_download_ical_list.php", query, "")
        )
        if address not in out:
            out.append(address)
    return out


def _not_chosen() -> str:
    return _(
        "That page shows no timetable yet: "
        "choose your course and your year on it, then copy its address again"
    )


# -- Bologna and University Planner -----------------------------------------------------------------

_BOLOGNA = re.compile(
    r"^/(laurea|magistrale|magistralecu|singlecycle|1cycle|2cycle)/([\w.-]+)(?:/|$)", re.IGNORECASE
)
_PLANNER = re.compile(r"/calendarioPubblico/(?:linkCalendarioId=)?([0-9a-f]{16,40})", re.IGNORECASE)
A_MONTH = timedelta(days=30)  # Bologna refuses to be asked for much more at once
AHEAD = timedelta(days=60)
KEPT_FOR = 3 * 3600.0  # seconds: a class of a hundred reads its page once, not a hundred times
_kept: dict[str, tuple[float, bytes]] = {}


def is_page(link: str) -> bool:
    """Whether `read` makes a calendar of this address."""
    parts = parts_of(link)
    host = (parts.hostname or "").lower()
    return bool(
        (host == "corsi.unibo.it" and _BOLOGNA.match(parts.path))
        or (host.endswith(".up.cineca.it") and _PLANNER.search(parts.path))
    )


def read(link: str, ask: Ask, today: date | None = None) -> bytes:
    """The calendar of a page `is_page` knows: its lessons from the start of this half of the year on."""
    link = link.strip()
    at, body = _kept.get(link, (0.0, b""))
    if body and _clock.monotonic() - at < KEPT_FOR:
        return body
    today = today or datetime.now(ROME).date()
    begins = date(today.year - (today.month < 2), 2 if 2 <= today.month < 8 else 9, 1)
    ends = max(begins + timedelta(days=153), today + AHEAD)
    parts = urlsplit(link)
    planner = _PLANNER.search(parts.path)
    try:
        lessons = (
            _of_planner(str(parts.hostname), planner[1], begins, ends, ask)
            if planner
            else _of_bologna(link, begins, ends, ask)
        )
        body = _calendar(lessons)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise SourceError(
            _(
                "{host} no longer answers as its timetable's page did, so it cannot be read",
                host=parts.hostname,
            )
        ) from exc
    if len(_kept) > 500:
        _kept.clear()
    _kept[link] = (_clock.monotonic(), body)
    return body


Lesson = tuple[str, datetime, datetime, str]  # its course, from, to, the room


def _when(stamp: str) -> datetime:
    """A time as they write it: with its zone, or Rome's when it has none."""
    at = datetime.fromisoformat(stamp)
    return at.replace(tzinfo=ROME) if at.tzinfo is None else at.astimezone(ROME)


def _of_bologna(link: str, begins: date, ends: date, ask: Ask) -> list[Lesson]:
    parts = urlsplit(link)
    found = _BOLOGNA.match(parts.path)
    asked = dict(parse_qsl(parts.query))
    if found is None or not asked.get("anno", "").isdigit():
        raise SourceError(_not_chosen())
    kind, course = found[1].lower(), found[2]
    page = "timetable" if "cycle" in kind else "orario-lezioni"
    chosen = {"anno": asked["anno"], "curricula": asked.get("curricula", "")}
    lessons: list[Lesson] = []
    while begins < ends:
        until = min(begins + A_MONTH, ends)
        query = urlencode({**chosen, "start": begins.isoformat(), "end": until.isoformat()})
        address = f"https://corsi.unibo.it/{kind}/{course}/{page}/@@orario_reale_json?{query}"
        for x in ask(address, None):
            rooms = x.get("aule") or [{}]
            room = str(rooms[0].get("des_risorsa") or "")
            lessons.append((str(x["title"]), _when(x["start"]), _when(x["end"]), room))
        begins = until
    return lessons


def _of_planner(host: str, calendar: str, begins: date, ends: date, ask: Ask) -> list[Lesson]:
    api = f"https://{host}/api"
    client = ask(f"{api}/Clienti/cercaPerDominio?{urlencode({'dominio': host})}", None)["id"]

    def stamp(day: date) -> str:
        return datetime.combine(day, time(), tzinfo=ROME).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    answer = ask(
        f"{api}/Impegni/getImpegniCalendarioPubblico",
        {
            "mostraImpegniAnnullati": False,
            "mostraIndisponibilitaTotali": False,
            "linkCalendarioId": calendar,
            "clienteId": client,
            "pianificazioneTemplate": False,
            "dataInizio": stamp(begins),
            "dataFine": stamp(ends),
        },
    )
    lessons = []
    for x in answer:
        rooms = x.get("aule") or [{}]
        room = str(rooms[0].get("descrizione") or "")
        lessons.append((str(x["nome"]), _when(x["dataInizio"]), _when(x["dataFine"]), room))
    return lessons


def _calendar(lessons: list[Lesson]) -> bytes:
    """Lessons as a calendar's file, each once, in order."""
    cal = Calendar()
    cal.add("prodid", f"-//{APP_NAME}//timetable page//EN")
    cal.add("version", "2.0")
    for name, begins, ends, room in sorted(set(lessons), key=lambda x: (x[1], x[0], x[3])):
        event = Event()
        event.add("uid", sha256(f"{name}|{begins.isoformat()}|{room}".encode()).hexdigest()[:32])
        event.add("dtstamp", begins)
        event.add("summary", " ".join(name.split()))
        event.add("dtstart", begins)
        event.add("dtend", ends)
        if room:
            event.add("location", room)
        cal.add_component(event)
    return cal.to_ical()
