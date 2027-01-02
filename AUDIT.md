# Audit of the January 2026 version

Findings from re-reading the final report and Appendix A before writing any new
code. Severity is about whether a reader who checks the claim would find it
false, not about how hard it is to fix.

Items 1–3 mean the reported results do not measure what the report says they
measure. They are not presentation problems.

## Blocking

**1. The memory model is blind to time.** `FSRSHeuristic.predict_next_stability(current_S, difficulty)`
(A.2) takes no elapsed time, and `calculate_deficit` is `target - stability`,
also time-independent. So a review at 02:00 tomorrow and a review in three weeks
produce identical outcomes. The spacing effect — the entire reason spaced
repetition works — is not represented, which means no time slot is preferable to
any other and the "retention" figures in Table 1 measure how many blocks got
allocated, not when. This is not FSRS; FSRS is defined by its forgetting curve.
*Status: fixed in `src/cps/memory.py`; enforced by the strict-xfail test
`test_spacing_effect_exists`.*

**2. A\* never returns a solution.** `run_astar` (A.3) has no goal test.
`best_final_state` is updated from every popped node *before* the horizon check,
so the reported result is the minimum-deficit state ever encountered anywhere in
the search tree, including partial paths two days into a sixty-day plan.
Greedy, by contrast, is evaluated after running the whole horizon. The
comparison in Table 1 is therefore between "best moment ever seen by A\*" and
"final state of Greedy". Any positive result is expected regardless of algorithm
quality.

**3. The optimality claim is false.** §5.2 states the schedule is "optimal with
respect to the constraints". Two independent reasons it cannot be: (a) §3.4.1
uses Weighted A\* with w = 10, which guarantees only that the solution is within
a factor of 10 of optimal; (b) g(n) is in units of time and h(n) is in units of
stability-days, so admissibility is not even well-defined — the comparison
`g + w·h` adds hours to days. The correct claim is bounded suboptimality, and to
state a bound you need a reference optimum, which the project does not compute.

## Serious

**4. Latent crash on ties.** The heap entries are
`(f, g, time, list[Task], set, tuple)`. `Task` is a plain `@dataclass`
(`order=False`), so if `f`, `g` and `time` all tie, `heapq` compares the task
lists and raises `TypeError`. Given that stabilities are rounded to integers
during pruning, ties are likely rather than exotic. Fix: a monotonic tie-breaker
counter, or make the state a comparable/hashable frozen type.

**5. Pruning discards most of the search space.** The visited signature is
`(time // 48, rounded stabilities)` — one bucket per *day*, i.e. 48 slots
collapse to a single state. Combined with `MAX_ITERS = 150000` over a 60-day
horizon, the search almost certainly terminates on the iteration cap rather than
on a goal, and the choice of slot *within* a day — the thing being scheduled — is
outside the state signature entirely.

**6. Falsy-default bug.** `Task.copy` uses
`new_stability if new_stability else self.stability`, so `copy(new_stability=0.0)`
silently keeps the old value. Should be `is not None`.

**7. `Normalized Deficit` is never defined.** §4.2 builds the headline metric
(Effective Retention) on it. Normalised by initial deficit? By target? By worst
case? Without the definition the number is unfalsifiable, and the +32.2%
improvement cannot be reproduced or checked.

## Presentational, but they cost credibility

**8. The "bitmask" is not a bitmask.** §3.1 claims O(1) constraint checking via
a bitmask; the code is `np.zeros(total_slots, dtype=int)` with
`np.sum(grid[i:i+d])`, which is an int64 array and an O(duration) reduction.
*Status: implemented properly in `src/cps/timegrid.py` — a single Python int, so
the claim is now true and the state is immutable and hashable for free.*

**9. Citation errors.** [3] and [5] carry the same title under different author
lists, so at least one is wrong: the SSP-MMC paper is Ye et al. (KDD 2022)
[ref:ye2022], while Reddy et al. (KDD 2016) [ref:reddy2016] is *Unbounded Human
Learning: Optimal Scheduling for Spaced Repetition*. §3.2 attributes FSRS to "Reddy et al."; FSRS is by Jarrett
Ye. The proposal attributes `R(t) = (1 + t/9S)^-1` to Reddy et al. while the
report body correctly says Reddy used `exp(-θd/s)` — the two documents
contradict each other. The author list of [1] (Balkanski et al., NeurIPS 2023)
also needs checking against the published version. *Milestone M4:* the paper is
"Energy-Efficient Scheduling with Predictions" [ref:balkanski2023], whose author
list the proposal left as "[Authors]". All entries now live in
`docs/REFERENCES.md`, each with how it was checked, and
`tests/test_references.py` turns this item into a regression test: a
"Surname et al. (year)" that does not match an entry's first author and year fails
the build.

**10. No reproducibility scaffolding.** 50 trials are reported as point estimates
with no seed, no standard deviation, no confidence interval and no paired
comparison, even though both algorithms could trivially be run on the same
generated instances. `random` is used in A.4 without being imported;
`run_greedy` and `apply_mock_schedule` do not appear anywhere in the appendix.
Also: the Improvement column mixes percentage points with relative percentages
(81.2 → 94.5 is +13.3 pp, or +16.4% relative) without saying which.

## Found while rebuilding, not in the original

**11. FSRS version mixing.** My first pass used the FSRS-5 initial-difficulty
formula `D0(g) = w4 - exp(w5·(g-1)) + 1` with the FSRS-4.5 parameter vector.
`D0(GOOD)` came out at −5.5, the clamp turned it into 1.0, every item looked
trivially easy, and stability exploded. All property tests passed. It was caught
by printing D0 per grade and by a golden test against the published interval
sequence (0, 4, 14, 44, 125, 328). Worth recording as a methodology note: for a
model with named-parameter semantics, property tests are necessary but not
sufficient — you also need at least one trajectory pinned to an external
reference. *Added in milestone M4:* that "published sequence" was itself
unverified. py-fsrs 2.5.1, the FSRS-4.5 release, schedules 4, 15, 49, 146, 393,
973 days with the same defaults, and the check was only 0.6x to 1.7x wide. The
test is now exact against py-fsrs 2.5.1 (item 27).

**12. Both obvious objectives degenerate.** `argmax E[S']` runs out to ~97 days
for a 5-day item, because post-lapse stability does not fall with the delay (it
rises slightly), so the downside of waiting is capped and waiting is nearly free.
(Until M4 this item blamed a `min(·, S)` clamp, which does not bind at S = 5 and
was removed; see item 27. The ~97 days is unchanged.) `argmax (E[S'] − S)/t` collapses to t → 0,
because the gain is linear in t for small t. Recorded in
`test_both_naive_single_review_objectives_degenerate` so the next person does not
re-derive one of them and publish the result. The objective with an interior
solution is expected retention at a deadline given a fixed block budget.

**13. `target_stability = 14.0` was never justified.** Hardcoded in `Task`
(A.1) and `FSRSHeuristic` (A.2). At that target the memorisation problem is
nearly trivial: about 1.2 expected reviews from a fresh item, so the optimal
policy is dominated by the goal boundary and no spacing structure exists to find.
Fixed by deriving the target from the deadline and the student's tolerance for
forgetting (`SSPConfig.for_deadline`).

**14. Accurate is not admissible.** Discovered while validating the new solver.
Bilinear interpolation of the value function is statistically indistinguishable
from the true cost — which makes it right for reporting and wrong for use as
A*'s `h`, since an unbiased estimate exceeds the truth about half the time and an
overestimating heuristic voids the optimality guarantee. Two solver modes now
exist, and `reviews_lower_bound` refuses the inadmissible one. Related
methodology note: the first version of the calibration test used 1500 Monte-Carlo
trials and one seed, came out 0.36 reviews low, and looked like evidence of
solver bias. It was noise. Simulated baselines need error bars.

**15. `block_daily` never blocked the first night of the horizon.** The recurring
window was applied for days 0..n-1, so a window crossing midnight was never
inherited from the day *before* the start. Consequence: 00:00–07:00 on day 0
stayed free, and the scheduler was offered a study block at midnight on the first
night — with zero elapsed time since the topic's last review, a block that costs
one unit and teaches nothing. On a five-block instance that was enough to make
"study nothing" the optimal plan. Found because a test asserting the plan was
non-empty failed. Fixed by iterating from day -1 and letting `block` clip.

**16. The closed-form heuristic was inadmissible.** It summed the per-topic
minimum review counts, but a topic that cannot be finished within the horizon
costs one lateness penalty, not two hundred blocks. Caught by the whole-state-space
admissibility test: `h = 400` against an optimum of `12.38`. Replaced with a
knapsack bound — minimise over the subset of topics that could be finished within
the remaining block budget — which is exact for the argument it makes and is also
what made the combined heuristic worth having.

**17. The default lateness penalty is not comparable across instances.** It is
derived from the number of blocks, which is a sound construction within one
instance and nonsense between two: a 7-block plan and a 14-block plan built with
the default are optimising different objectives. The demo initially printed a
capacity comparison in which more free time appeared to *raise* the cost. The
penalty must be pinned for any A/B comparison, and it now is, in both the demo
and the tests.

**18. Stage 1 of the proposed architecture was never built.** The November
proposal specified a three-stage pipeline whose first stage was "parse user
input", and the January appendix contained `parse_user_calendar(file_path,
days=60)` with `import icalendar` commented out and the body replaced by
`# ... (File reading logic with icalendar library) ...`. The scheduler therefore
only ever ran against `apply_mock_schedule()`, so no reported result was ever
tested against a real calendar. Now implemented in `src/cps/calendar_io.py`, with
RRULE expansion (a DTSTART-only parser marks the whole term after week one free
and schedules study inside every lecture), outward interval rounding, and
midnight-crossing and DST cases covered by tests.

**19. A calendar records busy time, not availability.** Found on the first
end-to-end run: the exported plan put a study block at 00:00–01:30, because a
real timetable contains lectures and a gym session and no event called "sleep".
Availability is calendar occupancy *plus* stated preferences, and the preferences
cannot be derived from the data. `load_availability` now takes a `study_window`
that defaults to 08:00–22:00.

**20. The same degeneracy, a fourth time: the continuation has no clock.**
`rolling.py` plans a short window exactly and replans after each block, which is
what makes a forty-block horizon tractable. But the continuation it uses,
`budget.V(D, S, b)`, is indexed by remaining *blocks* and not by time remaining
before the exam, and its recursion is `V(D,S,b) = min(V(D,S,b-1), <use this
block>)`: the skip branch leaves `(D, S)` unchanged. Waiting neither ages the
memory nor brings the exam closer, so while blocks are plentiful skipping is free.
The value of one more block, `V(b-1) - V(b)` for a topic at S=2, D=7, is 2.6e+01
when one is left and 3.4e-09 when forty-two are. Every window therefore defers,
evaluating the deferral on the assumption of good behaviour later, and by the time
the budget binds there is no calendar left to space the reviews.

Measured with `python benchmarks/replanning.py` (21-day horizon, 42 candidate
blocks, two topics, 60 seeds): the first review lands on day 16 to 19 at recall
0.55 to 0.58, where the SSP analysis puts it on day 3 to 4 at 0.82 to 0.85, and both
topics are ready in 35 to 38% (± 6%) of stochastic runs.

Two hypotheses tested and rejected before finding the cause, both reproducible
with the same script. Larger windows do not help: `--windows 8` gives 0% ready,
worse than window 1. A durable-retention target of 90 days instead of 21 does not
help either (`--target-days 90`): it raises the bar without adding a clock, the
first review is still on day 16 to 18, and 0% of runs reach the target.

The fix is to make waiting consume the resource it actually consumes, which is
calendar time before the exam.

*Status: fixed in milestone M1.* The continuation is now `clock.py`: for each
subject, the expected cost of reaching its target before its own exam, given the
days since its last review. Measured with the same script and seeds (100 seeds;
before: `docs/baselines/replanning-before.txt`, after:
`docs/baselines/replanning-after.txt`):

| | first review of Analysis | both ready | blocks |
|---|---|---|---|
| before, windows 1/2/4 | day 19 / 17 / 16, recall 0.55-0.58 | 35% / 38% / 38% (± 6%, 60 seeds) | 2.5-3.0 |
| after, windows 1/2/4 | day 1.4 / 2.3 / 2.3, recall 0.89-0.93 | 86% / 83% / 90% (± 3-4%) | 5.0-5.3 |

The strict xfail passes and lost its marker. Postponing the first review of the
S=2, D=7 topic now costs 0.48 blocks at four days and 3.0 at eight, where it cost
3.4e-09. How the design was chosen, including three candidates that failed, is in
PROCESS.md, "Milestone M1".

What the fix does not buy, measured in the same run: a greedy scheduler that
reviews each subject when its recall falls to 0.90 (the fixed desired retention of
Anki-style tools) reaches the 21-day target in 0% of runs, because its next due
date falls after the exam, yet its predicted recall *at the exam* is 0.920 against
the planner's 0.932, with 3.7 blocks against 5.0. The planner's advantage is
durability past the exam (mean stability at the exam 20.5 days against 17.0), which
is the objective it was given, not exam-day recall.

The general lesson, now on its fourth instance after `argmax E[S']`,
`argmax (E[S'] - S)/t` and the `V_opt` continuation: **minimising expected review
count is a workload objective, not a deadline objective.** It is indifferent to
*when* the work happens unless the resource consumed by waiting appears in the
state. Each time the search was correct and the thing being asked for was not
what was wanted.

**21. Windows portability, found before the first Windows run.** Items 1 to 20 were
developed and tested on Linux with Python 3.12. Four defects that only Windows would
have exposed were found by inspection and reproduced by simulation before the
project was handed to a Windows user:

- The plan was written through text mode. `icalendar` already emits CRLF, and a
  Windows text-mode write translates each LF again, leaving CR CR LF, which
  stricter calendar importers reject. Fixed by writing bytes. The test forbids
  `Path.write_text` on the export path, which is effective on Linux; the true
  regression test is a Windows CI job.
- A UTF-8 byte-order mark, which Windows Notepad adds, made `Calendar.from_ical`
  raise on the first line (`ValueError: Content line could not be parsed`).
  Fixed by `calendar_io.decode_ics` (`utf-8-sig`) and a defensive strip.
- `demo.py` prints pi and a prime sign, which cp1252 cannot encode, so redirected
  output on Windows raised `UnicodeEncodeError` half-way through. Fixed by
  `console.ensure_utf8_output()`, checked by running the demo with stdout forced to
  cp1252.
- `tzdata` was only a transitive dependency, through `icalendar`. Windows has no
  IANA time-zone database, so `zoneinfo` depends on it. Declared explicitly.

Not verified at the time: none of this had run on real Windows. Status: fixed, and
since milestone M0 verified by the Windows CI job (item 25).

**22. The heuristic-grade solve is not cell-wise below the analysis solve.**
`SSPConfig.for_heuristic` uses 80 retentions on [0.05, 0.999]; the analysis
configuration uses 40 on [0.55, 0.98]. Neither grid contains the other, so on a
finite action set the "lower bound" can miss a slightly better action that the
analysis grid has. Measured in `demo.py`: across the whole state grid the smallest
gap (accurate minus heuristic) is -6.2e-06 reviews, against a mean slack of 2.45
reviews (28%). It cannot change any AO* result, which is why every admissibility
test passes, but it is a real discretisation caveat in a claim the project makes
strongly.

*Status: fixed in milestone M4.* `for_heuristic` now adds every retention of the
analysis grid to its own (`SSPConfig.extra_retentions`), so its minimum is over a
superset of the analysis actions, and
`test_the_heuristic_grade_solve_is_below_the_analysis_solve_in_every_cell` checks
the order cell by cell. The smallest gap is now +0.0 and the mean slack 2.47 reviews
(28%). One consequence worth knowing: `plan.Instance` uses the heuristic-grade solve
as its terminal value as well as its heuristic, so the richer action set also moved
the one-shot optimum of the five-block instance, from 13.23170 to 13.22073, and its
expansion counts slightly (116 to 114 with the capacity heuristic). Every AO* run
still reproduces the exhaustive optimum. `clock.py` never had this caveat: it bounds
delays cell by cell rather than on a grid of points. `budget.py`, superseded, still
does.

**23. The CLI prints a traceback when its output pipe closes early.**
`cps inspect calendar.ics | head -4` raises `BrokenPipeError` with a full traceback
on Linux, because the reader left before the program finished writing. Found while
verifying the package, by a command that was only meant to shorten the output. It is
harmless but untidy in a tool that will be run from a terminal, and Windows may
behave differently (a closed pipe can surface as a different `OSError`). Not fixed.
The remedy is to treat a closed stdout as a normal exit in `cli.main`, with a test,
without catching `OSError` broadly enough to hide a failed write of `--out`.

*Status: fixed in milestone M4.* `cli.main` treats a `BrokenPipeError`, or on
Windows an `OSError` with `EINVAL`, raised while printing as a normal exit (code 0)
and points stdout at the null device so the final flush cannot raise again. The
`--out` write is caught inside `command_plan` and reported with exit code 1, so the
pipe handling can never swallow a plan that was not written. Tests: an in-process
stdout that raises, a real pipe closed before the program writes (run on Windows
by CI), and an unwritable `--out`.


**24. The exported plan referenced a time zone it never defined.** Every event in
`plan.ics` carried `DTSTART;TZID=Europe/Rome:...`, but the file contained no
`VTIMEZONE` component. RFC 5545 (section 3.2.19) requires one for each TZID used.
Google and Apple Calendar resolve a bare IANA name anyway; Outlook does not reliably,
and an importer that cannot resolve the zone may treat the time as floating or UTC
and move every study block by the offset. Found in milestone M0 by reading the bytes
of the exported sample plan, which was being checked for stray `\r\r\n`. Fixed with
`Calendar.add_missing_timezones()` (icalendar 6.1 or newer, now the declared
minimum); `test_exported_plan_defines_every_time_zone_it_references` covers it. The
generated definition covers 1970 to 2038, which is icalendar's documented range.
Status: fixed; import into a real calendar app still to be confirmed by a person.

**25. The first real Windows run: one failure, in a test.** The CI job added in
milestone M0 ran the suite on `windows-latest` for Python 3.11, 3.12 and 3.13 for
the first time. 147 tests passed and one failed on all three:
`test_ensure_utf8_output_lets_a_cp1252_stream_print_them` expected the bytes
`\xcf\x80*\n` and got `\xcf\x80*\r\n`. A `TextIOWrapper` translates `\n` to
`os.linesep` on Windows, which is what a real console stream does too. The UTF-8
encoding under test was correct; the expected value assumed Linux. Fixed in the
test by expecting `os.linesep`. The four fixes of item 21 held: the BOM, CRLF and
tzdata tests passed on Windows, and so did the redirected demo once the suite was
green. Status: fixed; Windows is now verified by CI rather than by simulation.

**26. State aggregation could carry a state across the goal.** Found in milestone
M1 while testing per-subject exams: with the Analysis exam on day 9 (target 9),
the planner reviewed at 3.33 (S from 5.0 to 8.85) and again 1.5 hours later at
recall 0.999 (8.85 to 8.97, still short). `Instance.snap` rounds stability to a 15%
multiplicative grid, and 8.85 and 8.97 both round to 9.36, past the target, so the
window search believed one cheap review finished the topic. The executed
trajectory was exact (invariant 7 held); the *decision* was made on a snapped state
on the wrong side of the goal. Fixed in `Instance.successors`: goal membership is
decided by the exact state, and a snapped state that would cross the target is
pinned to the target's edge. `test_aggregation_never_carries_a_state_across_the_goal`
covers it.

**It had also invalidated a published result.** The one-shot solver aggregates
too. `demo.py` section 4 reported the ten-day, two-topic plan at a cost of 8.83,
studying both topics ("the hard topic on days 2, 8 and 9, the easy one on day 6",
PROCESS.md). Followed with exact FSRS dynamics, that policy costs 28.60: snapped
stabilities had crossed a target the real ones had not reached. With the guard the
optimum studies only the easier topic (days 1 and 6) and its reported and real
costs agree, 17.28 and 17.29. Reproduced by `python benchmarks/aggregation_goal_crossing.py` (figures as it prints
them after the M4 model fixes, items 22 and 27; at the time the demo printed 8.84,
28.61 and 17.30).
`plan.evaluate_exact_dynamics`, which follows an aggregated policy with exact
transitions, now checks this in `test_the_aggregated_cost_is_the_real_cost_on_a_ten_day_plan`,
and the demo prints both costs. The earlier aggregation check ("within 0.1% of
exact") had compared the aggregated model's own value with the exact optimum on a
five-block instance, where it happened to hold; it now also compares the real cost.

A first hypothesis was wrong and is recorded because it was plausible: that
bilinear interpolation towards the zero stored at the target smeared "almost free"
into the states just below it. Measured, the value just below a 9-day target was
1.06 blocks either way, because successors that reach the target are zeroed by the
goal test rather than by interpolation. The grid change was reverted; the test that
checks the property (`test_just_below_the_target_is_at_least_one_more_review`)
stays. Status: fixed.

**27. A second, milder version mix: a post-lapse clamp that FSRS-4.5 does not have.**
`_stability_on_lapse` returned `min(post, S)`, "so that forgetting can never help".
Found in milestone M4 while replacing the neighbourhood check of item 11 with an
exact comparison against an independent implementation of the same version:
py-fsrs 2.5.1, the last release of the Python package implementing FSRS-4.5, by
the algorithm's author. Its post-lapse formula has no clamp, and neither does the
FSRS-4.5 formula on the algorithm's wiki ("The Algorithm", awesome-fsrs). FSRS-5
later added a *different* cap, `S / exp(w17·w18)`, so the clamp was a hybrid that
matched no published version. A trajectory with four lapses in a row exposes it:
py-fsrs gives 1.185347 at the last step, the clamped model 0.927273. Without the
clamp every value of both reference trajectories matches to 4e-14.

Fixed by removing the clamp (`memory.py` and its vectorised twin in `ssp.py`).
Measured effect: the exhaustive optimum of the five-block instance moves from
13.23196 to 13.23170, one aggregated expansion count from 10,133 to 10,136, and no
other number in `demo.py`, `benchmarks/replanning.py` or the clock calibration
changes; the clamp never binds above a stability of about two days. The bounds that
cited the clamp (`plan.best_case_reviews`, `rolling.best_case_stability`) need only
that a lapse never ends above a successful recall from the same state and delay,
which holds without it (largest ratio 0.999, at the stability floor) and is now a
test. The test that asserted the clamp was replaced by one that pins the reference
value [ref:py-fsrs-2.5.1] [ref:fsrs-wiki]. Reproduce the reference with
`benchmarks/fsrs_reference.py` in an
environment with `fsrs==2.5.1`; the project does not depend on it. Status: fixed.

**28. A corroboration that had no source.** METHOD.md, PROCESS.md, the README,
`demo.py` and a test name all said that the optimal retention the solver finds,
0.82 to 0.85, lies "inside the 0.75–0.90 band the FSRS community reports" for
workload-minimising desired retention, and presented that as independent evidence
that the model and solver are right. Found in milestone M4 while building
`docs/REFERENCES.md`: no source for the band could be found. The Anki manual gives
0.90 as the default, "a good balance of retention and workload", and says the
workload rises quickly above it [ref:anki-manual]; that is all. The claim is
withdrawn everywhere; what remains is that the optimum lies below Anki's default,
which is what a workload-minimising retention should do and is a weaker statement.
The test keeps its range as a sanity check chosen here and says so. Status: fixed.

**29. A keyword was found inside a longer one.** Found on the owner's own timetable,
exported from his university's scheduling system: every exam title reads
`Course, Grp: EXAMEN ., Salle: Room`. `find_deadlines` tried the keywords in list
order and matched substrings, so "exam" was found inside "EXAMEN" before "examen"
was tried, and stripping it left "EN" in the subject name. Fixed: keywords match
whole words, plural allowed, longest first. "Contest" no longer contains the word
"test", nor "Finalist" the word "final". Status: fixed.

**30. The subject was the whole title, room and group included.** Same timetable:
the subjects table showed "Computer Programming 3, Grp: EN ., Salle: Salle 5
Estrapade". Fixed in `calendar_io._course_name`: remove the keyword, split what
remains at field separators (comma, semicolon, pipe, a dash with spaces around it,
a colon followed by a space), and take the first field that contains a letter.
Hand-made titles ("Analysis exam", "Final - Economics", "Esame di Fisica") give the
same names as before. A course name that itself contains a comma loses its tail,
which the user sees and can correct in the subjects table. Status: fixed.

**31. A cancelled lecture still blocked its time.** The export marks a cancelled
class with `STATUS:CANCELLED` (RFC 5545) and "COURS ANNULE" in the title;
`expand_events` ignored the status. Fixed: cancelled events are skipped. Status:
fixed.

**32. Exams at the end of a semester were not found.** `service.analyse_calendar`
looked for assessments over the next 120 days. Started on 29 September, that ends
on 26 January, and the owner's exams run from 25 to 29 January: two of six were
found. Now a year (`ASSESSMENT_SEARCH_DAYS = 366`). Status: fixed.

Checked on the owner's timetable, which is not in the repository: 260 events, all
six exams found and correctly named, 246 free blocks of 60 minutes, a plan of 30
sessions reaching every target. The synthetic `ADE_STYLE` calendar in
`tests/test_calendar_io.py` reproduces the format for the tests. One consequence
left as it is and disclosed: planning six subjects over four months took 38
seconds on the development machine, because each of about 246 blocks runs a window
search over six subjects.

**33. A course was one memory item that was already known.** Found on the owner's
timetable, once the exams were read correctly: the plan put its last session on 23
November and nothing in the two months before exams on 25 to 29 January, although
lectures went on until December. The model was working as designed; the design was
wrong for a semester. Each subject was a single FSRS state, rated once by the
student at the start, so the plan only had to keep that state from decaying; it
reached each target (stability of about 120 days) by late November and stopped.
Material taught in October, November and December did not exist for it.
`benchmarks/semester.py` reproduces this on a synthetic timetable in the same
format (`examples/sample-semester.ics`).

Fixed by making the lectures in the calendar the material. `calendar_io.course_of`
reads the course from each event's title, `service` groups a subject's lectures by
week, and each week becomes a topic that appears when its last lecture ends, in the
state of something seen once and shaky (familiarity 2), with a target running from
that day to the exam; what was taught before the plan starts is one more topic,
rated by the student as before. A subject without lectures in the calendar is one
topic exactly as before, so every published result is unchanged (the
`--whole-subjects` flag and `lectures_as_topics=False` keep the old model). Two
consequences for the search, both in METHOD.md §7: each window now chooses among
the topics taught so far, which is exact, and among at most four of them, which is
not; targets are rounded down to whole weeks so that topics share value-function
solves. Stated simplifications, also shown in the app: one study block reviews a
week of one subject, and the familiarity of fresh lectures is a guess. Status:
fixed; the simplifications are disclosed.

**34. A class cancelled in its title still blocked its time.** Item 31 skipped
events with `STATUS:CANCELLED`; the owner's export also writes "COURS ANNULE" in
the title of a cancelled class, and not every export sets the status. Found while
reading the lectures for item 33. Fixed: a title containing a cancellation word
(annulé, cancelled, annullato, entfällt, abgesagt) is skipped too; "Annual review"
is not. Status: fixed.

**35. Planning a semester was slow.** Six subjects over four months took 44 seconds
on the owner's timetable and 39 on the synthetic semester of item 33, and the first
version of topics was slower still. Three changes, none of which alters a result: the search caches the hash of
its states and the memo of the waiting value keys on the exact arguments before
rounding them (a value is now computed at the rounded arguments, so a memo can be
shared or cleared without changing anything); the value-function solves use slices
instead of copies and run in threads; a table is solved only as far before the exam
as its topics are ever queried, and solved tables are kept for the next plan. The
cap of four topics per window (item 33) is the one change that trades quality for
time, and `benchmarks/semester.py --candidates 3 4 6` measures it. Measured on the
development machine, which is not the reader's: the synthetic semester with each
course as one topic, 39 seconds before and 26 after, the same 27 sessions; with a
topic per week, 38 seconds. Status: improved; the remaining time is disclosed in the
README.

**36. The optimiser's advantage over a simple rule had never been measured on a real
horizon.** The project's centre is the search: clock value functions and AO* over
windows, checked exact against exhaustive search. What it had never been compared
with, on a semester, was the simplest rule a person would write. Found while
reviewing the whole concept after items 33 to 35. On the synthetic semester
(`benchmarks/rule_vs_planner.py`), "study the taught topic you remember least" reaches
65 of 69 topics at target in 246 sessions and 0.01 seconds, against the planner's 63
in 222 sessions and about 40 seconds; the same rule restricted to recall of 0.93 or
less reaches 63 in 235 sessions, with higher predicted recall at the exams (0.978
against 0.967). The search saves about one session in twenty on the model's own
objective, which METHOD.md §5 already said is flat where plans differ. Nothing
published is wrong: the planner's results stand as stated, including its advantage
over the fixed-0.90 rule. What changes is what the product runs: the assistant
(`assistant.py`, METHOD.md §8) schedules with rules, instantly, and adds what the
planner never modelled (deadlines, a weekly budget, days off, exam practice); the
planner stays as the research reference and a switch in the app. Status: resolved by
the choice of engine; the comparison is a benchmark.

**37. The web app refused its own forms in a real browser.** The hosted app
(`cps.web`) refused a POST whose `Origin` named another host, to stop a page on
another site from sending its forms. Its answers also say `Referrer-Policy:
no-referrer`, so that a plan's secret address never leaves in a referrer; under that
policy Chromium sends `Origin: null` with the site's own form posts, and every
"Start" was refused with 403. The tests had passed, because the test client sends no
`Origin`; found in the first browser run at phone width. The check now reads
`Sec-Fetch-Site`, which browsers send for this purpose, and refuses "cross-site" and
"same-site"; a test sends each header as Chromium did. Status: fixed.

**38. The hosted app lost the calendar the owner had asked for.** The Streamlit page
has had a calendar to drag busy times on since the owner asked for one (PR 3). The
hosted app (item 37's PR) was built with no JavaScript, to keep its security model
simple, and asked for busy times as typed rows in a form. Found by the owner on first
use: "nobody would ever pay to insert manually their busy times". A design choice
that removed a requirement, made without asking. The Week page is now that calendar
(the same file serves both front ends), under the same Content-Security-Policy,
which meant setting styles through the CSSOM instead of style attributes; the typed
form stays behind "Type them instead" and every page works without the script.
Two defects of the widget itself came out while adapting it, and are fixed for both
front ends: its grid had seven columns written into the stylesheet, and on a touch
screen a swipe to scroll ended in a cancelled pointer that it treated as a tap, which
added a block. Checked in Chromium at desktop and phone sizes: drag, move, tap,
report page, no console error. Status: fixed.

**39. On a phone, the calendar cuts course names mid-word and at the bottom of a
block.** Found while taking the README's screenshots of `cps web` at 390 px (the
sample semester, three-day view): "Computer Programming 3" wraps as "Programmin / g
3", and a 90-minute block whose title needs five lines loses the last one ("Work on:
Deep Learning project report" ends at "project"). The desktop week is not affected.
Allowing hyphenation and breaking only whole words changed nothing in headless
Chromium: the word is wider than the column. A fix needs a decision on what a block
shows when its title does not fit (a shorter label per course, a smaller type size
on phones, or an ellipsis with the full title in the popover), and a check in a real
phone browser. Status: open.

Fixed with the Apple-style redesign, by all three: in a column under 120 px a block
shows the short name (the course, without "Self-test:" or the group and room); its
lines are clamped to the block's height, the last ending in an ellipsis; and when a
single word is wider than the block (two blocks side by side), it shows one line with
an ellipsis instead of a word cut in two. The full title is in the tooltip and the
popover. Checked in Chromium at 390 px on the sample semester's lecture days: 14
blocks, no word wider than its block, no title past its block's bottom (the check
measures each word with the block's own font). A real phone browser has not been
tried. Status: fixed in Chromium; open for a real phone.

**40. The hosted app is in French and English; some of what it shows is not.**
Found while translating the app (DECISIONS.md, D10), by listing every sentence a
student can read and where it is written. Translated: every page and the scripts'
messages, what each session says to do and why, the plan's warnings, the errors a
student meets in the app (setup, tasks, moving and reporting sessions, a timetable
link that cannot be read), dates and numbers, and the calendar feed's events.
`tests/test_i18n.py` fails if a marked sentence has no French. Still in English:
the Streamlit workbench and the CLI (research tools, by choice); the research
planner's explanations (the product runs the assistant); errors about a busy time
typed in the settings' table (`calendar_io` writes them); and anything a plan wrote
before it was made again in the new language, which happens at its next refresh or
change. Course names and timetable titles stay as the university wrote them. The
French was written by the AI assistant that built this, and no French speaker has
reviewed it yet. Status: open until a French speaker has read every screen.

**41. The timetable reader was fitted to one university's export.** The owner asked
for it not to be ("don't overfit on my calendar; the algorithm has to be general").
Found by `tests/test_generality.py`, which builds a synthetic semester in the shape
of eleven systems and countries (ADE, Hyperplanning, Celcat, an Outlook export with
course codes, Italian, German, Spanish, Dutch, Portuguese, US and Japanese
timetables) and asks for the exams, each lecture's course, and a plan. Only the ADE
shape passed. The causes: exam words missing ("examination", "appello", "Prüfung",
"tentamen", "exame", "épreuve", "devoir surveillé"); words that qualify the exam
left in the course's name ("Examen terminal - Mathématiques" was the course
"terminal", "Examen final de Cálculo" was "final de Cálculo"); brackets naming the
kind of event kept ("Algebra 3 (Lecture)" was not "Algebra 3"); kinds of class
unknown in Italian, Dutch and US timetables ("esercitazione", "hoorcollege",
"discussion"); and "Final Cut Pro workshop" taken for an exam. Also, the start page
proposed Paris time to everyone. Fixed: the exam words; every exam word removed from
the course's name, then qualifiers, connectives and kinds of class trimmed from its
ends; brackets dropped when all they say is the kind of event; "final", "test" and
"quiz" not counted in a title that names a kind of class; the time zone taken from
the device. All eleven shapes pass, with a plan inside the student's hours in each
time zone, plus an all-day exam, a personal calendar with no exams, and course
names that only contain an exam word. Still true: these are synthetic semesters
written from how each system is documented to name events, not real exports; one
real export (Pegasus's: item 272) has been read; and keyword reading fails visibly on a shape no
one has seen, which the settings page lets the student correct. Status: fixed for
these shapes; open for real exports from other universities.

**42. On a phone, a long form's Save button sat under the tab bar.** Found in the
browser run of the session log at 390 px: the button that sticks to the bottom of a
long form (Settings' "Save and plan", the log's "Save") stuck to the bottom of the
screen, where the tab bar is, and the form's own content was drawn over it, so a tap
reached a label instead. The Python tests could not see it; a click in Chromium
could. Fixed: on pages with the tab bar the button sticks above it, and above the
form's content. Status: fixed in Chromium; a real phone not tried.

**43. A post whose second photo was refused left its first photo on disk.** Found
while writing the network's tests (step E4b): `create_post` cleaned and wrote each
photo in turn, so when a later photo was refused (not a JPEG or PNG, too large), the
earlier ones were already files with no post, kept until nothing (no plan, no sweep)
would ever delete them. Nobody could see them (a photo's address needs its post), but
they were kept without a reason, which the privacy page does not allow. Fixed: every
photo is checked before any is written (`social.create_post`). Status: fixed; files
left by the earlier code, on a store that has run it, are not swept.

**44. A report on a post was logged as a session's report.** Found while writing the
pilot's measures (step E6): the moderation step logged a student reporting a post or
a comment as the event `report`, the kind the event log already used for a session
reported done, skipped or hard, so every moderation report would have counted as a
session report in the pilot's numbers. No measure read the log yet, and nothing was
hosted. Fixed: a moderation report is logged as `flagged`. Status: fixed; a store
that ran the earlier code holds such events under `report`, with a post or comment
kind (`post`, `comment`) as their detail, which tells them apart.


**45. The pilot's north star did not count sessions reported hard.** Found while
adding the recall question (step E9): `service.engagement` counted a session as
confirmed when its report was "done" or "hard", but a session reported hard is
stored as "struggled", so a student whose only report in a week was hard was not
counted in the north star. Nothing was hosted, so no number was wrong anywhere it
was read. Fixed: the measure uses `progress.Session.confirmed`, the one definition
the streak already uses, which now also counts a self-test's recall answer.
Status: fixed.

**46. A form with more photos than it takes dropped the extra ones without a word.**
Found while building the notes library (step E10): the browser script that shrinks
photos before sending them (`web/static/log.js`) sent the first four files chosen
and ignored the rest, so a student who chose five photos of a session lost the fifth
and was told nothing; without the script, the server refused the form instead. It
mattered more for notes, whose pages are the content. Fixed: the script reads the
form's limit (`data-max-photos`, four, or eight for notes) and refuses a choice over
it with a message, before anything is sent. Status: fixed; checked in Chromium, not
by the Python tests, which do not run JavaScript.

**47. A session timed from the plan was counted twice.** Found while building the
study group's weekly hours on the Trends code (step E12): starting the focus timer
on a planned session and logging it reports that session done and keeps a logged
session, and the hours added both. 50 minutes of study on a planned 90-minute
session showed as 2 h 20 on Trends (hours per week, the tiles, hours per course),
the day was shaded as two sessions on Progress, the weekly review said "You also
logged 1 focus session" about the session it had just counted, and the pilot's
over-the-limit measure counted both. Fixed: a logged session keeps the id of the
planned session it was timed from (`progress.Session.sid`, `trends.Logged.sid`),
and `progress.merge_logged` and the Trends sums count it once, as the planned
session reported done, for its planned length, as any session reported done
counts. Status: fixed; `tests/test_focus.py` and `tests/test_trends.py` reproduce
it. The measured minutes still show on the logged session itself.

**48. Every toast arrived off centre.** Found while adding motion (step E14): the
toast is centred with `transform: translateX(-50%)`, and its entrance animation
(`pop-in`) animated `transform` without that translation, so for its first 0.2 s
each toast sat half its width to the right, then jumped to the centre. Fixed: the
toast's own entrance keeps the translation (`toast-in`), and it sinks away the same
way. Status: fixed; seen in Chromium, not by the Python tests, which do not run the
page.

**49. The home page's title was split into two columns on a computer.** Found while
checking the public demo's home page in Chromium (step D31): the Progress page's
pair of tiles (the week's ring and the streak) used the class `hero`, which the home
page already used for its title, and its rule (two columns) applied to both. Since
the Progress commit, the home page on a screen wider than 520 px put the steps and
the lead on the left and the title on the right, half empty. Fixed: the Progress
pair has a class of its own (`pair`). Status: fixed; seen in Chromium, not by the
Python tests, which do not lay out the page.

**50. `cps demo` crashed on a store an earlier version had made.** Found by the owner
on Windows, trying step D32 (`cps demo --public --fresh`): `TypeError:
Showcase.__init__() got an unexpected keyword argument 'offset_days'`. The default
store (`%TEMP%\cps-demo`) still held the first `cps demo`'s marker, whose fields
D31 changed, and the marker was read before `--fresh` could remove the store, so
`--fresh` could not help. Fixed: a marker another version wrote is recognised as
this command's own (`showcase.Outdated`), and the store is made again, with a line
saying so. Status: fixed; `tests/test_showcase.py` writes the earlier marker and
runs the command with and without `--fresh`. Another shape change will not crash it
again, but it will throw the old demo away, which is all a demo store is for.

**51. The app's icons were missing from an installed package.** Found on the live
demo right after step D33 was deployed: `/static/icons/icon-512.png` answered 404.
The package data listed `static/*`, which does not reach into the new `icons`
folder, so `pip install .` (as Render does) left the icons out, while the tests,
run from an editable install, saw them. Fixed: the folder has its own pattern.
Status: fixed; `tests/test_install.py` now checks that every file under the web
app's `static` and `templates` folders is matched by a package-data pattern, so a
new folder cannot be forgotten again.


**52. A plan with no exam or deadline was never deleted.** Found while moving the
retention to 12 months after the last visit (step 3, D36): `subscription_expiry`
returned nothing for a plan without a plan made (a week drawn, then abandoned before
any exam, D32) or without any exam or deadline in it, and the sweep deletes only
what has an expiry, so those plans were kept for ever, against the privacy page's
promise. The same rule deleted a student's whole history 30 days after their last
exam, between two semesters. Fixed: every plan is deleted 12 months after it was
last opened, or made (`Subscription.seen`, `created`); the sweep checks a plan saved
under the old rule (or with no expiry) again before deleting it, and gives it the
new one. `created` also follows the clock given to `new_subscription` now, as the
rest of the plan does, instead of the machine's. Status: fixed;
`tests/test_web.py` (a drawn, abandoned plan is swept; a plan saved under the old
rule is moved, not deleted) and `tests/test_accounts.py`.

**53. A section reached by its address was hidden under the top bar.** Found in
the browser run of step 3, at desktop and phone widths: Settings' sections have
anchors (`#account`, `#semester`, and before them `#app`, `#language`,
`#appearance`, `#ai`), and the translucent top bar, which stays on screen, covered
the heading the browser scrolled to. The new recovery-code field was also cut short
on a phone (its placeholder did not fit beside its button). Fixed: a heading with
an anchor keeps clear of the bar (`scroll-margin-top`), and the field takes the
whole line on a narrow screen, its button below. Status: fixed; seen in Chromium,
not by the Python tests, which do not lay out the page. The same run recorded one
passkey registration and one sign-in from Chromium's own authenticator
(`tests/data/chromium-passkey.json`), which `tests/test_accounts.py` checks the
server's verifier against.

**54. On a phone, the floating "+" covered what was under it.** Found in the tour of
every page at phone width for the polish pass (D37): the round button floating
above the tab bar sat over the right end of Settings' "Save and plan" button and
over the last line of whatever card was beneath it (the group's hours on Progress,
a session's text on Today), on every page that showed it. Fixed: the button is gone;
on a phone, a new task is the "+" in the top bar, as in Apple's own apps, and the
N key and the wide top bar's "New task" are unchanged. Status: fixed; seen in
Chromium, not by the Python tests, which do not lay out the page
(`tests/test_start.py` checks the "+" is absent while the week is being drawn, as
the floating button was).

**55. Chrome's reminders would have been refused.** Found in the browser run of step
4 (D38), before release: the server accepts a device's push address only at a known
push service, and the list had Chrome's under `fcm.googleapis.com`; the Chromium of
the run, subscribing for real, was given an address under `jmt17.google.com/fcm/send/`,
and the page said reminders could not be used on this browser. Fixed: a google.com
host is accepted under the `/fcm/` path only, so the server still cannot be made to
post anywhere else. Status: fixed; `tests/test_reminders.py` holds the address as
Chromium gave it, and the refusals (another path on a google.com host, a look-alike
domain).

**56. A long button's words ran past its edges on a phone.** Found in the browser run
of step 5, on an invitation link's page at 390 px (and in Italian at 375 px): buttons
keep their words on one line (`white-space: nowrap`, right for "Save" or "Join"), so
"No plan yet? Start one, then open this link again" overflowed its rounded edge.
Fixed: the invitation page's buttons wrap. Status: fixed; seen in Chromium, not by
the Python tests, which do not lay out the page.

**57. Today and the calendar had no way to the privacy page.** Found while adding the
feedback link (D43): the plan's own screen draws its panel and calendar in place of the
page body, and the footer that every other page carries (Privacy, and now Terms and
Send feedback) is part of that body, so the screen students open most linked to
neither; the privacy page was two taps away, through Settings. Fixed: Today's panel
ends with the same three links. Status: fixed; checked in Chromium at 390 px.

**58. The tests' form scraper sent a dropdown's label for an empty value.** Found
while adding "Sized by each course" to Settings (D46): the helper that submits a page's
form as a browser would read `<option value="" selected>Sized by each course</option>`
as the label, because an empty value counted as missing, and posted "Sized by each
course" as a number of hours, which the page then refused. A browser sends "". No
student was affected: the page was right, the test's reading of it was not. Fixed in
the four copies (`tests/test_web.py`, `test_start.py`, `test_routine.py`,
`test_engine_review.py`). Status: fixed.

**59. The generality tests' timetable could not hold four lectures a week.** Found
while adding a US course with two lectures and a lab (D50): `tests/test_generality.py`
built each lecture's first date as "28 + i" September, so a fourth lecture asked for
31 September and the test failed before reading anything. Every earlier case had two
lectures, so none had met it. Fixed: days are added to 28 September. Status: fixed;
the existing cases' dates are unchanged.

**60. A session the student moved was in the calendar feed at the wrong time.** Found
while adding quick self-tests (D48): the feed (`service.export_ics`, the calendar
students subscribe to) wrote each session as a block from its slot of the plan's grid,
but a moved session (D21's pins) has no slot of the grid (its slot is a negative
marker), so it appeared at 23:30 the night before the plan began, and a quick
self-test appeared as a 90-minute block. The app's own calendar was right: it reads
each session's start and end. Fixed: the feed takes each session's own times
(`calendar_io.plan_to_ics(times=...)`). Today's "this week" hours had the same
assumption (sessions times the block length) and now add the sessions' own lengths.
Status: fixed; `tests/test_engine_review.py` checks every session of a plan, a moved
one and a quick one against the feed.

**61. A test left a database connection open.** Found while reading Gate C's full
run, whose one warning was a `ResourceWarning: unclosed database` raised during a
tasks test: `tests/test_store.py` read the store with `with sqlite3.connect(...) as
db`, which commits on leaving but does not close the connection, so it was closed by
the garbage collector later, during whichever test was running. The product's own
connections were closed (`Store._connect`). Fixed: the test closes it
(`contextlib.closing`). Status: fixed; the full run has no warning.

**62. Selects inside a card had no chevron.** Found in the design pass (D57), on
screenshots of every page: the rule that gives fields inside a card their gray set
`background`, a shorthand, which also reset the `background-image` that draws a
select's chevron, so every select in a card (Settings, the setup page) looked like a
text field. Fixed: the rule sets `background-color` only. Status: fixed; checked in
Chromium, light and dark.

**63. Progress's count was drawn at caption size.** Found in the same pass: the rule
meant for the caption under a number in a pair of cards (`.pair .card span`) also
matched the spans motion.js wraps around a number that counts up (D30), so "4/8" on
Progress was drawn at 0.9rem instead of the large size. Fixed: the rule matches the
caption only (`.pair .card > div > span`). Status: fixed; checked in Chromium.

**64. In dark mode the selected segment could not be seen.** Found in the same pass:
the selected segment of a segmented control (the calendar's Day / 3 Days / Week, the
top navigation, Community's tabs) was drawn in the card colour, which in dark mode
(#2c2c2e) is the colour of the control's own track, so nothing showed which one was
selected except the weight of its words. Fixed: a thumb colour of its own, white in
light and gray in dark (`--thumb`), as iOS draws it. Status: fixed; checked in
Chromium.

**65. The focus clock started late and counted a page kept open as time away.**
Reported by the owner, 2026-10-16: started 30 seconds into a minute, the focus
timer showed 0:00:30 at once. The cause was larger than the clock: a focus session's
times were kept to the minute (`_iso`, made for the plan's events), so the start was
the minute before, and so was every heartbeat's time. A heartbeat's gap was then
measured from that earlier minute and often passed the 75-second grace: started at
:50 and kept open for 10 minutes, a session counted 10 times away and 500 seconds
lost, so the diary showed fewer focused minutes and "left the app" when the student
never had. The tests started every session on a whole minute, where nothing is cut.
Fixed: a focus session keeps its times to the second (`service._instant`); a test
starts one 50 seconds into a minute. Status: fixed; sessions logged before the fix
keep what was measured then.

**66. A fresh store could fail to open at the server's first start.** Found while
preparing the pilot's host, 2026-10-19, by running the pilot's start command on an
empty disk: the log showed "sweep failed ... database is locked". At start, the
expiry sweep, the first backup, the reminders and the first request all open the
store at once; `service._store` cached one `Store` per file, but a cache does not stop
threads that miss it together, so each built its own, and one setting WAL while
another made the schema failed (another time, two added the same column: "duplicate
column name"). Harmless on that start (the sweep runs again six hours later), but a
student's first request could have met it. The tests open the store once, on one
thread. Fixed: one lock around opening, so one thread opens the file while the
others wait; a test opens a fresh store from eight threads at once, five times.
Status: fixed.

**67. After an update, a returning visitor kept the old look.** Reported by the owner,
2026-10-19: once calm glass (D73) was live on the demo, their laptop and phone still
showed the old design, with the new page around it (the greeting of the hour was
there, the glass was not). A fresh browser showed the new design. Two causes, each
enough. The app's files went out with no caching rule, so a browser guessed how long
its copy was good (a share of the time since the file last changed) and used it
without asking; the service worker filled its new cache from those same copies at
install, then showed its kept copy first and refreshed it only in the background. Reproduced in
Chromium: a page kept by the worker, then the style sheet changed on the server, then
one reload: the old one. The tests checked that the worker's files exist, not how
they are refreshed. Fixed: the app's files go out with `Cache-Control: no-cache`
(kept, but asked about each time; a 304 when unchanged), the worker fills its cache
from the server (`cache: "reload"`), and answers with the server's copy when it
arrives within three seconds, the kept copy otherwise and offline (`freshFirst`,
worker v6). The same reload then shows the change, and offline still shows the last
copy. A test checks the headers, the 304 and the worker. Status: fixed; a browser
that already holds the old worker gets the new one on its next visit, and the look
on the visit after.

**68. On a phone in dark mode, the top bar was black over glass pages.** Reported by
the owner, 2026-10-19, with screenshots of the demo: the top bar solid black, the
cards glass, the fields and the save bar of Settings solid too. Cause: D37's
scroll-linked top bar (`bar-solid`, driven by the page's scroll) gives the bar a
solid fill, and an animation's value wins over the calm-glass rule (D73) whatever
the selectors; the fields and the save bar had never been given glass. The tests
read the templates, not what the browser paints. Fixed: on a plan's pages the bar's
animation is off and the fields and the save bar are glass
(`body[data-sky] .topbar`, `--glass-field`, `.sticky-actions`). Checked in Chromium:
the top bar's computed background is the glass fill at nine moments of the day, in
light and dark, at 1280 and 390 px. Status: fixed.

**69. On a phone in French, two tab labels ran into each other.** Found while
checking item 68 at 390 px: in the floating tab bar beside Spark (D73), a column is
about 57 px and "Communauté" is 65 px at that size, so it touched "Progression". The
check of D73 was in English, where every label fits. Fixed: in the floating bar the
labels are a little smaller with a 2 px gap between columns, and below 340 px Spark
waits above the bar instead of beside it. Measured in Chromium at 320, 344, 360, 390
and 430 px: no label overlaps another and none leaves the bar. Status: fixed.

**70. A band behind the save button, and thick grey scrollbars on Windows.** Reported
by the owner, 2026-10-19, with a screenshot of the questions about the week in dark
mode on the demo: a black band behind "Next: see your week". On main the band was the
page's own colour, opaque; this branch's glass band (AUDIT 68) still showed as a box
with hard edges where the form is short and the bar is not stuck. The same
screenshots showed Windows' default scrollbar, grey with arrows, between Today's panel
and the calendar. Fixed: on a plan's pages the save button floats on its own shadow
with no band, and scrollbars are thin, in the app's grey (`scrollbar-width`,
`scrollbar-color`, with zero specificity so the strips that hide theirs still do).
Checked in Chromium at 970 and 390 px on the questions about the week and on Settings
scrolled; Windows' own scrollbar not seen here. Status: fixed.

**71. Full-screen focus lost the sky.** Reported by the owner, 2026-10-19, with a
screenshot: in full screen the timer sat on flat grey. Full screen shows the focus
section alone, and the sky is painted behind the page (`body::before`), which is not
in it. Fixed: the section carries the same sky while it is full screen
(`body[data-sky] .focus:fullscreen`). Checked in Chromium in light and dark; a test
keeps the rule. Status: fixed.

**72. The focus ring fell out of step with the clock.** Reported by the owner,
2026-10-20, with a screenshot: at 0:29:45 the ring that goes round once a minute was
nearly closed, where it should have been three quarters round. The ring was a CSS
animation started when the page loaded; every heartbeat (every 30 seconds) set its
delay again to the session's seconds, as if it had just started, so each beat pushed
it further from the digits. Found by reading `focus.js` against the screenshot; no
test runs the script. Fixed: the ring is drawn from the same clock as the digits on
every frame, and the digits turn on the second rather than up to a second late; a
beat that corrects the clock moves both together. Checked in Chromium: sampled once
a second for 40 seconds across a beat, the ring stayed within the second shown by the
digits. Under reduced motion the ring stays a still, full circle, as before. Status:
fixed.

**73. The lists of a course's topics, of cards found and of a group's notes ran to
the card's edge.** Reported by the owner, 2026-10-21, with a screenshot of "Les
thèmes de tes cours": the course names touched the card's left edge, the separators
started in the wrong place, and the row under the pointer was underlined like a link.
A grouped list that is itself the card (`ul.card list`) gets its margins and its
link style from a rule per list (`.decks`, `.group-members`…); the lists added with
D81, D84 and D85 had no such rule, so `.list`'s `padding: 0` won over `.card`'s.
Found from the screenshot, then every `card list` in the templates was checked: five
had no rule. Fixed with one rule for every list that is a card (its rows inside the
card's margins, a row that leads somewhere drawn as text, its title tinted under the
pointer), which the older per-list rules agree with. Checked in Chromium at 1280 px
and 390 px, light and dark. Status: fixed.

**74. The syllabus reader, tried on a real semester's program, read its prose as
topics and missed its weights.** Found on 2026-10-22, reading the 17-page program the
owner sent (seven courses in one PDF) with the readers of D81 and D83. The whole text
gave 60 "topics", starting with the cover page and the contents page; cut by hand, a
course's description gave a line of prose per topic, "Language of instruction:
English" was a topic, a dated schedule ("Tue, 15-09-26 1 Course intro…") kept its
dates and its readings in each title, and "Learning Objectives" and "Course
Description" were not headings. Of the seven assessments, none was read: "Partial
exam 1 (20%)" stopped at the digit in its label, "(10% + 10%)" counted as parts, and a
line that wrapped split a part from its weight. The tests had been written from the
shapes the ECTS guide lists, one course at a time, never a whole document. Fixed with
D90: a document cut into its courses, page furniture dropped, schedules read row by
row, more headings, prose and labels skipped, assessment parts read as written. On the
owner's document, all seven courses are now found, with their credits, hours and
assessment (`tests/test_program.py` and `tests/test_generality.py` keep the same shapes
with made-up text). Status: fixed for these shapes; other documents remain untried.

**75. Pages kept a slow device busy while nobody touched them.** Reported by the owner,
2026-10-22 ("i have a very powerful laptop we need to make sure it is not too heavy to
run on simpler hardwares"); found by measuring (`benchmarks/page_cost.mjs`): in
headless Chromium, whose software rendering stands in for a weak graphics chip, every
plan page held 73 % to 110 % of a CPU core while it sat open. The sky drifting behind the
glass, Spark's loops, the garden and the home page's lights never stopped, so the page
drew 60 frames a second and every pane blurred again on each; Spark's tour also laid the
page out on every frame. Nothing had measured a page's cost at rest; the design was
checked on fast machines (D73, D76). Fixed with D93: ambient motion rests six seconds
after the last tap or key, the sky holds still, the glass turns solid on a device that
blurs too slowly (or by the new setting), and the tour and the focus ring stop drawing
every frame. Read 15 to 25 s after opening, the same pages now take 0 % to 5 % of a core;
the first seconds after opening still cost a weak device more (D93's table). Status:
fixed for pages at rest; not measured on a real low-end device.

**76. The calendar feed carried the plan's address, so whoever saw the feed could
change the plan.** Found on 2026-10-23 while designing e-mail accounts (D94), by
reading `service.session_url`: each study session in the feed links back to
`/s/<token>/<session>` to report it, and that token is the plan's own address. The
privacy page said the feed lets one see the plan and the page's address lets one change
it; through the feed's links, the first gave the second. A calendar shared with family,
or a feed's address passed on, was enough. Status: fixed for plans of an account
(D94), which open only for their account whatever address is held; a plan without one
(the demo's students, any made before D94) is as before, its feed's links still opening
it.

**77. The walk that measured the app counted what closed folds held.** Found on
2026-10-23 while measuring the lighter setup (D98): the busiest setup screen still came
out at 102 things to tap after its extras were folded away, against 25 to be seen on
screen. `benchmarks/screen_load.mjs` took an element as on screen when it had a box, and
Chromium gives a box to what a closed `<details>` holds. The review of 2026-10-22 said "a
closed fold's content is not counted" and was wrong: its 104 things to tap and 75 fields
on "Check what was found", and 138 on Settings, included the folded "Add an exam", "Type
them instead" and the rest. Status: fixed; an element inside a closed fold now counts
only if it is the fold's own summary. Measured again with the fixed walk, the same app
gives 80 things to tap and 51 fields on that screen, and 117 on Settings; the review's
conclusions stand, its counts of those screens were too high.

**78. Five sections in a tab bar laid out for six.** Found by the owner on 2026-10-23,
on the branch of D97 before it was merged: the phone's tab bar kept
`grid-template-columns: repeat(6, 1fr)` from the six sections of D88, so the five of D97
sat in the left five sixths with an empty column at the right. Status: fixed; the bar now
makes as many equal columns as it has links (`tests/test_simpler.py` checks the rule).

**79. A backup could be found before it was whole.** Found on 2026-10-23 by CI on
Windows (Python 3.13), on the branch of D96 to D98: `test_the_running_app_backs_up_the_store`
found the day's copy and read no plan from it. `Store.backup` opened the copy under its
final name and then filled it, so anything that looked for `cps-*.sqlite` meanwhile (the
test; on the server, a sync or an off-site copy of the backups folder) found an empty or
half-made database. The branch's two new tables made the copy a little longer, enough for
the slower runner to look in between. Status: fixed; the copy is written as
`<name>.part` and moved to its name once complete (`tests/test_store.py` checks the
order).

**80. The lengths on Focus drawn as an empty pane.** Found by the owner on 2026-10-25, a
screenshot of Focus: "How long?" and its lengths sat in a rounded pane of their own, the
words and the first length touching its left edge. The lengths are a `<fieldset>` inside
the session's card, and the glass of D73 gives every fieldset a pane, since setting up
uses fieldsets as its sections; this one had no padding, so the pane hugged what it held.
Status: fixed; a fieldset that only groups controls inside a card is marked `bare` and
gets no pane, under every glass setting (`tests/test_lively.py` checks both).

**81. The privacy page said nothing from the network goes to the model.** Found on
2026-10-25 while adding cards from a course's materials (D101): since D84 a student with
AI on could have cards written from a note shared with them by a classmate, a group or
the library, and the privacy page said "Nothing else is sent: ... nothing from the
network"; the hint beside the AI switch in Settings did not name flashcards at all.
Status: fixed; both name the notes the student can open, theirs or shared with them, and
a course's topics, and the form that shares notes says that whoever can open them can
make flashcards from them, with a model when their AI is on. Whether a classmate's notes
should be sent under the reader's yes alone is a question for the owner (D101).

**82. The feed's first line asked a member to choose a handle.** Found on 2026-10-28 in
the browser check of D102: the demo's student, who has a handle, opened the app on the
feed under "Choose a handle to join your classmates". Community's first-visit line (D97)
was written for a student who has not joined, and was shown to every student; a member
who opened Community for the first time read it too, but since D102 it is the first
sentence of the app for every member. Status: fixed; a student with a handle reads what
the feed is ("What your classmates studied, explained and shared"), one without still
reads the invitation (`tests/test_front_door.py` checks both).

**83. The weekly review's link led to an anchor that did not exist.** Found on 2026-10-28
while folding Progress (D103): the weekly review on Today links to "See your progress" at
`/progress#review`, and no element of Progress had that id, so the link opened the top of
the page instead of last week's review. Status: fixed; "Last week" has `id="review"`, and
the link asks for "More detail" open (`?more=1#review`), since the review is inside it now
(`tests/test_lighter.py` checks both).

**84. A course taken again was never asked about.** Found on 2026-11-02 while showing
each exam beside its forecast (D105): the answer to "How did the exam go?" (D56) was kept
under the course's name alone, and Today asked only about courses with no answer, so a
student who failed an exam and set its course's next date was never asked about the
resit, and a second answer would have replaced the first. Status: fixed; an answer is
kept under the course and the exam's moment, and one kept before answers only the exams
of its course before it was given (`tests/test_exam_outcome.py` checks both, and that the
first answer stays).

**85. The 41st student of a lecture could not sign up.** Found on 2026-11-03 in the full
check (D106): new accounts and new plans were limited to 40 an hour per network address,
written when the pilot was 10 to 20 students; a lecture hall on one Wi-Fi shares one
address, and the first year to launch is fifty. Status: fixed; 200 an hour for both
(`tests/test_full_check.py`).

**86. The home page scrolled sideways on a phone.** Found on 2026-11-03 in the full check:
the glow behind the sign-up form spilled 30 % past each side of its section, and a
phone's browser widened the page to fit it (481px on a 390px screen) and zoomed it out.
Status: fixed; the glow stops at the screen's edge and the home page clips sideways on
its root too; 360, 390 and 1280px measured in Chromium with a mobile viewport.

**87. Two IDs appeared twice, and some pages had no main heading.** Found on 2026-11-03 in
the full check: Progress had `id="review"` on the section AUDIT 83 named and on the card
inside it; Diary, Explain and New notes had two course lists `id="qa-courses"` (the page's
and the quick-add sheet's); Agenda and Card review had no h1, and Science, Community and
Semester went from h1 to h3. Status: fixed; `tests/test_full_check.py` checks thirteen
pages for one h1, no level skipped and no ID twice.

**88. `/health` said "ok" without looking at the data.** Found on 2026-11-03 in the full
check: Docker's check and an uptime monitor would have seen a server with a missing or
damaged database as healthy. Status: fixed; it reads the database and answers 503 when
it cannot.

**89. Buttons, grey text and the tab bar's labels were hard to read.** Found on 2026-11-03
in the full check: white on the base blue was 4.0:1 (outside a plan's sky: the home page,
signing in, offline), on dark-mode buttons 3.3 to 3.7:1, on red 3.4 to 3.6:1; grey text was 3.3:1, the setup
steps and the footer about 2:1; the tab bar's labels were 9.6px and some badges and
labels under 12px. Status: fixed (D106): 4.5:1 for text everywhere, 12px except the tab
bar on narrow phones (11px, 10px under 341px).


**90. Today offered the first day's short session again after it was done.** Found on
2026-11-03 while building the first run (D107): a new student who timed the first day's
25 minutes (D106) and logged them came back to Today that evening to "Start today: 25
minutes on…" once more, as if nothing had been done; the offer looked only at the plan's
sessions, not at the diary. Status: fixed; it stops once a session is logged that day
(`tests/test_first_run.py`).

**91. A form sent in the background lost the value of the button that sent it.** Found on
2026-11-03 while building reactions (D108) in Chromium: ui.js disabled a form's buttons
before reading its values, and a disabled button's name and value are not sent, so a
reaction tapped with the script reached the server without its kind and was refused
("choose a reaction from the list"); without the script it worked. No form before D108
carried its choice on a button, so none was hit. Status: fixed; the values are read
first. Also found then: the demo's classmates were meant to give kudos only to others'
posts, but the check compared a handle with a plan's token and never matched; it now
compares tokens.

**92. The science page's chart labels were 8.4px on a phone.** Found on 2026-11-04 while
building the code page (D109), by measuring each SVG label's drawn size in Chromium at
the iPhone 13's width: a chart's text is sized in the chart's own units and scales with
it, so the 9-unit labels of D89's charts (90 %, today, 60 days) came out at 8.4px, under
the 12px floor of D106 (AUDIT 89), which measured HTML text only. Status: fixed; under
560px the labels are 13 units, about 12px.

**93. The code page's ring around the best choice touched the next box.** Found on
2026-11-04 checking the code page (D109) on the live demo at phone size: the ring drawn
around tonight's cheapest choice was 6 units wider than its box on each side, and the
boxes stand 5 apart, so its edge ran over the neighbouring choice's. Status: fixed; the
ring follows the box's own sides and runs down around its futures.

**94. The technical pages' glass made their figures hard to follow.** Reported by the owner
on 2026-11-04, of the code page (D109 to D111): "the liquid glass makes it hard to follow on
such technical pages". The see-through panes of D73, right for Today's few large things, put
the sky's colours behind every line, dot and number of a chart that has to be read closely.
Status: fixed with D112; the code page and the science page keep the sky, their type and
colours, and set their figures on solid panels, whatever the plan's glass setting.

**95. How it works' pinned chapters set their words far from their picture.** Reported by the
owner on 2026-11-05 from the live demo, with a picture of chapter 2: "formatting is weird". The
pinned stage of D112 is as tall as the screen and centres what it holds, and How it works (D116)
kept each chapter's heading and lines above the track, as the code page does with longer
figures: at 1280px the heading stood at the top of the screen, the glasses near the middle, and
the step alone at the right. Status: fixed with D117; the words are in the stage, beside the
picture, the step under them (`tests/test_garden.py` holds the page's structure).

**96. The explaining pages left most of a laptop's screen empty while scrolling.** Reported by the
owner on 2026-11-05: "when u scroll on the laptop everything is far from eachother". Measured with
`benchmarks/scroll_flow.mjs` at 1440 × 900: 38 % to 46 % of each screen empty on average, and at a
third to over half of the positions more than half of it; a pinned scene (D112) showed a small
figure centred in a window-tall stage, its words already scrolled away. Status: fixed with D118;
on a laptop each pinned scene is a story in two columns (10 % to 13 % empty, no position more than
half empty; `tests/test_flow.py` holds the structure).

**97. D118's measure counted faded text as filling the screen.** Reported by the owner on
2026-11-05, of the pages D118 had changed: "the text is sparse and there is too much void".
Looking at the screens again showed why the measure had missed it. `benchmarks/scroll_flow.mjs`
marked a row of the window filled when any visible element covered it. Steps faded to 42 % and
spaced a quarter of a window apart therefore scored as content, while a screen showed 51 to 184
readable words. Status: fixed with D120. The benchmark now also reports the share of the window's
area that content covers (text by its lines) and the words readable on a screen (opacity 60 % or
more). D120's layout shows 22 % to 51 % more words per screen at 1440 × 900.

**98. How it works' game made cramming look best.** Reported by the owner, of the laptop proposals
made after D120, whose game scored as D116's did: "one can easily say that cramming works best".
D116's week scored a plan only on the weakest topic on exam day, and counted every revision as a
success. A revision the night before then always won: it scores well the next morning, and nothing
measured the days a topic spent forgotten before, a revision that fails after a long gap, or what
is left a month on. Status: fixed with D121. The game gave way to a month the student plans, scored
three ways against the app's (exam day, the days below 90 % before it, a month later), each
revision working only as often as its course is still remembered; a chapter says that cramming
wins the next day and what it costs (`tests/test_garden.py` holds the numbers).

**99. Cards from a real lecture PDF were mostly titles and broken sentences.** Reported by the
owner on 2026-11-16, after uploading a lecture's notes (D134) on the demo, which has no AI key:
51 cards, among them the course name with the lecture's title as its answer, sentences split at a
colon ("Until now every group arrived ready-made" / "Zn, U(n), Sn, Dn. This week…"), and
"Definition 1.1" with the definition's name as its answer. Three causes: the rules read a line at
a time and a PDF breaks lines mid-sentence; any short phrase before a colon counted as a term; a
numbered definition or theorem was split at its number. pypdf also runs words together where a
LaTeX PDF places them by position ("webuild"), which the rules cannot see. Status: fixed with
D138. The rules join a PDF's broken lines, refuse phrases with a verb or a pronoun and titles
as terms, and read a numbered definition or theorem with its name as a card of its statement
(`tests/test_cards_by_ai.py`). With the student's yes to AI, Claude writes the cards and checks
each against the notes, repairing run-together words. Run-together words stay in the rules'
cards.


**100. On a phone, the calendar showed one hour, a card overlapped itself, and Today was cut
short.** Reported by the owner on 2026-11-18, with screenshots from an iPhone, after D140 went
live: "in th caldera view it's impossible to see the calendar". Three causes. The calendar's tip
(D135), once opened, pushed the grid down inside a page of fixed height, and on Safari its line,
laid out as a flex `<summary>`, took the wrong height, so the opened tip's text ran under it.
Community's link to the study map (D133) was a link styled as a card with no display set: drawn
inline, its padding and background wrapped around its two lines and over each other (it showed in
Chromium too). Today, since D140 a page of widgets without a calendar, still scrolled inside a box
of the old plan screen's fixed height, which ended in a hard edge at the floating tab bar. How
found: the owner's screenshots, then the same pages in Chromium at 393 × 720 and a search of every
page for card links drawn inline (only that one). Status: fixed. The tip's research opens over
the grid, which keeps its height, and its line sits in a box of its own inside the summary; the
map's card is a block; Today scrolls with the page (`tests/test_phone.py`). Checked in Chromium
only: Safari's layout of the summary was read from the owner's screenshot, not run.


**101. On a phone, the Explain form's Post button lay over its fields, and its course started
empty.** Reported by the owner on 2026-11-18, with a screenshot from an iPhone in Italian. The
share forms ended in the sticky bar every long form has, which since AUDIT item 70 has no band
behind its button over the sky: on a short form, with a phone's keyboard up, the button sat on the
fields being typed in. The course was a text box with suggestions (a `datalist`) that started
empty, so sharing began with typing the course's name. How
found: the owner's screenshot, then the form in Chromium at 393 × 720. Status: fixed with D141.
The share forms keep their button where they end, and the course is a row of chips with the one
being studied already picked (`tests/test_peer_checks.py`). The longer forms (the diary, Settings)
keep the sticky bar.


**102. On a phone, the explaining pages left blank screens, cut a formula off and printed two
labels over each other.** Reported by the owner on 2026-11-18, with screenshots from an iPhone
(Safari 26, in Italian). Five causes:
- A pinned scene (D112) holds its stage in view while a track three windows tall goes by. On a
  phone the stage was shorter than the window and was centred, so a quarter of the screen stood
  blank above and below it.
- The value-iteration formula kept to one line and scrolled sideways inside its box, which looked
  cut off.
- The two curves' labels on "A topic is two numbers" sat at their curves' ends, 13 units apart, and
  moved as they faded in, so they overlapped.
- The answer chapter's question card, tilted in 3D, was drawn past its panel's left edge.
- Its two plants were labelled "7 days" with nothing saying what that was, because a phone hides the
  line under each label.

How found: the owner's screenshots, then the pages in Chromium at 393 × 760, the blank share
measured at every 190px. Status: fixed with D142. The scenes don't pin below 861px, the
labels are kept a line apart, the formulas break between terms, the card stands flat, and the
labels read "lasts 7 days" (`tests/test_how.py`, `tests/test_garden.py`). Measured by
`benchmarks/scroll_flow.mjs`: How it works is 10.7 screens on a phone instead of 23.6. Checked in
Chromium only.


**103. A page-to-page transition the browser gave up was reported as the app's error.** Found
while checking D141 on the live demo: following a link while a cross-document view transition
(D30) ran made Chromium reject the transition's promises ("Transition was aborted because of
invalid state"). Nothing waits on them, so `errors.js` sent each to the owner's error log as an
unhandled rejection. How found: the live check's page errors, in Chromium at phone size. Status:
fixed with D143. `errors.js` lets an `InvalidStateError` or `AbortError` about a transition pass
unreported (`tests/test_inbox.py`); other rejections are reported as before.

**104. How the code works was 7px wider than a phone.** Found while checking D146 at 390 × 844:
the search's disc (D112), tilted in 3D as the scene runs, reaches past the screen's right edge,
so the page scrolled sideways a little and a phone's browser zoomed the page out to fit it. The
live demo had it too, before D146. How found: a script listing every element past the window's
edge, in Chromium at phone size. Status: fixed with D146. The disc's frame clips what passes its
sides (`.code-disc-wrap { overflow-x: clip }`), which keeps the tilt and draws nothing outside the
card.

**105. A deadline's name with "&" in it arrived as "&amp;".** Found while reading Moodle's
source for D148: the calendar export writes each event's name through `format_string`, which
escapes a bare "&" as "&amp;" and "<" ">" as entities (`lib/classes/formatting.php`, 4.5
branch). `calendar_io.find_assignments` took the name as written, so "Q&A sheet is due" became a
task named "Q&amp;A sheet"; the course's short name is escaped the same way. How found: reading
the source, not a report. Status: fixed with D148. The name and the course are unescaped once
before they are read (`tests/test_deadlines.py`).

**106. Today's day list drew a class under way as a line over the next one.** Reported by the
owner on 2026-11-19 with a screenshot: at 09:30 the 09:00 class was printed over the 10:45 one,
under two red lines. An item's state became its class (`day-{{ state }}`), so an item under way
was `day-now`, the class of the now line itself: no height, a red border and a dot, its text
spilling over the next item. How found: the owner's screenshot, then the same page in Chromium
during a session. Status: fixed with D149. A state is `at-past`, `at-now` or `at-later`, and the
time of what is under way is red (`tests/test_today_home.py`).

**107. A week in parts said "(1 of 2)" in English on a French page.** Reported by the owner on
2026-11-19 with a screenshot of Today: "semaine du 16 nov. (1 of 2)". `topic_words` translated a
topic's week but not the part a week with many lectures is split into (D50). How found: the
owner's screenshot. Status: fixed with D149: "(1 sur 2)", "(1 di 2)" (`tests/test_i18n.py`).

**108. Some French said "vous" where the app says "tu".** Reported by the owner on 2026-11-19 with
a screenshot of the calendar's tip, "Faites glisser une séance… votre plan", under the tour's
"Fais glisser une séance". Thirty-one strings, from the program import (D90), the tips in
context (D135) and the tips page (D91), spoke to one student as "vous". How found: the owner's
screenshot, then a search of `cps/locales/fr.py`. Status: fixed with D149, every one in "tu";
"vous" stays where the English speaks to two or more ("you both"), and a test keeps it so
(`tests/test_i18n.py`).

**109. A list of countries showed only the highlighted one.** Reported by the owner on 2026-11-19
with a screenshot of the avatar's "Another country" list, in dark mode: a white list with only
"Armenia" readable. The system draws a select's list; it stayed light while each option kept the
page's white text. How found: the owner's screenshot (a laptop's Chrome, likely Windows). Status:
fixed with D149: options carry the page's own background and text (`select option`). Checked in
Chromium on Linux only, where the list follows the dark scheme anyway: not tried on Windows.

**110. Three cards had no room inside or between them.** Reported by the owner on 2026-11-19 with
screenshots ("some pads don't separate well"): on Today, the week's two chips sat on their
widget's border, because the sky's rule for the week strip (a row of chips with no padding,
made for the old Today) outranked the widget's card; on the first run, the year's choices were
boxed by the glass every fieldset gets, with nothing padded; on Community, the empty feed touched
the map's card, its first card being the feed's child and not the map card's sibling. How found:
the owner's screenshots, then the pages in Chromium. Status: fixed with D149
(`tests/test_layout_pass.py`).

**111. Cards from a LaTeX PDF ran words into the mathematics and flattened it.** Reported by the
owner on 2026-11-19 with screenshots of two cards made on the demo: "In dimensionn", "a
functionf : I→R of classC1", "f'(c)/= 0", "R n", "(f| U )−1", and a theorem cut at "for ev".
"Like what is this, come on." AUDIT 99 had named the run-together words and left them to the
model. How found: the owner's screenshots, then a page made with pdfTeX 1.40.25 like their
notes, which reproduces every one with pypdf 6.21.4 (`tests/data/latex-notes.tex`). pypdf joins
a word to the mathematics after it when the font changes, flattens what TeX raises or lowers,
writes TeX's slash for "not" apart from its sign, and reads TeX's big sum as "P" (its font has
no Unicode names). The card rules then took "n = 1" as a term and its definition, and cut a
long statement at a fixed length. Status: fixed with D151 (`tests/test_maths_cards.py`).

**112. Setting up promised a step about busy times that did not come.** While setting up, the busy
times' line said "Training, a job, a commute: nothing is planned then. The next step asks about
them"; since D98 the next step is the week with its plan, and the questions about the week come
on Today from the second day. How found: the owner's screenshots of setting up (2026-11-19), read
against the flow. Status: fixed with D154: setting up asks about busy times itself, in its
sentence, and the line is gone (`tests/test_setup_sentence.py`).

**113. A study's number ran out of its tile on a phone.** Reported by the owner on 2026-11-19
with screenshots of the tips on their phone: "128 experiments" and "317 experiments" ran out of
the picture's tile into the tip's title. How found: the owner's screenshots, then the page in
Chromium at phone size: D160's tile was 68px wide there, and the number's unit, bold and not
allowed to break, was wider. D160 had been checked at phone size on a topic whose captions fit.
Status: fixed with D164: the number has its own band under the tip's cover, as wide as the
cover at most and wrapped if it must (`tests/test_tip_pictures.py`).

**114. The tips' covers were drawn carelessly: a sun with six beams.** Reported by the owner on
2026-11-20 with screenshots of nine covers on their phone: "these drawing could be done better",
then "bro just pay attention when you make these drawings it's not that hard to draw a sun with
all its beams am i wrong?". The caffeine cover's sun had six beams, two diagonals missing; the
covers were outlines in white ink on dark, one colour, objects flat and some hard to read (a
balance, a bulb). How found: the owner's screenshots, then each cover drawn at three times its
size in light and dark: D164 had checked the covers at their size on the page, where a missing
beam is easy to miss, and no test looked at a sun. Status: fixed with D168: every cover drawn
again in filled colours, each sun by one function that draws all eight beams, and a test that
every sun has them (`tests/test_tip_pictures.py`).

**115. A LaTeX fraction was flattened, its limit lost, and a map's colon made a card.**
Reported by the owner on 2026-11-20 with a screenshot of a card made from their notes: "Recall
that a functionf" on its front, "(a,b)→Ris differentiable atc∈(a,b)if lim x→c f(x)–f(c) x–c
exists" on its back ("we still have not fixed the latex rendering in the flashcards?"). How
found: the same sentence set by pdfTeX, LuaTeX and dvipdfmx in four document classes, read as
the demo reads a PDF of notes: D151 read pypdf's pieces, which run several drawing operations
together when they share a font (a limit's "c" and the "f" opening a fraction's numerator came
as one piece), and had no rule for a fraction, so its numerator and denominator were set as
scripts inline and on separate lines when displayed; the card rule then took "Recall that a
function f" before the map's colon as a term. The run-together words of the owner's card were
not reproduced by any of the four: their PDF was made some other way, and is not in the
repository. Status: fixed with D166 for what was reproduced (`tests/test_maths_fractions.py`);
the run-together words remain to check on the owner's file.


**116. A new student never had Spark's tour.** Reported by the owner on 2026-11-20, after
making a plan with an account and their own timetable: "i received no tutorial upon
initialising with my own account and inputting my own calendar". How found: reading
`tour_for` against the first run (D107). While a first run lasted, no page showed a tour, Today's
line from Spark standing in for it; a first run lasts until the first session is done and the
question about reminders answered; its end then marked Today's tour as seen; and a section opened
meanwhile was recorded as visited (`section_hint`), so its tour was spent unseen. A test asserted
the first of these (`test_a_first_run_has_no_tour_and_settings_bring_it_back_after`), so the
tests kept the defect. Status: fixed with D170: tours wait for the first run to reach Today, then
show; a section opened before that is not recorded (`tests/test_first_run.py`,
`tests/test_tour.py`). A plan whose tours were spent this way gets them back from Settings,
Appearance, Spark's tour: Show it again.

**117. A French plan listed every course short of its target twice, in a list.** Reported by the
owner on 2026-11-20 with a screenshot of Today: "what is this very ugly list?", a notice per course
("Analysis 3 : 1 sujets sur 11 sont prévus en dessous de 90 %…", "3 créneau(x) d'entraînement
n'ont pas tenu…"). How found: reading `today_view`'s filter against the French catalogue. A plan's
warnings are written in its language when it is made (D10); the filter kept off Today those of a
course whose exam line already says it is short, by the course's name and ": ", and French writes
" : ", so in French none was kept off. The sentences had no plural ("1 sujets") and wrote "(x)"
and "(s)" for one. Status: fixed with D171: the filter knows both colons, the sentences have a
singular and a plural (`_n`), and what remains is one card, its lines folded under it
(`tests/test_today_one.py`). Warnings already written keep their old words until the plan is made
again, which happens at the next change or the background refresh.

**118. The focus page's length line sat under the week's garden.** Found on the live demo on
2026-11-21, right after D178 was merged, at phone size: "Your length: 1 h 30" was half hidden by the
garden's card. How found: a screenshot of a session started on the demo. `.focus-goal` keeps a
negative top margin from before D178, which D178 undid only after the stem; the garden, added later
in the same change, came between them. Status: fixed: the margin is undone after either card
(`tests/test_focus_rhythm.py` checks the rule).

**119. The focus clock ran ahead of the stem by the time away.** Reported by the owner on
2026-11-21 with a screenshot: the clock read 0:32:46 and the stem said its flower at 25 minutes was
a minute away; the meta line said "left the app 3 times (8 min)". How found: the screenshot's
numbers. The clock showed the time since the start (less the rhythm's pauses), while the stem, the
rewards and the diary count the minutes on the page, the time away taken off (D17, D67). Status:
fixed with D179: the clock shows the minutes on the page, stops while the page is hidden and keeps
the server's rule on return (`tests/test_focus_vine.py`).

**120. Sessions started in one tap had no 25 + 5 rhythm.** Found in the same screenshot: no round in
the meta line. D178's rhythm is "on unless turned off" on the focus page's switch, but Today's next
step, the first day's card, Join, a session's card and the make-up session post to the same start
without the switch, which read as off. Status: fixed with D179: those starts keep the student's last
choice, on to start, and the focus page's switch is remembered (`tests/test_focus_vine.py`).

**121. On an iPhone the line of classmates drew its chevron on the left.** Seen in the same
screenshots: a "›" at the left edge of the line and none at its right. How found: the screenshots;
Chromium draws it on the right, and there is no Safari here to reproduce it. The chevron was the
summary's `::after`, and the list's own marker and `::before` rules were overridden only by
specificity. Status: changed with D179, not verified on Safari: the chevron is an element of the
page, the summary a plain block with its marker and pseudo-elements turned off, the pill inside it.

**122. A first-year program read with gaps.** Found on 2026-11-21 by reading the owner's
first-year syllabus PDF (six courses, not in the repository) through the semester import. What it
missed: rows "Continuation of last course" kept as topics "of last course"; the programming
course's hours read as 168 (the total and its split in brackets added up), not 84; the probability
course's chapters cut at the PDF's line breaks, two description lines as topics for one chapter
and none for another; the weights "(20% of the final grade)" and "Presentation: 20%." not read;
in the economics course, each session's objective column in its title, "Mid-term Exam" not an
assessment, and a wrapped "Final" / "Exam" cell read as a heading that cut off the final exam's
row and hid the weights; words split at their hyphen ("matrix -vector"). Status: fixed with
D180, each by a rule for any program of the shape (`tests/test_program_shapes.py`, the Spanish
case in `tests/test_generality.py`).


**123. Before the launch: a setting with no place on the server, and a privacy page behind the
app.** Found on 2026-11-22, checking the pilot's package before its launch (D181). The app reads
`CPS_SEAL_KEY` (D175), the key that seals students' Moodle links, but `deploy/hetzner/env.example`
and `docs/HETZNER.md` never named it, so the server would keep the key in the database it is meant
to be apart from; set later, it would make every link sealed until then unreadable. The privacy
page, last changed with the study map (D133), named nothing the app came to keep after it: the
avatar and its flag, On your mind and a task's steps, a focus session's aim, points and vouches,
cheers, a course's materials, the Moodle links and the sign-in question asked of a Moodle, a
premium code, the AI ledger of calls per plan; and it said the coach is sent the questions, not
the plan's facts it is told since D176. How found: by comparing the names the code reads with the
server's files, and each decision since D133 with the page's list. Status: fixed with D181: the
setting is in env.example and made by `deploy/hetzner/new-env.sh`, a test fails when the app reads
a setting the server has no place or reason for (`tests/test_deploy.py`); the privacy page names
each of them in the three languages (`tests/test_web.py`). The wording is the owner's to approve
before students see it (checkpoint C2).

**124. A program's "Economics I" was not offered to the timetable's "Economics 1".** Found on
2026-11-23 by walking the owner's first-year timetable (an ADE export, not in the repository)
through the app with their first-year syllabus imported on it: five of the six courses were offered
to their timetable course, Economics to none ("Do not add"). Names are matched by the words they
share, and "I" and "1" are two words. The class link (D104) matches by the same rule. Status: fixed:
a Roman numeral from I to X as a name's last word is read as its figure; elsewhere "i" stays a word
(`service._stems`; the Spanish, Italian, French and German cases in `tests/test_generality.py`).

**125. Study planned into an exam's hour.** Found on 2026-11-23 by walking the owner's first-year
timetable through the app: on 28 January, Economics from 08:00 to 08:45 before Probability's exam at
09:00, and another session at 10:30, the minute that exam ended; on 25 and 26 January a first
review ending 15 minutes before its course's exam. An exam was busy for its own length only, and an
exam typed by hand not at all. Status: fixed with D183: the hour before an exam and the half hour
after it are busy when the day is cut into blocks, and a typed exam is kept free over two hours and
its margins (`tests/test_exam_days.py`).

**126. The badge shelf's test matched another line.** Found on 2026-11-23 when D183 changed a plan's
topics on track: `test_the_progress_page_shows_the_badge_shelf` asserted "0 of 12" on Progress, the
shelf's count when it was written. The focus badges (D67) made it 17, and the test kept passing on
"Deep Learning 1 … 10 of 12 topics on track". Status: fixed: the test reads the shelf's own count,
`len(service.BADGES)`, in the shelf.

**127. The workload check counted lectures before the plan.** Found on 2026-11-23 by walking the
owner's first-year timetable through a plan begun in late November: five of seven courses read
"fewer hours than the credits suggest". `course_workload`'s docstring said it counted the lectures
"from the plan's first day"; it counted every lecture of the timetable, from half a year before,
against the whole course's credits, while the plan's study began on its first day: the study done
before the plan counted as none. Status: fixed with D186: a plan begun a week or more into a course
counts its lectures from the plan's first day against the credits' share of the course still ahead
(`tests/test_courses.py`); a plan begun before or in the course's first week is unchanged.


**128. The front page's points card was crooked, and its badges grew at different sizes.** Found on
2026-11-24 by the owner, on a phone: D188's "+20 Vouched for by a classmate" set the number beside a
label that wrapped, so the two cards' numbers sat at different heights; and the badges arrived by
scaling from 70 %, so a row seen half way was a row of different sizes. Status: fixed with D190: a
card's number sits above its words, and the crests and cards only fade in, never scale.

**129. Spark's tour still said classes wear their courses' colours.** Found on 2026-11-25 in the
browser check of D194: D192 made the calendar calm (classes grey, sessions in the accent, tests red),
and the calendar's first tour step still read "Classes in their courses' colours, and the sessions I
planned around them." Status: fixed with D194: "Your classes in grey, the sessions I planned around
them in colour, tests in red", in French and Italian too.

**130. A card showed most LaTeX as typed.** Found on 2026-11-25 when the owner asked for the LaTeX on
flashcards to be reviewed: a card drew only `^{…}`, `_{…}` and `\frac{…}{…}` (D151, D166). `$…$`,
Greek letters, `\le`, `\sqrt{…}`, `\mathbb{R}`, `\lim` and `x^2` without braces stayed as typed.
Status: fixed with D197 (`tests/test_maths_cards.py`).

**131. The cards' second call undid their LaTeX.** Found on 2026-11-25 by CI on D199: the test of the
writing prompt still asked for "never LaTeX", and reading why showed the check (D138) still asked the
model for "mathematics in plain text with Unicode symbols". A card it fixed would come back without
its `$…$`, drawn as plain text beside cards typeset as MathML. Status: fixed: the check asks for each
formula in LaTeX between $ signs, as the writing does (`tests/test_cards_by_ai.py`).

**132. The to-do page's count stayed as it was.** Found on 2026-11-25 on the live demo, after PR #106:
a line added with the script on showed in the list while the title still read "0 to do". The forms
put back only the list (`#todo`); the count sits in the page's title, above it. Status: fixed: a
form's `data-region` may name several parts with commas (`ui.js`), and the to-do page's forms put
back the list and the count together (`tests/test_todo.py`; checked in Chromium: 0, 1, 0 as a line
is added and ticked off).

**133. The front page's switches were not seen.** Found on 2026-11-25 by the owner, on a wide screen:
"i still cant choose language and theme here". D193's language menu and light or dark switch sat at
the far end of the top bar as a globe with two letters and a bare sun, with nothing to say they could
be tapped; the owner's screenshot also showed the page from before the deploy, cached. Status: fixed:
each is an outlined pill and, from 640px, says its name ("Français", "Clair"); a phone keeps the code
and the icon (`tests/test_landing.py`; checked in Chromium at 2000, 1280 and 390px, light and dark).

**134. The front page's scenes hid the parts meant to start empty.** Found on 2026-11-25 while
drawing D204's scene of a study group's list: its boxes were meant to start empty and be ticked, but
stayed invisible until ticked. The rule that sets a scene's parts back (`.ls-armed [data-at]…`) was
heavier than each part's own start, so D203's empty days of the streak, the dimmed three steps and
the notes' unmarked words started invisible too. Status: fixed: the rule's conditions sit inside
`:where()`, so a part's own start wins (checked in Chromium, each scene at 1.5 s into its play).

**135. A phone's Today was wider than the screen in Italian.** Found on 2026-11-25 while taking the front
page's phone pictures again, taller (D205): the four answers to a self-test ("Niente", "Una parte",
"La maggior parte", "Tutto") stood in four columns that could not shrink below their words, so the row
ran past the screen; the page grew wider than the phone and its tab bar fell partly below the bottom
edge (the pictures before showed it cut too). Status: fixed: the columns may shrink, and on a screen
under 520px the answers sit two by two (checked in Chromium at 390 × 844, in Italian and English).

**136. A hairstyle's front was drawn with a broken path.** Found on 2026-11-25 while checking D206's
avatar page in Chromium, which logged "Expected number" for the wolf cut's front (`_avatar.html`): its
last curve had one point of three, so every page drawing the maker logged an error and the browser drew
the path only up to the curve before. Status: fixed: the dangling point is gone and the path closes
where the browser closed it, so it looks the same (checked in Chromium: no error on the avatar page).

**137. The focus page full screen spilled above the top.** Found on 2026-11-26 by the owner, from a
laptop full screen: the course's name and the top of the dial were cut off. The page was centred in a
box as tall as the window; when the page was taller than the window, the centring pushed its top above
the window, where no scroll reaches. Reproduced in Chromium at 1600 × 1000: the course's name was 123 px
above the window. Status: fixed: the centring is "safe" and the full screen scrolls, the dial at most 60 %
of the window's height (`tests/test_focus_sound.py`; checked in Chromium at 1600 × 1000 and 1280 × 720,
the name 32 px from the top).


**138. A learning platform's link that was not a calendar said nothing of what to copy.** Found on
2026-11-26 by the owner, on the deadlines' settings in French: "the link does not lead to a calendar
(.ics)", the one sentence for every case. Moodle's Export calendar page shows the calendar's link in a box
below its button (calendar/export.php, Moodle 4.5), while the address bar keeps the page's own address:
copying the bar is the likely slip, and a course's or the dashboard's address another. Status: fixed: a
Moodle page's address is told apart before anything is fetched, in Moodle's own words in the student's
language (checked against Moodle 4.5's French, Italian and Spanish packs), with their Moodle's export page;
a link that ends on a sign-in page, or answers Moodle's own "Invalid authentication" or "no export", says so;
the settings' hint names the box below the button (`tests/test_calendar_link_help.py`).

**139. D208's way to the Moodle key was wrong for Moodle 4.3 and later.** Found on 2026-11-26 by the
owner, on their university's Security keys page ("where are the keys?"): the page lists keys by name only.
D208 told students to copy the key from its row, as Moodle showed it before 4.3. Read in Moodle 4.5's source
(user/managetoken.php, core_external\util::generate_token): a key is shown once, at the top of the page,
just after Reset makes a new one, and resetting the mobile service's key signs the phone's Moodle app out.
Status: fixed: the key's steps, the guide's step, its picture and its answer say Reset, then copy the key
shown at the top, in Moodle's words in the student's language (French "Clefs de sécurité", Italian "Chiave
di sicurezza", from its 4.5 packs), and warn that the phone's app signs out. Before it was pushed, a
browser check with D211 found the page's word for "Security keys" drawn as "<built-in method keys of dict
object>": in Jinja, `kw.keys` is the dictionary's method, not its "keys" entry. Fixed with `kw["keys"]`;
`tests/test_moodle_fast.py` checks the guide, Connections and a course's page in three languages.

**140. A course's lectures numbered by chapter were planned in its first week.** Found on 2026-11-26 by
the owner, on their own Moodle: an algebra course's "Lecture 1 Properties of integers" to "Lecture 4
Cyclic groups" were all in week 1 of its study plan and "td 05-students" in week 2; weeks 3 to 14 had
nothing. D174 read a lecture's number as the timetable's class of that number, right for a course that
numbers its classes (the owner's own pages then) and wrong for one that numbers chapters, four classes
a week making four "lectures" one week. Status: fixed by D213: a file whose name gives no day nor week
goes in the week its teacher put it on Moodle, when the course's files went up over its weeks; else a
lecture's number is a class only when the numbers keep up with the classes held (at least half of them),
else an order spread over the weeks. `tests/test_moodle_backbone.py` reproduces the owner's course.

**141. Courses read one after the other looked stuck at "0 files read", side by side with their names.**
Found on 2026-11-26 by the owner, on the guide after "Plan all my courses": three courses at 0, each name
squeezed beside its meter. D211 read the courses one after the other, so the second and third waited at
0 with nothing saying so, and the guide's row laid the name and the meter side by side. Status: fixed by
D213: a course waiting its turn says "Waiting for the courses before it" until its reading starts (and is
called stopped only after 45 minutes); a reading that starts says so at once; the row puts the name above
its meter; the background reading keeps the student's language.

**142. The weeks a part goes on over said nothing on their sessions.** Found on 2026-11-27 by tracing the
pipeline for the owner, on a Moodle written from their screenshots: of the next seven sessions of the algebra
course, five reviewed a week with no file of its own, which the course's page showed as "Lecture 4
(continued)" and the sessions showed as nothing. D212 and D213 kept a part on its own week only. Status:
fixed by D214: the part is saved with the last week it goes on to, and those weeks' sessions say what and
how. `tests/test_moodle_units.py`.

**143. A course whose notes sit in text areas was "nothing", and the student was asked if enrolled.** Found
on 2026-11-27 by the owner: «Moodle n'a rien donné pour ce cours : est-ce le bon cours, et y es-tu inscrit ?»,
on a page with one button back. D208 read files, folders, pages and links, and dropped text areas
(Moodle's "label") and sections' descriptions, where many teachers link their PDFs; with nothing left, it
asked about enrolment. Status: fixed by D214: the files linked in text areas and descriptions are read, and a
course with nothing to read says what Moodle sent, on the course, with the ways out. The owner's own course
was not seen; its cause is for them to tell from the new message.

**144. A course planned from Moodle never saw its new files.** Found on 2026-11-27 by tracing the pipeline: a
teacher who uploads the slides each Friday reached the plan only when the student tapped "Read it again".
Status: fixed by D214: Moodle is looked at again once a day, when the student opens Today or Courses, and a
course whose files changed is planned again.

**145. "Plan all my courses" answered with a 502 on the demo's free host.** Found on 2026-11-27 by the owner,
on the public demo with their own Moodle. The request called Moodle once per course before answering, and the
reading that followed ran six downloads at once in a thread per tap, beside the daily look (D214), on an
instance of 512 MB and a tenth of a core. Not reproduced here: with the made-up Moodle the request takes 0.2 s;
the host's logs, which say whether memory or time stopped it, are the owner's. Status: fixed by D215 as far as
can be without them: the page waits for no call to Moodle, and one reader per process reads one course at a
time, three files at once. `tests/test_moodle_units.py` checks that the tap answers while Moodle has not.

**146. "Open «Security keys»" did not take the student there.** Found on 2026-11-27 by the owner: "when
clicking on "take me to security keys" it does not take you there". The page built the link by adding
`/user/managetoken.php` to whatever was typed: a dashboard's address (`…/my/`) gave `…/my/user/managetoken.php`,
a page no Moodle has, and an address with a query (`…/calendar/view.php?view=month`) gave no link at all. The
server did the same with the address kept: `…/user/preferences.php` was read as two folders the Moodle was
under. Which address the owner typed was not seen; a Moodle that signs in through the university's own page
can also open its home page after signing in, whatever the link. Status: fixed by D216: the site is read from
any of its pages' addresses, cut at Moodle's own folders, and asked of the Moodle itself (its `wwwroot`, how it
signs in), which the line under the field says, with "tap the link again" for a single sign-on; a site kept
before is read again the same way. `tests/test_moodle_first_run.py`.

**147. The demo read Moodle inside the request, though D215 queued it.** Found on 2026-11-27 while adding
D216: D215's queue ran only when `config.background` was on, and `cps demo` turns it off (its feeds are not
refreshed in a thread), so on the public demo, where the owner met AUDIT 145, every course was still read
before the page answered. Status: fixed by D216: `Config.moodle_inline` decides it, following `background`
unless set, and the demo sets it off. `tests/test_moodle_first_run.py` checks that a key saved there answers
while Moodle has not.

**148. Connections still said a single sign-on Moodle could not be read without the university.** Found on
2026-12-02 by the owner, reading `_access_view` (D175). For a Moodle that signs in through the university's page
(`typeoflogin` 2 or 3) the line said Moodle "gives its key to its own app only", so the app read only the course
pages saved and "reading it by itself needs your university's agreement"; for one with its own form, that
reading it "would need your password". Both were true at D175 and stopped being so at D208 and D211: the student's
own key, copied from Moodle's Security keys page, reads their courses either way (with single sign-on its row
appears once the Moodle app was used, as the key's form says), and D216 says to tap the link again when Moodle
opens its home page after signing in. Status: fixed: both lines now say the key from «Security keys», in Moodle's
words in the student's language, lets the app read the courses, the single sign-on's with when its row appears;
a Moodle closed to apps keeps its line, since no key reads it. `tests/test_connections.py`.

**149. A topic's week was named in English in every language.** Found on 2026-12-07 while adding D221: the
record of the topic that holds longest read "week of 26 Oct" on a French page. A topic's name is an identifier
kept in English ("Algebra 3 · week of 26 Oct", so a report survives a change of language) and `topic_words`
says it in the student's; the memory map's tiles (D82) and the memory ranks' weeks (D217) used
`_topic_label`, which cut the course off but did not translate. Status: fixed: both, and the record, go through
`topic_words`. `tests/test_records.py` checks them in French.

**150. The share cards' template would not have been installed.** Found on 2026-12-07 by the full suite after D221:
`tests/test_install.py` checks that every file the pages use is named by `package-data`, and D221's
`templates/showcard.svg` was not (only `templates/*.html` was). An editable install, as in the tests, has every
file, so the cards worked here; a normal install, as the host makes, would have answered "Show off"'s images with
an error. Status: fixed before release: `pyproject.toml` ships `templates/*.svg`.

**151. Appearance's themes and accents were never in Spanish.** Found on 2026-12-07 while adding D222's themes:
`palette_view` translates each theme's name and line and each accent's name where Appearance shows them, but
`tests/test_i18n.py` lists only the sentences it can find in `_()` calls and a list of tables; D156's tables were
not on it, so when D201 brought Spanish the 23 names and lines were missed, and a Spanish page said "Paper",
"Night sky", "Teal". Status: fixed: the Spanish entries are written, and the test now reads the three tables, so
a theme or accent added without its four languages fails.

**152. The share cards' words were outside the translation check.** Found on 2026-12-07 while adding D224:
`tests/test_i18n.py` read the templates ending in `.html` and a list of tables, but D221's card template is
`showcard.svg` and its page's words (`SHOW_WORDS`) sat inside `create_app`, out of the test's reach. D221's words had
all been translated by hand, so nothing was missing; a sentence added there later would have slipped through, as
AUDIT 151's did. Status: fixed: the test reads the SVG templates too, and `SHOW_WORDS` is a module table it lists.

**153. A friend with no point could move up a league.** Found on 2026-12-07 on the public demo after D223: at a
week's start every friend has zero points, and the podium showed three of them, ties broken by name. The rule was
D189's: the top three by rank move up at the week's end, so in a week where nobody studied, three friends would have
moved up for their names. Status: fixed, the owner's rule ("chi ha 0 punti non sale"): `crests.league_move` moves
nobody up without a point, and the podium holds only those who go up, so at a week's start it is empty and says the
first session done takes a step. `tests/test_crests.py`.

**154. "Self-test" was named two ways in Italian and French.** Found on 2026-12-08 while translating D226: the app
says *autotest* in Italian 67 times and *auto-test* in French 72 times, but D218's words on a shared session, D225's
on the study methods and D226's first draft said *autoverifica* (a feminine word, so its adjectives changed with it)
and *autotest* without the hyphen: a student read one thing called two names, sometimes on the same page. The test
checks that every sentence has a translation, not which word it uses. Status: fixed: the sixteen Italian sentences
and twelve French ones say *autotest* and *auto-test*; the one Italian *autoverifiche* left is a tip's "practice
tests", the studies' term, not the app's session.

**155. The benchmark of a new student's first minutes stopped at D216's Moodle step.** Found on 2026-12-08 while
adding D227's pledge: `benchmarks/screen_load.mjs` waited after the courses' page for the class step, but since
D216 a new plan goes to Moodle first, so the walk timed out there and the taps quoted for the first run (9 to Today,
15 to a first session saved) were D188's, before Moodle's step. It is not a Python test, so the suite did not see it.
Status: fixed: the walk skips Moodle's step and the pledge (signing it with its default start opens Focus, not
Today), and was run again on `cps web` and `cps demo`: 11 taps to Today, 17 to a first session saved, no script
error.

**156. The weight of a first visit to Today counted a font Today never fetches.** Found on 2026-12-08 while adding
D228's handwriting: `benchmarks/page_weight.py` follows every font the stylesheet names, the extended subsets aside,
so since D200 it counted Latin Modern Math, 382.5 KB that a browser fetches only for a page that draws MathML;
Chromium's network log of Today shows Plus Jakarta Sans's Latin face alone (and since D228 Caveat's). The benchmark
printed 1180 KB, 591 KB with gzip, 382.5 KB of them the maths font. Status: fixed: the benchmark leaves the maths
font out of Today and says why; with D228 it prints 849 KB, 260 KB with gzip.

**157. The notebook's panes drew a box around the fieldsets meant to have none.** Found on 2026-12-08 while drawing
D229's form for a study method: each step's fields were the colour of their pane, so an empty step showed no field
at all. D222's rules for Spark and Evening set a border, a background and a padding on every fieldset, the bare
ones too (AUDIT 80: a fieldset that groups a few controls inside a card is no pane of its own), and came later in
the stylesheet with a stronger selector than AUDIT 80's reset. Chromium's computed style showed a 1-pixel border
and the pane's background on the share forms' course chips since D222. Status: fixed: the notebook's rules leave
bare fieldsets out, and `tests/test_design.py` checks it; the share forms' chips and the method's steps now sit in
their card, measured in Chromium, light and dark.

**158. The map's page carried the map in its body's sky.** Found on 2026-12-08 in the owner's
screenshot of the map, whose header had no sky of the hour: D226's route passed the map's data to
the page as `sky`, the name `base.html` reads for the page's sky (D76). The body's `data-sky` held
the whole map instead of a part of the day (the body tag ran to 11,212 characters on the demo's
@alex), so the page lost its sky, its garden and its live icon. No test read the body of that page. Status: fixed:
the map is passed as `universe`, and `tests/test_sky_map.py` checks the body's `data-sky` is a part
of the day.


**159. The French e-mails called the app by another name.** Found on 2026-12-09 while preparing e-mail for the
launch (D234): the two e-mails (the link that confirms an address, the one that chooses a new password) said "ton
plan d'études" and were signed "Plan d'études", while every page of the app calls itself "Plan de révision". A
French-speaking student's first e-mail would have named an app they had not signed up to. No test compared the
e-mails' name with the app's. Status: fixed: both e-mails say "plan de révision" and are signed "Plan de révision";
`tests/test_launch_checks.py` checks that no French sentence says "plan d'études".

**160. Italian put "il" before a date said with a vowel.** Found on 2026-12-09 on the demo's shared session page (D233),
"Questa pagina smette di funzionare il 8 gennaio": Italian elides the article before "otto" and "undici", "l'8
gennaio". The Italian sentences (D34, not written by a native speaker) say "il {day}", "del {day}", "dal {day}"
throughout, so any date on the 8th or the 11th, and any number from 80 or 800, read wrong ("Settimana del 11
marzo"). No test filled a sentence with such a number. Status: fixed: `_()` elides "il, al, dal, del, nel, sul"
before such a number once it is filled in Italian ("l'8", "dell'11", "dall'80 %"); `tests/test_i18n.py` checks it,
and that "del 18" and "del 1" stay.

**161. The server's first start stopped the settings script.** Found on 2026-12-09 when the owner ran step 6 of
docs/HETZNER.md on the pilot's server: `new-env.sh` answered "deploy/hetzner/.env exists already" before asking
anything. The cloud config (step 3) copied `env.example` to `.env` for D75's hand-filled settings, and D181's script,
written later, refuses any `.env` so as never to replace keys in use. The two were never run one after the other: the
script's test starts from an empty folder, and the package's run in Docker (D181) wrote its settings by hand. Status:
fixed: the cloud config no longer writes `.env`, and the script writes anew a `.env` with none of its own values in it
yet, keeping the old one as `.env.blank` (Git ignores it); one with a key, an answer or a secret in it still stops the
script. `tests/test_deploy.py` checks both, and that the cloud config writes no `.env`.

**162. The review page did not say why the model refused.** Found on 2026-12-10 on the pilot's server, when the
owner's first test question (D234) answered "claude-haiku-5-5 gave no answer: BadRequestError". The provider kept
only the SDK error's class name, so a request the model cannot take and an account without credit read the same,
and the owner had to run Python inside the container to learn which. The fake provider the tests use never raised a
real SDK error. Status: fixed: `ai.api_said` keeps the error's kind, its status and the API's own sentence (never the
request nor the key), and the review page shows it; `tests/test_launch_checks.py` raises a real `BadRequestError`
through the provider.

**163. The e-mail settings pointed at a port Hetzner blocks.** Found on 2026-12-10 when the owner's test e-mail from
the pilot's server did not arrive. It was set to OVH's mail on port 465, the only port OVH's Zimbra guide gives, as the
owner was told here; Hetzner's users report that new Cloud servers cannot open outgoing connections on ports 25 and
465, a block against spam (Hetzner's own FAQ was not read from here). Neither `docs/HETZNER.md`, `env.example` nor
`new-env.sh` said so; the package's run in Docker (D181) never sent an e-mail. Status: the three say to use 587 with
STARTTLS. On the pilot's server `nc` timed out on smtp.mail.ovh.net's 465 and reached its 587 (2026-12-10);
whether OVH's mail then sends on 587 is for the owner's next test to show.

**164. The e-mails still called the app a study plan.** Found on 2026-12-10 in the owner's first real e-mail from the
pilot's server, sent by "Repetita <ciao@repetita.eu>" with the subject "E-mail test de ton plan de révision". D235
renamed the app where `_("Study plan")` named it and signed the two account e-mails, but the test e-mail and the
account e-mails' own sentences still said "your study plan", which French, Italian and Spanish had translated as
the old name. `tests/test_brand.py` looked at pages, cards and the calendar, not at what an e-mail says. Status:
fixed: the three e-mails name the app from `APP_NAME` ("Test e-mail from Repetita", "your Repetita account") in
every language, and `tests/test_brand.py` checks them.

**165. The review page wrote a cost as "3.9e-05".** Found on 2026-12-10 in the owner's first real answer from the
model on the pilot's server: "(238 tokens in, 30 out, 3.9e-05 US dollars)", Python's own way of printing a small
float, and the month's spending "0.0 … 10.0" with a point in French. The test question also asked the model about
"the study planner", which it named in its answer. The fake provider's cost was never printed by a test. Status:
fixed: the page writes the amounts as the language writes numbers (`0,000039`), the question names Repetita, and
`tests/test_launch_checks.py` checks that no number is printed in that form.

**166. The paddings were still off.** Found on 2026-12-10 by the owner on the live app, then measured here in
Chromium at 390 px on 37 pages: labels laid out as rows (a checkbox or a radio with its words) took the form field
label's 14 px above them, spacing a course's How, Edit Today, Tests, the pledge and Focus's rhythm wide and unevenly; a
post's numbers ran 14 px past its card when its progress word was long; a note's row kept 6 px on its right; and the
garden's vine and bud stuck out of every card's edge in the phone's 16 px gutter. No test measured spacing. Status:
fixed in `style.css`, checked by `tests/test_design.py` and again in Chromium (the page measure found none left but a
table that scrolls by design).

**167. A failed AI call left no trace of why.** Found on 2026-12-10 when the owner's cards from notes fell back to the
rules ("Claude could not write cards this time"): `ai.ask` swallowed the error, so neither the student nor the owner
could tell an empty credit balance from a bad request (AUDIT 162 fixed this for the review page's test only). Status:
fixed: every failed call is written to the owner's error log (source "ai", the feature, the error's kind and the API's
own sentence, never the prompt), counted once per kind; `tests/test_ai.py` checks it.

**168. The notes page made each line wait.** Found on 2026-12-10 by the owner ("the Notion-style notes page is very
slow"). Measured in Chromium with the CPU four times slower and 80 ms added to each request: after Enter the field was
free again only after 206 to 275 ms, once the server had answered, the page had been read again and the swap had
animated. Status: fixed: the field is emptied at once (the words come back if the server refuses), and quiet forms (a
to-do line, a kudos) are put in place without the movement; measured again, the field is free after 52 to 90 ms and the
line in the list after about 200 ms.

**169. The calendar froze at each new week.** Found on 2026-12-10 by the owner ("the app is slow, the calendar too"),
measured in Chromium at 1280 px with the CPU four times slower, on the demo's week: a step to the next week took 1.4 s,
0.75 s of it in one block in which nothing moved. A profile put 0.82 s in working out the page's styles, all of it inside
`fitLabels`: for each block on the grid it changed the label, then read its size, so the browser worked out the whole
page's styles again block by block; a real timetable, with more blocks, paid more for each. The grid also drew a line
every half hour that the stylesheet never showed. Status: fixed: every label is changed first, then everything is read,
then the clamps are written; only the hours' lines are drawn (about 500 fewer elements in a week). Measured again: the
styles take 0.10 s, the longest block at a new week is 0.10 to 0.18 s (it was 0.75) and at a change of view 0.08 to
0.10 s (0.40 to 0.58).

**170. The server took twice what a page needs.** Found on 2026-12-10 while answering the owner's "make the app faster"
(E). A profile of the main pages on the demo's store: a page asked for the plan's report (`PlanReport.from_dict`) twenty
to thirty times, each rebuilding it from its saved form; the course of an event's title (`calendar_io.course_of`) was
worked out 1,700 to 2,200 times a page; Community's group card counted each member's card answers with two queries a
week, each on a connection of its own (298 connections for one page). And each page arrived through a 0.32 s fade.
Status: fixed: the last reports built are kept by the identity of the form they came from (a saved form is never
changed in place, and a report is immutable); `course_of`, a function of its title alone, keeps its answers; a member's
answers are read once and counted by week; the new page fades in over 0.18 s, the bars move over 0.24 s. Measured on
the demo's store, the server's time for Today went from 64 to 38 ms, Progress 62 to 33, Courses 35 to 25, Community 104
to 91. Rejected: trimming the stylesheet (490 KB, 6,000 rules), which a browser reads once in 18 ms at a quarter of a
phone's speed and keeps; fetching a page as a link is touched, which with pages that are never stored would count
visits and use up first-visit tours for pages never opened.

**171. Cards from a course's materials were written from its first 400 characters.** Found on 2026-12-11 from the
owner's screenshot: "Claude could not write cards this time", "Long materials: the first 400 characters are read", for a course
with 41 topics. Two defects. `service.py` set `MATERIALS_MOST` twice: 150,000 characters for what a course's materials
may give the model (D101), then, a few thousand lines later, 400 for the items read from a course's pages (D174); the
second replaced the first when the module loaded, so the model got 400 characters of a course and the check of cards
written from notes (D138) read 400 characters of them. The tests compared with the name, not the number, so they agreed
with the defect. And a course's materials were its topics and its shared notes only, never its own files read from
Moodle (D208): with no notes shared, the model had little to read. Status: fixed: D174's cap is `PAGE_MATERIALS_MOST`;
the materials hold the course's files read from Moodle (a week's, for a week); a test pins the cap's number, another
fails on any module constant assigned twice.

**172. A file's name ran out of its column on a course's card.** Found on 2026-12-11 from the owner's screenshot (Courses,
a course's "What" column). A file chip's name could not shrink (its minimum width was its whole name), so a long name
pushed the column past its edge and over the next one. Status: fixed: the name shrinks to an ellipsis, the column's
track is `minmax(0, 1fr)`; checked on the demo: no column has anything past its edge.

**173. A merge could go live before its own CI had passed.** Found on 2026-12-11 while checking the deploys of two
pull requests merged ten minutes apart: the Deploy run started by CI's success on the first merge (7be3961) put the
second (a396b2a) live, while CI on main was still running on it. `deploy.sh` reset the server to the newest `main`,
whatever commit the CI that started it had passed on. No harm that night (the second merge's tree had passed CI on its
pull request), but a merge whose tests fail on main would have gone live with the one before's success. Status: fixed:
the workflow names the commit CI passed on (`workflow_run.head_sha`), the key's forced command hands it to `deploy.sh`
as `SSH_ORIGINAL_COMMAND`, and the script resets to it when it is a whole commit name of `main`, else to the newest
`main` (by hand). A test runs the script on a throwaway repository and fails on the old one. The first deploy after this
merge still runs the old script, which the server holds until then.

**174. The front page said the app never signs in to Moodle.** Found on 2026-12-11 while checking each claim of a
deck for presenting the app in class against the live site. The caption under the front page's Moodle scene said "The
app never signs in to Moodle; the files open there with your own sign-in", written when nothing reached Moodle (D163).
Since D208 and D216 a student can give their Moodle key, and the server reads their courses and the linked courses'
files with it (the privacy page says so). Status: fixed: the caption says that, with the key the student gives, the app
reads their courses and their files, never asks for their password, and the files open on Moodle with their own
sign-in; in English, French, Italian and Spanish.

**175. On a phone, a swipe over a busy time moved it.** Found on 2026-12-11 from the owner: "the calendar, at least on
the phone, is extremely sensitive: just scrolling with a finger moves things, so a student can make a mistake". A busy
time's box refused to scroll (`touch-action: none`) so that a finger could drag it, and the drag began at the first move:
on a day of long busy times (work, lunch) most swipes started on one. Status: fixed: a finger on a busy time scrolls the
calendar (the script follows the finger and glides on after it, the box keeping the touch so that a held one can still
move), and the box is lifted only once the finger has held it still for 400 ms; a tap still opens it. Checked in Chromium
with touch: a swipe scrolled 348 pixels and left the busy time where it was; held, then moved an hour, it moved.

**176. A session's sheet showed its name a second time, in English.** Found on 2026-12-11 from the owner's screenshot:
"Esercitazione: Ethics & Philosophy of AI, …" and under it "Exam practice: Ethics & Philosophy of AI, …". The calendar
sent a session's title beside its label, for the topic's week; exam practice's title is its id, kept in English so that
a report survives a change of language. Status: fixed: exam practice sends no second title; a test reads the calendar
over the plan's semester and finds none.

**177. Cards from a course's materials read its syllabus by rules.** Found on 2026-12-11 from the owner's screenshots
(Flashcards, a course's materials): the cards offered, ticked, were "Course: Algebra 3", "Number of hours: 84",
"Contact information: <the teacher's e-mail address>", "Lecture: Tuesday, 09h00 - 12h15", the syllabus's rows.
AUDIT 171 put a course's files read from Moodle among its materials, in the text the rules read as well as in the
model's: the rules turn every "Key: value" line into a card, and a syllabus is made of them. Status: fixed: the rules
read the notes only (a course's files go to the model); a line holding an e-mail address is never a card, whatever it
comes from; a file saved twice on Moodle is listed and read once.


**178. A card's first heading sat 40 px under its top edge.** Found on 2026-12-11 from the owner's screenshot of
Settings › Language and appearance ("why is the padding still like this?"), then measured here in Chromium at 390 px on
25 pages: on four parts of Settings (account, phone, appearance, data) the card's first heading kept its section's
26 px above it, inside the card's own 14 px. AUDIT 166's measure looked at rows of choices and edges, not at a card's
top. Status: fixed in `style.css` (a card's first heading has no margin above it), checked again by the same measure in
Chromium, which found it nowhere else.

**179. A partial exam's practice, moved, disappeared.** Found on 2026-12-12 while giving quizzes their preparation
(D253): a session of practice for a partial exam (D61) moved to another time was kept as a pin under its exam's key
("Algebra 3, partial exam of Thu 5 Nov"), but the plan kept a pin of practice only when its course was a course of the
plan, so the session vanished from both places, and its practice was planned again elsewhere. Status: fixed: a pin of
practice is kept under a partial exam's key or a quiz's, as under a course's; a test moves one on the sample semester
and finds it where it was put (it failed before the fix).

**180. Why a course could not be read from Moodle was shown in the language it was read in.** Found on 2026-12-12 from
the owner's screenshot of a course page in Italian: "Moodle a envoyé ce cours avec 1 activité et aucun fichier de cours
dedans : forums." The refusal (D214) was kept with the course as a sentence, worded in the language of the request
that queued the reading, and shown in it for as long as the course stayed unread, whatever the page's language then.
Status: fixed: a refusal the app words itself (a course with nothing to read, a reading stopped) is kept as what
happened (Moodle's kinds of activity, in Moodle's order) and worded when the page is shown; one Moodle or the network
gave is kept as it was said. A test keeps one while reading in French and reads it in Italian. A refusal kept before
the fix stays as it was until the course is read again.

**181. A course's name from Moodle showed "&amp;".** Found on 2026-12-12 from the owner's screenshot of a course page:
the list of their courses on Moodle offered "Ethics &amp; Philo". Moodle's web services send a course's names as HTML;
the app kept them so, and the page escaped them again. Status: fixed: the names are read as text when the key lists
the courses, and a list kept before is read as text when shown; a test lists "Ethics &amp; Philosophy of AI" and
finds "Ethics & Philosophy of AI".

**182. On a laptop the sidebar's head jumped from the sky to its colour.** Found on 2026-12-16 from the owner's two
screenshots ("when I scroll it instantly goes from background to white"). D255 let the top bar show the sky at the
top of the page and turn to glass in the page's first 28 px of scrolling; on a laptop the top bar is the sidebar's
head, which until then kept the sidebar's colour, so a little scrolling turned it from sky blue to grey at once.
Status: fixed: over a sky the top bar turns over 96 px, and the sidebar's head over 240 px, about the sky's band,
into the sidebar's colour. Checked in Chromium at 1280 px; a test reads the two ranges.

**183. On a phone the front page's words stood 10 px from the screen's edge.** Found on 2026-12-16 when the owner
asked to fix the front page's padding. The phones' margins of the app's pages (10 px to a card, 14 px inside it) were
written for every page, the front page's too, whose words are not in cards; and its pictures' caption sat 168 px
above the story. Status: fixed: the front page keeps 20 px on a phone, and the hero's foot is 32 px (16 px on a phone);
its pictures were taken again from the current app (`benchmarks/landing_shots.mjs`), and Today's "Edit Today" stands in
line with the greeting. Checked in Chromium at 393 px and 1280 px.

**184. The day's recap: each course's memory days did not add up to the day's.** Found on 2026-12-16 while taking the
deck's pictures: a recap card said Algebra +3, Analysis +3, total +5. Each course's days, and each course's share of
the answers, were rounded on their own. Status: fixed: they are rounded together, by the largest remainders, so they
add up to the day's (`_rounded_parts`); a test adds them up.

**185. The front page's headline cut the tail of its "y".** Found on 2026-12-16 from the owner's screenshot ("the y
is cut off"). The headline takes the field's colours through `background-clip: text`, which paints inside the
heading's box only; at a line height of 1.02 the descenders of its last line ("your") reach below that box and were
left unpainted. Status: fixed: the box reaches 0.2 em further down and up, taken back from its margins, so the words
below stay where they were. Checked in Chromium at 393 px and 1280 px, in English and Italian.

**186. A stop after a formula could fall alone onto the next line.** Found on 2026-12-16 checking the week's summaries
at 393 px for the owner ("make sure the mathematics is well rendered in LaTeX in the summaries too"): "for every
$g$." broke between the formula and its full stop, the "." alone on a line; cards were drawn the same way. Status:
fixed: a formula and the stops or brackets right after it are kept on one line (`.math-glue`); a test types one.

**187. A class's week cards were made again for each student.** Found on 2026-12-16 by `benchmarks/class_pipeline.py`,
written for the owner's "show me it is reliable … for the whole class". The cards of a week's topics are kept for
classmates under those topics' titles (D248), and each student's course plan was written by the model for them alone
(D247): two calls of a model give two sets of titles, so a classmate's key never matched and the week's cards were
made again, student by student, until half the month's cap was spent; a student who had not said yes to AI was given
none. Status: fixed: the course's plan from its files is asked once for the class and given to every classmate whose
reading is the same, AI on or not (D263); the benchmark's class of 30 now has everything from 8 calls, and a test
keeps it.

**188. On an iPhone a long formula was cut at the card's edge, and tall panes showed blank.** Found on 2026-12-16 from
the owner's iPhone screenshots ("some more obvious formatting issues"). A formula set apart (`$$…$$`) wider than the
card ran past its edge: the style let the `<math>` element scroll, which Safari does not do; Chromium cut it the same
way at 393 px. And the card maker's pane of files to pick and a tip's fold showed blank white, their words unpainted,
while the page scrolled: panes are frosted glass (`backdrop-filter`), which Safari on an iPhone is known to leave
unpainted on tall elements. Status: fixed for the formula: it sits in a strip of its own, made smaller to fit down to
two thirds of its size, and past that scrolls with its right edge faded (checked in Chromium at 393 px; a test reads
the strip). The blank panes: on a touch screen the panes are now solid, without the blur, the bars keeping theirs;
the cause is probable, not seen on an iPhone here, so it stays open until the owner's phone shows it gone.

**189. Ticking a task off redrew the whole of Today.** Found on 2026-12-16 from the owner ("when I tick a task it
refreshes the whole page, not good"). A tick was sent in the background, but the answer replaced the whole panel of
widgets, with its movement, so every widget redrew and its animations started again. Status: fixed: a task's tick puts
in place only the tasks and the day (on Tasks, only its list), at once and without the movement, and so do the lines
On your mind; the undo does the same; a session's report form, left in place, is wired once, not again. Checked in
Chromium at 393 px: the rest of the page is the same element before and after.

**190. One student's slow request held up everyone else's.** Found on 2026-12-16 from the owner ("it is very slow, it
is taking ages to do a simple follow"). A follow takes 9 ms on the demo; the wait was elsewhere. Several routes are
`async` (they read a form or a file) and then called slow work in the same breath: the model writing cards (two calls,
seconds each), the coach, reading a new task with AI, a PDF read, Moodle checking a key, a new plan or semester
planned, the admin's test e-mail and AI question. On the server's one event loop, every other request waited for
them: a follow tapped while a classmate had Claude write cards waited for those cards. Status: fixed: that work runs
on a worker thread (`run_in_threadpool`), so the loop answers others meanwhile. A test races a page against cards
written by a model slowed to a second a call: the page answers in under a second, where it took 2.1 s before.

**191. On a phone, Match's answers with formulas ran off the screen.** Found on 2026-12-16 from the owner's iPhone
screenshot ("need to work on the formatting"). The board's two columns were `1fr` each, which a formula that cannot
break widens: the answers' column took the screen, the questions shrank to a word a line, and the formulas were cut
at the edge. Status: fixed: two equal columns whatever they hold; a formula wider than its tile is made smaller to fit,
down to a little over half its size (ui.js), and the tile cuts it past that rather than the page growing sideways;
the quiz's answers and True or false's statements the same. Checked in Chromium at 393 px and 1280 px.

**192. A heading in a card touched the row under it.** Found on 2026-12-16 from the owner's screenshot of Settings
("padding g"): the "g" of Language touched the English button. A heading inside a card had no space under it. Status:
fixed: 10 px under it. Checked in Chromium at 393 px.

**193. Blocking time for tomorrow offered last week's days, and nothing could be drawn over a session.** Found on
2026-12-17 from the owner, blocking an oral exam ("the block time panel does not let me choose days properly, and
since the plan is already on the calendar, I cannot drag and draw a new commitment where there is a study session").
The panel's days were the seven from the first day the calendar had loaded, which is a week before the week shown:
Thu 10 to Wed 16 on Thu 17, the day drawn on not among them, so the first was chosen. And a press on a study session
moves the session, so a commitment could only be drawn on empty time. Status: fixed: the days are the three weeks from
today (from the day drawn on, if earlier), the right one chosen; a session's sheet has "Busy then? Block this time",
which opens the panel on its day and hours, on that day only, and the plan moves the session around it; the day is
found by its date when tapped, as the calendar loads other days while it scrolls. Checked in Chromium at 1280 px.

**194. Every page put the sidebar's folds back with their opening movement.** Found on 2026-12-17 from the owner
("every time I make an action the whole sidebar restarts the animation"). The server opens the fold of the page's
place; the folds the student had opened were reopened by the script once the page was drawn, each with its opening
movement, and the sidebar scrolled back to its top. Status: fixed: the folds are put back still, the movement kept
for a fold opened by hand, and the sidebar's scroll kept from page to page.

**195. Twenty-three tests read the front end's files in Windows' own encoding.** Found on 2026-12-17 by CI on Windows
for this batch: the stylesheet's new arrow ("←", UTF-8 bytes E2 86 90) has a byte that Windows' default code page
(cp1252) cannot decode, and the tests that read `style.css`, `ui.js`, `sw.js` and templates called `read_text()`
without an encoding. Earlier characters had happened to decode, wrongly but silently. Status: fixed: every such read
says UTF-8, as the project's Windows rules ask; reading the stylesheet as cp1252 fails, as UTF-8 it passes.

**196. You's group titles touched the cards under them.** Found on 2026-12-17 from the owner's screenshot of You
("bro u really have a problem with padding"). A group's title (D265) took the margin of a section's title, which
has none below, so it sat on its card. Status: fixed: the title has room above and below; checked in Chromium.

**197. A Moodle course with subsections lost what was not in them.** Found on 2026-12-17 from the owner ("compared
to moodle it still does not retrieve the course structure properly because the latest content should be the one on
generative ai and agentic coding tools"). Since Moodle 4.5 a section may hold subsections; the web service gives each
as a section of its own, after the others. The app read "Tutorial 1" and "Tutorial 2" as lectures 1 and 2, and the
lectures and quizzes of their section as material for the whole course, so the plan had the tutorials and nothing
after them. Reproduced with a made-up course of that shape. Status: fixed: each subsection is put where it sits in
its section, the section cut there, and the course reads in its order; a subsection of a section that names its week
stays in that week (tests/test_generality.py, a French and an Italian case). The daily look sees the course changed
and plans it again.

**198. A long file name ran past the focus page's card.** Found on 2026-12-17 from the owner's screenshot ("fuori dal
margine in focus page"): a week's title made of a file's name with underscores has no place to break. Status: fixed:
it breaks anywhere, and the underscores read as spaces there and on a course's weeks.

**199. The map's list of courses had a giant arrow.** Found on 2026-12-17 in the phone check of the cleanup
(D280): under the galaxy, each course's row ended in an arrow drawn with no size, so it grew to fill the row and
squeezed the course's name to a word a line. Status: fixed: the arrow is 20 px; checked in Chromium at 393 px.

**200. The calendar's sheet ran off the bottom of a laptop's screen.** Found on 2026-12-17 from the owner's
screenshot of a self-test's sheet cut under "How, and why now", and reproduced in Chromium at 1280 by 800: the
sheet was placed once, when opened, by its height then; opening a fold ("Move it") made it taller and its
bottom, with the Move button, went past the screen, where nothing could scroll to it. Status: fixed: the sheet
is placed again whenever its size changes, so it rises to keep its bottom on screen; checked in Chromium.

**201. Quiz and Mix gave the same questions every round.** Found on 2026-12-17 from the owner's screenshot of Mix
("the cards finish and the same ones come back"). A round took the first ten of the model's questions, the latest
week's first, and shuffled them: every round was those ten, the older weeks' questions never came, and a course
with ten of them never used its cards. Status: fixed: a round draws from every week's questions and every card,
the ones given longest ago first (never given, first of all), the model's before the cards' among equals, one
question at most once in a round; the plan keeps when each was last given (`games_seen`, the newest 600). Mix also
plays each of the model's questions as true or false, with its right answer or one of the three it wrote as wrong,
unless an answer leans on the others ("all of the above"). No call to a model. tests/test_quiz_game.py.

**202. Over a sky, the top bar stayed clear on an iPhone.** Found on 2026-12-17 in the owner's screenshots of
Today: "Repetita" written across the post and the to-do chips that had scrolled under it, the bar clear far
down the page. Over a sky the bar takes its glass by an animation tied to the page's scroll (D255, AUDIT 182);
on the owner's iPhone it stayed at its start. Not reproduced: Chromium, the only browser here, runs it. Status:
fixed where seen, unverified on an iPhone: once the page has moved past the bar's range with the bar still clear,
motion.js drives the same glass from the page's scroll itself (`data-bar="js"`); where the animation works,
nothing changes.


**203. A wrong answer in Quiz, Mix or True or false went on before its correction could be read.** Found on
2026-12-18 from the owner ("after you answer a question wrong, you don't have enough time to see the correction").
The right answer, and the model's reason why, showed for 1.6 s (1.4 s in True or false), then the next question
came; a long answer or a reason could not be read in that time. Status: fixed: after a wrong answer the card waits
under a Next button, the clock stopped until it is tapped; a right answer still goes on by itself. Quiz and Mix
also list at the end what was missed, each with its right answer and why (D292). Checked in Chromium at phone
size; tests/test_quiz_game.py holds the page's keys and the missed questions' return.

**204. A session grabbed in the calendar's first column was carried into the day before.** Found on 2026-12-23
while making the phone's calendar move sessions by touch (D294): a block dragged within 28 px of the hours'
column scrolled the strip of days back, and on a phone the first column begins right there, so a session held
by its left side and moved down landed on the day before ("that time is already past"). On a laptop the same
zone carried a block grabbed at the first column's left edge. Status: fixed: the edge carries a block only once
it has been moved 24 px sideways, and on a phone only over the hours' column or at the right edge. Checked in
Chromium with touch events; tests/test_calendar_clean.py holds the rule.

**205. The Star look's skies would not have shipped with the package.** Found on 2026-12-23 by the full suite
before the merge (tests/test_install.py, AUDIT 51): the header's two skies of D300 sit in a new folder,
`static/themes/`, that no pattern of the package's data named. An editable install has every file, so the pages
drew them here; the server installs the package, which would have left the Star themes with a plain header and a
missing image. Status: fixed before release: `static/themes/*` is in pyproject.toml's package data.

**206. In Automatic, every accent drew light text on light pages.** Found on 2026-12-23: the "Busy now?" buttons
looked washed out in a screenshot of Today, and measuring the page showed why. With the orange accent, the one a
new plan starts with, on a light device set to Automatic, a tinted button's words were #ffaf8c, 1.79:1 on white
and 1.43:1 on the button's own tint. The rule for a device's own light (`prefers-color-scheme: light`) of each of
the seven accents had carried its dark colours since the accents were made readable in every theme (#165, merged
2026-12-18); the rule for light chosen by hand had the right ones, and the contrast tests read only that one.
Status: fixed: each Automatic rule now says what its twin says (8.62:1 and 7.09:1), and tests/test_palette.py checks
every twin, theme and accent, so a contrast test passing means Automatic passes too.

**207. On an iPhone, a pinch over the calendar could zoom the page, and the buzzes did nothing.** Found on 2026-12-23
reading the calendar's and the buzzes' code for Safari, at the owner's request to check what an iPhone does: Safari
starts its own page zoom from gesture events before the second finger's touchmove, which is all the calendar
refused; and the buzz at the end of focus and on a card's answer used only `navigator.vibrate`, which Safari does
not have. Status: fixed, unverified on an iPhone: the calendar refuses Safari's gesture events, and those buzzes fall
back to the switch's tick Safari 18 and later give (already used by cheer.js for a badge). docs/LIMITS.md says
what waits for a device.

**208. A plan of 45-minute sessions had sessions of 30.** Found on 2026-12-23 while giving sessions a length of
their own (D303), by measuring each choice of the settings on the sample semester: 60, 90 and 120 minutes gave what
they say; 45 gave blocks of 30, since the grid counts half hours and the block was rounded down to one. The work was
still counted at 45: three hours became four sessions, two hours in all, and the task was said to fit. Status:
fixed: a block takes the half hours it needs, rounded up, and lasts the minutes chosen, the rest of its last half
hour a pause; tests/test_calendar_days.py checks every choice, its hours and the calendar file.

**209. A public holiday took the whole day's study.** Found on 2026-12-23 while giving whole days a row of their
own (D303): every whole-day event of a calendar was busy from midnight to midnight, also one the calendar marks as
free time (RFC 5545, TRANSP:TRANSPARENT), as calendar apps write holidays and birthdays they do not want to block.
Status: fixed: such a day is shown and stays open to study; a whole day not so marked, or with an exam, is still
taken. Only whole days are read this way: a class an export marks as free is still a class (docs/LIMITS.md).
Cases in tests/test_generality.py and tests/test_calendar_days.py.

**210. A line that comes back lost the hour it reminds at.** Found on 2026-12-23 while giving tasks a reminder
(D304), reading how a to-do line comes back (D202) and trying one: "Call grandma every Monday at 18:00" was written
again for the next Monday without its hour, so the phone reminded the first Monday only. Status: fixed: its hour
comes back with it (tests/test_task_repeats.py).

**211. Saving the deadlines in Settings opened finished tasks again.** Found on 2026-12-23 while adding to a task
what that form does not ask (D304): the form has a task's name, date, hours and course, and the tasks were rebuilt
from it alone, so one marked done came back open and was planned again. Status: fixed: what the form does not ask
is kept from the plan, by the task's name (tests/test_task_repeats.py). A task renamed there is a new one, as before.

**212. One time of a weekly event moved alone was busy at both its hours.** Found on 2026-12-23 while reading a
student's own calendar (D305), by trying what Google Calendar writes: a series with one time moved has its rule and,
beside it, an event of its own for that time (RFC 5545, RECURRENCE-ID); the rule still gave the old hour, and a time
cancelled alone stayed. A timetable kept in Google Calendar had the same. Status: fixed: a time replaced or
cancelled alone is taken out of its series (tests/test_own_calendar.py). Moving "this and the following" as one entry
(RANGE=THISANDFUTURE) is not read as such.

**213. "This topic holds 10 days. Silver I at 10 days."** Severity: low. Found drawing the answer on the session's
page (D306): a topic's days were rounded to the nearest, so 9.6 read as the 10 of the rank it had not reached. Status:
fixed: whole days, never rounded up (tests/test_session_page.py).

**214. Brackets as tall as the fraction beside them.** Severity: low. Found drawing formulas large for a game (D307):
MathML's brackets and bars grow to the height of their row, LaTeX's bare ones do not, so `f(x)` next to an integral
stood between brackets as tall as it, `[uv]_a^b` opened with a tall bracket and closed with a small one, and `|q|` had
the room of a sign after it. On every card with such a formula. Status: fixed: a bare bracket keeps a letter's size
when something tall is beside it and not inside it (tests/test_formula_gap.py).

**215. A long formula cut at the card's edge, sometimes.** Severity: low. Found the same way, on a phone: a formula is
made smaller to fit once its width is known (AUDIT 188), and it was measured before the mathematics font had come, in
a narrower one. Status: fixed: measured again when the fonts are there. Seen fixed in Chromium only; no test, as it
depends on how fast a font comes.

**216. Opening Quiz on two devices at once could answer with an error.** Severity: low. Found opening the new game on
three screens together: the page remembers which questions it gave (AUDIT 201), and that note lost the race with
another change to the plan, and the page with it. Status: fixed: the round is played, the note is left out
(tests/test_formula_gap.py).

**217. A best round of 5 out of 6 shown as 5/10.** Severity: low. Found by a test of the new game: the games' page
wrote every best as out of ten, though a round of the model's questions alone may be shorter (D271). Status: fixed for
the rounds played from now on; one kept before still says ten (tests/test_formula_gap.py).

**218. The garden's sprout stood over the last step's name while setting up.** Severity: low. Found on 2026-12-23
looking at the first run on a phone (D309): the drawing in the header's corner (D73) covered "Your pledge" in the bar of
steps. Status: fixed: no garden on the pages of setting up, which have one way forward and nothing grown yet.

**219. The week told in Settings before any exam was refused.** Severity: medium. Found by a test of the first run
without scripts (D309): a student with no timetable who typed their classes in Settings, Your week, was told "add a
subject with an exam", and what they typed was lost, though the same busy times drawn on the calendar are kept. Status:
fixed: kept, and planned around once there is an exam (tests/test_start.py).

**220. A class drawn without a name was offered as an exam called "Busy".** Severity: low. Found giving half-days no
course's name (D309): a block of the kind Class left unnamed takes the word every unnamed block has, and that word was
taken for a course. Status: fixed: the words an unnamed class has, in each language, are no course
(tests/test_first_plan.py).

**221. The garden's sprout between the cards.** Severity: low. Found on 2026-12-23 in the owner's own screenshot of the
study tips on an iPhone: the sprout of the page's header (D73) stood still while the page moved, so it showed in the gap
between two cards, as if one had it on its edge. Status: fixed on phones: it goes with the header it grows in.

**222. "What the labels mean" touched the last tip.** Severity: low. Found in the same screenshot. Status: fixed: the
gap the cards have between them.

**223. A page opened on several devices at once could answer with an error.** Severity: medium. Found opening Today on
three screens together to look at D310: Today settles the friends' league when a week has ended (D189), that note lost
the race with the other two three times over, and the page with it. The badges' points on Progress, the news as told,
Moodle's way to sign in and the class's new cards were kept the same way; AUDIT 216 had mended the games only. Status:
fixed: the page opens without its note, which the other device has just written or the next page will
(tests/test_pages_open.py). A change the student makes that loses the race three times still answers with the error page.

**224. When the month's AI was over, a student read that it was their own limit.** Severity: medium. Found preparing for
a large group with the cap left as it is (D312): past the cap for everyone, the cards' page said "or your AI limit for
today is reached", the coach answered from the tips without a word, and a course's week had no summary and no reason.
Status: fixed: the page says that the month's AI, shared by everyone, is used up, and the day it comes back
(tests/test_ai_costs.py). The one-line task, the weekly review and the tutor's first answer to classmates still fall
back to the rules, or to classmates, without saying so.

**225. A white band behind the phone's clock.** Severity: low. Reported by the owner on 2026-12-23. `ui.js` painted that
band in the top bar's colour (D250), but since D255 the bar is see-through until the page scrolls, so it asked for the
white of the page behind a header in colour. Status: fixed by D315: the server says the colour of the page's top, from
the first paint and without a script (tests/test_whole_screen.py). Seen in Chromium with a phone's insets, not yet on an
iPhone.

**226. A page that shows the week's note could answer with an error.** Severity: medium. Found opening every page on
several devices at once, after AUDIT 223: noting that the week's note was shown lost its race, as the badges' points had.
Status: fixed as they were; a test now reads every page's code for a write that could lose one (tests/test_pages_open.py).

**227. Words and buttons too near to each other, or to an edge.** Severity: low. The owner: "check all the paddings
again". Every kind of page the demo links to was measured at a phone's and a laptop's size (`benchmarks/spaces.mjs`), then
looked at one by one, and the first run walked in English and French. Found: the back button touching the bar and the
title on every inner page; a notice under the bar while setting up; a button or a field 2 px under the note over it;
menus, dates and text boxes white on a white card; notes under a card out of line with its words; titles running into the
header's sprout, and the sprout over a page's own button; three-line switches touching the next; the language and theme
buttons of the public pages filling their bar; in Privacy, Terms and the community's rules, titles halfway between two
paragraphs; the semester's course names scrolling away. Status: fixed; the benchmark now finds one thing, a laptop's
"Done" that stays over the list it saves, as meant. No test: it needs a browser.

**228. A holiday read "00:00–00:00" in the week as a list.** Severity: low. Found looking at that page. Status: fixed: an
event of whole days says "All day", and is not asked whether one can go (tests/test_whole_screen.py).

**229. A new student was shown an error for having no exam yet.** Severity: medium. Found walking the first run: with a
timetable and no exam, Today said "Your plan is ready" and beside it, in red, that there was nothing to plan. Status:
fixed: no exam yet is not an error, and the plan is said to be ready once there is one (tests/test_whole_screen.py).

**230. Today, the Calendar and a post had nothing to jump to with a screen reader.** Severity: low. Found measuring the
pages: Today and the Calendar had no main landmark, the Calendar and a post's page no title, and a study method's post
was named after no course in the browser's tab. Status: fixed: one landmark and one title on every page
(tests/test_full_check.py, tests/test_community_methods.py).

**231. Files named in usual ways went to no week.** Severity: medium. Found on 2026-12-23 trying the reading of a course
on made-up ones before the owner's own files: "CM1", the commonest name of a French lecture, "Slides séance 4", "Foglio
3", "Blatt 2", "HW 5" or a file dropped on Moodle as "2026_CM3_Convexite" were left for the whole course, and with a
section of lectures beside one of tutorials the course could be planned as all of the first, then all of the second.
Status: fixed by D316 (tests/test_generality.py, fourteen shapes of course and seventy-six names).

**232. Lectures and tutorials were counted together.** Severity: medium. Found the same way: "TD 12" of a course with a
lecture and a tutorial a week was the twelfth class, in the sixth week, and so was "Lecture 12" of a pasted program; half
of the semester's files crowded its first half. Where a teacher puts the files on Moodle as the course goes, their days
hid it (D213). Status: fixed by D316: each kind counts the timetable's classes of its kind (tests/test_generality.py,
tests/test_topics.py). Three older tests that expected the third class now expect the third lecture.

**233. "Exam practice: Algebra 3" in every language.** Severity: low. Found looking at a French student's course: the
path to the exam (D297) named exam practice by its id, in English, after its kind. Status: fixed: the kind alone
(tests/test_exam_path.py).

**234. On a phone, the arrow of a week's row stood over its mark.** Severity: low. Found on the same page: the band that
widens what a finger can touch (D106) is drawn with the same element as the arrow at the end of a week's row, of the
diary's weeks and of a session's notes, and took it to the row's upper left corner. Status: fixed
(tests/test_whole_screen.py). AUDIT 227's measure missed it, as it reads words and not what the style sheet draws.

**235. The owner's pages did not fit a phone.** Severity: low. Found opening them inside the app (D317): three tables ran off
the right side, the tiles of numbers had no edge, white on a white page, and more room above than below, and the words under
a title stood further out than the title. In Italian and French "Classes", the students of a course, read as lectures, and
four Italian sentences said "AI" where the rest say "IA", one of them in the terms. Status: fixed; the words are held by
tests/test_i18n.py and tests/test_owner_dashboard.py, the layout was checked in Chromium at 393 and 1280 px.

**236. A session ended with Finish was lost if its page was closed.** Severity: high. Found on 2026-12-24 reading Focus
before its next look, then shown by a script: fifty minutes timed, Finish, the app closed; the diary had nothing, the day
had no minutes towards the streak, and starting another session threw the first away. The page asked for effort and
progress before it would save. Beside it: Finish was sent to the server only after Spark's two seconds and a half, so a
phone locked at that moment left the timer running; for whoever shares sessions on their own (D278) the end had lost the
streak's new day and the record, counted against the session itself, the day's minutes were counted twice on Show off,
and an effort not said yet weighed as a zero in the averages; and a look to unlock (D206) was promised by a session
without the page's check, which does not count towards it. Status: fixed by D318 (tests/test_focus_saved.py).

**237. On an iPhone the sounds to focus were silent with the ring switch off, and stopped with the screen.** Severity:
medium. Found the same day, reading how the sounds are played against WebKit's bug reports (237322, 276016): both hold for
everything a page plays with Web Audio, which the sounds were. Status: fixed by D319 as far as can be told without an
iPhone (tests/test_focus_sound.py); to be tried on one.

**238. An activity shown on its own carried its student's words.** Severity: medium. Found writing D318: the question
asked once says that followers see "the course, the time, how focused you were", and the privacy page that what a student
meant to finish is shown to them alone, while the activity posted at the end of a session (D278) showed its aim as soon as
it had steps, and "Study like this" copied both. Status: fixed: others read them only once the diary's page is saved for
them, and the privacy page says what is kept and who sees it (tests/test_focus_saved.py).

**239. In Spanish the focus page's sentence was in English.** Severity: low. Found looking at the places (D320) in Spanish:
"I work on … for …" among Spanish words, for each kind of session. The four sentences (D169) are kept in a table, and the
test that asks for every sentence in every language did not read it when Spanish came (D201). Status: fixed; the test reads
that table, and those of the sounds, the rings and the accessories (tests/test_i18n.py).

**240. Adding a step to a running session stopped its sound.** Severity: medium. Found rebuilding the page (D320): the forms
that add or tick a step, open or leave a room, cheer a classmate, skip the question or end a pause early each opened the
page again, and the sound chosen stopped there; on a phone it starts only from another tap. Status: fixed: they are sent in
the background and only their part of the page is changed (tests/test_focus_places.py; in Chromium, as a laptop and with an
iPhone's identity, the sound went on through each).

**241. Two lines still said that the focus clock stops when its page is left.** Severity: low. Found reading the page's words
for the places (D320): since D236 the clock goes on, but the tour of Focus said "time away is counted and shown", and the
steps that keep the distracting apps away ended with "the clock counts only the minutes this page is in front of you".
Status: fixed: both say what happens now.

**242. A message that comes up was hidden behind an open sheet.** Severity: medium. Found looking at the places (D320) in
Chromium: a classmate cheered from the sheet of who is studying, and nothing was said. The sheets are popovers, which a
browser draws above the page whatever its order, and the messages were part of the page: with the "To-do" sheet open and
no network, "Add" seemed to do nothing, on every page. Beside it a long message on a phone was squeezed into half the
screen. Status: fixed: a message is above the sheets too, clear of the field being typed in, above a phone's keyboard,
and as wide as its words (tests/test_focus_places.py; seen in Chromium at 393 and 1280 px, the keyboard only pretended).

**243. On a phone the moon came up behind the clock.** Severity: low. Found on 2026-12-24 photographing the places (D320)
for the news: by the sea and in the rain the moon rose behind the clock's last digit and its ring, and on a laptop the sun
stood in the shade that darkens the clock's side, grey. The keys showed faintly through the sheets opened over them, the
header's sprout stood behind the last letters of "Sessione completata!", and four French lines said "session" where the
app says "séance". Status: fixed: on a screen taller than wide the moon keeps beside the clock, on a wide one the sun and
the moon keep to the other half; the sheets are opaque, and the page of a session's end has no sprout (looked at in
Chromium at 393 and 1280 px, the end in four languages).

**244. A 25-minute session ended under a pause, half a minute before its last moment.** Severity: high, being the first
session everyone starts. Found on 2026-12-24 walking the path of a new student, from the class chat's link to the first
session's postcard: at the end the page said "Pause" and "The clock starts again by itself", never that the time was done,
and the postcard had two moments of three. Two causes. The rhythm (D178) put a pause after every 25 minutes, the last
included. And it added its minutes up from one heartbeat to the next while a heartbeat's instant is kept to the second: about
half a second was lost at each, so the pause came 18 to 32 seconds early (200 sessions simulated on the code before), and
the third moment, at 25:00, never. Beside it, a page left open kept over its second pause the words of its first ("Round 1
of 3", "Pause" also past the length chosen), and a session gone on past its length counted a "Round 3 of 2". Status: fixed:
the rhythm is worked out from the session's start, no pause covers the end of the length chosen, the rounds are counted
within it only, and each heartbeat says which it is (tests/test_focus_rhythm.py; followed in Chromium minute by minute at
25 and 45 minutes with both clocks moved on together).

**245. A first session was not seen in the week.** Severity: low. Found on the same walk: after "First session done!",
Progress said "0/1 sessions done this week", as that ring counts the plan's sessions; and in French twenty-four sentences
said "session" where the rest, and the catalogue's own list of words, say "séance". Status: fixed: the ring's card says the
sessions outside the plan too, with the words of the weekly review (tests/test_focus_saved.py), and a test holds the word
(tests/test_i18n.py).

**246. In Italian, French and Spanish the app took its reader for a man.** Severity: medium. Found on the same walk: "Una
promessa a te stesso", "Bentornato", "Occupé maintenant ?", "¿Ocupado ahora?", in 122 sentences, one of them the title of a
step of the first run. Status: fixed: they are said without a gender, "Una promessa a te", "Pas dispo maintenant ?", and a
test holds the usual forms (tests/test_i18n.py). "Uno studente", "un camarade" and the like, which speak of anyone, stay.

**247. The class step of the first run went round in a circle.** Severity: medium. Found on 2026-12-24 walking the path of a
classmate who opens a class's link without a plan: "Take the topics", the courses ticked, "Take the ticked courses", and the
same step came back with "Take the topics" as its first button, under "1 topic taken from your class" where one course of
six topics had come. Status: fixed by D322: the topics come with the link, and the step says what came
(tests/test_first_run.py).

**248. A long review of flashcards was told to slow down.** Severity: high for who studies most. Found on 2026-12-24
making ready for a class to join at once: a plan could make 120 changes an hour, and each answer to a flashcard is one,
with each place tried, step ticked and task added beside it. Twenty new cards a day and those that come back can pass
that in one sitting before an exam, and the 121st answer got "Slow down. Too many requests; try later.", for the rest of
the hour. Status: fixed: a tap may come every three seconds the whole hour (1,200), and only what costs the server or
someone else more, a file, another site read, a model or an e-mail, keeps the limit of 120, counted apart
(tests/test_full_check.py).

**249. What three folds open stood without space between its rows, and an open fold's arrow above its line.** Severity: low.
Found on 2026-12-24 looking at the fold of a focus session's choices (D323): the space between its rows was set on the
`<details>`, but in today's browsers what it opens is a box of its own (`::details-content`), which that space does not
reach. The same on a course's page, under "Change" of its Moodle address, and where a file is moved to another week. And the
"›" of every fold turned round the middle of its box, not its own, and ended up at the top of the line. Status: fixed in the
stylesheet, for browsers of both kinds (looked at in Chromium at 320, 393 and 1280 px).

**250. The Figures game waited a day, and did not say so.** Severity: high for who tried it first. Reported by the owner on
2026-12-24: "it does not let me play the figures one". Its figures are cut from the PDFs of the courses read from Moodle, and
a course read before the game was there got them at its next daily look: until then the page said that there was nothing to
play with, in words that did not tell whether anything was being done. Beside it, a PDF whose cutting failed once, on a busy
minute, was never tried again, and who has no Moodle key could not play at all. Status: fixed: the game opened starts the look
at once, the page says how many courses are done and becomes the game by itself; the server does the same within the hour for
who does not open it; a failed file is tried three times; a PDF can be added by hand on the page (tests/test_lecture_figures.py).
All six games were then played to the end at an iPhone's size in WebKitGTK 2.52, the engine of Safari.

**251. Every page waited for the colours of its minute, and an app left open overnight showed yesterday.** Severity: medium.
Found on 2026-12-24 measuring why the owner finds the app slow (D325). The sky's sheet (D76) had an address of its own for
each of the day's 400 steps, and as a stylesheet it holds the first paint back: any page opened in a new minute asked the
server twice before anything was drawn. Beside it, the installed app come back to in the morning kept the Today of the evening
before until a tap. Status: fixed: every sky is in one file kept with the app's (tests/test_daylight.py), and a page come back
to after five minutes, or on another day, is asked for again (`fresh.js`).

**252. The Figures game's page was wider than an iPhone, and asked for a PDF the student does not have.** Severity: high.
Reported by the owner on 2026-12-24 with a screenshot: the page drawn small, its form past the edge of the card. In Safari a
file field is as wide as its words, and in a grid whose column may grow it took the page to 539 px on a phone of 393; Chromium,
where the page was looked at, lets it shrink. And the form was there for who has Moodle linked too: "I don't have the PDF,
that's the whole point". Status: fixed: a row with a file field never widens what it is in, and the form is only for a plan
without Moodle. Then every page two made-up students can reach was measured in WebKitGTK, the engine of Safari, at 393 and
320 px (249 pages): Today's feed and the agenda's folds were wider than 320 px, and no longer are.

**253. Twenty of a student's PDFs gave the game on the lectures nothing.** Severity: high for who opens it. Reported by the owner
on 2026-12-24 with a screenshot: "The app looked through 20 PDFs of yours and found 0 figures". Their files cannot be seen
from here, so public ones were tried (`benchmarks/lecture_pieces.py`): 25 of 28 slide decks gave figures, but five of nine sets
of notes, and both exercise sheets, none: written in LaTeX, as most of what a course of mathematics puts on Moodle, they draw
nothing. Beside it, a look
that failed on a file marked its course done, so nobody tried it again, and a page the library could not draw cost the whole
file. Status: fixed by D327: definitions, theorems and slides are cut too; a course is done only when none of its files is to
be tried again; a page that breaks costs its own pieces (tests/test_statements.py). CI cuts a lecture inside the server's
image. Whether the owner's own files give something is still to be seen: the page and the dashboard say it.

**254. The game on the lectures did not read some notes, and set some statements in small print.** Severity: medium. Found on
2026-12-24 looking at every statement cut from the benchmark's files, one by one, and trying two older sets of notes. Written
without LaTeX's newer fonts, a page draws an accent apart from its letter: "D´efinition" was no heading, and the 150 pages read
of a course on probability gave eight pieces, their words without accents. Fonts that say their letters are half as tall as
they are, or a third more, put indices on lines of their own. A statement with a frame, a limit under a sum, a matrix or an
index under its line stayed as the page has it, too small for a phone; the title of an article in a bibliography, in bold, was
asked as a definition; and the word hidden could be read a little further on, in the plural or broken over two lines. Status:
fixed: accents are joined to their letters and every font is measured the same way, by its size; what belongs to a word is
moved with it; the word is hidden with its other endings and across lines; bibliographies and exercises ask nothing, and a
statement ends where its italics end. The same course gives seventeen pieces, the theorems' names among them.
`benchmarks/lecture_pieces.py --signs` looks for the page's letters in the pieces by another way than the code's: of 368
statements that can be set again 367 have each sign once and in its order, and in the other the slide's own lines overlap, so
the game shows it as it is. Nine tests hold the rules (tests/test_statements.py). Files are cut again as they are read.

**255. The calendar's courses could not be tapped on a phone.** Severity: high. Reported by the owner on 2026-12-24 with a
screenshot: "the layer with the subjects is impossible to reach because it is under the navigation bar". Since D315 the
calendar runs to the screen's end under the floating bar, and only its hours were given room to scroll clear of it: the row
of courses, which its button shows at the calendar's foot, lay under the bar in every view, and so did a month's last week;
in the month the button lit up and showed nothing. Status: fixed: on a phone the row stands under the button that shows it,
the hours staying where they were on the screen, in the month too, and the month ends over the bar. In the same screenshot
the clock's label on the hours was cut at the screen's side, as it was on a laptop: on a phone it is the time alone, without
its sun, and on a laptop the hours' column is as wide as the label.
`benchmarks/spaces.mjs` missed it, looking at the calendar as it opens: it now measures its four views with the courses shown,
and on every page looks for what can be tapped only under the bar. In the version before it finds all of the above, now
nothing on 125 pages (tests/test_whole_screen.py). Looked at in Chromium at 320 and 393 px and in WebKitGTK, the engine of
Safari; not on an iPhone.

**256. Formulas misread, and two sizes of print, in the games and on the cards.** Severity: high, for a mean that lost its
bar. From three iPhone pictures the owner sent on 2026-12-24 of the quiz and of Fill the gap: "I'm a bit fussed by the
contours being so narrow and the fonts being of different sizes. Like the question is smaller than the definitions given".
The line that said right or wrong went round the question alone, with no room inside it on a phone, and the gap's formula was
a third larger than its question. The pictures showed more than that. On an iPhone a mean read as the letter under it: the
mathematics font has no sign for the bar, and Safari draws nothing for a sign its font lacks. In every browser the logarithm
in base 2 of x read "log2x" and the square of a sine "sin2x": a function's name was two elements, so its script had one too
many and was drawn in a row. "U log p" was "Ulogp", without the room LaTeX leaves beside a name; one line had brackets of two
heights; the prime of a derivative floated over its letter; and the comma after a gap filled in was cut. Looking for these,
two more: of four long answers side by side each showed the same first half, their difference cut off, since a button that
may break its words anywhere told the formula's width as the room there was; and every round of Match wrote in the owner's
error log that the browser would measure a formula again in the next frame, which is no error. Status: fixed. The question,
the statement and the formula are one size; right and wrong are said by the card's own edge; a formula is set by LaTeX's
classes (what stands beside a name, a bracket as tall as what it holds, a minus that is a number's sign), its bar and dots
drawn by the style sheet over the letter, their sign kept for who has the page read aloud; the font is asked for with the
page. Long answers take a line each, and a formula much wider than its box breaks after its relations, as in a book, instead
of shrinking until it cannot be read. Tests: tests/test_maths_cards.py, tests/test_text_size.py, tests/test_inbox.py. Looked
at in Chromium from 320 to 1280 px and in WebKitGTK, the engine of Safari, by day and by night; not on an iPhone.

**257. Words off the screen, or under something, on a phone.** Severity: medium. Found on 2026-12-24 measuring every page at
the largest size of text (D329), as wide as a phone of 357 points, in the four languages, and looking again at What's new's
pictures. The guide to the Moodle key was wider than a phone of 360 points, an Android's common size, by the button that
opens Moodle's page, whose words did not wrap; in Connections the same button stood out of its card, and the key's field,
beside its button, had room for nine letters. The calendar's title was "Novembre 20..." in French, and cut in Spanish too.
The Star look's Big Dipper (D328) lay over the first run's steps and under the row at the top of a flashcards' review, and
one of its faint stars on the words under each game. Status: fixed: the button wraps and the field has a line of its own; on
a phone a month of this year says its name alone; the Dipper stays away from those two pages, and the star is past a phone's
side. `benchmarks/spaces.mjs` takes a size of text and a language (`SIZE=large SPEAK=fr`): 125 pages in each of the four,
nothing on a phone. Its rule on words over words no longer takes a hat for one.

**258. After an update the phone went on showing the app as it was.** Severity: medium. Found on 2026-12-24 in three pictures
the owner sent of their iPhone at 16:53, half an hour after a release and an hour and twenty minutes after another: the
header without its new stars, the calendar's month with its year. Since D325 a phone shows a screen from its own copy and
asks the server whether it still says the same; the server named a screen by its words and left out the names of its files,
so a release that changed the look or a script was no change, and the copies, each with the last release's files, stayed
until the new worker took over, some screens later. An update told to the owner as live was not there when they looked.
Status: fixed: another release is another name, so the screen opened first is loaded again at once with the new files; the
first answer of a new release drops all the copies of the last one together, so the other tabs open as they are now, and asks
for its worker. A focus session that runs is not kept (D325) and so is never loaded again under its sound. Played in
tests/worker_scenes.mjs and in Chromium, with a server replaced under an open app; not on an iPhone.

**259. A test failed on Windows by the letters in a release's name.** Severity: low; the app was right. Found on 2026-12-24 by
CI: a group's invitation must not say who made it, and the test looked for the handle "ada" anywhere in the page, where the
files' addresses hold ten figures and letters of the release's own ("d7ada95f03" on Windows, whose files end their lines
otherwise and so have another name). About one release in five hundred holds those three letters. Status: fixed: the handle
is looked for as a word.

**260. English sentences on the Spanish pages.** Severity: medium. Found on 2026-12-24 comparing the languages' tables while
adding D331's words. 87 sentences had a French and an Italian entry and no Spanish one, so a Spanish student read them in
English: the years of study, how an exam went, Edit Today's lines, who sees a session, the evidence behind a method. They
are kept in tables of the code and translated where they are shown, and `tests/test_i18n.py` knows only of the tables it
lists. Status: fixed: the 87 added; the three languages must have the same sentences; and `tests/test_pages_speak.py` opens a
made-up Spanish student's pages, link by link, and names whatever sentence is asked for and lacking. 196 entries that
nothing asks for any more, which hid the difference, are gone from the French and the Italian.

**261. Two to-do lines written fast became one, and one written with no connection was lost.** Severity: medium. Found on
2026-12-24 trying the to-do on Today (D331); on its own page since AUDIT 168. The field was emptied a moment after the line
was sent, and only if nothing had been typed since: when the next line's first letter came before, as on a slow phone, the
field kept the first line and the second was written after it ("Stats exercises tomorrowRead chapter 4"). With no connection
the field was emptied and the words were not given back. Status: fixed: it is emptied in the instant its words are read, and
has them back whenever the line is not kept. Played in Chromium slowed six times, five lines one after another on both
pages, then with the network gone.

**262. An empty band under a closed fold in Safari.** Severity: low. Found on 2026-12-24 looking at Focus in WebKitGTK, the
engine of Safari, where the button that stood under it had gone to the bar (D331): 56 points of nothing under "Aim, pauses
and method". A fold whose inside is a grid keeps there, closed, the gaps between its rows; a course's Moodle panel had 8.
Status: fixed: the inside is a grid only once open, and a test asks it of every fold. On 36 pages looked at in WebKitGTK no
other closed fold is taller than its words.

**263. One word for two times.** Severity: low. Found on 2026-12-24 writing You's "Time", how long one studied this week
(D332). In English the hour a test starts at was "Time" too, and a sentence has one translation: a Spanish student read
"Hora", the hour of the clock, over how long a session had lasted, a French or an Italian one "Temps" and "Tempo" over the
hour of a midterm. Status: fixed: the hour is "Start time", and each language says the two apart.

**264. A link to a point of a page landed behind the bar.** Severity: medium. Found on 2026-12-24 following You's tile
"Badges" on a phone's screen (D332): the page opened there, with its title behind the bar at the top. A browser puts what a
link leads to at the very top of the screen, under that bar, and only the pages that had thought of it left it room.
`benchmarks/spaces.mjs` now looks at every such link of the demo's pages: twenty kinds of things landed there, the league, a
course's weeks and its Moodle, the deadlines in Settings, a line of the to-do, the next posts under "Show more". Status:
fixed for whatever has a name on a plan's pages; the script finds none.

**265. Past the side of a narrow phone.** Severity: low. Found on 2026-12-24 measuring D332's pages at 360 and at 320 points,
about what the largest size of text (D329) leaves of a phone of 360. The map's last button was half off the screen in
French, beside a hint set in six short lines; Community's tabs and a week's head in Activities were wider than the screen; a
long button or a note went past its card, and so did a chart's last date once it had nine weeks or more; and in the sessions
of Activities the label of who sees one, beside the course, broke its name in two. Status: fixed: the hint, the label and the
note take a line of their own where the row is short, a narrow chart says four dates at most, buttons break on two lines.
`benchmarks/spaces.mjs` takes the phone's width (`PHONE=320`) and sees a button past the side of the screen; at 320 points in
French, Spanish and Italian it finds none, and no page wider than its screen.

**266. After two hundred sessions the oldest were forgotten.** Severity: medium; nobody had that many yet. Found on
2026-12-24 timing Activities (D332) with six hundred sessions made up for it: it said 200. The posts of a student were read
two hundred at a time wherever no number was asked for, so whoever logs two or three sessions a day would have seen, within a
semester, the hours of the climb stop rising, the best streak shrink and the records go. Status: fixed: all of them are
read.

**267. PSL was not among the universities.** Severity: high for the pilot, whose students are PSL's. Found on 2026-12-24
writing the steps for Moodle (D333): the list of universities (D39) has many of France's under the names from before they
merged. A student of PSL found no name to choose, so classmates wrote theirs each their own way and did not find one another, and
"PSL" in Moodle's first step found nothing, while `moodle.psl.eu` answers, open to apps, and lists the Paris School of AI, Dauphine,
the ENS and Mines among its courses. A name typed and not picked from the suggestions, easy to miss on a phone, was not
looked for at all. Status: fixed: thirteen universities added, each under the name and the domain of its own site; a short
name is enough ("PSL", "unibo") when it can only be one; five schools of PSL are looked for on its Moodle too; and what is
typed is looked for when the student leaves the field or taps "Find my Moodle". An address that hangs is no longer waited for
once another has answered: "Dauphine" went from eight seconds to one.

**268. "Change" did not change the timetable.** Severity: medium. Found on 2026-12-24 (D333): Connections' "Change", beside the
timetable, led to a part of Settings with one button, "Start next semester", which puts the plan, its exams and its reports
away. Whoever had started from their half-days could not bring their timetable without losing the plan. Status: fixed: a page
to bring it or change it, which keeps the rest.

**269. What was studied for an exam taken out of the plan stopped counting.** Severity: high. Found on 2026-12-24 by the test
of D333's change of timetable: the plan's history holds the sessions of its own topics, so when an exam was taken out, or a
course's topics were cut anew by a timetable, the sessions reported for them left the week's count, the hours and the
streak. The reports themselves were kept. Status: fixed: what was studied is kept beside the plan and counted once; the
next semester takes it along with the rest. A session never reported still goes with its exam, which may not have been the
student's. What had left before this does not come back.

**270. In French, lines that began with ":" or "?".** Severity: low. Found on 2026-12-24 reading the steps on a phone of 360
points: French puts a space before : ; ? ! and inside « », and the catalogue types it as a plain one, where a line may break.
Status: fixed on every page: the space keeps the mark to its word.

**271. "Active this week" counted eight days.** Severity: low. Found on 2026-12-25 when the list of students (D334) did not
add up to the dashboard's number: a visit is kept by its day, and the week went from the same weekday of the week before to
today, both counted; the month counted thirty-one days. Status: fixed on the dashboard and in `cps metrics`: today and the six
days, or the twenty-nine, before it.

**272. The owner's timetable was taken for ADE's.** Severity: medium, for the pilot. Found on 2026-12-25 by the owner, reading the
tutorial's answers: "at PSL we use Pegasus, would that be what you call ADE?" It is not. Pegasus is the students' portal of another
maker, Helvetius, and the export read since September ("Course, Grp: CM ., Salle: ...") is the one the owner had from their school. A
student of PSL, asked where their timetable is (D333), did not find it among the answers; and these documents said that a real export
of ADE had been read, which none has. Status: fixed: Pegasus is the first answer (D336), the documents say whose export it is, and the
reader's cases have one of each, ADE's made up from how schools name their classes there. No real ADE export has been read yet.

**273. Words hard to read where they stand on a page's sky.** Severity: medium; high for whoever chose Night sky. Found on 2026-12-25
before every theme came up by chance (D338). Appearance says that every theme and colour keeps text at 4.5:1 or more, and
`tests/test_palette.py` held it for the themes' colours on their pages and cards; no one had measured the words on the sky painted
behind them. `benchmarks/legible.mjs` photographs nine pages without their letters and sets each text against the pixels under
it, in the twelve themes and, where the sky is the hour's, at eleven hours: 110 kinds of text were under what they need, 30 of them on
Night sky, where the way back read at 2.4:1 and a button with a tint at 2.5:1; on Sky, and in the headers of Spark and
Evening, the secondary text at 3.5 to 4.4:1; in ten themes a session's time on its colour in the calendar (3.0 to 4.2:1), and in
all of them an hour half under the line of now. Status: fixed, and none is left. The lights of the two skies that fill a page are weaker, and the secondary text
stronger, by what a test works out for the hundred skies of the day; a tint lies on a card's colour wherever its button stands; the
words beside a title take more of the title's ink; an hour that the line of now would cover is hidden. The word "Level" on a crest wore a
card's grey on its dark field, and wears the metal's.

**274. The night asked for another icon of an app already installed.** Severity: low. Found on 2026-12-25 reading Google's page on how
Chrome changes an installed icon since version 144, for D339. Where Appearance follows the device, the page asked for the graphite icon
while the device was dark and for the white one by day (D74): what was meant for the moment of installing went on after it, and to an
up-to-date Chrome another icon is an update to offer, so its menu would have had one to review every evening and every
morning. Not seen on a device: read in the page's words and in the app's code. Status: fixed: the device remembers the side it installed,
and only a side or a colour the student chooses asks for another (`tests/icon_scenes.mjs`).

**275. From the gift to the start, the whole front page ran by.** Severity: low, on the first tap of whoever comes from the class's
message. Found on 2026-12-25 going through a newcomer's path on a phone before that message was sent: "Plan my exams" on /new opens the
front page at its start, and since the page's anchors glide (D30) it opened at the top and ran through 14,000 px, 1.5 seconds of
pictures and words, before it stopped. Status: fixed: a page opens where its link says, and glides only between its own anchors once it
has arrived.

**276. A button's words were asked of the server as an address.** Severity: low. Found the same day, on Moodle's step of the first run:
three seconds after it opened, the page asked for "/start/Reading your courses on Moodle…" and got a 404. The buttons that read
a timetable or Moodle (D333) kept what they say meanwhile in `data-reading`, where a plan's script finds the address that tells how far
the files are. It stopped at the first refusal, and nothing was seen by the student. Status: fixed: the words have a name of
their own (`data-while`).

**277. A list of a class's marks could be read as lecture notes.** Severity: high, other people's personal data. Found on 2026-12-25
trying the reading of a course on real course pages, with their student's key and at their request. A course page can hold a file of a
test's marks, name by name. The app left such a file out of the course's materials, by its section's name, but its reader took the
list of what to download before that: the file was downloaded each time it changed, its text kept with the plan as a lecture's,
pictures cut from it as from any PDF, and, with AI on, its text sent with the course's to make the study plan. No page showed anything
of it, as far as could be seen. Status: fixed. A section, an activity or a file whose name says marks, results of a test or a list of
students, in seven languages, is never downloaded (`coursepages.of_people`); one whose name says nothing is told by its lines, most of
them people (`coursefiles.of_class`), and dropped once read, before anything is kept, cut or sent; and what an earlier release kept is
deleted when the server starts (`service.forget_class_lists`), from the server's daily copies as they expire. The rule on lines finds the
one list among 178 real files and none in 113 public lecture PDFs. A list of names alone in small letters, with no marks and no
addresses, under a name that says nothing, is not told from a list of topics.

**278. On real courses, the plan's topics said little and some weeks were wrong.** Severity: high, for what the app is for. Found the
same day, on the first real courses read, seven of them and 178 files. *Weeks*: lectures put on Moodle together, after they were given,
were all in one week, and the weeks they had been given in said an exercise sheet's name, though the course's syllabus has its calendar, class by
class; where files are put there after the class, each lecture was a week late. *Names*: "cm 09-students", "Econ_AI_03", "Lecture 12 · of
Deep Learning 1", "Slides S1 · Nov", though every one of those files opens with its title; no topic had its points. *Not topics*: books,
articles, the syllabus, solved sheets and tutorials were listed among the lectures. *Missing*: lectures of just over 10 MB, the limit for a
student's own notes, were in no week, with nothing said. The made-up courses these rules were tried on (AUDIT 231, 232) had one lecture a week, put
there each week, with its title in its name. Status: fixed (DECISIONS.md D340): on the same files each lecture falls on the week of the
course's own calendar, every numbered lecture says its title, and the large ones are in their weeks.

**279. On real files, words were read with letters missing, and the game on the lectures asked some odd things.** Severity: high for the
words, which the cards, the tutor and the plan read; medium for the game. Found the same day, on the same files, looking at what the
game cuts out of them. *Letters*: LaTeX draws "fi", "fl", "ff", "ffi" and "ffl" as one sign, and in a PDF whose font does not name its signs
the word came out as "de nition", "coe cient", "con dence": in 22 of the 178 texts, one whole course's. *Titles*: of 281 slides asked by
their title, 79 had another: the line chosen was the tallest, and an index or a sum makes a line of the text tall; a title over two lines
was cut at the first; words ran together or came apart.
*Not questions*: 17 pieces were of the courses' own papers ("By the end of the course, students will be able to"); empty frames to fill in
during the lecture, theorems in their boxes and loose formulas passed for figures; two columns of a table were read across; on a scanned
book, words a machine had misread ("IfQo"). *Twice*: a lecture's students' copy and its solutions, or its annotated copy, were two lectures
with the same questions. *Lost*: a graph like another forty pages before took its place, as if a slide were building up. *Left behind*:
a file cut again by better rules kept the pieces only the old ones had made, and a "no use" went to the piece with its number. Status: fixed
(DECISIONS.md D342), the texts kept from before mended when the server starts (`service.mend_texts`), the files cut again by the new rules.
On those files 314 words are whole again, none of them wrong, and the signs of the formulas are left as they were
(`tests/test_game_material.py`, on made-up files in five languages).

**280. In a course's forecast, all the weeks before the plan began weighed as one.** Severity: medium. What was taught before a plan starts is
one topic (docs/METHOD.md §7), and a course's recall was the mean of its topics: a plan begun in November counted eight weeks of lectures as
much as each week after them. Found building D343, where one lecture missed of a course begun after its lectures was half of the course, and
"Stopping today" said about 15 %. Status: fixed: a topic counts for the weeks it stands for, in the course's page, the forecast of the exams and
the recall predicted against the mark (`service._mean_recall`, `tests/test_missed_lectures.py`). Forecasts of plans begun mid-semester move by a
few points.

**281. Focus on a session about an earlier week showed this week's files.** Severity: medium. A self-test on the week of 2 November, started in
December, had December's slides beside it, and December's study plan. Found the same day, starting focus on a lecture to catch up on. Status:
fixed: the files and the plan are those of the session's own week, whose name stands over them (`service.focus_view`,
`tests/test_missed_lectures.py`).

**282. "From now to the exam, in 1 days".** Severity: low. On a session's page the day before the exam, in four languages. Found the same day, on a
plan begun a week before the exams. Status: fixed.

**283. A plan begun after the lectures promised about 100 % on two or three self-tests a course.** Severity: high, for whoever starts then. What
was taught before a plan was one topic, and a self-test on it was taken for a recall of it all: begun on 25 December at 15 hours a week, the
sample semester had 17 self-tests for 66 weeks of lectures, 32 of which none of them went over, and the app said its student would recall 100 %.
Counted week by week the memory model gives 81 % (`benchmarks/late_start.py`). Found on 2026-12-25, answering the owner's question of how the
plan of whoever starts after the lectures would change. Status: fixed (DECISIONS.md D344): those weeks are the plan's topics, two to a session,
the forecast is theirs, and what the plan has no time for is said. Plans made before say less than they did, and are more often right
(`tests/test_behind.py`).

**284. "Intense" was "Normal" under another name.** Severity: high, close to the exams. The first plan's third pace is three sessions a day, but the
week's limit stayed at the 15 hours of two: begun on 11 January, with exams from the 25th, it had as many sessions as "Normal" and left 38 of the
66 weeks of lectures without a self-test, against 40, and where the two were the same the page said that for now the plan needed no more. Found
on 2026-12-25, rehearsing the first run of a student whose exams are in January. Status: fixed (DECISIONS.md D344): a pace has the hours a week
its sessions take, up to 27 for three a day, and the page says so; "needs no more" is said only when no week is left out
(`tests/test_first_plan.py`, `benchmarks/late_start.py --paces`).

**285. The game on the lectures' pictures had become Fill the gap.** Severity: medium. Since D327 the course's definitions and theorems, a word
hidden, were asked in the game on its figures; most courses have few figures that can be cut, so a round was ten definitions. Found by the owner on
2026-12-25. Status: fixed (DECISIONS.md D345): the definitions are in Fill the gap, and Pictures has the lectures' own graphs and the app's
drawings (`tests/test_pictures.py`, `tests/test_drawings.py`).

**286. "11.7 s" in Italian, French and Spanish.** Severity: low. The games' seconds were written by the script with an English point. Found looking
at a round's end in Italian. Status: fixed (`static/play.js`, `tenths`).

**287. Drawings of mathematics for lectures of history and of the eye.** Severity: medium. Pictures chose its drawings by the words of a lecture, and
some words are of several subjects: tried on 64 public files of law, history, biology, economics, neuroscience and twelve more subjects, in four
languages, a lecture on the Italian State's "discontinuità" was given a function's jump, one on the retina's "receptive fields" a convolution, one
of genetics, on the "product rule", a derivative. Found on 2026-12-25, before it was published, trying the games on other subjects than ours.
Status: fixed: a word another subject says too counts only where the lecture, or its course's name, is of mathematics, statistics or computing
(`drawings.reading`, `drawings.terms`; `tests/test_drawings.py`). Of those files two still get one, on distributions and on standard deviations,
which they speak of; the 31 of 40 of mathematics and computing keep theirs (`benchmarks/lecture_pieces.py --drawings`, with `--others`).

**288. "La c´ elula": accents apart from their letters.** Severity: low. A PDF made with TeX's old fonts draws an accent and its letter as two
signs, and its text was read as "c´ elula", "th´ eorie", "perch` e": no word of it was found in a list, nor could be asked in a game. Found on
2026-12-25, reading public lectures in Spanish and French for DECISIONS.md D346. Status: fixed: where a page does it more than twice inside words, each
accent goes back on its letter (`pdftext.accented`); an accent typed for an apostrophe ("l´uomo") and a formula's hat are left alone
(`tests/test_facts.py`).

**289. "Only its flag is seen in Community", of an avatar that is.** Severity: medium. Under the avatar's maker the page said that the drawing is
shown on the student's own pages only. Since D153 (2026-11-19) it stands on what they post in Community, and on their profile there, as the owner
asked; the sentence had stayed. Found on 2026-12-25, writing the new maker (DECISIONS.md D351). Status: fixed: the page says where it is seen, and that
without a handle nobody else sees it (`tests/test_avatar.py`).

**290. A Moodle's names with their HTML codes, and in every language at once.** Severity: medium. Moodle's web service gives a name as HTML, and in
every language its teacher wrote it in, where Moodle's page shows one: a course's sections and activities came with their codes (`Groups &amp; rings`),
as its site's name did, and `{mlang en}Rings{mlang}{mlang fr}Anneaux{mlang}` whole, in the plan, the materials and the games (the courses' own names had
been cleaned of the codes alone, AUDIT 181). With Moodle's own filter for languages, off by default for a web service, names came with their languages in
a row ("AlgebraAlgèbre"), which matched no course of the plan. And of a student in more than eighty courses, the last of the alphabet were dropped,
whatever their year. Found on 2026-12-25, trying shapes of Moodle other than the owner's. Status: fixed: names are read as the page shows them, in the
student's language where they are in several (`coursepages.as_shown`); the list of courses is asked with the site's filters on, and a course's contents
again where a text of theirs is in two languages; the latest eighty courses are kept (`tests/test_generality.py`, `tests/test_moodle_fast.py`).

**291. A PDF given for a timetable was answered in a parser's words.** Severity: high for a new student. A file that is not a calendar, a PDF of the
timetable, a screenshot, a page saved from the browser, was refused with "the calendar file could not be read (Content line could not be parsed into
parts: '%PDF-1.7 …'); export it again as .ics": in English whatever the language, with a piece of the file in it, on the first screen of the app. Found on
2026-12-25, trying at that question what a class may give it. Status: fixed: the refusal says what the file is, a PDF, a picture, something else or a
calendar cut short, and what the app needs, in the student's language (`tests/test_brought.py`).

**292. A file chosen after a refused link was not read.** Severity: high for a new student. When a timetable's site refuses the app, its address stays in
the field, and the same answer takes a file ("A file came instead? Choose it"): the file was sent and the address read again, so the same refusal came back
however often it was chosen. The refusal also said "These steps give the right address", which the student may have had already. Found on 2026-12-25,
walking that way with a site that answers 403. Status: fixed: a chosen file is read before the address beside it, and where the site let the app read
nothing the refusal says to open the address on a computer and choose the file it gives, in any system's answer (`tests/test_brought.py`).

**293. "Which figure is it? How precise", and the answer was the cover's drawing.** Severity: high for the game. Since D308 a slide's title was the name of
whatever stood on it: on the cover a stock drawing of a teacher, on others an empty frame of dashes, a paragraph in a box with a highlighter's strokes, a
page of handwriting, a statue. Pictures asked which of those was the title's, and offered them as the other answers. Found by the owner on 2026-12-25, with
two questions nobody could answer. On the 104 public lectures of `benchmarks/lecture_pieces.py` still there, 558 figures had a name; laid out under it and
judged by eye, of the first 288 of them 144 showed nothing of what it said. Status: fixed: without a caption of its own, a figure has to be seen drawn: once
its words, its frames and its axes are taken out of the picture, a line that goes across it is left, or a graph's points (`figures._seen`). Sentences,
handwriting and what stands on the first two slides of a deck are none; a title that says only what kind of slide it is ("Examples", "Recap") names none; a
picture put on a slide takes its title's name only if it has axes. Of the same files 406 figures are left where there were 685, and 264 have a name: by eye 25
of them still show little of it (`--sheet=page.html` lays them out, for anyone to judge). Files cut before are cut again when the game is opened or as the
server goes round; until then their figures are asked only by the words written in them (`tests/test_game_material.py`).

**294. A test failed on the stroke of midnight.** Severity: low, tests only. The scenes of the phone's worker (`tests/worker_scenes.mjs`) moved the machine's own
clock a minute on, so a run within a minute of midnight found its copies made "yesterday", which the worker rightly does not show. Found on 2026-12-26, when a
pull request's checks ran at 00:00; the same with the clock set to 23:59:30, seven of the scenes wrong. Status: fixed: their day begins at noon.

**295. "Matière : Algèbre 3" was a course called "Matière".** Severity: high for whoever has such a timetable. A class's course is the first field of its title,
so where a portal labels its fields ("Matière : …", "Insegnamento: …", "Kurs: …"), puts the student's year first ("L3 - Algèbre 3 - CM") or the name of the
programme ("M1 Data - Optimisation - CM"), every class of the semester was of one course. A kind of class written out or numbered left its rest: "Cours magistral
Algèbre 3" was "magistral Algèbre 3", "TD 4 - Algèbre 3" was "4", "[TD] Algèbre 3" another course than "[CM] Algèbre 3". Found on 2026-12-26, writing for the
owner how a title is read and trying one more; then reading how open projects that mend such exports for themselves quote them: one portal writes "CM" for
every class and the course in the description, one school's exams are "ABC-1102 - CTRL", and "Contrôle continu - Latin" was an exam of a course called
"continu". Status: fixed: labels in five languages, before a colon; kinds written out, numbered or in square brackets; a group or a room at the end; a field
that is only a year or a class's number, passed over while another names a course (`calendar_io.course_of`); the first words of a timetable's titles, where
eight in ten begin with them and four courses or more come back after them (`_programme`); and the description, where the titles name no course or one
(`_told_beside`). Ten more shapes, four as those projects quote them and six made up, and 24 titles in `tests/test_generality.py`. On the sample timetables
nothing is read otherwise.

**296. A line's planned work stayed where the line had been.** Severity: medium. On the to-do page's board (D202) a card dropped on another day took the day, and
the task planned for it kept the old one: the list said Monday and the plan worked for Friday; a reminder at an hour stayed on the old day too. A line emptied
to remove it left its task in the plan, where the bin takes both. Found on 2026-12-26, giving a line its day in a tap (D355). Status: fixed:
`plan_mind_item` takes the task's deadline and the reminder with the day, `edit_todo` removes an emptied line as the bin does.

**297. A line's menu under a drawing of two people.** Severity: medium, for who is in a study group. "Send to «group»" (D204) was a panel of its own, opened on
the same spot as the rest of the line's menu, with its icon as wide as the panel: moving a line, or making it a note, could not be reached. Found on
2026-12-26 in a picture of the page. Status: fixed: one menu, the icon at the size of its words.

**298. A line with bold in it went back to its old words.** Severity: low. The words of a line with **bold** or `code` are drawn over its field (D202), and the
drawing was the page's from when it was loaded: a line changed showed what it had said before, until the page was opened again; what had been written was
kept. Found on 2026-12-26, reading the page's script. Status: fixed: a line is put in place again after each change (D355).

**299. A tap on a field of several lines enlarged the page on an iPhone.** Severity: medium, for who studies on one. Safari on an iPhone enlarges the page
when a field's letters are under 16 px, and leaves it enlarged; the app's phone styles kept fields of one line and menus at 16 px, not those of several: the
topics of a course, a text to make cards from, a comment, at 14.7 or 15 px. Found on 2026-12-26, measuring the new to-do lines before they went online.
Status: fixed: every field a phone types in is at 16 px or more, looked at in Chromium at 393 px; the enlarging itself is Safari's, and was not seen here.

**300. On a weekend the only way to start was now.** Severity: medium, for who comes on a day without sessions. The last step of the first run offers the
plan's moments of today and of tomorrow (D227); with none on either, as on the Saturday after Christmas with the sessions from Monday, "Start now, 25 minutes" was
the one choice, already taken, and "Not now" was small letters under a paragraph. Found by the owner on 2026-12-26, on their own first plan. Status: fixed: the
plan's next session is offered on its day, and it is the one the page opens on (D356).

**301. With "Surprise me", each answer in Fill the gap was another look.** Severity: high for whoever has it on. The script that draws a look listens to the
whole page for the button "Draw another" (D349), which it knew by an attribute, `data-draw`; the round of Fill the gap had one of the same name since D307, an
address that no script ever read. So every tap in a round drew another theme and another colour, where the look is to stay until the app is opened again (D338).
Found by the owner on 2026-12-26, playing: the tests opened, left and came back to pages, and tapped nothing. Status: fixed: the button has a name of its own,
the game's unused one is gone, a scene of taps in `tests/surprise_scenes.mjs` and a test that one button of one page has the name. The six games were played
through in Chromium with it on, five of them at a phone's size too: the look stays.

**302. A sentence of a slide was asked as its title.** Severity: medium. Fill the gap hides a slide's title and asks for it. In the owner's round of 2026-12-26
the first line of the slide's text was hidden instead, and the right answer was that line up to an open bracket, among three real titles. That slide was cut
by the first rules, which took the tallest line for the title, so one with a hat or a sum in it; they read letters since (AUDIT 279), but what they had cut stayed
for a file not read again since. Looking for the same on public decks found it under today's rules too: a title over several slides that counts them,
"(1)", "(2)", "(3)", passed for a page's head with the page's own number, and the first line of the text was taken in its place; and two slides of one series
were asked one against the other. Status: fixed: what the first rules cut of slides is not asked; a page's number is one of a count that runs through the
document; a title is asked without its count, in four languages' ways of writing it ("(2/3)", "(cont'd)", "(suite)", "(segue)"); a line that leaves a bracket
open is no title; and titles that say nothing of their slide ("Examples", "What is new today") are no longer asked nor offered. Every file is cut again as its
course is looked at (`tests/test_game_material.py`).

**303. An empty timetable ended the way in.** Severity: high, for who comes in the holidays. A calendar with no class in it, as a school's can be between two
semesters, was answered "No class was found in it. Bring it again": the same calendar, as empty. The exams' fields were on the same page, and nothing said
that they were enough; a timetable whose lectures are over was sent back in the same way. Found on 2026-12-26 in the counts of what new students bring (D353),
from the reason of one that did not go. Status: fixed: the page says that in the holidays a timetable can be empty and that the exams, below, are enough for a
plan, or are what counts now; and the way in begins with the exams (D357; `tests/test_plan_first.py`).

**304. A day already past was refused in English, whatever the language.** Severity: low. "the exam for 'Statistics' (2026-12-20 09:00) is not after the start of
the plan" was the planner's own sentence, on a French page too; and a date on the first of a month was "1 janvier", which French writes "1er janvier". Found on
2026-12-26, giving the first question odd answers (D357). Status: fixed: the sentence is in the four languages, says the exam's day and the first day that
would do, and the field offers no day before tomorrow.

**305. A norm was drawn as an absolute value.** Severity: medium, for who studies mathematics. LaTeX's `\|x\|`, two bars, came out |x|, on cards, in games and in
summaries: "$\|x\|$ or $|x|$?" had two answers alike. Found on 2026-12-26 in a picture of a question on strong convexity. Status: fixed: the two bars, by
sign or by name (`\Vert`, `\lVert`, `\left\|`), as wide as those typed (`tests/test_formula_gap.py`).

**306. The models read the first pages of a lecture.** Severity: high. A plan keeps the first 12,000 characters of each file read from Moodle, enough to say what
it is about (D208); the class's cards, its summaries and their quiz (D260, D263, D271) were made from the same text, and docs/LIMITS.md alone said it. Of 26 public slide
decks 21 are longer, and 60 % of all their text was never read; of ten sets of notes, 94 % (`benchmarks/lecture_pieces.py --read`). And Settings said of what is sent
to Anthropic "Nothing else", with the text of a course's files not in its list, though the privacy page had it. Found on 2026-12-26, looking for why the games came
out badly (D360). Status: fixed: a file is read to its end and kept whole, once for everybody who has it; courses read before are read again, once, as the server or
their student comes by, their plan left as it is; Settings names the files.

**307. After a wrong answer the way on was under the phone's bar.** Severity: medium, for who plays on a phone. The page brought "Next" to the edge of the
screen, where the floating bar covers it (D331): of 96 wrong answers given on purpose in five rounds, at 393 × 852 and at 375 × 620, it could not be tapped after 22,
and after 16 the next question began above the screen's top. A "why" under every question (D360) makes both likelier. Found on 2026-12-26 in a picture of one.
Status: fixed: it stops above the bar, and the next question stands where the last one did; of the same 96, none (Chromium).

**308. The app's own address said nothing in a chat.** Severity: medium, for who is sent it. WhatsApp and the others show a link with the title, the sentence and the
picture its page gives them (Open Graph). What's new, the guide, a class's link and a shared session gave theirs; the front page and the first question (D357), the two
addresses the app is passed around with, in a class's chat, a video or a page to print, gave nothing, and came out as a bare address. Found on 2026-12-26, looking at
the link of a message for a class. Status: fixed: both give their own heading, a sentence and a picture of three exams and the plan they make, taken from the app in
each language (`SHOTS=link node benchmarks/landing_shots.mjs`); one macro writes these lines for all six pages; a plan's pages still give none
(`tests/test_landing.py`). Read by the tests as a chat app would read it; not seen in WhatsApp itself.

**309. An Italian timetable was half read, and which test it is passed for its course.** Severity: medium, for who studies in Italy. A midterm called "esonero",
"parziale" or "compitino" was no exam at all, nor was "Scritto Fisica 1"; "Prova scritta Analisi 1" was an exam of a course called "scritta Analisi 1", "I appello
Fisica" of "I Fisica", with none of its lectures; and "(Canale A-L)", "Turno 1", "Modulo 2" or "(cod. 12345)" made two courses of one. The number of a test was read as
badly elsewhere: "1er partiel Algèbre", "First midterm Calculus II", "Segundo parcial de Física II". Found on 2026-12-27, trying titles as they are written in Italy
(D363). Status: fixed: those words are known, a class's half of the alphabet, shift, module and code are no part of its course, and first, second or a Roman
number is the test's own unless it can only be the course's, "Analysis II Klausur" (`tests/test_generality.py`, in five languages). "Laboratorio di Fisica"
is still read as Fisica's laboratory, right at most universities and wrong where it is a course of its own.

**310. A broken address stopped the page it was typed on.** Severity: high for whoever typed one, which nobody is known to have done. Python's `urlsplit` stops with an error at
what cannot be an address, "https://[x" or a port of 99999, and so does the search of a host with an empty part in its name. Pasted as a timetable's link, each
was the app's error page in place of a sentence; written in a line of the to-do, as a Markdown link around a DOI can be, it shut the to-do's page for good, since
the page that shows the line is the one that takes it away. Found on 2026-12-27, trying odd addresses on the readers of D363. Status: fixed: every address that a student
types, or that a course's page holds, is taken apart in one way that answers "no address" (`sources.parts_of`), and the page says so
(`tests/test_sources.py`, `tests/test_todo.py`, `tests/test_bring.py`).

**311. On an iPhone the bar stood halfway up the screen.** Severity: high. The owner's picture of 2026-12-27, in the app on the home screen, "when scrolling up": the bar 336 points too
high, which is the height of the iPhone's keyboard. Since iOS 26 WebKit may go on taking the keyboard's height off the screen after it has closed, on that page and on those
opened after it (<https://bugs.webkit.org/show_bug.cgi?id=297779>, <https://developer.apple.com/forums/thread/800125>; reported again in iOS 27, where a page loaded again does not cure
it). Nothing in the app was wrong by itself, and nothing in it was ready for that. Status: worked around, in three steps (`static/keyboard.js`): while words are typed the bar is away; once
the keyboard has gone the page is scrolled by a pixel and back and the bar laid out again, which makes the phone measure its screen; and if its numbers still say so, the bar
is moved down by what is missing. Played in Chromium with the numbers an iPhone gives, and its arithmetic held by `tests/test_keyboard.py`; **not seen on an iPhone**, which is the owner's to say.

**312. The front page's neuron moved in jerks on an iPhone.** Severity: medium. The owner, with a picture of 2026-12-27, its battery yellow: a phone that saves power gives a script
thirty frames a second, and its timers a beat of their own. The page painted its neurons again at each frame, asked for by a timer, and moved the signal of its axon from the
scroll, painting a drawing as large as the band each time. Played in Chromium with frames and timers given that way, an estimate of what the phone does: the neurons were painted 20 times a
second and the signal moved 16 times, on a page that scrolls at 60. Status: fixed: neither is painted by the script any more; both are opacity and transform handed over whole, which the
device moves by itself, and with the page's own thread held for a second and a half 59 to 60 pictures a second go on being drawn (Chromium). The signal therefore goes
down by itself as a band is reached, and no longer follows the finger (D367). Neurons also passed behind the words of the last band on a phone: they are rubbed out there, and behind the first
heading. Held by `tests/test_landing.py`; **not seen on an iPhone**, which is the owner's to say. The places of the focus band are still painted frame by frame.

**313. A student's day of lectures was used up by what they had not asked for.** Severity: high, for it shut the games on the evening a student studies. The owner's picture of 2026-12-27:
Quiz on a lecture never written, "You had many lectures written today: this one can be tomorrow". Eight a day were allowed, and every call of that part in the ledger was
counted: the latest lectures of each course, which the server has written on its own as it reads Moodle and with six or eight courses can be eight before the student opens
a game, and every call that had failed, by a slow answer or an overloaded model. And eight is itself fewer than one course has, the week before its exam. Found by
reading the code; the server's own ledger was not looked at, so which of these used up the owner's day is not known. Status: fixed: only what a student's playing had written, and was
written, counts, and past it the lecture is written all the same, by a smaller model (D368). Twenty lectures asked for in a row in one day are all written
(`tests/test_writers_ladder.py`, with stand-in models).

**314. A week's summary showed "\xrightarrowdN(0, 1)".** Severity: medium: the one formula the point was about could not be read. The owner's picture of 2026-12-29. The reader of LaTeX did not
know arrows with words over them, nor `\overset`, `\underbrace` and a few signs, and a command it does not know is shown as typed. Status: fixed for these
(`tests/test_formula_gap.py`), in what was already written too, for formulas are drawn when they are shown. Another command unknown to it would still be shown as typed.

**315. A climb of the league went by without a word.** Severity: low. The owner, on the Monday they reached Silver: "i received no animation of climbing up to silver league". The climb was a card on Today,
shown only when nothing else had Today's one place for a message, and on three days alone. Status: fixed: it is announced as a badge is, with its emblem, sound and confetti, once, on the
first page opened of Today, Progress or You (`tests/test_crests.py`).

**316. Settings did not say that Spark is told how the student studies.** Severity: medium, for it is what somebody reads before turning AI on. Since D382 the answers to the six questions go with a message to Spark; the privacy page said so, the sentence beside
the switch in Settings did not, nor the one Spark says where it asks for the yes. Found while adding the to-dos and the projects to both (D383), a gap of the same kind as AUDIT 306. Status: fixed in the four languages; `tests/test_spark_talk.py` now holds the three to what is sent of the open work.

**317. A new chat with Spark could begin with the old chat's answer.** Severity: low. "New chat" tapped while Spark was writing emptied the page, then the answer it had stopped was kept as the first turn of the new conversation, seen at the next page and sent with
the next message. And an answer that failed, with no word said, was kept as an empty one of Spark's. Found by reading `spark.js` for D384. Status: fixed: an answer is kept only in the conversation it was asked in, and only if something was said. Tried in Chromium with a
stand-in for the model that writes slowly; no test of the suite runs the page's script.

**318. "14 de mayo de 2027" was not read as a day.** Severity: medium for who studies in Spanish or Portuguese: a session named with its date in a course's materials (D174) got no week from it. Found by trying the deadlines of D385 as each country writes them.
Status: fixed in `syllabus.day_in`; Spanish and Portuguese are among the cases of `tests/test_generality.py`.

**319. Of a file a message named, Spark was given the first 12,000 characters, and did not know.** Severity: high for who asks about the end of a lecture: the text kept for the study plan is a file's first pages (`studyplan.TEXT_PER_FILE`), the whole one is kept
apart since D360, and Spark read the first. It could say "this is not in your slides" of what was on slide 40. The lecture on the screen was given whole. Found by reading the code for D386. Status: fixed: the whole text is searched, what is left out is marked and said
(`tests/test_passages.py`).

**320. The text Anki exports was refused, on the page that asks for it.** Severity: high for who comes with a deck. The page of the flashcards says that a paste may come from "Anki's text export";
since version 2.1.54 that text starts with lines on how it is written (`#separator:tab`), and `parse_paste` stopped at the first of them, "line 1: no answer". The HTML would have been kept as
typed. The tests pasted a text made by hand, never one Anki had written. Found for D391 by exporting a deck with Anki 26.11 and pasting it. Status: fixed, `anki.read_text`; `tests/test_anki.py` has
Anki's own text, with every column its window offers.

**321. On a phone the cards ticked were given nothing to do.** Severity: medium. A card ticked on a course's list shows a bar with "Move" and "Delete", which stayed at the bottom of the screen;
since the buttons of long forms were put where their form ends (900 px and less), this one was at the end of the list, many screens below the tick. Found by looking at a deck of 1,900 cards at
phone size. Status: fixed, in sight over the tab bar while a card is ticked.

**322. The words of a week's summary were headed "Condizioni".** Severity: low, on a page read by every student of a course. The list of terms under a week's summary had for its heading the same English word
as the footer's Terms of use, and a word marked for translation has one translation: in Italian, French and Spanish the glossary was called "Condizioni", "Conditions", "Condiciones". Seen in a
picture of the page in Italian. Status: fixed, a sentence of its own ("Key terms"); held by `tests/test_i18n.py`.

**323. Italian had two words for a course's topic.** Severity: low. "Temi" in 40 sentences, "argomenti" in all the others, at times on the same page, while a "tema" is also a look of the app: "Temi salvati"
could be either. Found with 322. Status: fixed, "argomento" everywhere, and "tema" for a look alone; held by `tests/test_i18n.py`.

**324. Four small things after ten updates in a day.** Severity: low. Every page measured again (`benchmarks/spaces.mjs`, in four languages; `legible.mjs`) and walked as a student does: the sharing page was
6 px wider than a phone's screen, so it slid sideways (D376); the back button of What's new touched the bar at the top; a link to the front page's exam fields left their title behind that bar (D378); and the
demo's students, with weeks of sessions behind them, read "Your first day" once the day's sessions were over. Status: fixed. No page is wider than its screen or has something behind a bar, 145 pages at
two sizes in four languages; "Your first day" is held by `tests/test_showcase.py`.

**325. A mock exam was offered, then refused.** Severity: medium, for who studies without AI. The page listed every course with lectures; with AI off, or on a server without it, and no question written yet
by a classmate, "Start" answered "There are no open questions for this course yet". Found on the demo. Status: fixed: the courses offered are those a paper can be made of now, and where there is none the
page says why, with the way to turn AI on where it can be (`tests/test_mock_exam.py`).

**326. A test failed by chance, and kept three updates off the server.** Severity: medium: nothing was wrong with the app, and what was merged between 13:47 and 14:42 UTC on 2026-12-30 (D388 to D391) did not go
online. The test that nothing of a conversation with Spark is kept looked for the name "Zoe" in every byte the server stores, where there are keys of random letters: in one of the six jobs of that
run they held those three letters. Found in the job's log. Status: fixed: it looks for "friend Zoe", which no key can hold, and `tests/test_own_calendar.py`, which looked for the same name, does too. The
other tests that read the stored bytes look for seven letters or more.

**327. A request that did not say how long it was went past every bound.** Severity: medium, never seen used. The pages compared the length a request declares with what they take; one that declares none
(`Transfer-Encoding: chunked`) was read whole into the memory of the one process everybody shares, on the sign-in too, where nobody has signed in yet: 200 MB sent that way to a local server took it from 99
to 281 MB. Found re-reading the day's changes. Status: fixed: before any page sees it, a request that says too much is refused unread, and one that says nothing is read as far as the longest upload and no
further (`cps.web.limits.Bounded`, `tests/test_bounds.py`); the same 200 MB leave the server at 100 MB.

**328. A text made to be slow held the server, or made the page fall.** Severity: medium, never seen used. A few thousand marks left open took the readers of a text a time that grew as the square or the
cube of its length, while everybody else waits: `(` in a formula of 5,000 characters more than a second, `{{c1::` in a side of an Anki deck of 4,900 thirteen, `\begin{a}` and `\[` in notes of
20,000 one. A post of `\frac{}` repeated went deeper than Python allows, and the page of whoever saw it answered 500. And a course file with nothing but spaces in it stopped Spark's answer. Found with
texts made for it, at every reader of what a student can write. Status: fixed: a mark is looked for once, brackets are paired once, a gap or a style ends where the next begins, a formula deeper than 80
groups is shown as its signs, and a pasted deck is read as far as 20,000 lines, ten times the cards one student keeps. 450,000 random texts and 180,000 random formulas come out as before
(`tests/test_slow_texts.py`).

**329. A refusal lost its reason, and one question let itself be answered wrong.** Severity: medium. The owner, on "Where do you need a good mark the most?" with four courses turned on: "non funziona". The
question takes one course or two; the page let any number be turned on, the server refused, and the page said "That did not work. Try again." The reason was in the answer, "Choose one course, or two.", but
the script that sends a form without leaving its page looked for it only where a page keeps its own alerts, not on the page that says why something was not done: every such refusal, some fifty in the
app, came out without its reason. Found from the owner's screenshot. Status: fixed: the reason is read there too, and a third course turned on turns the first one off (`tests/test_yours.py`; tried in
Chromium as the owner did).

**330. The glass made the app slow.** Severity: high, for everybody, for the hours between D394 going online and this. The owner, that evening: "the app is considerably slower, we need it faster". What had been
tested was what the style sheet says, not what it costs a device. Measured since with `WORK=laptop node benchmarks/page_cost.mjs`: milliseconds of processor, the middle one of five, the three versions one
after the other on one machine.

| | Today: arrives | mouse across it | scrolled | Calendar: arrives | mouse across it | scrolled |
|---|---|---|---|---|---|---|
| before the glass | 700 | 580 | 380 | 540 | 890 | 410 |
| the first glass | 2,690 | 9,510 | 1,990 | 2,110 | 3,470 | 2,250 |
| now | 980 | 630 | 350 | 630 | 1,020 | 450 |

Four causes. The look's lights, a sheet larger than the screen, drifted for six seconds after every touch, and the whole page was put together again at each frame. The light in a pane followed the mouse by
painting the pane again at every step. A pane was two gradients as large as itself and seven shadows, on every card of every page. And on a laptop each step of a scroll set a value on the whole
page, which restyled all of it. Status: fixed. What is as large as the screen stands still, one sheet that lets nothing through; a pane is one flat colour with light at two of its corners and one soft
shadow; the light comes where one touches or clicks, moved and never painted again; the scroll speaks to the bar alone. Held by `tests/test_tinted_glass.py`. The machine that measures has no graphics card:
the versions can be compared, an iPhone's own time was not measured. A device that had found the first glass too heavy, and turned it off by itself, measures this one afresh.

**331. What the glass uncovered.** Severity: low, all of it in sight. From the owner's pictures: on Today, on a laptop, the row of courses with a test ran past its column and under the next one's cards; on the
front page, the look's two small things in glass were stretched over a whole band, a blur with the words on it; in the games, courses' names that took two rows lay in one groove made for a row. Found
looking again: in the calendar the words of the hours were read through the names of the days, at the top, as Chromium does not blur what a scroller passes under its own sticky parts; "Play" beside a
friend's round stood in the middle of its row; and one picture named in the style sheet for the Star look by night was not there. Status: fixed; that every picture a style sheet names is there is held by
`tests/test_design.py`.

**332. Today slid sideways on a phone, and no measure had seen it.** Severity: low, for who had a test within two weeks or a project: the row of tabs for them (D375) reached 16 px past its page on each side, where
a phone's page stands 10 px from the screen, so the whole page was 6 px wider than the screen. The measure that finds such pages (`benchmarks/spaces.mjs`) had walked every page of the demo that day (324), where
nobody was preparing anything, so the row was never there. Found looking at Spark's sheet, whose last line touched the foot of the screen. And under You, "Your story" touched the card over it; in Focus
the row of places went 3 px past its card and cut the ring round the chosen one. Status: fixed; the demo's student now prepares a presentation nine days away, so that the row is there to be measured
(`tests/test_showcase.py`): 153 pages at two sizes, none wider than its screen.

**333. Two things drawn as before the glass, or by mistake.** Severity: low, in sight. The owner, on an iPhone, of two pictures: "graphic mismatch problem here", "same here". In Courses, The semester, the
column of the courses' names stood still while the weeks passed under it, on a flat ground of its own that hid them: on a pane of glass, a dark box; the weeks' days passed over it, and it took a quarter of
a phone. And on Today, Spark's answer in the Community lay over the buttons under it, cut by the edge of its card: his line under the bar (D374) had been given, on 30 December, the name his answers have in
the feed since D290, and with it they were fixed to the screen. Every other name used twice in the sheets was read: this was the only one that meant two things. Status: fixed; a course's name stands over
its own weeks and stays while they pass, with no ground, and a box is wider by a third (`tests/test_design.py`: what is fixed to the screen has a name no other page uses). Sixteen pages and the calendar
looked at again in two dark looks, for the same: none.

**334. A finger on Spark's sheet moved the page under it.** Severity: medium, on an iPhone, at every short conversation. The owner, with a picture: "it doesn't scroll on the chat but it scrolls underneath". The conversation fitted its
sheet, so there was nothing in it to scroll, and the page under it went instead; the same on a sheet's title, on its foot and beside it. The sheets ask that it does not (`overscroll-behavior: contain`), but Safari heeds that only
where there is something to scroll ([WebKit 243452](https://bugs.webkit.org/show_bug.cgi?id=243452)), and Chromium, where they had been tried, no longer makes that difference. Made to happen in Chromium with that rule taken
away: 284 px of the page for 220 of the finger. Status: fixed for every sheet; while one is open a finger's move that nothing in it can take is stopped (`static/motion.js`), and a page with no sheet over it scrolls as before
(`tests/test_spark_talk.py`). Not tried on an iPhone.

**335. The plant of the days in a row grew under a notice.** Severity: low, in sight. On Today what was just done is said above the title ("Recorded", "Your answer is kept"), where the plant stands
beside it: the notice is glass, and its words ran over the leaves. Found taking pictures for the owner. Status: fixed; on a page that opens with a notice the plant is not drawn, and it is back on the next
(`tests/test_constellation.py`).

**336. Stars called by their lecture's number.** Severity: low, in sight, for who has a course planned from its files on Moodle: a topic is there "Lecture 7 · Diagonalisation" (D316), so on the course's
constellation, on the map and on the cards every star began with its number, which its place already says, and where a name went on to a second line its dot was left alone. Status: fixed; a star is called
by its subject, whatever its country's way to number a lecture (`tests/test_generality.py`), and by the whole of its title where that number is all it says or two would have one name. Spark is still asked
for the whole title, by which the file is found.

**337. The arrow back went to a page one had not come from.** Severity: medium, everywhere one goes from a page to another that is not under it. The owner: "l'albero di navigazione va aggiustato perché
a volte faccio «indietro» da una pagina come «la scienza dietro» e mi torna a oggi". Each template wrote one place for its arrow, whoever came: "The science behind it", opened from You, went to Today; a
course's flashcards to Courses and not to the course; a review begun on Today to the deck; the map, from a course, to You; and a person's page always to People, since the line that was to read where
one came from (16 December) read a header that this app tells every browser not to send. Found reading them all, 135 pages of the demo: five more stood in another branch of the menu than the page they led
to, or in none ("How it works", "How the code works", "What's new", the tutor, which the sidebar has under Courses, and one's own profile). Status: fixed. The arrow leads to the page one came from, by its
name, and finds it as it was left, at the same height, where the browser can (`static/trail.js`; kept in the tab alone, without the plan's address). Two pages that link to each other do not send one back
and forth, a form just sent is not gone back to, and a page opened from a message or a notification keeps its template's arrow, which is now always in its own branch of the menu
(`tests/test_way_back.py`, `tests/test_pages_speak.py`). Walked by hand in Chromium on 24 steps, not on an iPhone.

**338. The look's thing stood behind what Spark says on a first day.** Severity: low, in sight, on a phone, for every newcomer in one of the fourteen looks that have one. On Today the boat, the cup or the
neuron in glass beside the title (D394) came 33 px down over Spark's one line, "Your plan is ready. One session today is enough": at night its words could not be read on the cup's saucer. Found walking in
as a newcomer on New Year's Eve, in four languages, the evening before the message to the students. Status: fixed; while that line is there the thing is as small as on a laptop, and ends above it. Seen
in the fourteen looks at 393 px and measured at 360 (`tests/test_palette.py`, `tests/test_first_run.py`).

**339. The first plan counted more weeks than a semester has.** Severity: low, for who starts once the lectures are over, which is every newcomer in January. "At this pace 50 weeks of lectures get no
self-test before their exam" (D344) had added up those of five courses; and it stood at the foot of the page, under the button, while the pace is chosen at its top. Found on the same walk. Status: fixed;
beside each pace, what there is time for: "There is time to go over about 3 lectures in 10 before the exam", 8 at three sessions a day for the made-up student of that walk. None and all are said only
where it is so (`tests/test_behind.py`).

**340. The calendar's title was cut at the turn of the year.** Severity: low, on a phone, in the days around New Year: "Dic 2026 – gen 2…", as "Novembre 2026" had been (257). Status: fixed; the two months
by their names, "Dic – gen", whole at 360 and 393 px in the four languages; on a laptop as before (`tests/test_text_size.py`).

**341. A first session was called done before there was one.** Severity: medium, for every newcomer. "First session done! Day 1 of your streak" opened the diary's page as long as there was no session at
all: over the blank form of "Log a session you did without the timer", and over a timer stopped after four seconds, which Finish does not keep (D318: five minutes at least, or a tap on Save). For the same
reason a short session of the plan was told "+10 points" that it had not given; and Spark cheered at "0:05 of focus". Found on the same walk, by stopping the first session at once. Status: fixed; what is
not kept says its minutes and the place it was spent in, and no streak, points, record or gift; under a minute nothing is celebrated, and the page goes straight on (`tests/test_focus_saved.py`).

**342. A row in the middle of the screen kept every finger.** Severity: low, on a phone, in the swipe's first hours (D401). What scrolls sideways under a finger keeps its own swipe, whatever it has left to show: on Focus the
row of places lies in the middle of the screen, where a thumb falls, and a finger drawn to the right from there did nothing with the row at its start, where it opens; the calendar beside was reached from above or from
below it alone. Found walking the app as a student who uses it, on the demo set to New Year's Day. Status: fixed; a row keeps the finger only the way it still has something to show, as in an app, and at its end the page
turns; the row does not bounce under it (`overscroll-behavior-x`). The calendar's hours keep theirs always: their days have no end (`tests/test_swipe.py`, `benchmarks/place_swipes.mjs`). Touches in Chromium, not an iPhone.

**343. What Today had to say stood under the whole feed.** Severity: medium. Today's one message (D97) came after Community, from when that was three lines; since it is a feed (D278) the message was under every post of it. For the demo's student on New
Year's Day the greeting to everyone (D400) began 4405 pixels down a phone's page of 5309, and so would the way to save a streak, or the question on an exam just sat. A second one with it: who had read What's new and came back to Today could
find the greeting still there, in the copy of the page the phone had kept (D325). Found by walking the app as a student who uses it, on the demo set to that morning, before the notification was due. Status: fixed. The greeting is under the next
step (464 pixels down), as the question on skipped lectures is (D344); every other message is above the feed; opening What's new, or a weekly note, drops the phone's copies, as opening Community does (`tests/test_news.py`,
`tests/test_tips.py`).

**344. The new-task sheet listed records in place of the courses.** Severity: medium. The sheet under "+" is on every page of a plan, and offered the courses of the page it was opened from: on Courses, on its semester view and on the lectures
missed those are records, and its menu read "{'index': 0, 'course': 'Algebra 3', ...". Chosen, that was the task's course. So since the page of the courses has the records (D104), on a laptop above all, where "New task" is in the sidebar of every
page; nobody had said so. Found by opening every page a made-up student can reach on 1 and 4 January, to look for dates that go wrong at the turn of the year: there were none. Status: fixed; the sheet has the names as its own, whatever page it is
on, and a test reads every page of a plan for a record shown as the code writes it (`tests/test_pages_speak.py`).

**345. On You at a laptop's width the three round buttons lay over the student's name.** Severity: medium, for who has the dashboard's button besides Share and Settings. The head of the page (D403) is half a card wide there, and in one row the ring of the
level and three buttons left the name two letters, "@.", and the university under the buttons. The same row left a phone 120 pixels for both. Found by the owner, with a screenshot, on 1 January 2027; the made-up student it was checked with has two buttons. Status: fixed;
the buttons stand under the name, which has the whole width beside the ring, on a phone too (`tests/test_you_and_terms.py`).

**346. The looks to try on What's new lost their colours.** Severity: medium, live for an hour and a half on 1 January 2027, on What's new, /new and /2027. Each look is a bead in its colour; they were flat lines, and the whole chapter had a frame and a
rounded foot of its own. A chapter's section is named after its key, `nw-glass` for the one on the glass, and the tube of the day to fill (D408) was given the same name, so its rules reached them. The two new chapters had been looked at, the old ones had
not. Found by the owner, with a screenshot. Status: fixed; the tube is `nw-vial`, and a test holds that a chapter's name is nothing else's on the page (`tests/test_news.py`).

**347. The cap was worn sideways, and drawn cut.** Severity: low. Its crown ended in a flat edge over the eyebrows and its peak began at the middle of the forehead, to one side, over an eye: the avatars of D403 kept the shape from before. The owner, of the
faces on /2027: "how is the hat still off". Status: fixed; the crown is round over the forehead with its seams, the peak faces whoever looks and leaves the eyes free, seen with the twenty haircuts.

**348. A day could be fuller than a day.** Severity: low. With each answer at its most the day to fill on /2027 makes twenty-five hours, and the tube was full to its brim, its roundness gone. Found by the owner. Status: fixed; a whole day stands under the brim,
more than one makes every layer thinner, and the page says it: "some of it went together" (`tests/test_news.py`). On You the two weeks are drawn to the longest day, so none goes over.

**349. A line of the to-do list moved without its steps, and its grip lay under its box.** Severity: medium, since D195 and D202. "Move up" and a drag moved one line: its steps stayed behind and became those of the line above, on the page, in an exam's pieces and in how far they are.
Past a line already done, which is folded away, "Move up" seemed to do nothing. And where the list is narrower than 680 px, a laptop beside its column, the box's room for a finger covered the right half of the grip: a drag begun there ticked nothing and moved nothing. Found writing the headquarters' own
order (D410) and trying it in Chromium. Status: fixed; a line goes with its steps and a heading with its list, among the lines in sight, and the grip is over the box's room (`tests/test_headquarters.py`).

**350. The calendar cut its own words, and gave half a day to a class nobody went to.** Severity: low. A lunch or a trip of half an hour was cut at its foot, its padding taking the room of its one line. A class skipped kept half of the day's width beside what was there instead, an exam in the owner's own
week. A class an hour and a half tall in a narrow lane said "Comput…". On a phone a session's title lost its second line to its points and its hours, and in the week the coloured bar lay over the first letters; the courses' button, once pressed, had its icon in the colour it stood on. Found by the owner, with a screenshot, and in the pictures taken of it. Status: fixed; half an hour is as tall as its
line, a class skipped lies behind what is there and shows its edge, a narrow box gives its room to the title first, then its hours, then its points.

**351. A class at the hour of an exam was drawn as the exam, and of two exams at one hour one was missing.** Severity: medium. The calendar told an exam by its hour alone: a class of another course which began when an exam the student gave did was red, under its own name, and the exam was nowhere. Two exams
at one hour were one key of a dictionary. Found dragging an exam over a class (D413). Status: fixed; an event is the exam's by its hour and by its title, and the exam given stands beside the class (`tests/test_calendar_hand.py`, and every country's timetable in `tests/test_generality.py`).

**352. The sheet of a class skipped said its time was free when it is kept busy.** Severity: low, since D275: a class skipped for an interview or a doctor keeps its hours unless they are given to the plan, and its sheet on the calendar still said the plan could use them. Found reading the sheets for D413. Status: fixed
(`tests/test_calendar_hand.py`).

**353. By day the bar of What's new was pale green over a midnight sky.** Severity: low, live since 31 December 2026 on /new and /2027. The page is night whatever the look, and the bar over it kept the look's own colours: on a phone in its light mode, a strip of mint above the stars. Found in the pictures of the live
site. Status: fixed; the bar is the page's night, what opens from it is the look's (`news.css`).

**354. On Today the line to add to the to-do was 32 pixels wide.** Severity: high, live on every screen from 18:02 UTC on 1 January 2027 to the release that carries this. The "+" that D411 put in a list's title was given a class name the form on Today already had, and its later rule squeezed the form: a "+" alone at the top of a tall empty box, "Add …" falling out of its foot. Found by the owner, on an iPhone: "this thing gets in the way, I don't know what it is". Status: fixed; the button has a name of its own, and so has the page of the diary, which shared one with the table of the days studied. A test refuses two layouts for one class (`tests/test_design.py`).

**355. The steps of a focus session without an aim were lost at its end.** Severity: medium, since D178. A session's steps were kept with its aim, in the diary and in the draft of its page; but they can be written while it runs, in "Cut it into steps: the first one", where nothing asks for an aim. Such a session ended with no word of what had been ticked. Found writing the summary of a session (D416), whose
steps would not have been in the diary the next day. Status: fixed; an aim or steps, each is kept (`tests/test_session_sum.py`).

**356. The week's ring on Today was a grey circle.** Severity: low, live from about 14:30 UTC on 1 January 2027. A study method became a ring of its minutes (D403), and its arcs took the class the ring of a share already had: the rule for the one, later in the sheet, gave both a colour which only the method's page defines. So the ring of the week's sessions, and that of "The code", showed no share at all; the
headquarters' have a colour of their own and kept it. Found drawing the ring of a session's time (D416). The same slip as 346 and 354: a name already taken. Status: fixed; the rule is said of a method's ring alone, and a test holds the other's colour (`tests/test_look.py`).

**357. Small things that a screen reader, a keyboard or a finger met.** Severity: low, found by walking 129 pages of a made-up student and 90 of a first-year's, at 393 and 1280 pixels, and by running axe-core 4.10.2 (the WCAG 2.0 to 2.2 rules, A and AA) on 31 pages by day and by night, on 1 January 2027. No page failed, threw an error or went past its edge, and none of the 129 had a sentence left in English in Italian. Found: on a laptop each place of the side menu was a link inside the control that opens its fold; the links
inside a sentence were told by their colour alone; two rows of What's new that scroll could not be reached with the keyboard; "This week" on the map said it was pressed, being a link; a small word took 11.7 pixels where the text round it takes 14; a page had no title and a field shared its clock's name with another; links that stand alone ("All tips", "Calendar") answered over 21 pixels of a phone; a rank's name on Night was at 4.0:1.
Status: fixed (`tests/test_pages_speak.py`, `tests/test_sidebar.py`). Left: half an hour on the calendar is 19 pixels tall, as the hour's scale has it, until the hours are spread with two fingers. An automatic check sees a part of what a person meets: nobody has yet gone through the app with a screen reader.

**358. A focus session could not be thrown away at its end.** Severity: medium, since D318. Finish keeps a session in the diary before anything is asked about it, and from its page there was no way to say "not this one"; one under five minutes, too short to be kept by itself, had Save as its only key, with two questions to answer first. A timer started by mistake became a line of the diary, or a page nobody knew how
to leave. Found by the owner, with a picture of a session of one minute: "possiamo mettere l'opzione di scartare?". Status: fixed; "Discard" beside "In your diary" and beside Save, one tap, with the way back on the page after (DECISIONS.md D417; `tests/test_focus_saved.py`).

**359. The older cards to share had words nobody could read, and lent their styles to two other pages.** Severity: low, since D224 and D252. On the Share page the scene chosen for a card was white on a pale pill, and "GIORNATA DI STUDIO" ran off the receipt; on Today the card of a finished semester lost its margin, and the page of its numbers the width of its columns, to rules written for the
recap's cards under the same names. Found in the owner's pictures of them, and taking them away (D420). Status: fixed; the cards and their rules are gone.

**360. The tip on a missed day opened the page that explains the app.** Severity: low, since D404. "See your garden", under "One missed day ruins nothing", led to `/garden`, which is How it works, its courses drawn as plants: who tapped it to see their own days read about memory instead. The test asked each button only for a page that
answers. Found by the owner, with a picture of both pages: "è corretto?". Status: fixed; the button is "See your days" and opens them on You, the last five weeks day by day; the test asks for the part a button names, and refuses a page that explains (`tests/test_tips.py`).
