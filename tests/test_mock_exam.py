"""A mock exam with open questions (DECISIONS.md D387). The owner: "yes, but the costs must be contained,
find a way to embed a free model in the app".

What must hold: a lecture's questions are written once for the whole class, a few lectures a paper; looking
at the answers costs nothing unless Claude is asked, and then one call a paper, a few a day; no answer is
kept; the ticks are the student's; the same question does not come back while there are others; and the
browser's own model is offered only where there is one.
"""

from __future__ import annotations

import json
import random
import re
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web

from cps import ai, mockexam, service
from cps.store import Store

ANSWER = "Zebrafish answer: the kernel of a homomorphism is an ideal, because it absorbs products."


def _question(n: int, minutes: int = 10) -> dict:
    return {
        "question": f"Question number {n}: why is the kernel of a ring homomorphism more than a subring?",
        "minutes": minutes,
        "points": [
            {"point": "It is closed under multiplication by any element", "words": ["absorbs", "products"]},
            {"point": "So it is an ideal", "words": ["ideal"]},
            {"point": "The quotient is isomorphic to the image", "words": ["quotient", "image"]},
        ],
        "answer": "It absorbs products by any element, so it is an ideal, and the quotient is the image.",
    }


class Writer:
    """A model that writes three new questions each time, and looks at answers."""

    model = ai.SPARE_MODEL

    def __init__(self) -> None:
        self.written, self.checks = 0, []

    def ask(self, system, prompt, schema, max_tokens):
        if schema is mockexam.CHECK_SCHEMA:
            self.checks.append(json.loads(prompt))
            said = [
                {"id": a["id"], "points": [True] * len(a["points"]), "wrong": "", "next": "Say the image."}
                for a in self.checks[-1]
            ]
            return ai.Answer({"answers": said}, self.model, 900, 200)
        self.written += 1
        made = [_question(10 * self.written + i) for i in range(3)]
        return ai.Answer({"questions": made}, self.model, 9000, 900)


def _mocks(root, sub, writer, minutes=20, course="Algebra 3"):
    return service.make_mock(root, sub, course, minutes, NOW, provider=writer)


# -- the questions ---------------------------------------------------------------------------------------


def test_only_questions_that_can_be_asked_are_kept():
    good = _question(1)
    bad = [
        "x",
        {**good, "question": "Why?"},
        {**good, "question": "Explain what the slides say about ideals and their quotients."},
        {**good, "points": good["points"][:1]},
        {**good, "answer": "half $a formula"},
        {**good, "points": "none"},
    ]
    kept = mockexam.read({"questions": [good, *bad, good]})
    assert [q["question"] for q in kept] == [good["question"]] and kept[0]["minutes"] == 10
    assert mockexam.read({"questions": [{**good, "minutes": 500}]})[0]["minutes"] == 20
    assert mockexam.read(None) is None and mockexam.read({"questions": []}) == []
    many = {"questions": [_question(i) for i in range(20)]}
    assert len(mockexam.read(many)) == mockexam.QUESTIONS
    assert len(mockexam.read(many, paper=True)) == 2 * mockexam.QUESTIONS


def test_a_paper_fits_its_time_spreads_over_the_lectures_and_asks_what_is_new():
    made = mockexam.read({"questions": [_question(i) for i in range(4)]})
    other = mockexam.read({"questions": [_question(i) for i in range(10, 14)]})
    sources = [
        {"key": k, "id": k, "label": k, "week": "", "made": m}
        for k, m in (("a", made), ("b", other), ("c", None))
    ]
    paper = mockexam.chosen(sources, 45, (), random.Random(1))
    assert len(paper) == 4 and [q["label"] for q in paper] == ["a", "a", "b", "b"]
    seen = {q["id"] for q in paper}
    again = mockexam.chosen(sources, 20, seen, random.Random(2))
    assert len(again) == 2 and not seen & {q["id"] for q in again}
    assert mockexam.chosen([], 20, (), random.Random(1)) == []


@pytest.mark.parametrize(
    ("answer", "ticks"),
    [
        (ANSWER, [True, True, False]),
        ("È un ideale: assorbe i prodotti. Il quoziente è l'immagine.", [True, True, True]),
        ("I do not know.", [False, False, False]),
        ("", [False, False, False]),
    ],
)
def test_the_points_whose_words_are_there_are_proposed_for_free(answer, ticks):
    question = mockexam.read({"questions": [_question(1)]})[0]
    question["points"][0]["words"] = ["absorbs", "assorbe"]
    question["points"][2]["words"] = ["quotient", "quoziente"]
    assert mockexam.there(question, answer) == ticks


# -- what it costs ---------------------------------------------------------------------------------------


def test_a_lecture_is_written_once_for_the_class(tmp_path):
    sub, _ = _student(tmp_path)
    mate, _ = _student(tmp_path)
    writer = Writer()
    paper = _mocks(tmp_path, sub, writer)
    assert paper["questions"] and 1 <= writer.written <= service.MOCK_WRITES
    before = writer.written
    theirs = _mocks(tmp_path, mate, writer)
    assert theirs["questions"] and writer.written == before  # the class has them
    off = service.set_ai(service.load_subscription(tmp_path, mate.token), False)
    assert _mocks(tmp_path, off, writer)["questions"] and writer.written == before
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT SUM(uses) FROM file_open").fetchone()[0] >= 1


def test_without_ai_and_with_nothing_written_it_says_so(tmp_path):
    sub, _ = _student(tmp_path, ai_on=False)
    writer = Writer()
    with pytest.raises(service.InvalidInput, match="needs AI"):
        _mocks(tmp_path, sub, writer)
    assert not writer.written
    on, _ = _student(tmp_path)

    class Down(Writer):
        def ask(self, *a):
            self.written += 1
            raise ai.AIError("overloaded")

    down = Down()
    with pytest.raises(service.InvalidInput, match="Try again later"):
        _mocks(tmp_path, on, down)
    assert down.written == 1  # it does not go on asking a model that is down


def test_claude_looks_at_a_paper_in_one_call_a_few_times_a_day(tmp_path):
    sub, _ = _student(tmp_path)
    writer = Writer()
    ids = [q["id"] for q in _mocks(tmp_path, sub, writer)["questions"]]
    answers = {ids[0]: ANSWER, ids[1]: "  "}
    check = lambda: service.check_mock(tmp_path, sub, "Algebra 3", answers, NOW, provider=writer)  # noqa: E731
    said = check()
    assert set(said) == {ids[0]} and said[ids[0]]["points"] == [True, True, True]
    assert len(writer.checks) == 1 and [a["answer"] for a in writer.checks[0]] == [ANSWER]
    for _ in range(service.MOCK_CHECKS_A_DAY - 1):
        check()
    with pytest.raises(service.InvalidInput, match="for you today"):
        check()
    assert len(writer.checks) == service.MOCK_CHECKS_A_DAY
    off = service.set_ai(sub, False)
    with pytest.raises(service.InvalidInput, match="AI is off"):
        service.check_mock(tmp_path, off, "Algebra 3", answers, NOW, provider=writer)


# -- on the pages ----------------------------------------------------------------------------------------


def test_a_paper_nobody_can_write_is_not_offered(tmp_path, monkeypatch):
    """AUDIT 325: with no AI and no question yet, the course was offered, and refused after the tap."""
    sub, _ = _student(tmp_path)
    home, none = f"/p/{sub.token}/play/exam", "Your class has no open questions yet"
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_ai(s, False))
    with _web(tmp_path) as web:
        page = web.get(home).text
        assert none in page and "data-mock-ask" not in page and "Turn AI on in Settings" not in page
        monkeypatch.setattr(ai, "spare_from_env", Writer)
        assert "Turn AI on in Settings" in web.get(home).text
        service.update_subscription(tmp_path, sub.token, lambda s: service.set_ai(s, True))
        assert "data-mock-ask" in web.get(home).text
        web.post(f"{home}/paper", data={"course": "Algebra 3", "minutes": "20"})
        service.update_subscription(tmp_path, sub.token, lambda s: service.set_ai(s, False))
        page = web.get(home).text
        assert none not in page and "data-mock-ask" in page  # those the class has now


@pytest.mark.parametrize("lang", ["en", "it", "fr", "es"])
def test_a_paper_from_start_to_what_to_go_back_to(tmp_path, monkeypatch, lang):
    sub, _ = _student(tmp_path)
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_language(s, lang))
    writer = Writer()
    monkeypatch.setattr(ai, "spare_from_env", lambda: writer)
    home = f"/p/{sub.token}/play/exam"
    with _web(tmp_path) as web:
        assert f'href="{home}"' in web.get(f"/p/{sub.token}/play").text
        assert 'value="Algebra 3"' in web.get(home).text
        paper = web.post(f"{home}/paper", data={"course": "Algebra 3", "minutes": "20"})
        assert paper.status_code == 200 and paper.url.path == f"{home}/paper" and paper.url.query
        assert web.get(str(paper.url)).text.count("<textarea") == paper.text.count(
            "<textarea"
        )  # opened again
        names = re.findall(r'<textarea[^>]*name="(a-[^"]+)"', paper.text)
        assert names
        done = web.post(f"{home}/done", data={"course": "Algebra 3", **dict.fromkeys(names, ANSWER)})
        shown = unescape(done.text)
        assert done.status_code == 200 and "Zebrafish" in shown and "absorbs products by any" in shown
        assert len(re.findall(r'data-point="[^"]*" checked', done.text)) == 2 * len(names)
        assert web.get(f"{home}/done").url.path == home
        said = web.post(f"{home}/check", json={"course": "Algebra 3", "answers": {names[0][2:]: ANSWER}})
        assert said.json()["answers"][names[0][2:]]["next"] == "Say the image."
        # The ticks are the student's: one point of three on the first, all on the others.
        ids = [n[2:] for n in names]
        ticks = {f"t-{i}": ["0"] if i == ids[0] else ["0", "1", "2"] for i in ids}
        kept = web.post(f"{home}/keep", data={"course": "Algebra 3", "q": ids, **ticks})
        assert kept.status_code == 200 and f"{3 * len(ids) - 2}" in kept.text
        for wrong in ({}, {"answers": 3, "course": "x"}, []):
            assert web.post(f"{home}/check", json=wrong).status_code == 400
        assert web.post(f"{home}/done", data={"course": "Algebra 3", "a-nothing": "x"}).status_code == 400
        assert web.get("/p/nobody/play/exam").status_code == 404
    after = service.load_subscription(tmp_path, sub.token)
    assert set(after.options["mock_seen"]) == set(ids) and after.options["mocks"][0]["of"] == 3 * len(ids)
    data = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"Zebrafish" not in data  # no answer is kept


def test_the_owner_sees_how_many_browsers_have_a_free_model_as_a_total(tmp_path):
    """The owner's yes to waiting for these numbers before Spark is given that model too."""
    sub, _ = _student(tmp_path)
    saw = f"/p/{sub.token}/play/exam/saw"
    with _web(tmp_path) as web:
        for way in ("model", "no-model", "no-model", "model-used", "somebody's name", ""):
            assert web.post(saw, data={"way": way}).status_code == 204
        assert web.post("/p/nobody/play/exam/saw", data={"way": "model"}).status_code == 404
        assert "opened in a browser with a free model" in unescape(web.get("/privacy").text)
    with Store(tmp_path).connection() as db:
        rows = db.execute("SELECT * FROM brought WHERE step = 'mock'").fetchall()
    assert len(rows) == 3 and all(sub.token not in map(str, r) for r in rows)
    named = {r["name"]: r["well"] for r in service.brought_view(tmp_path, NOW)}
    assert named["A mock exam's answers · No free model in the browser"] == 2


def test_somebody_elses_course_cannot_be_asked_for(tmp_path):
    sub, _ = _student(tmp_path)
    ids = [q["id"] for q in _mocks(tmp_path, sub, Writer())["questions"]]
    with Store(tmp_path).connection() as db:
        db.execute("DELETE FROM course_texts WHERE token = ?", (sub.token,))
    with pytest.raises(service.InvalidInput, match="no longer there"):
        service.mock_paper(tmp_path, sub, "Algebra 3", ids, NOW)


def test_the_privacy_page_and_settings_say_what_is_sent(tmp_path, monkeypatch):
    sub, _ = _student(tmp_path)
    monkeypatch.setattr(ai, "coach_from_env", lambda: Writer())
    with _web(tmp_path) as web:
        assert "when you ask Claude to check them" in unescape(web.get("/privacy").text)
        assert "a mock exam you ask Claude to check" in unescape(
            web.get(f"/p/{sub.token}/settings/data").text
        )
