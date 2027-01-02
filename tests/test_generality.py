"""
The planner is for any student, not for the timetable it was built on (the owner,
2026-10-08: "don't overfit on my calendar"). Each case below is a synthetic
semester in the shape another system or another country writes: the exams must
be found, each course's lectures tied to its exam, and a plan made. A case that
fails is a shape the reader does not understand yet; AUDIT.md item 41 lists what
was found this way.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from icalendar import Calendar, Event

from cps import calendar_io, cardmaker, coursefiles, coursepages, headquarters, service, syllabus
from cps.calendar_io import course_of, find_assignments
from cps.syllabus import read as read_syllabus

START = date(2026, 9, 28)  # a Monday


def _ics(
    lectures: list[str],
    exams: list[str],
    tz: str = "Europe/Paris",
    all_day_exams: bool = False,
    break_week: int | None = None,
    club: str | None = None,
) -> bytes:
    """Twelve weeks of the given weekly lectures (one a day from Monday), then the
    exams, one a day, in the week after. With `break_week`, that week's lectures are
    taken out (EXDATE), as a holiday; with `club`, a Saturday event of that name
    goes on every week, the holiday's too."""
    zone = ZoneInfo(tz)
    cal = Calendar()
    cal.add("prodid", "-//test//generality//EN")
    cal.add("version", "2.0")
    for i, title in enumerate(lectures):
        event = Event()
        first = datetime(2026, 9, 28, 9 + 2 * (i // 5), 0, tzinfo=zone) + timedelta(days=i % 5)
        event.add("summary", title)
        event.add("dtstart", first)
        event.add("dtend", first + timedelta(hours=1, minutes=30))
        event.add("rrule", {"freq": "weekly", "count": 12})
        if break_week is not None:
            event.add("exdate", first + timedelta(weeks=break_week))
        event.add("uid", f"lecture-{i}@test")
        cal.add_component(event)
    if club:
        event = Event()
        first = datetime(2026, 10, 3, 10, 0, tzinfo=zone)
        event.add("summary", club)
        event.add("dtstart", first)
        event.add("dtend", first + timedelta(hours=2))
        event.add("rrule", {"freq": "weekly", "count": 12})
        event.add("uid", "club@test")
        cal.add_component(event)
    for i, title in enumerate(exams):
        event = Event()
        day = date(2027, 1, 11) + timedelta(days=i)
        event.add("summary", title)
        if all_day_exams:
            event.add("dtstart", day)
            event.add("dtend", day + timedelta(days=1))
        else:
            begin = datetime(day.year, day.month, day.day, 9, 0, tzinfo=zone)
            event.add("dtstart", begin)
            event.add("dtend", begin + timedelta(hours=3))
        event.add("uid", f"exam-{i}@test")
        cal.add_component(event)
    return cal.to_ical()


# name: (lecture titles, exam titles, the courses expected, time zone)
SHAPES = {
    # AUDIT 272: the owner's own, taken for ADE's until they named the portal it comes from.
    "Pegasus (France)": (
        ["Algebra 3, Grp: CM ., Salle: Salle 4", "Analysis 3, Grp: TD ., Salle: B12"],
        ["Examen, Algebra 3, Salle: Amphi A", "Examen, Analysis 3"],
        ["Algebra 3", "Analysis 3"],
        "Europe/Paris",
    ),
    # The activity's name as the school wrote it; the room and the groups are in fields of their own.
    "ADE (France)": (
        ["Algèbre linéaire CM", "Analyse 1 TD"],
        ["Algèbre linéaire Examen", "Examen Analyse 1"],
        ["Algèbre linéaire", "Analyse 1"],
        "Europe/Paris",
    ),
    "Hyperplanning (France)": (
        ["Mathématiques - TD - Salle B204", "Économie - CM - Amphi 2"],
        ["Examen terminal - Mathématiques - Salle B204", "Partiel - Économie"],
        ["Mathématiques", "Économie"],
        "Europe/Paris",
    ),
    "Celcat (UK)": (
        ["Algebra 3 (Lecture) - Room 101", "Probability (Tutorial) - Room 12"],
        ["Algebra 3 (Exam) - Sports Hall", "Probability (Exam) - Sports Hall"],
        ["Algebra 3", "Probability"],
        "Europe/London",
    ),
    "Outlook, course codes (UK)": (
        ["MA1001 Linear Algebra Lecture", "PH1002 Mechanics Lecture"],
        ["MA1001 Linear Algebra Examination", "PH1002 Mechanics Examination"],
        ["MA1001 Linear Algebra", "PH1002 Mechanics"],
        "Europe/London",
    ),
    "Italian university": (
        ["Analisi Matematica 1 - Lezione - Aula 3", "Fisica 1 - Esercitazione - Aula 5"],
        ["Appello - Analisi Matematica 1", "Esame di Fisica 1"],
        ["Analisi Matematica 1", "Fisica 1"],
        "Europe/Rome",
    ),
    "German university": (
        ["Vorlesung Lineare Algebra", "Übung Analysis I"],
        ["Klausur Lineare Algebra", "Prüfung Analysis I"],
        ["Lineare Algebra", "Analysis I"],
        "Europe/Berlin",
    ),
    "Spanish university": (
        ["Cálculo - Clase - Aula 2", "Álgebra - Clase - Aula 4"],
        ["Examen final de Cálculo", "Examen parcial de Álgebra"],
        ["Cálculo", "Álgebra"],
        "Europe/Madrid",
    ),
    "Dutch university": (
        ["Statistiek - Hoorcollege - Zaal 1", "Calculus - Werkcollege - Zaal 3"],
        ["Tentamen Statistiek", "Tentamen Calculus"],
        ["Statistiek", "Calculus"],
        "Europe/Amsterdam",
    ),
    "Portuguese university": (
        ["Cálculo I - Aula Teórica", "Física - Aula Prática"],
        ["Exame de Cálculo I", "Exame de Física"],
        ["Cálculo I", "Física"],
        "Europe/Lisbon",
    ),
    "US university": (
        ["CS 101 Intro to Programming - Lecture", "MATH 221 Calculus - Discussion"],
        ["CS 101 Intro to Programming - Final Exam", "MATH 221 Calculus - Midterm"],
        ["CS 101 Intro to Programming", "MATH 221 Calculus"],
        "America/New_York",
    ),
    "Japanese university": (
        ["Linear Algebra - Lecture", "Statistics - Lecture"],
        ["Linear Algebra - Final Exam", "Statistics - Final Exam"],
        ["Linear Algebra", "Statistics"],
        "Asia/Tokyo",
    ),
    # AUDIT 295: titles as open projects that read these systems quote them (github.com/UmeSiyah/edt-uvsq-ics,
    # github.com/timecalendar/timecalendar, pull request 752), the courses' names changed.
    "Celcat, the kind first (France)": (
        ["TD - Histoire ancienne 2", "CM - Latin"],
        ["Examen - Histoire ancienne 2", "Contrôle continu - Latin"],
        ["Histoire ancienne 2", "Latin"],
        "Europe/Paris",
    ),
    "Celcat, codes in brackets (France)": (
        ["Systèmes [INF103]", "Réseaux [INF104]"],
        ["Examen Systèmes [INF103]", "Réseaux [INF104] - Partiel"],
        ["Systèmes [INF103]", "Réseaux [INF104]"],
        "Europe/Paris",
    ),
    "ADE, codes alone (France)": (
        ["ABC-1101 - CM", "ABC-1102 - TP"],
        ["ABC-1101 - CTRL", "ABC-1102 - CTRL"],
        ["ABC-1101", "ABC-1102"],
        "Europe/Paris",
    ),
    "Hyperplanning, the teacher and the groups after (France)": (
        ["droit maritime - Enseignant 1 - M1 - GROUPE A, M1 - GROUPE B", "droit fiscal - Enseignant 2 - M1"],
        ["droit maritime - Examen - M1 - GROUPE A", "Examen - droit fiscal - M1"],
        ["droit maritime", "droit fiscal"],
        "Europe/Paris",
    ),
    # Ways a portal may dress a title, tried before a whole group brings its own; made up from what the
    # fields are called in each language, not seen in an export.
    "Labelled fields (France)": (
        ["Matière : Algèbre 3 - TD", "UE 4 : Matière : Analyse 1 - CM"],
        ["Examen - Matière : Algèbre 3", "Matière : Analyse 1 - Partiel"],
        ["Algèbre 3", "Analyse 1"],
        "Europe/Paris",
    ),
    "Kinds written out (France)": (
        ["Cours magistral : Droit civil", "Travaux dirigés - Histoire du droit - Groupe 3"],
        ["Examen terminal : Droit civil", "Examen - Histoire du droit"],
        ["Droit civil", "Histoire du droit"],
        "Europe/Paris",
    ),
    "The year first, kinds in square brackets (France)": (
        ["L3 - [CM] Optimisation", "L3 - [TD] Algorithmique"],
        ["L3 - Examen - Optimisation", "L3 - Partiel - Algorithmique"],
        ["Optimisation", "Algorithmique"],
        "Europe/Paris",
    ),
    "Labelled fields, a room after a stroke (Germany)": (
        ["Kurs: Lineare Algebra / Raum 12", "Kurs: Analysis I / Raum 3"],
        ["Klausur: Lineare Algebra / Raum 12", "Klausur - Kurs: Analysis I"],
        ["Lineare Algebra", "Analysis I"],
        "Europe/Berlin",
    ),
    "Labelled fields (Italy)": (
        ["Insegnamento: Analisi 1 - Aula 3", "Insegnamento: Fisica 1 - Esercitazione"],
        ["Esame - Insegnamento: Analisi 1", "Appello: Fisica 1"],
        ["Analisi 1", "Fisica 1"],
        "Europe/Rome",
    ),
    "Labelled fields (Spain)": (
        ["Asignatura: Cálculo - Aula 2", "Asignatura: Álgebra - Clase"],
        ["Examen final - Asignatura: Cálculo", "Asignatura: Álgebra - Examen parcial"],
        ["Cálculo", "Álgebra"],
        "Europe/Madrid",
    ),
    # AUDIT 309: classes by halves of the alphabet, modules and shifts, and a midterm by its Italian names.
    "Halves of the alphabet and modules (Italy)": (
        ["ANALISI MATEMATICA 1 (Canale A-L)", "PROGRAMMAZIONE II - Modulo 2"],
        ["Prova scritta ANALISI MATEMATICA 1", "Esonero PROGRAMMAZIONE II"],
        ["ANALISI MATEMATICA 1", "PROGRAMMAZIONE II"],
        "Europe/Rome",
    ),
    "Shifts and tutoring (Italy)": (
        ["FISICA GENERALE - Turno 1", "Tutorato di Statistica (LM-18)"],
        ["FISICA GENERALE - I appello", "Prova in itinere Statistica"],
        ["FISICA GENERALE", "Statistica"],
        "Europe/Rome",
    ),
}

# AUDIT 295: a title whose class is numbered, its group named, its kind joined to its number.
TITLES_NUMBERED = {
    "TD 4 - Algèbre 3": "Algèbre 3",
    "TD4 Algèbre 3": "Algèbre 3",
    "Séance 3 : Algèbre 3": "Algèbre 3",
    "Algèbre 3 (TD2)": "Algèbre 3",
    "Algèbre linéaire TD gr.3": "Algèbre linéaire",
    "Algèbre TD G2": "Algèbre",
    "R1.01 Initiation au développement TP G1A": "R1.01 Initiation au développement",
    "TD Algorithmique G2": "Algorithmique",
    "TP B2 Chimie organique": "Chimie organique",
    "TP 3D modelling": "3D modelling",
    "Economics of the G7": "Economics of the G7",
    "Linear Algebra Lecture 5": "Linear Algebra",
    "Algebra 3 / Gruppe B": "Algebra 3",
    "Algebra 3 · Lecture 2": "Algebra 3",
    "CM 13 · Algèbre 3": "Algèbre 3",
    # What looks like one of these and is the course's own name.
    "Physics Lab 2": "Physics Lab 2",
    "Lie Groups 2": "Lie Groups 2",
    "Probability / Statistics": "Probability / Statistics",
    "M1 Statistics - Dupont": "M1 Statistics",
    "Master Thesis - Meeting": "Master Thesis",
    "Materia - Aula 3": "Materia",
    "Algebra 3: Groups and rings": "Algebra 3",
    "Séance 3": "Séance 3",
    "UE 3": "UE 3",
    # AUDIT 309: whose class it is, in Italy: half of the alphabet, a shift, a module; the course's number.
    "Analisi Matematica 1 (A-L)": "Analisi Matematica 1",
    "Analisi Matematica 1 - Canale M-Z": "Analisi Matematica 1",
    "Fisica generale (Turno A)": "Fisica generale",
    "Programmazione 2 - Mod. B": "Programmazione 2",
    "Istituzioni di diritto pubblico 1° canale": "Istituzioni di diritto pubblico",
    "Diritto privato (cod. 12345)": "Diritto privato",
    "Machine Learning [LM-32]": "Machine Learning",
    "Tutorato di Analisi Matematica 1": "Analisi Matematica 1",
    "Didattica frontale - Biochimica": "Biochimica",
    "Algebra lineare - Recupero lezione": "Algebra lineare",
    "Modulo Jean Monnet": "Modulo Jean Monnet",
    "Gruppi e anelli": "Gruppi e anelli",
}

# AUDIT 309: which test it is and how it is taken are not the course's name; the course's own number is.
TITLES_OF_EXAMS = {
    "I appello Fisica 1": "Fisica 1",
    "Fisica I II appello": "Fisica I",
    "Analisi II esame": "Analisi II",
    "Seconda prova Chimica": "Chimica",
    "Chimica 1 primo esonero": "Chimica 1",
    "Prova intermedia di Fisica 1": "Fisica 1",
    "Compitino di Fisica 1": "Fisica 1",
    "Preappello Fisica 1": "Fisica 1",
    "Analisi Matematica 1 - Appello straordinario": "Analisi Matematica 1",
    "Scritto Fisica 1": "Fisica 1",
    "Orale di Fisica 1": "Fisica 1",
    "Analysis II Klausur": "Analysis II",
    "Zweite Klausur Analysis II": "Analysis II",
    "World War II exam": "World War II",
    "First midterm Calculus II": "Calculus II",
    "Biology 2nd exam": "Biology",
    "1er partiel Algèbre": "Algèbre",
    "Physique II examen": "Physique II",
    "Segundo parcial de Física II": "Física II",
    "Matemáticas II examen parcial": "Matemáticas II",
}


@pytest.mark.parametrize("title", list(TITLES_NUMBERED))
def test_a_class_s_number_and_its_group_are_not_its_course(title):
    assert course_of(title) == TITLES_NUMBERED[title]


@pytest.mark.parametrize("title", list(TITLES_OF_EXAMS))
def test_which_test_it_is_is_not_its_course(title):
    report = service.analyse_calendar(_ics([], [title]), start=START, tz="Europe/Rome")
    assert [a.subject for a in report.assessments] == [TITLES_OF_EXAMS[title]]


def test_a_course_named_in_the_description_alone_is_found_there():
    """AUDIT 295: a portal whose titles say "CM" for every class, and "Matière : ..." in the description."""
    tz, now = "Europe/Paris", datetime(2026, 9, 28, 5, 0, tzinfo=UTC)
    courses = ["Algèbre 3", "Analyse 3", "Droit civil"]

    def told(ics: bytes, title: str) -> bytes:
        cal = Calendar.from_ical(ics)
        for event in cal.walk("VEVENT"):
            name = str(event["SUMMARY"])
            exam = name.startswith("Examen")
            event["SUMMARY"] = "Examen" if exam else title
            event.add("description", f"Matière : {name.removeprefix('Examen - ')}\nEnseignant : X\nSalle : 4")
        return cal.to_ical()

    ics = _ics(courses, [f"Examen - {c}" for c in courses], tz)
    for title in ("CM", "L3 MATH", ""):
        sub = service.start_subscription(tz=tz, ics=told(ics, title), now=now)
        assert sorted(s["name"] for s in sub.subjects) == sorted(service.topic_courses(sub)) == courses, title
    # Titles that name the courses are read, whatever stands beside.
    begins = datetime(2026, 9, 28, tzinfo=ZoneInfo(tz))
    both = Calendar.from_ical(ics)
    for event in both.walk("VEVENT"):
        event.add("description", "Matière : MAT-301")
    events = calendar_io.expand_events(both.to_ical().decode(), begins, begins + timedelta(days=6))
    assert sorted({e.summary for e in events}) == courses


def test_a_programme_s_name_before_every_title_is_no_course():
    """AUDIT 295: "M1 Data - Optimisation - CM": the same words first in every title are the programme's.
    Every class was of one course, "M1 Data". A course's own sessions, or a year of one, are left alone."""
    tz = "Europe/Paris"
    courses = ["Optimisation", "Statistics", "Language models", "Graphs", "Ethics"]
    lectures = [f"M1 Data - {c} - {'TD' if n % 2 else 'CM'}" for n, c in enumerate(courses)]
    exams = [f"M1 Data - Examen - {c}" for c in courses[:4]] + ["Examen : Ethics"]
    now = datetime(2026, 9, 28, 6, 0, tzinfo=ZoneInfo(tz)).astimezone(UTC)
    sub = service.start_subscription(tz=tz, ics=_ics(lectures, exams, tz), now=now)
    assert sorted(s["name"] for s in sub.subjects) == sorted(courses)
    assert sorted(service.topic_courses(sub)) == sorted(courses)
    # With a life of their own beside it, a student's timetable is still read so.
    sub = service.start_subscription(tz=tz, ics=_ics(lectures, exams, tz, club="Judo"), now=now)
    assert sorted(s["name"] for s in sub.subjects) == sorted(courses)
    for own in (
        [f"Algebra 3 - {x}" for x in ("Lecture", "Tutorial", "Amphi 2", "B204", "Lab")],
        ["Algebra 3 - Groups", "Algebra 3 - Rings", "Algebra 3 - Fields"],
        ["TD - Algebra 3", "TD - Analysis 3", "TD - Optimisation", "TD - Statistics", "TD - Ethics"],
    ):
        begins = datetime(2026, 9, 28, tzinfo=ZoneInfo(tz))
        events = calendar_io.expand_events(_ics(own, [], tz).decode(), begins, begins + timedelta(days=30))
        assert {e.summary for e in events} == set(own)


@pytest.mark.parametrize("shape", list(SHAPES))
def test_exams_and_lectures_are_found_in_every_shape(shape):
    lectures, exams, courses, tz = SHAPES[shape]
    report = service.analyse_calendar(_ics(lectures, exams, tz), start=START, tz=tz)
    found = sorted(a.subject for a in report.assessments)
    assert found == sorted(courses), shape
    # Each course's lectures are tied to its exam (topics come from this).
    for title, course in zip(lectures, courses, strict=True):
        assert course_of(title).casefold() == course.casefold(), (shape, title, course_of(title))


@pytest.mark.parametrize("shape", list(SHAPES))
def test_the_calendar_draws_each_exam_once_and_a_class_at_its_hour_as_a_class(shape):
    """AUDIT 351: whatever began at an exam's hour was drawn as the exam, by the hour alone."""
    lectures, exams, courses, tz = SHAPES[shape]
    report = service.analyse_calendar(_ics(lectures, exams, tz), start=START, tz=tz)

    def drawn(of, when: str) -> list[tuple[str, str, bool]]:
        week = service.calendar_week(of, 0, first=date.fromisoformat(when[:10]), count=1)
        return sorted((x["kind"], x["course"], "given" in x) for x in week["items"])

    for a in report.assessments:
        assert drawn(report, a.when) == [("exam", a.subject, False)], shape
    # The first course's exam given by the student for the hour of the second course's class.
    class_then = next(e for e in report.events if e.summary == lectures[1])
    exam = next(a for a in report.assessments if a.subject.casefold() == courses[0].casefold())
    given = replace(report, assessments=(replace(exam, when=class_then.start),))
    kinds = [(kind, mine) for kind, _, mine in drawn(given, class_then.start)]
    assert kinds == [("calendar", False), ("exam", True)], shape


@pytest.mark.parametrize("shape", list(SHAPES))
def test_a_plan_is_made_in_every_shape_inside_the_student_s_hours(shape):
    lectures, exams, courses, tz = SHAPES[shape]
    now = datetime(2026, 9, 28, 6, 0, tzinfo=ZoneInfo(tz)).astimezone(UTC)
    sub = service.start_subscription(tz=tz, ics=_ics(lectures, exams, tz), now=now)
    assert sorted(s["name"] for s in sub.subjects) == sorted(courses)
    plan = service.PlanReport.from_dict(sub.plan)
    assert plan.sessions, shape
    # Lectures became topics: sessions review weeks of lectures, not a whole course.
    assert any(" · " in s.title for s in plan.sessions if s.kind in ("review", "first review")), shape
    zone = ZoneInfo(tz)
    for s in plan.sessions:
        local = datetime.fromisoformat(s.start).astimezone(zone)
        assert 8 <= local.hour < 22, (shape, s.start)


@pytest.mark.parametrize("shape", list(SHAPES))
def test_a_missed_lecture_is_learned_first_in_every_shape(shape):
    """D343, whatever the timetable calls a lecture: the last two of a course are listed for the student
    to say they missed them, learned, and only then tested; unsaid, the plan is what it was."""
    lectures, exams, _courses, tz = SHAPES[shape]
    zone = ZoneInfo(tz)
    begun = datetime(2026, 9, 28, 6, 0, tzinfo=zone).astimezone(UTC)
    sub = service.start_subscription(tz=tz, ics=_ics(lectures, exams, tz), now=begun)
    now = datetime(2026, 10, 24, 9, 0, tzinfo=zone).astimezone(UTC)  # four weeks in, a Saturday
    sub = service.refresh_subscription(sub, now=now, reread=False)
    for index, course in enumerate(service.topic_courses(sub)):
        listed = service.missed_view(sub, index, now)["weeks"]
        assert len(listed) == 4 and all(len(w["lectures"]) == 1 for w in listed), (shape, course)
        two = [w["lectures"][0]["at"] for w in listed[:2]]
        marked = service.set_missed(sub, index, two, now=now)
        plan = service.PlanReport.from_dict(marked.plan)
        learnt = [s for s in plan.sessions if s.kind == "learn"]
        assert [s.subject for s in learnt] == [course] * 2, shape
        for session in learnt:
            tests = [s for s in plan.sessions if s.topic == session.topic and "review" in s.kind]
            assert tests and all(s.start_day > session.start_day for s in tests), (shape, course)
        assert service.missed_view(marked, index, now)["todo"] == 2
        assert service.set_missed(marked, index, [], now=now).plan == sub.plan, shape


@pytest.mark.parametrize("shape", list(SHAPES))
def test_who_starts_after_the_lectures_has_them_as_topics_in_every_shape(shape):
    """D344, whatever the timetable calls a lecture: begun once the twelve weeks are over, each course is
    its weeks, two in a session, every one of them once; and the last three are one tap away."""
    lectures, exams, courses, tz = SHAPES[shape]
    now = datetime(2026, 12, 22, 9, 0, tzinfo=ZoneInfo(tz)).astimezone(UTC)
    sub = service.start_subscription(tz=tz, ics=_ics(lectures, exams, tz), now=now)
    plan = service.PlanReport.from_dict(sub.plan)
    for index, course in enumerate(service.topic_courses(sub)):
        specs = [s for s in plan.specs if s["subject"] == course]
        weeks = [w for s in specs for w in service._topic_weeks(s["topic"])]
        assert weeks == [service._week_label(START + timedelta(weeks=k)) for k in range(12)], (shape, course)
        assert len(specs) == 6 and all(s["weeks"] == 2 for s in specs), (shape, course)
        assert sum(s.subject == course and "review" in s.kind for s in plan.sessions) >= 6, (shape, course)
        marked = service.miss_last(sub, index, 3, now=now)
        view = service.missed_view(marked, index, now)
        assert view["todo"] == view["fit"] == 3 and view["last"][0]["on"], (shape, course)
    assert sorted({s["subject"] for s in plan.specs}) == sorted(courses)
    assert service.skipped_question(sub, now) is not None


def test_two_halves_of_a_lecture_are_one_lecture_a_lecture_and_its_tutorial_two():
    """An Italian morning, 9:00 to 10:30 and 11:00 to 12:30: one to tap when it is the same lecture, two
    when its second half is exercises."""
    tz, now = "Europe/Rome", datetime(2026, 10, 7, 8, 0, tzinfo=UTC)
    names = [f"{n} - Lezione - Aula {k}" for k, n in enumerate(("Analisi Matematica 1", "Fisica 1"), 1)]
    free = ["Chimica - Lezione - Aula 3"] * 3
    seconds = ["Analisi Matematica 1 - Lezione - Aula 7", "Fisica 1 - Esercitazione - Aula 2"]
    exams = ["Appello - Analisi Matematica 1", "Esame di Fisica 1"]
    text = _ics([*names, *free, *seconds], exams, tz)
    begun = datetime(2026, 9, 28, 4, 0, tzinfo=UTC)
    sub = service.start_subscription(tz=tz, ics=text, now=begun)
    sub = service.refresh_subscription(sub, now=now, reread=False)
    told = {
        course: [
            (len(x["at"].split()), x["kind"])
            for x in service.missed_view(sub, i, now)["weeks"][0]["lectures"]
        ]
        for i, course in enumerate(service.topic_courses(sub))
        if course in ("Analisi Matematica 1", "Fisica 1")
    }
    assert told == {"Analisi Matematica 1": [(2, "")], "Fisica 1": [(1, ""), (1, "tutorial")]}


def test_an_exam_written_as_an_all_day_event_is_found():
    report = service.analyse_calendar(
        _ics(["Algebra - Lecture"], ["Algebra - Exam"], all_day_exams=True), start=START, tz="Europe/Paris"
    )
    assert [a.subject for a in report.assessments] == ["Algebra"]


def test_a_personal_calendar_without_exams_is_planned_from_deadlines():
    """A student whose calendar is their own Google Calendar: no exams in it, only
    life. The plan comes from the deadlines they add."""
    ics = _ics(["Gym", "Dinner with Sam", "Work shift"], [])
    report = service.analyse_calendar(ics, start=START, tz="Europe/Paris")
    assert report.assessments == ()
    sub = service.new_subscription(
        subjects=[],
        start=START,
        tz="Europe/Paris",
        ics=ics,
        tasks=[service.TaskSpec("Essay", "2026-10-16 18:00", 6.0, "History")],
        preferences=service.DEFAULT_PREFERENCES,
        now=datetime(2026, 9, 28, 6, 0, tzinfo=UTC),
    )
    plan = service.PlanReport.from_dict(sub.plan)
    assert [s.title for s in plan.sessions] and all(s.title == "Essay" for s in plan.sessions)


def test_a_personal_calendar_s_holidays_do_not_take_the_days_they_name():
    """AUDIT 209: a personal calendar in Germany holds the public holidays and birthdays it
    subscribes to as whole days marked free (TRANSP:TRANSPARENT). They are shown, and those days
    are studied on; a whole day the student is away, not so marked, stays theirs."""
    cal = Calendar.from_ical(_ics(["Analysis I - Vorlesung"], [], tz="Europe/Berlin"))
    for title, day, free in (
        ("Tag der Deutschen Einheit", date(2026, 10, 1), True),
        ("Geburtstag Oma", date(2026, 10, 6), True),
        ("Verreist", date(2026, 10, 8), False),
    ):
        event = Event()
        event.add("summary", title)
        event.add("dtstart", day)
        event.add("dtend", day + timedelta(days=1))
        event.add("transp", "TRANSPARENT" if free else "OPAQUE")
        event.add("uid", f"{day}@test")
        cal.add_component(event)
    report = service.analyse_calendar(cal.to_ical(), start=START, tz="Europe/Berlin", days=14)
    studied = {b.start[:10] for b in report.blocks}
    assert {"2026-10-01", "2026-10-06"} <= studied and "2026-10-08" not in studied
    shown = {e.summary: e.free for e in report.events if "Vorlesung" not in e.summary}
    assert shown == {"Tag der Deutschen Einheit": True, "Geburtstag Oma": True, "Verreist": False}


def test_words_that_only_look_like_exams_are_not_exams():
    """A course whose name contains an exam word is not an exam."""
    report = service.analyse_calendar(
        _ics(
            [
                "Testing and Verification - Lecture",
                "Final Cut Pro workshop",
                "Italiano scritto - Lezione",
                "Scritto e parlato",
                "Equazioni alle derivate parziali",
            ],
            [],
        ),
        start=START,
        tz="Europe/Paris",
    )
    assert report.assessments == ()


@pytest.mark.parametrize("shape", list(SHAPES))
def test_the_trip_to_campus_follows_each_day_s_classes_in_every_shape(shape):
    """The trip (D42) is read from the timetable's own times: in each country's time
    zone, through its change of clocks, before the day's first class and after its
    last, local wall-clock time."""
    lectures, exams, _courses, tz = SHAPES[shape]
    report = service.analyse_calendar(
        _ics(lectures, exams, tz), start=START, tz=tz, days=70, commute_minutes=30
    )
    zone = ZoneInfo(tz)
    classes: dict[date, list[tuple[datetime, datetime]]] = {}
    trips: dict[date, list[tuple[datetime, datetime]]] = {}
    for e in report.events:
        begin = datetime.fromisoformat(e.start).astimezone(zone)
        end = datetime.fromisoformat(e.end).astimezone(zone)
        (trips if e.source == "commute" else classes).setdefault(begin.date(), []).append((begin, end))
    assert trips and set(trips) == set(classes), shape
    for day, held in classes.items():
        first, last = min(b for b, _ in held), max(e for _, e in held)
        assert sorted(trips[day]) == [
            (first - timedelta(minutes=30), first),
            (last, last + timedelta(minutes=30)),
        ]
        assert (first - timedelta(minutes=30)).hour == 8, (shape, day)  # 08:30 before a 09:00 class


def test_an_all_day_exam_is_not_a_trip():
    report = service.analyse_calendar(
        _ics(["Algebra - Lecture"], ["Algebra - Exam"], all_day_exams=True),
        start=START,
        tz="Europe/Paris",
        commute_minutes=20,
    )
    exam_day = date(2027, 1, 11)
    assert not any(e.source == "commute" and e.start.startswith(exam_day.isoformat()) for e in report.events)


def test_a_course_with_many_hours_a_week_is_reviewed_in_parts():
    """A US course with two lectures and a lab a week (4.5 hours) is two topics a
    week; a course with one lecture stays one (DECISIONS.md D50)."""
    tz = "America/New_York"
    lectures = [
        "CHEM 101 General Chemistry - Lecture",
        "CHEM 101 General Chemistry - Lecture",
        "CHEM 101 General Chemistry - Lab",
        "MATH 221 Calculus - Lecture",
    ]
    exams = ["CHEM 101 General Chemistry - Final Exam", "MATH 221 Calculus - Final Exam"]
    report = service.analyse_calendar(_ics(lectures, exams, tz), start=START, tz=tz)
    subjects = [service.SubjectSpec(a.subject, None, familiarity=3) for a in report.assessments]
    plan = service.make_schedule(report, subjects, weekly_hours=15)
    chem = [s["topic"] for s in plan.specs if s["subject"] == "CHEM 101 General Chemistry"]
    math = [s["topic"] for s in plan.specs if s["subject"] == "MATH 221 Calculus"]
    assert len(chem) == 2 * len(math) == 24
    assert chem[:2] == ["week of 28 Sep (1 of 2)", "week of 28 Sep (2 of 2)"]
    assert math[0] == "week of 28 Sep"


# A course's program pasted in each language's words (D81): the week or the lecture
# each topic names, and its title without the numbering.
SYLLABI = {
    "English": "Week 1: Sets\nWeek 2 - Relations\nLecture 5: Functions",
    "French": "Semaine 1 : Ensembles\nSemaine 2 – Relations\nCours 5 : Fonctions",
    "French, lessons": "Séance 1 : Ensembles\nLeçon 2 : Relations\nCours 5 : Fonctions",
    "Italian": "Settimana 1: Insiemi\nSettimana 2 - Relazioni\nLezione 5: Funzioni",
    "Spanish": "Semana 1: Conjuntos\nSemana 2 - Relaciones\nClase 5: Funciones",
    "Portuguese": "Semana 1: Conjuntos\nSemana 2 - Relações\nAula 5: Funções",
    "German": "Woche 1: Mengen\nWoche 2 - Relationen\nVorlesung 5: Funktionen",
    "Dutch": "Week 1: Verzamelingen\nWeek 2 - Relaties\nHoorcollege 5: Functies",
    "US, abbreviated": "Wk 1: Sets\nWk. 2 - Relations\nLec 5: Functions",
}


@pytest.mark.parametrize("shape", SYLLABI)
def test_a_syllabus_is_read_in_each_language_s_words(shape):
    topics = read_syllabus(SYLLABI[shape])
    marks = [(t.week, t.lecture) for t in topics]
    if shape == "French, lessons":
        assert marks == [(None, 1), (None, 2), (None, 5)]
    else:
        assert marks == [(1, None), (2, None), (None, 5)]
    assert all(t.title[0].isupper() and not t.title[0].isdigit() for t in topics)


# A whole course page in each language's words (D83): the items the ECTS Users' Guide
# recommends for every course unit, under each university's own headings. Topics come
# from the content section only; the assessment's weights and the credits beside it.
COURSE_PAGES = {
    "English": (
        "MATH 2040 Linear Algebra\nCredits: 6 ECTS\nLearning outcomes\nDiagonalise a matrix.\n"
        "Course content\nWeek 1: Vectors\nWeek 2: Linear maps\nAssessment\n"
        "Written exam 70 % and coursework 30 %\nReading\nStrang, Linear Algebra\n",
        [("Written exam", 70), ("Coursework", 30)],
        6.0,
    ),
    "French": (
        "Algèbre linéaire — 6 crédits ECTS\nObjectifs\nDiagonaliser.\nContenu du cours\n"
        "Semaine 1 : Vecteurs\nSemaine 2 : Applications linéaires\n"
        "Modalités d'évaluation : examen en ligne 40 % et examen terminal 60 %\n",
        [("Examen en ligne", 40), ("Examen terminal", 60)],
        6.0,
    ),
    "Italian": (
        "Algebra lineare\nCFU: 9\nObiettivi formativi\nDiagonalizzare.\nProgramma\n"
        "Settimana 1: Vettori\nSettimana 2: Applicazioni lineari\nModalità d'esame\n"
        "esame scritto 60%, orale 40%\n",
        [("Esame scritto", 60), ("Orale", 40)],
        9.0,
    ),
    "Spanish": (
        "Álgebra lineal (6 créditos ECTS)\nObjetivos\nDiagonalizar.\nContenidos\n"
        "Semana 1: Vectores\nSemana 2: Aplicaciones lineales\nSistema de evaluación\n"
        "Examen final (60 %) y prácticas (40 %)\n",
        [("Examen final", 60), ("Prácticas", 40)],
        6.0,
    ),
    "German": (
        "Lineare Algebra, 5 LP\nLernziele\nDiagonalisieren.\nInhalt\nWoche 1: Vektoren\n"
        "Woche 2: Lineare Abbildungen\nPrüfungsform\nKlausur 100 %\n",
        [("Klausur", 100)],
        5.0,
    ),
    "Dutch": (
        "Lineaire algebra (6 EC)\nLeerdoelen\nDiagonaliseren.\nInhoud\nWeek 1: Vectoren\n"
        "Week 2: Lineaire afbeeldingen\nToetsing\nTentamen 80 % en opdrachten 20 %\n",
        [("Tentamen", 80), ("Opdrachten", 20)],
        6.0,
    ),
}


@pytest.mark.parametrize("shape", COURSE_PAGES)
def test_a_whole_course_page_is_read_in_each_language_s_words(shape):
    text, parts, credit = COURSE_PAGES[shape]
    assert {"outcomes", "content", "assessment"} <= set(syllabus.sections(text))
    topics = read_syllabus(syllabus.course_text(text))
    assert [t.week for t in topics] == [1, 2]  # the outcomes and the reading are not topics
    assert [(p.label, p.percent) for p in syllabus.assessment(text)] == parts
    assert syllabus.credits(text) == credit


# A whole semester's program in one document (D90), as other systems write it: the
# courses found by their titles (no contents page in these), each one's schedule by
# date or week, its assessment, its credits under the country's name for them, and its
# hours of classes. A document's own title is not a course's.
PROGRAMS = {
    "French, a semester booklet": (
        "Licence 2 Mathématiques — Livret du semestre 3\nAlgèbre linéaire 2\nResponsable : M. Exemple\n"
        "Objectifs\n- Diagonaliser une matrice.\nContenu\n"
        "lun. 5 oct. Espaces vectoriels, bases et dimension, "
        "sous-espaces et sommes directes\nde sous-espaces. Chapitre 1\n"
        "lun. 12 oct. Applications linéaires\n"
        "lun. 19 oct. Partiel 1. Matrices et déterminants\nVolume horaire : 24 h CM + 24 h TD\n"
        "Crédits ECTS : 6\nModalités d'évaluation : contrôle continu 40 % et examen terminal 60 %\n"
        "Probabilités\nResponsable : Mme Exemple\nObjectifs\n- Calculer une espérance.\nContenu\n"
        "Semaine 1 : Dénombrement\nSemaine 2 : Pas de cours (vacances)\nSemaine 3 : Variables aléatoires\n"
        "Volume horaire : 36 h\nCrédits ECTS : 4\nModalités d'évaluation : partiel (30 %), examen (70 %)\n",
        {
            "Algèbre linéaire 2": (6.0, 48.0, [("Contrôle continu", 40), ("Examen terminal", 60)]),
            "Probabilités": (4.0, 36.0, [("Partiel", 30), ("Examen", 70)]),
        },
        [
            (
                None,
                "10-05",
                "topic",
                "Espaces vectoriels, bases et dimension, sous-espaces et sommes directes de sous-espaces",
            ),
            (None, "10-12", "topic", "Applications linéaires"),
            (None, "10-19", "assessment", "Partiel 1"),
            (None, "10-19", "topic", "Matrices et déterminants"),
        ],
    ),
    "Italian, a degree course's guide": (
        "Corso di laurea in Fisica — Guida al secondo semestre\nAnalisi matematica 2\n"
        "Docente: Prof. Esempio\n"
        "Obiettivi formativi\n- Studiare funzioni di più variabili.\nProgramma\n"
        "lun 01/03/2027 Successioni e serie di funzioni\nlun 08/03/2027 Continuazione\n"
        "mer 10/03/2027 Esonero 1\nlun 15/03/2027 Limiti in più variabili. Cap. 4\n"
        "Ore di lezione: 48\nCFU: 6\n"
        "Modalità d'esame: esame scritto 70%, orale 30%\nFisica generale 2\nDocente: Prof. Altro\n"
        "Obiettivi formativi\n- Elettromagnetismo.\nProgramma\nSettimana 1: Campo elettrico\n"
        "Settimana 2: Potenziale\nOre di lezione: 72\nCFU: 9\nModalità d'esame: scritto 50%, orale 50%\n",
        {
            "Analisi matematica 2": (6.0, 48.0, [("Esame scritto", 70), ("Orale", 30)]),
            "Fisica generale 2": (9.0, 72.0, [("Scritto", 50), ("Orale", 50)]),
        },
        [
            (None, "2027-03-01", "topic", "Successioni e serie di funzioni"),
            (None, "2027-03-10", "assessment", "Esonero 1"),
            (None, "2027-03-15", "topic", "Limiti in più variabili"),
        ],
    ),
    "US, month first and month names": (
        "Fall 2026 Course Booklet\nCalculus II\nInstructor: Dr. Example\nCourse objectives:\n- Integrate.\n"
        "Course schedule:\nTue 9/15/2026 Techniques of integration Stewart, Ch. 7\n"
        "Thu 9/17/2026 Integration by parts\nTue 9/22/2026 Quiz 1. Trigonometric integrals\n"
        "Contact hours: 45\nCredits: 4\nGrading: Homework 30%, Midterm 30%, Final exam 40%\nPhysics I\n"
        "Instructor: Dr. Other\nCourse objectives:\n- Model motion.\nCourse schedule:\nSept 14 Kinematics\n"
        "Sept 21 Newton's laws\nSept 28 Midterm\nContact hours: 60\nCredits: 5\n"
        "Grading: Labs 25%, Midterm 25%, Final 50%\n",
        {
            "Calculus II": (4.0, 45.0, [("Homework", 30), ("Midterm", 30), ("Final exam", 40)]),
            "Physics I": (5.0, 60.0, [("Labs", 25), ("Midterm", 25), ("Final", 50)]),
        },
        [
            (None, "2026-09-15", "topic", "Techniques of integration"),
            (None, "2026-09-17", "topic", "Integration by parts"),
            (None, "2026-09-22", "assessment", "Quiz 1"),
            (None, "2026-09-22", "topic", "Trigonometric integrals"),
        ],
    ),
    "German, a module handbook": (
        "Modulhandbuch Informatik, 3. Semester\nDatenbanken\nDozent: Prof. Beispiel\nLernziele\n"
        "- Datenbanken entwerfen.\nInhalt\nWoche 1: Relationales Modell\nWoche 2: SQL\n"
        "Woche 3: Normalformen\n"
        "Präsenzzeit: 60 Stunden\nLeistungspunkte: 5\nPrüfungsform: Klausur 100 %\nBetriebssysteme\n"
        "Dozent: Prof. Muster\nLernziele\n- Prozesse verstehen.\nInhalt\nWoche 1: Prozesse und Threads\n"
        "Woche 2: Speicherverwaltung\nPräsenzzeit: 45 Stunden\nLeistungspunkte: 5\n"
        "Prüfungsform: Klausur 80 % und Übungen 20 %\n",
        {
            "Datenbanken": (5.0, 60.0, [("Klausur", 100)]),
            "Betriebssysteme": (5.0, 45.0, [("Klausur", 80), ("Übungen", 20)]),
        },
        [
            (1, None, "topic", "Relationales Modell"),
            (2, None, "topic", "SQL"),
            (3, None, "topic", "Normalformen"),
        ],
    ),
    # D180, after a first year's program (AUDIT 122): a session table whose objective column
    # runs into its topics, a continuation, a partial exam "on" its themes, the hours' total
    # with its split in brackets, weights after a colon or said "of the final grade", and
    # chapters written with a paragraph under each.
    "Spanish, sessions with their objectives and chapters": (
        "Programa del primer semestre\nMicroeconomía I\nProfesor: Dr. Ejemplo\nObjetivos:\n"
        "- Entender los mercados.\nContenidos:\nSesión Fecha Contenido Objetivo\n"
        "1 15 sep. 2026 Tema 1 - Mercados y precios Los estudiantes serán capaces de explicar la oferta.\n"
        "2 22 sep. 2026 Tema 2 - Elasticidad Los estudiantes podrán calcular elasticidades.\n"
        "3 29 sep. 2026 Continuación de la clase anterior\n"
        "4 6 oct. 2026 Examen parcial sobre los temas 1 –2\n"
        "Horas totales: 30h / semestre (20h de clases, 10h de prácticas)\nCréditos: 4\n"
        "Evaluación: Examen parcial: 40%., Examen final: 60%.\n"
        "Estadística I\nProfesor: Dra. Otra\nObjetivos:\n- Razonar con probabilidades.\nContenidos:\n"
        "Capítulo 1 — Probabilidad\nEspacios muestrales; axiomas;\nprobabilidad condicionada.\n\n"
        "Capítulo 2 — Variables aleatorias\nDistribuciones discretas; esperanza y varianza.\n"
        "Horas totales: 45 horas\nCréditos: 6\n"
        "Evaluación: Prácticas (20% de la nota final) y examen final (80% de la nota final).\n",
        {
            "Microeconomía I": (4.0, 30.0, [("Examen parcial", 40), ("Examen final", 60)]),
            "Estadística I": (6.0, 45.0, [("Prácticas", 20), ("Examen final", 80)]),
        },
        [
            (1, "2026-09-15", "topic", "Tema 1 - Mercados y precios"),
            (2, "2026-09-22", "topic", "Tema 2 - Elasticidad"),
            (4, "2026-10-06", "assessment", "Examen parcial sobre los temas 1–2"),
        ],
    ),
}


# A program writes a course's number as a Roman numeral where the timetable writes its figure
# (AUDIT 124: the owner's first-year syllabus says "Economics I", its timetable "Economics 1").
NUMBERED = {
    "Spanish": (["Cálculo I", "Cálculo II"], ["CÁLCULO 2 - Teoría", "Cálculo 1"], [1, 0]),
    "Italian": (["Analisi Matematica III"], ["ANALISI MATEMATICA 3"], [0]),
    "French": (["Mathématiques IV", "Physique I"], ["Physique 1 - CM", "Mathématiques 4"], [1, 0]),
    "German": (["Lineare Algebra II"], ["Lineare Algebra 1", "Lineare Algebra 2"], [1]),
}


@pytest.mark.parametrize("shape", NUMBERED)
def test_a_course_s_roman_number_is_its_figure_when_courses_are_matched(shape):
    names, courses, expected = NUMBERED[shape]
    assert service._matches(names, courses) == expected
    # Only as the name's last word, where a course's number goes: elsewhere "i" is a word.
    assert "1" not in service._stems("Sistemi e i modelli")


@pytest.mark.parametrize("shape", PROGRAMS)
def test_a_semester_program_is_cut_into_its_courses_in_each_system(shape):
    text, facts, first = PROGRAMS[shape]
    found = syllabus.courses(text)
    assert [c.name for c in found] == list(facts)
    for course in found:
        credit, hours, parts = facts[course.name]
        assert syllabus.credits(course.text) == credit
        assert syllabus.hours(course.text) == hours
        assert [(p.label, p.percent) for p in syllabus.assessment(course.text)] == parts
    topics = read_syllabus(syllabus.course_text(found[0].text))
    assert [(t.week, t.day, t.kind, t.title) for t in topics] == first
    if shape.startswith("Spanish"):  # each chapter, its paragraph not a topic of its own
        second = read_syllabus(syllabus.course_text(found[1].text))
        assert [t.title for t in second] == ["Probabilidad", "Variables aleatorias"]
    if shape.startswith("French"):  # a week without class is not a topic
        second = read_syllabus(syllabus.course_text(found[1].text))
        assert [(t.week, t.title) for t in second] == [(1, "Dénombrement"), (3, "Variables aléatoires")]


# Notes in each language's words (D84): a definition sentence gives its term and the
# sentence, a question and its answer a card, and "It is a…" nothing.
NOTES = {
    "English": ("An eigenvalue is a number λ such that Av = λv.\nIt is a scalar.", "Eigenvalue", "Q", "A"),
    "French": (
        "Une valeur propre est un nombre λ tel que Av = λv.\nC'est un scalaire.",
        "Valeur propre",
        "Question",
        "Réponse",
    ),
    "Italian": (
        "Un autovalore è un numero λ tale che Av = λv.\nQuesto è uno scalare.",
        "Autovalore",
        "D",
        "R",
    ),
    "Spanish": (
        "Un autovalor es un número λ tal que Av = λv.\nEsto es un escalar.",
        "Autovalor",
        "Pregunta",
        "Respuesta",
    ),
    "German": (
        "Ein Eigenwert ist eine Zahl λ mit Av = λv.\nDies ist ein Skalar.",
        "Eigenwert",
        "Frage",
        "Antwort",
    ),
    "Dutch": (
        "Een eigenwaarde is een getal λ met Av = λv.\nDit is een scalair.",
        "Eigenwaarde",
        "Vraag",
        "Antwoord",
    ),
    "Portuguese": (
        "Um autovalor é um número λ tal que Av = λv.\nIsso é um escalar.",
        "Autovalor",
        "Pergunta",
        "Resposta",
    ),
}


@pytest.mark.parametrize("shape", NOTES)
def test_notes_become_cards_in_each_language_s_words(shape):
    text, term, q, a = NOTES[shape]
    found = cardmaker.read(f"{text}\n\n{q}: 2 + 2?\n{a}: 4")
    assert [(c.kind, c.front) for c in found] == [("definition", term), ("qa", "2 + 2?")]
    assert found[0].back.endswith("Av = λv") and found[1].back == "4"


# A learning platform's deadlines in the language its teacher wrote them in (D148). Moodle
# stores an event's name in the language of whoever saved the activity, so a university's
# export follows its own language. Each row is one Moodle 4.5 language pack's strings
# (assign `calendardue`, `calendarextension`, `calendargradingdue`; quiz `quizeventcloses`,
# `quizeventopens`), as read from the packs on 2026-11-19: due, extension, grading, close, open.
MOODLE_LANGUAGES = {
    "English": ("{} is due", "{} is due (extension)", "{} is due to be graded", "{} closes", "{} opens"),
    "French": (
        "{} doit être rendu",
        "{} doit être rendu (prolongation)",
        "{} doit être évalué",
        "{} se termine",
        "{} s’ouvre",
    ),
    "Italian": (
        "{} è in scadenza",
        "{} è in scadenza (estensione)",
        "{} deve essere valutato",
        "{} chiude",
        "{} apre",
    ),
    "Spanish": (
        "Vencimiento de {}",
        "{} ha vencido (extensión)",
        "{} se debe calificar",
        "Se cierra {}",
        "Se abre {}",
    ),
    "German": (
        "{} ist fällig.",
        "{} ist fällig (Verlängerung)",
        "{} ist zur Bewertung fällig.",
        "{} endet",
        "{} beginnt",
    ),
    "Portuguese": (
        "Termina o prazo de '{}'",
        "Já terminou o prazo de '{}' (prolongar prazo)",
        "Termina o prazo de avaliação de '{}'",
        "Fecha '{}'",
        "Inicia '{}'",
    ),
    "Brazilian Portuguese": (
        "{} está marcado(a) para esta data",
        "{} está vencido (prorrogação)",
        "{} está com avaliação marcada para esta data",
        "Término de {}",
        "Início de {}",
    ),
    "Dutch": (
        "{} moet worden ingeleverd",
        "{} moet klaar zijn (verlenging)",
        "{} moet worden beoordeeld",
        "{} sluit",
        "{} opent",
    ),
}


def _moodle_export(names: list[tuple[str, datetime]]) -> str:
    """A Moodle-shaped export: each event instantaneous, the course its category."""
    cal = Calendar()
    cal.add("prodid", "-//test//moodle//EN")
    cal.add("version", "2.0")
    for i, (summary, when) in enumerate(names):
        event = Event()
        event.add("summary", summary)
        event.add("dtstart", when)
        event.add("dtend", when)
        event.add("categories", ["STAT301"])
        event.add("uid", f"{i}@moodle.test")
        cal.add_component(event)
    return cal.to_ical().decode()


@pytest.mark.parametrize("shape", MOODLE_LANGUAGES)
def test_a_learning_platform_s_deadlines_are_read_in_each_language(shape):
    due, extension, grading, close, opens = MOODLE_LANGUAGES[shape]
    at = datetime(2026, 10, 9, 21, 59, tzinfo=UTC)
    export = _moodle_export(
        [
            (due.format("Problem sheet 3"), at),
            (extension.format("Problem sheet 3"), at + timedelta(days=3)),
            (grading.format("Problem sheet 3"), at + timedelta(days=10)),
            (opens.format("Week 4 quiz"), at - timedelta(days=4)),
            (close.format("Week 4 quiz"), at - timedelta(days=2)),
        ]
    )
    found = find_assignments(export, "Europe/Paris")
    # The quiz's close and the extension, which replaces the due date; the grading date
    # is the teacher's and the opening is not a deadline.
    assert [(a.name, a.course, a.due.strftime("%m-%d %H:%M")) for a in found] == [
        ("Week 4 quiz", "STAT301", "10-07 23:59"),
        ("Problem sheet 3", "STAT301", "10-12 23:59"),
    ]


# A course's materials (D174): read from the page a teacher keeps them on, in another
# system's or country's shape. Each case: the page, its address, and each item's title
# with its week, lecture, day and shelf.
def _moodle(sections: list[tuple[int, str, list[tuple[str, str]]]], fmt: str = "topics") -> str:
    """A course page in Moodle 4's markup: sections of (activity type, name)."""
    body = []
    for number, name, items in sections:
        rows = "".join(
            f'<li class="activity activity-wrapper {kind} modtype_{kind}" id="module-{number}{i}">'
            f'<div class="activity-item" data-activityname="{title}">'
            f'<a href="https://lms.example.org/mod/{kind}/view.php?id={number}{i}">{title}</a></div></li>'
            for i, (kind, title) in enumerate(items)
        )
        body.append(
            f'<li id="section-{number}" class="section course-section main" data-number="{number}" '
            f'data-sectionname="{name}"><ul class="section">{rows}</ul></li>'
        )
    return (
        "<html><head><title>Corso: X | Moodle</title>"
        '<script>M.cfg={"wwwroot":"https:\\/\\/lms.example.org"};</script>'
        f'</head><body class="format-{fmt} course-7"><ul>{"".join(body)}</ul></body></html>'
    )


MATERIAL_PAGES = {
    # Moodle's weekly format, in Italian: each section is named by its dates, which
    # outrank an exercise sheet's own number.
    "Moodle weeks, Italy": (
        _moodle(
            [
                (0, "Generale", [("resource", "Programma del corso"), ("forum", "Annunci")]),
                (1, "28 settembre - 4 ottobre", [("resource", "Slide della prima lezione")]),
                (
                    2,
                    "5 ottobre - 11 ottobre",
                    [("resource", "Esercitazione 2"), ("resource", "Esame 2025 svolto")],
                ),
            ],
            "weeks",
        ),
        None,
        [
            ("Programma del corso", None, None, None, "course"),
            ("Slide della prima lezione", None, None, "09-28", "course"),
            ("Esercitazione 2", None, None, "10-05", "course"),
            ("Esame 2025 svolto", None, None, None, "exams"),
        ],
    ),
    # Moodle's topics format, in German: lectures and exercise sheets numbered.
    "Moodle topics, Germany": (
        _moodle(
            [
                (0, "Allgemeines", [("resource", "Modulhandbuch")]),
                (
                    1,
                    "Vorlesungen",
                    [("resource", "Vorlesung 1 - Einführung"), ("resource", "Vorlesung 2 - Graphen")],
                ),
                (2, "Übungen", [("resource", "Übungsblatt 2"), ("resource", "Klausur 2025")]),
            ]
        ),
        None,
        [
            ("Modulhandbuch", None, None, None, "course"),
            ("Vorlesung 1 - Einführung", None, 1, None, "course"),
            ("Vorlesung 2 - Graphen", None, 2, None, "course"),
            ("Übungsblatt 2", None, 2, None, "course"),
            ("Klausur 2025", None, None, None, "exams"),
        ],
    ),
    # A teacher's own site in France: each class a heading with its number and date.
    "Teacher's site, France": (
        "<html><head><title>Algorithmique</title></head><body><h1>Algorithmique</h1>"
        "<h2>Séance 1 : Tris (5 octobre 2026)</h2><p><a href='poly/tris.pdf'>Polycopié</a> "
        "<a href='td/td1.pdf'>TD</a></p>"
        "<h2>Séance 2 : Graphes (12 octobre 2026)</h2><p><a href='poly/graphes.pdf'>Polycopié</a></p>"
        "<h2>Bibliographie</h2><p><a href='https://example.fr/cormen'>Cormen et al., Algorithmique</a></p>"
        "</body></html>",
        "https://enseignant.example.fr/algo/",
        [
            ("Tris · Polycopié", None, 1, "2026-10-05", "course"),
            ("Tris · TD", None, 1, "2026-10-05", "course"),
            ("Graphes · Polycopié", None, 2, "2026-10-12", "course"),
            ("Cormen et al., Algorithmique", None, None, None, "course"),
        ],
    ),
    # A reading list in Spain, week by week, the addresses written after each reference.
    "Reading list, Spain": (
        "<html><head><title>Lecturas</title></head><body>"
        "<p><b>Semana 3: Ética de la IA (14/10/2026)</b></p>"
        "<p>Floridi, L. (2019). Translating principles into practices. https://doi.org/10.1007/s13347-019-00354-x</p>"
        "<p><b>Semana cuatro: Sesgos</b></p>"
        "<p>Noble, S. (2018). Algorithms of oppression. https://example.es/noble.pdf</p></body></html>",
        None,
        [
            ("Floridi, L. (2019). Translating principles into practices.", 3, None, "2026-10-14", "course"),
            ("Noble, S. (2018). Algorithms of oppression.", 4, None, None, "course"),
        ],
    ),
}


@pytest.mark.parametrize("shape", MATERIAL_PAGES)
def test_a_course_s_materials_are_read_in_each_system_s_shape(shape):
    from cps import coursepages

    html, base, expected = MATERIAL_PAGES[shape]
    found = coursepages.read(html, base)
    assert [(m.title, m.week, m.lecture, m.day, m.shelf) for m in found.items] == expected
    assert not found.in_order  # each names its weeks, days or lectures (D212)


# D212: a teacher's Moodle that gives the course's order and not its weeks. Each part (a
# section, or a file when everything is in the first section) is a step, spread over the weeks
# of lectures by the service; what names the whole course, and exam practice, stay apart.
MATERIAL_ORDERS = {
    # Moodle's topics format, in Italy: a section per chapter, named by its subject.
    "Moodle chapters, Italy": (
        _moodle(
            [
                (0, "Generale", [("resource", "Programma del corso")]),
                (
                    1,
                    "Integrali",
                    [("resource", "Dispense sugli integrali"), ("resource", "Esercizi integrali")],
                ),
                (2, "Serie numeriche", [("resource", "Dispense sulle serie")]),
                (3, "Equazioni differenziali", [("resource", "Dispense EDO"), ("resource", "Esame 2025")]),
            ]
        ),
        [
            ("Programma del corso", None, "course"),
            ("Dispense sugli integrali", 1, "course"),
            ("Esercizi integrali", 1, "course"),
            ("Dispense sulle serie", 2, "course"),
            ("Dispense EDO", 3, "course"),
            ("Esame 2025", None, "exams"),
        ],
    ),
    # Every file in the first section, in Spain: the files in their order, the course guide apart.
    "Moodle in one section, Spain": (
        _moodle(
            [
                (
                    0,
                    "General",
                    [
                        ("resource", "Guía docente"),
                        ("resource", "Tema uno: conjuntos"),
                        ("resource", "Tema dos: funciones"),
                        ("resource", "Tema tres: límites"),
                    ],
                )
            ]
        ),
        [
            ("Guía docente", None, "course"),
            ("Tema uno: conjuntos", 1, "course"),
            ("Tema dos: funciones", 2, "course"),
            ("Tema tres: límites", 3, "course"),
        ],
    ),
}


@pytest.mark.parametrize("shape", MATERIAL_ORDERS)
def test_a_course_whose_moodle_gives_an_order_is_read_in_it(shape):
    from cps import coursepages

    html, expected = MATERIAL_ORDERS[shape]
    found = coursepages.read(html, None)
    assert found.in_order
    assert [(m.title, m.step, m.shelf) for m in found.items] == expected
    assert not any(m.placed for m in found.items)  # no week, lecture or day of its own


@pytest.mark.parametrize("shape", SHAPES)
def test_a_week_without_classes_is_a_holiday_in_every_shape(shape):
    """A holiday (D184) is found from the timetable's shape, not its words: a week
    of no class of a course with an exam, between two weeks with classes, whatever
    the system; a club that goes on through it is not a class, and the weeks after
    the last class are the revision, not a holiday."""
    lectures, exams, _courses, tz = SHAPES[shape]
    ics = _ics(lectures, exams, tz, break_week=5, club="Football training")
    report = service.analyse_calendar(ics, start=START, tz=tz)
    # Week 4's last class is on Tuesday 27 October; week 6's first on Monday 9 November.
    assert service.holidays_in(report, ()) == [(date(2026, 10, 28), date(2026, 11, 8))]
    # An exam typed by hand in that week makes it an exam period, not a holiday.
    typed = datetime(2026, 11, 4, 9, 0, tzinfo=ZoneInfo(tz))
    assert service.holidays_in(report, (), [typed]) == []
    # Without the break, the semester has none.
    plain = service.analyse_calendar(_ics(lectures, exams, tz, club="Football training"), start=START, tz=tz)
    assert service.holidays_in(plain, ()) == []


# AUDIT 197: since Moodle 4.5 a section may hold subsections. The web service gives each as a
# section of its own at the end, its place a module of the parent; it is read where it sits.
def _ws_contents(site: str, sections: list) -> list:
    """`core_course_get_contents` as Moodle 4.5 answers it: sections of (number, name, modules,
    the subsection's itemid or None), each module ("resource", its name) or ("subsection", its
    name, its instance)."""
    out, n = [], 100
    for number, name, modules, itemid in sections:
        listed = []
        for module in modules:
            n += 1
            if module[0] == "subsection":
                listed.append(
                    {
                        "id": n,
                        "name": module[1],
                        "modname": "subsection",
                        "instance": module[2],
                        "url": f"{site}/mod/subsection/view.php?id={n}",
                    }
                )
                continue
            filename = f"f{n}.pdf"
            listed.append(
                {
                    "id": n,
                    "name": module[1],
                    "modname": "resource",
                    "instance": n,
                    "url": f"{site}/mod/resource/view.php?id={n}",
                    "contents": [
                        {
                            "type": "file",
                            "filename": filename,
                            "filesize": 1000,
                            "fileurl": f"{site}/webservice/pluginfile.php/{n}/{filename}",
                        }
                    ],
                }
            )
        section = {"id": number + 1, "section": number, "name": name, "summary": "", "modules": listed}
        if itemid is not None:
            section |= {"component": "mod_subsection", "itemid": itemid}
        out.append(section)
    return out


WS_SUBSECTIONS = {
    # The owner's shape (France, a course taught in English): one section of lectures and quizzes,
    # each tutorial a subsection; the course is in its order, the last lecture last.
    "Moodle 4.5 subsections in one section, France": (
        [
            (0, "Général", [], None),
            (
                1,
                "Lectures and tutorials",
                [
                    ("resource", "Lecture: From Idea to Specification to Tests"),
                    ("subsection", "Tutorial 1", 11),
                    ("resource", "Lecture: Working Together: Git, Review, Integration, Process"),
                    ("subsection", "Tutorial 2", 12),
                    ("resource", "Lecture: Generative AI and Agentic Coding Tools"),
                ],
                None,
            ),
            (2, "Tutorial 1", [("resource", "From Idea to Specification to Tests")], 11),
            (3, "Tutorial 2", [("resource", "Working Together: Git, Review, Integration, Process")], 12),
        ],
        True,
        [
            ("Lecture: From Idea to Specification to Tests", 1, None),
            ("From Idea to Specification to Tests", 2, None),
            ("Lecture: Working Together: Git, Review, Integration, Process", 3, None),
            ("Working Together: Git, Review, Integration, Process", 4, None),
            ("Lecture: Generative AI and Agentic Coding Tools", 5, None),
        ],
    ),
    # Weekly sections in Italy, each week's exercise class a subsection: it stays in its week, not
    # taken for a lecture of its own; the second is found by its name, its itemid not matching.
    "Moodle 4.5 subsections in weekly sections, Italy": (
        [
            (0, "Generale", [], None),
            (
                1,
                "Settimana 1",
                [("resource", "Lezione: insiemi"), ("subsection", "Esercitazione 1", 21)],
                None,
            ),
            (
                2,
                "Settimana 2",
                [("resource", "Lezione: funzioni"), ("subsection", "Esercitazione 2", 22)],
                None,
            ),
            (3, "Esercitazione 1", [("resource", "Esercizi sugli insiemi")], 21),
            (4, "Esercitazione 2", [("resource", "Esercizi sulle funzioni")], 99),
        ],
        False,
        [
            ("Lezione: insiemi", None, 1),
            ("Esercizi sugli insiemi", None, 1),
            ("Lezione: funzioni", None, 2),
            ("Esercizi sulle funzioni", None, 2),
        ],
    ),
}


@pytest.mark.parametrize("shape", WS_SUBSECTIONS)
def test_a_moodle_subsection_is_read_where_it_sits(shape):
    from cps import coursepages, studyplan

    site = "https://moodle.example.edu"
    sections, in_order, expected = WS_SUBSECTIONS[shape]
    found = studyplan.sections(_ws_contents(site, sections), site)
    reading = coursepages.sections(
        "Course",
        site,
        1,
        [(s.name, s.number, [(a.name, a.page, a.kind, a.uploaded) for a in s.activities]) for s in found],
    )
    assert reading.in_order is in_order
    assert [(m.title, m.step, m.week) for m in reading.items] == expected


# AUDIT 290: Moodle's web service gives a name as HTML, and in every language its teacher wrote it in, where
# its page shows one. The student's language in the app, a section and an activity of it as Moodle answers
# them, and as they are read.
WS_NAMES = {
    "an ampersand, anywhere": (
        "en",
        ("Week 1 &amp; 2: Groups &amp; rings", "Lecture 1: Q&amp;A on x &lt; y"),
        ("Week 1 & 2: Groups & rings", "Lecture 1: Q&A on x < y", 1),
    ),
    "two languages in braces, Canada": (
        "fr",
        (
            "{mlang en}Week 3{mlang}{mlang fr}Semaine 3{mlang}",
            "{mlang en}Lecture 3: Rings{mlang}{mlang fr}Cours 3 : Anneaux{mlang} (v2)",
        ),
        ("Semaine 3", "Cours 3 : Anneaux (v2)", 3),
    ),
    "three languages and not the student's, South Tyrol": (
        "fr",
        (
            "{mlang de}Woche 2{mlang}{mlang it}Settimana 2{mlang}{mlang en}Week 2{mlang}",
            "{mlang de}Gruppen{mlang}{mlang it}Gruppi{mlang}",
        ),
        ("Week 2", "Gruppen", 2),
    ),
    "one text for all the other languages, the Basque Country": (
        "it",
        (
            "{mlang eu}1. astea{mlang}{mlang other}Semana 1{mlang}",
            "{mlang es_mx,es}Grupos{mlang} · {mlang eu}Taldeak",
        ),
        ("Semana 1", "Grupos ·", 1),
    ),
    "Moodle's own filter, Switzerland": (
        "it",
        (
            '<span lang="de" class="multilang">Woche 4</span>'
            ' <span class="multilang" lang="it">Settimana 4</span>',
            "<b>Anelli</b> &#8211; <i>lezione</i> 4",
        ),
        ("Settimana 4", "Anelli – lezione 4", 4),
    ),
    # A text area has its first words for a name, cut wherever they end.
    "a name cut in the middle, Finland": (
        "en",
        ("Week 5", "{mlang en}Slides of the lecture{mlang}{mlang fi}Luennon kalvot{mlang}{mlang s"),
        ("Week 5", "Slides of the lecture", 5),
    ),
}


@pytest.mark.parametrize("shape", WS_NAMES)
def test_a_moodle_s_names_are_read_as_its_pages_show_them(shape):
    from cps import coursepages, studyplan

    site = "https://moodle.example.edu"
    lang, (section, activity), (section_read, activity_read, week) = WS_NAMES[shape]
    contents = _ws_contents(site, [(1, section, [("resource", activity)], None)])
    found = studyplan.sections(contents, site, lang)
    assert [(s.name, [a.name for a in s.activities]) for s in found] == [(section_read, [activity_read])]
    named = [(s.name, s.number, [(a.name, a.page, a.kind, a.uploaded) for a in s.activities]) for s in found]
    assert [m.week for m in coursepages.sections("Course", site, 1, named).items] == [week]


# D316: where each file goes when its name is all there is: how teachers of several countries name them,
# on timetables that say which classes teach and which practise, and on some that do not. A week is a
# teaching week, from 1; "course" is the whole course.
def _files(name: str, last: int, first: int = 1) -> list[str]:
    return [name.format(n) for n in range(first, last + 1)]


IN_DECEMBER, IN_WEEK_TWO = datetime(2026, 12, 18, 9, tzinfo=UTC), datetime(2026, 10, 7, 9, tzinfo=UTC)
FILE_SHAPES = {
    # The commonest French course: a CM and a TD a week, their files numbered. The third TD is the third
    # tutorial, not the third class.
    "France, a CM and a TD a week": (
        [("Algèbre linéaire - CM", 0, 1, 1), ("Algèbre linéaire - TD", 2, 1, 1)],
        IN_DECEMBER,
        [
            ("Généralités", ["Syllabus"]),
            ("Cours magistraux", _files("CM{}", 12)),
            ("Travaux dirigés", ["TD1", "Corrigé TD1", *_files("TD {}", 12, 2), "Consignes"]),
        ],
        {"Syllabus": "course", "CM1": 1, "CM7": 7, "CM12": 12, "TD1": 1, "Corrigé TD1": 1, "TD 12": 12}
        | {"Consignes": "course"},
    ),
    # The same course in its second week, the first three lectures put there: not the first three classes.
    "France, early in the term": (
        [
            ("Algèbre linéaire, Grp: CM ., Salle: 1", 0, 1, 1),
            ("Algèbre linéaire, Grp: TD ., Salle: 2", 2, 1, 1),
        ],
        IN_WEEK_TWO,
        [("Général", []), ("Cours", _files("Cours {}", 3)), ("TD", _files("Feuille {}", 2))],
        {"Cours 1": 1, "Cours 2": 2, "Cours 3": 3, "Feuille 1": 1, "Feuille 2": 2},
    ),
    # Files dropped on Moodle keep their own names.
    "France, files as they were named": (
        [("Convexité - CM", 0, 1, 1), ("Convexité - TD", 2, 1, 1)],
        IN_DECEMBER,
        [
            ("Général", []),
            (
                "Documents",
                ["2026_CM1_Intro", "Slides séance 4", "Convexite-Cours3-v2", "CM11bis", "cours_2h_methode"],
            ),
            ("Exercices", ["Feuille d'exercices n°5", "TD3_corrige", "TD10.pdf", "Exercices en 2 pages"]),
        ],
        {"2026_CM1_Intro": 1, "Slides séance 4": 4, "Convexite-Cours3-v2": 3, "CM11bis": 11}
        | {"cours_2h_methode": "course", "Exercices en 2 pages": "course"}
        | {"Feuille d'exercices n°5": 5, "TD3_corrige": 3, "TD10.pdf": 10},
    ),
    # Sessions numbered through lectures and tutorials alike: the fifth is the fifth class.
    "France, sessions of every kind": (
        [("Anglais - CM", 0, 1, 1), ("Anglais - TD", 2, 1, 1)],
        IN_DECEMBER,
        [("Général", []), ("Séances", _files("Séance {}", 24))],
        {"Séance 1": 1, "Séance 5": 3, "Séance 24": 12},
    ),
    # Six chapters over twelve weeks beside twelve tutorials: the chapters are the course's order.
    "France, chapters and tutorials": (
        [("Topologie - CM", 0, 1, 1), ("Topologie - TD", 2, 1, 1)],
        IN_DECEMBER,
        [("Général", []), ("Cours", _files("Chapitre {} : un titre", 6)), ("TD", _files("TD {}", 12))],
        {"Chapitre 1 : un titre": 1, "Chapitre 2 : un titre": 3, "Chapitre 6 : un titre": 11, "TD 5": 5},
    ),
    # A section per chapter, its tutorial numbered and its lecture not: the lecture goes where its
    # tutorial does.
    "France, a section per chapter": (
        [("Topologie - CM", 0, 1, 1), ("Topologie - TD", 2, 1, 1)],
        IN_DECEMBER,
        [
            ("Général", ["Bibliographie"]),
            *((f"Chapitre {n} : un titre", [f"Cours du chapitre {n}", f"TD {n}"]) for n in range(1, 7)),
        ],
        {"Cours du chapitre 1": 1, "TD 1": 1, "Cours du chapitre 4": 7, "TD 4": 7, "Bibliographie": "course"},
    ),
    # Two lectures a week and an exercise class, in Italy.
    "Italy, two lectures a week": (
        [
            ("Lezione di Fisica 1", 0, 1, 1),
            ("Lezione di Fisica 1", 1, 1, 1),
            ("Esercitazione di Fisica 1", 3, 1, 1),
        ],
        IN_DECEMBER,
        [
            ("Introduzione", ["Programma del corso"]),
            ("Lezioni", [*_files("Lezione {}", 23), "Slide lezione 24"]),
            ("Esercitazioni", [*_files("Foglio {}", 11), "Soluzioni foglio 12"]),
        ],
        {"Lezione 1": 1, "Lezione 2": 1, "Lezione 9": 5, "Slide lezione 24": 12}
        | {"Foglio 3": 3, "Soluzioni foglio 12": 12, "Programma del corso": "course"},
    ),
    # In Germany the exercise class starts in the second week, and so does its first sheet.
    "Germany, exercises from the second week": (
        [("Analysis I (Vorlesung)", 0, 1, 1), ("Analysis I (Übung)", 3, 2, 1)],
        IN_DECEMBER,
        [
            ("Allgemeines", ["Modulhandbuch"]),
            ("Folien", _files("Vorlesungsfolien {}", 2) + _files("Folien VL {}", 12, 3)),
            ("Übungen", [*_files("Blatt {}", 10), "Lösung Blatt 11"]),
        ],
        {"Folien VL 3": 3, "Folien VL 12": 12, "Blatt 1": 2, "Blatt 10": 11, "Lösung Blatt 11": 12},
    ),
    # A timetable that names no kind of class: the numbers run as the weeks do, or as the classes.
    "United Kingdom, a set of slides a week": (
        [("Probability", 0, 1, 1), ("Probability", 3, 1, 1)],
        IN_DECEMBER,
        [
            ("General", []),
            ("Lectures", _files("Lecture slides {}", 12)),
            ("Problem sheets", _files("Sheet {}", 12)),
        ],
        {"Lecture slides 1": 1, "Lecture slides 2": 2, "Lecture slides 12": 12, "Sheet 9": 9},
    ),
    "United Kingdom, a set of slides a class": (
        [("Probability", 0, 1, 1), ("Probability", 3, 1, 1)],
        IN_DECEMBER,
        [
            ("General", []),
            ("Lectures", _files("Lecture {}", 24)),
            ("Problem sheets", _files("Problem sheet {}", 11)),
        ],
        {"Lecture 1": 1, "Lecture 2": 1, "Lecture 24": 12, "Problem sheet 2": 2, "Problem sheet 11": 11},
    ),
    "United States, three lectures a week and homework": (
        [("CS 101 Lecture", 0, 1, 1), ("CS 101 Lecture", 2, 1, 1), ("CS 101 Lecture", 4, 1, 1)],
        IN_DECEMBER,
        [("Overview", []), ("Slides", _files("lec{:02d}_slides", 36)), ("Homework", _files("HW {}", 12))],
        {"lec01_slides": 1, "lec04_slides": 2, "lec36_slides": 12, "HW 1": 1, "HW 8": 8},
    ),
    # A lab every other week, in Spain: the third practical is the third lab, in the sixth week.
    "Spain, a lab every other week": (
        [("Química - Clase", 0, 1, 1), ("Química - Laboratorio", 3, 2, 2)],
        IN_DECEMBER,
        [
            ("General", ["Guía docente"]),
            ("Teoría", _files("Tema {}", 4)),
            ("Laboratorio", _files("Práctica {}", 6)),
        ],
        {"Tema 1": 1, "Tema 2": 4, "Tema 4": 10, "Práctica 1": 2, "Práctica 3": 6, "Práctica 6": 12},
    ),
    # Lectures numbered afresh in every module, all in one section: the modules are the order.
    "United Kingdom, lectures that start again": (
        [("Ethics Lecture", 0, 1, 1)],
        IN_DECEMBER,
        [
            ("General", []),
            ("Lectures", [f"Module {m} - Lecture {n}" for m in range(1, 5) for n in (1, 2, 3)]),
        ],
        {"Module 1 - Lecture 3": 1, "Module 2 - Lecture 1": 4, "Module 4 - Lecture 2": 10},
    ),
    # Slides numbered afresh in every section number nothing of the course: its order stands.
    "Netherlands, numbers that start again": (
        [("Statistiek hoorcollege", 0, 1, 1), ("Statistiek werkcollege", 2, 1, 1)],
        IN_DECEMBER,
        [
            ("Algemeen", []),
            *(
                (name, ["Slides 1", "Slides 2"])
                for name in ("Kansrekening", "Schatten", "Toetsen", "Regressie")
            ),
        ],
        {},
    ),
}


# D316: what a file's name says by itself, in its section: the week, the number of its class and the series
# that number counts in, the chapter. Nothing where a number is a length, a year, a page or several at once.
FILE_NAMES = [
    ("Cours 1 - Introduction à la programmation", "Cours", None, 1, "lecture", None),
    ("CM5&6", "Documents", None, 5, "lecture", None),
    ("Poly de cours 2026", "Documents", None, None, None, None),
    ("Planning 2026-2027", "Documents", None, None, None, None),
    ("DM1", "Documents", None, None, None, None),
    ("Groupe 3 - TD 4", "TD", None, 4, "practice", None),
    ("TD groupe 3", "TD", None, None, None, None),
    ("TD Gr. 2 - Feuille 5", "TD", None, 5, "practice", None),
    ("Slides (1/2)", "Cours", None, None, None, None),
    ("Cours 1/12", "Documents", None, None, None, None),
    ("Chap. 2 : Séries", "Cours", None, None, None, 2),
    ("Ch1_Intro", "Cours", None, None, None, 1),
    ("Semaine 3 : TD", "Documents", 3, None, None, None),
    ("Lecture 10 and 11", "Lectures", None, 10, "lecture", None),
    ("Slide 05 - Reti", "Lezioni", None, 5, "lecture", None),
    ("Esercizi cap. 3", "Esercizi", None, None, None, 3),
    ("Homework 3 solutions", "Homework", None, 3, "homework", None),
    ("Assignment 2", "Homework", None, None, None, None),
    ("Slides week 4", "Slides", 4, None, None, None),
    ("TD semaine 5", "TD", 5, None, None, None),
    ("Week4_slides", "Slides", 4, None, None, None),
    ("Materiale settimana 3", "Materiali", 3, None, None, None),
    ("Lab 3", "Labs", None, 3, "lab", None),
    ("TP noté 2", "TP", None, None, None, None),
    ("Notes 3", "Lectures", None, 3, "lecture", None),
    ("PC 3 énoncé", "Petites classes", None, 3, "practice", None),
    ("Amphi 4", "Documents", None, 4, "lecture", None),
    ("Bloc 2 - Réseaux", "Documents", None, None, None, 2),
    ("Dispensa 3", "Materiale", None, 3, "lecture", None),
    ("Scheda 4", "Esercitazioni", None, 4, "practice", None),
    ("Aufgabenblatt 3", "Übungen", None, 3, "practice", None),
    ("Arbeitsblatt 7", "Materialien", None, 7, "practice", None),
    ("Tutorium 3", "Tutorien", None, 3, "practice", None),
    ("Werkgroep 3", "Werkgroepen", None, 3, "practice", None),
    ("Sesión 3", "Teoría", None, 3, "lecture", None),
    ("Seminario 3", "Seminarios", None, 3, "practice", None),
    ("Problem class 3", "Classes", None, 3, "practice", None),
    ("Example sheet 3", "Example sheets", None, 3, "practice", None),
    ("Module 3 slides", "Slides", None, None, None, 3),
    ("Module 2 - Lecture 1", "Lectures", None, 1, "lecture", 2),
    ("CM3 partie 2", "Cours", None, 3, "lecture", None),
    ("Partie 2 : Convexité", "Cours", None, None, None, 2),
    ("Slides part 2", "Rings", None, None, None, None),
    ("Chapitre III – Groupes", "Cours", None, None, None, 3),
    ("Algèbre II", "Cours", None, None, None, None),
    ("2. TD Logique", "Documents", None, 2, "practice", None),
    ("01_Introduction", "Slides", None, 1, "lecture", None),
    ("02-Convexite", "TD", None, 2, "practice", None),
    ("3 laws of motion", "Slides", None, None, None, None),
    ("Lecture_notes_3", "Notes", None, 3, "lecture", None),
    ("Séances 5 et 6", "Cours", None, 5, "lecture", None),
    ("Cours 2 h de méthode", "Cours", None, None, None, None),
    ("slides 4 par page", "Cours", None, None, None, None),
    ("Lecture 3 (2 slides per page)", "Slides", None, 3, "lecture", None),
    ("Revision sheet 1-4", "Additional material", None, None, None, None),
    ("TD3bis", "TD", None, 3, "practice", None),
    ("Econ_AI_03", "Slides", None, 3, "lecture", None),
    ("tut-03-sol", "Tutorials", None, 3, "practice", None),
    ("3. Compactness SOLVED", "Tutorials", None, 3, "practice", None),
    ("L3. Compactness", "Lectures", None, 3, "lecture", None),
    ("Lecture: Generative AI and Agentic Coding Tools", "Lectures and tutorials", None, None, None, None),
    ("Lec 7.pdf", "Slides", None, 7, "lecture", None),
    ("TP2 : Réseaux de neurones", "TP", None, 2, "lab", None),
    ("Vorlesung 5 Eigenwerte", "Vorlesungen", None, 5, "lecture", None),
    ("Lezione 5 (12/10/2026)", "Lezioni", None, 5, "lecture", None),
    ("Corrigé du TD n° 4", "TD", None, 4, "practice", None),
    ("Feuille d'exercices 3", "Exercices", None, 3, "practice", None),
    ("HC5", "Colleges", None, 5, "lecture", None),
    ("2 exemples corrigés", "TD", None, None, None, None),
    ("10 conseils pour réussir", "Documents", None, None, None, None),
    ("Cours_TD_Python", "Documents", None, None, None, None),
    ("ML_Lecture_7_SVM.pdf", "Documents", None, 7, "lecture", None),
    ("Algebre1_CM3", "Documents", None, 3, "lecture", None),
    ("L3_Info_CM2", "Documents", None, 2, "lecture", None),
    ("Statistiques 2 - Cours 4", "Documents", None, 4, "lecture", None),
    ("Physique 3", "Documents", None, None, None, None),
]


@pytest.mark.parametrize(("name", "section", "week", "lecture", "series", "part"), FILE_NAMES)
def test_a_file_s_name_says_its_class(name, section, week, lecture, series, part):
    from cps import coursepages

    item = coursepages._placed(coursepages.Material(name, "https://x.example"), [section], numbered=True)
    counted = item.series if item.lecture is not None else None
    assert (item.week, item.lecture, counted, item.part) == (week, lecture, series, part)


def _where_files_go(classes, now, sections, course: str) -> list[tuple[str, object]]:
    """Each file's teaching week or shelf, the course read from a Moodle that names it so."""
    zone, first = ZoneInfo("Europe/Paris"), date(2026, 9, 28)
    cal = Calendar()
    cal.add("prodid", "-//test//files//EN")
    cal.add("version", "2.0")
    for i, (title, weekday, begins, every) in enumerate(classes):
        event = Event()
        begin = datetime.combine(first + timedelta(weeks=begins - 1, days=weekday), time(10), tzinfo=zone)
        event.add("summary", title)
        event.add("dtstart", begin)
        event.add("dtend", begin + timedelta(hours=2))
        event.add("rrule", {"freq": "weekly", "interval": every, "count": (12 - begins) // every + 1})
        event.add("uid", f"class-{i}@test")
        cal.add_component(event)
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(course, date(2027, 1, 20), familiarity=3)],
        start=now.date(),
        tz=str(zone),
        ics=cal.to_ical(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=now,
    )
    from cps import coursepages

    site = "https://moodle.example.edu"
    found = [
        (
            name,
            n,
            [(f, f"{site}/mod/resource/view.php?id={100 * n + i}", "resource", 0) for i, f in enumerate(fs)],
        )
        for n, (name, fs) in enumerate(sections)
    ]
    items = coursepages.sections(course, site, 1, found).items
    places, _how = service._material_places(sub, course, items, now=now)
    mondays = [m.isoformat() for m in service._teaching(sub, course)[0]]
    assert len(mondays) == 12
    return [
        (i.title, mondays.index(p) + 1 if p in mondays else p) for i, p in zip(items, places, strict=True)
    ]


@pytest.mark.parametrize("shape", FILE_SHAPES)
def test_a_file_goes_to_its_class_by_the_way_its_teacher_names_it(shape):
    classes, now, sections, expected = FILE_SHAPES[shape]
    found = _where_files_go(classes, now, sections, course_of(classes[0][0]))
    if expected:
        placed = dict(found)
        assert {name: placed[name] for name in expected} == expected
    else:  # a section after the other, over the course's weeks
        assert [week for _name, week in found] == [1, 1, 4, 4, 7, 7, 10, 10]


# D316: a file whose name only numbers it, and what it is about: of its section, else as it opens.
TOPIC_NAMES = {
    "the section's subject": (("Lecture 2", "Week 2 - Linear maps", ""), "Lecture 2 · Linear maps"),
    "a chapter, France": (("TD 3", "Chapitre II : Groupes finis", ""), "TD 3 · Groupes finis"),
    "a section of slides, a heading": (
        ("CM3", "Cours magistraux", "# Séries entières"),
        "CM3 · Séries entières",
    ),
    "the line that opens a PDF": (
        ("Slides", "Documents", "Deep Learning\nLecture 5: Convolutional networks\nA. Teacher"),
        "Slides · Convolutional networks",
    ),
    "Germany": (("Folien 4", "Woche 4 – Eigenwerte", ""), "Folien 4 · Eigenwerte"),
    "Spain": (("Tema 6", "Semana 6: Valores propios", ""), "Tema 6 · Valores propios"),
    "a name that says it": (("CM 3 : Convexité", "Chapitre 2 : Topologie", ""), "CM 3 : Convexité"),
    "nothing says it": (("Lezione 4", "Slide delle lezioni", "Algebra lineare\n4\n"), "Lezione 4"),
    "only the course's name": (("Lecture 1", "Lectures", "# Linear Algebra"), "Lecture 1"),
}


# AUDIT 336: as a star it is called by what it is about, however its country numbers a lecture.
STAR_NAMES = {
    "Lecture 7 · Diagonalisation": "Diagonalisation",
    "Slides · Convolutional networks": "Convolutional networks",
    "Week 3 - Lecture 5: Rank": "Rank",
    "Chapter 2. Rings": "Rings",
    "Lecture 3: 2D transforms": "2D transforms",
    "CM 3 : Convexité": "Convexité",
    "TD n°4 – Estimation ponctuelle": "Estimation ponctuelle",
    "Séance du 12/11 : Bayes": "Bayes",
    "Lezione 5 - Applicazioni lineari": "Applicazioni lineari",
    "Folien 4 · Eigenwerte": "Eigenwerte",
    "Vorlesung 3: Ringe und Körper": "Ringe und Körper",
    "Tema 4. Derivadas": "Derivadas",
    "Hoofdstuk 2: Lineaire afbeeldingen": "Lineaire afbeeldingen",
}
# What a number is part of what it says, or all there is.
STARS_WHOLE = (
    *("Théorème 3 : Pythagore", "Article 3 : la liberté", "MATH 101 : Groups", "Groups · Rings"),
    *("1914-1918 : la Grande Guerre", "1789: the Revolution", "2-categories", "3D geometry"),
    *("Lecture 2", "Slides séance 4", "Lezione 4 · 2"),
)


@pytest.mark.parametrize("title", [*STAR_NAMES, *STARS_WHOLE])
def test_a_star_is_called_by_its_subject_and_not_by_its_number(title):
    assert coursefiles.unnumbered(title) == STAR_NAMES.get(title, title)


@pytest.mark.parametrize("shape", TOPIC_NAMES)
def test_a_topic_says_what_it_is_about_when_its_file_is_only_numbered(shape):
    from cps import studyplan

    (title, section, text), expected = TOPIC_NAMES[shape]
    read = coursefiles.Read(title, "2026-10-05", text, "reading", section)
    week = studyplan.rules_plan([("2026-10-05", 2)], [read], course="Linear Algebra")[0]
    assert week["topics"][0]["title"] == expected


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Algebra 3, Grp: CM ., Salle: Salle 4", ""),
        ("Algebra 3, Grp: TD ., Salle: Salle 4", "practice"),
        ("Mathématiques - TD - Salle B204", "practice"),
        ("Informatique - TP - Salle 2", "lab"),
        ("Theory of Computation, Grp: TD", "practice"),  # the course's own name says nothing of the class
        ("Lezione di Fisica 1", ""),
        ("Esercitazione di Fisica 1", "practice"),
        ("Analysis I (Übung)", "practice"),
        ("Statistiek werkcollege", "practice"),
        ("Física - Laboratorio", "lab"),
        ("CS 101 Discussion", "practice"),
        ("Probability", ""),
    ],
)
def test_a_class_says_whether_it_teaches_or_practises(title, kind):
    from cps.calendar_io import class_kind

    assert class_kind(title) == kind


# AUDIT 277: a list of the class's marks or of its students, by its name, in the words of seven countries, and
# what looks like one: a theorem's results, a sheet to revise from, notes, punctuation.
OF_PEOPLE = {
    "England": (
        "Grades - Quiz 1",
        "Midterm marks",
        "Quiz 2 results",
        "Results of the first midterm",
        "Class list",
    ),
    "France": (
        "Résultats du partiel 1",
        "Résultats CC1",
        "Notes de l'examen",
        "Relevé de notes",
        "Liste des étudiants",
    ),
    "Italy": ("Voti esame", "Esiti prova scritta", "Risultati dell'esame", "Elenco iscritti"),
    "Spain": ("Calificaciones", "Notas del parcial 2", "Notas finales", "Resultados examen"),
    "Germany": ("Noten Klausur", "Ergebnisse Klausur 2", "Anwesenheitsliste"),
    "the Netherlands": ("Cijfers tentamen", "Uitslag tentamen"),
    "a file's own name": ("Quiz1_grades", "exam_results_2026", "FinalMarks"),
}
NOT_OF_PEOPLE = (
    "Main results",
    "Important results for the exam",
    "Exam preparation: main results",
    "Test results of the t-statistic",
    "Résultats de contrôle optimal",
    "Notes de cours",
    "Notes de TD 3",
    "Notes for the exam",
    "Notas de clase",
    "Appunti esame",
    "Prova scritta 2024",
    "Graded assignment 2",
    "Gradient descent",
    "Question marks",
    "Landmarks in vision",
    "Linked lists",
    "Groups and rings",
    "Quiz 1 solutions",
    "Mock exam 1",
)


@pytest.mark.parametrize("country", OF_PEOPLE)
def test_a_list_of_the_class_is_told_by_its_name_in_any_country(country):
    assert [name for name in OF_PEOPLE[country] if not coursepages.of_people(name)] == []


def test_a_course_s_own_material_is_not_taken_for_a_list_of_the_class():
    assert [name for name in NOT_OF_PEOPLE if coursepages.of_people(name)] == []


# D375: what is being prepared, as it is called where it is studied.
PREPARED = {
    "presentation": (
        "Biology presentation", "Exposé d'histoire", "Présentation du mémoire de recherche",
        "Presentazione di chimica", "Exposición de física", "Pitch deck for marketing", "Poster session",
    ),
    "report": (
        "History essay", "Rapport de stage", "Compte rendu de TP", "Relazione di laboratorio",
        "Tesina di storia", "Informe de prácticas", "Problem set 4", "Final report", "DM de maths",
    ),
    "code": ("Econometrics notebook", "GitHub repo of the robot", "Código del robot", "Script R"),
    "oral": ("Oral exam of French law", "Oral de rattrapage", "Esame orale di diritto", "Khôlle de physique",
             "Colloquio di anatomia"),
    "exam": ("Statistics midterm", "Partiel de droit", "Esame di analisi", "Examen parcial",
             "Appello di febbraio"),
    "other": ("Learn to drive", "Candidature Erasmus", "Codependency reading group", "Reportage photo"),
}  # fmt: skip


@pytest.mark.parametrize("kind", PREPARED)
def test_what_is_being_prepared_is_told_by_its_name_in_any_country(kind):
    assert [name for name in PREPARED[kind] if headquarters.kind_of(name) != kind] == []


# -- the day an assignment is due (D385), as each country writes it ------------------------------------------

DEADLINES = {
    "an American syllabus": ("Submit by Friday, May 14th, 2027 (11:59 pm)", "2027-05-14", ""),
    "a British brief": ("Deadline: Friday 14 May 2027, 12:00 noon via Turnitin", "2027-05-14", "12:00"),
    "a table's cell": ("Submission deadline\n14/05/2027, 6 pm", "2027-05-14", "18:00"),
    "a French sheet": ("Date limite de rendu : vendredi 14 mai 2027, 18h30", "2027-05-14", "18:30"),
    "a French sheet, no year": ("À rendre le 14 mai à 18h sur Moodle", "2027-05-14", "18:00"),
    "an Italian one": (
        "Va consegnata entro venerdì 14 maggio 2027 alle 9.30",
        "2027-05-14",
        "09:30",
    ),
    "a Spanish one": ("Fecha límite: 14 de mayo de 2027 a las 20:00", "2027-05-14", "20:00"),
    "a Portuguese one": ("Prazo de entrega: 14 de maio de 2027", "2027-05-14", ""),
    "a German one": ("Abgabe bis 14. Mai 2027 um 12 Uhr", "2027-05-14", "12:00"),
    "the ISO way": ("Due 2027-05-14 23:59", "2027-05-14", ""),
    "a day that is no deadline": ("The data were collected on 14 May 2027.", "", ""),
}


@pytest.mark.parametrize("shape", DEADLINES)
def test_the_day_an_assignment_is_due_is_found_as_each_country_writes_it(shape):
    from cps import briefs

    text, day, hour = DEADLINES[shape]
    due, at, said = briefs.due_in(f"Assignment 2\n{text}\nGood luck", date(2026, 12, 30))
    assert (due, at) == (day, hour)
    assert bool(said) == bool(day)


FIGURES = {
    "Linear Algebra": "cube",
    "Algèbre linéaire et bilinéaire": "cube",
    "Geometria 1": "cube",
    "Analisi Matematica II": "saddle",
    "Équations différentielles": "saddle",
    "Statistica per le scienze sociali": "bell",
    "Probabilités": "bell",
    "Data Analysis": "bell",
    "Programación orientada a objetos": "serpent",
    "Machine Learning": "neuron",
    "Psicologia generale": "neuron",
    "Microéconomie": "scales",
    "Istituzioni di diritto privato": "scales",
    "Droit constitutionnel": "scales",
    "Economic History": "scales",
    "Fisica 2": "pendulum",
    "Mécanique quantique": "pendulum",
    "Physical Chemistry": "flask",
    "Química orgánica": "flask",
    "Biologie cellulaire": "helix",
    "Anatomia umana": "staff",
    "Enfermería comunitaria": "staff",
    "Civil Engineering": "compasses",
    "Storia medievale": "column",
    "Philosophie du langage": "column",
    "Relations internationales": "globe",
    "Letteratura italiana": "quill",
    "Musicologie": "lyre",
    "Macchine utensili": "gear",
    "Tesi": "key",
    "MATH-UA 123": "saddle",
    "UE 4.12": "key",
}


@pytest.mark.parametrize("course", FIGURES)
def test_a_courses_figure_is_of_what_it_is_about_in_any_country(course):
    """The drawing behind a course's constellation (DECISIONS.md D398), chosen from its name."""
    from cps import story

    assert story.figure_of(course) == FIGURES[course]


def _class_calendar(events: list[tuple[str, str]], uid: str, zone: str) -> bytes:
    """Ten weeks of the given (title, room), a weekday each, as one student's export writes them. `uid`: how
    it names each event, with its place and its week; "" for a random name."""
    cal = Calendar()
    cal.add("prodid", "-//test//class//EN")
    cal.add("version", "2.0")
    for day, (title, room) in enumerate(events):
        for week in range(10):
            event = Event()
            begin = datetime(2026, 9, 28, 9, 0, tzinfo=ZoneInfo(zone)) + timedelta(weeks=week, days=day)
            event.add("summary", title)
            event.add("location", room)
            event.add("dtstart", begin)
            event.add("dtend", begin + timedelta(hours=2))
            event.add("uid", uid.format(day=day, week=week) if uid else str(uuid.uuid4()))
            cal.add_component(event)
    return cal.to_ical()


# D392: how each system writes one lecture to two students: the course, the first's events and link, how the
# system names an event, and the second's.
_CLASSES = {
    "France, ADE: an event has one name for everybody": (
        "Algèbre 3",
        [("Algèbre 3 CM", "Amphi A"), ("Histoire CM", "Amphi B")],
        "ADE60{day}{week:06d}",
        ("https://ade.univ-a.example/jsp/custom/modules/plannings/anonymous_cal.jsp?data=1", "Europe/Paris"),
        ([("Algèbre 3 CM", "Amphi A"), ("Chimie CM", "Amphi C")], None),
        True,
    ),
    "France, Hyperplanning: the same event, the student's other courses not": (
        "Droit civil",
        [("Droit civil - CM", "Salle 12"), ("Droit pénal - TD", "Salle 3")],
        "Cours-{day}-{week}-2026-Index-Education",
        ("https://univ-b.example/hp/Telechargements/ical/a.ics", "Europe/Paris"),
        ([("Droit civil - CM", "Salle 12")], None),
        True,
    ),
    "Italy, University Planner: a new name at each export, the same room and hour": (
        "Analisi matematica 2",
        [("ANALISI MATEMATICA 2", "Aula 5"), ("FISICA 1", "Aula 2")],
        "",
        ("https://uni-c.prod.up.cineca.it/api/FiltriICal/impegniICal?id=1", "Europe/Rome"),
        ([("ANALISI MATEMATICA 2", "Aula 5"), ("CHIMICA", "Aula 7")], None),
        True,
    ),
    "Italy: the other channel, taught at the same hour in another room": (
        "Analisi matematica 2",
        [("ANALISI MATEMATICA 2", "Aula 5")],
        "",
        ("https://uni-c.prod.up.cineca.it/api/FiltriICal/impegniICal?id=1", "Europe/Rome"),
        ([("ANALISI MATEMATICA 2", "Aula 6")], None),
        False,
    ),
    "Germany: two universities with one course at one hour, in rooms of one name": (
        "Lineare Algebra I",
        [("Lineare Algebra I (Vorlesung)", "HS 1")],
        "",
        ("https://campus.uni-d.example/qisserver/ical", "Europe/Berlin"),
        ([("Lineare Algebra I (Vorlesung)", "HS 1")], "https://campus.uni-e.example/qisserver/ical"),
        False,
    ),
    "Spain: the groups of one course, each event named alike for everybody": (
        "Inglés B2",
        [("Inglés B2", ""), ("Álgebra", "Aula 1")],
        "evento-{day}-{week}@campus",
        ("https://campus.uni-f.example/horario.ics", "Europe/Madrid"),
        ([("Inglés B2", ""), ("Álgebra", "Aula 1")], None),
        None,  # Algebra is one class; the English of the second is another group's (see below)
    ),
}


@pytest.mark.parametrize("shape", _CLASSES)
def test_a_class_is_known_by_its_lectures_in_any_system(shape, tmp_path):
    course, events, uid, (link, tz), (others, other_link), one = _CLASSES[shape]

    def student(events: list[tuple[str, str]], ics: bytes, link: str) -> service.Subscription:
        names = [course_of(title) for title, _room in events]
        sub = service.new_subscription(
            subjects=[service.SubjectSpec(name, datetime(2027, 1, 20, 9, tzinfo=UTC), 3) for name in names],
            start=START,
            tz=tz,
            ics=ics,
            tasks=[],
            preferences=service.DEFAULT_PREFERENCES,
            now=datetime(2026, 9, 28, 6, 0, tzinfo=UTC),
        )
        sub = service.replace(sub, source_url=link)
        service.save_subscription(tmp_path, sub)
        return sub

    first = student(events, _class_calendar(events, uid, tz), link)
    linked = {
        service.course_key(name): {"site": "https://moodle.example", "id": 7 + i}
        for i, name in enumerate(service.topic_courses(first))
    }
    service.update_subscription(
        tmp_path, first.token, lambda s: service.replace(s, options={**s.options, "moodle_courses": linked})
    )
    assert service.mark_classes(tmp_path, first.token) == len(events)
    theirs = _class_calendar(others, uid, tz)
    if one is None:  # the second's group of English has events of its own, at the same hour, with no room
        theirs = theirs.replace(b"UID:evento-0-", b"UID:evento-9-")
    second = student(others, theirs, other_link or link)
    found = service._classes_by_lectures(tmp_path, second)
    if one is None:
        assert list(found) == [service.course_key("Álgebra")]
    else:
        assert list(found) == ([service.course_key(course)] if one else [])


# D425: the card of the day begins with a student's new semester, whenever their country has it: the zone,
# when the plan began, the exams behind, the first class of the new semester, the exam ahead, and the Monday
# the card begins on.
_SEMESTERS = {
    "France: a second semester after the exams of January": (
        "Europe/Paris", date(2026, 9, 21), [date(2027, 1, 14), date(2027, 1, 22)],
        date(2027, 2, 2), date(2027, 5, 25), date(2027, 2, 1),
    ),
    "Italy: an exam still to sit in the first weeks of classes": (
        "Europe/Rome", date(2026, 10, 5), [date(2027, 1, 25), date(2027, 2, 24)],
        date(2027, 2, 15), date(2027, 6, 21), date(2027, 3, 1),
    ),
    "Argentina: a first semester in March, by who starts with it": (
        "America/Argentina/Buenos_Aires", date(2027, 3, 10), [],
        date(2027, 3, 15), date(2027, 7, 5), date(2027, 3, 15),
    ),
    "Japan: a year that begins in April": (
        "Asia/Tokyo", date(2026, 10, 1), [date(2027, 1, 28)],
        date(2027, 4, 8), date(2027, 7, 26), date(2027, 4, 5),
    ),
    "Israel: a week that begins on Sunday": (
        "Asia/Jerusalem", date(2026, 10, 25), [date(2027, 2, 8)],
        date(2027, 3, 7), date(2027, 6, 28), date(2027, 3, 8),
    ),
    "United States: a spring quarter after the winter's finals": (
        "America/Los_Angeles", date(2027, 1, 4), [date(2027, 3, 18)],
        date(2027, 3, 30), date(2027, 6, 7), date(2027, 3, 29),
    ),
}  # fmt: skip


@pytest.mark.parametrize("country", _SEMESTERS)
def test_the_card_of_the_day_waits_for_the_new_semester_in_any_country(country):
    tz, began, behind, first, ahead, begins = _SEMESTERS[country]
    zone = ZoneInfo(tz)
    cal = Calendar()
    cal.add("prodid", "-//test//semester//EN")
    cal.add("version", "2.0")
    for week in range(10):
        event = Event()
        at = datetime.combine(first, time(10), tzinfo=zone) + timedelta(weeks=week)
        event.add("summary", "Linear Algebra")
        event.add("dtstart", at)
        event.add("dtend", at + timedelta(hours=2))
        event.add("uid", f"class-{week}@test")
        cal.add_component(event)
    exams = [(f"Winter {i}", day) for i, day in enumerate(behind)] + [("Linear Algebra", ahead)]
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(n, datetime.combine(d, time(9), tzinfo=zone), 3) for n, d in exams],
        start=began,
        tz=tz,
        ics=cal.to_ical(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=datetime.combine(began, time(7), tzinfo=zone).astimezone(UTC),
    )

    def asked(day: date) -> date | None:
        return service.card_from(sub, datetime.combine(day, time(8), tzinfo=zone).astimezone(UTC))

    assert asked(begins - timedelta(days=1)) is None  # the Sunday before
    assert asked(begins) == asked(begins + timedelta(days=40)) == begins
