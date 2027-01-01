"""
The last change made by hand on a calendar, taken back whole (DECISIONS.md D412), and the week as it was
before the student began to set it (D414).

A session moved can take the place of another, which goes elsewhere: moved back, the other would stay where it
went. So the plan as it was before the change is kept for a few minutes, in the server's memory and not in the
store, and put back as long as nothing else has changed since.
"""

from __future__ import annotations

import hashlib
import json
import threading
import zlib
from collections import OrderedDict
from datetime import datetime, timedelta

from cps import service

KEPT = timedelta(minutes=15)
WEEK_KEPT = timedelta(hours=3)
PLANS = 200  # a few tens of kilobytes each
PARTS = ("subjects", "busy_rows", "options", "plan")  # what a change on the calendar may touch


def _packed(subscription: service.Subscription) -> bytes:
    data = subscription.to_dict()
    return json.dumps({k: data.get(k) for k in PARTS}, sort_keys=True, default=str).encode("utf-8")


class Undo:
    def __init__(self, lasts: timedelta = KEPT) -> None:
        self._lasts = lasts
        self._kept: OrderedDict[str, tuple[datetime, str, bytes]] = OrderedDict()
        self._lock = threading.Lock()

    def keep(
        self, token: str, before: service.Subscription, after: service.Subscription, now: datetime
    ) -> None:
        """What `token`'s plan was before the change that made it `after`."""
        then = (now + self._lasts, hashlib.sha256(_packed(after)).hexdigest(), zlib.compress(_packed(before)))
        with self._lock:
            self._kept[token] = then
            self._kept.move_to_end(token)
            while len(self._kept) > PLANS:
                self._kept.popitem(last=False)

    def follow(self, token: str, after: service.Subscription) -> None:
        """Another change on top of what is kept: still the same plan to go back to."""
        with self._lock:
            if token in self._kept:
                until, _digest, before = self._kept[token]
                self._kept[token] = (until, hashlib.sha256(_packed(after)).hexdigest(), before)

    def take(self, token: str, now: datetime) -> tuple[str, dict] | None:
        """The digest the plan must still have, and the parts to put back; once, and None after a while."""
        with self._lock:
            kept = self._kept.pop(token, None)
        if kept is None or kept[0] <= now:
            return None
        return kept[1], json.loads(zlib.decompress(kept[2]))

    @staticmethod
    def back(current: service.Subscription, digest: str, parts: dict) -> service.Subscription:
        """The plan as it was; refused when something else has changed since."""
        if hashlib.sha256(_packed(current)).hexdigest() != digest:
            raise service.nothing_to_undo()
        return service.Subscription.from_dict({**current.to_dict(), **parts})
