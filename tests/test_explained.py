"""
A session explained to Spark at its end (DECISIONS.md D424). Who knows before studying that they will explain
it learns more by explaining it; who is asked only afterwards does not (Kobayashi, 2024).

What must hold: the promise comes before the timer, or while it runs, and without it nothing is asked; kept,
it is offered as made the next time; the end asks for a minute of the student's own words, and Spark, in one
answer, asks one question and, a tap away, says what was missing beside that week's own files; what was
written and what was said of it are in no table, and the session's aim and steps are not sent; it is one of
the day's answers of Spark; and without AI, without answers left or with a model that fails, the student's
notes say what was left out.
"""

from __future__ import annotations

import json
from datetime import timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web

from cps import ai, explaining, service
from cps.store import Store

MINE = "Zebrafish words of mine: an ideal absorbs every product, so the quotient by it is again a ring."
SAID = {
    "heard": "An ideal absorbs products, so the quotient is a ring.",
    "question": "Why does absorbing products make the quotient a ring?",
    "answer": "Because the product of two classes then does not depend on who stands for them.",
    "missing": ["The kernel of a homomorphism is always an ideal.", "Every $n\\mathbb{Z}$ is one of them."],
    "wrong": [],
}


class Listener:
    """A model that says what it is told to of an explanation."""

    model = ai.COACH_MODEL

    def __init__(self, *answers) -> None:
        self.answers, self.calls = list(answers) or [SAID], []

    def ask(self, system, prompt, schema, max_tokens):
        assert schema is explaining.SCHEMA and max_tokens == explaining.MAX_TOKENS
        self.calls.append((system, json.loads(prompt)))
        said = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if isinstance(said, Exception):
            raise said
        return ai.Answer(said, self.model, 9000, 400)


def _ended(root, *, ai_on: bool = True, promised: bool = True) -> service.Subscription:
    """A student who has just ended a session on a week of Algebra 3, promised to be explained."""
    sub, _algebra = _student(root, ai_on=ai_on)
    plan = service.PlanReport.from_dict(sub.plan)
    session = next(
        x
        for x in plan.sessions
        if x.subject == "Algebra 3" and service._session_weeks(sub, service.session_id(x))
    )
    sub = service.start_focus(
        sub, "Algebra 3", sid=service.session_id(session), goal=25, ritual=True, now=NOW
    )
    sub = service.begin_focus(sub, aim="Aim kept to myself", explain=promised, now=NOW)
    sub = service.add_focus_step(sub, "Step kept to myself")
    sub = service.keep_finished_session(root, service.finish_focus(sub, now=NOW + timedelta(minutes=25)), NOW)
    service.save_subscription(root, sub)
    return sub


# -- the promise -----------------------------------------------------------------------------------------


def test_the_promise_is_made_before_and_offered_again_while_it_is_kept(tmp_path):
    sub, _algebra = _student(tmp_path)

    def started(s):
        return service.start_focus(s, "Algebra 3", goal=45, ritual=service.ritual_on(s), now=NOW)

    sub = started(sub)
    assert service.focus_view(sub, NOW)["ritual"]["explain"] is False  # never made for them
    sub = service.begin_focus(sub, explain=True, now=NOW)
    assert service.focus_view(sub, NOW)["explain"] is True
    sub = service.finish_focus(sub, now=NOW + timedelta(minutes=45))
    assert sub.options["focus_draft"]["explain"] == "asked"
    kept = service.explaining_over(sub, True)
    assert service.focus_view(started(kept), NOW)["ritual"]["explain"] is True
    assert service.focus_view(started(service.set_ritual(kept, True)), NOW)["ritual"]["explain"] is True
    let_go = service.explaining_over(sub, False)
    assert service.focus_view(started(let_go), NOW)["ritual"]["explain"] is False
    # Promised while it runs, for who starts at once; and taken back.
    running = service.promise_to_explain(service.begin_focus(started(let_go), now=NOW), True)
    assert service.finish_focus(running, now=NOW).options["focus_draft"]["explain"] == "asked"
    back = service.promise_to_explain(running, False)
    assert service.finish_focus(back, now=NOW).options["focus_draft"]["explain"] == ""
    with pytest.raises(service.InvalidInput):
        service.promise_to_explain(let_go, True)  # no session runs
    # Three sessions started at once stop the screen before the timer (D377): a promise is no session at once.
    assert service.begin_focus(started(let_go), explain=True, now=NOW).options["ritual"]["skipped"] == 0


# -- what Spark is given, and what of its answer is shown --------------------------------------------------


def test_spark_reads_that_week_and_the_explanation_and_nothing_else(tmp_path):
    sub, spark = _ended(tmp_path), Listener()
    told = service.explained(tmp_path, sub, MINE, NOW, provider=spark)
    assert told["question"] == SAID["question"] and told["missing"] == SAID["missing"] and told["wrong"] == []
    assert told["text"] == MINE and told["files"] and not told["why"] and not told["again"]
    ((system, sent),) = spark.calls
    assert set(sent) == {"course", "session", "materials", "explanation"}
    assert sent["course"] == "Algebra 3" and sent["explanation"] == MINE
    assert [m["title"] for m in sent["materials"]] == told["files"] and all(
        m["text"] for m in sent["materials"]
    )
    assert "kept to myself" not in system + json.dumps(sent)  # the aim and the steps are theirs (D416)
    # It is one of the day's answers of Spark, under a name of its own in the owner's costs.
    assert service.coach_allowance(tmp_path, sub, NOW)["used"] == 1
    assert ai.calls_today(Store(tmp_path), sub.token, NOW, service.EXPLAIN_FEATURE) == 1


def test_only_what_can_be_read_is_shown():
    assert explaining.read(SAID)["heard"] == SAID["heard"]
    for broken in (None, "x", {}, {**SAID, "question": ""}, {**SAID, "answer": "half $x a formula"}):
        assert explaining.read(broken) is None
    many = explaining.read(
        {**SAID, "missing": ["a", "a", "b", 3, "x" * 400, "c", "d"], "wrong": "none", "heard": None}
    )
    assert many["missing"] == ["a", "b", "c"] and many["wrong"] == [] and many["heard"] == ""


# -- without an answer -------------------------------------------------------------------------------------


def test_without_ai_or_answers_left_the_notes_are_the_answer(tmp_path):
    off, spark = _ended(tmp_path, ai_on=False), Listener()
    told = service.explained(tmp_path, off, MINE, NOW, provider=spark)
    assert (told["question"], told["why"], told["again"]) == ("", "", False) and not spark.calls
    on = service.set_ai(off, True)
    for n in range(service.COACH_FREE_A_DAY):
        part = "coach" if n % 2 else service.EXPLAIN_FEATURE
        ai._record(Store(tmp_path), on.token, part, ai.Answer({}, spark.model, 1, 1), spark.model, NOW)
    told = service.explained(tmp_path, on, MINE, NOW, provider=spark)
    assert told["why"] == "Today's answers of Spark are used." and not told["again"] and not spark.calls


def test_a_model_that_fails_can_be_asked_again_and_too_few_words_are_not_sent(tmp_path):
    sub, spark = _ended(tmp_path), Listener(ai.AIError("overloaded"), {"heard": "x"}, SAID)
    for _ in range(2):
        told = service.explained(tmp_path, sub, MINE, NOW, provider=spark)
        assert told["again"] and "Try again" in told["why"] and not told["question"]
    assert service.explained(tmp_path, sub, MINE, NOW, provider=spark)["question"]
    with pytest.raises(service.InvalidInput, match="few words more"):
        service.explained(tmp_path, sub, "  ideals  ", NOW, provider=spark)
    with pytest.raises(service.InvalidInput, match="already"):
        service.explained(tmp_path, service.explaining_over(sub, True), MINE, NOW, provider=spark)
    assert len(spark.calls) == 3


# -- the pages ---------------------------------------------------------------------------------------------


def test_the_session_promises_asks_and_forgets(tmp_path, monkeypatch):
    spark = Listener()
    monkeypatch.setattr(ai, "coach_from_env", lambda: spark)
    sub, _algebra = _student(tmp_path)
    at = f"/p/{sub.token}"
    with _web(tmp_path) as web:
        web.post(f"{at}/focus/start", data={"course": "Algebra 3", "goal": "25"})
        page = unescape(web.get(f"{at}/focus").text)
        assert "At the end I explain it to Spark" in page and 'id="live-promise" hidden' in page
        web.post(f"{at}/focus/begin", data={"explain": "1"})
        assert 'id="live-promise" hidden' not in web.get(f"{at}/focus").text
        web.post(f"{at}/focus/promise", data={})
        assert 'id="live-promise" hidden' in web.get(f"{at}/focus").text
        web.post(f"{at}/focus/promise", data={"explain": "1"})
    with _web(tmp_path, NOW + timedelta(minutes=25)) as web:
        web.post(f"{at}/focus/finish")
        page = unescape(web.get(f"{at}/log").text)
        assert "Your turn: explain it to me." in page and "I know nothing of Algebra 3." in page
        short = web.post(f"{at}/log/explain", data={"text": "ideals"})
        assert short.status_code == 400 and "a few words more" in unescape(short.text)
        told = unescape(web.post(f"{at}/log/explain", data={"text": MINE}).text)
        assert (
            f"{SAID['heard']} <b>{SAID['question']}</b>" in told
            and MINE in told
            and "Your turn: explain it to me." not in told
        )
        # Its answer and what was missing are there, folded, to be thought of first.
        folded = told.split('<details class="explain-more">')[1].split("</details>")[0]
        assert SAID["answer"] in folded and SAID["missing"][0] in folded and "<math" in folded
        # Nothing of it is kept: not on the page opened again, nor in any file of the store.
        again = unescape(web.get(f"{at}/log").text)
        assert MINE not in again and SAID["question"] not in again and "explain it to me" not in again
        second = web.post(f"{at}/log/explain", data={"text": MINE}, follow_redirects=False)
        assert second.status_code == 303 and len(spark.calls) == 1
    Store(tmp_path).close() if hasattr(Store, "close") else None
    for file in tmp_path.rglob("*"):
        if file.is_file():
            held = file.read_bytes()
            assert b"Zebrafish words" not in held and b"absorbing products" not in held, file.name


def test_it_is_asked_only_of_who_promised_and_can_be_let_go(tmp_path):
    unasked = _ended(tmp_path, promised=False)
    with _web(tmp_path, NOW + timedelta(minutes=30)) as web:
        assert "explain it to me" not in web.get(f"/p/{unasked.token}/log").text
    asked = _ended(tmp_path, ai_on=False)
    with _web(tmp_path, NOW + timedelta(minutes=30)) as web:
        at = f"/p/{asked.token}"
        page = unescape(web.get(f"{at}/log").text)
        assert "explain it to me" in page and "goes to Anthropic" not in page
        web.post(f"{at}/log/explain", data={"skip": "1"})
        assert "explain it to me" not in web.get(f"{at}/log").text
    other = _ended(tmp_path, ai_on=False)
    with _web(tmp_path, NOW + timedelta(minutes=30)) as web:
        told = unescape(web.post(f"/p/{other.token}/log/explain", data={"text": MINE}).text)
        assert "Now open your notes: what did you leave out?" in told and "With AI on, I ask you" in told
