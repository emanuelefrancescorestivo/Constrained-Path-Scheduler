"""
Focus in the middle of the bar, the to-do on Today, and what is new in Community (DECISIONS.md D331).

What must hold. On every page of a plan a phone's bar has five places in one order, Focus the third; on its
own page the same place sends the page's form, and while a session runs it is a ring that says instants and
never the minutes left, so that a page is the same page while it runs (D325). The courses are in the top bar.
On Today the to-do comes right after the next step: the student's open lines and the plan's tasks in one
list, the most pressing first, five of them, each ticked where it stands. Community's place counts what others
did towards the student since they last looked, never what someone blocked did; Community says it in as many
lines, once, and a phone asking for the page ahead of a tap does not use that once up.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, social
from cps.web import Config, create_app
from tests.test_spark_feed import _person

NOW = datetime(2026, 10, 7, 9, 0, tzinfo=UTC)  # a Wednesday, 11:00 in Paris


@pytest.fixture
def clock():
    return {"now": NOW}


@pytest.fixture
def web(tmp_path, clock):
    config = Config(
        store=tmp_path, clock=lambda: clock["now"], background=False, sweep_every=None, remind_every=None
    )
    with TestClient(create_app(config)) as client:
        client.root = tmp_path
        yield client


def _bar(page: str) -> str:
    return re.search(r'<nav class="tabbar".*?</nav>', unescape(page), re.S).group(0)


def _words(bar: str) -> list[str]:
    places = re.findall(r"<(?:a|button)[^>]*>(.*?)</(?:a|button)>", bar, re.S)
    return [re.sub(r"<i class=\"tab-new\".*?</i>|<[^>]+>|\s+", " ", x).strip() for x in places]


def test_the_bar_has_five_places_focus_in_the_middle_and_the_courses_are_on_top(web):
    token = _person(web.root, "ada").token
    here = {"": "Today", "/week": "Calendar", "/community": "Community", "/you": "You", "/todo": "Today"}
    for path, name in {**here, "/courses": None, "/cards": None}.items():
        page = web.get(f"/p/{token}{path}").text
        bar = _bar(page)
        assert _words(bar) == ["Today", "Calendar", "Focus", "Community", "You"], path
        assert f'<a href="/p/{token}/focus" class="tab-focus">' in bar
        lit = re.findall(
            r'aria-current="page"[^>]*>(?:<i class="tab-drop"></i>)?\s*<svg.*?</svg>(\w+)', bar, re.S
        )
        assert lit == ([name] if name else []), path
        top = re.search(r'<a class="icon-link phone-only topbar-courses"[^>]*>', page).group(0)
        assert f'href="/p/{token}/courses"' in top and 'aria-label="Courses"' in top
        assert ('aria-current="page"' in top) == (name is None), path


def test_on_its_own_page_the_bars_focus_starts_the_session(web):
    token = _person(web.root, "ada").token
    page = web.get(f"/p/{token}/focus").text
    assert '<button type="submit" form="focus-form" class="tab-focus is-go">' in _bar(page)
    assert _words(_bar(page))[2] == "Let's go"
    form = re.search(r'<form method="post" action="/p/[^"]+/focus/start"[^>]*>', page).group(0)
    assert 'id="focus-form"' in form
    # The pages around a session are Focus's too, but have no form to send: from there it is the way to it.
    for path in ("/log", "/focus/shield"):
        page = web.get(f"/p/{token}{path}").text
        assert 'id="focus-form"' not in page
        assert f'<a href="/p/{token}/focus" class="tab-focus">' in _bar(page)


def test_a_session_under_way_is_a_ring_that_says_when_and_not_how_long(web, clock):
    token = _person(web.root, "ada").token
    web.get(f"/p/{token}")  # the first visit is not kept: its tour is shown once
    web.post(f"/p/{token}/focus/start", data={"course": "Algebra 3", "goal": "45"})
    bar = _bar(web.get(f"/p/{token}").text)
    ring = re.search(r'<a href="/p/[^"]+/focus" class="tab-focus is-running"([^>]*)>', bar).group(1)
    assert 'aria-label="A session is running: Algebra 3. Back to it"' in ring
    since, until = (re.search(rf'data-{k}="([^"]*)"', ring)[1] for k in ("since", "until"))
    assert datetime.fromisoformat(since) == NOW
    assert datetime.fromisoformat(until) == NOW + timedelta(minutes=45 + 5)  # the pause after 25 counted
    # Ten minutes on, the page is the same page: a phone that has it is told so.
    name = web.get(f"/p/{token}/you").headers.get("x-page") or web.get(f"/p/{token}/you").headers["x-page"]
    clock["now"] = NOW + timedelta(minutes=10)
    assert web.get(f"/p/{token}/you", headers={"X-Renew": name}).status_code == 204
    # Long over and left open, it is a way to Focus again; as it is with none.
    clock["now"] = NOW + timedelta(hours=5)
    assert "is-running" not in _bar(web.get(f"/p/{token}").text)
    # Without a length there is no end to count to.
    clock["now"] = NOW + timedelta(days=1)
    sub = service.load_subscription(web.root, token)
    assert service.focus_now(sub, clock["now"]) is None
    free = service.start_focus(sub, "Physics 2", now=clock["now"])
    told = service.focus_now(free, clock["now"] + timedelta(minutes=3))
    assert (told["course"], told["until"]) == ("Physics 2", "")


def test_todays_to_do_is_one_list_the_most_pressing_first(web):
    sub = _person(web.root, "ada")
    for line in ("Ask about the lab", "Renew the pass", "Read chapter 4 tomorrow", "Buy index cards today"):
        sub = service.add_todo(sub, line, now=NOW)
    sub = service.add_todo(sub, "Lab report Friday 6 h", now=NOW)  # a line the plan makes time for
    sub = service.add_task(
        sub, service.TaskSpec("Problem sheet 3", "2026-10-09 18:00", 2, "Physics 2"), now=NOW
    )
    sub = service.add_task(sub, service.TaskSpec("Term paper", "2026-11-20 18:00", 8), now=NOW)
    entries = service.todo_today(sub, NOW)["entries"]
    assert [(x["text"], x["when"]) for x in entries] == [
        ("Buy index cards", "today"),
        ("Read chapter 4", "tomorrow"),
        ("Lab report", "Fri 9 Oct"),
        ("Problem sheet 3", "Fri 9 Oct"),
        ("Renew the pass", ""),
        ("Ask about the lab", ""),
        ("Term paper", "Fri 20 Nov"),
    ]
    assert [bool(x["id"]) for x in entries] == [True, True, True, False, True, True, False]  # lines, or tasks
    assert entries[2]["hours"] == 6.0 and entries[3]["hours"] == 2.0  # the line's task is not listed twice
    service.save_subscription(web.root, sub)
    page = unescape(web.get(f"/p/{sub.token}").text)
    card = re.search(r'<section class="w w-todo".*?</section>', page, re.S).group(0)
    rows = re.findall(r"<li .*?</li>", card, re.S)
    assert len(rows) == service.TODO_TODAY == 5 and "All 7 ›" in card
    assert "Buy index cards" in rows[0] and 'class="is-today">today<' in rows[0]
    # After the next step and before everything else.
    order = [page.index(x) for x in ('class="w w-next', 'class="w w-todo"', 'class="w w-friends')]
    assert order == sorted(order)
    # A line and a task are ticked where they stand, and come back to Today.
    for row, path in ((rows[0], f"/todo/{entries[0]['id']}/tick"), (rows[3], "/tasks/done")):
        assert f'action="/p/{sub.token}{path}"' in row
        data = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', row))
        done = web.post(f"/p/{sub.token}{path}", data=data, follow_redirects=False)
        assert done.headers["location"].split("?")[0] == f"/p/{sub.token}"
    left = service.todo_today(service.load_subscription(web.root, sub.token), NOW)["entries"]
    assert [x["text"] for x in left][:2] == ["Read chapter 4", "Lab report"] and len(left) == 5


def test_a_task_past_its_deadline_is_not_todays_but_a_line_left_over_is(web):
    sub = _person(web.root, "ada")
    sub = service.add_todo(sub, "Print the slides today", now=NOW)
    sub = service.add_task(sub, service.TaskSpec("Quiz sheet", "2026-10-08 18:00", 1), now=NOW)
    later = NOW + timedelta(days=3)
    entries = service.todo_today(sub, later)["entries"]
    assert [(x["text"], x["when"], x["left"]) for x in entries] == [
        ("Print the slides", "since Wed 7 Oct", True)
    ]


def test_community_counts_what_others_did_and_says_it_once(web, clock):
    ada, bea, cleo, dan = (_person(web.root, h) for h in ("ada", "bea", "cleo", "dan"))
    where = service._store(web.root)
    post = service.post_explanation(
        web.root,
        ada,
        {"concept": "Eigenvalues", "course": "Algebra 3", "text": "What a matrix stretches."},
        now=NOW,
    )
    for n, who in enumerate((bea, cleo)):
        social.toggle_kudos(where, who.token, post, now=NOW + timedelta(minutes=n))
    social.add_comment(where, bea.token, post, "Clear at last, thank you.", now=NOW + timedelta(minutes=5))
    social.ask_to_follow(where, cleo.token, ada.token, now=NOW + timedelta(minutes=6))
    social.toggle_kudos(where, ada.token, post, now=NOW + timedelta(minutes=7))  # her own is no news
    social.add_comment(where, dan.token, post, "Not for her to read.", now=NOW + timedelta(minutes=8))
    social.block(where, ada.token, dan.token)
    clock["now"] = NOW + timedelta(hours=1)
    count = re.compile(r'<i class="tab-new"[^>]*>(\d+)</i>')
    ada_ = service.load_subscription(web.root, ada.token)
    assert service.community_count(web.root, ada_, clock["now"]) == 3
    assert count.findall(_bar(web.get(f"/p/{ada.token}").text)) == ["3"]
    # Asked for ahead of a tap: not seen, and not a page to keep.
    ahead = web.get(f"/p/{ada.token}/community", headers={"X-Ahead": "1"})
    assert "New for you" in ahead.text and not {"x-page", "x-changed"} & set(ahead.headers)
    opened = web.get(f"/p/{ada.token}/community")
    page = unescape(opened.text)
    said = re.search(r'<section class="card section new-here".*?</section>', page, re.S).group(0)
    assert "data-once" in said.split(">", 1)[0]  # so that a copy does not tell it again (D401, swipe.js)
    assert re.findall(r"<b>(.*?)</b>", said) == [
        "@cleo asks to follow you",
        "@bea commented on your post",
        "@cleo and 1 more reacted to your post",
    ]
    assert "Clear at last" in said and "Not for her" not in said
    assert re.findall(r'<a href="/p/[^/]+(/[^"]+)"', said) == [
        "/people",
        f"/post/{post.id}#comments",  # where the comment is, not the top of the post (D409)
        f"/post/{post.id}",
    ]
    # Said once: the number is gone from the bar, here and on the screens a phone had kept (sw.js).
    assert opened.headers["x-changed"] == "1" and not count.findall(_bar(page))
    clock["now"] += timedelta(minutes=1)
    assert not count.findall(_bar(web.get(f"/p/{ada.token}").text))
    assert "New for you" not in web.get(f"/p/{ada.token}/community").text
    # What comes next is new again; what is a week old no longer is.
    social.toggle_kudos(where, bea.token, post, now=clock["now"] + timedelta(minutes=1))  # taken back
    social.toggle_kudos(where, bea.token, post, now=clock["now"] + timedelta(minutes=2))
    clock["now"] += timedelta(hours=1)
    ada_ = service.load_subscription(web.root, ada.token)
    assert [x["says"] for x in service.community_news(web.root, ada_, clock["now"])["lines"]] == [
        "@bea reacted to your post"
    ]
    assert service.community_count(web.root, ada_, clock["now"] + timedelta(days=8)) == 0


def test_the_laptops_column_has_the_to_do_and_focus_under_today(web):
    sub = _person(web.root, "ada")
    for line in ("Print the slides today", "Read chapter 4 tomorrow", "Ask about the lab"):
        sub = service.add_todo(sub, line, now=NOW)
    service.save_subscription(web.root, sub)
    page = unescape(web.get(f"/p/{sub.token}/courses").text)
    side = re.search(r'<nav class="side-nav side-tree".*?</nav>', page, re.S).group(0)
    rows = re.findall(r'<a class="side-row" href="/p/[^"/]+([^"]*)"[^>]*>(.*?)</a>', side, re.S)
    assert [(path, re.sub(r"<[^>]+>", " ", words).split()) for path, words in rows] == [
        ("", ["Today"]),
        ("/hq", ["Headquarters"]),  # D375
        ("/todo", ["To-do", "1"]),  # how much of it is for today
        ("/focus", ["Focus"]),
    ]
    assert "/todo" not in side.split('data-side="calendar"')[1]  # in one place, not in You as well
