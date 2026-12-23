"""
Pages that write as they open, opened on several devices at once (AUDIT 223, after 216). A few of
them keep a note: a league's week settled, the badges' points, the news as told, the class's new
cards, a weekly note as read (AUDIT 226). What must hold: when another change to the plan keeps
winning the race, the page opens without its note, instead of an error.
"""

from __future__ import annotations

import ast
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from cps import service
from tests.test_spark_feed import _person, _web

MADE = datetime(2026, 10, 5, 6, 0, tzinfo=UTC)  # a Monday


@pytest.mark.parametrize(
    "page",
    ["", "/panel", "/progress?more=1", "/community", "/news", "/connections", "/cards", "/weekly/rereading"],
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
    if page in ("", "/panel", "/progress?more=1", "/community", "/news", "/weekly/rereading"):
        assert lost, page  # it did try to write


def test_no_page_writes_as_it_opens_without_standing_the_race():
    """Found three times by hand (AUDIT 216, 223, 226): every page that changes the plan as it opens does
    it through `noted`, or leaves the change out when it loses the race."""
    app = Path(__file__).resolve().parent.parent / "src" / "cps" / "web" / "app.py"
    pages = [
        node
        for node in ast.walk(ast.parse(app.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(ast.unparse(d).startswith("app.get(") for d in node.decorator_list)
    ]
    assert len(pages) > 100

    def bare(node: ast.AST, safe: bool = False) -> list[int]:
        if isinstance(node, ast.With):
            safe = safe or any("service.Conflict" in ast.unparse(i.context_expr) for i in node.items)
        if isinstance(node, ast.Try):
            safe = safe or any("Conflict" in ast.unparse(h.type) for h in node.handlers if h.type)
        found = []
        if (
            isinstance(node, ast.Call)
            and ast.unparse(node.func) == "service.update_subscription"
            and not safe
        ):
            found.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            found += bare(child, safe)
        return found

    assert [(p.name, bare(p)) for p in pages if bare(p)] == []
