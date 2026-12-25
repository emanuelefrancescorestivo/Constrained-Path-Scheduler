# Architecture

How a calendar becomes a plan, which module does each step, and where the
guarantees sit. The mathematics is in `METHOD.md`; this page is the map.

```mermaid
flowchart TD
    ICS["calendar export (.ics)"] --> CIO
    LINK["timetable link (ADE, Google secret address)"] --> SRC["sources<br/>fetch, refuse private addresses"]
    SRC --> CIO
    ROWS["activities dragged onto the week<br/>(or typed into a table)"] --> CIO
    CIO["calendar_io<br/>expand recurrences, time zones,<br/>find exams by keyword, lectures by course"] --> GRID
    WIN["study window<br/>(hours you will study)"] --> GRID
    GRID["timegrid<br/>busy time as one integer bitmask"] --> TILE
    TILE["plan.tile_free_time<br/>free time cut into study blocks"] --> ROLL

    SPEC["subjects: exam date,<br/>familiarity or (stability, difficulty)"] --> SVC
    CIO -- "lectures" --> TOPICS["service: a topic per week of lectures,<br/>studied from the day it is taught"]
    TOPICS --> ROLL
    MEM["memory<br/>FSRS-4.5 and FSRS-6, checked against py-fsrs 2.5.1 and 6.3.2"] --> CLOCK
    MEM --> AOSTAR

    TASKS["deadlines, weekly hours, days off"] --> ASSIST
    ASSIST["assistant (the product)<br/>deadline first, exam practice, self-test what fades,<br/>work ahead, else free; milliseconds"] --> SVC
    MEM --> ASSIST
    CLOCK["clock<br/>per subject, cost to reach its target<br/>before its exam: an estimate V and a bound"] --> ROLL
    ROLL["rolling<br/>plan the next blocks exactly, take one,<br/>observe, replan"] --> AOSTAR
    AOSTAR["plan.solve_ao_star<br/>AND/OR search over the window;<br/>h = bound, terminal value = estimate"] --> ROLL

    SVC["service<br/>the only API: analyse, plan, replan,<br/>export, recall curve; typed errors"]
    CIO --> SVC
    ROLL --> SVC
    SVC --> CLI["cli: cps inspect / cps plan"]
    SVC --> APP["app.py: Streamlit page (workbench)"]
    SVC --> OUT["plan.ics with a reason per session"]
    SVC --> STORE["store<br/>SQLite: one versioned document per plan,<br/>event log, expiry, backups"]
    SVC --> WEB["web: cps web (the hosted product)<br/>setup, Today, week, one-tap reports,<br/>/feed/token.ics"]
    SVC --> FEED["feed: cps serve<br/>feeds the Streamlit page publishes"]
    MOODLE["learning platform calendar<br/>(Moodle): deadlines"] --> SVC
    WEB -- "refresh in the background: read the links, plan from now" --> SVC
```

## The layers

**Input.** `calendar_io` turns an `.ics` (or `busy_from_table`, rows typed by
hand) into concrete busy intervals on the local wall clock, and finds assessments
by keyword ("exam", "esame", "partiel", ...) and the course of every other event
from its title. `timegrid` stores busy time as one
Python integer, one bit per half hour, so a free-time check is a mask and a compare
and a grid is immutable and hashable. `plan.tile_free_time` cuts the free time
into study blocks, earliest first, capped per day.

**Model.** `memory` is FSRS-4.5 with its 17 named parameters, and FSRS-6 with its 21
(`Weights6`); `memory.Model` gives either the same five functions. The research
planner (`ssp`, `clock`, `plan`, `rolling`) is FSRS-4.5; the product's plans and the
flashcards are FSRS-6, and a plan names its model (`service.model_of`, DECISIONS.md
D52). `fitting` fits FSRS-6's parameters to a student's own flashcard answers (D53),
which `cards` uses from 400 of them. Everything that predicts recall goes through it; `ssp` has a vectorised twin that a test keeps in
step. What is being remembered is a topic: a whole subject, or, when its lectures are
in the calendar, one week of them, which exists from the day it is taught
(METHOD.md §7).

**Value.** `clock` solves, for each subject, the expected cost in study blocks of
reaching that subject's target before its own exam, as a function of difficulty,
stability, days left and days since the last review. It is solved twice: an
accurate estimate, and an optimistic lower bound that a search may use as a
heuristic. `ssp` is the unconstrained version, used for analysis and by the one-shot
solver; `budget` is the superseded block-count version (AUDIT.md item 20).

**The assistant.** `assistant` is what the product runs: each free block goes to the
first of a few rules that wants it (a close deadline, a close test, a lecture the student
missed, exam practice, self-testing on the fading topic, working ahead, nothing), within a
weekly budget and off days. It
uses the memory model only to rank what is fading. METHOD.md §8 and
`benchmarks/rule_vs_planner.py` say why a rule and not the search.

**Search (research planner).** `plan` defines the problem (states, actions, successors, the goal) and
solves it with AO*, which returns a policy because a review can fail. `rolling`
makes it tractable on a real horizon: it plans a window of a few blocks exactly,
ending on the accurate estimate and guided by the bound, executes one block, and
replans with what happened. With topics, each window chooses among the few most
urgent topics taught so far.

**Surface.** `service` is the only thing a front end may call. It validates input,
returns frozen results with `to_dict()` in plain JSON types, turns a user's mistake
into a typed error with a sentence saying what to do, replans after a session is
reported forgotten or skipped, and shapes tables and calendar weeks for display.
`cli` prints what it returns; `app.py` lays it out, with the week calendar in
`widgets/` (plain JavaScript, no build step), which returns the activities a person
drags out as busy rows. A test fails if `app.py` imports anything from `cps` except
`service`.

**Links and feeds.** `sources` reads a calendar from a link and refuses what a server
must not fetch (other schemes, private and loopback addresses, also after a redirect,
oversized answers). A plan published is a `Subscription`: the timetable (its link and
the text last read), what the student typed, the plan, and the sessions they reported.
When a calendar app or a page reads a stale one, `service.Refresher` reads the links
again in the background (the timetable, and the learning platform's deadlines) and
plans from now, sessions behind counting as done unless reported otherwise.

**Store.** `store` keeps each subscription as one JSON document in one SQLite file,
with a version: a report and a background refresh can touch the same plan at once, and
an update is written only over the version it was computed from, else computed again
(`service.update_subscription`). It also keeps a log of what happened to each plan
(for the pilot's measures), deletes plans past their expiry, and copies itself while
in use.

**The hosted app.** `web` is a FastAPI application with Jinja2 templates, one
stylesheet and two script modules. Today is a page of widgets (what is next, the to-do, what
to report, the day's list, the week, cards, exams, a tip, classmates: HTML from
`/p/<token>/panel`, D140); Calendar is the calendar (`calendar.js`), which reads
`/p/<token>/calendar.json`, saves busy times to `/p/<token>/activities`, and moves,
unpins or reports a session at `/p/<token>/sessions/<id>/…`; each answer is the
replanned calendar. A report from Today goes to the same address, and the widgets are
fetched again. Without scripts, every form still works by full page loads and the
week is a list (`/p/<token>/agenda`). Tasks have their own page and a new-task sheet on
every page (the `popover` attribute opens it without a script); forms marked
`data-async` are sent in the background by `ui.js`, which puts in place the parts of the
answering page this one also has, so the server stays the only place a page's content
is decided. It reads forms and JSON, calls
`service`, and fills templates; a test fails if it imports anything from `cps` but
`service`. The page models (`today_view`, `agenda`, `setup_view`, `calendar_view`,
`course_colours`) are in `service`, and so are the rules for moving a session
(`move_session`, `unpin_session`; the assistant's pins, METHOD.md §8). A student's two secret addresses are the only
credential, so nothing logs them, no referrer carries them, and a GET never changes a
plan: the link in a calendar event opens a page whose button records the report.

## Where the guarantees are checked

| claim | where it is checked |
|---|---|
| the memory model is FSRS-4.5 | `tests/test_memory.py`, exact against py-fsrs 2.5.1 |
| the product's memory model is FSRS-6 | `tests/test_memory6.py`, against py-fsrs 6.3.2 to 2e-12 |
| the heuristic is admissible | `tests/test_plan.py` and `tests/test_rolling.py`, against exhaustive search at every reachable state |
| the bound is below the estimate | `tests/test_clock.py` and `tests/test_ssp.py`, cell by cell |
| estimates are calibrated | Monte Carlo with standard errors in `tests/test_clock.py`, `tests/test_ssp.py` |
| aggregation does not change the cost | `plan.evaluate_exact_dynamics`, `tests/test_plan.py` |
| the page computes nothing itself | `tests/test_app.py`, by syntax tree and by comparing tables |
| deadlines met when possible, budget and days off kept, nothing before it is taught | `tests/test_assistant.py` |
| a link cannot make the server read its own network | `tests/test_sources.py`, redirects included |
| a feed keeps what was done, survives a dead link, stays deleted, logs no address | `tests/test_feed.py` |
| a report is never lost to a concurrent refresh | `tests/test_store.py`, `tests/test_feed.py` |
| a GET changes nothing, other sites' forms are refused, logs hold no address, deletion deletes | `tests/test_web.py` |
| the hosted app computes nothing itself | `tests/test_web.py`, by syntax tree |
| Moodle's deadlines are read as Moodle writes them; the student's edits survive a refresh | `tests/test_deadlines.py` |
| a topic is never studied before it is taught | `tests/test_service.py`, `tests/test_rolling.py` |
| leaving untaught and finished topics out of a window changes nothing | `tests/test_rolling.py`, same plan as the full windows |
| every number in the documents | `demo.py` and `benchmarks/`, fixed seeds |
| every reference | `tests/test_references.py` against `docs/REFERENCES.md` |
