"""A page for each timetable system (D390), for whoever looks for "my Pegasus timetable on my phone" and not
for an app: the steps to its link, how each calendar takes it in its maker's own words, and only then what
else it can do. That a search engine may list them, in each language, is in test_in_search.py, which goes
through `IN_SEARCH`."""

from __future__ import annotations

import re
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import i18n, service
from cps.web import Config, create_app

OWN = {  # words of the steps that are one system's alone
    "pegasus": "Mon Emploi du Temps ICAL",
    "ade": "Générer URL",
    "hyperplanning": ".ical",
    "italy": "University Planner",
    "moodle": None,  # Moodle's own words, below
}
# The labels each maker's help gives, read there on 2026-12-30: Apple 102301, Google 37100, Microsoft
# cff1429c.
MAKERS = {
    "en": ("Add Subscription Calendar", "From URL", "Subscribe from web"),
    "fr": ("Ajouter un calendrier avec abonnement", "À partir de l'URL", "S'abonner à partir du web"),
    "it": ("Aggiungi calendario con iscrizione", "Da URL", "Sottoscrivi dal Web"),
    "es": ("Añadir Suscripción a Calendario", "Desde URL", "Suscribirse desde web"),
}


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
@pytest.mark.parametrize("way", service.GUIDED_WAYS)
def test_one_system_from_its_link_to_a_calendar(web, way, lang):
    answer = web.get(f"/guide/{way}?lang={lang}")
    page = unescape(answer.text)
    assert answer.status_code == 200 and f'<html lang="{lang}"' in page
    assert len(re.findall("<h1", page)) == 1
    # Its own steps, and no other system's.
    for other, words in OWN.items():
        if words:
            assert (words in page) == (other == way), (way, other)
    if way == "moodle":
        assert all(word in page for word in service.MOODLE_EXPORT_WORDS[lang].values())
    # Italy's address is a page's, not a calendar's: only the app reads it.
    assert all((label in page) == (way != "italy") for label in MAKERS[lang])
    assert f'href="/start?lang={lang}"' in page
    others = set(re.findall(rf'href="/guide/(\w+)\?lang={lang}"', page))
    assert others == set(service.GUIDED_WAYS) - {way}


def test_the_link_pasted_there_is_sent_to_nobody(web):
    """The field is shown by its script, which makes a tap of the link; it is in no form and has no name."""
    page = web.get("/guide/pegasus").text
    card = re.search(r'<div class="card guide-one" id="one-tap" hidden>.*?</div>\s*<small', page, re.S)[0]
    assert "<form" not in page and " name=" not in card
    script = web.get(re.search(r'src="([^"]+guide\.js[^"]*)"', page)[1]).text
    assert not re.search(r"fetch\(|sendBeacon|XMLHttpRequest|localStorage", script)


def test_the_guide_leads_to_each_and_no_other_name_is_a_page(web):
    page = web.get("/guide?lang=it").text
    assert set(re.findall(r'href="/guide/(\w+)\?lang=it"', page)) == set(service.GUIDED_WAYS)
    for way in ("google", "have", "nothing"):
        assert web.get(f"/guide/{way}").status_code == 404
