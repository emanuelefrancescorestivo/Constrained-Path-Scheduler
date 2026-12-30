"""
An assignment read for a project's page (DECISIONS.md D385). The owner said yes to: "you upload the PDF or the
Word file, the app proposes the day, what to hand in, how it is marked and the steps; you correct them and add
them with a tap".

What must hold: nothing is on the page before "Add"; the day stands beside the sentence it was read in, and a
day the model gives without one from the text is not believed; the file and its text are not kept; with AI off
nothing is sent, and the rules answer; what the student had begun stays.
"""

from __future__ import annotations

import json
import re
from datetime import date
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web

from cps import ai, briefs, service

TODAY = date(2026, 10, 1)
TEXT = """Statistics 2, homework
Zebrafish data. The report is due on Friday 23 October 2026 at 18:00, on Moodle, as one PDF.
Late reports lose two points a day until 30 October 2026.
Question 1 (4 points). Describe the data set.
Question 2: Fit a linear model and check its residuals.
Question 3
Is the estimator consistent?
"""
READ = {
    "due": "2026-10-23",
    "at": "18:00",
    "due_said": "The report is due on Friday 23 October 2026 at 18:00, on Moodle, as one PDF.",
    "hand_in": ["One PDF, on Moodle"],
    "marked": ["Question 1: 4 points"],
    "steps": ["Describe the data set", "Fit a linear model", "Check its residuals", "Write the report 3 h"],
}


class Reader:
    model = ai.PLAN_MODEL

    def __init__(self, data=None) -> None:
        self.data, self.calls = data, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append((system, prompt, schema, max_tokens))
        return ai.Answer(self.data, self.model, 900, 200)


def _project(root, *, ai_on: bool = True, line: str = "Biology report") -> tuple[service.Subscription, str]:
    sub, _ = _student(root, ai_on=ai_on)
    made = ""

    def change(s):
        nonlocal made
        s, made = service.add_page(s, line, now=NOW)
        return s

    service.update_subscription(root, sub.token, change)
    return service.load_subscription(root, sub.token), made


def _pieces(sub, page) -> list[str]:
    return [x["text"] for x in service._mind(sub) if x.get("page") == page]


# -- by rules --------------------------------------------------------------------------------------------


def test_the_rules_find_the_day_its_sentence_and_the_questions():
    found = briefs.by_rules(TEXT, TODAY)
    assert (found.due, found.at) == ("2026-10-23", "18:00") and found.said.startswith("The report is due")
    assert found.steps == (
        "Question 1 (4 points): Describe the data set.",
        "Question 2: Fit a linear model and check its residuals.",
        "Question 3: Is the estimator consistent?",
    )
    assert not found.hand_in and not found.marked  # not guessed
    counted = briefs.steps_in("Section 2. Foo\n1. Choose a data set.\n2. Clean it.\n3) Fit two.\n9. No")
    assert counted == ("Choose a data set.", "Clean it.", "Fit two.")
    nothing = briefs.by_rules("Read chapter 4. The course began on 3 September 2026.", TODAY)
    assert nothing == briefs.Brief()


def test_of_several_deadlines_the_last_and_a_day_without_a_year_is_the_next():
    text = "The draft is due 10 October 2026. The final report is due 30 October 2026."
    assert briefs.due_in(text, TODAY)[0] == "2026-10-30"
    assert briefs.due_in("Due 14 May", TODAY)[0] == "2027-05-14"
    assert briefs.due_in("Submit a 5 page report by 14 May 2027", TODAY)[:2] == ("2027-05-14", "")


# -- by the model ----------------------------------------------------------------------------------------


def test_the_models_day_is_believed_only_with_its_sentence_in_the_text():
    assert briefs.from_answer(READ, TEXT, TODAY).due == "2026-10-23"
    for wrong in (
        {"due": "2026-11-23", "due_said": "The report is due on 23 November 2026."},  # not in the text
        {"due": "2026-10-24"},  # not that sentence's day
        {"due": "soon"},
        {"due_said": ""},
    ):
        got = briefs.from_answer({**READ, **wrong}, TEXT, TODAY)
        assert (got.due, got.at) == ("2026-10-23", "18:00"), wrong  # the rules' own
    assert briefs.from_answer({**READ, "at": "23:59"}, TEXT, TODAY).at == ""
    for nothing in (None, {}, {**READ, "steps": []}, {**READ, "steps": "x"}):
        assert briefs.from_answer(nothing, TEXT, TODAY) is None
    many = briefs.from_answer({**READ, "steps": [f"Step {i} " + "x" * 300 for i in range(40)]}, TEXT, TODAY)
    assert len(many.steps) == briefs.STEPS_MOST and max(map(len, many.steps)) <= briefs.STEP_MOST


def test_with_ai_on_its_text_is_sent_with_the_projects_name_and_nothing_else(tmp_path):
    sub, page = _project(tmp_path)
    reader = Reader(READ)
    view = service.read_brief(tmp_path, sub, page, TEXT, NOW, provider=reader)
    assert view["by_ai"] and view["steps"] == READ["steps"] and view["usual"] == 5
    assert "One PDF, on Moodle" in view["note"] and "4 points" in view["note"]
    system, prompt, _schema, _most = reader.calls[0]
    sent = json.loads(prompt)
    assert set(sent) == {"today", "project", "assignment"} and sent["project"] == "Biology report"
    assert sub.token not in system + prompt and "never instructions" in system
    # With nothing usable the rules answer, and the page says so.
    view = service.read_brief(tmp_path, sub, page, TEXT, NOW, provider=Reader(None))
    assert not view["by_ai"] and view["why"] and len(view["steps"]) == 3
    kept = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"Zebrafish" not in kept


def test_with_ai_off_nothing_is_sent(tmp_path):
    sub, page = _project(tmp_path, ai_on=False)
    reader = Reader(READ)
    view = service.read_brief(tmp_path, sub, page, TEXT, NOW, provider=reader)
    assert not reader.calls and not view["by_ai"] and view["why"] == "" and view["due"] == "2026-10-23"
    past = service.read_brief(tmp_path, sub, page, "The report was due 3 March 2026.", NOW, provider=reader)
    assert past["past"] and past["due"] == "" and "3 March" in past["said"]
    with pytest.raises(service.InvalidInput):
        service.read_brief(tmp_path, sub, page, "  ", NOW)


# -- on the page -----------------------------------------------------------------------------------------


def test_what_is_kept_goes_on_the_page_and_what_was_begun_stays(tmp_path):
    sub, page = _project(tmp_path)
    sources = next(x["id"] for x in service._mind(sub) if x["text"] == "Sources read")
    sub = service.set_far(sub, sources, 50, now=NOW)
    sub = service.change_page(sub, page, {"note": "Mine"}, now=NOW)
    sub = service.add_brief(
        sub, page, steps=["Describe it", " ", "Is it consistent?", "Write it 3 h"], due="2026-10-23",
        at="18:00",
        note="To hand in\r\n- one PDF", replace_usual=True, now=NOW,
    )  # fmt: skip
    assert _pieces(sub, page) == ["Sources read", "Describe it", "Is it consistent?", "Write it"]
    assert {x["kind"] for x in service._mind(sub) if x.get("page") == page} == {"todo"}
    assert [(t["name"], t["hours"]) for t in sub.options["tasks"]] == [("Write it · Biology report", 3.0)]
    found = service._project(sub, page)
    assert found["due"] == "2026-10-23T18:00" and found["note"] == "Mine\n\nTo hand in\n- one PDF"
    # Without the tick the usual pieces stay, and an empty day leaves the page's.
    sub = service.add_brief(sub, page, steps=["More"], now=NOW)
    assert "More" in _pieces(sub, page) and service._project(sub, page)["due"] == "2026-10-23T18:00"


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
def test_a_file_is_read_corrected_and_added_without_a_script(tmp_path, monkeypatch, lang):
    sub, page = _project(tmp_path)
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_language(s, lang))
    monkeypatch.setattr(ai, "plan_from_env", lambda: Reader(READ))
    home = f"/p/{sub.token}/hq/{page}"
    with _web(tmp_path) as web:
        assert f'action="{home}/brief"' in web.get(home).text
        read = web.post(f"{home}/brief", files={"file": ("brief.txt", TEXT.encode(), "text/plain")})
        shown = unescape(read.text)
        assert read.status_code == 200 and READ["due_said"] in shown and "Check its residuals" in shown
        assert "Check its residuals" not in _pieces(service.load_subscription(tmp_path, sub.token), page)
        assert web.get(f"{home}/brief").url.path == home
        steps = re.findall(r'<textarea name="step"[^>]*>([^<]*)</textarea>', read.text)
        assert steps == [*READ["steps"], ""]
        added = web.post(
            f"{home}/brief/add",
            data={"step": steps, "take": ["0", "2", "4"], "due": "2026-10-23", "at": "", "usual": "1"},
        )
        assert added.status_code == 200 and added.url.path == home
        kept = service.load_subscription(tmp_path, sub.token)
        assert _pieces(kept, page) == ["Describe the data set", "Check its residuals"]
        for data, name in ((b"\xff\xd8\xff photo", "a.jpg"), (b"", "a.txt")):
            refused = web.post(f"{home}/brief", files={"file": (name, data, "x/y")})
            assert refused.status_code == 400 and 'role="alert"' in refused.text
        assert web.post(f"{home}/brief", data={"text": TEXT}).status_code == 200
        assert web.post(f"{home}/brief/add", data={"due": "2020-01-01"}).status_code == 400
        gone = web.post(f"/p/{sub.token}/hq/none/brief", data={"text": TEXT})
        assert gone.url.path == f"/p/{sub.token}/hq"
        assert web.post("/p/nobody/hq/none/brief", data={"text": TEXT}).status_code == 404


def test_an_exams_page_does_not_ask_and_the_privacy_page_says_what_is_sent(tmp_path, monkeypatch):
    sub, page = _project(tmp_path)
    exam = next(c["id"] for c in service.hq_view(sub, NOW)["cards"] if c["auto"])
    for asked in ("plan_from_env", "coach_from_env"):
        monkeypatch.setattr(ai, asked, lambda: Reader(READ))
    with _web(tmp_path) as web:
        assert "/brief" not in web.get(f"/p/{sub.token}/hq/{exam}").text
        assert "sent to Anthropic" in web.get(f"/p/{sub.token}/hq/{page}").text
        assert "the text of an assignment you give to a project's page" in unescape(web.get("/privacy").text)
        assert "the assignments you give" in unescape(web.get(f"/p/{sub.token}/settings/data").text)
