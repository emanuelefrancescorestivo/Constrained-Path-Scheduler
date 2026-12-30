"""
Rate limits, in memory: enough for one server process, which is what the pilot
runs (docs/ROADMAP.md, D3). They bound what one address can make the server do
(read timetable links for strangers, replan), not what a determined attacker with
many addresses can; that needs the host's own protection. And how long a request
may be, whatever it says of itself (`Bounded`).
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class Limiter:
    """At most `limit` events per `seconds` for each key, over a sliding window.
    Keeps at most `max_keys` keys, forgetting the least recently seen."""

    def __init__(
        self,
        limit: int,
        seconds: float,
        *,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.seconds = seconds
        self.max_keys = max_keys
        self.clock = clock
        self._seen: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self._lock:
            times = self._seen.pop(key, None) or deque()
            while times and times[0] <= now - self.seconds:
                times.popleft()
            allowed = len(times) < self.limit
            if allowed:
                times.append(now)
            self._seen[key] = times
            while len(self._seen) > self.max_keys:
                self._seen.popitem(last=False)
            return allowed


class Bounded:
    """The longest a request may be, whether it says its length or not (AUDIT 327). The pages bound what they
    take against the length a request declares; one that declares none (`Transfer-Encoding: chunked`, which a
    browser does not use for what these pages send) went past them all and was read whole into memory. What
    says too much is refused unread: more than `files` bytes of a form with files, kept on disk as they come,
    or `words` of anything else. What says nothing is read here first, as far as `unsaid` bytes."""

    def __init__(self, app: ASGIApp, *, files: int, words: int, unsaid: int) -> None:
        self.app = app
        self.files = files
        self.words = words
        self.unsaid = unsaid

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        said = headers.get(b"content-length")
        if said is not None:
            most = self.files if headers.get(b"content-type", b"").startswith(b"multipart/") else self.words
            if not said.isdigit() or int(said) > most:
                return await self.refuse(send)
            return await self.app(scope, receive, send)
        if b"transfer-encoding" not in headers:  # no body at all
            return await self.app(scope, receive, send)
        body, more = bytearray(), True
        while more:
            message = await receive()
            if message["type"] != "http.request":  # gone before it was whole
                return None
            body += message.get("body", b"")
            if len(body) > self.unsaid:
                return await self.refuse(send)
            more = message.get("more_body", False)
        read = False

        async def whole() -> Message:
            nonlocal read
            if read:
                return await receive()
            read = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, whole, send)

    @staticmethod
    async def refuse(send: Send) -> None:
        body = b"Refused: this is longer than anything these pages take."
        headers = [
            (b"content-type", b"text/plain; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),  # what is left of it is not read
        ]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})
