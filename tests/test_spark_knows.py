"""
What Spark knows of the student, on one page (DECISIONS.md D388), and a project prepared in the conversation
(D389). The owner: "the integrated student workspace plus a responsive AI assistant that can actually
understand its contents".

What must hold: the page shows all a message carries of the student, read from the message's own context; a
line to keep in mind is written, corrected and taken away in a tap, by the student or by Spark when asked;
nothing the student was promised is never sent gets on either; a project made in the conversation is a real
page of the Headquarters, with its steps once, and a way back.
"""

from __future__ import annotations

import re
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web
from test_spark_talk import Talker, _talk, _told

from cps import ai, service


def _load(root, sub):
    return service.load_subscription(root, sub.token)


def _busy(root):
    """A student with a project, a note on it, lines on the to-do, an answer given and a line kept."""
    sub, algebra = _student(root)

    def fill(s):
        s, page = service.add_page(s, "Biology report 20 October", now=NOW)
        s = service.change_page(s, page, {"note": "SECRET of the note"}, now=NOW)
        s = service.add_todo(s, "Call the library, Friday", now=NOW)
        s = service.answer_yours(s, "span", ["25"], NOW) if "25" in dict(_answers("span")) else s
        return service.keep_in_mind(s, "Explain with football")

    service.update_subscription(root, sub.token, fill)
    return _load(root, sub), algebra


def _answers(key):
    return [(v, w) for v, w, _does in service._YOURS[key][1]]


def _words(value) -> list[str]:
    """The student's own words in a context: every string of it but the app's names and days."""
    if isinstance(value, dict):
        skip = (
            "id",
            "start",
            "end",
            "by",
            "date",
            "page",
            "today",
            "now",
            "studies",
            "recall_now",
            "reminder",
        )
        said = {k: service.topic_words(v) if k == "topic" else v for k, v in value.items()}
        return [w for k, v in said.items() if k not in skip for w in _words(v)]
    if isinstance(value, list):
        return [w for v in value for w in _words(v)]
    return [value] if isinstance(value, str) and value else []


def test_the_page_shows_all_a_message_carries_of_the_student(tmp_path):
    """Not a list kept beside the context: what is added to one and not to the other fails here."""
    sub, _ = _busy(tmp_path)
    talker = Talker("Yes.")
    _talk(tmp_path, sub, talker, "What do I do tonight?", f"/p/{sub.token}")
    told = _told(talker)
    told.pop("materials")
    assert told["keep_in_mind"] == ["Explain with football"]
    with _web(tmp_path) as web:
        shown = " ".join(unescape(re.sub(r"<[^>]+>", " ", web.get(f"/p/{sub.token}/knows").text)).split())
        assert "SECRET" not in shown
        kept = unescape(web.get(f"/p/{sub.token}/knows").text)
    courses = told.pop("courses")
    for words in _words(told):
        assert words in shown or words in kept, words
    assert any(c in shown for c in courses)
    parts = {"today", "now", "here", "studies", "keep_in_mind", "exams", "weakest_topics", "sessions"}
    assert set(told) <= parts | {"to_do", "projects", "more_not_shown"}, "a part the page does not show"


def test_a_line_is_written_corrected_and_taken_away(tmp_path):
    sub, _ = _student(tmp_path)
    kept = lambda: service.spark_keeps(_load(tmp_path, sub))  # noqa: E731
    with _web(tmp_path) as web:
        at = f"/p/{sub.token}/knows"
        assert web.post(at, data={"line": "  Short   answers "}).is_success
        assert web.post(at, data={"line": "short answers"}).is_success  # the same, once
        assert kept() == ["Short answers"]
        web.post(at, data={"was": "Short answers", "line": "Long answers"})
        assert kept() == ["Long answers"] and "Long answers" in web.get(at).text
        web.post(at, data={"was": "Long answers", "line": ""})
        assert kept() == []
        for i in range(service.SPARK_KEEPS):
            web.post(at, data={"line": f"line {i}"})
        full = web.post(at, data={"line": "one more"})
        assert full.status_code == 400 and "take one away first" in full.text
        assert len(kept()) == service.SPARK_KEEPS and 'id="kept-new"' not in web.get(at).text
        assert web.post(at, data={"was": "line 0", "line": "x" * 500}).is_success
        assert len(kept()[0]) == service.SPARK_KEEPS_LINE


def test_spark_keeps_a_line_when_asked_and_forgets_it(tmp_path):
    sub, _ = _student(tmp_path)
    act = ai.Act("remember", {"line": "I like examples from football"})
    did, _end = _talk(tmp_path, sub, Talker(act), "Remember that I like examples from football")
    assert "football" in did["did"] and did["see"]["url"].endswith("/knows")
    assert service.spark_keeps(_load(tmp_path, sub)) == ["I like examples from football"]
    again, _end = _talk(tmp_path, _load(tmp_path, sub), Talker(act))
    assert again["undo"] is None  # there already: nothing to take back
    with _web(tmp_path) as web:
        assert web.post(did["undo"]["url"], data=did["undo"]["form"]).is_success
    assert service.spark_keeps(_load(tmp_path, sub)) == []


def test_a_project_is_made_in_the_conversation_and_taken_back(tmp_path):
    sub, _ = _student(tmp_path)
    steps = ["Choose the paper", "Write the outline", "Slides 2 h", "Rehearse aloud", "Choose the paper"]
    act = ai.Act("project", {"name": "Biology presentation", "due": "2026-10-20T16:00", "steps": steps})
    did, _end = _talk(tmp_path, sub, Talker(act), "Prepare the page of my biology presentation")
    now = _load(tmp_path, sub)
    (page,) = service._hq_pages(now)
    assert page["due"] == "2026-10-20T16:00" and page["kind"] == "presentation" and not page.get("brief")
    lines = [x["text"] for x in service._hq_lines(now, page)]
    assert len(lines) == 4 and lines[0] == "Choose the paper"  # its own steps, not the usual pieces, and once
    assert "4" in did["did"] and did["see"]["url"].endswith(page["id"])
    with _web(tmp_path) as web:
        assert "Write the outline" in web.get(did["see"]["url"]).text
        assert web.post(did["undo"]["url"], data=did["undo"]["form"]).is_success
    assert not service._hq_pages(_load(tmp_path, sub))


def test_steps_are_added_to_the_project_there_is_and_not_twice(tmp_path):
    sub, _ = _student(tmp_path)
    service.update_subscription(
        tmp_path, sub.token, lambda s: service.add_page(s, "Biology report 20 October", now=NOW)[0]
    )
    (page,) = service._hq_pages(_load(tmp_path, sub))
    texts = lambda: [x["text"] for x in service._hq_lines(_load(tmp_path, sub), page)]  # noqa: E731
    before = texts()
    given = {"name": "biology report", "due": "2026-11-01", "steps": [before[0], "Ask Zoe for the data"]}
    did, _end = _talk(tmp_path, _load(tmp_path, sub), Talker(ai.Act("project", given)), "Break it into steps")
    assert texts() == [*before, "Ask Zoe for the data"]
    (after,) = service._hq_pages(_load(tmp_path, sub))
    assert after["due"] == page["due"]  # the day is the student's, once there is one
    failed, _end = _talk(tmp_path, _load(tmp_path, sub), Talker(ai.Act("project", given)))
    assert "already" in failed["failed"] and len(texts()) == len(before) + 1
    with _web(tmp_path) as web:
        web.post(did["undo"]["url"], data=did["undo"]["form"])
    assert texts() == before


@pytest.mark.parametrize(
    "given", [{}, {"name": "", "steps": []}, {"name": "Essay", "due": "soon", "steps": "x"}]
)
def test_a_project_the_model_wrote_badly_changes_nothing(tmp_path, given):
    sub, _ = _student(tmp_path)
    failed, _end = _talk(tmp_path, sub, Talker(ai.Act("project", given)))
    assert failed["failed"] and not service._hq_pages(_load(tmp_path, sub))


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
def test_the_page_opens_for_who_has_little_and_says_when_nothing_is_sent(tmp_path, monkeypatch, lang):
    sub, _ = _student(tmp_path)
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_language(s, lang))
    monkeypatch.setattr(ai, "coach_from_env", lambda: Talker("x"))
    with _web(tmp_path) as web:
        on = web.get(f"/p/{sub.token}/knows").text
        web.post(f"/p/{sub.token}/ai", data={"on": "0"})
        off = web.get(f"/p/{sub.token}/knows").text
        assert off.count("/settings/data#ai") == on.count("/settings/data#ai") + 1
        for path in ("/settings", "/yours", ""):
            assert f"/p/{sub.token}/knows" in web.get(f"/p/{sub.token}{path}").text, path


def test_the_headquarters_open_spark_on_what_is_being_prepared(tmp_path):
    sub, _ = _student(tmp_path)
    hello = service.spark_hello(tmp_path, sub, f"/p/{sub.token}/hq", now=NOW)
    assert "preparing" in hello["words"] and "Help me prepare a presentation" in hello["chips"]
