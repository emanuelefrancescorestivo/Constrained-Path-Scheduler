"""
How long a request may be, whatever it says of itself (AUDIT 327; `cps.web.limits.Bounded`).

What must hold. A request that declares more than the app takes is refused unread. One that declares no
length is read no further than the bound, and refused past it before any page sees it; a short one arrives
whole. Every bound a page has on a file is within the longest request, so that the page's own words are read.
"""

from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import notefiles, service, social
from cps.web import Config, create_app
from cps.web import app as web_app
from cps.web.limits import Bounded

PIECE = b"x" * 1000


def _ask(headers: dict[str, str], pieces: int) -> tuple[int, list[bytes], int]:
    """The answer to a request of so many pieces, what reached the app, and how many pieces were read."""
    reached: list[bytes] = []
    answers: list[dict] = []
    read = 0

    async def app(scope, receive, send) -> None:
        body, more = b"", True
        while more:
            message = await receive()
            body, more = body + message["body"], message.get("more_body", False)
        reached.append(body)
        assert (await receive())["type"] == "http.disconnect"  # what comes after is passed on
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive() -> dict:
        nonlocal read
        if read == pieces:
            return {"type": "http.disconnect"}
        read += 1
        return {"type": "http.request", "body": PIECE, "more_body": read < pieces}

    async def send(message: dict) -> None:
        answers.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
    }
    asyncio.run(Bounded(app, files=9000, words=5000, unsaid=3000)(scope, receive, send))
    return answers[0]["status"], reached, read


def test_a_request_that_does_not_say_its_length_is_read_no_further_than_the_bound():
    chunked = {"transfer-encoding": "chunked"}
    assert _ask(chunked, 3) == (200, [PIECE * 3], 3)
    assert _ask(chunked, 500) == (413, [], 4)


def test_one_that_says_too_much_is_not_read():
    words, files = {"content-type": "application/json"}, {"content-type": "multipart/form-data; boundary=b"}
    assert _ask({**words, "content-length": "5000"}, 5) == (200, [PIECE * 5], 5)
    assert _ask({**words, "content-length": "5001"}, 5) == (413, [], 0)
    assert _ask({**files, "content-length": "9000"}, 9)[0] == 200
    assert _ask({**files, "content-length": "9001"}, 9) == (413, [], 0)
    assert _ask({**words, "content-length": "-1"}, 5) == (413, [], 0)


def test_the_app_refuses_it_where_nobody_has_signed_in(tmp_path):
    config = Config(store=tmp_path, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        long = (b"x" * 1024 * 1024 for _n in range(web_app.MAX_UPLOAD // (1024 * 1024) + 1))
        assert web.post("/signin", content=long).status_code == 413
        short = web.post("/signin", content=iter([b'{"a"', b": 1}"]))
        assert short.status_code == 400 and "not JSON" not in short.text  # read whole, and answered
        assert web.get("/").status_code == 200


def test_every_file_a_page_bounds_is_within_the_longest_request():
    files = (
        notefiles.MAX_BYTES,
        service.FIGURE_FILE_MOST,
        service.MATERIALS_FILE_MOST,
        social.MAX_PDF_BYTES,
        web_app.MAX_POST_UPLOAD,
        web_app.MAX_NOTES_UPLOAD,
    )
    assert max(files) * 2 < web_app.MAX_REQUEST
