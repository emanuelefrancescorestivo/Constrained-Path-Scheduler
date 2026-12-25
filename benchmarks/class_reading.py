"""How long the server reads a course's files for a class, the first student and the others (D348).

    python benchmarks/class_reading.py [folder] [--each]

Twelve public lectures (`lecture_pieces.FILES`, downloaded into `folder`, a temporary one otherwise) on a
Moodle made up here, which answers at once: what is timed is the server's own work, not a university's
network. Four students link the course one after another. A file Moodle dates is fetched and read once for all
of them; with `--each`, Moodle says no date and every student has them all read again, as before D348.
"""

from __future__ import annotations

import sys
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import lecture_pieces

from cps import service

ROOT = Path(__file__).resolve().parents[1]
SITE, KEY = "https://moodle.example.edu", "0123456789abcdef0123456789abcdef"
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)
LECTURES, STUDENTS = 12, 4


class Moodle:
    def __init__(self, files: list[Path], dated: bool) -> None:
        self.files, self.dated, self.asked = {f.name: f for f in files}, dated, 0

    def call(self, site: str, key: str, function: str, params: dict | None = None) -> object:
        if function == "core_webservice_get_site_info":
            names = ("core_course_get_contents", "core_enrol_get_users_courses")
            return {"sitename": "Made up", "userid": 5, "functions": [{"name": n} for n in names]}
        if function == "core_enrol_get_users_courses":
            return [{"id": 31, "fullname": "Algebra 3", "shortname": "ALG3", "visible": 1}]
        modules = []
        for n, (name, file) in enumerate(self.files.items(), 1):
            address = f"{SITE}/webservice/pluginfile.php/{n}/mod_resource/content/0/{name}"
            item = {"type": "file", "filename": name, "filesize": file.stat().st_size, "fileurl": address}
            if self.dated:
                item["timemodified"] = 1_790_000_000 + n
            page = f"{SITE}/mod/resource/view.php?id={n}"
            modules.append(
                {"id": n, "name": f"Lecture {n}", "modname": "resource", "url": page, "contents": [item]}
            )
        return [{"id": 1, "section": 1, "name": "Lectures", "modules": modules}]

    def fetch(self, url: str, *, limit: int) -> bytes:
        self.asked += 1
        return self.files[url.split("?")[0].rsplit("/", 1)[1]].read_bytes()


def link(root: Path, moodle: Moodle) -> float:
    """A student links the course: the seconds its reading took."""
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples" / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    sub = service.connect_moodle_key(sub, KEY, call=moodle.call, now=NOW, site_text=SITE)
    index = service.topic_courses(sub).index("Algebra 3")
    start = time.perf_counter()
    sub, _summary = service.read_moodle_course(
        root, sub, index, call=moodle.call, fetch=moodle.fetch, now=NOW
    )
    service.save_subscription(root, sub)
    return time.perf_counter() - start


def main() -> int:
    asked_for = [x for x in sys.argv[1:] if not x.startswith("--")]
    with tempfile.TemporaryDirectory() as temporary, tempfile.TemporaryDirectory() as root:
        folder = Path(asked_for[0] if asked_for else temporary)
        folder.mkdir(parents=True, exist_ok=True)
        named = [(name, at) for group in lecture_pieces.FILES.values() for name, at in group.items()]
        files: list[Path] = []
        for name, address in named:
            if len(files) == LECTURES:
                break
            there = lecture_pieces.fetch(folder, name, address)
            files += [there] if there is not None else []
        moodle = Moodle(files, dated="--each" not in sys.argv)
        took = [link(Path(root), moodle) for _student in range(STUDENTS)]
    after = took[1:]
    print(f"{len(files)} lectures: the first student {took[0]:.0f} s, each one after", end=" ")
    print(f"{sum(after) / len(after):.1f} s; files asked of Moodle: {moodle.asked}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
