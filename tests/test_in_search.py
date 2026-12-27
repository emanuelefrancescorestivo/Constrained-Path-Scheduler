"""What a search engine may list (D361): the pages for someone without a plan, on the app's own public
address, each in its four languages; and nothing else, whichever way it is asked for."""

from __future__ import annotations

import re
from datetime import date, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import i18n
from cps.web import Config, create_app
from cps.web.app import IN_SEARCH, SESSION_COOKIE

HERE = "https://study.example"
SHUT = '<meta name="robots" content="noindex, nofollow">'


def _web(tmp_path, base_url: str | None = HERE, **extra) -> TestClient:
    config = Config(
        store=tmp_path, base_url=base_url, background=False, sweep_every=None, remind_every=None, **extra
    )
    # At its own address, as a browser is: a cookie sent over https alone comes back.
    return TestClient(create_app(config), base_url=base_url or "http://testserver")


def _shut(answer) -> bool:
    """Whether an answer asks not to be listed, in its header and, a page, in its own line too."""
    page = "text/html" in answer.headers.get("content-type", "") and "<head>" in answer.text
    return answer.headers.get("x-robots-tag", "").startswith("noindex") and (not page or SHUT in answer.text)


@pytest.mark.parametrize("path", IN_SEARCH)
def test_a_public_page_may_be_listed_in_each_language(tmp_path, path):
    web = _web(tmp_path)
    each = {lang: HERE + path + ("" if lang == "en" else f"?lang={lang}") for lang in i18n.LANGUAGES}
    for lang in i18n.LANGUAGES:
        answer = web.get(f"{path}?lang={lang}&theme=dark")
        assert answer.status_code == 200 and "x-robots-tag" not in answer.headers
        page = answer.text
        assert 'name="robots"' not in page and f'<link rel="canonical" href="{each[lang]}">' in page
        # The same set on every language's page, itself among them: Google drops a set that is not answered.
        others = dict(re.findall(r'<link rel="alternate" hreflang="([a-z-]+)" href="([^"]+)">', page))
        assert others == {**each, "x-default": HERE + path}
        assert '<meta name="description" content="' in page
    # A robot names no language: what it reads at the plain address is what that address says it is.
    plain = web.get(path)
    assert '<html lang="en"' in plain.text and f'rel="canonical" href="{HERE}{path}"' in plain.text


def test_the_front_page_s_link_says_what_the_app_is(tmp_path):
    """The title is the link a search engine shows, cut at about sixty letters."""
    web = _web(tmp_path)
    said = {
        "en": "study planner",
        "fr": "planning de révisions",
        "it": "piano di studio",
        "es": "plan de estudio",
    }
    for lang, what in said.items():
        title = unescape(re.search(r"<title>([^<]+)</title>", web.get(f"/?lang={lang}").text)[1])
        assert title.startswith("Repetita") and what in title and len(title) <= 60, title


def test_a_robot_finds_them_all_and_is_shut_out_of_nothing(tmp_path):
    web = _web(tmp_path)
    robots = web.get("/robots.txt")
    assert robots.headers["content-type"].startswith("text/plain")
    # A page shut in robots.txt can still be listed from a link to it, its own "noindex" never read.
    assert robots.text == f"User-agent: *\nDisallow:\n\nSitemap: {HERE}/sitemap.xml\n"
    found = web.get("/sitemap.xml")
    assert found.headers["content-type"] == "application/xml"
    listed = [unescape(address) for address in re.findall(r"<loc>([^<]+)</loc>", found.text)]
    assert len(listed) == len(set(listed)) == len(IN_SEARCH) * len(i18n.LANGUAGES)
    for address in listed:
        answer = web.get(address.removeprefix(HERE))
        assert f'<link rel="canonical" href="{address}">' in answer.text and not _shut(answer)


@pytest.mark.parametrize("accounts", [False, True])
def test_nothing_of_a_student_is_listed(tmp_path, accounts):
    web = _web(tmp_path, accounts=accounts)
    soon = (date.today() + timedelta(days=14)).isoformat()
    made = web.post("/start", data={"lang": "en", "exams": "1", "s0_name": "Algebra", "s0_exam": soon})
    plan = re.search(r"/p/[A-Za-z0-9_-]+", str(made.url))[0]
    assert made.status_code == 200 and _shut(made)
    for page in ("", "/week", "/courses", "/you", "/settings"):
        answer = web.get(plan + page)
        assert answer.status_code == 200 and plan in str(answer.url) and _shut(answer), page
    if accounts:  # the browser that made a plan is signed in: no page is a stranger's any more
        assert SESSION_COOKIE in web.cookies
        assert all(_shut(web.get(path, follow_redirects=False)) for path in IN_SEARCH)
        web.cookies.clear()
        asked = web.get(plan)  # the plan's address in a stranger's hands: the page to sign in
        assert "/account/signin" in str(asked.url) and _shut(asked)


@pytest.mark.parametrize(
    "path",
    [
        "/privacy",  # the owner's name and address are on it, and on the terms
        "/terms",
        "/account/signin",
        "/?class=abcdefghjkmn",  # a class's courses, brought by its link
        "/start?class=abcdefghjkmn",
        "/start?made=1",
        "/c/abcdefghjkmn",
        "/g/abcdefghjkmn",
        "/shared/abcdefghjkmn",
        "/p/not-a-plan-of-anyone",
        "/nothing-here",
        "/sitemap.xml",
        "/robots.txt",
    ],
)
def test_every_other_address_says_not_to(tmp_path, path):
    assert _shut(_web(tmp_path, accounts=True).get(path))


def test_a_refused_question_is_not_a_page_to_list(tmp_path):
    refused = _web(tmp_path).post("/start", data={"tz": "Europe/Paris"})
    assert refused.status_code == 400 and _shut(refused)


@pytest.mark.parametrize("extra", [{"base_url": None}, {"demo": lambda year: ""}])
def test_a_demo_or_a_computer_at_home_is_not_listed(tmp_path, extra):
    web = _web(tmp_path, **extra)
    assert all(_shut(web.get(path)) for path in IN_SEARCH)
    assert web.get("/robots.txt").status_code == web.get("/sitemap.xml").status_code == 404
