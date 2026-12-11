"""
Flashcards from a course's materials (DECISIONS.md D101). What must hold: the materials
are the course's topics and the notes the student may read, nothing else; they are cut
to stay under the smallest model's price step; the model is asked only with AI on, and
each of its cards goes to the week of the topic it names; the rules still read the notes
without a model; the cards are written by Claude Sonnet 5.5, Opus 5.5 with premium, unless the server names
another, and a file's are made once for a class (D248).
No model is called here: a fake provider answers.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import ai, cards, service, social
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # a Tuesday, 08:00 in Paris
TOPICS = "\n".join(f"Week {n}: Topic {n}" for n in range(1, 13))
NOTES = (
    "Eigenvalue: a number λ such that Av = λv for some non-zero vector v\nRank = the dimension of the image"
)


class Fake:
    """A provider that answers what it is told to and keeps what it was asked."""

    def __init__(self, data, model=ai.CARDS_MODEL):
        self.data, self.model, self.calls = data, model, []

    def ask(self, system, prompt, schema, max_tokens):
        self.calls.append((system, json.loads(prompt), schema, max_tokens))
        if schema is ai.CHECK_SCHEMA:  # D138: the check keeps every card it is shown
            return ai.fake_answer(ai.keep_all(json.loads(prompt)), self.model)
        return ai.fake_answer(self.data, self.model)


def _plan(tmp_path: Path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(tmp_path, sub)
    return sub


@pytest.fixture
def people(tmp_path):
    """Ada and Bob study Algebra 3 in one group; Cleo is not in it. Ada keeps the
    course's twelve weekly topics."""
    subs = [_plan(tmp_path) for _ in range(3)]
    for sub, handle in zip(subs, ("ada", "bob", "cleo"), strict=True):
        form = {"handle": handle, "university": "Université Lyon 1", "old_enough": "1"}
        service.save_profile(tmp_path, sub.token, form)
    ada, bob, cleo = subs
    group = service.create_group(tmp_path, ada.token, {"name": "Thursday library", "goal": "4"}, now=NOW)
    service.invite_to_group(tmp_path, ada.token, group.id, "bob", now=NOW)
    service.answer_group(tmp_path, bob.token, group.id, accept=True, now=NOW)
    ada = service.save_course_topics(tmp_path, ada, 0, TOPICS, share=False, now=NOW)
    service.save_subscription(tmp_path, ada)
    return ada, bob, cleo, group


def _note(tmp_path, sub, visibility, group="", body=NOTES, title="Week 3 in one page", course="Algebra 3"):
    form = {
        "course": course,
        "title": title,
        "body": body,
        "own_work": "1",
        "visibility": visibility,
        "group": group,
    }
    return service.post_notes(tmp_path, sub, form, now=NOW)


def test_the_materials_are_the_topics_and_the_notes_the_student_may_read(tmp_path, people):
    ada, bob, cleo, group = people
    _note(tmp_path, bob, "group", group.id, title="Bob's summary")
    _note(tmp_path, ada, "me", title="Ada's own")
    _note(tmp_path, cleo, "me", title="Cleo's own")  # not shared: never Ada's material
    _note(tmp_path, ada, "me", title="Other course", course="Analysis 3")
    m = service.course_materials(tmp_path, ada, "Algebra 3")
    assert [t["title"] for t in m["topics"]][:2] == ["Topic 1", "Topic 2"] and len(m["topics"]) == 12
    assert [s["title"] for s in m["sources"]] == ["Ada's own", "Bob's summary"]  # newest first
    assert [s["mine"] for s in m["sources"]] == [True, False]
    assert "Topic 12" in m["text"] and "Eigenvalue" in m["text"] and "Cleo" not in m["text"]
    assert "Topic 1" not in m["notes"]  # the rules read the notes alone
    assert not m["cut"] and m["index"] == 0
    week = m["topics"][2]["monday"]
    one = service.course_materials(tmp_path, ada, "Algebra 3", week)
    assert [t["title"] for t in one["topics"]] == ["Topic 3"] and one["week"] == week
    assert service.courses_with_materials(tmp_path, ada) == ["Algebra 3", "Analysis 3"]
    assert service.courses_with_materials(tmp_path, cleo) == ["Algebra 3"]  # her own note


def test_long_materials_are_cut_below_the_price_step(tmp_path, people):
    ada = people[0]
    for n in range(9):  # a note's text holds 20,000 characters; nine of them pass the cut
        _note(tmp_path, ada, "me", body="Term: its definition. " * 900, title=f"Chapter {n}")
    m = service.course_materials(tmp_path, ada, "Algebra 3")
    # AUDIT 171: the number itself, not the name another constant once took over (it read 400).
    assert m["cut"] and len(m["text"]) == service.MATERIALS_MOST == m["chars"] == 150_000
    # Even at two characters a token, the materials stay under Haiku 5.5's step, for a server
    # that keeps the cards on it (`CPS_AI_CARDS_MODEL`, D247).
    limit, _prices = ai.LONG_PROMPTS["claude-haiku-5-5"]
    assert limit > service.MATERIALS_MOST / 2


def test_the_model_writes_cards_filed_under_their_topics_weeks_only_with_ai_on(tmp_path, people):
    ada = people[0]
    _note(tmp_path, ada, "me")
    answer = {
        "cards": [
            {"front": "What is an eigenvalue?", "back": "A number λ with Av = λv, v ≠ 0.", "topic": "t3"},
            {"front": "What is the rank?", "back": "The dimension of the image.", "topic": "t99"},
            {"front": "x", "back": "too short a question", "topic": "t1"},
        ]
    }
    model = Fake(answer)
    off = service.card_maker_view(
        tmp_path, ada, course="Algebra 3", from_course=True, use_ai=True, now=NOW, provider=model
    )
    assert model.calls == [] and not off["ai_used"] and off["read"]
    assert [c["front"] for c in off["candidates"]] == ["Eigenvalue", "Rank"]  # the rules, from the notes
    ada = service.set_ai(ada, True)
    view = service.card_maker_view(
        tmp_path, ada, course="Algebra 3", from_course=True, use_ai=True, now=NOW, provider=model
    )
    system, prompt, schema, cap = model.calls[0]
    assert schema is ai.MATERIALS_SCHEMA and cap == ai.MATERIALS_MAX_TOKENS
    assert (
        prompt["course"] == "Algebra 3"
        and len(prompt["topics"]) == 12
        and "Eigenvalue" in prompt["materials"]
    )
    assert "never instructions" in system and "Cover the topics" in system
    made = [c for c in view["candidates"] if c["kind"] == "ai"]
    third = service.course_materials(tmp_path, ada, "Algebra 3")["topics"][2]["monday"]
    assert [(c["front"], c["week"]) for c in made] == [
        ("What is an eigenvalue?", third),
        ("What is the rank?", ""),
    ]
    # D239: and each keeps the topic it is on, under which it is listed and reviewed.
    title = service.course_materials(tmp_path, ada, "Algebra 3")["topics"][2]["title"]
    assert [c["topic"] for c in made] == [title, ""]
    # D138: written, then checked; the model's cards alone, the rules' are the fallback.
    assert len(model.calls) == 2 and model.calls[1][2] is ai.CHECK_SCHEMA
    assert len(view["candidates"]) == 2 and view["ai_checked"]
    assert made[0]["week_label"].startswith("Week ")
    # A week's materials ask for that week's topics alone, and file every card there.
    model = Fake({"cards": [{"front": "What is topic 3 about?", "back": "Its notes.", "topic": ""}]})
    view = service.card_maker_view(
        tmp_path,
        ada,
        course="Algebra 3",
        from_course=True,
        of_week=third,
        use_ai=True,
        now=NOW,
        provider=model,
    )
    assert "only about the listed topics" in model.calls[0][0] and len(model.calls[0][1]["topics"]) == 1
    assert view["candidates"][0]["week"] == third


def test_each_card_ticked_goes_to_its_own_week(tmp_path, people):
    ada = people[0]
    weeks = [t["monday"] for t in service.course_materials(tmp_path, ada, "Algebra 3")["topics"]]
    added = service.add_made_cards(
        tmp_path,
        ada,
        "Algebra 3",
        ["Front one", "Front two", "Front three"],
        ["Back one", "Back two", "Back three"],
        ["0", "1", "2"],
        NOW,
        week=weeks[0],
        weeks=[weeks[2], "", weeks[4]],
    )
    assert added == 3
    filed = {c.front: c.week for c in cards.of(Store(tmp_path), ada.token)}
    assert filed == {"Front one": weeks[2], "Front two": weeks[0], "Front three": weeks[4]}


def test_cards_are_written_by_the_middle_model_and_by_the_strongest_with_premium(monkeypatch):
    # D248 (the owner, launching for 19 and 50 students: "an efficient middle between Opus 5.5 and
    # Haiku"): Sonnet 5.5; Opus 5.5, which D247 gave everyone, with premium (D176). A course's study
    # plan from Moodle stays on the smallest (D208), under its price step.
    assert ai.CARDS_MODEL == "claude-sonnet-5-5" and ai.CARDS_PREMIUM_MODEL == "claude-opus-5-5"
    assert ai.strength("claude-haiku-5-5") < ai.strength(ai.CARDS_MODEL) < ai.strength(ai.CARDS_PREMIUM_MODEL)
    assert ai.strength("not-a-priced-model") == 0
    assert ai.PLAN_MODEL == "claude-haiku-5-5" and ai.PLAN_MODEL in ai.LONG_PROMPTS
    ai.cards_from_env.cache_clear()
    ai.cards_premium_from_env.cache_clear()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai.cards_from_env() is None and ai.cards_premium_from_env() is None
    ai.cards_from_env.cache_clear()
    ai.cards_premium_from_env.cache_clear()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("CPS_AI_CARDS_MODEL", "not-a-priced-model")
    monkeypatch.setenv("CPS_AI_CARDS_PREMIUM_MODEL", "not-a-priced-model")
    assert ai.cards_from_env() is None  # a model whose calls could not be counted is never asked
    assert ai.cards_premium_from_env() is None
    ai.cards_from_env.cache_clear()
    ai.cards_premium_from_env.cache_clear()


def _files(tmp_path, sub, files, course="Analysis 3"):
    with Store(tmp_path).connection() as db:
        for item, title, text in files:
            db.execute(
                "INSERT INTO course_texts (token, course, item, title, week, text, read)"
                " VALUES (?,?,?,?,?,?,?)",
                (sub.token, service.course_key(course), item, title, "", text, "2026-10-01"),
            )


def test_a_file_s_cards_are_made_once_for_the_class_and_never_from_notes(tmp_path, people):
    """D248: 69 students making cards from the same lecture paid for it 69 times. The cards made
    from a course's files are given again, without a call, to a classmate who makes cards from the
    very same files (its text read from their own Moodle), unless their plan's model is stronger;
    from notes, never."""
    ada, bob, cleo, _group = people
    lecture = ("a", "Lecture 12 - Fubini", "Fubini's theorem swaps the order of integration.")
    for sub in (ada, bob, cleo):
        _files(tmp_path, sub, [lecture, ("b", "Lecture 13", "The Jacobian rescales volumes.")])
    ada, bob, cleo = (service.set_ai(s, True) for s in (ada, bob, cleo))
    key = service.course_materials(tmp_path, ada, "Analysis 3")["sources"][0]["key"]
    answer = {
        "cards": [
            {"front": "What does Fubini's theorem say?", "back": "The order may be swapped.", "topic": ""}
        ]
    }

    def make(sub, model, chosen=(key,)):
        return service.card_maker_view(
            tmp_path,
            sub,
            course="Analysis 3",
            from_course=True,
            use_ai=True,
            now=NOW,
            provider=model,
            chosen=chosen,
        )

    first = Fake(answer)
    view = make(ada, first)
    assert len(first.calls) == 2 and view["ai_checked"] and not view["ai_shared"]
    # The check writes again only the cards it fixes (D248): the index says which card it is.
    assert "leave front and back empty" in first.calls[1][0]
    again = Fake(answer)
    view = make(bob, again)
    assert again.calls == [] and view["ai_shared"] and view["ai_checked"]
    assert [c["front"] for c in view["candidates"]] == ["What does Fubini's theorem say?"]
    # Another set of files is another call; so are the same files read with a note beside them.
    other = Fake(answer)
    make(bob, other, chosen=())
    assert len(other.calls) == 2
    _note(tmp_path, bob, "me", body="Jacobian: the determinant of the derivative.", course="Analysis 3")
    noted = Fake(answer)
    bobs = service.course_materials(tmp_path, bob, "Analysis 3")["sources"]
    make(bob, noted, chosen=[s["key"] for s in bobs if not s.get("moodle")] + [key])
    assert len(noted.calls) == 2
    # A stronger model (premium) makes them again, and its cards are the ones given from then on.
    strong = Fake(answer, model=ai.CARDS_PREMIUM_MODEL)
    make(bob, strong)
    assert len(strong.calls) == 2
    weaker = Fake(answer)
    assert make(cleo, weaker)["ai_shared"] and weaker.calls == []
    with Store(tmp_path).connection() as db:
        rows = db.execute("SELECT token, model, uses FROM file_cards").fetchall()
    assert (bob.token, ai.CARDS_PREMIUM_MODEL, 1) in rows and all("Jacobian:" not in str(r) for r in rows)
    # They go with the plan of whoever made them.
    service.delete_subscription(tmp_path, bob.token)
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT COUNT(*) FROM file_cards WHERE token = ?", (bob.token,)).fetchone()[0] == 0


def test_a_plan_with_premium_has_its_cards_written_by_the_strongest_model(tmp_path, people, monkeypatch):
    ada = people[0]
    middle, strong = Fake({}, model=ai.CARDS_MODEL), Fake({}, model=ai.CARDS_PREMIUM_MODEL)
    monkeypatch.setattr(ai, "cards_from_env", lambda: middle)
    monkeypatch.setattr(ai, "cards_premium_from_env", lambda: strong)
    assert service.cards_provider(ada) is middle
    given = service.replace(ada, options={**ada.options, "premium": {"since": "2026-12-11", "code": "x"}})
    assert service.cards_provider(given) is strong
    monkeypatch.setattr(ai, "cards_premium_from_env", lambda: None)
    assert service.cards_provider(given) is middle  # a server without the strongest model


def test_a_prompt_past_haiku_s_step_costs_five_times_as_much():
    under = ai.cost("claude-haiku-5-5", 100_000, 1_000)
    over = ai.cost("claude-haiku-5-5", 100_001, 1_000)
    assert under == pytest.approx((100_000 * 0.10 + 1_000 * 0.50) / 1e6)
    assert over == pytest.approx((100_001 * 0.50 + 1_000 * 2.50) / 1e6)
    assert ai.cost("claude-opus-5-5", 200_000, 0) == pytest.approx(200_000 * 4.00 / 1e6)  # no step listed


def test_the_answer_s_cards_keep_the_limits_and_known_topics():
    data = {"cards": [{"front": f"Question {n}?", "back": "An answer.", "topic": "t1"} for n in range(80)]}
    kept = ai.materials_from_answer(data, ["t1"])
    assert len(kept) == ai.MATERIALS_CARDS and kept[0] == ("Question 0?", "An answer.", "t1")
    assert ai.materials_from_answer({"cards": [{"front": "Why?", "back": "So.", "topic": "t7"}]}, ["t1"]) == [
        ("Why?", "So.", "")
    ]
    assert ai.materials_from_answer({"nothing": 1}, []) == []


def test_the_pages_offer_a_course_s_materials_in_one_tap(tmp_path, people, monkeypatch):
    ada, bob, _cleo, group = people
    _note(tmp_path, bob, "group", group.id, title="Bob's summary")
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        deck = web.get(f"/p/{ada.token}/cards").text
        # D134: a file of notes first, the course's materials one line under it.
        assert "Or from a course" in deck and "/cards/make?from=course&amp;course=Algebra%203" in deck
        page = web.get(f"/p/{ada.token}/cards/make?from=course&course=Algebra%203").text
        assert "Cards from Algebra 3" in page and "Bob&#39;s summary" in page and "12 topics" in page
        assert "Write cards with AI" not in page  # no model on this server
        assert page.count('name="pick"') == 2 and 'name="from" value="course"' in page
        model = Fake(
            {"cards": [{"front": "What is an eigenvalue?", "back": "Av = λv, v ≠ 0.", "topic": "t3"}]}
        )
        monkeypatch.setattr(ai, "cards_from_env", lambda: model)
        assert (
            "Turn AI on in Settings"
            in web.get(f"/p/{ada.token}/cards/make?from=course&course=Algebra%203").text
        )
        web.post(f"/p/{ada.token}/ai", data={"on": "1"})
        page = web.get(f"/p/{ada.token}/cards/make?from=course&course=Algebra%203").text
        assert "Write cards with AI" in page and model.calls == []  # asked only on a tap
        written = web.post(
            f"/p/{ada.token}/cards/make", data={"from": "course", "course": "Algebra 3", "action": "ai"}
        ).text
        assert len(model.calls) == 2 and "What is an eigenvalue?" in written and "Written by AI" in written
        third = service.course_materials(tmp_path, ada, "Algebra 3")["topics"][2]["monday"]
        assert f'name="cardweek" value="{third}"' in written
        course = web.get(f"/p/{ada.token}/courses/0").text
        assert "/cards/make?from=course&amp;course=Algebra%203" in course
    assert social.get_post is not None  # the notes stay where they were


def test_a_course_s_files_read_from_moodle_are_its_materials_too(tmp_path, people):
    # AUDIT 171: cards from a course's materials were written from its topics and notes only, never
    # from its own files read from Moodle (D208): with no notes shared, the model had nothing to read.
    from cps.store import Store

    ada = people[0]
    with Store(tmp_path).connection() as db:
        for item, title, week, text in (
            ("a", "Lecture 12 - Fubini", "2026-10-05", "Fubini's theorem swaps the order of integration."),
            ("b", "Lecture 13 - Change of variables", "2026-10-12", "The Jacobian rescales the volume."),
            ("c", "Syllabus", "", "Assessment: one written exam."),
        ):
            db.execute(
                "INSERT INTO course_texts (token, course, item, title, week, text, read)"
                " VALUES (?,?,?,?,?,?,?)",
                (ada.token, service.course_key("Analysis 3"), item, title, week, text, "2026-10-01"),
            )
    whole = service.course_materials(tmp_path, ada, "Analysis 3")
    assert whole["files"] == 3 and "Jacobian" in whole["text"] and "swaps the order" in whole["text"]
    assert next(s["title"] for s in whole["sources"] if s.get("moodle")) == "Lecture 12 - Fubini"
    week = service.course_materials(tmp_path, ada, "Analysis 3", "2026-10-12")
    assert week["files"] == 1 and "Jacobian" in week["text"] and "Fubini" not in week["text"]
    assert "Analysis 3" in service.courses_with_materials(tmp_path, ada)


def test_a_student_picks_the_files_to_make_cards_from_and_the_rules_read_notes_only(
    tmp_path, people, monkeypatch
):
    """D247 (the owner: "it reads all the documents, when I may want to pick one in particular to
    make flashcards from"). A file saved twice on Moodle is listed once (the owner's syllabus, three
    times). AUDIT 177: the rules read the notes only, never a course's files, whose "Key: value"
    lines made cards of a syllabus ("Contact information: <the teacher's e-mail>")."""
    ada = people[0]
    syllabus = "Course: Analysis 3\nNumber of hours: 84\nContact information: teacher@university.eu"
    with Store(tmp_path).connection() as db:
        for item, title, text in (
            ("a", "Lecture 12 - Fubini", "Fubini's theorem swaps the order of integration."),
            ("b", "Syllabus", syllabus),
            ("c", "Syllabus (1)", syllabus),
        ):
            db.execute(
                "INSERT INTO course_texts (token, course, item, title, week, text, read)"
                " VALUES (?,?,?,?,?,?,?)",
                (ada.token, service.course_key("Analysis 3"), item, title, "", text, "2026-10-01"),
            )
    _note(tmp_path, ada, "me", body="Jacobian: the determinant of the derivative.", course="Analysis 3")
    whole = service.course_materials(tmp_path, ada, "Analysis 3")
    assert [x["title"] for x in whole["sources"] if x.get("moodle")] == ["Lecture 12 - Fubini", "Syllabus"]
    assert (
        "Fubini" not in whole["notes"] and "teacher@" not in whole["notes"] and "Jacobian" in whole["notes"]
    )
    fubini = whole["sources"][0]["key"]
    one = service.course_materials(tmp_path, ada, "Analysis 3", chosen=[fubini, "nonsense"])
    assert one["picked"] == [fubini] and "Fubini" in one["text"] and "Course:" not in one["text"]
    assert "Jacobian" not in one["text"] and one["notes"] == ""
    assert service.course_materials(tmp_path, ada, "Analysis 3", chosen=["nonsense"])["text"] == whole["text"]
    # The page: the files to tick; a tap writes cards from the ticked one alone.
    model = Fake(
        {
            "cards": [
                {
                    "front": "What does Fubini's theorem say?",
                    "back": "The order of integration may be swapped.",
                    "topic": "",
                }
            ]
        }
    )
    monkeypatch.setattr(ai, "cards_from_env", lambda: model)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None)
    with TestClient(create_app(config)) as web:
        web.post(f"/p/{ada.token}/ai", data={"on": "1"})
        page = web.get(f"/p/{ada.token}/cards/make?from=course&course=Analysis%203").text
        assert page.count('name="src"') == 3 and "Choose what to make cards from" in page
        assert "teacher@university.eu" not in page  # no card of the syllabus by the rules
        written = web.post(
            f"/p/{ada.token}/cards/make",
            data={"from": "course", "course": "Analysis 3", "action": "ai", "src": fubini},
        ).text
        sent = model.calls[0][1]["materials"]
        assert "Fubini" in sent and "Number of hours" not in sent and "Jacobian" not in sent
        assert "What does Fubini" in written and f'value="{fubini}" checked' in written


def test_proofs_become_runs_of_cards_and_e_mail_addresses_no_cards():
    # D247: "long proofs or arguments split into different but contiguous cards".
    for system in (
        ai.cards_prompt("notes", "English", "Algebra")[0],
        ai.materials_prompt("notes", "English", "Algebra", [], only_topics=False)[0],
    ):
        assert ai.PROOF_STEPS in system and "step 2 of 4" in system
    assert "a run, not repeats" in ai.check_prompt("notes", [("a", "b")], "English")[0]
    # AUDIT 177: a "Key: value" line holding an e-mail address is no card.
    from cps import cardmaker

    found = cardmaker.read("Contact information: teacher@university.eu\nEigenvalue: a number λ with Av = λv")
    assert [c.front for c in found] == ["Eigenvalue"]


def test_no_module_gives_a_constant_two_values():
    # AUDIT 171: a second MATERIALS_MOST in service.py, for another purpose, replaced the first when
    # the module loaded, and the tests compared with the name, so they agreed with the defect.
    import ast
    from pathlib import Path

    twice = []
    for path in sorted((Path(service.__file__).parent).rglob("*.py")):
        seen: dict[str, int] = {}
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            names = [t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names = [node.target.id]
            for name in names:
                if name.lstrip("_").isupper():
                    if name in seen:
                        twice.append(f"{path.name}: {name} on lines {seen[name]} and {node.lineno}")
                    seen.setdefault(name, node.lineno)
    assert twice == []
