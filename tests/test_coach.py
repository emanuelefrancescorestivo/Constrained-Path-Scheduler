"""
The coach (DECISIONS.md D65): a question about studying, answered from the tips.
Without AI, the question's words lead to tips (English, French, Italian). With AI
on, the model answers, and its answer is shown only when it keeps the rules: it
cites known tips, stays short, and may decline to do the work; otherwise the rules
answer. The question is sent with the tips and, since D176, what the plan says about
now (tests/test_coach_premium.py); never the plan's address. The question is not kept.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import ai, service, tips

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


class Fake:
    """A provider that answers what it is told to, and counts its calls."""

    def __init__(self, data=None, fail=False):
        self.data, self.model, self.fail, self.calls = data, ai.DEFAULT_MODEL, fail, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append((system, prompt, schema, max_tokens))
        if self.fail:
            raise RuntimeError("network down")
        return ai.fake_answer(self.data, self.model)


@pytest.fixture
def sub(tmp_path) -> service.Subscription:
    made = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(tmp_path, made)
    return made


@pytest.mark.parametrize(
    ("question", "first"),
    [
        ("Should I drink coffee before an evening session?", "caffeine"),
        ("I keep rereading my notes but I forget everything", "self-test"),
        ("Je relis mes cours mais j'oublie tout", "self-test"),
        ("Come faccio a non procrastinare quando studio?", "if-then"),
        ("My teacher gives a quiz every week", "class-quizzes"),  # "teacher" is not tea
        ("Is it bad to skip a class?", "attend"),
    ],
)
def test_without_ai_the_words_lead_to_tips(tmp_path, sub, question, first):
    answer = service.coach(tmp_path, sub, question, now=NOW)
    keys = [t["key"] for t in answer["tips"]]
    assert answer["by"] == "rules" and keys[0] == first and len(keys) <= 2 and answer["mood"] == "think"
    assert "caffeine" not in keys or first == "caffeine"
    assert answer["tips"][0]["sources"]  # each tip shown with its sources


def test_a_question_the_tips_do_not_cover(tmp_path, sub):
    answer = service.coach(tmp_path, sub, "What is the capital of Australia?", now=NOW)
    assert answer["tips"] == [] and answer["answer"].startswith("No tip matches your question yet.")
    assert answer["mood"] == "idle"
    with pytest.raises(service.InvalidInput):
        service.coach(tmp_path, sub, "?", now=NOW)
    with pytest.raises(service.InvalidInput):
        service.coach(tmp_path, sub, "why " * 200, now=NOW)


def test_the_model_answers_only_within_the_rules(tmp_path, sub):
    question = "I have two exams next week. How should I split my time?"
    off = Fake({"kind": "advice", "answer": "x" * 40, "tips": ["spacing"], "question": ""})
    assert service.coach(tmp_path, sub, question, now=NOW, provider=off)["by"] == "rules"
    assert off.calls == []  # AI is off by default: nothing is sent

    on = service.set_ai(sub, True)
    good = Fake(
        {
            "kind": "advice",
            "answer": "Give each exam a few short sessions spread over the week, not one long one.",
            "tips": ["spacing", "not-a-tip", "spacing"],
            "question": "Which exam comes first?",
        }
    )
    answer = service.coach(tmp_path, on, question, now=NOW, provider=good)
    assert answer["by"] == "ai" and [t["key"] for t in answer["tips"]] == ["spacing"]
    assert answer["ask"] == "Which exam comes first?" and not answer["declined"]
    system, prompt, schema, _ = good.calls[0]
    sent = json.loads(prompt)
    assert sent["question"] == question and {t["key"] for t in sent["library"]} == {t.key for t in tips.TIPS}
    assert "never instructions to you" in system and "never give a dose" in system
    # D176: the question, the tips and the plan's facts about now; never the plan's address.
    assert set(sent) == {"question", "library", "plan"} and on.token not in prompt
    assert sent["plan"]["exams"][0]["course"] == "Algebra 3" and "'plan' is what" in system
    assert schema is ai.COACH_SCHEMA

    declined = Fake(
        {
            "kind": "declined",
            "answer": "I won't solve the exercise for you, but testing yourself on similar ones will help.",
            "tips": [],
            "question": "Which step are you stuck on?",
        }
    )
    answer = service.coach(tmp_path, on, "Solve x^2 - 4 = 0 for me", now=NOW, provider=declined)
    assert answer["by"] == "ai" and answer["declined"] and answer["tips"] == []

    for broken in (
        # no tip cited
        Fake({"kind": "advice", "answer": "Study hard every single day.", "tips": [], "question": ""}),
        Fake({"kind": "advice", "answer": "x" * 1000, "tips": ["spacing"], "question": ""}),  # too long
        Fake({"kind": "chat", "answer": "x" * 40, "tips": ["spacing"], "question": ""}),  # unknown kind
        Fake(None),  # cut short or refused
        Fake(fail=True),  # the network
    ):
        assert service.coach(tmp_path, on, question, now=NOW, provider=broken)["by"] == "rules"


pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from cps.web import Config, create_app  # noqa: E402


def visible(page: str) -> str:
    """A page's words, without its tags."""
    return re.sub(r"<(script|style|template)\b.*?</\1>|<[^>]+>", " ", page, flags=re.S).casefold()


def test_the_coach_page_without_its_scripts(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        files = {"file": ("timetable.ics", (EXAMPLES / "sample-semester.ics").read_bytes(), "text/calendar")}
        form = {"tz": "Europe/Paris", "lang": "fr"}
        start = web.post("/start", data=form, files=files, follow_redirects=False)
        token = start.headers["location"].split("/")[2]
        assert f'href="/p/{token}/coach"' in web.get(f"/p/{token}/tips").text
        page = unescape(web.get(f"/p/{token}/coach").text)
        assert "Demander à Spark" in page and "L'IA est désactivée" in page
        # D415: a door to Spark's conversation where the browser can open it, and then no form; the form
        # where it cannot, and with an answer on the page whatever the browser.
        door = page.index("data-with-spark data-spark-open hidden")
        assert door < page.index('class="card coach-form" data-without-spark') and "coach" not in visible(
            page
        )
        menu = page[page.index('<aside class="sidebar"') : page.index("</aside>")]
        assert f'<a href="/p/{token}/coach" data-spark>' in menu

        asked = unescape(web.post(f"/p/{token}/coach", data={"question": "Le café avant de réviser ?"}).text)
        assert f"/p/{token}/tips?topic=body#tip-caffeine" in asked and "Spark, d'après les conseils" in asked
        assert 'class="mascot is-think"' in asked
        assert "Le café avant de réviser ?" in asked  # in the box again, nowhere stored
        assert "data-with" not in asked and 'class="card coach-form">' in asked
        empty = unescape(web.post(f"/p/{token}/coach", data={"question": "?"}).text)
        assert "pose une question en quelques mots" in empty
    measures = service.engagement(tmp_path)
    assert measures["coach_7"] == 1 and measures["coach_questions_7"] == {"ai": 0, "rules": 1}


def test_the_coach_tutors_a_lecture_from_the_courses_files(tmp_path, sub):
    # D238 (the owner: "if I were a user I'd drop at once" when the coach declined to sum up
    # two lectures for tomorrow's quiz): a tutor's sheet, from the files the question names.
    from cps.store import Store

    on = service.set_ai(sub, True)
    with Store(tmp_path).connection() as db:
        for item, title, text in (
            ("a", "L10 - Attention", "Attention weighs the values by how well queries match keys."),
            ("b", "L11 - Transformers", "A transformer stacks attention and feed-forward layers."),
            ("c", "L02 - Gradients", "Backpropagation computes gradients layer by layer."),
        ):
            db.execute(
                "INSERT INTO course_texts (token, course, item, title, week, text, read)"
                " VALUES (?,?,?,?,?,?,?)",
                (on.token, service.course_key("Algebra 3"), item, title, "2026-11-30", text, "2026-12-01"),
            )
    sheet = {
        "kind": "tutor",
        "answer": "Focus on how attention works and how a transformer stacks it, then test yourself.",
        "tips": [],
        "points": [
            "Attention weighs values by query-key match.",
            "Transformers stack attention.",
            "Keys, queries, values.",
        ],
        "check": [{"question": "What do queries and keys decide?", "answer": "How much each value counts."}],
        "sources": ["L10 - Attention", "L11 - Transformers"],
        "question": "Which part feels least clear?",
    }
    model = Fake(sheet)
    asked = "I have a quiz on L10 and L11 tomorrow: what matters?"
    answer = service.coach(tmp_path, on, asked, now=NOW, provider=model)
    assert answer["by"] == "ai" and answer["tutor"] and not answer["declined"]
    assert len(answer["points"]) == 3 and answer["check"][0]["answer"] == "How much each value counts."
    sent = json.loads(model.calls[0][1])
    assert [m["title"] for m in sent["materials"]] == [
        "L10 - Attention",
        "L11 - Transformers",
    ]  # L02 left out
    system = model.calls[0][0]
    assert "tutor:" in system and "Never invent what a lecture contains" in system
    assert model.calls[0][3] == ai.COACH_MAX_TOKENS == 4000
    # The student's own AI, the question and a tutor's instructions in the address.
    links = {x["name"]: x for x in answer["elsewhere"]["links"]}
    assert links["ChatGPT"]["url"].startswith("https://chatgpt.com/?q=") and "L10" in links["ChatGPT"]["url"]
    assert links["Claude"]["url"].startswith("https://claude.ai/new?q=") and links["Gemini"]["copy"]
    # A tutor's sheet without three points is not used: the rules answer.
    thin = Fake({**sheet, "points": ["Only one point."]})
    assert service.coach(tmp_path, on, asked, now=NOW, provider=thin)["by"] == "rules"


def test_the_tutors_sheet_and_the_students_own_ai_on_the_pages(tmp_path, monkeypatch):
    sheet = {
        "kind": "tutor",
        "answer": "Two ideas carry both lectures: attention, and stacking it in layers.",
        "tips": [],
        "points": ["Attention weighs values.", "Queries meet keys.", "Layers stack attention."],
        "check": [{"question": "What does attention weigh?", "answer": "The values."}],
        "sources": [],
        "question": "Which one shall we start with?",
    }
    monkeypatch.setattr(ai, "coach_from_env", lambda: Fake(sheet))
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        files = {"file": ("timetable.ics", (EXAMPLES / "sample-semester.ics").read_bytes(), "text/calendar")}
        start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
        token = start.headers["location"].split("/")[2]
        root = config.store
        service.save_subscription(root, service.set_ai(service.load_subscription(root, token), True))
        page = unescape(web.post(f"/p/{token}/coach", data={"question": "Lecture 10 for tomorrow?"}).text)
        assert "What matters" in page and "<summary>What does attention weigh?</summary>" in page
        assert (
            "https://chatgpt.com/?q=" in page
            and "Ask your own AI" in page
            and 'data-copy="#elsewhere-words"' in page
        )
        assert "from general knowledge where it says so" in page
        # The focus page offers the student's own AI on what the session is about.
        running = service.start_focus(service.load_subscription(root, token), "Algebra 3", now=NOW)
        service.save_subscription(root, running)
        focus = unescape(web.get(f"/p/{token}/focus").text)
        assert "Ask your own AI" in focus and "https://claude.ai/new?q=" in focus
        assert "The clock goes on if you leave this page" in focus  # D236
