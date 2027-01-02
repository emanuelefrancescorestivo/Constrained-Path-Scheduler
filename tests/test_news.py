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
the seven places, each with its sound, which the page may play; in December each chapter is wrapped.

D400: the story opens on the app's pages as they were and as they are; around New Year its door is the year in
stars, under an address of its own; and the entry that greets is told on New Year's Day, not before eleven.
"""

from __future__ import annotations

import base64
import json
import re
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from cps import daybook, focusplaces, i18n, news, service, tips
from cps.web import Config, create_app, yearsky

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
LIVE = max(e.day for e in news.ENTRIES)
# The day after the newest went live, at 9:00 in Paris.
MORNING = datetime.combine(LIVE + timedelta(days=1), datetime.min.time(), UTC) + timedelta(hours=8)
NEWEST = max((e for e in news.ENTRIES if not e.quiet), key=lambda e: e.number)  # the one a phone is told
DECEMBER = datetime(2026, 12, 25, 8, tzinfo=UTC)  # the page as a gift (D313)
AFTER = datetime(LIVE.year, 2, 20, 8, tzinfo=UTC)  # the holidays and New Year over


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
    assert f'href="/p/{sub.token}/news"' in today and "/en/look-starnight.webp" in today

    opened = web.get(f"/p/{sub.token}/news")
    assert opened.headers["X-Changed"] == "1"  # the phone's copy of Today is from before (AUDIT 343)
    page = unescape(opened.text)
    assert page.count("New to you") == len(news.ENTRIES)  # marked as they were, then told
    assert all(e.title in page for e in news.ENTRIES)
    assert page.index(NEWEST.title) < page.index(min(news.ENTRIES, key=lambda e: e.number).title)
    assert "news-card" not in web.get(f"/p/{sub.token}").text
    again = web.get(f"/p/{sub.token}/news")
    assert "New to you" not in again.text and "X-Changed" not in again.headers


def test_a_greeting_stands_under_the_next_step_and_a_message_above_the_feed(tmp_path, monkeypatch):
    """AUDIT 343: both stood under what others did, some four thousand pixels down a phone's Today."""
    sub = _plan(tmp_path)
    today = _web(tmp_path).get(f"/p/{sub.token}").text
    places = [today.index(f'class="w {name}') for name in ("w-next", "w-todo", "w-friends")]
    assert today.count("news-card") == 1 and places[0] < today.index("news-card") < places[1] < places[2]
    monkeypatch.setattr(news, "ENTRIES", tuple(e for e in news.ENTRIES if e.day.year == 2026))
    today = _web(tmp_path, DECEMBER).get(f"/p/{sub.token}").text
    places = [today.index(f'class="w {name}') for name in ("w-todo", "w-friends")]
    assert today.count("news-card") == 1 and places[0] < today.index("news-card") < places[1]


def test_several_changes_are_counted_unless_the_newest_greets(tmp_path, monkeypatch):
    """D311: how many there are and the way to their page; D400: a greeting is said in its own words."""
    sub = _plan(tmp_path)
    today = unescape(_web(tmp_path).get(f"/p/{sub.token}").text)
    assert NEWEST.greets and NEWEST.says in today and "since you last looked" not in today
    monkeypatch.setattr(news, "ENTRIES", tuple(e for e in news.ENTRIES if e.day.year == 2026))
    today = unescape(_web(tmp_path, DECEMBER).get(f"/p/{sub.token}").text)
    assert f"{len(news.ENTRIES)} new things since you last looked" in today
    assert f"The latest: {news.ENTRIES[-1].title}." in today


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

    soon = news.Entry(
        news.ENTRIES[-1].number + 1, LIVE + timedelta(days=7), "Move today's session", "x", "/week", "x"
    )
    monkeypatch.setattr(news, "ENTRIES", (*news.ENTRIES, soon))
    sub = _plan(tmp_path)
    assert service.news_today(sub, MORNING)["number"] == NEWEST.number  # not before its day
    told = service.mark_news_seen(sub, MORNING)
    assert service.news_today(told, MORNING) is None
    later = datetime.combine(soon.day, datetime.min.time(), UTC) + timedelta(hours=9)
    assert service.news_today(told, later)["number"] == soon.number


def test_a_phone_is_told_once_by_day_in_the_days_after_and_never_when_turned_off(tmp_path):
    # The morning after the entry a phone is told: a quiet one may have come since (D392's, a day later).
    morning = datetime.combine(NEWEST.day + timedelta(days=1), datetime.min.time(), UTC) + timedelta(hours=8)
    sub, off, seen = _plan(tmp_path), _plan(tmp_path), _plan(tmp_path)
    for s in (sub, off, seen):
        service.add_push_device(tmp_path, s.token, _phone(), now=morning)
    service.update_subscription(tmp_path, off.token, lambda s: service.set_news_push(s, False))
    service.update_subscription(tmp_path, seen.token, lambda s: service.mark_news_seen(s, morning))
    sent: list[tuple[str, dict]] = []

    def send(device, payload, key, *, subject, ttl):
        sent.append((device["endpoint"], payload))
        return 201

    night = morning - timedelta(hours=6)  # 3:00 in Paris
    assert service.send_due_reminders(tmp_path, night, send=send) == 0
    assert service.send_due_reminders(tmp_path, morning, send=send) == 1
    assert service.send_due_reminders(tmp_path, morning + timedelta(minutes=1), send=send) == 0  # once
    payload = sent[0][1]
    assert payload["title"] == NEWEST.title and payload["body"] == NEWEST.says  # it greets (D400)
    assert payload["url"] == f"/p/{sub.token}/news" and payload["tag"] == f"news-{NEWEST.number}"

    gone = _plan(tmp_path)
    service.add_push_device(tmp_path, gone.token, _phone(), now=morning)
    after = morning + timedelta(days=service.NEWS_PUSH_DAYS)
    assert service.send_due_reminders(tmp_path, after, send=send) == 0  # Today tells it from then on


def test_new_years_day_is_not_woken_and_another_change_says_that_it_is_one(tmp_path, monkeypatch):
    """D400: the greeting waits for eleven on its day, by the student's own clock."""
    told: list[str] = []

    def send(device, payload, key, *, subject, ttl):
        if payload["tag"].startswith("news-"):  # a phone hears of other things too (D295)
            told.append(payload["title"])
        return 201

    sub = _plan(tmp_path)
    service.add_push_device(tmp_path, sub.token, _phone(), now=MORNING)
    day = datetime.combine(NEWEST.day, datetime.min.time(), UTC)
    assert NEWEST.hour == 11
    service.send_due_reminders(tmp_path, day + timedelta(hours=9, minutes=59), send=send)  # 10:59 in Paris
    assert told == []
    service.send_due_reminders(tmp_path, day + timedelta(hours=10), send=send)
    assert told == ["Happy 2027! Repetita is new too"]

    monkeypatch.setattr(news, "ENTRIES", tuple(e for e in news.ENTRIES if not e.greets))
    other = _plan(tmp_path)
    service.add_push_device(tmp_path, other.token, _phone(), now=MORNING)
    service.send_due_reminders(tmp_path, day + timedelta(hours=9), send=send)
    loudest = max((e for e in news.ENTRIES if not e.quiet), key=lambda e: e.number)
    assert set(told[1:]) == {f"What's new: {loudest.title}"}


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
    told = [(c.path, c.key) for c in news.CHAPTERS if c.path] + [(s.path, s.key) for s in news.SCREENS]
    for path, key in told + [(path, icon) for icon, _says, path in news.ALSO if path]:
        assert f'href="/p/{sub.token}{path}"' in page, key
        assert web.get(f"/p/{sub.token}{path}").status_code == 200, key
    assert "https://wa.me/?text=" in page and "%2F2027%3Flang%3Den" in page  # sent to a friend, in one tap
    after = unescape(_web(tmp_path, AFTER).get(f"/p/{sub.token}/news").text)
    assert "%2Fnew%3Flang%3Den" in after


def test_the_levels_and_the_faces_are_the_apps_own_to_try_on_the_page(tmp_path):
    """D403: eight real constellations under a slider, the leagues' bodies in order, and faces to touch,
    each a picture the app draws for anyone; without the script one of each stands."""
    web = _web(tmp_path)
    page = unescape(web.get("/2027?lang=en").text)
    climb = page.split('class="nw-climb"', 1)[1].split("</ol>", 1)[0]
    levels = climb.split("<figure")[1:]
    assert [level.count('class="lv-at"') for level in levels] == list(range(1, 9))
    assert sum(" hidden" not in level.split(">", 1)[0] for level in levels) == 1
    assert "Southern Cross, 4 stars" in climb and "Orion, 8 stars" in climb
    assert [climb.index(f"league/{key}.svg") for key, _n in service.league_ladder()] == sorted(
        climb.index(f"league/{key}.svg") for key, _n in service.league_ladder()
    )
    faces = re.findall(r'src="(/face/[^"]+)"', page)
    assert len(set(faces)) == len(news.FACES) and faces[0] == faces[1]  # the first is the one shown large
    for address in set(faces):
        assert web.get(address).status_code == 200, address
    for face in news.FACES:  # each part under a name the app draws, or it would quietly be another
        assert all(name in service.AVATAR_PARTS[part] for part, name in face.items()), face


def test_the_tips_and_a_day_are_the_apps_own_to_try_on_the_page(tmp_path):
    """D408: tips drawn and said as in the app, and a day to fill with the app's own questions, one answer of
    each there to begin with. What is touched asks the server for nothing."""
    page = unescape(_web(tmp_path).get("/2027?lang=en").text)
    stories = page.split("data-stories", 1)[1].split("</section>", 1)[0]
    assert stories.count('class="tip nw-tip"') == len(news.TIPS) == stories.count("tip-not")
    for key in news.TIPS:
        tip = tips.STORIES[key]
        assert all(words in stories for words in (tip.instead, tip.better, tip.short, tip.line)), key
    day = page.split("data-pour", 1)[1].split("</section>", 1)[0]
    assert "<form" not in day and day.count('aria-pressed="true"') == len(daybook.ASKED)
    for part in daybook.PARTS:
        assert f'data-layer="{part}" data-minutes="{news.DAY[part]}"' in day, part
    for part, choices in daybook.ASKED.items():
        assert news.DAY[part] in choices and f'data-part="{part}"' in day, part
    assert sum(news.DAY.values()) < 24 * 60 and "Counted by themselves: focus 2 h, classes 4 h." in day


def test_a_chapters_name_is_nothing_elses_on_the_page(tmp_path):
    """AUDIT 346: the sections are named after the chapters' keys; a piece of one named so wore its rules."""
    page = _web(tmp_path).get("/2027?lang=en").text
    for chapter in news.CHAPTERS:
        wears = re.findall(rf'<(\w+)[^>]*class="[^"]*(?<![\w-])nw-{chapter.key}(?![\w-])', page)
        assert wears == ["section"], chapter.key


def test_a_day_at_its_most_stays_in_its_tube(tmp_path):
    """AUDIT 348: every answer at its most is more than a day; the page's script draws it within the glass."""
    most = news.DAY["focus"] + news.DAY["classes"] + sum(max(c) for c in daybook.ASKED.values())
    assert most > 24 * 60
    page = _web(tmp_path).get("/2027?lang=en").text
    assert "data-pour-over hidden" in page
    script = (Path(service.__file__).parent / "web/static/news.js").read_text(encoding="utf-8")
    assert "Math.max(full, sum)" in script and "over.hidden = sum <= full" in script


def test_a_quiet_change_is_told_on_today_after_the_greeting_and_by_no_notification(tmp_path, monkeypatch):
    """D408: the greeting stands for what came with it, and a phone it was sent to is not woken again."""
    quiet = news.Entry(NEWEST.number + 1, NEWEST.day, "Quiet", "Said softly.", "/tips", "Look", quiet=True)
    greeting = news.Entry(NEWEST.number, NEWEST.day, "Hello", "All of it.", "/news", "See", greets=True)
    monkeypatch.setattr(news, "ENTRIES", (greeting, quiet))
    sub = _plan(tmp_path)
    told = service.news_today(sub, MORNING)
    assert told["title"] == "Hello" and told["more"] == 1
    monkeypatch.setattr(news, "ENTRIES", (quiet,))
    assert service.news_today(sub, MORNING)["title"] == "Quiet"
    assert service._send_news(tmp_path, sub, MORNING, None, "", None) == 0


def test_the_app_as_it_was_and_as_it_is_and_what_it_already_did_for_who_meets_it(tmp_path):
    """D400: each page named with both its pictures, the first of them shown; the looks to try, each with its
    own; a semester drawn as the map draws one; and what the app already did, for someone without a plan."""
    sub = _plan(tmp_path)
    web = _web(tmp_path)
    for path in (f"/p/{sub.token}/news", "/2027"):
        page = unescape(web.get(path).text)
        for screen in news.SCREENS:
            pick = page.split(f"/en/was-{screen.key}.webp", 1)[1].split("</button>", 1)[0]
            assert f"/en/is-{screen.key}.webp" in pick and screen.name in pick and screen.says in page
        assert "11 December" in page and "/news.css" in page and "/news.js" in page
        for key in news.DRESSES:
            assert f'data-look="{key}"' in page and f"/en/look-{key}.webp" in page
        topics = sum(len(weeks) for _name, weeks in news.SEMESTER)
        assert page.count('class="nw-topic"') == topics and 0 < page.count('class="sky-thread"') < topics
        for _picture, shows in news.ALREADY:
            assert (shows in page) == (path == "/2027")


def test_in_december_the_story_comes_as_a_gift_then_as_the_new_year_and_then_is_itself_again(tmp_path):
    """D313: a gift from 1 to 30 December, whatever the year; D400: the year in stars from New Year's Eve to
    the end of January, in the one year it was written for; and nothing to undo after."""
    gifts = {(11, 30): False, (12, 1): True, (12, 30): True, (12, 31): False, (1, 1): False}
    for (month, day), gift in gifts.items():
        assert news.is_gift(date(2027, month, day)) is gift, (month, day)
    years = {
        date(2026, 12, 30): None,
        date(2026, 12, 31): 2027,
        date(2027, 1, 31): 2027,
        date(2027, 2, 1): None,
        date(2027, 12, 31): None,
    }
    for at, year in years.items():
        assert news.new_year(at) == year, at
    sub = _plan(tmp_path)
    for now, dress in ((DECEMBER, "gift"), (MORNING, "year"), (AFTER, "")):
        web = _web(tmp_path, now)
        gift = dress == "gift"
        assert ("A Christmas gift from Spark" in unescape(web.get(f"/p/{sub.token}").text)) is gift
        for path, title in (("/new", "for your exams"), (f"/p/{sub.token}/news", "for you")):
            page = unescape(web.get(path).text)
            assert (f"A Christmas gift {title}</h1>" in page) is gift
            assert ("data-gift aria-label" in page) is gift and ("ns-lights" in page) is gift
            assert ("is-wrapped" in page) is gift and ("/gift.js" in page) is gift
            assert ("gift-phone" in page) is gift and ("nw-fan" in page) is not gift
            chapters = [c for c in news.CHAPTERS if c.path or path == "/new"]
            assert (f"Gift 1 of {len(chapters)}" in page) is gift
            # D326: the paper each chapter comes in is put on by the script, so nothing is hidden without it.
            assert ("<template" in page and "ns-paper" in page.split("<template", 1)[1]) is gift
            greeting = "New year, new Repetita</h1>" if path == "/new" else "Happy 2027</h1>"
            assert (greeting in page) is (dress == "year")
            assert ('aria-label="2027" data-year' in page) is (dress == "year")
        sub = _plan(tmp_path)  # the page told this one everything


def test_a_year_is_written_in_stars_the_same_at_every_opening():
    for year in (2027, 1984, 3056):
        drawn = yearsky.of(year)
        assert drawn["digits"] == 4 and yearsky.of(year) == drawn
        assert {star["digit"] for star in drawn["stars"]} == {0, 1, 2, 3}
        for star in drawn["stars"]:
            assert 0 < star["x"] < drawn["wide"] and 0 < star["y"] < drawn["high"]
        for digit in str(year):  # every star of a digit is on one of its strokes
            points, strokes = yearsky.DIGITS[digit]
            assert {n for stroke in strokes for n in stroke} == set(range(len(points)))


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
        places = page.split('<div class="ns-picks"', 1)[1].split("</div>", 1)[0]
        assert places.count('data-pick="') == len(focusplaces.SCENES)
        assert places.count('aria-pressed="true"') == 1
        assert "/newsplace.js" in page and "/sound.js" not in page  # the sounds' code only as it comes near
    assert "media-src" not in web.get(f"/p/{sub.token}").headers["content-security-policy"]


@pytest.mark.parametrize(
    "path, cover, now",
    [("/new", "cover", AFTER), ("/new", "cover-gift", DECEMBER), ("/2027", "cover-year", MORNING)],
)
@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_anyone_opens_the_story_and_a_chat_shows_its_preview(tmp_path, lang, path, cover, now):
    web = _web(tmp_path, now)
    page = unescape(web.get(f"{path}?lang={lang}").text)
    assert f'<html lang="{lang}"' in page and f'href="/start?lang={lang}"' in page
    with i18n.use(lang):
        assert all(i18n._(c.title) in page for c in news.CHAPTERS)
    assert f'property="og:image" content="http://testserver/static/news/{lang}/{cover}.jpg"' in page
    assert f'property="og:url" content="http://testserver{path}?lang={lang}"' in page
    # Every picture is there, in this language, and light enough for a phone on the move.
    names = [name for c in news.CHAPTERS for name, _shows in c.pictures] + [name for name, _s in news.ALREADY]
    names += [f"{when}-{s.key}" for s in news.SCREENS for when in ("was", "is")]
    names += [f"look-{key}" for key in news.DRESSES] + ["focus"]
    for name in [f"{name}.webp" for name in names] + [f"{cover}.jpg"]:
        got = web.get(f"/static/news/{lang}/{name}")
        assert got.status_code == 200 and 5_000 < len(got.content) < 150_000, name
    assert "/p/" not in page.split("<main", 1)[1].split("</main>")[0]  # no plan's address anywhere
