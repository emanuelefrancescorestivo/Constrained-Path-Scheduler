"""The cards of a semester that is over (D395), for What's new's pictures: a made-up student on the day after
their last exam, every session since September reported at random, their clock held there.

    python benchmarks/story_server.py <empty directory> <port>

It prints one line of JSON, the student's plan, then serves until stopped. benchmarks/news_shots.mjs starts it
and draws the cards as the student's own phone does.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import uvicorn

from cps import service
from cps import store as stores
from cps.web import Config, create_app

TOPICS = {
    "Algebra 3": (
        "Vector spaces, Subspaces, Bases and dimension, Linear maps, Kernel and image, Change of basis, "
        "Determinants, Eigenvalues, Diagonalisation, Jordan form, Inner products, Gram–Schmidt, "
        "Orthogonal matrices, Spectral theorem, Quadratic forms"
    ),
    "Analysis 3": (
        "Sequences of functions, Uniform convergence, Power series, Fourier series, Improper integrals, "
        "Metric spaces, Compactness, Differentials, Implicit functions, Multiple integrals, "
        "Fubini's theorem, Differential forms, Stokes' theorem"
    ),
    "Advanced Statistics": (
        "Random variables, Law of large numbers, Central limit theorem, Estimators, Likelihood, "
        "Confidence intervals, Hypothesis tests, Linear regression, Least squares, ANOVA, "
        "Bayesian methods, Bootstrap"
    ),
}
FIRST = date(2026, 9, 28)
PAUSE = (date(2026, 11, 9), date(2026, 11, 16))  # a week without studying, as there is one in most semesters
TIMED = ((40, 50, "Algebra 3"), (30, 130, "Algebra 3"), (12, 75, "Advanced Statistics"))
# Where the others were spent (D402): the library mostly, as many moments seen as the day allowed.
PLACES = ("library", "library", "library", "cafe", "rain", "fire", "sea", "forest", "stars")


def at(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC)


def lived(where: Path) -> tuple[service.Subscription, datetime]:
    """The student and the day they are looked at: every session reported on its day, most of them recalled,
    more as the weeks go by."""
    draw = random.Random(11)
    ics = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
    you = service.new_subscription(
        subjects=[service.SubjectSpec(name, None, familiarity=3) for name in TOPICS],
        start=FIRST,
        tz="Europe/Paris",
        ics=ics.read_bytes(),
        now=at(FIRST, 6),
        preferences={**service.DEFAULT_PREFERENCES, "weekly_hours": 16.0},
    )
    you = service.finish_first_run(you)
    service.save_subscription(where, you)
    service.save_profile(
        where,
        you.token,
        {"handle": "alex", "university": "Université Lyon 1", "programme": "", "bio": "", "old_enough": "1"},
    )
    plan = service.PlanReport.from_dict(you.plan)
    now = max(datetime.fromisoformat(s.exam) for s in plan.subjects if s.exam) + timedelta(hours=20)
    for i, course in enumerate(service.topic_courses(you)):
        if course in TOPICS:
            weeks = "\n".join(f"Week {n}: {name}" for n, name in enumerate(TOPICS[course].split(", "), 1))
            you = service.save_course_topics(where, you, i, weeks, share=False, now=at(FIRST, 7))
    answered: set[str] = set()
    for n in range((now.date() - FIRST).days):
        day = FIRST + timedelta(days=n)
        for s in sorted(service.PlanReport.from_dict(you.plan).sessions, key=lambda s: s.start):
            end, sid = datetime.fromisoformat(s.end), service.session_id(s)
            if sid in answered or end.date() != day:
                continue
            answered.add(sid)
            if PAUSE[0] <= day <= PAUSE[1] or draw.random() < 0.1:
                said = "skipped"
            elif s.kind not in ("review", "first review"):
                said = "done"
            elif draw.random() < 0.42 * (1 - n / 130):
                said = "forgot"
            else:
                said = draw.choice(["some", "most", "most", "all"])
            try:
                you = service.report_session(you, sid, said, now=end + timedelta(minutes=5))
            except service.ServiceError:
                continue  # moved by an earlier answer
    service.save_subscription(where, you)
    others = [(back, 45, draw.choice(tuple(TOPICS))) for back in range(2, (now.date() - FIRST).days, 3)]
    for back, minutes, course in sorted((*TIMED, *others), reverse=True):
        data = {"course": course, "minutes": minutes, "effort": 6, "progress": 4, "timed": True}
        data |= {"scene": draw.choice(PLACES), "moments": draw.randrange(4)}
        day = now - timedelta(days=back)
        service.social.create_post(
            stores.Store(where),
            you.token,
            "session",
            day=str(day.date()),
            visibility="me",
            data=data,
            now=day,
        )
    you = service.refresh_subscription(you, now=now, reread=False)
    service.save_subscription(where, you)
    return you, now


def main() -> None:
    where, port = Path(sys.argv[1]), int(sys.argv[2])
    where.mkdir(parents=True, exist_ok=True)
    if any(where.iterdir()):
        raise SystemExit(f"{where} is not empty")
    you, now = lived(where)
    print(json.dumps(you.token), flush=True)
    config = Config.from_env()
    config.store = where
    config.background = False
    config.sweep_every = None
    config.remind_every = None
    config.clock = lambda: now
    uvicorn.run(create_app(config), host="127.0.0.1", port=port, access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
