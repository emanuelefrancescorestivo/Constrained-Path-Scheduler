"""
A course's room (DECISIONS.md D240): on a course's page, the questions its classmates ask,
the tutor answering first with AI on, the answers and the one that helped; who studies it
now among the people one follows; and the student's own AI a tap away.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import ai, service, social
from cps.store import Store

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # 08:00 in Paris
COURSE = "Algebra 3"


def _student(where: Path, handle: str, university: str = "Université Lyon 1", ai_on: bool = False):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(COURSE, None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.set_ai(service.finish_first_run(sub), ai_on)
    service.save_subscription(where, sub)
    if handle:
        social.set_profile(
            Store(where), sub.token, handle=handle, university=university, programme="Maths", old_enough=True
        )
    return service.load_subscription(where, sub.token)


class Tutor:
    """A provider that answers as the coach's tutor (D238), and counts its calls."""

    def __init__(self, kind="tutor"):
        self.model, self.kind, self.calls = ai.DEFAULT_MODEL, kind, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append(json.loads(prompt))
        return ai.fake_answer(
            {
                "kind": self.kind,
                "answer": "Dividing by the square root of the dimension keeps the scores' spread near one.",
                "tips": [],
                "points": [
                    "Scores grow with the dimension.",
                    "Softmax saturates.",
                    "The root rescales them.",
                ],
                "check": [{"question": "What happens without it?", "answer": "Softmax saturates."}],
                "sources": ["L10 - Attention"],
                "question": "Which step is least clear?",
            },
            self.model,
        )


def test_a_question_reaches_the_course_s_classmates_with_the_tutor_s_first_answer(tmp_path):
    ada = _student(tmp_path, "ada_x", ai_on=True)
    bo = _student(tmp_path, "bob")
    far = _student(tmp_path, "far", university="Sapienza")
    model = Tutor()
    post = service.ask_question(
        tmp_path,
        ada,
        {"course": COURSE, "lecture": "L10", "question": "Why divide by the root of d_k?"},
        now=NOW,
        provider=model,
    )
    assert post.kind == "question" and post.visibility == "everyone"
    assert post.data["tutor"]["points"][0] == "Scores grow with the dimension."
    assert "L10" in model.calls[0]["question"] and COURSE in model.calls[0]["question"]
    # The course's name as another student wrote it, in another case; their university's first.
    theirs = service.ask_question(
        tmp_path,
        far,
        {"course": "algebra  3", "question": "Is rank-nullity on the exam?"},
        now=NOW + timedelta(1),
    )
    room = service.course_room(tmp_path, bo, COURSE, NOW)
    assert [q["id"] for q in room["questions"]] == [post.id, theirs.id]
    first = room["questions"][0]
    assert first["lecture"] == "L10" and first["tutor"] and first["answers"] == 0 and not first["helped"]
    assert room["can_ask"] and room["elsewhere"]["links"]
    # Answered by a classmate, marked as helping by the asker alone.
    answer = social.add_comment(
        Store(tmp_path), bo.token, post, "It keeps the softmax away from its flat ends."
    )
    with pytest.raises(social.SocialError):
        social.accept_fix(Store(tmp_path), bo.token, answer.id)
    assert social.accept_fix(Store(tmp_path), ada.token, answer.id)
    seen = service.course_room(tmp_path, bo, COURSE, NOW)["questions"][0]
    assert seen["answers"] == 1 and seen["helped"]
    page = service.post_view(tmp_path, ada, post.id, NOW)
    assert page["course_index"] == 0 and page["comments"][0]["accepted"]
    assert page["comments"][0]["can_accept"]
    # A question lives on its course's page, not among its asker's activities.
    weeks = service.activities_view(tmp_path, ada, NOW)["weeks"]
    assert all(p["kind"] != "question" for w in weeks for p in w["posts"])


def test_the_tutor_answers_only_with_ai_on_and_never_a_declined_answer(tmp_path):
    off = _student(tmp_path, "ada_x")
    model = Tutor()
    post = service.ask_question(
        tmp_path, off, {"course": COURSE, "question": "What is a basis?"}, now=NOW, provider=model
    )
    assert model.calls == [] and "tutor" not in post.data
    on = service.set_ai(off, True)
    declined = service.ask_question(
        tmp_path,
        on,
        {"course": COURSE, "question": "Do my graded homework 3"},
        now=NOW,
        provider=Tutor("declined"),
    )
    assert "tutor" not in declined.data


def test_what_is_refused_costs_nothing(tmp_path):
    nobody = _student(tmp_path, "", ai_on=True)
    with pytest.raises(service.InvalidInput, match="choose a handle"):
        service.ask_question(tmp_path, nobody, {"course": COURSE, "question": "Why?"}, now=NOW)
    ada = service.set_ai(_student(tmp_path, "ada_x"), True)
    model = Tutor()
    for form in (
        {"course": COURSE, "question": ""},
        {"course": COURSE, "question": "x" * 601},
        {"question": "Why so?"},
    ):
        with pytest.raises(service.InvalidInput):
            service.ask_question(tmp_path, ada, form, now=NOW, provider=model)
    assert model.calls == []  # checked before the tutor is asked


def test_followers_only_and_blocks_keep_a_question_from_others(tmp_path):
    ada, bo, cy = _student(tmp_path, "ada_x"), _student(tmp_path, "bob"), _student(tmp_path, "cyd")
    where = Store(tmp_path)
    social.ask_to_follow(where, bo.token, ada.token)
    social.answer_request(where, ada.token, bo.token, True)
    mine = service.ask_question(
        tmp_path,
        ada,
        {"course": COURSE, "question": "Who has the week 3 notes?", "visibility": "followers"},
        now=NOW,
    )
    assert mine.visibility == "followers"
    assert [q["id"] for q in service.course_room(tmp_path, bo, COURSE, NOW)["questions"]] == [mine.id]
    assert service.course_room(tmp_path, cy, COURSE, NOW)["questions"] == []
    social.block(where, ada.token, bo.token)
    assert service.course_room(tmp_path, bo, COURSE, NOW)["questions"] == []


def test_the_room_says_who_follows_is_studying_the_course_now(tmp_path):
    ada, bo = _student(tmp_path, "ada_x"), _student(tmp_path, "bob")
    where = Store(tmp_path)
    social.ask_to_follow(where, bo.token, ada.token)
    social.answer_request(where, ada.token, bo.token, True)
    social.set_studying_now(where, ada.token, True)
    social.mark_present(where, ada.token, "algebra 3", NOW - timedelta(minutes=20), NOW + timedelta(hours=1))
    studying = service.course_room(tmp_path, bo, COURSE, NOW)["studying"]
    assert [(s["person"]["handle"], s["minutes"]) for s in studying] == [("ada_x", 20)]


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def test_the_course_page_is_the_room_and_a_question_opens_its_own_page(web, tmp_path):
    ada, bo = _student(tmp_path, "ada_x"), _student(tmp_path, "bob")
    page = unescape(web.get(f"/p/{ada.token}/courses/0").text)
    assert 'href="#classmates"' in page and "Ask your classmates" in page and "Ask your own AI" in page
    asked = web.post(
        f"/p/{ada.token}/courses/0/ask",
        data={"question": "Why is the kernel a subspace?", "lecture": "Lecture 2"},
        follow_redirects=False,
    )
    assert asked.status_code == 303 and "/post/" in asked.headers["location"]
    shown = unescape(web.get(asked.headers["location"]).text)
    assert "Asked. Your classmates of this course see it" in shown and "Algebra 3 · Lecture 2" in shown
    assert f"/p/{ada.token}/courses/0#classmates" in shown and "Send the answer" in shown
    theirs = unescape(web.get(f"/p/{bo.token}/courses/0").text)
    assert "Why is the kernel a subspace?" in theirs and "@ada_x" in theirs
    explore = unescape(web.get(f"/p/{bo.token}/community?tab=explore&kind=question").text)
    assert "Why is the kernel a subspace?" in explore
    empty = web.post(f"/p/{ada.token}/courses/0/ask", data={"question": ""})
    assert empty.status_code == 400 and "Ask your classmates" in unescape(empty.text)
