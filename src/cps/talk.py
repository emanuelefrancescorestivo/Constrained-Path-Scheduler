"""What people say to each other in the community (DECISIONS.md D409): a heart on a comment and an answer
under it, a name in a comment or in a session's words, who a session was spent with, and a challenge.

The owner, on 2027-01-01: "a real social one should be able to react and answer to comments, mention someone
… to challenge them or say they studied together like on Strava". So each works as it does where people know
it from; what is this app's is who it may reach. Somebody is named, asked and challenged only by a person
they follow themselves (`may_name`), on what they may see, and not at all once they say so in their profile.
Being named changes nothing of theirs; "with" and a challenge stand only by their own yes, a no is told to
nobody, and a yes is taken back whenever they like.

Posts, comments and who sees them stay `social`'s: this asks it, and never decides it again.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from . import social
from .i18n import _
from .social import Comment, Post, Profile, SocialError
from .store import Store

# "@lena" in a text: not the middle of an e-mail address or of a link. A full stop after it ends the sentence.
NAMED = re.compile(r"(?<![\w@./-])@([A-Za-z0-9_.]{3,20})")
NAMES_A_TEXT = 5  # the people one comment, or one session's words, can name
WITH_MOST = 5  # the people a session can say it was spent with
CHALLENGE_MINUTES = (60, 120, 300, 600)  # the lengths a challenge offers, of Focus, each on their own
CHALLENGE_LEAST, CHALLENGE_MOST = 15, 1200
CHALLENGE_DAYS = 7  # a challenge lasts this long from the yes
CHALLENGE_SHOWN = timedelta(days=3)  # how it ended stays in sight this long
CHALLENGE_KEPT = timedelta(days=30)  # then it goes, as does an ask nobody answered
CHALLENGES_EACH = 5  # the challenges one student is in, asks included


def handles_in(text: str) -> list[str]:
    """The handles a text names, as written there, each once."""
    found = (m.group(1).rstrip(".").lower() for m in NAMED.finditer(text or ""))
    return list(dict.fromkeys(h for h in found if len(h) >= 3))


def _named_ok(store: Store, token: str) -> bool:
    with store.connection() as db:
        row = db.execute("SELECT named FROM profiles WHERE token = ?", (token,)).fetchone()
    return bool(row and row[0])


def named_ok(store: Store, token: str) -> bool:
    """Whether the people this student follows may name, ask and challenge them: yes until they say no."""
    return _named_ok(store, token)


def set_named_ok(store: Store, token: str, on: bool) -> None:
    with store.connection() as db:
        db.execute("UPDATE profiles SET named = ? WHERE token = ?", (1 if on else 0, token))


def may_name(store: Store, by: str, named: str) -> bool:
    """Whether `by` may name `named`, say they studied together, or challenge them: `named` follows `by`,
    lets people do so, and neither blocked the other."""
    return (
        by != named
        and social.follows(store, named, by)
        and _named_ok(store, named)
        and not social.blocked_between(store, by, named)
    )


def nameable(store: Store, token: str, limit: int = 200) -> list[Profile]:
    """Everyone `token` may name, those they follow back first, then by handle."""
    with store.connection() as db:
        rows = db.execute(
            """
            SELECT p.token FROM follows f JOIN profiles p ON p.token = f.follower
            LEFT JOIN follows b ON b.follower = :v AND b.followed = f.follower AND b.status = 'accepted'
            WHERE f.followed = :v AND f.status = 'accepted' AND p.named = 1 AND NOT EXISTS (
                SELECT 1 FROM blocks x
                WHERE (x.blocker = :v AND x.blocked = p.token) OR (x.blocker = p.token AND x.blocked = :v)
            )
            ORDER BY b.follower IS NULL, p.handle LIMIT :n
            """,
            {"v": token, "n": limit},
        ).fetchall()
    return [p for p in (social.get_profile(store, t) for (t,) in rows) if p is not None]


def linked(store: Store, viewer: str | None, texts: Iterable[str]) -> dict[str, str]:
    """The handles these texts name that are somebody the reader may open, as they write them themselves, by
    the handle in lower case. Nobody across a block: to the reader they are not there."""
    out = {}
    for handle in dict.fromkeys(h for text in texts for h in handles_in(text)):
        person = social.profile_by_handle(store, handle)
        if person is not None and not (viewer and social.blocked_between(store, viewer, person.token)):
            out[handle] = person.handle
    return out


def parts(text: str, links: Mapping[str, str]) -> list[tuple[str, str]]:
    """A text cut where it names somebody in `links` (`linked`): its words, and the handle they open or ""."""
    out, last = [], 0
    for m in NAMED.finditer(text or ""):
        handle = m.group(1).rstrip(".")
        person = links.get(handle.lower())
        if person is None:
            continue
        end = m.start() + 1 + len(handle)
        out += [(text[last : m.start()], ""), (text[m.start() : end], person)]
        last = end
    out.append(((text or "")[last:], ""))
    return [x for x in out if x[0]]


def name_people(
    store: Store, post: Post, text: str, comment: Comment | None = None, now: datetime | None = None
) -> list[str]:
    """Keep who a comment, or a session's own words, names, so that they are told: those its writer may name
    and who may see the post, each once however often the words are saved. Their tokens."""
    by = comment.token if comment else post.token
    told = []
    for handle in handles_in(text)[:NAMES_A_TEXT]:
        person = social.profile_by_handle(store, handle)
        if person is None or not may_name(store, by, person.token):
            continue
        if not social.may_see(store, person.token, post):
            continue
        with store.connection() as db:
            new = db.execute(
                "INSERT OR IGNORE INTO names (post, comment, token, by, created) VALUES (?, ?, ?, ?, ?)",
                (post.id, comment.id if comment else "", person.token, by, social._now(now)),
            ).rowcount
        if new:
            told.append(person.token)
    return told


# -- hearts ------------------------------------------------------------------------------------------------


def _comment(store: Store, comment_id: str) -> tuple[Comment, Post] | None:
    with store.connection() as db:
        row = db.execute(
            "SELECT id, post, token, created, body, hidden, kind, accepted, answers "
            "FROM comments WHERE id = ?",
            (comment_id,),
        ).fetchone()
    post = social.get_post(store, row[1]) if row else None
    if row is None or post is None:
        return None
    i, p, t, c, b, h, k, a, to = row
    return Comment(i, p, t, c, b, bool(h), k, bool(a), to), post


def _seen_comment(store: Store, token: str, comment_id: str) -> tuple[Comment, Post]:
    found = _comment(store, comment_id)
    if found is not None:
        comment, post = found
        hidden = comment.hidden and comment.token != token
        if (
            not hidden
            and social.may_see(store, token, post)
            and not social.blocked_between(store, token, comment.token)
        ):
            return found
    raise SocialError(_("this comment is not, or no longer, there"))


def toggle_like(store: Store, token: str, comment_id: str, now: datetime | None = None) -> tuple[bool, str]:
    """A heart on a comment, or taking it back: whether it is there now, and the post it is under. One a
    person; one's own comment takes the others'."""
    comment, post = _seen_comment(store, token, comment_id)
    if comment.token == token:
        raise SocialError(_("others like your comments; you cannot like your own"))
    if social.get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    with store.connection() as db:
        gone = db.execute(
            "DELETE FROM comment_likes WHERE comment = ? AND token = ?", (comment.id, token)
        ).rowcount
        if not gone:
            db.execute(
                "INSERT INTO comment_likes (comment, token, created) VALUES (?, ?, ?)",
                (comment.id, token, social._now(now)),
            )
    return not gone, post.id


def likes_of(store: Store, comment_ids: Sequence[str], viewer: str) -> dict[str, tuple[int, bool]]:
    """Per comment: its hearts, nobody's across a block, and whether one is the reader's."""
    if not comment_ids:
        return {}
    marks = ",".join("?" * len(comment_ids))
    with store.connection() as db:
        rows = db.execute(
            f"SELECT comment, COUNT(*), MAX(token = ?) FROM comment_likes WHERE comment IN ({marks}) "
            "AND token NOT IN (SELECT blocked FROM blocks WHERE blocker = ?) "
            "AND token NOT IN (SELECT blocker FROM blocks WHERE blocked = ?) GROUP BY comment",
            [viewer, *comment_ids, viewer, viewer],
        ).fetchall()
    found = {comment: (n, bool(mine)) for comment, n, mine in rows}
    return {i: found.get(i, (0, False)) for i in comment_ids}


# -- with --------------------------------------------------------------------------------------------------


def say_with(
    store: Store, token: str, post: Post, handles: Iterable[str], now: datetime | None = None
) -> list[str]:
    """The author says who a session was spent with. Each is asked, and is on the post only by their yes; who
    is no longer among `handles` is taken off it, unless they said no, which is kept so that they are not
    asked about the same session again. The tokens of who is asked now."""
    if post.token != token or post.kind != "session":
        raise SocialError(_("only a study session of yours says who it was with"))
    people = []
    for handle in dict.fromkeys(h.strip().lstrip("@").lower() for h in handles if h.strip()):
        person = social.profile_by_handle(store, handle)
        if person is not None and may_name(store, token, person.token):
            people.append(person.token)
    people = people[:WITH_MOST]
    asked = []
    with store.connection() as db:
        for (who,) in db.execute(
            "SELECT token FROM companions WHERE post = ? AND state != 'no'", (post.id,)
        ).fetchall():
            if who not in people:
                db.execute("DELETE FROM companions WHERE post = ? AND token = ?", (post.id, who))
        for who in people:
            if db.execute(
                "INSERT OR IGNORE INTO companions (post, token, state, created) VALUES (?, ?, 'asked', ?)",
                (post.id, who, social._now(now)),
            ).rowcount:
                asked.append(who)
    return asked


def answer_with(store: Store, token: str, post_id: str, yes: bool, now: datetime | None = None) -> bool:
    """Whether the student was there: yes puts them on the post, no takes them off it, now or later."""
    with store.connection() as db:
        done = db.execute(
            "UPDATE companions SET state = ?, answered = ? WHERE post = ? AND token = ?",
            ("yes" if yes else "no", social._now(now), post_id, token),
        ).rowcount
    if not done:
        raise SocialError(_("this request is not, or no longer, there"))
    return yes


def with_of(store: Store, posts: Sequence[Post], viewer: str | None) -> dict[str, list[tuple[Profile, str]]]:
    """Per post, who it was spent with: who said yes, to everyone who sees the post; who was asked, to its
    author and to themselves alone; who said no, to its author as somebody asked, since nobody is told.
    Nobody across a block with the reader."""
    out: dict[str, list[tuple[Profile, str]]] = {}
    by_id = {p.id: p for p in posts if p.kind == "session"}
    if not by_id:
        return out
    marks = ",".join("?" * len(by_id))
    with store.connection() as db:
        rows = db.execute(
            f"SELECT post, token, state FROM companions WHERE post IN ({marks}) ORDER BY created, rowid",
            list(by_id),
        ).fetchall()
    for post, who, state in rows:
        if state != "yes" and viewer != by_id[post].token and (state == "no" or viewer != who):
            continue
        if viewer and viewer != who and social.blocked_between(store, viewer, who):
            continue
        person = social.get_profile(store, who)
        if person is not None:
            out.setdefault(post, []).append((person, "yes" if state == "yes" else "asked"))
    return out


def asked_with(store: Store, token: str, limit: int = 10) -> list[Post]:
    """The sessions others say they spent with the student, not answered yet, that they may see."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT post FROM companions WHERE token = ? AND state = 'asked' ORDER BY created DESC LIMIT ?",
            (token, limit),
        ).fetchall()
    posts = [social.get_post(store, post) for (post,) in rows]
    return [p for p in posts if p is not None and social.may_see(store, token, p)]


def posts_with(store: Store, viewer: str, person: str, limit: int = 30) -> list[Post]:
    """Others' sessions `person` said they were at, that `viewer` may see: they stand on their profile too."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT c.post FROM companions c JOIN posts p ON p.id = c.post "
            "WHERE c.token = ? AND c.state = 'yes' ORDER BY p.created DESC LIMIT ?",
            (person, limit),
        ).fetchall()
    posts = [social.get_post(store, post) for (post,) in rows]
    return [p for p in posts if p is not None and social.may_see(store, viewer, p)]


# -- challenges --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Challenge:
    """A challenge between two: so many minutes of Focus each, in the week from the yes."""

    id: str
    asker: str
    asked: str
    minutes: int
    created: str
    starts: str | None  # None while it waits for the yes
    ends: str | None

    def other(self, token: str) -> str:
        return self.asked if self.asker == token else self.asker


_CHALLENGE = "id, asker, asked, minutes, created, starts, ends"


def challenges_of(store: Store, token: str, now: datetime | None = None) -> list[Challenge]:
    """The student's challenges, the newest first: those that wait, those that run, and those that ended in
    the last days. One they refused waits on, to its asker alone. What is older goes."""
    moment = now or datetime.now(UTC)
    old = social._now(moment - CHALLENGE_KEPT)
    with store.connection() as db:
        db.execute("DELETE FROM focus_challenges WHERE COALESCE(ends, created) < ?", (old,))
        rows = db.execute(
            f"SELECT {_CHALLENGE} FROM focus_challenges "
            "WHERE (asker = :t OR (asked = :t AND refused = 0)) AND COALESCE(ends, :now) >= :old "
            "ORDER BY created DESC, rowid DESC",
            {"t": token, "now": social._now(moment), "old": social._now(moment - CHALLENGE_SHOWN)},
        ).fetchall()
    found = [Challenge(*r) for r in rows]
    return [d for d in found if not social.blocked_between(store, token, d.other(token))]


def _open(found: Iterable[Challenge], now: datetime) -> list[Challenge]:
    return [d for d in found if d.ends is None or d.ends >= social._now(now)]


def challenge(
    store: Store, token: str, handle: str, minutes: object, now: datetime | None = None
) -> Challenge:
    """Challenge somebody; they see it and choose. One at a time between the same two."""
    moment = now or datetime.now(UTC)
    if social.get_profile(store, token) is None:
        raise SocialError(_("choose a handle first, in your profile"))
    person = social.profile_by_handle(store, handle.strip())
    if person is None or not may_name(store, token, person.token):
        raise SocialError(
            _(
                "only someone who follows you can be challenged: @{handle}",
                handle=handle.strip().lstrip("@")[:40],
            )
        )
    try:
        goal = int(str(minutes))
    except ValueError:
        goal = 0
    if not CHALLENGE_LEAST <= goal <= CHALLENGE_MOST:
        raise SocialError(_("choose how many minutes"))
    mine = _open(challenges_of(store, token, moment), moment)
    if any(d.other(token) == person.token for d in mine):
        raise SocialError(_("there is a challenge between you and @{handle} already", handle=person.handle))
    if max(len(mine), len(_open(challenges_of(store, person.token, moment), moment))) >= CHALLENGES_EACH:
        raise SocialError(_("one is in {n} challenges at most", n=CHALLENGES_EACH))
    new = Challenge(social._new_id(), token, person.token, goal, social._now(moment), None, None)
    with store.connection() as db:
        db.execute(
            "INSERT INTO focus_challenges (id, asker, asked, minutes, created) VALUES (?, ?, ?, ?, ?)",
            (new.id, new.asker, new.asked, new.minutes, new.created),
        )
    return new


def answer_challenge(
    store: Store, token: str, challenge_id: str, yes: bool, now: datetime | None = None
) -> bool:
    """Take a challenge, and its week begins; or not, and it goes: the other is not told."""
    moment = now or datetime.now(UTC)
    ends = social._now(moment + timedelta(days=CHALLENGE_DAYS))
    with store.connection() as db:
        done = db.execute(
            "UPDATE focus_challenges SET starts = :from, ends = :to, refused = :no "
            "WHERE id = :i AND asked = :t AND starts IS NULL AND refused = 0",
            {
                "from": social._now(moment) if yes else None,
                "to": ends if yes else None,
                "no": 0 if yes else 1,
                "i": challenge_id,
                "t": token,
            },
        ).rowcount
    if not done:
        raise SocialError(_("this challenge is not, or no longer, there"))
    return yes


def end_challenge(store: Store, token: str, challenge_id: str) -> None:
    """Either of the two ends a challenge, or its asker takes it back."""
    with store.connection() as db:
        db.execute(
            "DELETE FROM focus_challenges WHERE id = :i AND (asker = :t OR asked = :t)",
            {"i": challenge_id, "t": token},
        )


def focused(store: Store, token: str, since: str) -> list[tuple[str, int]]:
    """The sessions a student timed since then, as `reached` counts them: when each began, and its minutes.
    Whoever sees them or nobody, since a challenge shows their sum alone; typed by hand, none (D67)."""
    with store.connection() as db:
        rows = db.execute(
            "SELECT created, data FROM posts WHERE token = ? AND kind = 'session' AND created >= ?",
            (token, since),
        ).fetchall()
    out = []
    for created, text in rows:
        data = json.loads(text)
        if data.get("timed"):
            began = str(data.get("started") or "")
            at = social._now(datetime.fromisoformat(began)) if began else created
            out.append((at, int(data.get("minutes") or 0)))
    return out


def reached(sessions: Iterable[tuple[str, int]], told: Challenge) -> tuple[int, str | None]:
    """The minutes of a challenge somebody has done, from their sessions as (when it began, minutes), and when
    they got to its length: the beginning of the session that took them there, or None."""
    total, when = 0, None
    for began, minutes in sorted(sessions):
        if told.starts is None or told.ends is None or not told.starts <= began <= told.ends:
            continue
        total += minutes
        if when is None and total >= told.minutes:
            when = began
    return total, when


# -- what happened -----------------------------------------------------------------------------------------

_WHO_OK = """ AND NOT EXISTS (SELECT 1 FROM blocks b
    WHERE (b.blocker = :v AND b.blocked = {who}) OR (b.blocker = {who} AND b.blocked = :v))"""


def happened_since(store: Store, token: str, since: datetime) -> list[tuple[str, str, str, str, str, str]]:
    """What others said to the student since `since`, newest first: (kind, its key, post, who, words, when).
    "answered" and "liked", under their comment; "named", in a comment or in a session's words; "with", a
    session they are asked about, and "with_yes", somebody's yes to theirs; "challenged", "challenge_yes". A
    comment on their own post is `social.happened_since`'s, whoever it names or answers."""
    query = (
        """
        SELECT 'answered', c.id, c.post, c.token, c.body, c.created FROM comments c
        JOIN comments m ON m.id = c.answers JOIN posts p ON p.id = c.post
        WHERE m.token = :v AND c.token != :v AND p.token != :v AND c.hidden = 0 AND c.created >= :s"""
        + _WHO_OK.format(who="c.token")
        + """
        UNION ALL
        SELECT 'liked', l.comment || ':' || l.token, c.post, l.token, c.body, l.created FROM comment_likes l
        JOIN comments c ON c.id = l.comment
        WHERE c.token = :v AND l.token != :v AND l.created >= :s"""
        + _WHO_OK.format(who="l.token")
        + """
        UNION ALL
        SELECT 'named', n.post || ':' || n.comment, n.post, n.by, COALESCE(c.body, ''), n.created FROM names n
        JOIN posts p ON p.id = n.post LEFT JOIN comments c ON c.id = n.comment
        LEFT JOIN comments m ON m.id = c.answers
        WHERE n.token = :v AND n.created >= :s AND p.token != :v AND COALESCE(c.hidden, 0) = 0
          AND COALESCE(m.token, '') != :v"""
        + _WHO_OK.format(who="n.by")
        + """
        UNION ALL
        SELECT 'with', w.post, w.post, p.token, '', w.created FROM companions w JOIN posts p ON p.id = w.post
        WHERE w.token = :v AND w.state = 'asked' AND w.created >= :s"""
        + _WHO_OK.format(who="p.token")
        + """
        UNION ALL
        SELECT 'with_yes', w.post || ':' || w.token, w.post, w.token, '', w.answered FROM companions w
        JOIN posts p ON p.id = w.post
        WHERE p.token = :v AND w.state = 'yes' AND w.answered >= :s"""
        + _WHO_OK.format(who="w.token")
        + """
        UNION ALL
        SELECT 'challenged', d.id, '', d.asker, CAST(d.minutes AS TEXT), d.created FROM focus_challenges d
        WHERE d.asked = :v AND d.starts IS NULL AND d.refused = 0 AND d.created >= :s"""
        + _WHO_OK.format(who="d.asker")
        + """
        UNION ALL
        SELECT 'challenge_yes', d.id, '', d.asked, CAST(d.minutes AS TEXT), d.starts FROM focus_challenges d
        WHERE d.asker = :v AND d.starts >= :s"""
        + _WHO_OK.format(who="d.asked")
        + " ORDER BY 6 DESC"
    )
    with store.connection() as db:
        rows = db.execute(query, {"v": token, "s": social._now(since)}).fetchall()
    seen: Mapping[str, bool] = {
        post: (found := social.get_post(store, post)) is not None and social.may_see(store, token, found)
        for post in {r[2] for r in rows if r[2]}
    }
    return [tuple(r) for r in rows if not r[2] or seen[r[2]]]
