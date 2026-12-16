"""
A document of a course uploaded on its page (DECISIONS.md D256): its text kept with the course's files
for cards and the tutor, a program's topics put on the course's weeks, the file itself never kept.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import service

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)
PROGRAM = (
    b"Ethics and Philosophy of AI\n\nContents\n"
    b"Week 1: What is an argument\nWeek 2: Consequentialism\nWeek 3: Deontology\n"
    b"Week 4: Fairness in machine learning\nWeek 5: Privacy and surveillance\n"
)


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def _plan(tmp_path):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    return sub


def test_a_program_uploaded_on_a_course_page_goes_on_its_weeks_and_stays_with_its_files(web, tmp_path):
    sub = _plan(tmp_path)
    token = sub.token
    course = "Ethics & Philosophy of AI"
    index = service.topic_courses(sub).index(course)
    page = unescape(web.get(f"/p/{token}/courses/{index}").text)
    assert 'id="document"' in page and 'name="document"' in page and 'enctype="multipart/form-data"' in page

    sent = web.post(
        f"/p/{token}/courses/{index}/document",
        files={"document": ("syllabus.txt", PROGRAM, "text/plain")},
        follow_redirects=False,
    )
    assert sent.status_code == 303 and sent.headers["location"].endswith("?saved=document_topics#material")
    stored = service.load_subscription(tmp_path, token)
    topics = stored.options["topics"][service.course_key(course)]
    assert topics["source"] == "document"
    assert [i["title"] for i in topics["items"]][:2] == ["What is an argument", "Consequentialism"]
    [doc] = service.course_documents(tmp_path, stored, course)
    assert doc["title"] == "syllabus.txt"
    # Its text is among the course's files: the cards are made from it and the tutor reads it.
    assert any("Deontology" in f["text"] for f in service.course_texts(tmp_path, stored, course))
    # Reading the course from Moodle again replaces the files read from Moodle, not the document.
    service._keep_texts(tmp_path, token, service.course_key(course), [], [], NOW)
    assert [d["title"] for d in service.course_documents(tmp_path, stored, course)] == ["syllabus.txt"]
    page = unescape(web.get(f"/p/{token}/courses/{index}?saved=document_topics").text)
    assert "syllabus.txt" in page and "its program is on your weeks" in page

    # Notes that are not a program: kept for the cards, the topics left as they are.
    notes = b"Utilitarianism judges an act by its outcomes. Kant judges it by its maxim."
    kept = web.post(
        f"/p/{token}/courses/{index}/document",
        files={"document": ("notes.txt", notes, "text/plain")},
        follow_redirects=False,
    )
    assert kept.headers["location"].endswith("?saved=document#material")
    again = service.load_subscription(tmp_path, token)
    assert again.options["topics"] == stored.options["topics"]

    # A file the app cannot read says so, on the course's page.
    refused = web.post(
        f"/p/{token}/courses/{index}/document",
        files={"document": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64)},
    )
    assert refused.status_code == 400 and "Photos of notes are not read yet" in unescape(refused.text)

    removed = web.post(f"/p/{token}/courses/{index}/document/{doc['id']}/delete", follow_redirects=False)
    assert removed.headers["location"].endswith("?saved=document_off#material")
    assert [d["title"] for d in service.course_documents(tmp_path, stored, course)] == ["notes.txt"]
