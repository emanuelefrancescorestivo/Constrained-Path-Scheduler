"""
A course's file opened in the app (DECISIONS.md D422). The owner, 2027-01-02, of the Studio's materials: "if I
tap a material it sends me to Moodle, but I have to sign in? That is an annoying wall in between".

What must hold: a file, a folder's, a page's words and where a link leads are asked of Moodle with the
student's own key and handed to that student alone; nothing of it is kept and the key never leaves the
server; what Moodle refuses, what its teacher asked to keep out and what is not theirs is said, with Moodle's
own page a tap away; a file is never opened as a page of ours; and a page with nothing to open carries nothing
for it.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_moodle_study import KEY, NOW, SITE, FakeMoodle, _file, _module, _plan

from cps import service, showcase, sources
from cps.web import Config, create_app

STATIC = Path(service.__file__).parent / "web" / "static"
PDF = showcase.demo_notes()
ELSEWHERE = "https://video.example.org/lecture?a=1&b=2"
NASTY = "# Limits\n\nThe limit is **L**.\n\n- one <script>alert(1)</script>\n- two & three"
BODIES = {
    "week2.pdf": PDF,
    "ex2.md": NASTY.encode(),
    "a.pdf": PDF,
    "b.md": b"# B",
    "sums.xlsx": b"PK\x03\x04no",
}
COURSE = [
    {
        "section": 2,
        "name": "Week 2 – Limits",
        "modules": [
            _module(30, "resource", "Slides: limits", [_file("week2.pdf")]),
            _module(31, "resource", "Exercises 2", [_file("ex2.md")]),
            _module(32, "folder", "Past sheets", [_file("a.pdf"), _file("b.md")]),
            _module(33, "url", "A video", [{"type": "url", "filename": "A video", "fileurl": ELSEWHERE}]),
            _module(34, "quiz", "A quiz", []),
            _module(35, "resource", "Sums", [_file("sums.xlsx")]),
        ],
    }
]


class Moodle(FakeMoodle):
    def __init__(self):
        super().__init__(contents=COURSE)

    def fetch(self, url, *, limit):
        self.fetched.append(url)
        assert url.startswith(SITE) and url.endswith(f"&token={KEY}")
        return BODIES[url.split("?", 1)[0].rsplit("/", 1)[1]]


@pytest.fixture
def course(tmp_path):
    """A student whose course is read from Moodle with their key, and a link they added by hand."""
    service._files_known.clear()
    sub, index = _plan(tmp_path)
    moodle = Moodle()
    sub = service.connect_moodle_key(sub, KEY, call=moodle.call, now=NOW)
    sub, _said = service.read_moodle_course(
        tmp_path, sub, index, call=moodle.call, fetch=moodle.fetch, now=NOW
    )
    sub = service.add_course_link(sub, index, {"title": "Mine", "url": "https://example.org/notes.pdf"})
    service.save_subscription(tmp_path, sub)
    moodle.calls.clear()
    moodle.fetched.clear()
    return tmp_path, sub, index, moodle


def _names(sub: service.Subscription, index: int) -> dict[str, str]:
    links = service._links(sub, service.topic_courses(sub)[index])
    return {x["title"]: x["file"] for x in service._with_files(sub, links)}


def _open(course, title: str, part: int | None = None, **more) -> dict | None:
    root, sub, index, moodle = course
    how = {"call": moodle.call, "fetch": moodle.fetch, "now": NOW, **more}
    return service.open_material(root, sub, _names(sub, index)[title], part, **how)


def test_what_is_on_moodle_opens_here_with_the_key_and_the_rest_where_it_lives(course):
    _root, sub, index, _moodle = course
    names = _names(sub, index)
    here = {"Slides: limits", "Exercises 2", "Past sheets", "A video", "Sums"}
    assert {title for title, file in names.items() if file} == here  # not the quiz, nor a link of their own
    assert len(set(names.values()) - {""}) == 5 and all(
        re.fullmatch(r"[0-9a-f]{16}|", f) for f in names.values()
    )
    # The name is the page's: a course read again, whose rows are all new, keeps the page a file was left at.
    again = service.read_moodle_course(_root, sub, index, call=_moodle.call, fetch=_moodle.fetch, now=NOW)[0]
    assert _names(again, index) == names
    assert not any(_names(service.forget_moodle_key(sub), index).values())


def test_a_file_is_handed_on_and_nothing_of_it_is_kept(course):
    root, sub, _index, moodle = course
    before = {p: p.stat().st_size for p in root.rglob("*") if p.is_file()}
    with service._store(root).connection() as db:
        texts = db.execute("SELECT count(*) FROM course_texts").fetchone()
    found = _open(course, "Slides: limits")
    assert found == {"body": PDF, "called": "week2.pdf"} and KEY not in json.dumps(found["called"])
    assert moodle.fetched == [
        f"{SITE}/webservice/pluginfile.php/9/mod_resource/content/1/week2.pdf?forcedownload=1&token={KEY}"
    ]
    assert {p: p.stat().st_size for p in root.rglob("*") if p.is_file()} == before
    with service._store(root).connection() as db:
        assert db.execute("SELECT count(*) FROM course_texts").fetchone() == texts
    # Where the course's files are is asked once for the next few minutes, then again.
    _open(course, "Exercises 2")
    assert len(moodle.calls) == 1
    _open(course, "Exercises 2", now=NOW + service.FILES_KNOWN)
    assert len(moodle.calls) == 2
    assert service.load_subscription(root, sub.token) == service.load_subscription(root, sub.token)


def test_a_folder_gives_a_choice_and_a_link_its_way(course):
    assert _open(course, "Past sheets") == {"files": ["a.pdf", "b.md"]}
    assert _open(course, "Past sheets", 1) == {"body": b"# B", "called": "b.md"}
    assert _open(course, "Past sheets", 2) is None and _open(course, "Past sheets", -1) is None
    assert _open(course, "A video") == {"to": ELSEWHERE, "host": "video.example.org"}
    assert course[3].fetched[-1].split("?")[0].endswith("b.md")  # nothing is fetched for a link


def test_what_moodle_does_not_give_is_said(course):
    root, sub, index, moodle = course
    refused = json.dumps({"error": "Invalid token - token expired", "errorcode": "invalidtoken"}).encode()
    with pytest.raises(service.InvalidInput, match="Moodle did not accept this key"):
        _open(course, "Slides: limits", fetch=lambda *_a, **_k: refused)

    def away(*_a, **_k):
        raise sources.SourceError("the link could not be read (timed out)")

    with pytest.raises(service.InvalidInput, match="could not be read"):
        _open(course, "Slides: limits", fetch=away)
    # Taken away by its teacher since: Moodle is asked again before saying so.
    moodle.contents = [{**COURSE[0], "modules": COURSE[0]["modules"][1:]}]
    moodle.calls.clear()
    with pytest.raises(service.InvalidInput, match="open it there"):
        _open(course, "Slides: limits", now=NOW + timedelta(hours=1))
    assert moodle.calls
    # Not theirs, and a course its teacher asked to keep out (D359), with nothing asked of Moodle for it.
    other = replace(sub, options={**sub.options, "materials": {}})
    name = _names(sub, index)["Slides: limits"]
    assert service.open_material(root, other, name, call=away, fetch=away, now=NOW) is None
    assert service.open_material(root, sub, "0" * 16, call=away, fetch=away, now=NOW) is None
    service.keep_course_out(root, f"{SITE}/course/view.php?id=501", NOW)
    with pytest.raises(service.MoodleKeptOut):
        service.open_material(root, sub, name, call=away, fetch=away, now=NOW)


def _web(root, moodle) -> TestClient:
    config = Config(
        store=root,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        moodle_call=moodle.call,
        fetch_file=moodle.fetch,
    )
    return TestClient(create_app(config))


def test_the_address_gives_a_pdf_as_it_is_and_any_other_file_by_its_words(course):
    root, sub, index, moodle = course
    names = _names(sub, index)
    with _web(root, moodle) as web:
        at = f"/p/{sub.token}/file/"
        pdf = web.get(at + names["Slides: limits"])
        assert pdf.content == PDF and pdf.headers["content-type"] == "application/pdf"
        assert pdf.headers["content-disposition"] == "inline; filename*=UTF-8''week2.pdf"
        assert pdf.headers["cache-control"] == "private, max-age=600"
        assert pdf.headers["x-content-type-options"] == "nosniff" and KEY not in str(pdf.headers)
        words = web.get(at + names["Exercises 2"]).json()
        assert words["called"] == "ex2.md" and not words["cut"] and "<b>Limits</b>" in words["html"]
        # What the file says is words, whatever it says.
        assert "&lt;script&gt;" in words["html"] and "<script" not in words["html"]
        kept = web.get(at + names["Exercises 2"] + "?save=1")
        assert kept.content == NASTY.encode() and kept.headers["content-disposition"].startswith(
            "attachment;"
        )
        assert web.get(at + names["Sums"]).json() == {"called": "sums.xlsx", "html": "", "cut": False}
        assert web.get(at + names["Past sheets"]).json() == {"files": ["a.pdf", "b.md"]}
        assert web.get(at + names["Past sheets"] + "?part=0").content == PDF
        assert web.get(at + names["A video"]).json()["to"] == ELSEWHERE
        assert service.usage_part("GET", f"/file/{names['Sums']}") == "file"  # counted, and no more than that
        gone = web.get(at + "f" * 16)
        assert gone.status_code == 404 and "not among your materials" in gone.json()["error"]
        assert web.get(f"/p/{'x' * 32}/file/{names['Slides: limits']}").status_code == 404
        moodle.refuse = "invalidtoken"
        service._files_known.clear()
        no = web.get(at + names["Slides: limits"])
        assert no.status_code == 409 and "did not accept this key" in no.json()["error"]
        codes = {web.get(at + "f" * 16).status_code for _ in range(130)}
        assert codes == {404, 429}


def test_a_name_with_accents_and_quotes_is_sent_whole(course, monkeypatch):
    root, sub, index, moodle = course
    called = 'Leçon 3 "limites"; fin.pdf'
    monkeypatch.setattr(service, "open_material", lambda *_a, **_k: {"body": PDF, "called": called})
    with _web(root, moodle) as web:
        said = web.get(f"/p/{sub.token}/file/{_names(sub, index)['Slides: limits']}").headers[
            "content-disposition"
        ]
    assert said.isascii() and '"' not in said and unquote(said.split("UTF-8''")[1]) == called


def test_the_pages_with_a_file_to_open_carry_the_reader_once_and_no_other_does(course):
    root, sub, index, moodle = course
    name = _names(sub, index)["Slides: limits"]
    with _web(root, moodle) as web:
        start = {"course": "Analysis 3", "goal": "45"}
        assert web.post(f"/p/{sub.token}/focus/start", data=start).status_code == 200
        pages = {
            at: web.get(f"/p/{sub.token}{at}").text
            for at in (f"/courses/{index}/materials", f"/courses/{index}", "/focus")
        }
        for at, page in pages.items():
            assert page.count('id="reader"') == page.count("/reader.js") == 1, at
            assert f'data-file="/p/{sub.token}/file/{name}"' in page, at
            # Without the script, the link leads where it did; PDF.js comes with the first file, not the page.
            link = re.search(rf'<a[^>]*data-file="/p/[^"]+/file/{name}"', page).group(0)
            assert f'href="{SITE}/mod/resource/view.php?id=30"' in link and 'target="_blank"' in link, at
            assert "pdfjs" not in page, at
        # In a session it is inside the Studio: a dialog outside that panel would shut it.
        studio = pages["/focus"].split('id="live-studio"')[1]
        assert studio.index('id="reader"') < studio.index("</dialog>") < studio.index("</main>")
        assert "none of them is kept" in pages[f"/courses/{index}/materials"]
        for at in ("", "/cards", "/settings"):
            assert "reader" not in web.get(f"/p/{sub.token}{at}").text.split("<main", 1)[-1], at
        service.update_subscription(root, sub.token, service.forget_moodle_key)
        page = web.get(f"/p/{sub.token}/courses/{index}/materials").text
        assert 'id="reader"' not in page and "data-file" not in page and "asks for your own sign-in" in page


def test_pdfjs_is_the_one_checked_with_its_licence_and_the_phone_keeps_no_file():
    folder = STATIC / "vendor" / "pdfjs"
    assert sorted(p.name for p in folder.iterdir()) == ["LICENSE", "pdf.min.js", "pdf.worker.min.js"]
    assert "Apache License" in (folder / "LICENSE").read_text(encoding="utf-8")[:200]
    for name in ("pdf.min.js", "pdf.worker.min.js"):
        text = (folder / name).read_text(encoding="utf-8")
        assert "Mozilla Foundation" in text[:400] and '"4.10.38"' in text
    sent = sum(len(gzip.compress(p.read_bytes(), 6)) for p in folder.glob("*.js"))
    assert round(sent / 1e4) * 10 == 530  # kB, as DECISIONS.md says
    reader = (STATIC / "reader.js").read_text(encoding="utf-8")
    assert "isEvalSupported: false" in reader and 'import("./vendor/pdfjs/pdf.min.js")' in reader
    kept_out = re.search(r"const UNKEPT = /(.+)/;", (STATIC / "sw.js").read_text(encoding="utf-8")).group(1)
    unkept = re.compile(kept_out.replace("\\/", "/"))
    assert unkept.search("/p/abc/file/0123456789abcdef") and not unkept.search("/p/abc/courses/0")
