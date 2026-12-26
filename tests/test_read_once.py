"""
D348 (the owner, about to share the app with a group of 172: "are we ready for the serious attempt?"): a
file of a course on Moodle is fetched and read once for everyone Moodle lists it to. What must hold: a
classmate gets the same text, the same questions and the same pictures with no file asked of Moodle; a file
its teacher changed is read again, and it alone; where Moodle does not say when a file changed, or on
another Moodle, it is read as before; nothing is kept for it that does not go with the plans it belongs to.
"""

from __future__ import annotations

import io
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

pytest.importorskip("pypdf")
from pypdf import PdfWriter

from cps import service, showcase

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)
SITE = "https://moodle.example.edu"
KEY = "0123456789abcdef0123456789abcdef"
MARK = 1_790_000_000
WORDS = """# Groups
- Coset: a subset of a group moved by one of its elements
- Kernel: what a homomorphism sends to the identity
- Orbit: the points a group moves one point to
- Order: how many times an element is repeated to give the identity
- Centre: the elements that commute with all the others
"""
PEOPLE = "\n".join(f"Name{k} SURNAME{k} name{k}.surname{k}@etu.example.edu {k} 14.5" for k in range(12))
PAGE = "<h3>Rings</h3><p>Ideal: a subset closed under multiplication by anything in the ring</p>"


def _scan() -> bytes:
    """A PDF whose page is a picture, or nothing at all: it gives no text."""
    pages, out = PdfWriter(), io.BytesIO()
    pages.add_blank_page(width=300, height=200)
    pages.write(out)
    return out.getvalue()


SCAN = _scan()
FILES = {
    "notes.pdf": showcase.demo_notes,
    "scan.pdf": lambda: SCAN,
    "drawings.pdf": showcase.demo_drawings,
    "words.md": lambda: WORDS.encode(),
    "groups.txt": lambda: PEOPLE.encode(),
    "index.html": lambda: PAGE.encode(),
}


class Moodle:
    """A course of five files and a page written on Moodle, which remembers what it was asked for."""

    def __init__(self, site: str = SITE, dated: bool = True) -> None:
        self.site, self.dated = site, dated
        self.changed = dict.fromkeys(FILES, MARK)
        self.asked: list[str] = []

    def call(self, site, key, function, params=None):
        if function == "core_webservice_get_site_info":
            names = ("core_course_get_contents", "core_enrol_get_users_courses")
            return {"sitename": "U", "userid": 5, "functions": [{"name": n} for n in names]}
        if function == "core_enrol_get_users_courses":
            return [{"id": 31, "fullname": "Algebra 3", "shortname": "ALG3", "visible": 1}]
        modules = []
        for n, name in enumerate(FILES, 1):
            kind = "page" if name == "index.html" else "resource"
            file = {
                "type": "file",
                "filename": name,
                "filesize": 0 if kind == "page" else 900,
                "fileurl": f"{self.site}/webservice/pluginfile.php/{n}/mod_{kind}/content/0/{name}",
            }
            if self.dated:
                file["timemodified"] = self.changed[name]
            modules.append(
                {
                    "id": n,
                    "name": f"Lecture {n}",
                    "modname": kind,
                    "url": f"{self.site}/mod/{kind}/view.php?id={n}",
                    "contents": [file],
                }
            )
        return [{"id": 1, "section": 1, "name": "Lectures", "modules": modules}]

    def fetch(self, url: str, *, limit: int) -> bytes:
        name = url.split("?")[0].rsplit("/", 1)[1]
        self.asked.append(name)
        return FILES[name]()

    def told(self) -> list[str]:
        """The files asked since the last time, by name."""
        asked, self.asked = sorted(self.asked), []
        return asked


def _reads(root: Path, moodle: Moodle, sub: service.Subscription | None = None) -> service.Subscription:
    """A student who links the course, or looks at it again."""
    if sub is None:
        sub = service.new_subscription(
            subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
            start=date(2026, 9, 29),
            tz="Europe/Paris",
            ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
            tasks=[],
            preferences=service.DEFAULT_PREFERENCES,
            now=NOW,
        )
        sub = service.finish_first_run(sub)
        sub = service.connect_moodle_key(sub, KEY, call=moodle.call, now=NOW, site_text=moodle.site)
    index = service.topic_courses(sub).index("Algebra 3")
    sub, _summary = service.read_moodle_course(
        root, sub, index, call=moodle.call, fetch=moodle.fetch, now=NOW
    )
    service.save_subscription(root, sub)
    return sub


def _kept(root: Path, token: str) -> dict[str, list[tuple]]:
    with service._store(root).connection() as db:
        return {
            "texts": db.execute(
                "SELECT course, item, title, week, text, drawn, facts, copy, whole FROM course_texts "
                "WHERE token = ? ORDER BY item",
                (token,),
            ).fetchall(),
            "files": db.execute(
                "SELECT course, item, file, title, week, kind FROM course_files "
                "WHERE token = ? ORDER BY item",
                (token,),
            ).fetchall(),
        }


def test_a_classmate_has_all_of_it_with_no_file_asked_of_moodle(tmp_path):
    moodle = Moodle()
    first = _reads(tmp_path, moodle)
    assert moodle.told() == sorted(FILES)
    second = _reads(tmp_path, moodle)
    assert moodle.told() == ["groups.txt"]  # a list of the class: nothing of it is kept, so none to give
    had, has = _kept(tmp_path, first.token), _kept(tmp_path, second.token)
    assert had == has and len(has["texts"]) == 4 and len(has["files"]) == 3  # the scan gives no text
    assert not any("SURNAME" in row[4] for row in has["texts"])
    key = service.course_key("Algebra 3")
    said = [sorted(x["fact"].id for x in service._lecture_facts(tmp_path, s, key)) for s in (first, second)]
    assert said[0] == said[1] and len(said[0]) >= 5
    figures = [len(service._figure_rows(tmp_path, s)) for s in (first, second)]
    assert figures[0] == figures[1] >= 1
    # D360: and each lecture whole, by the same digest, for the same questions to be the class's.
    assert all(row[8] for row in has["texts"])
    lectures = [[x["key"] for x in service._game_lectures(tmp_path, s, key)] for s in (first, second)]
    assert lectures[0] == lectures[1]


def test_a_file_its_teacher_changed_is_read_again_and_it_alone(tmp_path):
    moodle = Moodle()
    first, second = _reads(tmp_path, moodle), _reads(tmp_path, moodle)
    moodle.told()
    moodle.changed["words.md"] += 60
    _reads(tmp_path, moodle, first)
    assert moodle.told() == ["groups.txt", "words.md"]
    _reads(tmp_path, moodle, second)
    assert moodle.told() == ["groups.txt"]  # the copy the first one's look has just read
    assert _kept(tmp_path, first.token) == _kept(tmp_path, second.token)


@pytest.mark.parametrize("other", [Moodle(dated=False), Moodle(site="https://moodle.other.edu")])
def test_what_is_not_surely_the_same_copy_is_read(tmp_path, other):
    _reads(tmp_path, Moodle(dated=other.dated))
    _reads(tmp_path, other)
    assert other.told() == sorted(FILES)


def test_files_are_read_anew_when_the_way_of_reading_changes_or_a_picture_is_lost(tmp_path, monkeypatch):
    moodle = Moodle()
    _reads(tmp_path, moodle)
    moodle.told()
    lost = next(service._store(tmp_path).figures.glob("*.png"))
    lost.unlink()
    _reads(tmp_path, moodle)
    asked = moodle.told()
    assert len(asked) == 2 and sum(name.endswith(".pdf") for name in asked) == 1 and lost.exists()
    monkeypatch.setattr(service, "READ_AS", service.READ_AS + 1)
    _reads(tmp_path, moodle)
    assert moodle.told() == sorted(FILES)


def test_nothing_is_kept_beyond_the_plans_it_belongs_to(tmp_path):
    moodle = Moodle()
    first, second = _reads(tmp_path, moodle), _reads(tmp_path, moodle)
    has = _kept(tmp_path, second.token)
    service.delete_subscription(tmp_path, first.token)
    assert _kept(tmp_path, second.token) == has
    service.delete_subscription(tmp_path, second.token)
    moodle.told()
    _reads(tmp_path, moodle)
    assert moodle.told() == sorted(FILES)
