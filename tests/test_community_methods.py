"""
Study methods from the community (DECISIONS.md D229): a student writes a session's shape in the
app's own (D225) and shares it as a post. What must hold: a method has a name and two to five
steps, each with its minutes, and keeps no photos; it reaches whom its author chose, as a post
does, and never across a block; it is marked helpful by others, not by its author; it is reported
as a post is, and hidden once three people did; Focus follows its steps while the student may see
it, and the diary keeps it as the session's method; the methods page lists the ones the student
may see, the most marked helpful first; the diary does not list it as a day's work; the pages work
without their scripts, in every language.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service, social
from cps.i18n import use

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
FORM = {
    "name": "Two passes and a test",
    "step_name_0": "First pass",
    "step_minutes_0": "20",
    "step_what_0": "Read the chapter once, slowly.",
    "step_name_1": "Self-test",
    "step_minutes_1": "15",
    "step_what_1": "Answer last week's questions without notes.",
    "step_name_2": "",  # rows left empty are skipped
    "step_minutes_2": "",
    "why": "I remember more when the test comes last.",
    "visibility": "everyone",
}


def _plan(where, handle=None):
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=START,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(where, sub)
    if handle:
        form = {"handle": handle, "university": "University of Bologna", "year": "2", "old_enough": "1"}
        service.save_profile(where, sub.token, form, tz=sub.options["tz"])
    return sub


def test_a_method_has_a_name_and_two_to_five_steps_each_with_its_minutes(tmp_path):
    ada = _plan(tmp_path, "ada")
    post = service.share_method(tmp_path, ada, FORM, now=START)
    assert post.kind == "method" and post.visibility == "everyone"
    assert post.data["name"] == "Two passes and a test"
    assert [(s["name"], s["minutes"]) for s in post.data["steps"]] == [("First pass", 20), ("Self-test", 15)]
    assert post.data["why"] == "I remember more when the test comes last."
    one = {**FORM, "step_name_1": ""}
    with pytest.raises(service.InvalidInput, match="from 2 to 5 steps"):
        service.share_method(tmp_path, ada, one, now=START)
    with pytest.raises(service.InvalidInput):
        service.share_method(tmp_path, ada, {**FORM, "step_minutes_0": "0"}, now=START)
    with pytest.raises(service.InvalidInput):
        service.share_method(tmp_path, ada, {**FORM, "step_minutes_0": "121"}, now=START)
    with pytest.raises(service.InvalidInput):
        service.share_method(tmp_path, ada, {**FORM, "name": ""}, now=START)
    with pytest.raises(social.SocialError, match="no photos"):
        social.create_post(
            service._store(tmp_path),
            ada.token,
            "method",
            day="2026-09-28",
            visibility="me",
            data={"name": "x", "steps": post.data["steps"]},
            photos=[b"\xff\xd8"],
        )
    with pytest.raises(social.SocialError):  # a method is not shared with a study group
        social.create_post(
            service._store(tmp_path),
            ada.token,
            "method",
            day="2026-09-28",
            visibility="group",
            data={"name": "x", "steps": post.data["steps"]},
        )


def test_without_a_handle_a_method_is_kept_for_oneself(tmp_path):
    sub = _plan(tmp_path)
    kept = service.share_method(tmp_path, sub, {**FORM, "visibility": ""}, now=START)
    assert kept.visibility == "me"
    with pytest.raises(service.InvalidInput, match="handle"):
        service.share_method(tmp_path, sub, FORM, now=START)


def test_it_reaches_whom_its_author_chose_and_is_marked_helpful_by_others(tmp_path):
    ada, bea, cleo = _plan(tmp_path, "ada"), _plan(tmp_path, "bea"), _plan(tmp_path, "cleo")
    where = service._store(tmp_path)
    shared = service.share_method(tmp_path, ada, FORM, now=START)
    friends = service.share_method(tmp_path, ada, {**FORM, "visibility": "followers"}, now=START)
    mine = service.share_method(tmp_path, ada, {**FORM, "visibility": "me"}, now=START)
    service.follow(tmp_path, bea.token, "ada")
    service.answer_follow(tmp_path, ada.token, "bea", accept=True)
    seen = {p.id for p in social.methods_for(where, bea.token)}
    assert seen == {shared.id, friends.id}
    assert {p.id for p in social.methods_for(where, cleo.token)} == {shared.id}
    assert {p.id for p in social.methods_for(where, ada.token)} == {shared.id, friends.id, mine.id}
    # Explore's filter finds methods, as it finds each kind.
    assert [p.id for p in social.feed_explore(where, cleo.token, kind="method")] == [shared.id]
    social.toggle_kudos(where, bea.token, shared)
    with pytest.raises(social.SocialError, match="others mark your method helpful"):
        social.toggle_kudos(where, ada.token, shared)
    service.block(tmp_path, cleo.token, "ada")
    assert social.methods_for(where, cleo.token) == []


def test_it_is_reported_as_a_post_and_hidden_once_three_people_did(tmp_path):
    ada = _plan(tmp_path, "ada")
    readers = [_plan(tmp_path, h) for h in ("bea", "cleo", "dan")]
    post = service.share_method(tmp_path, ada, FORM, now=START)
    view = service.report_view(tmp_path, readers[0], "post", post.id)
    assert view["summary"] == "Two passes and a test"
    with pytest.raises(service.InvalidInput):
        service.report(tmp_path, ada.token, "post", post.id, "spam")  # not one's own
    hidden = [service.report(tmp_path, r.token, "post", post.id, "spam") for r in readers]
    assert hidden == [False, False, True]
    where = service._store(tmp_path)
    assert social.methods_for(where, readers[0].token) == []
    assert service.method_of(service.SHARED_METHOD_PREFIX + post.id, tmp_path, readers[0]) is None
    # Its author still sees it, said hidden while it is reviewed.
    assert [p.id for p in social.methods_for(where, ada.token)] == [post.id]
    # The owner's queue says what was reported: its name, its steps and why.
    queued = service.moderation_view(tmp_path)
    assert [q["title"] for q in queued] == ["Two passes and a test"]
    assert "First pass (20 min): Read the chapter once, slowly." in queued[0]["text"]
    assert "the test comes last" in queued[0]["text"] and queued[0]["hidden"]


def test_focus_follows_its_steps_and_the_diary_keeps_it_as_the_session_method(tmp_path):
    ada, bea = _plan(tmp_path, "ada"), _plan(tmp_path, "bea")
    post = service.share_method(tmp_path, ada, FORM, now=START)
    key = service.SHARED_METHOD_PREFIX + post.id
    shared = service.method_of(key, tmp_path, bea)
    assert shared["name"] == "Two passes and a test" and shared["shared"] and shared["minutes"] == 35
    assert service.method_of(key) is None  # a student's method needs who asks
    sub = service.start_focus(bea, "Algebra 3", goal=45, method=key, shared=shared, now=START)
    focus = sub.options["focus"]
    assert focus["method"] == key and focus["aim"] == "Two passes and a test"
    assert [s["text"] for s in focus["steps"]] == ["First pass · 20 min", "Self-test · 15 min"]
    assert focus["steps"][1]["what"] == "Answer last week's questions without notes."
    # Another method's words do not stand in for the key asked.
    other = service.start_focus(bea, "Algebra 3", method="c-somethingelse", shared=shared, now=START)
    assert other.options["focus"]["method"] == "" and other.options["focus"]["steps"] == []
    sub = service.finish_focus(sub, now=START + timedelta(minutes=36))
    form = {"effort": "5", "progress": "3", "visibility": "me"}
    sub, logged = service.log_session(tmp_path, sub, form, now=START + timedelta(minutes=37))
    assert logged.data["method"] == key
    view = service.methods_view(tmp_path, sub, START + timedelta(hours=1))
    assert [c["method"]["used"] for c in view["shared"]] == [1]


def test_the_methods_page_lists_the_most_helpful_first_and_the_diary_leaves_them_out(tmp_path):
    ada, bea = _plan(tmp_path, "ada"), _plan(tmp_path, "bea")
    where = service._store(tmp_path)
    first = service.share_method(tmp_path, ada, {**FORM, "name": "First"}, now=START)
    second = service.share_method(tmp_path, ada, {**FORM, "name": "Second"}, now=START + timedelta(minutes=1))
    third = service.share_method(tmp_path, ada, {**FORM, "name": "Third"}, now=START + timedelta(minutes=2))
    social.toggle_kudos(where, bea.token, first)
    view = service.methods_view(tmp_path, bea, START + timedelta(hours=1))
    assert [c["id"] for c in view["shared"]] == [first.id, third.id, second.id]  # helpful, then newest
    assert view["yours"] == 0 and service.methods_view(tmp_path, ada, START)["yours"] == 3
    assert service.activities_view(tmp_path, ada, START + timedelta(hours=1))["weeks"] == []


@pytest.mark.parametrize("lang", ["en", "fr", "it", "es"])
def test_the_pages_without_their_scripts(tmp_path, lang):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    ada = _plan(tmp_path, "ada")
    bea = service.set_language(_plan(tmp_path, "bea"), lang, now=START)
    service.save_subscription(tmp_path, bea)
    at = START + timedelta(hours=2)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    client = TestClient(create_app(config))
    form = client.get(f"/p/{ada.token}/methods/new").text
    assert 'name="step_name_4"' in form and 'name="why"' in form
    answer = client.post(f"/p/{ada.token}/methods/new", data=FORM, follow_redirects=False)
    assert answer.status_code == 303 and "saved=method" in answer.headers["location"]
    post_id = answer.headers["location"].split("/post/")[1].split("?")[0]
    refused = client.post(f"/p/{ada.token}/methods/new", data={**FORM, "step_name_1": ""})
    assert refused.status_code == 400 and 'value="Two passes and a test"' in refused.text
    with use(lang):
        said = service.translate("From a student: their experience, not a study")
        kind = service.translate("Study methods")
    library = unescape(client.get(f"/p/{bea.token}/methods").text)
    assert "Two passes and a test" in library and f'href="/p/{bea.token}/post/{post_id}"' in library
    # A French page keeps ":" to its word with a space that does not break (AUDIT 270).
    page = unescape(client.get(f"/p/{bea.token}/post/{post_id}").text).replace("\xa0", " ")
    # The page is called after the method, in the tab and for a screen reader (AUDIT 230).
    assert "<title>Two passes and a test ·" in page and page.count("<h1") == 1
    key = service.SHARED_METHOD_PREFIX + post_id
    assert said in page and f'href="/p/{bea.token}/focus?method={key}"' in page
    assert f'href="/p/{bea.token}/report/post/{post_id}"' in page  # reported as a post is
    assert client.get(f"/p/{bea.token}/report/post/{post_id}").status_code == 200
    explore = unescape(client.get(f"/p/{bea.token}/community?tab=explore&kind=method").text)
    assert f'<option value="method" selected>{kind}</option>' in explore
    assert "Two passes and a test" in explore
    focus = client.get(f"/p/{bea.token}/focus?method={key}").text
    assert f'<input type="hidden" name="method" value="{key}">' in focus
    client.post(f"/p/{bea.token}/focus/start", data={"method": key, "goal": "45", "course_pick": "Algebra 3"})
    running = unescape(client.get(f"/p/{bea.token}/focus").text)
    assert "First pass · 20 min" in running and running.count('class="aim-what"') == 1
