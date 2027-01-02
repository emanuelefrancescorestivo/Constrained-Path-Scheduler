"""What AI costs and what it gives back, for the owner (DECISIONS.md D312).

The owner keeps the month's cap where it is and lets it run out on purpose, to learn how the
students use AI before deciding what to make cheaper. This module reads the ledger
(`ai_usage`, D12) and what a limit stopped (`ai_refused`) and says, for one month:

- how fast the money goes, and the day it ends or ended;
- which part of the app it goes to, what a call of each costs, how many gave nothing usable,
  and what the same calls would have cost on another model, at the same length;
- what was asked after the limit, and about what answering it would have cost;
- what a class got once and shared, and how many of its flashcards were ever studied.

Counts over every plan. A plan's token is used to count students and never leaves this module:
the file of calls numbers the students in an order of its own, new each time.
"""

from __future__ import annotations

import csv
import io
import json
import random
import statistics
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from . import ai as _ai
from .store import Store

# The parts of the app that ask a model, in the ledger's words and the owner's.
PARTS: dict[str, str] = {
    "auto-cards": "A class's flashcards",
    "auto-cards-check": "The check of a class's flashcards",
    "auto-summary": "Week summaries",
    "games": "The games' questions, a lecture at a time",
    "games-check": "The check of the questions by the small model",
    "auto-games": "The latest lectures' questions, as the server made them until 27 December",
    "trial": "Your trials of who writes the questions",
    "study-plan": "Course plans from Moodle",
    "threads": "What a course's topics rest on, once a class",
    "cards": "Flashcards a student asked for",
    "cards-check": "The check of the flashcards asked for",
    "cards-more": "Flashcards from the rest of long notes",
    "cards-more-check": "The check of those from the rest of long notes",
    "open-questions": "The open questions of mock exams, once a lecture",
    "mock-check": "A mock exam's answers looked at",
    "brief": "Assignments read for a project's page",
    "coach": "Questions to Spark",
    "explained": "Sessions explained to Spark",
    "task": "A task typed in one line",
    "review": "The weekly review",
    "check": "Your own tests of the AI",
}
# The class's material (D248, D260, D263): where each copy is kept, and the parts that made it.
MATERIAL = (
    ("file_cards", ("auto-cards", "auto-cards-check"), "Flashcards from the files"),
    ("file_summaries", ("auto-summary",), "Week summaries"),
    ("file_games", ("games", "games-check", "auto-games"), "The games' questions"),
    ("file_plans", ("study-plan",), "Course plans"),
    ("file_open", ("open-questions",), "Open questions for mock exams"),
)
PACE_DAYS = 7  # the pace is the last week's


def month_of(text: str, now: datetime) -> date:
    """The first day of the month asked for ("2026-12"), this month's when it is none or ahead."""
    this = now.astimezone(UTC).date().replace(day=1)
    try:
        asked = datetime.strptime(text, "%Y-%m").date()
    except ValueError:
        return this
    return min(asked, this)


def next_month(first: date) -> date:
    return (first + timedelta(days=32)).replace(day=1)


def material(store: Store) -> list[dict]:
    """The class's material, over the server's life: copies made, given again without a call, and
    given to nobody else (`alone`), with what one cost to make on average."""
    out = []
    with store.connection() as db:
        for table, features, label in MATERIAL:
            made, given, alone = db.execute(
                f"SELECT COUNT(*), COALESCE(SUM(uses), 0), COALESCE(SUM(uses = 0), 0) FROM {table}"
            ).fetchone()
            marks = ",".join("?" * len(features))
            (spent,) = db.execute(
                f"SELECT COALESCE(SUM(cost), 0) FROM ai_usage WHERE ok = 1 AND feature IN ({marks})", features
            ).fetchone()
            each = float(spent) / made if made else 0.0
            out.append(
                {
                    "label": label,
                    "made": int(made),
                    "given": int(given),
                    "alone": int(alone),
                    "each": each,
                    "saved": each * int(given),
                }
            )
    return out


def _plain(front: str) -> str:
    return " ".join(str(front).casefold().split())


def cards_studied(store: Store) -> dict:
    """The flashcards written from a class's files: how many were written, how many copies are in
    students' decks, and how many of those were reviewed at least once."""
    with store.connection() as db:
        kept = db.execute("SELECT cards FROM file_cards").fetchall()
        decks = db.execute("SELECT front, reps FROM cards").fetchall()
    written: set[str] = set()
    for (text,) in kept:
        try:
            written |= {_plain(card[0]) for card in json.loads(text)}
        except (ValueError, TypeError, IndexError):
            continue  # a copy that cannot be read is no card
    copies = [int(reps) for front, reps in decks if _plain(front) in written]
    return {"written": len(written), "copies": len(copies), "studied": sum(1 for reps in copies if reps)}


def _wanted(rows: list[tuple]) -> dict[str, int]:
    """The calls a limit stopped, by part: a class's material once for the same files (`what`),
    whoever asked and however many times; anything else each time it was asked."""
    files: dict[str, set[str]] = defaultdict(set)
    asked: dict[str, int] = defaultdict(int)
    for _day, _token, feature, _reason, what, times, _first in rows:
        if what:
            files[feature].add(what)
        else:
            asked[feature] += int(times)
    return {f: len(files.get(f, ())) + asked.get(f, 0) for f in {*files, *asked}}


def report(store: Store, first: date, now: datetime, cap: float) -> dict:
    """One month of the ledger, from `first`, in dollars and counts."""
    last = next_month(first)
    lo, hi = first.isoformat(), last.isoformat()
    with store.connection() as db:
        calls = db.execute(
            "SELECT created, token, feature, model, input_tokens, output_tokens, cost, ok FROM ai_usage "
            "WHERE created >= ? AND created < ? ORDER BY created",
            (lo, hi),
        ).fetchall()
        stopped = db.execute(
            "SELECT day, token, feature, reason, what, times, first FROM ai_refused "
            "WHERE day >= ? AND day < ? ORDER BY first",
            (lo, hi),
        ).fetchall()
        # What a call of each part costs on average, over the server's life: this month's may be few.
        usual = {
            str(f): float(c)
            for f, c in db.execute(
                "SELECT feature, AVG(cost) FROM ai_usage WHERE cost > 0 GROUP BY feature"
            ).fetchall()
        }
        (oldest,) = db.execute("SELECT MIN(created) FROM ai_usage").fetchone()

    spent = sum(float(c[6]) for c in calls)
    over = [r for r in stopped if r[3] != "day"]  # the cap, or the share of it: nobody's own limit
    wanted = _wanted(over)

    parts: dict[str, dict] = {}
    for _at, token, feature, model, tokens_in, tokens_out, dollars, ok in calls:
        p = parts.setdefault(
            feature,
            {"feature": feature, "calls": 0, "ok": 0, "dollars": 0.0, "lost": 0.0, "in": 0, "out": 0}
            | {"students": set(), "models": set(), "other": dict.fromkeys(_ai.PRICES, 0.0)},
        )
        p["calls"] += 1
        p["ok"] += int(ok)
        p["dollars"] += float(dollars)
        p["lost"] += 0.0 if ok else float(dollars)
        p["in"] += int(tokens_in)
        p["out"] += int(tokens_out)
        p["models"].add(str(model))
        if token:
            p["students"].add(token)
        for other in p["other"]:
            p["other"][other] += _ai.cost(other, int(tokens_in), int(tokens_out))
    rows = []
    for p in sorted(parts.values(), key=lambda p: (-p["dollars"], p["feature"])):
        n = p["calls"]
        rows.append(
            {
                **p,
                "label": PARTS.get(p["feature"], p["feature"]),
                "students": len(p["students"]),
                "models": sorted(p["models"]),
                "each": p["dollars"] / n if n else 0.0,
                "in": round(p["in"] / n) if n else 0,
                "out": round(p["out"] / n) if n else 0,
                "share": p["dollars"] / spent if spent else 0.0,
            }
        )

    # What the calls stopped by the cap would have cost: the part's usual cost, its check's with it.
    more: list[dict] = []
    for feature, n in wanted.items():
        each = usual.get(feature)
        if each is not None:
            each += usual.get(f"{feature}-check", 0.0)
        more.append(
            {
                "feature": feature,
                "label": PARTS.get(feature, feature),
                "calls": n,
                "students": len({r[1] for r in over if r[2] == feature}),
                "dollars": None if each is None else each * n,
            }
        )
    more.sort(key=lambda m: (-(m["dollars"] or 0.0), m["feature"]))

    by_day: dict[date, float] = defaultdict(float)
    for c in calls:
        by_day[date.fromisoformat(str(c[0])[:10])] += float(c[6])
    today = now.astimezone(UTC).date()
    current = first <= today < last
    until = today if current else last - timedelta(days=1)
    days = [first + timedelta(days=k) for k in range((until - first).days + 1)]

    per_student: dict[str, float] = defaultdict(float)
    for c in calls:
        if c[1]:
            per_student[c[1]] += float(c[6])
    ranked = sorted(per_student.values(), reverse=True)

    pace = ends = whole = None
    if current and calls:
        since = max(today - timedelta(days=PACE_DAYS - 1), date.fromisoformat(str(calls[0][0])[:10]))
        pace = sum(v for d, v in by_day.items() if d >= since) / ((today - since).days + 1)
        whole = spent + pace * (last - today - timedelta(days=1)).days
        if pace > 0 and spent < cap:
            day = today + timedelta(days=int((cap - spent) / pace))
            ends = day if day < last else None

    def first_stop(reason: str) -> date | None:
        at = next((str(r[6]) for r in stopped if r[3] == reason), None)
        return date.fromisoformat(at[:10]) if at else None

    return {
        "first": first,
        "current": current,
        "oldest": date.fromisoformat(str(oldest)[:10]).replace(day=1) if oldest else None,
        "spent": spent,
        "cap": cap,
        "calls": len(calls),
        "ok": sum(int(c[7]) for c in calls),
        "lost": sum(float(c[6]) for c in calls if not c[7]),
        "parts": rows,
        "days": [{"day": d, "dollars": by_day.get(d, 0.0)} for d in days],
        "pace": pace,  # dollars a day, over the last week
        "ends": ends,  # the day the cap is reached at that pace, when it is this month
        "whole": whole,  # the month's spending at that pace, with no cap
        "ended": first_stop("month"),  # the first call the cap stopped
        "paused": first_stop("share"),  # the first call the share for what is made on its own stopped
        "more": more,
        "more_students": len({r[1] for r in over}),
        "more_calls": sum(wanted.values()),
        "more_dollars": sum(m["dollars"] or 0.0 for m in more),
        "own_limit": {
            "students": len({r[1] for r in stopped if r[3] == "day"}),
            "times": sum(int(r[5]) for r in stopped if r[3] == "day"),
        },
        "students": {
            "count": len(ranked),
            "median": statistics.median(ranked) if ranked else 0.0,
            "most": ranked[0] if ranked else 0.0,
        },
        "models": list(_ai.PRICES),
        "on_one_model": {m: sum(p["other"][m] for p in rows) for m in _ai.PRICES},
    }


def calls_csv(store: Store, first: date) -> str:
    """The month's calls, one a line, to work on elsewhere: when, a student's number (in an order
    drawn for this file), the part, the model, the tokens, the dollars, and whether it was usable;
    then what a limit stopped. No name, no plan's address, nothing that was asked or answered."""
    lo, hi = first.isoformat(), next_month(first).isoformat()
    with store.connection() as db:
        calls = db.execute(
            "SELECT created, token, feature, model, input_tokens, output_tokens, cost, ok FROM ai_usage "
            "WHERE created >= ? AND created < ? ORDER BY created",
            (lo, hi),
        ).fetchall()
        stopped = db.execute(
            "SELECT first, token, feature, model, times, reason FROM ai_refused "
            "WHERE day >= ? AND day < ? ORDER BY first",
            (lo, hi),
        ).fetchall()
    tokens = sorted({r[1] for r in (*calls, *stopped) if r[1]})
    random.SystemRandom().shuffle(tokens)
    number = {t: f"s{i}" for i, t in enumerate(tokens, 1)}
    out = io.StringIO()
    sheet = csv.writer(out)
    sheet.writerow(
        [
            "at",
            "student",
            "part",
            "model",
            "tokens_in",
            "tokens_out",
            "dollars",
            "usable",
            "stopped_by",
            "times",
        ]
    )
    for at, token, feature, model, tokens_in, tokens_out, dollars, ok in calls:
        sheet.writerow(
            [
                at,
                number.get(token, ""),
                feature,
                model,
                tokens_in,
                tokens_out,
                f"{dollars:.6f}",
                int(ok),
                "",
                1,
            ]
        )
    for at, token, feature, model, times, reason in stopped:
        sheet.writerow([at, number.get(token, ""), feature, model, "", "", "", "", reason, times])
    return out.getvalue()
