# Constrained-Path Scheduler (CPS)

A study planner. It reads a student's calendar export (`.ics`), finds their exams,
and works out when to study, using the FSRS memory model and AO* search over the
free calendar slots. The plan goes back out as an `.ics`.

This file is the working agreement for AI coding assistants on this repository
(Claude Code reads it). The rule behind all of it: an honest limitation is worth
more than an impressive number.

## Conventions

- Everything written to disk (code, comments, docs, commits) is English.
- Explain each non-obvious decision in the change itself: what was chosen, what
  was rejected, why.
- The owner's first pillar (D165): frictionless, easy use everywhere the app can. Fewer steps,
  no confirmation that need not be, a change saved as it is made.
- Deliver complete working slices. Ask the maintainer before changing scope,
  licence, naming, dependencies, accounts or credentials, or anything published.
- The maintainer works on Windows (PowerShell), Python 3.13. Do not assume bash:
  call the venv interpreter directly (`.venv\Scripts\python -m pytest`).

## Commands

    pip install -e ".[dev,app,web,ai]"      # app = streamlit (app.py); web = the hosted app; ai = Anthropic's SDK
    pip install -e ".[trial]"                # OR-Tools, for benchmarks/cpsat_trial.py only (D54)
    cps web                                  # the hosted product: pages, feeds, reports (port 8000)
    cps demo                                 # the hosted app on made-up students (cps.showcase), to look around
    cps demo --public                        # the public demo: a fresh student per visitor (deploy/demo/render.yaml)
    streamlit run app.py                     # the workbench
    cps serve                                # the calendar feeds the Streamlit page publishes
    deploy/hetzner/new-env.sh                # the server's settings from three answers, its two keys made (D181); e-mail and AI, optional, unseen (D234)
    docker compose -f deploy/hetzner/compose.yaml up -d --build   # the pilot on its server, behind Caddy (D75, docs/HETZNER.md)
    pytest                                   # 4211 passed, 17 deselected, 1 xfailed, about 450 s
    pytest -m "slow or not slow" --cov=cps   # all 4228 + 1 xfailed, 94% coverage, about 10 min; CI runs this
    ruff check . && ruff format --check . && mypy
    python demo.py                           # recomputes every number quoted in the docs
    python benchmarks/replanning.py          # planner vs greedy-0.90 and every-k, 100 seeds
    python benchmarks/semester.py            # a synthetic semester, with and without lectures as topics
    python benchmarks/rule_vs_planner.py     # the research planner against one-line rules
    python benchmarks/fsrs6_product.py       # the assistant with FSRS-6 and with FSRS-4.5 (D52)
    python benchmarks/fsrs6_reference.py     # memory.FSRS_6 against py-fsrs 6.3.2 (the dev extra)
    python benchmarks/personal_fsrs.py       # a student's own parameters: how many answers before they help (D53)
    python benchmarks/cpsat_trial.py         # CP-SAT placement against the rules (D54; the trial extra)
    python benchmarks/last_pass.py           # a last pass before each exam, measured and rejected (D147)
    python benchmarks/missed_lectures.py     # lectures the student missed: learned first or tested all the same, and how much of the week it takes (D343)
    python benchmarks/calendar_moves.py      # one session moved by hand: how many others move with it, the plan made again or kept where it was (D412)
    python benchmarks/late_start.py          # a plan begun after the lectures: one topic a course, a week each or two to a session (D344)
    python benchmarks/quiz_ready.py          # quizzes in class and a midterm the timetable leaves out, told and not (D194); a marked quiz prepared for (D253)
    python benchmarks/feature_tests.py       # the features (DECISIONS.md) that no test names, where to look first
    python benchmarks/class_pipeline.py      # a class of 30 on Moodle, no one opening the app: who calls the models, who is given what, and what a course's questions and its threads cost (D263, D360, D399)
    python benchmarks/class_reading.py       # how long the server reads a course's files for a class: the first student and each one after (D348; the network); --each: as before it
    python benchmarks/lecture_pieces.py      # what the game on the lectures finds in 41 public files of university courses (D327; the network); --signs: is what is set again what the page says (AUDIT 254); --sheet=page.html: the figures under their names, to judge by eye (AUDIT 293); --drawings: which of the app's drawings each gets (D345); --facts: what the rules read in each for Pictures, --show to judge them (D346); --read: how much of each the games' questions are written from, and what a call costs (D360, AUDIT 306); --others: the same on 64 lectures of other subjects (AUDIT 287)
    python benchmarks/anki_opens.py          # a deck made here opened with Anki's own library: words, photos, dates, memory, a second import (D391; pip install anki, in a venv of its own)
    python benchmarks/drawings.py sheet.html # a sheet of the app's own drawings, to look at them all: --only, --times, --lang, --theme, --answered (D345)
    python benchmarks/focus_sounds.py        # the focus page's recordings cut into loops at one loudness, and their notice (D210; ffmpeg, the network); the two sounds it makes itself, and how restful each is, --restless (D347)
    TOKEN=<alex> node benchmarks/focus_loudness.mjs   # each focus sound's loudness at the page's output, from binaural's, and with music under it (D210, D320; Node + Playwright, ffmpeg)
    python benchmarks/star_sky.py            # the Star look's sky and its faint stars, by day and by night, and the gifts' Big Dipper (D328)
    python benchmarks/look_art.py            # the twelve looks with a place of their own: a page's sky and its ground (D349, D364)
    python benchmarks/emblems.py             # the five leagues as bodies of the sky and the map's eight decorations, files of the app (D403); run when a drawing there changes
    python benchmarks/glass_art.py [name]    # the looks' things in glass, by Today's title and in its next step's corner, the garden, and Spark's body (D394; pip install bpy==4.5.* fonttools pillow, in a venv of its own)
    python benchmarks/modern_fonts.py <folder>  # the letters of a finished course's cards, cut from Latin Modern Roman's own files (D395; fonttools and brotli, in a venv of its own)
    python benchmarks/neuron_ink.py          # the neuron drawn with a pen, how much of it is lit in each picture (D330)
    node benchmarks/app_icons.mjs            # the app's icons to install, in each colour, from icon.py's drawings (D339; Node + Playwright, Pillow); run when a drawing changes
    node benchmarks/place_pictures.mjs       # the focus places' postcards and thumbnails, from their own scenes (D320; Node + Playwright); run when places.js changes a scene
    TOKEN=<alex> node benchmarks/place_cost.mjs   # what each focus place costs a device while it moves (D320; Node + Playwright)
    TOKEN=<alex> node benchmarks/place_swipes.mjs   # a finger from place to place: its gestures, whether what comes in is the page that opens, and what it costs a slow phone (D401; Node + Playwright); ONLY=gestures|cost
    WEB=<a cps web> node benchmarks/float_window.mjs   # a session kept in sight over the other apps: the small window, its keys, the video, an iPhone's player (D358; Node + Playwright)
    python extension/pack.py                 # the browser extension as the Chrome Web Store takes it (D321; extension/README.md)
    TOKEN=<alex> node benchmarks/extension_shots.mjs   # the store's pictures of it, from the extension itself (D321; Node + Playwright)
    python benchmarks/figures.py             # the README's figures (docs/figures/*.svg), from the runs above
    python benchmarks/design_audit.py        # what the design still writes by hand: colours, sizes, corners, line widths, icons, emoji; --where for the lines (docs/VISUAL_COHESION_AUDIT.md)
    node benchmarks/landing_shots.mjs        # the front page's pictures of the app, in en, fr, it, from the demo with its clock held (D188; Node + Playwright); SHOTS=link: the picture a chat shows beside the app's address (AUDIT 308)
    node benchmarks/news_shots.mjs           # What's new's screens and /new's link picture, in four languages (D311, D400; Node + Playwright, ffmpeg); run when CHAPTERS or a screen in it changes; OLD=<a checkout of 55e8760>: the app as it was too; SEASON=year or gift: that season's link picture
    python benchmarks/story_server.py <folder> <port>  # a made-up student whose semester is over, for the cards in those screens (D395, D400); news_shots.mjs starts it
    python benchmarks/landing_week.py        # the front page's week, planned by the app's own rules, kept as data (D191); run when the planner changes
    python benchmarks/syllabus_cost.py       # what reading a syllabus with a model would cost, per model (docs/CURRICULUM.md §3a); cards from notes by the model, at most (D84)
    python benchmarks/reviews.py             # competitors' App Store reviews by theme (docs/MARKET.md §4)
    python benchmarks/page_weight.py         # what a first visit to Today downloads, raw and with gzip; the next page's files asked again (D106); the server's time for each page (D325)
    TOKEN=<alex> xvfb-run -a /usr/bin/python3 benchmarks/tap_speed.py   # from a tap to the screen's first paint, and from the icon, in WebKit behind a slow line (D325; WebKitGTK from apt)
    TOKEN=<a plan> node benchmarks/page_cost.mjs   # what pages cost a slow device: CPU while open, slow frames while scrolling (D93; Node + Playwright, not a dependency); WORK=laptop ONLY=today,week: its work to arrive, under the mouse and scrolled, to compare two versions (AUDIT 330)
    TOKEN=<alex> ICS=<a timetable> node benchmarks/screen_load.mjs   # what each screen asks at phone size: words, things to tap, fields, screens, tour steps; taps to a first plan and to a first session (D107, D419; FACE=1: with a face or a finger; Node + Playwright)
    WEB=<a cps web> node benchmarks/scroll_flow.mjs   # how much of each screen the three explaining pages leave empty as they are scrolled, how much they cover and how many words can be read, at laptop and phone sizes (D118, D120; Node + Playwright)
    TOKEN=<alex> node benchmarks/spaces.mjs  # words, buttons and cards nearer to something than they should be, and what the phone's bar covers, on every page the demo links to, phone and laptop (AUDIT 227, 255; Node + Playwright)
    TOKEN=<alex> node benchmarks/legible.mjs # every text of nine pages against what is painted behind it, in the twenty-four themes, hour by hour (AUDIT 273; Node + Playwright)
    cps metrics --db <store>                 # the pilot's measures (DECISIONS.md D15), predicted against reported recall (D55), exams (D56), tips and weekly notes read, questions to the coach (D62, D64, D65)
    cps inspect examples/sample-timetable.ics --from 2026-03-02 --tz Europe/Rome
    cps plan examples/sample-timetable.ics --from 2026-03-02 --tz Europe/Rome --subject "Analysis:2:7" --subject "Algebra:4:5@2026-03-27" --out plan.ics

## Where the rest is

- `docs/MAP.md`: what each module and front-end file holds, by decision number. Read the rows you touch.
- `docs/LIMITS.md`: every known limit, by decision. Read and update the entries of what you change.
- `AUDIT.md` (defects), `DECISIONS.md` (choices), `CHANGELOG.md`, `docs/HETZNER.md` (the server),
  `docs/SHIELD.md` (the iPhone shortcut, tried and published by the owner).

## The fast lane: the owner's feedback (since 2026-12-10)

The app is live at repetita.eu. The owner sends feedback in batches; keep each round short and cheap.

- What needs the owner's yes (their rule, 2026-12-30). Without asking: defects, words, looks, small features easily
  taken back. Shown first in five lines (what changes, the risks, how to go back) and built after a yes: a large
  feature, a change of habit for who already uses the app, new data kept about students or sent to somebody else.
  Never without an explicit yes: money, accounts, access, deletions, whatever goes out in the owner's name.
  Every pull request says how to go back.
- One branch, one pull request per batch of feedback, merged when CI is green. A merge to main deploys
  itself once the Deploy workflow has its secrets (docs/HETZNER.md, step 8); until then the owner runs
  `cd /srv/study-plan && git pull && docker compose -f deploy/hetzner/compose.yaml up --detach --build --wait`.
- Locally run only the tests of what changed (`pytest tests/test_x.py`), `ruff check .`, `ruff format --check .`
  and `mypy`; CI runs the whole suite (Linux and Windows, Python 3.13) on a pull request and again on main before the
  deploy; Python 3.11 and 3.12 run beside it on main and hold nothing back ("Every Python", D393): look at their last
  run when a batch ends.
- A defect: an AUDIT entry and a CHANGELOG line. A change of behaviour the owner asks for: a short DECISIONS
  entry too. Touch docs/MAP.md or docs/LIMITS.md only where a row becomes wrong.
- Check a page in Chromium only where its look changed, at phone size and one laptop size.
- Reply to the owner in Italian, briefly: what changed, what they must do, nothing else.

## Invariants: do not weaken these to get a green build

1. **Admissible is not accurate.** Only solves made with `for_heuristic`
   (optimistic interpolation) are lower bounds and may be used as A*/AO*
   heuristics. Bilinear solves are accurate estimates. `Instance.build`,
   `BudgetedContinuation`, `DeadlineContinuation` and `reviews_lower_bound` raise on
   the wrong kind. Keep it. The converse matters too: a window's terminal value is
   part of the objective and uses the estimate, not the bound (PROCESS Mistake 13).
2. A heuristic is checked against `solve_exact(...).values` at every reachable
   state, not only at the root.
3. The `xfail(strict=True)` test is a deliberate record of a known defect.
   When a fix makes one pass, remove the marker in the same commit, update the
   counts, add an AUDIT entry. Never delete or loosen a test to get green.
4. Every number in a document is reproduced by code (`demo.py`, `benchmarks/`, or
   a test). No hand-typed results. Change behaviour, re-run, update the docs in the
   same commit.
5. Simulated comparisons carry error bars (`ssp.reviews_statistics`) and fixed seeds.
6. Pin `lateness_penalty` when comparing two instances. Its default is derived from
   the instance and is not comparable across instances.
7. Aggregation (`stability_step`, `difficulty_step`) is a search device only. The
   executed trajectory uses exact FSRS transitions, and a snapped state never
   crosses a goal the exact state has not crossed (AUDIT item 26).
8. `TimeGrid.days_from_start` is the only slot-to-days conversion. Slots follow
   local wall-clock time; DST drift of up to one hour is documented, not hidden.
9. Property tests are not enough for a parameterised model. Keep at least one
   trajectory pinned to an external reference.
10. When you find a defect, add an AUDIT.md item (what, how found, status) before
    or with the fix. Known limitations are disclosed in CLI output and docs.
11. No business logic in a UI. Streamlit, when it exists, only calls `cps.service`.
12. Never fabricate a reference, number or result. If you cannot verify it, say so.
13. **General, not fitted to one calendar.** The owner's own timetable is one export of
    Pegasus, PSL's portal, among thousands of shapes. No heuristic may be tuned to it
    alone: a change to how titles, exams, courses or times are read comes with a case in
    `tests/test_generality.py` for another system or country, and all its cases stay
    green (AUDIT item 41).

## Windows

- Write `.ics` as bytes (icalendar emits CRLF), decode input with
  `calendar_io.decode_ics` (BOM tolerant), call `console.ensure_utf8_output()` in
  every entry point that prints.
- `tzdata` is a declared dependency because Windows ships no time-zone database.
- Most of this repository was developed on Linux. Treat any untested Windows
  behaviour as unverified, and prefer a test that fails on Linux too.
