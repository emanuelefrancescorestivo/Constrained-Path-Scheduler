"""
What's new (DECISIONS.md D286).

What must hold. A change worth telling is told once: on Today, the newest not told yet, or how many
there are and the way to their page (D311), until "Got it", its button or the What's new page; a student
who joined after its day is not told, and an entry dated later is not told before its day. A phone with
reminders on gets one notification for the newest entry, in the two days after it went live, never at
night, never twice, and not at all for a student who turned it off or was already told. Each entry's
button opens a page of the plan, and its words are translated (tests/test_i18n.py).

D311: the season's story is one, told on What's new and on /new, which anyone opens without a plan or an
account, in four languages, with the preview a chat app shows; each chapter's pictures are there in each
language, and in a plan each chapter opens what it tells of. D326: the chapter on focus has a window on
the seven places, each with its sound, which the page may play; over the holidays each chapter is wrapped.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from cps import focusplaces, i18n, news, service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
LIVE = max(e.day for e in news.ENTRIES)
# The day after the newest went live, at 9:00 in Paris.
MORNING = datetime.combine(LIVE + timedelta(days=1), datetime.min.time(), UTC) + timedelta(hours=8)
NEWEST = max(news.ENTRIES, key=lambda e: e.number)
AFTER = datetime(LIVE.year + 1, 1, 20, 8, tzinfo=UTC)  # the holidays over (D313)


def _plan(root: Path, made: datetime = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=made.date(),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=made,
    )
    sub = service.set_reminder_lead(service.finish_first_run(sub), 0)  # no session's reminder in the counts
    service.save_subscription(root, sub)
    return sub


def _web(root: Path, now: datetime = MORNING) -> TestClient:
    config = Config(store=root, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def _phone() -> dict:
    """A browser's push subscription, as `PushSubscription.toJSON()` gives it; each its own
    endpoint, since one endpoint is one browser, kept by one plan."""
    point = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    b64 = lambda data: base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")  # noqa: E731
    return {
        "endpoint": f"https://web.push.apple.com/{b64(point[1:17])}",
        "keys": {"p256dh": b64(point), "auth": b64(b"0123456789abcdef")},
    }


def test_the_newest_change_is_told_once_and_the_page_lists_them_all(tmp_path):
    sub = _plan(tmp_path)
    told = service.news_today(sub, MORNING)
    assert told is not None and told["title"] == NEWEST.title and told["more"] == len(news.ENTRIES) - 1
    web = _web(tmp_path)
    today = unescape(web.get(f"/p/{sub.token}").text)
    assert "news-card" in today and NEWEST.title in today
    assert f"{len(news.ENTRIES)} new things since you last looked" in today
    assert f'href="/p/{sub.token}/news"' in today and "/en/focus.webp" in today

    page = unescape(web.get(f"/p/{sub.token}/news").text)
    assert page.count("New to you") == len(news.ENTRIES)  # marked as they were, then told
    assert all(e.title in page for e in news.ENTRIES)
    assert page.index(NEWEST.title) < page.index(min(news.ENTRIES, key=lambda e: e.number).title)
    assert "news-card" not in web.get(f"/p/{sub.token}").text
    assert "New to you" not in web.get(f"/p/{sub.token}/news").text


def test_got_it_or_the_button_tells_them_all_and_the_button_leads_to_its_page(tmp_path):
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    went = web.post(f"/p/{sub.token}/news/seen", data={"go": str(NEWEST.number)}, follow_redirects=False)
    assert went.status_code == 303 and went.headers["location"] == f"/p/{sub.token}{NEWEST.path}"
    fresh = service.load_subscription(tmp_path, sub.token)
    assert fresh is not None and service.news_today(fresh, MORNING) is None

    other = _plan(tmp_path)
    for data in ({}, {"go": "999"}):  # "Got it", or a number no entry has: back to Today
        back = web.post(f"/p/{other.token}/news/seen", data=data, follow_redirects=False)
        assert back.headers["location"] == f"/p/{other.token}"
    fresh = service.load_subscription(tmp_path, other.token)
    assert fresh is not None and service.news_today(fresh, MORNING) is None


def test_each_entry_opens_a_page_of_the_plan(tmp_path):
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    for entry in news.ENTRIES:
        assert entry.path.startswith("/") or entry.button == "Open Today"  # the plan's own address
        assert web.get(f"/p/{sub.token}{entry.path.split('#')[0]}").status_code == 200, entry.path


def test_a_student_who_joined_after_is_not_told_and_a_later_entry_waits_for_its_day(tmp_path, monkeypatch):
    late = _plan(tmp_path, made=MORNING)
    assert service.news_today(late, MORNING) is None
    assert "New to you" not in _web(tmp_path).get(f"/p/{late.token}/news").text

    soon = news.Entry(NEWEST.number + 1, LIVE + timedelta(days=7), "Move today's session", "x", "/week", "x")
    monkeypatch.setattr(news, "ENTRIES", (*news.ENTRIES, soon))
    sub = _plan(tmp_path)
    assert service.news_today(sub, MORNING)["number"] == NEWEST.number  # not before its day
    told = service.mark_news_seen(sub, MORNING)
    assert service.news_today(told, MORNING) is None
    later = datetime.combine(soon.day, datetime.min.time(), UTC) + timedelta(hours=9)
    assert service.news_today(told, later)["number"] == soon.number


def test_a_phone_is_told_once_by_day_in_the_days_after_and_never_when_turned_off(tmp_path):
    sub, off, seen = _plan(tmp_path), _plan(tmp_path), _plan(tmp_path)
    for s in (sub, off, seen):
        service.add_push_device(tmp_path, s.token, _phone(), now=MORNING)
    service.update_subscription(tmp_path, off.token, lambda s: service.set_news_push(s, False))
    service.update_subscription(tmp_path, seen.token, lambda s: service.mark_news_seen(s, MORNING))
    sent: list[tuple[str, dict]] = []

    def send(device, payload, key, *, subject, ttl):
        sent.append((device["endpoint"], payload))
        return 201

    night = MORNING - timedelta(hours=6)  # 3:00 in Paris
    assert service.send_due_reminders(tmp_path, night, send=send) == 0
    assert service.send_due_reminders(tmp_path, MORNING, send=send) == 1
    assert service.send_due_reminders(tmp_path, MORNING + timedelta(minutes=1), send=send) == 0  # once
    payload = sent[0][1]
    assert payload["title"] == f"What's new: {NEWEST.title}" and payload["body"] == NEWEST.says
    assert payload["url"] == f"/p/{sub.token}/news" and payload["tag"] == f"news-{NEWEST.number}"

    gone = _plan(tmp_path)
    service.add_push_device(tmp_path, gone.token, _phone(), now=MORNING)
    after = MORNING + timedelta(days=service.NEWS_PUSH_DAYS)
    assert service.send_due_reminders(tmp_path, after, send=send) == 0  # Today tells it from then on


def test_the_setting_turns_the_notification_off_and_on(tmp_path):
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    assert service.news_push_on(sub)
    web.post(f"/p/{sub.token}/news/push", data={"on": "0"})
    fresh = service.load_subscription(tmp_path, sub.token)
    assert fresh is not None and not service.news_push_on(fresh)
    settings = web.get(f"/p/{sub.token}/settings/phone").text
    form = settings[settings.index('id="news"') :].split("</form>")[0]
    assert 'value="0" class="btn btn-sm" aria-pressed="true"' in form
    web.post(f"/p/{sub.token}/news/push", data={"on": "1"})
    fresh = service.load_subscription(tmp_path, sub.token)
    assert fresh is not None and service.news_push_on(fresh)


def test_an_entry_is_told_in_the_students_language(tmp_path):
    sub = _plan(tmp_path)
    with i18n.use("it"):
        told = service.news_today(sub, MORNING)
        assert told is not None and told["title"] == i18n._(NEWEST.title) != NEWEST.title
    assert sub.options.get("news_seen") is None  # telling is not marking it told


def test_one_new_thing_is_told_with_its_own_button(tmp_path, monkeypatch):
    monkeypatch.setattr(news, "ENTRIES", (NEWEST,))
    sub = _plan(tmp_path)
    today = unescape(_web(tmp_path).get(f"/p/{sub.token}").text)
    assert (
        NEWEST.says in today and f'value="{NEWEST.number}"' in today and "since you last looked" not in today
    )


def test_the_story_is_on_whats_new_each_chapter_opening_what_it_tells(tmp_path):
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    page = unescape(web.get(f"/p/{sub.token}/news").text)
    for chapter in news.CHAPTERS:
        assert (chapter.title in page) == bool(chapter.path), chapter.key  # one is for new students alone
        if chapter.path:
            assert f'href="/p/{sub.token}{chapter.path}"' in page
            assert web.get(f"/p/{sub.token}{chapter.path}").status_code == 200, chapter.path
    assert "https://wa.me/?text=" in page and "%2Fnew%3Flang%3Den" in page  # sent to a friend, in one tap


def test_over_the_holidays_the_story_comes_as_a_gift_and_then_is_itself_again(tmp_path):
    """D313: from 1 December to 6 January, whatever the year, and nothing to undo after."""
    days = {(11, 30): False, (12, 1): True, (12, 25): True, (1, 1): True, (1, 6): True, (1, 7): False}
    for (month, day), gift in days.items():
        assert news.is_gift(date(2027, month, day)) is gift, (month, day)
    sub = _plan(tmp_path)
    for at, gift in ((MORNING, True), (AFTER, False)):
        web = _web(tmp_path, at)
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert ("A Christmas gift from Spark" in today) is gift
        assert ("/en/focus.webp" in today) is gift and ("/en/figures.webp" in today) is not gift
        for path, title in (("/new", "for your exams"), (f"/p/{sub.token}/news", "for you")):
            page = unescape(web.get(path).text)
            assert (f"A Christmas gift {title}</h1>" in page) is gift
            assert ("data-gift aria-label" in page) is gift and ("ns-lights" in page) is gift
            assert ("is-wrapped" in page) is gift and ("/gift.js" in page) is gift
            # D314: what comes out is the app's own screen; the neuron is told with the memory's chapter.
            assert ("gift-phone" in page) is gift and ("ns-peek" in page) is not gift
            told = page.split('id="ns-memory"', 1)[1].split("</section>", 1)[0]
            assert "data-fire-tap" in told and "Monday's lecture" in told and page.count("data-fire-tap") == 1
            chapters = [c for c in news.CHAPTERS if c.path or path == "/new"]
            assert (f"Gift 1 of {len(chapters)}" in page) is gift
            # D326: the paper each chapter comes in is put on by the script, so nothing is hidden without it.
            assert ("<template" in page and "ns-paper" in page.split("<template", 1)[1]) is gift
            top = page.split("ns-band night ns-top", 1)[1].split("</header>", 1)[0]
            assert ("/en/focus.webp" if path != "/new" else "/en/plan.webp") in top
        sub = _plan(tmp_path)  # the page told this one everything


def test_the_places_of_a_focus_session_are_there_to_try_and_to_hear(tmp_path):
    """D326: on What's new and on /new, alive in a window. On an iPhone a sound is a file the page makes in
    its own memory (D319), which the browser plays only where the page's rules say so."""
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    for path in (f"/p/{sub.token}/news", "/new"):
        answer = web.get(path)
        page = unescape(answer.text)
        assert answer.headers["content-security-policy"].endswith("; media-src blob:"), path
        for scene in focusplaces.SCENES:
            pick = page.split(f'data-pick="{scene.key}"', 1)[1].split("</button>", 1)[0]
            assert f'data-sound="{scene.sound}"' in pick and scene.name in pick
            told = json.loads(pick.split("data-passes='", 1)[1].split("'", 1)[0])
            assert told == ["You sit down", *(f"{15 * k} min: {w}" for k, w in enumerate(scene.moments, 1))]
            assert f'data-sound-key="{scene.sound}"' in page
        assert page.count('data-pick="') == len(focusplaces.SCENES) and page.count('aria-pressed="true"') == 1
        assert "/newsplace.js" in page and "/sound.js" not in page  # the sounds' code only as it comes near
    assert "media-src" not in web.get(f"/p/{sub.token}").headers["content-security-policy"]


@pytest.mark.parametrize("cover, now", [("cover", None), ("cover-gift", MORNING)])
@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_anyone_opens_the_story_and_a_chat_shows_its_preview(tmp_path, lang, cover, now):
    web = _web(tmp_path, now or AFTER)
    page = unescape(web.get(f"/new?lang={lang}").text)
    assert f'<html lang="{lang}"' in page and f'href="/?lang={lang}#start"' in page
    with i18n.use(lang):
        assert all(i18n._(c.title) in page for c in news.CHAPTERS)
    assert f'property="og:image" content="http://testserver/static/news/{lang}/{cover}.jpg"' in page
    # Every picture is there, in this language, and light enough for a phone on the move.
    names = [f"{name}.webp" for c in news.CHAPTERS for name, _shows in c.pictures] + [f"{cover}.jpg"]
    for name in names:
        got = web.get(f"/static/news/{lang}/{name}")
        assert got.status_code == 200 and 5_000 < len(got.content) < 150_000, name
    assert "/p/" not in page.split("<main", 1)[1].split("</main>")[0]  # no plan's address anywhere
