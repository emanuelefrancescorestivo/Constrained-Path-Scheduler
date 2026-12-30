"""
A conversation with Spark (DECISIONS.md D374). The owner: "it should feel more dynamic and alive like a real
chatbot and also it answers with our rules but i want to embed an llm here".

What must hold: an answer reaches the page as it is written, drawn, a formula or a bold word only once it is
whole; Spark is told the page the student is on, the lecture's own text, the exams and the coming sessions,
and nothing else of theirs; what it asks the app to do is done with a way back, or refused in the plan's
words, or offered to a tap; nothing of the conversation is kept; every answer counts, a broken one too; and
with AI off, the day's answers used or the model down, the tips answer and the page says why.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web

from cps import ai, service, sparktalk
from cps.store import Store

ME = "How do I prove it? My friend Zoe says by induction."


class Talker:
    """A model that says and does what it is told to."""

    model = ai.COACH_MODEL

    def __init__(self, *pieces, breaks: bool = False) -> None:
        self.pieces, self.breaks, self.calls = pieces, breaks, []

    def talk(self, system, messages, tools, max_tokens):
        self.calls.append((system, messages, tools, max_tokens))
        yield from self.pieces
        if self.breaks:
            raise ai.AIError("overloaded")
        yield ai.Answer({}, self.model, 9000, 200)


def _me(text: str = ME) -> list[dict]:
    return [{"who": "me", "text": text}]


def _talk(root, sub, talker, text: str = ME, path: str = "", query=None, now=NOW) -> list[dict]:
    return list(service.spark_talk(root, sub.token, _me(text), path, query or {}, now=now, provider=talker))


def _told(talker) -> dict:
    last = talker.calls[-1][1][-1]["content"]
    return json.loads(re.search(r"<context>\n(.*)\n</context>", last, re.S).group(1))


# -- its words and acts, checked -------------------------------------------------------------------------


def test_the_conversation_is_taken_in_its_shape_and_no_other():
    said = [
        {"who": "spark", "text": "Hello"},
        {"who": "someone", "text": "x"},
        "words",
        {"who": "me", "text": "  y " * 2000},
    ]
    turns = sparktalk.turns(said)
    assert [t["who"] for t in turns] == ["spark", "me"] and len(turns[-1]["text"]) == sparktalk.SAY_MOST
    for nothing in (None, "x", [], [{"who": "spark", "text": "Hello"}], [{"who": "me", "text": "  "}]):
        assert sparktalk.turns(nothing) == []
    # What is sent starts with the student, holds the last messages, and has the context before the last.
    long = [{"who": "me" if i % 2 == 0 else "spark", "text": f"n{i}"} for i in range(41)]
    sent = sparktalk.messages(long, {"today": "x"})
    assert sent[0]["role"] == "user" and len(sent) <= sparktalk.TURNS_MOST
    assert sent[-1]["content"].startswith("<context>") and sent[-1]["content"].endswith("n40")
    assert not any("<context>" in m["content"] for m in sent[:-1])


def test_a_question_is_asked_only_when_it_can_be_answered():
    good = {"question": "What is an ideal?", "right": "A", "wrong": ["B", "a", "C", "B", "D"], "why": "So."}
    bad = [
        "x",
        {},
        {**good, "right": ""},
        {**good, "wrong": ["A", "b"]},
        {**good, "wrong": "BCD"},
        {**good, "question": "?"},
    ]
    asked = sparktalk.quiz({"questions": [good, *bad]})
    assert len(asked) == 1 and sorted(asked[0]["options"]) == ["A", "B", "C", "D"]
    assert asked[0]["options"][asked[0]["right"]] == "A"
    many = [{**good, "question": f"What is ideal {i}?"} for i in range(30)]
    asked = sparktalk.quiz({"questions": many})
    assert len(asked) == sparktalk.QUIZ_MOST and len({q["right"] for q in asked}) > 1  # not always the first
    assert sparktalk.quiz({}) == [] and sparktalk.cards({"cards": ["x", {"front": "a"}]}) == []
    cards = [{"front": "a", "back": "b"}] * 2 + [{"front": f"{i}", "back": "b"} for i in range(20)]
    assert len(sparktalk.cards({"cards": cards})) == sparktalk.CARDS_MOST


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        ("The sum $\\sum_{i", "The sum "),
        ("The sum $x$ is **ver", "The sum $x$ is "),
        ("Test yourself. [[self-te", "Test yourself. "),
        ("Test yourself. [", "Test yourself. "),
        ("Run\n```python\nprice = $5", "Run\n```python\nprice = $5"),
        ("All of $x$ and **y** [[self-test]]", "All of $x$ and **y** [[self-test]]"),
    ],
)
def test_what_has_begun_and_not_ended_waits(written, shown):
    assert sparktalk.settled(written) == shown


def test_an_answer_in_paragraphs_lists_and_programs():
    text = "## First\none line\nand more\n\nThen:\n- a\n  still a\n- b\n\n1. x\n2) y\n"
    text += "```python\n- not a list\n\n$5\n```\nEnd."
    assert sparktalk.blocks(text) == [
        {"kind": "p", "text": "First\none line\nand more", "closed": True},
        {"kind": "p", "text": "Then:"},
        {"kind": "ul", "items": ["a still a", "b"]},
        {"kind": "ol", "items": ["x", "y"]},
        {"kind": "code", "text": "- not a list\n\n$5"},
        {"kind": "p", "text": "End."},
    ]


# -- what it is told -------------------------------------------------------------------------------------


def test_spark_is_told_the_page_the_lecture_and_the_plan_and_nothing_else(tmp_path):
    sub, algebra = _student(tmp_path)
    talker = Talker("By the definition.")
    events = _talk(tmp_path, sub, talker, path=f"/p/{sub.token}/courses/{algebra}")
    assert events == [{"say": "By the definition."}, {"end": {"left": 29, "why": "", "ai": True}}]
    system, messages, tools, _most = talker.calls[0]
    assert {t["name"] for t in tools} == {
        "quiz",
        "flashcards",
        "move_session",
        "add_todo",
        "open_page",
    }
    told = _told(talker)
    assert set(told) == {
        "today", "now", "here", "courses", "exams", "weakest_topics", "sessions", "materials",
    }  # fmt: skip
    assert told["here"]["page"] == "courses" and told["here"]["course"] == "Algebra 3"
    assert told["materials"] and all(m["course"] == "Algebra 3" and m["text"] for m in told["materials"])
    assert sum(len(m["text"]) for m in told["materials"]) <= service.SPARK_MATERIALS
    assert told["sessions"] and set(told["sessions"][0]) == {"id", "what", "topics", "start", "end"}
    for absent in (sub.token, "Salle", "Amphi", "Gym"):  # the plan's address, rooms, a personal event
        assert absent not in system + messages[-1]["content"]
    assert ME not in system  # the part kept between calls is the same for everybody
    other, _ = _student(tmp_path)
    _talk(tmp_path, other, talker, "Something else")
    assert talker.calls[1][0] == system


def test_nothing_of_the_conversation_is_kept_on_the_server(tmp_path):
    sub, _ = _student(tmp_path)
    _talk(tmp_path, sub, Talker("Zebra crossing.", breaks=True))
    kept = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"Zoe" not in kept and b"Zebra" not in kept


# -- what it does ----------------------------------------------------------------------------------------


def test_a_session_is_moved_when_asked_and_moved_back(tmp_path):
    sub, _ = _student(tmp_path)
    look = Talker("x")
    _talk(tmp_path, sub, look)
    first = _told(look)["sessions"][0]
    names = dict(service._spark_sessions(sub, NOW))
    sid, before = service.session_id(names[first["id"]]), names[first["id"]].start
    to = f"{NOW + timedelta(days=1):%Y-%m-%d}T21:00"
    act = ai.Act("move_session", {"session": first["id"], "to": to})
    events = _talk(tmp_path, sub, Talker("Moving it.", ai.Act("move_session"), act), "Move it to 21:00")
    assert [next(iter(e)) for e in events] == ["say", "begun", "did", "end"]
    did = events[2]
    moved = service.load_subscription(tmp_path, sub.token)
    assert service.find_session(moved, sid) is None or service.find_session(moved, sid).start != before
    with _web(tmp_path) as web:
        assert "21:00" in did["did"] and web.post(did["undo"]["url"], json=did["undo"]["json"]).is_success
    back = service.load_subscription(tmp_path, sub.token)
    assert service.find_session(back, sid).start == before


def test_what_the_plan_refuses_is_said_in_its_words(tmp_path):
    sub, _ = _student(tmp_path)
    for given in (
        {"session": "s1", "to": "2025-01-01T10:00"},  # in the past
        {"session": "s1", "to": "tomorrow"},
        {"session": "s999", "to": "2026-10-02T21:00"},
        {},
    ):
        events = _talk(tmp_path, sub, Talker(ai.Act("move_session", given)))
        assert events[0]["failed"][0].isupper(), given
    after = service.load_subscription(tmp_path, sub.token)
    assert after.plan["sessions"] == sub.plan["sessions"]
    # An act nobody knows, or with nothing in it, does nothing; the tips answer.
    empty = Talker(ai.Act("delete_plan", {}), ai.Act("quiz", {}), ai.Act("open_page", {"page": "admin"}))
    assert [next(iter(e)) for e in _talk(tmp_path, sub, empty)] == ["tips", "end"]


def test_a_line_on_the_to_do_with_its_undo_and_the_pages_it_opens(tmp_path):
    sub, algebra = _student(tmp_path)
    acts = (
        ai.Act("add_todo", {"line": "Read the PDF, Friday"}),
        ai.Act("open_page", {"page": "games", "course": "algebra 3"}),
        ai.Act("open_page", {"page": "course", "course": "Algebra 3"}),
    )
    did, games, course, _end = _talk(tmp_path, sub, Talker(*acts))
    lines = lambda: [x["text"] for x in service._mind(service.load_subscription(tmp_path, sub.token))]  # noqa: E731
    assert any("Read the PDF" in x for x in lines())
    assert course["open"]["url"] == f"/p/{sub.token}/courses/{algebra}"
    with _web(tmp_path) as web:
        assert web.get(games["open"]["url"]).status_code == 200
        assert web.post(did["undo"]["url"], data=did["undo"]["form"]).is_success
    assert not any("Read the PDF" in x for x in lines())


# -- the page --------------------------------------------------------------------------------------------


def _events(answer) -> list[dict]:
    assert answer.headers["content-type"].startswith("text/event-stream")
    assert "no-store" in answer.headers["cache-control"]
    return [json.loads(x.removeprefix("data: ")) for x in answer.text.split("\n\n") if x]


def test_the_answer_reaches_the_page_drawn_in_the_students_language(tmp_path, monkeypatch):
    sub, _ = _student(tmp_path)
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_language(s, "it"))
    question = {
        "question": "What is $x^2$?",
        "right": "A <b>",
        "wrong": ["B", "C", "D"],
        "why": "So **it** is.",
    }
    talker = Talker(
        "Look: <img src=x> **", "bold** and $x", "^2$. Test yourself [[self-test]] [[made-up]] \x027\x03",
        ai.Act("quiz"), ai.Act("quiz", {"questions": [question]}),
        ai.Act("flashcards", {"course": "Algebra 3", "cards": [{"front": "f $y$", "back": "b"}]}),
    )  # fmt: skip
    monkeypatch.setattr(ai, "coach_from_env", lambda: talker)
    with _web(tmp_path) as web:
        got = _events(web.post(f"/p/{sub.token}/spark/talk", json={"turns": _me(), "at": "/p/x/today"}))
        last = [e for e in got if e["kind"] == "text"][-1]
        html = last["html"][0]
        assert "<img" not in html and "&lt;img" in html and "<b>bold</b>" in html and "<math" in html
        assert 'class="chat-tip"' in html and "made-up" not in html and "[[self-test]]" in last["text"]
        assert next(e for e in got if e["kind"] == "begun")["words"] == service_it("Writing the questions…")
        quiz = next(e for e in got if e["kind"] == "quiz")["questions"][0]
        assert quiz["options"][quiz["right"]] == "A &lt;b&gt;" and "<b>it</b>" in quiz["why"]
        cards = next(e for e in got if e["kind"] == "cards")
        assert cards["cards"][0]["plain_front"] == "f $y$" and got[-1]["kind"] == "end"
        # The cards go in the deck with a tap, once.
        added = web.post(
            f"/p/{sub.token}/spark/cards", json={"course": cards["course"], "cards": [["f $y$", "b"]]}
        )
        assert added.is_success and "Algebra 3" in added.json()["words"]
        with Store(tmp_path).connection() as db:
            assert db.execute("SELECT COUNT(*) FROM cards WHERE token = ?", (sub.token,)).fetchone()[0] == 1
        assert (
            "f " in web.get(f"/p/{sub.token}/cards/deck").text or web.get(f"/p/{sub.token}/cards").is_success
        )
        for wrong in ({}, {"turns": []}, {"turns": [{"who": "spark", "text": "x"}]}, []):
            assert web.post(f"/p/{sub.token}/spark/talk", json=wrong).status_code == 400
        assert web.post(f"/p/{sub.token}/spark/cards", json={"cards": "x"}).status_code == 400
        assert web.post("/p/nobody/spark/talk", json={"turns": _me()}).status_code == 404


def service_it(words: str) -> str:
    with service.use("it"):
        return service.translate(words)


def test_how_spark_opens_depends_on_the_page_and_asks_no_model(tmp_path, monkeypatch):
    sub, algebra = _student(tmp_path)
    talker = Talker("x")
    monkeypatch.setattr(ai, "coach_from_env", lambda: talker)
    with _web(tmp_path) as web:
        hello = lambda at: web.get(f"/p/{sub.token}/spark/hello", params={"at": at}).json()  # noqa: E731
        today, course = hello(f"/p/{sub.token}"), hello(f"/p/{sub.token}/courses/{algebra}")
        assert today["words"] != course["words"] and "Algebra 3" in course["words"]
        assert today["ai"] == "on" and today["left"] == service.COACH_FREE_A_DAY and len(course["chips"]) == 4
        assert 'id="spark-help"' in web.get(f"/p/{sub.token}").text
    assert not talker.calls
    monkeypatch.setattr(ai, "coach_from_env", lambda: None)
    assert service.spark_hello(tmp_path, sub, now=NOW)["ai"] == "none"


def test_spark_speaks_first_only_when_an_exam_is_days_away(tmp_path):
    sub, _ = _student(tmp_path)
    assert service.spark_near(sub, NOW) is None
    exams = {x["name"]: x["exam"] for x in sub.plan["subjects"] if x.get("exam")}
    course, exam = min(exams.items(), key=lambda x: x[1])
    at = datetime.fromisoformat(exam)
    near = service.spark_near(sub, at - timedelta(days=2))
    assert near["course"] == course and near["days"] == 2 and course in near["ask"]
    assert service.spark_near(sub, at - timedelta(days=service.SPARK_SAYS_EXAM_DAYS + 1)) is None


# -- when it cannot answer -------------------------------------------------------------------------------


def test_ai_off_used_up_or_down_the_tips_answer_and_the_page_says_why(tmp_path):
    off, _ = _student(tmp_path, ai_on=False)
    talker = Talker("x")
    ask = "I keep rereading my notes but I forget everything"
    tips, end = _talk(tmp_path, off, talker, ask)
    assert tips["tips"][0]["key"] == "self-test" and end["end"]["why"] == "" and not talker.calls
    on, _ = _student(tmp_path)
    down = _talk(tmp_path, on, Talker(breaks=True), ask)
    assert down[0]["tips"] and "Try again" in down[-1]["end"]["why"]
    # A broken answer keeps what was said, and counts.
    half = _talk(tmp_path, on, Talker("Half of", breaks=True), ask)
    assert half[0] == {"say": "Half of"} and half[-1]["end"]["ai"]
    store = Store(tmp_path)
    assert ai.calls_today(store, on.token, NOW, "coach") == 2
    for _ in range(service.COACH_FREE_A_DAY - 2):
        _talk(tmp_path, on, talker, ask)
    called = len(talker.calls)
    used = _talk(tmp_path, on, talker, ask)
    assert used[0]["tips"] and "until midnight" in used[-1]["end"]["why"] and len(talker.calls) == called


def test_a_student_who_leaves_in_the_middle_is_counted_for_what_was_written(tmp_path):
    sub, _ = _student(tmp_path)
    answer = service.spark_talk(tmp_path, sub.token, _me(), now=NOW, provider=Talker("word " * 60, "more"))
    next(answer)
    answer.close()
    with Store(tmp_path).connection() as db:
        rows = db.execute("SELECT feature, input_tokens, output_tokens FROM ai_usage").fetchall()
    assert [r[0] for r in rows] == ["coach"] and rows[0][1] > 1000 and rows[0][2] == 100


# -- the model's own stream, through the official SDK ----------------------------------------------------


def _said(*events: tuple[str, dict]) -> bytes:
    return "".join(f"event: {k}\ndata: {json.dumps({'type': k, **v})}\n\n" for k, v in events).encode()


def _stream(stop: str) -> bytes:
    usage = {"input_tokens": 10, "cache_read_input_tokens": 900, "output_tokens": 1}
    message = {
        "id": "m", "type": "message", "role": "assistant", "model": ai.COACH_MODEL, "content": [],
        "stop_reason": None, "stop_sequence": None, "usage": usage,
    }  # fmt: skip
    tool = {"type": "tool_use", "id": "t", "name": "add_todo", "input": {}}
    delta = lambda i, d: ("content_block_delta", {"index": i, "delta": d})  # noqa: E731
    return _said(
        ("message_start", {"message": message}),
        ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}),
        delta(0, {"type": "text_delta", "text": "On "}),
        delta(0, {"type": "text_delta", "text": "it."}),
        ("content_block_stop", {"index": 0}),
        ("content_block_start", {"index": 1, "content_block": tool}),
        delta(1, {"type": "input_json_delta", "partial_json": '{"line": "Re'}),
        delta(1, {"type": "input_json_delta", "partial_json": 'ad"}'}),
        ("content_block_stop", {"index": 1}),
        (
            "message_delta",
            {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 42}},
        ),
        ("message_stop", {}),
    )


@pytest.mark.parametrize(("stop", "done"), [("tool_use", True), ("max_tokens", False), ("refusal", False)])
def test_the_sdks_stream_is_read_word_by_word_and_a_cut_answer_does_nothing(stop, done):
    anthropic = pytest.importorskip("anthropic")
    import httpx2 as httpx  # what the SDK itself uses

    asked = []

    def server(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=_stream(stop))

    provider = ai.AnthropicProvider("sk-test", ai.COACH_MODEL)
    provider._client = anthropic.Anthropic(
        api_key="sk-test", http_client=httpx.Client(transport=httpx.MockTransport(server))
    )
    got = list(provider.talk("rules", [{"role": "user", "content": "x"}], sparktalk.TOOLS, 100))
    act = [ai.Act("add_todo", {"line": "Read"})] if done else []
    assert got[:-1] == ["On ", "it.", ai.Act("add_todo"), *act]
    assert got[-1] == ai.Answer({}, ai.COACH_MODEL, 910, 42)
    sent = asked[0]
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"} and sent["stream"] is True
    assert sent["output_config"] == {"effort": "low"} and "tool_choice" not in sent
