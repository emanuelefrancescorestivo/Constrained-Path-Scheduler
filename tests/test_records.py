"""
Personal records and share cards (DECISIONS.md D221), after a gym log's records per exercise
and its "Show off" story cards. What must hold: the records are what the app already counts at
its best (the longest timed session, the longest streak, the week whose self-tests added the
most memory days, the topic that holds longest), each absent until there is one; a timed session
longer than every one before ends on a new record; the share cards (streak, memory rank, week)
say only what there is, as SVGs of 1080 by 1920 with the student's words escaped; a background
is chosen among four; without the script each card opens as its image.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

from cps import service

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)


def _plan(where):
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
    return sub


def _timed(where, sub, minutes, at):
    sub = service.start_focus(sub, "Algebra 3", goal=25, now=at)
    sub = service.finish_focus(sub, now=at + timedelta(minutes=minutes))
    return sub


def test_records_are_what_the_app_counts_at_its_best(tmp_path):
    sub = _plan(tmp_path)
    empty = service.records_view(tmp_path, sub, START)
    assert empty == {"focus": None, "streak": None, "week": None, "topic": None}
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    sub = _timed(tmp_path, sub, 40, after)
    sub, _post = service.log_session(
        tmp_path, sub, {"effort": "5", "progress": "3", "visibility": "me"}, now=after
    )
    found = service.records_view(tmp_path, sub, after + timedelta(hours=1))
    assert found["focus"]["minutes"] == 40 and found["streak"] >= 1
    assert found["week"]["days"] >= 1 and found["topic"]["days"] >= 3
    assert "week of" in found["topic"]["label"]


def test_a_session_longer_than_every_one_before_is_a_new_record(tmp_path):
    sub = _plan(tmp_path)
    at = START + timedelta(days=1, hours=8)
    sub = _timed(tmp_path, sub, 30, at)
    assert service.session_done_view(tmp_path, sub, at)["record"]  # the first is a record
    sub, _post = service.log_session(
        tmp_path, sub, {"effort": "5", "progress": "3", "visibility": "me"}, now=at
    )
    sub = _timed(tmp_path, sub, 20, at + timedelta(hours=2))
    assert not service.session_done_view(tmp_path, sub, at)["record"]
    sub = service.finish_focus(
        service.start_focus(sub, "Algebra 3", goal=25, now=at + timedelta(hours=3)),
        now=at + timedelta(hours=3, minutes=50),
    )
    assert service.session_done_view(tmp_path, sub, at)["record"]


def test_the_cards_say_only_what_there_is(tmp_path):
    sub = _plan(tmp_path)
    view = service.showoff_view(tmp_path, sub, START)
    assert view["streak"] is None and view["rank"] is None and view["week"] is None
    assert view["backgrounds"] == ["sky", "garden", "night", "ember"]


def test_the_show_off_page_and_its_cards(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    service.save_profile(
        tmp_path,
        sub.token,
        {"handle": "ada_b", "university": "Università di Bologna", "year": "2", "old_enough": "1"},
    )
    at = START + timedelta(days=1, hours=8)
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "visibility": "me"}
    service.log_session(tmp_path, sub, form, now=at)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/show?bg=night").text)
        assert "<h1>Share</h1>" in page and f'src="/p/{sub.token}/show/streak.svg?bg=night"' in page
        assert f'href="/p/{sub.token}/show/streak.svg?bg=night"' in page  # opens without the script
        assert "A rank comes with a self-test answered." in page  # nothing to show yet
        card = web.get(f"/p/{sub.token}/show/streak.svg?bg=night")
        assert card.status_code == 200 and card.headers["content-type"].startswith("image/svg+xml")
        assert (
            'viewBox="0 0 1080 1920"' in card.text and "@ada_b" in card.text and "day in a row" in card.text
        )
        assert web.get(f"/p/{sub.token}/show/rank.svg").status_code == 404  # no rank yet
        assert web.get(f"/p/{sub.token}/show/nothing.svg").status_code == 404
        progress = unescape(web.get(f"/p/{sub.token}/you").text)
        assert "Your records" in progress and "Longest streak" in progress
        assert f'href="/p/{sub.token}/show"' in progress


def test_a_topic_is_named_in_the_students_language(tmp_path):
    """AUDIT 149: the memory map's tiles, the ranks' and the record's topic said "week of 26 Oct"
    in every language; a topic's name is an identifier, shown through `topic_words`."""
    from cps import i18n

    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    test = next(s for s in plan.sessions if s.kind in ("review", "first review"))
    after = datetime.fromisoformat(test.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(test), "most", now=after)
    later = after + timedelta(hours=1)
    with i18n.use("fr"):
        record = service.records_view(tmp_path, sub, later)["topic"]["label"]
        tiles = [
            t["label"]
            for c in service.learning_view(tmp_path, sub, later)["map"]["courses"]
            for t in c["topics"]
        ]
        ranked = [t["label"] for c in service.memory_ranks(sub, later)["courses"] for t in c["topics"]]
    assert record.startswith("Algebra 3 · semaine du ")
    assert any(label.startswith("semaine du ") for label in tiles)
    assert any(label.startswith("semaine du ") for label in ranked)
    assert not any("week of" in label for label in tiles + ranked)


def test_the_week_card_counts_the_sessions_done_this_week(tmp_path):
    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    first = plan.sessions[0]
    after = datetime.fromisoformat(first.end) + timedelta(minutes=1)
    sub = service.report_session(sub, service.session_id(first), "done", now=after)
    week = service.showoff_view(tmp_path, sub, after)["week"]
    assert week["done"] == 1 and week["planned"] >= 1


# --------------------------------------------------------------------------- #
# D224: the last session's card in scenes, the photo, WhatsApp, the league
# --------------------------------------------------------------------------- #


def test_the_last_session_s_card_says_the_diary_s_newest(tmp_path):
    from cps.web import sharecards

    sub = _plan(tmp_path)
    assert service.showoff_view(tmp_path, sub, START)["session"] is None
    at = START + timedelta(days=1, hours=8)
    form = {"course": "Algebra 3", "minutes": "52", "effort": "5", "progress": "3", "visibility": "me"}
    service.log_session(tmp_path, sub, form, now=at)
    view = service.showoff_view(tmp_path, service.load_subscription(tmp_path, sub.token), at)
    card = view["session"]
    assert (card["course"], card["minutes"], card["duration"], card["answered"]) == (
        "Algebra 3",
        52,
        "52 min",
        0,
    )
    # The message carries the numbers only: no address leaves with it.
    assert view["text"].startswith("52 min of Algebra 3.") and "http" not in view["text"]
    assert service.share_text({**card, "answered": 14, "recalled": 12}, 35) == (
        "52 min of Algebra 3. 12 of 14 self-tests recalled. 35 days in a row."
    )
    # Every scene draws the same words, the long course name smaller rather than cut.
    for style in service.SHOW_STYLES:
        svg = sharecards.session_card(card, style, "ada_b", 3)
        assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920"')
        assert "Algebra 3" in svg and "52 min" in svg and "@ada_b" in svg, style
    assert sharecards.fit("Statistica descrittiva e inferenziale", 900, 104) < 104
    assert sharecards.fit("Algebra 3", 900, 104) == 104
    # The words are escaped: a course is the student's own text.
    assert "&lt;b&gt;" in sharecards.session_card({**card, "course": "<b>x"}, "desk", "", 0)
    # "photo" has no ground of its own: the device lays the student's picture under it.
    assert '<rect width="1080" height="1920"' not in sharecards.session_card(card, "photo", "", 0)


def test_the_show_off_page_offers_the_scenes_the_photo_and_whatsapp(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path)
    at = START + timedelta(days=1, hours=8)
    form = {"course": "Algebra 3", "minutes": "40", "effort": "5", "progress": "3", "visibility": "me"}
    service.log_session(tmp_path, sub, form, now=at)
    config = Config(store=tmp_path, clock=lambda: at, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/show?style=receipt").text)
        assert f'<img src="/p/{sub.token}/show/session.svg?style=receipt"' in page
        for style in service.SHOW_STYLES:  # D272: each choice keeps the day's recap's too
            assert f"/p/{sub.token}/show?bg=sky&style={style}&rbg=ink&font=sans#session" in page
        # D233: WhatsApp is a form that makes the session's own page, then opens with its link.
        assert f'action="/p/{sub.token}/show/link"' in page and 'name="send" value="whatsapp"' in page
        card = web.get(f"/p/{sub.token}/show/session.svg?style=numbers")
        assert card.status_code == 200 and "40 min" in card.text
        assert web.get(f"/p/{sub.token}/show/session.svg?style=nothing").status_code == 200  # the desk
        photo = unescape(web.get(f"/p/{sub.token}/show?style=photo").text)
        # The picture is put together on the device: a canvas and a file field, nothing to upload.
        assert "data-show-canvas" in photo and 'type="file" accept="image/*"' in photo
        assert "<form" not in photo[photo.index('id="session"') : photo.index("</figure>")]
        assert "multipart" not in photo and 'name="photo"' not in photo
        assert "needs this page's script" in photo
        assert web.get(f"/p/{sub.token}/show/league.svg").status_code == 404  # no week of the league yet
    js = (Path(service.__file__).parent / "web" / "static" / "showoff.js").read_text(encoding="utf-8")
    assert "createImageBitmap(file)" in js and "fetch(" not in js  # read on the device, never sent
