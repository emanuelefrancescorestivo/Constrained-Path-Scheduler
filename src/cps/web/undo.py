"""
The last change made by hand on a calendar, taken back whole (DECISIONS.md D412), the week as it was before
the student began to set it (D414), and a focus session thrown away (D417).

A session moved can take the place of another, which goes elsewhere: moved back, the other would stay where it
went. So the plan as it was before the change is kept for a few minutes, in the server's memory and not in the
store, and what the change touched is put back as long as nothing else has touched it since. What it did not
touch stays as it is now: a page that notes its tour was seen is no reason to refuse (D417).
"""

from __future__ import annotations

import hashlib
import json
import threading
import zlib
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Any

from cps import service

KEPT = timedelta(minutes=15)
WEEK_KEPT = timedelta(hours=3)
PLANS = 200  # a few tens of kilobytes each
PARTS = ("subjects", "busy_rows", "plan", "outcomes")  # the options beside them, one by one
OPTION = "options."


def _pieces(subscription: service.Subscription) -> dict[str, str]:
    """The plan in the pieces a change may touch, each as it would be written."""
    data = subscription.to_dict()
    found = {k: data.get(k) for k in PARTS} | {OPTION + k: v for k, v in (data.get("options") or {}).items()}
    return {k: json.dumps(v, sort_keys=True, default=str) for k, v in found.items()}


def _digests(pieces: dict[str, str]) -> dict[str, str]:
    return {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in pieces.items()}


class Undo:
    def __init__(self, lasts: timedelta = KEPT) -> None:
        self._lasts = lasts
        self._kept: OrderedDict[str, tuple[datetime, dict[str, str], bytes, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def keep(
        self,
        token: str,
        before: service.Subscription,
        after: service.Subscription,
        now: datetime,
        beside: Any = None,
    ) -> None:
        """What `token`'s plan was before the change that made it `after`, and what went with it."""
        was = zlib.compress(json.dumps(_pieces(before)).encode("utf-8"))
        then = (now + self._lasts, _digests(_pieces(after)), was, beside)
        with self._lock:
            self._kept[token] = then
            self._kept.move_to_end(token)
            while len(self._kept) > PLANS:
                self._kept.popitem(last=False)

    def follow(self, token: str, after: service.Subscription) -> None:
        """Another change on top of what is kept: still the same plan to go back to."""
        with self._lock:
            if token in self._kept:
                until, _was_then, before, beside = self._kept[token]
                self._kept[token] = (until, _digests(_pieces(after)), before, beside)

    def beside(self, token: str, now: datetime) -> tuple[bool, Any]:
        """Whether there is something to take back, and what was kept beside the plan."""
        with self._lock:
            kept = self._kept.get(token)
        return (True, kept[3]) if kept is not None and kept[0] > now else (False, None)

    def take(self, token: str, now: datetime) -> tuple[dict[str, str], dict[str, str]] | None:
        """The digests the change left, and the pieces as they were before it; once, None after a while."""
        with self._lock:
            kept = self._kept.pop(token, None)
        if kept is None or kept[0] <= now:
            return None
        return kept[1], json.loads(zlib.decompress(kept[2]))

    @staticmethod
    def back(
        current: service.Subscription, left: dict[str, str], before: dict[str, str]
    ) -> service.Subscription:
        """The plan as it was; refused when what the change touched has been touched again since."""
        was, now = _digests(before), _digests(_pieces(current))
        data = current.to_dict()
        options = dict(data.get("options") or {})
        for piece in {*was, *left}:
            if was.get(piece) == left.get(piece):
                continue  # not of this change
            if now.get(piece) != left.get(piece):
                raise service.nothing_to_undo()
            if not piece.startswith(OPTION):
                data[piece] = json.loads(before[piece])
            elif piece in before:
                options[piece.removeprefix(OPTION)] = json.loads(before[piece])
            else:
                options.pop(piece.removeprefix(OPTION), None)
        return service.Subscription.from_dict({**data, "options": options})
