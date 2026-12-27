"""
Whoever may write, somebody writes (DECISIONS.md D368, AUDIT 313). The owner, before "You had many lectures
written today: this one can be tomorrow": "we need to make 1000% sure that it works, and it is within cap
costs".

What must hold: a lecture asked for has its questions whether the strongest model may still write or not; a
failure and what the server has written on its own cost a student nothing of their day; the month's cap holds
whatever is asked; the strong models stop before the part of it kept for the small one; what the small one
writes is answered again, and only what agrees is kept; and the owner can compare the writers on a lecture.
"""

from __future__ import annotations

import json
from html import unescape
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
from test_ai_costs import _call
from test_lecture_questions import COURSE, NOW, WEEKS, _lecture, _new, _reads, made
from test_owner_dashboard import OWNER, STUDENT, _app, _join

from cps import ai, questions, service
from cps.store import Store

KEY = service.course_key(COURSE)


class Model:
    """A model that writes what `made` gives and, asked to answer again, answers as `says`: "right" all as
    they were meant, "wrong" the first of each sort otherwise, "short" one answer too few."""

    def __init__(self, model: str, *, says: str = "right", fails: bool = False) -> None:
        self.model, self.says, self.fails = model, says, fails
        self.wrote: list[str] = []
        self.checks = 0

    def ask(self, system, prompt, schema, max_tokens):
        if self.fails:
            raise ai.AIError("overloaded")
        data = json.loads(prompt)
        if schema is questions.CHECK_SCHEMA:
            self.checks += 1
            assert (
                "right" not in prompt.split('"quiz"')[1].split('"question"')[1][:14]
            )  # not told which is meant
            quiz = [next(int(k) for k, a in q["answers"].items() if "Right" in a) for q in data["quiz"]]
            true = ["true" if k % 2 == 0 else "false" for k in range(len(data["statements"]))]
            gaps = [next(int(k) for k, a in g["pieces"].items() if "piece" in a) for g in data["gaps"]]
            if self.says == "wrong":
                quiz[0], true[0], gaps[0] = 0, "unsure", 0
            if self.says == "short":
                quiz.pop()
            return ai.Answer({"quiz": quiz, "statements": true, "gaps": gaps}, self.model, 9_000, 1_500)
        self.wrote.append(data["title"])
        return ai.Answer(made(data["title"].replace("Lecture ", "L")), self.model, 9_000, 4_000)


def _models(monkeypatch, **small) -> tuple[Model, Model]:
    strong, spare = Model(ai.CLASS_MODEL), Model(ai.SPARE_MODEL, **small)
    monkeypatch.setattr(ai, "class_from_env", lambda: strong)
    monkeypatch.setattr(ai, "spare_from_env", lambda: spare)
    return strong, spare


def _course(root, n: int) -> service.Subscription:
    sub = _new(root)
    _reads(root, sub, *((f"Lecture {k}", WEEKS[0], _lecture(k)) for k in range(1, n + 1)))
    return sub


def _asked(root, sub, n: int | None = None) -> list[bool]:
    """Each lecture asked for as a game does: what the page says first, then the writing."""
    out = []
    for x in service._game_lectures(root, sub, KEY)[:n]:
        assert service.questions_wait(root, sub, COURSE, x["key"], NOW) == ""
        out.append(service.write_questions(root, sub.token, COURSE, x["key"], NOW))
    return out


def test_every_lecture_of_a_long_course_is_written_in_one_day(tmp_path, monkeypatch):
    """The owner's evening: the ninth lecture, and all those after it."""
    strong, spare = _models(monkeypatch)
    sub = _course(tmp_path, 20)
    assert all(_asked(tmp_path, sub))
    assert len(strong.wrote) == service.GAMES_A_DAY and len(spare.wrote) == 20 - service.GAMES_A_DAY
    assert spare.checks == len(spare.wrote) and strong.checks == 0
    assert all(x["made"]["quiz"] for x in service._game_lectures(tmp_path, sub, KEY))


def test_a_failure_and_what_was_written_on_its_own_cost_a_student_nothing(tmp_path, monkeypatch):
    strong, spare = _models(monkeypatch)
    sub = _course(tmp_path, 4)
    where = Store(tmp_path)
    for _ in range(30):
        _call(where, NOW, sub.token, "games", ai.CLASS_MODEL, (0, 0), ok=0)
        _call(where, NOW, sub.token, "auto-games", ai.CLASS_MODEL, (100, 100))
    assert all(_asked(tmp_path, sub, 2)) and len(strong.wrote) == 2 and not spare.wrote
    # And what is made on its own is written in a part of the ledger of its own.
    third = service._game_lectures(tmp_path, sub, KEY)[2]["key"]
    assert service.write_questions(tmp_path, sub.token, COURSE, third, NOW, cap=5.0)
    assert ai.made_today(where, sub.token, NOW, "auto-games") == 31
    assert ai.made_today(where, sub.token, NOW, service.GAMES_FEATURE) == 2


def test_where_the_strong_one_fails_the_small_one_writes(tmp_path, monkeypatch):
    strong, spare = _models(monkeypatch)
    strong.fails = True
    sub = _course(tmp_path, 1)
    assert _asked(tmp_path, sub) == [True] and spare.wrote == ["Lecture 1"]
    spare.fails = True  # neither: nothing is kept, nothing is counted as had, and it can be asked again
    other = _course(tmp_path, 2)
    left = [x for x in service._game_lectures(tmp_path, other, KEY) if x["made"] is None]
    assert not service.write_questions(tmp_path, other.token, COURSE, left[0]["key"], NOW)
    assert service.questions_wait(tmp_path, other, COURSE, left[0]["key"], NOW) == ""


def test_the_month_s_cap_holds_and_a_part_of_it_is_the_small_one_s(tmp_path, monkeypatch):
    strong, spare = _models(monkeypatch)
    monkeypatch.setenv("CPS_AI_MONTHLY_CAP_USD", "10")
    sub, where = _course(tmp_path, 3), Store(tmp_path)
    _call(where, NOW, "", "check", ai.CLASS_MODEL, (1_850_000, 0))  # 7.40 $: a lecture could pass 7.50 $
    assert _asked(tmp_path, sub, 1) == [True] and not strong.wrote and len(spare.wrote) == 1
    with where.connection() as db:  # nobody was refused anything
        assert db.execute("SELECT COUNT(*) FROM ai_refused").fetchone() == (0,)
    _call(where, NOW, "", "check", ai.CLASS_MODEL, (648_500, 0))  # 9.99 $ and more: nobody may write
    assert ai.spent_this_month(where, NOW) < 10
    waits = service._game_lectures(tmp_path, sub, KEY)[1]["key"]
    assert service.questions_wait(tmp_path, sub, COURSE, waits, NOW) == "month"
    assert not service.write_questions(tmp_path, sub.token, COURSE, waits, NOW)
    assert ai.spent_this_month(where, NOW) < 10


def test_what_the_small_one_costs_and_how_many_lectures_its_part_pays_for():
    """The figures of D368, at the most a lecture of the longest part can cost, and at its usual length."""
    price = ai.PRICES[ai.SPARE_MODEL]
    assert ai.PRICES[ai.CLASS_MODEL] == (40 * price[0], 40 * price[1])
    asked = questions.PART_MOST + 7_000  # a byte a token, the instructions with it
    most = ai.cost(ai.SPARE_MODEL, asked, questions.SPARE_TOKENS)
    most += ai.cost(ai.SPARE_MODEL, asked + 12_000, questions.CHECK_TOKENS)
    assert round(most, 3) == 0.024
    assert int(ai.DEFAULT_MONTHLY_CAP * ai.RESERVE / most) == 105


def test_the_small_one_s_questions_are_answered_again(tmp_path, monkeypatch):
    _strong, spare = _models(monkeypatch, says="wrong")
    monkeypatch.setattr(service, "GAMES_A_DAY", 0)
    sub = _course(tmp_path, 2)
    assert _asked(tmp_path, sub, 1) == [True]
    kept = service._game_lectures(tmp_path, sub, KEY)[0]["made"]
    assert [len(kept[s]) for s in ("quiz", "statements", "pairs", "gaps")] == [9, 9, 8, 7]
    assert not any(q["question"].endswith(" 0?") for q in kept["quiz"])
    spare.says = "short"  # answers that cannot be told apart by item: left as written, as the cards' are
    second = service._game_lectures(tmp_path, sub, KEY)[1]["key"]
    assert service.write_questions(tmp_path, sub.token, COURSE, second, NOW)
    assert len(service._game_lectures(tmp_path, sub, KEY)[1]["made"]["quiz"]) == 10


def test_the_right_answer_is_not_always_in_the_same_place():
    kept = questions.read(made("L1"))
    places = {questions._shown(q, q["right"], q["wrong"])[1] for q in kept["quiz"]}
    assert len(places) > 1 and places <= {1, 2, 3, 4}


def test_the_spare_is_the_small_model_and_can_be_turned_off(monkeypatch):
    built = []
    monkeypatch.setattr(
        ai, "AnthropicProvider",
        lambda key, model, timeout, effort: built.append(effort) or SimpleNamespace(model=model),
    )  # fmt: skip
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    fresh = (ai.class_from_env, ai.spare_from_env)
    try:
        for clear in fresh:
            clear.cache_clear()
        assert ai.spare_from_env().model == ai.SPARE_MODEL and "medium" in built
        assert ai.cap_of(ai.CLASS_MODEL) == pytest.approx(7.5) and ai.cap_of(ai.SPARE_MODEL) == 10
        assert [p.model for p in ai.writers_from_env()] == [ai.CLASS_MODEL, ai.CARDS_MODEL, ai.SPARE_MODEL]
        ai.spare_from_env.cache_clear()
        monkeypatch.setenv("CPS_AI_SPARE_MODEL", "off")
        assert ai.spare_from_env() is None and ai.cap_of(ai.CLASS_MODEL) == 10
    finally:
        for clear in fresh:
            clear.cache_clear()


def test_flashcards_go_on_with_the_small_model(tmp_path, monkeypatch):
    """The cards a student asks for, and those made on their own: the same ladder."""
    from test_auto_study import NOW as OCTOBER
    from test_auto_study import Summariser, Writer, _student

    sub, index = _student(tmp_path)
    where = Store(tmp_path)
    cards, summary = Writer(), Summariser()
    small = SimpleNamespace(model=ai.SPARE_MODEL)
    small.ask = lambda system, prompt, schema, most: (summary if schema is ai.SUMMARY_SCHEMA else cards).ask(
        system, prompt, schema, most
    )
    monkeypatch.setattr(ai, "spare_from_env", lambda: small)
    # Half the month's AI is spent: what is made on its own had stopped here until the month's end.
    _call(where, OCTOBER, "", "check", ai.CLASS_MODEL, (1_300_000, 0))
    done = service.study_on_its_own(
        tmp_path, sub.token, index, OCTOBER, cards_model=Writer(), summary_model=Summariser()
    )
    assert done["summary"] and done["cards"]
    with where.connection() as db:
        by = {r[0] for r in db.execute("SELECT model FROM ai_usage WHERE feature LIKE 'auto-%'")}
        assert by == {ai.SPARE_MODEL} and db.execute("SELECT COUNT(*) FROM ai_refused").fetchone() == (0,)


def test_the_owner_compares_the_writers_and_nobody_else_can(tmp_path, monkeypatch):
    mails: list = []
    writers = [Model(ai.CLASS_MODEL), Model(ai.CARDS_MODEL), Model(ai.SPARE_MODEL, says="wrong")]
    monkeypatch.setattr(ai, "writers_from_env", lambda: writers)
    app = _app(tmp_path, mails, moodle_inline=True)
    web, token = _join(app, OWNER, mails, confirm=True)
    page = f"/p/{token}/dashboard/ai/try"
    assert page in web.get(f"/p/{token}/dashboard/ai").text
    sub = service.set_ai(service.load_subscription(tmp_path, token), True)
    service.save_subscription(tmp_path, sub)
    name = service.topic_courses(sub)[0]
    _reads(tmp_path, sub, ("Lecture 1", WEEKS[0], _lecture(1)), course=name)
    [lecture] = service.trial_lectures(tmp_path, sub)
    assert "Compare them, about $" in unescape(web.get(page).text)
    shown = unescape(web.post(page, data={"lecture": lecture["key"]}).text)
    assert all(f"Writer {x}" in shown for x in "ABC") and "Haiku 5.5" in shown and "Opus 5.5" in shown
    assert "9 questions, 9 true or false" in shown and "10 questions, 10 true or false" in shown
    assert service._game_lectures(tmp_path, sub, service.course_key(name))[0]["made"] is None  # kept nowhere
    ana, hers = _join(app, STUDENT, mails, confirm=True)
    for method in (ana.get, ana.post):
        assert method(f"/p/{hers}/dashboard/ai/try").status_code == 404
