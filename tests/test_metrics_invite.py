"""
The owner's metrics page (DECISIONS.md D284) and a class invited on WhatsApp (D285).

What must hold. The page is the owner's alone (the review key), and says how far new students get,
whether they come back, the classes (a course's page on Moodle), the invitations, what AI cost this
month and what the class's material saved: each copy given again without a call, at the average cost
of making one. The class is invited in one tap: WhatsApp opens with the class link, made then if the
plan had none; an opening by a person counts for the link's maker, a chat app fetching the preview
does not; a plan started from the link is counted as the link's; the link's page carries a preview.
Today offers the invitation while the feed is thin and there are courses to bring.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import unquote

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.store import Store
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ADMIN = "a-review-key-long-enough-to-be-secret"
TWELVE = "\n".join(f"Week {n}: Topic {n}" for n in range(1, 13))


def _now() -> datetime:
    return datetime.now(UTC)  # the event log is stamped with the real clock


def _plan(root: Path, handle: str | None = None, topics: bool = True) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=datetime(2026, 9, 29, 6, 0, tzinfo=UTC),
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(root, sub)
    if handle:
        form = {"handle": handle, "university": "Université PSL", "programme": "L3 Maths", "old_enough": "1"}
        service.save_profile(root, sub.token, form)
    if topics:
        fresh = service.update_subscription(
            root, sub.token, lambda s: service.save_course_topics(root, s, 0, TWELVE, share=False)
        )
        assert fresh is not None
        sub = fresh
    return sub


def _on_moodle(root: Path, sub: service.Subscription, course_id: int) -> None:
    """The course linked to its page on Moodle, as D247's link keeps it: the class (D276)."""
    entry = {service.course_key("Algebra 3"): {"id": course_id, "site": "https://moodle.example.edu"}}
    service.update_subscription(
        root, sub.token, lambda s: replace(s, options={**s.options, "moodle_courses": entry})
    )


def _web(root: Path) -> TestClient:
    config = Config(
        store=root, clock=_now, background=False, sweep_every=None, remind_every=None, admin_token=ADMIN
    )
    return TestClient(create_app(config))


def test_the_owner_reads_the_measures_on_one_page(tmp_path):
    ada, ben = _plan(tmp_path, "ada_l"), _plan(tmp_path, "ben_k")
    _plan(tmp_path, topics=False)  # a plan with no courses' topics, no handle
    for sub in (ada, ben):
        _on_moodle(tmp_path, sub, 4127)
    # The class's flashcards made once by Ada's reading, given again to 29 classmates; the two calls
    # that made them cost 0.20 $ in all.
    with Store(tmp_path).connection() as db:
        db.execute(
            "INSERT INTO file_cards (key, token, model, checked, cards, created, uses) "
            "VALUES (?, ?, ?, 1, '[]', ?, 29)",
            ("k1", ada.token, "claude-sonnet-5-5", _now().isoformat()),
        )
        for feature, cost in (("auto-cards", 0.15), ("auto-cards-check", 0.05)):
            db.execute(
                "INSERT INTO ai_usage (created, token, feature, model, input_tokens, output_tokens, "
                "cost, ok) VALUES (?, ?, ?, 'claude-sonnet-5-5', 1000, 500, ?, 1)",
                (_now().isoformat(), ada.token, feature, cost),
            )
    view = service.metrics_view(tmp_path)
    assert view["plans"] == 3 and view["funnel"]["started"] == 3 and view["funnel"]["handle"] == 2
    assert view["funnel"]["courses"] == 3 and view["funnel"]["set_up"] == 3
    assert view["classes"]["count"] == 1 and view["classes"]["rows"][0] == {
        "course": "Algebra 3",
        "students": 2,
        "active": 0,
    }
    cards = next(m for m in view["material"] if m["label"] == "Flashcards from the files")
    assert cards["made"] == 1 and cards["given"] == 29 and cards["saved"] == pytest.approx(5.80)
    assert {f["feature"] for f in view["ai_by_feature"]} == {"auto-cards", "auto-cards-check"}
    assert len(view["cohorts"]) == service.METRICS_COHORTS
    with _web(tmp_path) as web:
        assert web.get("/admin/not-the-key-at-all-not-at-all/metrics").status_code == 404
        page = unescape(web.get(f"/admin/{ADMIN}/metrics").text)
        assert web.get(f"/admin/{ADMIN}/metrics").status_code == 200
        assert "Metrics" in page and "How far new students get" in page and "Algebra 3" in page
        assert "$5.80" in page and "Do they come back?" in page
        assert f'href="/admin/{ADMIN}/metrics"' in web.get(f"/admin/{ADMIN}").text


def test_a_class_is_invited_on_whatsapp_and_counted(tmp_path):
    ada = _plan(tmp_path, "ada_l")
    with _web(tmp_path) as web:
        sent = web.post(f"/p/{ada.token}/class-link", data={"action": "whatsapp"}, follow_redirects=False)
        assert sent.status_code == 303 and sent.headers["location"].startswith("https://wa.me/?text=")
        code = service.class_link_view(tmp_path, ada)["code"]
        assert code and f"/c/{code}" in unquote(sent.headers["location"])
        # WhatsApp fetching the preview is not a person; a classmate opening it is.
        preview = web.get(f"/c/{code}", headers={"user-agent": "WhatsApp/2.24.1 A"})
        assert 'property="og:description" content="Algebra 3 — Université PSL"' in preview.text
        assert "og:title" in preview.text and 'property="og:url"' in preview.text
        web.get(f"/c/{code}", headers={"user-agent": "Mozilla/5.0 (iPhone)"})
    opened = [e for e in Store(tmp_path).all_events("2000-01-01") if e[2] == "class opened"]
    assert [e[0] for e in opened] == [ada.token]
    # A classmate who starts a plan from the link is the link's.
    new = service.begin_first_run(_plan(tmp_path, topics=False), code)
    assert new.options["joined_class"] == code
    service.save_subscription(tmp_path, service.finish_first_run(new))
    kept = service.load_subscription(tmp_path, new.token)
    assert kept is not None and kept.options["joined_class"] == code  # kept once the first run ends
    invites = service.metrics_view(tmp_path)["invites"]
    assert invites["links"] == 1 and invites["opened"] == 1 and invites["joined"] == 1
    assert invites["per_link"] == 1.0 and invites["best"] == 1


def test_today_offers_the_invitation_while_the_feed_is_thin(tmp_path):
    ada = _plan(tmp_path, "ada_l")
    cyd = _plan(tmp_path, "cyd_m", topics=False)
    with _web(tmp_path) as web:
        today = unescape(web.get(f"/p/{ada.token}").text)
        assert "Invite your class on WhatsApp" in today and "never your handle, your plan" in today
        assert "Invite your class on WhatsApp" not in unescape(web.get(f"/p/{cyd.token}").text)
    view = service.first_run_class_view(tmp_path, service.begin_first_run(ada))
    assert view["invite"] is True
    assert (
        service.first_run_class_view(tmp_path, service.begin_first_run(ada, "AbCdEfGhIjKl"))["invite"]
        is False
    )


def test_a_week_old_student_counts_for_day_seven_only_if_they_came_back(tmp_path):
    ada, ben = _plan(tmp_path), _plan(tmp_path)
    start = (_now() - timedelta(days=8)).replace(microsecond=0)
    with Store(tmp_path).connection() as db:
        for sub in (ada, ben):
            db.execute(
                "INSERT INTO events (token, at, kind, detail) VALUES (?, ?, 'start', '')",
                (sub.token, start.isoformat()),
            )
        db.execute(
            "INSERT INTO events (token, at, kind, detail) VALUES (?, ?, 'visit', '')",
            (ada.token, (start + timedelta(days=7)).isoformat()),
        )
    view = service.metrics_view(tmp_path)
    assert view["return_7"] == (1, 2) and view["return_1"] == (0, 2)
