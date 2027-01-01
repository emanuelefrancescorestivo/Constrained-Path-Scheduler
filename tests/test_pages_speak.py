"""
Every page of a plan, opened once by following its links: in the student's language (AUDIT 260), and in its
place in the menu (AUDIT 337).

What must hold: no page of a plan asks its language for a sentence the language does not have. The
sentences marked in the code are checked one by one (tests/test_i18n.py), but words kept in tables are
known there only if someone lists the table, and nobody had listed Edit Today's, the years', the exams'
results: a Spanish student read them in English. Here a made-up student's pages are opened, every link of
theirs followed, and whatever a language is asked for and lacks is named, with the page that asked.
And the page an arrow leads back to lights the same place of the bar as the page it is on: "The science
behind it" is opened from You, and went back to Today.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import i18n
from cps.showcase import add_student, seed_world
from cps.web import Config, create_app

NOW = datetime(2026, 12, 17, 8, 20, tzinfo=UTC)
FILES = (".ics", ".svg", ".png", ".webmanifest")


def _kind(address: str) -> str:
    """One page of each kind: a course for them all, a post for them all."""
    return re.sub(r"\d{4}-\d\d-\d\d|\d+|(?<=/)[\w-]{12}(?=[/?]|$)", "#", address)


@pytest.fixture(scope="module")
def walked(tmp_path_factory):
    """The pages by kind, and what the language was asked for and lacks, by the pages that asked."""
    asked: dict[str, set[str]] = defaultdict(set)
    shown = {"page": ""}

    class Watched(dict):
        def get(self, text, default=None):
            if text not in self:
                asked[text].add(shown["page"])
            return super().get(text, default)

    where = tmp_path_factory.mktemp("walk")
    spanish = Watched(i18n.catalogue("es"))
    pages: dict[str, str] = {}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(i18n, "catalogue", lambda lang: spanish if lang == "es" else {})
        world = seed_world(where, real_now=NOW)
        token = add_student(where, world, "lucia", real_now=NOW, seed=6, lang="es", year="2").token
        config = Config(store=where, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
        ahead, seen = [f"/p/{token}", f"/p/{token}/profile", f"/p/{token}/feedback"], set()
        with TestClient(create_app(config)) as web:
            while ahead and len(seen) < 300:
                address = ahead.pop(0)
                kind = _kind(address.replace(token, "T"))
                if kind in seen:
                    continue
                seen.add(kind)
                shown["page"] = kind
                answer = web.get(address)
                if not answer.headers.get("content-type", "").startswith("text/html"):
                    continue
                assert answer.status_code == 200, kind
                pages[kind] = unescape(answer.text).replace(token, "T")
                for link in re.findall(r'href="(/(?:p|s)/[^"#]+)"', unescape(answer.text)):
                    if token in link and not link.endswith(FILES):
                        ahead.append(link)
    assert len(seen) > 150  # the plan's pages were opened, not one of them
    return pages, asked


def test_no_page_asks_spanish_for_a_sentence_it_lacks(walked):
    """The three languages have the same sentences (tests/test_i18n.py), so one stands for them."""
    _pages, asked = walked
    assert not asked, "\n".join(f"{text!r} on {sorted(pages)[0]}" for text, pages in sorted(asked.items()))


def test_no_page_shows_a_record_where_a_name_belongs(walked):
    """AUDIT 344: the new-task sheet, on every page, offered the page's own courses: on Courses and on the
    lectures missed they are records, and the menu listed them as the code writes them."""
    pages, _asked = walked
    raw = {kind: found[0] for kind, page in pages.items() if (found := re.search(r"\{'\w+': .{0,40}", page))}
    assert not raw
    sheets = [re.search(r'<select id="qa-course".*?</select>', page, re.S) for page in pages.values()]
    offered = {tuple(re.findall(r'<option value="([^"]*)"', sheet[0])) for sheet in sheets if sheet}
    assert len(offered) == 1 and "Algebra 3" in offered.pop()  # the same names on every page


def _lit(page: str) -> str | None:
    """The place a phone's bars light: one of the bar's, or the courses, in the top bar. None for Focus, the
    bar's middle, which is a button there."""
    bars = re.findall(r'<nav class="tabbar".*?</nav>|<a class="[^"]*topbar-courses"[^>]*>', page, re.S)
    lit = [a for bar in bars for a in re.findall(r"<a [^>]*>", bar) if 'aria-current="page"' in a]
    assert len(lit) <= 1
    return re.search(r'href="([^"]+)"', lit[0]).group(1) if lit else None


def _way(page: str) -> str | None:
    """Where the arrow at a page's head leads, by its template."""
    found = re.search(
        r'<p class="back"><a href="([^"]+)">|<a class="[^"]+" data-way[^>]* href="([^"]+)"', page
    )
    return (found.group(1) or found.group(2)).partition("#")[0] if found else None


def test_the_arrow_leads_up_the_same_branch_of_the_menu(walked):
    """AUDIT 337: a page and the one its arrow leads to are in the same place, up to a page with no arrow."""
    pages, _asked = walked
    ways = {kind: way for kind, page in pages.items() if (way := _way(page))}
    assert len(ways) > 60 and ways["/p/T/science"] == "/p/T/you" and ways["/p/T/how"] == "/p/T/science"
    astray = {}
    for kind, way in ways.items():
        above = pages.get(_kind(way)) or pages[_kind(way.partition("?")[0])]
        if _lit(above) != _lit(pages[kind]):
            astray[kind] = (_lit(pages[kind]), way, _lit(above))
        steps = [kind]
        while way := ways.get(_kind(steps[-1])):
            assert _kind(way) not in map(_kind, steps), steps
            steps.append(way)
    assert not astray
    # The pages that explain the app are You's, and say so in the bar and in the laptop's sidebar.
    for name in ("garden", "science", "how", "news"):
        assert _lit(pages[f"/p/T/{name}"]) == "/p/T/you"


def test_a_control_is_one_thing_with_one_name(walked):
    """AUDIT 357: what axe-core found on these pages, held without a browser. Nothing to press inside what
    opens a fold, a pressed state on buttons alone, each name on a page once, and a title on every page."""
    pages, _asked = walked
    wrong: dict[str, set[str]] = defaultdict(set)
    for kind, whole in pages.items():
        page = re.sub(r"<template\b.*?</template>", "", whole, flags=re.S)
        for summary in re.findall(r"<summary\b.*?</summary>", page, re.S):
            if re.search(r"<(?:a|button|input|select)\b", summary):
                wrong["a control inside a fold's own"].add(kind)
        if re.search(r"<a\b[^>]*\saria-pressed=", page):
            wrong["a link that says it is pressed"].add(kind)
        if "<h1" not in page:
            wrong["no title"].add(kind)
        names = re.findall(r'\sid="([^"]+)"', page)
        wrong["a name given twice"].update(f"{kind}#{n}" for n in set(names) if names.count(n) > 1)
    assert not {what: sorted(where)[:8] for what, where in wrong.items() if where}
