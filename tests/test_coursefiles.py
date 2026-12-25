"""
What a course's files are about and when they were taught, from what they hold (DECISIONS.md D340,
AUDIT 278). The owner, going through their own Moodle: "check that the materials generated are reasonable".

What must hold: a file whose name only numbers it is called by the title it opens with, without the
course's name, its teacher's or its school's, a title broken over two lines whole; solutions, exercises,
books and the course's own papers are no topics; five lectures put on Moodle on one evening are not one
week's; what a first page or the course's calendar says outranks the day of an upload, and the numbers of a
series stay in order; a lecture too large to read is still in its week. Every course and person here is
made up.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from cps import coursefiles, service, studyplan
from cps.coursefiles import Line, Placed, Read
from cps.store import Store

MONDAYS = [date(2026, 9, 14) + timedelta(weeks=k) for k in range(12)]
TUESDAYS = {m + timedelta(days=1) for m in MONDAYS}


def _week(number: int) -> str:
    return MONDAYS[number - 1].isoformat()


# -- what a file is about ----------------------------------------------------------------------------

# A course's decks as three teachers open them: the title of the day, broken where the slide ends, who gives
# it, where, when, and the number at the foot; one begins with the course's name.
AT = "School of Example"
DECKS = {
    "Lecture 2": (
        "Sensors and",
        "Signals",
        "A. Rossi",
        AT,
        "Friday, 25 September 2026",
        "Lecture 02 of Robotics",
    ),
    "Lecture 3": (
        "Gradient",
        "Descent",
        "B. Weiss",
        AT,
        "October 2, 2026",
        "Lecture 03 ofRobotics",
        "Why gradient descent",
    ),
    "Lecture 4": ("Backpropagation", "A. Rossi", AT, "Friday, 9 October 2026", "Lecture 04 of Robotics"),
    "Lecture 5": (
        "Robotics",
        "05 - Linear classiﬁcation and the perceptron",
        "Zoom on the neuron",
        "It sums.",
    ),
    "Lecture 6": ("Control", "A. Rossi", AT, "Friday, 23 October 2026", "Lecture 06 of Robotics", "Outline"),
}


def test_a_deck_is_called_by_the_title_it_opens_with():
    read = [Read(title, "", "\n".join(lines), "reading") for title, lines in DECKS.items()]
    assert [n.called for n in coursefiles.names(read, "Robotics")] == [
        "Lecture 2 · Sensors and Signals",
        "Lecture 3 · Gradient Descent",
        "Lecture 4 · Backpropagation",
        "Lecture 5 · Linear classification and the perceptron",
        "Lecture 6 · Control",
    ]


# One file alone, as the first of a course is: its name, its section, what it opens with; the course.
ALONE = {
    "a handout with its teacher's name first": (
        ("cm 09-students", "", "Jean DUPONT MARTIN\nAlgebra 3: Lecture 09: Normal Subgroups\n2026-2027"),
        "Algebra 3",
        "cm 09 · Normal Subgroups",
    ),
    "France": (
        ("CM05_etudiants.pdf", "", "Analyse 2\nCours 5 : Séries entières\nAnnée 2026-2027"),
        "Analyse 2",
        "CM05 · Séries entières",
    ),
    "Italy": (
        ("Lezione_07", "", "Fisica 1\nLezione 7: Onde e interferenza"),
        "Fisica 1",
        "Lezione 07 · Onde e interferenza",
    ),
    "Germany": (
        ("VL_03", "Folien", "Lineare Algebra\nVorlesung 3: Eigenwerte und Eigenvektoren"),
        "Lineare Algebra",
        "VL 03 · Eigenwerte und Eigenvektoren",
    ),
    "the Netherlands": (
        ("HC 5", "", "Kansrekening\nCollege 5: De wet van Bayes"),
        "Statistiek",
        "HC 5 · De wet van Bayes",
    ),
    "a remark in brackets": (
        ("CM 13 (extra, for those who want more)", "", "Lecture 13: Finite fields"),
        "Algebra",
        "CM 13 · Finite fields",
    ),
    "a first lecture": (
        ("Slides 0", "", "Introduction\nSep 17th, 2026\nTeaching schedule"),
        "Economics",
        "Slides 0 · Introduction",
    ),
    "a name that says it": (
        ("L10. Curves and surfaces", "Lectures", "Whatever"),
        "Analysis",
        "L10. Curves and surfaces",
    ),
    "a scan": (("Lecture 4", "Lectures", ""), "Analysis", "Lecture 4"),
    "nothing but prose": (
        ("Lecture 4", "", "we saw last week that a group is a set.\nx = y + 1"),
        "Algebra",
        "Lecture 4",
    ),
}


@pytest.mark.parametrize("shape", ALONE)
def test_a_file_that_is_only_numbered_says_what_it_is_about(shape):
    (title, section, text), course, expected = ALONE[shape]
    assert coursefiles.names([Read(title, "", text, "reading", section)], course)[0].called == expected


def test_names_that_share_their_first_words_are_told_by_the_rest():
    titles = [f"Econ_Net_0{n}" for n in (1, 2, 3)] + ["Econ_Net-Growth_and_inequality"]
    titles += [
        "Presentation_The_price_of_data",
        "Presentation_Two_sided_markets",
        "Presentation_Data_and_trade",
    ]
    subjects = ("Search costs", "Platforms", "Auctions")
    texts = [f"Economics of\nNetworks\n{t}\nOct {n}, 2026" for n, t in enumerate(subjects, 1)] + [""] * 4
    read = [Read(t, "", x, "reading") for t, x in zip(titles, texts, strict=True)]
    assert [n.called for n in coursefiles.names(read, "Networks III")] == [
        "Econ Net 01 · Search costs",
        "Econ Net 02 · Platforms",
        "Econ Net 03 · Auctions",
        "Growth and inequality",
        "The price of data",
        "Two sided markets",
        "Data and trade",
    ]


@pytest.mark.parametrize(
    ("name", "section", "text", "kind"),
    [
        ("2. Open sets SOLVED", "Tutorials", "", "solutions"),
        ("Esercizi 3 svolti", "", "", "solutions"),
        ("1. Norms", "Tutorials", "", "exercises"),
        ("Séance 4", "TD", "", "exercises"),
        ("From idea to tests", "Part II", "Tutorial 1: From idea to tests\nObjective.", "exercises"),
        ("Blatt 4", "", "", "exercises"),
        ("References_03 · Smith_2019.pdf", "Session 3", "", "beside"),
        ("Introduction to real analysis", "Books", "", "book"),
        ("A probability path", "General", "A probability path\nExample Press\nISBN 0-000-00000-0", "book"),
        ("Course_Outline", "", "", "course"),
        ("Algebra3 Syllabus and Calendar", "", "", "course"),
        ("Programme linéaire", "", "", "reading"),
        ("Revision 1-6", "", "Revision Test – Lessons 1–6\nAnswer all questions", "exam"),
        ("Lecture 3 The sorting problem", "Tutorials", "", "reading"),
        ("Slides S2", "Session 2", "Session 2: How good is an estimator?", "reading"),
    ],
)
def test_what_a_file_is_for(name, section, text, kind):
    assert coursefiles.kind_of(name, section, text) == kind


def test_a_file_s_points_are_its_plan_else_its_numbered_sections():
    deck = "Sequence models\nOutline\n- Recurrent networks\n- Gated networks\n- Conclusion\n3\nWhy sequences"
    assert coursefiles.points(deck, 4) == ["Recurrent networks", "Gated networks"]
    notes = (
        "1 Normal subgroups\nRecall the cosets.\n1 Prove that\n2 Factor groups\nWe divide.\n3 References\n"
    )
    assert coursefiles.points(notes, 4) == ["Normal subgroups", "Factor groups"]
    assert coursefiles.points("1. Take the eggs\n2. Beat them\n3. Add sugar\nThen wait.", 4) == []  # a list


# -- when it was taught ------------------------------------------------------------------------------


def _numbered(numbers, uploads, texts=None, series="lecture"):
    read = [
        Read(f"CM {n}", _week(1), (texts or {}).get(n, ""), "reading", uploaded=day)
        for n, day in zip(numbers, uploads, strict=True)
    ]
    return read, [Placed(series, n, put=True) for n in numbers]


def _weeks(read, places, met=TUESDAYS, rows=(), abouts=None):
    found = coursefiles.settle(read, abouts or [""] * len(read), places, MONDAYS, met, rows)
    return [MONDAYS.index(date.fromisoformat(w)) + 1 for w in found]


def test_lectures_put_there_together_are_not_one_week_s():
    # CM 1 to 5 as the course went; 6 to 9 on one evening of the tenth week, when the teacher caught up.
    days = [m + timedelta(days=1) for m in MONDAYS[:5]] + [MONDAYS[9]] * 4
    read, places = _numbered(range(1, 10), days)
    assert _weeks(read, places) == [1, 2, 3, 4, 5, 6, 8, 9, 10]
    # The tutorials of the same numbers were put there each week: they tell the lectures' weeks.
    each = [m + timedelta(days=1) for m in MONDAYS[:9]]
    sheets, theirs = _numbered(range(1, 10), each, series="practice")
    assert _weeks(read + sheets, places + theirs) == [*range(1, 9), 10, *range(1, 10)]


def test_a_teacher_who_uploads_a_week_late_is_told_by_the_files_that_say_their_day():
    first = {n: f"Title\n{MONDAYS[n - 1] + timedelta(days=1):%d %B %Y}" for n in (1, 2, 4, 5)}
    read, places = _numbered(range(1, 6), [m + timedelta(days=8) for m in MONDAYS[:5]], first)
    assert _weeks(read, places) == [
        1,
        2,
        3,
        4,
        5,
    ]  # CM 3 says no day: a week before its upload, as the others


def test_numbers_go_on_in_order_and_a_late_one_goes_back_to_its_place():
    days = [m + timedelta(days=1) for m in MONDAYS[:6]]
    days[3] = MONDAYS[9]  # CM 4 put there five weeks late
    read, places = _numbered(range(1, 7), days)
    assert _weeks(read, places) == [1, 2, 3, 4, 5, 6]


def test_the_day_slides_were_printed_is_no_class_s():
    printed = {n: "Title\n17 November 2026" for n in range(1, 7)}
    read, places = _numbered(range(1, 7), [m + timedelta(days=1) for m in MONDAYS[:6]], printed)
    assert date(2026, 11, 17) in TUESDAYS and _weeks(read, places) == [1, 2, 3, 4, 5, 6]


def test_a_day_written_in_figures_is_the_one_the_course_met():
    read, places = _numbered([1, 2], [MONDAYS[8]] * 2, {1: "Sets\n06/10/2026", 2: "Maps\n10/13/2026"})
    assert _weeks(read, places) == [4, 5]
    # With its hour, it is when the page was made.
    made = {1: "Sets\nMonday, September 21, 2026 6:24 PM"}
    read, places = _numbered([1, 2], [MONDAYS[4], MONDAYS[8]], made)
    assert _weeks(read, places) == [5, 9]


def test_the_files_of_a_folder_go_by_the_classes_of_their_numbers():
    read, places = _numbered(range(1, 5), [MONDAYS[0]] * 4)  # all put there on the first day
    inside = [Placed("lecture", p.number, inside=True) for p in places]
    found = coursefiles.settle(read, [""] * 4, inside, MONDAYS, TUESDAYS, (), {"lecture": [1, 2, 4, 5]})
    assert found == [_week(n) for n in (1, 2, 4, 5)]


CALENDAR = """# Groups and rings

| Date | Session | Topic | Reading |
| ---- | ------- | ----- | ------- |
| Tue, 15-09-26 | 1.1 | Integers. Division algorithm. Greatest common divisor. | Chapter 0 |
| Tue, 22-09-26 | 2.1 | Groups, examples of groups, basic properties | Chapter 1: Introduction to groups |
| Tue, 22-09-26 | 2.2 | Continuation | |
| Tue, 29-09-26 | 3.1 | Mock exam 1 | |
| Tue, 06-10-26 | 4.1 | Permutation groups | Chapter 5: Permutation groups |
| Tue, 13-10-26 | 5.1 | Normal subgroups and factor groups | Chapter 9 |
| Tue, 20-10-26 | 6.1 | Rings and integral domains | Chapter 12 |
"""


def test_the_course_s_calendar_places_its_files_and_gives_what_they_do_not():
    papers = [Read("Syllabus and calendar", "course", CALENDAR, "course")]
    rows = coursefiles.calendar(papers, TUESDAYS, "Algebra 3", ["Algebra 3", "Statistics"])
    assert [(line.day.day, line.topic) for line in rows] == [
        (15, "Integers. Division algorithm. Greatest common divisor"),
        (22, "Groups, examples of groups, basic properties"),
        (6, "Permutation groups"),
        (13, "Normal subgroups and factor groups"),
        (20, "Rings and integral domains"),
    ]  # a class that goes on and a mock exam teach nothing new
    abouts = ["", "", "Permutations", "Factor Groups and Normal Subgroups", "Rings"]
    read, places = _numbered(range(1, 6), [MONDAYS[10]] * 5)
    assert _weeks(read, places, rows=rows, abouts=abouts)[2:] == [4, 5, 6]
    # Another course's calendar, whose days are not this one's: left aside.
    wednesdays = {m + timedelta(days=2) for m in MONDAYS}
    assert coursefiles.calendar(papers, wednesdays, "Statistics", ["Algebra 3"]) == []


def test_a_programme_of_several_courses_gives_only_this_one_s_calendar():
    def table(topics):
        days = [m + timedelta(days=1) for m in MONDAYS]
        return "".join(f"{day:%d/%m/%Y} {topic}\n" for day, topic in zip(days, topics, strict=False))

    text = "Programme\n\nAlgebra 3\n" + table(["Groups", "Rings", "Fields", "Galois theory"])
    text += "\nStatistics\n" + table(["Estimators", "Intervals", "Tests", "Regression"])
    papers = [Read("Syllabus", "course", text, "course")]
    names = ["Algebra 3", "Statistics", "Ethics"]
    assert coursefiles.calendar(papers, TUESDAYS, "Statistics", names)[0].topic == "Estimators"
    assert coursefiles.calendar(papers, TUESDAYS, "Ethics", names) == []


def test_the_rules_plan_says_each_topic_once_with_its_sections():
    week, after, last = (_week(n) for n in (1, 2, 3))
    deck = "Session 1: How good is an estimator?"
    read = [
        Read("Toolbox S1", week, "Session 1 toolbox: how good is an estimator?", "reading"),
        Read("Slides S1", week, f"{deck}\nPlan\n- Bias\n- Variance of an estimator\n- Risk\n", "reading"),
        Read("Slides S1 - Annotated", week, deck, "reading"),
        *(Read(f"{name} S{n}", "course", "", "reading") for name in ("Slides", "Toolbox") for n in (2, 3)),
        Read("Practical session", week, "", "exercises"),
        Read("Books · Example.pdf", after, "", "book"),
        Read("Old notes", last, "", "solutions"),
    ]
    weeks = [(week, 1), (after, 2), (last, 3)]
    plan = studyplan.rules_plan(weeks, read, continued=True, course="Statistics")
    assert [t["title"] for t in plan[0]["topics"]] == ["Slides S1 · How good is an estimator?"]
    assert plan[0]["topics"][0]["points"] == ["Bias", "Variance of an estimator", "Risk"]
    assert [h["kind"] for h in plan[0]["how"]] == ["read", "self-test", "exercises"]
    assert plan[1]["continued"] == plan[2]["continued"] == 1  # a book and a solution are no topics
    rows = [Line(date(2026, 9, 22), "Confidence intervals, their length, their coverage")]
    again = studyplan.rules_plan(weeks, read, continued=True, course="Statistics", rows=rows)
    assert again[1]["topics"][0]["title"].startswith("Confidence intervals") and again[2]["continued"] == 2


# -- a course read from Moodle, from its files to the week's sessions --------------------------------

SITE = "https://moodle.university.example"
LATE = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
SUBJECTS = [
    "Integers",
    "Groups",
    "Cyclic groups",
    "Permutations",
    "Normal subgroups",
    "Homomorphisms",
    "Ideals",
]


class Moodle:
    """An algebra course as its teacher keeps it on Moodle, made up: the first four lectures put there as the
    course went, the other three together on one evening of December, a fourth too large to read; exercises, a
    book, last week's solutions, and the calendar in its syllabus."""

    def __init__(self, classes: list[date], *, calendar: bool = True) -> None:
        self.classes, self.calendar = classes, calendar
        self.texts: dict[str, str] = {}

    def module(self, n: int, name: str, filename: str, day: date, text: str, size: int = 900) -> dict:
        address = f"{SITE}/webservice/pluginfile.php/31/mod_resource/content/0/{filename}"
        self.texts[address] = text
        stamp = int(datetime.combine(day, time(15, 0), tzinfo=UTC).timestamp())
        held = {
            "type": "file",
            "filename": filename,
            "filesize": size,
            "fileurl": address,
            "timecreated": stamp,
        }
        return {
            "id": n,
            "name": name,
            "modname": "resource",
            "url": f"{SITE}/mod/resource/view.php?id={n}",
            "contents": [held],
        }

    def call(self, site, key, function, params=None):
        if function == "core_webservice_get_site_info":
            names = ("core_course_get_contents", "core_enrol_get_users_courses")
            return {"sitename": "U", "userid": 5, "functions": [{"name": n} for n in names]}
        if function == "core_enrol_get_users_courses":
            return [{"id": 31, "fullname": "Algebra 3", "shortname": "ALG3", "visible": 1}]
        evening = date(2026, 12, 18)
        lectures = []
        for k, subject in enumerate(SUBJECTS, 1):
            text = f"Ada LOVEDAY\nAlgebra 3: Lecture {k:02d}: {subject}\n2026-2027\n"
            text += "1 What it is for\nWe begin.\n2 Examples\nEnough."
            day = self.classes[k - 1] if k <= 4 else evening
            lectures.append(self.module(100 + k, f"cm {k:02d}-students", f"cm{k:02d}.md", day, text))
        lectures.append(self.module(108, "cm 08-students", "08_Polynomial_rings.md", evening, "", 40_000_000))
        rows = "".join(
            f"| {day:%d/%m/%Y} | {s} | |\n" for day, s in zip(self.classes[1:], SUBJECTS, strict=False)
        )
        table = "# Algebra 3\n\n| Date | Topic | Reading |\n| --- | --- | --- |\n" + rows
        papers = (
            [self.module(200, "Syllabus", "syllabus.md", self.classes[0], table)] if self.calendar else []
        )
        sheets = [
            self.module(300, "td 01", "td01.md", self.classes[1], "Tutorial 1: Integers"),
            self.module(301, "td 01-solutions", "td01s.md", self.classes[5], "Tutorial 1: Integers"),
        ]
        book = self.module(400, "Introduction to algebra", "book.md", self.classes[2], "ISBN 0-000-00000-0")
        return [
            {"id": 0, "section": 0, "name": "General", "modules": papers},
            {"id": 1, "section": 1, "name": "Lectures", "modules": lectures},
            {"id": 2, "section": 2, "name": "TD", "modules": sheets},
            {"id": 3, "section": 3, "name": "Books", "modules": [book]},
        ]

    def fetch(self, url, *, limit):
        return self.texts[url.split("?token=")[0]].encode()


def _course(root: Path) -> tuple[service.Subscription, int, list[date]]:
    """A plan on the sample semester, its algebra course, and the first day it meets in each of its weeks."""
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=LATE,
    )
    sub = service.finish_first_run(sub)
    first: dict[int, date] = {}
    for c in service._classes_by_week(sub, "Algebra 3"):
        first.setdefault(c.week, c.end.date())
    return sub, service.topic_courses(sub).index("Algebra 3"), list(first.values())


def _read_course(root, sub, index, moodle, **more):
    key = "0123456789abcdef0123456789abcdef"
    sub = service.connect_moodle_key(sub, key, call=moodle.call, now=LATE, site_text=SITE)
    read, summary = service.read_moodle_course(
        root, sub, index, call=moodle.call, fetch=moodle.fetch, now=LATE, **more
    )
    service.save_subscription(root, read)
    return read, summary


def _monday(day: date) -> str:
    return (day - timedelta(days=day.weekday())).isoformat()


def test_a_course_from_moodle_has_each_lecture_in_its_week_by_its_own_name(tmp_path):
    sub, index, classes = _course(tmp_path)
    read, summary = _read_course(tmp_path, sub, index, Moodle(classes))
    assert summary["files"] == 11 and summary["failed"] == 0  # the large one is known by its name
    plan = service.study_plan_view(read, index, LATE, store=tmp_path)
    topics = {t["title"]: w["monday"] for w in plan["weeks"] if not w["continued"] for t in w["topics"]}
    # The calendar has each subject a week after the lecture of its number: its days are the ones that hold.
    expected = {f"cm {k:02d} · {s}": _monday(classes[k]) for k, s in enumerate(SUBJECTS, 1)}
    assert {title: monday for title, monday in topics.items() if title in expected} == expected
    assert (
        next(m for t, m in topics.items() if t.startswith("cm 08 · Polynomial rings"))
        > expected["cm 07 · Ideals"]
    )
    assert not any("ISBN" in t or "Introduction to algebra" in t or "Syllabus" in t for t in topics)
    # The course's materials and the text of its files follow, and the solutions stay with their sheet.
    where = {
        x["title"]: x["week"] or x["shelf"]
        for x in read.options["materials"][service.course_key("Algebra 3")]
    }
    assert where["cm 06-students"] == _monday(classes[6]) and where["Introduction to algebra"] == "course"
    assert where["td 01"] == where["td 01-solutions"] == _monday(classes[1])
    with Store(tmp_path).connection() as db:
        kept = dict(db.execute("SELECT title, week FROM course_texts"))
    assert kept["cm 06-students"] == _monday(classes[6]) and "cm 08-students" not in kept


def test_what_the_student_moved_stays_and_the_topics_follow_it(tmp_path):
    sub, index, classes = _course(tmp_path)
    moodle = Moodle(classes, calendar=False)
    read, _ = _read_course(tmp_path, sub, index, moodle)
    items = read.options["materials"][service.course_key("Algebra 3")]
    # Nothing but numbers and days: the three put there together are spread over the weeks up to that evening.
    weeks = [next(x["week"] for x in items if x["title"] == f"cm {k:02d}-students") for k in range(1, 8)]
    assert weeks == sorted(weeks) and len(set(weeks)) == 7 and weeks[:4] == [_monday(d) for d in classes[:4]]
    chosen = next(x for x in items if x["title"] == "cm 05-students")
    moved = service.move_course_material(read, index, chosen["id"], _monday(classes[8]))
    again, _ = _read_course(tmp_path, moved, index, moodle)
    plan = service.study_plan_view(again, index, LATE, store=tmp_path)
    of = {t["title"]: w["monday"] for w in plan["weeks"] if not w["continued"] for t in w["topics"]}
    assert of["cm 05 · Normal subgroups"] == _monday(classes[8])


def test_a_plan_the_older_rules_made_is_made_again_at_the_daily_look(tmp_path):
    sub, index, classes = _course(tmp_path)
    read, _ = _read_course(tmp_path, sub, index, Moodle(classes))
    key = service.course_key("Algebra 3")
    unchanged = _read_course(tmp_path, read, index, Moodle(classes), again=True)[1]
    assert unchanged.get("unchanged")
    plans = {**read.options["study_plans"], key: {**read.options["study_plans"][key], "reader": 2}}
    older = service.replace(read, options={**read.options, "study_plans": plans})
    assert not _read_course(tmp_path, older, index, Moodle(classes), again=True)[1].get("unchanged")
