"""The shield (DECISIONS.md D321; the owner's yes to the plan of Focus, 2026-12-24): the apps a
student chose wait while a session runs.

No page can block an app (D196). An iPhone can ask, though: a shortcut the student adds once runs
by itself each time one of those apps is opened, reads one address of Repetita, and goes back to the
Home Screen when the answer names Repetita. The address is the student's own (a code, never the plan's
token) and says one thing: whether a session runs, and how long is left. Nothing tells the server which
app was opened, and outside a session nothing is kept of having asked.

Here: the codes, and the numbers the answer is made with. The words are `service.shield_answer`'s.
"""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta

from .store import Store

CODE = re.compile(r"[A-Za-z0-9_-]{12}")
FREE = "free"  # the answer that lets the app open: anything without the app's name does
OPEN_FOR = timedelta(minutes=5)  # "Open my apps": how long they open during a session
TRIAL = timedelta(minutes=3)  # "Try it": how long the phone is told that a session runs
SAME = timedelta(seconds=4)  # asked twice this near, one app was opened, not two
MOST = 999  # temptations counted in one session

# The two pages outside the app that a student sets the shield up with. Both are the owner's to
# publish, and until they are here the app does not offer what needs them:
SHORTCUT = ""  # the shortcut's iCloud link, once made and tried on an iPhone
EXTENSION = ""  # the browser extension's page in the Chrome Web Store (D198)


def code_of(store: Store, token: str, *, renew: bool = False, now: datetime | None = None) -> str:
    """The code of a plan's address, made when first asked for; a new one replaces it, and the old
    address answers as one nobody has. Two pages opening at once end with the same code."""
    made = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    with store.connection() as db:
        if renew:
            db.execute("DELETE FROM shields WHERE token = ?", (token,))
        db.execute(
            "INSERT OR IGNORE INTO shields (code, token, created) VALUES (?, ?, ?)",
            (secrets.token_urlsafe(9), token, made),
        )
        row = db.execute("SELECT code FROM shields WHERE token = ?", (token,)).fetchone()
    return str(row[0])


def owner_of(store: Store, code: str) -> str | None:
    """The plan an address belongs to; None for one that is nobody's (any more)."""
    if not CODE.fullmatch(code):
        return None
    with store.connection() as db:
        row = db.execute("SELECT token FROM shields WHERE code = ?", (code,)).fetchone()
    return str(row[0]) if row else None
