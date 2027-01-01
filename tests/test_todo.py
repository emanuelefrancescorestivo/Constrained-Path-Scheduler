"""
D195: the to-do page, as in Notion (the owner's pick, 2026-11-24: "for now i like the to-do
lists yes"). What must hold: a line is written as it would be said, and its prefix makes it a
heading ("# "), a note ("> "), a step under the line above ("- ") or a line done ("[x] "); a
line that names a day is that day's, and one that also names hours of work is planned as a
task at once; a line is edited in place, an emptied one removed; ticked off, it goes to the
lines done with its steps and its task is done in the plan, and back again; it moves up and
down, becomes a step or not, changes kind, and is removed with its task; the lines done are
cleared together; the plan's other tasks are listed under it; Today's "On your mind" is the
same list's open lines; a full list drops its oldest line done first. The page works without
its script, with no inline style.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, usage
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)  # 18:00 in Paris, a Tuesday


def _plan(root: Path, tasks: list[service.TaskSpec] | None = None) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(n, None, familiarity=3) for n in ("Algebra 3", "Advanced Statistics")],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=tasks or [],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(root, service.finish_first_run(sub))
    return service.load_subscription(root, sub.token)


def _rows(sub: service.Subscription) -> list[tuple[str, str, int, bool]]:
    view = service.todo_view(sub, NOW)
    return [(r["text"], r["kind"], r["indent"], r["done"]) for r in view["rows"]]


def _id(sub: service.Subscription, text: str) -> str:
    view = service.todo_view(sub, NOW)
    return next(r["id"] for r in [*view["rows"], *view["done"]] if r["text"] == text)


def test_a_line_s_prefix_makes_its_kind(tmp_path):
    sub = _plan(tmp_path)
    lines = ("# Week 5", "Read chapter 4", "- the exercises", "> ask about the lab", "[x] Buy index cards")
    for line in lines:
        sub = service.add_todo(sub, line, now=NOW)
    assert _rows(sub) == [
        ("Week 5", "heading", 0, False),
        ("Read chapter 4", "todo", 0, False),
        ("the exercises", "todo", 1, False),
        ("ask about the lab", "note", 0, False),
    ]
    assert [r["text"] for r in service.todo_view(sub, NOW)["done"]] == ["Buy index cards"]
    assert service.todo_view(sub, NOW)["open"] == 2
    # A step needs a line above it; an empty line is refused.
    first = service.add_todo(_plan(tmp_path), "- alone", now=NOW)
    assert _rows(first) == [("alone", "todo", 0, False)]
    with pytest.raises(service.InvalidInput):
        service.add_todo(sub, "#  ", now=NOW)


def test_a_line_with_a_day_is_that_day_s_and_with_hours_is_planned(tmp_path):
    sub = _plan(tmp_path)
    sub = service.add_todo(sub, "Read chapter 4 tomorrow", now=NOW)
    sub = service.add_todo(sub, "Stats report Friday 6 h", now=NOW)
    rows = {r["text"]: r for r in service.todo_view(sub, NOW)["rows"]}
    assert rows["Read chapter 4"]["day"] == "2026-09-30" and rows["Read chapter 4"]["hours"] is None
    report = rows["Stats report"]
    assert report["day"] == "2026-10-02" and report["hours"] == 6.0
    assert report["course"] == "Advanced Statistics" and report["color"] is not None
    task = next(t for t in sub.options["tasks"] if t["name"] == "Stats report")
    assert task["hours"] == 6.0 and task["course"] == "Advanced Statistics"
    planned = service.PlanReport.from_dict(sub.plan).sessions
    assert any(s.kind == "task" and s.topic == "Stats report" for s in planned)
    # The same words again: a second task, named apart.
    again = service.add_todo(sub, "Stats report Friday 6 h", now=NOW)
    assert {t["name"] for t in again.options["tasks"]} >= {"Stats report", "Stats report (2)"}
    # Today's list is the same list's open lines.
    assert [x["text"] for x in service.todo_today(sub, NOW)["entries"]] == ["Read chapter 4", "Stats report"]


def test_ticked_off_with_its_steps_and_its_task_and_back(tmp_path):
    sub = _plan(tmp_path)
    for line in ("Stats report Friday 6 h", "- the data", "- the plots", "Read chapter 4"):
        sub = service.add_todo(sub, line, now=NOW)
    report = _id(sub, "Stats report")
    done = service.tick_todo(sub, report, True, now=NOW)
    view = service.todo_view(done, NOW)
    assert [r["text"] for r in view["rows"]] == ["Read chapter 4"]
    assert [r["text"] for r in view["done"]] == ["Stats report", "the data", "the plots"]
    assert next(t for t in done.options["tasks"] if t["name"] == "Stats report")["done"]
    assert [x["text"] for x in service.todo_today(done, NOW)["entries"]] == ["Read chapter 4"]
    back = service.tick_todo(done, report, False, now=NOW)
    assert not next(t for t in back.options["tasks"] if t["name"] == "Stats report").get("done")
    assert len(service.todo_view(back, NOW)["rows"]) == 4
    # Only a to-do is ticked.
    noted = service.add_todo(sub, "> a note", now=NOW)
    with pytest.raises(service.InvalidInput, match="only a to-do"):
        service.tick_todo(noted, _id(noted, "a note"), True, now=NOW)
    # Cleared: the lines done leave the page; the task stays done in the plan.
    cleared = service.clear_done(done)
    assert service.todo_view(cleared, NOW)["done"] == []
    assert next(t for t in cleared.options["tasks"] if t["name"] == "Stats report")["done"]


def test_a_line_edited_moved_made_a_step_another_kind_and_removed(tmp_path):
    sub = _plan(tmp_path)
    for line in ("One", "Two", "Three"):
        sub = service.add_todo(sub, line, now=NOW)
    two = _id(sub, "Two")
    sub = service.edit_todo(sub, two, "  Two,   rewritten ")
    assert _rows(sub)[1] == ("Two, rewritten", "todo", 0, False)
    sub = service.change_todo(sub, two, "up", now=NOW)
    assert [r[0] for r in _rows(sub)] == ["Two, rewritten", "One", "Three"]
    sub = service.change_todo(sub, two, "up", now=NOW)  # at the top already: unchanged
    sub = service.change_todo(sub, _id(sub, "Three"), "indent", now=NOW)
    assert _rows(sub)[2] == ("Three", "todo", 1, False)
    sub = service.change_todo(sub, _id(sub, "Three"), "heading", now=NOW)
    assert _rows(sub)[2] == ("Three", "heading", 0, False)
    sub = service.change_todo(sub, _id(sub, "One"), "note", now=NOW)
    assert _rows(sub)[1] == ("One", "note", 0, False)
    sub = service.edit_todo(sub, _id(sub, "One"), "   ")  # emptied: removed
    assert [r[0] for r in _rows(sub)] == ["Two, rewritten", "Three"]
    with pytest.raises(service.InvalidInput, match="move the line"):
        service.change_todo(sub, two, "sideways", now=NOW)
    # Removed with its task.
    planned = service.add_todo(sub, "Stats report Friday 6 h", now=NOW)
    gone = service.change_todo(planned, _id(planned, "Stats report"), "delete", now=NOW)
    assert all(t["name"] != "Stats report" for t in gone.options.get("tasks", ()))
    with pytest.raises(service.InvalidInput):
        service.change_todo(gone, "nope", "up", now=NOW)


def test_the_plan_s_other_tasks_are_listed_under_it_in_their_days_order(tmp_path):
    tasks = [
        service.TaskSpec("Lab write-up", "2026-10-20 18:00", 3, "Algebra 3"),
        service.TaskSpec("Essay", "2026-10-06 12:00", 4, ""),
    ]
    sub = _plan(tmp_path, tasks)
    others = service.todo_view(sub, NOW)["others"]
    assert [(o["name"], o["hours"]) for o in others] == [("Essay", 4.0), ("Lab write-up", 3.0)]
    assert others[1]["color"] is not None


def test_a_full_list_drops_its_oldest_line_done_first(tmp_path):
    sub = _plan(tmp_path)
    items = [
        {"id": f"{i:08x}", "text": f"line {i}", "day": "", "kind": "todo", "done": i == 5}
        for i in range(service.MIND_ITEMS)
    ]
    sub = service.add_todo(service._with_mind(sub, items), "one more", now=NOW)
    texts = [x["text"] for x in sub.options["mind"]]
    assert len(texts) == service.MIND_ITEMS and "line 5" not in texts and texts[-1] == "one more"


def test_the_page_writes_ticks_changes_and_clears_without_a_script(tmp_path):
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        base = f"/p/{sub.token}/todo"
        empty = unescape(client.get(base).text)
        assert "Nothing here yet" in empty and 'id="todo-line"' in empty
        for line in ("# Week 5", "Stats report Friday 6 h", "- the data"):
            answer = client.post(base, data={"line": line}, follow_redirects=False)
            assert answer.status_code == 303 and answer.headers["location"] == base
        page = unescape(client.get(base).text)
        # The table (the owner's pick): a heading with its open lines, the task's columns, a step.
        assert ">Week 5</textarea>" in page and "1 open" in page and "is-step" in page
        assert re.search(rf'class="todo-work r"><a href="/p/{sub.token}/tasks">6 h</a>', page)
        assert "Advanced Statistics" in page and 'class="todo-head"' in page
        assert page.count('class="todo-tick"') == 2  # a heading has no box
        assert " style=" not in page
        # AUDIT 132: the count in the title is put in place with the list by every form that
        # changes it, so a line added or ticked off in the background is counted at once; since
        # D202 the column beside the list too.
        assert re.search(r'id="todo-count">2 to do<', page)
        assert page.count('data-region="#todo"') == 0
        regions = 'data-region="#todo, #todo-count, #todo-done, #todo-side, #todo-pieces"'
        assert page.count(regions) == page.count('data-region="#todo')
        stored = service.load_subscription(tmp_path, sub.token)
        report = _id(stored, "Stats report")
        client.post(f"{base}/{report}/tick", data={"done": "1"})
        page = unescape(client.get(base).text)
        assert "Done (2)" in page and "Clear the lines done" in page
        client.post(f"{base}/{report}/edit", data={"text": "Stats report, final"})
        client.post(f"{base}/{report}/change", data={"how": "up"})
        stored = service.load_subscription(tmp_path, sub.token)
        # A line goes up with its steps (D410).
        words = [x["text"] for x in stored.options["mind"]]
        assert words[:3] == ["Stats report, final", "the data", "Week 5"]
        client.post(f"{base}/clear")
        assert service.todo_view(service.load_subscription(tmp_path, sub.token), NOW)["done"] == []
        # A refusal comes back on the page, with its reason; an unknown action is not found.
        refused = client.post(base, data={"line": "> "})
        assert refused.status_code == 400 and 'role="alert"' in refused.text
        assert client.post(f"{base}/{report}/fly", data={}).status_code == 404
        assert client.post(f"{base}/elsewhere", data={}).status_code == 404
        # From the "+" sheet on Today, the line is written and Today comes back.
        answer = client.post(base, data={"line": "Buy index cards", "back": "today"}, follow_redirects=False)
        assert answer.headers["location"] == f"/p/{sub.token}"
        today = unescape(client.get(f"/p/{sub.token}").text)
        sheet = today[today.index('id="quick-add"') :]
        assert re.search(rf'action="/p/{sub.token}/todo"', sheet)
        # Counted as Tasks, for those who said yes (D96).
        assert usage.part_of("GET", "/todo") == usage.part_of("POST", f"/todo/{report}/tick") == "tasks"
        # You and the sidebar lead to it.
        you = client.get(f"/p/{sub.token}/you").text
        assert f'href="/p/{sub.token}/todo"' in you


# D202: proposals 7 to 16 and the whole page (the owner, 2026-11-25).


def test_a_question_a_link_and_formatting_are_read_from_the_line(tmp_path):
    sub = _plan(tmp_path)
    sub = service.add_todo(sub, "Does theorem 4.2 hold for **every** f?", now=NOW)
    sub = service.add_todo(
        sub, "Read https://moodle.example.edu/pluginfile.php/9/notes-week5.pdf tonight", now=NOW
    )
    sub = service.add_todo(sub, "? Office hours on Friday", now=NOW)
    view = service.todo_view(sub, NOW)
    q, read, office = view["rows"]
    assert q["kind"] == "question" and office["kind"] == "question"
    assert [p["k"] for p in q["parts"]] == ["t", "b", "t"] and q["parts"][1]["x"] == "every"
    # The address is kept apart, shown by its file's name and kind; the words keep the day.
    assert read["text"] == "Read" and read["links"] == [
        {
            "href": "https://moodle.example.edu/pluginfile.php/9/notes-week5.pdf",
            "label": "notes-week5.pdf",
            "kind": "PDF",
        }
    ]
    assert read["day"] == "2026-09-29"
    # A question is ticked when answered; Today's list of things to do leaves it out.
    sub = service.tick_todo(sub, q["id"], True, now=NOW)
    assert service.todo_view(sub, NOW)["done"][0]["text"].startswith("Does theorem")
    assert all("theorem" not in e["text"] for e in service.todo_today(sub, NOW)["entries"])
    assert service.todo_parts("~~old~~ and `code` and *soft*") == [
        {"k": "s", "x": "old"}, {"k": "t", "x": " and "}, {"k": "c", "x": "code"},
        {"k": "t", "x": " and "}, {"k": "i", "x": "soft"},
    ]  # fmt: skip


def test_a_line_with_a_broken_address_does_not_shut_the_page(tmp_path):
    """AUDIT 310: "https://[x" is no address, and the page of the list did not open any more."""
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        line = {"line": "Read [the paper](https://[doi]) and https://x:99999/y"}
        assert web.post(f"/p/{sub.token}/todo", data=line).status_code == 200
        for where in ("todo", "todo?view=board", ""):
            page = web.get(f"/p/{sub.token}/{where}")
            assert page.status_code == 200 and "the paper" in page.text, where


def test_a_line_that_comes_back_and_a_reminder_at_an_hour(tmp_path, monkeypatch):
    sub = _plan(tmp_path)
    sub = service.add_todo(sub, "every Monday analysis exercises 1 h", now=NOW)
    sub = service.add_todo(sub, "call the registrar at 10:00", now=NOW)
    weekly, call = service.todo_view(sub, NOW)["rows"]
    assert weekly["every"] == 0 and weekly["day"] == "2026-10-05" and weekly["again"] == "every Monday"
    assert weekly["task"] and weekly["hours"] == 1.0
    # 18:00 in Paris: 10:00 has passed, so tomorrow at 10.
    assert call["at"] == "2026-09-30T10:00" and call["at_time"] == "10:00" and not call["task"]
    sub = service.tick_todo(sub, weekly["id"], True, now=NOW)
    again = [r for r in service.todo_view(sub, NOW)["rows"] if r["text"] == weekly["text"]]
    assert len(again) == 1 and again[0]["day"] == "2026-10-12" and again[0]["task"] != weekly["task"]
    # Ticked again, it is not written a third time.
    sub = service.tick_todo(sub, weekly["id"], False, now=NOW)
    sub = service.tick_todo(sub, weekly["id"], True, now=NOW)
    assert sum(1 for r in service.todo_view(sub, NOW)["rows"] if r["text"] == weekly["text"]) == 1
    # The reminder goes once, at its hour, whatever the sessions' reminders say.
    service.save_subscription(tmp_path, sub)
    sent = []
    # A device stands in for the phone: the push service is not called.
    monkeypatch.setattr(service._reminders, "tokens_with_devices", lambda store: [sub.token])
    monkeypatch.setattr(
        service._reminders, "devices", lambda store, token: [{"endpoint": "https://push.example/x"}]
    )
    monkeypatch.setattr(service._reminders, "vapid_key", lambda store, now=None: None)
    at = datetime(2026, 9, 30, 8, 0, 30, tzinfo=UTC)  # 10:00:30 in Paris
    send = lambda device, payload, key, **kw: sent.append(payload) or 201  # noqa: E731
    service.send_due_reminders(tmp_path, at, send=send)
    service.send_due_reminders(tmp_path, at, send=send)
    assert [p["title"] for p in sent] == ["Call the registrar"]
    assert sent[0]["url"].endswith("/todo")


def test_a_template_a_note_s_flashcard_tomorrow_and_a_drag(tmp_path):
    sub = _plan(tmp_path)
    sub = service.add_template(sub, "exam", "algebra 3", now=NOW)
    rows = service.todo_view(sub, NOW)["rows"]
    assert rows[0]["kind"] == "heading" and rows[0]["text"] == "Prepare the exam · Algebra 3"
    assert [r["kind"] for r in rows[1:]] == ["todo", "todo", "todo", "question"]
    assert {r["course"] for r in rows} == {"Algebra 3"}
    with pytest.raises(service.InvalidInput):
        service.add_template(sub, "nonsense", now=NOW)
    # A note written "term: definition" becomes a card in its course's deck, this week.
    sub = service.add_todo(sub, "> Eigenvalue: a number λ such that Av = λv", course="Algebra 3", now=NOW)
    note = service.todo_view(sub, NOW)["rows"][-1]
    assert note["card_pair"] == {"front": "Eigenvalue", "back": "a number λ such that Av = λv"}
    sub = service.todo_card(tmp_path, sub, note["id"], NOW)
    made = service.todo_view(sub, NOW)["rows"][-1]["card"]
    card = service.flashcards.get(service._store(tmp_path), sub.token, made)
    assert card.front == "Eigenvalue" and card.course == "Algebra 3" and card.week == "2026-09-28"
    # Tomorrow: the line's day and its task's with it.
    sub = service.add_todo(sub, "Lab report today 2 h", now=NOW)
    lab = service.todo_view(sub, NOW)["rows"][-1]
    sub = service.change_todo(sub, lab["id"], "tomorrow", now=NOW)
    moved = service.todo_view(sub, NOW)["rows"][-1]
    task = next(t for t in sub.options["tasks"] if t["name"] == lab["task"])
    assert moved["day"] == "2026-09-30" and str(task["due"]).startswith("2026-09-30")
    # Dragged to the top.
    sub = service.change_todo(sub, lab["id"], "to", to="0", now=NOW)
    assert service.todo_view(sub, NOW)["rows"][0]["id"] == lab["id"]


def test_today_s_fit_the_board_and_a_course_s_lines(tmp_path):
    sub = _plan(tmp_path)
    assert service.todo_view(sub, NOW)["fit"] is None
    sub = service.add_todo(sub, "Stats report today 9 h", now=NOW)
    view = service.todo_view(sub, NOW)
    fit = view["fit"]
    # 18:00, to bed at 23:00 by default: nine hours do not fit in what is left.
    assert fit["lines"] == 1 and fit["work"] == "9" and fit["over"] and fit["move"]["text"] == "Stats report"
    board = {c["key"]: c for c in view["board"]}
    assert [r["text"] for r in board["today"]["rows"]] == ["Stats report"]
    assert board["tomorrow"]["drop"] == "2026-09-30" and board["late"]["drop"] == ""
    sub = service.add_todo(sub, "> Office hours are on Thursdays", course="Advanced Statistics", now=NOW)
    mine = service.todo_view(sub, NOW, course="Advanced Statistics")["rows"]
    assert [r["text"] for r in mine] == ["Stats report", "Office hours are on Thursdays"]


def test_the_page_draws_the_whole_width_the_bin_the_board_and_a_course_s_box(tmp_path):
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        base = f"/p/{sub.token}/todo"
        for line in (
            "Read **chapter 3** tomorrow",
            "Is the exam open book?",
            "> Rank: the dimension of the image",
        ):
            client.post(base, data={"line": line, "course": "Algebra 3"})
        page = unescape(client.get(base).text)
        assert 'class="site todo-wide"' in page and 'id="todo-side"' in page
        assert page.count('class="todo-bin"') == 3 and "todo-grip" in page
        assert '<span class="todo-fmt" aria-hidden="true">Read <b>chapter 3</b></span>' in page
        assert 'class="todo-q"' in page and "Make a flashcard" in page and "Templates" in page
        assert " style=" not in page
        board = unescape(client.get(base + "?view=board").text)
        assert 'class="todo-board"' in board and 'data-drop="2026-09-30"' in board
        # A template and a card from the page; the board's drop gives a day.
        assert (
            client.post(f"{base}/template", data={"template": "week"}, follow_redirects=False).status_code
            == 303
        )
        stored = service.load_subscription(tmp_path, sub.token)
        rank = _id(stored, "Rank: the dimension of the image")
        assert client.post(f"{base}/{rank}/card", data={}, follow_redirects=False).status_code == 303
        read = _id(stored, "Read **chapter 3**")
        answer = client.post(
            f"{base}/{read}/day", data={"day": "none", "back": "board"}, follow_redirects=False
        )
        assert answer.headers["location"] == base + "?view=board"
        assert service.todo_view(service.load_subscription(tmp_path, sub.token), NOW)["rows"][0]["day"] == ""
        # A course's page lists its lines and writes new ones for it.
        course = unescape(client.get(f"/p/{sub.token}/courses/0").text)
        assert 'id="todo"' in course and "A new line for" in course
        answer = client.post(
            base,
            data={"line": "Exercises 5 to 9", "course": "Algebra 3", "back": "courses/0"},
            follow_redirects=False,
        )
        assert answer.headers["location"] == f"/p/{sub.token}/courses/0#todo"
        stored = service.load_subscription(tmp_path, sub.token)
        assert any(
            x["text"] == "Exercises 5 to 9" and x["course"] == "Algebra 3" for x in stored.options["mind"]
        )


# D355: the list as a note, like those of Notes and Notion (the owner, 2026-12-26).


@pytest.mark.parametrize(
    ("pasted", "lines"),
    [
        # Notes and Notion copy a list as Markdown; a title stands above its boxes.
        (
            "Exam prep\n- [ ] Past papers\n- [x] Read chapter 1\n    - [ ] the proofs\n",
            ["# Exam prep", "Past papers", "[x] Read chapter 1", "- the proofs"],
        ),
        ("## Week 5\n\n- one\n\t- two\n---\n* three", ["# Week 5", "one", "- two", "three"]),
        # Boxes drawn, bullets and numbers, as other apps and pages copy them.
        ("☐ Email the tutor\n☑ Print the notes", ["Email the tutor", "[x] Print the notes"]),
        ("1. First\n2) Second\n10. Tenth", ["First", "Second", "Tenth"]),
        (
            "Courses :\n• Lait\n• Pain\n\nFac :\n◦ Rapport",
            ["# Courses", "Lait", "Pain", "# Fac", "Rapport"],
        ),
        # No mark anywhere: each line is a to-do, as from a message.
        ("Milk\r\nBread\r\n\r\nEggs", ["Milk", "Bread", "Eggs"]),
        ("> a note to keep\n- a to-do", ["> a note to keep", "a to-do"]),
        # A line cut where it was copied, as from a PDF or an e-mail, is one line.
        (
            "- Read the chapter on\nvector spaces\n- Exercise 4",
            ["Read the chapter on vector spaces", "Exercise 4"],
        ),
        # One line is read as one typed here, its marks too.
        ("- a step", ["- a step"]),
        ("  \n", []),
    ],
)
def test_a_list_from_another_app_is_read_by_its_marks(pasted, lines):
    assert service.pasted_lines(pasted) == lines


def test_a_pasted_list_is_written_in_its_place_and_taken_back_whole(tmp_path):
    sub = _plan(tmp_path)
    for line in ("First", "Last"):
        sub = service.add_todo(sub, line, now=NOW)
    before = {x["id"] for x in sub.options["mind"]}
    pasted = "This week\n- [ ] Stats report Friday 6 h\n  - [ ] the data\n- [x] Buy index cards\n"
    sub = service.add_todo_lines(sub, pasted, after=_id(sub, "First"), now=NOW)
    assert [(x["text"], x["kind"], x["indent"], x["done"]) for x in sub.options["mind"]] == [
        ("First", "todo", 0, False),
        ("This week", "heading", 0, False),
        ("Stats report", "todo", 0, False),
        ("the data", "todo", 1, False),
        ("Buy index cards", "todo", 0, True),
        ("Last", "todo", 0, False),
    ]
    assert [t["name"] for t in sub.options["tasks"]] == ["Stats report"]  # its day and hours are planned
    made = [x["id"] for x in sub.options["mind"] if x["id"] not in before]
    back = service.drop_todo(sub, made, now=NOW)
    assert [x["text"] for x in back.options["mind"]] == ["First", "Last"] and not back.options["tasks"]
    # A document pasted by mistake does not fill the list.
    long = service.add_todo_lines(sub, "\n".join(f"line {n}" for n in range(500)), now=NOW)
    assert len(long.options["mind"]) == len(sub.options["mind"]) + service.TODO_PASTED


def test_a_line_rewritten_with_a_day_takes_it_as_a_new_one_does(tmp_path):
    sub = service.add_todo(_plan(tmp_path), "Report", now=NOW)
    item = _id(sub, "Report")
    sub = service.edit_todo(sub, item, "Statistics report", now=NOW)
    assert sub.options["mind"][0]["day"] == ""
    sub = service.edit_todo(sub, item, "Statistics report Friday 6 h", now=NOW)
    line = sub.options["mind"][0]
    assert (line["id"], line["text"], line["day"]) == (item, "Statistics report", "2026-10-02")
    assert [(t["name"], t["hours"]) for t in sub.options["tasks"]] == [("Statistics report", 6.0)]
    # A line that has its day keeps it: its words are only words from then on.
    kept = service.edit_todo(sub, item, "Statistics report, Monday's version", now=NOW)
    assert kept.options["mind"][0]["day"] == "2026-10-02"
    assert kept.options["mind"][0]["text"] == "Statistics report, Monday's version"


def test_a_day_given_from_the_page_takes_the_task_and_the_reminder_with_it(tmp_path):
    """AUDIT 296: a card dropped on another day left its planned work and its reminder on the old one."""
    sub = service.add_todo(_plan(tmp_path), "Stats report Friday 6 h", now=NOW)
    sub = service.plan_mind_item(sub, _id(sub, "Stats report"), "2026-10-05", now=NOW)
    assert sub.options["tasks"][0]["due"].startswith("2026-10-05")
    sub = service.add_todo(sub, "Call the library Thursday at 10:00", now=NOW)
    call = next(x for x in sub.options["mind"] if x.get("at"))
    assert call["at"] == "2026-10-01T10:00"
    moved = service.plan_mind_item(sub, call["id"], "2026-10-02", now=NOW)
    assert next(x for x in moved.options["mind"] if x["id"] == call["id"])["at"] == "2026-10-02T10:00"
    free = service.plan_mind_item(sub, call["id"], "none", now=NOW)
    assert "at" not in next(x for x in free.options["mind"] if x["id"] == call["id"])


def test_the_page_reads_as_a_note_and_every_line_is_where_it_was_written(tmp_path):
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        base = f"/p/{sub.token}/todo"
        empty = unescape(client.get(base).text)
        assert "paste a list from Notes, Reminders or Notion" in empty
        assert '<details class="card context-card todo-templates" open>' in empty  # a way to begin
        # Several lines sent at once, as a list pasted is; one before them all; one under another.
        client.post(base, data={"line": "Algebra 3, the exam\n- [ ] Past papers\n- [ ] A mock exam"})
        client.post(base, data={"line": "First of all", "after": "top"})
        stored = service.load_subscription(tmp_path, sub.token)
        client.post(base, data={"line": "with a clock", "after": _id(stored, "A mock exam")})
        stored = service.load_subscription(tmp_path, sub.token)
        assert [x["text"] for x in stored.options["mind"]] == [
            "First of all",
            "Algebra 3, the exam",
            "Past papers",
            "A mock exam",
            "with a clock",
        ]
        page = unescape(client.get(base).text)
        # The next line is written under the last, in the same paper, and what is done comes after it.
        paper = page[page.index('class="todo-paper') : page.index('id="todo-keys"')]
        assert paper.index('id="todo-rows"') < paper.index('id="todo-line"') < paper.index('id="todo-done"')
        # A line's words wrap: the field and the words that give it its height.
        assert 'data-words="Past papers"><textarea' in paper and "todo-input" not in paper
        # What the script opens under a line is on the page, in the page's language.
        assert '<template id="todo-blank"><li class="todo-row is-new">' in paper
        # The course is not said again under a heading that names it, and is said elsewhere.
        client.post(f"{base}/{_id(stored, 'Past papers')}/edit", data={"text": "Past papers of Algebra 3"})
        rows = service.todo_view(service.load_subscription(tmp_path, sub.token), NOW)["rows"]
        assert not any(r["course_said"] for r in rows if not r["course"])
        # A day in a tap, and the same tap takes it away; no card about today where no work is due.
        mock = _id(stored, "A mock exam")
        client.post(f"{base}/{mock}/day", data={"day": "2026-09-29"})
        page = unescape(client.get(base).text)
        row = page[page.index(f'id="t-{mock}"') :].split("</li>", 1)[0]
        assert re.search(r'name="day" value="none" aria-pressed="true">Today<', row)
        assert "todo-fit" not in page and "open>" not in page[page.index("todo-templates") :][:40]
        # A list pasted by mistake goes in one tap, and nothing else with it.
        client.post(f"{base}/clear", data={"lines": f"{mock} nobody"})
        left = [x["text"] for x in service.load_subscription(tmp_path, sub.token).options["mind"]]
        assert len(left) == 4 and "A mock exam" not in left


def test_a_line_s_course_is_said_once(tmp_path):
    sub = _plan(tmp_path)
    sub = service.add_todo(sub, "Past papers of Algebra 3", now=NOW)
    sub = service.add_template(sub, "exam", "Algebra 3", now=NOW)
    rows = service.todo_view(sub, NOW)["rows"]
    assert [r["course_said"] for r in rows if r["kind"] != "heading"] == [False, True, True, True, True]


def test_the_group_s_button_is_in_the_line_s_one_menu():
    """AUDIT 297: "Send to «group»" was a panel over the rest of the line's menu, its icon as wide as both."""
    page = (Path(service.__file__).parent / "web/templates/_todo_sheet.html").read_text(encoding="utf-8")
    assert (
        page.count('<div class="menu-items">') == 1 and 'class="menu-items">\n            <input' not in page
    )
    style = (Path(service.__file__).parent / "web/static/style.css").read_text(encoding="utf-8")
    assert ".todo-menu .menu-items svg { width: 16px" in style


def test_what_the_script_looks_for_is_on_the_page(tmp_path):
    """A name changed on one side only would leave Return, a pasted list and "/" without effect, unsaid."""
    sub = _plan(tmp_path)
    script = (Path(service.__file__).parent / "web/static/todo.js").read_text(encoding="utf-8")
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        base = f"/p/{sub.token}/todo"
        client.post(base, data={"line": "A line"})
        page = client.get(base).text
        for name in ("line", "new", "blank", "rows", "count", "done", "side", "keys"):
            assert f"todo-{name}" in script and f'id="todo-{name}"' in page
        # The names of the actions it sends are the server's own.
        item = _id(service.load_subscription(tmp_path, sub.token), "A line")
        for what, fields in (("edit", {"text": "A line"}), ("change", {"how": "up"})):
            assert f"/{what}`" in script
            assert client.post(f"{base}/{item}/{what}", data=fields).status_code == 200
        assert 'class="tabbar"' in page and "nav.tabbar" in script  # what the field being written stays above


def test_no_field_on_a_phone_is_small_enough_for_an_iphone_to_enlarge_the_page():
    """AUDIT 299: under 16 px Safari enlarges the page at a tap on a field; those of several lines were."""
    style = (Path(service.__file__).parent / "web/static/style.css").read_text(encoding="utf-8")
    phone = ':is(input:not([type="checkbox"]):not([type="radio"]), select, textarea) { font-size: 16px; }'
    assert phone in style
    # A to-do's field takes the size of the words said again behind it, which set its height.
    assert ":is(.todo-new, .todo-row:not(.is-heading)) .todo-grow { font-size: 16px; }" in style
