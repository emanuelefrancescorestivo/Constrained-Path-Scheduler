"""
What people say to each other (DECISIONS.md D409): a heart on a comment and an answer under it, a name
in some words, who a session was spent with, a challenge between two. What must hold: nobody is named,
asked or challenged but by somebody they follow, nor once they said no to it; each stands only by their
own yes, and a no is told to nobody; what is private stays so; and all of it goes with the one it is of.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service, social, talk
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 9, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def _plan(where) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(where, sub)
    return sub


def _follow(where, follower, followed):
    service.follow(where, follower.token, service.profile_of(where, followed.token)["handle"])
    service.answer_follow(
        where, followed.token, service.profile_of(where, follower.token)["handle"], accept=True
    )


def _post(where, sub, visibility="everyone", now=NOW, **extra) -> social.Post:
    form = {"course": "Algebra 3", "effort": "6", "progress": "4", "minutes": "50", "visibility": visibility}
    return service.log_session(where, sub, {**form, **extra}, now=now)[1]


def _timed(where, sub, began: datetime, minutes: int) -> None:
    data = {"course": "Algebra 3", "minutes": str(minutes), "timed": True, "started": began.isoformat()}
    data |= {"title": "", "note": "", "kept": True}
    ends = began + timedelta(minutes=minutes)
    social.create_post(
        Store(where), sub.token, "session", day="2026-09-29", visibility="me", data=data, now=ends
    )


@pytest.fixture
def three(tmp_path):
    """Ada and Cleo follow each other; Bob is at the same university and follows neither."""
    ada, bob, cleo = (_plan(tmp_path) for _ in range(3))
    for sub, handle in ((ada, "ada"), (bob, "bob"), (cleo, "cleo.l")):
        form = {"handle": handle, "university": "Université Lyon 1", "programme": "L2", "old_enough": "1"}
        service.save_profile(tmp_path, sub.token, form)
    _follow(tmp_path, cleo, ada)
    _follow(tmp_path, ada, cleo)
    return tmp_path, ada, bob, cleo


# -- names --------------------------------------------------------------------------


def test_a_name_is_read_as_people_write_it():
    assert talk.handles_in("Hi @Cleo.L, ask @ada. And @ada again") == ["cleo.l", "ada"]
    assert talk.handles_in("me@school.eu, https://x.org/@ada, a/@bob, @ab, @") == []
    links = {"cleo.l": "Cleo.L"}
    assert talk.parts("Hi @cleo.l! @ada?", links) == [("Hi ", ""), ("@cleo.l", "Cleo.L"), ("! @ada?", "")]
    assert talk.parts("", links) == [] and talk.parts("@Cleo.L", links) == [("@Cleo.L", "Cleo.L")]


def test_only_who_they_follow_names_them_and_only_if_they_let_them(three):
    where, ada, bob, cleo = three
    store = Store(where)
    assert talk.may_name(store, ada.token, cleo.token) and not talk.may_name(store, bob.token, cleo.token)
    assert not talk.may_name(store, ada.token, ada.token)
    assert [p["handle"] for p in service.nameable_view(where, ada.token)] == ["cleo.l"]
    assert service.nameable_view(where, bob.token) == []
    post = _post(where, ada, note="With @Cleo.L and @bob on sheet 2")
    told = lambda sub: [x[0] for x in talk.happened_since(store, sub.token, NOW - DAY)]  # noqa: E731
    assert (
        told(cleo) == ["named"] and told(bob) == []
    )  # Bob does not follow Ada: her words name nobody to him
    # Saved again, or named twice, they are told once.
    assert talk.name_people(store, post, "@cleo.l @cleo.l", now=NOW) == []
    service.set_named_ok(where, cleo.token, False)
    assert service.nameable_view(where, ada.token) == []
    service.add_comment(where, ada.token, post.id, "@Cleo.L?", now=NOW)
    assert told(cleo) == ["named"]
    # What the reader may open is a link, whoever wrote it: Bob sees who Cleo is.
    view = service.post_view(where, bob, post.id, NOW)
    assert view["post"]["names"] == {"cleo.l": "cleo.l", "bob": "bob"}
    assert view["comments"][0]["said"] == [("@Cleo.L", "cleo.l"), ("?", "")]


def test_words_nobody_sees_name_nobody_until_they_are_shown(three):
    where, ada, _bob, cleo = three
    store = Store(where)
    post = _post(where, ada, "me", note="@cleo.l explained it to me")
    assert talk.happened_since(store, cleo.token, NOW - DAY) == []
    service.set_post_visibility(where, ada.token, post.id, "followers")
    assert [x[0] for x in talk.happened_since(store, cleo.token, NOW - DAY)] == ["named"]
    service.set_post_visibility(where, ada.token, post.id, "me")
    assert talk.happened_since(store, cleo.token, NOW - DAY) == []  # out of sight again


# -- comments -----------------------------------------------------------------------


def test_an_answer_stands_under_its_comment_one_step_in(three):
    where, ada, bob, cleo = three
    post = _post(where, ada)
    first = service.add_comment(where, cleo.token, post.id, "How did it go?", now=NOW)
    second = service.add_comment(
        where, ada.token, post.id, "Well!", answers=first, now=NOW + timedelta(minutes=1)
    )
    service.add_comment(where, bob.token, post.id, "Same", answers=second, now=NOW + timedelta(minutes=2))
    other = service.add_comment(where, bob.token, post.id, "Alone", now=NOW + timedelta(minutes=3))
    view = service.post_view(where, cleo, post.id, NOW, answering=second)
    assert [(c["body"], [a["body"] for a in c["answers"]]) for c in view["comments"]] == [
        ("How did it go?", ["Well!", "Same"]),
        ("Alone", []),
    ]
    assert view["said"] == 4 and view["answering"]["body"] == "Well!"
    assert service.post_view(where, cleo, post.id, NOW, answering="nope")["answering"] is None
    kinds = [x[0] for x in talk.happened_since(Store(where), cleo.token, NOW - DAY)]
    assert kinds == ["answered", "answered"]  # Cleo's comment was answered, by Ada and by Bob
    with pytest.raises(service.InvalidInput, match="this comment"):
        service.add_comment(where, ada.token, _post(where, ada).id, "Elsewhere", answers=other)
    # What answers a comment that goes stays, on its own: it is somebody else's words.
    service.delete_comment(where, cleo.token, first)
    left = service.post_view(where, cleo, post.id, NOW)["comments"]
    assert [(c["body"], c["answers"]) for c in left] == [("Well!", []), ("Same", []), ("Alone", [])]


def test_a_heart_is_one_a_person_and_never_ones_own(three):
    where, ada, bob, cleo = three
    post = _post(where, ada)
    comment = service.add_comment(where, cleo.token, post.id, "Nice", now=NOW)
    seen = lambda sub: service.post_view(where, sub, post.id, NOW)["comments"][0]  # noqa: E731
    assert service.like_comment(where, ada.token, comment, NOW) == (True, post.id)
    service.like_comment(where, bob.token, comment, NOW)
    assert (seen(ada)["likes"], seen(ada)["liked"], seen(cleo)["liked"]) == (2, True, False)
    with pytest.raises(service.InvalidInput, match="your own"):
        service.like_comment(where, cleo.token, comment, NOW)
    lines = [x["says"] for x in service.community_news(where, cleo, NOW)["lines"]]
    assert "accepted" in lines[0] and lines[1:] == ["@ada and 1 more like your comment"]
    assert service.like_comment(where, bob.token, comment, NOW) == (False, post.id)
    service.block(where, cleo.token, "ada")
    assert seen(cleo)["likes"] == 0 if service.post_view(where, cleo, post.id, NOW) else True
    with pytest.raises(service.InvalidInput, match="this comment"):
        service.like_comment(where, ada.token, comment, NOW)
    service.delete_comment(where, cleo.token, comment)
    with closing(sqlite3.connect(Store(where).path)) as db:
        assert db.execute("SELECT COUNT(*) FROM comment_likes").fetchone() == (0,)


# -- with ---------------------------------------------------------------------------


def test_who_was_there_is_on_the_session_by_their_own_yes(three):
    where, ada, bob, cleo = three
    store = Store(where)
    post = _post(where, ada, **{"with": ",cleo.l,bob"})  # Bob cannot be asked: he does not follow Ada
    mates = lambda sub: [  # noqa: E731
        (m["handle"], m["asked"]) for m in service.post_view(where, sub, post.id, NOW)["post"]["mates"]
    ]
    assert mates(ada) == mates(cleo) == [("cleo.l", True)] and mates(bob) == []
    (ask,) = service.asks_view(where, cleo, NOW)["with"]
    assert (ask["post"], ask["who"]["handle"], ask["course"]) == (post.id, "ada", "Algebra 3")
    # Its tab counts it, beside Ada's yes to being followed, and its page asks it until it is answered.
    assert service.community_count(where, cleo, NOW) == 2
    assert len(service.community_news(where, cleo, NOW)["lines"]) == 1
    service.answer_with(where, cleo.token, post.id, True, NOW)
    assert mates(bob) == [("cleo.l", False)] and not service.asks_view(where, cleo, NOW)["with"]
    assert [x[0] for x in talk.happened_since(store, ada.token, NOW - DAY)] == ["with_yes"]
    assert post.id in [p["id"] for p in service.person_view(where, bob, "cleo.l", NOW)["posts"]]
    # A no, now or later, is told to nobody: to its author she is still somebody asked, and not asked twice.
    service.answer_with(where, cleo.token, post.id, False, NOW)
    assert mates(bob) == mates(cleo) == [] and mates(ada) == [("cleo.l", True)]
    assert talk.say_with(store, ada.token, post, ["cleo.l"], NOW) == []
    with pytest.raises(service.InvalidInput, match="this request"):
        service.answer_with(where, bob.token, post.id, True, NOW)


def test_a_session_kept_for_oneself_asks_nobody(three):
    where, ada, _bob, cleo = three
    post = _post(where, ada, "me", **{"with": "cleo.l"})
    assert service.asks_view(where, cleo, NOW)["with"] == []
    assert service.community_count(where, cleo, NOW) == 1  # Ada's yes to being followed, alone
    service.set_post_visibility(where, ada.token, post.id, "followers")
    assert [x["post"] for x in service.asks_view(where, cleo, NOW)["with"]] == [post.id]


# -- challenges ---------------------------------------------------------------------


def test_a_challenge_counts_what_each_timed_in_its_week(three):
    where, ada, bob, cleo = three
    with pytest.raises(service.InvalidInput, match="@bob"):
        service.challenge(where, ada.token, "bob", 120, NOW)
    with pytest.raises(service.InvalidInput, match="how many minutes"):
        service.challenge(where, ada.token, "cleo.l", "lots", NOW)
    service.challenge(where, ada.token, "cleo.l", "120", NOW)
    with pytest.raises(service.InvalidInput, match="already"):
        service.challenge(where, cleo.token, "ada", 60, NOW)
    card = lambda sub, now=NOW: service.asks_view(where, sub, now)["challenges"][0]  # noqa: E731
    assert (card(ada)["state"], card(cleo)["state"]) == ("sent", "asks") and "me" not in card(cleo)
    assert service.asks_view(where, bob, NOW)["challenges"] == []
    _timed(where, cleo, NOW - timedelta(hours=3), 90)  # before the yes: not of it
    yes = NOW + timedelta(hours=1)
    service.answer_challenge(where, cleo.token, card(cleo)["id"], True, yes)
    _timed(where, cleo, yes + timedelta(hours=1), 70)
    _timed(where, cleo, yes + timedelta(hours=5), 60)
    _timed(where, ada, yes + DAY, 30)
    _post(where, ada, "me", now=yes + DAY, minutes="300")  # typed by hand: no timer saw it
    later = yes + 2 * DAY
    mine, hers = card(ada, later), card(cleo, later)
    assert mine["me"] == hers["them"] == {"time": "30 min", "full": 25}
    assert mine["them"] == {"time": "2 h 10", "full": 100}
    assert (mine["state"], mine["first"], hers["first"], mine["both"], mine["days_left"]) == (
        "on",
        False,
        True,
        False,
        5,
    )
    _timed(where, ada, yes + 7 * DAY + timedelta(hours=1), 200)  # after its end
    over = card(ada, yes + 7 * DAY + timedelta(hours=6))
    assert (over["state"], over["both"], over["me"]["full"]) == ("over", False, 25)
    assert service.asks_view(where, ada, yes + 11 * DAY)["challenges"] == []  # gone by itself


def test_a_challenge_not_taken_is_told_to_nobody(three):
    where, ada, _bob, cleo = three
    service.challenge(where, ada.token, "cleo.l", 60, NOW)
    (asked,) = service.asks_view(where, cleo, NOW)["challenges"]
    service.answer_challenge(where, cleo.token, asked["id"], False, NOW)
    assert service.asks_view(where, cleo, NOW)["challenges"] == []
    (sent,) = service.asks_view(where, ada, NOW)["challenges"]
    assert sent["state"] == "sent"
    with pytest.raises(service.InvalidInput, match="this challenge"):
        service.answer_challenge(where, cleo.token, asked["id"], True, NOW)
    service.end_challenge(where, ada.token, sent["id"])
    assert service.asks_view(where, ada, NOW)["challenges"] == []


def test_a_block_ends_what_was_between_two(three):
    where, ada, _bob, cleo = three
    post = _post(where, ada, **{"with": "cleo.l"})
    service.answer_with(where, cleo.token, post.id, True, NOW)
    service.challenge(where, ada.token, "cleo.l", 60, NOW)
    service.block(where, cleo.token, "ada")
    assert service.post_view(where, ada, post.id, NOW)["post"]["mates"] == []
    assert service.asks_view(where, ada, NOW)["challenges"] == []
    assert not talk.may_name(Store(where), ada.token, cleo.token)


# -- told, and taken away -----------------------------------------------------------


def test_one_notice_says_the_newest_and_says_it_once(three):
    where, ada, _bob, cleo = three
    store = Store(where)
    _post(where, ada, note="@cleo.l was right", **{"with": "cleo.l"})
    service.challenge(where, ada.token, "cleo.l", 300, NOW + timedelta(minutes=1))
    now = NOW + timedelta(minutes=5)
    ((key, payload, seen),) = service._nudge_talk(store, cleo, now)
    assert key.startswith("push-talk-challenged-") and payload["title"] == "@ada challenges you"
    assert payload["body"] == "5 h of Focus each, in the week from your yes."
    assert payload["url"] == f"/p/{cleo.token}/community" and len(seen) == 3
    for mark in seen:
        assert service._reminders.claim(store, cleo.token, mark, now)
    assert service._nudge_talk(store, cleo, now) == []


def test_a_copy_of_ones_data_has_it_and_leaving_takes_it_away(three):
    where, ada, bob, cleo = three
    post = _post(where, ada, note="@cleo.l", **{"with": "cleo.l"})
    comment = service.add_comment(where, bob.token, post.id, "Nice", now=NOW)
    service.add_comment(where, cleo.token, post.id, "@ada, yes", answers=comment, now=NOW)
    service.like_comment(where, cleo.token, comment, NOW)
    service.challenge(where, ada.token, "cleo.l", 60, NOW)
    copy = service.export_data(where, cleo.token, NOW)
    assert len(copy["comment_likes"]) == 1 and [x["handle"] for x in copy["names"]] == ["ada", "ada"]
    assert copy["studied_with"][0]["direction"] == "they say with you"
    assert copy["challenges"][0]["direction"] == "challenged you"
    service.leave_network(where, cleo.token)
    tables = ("comment_likes", "names", "companions", "focus_challenges")
    with closing(sqlite3.connect(Store(where).path)) as db:
        assert [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables] == [0, 0, 0, 0]


# -- the pages ----------------------------------------------------------------------


@pytest.fixture
def web(three):
    where, *people = three
    with TestClient(create_app(Config(store=where, clock=lambda: NOW, background=False))) as client:
        yield (client, where, *people)


def test_the_pages_say_it_and_work_without_scripts(web):
    client, where, ada, bob, cleo = web
    post = _post(where, ada, note="Thanks @cleo.l", **{"with": "cleo.l"})
    a, b, c = (f"/p/{sub.token}" for sub in (ada, bob, cleo))
    page = client.get(f"{c}/post/{post.id}").text
    assert f'<a class="named" href="{c}/u/cleo.l">@cleo.l</a>' in page and "Yes, I was there" in page
    assert "Yes, I was there" not in client.get(f"{b}/post/{post.id}").text
    assert "Yes, I was there" in client.get(f"{c}/community").text
    there = client.post(f"{c}/post/{post.id}/with", data={"there": "1", "next": f"{c}/community"})
    assert there.status_code == 200 and "Yes, I was there" not in there.text
    assert f'With <a href="{b}/u/cleo.l">@cleo.l</a>' in client.get(f"{b}/post/{post.id}").text
    # A comment, its answer by the page's own address, its heart.
    client.post(f"{c}/post/{post.id}/comments", data={"body": "Any time!", "kind": "comment"})
    said = service.post_view(where, ada, post.id, NOW)["comments"][0]["id"]
    page = client.get(f"{a}/post/{post.id}?answer={said}").text
    assert f'name="answers" value="{said}"' in page and "Replying to" in page
    client.post(f"{a}/post/{post.id}/comments", data={"body": "Tomorrow?", "answers": said})
    liked = client.post(f"{a}/comments/{said}/like")
    assert 'class="heart given" aria-pressed="true"' in liked.text and 'class="said-under"' in liked.text
    refused = client.post(f"{c}/comments/{said}/like")
    assert refused.status_code == 400 and "your own" in refused.text
    # Who can be named, and nothing more of them.
    assert client.get(f"{a}/names.json").json() == [
        {
            "handle": "cleo.l",
            "initial": "C",
            "hue": client.get(f"{a}/names.json").json()[0]["hue"],
            "university": "Université Lyon 1",
        }
    ]
    assert client.get("/p/nobody/names.json").status_code == 404


def test_a_challenge_from_a_persons_page_to_the_communitys(web):
    client, where, ada, bob, cleo = web
    a, b, c = (f"/p/{sub.token}" for sub in (ada, bob, cleo))
    assert "Challenge @cleo.l" in client.get(f"{a}/u/cleo.l").text
    assert "Challenge @cleo.l" not in client.get(f"{b}/u/cleo.l").text
    sent = client.post(f"{a}/challenge", data={"handle": "cleo.l", "minutes": "120"})
    assert "You challenged @cleo.l" in sent.text and "Challenge sent" in sent.text
    assert client.post(f"{b}/challenge", data={"handle": "cleo.l", "minutes": "120"}).status_code == 400
    page = client.get(f"{c}/community").text
    assert "@ada challenges you" in page and "2 h of Focus each, in the week from your yes." in page
    (asked,) = service.asks_view(where, cleo, NOW)["challenges"]
    on = client.post(f"{c}/challenge/{asked['id']}", data={"answer": "yes"}).text
    assert "You and @ada" in on and "7 days left" in on and "<rect" in on
    assert "You and @cleo.l" in client.get(f"{a}/u/cleo.l").text
    ended = client.post(f"{a}/challenge/{asked['id']}", data={"answer": "end"}).text
    assert "You and @cleo.l" not in ended


def test_who_was_there_is_asked_where_a_session_is_written_down(web):
    client, where, ada, bob, cleo = web
    page = client.get(f"/p/{ada.token}/log?new=1").text
    assert "Who was there?" in page and 'name="with" value="cleo.l"' in page
    assert "Who was there?" not in client.get(f"/p/{bob.token}/log?new=1").text  # nobody follows Bob
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "new": "1"}
    client.post(f"/p/{ada.token}/log", data={**form, "visibility": "everyone", "with": ["", "cleo.l"]})
    assert len(service.asks_view(where, cleo, NOW)["with"]) == 1


def test_the_profile_turns_it_off_and_the_privacy_page_says_it(web):
    client, where, _ada, _bob, cleo = web
    c = f"/p/{cleo.token}"
    assert 'name="named" value="1" checked' in client.get(f"{c}/profile").text
    form = {"handle": "cleo.l", "university": "Université Lyon 1", "old_enough": "1"}
    client.post(f"{c}/profile", data=form)
    assert not service.named_ok(where, cleo.token)
    assert 'name="named" value="1" checked' not in client.get(f"{c}/profile").text
    assert "A no is told to nobody." in client.get("/privacy").text
