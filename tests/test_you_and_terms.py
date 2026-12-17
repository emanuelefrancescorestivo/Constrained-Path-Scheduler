"""
You in small groups (DECISIONS.md D265) and the terms brought up to date (D266). The owner: "too blocky,
divide them"; "repetita.eu/terms … need to update this".

What must hold: You shows five small groups in their order (D280: Progress, Flashcards with the games, Focus
first), the tour's three steps still on their groups; Progress's four tabs, each lit on its own page and the
sidebar's Progress lit on all four; the terms are dated 16 December 2026 and say how Moodle is read and what
AI makes for a class; the privacy page says that what is made from a course's files is given to classmates
without a name, and that nothing of a student's is sent for what they are given.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parent.parent / "examples" / "sample-semester.ics"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def _web(tmp_path) -> TestClient:
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    return TestClient(create_app(config))


def test_you_shows_five_small_groups_the_games_in_flashcards(tmp_path):
    """D280 (the owner's cleanup B2, B3): Progress holds the map, the rewards and Show off as
    tabs, and the games live in Flashcards, so You's first group is Progress, Flashcards, Focus."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    with _web(tmp_path) as web:
        page = unescape(web.get(f"/p/{sub.token}/you").text)
    groups = re.findall(r'<section class="you-group">\s*<h2 class="section">([^<]+)</h2>', page)
    assert groups == [
        "Your study",
        "Organise",
        "Learning to learn",
        "Behind the app",
        "Your plan",
    ]
    lists = re.findall(r'<ul class="card list you-list"[^>]*>(.*?)</ul>', page, re.S)
    assert [len(re.findall(r"<li>", items)) for items in lists] == [3, 2, 3, 2, 4]
    first = re.findall(r'href="/p/[^/]+/(\w+)"', lists[0])
    assert first == ["progress", "cards", "focus"]
    assert f'href="/p/{sub.token}/play"' not in page and f'href="/p/{sub.token}/sky"' not in page
    for step in ("you-study", "you-learn", "you-plan"):
        assert page.count(f'data-tour="{step}"') == 1


def test_progress_is_one_place_with_four_tabs(tmp_path):
    """D280 (the owner's cleanup B2): Progress, the map, the rewards and Show off are one place; each
    tab keeps its address, is lit where it is, and the sidebar's one row stands for all four."""
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    base = f"/p/{sub.token}"
    tabs = {"progress": "Overview", "sky": "Map", "rewards": "Rewards", "show": "Show off"}
    with _web(tmp_path) as web:
        for path, word in tabs.items():
            page = unescape(web.get(f"{base}/{path}").text)
            strip = re.search(r'<nav class="segmented seg-links progress-tabs"[^>]*>(.*?)</nav>', page, re.S)
            assert strip, path
            links = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', strip.group(1))
            expected = [(f"{base}/{p}", w) for p, w in tabs.items()]
            assert [(href, name) for href, _on, name in links] == expected
            assert [name for _href, on, name in links if on] == [word], path
            side = re.search(r'<aside class="sidebar".*?</aside>', page, re.S).group(0)
            assert f'<a href="{base}/progress" aria-current="page">' in side, path
            assert f'href="{base}/sky"' not in side and f'href="{base}/rewards"' not in side
        # The games live in Flashcards: no row of their own in the sidebar, lit as Flashcards there.
        play = web.get(f"{base}/play").text
        side = re.search(r'<aside class="sidebar".*?</aside>', play, re.S).group(0)
        assert f'href="{base}/play"' not in side and f'<a href="{base}/cards" aria-current="page">' in side


def test_the_terms_and_the_privacy_page_say_what_the_app_does_today(tmp_path):
    with _web(tmp_path) as web:
        terms = unescape(web.get("/terms").text)
        privacy = unescape(web.get("/privacy").text)
        italian = unescape(web.get("/terms?lang=it").text)
    assert "A draft of 16 December 2026" in terms and "13 October" not in terms
    assert "There is no account with a password" not in terms
    assert "Your Moodle" in terms and "also on its own about once a day" in terms
    assert "does not publish them" in terms
    assert "What AI makes for your class" in terms and "their AI on or off" in terms
    assert "given, without your name, to classmates whose Moodle has the same files" in privacy
    assert "nothing of yours is sent for it" in privacy
    assert "Una bozza del 16 dicembre 2026" in italian and "Cosa crea l'AI per la tua classe" in italian
