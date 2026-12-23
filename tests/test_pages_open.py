"""
Pages that write as they open, opened on several devices at once (AUDIT 223, after 216). A few of
them keep a note: a league's week settled, the badges' points, the news as told, the class's new
cards. What must hold: when another change to the plan keeps winning the race, the page opens
without its note, instead of an error.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("fastapi")

from cps import service
from tests.test_spark_feed import _person, _web

MADE = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)  # a Monday


@pytest.mark.parametrize(
    "page", ["", "/panel", "/progress?more=1", "/community", "/news", "/connections", "/cards"]
)
def test_a_page_opens_when_its_note_loses_the_race(tmp_path, monkeypatch, page):
    sub = _person(tmp_path, "ada")
    web = _web(tmp_path, MADE + timedelta(days=9))
    lost = []

    def loses(*args, **kwargs):
        lost.append(args[1])
        raise service.Conflict("the document changed 3 times during an update")

    monkeypatch.setattr(service, "league_due", lambda *args, **kwargs: True)  # something to settle
    monkeypatch.setattr(service, "update_subscription", loses)
    answer = web.get(f"/p/{sub.token}{page}")
    assert answer.status_code == 200, page
    if page in ("", "/panel", "/progress?more=1", "/community", "/news"):
        assert lost, page  # it did try to write
