"""
Calendar ingestion and export.

This is stage 1 of the architecture in the November 2025 proposal — "parse user
input" — which the January submission declared and never implemented. Appendix
A.3 contained:

    def parse_user_calendar(file_path, days=60):
        \"\"\"Parses a user's .ics calendar file.\"\"\"
        # ... (File reading logic with icalendar library) ...
        return grid, subjects

with the import commented out and the body a comment. The scheduler therefore
only ever ran on `apply_mock_schedule()`, so nothing in the reported results was
ever tested against a real calendar.

Why .ics rather than a Google Calendar integration
--------------------------------------------------
RFC 5545 is the lowest common denominator that every calendar already speaks:
Google Calendar, Apple Calendar, Outlook and Notion Calendar all export and
import it. That means no OAuth, no API keys, no client verification, and a demo
that runs on a stranger's machine with their real timetable. A Google Calendar
adapter is a later convenience on top of this, not a prerequisite.

Four decisions that matter, all of which are easy to get silently wrong
----------------------------------------------------------------------
1. **Busy intervals round outward.** A lecture from 18:10 to 18:50 blocks both
   the 18:00 and 18:30 slots. Rounding to nearest would leave half a lecture
   marked free, and the scheduler would cheerfully book study time inside it.
   The asymmetry is deliberate: over-blocking costs a study slot, under-blocking
   produces a plan the student cannot follow.

2. **RRULE expansion is mandatory, not optional.** A student's calendar is mostly
   recurring lectures. A parser that reads DTSTART and ignores RRULE sees one
   lecture where there are thirteen weeks of them, marks the rest of the term
   free, and produces a schedule that collides with every class after the first.

3. **Slots are indexed by local wall clock.** Which means a day containing a DST
   transition has 23 or 25 real hours mapped onto 48 half-hour slots. The
   alternative — indexing by elapsed UTC — would shift every lecture by an hour
   after the transition, which is far worse. The residual error is one hour of
   drift in the elapsed-time arithmetic, and FSRS stability is measured in days,
   so it costs about 1/24 of a day on the affected interval. Stated rather than
   hidden; see `test_calendar_io.py`.

4. **A naive UNTIL against an aware DTSTART raises in dateutil.** This is the
   single most common .ics parsing crash, and real exports from real calendars
   contain it. Normalised here instead of propagating.
"""

from __future__ import annotations

import functools
import html
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as part
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any, cast
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from icalendar import Calendar, Event, vDuration

from . import APP_NAME
from .timegrid import SLOTS_PER_DAY, TimeGrid

DEADLINE_KEYWORDS: tuple[str, ...] = (
    "exam",
    "examination",
    "examen",
    "exame",
    "esame",
    "appello",
    "midterm",
    "final",
    "quiz",
    "test",
    "controllo",
    "prova",
    "preappello",
    "esonero",  # an Italian midterm, by three of its names
    "parziale",
    "compitino",
    "parcial",
    "klausur",
    "prüfung",
    "tentamen",
    "contrôle",
    "partiel",
    "épreuve",
    "devoir surveillé",
    *(
        "ctrl",
        "cc1",
        "cc2",
        "cc3",
    ),  # an engineering school's "ABC-1102 - CTRL", a contrôle continu by its number
)
# Words that name an assessment only when nothing in the title says it is a class:
# "Final Cut Pro workshop" and "Test lab" are not exams; "CS 101 Final" is.
WEAK_KEYWORDS = frozenset({"final", "test", "quiz"})


@dataclass(frozen=True, slots=True)
class BusyEvent:
    """One occurrence of a calendar event, resolved to a concrete local interval."""

    start: datetime
    end: datetime
    summary: str
    # An all-day event its calendar marks as free time (RFC 5545 TRANSP:TRANSPARENT: a
    # birthday, a public holiday): shown, not busy (AUDIT.md item 209).
    free: bool = False
    # D392: its name in its calendar (UID), and its title and room as written there, to tell the class it is
    # of. Not part of what makes two events the same: a lecture saved twice has two names.
    uid: str = part(default="", compare=False, repr=False)
    title: str = part(default="", compare=False, repr=False)
    room: str = part(default="", compare=False, repr=False)

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @property
    def all_day(self) -> bool:
        return self.start.time() == time(0, 0) and self.duration >= timedelta(days=1)


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #


def _as_datetime(value, zone: tzinfo) -> tuple[datetime, bool]:
    """Coerce a DTSTART/DTEND value to an aware datetime in `zone`.

    Returns the datetime and whether the original was a DATE (all-day).
    """
    if isinstance(value, datetime):
        aware = value if value.tzinfo else value.replace(tzinfo=zone)
        return aware.astimezone(zone), False
    if isinstance(value, date):
        return datetime.combine(value, time(0, 0), tzinfo=zone), True
    raise TypeError(f"unsupported date value {value!r}")


def _event_end(component: Any, start: datetime, was_date: bool, zone: tzinfo) -> datetime:
    if "DTEND" in component:
        end, _ = _as_datetime(component["DTEND"].dt, zone)
        return end
    if "DURATION" in component:
        return start + component["DURATION"].dt
    # RFC 5545: a DATE-valued DTSTART with no DTEND is one whole day.
    return start + (timedelta(days=1) if was_date else timedelta(0))


def _normalise_until(rule_text: str, dtstart: datetime) -> str:
    """Make UNTIL's awareness match DTSTART's.

    dateutil raises `ValueError: RRULE UNTIL values must be specified in UTC when
    DTSTART is timezone-aware`, and plenty of real exports violate that. Rather
    than let the crash reach the caller, coerce.
    """
    if "UNTIL" not in rule_text.upper():
        return rule_text
    parts = []
    for chunk in rule_text.split(";"):
        key, _, value = chunk.partition("=")
        if key.strip().upper() == "UNTIL" and dtstart.tzinfo is not None and not value.endswith("Z"):
            value = value.split("T")[0] + "T235959Z" if "T" not in value else value + "Z"
        parts.append(f"{key}={value}" if value else chunk)
    return ";".join(parts)


def decode_ics(data: bytes) -> str:
    """Bytes of an .ics file to text, tolerating what real files contain.

    RFC 5545 requires UTF-8, and Google's exports comply. But a file opened and
    re-saved in Windows Notepad picks up a byte-order mark, which decodes to
    U+FEFF and makes the parser raise on the very first line; `utf-8-sig` strips
    it. Bytes that are not valid UTF-8 are replaced rather than raised, since a
    single mangled character in a SUMMARY should not make a whole timetable
    unreadable.
    """
    return data.decode("utf-8-sig", errors="replace")


def expand_events(
    ics_text: str,
    window_start: datetime,
    window_end: datetime,
    zone: tzinfo | None = None,
    max_occurrences: int = 5000,
) -> list[BusyEvent]:
    """Every event occurrence overlapping the window, with RRULEs expanded.

    Occurrences are clipped to the window rather than dropped, so a lecture that
    began before the planning horizon still blocks its tail.

    The same timetable over the same window gives the same events, so they are kept
    (`_expanded`): a course's page and the Settings pages asked for them two or three
    times each, about 80 ms a time on the sample semester (DECISIONS.md D106). The
    events are frozen; each caller gets its own list.
    """
    return list(
        _expanded(ics_text, window_start, window_end, zone or window_start.tzinfo or UTC, max_occurrences)
    )


@functools.lru_cache(maxsize=128)
def _expanded(
    ics_text: str, window_start: datetime, window_end: datetime, zone: tzinfo, max_occurrences: int
) -> tuple[BusyEvent, ...]:
    calendar = Calendar.from_ical(ics_text.lstrip("\ufeff"))
    timed = [
        each
        for each in calendar.walk("VEVENT")
        if "DTSTART" in each and isinstance(cast(Any, each["DTSTART"]).dt, datetime)
    ]
    beside = _told_beside(timed)
    programme = _programme([(_title_of(each, beside), "RRULE" in each) for each in timed])
    out: list[BusyEvent] = []
    # One time of a series moved or cancelled alone (RFC 5545 RECURRENCE-ID) is an event of
    # its own; the series no longer has it at its old hour (AUDIT.md item 212).
    replaced: set[tuple[str, datetime]] = set()
    for each in calendar.walk("VEVENT"):
        if "RECURRENCE-ID" in each:
            moment = cast(Any, each["RECURRENCE-ID"]).dt
            replaced.add((str(each.get("UID", "")), _as_datetime(moment, zone)[0]))

    # icalendar types a property value as a union of some thirty classes; which one
    # a property holds is only known at run time, and every access below is guarded
    # by a membership test. So the component is handled as dynamic here, once.
    component: Any
    for component in calendar.walk("VEVENT"):
        if "DTSTART" not in component:
            continue
        # RFC 5545 STATUS:CANCELLED: the lecture is not happening, so its time is
        # free (AUDIT.md item 31).
        if str(component.get("STATUS", "")).strip().upper() == "CANCELLED":
            continue
        # University exports often keep the status and write it in the title
        # instead: "Ethics, Grp: CM ., Salle: 4, COURS ANNULE" (AUDIT.md item 34).
        if _CANCELLED_TITLE.search(str(component.get("SUMMARY", ""))):
            continue
        start, was_date = _as_datetime(component["DTSTART"].dt, zone)
        end = _event_end(component, start, was_date, zone)
        length = max(end - start, timedelta(0))
        summary = _title_of(component, beside)
        if programme and summary.startswith(programme):
            cut = _AFTER_IT.match(summary, len(programme))
            summary = (cut and summary[cut.end() :].strip()) or summary
        # Only for whole days: a class a university export marks as free is still a class.
        free = was_date and str(component.get("TRANSP", "")).strip().upper() == "TRANSPARENT"
        uid, title, room = (str(component.get(k, "")) for k in ("UID", "SUMMARY", "LOCATION"))

        excluded: set[datetime] = set()
        if "EXDATE" in component:
            raw = component["EXDATE"]
            for item in raw if isinstance(raw, list) else [raw]:
                for entry in item.dts:
                    excluded.add(_as_datetime(entry.dt, zone)[0])

        if "RRULE" in component:
            rule_text = _normalise_until(component["RRULE"].to_ical().decode("utf-8"), start)
            occurrences = rrulestr(rule_text, dtstart=start).between(
                window_start - length, window_end, inc=True
            )
        else:
            occurrences = [start]

        for occurrence in occurrences[:max_occurrences]:
            if occurrence.tzinfo is None:
                occurrence = occurrence.replace(tzinfo=zone)
            occurrence = occurrence.astimezone(zone)
            if occurrence in excluded:
                continue
            if "RRULE" in component and (str(component.get("UID", "")), occurrence) in replaced:
                continue
            finish = occurrence + length
            if finish <= window_start or occurrence >= window_end:
                continue
            out.append(
                BusyEvent(
                    start=max(occurrence, window_start),
                    end=min(finish, window_end),
                    summary=summary,
                    free=free,
                    uid=uid,
                    title=title,
                    room=room,
                )
            )

    out.sort(key=lambda e: (e.start, e.end))
    return tuple(out)


def own_busy_times(
    ics_text: str, window_start: datetime, window_end: datetime, zone: tzinfo, ours: str = "cps-"
) -> list[tuple[datetime, datetime]]:
    """When a person is busy in their own calendar (DECISIONS.md D305): each stretch once,
    overlapping events as one, no title kept. Events the calendar marks as free time are
    left out, timed ones too, since the mark is the person's own here; so are this app's
    sessions (UIDs starting with `ours`), should the calendar hold a copy of them."""
    calendar = Calendar.from_ical(ics_text.lstrip("\ufeff"))
    kept = Calendar()
    for component in calendar.subcomponents:
        if component.name == "VEVENT":
            busy = str(component.get("TRANSP", "")).strip().upper() != "TRANSPARENT"
            if not busy or str(component.get("UID", "")).startswith(ours):
                continue
        kept.add_component(component)
    out: list[tuple[datetime, datetime]] = []
    for event in expand_events(kept.to_ical().decode("utf-8"), window_start, window_end, zone):
        if event.end <= event.start:
            continue
        if out and event.start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], event.end))
        else:
            out.append((event.start, event.end))
    return out


# --------------------------------------------------------------------------- #
# Events -> TimeGrid
# --------------------------------------------------------------------------- #


def busy_grid(
    events: Iterable[BusyEvent],
    start_date: date,
    days: int,
    slots_per_day: int = SLOTS_PER_DAY,
) -> TimeGrid:
    """Mark every slot that any event touches as busy.

    Outward rounding: `floor` on the start, `ceil` on the end. See decision 1 in
    the module docstring.
    """
    minutes_per_slot = 24 * 60 // slots_per_day
    grid = TimeGrid(days=days, slots_per_day=slots_per_day)

    for event in events:
        if event.free:
            continue
        first = _slot_index(event.start, start_date, minutes_per_slot, slots_per_day, math.floor)
        last = _slot_index(event.end, start_date, minutes_per_slot, slots_per_day, math.ceil)
        if last <= first:
            last = first + 1
        grid = grid.block(first, last - first)
    return grid


def _slot_index(
    moment: datetime, start_date: date, minutes_per_slot: int, slots_per_day: int, round_fn
) -> int:
    day_offset = (moment.date() - start_date).days
    minutes = moment.hour * 60 + moment.minute + moment.second / 60
    return day_offset * slots_per_day + int(round_fn(minutes / minutes_per_slot))


def load_availability(
    ics_text: str,
    start_date: date,
    days: int,
    zone_name: str = "UTC",
    slots_per_day: int = SLOTS_PER_DAY,
    study_window: tuple[float, float] | None = (8.0, 22.0),
) -> tuple[TimeGrid, list[BusyEvent]]:
    """The whole ingestion path: .ics text in, occupancy grid out.

    `study_window` is not a detail — it is the difference between a usable
    product and a joke. A calendar records when you are *busy*; nobody puts an
    event on Google Calendar for sleeping. Ingest a real timetable and the first
    free slot of every day is 00:00, so the scheduler dutifully proposes a study
    block at midnight. Measured on the test timetable: the first exported session
    landed at 00:00–01:30.

    So availability is busy-time *plus* stated preferences, and the preferences
    have to come from the user because they are not in the data. Pass None to opt
    out and get raw calendar occupancy.

    Returns the grid and the expanded occurrences, because a user told "no free
    slots on Tuesday" deserves to be shown which events said so.
    """
    zone = ZoneInfo(zone_name)
    window_start = datetime.combine(start_date, time(0, 0), tzinfo=zone)
    window_end = window_start + timedelta(days=days)
    events = expand_events(ics_text, window_start, window_end, zone)
    return availability_from_events(events, start_date, days, slots_per_day, study_window), events


def availability_from_events(
    events: Iterable[BusyEvent],
    start_date: date,
    days: int,
    slots_per_day: int = SLOTS_PER_DAY,
    study_window: tuple[float, float] | None = (8.0, 22.0),
) -> TimeGrid:
    """Occupancy grid from events, whatever produced them, plus the study window.

    The second half of `load_availability`, split out so that events typed into a
    table (`busy_from_table`) go through exactly the same path as an `.ics`.
    """
    grid = busy_grid(events, start_date, days, slots_per_day)
    if study_window is not None:
        earliest, latest = study_window
        if not 0 <= earliest < latest <= 24:
            raise ValueError("study_window must be (earliest, latest) with 0 <= earliest < latest <= 24")
        grid = grid.block_daily(latest, earliest)
    return grid


# --------------------------------------------------------------------------- #
# Busy time typed in by hand
# --------------------------------------------------------------------------- #

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


@dataclass(frozen=True, slots=True)
class BusyRow:
    """One row of a hand-typed timetable.

    Either weekly (`weekday`, 0 = Monday) or one-off (`on`, a date), never both.
    An `end` at or before `start` runs past midnight into the next day, so
    "23:00 to 07:00" is a night. `end` may be 24:00, written as `time.max`.
    `kind` is what the student called it ("class", "training", ...; "" when not
    said): every row is busy time alike, but a class is on campus, which is where
    a commute goes to (`service.commute_events`).
    """

    label: str
    start: time
    end: time
    weekday: int | None = None
    on: date | None = None
    kind: str = ""

    def __post_init__(self) -> None:
        if (self.weekday is None) == (self.on is None):
            raise ValueError(f"row {self.label!r}: give either a weekday or a date, not both or neither")
        if self.weekday is not None and not 0 <= self.weekday <= 6:
            raise ValueError(f"row {self.label!r}: weekday must be 0 (Monday) to 6 (Sunday)")

    @classmethod
    def parse(cls, row: BusyRow | Mapping[str, Any]) -> BusyRow:
        """Accept a BusyRow or a mapping such as a row of a UI table:
        `{"label": "Gym", "weekday": "Wed", "start": "19:00", "end": "20:30"}` or
        `{"label": "Dentist", "date": "2026-03-10", "start": "14:00", "end": "15:00"}`.
        """
        if isinstance(row, BusyRow):
            return row
        label = str(row.get("label") or row.get("what") or "Busy").strip()
        weekday = row.get("weekday")
        on = row.get("date", row.get("on"))
        return cls(
            label=label,
            start=_parse_clock(row.get("start"), label),
            end=_parse_clock(row.get("end"), label),
            weekday=_parse_weekday(weekday, label) if _present(weekday) else None,
            on=_parse_date(on, label) if _present(on) else None,
            kind=str(row.get("kind") or ""),
        )


def _present(value) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):  # an empty cell in a DataFrame
        return False
    return str(value).strip() != ""


def _parse_clock(value, label: str) -> time:
    if isinstance(value, time):
        return value
    text = str(value if value is not None else "").strip()
    if text in ("24:00", "24"):
        return time.max
    try:
        hours, _, minutes = text.partition(":")
        return time(int(hours), int(minutes or 0))
    except ValueError as exc:
        raise ValueError(f"row {label!r}: {text!r} is not a time of day like 09:30") from exc


def _parse_weekday(value, label: str) -> int:
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        return int(value)
    text = str(value).strip().lower()
    for index, name in enumerate(_WEEKDAYS):
        if len(text) >= 2 and name.startswith(text):
            return index
    raise ValueError(f"row {label!r}: {value!r} is not a weekday")


def _parse_date(value, label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError as exc:
        raise ValueError(f"row {label!r}: {value!r} is not a date like 2026-03-10") from exc


def busy_from_table(
    rows: Iterable[BusyRow | dict],
    start_date: date,
    days: int,
    zone_name: str = "UTC",
) -> list[BusyEvent]:
    """The same `BusyEvent`s an `.ics` would give, from hand-typed rows.

    For a student who would rather type "lectures Monday 9 to 11" than export a
    calendar. Occurrences are local wall-clock intervals in `zone_name`, clipped to
    the horizon exactly as `expand_events` clips, so everything downstream
    (the grid, exam detection by keyword, the planner) cannot tell the difference.
    """
    zone = ZoneInfo(zone_name)
    window_start = datetime.combine(start_date, time(0, 0), tzinfo=zone)
    window_end = window_start + timedelta(days=days)
    out: list[BusyEvent] = []
    for raw in rows:
        row = BusyRow.parse(raw)
        if row.on is not None:
            dates = [row.on]
        else:
            # from the day before the horizon, so a night that starts on the eve
            # still blocks the first morning
            dates = [
                start_date + timedelta(days=offset)
                for offset in range(-1, days + 1)
                if (start_date + timedelta(days=offset)).weekday() == row.weekday
            ]
        for day in dates:
            begin = datetime.combine(day, row.start, tzinfo=zone)
            if row.end == time.max:
                finish = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=zone)
            elif row.end <= row.start:
                finish = datetime.combine(day + timedelta(days=1), row.end, tzinfo=zone)
            else:
                finish = datetime.combine(day, row.end, tzinfo=zone)
            if finish <= window_start or begin >= window_end:
                continue
            out.append(BusyEvent(max(begin, window_start), min(finish, window_end), row.label))
    out.sort(key=lambda e: (e.start, e.end))
    return out


# --------------------------------------------------------------------------- #
# Deadlines
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class Deadline:
    """A test or exam found in the calendar."""

    subject: str
    when: datetime
    summary: str

    def days_from(self, start_date: date) -> float:
        return (self.when - datetime.combine(start_date, time(0, 0), tzinfo=self.when.tzinfo)) / timedelta(
            days=1
        )


def find_deadlines(
    events: Sequence[BusyEvent], keywords: Sequence[str] = DEADLINE_KEYWORDS
) -> list[Deadline]:
    """Pick out events whose title names an assessment.

    Keyword matching, deliberately: it is transparent, multilingual by extension,
    and wrong in ways a user can see and fix by renaming an event. An opaque
    classifier that silently mislabels "Test-driven development lecture" as an
    exam would be worse, not better. Earliest occurrence wins per subject, since
    that is the deadline that binds.

    Keywords match whole words, plural allowed, longest first, so "EXAMEN" is the
    keyword "examen" and never "exam" followed by "EN" (AUDIT.md item 29). The
    subject is the course name: see `_course_name`.
    """
    found: dict[str, Deadline] = {}
    for event in events:
        title = event.summary
        match = _assessment_match(title, tuple(keywords))
        if match is None:
            continue
        subject = _course_name(title, match) or title.strip()
        existing = found.get(subject.casefold())
        if existing is None or event.start < existing.when:
            found[subject.casefold()] = Deadline(subject=subject, when=event.start, summary=title)
    return sorted(found.values(), key=lambda d: d.when)


@functools.lru_cache(maxsize=8)
def _keyword_patterns(keywords: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(
        re.compile(rf"(?<!\w){re.escape(k)}s?(?!\w)", re.IGNORECASE)
        for k in sorted({k.lower() for k in keywords}, key=len, reverse=True)
    )


def _assessment_match(title: str, keywords: tuple[str, ...] = DEADLINE_KEYWORDS) -> re.Match[str] | None:
    """The first assessment word in `title`, longest keyword first, or None. A
    weak keyword alone (`WEAK_KEYWORDS`) does not count in a title that also names
    a kind of class."""
    matches = [m for p in _keyword_patterns(keywords) if (m := p.search(title))]
    strong = [m for m in matches if m.group(0).casefold().rstrip("s") not in WEAK_KEYWORDS]
    if strong:
        return strong[0]
    if matches and not _SESSION_WORD.search(title):
        return matches[0]
    return _BY_HOW.match(title)


# "Scritto Fisica 1", "Orale di Fisica 1": an Italian exam by how it is taken, first in the title alone, as
# "Italiano scritto" is a course, and so is "Scritto e parlato".
_BY_HOW = re.compile(r"\s*(?:scritto|orale)(?=\s*[-–—:]?\s+(?!ed?\s)\w)", re.IGNORECASE)


# What a learning platform names its deadlines. Moodle's calendar export
# (calendar/export_execute.php) writes each event's stored name as SUMMARY and the
# course's short name as CATEGORIES. The name is written when the activity is saved,
# from a language string in the language of whoever saved it (mod/assign/locallib.php:
# `get_string('calendardue', 'assign', $instance->name)`), so an Italian university's
# export says "è in scadenza", and one export can mix languages. Each language below is
# its Moodle 4.5 language pack's own strings (download.moodle.org, read 2026-11-19, D148):
# an assignment's due date (`calendardue`), a personal extension (`calendarextension`)
# and a quiz's close (`quizeventcloses`). The teacher's grading date
# (`calendargradingdue`) and a quiz's opening (`quizeventopens`) are not the student's
# deadlines: their strings differ from these, so they match none. Every language is tried
# on every event, whatever the app's language. (language, kind, string, with {$a} the name)
_MOODLE_DEADLINES: tuple[tuple[str, str, str], ...] = (
    ("en", "due", "{$a} is due"),
    ("en", "extension", "{$a} is due (extension)"),
    ("en", "close", "{$a} closes"),
    ("fr", "due", "{$a} doit être rendu"),
    ("fr", "extension", "{$a} doit être rendu (prolongation)"),
    ("fr", "close", "{$a} se termine"),
    ("it", "due", "{$a} è in scadenza"),
    ("it", "extension", "{$a} è in scadenza (estensione)"),
    ("it", "close", "{$a} chiude"),
    ("es", "due", "Vencimiento de {$a}"),
    ("es", "extension", "{$a} ha vencido (extensión)"),
    ("es", "close", "Se cierra {$a}"),
    ("de", "due", "{$a} ist fällig."),
    ("de", "extension", "{$a} ist fällig (Verlängerung)"),
    ("de", "close", "{$a} endet"),
    ("pt", "due", "Termina o prazo de '{$a}'"),
    ("pt", "extension", "Já terminou o prazo de '{$a}' (prolongar prazo)"),
    ("pt", "close", "Fecha '{$a}'"),
    ("pt_br", "due", "{$a} está marcado(a) para esta data"),
    ("pt_br", "extension", "{$a} está vencido (prorrogação)"),
    ("pt_br", "close", "Término de {$a}"),
    ("nl", "due", "{$a} moet worden ingeleverd"),
    ("nl", "extension", "{$a} moet klaar zijn (verlenging)"),
    ("nl", "close", "{$a} sluit"),
)


def _moodle_pattern(string: str) -> re.Pattern[str]:
    """A Moodle string as a pattern for a whole event name: {$a} is the activity's name;
    a final full stop may be missing (an older pack, a name edited by hand)."""
    before, after = string.split("{$a}")
    after = after.removesuffix(".")
    return re.compile(rf"^{re.escape(before)}(?P<name>.+?){re.escape(after)}\.?$")


_PLATFORM_DEADLINES = tuple((kind, _moodle_pattern(string)) for _, kind, string in _MOODLE_DEADLINES)


def _platform_deadline(summary: str) -> tuple[str, bool] | None:
    """The activity's name and whether this is a personal extension, if `summary` is
    how Moodle names a student's deadline in one of its languages; None otherwise. Two
    strings match the same event only when the activity's name is made of another
    string's words ("Se cierra is due"); then the table's order decides, English first
    (`tests/test_deadlines.py`)."""
    for kind, pattern in _PLATFORM_DEADLINES:
        match = pattern.match(summary)
        if match is not None and match.group("name").strip():
            return match.group("name").strip(), kind == "extension"
    return None


@dataclass(frozen=True, slots=True)
class Assignment:
    """A deadline from a learning platform's calendar export."""

    name: str
    course: str
    due: datetime


def find_assignments(ics_text: str, tz: str) -> list[Assignment]:
    """The deadlines in a learning platform's calendar (Moodle's export), one per
    assignment: a personal extension replaces the course's due date, and the
    course is the event's category. Sorted by due date."""
    zone = ZoneInfo(tz)
    try:
        calendar = Calendar.from_ical(ics_text)
    except ValueError as exc:
        raise ValueError(f"not a calendar file: {exc}") from exc
    found: dict[tuple[str, str], tuple[bool, Assignment]] = {}
    events: list[Any] = calendar.walk("VEVENT")
    for component in events:
        # Moodle escapes a name's "&" as "&amp;" (and < > as entities) before the export
        # writes it (core\formatting::format_string, AUDIT 105): undone once, here.
        summary = " ".join(html.unescape(str(component.get("SUMMARY", ""))).split())
        read = _platform_deadline(summary)
        if read is None or "DTSTART" not in component:
            continue
        due, _ = _as_datetime(component["DTSTART"].dt, zone)
        categories = component.get("CATEGORIES")
        if isinstance(categories, list):
            categories = categories[0] if categories else None
        course = (
            html.unescape(", ".join(str(c) for c in getattr(categories, "cats", [])))
            if categories is not None
            else ""
        )  # the course's short name is escaped the same way
        name, extension = read
        key = (name.casefold(), course.casefold())
        current = found.get(key)
        # A personal extension wins over the course's date; between two of a kind,
        # the later one (a date moved back).
        if current is None or (extension, due) > (current[0], current[1].due):
            found[key] = (extension, Assignment(name, course, due))
    return sorted((a for _, a in found.values()), key=lambda a: a.due)


@functools.lru_cache(maxsize=8192)  # AUDIT.md item 170: asked 1,700 to 2,200 times a page
def course_of(title: str) -> str:
    """The course a timetable event belongs to, or "" if the title names none.

    The same reading of a title as `_course_name`, without an assessment keyword:
    the first field that contains a letter, "Algebra 3" in "Algebra 3, Grp: CM .,
    Salle: 4", less a word that only says what kind of session it is, "Analysis"
    in "Analysis lecture" or "Fisica" in "Lezione di Fisica". A field that is only the
    student's year or the class's number ("L3 - Algèbre 3", "Séance 4: Algèbre 3") is
    passed over while another names a course (AUDIT 295). A lecture belongs to
    a subject when this equals the subject's name, ignoring case.
    """
    fields = _fields(title)
    return _first_course([f for f in fields if not _RANK.fullmatch(f)]) or _first_course(fields)


def _first_course(fields: Sequence[str]) -> str:
    for field in fields:
        words = field.split()
        if not any(c.isalpha() for c in "".join(words)):
            continue
        if words[0].casefold().rstrip(":") in ("grp", "group", "groupe", "salle", "room"):
            return ""
        whole = len(words)
        while words and _is_kind(words[0]):
            numbered = words.pop(0).casefold() in _NUMBERED
            if numbered and words and _NUMBER.fullmatch(words[0]):  # "TD 4 Algèbre 3"
                words.pop(0)
            if len(words) > 1 and words[0].casefold() in _CONNECTIVES:
                words.pop(0)
        while words:
            if _is_kind(words[-1]):
                words.pop()
            elif len(words) > 1 and words[-2].casefold() in _NUMBERED and _WHICH.fullmatch(words[-1]):
                del words[-2:]  # "Algèbre 3 TD 4", "Algèbre 3 TD G2"
            elif len(words) > 1 and (
                words[-1].casefold() in _CONNECTIVES or (whole > len(words) and _HALF.fullmatch(words[-1]))
            ):
                words.pop()
            else:
                break
        if name := " ".join(words).strip(" .-–—:·"):  # "Algebra 3 · Lecture 2"
            return name
    return ""


def find_lectures(
    events: Sequence[BusyEvent], keywords: Sequence[str] = DEADLINE_KEYWORDS
) -> list[tuple[str, BusyEvent]]:
    """Every event that is not an assessment, with the course it belongs to.

    Nothing here decides that an event *is* teaching: gym sessions come back as
    course "Gym". The service keeps only the events whose course is the name of a
    subject being planned, which is what makes a weekly "Gym" harmless.
    """
    out = []
    for event in events:
        if _assessment_match(event.summary, tuple(keywords)) is not None:
            continue
        course = course_of(event.summary)
        if course:
            out.append((course, event))
    return out


# Words that name the kind of session rather than the course.
_SESSION_WORDS = (
    "lecture",
    "lectures",
    "lesson",
    "lessons",
    "class",
    "seminar",
    "tutorial",
    "lab",
    "cours",
    "lezione",
    "lezioni",
    "vorlesung",
    "übung",
    "tutorium",
    "praktikum",
    "seminario",
    "esercitazione",
    "esercitazioni",
    "tutorato",
    "tutorati",
    "laboratorio",
    "laboratory",
    "hoorcollege",
    "werkcollege",
    "practicum",
    "practical",
    "discussion",
    "recitation",
    "workshop",
    "clase",
    "clases",
    "cm",
    "td",
    "tp",
)
_SESSION_WORD = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(w) for w in _SESSION_WORDS) + r")(?!\w)", re.IGNORECASE
)
# Those a number after is the class's ("TD 4"), where a lab's may be the course's ("Physics Lab 2").
_NUMBERED = frozenset(_SESSION_WORDS) - {"lab", "laboratory", "laboratorio", "class", "workshop"}
_NUMBER = re.compile(
    r"(?![23]D)(?:(?:[Gg]r?\.?)?\d{1,2}[A-Za-z]?|[A-Z]\d{1,2})"
)  # "TD 4 …", "TP B2 …", not "TP 3D"
_WHICH = re.compile(r"(?:[Gg]r?\.?)?\d{1,2}[A-Za-z]?|[A-Z]\d{0,2}")  # "TD 4", "TP G1A", "TD B"
_HALF = re.compile(r"(?:G|Gr|GR|gr)\.?\d{1,2}[A-Z]?")  # "TD Algorithmique G2"


def _is_kind(word: str) -> bool:
    """Whether a word says only what kind of session it is, with its number or without: "TD", "TD4"."""
    return word.casefold().rstrip("0123456789") in _SESSION_WORDS


# D316: which classes practise what a lecture taught, by the word their title gives, and which are labs:
# a course's "TD 3" is its third tutorial, not its third class. A lecture says "CM", "Lecture",
# "Vorlesung"; a title that says neither, or both, is counted with the lectures.
_PRACTISES = re.compile(
    r"(?<!\w)(?:t\.?d|travaux dirig[ée]s|tutorials?|tutori(?:um|en|a)|tutorat[oi]|seminars?|seminari[oe]?s?|"
    r"s[ée]minaires?|(?:ü|ue)bung(?:en)?|esercitazion[ei]|exercises?(?: class(?:es)?)?|exercices|"
    r"werkcolleges?|discussions?|recitations?|problem class(?:es)?|problemas)(?!\w)",
    re.IGNORECASE,
)
_LAB = re.compile(
    r"(?<!\w)(?:t\.?p|travaux pratiques|labs?|laborator(?:y|ies|i|io|ios)|praktik(?:um|a)|"
    r"practic(?:um|a|als?)|pr[áa]cticas?|workshops?)(?!\w)",
    re.IGNORECASE,
)
_TEACHES = re.compile(
    r"(?<!\w)(?:c\.?m|cours|lectures?|lessons?|lezion[ei]|vorlesung(?:en)?|vl|hoorcolleges?|clases?|"
    r"teor[ií]a|theory)(?!\w)",
    re.IGNORECASE,
)


def class_kind(title: str) -> str:
    """What kind of class a timetable's title says it is, its course's own name set aside: "practice" (a
    tutorial, exercises), "lab", or "" for a lecture and for a title that does not say."""
    name = course_of(title)
    rest = title.replace(name, " ", 1) if name else title
    kinds = [kind for kind, words in (("practice", _PRACTISES), ("lab", _LAB)) if words.search(rest)]
    return kinds[0] if len(kinds) == 1 and not _TEACHES.search(rest) else ""


# Words that say which assessment it is, not which course: "Examen terminal",
# "Examen final de Cálculo", "Esame scritto", "Klausur (schriftlich)".
_QUALIFIERS = frozenset(
    {
        "final", "finale", "finals", "terminal", "terminale", "parcial", "parziale", "partial",
        "intermediate", "intermédiaire", "written", "écrit", "écrite", "oral", "orale", "scritto",
        "schriftlich", "schriftliche", "mündlich", "mündliche", "retake", "resit", "rattrapage",
        "makeup", "make-up", "continu", "continue", "continuo", "continua",
        "scritta", "intermedia", "intermedio", "itinere", "straordinario", "straordinaria",
    }
)  # fmt: skip

# "COURS ANNULE", "annulée", "cancelled", "annullata", "entfällt": a session that
# is not happening, said in its title.
_CANCELLED_TITLE = re.compile(
    r"(?<!\w)(annul[ée]e?s?|cancell?ed|annullat[oaie]|entf[äa]llt|abgesagt)(?!\w)", re.IGNORECASE
)


# Connectives left behind when the keyword is removed: "Esame di Fisica",
# "Examen de physique", "Exam of Analysis".
_CONNECTIVES = ("di", "del", "della", "dello", "de", "du", "des", "of", "in", "für", "d'")

# What separates the fields of a decorated title: "Course, Grp: TYPE ., Salle: Room"
# (Pegasus's export), "EXAMEN - Course | Room", "Exam: Course, Room".
# A dash separates only with spaces around it, so "Semi-supervised learning" stays whole.
_FIELD_SEPARATORS = re.compile(r"\s*[,;|]\s*|\s+[-–—]\s+|:\s+")

# AUDIT 295: what a portal may write around a course's name. A label, with a colon, says only that the
# name follows; before it was known, every class of such a timetable was of one course, "Matière".
_NAMED = (
    r"(?:mati[èe]re|module|modulo|módulo|modul|course|corso|curso|kurs|insegnamento|enseignement|asignatura|"
    r"materia|disciplina|fach|vak|(?:lehr)?veranstaltung|unit[éy]?|ue|ec|ecue|subject|intitul[ée]|libell[ée]|"
    r"titre|title|activit[éy]|attività(?: didattica)?)(?:\s?\d[\d.]*)?"
)
_LABEL = re.compile(rf"(^|[,;|]\s*|\s[-–—]\s+){_NAMED}\s*:\s+(?=\w)", re.IGNORECASE)
# The same in an event's description, a line of its own.
_BESIDE = re.compile(rf"^\s*(?:{_NAMED}|cours)\s*:\s*(\S.*?)\s*$", re.IGNORECASE | re.MULTILINE)
# A kind of class in two words, as the one that stands for it.
_WRITTEN_OUT = (
    (re.compile(r"(?<!\w)cours magistr(?:al|aux)(?!\w)", re.IGNORECASE), "CM"),
    (re.compile(r"(?<!\w)travaux dirig[ée]s(?!\w)", re.IGNORECASE), "TD"),
    (re.compile(r"(?<!\w)travaux pratiques(?!\w)", re.IGNORECASE), "TP"),
    (re.compile(r"(?<!\w)(?:didattica|lezion[ei]|attività) frontal[ei](?!\w)", re.IGNORECASE), "Lezione"),
    (re.compile(r"(?<!\w)recupero (?:della )?lezion[ei](?!\w)", re.IGNORECASE), "Lezione"),
)
# Which of them, before the word that says of what: "I appello", "Seconda prova", "1er partiel", "First
# midterm", "2° canale".
_NTH = (
    r"(?:\d{1,2}\s?[°ªº]|\d{1,2}(?:st|nd|rd|th|er|[èe]re|[èe]me|e)|[IVX]{1,4}|prim[oa]|second[oa]|terz[oa]|"
    r"first|second|third|premi(?:er|ère)|deuxième|primera?|segund[oa]|tercera?|erste[rs]?|zweite[rs]?)"
)
# Italy's groups are halves of the alphabet and shifts, and a course in modules has one exam (AUDIT 309).
_GROUP = (
    r"(?:(?:grp|gr|group|groupe|gruppo|grupo|gruppe|canale|turno|modulo|mod|squadra)"
    r"(?:\.?\s?(?:n[°o.]\s?)?\d{1,2}|(?:\.\s?|\s)[A-Z](?:\s?[-–]\s?[A-Z])?)|"
    rf"{_NTH}\s+(?:canale|turno|modulo|gruppo))"
)
_ROOM = r"(?:salle|room|raum|aula|amphi\w*|h[öo]rsaal|sala|zaal|lokaal)"
# A group at a field's end, a group or a room after a stroke: "Algèbre 3 TD Groupe 2", "Algebra 3 / Raum 12".
_WHOSE = re.compile(rf"\s+(?:/\s+)?(?i:{_GROUP})$|\s+/\s+(?i:{_ROOM})\b.*$")
# A bracket that says whose class it is, where, or the course's number, not its name: "(Canale A-L)",
# "(A-L)", "(Aula 3)", "(cod. 12345)", an Italian degree's class "(LM-18)".
_ASIDE = re.compile(
    rf"\s*(?:(?i:{_GROUP}|{_ROOM}\b.*|cod(?:ice|e)?\b\.?:?\s*[\w./-]+)|[A-Z]\s?[-–]\s?[A-Z]|"
    r"L(?:M(?:G|CU|R)?)?[-/]\d{1,2})\s*"
)
# The student's year alone, or a class's number alone: no course's name while something else is.
_RANK = re.compile(
    r"[LM][1-3]|[1-5]A|S(?:10|[1-9])|"
    r"(?i:licence|master|bachelor|cpes|year|ann[ée]e|anno|semest(?:er|re)|s[ée]ance|session|sesi[óo]n|"
    r"sitzung|semaine|week|woche|settimana|semana)\s?(?:n[°o.]\s?)?\d{1,2}"
)
_PLACE = re.compile(
    rf"(?i:{_ROOM}|{_GROUP}|b[âa]t\w*|building|hall|campus|online|zoom|teams)\b.*|[A-Z]{{0,3}}[-. ]?\d[\w.-]*"
)
_AFTER_IT = re.compile(r"\s*[,;|]\s*|\s+[-–—]\s+|\s*:\s+")
PROGRAMME_SHARE = 0.8  # of a timetable's titles that begin alike, for that to be the programme's name
PROGRAMME_COURSES = 4  # courses that come back after it: fewer may be one course's own sessions


def _fields(title: str) -> list[str]:
    """What a decorated title is made of, less labels, brackets that say a kind of event, and groups."""
    for kind, short in _WRITTEN_OUT:
        title = kind.sub(short, title)
    title = _LABEL.sub(r"\1", _LABEL.sub(r"\1", _drop_parentheticals(title)))  # "UE 3 : Matière : …" has two
    fields = [f.strip(" .-–—:·") for f in _FIELD_SEPARATORS.split(title)]
    return [short for f in fields if (short := _WHOSE.sub("", f).strip())]


def _told_beside(events: Sequence[Any]) -> bool:
    """Whether a timetable names its courses in its events' descriptions ("Matière : Algèbre 3") and not in
    their titles, which are all "CM", or the group's name: so exports a portal called Educ-Horus, as those
    who mend it for themselves write (AUDIT 295). Where titles name two courses or more, they are read."""
    titles = {str(e.get("SUMMARY", "")).strip() for e in events}
    if (
        len(
            {_course_name(x, exam) if (exam := _assessment_match(x)) else course_of(x) for x in titles} - {""}
        )
        > 1
    ):
        return False
    named = {found[1].casefold() for e in events if (found := _BESIDE.search(str(e.get("DESCRIPTION", ""))))}
    return len(named) > 1


def _title_of(event: Any, beside: bool) -> str:
    """An event's title; with the course its description names first, where the titles name none."""
    title = str(event.get("SUMMARY", "")).strip()
    named = _BESIDE.search(str(event.get("DESCRIPTION", ""))) if beside else None
    return " - ".join(x for x in (named[1], title) if x) if named else title


def _programme(titles: Sequence[tuple[str, bool]]) -> str:
    """What nearly every title of a timetable begins with while what follows it is another course each
    time, coming back week after week: the name of the programme ("M1 Data - Optimisation - CM"), which is
    no course (AUDIT 295). "" when there is none: titles that begin with their course begin otherwise, and
    one course's own sessions are not four. `titles`: each event's, and whether it is a weekly series."""
    begins: Counter[str] = Counter()
    then: dict[str, Counter[str]] = defaultdict(Counter)
    for title, series in titles:
        times = 3 if series else 1
        cut = _FIELD_SEPARATORS.search(title)
        first = title[: cut.start()].strip() if cut else ""
        begins[first] += times
        if cut and first and (course := course_of(title[cut.end() :])) and not _PLACE.fullmatch(course):
            then[first][course.casefold()] += times
    if not begins:
        return ""
    first, times = max(begins.items(), key=lambda x: x[1])
    courses = sum(1 for seen in then[first].values() if seen >= 3)
    shared = times >= PROGRAMME_SHARE * sum(begins.values()) and courses >= PROGRAMME_COURSES
    return (
        first if first and shared and _first_course([first]) else ""
    )  # "TD" says a kind, and is read as one


def _drop_parentheticals(title: str) -> str:
    """A title without the brackets that say only what kind of event it is:
    "Algebra 3 (Lecture)", "[TD] Algebra 3", "Probability (Exam)", "Analysis ( )". A bracket that
    says something else, "Physics (Honours)", stays."""

    def keep(match: re.Match[str]) -> str:
        words = [w.casefold().rstrip("0123456789") for w in re.findall(r"[^\W\d_][\w'-]*", match.group(1))]
        noise = set(_SESSION_WORDS) | _QUALIFIERS | {k.casefold() for k in DEADLINE_KEYWORDS}
        if _ASIDE.fullmatch(match.group(1)):
            return " "
        if not words and match.group(0).startswith("["):
            return match.group(0)
        return " " if all(w.rstrip("s") in noise or w in noise for w in words) else match.group(0)

    return re.sub(r"[(\[]([^()\[\]]*)[)\]]", keep, title)


_WHICH_TEST = re.compile(
    rf"(?<!\w)({_NTH})\s+(?=(?:{'|'.join(re.escape(k) for k in DEADLINE_KEYWORDS)})(?!\w))", re.IGNORECASE
)
_ROMAN = re.compile(r"[IVX]{1,4}", re.IGNORECASE)


def _less_which(title: str) -> str:
    """A title less which test it is: "Seconda prova Chimica" is Chimica's. A Roman number may be the course's
    own, "Analysis II Klausur", and is only the test's where a field begins or after the course's number:
    "II appello Fisica", "Fisica I II appello"."""

    def less(match: re.Match[str]) -> str:
        before = title[: match.start()].split()
        its_own = _ROMAN.fullmatch(match[1]) and before and before[-1][-1].isalpha()
        return match[0] if its_own and not _ROMAN.fullmatch(before[-1]) else ""

    return _WHICH_TEST.sub(less, title)


def _course_name(title: str, keyword: re.Match[str]) -> str:
    """The course an assessment title is about.

    Remove every assessment word (not only the one that matched: "Examen final de
    Cálculo" has two) and the brackets that only say what kind of event it is,
    split what remains into fields, and take the first field that still names
    something once the words that only qualify the assessment ("terminal",
    "written"), connectives ("de", "di", "of", "d'") and kinds of class are trimmed
    from its ends. University timetable exports decorate titles with the group and
    the room, and the course name comes first; a hand-made "Analysis exam" has one
    field. A course name that itself contains a comma loses its tail, a visible
    mistake the user can correct in the subjects table.
    """
    remainder = _less_which(title)
    for pattern in _keyword_patterns(DEADLINE_KEYWORDS):
        remainder = pattern.sub(" ", remainder)
    fields = _fields(remainder)
    trim = _QUALIFIERS | set(_CONNECTIVES) | set(_SESSION_WORDS)
    named = [f for f in fields if not _RANK.fullmatch(f) and any(c.isalpha() for c in f)]
    for field in named or fields:
        field = field.strip(" .-–—:·'")
        if not any(c.isalpha() for c in field):
            continue
        for label in ("grp", "group", "groupe", "salle", "room"):
            if field.lower().startswith(label + ":"):
                return ""
        words = field.replace("d'", "d' ").split()
        while words and words[0].casefold() in trim:
            words.pop(0)
        while words and words[-1].casefold() in trim:
            words.pop()
        if words:
            return " ".join(words)
    return ""


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #


def plan_to_ics(
    sessions: Sequence[tuple[int, str, str]],
    start_date: date,
    zone_name: str = "UTC",
    slots_per_day: int = SLOTS_PER_DAY,
    block_slots: int = 3,
    calendar_name: str = APP_NAME,
    uid_prefix: str = "",
    refresh: timedelta | None = None,
    summaries: Sequence[str] | None = None,
    times: Sequence[tuple[datetime, datetime]] | None = None,
) -> str:
    """Turn scheduled blocks into an importable calendar.

    `sessions` is (absolute slot index, subject, rationale). `times`, if given, are
    each session's own start and end: a quick self-test is shorter than a block, and
    a session the student moved has no slot of the grid (AUDIT.md item 60); without
    them, each session is a block of `block_slots` from its slot. `summaries`, if given,
    are the events' titles in the student's language; the UID is made from the
    subject either way, so that a change of language updates the events instead of
    duplicating them. The rationale goes
    into the event description on purpose: a schedule a student does not
    understand is a schedule they will not follow, and "review 3 of 4 — timed for
    85% recall, the point where a review is worth most" is the difference between
    an instruction and an explanation.

    For a subscribed feed, `uid_prefix` keeps one feed's events apart from
    another's, and `refresh` asks the calendar app to read the feed again that
    often (RFC 7986 REFRESH-INTERVAL, and X-PUBLISHED-TTL, which Outlook and Apple
    read). An event keeps its UID from one refresh to the next as long as its block
    and subject do, so an app updates it instead of duplicating it.
    """
    zone = ZoneInfo(zone_name)
    minutes_per_slot = 24 * 60 // slots_per_day
    calendar = Calendar()
    calendar.add("prodid", "-//constrained-path-scheduler//EN")
    calendar.add("version", "2.0")
    calendar.add("x-wr-calname", calendar_name)
    if refresh is not None:
        calendar.add("refresh-interval", refresh, parameters={"VALUE": "DURATION"})
        calendar.add("x-published-ttl", vDuration(refresh))

    midnight = datetime.combine(start_date, time(0, 0), tzinfo=zone)
    for index, (slot, subject, rationale) in enumerate(sessions):
        if times is not None:
            begin, end = (moment.astimezone(zone) for moment in times[index])
        else:
            begin = midnight + timedelta(minutes=slot * minutes_per_slot)
            end = begin + timedelta(minutes=block_slots * minutes_per_slot)
        event = Event()
        event.add("summary", summaries[index] if summaries is not None else f"Study: {subject}")
        event.add("dtstart", begin)
        event.add("dtend", end)
        event.add("description", rationale)
        name = subject.replace(" ", "-").lower()
        event.add("uid", f"cps-{uid_prefix}{slot}-{name}@constrained-path-scheduler")
        event.add("dtstamp", datetime.now(UTC))
        calendar.add_component(event)
    # RFC 5545 requires a VTIMEZONE for every TZID the events reference. Google
    # and Apple resolve a bare IANA name anyway; Outlook does not reliably, and an
    # importer that cannot resolve it may shift every block (AUDIT.md item 24).
    calendar.add_missing_timezones()
    return calendar.to_ical().decode("utf-8")
