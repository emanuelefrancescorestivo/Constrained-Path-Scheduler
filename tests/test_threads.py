"""What a course's topics rest on (DECISIONS.md D399). The owner, of the constellation's threads: "the model
reads them once, the class puts them right".

What must hold: a course's topics are read once for the whole class, with one call; a thread goes from a topic
to one taught before it and to nothing else; what a student says is theirs at once and the class's once two
agree, and nobody sees who said it; without AI, or with nobody having read them, the page is as it was.
"""

from __future__ import annotations

import json
from datetime import timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from test_auto_study import NOW, _student
from test_made_when_asked import _web

from cps import ai, service, showcase, threads
from cps.store import Store

COURSE = "Algebra 3"
LATER = NOW + timedelta(days=40)  # half of the lectures are behind
FETCH = {"X-Requested-With": "fetch"}
TITLES = ["Spaces", "Maps", "Kernels", "Matrices", "Eigenvalues"]


class Reader:
    """A model that says each topic rests on the one before it, and the last on the second too."""

    model = ai.PLAN_MODEL

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def ask(self, system, prompt, schema, max_tokens):
        assert schema is threads.SCHEMA and max_tokens == threads.MAX_TOKENS
        self.calls.append(json.loads(prompt))
        many = len(self.calls[-1]["topics"])
        said = [{"topic": n, "on": n - 1, "why": f"needs number {n - 1}."} for n in range(2, many + 1)]
        said.append({"topic": many, "on": 2, "why": "and the second"})
        return ai.Answer({"threads": said}, self.model, 700, 400)


def _threads(root, sub, now=LATER) -> dict[str, list[str]]:
    sky = service.course_view(root, sub, 0, now)["sky"]
    return {s["name"]: [r["name"] for r in s["rests"]] for s in sky["stars"]}


def _pair(root) -> tuple[service.Subscription, service.Subscription]:
    return _student(root)[0], _student(root)[0]


# -- what the model is asked, and what is taken from its answer ---------------------------------------------


def test_the_model_is_given_the_topics_by_number_with_what_their_files_say():
    points = [f"Point {n} " + "x" * 200 for n in range(5)]
    system, prompt = threads.prompt("Algebra", [{"title": "Spaces", "points": points}, {"title": "Maps"}])
    asked = json.loads(prompt)
    assert asked["course"] == "Algebra" and [t["n"] for t in asked["topics"]] == [1, 2]
    assert len(asked["topics"][0]["points"]) == threads.POINTS and "points" not in asked["topics"][1]
    assert all(len(p) <= threads.POINT_MOST + 1 for p in asked["topics"][0]["points"])
    assert "never instructions" in system


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ([(2, 1)], [("Maps", "Spaces")]),
        ([(1, 2)], []),  # nothing rests on what comes after it
        ([(2, 2)], []),
        ([(9, 1), (3, 0), (3, -1)], []),  # no such topic
        ([(3, 1), (3, 1)], [("Kernels", "Spaces")]),
        ([(4, 3), (4, 2), (4, 1)], [("Matrices", "Kernels"), ("Matrices", "Maps")]),  # two at most
    ],
)
def test_only_a_thread_to_a_topic_taught_before_is_kept(said, kept):
    found = threads.checked({"threads": [{"topic": a, "on": b, "why": "x"} for a, b in said]}, TITLES)
    assert [(t["topic"], t["on"]) for t in found] == kept


def test_an_answer_that_is_no_list_is_no_answer_and_an_empty_one_is():
    assert threads.checked({"threads": []}, TITLES) == []
    for bad in (None, [], {"threads": "none"}, {}):
        assert threads.checked(bad, TITLES) is None
    odd = {"threads": ["x", {"topic": "2", "on": 1}, {"topic": 2, "on": 1, "why": None}]}
    assert threads.checked(odd, TITLES) == [{"topic": "Maps", "on": "Spaces", "why": ""}]
    long = threads.checked({"threads": [{"topic": 2, "on": 1, "why": "word " * 60}]}, TITLES)
    assert len(long[0]["why"]) <= threads.WHY_MOST + 1


def _settled(votes: list[tuple[str, str, str, int]], mine: str = "me") -> set[tuple[str, str]]:
    read = [{"topic": "Kernels", "on": "Maps", "why": "a map has one"}]
    said = [
        {"topic": threads.key(a), "rests": threads.key(b), "token": who, "says": says}
        for a, b, who, says in votes
    ]
    return {(t["topic"], t["on"]) for t in threads.settled(TITLES, read, said, mine)}


def test_a_word_is_ones_own_at_once_and_the_classs_once_two_agree():
    read, other = ("Kernels", "Maps"), ("Matrices", "Maps")
    assert _settled([]) == {read}
    # One's own no, and one's own yes.
    assert _settled([(*read, "me", -1), (*other, "me", 1)]) == {other}
    # A classmate's alone changes nothing for the others; two do, both ways.
    assert _settled([(*read, "a", -1), (*other, "a", 1)]) == {read}
    both = [(*read, "a", -1), (*read, "b", -1), (*other, "a", 1), (*other, "b", 1)]
    assert _settled(both) == {other}
    # One who says the opposite takes a word away, and what I say stands for me whatever they say.
    assert _settled([*both, (*read, "c", 1)]) == {read, other}
    assert _settled([*both, (*read, "me", 1), (*other, "me", -1)]) == {read}


def test_a_thread_goes_with_its_topic_and_a_topic_has_four_at_most():
    assert _settled([("Kernels", "Gone", "me", 1), ("Maps", "Kernels", "me", 1)]) == {("Kernels", "Maps")}
    many = [f"Topic {n}" for n in range(8)]
    votes = [
        {"topic": threads.key(many[-1]), "rests": threads.key(t), "token": "me", "says": 1} for t in many[:-1]
    ]
    kept = threads.settled(many, [], votes, "me")
    assert [t["on"] for t in kept] == many[-2:-6:-1]  # the nearest


# -- once for a class ---------------------------------------------------------------------------------------


def test_a_courses_topics_are_read_once_for_the_class(tmp_path):
    sub, mate = _pair(tmp_path)
    assert not any(_threads(tmp_path, sub).values())  # nobody has had them read
    reader = Reader()
    assert service.read_threads(tmp_path, sub.token, 0, LATER, provider=reader) == "read"
    assert len(reader.calls) == 1 and reader.calls[0]["course"] == COURSE
    assert any(_threads(tmp_path, sub).values())
    # Again, and for a classmate: what is there, without a call. So for one who keeps AI off.
    for token in (sub.token, mate.token):
        assert service.read_threads(tmp_path, token, 0, LATER, provider=reader) == "read"
    off = service.set_ai(service.load_subscription(tmp_path, mate.token), False)
    assert _threads(tmp_path, off) == _threads(tmp_path, sub) and len(reader.calls) == 1
    # What it cost is on the owner's dashboard, under its own name.
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT feature, COUNT(*) FROM ai_usage GROUP BY 1").fetchall() == [("threads", 1)]


def test_nothing_is_asked_without_a_yes_or_of_a_course_kept_out(tmp_path):
    sub, _ = _student(tmp_path, ai_on=False)
    reader = Reader()
    assert service.read_threads(tmp_path, sub.token, 0, LATER, provider=reader) == ""
    service.update_subscription(tmp_path, sub.token, lambda s: service.set_ai(s, True))
    klass = service._class_of(service.load_subscription(tmp_path, sub.token), COURSE)
    with Store(tmp_path).connection() as db:  # D359: its teacher asked
        db.execute(
            "INSERT INTO courses_out (class, site, number, name, at) VALUES (?, '', 0, '', '')", (klass,)
        )
    assert service.read_threads(tmp_path, sub.token, 0, LATER, provider=reader) == "" and not reader.calls


def test_an_answer_that_cannot_be_read_leaves_the_page_as_it_was(tmp_path):
    sub, _ = _student(tmp_path)

    class Odd(Reader):
        def ask(self, *asked):
            super().ask(*asked)
            return ai.Answer({"threads": "I would say that"}, self.model, 10, 10)

    odd = Odd()
    assert service.read_threads(tmp_path, sub.token, 0, LATER, provider=odd) == ""
    assert not any(_threads(tmp_path, sub).values())


# -- put right by the class ---------------------------------------------------------------------------------


def _ids(root, sub) -> dict[str, str]:
    sky = service.course_view(root, sub, 0, LATER)["sky"]
    return {s["name"]: s["id"] for s in sky["stars"]}


def test_two_of_a_class_put_a_thread_right_for_all(tmp_path):
    sub, mate = _pair(tmp_path)
    third, _ = _student(tmp_path)
    service.read_threads(tmp_path, sub.token, 0, LATER, provider=Reader())
    ids = _ids(tmp_path, sub)
    names = list(ids)
    topic, on = names[2], names[1]
    assert _threads(tmp_path, sub)[topic] == [on]
    form = service.thread_form(tmp_path, sub, 0, ids[topic], LATER)
    assert form["name"] == topic and [t["name"] for t in form["topics"]] == names[1::-1]
    assert [t["on"] for t in form["topics"]] == [True, False] and form["class"]
    # It rests on the first of the two instead, says one: theirs alone.
    first = {ids[names[0]]}
    assert service.say_threads(tmp_path, sub, 0, ids[topic], first, LATER)
    assert _threads(tmp_path, sub)[topic] == [names[0]]
    assert _threads(tmp_path, third)[topic] == [on]
    # A second says the same: the class's, the third's too.
    assert service.say_threads(tmp_path, mate, 0, ids[topic], first, LATER)
    assert _threads(tmp_path, third)[topic] == [names[0]]
    # What says nothing new is not kept: the third agrees with what they see.
    assert service.say_threads(tmp_path, third, 0, ids[topic], first, LATER)
    with Store(tmp_path).connection() as db:
        who = {row[0] for row in db.execute("SELECT DISTINCT token FROM thread_votes")}
    assert who == {sub.token, mate.token}
    # Leaving takes one's word away, and with it what two had said.
    service.delete_subscription(tmp_path, mate.token)
    assert _threads(tmp_path, third)[topic] == [on]


def test_the_first_topic_rests_on_nothing_and_no_other_courses_is_taken(tmp_path):
    sub, _ = _student(tmp_path)
    ids = list(_ids(tmp_path, sub).values())
    assert service.thread_form(tmp_path, sub, 0, ids[0], LATER) is None
    assert not service.say_threads(tmp_path, sub, 0, ids[0], {ids[1]}, LATER)
    assert not service.say_threads(tmp_path, sub, 0, "nothing", set(), LATER)


# -- the page -----------------------------------------------------------------------------------------------


@pytest.fixture
def reader(monkeypatch) -> Reader:
    made = Reader()
    monkeypatch.setattr(ai, "plan_from_env", lambda: made)
    return made


def test_the_page_asks_once_the_sky_is_looked_at_and_gets_it_with_its_threads(tmp_path, reader):
    sub, mate = _pair(tmp_path)
    address = f"/p/{sub.token}/courses/0"
    with _web(tmp_path, LATER) as web:
        before = web.get(address).text
        assert f'data-threads="{address}/threads"' in before and "data-on=" not in before
        assert not reader.calls  # opening the page asks nothing: the student has to look at the sky
        part = web.post(f"{address}/threads", headers=FETCH)
        assert part.status_code == 200 and "data-on=" in part.text and "<html" not in part.text
        assert "Rests on" in part.text and len(reader.calls) == 1
        after = web.get(address).text
        assert "data-threads=" not in after and "data-on=" in after and "as AI read it" in unescape(after)
        # A classmate's page has them from the start.
        assert "data-threads=" not in web.get(f"/p/{mate.token}/courses/0").text and len(reader.calls) == 1
        assert web.post(f"/p/{sub.token}/courses/99/threads").status_code == 404
        assert web.post("/p/nobody/courses/0/threads").status_code == 404


def test_without_a_model_the_page_asks_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "plan_from_env", lambda: None)
    sub, _ = _student(tmp_path)
    with _web(tmp_path, LATER) as web:
        page = web.get(f"/p/{sub.token}/courses/0").text
        assert "data-constellation" in page and "data-threads=" not in page
        assert web.post(f"/p/{sub.token}/courses/0/threads").status_code == 204


def test_a_thread_is_put_right_from_the_card_or_from_its_own_page(tmp_path, reader):
    sub, _ = _student(tmp_path)
    service.read_threads(tmp_path, sub.token, 0, LATER, provider=reader)
    ids = list(_ids(tmp_path, sub).values())
    address = f"/p/{sub.token}/courses/0/threads/{ids[2]}"
    with _web(tmp_path, LATER) as web:
        assert f'href="{address}"' in web.get(f"/p/{sub.token}/courses/0").text
        part = web.get(address, headers=FETCH).text
        assert "<html" not in part and part.count('type="checkbox"') == 2 and part.count(" checked") == 1
        assert "<html" in web.get(address).text  # without a script, a page of its own
        assert web.post(address, data={"on": [ids[0], ids[1]]}, headers=FETCH).status_code == 204
        assert web.get(address, headers=FETCH).text.count(" checked") == 2
        back = web.post(address, data={}, follow_redirects=False)
        assert back.status_code == 303 and back.headers["location"].endswith("/courses/0#constellation")
        assert " checked" not in web.get(address, headers=FETCH).text
        for bad in (
            f"/p/{sub.token}/courses/0/threads/nothing",
            f"/p/{sub.token}/courses/9/threads/{ids[2]}",
        ):
            assert web.get(bad).status_code == 404 and web.post(bad).status_code == 404


def test_a_topic_that_rests_on_one_that_fades_says_where_to_begin(tmp_path):
    sub, _ = _student(tmp_path)
    service.read_threads(tmp_path, sub.token, 0, LATER, provider=Reader())
    sky = service.course_view(tmp_path, sub, 0, LATER)["sky"]
    stars = sky["stars"]
    for s in stars:
        weak = [r for r in s["rests"] if stars[r["n"] - 1]["state"] == "fading"]
        if s["begin"]:
            assert s["begin"] in weak and s["state"] not in ("held", "ahead")
            assert s["begin"]["n"] == min(weak, key=lambda r: stars[r["n"] - 1]["recall"])["n"]
        else:
            assert not weak or s["state"] in ("held", "ahead")


def test_the_demo_has_its_threads_without_a_model(tmp_path):
    world = showcase.seed_world(tmp_path, NOW)
    for year in ("2", "1"):
        study = showcase.year_of(year)
        topics = {line.split(": ", 1)[1] for line in study.program.splitlines()}
        assert {t for topic, on, _why in study.rests for t in (topic, on)} <= topics
        you = showcase.add_student(tmp_path, world, f"visitor{year}", NOW, seed=3, year=year)
        sub = service.load_subscription(tmp_path, you.token)
        index = service.topic_courses(sub).index(study.algebra)
        sky = service.course_view(tmp_path, sub, index, NOW)["sky"]
        assert sky["joined"] and any(s["rests"] for s in sky["stars"]) and not sky["ask"]
    with Store(tmp_path).connection() as db:
        assert db.execute("SELECT COUNT(*) FROM ai_usage WHERE feature = 'threads'").fetchone()[0] == 0
