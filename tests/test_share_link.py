"""
A session sent as a link, so a chat shows a preview (DECISIONS.md D233; the owner's yes to D224's
question). What must hold: the link shows the diary's newest session, made once and kept when the
same session is shared again; its page holds the poster's words as they were sent, in their language and
in the place chosen for it (D420), never the student's name; it carries what a chat app reads for a preview
(a title, words, a picture at an absolute address) and asks search engines not to list it; it stops working
when taken down, when it expires, or when the plan goes; a link made before the posters still works.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import unquote

import pytest

from cps import service, social
from cps.store import Store

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
START = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
AT = START + timedelta(days=1, hours=8)


def _plan(where, lang="en"):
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
    if lang != "en":
        sub = service.set_language(sub, lang, now=START)
    service.save_subscription(where, sub)
    service.save_profile(where, sub.token, {"handle": "ada_b", "university": "Lyon 1", "old_enough": "1"})
    return sub


def _logged(where, sub, minutes="52", at=AT):
    form = {"course": "Algebra 3", "minutes": minutes, "effort": "5", "progress": "3", "visibility": "me"}
    service.log_session(where, sub, form, now=at)
    return service.load_subscription(where, sub.token)


def test_a_link_shows_the_newest_session_and_is_kept_when_shared_again(tmp_path):
    sub = _plan(tmp_path)
    assert service.share_session_link(tmp_path, sub, "sea", AT) is None  # nothing to show yet
    sub = _logged(tmp_path, sub)
    code = service.share_session_link(tmp_path, sub, "forest", AT)
    assert code and social.INVITE_CODE.fullmatch(code)
    view = service.shared_session_view(tmp_path, code, AT)
    poster = view["poster"]
    assert view["text"] == "52 min of Algebra 3. 1 day in a row." and poster["scene"] == "forest"
    assert (poster["title"], poster["big"], poster["unit"], poster["day"]) == (
        *("Algebra 3", "52", "minutes"),
        "29 September",
    )
    # The same session again: the same link, its place brought up to date; an unknown one is the session's.
    assert service.share_session_link(tmp_path, sub, "the moon", AT + timedelta(hours=1)) == code
    assert service.shared_session_view(tmp_path, code, AT)["poster"]["scene"] == "stars"
    links = service.share_links_view(tmp_path, sub, AT)
    assert links["current"]["code"] == code and links["others"] == 0
    # A newer session gets its own link; the older one keeps working until it expires.
    sub = _logged(tmp_path, sub, "30", AT + timedelta(days=1))
    newer = service.share_session_link(tmp_path, sub, "", AT + timedelta(days=1))
    assert newer != code and service.shared_session_view(tmp_path, code, AT) is not None
    links = service.share_links_view(tmp_path, sub, AT + timedelta(days=1))
    assert links["current"]["code"] == newer and links["others"] == 1


def test_a_link_stops_when_taken_down_when_it_expires_and_with_the_plan(tmp_path):
    sub = _logged(tmp_path, _plan(tmp_path))
    code = service.share_session_link(tmp_path, sub, "", AT)
    assert service.stop_share_links(tmp_path, sub, code) == 1
    assert service.shared_session_view(tmp_path, code, AT) is None
    code = service.share_session_link(tmp_path, sub, "", AT)
    last = AT + timedelta(days=social.SHARED_CARD_DAYS)
    assert service.shared_session_view(tmp_path, code, last - timedelta(minutes=1)) is not None
    assert service.shared_session_view(tmp_path, code, last + timedelta(minutes=1)) is None
    assert Store(tmp_path).sweep(now=last + timedelta(days=1)) == 0  # the plan stays, the link goes
    assert social.shared_cards_of(Store(tmp_path), sub.token, AT) == []
    code = service.share_session_link(tmp_path, sub, "", AT)
    assert service.delete_subscription(tmp_path, sub.token)
    assert service.shared_session_view(tmp_path, code, AT) is None
    assert service.shared_session_view(tmp_path, "not a code at all", AT) is None


def test_the_page_carries_a_preview_without_the_students_name(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _logged(tmp_path, _plan(tmp_path))
    config = Config(
        store=tmp_path,
        clock=lambda: AT,
        background=False,
        sweep_every=None,
        remind_every=None,
        base_url="https://plan.example.eu",
    )
    with TestClient(create_app(config)) as web:
        show = unescape(web.get(f"/p/{sub.token}/show").text)
        assert 'name="send" value="whatsapp"' in show and "never your name" in show
        # One tap: the page is made and WhatsApp opens with the card's words and the link.
        sent = web.post(
            f"/p/{sub.token}/show/link", data={"scene": "rain", "send": "whatsapp"}, follow_redirects=False
        )
        assert sent.status_code == 303 and sent.headers["location"].startswith("https://wa.me/?text=")
        words = unquote(sent.headers["location"].split("text=", 1)[1])
        code = service.share_links_view(tmp_path, sub, AT)["current"]["code"]
        assert words == f"52 min of Algebra 3. 1 day in a row. https://plan.example.eu/shared/{code}"
        show = unescape(web.get(f"/p/{sub.token}/show").text)
        assert f'value="https://plan.example.eu/shared/{code}"' in show and "Take it down" in show

        page = web.get(f"/shared/{code}")
        assert page.status_code == 200 and page.headers["x-robots-tag"] == "noindex, nofollow"
        assert page.headers["cache-control"] == "no-store"
        html = unescape(page.text)
        assert '<meta property="og:title" content="52 min of Algebra 3. 1 day in a row.">' in html
        picture = "https://plan.example.eu/static/icons/icon-512.png"
        assert f'<meta property="og:image" content="{picture}">' in html
        assert f'<meta property="og:url" content="https://plan.example.eu/shared/{code}">' in html
        assert '<meta name="robots" content="noindex, nofollow">' in html
        assert "ada_b" not in html and sub.token not in html  # no name, no way into the plan
        assert 'href="/"' in html  # the way to a plan of one's own
        # The poster is drawn there, on the device that opens it, signed with the address it came from.
        assert '"scene": "rain"' in html and '"where": "while it rained"' in html
        assert 'data-by="plan.example.eu"' in html and "show.js" in html
        assert web.get(f"/shared/{code}.svg").status_code == 404

        # Taken down, the link says so at once, still unlisted.
        web.post(f"/p/{sub.token}/show/link/stop", data={"code": code})
        gone = web.get(f"/shared/{code}")
        assert gone.status_code == 404 and "taken down or has expired" in unescape(gone.text)
        assert gone.headers["x-robots-tag"] == "noindex, nofollow"


def test_the_page_speaks_the_language_the_session_was_sent_in(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    sub = _plan(tmp_path, "it")
    sub = _logged(tmp_path, sub)
    code = service.share_session_link(tmp_path, sub, "", AT)
    config = Config(store=tmp_path, clock=lambda: AT, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        html = unescape(web.get(f"/shared/{code}", headers={"accept-language": "en-GB"}).text)
        assert "52 min di Algebra 3." in html and "Pianifica il tuo studio" in html
        assert "senza nome" in html and '"where": "di studio"' in html


def test_a_link_made_before_the_posters_still_works(tmp_path):
    """What its card said then is what its poster says now (D420), under the stars: it kept no place."""
    sub = _logged(tmp_path, _plan(tmp_path))
    was = {
        **{"course": "Algebra 3", "minutes": 52, "duration": "52 min", "day": "29 Sep", "timed": True},
        **{
            "answered": 14,
            "recalled": 12,
            "added": 9,
            "rank": None,
            "style": "desk",
            "streak": 3,
            "lang": "en",
        },
    }
    code = social.share_card(Store(tmp_path), sub.token, "a-post", was, AT)
    view = service.shared_session_view(tmp_path, code, AT)
    assert view["text"] == "52 min of Algebra 3. 12 of 14 self-tests recalled. 3 days in a row."
    poster = view["poster"]
    assert (poster["scene"], poster["seen"], poster["day"]) == ("stars", 2, "29 Sep")
    assert poster["facts"] == ["12 of 14 recalled", "3 days in a row"]
