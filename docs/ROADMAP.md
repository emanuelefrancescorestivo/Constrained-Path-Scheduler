# Roadmap to the pilot

Validated by the owner on 2026-09-29. Work items are done in order, one pull request
per item or pair, merged when CI is green. The owner is asked only at the
checkpoints marked **(owner)**. `docs/PRODUCT.md` says why; this page says what.

## Decisions

| | decision |
|---|---|
| D1 | The hosted app uses FastAPI, uvicorn and Jinja2 (plus python-multipart, which FastAPI needs for forms), in an optional `web` extra. The core does not depend on them. |
| D2 | Storage is one SQLite file on the server's disk. |
| D3 | Hosting on Render, Starter plan, EU region. Prices re-checked at sign-up. |
| D4 | The pilot runs on the provider's free subdomain; a domain comes with a name. |
| D5 | No passwords for the pilot: each student has secret links, like a calendar subscription. |
| D6 | The owner is the data controller; data stays in the EU; a "delete my data" button; deletion 30 days after the last exam (since 2026-10: 12 months after the last visit, DECISIONS.md D36); no trackers. |
| D7 | The product name can wait. Chosen on 2026-12-09: **Repetita**, at `repetita.eu` (DECISIONS.md D235). |

## Phase 1: the hosted product

- [x] **W1 Storage.** SQLite for students' plans, settings and reported sessions.
- [x] **W2 Web app.** One FastAPI app for pages, feeds and feedback; security headers,
      rate limits, no secrets in logs.
- [x] **W3 One-tap feedback.** Done, skipped, struggled, from each calendar event and
      from the Today page, confirmed by a second tap; the plan changes at once.
- [x] **W4 Today page.** Phone first: what's next and what to do, the week, deadlines
      at risk, add a deadline.
- [x] **W5 Two-minute setup.** Timetable link, courses and exams found, deadlines,
      hours and days off, then the feed link and the Today link.
- [x] **W6 Privacy.** A privacy page, deletion on request and after the exams.
- [x] **W7 Deployment.** Render blueprint, health check, settings from the
      environment, daily backup, click-by-click steps.
- [x] **W8 Moodle deadlines.** A learning platform's calendar export becomes tasks.
- [x] **W9 Tests, browser run, documents.**
- [ ] **C1 (owner)** Create the Hetzner account, a server and a domain, and set
      the settings (the contact address, the owner's name, the review page's key;
      D72, D75), following `docs/HETZNER.md`; go through setup on a phone with
      one's own timetable. (Render, `docs/DEPLOY.md`, stays a second way.) The package
      is ready (0.4.0, D181): `deploy/hetzner/new-env.sh` writes the settings from three
      answers and makes the keys. Done on 2026-12-10 but the last part: the pilot answers at
      repetita.eu, on a Hetzner server in Helsinki behind Caddy and Let's Encrypt, its e-mail
      through OVH's mail and its AI tried once each from the review page (AUDIT 161 to 165);
      setup on a phone with one's own timetable is still to do.
- [x] **C2 (owner)** Approve the privacy notice (its lines since D133 are new, AUDIT 123): approved by the owner on 2026-12-11, as it stood with D244;
      two or three friends try it.

## Phase 1b: a reason to come back every day

Decided by the owner on 2026-10-08 (DECISIONS.md, D8 to D15; docs/STRATEGY.md).

- [x] **E1 Progress and a forgiving streak.** A Progress tab, the week's ring, the
      streak on Today (D8, D9).
- [x] **E2 The weekly review.** Last week in numbers, a paragraph and one suggestion.
- [x] **E3 French.** The app in French and English, chosen per plan (D10).
- [x] **E4a Focus sessions and the diary** (D17, D18).
- [x] **E4b The study network**: profiles, follows, feeds, kudos, comments, "explain it
      simply" (D16, D19).
- [x] **E4c Moderation**: report, hide, block, the owner's review page (D20).
- [ ] **C4 (owner)** Set `CPS_ADMIN_TOKEN` on the host and read `/admin/<token>` (and its
      inbox of feedback and errors, D43) at
      least once a day during the pilot (docs/DEPLOY.md).
- [x] **E5 AI.** Tasks typed in words and the review's paragraph, opt-in, capped (D12).
      (owner: an Anthropic API key and a monthly cap, `CPS_AI_MONTHLY_CAP_USD`.)
- [x] **E6 Pilot metrics.** `cps metrics` from the event log (D15).
- [x] **E7 Analytics** (owner, 2026-10-08: "more analytics, people love to see
      trajectory"): docs/ANALYTICS.md; Trends with the exam forecast, hours, sessions
      kept, study load, courses, parts of the day, focus; each self-test's gain on
      exam day (D22 to D24).
- [x] **E8 Appearance**: Automatic, Light or Dark per plan (D21).
- [x] **E9 The recall question**: a self-test asks how much was recalled; FSRS's four
      grades feed the plan and the forecast (D25).
- [x] **E10 The notes library**: own notes by course, "helpful" marks, the month's
      top three per course, a line on the profile, no money (D26). Before it opens to
      the public (owner): a lawyer's view of students' notes and copyright in France.
- [x] **E11 "In simple words"** inside the session log (D27).
- [x] **E12 Study groups**: a few friends, one weekly goal in hours, nobody ranked
      (D28).
- [x] **E13 Flashcards**: the student's own cards, scheduled by the planner's FSRS
      model; four answers, keys, 20 new a day (D29).
- [x] **E14 Motion** (owner: "animations and motions and dynamics"): page
      transitions, data that draws itself, changes in one movement, confetti at
      milestones; a Motion setting; reduced motion respected (D30).
- [x] **E15 Questions about the week** while setting up (owner, 2026-10-13): the trip to
      university around each day's classes, sport, a job, anything else weekly (D42).
- [x] **E16 Before friends try it**: feedback to the owner, a copy of one's data, a
      draft of the terms, an error log (D43). Before the public launch (owner): a
      lawyer reads the terms and the privacy notice.
- [ ] **C3 (owner)** Run `python benchmarks/reviews.py` and keep its output in
      docs/MARKET.md §4.

## Phase 1c: the engine, weak spot by weak spot

Decided by the owner on 2026-10-13 (docs/ENGINE-REVIEW.md: each weak spot checked
against the code and the learning-science evidence; one commit per item, one pull
request per phase, the benchmarks before and after).

- [x] **A Rules only** (D44 to D47, PR #19): unreported sessions count as unknown (W4); a preferred time of
      day and a pause after training (W1); exam practice sized per course and mixed
      (W6); a weekly budget offered from what is kept (W7).
- [x] **B New session shapes** (D48 to D51, PR #20): quick self-tests in gaps (W2); a weight per exam (W5);
      weeks weighted by lecture hours (W8); an opt-in warm-up quiz before a lecture.
- [x] **C A memory model that learns** (D52 to D55, PR #21): FSRS-6 (D52, done), then each student's own
      parameters (W3; D53, done, for flashcards); a CP-SAT placement trial (D54, done:
      the rules stay). (owner, 2026-10-14: py-fsrs only to test against, our own NumPy
      fitter; `ortools` an optional extra for the trial's benchmark only.)
- [ ] **D The pilot**: predicted against reported recall (W9; D55, done); a post-exam
      question with consent (D56, done); the answer shown to the student beside its
      forecast (D105, done). Then reading the results with the owner.

## Phase 2: once the pilot runs

- [ ] **From a degree to what to study today** (docs/CURRICULUM.md): lecture blocks in
      one tap; courses offered from classmates' timetables; a syllabus read into
      topics; a study method per session; one university's Moodle course pages, with
      its agreement. (owner: the phases, a PDF reader dependency, AI for reading
      syllabuses, which university.)
- [ ] **More measures for a student** (docs/ANALYTICS.md §6): starting on time, focus
      quality, when recall is best, knowing what you know, and the rest. (owner: which.)

- [ ] **W10 Writing into Google Calendar directly.** (owner: a Google Cloud project and
      an OAuth client; later, Google's verification.)
- [ ] **W11 Deadlines typed in words.** (owner: a language-model provider, an API key,
      a monthly spending cap.)
- [ ] **W12 Payments**, only if the pilot shows people would pay. (owner: Stripe, prices,
      a legal status to invoice.)
