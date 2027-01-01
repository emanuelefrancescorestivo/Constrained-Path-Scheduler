"""
Spark in the feed (DECISIONS.md D290), a post's rewards opened (D301) and the people followed invited
into a group (D301).

What must hold. Spark asks "How is {course} going?" every `SPARK_CHECKIN_EVERY` days, never on a plan's
first two days, the next exam's course first and then one not asked lately; the answer is kept in the plan
for the student alone, and Spark's reply leads to what helps (the classmates and the methods when it is
hard). "Not now" puts the question off to the next round. Spark's tip is never one Today already shows;
with tips off, neither a tip nor the week's note comes from Spark. A session post's rewards list each
reward of focus reached, the goal's marked, and the badges its author earned that day that the reader may
see: none from a followers-only badge to someone who does not follow. A group lists the people its member
follows, not already in it or invited, never across a block; one invited leaves the list for the members'
invited.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from cps import i18n, service, social, tips
from cps.web import covers, pairs
from tests.test_news import EXAMPLES, _web

MADE = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)  # a Monday


def _plan(root: Path, made: datetime = MADE) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[
            service.SubjectSpec("Algebra 3", date(2027, 1, 20), familiarity=3),
            service.SubjectSpec("Physics 2", date(2027, 1, 12), familiarity=3),
        ],
        start=made.date(),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=made,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(root, sub)
    return sub


def _person(root: Path, handle: str) -> service.Subscription:
    sub = _plan(root)
    social.set_profile(
        service._store(root),
        sub.token,
        handle=handle,
        university="PSL",
        programme="",
        old_enough=True,
        now=MADE,
    )
    return service.load_subscription(root, sub.token)


def test_spark_asks_every_few_days_the_next_exam_first_and_its_reply_leads_somewhere(tmp_path):
    sub = _plan(tmp_path)
    assert service.spark_checkin(sub, MADE + timedelta(days=1)) is None  # not on the first two days
    day = MADE + timedelta(days=2)
    asked = service.spark_checkin(sub, day)
    assert asked == {"course": "Physics 2", "answered": None}  # the next exam's course

    sub = service.answer_spark(sub, "Physics 2", "hard", day)
    told = service.spark_checkin(sub, day)
    assert told is not None and told["answered"] == "hard" and told["mood"] == "wave"
    hrefs = [link["href"] for link in told["links"]]
    assert hrefs == ["/courses/1#classmates", "/methods"]
    assert sub.options["spark_checkins"] == [{"day": "2026-10-07", "course": "Physics 2", "mood": "hard"}]

    for later in range(1, service.SPARK_CHECKIN_EVERY):
        assert service.spark_checkin(sub, day + timedelta(days=later)) is None
    again = service.spark_checkin(sub, day + timedelta(days=service.SPARK_CHECKIN_EVERY))
    assert again == {"course": "Algebra 3", "answered": None}  # not the course asked last round

    good = service.spark_checkin(service.answer_spark(sub, "Algebra 3", "good", day), day)
    assert good is not None and good["links"] == [
        {"href": "/courses/0#path", "label": "Your path to the exam"}
    ]
    okay = service.spark_checkin(service.answer_spark(sub, "Algebra 3", "okay", day), day)
    assert okay is not None and okay["links"][0]["href"] == "/play/quiz?course=Algebra%203"


def test_not_now_puts_the_question_off_and_a_wrong_answer_is_refused(tmp_path):
    sub = _plan(tmp_path)
    day = MADE + timedelta(days=3)
    put_off = service.answer_spark(sub, "Physics 2", "later", day)
    assert service.spark_checkin(put_off, day) == {"course": "Physics 2", "answered": "later"}
    assert service.spark_checkin(put_off, day + timedelta(days=1)) is None
    with pytest.raises(service.InvalidInput):
        service.answer_spark(sub, "Physics 2", "fine", day)
    with pytest.raises(service.InvalidInput):
        service.answer_spark(sub, "Chemistry", "good", day)


def test_spark_s_tip_is_never_one_today_shows_and_none_comes_with_tips_off(tmp_path):
    sub = _plan(tmp_path)
    day = MADE + timedelta(days=2)
    first = next(s for s in service.spark_feed(sub, day) if s["kind"] == "tip")
    assert first["sources"] and first["strength_label"] and first["at"] == service.SPARK_AT["tip"]
    other = next(s for s in service.spark_feed(sub, day, besides=[first["key"]]) if s["kind"] == "tip")
    assert other["key"] != first["key"]
    off = service.set_tips(sub, "off")
    assert [s["kind"] for s in service.spark_feed(off, day)] == ["checkin"]  # the note under More, as before


@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_a_tip_in_the_feed_says_whole_sentences_that_stand_alone(lang):
    """D310: whole sentences, as many as it takes to say what was found, never "than a low..."; and
    none that leans on another tip of the tips page ("that review")."""
    with i18n.use(lang):
        for tip in tips.TIPS:
            why, says = i18n._(tip.why), service._opening(i18n._(tip.why))
            assert why.startswith(says) and says[-1] in ".!?", tip.key
            assert says == why or (len(says) >= service.SPARK_SAYS and why[len(says)] == " "), tip.key
    assert not [t.key for t in tips.TIPS if "that review" in t.why]


def test_spark_s_tip_has_its_picture_and_leads_to_its_screen(tmp_path):
    """D310 (the owner: "should spark share thought with the image directly from the study tips page?"). Since
    D404 the page has the tip on one screen with two drawings of its own; the post keeps its scene."""
    sub = _person(tmp_path, "ada")
    day = MADE + timedelta(days=2, hours=3)
    web = _web(tmp_path, day)
    today = unescape(web.get(f"/p/{sub.token}").text)
    post = today[today.index("spark-tip") :]
    post = post[: post.index("</article>")]
    key = re.search(r"#tip-([a-z-]+)", post).group(1)
    page = unescape(
        web.get(f"/p/{sub.token}/tips?topic={next(t.topic for t in tips.TIPS if t.key == key)}").text
    )
    assert str(covers.cover(key)) in post
    assert f'id="tip-{key}"' in page and str(pairs.picture(key, True)) in page
    # The picture and the title lead to the tip; only the title is a stop for a keyboard.
    assert post.count(f"#tip-{key}") == 3 and post.count('tabindex="-1" aria-hidden="true"') == 1
    assert 'class="strength strength-' in post and " style=" not in post


def test_today_shows_spark_in_the_feed_and_takes_the_answer_in_place(tmp_path):
    sub = _person(tmp_path, "ada")
    day = MADE + timedelta(days=2, hours=3)
    web = _web(tmp_path, day)
    today = unescape(web.get(f"/p/{sub.token}").text)
    assert 'id="spark-checkin"' in today and "How is Physics 2 going?" in today
    assert "spark-tip" in today and f"/p/{sub.token}/tips?topic=" in today
    answered = web.post(
        f"/p/{sub.token}/spark", data={"course": "Physics 2", "mood": "okay"}, follow_redirects=False
    )
    assert answered.status_code == 303 and answered.headers["location"].endswith("#spark-checkin")
    today = unescape(web.get(f"/p/{sub.token}").text)
    assert "That is normal halfway." in today and "/play/quiz?course=Physics%202" in today
    assert 'value="okay"' not in today  # asked once


def _session(root: Path, author: service.Subscription, visibility: str) -> social.Post:
    return social.create_post(
        service._store(root),
        author.token,
        "session",
        day="2026-10-07",
        visibility=visibility,
        data={
            "course": "Algebra 3",
            "minutes": 95,
            "effort": 6,
            "progress": 4,
            "timed": True,
            "checked": True,
            "goal": 90,
        },
        now=MADE + timedelta(days=2),
    )


def test_a_session_s_rewards_list_each_reward_and_the_badges_the_reader_may_see(tmp_path):
    where = service._store(tmp_path)
    ada, bo, cy = (_person(tmp_path, h) for h in ("ada", "boris", "cyril"))
    social.ask_to_follow(where, bo.token, ada.token, now=MADE)
    social.answer_request(where, ada.token, bo.token, True, now=MADE)
    post = _session(tmp_path, ada, "everyone")
    social.create_post(
        where,
        ada.token,
        "badge",
        day="2026-10-07",
        visibility="followers",
        data={"key": "streak-2"},
        now=MADE,
    )
    now = MADE + timedelta(days=2, hours=4)
    zone = service._zone("Europe/Paris")
    seen = service._cards(where, bo.token, [post], now, zone)[0]
    assert [(r["label"], r["goal"]) for r in seen["reward_list"]] == [
        ("30 min", False),
        ("1 h", False),
        ("1 h 30", True),
    ]
    assert seen["rewards"] == 3 and [b["name"] for b in seen["badges_day"]] == ["On a roll"]
    stranger = service._cards(where, cy.token, [post], now, zone)[0]
    assert stranger["badges_day"] == []  # a followers-only badge, and cyril does not follow

    page = unescape(_web(tmp_path, now).get(f"/p/{bo.token}/post/{post.id}").text)
    assert "What @ada earned that day" in page and "Goal reached: 1 h 30 of focus." in page
    assert "Aim for the same: study like this" in page


def test_a_group_lists_the_people_followed_each_a_tap_from_an_invitation(tmp_path):
    where = service._store(tmp_path)
    ada, bo, cy, di = (_person(tmp_path, h) for h in ("ada", "boris", "cyril", "dina"))
    for other in (bo, cy, di):
        social.ask_to_follow(where, ada.token, other.token, now=MADE)
        social.answer_request(where, other.token, ada.token, True, now=MADE)
    service.block(tmp_path, ada.token, "dina")
    group = social.create_group(where, ada.token, "Algebra", 10, now=MADE)
    view = service.group_view(tmp_path, ada, group.id, MADE)
    assert view is not None and [p["handle"] for p in view["suggest"]] == ["boris", "cyril"]

    web = _web(tmp_path, MADE + timedelta(hours=1))
    page = unescape(web.get(f"/p/{ada.token}/groups/{group.id}").text)
    assert "People you follow" in page and "Invite @boris" in page and "@dina" not in page
    web.post(f"/p/{ada.token}/groups/{group.id}/invite", data={"handle": "boris"})
    view = service.group_view(tmp_path, ada, group.id, MADE)
    assert view is not None and [p["handle"] for p in view["suggest"]] == ["cyril"]
    assert [p["handle"] for p in view["invited"]] == ["boris"]
