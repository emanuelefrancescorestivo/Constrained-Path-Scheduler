"""
The app's name, Repetita (DECISIONS.md D235, the owner's choice of 2026-12-09). What must hold: the
name comes from one place and is never translated; every page's title, the installed app, the
share cards, the calendar export, a passkey and the e-mails say it; "Study plan" stays only where
it names a course's study plan from Moodle (D208), a feature; and the server sends www.<domain>
to the domain itself, the one address students' passkeys belong to.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

from cps import APP_NAME, calendar_io, service

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "src" / "cps" / "web" / "templates"
EXAMPLES = ROOT / "examples"


def test_the_name_comes_from_one_place_and_is_never_translated():
    assert APP_NAME == "Repetita"
    # "Study plan" through _() is left only for the course's study plan from Moodle (D208).
    found = {
        path.name: len(re.findall(r"""_\((["'])Study plan\1\)""", path.read_text(encoding="utf-8")))
        for path in TEMPLATES.iterdir()
        if path.suffix in (".html", ".svg")
    }
    assert {name: n for name, n in found.items() if n} == {"course.html": 1}
    assert 'id="study-plan-title">{{ _("Study plan") }}' in (TEMPLATES / "course.html").read_text(
        encoding="utf-8"
    )


def test_the_server_sends_www_to_the_domain_itself():
    caddy = (ROOT / "deploy" / "hetzner" / "Caddyfile").read_text(encoding="utf-8")
    assert "www.{$CPS_DOMAIN} {\n\tredir https://{$CPS_DOMAIN}{uri} permanent\n}" in caddy
    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    assert "https://repetita.eu/p/*" in manifest["content_scripts"][0]["matches"]


def test_pages_cards_and_the_calendar_say_the_name_in_every_language(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app, sharecards

    now = datetime(2026, 9, 29, 8, 0, tzinfo=UTC)
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 28),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=now,
    )
    sub = service.set_language(service.finish_first_run(sub), "it", now=now)
    config = Config(store=tmp_path, clock=lambda: now, background=False, sweep_every=None, remind_every=None)
    service.save_subscription(tmp_path, sub)
    with TestClient(create_app(config)) as web:
        for lang in ("en", "fr", "it", "es"):
            title = re.search(r"<title>(.*?)</title>", unescape(web.get(f"/?lang={lang}").text), re.S)
            assert title and title.group(1).strip().startswith("Repetita"), lang
        today = unescape(web.get(f"/p/{sub.token}").text)
        assert re.search(r"<title>[^<]*· Repetita</title>", today)
        assert '<meta name="apple-mobile-web-app-title" content="Repetita">' in today
        assert "Piano di studio" not in today.split("</head>")[0]
        installed = web.get(f"/p/{sub.token}/manifest.webmanifest").json()
        assert installed["name"] == installed["short_name"] == "Repetita"
    assert sharecards._signature("ada_b") == "@ada_b · Repetita" and sharecards._signature("") == "Repetita"
    calendar = calendar_io.plan_to_ics([], date(2026, 9, 28))
    assert "X-WR-CALNAME:Repetita" in calendar


@pytest.mark.parametrize("lang", ["en", "fr", "it", "es"])
def test_the_e_mails_name_the_app_not_a_study_plan(lang):
    # AUDIT 164: the owner's first real e-mail, in French, read "E-mail test de ton plan de révision"
    # from Repetita; the three e-mails now name the app wherever they named the plan.
    from cps import i18n, mail

    sent: list[mail.Message] = []
    with i18n.use(lang):
        service.send_test_mail(sent.append, "owner@example.org")
        catalogue = i18n.catalogue(lang)
    (test,) = sent
    assert APP_NAME in test.subject and APP_NAME in test.body
    old = ("study plan", "plan de révision", "piano di studio", "plan de estudio")
    accounts = [key for key in catalogue if key.startswith("Hello,\n\n")] or [
        key for key in i18n.catalogue("fr") if key.startswith("Hello,\n\n")
    ]
    assert len(accounts) == 2
    for key in accounts:
        with i18n.use(lang):
            words = i18n._(key, link="https://example.org/x", app=APP_NAME)
        assert APP_NAME in words.split("\n\n")[1]  # named in the sentence, not only signed
        assert not any(name in words.lower() for name in old), words
    assert not any(name in (test.subject + test.body).lower() for name in old)
