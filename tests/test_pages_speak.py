"""
Every page in the student's language (AUDIT 260).

What must hold: no page of a plan asks its language for a sentence the language does not have. The
sentences marked in the code are checked one by one (tests/test_i18n.py), but words kept in tables are
known there only if someone lists the table, and nobody had listed Edit Today's, the years', the exams'
results: a Spanish student read them in English. Here a made-up student's pages are opened, every link of
theirs followed, and whatever a language is asked for and lacks is named, with the page that asked.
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


def test_no_page_asks_spanish_for_a_sentence_it_lacks(tmp_path, monkeypatch):
    """The three languages have the same sentences (tests/test_i18n.py), so one stands for them."""
    asked: dict[str, set[str]] = defaultdict(set)
    shown = {"page": ""}

    class Watched(dict):
        def get(self, text, default=None):
            if text not in self:
                asked[text].add(shown["page"])
            return super().get(text, default)

    spanish = Watched(i18n.catalogue("es"))
    monkeypatch.setattr(i18n, "catalogue", lambda lang: spanish if lang == "es" else {})
    world = seed_world(tmp_path, real_now=NOW)
    token = add_student(tmp_path, world, "lucia", real_now=NOW, seed=6, lang="es", year="2").token
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    ahead, seen = [f"/p/{token}", f"/p/{token}/profile", f"/p/{token}/feedback"], set()
    with TestClient(create_app(config)) as web:
        while ahead and len(seen) < 300:
            address = ahead.pop(0)
            # One page of each kind: a course for them all, a post for them all.
            kind = re.sub(r"\d{4}-\d\d-\d\d|\d+|(?<=/)[\w-]{12}(?=[/?]|$)", "#", address.replace(token, "T"))
            if kind in seen:
                continue
            seen.add(kind)
            shown["page"] = kind
            answer = web.get(address)
            if not answer.headers.get("content-type", "").startswith("text/html"):
                continue
            assert answer.status_code == 200, kind
            for link in re.findall(r'href="(/(?:p|s)/[^"#]+)"', unescape(answer.text)):
                if token in link and not link.endswith(FILES):
                    ahead.append(link)
    assert len(seen) > 150  # the plan's pages were opened, not one of them
    assert not asked, "\n".join(f"{text!r} on {sorted(pages)[0]}" for text, pages in sorted(asked.items()))
