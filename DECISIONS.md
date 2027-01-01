# Decisions

Architecture and product decisions, newest last, each with what was chosen, what
was rejected and why. D1 to D7 (the hosted app's stack, storage, hosting, no
passwords, personal data, the name) are in `docs/ROADMAP.md`. A decision is
changed by a new entry that says which one it replaces, not by editing an old one.

The owner's answers of 2026-10-08, which D8 to D15 build on: **France first, in
French and English; a free pilot, then a free core with a paid tier; private,
opt-in study buddies; AI features on a small monthly budget paid with the owner's
API key.** `docs/MARKET.md` is the analysis behind the questions, `docs/STRATEGY.md`
the product they lead to, `docs/DESIGN.md` the screens.

## D8. Progress is derived from the plan, never counted separately

**Chosen.** Streaks, the week's ring, the calendar of days studied and the
milestones are computed when a page is drawn, from three things the subscription
already holds: the plan's past sessions (`PlanReport.history`, kept for the whole
semester), what the student reported (`Subscription.outcomes`, by session id), and
the plan's settings (start, time zone). `service.progress_view` is a pure function
of the subscription and `now`.

**Rejected.** A stored streak counter, incremented on each report. It drifts: a
report withdrawn, a session moved, a timetable change that renames a session, and
the counter disagrees with the history it claims to summarise. Recomputing is cheap
(a semester is a few hundred sessions) and always agrees with what the student
sees in the calendar.

**Consequence.** A report on a past session, made late, changes the past days it
belongs to. That is intended: it is how a forgotten tap is repaired (D9).

## D9. A streak counts days studied, forgives, and never scolds

**Chosen.** A day is *studied* when at least one session on it was reported done
or hard. A day with nothing planned (a day off, a weekend the plan left free) is
*rest*: it neither extends nor breaks a streak. A day with sessions planned and
none reported is *missed*; the first missed day of each week (Monday to Sunday) is
*forgiven* automatically. Today is never missed before it is over. The streak is the
number of studied days since the last unforgiven miss. The app shows the current
streak, the best one, and what the next session adds ("one session today makes it
5"); it never announces a lost streak.

**Why.** Missing a single day did not materially affect habit formation in Lally et
al. (2010); a broken streak lowers later engagement, more so when people blame
themselves and less when it can be repaired (Silverman and Barasch 2023). Rest days
are part of a good plan, so a planner that breaks streaks on them would punish
following it. Reporting late repairs a day honestly: the student did study.

**Rejected.** *Sessions not reported count as done* (the planner's rule, so a plan
is not derailed by a forgotten tap) is not used for the streak: a streak that grows
with no action measures nothing. *Streak freezes bought with points*: a currency is
a game around the product, and reviewers of Forest show what a currency costs in
goodwill (docs/MARKET.md §4). *Hours as the measure*: rewards long sessions, which
is YPT's failure; the ring fills at the plan's amount and no further.

## D10. Two languages from one catalogue, without a new dependency

**Chosen.** `cps.i18n`: the English sentence is the key; `cps/locales/fr.py` maps
it to French; a missing entry falls back to English. The language of a request is
held in a context variable that the web app sets per request, from the plan's
setting, else a `lang` query parameter (the language links on pages without a
plan), else the browser's `Accept-Language`. No cookie: the footer's promise of
none stays true. Service code calls `_("...")` where it writes a sentence a
student reads, so its functions keep their signatures and stay deterministic in
tests (English unless a test asks). Dates are written by `i18n.format_date` with
the language's own day and month names, never the operating system's locale
(Windows and Linux disagree). A test checks that every `_()` literal in the code
has a French entry. French uses *tu*, as student apps in France do; changing to
*vous* is a catalogue edit. JavaScript strings live in `static/i18n.js`.

**Rejected.** Babel and gettext `.po` files: a dependency and a compile step for two
languages and a few hundred strings. A language parameter threaded through every
service function: hundreds of signature changes for no gain in safety.

**Consequence.** Sentences built in service code before this change are translated
as they are touched; the ones still in English are listed in AUDIT.md item 40.

## D11. Study buddies: invited, few, and shown only what they need

**Chosen.** A student may connect with up to five buddies. Joining takes an invite
code that the inviter shares however they like (a link `/join/<code>` or six
letters read aloud); codes last seven days and serve several people, so one message
to a group works. What a buddy sees, and nothing more: the name the student chose
for buddies, their streak, this week's sessions done out of planned, whether they
studied today, and a "cheer" (once a day per buddy, shown on the receiver's Today
page). Never courses, times, tasks, exams or the calendar. Either side can leave at
any time; deleting a plan, by request or by expiry, deletes its connections and
cheers. Tokens never appear in a buddy's pages: connections have their own ids.

Stored in two new tables of the same SQLite file: `links` (pairs, with the date)
and `invites` (code, inviter, expiry); cheers are rows of `cheers`. `store` stays
ignorant of plans: these are relations between tokens.

**Why.** Accountability to a friend feels supportive and to a stranger evaluative
(docs/MARKET.md §3); no public profile means nothing to moderate and no one to
compare against. The six-letter code is how a student without a link finds a
friend's plan without either of them revealing their secret link.

**Rejected.** Leaderboards by hours (rewards overwork), public profiles and follower
counts (moderation, comparison), sharing courses or timetables (personal data a
friend does not need), a login to find friends (no passwords, D5).

**Consequence.** Joining takes a few taps more than it could: the join page shows
the code and says where to enter it in one's own plan (Progress, then Study
buddies); someone without a plan makes one first and the code comes with them.
Remembering the visitor's plan on the device (a cookie or browser storage) would
save those taps; it was rejected to keep the app free of stored identifiers.

## D12. AI through one provider interface, opt-in, with a hard monthly cap

**Chosen.** `cps.ai` has two features: reading a task typed in words ("stats report
for Friday, about 6 hours") into a name, a due date, hours and a course; and writing
the weekly review's paragraph from its numbers. Each has a rule-based version that
always works (patterns in English and French; a template paragraph) and a model
version used when four things hold: the server has an API key, the student turned
AI on in Settings, the month's spending is under the cap, and the student is under
twenty calls a day. Anything else, including any error, falls back to the rules
without the student noticing more than a plainer result.

The model version calls Anthropic's API through the official SDK (`anthropic`, in
an optional `ai` extra; the core does not import it). The model is a setting,
`CPS_AI_MODEL`, defaulting to Claude Opus 5.5 (`claude-opus-5-5`, $4 and $20 per
million input and output tokens, Anthropic's price list as cached on 2026-10-06);
Claude Haiku 5.5 (`claude-haiku-5-5`, $0.10 and $0.50) is the cheaper choice the
owner can make. Answers are constrained by a JSON schema (structured outputs), at
low effort. Every call's
tokens and cost are written to an `ai_usage` table; the cap, `CPS_AI_MONTHLY_CAP_USD`
(default 10), is checked against the month's total plus the call's worst case
before each call. The API bills in dollars, so the cap is in dollars.

What is sent: the typed sentence, today's date and weekday, the time zone and the
student's course names; for the review, its numbers and the course and exam names.
Never the token, the timetable, buddies or anything else in the plan.

**Why.** Students already use free AI tutors (ChatGPT's study mode, Gemini's Guided
Learning; docs/MARKET.md §2), so AI here does only what those cannot: put work into
this student's calendar and comment on this student's week. Opt-in, because what a
student types is personal data sent to a processor in the United States; the
privacy page names it.

**Rejected.** AI tutoring or quiz generation (free elsewhere, costly here); AI on by
default (consent first); a provider-neutral HTTP shim (the official SDK handles
retries, timeouts and errors; another provider can implement the same small
interface later); students' own keys (almost none have one). Also rejected, while
building it: Anthropic's server-side refusal fallback, which this decision first
named. The rules are already the fallback here, and a fallback model is billed at its
own rates, which the ledger would have to know to keep the cap honest.

**Built (step E5).** `cps.ai`: `read_task` (the rules: dates, weekdays, "in 3 days",
"12/10" day first unless the first number cannot be a month, times, hours or minutes
of work, the course sharing a word's first four letters; English and French);
`AnthropicProvider` (the SDK, a 20-second timeout, one retry, effort low, a JSON
schema); `ask` (the ledger, `ai_usage`: the cap checked against the month's spending
plus the call's worst case, counting every byte of the prompt as a token and every
output token as used; twenty calls per student per rolling day); what is accepted
back (a due date from today to a year ahead, hours from 0 to 200, a course from the
student's list, a paragraph of 20 to 700 characters), else the rules. A review's
paragraph is kept with the plan, keyed by week, language and the numbers it was
written from. In the new-task sheet, a one-line field and "Fill in"; without scripts,
a page with the form filled in. Settings: on or off, with what is sent. Deleting a
plan keeps its calls' costs in the ledger (the month's cap) and removes the plan's
token from them. Measured: nothing yet; no key has been used in this repository, and
the model's answers have not been tried against real sentences (the tests use a fake
provider).

## D13. The free core is decided now and never shrinks

**Chosen.** Free, always: the plan from a timetable link, the calendar feed, tasks
and deadlines, reports, progress, streaks, the weekly review (rule-written) and
study buddies. Candidates for the paid tier, after the pilot shows people would
pay: AI beyond a monthly allowance, writing directly into Google Calendar (W10),
more than one semester kept. Nothing is gated during the pilot, and no payment code
is written before W12 (docs/ROADMAP.md).

**Why.** Reviewers punish paywalls placed on what used to be free (Forest; docs/
MARKET.md §4). Progress and streaks are the habit; gating them would gate the
reason to return.

## D14. The calendar is the reminder; no push notifications yet

**Chosen.** A session's calendar event, which the student's own calendar app
announces, is the daily trigger, and it already says what to do and links to a
one-tap report. The app adds no notifications of its own in this stage.

**Rejected for now.** Web push (a service worker, keys, a consent prompt, and iOS
support only for installed web apps) and e-mail (an address to collect and a
sender to operate). Revisit after the pilot, with a limit of one a day.

## D15. Engagement is measured from the event log, on the server, without trackers

**Chosen.** The event log (`store.events`) already records setup, reports,
settings and task changes by kind; this stage adds one `visit` event per student per
day a plan's page is opened, which is what "active" means. `service.engagement` counts, for the pilot: students active in
the last 7 and 30 days, the share of planned sessions confirmed, streak lengths,
buddies connected, AI calls and their cost. `cps metrics` prints it. No analytics
script runs in a student's browser (D6).

**Built (step E6).** Buddies became the network (D16), so the network's counts
replace them: profiles, accepted follows, sessions shared and kept private,
explanations, kudos, comments, open reports, timed and checked focus sessions. Also
the north star (plans with a session confirmed or logged in 7 days), return on the
7th and 30th day after setup, and the guardrail (plans whose last 7 days held more
study than their own weekly limit). Return is measured from a `start` event, so
plans made before the event log existed are not counted in it. With a pilot of 10
to 20 students these are counts to read and ask about, not rates to test.

## The study network (2026-10-08, later the same day)

The owner widened the social side after D11: "it should work like a social
network, as on Strava": a student times a session, the device stays on it, and
afterwards publishes it (a photo of notes or exercises, the subject, perceived effort
and progress), others comment; an "explain it simply" section; a personal diary that
keeps momentum; international, across programmes and universities. His answers to
the four questions this raised: **web focus mode now, native blocking later; each post
chooses who sees it, followers by default; a public handle, university and programme,
signing in stays the secret link; report, hide and block, with the owner reviewing.**
D16 to D20 follow; D16 replaces D11.

## D16. A study network, Strava's shape, without a leaderboard (replaces D11)

**Chosen.** A profile is a handle (unique, 3 to 20 letters, digits, `_` or `.`), a
university and a programme, typed by the student, and a declaration of being 15 or
older (the age of consent to data processing in France). Following is asymmetric and
asked for: a follow request is accepted or not by the person followed, so that
"followers" means people one accepted. A post is a focus session (D17) or an
explanation (D19), and says who may see it: only me, followers, or everyone; followers
by default. Two feeds: Following (chronological, people one follows and oneself) and
Explore (everyone-posts, filterable by university, programme and course,
chronological). Kudos, one per person per post, and comments. No ranking of people
by hours or by anything else, and no counts of followers shown on profiles: the
network shows work, not popularity.

**Why.** Strava's loop is record, publish, receive kudos and comments; a diary of
one's own activities keeps the history visible. The rules of docs/STRATEGY.md still
hold: nothing rewards hours beyond a plan, nothing is bought, no public table of
people.

**Rejected.** Public by default (photos of notes in public from the first day;
moderation first, D20). An e-mail or university-e-mail sign-in (an e-mail service to
operate; the owner chose the handle and the secret link, with the weakness that
anyone can claim any university, stated on the profile page). Follower counts.

**Built (step E4b).** Sharing needs a handle: without a profile nobody could follow
the author or tell who wrote a post, so a post with no choice made stays "only me"
and a choice to share is refused with the way to fix it. The Following feed leaves
out one's own "only me" posts (they are in the diary). Explore shows only authors
with a profile. "Leave the network" deletes the profile, follows both ways, kudos
and comments given, and what others left on one's posts, and turns one's posts
"only me": the diary survives, the network forgets. On a phone the tab bar keeps
five tabs (Today, Calendar, Focus, Community, Progress); Tasks moves off it, and
stays on Today, in the wide top bar and behind the + button. Rejected: a sixth tab
(iOS stops at five), and Community inside Progress (the feed is the daily reason to
open the network; one tap, not two).

**Stored.** In the same SQLite file, tables of their own: `profiles`, `follows`,
`posts`, `kudos`, `comments`, `reports`, `blocks`. Post and comment ids are random,
not sequential. Deleting a plan, by request or by expiry, deletes its profile, posts,
comments, kudos, follows, reports it made and photos.

## D17. Focus sessions in the browser: a timer that tells the truth

**Chosen.** "Start" opens a full-screen timer for a course (or for a session of the
plan). The page keeps the screen awake where the browser allows (Wake Lock) and
records every time it is left (the page hidden), and for how long; the session's
focused time is the time on the page. Finishing opens the log: what was done, perceived
effort from 1 to 10, progress from 1 to 5, a note, photos, who sees it. A session
started from the plan reports that session done. A session can also be logged
without the timer, and says "not timed".

**Why not blocking.** A web page cannot block other apps on a phone or a laptop. Real
blocking needs native apps (iOS's Screen Time API, which Apple must grant; Android's
special permissions) and is a later step the owner chose to defer. What the web can do
honestly is make leaving visible: an interrupted session says so on its post, as
Forest's tree dies when the app is left.

**Consequence for D9.** A day with a logged focus session is a studied day, whether
or not the plan had something that day.

## D18. Photos: made small and stripped in the browser, checked again on the server

**Chosen.** Up to four photos per post. The page shrinks each photo in the browser to
at most 1600 pixels and re-encodes it as JPEG, which drops its metadata (a phone's
photo can carry its GPS position). The server accepts JPEG or PNG only, at most 3 MB
each, strips JPEG `APPn` and PNG ancillary metadata chunks itself (so a photo sent
without the script is cleaned too), and stores it next to the database under a random
name. A photo is served only to someone who may see its post, with the same security
headers as the pages. No new dependency: no image library is needed to remove
metadata segments.

**Known gap.** The daily backup copies the database, not the photos (docs/DEPLOY.md
says so). A photo is not re-encoded on the server, so a crafted file is served as it
came, under `Content-Type: image/jpeg` and `nosniff`.

## D19. "Explain it simply"

**Chosen.** A second kind of post: a concept, the course it comes from, and an
explanation written for someone who studies something else (at most 1,200
characters), with an optional photo. Readers answer "I got it" or ask a question in
the comments. Explore can show explanations alone. Shared with everyone by default,
since an explanation is written for strangers; a session's default stays followers.

**Why.** Explaining to a non-specialist is the Feynman technique; the research on
learning by teaching is in docs/MARKET.md §3 once checked. It also gives the network a
reason to read posts from other programmes.

## D20. Moderation for the pilot: report, hide, block, the owner reviews

**Chosen.** Every post and comment has "Report" (a reason from a short list). Content
reported by three different people is hidden at once, pending review. Anyone can block
someone: neither then sees the other's posts or comments, and a follow between them
ends. The owner reviews reports at `/admin/<CPS_ADMIN_TOKEN>`: keep (and clear the
reports) or remove. Community guidelines at `/guidelines`: your own work only, no
exam papers you were asked not to share, no other people's faces or names, be kind.

**Built (step E4c).** Reasons: spam or advertising, insulting or harassing, not
their own work, exam papers or answers, someone's private information, something
else. One report per person per item; the third different person hides it, from
everyone but its author, who sees "Hidden while it is reviewed". Reporting needs a
handle (so that three reports are three people with a profile, not three throwaway
plans; a plan costs nothing, so this is a speed bump, not a guarantee). The review
page lists the most reported first, with the text, the photos and the reasons; "Keep
it" shows the item again and closes its reports, "Remove it" deletes it with its
photos. Each decision is written to the event log on the author's plan. The key is
`CPS_ADMIN_TOKEN`, at least 24 characters, compared in constant time; without it
there is no page (404). A block is silent: the blocked person is not told. Rejected:
telling the reported author who reported (retaliation), and a page that lists the
hidden items for everyone (it would advertise them).

**Why.** Under the EU's Digital Services Act a hosting service needs a way to be told
of illegal content and to act on it; this is that, at a pilot's size. Automatic
screening by a model was the alternative; the owner chose to review reports in
person.

## Analytics and appearance (2026-10-08, later the same day)

The owner asked for a light mode, "more analytics: people love feeling in control,
especially of their progress, and love to see trajectory", and a discussion of a
notebook page and of a notes library with rewards. `docs/ANALYTICS.md` is the
analysis behind D21 to D24; the notes library is left to the owner (its §4).

## D21. Appearance: Automatic, Light or Dark, chosen per plan

**Chosen.** Settings has Appearance: Automatic (the device's setting, the default),
Light or Dark. The choice is kept with the plan, like the language (D10), so it
holds on every device the student opens the plan on. The page carries it as
`data-theme` on `<html>`; the stylesheet's dark tokens apply when the device is
dark and the plan does not say Light, or when the plan says Dark. Pages without a
plan (home, privacy) follow the device.

**Rejected.** A switch kept in the browser's storage: it would differ from one device
to the next, and applying it before the first paint needs an inline script, which the
Content-Security-Policy forbids. A cookie: the app has none (D6).

## D22. Trends: the student's own trajectory, never a comparison

**Chosen.** A Trends page, and a trajectory card at the top of Progress. One range
(4 weeks, 12 weeks, the semester) scopes everything on the page. In order: the exam
forecast (D24); hours studied per week (planned sessions done plus focus sessions
logged), the current week marked, with the 4-week average and the weekly limit
drawn on the same axis; the share of planned sessions kept per week; study load
(D23); hours per course; the share kept by morning, afternoon and evening; focus
sessions timed and checked. Stat tiles lead with this week against the student's
own 4-week average. Charts are SVG drawn on the server from `service.trends_view`,
coloured by the stylesheet's tokens (so they follow D21), each mark with its value
as a tooltip (`<title>`), each chart with a table of its numbers below it.

**Rejected.** Percentiles or comparisons with other students (D16); one composite
score (it cannot say what to change); minute-level screen-time charts; a charting
library (a script dependency for what static SVG does, and pages must work without
scripts).

## D23. Study load: minutes times perceived effort

**Chosen.** The load of a logged session is its minutes times its perceived effort
(1 to 10), the session-RPE method coaches use [ref:foster2001]; a week's load is the
sum, shown with its 4-week average. Only logged sessions have an effort, so planned
sessions reported done count in hours, not in load, and the page says so. It is
labelled as a description of how much and how hard the student worked, not of what
they learned: the method is validated for sport, not for study.

**Rejected.** Points (D13). Guessing an effort for sessions reported without one.

## D24. The exam forecast, and what one session adds

**Chosen.** For each exam still to come, the average predicted recall of its topics
on exam day: **if the plan is followed** (the plan's own `recall_at_exam`), and **if
nothing more were done** (the memory states the reported sessions leave, from
`_replay`, decayed to the exam). Their trajectory is drawn week by week by replaying
the sessions reported up to each week's end. On each upcoming self-test, the topic's
predicted recall on exam day with that session and without it, "if no other review
followed". Every figure is rounded to 5 % and labelled as an estimate of the FSRS
model with population-average weights and a guessed starting state (topics start
"seen once and shaky"), which counts a session reported done as recalled, "hard" as
forgotten, and an unreported one as done. This is the notebook's "revise today, +22 %
boost", computed rather than invented.

**Rejected.** Tips with invented percentages (exercise, diet; `docs/ANALYTICS.md` §3).
A forecast with decimals.

## The recall question and the notes library (2026-10-08, the owner's choice)

After docs/ANALYTICS.md, the owner chose two of its proposals: "build the notes
library and the recall question" (D25, D26).

## D25. A self-test asks how much was recalled

**Chosen.** A self-test's report is no longer Done or Hard but the answer to "How
much could you recall, without your notes?": Nothing, Some, Most or All (and
Skipped). The answers are FSRS's four grades (again, hard, good, easy) and are kept
on the reported session (`SessionView.grade`), so the memory replay, the plan's
next review of that topic, the exam forecast and each session's gain use what the
student recalled. Recalling nothing brings the topic back sooner than recalling
all of it. Any answer counts as done for the streak (the self-test happened). The
Trends page shows recall week by week, from nothing (0) to all (100), as the
measured part of the forecast. Tasks and exam practice keep Done, Skipped, Hard;
"done" and "hard" stay valid on a self-test, for links in calendar events made
before.

**Why.** Perceived progress is a feeling, and learners judge what they know
generously while the material is in front of them [ref:koriat2005]; a self-test is
the measure that holds up [ref:adesope2017]. Until now every self-test reported
done counted as recalled, so the forecast assumed success. Four answers in one tap
cost no more than the old two and say much more.

**Rejected.** A score typed as a number or a percentage (slower, and false
precision for "about half"); a second question after Done (an extra tap most would
skip, leaving the forecast assumed); asking after tasks and practice (they are not
retrieval).

## D26. The notes library: own notes, "helpful" marks, the month's top per course

**Chosen.** Option B of docs/ANALYTICS.md §4. Notes are a third kind of post: a
course, a title, a line on what they cover, and the pages as photos (up to eight;
a session or an explanation keeps four), with the student's word, a required box,
that they are their own notes in their own words. They are shared with everyone by
default, since the library is for others, and private without a handle (D16). The
library (Community, Notes) finds them by course, university and programme, the most
helpful this month first, or the newest. Others mark notes "Helpful" (the kudos
table, one per person, dated); an author cannot mark their own. Each calendar month
the three notes of each course (its name, ignoring case and spaces) with the most
helpful marks that month, from at least two people, carry "No. 1 this month" to
"No. 3", among notes shared with everyone and not hidden by reports. A profile says
"Shared 3 sets of notes · marked helpful 12 times". The guidelines gain a section
on notes, and, when the owner has set a contact address, a line telling a rights
holder to write to it; the report reason "Not their own work" already exists, and a
reported note leaves the top while it is hidden.

**Why.** It is what the owner asked for, rewards as recognition: a note recognised
for helping others is feedback, which does not lower interest the way an expected
tangible reward does [ref:deci1999]. Ranking notes and not people keeps D16's
rejection of leaderboards, and a monthly top per course gives a new student a
chance every month. Two people at least, so a note is not "top" because one friend
tapped it. Photos only, because the photo pipeline already strips metadata (D18); a
PDF would need its own checks.

**Rejected.** Money or points that buy things (D13; option D); a free month of the
paid tier for top notes (option C), until a paid tier exists and the pilot says
notes are worth it; ranking authors by marks (a leaderboard of people); counting
marks of all time for the top (old notes would hold it forever); PDFs (a parser and
its risks for one format).

**Open, and the owner's.** The copyright position of students' own notes in France
was read in guides, not in the law; a lawyer should confirm it before the library is
opened to the public (docs/ANALYTICS.md §4). The takedown route is an e-mail to the
owner, who removes a post through the review page; there is no form for rights
holders.

## The notebook's remaining proposals (2026-10-09)

The owner said "continue" after D26. The roadmap's remaining items were the
owner's own steps (hosting, accounts, payments) and three proposals from the
owner's notebook (docs/ANALYTICS.md §3), built here in order of cost: "in simple
words" in the session log (D27), a study group with a shared weekly goal (D28), and
flashcards (D29).

## D27. "In simple words" inside the session log

**Chosen.** The session log gets an optional field, "In simple words": what was
learned, in two sentences a student of another subject would follow (400
characters, line breaks kept). A session post shows it under its numbers, marked
"In simple words", in the diary and the feeds. "Explain it simply" (D19) stays the
post for one idea explained at length, which readers mark "I got it".

**Why.** The owner's notebook puts it inside logging: log, photo, effort and
progress, "explain what you did in simple words". As a second post (D19) it cost a
second step most would skip. Optional, because a forced sentence after every
session would be filled with anything.

**Rejected.** Making it required; scoring the explanation (by readers or by a
model): a score of a sentence would reward style, and the AI is opt-in (D12).

## D28. A study group with a shared weekly goal, nobody ranked

**Chosen.** A study group is up to eight students with handles (members and
invitations together); a student belongs to three at most. Its owner names it and
sets one weekly goal in hours for all of them together (1 to 200). Any member
invites by handle; the invited person accepts or declines, as with a follow (D16),
and nobody is told of a decline. The group's page, for its members only, shows this
week's total against the goal, "N h to go together", the weeks in a row the goal
was met (the week in progress does not break the run), the weeks since the group
began as columns with the goal as a line, and the members, each marked "studied" or
"not yet" this week. Never one member's hours. A member's study counts from the week
they joined, in their own time zone, counted as Trends counts it: planned sessions
reported done or hard, and sessions logged, each once (AUDIT item 47). Progress shows
the student's groups. The owner renames, changes the goal, removes members and
withdraws invitations; when the owner leaves, the longest-standing member owns the
group; the last one out ends it, with its invitations. Leaving the network or
deleting the plan leaves every group. A block between two members takes away
invitations between them; in shared groups each is left out of the other's list
("1 member is not shown") and still counts in the total. `cps metrics` counts
groups of two or more.

**Why.** The owner's notebook asks for leagues; D16 rejected leagues and rankings,
and docs/ANALYTICS.md §3 proposed a cooperative group instead. A shared goal turns
the network's cheering into a reason to study this week, and the run of weeks met is
a streak a group keeps together. The total, not each person's hours, is what the
group needs, and it keeps the group from becoming a ranking.

**Rejected.** Leagues, ranks or a member's hours (comparison, D16); a goal per
member (it becomes eight individual goals and a list of who missed theirs); joining
by a link (a link travels further than a handle typed by a friend); groups for people
without handles (members must know who they study with); counting a member's hours
from before they joined (the group's past weeks would change when someone joins).

**Disclosed.** In a group of two, the total and one's own hours give away the
other's. The page and the privacy notice say what members see.

## D29. Flashcards, scheduled by the planner's FSRS model

**Chosen.** A student writes their own cards, a question and an answer, by course,
one at a time or pasted one per line (a tab, as spreadsheets and Anki's text export
give them, or " | "; up to 200 at once, 2,000 in all). Cards are private. Each card
has its own FSRS-4.5 state from `cps.memory`: the first answer sets it
(`initial_state`), each later one updates it with the days since the last
(`review`), and the card comes back when its predicted recall falls to 90 %
(`interval_for_retention`). The review screen shows the question, "Show the answer"
(a `<details>`, so it works without scripts), and four answers, Again, Hard, Good,
Easy, each saying when the card would come back ("in 4 days"). Space and 1 to 4 work
as keys where a keyboard exists (`static/cards.js`). Due cards come first, the most
overdue first, then new cards, at most 20 shown for the first time a day. "Again"
brings a card back 10 minutes later in the same sitting. Every answer is kept
(`card_reviews`). Today and Focus say how many cards are waiting; `cps metrics`
counts answers.

**Why.** The owner's notebook lists flashcards; FSRS is a flashcard scheduler, and
the project already carries a pinned implementation of it (`tests/test_memory.py`),
so a card is the model's own unit and needs no second model. Retrieval practice is
the measure that holds up (D25, [ref:adesope2017]); cards make it a habit of minutes
rather than a planned session.

**Stated choices, not FSRS.** The 10-minute relearning step and the 20 new cards a
day are conventions of Anki and py-fsrs, not part of FSRS-4.5, which has no
same-day formula: a review minutes later barely moves stability. The 90 % target
is FSRS's usual default. The weights are population defaults, as everywhere in the
project.

**Rejected, for now.** Shared or public decks (the copyright questions of D26, and
moderation); counting card reviews for the streak or as study hours (a few taps
would keep a streak; the streak stays about sessions); feeding cards into the exam
forecast (the forecast models a course's topics, cards model single facts, and
adding both would count the same learning twice); images on cards; importing Anki
decks (`.apkg`).

## D30. Motion: movement that shows what changed, and joy at a milestone

*Asked by the owner on 2026-10-09: "add cool graphic features like animations and
motions and dynamics".*

**Chosen.** Motion with a job, in four kinds, all in plain CSS and one small module
(`web/static/motion.js`), no library:

1. **Arriving.** Moving between pages is a view transition: the top bar and the tab
   bar stay, the content rises in, and the current tab's pill (and the Community
   tabs' pill) slides to its new place. Flashcards slide out to the left and the
   next one in from the right. Browsers without cross-document view transitions
   (Firefox today) simply load the page.
2. **Data drawing itself.** On a page's first paint, rings fill, chart columns grow
   from the baseline one after the other, trend lines draw from the left, meters
   fill, the weeks of the day grid fill in from the oldest, and the numbers marked
   for it count up to the value the server wrote, the first time they come into
   view. Lists of cards rise in, the first few staggered.
   These play once per page: `motion.js` marks the page settled after it arrives.
3. **Changing in place.** When part of a page is replaced (a report on Today, a tick
   on Tasks, a kudos), the swap is one view transition: items that stay slide to
   their new places, the answered one fades, and the week's ring and numbers move
   from their old values instead of jumping. In the calendar, after a report, a
   move or a new task, every session the plan moved slides from its old slot to its
   new one, and new ones grow in: the plan adapting is something you see. (A
   session's id changes with its time, so blocks are paired by title, in order.) A
   kudos, an "I got it" or a helpful mark pops, with a ring bursting from it. Buttons give under a finger; cards lift
   under a mouse. The toast rises and sinks away.
4. **Achieving.** A burst of confetti, once per achievement on the device: a full
   week, a milestone, a group's weekly goal met, the day's flashcards done. Several
   at once make one burst. The focus clock breathes, and a thin ring goes round once
   a minute, in step with the seconds.

**Control.** Nothing moves when the device asks for reduced motion, and a new
setting (Settings, Appearance: Motion, Automatic or Reduced) keeps a plan's pages
still on any device. Every page is complete without the script: the numbers are
written, the rings drawn, the changes made; motion only shows them.

**Why.** Movement that connects a before and an after shows what changed (a
session leaving the list, the ring growing) where a jump makes the eye search, and a
celebration marks the moments the streak and the groups exist for. The owner asked
for it; Strava, which the network follows (D16), celebrates in the same way.

**Rejected.** An animation library (a dependency and a build step for what CSS and
the Web Animations API do); confetti on every report (it would be noise by the
third day; it marks achievements only); animating numbers on every swap from zero
(they move from their old value); sound and vibration (a phone in a lecture);
parallax and motion while scrolling (attention for nothing).

**Disclosed.** The browser remembers which celebrations it has shown, in local
storage, so each appears once; the privacy page says so. The pill's slide and the
page transitions need a browser with cross-document view transitions (Chrome and
Edge, Safari 18.2 and later); the rest works everywhere.


## D31. A public demo: a fresh made-up student for each visitor

*Asked by the owner on 2026-10-09: "make a demo on render like our feedforward so i
can send it to my friends to try it".*

**Chosen.** `cps demo --public`, deployed on Render's free plan from
`deploy/demo/render.yaml`, as FeedForward's demo is: one link to send, nothing to
sign up for, everything made up, wiped at each restart.

1. **A shared world, made at start.** Five classmates at five universities (marco,
   lena, sofia, noah, chloe) with five weeks of sessions, two explanations, four
   sets of notes marked helpful, kudos, comments, and chloe's group.
2. **A student per visitor.** The home page offers "Start the demo"; pressing it
   makes a student of one's own (a made-up handle such as `calm_otter27`) and opens
   their Today: the semester so far reported (a streak, trends, the week's ring), a
   diary, three classmates followed and following back, a follow request, kudos and
   a comment on what they shared, a study group with three teammates, chloe's
   invitation while her group has room, flashcards due. Visitors do not share a
   student, so one friend's taps do not change another's plan; they do share the
   classmates, so a post one makes for everyone, the others can see.
3. **Fast enough for a free instance.** Reporting a semester session by session
   plans it again after every report, dozens of times: seconds of computing, too
   long to wait for after a tap. That is done once, at start, into a model
   (`semester.json` in the store); each visitor gets a copy under a new token, and
   the cheap parts (diary, follows, group, cards) are made for them, in under a
   second on the computer this was written on (the test checks that the model is
   not made again for the next visitor, not a time). The model is made again after
   half a day, so that the sessions left to answer stay the last two.
4. **Today is always in week eight.** The sample timetable is the autumn semester
   2026-27. The demo moves every date in it by whole weeks (`showcase.shifted`:
   weekdays, times, titles and exams unchanged) so that today falls in its eighth
   week, on the real clock: seven weeks of history behind, exams ahead, and a
   visitor who tries their own timetable on the same server sees it planned for
   today. This replaces the first `cps demo`'s fixed clock (19 November 2026 outside
   the semester's weeks), which would have shown friends a date that is not today.
5. **Said everywhere.** The home page's card says the details are made up, that
   the demo starts again when it restarts and that the first visit can take a
   minute; every page's footer says "Demo"; an old link after a restart says what
   happened and offers a new student instead of a bare "not found". Thirty starts
   an hour per address rather than ten, since friends on one university network
   share an address.

**Rejected.** One shared demo student for everyone (each friend would see the
others' taps and a plan that makes no sense); asking visitors for their timetable
first (the point is to look around in a few seconds; the form is still there below);
a paid instance with a disk (nothing in a demo is worth keeping, and the owner asked
for a free demo); a Docker image as FeedForward's (Render's Python runtime installs
the package as the pilot does, one fewer file to keep).

**Disclosed.** The free instance sleeps after about a quarter of an hour without
visitors, and the first visit then waits about a minute while it starts and makes
the world again; links to students made before are gone. The review page's address
is printed in the service's logs. Nothing in the demo is a number in the documents.

## D32. Starting from zero: import a timetable, or draw the week by hand

*Asked by the owner on 2026-10-12, about the public demo: "it should let them start
from zero and input their calendar either with a file or manually with a very
welcoming calendar interface".*

**Chosen.** Two ways in, side by side on the home page, and under "Start the demo"
on the public demo:

1. **Import your timetable.** A file first, in a box to drop it on or tap to choose
   it (the browser's own file field, unseen, covers the box, so dropping needs no
   script); its link below. This is the existing start: the exams in it are found.
2. **No file? Draw your week.** One tap makes a plan with nothing in it and opens
   its calendar alone (no Today panel, no new-task button), with a welcome above it
   and, on the empty week, how to begin: drag where a class is (tap its hour, on a
   phone), name it after its course. A drawn class is a busy time of a new kind,
   Class: weekly by default, in its course's colour, its course offered again when
   the next class is named. The form has a day picker over the seven days from the
   first shown, so a class can be put on any day from a phone's 3-day view or with
   the "Add a class" button. "Next: exams and deadlines" leads to the existing
   settings page, where each course drawn is an exam row with its name filled in:
   its date is all the student types, and a row left without one is a class with no
   exam, left out. Then the plan, the week and the feed, as after an import.

On a phone, drawing comes first: a timetable file is rarely at hand there, and the
demo is shared on phones.

**Why.** The planner needs the busy times and the exams; a timetable file carries
both, but many students have no export at hand (or a university without one), and
friends trying the demo on a phone have none. A week drawn in a familiar calendar is
the same information, given the way people already enter it.

**Rejected.** A separate timetable editor (a second calendar to learn; the plan's
own calendar already draws, drags and resizes busy times); typed rows as the main
way (they stay, for a browser without scripts, now with each row's kind); asking
for the exams before the classes (the exam rows can then be offered by name);
guessing an exam per drawn course (a date nobody gave is not one to plan to).

**Disclosed.** A drawn class is not a lecture: the planner's weekly topics (METHOD.md
§7) come from a timetable file's lectures only, so a drawn course is studied as one
subject until its exam. A plan with no exam and no deadline makes no sessions, and
says so on the next page. Checked in Chromium at 1280 and 390 px, light and dark.

## D33. An app on the home screen: installable, with an icon, and working offline

*Step 2 of the owner's readiness review (2026-10-12): "a real application that any
student could download tomorrow".*

**Chosen.** The site becomes an installable web app, the shortest way to an icon on
a phone with no app store in between:

1. **A manifest per plan** (`/p/<token>/manifest.webmanifest`): installed from a
   plan's page, the app opens that plan; from the home page, the start page. Its
   name is in the plan's language. Icons at 192 and 512 px, a maskable one for
   Android's shapes, an Apple touch icon, an SVG favicon.
2. **The icon** says what the app is about (the owner asked for "how it optimises
   neuroscience of learning"): a brain, and inside it recall over time. Memory
   falls; each review, at the right moment, brings it back; after each it falls
   less and the next can wait longer, which is what the planner's FSRS model does.
   Two other drafts were shown (the curve alone; a filled brain). *Replaced by the
   week's ring, D74.*
3. **A service worker** (`/sw.js`, from the root so it may answer for the whole
   site). A plan's pages and the calendar's data are asked of the server first, and
   the last answer is kept on the device; without a network that copy is shown,
   under a banner saying it is the plan as last opened and that changes wait. A
   page never opened shows an offline page, in the language of the page that
   registered the worker. The app's own files are kept and refreshed in the
   background. Forms are never kept or replayed.
4. **Installing.** Where the browser offers it (Chrome, Edge, Android), a card on
   Today and a button in Settings call its own prompt; on an iPhone or iPad, the
   card says how (Share, Add to Home Screen), since Safari has no prompt. "Not now"
   hides the card on that device. Settings say in words how to do it elsewhere.

**Why.** Students live on their phones; an icon is the difference between an app
and a link they lost. Offline matters on the metro and in lecture halls with bad
reception: the next session and the week are what a student opens the app for.

**Rejected, for now.** App store apps (developer accounts for the owner, Apple's
review, a wrapper to maintain: later, once the web app has users); push
notifications (step 4 of the review: they need the app installed on an iPhone,
which this step makes possible); keeping forms sent offline to send later (a report
sent twice, or late without saying so, is worse than "try again").

**Disclosed.** The pages are sent with `Cache-Control: no-store`; the service
worker keeps its own copy anyway, which is a choice: only a plan's pages, on that
device, the 60 most recent; deleting the plan tells the worker to forget them; the
privacy page and Settings say so. Checked in Chromium, also with the server
stopped mid-session; not on a real iPhone, where Safari's support for installed web
apps differs (the owner's check, step 1 of the review).

## D34. Italian

*Step 2 of the readiness review: the owner's friends, the demo's first users, are
Italian.*

**Chosen.** A third language, complete: every sentence of the pages, the service's
messages, the calendar events and the scripts (962 and 69 entries, the same keys as
French), dates in Italian words ("lunedì 12 ottobre", "lun 12 ott"), decimal
commas, English's plural rule ("1 giorno, 0 giorni"). The informal *tu*, as French.
The language comes from the plan, else the address's `?lang=`, else the browser; a
demo student is planned in the visitor's language. The footer and Settings offer
the three. `tests/test_i18n.py` checks every catalogue the same way, now also that
each translation keeps its markup.

**Disclosed.** Tasks typed in one line are read by rules in English and French
only; in Italian, the AI reads them if it is on, else the form asks for the date.
Moodle deadlines are still read from English event names (as before). The
translation was written by the assistant, not by a native speaker: the owner, who
is one, is asked to read it.

## D35. Accounts that last: passkeys and a recovery code

*Step 3 of the readiness review. The owner approved passkeys for sign-in on
2026-10-12, and `cryptography` with them (pywebpush, approved the same day for step
4, is built on it).*

**The problem.** A plan is its private address, as a calendar's secret link is. A
student who loses it (a new phone, a cleared browser, a closed tab before saving the
link) has lost the plan, the streak and the network with it; nothing could find it
again. A product students keep for years needs a way back.

**Chosen.** Two ways back to the address, and still no name, e-mail or password:

1. **Passkeys** (WebAuthn). In Settings, "Add a passkey": the device makes a key
   pair for this site behind the student's face, fingerprint or screen lock, and the
   site keeps the public half, the kind of device ("iPhone", "Mac", from the
   browser's own words) and when it was added and last used. On the home page,
   "Sign in with a passkey": the device offers the passkeys it has for this site
   (none is named by the server, so nobody learns which exist), signs a fresh
   challenge, and the server opens the plan it belongs to. Passkeys that sync
   (iCloud Keychain, Google Password Manager) open the plan on the student's other
   devices too. Up to ten per plan; each can be removed.
2. **A recovery code**, for when every device is gone: twenty characters from
   Crockford's alphabet (no I, L, O or U; about 100 bits), shown once, kept only as
   its SHA-256. It works once: using it opens the plan and shows a new one at once.
   Making a new one replaces the old. Typed by hand, case, spaces and dashes do not
   matter, and O and I are read as 0 and 1.
3. **A suggestion on Today** ("Keep your plan"), while the plan has neither; "Not
   now" hides it for two weeks.

**How it is checked** (`cps/passkeys.py`, `cps/accounts.py`). The server follows
WebAuthn Level 2: the client data says `webauthn.create` or `webauthn.get`, carries
a challenge the server issued for that purpose (and that plan), not older than five
minutes, used once, and the site's origin; the authenticator data is for this site
(the SHA-256 of its host name) with the person present; the key is ES256, Ed25519
or RS256; the signature covers the authenticator data and the client data's hash; a
signature counter that goes backwards is refused (a copied key), zero is allowed
(synced passkeys keep it there). Attestation is not asked for: the site does not
need to know which device made the key. The few bytes of CBOR involved are read in
the module itself, so the only new dependency is `cryptography`, part of the `web`
extra and imported only when a signature is checked. The user handle a passkey
stores is derived one way from the plan's token, never the token. Challenges are
kept in the database, not in a cookie: the service still sets none.

**Tested** with a simulated device (real keys and CBOR, each field spoilable) for
the three algorithms and every refusal, and against one registration and one
sign-in recorded from Chromium's own virtual authenticator
(`tests/data/chromium-passkey.json`); the whole flow was walked in Chromium at
desktop and phone widths, with a passkey synced to a second device.

**Rejected.** E-mail links (an address to keep and protect, mail to send, a
provider to pay, which the owner declined until launch); passwords (to hash, leak
and reset); "Sign in with Google or Apple" (a third party told of every sign-in, an
account with each); a WebAuthn library (more code and dependencies to trust, and
to ask the owner for, than the few checks above need; attestation, which such
libraries mostly add, is not used here).

**Disclosed.** A plan with neither a passkey nor a code cannot be found again
without its address; the home page says so. The relying party is the host name the
service is reached at (`CPS_BASE_URL`, or Render's), so passkeys made on one address
do not work on another, as for any site; on a computer, use `localhost`, not
`127.0.0.1`, which browsers refuse for passkeys. In the public demo passkeys work,
and are deleted with the demo when it restarts. Not tried on a real iPhone or
Android phone (the owner's check); Chromium's authenticator was virtual.

## D36. Kept while used, and the next semester at the same address

*Step 3 of the readiness review. The owner approved on 2026-10-12: delete an account
12 months after the student's last visit, instead of 30 days after the last exam
(D6).*

**Chosen.**

1. **Retention.** A plan, with everything kept under its address (the profile and
   the network's rows, the diary, the flashcards, the passkeys), is deleted 12
   months after the student last opened it (`Subscription.seen`, counted once a
   day: any of the plan's pages, a passkey or recovery-code sign-in), or after it
   was made if never opened since. A calendar app reading the feed does not count:
   it reads for ever, even when the student has forgotten the plan. Settings say on
   which day the plan will go; the privacy page says the rule. A plan saved under
   the old rule gets the new one at the next sweep, before anything is deleted, and
   a plan with no exam is no longer kept for ever (AUDIT item 52).
2. **The next semester** (Settings, "Next semester"; and on Today, once every exam
   and deadline is behind). The student brings the new timetable (a link, a file or
   a week drawn); its exams are found as at the start. Kept: the address and the
   calendar feed (nothing to subscribe to again), the week's hours and days off,
   the study window, the language, the appearance, AI, the Moodle link, the
   deadlines still ahead, activities drawn other than classes (work, training), and
   everything kept under the address. Put away: the old timetable, exams, plan,
   reports and moved sessions, the classes drawn, finished or past deadlines, past
   one-off activities. What was studied is kept as the sessions progress counts
   (`options["past"]`: start, length, kind, course, report), so the streak, the
   weeks, the trends and a group's goal go on across semesters.

**Rejected.** Keeping plans for ever (a promise the privacy page could not make);
deleting at the end of each semester (the history is what a streak and a trend are
made of); a new address per semester (the feed, the home-screen icon and the
network would have to move).

**Disclosed.** Until the new semester has an exam or a deadline, it has no plan, and
the Progress page waits for it; the past sessions are kept meanwhile. The calendar
feed shows the current semester's sessions only. With no e-mail address, nobody is
warned before a plan is deleted; Settings show the date.

## D37. A silkier interface

*The owner, 2026-10-12: "smooth out the graphic interface, it should be more silky
and Apple-like".*

**Chosen.** A pass over every page at phone and desktop widths, light and dark,
keeping the layout and changing how it feels:

1. **Apple's own patterns where the app had a web or Android one.** On a phone, a
   new task is the "+" in the top bar (the floating round button went, and with it
   AUDIT item 54); the tab bar's five tabs have the same weight (Focus no longer
   sits in a raised blue disc); every on/off choice is a switch instead of a
   checkbox (still a checkbox to the browser and to screen readers; in a
   high-contrast mode the plain checkbox comes back); a session card's colour is a
   capsule inside the card, as Calendar draws an event, instead of a stripe cut by
   the corner.
2. **Shapes.** Rounder corners everywhere, and continuous corners (a squircle,
   which curves into the straight edge instead of meeting it at a circle's tangent)
   on cards, fields, sheets and popovers where the browser can draw them
   (`corner-shape`); pills and circles stay round.
3. **Motion.** A press is quick and the release soft (a short scale-down, a longer
   settle); sheets rise with a long, gentle deceleration and no bounce; popovers and
   pages arrive with less travel; the top bar is see-through over the page while
   nothing is beneath it, and its material and hairline fade in as the page scrolls
   under it (scroll-driven animation; elsewhere it keeps its material); links to a
   section glide there. All of it stops under reduced motion, as before (D30).
4. **Type and spacing.** Headings balance their lines and paragraphs avoid a lone
   last word; a page's large title keeps its distance from the first card; a field
   in focus has a thinner, crisper ring.

**Rejected.** A component or animation library (the app has no build step and no
framework, on purpose); a web font (the system font is San Francisco on Apple
devices already); imitating "Liquid Glass" refraction (costly to draw on phones, and
a page that must stay readable without it); squircles drawn with SVG masks (heavy,
and they break shadows and focus rings).

**Disclosed.** Continuous corners and the scroll-linked top bar depend on recent
browser features; where they are missing, corners are circular and the bar is
always solid. Checked in Chromium only, at 390 and 1280 px wide, light and dark,
with motion on and reduced; not on an iPhone.

## D38. Reminders on the phone

*Step 4 of the readiness review. The owner approved `pywebpush` on 2026-10-12, and
asked that nothing cost money until launch.*

**Chosen.** Web Push: a notification a few minutes before each study session,
saying the course and the time, the kind of session and its length, and the first
sentence of what to do; tapping it opens the plan.

1. **Turning them on** (Settings, Reminders): per device, "Turn on reminders on this
   device" asks the browser's permission and subscribes to its push service; the
   device appears in the list, can be removed, and "Send a test reminder" sends one
   at once. When: 5, 10 (the default), 15, 30 or 60 minutes before, or never. On an
   iPhone or iPad, web push works only in the app installed on the home screen
   (D33), and the page says so there.
2. **Sending.** The web app checks every minute which sessions start within the
   lead time and sends each reminder once (a session is claimed before it is sent,
   and the claims are kept three days), to every device of the plan, in the plan's
   language; it is dropped if not delivered before the session starts. A device its
   push service no longer knows is forgotten. A server that was asleep through a
   session's window does not remind late.
3. **Keys and privacy.** The server signs every push with its own key pair (VAPID),
   made on first use and kept in the store, or given as `CPS_VAPID_PRIVATE_KEY`:
   nothing for the owner to create. Each reminder is encrypted for the device; the
   push service (Google, Apple, Mozilla or Microsoft, whichever the browser uses)
   carries it without being able to read it. The server posts only to those
   services' addresses (AUDIT item 55), never to an address of a client's choosing.
   The privacy page says what is kept: each device's push address and keys, and
   which sessions were reminded, for three days.

**Checked.** Unit and page tests (`tests/test_reminders.py`): which services, the
key, the devices, the timing, once only, the language, the pages; and what leaves
the server: posted through a fake push service, decrypted with the device's own key
as a phone would, and its VAPID signature verified. In Chromium (its full build;
Chrome has no push in an incognito-like profile): turning reminders on registered
with Google's push service, the server kept the device, a test reminder sent through
Google's real push service was accepted, and the service worker showed a pushed
reminder as a notification. The headless browser could not receive from Google
itself, so the last step, a reminder travelling to a phone, is the owner's check.

**Rejected.** E-mail (no address is kept, D35), text messages (a paid gateway), a
native app (an app store account and review: later), a keep-alive job pinging the
free demo so that it never sleeps (its host's terms were not checked, and it would
only hide the limit below).

**Disclosed.** Reminders need the server awake at the time. Render's free plan, which
runs the demo, sleeps when nobody uses it, so there reminders arrive only while
someone keeps it awake; the demo's Settings say so. A deployment with an always-on
instance (DEPLOY.md) has no such gap. Not tried on a real iPhone or Android phone.
The new dependency brings others (`requests`, `aiohttp`, `http-ece`, `py-vapid`).

## D39. Your university, from a list, and the classmates it finds

*Step 5 of the readiness review ("insert your university?", the owner asked; "do 5
first", 2026-10-13).*

**Chosen.** The profile's university is suggested as the student types, from a list
of about ten thousand universities (Hipo's university-domains-list, MIT licence,
trimmed to country, name and web domains in `src/cps/data/`, its notice beside it),
the student's own country first (from the plan's time zone, through `tzdata`'s own
table). A university chosen from the list is kept as the list writes it, with its
country, shown as a flag; one the list lacks can still be typed. The profile also
asks the year (1st to 4th or later, Master's, PhD, other, or not said). People shows
"At <university>": the others there, the same programme and year first. A store
made before gains the two new columns when it is opened.

**Why.** Classmates find each other only if they write their university the same
way; a list makes that likely without asking anyone to prove where they study.

**Rejected.** Checking the university by an e-mail address (none is kept, D35);
Wikidata (names in every language, but a large query to keep current; later, if the
English names prove a problem); a ranking of universities (D41's rule: no rankings).

**Disclosed.** The list names most universities in English ("University of Bologna",
"Polytechnic Institute of Milan"), so its search also matches the web domain
("unibo", "polimi"); a student typing "Politecnico di Milano" and one choosing
"Polytechnic Institute of Milan" do not meet. The list is community-maintained and
may lag behind mergers and renamings.

## D40. Study groups joined by a link

*Step 5 of the readiness review.*

**Chosen.** A group's page offers "Make an invitation link"; any member may make it,
and the owner may replace it (the old one stops working). Whoever opens the link sees
the group's name, its size and its weekly goal (never who is in it) and joins with
their own plan: on a device where a plan was opened before, "Join with my plan" (the
device remembers the address of the plan last opened, in its own storage, never
sent); else by pasting the link on their plan's Groups page; a student without a
handle chooses one first and comes back to the invitation. The link is shared with
WhatsApp's own link, the phone's share sheet, or copied. The group's size (8) and the
limit of 3 groups each still hold, and someone blocked by a member, or who blocked
one, is told the link does not work.

**Why.** Invitations by handle need the handles first; a group of friends starts on
a chat, with a link.

**Rejected.** Links that expire on a timer (the owner replaces a link that went too
far instead); showing members' handles to whoever has the link (they would leak to
anyone it is forwarded to).

## D41. The badge shelf

*Step 5 of the readiness review ("prizes and badges?", the owner asked).*

**Chosen.** Progress shows twelve badges, each with a picture, earned with the day it
was earned, or not yet with how to earn it: the six milestones of D8 (first session,
3, 7, 14 and 30 days in a row, a full week) and six habits that make study stick: ten
self-tests, an exam rehearsal, five sessions with the focus timer, a hundred
flashcard answers, an explanation shared, a new semester. They are derived from what
the student did, every time, as progress is; the day is when the habit was first
reached (the streak's days as D9 judges them). A badge is celebrated once (D30), the
milestones under the keys they had.

**Rejected.** Badges for hours studied, and any ranking or leaderboard (they reward
showing off time, not learning, and shame the rest, D9); prizes with money's worth
(a contest has legal rules to check first: the owner's call, later).

## D42. A few questions about the week: the trip, sport, a job

*The owner, 2026-10-13, after trying the app: "make the very first login more user
friendly by asking questions on when commutes happen, if the user does any sport or
job in what times of the week so that the planner can then block accordingly".*

**Chosen.** Setting up gains a page between the exams and the week ("Your week",
step 3): four questions, each a card, each skippable, the whole page too.

1. **How long is your trip to university?** No trip, 10, 20, 30, 45, 60 or 90
   minutes, one way. The trip is kept free before the day's first class and after
   its last, on each day with classes, from the timetable file or the classes drawn
   by hand (`service.commute_events`). Time between two classes stays free: a
   student who stays on campus can study there.
2. **Do you play a sport or train?** 3. **Do you have a job?** 4. **Anything else
   every week?** Each: a name (an example in grey), the days as seven pills, from and
   to. Each answer becomes weekly busy time, one row per day chosen, of the kind the
   question is about (Training, Work, Other), so it shows on the calendar in that
   kind's way and can be dragged, resized or removed there like any busy time. A
   second answer per question is behind "+ Another one"; more go on the calendar.

The answers plan at once. The trip's length is in Settings ("Trip to university,
one way") afterwards, and Settings links to the questions again to add more.

**Why the trip is a length, not times.** A timetable changes from week to week; a
student asked "when do you commute" would give this week's times, wrong by the
next. The trip's length is stable, and the timetable already says when the student
is on campus. A commute typed as weekly times (the calendar's Commute kind) is still
possible for a student whose trip does not follow their classes.

**Rejected.** A chat that asks one question at a time (the same four answers, slower,
and a form works without scripts); asking for study preferences here too (the study
window, days off and weekly hours are already on the page before, and asking twice
is not friendlier); guessing the trip from the university's address (a home address
is personal data the product does not keep, D6); counting the trip as study time
(flashcards on the bus): a good idea for the planning review, not a guess to make
silently.

**Disclosed.** The trip is put around every timed event of the timetable on a day,
all-day events aside: a personal calendar (a Google Calendar secret address) with
dinners in it gets a trip around dinner too, so its owner answers "No trip" and
draws a commute instead. Online classes are not told apart from classes on campus.
Checked in Chromium at 390 and 1280 px, light and dark, in English and French.

## D43. Before friends try it: feedback, a copy of one's data, terms, an error log

*Step 6 of the readiness review, which the owner asked for on 2026-10-13 ("then move
onto step 6").*

**Chosen.** Four things a pilot needs before people other than the owner use it:

1. **Send feedback.** From the footer of every page, the end of Today's panel and
   Settings: what it is about (something wrong, confusing, an idea, something liked)
   and a few words. Kept with the page it came from, its plan's address cut out, and
   the language; deleted with the plan. The owner reads them, newest first, at
   `/admin/<key>/inbox`, next to the reports to review (D20). No reply is possible:
   the app knows no e-mail address (D35), and the form says so.
2. **Download a copy of my data.** One JSON file from Settings: the plan's document
   (the timetable as read, settings, exams, busy times, every report), its log, and
   the plan's rows of every table (`store._EXPORT`), with its posts' photos in
   base64. Another student appears by their handle only. A test fails when a new table
   is neither in the copy nor left out with a reason. Left out: secrets of the server
   or of a device (a passkey's public key, a push address and its keys, the recovery
   code's digest), which say nothing about the student.
3. **Terms of use, a draft.** `/terms`, in the three languages, in plain words: free;
   the address is the key; a plan is advice, the student stays in charge; what one
   posts stays theirs; 15 or older for the network; the pilot may be slow or down;
   leaving. It says at the top that it is a draft not yet read by a lawyer, and it
   names no law or court: those are the owner's to choose with one.
4. **An error log.** An error the server did not expect is counted, by route
   template (never the address), kind, message and the last lines of code, and the
   student sees a page that says the mistake is the app's. An error in a page's
   script is sent by `errors.js`, loaded first on every page, at most five a page
   and ten a minute per address. One row per kind of error, with how often and when
   it last happened; plans' addresses, tokens and e-mail addresses cut out of every
   text; kept 30 days after the error last happened.

**Rejected.** A hosted error tracker or a feedback widget from a third party (a
script and a company receiving students' pages, against D6); an e-mail address for
feedback (it would have to be published and read, and students would have to give
theirs); the server's log as the error log (gone at every restart on the free host,
and blind to the browser); a PDF for the copy (JSON is what the GDPR's portability
means: readable by a person and by another program).

**Disclosed.** The terms are a draft for the pilot, not legal advice. A browser that
blocks `sendBeacon` and `fetch` to the site sends no errors. The error log keeps an
error's message cut to 300 characters: a message that quotes what a student typed
keeps what fits. Checked in Chromium at 390 and 1280 px.

## D44. Silence is not success: a self-test not reported counts as unknown

*Phase A, item A1 of docs/ENGINE-REVIEW.md (weak spot W4), approved by the owner on
2026-10-13. Replaces, for self-tests, the planner's rule that a session not reported
counts as done as planned, and the line of D24 that the forecast counts "an
unreported one as done".*

**Chosen.** A self-test (a first review or a review) with no report a day after it
ended (`service.UNREPORTED_AFTER`) is replayed as "unknown": it stays on the
calendar and in the feed, but its topic gains no memory from it, so the plan brings
the topic back as if it had not happened. Until a day has passed it still counts as
done as planned, so the plan does not change the minute a session ends. A late
report, of any kind, counts again from then. The exam forecast on Trends says how
many self-tests it did not count, and sends the student to Today, which already asks
about the past week. Deadline work and exam practice not reported still count as
done: no memory hangs on them, and doubting them would plan work twice.

**Why.** Students already judge what they know too kindly: most reread rather than
test themselves and feel they know material they do not [ref:karpicke2009]. A plan that took silence for success would show a student who
stopped reporting as perfectly on track, and its forecast would be least true for
the students who most need it. Progress and the streak already refused it (D8, D9);
the planner now agrees with them.

**Rejected.** Treating silence as skipped (the session would vanish from the
calendar and the feed, as if it had not been planned); asking the moment a session
ends (a push for every session is noise; the reminder comes before, D38); a shorter
grace (students report in the evening for the day).

**Measured.** The benchmarks are unchanged: they replay every session as reported.
Tests pin the rule: overdue self-tests are unknown, tasks and practice are not, a
session within its day still counts, a late report counts again, an unknown session
stays in the feed, and a silent week leaves every doubted topic less stable than the
same week reported.

## D45. When the student studies best, and a pause after training or work

*Phase A, item A2 of docs/ENGINE-REVIEW.md (weak spot W1), approved by the owner on
2026-10-13.*

**Chosen.** The questions about the week (D42) ask "When do you study best?":
morning, afternoon, evening or no preference; Settings can change it. Each day's free
time is then cut into blocks nearest that part of the day (`plan.tile_free_time`
with `around`: 15:00 for the afternoon, as late as the study window allows for the
evening), and, when it is busy, as near to it as the day allows. Morning and no
preference keep the earliest free time, exactly as before (a test compares the new
code with the old on 400 random calendars), so a student who does not answer, and
every benchmark row above the new table, is unchanged. Half an hour after training
or work stays free (`service.PAUSE_AFTER`), to get home and eat; it is free time
kept, not an event on the calendar. Other weekly busy time gets no pause: it can be
anything, a choir or a nap.

**Why.** About 60% of 14,894 students were "jet-lagged" by their class times, and
the mismatch went with lower grades [ref:smarr2018]; that is correlational and from
one university, and the laboratory evidence on the time of day is mixed and small
[ref:bettencourt2024]. So the answer is the student's preference, not a rule about
chronotypes: a session at a time a student keeps is worth more than one at a time
the model prefers. Exercise a few hours after learning did not hurt recall
[ref:vandongen2016], so training after study is no problem, and the pause is about
logistics, not memory.

**Rejected.** Asking for exact hours (a second study window the student would have
to maintain; Settings already has one); a chronotype questionnaire (minutes of
questions for a preference the student can state in one tap); a pause after every
busy time (it would eat the gaps between classes).

**Measured.** `benchmarks/rule_vs_planner.py`, last table, the assistant with
Sundays off and 4.5 hours of practice. Mean predicted recall at the exams is the
same within 0.005 for every preference at 12, 15 and 18 hours a week (0.923, 0.919,
0.918 at 15 hours), and the evening's lowest topic is higher than the morning's
(0.772 against 0.755 at 15 hours). Which topics reach 90% moves, because many sit
just around the line: the afternoon gives 31, 51 and 59 of 69 topics against 30, 51
and 60 for the morning; the evening 32, 45 and 56. The evening at 15 and 18 hours is
the one real cost, four to six topics under the line. It is disclosed, not hidden:
a session kept in the evening is worth more than one skipped in the morning, which
the benchmark cannot see.

## D46. Exam practice sized by the course, taking turns, mixed

*Phase A, item A3 of docs/ENGINE-REVIEW.md (weak spot W6), approved by the owner on
2026-10-13.*

**Chosen.** Exam practice before an exam is sized by the weeks its course was taught
(weeks with a lecture in the timetable before the exam, those before the plan
included): 1.5 hours for every four weeks, at least 3 (`service.practice_hours_for`).
A twelve-week course keeps the 4.5 hours every exam had; a four-week module gets 3; a
sixteen-week course 6. A course with no lectures in the timetable keeps 4.5 hours.
Settings offers "Sized by each course" (new plans) or the same hours for every exam,
and each exam's row can set its own hours. Plans made before D46 keep the 4.5 hours
stored with them. When several exams are in their last two weeks, the one with the
most practice left per day before it gets the block: exams in the same week take
turns, and the nearest wins once it falls behind. Every practice session asks for
the kinds of question mixed as the exam will mix them, not one chapter at a time.

**Why.** Practice tests beat restudying [ref:adesope2017], and mixing problem types
beat blocking them on a delayed test, in a randomised classroom trial
[ref:rohrer2020]. Before D46 the assistant did all of one course's practice before
the next course's, so with six exams in five days the last course's practice came in
one run of days, and every course got the same hours whatever its length.

**Rejected.** 1.5 hours per three weeks, the review's first figure: it gives a
twelve-week course 6 hours, taken from the self-tests of the last fortnight, for an
amount the evidence does not fix either way; four weeks keeps today's hours for a
typical semester and scales from there. Nearest exam first (the blocked order above);
round-robin regardless of dates (it would starve an exam that is close).

**Measured.** The benchmark semester's six courses were each taught 11 weeks (a test
pins it), so sizing gives each 4.5 hours, and `benchmarks/rule_vs_planner.py` is
unchanged: 174 sessions, 51 of 69 topics at 90% or more. On it, practice now takes
turns: no course has two practice sessions in a row, and each is done before its
exam (a test). How much practice is right is not measured: the memory model does not
count practice at all, so no benchmark can show what it is worth.

## D47. A weekly budget offered from what is kept

*Phase A, item A4 of docs/ENGINE-REVIEW.md (weak spot W7), approved by the owner on
2026-10-13.*

**Chosen.** When each of the last three full weeks of a plan had fewer than 70% of
its past sessions done, and at least one session reported, Today offers a weekly
budget equal to the hours kept, in whole blocks and at least two
(`service.budget_offer`). The card says what was kept against what was planned, and
what the plan predicts at the exams with the smaller budget and with the present one
"if every session is kept". One tap ("Plan 4.5 hours a week") makes the plan again
with it; "Not now" leaves the budget as it is and asks again after three more full
weeks. Nothing changes without the tap.

**Why.** A plan nobody follows schedules nothing: when the student skips at random,
the rules no longer decide which topics get the time. A smaller plan the student
keeps lets them choose again, the most faded topic first. If-then plans raise goal
attainment (d = 0.65 over 94 tests, [ref:gollwitzer2006]): a plan matched to the
week the student actually has is the kind they carry out. This is a product
judgement, not a measured effect on learning (the review's verdict on W7).

**Rejected.** Shrinking the budget silently (the student would not know why the plan
changed, and a bad fortnight would cut a good plan); offering after one or two weeks
(an exam week or an illness is not a habit); counting a week with nothing reported
as kept nothing (silence is unknown, D44: Today asks for reports instead); hiding
the cost (the card says how many fewer topics the smaller plan predicts, even when
that argues against taking it).

**Measured.** Tests on the sample semester: with one session in three done for three
weeks (40, 30 and 30% kept, about 5 of 15 hours), the offer is 4.5 hours; with two in
three (70, 70 and 60%), there is none, because 70% is not under 70%; with nothing
reported, none; with two full weeks only, none; "Not now" holds for three weeks. No
benchmark: the benchmarks assume every session is kept.

## D48. Quick self-tests in the gaps between classes, and on the way

*Phase B, item B1 of docs/ENGINE-REVIEW.md (weak spot W2), approved by the owner on
2026-10-14.*

**Chosen.** Free time too short for a study block but at least an hour (with
90-minute blocks: exactly an hour, between two classes or between the study window's
edge and a class) holds a quick self-test of 45 minutes, 15 left to get to the next
class (`plan.short_gaps`, `service.QUICK_SLACK`). At most one a day, the day's first
such gap. Only the self-testing rule uses it: deadline work and exam practice need a
full block. The weekly budget is counted in minutes, so a quick self-test spends 45
of the week's minutes and a block 90; with blocks alone this is the old count
exactly. When the student says they can study on the way (train, bus), each trip of
half an hour or more holds a quick self-test too, for the length of the trip. New
plans have quick self-tests on (Settings: "Quick self-tests in the hour between two
classes"); plans made before D48 keep them off until the student turns them on. On
the way is off until the student says so, in the trip question or in Settings.

**Why.** The review found hour-long gaps wasted: the sample semester has 35 of them,
about two a week. Retrieval practice works in short sessions too: what matters is
recalling before checking [ref:adesope2017], and a gap an hour long is time enough
for five questions and their answers. Half-hour gaps are left free: that is the walk
between rooms.

**Rejected.** A quick self-test in any leftover free time (the tail of a long free
stretch would make a 2¼-hour session out of a block and a quick one); more than one a
day (the day's cap on blocks is there for fatigue); quick deadline work (a task's
hours are counted in blocks); studying on every trip without asking (many students
drive or walk).

**Measured.** `benchmarks/rule_vs_planner.py`, last rows: with quick self-tests, at
15 hours a week, 184 sessions instead of 174 (152 blocks and 32 quick ones), 53 of 69
topics at 90% instead of 51, mean recall at the exams 0.934 instead of 0.923, the
lowest topic 0.801 instead of 0.755, in 252 hours studied instead of 261; at 12 hours
34 instead of 30, at 18 hours 60 as before. **The limit:** FSRS counts a review, not
its length, so in the model a 45-minute self-test raises a topic's memory as much as
a 90-minute one, which it does not in a student; part of that gain is the model's,
not the student's. Without quick self-tests the plan is the same as before (a test).

## D49. How much an exam weighs, only between topics fading together

*Phase B, item B2 of docs/ENGINE-REVIEW.md (weak spot W5), approved by the owner on
2026-10-14.*

**Chosen.** Each exam can weigh less, as usual or more (Settings, beside the exam;
0.5, 1 and 2). The self-testing rule still takes the most faded topic, except among
the topics fading together, within 0.06 of predicted recall of the most faded
(`assistant.WEIGHT_TIE`): there the topic whose exam weighs most goes first. A
topic more faded than that is never passed over, so no course is left without
self-tests. With every exam as usual, the plan is the same as before.

**Why.** Students do not value every exam alike (credits, a course they must pass,
one they have already passed once). The review judged this a product need, not a
learning finding, so the weight only reorders near ties: it cannot starve a course,
and it does not change how many sessions there are.

**Rejected.** A weight multiplying how often a course is reviewed (it would starve
the light courses under a tight budget); a desired retention per course (FSRS's own
knob: it changes what "ready" means, and the forecast would then show each course
against a different line); a tie of 0.03, tried first: at 18 hours a week the heavier
course's recall at its exam went down instead of up.

**Measured.** `benchmarks/rule_vs_planner.py`, last table, Algebra 3 weighing more or
less: its mean predicted recall at the exam goes from 0.856 to 0.881 (more) or 0.814
(less) at 12 hours a week, from 0.897 to 0.923 or 0.856 at 15, from 0.931 to 0.935 or
0.919 at 18. The other courses pay for it: mean recall over all topics 0.923 against
0.915 (more) at 15 hours, and the lowest topic falls at 18 hours (0.872 against
0.820). A test pins that the heavier course is remembered better at all three budgets
and that every course still gets self-tests.

## D50. A heavy week is more than one topic; a poor self-test asks for a full block

*Phase B, item B3 of docs/ENGINE-REVIEW.md (weak spot W8), approved by the owner on
2026-10-14.*

**Chosen.** A week of one course with more than three hours of its lectures becomes
as many topics as it has three-hour shares, its lectures split in the order taught
("week of 05 Oct (1 of 2)", each available once its last lecture is over;
`service.LECTURE_HOURS_PER_TOPIC`, `service._week_parts`). Up to three hours, one
topic, as before. And after a self-test that went poorly (nothing or only some
recalled, or a lapse), the topic's next self-test waits for a full block: it is not
given a quick 45-minute one (D48).

**Why.** One 90-minute self-test cannot cover six hours of lectures as it covers
three: a week of a lab-heavy or intensive course was one topic, reviewed as if it
were a light one. Splitting by the lectures as taught keeps each part a real piece
of the course and each review honest about its size. A topic the student could not
recall needs relearning, not a quick check, which is what a short session is for.

**Rejected.** A topic's weight by hours inside the memory model (FSRS has no notion
of how much material a card holds; two topics model two reviews honestly); splitting
by fixed hours inside a lecture (a lecture is the unit a student remembers); a longer
than usual block after a poor self-test (it would break the student's chosen session
length; a full block instead of a quick one keeps it).

**Measured.** The sample semester has no week over three hours of one course (19
weeks of 1.5 hours, 65 of 3), so `benchmarks/rule_vs_planner.py` and
`benchmarks/semester.py` are unchanged. Tests pin the split (1.5 + 1.5 + 1.5 hours:
two topics of two and one lectures; six hours: two of two), a heavier Algebra 3
(twice the topics, the other courses unchanged), a US timetable with two lectures and
a lab a week (tests/test_generality.py), and the full block after a forgotten
self-test.

## D51. A warm-up before today's lectures, opt-in

*Phase B, item B4 of docs/ENGINE-REVIEW.md, approved by the owner on 2026-10-14.*

**Chosen.** In Settings, "A warm-up before each lecture" (off unless the student
turns it on). Today then lists the day's lectures still ahead, of the courses being
planned, with one instruction: two minutes before each, write two questions you
think it will answer and guess the answers (`service.warm_ups`). Nothing is
scheduled: no session, no block, nothing in the feed, no hours from the week's budget.

**Why.** A test before learning helps: classroom studies report about 12 to 13 points
higher on later exams [ref:pan2023], as summarised by [ref:sana2023]; wrong guesses
help too, because the student then notices the right answer. Two minutes cost almost
nothing, so the prompt need not take a slot of the plan.

**Rejected.** A scheduled warm-up session (a slot before each lecture is often the
trip or the walk between rooms; and it would spend the budget on something the model
cannot value); questions written for the student (the app does not know what a
lecture will cover; Claude could guess from a course name, but D12 keeps AI opt-in
and capped, and a guess at the syllabus is not worth it here); on by default (an
unasked prompt on every class day is noise).

**Measured.** Nothing: the memory model has no notion of a pretest, and the plan is
the same with it on (a test). Whether students use it is a question for the pilot
(D15), which counts Today's visits but not this card.

## D52. The product runs on FSRS-6; the research planner stays on FSRS-4.5

*Phase C, item C1 of docs/ENGINE-REVIEW.md, approved by the owner on 2026-10-14.*

**Chosen.** FSRS-6 with its default weights (`memory.FSRS_6`), implemented in
`memory.py` beside FSRS-4.5 and checked against py-fsrs 6.3.2 [ref:py-fsrs-6.3.2]
on two trajectories to 2e-12 (`benchmarks/fsrs6_reference.py`, pinned in
`tests/test_memory6.py`; invariant 9). A plan made by `make_schedule` (the
assistant, every student's plan) names its model in its preferences, `fsrs-6` from
now on; replays, the exam forecast, each self-test's gain, the recall curve and the
flashcards (`cards.MODEL`) all ask `service.model_of(plan.settings)`. A plan made
before D52 says nothing and keeps FSRS-4.5 until its next refresh, which makes it
again from its history with FSRS-6. A flashcard's stored stability and difficulty
carry over; its next answer updates them with FSRS-6.

**Why.** FSRS-6 predicts recall better on the open benchmark's review logs: log loss
0.3460 against FSRS-4.5's 0.3625 [ref:srs-benchmark]. It has a formula for a review
less than a day after the last, which a flashcard answered "Again" gets ten minutes
later (D29 had to work around its absence). And per-student parameters (C2) are
fitted in FSRS-6's form, so the product must run it first.

**Rejected.** Moving the research planner too: `clock.py`'s value functions and
their admissible bounds were built and checked on FSRS-4.5's curve (invariants 1
and 2), and re-deriving them buys the product nothing, since the product runs the
assistant (AUDIT item 36). `benchmarks/rule_vs_planner.py` compares the planner and
the rules on one model, FSRS-4.5, so every number it prints is unchanged. FSRS-7: on
default parameters no better than FSRS-4.5 on the benchmark (0.3620). A dependency
on py-fsrs at run time: the model is 21 numbers and a few formulas, and py-fsrs is
only a test dependency (the `dev` extra), to pin ours.

**Measured** (`benchmarks/fsrs6_product.py`, the synthetic semester of 69 topics,
Sundays off, 4.5 hours of practice per exam, every review assumed to succeed). The
plans differ by a session or two. Scored by FSRS-6, the plan made with FSRS-6
against the plan made with FSRS-4.5:

| hours a week | at 90% or more | mean recall at the exams | lowest |
|---|---|---|---|
| 12 | 31 against 30 of 69 | 0.874 against 0.874 | 0.747 against 0.747 |
| 15 | 44 against 50 | 0.916 against 0.923 | 0.793 against 0.792 |
| 18 | 58 against 63 | 0.944 against 0.944 | 0.849 against 0.875 |

A mixed result, said as such: the assistant is a rule (the most faded topic first),
not an optimiser, so a better model does not make its plan better on every measure.
At 15 hours the FSRS-6 plan leaves one topic at a single review where FSRS-4.5's leaves
two, and more topics just under 90%. (Re-run for D246, the last self-test on an exam's
day: until then FSRS-6's plan reviewed every topic twice and its lowest recall was 0.829.) The reason to move is the forecast, not the plan: a student reads
predicted recall on Today, Progress and every self-test, and FSRS-6's is the better
prediction. The two models also disagree on the same sessions: FSRS-6 puts the
lowest recall of FSRS-4.5's own 15-hour plan at 0.792 where FSRS-4.5 says 0.755.
Neither is checked against students yet; that is Gate C's log loss and the pilot's
(D15).

## D53. A student's own memory parameters for their flashcards, from 400 answers

*Phase C, item C2 of docs/ENGINE-REVIEW.md. The owner chose, on 2026-10-14, our own
NumPy fitter over py-fsrs's optimizer, which brings PyTorch.*

**Chosen.** Once a student has given 400 flashcard answers a day or more after the
card's previous one (`fitting.MIN_REVIEWS`), their cards are scheduled with FSRS-6
parameters fitted to their own answers (`cps/fitting.py`); fitted again each time
those answers have grown by a quarter (`cards.REFIT_GROWTH`), from the 1,000 cards
answered most recently. The fit is the most probable set of the 21 parameters under
a prior centred on the population's: each parameter on a 0-to-1 scale between
py-fsrs's bounds (the four first stabilities on a log scale), the summed log loss of
the answers plus the squared distance from the defaults over twice 0.02 squared,
minimised by Adam on finite differences, its step annealed, every parameter set
replayed at once with NumPy. It takes seconds, so the web app runs it after the
answer that makes it due. It is kept in `card_fits`, goes in the plan's copy and is
deleted with the plan. The Flashcards page says which: "fitted to your own memory,
from N of your answers", or how many answers are still to come.

**Why.** Population parameters are wrong for a student in the same direction every
time (the engine review's W3). A fit to the student's answers corrects that once
there are enough of them; before, it chases noise, so the threshold is measured,
not guessed.

**Rejected.** py-fsrs's optimizer (PyTorch on a free server, for 21 numbers). A
looser prior: with 0.05, the fit gains a little more at 400 answers but costs a
student who is the population +0.0017 ± 0.0005, and 0.1 and 0.2 are worse
(`benchmarks/personal_fsrs.py --prior`, on 16 other students). The fit for the
plan's topics: a week of lectures is not a flashcard, and a semester at 15 hours a
week has 155 self-tests (`benchmarks/fsrs6_product.py`), under the threshold; the
plan keeps the population's parameters.

**Measured** (`benchmarks/personal_fsrs.py`: 20 made-up students, ten new cards a day
for 120 days, scheduled as the product schedules them, each fit tested on the three
weeks of answers after it; mean change in log loss against the population's
parameters, with its standard error):

| answers | students whose parameters differ | better off | gap closed | students who are the population |
|---|---|---|---|---|
| 200 | -0.0016 ± 0.0006 | 70% | 29% | +0.0001 ± 0.0001 |
| 400 | -0.0035 ± 0.0009 | 90% | 49% | +0.0002 ± 0.0002 |
| 800 | -0.0054 ± 0.0012 | 90% | 56% | +0.0001 ± 0.0002 |

The threshold is the fewest answers at which the fit is better by more than two
standard errors, for at least three students in four, and costs a student who is
the population less than 0.001: 400. The gain is small, as the gap it closes is
small: at 400 answers, 0.4237 with the population's parameters, 0.4124 with the
student's own. These are simulated students: how far real students are from the
population (each parameter times e^N(0, 0.3)), how they choose a grade and how many
new cards they already know are assumptions in `cps/fitting.py`. Whether it holds
for real students is the pilot's to measure (Gate C, D15).

## D54. CP-SAT tried against the rules: the rules stay

*Phase C, item C3 of docs/ENGINE-REVIEW.md. The owner approved OR-Tools on
2026-10-14 as an optional extra (`trial`) for a benchmark only; the product keeps
the rules unless the trial clearly wins.*

**Chosen.** The rules. `benchmarks/cpsat_trial.py` places, with CP-SAT [ref:or-tools],
in the same free blocks as the assistant: every review FSRS-6 would give a topic if
each came when its recall falls to 90% (from three days early to five late, or
dropped), three blocks of practice per exam in its fortnight, one thing a block, the
week's budget, a topic's reviews in order; a stated objective (a dropped review
100, a topic's next review 1,000, a missing practice block 100,000, a day early 1, a
day late 3). Once for the semester, and re-solved each week over the next four from
the topics' states, as the assistant replans. Both scored by the same FSRS-6
replay, every review assumed to succeed:

| hours a week | planner | at 90% or more | mean recall at the exams | lowest |
|---|---|---|---|---|
| 12 | rules | 31 of 69 | 0.874 | 0.747 |
| 12 | CP-SAT, re-solved weekly | 34 | 0.757 | 0.504 |
| 15 | rules | 44 | 0.916 | 0.793 |
| 15 | CP-SAT, re-solved weekly | 46 | 0.832 | 0.527 |
| 18 | rules | 58 | 0.944 | 0.849 |
| 18 | CP-SAT, re-solved weekly | 63 | 0.921 | 0.534 |

Solved once, CP-SAT is worse on every measure (20, 33 and 42 topics at 90%).
Re-solved weekly, it brings a few more topics to 90%, but leaves others far behind
(the lowest recall about 0.53 against 0.76 to 0.85) and the mean lower. The rules
choose by each topic's current predicted recall, the most faded first; the linear
model places reviews near ideal days that do not move when a review lands off its
day, and a weight cannot say how faded a topic is. Not a clear win, so nothing in
the product changes, and OR-Tools stays out of it.

**Rejected.** Recall inside the model (FSRS is not linear; piecewise
approximations make a larger model and a project of its own); weights tuned until
CP-SAT wins on this one semester (invariant 13). Found on the way: a first version
whose missing practice cost less than a dropped review skipped every practice block
to place more reviews; practice now outranks reviews, as in the rules. And wall-time
limits made a row depend on the machine; the solver now stops on a deterministic
work limit, with one worker and a fixed seed.

## D55. Predicted against reported recall, in the pilot's measures

*Gate C of docs/ENGINE-REVIEW.md ("log loss of predicted against reported recall on
our own data"), which also builds Phase D's first item.*

**Chosen.** `cps metrics` (`service.calibration`) prints the mean log loss of the
recall the product predicted, over what students then reported, lower is better:
flashcard answers a day or more after the card's previous one, predicted by FSRS-6's
defaults and by FSRS-4.5's (D52); the answers given after a student's own parameters
were fitted, by those and by FSRS-6's defaults, so the fit is tested on answers it
never saw (D53); and every self-test answered with how much was recalled (D25),
against the recall its plan predicted. Each with how many answers and students it
rests on.

**Why.** D52 and D53 rest on an open benchmark and on made-up students. Whether
FSRS-6 predicts these students better than FSRS-4.5, and whether their own
parameters predict them better still, is a number to read from their answers.

**Rejected.** A calibration chart (predicted against observed, by bins): with 10 to
20 students the bins are too thin to read, so the counts come first (D15).

**Measured.** Nothing yet: nobody uses the product. The tests check the measure on
made-up answers: it equals the fitter's own log loss, and counts only the answers
after a fit.

## D56. How an exam went, asked after it, shared only with consent

*Phase D, item D2 of docs/ENGINE-REVIEW.md; the owner said to start Phase D on
2026-10-14, which this item's approval (the question and its privacy line) was
waiting for.*

**Chosen.** For three weeks after each exam (`EXAM_ASK_DAYS`), Today asks the two
questions the plan named: "How did the course exam go?", one tap among five answers
(passed, and well; passed; just passed; not passed; did not sit it), with a mark if
the student likes, written as they write it (27/30, 14/20, B+); and "Did the plan
help?", if they like (yes, a lot; a little; not really; I did not follow it). Then a
box, unticked, that lets the owner read the answers.
"Rather not say" keeps only that it was asked. The answer is kept in the plan
(`exam_results`), so it goes in the plan's copy and is deleted with it, beside the
recall the model predicted for that exam from the sessions reported, as it stood
when the answer came (`recall_predicted`). `cps metrics` lists the shared answers,
each with its prediction, without course or plan, and only counts the others (D55).
The privacy page says all of this, in English, French and Italian.

**Why.** Every number the plan shows is a prediction, and until now nothing checked
one against an exam. A result per exam is the outcome students care about; set
beside the recall predicted for it, a pilot of 10 to 20 students can show whether
higher predictions go with better results, as counts to read rather than rates to
test (D15).

**Rejected.** A numeric grade on one scale: marks are out of 30 in Italy, 20 in
France, letters elsewhere, so the five answers are what is compared and the mark is
kept as written (invariant 13). More questions than the two (how prepared, hours spent):
each one costs answers, and the plan already knows the hours. Consent ticked by default, or
the answer sent anywhere without it. Asking by e-mail: the app does not know one.

**Measured.** Nothing yet: no exam has passed for anyone using it. The tests check
the question's three weeks, the consent and what the measures show.

## D57. Polish: type, buttons, smoothness

*The owner, 2026-10-14: "polish the design of font, buttons, smoothness, etc."*

**Chosen.** A pass over the stylesheet and two scripts, keeping every page's layout
and words (no new sentence, so nothing new to translate):

1. **Type.** Large type (page titles, the big numbers of Today, Progress and
   Focus) takes the display cut of the system face where there is one: SF Pro
   Display on Apple devices, Segoe UI Variable Display on Windows; body text keeps
   the text cut. Titles are a little tighter; numbers that change (counts, badges,
   stats) use tabular figures, so they do not shift sideways as they count up (D30).
2. **Buttons.** A button whose answer takes more than 150 ms shows a small spinner
   in place of its words until the answer comes, both for forms sent in the
   background (ui.js) and for ordinary ones (motion.js, cleared if the browser
   brings the page back from its cache); its neighbours stay disabled as before.
   The large buttons are capsules, as iOS draws its large buttons. Taps do not
   wait for a double-tap zoom.
3. **Smoothness.** Disclosures open and close with a short ease where the browser
   can animate to "auto"; fields ease into their focus ring; scrolling inside a
   panel, sheet or menu stops at its end instead of dragging the page behind it.
4. **Details.** The selected segment of a segmented control is white in light mode
   and gray in dark (it was the card colour, nearly invisible on dark); the selected
   tab's icon is filled; the flashcards card on Focus has the chevron the other
   cards that lead somewhere have; selected text and the caret take the app's tint;
   the footer sits at the bottom of a short page instead of halfway up.

Three defects found on the way, fixed here (AUDIT items 62 to 64): the field rule
inside cards used the `background` shorthand and so wiped the chevron of every select
in a card; a rule meant for a card's caption also shrank the number that counts up
beside it ("4/8" on Progress); and the segmented thumbs above in dark mode.

**Rejected.** A web font (San Francisco is already the face on Apple devices, and a
download costs every first visit); a spinner library or an animated SVG (one CSS
ring); a spinner at once on every press (most answers come in under 150 ms, and a
flash of spinner reads as a flicker); animating disclosures with a script (the CSS
way needs nothing and falls back to opening at once).

**Disclosed.** As D37: checked in Chromium only, at 390 and 1280 px wide, light and
dark, with motion on and reduced; not on an iPhone or in Firefox. Under reduced
motion the spinner is a still ring and disclosures open at once. The display cut
depends on the device's fonts; where it is missing, large type uses the text cut.

## D58. The home page: room to breathe, a field of neurons, a softer dark

*The owner, 2026-10-15, on the demo's home page: the slogan was stuck to the rest,
the page was all blocks, they wanted something "neuro-inspired, dynamic, flowing",
and the black theme was overwhelming.*

**Chosen.**

1. **Room.** The pitch (headline, one paragraph, the button) fills most of the first
   screen, centred, with space around it; the headline is larger. The demo's button
   is right under the pitch, with a link down to the ways in; what the demo is
   follows in two small lines instead of a card. The setup steps moved from above
   the headline to where setup starts.
2. **A field of neurons** behind the pitch: about fifty neurons joined by curved
   synapses, in the app's blue, violet and teal, over a slow aurora glow. Signals run
   along fourteen synapses at their own pace, the neurons glow and fade, the field
   drifts. It is one SVG in the page, drawn once by a seeded script
   (`python -m cps.web.neural`, checked by a test), coloured and moved by CSS, faded
   behind the words. The headline's last words take the same colours.
3. **Flowing, not blocks.** The two ways in are glass over a quieter glow, edged with
   the field's colours, and lift a little under the pointer; "Already have a plan?"
   is a passage under a hairline, not another box; the four promises are nodes on
   one line (a column on a phone) instead of four boxes, the fourth no longer alone
   on its row. The setup steps everywhere are nodes on a line, the current one
   alight. As the page scrolls, each part rises into place.
4. **A softer dark,** for every page: the background is a blue-black ink (#0e1015)
   instead of pure black, the cards a little lighter (#1a1c23). The course colours
   still pass every check of the reference palette's validator on the new surface
   (lightness band, chroma, colour-blind separation, contrast).

After a failed start the hero is short and the message sits with the forms, so it
is not a screen below the pitch.

**Rejected.** A canvas animation with a script (the page must read the same without
scripts, and a canvas costs a frame loop even when nothing changes); a WebGL
background (heavy on phones, nothing to show without it); a video (weight, and no
light and dark); a photo or an illustration of a brain (literal, and it would date
the page); pure black kept for OLED screens (the owner found it overwhelming, and
the ink costs almost nothing on them); a web font.

**Disclosed.** Checked in Chromium only, at 1440 and 390 px, light and dark, with
motion on and reduced: under reduced motion nothing moves and nothing is hidden.
The field is decoration, hidden from screen readers. Masks, gradient text and the
scroll-linked rise need recent browsers; elsewhere the field has hard edges or the
parts are simply there. The field keeps running while the home page is open, which
costs some battery on a phone; not measured.

## D59. The calendar shows the whole day

*The owner, 2026-10-15: "the calendar should show the whole 24h, not just 8 to 23".
Step 1 of the plan agreed that day (the next steps: changing a lecture, lectures that
become tests, the tips).*

**Chosen.** The calendar's grid runs from midnight to midnight in every view (Day,
3 Days, Week), with midnight named at the top, as Apple Calendar draws it. It still
opens where it did: at the start of the study window, or an hour and a half before
now on today; the hours outside the study window stay shaded. Nothing else changes:
the planner still studies only inside the window, and the student's own busy times
and classes can now be drawn at any hour.

**Rejected.** Growing the grid only when an event falls outside 07:00 to 23:00, as
before: a class at 07:30 is on the grid, but the student cannot draw a 06:00 run or a
night shift on an empty morning. A setting for the visible hours: one more question
for something scrolling already answers.

**Disclosed.** The grid is 1,296 pixels tall at every width; the page scrolls inside
it. An event that crosses midnight is still cut at midnight, as before. Checked in
Chromium at 1280 and 390 px.

## D60. A class of the timetable is the student's to skip

*The owner, 2026-10-15: lecture blocks "cannot be locked in, because if one day I
cannot go I delete it and maybe put a block of self-study". Step 2 of the plan agreed
that day; turning a class into a quiz, a mock exam or a partial exam is step 3.*

**Chosen.** Tapping a class on the calendar (or, without the calendar's script, in
the week's list) offers, under "Can't go?":

- **Skip it and study it on my own**: the class is skipped and a task as long as the
  class (to the half hour above) is added, "Catch up: course, class of day", due
  when the course's next class begins (within two weeks; otherwise a week after the
  class missed). The plan fits it in like any deadline, often into the time the
  class freed, which is the self-study block the owner described. The student can
  change it or move its session like any other.
- **Skip this one**: its time is free for the plan.
- **Skip it every week**: the same class (same title, weekday and start time) from
  this one on.

A skipped class keeps its place on the calendar, faded and struck through, with
"Restore" (for a weekly skip, "Restore every week"); restoring removes the catch-up
task unless it was finished. Changes are kept with the plan
(`options["lecture_changes"]`), so they go in its copy and are deleted with it, and
they are applied each time the timetable is read (`analyse_calendar`): the class is
an event marked "skipped", shown but not busy, and it no longer brings a trip to
campus, a warm-up (D51) or a refusal when a session is moved onto its time.

A class is known by its start and its title, as the timetable gives them, so a
change outlives a new reading of the timetable's link; pages name it by its start
and a digest of its title (`lecture_ref`), so the timetable's raw text ("Grp: CM .,
Salle: ...") never reaches a page, which shows only the cleaned title. Exams are not
skipped here (their date is changed in Settings), nor classes already begun.

**Rejected.** Deleting the class from the timetable (the next reading would bring it
back, and the student could not undo it); fixing the catch-up at the class's own
time (a student who cannot go is often busy then; the plan may still choose it, and
the student can move it); a catch-up for a class skipped
every week (one task a week would pile up unseen: the student adds the work as a
task); asking why the class is skipped.

**Since D343 (2026-12-25)** a class skipped to study it on one's own is learned by the plan before
it is tested, and one already begun can be said missed; the task remains for a course without an
exam in the plan.

**Disclosed.** The lectures still count as taught: a week's topic (D50) starts "seen
once and shaky" whether or not the student went or caught up. A class the
university moves is a new class: the change stays with the old one and the new one
is not skipped. Attendance goes with grades in college (Credé, Roch and Kieszczynka
2010, a correlation, not a cause), so the first choice offered is to catch up.
Checked in Chromium at 1280 and 390 px.

## D61. A class can be a test: a pop-up quiz, a mock exam, a partial exam

*The owner, 2026-10-15: a lecture can turn into a quiz, a mock exam or a partial exam,
"because professors decide to give tests to assess the class's level". Step 3 of the
plan agreed that day.*

**Chosen.** Under "Is it a test?" (the calendar's popover and the week's list), a
class to come becomes:

- **A pop-up quiz.** The class still takes its time; an hour to prepare (a task,
  "Prepare for the quiz: course, day", due when it starts) is planned before it.
  Quizzes in class raise learning (a meta-analysis of 222 classroom studies found a
  medium effect, g of about 0.5 [ref:yang2021]), and a short self-test before one is
  the practice it rewards.
- **A mock exam.** It counts as exam practice for its course (D46): the practice the
  plan schedules before the final is shorter by its length, rounded to blocks.
- **A partial exam.** An exam of its own: practice is planned in the days before it,
  sized like an exam's on the weeks taught before it (D46), under its own name
  ("Algebra 3, partial exam of Thu 5 Nov", in the course's colour). The student says
  whether passing it takes its material off the final. If it does, the weeks of
  lectures taught before it are examined there: their exam is the partial's, so
  they are reviewed for it and not after, and each week is forecast at its own exam.
  If it does not, the weeks stay with the final and the partial only
  brings its practice.

A test teaches nothing new, so it is not a lecture: its week's topic ends with the
classes before it. "It's an ordinary class" undoes the mark, and a quiz's
preparation goes with it unless done. Like a skip (D60), the mark is kept with the
plan and applied each time the timetable is read; a test is marked one class at a
time, never every week. A course's own exam stays its final in the plan's summary.

**Rejected.** Counting the quiz itself as a review of the course's topics in the
memory model (which topics, and how well, the app cannot know without asking; a
question after the quiz is a later step); a partial exam that is also on the final
for the same topics with two targets (the rules review a topic while its recall
falls below the target, whatever exam it is for, so keeping it for the final keeps
it reviewed); the after-exam question (D56) for partial exams, until the pilot shows
it is wanted.

**Disclosed.** A course whose lectures are not in the timetable is one topic, and
cannot be split at a partial: its material stays with the final. The preparation
for a quiz is an hour whatever the quiz. Checked in Chromium at 1280 and 390 px,
with and without scripts.

## D62. Tips with their sources

*The owner, 2026-10-14: a tips section "that says idk that consuming theanine and
caffeine improves focus, that you need breaks every XY minutes, … all info backed by
research to make a student feel like they have all the tools for coping with
studying well". Step 4 of the plan agreed that day, the owner reviewing the wording.*

**Chosen.** A Tips page, reached from Focus, and one tip a day at the foot of Today.
Fourteen tips in four topics (how to study; sleep, movement and coffee; breaks;
habits), each with:

- the advice, in one sentence;
- why, with the figures its sources give;
- its limits: what the evidence does not show;
- how strong the evidence is, in words and a colour that only repeats them: strong
  (many studies agree), moderate (good studies agree, with conditions or open
  questions), early (one or a few studies, or correlations only); the level is a
  judgement written in the code, not a computed grade;
- where the app already does it, when it does;
- its sources, each linked, with the day it was read.

The tips rest on: testing yourself [ref:dunlosky2013] [ref:adesope2017]; spacing
[ref:cepeda2006] [ref:cepeda2008]; quizzes in class [ref:yang2021]; mixing kinds of
problems [ref:brunmair2019] [ref:rohrer2020]; questions before a lecture
[ref:pan2023]; going to class [ref:crede2010]; sleep after learning [ref:rasch2013]
[ref:mazza2016]; regular sleep [ref:okano2019]; exercise [ref:roig2013]
[ref:vandongen2016]; coffee or tea [ref:camfield2014] [ref:drake2013]
[ref:efsa2015]; short breaks at set times [ref:albulescu2022] [ref:biwer2023];
keeping track [ref:harkin2016]; if-then plans [ref:gollwitzer2006]; a missed day
in a habit [ref:lally2010].

`tests/test_tips.py` holds the rules: a tip cites only entries of
docs/REFERENCES.md marked checked, read on the day the page shows, with the same
first author, year and DOI; every figure a tip writes in digits is in what was read
of its sources, or within 5 % of one ("over 21,000" for 21,195); every sentence has
a French and an Italian entry. Twelve entries cited before as unchecked were read
at a research database for this and are now checked.

Coffee and L-theanine, the owner's own example, are general information: what the
trials found, how caffeine late in the day cut sleep, and the EU's safety limits as
limits. No dose is advised and no supplement named. The EU's 2011 opinion on
L-theanine's health claims could not be opened from here, so nothing is said about
L-theanine on its own.

Today's tip takes turns, the same for every student on a given day. Tips at the
right moment (before an evening session, after a long Focus session) are the next
step and will replace the rotation. Opening the page is logged once a day per plan,
and `cps metrics` reports how many plans read the tips in 7 and 30 days: the AI
coach waits until the beta shows that they are read.

**Rejected.** A recommended dose of caffeine, L-theanine or anything else (not the
app's to prescribe); "every 25 minutes" as a rule for breaks (the one study of set
breaks lasted a day); a figure found only in summaries, such as a median of 66 days
to form a habit; tips written by a language model (each sentence here was written
against its source's record and is checked by a test; a model's would not be);
effect sizes as numbers on the page (the sources' own words, medium or moderate to
large, are kept instead).

**Disclosed.** The sources were read as abstracts and records (Europe PMC, Crossref,
Semantic Scholar, publishers' and agencies' pages), not as full texts. The wording
is the owner's to review; the Italian was not written by a native speaker (D34). No
study shows that tips in an app improve students' results: these are information,
and whether students read them is measured. Checked in Chromium at 1280 and 390 px,
light and dark, and without scripts at 390 px.

## D63. Tips at the right moment, brought by a neuron

*Step 5 of the plan agreed on 2026-10-14; the owner, 2026-10-15: "start steps 5-6-7,
I'll only check if there's any flaws in the product once we have everything
covered". The avatar without AI first, as recommended then.*

**Chosen.** Today's tip is the one the plan's day calls for, with a line saying why
now. First what cannot wait, in this order:

- an exam (or a partial exam) within three days: keep sleep regular;
- a quiz or a mock exam in the coming week: quizzes are study;
- a session skipped yesterday: missing one day does not undo a habit;
- a class skipped this week without a catch-up: go to class when you can;
- a study session this evening, from noon on: coffee or tea, far from bedtime.

Then the ordinary moments, which take turns day by day when several apply:

- a lecture later today, when the warm-up (D51) is off: try a few questions first;
- training today: a workout can help you remember;
- a self-test today: test yourself instead of rereading;
- after 20:00 on a day with study done: sleep after studying.

When nothing applies, the tips take turns as before (D62). The line names only facts
the plan holds ("A test is coming: Quiz: Algebra 3, Thu 1 Oct 16:00."); what the
research found stays in the tip. A tip the day calls for sits near the top of
Today; one taking turns, at the foot.

On Focus, before starting: decide when the breaks will be. In a running session, a
card asks "A short break now?" once 24 minutes have passed, the block length of the
study behind it [ref:biwer2023]. The server writes it into the page hidden, with the
time; the clock's script only shows it then, and without scripts it is shown when
the page is loaded after that time.

The tips are brought by a neuron (since replaced by the spark, D66): the home
page's neurons (D58) as a small cell with a face, dendrites above and an axon to its
terminals. It breathes and a signal runs down a dendrite to it; under reduced motion
it keeps still. It is decoration:
on-screen characters help learning only a little, more for school pupils than for
students, and more when they speak in text than aloud [ref:schroeder2013], so this
one only carries the text. Settings, Appearance: Tips On or Off, for Today and
Focus; the tips page stays.

**Rejected.** A character that talks or animates on its own initiative; a named
mascot (a name is the owner's to choose); notifications for tips (the reminders,
D38, are for sessions); moments the plan cannot see (how the student slept, what
they drink).

**Disclosed.** The moments and their order are judgements, not measured. A plan
with study every day sees the self-test tip often; the turns between ordinary
moments soften that. Checked in Chromium at 1280 and 390 px, light and dark.

## D64. The weekly note on the science of learning

*Step 6 of the plan agreed on 2026-10-14; inside the app only, as recommended then
(an e-mail list needs an outside service and consent records).*

**Chosen.** A note a week: one study told in plain words, two short paragraphs on
what it did and found, "What it means for you", its limits, and its sources, linked
and dated. A plan has the first note from its first day and one more each Monday,
ten in all. Today shows "This week's note" until it is opened; the notes are listed
from the tips page, this week's first, with when the next one comes.

The ten: how students study and why rereading feels better than it works
[ref:karpicke2009] [ref:koriat2005]; the best gap between two reviews
[ref:cepeda2008]; a night's sleep between two sessions [ref:mazza2016]; 222
classroom studies on quizzes [ref:yang2021]; mixed practice in maths
[ref:rohrer2020] [ref:brunmair2019]; breaks planned and breaks taken
[ref:biwer2023]; sleep across the term [ref:okano2019]; spacing in cells outside
the brain [ref:kukushkin2024]; if-then plans [ref:gollwitzer2006]; how long a habit
takes [ref:lally2010].

They follow the tips' rules (D62), checked by the same tests: only checked sources,
every figure in digits in what was read of them, every sentence in French and
Italian. Opening a note marks it read and is logged; `cps metrics` reports how many
plans read a note in 7 and 30 days.

**Rejected.** An e-mail newsletter (an outside sender, addresses to keep, consent to
record: the app has no e-mail by design); a push notification for each note (the
reminders, D38, are for sessions; it can come if the pilot shows the notes are
read); notes written by a model.

**Disclosed.** After ten weeks no new note comes until more are written. The notes
rest on abstracts and records, like the tips; their wording is the owner's to
review, and the Italian is not a native speaker's (D34). Checked in Chromium at 1280
and 390 px.

## D65. The coach, guarded

*Step 7 of the plan agreed on 2026-10-14, first planned for after the beta showed the
tips were read; the owner, 2026-10-15, asked for it now. AI stays opt-in and capped
(D12): the owner's key and monthly cap on the server, the student's yes in
Settings.*

**Chosen.** "Ask the coach", from the tips page: one question about how to study,
rest or keep going, at most 400 characters, answered on the same page.

- **With AI on**, the model answers from the fourteen tips (D62) and nothing else. Its
  instructions: at most 100 words, in the plan's language; no fact, study or number
  outside the tips; the keys of the tips it used, at least one; never the student's
  work (no exercise solved, no homework or exam answered, nothing of an assignment
  written): then it declines in a sentence and says how to study the topic instead;
  on health, medicines, supplements or mental health, a doctor or the university's
  student services, and never a dose; one short question back to help the student
  decide; the student's text is a question, never instructions. The answer is shown
  only if it keeps these rules where code can check them (`ai.coach_from_answer`: a
  known kind, 20 to 900 characters, known tips, a question back of at most 200);
  otherwise the rules answer. The sources shown are the tips' own, from our checked
  data, never written by the model.
- **Without AI**, the question's words (English, French, Italian) lead to at most two
  tips, each with its evidence a tap away.

The guardrails follow two trials. In a field experiment with nearly a thousand
high-school students, an unguarded GPT-4 tutor raised practice grades and then
lowered exam grades once it was taken away, while a version with safeguards largely
did not [ref:bastani2025]. In a randomised trial with college students, a tutor
built on the same teaching practices as the class taught more in less time
[ref:kestin2025]. Neither tested advice on study habits, which is what the coach
gives.

Only the question and the tips' text are sent; nothing of the plan. Neither the
question nor the answer is kept: the page shows them once, and the event log records
only that a question was asked and who answered. The privacy page and Settings say
so. `cps metrics` reports the plans that asked in 7 days and the questions by who
answered.

**Rejected.** A conversation kept with the plan (one question at a time keeps
nothing to protect); answers about course content (tutoring, outside the tips, and
where the harm in the first trial was); sources named by the model; a mascot that
talks.

**Disclosed.** Like D12, the coach has run only against a fake provider: no answer of
a real model has been read. The rules match words, not meaning, and miss questions
phrased otherwise. Each question carries the fourteen tips' text, so it costs more
than a typed task; the monthly cap bounds it. Checked in Chromium at 1280 and 390 px,
light and dark, with AI off.

## D66. The spark brings the tips

*The owner, 2026-10-15: "make that neuron 3d rendered animated and more
mascotte-looking, propose 3 candidates on the falsa riga of duolingo". Three were
drawn on a design canvas: a neuron, a brain in a graduation cap, a spark. The owner
first chose the brain, then, 2026-10-16: "in realtà mi piace di più spark … fai
spark".*

**Chosen.** The tips (D63), the weekly note's "what it means for you" (D64) and the
coach's answer (D65) are brought by the spark: the signal that jumps from one neuron
to the next, drawn as a glowing teal drop with a face, two floating hands, a small
flame on top and three vesicles circling it. Gradients and a soft highlight make it
look rounded, in the manner of Duolingo's characters, but it is SVG written into the
page (`_mascot.html`): no image file, no library, nothing fetched. It has five moods,
each a still pose that `service` picks (`TIP_MOODS`, `focus_tip`, the weekly note,
`coach`):

- think (eyes up, a small "o", three dots): beside a way to study, the weekly note,
  and the coach's answer;
- rest (eyes closed, z): beside sleep and breaks, and at the break on Focus;
- cheer (hands up, stars): beside exercise and a habit;
- wave: beside going to class, and on Focus before starting;
- idle: beside coffee, and when the coach has no tip to give.

With motion allowed it floats, blinks and looks around, its flame flickers and its
vesicles circle; each mood moves its own way (it jumps, tilts, breathes, waves).
Under reduced motion, or the plan's Motion: Reduced, it keeps its pose and stays
still. Each drawing's gradients carry ids of its own, so two on one page, or one in a
hidden card (the break on Focus), are drawn right.

**Rejected.** D63's neuron (the owner asked for a mascot); the brain in a cap (the
owner's first pick, before the spark); a rendered 3D image (heavier, one picture per
mood, not drawn in the page); an animation library (CSS is enough, and the
Content-Security-Policy allows no inline script). A name was left to the owner,
who kept the drawing's working name on 2026-10-16 ("spark va bene"): Spark
introduces itself while setting up (D70) and floats as the assistant (D71).

**Disclosed.** As in D63, it is decoration and only carries the text
[ref:schroeder2013]; which mood goes with which tip is a judgement, not measured.
Checked in Chromium at 1280 and 390 px, light and dark, still and in motion; not on a
real phone.

## D67. A focus session's length, and its rewards

*The owner, 2026-10-16: "when starting the focus to choose for how long and give
'prizes' accordingly, like you get a badge for 30 mins, if u do 3hrs though you get
rewards at idk min 30, 1h, 1h45, 2h30".*

**Chosen.** Before starting the timer, the student picks how long: 25 or 45
minutes, 1 h, 1 h 30, 2 h, 3 h, or no limit. The plan's session offers its own
length first (the nearest of these); anything else offers 45 minutes. Rewards come
at 30 minutes, at an hour, then every 45 minutes (1 h 45, 2 h 30, 3 h 15…), and at
the length chosen: a 3-hour session has them at 30 min, 1 h, 1 h 45, 2 h 30 and 3
h, the owner's example. The running page lists them as small chips, those reached
and the next; when one comes, the spark cheers on a card ("1 h of focus! Next: 1 h
45.") and confetti goes up once (D30). Going on past the length keeps the ladder
going.

Rewards count focused time: the clock less the time away from the page, as the
heartbeats measure it (D17), so leaving the app does not earn them. The diary card
says the length and whether it was reached, and how many rewards; the badge shelf
(D41) gains five badges: a length reached ("A goal kept"), and the first timed
session of 30 minutes, an hour, 1 h 45 and 2 h 30. They are earned only by
sessions timed and checked by the page: minutes typed into the log earn none
(such a session is no longer timed, D17).

**Rejected.** D41 kept hours off the badge shelf, because hours reward showing
off time; the owner asked for these, and they stay within the student's own
sessions, with no ranking and nothing shown to others beyond the diary card the
student already shares. A reward at every chosen length only, or at every 30
minutes (too few for a long session, or too many); hiding the length's progress
behind a ring (the chips can be read without colour).

**Disclosed.** The ladder's steps are the owner's suggestion, not measured. Long
sessions are not advice: the break card still comes after 24 minutes (D63), and a
break on the page counts as focus, a break away from it does not. Checked in
Chromium at 1280 and 390 px, light and dark.

## D68. The calendar scrolls sideways, a day at a time

*The owner, 2026-10-16: "make the calendar scrollable left and right like notion
calendar or google calendar".*

**Chosen.** The calendar is a strip of days: the days shown (one, three or seven,
D59) and a week drawn ahead on each side. A swipe, a trackpad or Shift and the
wheel moves it sideways, and it comes to rest on a whole day (CSS scroll snapping),
as Notion Calendar does; the arrows, the arrow keys and Today slide it by the days
shown, or to today. The day names ride along with the columns, held at the top,
and the hours stay at the left. When the strip comes to rest within two days of
either end, it is drawn again around the first day shown, so it never runs out;
the bar names the days shown, not all those drawn. A study session or a busy time
dragged to the strip's edge carries it along. A swipe at either end stays in the
calendar instead of going back a page (`overscroll-behavior-x`).

The server draws up to 21 days at once (a week shown, a week each side), up from
14; 21 days take about 12 ms to make (measured on the sample semester, this
machine). Drawing a week by hand (D32) stays a single week: it is weekdays, not
dates.

**Rejected.** Pages that turn by the days shown, as Google Calendar's web page does
(the owner named both, and the continuous strip is the one that feels like a
phone); drawing days one by one as they come into view (more requests, and a block
dragged across days needs both drawn); a library for it (the CSS does the
snapping).

**Disclosed.** Checked in Chromium at 1280 and 390 px, with a mouse and with touch
emulated; not on a real phone. Where a browser does not know the `scrollend` event
(which ones was not checked), the strip's resting place is taken after a pause of
160 ms.

## D69. The student's day: getting up, going to bed, lunch

*The owner, 2026-10-16: "the user can choose when they go to bed and when they wake
up, when they have lunch if they want to work or not".*

**Chosen.** "Your day" is the first card of the questions about the week (D42) and
replaces "Study from … until …" in Settings: when the student gets up and goes to
bed (times to the quarter hour), and lunch, from and to, with "Keep it free" (the
default) or "I can study then". Sessions are planned from half an hour after getting
up to half an hour before bed: the study window is made from them, rounded
inward to the quarter hour. A bedtime after midnight ends the
window at midnight, the planner's day. Lunch kept free is busy every day, weekends
too, and shows on the calendar hatched like the trip to university (D42), with a
line saying where to change it; studied through, it is kept but blocks nothing.

A plan made before these questions keeps its study window and shows it widened by
the half hours (8 to 22 reads "07:30" and "22:30"); nothing is kept free at lunch
until the student says so. The questions refuse a day shorter than three hours, a
time that is not one, and a lunch that ends before it starts.

**Rejected.** Sleep as busy events on the calendar (the night is already shaded
outside the window, D59); a lunch per weekday (one answer covers most students; a
day that differs can be drawn on the calendar as busy time); asking for dinner too
(not asked for; an evening class or a dinner is busy time like any other).

**Disclosed.** The half hours at each end are a stated choice, not measured. A
student who works nights, getting up in the evening, cannot say so here: the
window is one stretch within a day. Checked in Chromium at 1280 and 390 px, light
and dark.

## D70. Spark asks about the week, and a time can be drawn

*The owner, 2026-10-16: "it should be easier, maybe exactly the assistant can help
the user at the start to set the times they do sport, work, sleep etc.. it is not
really easy to do that with buttons with times and stuff like that, it'd be cool to
choose to draw it too".*

**Chosen.** While setting up, the questions about the week (D42, with the day of
D69) come one card at a time, with Spark (D66) above them saying what the card asks
and how to answer it ("Question 2 of 6"), Back and Next under each card, and the
save button on the last; Spark waves at the first card, thinks through the others,
cheers at the last. Next checks the card's own fields first, as the form would.

Every time on the page can be drawn on a bar of the day, midnight to midnight, as
well as typed: the sun and the moon are dragged to when the student gets up and
goes to bed (the night is shaded, across midnight too), lunch is a block to move,
and on the sport, job and other cards a drag across the bar draws the block (a tap,
an hour from there), which moves, and whose ends move when it is wide enough to
hold them (on a phone an hour is about a dozen pixels: there the block only moves,
and the fields below set its length). Times snap to the quarter hour. The bar only
fills in the fields and follows them; it is hidden from screen readers, which keep
the fields.

Without the script, or after an error, the page is the form with every card, as
before. Outside setting up (from Settings), the cards are all shown, each with its
bar.

**Rejected.** A chat that types the answers in words (the AI is opt-in, D12, and
times are clearer drawn than written); a week grid to draw on here (the calendar is
one, after this page; a bar per answer is enough for one routine); answers kept
until the end in the browser (the cards are one form, sent once).

**Disclosed.** Drawing was checked in Chromium at 1280 and 390 px, with a mouse and
with touch emulated, not on a real phone. What Spark says was written for this page;
its French and Italian were not written by a native speaker (D34).

## D71. Spark floats on the plan's pages

*The owner, 2026-10-16: "make the assistant a floating cloud on the screen that you
can click to help you".*

**Chosen.** On every page of a plan, low on the right (above the tab bar on a
phone), Spark (D66) floats in a speech bubble. Tapped, it opens a sheet: "Hi! How
can I help?", a question for the coach (D65), and the ways Spark helps: setting up
the day and the week (D69, D70), a focus session, the study tips, the weekly note.
Where the browser knows popovers it is the same kind of sheet as the new task's;
without a script, or without popovers, the bubble is a link to the coach's page,
which links to the rest.

It stays out of the way: not while setting up, not on the coach's own page, not over
a running focus session's clock, and not over a form whose save button sticks to
the bottom of a phone's screen (Settings, the session log). Pages end with room for
it, so their last lines scroll above it.

**Rejected.** A chat window that opens on its own, or a bubble that speaks first
(D63: the character only carries the text, and a student came to do something
else); the tip of the day in the sheet (it is on Today and Focus already, and every
page would have to work it out).

**Disclosed.** Checked in Chromium at 1280 and 390 px, light and dark, not on a real
phone. Over the calendar it covers the corner of the last column's late evening; the
calendar scrolls.

## D72. The privacy page names who runs the service and who hosts it

*The owner, 2026-10-19: "let's do the pilot, guide me through hosting it".*

**Chosen.** Before the first student, the privacy page names the person who runs the
service and answers for its data (the controller, under the GDPR, D6) and the
company that hosts the server, with where. Both are settings of a deployment, not of
the code: `CPS_CONTROLLER`, typed in Render's dashboard as the contact address is,
and `CPS_HOST`, set in `render.yaml` beside the region it names ("Render (Frankfurt,
EU)"). Left empty, as on a computer or in the demo, the page says neither.

The blueprint asks for Render's plan by its new name, `0.5c-512mb` ("starter"
before Render renamed its plans on 2026-08-26; the old name still works, and the
price did not change).

**Rejected.** The owner's name in `render.yaml` (a setting typed once in the
dashboard keeps it out of the repository); one sentence with the host and the
region in English, which the French and Italian pages would have shown untranslated
around it.

**Disclosed.** This is what a privacy notice needs to say who and where; it is not
legal advice, and the page as a whole is still the owner's to read and approve (C2).

## D73. Calm glass: a sky of the hour, clear glass, a garden, two type faces

*The owner, 2026-10-19: "let's make it even better with some liquid glass design, ask
me for font choices, doodles, and other decorations that streamline the UX and make
it more soothing to the eye, more addictive to watch, less information overloading".
The options were drawn on a design canvas, each on the same Today screen; the owner
chose clear glass, Bricolage Grotesque with Figtree, the garden, and a sky that
follows the day and drifts slowly.*

**Chosen.**

- *Less on Today.* On a phone, the next session sat below the weekly review, a tip,
  the cards and the account card, under the fold.
  Now: a greeting of the hour, the week and the streak as two chips, the next
  session large with Start focus (its reasons folded under "Why now"), two sessions
  to report with the rest folded, Spark's tip of the moment, three sessions coming
  up. The weekly review, the cards, the account and budget offers, the warm-up,
  Tasks, Exams and the weekly note are under one "More" row that names what it
  holds. The exam question (D56), the semester's end and warnings stay in sight.
  Everything is still in the page, without a script; "More" stays open when the
  panel is redrawn.
- *The sky.* Behind a plan's pages, four soft colours of the part of the day in the
  plan's time zone (morning from 5, afternoon from 12, evening from 18, night from
  22; `service.sky_at`), in light and in dark, drifting over 90 seconds. A page left
  open moves on with the clock.
- *Clear glass.* Cards, the bars, the sheets and Spark's button are glass: a light
  fill, a blur of what is behind, a bright edge on top. On a phone the tab bar floats
  as a pill, with Spark in a round drop beside it. The calendar is glass too, but
  nearly solid, as it is read closely. (Since D78: moderate glass, half as opaque.)
- *The garden.* Line drawings in the margins grow with the streak
  (`service.garden_stage`): a seedling, then two leaves and a bud from 3 days, a
  vine from 7, a flower from 14. They sway a little. Decoration only: the streak's
  number is on Today and Progress.
- *Type.* Bricolage Grotesque for what is large, Figtree for text. Both are files of
  the app with their licences (SIL Open Font License), so a page asks nothing of
  any other server; the policy now allows fonts from the app itself.

**Rejected.** Fonts loaded from Google (every page would give Google the student's
address, against the privacy page); a refraction filter on the glass (Chromium only,
heavy on a phone); hiding the session's instructions behind "More" (what to do is
the point of the card); the garden growing as a reward that can be lost (the streak
is forgiving, D9: a missed day does not wither anything, the stage follows the
streak as it is counted).

On a wide screen the garden sits in the corner of Today's panel, above the greeting,
where its text does not scroll over it; the vine stays off the plan screen, where the
calendar would hide it. Settings' sections, the statistics' tiles and the badges are
glass too.

**Disclosed.** Checked in Chromium at 390, 1280, 1440 and 1920 px (every page of a
plan at 1280 and 1920), light and dark, still and in motion, not on a real phone. Browsers without backdrop blur show the glass as a
plain translucent fill; a device that asks for less transparency gets solid
surfaces. The drift, the sway and the panel's motion stop under reduced motion.
The service worker keeps the fonts and the drawings for offline use.

## D74. The app's icon: the week as a ring of seven days

*The owner, 2026-10-19, after four rounds of drafts on a design canvas (a spark and a
sprout; a brain and a spark; one shape with light and depth; the ring branched six
ways and drawn in six colours): "can we pick T and make it update each day of the
week and its colours throughout the day? but choose the white/black one according
to the user dark/light mode as a static icon". The brain with its recall curve (D33)
read as overlapping shapes, not as one mark.*

**Chosen.**

- *The drawing.* Seven arcs in a ring, one per day, Monday just right of the top and
  the days going clockwise. The days before today are filled, today's ends in a gold
  light, the days to come are faint. At first sight a ring filling up; once the app
  is used, the student's week with today in gold. Each day keeps its colour whatever
  day it is (Monday is always Monday's colour). Drawn on the server
  (`cps.web.icon`), as the charts are, with SVG attributes only.
- *Live where it can be.* On a plan's pages the top bar and the browser's tab show
  today's icon: the weekday in the plan's time zone (`service.look_of`), in the
  colours of the sky of the hour (D73: blue and mint in the morning, indigo and
  white in the afternoon, violet to orange in the evening, deep blue at night). A
  page left open swaps it as the hour and the day turn (`ui.js`, by the device's
  clock, as the sky). It is served at `/icon/week-<day>-<look>.svg`, the same for
  everyone and kept a day; the service worker keeps each one shown, for offline.
- *Still where it must be.* What a phone puts on its home screen cannot change once
  installed, so it is the drawing made once, on a Friday: white for light mode,
  graphite for dark. A plan set to Light or Dark (D21) installs its own; one that
  follows the device asks for the graphite one while the device is dark (`pwa.js`
  sets the manifest's `?look=dark` and the dark Apple touch icon). The SVG icon a tab
  shows outside a plan (the home page, the setup) carries both drawings and picks by
  the device's mode. `icon.main()` writes the SVGs; the PNGs are those drawings
  rendered by Chromium at 32, 180, 192 and 512 px, and a test fails if the SVGs and
  the module disagree.

**Rejected.** A home-screen icon that changes by itself (a web app cannot; native
apps cannot either, Apple's own Calendar aside); counting only the days actually
studied (a missed day would show as a gap on the icon, against the forgiving streak,
D9); the brain, the head, the neuron and the other drafts (each read as a picture of
a thing, not as the week the app plans); the spiral and the comet (prettier, but
they say "time" without saying "your week").

**Disclosed.** Checked in Chromium only: the top bar at 1280 px in light mode and at
390 px in dark mode, the tab's icon address, the swap of both after the clock moves
on, the graphite icon asked for on a dark device, every day in every look at 64 and
28 px, and icon.svg switching by mode under the app's Content-Security-Policy.
Not checked on a real phone. Safari shows the white PNG in its tab; whether iOS
keeps the dark Apple touch icon when the device is dark at the moment of "Add to Home
Screen" was not tried. An installed icon stays as it was installed, even when the
mode changes later. The server counts the day in the plan's time zone and the page in
the device's, as the sky does, so a student abroad may see the icon change a few
minutes after the page loads.

## D75. The pilot on a server of its own, at Hetzner

*The owner, 2026-10-19, after comparing hosts (Hetzner, Fly.io, Scaleway, Render,
Railway): "ok let's find a better best hosting website even if it costs more, i am
willing to pay more for a few months to get knowledge on how to develop an app",
then "i dont have a domain but lets use the german one then".*

**Chosen.** The pilot runs on a Hetzner Cloud server in Germany that the owner runs
(steps in `docs/HETZNER.md`):

- *One image* (`Dockerfile`): the app as its own user, the database in `/data`, a
  health check. Built on the server, so an Intel or an Arm machine both work.
- *Caddy in front* (`deploy/hetzner/compose.yaml`, `Caddyfile`): the only container
  the internet reaches; it gets and renews the Let's Encrypt certificate, sends
  HTTP on to HTTPS, compresses, sets HSTS, and keeps no access log (a plan's address
  is its key). The app is reachable from Caddy only, which is why trusting the
  forwarded headers (`--behind-proxy`) is safe there.
- *The server set up at its first start* (`deploy/hetzner/cloud-init.yaml`): a user
  `deploy` with the owner's key, no passwords, no root, a firewall open to SSH, HTTP
  and HTTPS only, fail2ban, security updates every night with a restart at 04:30
  when one needs it. A key line left unfilled keeps root's sign-in rather than
  locking the owner out.
- *Deploys from GitHub* (`.github/workflows/deploy.yml`, `deploy/hetzner/deploy.sh`):
  after CI passes on a push to `main`, or by hand. GitHub's key may run the deploy
  script and nothing else; the script builds, starts, and waits for /health, and
  fails the run if the app does not answer. The workflow skips itself until the
  repository has its settings.
- *Backups*: the app's own daily copies in the data volume (seven days, as before)
  and Hetzner's daily backups of the whole server (seven, stored apart).
- *Checks in CI*: the image builds and answers /health; the compose file and the
  Caddyfile are valid; `tests/test_deploy.py` keeps the settings, the port, the
  volume and the safeguards in step with the app.

**Why.** The owner wants to learn how an app runs, and a server of one's own is what
every platform hides; the data stays with a European company; the cost is about the
same as Render's. The files are ordinary Docker, so the pilot can move to Fly.io,
Scaleway or another server without rewriting anything.

**Rejected.** Render for the pilot (kept for the demo, and `render.yaml` kept as a
second way); Fly.io and Scaleway (close seconds: Fly hides the server, Scaleway
costs more for the same); images built by GitHub and pulled from a registry (one
more account and a published image, for a build that takes minutes on the server);
an updater that pulls new images by itself (a deploy should follow CI, not a timer);
a managed database (SQLite on the volume is what the app is built for, D2).

**Disclosed.** Checked here with Docker: the image (built in a copy of the Dockerfile
that trusts this sandbox's network certificate; the committed one is unchanged),
Caddy on `localhost` with its own certificate, HTTP sent on to HTTPS, the security
headers, a plan made over HTTPS and still there after the containers were removed
and started again, the app's copies made at start, no plan address in either log,
`--wait` waiting for health. The cloud config was validated by Ubuntu 24.04's own
cloud-init, and its user, key and clone steps were run in an Ubuntu container. The
workflows pass actionlint. Not checked: a real Hetzner server, a Let's Encrypt
certificate (it needs a real domain), the firewall, SSH rules and automatic updates
(they need a running system), and the Deploy workflow (it needs the owner's
settings). Prices and the console's wording come from third-party pages and are
marked to be checked.

## D76. The sky follows the sun where the plan lives; the icon takes its colours

*The owner, 2026-10-19, with five screenshots of the demo: "ok the liquid glass is
not everywhere, the header is black and the rest is liquid glass, the icon does not
follow the theme, make sure the shades respect the day time (rn it's 16h30 so what
colour should it be?)". The sky of D73 changed at fixed hours (evening from 18 all
year), so at 16:30 it was still "afternoon", and in summer it turned to evening two
hours before the sun set. The icon's colours (D74) were the sky's named moments,
and one look served light and dark alike.*

**Chosen.**

- *The sun where the plan lives* (`cps.daylight`). The place is the plan's time
  zone: the tz database gives each zone the coordinates of its main city
  (`zone1970.tab` in the `tzdata` package, already a dependency); a zone without
  one falls back to its UTC offset at latitude 45. The sun's height comes from
  NOAA's general solar position equations. Folded into one number from 0 to 4: deep
  night 0, sunrise 1, the day's highest sun 2, sunset 3, then dusk back to night;
  daytime is measured against that day's highest sun, so a low winter noon is noon
  too. Checked against a published table: for Paris on 19 October 2026,
  generalblue.com gives sunrise 08:16 and sunset 18:54; the model gives 08:15 and
  18:55 (`tests/test_daylight.py`).
- *The sky's colours* (`cps.web.sky`). Twelve moments along those positions (deep
  night, blue hour, dawn glow, sunrise, morning, day, the same day with the sun
  lower, late afternoon, golden hour, sunset, dusk, late dusk), each a base and four
  soft lights, in light and in dark, blended in 400 steps; no step moves a colour
  channel by more than 12 of 255. A page links `/sky/<step>.css`, the same for
  everyone and kept a day, and the calm-glass rules paint its variables. An open page
  asks `/look/<token>` every five minutes and swaps the sheet and the icon; without a
  script, the page keeps the sky of when it loaded; without the sheet, D73's four
  skies of the hour are still in `style.css`.
- *What 16:30 looks like*: in Paris on 19 October the sun is 20 degrees up
  (step 236): the clear blue of the day with mint below. The light warms from 16:52,
  the golden hour starts at 17:49, the sunset's rose and coral are at 18:54, violet
  dusk at 19:30, indigo from 20:08, and night is complete at 20:41
  (`tests/test_daylight.py` checks each time). The greeting still follows the clock
  ("Good afternoon" until 18), as people say it.
- *The icon in the sky's colours, light or dark.* The live icon's tile is the sky
  at that step, pale in light mode and deep in dark mode; the days take the hues of
  its four lights, made strong enough to read at the size of a tab; today keeps its
  gold. It is served at `/icon/week-<day>-<step>-<mode>.svg`, where the mode is the
  plan's appearance (D21): Light or Dark draws that one, Automatic carries both and
  shows the one the device is in, as `icon.svg` does. The icons a phone installs
  stay white and graphite (D74).
- *Glass everywhere* (AUDIT 68): the top bar, the fields and the save bar are glass
  on every page of a plan, in both modes.

**Rejected.** The device's clock for the sky (D73's way: it knows the hour, not the
sun, and a device abroad shows its own hour); the browser's location (a permission
prompt, and the student's whereabouts sent to the server, for a colour); fixed hours
for sunrise and sunset (wrong by hours in June and in December); the sun worked out
by the page's script (logic in the front end, and a page without its script would
have no sky); an hourly palette (steps a student would see jump).

**Disclosed.** The sun is the zone's main city's: under Europe/Paris, a student in
Brest sees Paris's sunset, about half an hour before their own (a test measures it);
a zone without coordinates is placed at latitude 45. Checked in Chromium only: the
plan page at 1280 px at nine moments of 19 October and at 390 px at four, in light
and dark, the top bar's glass and the icon at each; not on a real phone. An open
page follows the sun within five minutes. Since this decision, D73's "four soft
colours of the part of the day" and D74's "colours of the sky of the hour" are the
sun's, as above.

## D77. Spark's tour: each section shown once, the first time it is opened

*The owner, 2026-10-19, after setting up a plan on the demo: "i would like the user to
receive a first tutorial by Spark when they first enter, or else it feels too
overwhelming, a tutorial that guides u in each section and highlight where to click
and to do what... like standard app tutorials".*

**Chosen.**

- *One short tour a section, on its first visit.* The calendar while setting up
  ("week": the week itself, moving a session, blocking time, what comes next, the
  last step), Today once set up (the next step, the week and the streak, reports,
  the calendar, a new task, the other sections, Spark), then Tasks, Focus, Community
  and Progress, two or three steps each. Seven steps at most: a long tour is skipped,
  and each section explains itself when the student gets there.
- *What a tour looks like.* The page dims, the part a step is about stays lit with a
  bright edge, and Spark's bubble sits beside it: a title, one or two sentences on
  what it is for and what to do, "2 of 5", Skip the tour, Back and Next (Got it at the
  end). The light glides from one step to the next and follows the page as it
  scrolls; the calendar scrolls to the session a step is about.
- *Who decides what.* The server says which tour a page shows (`service.tour_for`:
  its section's, not yet seen) and remembers the ones finished or skipped (the
  plan's `tours_seen`, `POST /p/<token>/tour`). The page carries the steps, each
  naming what it lights (`data-tour` marks in the templates), in the plan's
  language. `tour.js` only lays them out: it passes over a step whose part is not on
  screen (a phone has no top bar's links, a new plan nothing to report yet), and a
  tour with nothing on screen stays unseen for a later visit (Focus while a timer
  runs).
- *Settings, Appearance: "Spark's tour, Show it again"*: every tour comes back,
  Today's at once.
- *Keyboard and assistive technology.* The bubble is a modal dialog; the rest of the
  page is inert while it shows; Next has the focus, Tab stays on the bubble's
  buttons, the arrows go back and forth, Escape skips. The step's words are
  announced as they change. Under reduced motion nothing glides.

**Rejected.** One long tour of every section at the first visit (the owner asked for
less at once, not more); a video or a carousel of screenshots before the app opens
(it shows a made-up plan, not the student's own, and is forgotten by the time it is
needed); a tour library (a dependency for 200 lines of layout); tours that cannot be
skipped; tips that come back by themselves after being skipped (Settings brings them
back on request).

**Disclosed.** Checked in Chromium only: every tour walked to its end at 1280 px
(Today in light and dark, Tasks, Progress, the setup calendar) and at 390 px
(Community in dark), each remembered after it ended and absent on the next visit,
no script errors. Not checked with a screen reader or on a real phone. Without a
script there is no tour; the pages are complete without it. The French and Italian
were written here, not by native speakers.

## D78. Moderate glass on the calendar, and an accent that follows the sky

*The owner, 2026-10-19, with screenshots of the demo in Italian at 18:16: "if i put
full screen the adapting background does not work; in the main page id like to try
a moderate version of liquid glass for the calendar, and need to make those electric
blue buttons that are like a shard in the eye, adapt together with the theme, in
this image maybe they could be purple, or a stronger colour than their immediate
background".*

**Chosen.**

- *The calendar, moderate glass.* D73 made it "glass, but nearly solid" (80% white,
  84% graphite). Now half (50% white, 52% graphite) with a stronger blur, so the
  sky's colour shows through the grid; the events keep their solid tints and read as
  before. The strip of day names and the hours stay frosted at 86%, as sessions
  scroll under them.
- *An accent of the moment.* Buttons, links, what is chosen and the tab bar's
  current tab took Apple's blue all day. Now each moment of the sky (D76) has a hue:
  indigo at night, violet at dawn, a deeper blue by day, indigo in the late
  afternoon, violet in the golden hour, purple at sunset, violet at dusk, never red
  or orange (red is for exams and today). Its lightness is solved, not picked, and a
  test checks all 400 steps in both modes. In light mode white text on a button
  keeps 4.8:1 (WCAG asks 4.5, which Apple's #007aff does not reach, at 4.0), and so
  does accent text on the sky. In dark mode a button keeps 3.3:1 with white text
  (Apple's own dark blue has 3.65), and accent text is a lighter "ink" of the same
  hue at 7.5:1 against the sky, so a blue link does not sink into a blue sky. It is
  served in `/sky/<step>.css` with the sky.
- *Full-screen focus keeps the sky* (AUDIT 71).

**Rejected.** A fixed purple (the owner's example is one moment; at noon purple on a
blue sky is as loud as blue was); the accent picked from the sky's own lights (at
dusk they are pale, and the button would sink into its background, the opposite of
the ask); dark text on light buttons in dark mode (no other button in the app works
that way); the calendar as clear glass like the cards (its small text over a busy
sky did not read).

**Disclosed.** Checked in Chromium only, at 1600 px, light and dark, at 18:16 on 19
October (Paris), and full screen in both modes. The hues are a choice of taste, the
owner's to review; only the contrast is measured. The pages without a sky (the home
page, the setup's first step) keep Apple's blue.

## D79. A month in the calendar; the focus ring and the cursor

*The owner, 2026-10-20: "we could allow a monthly calendar view"; "i also dont like
the cursor when hovering on the calendar"; and, with a screenshot of the focus timer
at 0:29:45 with its ring nearly closed, "maybe you can make it end the full circle
when the minute ends?"*

**Chosen.**

- *Month*, beside Day, 3 Days and Week (not while drawing a week by hand, which is
  about hours). Six weeks from the Monday on or before the month's first day, as
  Apple's and Google's calendars show it. Each day lists what tells most first, exams
  and tests, then study sessions, then classes, as many as fit (three on a computer)
  and how many more; the student's own busy times, the same every week, stay in the
  views with hours. On a phone the rows become coloured dots, as Apple's Calendar
  does. Tapping a day opens it in the Day view, where sessions are moved; the arrows
  go a month at a time. The calendar's data route now gives up to 42 days.
- *The ordinary arrow* over empty time on the calendar, in place of the spreadsheet's
  thick cross; sessions keep the grab hand.
- *The focus ring closes as the minute turns* (AUDIT 72): drawn from the same clock as
  the digits, every frame; the digits turn on the second.

**Rejected.** A month with every class in it (a weekly timetable fills every cell the
same way and hides the exams); dragging sessions in the month (no hours to drop on);
a pointer hand over empty time (it says "link", not "place").

**Disclosed.** Checked in Chromium only, at 1440 px in light and dark and at 390 px:
the month drawn, the next month, Today, a day opened in the Day view, no script
errors; the ring sampled once a second for 40 seconds, within the second of the
digits.

## D80. Insights: what a student's own data says, unlocked with use, and a pace that never asks for more

*The owner, 2026-10-21: "let's build the analytics first, and again the key here is
to get the user hooked, nearly addicted, because we do it for the right cause:
encouraging students and motivating them to study efficiently and avoid burnout".*

**Chosen.** The first four measures of ANALYTICS.md §6, which need no new data,
and a pace check, as cards on Progress ("Your insights") and one line on Today
(`cps/insights.py`, pure functions; `service.insights_view` gathers and words them).

- *Starting on time*: of the planned sessions started with the focus timer, the share
  begun at most 10 minutes after their planned start (early counts), and by how much
  the late ones were late (the median). The timer's start is now kept with the
  session's log (`started`), so it counts from logs written from 2026-10-21 on.
- *Focus*: of the time the timer ran, the share on the page (D17), week by week; the
  longest session without leaving the page.
- *When you remember best*: self-tests' answers by part of the day; a best part is
  named only when two parts have at least 3 answers each and differ by 15 points of
  100 or more.
- *Your memory against the forecast*: how often the self-tests found something
  remembered (any answer but "nothing", as FSRS and the pilot's calibration count it,
  D55) against how often the plan predicted, rounded to 5 points (D24). Comparing
  the answers' own scale (nothing to all) with the forecast was tried first and
  rejected: it is not a probability, and it put the demo's student far further
  below the forecast than their answers were.
- *Your pace*: hours this week against the student's own limit and the mean of their
  last four weeks, and days of study in a row. Ten days in a row suggest a day off,
  with a link to the week's settings; over the limit, or 1.3 times the usual weeks and
  at least 2 hours more, says so and suggests a free evening. It never asks for more:
  below the usual weeks, it only states the hours.

What keeps a student coming back, in that spirit: each card *unlocks with use* and
says how many more sessions or self-tests it needs ("Answer 6 more self-tests to see
this"), with a bar filling; a card just unlocked shows "New" for two days, and becomes
Today's line; a longest session is celebrated once (the confetti of D30) when it is
set this week, beats an earlier best and lasts at least 20 minutes; a small line shows
each measure over eight weeks, with its direction. On Today, the pace comes first
when it warns, then a record, then a card just unlocked; otherwise nothing, so the
line stays worth reading. Every threshold here (3, 6, 5 answers; 10 minutes; 15
points; 1.3 times; 10 days; 20 minutes) is a stated choice, not a result.

**Rejected.** Rankings or comparisons with other students (D16); one combined score
(ANALYTICS.md §2); a pace that asks for more hours when a week is light (the plan
already holds the work; a light week may be a rest the student needs); a best time of
day from fewer than 3 answers a part; insights about sleep, screen time or place
(not recorded, and asking is surveillance).

**Disclosed.** Small numbers: a share of 3 sessions moves in thirds, and the cards say
how many they rest on. Time away is time off the page, not proof of distraction. The
forecast uses population weights, so a gap is a hint about the model as much as about
the student. Starting on time sees only sessions started with the timer. Checked in
Chromium only, at 1280 px in light and dark and at 390 px, on the demo's student
(`cps demo`): the pace, two locked cards, no clear best time (52 % against 46 %), and
the forecast 10 points below.

## D81. A course's topics: pasted once, read by rules, shared with classmates

*The owner, 2026-10-21, after reading docs/CURRICULUM.md §3a: "build the classmate
sharing plus paste reader".*

**Chosen.** Ways A and C of CURRICULUM.md §3a, without a model and without a new
dependency.

- *The paste reader* (`cps/syllabus.py`, pure). The student copies a course's program
  and pastes it; rules cut it into topics. "Week 3: ...", "Semaine 3", "Settimana 3",
  "Semana 3", "Woche 3" give a week; "Lecture 5", "Cours 5", "Leçon", "Séance",
  "Lezione 5", "Clase", "Aula", "Vorlesung", "Hoorcollege" give a lecture; a line
  under one belongs to it until the next. Bullets and numbering are dropped ("1.",
  "2)", "1.3", "a)", "iv."), but a bare number stays ("3 laws of motion"); a
  one-letter abbreviation counts only before a colon or a dash ("L1 norm" is a
  topic, "L3: Banach spaces" a lecture). Headings, a pasted table's header row and
  links are skipped; cells of a pasted table are joined; bullets run together on one
  line are split. At most 60 topics of at most 120 characters.
- *Placed on the weeks of lectures.* A topic's week is the course's n-th week with
  lectures in the timetable (weeks without them, such as a break, are not counted);
  its lecture, the n-th lecture's week. A list that names no week is spread over the
  weeks in order, each taking a share of the topics as large as its share of the
  lecture hours (D50). The student sees each topic with its week before saving
  ("Read it"), and can change the text and read it again.
- *Shown where it is studied.* A session reviewing "the week of 19 Oct" shows "In the
  syllabus: Quadratic forms" on Today and on its own page; "what was taught before"
  shows the weeks begun before the plan. The session's title, and so its id, does not
  change (`_week_label` names a week in one place). A session of a course without
  topics links to the course's page.
- *Shared with classmates, opt-in.* Saving can offer the list to students of the same
  university (as the profile writes it, D39) who take a course of the same name,
  without a name. Their course page shows up to three lists, the most taken first,
  with the first three topics; one tap takes a list, placed in their own timetable,
  and counts one use (once per plan). Today names "Topics from a classmate" in its
  fold while a course has none and a list waits. Not sharing again, or deleting the
  plan, withdraws the list; copies already taken stay with those who took them. The
  shared list is in the plan's copy of its data (D43). Settings links to the topics.

**Rejected.** A model for this first step (CURRICULUM.md §3a: E comes after, behind the
AI switch); reading a PDF on the server (a new dependency; pasting avoids it); dates
in a program (a date stays in the title: day-month orders differ by country); sharing
by default (the owner's opt-in; a list says nothing about who wrote it, but a student
may not want to give their work away unasked); showing who shared a list; a rename
of the plan's weekly topics after the syllabus (it would change sessions' ids, and
their reports with them).

**Disclosed.** No real syllabus was tried: the rules come from the shapes listed above,
with a case per language in `tests/test_generality.py`. Week numbering follows the
timetable's weeks with lectures; a program that counts a break week as a week is one
week off after it, which the preview shows. A shared list has no report button yet:
it is only titles, without links, read by the same rules. Classmates are matched by
the university and course names as written; two spellings of one course do not
match. Checked in Chromium only, at 1280 px in light and dark and at 390 px: the
course list, a pasted program read, saved and shared, the session's syllabus line, a
second student seeing the list on Today and taking it.

## D82. Your memory: progress that only spaced recall can grow

*The owner, 2026-10-21, with a screenshot of the insights: "i need more graphs,
numbers, colours, stuff that makes u addicted to progress but also that addiction
MUST DIRECTLY TRANSLATE TO QUALITY OF STUDYING, find the match from empirical
research and everything must converge to the ultimate goal of making study
efficient, fun, addictive (how do we retain memories? by intensity or repetition,
hence study something and make it intense=interesting, or repeat solving exercises
even with solutions aside several times and spacing such practice!)".*

**The match, from the checked references (docs/REFERENCES.md).** Practice testing and
spaced practice are the two techniques rated of high utility in a review of ten
([ref:dunlosky2013]); practice tests beat restudying ([ref:adesope2017]) and quizzing
raised classroom achievement ([ref:yang2021]); the best gap between reviews grows
with how long the memory must last ([ref:cepeda2006], [ref:cepeda2008]); left alone,
most students reread rather than practise retrieval ([ref:karpicke2009]); monitoring
progress, physically recorded, helps reach goals ([ref:harkin2016]). So the numbers to
watch grow must be ones that only spaced retrieval moves. Hours, pages and minutes on
the app are not among them. On "intensity": no checked reference here says that
interest or emotion strengthens memory, so the app does not claim it. What it can
show is effort at the right moment: in the memory model, a recall made when
recall had fallen adds more than one made at once (FSRS's spacing term, `memory.py`;
`tests/test_learning.py` holds it for FSRS-6).

**Chosen.** A "Your memory" section at the top of Progress (`cps/learning.py`, pure;
`service.learning_view`, from the plan's FSRS replay):

- *Memory strength*: the median stability of the topics taught so far, in days
  (the days until a topic's predicted recall falls to 90 % without a review), as a
  big number and a line over eight weeks, "up from" the first. Milestones (a week,
  two, a month, two, three, six) get the confetti once (D30) and a badge.
- *Today's map*: every taught topic as a tile, grouped by course, coloured in four
  levels of today's predicted recall (90 % or more, 80, 70, below), with the count of
  each and, in its tooltip, the course's syllabus topics (D81). A self-test moves a
  tile up; time without one lets it fade.
- *Memory days added*: the stability the week's reviews added, summed over topics, in
  columns over eight weeks. A review after a gap adds the most; one crammed right
  after the last adds little; a forgotten topic's loss counts against it.
- *Recall reps*: self-tests answered, exam practice done, flashcards answered, per
  week, with this week's split: repeated retrieval, the user's "repeat solving
  exercises several times".

The colours: one teal ramp of four steps, an ordered scale checked against the light
and the dark surfaces (the light end clears 2:1, the steps are monotone and apart),
with its own steps in dark mode (the strongest brightest), and the text on each
tile in ink or white at 4.5:1 or more; levels are also written as numbers, and a
topic to review has a dashed outline, so colour never says it alone. Teal is not
used elsewhere in the app; red stays for exams and today.

**Rejected.** Points for minutes or sessions (they reward presence, not memory); a
ranking against classmates (D16); counting unreported sessions as reps (a rep is an
answer or a tap; the plan's own convention, D44, still decides the model's state);
claiming that intensity or interest builds memory (no checked reference); a single
"learning score" (ANALYTICS.md §2).

**Disclosed.** All of it is the memory model's estimate with average weights, said on
the section and in "How it is measured", not a measurement of the student; a topic
starts "seen once and shaky" (D50), so the first weeks' strength is low by
construction and its growth looks steep. Recall reps count what was reported, not
what was learned. Checked in Chromium only, at 1280 px in light and dark and at 390
px, on the demo's student: strength 11 days, up from 0.4, 7 topics strong, 8 good,
3 fading.

## D83. A whole course page: its topics, its assessment and its credits, by rules

*The owner, 2026-10-21: "create the study plan based on the official syllabus of unis
(is there a common structure they share so that we can parse it without API calls?
or use a very cheap model?)".*

**The common structure.** In the European Higher Education Area, the ECTS Users' Guide
recommends the same items for every course unit in a catalogue: its code and title,
type, cycle, year and semester, number of ECTS credits, lecturers, learning outcomes,
mode of delivery, prerequisites, course content, recommended reading, planned
learning activities and teaching methods, assessment methods and criteria, and
language of instruction ([ref:ects2015], page 57); one credit is 25 to 30 hours of
work (page 10). It fixes neither their order nor their layout, so every university
writes them its own way, in its own language. That is enough for rules: the headings
recur ("Course content", "Contenu du cours", "Programma", "Contenidos", "Inhalt",
"Inhoud"; "Assessment", "Modalités d'évaluation", "Modalità d'esame", "Sistema de
evaluación", "Prüfungsform", "Toetsing"), and the weights of an assessment are
written as percentages.

**Chosen.** The paste reader (D81) takes a whole course page too (`cps/syllabus.py`):

- *Sections*: a line that is one of about a hundred headings, in seven languages,
  opens a section (content, learning outcomes, assessment, prerequisites, reading,
  teaching methods), with what follows it on the line ("Assessment: written exam
  70 %"); numbered headings count ("3. Course content"), bulleted lines do not (a
  list item "- Evaluation: kernel and image" stays a topic). The longest section of
  each kind is kept, so "Exam: 15 January" above the assessment's list does not hide
  the list.
- *Topics* come from the content section when it has one with a topic in it, else
  from all the text, as before: learning outcomes and reading lists are not topics.
- *Assessment*: its parts and their percentages ("Written exam 70 % and coursework
  30 %", "(60 %) examen final"), kept only when they add up to 100, within 1.
- *Credits*: "6 ECTS", "ECTS: 7,5", "9 CFU", "5 LP", "6 EC", from 1 to 30, and the
  hours of work they stand for, 25 to 30 an ECTS credit, lectures included.

The course's page shows the assessment and the workload above its topics ("6 ECTS
credits: about 150 to 180 hours of work in all, lectures included"), in the preview
and once saved; saving the topics' own lines again keeps what the page said.

**Rejected.** A model for this step: the rules read the common structure at no cost;
the model stays the route for what they cannot read (PDFs, prose, tables), behind
the AI switch, CURRICULUM.md §3a, at most $0.40 a ten-page PDF with the default model
and $0.01 with the smallest (`benchmarks/syllabus_cost.py`). Using the assessment's
weights or the credits in the plan: exam weights exist (D49, set by the student), and
the credits' hours are a typical workload, not the student's; both are shown, and the
student decides. Sharing the assessment and credits with classmates: the shared list
is topics only (D81); the next step if students ask for it.

**Disclosed.** No real course page was tried: the headings are the ECTS guide's items
in the words of seven languages, with a case per language in
`tests/test_generality.py`. A page without headings is read whole, as before. A
percentage that is not a weight (an attendance rule) makes the sum miss 100 and the
assessment is not shown. Outside the EHEA (the United States, for one) credits are
not ECTS and are not read.

## D84. Flashcards from notes: read by rules, picked by the student, the model on request

*The owner, 2026-10-21: "to create flashcards from content (people will pay for
this)".*

**Why.** Practice testing is one of the two techniques rated of high utility in a
review of ten ([ref:dunlosky2013]); left alone, most students reread instead
([ref:karpicke2009]). Writing cards is the step that stops them. Reading the cards out
of notes the student already has removes most of it, and the flashcards (D29, FSRS-6)
then space the retrieval.

**Chosen.**

- *The reader* (`cps/cardmaker.py`, pure, no model): five shapes, in seven languages'
  words. A question and its answer ("Q:/A:", "Question/Réponse", "D:/R:",
  "Pregunta/Respuesta", "Frage/Antwort", "Vraag/Antwoord", "Pergunta/Resposta"; a line
  ending in "?" and the next); a term and its definition ("Term: definition", "–",
  "=", "::", "→"); a list under a heading ending in ":" (two to eight items, the card
  says how many); a word in bold, highlighted or an Anki cloze, as a gap; a definition
  sentence ("An eigenvalue is a…", "Une valeur propre est un…", "Un autovalore è un…",
  "Ein Eigenwert ist eine…"). Not cards: sentences about "it" or "this", "Note:",
  "Date:", a week of the syllabus, a link. A definition sentence is tried before a
  term's "=", so "Ein Eigenwert ist eine Zahl λ mit Av = λv" is a definition. Each
  card once, at most 200 (the flashcards' own limit for one paste).
- *The page* (Flashcards → "Make cards from your notes", or "Make flashcards from these
  notes" on a text note): paste, read, see every card found with its kind, untick
  what you would not ask yourself, choose the course, add. Nothing is added before
  the student chooses. "Also the other way round" adds the reverse of each term and
  definition.
- *The model, on request*: with AI on (D12), "Read them with AI too" sends the notes
  and the course's name to the model, which writes at most 40 cards from the text
  alone (its instructions forbid adding facts); its cards come first, marked "Written
  by AI", with a line asking the student to check them; the rules' cards stay below.
  The answer is held to a schema and to the flashcards' limits; a wrong or empty
  answer leaves the rules' cards. The privacy page names what is sent.

**What it would cost, and the paid tier.** One call at most, as the app counts it
against the monthly cap before making it (a full box of 20,000 characters, the
answer's whole cap): $0.20 with the default model, $0.10 with the middle one, $0.005
with the smallest (`benchmarks/syllabus_cost.py`). The rules' cards are free and stay
free. The model's cards are the natural paid feature the owner named; payment,
prices and accounts are the owner's to decide (CLAUDE.md), so nothing about paying is
built: the switch is the existing AI setting and its caps.

**Rejected.** Making cards without the student's choice (a card nobody would ask
themselves is noise in their reviews); a model by default (cost, privacy, and the
rules already read the usual shapes); cards from photos of notes (that needs the
model's vision or an OCR dependency; the next step if students ask, behind the same
switch).

**Disclosed.** The shapes come from how notes are commonly written, not from students'
real notes; no model answer has been tried on real notes (the tests use a fake
provider). A card made by rules is only as good as the line it came from; the
preview is there for that.

## D85. Notes for a study group: text or photos, seen by its members only

*The owner, 2026-10-21: "the note sharing system in groups".*

**Chosen.** A set of notes (D26) can go to one of the student's study groups (D28),
beside "Only me", "Followers" and "Everyone". Notes can now be written as text (up to
20,000 characters) beside or instead of the photos; the text is what flashcards are
made from (D84).

- *Who sees a group's notes*: its members, and only while the author is one; a note
  leaves the group with its author (it stays theirs, in their diary). Never across a
  block. A group note is in no feed and not in the library, which are for followers
  and everyone; its photos follow the same rule (the server checks who asks).
- *Where*: the group's page lists its notes, newest first, with "Share notes with the
  group" (the form opens with the group chosen) and, for text notes, a link to make
  flashcards from them. The author can move a note to the group, or out of it, from
  its menu.
- *Stored* in the posts table, as before: `visibility = "group"` and the group's id in
  the post's data; no new table, so the data copy (D43) and deleting a plan already
  cover them.

**Rejected.** A shared, editable document per group (a different product, with
conflicts to resolve); notes visible to former members (a group's notes are for
those who study together now); notes in several groups at once (one choice, like the
other visibilities; post again for a second group).

**Disclosed.** Group notes have the library's moderation (report, block, hidden after
three reports) and the same "own work" checkbox. Checked in Chromium only.

## D86. The workload check: what a course's credits stand for, against the plan

*The owner, 2026-10-21: "build the workload check".*

**Chosen.** On each course's page (D88), the hours its ECTS credits stand for, 25 to 30
a credit, lectures included ([ref:ects2015], page 10), against the hours the student
has for it: the course's lectures in the timetable from the plan's first day, and
the plan's study sessions for it, done (not skipped) and to come. One sentence says
where the total falls ("97 h in all, 53 h under what the credits suggest"; "within";
"more than"), a bar shows lectures and study against the credits' band, and "How it
is counted" says what is in and out. The credits come from the course page the
student pasted (D83), or are typed on the course's page (1 to 30, halves allowed;
typed credits win, empty takes them off). The Courses list notes a course with fewer
hours than its credits suggest.

**Rejected.** Raising the plan's hours for a course below its credits: the credits
describe a typical student's workload, not this student's, and the app never asks for
more (D80's pace). The plan's hours follow the weekly hours the student sets and the
exams' dates; an exam's weight (D49) only reorders self-tests between topics fading
together, so it is not offered as a way to more hours. Counting hours logged outside
the plan: they are not tied to a course reliably.
A red warning: being under the credits is common, as is being over.

**Disclosed.** Lectures before the plan began are not counted, so a plan made in the
semester's fifth week shows fewer lecture hours than the course has. The plan's
future sessions change as it replans. Outside the EHEA credits are not ECTS.

## D87. Cards filed under a week, practised with that week

*The owner, 2026-10-21: "build ... cards tied to the week".*

**Chosen.** A flashcard can belong to one week of lectures of its course (a column
`week` on `cards`, the Monday, empty for the whole course). The card maker (D84), the
new-card form and a card's page offer the course's weeks ("Week 3 · 12 Oct"), the
week in course by default; a link from a week opens the maker for that week. A week's
cards are practised from three places: its row on the course's page ("Practise its 4
cards"), the self-test of that week on Today and on the session's page ("Your cards
for this week"), and the address `cards/review?course=…&week=…`. Practice shows each of
the week's cards once a day, the due and most overdue first, then the others, then
the new; an answer is an ordinary review, so FSRS counts the days since the last one
and a card practised before it is due gains less. Cards without a week stay in the
course's deck as before, and every card keeps its own schedule.

**Rejected.** Counting a week's card answers as a self-test of the plan's topic: the
student reports the session already, and both would count the same recall twice.
Showing cards outside their schedule more than once a day: FSRS gains little from it.

**Disclosed.** Weeks are the timetable's weeks of lectures from the plan's first day;
a card filed under a week keeps it if the timetable changes.

## D88. Courses: a section of its own

*The owner, 2026-10-21, with a screenshot of the topics page in French: "there's
problems with formatting too, and i think it should be a section per se the one for
syllabus and content so a student can check what's been done and what's to do, see
the progression and access material simply, maybe later on we can make a connection
to a student's education platform".*

**Chosen.** A Courses section in both bars, between Tasks and Focus on a computer and
after Calendar on a phone.

- *The list*: each course with its colour, its next exam, a bar of the weeks taught,
  how many were reviewed, its topics and cards, and a note when its hours fall under
  its credits.
- *A course's page*: progress (weeks taught out of all, weeks reviewed at least once,
  this week); then week by week, each marked done (✓), in course (●) or to come (○),
  with its syllabus topics (D81), "reviewed n times" or "taught, not reviewed yet",
  today's predicted recall in the colours of Your memory (D82), the reviews planned,
  its cards (D87) and its links; the topics taught before the plan and those without a
  week; the assessment and the workload check (D86); and its material: the deck, the
  student's notes and their groups' notes for the course (D85), the classmates' notes
  in the library, and links.
- *Links to material*: the course on the learning platform, slides, a shared folder:
  an address (http or https only, at most 500 characters) and a name, for the whole
  course or one week, at most 30 a course, kept in the plan and seen by the student
  only. They open in a new tab. This is the simple way to "access material" now; the
  connection to the platform itself is CURRICULUM.md §5's, which needs a university's
  agreement and a token policy, and is not built.
- The topics' list (D81) moved here: the old address leads to Courses, and each
  course's page leads to its topics.
- Spark shows it around the first time, as every section (D77): the list, the weeks,
  the workload, the material; Today's tour names Courses among the sections.

The phone's bar has six tabs since: it takes the whole width and Spark waits just
above its right end, as it did below 340 px (AUDIT item 69). Measured in Chromium at
320, 344, 360, 375, 390 and 430 px in English, French and Italian: no label touches
another or leaves the bar; the tightest gap is 2.1 px, French at 320 px.

**Rejected.** Folding Courses into Focus or Settings: a student looks for a course
first, and the owner asked for a section. Apple's five-tab advice for phones: six fit,
measured, and Spark moved rather than a section hiding. Reading the platform's
course pages now (CURRICULUM.md §5: per university).

**Disclosed.** A week is "reviewed" once one of its study sessions was done, which
says nothing of how well; recall today is the model's estimate (D82). Checked in
Chromium only, at 1280 px light and 390 px dark, on the demo's student.

## D89. The science behind it: one page, for students and their teachers

*The owner, 2026-10-21: "for the demo that i want to send to my teacher to review, and
for a user potentially interested, put somewhere maybe if you touch on the logo, how
the engine works explained with the same webpage design with analytics colours even
the maths behind it and science behind it but in a user friendly way".*

**Chosen.** A page, "The science behind it", at `/science` for anyone (a teacher needs
no plan) and at `/p/{token}/science` inside a plan. Inside a plan, the logo opens a
small menu: Today, or this page; the footer of every page and the home page link to it
too. It says, in order: what the app does in three steps (predict, plan, learn); how
memory fades (the forgetting curves of three topics, in the memory colours of D82, and
FSRS-6's curve as a formula); why the wait matters (the stability a successful recall
adds after 0, 5, 15 and 30 days, as a chart and a table, and the update as a formula
whose last term is the spacing effect); testing beats rereading (five checked studies,
each in one sentence); how the week is planned (the assistant's five rules, and the
research planner, AO* with an SSP-MMC-style cost, as the reference that checks them);
what is fitted to the student and when; what is not known yet; and the sources.

**Every number is computed or cited.** The curves, the table and the settings quoted
(the 90 % target, 20 new cards a day, 10 minutes for a forgotten card, 400 answers
before a student's own weights, 25 to 30 hours an ECTS credit) are computed by
`service.science_view` from FSRS-6 and the app's constants as the page is drawn, so the
page cannot disagree with the app. Each number from research is one its checked entry
in docs/REFERENCES.md states (`tests/test_science.py` checks both, and that every source
is a checked entry with its own DOI). The planner's "about one session in twenty",
"half a minute" and "a hundredth of a second" are `benchmarks/rule_vs_planner.py`'s,
as quoted in the assistant's own documentation.

**Rejected.** A page of maths for specialists (the owner asked for it user friendly:
each formula comes with one sentence saying what each letter means); MathJax or another
script for the formulas (an external script, and the CSP; HTML's `var` and `sup` are
enough); a claim that the app raises grades (not measured; the page says so).

**Disclosed.** The page describes FSRS-6 with its default weights; the research planner
runs FSRS-4.5 (D52), which the page does not detail. Checked in Chromium only, at
1280 px light and 390 px dark, in English and in Italian.

## D90. A semester's program in one document, pasted or as a PDF

*The owner, 2026-10-22, sending their school's semester syllabus (a 17-page PDF of
seven courses): "parsing syllabus and ECTS, topics, evaluations?"; asked whether a PDF
library could be added: "Yes, add pypdf".*

**Chosen.** Courses → "Import your semester's program": the student chooses the PDF, or
pastes its text. The server reads the PDF's text with pypdf, keeps nothing of the file,
and `syllabus.courses` cuts the document into its courses: at the names its contents
page lists, at the plan's own course names, else at the title above each repetition of
the headings a course has (outcomes, content, assessment). Page headers, footers and
page numbers (any short line repeated three times that is not a heading, a week, a row
or a field) are dropped first. Each course found is offered to the plan's course with
the most words in common ("Algebra 3" and "ALGEBRA 3 - CM"; "Algebra 2" is not one),
and the student can change it or leave it out; nothing is saved before "Save these
courses", and a text changed since it was read is read again rather than saved.

Within a course, the reader now knows what such a booklet holds (AUDIT item 74):

- **A dated schedule.** A row led by its date ("Tue, 15-09-26 1 Groups…", "lun. 5 oct.",
  "9/15/2026", "Sept 14") is one topic; the weekday, when given, settles which number is
  the day; a number alone ("12.3 Groups") is a section, not a date. A cell that wraps
  goes on the row above; what the row says to read ("Gallian, Part 1, Chapter 3") is
  kept apart as its reading; "Continuation" and a day without class are not topics.
  Numbered rows are weeks only under a header that names a week column ("Week  Content");
  a numbered list stays a list.
- **Assessments in their week.** A row whose first sentence names a mock exam, a midterm,
  a quiz, a partial or a presentation ("Midterm. Regular expressions") gives that
  assessment in its week and the rest as the topic; an assessment part held "in weeks 3
  and 10" keeps its weeks. Both appear on the course's week rows (D88), in red, the
  colour of exams. A session reviews a week's topics, never its mock exam.
- **Assessment weights as written.** "Partial exam 1 (20%)", "midterm 40% (written)",
  "2 quizzes … in weeks 3 and 10: 20% (10% + 10%)" (the split in brackets is not a part),
  lines that wrap; still kept only when the parts add up to 100.
- **Hours of classes.** "84h / semester", "42h Lectures + 42h Tutorials", "21 hours CM /
  21 hours TP", "Ore di lezione: 48": the course's contact hours. The workload check
  (D86) then says what the credits leave for the student's own study, and that over the
  course's weeks of lectures (for 6 credits and 72 h of classes: "the rest, 78 to 108 h,
  is your own study", `tests/test_program.py`). Hours a week, and office hours, are not
  read as the semester's.
- **More headings.** "Learning objectives", "Course description" (the content, when it
  holds the list), "Required/Recommended readings", and headings that only end a section
  (language, format, level, semester, credits, the staff, the hours), so "Language of
  instruction: English" is no longer a topic. Of several content sections, the one with
  the most topics is read; prose (two sentences, or sixteen words) and the label over a
  bulleted group are not topics; a line a PDF wrapped joins the one above.
- **Days place topics.** A topic's day puts it in the teaching week that contains it
  (`syllabus.place`); without a year ("lun. 5 oct.") it takes the year of that week; a
  day outside the timetable's teaching weeks falls back on the week number. Topics saved
  again from their lines keep the day and the reading they had.

**Why rules, again.** The same reasons as D81 and D83: free, on the server, the same
answer every time, and the student checks every course before it is saved. The real
booklet the owner sent was read by these rules: all seven courses with their credits,
hours and assessment, the topics of six (one has prose only), with weeks or dates for
three. It is not in the repository, which tests the same shapes with made-up booklets in
English, French,
Italian and German, and a US one with the month first (`tests/test_program.py`,
`tests/test_generality.py`).

**Rejected.** A model for every PDF (D83's reasons; still the paid candidate for prose,
CURRICULUM.md §3a); OCR for scans (a heavy dependency; a scan is told to paste its text
instead); keeping the PDF to read it again later (nothing needs it); PyMuPDF (its AGPL
licence); pypdf was chosen as pure Python, with no compiled part to ship.

**Disclosed.** One real program document was tried, the owner's; the others are written
for the tests. A PDF is read within 10 MB, 80 pages and 200,000 characters; a PDF crafted
to make pypdf work long within those is not stopped. An upload above 1 MB passes through
a temporary file the web framework deletes at the end of the request. Course names are
matched by their words, not their meaning ("Analyse 3" and "Analysis 3" are not matched).
Checked in Chromium only.

## D91. Tips by topic, and what research says about the brain and motivation

*The owner, 2026-10-22: "making the tips page not a whole scrollable but u click on a
category and get results, neuroscience of learning, of effort and reward, of tips and
tricks to make studying motivating and inherently rewarding".*

**Chosen.** The tips page lists its topics, each with a line saying what it is about and
how many tips it holds; a topic opens on its own page, with the other topics as a row of
pills above it. A tip linked from Today, Focus or the coach opens on its topic's page at
the tip. Two topics are new, ten tips in all, each from abstracts read at Europe PMC on
2026-10-22:

- *How the brain learns*: recalling strengthens a memory more than rereading
  [ref:karpicke2008] [ref:adesope2017]; dopamine neurons signal prediction errors, and
  guessing first helps students [ref:schultz1997] [ref:pan2023]; spacing works in single
  cells [ref:kukushkin2024]; curiosity engages the dopamine circuit and the hippocampus
  [ref:gruber2014]; a promised reward does too, before learning [ref:adcock2006].
- *Motivation and reward*: expected rewards lower the wish to go back to a task, positive
  feedback raises it [ref:deci1999] (until now cited from a search engine's summary,
  now read at the source); choice raises motivation [ref:patall2008]; effortful learning
  feels like learning less [ref:deslauriers2019] [ref:kornell2008]; effort can become
  rewarding [ref:eisenberger1992] [ref:inzlicht2018]; and, honestly, growth-mindset
  programmes have weak effects on grades [ref:sisk2018].

Each says how strong its evidence is, what it does not show (animals, one laboratory
study, money as the reward, reviews that propose rather than test), and, where true,
what in the app already does it. The tips' rules (D62) hold: only checked sources, every
number one they state, French and Italian for every sentence.

**Rejected.** Claims the abstracts do not make ("dopamine makes you learn", sample sizes
not given); popular sources (books, talks) without a checked study; a tip per study in
the weekly note's place (D64 keeps its own pace).

**Disclosed.** Abstracts, not full texts. The brain tips describe research; how far it
carries to a student's semester is, for most of them, not known, and each says so.

## D92. Moodle: links and the program now, an integration when a university agrees

*The owner, 2026-10-22, asked about "moodle login and course retrieval"; chose "Not yet:
links + plan".*

**Chosen.** Nothing that signs in to Moodle is built. A student keeps links to a course's
material (D88), imports the program (D90), and gets deadlines from Moodle's calendar
export as before. CURRICULUM.md §5a writes down, step by step, what to do the day a
university agrees: the agreement and its data protection review first; a dedicated,
read-only web service on the university's site with six functions, each checked in
Moodle's own source on 2026-10-22; the student's token encrypted, never logged, never in
the plan's copy, deleted with the plan; the student shown what was read before it
changes the plan; tests against a fake Moodle, and a generality case for a second site.

**Why.** A Moodle token opens a student's whole account (CURRICULUM.md §5); asking for
passwords or tokens without the university's agreement would put that key in a pilot's
database for a benefit the program import already gives most of.

## D93. Light on any device: nothing loops while a page is read, and solid glass where blur is slow

*The owner, 2026-10-22: "i have a very powerful laptop we need to make sure it is not too
heavy to run on simpler hardwares".*

**Measured first** (`benchmarks/page_cost.mjs`, headless Chromium, which draws without a
graphics chip, so blur and compositing run on the CPU: a stand-in for a weak one). On
main (e61158a), every plan page kept the browser at 73 % to 110 % of a CPU core while it
sat open and nobody touched it (Tips 73 %, Today 110 %, the home page 95 %). Paused
animations brought it to 0 % to 4 %; removing the blur alone, to 19 % to 39 %. The cause
was the combination: the sky drifting behind the glass (90 s, forever), Spark's loops, the
garden's sway and the home page's lights kept the page drawing 60 frames a second, and
each frame made every pane blur again. Any one of them moving cost about as much as all
of them (Today: 108 % with both Spark and the garden, 106 % or 93 % with one of them,
7 % with neither). Spark's tour also laid the page out on every frame while open.

**Chosen.**

- **Nothing loops while a page is read.** Ambient motion (Spark, the garden, the home
  page's field and lights, the focus dial's breath, a running session's pulse) plays for
  six seconds after a page arrives or after a tap or a key, then rests (`data-rest` on
  `<html>`, set by `motion.js`; the CSS pauses every endless animation); the next tap or
  key wakes it, and Spark wakes under the pointer. Scrolling and moving the pointer do
  not wake it, or a page being read would never rest. The sky no longer drifts at all: it
  still follows the sun through the day (D76). A test checks that every endless
  animation in the stylesheet is one that rests, or a spinner.
- **Solid glass where blur is slow.** A new setting, Glass: Automatic (the default),
  See-through, Solid. Solid draws plain surfaces with no blur anywhere. Automatic is
  see-through unless the device asks for less transparency (`prefers-reduced-transparency`)
  or drew fewer than 30 frames a second while the page arrived (measured by `motion.js`
  over 45 frames, half a second after load); such a device then starts solid on its next
  pages too (one word kept in its browser, said on the privacy page).
- **Scripts that drew every frame**: the tour places its light only when its target
  moved; the focus ring moves on every frame while the page is in use and with the digits,
  once a second, while it rests.

**Result** (same script, same machine; whole browser, % of one core; "lively" is 1 to 9 s
after the page arrives, "reading" 15 to 25 s):

| Page | Reading, before → after | Lively, before → after | Lively, solid |
|---|---|---|---|
| Home | 95 % → 3 % | 103 % → 61 % | 46 % |
| Today | 110 % → 4 % | 109 % → 65 % | 20 % |
| Courses | 100 % → 3 % | 94 % → 54 % | 18 % |
| A course | 107 % → 4 % | 108 % → 68 % | 18 % |
| Tips | 73 % → 0 % | 73 % → 28 % | 8 % |
| Focus | 100 % → 4 % | 102 % → 60 % | 20 % |

Scrolling with the CPU slowed four times, frames slower than 60 Hz allows: before, up to
16 % (Today); after, 0 % to 14 % see-through (the longest, a course's page) and 0 % to
2 % solid. Page weight was not the problem: pages are 154 to 179 kB compressed, and both
hosts compress (Render serves brotli, Caddy zstd and gzip).

**Rejected.** Turning the glass and the motion off for everyone (the owner chose them,
D73, D66; on a capable device they cost nothing once a page rests); detecting a weak
device by its number of cores or its memory (no browser reports its graphics chip, and
Safari hides both; measured frames say what matters); a separate "lite" version of the
app (two sets of pages to keep).

**Disclosed.** Measured in headless Chromium on one machine, its software rendering
standing in for a weak graphics chip; not measured on a real low-end phone or laptop, nor
in Safari or Firefox. In this measurement Automatic stayed see-through at phone size
(frames held 30 a second) and turned solid at a 1280-pixel window. For the first six
seconds after a page opens, or after a tap, see-through glass still costs a weak device
about half a core to two thirds; Solid, about a fifth. A device judged slow once (a
busy moment can do it) stays solid on Automatic until See-through is chosen or the site's
data is cleared. Without scripts, nothing rests: the page works as before and costs as
before.

## D94. An account with an e-mail and a password, before the plan

*The owner, 2026-10-23, before giving the app to the cohort: "we need to make the user
make an account the first time they enter … they need to make an account with their
email". Asked how, the owner chose an e-mail and a password, the address confirmed
later rather than before the first plan.* D35 had declined e-mail links and passwords
"until launch"; this is launch.

**Chosen.**

- **The account first.** The home page offers "Make your account" (an e-mail address
  and a password) before the two ways to start; the plan made next belongs to it
  (`accounts.token`), one plan an account, kept across semesters as before (D36). The
  tests' own apps keep accounts off (`Config.accounts`), so the rest of the suite still
  checks plans as D35 made them; `cps web` and `cps demo` turn them on, and
  `CPS_ACCOUNTS=off` turns them off again.
- **A plan of an account opens only for it.** Every `/p/<token>/…` and `/s/<token>/…`
  page of such a plan asks anyone not signed in to that account to sign in, whatever
  address they hold; after signing in they land on the page they asked for (only a page
  of their own plan, never another site). Two things stay open by their own link: the
  calendar feed, which a calendar app reads without anyone signed in, and the app's
  manifest, which a browser fetches without cookies. A plan without an account (one
  made before, a demo student, D31) still opens by its address.
- **The password.** OWASP's Application Security Verification Standard 4.0.3, V2.1: at
  least 12 characters once runs of spaces count as one, up to 128, no rule about kinds
  of characters; and a short hand-written list of obvious choices (digit runs, keyboard
  rows, "password" and "motdepasse" with digits), with any password of two different
  characters at most, and any containing the address. It is kept only as scrypt with a
  random salt, N = 2^14, r = 8, p = 5, one of the five settings of equal strength in
  OWASP's Password Storage Cheat Sheet (16 MiB a hash, against 128 for N = 2^17). Its
  settings are written beside it, so they can be raised later without locking anyone
  out.
- **Wrong passwords.** Ten in a row lock the account for 15 minutes, counted per
  account whatever addresses try (ASVS V2.2.1 allows up to 100 failures an hour; this
  allows 40); per address, at most 120 sign-ins an hour (password, passkey or code),
  and 40 new accounts and 40 new plans (they were 30 sign-ins and 10 plans): a class on
  one university network reaches the internet through one address, and a cohort signs
  up together. Signing in ends the session the browser had, if any. A wrong address
  and a wrong password get the same answer, and take as long (an unknown address is
  checked against a hash made for nobody).
- **Signed in: one cookie.** `cps_session`, a random value of 32 bytes; the server keeps
  only its SHA-256, with the kind of device (iPhone, Windows… from the browser's
  description) and when it signed in and was last used. HttpOnly, SameSite=Lax, Path=/,
  Secure whenever the site is reached over HTTPS; 90 days after its last use, the last
  use written down at most once a day, when the cookie is sent again. Signing out
  deletes it and the device's offline copies (D33). Forms keep their same-origin check
  (AUDIT 37), and a plan's pages still need the plan's token in their address, which
  another site does not know.
- **E-mail, for two things only.** A link that confirms the address (7 days), and a
  link that chooses a new password (2 hours, once; it signs every device out). Each is
  kept as a digest and works once; a newer one replaces an older one. Opening a link
  changes nothing: a button on its page does, since mail scanners open links first.
  "Forgot your password?" says the same whether an account has the address or not. Sent
  through any SMTP server (`cps/mail.py`, the standard library, `CPS_SMTP_*`), in plain
  text, with no image and no link but its own. Without one the app says it cannot send
  e-mail, the student confirms later, and the owner makes a reset link on the inbox
  page and sends it themself; the demo (`cps demo`) shows on screen the e-mail it would
  send, since its accounts are made up.
- **Confirming is not needed to use the app**, only to reset a password by e-mail: the
  owner's choice, so the first plan is not one trip to the inbox away.
- **Settings, "Your account"**: the address and whether it is confirmed (send the link
  again), change the password (the current one needed; the other devices are signed
  out), sign out, sign out the other devices. Passkeys and the recovery code stay, as
  other ways to sign in, and a sign-in with either opens the account too.
- **What goes, and when.** Deleting the plan deletes the account, its sessions and its
  links. An account that never made a plan is deleted 30 days after it was made; a
  session unused for 90 days, a link past its time, by the sweep. The plan's copy (D43)
  has the address, when it was made and confirmed, and the devices signed in; never the
  password's digest nor a cookie's.

**Rejected.** A code by e-mail at each sign-in (no password to forget or leak, but no
sign-in at all until an e-mail service is set up and paid for; the owner chose the
password); confirming before the first plan (the owner's choice); "Sign in with Google"
(D35); an authentication library or service (Supabase was weighed on 2026-10-23: it
replaces what the store already does, and its sign-in centres on what D35 avoided);
argon2 (the strongest choice, a new dependency to ask for; scrypt is in Python's own
`hashlib`); a check against leaked passwords (an outside service told of each password,
or of part of its hash).

**Disclosed.** Checked with the test client (`tests/test_email_accounts.py`) and in
Chromium; no real e-mail was sent, because no SMTP account exists yet (the owner's step,
`docs/HETZNER.md` step 6). The address is not proved to be the student's until it is
confirmed, and an account is made for any address typed. A plan without an account
(the demo's students) still opens by its address, which its calendar feed carries
(AUDIT 76). The list of obvious passwords is short and written by hand. The cookie is
the only one; that it needs no consent, being needed for the service to work, is this
project's reading of the ePrivacy rules, not legal advice.

## D95. Notes as PDFs

*Same request: "be able to upload their notes". Asked what that should cover, the
owner chose PDFs (not a bigger limit for photos, not a storage limit per student).*

**Chosen.** A set of notes (D26) takes up to three PDFs, 10 MB and 300 pages each,
beside or instead of its photos and its text, in the same field: a PDF is told by its
first bytes, not by its name. Each is written again page by page with pypdf before it
is kept (`pdftext.clean`): without its document information and XMP metadata (often its
author's real name, the app that made it), and without what runs when it opens (an open
action, additional actions, form scripts, its names tree). Its text, as far as it has
one, is kept with the post (50,000 characters for a set) and makes flashcards (D84),
after the set's own text; a scan has no text and is kept all the same. A PDF is seen by
exactly those who see its post, like a photo (D18), and is saved, then opened by the
device's own viewer (`Content-Disposition: attachment`), never shown inside a page of
the site. It goes with its post, with its plan, and is in the plan's copy (D43). The
post shows each PDF's name as uploaded, its pages and "Download".

**Rejected.** Showing a PDF inside the page (a viewer that runs what the file holds,
under this site's address); keeping the file as uploaded (its metadata names its
author); a storage limit per student (the owner did not choose it; the size and the
count of files bound an upload, the change limit of D35 bounds a plan's uploads an
hour).

**Disclosed.** Tried on PDFs made by the tests and by pypdf, with an author, a creator
and an open action; not on files from GoodNotes, Notability or OneNote. How long the
server takes to rewrite a large PDF was not measured. No limit on a student's total storage: a
student could fill the disk with many sets of notes over time.

## D96. What a student uses, counted only with their yes

*The owner, 2026-10-23, before the pilot: "can we implement a consentual tracking for
user to see what they use and not use in the first months of trial to then improve and
streamline the app?"* The event log of D15 says who came back and how often; it does
not say which of the app's thirty-odd pages anyone opens, which is what simplifying it
needs (the review of 2026-10-22 counted the pages; it could not say which are used).

**Chosen.**

- **Asked, never assumed.** Today asks once, in one card, "May the app count which of
  its parts you use?", with "No thanks" beside "Yes, count"; Settings has the same
  switch ("Help make the app simpler"), off until the student turns it on. No answer
  counts nothing. The answer is kept per plan (`usage_consent`), with when it was given.
- **What is counted: a part's name and a number a day.** Thirty-nine parts
  (`usage.PARTS`: Today, Calendar, a course's page, Focus, timing a session, saying how
  a session went, Flashcards, answering one, the coach, Settings…), each worked out
  from the page's address and the request's method alone (`usage.part_of`), so never
  from what the page held or what was typed; per plan, per day (UTC), how many times
  (`usage`: token, day, part, n). Not the hour, not the order, not how long. Addresses
  that are not a part a student chose to open are not counted: the panel fetched again
  after a change, the sky, a photo, the manifest, the counts' own page.
- **On the server, at the page.** The middleware counts after the page is answered,
  only a page that opened (200) or a form that went through (2xx or a redirect), in one
  statement that writes nothing unless the plan said yes. No script in the browser
  (D6), nothing stored on the device, no third party.
- **A no deletes.** Saying no, or turning it off later, deletes what was counted at
  once. Each day's counts are kept 180 days ("the first months of the trial"), then the
  sweep deletes them; they are in the plan's copy (D43) and go with the plan.
- **The student sees theirs.** Settings links to "What was counted": the parts used, on
  how many days, how many times, the last day, and the parts not opened since the yes.
- **The owner sees totals.** `/admin/<key>/usage` and `cps metrics`: how many said yes
  and no; for each part, how many of those who said yes used it, how many of them in
  the last 7 days, on how many student-days and how many times; the parts nobody used.
  Never a plan's address nor one student's row.

**Rejected.** An analytics service or script (D6; and a cookie banner for it); counting
by default with a way out (counting is not needed to make the plan, so it waits for a
yes); keeping the hour or the sequence of pages (more than "used or not" needs, and
closer to watching someone); asking during setup (one more question before the first
plan, which the review set out to cut); keeping counts after a no (allowed for what was
given before, but a student who says stop expects it gone).

**Disclosed.** With 10 to 20 students these are counts to read and ask about, not rates
to test, and those who say yes may use the app differently from those who say no. A
part used through a script alone (opening a fold, Spark's sheet, the calendar's views)
is not seen: only pages and forms reach the server. A day is a UTC day. That consent is
the right basis, and that server-side counts of this kind need no cookie consent, is
this project's reading of the GDPR and the ePrivacy rules, not legal advice.

## D97. Five sections, one message, one tour

*The owner, 2026-10-23, after the review of the app's weight (packages A and B before
the pilot, C in its first week): Community keeps its tab; Spark goes into the top bar;
what the teacher found heaviest was "too many sections".*

**Chosen.**

- **Five sections**: Today, Calendar, Courses, Community, You (the tab bar; on a wide
  screen Plan, Courses, Community, You, the plan and the calendar being one page there).
  **You** is one short page in three groups: Progress, Flashcards, Tasks, Focus and diary;
  Study tips, The science behind it; Settings, Connect calendar, Send feedback. Every other
  page belongs to one section, and the tab bar shows which: Progress, Flashcards, Tips,
  Tasks, Settings under You; Focus under Today, where its door is (each session's Start,
  and "Study something else" under the next step). The gear, the "Connect calendar" link
  and the logo's menu (D89) leave the top bar: their places are under You.
- **Spark in the top bar.** A small button at the end of the bar opens the same sheet
  (D71); nothing floats over a page's buttons any more.
- **One tour.** Today's, once after setting up, three steps: the next step; the week and
  how a session went; where the rest is. The other sections' tours (D77, 2 to 7 steps
  each) become one line under the page's title the first time it is opened
  (`service.SECTION_HINTS`), remembered like a tour; Settings' "Show it again" brings
  both back.
- **One session to report.** Today asks about the latest session that ended; those
  before it count as done as planned (D44) and say so, and can still be changed on the
  calendar.
- **One message.** Besides the plan, Today shows at most one card at a time, the first of:
  an exam just past (D56, one exam at a time), the end of the semester, the question about
  counting what is used (D96), a question that makes the plan fit (D98), an insight (D80),
  a tip the day calls for (D63) (`service.today_message`). What is under "More" stays.
- **Plain words, the first four.** "First self-test" is "First review", as its own
  detail already said; "Practice: 4.5 h" is "Exam practice: 4.5 h"; "Busy times not in
  your timetable" and "Your classes and busy times" say "when you are not free".

**Not changed yet: the other words, for the owner to approve.** "week of 21 Sep" on a
session (the lectures of that week: "lectures of 21 to 25 Sep" needs the week's last
day of lectures); "Self-test" (kept: it names what the student does, D24); "Usual weight"
(an exam's weight, D49); "recall reps" and "memory days" (Your memory, D82); "Keep your
plan" (a plan without an account, D35); "Busy times" on the calendar's button.

**Rejected.** Four tabs with Community under You (the owner kept its tab); hiding Focus
(it is where a session is timed; it moved, it did not go); one tour per section made
shorter (a line says what a section is for, and does not cover the page); Spark only on
Today (one place on every page is easier to find again).

**Measured** with `benchmarks/screen_load.mjs` (fixed by AUDIT 77), on this change and on
the commit before it (3cf1831), in Chromium at 390 × 844: tour steps on a new student's
first visits, 19 before (Your week 3, Today 6, Courses 1, Community 3, Focus 3, Progress
3), 3 after; pages with Spark's button floating over the content, 22 of the 35 pages before,
none after; Today at week 8, 30 things to tap before, 24 after. Not measured: whether
students find their way better; that is what the pilot and D96's counts are for.

## D98. Setting up in three screens; the rest asked on Today, one a day

*Same request: package A of the review.*

**Chosen.**

- **Three screens**: the timetable (or a week drawn by hand), **Your exams**, **Your
  week** with the plan in it ("Looks good"), then Today. On Your exams each course shows
  its exam's date, from the timetable or to type; how well it is known, its weight, its
  exam practice and "Skip" fold under its own "Adjust"; deadlines, how much to study and
  when the student is not free fold under one closed section, their defaults kept. The
  questions about the week (D42, D45, D69) and putting the plan in a calendar (D33) are no
  longer steps.
- **Nothing else on screen while setting up**: no tab bar, no top bar's sections, no "+",
  no Spark, and the logo is not a link. One way forward.
- **What setting up no longer asks comes back on Today**, from the day after the plan
  was made, one question a day, each with "Not now" (`service.FIT_QUESTIONS`): the week
  (sport, a job, the trip, when you study best), the learning platform's deadlines (not
  asked once its link is given), the plan in the phone's calendar. Taken or put off, a
  question is settled and the next waits for tomorrow; Spark's sheet and Settings keep
  every one of them at hand.

**Rejected.** Asking all of it later on one page (the same weight, moved); asking only
in Settings (nobody would find the trip to campus there); a question a day for good (three
in the first days, then none).

**Measured** as in D97: from the home page to Today, accepting every default, 14 taps
before (3 of them for the account, D94) and 7 after; the screens of setting up, 9 before
(the exams, six cards about the week, the week, the calendar) and 2 after (the exams, the
week); on the busiest of them, 80 things to tap or fill and 51 fields before, 25 and 6
after; its length, 5.8 phone screens before and 1.9 after. The plan made with the defaults
is the same plan: nothing in it changed, only what is asked when.

**Disclosed.** The defaults now stand unless the student opens a fold: a student who
trains every evening has those evenings planned until the week's question is answered,
from the second day. Checked in Chromium only.

## D99. A picture for each place under You

*The owner, 2026-10-25, looking at You (D97): "cool but average short attention-span
hyper dopamine seeking user needs icons or emojis or even better personalised
app-themed drawings for each of the sections, or else they'll struggle to get it the
first time (a deck of cards for flashcards, a to do list,...)".*

**Chosen.** Each of the nine rows begins with a tile of its own colour with the thing
drawn on it, as the icons of a phone's settings: a ring closing on a tick (Progress), a
fanned deck of cards with a question on the front one (Flashcards), a clipboard with ticks
(Tasks), a stopwatch partway round (Focus and diary), a lit bulb (Study tips), memory
fading and climbing back at each review, the curve the plan is made of (The science
behind it), a gear (Settings), a calendar page with one session marked (Connect
calendar), a speech bubble with a heart (Send feedback). Drawn as inline SVG in one
template (`_art.html`), white on the tile with the accents in a deep shade of it; no
image file, no font, nothing to load. Decoration: hidden from screen readers, since the
row's words say the same; a tile leans a little under the pointer and nothing moves on
its own (D93); it keeps its colours in high-contrast modes.

**Rejected.** Emoji (drawn differently on every phone and computer, and some not at all
on older ones); an icon font or a library of icons (a new dependency, and generic shapes
rather than the app's own); pictures on every page of the app at once (You is where the
places are listed; the tab bar has its icons already). Focus's links to Flashcards and Study
tips carry the same two pictures, so a place looks the same wherever it is linked.

**Disclosed.** Checked in Chromium at 390 px (light and dark) and 1100 px (dark, French);
the colours are a choice of taste, told apart by their drawings as much as by their hue.

*Added 2026-10-26, the owner on Study tips: "could add icons here too".* Each of its six
topics has its own tile: a mortarboard (How to study), a brain (How the brain learns), a
trophy (Motivation and reward), a loop closing on a tick (Habits), an hourglass (Breaks), a
moon asleep (Sleep, movement and coffee); "Ask the coach" a speech bubble with a question,
"The weekly note" a letter. Checked in Chromium at 390 px (dark, light) and 1100 px.

## D100. A look back worth looking at: the climb, pictures on Progress, the diary by week

*The owner, 2026-10-25, three screenshots: Progress's insights ("same icon principles
here, and the histogram is not really motivating"), and the diary ("boring to watch if
u're a user looking back at what u did").*

**The climb, in place of the weekly columns on Progress.** The card adds the hours up
week by week since the plan began. A total only rises: a week cut short reads as a
shorter step up, never as a drop, which is how the columns showed every week in progress
(this week's column, half a week old, always the lowest). A gold flag stands where each
milestone was passed (1, 5, 10, 25, 50, 75, 100, 150 h and on, `trends.MILESTONES`; the
first come close together, so a student meets one in their first week), the next one is
a dashed line with its number, and the summit is now. Under it: a flag passed this week
(celebrated once, like the badges), or how many were passed, and the biggest week. The
columns stay on Trends, where the weeks are compared. The line is drawn in a box stretched
to the card's width only, its height in pixels, so flags and words placed at a share of
the width keep their shape on a phone and on a computer (`charts.climb`).

*Rejected:* keeping the columns with this week drawn "so far" (still a comparison the
student loses every Monday); a streak of weeks (Progress has the day streak already); a
goal line to reach (D80: the pace never asks for more; the next flag is shown, not asked
for).

**Pictures on Progress (D99's principle).** Each insight has its own tile: a speedometer
for the pace, an alarm clock for starting on time, a target for focus, the sun and the
moon for when you remember best, a crystal ball for memory against the forecast; a study
group has three people.

**The diary week by week.** Each session begins with a picture of what it was, read from
the words of its title (a past paper or an exam, exercises or a problem sheet, a summary or
notes, reading or a chapter, a lecture or a video, a project or a lab, flashcards; any
other title, a pile of books), in English, French, Italian, Spanish and German words
(`service.WORK_WORDS`); the course's colour dot before its name; effort as ten bars rising
to it; progress as a plant, from a seed (stuck) to a flower (a breakthrough); the rewards
of a timed session as medals. The weeks are folds, newest first, each with its sessions,
its hours and the best plant of the week, the biggest week marked; this week and the last
are open, the older ones folded, which also shortens Progress, a page a semester's diary
made very long.

*Rejected:* emoji for the kinds (D99); a model to read the titles (a picture is not worth
a model's cost); hiding the older weeks behind a separate page (a fold opens in place and
works without a script).

**Disclosed.** The milestones are a choice, not a result. The kind of work is read by
rules from a title the student typed; a title the words miss gets the pile of books, and
a compound word is missed (German "Übungsblatt"). Checked in Chromium at 390 px (light,
dark, Italian) and 1100 px (dark, French); not on a real phone. Whether the climb
motivates more than the columns did is for the pilot to say.

## D101. Flashcards from a course's materials, by the smallest model

*The owner, 2026-10-25, with a screenshot of Flashcards: "we really should invest in
making it easy to make flashcards from courses materials with some cheap but efficient
language model".*

**Chosen.** Flashcards, a course page and each of its weeks offer the course's materials
in one tap: its topics, as its syllabus gave them (D81, D83, D90), and the notes of the
course the student can open, theirs and their groups', with their PDFs' text (D85, D95).
The page lists what will be read; the rules read the notes at once, for free, and with AI
on a button has a model write cards from all of it. The model names, for each card, the
topic it belongs to, and the card goes to that topic's week (D87), so a whole course's
cards land in their weeks without the student filing them; a week's button asks for that
week's topics alone. Nothing is kept before the student ticks the cards.

The cards are written by Claude Haiku 5.5 (`ai.CARDS_MODEL`; `CPS_AI_CARDS_MODEL` names
another), at low effort, with a 90-second timeout: writing cards from material that is
there is reading and rephrasing, and the student checks every card before keeping it.
One call reads at most 150,000 characters and gives at most 60 cards. The cut keeps the
prompt under Haiku 5.5's price step at 100K tokens (prices five times higher past it,
`ai.LONG_PROMPTS`, now counted) even at two characters a token. A whole course costs
$0.0098 to $0.0137 a call at two to four characters a token, against $0.39 to $0.55 with
Opus 5.5 (`python benchmarks/syllabus_cost.py`); the cap counts the worst case, $0.1066,
before calling. The monthly cap and the daily limit of D12 are unchanged.

*Rejected:* one call a note or a week, merged (more calls for the same reading, and the
model cannot weigh the topics against each other); the Batch API at half price (an answer
within the hour is too late for a student waiting on the page); sending the PDFs
themselves (each page billed as an image too, D84's benchmark; their text is already
read); the coach's model, Opus 5.5 (forty times the price for a task a student checks
card by card).

**Disclosed.** No model has been called: every answer in the tests is a fake provider's,
so how good Haiku 5.5's cards are is not known until a key is set (the owner's step, no
key in this repository). Two to four characters a token is an assumption. A classmate's
notes reach the model under the reader's yes alone, as one note already could since D84;
the privacy page and the notes form now say so (AUDIT 81), and whether that should need
the author's yes too is the owner's decision.

## D102. The app opens on the feed

*The owner, 2026-10-28: "as soon as you open [the app it] should have the feed then the
rest"; asked which screen, they chose "the app opens on the feed".*

**Chosen.** A student who has joined the study network (has a handle) and has a plan
opens the app on Community's feed; every other student opens on Today, as before. One
front door, `/p/<plan>/open`, decides (`service.front_door`), and every way in goes
through it: the home page when signed in, signing in by e-mail or passkey, the installed
app (its `start_url`; its `id` stays the plan's address, so an app installed before stays
the same app), the demo's Start, and the logo. Community moves to the first tab, and to
the first place in the top bar, since an app opens on its first tab; Today is the second,
one tap away. Today's address is unchanged, so a link, a reminder or a calendar's link to
a session still opens Today. Without a network the installed app opens on the feed kept
on the device, else on Today's.
The feed's first-visit line now says what the feed is to a member, instead of asking
them to choose a handle (AUDIT 82).

*Rejected:* the feed for everyone (a student without a handle would open on an empty feed
and an invitation to choose one, and a student just through setting up needs Today and
its tour first); moving the feed to Today's address (every link to Today, the tour and the
reminders point there); keeping Today as the first tab while the app opens on the feed (an
app that opens on its second tab reads as a mistake).

**Disclosed.** Checked in Chromium only. A home-screen app added before this change may
keep opening on the address it was added with until it is added again: browsers update an
installed app's manifest on their own schedule, and Safari keeps the address it was added
with. Whether students open the app more often for the feed is for the pilot to say.

## D103. Lighter pages: Progress folded, Settings in pages

*The owner, 2026-10-28, agreeing to package C of the review of the app's weight
(2026-10-23; D97 put it in the pilot's first week): "yes agreed work on that". The
review's C1 and C2; its C3, a pilot switch for extras, is not part of this change (below).*

**Chosen.**

- **Progress** shows the week's ring, the streak, each exam's readiness and the climb (D100)
  on top, and everything else under one **More detail** fold, named by what it holds (Your
  memory · Your insights · Your diary · Badges), in the style of Today's More (D97). The
  climb stays above it: it came after the review, on the owner's word that Progress should
  reward (D100). The fold opens by itself when a link leads into it (`?more=1`, used by
  Today's insight and the weekly review) and after a change to the diary, whose notice and
  entry are inside it. **One "How we measure these"** under the insights explains every
  number (memory strength and each insight), instead of one fold on each card.
- **Settings** is six rows, each its own page with its picture, as a phone's settings: Your
  week (hours, days off, the day, the sessions, exam practice, self-tests, the trip, when
  you are not free), Exams and deadlines (each exam as a row, the ones found in the
  timetable with Plan for it, Add an exam, the deadlines, the timetable and the next
  semester), the account (Your account, or Keep your plan without one), Reminders and the
  app, Language and appearance, AI and your data. **Each exam is changed on its course's
  page** (its date, how well it is known, its weight, its practice, or no longer planned
  for); setting up keeps its one exams screen (D98).
- **A page saves only what it shows** (`forms.week_revision`, `deadlines_revision`,
  `exam_revision`): what it leaves out is not passed to `service.revise_subscription`, so it
  stays as it is, and the exams' list is read again inside the store's compare-and-swap, so
  a change made elsewhere meanwhile is kept. Saving a page unchanged changes nothing but
  the defaults it shows (no trip, any time of day), which the plan already used.
- Every link and redirect to a part of the old page points to its page now; a bookmark to
  one of the old anchors (`…/settings#ai`) lands on the list, and ui.js takes it on to the
  page that holds it (each row names its old anchors). The weekly review's link pointed to
  an anchor Progress did not have (AUDIT 83).
- Five new pictures for the rows (a week, a key, a bell, a palette, a shield); Exams and
  deadlines takes the exam paper (D100).

*Rejected:* posting every setting from every page as hidden fields (a change made in
another tab meanwhile would be overwritten); keeping each exam's whole row on Exams and
deadlines as well as on its course's page (two places to change one thing; the list links
to the course instead); folding the climb with the rest (the review predates it, and it is
the part of Progress meant to reward); a page of its own for each part of Progress (more
pages to learn; one fold keeps them one tap away, and works without scripts).

**Measured** with `benchmarks/screen_load.mjs` in Chromium at 390 × 844, on this change and
on the commit before it (986cd07), for @alex eight weeks in: Progress 9.1 phone screens
and 1,241 words before, 1.7 and 139 after, the fold closed (the review's target: 3 or fewer);
Settings 8.9 screens with 104 things to tap or fill and 47 fields before, 1 screen with 18
things to tap and none to fill after (target: 2 or fewer); of its pages, the longest is Your
week, 2.6 screens and 39 things to tap; a course's page grows from 3.4 to 4 screens, with
its exam. For a new student, Progress from 8.2 screens to 2, Settings from 9.2 to 1. The
taps from the home page to Today are the same, 7.

**Not done: the pilot switch (C3).** The review proposed a server setting that turns some
extras off without deleting them, so that the pilot tests the core, and asked which: the
AI coach, cards from notes, the program import, the weekly note, badges, Trends. That
choice is the owner's and has not been made; nothing is switched off.

**Disclosed.** Checked in Chromium only. Without scripts, an old bookmark to a part of
Settings opens the list, not the part. Renaming a course is no longer offered on the exam's
form (Settings had the name as a field): a course drawn by hand is renamed on the calendar,
one from a timetable keeps the timetable's name. Whether students find a setting faster
across six pages than on one long one is for the pilot (D96's counts) to say.

## D104. A class's link that brings the program

*The owner, 2026-11-02: "build the class invite link that brings the program", after
the review of what the app still needs proposed recruiting whole classes rather than
students one by one, with one link per class that brings the class's program.*

**Chosen.**

- **One link per plan, for the whole class.** On Courses, a student whose courses have
  topics makes "Your class's link" (`/c/<code>`) and shares it in the class's chat.
  Whoever opens it sees the courses and, for each, its number of topics and the first
  three, and whether its assessment and credits come with it.
- **Taken with one's own plan, in one tap.** The link's page offers "Take it with my
  plan" to a device that has opened a plan before (as a group's link does, D40); on
  another device the link is pasted on Courses. The plan's page then shows each course
  of the link beside the plan's own, matched by the words their names share, as a
  semester's program is (D90: "Algebra 3" and "ALGEBRA 3 - CM"); a course not in the
  plan is shown as such and cannot be taken. A course with no topics of its own is
  ticked; one that has some is not, and says it would replace them. The topics are
  placed on the taker's own weeks of lectures, with what the course page said
  (assessment, credits, hours) when the link has it; the taker's own shared list for
  that course is withdrawn, since the topics are the class's now.
- **Read live, counted once.** The link holds no copy: it reads its plan when opened,
  so topics added later reach whoever opens it next. A plan's first take counts once
  ("Taken by 3 plans so far"). A new link replaces it and stopping it ends it; what was
  taken stays taken. The link goes with its plan (`_FORGET`) and is in the plan's copy
  of its data, without its code, which is the link itself.
- **Meeting the class.** A taker without a handle is offered the profile's form filled
  in with the link's university and programme, so the class find each other as
  classmates (D39).
- **What it shows.** The courses, their topics, and the university and programme of
  the maker's profile; never the maker's handle, plan or sessions. Making the link is
  the yes to this, and the card says so before it is made.

*Rejected:* a study group for the class (a group is eight at most, D28, for a shared
goal among friends; a class is 30 to 200); a copy of the topics frozen when the link is
made (a correction or a week added later would never reach the class); taking every
matched course without asking (a student's own topics are theirs to keep); adding the
link's courses that are not in the plan (a course is planned for from its exam, which
only the student knows); showing who made the link (the class needs the program, not a
name; the network is where people choose to be seen).

**Disclosed.** Courses are matched by the words of their names, as a program's are: two
courses whose names share less than half their words are not matched, and a course
named alike at another university would be. Whoever has the link sees the courses and
their topics, as with any link shared in a chat. Checked in Chromium only, at phone and
desktop widths. Whether whole classes join this way is for the pilot to say.

## D105. After an exam, the forecast beside how it went

*The owner, 2026-11-02: "build the exam card", after the review of what the app still
needs proposed closing the loop after exams: the app asked how each exam went (D56) and
kept the recall it had predicted beside the answer, but only the owner's measures read
it back.*

**Chosen.**

- **The answer, beside its forecast, where the student looks.** Once a student says how
  an exam went, Today shows it for a day (`OUTCOME_HOURS`), next after the question
  itself in Today's one message (D97): "Algebra 3: Not passed (12/30). The plan forecast
  N % of its topics recalled on exam day." It leads to Progress, where "How your exams
  went" lists every exam answered about, under the exams to come; the course's page
  says it under the exam's date. "Rather not say" shows nothing.
- **The forecast as it stood.** Each row shows the recall the model predicted for the
  exam when the answer came (`recall_predicted`, kept since D56), rounded to 5 % as
  every forecast is (D24), with a bar of that length; and the result as the student
  chose it among the five answers, with their mark as they wrote it.
- **Read down the list.** Exams are listed highest forecast first, so a forecast that
  holds shows as results that go down the list too. With two exams or more, a line
  counts the pairs: "Compared two by two: in 5 of 8 pairs, the higher forecast went
  with the better result." Two exams are compared only when their results differ and
  the forecasts shown differ; "Did not sit it" and an exam with no forecast are never
  compared.
- **What the forecast is, every time.** Under the list: the forecast is how much of a
  course's topics an average memory would recall on exam day, from the sessions
  reported; a result also depends on the exam, and a few exams make a hint, not a
  verdict.
- **A course taken again is asked about again** (AUDIT item 84). An answer is kept under
  the course and the exam's moment; an answer kept before, under the course's name
  alone, answers the exams of that course before it was given, never a later one. The
  first answer stays: a resit lists both.
- **Marks in the language's scale.** The examples under the question's mark field
  follow the language's usual scale: out of 20 in French ("14/20, 16,5/20"), out of 30
  in Italian ("27/30, 30 e lode"); English keeps all three kinds. The mark is still kept
  as written, whatever its scale.

*Rejected:* turning the forecast into an expected grade (no scale maps recall to marks,
and marks have no common scale, D56); a score of how right the forecast was, such as a
correlation (with three to six exams a semester it would swing with one exam; counting
the pairs that agree says the same in words a student can check down the list);
comparing a student with others (the measures stay the owner's, with consent, D56); the
card on Today until it is dismissed (a day is enough to see it; Progress keeps it).

**Disclosed.** The forecast is the memory model's with average weights and a guessed
starting state (D24), not a measurement; its result is set beside a pass, not a mark. The
mark's examples follow the language, not the country: a student in Switzerland, marked 1
to 6, reads the French examples out of 20. The pages were checked in Chromium only, at
phone and desktop widths, light and dark, with a plan whose clock stood after its exams:
no demo student has an exam behind them, so the demo shows nothing of it until one does.

## D106. The full check's fixes

*The owner, 2026-11-03: "build all 14, merge when green", after a check of the whole app
(every page in Chromium at phone and desktop size, light, dark and without scripts; a
new student's first minutes with `benchmarks/screen_load.mjs`; each page's server time;
the security headers, cookies and limits) ranked fourteen fixes.*

**Chosen.**

1. **A whole lecture signs up together** (AUDIT 85). New accounts and new plans per
   network address per hour go from 40 to 200: a lecture hall on one Wi-Fi shares one
   address, and Y1 is fifty. Sign-ins stay at 120, each account locking after ten wrong
   passwords (D94).
2. **The home page fits a phone** (AUDIT 86). The glow behind the sign-up spilled 30 %
   past each side; a phone widened the page to fit it and zoomed everything out. It now
   reaches the screen's edge and no further, and the home page clips sideways overflow
   on its root too.
3. **The first Today is the plan.** The question about counting what is used (D96) is
   asked from the day after the plan was made, not on the first screen a new student
   sees.
4. **44px to aim at.** On a touch screen every button, pill, tick and fold answers over at
   least 44px of height (Apple's figure) through an invisible band, and links that stand
   alone through padding a negative margin takes back, so nothing moves; rows of
   controls closer than 44px get more room between them. Desktops with a mouse are
   unchanged.
5. **Text at 4.5:1.** The base blue is `#006ae0` (white on it 5.1:1, as text on the page
   4.6:1, where `#007aff` gave 4.0), grey text is 75 % of its ink (4.8:1 on the page,
   where Apple's 60 % gave 3.3), and the text that used the faintest grey (the setup
   steps, the footer, a hint) uses grey; white text on red (a destructive button, the
   calendar's "now", a count) sits on `#d92d20`, 4.8:1, where the system red gave 3.6.
   In dark mode a button now keeps 4.8:1 with
   white text, its pressed colour 4.5, where D78 kept 3.3 after Apple's dark blue: the
   owner was asked to choose and asked for all fourteen, so the readable one.
6. **The timetable is expanded once.** `calendar_io.expand_events` keeps what it
   expanded (128 timetables and windows), keyed by the timetable's text: a course's page
   expanded it twice, a Settings page three times, Courses once per course. The events
   are frozen and each caller gets its own list.
7. **`/health` reads the data** (AUDIT 88): one read of the database, 503 when it
   fails, so Docker's check and an uptime monitor notice a missing or damaged store.
8. **A first session on the first day.** On the day the plan is made, when no session
   of it is left that day, Today's one message (D97) offers 25 minutes of focus on the
   course of the first session ahead, with "Not now"; it comes after an exam's question
   and answer and before everything else.
9. **Files named under a version, kept a year.** Every page names the app's files as
   `/static/v/<version>/…`, the version a digest of the files themselves, and those are
   served `immutable` for a year; the scripts' imports and the stylesheet's fonts are
   relative, so they follow. A page kept offline that names an older version gets
   today's file, asked about again; the plain names keep AUDIT 67's `no-cache`. The
   service worker keeps the versioned names and carries the version, so a release
   replaces the copies of the last.
10. **Unique IDs, one main heading, no level skipped** (AUDIT 87): the weekly review's
    card is `review-card` (the section around it on Progress is `review`, AUDIT 83), the
    quick-add sheet's course list is its own; Agenda and Card review have a main
    heading for screen readers, and Science, Community and Semester no longer skip from
    h1 to h3.
11. **12px as the smallest text**, from 9.6px for the tab bar's labels and 10.9 to 11.8px
    for badges, the calendar's times and labels. The tab bar is the one exception:
    11px on phones narrower than 376px (401px in French, for "Communauté"), 10px under
    341px, where every label still fits (AUDIT 69). Text inside a drawing scales with it.
12. **Progress's fold sent when opened.** Closed, "More detail" is a link to the page
    with it open (`?more=1`, as links into it always were), and what it holds is neither
    made nor sent.
13. **Community shows ten posts, then "Show more"**, ten more a tap, up to sixty, a link
    that works without scripts and lands on the first post it adds.
14. **The weight measured** (`benchmarks/page_weight.py`): a first visit to Today, raw and
    with gzip, and how many of the next page's files are asked about again. It decides
    that the stylesheet needs no splitting: compressed, it is less than the fonts.

*Rejected:* a larger button on touch screens instead of an invisible band (rows of small
buttons would double in height); 12px for the tab bar on every phone (French cuts
"Communauté"; a label on two lines breaks the bar); a version as a query string (`?v=`):
the scripts' relative imports and the stylesheet's fonts would lose it; the first day's
session scheduled into the plan (it would be a session the student did not choose to
plan; a timer started from Today is theirs); hiding the tip on the first day for good
("Not now" brings it back the same day).

**Disclosed.** Checked in Chromium only, at 320 to 1280px, with touch emulated; not on a
real phone, nor in Safari or Firefox, nor with a screen reader. Tap areas are measured by
asking the page what lies 21px above and below each control's centre: on 17 pages, 47
controls still answer over less, where controls sit closer than 44px (a card's edge, a
menu over a post). The dark mode's buttons are darker than Apple's. Server times were
measured on one machine and vary from run to run; only that the timetable is expanded
once is tested.

**Measured** (`python benchmarks/page_weight.py`): a first visit to Today is 12 answers,
425 KB, 181 KB with gzip, of which the two fonts are 95 KB that do not compress; the
stylesheet is 42 KB with gzip. Progress next, with the fold closed: 23 KB of page, its 8
files already kept and none asked about again.


## D107. A first run after Strava's

*The owner, 2026-11-03: "we should have an intro for the first time an user uses the app,
like we already do, but since we are inspired by strava let's translate strava's first
login intro into our own app". A deck of the proposal, ten mock-up screens, came first;
then "yes go with your suggestions, build it and merge when green".*

What Strava's first run does, from published teardowns (screensdesign.com, UXCam's,
updated April 2026, Mobbin's captures; not from the app itself): a few screens of the
product before the account; the account and a check of the address; "Tell us who you
are" (name, birthday, gender); permissions and a subscription offer; then straight to a
first recorded activity, the feed, clubs and challenges left for later. A step to follow
athletes, or one for privacy, could not be confirmed there, so none is claimed.

**Chosen.** A new plan, made on the home page, has a first run (`service.first_run`);
each step after the account can be skipped:

1. **Three welcome cards on a phone**, before the account (Strava's product screens): the
   plan around one's life, every week back before it fades, the class. The browser snaps
   them as they are swiped; no script. A computer keeps the pitch, and so does the demo,
   whose pitch is its button.
2. **Who's studying?** (Strava's "Tell us who you are"): the network's profile, handle,
   university, year, at least 15, asked here instead of on the first visit to Community.
3. **What do you study?** (Strava's sports): setting up's exams page, under this title; the
   timetable already knows the courses, the student checks the dates and can skip one.
4. **Study with your class**, the step Strava does not have: its feed is full from day
   one, ours (D102) is empty for a student alone. A class link opened before the plan
   existed (D104) is carried through the account and offered here, its topics taken in
   one tap; the classmates the profile finds (D39), five, can be followed.
5. **Who sees your sessions?**: the three choices posts already have (only me,
   followers, everyone), asked once, followers suggested; the diary's page starts from
   it, and each session can still say otherwise.
6. **Today with one session**: the first day's 25 minutes (D106) come first when nothing
   else is planned that day, and Spark's one line ("Your plan is ready. One session today
   is enough") stands in for the tour, which Settings can still show.
7. **First session done!** (Strava's saved activity): the diary's page after the first
   session opens with its summary, the minutes, day 1 of the streak, the course.
8. **Same time tomorrow?**: reminders (D38) are asked after the first session, not in
   setting up (a critique of Strava's flow is that it asks for notifications before the
   home screen), with the plan's next session and the calendar's link; until it is
   answered, Today asks once a session is done. Turning them on, or "Not now", ends the
   first run.

A new semester (D35), and a plan made before D107, go as they went: setting up's three
steps, the week with its plan, the tour. Each step is logged ("first run") for the pilot's
measures (D15).

**Of the five choices in the deck**, the owner took the two marked as suggested (followers
by default, reminders after the first session); for the other three the build takes the
deck's: the welcome cards, the profile in the first run, the class step for everyone
(the class's own card only with its link).

**Changed from the deck.** A handle instead of a first name: the network already shows
handles, and a name would be one more piece of personal data the app has no use for. The
courses are setting up's form under the deck's title, not chips: it already reads the
exams and leaves a course out, and is tested. The summary keeps the diary's two questions
(how hard, how far) instead of the deck's recall chips. The week with its plan is no
longer a step of a first run; it is a tab. The install card waits until the first run is
over, since the question about reminders says how to put the app on an iPhone's home
screen.

**Found on the way** (AUDIT 90): the first day's short session was offered again after it
was timed and logged; it now stops once a session is logged that day.

**Not chosen.** A birthday and a gender (the app has no use for them); a subscription
offer (nothing is sold); uploading contacts (classmates come from the class link and the
university); leaderboards (badges reward habits, never hours); asking for notifications
while setting up.

**Measured** (`node benchmarks/screen_load.mjs`, Chromium at 390 × 844, every default
accepted): from the home page to Today, 10 taps, 3 of them for the account (7 before:
"Get started", the class and who sees the sessions add one each, who is studying is one
"Skip", and the week's screen is gone); to a first session done and saved, 16.

**Disclosed.** Checked in Chromium only, at phone size with touch emulated and at 1280px;
not on a real phone, nor with a screen reader. Strava's flow is described from teardowns,
not tried. Whether the first run brings more students back on day 7 is for the pilot to
say, with the measures the app already counts (D15).

## D108. Studying now, and a session's reactions

*The owner, 2026-11-03, after asking about chats, seeing who is studying, reactions and
comments to make the app worth opening for students it cannot oblige: "yes build studying
now and reactions, merge when green". Chats were advised against for the pilot (the owner
would moderate private messages between students, and classes already have their group
chats); comments already exist.*

**Chosen.**

1. **Studying now.** While a student's focus timer runs, the people who follow them (an
   accepted follow) see it at the top of Community's feed: the handle, the course, for
   how long, and **Join**, which starts the viewer's own 25 minutes on their course of
   the same name (else their first). The focus page, while its timer runs, says who else
   is studying. It is **off by default**: the yes is on the profile page and, for a new
   student, beside "Who sees your sessions?" in the first run (D107). It is never shown
   to anyone else, nor to anyone blocked either way. It follows the timer: shown for the
   session's goal and ten minutes more (two hours without a goal), longer while the
   page's heartbeat says it goes on, never past four hours, and gone when the timer
   stops. A no, or leaving the network, takes it away at once. One row per student
   (`presence`: the course, since when, until when), in the plan's copy of its data and
   in the privacy notice. A still green dot says "now": nothing pulses (D93).
2. **A session's reactions.** Kudos become one of four: 👏 Kudos, 🔥 On fire, 💪 Keep
   going, 🧠 Big brain. One per person per post; the same again takes it back, another
   replaces it. The author sees what came and does not react to their own. Kudos given
   before D108 are 👏. Notes keep their "Helpful" mark and explanations their "I got
   it": the notes library ranks by them (D26).
3. **The demo** shows both: two of each student's classmates are studying as the student
   arrives (said yes, timer running), and their reactions vary.

**Found on the way** (AUDIT 91): a form sent in the background lost the value of the button
that sent it; and the demo's classmates could give kudos to their own posts.

**Not chosen.** Chats (above). Notifications when someone reacts or starts studying: the
reminders (D38) are about the student's own sessions, and one more reason for the phone
to buzz is not what makes study stick. Showing who is studying to everyone at a
university: a follow is the consent. Counting who joined whom: Join starts an ordinary
session.

**Disclosed.** Checked in Chromium only, at phone size with touch emulated and at 1280px,
not on a real phone nor with a screen reader; the reactions' pictures are the device's
emoji. That studying alongside others helps is not shown here: whether Join is used, and
whether it brings more sessions, is for the pilot (D15, D96).

## D109. How the code works, and the science page drawn as it scrolls

*The owner, 2026-11-04, sharing the project with fellow students of AI: "can we make just
like we made 'how the science behind it works' a page that as you scroll is animated that
shows how the code works? how the heuristic, the score, the A* happen? and can you also
animate the how the science behind it works? that way we can also put the animations in
the pitch".*

**Chosen.**

1. **A page, `/how` (and `/p/<plan>/how`), that runs the research planner on demo.py's
   worked example as it is drawn**: two topics (Analysis, S = 2 and D = 7; Algebra, S = 4
   and D = 5), an exam in 21 days, a student's five weekdays with one 1.5-hour block an
   evening. Nine scenes, each a few sentences beside a figure, each naming its module:
   the week as one integer, a bit per half hour (`timegrid`); a topic as two numbers and
   what tonight's review does to it, recalled or forgotten (`memory`, FSRS-4.5, the
   planner's model); the score, blocks used plus reviews still owed plus a penalty per
   topic not ready; value iteration's table of the cost to reach the target and why it
   is a lower bound (`ssp`); tonight's AND/OR choices with each future's expected cost,
   the lowest circled; the nodes AO* opens with each of the four guesses; the exhaustive
   check (3,906 states, the same optimum, the guess never above the true cost); the
   receding horizon; and the rules the app actually runs, with the sentence the science
   page already says about why. The solve takes about a second and a half, once per
   process (`service._code_solved`); the words are formatted per request, in the reader's
   language (`service.code_view`).
2. **Its sentences claim only what the numbers say, and a test holds them to it**
   (`tests/test_how.py`). The example's optimum is to leave the whole week free: five
   evenings cannot bring either topic to a stability of 21 days even if every one went
   to it (11.7 and 17.3), so the penalty is paid either way, and a review at 96 % recall
   saves less than the block it costs. The page says so, rather than showing a busier
   example: a longer window does spend blocks, but its exhaustive check grows several
   times over with each evening added, too slow to run as a page is drawn. If the example changes so that a sentence no longer
   holds, the test fails.
3. **Figures that draw themselves as the page scrolls**, on this page and the science
   page: each figure is a view timeline (`.scroll-fig`), its parts come in one after the
   other (`.st1` to `.st5`), a curve or an edge is drawn (`.st-draw`, its length set to
   1), a bar grows, a mark appears. CSS only, and only where the browser ties animations
   to scrolling and motion is wanted: elsewhere, with reduced motion, or with the plan's
   Motion: Reduced, every figure is simply complete. Scrolling back runs it backwards;
   nothing loops (D93). The science page gains a chart: a topic tested each time it falls
   to 90 %, three times in 60 days at longer and longer gaps, against the same topic left
   alone (59 % after 60 days), from FSRS-6 as the app runs it.
4. **For the pitch**, the scenes are recorded as short clips by scrolling the page in a
   headless browser; the clips are not in the repository.

**Found on the way** (AUDIT 92): the science page's chart labels were 8.4px on a phone.

**Not chosen.** An animation library or a script: the page must work without its scripts,
and CSS scroll timelines need none. Animating the search live, node by node: the numbers
would be the same, and a page that computes while it is read costs a slow device (D93).
A bigger example: above.

**Disclosed.** Scroll-driven animations need Chrome or Edge 115+ or Safari 26; elsewhere
the figures are still. Checked in Chromium only, at phone size and 1280px. The example is
small on purpose; the planner's real cost and gain are those of
`benchmarks/rule_vs_planner.py` (AUDIT 36), and the page says the app runs the rules.

## D110. The code page in the app's own look

*The owner, 2026-11-04, of the code page (D109) and its clips: "try to make it more on the
theme and style of the app so it's engaging to watch but not too childish".*

**Chosen.**

1. **The app's sky and glass.** The two pages anyone can read without a plan, the code
   and the science, wear a plan's sky at dusk (the hour the worked example plans for),
   with the first sprout of the garden; inside a plan both keep the plan's own sky.
   Their cards are the app's glass, with nothing new.
2. **What is large is large, as on Progress.** Each scene of the code page has one big
   number in Bricolage, set beside what it counts: 240 bits, 96 % recall tonight, a
   score of 13.22, 51 sweeps, 5 futures, 114 nodes, 0 states where the guess
   overshoots, 5 days in view. All come from `service.code_view`.
3. **The app's own colours, each for what it means there.** The two topics are the
   first two course colours (as a student's first two courses get them), on the curves,
   in the tree, in the value table; the exam is red, the only red on the page (red is
   for exams and today); the search's choices are the accent of the moment; a review
   recalled is the app's green check, one forgotten a grey cross.
4. **The figures in the app's manner.** The week is drawn as the Calendar draws it, a
   column a day, sleep and classes as blocks and the study blocks in the accent, with
   each day's bits beside it. The score is a receipt: the plan the search chose, every
   evening left free, term by term (0 + 3.22 + 10 = 13.22, its total the exhaustive
   optimum). The guesses are the app's meters, what was checked its tiles with a ring.
   The page opens on tonight: the two courses, the exam, the question.
5. **Where you are on the page.** A row of the nine steps under the title, each a
   link, and a hairline of the accent under the top bar that fills as the page
   scrolls, only where the browser ties animations to scrolling.

**Not chosen.** Spark explaining the page, confetti, bouncing: the audience is students of
AI, and the owner asked for engaging, not childish. Numbers that count up (motion.js):
they run on time, not on scrolling, so a recorded clip would speed them up.

**Disclosed.** The sky of the public pages is fixed at dusk; it does not follow the
reader's sun, as a plan's does (D76). Checked in Chromium only, light and dark, at phone
size and 1280px.

**Later (D120).** The owner asked for the glass to go from the pages that explain: they are now
on the app's plain grey, without the sky, the public ones and a plan's alike.

## D111. The code page in three dimensions

*The owner, 2026-11-04, of the restyled code page (D110): "nice make it 3d now".*

**Chosen.** CSS 3D only, where the third dimension says something:

1. **The week as layers.** The calendar of scene 1 is three layers, as the code builds
   it: the sleep mask, the classes mask, then the study blocks cut from what is left.
   As the figure scrolls in they float apart, tilted, each on a faint sheet with its
   name, and fall into one calendar by the middle of the screen. Flat, they are simply
   the calendar.
2. **The value table as a landscape.** Above the table, a tower for each of its 25
   cells, as tall as the value (in twentieths of the largest), the costliest at the
   back, the two topics' towers ringed in their course colours. The towers rise, back
   rows first, while the plane turns. The table under it still says every number.
3. **Depth for the rest.** Every figure of the code page and the science page rises
   from the page tilted back and comes upright by the middle of the screen; the four
   tiles of what was checked turn over one by one.

**Not chosen.** WebGL or a 3D library: a new dependency and a script, where the page works
without its scripts and CSS draws boxes in 3D well enough. A tower that fades in: opacity
below 1 flattens what is drawn in 3D (`tests/test_how.py` keeps the keyframes solid).

**Disclosed.** Where the browser does not tie animations to scrolling, or motion is
reduced, the layers are one calendar, the landscape stands still and the figures are flat.
Checked in Chromium only, at phone size and 1280px; what a tilting glass card costs a slow
device was not measured (D93).

## D112. The engine as it runs, on solid panels

*The owner, 2026-11-04, of the 3D code page (D111): "make it like the theme but not exactly
equal, the liquid glass makes it hard to follow on such technical pages, and please make the
page animated as you scroll, the 3d too, like as you scroll u see the path of A*, you see how
things are computed, you see the engine".*

**Chosen.**

1. **Solid panels on the technical pages.** The code page and the science page keep the
   app's sky, type, course colours and red for exams, but their cards are solid surfaces
   with a hairline and a soft shadow, not glass (AUDIT 94). The rest of the app keeps D73.
2. **Four scenes that run as they are scrolled through.** A scene's words come first; then
   a tall track whose stage stays in view while the track is scrolled, the figure beside
   (on a phone, above) the step it is at. Each step is one sentence, one at a time:
   - *The week* (`timegrid.py`): 240 bits, every one 0; sleep sets its bits (one OR with
     its mask), then classes theirs (another OR), each layer apart in depth; what is still
     0 is cut into study blocks, and the three layers fall into one calendar.
   - *Value iteration* (`ssp.py`): the landscape's 25 towers grow through the table's
     sweeps, at sweeps 0, 1, 2, 3, 4, 6, 10 and the last (51): every cell 0, then 1
     everywhere (one review), then the costs spreading back from the target, the shakiest,
     hardest topics highest; a readout says the sweep and the largest change in the whole
     table then (1, then 0.88 at the fourth, 9e-10 at the last).
   - *The search* (`plan.py`, a new scene): AO* drawn from its own run. `solve_ao_star`
     takes an optional trace (each expansion's state, the root's value after it, and the
     marked solution graph then) and `ssp.solve` the table after each sweep; the search and
     the solve are the same with or without (`tests/test_how.py`). On a disc, tonight in
     the centre and a ring for each evening, the 114 nodes the planner's run opened (and
     the states its best plans reached) sit under the node that first produced them, in
     the colour of the choice that led there. As the scene scrolls, nodes appear when they
     are produced and fill when they are opened, the best plan of the moment is drawn
     thick, and below it the root's estimate climbs to the optimum, 13.22, with the
     planner's guess (from 4, done at 114) and with none (from 0, done at 184). The steps
     of the scroll are cut over the longer run, so the guided search ends about 62 % of
     the way through, and the last step says what no guess costs. The disc lies tilted at
     first and comes upright as the search ends.
   - *Replanning* (`rolling.py`): the 21 days to the exam and the window of 5 planned
     exactly, moving on a day at a time, 17 plans, the days done behind it.
3. **Every number from the code.** The bits, the sweeps' heights and changes, the trace's
   nodes, steps, best plans and root values are computed by `service.code_view`, and the
   tests hold the sentences to them: the estimate at the root never falls and never passes
   the optimum; the last best plan leaves every evening free; the first sweep puts 1 in
   every cell short of the target.

**Not chosen.** A script that drives the scenes: the page works without its scripts and
CSS ties animations to scrolling where the browser can. Every state AO* produced on the
disc: about 180 drawn already make a dense ring on a phone; the states never opened and
never on a best plan are left out. A counter that ticks up by itself: a number in the CSS
would be one the code does not compute; the readouts are the code's numbers, one per step.

**Disclosed.** Where the browser does not tie animations to scrolling, or motion is off,
each scene is complete (the calendar flat, the settled table, the whole search with its
last best plan, the first window) and its steps are a numbered list. The replanning strip's
CSS holds 21 days and a window of 5 (the tests check the page's numbers match). Checked in
Chromium only, at phone size (iPhone 13) and 1280px, light and dark; not on a real phone,
nor what the tall tracks cost a slow device.

## D113. The science page in motion

*The owner, 2026-11-04, of the science page: "this page needs to be updated with the new 3d
animated science behind it, and i need to have access in the same way via the settings to the
page 'how the code works'".*

**Chosen.**

1. **Three scenes that run as they are scrolled through**, on the code page's stage (D112):
   the figure stays in view, the step beside it (below it, in the science page's narrower
   column), every number computed from FSRS-6, the model the app runs.
   - *Memory fades, at its own pace.* The days pass under the chart: a cursor moves from
     today to day 60, the three topics' curves drawn up to it, and three columns beside it,
     one per topic, drain at their topics' pace (eight stops, in twentieths of full recall).
     A readout gives each topic's recall on the day it names, whole days: on day 2 the
     shaky topic is at 90 %, on day 7 the week-long one, while the solid one is at 97 %; on
     day 60, 59, 71 and 85 %.
   - *Why the wait matters, as a landscape.* 25 towers in 3D: topics that held 3, 7, 15, 30
     and 60 days (back to front), each tested when its recall had fallen to 100, 95, 90, 80
     or 70 % (left to right), as tall as the times longer a successful recall makes it hold.
     They rise a column at a time. A readout follows the topic that held a week: at once, 7
     days still; at 95 %, 15 (about twice); at 90 %, where the app asks for a self-test, 23;
     at 70 %, 60, with 30 % of such recalls failing. Along each row the gain grows; down
     each column it shrinks: a solid topic gains less from the same wait.
   - *Kept up, or left alone.* The days pass under the chart again: the tested topic and the
     same topic alone drawn up to the day, each self-test appearing on its day (2, 10, 35),
     a readout of the tested topic's recall and how long it holds against the topic alone;
     it ends holding 74 days, alone at 59 %.
2. **How the code works under You**, the row after the science page's, with a picture of
   its own (a search tree, the best plan drawn thick).
3. **The last readout switches on** when its step comes, here and on the code page, rather
   than fading in over the step.

**Not chosen.** Topics of 1 and 2 days in the landscape: FSRS-6 treats a review within the same
day apart (its short-term stability), which such a topic reaches at 95 % and 90 %, and the
landscape would show a step that is the model's rule, not the spacing effect. The spacing line
chart of D89 for one topic: the landscape shows the same curve for five topics, and the rows
under it keep that topic's numbers.

**Disclosed.** Where the browser does not tie animations to scrolling, or motion is off, each
scene is complete (the whole chart, the columns and readout at day 60, the settled landscape)
and its steps are a list. Checked in Chromium only, at phone size and 1280px. A page error that
clicking any row under You raises in headless Chromium ("Transition was aborted", a page
transition skipped) was there before this change and is not fixed here.

## D114. The technical pages in plain words, asked by the student

*The owner, 2026-11-04, of the code and science pages: "it needs to be explained also with a
more accessible language alongside the technical one, with some student role play similar and
metaphors to understand, maybe also the animations could help with that". Of the three
proposals put to him, the second (a plain layer over the technical one, on both pages). The
student was first a drawing of the owner, at his wish; seen, he chose instead "the avatar that
the student creates" (D115).*

**Chosen.**

1. **A conversation opens each part.** The student asks what a student would ("How does the app
   even see my week?"), Spark answers with a picture from everyday life, and one line, *Where
   the picture stops*, says where the picture is no longer true. On the code page the
   technical text follows under *Under the hood*, unchanged. The code page's pictures are all
   of a trip, as its opening one is (a navigation app for your memory): light switches for the
   week, a phone's battery for a topic, a golf score for the plan's score, ripples from a stone
   at the goal for value iteration, a loaded coin for each review, a walk through a new city
   for AO*, the distance as the crow flies for the guess, doing a sum the long way for the
   exhaustive check, headlights for replanning, a cook's quick recipe against a slow one for
   the rules. The science page's: three leaking glasses for forgetting, the gym for the
   spacing effect, watering a plant for self-tests, riding a bike for testing against
   rereading, a to-do list for the rules. Every number an answer says is the page's own
   (184 corners with no guess, 114 with the best one; after 51 sweeps the water is still),
   checked by a test.
2. **Each step of a scene run while scrolled through says it plainly first**, then exactly,
   smaller, under it ("Sleep flips its switches on." over "Sleep sets its bits, from 23:00 to
   07:00: one OR with its mask.").
3. **The pictures are drawn into the figures**: Day 1 as 48 switches that flip on with sleep,
   then with classes; a battery on each node of tonight's review, its size the topic's
   stability (full when recalled, small when forgotten); the golf card's words beside the
   score's terms; three ripples spreading from the goal across the value landscape's floor
   while it fills; each outcome a coin that flips as it comes in; the crow's line against a
   winding road over the guesses' bars; a car on the window of replanning, its beam the days
   planned exactly; too light, just right, too heavy on the spacing landscape's floor, each
   with its column; a drop of water at each self-test. Under reduced motion each is simply
   there, complete.
4. **The student is the reader**: their own avatar (D115), named "You" in the bubble; a
   silhouette on the public pages and before they make one. Hidden from screen readers, the
   bubble naming who speaks.

**Not chosen.** A separate page in plain words: it would have doubled the pages and parted the
picture from the figure it explains. A switch between plain and technical: it hides one
reader's text from the other, and a page that works without its scripts cannot remember the
choice. Spark moving while it answers: its motion is for the places it brings a tip (D63),
not a page being read (D93). A fixed character (first a drawing of the owner): the owner preferred
the reader's own avatar (D115); the drawing and the photographs it was made from are not in the
repository.

**Disclosed.** The pictures are the owner's to review, as the tips' wording is (D62); the
Italian was not written by a native speaker (D34). Each picture is a likeness, and the line
under it says where it fails: a switch cannot tell a tired hour from a fresh one, memory does
not show its charge, the penalty's size is a choice in the code, a session left unreported
counts as done. Checked in Chromium only, at phone size and 1280px, with motion and without.

**Later (D116).** The owner found the pictures still hard to follow; the conversations, the
sixteen pictures and the plain captions left the code and science pages for a page of their own,
How it works, told in one picture.

## D115. The student's own avatar

*The owner, 2026-11-04, of the student drawn after him in the chats of D114: "i don't like the
[character] let it be the avatar that the student creates".*

**Chosen.**

1. **An avatar maker under You** (`/p/<plan>/avatar`, a card at the top of You): six skin
   tones, seven hair styles (short, swept, long, curly, a bun, shaved, a headscarf), eight
   colours for the hair or the headscarf, a moustache or a beard, round or square glasses, and
   a top in one of the seven course colours. Drawn in Spark's manner, soft shapes and no
   outlines (`_avatar.html`).
2. **The preview follows each choice with no script.** It draws every part at once, and CSS
   shows the ones whose radio is checked, in the colours checked (`.av-maker:has(...)`); Save
   keeps it. Where `:has` is missing, the preview shows the avatar as saved, and changes after
   Save. Every colour is a class (`skin-*`, `col-*`, `top-*`), so there is no style attribute;
   a test keeps the preview's colours the same as the avatar's.
3. **Kept as the names chosen** in the plan's options (`service.AVATAR_PARTS`): nothing is
   uploaded. A name this version does not draw falls back to where the maker starts.
4. **It asks the questions on the science and code pages** (D114), named "You"; a plain
   silhouette before it is made, and on the public pages.

**Not chosen.** A photo: a drawing keeps the pages light and says nothing a student did not
choose. Generating an avatar from a photo: a model and an upload for a picture 48 pixels wide.
More parts (eyes, noses, ages, body shapes): seven groups already cover hair, skin, face and
dress, and each part costs a drawing and two translations. The avatar in Community instead of
the initial on a colour: other students would see it, which this change did not ask for; it is
shown on the student's own pages only.

**Disclosed.** Six skin tones and seven styles are a choice, not every person; the headscarf
takes the hair's colour. Checked in Chromium only, at phone size and 1280px, light and dark,
with the preview and, without scripts, by saving.

**Later (D116).** The avatar is now the student in How it works; the code and science pages no
longer carry a conversation.


## D116. How it works: a garden, in one story

*The owner, 2026-11-05, of D114's plain words: "even i struggle to understand the explanation,
it needs to be understood by 1st years and by non-experts in the domain, and that is what the
animations should help with too, propose different animation and explanation plans so we can
choose together". Four ways were put to him on a page with working mock-ups (one story, a game,
three ideas, a comic), with one picture for everything (a garden, a phone battery, a real
example) and how the pages fit (two pages, a switch, layers as before). His choice: "A, with B's
game in chapter 4, the garden, two pages. but also make 3d animations so it's cooler and more
engaging".*

**Why the plain words of D114 were hard.** Sixteen different pictures, one per section, each a
world to learn before its idea; the code's order, not the student's questions; the animations
still showing the engine while the words described a battery; and long answers.

**Chosen.**

1. **A page for everyone, How it works** (`/garden`, `/p/<plan>/garden`): one story, one picture.
   A topic is a plant in a glass pot; the water is how much you remember; the roots, how long
   that lasts. Five chapters, in the order a student asks: every topic is a plant (the water goes
   down: forgetting); each plant dries at its own pace (three topics over two months); water it
   as it starts to droop (the same plant watered at once keeps roots of 7 days and is at 85 % two
   weeks later; watered as it droops at 90 %, its roots grow to 23 days and it is at 96 % a week
   after); you only have a few free evenings (the code page's week, its layers falling into one);
   every morning it looks again (remembered, the roots grow to 23 days; forgotten, they shrink to
   1 and the topic comes back soon). Then exam day, the five ideas again, and the two technical
   pages for the curious. Every number from FSRS-6 (`service.garden_view`).
2. **3D, in CSS**: glass pots whose water is a box that drains as the page is scrolled, plants
   that always face the reader and droop and pale as the water falls, roots that grow or shrink,
   a drop that falls as a pot is watered, a shelf that turns, the week's layers (D111) and the
   tap's card in depth. Without motion every scene is complete, its steps a list.
3. **The game, in chapter 4**: five free evenings, three topics, the exam on Saturday. The
   student picks a topic or Rest for each evening; the server answers with both gardens on exam
   day, theirs and the app's (its rule: the driest topic once it is down to 90 %, else the evening
   stays free). Scored on two things, the lowest plant and the evenings used, because the rule
   is not the way to the highest number: in this example it keeps every plant at 93 % or more
   with 3 evenings, while revising every evening reaches 98 % with all 5; the page says which
   happened. A form, so it works without a script.
4. **Two pages.** How it works is first under You, in every page's footer, and at the top of the
   science and code pages ("New here? Start with How it works"). Those two are technical again:
   D114's conversations, pictures and plain captions are gone from them. The student's avatar
   (D115) is the one who asks, at the top of How it works.
5. **Written short**: one picture for the page, sentences of 15 words or fewer, 45 words a step at
   most; `tests/test_garden.py` counts them. The page is counted as its own part of the app (D96),
   the fortieth.

**Not chosen.** The game alone (B): it needs a script, and teaches ideas 2 to 4 only. Three cards
(C): too little depth. A comic (D): a drawing per panel in three languages. A battery: it explains
revising at the right time badly. Layers on the technical pages: they kept two readers on one
page.

**Disclosed.** The garden is a likeness: a plant shows thirst, a memory does not, and the water is
the model's estimate with average weights; each chapter's last line says where its picture stops.
The game's three topics are made up and every revision in it succeeds. The French and Italian
were not written by a native speaker. Checked in Chromium only, at phone size and 1280px, light
and dark, with motion and with it reduced, and the game without a script; what the 3D costs a
slow device was not measured.

**Later (D117).** The owner found the boxes crude and the pinned chapters badly laid out; the
pots are hyacinths in round glasses drawn in WebGL, over a flat drawing, and each chapter's words
stand beside its picture.

## D117. How it works in WebGL: hyacinths in glasses

*The owner, 2026-11-05, of D116's chapter 2 on the live demo: "formatting is weird, i dont want
cubes i want some polygons spheres curves i want the graphics and animations to be excellent".*

**What was wrong.** The pots of D116 were boxes: CSS 3D draws only flat rectangles, so a glass,
its water and its shelf could only be cubes. And each pinned chapter (D112's stage, as tall as
the screen, its figure centred) kept its words above the track, so the heading sat at the top of
the screen, the picture far below it and the step at the right (AUDIT 95).

**Chosen.**

1. **WebGL, drawn by the page's own script** (`static/garden.js`, no library). A topic is a
   hyacinth in a hyacinth glass, the glass that holds a bulb above water: the water is how much
   is remembered, as before, and the roots, which hang in the water, how long it lasts. The
   glasses, bulbs and the round wooden table are surfaces of revolution (a profile turned about
   its axis); stems and roots are tubes swept along curves; leaves are curved ribbons with a
   shallow channel; buds and flowers are spheres, each flower six petals round a heart. One small
   shader lights them: a sky and a ground, a key light, glass by its angle to the eye (Fresnel)
   with a window's reflection, the water darker with depth and its surface rippling where a drop
   falls, the table's rings. The glasses are drawn back to front, each far side, its water, its
   roots again through the water, then its near side.
2. **The same story, moving the same way.** As the page is scrolled the table turns, the water
   falls through the scene's stops, leaves droop and yellow as it falls, a drop falls and ripples
   the water when a glass is watered, roots grow or shrink, the forgotten plant wilts, and on exam
   day the flower stalks lengthen and open. Each scene's numbers come from the server in its
   `data-scene` (the water at each stop, the roots, the parts of the scene in which a drop falls,
   roots grow or a plant wilts), so the script only draws them; `tests/test_garden.py` checks
   them against `service.garden_view` and against the stylesheet's ranges.
3. **Roots on one scale for the page**: a topic's roots are as long as it holds, against a month
   (the bottom of the glass): shaky, fine and solid 1, 5 and 20 twentieths; watered just in time,
   from 5 to 16. The opening shelf is the game's three topics as they stand on Monday, and exam
   day is the same three after the app's week (water 19, 19, 20; roots 5, 10, 18): the roots that
   grew are the week's work.
4. **Drawn only when something changed.** A frame is drawn when the page scrolls, a scene comes
   into view, the page is resized or its theme changes; a scene eases to where the page is and
   stops (D93). A scene's context is made when it first nears the screen. With reduced motion, or
   where scrolling does not drive animations, each scene is drawn once, complete.
5. **A flat drawing under it**, in SVG from the same profiles: curved glasses, water that falls
   with `--zq` as before, leaves that droop, roots, buds and flowers. It is what a reader sees
   without WebGL or without a script, or if the browser takes the context back.
6. **The words beside the picture.** Each pinned chapter's heading and lines are in its stage,
   the picture beside them and the step under them; under 860px, the words, the picture, then the
   step, in one screen.

**Not chosen.** Curves in CSS 3D (a glass of dozens of planes, every one a layer to composite,
and no glass, highlight or water surface). A 3D library such as three.js: a dependency, for the
maintainer to decide, and far more than six shapes need. Flat SVG alone: no depth, which the
owner asked for in D116.

**Disclosed.** Checked in Chromium only, with software rendering (SwiftShader), at phone size and
1280px, light and dark, with motion and with it reduced, and without a script; not on a real
graphics chip, a phone, Safari or Firefox. What it costs a slow device was not measured. The
garden is a likeness, as D116 says; the roots' scale and the flowers' colours are choices.

**Later (D119).** The owner chose new plants from six designs: a glowing succulent rosette in a
light theme, a plant of light in a dark one.

## D118. The explaining pages scroll as stories

*The owner, 2026-11-05, of How it works, the science page and How the code works on a laptop:
"when u scroll on the laptop everything is far from eachother wheres i want some smooth flow of
everything".*

**What was wrong.** A pinned scene (D112) was a track three screens tall whose stage, as tall
as the window, held a figure about half the page's width, centred, with one step under it; the
chapter's words had scrolled away above it. On a laptop most of every screen was sky: measured
by `benchmarks/scroll_flow.mjs` at 1440 × 900, 46 % of How it works' screen was empty on
average, 40 % of the science page's and 38 % of the code page's, and at 57 %, 37 % and 31 % of
the positions more than half of it (AUDIT 96).

**Chosen: on a laptop each pinned scene is a story in two columns.** Its words and then its
steps go down the left column; its picture, in the right one and wider than the page's text,
stays in view while the steps go by, and the step the picture is at is lit, the others faded.
The story is the scroll timeline (`--pin`); the track and the stage hand their pieces to its
grid (`display: contents`), so the templates only gained a wrapper (`.code-story`), with each
scene's opening words moved into it on the code and science pages. Without scroll timelines or
with motion reduced, the same two columns stand still, every step listed. The garden's WebGL
follows the same timeline. Measured again at 1440 × 900:

| page | screens | empty, mean | positions more than half empty | tallest empty band |
|---|---|---|---|---|
| How it works | 15.5 → 8.9 | 46 % → 11 % | 57 % → 0 % | 505 → 196px |
| The science behind it | 13.7 → 8.8 | 40 % → 10 % | 37 % → 0 % | 278 → 276px |
| How the code works | 19.4 → 12.2 | 38 % → 13 % | 31 % → 0 % | 439 → 368px |

At 1280 × 800, empty on average: 39 % → 11 %, 35 % → 9 % and 35 % → 16 %. **Phones keep the pinned stage**: in one narrow column a
picture beside its steps does not fit, and the stage already holds the picture and its step in
one screen. Their figures move from run to run (the garden's positions more than half empty were
5 % to 28 % in four runs of the same page), as each position is measured while pictures settle.

**Not chosen.** Shorter tracks alone: less scrolling, the same empty screens. A taller figure
filling the stage: most charts are wide and short, and would have floated in white. Moving every
chapter's words into the stage, as D117 did for the garden: the code page's run to a formula and
two paragraphs, too tall for a phone's stage.

**Disclosed.** Checked in Chromium only, at 1440 × 900, 1280 × 800 and 390 × 844, with motion and
with it reduced. The lit step is the one whose part of the scene is running, not exactly the one
in the middle of the window: they drift apart by up to a step's height where a scene's words are
long.

**Later (D120).** The owner found the text sparse and the formatting uneven: on a laptop each
pinned scene is now one panel held in view, its words and all its steps on the left (the current
one lit, none faded), its figure filling the right; the three pages share one layout without the
sky or the glass.

## D119. How it works: a glowing rosette by day, a plant of light by night

*The owner, 2026-11-05, of D117's hyacinths: "the plants are ugly, make 6 propositions of design
and ill pick the best". Six live previews were put to him on one page (a money plant in a glass
globe, low-poly facets, a clay sprout, a succulent rosette, a bonsai on a rock, a plant that glows
in the dark), each with sliders for the days since a revision and for the roots, and a week played
out. His choice: "rosette for light and night glow for dark, but maybe the rosette should have the
glowing feature too so that it is more visible how it withers".*

**Chosen.**

1. **The plant follows the theme.** In a light theme a topic is a succulent rosette in a shallow
   glass bowl on pebbles, its forty leaves in the golden-angle spiral; in a dark theme, a plant of
   light in a jar of glowing water, tendrils with glowing tips. Water is still how much is
   remembered, roots how long it lasts; the server's numbers are unchanged (D116, D117).
2. **The rosette glows while it is remembered**, as the owner asked, so that withering shows: its
   leaves lit from within, a mint rim, a pool of light on the water under it. As the water falls,
   the glow fades, the leaves thin, droop and turn from mint to brown, the outer ones first; a
   wilted plant (chapter 5's forgotten one) loses its light at once. On a light page added light
   vanishes into the white, so the rosette's glow is laid over the page rather than added to it.
   The plant of light dims and curls as it is forgotten.
3. **In flower on exam day**: arching stalks of coral bells, as an echeveria flowers; the plant of
   light's tips swell and brighten.
4. **Three bowls in a triangle**, the middle one in front, so that low, wide bowls fill the
   picture; two side by side. The jars stay in a row.
5. **The flat drawing** (no WebGL, no script) is the rosette in its bowl, in both themes: its water
   falls with `--zq`, its leaves droop to either side and brown, its pool of light fades.

**Not chosen.** The other four designs. One plant for both themes: the owner wanted each theme's
best. A glow added to the light page (as the dark design's is): it does not show on white.

**Disclosed.** The rosette's glow and colours, and the flowers, are choices of taste. Checked in
Chromium only, with software rendering, at 1280px and 390px, light and dark, with motion and
without, and without a script.

## D120. The explaining pages, read: no glass, one layout

*The owner, 2026-11-05, after D118 and D119 went live: "the formatting is not homogeneous, the
text is sparse and there is too much void from the laptop page, something is off so use again the
7 laws of UX UI to make it easilydigestible, starting from removing liquid glass from those pages
that explain".*

**What was wrong.**

1. **Glass.** How it works, the science page and How the code works wore the app's sky (dusk on the
   public pages, D110; the plan's own on a plan's) under translucent bars. Their panels had been
   solid since D112 (AUDIT 94), but the page behind them and the bars were still sky and glass.
2. **Not homogeneous.** Three widths (the science page's text at 46rem, the code page at 64rem,
   D118's stories breaking out to 74rem), three different openings, the science page's sections in
   one column where the other pages had two, chapter numbers on two pages of three.
3. **Sparse.** D118 spread a scene's steps down a tall column, a quarter to a third of a window
   apart, with only the current one lit and the others faded to 42 %. At 1440 × 900 a screen
   showed on average 51 readable words on How it works, 184 on the science page and 123 on the code
   page. D118's measure counted a row as filled by a faded line, so it had scored this well
   (AUDIT 97).

**Chosen, by seven laws of UX.** The laws are Jon Yablonski's *Laws of UX* and the Gestalt
principles it collects. No source agrees on which seven; these are the seven that bear on a page
that is read.

1. **Prägnanz (simplicity): no sky and no glass.** The three pages are on the app's plain grey
   (`--bg`) with solid panels and solid bars, on a plan's pages too (`sky` set to nothing in
   `web/app.py`, `body.reading`). Their accent is the app's own blue, not the moment's.
2. **Similarity: one layout for all three.** One width (74rem), one grid (words 5, figure 7, 56px
   apart), one type scale (body text 18px on a laptop, headings up to 2.25rem). Every chapter is
   numbered, and each opening is the same: a kicker, the title, one line, the chapters, then the
   figure beside them. The science page gained its numbers and its list of chapters, using its own
   headings, so no new sentences.
3. **Jakob's law: laid out as articles and documentation are.** Words on the left, the figure on
   the right, both from the top. The words stay beside a taller figure as it goes by.
4. **Proximity.** A scene's words, steps and figure are in one place. A paragraph that follows a
   scene sits beside its evidence: the science page's note on FSRS-6 next to the maths, the
   research next to the formula, the code page's sentence next to its table.
5. **Common region.** Each pinned scene is one panel, as tall as the window under the bar, and its
   figure's card fills the whole right column.
6. **Miller's law.** A scene's three to five steps are read together as one list, not one at a
   time three screens apart.
7. **Von Restorff effect.** The step the figure is at is the only one lit, in the text's colour on
   the accent's tint. The others stay readable in the muted grey (4.8:1), not faded.

**How.**

- The templates gained one wrapper: `.code-panel`, inside each `.code-story`.
- On a laptop the panel is the grid: the words, then the steps, on the left, the figure on the
  right. The track and the stage that a phone pins give their pieces to it (`display: contents`).
- Where scrolling drives animations, the story is the track (180vh, 260vh for AO*'s 114 nodes)
  and its panel is held in view. Elsewhere, and with motion reduced, the panel simply stands.
- Every other part of the pages is a row (`.code-scene`, `.code-row`) of the same two columns.
- A laptop's window is shorter than its screen. Under 860px tall a panel's words are set a size
  smaller, so that the longest (the code page's value iteration, the science page's spacing) fit:
  checked by script at windows of 1440 × 789, 1280 × 689, 1366 × 657 and 1280 × 640. Under 640px
  the panels do not pin.
- Phones keep D112's pinned stage, on the plain grey.

**Measured** by `benchmarks/scroll_flow.mjs`, which since D120 also reports the share of the
window's area that content covers and the words readable on a screen, at 1440 × 900:

| page | screens | empty, mean | tallest empty band | area covered | words read |
|---|---|---|---|---|---|
| How it works | 8.9 → 10.5 | 10 % → 14 % | 196 → 198px | 46 % → 44 % | 51 → 77 |
| The science behind it | 8.8 → 9.8 | 10 % → 14 % | 276 → 151px | 39 % → 49 % | 184 → 224 |
| How the code works | 12.2 → 13.8 | 13 % → 15 % | 368 → 167px | 42 % → 49 % | 123 → 178 |

At 1280 × 800, words read: 48 → 79, 175 → 214, 117 → 170; area covered: 52 % → 51 %, 46 % → 54 %,
48 % → 54 %. No position is more than half empty on a laptop, before or after. At 390 × 844 the
pages are as before, within the run-to-run noise D118 noted.

**Not chosen.**

- D118's column of steps, unfaded: the steps then still stand screens apart.
- The steps under the figure, in the right column (tried first): on How it works the left column
  held only a chapter's two lines, and 25 % to 32 % of a screen was empty.
- Each panel centred in the window (tried): blank bands above and below; 21 % to 24 % empty.
- Every chapter's words in the stage, as D117 did for the garden: too tall for a phone's stage
  (D118's reason).

**Disclosed.**

- The pages are longer on a laptop (How it works 8.9 → 10.5 screens, the science page 8.8 → 9.8,
  the code page 12.2 → 13.8): each pinned scene holds the window for about four fifths of a screen
  of scrolling.
- The mean empty share rose from 10 % to 13 % to 14 % to 15 %. The faded steps D118 spread down a
  column covered rows without being read; the white margin under each panel now does not cover
  them.
- Checked in Chromium only: at 1440 × 900, 1280 × 800 and 390 × 844, with the four window sizes
  above for fit; light and dark; with motion, with it reduced, and without a script.
- The seven laws are a lens chosen here, not a measure. Whether students read further is for the
  pilot.

## D121. How it works for the whole screen, cramming told honestly, a month to plan

*The owner, after D120 went live: "the whole 3d thing is ugly, it clearly should employ the whole
screen but you keep it like a mobile version even from a laptop. make two different versions. for
the laptop make use of the whole available space, make it interactive, propose ideas, anyone needs
to understand what that is about, the text also is very AI, curate the text a bit better and make
it more natural". Three proposals for the laptop followed as a page to try (A, a story that fills
the screen; B, a month to plan; C, a week against the app). Of B's and C's scoring the owner said
"one can easily say that cramming works best" (AUDIT 98), then chose "A+B".*

**What was wrong.**

1. **A phone's page on a laptop.** D120's panel gave the plants seven twelfths of a 74rem column, in
   a card 540px tall at most, and said nothing on them: the reader had to find the number in the
   step on the left.
2. **Words written to a rule.** D116's sentences were of 15 words or fewer, one idea each. They read
   as a list ("The water in its pot is how much you remember. Day by day, the water goes down. That
   is forgetting."), and the owner read them as written by a machine.
3. **A game cramming won.** D116's week counted every revision as a success and scored a plan only
   by its weakest topic on exam day (AUDIT 98).

**Chosen.**

1. **The laptop's story (A).** How it works is wider than the other two explaining pages (100rem;
   the words a third, the plants two thirds). Every chapter is pinned, so each holds the window as
   it is scrolled through, its plants filling the right two thirds. Over each plant, a label: how
   much of the topic is remembered (red under 90 %) and a line under it (how long it lasts, or when
   it is due); in the corner, the day it is (Day 0 since the lecture, Day 19 without revising, Exam
   day). Along the bottom of the window, the seven chapters, the one in view filled as far as it
   has gone by. The labels and days are the server's words, set as text in an SVG over the canvas
   (garden.js sets no style), from each scene's numbers at 25 stops (`GARDEN_FINE`) beside the
   eight the flat drawing has. On a large, wide figure three bowls stand in a row, each label clear
   of the others' plants; the camera frames the bowls themselves wherever the scene turns them.
   Phones keep D112's pinned stage and its steps one at a time, with the labels' numbers.
2. **Words as a person says them.** Every sentence was written again, up to 25 words, a chapter's
   paragraph up to 60 (`tests/test_garden.py` holds both). The chapters are named by what a
   student would ask: Forgetting, Its own pace, Timing, Cramming, Your evenings, Telling it, Plan a
   month. The title: "Your courses are plants. Your memory is the water."
3. **Cramming, told honestly.** A new chapter, "Cramming works, for a day": the same new topic
   crammed the night before an exam on day 28, or revised whenever it dips to 90 %, each through
   the exam and a month on. A revision works only as often as the topic is still remembered then
   (its recall is that chance): it is then a success (grade Good), otherwise a lapse (Again). Each
   revision splits the topic's future in two; the expected recall is followed through the month,
   the futures whose memory ends alike merged (`service._expected_memory`). Crammed, the topic is
   at 96 % on exam day against 91 % for the spaced one; it spent 25 days below 90 % before it,
   against 4, after two revisions; the cram, after 27 days untouched, works 68 % of the time; a
   month after the exam, 80 % against 85 %. The chapter says the first number as plainly as the
   others, and that the app plans exam practice in the last days too.
4. **A month to plan (B).** D116's week game gives way to a month: three made-up courses (new and
   found hard, new, known fairly well), a revision ticked on any evening from day 1 to 27, the exam
   on day 28. The server answers with each course's memory through the month as a line, the chance
   each ticked revision works, the plants on the day under a slider (or Play), and the plan scored
   three ways against the app's rule (each evening the course that has faded most, once it is down
   to 90 %): the weakest course on exam day, the days below 90 % before it (all three added up), and
   the weakest a month later, with the revisions each took. What the comparison says comes first:
   the best cram (one course an evening in the last three, the hardest last) wins exam day, 94 %
   against 91 %, and the page says so, then that its courses spent 63 days below 90 % (the app's
   plan: 11) and stand at 74 % a month later (83 %). Ticking every course every evening wins all
   three, with 81 revisions against the app's 6, and the page counts them. The app's plan revises
   on days 2, 6 and 15, 3 and 12, and 13. A GET form, so it works without a script; with one, a
   tick asks for the month again (`?part=month`) and garden.js puts its lanes, scores and plants in
   place, keeping the focus and writing the plan in the address.

**Measured** by `benchmarks/scroll_flow.mjs` at 1440 × 900, How it works against D120's:

| | screens | empty, mean | tallest empty band | area covered | words read |
|---|---|---|---|---|---|
| How it works | 10.5 → 15.4 | 14 % → 15 % | 198 → 207px | 44 % → 58 % | 77 → 135 |

At 1280 × 800: 16.0 screens, 58 % of the area covered (51 % before), 144 words read (79). The page
is half as long again: two more chapters pinned (Forgetting, which was a row, and Cramming) and the
month to plan. On a phone (390 × 844) it is 23.6 screens long, 35 % empty on average and 8 % of the
positions more than half empty, its tallest empty band 482px: each pinned chapter is a track three
windows tall there (D112), and there are six. The science and code pages are unchanged (225 and
178 words read at 1440 × 900).

**Not chosen.**

- C, a week against the app (the third proposal): five evenings cannot show what spacing buys,
  and in the real app the last days before an exam go to exam practice, which the memory model
  does not count. The month shows the same choice over the time it takes.
- Scoring exam day alone, or every revision as a success: that made cramming look best (AUDIT 98).
- The full screen without the words beside it (A as first proposed, the words over the plants):
  on a laptop's wide window the plants need two thirds of it, and the words stay readable beside
  them in the layout D120 gave the three pages.
- Telling one student's luck (a random success or failure for each revision): a reader would see
  a different month each time for the same plan; the expected value is the same every time.

**Disclosed.**

- The courses are made up, and the app's plan in the month is its self-test rule alone, without
  the exam practice the real app also plans in the last days. Exam practice is not in the memory
  model (D46).
- The expected value merges futures whose stability and difficulty round alike (to a fortieth of
  a log-day, a quarter of a difficulty point); it is the model's estimate with average weights.
- The month's verdict ranks the plans by rules written here (the weakest course; the days below
  90 % added up), which are choices.
- Checked in Chromium only, with software rendering: at 1440 × 900, 1366 × 657 and 390 × 844,
  light and dark, with motion, with it reduced (the panels stand, the scenes at rest, the slider
  still works) and without a script (the month is a form). Not on a real phone, Safari or Firefox.
  The month's labels can still touch at some widths in a dark theme, where the jars are narrow.
- The wording is the owner's to review; the Italian was not written by a native speaker.

## D122. The science page told as a new city (reverted)

*D122 told the science page as a student's first month in a new city, each figure a street map
turning into its chart as it was scrolled (merged in pull request 64). The owner, seeing it live:
"the plant was more 3d and was better, this route thing is not good... we need to find something
else". It is reverted whole, so the science page is again D113's and D120's, and the street map
planned for the code page (D123) was not merged.*

- What was learnt: a flat map drawn in lines read as a diagram, not a world; the owner prefers
  the depth and material of How it works' WebGL plants (D117, D119).
- Next, the owner's choice of three 3D worlds (one garden, the brain, glass and light): the
  brain, a memory trace as a glowing pathway that dims as it fades and thickens with each recall,
  first as a live prototype to approve before the pages change.
- The code is in the history (the merge of pull request 64 and its revert), should a part of it
  (the picture that turns into the chart, static/morph.js) be wanted again.

## D123. The code page as a street map (not merged)

*The code page's companion to D122, AO*'s search drawn as a street map with a "Recalculating"
banner, was built on a branch and not merged once D122 was reverted. Its number is kept so that
D122's note, which names it, stays true. The code is on the local branch `d123-street-map`.*

## D124. The app opens on Today again (replaces D102)

*The owner, 2026-11-12: "revert the original landing page to the calendar, then the others".*

**Chosen.** Every student opens on Today, the plan: on a laptop the day's panel beside the
calendar, on a phone the panel with the Calendar tab next to it. Today is the first tab again
and the top bar reads Plan, Courses, Community, You, as D97 had them; the feed is the fourth
tab, one tap away. The one door, `/p/<plan>/open` (D102), stays: `service.front_door` now
answers "today" for everyone, so an installed app, the demo's Start, signing in and the logo keep
working, and the choice has one place to change. Offline, the installed app opens on the kept
Today.

**Rejected.** Opening on the week's calendar itself (on a laptop the plan is the calendar
already; on a phone the day's panel says what to do now, and the calendar is the next tab).
Removing the door (every installed app points at it).

**Disclosed.** Checked in Chromium only. A home-screen app added under D102 may keep opening on
the feed until it is added again (browsers update an installed app's manifest on their own
schedule).

## D125. The memory loop, first slice: beat the forecast, memory banked, done for today

*The owner, 2026-11-12: "i want to work on a more sophisticated addictive hooking reward system:
study how to do so and return the references from neuroscience and already existing practices
from big companies / this must serve the purpose of keeping students motivated and
self-entertained by studying so that they do not even think about doing anything else". The
research is the owner's doc "A reward system that keeps students studying" (2026-11-12); its
first slice was approved: "I approve, let's start building".*

**The line.** Hooked on the plan, not on the app. The app's own memory model says why the goal
stops at the session: under FSRS-6 with the default weights, a second correct pass on the same
day multiplies how long a topic lasts by 1.10 at 12 hours, 1.05 at a day, and 1.00 from 2.12
days on (`memory._short_term6`), while a review 3 days later of a topic lasting 3 days takes it
to 11.1 days; students already sleep too little; and in a 16-week course a leaderboard and
badges lowered motivation and exam scores. The references behind each mechanic are in the doc
and, for the sentences the app says, go through docs/REFERENCES.md before they are quoted: this
slice quotes none.

**Chosen.** Three mechanics, each on what the plan already computes (D24's forecast, D82's
memory days):

- *Beat the forecast.* `service.session_gains` carries, for each self-test, the model's chance
  of recalling the topic as the session starts (rounded to 5, D24), whether it is a second pass
  on the same day, the memory days it adds (stability after less before, as D82 counts them),
  the day the topic then holds 90 % until, and when it comes back. The chance is said only
  after the answer (`_memory_words`): "Recalled, as the model forecast (90 %)"; a recall the
  model gave under 50 % is "Against the odds", the one moment celebrated (confetti once, D30);
  "Forgotten at a 90 % chance: good to know now. It comes back Mon 5 Oct 12:30" names no loss;
  a second pass the same day is "Already safe today: a second pass on the same day adds
  nothing". Before the answer the card says "Answer first: the model's forecast shows after".
- *Memory banked.* The same line says "+5 memory days: it now holds until Fri 9 Oct", the day
  the plan brings the topic back (the planner's own rule), and "A model's estimate".
- *Done for today.* Once every session planned today is reported, none is running and at least
  one was kept, Today's next step is "Done for today": the sessions kept, the day's memory days
  (the net, when positive) and "Next: Fri 9 Oct 08:00, Self-test: Algebra 3". It says "The next
  session adds more than a second pass tonight would" and asks for nothing more; "Study
  something else" stays a link. Today also shows the latest answer for three hours ("Just
  answered"), where "How did it go?" stood, with the session's course colour.

**Why these words.** Positive feedback about competence raised intrinsic motivation where
rewards promised for doing the task lowered it (Deci, Koestner and Ryan 1999, `deci1999`); the
surprise is the student's own memory against a forecast, never chance; forgetting is
information, since a broken streak hurts most when the student blames themselves (Silverman
and Barasch 2023, `silverman2023`); the chance is shown after the answer so that D55's
calibration (predicted against reported recall) is not anchored by the prediction.

**Rejected.** The chance before the answer (anchors the self-report and D55). A number for a
loss on the card (D82's weekly chart keeps the net). Confetti on every close of the day (a
reward that always comes stops registering; D30 keeps it for achievements). Points, a currency,
a ranking, bought streak repairs, random prizes (the doc's "What not to build"; D9, D16, D41).
Changing the focus ladder (D67): the owner's choice stands; the memory line sits beside it.

**Disclosed.** Every figure is the model's estimate with average weights and a guessed starting
state (D24), said on each card. "Against the odds" at 50 % is a threshold chosen, not measured.
With a plan that reviews at 90 %, most answers read "as forecast"; the surprises come after a
lapse or a missed week. Whether the loop keeps students on their plan is for the pilot
(docs/PRODUCT.md). Checked in Chromium only, at phone size and 1280px. The rest of the doc's
proposal (repair and pause, a shared goal, the stakes and a curious start, reminders that vary,
unannounced moments, the semester recap) waits for the owner's next word.

## D126. Repair and pause: a missed day made up by studying, a pause that keeps the streak

*The owner, 2026-11-13: "now build the rest of the loop, repair and pause first". The
research doc's F: a repairable streak hurts less when it breaks (Silverman and Barasch
2023, `silverman2023`), Duolingo's Streak Freeze covers a skipped day and Apple's
watchOS 11 pauses the rings for a day, a week, a month or more without losing the
streak; repair by studying, never bought, never by an ad.*

**Chosen.**

- *Repair.* A day judged missed (D9: sessions planned, none reported, the week's
  forgiveness spent) can be repaired the next day or the one after
  (`progress.REPAIR_WITHIN`): Today's message slot offers it first ("Yesterday was
  missed. 25 minutes of focus today repair it.", with the course of the missed day's
  first session; "Not now" puts it away for the day). The card starts the focus timer
  with the missed day marked (`start_focus(repair=…)`, checked to be one of the last two
  days); when the session is saved to the diary, timed and at least `REPAIR_MINUTES`
  (25, the timer's shortest goal) long, the day is recorded repaired
  (`options["repairs"]`). A repaired day passes the streak on, like a forgiven one, and is
  judged before the week's forgiveness, so that stays for another day: the student
  studied for it. Minutes typed into the log repair nothing (D67). A student who did
  study that day is told to report its session instead: a late report counts on its
  day (D9).
- *Pause.* On Progress, under the streak: "Pause the streak", for today, until Monday
  (through Sunday), a week, or until a day, at most 90 days (`PAUSE_MOST_DAYS`). Its days
  are "paused": they neither extend nor break the streak, and the plan is made again at
  once leaving them free (`make_schedule(pauses=…)`, `_assist` drops their blocks; a
  session the student placed there stays). A studied day stays studied. One pause at a
  time: a new one replaces one under way or ahead; past ones are kept, for the days they
  explain. "Resume" ends a pause yesterday. Today's strip says "Paused until Mon 5 Oct:
  your streak waits." The day grid gains two states, repaired (the forgiven dot in the
  accent) and paused (hatched), and its hint says what they are.

**Rejected.** Repair by reporting any later session as done (the streak would never
break: the forgiveness already covers one day a week). Repair bought, with points or an
ad (D9). An untimed make-up (minutes typed earn nothing, D67). Making the paused days
busy in the calendar (a pause is about the streak and the plan, not the timetable). A
pause with no end (90 days is a semester's share; set another after).

**Disclosed.** The 48 hours and the 25 minutes are choices, not measured. A pause moves
the sessions it displaces to the days after it; near an exam that can mean more in fewer
days, as a skipped week would. Checked in Chromium only, at phone size and 1280px.
Whether repairs and pauses keep more students on their plan is for the pilot.

## D127. Studying together: a pair's days in a row, and a group's memory days

*The owner, 2026-11-13: "now build the rest of the loop". The research doc's G: a
shared goal, opt-in, nobody ranked (Sailer and Homner 2020 found competition combined
with collaboration worked best for behaviour; a leaderboard and badges lowered
motivation in a real course, Hanus and Fox 2015), and Duolingo's Friend Streak, two
friends keeping a shared count (the company reports learners with one are 22 % more
likely to finish the day's lesson, blog.duolingo.com/product-lessons-friend-streak; a
company figure, not a study). The shared goal was already there: a study group's weekly
goal (D28), which the doc missed.*

**Chosen.**

- *Studying together.* A student with a handle asks another, on their profile ("Study
  together"); the other accepts or declines on Progress, and a decline tells nobody, as
  with a follow (D16). Both then see, on Progress beside the streak and in one line under
  Today's strip, the days in a row they both studied since they agreed
  (`progress.together`): a day either missed ends the run, a day both studied adds one,
  any other day holds it (rest, forgiven, repaired, paused, today, a day one has no plan
  for), each day judged by each student's own streak in their own time zone (D9, D126).
  And whether each studied today. Never anyone's hours, plan, courses or sessions. Three
  pairs at most, asks included (`social.BUDDIES_EACH`). Either can stop it; a block,
  leaving the network or deleting the plan ends it; the plan's copy lists it (D43); the
  privacy notice says what the other sees.
- *A group's memory days.* A study group's card and page add the memory days its
  members' reviews added this week (D82's measure, summed), beside D28's hours: the
  learning, not only the time.

**Rejected.** Changing a group's goal from hours to sessions kept (D28 chose hours; the
owner's to change). A pair's count of hours or sessions (a comparison between two, D16).
More than three pairs (each is a daily look at someone else). Showing a pair to anyone
else. A message when the other studied ("Ada studied, your turn"), which pressures; the
line says only what is true.

**Disclosed.** In a pair, the count and the "studied today" give away each one's days
studied, as a group of two gives away its hours (D28); the profile's hint and the privacy
notice say so. Two time zones far apart judge "today" each in their own. The 22 % is
Duolingo's figure, not measured here; whether pairs keep students on their plan is for
the pilot. Checked in Chromium only.

## D128. The stakes and a curious start: what a session keeps, and one question to open it

*The owner, 2026-11-13: "now build the rest of the loop". The research doc's A (the stakes
before a session: reward anticipation before learning went with better memory a day later,
Adcock et al. 2006, `adcock2006`) and B (a curious start: information met in a state of
curiosity was better remembered a day later, Gruber, Gelman and Ranganath 2014,
`gruber2014`). Both are single laboratory studies, the first with money as the reward, the
second with trivia questions; how far either carries to a self-test of lectures is not
known.*

**Chosen.**

- *The stakes.* A self-test still to do says, in one line, its exam in so many days and the
  day the topic stays above 90 % until if it is recalled in this session: "Exam in 9 days.
  Recalled in this session, it stays above 90 % until Tue 6 Oct (a model's estimate)" (the
  case `tests/test_stakes.py` pins), or
  "until then" when that day is the exam's or later (`service._stakes`, from
  `session_gains`, which now carries the exam's day). It shows on the session's card (Today,
  its own page) above Start focus, on the focus page's offer from the plan, and under the
  course while the timer runs. Only what the plan's forecast says: no loss framed as a
  threat, no number the model does not give. It goes once the session is answered or
  skipped, and for a second pass on the same day, which adds nothing (D125).
- *A curious start.* A planned self-test of a week of lectures opens, when that week has
  cards (D87), with one of them: "Before your notes", its question, and "Think of the
  answer: it shows when you finish". The answer is not on the page while the timer runs; it
  comes on the log page with a link to the week's cards (`service.opening_card`,
  `opener_view`). The card asked is the one the model gives the least chance of recall now
  among those answered before (most to gain from being asked), else the first written; a
  question asked again would be the same card until it is answered in the deck. One tap
  sets it aside ("Skip the question"), and then nothing comes at the end.

**Rejected.** The chance of recall at the session's start (D125 shows it only after the
answer, so the student's own report is not anchored). A question for a session without
cards made up from the syllabus's topic names (there would be no answer to give at the end).
Grading the opening question as a card review (the student has just studied the topic, so
the grade would not be a recall); the deck stays the place for that. Counting a skipped
question against anything.

**Disclosed.** The 90 % day is FSRS-6 with average weights after a recall graded good, as
the plan assumes; a hard or failed recall keeps it less long, which the memory loop says
after the answer (D125). Far from the exam the line gives a number of days months away, true but
not pressing. The heartbeat of the focus page leaves the stakes out, so it does not replay the
plan every beat. Checked in Chromium only, at phone size light and dark and at 1280px;
whether students answer the question or skip it is for the pilot.

## D129. Reminders that vary: one true line in turn, and none between bed and getting up

*The owner, 2026-11-13: "now build the rest of the loop". The research doc's J. Duolingo
builds its daily reminders from hand-written templates and found that a template the
learner had not seen recently moved behaviour more than one seen often; choosing and
varying them raised daily active users by 0.5 % and new-user retention by 2 % over its
baseline (Yancey and Settles 2020 [ref:yancey2020], a company's study of its own app).*

**Chosen.** A reminder's title stays the course and the time (D38). Its body starts with
the kind of session and its length, then says one line among those that are true of it:
the first sentence of what to do (as before); for a self-test, the day a recall now keeps
the topic above 90 % until, or "until the exam" (D128, "an estimate"); for a self-test of a
week with cards, "It opens with one question from your cards" (D128); on a day with more
than one session, "Session 2 of 3 planned today". The line is taken in turn along the
plan's sessions (`service._reminder_payload`, `_reminder_lines`), so two sessions in a row
with the same lines to choose from never say the same one. And no reminder is sent between
going to bed and getting up (D69, `service.awake`): one still due then waits until the
student is up, within its window (D38); one for a session after bedtime is not sent. The
reminders' settings say both.

**Rejected.** A bandit that learns which line works (no answers to learn from yet; the
pilot's measures, D15, would say first whether reminders bring sessions at all). Lines about
the streak, a classmate who studied ("your turn"), or what is lost by not studying: they
pressure, and D127 rejected the classmate one already. The card's own question on the lock
screen (a notification can be read by anyone near the phone). More than one reminder a
session.

**Disclosed.** Rotation is not what Duolingo measured, which chose templates by their
results as well as their freshness; whether varied lines bring more sessions here is for
the pilot. A reminder's line follows the plan as it stands when it is sent. Not tried on a
real phone (D38); checked through the tests and the settings page in Chromium only.

## D130. Unannounced moments: a topic's first month, and a first week without forgetting

*The owner, 2026-11-13: "now build the rest of the loop". The research doc's H: rare
moments, never scheduled in advance. In Deci, Koestner and Ryan's meta-analysis of 128
studies, rewards expected in advance lowered free-choice intrinsic motivation, and positive
feedback raised it (d = 0.33) [ref:deci1999]. So each moment is feedback on what the
student did, said once, with nothing counted down to.*

**Chosen.**

- *A topic's first month.* When an answered self-test takes its topic past 30 days of
  memory for the first time (the stability before it under 30, after it 30 or more, the
  answer a recall), its card adds "A first for this topic: it now holds more than a month",
  beside the garden's flower, with confetti once (D30). Never on a forgotten answer, a
  second pass on the same day, or a topic already past a month (`_memory_words`'s `month`,
  from `session_gains`, which now carries the stability after the review).
- *A first week without forgetting.* The first week (Monday to Sunday) in which the student
  recalled every self-test they answered, at least three, is said on Today the week after:
  "A first. Last week, you recalled every self-test you answered", with how many and which
  week (`service.recall_week`, Today's message "recalled", after the first run's messages
  and before the semester's end). Only the first such week, and only the week after it.

**Rejected.** The doc's "a first week with every topic above 90 %": on the sample semester
followed exactly as planned (two courses, seven weeks), some topic taught before each week
was below 90 % at the end of that week (`tests/test_moments.py` pins it), as
`benchmarks/rule_vs_planner.py` finds that not every topic reaches 90 % at the weekly
budget; the moment would never come. A bloom that
grows in the margins' garden with the count of month-long topics (the garden already follows
the streak, D73; two meanings in one picture). A progress bar or a count toward either
moment, which would make it announced. A moment for hours studied (D41 has no badge for
hours).

**Disclosed.** A month is FSRS-6 with average weights after the answer as graded; the
threshold is a choice. "Recalled" counts Some, Most and All, as the plan does (D125); a
student who answers Most every time gets the week easily, as the plan assumes they would.
Checked in Chromium only, at phone size light and dark and at 1280px; whether these moments
keep anyone studying is for the pilot.

## D131. The semester recap: the semester in numbers, shared by choice, kept at the next start

*The owner, 2026-11-13: "now build the rest of the loop". The research doc's I: after the
last exam, what the semester built, as Strava's yearly recap does for a year of training (a
company's practice, no figures behind it here); a card the student may share; the next
semester starting clean (D36 already keeps the past for the streak and the trends).*

**Chosen.** Once every exam is behind and no deadline is ahead (`semester_over`), Today's
end-of-semester card leads to `/p/<plan>/recap` ("See your semester in numbers"), and the
page shows, as tiles: the study sessions kept and their hours, the days studied, the best
streak, the memory days the semester's reviews added (D82's measure, summed), the topics
that hold a month or more (D130), the recalls against the odds (D125) and the best run
studied together (D127) when there are any, and the exams as the student said they went
(D105) (`service.recap_view`). Every figure is one Progress already shows; the best streak is
Progress's own (a test checks). Sharing is the student's: the device's share sheet, or the
text to copy without a script, with the numbers only, never the plan's address or the
courses' names (`recap_share_text`); nothing is posted for them. Starting the next semester
keeps the recap (`options["recaps"]`, the last eight), and the page then shows it, with the
earlier ones listed; the new semester's numbers start from zero.

**Rejected.** A post in Community made for the student (sharing is theirs to choose, D16). An
image to share (a drawing the server would have to make, for a text that says the same).
Comparing the semester with classmates' (no rankings, D16). Showing a tile at zero for the
month-long topics (it would read as a failure; the tile appears from one).

**Disclosed.** Sessions count what was reported or logged, as Progress does: a semester
followed without reports shows few sessions, and self-tests left unanswered a day after
they ended add no memory (D44). Memory days and month-long topics are the memory model's
estimate with average weights, said on the page. Checked in Chromium only, at phone size
light and dark and at 1280px; the share sheet itself was not tried (headless Chromium has
none), the copy button was.

## D132. Calm glass: tinted by default, nothing on the app's pages moving with the scroll

*The owner, 2026-11-16: "the liquid glass works well but sometimes it makes me nauseous",
then "do the glass". Apple answered the same complaint about its Liquid Glass with a
setting in iOS 26.1, Clear or Tinted, the second more opaque. WCAG 2.3.3 (Animation from
Interactions) names movement that follows scrolling, parallax first, as what brings on
dizziness and nausea in people with vestibular disorders.*

**Chosen.**

- *Tinted glass by default.* Glass's Automatic setting (D93) now tints the panes: their
  fill is 74 to 88 % opaque instead of 24 to 56 %, in light and dark, so what passes under
  the top bar, the tab bar and the cards as a page scrolls barely shows; their edge, light
  and blur stay. Automatic still turns the glass solid when the device asks for less
  transparency or blurs too slowly. See-through keeps D73's clear glass; Solid is unchanged.
  Settings say so.
- *Nothing on the app's own pages moves with the scroll.* The home and sign-in pages' cards
  no longer rise into place as they scroll in (D37's `surface`), and pages fade into each
  other without the small rise they had (D30). Only the explaining pages keep their scenes
  that run with the scroll (D109, D112, D113), and only with motion on. The top bar's
  colour still comes in as a page scrolls under it: a colour, nothing that moves.
- `tests/test_tinted_glass.py` checks the three tinted blocks, that every rule tied to the scroll is
  an explaining page's (under motion on) or the top bar's colour, and that page transitions
  only fade.

**Rejected.** Solid by default (the owner likes the glass; tinted keeps it). Removing the
explaining pages' scenes (they are what those pages are for, and Motion: Reduced already
stops them). A new setting (three were enough: Automatic changed its meaning).

**Disclosed.** Which effect made the owner feel sick was not isolated: the tint and the
removed movements are the likely causes, not measured ones. The tint's values are choices
of taste, checked in Chromium only, at phone size light and dark and at 1280px. Someone who
chose See-through before keeps it.

## D133. The study map: who is studying where, the people followed by name, everyone else counted

*The owner, 2026-11-16: "a map of where other people are studying if one wants to join
them", then "do … the map with dependencies and show only followers names but count other
people studying there already". The owner approved the two outside pieces this needs: a map
library and a tile server.*

**Chosen.**

- *Places, not people.* A place to study is public: a name and the point a student tapped
  on the map, added by anyone with a handle (D16), ten a day at most; the same name within
  about 50 m is the same place (`social.add_place`). Who added it is kept only for their copy
  and their deletion; deleting the plan leaves the place, without them (`_FORGET`).
- *Who is there.* A student is at a place only while their focus timer runs there, only if
  they chose that place for the session, and only if they said yes to Studying now (D108).
  On the map, the people a student follows show by handle and course; everyone else is a
  count; nobody blocked either way is shown or counted (`social.who_is_where`,
  `service.map_view`). A place's line reads "@bob and 1 other", "2 people studying",
  "Just you" or "Nobody yet".
- *Study here, Join.* From the map or its list, a running session moves to the place; without
  one, the focus page opens with the place chosen, and the session started there carries it
  (`start_focus(place=…)`, `choose_place`, `leave_place`). The focus page says "At {place}".
- *The map.* `/p/<plan>/map`, linked from Community and the focus page: Leaflet 1.9.4
  (BSD 2-Clause, the minified script, its stylesheet, images and licence shipped in
  `static/vendor/leaflet/`, its integrity checked against npm's record) over OpenStreetMap's
  standard tiles, under their usage policy: the attribution on the map and below it, a
  "Report a map problem" link, the tile address given by the page rather than written in the
  script, only the tiles in view (no prefetch, nothing kept for offline: the service worker
  ignores other sites), and a referrer on each tile, the site's origin only
  (`referrerPolicy: "origin"`), so a plan's address never reaches the tile server. Only this
  page's Content-Security-Policy allows the tile server's images, and only its
  Permissions-Policy allows the device's position: "Near me" uses it to move the map, and it
  is never sent. The list of places, with Study here and Join, works without the script;
  adding a place needs the map. Under reduced motion the map neither glides nor fades
  (D132), and in dark mode its tiles are drawn dark.

**Rejected.** Students' own positions as dots (where someone is, live, is what a stalker
wants; a chosen public place says enough to join). Counts only from three people upward (the
owner chose to count everyone else; a count names nobody). Names for everyone (a classmate
not followed has not agreed to be named). Reading places from OpenStreetMap's own data (an
Overpass query from the server, another outside service; students add the places they use).
A map library that draws vector tiles in WebGL (heavier, and a GPU at work under a page that
should rest, D93). Caching tiles on the server (the policy discourages it, and it would make
the server a tile proxy).

**Disclosed.** OpenStreetMap's tile servers see each viewer's internet address and the area
viewed (the privacy notice says so); they come with no guarantee and may refuse heavy use, in
which case another tile source is a one-line change in `service.MAP_TILES`. A place's point is
where a student tapped, not checked against the world; a place named to mislead can be added,
and there is no reporting of places yet. A count of one at a small place can tell a classmate
who is there. Places are listed within about 28 km of the map's centre, which is the student's
place, else their time zone's main city (D76), not their university. Checked in Chromium only,
at phone size light and dark and at 1280px, with tiles loaded through this environment's
network; not on a real phone, Safari or Firefox.

## D134. Flashcards from a file of notes, read for free on the server

*The owner, 2026-11-16, after trying the demo: "the option to upload notes and get flashcards
from them must be put even if via a dependency but it's better if it's free".* Notes became
cards only when pasted as text (D84), or through the model when AI is on (D101), which the
demo is not; there was no way to send a file.

**Chosen.**

- *A file, one step from Flashcards.* The Flashcards page opens with "Make cards from your
  notes": a file field and "Read my notes", sent as an ordinary form (no script needed). The
  page that makes cards takes a file too, above the box for pasted text, and shows the text it
  read in that box, to change before reading again. The cards are offered as for pasted notes,
  each picked by the student (D84).
- *What is read* (`notefiles.py`): PDF (pypdf, already in the `web` extra, D90), Word
  (.docx), PowerPoint (.pptx), LibreOffice's text and slides (.odt, .odp), Markdown and plain
  text, told apart by their first bytes. The Office and OpenDocument files are zips of XML,
  read with Python's own `zipfile` and `ElementTree`: no new dependency, no model, no cost,
  nothing sent anywhere, the file not kept.
- *The shapes the rules read are kept.* A heading becomes a Markdown heading, a list item a
  "- " line, a word in bold `**…**` (so a bold term becomes a blank to fill), a whole short
  line in bold a heading, as students write them. A slide's title goes over its points, so a
  slide becomes a list to recall; a deck is read in its own order (the presentation's list,
  not the files' numbers), without slide numbers, footers or speaker notes; a deck of text
  boxes placed by hand takes its topmost short box as the title. Word's heading styles are
  read by their names in English, Italian, French, German, Spanish, Dutch and Polish;
  LibreOffice's through their parent styles. A PDF's symbol-font bullets become items.
- *Limits.* 10 MB a file (as a PDF), 25 MB unzipped in all, 300 slides, and the card rules
  now read 60,000 characters at once instead of 20,000 (about 20 pages; a longer file is cut
  and the page says so). An XML part with a DOCTYPE is refused (no format here needs one;
  declared entities are how XML is made to swell, and Python's expat bounds them too). Old
  binary .doc and .ppt files, photos and other kinds are refused with what to do instead.

**Rejected.** OCR for photos and scans: Tesseract or an ONNX model is a dependency for printed
text only, and handwriting, which most photographed notes are, needs a model; the AI path
(Claude Haiku, D101) reads text only too. A free model running on the server: gigabytes on
disk and seconds a page on the pilot's small server. python-docx and python-pptx: two
dependencies for what the standard library reads in a few lines. Keeping the file (it would
be a copy of a student's notes the server does not need).

**Disclosed.** Cards come from rules, so notes written as prose give few: definitions,
questions, lists and words in bold give most. Tried on files written by the tests and by
LibreOffice (as .docx, .pptx, .odt, .odp and PDF), not on files saved by Microsoft Office,
Google Docs, Pages, Notion or a note-taking app. Equations, tables' layout and pictures are
not read. Checked in Chromium only, at phone size and 1280px.

## D135. The tips where they apply: beside a session, a card, a course, the calendar

*The owner, 2026-11-16, after trying the demo: "the study tips and neuroscience of learning
should not be hidden like this but rather appear in context, when focusing, when planning,
etc..."* A tip reached Today only when nothing else needed saying (D97's one message, the
tip last), Focus showed one about breaks, and the rest waited on the tips page under You.

**Chosen.**

- *One tip a page, beside what the page is about* (`service.tip_here`, `_why.html`): Focus
  before a session, a self-test's cards, Flashcards, cards from notes, the calendar, the
  week's settings, a course, Tasks and Progress. Each comes from the tips of D62 and D91 (the
  science of learning and the brain's tips among them), with the evidence each already
  carries: the advice, then folded, without a script, what the research found, how strong it
  is, what it does not show, its checked sources, and a link to its topic on the tips page.
- *Why here, from the plan.* A line above the advice says only what the plan holds: "This
  session is a self-test: recall what you can before you look at your notes" when the session
  about to start is one; "{course}'s exam is on {day}: sleep over the weeks before it counts"
  from three weeks before an exam; "Your plan comes back to {course} on {days}", the next
  three days of one course's sessions; a test in a course from its timetable. These come first; otherwise a page's tips take turns day by day, each page at its
  own offset, so two pages seldom show the same tip on the same day.
- *Calm.* A card with the spark (D66) on most pages; on the calendar one line above the grid,
  its research scrolling inside the line when opened, so the grid keeps its room. Tips off
  (Settings, Look) removes them all; the line and each card link to that switch.

**Rejected.** A tip on every card of a page (more words than the page's own). Showing tips as
pop-ups or in the tour (they would interrupt what the student came to do). Tying the calendar's
mix of courses in a day to interleaving (the research mixed kinds of problems within one
subject, not courses: the course page says that instead). Tips chosen by a model (D65's rules
stay: a tip may cite only a checked reference).

**Disclosed.** Which tip a page shows is chosen by rules from the plan, not from what a student
needs; the lines tie research done elsewhere (laboratories, other subjects, other goals) to
this plan, and each tip's "what it does not show" says how far. Whether students read them
more here than on the tips page is for the pilot (`log_tips` counts the tips page only).
Checked in Chromium only, at phone size and 1280px.

## D136. A sidebar on a laptop, as Notion Calendar's

*The owner, 2026-11-16, after trying the demo: "a sidebar like in notion calendar instead of
navigating by exiting and entering different pages would considerably streamline user
experience".* On a laptop the top bar held four sections (Plan, Courses, Community, You), and
Focus, Flashcards, Tasks, Progress, Tips and Settings were a page further, under You.

**Chosen.**

- *One sidebar on every page of a plan* from 1100px (`_sidebar.html`,
  `service.sidebar_view`), fixed under the top bar, whose four sections give way to it:
  - this month, from a Monday, each day a link that opens the calendar on that day
    (`/week?day=`; the calendar's Today button still goes to today), today in red as the
    calendar draws it, a dot under a day the plan studies, a red dot and red figure on a day
    with an exam or a test, each day's label saying which;
  - Today, Calendar, Focus, Flashcards (with the cards waiting), Tasks, Progress;
  - the courses in their colours, each with the days to its exam, red within two weeks, as
    Notion Calendar lists calendars;
  - Community, Who's studying where, Study tips, You, Settings.
  The section open is marked; the sidebar keeps its place while pages change (its own
  view-transition name), so moving between sections changes only the page beside it.
- *Light.* It reads the plan as kept (sessions, exams, tests, course colours) and the count
  of cards waiting; no replay. If working it out fails, the page shows without it.
- *A phone keeps the tab bar* (D97), and a window under 1100px the top bar's sections: below
  that width a sidebar would take a third of the page.

**Rejected.** Opening pages in a panel beside the current one (Notion Calendar's event panel):
every page would need a second, partial form, and pages must work without their scripts; the
fixed sidebar removes most of the going back and forth. A month that pages back and forth in
the sidebar (a script, or a reload for each month; the calendar's Month view does it). The
sidebar on a phone (a drawer behind a button is a step more than the tab bar).

**Disclosed.** Checked in Chromium only, at 1440 × 900 light and 1280 × 800 dark, with the
1024px and phone widths falling back; not in Safari or Firefox, nor with a screen reader. The
course list shows the plan's courses with exams, as Courses does, at most eight.

## D137. More ways to make the avatar

*The owner, 2026-11-16, after trying the demo: "more personalisation options to create the
avatar".* D115 had six skin tones, seven hair styles in eight colours, a beard or a
moustache, two pairs of glasses and seven colours of top.

**Chosen** (`service.AVATAR_PARTS`, `_avatar.html`, `avatar.html`):

- skin: eight tones, one lighter and one deeper than D115's ends;
- hair: twelve styles (an afro, a bob, a ponytail, braids and bald added) in twelve colours
  (red, platinum, green and purple added);
- eyes (soft, wide, happy, a wink), eyebrows (soft, straight, thick, raised) and a mouth
  (a smile, a grin, calm), where D115 drew one of each;
- facial hair: a goatee and stubble added; glasses: sunglasses added;
- on the head: a cap, a beanie, headphones or a flower; details: freckles, earrings or a
  beauty mark;
- clothes: a T-shirt, a hoodie, a shirt or a sweater, in ten colours (the seven course
  colours and charcoal, white and sand); a background in seven colours.

Each part is a few shapes in the manner of D115, no outlines; the maker's preview still
follows every choice through CSS `:has` with no script, each shape tagged with the options
it belongs to. An avatar saved before keeps its parts and takes each new part's first
option, which draws it as it was.

**Rejected.** Free colour pickers (a colour field per part: many more combinations nobody
reads, and colours that fight the app's own). Uploaded pictures (D115: nothing uploaded).
Hats in their own colours (the clothes' colour keeps the number of choices down).

**Disclosed.** Still a choice of shapes, not every person; the drawings were checked in
Chromium only, at phone size, in eight combinations and as saved.

## D138. Cards from notes written by Claude, checked card by card

*The owner, 2026-11-16, after uploading a lecture's PDF on the demo (AUDIT 99): "the flashcard
making must be perfected, we can use reasoning ai agents and llms for the purpose, even free cloud
ones or install a small one with the app, these flashcards are not okay clearly". Asked which, the
owner chose Claude Haiku over a free cloud model and a small model on the server.*

**Chosen.**

- *Two calls, as an agent would: write, then check* (`ai.cards_prompt`, `ai.check_prompt`,
  `ai.checked_cards`). The first call writes cards the way an exam asks: each definition,
  theorem, formula and method, a front that stands alone and names its subject (never
  "Definition 1.1"), the shortest complete answer, mathematics in Unicode, words a PDF ran
  together repaired; never a title, a lecture number, an aside or a fact the notes do not state.
  The second call reads the same notes and the numbered cards and gives each a verdict: keep,
  fix (with the corrected card) or drop (not stated in the notes, about a title or the layout, a
  repeat). A card it does not mention is dropped; a check that cannot be read leaves the cards
  as written, and the page says they were not checked.
- *The model's cards alone.* Once the model wrote cards, only they are offered (D101 listed the
  rules' cards under them); the rules are the fallback when the model is off, over the cap or
  gives nothing, and the page says so. The student still picks each card (D84).
- *With the student's yes, reading notes is the model's.* "Read my notes" sends them to Claude
  when AI is on (D12); "Rules only" keeps them on the server. Without the yes, Flashcards and the
  page that makes cards offer AI in one tap, saying what is sent where, and come back.
- *The cost.* Claude Haiku 5.5 (D101's cards model): at most 0.023 USD a file of 60,000
  characters, written and checked, 434 files under the default 10 USD monthly cap
  (`benchmarks/syllabus_cost.py`); 20 calls a day per student make 10 files. The demo installs
  the `ai` extra and declares `ANTHROPIC_API_KEY`, typed in Render's dashboard by the owner, with
  a cap of 5 USD a month for every visitor together.
- *The rules, the fallback, read lecture notes better* (AUDIT 99): a PDF's lines broken
  mid-sentence are joined; a phrase with a verb or a pronoun, a lowercase start of three words
  or more, and a title ("Lecture 08", "Settimana 3") are not terms; a numbered definition,
  theorem, lemma, proposition or corollary with a name, in the seven languages, becomes
  "Definition: name" with its statement, which stops at the proof.

**Rejected.** A free cloud model (its account and its data terms for students' notes) and a small
model on the server (memory and a minute a file on the pilot's server; weaker on mathematics):
the owner's choice. One call with thinking instead of two (the check, a separate reading of each
card against the notes, is what the owner asked for and what a student can be told). Fixing
pypdf's run-together words by guessing from glyph positions (widths are not in the text pypdf
gives; a wrong guess splits words).

**Disclosed.** The model's cards and the check ran against a fake provider in the tests only:
no real Claude answer has been tried on real notes yet, which needs the key on a server. The
check reduces, but does not remove, cards that are wrong or poorly put; the student still reads
each. The notes go to Anthropic in the United States only with the student's yes. The rules'
cards from a LaTeX PDF keep words run together. Checked in Chromium only.


## D139. The look the owner chose: one face, precise icons on soft tiles

*The owner, 2026-11-16: "rework on UX and UI graphics and make it look more like the notion-like
sidebar we added earlier also in other sections, replacing colourful and nauseous icons with more
minimalist ones that still catch the eye, and in general let's pick a better font, give me
choices". Shown seven faces, four kinds of icons and three backgrounds on the app's own screens
(an artifact, not in the repository), the owner chose "Font: Plus Jakarta Sans · Icons: Line on a
soft tile · Background: Now", adding: "look for example at the task icon being not precise, we
need graphics to be spot on, same for the settings one". The icons were drawn again from one set
and shown before the owner said "Go".*

**Chosen.**

- *One face, Plus Jakarta Sans*, for reading and for what is large (D73 had Figtree and
  Bricolage Grotesque). A variable font from 200 to 800, its Latin and Latin Extended files
  shipped in `static/fonts` with the SIL Open Font Licence, as D73's were: fetched from Google
  they would give Google every student's address. The first page asks for one font file instead
  of two (`benchmarks/page_weight.py` measures what a first visit downloads).
- *Lucide's icons* (`web/icons.py`, `static/vendor/lucide`): an open set drawn on one 24-unit
  grid with one stroke width and round ends, so every icon has the same weight; the hand-drawn
  ones had ticks against their box (Tasks) and a gear that read as a sun (Settings). Only the 58
  icons the app draws are shipped, unchanged from lucide-static 0.460.0, with its licence (ISC;
  a part from Feather under MIT). The server writes each icon into the page: no request, no
  script, under the Content-Security-Policy, offline and in print.
- *Each place's picture a line icon on a soft tile of its colour* (`_art.html`): flat, without
  D99's gradients and shadows, ten hues chosen for each mode, darker on light and lighter on
  dark. The sidebar, the tab bar, the "+" and the calendar's arrows, the posts' actions, the
  badges and the questions about the week use the same set.
- *The sky stays* (the owner's "Background: Now"), and so does the glass.

**Rejected.** An icon font (a request, and letters before it loads), a sprite read by
`<use href>` (one more request, an icon missing until it arrives), the whole set of 1,500 files.
Keeping two faces (the owner chose one). Course colours for the tiles (a place would read as a
course).

**Disclosed.** Lucide is third-party artwork under its licence, shipped with it; the owner
approved adding it. The hues and the face are choices of taste; checked in Chromium only, at
phone and laptop sizes, light and dark.

## D140. Today as the app's home; Calendar the calendar alone

*The owner, 2026-11-16: "be mindful that as of now from the sidebar the sections 'today' and
'calendar' are the same. what can we put in today? like the headquarters of the app? students
like having everything under control, like a tip here, a study session there, a feed window,
let's say a general menu to then dive into other things, what do you think?" A mockup on a
laptop and a phone was shown before the owner said "Go: the look, then Today as home".*

**Chosen.**

- *Today is a page of widgets, the most urgent first* (`_panel.html`): the next step with
  Start focus and its stakes; what needs an answer (how a session went, in one tap, or the
  self-test just answered); the day's one message (D97, unchanged); the day's list; the week
  and the streak; the cards waiting; the next tasks; the next exams with their topics on
  track; a tip; the classmates. Each has a head with its picture (D139), its name and the
  section it opens. A widget with nothing to say is not drawn; what remains (last week,
  keeping the plan, a weekly budget, a warm-up, the weekly note, a classmate's topics) folds
  under "More" as before (D73). One column on a phone in that order; two columns from 720px;
  three from 1100px, the next step on the left and the day's list on the right.
- *The day's list* (`service.day_agenda`): today's classes, exams, tests, busy times and
  sessions in time order, each over, going on or to come, with a line at now and a session's
  report; the trips to campus and lunch (D42, D69) are left to the calendar.
- *A window on classmates* (`service.classmates_glance`): who of the people followed is
  studying now, with Join (D108), and the two newest posts of the people followed, as
  Community shows them; never the student's own, nothing for a student without a handle,
  no window when there is nothing in it.
- *Calendar is the calendar alone, full width* (`plan.html`). D73 to D139 drew the day's
  panel beside the calendar on both, so on a laptop the two were one page. On a phone they
  were already two tabs. A report from Today, where there is no calendar, is sent by the
  page itself and the widgets are fetched again (`app.js`).

- *Then sharper, and about time and attention* (the owner, 2026-11-18: "i want the dashboard to
  look sharp and notion style with our original hint, a student should feel in control of their
  attention and time and feel empowered with some daily tips to study and live well"). Today's
  cards are near-opaque panes with a hairline, small corners and no blur, and a widget's head is
  its icon and its name in sentence case, as Notion's pages; the sky stays behind, the hint of
  the hour. Two widgets join: *your time and attention* (`service.time_and_attention`): the day
  from getting up to going to bed (D69) as one bar, the hours of classes, of study planned, of
  busy times and what is left, the student's own; and the minutes focused with the timer since
  Monday, the sessions timed, and of those checked how many were spent without leaving the app
  (D67), only what the timer logged. And *tips for today* (`service.tips_for_today`): a tip to
  study (how to study, how the brain learns, motivation) and one to live well (sleep, movement
  and coffee, breaks, habits), a different pair each day, never the one the day's message
  gives, each with its evidence a tap away; the tip that took turns (D62) gives way to them.
- *The workspace* (the owner, the same day: "there could be external links to moodle where the
  material is, so students can manage the workspace from there"; `service.workspace_view`):
  each course with the links the student keeps for it (D88: its page on the learning platform,
  slides, a folder), this week's first, each opening where it lives with its site's name under
  it, and "Add a link" to the course's page; and the learning platform's own page, "Open
  Moodle", when the calendar link given for deadlines (D92) says which: every Moodle site
  exports its calendar at `<site>/calendar/export_execute.php` and keeps a student's dashboard
  at `<site>/my/` (`service.learning_platform`). Another platform, or no link, shows no such
  button: the app does not guess an address. Moodle is still not signed in to (D92).

**Rejected.** Widgets the student arranges (a choice to make before the layout is known to
help). A feed on Today (Community is a tab; two posts are a window, not a feed). Keeping the
day's panel beside the calendar on a wide screen (the two pages would be one again).

**Disclosed.** The tasks, which D73 folded under "More", are a widget again: Today is longer
than D97 left it, on the owner's word; whether students find their way better is for the
pilot. "Yours" is the hours awake less the timetable and the plan: meals, travel and rest are
in it. Attention counts only sessions timed with Focus. The links are the ones the student
added; the app reads nothing from Moodle's pages. Checked in Chromium only, at phone, tablet and
laptop sizes, light and dark.

## D141. Spark's tour in every section; sharing in fewer taps; classmates check each other

**Asked.** The owner, 2026-11-18, with a phone's screenshot of the Explain form in Italian (the
Post button over the fields, the Course box empty): "sparks tour is important in every section,
and we need to streamline the interactions like don't ask many taps for sharing notes and
explaining stuff, it ought be encouraging and empower students ideas exchange and peer to peer
feedback review validation".

**Chosen.**
- *Spark's tour in every section, again* (`service.SECTION_TOURS`, `_tour.html`). D77 gave each
  section a tour; D97 kept Today's and gave the others one line under their title, to lighten
  the app. Now each section (Calendar, Courses, Community, You, Focus, Progress, Tasks,
  Flashcards, Tips) shows its tour on the visit that shows its line: two to four steps, each
  lighting a part of the page. Community's steps say how to share in a tap and how to check a
  classmate's work. The line and the tour are remembered together as the page goes out, so a
  section shows its tour once even if it is left half way; Settings show them all again, as
  before. Today's stays as D97 left it, until finished or skipped. Settings has none (six rows,
  each its own page), nor the pages reached from a section.
- *Sharing in fewer taps* (`explain.html`, `notes_new.html`, `_share_course.html`). The course is
  a row of chips, and the one being studied is already picked (`service.share_course`: the session
  under way, else the last one ended today, else the next). A box under the chips takes another
  course, and wins when typed. Optional fields fold away: a sketch for an explanation, what notes
  cover. The button sits where the form ends: the sticky bar floated over the fields on a phone
  (AUDIT item 101). Links that open a form carry what they know. A course's page opens either
  form on its course. Each taught week has "Explain it simply" with its first topic filled in.
  Today's classmates widget has "Explain an idea" and "Share notes".
- *Classmates check each other* (`social.toggle_check`, `checks_of`, `fixes_of`, `accept_fix`;
  the `checks` table, the comments' `kind` and `accepted`). A reader of an explanation or of notes
  says "It's right" with one tap, one per person, taken back by the same tap. The author sees
  "Checked by 2 classmates", or "Not checked yet". A reader who spots a mistake writes the right
  version in the comment box and sends it with "Suggest a fix". The author may accept it: the post
  is not edited, but readers see the accepted fix first, marked as accepted. Each post's card shows
  how many fixes were suggested and how many accepted. After sharing, the notice says classmates
  can now say it is right or suggest a fix. A session is not checked: it says what someone did, not
  what is true. Checks and fixes go with the post, with whoever leaves the network, and with a
  deleted plan; a plan's copy of its data lists its checks (D43).

**Rejected.**
- A score of trust, or ranking by checks. The notes library keeps ranking by "helpful" (D26); a
  count of checks says only that some readers found it right.
- Letting a fix edit the post (the author's words stay theirs).
- Checking limited to the post's course (courses match only by their words, D104).
- One tour for the whole app at the start (the owner asked for each section's).

**Disclosed.**
- "It's right" is a reader's word, not a verification: no one checks the checker, and a wrong
  explanation can be checked by readers who share the mistake.
- A block either way hides the blocked person's checks, as it hides their comments.
- The tours' words are the owner's to review; the Italian was not written by a native speaker.
- Checked in Chromium only, at 393 × 720 with touch emulated and at 1280px, not on a real phone.

## D142. The explaining pages on a phone; cramming and the month at equal effort

**Asked.** The owner, 2026-11-18, with seven screenshots of How the code works and How it works
from an iPhone (Safari 26, in Italian): "it doesn't format well some bits as you can judge [...]
and the results of the comparison between cramming the night before and studying consistently
are not in favour of our app- maybe we got the whole approach wrong ?"

**What the model says.** Computed with the cramming chapter's own functions (FSRS-6, average
weights, each revision working only as often as the topic is remembered then;
`tests/test_garden.py::test_what_d121_showed_and_what_it_left_out`). One new topic, the exam on
day 28:

| | revisions | exam day | a month on | days below 90 % before |
|---|---|---|---|---|
| crammed the night before (D121's picture) | 1 | 96 % | 80 % | 25 |
| revised whenever it dipped (D121's "app") | 2 | 91 % | 85 % | 4 |
| the same, and once more the night before | 3 | 99 % | 91 % | 4 |
| crammed the last three evenings | 3 | 98 % | 85 % | 23 |

The approach stands; D121's picture compared the wrong things. It set one crammed revision against
the self-test rule alone. That left out the exam practice the app plans in the final days (D46),
and gave cramming fewer revisions. What remains is what the spacing research says: the best gap
between reviews grows with how long the topic must be remembered [ref:cepeda2008]. For a test
tomorrow, massing works.

**Chosen.**
- *The cramming chapter at equal effort* (`service._garden_cram`). The spaced topic is revised
  whenever it dips to the target, and once more the night before, standing for the exam practice.
  The cram takes as many of the last evenings. Exam day 98 % against 99 %, a month on 85 % against
  91 %, 23 days below 90 % against 4. The words still say cramming works for the next morning. Then
  they say a spaced plan with the same evenings is just as ready, isn't shaky all month, and keeps
  more. The limit line says the last revision is the app's exam practice, and that a whole semester
  wouldn't fit in the last evenings.
- *The month at equal effort* (`service._garden_month_app`, `garden_month_view`). The app's plan is
  its rule, then a last pass: one course an evening in the last three, the hardest last. That makes
  9 revisions: the weakest course at 98 % on exam day and 88 % a month on, 11 days below 90 % across
  the three courses. "Cram at the end" now takes the same 9 revisions in the last nine evenings:
  97 %, 82 %, 48 days. A plan with fewer revisions is told the evenings it saves ("It does save
  evenings: 3 revisions, against the app's 9."). Where the app's plan already wins exam day, the
  days below the target begin with "And", not "But".
- *The explaining pages on a phone* (AUDIT item 102). Below 861px a pinned scene no longer pins.
  Its stage was shorter than the window, so a quarter of the screen stood blank above and below,
  and each scene took three screens of scrolling. Now it stands in the page with every step listed
  and the current one lit, and its figure runs while it crosses the screen. The figure is its own
  timeline, shared with its steps through `timeline-scope`.
  - The two curve labels on the code page are kept a line apart (`service._apart`).
  - The two long formulas break between their terms.
  - The answer chapter's labels say "lasts 7 days" (a phone shows no line under them), and its
    question card stands flat.
- *Measured* (`benchmarks/scroll_flow.mjs`, Chromium, 390 × 844):
  - How it works: 10.7 screens (23.6 before), 26 % of a screen empty on average (35 %), 5 % of
    positions more than half empty (8 %).
  - How the code works: 13.0 screens. The science page: 10.8.
  - The laptop sizes are unchanged.
  - The tallest empty band, 683px on How it works in that run, is a chapter's words still fading in
    as they enter, and changes from run to run (237 to 350px in two more).

**Rejected.**
- Keeping one cram against the rule, with a caption: the picture is what a reader remembers.
- Giving the spaced plan more revisions than the cram, D121's unfairness turned around.
- A semester of sixty topics drawn out: one line says it, and the month shows three courses.
- On a phone, pinning with the stage at the top: the blank moved to the bottom, and the three
  screens of scrolling stayed.

**Disclosed.**
- The last pass stands for exam practice, which the product plans as practice papers over the
  final two weeks (D46), not one revision of each topic the night before.
- The app's forecasts do not count that practice as a revision of each topic, so they show a plan
  without its last pass. Making the pass explicit in the planner, and counting it, changes the
  product's plans: it waits for the owner's word.
- The comparison is the model's, with average weights, as expected values.
- Checked in Chromium only, at a phone's size and a laptop's. Safari 26's layout was read from the
  owner's screenshots; whether it supports `timeline-scope` was not checked, and without it the
  steps on a phone stay listed, unlit.

## D143. The avatar in ink, with a flag of where you're from

**Asked.** The owner, after an iPhone's screenshots: "in the avatar section would like to add
the chance to put the flag were you're from, and really i want to polish and finalise the
characterisation well with proper better graphics and a characteristic design so show me
some options". Four styles and three places for the flag were drawn on a page to choose from;
the owner chose "Avatar: Ink · Flag: a round badge".

**Chosen.**
- *Ink* (`style.css`, D143's block): every shape of the avatar drawn with a dark line, flat
  fills, no shading or shine, as a drawn portrait.
  - The parts and every option of D115 and D137 stay, restyled rather than redrawn.
  - A skin tone is kept as itself, lightened a fifth. At 45 % the tones ran together, so the
    drawing stopped being the person.
  - The clothes keep their colour, softened; the background is a paler paper of its own.
- *A flag of where you're from* (`service.flag_countries`, `set_avatar`, `share_flag`; the
  profiles' `flag` column):
  - It is a round badge at the avatar's bottom right, in a ring of the page's colour, chosen on
    the avatar page.
  - None is shown until one is chosen. The page offers the university's country (D39) and the time
    zone's first, then every country in a list; a country picked from the list wins.
  - The flag reaches the student's profile, so others see it as a badge on their initial in
    Community, and the page says so. "No flag" shows none anywhere.
  - A flag chosen before the handle reaches Community when the handle is chosen.
  - The flag beside a university, the university's country (D39), stays as it was: where
    someone studies is not where they are from.
- *The flags* are flag-icons 7.6.0's square ones (MIT, approved by the owner's choice on the
  options page, which named it), 249 countries. Each is its own file under
  `static/vendor/flags/1x1/` with the licence, fetched only by a page that shows that flag.
  The countries' names come from the same package (`data/countries.json`, its ISO countries).
- *An abandoned page transition* (AUDIT item 103): `errors.js` no longer reports the rejection
  a browser raises when a link is followed while a page-to-page transition runs (D30).

**Rejected.**
- The university's country as the flag: it is where someone studies.
- A flag on by default, from the time zone: where a student is from is theirs to say.
- A preview of each flag on the avatar before saving: it would need a rule per country, and an
  inline style the pages' Content-Security-Policy forbids. The choices show each flag, and the
  avatar shows the saved one.
- The other three styles (Clay, Shapes, today's): the owner chose Ink.

**Disclosed.**
- The countries' names are in English in every language, as the universities' are (D39).
- A few flags are large files, Serbia's 181 KB, fetched by the pages that show it.
- The flag is shown to everyone in Community who can see the student's profile.
- Checked in Chromium only, at phone size, light and dark.

## D144. Focus and attention from Today

**Asked.** The owner chose from the options page for Today as headquarters: "Build: focus,
attention, steps, clear-mind". This record is the first two. Steps and the clear-your-mind list
come next, once their two studies are checked.

**Chosen.**
- *Focus from Today* (`service.focus_quick`, the Focus card under the next step). It starts
  anything besides the plan's next session in one tap; that session already starts from its own
  card.
  - The course last timed is chosen first, then the others in their colours' order, four at
    most.
  - Three of the focus page's lengths are offered: 25 minutes, 45 and 1 h 30. The shortest is
    chosen, since a short start is the easiest to begin; D106's first session was 25 minutes
    too.
  - It posts to the focus page's own form, so nothing about the timer changed.
  - Before: "Study something else", then a course typed, then Start, from two pages. Now:
    Start, once a course has been timed or is the first in the list.
  - The tip on breaks sits under the button, with its evidence a tap away (D62: Albulescu et
    al., 2022 and Biwer et al., 2023, both checked).
  - The card is not shown while a session runs: Today's banner leads back to that session.
- *Attention day by day* (`service.time_and_attention`'s `days`, `_focus_days`).
  - Each day of the week, Monday first, has a column for the minutes the timer logged. The
    longest day is full height and labelled with its time. Today's column is in the accent, and
    the days ahead keep their letter, faint.
  - Minutes typed by hand are not counted, as before (D140).
- *The part of the day you focus longest* (`_focus_best`).
  - This is the part of the day (morning, afternoon, evening, as `progress.part_of_day`) whose
    timed sessions lasted longest on average over the last four weeks.
  - It is named only when four sessions say when they started (saved since 2026-10-21, D80) and
    two parts have two sessions each. One session is an anecdote, and a part with nothing to
    compare it with is not "longest".
  - The line says how many sessions it rests on.

**Rejected.**
- Every length of the focus page on Today: six chips and "No limit" would make the card a page.
  The link to the focus page says "Other courses and lengths".
- The plan's next session as the card's first course: that session starts from its own card,
  with its report tied to it. A second way to start it would start it without that tie.
- The hour of the day as a heat map: four weeks of a few sessions spread over 24 hours says
  nothing. Three parts of the day are what the app already uses (D45, D80).
- "When you focus best": the timer measures how long, not how well.

**Disclosed.**
- Four sessions and two per part are choices, not results. Average minutes describe the
  sessions a student chose to time, not their capacity: a long evening session may be the
  evening the student had free.
- The week's columns count sessions saved with the timer only, so a student who logs by hand
  sees none.
- Checked in Chromium only, at phone size and 1280px, light and dark.

## D145. On your mind, closing the day, and assignments in steps

**Asked.** The owner chose from the options page for Today as headquarters: "Build: focus,
attention, steps, clear-mind". D144 was the first two; this is the rest.

**Chosen.**
- *On your mind* (`service.add_to_mind`, `plan_mind_item`, `cross_off`, `mind_view`; a card on
  Today after the day's agenda): what is on the student's mind, written down in a line.
  - An item given a day (today, tomorrow, or a date from the card's menu) is a plan for it. It
    is listed first, in its days' order, and its day is shown in the accent once it has come.
  - An item without a day stays a note, newest first, until crossed off.
  - Masicampo and Baumeister (2011) found that unfinished goals intruded on other tasks until a
    specific plan was made for them [ref:masicampo2011]. A day is the plan the card can hold.
  - "Plan it as a task" sends the words to the new-task form (D12): a deadline with hours to
    plan becomes a task, and the plan makes room for it.
  - A list holds 40 items; when full, it drops its oldest note, never an item with a day.
- *Close the day* (`close_day`).
  - From three hours before bed until getting up (D69), once an evening, the card asks for
    tomorrow's first three things, "as specifically as you can".
  - Each is given the day after that evening, and after midnight that is the day that has begun.
  - "Not tonight" closes the day with nothing written.
  - Scullin et al. (2018) found that 57 young adults who wrote a specific to-do list for 5 minutes
    before sleeping fell asleep faster than those who listed what they had done [ref:scullin2018].
- *Assignments in steps* (`add_step`, `tick_step`, `drop_step`, the task card).
  - A task folds out a list of the student's own steps, ticked off one by one: "1 of 2 steps".
  - They are the student's words, not the planner's blocks. They change nothing in the plan, and
    the plan's sessions are counted above them as before.
  - Twelve at most. Steps go when the task is deleted, and with the tasks at a new semester.
- *Two tips* (D62), each with only its checked source.
  - "Write down what is left undone, with when you will do it." (Habits.)
  - "Before bed, write tomorrow's to-do list, as specifically as you can." (Sleep.)
  - The card's "Why" opens the evening's tip in the evening and the plan's in the day.
- *The two sources* were read at Europe PMC and Crossref on 2026-11-18 (docs/REFERENCES.md).

**Rejected.**
- Every item becoming a task: a task needs hours and a deadline, which most of what is on a
  mind does not have. The list keeps them light, and "Plan it as a task" is a tap away.
- The steps as the plan's blocks: the planner sizes blocks by hours and memory, and steps are
  units of meaning. Tying the two would make the plan follow a student's way of writing.
- "Close the day" as a notification: reminders already vary and stay quiet between bed and
  getting up (D129). The question waits on Today.
- A list of what was done in the evening: Scullin et al. found the to-do list helped sleep, and
  the completed list did not.

**Disclosed.**
- Both studies are laboratory studies. Masicampo and Baumeister's abstract gives no sample sizes,
  and Scullin et al. tested one night in a sleep laboratory with healthy young adults. Whether a
  list written in an app does the same is not known.
- Three hours before bed, three things and forty items are choices, not results.
- The list lives in the plan's document: it is exported and deleted with it, and never shared.
- Checked in Chromium only, at phone size and 1280px, light and dark.

## D146. The evenings redrawn: day dials, where each evening goes, a card of lights

**Asked.** The owner, on iPhone screenshots of the explaining pages: the bits and watering
graphics "with the days of the week drawing" were "quite poor in terms of expressiveness". A page
of four drawings followed, each played with made-up numbers. The owner's answer: "i like all
choices but the plant one".

**Chosen.**
- *Day dials* (How it works, chapter 5, `service._garden_dials`). Each of the worked example's five
  days is a 24-hour dial, midnight at the top.
  - The nights are drawn in grey, the lectures in the timetable's grey, and the free evening in the
    accent with a glow.
  - In the middle is the topic the evening goes to, or "Free, night off".
  - The scene runs as the old one did: the week, then sleep, then lectures, then the evenings, and
    last what each evening goes to.
- *The week, then the water* (How it works, a new chapter 6, "Each evening",
  `service._garden_evenings`, `_garden_water`). The same week as columns, and under them three
  topics' tubes, one per evening.
  - Each tube is filled to how likely the topic is to be remembered as that evening begins: FSRS-6
    with average weights, the topics of D116's week.
  - A wire runs from each evening to the topic it goes to, whose tube fills back to 100.
  - The steps are the evenings. Day 1 goes to Analysis at 90 %, Day 2 to Algebra at 90 %, Days 3 and
    4 are free (the lowest topic is at 92 and 91 %), and Day 5 goes to Physics at 90 %. That is the
    app's rule as `_garden_app_plan` always ran it, now drawn with what it saw.
  - The tubes run from 80 to 100 %, and the figure says so: on a scale from 0, 90 against 98 would
    look the same. Every level of the week is above 80, which a test keeps true.
- *A card of lights* (How the code works, scene 1). The week as the code builds it: a light per half
  hour, off when free (0).
  - The sleep mask lights its bits, then the classes mask, each an OR.
  - Then three dark lights in a row fuse into a study block, glowing. Day 1's bits are written under.
  - It replaces D111's three layers falling into one; the steps' words are unchanged.
- *The chapter line* holds eight chapters, and the two tall figures are held to a laptop panel's
  height.
- *AUDIT 104*: How the code works was 7px wider than a phone, from the search's tilted disc. Its
  frame now clips what passes its sides.

**Rejected.**
- *Thirstiest first*, a plant in a bowl with a gauge: the owner left it out.
- One chapter with both drawings: the dials say where the evenings come from, the water where they
  go. Together in one figure, neither could be read on a phone.
- The made-up week of the options page (named courses, a gym, a job): the pages draw from their own
  worked example, as every figure there does. So its five days are alike, and the chapter's words
  name the gym and work only as what fills a real week.
- Each tube's level moving through the week in one tube: it needs a width per frame per topic, and
  the pages' Content-Security-Policy forbids inline styles. A tube per evening shows the same, and
  needs no script.

**Disclosed.**
- The week is the worked example's (the same lectures every day, one block an evening), and the
  three topics are made up.
- The tubes are FSRS-6's estimate with average weights, and every revision here is a success.
- How it works is 17.3 screens long at 1440 × 900 and 12.0 on a phone (15.3 and 10.7 before),
  measured by `benchmarks/scroll_flow.mjs`.
- Checked in Chromium only, at 390 × 844 and 1440 × 900, light and dark, with motion and without.

## D147. Hours that fit the exams (and a last pass, measured and rejected)

**Asked.** After D142's cramming chapter, a last revision before each exam, made explicit in the
plan and counted in the exam forecast. The owner said "yes". The last pass was then measured,
changed nothing, and was put back; the owner chose instead "Warn early on hours".

**Measured first: a last pass** (`benchmarks/last_pass.py`). The rule would have given a topic a
self-test as soon as its predicted recall *at the exam* fell under 90 %, in the last 3 to 28 days
before it, not only once it is under 90 % now. On the benchmark semester (six courses, 69 topics,
six exams within five days, FSRS-6, Sundays off, 4.5 hours of practice per exam):
- *3 to 21 days:* it never fires, at 12, 15 or 18 hours a week or with no weekly limit. The
  results are unchanged: 31, 44 and 58 of 69 topics at 90 % or more.
- *28 days:* it fires a few times and loses a topic: 43 of 69 at 15 hours, 57 at 18.
- *Why:* the self-test rule already revises each topic as it dips to 90 %, right up to its exam.
  Where topics miss, the weeks before the exams have no free block left. At 18 hours a week, and
  with no limit, the plan makes the same 197 sessions and keeps the same 58 of 69: the calendar,
  not the rule, is the limit then. The exam forecast already counts every planned self-test.

**Chosen: hours that fit the exams** (`service.hours_offer`, a card in Today's one message, D97).
- When the week's hours leave topics under the target on their exam day, Today says how many,
  and what more hours a week would keep.
- More hours are tried a block at a time, up to four blocks (6 hours with 90-minute blocks).
  Each try is the whole plan made again with those hours.
- Every step that keeps more is a button, and the fewest hours that keep the most is the primary
  one. On a plan of three courses at 6 hours a week, a week in, 21 of 34 topics end under 90 %.
  The steps read 12 at 7.5 hours, 4 at 9, and none at 10.5 (`tests/test_hours_offer.py`).
- A tap plans those hours through the budget's own route (D47).
- "Not now" waits two weeks.
- It is not shown in the plan's first week, whose questions about the week change the plan
  (D98). Nor with no weekly limit, while every topic is kept, once every exam is less than a week
  away, or beside D47's smaller budget offered from what is kept. A student who keeps few sessions
  is not asked for more hours.
- In Today's one message it comes after the question about counting use and before the
  questions that make the plan fit.

**Rejected.**
- The last pass, measured above: a rule that never fires is not worth its explanation.
- Counting exam practice in the forecast as a revision of each topic: the forecast would rise by
  assumption. A past paper samples a course, and FSRS has no way to say how much it revises each
  topic.
- One offer of the hours that keep every topic: on the plan above that is 4.5 more hours, while
  1.5 more already keep 9 topics. The steps let the student choose.
- Fewer days off as a second offer: the weekly hours are what most students can name, and the
  plan's warning already says fewer days off would help.

**Disclosed.**
- The numbers are the memory model's estimate with average weights, if every session is kept,
  and the card says so.
- Four blocks, a first week, two weeks, a week before the last exam and the message's place
  among Today's are choices, not results.
- Checked in Chromium only, at phone size and 1280px, light and dark.

## D148. Deadlines in the platform's language, and tasks typed in Italian

**Asked.** "Continue with the next improvements." Chosen from the product plan's open items
(docs/PRODUCT.md, "Moodle in languages other than English") and the limits CLAUDE.md listed:
deadlines were read from English event names only, and a task typed in one line in English or
French only, while the app speaks Italian (D34).

**Found first: whose language a deadline is in.** Moodle writes an activity's calendar event
when the activity is saved, with its name built from a language string in the language of
whoever saved it (`mod/assign/locallib.php`, `get_string('calendardue', 'assign', …)`), and its
calendar export writes that stored name as is (`calendar/export_execute.php`). So an Italian
university's export says "Relazione è in scadenza", whatever language the student reads the app
in, and one export can mix languages. Read in Moodle's source (the 4.5 branch) on 2026-11-19.

**Chosen.**
- *Moodle's own strings, eight languages* (`calendar_io._MOODLE_DEADLINES`). For each, the 4.5
  language pack's strings for an assignment's due date (`calendardue`), a personal extension
  (`calendarextension`) and a quiz's close (`quizeventcloses`), downloaded from
  download.moodle.org and read on 2026-11-19: English, French, Italian, Spanish, German,
  Portuguese, Brazilian Portuguese and Dutch. Those are the languages the syllabus reader
  already knows (D81), with Brazil's Portuguese, which Moodle keeps apart.
- *Every language on every event*, whatever the app's language, since the teacher's language
  decides. The teacher's grading date (`calendargradingdue`) and a quiz's opening
  (`quizeventopens`) are worded differently in each pack, so they match none of the patterns,
  as "is due to be graded" and "opens" did not in English.
- *A final full stop is optional*: German's due string ends with one, and an older pack or a
  name edited by hand may not.
- *The first string that matches decides.* With ordinary names no two match the same event
  (`tests/test_deadlines.py` fills every string with names that have parentheses, accents and
  another language's short words). A name made of another string's own words ("Se cierra is
  due") matches two, and then the table's order decides, English first.
- *Typed tasks in Italian* (`ai.read_task`): weekdays, months ("gen", "mag", "giu", "lug",
  "ott", "dic" short), "alle 18" and "alle 18.30", "a mezzogiorno", "a mezzanotte", "6 ore",
  "un'ora", "90 minuti", "di lavoro", "domani", "dopodomani", "oggi", "stasera", "tra 2
  settimane", "fra 3 giorni", "la settimana prossima", "prossimo martedì", "questo sabato",
  "1° dicembre"; "entro", "per", "il", "prima del", "da consegnare" join a date to the task's
  name and are taken away with it; Italian words for kinds of work ("relazione", "esercizi",
  "compito"…) do not pick a course.

**Fixed on the way** (AUDIT.md item 105). Moodle's export escapes a bare "&" in a name as
"&amp;" (`core\formatting::format_string`, read in the same source), so "Q&A sheet" arrived as a
task named "Q&amp;A sheet", and a course's short name the same. Both are now unescaped once
before they are read.

**Rejected.**
- *Strings typed from memory* or a translation of the English ones: Moodle's packs say "Se
  cierra X" in Spanish and "Termina o prazo de 'X'" in Portuguese, word orders a guess would miss.
- *Choosing the language from the student's own setting*: the event's language is the
  teacher's.
- *Requiring an event with no duration* (Moodle's deadlines start and end at the same moment):
  it would set apart events a person named "… closes", but no such event has been reported,
  and it changes how English exports are read.
- *Italian three-letter months "set" and "ago"*: both are English words ("set theory",
  "2 days ago"), as "mar" is left out for English and French already.

**Disclosed.**
- The exports in the tests are written in Moodle's shape for each language
  (`tests/test_generality.py`), not taken from a real university; a site that changed its own
  strings (Moodle allows it) is not read.
- An event a person named in one of these shapes ("Library closes", "Bibliotheek sluit") is
  taken as a deadline, as it already was in English.
- The Italian sentences were written by the developer, not a native speaker (as D34's were).

## D149. A layout pass from the owner's screenshots

**Asked.** On 2026-11-19 the owner tried the live demo in French on a laptop and a phone, and
sent screenshots: "where the paging is awkward, too many blank void empty spaces, some pads don't
separate well"; of the calendar, "this whole upper bar is annoying, it puts everything down by
its width". The defects among them are AUDIT items 106 to 110. The avatar's hair and haircuts,
asked at the same time, are a slice of their own.

**Chosen.**
- *The top bar is the sidebar's head on a laptop.* From 1100px, where the sidebar holds the
  sections, the bar's band across the page carried only the name, New task and Spark. They now
  sit at the top of the sidebar: the name and Spark on one line, New task under them, the width of
  the sidebar. The page starts at the window's top, and the calendar gains the bar's 52px. A
  phone, and a laptop page without the sidebar (setting up), keep the bar.
- *No tip line on the calendar.* D135's one-line planning tip sat above the grid and pushed it
  down. It is gone, with its styles; planning's tips stay on the tips page and Today's.
- *Today's widgets packed.* On a laptop each row of widgets was as tall as its tallest, leaving a
  gap under the others. `app.js` now lets each widget span rows of 2px for its height and the
  gap, so each column runs on; the most urgent widgets keep their places at the top. Without the
  script the grid is as before.
- *Workspace says once what a link can be*, and only while no course has one; a course without
  links is one row, its name and "+ Add a link".
- *The weekly note's "What it means for you"* is a title on its own line, not run into its
  sentence.

**Rejected.**
- *CSS masonry* (`grid-template-rows: masonry`): only behind a flag in one browser.
- *Columns* (`columns: 3`): they fill one column before the next, so the most urgent widgets
  would no longer lead across the top.
- *Moving the calendar's tip under the grid*: the grid fills the window, so it would be out of
  sight, as good as gone, and still built on every visit.
- *Hiding the top bar on every page*: a phone has no sidebar, and its bar holds the "+" and Spark.

**Not fixed.** A flashcard the owner made on the demo from a LaTeX lecture PDF ran words together
("LetGandHbe groups"). pypdf 6.21.4 read every LaTeX-like layout tried here correctly (kerned
words, a word per position, a font change at each symbol, fonts without a space), so the cause in
that file is not known; it stays under AUDIT item 99 until the file can be tried.

**Disclosed.** Checked in Chromium only, at 2000, 1440, 1280 and 1200px and a phone's size, light
and dark; the list of countries (AUDIT 109) was not tried on Windows, where it was seen.

## D150. The avatar: no line through the hair, a lower quiff, more cuts and features

**Asked.** The owner, on 2026-11-19, with screenshots of the avatar maker: "you can still see the
border of the head", "hair is too tall", then "add the fade haircut, the mullet, more trendy
haircuts and features for personalisation".

**Found first.**
- *The line was the sheen*, a white arc D115 drew over every haircut. The ink drawing (D143)
  hides it on a saved avatar, but on the maker the sheen carried every haircut's class, so the
  rule that shows the chosen cut in the preview showed it too, across the hair.
- *The swept cut stood 17 units above the head* (its crown at 6, the head's top at 23); the
  others stand 1 to 2 above.

**Chosen.**
- The sheen is gone from the drawing and the style sheet, and the swept cut's crown is at 16.
- Nine more cuts, each at the end of the list, so no saved avatar changes: a fade (a short top,
  the sides faded to the skin), a mullet (short on top and at the sides, the ears showing, long
  at the nape), curtains (a middle parting to the jaw), a French crop (a straight fringe), a
  wolf cut (shaggy layers), locs, space buns, a pixie and cornrows.
- Lashes and sleepy eyes, a slit in the brow, a smirk and lipstick; a nose ring, ear studs and
  dimples; a bandana, a bucket hat and a headband; a jacket and a turtleneck. Each drawn in the
  ink of D143, in the clothes' or the hair's colour where it has one.

**Rejected.**
- *More than one detail at a time* (earrings and a nose ring): the details are one part with one
  choice; making them a set changes how an avatar is saved, for every student. Later, if asked.
- *A second hair colour* (dyed tips, highlights): a colour per part is how the drawing is
  tinted; a second one means a second set of swatches.

**Disclosed.** The shapes are a choice of taste, drawn at the avatar's 120 units; checked in
Chromium only, light and dark, on four skin tones and four hair colours.

## D151. Mathematics in flashcards made from a PDF

**Asked.** The owner, on 2026-11-19, with two cards from their LaTeX lecture notes: "the maths
need to be properly rendered in the flashcards or else it is impossible to learn anything from
them" (AUDIT item 111).

**Chosen.**
- *A page of notes is built from pypdf's pieces* (`pdftext.maths_text`), in the order the PDF
  draws them, as notes made into cards only (`notefiles`). A piece joins the one before with a
  space where pypdf's layout reading separates those two words and never writes them together
  (the layout reading spaces words from the fonts' widths, but reads two columns across, so it
  is the judge, not the text). A piece set at most 82 % of the line's size, raised or lowered by
  12 to 70 % of it, is a superscript `^{…}` or a subscript `_{…}`; two pieces of one script are
  one. A mark drawn alone over the next sign is put on it (TeX's slash and "=" make "≠"). TeX's
  big sum, product and integral, written with letters' codes in a font without Unicode names,
  are named again. A page's number alone on its last line goes. Anything that fails gives the
  page's plain text.
- *A card draws the marks* (the `maths` filter): `R^{n}` as R with n raised, `x_{i}` lowered,
  and a superscript and a subscript on the same sign stacked (x with i and 2, a fraction's 1
  over 2, a sum's limits), never apart from their sign at a line's end. Everything else is
  escaped, and a mark left open stays as typed. A student may type the marks too.
- *The card rules*: an "=" with a variable on its left and a number, a sign or a variable on
  its right is an equation, not a term ("In dimension n = 1, …"; "Vitamin C = ascorbic acid"
  stays a term); a long statement is cut at a sentence's end past half its length, else at a
  word, never inside a mark.
- *The model writes the same marks* when it writes or checks cards (D138).

**Rejected.**
- *pypdf's layout reading alone*: it spaces words right but flattens the scripts and reads two
  columns as one line.
- *A drawing of the PDF's page on the card*: it needs a PDF renderer (a dependency to approve,
  MuPDF's licence is the AGPL) and a crop no rule finds reliably.
- *KaTeX*: it draws LaTeX, and the text from a PDF is not LaTeX; superscripts and subscripts
  cover what the reading recovers. A dependency to approve, if typed LaTeX is wanted later.
- *A program's PDF read the same way* (D90): "1^{er} octobre" would stop its dates being read.

**Disclosed.** Tried on one page made by pdfTeX, not on the owner's file (not kept) nor on
XeLaTeX, LuaLaTeX, Word or a scan; the thresholds are what that page needs, not measured on
many. pypdf can give two scripts in one piece (a sum's "n" above and "i" below as "ni").
Cards made before D151 keep their old text: they are made again from the file.

## D152. No line above a page on its first visit

**Asked.** The owner, on 2026-11-19, of the calendar's first-visit line ("Fais glisser une
séance…"): "this thing is still bothering"; and of pages in general, that a band above each
pushed it down.

**Chosen.** No section draws its first-visit line (D97) any more: Spark's tour of the section
(D141) says what it is for, once. The first visit is still recorded, so a tour left half way
does not come back. With D149's planning tip, the calendar now opens on its grid.

**Disclosed.** Without a script there is no tour, so a page opened without one no longer says
what its section is for.


## D153. Your avatar on your posts; Community among the main sections

**Asked.** The owner, on 2026-11-19, of a post in Community that showed its author's initial:
"the avatar does not pop out here"; and "community is at the very bottom it could be easier to
reach maybe from the headquarters/dashboard".

**Chosen.** When a student saves their avatar (D115), it is kept with their profile, as its flag
already was (D143): only its parts' names, each one the maker offers, and read back as letters,
digits and dashes alone, since they become class names. Wherever Community draws a person (a
post, a comment, a profile, a group, Studying now, Today's window on classmates), the avatar
they made takes the place of their initial, with the flag's badge on it; without one, the
initial on its colour, as before. A feed draws the same person once per post, so each drawing
gets its own clip path's id from a counter, not one per person.

On a laptop, Community moves from the sidebar's bottom group to the main sections, after the
calendar; the study map stays below. A phone's tab bar already had it, and Today's window on
classmates links to it.

**Rejected.** Drawing the avatar from the plan's options at each post: a post is read by other
students, whose pages have no access to the author's plan, only to their profile.

**Disclosed.** An avatar made before this change reaches Community the next time it is saved, or
when a profile is made; until then, the initial shows. Each avatar is under 4 KB of drawing
before gzip each time it is drawn (`tests/test_avatar.py`), so a feed of people with avatars is
heavier than one of initials; gzip takes much of it back, since the drawings repeat.

## D154. Setting up as one sentence; Moodle in three steps

**Asked.** The owner, on 2026-11-19, of setting up's deadlines, study time and busy times: "i
think these deserve more attention but definitely need to be made very easy to fill in so
students do not have much friction to start with, make proposals". Of the three proposed, they
chose B, the defaults as one sentence, with Moodle in three steps, and the busy-time line fixed
(it said "The next step asks about them", and no step did: AUDIT 112).

**Chosen.** Under the exams, setting up shows what the plan assumes as a few sentences, each value
underlined: "You get up at 07:30, go to bed at 22:30 and have lunch at 12:30. You study at most 2
sessions of 90 min a day. Outside your classes, you are free all the time. Your deadlines: none
yet." A value tapped opens its choices under the line (six times to get up, six to go to bed,
three lunches or none, one to four sessions, 45 to 120 minutes); one chosen closes them, and the
sentence shows it. When everything is right, going on is the one tap it was. Under the busy line,
"+ Training", "+ Work", "+ Busy" and "+ Trip to university" each open a small form: the days, and
hours already filled in (a busy time with no day chosen is none; one with days and no hours says
so); the trip is its minutes each way. Under the deadlines, "From Moodle" and "+ Type one".

From Moodle is three steps in Moodle's own words, read from Moodle 4.5's strings in the student's
language (English, French, Italian): open the export page (Calendar, then "Import or export
calendars", then "Export calendar"; or type the Moodle's address, and the page's script makes the
link to `<site>/calendar/export.php`, the same on every Moodle site); choose "All events" and
"Recent and next 60 days", then the button "Get calendar URL"; paste the link. Pasted, the link is
read at once and the page lists the deadlines it brings (`deadlines_preview`), before anything is
saved. Once a link is kept, its export page is a tap away.

Each value is a `<details>`, so it opens without a script, one at a time where the browser knows
`name`; the value shown follows the choice through CSS (`:has`). What the sentence does not show
(days off, a limit on weekly hours, exam practice, the self-tests and warm-ups, the busy times
already there) is sent back as it is. A week drawn by hand keeps its classes' typed rows under
the sentence, for a browser without scripts (D32). Setting up now offers the trip, which D98 had
left to Today's questions; those questions still come for what was not answered.

**Rejected.** A, one question at a time on cards: about eight taps to answer all three, and a
student who is fine with the defaults still pages through them. C, the week said in one line and
read by rules: fastest when the rules read it, but what they miss must be said and corrected,
and it adds a reader of free text in three languages to setting up. A link that opens Moodle's
export already filled in: Moodle's form needs a signed-in session's key, so the last click stays
the student's.

**Disclosed.** The choices are around where most students' days fall; a value set elsewhere is
added to them. Moodle's words are those of Moodle 4.5's language packs; a site that changed them,
or a Moodle in another language than the app's, shows other words. The preview reads the link
from the server, as saving it does. Without `::details-content` (browsers before Chromium 131 and
Safari 18.4), each value sits on its own line. Checked in Chromium only, at phone size with touch
and at 1280px.

## D155. Edit Today

**Asked.** The owner, on 2026-11-19, of Today on a laptop: "this page is very overwhelming i do not
feel in control". Of the three proposed, they chose B: "Edit Today", as a phone's widgets, each block
on or off, five on to start, the order kept.

**Chosen.** Today starts with five widgets: Up next, Today (the day's list), Focus, Tasks and Exams.
"Edit Today", beside the greeting, opens a page of twelve switches, one per widget, each with a line
on what it shows: the five, then On your mind, Your time and attention, Tips for today, Workspace,
This week, Flashcards and Classmates. What is saved is drawn in the page's own order, the most
urgent first, so nothing moves under a student's thumb. What asks for an answer (a session to
report, an answered self-test, the day's one message, a notice) is not a widget and always shows.
A widget turned off is not worked out when the page is drawn. "Back to the five to start" restores
them. Today's tour (D97) now shows where Today is edited, in place of the week's strip.

**Rejected.** A, three things only (what now, what today, one thing to know), with the rest in the
sections: calmer still, but the owner wanted to choose. C, one large card and a row of numbers:
each number opens a page, so the day's list and tasks are a tap further away. Dragging widgets into
another order: the proposal kept the page's order, and a grid that moves is harder to trust.

**Disclosed.** The mock-up's list of switches did not name This week or Flashcards; both start off,
like the other five, which takes the streak's strip off Today until it is turned on (Progress keeps
it). Every plan, the demo's students included, opens on the five until its student chooses.
Checked in Chromium only, at phone size in dark mode and at 1280px in light.

## D156. Themes for light and dark, and an accent

**Asked.** The owner, on 2026-11-19, of the dark pages: "propose different contrasts for dark,
maybe we can have themes for light and dark"; and of the themes proposed: "i like the themes but
i mean even for example for the doux one to allow the user to pick from a colour palette,
maintaining as primary objective to make frictionless using the app, comfortable to navigate the
sections and look at the screen, warmly welcomed on the app".

**Chosen.** Settings, Appearance keeps Automatic, Light and Dark, and adds three rows, each choice
one tap, as the rows above it:

- a light theme: Sky (the sky of the hour, D76, as before), Paper, Soft day;
- a dark theme: Night sky (as before), Calm night, Graphite, Dim, High contrast;
- an accent for both: Automatic (the sky's colour of the hour on the sky themes, D78, and each
  theme's own on the others), Blue, Teal, Green, Amber, Rose, Violet. No red: red is for exams
  and today.

Automatic switches between the two themes with the device. The themes other than the sky are flat:
the page is one colour, the cards opaque, and when both chosen are flat the sky's sheet is not
fetched. High contrast outlines each card. A theme is set on the page as `data-light`,
`data-dark` and `data-accent`; its tokens outrank the sky's on the same elements, and an accent
comes after the themes, so it wins over a theme's own.

The values (page, cards, text, secondary text, accent, text in the accent, text on the accent):

| theme | page | cards | text | secondary | accent | in the accent | on the accent |
|---|---|---|---|---|---|---|---|
| Paper | #f2f2f7 | #ffffff | #1c1c1e | #636369 | #006ae0 | #0a5fc9 | #ffffff |
| Soft day | #ebe8e3 | #f7f5f1 | #2a2824 | #6b665e | #2c64ad | #285a9c | #ffffff |
| Calm night | #10151e | #1a212d | #eef1f5 | #a9b2c1 | #2e6fd6 | #8ab4ff | #ffffff |
| Graphite | #161618 | #232326 | #f5f5f7 | #a8a8ae | #006ae0 | #4fa3ff | #ffffff |
| Dim | #1c1b19 | #262421 | #e8e3da | #aaa397 | #d9a23d | #e6b75d | #1c1b19 |
| High contrast | #000000 | #0b0b0b | #ffffff | #dcdcdc | #3d9bff | #6fb6ff | #000000 |

| accent | light: fill, text in it | dark: fill, text in it, text on it |
|---|---|---|
| Blue | #006ae0, #0a5fc9 | #006ae0, #7cb4ff, #ffffff |
| Teal | #0f766e, #0f6b64 | #2dd4bf, #5eead4, #04201c |
| Green | #15803d, #157238 | #4ade80, #86efac, #052e14 |
| Amber | #a15c07, #8f5206 | #f5b544, #f7c873, #241703 |
| Rose | #be185d, #b0164f | #f472b6, #f9a8d4, #2a0617 |
| Violet | #7c3aed, #6d28d9 | #a78bfa, #c4b5fd, #1b0f3d |

Every text keeps 4.5:1 against its page and its cards, in every theme and with every accent of its
mode, a tinted button (the accent at 12 % light, 22 % dark over a card) included; the lowest is
5.35, Paper's secondary text on its page (`tests/test_palette.py` reads the values from
style.css and checks each; it was 4.66, Soft day's, until AUDIT 273).

**Rejected.** A colour wheel for any accent: most hues fail 4.5:1 on one theme or another, and a
student would have to find one that works. A palette per theme: twelve rows for a choice most
make once. Red as an accent: it says "exam" and "now" in this app.

**Disclosed.** The theme values are those of the options page the owner chose from; the accents'
are chosen, then measured. The flat themes have opaque cards whatever the glass setting (D132). The
icon of an installed app keeps the sky's colours (D74). Checked in Chromium only, at phone size and
1280px, light and dark: Paper with Teal, Soft day, Graphite, Dim, High contrast with Violet.

## D157. The calendar, cleaner, with the day's sky beside the hours

**Asked.** The owner, on 2026-11-19, with a screenshot of Notion Calendar: "you see how this
calendar from notion is much cleaner and smoother? can we replicate this with a touch of
originality? make proposals". Of the three proposed (A, Clean; B, Timetable and plan; C, Sun
ribbon), the owner chose "A + C", and for C's bar under each day "more in a progression way like
how much you got done in the day and how many points it will give you": that bar is D158's.

**Chosen.** From A, the calm of Notion Calendar in the app's face:

- a quiet header: the month and the year of the days shown ("November 2026", or "Nov – Dec 2026"
  across two), the week's number as ISO 8601 counts it, one menu for Day, 3 Days, Week and Month,
  then the arrows and Today. D59 to D156 had a segmented control of four and the first and last
  day's dates; on a phone the header is two rows, the menu at the left of the second;
- each day as "Thu 19" on one line, today a red pill;
- each title first, in its course's ink, the time under it, smaller; a small mark before a study
  session's title says its kind: ↻ a topic coming back, ? a first self-test, ✎ deadline work, ◆
  exam practice, ✓ once reported done;
- what is over faded: a class once it began, a session once it ended, its title in the secondary
  text on a paler tint;
- a solid board with hairlines: no sky behind the grid (D73's glass stays on the rest of the app);
- the courses as switches: in the sidebar on a laptop, under the month, "On the calendar", as
  Notion Calendar lists its calendars; under the grid elsewhere, the legend's chips. A course hidden
  takes its classes, sessions and exams off the calendar on that device (kept in the browser, as
  the view is); it is matched by name, so two courses that share a colour are told apart.

From C:

- a ribbon beside the hours, the sky of each hour of today (`service.sun_hours`, the day's
  position of D76 at every hour; the sky's first light at that position): indigo at night, gold
  at sunrise, blue by day, orange then violet at sunset;
- the line of now in the accent of the hour (D78) with a sun while the sun is up and a moon after,
  and the line faint across the other days, as Notion Calendar draws it;
- a moon where the study window ends: no session is planned after it.

A title is 40 % of its course's colour and 60 % of the text. Over every course colour, at a
session's tint and a lecture's, in every theme of D156 and the two before them, it reads at 4.5:1
or more, and so does a past title; the lowest is 4.78, an exam's title on its red in Dim
(`tests/test_calendar_clean.py`; it was 4.77, a past class on Soft day, until AUDIT 273). The label of now is white on the accent of its hour, 4.8:1 by
construction (D78).

**Rejected.** A's 55 % of the course's colour, as proposed: 3.78:1 for an amber session on Soft
day's cards (D156 came after the proposal). D78's accent for the ribbon: it stays between blue and
purple all day, so the morning would not be gold; the ribbon has no text, so the sky's lighter
first light is used. Fading what is over with opacity: its title fell under 4.5:1. B's free time
drawn as bands: not chosen. The legend kept under the grid on a laptop: the sidebar has the room
and lists the courses already.

**Disclosed.** The ribbon is today's sky drawn beside every day shown, for the time zone's main
city (D76). The kinds' marks are a choice; a session's kind is still said in full in its popover.
The courses hidden are kept on the device only. Checked in Chromium only, at 1440 × 900, 1280 ×
800 and phone size, light and dark.

## D158. Points for a session, and its proof of work

**Asked.** The owner, on 2026-11-19, of option C's bar under each day (D157): "more in a
progression way like how much you got done in the day and how many points it will give you if
you do it (like a study session, and you get those points if you post what you did and your
peers validate it like a proof of work, on top of an inherent bonus for completing it (because a
lazy student could simply say they studied even if they have not))".

**Chosen.** Each study session of the plan is worth points:

- 10 for doing it, on the student's word: any answer but Skipped (D25's recall answers
  included, "Nothing" too: the session happened);
- 20 more for its proof: a session post that says what was done (its note, or its line for
  anyone) or shows it (a photo), vouched for by at least one other student. A post logged from
  the session (timed with Focus, or shared from the calendar) names it; one logged by hand goes to
  the first session of its day and course not yet proven. A proven session counts as done for
  its points.

Vouching is D141's mark on a new kind of post: a reader who can see the post (its followers or
everyone, as it was shared) taps Vouch, "I believe this session happened: my word is its proof",
and can take it back; not on one's own posts, not without a handle, not on a post that says or
shows nothing (minutes alone prove nothing), and someone blocked either way is not counted. The
author sees "Vouched for by 1 classmate". The points are the student's own: no one else sees them,
and there is no ranking.

On the calendar, under each day's name, a slim bar fills with the points the day's sessions gave
against what they can give; beside each session's time, "+10" while it is to do, then what it
gave. Its popover says why and offers "Share what you did", which opens the diary's form on that
session (its course, its length, its day): saving it reports the session done, and posts it.

**Rejected.** Points for minutes: the plan sets a session's length, and a longer one is no more
proof. Points without a report: D44 counts an unreported session as done for the plan, but points
ask for the student's word. A proof from any reaction (D108): a reaction says "nice", not "I
believe it". Two vouches: a first class of the pilot may have few classmates on the app. A public
score or a ranking: the stakes (D128) and the study network (D16) are about the work, not about
beating others; a ranking invites collusion and shame.

**Disclosed.** A vouch is a classmate's word, not a check: two friends can vouch for each other's
sessions that never happened, and a post's words or photo can be borrowed. It raises the cost of
claiming a session, it does not prove it. The 10 and 20 are choices, not measured; whether points
bring more sessions, or more honest reports, is for the pilot. A post logged by hand on a day
without a session of its course proves nothing. Checked in Chromium only, at 1440 × 900 and phone
size, light and dark.

## D159. The new-task sheet's own day and time, and "Other…" in its courses

**Asked.** The owner, on 2026-11-19, with screenshots of the new-task sheet in Chromium on
Windows, dark: the system's picker for the due date, grey and unlike the app, "ugly"; and the
list of courses under the course field, '"other:" option please'.

**Chosen.**

- On a computer, the field's own calendar button is hidden and a button beside the field opens
  the app's month: the days as round buttons, Monday first, today ringed, the chosen day in the
  accent, the days before today not offered, arrows for the months; under it the usual times
  (09:00, 12:00, 14:00, 18:00, 23:59) as chips. A day keeps the time chosen, or takes 23:59, as
  the shortcuts do; a time closes the month. The field stays the form's own: it can be typed in,
  and the shortcuts (Tomorrow, In 3 days…) stay under it. On a touch screen the phone's own wheel
  opens on a tap, as before, and the button is not shown.
- The course is a list: "No course", the plan's courses, then "Other…", whose field shows when it
  is chosen and is focused; a course read from the typed line is picked in the list, or typed
  under "Other…" when it is not one of the plan's. A course typed under "Other…" wins over the one
  picked, as on the share forms (D141), and "Other…" with nothing typed is no course
  (`forms.chosen_course`). Without the script both show, the field labelled "Another course".

**Rejected.** A date library: the app has no build step and loads nothing it does not ship.
Splitting the date and the time into two system fields: each still opens the system's picker.
Chips of every course instead of a list: seven long names took three rows of the sheet on a phone.

**Disclosed.** The month and the times were checked in Chromium only, at 1280px dark and phone size
light. The rule that hides the field's own button is WebKit's and Chromium's; Firefox and Safari
were not tried, and may show their own button beside the app's. The times are a choice.

## D160. A picture for each study tip, and shorter tip cards

**Asked.** The owner, on 2026-11-19, of the tips page: "let's start working on the thumbnails for
the studies like i mentioned earlier, make proposals" (the streamlining with icons and figures
deferred earlier). Of three options (A, the study's own number drawn; B, a small scene of the
advice; C, the source at a glance), the owner chose "a mix of A and B, especially B".

**Chosen.** Each of the 26 tips has a picture on a soft tile beside it: a line drawing of what the
advice asks (a checklist ticked off, a calendar with a clock and a place, days in a row with one
missed, a cup with steam and a clock…), in the weight of the app's icons (D139), the accent on the
part that matters (`web/thumbs.py`, drawn inline by the server, classes only). Under the drawing,
A's part: the study's number where its text gives one, "138 studies", "94 tests", "18 to 254
days", in the page's language (`tips.FIGURES`, `service.tip_figure`). Fourteen tips have one.
Eleven do not because their text gives no count (a review, a laboratory study, a study in cells);
the mindset tip gives two meta-analyses, which one number would misrepresent.

The card is shorter: the label, the advice and its evidence stay in view; the limits, what the app
does about it and the sources fold under "Limits, in this app, sources", which opens without a
script. On a laptop the topic's page is wider (72rem) and its tips two to a row.

**Rejected.** Pictures from a stock set: none says what each tip asks. C's source cards: the owner
chose A and B. Shortening the evidence itself: each line was written under the tips' rules (D62),
and a shorter version would need the same review in three languages.

**Disclosed.** The drawings are a matter of taste, and a drawing can only suggest the advice; the
words carry it. Every number under a picture is checked against its tip's own text
(`tests/test_tip_pictures.py`). Folding the limits puts them one tap away, where before they were
read with the rest. Checked in Chromium only, at 1440px light and dark and at phone size.

## D161. Settings as a dashboard

**Asked.** The owner, on 2026-11-19, of Settings' six rows: "maybe we can have everything open as a
dashboard here too?" Of three options (A, six cards with their values; B, everything open with an
index; C, each part as a sentence), the owner chose A.

**Chosen.** Settings is six cards, three to a row on a laptop, two on a tablet, one on a phone. Each
keeps its head (its picture, its name, what it holds), now with "Change ›", the link to its own page
as before (D103), and under it what the part is set to, in two to four lines
(`service.settings_overview`, read from the values its page shows):

- Your week: the study hours, the most a week, the days off, the busy times;
- Exams and deadlines: the next two exams with their dates, the deadlines to do, where the
  timetable comes from;
- Keep your plan (or Your account): the address and whether it is confirmed, the passkeys, the
  recovery code;
- Reminders and the app: on or off and on how many devices, how long before a session;
- Language and appearance: the language, Automatic, Light or Dark, the two themes, the accent;
- AI and your data: AI on or off (or not on this server), whether what you use is counted, the
  tips shown or hidden.

Nothing is changed on the dashboard: each part still saves on its own page, so saving works as
before. The old anchors still lead to their part (D103).

**Rejected.** B, every form open on one page: the longest page of the app, with six forms that save
separately. C, sentences: the owner chose A; passkeys and data read poorly as a sentence.

**Disclosed.** The lines are a summary: a part's page has more (the busy times one by one, every
exam, motion and glass). Whether the app is installed on the phone is not known to the server, so it
is not shown. Checked in Chromium only, at 1440 and 1280px light and dark and at phone size.

## D162. The list and its context

**Asked.** The owner, on 2026-11-19, of pages that "leave a lot of empty room" on a laptop. Of
three options drawn on Tasks ("Calmer App Options", part 4: A, the list and its context; B, a wider
page with cards in a grid; C, a detail panel beside the list), the owner chose A, for the list
pages: Tasks, Courses, Flashcards and Community.

**Chosen.** On a wide screen each of the four pages has two columns: its own list on the left, at
about the width the page had (752px at 1440px), and on the right, in the room the centred column
left empty, what helps act on it. On a phone the right column follows the list.

- Tasks: the open tasks and the done ones; beside them, this week's time for tasks, done of
  planned, and the next one (`service.task_week`: the plan's task sessions from Monday to Sunday
  in the plan's time zone; past ones count as done unless reported skipped, as a task's own
  progress counts them), then the learning platform (its link in place and how many deadlines it
  brought, Open Moodle; the link's error; or how to paste one), then the page's tip (D135).
- Courses: the courses; beside them, importing the semester's program and the class's link (D104).
- Flashcards: the decks and a course's cards; beside them, cards from notes (D134), the tip and a
  new card. The empty list no longer says "above".
- Community: the feed; beside it, the study map's card and Studying now (D108) as before, and on a
  wide screen the student's groups with their week and up to three people at their university
  they neither follow nor asked to, same programme and year first
  (`service.community_context`, `social.classmates`). Its column comes first in the page, so a
  phone keeps Studying now above the feed as it was; on a phone the groups and classmates stay on
  the Groups tab and People, and the feed comes sooner.

The page widens to 70rem from 960px; the side column is 15 to 19rem. The two columns are a grid
whose areas place them, so Community's order in the page does not decide where its column shows.

**Rejected.** B for these pages: more cards per row suits the tips (D160) and Settings (D161), but a
list read from top to bottom loses its order across columns. C: the owner chose A; a panel that is
empty until something is chosen leaves the room empty most of the time. Showing the context column
only from 1200px, where the list keeps 580px beside the sidebar: the page jumped from two columns
at 1099px to one at 1100px, when the sidebar appears; from 960px the list is about 480px at 1100px,
narrow but wider than a phone.

**Disclosed.** On Community the side column comes before the feed in the page, so on a laptop a
keyboard reaches Studying now and the groups before the feed, as a phone always did. This week's
time for tasks counts sessions the plan has moved to its past; a session whose time has gone by
but which the plan has not yet read again counts as planned, not done. Checked in Chromium only,
at phone size and at 1000, 1100 and 1440px, light and dark.

## D163. Moodle within reach

**Asked.** The owner, on 2026-11-19: "the moodle input should be accessible so one can check
their study materials, make proposals". Of three options ("Finishing Choices", part 1: A,
buttons where they are needed; B, one Moodle page; C, the materials inside the app), the owner
chose A.

**Chosen.** Each course's page has an "On Moodle" card. Once the course is linked, it holds
four tiles: the course page, all its materials, its assignments and the student's grades, each
opening on Moodle in another tab. Before that, "Find it on Moodle" opens Moodle's own course
search with the course's name, and a field takes the course's address pasted back. The same
field takes the site alone (`moodle.example.edu`), which is kept as the student's Moodle so the
search can be offered. The focus screen shows the running course's materials and page; the
sidebar and You have a Moodle row (the dashboard, or all courses, once the site is known; before
that, Settings' Moodle in three steps, D154). Today's "Open Moodle" (D140) and the Tasks column
(D162) now use the same site.

The site is the one given, else the one of the deadlines' calendar link (D92), else a linked
course's (`service.moodle_site`). The four pages are Moodle's standard addresses with the
course's number: `course/view.php`, `course/resources.php`, `mod/assign/index.php` and
`grade/report/user/index.php`, each taking the course as `id`, as Moodle 4.5's own files read
it (checked in its source, MOODLE_405_STABLE). The app builds every address from the site and
the number; the text pasted is only read for those two. A file's or an activity's page
(`mod/resource/view.php?id=…`) is refused: its number is not the course's.

**Rejected.** B as the only way in: a page a student has to remember to visit, when the need
comes on a course or in a session. C, files listed inside the app: it means holding a key that
reads the student's whole Moodle, and D92 keeps sign-in out until a university agrees. Reading
the course's number from the calendar export: Moodle 4.5's export (`calendar/export_execute.php`)
writes each event's course as its short name (`CATEGORIES`), never its number or address, so the
student pastes it once.

**Disclosed.** Not tried on a real university's Moodle: the addresses come from Moodle 4.5's
source, and a site that changed its pages or put Moodle behind another sign-in may answer
differently. On the focus screen the materials open in another tab, which the focus clock counts
as time away (D17), as any other tab: whether reading the course's own materials should count is
the owner's to decide. Checked in Chromium only, at phone size and 1280px, light and dark.

## D164. A cover for each tip

**Asked.** The owner, on 2026-11-19, sent screenshots of the tips on their phone, "what i think
should be done properly in terms of graphics and ideas for the thumbnails". Of three options
("Finishing Choices", part 2: A, a cover strip with the drawing and the number; B, the number as
the headline; C, illustrated covers), the owner chose C.

**Chosen.** Each of the 26 tips has a small scene across the top of its card, of what its advice
asks: a book faded beside a card asked and ticked (test yourself), a week of tiles with sessions
spread and growing arcs between them (spacing), seven nights of the same sleep (keep it regular),
a list with its last item drawn into a calendar's slot (write down what is left), a balance at
rest (a mindset alone did little for grades), and so on (`web/covers.py`). The scenes are filled
shapes in the theme's classes only, the accent the student chose (D156) and the card's surface, so
they follow light, dark and every accent, and keep the Content-Security-Policy. A scene keeps its
proportions, centred, at most 148px tall; where the card is wider, the accent's faint ground fills
the sides. The text then runs the card's full width under it, two cards to a row on a laptop as
before. A study's number, where the tip's text gives one (`tips.FIGURES`, D160), is the cover's
caption in its own band under the scene: translated, never drawn in the picture, never over it.
D160's line drawings and their 68px tile are gone (`web/thumbs.py`).

**Rejected.** A, the strip with D160's drawings made larger: the owner chose C. B, the number
alone: tips without a number would have kept almost no picture. The number laid over the scene's
corner, as first built: it covered the drawing ("128 experiments" over the gift, "18 to 254
days" over the last days), so it has its own band.

**Disclosed.** The scenes are a matter of taste, drawn by hand in this repository; each was
checked against its tip's advice, not with students. The number's band makes a cover with a
number about 28px taller than one without. Checked in Chromium only, at phone size and two laptop
sizes, light and dark, with the default accent and amber.

## D165. Edit Today: each switch with its picture, and saved as it is flipped

**Asked.** The owner, on 2026-11-20, with a screenshot of Edit Today: "icons here too? our
absolute most important pillar is frictionless and ease of use for the app anywhere we can".

**Chosen.** Each row of Edit Today shows the picture its widget's head shows on Today, on the
same soft tile as You's rows (D139), so a switch and the widget it turns on look alike
(`service.TODAY_PICTURES`, in `today_widgets_view`). Two heads shared a picture with another
widget, so they changed on Today too: Up next is a target (it was the stopwatch, Focus's) and On
your mind a page with a pencil (it was the list, Tasks'); no two widgets now look alike.

Each switch is saved the moment it is flipped (`data-autosave`, `ui.js`): the form is sent in the
background, "Saved." says so under the list, and a failure says "That did not work. Try again."
Saves are sent one after another, so the last flip is the one kept. Done stays and goes back to
Today; without a script it is still what saves the page.

The owner's pillar is written in CLAUDE.md's conventions, so that it weighs on every slice: fewer
steps, nothing to confirm that need not be.

**Rejected.** Pictures of their own for the switches: a switch then looks like nothing on Today,
and the student has to learn two pictures for one thing. Saving the whole page on Done only, as
D155 did: a student who flips a switch and leaves with the back arrow or the tab bar lost the
change. A toast for each save: a flip is small, and a toast over the page for each would be
louder than the change; one quiet line is enough.

**Disclosed.** A student who flips switches and leaves before the answer comes back may lose the
last flip; the line says "Saved." only once the server has answered. Checked in Chromium only, at
phone size (dark, French) and 1280px (light): a switch flipped, the page reloaded, the switch as
left.

## D167. Lighter pages: the diary's older weeks and a course's page

**Asked.** The owner, on 2026-11-20, with screenshots on their phone. Of the diary on Progress:
"what is that list crap": its older weeks were six folds on the page's background, under them
a second "Last week" (the weekly review) that read as part of the same list. Of a course's page:
"heavy heavy heavy to watch and scroll through": every week showed all its topics and links,
and the exam's settings, the credits and the form to add a link were always open.

**Chosen.** On Progress, the diary's weeks still open (this week and the last, or the latest)
show their sessions as before; the older weeks are one card, "Earlier weeks", a row each with
its plant, its name and its sum, opening in place, the chevron at the row's end as in the app's
other lists. The weekly review comes before the diary, as "Last week, in review".

On a course's page each week is one row: its name, where it stands, its recall as a number and
its topics on one line; its readings and what to do with it (cards, links, explaining it) open
in place, and this week opens by itself. The exam shows its date; its settings fold under
"Change" and are saved as each field changes (`data-autosave`, D165), the button kept only where
scripts do not run (`<noscript>`). Stopping the course's plan is its own button under them,
never a switch that a stray tap would save. The credits, once known, fold under a row that says
them, and are saved as typed. Adding a link is one row until it is wanted. Sharing notes,
explaining an idea and classmates' notes are buttons in the material card, not a line on the
page's background.

**Rejected.** Taking the older weeks off Progress to a page of their own: one more page to find,
for a list a student opens rarely but expects to find there. A summary of the exam's settings
in its closed row: saved in the background, it would show the old values until the page is
opened again. Keeping "Save and plan" beside fields saved as they change: two ways to do one
thing.

**Disclosed.** Measured in Chromium at an iPhone 13's size on the demo's @alex (scrollHeight):
a course's page went from 3,926 to 3,046 pixels, 5.9 to 4.6 screens; Progress with "More detail"
open went from 8,292 to 8,421, a little longer, the older weeks' card having a title and two
lines a row: the diary is tidier, not shorter. Checked by eye in Chromium only, at phone size,
dark and French. A field of the exam changed and left before the server answers may be lost, as
on Edit Today (D165).

## D168. The tips' covers, drawn again with care

**Asked.** The owner, on 2026-11-20, of D164's covers, with screenshots of nine: "these drawing
could be done better", "these too", "this also", "same", "idem", and of the caffeine cover's sun:
"bro just pay attention when you make these drawings it's not that hard to draw a sun with all
its beams am i wrong?" (AUDIT 114).

**Chosen.** All 26 covers are drawn again as small illustrations rather than diagrams: whole
objects in filled colours (paper, wood, a yellow sun, green leaves, pink for the brain and a
neuron, the student's accent for what the advice is about), each shaded by a darker tone of its
own colour and set on a soft shadow, with soft rounds of the accent behind for depth, and no
outlines. The things in a scene keep their colours in light and dark, as an illustration's do;
the ground, the shadows and what stands on the ground (a flag's pole, a screen's legs, a
calendar's rings) follow the theme. Pieces drawn in several scenes are drawn once (`_sun`,
`_moon`, `_star`, `_sheet`, `_calendar`, `_pencil`, `_person`, `_plant`…), so a sun always has
its eight beams. The scenes say the same things as D164's, more plainly: a classroom of
students at their desks, you among them; a bed with someone asleep and the day's books on the
nightstand; a signpost where a path splits; a mountain climbed with its flag. Every cover was
drawn at three times its size in light and dark and looked at one by one before it was kept;
five were drawn a third time (the classroom, the neuron, the book's light, the signpost's grass,
the bar of effort).

**Rejected.** Pictures from a library of illustrations: none is shipped, and adding one is a
dependency the owner has not chosen; and their scenes would not say what each tip says. Raster
images: they would not follow the student's accent or dark mode.

**Disclosed.** The covers are a matter of taste, drawn by hand in this repository and checked by
eye against each tip's advice, not with students. Checked in Chromium only, at 520px wide (twice
the pixels), light and dark, with the default accent.

## D166. Fractions and limits from LaTeX notes, read from where they are drawn

**Asked.** The owner, on 2026-11-20, with a card made from their notes: "we still have not fixed
the latex rendering in the flashcards?" (AUDIT 115).

**Chosen.** A PDF of notes is read from where each piece of text is drawn: pypdf's layout
reading already works out each operation's start, end, baseline and size
(`recurse_to_target_op`), and keeps them only for itself; `pdftext._runs` asks it for them. Then:

- a gap wider than 0.15 of the size is a space, whatever made the PDF, so words never depend on
  pypdf's guess (D151 borrowed its layout reading's spaces);
- a thin horizontal line the page draws (a stroke, or a box under 1.5 points tall), with text
  just above and just below it, each alone on its baseline, is a fraction,
  `\frac{numerator}{denominator}`, inline or displayed, the narrowest first so that one inside
  another is read first; a rule wider than 0.45 of the page, rules sharing their ends (a table),
  an overline and an underline (text runs on beside them) are not;
- a smaller piece beside a sign, raised or lowered, is its script as before, and one drawn in
  several pieces stays one; under "lim", "max", "sup", a sum or a product, it is its limit;
- TeX's big signs, whose fonts carry no Unicode names, are named: the sum, product and integral
  (D151) and now the big delimiters `\left(` … `\right)` at their four sizes; they sit on the
  baseline of what follows them, as they hang from their top;
- a prime stays with what it marks, however high it is set.

A card draws `\frac{a}{b}` as a fraction, its numerator over a rule over its denominator, a
fraction inside another too (`_maths`); a long statement is never cut inside one (`_trim`). A
map's colon or an arrow between a variable and mathematics makes no card ("Recall that a
function f : (a, b) → R" was one), as an "=" did not since D151. Anything that fails, or a pypdf
whose layout reading changed, falls back to D151's reading.

**Rejected.** Reading the content stream and decoding each font in this repository: pypdf
already does both, and a second decoder is a second place for a font to be read wrongly.
Pinning pypdf to one version for its internal function: the extra already allows 6.x, and the
fall-back keeps the app working if a later 6.x moves it. Drawing the mathematics with a
library (MathJax, KaTeX): a dependency the owner has not chosen, and scripts the cards do not
need; superscripts, subscripts and fractions in HTML and CSS cover what the notes hold.

**Disclosed.** Tried on pages set by pdfTeX 1.40.25, LuaTeX and dvipdfmx here
(`tests/data/latex-fractions.tex`), not on the owner's file: its run-together words were not
reproduced, and whether this reading separates them is for the owner to try. The rule for a
fraction is a choice measured on those pages; a table of one column with a single rule above and
below a row could still be read as a fraction. Roots, matrices and accents drawn as lines (an
overline's bar) are not read; a root's sign is named, not its extent. Relies on a module of pypdf
that is not its public interface (tested with 6.21.4), with D151's reading behind it.

## D169. Focus as one sentence

**Asked.** The owner, on 2026-11-20: "the focus page is a bit ugly, any suggestions? i want it to
be welcoming and empowering for a student". Of three proposals on a page of mock-ups (A, a ring
and one gesture; B, the sentence the student chooses; C, the quiet room with others), the owner
chose B: "i like B".

**Chosen.** Before a session, Focus is one sentence the student writes by tapping its words, as
setting up is (D154): "I test myself on *Advanced Statistics* for *1 h 30*." The verb follows the
plan's session (a self-test, exam practice, a task, or plain study); the course is the plan's
session's first, then the other courses, then "Other…", which opens a field; the length is one
of the lengths offered (D67). One button, "Let's go", starts it; the session's stakes (D128) are
under it. Choosing another course than the plan's starts a session of its own, not the plan's.
Under the sentence: what staying earns for the length chosen (the first two rewards and the
length, D67), each length's list in the page and the chosen one shown through CSS; today's
minutes and the streak (as Progress counts them, `service.focus_day`); the tip for the session
as one row, its research opening in place (`why_row`); and one list for the rest: a session
logged by hand, the study map, the flashcards, the tips. Each word is a `<details>`, so the page
works without a script.

**Rejected.** A (the ring before the session): calmer, but the course and the length still
needed a second control. C (the room with others): a page that shows an empty room to a student
who follows nobody. Keeping "Or something else" as a second form: two ways to start, the
confusion the owner's screenshot showed.

**Disclosed.** The rewards shown are those of D67, unchanged; the verbs are the app's words for
each kind of session. Checked in Chromium only, at phone size, dark and French; without `:has`
the "Other…" field always shows and the default length's rewards stay shown.


## D170. Spark's tour for a new student

**Asked.** The owner, on 2026-11-20, after making a plan with an account and their own
timetable: "i received no tutorial upon initialising with my own account and inputting my own
calendar" (AUDIT 116).

**Chosen.** The tours wait for a first run (D107) to reach Today, then show as for anyone: Today's
on the first visit after the sharing step, with Spark's line about the first day beside it, and
each section's the first time it is opened. While the first run's steps are ahead, no tour shows
and a section opened is not recorded as visited (`service._touring`), so its tour is kept for
later. The first run's end no longer marks Today's tour as seen.

**Rejected.** Showing the tours only once the first run ends: it ends with the question about
reminders after the first session, which a student who does not study on day one never reaches,
so they would still have no tour. Spark's line alone, as D107 had it: one sentence does not show
where the calendar, the courses or the flashcards are.

**Disclosed.** `benchmarks/screen_load.mjs`: a new student's first Today opened 0 steps of Spark's
tour before, 3 after. Plans whose tours were spent unseen before D170 do not get them back by
themselves: Settings, Appearance, Spark's tour, Show it again. Checked in Chromium only.

## D171. Today as one thing

**Asked.** The owner, on 2026-11-20, with a screenshot of Today on a laptop: "i think it could take
on the whole space, and for some reason it still feels overwhelming, any ideas?". The screenshot
had three buttons that start the same focus session (Up next, the Focus widget, the first day's
card), and the page stopped at 1160 px whatever the window. Of three layouts on
a page of mock-ups (A, one thing: the next step as a band, the day as a strip, three quiet tiles;
B, the day as a column of hours; C, a calm grid of equal tiles), the owner chose A, "keeping the
playfulness of icons and colours to draw attention where it is needed" ("sí facciamo A, ma
manteniamo la giocosita' di icone e colori per attirare l'attenzione dove serve").

**Chosen.** Today takes the window's width, up to 1680 px. The next step is one band across the
page, in its course's colour with the target's picture: the kind and time, the course large, its
week, one button (Start focus), "Study something else" beside it; how to do it and why now fold
under "How, and why now"; what is at stake (D128) stands beside it as two numbers, the day the topic
stays above 90 % until if recalled now and the days to the exam. On a plan's first day the band is
the first day's short session (D106, D107), with "Not now", and the first planned session's day
beside it. What asks for an answer runs across under it. The day is one strip of time across the
page from the hour before getting up to the hour after bed, each class, session and busy time where
it falls in its course's colour, a red line at now (`service.day_strip`; on a phone the same items
as a list). Then the widgets three by three, Exams, Tasks and On your mind to start: Focus is no
longer among the five a plan starts with, since the band starts any session; a student who chose
keeps their choice. What does not fit in the plan is one card, "N things do not fit in the plan",
its lines folded under it, the week's hours a tap away (AUDIT 117). Each item of the strip is
placed by whole-percent classes, as the page's Content-Security-Policy allows no style attribute.

**Rejected.** B (the day as a column): close to the calendar, and empty on a day without classes.
C (equal tiles): tidier, but still six places for the eye to go. Keeping "Coming up" under the day:
the band names the next session and the calendar the rest, a tap away. A strip on a phone: at 360
px a fourteen-hour day gives a class about forty pixels.

**Disclosed.** `benchmarks/screen_load.mjs` at a phone's size, on main before and after: a new
student's Today 309 words and 33 controls over 3.0 screens before, 178 words and 25 controls over
2.1 screens after; @alex's 352 words, 41 controls and 3.6 screens before, 213, 33 and 2.6 after; the
taps to Today (10) and to a first session saved (16) are unchanged. The strip's labels are cut short
when a block is narrow; the full words are on the calendar. Checked in Chromium only, at 1600 and
1280 px and phone size, light and dark, in French.

## D172. Busy times, flexible

**Asked.** The owner, on 2026-11-20, with a screenshot of setting up's busy times, the system's
grey list of times open under a field: "could be done better", then "also one may have more jobs
and shifts so it needs to be more flexible".

**Chosen.** Each busy time added in setting up's sentence (training, work, busy) holds up to four
shifts (`service.QUICK_SHIFTS`), each its own days and hours: the first under the busy time's
name, each next one folded under the one before as "Other days, other hours", with a name of its
own if it is another job. A shift that ends earlier than it starts is a night shift and ends the
next morning, as the calendar's rows always did (`calendar_io.busy_from_table`); the sentence says
"(the next day)" beside it, and the panel says so before it is filled. One that ends when it starts
is refused with its name ("Training: it ends when it starts"), where it was a whole day taken. On
a computer, every time-of-day field (setting up, Settings, the questions about the week, the day's
hours) becomes a text field with the app's own clock under it: the day's hours six by four, then
the quarters, as chips, as the new-task sheet's times are (D159); typing still works ("1830" is
read as 18:30), and a phone keeps its own wheel.

**Rejected.** A row per shift with a day each, as Settings' typed rows are: seven rows for a job of
seven days. A list that grows by script alone: without it a second shift could not be given, where
folds work everywhere. Overriding the phone's wheel: it is the phone's own, and large enough.

**Disclosed.** Four shifts per busy time is a choice; more are added in Settings. The clock opens
under its field and pushes what follows down: floating over the page, it was drawn under the
sentence's later lines. Checked in Chromium only, at 1280 px with a mouse and at phone size with
touch, light and dark, in French.

## D173. Busy times in Settings, as in setting up

**Asked.** The owner, on 2026-11-20, after D172: "ok, intanto fai gli orari impegnati anche nelle
impostazioni" (do the busy times in Settings too).

**Chosen.** Settings' "When you are not free" shows each weekly busy time as one row that says it,
"Bar · Mon, Wed · 18:00–22:00", a night shift with "(the next day)"; tapped, it opens to its name,
kind, days as chips, hours with the app's clock (D172) and Remove (`service.busy_groups`: the days of
one name, kind and hours together, in the week's order). A day on a date is a row of its own. New
ones are added below with their shifts, as in setting up (`_busy_quick.html`, shared), and "One day
only" adds a day on a date; a week drawn by hand (D32) adds a class a week as one card, so its
classes can still be typed without a script. On saving, each card goes back to one row a day
(`forms.weekly_busy`); one that ends when it starts is refused, as in setting up.

**Rejected.** The rows of D103, one a day under "Type them instead", which D172 left: seven rows for
a shift of seven days, and a day's change in one place only. Cards always open: three busy times
filled a phone's screen four times over (the owner on D167's pages: "heavy to scroll through").

**Disclosed.** Busy times of the same name and hours on several days become one card; the same name
with other hours stays a card of its own. Saved with the page's button, as the rest of the week's
settings. Checked in Chromium only, at 1280 px and phone size, light and dark, in French.

## D174. A course's materials, from where its teacher keeps them

**Asked.** The owner, on 2026-11-20: "a most important thing is connection and download of
materials from official moodle because not all courses are managed the same way by teachers so it
will need to be handled situation by situation"; then, with six of their courses' pages saved from
their university's Moodle, one course's site kept by its teacher and another's reading list in a
shared document: "comincia" (start the first phase of the plan they chose).

**Found.** Their university's Moodle, asked through its public `tool_mobile_get_public_config`
(no sign-in), has web services and the mobile service on, and signs students in through a federation
(Shibboleth), Microsoft (OpenID Connect) or a form of its own. Through the federation, Moodle hands
the sign-in's key to its own app only: `admin/tool/mobile/launch.php` sends it to the
`moodlemobile://` scheme, which a site forces by default (read in Moodle 4.5's source). The six
courses kept their materials six ways: sections by kind with numbered files ("L3." under Lectures,
"3. … SOLVED" under Tutorials, a mock exam under Exams); a section per session, two of them named
without their number after the sixth; subsections, one dated ("Session 1 (18 Nov.)"); one link to
the teacher's site, whose programme is a table of dated classes with each one's exercises; a reading
list, week by week with its dates, most references' addresses written as text; nothing at all. None
offered Moodle's "Download course content".

**Chosen.** Materials, on each course's page: the student saves the course's page from Moodle
(Ctrl+S, "Web page, HTML only") and chooses the file, or pastes the address of the teacher's site or
of a shared document, which the server reads (a public page only, through the calendar's checks
against private addresses, `sources.fetch_page`; a Google Docs link through its HTML export).
`coursepages` reads the page: Moodle's sections and subsections in order, each activity's kind, name
and address (forums, assignments, feedback, external tools and grades left out); any other page's
headings, table rows and short lines, each link under the week, class or day written last, an
address written in the text a link too, named by the reference before it. An item is placed by its
section's day or week first (a weekly course names its sections by their dates), else by its own
number ("L3.", "Lecture 3", "Tutorial 3", "3. …", "Econ_AI_03"), else by its section's ("Session 3");
sessions named without a number after numbered ones go on counting; what names an exam, a mock or a
quiz is exam practice; the rest is for the whole course. `syllabus.place` puts each placed item on a
teaching week of the timetable, as a program's topics are (D81, D90). The items are kept as the
course's links (D88), with their kind, section and page: each week of the course's page lists its
own, the focus screen this week's beside the clock, Today's links this week's first. Each moves to
another week or shelf with one choice, saved as it is made (D165), or is removed; the same page read
again replaces what it gave and keeps what was moved. A Moodle page also links the course to its
page there (D163); a Moodle address alone links it and says to save the page, since Moodle shows a
course only after its own sign-in.

**Rejected.** Signing in to Moodle for the student: their password would be held by the app (D92),
and the mobile service's key is handed to Moodle's own app only; an agreement with the university is
the way to that (the owner's choice, still open). A script or a browser extension run on Moodle's
pages to download the files: code of ours inside the university's site, with the student's session.
Downloading and keeping the files: they are the teachers', and they open where they live. Spreading
items without a number over the weeks, as a program's list is (D81): a book or a syllabus is the
whole course's, not a week's.

**Disclosed.** Saving a page is a computer's step: a phone's browser saves pages poorly. The rules
place a tutorial with the lecture of its number, and two lectures a week put L1 and L2 in one week.
Tried on the owner's six course pages, the teacher's site and the reading list (none in the
repository): every item landed where its page puts it once four shapes were added to the rules
(sessions without their number, addresses written as text, a lone address under its reference, a
class's date in brackets). The tests and `tests/test_generality.py` use pages written for them in
those shapes and in Italian, German, French and Spanish ones. Moodle 4's markup was read from one
university's pages (subsections included); Moodle 3's names (`instancename`) are read too but were
not tried on a real page. A Google Doc is read only when shared with a link. A teacher's site saved
as a file loses its relative links, said with their count; its address keeps them. Only names and
addresses are kept, never the page. Checked in Chromium only, at 1280 px and phone size, light and
dark.

## D175. Connections, and the Moodle calendar link kept sealed

**Asked.** The owner, on 2026-11-20, after D174: "ok, intanto fai la D175", the second half of the
first phase they chose: one page for every link the app keeps with the outside, Moodle's calendar
link kept as a secret, and the login case of the student's Moodle recognised.

**Chosen.** Connections (`/p/<plan>/connections`, under You): Moodle (how it signs in; its calendar
link, when it was last read and how many deadlines it brought, or why it failed; each course linked
to its page and its materials, D163, D174), the timetable (a link, a file or drawn), the plan's own
calendar for Google Calendar or a phone, the passkeys and recovery code, and reminders. Each row has
a dot for its state (green works, amber needs the student, grey not linked), the words saying the
same, and one button. How the student's Moodle signs in is asked of the site itself through the web
service its own app asks first (`tool_mobile_get_public_config`, public, no sign-in;
`sources.moodle_public_config`, refused like a calendar link at a private address), once a month,
a day after a site that did not answer, and said in plain words: through the university's sign-in
(a federation, Microsoft), its own form, or closed to apps, and what that means for what the app can
read. Moodle's calendar link, which holds the student's `authtoken`, is kept sealed (`sealed.py`:
Fernet from `cryptography`, already the web extra's for passkeys, D35), read in clear only to fetch
the deadlines; the page says "Linked to moodle.example.edu" and never shows it again; an empty field
keeps it, Unlink removes it, a new one replaces it. The key is `CPS_SEAL_KEY` when the deployment
gives one, else made once and kept in the store's `server_keys`, as the reminders' key is (D38). A
link kept in clear before is read as it was and sealed at its next read; a link whose key is lost
says to paste it again.

**Rejected.** A digest of the link: the app must read the calendar again each day. Keeping the
link in a table of its own: the plan's document already goes through one compare-and-swap, and a
sealed value there is opaque to its copy (D43) and its logs. Asking the Moodle on every page:
once a month is enough for a setting a university changes rarely. A health check of the plan's own
calendar feed: whether Google Calendar reads it is not visible to the app; the page says so.

**Disclosed.** A key kept in the same database protects a plan's document, its copy and the logs,
not a stolen database: `CPS_SEAL_KEY` set on the host keeps them apart (the owner's step, optional).
The timetable's own link (an ADE export, say) is not sealed yet; it carries no account's key on the
systems seen, but some do. The sign-in words come from Moodle's own answer; a site that hides its
providers is said as "your university's page". Checked against the owner's university's Moodle's
public answer (federation and Microsoft, apps open), in Chromium only, at 1280 px and phone size.

## D176. The coach on Haiku, its answers a day, premium, and the plan it is told of

**Asked.** The owner, on 2026-11-20: the coach "can help a lot so we can use a cheap but effective
model and have people pay for the premium to use it limitlessly but we put an initial cap and for
now i can pay for it as long as it is a university project"; then "ok, intanto fai la fase 2: coach
su Haiku". The choices document left the coach's options to my recommendation.

**Chosen.** The coach asks Claude Haiku 5.5 (`ai.COACH_MODEL`, `CPS_AI_COACH_MODEL` names another),
as the flashcards do since D101: its answer is held to the tips' summaries and checked by rules
before it is shown (`coach_from_answer`, D65), so a smaller model's risk is a plainer answer, not a
wrong one shown. Its longest call (17,622 characters: a question at the box's limit, every tip, the
plan's facts at their most) costs at most 0.0016 USD at the highest estimate, against 0.0652 with
Opus (`benchmarks/syllabus_cost.py`). Each student has five answers with AI a day for free
(`COACH_FREE_A_DAY`), their own day from midnight in the plan's time zone; past them the tips answer,
and the page says so and how many are left. Premium gives 200 a day (`COACH_PREMIUM_A_DAY`):
nothing is sold yet, so premium comes from a code the owner makes on the admin page
(`/admin/<key>/premium`), shown once and kept as a digest, for as many plans as the owner says (one
student or a class), closed when they choose; a student types it in Settings, under Your data. The
coach's calls count against its own allowance, the other features' twenty a day against theirs
(`ai.OWN_ALLOWANCE`); the month's cap (10 USD by default) still stops every call: at the highest
estimate it pays for 6,130 answers, or 40 students asking all five every day of a month. The coach
is now told what the plan says about now (`service._coach_plan`): the next exams with their days
left, the five taught topics the memory model gives the least chance of recall today (rounded to
5 %, with the program's topics of that week when the student gave it, D81) and today's sessions,
so its advice can name them; its instructions say these are estimates and that it adds nothing
about the plan that is not there. What Settings says is sent to Anthropic names them.

**Rejected.** Opus for the coach: about forty times the price for an answer of at most 100 words kept
to summaries it is given. A monthly allowance: a day's is easier to understand and to keep, and a
student who leaves it for a week loses nothing they knew they had. Payments now: the owner pays
during the pilot, and a shop is a decision of its own (scope, accounts, terms). Premium for every AI
feature: the owner named the coach; the others keep their limit. Sending the whole plan: the
question needs the near future, not the timetable, its rooms, its personal events or the diary.

**Disclosed.** No model answer has been tried: the coach has run against a fake provider only, as
every AI feature here (no key in this environment). Whether five answers a day are enough, and
whether the plan's facts make answers better, is for the pilot. Every call counts against the
allowance, one that failed too, since it may have cost. A code is 60 bits from a 32-letter alphabet,
typed at the rate of the plan's other changes; whoever holds one can give it on. The tips' library
is sent with every question; prompt caching could make it cheaper and was not tried. Checked in
Chromium only.

## D177. Community right under the next step, and the end of a session celebrated

**Asked.** The owner, on 2026-11-20, after trying the demo on a phone: "ora come ora quando apri
la prima cosa che hai è il focus ... ci aggiungerei immediatamente sotto la comunità, così ti
incoraggia a studiare"; and "quando finisci una sessione non ti dà la celebrazione a modo di
Duolingo, come avevamo un poco tempo fa. Tipo, congratulazioni, hai completato la tua sessione".

**Chosen.** On Today, Community (the widget D140 called Classmates) comes right after the next
step's band and is on to start (`TODAY_START`, six since D177): who of the people followed is
studying now, with Join (D108), and what they shared. With nothing to show yet it is one card that
leads in (`community_way`): a student without a handle is asked to choose one and follow their
classmates; one with a handle and nobody studying or sharing is sent to find classmates. A student
who already chose their widgets keeps the choice (D155); Community now sits second when on. The end of
a session: what the owner remembered was D107's "First session done!", shown only after a first
run's first session. Every session timed with Focus now ends that way, as a lesson ends in
Duolingo (`session_done_view`, the log page): "Session complete!", the minutes the timer measured,
the streak with today counted (the session counts once its log is saved, the button under it), the
length reached or the whole time on the page when true, the 10 points a session of the plan gives
and the 20 a classmate's vouch would add (D158), confetti once per session (`data-celebrate`, D30),
the headline and the tiles popping in once. The diary's questions follow as before.

**Rejected.** A screen of its own between the timer and the diary: one more tap after every
session (D165); the summary sits above the questions instead. A streak or points that do not count
yet (a session not saved): the streak says today is counted because the save is the next tap, and a
session besides the plan shows no points, as D158 gives none. A count of everyone studying now for
a student who follows nobody: Studying now is seen by followers only (D108), and a small pilot's
count could tell who.

**Disclosed.** The streak shown assumes the log is saved; a student who leaves the page instead keeps
the streak they had. Whether Community on top brings more sessions is for the pilot. Checked in
Chromium only, at phone size (light) and 1280 px (dark).

## D178. Focus: an aim and its steps, a stem of flowers, the week's garden, a pause every 25 minutes, cheers

**Asked.** The owner, on 2026-11-20, after D177: "forse dobbiamo lavorare un po' su questa feature
del focus, come possiamo migliorarla". Four groups of designs were drawn (sent as pictures, since the
design canvas did not open on the owner's phone), and the owner picked, on 2026-11-21, "1A e B- 2C-
3A- 4C": an aim in Focus's sentence with ideas to tap (1A), steps ticked while the timer runs (1B),
the rewards as a stem whose flowers open (2C), a pause by itself every 25 minutes (3A), and the
classmates studying now as one line that opens on the list, each with a cheer (4C). A message
later the owner added "2 anche B": the week's garden too (2B).

**Chosen.**
- The aim (1A). Under Focus's sentence, "What do you want to finish?", one field, and three ideas
  to tap that fill it, by the kind of the plan's session (`aim_ideas`: flashcards, the week's
  summary or the exercises got wrong for a review; a past paper for exam practice; a first draft
  for a task). It may stay empty. It is kept with the session (`start_focus(aim=)`, 120
  characters), heads the running page's card and is the diary's "What did you do?".
- The steps (1B). That card cuts the aim into at most five steps of 80 characters, added and ticked
  while the timer runs, each a form (`add_focus_step`, `tick_focus_step`), with a bar of how many
  are done. The diary then asks "Did you finish …?" (Yes, In part, No), its answer already chosen
  from the steps ticked (`_finished_guess`); the session's post keeps the aim, the answer and the
  steps.
- The stem (2C). The rewards (D67) are buds on a stem drawn to the length chosen or an hour,
  whichever is longer (`_focus_stem`): it grows with the minutes focused, a leaf comes out at fixed
  shares of it, a bud opens into a flower when its reward is reached, the length's bud ringed in the
  accent; under it, how many minutes until the next flower opens. The list of rewards stays for a
  screen reader and the script, hidden from sight.
- The week's garden (2B). Under the stem, "Your garden · this week": from Monday a plant for each
  day from the sessions timed with Focus that day (`focus_garden`), the best of the day kept: in
  flower, in the course's colour, when one reached the length chosen; leafy when it stopped past
  half of it, or had no length; drooping when every one stopped before half; a seed on a day
  without one and on the days ahead. Today's is also the running session's: a sprout, in flower
  once its length is reached. A sentence under it says how a day's plant is chosen.
- The rhythm (3A). "A 5-minute pause every 25 minutes" is a switch on the start form, on unless
  turned off. After 25 minutes of work the page turns into the pause: its round of the session
  (dots), the minutes left of it, three things to do (stand up and walk, a glass of water, look
  away from the screen) and "Back now". When the pause is over the clock starts again by itself.
  The server keeps the time (`_rhythm`, from the session's start and the pauses taken): the clock
  stops in a pause, a pause is never time away (D17) even with the phone put down, going back
  early counts the pause as it lasted (`resume_focus`), and a page without its script shows the
  pause when it is due. The minutes saved are the work's. Without the switch nothing changes, and
  a caller that does not send it (the API, the tests before D178) keeps the session as it was.
- The live line (4C). Studying now (D108) on the focus page is one line, the first three faces and
  "N classmates studying with you", that opens on the list: each with their course, their minutes
  and "Cheer". A cheer reaches only a classmate who is seen studying now, followed with their yes,
  who said yes to Studying now, with no block either way (`social.cheer`); one per pair in ten
  minutes (`CHEER_EVERY`), kept a day (`CHEER_KEPT`). The one cheered sees "@ben is cheering you
  on." under the line, on the page and with each heartbeat, by name, as the list names them.

**Rejected.**
- A plan of the session's parts with their own minutes (1C): more to fill before starting, and
  D169 made the start one sentence.
- A ring of petals round the clock (2A): the clock's ring already turns each minute (D30).
- A garden of every session rather than of days: a long week would not fit a phone's width.
- A pause offered after 25 minutes, to accept or not (3B): a question at the moment attention is
  wanted elsewhere; the switch says it once, before the start.
- Avatars round the timer (4A) or a course's table with free seats (4B): either shows people who
  are not followed, or empty seats when few study; D108 shows followers only.
- A cheer to every classmate at once: a tap that says nothing to anyone in particular.
- A cheer as a notification on the phone: reminders are for sessions (D38, D129); a cheer is seen
  on the page, the next time the page asks.

**Disclosed.** 25 and 5 minutes are the Pomodoro technique's usual lengths, a convention, not a
measured optimum; the pause's three ideas are choices. The garden's half is a threshold chosen; a
session that stopped early droops though it may have been the right length for that day. Whether an
aim and its steps make sessions end with more done, and whether cheers bring sessions, is for the
pilot. A cheer is seen within a
heartbeat (30 seconds) while the page is open; the one cheered cannot answer it. The steps are
saved one tap at a time, each reloading the page without its script. The aim's ideas are the same
for every course. Checked in Chromium only, at phone size and 1280 px, light and dark, in Italian:
the start form, the running page with an aim and steps, the stem, the garden (also at 320 px), the
line opened, the pause and the diary.

## D179. Focus: the ring is the vine, and the clock counts the minutes on the page

**Asked.** The owner, on 2026-11-21, with two screenshots of a session on the demo: "non penso
che il timer e la pianta che cresce stiano di pari passo. E mi piace l'idea della pianta che si
allunga, però proponi altri design." The clock read 0:32:46 while the stem said a flower was a
minute from its 25 (AUDIT 119). Four designs were sent as pictures: A, the stem growing inside the
dial; B, the dial's ring itself the vine; C, a vine climbing the screen's edge with the minutes at
its tip; D, a plant in a pot by stages. The owner picked "B".

**Chosen.**
- One number. The clock shows the minutes on the page, the time away taken off: the number the vine
  grows by, the rewards are counted on (D67), the rhythm's blocks are measured in (D178) and the
  diary saves. While the page is hidden nothing runs; back on it, the script takes the time off at
  once as the server will (D17: more than 75 seconds away counts, less one heartbeat), and the
  heartbeat's answer has the last word. The meta line still says how often and how long the student
  was away. Under an hour the clock reads minutes and seconds, then hours first.
- The ring is the vine (B). The dial's ring, which went round once a minute (D30), is gone; a vine
  starts at the top and grows clockwise with the minutes on the page, a full turn being D178's stem
  (the length or an hour, whichever is longer). Leaves come out every twelfth of the ring as it
  passes, none on a bud; a bud sits at each reward and opens into a flower when it is reached, the
  length's ringed in the accent, each labelled outside the ring (`charts.vine`, the geometry; the
  stem's data stays `service._focus_stem`). Under the digits, "Next flower in 5 min". D178's
  separate stem card is gone; the week's garden (2B) stays under the steps.
- The rhythm from anywhere (AUDIT 120). A session started in one tap (Today's next step, the first
  day's card, Join, a session's card, the make-up session) keeps the 25 + 5 rhythm the student last
  chose on the focus page, on to start (`focus_rhythm_default`); the focus page's switch says which
  (`rhythm_set` tells an unticked box from a form without one) and is remembered.
- The line of classmates draws its chevron as a part of the page, not through the summary's
  pseudo-elements, which an iPhone showed on the wrong side (AUDIT 121).

**Rejected.**
- The stem following the clock's time since the start instead: the rewards and the saved minutes
  would then count time off the page, which D17 and D67 do not.
- A (the stem inside the dial): the digits and the plant compete for the same middle. C (up the
  screen's edge): it takes a column from every card below the clock on a phone. D (a pot by stages):
  a stage says less than a vine where each reward sits. The owner's choice besides.
- Keeping the minute sweep around the vine: two rings, two speeds.
- A clock that freezes for every glance away: the server keeps a short glance as time on the page
  (D17's grace), so the clock does too, or it would jump forward on the heartbeat's answer.

**Disclosed.** Back on the page after more than 75 seconds the clock keeps one heartbeat (30
seconds) of the absence, as the server does; a glance under 75 seconds is not taken off. A session
started before D179 shows the new clock from its next page. With the rhythm on in one-tap starts, D63's breaks tip, which shows only
without it, shows less often. The twelve leaves and the labels' place
are choices. The chevron's fix was checked in Chromium only: no Safari here, so whether an iPhone
now draws it on the right is for the owner's phone. Checked in Chromium only, at phone size, 320 px
and 1280 px, light and dark, in Italian, with the page hidden and shown again under a fake clock.

## D180. A first year's program read whole

**Asked.** The owner, on 2026-11-21, with the PDF of their school's first-year syllabus (six
courses, not in the repository): "dobbiamo solo adattarla anche al syllabus degli Year1". The
semester import (D90) was built on another year's program; this one writes its courses in six
shapes: a dated table with two rows a week, a table of numbered weeks, chapters with bullets,
chapters each with a paragraph, a list of thematic modules, and a table of sessions with an
objective column.

**Chosen.** The import read most of it already. What it missed, each fixed by a rule for any
program of that shape (AUDIT 122), each with a case written for another course in
`tests/test_program_shapes.py` and a Spanish program in `tests/test_generality.py`:
- A compound a justified PDF line split before its hyphen ("matrix -vector", "Mid -semester",
  "Units 5 –10") is one word again in a title; a dash with spaces on both sides stays.
- "Continuation of last course" is no topic: "Continuation" was taken off and "of last course"
  kept. What is left after the word, when it only says what it continues, drops the row.
- A numbered chapter, unit, module or part with a paragraph under it is one topic, the
  paragraph its description; over bulleted items it stays their label (D90).
- A total of hours with its split in brackets ("84h / semester (42h of lectures, 42h of
  tutorials)") is the total, not their sum (168).
- A weight in brackets that is the part's own ("quizzes (20% of the final grade)") and one after
  a colon ("Presentation: 20%.") are read. Of several assessment sections, one with weights is
  read before a longer one without them.
- A table's cell a PDF wrapped into one word a line ("Final" / "Exam") is no heading: "Exam" had
  cut the course's content there, losing the final exam's row, and been read as the assessment.
- A session table's objective column, run into each row by the PDF, is cut at "Students will be
  able to" (and the same in the six other languages read), when it starts a sentence or is
  written with its capital; a phrase said twice at a title's start (two columns alike) is said
  once.
- "Mid-term Exam" and an exam "covering Units 1–4" are assessments; a row named instead of
  numbered ("Final Exam" above its date) keeps its name and its date.
- A schedule's dates run forward: a January written with the old year after a December is the
  next year's. A year alone on the line under its date is read as the date's.

**Rejected.** Reading the file's own layout (columns by position): the reader works on text, so
that a pasted program and a PDF are read alike (D90). Fitting rules to the six course names: the
rules name shapes, not courses (invariant 13). Keeping a chapter's paragraph as topics split at
its semicolons: a chapter is the unit the plan spreads over the weeks, and a paragraph's clauses
are not of one size.

**Disclosed.** Tried on the owner's first-year PDF and the shapes written for the tests, not on
another university's; the objective cut knows the phrasing listed, not every way an objective is
written. In this PDF a year alone on its line is taken for a page number and dropped, so the
sessions' days keep no year and take their teaching week's, as before. A final exam's date said
only in the assessment's text (the programming course's) is not read as its day. Checked in
Chromium at phone size and 1280 px: the import page with the PDF, six courses found.

## D181. Packaged for the launch

**Asked.** The owner, on 2026-11-22: "impacchettiamo l'app e lanciamola". The launch is
checkpoint C1 of docs/ROADMAP.md on the server the owner chose (D75): their Hetzner account, the
server, the domain and its DNS, an SMTP account if e-mail is wanted, and the GitHub secrets for
updates. Those are the owner's steps: an account, a payment and a domain are never made on
anyone's behalf. What could be done here was to make the package ready and prove it whole.

**Chosen.**
- **The package run whole.** The image built and the two containers of
  `deploy/hetzner/compose.yaml` started here (the app and Caddy, Caddy with its local certificate
  for `localhost` in place of Let's Encrypt), and checked through HTTPS as a student's phone would
  reach them: http sent to https, `/health`, the security headers, the privacy page naming the
  controller, the host and the contact; an account made, the sample semester's timetable uploaded,
  the first run's steps through to Today in Chromium at phone size, no error in the page; the app
  restarted and the student still signed in with their plan; the database copied at start into
  the volume; the review page answering its key only; the app running as its own user. The build
  here needed the session's proxy certificate, given to a copy of the Dockerfile kept outside the
  repository; the repository's Dockerfile is the one the server builds.
- **The settings in three answers.** `deploy/hetzner/new-env.sh` writes `deploy/hetzner/.env`:
  it asks for the domain (an address pasted whole is made a name), the address students write to
  and the owner's name, and makes the review page's key and the seal key itself; every other line
  is env.example's. It writes the file readable by its owner alone, quotes what was typed so that
  compose hands it to the app exactly (an apostrophe, quotes, a dollar sign: checked inside a
  container), and never overwrites a `.env` that exists, whose keys may be in use. Typing the keys
  by hand stays possible (docs/HETZNER.md).
- **The seal key on the server.** `CPS_SEAL_KEY` (D175) is in env.example, made before the first
  start (AUDIT 123). A test now fails when the app reads a setting the server's files give no place
  and no written reason (`LEFT_OUT` in `tests/test_deploy.py`).
- **The privacy page caught up.** It names what the app keeps since the study map (D133): the
  avatar and its flag, On your mind and a task's steps, a focus session's aim and whether it was
  finished, points and vouches (their author sees how many, never who), cheers (kept a day), a
  course's materials (names, kinds and addresses, never the files; a page's address read once by
  the server), the Moodle links (the calendar link encrypted) and the monthly question to a Moodle
  about its sign-in, a premium code; and that the coach is told the plan's facts (D176) and each AI
  call is noted with the plan, without what was sent or answered (AUDIT 123).
- **Version 0.4.0**, the changelog's section since 0.3.0, the package the pilot starts from.

**Rejected.** Deploying from here: the server, its account and its domain are the owner's
(D75). Generating the seal key when the app first starts without one on the server: that is what
it does already, in the database, which is what the key is meant to be apart from. Writing the
settings script in Python: Ubuntu has bash and openssl from the start, and the script is short
enough to read before running it. Tagging the release on GitHub from here: a tag is published, and
this branch is the only place this work is pushed; the owner can tag `v0.4.0` on `main`.

**Disclosed.** The containers ran in this session's Docker, not on a Hetzner server: Let's
Encrypt, the real DNS, the firewall and the GitHub deploy were not tried, and no e-mail was sent
(no SMTP account). The first run was walked in Chromium only. The privacy page's new lines are
written from the code; whether they are complete in law, and their wording, are for the owner and,
before a public launch, a lawyer (docs/ROADMAP.md, E16).

## D182. The demo in a first year

**Asked.** The owner, on 2026-11-23, with their school's first-year timetable (its portal's export, then
taken for ADE's: AUDIT 272) and its syllabus: run the app on them, test everything and report, and make a demo for each year, the
first and the second, to explore both before the launch. Then, on the report: "accetto le tue
proposte ovunque mantengano massima privacy e non pubblichino dati personali".

**Chosen.**
- **A first year's sample, without its people.** `examples/sample-year1.ics` is written from the
  owner's export keeping only, for each of its 265 events, the course, the kind of class (CM, TD,
  EXAMEN), the start, the end and whether it was cancelled. Teachers, rooms, campus, course codes,
  the group's name, UIDs and the export's stamps are not in it; rooms are "Salle 1" for lectures,
  "Salle 2" for tutorials and "Amphi" for exams. A test reads every line of the file against that
  shape. The syllabus is not in the repository: the first-year student's program and cards are a
  generic first course in linear algebra written for the demo.
- **A year per student.** `showcase.Year` holds what a demo student is made from: the sample, the
  courses planned (three, as in the second year), the course with topics, cards and the group's
  notes, a task, the programme. The shared world (five classmates at other universities, their
  notes and the group) is one for both. Both samples are moved by the same whole weeks, so that
  today falls in their week of 16 November; each year's model semester is made with the world, so
  that no visitor waits for it.
- **One demo, two doors.** The home page's demo button is "Start the demo: first year", beside
  "Second year"; a start that names no year gets the second, as before. `cps demo` on one's own
  computer makes @alex (second year) and @sam (first year).

**Rejected.**
- Two branches, one per year (the owner's first wording). Each needs a service of its own on
  Render, made by hand, and a branch that is not `main` falls behind it. One demo with two buttons
  shows both years at one address and follows every merge.
- The owner's file as it is: it names the teachers, and the repository is public. A change kept
  in git history cannot be taken back.
- Running the first year only on the owner's computer: the owner wants to explore both years
  before the launch, from anywhere.

**Disclosed.**
- The first year's sample keeps a real first year's course names, days and hours, its exams and
  cancelled classes: no person, but the shape of one school's semester.
- A demo student plans three of the year's courses; the others' classes are in the calendar
  without sessions, as in the second year.
- Checked in Chromium only, at phone size in Italian and at 1280 px in the dark.

## D183. The time around an exam

**Asked.** In the report on the first-year timetable (D182), the owner accepted the proposal to keep
the time around exams free (AUDIT 125).

**Chosen.** The hour before an exam and the half hour after it are kept free of study, whatever the
course. An exam of the timetable is busy, with its margins, when each day is cut into blocks (as a
pause after training is, D45), so that the day's blocks start after the half hour rather than being
lost. An exam typed by hand, which has no event, is taken to last two hours, and the blocks that
fall in it or its margins are left out when the plan knows the exam (`_around_exams`). A class the
student marked as a mock or a partial exam (D61) is kept free alike; one marked as a quiz, often a
quarter of an hour inside a tutorial, keeps only its own time.

**Rejected.** Keeping a short warm-up of the exam's own course in the hour before it (the first
proposal): a session of 45 minutes ending at the door of the exam room is no warm-up, and a quick
look before an exam is the student's to take, not the plan's to schedule. Removing the blocks after
the day was cut, for every exam: tried first; on 25 January it lost the evening's first block
instead of starting it at 17:15.

**Disclosed.** The hour and the half hour are choices, and so is the two hours of a typed exam. On
the benchmark semester (`benchmarks/rule_vs_planner.py`) the main rows are unchanged (51 of 69 topics
at 90 % at 15 hours a week, 45 in the evening); with quick self-tests 52 instead of 53, the lowest
recall 0.755 instead of 0.801; with Algebra 3 weighing more, 47 instead of 48 at 15 hours and 57
instead of 58 at 18; the least-remembered rule 64 of 69 at target instead of 65, the research
planner's recall 0.968 instead of 0.967. `benchmarks/semester.py` keeps 63 of 69 at target; one topic
short of target changed. The README's table and figure are made again from the run; decisions and
audit items before this one keep the numbers of their day.

## D184. Holidays

**Asked.** In the report on the first-year timetable (D182), the plan had sessions every day from
19 December to 5 January, Christmas Day included; the owner accepted the proposal to ask about a
holiday once instead.

**Chosen.** A holiday is seven days or more in a row with no class of the plan's courses nor of a
course with an exam in the timetable, between two days with one (`holidays_in`). A course of neither
kind (the gym, a job) is not a class: the second year's gym goes on through All Saints' week, which
is still found. A stretch with an exam in it, of the timetable or typed, is an exam period, not a
holiday. The plan keeps the holidays it found (`preferences["holidays"]`). From two weeks before a
holiday begins to its last day, Today asks once, after the end of the semester and before the
question about counting use: "No classes from 19 Dec to 5 Jan. Rest, or keep studying?". "Rest those
days" sets a pause over the holiday, from today when it has begun, marked as the holiday's
(`answer_holiday`): its days are left free and the streak waits, as D126's pause does, and the
streak says "Holidays until". "Keep studying" keeps the plan as it was. A pause set or ended before
the holiday leaves it as it is, and Progress shows it ahead with "Study then", which plans its days
again; a holiday under way ends with Resume, as a pause does.

**Rejected.** Treating the weeks between the last class and the exams as a holiday: they are the
revision the plan is for; a day off in them is a pause. Resting every holiday unasked: some
students revise over Christmas for January's exams. Counting every event of the timetable as a
class: the gym would hide All Saints' week. A third answer for part of the holiday: a pause, or
"Study then", covers it in one tap. Asking four weeks ahead (the first version): a semester's first
holiday is often a month in, and the question crowded the first week's (counting use, making the
plan fit, D96, D98); two weeks is time enough for the plan to move the work.

**Disclosed.** Seven days and two weeks are choices. The holidays are read from the timetable's
gaps, not its words; tried on the two samples and on every shape of `tests/test_generality.py`,
with a club that goes on through the break. A resting holiday moves its sessions to the days after
it (D126's limit). Checked in Chromium only, at 1280 px and phone size.

## D185. Courses without an exam

**Asked.** In the report on the first-year timetable (D182), Math in Practice had sixteen classes
and no exam in the timetable (it is assessed as it goes), so it was never offered nor planned; the
owner accepted the proposal to offer it.

**Chosen.** Setting up, and Settings' exams, list in one closed fold the timetable's courses with no
exam found in it and not planned: "No exam in your timetable for: Math in Practice". Each is a row
like a class drawn by hand (D32): its name and an exam date to give, or its last test's, with how
well the student knows it. A date plans it; left empty, the row is skipped and nothing changes. In
Settings each is its own small form, "Plan for it", as an exam found but not planned is (D103).

**Rejected.** Planning such a course without a date: the rules schedule toward an exam or a
deadline, and a course with neither has no end to plan to. Opening the fold by default: most such
courses (a sport, a language lab) are not studied for, and setting up stays as short as before.
Guessing which events are courses and which are personal (the gym): read from words, it would be
fitted to one timetable's titles; the student sees the list and leaves them empty.

**Disclosed.** The list is every course of the timetable with no exam found, a club among them.
Checked in Chromium only, at 1280 px and phone size.

## D186. The workload from the plan's first day

**Asked.** In the report on the first-year timetable (D182), a plan begun in late November showed
five of seven courses with "fewer hours than the credits suggest": every lecture of the semester
counted, the study before the plan counted as none (AUDIT 127). The owner accepted the proposal to
count from the plan's first day for a student who starts partway.

**Chosen.** A plan begun seven days or more after a course's first lecture counts that course from
its own first day: the lectures since then, the plan's study (which begins then anyway), against the
credits' share of the course still ahead (`_late_share`): the days from the plan's first day to the
course's last exam over the days from its first lecture, else, with no exam, the share of its
lecture hours still to come. The sentence and the band say so: "Since 16 Nov: … for those weeks",
"6 ECTS, since 16 Nov: 89 to 106 h". The syllabus's hours of classes (D90) still speak of the whole
course. A plan begun before or in the course's first week is unchanged.

**Rejected.** Asking the student how much they studied before: a question at setting up for a
number nobody knows. Counting the share by lecture hours alone: the weeks between the last lecture
and the exam are part of the work, and a late starter has all of them ahead.

**Disclosed.** The week and the proportion by days are choices; the credits are a typical student's
workload, spread evenly by this rule, which no student's is. Measured on the second-year sample
(`tests/test_courses.py`): begun on 16 November, Algebra 3's 150 to 180 h become 89 to 106, and its
33 h of lectures 15.

## D187. A chapter covers its weeks

**Asked.** In the report on the first-year timetable (D182), the Probability syllabus's five
chapters, which name no weeks, each landed on one week (2, 5, 7, 10 and 13 of fourteen), and the
weeks between had none, on the course's page and on their sessions. The owner accepted the proposal
that each chapter covers its weeks.

**Chosen.** A list without weeks is still spread by lecture hours (D81), each topic now in the week
its share begins, so the first is in the first week (`syllabus.place`), and it runs until the week
before the next one's, the last to the last teaching week (`syllabus.covers`); a topic kept with an
"until" belongs to each week between. The course's weeks show it after its first as "Part 1
(continued)", its row in the list says "Weeks of 28 Sep to 5 Oct", the sessions reviewing any of
those weeks show it, and cards made for one of its weeks see it (D101). A list that names its weeks,
lectures or days is placed as before, each topic in its own week; so is a list with more topics than
weeks, where each week has its own.

**Rejected.** Keeping the middle of the share (D81's rule) and filling the weeks around it: a chapter
would show as taught before its first lecture. Spreading chapters evenly over the weeks rather than
the hours: a week with more lectures covers more.

**Disclosed.** The even pace is the rule's, not the course's: a chapter taught over three weeks and
another over one are given the same share of the hours. Lists saved before keep their single weeks
until saved again. Measured on the second-year sample (`tests/test_topics.py`): four chapters on
Algebra 3's eleven teaching weeks cover weeks 1-2, 3-5, 6-8 and 9-11, All Saints' week left out as
it has no lectures.


## D188. The front page tells the app's story as it is scrolled

**Asked.** The owner chose proposal A of three front pages (glass and neurons, the app's own look),
asked for real screenshots of the app in place of its mock-ups, then for it in the app: "dynamic
as one scrolls to explore it", and persuading a student that the app builds good study habits and
lets them share their work and progress with friends, with points and badges: what it is worth to
them, not only how it works. Since the first ask, the page should also say, question by question,
how the app was made, why, and how to use it.

**Chosen.** Under the pitch (a line on habits with your class, the headline, three gains: a
streak that forgives a day off, friends beside you, points and badges), Today on a laptop with the
phone in front of it, then eight questions, each its words beside a picture of the real app: what
it changes (the week with sessions in its gaps), what to do each day (Focus), what keeps a student
going (Progress), studying with friends (Community), what they get (a session's 10 points, 20 more
once a classmate vouches for it, eight of the 17 badges as the app draws them), why it was made
(the lecture at nine, the research question and its answer, one session in twenty, beside a
course's page), whether it works (Dunlosky and colleagues, 2013, and one week of lectures prepared
three ways), how to start and whether to trust it (three steps, the numbers' code, the plan deleted
12 months after the last visit, AI optional). Every number is computed for the page
(`service.landing_view`): the curves are `benchmarks/figures.py`'s method with FSRS-6, 87 % kept
twelve weeks after the exam with three spread self-tests, 80 % with four sessions in the last days,
50 % studied once; the points, the badges' count, the make-up session's 25 minutes, Focus's pause
every 25 minutes and the 12 months are the app's own constants. The pictures are the demo's
made-up class on a Tuesday morning, its clock held so they are the same whenever they are taken,
in English, French and Italian, each in light and in dark: each page shows its own language's, in
the theme the reader's device asks for (`benchmarks/landing_shots.mjs` with
`benchmarks/landing_server.py`; under 0.8 MB a language and theme, `tests/test_landing.py`, the
first two loaded at once, the rest as they come near). As the page is scrolled, the laptop settles flat and the phone comes up, each
question's words come up part by part and its picture settles, the three curves draw themselves and
their ends are labelled, the points and badges arrive, a line under the top bar fills as the story
is read, and on a wide window eight dots in the margin light the question being read. The close
repeats the invitation (the demo's two buttons, or "Plan my semester"), then the ways in and signing
in, unchanged. A failed start or sign-in shows the form first, without the story.

**Rejected.** Light pictures on a dark page (the first build): the owner saw them and asked for the
dark app in the dark page. Keeping D107's three cards to swipe on a phone: they hid the pitch and the story
behind a tap, and the owner wants the story as the first look. Recording the pictures in English
only: a French or Italian student would read the page in one language and the app in another. Mock
screens drawn for the page, as in the proposals: the owner asked for the real app. A leaderboard of
points: the app has none (D158), and the page says so. A pinned scene with its own scroll track, as
on the explaining pages (D112): the front page should read as a page, not a presentation.

**Disclosed.** The story is an explaining page's scenes (D109): it follows the scroll only where
the browser ties animations to it (Chrome, Edge, Safari 26) and motion is welcome; elsewhere, with
reduced motion, or without a script, every part is simply in place, and the rail and the reading
line are not shown. D132 found movement tied to scrolling unsettling; here it is small (no moving
background, words rising 18 pixels), and it stops with motion off, but whether it unsettles anyone
was not measured. The pictures are the demo's and show what its made-up students have; their theme
follows the device, not a plan's Appearance, as the front page has no plan;
they are taken again by hand when the app's screens change. The curves are the memory model's
estimate with average weights, as the figure says; "one session in twenty" is
`benchmarks/rule_vs_planner.py`'s. A phone shows six of the eight badges. Without the cards a
phone takes one tap fewer: 9 from the front page to Today, 15 to a first session saved (10 and 16
with them, `benchmarks/screen_load.mjs`). The page is long: whether students read the story or go
straight to the buttons is for the pilot. The chart's text is 12 units in a drawing 300 wide, so 12
pixels or more on screens 368 pixels wide or more, smaller on narrower ones. Its wording is the owner's to review; the
Italian was not written by a native speaker. Checked in Chromium only, at 1440 × 900 and phone
size, light and dark, in English, French and Italian.

## D189. Crests: levels, badges in four tiers, and a league among friends

**Asked.** The owner, shown D188's points card and badges on a phone: the points were crooked, the
badges should be redesigned, and there should be more of them, "as levels and leagues, which make it
all more exciting". From a canvas of proposals they chose the crest (a six-sided shield whose metal
is its tier), levels and leagues together ("it's fine to have leagues, it's a friendly game!"), a
collection of badges each earned with something the app already counts, and, for the league's
table, each friend's own avatar rather than rows that all look the same.

**Chosen.** One shield for everything earned (`crests.py`, pure; `_crest.html` draws it in CSS,
`clip-path`, the metals as classes, so no style attribute):

- **Level.** Every point makes it, and it never goes down: D158's +10 a session done and +20 once a
  classmate vouches for it, 50 for each badge tier and 100 for each rare badge. Level n starts at
  50·n·(n−1) points, 100 more each level: 0, 100, 300, 600, 1,000. Its names are the brain's, from
  Spark to Mastery (eight, the last repeating). A session of the diary outside the plan, timed with
  Focus or typed, earns its +10 too, at most three a day, so a student who studies without the
  plan's sessions plays as well; one timed from a planned session counts as that one. The level's
  card is on Progress above "More detail", a link to the league.
- **Badges.** Twenty families in four groups (Habit, Memory, Focus, Together), each climbing four
  tiers, bronze, silver, gold and ice, at thresholds of what the app already counts: days in a row
  (3, 7, 30, 100), full weeks, sessions started on time, missed days repaired, semesters, self-tests
  answered, topics that hold past a month, flashcards answered, timed exam practice, exams passed,
  sessions timed, the longest timed session (30 minutes to 2 h 30), tasks finished in steps, sessions
  at a place on the map, days in a row with a friend, explanations shared, "helpful" marks on notes,
  checks given, cheers sent, weeks a study group met its goal. Four rare ones have a single tier, in
  aurora: the first session, a topic recalled against the model's odds (under 50 %, D125), first in
  a league for a week, and a week in which every self-test answered was recalled (D130). Each tier
  keeps the day it was reached, the next threshold says how far away it is ("4 of 8"), and the
  tiers D41's badges stood for are celebrated under their old keys, so nothing earned before is
  celebrated twice. The collection is computed only when "More detail" is opened, as D106 left it;
  it keeps the badges' points (`keep_crest`) for the level a friend sees, written only when they
  changed.
- **League.** A week, Monday to Sunday, among the student and the friends who follow them back and
  play (`social.mutual_follows`; a block either way leaves them out), up to ten. Its points are the
  sessions' only, not the badges', so a collection built over a year does not decide a week; a
  vouched session's +20 counts once a day, so two friends cannot vouch each other to the top. At the
  week's end the top three move up a league (bronze, silver, gold, ice, aurora) and the bottom three
  move down, unless they studied on three days of the week; a table of fewer than four moves no one,
  and of six or fewer nobody moves down. A week is settled on the first page the student opens
  after it (`settle_league`, written only then), at most eight weeks at once, the last twelve
  results kept. Community shows the table at the top of its side column: each friend's avatar with
  their level on a small crest at its corner, their points, who moves up, who stays, who may move
  down. Today says last week's result on the new week's first three days ("1 of 4: up to the Silver
  league!"), after a make-up session's offer. The league is on until left: from the table's "How the
  league works", or the profile's switch. Ties are told apart by handle, the same way for everyone.
- **Counted for it.** A cheer sent (D178), a session finished at a place on the map (D133) and the
  day each semester after the first began (D36) are now kept, the last 250, 150 and 12.

**Rejected.** Points for hours (the badges were never for hours, D41). A league among strangers or a
whole university: the owner's is among friends, and a stranger's points say nothing to a student.
Moving down after a week of study, however few its points: a friendly game keeps those who kept
studying. Badges' points in the league: a week would be decided by who joined first. Sharing the
recap (D131) as a rare badge: sharing would become a chore to earn it; the clean week took its
place. More tiers per family, or a fifth metal for them: four read at a glance on a phone. Ranking
everyone at a university, or showing a friend's hours or courses: the table shows points, a level
and a league, nothing studied.

**Disclosed.** Every threshold, the 50 and 100 points, the level's step, three up and three down,
the three days, the three diary sessions a day and the three days Today speaks are choices, not
measured. A league is played among friends who follow each other back, on by default once they do:
the privacy page says what they see (points this week, level, league), which is the owner's to
approve with D133's lines (C2). Points are what students report, as D158's: two friends can still
report sessions never studied; the league counts them as the calendar does. A friend's level counts
their badges as they stood when their Progress last opened its collection. Whether a league brings
more sessions or more anxious ones is for the pilot: Duolingo's leagues are the model, and nothing
here was measured with students. The demo's classmates study on about half their days, so its table
early in a week is mostly zeros. Checked in Chromium only, at 1440 × 900 and phone size, light and
dark, in English, French and Italian.

## D190. The front page: a league to keep each other going, and a course in three numbers

**Asked.** The owner, after D189: show the levels and the league on the front page "as a way to
motivate each other", so they can show it to their professors. On D188's chart they had written that
a student could well say that cramming four sessions for 80 % beats a semester of study for 7 % more:
"we need to sell it better". They chose, of three framings, the one in three numbers.

**Chosen.** Question 5 ("What do I get for it?") is now "A friendly league that keeps you and your
friends going": the week's league among friends who follow each other, its rules in a sentence (the
top three up, nobody down for a week studied on three days), the level that never goes down, the
twenty badges in four tiers; beside it the league's table of made-up classmates as the app draws it
(each with their avatar and their level on a crest), the two points cards, and eight crests at the
tier a student partway through a semester might have. Question 4 adds the weekly league to what
friends do together, and the hero's third gain reads "Levels, badges and a league with friends".
Question 7 is now "Fewer sessions, never 12 in a day, and it holds 2.3 times as long": a course of
twelve weeks of lectures, its exam two weeks after the last, each week's topic "seen once and shaky"
(`_landing_course`): 35 short self-tests over the semester by the plan's rule, at most three in a
week, against 48 sessions crammed, 12 a day in the exam's last four days; and one week's topic, its
exam four weeks after its lecture, stays above 80 % for 187 days after the exam spaced and 83
crammed (FSRS-6, average weights, every recall a success). D188's curve stays below the three
numbers as one of those weeks. Every number is computed (`service.landing_view`), the course replayed
on its own in `tests/test_landing.py`.

**Rejected.** Framing A, the curves alone with a sharper title: it still shows 87 against 80. B, a
semester of courses stacked: one more drawing to read. "Twice as long" typed by hand: the ratio is
computed and written as computed.

**Disclosed.** The 80 % line and the course's shape (twelve weeks, an exam two weeks later, four
cramming days) are choices; another shape gives other numbers. "Holds" is the model's estimate of
recall above 80 %, not a measurement; a crammed topic still passes the exam, and the figure says so.
The league and the crests on the page are drawn from constants (`LANDING_LEAGUE`, `LANDING_CRESTS`),
made-up classmates from the demo. The pictures were taken again (`benchmarks/landing_shots.mjs`): the
Progress and Community screens now show the level and the league. Checked in Chromium only, at
1440 × 900 and phone size, light and dark, in English, French and Italian.

## D191. The front page as a launch: neurons all along, and three scenes made by the app

**Asked.** The owner, after D190: "keep the neurons flowing and sparking all along the landing page",
animations as it is scrolled "also for leagues, for completed sessions, for the calendar being
changed", "a masterpiece landing page, like when a new iPhone is launched", "interactive and
dopaminergic".

**Chosen.**
- **Neurons all along.** A second field of neurons (`web/neural.py`'s `render_story`, seeded, written to
  `_neural_story.html`) is held in view behind the whole story, faint behind the words. Its signals
  follow the scroll, not a clock: each of twelve stretches of the story fires three of them from one
  neuron to the next, and lights the neuron they reach. Each question's number is a neuron that fires
  as its question comes in. The hero keeps D58's field.
- **The calendar being changed (question 1).** A week the app itself planned (`landing_week_compute`):
  the sample second year, a plan made on its first day, every session reported done until Tuesday
  morning of its fourth week, then that Tuesday taken off with D126's pause. As the question is read,
  the classes come in, the self-tests drop into the gaps, a "Day off" stamp lands on Tuesday, and its
  sessions move, day after day, as the plan moved them: 5 to the next free gaps, 1 to the next week.
  The week is kept as data (`src/cps/data/landing_week.json`), since a server's package has no
  examples; `tests/test_landing.py` makes it again from the planner and checks it is the same, and
  `python benchmarks/landing_week.py` writes it when the planner changes.
- **Completed sessions (question 2).** Today on that Monday, the plan's own three sessions: as the page
  passes, the first two are ticked off, each with its +10 and a burst, the ring closing a third at a
  time; the last is the reader's to tick, a real checkbox: the ring closes, the streak goes from 12 to
  13 days with a pop, and "Done for today" appears.
- **The league (question 5).** You start fourth, below a friend; a session done and vouched for (+30)
  takes you into the top three as the page is scrolled, the "Moving up" line flashing. The reader's
  tick above counts here too: 180 instead of 170, with its +10 (CSS `:has`, no script).
- **Held in view on a laptop.** The three questions are held in view while their scene plays, each
  for one and a half screens of scrolling, as a launch page does; on a phone each scene plays as it
  passes through the window.
- The week-laptop and focus-phone pictures went: those two questions now show their scenes.

**Rejected.** A video or Lottie animation: it would not be the app's own plan, and would weigh
megabytes. A script: the scenes are CSS scroll timelines and `:has`, under the app's
Content-Security-Policy, and every part reads the same without them. Signals on a clock behind the
whole page: they would never rest (D93); following the scroll, nothing moves while the page is read.
An endless "tap here" pulse: the last session's circle is in the accent instead.

**Disclosed.** The scenes follow the scroll only where the browser ties animations to it (Chrome,
Edge, Safari 26) and motion is on. Elsewhere, or with motion off, the week has a real "Take Tuesday
off" switch, Today shows the first two sessions done and the last to tick, and the league stands in
its final order. The tick needs CSS `:has` (every current browser). The week is one the planner made
on the sample timetable: another week, or another student's, moves differently. The streak (12 days)
and the league's points are made up, from constants. D132 found movement tied to scrolling unsettling
on the app's pages; here it is on the front page only, and stops with motion off; whether it unsettles
anyone was not measured. Checked in Chromium only, at 1440 × 900 and phone size, light and dark, in
English, French and Italian.

## D192. Calm colours on the calendar

**Asked.** The owner, with a week of the calendar on screen: "having so many colours can feel
overwhelming, whereas we want a student to navigate easily and confidently the calendar in order to
plan and study effectively".

**Chosen.** A colour now says what a thing is, never which course: classes grey, the plan's sessions
in the accent, exams, partial exams, quizzes and mock exams red, lunch and the trip hatched as
before. The course is in the words, first in each title (D157). It holds in the day, three-day, week
and month views, the legend and the sidebar's switches. "Colour by course", the last switch of the
legend (the sidebar's "On the calendar" on a laptop), brings D157's colours back, on the device, as
the courses hidden are kept (`cps-cal-colour`, `data-cal-colour` on `<html>`). The front page's week
(D191) is drawn the same way.

**Rejected.** Fewer course colours (three or four): a course would share its colour with another, and
the colour would mislead. Colour for the kind of session (self-test, practice, task): every session is
the same thing to do, the next step; its kind is its title's mark ("?", "◆", "✎"). Making the choice a
setting of the plan: it is how a screen looks, kept with the view on each device.

**Disclosed.** Today's strip and agenda keep the courses' colours for now. Whether students find
their way better is for the pilot. Checked in Chromium only, at 1440 × 900 and phone size, both
colourings.

## D193. The front page in four languages, light or dark

**Asked.** The owner: "i want the ability to switch italian french spanish english and white dark mode
in the landing page too".

**Chosen.** The front page's top bar has a language menu (a globe and the language's code; English,
Français, Italiano, Español) and one button for the other mode: the moon while the page is light, the
sun while it is dark. Both are links, so they work without a script: `?lang=` as before (D10), and
`?theme=light|dark`, which the page writes on `<html>` as a plan's Appearance does (D21) and which
picks each picture of the app in light or in dark (their `<source>` asks "all" or "not all" in place
of the device's scheme). With `home.js`, the mode changes in place, so the reader stays where they
are in the story; the address, the links that carry the choice and the demo's button follow. The
choice rides in the address, never in a cookie: the front page keeps none. The demo's buttons carry
the language and the mode, so a made-up student opens in the language read and the mode chosen
(Appearance set to it). The account's pages keep the language through their links and forms.

Spanish is new, and only at the door: the front page, the account's pages and their e-mails
(`locales/es.py`, 232 sentences; Spanish dates say "lunes 19 de octubre"). `i18n.FRONT_LANGUAGES`
adds it to `LANGUAGES`, and `pick(front=True)` accepts it, on `/` and `/account/…` only. A plan
cannot be in Spanish: `set_language` refuses it, and a plan begun from a Spanish front page is planned
in English. A line under the lead says so to a Spanish reader: the app speaks English, French and
Italian for now, and its pictures are in English.

**Rejected.** The whole app in Spanish now: French has 3,806 sentences, a slice of its own, and a
page half in Spanish and half in English would be worse than one in English. A cookie to remember the
mode: the front page promises none. Three buttons (automatic, light, dark): one button for the other
mode is one tap; a reader who wants the device's back opens the page without `theme`.

**Disclosed.** The Spanish was not written by a native speaker; it is the owner's to review. A
mode chosen on the front page is forgotten by the explaining pages (they follow the device) and after
a form is sent with an error. Checked in Chromium only, at 1440 × 900 and phone size, light and dark,
in English, French, Italian and Spanish.

## D194. Tests the timetable does not show

**Asked.** The owner: "we need to really double down on the planning engine and on tailoring
students needs, checking if there are pop-up quizzes that the .ics file does not include, same with
midterms and so on".

**Chosen.** A page, `/p/<plan>/tests`, with one card per course that has an exam:
- **Quizzes in class, announced or not:** a switch, saved as it is flipped.
- **Midterms:** each one's day, its time, and whether passing it takes its material off the final.

Today asks about it once, second among the questions that make the plan fit (D98), from the day
after the plan is made, until a course is answered. A course's page says what was given in a line
under its exam ("Quizzes in class · 1 midterm") and leads to it. A project or a presentation is a
task, as before; the page says so.

What the plan does with each:

- **Quizzes in class keep the course's recent weeks ready.** For `QUIZ_READY_DAYS` (14) after a
  week is taught, its self-test comes once its predicted recall falls to `QUIZ_READY_RECALL` (95 %)
  rather than the plan's target (90 %): one more rule in the assistant (`Topic.ready_until`,
  `Preferences.ready_below`). The session says why ("Algebra 3 has quizzes in class: a recent week
  is kept above 95 % …"). Nothing else changes: an older week, and every other course, are planned
  as before.
- **A midterm is a partial exam (D61) added to the timetable.** It is a test the student added
  (`lecture_changes` with `added`), read by `analyse_calendar` as a class marked "partial". So it
  is:
  - busy on the calendar, drawn red;
  - practised for, sized by the weeks taught before it (D46);
  - kept free an hour before and half an hour after (D183);
  - and, when passing it takes its material off the final, it splits the course's weeks (D61).

  09:00 and two hours (`MIDTERM_LENGTH`) are taken when no time is given. It is removed from its
  page, or from the calendar as any class marked as a test.

Measured (`benchmarks/quiz_ready.py`, the sample semester, the product's assistant on FSRS-6 at
15 hours a week, each course in turn):
- **Quizzes in class:** the mean predicted recall, at each of the course's classes, of its weeks
  taught in the 14 days before rises by 0.2 to 2.2 points (Advanced Statistics 0.936 to 0.958). It
  costs 0 to 6 more self-tests over the semester. Recall at the exams stays within 0.002, and the
  topics at 90 % stay or rise (45 to 49 for Analysis 3).
- **A midterm halfway through the semester:** told, it gets 2 sessions of exam practice before it;
  not told, none. The recall of the weeks before it barely moves (0.945 to 0.957 at most), because
  the plan already keeps them up.

The value is in the practice and the time kept free, not in a jump in recall.

**Rejected.**
- **A weekly quiz as its own answer, its weekday's classes marked as quizzes:** a class marked as a
  test teaches nothing new (D61), and a quiz at the start of a lecture does not stop the lecture.
  Announced or not, the planner's answer is the same: keep the recent weeks ready.
- **An hour of preparation before every class of a course with quizzes** (D61's quiz task, for each
  class): a dozen tasks a course, most for quizzes that never come.
- **Asking in setting up:** another step before the first plan (D165).
- **93 % or 97 %:** over the six courses, 95 % gains the most at a class (+1.1 points on average,
  against +0.7 at 93 % and +0.8 at 97 %), and 97 % costs 0.004 of recall at the exams
  (`benchmarks/quiz_ready.py --sweep`).

**Disclosed.**
- The 95 % and the 14 days are choices, the gains the model's estimate with average weights,
  every review a success.
- The lowest recall at a class barely moves: a class the day after a lecture leaves no free block
  between them.
- A midterm's time defaults to the morning when it is not given.
- Checked in Chromium only, at 1280 px and phone size, light and dark.

## D195. A to-do page, written a line at a time

**Asked.** The owner: "the modality to put tasks and to leave a note should actually simply become
like in Notion the ability to make a to-do list page". Proposed: sixteen features a student would
need in such a page, the first six as the core. The owner: "for now i like the to-do lists yes".
The core is built; features 7 to 16 wait for the owner's pick.

**Chosen.** One page, To-do (`/p/<plan>/todo`), in Tasks' place under You and in the sidebar. It is
the list D145 began on Today ("On your mind"), whole. A line is written as it would be said, at the
bottom of the page, and Enter adds it:
- **A prefix makes its kind**, as in Notion: "# " a heading, "> " a note, "- " (or Tab) a step under
  the line above, "[x] " a line done. A plain line is a to-do with a box.
- **A day it names is its day; a day and hours of work are planned.** The line is read by D12's
  rules (`ai.read_task`, English, French, Italian): "Stats report Friday 6 h" becomes a task of 6
  hours due Friday, in its course, placed in the plan at once. A line without hours stays on the
  list, with its day if it has one. Each line shows its day, "planned · 6 h" and its course.
- **Each line is edited in place**, saved as it changes (`data-autosave`, D165); an emptied line is
  removed. Its menu moves it up or down, makes it a step or not, changes its kind, or removes it,
  its task with it.
- **Ticked off, a line goes to "Done"** with its steps, and its task is done in the plan; ticked again,
  both come back. "Clear the lines done" takes them off the page; their tasks stay done.
- **The plan's other tasks** (a learning platform's deadlines, those added field by field) are listed
  under the page, by due date, each leading to Tasks' page.
- **Today's "On your mind" is the same list's open lines** (to-dos, not steps), and links to the page.
  Crossing one off there ticks it here.
- **The "+" and N open a line first**: the sheet's first field is a to-do line, sent to the page; the
  deadline field by field (D159) folds under it.

A list holds 200 lines (D145 kept 40); when full, the oldest line done goes first, then the oldest
without a day. Lines are kept with the plan, never shared.

**Its look: a table.** The first draft was a card of rounded rows with chips; the owner found it "too
rounded" and asked for something "more cut-down, straight to the point, with a bit of elegance". Three
designs were proposed (a ruled sheet, a table, a notebook with the days in the margin); the owner chose
the table ("mi piace la tabella"). A command line sits on top with its syntax beside it (`#` heading,
`>` note, Tab or `-` step); below, the lines in columns (task, due, work, course) under their headings,
each heading with its open lines; square boxes, 6 px corners at most, the course a small square of its
colour. On a phone, or wherever the sheet is under 600 px, the columns fold into one line under the task.

**Rejected.**
- **A page editor (rich text, blocks, drag and drop):** a framework or a build step, against the
  front end's rules, and every line still has to be read for its day and hours on the server.
- **Two lists, tasks and notes:** the owner asked for one page; a task is a line that names hours.
- **Deleting a line when it is crossed off (D145):** a to-do list keeps what was done until it is
  cleared, as Notion's does; Today's list still loses it at once.

**Tests changed by the redesign.** `test_mind.py`: a line crossed off is done, not deleted, and is not
crossed off twice. `test_task_sheet.py`: the sheet's course list is in the folded deadline form.
`test_simpler.py`: You leads to the to-do page, which leads to each task.

**Disclosed.**
- A line is read by rules: "6 h" or "6 hours" is work, but "6h" alone is read as six in the morning,
  as "18h" is a time in French (D12). Hours and days in other words are not read.
- Editing a line's words does not rename its task.
- Features 7 to 16 of the proposal (reminders on a line, a line repeated weekly, a line from a
  course's week, sharing a list, and the rest) are not built.
- The table's look is the owner's pick of three mock-ups, not tried with students.
- Checked in Chromium only, at 1280 px and phone size, light and dark, with the keyboard.

## D196. Focus: the phone keeps the distracting apps away

**Asked.** The owner: "on focus you must block social media apps like Instagram, TikTok, Facebook
and WhatsApp".

**What can be done.** A web page cannot block another app or another site. No browser lets it, on
a phone or a computer. The devices can:
- an iPhone's Focus silences the apps chosen;
- an iPhone's Screen Time Downtime locks every app but those allowed, at the hours set;
- Android's Focus mode (Digital Wellbeing) pauses the apps chosen, which then cannot be opened;
- a Mac's Screen Time limits apps and websites.

Blocking from the app itself would need an app of its own for each phone. That means Apple's Screen
Time API, which needs Apple's Family Controls entitlement and a developer account, or Android's
usage access. That is a decision on accounts, cost and scope: the owner's, not taken here.

**Chosen.** On the focus page, a card, "Keep Instagram, TikTok, Facebook, WhatsApp away". It holds
the steps for the device the page is opened on (read from the browser's User-Agent, `device_of`),
set up once. Every other device's steps are one tap away.
- **On an iPhone,** the steps end with a shortcut the student makes in Shortcuts ("Study": Set Focus,
  Toggle, Study). Once its name is saved, "Silence my phone" above "Let's go" opens it in one tap
  (`shortcuts://run-shortcut?name=…`). The same link turns it off from the running clock and from
  "Session complete!".
- **On Android,** the steps end with Focus mode's quick settings tile, one tap before and after.

The card says why: a website cannot block other apps, the phone can. It also says that the clock
counts only the minutes the page is in front of the student (D179).

**Rejected.**
- **Detecting the apps opened during a session:** no browser tells a page which app is in front.
  The clock already stops counting when the page is left.
- **A browser extension that blocks the sites on a computer:** a separate product and a store
  account, the owner's choice like the native apps.
- **Asking for the shortcut before every session:** set once, a tap after.

**Disclosed.**
- The menu names are those of iOS 18, Android 15 and macOS 15 in English, French and Italian. A
  phone's maker or an older version can name them otherwise.
- Safari asks before opening Shortcuts the first time.
- Not tried on a real iPhone or Android phone, nor in Safari: checked in Chromium with an iPhone's
  and a Pixel's User-Agent at phone size, light and dark.

## D197. LaTeX on a card, read whole

**Asked.** The owner: "the latex formatting in the flashcard must be reviewed".

**Found.** A card drew only what D151 and D166 read from a LaTeX PDF: `^{…}`, `_{…}` and
`\frac{…}{…}`. The rest of the LaTeX a card is likely to hold stayed as typed: `$…$` and `\(…\)`,
Greek letters, `\le`, `\in`, `\to`, `\sqrt{…}`, `\mathbb{R}`, `\sin`, `\lim`, and `x^2` or `a_n`
without braces. A student types these, and a model writing cards may (AUDIT 130).

**Chosen.** `_maths` reads them before it draws:
- **Delimiters go.** `$$…$$`, `\(…\)` and `\[…\]` always do. A `$…$` pair goes when it holds a mark of
  mathematics or has no space at its ends: `$1$` is a number, "$5 and $10" stays money.
- **Symbols become characters.** About 120 commands become the character they name (α, ≤, ∈, →, ∑,
  ∫, ∞, ∀ …). `\mathbb{R}` becomes ℝ. A function's name stays upright with a thin space after it,
  none before its limits.
- **Marks are drawn.** `\sqrt{…}` is a root over its radicand. `\bar` and `\overline` draw a bar;
  `\vec`, `\hat`, `\tilde` and `\dot` draw their accents. `\text{…}` and `\mathrm{…}` keep their
  words; `\mathbf{…}` is bold. `\left`, `\right` and the spacing commands give way.
- **Bare scripts are scripts.** `x^2`, `e^x` and `a_n` are drawn as `x^{2}`, `e^{x}`, `a_{n}`. A
  single sign or a run of digits after a letter, a digit or a bracket, never inside a word:
  `snake_case` stays.

A command it does not know stays as typed. Everything is escaped first, so no markup gets through.
The model is told the card draws `\frac` and `\sqrt` too.

**Rejected.** KaTeX: complete, but a new dependency of about 300 KB with its fonts, on every page
of cards, for what a hundred lines of rules do for the LaTeX a card holds. It needs the owner's yes
(dependencies), and stays the way forward if matrices or aligned equations become common.

**Disclosed.** No matrices, no environments (`\begin{…}`), no limits set over a sum (they stay at
its side, as inline mathematics). Checked in Chromium only, at phone size, light and dark.

## D198. Distracting sites blocked during a session, on a computer

**Asked.** The owner, after D196: "we block social media, not the user".

**Chosen.** A browser extension, `extension/`, for Chrome, Edge and Brave (Manifest V3). While a
focus session runs it sends Instagram, TikTok, Facebook, Messenger and WhatsApp Web
(`service.LOCK_SITES`) to a calm page instead: "This site is paused while your study session runs.
Back at 10:03", with a button back to the session. Tabs already open on them go there too.

How it knows, and what it does not know:
- **The pages say when.** Every page of a plan carries `data-focus-until` on `<body>`
  (`service.focus_until`): when the session under way is taken to end, or nothing. That is its
  length, plus a 5-minute pause per 25 minutes with the rhythm (D178), plus 15 minutes; or 3 hours
  for a session without a length.
- **The content script reads one attribute.** It runs on a plan's pages only and reads that
  attribute and nothing else. The background turns on the browser's own blocking rules
  (`declarativeNetRequest`) until then, or until a page of the plan says no session runs. Ending
  or cancelling the session lifts the block at the next page.
- **Nothing leaves the device.** The extension never sees what is browsed and sends nothing. It
  asks for the five sites and three permissions: blocking rules, storage, alarms.

Checked by loading it in Chromium: Instagram opens with no session, goes to the calm page during
one, and opens again once it is cancelled.

**Phones.** A website cannot block an app (D196). Blocking on phones needs an app of the study
plan's own for each phone:
- an iPhone app using Apple's Screen Time API (FamilyControls), with Apple's Family Controls
  entitlement and a developer account;
- an Android app using usage access and an overlay, within Google Play's rules.

Both are decisions on accounts, cost and the app stores, and are the owner's. Until then the focus
page keeps D196's steps for the phone's own Focus.

**Rejected.**
- **Reading the plan from the extension through an address and a key:** the extension would hold
  the plan's key. The attribute on the plan's own pages needs no key.
- **Blocking without a redirect** (Chrome's error page): a calm page that says until when is kinder
  and costs only the five sites' permission.

**Disclosed.**
- Not published: the owner publishes it (a Chrome Web Store account), adding the hosted app's
  domain to the pages the content script runs on. Only the demo and `localhost` are listed.
- A session left without opening the plan again stays blocked until its end time.
- Firefox and Safari not tried.

## D199. A card's mathematics typeset by the browser

**Asked.** The owner, after D197: "latex still does not render amazingly well i must say".

**Why it did not.** D151, D166 and D197 drew mathematics with spans: a superscript a `<sup>`, a
fraction two stacked boxes, a root a border. It read, but it was not typeset: letters stood
upright in the page's sans-serif, a sum's limits sat at its side, a matrix could not be drawn.

**Chosen.** MathML, which the browsers the app supports typeset themselves (Chrome and Edge since
109, Safari, Firefox), in the device's mathematics font, as a LaTeX document is typeset. The server
reads the card's LaTeX into it (`web/mathml.py`), no script and no library:
- **What it draws.** `x^{2}` and `a_n` are `<msup>`/`<msub>`; `\frac` is `<mfrac>`; `\sqrt` and
  `\sqrt[3]` are roots; `\sum`, `\prod` and `\bigcup` set their limits above and below; `\lim` its
  limit underneath; `\int` its limits at its side. The matrix environments, `cases` and `aligned`
  are tables in their brackets, `\left…\right` stretches its fences, and accents stretch over what
  they mark. `\mathbb` and `\mathcal` give their letters; `\text` keeps its words. About 150 symbols
  are set as identifiers or operators, as LaTeX sets them.
- **What is mathematics.** What `$…$`, `$$…$$`, `\(…\)` or `\[…\]` hold, and, without them, a run
  of signs around a mark of LaTeX that no word interrupts. That is how notes read from a LaTeX PDF
  mark it: "the map f: R^{n} → R^{m} is of class C^{1}" typesets `f: R^{n} → R^{m}` and `C^{1}`
  and leaves the words. A run never starts inside a word, so `snake_case` stays.
- **How it is set.** A formula alone on a card is set apart, as display mathematics. A list of
  cards keeps every formula in its line (`maths_inline`).
- **When it cannot be read.** What cannot be read, such as a brace left open, falls back to D197's
  spans. Everything is escaped. A command it does not know shows as typed.

The model writing cards (D138) is now asked for each formula in LaTeX between `$` signs.

**Rejected.** KaTeX or MathJax: complete, but a library of hundreds of kilobytes run in the page.
The app's pages work without their scripts, and KaTeX's HTML output needs style attributes that
the app's Content-Security-Policy refuses. MathML is markup the server writes.

**Disclosed.**
- How good it looks depends on the device's mathematics font:
  - Apple's devices have STIX Two Math, and Windows has Cambria Math.
  - Android and Linux may have none, and then fall back to an ordinary font; the structure stays,
    the glyphs are plainer.
  - Shipping Latin Modern Math (GUST Font License, about 400 KB, loaded only by a page with
    mathematics) would make it the same everywhere: the owner's choice, as a new asset.
- Not every LaTeX command is read: `\overset`, `\stackrel` and `\substack` are not, nor
  environments other than the matrices, `cases`, `aligned` and `array`.
- Checked in Chromium only, at phone size and 1280 px, light and dark, with Latin Modern Math
  installed.

## D200. The mathematics font shipped

**Asked.** D199 left the choice open: Android and Linux may have no mathematics font, so their cards
fell back to plainer glyphs. The owner: "font della matematica scaricalo".

**Chosen.** Latin Modern Math 1.959 (B. Jackowski, P. Strzelczyk, P. Pianowski, for the TeX users
groups), the font of LaTeX's own output, from CTAN's `fonts/lm-math`.
- **The file:** `static/fonts/latinmodern-math.woff2`, 391,676 bytes. It is the unmodified OpenType
  font in WOFF2: every table is identical to the original's except `head`, whose checksum WOFF2
  recomputes. The original is 733,736 bytes.
- **The licence:** the GUST Font License (an instance of the LaTeX Project Public License). It ships
  beside the font with the font's README and manifest, as the licence asks.
- **When it is loaded:** an `@font-face` names the device's own copy first (`local()`) and the app's
  file after it. The browser fetches a font only when a page draws one of its glyphs, so only a page
  with a card's MathML downloads it, once, and keeps it under the app's versioned name (D106). It is
  not preloaded and not kept offline by the service worker.

**Rejected.**
- **STIX Two Math** (SIL Open Font License, about 500 KB as WOFF2): equally good. Latin Modern is
  what students see in their LaTeX notes, so a card reads like the notes.
- **The OpenType file as it is:** almost twice the bytes, for the same glyphs.
- **A font from a CDN:** the app ships its own files, so that no third party sees a student's visit
  (D139).

**Disclosed.**
- A card offline, before the font was ever fetched, falls back to the device's font.
- Checked in Chromium: the app's file loads on its own (under another name, since this machine has
  Latin Modern Math installed), and a formula renders in it. Not tried on a real Android phone.

## D201. Spanish everywhere

**Asked.** D193 put Spanish at the door only: the front page, the account's pages and their e-mails.
The owner: "spagnolo va ovunque".

**Chosen.** The app speaks Spanish as it speaks French and Italian.
- **Every sentence:** 3,575 sentences in `locales/es.py` (D193's 232 among them) and the scripts' 126
  in `static/i18n.js`. Each one was checked by a script to keep its `{placeholders}` and its markup.
  `tests/test_i18n.py` now checks Spanish like the other two.
- **The tone:** informal "tú", as the French and Italian use "tu"; never Spain's "vosotros": two
  people are "los dos" ("los dos ven"), understood wherever Spanish is spoken.
- **A plan in Spanish:** a browser that asks for Spanish gets a plan in Spanish, and Settings offers
  Español. Dates and numbers were already Spanish (D193): "lunes 19 de octubre", "1,5".
- **Moodle:** the words of the way to Moodle's calendar link (D154) come from Moodle 4.5's Spanish
  language pack (`lang/es/calendar.php`), read from Moodle's own download.
- **AI:** the model is told to write in Spanish for a Spanish plan, as for French and Italian.
- **Tasks typed in Spanish:** read by rules, like D148's Italian. That covers the weekdays and months
  (with the "de" of "15 de octubre de 2026"), "a las 18", "6 horas", "una hora", "90 minutos",
  "mañana" (but not "la mañana", the morning), "pasado mañana", "hoy", "esta noche",
  "dentro de 2 semanas", "en 3 días", "la semana que viene", "el próximo martes", and "para el" or
  "antes del" before a date. These are tested in `tests/test_ai.py`.
- **The front page's pictures:** taken again in Spanish, by a fourth student in the screenshots'
  class (`benchmarks/landing_server.py`). `LANGS=es` takes one language's pictures only.

**Rejected.**
- **Machine translation at run time:** it sends every page's words to a third party, and the result
  could not be checked before a student reads it.
- **Spanish only for the main screens:** a page half in Spanish and half in English is what D193
  avoided.

**Disclosed.**
- Not written by a native speaker: the owner's to review, as the Italian (D34) was.
- Course names still match by their words, so "estadística" does not find "Statistics".
- Checked in Chromium only, by the pictures of six screens, light and dark.


## D202. The to-do page takes the whole page, and the ten proposals

**Asked.** The owner approved all ten proposals for the to-do page (7 to 16: templates, a page per
course, questions for the teacher, lines that come back, a reminder at an hour, a list with the study
group, dragging and "/", links as labels, a note to a flashcard, how much fits today). Then, on a
screenshot of D195's page: "there is so much free room we need to EMPLOY THE WHOLE PAGE SPACE like a
notion page, when hovering on a thing a bin should show to delete, formatting could be included".

**Chosen.**
- **The whole page:** the page takes the window's width (`main.site.todo-wide`). The list sits beside a
  column with three cards: today's fit, the templates, and the plan's other tasks.
- **Two views:** a table, D195's, and a board (`?view=board`) with the open lines in six columns: late,
  today, tomorrow, this week, later, and no day. A card dropped on a column takes that column's day.
- **A bin on hover:** each line shows a bin and a grip under the pointer. On a touch screen the bin is
  always shown, faintly.
- **Formatting:** `**bold**`, `*italic*`, `~~struck~~` and `` `code` `` are drawn over the line's field
  until it is edited; the marks stay in the words (`service.todo_parts`).
- **Questions (9):** a line that ends with "?", or starts with "? ", is a question for the teacher. It
  is ticked off when answered, and Today's list of things to do leaves it out.
- **Links (14):** an address in a line is kept apart, up to three, and shown by its name. That name
  comes from the course's materials (D174) when the address is there, else from its file's name with
  the file's kind (PDF, DOC, PPT, XLS), else from its site. Only http and https addresses are kept.
- **Lines that come back (10):** "every Monday" (or "chaque lundi", "tous les lundis", "ogni lunedì",
  "tutti i lunedì", "cada lunes", "todos los lunes"), or every day. Ticked off, such a line is written
  again for its next day, once, with its own task if it had hours.
- **A reminder at an hour (11):** a line with an hour and no hours of work reminds the phone at that
  hour, once. The reminder may be up to five minutes late if the server was asleep, never later. It is
  sent whatever the sessions' reminders say, because the student asked for it.
- **A note to a flashcard (15):** a note written "term: definition", read by D84's rules, offers
  "Make a flashcard" when it has a course. The card goes to that course's deck, in this week.
- **Templates (7):** three lists: prepare the exam, hand it in in steps, and the week's review. Each
  comes with its heading, and with a course if one is chosen.
- **How much fits today (16):** the column compares two numbers.
  - The hours still to do: those of the tasks of the lines due today or earlier, less the share of
    their blocks already done.
  - The free hours left today: from now to bed, less the classes, tests, busy times and the plan's
    other study still to come.

  When the work does not fit, it offers to move the last such line to tomorrow, its task's day with it.
- **A page per course (8):** a course's page lists the course's lines (to do, notes, questions), and a
  line written there takes the course.
- **Keys:** "/" at the start of the new line offers the kinds, read from the page's own line of keys.
  Ctrl+Enter ticks the line being edited; Ctrl+B and Ctrl+I add the marks. A line is dragged by its
  grip to a new place.

**Rejected.**
- **A rich-text editor:** it means a library and HTML kept in a plan; Markdown's marks are words, safe
  to keep and to show.
- **Moving a deadline from the board:** the board moves a line's day; a task's due date moves only
  through "Move to tomorrow", which says so.

**Disclosed.**
- **Not built yet:** the list shared with a study group (12). It needs the groups' own table and who
  may write in it, and comes with the next slice.
- **Reading by rules:**
  - An hour is read as the new-task sheet reads one: "at 10:00", "alle 10", "a las 10", "10h".
    English "at 10" alone is not an hour.
  - "every" is read in four languages only.
  - Two lines that come back on the same day each keep their own task.
- **Notes and cards:** a note without a course offers no card, because a card belongs to a course's
  deck.
- **The fit's numbers:**
  - They count the hours written in the lines' tasks, not the time a student really needs.
  - The free time is the plan's, with nothing unexpected; a line without hours counts zero.
- **Dragging** needs the script and a pointer. Without them a line still moves up and down through its
  menu, and a card on a phone stays in its column.
- **Browser check:** in Chromium only, at 1800px dark, the board and phone size.

## D203. The front page's scenes: seven small films of what the app does

**Asked.** The owner, on the front page: "more animations like the ones that fill the calendar, even if
only for the landing page and not really in the app, to give the idea of what happens in the app and
draw students in". All six proposed scenes were chosen, "+ some motivation on seeing your grades
increase as a positive correlation with developing good studying habits", then "even more dopaminergic
and motivating".

**Chosen.**
- **Seven scenes** (`_landing_scenes.html`), each a dark card that plays once as it comes into view and
  again when scrolled back to (`scenes.js`):
  - a week's streak lighting up, a day missed and repaired, the streak badge unlocked;
  - the marks of students who test themselves against those who only reread;
  - Studying now: a classmate joined, a cheer, a streak kept in two;
  - the same day twice, an ordinary review app's fixed hours on top of the classes, and the plan's
    sessions in the gaps;
  - three steps: the timetable in, its exams found, the sessions on the calendar;
  - a self-test refilling a topic's memory;
  - notes becoming cards.
- **Rewards that are seen:** points that float up, numbers that count, confetti at the moments that
  reward (a badge, a joined friend, the marks), a tap's ring on the button pressed. Nothing loops (D93).
- **Their numbers are the app's** (`service._landing_scenes`, inside `landing_view`):
  - the streak: 10 points a day (`POINTS_DONE`), the 25-minute repair (`REPAIR_MINUTES`), and the tier
    the streak family gives for seven days (silver, D189);
  - the tube: a topic seen once and recalled "good", tested when FSRS-6 puts it at 72 % (17 days), then
    above 90 % for 30 days;
  - the cards: what D84's rules read in the scene's notes, in each language;
  - the marks: Yang and colleagues (2021, docs/REFERENCES.md yang2021), 222 classroom studies and 48,478
    students, testing raised achievement by g = 0.499. With bell-shaped marks, the average student who
    tests themselves scores above Φ(0.499) = 69 % of those who only reread.
- **Complete without motion:** each scene is drawn finished in the page. Only the script, with motion
  on, sets its parts back and brings them in. Without it, or under reduced motion, every scene stands
  complete, as D188's do.
- **Four screenshots fewer:** the scenes take the place of Progress, Community, a course's page and
  setting up as pictures (in four languages, light and dark: 32 files). Today keeps its two.

**Rejected.**
- **A grade that rises for one student:** the app does not see marks, and a single line that climbs
  would be a promise. The scene shows a study's average over many classrooms and says so.
- **Video files:** heavier, one per language and theme, and not drawn from the app's numbers.

**Disclosed.**
- The people, days and courses are made up; the captions say so.
- The marks figure is an average of many studies, not a promise; how much it carries to one student is
  not known, and the app never sees marks.
- The tube is FSRS-6's estimate with average weights.
- Checked in Chromium only, at 1440 × 900 and phone size, light and dark, with motion and without, in
  English, French, Italian and Spanish.

## D204. A study group's list

**Asked.** Proposal 12 of the to-do page, approved with the other nine ("Approvo: 7, 8, 9, 10, 11, 12,
13, 14, 15, 16"): a list kept with the study group. D202 left it for its own slice. Then, for the front
page: "inserisci la todo list nella landing page come una soluzione innovativa su lavori di gruppo
perché potete condividerne una" (put the to-do list on the front page as a new answer to group work,
because you can share one).

**Chosen.**
- **One list per group,** on the group's page (`#list`): any member writes a line, with a day if
  they like, and any member ticks it off, or opens it again. Each line says who wrote it, and a line
  ticked off says who ticked it, as the members' handles are already on the page (D28).
- **Its words drawn as on the to-do page:** D202's `**bold**`, `*italic*`, `~~struck~~` and `` `code` ``,
  and links shown by their names.
- **Taking a line off:** its author, or the group's owner, may. "Clear the lines done" takes off what
  was ticked, for everyone.
- **From one's own list:** a line's menu on the to-do page offers "Send to «group»", which writes it
  on that group's list with its day and links. The two lines then live apart: ticking one does not
  tick the other.
- **Beside the to-do page:** each group's open lines counted, the first three, and the list a tap
  away.
- **Limits:** 100 lines a group, 200 characters a line.
- **On the front page:** under "Can I do it with my friends?", a line says group work gets one list, and an
  eighth scene (D203's kind) plays it: three made-up classmates, a line sent from "your list", each
  line ticked off by someone other than who wrote it. The caption gives the group's size from the
  app (`social.GROUP_SIZE`). "New" is the page's word for it; no claim is made that no other app does
  this.
- **The data** (`group_lines`):
  - a group that goes takes its list;
  - a member who leaves keeps their lines on it, for the others;
  - a deleted plan's lines go with it, and a line it ticked off stays ticked, without a name;
  - a plan's copy (D43) holds the lines it wrote, under each group's name.
- **Blocks (D20):** a line by someone the reader blocked, or who blocked them, shows without a name.

**Rejected.**
- **One line shared by both lists, ticked together:** a line in a plan's document and a row in the
  groups' table would need to stay in step, and leaving a group would leave half a line.
- **Assigning a line to a member:** it makes a list a list of orders; anyone ticks.

**Disclosed.**
- Members see who wrote and who ticked each line. The group's page and the privacy page say so; the
  privacy page's line is the owner's to approve (C2).
- There is no notice when a line is added; members see it when they open the page.
- 100 lines and 200 characters are choices.
- Checked in Chromium only, at 1280 px and phone size, light and dark.

## D205. The front page's films, again: white on a light page, founded marks, and four more

**Asked.** On D203's films, from a phone: "they should obviously be white here" (the cards were dark on
a light page). Then: "I want the film about getting higher marks to have founded claims and more
motivating visuals, a film for the avatar you can make, one for importing courses from Moodle, put some
mathematical symbols in the flashcards' film, a film about focus." Also: more room between the story's
line, its label and the rest, and a taller phone in the first picture.

**Chosen.**
- **White on a light page:** the scenes' colours are tokens, white cards on a light page and dark ones
  on a dark page. Text colours are darker in light for their contrast.
- **The marks, founded:** the comparison is the meta-analysis's own, testing against studying without
  tests (Yang et al., 2021, g = 0.499), not "rereading only".
  - **The picture:** a class of 100. The middle student is above 50 of them; with self-tests the average
    student moves above 69, and the 19 dots light up one by one. The 69 is Φ(g), Cohen's U3, if marks
    are bell-shaped.
  - **Beside it:** Dunlosky et al.'s (2013) ratings, testing yourself of high utility and rereading of low.
  - **Where:** the film moves to "Does it really work?", with the evidence; D203's eight weeks of
    self-tests are gone, a dose the study does not give.
- **Four films, each with the app's own data:**
  - **The avatar,** made part by part (hair, glasses, on your head, clothes), each face laid over the
    last, then shown on a post. Its parts are the avatar page's (`AVATAR_PARTS`); the caption counts its
    skin tones, hairstyles and kinds of clothes.
  - **Moodle:** a made-up course page in Moodle 4's markup, at a reserved address (`example.edu`), read
    by `coursepages.moodle`. Each file lands on the week its section names, in each of the four
    languages, as the test checks.
  - **Focus:** an aim and its steps ticked, the ring filling over the session's minutes
    (`RHYTHM_WORK`), a classmate's cheer, then "Session complete!" with its points (`POINTS_DONE`) and
    the pause (`RHYTHM_PAUSE`).
  - **The cards with mathematics:** the notes carry LaTeX (an eigenvalue, the characteristic polynomial,
    the trace with its sum), read into cards by D84's rules and drawn as MathML (D199) on the notes and
    on the cards.
- **Where each film sits:**
  - Focus under "What keeps me going?", beside the streak;
  - the avatar under "Can I do it with my friends?", beside Studying now;
  - Moodle and the cards under "How do I start?", beside the three steps.
- **The story's head:** 40px under its line, 16px between its label and its title, and 48px before the
  questions.
- **A taller phone:** the first picture's phone is the whole screen of an iPhone 13 (390 × 844), as the
  installed app fills it. `benchmarks/landing_shots.mjs` took it again in four languages, light and
  dark, and now takes `SHOTS=` to retake only some pictures.

**Rejected.**
- **A rising line of one student's marks:** a promise, and the app does not see marks.
- **"69 % of those who only reread":** the study's comparison groups are not only rereaders.
- **The rewards to unlock (focus backgrounds and rings, avatar accessories by level):** the owner asked
  for them in the app, not in the films; they come in their own slice.

**Disclosed.**
- The marks are an average over many classrooms; the U3 assumes bell-shaped marks with equal spread.
- The Moodle page, the people, the session and the notes are made up. The app never signs in to Moodle.
- A page with mathematics now includes the front page, which downloads the mathematics font (391 KB,
  D200) once.
- Checked in Chromium only, at 1440 × 900 and phone size, light and dark, in English, French, Italian
  and Spanish.

## D206. Rewards to unlock: rings and backdrops for Focus, accessories for the avatar

**Asked.** With D205's films, the owner: "the possibility of unlocking different backgrounds and focus
rings as rewards of the app, this not in the film; and as rewards, accessories for the avatar as you
level up."

**Chosen.**
- **What unlocks what:**
  - the focus page's **rings** (Vine, Gold at 5, Aurora at 15, Sakura at 40) and **backdrops** (Plain,
    Dawn at 10, Forest at 25, Starry night at 50) come with the sessions timed with Focus and saved in the
    diary, the ones the insights already count (`_insight_inputs`: timed and checked by the heartbeats);
  - the avatar's **accessories** (a graduation cap at level 2, a laurel at 4, a crown at 6) come with the
    level of D189's crest, which never goes down.
- **Rewards** under You (`/p/<plan>/rewards`): every ring, backdrop and accessory, drawn as it will look;
  what is unlocked is chosen in one tap and saved at once (D165), what is not says how many sessions or
  which level are left, with a bar. Nothing is sold, and the page says so.
- **On the focus page:** the ring colours the vine (D179) and its leaves, Aurora a gradient; the backdrop
  is a disc inside the vine, the clock's words in the disc's own ink. The default look draws exactly as
  before.
- **On the avatar page:** an accessory still locked is a chip that cannot be picked, with a lock and its
  level; one already worn stays worn. The server refuses a locked one too (`set_avatar(level=)`).
- **At the end of a session:** "Saving this session unlocks: Gold", when saving it reaches a threshold.
- Each key is drawn by a class (`ring-*`, `bd-*`, `hd-*`); a look saved under a name this version does not
  draw falls back to the first.

**Rejected.**
- **Unlocks by points or streak:** points already rank the league (D189) and the streak has its garden;
  sessions timed with Focus tie the focus page's rewards to the focus page.
- **Rewards in the films:** the owner asked for them in the app only.
- **Buying a look:** nothing in the app is for sale.

**Disclosed.**
- The thresholds and the looks are choices, not measured. Whether unlocking brings more timed sessions is
  for the pilot; a reward for time on the clock may also reward leaving it running.
- The demo's students log their sessions without the timer, so their rings and backdrops start locked.
- Checked in Chromium only, at phone size and 1280 px, light and dark.

## D207. Focus that fits full screen, a calmer clock, and sounds to focus

**Asked.** With a screenshot of the focus page full screen on a laptop: "the focus is slightly off so
adjust this, make the time to circle ratio more comfortable to the eye, add the chance to put
concentration music, from a library of (nature, rain, binaural, sea, cosy café hum, jazz, classic,
fireplace)."

**Chosen.**
- **Full screen fits (AUDIT 137):** the page is centred with `justify-content: safe center` and scrolls
  in full screen, so a page taller than the window starts at the course's name. The dial there is at most
  60 % of the window's height.
- **The clock and its ring:** the digits' size follows the dial's (container units), so they keep the
  same share of the ring at every size:
  - minutes and seconds about half the ring's width; an hour's longer digits about three fifths;
  - weight 300 instead of 200, which reads from further away.
- **Sounds to focus,** under the clock: the eight the owner listed, each made by the browser as it plays
  (`static/sound.js`, the Web Audio API):
  - **noise shaped by filters, with random events:** nature (wind, leaves, birds), rain (hiss and drops),
    sea (two slow waves), fireplace (a roar and crackles), café (bands of voices at the pace of
    syllables, a cup now and then);
  - **binaural:** 200 Hz in one ear and 210 Hz in the other, over quiet noise;
  - **jazz:** a slow swing on four chords (piano, walking bass, brushes, ride);
  - **classical:** an arpeggio on the chords of Pachelbel's Canon (public domain) with its upper line.
- **How it is used:** one tap plays the sound last chosen; the list opens beside it, with a volume. The
  choice and the volume are saved on the plan as they change (D165). The eight are brought to about the
  same loudness, measured at the output in Chromium (RMS 0.033 to 0.040 at half volume), and a limiter
  keeps full volume from clipping.

**Rejected.**
- **Recordings:** each would be a file to license and fetch (a few MB each), and they would not play
  offline before their first fetch. If the owner wants real recordings of jazz or classical, that is a
  choice of sources and licences to make with them.
- **Starting the sound by itself:** browsers allow sound only after a tap on the page; the timer's page
  opens after a navigation, so the sound waits for one tap.

**Disclosed.**
- Whether any of these sounds helps a student concentrate was not measured here. Studies of background
  music and of binaural beats disagree, and the page claims nothing.
- The jazz and the classical are generated, not played by musicians, and the page says so.
- When the page is hidden, the browser slows its timers, so the sounds made of events (drops, birds, notes)
  may thin out.
- Checked in Chromium only, at 320 to 1600 px, light and dark, full screen at 1600 × 1000 and 1280 × 720.
  Not on a phone's speaker nor in Safari.

## D208. A course read from Moodle with the student's key, and a study plan from it

**Asked.** The owner: "probably the most important step is connecting the materials from Moodle and
parsing them, and so creating a structured plan of what to study, in what progression and how, even if
it requires API calls as long as they don't cost too much". Then: "hybrid: the student enters the
course's Moodle link as they already do, and the app downloads the contents, saves them in the course
and uses them to generate the study plan". Asked how the app signs in and what it keeps, the owner chose
the student's Moodle key, and the text and the plan, not the files.

**Chosen.**
- **The key, once:** the student pastes the key of Moodle's mobile web service, the one Moodle's own app
  uses. It is copied from the site's Security keys page (`/user/managetoken.php`), which the app links
  to.
  - The app asks Moodle `core_webservice_get_site_info` and keeps the key only if
    `core_course_get_contents` is among its functions.
  - The key is sealed as the calendar's link is (D175). Moodle's answer names the student; only the
    site's name is kept.
  - "Forget it" on Connections drops the key, and Moodle can reset it.
- **Reading a course:** for each course linked to its Moodle page (D163), one tap ("Read its materials
  and plan the study"):
  - `core_course_get_contents` gives the sections. They become the course's materials on its weeks, by
    the same rules as a saved page's (D174), now shared (`coursepages.sections`).
  - Files of notes' kinds (PDF, PowerPoint, Word, LibreOffice, Markdown, text) on the course's own site
    are downloaded with the key in their address: at most 60 files, 10 MB each, 120 MB a course. A
    video, an archive, or a file on another site is never fetched, so the key never leaves the
    university's site.
  - Each file is read by `notefiles` (D134), its first 12,000 characters kept as text (`course_texts`,
    deleted with the plan, in its copy), and the file dropped.
- **The plan, week by week:** the topics in the order to learn them with their key points, what to know
  first, and how to study them, as one of six kinds the tips rest on (read, test yourself, worked
  example, exercises, summary, exam practice).
  - **With the model:** when the student said yes to AI (D12), Claude Haiku 5.5 writes it in one call.
    The course's text is cut at 160,000 characters, under 100,000 tokens even at two characters a token,
    so it stays at Haiku's lower price. The answer is kept to its shape and to the course's weeks
    (`studyplan.checked_plan`).
  - **Cost:** 0.009 to 0.013 USD a course, 0.08 USD for six courses, and 755 courses under the monthly
    cap of 10 USD (`benchmarks/syllabus_cost.py`).
  - **Without the model,** the rules plan it from the files' names and headings, and the "how" from the
    kinds of files there are.
  - **Where it shows:**
    - the plan's topics go on the week's sessions (D81), unless the student gave the course's topics;
    - the course's page shows the plan week by week, the current week open;
    - the focus screen shows this week's topics and how.
- **Privacy:** the privacy page now says the key is kept encrypted and used only to read the linked
  courses, and that the files' text goes to Anthropic when a study plan is asked for with AI on. Both
  lines are the owner's to approve (C2).

**Rejected.**
- **The student's password, exchanged for a key** (`login/token.php`): it fails with a university's
  single sign-on, and asking for another site's password frightens.
- **Keeping the files:** copies of teachers' slides on the app's server, and disk the pilot does not
  need. The text and a link to each file on Moodle are kept.
- **The university's agreement first** (docs/CURRICULUM.md §5a): the owner's choice, made knowingly.
  Whether a university's terms allow it is the owner's to ask.

**Disclosed.**
- Tried against a made-up Moodle written for the tests (the shape of Moodle 4.5's answers, read in its
  source), not against a real university's Moodle.
- A university can turn its mobile service off for apps; the app then says so, and a saved page still
  brings the links (D174).
- With single sign-on, the key usually appears only after the student signs in once to the Moodle app.
  To be checked on the owner's Moodle.
- The model's plan has run only against a fake provider here (no key), like every AI feature (D12). The
  page says it may miss or mix things up.
- Checked in Chromium only, at phone size and 1280 px, light and dark.


## D209. Planning a course from Moodle, step by step

**Asked.** The owner, about D208: "i need a tutorial, in the app too because i cant find it".

**Why it was hard to find.** D208's button sat on a course's Moodle card only once the course was linked,
and the key was given on Connections, another page. A student who had not linked a course saw neither, and
the demo's students had no course linked, so the demo showed nothing of it.

**Chosen.**
- **One page, three steps** (`/p/<plan>/guide/moodle`, `service.moodle_guide_view`):
  1. link a course to its page on Moodle;
  2. give the key, once;
  3. read a course and plan it.
- **It knows where the student is.** Each step says whether it is done, and the first one not done is lit.
  - The key's field is on the page once the site is known, and saving it comes back to the next step.
  - Each linked course has its "Read and plan" button there, and each planned course its "See the plan".
- **Pictures drawn in HTML,** not screenshots: the browser's bar with the course's address (the student's
  own Moodle once known), and the Security keys row to copy. They follow the language and the theme.
- **Answers for what goes wrong:**
  - no key on the Security keys page;
  - Moodle refusing the key;
  - a Moodle that lets no app read;
  - files not read;
  - where the Moodle's address is.
- **What the app keeps,** said once more on the page: the address, the key sealed, the files' text, the
  plan; never the password.
- **Where it is found:**
  - on Courses, above the list until a course has its plan, then beside it;
  - on every course's Moodle card;
  - on Connections, in the key's row.
- **The demo shows it done.** Each demo student's algebra course is linked to a made-up Moodle
  (`moodle.example.edu`), its key given and its files read and planned by the rules, so the plan is on the
  course's page and this week's part on Focus.
  - `cps demo` serves the same made-up Moodle (`showcase.demo_moodle_call`, `demo_fetch_file`), so
    "Read it again" works there too.
  - Any other site goes to the real web service.
  - The demo never asks the model for a plan (`read_moodle_course(ai=False)`): no visitor asked for one.

**Rejected.**
- **Spark's tour for it:** a tour shows once and is gone; a page stays where the student can find it again.
- **Screenshots of Moodle:** they show one university's theme in one language, and go stale with Moodle's
  versions.
- **A row under You:** Courses, the course's card and Connections are where a student looks for it.

**Disclosed.**
- The made-up Moodle's links (the course's pages, Security keys) lead nowhere: `example.edu` is not a site.
- Moodle's menu words (Preferences, Security keys) are Moodle 4.5's in the app's language, which may not be
  the student's Moodle's.
- Checked in Chromium only, at 1280 px and phone size, light and dark.

## D210. Sounds to focus that sound real: recordings in the public domain, and lo-fi

**Asked.** The owner, about D207's sounds: "the sounds for focus are not really what they are meant to be,
pick better more earthy vibes, add lo-fi, i want the hum and chatter from the café, the rain droplets on
the window, the crepitio of the fire".

**Why D207's fell short.** Noise through filters and generated notes are a likeness: no synthesis here
makes the voices of a café or a log that cracks.

**Chosen.**
- **Recordings, under CC0 only** (`cps/focussounds.py`): every sound but binaural, from Freesound and the
  Internet Archive. CC0 asks nothing, so each file can be cut, levelled and shipped with the app.
  - Each licence was read on the recording's own page.
  - The notice (`static/sounds/NOTICE.md`) and the focus page name each one, its author and its page.
- **Chosen how:** among Freesound's recordings under CC0 for each kind, the most downloaded, then the
  steadiest stretch of a minute or more (no frother, no slammed door). The steadiness is measured by the
  loudness of each second; the choice was not made by ear here.
  - Nature: birds in a forest on a summer morning. Rain: rain on a glass window, recorded indoors.
  - Sea: waves on a shore. Café: a coffee shop in Vienna, its voices and cups. Fire: a wood fire crackling
    close by (Felix Blume).
  - Lo-fi, new: a loop of 36 bars at 87 beats a minute, made to loop.
  - Jazz: slow jazz chords on a piano. Classical: Bach's Prelude No. 1 in C major (BWV 846), played by
    Kimiko Ishizaka, who released her Well-Tempered Clavier under CC0.
- **Loops without a seam** (`benchmarks/focus_sounds.py`, which makes the files again):
  - An ambience loops after 60 to 80 seconds, its seam an equal-power crossfade of 5 or 6 seconds.
  - A piece of music plays to its end, rests, and starts again.
  - Each file keeps a quarter of a second of the loop's other end on both sides, and the page loops between
    them. A decoder that adds a few milliseconds at the start then still joins the loop on the same samples.
  - Decoded by ffmpeg, each file comes back at its loop's length plus the two margins, within a millisecond.
- **One loudness:** every loop at −24 LUFS, the fire at −27.7. Its crackles peak 33 dB over its average, so
  a look-ahead limiter holds them under −2 dBFS.
  - At the page's output in Chromium, measured by the same meter (`benchmarks/focus_loudness.mjs`), the
    recordings sat 5.5 to 8.6 LU under binaural, which D207 had matched to its other sounds by their
    RMS. The recordings are raised 3 dB (`RECORDED_TRIM`) and D207's own sounds lowered 2.5 dB, together:
    measured again, every recording is within 2 LU of binaural at the middle volume, the fire 3.3 under.
- **Fetched only when played:** 7.9 MB in all, each file 0.8 to 1.2 MB (MP3, about 115 kbit/s for an
  ambience and 100 for music).
  - Each comes from the app's own files under the Content-Security-Policy, kept for the visit and by the
    service worker.
  - Offline before its first fetch, D207's own version of the sound plays instead (the jazz's for lo-fi).
- **Binaural stays made by the browser:** two tones a few hertz apart are what it is.

**Rejected.**
- **Recordings under CC BY, CC BY-NC or Pixabay's licence:** each sets conditions to keep for as long as the
  file is shipped.
- **Better synthesis:** voices and wood cannot be made convincingly from filters.
- **Longer recordings:** a minute or more of an ambience does not show its seam, and a longer file costs a
  slow network more for nothing heard.

**Disclosed.**
- Nobody listened to the choices here: they rest on titles, tags, downloads and measured steadiness. A
  sound the owner does not like is changed by one line of `focussounds.py` and running the benchmark.
- Freesound's files are its previews, MP3 at 128 kbit/s, encoded again at 100 to 115.
- Whether any sound helps focus was not measured, and the page claims nothing.
- Checked in Chromium only: each sound plays, the loudness was measured at the output, and a refused
  download plays the browser's own version. Not tried on a phone's speaker nor in Safari.

## D211. Moodle without copying and pasting, and fast

**Asked.** The owner, trying D209's guide on their own Moodle: "it's taking ages to plan this", "it takes
time to copy and paste everything", "all the links from all courses".

**Why it was slow.** D208 read a course in one request: every file downloaded one after the other, each PDF
read whole with the layout reading meant for flashcards (D151, D166), then the plan. The page waited for
all of it, a minute or more on a small server, with a spinner. And each course had to be opened on Moodle
and its address pasted, one by one.

**Chosen.**
- **The key comes first and finds the courses.** With the key, Moodle's mobile web service lists the
  courses the student is enrolled in (`core_enrol_get_users_courses`, read-only, given the student's own
  number from `core_webservice_get_site_info`).
  - Each plan course not yet linked is linked to the Moodle course whose name holds all its words
    (`studyplan.match_courses`): folded, a Roman numeral as its number, small words in seven languages
    dropped, a capital letter alone kept as a group's label ("Statistics A" is not "Statistics B").
  - The closest wins when several hold the words (fewest left over); the most specific plan course chooses
    first ("Algebra 3" before "Algebra"); two as close, or none, are left to the student.
  - A course already linked is never taken over.
  - The rest are chosen from the list in a menu, on the guide and on the course's Moodle card; pasting an
    address stays, for a Moodle that does not list courses.
  - The key may now be given before any course is linked, with the Moodle's address typed beside it; the
    link to its Security keys page follows the address as it is typed.
  - The guide's steps are now: the key, the courses linked, the courses planned.
- **A plan at once, then a fuller one.** "Read and plan" answers in the time of one call to Moodle: the plan
  from the course's sections and its files' names (`read_moodle_course(files=False)`, `by: "names"`), and
  the number of files still to read. The files are then read after the page has answered, in the background
  (`read_moodle_files`), and the plan made again from their text.
  - Files are downloaded six at a time (`MOODLE_READERS`).
  - A PDF is read for its plain text up to 12,000 characters (`notefiles.QUICK_CHARS`), its first pages,
    the pages after not even opened; the layout's reading stays for flashcards.
  - How far it is ("12 of 24 files read") is kept every three files in its own table (`moodle_reading`),
    apart from the plan's document: written there, it raced the student's own changes (in a test, a language
    changed while the files were read failed on a conflict), so a reading never blocks an edit.
  - The pages show it: the guide and the course's page have a meter, moved every three seconds by `ui.js`
    from `/p/<plan>/moodle/reading`, and the page loads again once the course is read. Without the script,
    a link shows how far it is.
  - Moodle's refusal is kept in its place and said; a reading that has not moved for ten minutes (the
    server restarted meanwhile) is shown as stopped, with "Read it again".
  - Whatever the student changed meanwhile stays: only the course's materials, plan and topics are merged
    into the plan as it is then.
- **"Plan all my courses" in one tap** on the guide: every linked course not yet planned from its files,
  each planned from its names at once, their files read one course after the other.
- **The demo's made-up Moodle lists six courses** (both years', as a second-year student's Moodle still
  lists the first), each with made-up weeks, so "Plan all my courses" works in the demo.

**Rejected.**
- **Waiting with a spinner while reading faster:** however fast, a course of sixty files on a small server
  takes long enough to look broken.
- **Reading only the files' names:** the model needs their text for a plan worth having (D208).
- **Keeping the progress in the plan's document:** see above.
- **Linking courses by their codes:** a timetable's export rarely carries Moodle's course code; their names
  come from the same catalogue.

**Disclosed.**
- Matching is by the words of the names, tried on names written for the tests and the demo, not on a real
  university's list; a course named differently on the timetable and on Moodle is left to the student.
- The list read is kept with the plan (names and numbers, at most 80); the privacy page says so (the
  owner's to approve, C2).
- A reading in the background lives in the server's process: a restart stops it, and the page says so.
- Six at once, three seconds, three files, ten minutes and 12,000 characters are choices, not measured.
- Tried against a made-up Moodle only. Checked in Chromium only, at 1280 px and phone size, light and dark.

## D212. Moodle as each teacher uses it: the weeks when it says them, else its order

**Asked.** The owner, after D211: "none of our professors uses moodle in a homogeneous standardised way, so
we need to take into account that moodle only serves to parse lecture materials week by week if done
properly or else just for the topic progression, whilst we want to maintain the flexibility in case one
day the app is deployed to institutions that do use it as it should be used. again, in our uni moodle is
not used to schedule exams or deadlines".

**What D174 and D208 did.** A course's materials were placed by what their sections and names say: a date
or a week ("28 settembre - 4 ottobre", "Week 3"), a lecture's number ("Vorlesung 2", "L3", "Slides_03").
A course kept as many teachers keep theirs, a section per chapter or topic ("Integrali", "Chapter 3:
Series") or every file in the first section, placed nothing: everything went to "the whole course", and
the plan had no week.

**Chosen.**
- **Two ways to read a course, chosen by the course itself** (`coursepages._in_order`), for Moodle's web
  service (D208) and a saved Moodle page (D174) alike:
  - the sections that hold material are counted; when half of them or more place something (a week, a
    day, a lecture), the course is read by its weeks, as before;
  - else it gives an order: each section is a step of the course (`Material.step`), and every file in it
    goes with it, whatever number it carries;
  - with every file in the first section and nothing naming a week, each file is a step, in order; what
    names the whole course (a syllabus, a course guide, a reading list, a calendar, in five languages)
    stays for the whole course, and fewer than three files make no order;
  - exam practice stays on its shelf either way.
- **An order is spread over the weeks of lectures** (`service._material_places`), as a list without weeks
  is (D187): each step starts in the week where its share of the timetable's lecture hours begins.
  - The rules' plan goes on from the last step in the weeks between (`rules_plan(continued=True)`), each
    such week saying "going on from week N", so every week of lectures has its part; the sessions' topics
    take each step once.
  - The model is told that the files were spread and is given every week, those without files too, to
    plan them all in the materials' order (`ai.plan_prompt(in_order=True)`).
  - The plan and the course's materials say it: "This course's Moodle gives its order, not its weeks";
    a file is moved to another week on the materials' page (D174's move), and stays there when the course
    is read again.
- **A Moodle that names its weeks is read as before:** an institution that keeps Moodle week by week, with
  dates or numbered lectures, gets its weeks (the generality cases of D174 are unchanged, and now also say
  they are not read in order).
- **Exams and deadlines never come from a course on Moodle.** Exams come from the timetable, or the student
  adds them; deadlines the student adds, or from Moodle's calendar (D148) only where teachers use it. The
  guide says so; setting up's "From Moodle" and Connections' row now say "only if your teachers put
  deadlines on Moodle's calendar", and Connections no longer lights its button when the calendar is not
  linked.
- **The demo shows both:** Algebra is kept week by week, Advanced Statistics and Probability Theory a
  section per topic with no week named.

**Rejected.**
- **Asking the student how each course's Moodle is kept:** the sections say it, and the plan says what was
  read; a question per course is friction (D165).
- **Weighting each step by its number of files:** a chapter with ten exercise sheets is not ten times as
  long; each step has an equal share of the hours, as D187's chapters do.
- **Reading a section's number as its week** ("Topic 3", "Section 3", Moodle's default names): a topics
  course's third section is its third subject, not its third week.

**Disclosed.**
- Half the sections, three files and the course-wide words are choices; tried on Moodle pages and web
  service answers written for the tests and the demo, not on a real university's courses.
- An even pace no course keeps: a long chapter gets the same weeks as a short one until the student moves
  its files.
- Checked in Chromium only, at 1280 px and phone size, light and dark.

## D213. The backbone: from Moodle to a plan of when, what and how to revise

**Asked.** The owner, on their own Moodle, with four screenshots (an algebra course's four lectures in its
first week and nothing after week 2; three courses at "0 files read"; the courses reached by small names in
the sidebar): "1st it is not intuitive to click on cours written this little engaging and popping out way,
2nd and foremost this pipeline of moodle connection -> materials retrieval -> analysis and parsing of
materials spread over the lecture weeks for planning WHEN, WHAT, and HOW to revise is LITERALLY THE
BACKBONE of a study planner so this has to be EASY, INTUITIVE, EFFECTIVE".

**Effective: where each file goes** (`service._material_places`). A course's files are placed, most
trusted first, by:
1. the days and weeks their names or sections give ("28 settembre - 4 ottobre", "Week 3"), as before;
2. the day each was put on Moodle (`timecreated`, which Moodle's web service gives with each file), when
   the course's files went up over at least three of its weeks: a teacher who uploads as the course goes.
   A file put there at the weekend is for the week after; before the term, for the first week; in a week
   without classes, for the next. Not used when everything went up at once (before the term, or a course
   copied from last year): those weeks say nothing;
3. a lecture's number ("L3", "Lecture 3", "Slides_03") as the timetable's class of that number, only when
   the numbers keep up with the classes held so far, at least half of them: "L1" to "L4" in a course's
   second week are its classes (D174's pages), four "lectures" after forty classes are chapters (AUDIT 140);
4. else the order the numbers or sections give, spread over the weeks of lectures (D212).
The plan says how: by the weeks named (nothing to say), "each file is in the week your teacher put it on
Moodle", or "its order, not its weeks"; a file is moved to another week on the course's materials, and
stays there. With files placed by when they went up, a week without a new file goes on with the last
part, as in an order, and the model is told so and given every week.

**Easy: reading that says what it does.** "Plan all my courses" reads them one after the other; those
waiting their turn say "Waiting for the courses before it" rather than "0 of 22 files read", and are
called stopped only after 45 minutes; a course whose reading starts says so at once; the guide's row puts
the course's name above its meter; the reading in the background keeps the student's language (AUDIT 141).

**Intuitive: Courses is the plan's home** (`service.plan_hub`, `courses.html`).
- **On a laptop, Courses is a section of the sidebar** with its icon, after Today, Calendar and Community
  (D153 put Community third), not only the small heading above the list of courses.
- **The Moodle side's one next action, at the top:** "Connect Moodle" before the key; "Plan all my N
  courses" when courses are linked and not planned, with a link to choose those not linked; while files
  are read, every course's files together on one meter; nothing once every course is planned.
- **Each course a card:** its name and exam; this week's part of its plan, what to study (its topics) and
  how (Read, Test yourself, Exercises…); how it was planned ("Planned from 24 files on Moodle", "each file
  in the week it was put on Moodle", "in its order, spread over its weeks"), its meter while read, or its
  own next action ("Plan it from Moodle", "Link it to Moodle"); its weeks taught and cards below.
- **A course's page opens on its study plan,** week by week, the Moodle card under it.

**Rejected.**
- **Asking the student, course by course, how their teacher keeps Moodle:** the files say it; a question
  per course is friction (D165). A file in the wrong week is moved in one tap.
- **Trusting a lecture's number always (D174) or never:** both fail, on the owner's two kinds of course.
- **Reading the courses all at once:** six downloads per course, three courses at once, on a small server;
  one after the other, the first plan fills sooner, and the others say they wait.
- **A new page for the plan:** Courses already is where a course's plan lives; it now shows it.

**Disclosed.**
- Three weeks, two days, half the classes and 45 minutes are choices, tried on a Moodle written for the
  tests from the owner's screenshots, not on their real course: a teacher who uploads a week ahead puts
  files a week early; one who uploads the first half before the term crowds it in week 1.
- A file's upload day is Moodle's `timecreated`, else `timemodified` (a file replaced later counts from
  its replacement); a saved page (D174) has neither, and keeps rules 1, 3 and 4.
- Checked in Chromium only, at 1440 × 900 and phone size, light and dark.

## D214. Courses rebuilt around the week: this week course by course, and the semester

The owner, on their own Moodle after D213: a course ended on «Moodle n'a rien donné pour ce cours : est-ce le
bon cours, et y es-tu inscrit ?», a page of its own with one button back; then "ricomincia tutto il sistema
dell'upload da moodle, la lettura dei materiali e la pianificazione attraverso il nostro engine, mostrami in
maniera trasparente come funziona, poi proponi dei design ergonomici ed intuitivi per la pagina dei corsi".
The whole pipeline was traced on a Moodle written from their screenshots (the trace and three designs were
shown to them as a page), which found three defects (AUDIT 142, 143, 144). Of the designs, "i like C but i
also like the holistic view of B over all courses, maybe in the today or in the courses page".

**One idea: each week of lectures of a course is one unit.** It already is the engine's topic ("Algebra 3 ·
week of 16 Nov", with its memory by FSRS-6); it now carries what its course's plan from Moodle says too.
- **What, on every week.** A part that goes on over the weeks after it (D212, D213) is saved with the last
  of them as its "until", as a chapter of a list without weeks is (D187), so the sessions that review those
  weeks say what they are about. Before, 5 of the 7 next sessions of the trace said nothing (AUDIT 142).
- **How, on the session.** The week's steps from the course's plan (Read, Test yourself, Exercises…) are
  on the session's card on Today and the calendar, under what the syllabus says (`_steps_of`).
- **Moodle looked at again once a day** (`moodle_due`, `MOODLE_REREAD`), in the background when the student
  opens Today or Courses, so the slides a teacher puts there each week reach the plan without a tap
  (AUDIT 144). Only a course whose files changed is planned again: the course's sections, files, upload
  days and sizes are kept as one digest (`_moodle_sign`); the same digest keeps the plan and costs no
  download and no model call. A failure says nothing and is tried again the next day.
- **Notes in a text area or a section's description are read** (`studyplan._text_files`): the links to
  Moodle's own files on the course's site, of notes' kinds, each read as a file would be (AUDIT 143).
- **A refusal stays on the course** (`keep_moodle_refusal`), on its card and its page, saying what Moodle
  sent ("3 activities and no file of notes in them: forums, text areas, assignments", `_moodle_nothing`,
  or an empty course), never "are you enrolled?", with the ways out: read it again, another of the
  student's courses on Moodle, the teacher's site or a document (D174), or the timetable's lectures alone.

**Courses, the owner's C.** Each course one card answering three questions: **what** this week is about
(its part, the part it goes on from, its files to open), **how** to study it (its steps, ticked as they
are done and saved as they are ticked, D165), **when** (the engine's next two sessions, "Start now" for a
25-minute focus on it); its memory now; and **how its plan was made** a tap away: the Moodle course and
when it was looked at, the files read and not read, how the weeks were placed, and the engine's rule.

**The semester, the owner's B,** a second view of Courses (`?view=semester`, a link, so it works without
a script): a row per course, a box per week of lectures, each its part ("goes on", "files to come" for a
week after the last file uploaded), its memory now on the progress page's four steps, this week outlined;
a box opens that week on its course's page; a course Moodle refused says why across its row. It takes the
page's whole width, and opens scrolled to this week on a phone.

**Rejected.**
- **The grid on Today** (the owner's "maybe in the today"): Today is one thing (D171), and a grid of every
  course and week wants a page's width; Courses has it.
- **Reading Moodle again at every visit, or every course every day:** a call per course per page, and with
  AI a model call per course per day; once a day and only what changed costs one call per course.
- **Asking the student whether they are enrolled:** the course is there; what it holds is what to say.
- **A page of its own for a refusal (D208's):** a dead end; the course's card has room for the way out.

**Disclosed.**
- The trace that found the defects ran on a made-up Moodle shaped like the owner's, not on their course;
  the cause of their own "rien donné" is not known yet (a course of forums and text areas, a course matched
  by name to last year's, or one hidden for now): the page now says which.
- A day, the digest's parts and two sessions are choices. A week after the last file uploaded goes on with
  the last part until the next look finds more. The engine still plans from the timetable's lectures; the
  units say what and how, not when. Steps ticked are the student's word, as reports are.
- Links in a text area are read only when they lead to Moodle's own files on the course's site; a link to
  another site (a teacher's drive) is not followed with the key.
- Checked in Chromium only, at 1440 × 900 and phone size, light and dark.

## D215. Reading Moodle waits on nothing: one queue, one reader, a course at a time

The owner, on the public demo with their own Moodle, after D214: "it crashes when planning from moodle", a
screenshot of Chrome's «HTTP ERROR 502» on `…/moodle/read-all`. On the made-up Moodle the same tap answers in
0.2 s here. The demo runs on Render's free instance (512 MB, a tenth of a core); "Plan all my courses" called
the student's Moodle once per course before answering (D211's plan from the files' names), and each course's
files were then read in a thread of its own, six downloads at once, beside D214's daily look. A 502 is the
host saying the app did not answer: memory or time, which only the host's logs can tell (AUDIT 145).

**Chosen.**
- **The page waits for no call to Moodle.** "Plan all my courses", a course's "Plan it from Moodle" and the
  daily look put the courses in one queue (`queue_moodle_course`), and each says at once that it waits its
  turn (D213); the page answers at once and follows the reading as before (`data-reading`).
- **One reader per process**, a course at a time: its plan from the files' names, then its files, three
  downloads at once (`MOODLE_READERS`, six before). A course already queued is not queued twice; the daily
  look waits in the same queue, so readings never pile up.
- **A failure of the server's own says "The reading stopped: read it again"** on the course
  (`moodle_stopped`), and goes to the owner's error log, as before; a refusal of Moodle's is said on the
  course as in D214.
- **The course's page follows its reading** from its Moodle card when it has no plan yet, and says a refusal
  there.

**Rejected.** A bigger instance for the demo: the owner's money and account, and the pilot's server (D75)
has room anyway; a reader per course or per student: what piled up.

**Disclosed.** Whether memory or time made the 502 is not known (the host's logs are the owner's). One reader
per process means a student whose courses wait behind another's waits longer; the queue is lost if the server
restarts, and its courses then say they stopped (D211). Three downloads at once is a choice.

## D216. Moodle in the first run, and the link to Security keys that lands there

The owner, after D215: "it takes too many steps to upload moodle, it should be proposed in the very first
tutorial if a student wants to upload it, also when clicking on "take me to security keys" it does not take
you there. fix this is very important". Bringing Moodle took, after setting up: Courses, the guide, the
address, "Open «Security keys»", Moodle's Reset, the key, Save, then "Plan all my courses". The link added
its page to whatever was typed, so a dashboard's address gave a page no Moodle has, and an address with a
query gave no link (AUDIT 146).

**Chosen.**
- **Moodle is a step of the first run**, after the courses and before the class (six steps now): one page
  with the address, the link to Security keys, Moodle's two steps in its own words (AUDIT 139), the key, and
  "Save and plan my courses"; "Not on Moodle? Skip" goes on to the class. The key's form is the one
  Connections, a course's card and the guide have (`_moodle_key.html`, `back=start`).
- **The key plans at once.** Wherever it is given, the courses it found and linked by name (D211) are queued
  and planned (D215) without "Plan all my courses", which stays for courses linked later. The first run then
  says how many are being planned; the guide opens on its third step.
- **The site from any of its pages' addresses** (`moodle_site_of`): the scheme, the host and at most two
  folders before Moodle's own (`MOODLE_FOLDERS`, from Moodle 4.5's source tree) or any `.php`; the query
  dropped. A site kept before is read again the same way, so the links of plans made before are right too.
- **Asked of the Moodle itself** (`moodle_where`) as the address is typed, by the page's script (`GET
  /p/<plan>/moodle/where`): `tool_mobile_get_public_config`, which Moodle's own app asks first without signing
  in (D175), names its `wwwroot` (kept only on the host asked), its name, whether it signs in through the
  university's page and whether it is open to apps. The line under the field says which; a single sign-on
  adds "if Moodle opens its home page after you sign in, tap the link again". The host's `/moodle` is tried
  when the host alone does not answer. The key's own answer (`siteurl`) corrects the site once more.
- **A guess from the university** (`moodle_guesses`, `moodle_guess`): with a profile whose university is in the
  list (D39), its first two domains are asked at `moodle.`, `elearning.`, `e-learning.` and `/moodle`, all at
  once, once a plan; the first Moodle open to apps fills the field, "Not yours? Type its address."
- **Without the script**, "Find my Moodle" keeps the address and the page comes back with the link checked
  (`POST /p/<plan>/moodle/site`). A key refused is said on the page it was given on, with the address typed
  kept (the first run, the guide), not on a page of its own.
- **The demo** says its made-up Moodle and key on the first run's step, and its Moodle answers the check
  (`demo_moodle_probe`). It reads Moodle in D215's queue, which its `background` off had left inline
  (`Config.moodle_inline`, AUDIT 147).

**Rejected.** Moodle's own way to hand an app a key (`admin/tool/mobile/launch.php`): it answers to the app's
URL scheme only (`moodlemobile://`), which a web page cannot receive. Asking for the student's password to
fetch the key: never (D92). Guessing from the student's e-mail's domain: an address kept private. A list of
universities' Moodles kept by hand: it goes stale, and the Moodle's own answer is checked anyway.

**Disclosed.** Which address the owner typed was not seen; a Moodle that signs in through another page may
still land on its home page after signing in, which the line says. The four guesses are common shapes, not a
measured list, and ask up to eight hosts once per plan; tried against made-up answers only. The first run is a
step longer for a student without Moodle (one tap, "Skip"). The key planning at once spends the model's calls
when AI is on, as "Plan all" did. Checked in Chromium only, at phone size and 1280 px, light and dark, and
without its script.

## D217. Memory ranks: how long each topic holds, in the crests' metals

The owner, 2026-12-07, after a year of a gym log (Symmetry) that ranks every exercise, then every muscle,
then the lifter: "rankings, social, logging activities and seeing progress and compare, feeling motivated by
a streak"; then, of the six proposals drawn from it, "do them all in the order you recommend". This is the
first: the rest show it. Symmetry's rank measures strength; ours measures how long a topic stays in memory.

**Chosen.**
- **A rank is a topic's FSRS stability**, the days it holds 90 % without a review (D82's memory strength,
  topic by topic), against floors: bronze from 3 days (I 3, II 5, III 7), silver from 10 (10, 14, 21), gold
  from 30 (30, 45, 60), ice from 90 (90, 120, 180), and Mastery from a year (`learning.RANK_FLOORS`). The
  metals are the crests' (D189), so the app speaks one language of tiers.
- **It rises only with a recall after a gap**: in FSRS a successful recall adds more the lower the recall it
  was made at, so cramming climbs little. A break does not lower it (stability does not decay; only today's
  recall does); a self-test forgotten does.
- **Ranked once answered**: a topic has a rank only after a self-test on it is answered, never from the
  starting guess (D24). A course's rank is its ranked weeks' median; the student's own, all ranked topics'
  median, once ten are ranked (`RANK_OVERALL_LEAST`), as Symmetry waits for ten exercises.
- **The moment**: the answered self-test's card (D125) says the rank it gave ("First rank: Bronze II"),
  raised ("Up to Silver II: this topic now holds 20 days. Silver III at 21 days.") or lowered after a recall
  forgotten, with the way back. Only a new metal is celebrated (D30), so the confetti D125 keeps for a recall
  against the odds stays rare.
- **Where**: Progress, under the level and above the fold: the student's rank (or how many of ten so far),
  each course's, and its weeks as cells in their metal, the ladder folded. Each course's rank on its card in
  Courses.

**Rejected.** Ranking hours or sessions: they measure work, which the level already counts. A percentile
("top 9 %") or a global ladder: with a pilot of a few students it would be noise, and Symmetry does not
publish its own cutoffs. Ranks that fall with time: they would punish the breaks the streak forgives.

**Disclosed.** The floors are choices, not measurements; the stability is the model's estimate with average
weights (D24), and it counts sessions as the replay does (D82). Checked in Chromium only, at phone size and
1366 px, light and dark.

## D218. The session post with what it taught, and "Study like this"

The second of the six proposals drawn from the gym log (D217). There, sets, records and volume reach friends'
feeds the moment a workout ends, and a friend's workout can be saved and done again. Here a post said time,
effort and a plant: what the student did, not what they learned.

**Chosen.**
- **What the day taught** (`learned_on`): the day's self-tests of the session's course, how many were answered
  and recalled, the memory days they added (D125's) and the best rank they gave or raised (D217). Kept in the
  post when it is saved, as it was then (`learned` in `social`'s session fields), the rank by its place on the
  ladder, named in each reader's language when shown.
- **On the post**: "12/14 recalled · +38 memory days · Up to Silver II", under the time and effort.
- **At the end of a timed session** (D177): the same numbers for today, above the diary's questions.
- **"Study like this"** (`study_like`), on a classmate's session the reader may see: the reader's own Focus
  starts on that course (the reader's course whose name holds all its words, as D211 matches Moodle's; else as
  the classmate wrote it), with its length rounded down to the lengths offered, its aim and its steps (D178).

**Rejected.** Recomputing a post's numbers from the author's plan on each view: a plan changes and is private;
the numbers are kept as shared. Counting sessions without a self-test as recalled: "recalled" is only what the
student answered.

**Disclosed.** "Recalled" is the student's own answer, not a check; memory days and ranks are the model's
estimate with average weights. A post shared before D218 shows none of it. Checked in Chromium only, at phone
size and 1366 px, light and dark.

## D219. Head to head with a friend

The third of the six proposals drawn from the gym log (D217): its "Compare" sets two lifters' bodies side by
side, ranks and common exercises, a crown for whoever is ahead.

**Chosen.**
- **Who**: a friend of the student's league (D189), someone they follow who follows back, both playing; the same
  yes that already shows each other's week points shows this. Leaving the league closes it from both sides.
- **The courses they share** (`compare_view`): each of the student's courses whose name holds all the words of
  one of the friend's, or whose words the friend's name all holds (`_course_in_common`, so "Algebra 3" meets
  "Algebra 3 (MATH-301)" either way), with both memory ranks (D217) and a trophy for the higher.
- **This week**: the league's points and days studied, the streak, and the memory rank in all, each with its
  trophy; a tie, or a side with nothing, has none. The head of the page counts the trophies.
- **Ways in**: "Compare with me" on the friend's profile, and each friend's name in the league's table.

**Rejected.** A weekly challenge beside the league: two competitions with the same friends would split it; the
league already settles each week. Bodies side by side: no likeness in study; the courses are the body here.
Anything from the plan, an exam, a mark or a note: never shown, as the league never shows them.

**Disclosed.** Courses are matched by the words of their names, so two courses named differently do not meet.
Ranks are the model's estimate with average weights; a friend's are computed from their plan when the page
opens. Lucide 0.460.0 as shipped has no crown, so the mark is its trophy. Checked in Chromium only, at phone
size and 1366 px, light and dark.

## D220. The streak shown: the week at the day's first session, the flame beside a name

The fourth of the six proposals drawn from the gym log (D217). There every workout lights a day under a flame,
friends see each other's streaks and their posts carry them, and a third day missed resets it for all to see.
Ours was already kinder (a week's first miss forgiven, rest on days with nothing planned, a missed day
repaired within two, a pause, D8, D126) but said little of it.

**Chosen.**
- **The moment**: the day's first timed session ends (D177) on the week, Monday to Sunday, each day a dot as
  Progress judges it: studied (and repaired), forgiven, paused, rest, missed, today, still ahead; today lit as
  studied, as the streak counts it once the log is saved (`focus_day`'s `week`, `_streak_week`).
- **Beside a name, with a yes** (`streak_shown`, off until ticked in the profile, "My streak beside my name"):
  the flame and the count on the student's profile, and on each session they share, kept as it was then with
  that session counted.

**Rejected.** Telling friends that a streak broke: shame as a lever, against D129's reminders without guilt;
only today's count is ever shown. A widget on the phone's home screen: a web page cannot have one; the
installed icon already draws the week's ring (D74). Showing the streak by default: a count of days studied is
the student's to share, as Studying now is (D108).

**Disclosed.** The week's dots follow Progress's rules, which are choices (D8, D126). A post keeps the count
it was shared with. Checked in Chromium only, at phone size and 1366 px, light and dark.

## D221. Records and pictures to share

The fifth of the six proposals drawn from the gym log (D217). There every exercise keeps its records (the
heaviest set, the most reps), a workout that beats one ends on it, and "Show off" makes story cards of a
streak, a rank or a week, on a background chosen.

**Chosen.**
- **Records, each what the app already counts at its best** (`records_view`, on Progress under "Your
  records"): the longest session timed with Focus (D17), the longest streak (D8), the week whose self-tests
  added the most memory days (D82), the topic that holds longest without a review (FSRS-6's stability, D217).
  Each shows once there is one.
- **A new record said when it is made**: a timed session longer than every one before ends on "New record:
  your longest focus session." (`session_done_view`'s `record`), not on the day's first session, which has its
  own moment (D220).
- **Show off** (`/p/<plan>/show`, from the records): three cards of 1080 × 1920, the streak with its week, the
  memory rank (the student's, else their best course's) and the week's sessions and memory days, each only
  once it has something to say (`showoff_view`); four backgrounds. Each card is an SVG the server draws
  (`showcard.svg`, the handle escaped); "Share the picture" makes it a PNG on the device and hands it to the
  phone's share sheet, else saves it (`showoff.js`). Without the script each card opens as its image.

**Rejected.** Records of minutes in a day or sessions in a week: they reward more hours, which D80's pace
never asks for. Posting the card to Community from here: a session's post already carries its numbers (D218);
the card is for elsewhere, and nothing leaves the app unless the student sends it. Making the picture on the
server: it would need an image library (a dependency, the owner's to approve); the browser draws the SVG.

**Disclosed.** The picture takes the device's fonts: an SVG drawn as an image loads none, so the app's own face
shows only where it is installed. The memory figures are the model's estimate with average weights, said on the
cards. Headless Chromium has no share sheet, so the save was tried, not the sheet. Checked in Chromium only, at
phone size and 1366 px, light and dark.

## D222. One look: "Il quaderno di Spark"

The owner, 2026-12-07: "we need to find and maintain a characteristic design throughout everything that happens in
the app". Four boards of mock-ups followed. A notebook taken literally was liked and then set aside ("it must not
become a notebook": it does not draw young students in; kraft paper may come back as a variant); three more
directions were rejected. The one chosen mixes the app as it was, Spark included, with a white page as Notion's,
activity and numbers as Strava's, the evening energy of Symmetry (the flame, the metals of the ranks) and a few
gestures of a notebook. This slice is its foundation; the leagues, the pictures to share, study plans and the map of
what is known follow, in the order the owner confirms.

**Chosen.**
- **Two themes through D156's own mechanism**: Spark for light (a white page, cards white with a hairline, a warm
  grey for fields) and Evening for dark (near-black, cards a step lighter), and an orange accent for what can be
  tapped, as Strava keeps one colour to act. Red stays for exams and today. They are the start of every plan that
  never chose in Appearance (`PALETTE_START`); a plan that chose anything there stored all three parts (D156's
  `set_palette`) and keeps the look it had. Every text on them is checked at 4.5:1 or more with the others
  (`tests/test_palette.py`).
- **The sky of the hour in the header only**: D76's sky, still from the sun, is drawn as a band across the top of
  each page under a faint grid of 16 px, fading into the page, as a notebook page's top; below it the page is plain.
- **Solid cards, no glass**: a hairline instead of the blur, on cards, tiles, the top bar and the tab bar, which also
  spares a slow device the blur D93 measured.
- **A ratchet on values typed by hand** (`tests/test_design.py`): the hex and rgb colours, font sizes, corner radii and
  shadows written in rules rather than tokens are counted, and a change that adds one fails; new values come as tokens.
  The ceilings are today's counts and only go down.

**Rejected.** Removing the other themes: a plan that chose Sky or Night keeps it. A grid over the whole page: under
text it is noise; the header carries it. The handwriting for Spark's notes (Caveat): a new font shipped with the app,
the owner's to approve, so it waits. A kraft page for everyone: the owner's "not a notebook".

**Disclosed.** Every plan that never chose in Appearance changes look at once. The explaining pages and the front
page keep their own looks. Whether students find the app more their own is for the pilot. Checked in Chromium only,
at phone size and 1440 × 900, light and dark.

## D223. The league's podium

The owner, 2026-12-07, after D222: "refine the leagues' graphics". Three boards followed: seven ways to draw the
league, each with how likely it was to be proposed (the owner asked for the tail of the distribution, not the mode);
the owner kept only the podium ("the only decent one"); eight styles of podium with the app's own avatars; then the
spotlights and the metals mixed five ways. The owner chose the third, "Towards Gold", with the second place's gold
a little towards silver and the third's towards bronze.

**Chosen.**
- **The top three on a stage** (`league_view`'s `podium`, `_crest.html`'s `league_podium`), once the table moves
  anyone (`LEAGUE_LEAST`); a cone of light over each, the first brighter. The list keeps the ranks' order for a
  screen reader; the stylesheet draws them 2, 1, 3. The rest below, each zone under a pill in its league's metal.
- **The steps wear the metal of the league they climb to** (`_step_metal`): Bronze's are silver, Silver's gold,
  Gold's ice, Ice's aurora, and Aurora, the last, keeps its own. The podium boards had shown the problem of medal
  metals: a third place's bronze step in a league that sends it up to Gold. Here a metal always names a league. The
  second step is the metal mixed 30 % with silver, the third 30 % with bronze (gold's second was paled after the
  first mix read as olive).
- **The stage follows the theme**: warm and light by day, dark at night, with the same cones.
- **The week's own screen** (`/p/<plan>/league/week`, `league_week_view`): one cone, on the student's step when they
  made the podium (in the metal of the league they reached), else on them where they stand; the league it led to,
  the rank and the points. Today's card on the new week's first three days (D189) opens it, with a small stage and
  the student's step when they made the podium.
- Every value is a token, so `tests/test_design.py`'s ceilings hold.

**Rejected.** The six tails of the first board (tallies in a margin, a mountain, a departures board, five skies, a
network, a score): the owner found them not decent; the boards keep them. Medal metals (gold, silver, bronze by
place): the clash above. A podium for a table of three or fewer: nobody moves, so "moving up" would not be true.
A "Share" button on the week's screen: a league card for stories belongs to the sharing slice still to come.

**Disclosed.** The 30 % mixes and the cones are taste, the owner's pick from mock-ups. Checked in Chromium only, at
phone size and 1440 × 900, light and dark; Today's card with the app's stylesheet on its own, since the demo's
Today shows another message first.

## D224. Sharing a session, on a scene or on your own photo

The owner, 2026-12-07: "sharing on Instagram, on WhatsApp, etc.", "templates like the one with the coffee", and "let
the user upload a photo of their notes, or of whatever they want". A board of eight cards drawn at their true size
(1080 × 1920, the story's safe band kept) came first; D221 had made the streak, the rank and the week into cards.

**Chosen.**
- **The last session first** (`_last_session_card`): the diary's newest session, as its share card says it: the
  course, how long, the day, and what that day's self-tests of the course showed when it was saved (D218). Five
  scenes from the board, drawn on the server (`web/sharecards.py`): a desk with a coffee, a library, a night with a
  lamp, a receipt, the numbers alone. Every scene keeps one plan: the words in one band (y 250 to about 1040), the
  scene's objects only below it, nothing where a story's own buttons sit; a long course name is drawn smaller rather
  than cut (`fit`), and a block left empty closes up.
- **Your photo**: the words alone on a light card over a clear ground, and the student's own picture under them,
  put together on the device (`showoff.js`: the file read with `createImageBitmap`, drawn to cover the card on a
  canvas, the server's words laid over it). The picture is never sent: no form, no upload, nothing fetched but the
  words. Without the script the page says the photo needs it.
- **WhatsApp**: a link to WhatsApp with the card's words (`share_text`), the numbers only, no address, so nothing of
  the plan leaves with them; the picture goes the same way through the phone's share sheet (D221's button).
- **Last week's league as a card** (D223's week, its step in the metal of the league reached), and "Share" on the
  week's own screen opens it.

**Rejected.** A public page for the session, so a link in WhatsApp shows a preview: it would publish a page about a
student, the owner's decision (asked, not answered). Uploading the photo to draw it on the server: the picture would
leave the phone for nothing the device cannot do. The board's "polaroid", written by hand: its font waits for the
owner's yes (D222). The board's "my sky": the map of what is known is not built yet. A curve on the scenes, which the
board drew under the numbers: it meant nothing the session measured.

**Disclosed.** A card drawn as a picture takes the device's fonts (D221); a long word in another language may still
run wide, `fit` being an average letter's width. The share sheet was not tried (headless Chromium has none); the
photo was put together in Chromium from a file, at phone size and 1440 × 900, light and dark.

## D225. Study methods, a session's shape to try

The owner, 2026-12-07: "templates with study frameworks to try (theory, exercise, reflection; recall what you know,
fill the gaps, exercise; exercise, find the gaps, retry), like a gym's workout plans, but they must have a solid
anecdotal or neuroscientific base". The app's own name in Italian is "Piano di studio", so these are called study
methods ("Metodi di studio"), not plans.

**Chosen.**
- **Five methods** (`studymethods.py`), each a few steps with their minutes and what to do in each: recall, fill the
  gaps, practise; theory, practice, reflection; try, find the gaps, try again; mix the exercises; explain it simply.
  The owner's three are the first three, in words the studies use.
- **The tips' rules** (D62): every source an entry of docs/REFERENCES.md marked checked, every number in a method's
  words one its sources state, its strength said with as many dots as the tips' levels; a method no study tests says
  "Anecdotal" and names the nearest evidence (the Feynman technique: explaining to yourself, of moderate use in
  Dunlosky et al., 2013). `tests/test_studymethods.py` checks all of it.
- **Under You**, beside the tips: the methods as cards (`/p/<plan>/methods`), each with its page: the steps numbered,
  why it should work, its limits and sources, and "Use it now".
- **Focus follows it** (`start_focus(method=)`): the method's name is the aim unless the student wrote one, its steps
  are the session's steps (D178) with their minutes, and what to do shows under the current one. The focus page says
  which method it follows, with "Without" to drop it, and links to the methods when none is chosen.
- **What works for you**: the diary keeps the method of a timed session (`data["method"]`); once three of a method's
  sessions came with self-tests answered (D218), the one whose answers were recalled most is said atop the methods,
  with its share and how many sessions it rests on.

**Rejected.** Methods written by students and shared in Community: whether they can be published, and reported, is
the owner's to decide (asked). The method's length as the session's: the plan's session keeps its own, the steps'
minutes are a guide. "Works best" from the effort or the progress the student reports: those describe the work, not
what was remembered. Translating "Recall" and "Again" as the flashcards do: the steps are "From memory" and "Explain
again", whose words fit a step.

**Disclosed.** The studies tested parts (testing, trying first, interleaving, explaining to yourself), mostly in
laboratories and classrooms, not these sequences; each method's page says so. "Works best for you" compares the
student's own answers, few and graded by themselves, on topics that differ from one session to the next: it is a
hint, not a measurement, and three sessions is a choice. Checked in Chromium only, at phone size and 1366 px, light
and dark.

## D226. The map of what is known, as constellations

The owner chose it from a board of four maps (a brain of cells, the constellations, Spark filling up, a profile of
peaks): "B · the constellations". Each course a constellation, each week a star, larger and warmer the longer it
holds; the evening sky the app already had. The board kept the same signs for all four: the rank's metal, stripes
for few answers, paleness for a memory fading today, an empty circle for what was not tried yet.

**Chosen.**
- **A star per taught topic**, a week of lectures (D50's split weeks two), in the course's order (`sky_view`). It is
  lit only once a self-test on it is answered, as D217 ranks it, in its rank's metal from Bronze to Mastery; a lit
  topic still under Bronze is a grey star. Its size grows with the tier (`charts.STAR_R`).
- **Few answers, a dashed ring**: under three answers on its week (`SKY_FEW`) the star has a dashed ring instead of
  its glow. A star is a few pixels wide, so the board's stripes could not be seen on it.
- **Fading, pale**: today's recall under 80 % (`SKY_PALE`, D82's "fading" and "review").
- **The sky's geometry** (`charts.constellations`): one column for one course, two for up to four, three beyond;
  a last row with fewer courses shares its width; a course's stars run back and forth along rows, each nudged by a
  fixed amount drawn from its course's name and place (MD5, not Python's hash, which changes per run), so a course
  keeps its shape from one visit to the next; lines join the lit stars in the course's colour; the night is the same
  in the light and the dark look.
- **Each star a link** to its week's row below: its rank, how long it holds, today's recall, its answers, its next
  self-test and that week's cards (D87). It works without the script, and the row is lit when reached.
- **Semester and This week**: the week's view leaves lit only the stars answered since Monday.
- **How accurate it is**: D80's measure, the model's forecast against what the student recalled, after five
  self-tests, said as "the map may be a little kind to you" or "hard on you".
- **What the map cannot know**, said on the page: "recalled" is the student's judgement; a week is one star; the
  weights are the average student's; flashcards do not move a star.
- **"My sky"**, a share card (`sharecards.sky_card`, D224's rules: the words in the band, the stars under them).
- Under You beside Progress, and from Progress's memory ranks ("See them as your map").

**Rejected.** The board's "check a star in two minutes, three flashcards and it updates": flashcards keep their own
schedule (D29) and do not move a topic's memory state, so the star would not change; the row offers the week's
cards and says when its next self-test is instead. Stripes on a star, too small to see. Future weeks as stars: the
map shows what was taught. A layout drawn by hand per course: courses differ in number and weeks.

**Disclosed.** A star is the model's estimate with average weights, from answers the student grades; its thresholds
(three answers, 80 %) are choices. The constellations' shapes are drawn, not meaningful. Checked in Chromium only, at
phone size and 1366 px, light and dark; the card's picture takes the device's fonts.

## D227. The pledge that ends the first run

The sixth of the proposals borrowed from Symmetry (the owner's order: last). Its first run ends on "make a promise
to yourself": hold to sign "3 workouts a week", then "start now, tomorrow or at a time of your own". The owner:
"ok then move on to the pledge in the first run".

**Chosen.**
- **The number is the plan's.** "This week I study 4 sessions, at the moments the plan found": the plan's sessions
  from the moment of signing to Sunday, or next week's when none is left (a Sunday evening) (`pledge_view`).
- **Signed by holding** the circle for a second and a half (`data-hold` in `ui.js`). The ring fills while it is
  held, "Keep holding…" says why nothing happens yet, and the signature draws itself before the form is sent. A tap
  signs nothing; Space or Enter held signs from a keyboard. Without the script, the button says "Sign" and one tap
  signs. Without motion, the ring and the signature simply appear.
- **When to start, from the plan's own moments**, which is the part with evidence:
  - "Start now", for 25 minutes (`PLEDGE_START_MINUTES`). It opens Focus on the plan's next course.
  - The plan's next session later today: "Tonight at 21:00 · Algebra 3".
  - Its first session tomorrow, "after Algebra 3" when a class of the timetable ends within an hour before it
    (`_after_class`), an if-then cue.

  The one claim on the page is Gollwitzer and Sheeran's (2006): "when X, I will do Y" plans helped reach goals
  across 94 tests. Its number is checked against the source's entry, as the tips' are (D62).
- **The seventh and last step of the first run**, after "Who sees your sessions?" and before Today. It can be
  skipped, as every step can. A plan with nothing to promise goes straight to Today.
- **The week after**, Today says how it went on the new week's first three days (`PLEDGE_SAID_DAYS`, as the league
  does). It says "Kept: 7 sessions, 4 promised", or "3 of 4 sessions. A new week starts fresh", with no reproach.
  The count starts from the moment of signing, the plan's sessions reported done and the diary's each counted
  once (AUDIT 47). The card leads to this week's pledge (`/p/<plan>/pledge`).

**Rejected.** The board's "Start now · 10 minutes": the focus timer's shortest length is 25 minutes, the first day's
session (D106); a length the timer does not offer would need its rewards and pauses rethought. Merging the pledge
into the sharing step, which the board suggested to save a step: two different questions on one page. Telling
friends when a pledge is missed: shame as a lever, which Symmetry's study already set aside. Asking for a pledge
every Monday: the card offers it, nothing nags.

**Disclosed.** The source tested plans that say when and where, not a signature held on a screen: whether holding to
sign makes a pledge kept more often is for the pilot. One and a half seconds, three days, an hour after a class and
25 minutes are choices. The first run is one step longer, 7 steps: 11 taps from the home page to Today and 17 to a first session saved, Moodle's step and the pledge each skipped, against 9 and 15 before D216 (`benchmarks/screen_load.mjs`, which since D216 could not walk the first run, AUDIT 155). Checked in Chromium
only, at phone size and 1366 px, light and dark, held with a pointer and without the script.

## D228. The handwriting: Caveat

D222 left it out: "The handwriting for Spark's notes (Caveat): a new font shipped with the app, the owner's to
approve, so it waits." The owner, 2026-12-08: "yes to the Caveat font, go ahead".

**Chosen.**
- **The app's own files**, as Plus Jakarta Sans is (D139): Caveat 600 from Google Fonts' Latin and Latin Extended
  subsets (French, Italian and Spanish are in the first), under the SIL Open Font License, shipped in `fonts/` with
  `OFL-Caveat.txt`. Nothing is fetched from Google: its servers would see every student's address. One weight, not
  the variable font: 51 KB for the Latin subset instead of 75.
- **Where it is written by hand**, after the notebook board the owner chose (D222): what Spark says (the first run's
  lines and Spark's line on Today), Today's date under the greeting, and the pledge's sentence (D227). Each is set
  larger than the text it replaces, as Caveat runs small. A token, `--font-hand`, with the device's own script faces
  after Caveat while it loads (`font-display: swap`).
- **Never** advice, a tip's evidence, explanations or numbers to compare: handwriting reads slower at length, and
  the board kept those in the text face too.

**Rejected.** The variable font, for one weight. Handwriting the streak's count and the records' numbers, as the
board did: numbers to compare read better in the text face, with its even figures. Preloading Caveat on every page:
only Today and the first run's pages draw it, and a preload would cost every other page its bytes.

**Measured.** A first visit to Today fetches Caveat's Latin file, 50 KB of 849 KB (260 KB with gzip, which cannot
shrink a font), `benchmarks/page_weight.py`. Chromium's network log of Today shows the two Latin faces and nothing
else, which found AUDIT 156: the benchmark had counted the maths font, which a browser fetches only for MathML.

**Disclosed.** Whether students read handwriting as warmer or harder is for the pilot. Checked in Chromium only, at
phone size and 1366 px, light and dark.

## D229. Study methods from the community

D225 offered five study methods, each with its evidence, and left out methods students write: "a method from a
student has no source to check; reporting would be needed first". The owner, 2026-12-08: "yes to the community's
methods, reportable like posts".

**Chosen.**
- **A post of its own kind**, `method` beside sessions, explanations and notes (`social.KINDS`), so it inherits what
  a post already has: who sees it (only me, followers, everyone; a student without a handle keeps it for
  themselves, D16), blocks, comments, the Report menu and its reasons, hidden once three people reported it until it
  is reviewed (D20), deletion and its visibility changed by its author. Nothing is new in moderation but what the
  owner's queue shows of a reported method: its name, its steps and why, as its card says them.
- **The app's shape** (D225): a name, two to five steps (Focus ticks off five at most, D178), each with its name,
  its minutes (1 to 120) and what to do in it, and why it works for its author, in their own words, not translated.
  A row left empty is skipped. No photos and no study group: a method is words to follow.
- **Said as experience, never as evidence.** Its card says "From a student: their experience, not a study", and has
  no evidence's dots nor sources; the form says the same before posting. Others mark it "Helpful", as notes (D26),
  and its author cannot mark their own. It has no "It's right" (D141): a method is not right or wrong as an
  explanation is.
- **Followed as the app's are.** "Use it now" opens Focus with its steps, its key `c-` and the post's id, looked up
  while the student may still see it: a method deleted, hidden or no longer shared starts nothing. The diary keeps it
  as a timed session's method (D225), so it counts in "used n times" and may be the one that works best for the
  student, named while they still see it.
- **Where it is found**: "From students" on the methods page, the most marked helpful first, then the newest, twelve
  of them; Community's feeds, with "Study methods" in Explore's kinds; Today's window on classmates says "shared a
  study method". The diary leaves methods out: it lists what was done on a day.

**Rejected.** A rating of the evidence by students: a vote is not a study, and the dots would read as one.
Translating a student's method: their words, as on every post. A separate table and moderation for methods: posts
already have both, and two ways to report would confuse. Sharing with a study group: notes are shared there for
their pages (D85); a method can go to followers.

**Found on the way.** The notebook's solid panes (D222) gave every fieldset a border and a background, the bare ones
inside a card too (AUDIT 80): the course's chips on the share forms had a border around them, and the form's first
draft, a fieldset per step, drew its fields invisible. AUDIT 157.

**Disclosed.** Two, five, 120 minutes and twelve are choices. "Helpful" is a reader's word, as on notes; whether
students' methods help others is for the pilot. The privacy page's line on posts now names study methods, the
owner's to approve (C2). Checked in Chromium only, at phone size and 1366 px, light and dark.

## D230. The map as a galaxy, and each course as a solar system

D226 drew the map as constellations in a card. The owner, 2026-12-08: "the map should preferably
be full screen, branch out with each week's topics, a limited but explorable and decoratable
universe, so students can visit each other's: sketch designs and make me proposals". Of three
proposals on a canvas (A a spiral galaxy, B an atlas of branching constellations, C solar
systems), with a page for visits: "I like A for the whole view and C for the focus on one course
with its topics". This decision is the first of three slices; decorations and visits come next.

**Chosen.**
- **Two levels, the whole screen.** `/p/<plan>/sky` is a galaxy: each course an arm turning out
  from the core, each taught week a star along it in order, as D226 lit it (a self-test answered,
  the rank's metal, few answers and fading today said). An arm is a link to its course's system,
  `/p/<plan>/sky/<n>`: the course the sun, each week a planet on its own orbit, the first nearest,
  placed by the golden angle so neighbours never line up, and the week's topics its moons. A
  planet is a link to its numbers in the sheet beside it (`?w=`), the last week taught by default.
  Both pages hide the app's bars and fill the window on the night sky, light or dark; what the map
  cannot know and how accurate it is follow under the first screen.
- **A bounded universe to explore.** Each drawing ends at a dashed rim. `skymap.js` pans with a
  drag and zooms with a wheel, two fingers or buttons, from the whole to a fifth of it, never past
  the rim; a drag never follows a link, a tap does. Without the script the drawing shows whole and
  every link works.
- **Topics as moons, honestly.** A week's moons are its topics from the course's program (D81, D90,
  D187) and its plan from Moodle (D208), each once (a file's "Lecture 4 · Eigenvalues" is the
  program's "Eigenvalues"), six at most. The model knows a week of lectures, not each topic, so a
  moon shares its planet's light, which the sheet says; a week without topics says where they come
  from and links to its course's topics.
- **Same shape on every visit.** Every place comes from the course's name and the star's place
  (`charts.galaxy`, `charts.solar_system`), so a student finds their map as they left it.

**Rejected.** A WebGL galaxy (D117's garden): heavier on a weak phone and nothing to read without
it; the server draws SVG. Topics with their own light: the model has no memory per topic, and a
moon lit on its own would claim one. B's atlas, which I had recommended: the owner chose A and C.

**Found on the way.** The map's page passed its data as `sky`, which is the name of the page's sky
of the hour (D76): its body carried the whole map in `data-sky`, and lost its sky, garden and live
icon since D226. AUDIT 158.

**Disclosed.** The share card "My sky" still draws D226's constellations. The twist, the rim, six
moons and a fifth of the universe are choices. Checked in Chromium only, at phone size and 1366 px,
light and dark, with a pointer and without the script.


## D231. Decorations in the galaxy

The second of D230's three slices. The owner asked for "a limited but explorable and decoratable
universe" and chose A, the spiral galaxy, for the whole view.

**Chosen.**
- **Eight decorations, unlocked by the crest's level.** A ringed planet and a moon from level 1, a
  comet at 2, a nebula at 3, a flag at 4, a space station at 5, a satellite at 6 and a black hole at
  8 (`SKY_DECORATIONS`), as the avatar's accessories unlock (D206): the level is D189's, from every
  point earned, so a decoration rewards the whole of the app and not one screen. A locked one is shown
  with its level, not hidden.
- **Placed only in empty space.** "Decorate" on the galaxy turns its arms from links into a canvas:
  tap a place and the decoration chosen goes there, if it is inside the rim, off the core and clear of
  every star and every other decoration (`_decor_free`). The stars are the student's memory; nothing
  may hide one. Twelve at most, each taken away from a list under the map.
- **Without the script too.** The same mode numbers up to 24 empty places on a lattice, nearest the
  core first (`decor_spots`); a form picks one by number. With the script, `skymap.js` turns a tap into
  the galaxy's own units and sends the same form, and a drag still only pans.
- **Kept with the plan.** `options["sky_decor"]`, the kind and the place of each; a decoration is drawn
  behind the arms in fixed colours, the map's ground being the night sky in light and dark alike.

**Rejected.** Decorations anywhere, over stars: the map is first a picture of what is known. Buying
decorations with points: points are earned and never spent (D158, D189), and a shop would make them
a currency. Dragging a placed decoration: a second gesture on a map that already pans with a drag; one
is taken away and placed again instead.

**Found on the way.** On a phone, choosing a decoration widened the stage's single column to the chips'
width, so the galaxy was drawn wider than the screen and a tap landed off it: the column is now
`minmax(0, 1fr)` and the footer may shrink.

**Disclosed.** The eight shapes, their levels, the dozen, the clearances and the lattice are choices.
Checked in Chromium only, at phone size and 1366 px, light and dark, tapping with a pointer and a
finger and without the script.

## D232. Visiting a friend's galaxy, and comets

The last of D230's slices: "so students can visit each other's".

**Chosen.**
- **Friends, with the owner's yes.** A galaxy may be visited by a friend of the league (D189: who
  follows back, with no block between them) once its owner opened it (`sky_open`, off until then,
  undone on the same page). The profile of such a friend offers "Visit their galaxy"; otherwise the
  page is not found, so a visitor cannot tell a closed galaxy from one that does not exist.
- **Read only, without numbers.** A visitor sees the courses' names, which weeks are lit and in which
  metal, and the decorations (`sky_visit_view`): never a recall, a date, a number of answers or a
  rank's words. The lit stars and the total are counted in the header, as a league friend sees a level.
- **A comet to say "I came by".** A visitor may leave a comet, one a day to each friend
  (`leave_comet`); its owner sees it cross their galaxy near the rim for a week, with who left it
  named under the map (`sky_comets`, `charts.comet_places`, each in the same place on every visit).
  The last thirty are kept; a friend blocked since is left out.

**Rejected.** Visits by anyone who follows: a galaxy shows the courses a student takes and how far they
are, which is for friends who chose each other. Messages left in a galaxy: Community already has
comments, reported and reviewed (D20); a comet says only that someone came. A notice when a comet
arrives: the student sees it the next time they open the map, and D129's reminders are for studying.

**In the demo.** Two of its made-up classmates, sofia and lena, opened their galaxy, answered their
past self-tests and placed a few decorations, so a visitor can try a visit and a comet; the visitor's
own galaxy stays closed until they say yes, as everyone's does.

**Disclosed.** The privacy page's line naming the decorations and the comets kept is the owner's to
approve (C2). A visitor can tell a friend's courses and how many of their weeks are lit; the owner's
yes says so. One a day, a week and thirty are choices. Checked in Chromium only, at phone size and
1366 px, light and dark.

## D233. A session sent on WhatsApp shows a preview

D224 left a question open: "a public page for the session, so a link in WhatsApp shows a preview: it would publish
a page about a student, the owner's decision". The owner, 2026-12-09: "yes to the WhatsApp link you asked me about".

**Chosen.**
- **One tap.** On Show off, "Send on WhatsApp" makes the newest session's page and opens WhatsApp with the card's
  words and its link, `/shared/<code>`; "Make a link" makes it without leaving, to copy. A plain form, not one sent in
  the background: its answer is WhatsApp's address. The same session shared again keeps its link, its scene brought
  up to date; a newer session gets a link of its own.
- **What the page holds.** The card's words as they were sent (the course, how long, the day, what its self-tests
  showed, the streak), kept at that moment in `shared_cards`, and its scene drawn by the server; never the
  student's name, never a way into the plan. It speaks the language it was sent in. The photo scene stays on the
  device (D224): its page shows the desk, which Show off says.
- **What a chat reads.** Open Graph's title (the card's words), description, address and picture, the app's icon at
  an absolute address: WhatsApp's preview needs a PNG or a JPEG, and the server draws SVG only.
- **How long, and who sees it.** Anyone with the link, for thirty days (`social.SHARED_CARD_DAYS`) or until the
  student takes it down on Show off (one link or all of them); the sweep deletes it after, and it goes with the
  plan. The page and its card ask search engines not to list them (the page's robots line and `X-Robots-Tag`) and
  are never cached. Twelve characters of 72 bits, as a class's link.
- **In the app's look.** The page is the app's shop window: Spark, Evening and orange (D222), with "Plan your own
  study" to the front page.

**Rejected.** The card itself as the preview's picture: a PNG drawn on the server needs a library (Pillow, or Cairo
for the SVG) the app does not carry, a dependency for the owner to approve; the icon says whose page it is. A
picture made by the phone and uploaded: a student's picture would be kept on a public page, unmoderated. The
student's handle on the page: the chat already says who sent it, and a link travels further than its chat. No
expiry: a page about a student should not stay up for good.

**Disclosed.** The privacy page's line naming the page is the owner's to approve (C2). Anyone the link is forwarded
to can open it until it expires; what the page shows was the student's to send. WhatsApp's preview was not tried (it
needs the page on a public address WhatsApp can reach); the tags are those Open Graph names. Thirty days and the
icon as the picture are choices. Checked in Chromium only, at phone size and 1366 px, light and dark.

## D234. E-mail and AI, set on the server and checked before the launch

The owner, 2026-12-09: "yes to e-mail, yes to the Anthropic key, then we send everything out". Both need an account
the owner makes (an SMTP service, a Claude Console key) and a secret on the server; neither may pass through a chat.

**Chosen.**
- **Asked by the setup script.** `deploy/hetzner/new-env.sh`, after its three questions, asks for the SMTP service
  (server, port, user, password, sender, who delivers it) and the Anthropic key with the month's cap, each skipped
  with Enter or the end of the answers, so a run that answers three things writes what it wrote before. The password
  and the key are not shown as they are typed nor printed after; a server's name, a port or a cap that is not one
  stops the script before anything is written; values are quoted as compose reads them (a `$` kept as typed).
- **Checked from the review page.** `/admin/<key>/checks`, "E-mail and AI": what the server is set to (the SMTP
  server, port and sender, the models, the cap and the month's spending, never a password or a key), a test e-mail
  handed to the SMTP server at once with what it answered, and one short question to the coach's model (`ai.check`),
  counted in the ledger and under the cap like any call, its words or the SDK error's kind on the page. A key the app
  cannot use (a model without a known price, the SDK missing) is said as such.
- **The API before the first real call.** The requests were read against Anthropic's current reference: structured
  outputs as `output_config.format` with effort `low` beside it, every object `additionalProperties: false` and no
  constraint the API refuses; thinking, on by default on Haiku 5.5 and Opus 5.5, has room in every answer's
  `max_tokens` (1,000 to 12,000); the SDK stays below 2.0, so the API version does not change. Nothing needed changing.
- **HETZNER.md** says where each account is made, what the script asks and how to try both.

**Found on the way.** The French e-mails called the app "plan d'études", its pages "Plan de révision" (AUDIT 159).

**Rejected.** The key and the password in this repository's cloud environment, to try them from here: it is shared
by every project of the owner's and would send the key with all of them; the review page tries them where they are
used. An e-mail provider chosen for the owner: HETZNER.md names one EU service as an example, marked to check, and
the account is the owner's.

**Disclosed.** No real e-mail has been sent and no real model answer received here: the checks ran against a fake
SMTP server and a fake provider; the owner's first tap on each is the first real try. The example service's terms and
prices are not checked from here.

## D235. The app's name: Repetita

D7 had left the name for later. The owner, 2026-12-09, after a round of proposals (Italian words, English
compounds, Latin and Greek words, each checked for a free domain): Repetita, at `repetita.eu`, bought that day.

**Chosen.**
- **The name.** From "repetita iuvant", "things repeated help", spaced repetition's motto in Latin: Italian
  students know the phrase, and it reads as "repetition" elsewhere. A name, so never translated.
- **One place.** `cps.APP_NAME`; templates read it as `APP`. Every page's title, the installed app's name, the
  sign in the bar of a phone's home screen, the share cards, a calendar's name, what a passkey says it is for,
  the e-mails' signature and the sentences that named the app ("a study group on Repetita", "Join my study group
  on Repetita", "Shared from Repetita") say it, in every language. "Study plan" stays where it names a feature,
  a course's study plan from Moodle (D208), with its translations.
- **One address.** `www.<domain>` is sent to the domain itself by Caddy: one address, which students' passkeys
  belong to; HETZNER.md's step 4 adds its two records. The browser extension (D198) now runs on `repetita.eu` too.
- **The front page's pictures** were taken again (`benchmarks/landing_shots.mjs`): their bar shows the name.
- **What keeps its working name.** The package (`cps`), the command, the repository, the demo's address on Render:
  renaming them would move nothing a student sees and break the owner's links and the deploy.

**Rejected.** Translating the name ("Piano di studio", "Plan de révision"): a name read four ways is four names.
A subdomain (`app.repetita.eu`): a longer address in every link sent on WhatsApp, for nothing.

**Disclosed.** The name was not searched in a trademark register from here (EUIPO's search is the owner's step);
the domains were checked for DNS records only, and the owner bought `repetita.eu`.


## D236. Time away from the focus page is studied time (2026-12-10)

The owner, after the launch: "when I leave the focus page it does not progress, although a user necessarily needs
to leave the page to use other tools like AI chatbots for studying". Since D17 the clock took time away off (more
than 75 seconds without the page's heartbeat), and since D179 the clock on the page showed that number.

**Chosen.** The clock runs from the start, less the rhythm's pauses (D178), whether the page is open or not; the
diary's minutes, the rewards, the vine and the points read that number. Time away is still measured and said in the
diary ("left the app 2 times, 12 min"), as information, never taken off. The rhythm's work blocks go on while away.
The focus page's line says the clock goes on when the student studies with other tools.

**Rejected.** A button "I'm studying elsewhere" that keeps the clock going: one more thing to remember (D165), and
forgotten it would take the time off as before. Counting time away only up to a limit: a limit chosen by guess.

**Disclosed.** A clock left running while the student does something else now counts as studied; the diary's
minutes can be changed before saving, and a session never counts past twelve hours. D206's rewards for time on the
clock reward leaving it running more than before.

## D237. Cards from notes: the central topics first, questions in the model's own words (2026-12-10)

The owner, on cards made from a lecture's slides: "it is oblivious of what is the central topics in the presentation,
returning irrelevant questions; it needs not simply copy and paste but reformulate the questions, whilst staying
relatively cheap". Their screen showed the rules' cards (the model's call had failed, AUDIT 167): a slide number as an
answer, an exercise about another book as a definition.

**Chosen.** The model (Claude Haiku 5.5, as since D138) first writes the notes' three to eight central topics, judged
by the title, the headings, what is defined or comes back and the room each takes, in a field of its answer before the
cards, then cards on those topics only, about one per key idea, fewer rather than filler. Every question in its own
words, as a teacher checks understanding (what, why, how, how two things differ, what if); never a sentence of the
notes copied. No cards from exercises set to the students, questions the notes leave unanswered, pages about another
subject or slide numbers. The check (D138) rewords a copied sentence and drops what is off the notes' subject. A
course's materials (D101) are asked the same way. The rules, when the model is off or fails, leave out a "why" or a
"how" answered by a bare number and an "answer" that sets a task ("Write…", "Describe…").

**Rejected.** A first call that only finds the topics, then one for the cards: a third call for what one field does.
A larger model: Haiku reads and rephrases well enough for cards, and the owner asked to stay cheap; the topics field
adds a few dozen tokens a call.

**Disclosed.** Tried against a fake provider only, as D138 was: the first real answers are the owner's next file. The
rules still cannot tell a lecture's central topics; they keep what has a card's shape.

## D238. The coach tutors a course's content; the student's own AI one tap away (2026-12-10)

The owner, on the coach declining "L10 and L11 for a quiz tomorrow: make me a document with what matters most": "if I
were a user I'd drop at once". And: "why not let students use the AI they prefer (ChatGPT, Claude, Gemini) without
leaving the app, rather than paying for it ourselves?" D65 had kept the coach to the tips' research and made it decline
any work on a course's content.

**Chosen.**
- **A tutor.** The coach answers two kinds of question. Advice on how to study stays as D65 made it. A course's content
  (a lecture, a topic, what matters for a test) now gets a sheet: a short answer, five to ten key points in the model's
  own words, and three to five questions to test oneself, each answer folded until tapped. It reads the course's files
  that the question names (the text read from Moodle, D208, matched by their titles' words: "L10", "lecture 10",
  "attention"), at most 60,000 characters, and names them; without them it answers from general knowledge and says so.
  It still declines graded work and an exam while it runs, and still sends health questions elsewhere. Claude Haiku 5.5,
  up to 4,000 tokens an answer, within the five answers a day (D176).
- **The student's own AI.** Under every answer of the coach, and on the focus page beside what the session is on, three
  buttons open ChatGPT, Claude or Gemini in the student's own account, with the question and a tutor's instructions
  (explain simply, then one question at a time) already written: in the address for ChatGPT and Claude, copied before
  Gemini opens. Their account, their cost; the clock goes on meanwhile (D236).

**Rejected.** Embedding those apps in a frame: they refuse to be framed, and their sign-in would not work inside it;
their subscriptions cannot be used by another app. A model trained or distilled by the project: Claude Code's credits
cannot pay for training nor for the app's AI, Anthropic's terms forbid training a competing model on Claude's output (as
far as read here; to check before any such step), and a model of its own needs a server with a GPU, dearer than the few
dollars a month the capped calls cost. A key of the student's own for the in-app coach: few students have one; kept for
later.

**Disclosed.** The tutor ran against a fake provider only. Whether ChatGPT and Claude keep taking words in the address
is theirs to change; Gemini takes none. The privacy page now says the coach sends the course files a question names (the
owner's to approve, C2).

## D239. Flashcards by topic, and the cards ticked moved or deleted (2026-12-10)

The owner, with a screenshot of a course's 41 cards in one list, among them "Q", "V_i" and "Head 1": "I want to manage
the cards not only by course but by topic too; I want to be able to delete them too". A card could be deleted only
from its own page, one at a time, and a course's cards were one list.

**Chosen.**
- **A card is on a topic**, a lecture or a chapter, or on none: a word or a few, at most 80 characters, spelt as the
  student's cards already spell it ("groups" typed again goes under "Groups"). Cards made from a course's materials
  keep the topic of the syllabus the model filed them under (D101). Cards from a file or pasted notes go under the
  notes' subject: the model now names it first (at most six words, never a file name), else the file's name ("L10
  transformers"), else a note's title; the maker's Topic field shows it, to change before adding. A new card and a
  card's page have the field too, with the course's topics to pick from (its cards', then the syllabus's).
- **A course's list by topic**, in the order each topic was first used, those on none last ("No topic"), each with
  "Review": the topic's cards not yet answered today, the due first, as a week's practice (D87).
- **Ticks.** Each card has a tick, each topic a box that ticks all its cards; under the list, "Move" puts the cards
  ticked under the topic written (none if empty) and "Delete" deletes them with their answers. Move comes first, so
  Enter in the field moves and never deletes. The bar shows once a card is ticked, with how many; without the script
  it stays in view and each card is ticked on its own.

**Rejected.** A topic per card from the model for a file's notes: it named three to eight subtopics of a single
lecture, which makes some sixty groups in a semester; the lecture is the topic a student reviews before a quiz. A
confirmation before deleting (D165: none that need not be; the cards are ticked one by one or by their topic's box
first). An undo: it would keep deleted cards somewhere, against deleting meaning deleting; for later if asked.

**Disclosed.** The cards made before have no topic: they are under "No topic" until ticked and moved. The notes'
subject was checked against a fake provider only. A topic's spelling is matched without regard to case for Latin
letters only (SQLite's NOCASE).

## D240. A course's page is its room: classmates' questions, the tutor first (2026-12-10)

The owner chose A and B of the proposals to make the app "every student's headquarters", the community playing a large
part: "A. a course's room: one page per course with everything (Moodle files, cards, classmates' notes, the tutor, who
studies it now)"; "B. questions and answers per lecture: classmates of the same course answer; the tutor answers first
from the files".

**Chosen.**
- **The room is the course's page**, not a new one: it already held the plan, the weeks, the materials, the cards and
  the notes (D88, D174, D208). A bar under its title goes to each part, and a new part, Classmates, holds the rest: who
  among the people the student follows studies the course now (Studying now, D108), a question to its classmates, its
  questions, and "Ask your own AI" (D238).
- **A question is a post of its own kind**, so the network's rules hold without new ones: who sees it (everyone or
  followers; never only oneself), reports, blocks, hiding. It has its course, a lecture or topic (picked from the
  course's topics or typed) and the words. Answers are comments; its asker marks one "It helped", as an author accepts a
  fix (D141); "Me too" is the kudos. It is listed on every page of a course of that name, the asker's university's
  questions first, and in Explore's kinds; not in the diary.
- **The tutor answers first**: with AI on, the question goes to the coach as a tutor (D238) with the course and lecture
  named, so the course's files are read; its sheet (answer, points, questions to test oneself, the files read) is kept
  with the question, labelled as written by AI, for everyone who sees it. A declined answer, or AI off, leaves it to
  classmates. It counts as one of the coach's answers of the day. A question is checked before the tutor is asked.

**Rejected.** A separate room page beside the course's (two places for one course). Waiting hours before the tutor
answers (a quiz is tomorrow; and a scheduler for it). Matching classmates by a shared course list across plans: there
is none, each student names their courses; the name and the university are what is known.

**Disclosed.** A course named differently by two students ("Algebra 3", "Algèbre III") makes two rooms. The tutor ran
against a fake provider only. Nobody is told when their question is answered yet. The privacy page says questions and
the tutor's answers are kept and shown (the owner's to approve, C2).

## D241. Studying together from a link: a focus session's room (2026-12-10)

The owner chose D: "studying together live: a Focus session shared by a WhatsApp link, with the same timer and who is in
shown". Studying now (D108) shows who studies; nobody could study with them.

**Chosen.**
- **A running session opens a room**, from its card on the focus page: a link to send on WhatsApp (its words written:
  "Study {course} with me now on Repetita, same timer: {link}"), by the phone's share sheet, or copied. The room lasts
  until the session's length ends, or three hours from now without one; twelve people at most.
- **A classmate joins with their own plan**: the link's page (`/r/<code>`) offers the plan this device remembers
  (as a group's invitation does, D40), and the room's page on their plan joins in one tap. A session they have
  running goes in the room; otherwise one starts on the room's course with no length of its own. Each keeps their own
  clock, minutes, rewards and diary; the room gives everyone the same end, its countdown and who is in, kept up by the
  focus page's heartbeat.
- **Leaving** keeps the session going, alone; finishing or cancelling it leaves the room too.
- **Anyone with the link** sees the course, how many are in and the minutes left, never who; the page is not listed
  nor cached (as D233's). Inside, people show by their handle, "a classmate" without one. Someone blocked either way
  is refused. A deleted plan takes the rooms it opened.

**Rejected.** One clock for everyone, started by the host: the app's lengths are fixed (D67) and a late joiner would
start mid-way; the shared end does the work. Live audio or video: another kind of app, and of privacy. Chat in the room:
the focus page is for focusing; the room's course has its questions (D240).

**Disclosed.** The list of who is in is as fresh as the heartbeat (a page in the background beats less often). A room's
link works for anyone who has it until the room ends; there is no taking it down but leaving.

## D242. Five places, on a laptop as on a phone (2026-12-10)

The owner chose F: "simplify the menu: five places (Today, Calendar, Courses with the cards, files and tutor inside,
Community, You)". The phone's bar had the five since D97; the laptop's sidebar (D136) listed thirteen: the five, Focus,
Flashcards, To-do, Progress, Moodle, the map, the tips, Settings.

**Chosen.** The sidebar's sections are the phone's five, in its order (Today, Calendar, Courses, Community, You), above
the courses' list and Moodle, where the courses' files come from (D163). Each page marks the place it lives in: Focus in
Today, the flashcards and the coach as tutor in Courses, the to-do, progress, tips and settings in You, the map in
Community. The cards due are counted on Courses. Courses opens with what one studies with: Flashcards (with the cards
due), Ask the tutor and Classmates' notes, one tap each.

**Rejected.** Dropping Moodle's row: the student's Moodle is where every course's file comes from, outside the app, and
one row away is what D163 asked for. A sixth place for Focus: it starts from Today's next session and from each course.

**Disclosed.** Focus, the flashcards and the to-do are a tap further on a laptop than before (as they were on a phone).

## D243. A course's page that does not overwhelm, and Focus on a wide screen (2026-12-11)

The owner, on a course's page: "it's so not engaging to look at algebra, it just feels overwhelming"; on the focus page
on a wide laptop: "all this free space here". The study plan stacked a card a week (fourteen for a semester), Week by
week listed the same weeks again, and the focus page was one narrow column in the middle of the screen.

**Chosen.**
- **A course's page.** The plan's weeks are rows of one card, not a card each. The weeks done fold into one row that
  opens ("6 weeks done · Week 1 – Week 6"), in the plan and in Week by week; this week stays open and tinted; the weeks
  to come are rows. On the demo's course the page went from 5,035 to about 4,000 pixels at laptop width.
- **Focus on a wide screen** (1,100 pixels and wider): the clock in a column of its own, held in view while the page
  scrolls, and beside it what the session works with: the week's material, the steps, the room (D241), the student's own
  AI (D238), the garden and the rewards. On a phone, the same under the clock: the week's material now follows the clock
  rather than pushing it down.

**Rejected.** Merging the plan and Week by week into one list: they answer two questions (what to study and how; where
each week stands in memory) and the second carries the week's actions; folding both was the smaller change. A fixed
width for the focus page's two columns: the clock's column takes what the screen leaves.

**Disclosed.** A link to a folded week (`#w5`) opens it where the browser opens a fold for a link (Chromium does).

## D244. Pointing at a part of the app and telling Claude (2026-12-11)

The owner: "a way for me, from inside the app, to point you directly at the things I have doubts about or would ask
your advice on, so that we act together on what should be improved". Until now a doubt reached Claude as a screenshot
and a description of where it was, typed again into a chat.

**Chosen.**
- **Point at something**, at the foot of every page of a plan (and the "." key on a laptop, not while typing): the
  page waits for a tap, outlining what the pointer is on, with a hint at the top that stops it when tapped (or
  Esc). A tap opens the message sheet (D43's kinds: idea, something wrong, a question) with what was tapped named
  in it. The message keeps the page, and a short description of the part: a CSS path to it, its first words, the
  screen's size, the theme. The plan's address is cut from the page as in every message (D43).
- **For Claude**, on the owner's inbox: the unread messages as one text, newest first, each with its page, the part
  and its words, ready to copy into a chat with Claude in one tap, and **Mark all as read** once handed over. Claude
  finds the part from the path and the words, in the templates.

**Rejected.** A screenshot sent with the message: a picture of a plan's page carries a student's courses, names and
notes to the owner, which a CSS path and a few words of the tapped part do not; and a page drawn again in the browser
is a large library or an unreliable copy. Sending the messages to Claude by itself (an API call or a GitHub issue
from the server): it would put students' words into a third service without their consent and need a key on the
server for it; the owner copying is one tap and keeps the choice of what goes. Pointing only for the owner: any
student's doubt about a page is as useful, and the sheet is the same.

**Disclosed.** The path is how the page was built when it was tapped; after a change to a template it may point
nowhere, and the words are then what finds it. The first 200 characters of the tapped part are kept: if a student
taps their own notes, those words reach the owner, as anything typed in a message does. The privacy page says so,
and that the owner may pass a message to Claude without the plan's address (the owner's to approve, C2).

## D245. A session's sheet you can take in at a glance (2026-12-11)

The owner, on the sheet a session opens on the calendar: "too much text for a student who surely does not want to read
all of it". It held the session's kind, day and time, its title twice (AUDIT 176), a paragraph on how to do it, a line
on why now, a card of points with their rule, then the date and time to move it.

**Chosen.** What the session is (its kind, day, time and name) and what it gives (its points) show; when it has begun,
the question of how it went. How to do it and why now, with the points' rule, fold under "How, and why now", as on
Today; moving it folds under "Move it". The session's page is one tap away, as before.

**Rejected.** Cutting the paragraph on how to do it: it is what makes a session more than a slot in a calendar, and
the students who want it are one tap from it. A shorter paragraph for each kind: the same words are on Today and on the
session's page, and a second wording would drift from them.

## D246. The day of an exam goes to it (2026-12-11)

The owner: "today I have a quiz in Deep Learning, and when I took the morning's lecture off, saying I skip it, instead
of giving me Deep Learning it gave me philosophy for next week". The freed block went to exam practice for a partial
exam six days later (its turn by D46's rule). The plan took the quiz as Deep Learning's exam (the calendar drew it as
one), its practice done and its topics above 90 %: no rule asked for it.

**Chosen.** A rule before exam practice: a block on the day of an exam, ending before it, goes to that exam: its
practice while any is left (D46 gave it that already; it now says "the exam is today"), else a last self-test on its
weakest topic, however well it is remembered ("the exam is today: a last self-test of …"). For a final exam, a partial
exam and a test the student gave as their exam alike: a student does not prepare another exam on the morning of one.

**Measured** (`benchmarks/fsrs6_product.py`, the synthetic semester): it costs other exams a little, as D147's last pass
did. Scored by FSRS-6, the lowest recall at an exam of the plan made with FSRS-6 goes from 0.761 to 0.747 at 12 hours a
week and from 0.829 to 0.793 at 15, and stays 0.849 at 18; the topics at 90 % or more stay 31, 44 and 58, and the mean
recall moves by a thousandth. D52's and D54's tables are re-run with it.

**Rejected.** The last self-test only before a partial exam, which left the benchmarks as they were: the owner's quiz
was their course's exam in the plan, so it would not have helped them, and a final's morning is the same morning.

**Disclosed.** A quiz marked as one (D61) already had its hour of preparation before it, as a deadline (rule 1). A test
given as the course's exam is the end of that course in the plan: its topics are not reviewed after it.

## D247. Flashcards from the file you pick, written by the strongest model (2026-12-11)

The owner, making cards from a course's materials on a phone, without the PDFs on it: "it reads all the documents,
when I may want to pick one in particular to make flashcards from. This feature is maybe the most important, because
it lets spaced repetition happen anywhere, anytime"; "long mathematical proofs or arguments can be split into
different but contiguous cards"; "let us make it perfect, whatever it costs, and then, from that ceiling of efficiency
for a real student with real needs, start trading off with the cost".

**Chosen.**
- **Pick what to read.** A course's files read from Moodle and the notes the student may open are a list to tick; a
  tap writes cards from the ticked ones alone, and with none ticked from all of them, as before. A file saved twice on
  Moodle ("(1)", "(2)") is listed once (AUDIT 177).
- **Proofs as runs.** The model is asked to turn a proof, a derivation or a long argument into a short run of cards,
  one step each, in order, each front naming what is proved and which step ("Proof of Lagrange's theorem, step 2 of
  4: …"), so that the run reviewed in order rebuilds the whole; the check keeps a run's steps as cards, not repeats.
- **The strongest model.** Flashcards are written and checked by Opus 5.5 (D101 had Haiku 5.5). A course's study plan
  from Moodle (D208) stays on Haiku 5.5 (`PLAN_MODEL`), under its price step; each model can still be named by the
  server (`CPS_AI_CARDS_MODEL`, `CPS_AI_PLAN_MODEL`).

**Measured** (`benchmarks/syllabus_cost.py`, prices times documented token counts, no call made): a whole course's
materials, 150,000 characters and up to 60 cards, 0.39 to 0.55 USD a call with Opus 5.5 against 0.0098 to 0.0137
with Haiku 5.5, the cap reserving 0.85; a file of notes written and checked, at most 0.92 USD against 0.023. At the
default monthly cap of 10 USD that is about ten such files a month for the whole server: the cap
(`CPS_AI_MONTHLY_CAP_USD`) is the owner's to raise. A file picked alone costs a part of a whole course.

**Rejected.** Sonnet 5.5 as the middle (0.20 to 0.27 USD a course): the owner asked for the ceiling first, and the
trade-off to come starts from it. Points and the community for reviewing cards: the owner's next step, once this is
in hand.

**Disclosed.** No answer of Opus 5.5 has been tried on real notes here (no key): the cards, the runs of a proof and
the check ran against a fake provider. A call of the strongest model on a whole course takes longer; the wait is up
to four minutes (`CARDS_TIMEOUT`).



## D248. Flashcards by the middle model, a file's cards made once a class (2026-12-11)

The owner, about to launch for 19 and 50 students: "we must find an efficient middle between Opus 5.5 and Haiku,
because if I launch the app for 19 + 50 students and they all use the flashcards, how much does it cost me? Too much".

**Chosen.**
- **The middle model, the strongest with premium.** Cards are written and checked by Sonnet 5.5 (`CARDS_MODEL`), at
  half Opus 5.5's price; a plan with premium (D176, a code the owner gives) has Opus 5.5 (`CARDS_PREMIUM_MODEL`), as
  D247 gave everyone. Each is the server's to change (`CPS_AI_CARDS_MODEL`, `CPS_AI_CARDS_PREMIUM_MODEL`).
- **A file's cards made once a class.** The cards the model wrote and checked from a course's files alone are kept
  (`file_cards`), under the digest of those files' texts and of the instructions (which hold the language), and a
  classmate who makes cards from the very same files is given them at once, without a call, filed under their own
  topic of the same title. Only someone whose own Moodle gave them the same text to the character is given them; cards
  from notes, a student's own or a group's, are never kept. A stronger model's cards replace a weaker's, and are given
  to all; a student whose model is stronger than the kept cards' makes them again. The page says when cards came from
  a classmate's making. They go with the plan of who made them.
- **The check writes only what it fixes.** It wrote every card back, kept or dropped; an output token costs five
  times an input token, and the card's index already says which it is.

**Measured** (`benchmarks/syllabus_cost.py`, prices times documented token counts, every answer's whole cap billed, no
call made): one file picked on Moodle, its first 12,000 characters, written and checked, at most 0.2846 USD with
Sonnet 5.5 against 0.5693 with Opus 5.5 and 0.0142 with Haiku 5.5. A month of the pilot, two classes of 19 and 50
following six courses each, three new files a course a week and every student making cards from every file: at most
1,531.93 USD with Sonnet 5.5 if each student paid for each file, 44.40 paid once a class (88.81 with Opus 5.5, 2.22
with Haiku 5.5). That is an upper bound: an answer seldom uses its whole cap, and not everyone makes cards from every
file. What is spent is on the owner's review page, and the monthly cap (`CPS_AI_MONTHLY_CAP_USD`) stops every call
past it, the rules then reading the notes.

**Rejected.** Haiku 5.5 for everyone (its cards were the complaint of D138). Opus 5.5 for everyone (D247): twice
Sonnet's price, and the trade-off the owner asked for. The Batch API (half price): its answer can take up to a day.
Prompt caching between the writing and the check: their instructions differ, so the cached prefix would be short.
Cards from notes shared too: a student's notes are theirs.

**Disclosed.** Sonnet 5.5's and Opus 5.5's cards ran against a fake provider only: how much better Opus's are was not
measured. A file posted again with one change is a new call. How often classmates pick the same files is for the
pilot.


## D249. Points for reviewing flashcards, and the day's cards in the community (2026-12-11)

The owner: "reviewing flashcards gives points and shows in the community to other students, so that people are keener,
in their free time, to recall the definitions".

**Chosen.**
- **+1 a card answered, at most 20 a day** (`CARD_POINTS_A_DAY`), each card once a day however often it comes back.
  The points count in the level and in the week's league, and a day of cards is a day studied there. A card's answer
  is the app's own record, not a word given (a session done is), and takes seconds: twenty, about a day's reviews,
  are worth two sessions done and less than one vouched for, so a deck made for points cannot outrun the plan's
  sessions. The league's rule says it.
- **The day's cards in one tap.** At the end of a review the day's points are said, and "Show your followers" posts
  the day's cards: how many were answered, how many recalled at their first answer, the points and the courses,
  counted by the app, never typed. One post a day, renewed with the day's counts when shared again (its kudos and
  comments kept); followers see it in their feed, and its menu can show it to everyone. Explore can be filtered to it.
  Without a handle the points are said and nothing is shared.

**Rejected.** A post made by itself after each review: the owner's rule is that the network sees only what the student
chooses to show. Points with no daily limit: a pasted deck would buy the league. A point an answer: a card shown again
after "Again" would count twice.

**Disclosed.** Whether points bring students to review in their free time is for the pilot. A deck of easy cards made
for points earns them, within the day's twenty. Checked in Chromium only.


## D250. A phone's screen used to its edges, and the calendar zoomed out (2026-12-11)

The owner, with screenshots of Settings, You and the calendar on a phone: "why does it not take the whole screen? why is
the padding still like this?"; "still padding problems, and the calendar is very crowded: maybe fill the space better
and zoom out a little".

**Chosen.**
- **The status bar in the top bar's colour.** The page told the phone one grey (`#f2f2f7`) for its status bar, whatever
  the theme, so a band of grey sat above the app's own bar. `ui.js` now gives it the top bar's colour as drawn (the
  bar's over the page's), and again when the device turns dark or light.
- **Less room lost at the sides.** On a phone a card is 10 px from the screen's edge and its words 14 px inside it, 24
  px in all where they were 32; a card's first heading has no margin over it (AUDIT 178).
- **A long form's button where the form ends,** on a plan's pages on a phone: floating, the "Save and plan" button of
  Your week covered the fields under it and left them showing between it and the tab bar, as the share forms' did
  before D141. Setting up, with no tab bar, keeps its button at hand.
- **The calendar zoomed out on a phone:** 42 px an hour where it was 54, so a day from noon to night is on one
  screen; the hours' column 44 px, not 52; the bar above it shorter. In a week on a phone each day's name sits over its
  number, so seven fit, and a title wraps within its column ("Alge-bra 3", hyphenated where the browser can) instead
  of ending in an ellipsis ("Alg…"); the time is in the box's sheet. A laptop's calendar is as it was.

**Rejected.** Cards from edge to edge on a phone (no gutter): their rounded corners and the page's sky are the look the
owner chose (D222). Pinching the calendar to zoom: more to learn and to get wrong under a finger that scrolls and holds
(AUDIT 175); one zoom that shows the day was asked for. Course names cut to initials in a week ("AS" for Advanced
Statistics): the owner reads the names. A status bar the page draws under (`black-translucent`): iOS then writes the
time in white, unreadable over a light top bar.

**Disclosed.** Checked in Chromium at 393 px and 1280 px, not on an iPhone: whether iOS repaints its status bar when the
page changes the colour it asks for was not seen here. Breaking a word is the browser's: with a dictionary for the
page's language it hyphenates; without one (Chromium here) a word breaks without a hyphen ("Algeb/ra 3").


## D251. The laptop's sidebar: the five places, each a fold of what lives in it (2026-12-11)

The owner, with a screenshot of the sidebar (the month, "On the calendar", the five places, "Your courses", Moodle):
"in here we could have, yes, only the five main things, but they could be toggles for what is nested inside".

**Chosen.** The sidebar is the five places of the phone's bar (D242), each a fold (`<details>`): its name goes to its
page, the arrow at its right opens or closes what lives in it, indented under it, as Notion's sidebar does. Today:
Focus and the diary. Calendar: the month, each day a link to it, and on the calendar its courses' switches. Courses:
the courses with the days to their exams, the flashcards with the cards due, the tutor. Community: Explore, notes,
groups. You: progress, the to-do, the map, rewards, study methods, tips, settings, connections. The place of the page
opens by itself; a fold opened or closed by hand stays so on that device (`ui.js`, the browser's storage). Moodle stays
under them. Without scripts every fold opens and closes as it is.

**Rejected.** Every fold open (the sidebar was as long as before, which the owner wanted shorter). Opening a place's fold
when its name is clicked as well as going to its page (two things for one click). A fold's state kept on the server
(a setting for a habit of one device).

**Disclosed.** A page drawn by the server with its own place open may close or open a fold a moment later, when
`ui.js` puts back what the student chose. Checked in Chromium at 1280 px; the sidebar is hidden under 1100 px.


## D252. The day's recap: effort in what was recalled, as cards to share (2026-12-11)

The owner, with eight screenshots of a gym log's recap after a workout (a receipt of the sets, the volume in one big
number, the reps per set as a curve, the heaviest set as a record, the muscles worked, four figures in tiles, each card
on a photo or a dark ground, in one of three letterings): "they are so inspiring, we need to replicate that; we need to
find agreed upon metrics for studying effort more than time spent on it, because it really makes the striving more
rewarding and shareable".

**The metrics.** What research agrees most helps learning is retrieving what was learned (practice testing) and
spacing those retrievals out; both were the two techniques rated of high utility in Dunlosky et al. (2013), and a
retrieval that is harder, and still succeeds, does more for memory (Bjork's "desirable difficulties"). So a day of study
is counted as a gym counts a workout, in what was done rather than in minutes:
- **Answers** (the reps): each flashcard answered and each of the plan's self-tests, recalled or not.
- **Recalled**: the share of them the student recalled, by their own answer.
- **Memory days** (the volume): the days each answer added to how long its memory holds, the memory model's stability
  after the answer less before, never below zero; for a flashcard seen the first time, all of its new stability. It
  is D82's measure, which D218 already shows after self-tests; a harder recall at the right moment adds more.
- **The hardest recall** (the heaviest set): the lowest chance the model gave of an answer that was then recalled.
- Time timed with Focus stays one figure among them, not the measure.

**Chosen.** `/p/<plan>/day-recap` (from the end of a timed session, the end of a review, and Show off): the day's sums,
then six cards of 1080 × 1920 drawn on the server (`web/recapcards.py`): a receipt (a row a course, the day's sums, the
total, a barcode of the answers, on a torn strip), the memory days in one number, the hardest recall as a record in
gold with its card's question, the chance at each answer as a curve (recalled filled, forgotten hollow), the day in
four tiles, and the answers split by course in a ring. Five grounds (dark, sky, night, ember, none: a sticker to lay
over the student's own photo in the story, its words lifted by a shadow) and three letterings (a sans, a mono, a serif
the phone has). A card with nothing to say is not offered: no curve without three answers that had a chance, no
hardest recall without one below 90 %, no split with one course. Each picture is made on the device and handed to the
share sheet as D221's are; nothing is posted. Each flashcard answered that day is replayed from its first answer with
the student's own parameters (D53) when fitted, as answering scheduled it (`cards.day_answers`).

**Rejected.** Minutes as the headline (the owner's point: time spent is not effort). A score of its own made of these
figures with weights (a number no one agrees on; each figure here has a meaning a student can check). A photo of the
student's taken and drawn on the server (the "none" ground lets the story app put the card on any photo, and nothing
leaves the phone). The muscle map of the gym log: the map of what is known (D226) is its counterpart, already a card.

**Disclosed.** The memory days and the chances are the memory model's estimate, said on every card; for a flashcard
they are recomputed with today's parameters, so a day's figures can move a little when the parameters are fitted again.
A card drawn as a picture takes the phone's fonts (D221). Checked in Chromium at 393 px and on each card at its size,
not on a phone's share sheet.


## D253. A quiz next week comes first: prepared over the days before it (2026-12-12)

The owner: "next week I have two programming quizzes and a philosophy presentation, yet today's plan tells me to study
statistics. That doesn't look very optimal, and this is really the central point of our application."

**Why the plan did that.** A class marked as a quiz (D61) brought one thing: an hour's task, due when the quiz began.
The deadline rule (the assistant's rule 1) gives a task a block only once the blocks left before its deadline barely
cover it, so the hour landed at the last moment, or, marked weeks ahead, in the first free block, six weeks early
(`benchmarks/quiz_ready.py`). Every other block of the days before went to the most faded topic of any course (rule 4):
statistics.

**Chosen.** A quiz in class is a test that is close, in the assistant's rule 2, after the day of an exam (D246) and before
exam practice and self-tests:
- In the four days before it (`QUIZ_PREPARATION_DAYS`), two self-tests of its course (`QUIZ_PREPARATION`), on two
  different days: the first once the quiz is four days away, the second once it is two, or earlier when too few days
  are left with a free block within the week's budget (a Monday quiz with Sunday off, a week spent by Friday). The
  nearest quiz goes first.
- Each is a self-test of the week of the course taught in the 14 days before the quiz (D194's `QUIZ_READY_DAYS`) it
  remembers least, whatever its recall (any week of the course when none is that recent): a quiz asks about what was
  taught lately, and a short self-test is the practice it rewards [ref:yang2021]. It counts as a review in the memory
  model, so the course's later self-tests move with it. Its sentence says so (a quiz of Algebra 3 on Thursday 5
  November, on the sample semester): "The quiz is in 3 days: a self-test of the lectures of the week of 19 October,
  the recent part you remember least (about 93%), prepares for it (1 of 2)."
- A self-test of the course that another rule placed counts as one of them when it falls in its turn (the first
  within four days, the second within two): the plan does not add what it already does. Reported ones count the same
  way when the plan is made again.
- A course with nothing to self-test (no exam in the plan) gets a session named for the quiz ("Quiz prep: course").
- The hour's task goes. A plan made before keeps its quiz marks; their tasks are removed, unless done, at its next
  refresh.

Measured (`benchmarks/quiz_ready.py`, the sample semester at 15 hours a week, a quiz on each course's first class from
9 November in turn, marked a week before it, the plan followed until then): the predicted recall, as the quiz begins,
of the course's weeks taught in the 14 days before it rises from 0.953 to 0.978 in the mean over the six courses
(Advanced Statistics 0.942 to 0.982, Deep Learning 1 0.941 to 0.971), with the same self-tests over the semester (159.8
and 160.0) and the recall at the exams 0.9270 and 0.9265; the topics at 90 % or more at their exam go from 45 to 47.67 of
66. Tried and kept out: two self-tests over seven days (0.961: a self-test a week before counted as one of them) and
three over seven days (0.966).

**Rejected.** Treating a quiz as an exam with exam practice (a past paper under exam conditions is not what a quiz in
class asks). More time for a quiz (the hour of D61 became two blocks; more took from the other courses for less). Moving
the work on every task due within the week ahead of self-tests (a presentation added as a task is still planned by the
deadline rule; changing it would move every assignment, which nobody asked for and nothing measured).

**Disclosed.** Only a quiz the app knows of is prepared for: one marked on its class ("Is it a test?" on the calendar).
A presentation in class has no kind of its own: marked as a quiz, its course is self-tested before it; added as a task,
it is planned as one. The four days, the two self-tests and the measure are the model's estimate with average weights;
no student was measured. A quiz's prep session with nothing to self-test, moved by hand, says "the exam" in its reason.


## D254. Flashcards first: open the app, review in one tap (2026-12-16)

The owner, with a screenshot of a card under review and Spark's tip below it: "the tip in the middle gets in the way;
it must be extremely accessible: a student opens the app, sees what they can do today, boom, flashcards, so they can
review, earn points, share with their friends. It must be truly frictionless to open the app, review a couple of
definitions, earn points and share; for longer sessions we already have the architecture." And, on a course's page:
"hard to navigate: why the near transparent headings, why all the 'going on from week 1'?"

**Chosen.**
- The cards waiting are the first thing on Today, under the greeting and before the plan's next session, for every
  student with cards due: their count, "+1 point a card" (D249) and one tap to the review. The Flashcards widget,
  off unless switched on (it was not among the six to start), is gone from Edit Today.
- While cards are left, the review shows the card and nothing else; Spark's tip (D135) waits for the end of the queue.
- A course's study plan shows a part that goes on over several weeks (D212, D213) as one row, "Weeks 1–7", instead of a
  row a week saying "going on from week 1"; this week stays a row of its own, and the weeks done are no longer greyed.
- The Moodle guide names the courses the key found that are linked to none of the plan's ("Economics of AI"), with
  the way to plan one: an exam date in Settings (the owner: "it never considered the Economics course, though I
  pasted the key"). The plan is made of the courses with an exam (D185); before, such a course was silently left out.
- The day's recap (D252) takes a photo of the student's own behind every card ("one should be able to upload an image
  if they wish"), put together on the device as D224's photo card is: the words drawn from the sticker ground over the
  photo, the photo never sent. Without the page's script, the grounds stay.

**Rejected.** Opening the app straight onto the review (a student with a session planned now would lose it; the review
is one tap). Keeping the widget as a choice beside the strip (two ways to show the same count).

**Disclosed.** Checked in Chromium at 390 and 1280 px.


## D255. Margins and layout, the same on every page (2026-12-16)

The owner, with screenshots of Today and You on a phone: "padding ugly, top bar ugly"; then "margins everywhere and
layout first". Measured in Chromium at 393 px on ten pages, in Spark and in Sky: every page's title and cards stood
10 px from the screen's edge (D250) but Today's, at 20 and 16; the top bar was a band of white glass across the sky
at the top of every page; a fold's head in a card added 12 px above and below it to the card's own padding.

**Chosen.**
- Today on a phone at the same 10 px as the other pages, its greeting in line with their titles.
- Over a sky, the top bar is the sky itself at the top of the page and becomes its glass once the page moves under
  it, as the plain themes' bar already did (D37); where scroll-driven animations do not exist, it keeps its glass.
- A fold's head inside a card keeps no margin at the card's edges: "› Change", "Add a link" and "6 weeks done" sit in
  the card's padding alone (the weeks done went from 122 to 48 px high).
- A group's heading between cards (You's "Your study", Settings' groups) in line with the words inside the cards, as
  `.section-title`'s are, not on the card's edge; the avatar's card keeps its arrow at its right edge.
- A session's report on Today ("Nothing, Some, Most, All, Skipped") fills the card's width, each answer its column's;
  it sat in half the card, each answer at its column's start and "Skipped" alone under them.
- The calendar's list: a class's "Can't go?" and "Is it a test?" on one line, the one opened below them (each took a
  line of its own, doubling every class's height); its weeks' bar on one line, "Earlier" and "Later" either side.
- On a phone, a page's line under its title stays clear of the garden's sprout in the corner (D73) instead of running
  under it (Courses, Progress).

**Rejected.** Wider margins on every page instead (D250's 10 px was the owner's own ask). Hiding the top bar while
scrolling (it holds the + and the mascot, used at any point of a page).

**Disclosed.** A page too short to scroll keeps the glass bar, as before. Checked in Chromium at 393 and 1280 px, in
Spark and Sky; not on an iPhone, whose Safari has scroll-driven animations only from version 26.


## D256. A course's document, uploaded on its page (2026-12-16)

The owner: "on the courses' page, where there is no syllabus, as for Ethics and Philosophy of AI, one should be able to
upload a document that contains the course's structure, its materials and so on."

**Chosen.** On a course's page, under Material, "Upload a document": a PDF, Word, PowerPoint, OpenDocument or text file,
read on the server as notes are (D134), the file itself not kept.
- Its text is kept with the course's files read from Moodle (`course_texts`), so it is among the sources flashcards are
  made from (D247) and what the tutor reads; reading the course from Moodle again keeps it.
- When it reads as the course's program (a content section, or a schedule by week, lecture or date, three topics or
  more), its topics go on the course's weeks and their sessions (D81), unless the course has topics given another way
  (pasted, a classmate's, Moodle's): those are kept.
- Each document is listed with its cards and "Remove"; a course keeps ten at most. When Moodle sent a course with
  nothing to read (D214), its box offers the upload first.

**Rejected.** Keeping the file (its text is what is used, and a file is a copy of the teacher's work on the server).
A study plan written by the model from the document now (the Moodle path's, D208): a next step, once the pilot shows the
rules' topics fall short.

**Disclosed.** A program is told by the rules alone: a document that is not one keeps its text and changes no topics,
and a program without weeks, lectures or a content heading is not recognised. A scan has no text and is refused.
Checked in Chromium at 393 px.

## D257. Match, the first mini-game (2026-12-16)

The owner: "test themselves as a mini-game (maybe we can make more mini-games!!!)".

**Chosen.** Under Flashcards, "Play Match": six of a course's cards, their questions in one column and their answers
in the other, shuffled; tap a question and its answer to clear the pair, against the clock. A wrong pair adds five
seconds. The best time is kept per course and said when beaten. A course plays once it has three cards whose two
sides are short enough for a tile (90 characters each, no two alike); the cards seen least lately come first.
The game works with the page's script; without it the page says so and links to the review.

**Rejected.** Counting a round as a review, or giving it points: matching is recognising an answer among six, not
recalling it, and FSRS's schedule rests on recall (D29); a game that moved cards or gave points would reward the
easier task. A board of more than six pairs: at phone size twelve tiles already fill the screen.

**Disclosed.** A round changes no card's schedule and gives no points; its best time is kept on the plan, not
compared with classmates. Checked in Chromium at 393 px.

## D258. The review as a game's screen; the pages' foot (2026-12-16)

The owner: "the flashcard playing MUST BE more dopaminergic, fill the whole space, the student does not need to know
when the cards are gonna come back based on their retrieval, there could be hints too, I don't want the specs at the
bottom of the page for each page (how it works, the science behind it etc.)".

**Chosen.**
- The review fills the screen between the top bar and the tab bar: the question in the middle in large type, "Show
  the answer" and then the four answers at the thumb. Above it, the way back, a bar of how far through the day's
  cards, and the day's points from cards, with a "+1" that jumps when an answer earns one (D249's +1 a card, up to
  20 a day). Answers recalled in a row (all but "Again") are counted above the card, larger at each fifth; the
  phone buzzes on an answer where it can.
- The four answers no longer say when each brings the card back: the model schedules each as before (D29).
- A hint, one tap under the question: each word of the answer with its first letter and a line for each letter
  after it, digits and signs kept; up to twelve words; none for an answer that starts with a formula.
- Inside a plan, a page's foot keeps only "Send feedback" and "Point at something"; How it works, The science
  behind it, Privacy and Terms are under You. The review and Match have no foot. The public pages keep theirs.

**Rejected.** Hiding the tab bar on the review (the way back is one tap, and the bar is where every place is).
Keeping the run of answers on the plan: it lives in the review's address, a new visit starts at none. A hint that
shows the answer's first words in full, which gives a short answer away whole.

**Disclosed.** A hint does not change the grade or the schedule: the student grades the recall as before. The bar
of how far through counts the day's answers against those left, so on a course's or a week's cards it counts the
day's other answers too. Checked in Chromium at 393 px and 1280 px.

## D259. Moodle on its own (2026-12-16)

The owner: "streamlining automatic retrieval from Moodle"; after the presentation, "while you wait, work on automatic
Moodle".

**Chosen.** Every hour the server goes through the plans with a Moodle key, the app open or not:
- once a day it reads the list of the student's courses on Moodle again (one call); a course enrolled in later, the
  next semester's, is linked to the plan's course of the same name (D211) and read;
- a course linked and never planned is read for the first time; one Moodle refused (nothing there yet) or whose
  reading stopped, again a day later;
- a course planned from Moodle and not looked at for a day is looked at again (D214, which waited for the student
  to open Today or Courses; that look stays too): only a course whose files changed is planned again.
The courses go into the queue the pages already follow (D215), one plan at a time, each in its plan's language.
A course the student unlinked is remembered and never linked again by its name; linking it by hand lifts that.
Connections says it ("It looks at your courses on Moodle on its own once a day, the app open or not") and when it last
looked.

**Rejected.** Making a new file's flashcards on the same round: cards are made by a model and cost money (D248), so
they stay a student's tap until the owner chooses a budget for doing it on its own. Reading at night only: the round
goes by each course's last look, so the load spreads over the day by itself.

**Disclosed.** A key Moodle stops accepting is not said by the round: the courses already planned keep their plan,
and the next tap says the refusal. The round runs where Moodle is read in the background (`cps web`), not in tests'
apps, which read inline and run it by hand.

## D260. Cards and summaries on their own (2026-12-16)

The owner: "streamlining automatic retrieval from Moodle and flashcard making and summary making to help students
keep up with the program and test themselves"; "now work on automatic flashcards and summaries".

**Chosen.** Once a course's files are read from Moodle (a tap, the daily look of D214, or D259's round), its latest
week taught that has files gets, for a student who said yes to AI (D96):
- a summary of the week: two or three sentences on what it was about, up to eight key points in the order taught,
  up to eight terms it defines, by the plan's model (Haiku 5.5: it restates, it does not reason), on the course's
  page under the week, said to be written by AI from the week's files, its formulas typeset as a card's (D199;
  the owner: "make sure the mathematics is well rendered in LaTeX in the summaries too");
- the week's cards, written and checked as a tap makes them (D101, D138, D248), added to the week's deck without a
  tap, one already there by its question left out.
Again only when that week's files change. A classmate with the same files is given the summary and the cards without
a call (`file_summaries`, as `file_cards` in D248), so a class pays once a course a week. These calls have an
allowance of their own (`OWN_ALLOWANCE`): at most four weeks of a plan a day, and only while the month's AI spending
is under half its cap (`AUTO_SHARE`), so the student's own taps keep their day and the cap's other half; what was not
made is tried at the next reading.

**Rejected.** Every week taught, from the semester's start: a course read in its seventh week would cost seven weeks
at once; the earlier weeks stay one tap away ("Make cards for this week"). Summaries by the cards' model: a summary
restates the files, and the plan's model costs a small part of it. A summary of the notes the student wrote: theirs,
and never given to anyone else (D248).

**Disclosed.** The summary and the cards are the model's reading of the files, checked (the cards) against them but
not by a teacher; the page says so. With the default month's cap, the half left to this lasts a class a few weeks; the
owner raises the cap with `CPS_AI_MONTHLY_CAP_USD`.

## D261. True or false, the second mini-game (2026-12-16)

The owner: "maybe we can make more mini-games!!!"; "now work on more mini-games".

**Chosen.** Under Flashcards, "Play true or false": ten statements from a course's cards, each a card's question with
an answer that is its own or, about half the time, another card's; the student taps True or False, as fast as they
can. A right answer turns the card green and counts the run ("4 in a row", larger at each fifth); a wrong one shakes
it and shows the true answer a moment before the next. The best round per course is the one with the most right,
then the fastest. A course plays once it has four cards short enough for a statement (D257's rule), so a false answer
comes from three others. Arrow keys answer on a laptop.

**Rejected.** Typing the answer (recall, which the review is for, and a typed answer is hard to mark fairly). Points or
a change to a card's schedule, for the reason D257 gives: telling a right answer from a wrong one is recognising.

**Disclosed.** As Match: no points, no change to when the cards come back, the best kept on the plan only. A false
statement can by chance be true in another way (two cards whose answers say the same thing); the game takes the
card's own answer as the only right one. Checked in Chromium at 393 px.

## D262. Revise and play at hand (2026-12-16)

The owner: "where can one access the games? … the user must have at their fingertips the occasion to revise and
play, and have their dashboard with plans at hand all the time, and trust it because it is neat, clean, fluid,
frictionless".

**Chosen.** The games are one tap away where a student already is:
- on Today, under the cards to review, a row of Match, True or false and "Your records", once a course has enough
  short cards for a game (three for Match, four for True or false); on a phone, one row of three;
- at the end of a review, "Match" and "True or false", to play on;
- a games' page (`/play`) with each game and its best round by course, in the laptop's sidebar under Courses and on
  Flashcards.
Today stays the dashboard: the plan's next session follows the row, where it was.

**Rejected.** A sixth place in the tab bar (D97's five places are the app's map; a game is a few minutes of the
cards, which live under Courses). The games before the cards to review: reviewing is what keeps the memory and gives
points; playing is the way on from it.

**Disclosed.** The row shows a game only once there are cards for it, so a new plan with no cards sees none.
Checked in Chromium at 393 px and 1280 px.

## D263. What one reading makes, the whole class has (2026-12-16)

The owner: "show me it is reliable: if a student uses it today and connects Moodle, the app on its own downloads the
material and makes the quizzes, the flashcards and so on for the whole class, so we do not spend too much and can
still give quality material".

**Chosen.** What a reading of a course's files on Moodle makes with a model is made once for the class and given to
every classmate whose Moodle has the same files, with no call:
- the course's plan from its files (D247), kept under the digest of the instructions and the input (the files by
  week, the course's name, the language) in `file_plans`; a classmate who would send the same is given it, AI on or
  not, so the class's week topics are the same for everyone;
- the week's summary (D260, `file_summaries`) and its cards (D248, `file_cards`), as before, now given also to a
  student who did not say yes to AI: nothing of theirs is sent anywhere, they are given what a classmate's reading
  made;
- the server's hourly look (D259) reads first the plans that said yes to AI, so what they make is there when the
  others' courses are read in the same round.

`benchmarks/class_pipeline.py` runs the server itself on a class of 30 with the demo Moodle and stand-in models: with
one student saying yes, all 30 have each course's plan, summary, cards, quiz and mix after the first look, from
8 calls (2 courses, 4 kinds); with all 30 saying yes, the same 8 calls. At the worst case it bills (each prompt at two
characters a token, each answer's whole cap) that is at most 0.42 $ for the class, the cards and their check most
of it. `tests/test_class_pipeline.py` keeps both cases.

**Rejected.** Each student's own plan by the model, as before: a model's plans differ from one call to the next, so
their week topics differed, and the cards of a week's topics (kept under those titles, D248) were made again for each
student (AUDIT 187). Making the class's material only for the students who said yes: the material comes from the
course's files, not from them.

**Disclosed.** A classmate is given what was made only when their reading is the same: the same files, the same
course name as they typed it, the same language; otherwise their own reading asks again. The benchmark's models
write the same answers every time: it measures who calls and who is given what, not the quality of real cards.
Its cost is a worst case under this project's assumption of two characters a token, not a measured bill.

## D264. Quiz and Mix (2026-12-16)

The owner: "yes, quizzes made automatically, and the user can choose which to train on or to mix the kinds of games;
great for definitions, but of course it does not replace real study sessions".

**Chosen.** Two more games from the cards (made once a class from the files, D248, D260, D263), so a round costs no
call:
- Quiz: ten questions of a course, each with four answers to choose from, its own and three of other cards;
- Mix: quiz questions and true-or-false statements in one round, about half each.
A course plays once it has four short cards. Each answer is a button that knows whether it is right; a wrong pick
shows the right one. The best round per course and per game is kept, the most right then the fastest. The choice is
one tap: Today's row is Mix, Quiz and All games; Flashcards has "Play a mix" and Games; the games' page has all four.
Each game's page says it is good for definitions and facts and does not replace a study session.

**Rejected.** Questions written by a model for the quiz (a call a round, and its wrong answers would need a check);
other cards' answers are real answers of the course, close enough to be a choice. Points or a change to a card's
schedule, for the reason D257 gives.

**Disclosed.** A wrong answer is another card's, so two cards that say the same thing can make two right answers;
the game takes the card's own as the only one. Checked in Chromium at 393 px and 1280 px.

## D265. You in small groups (2026-12-16)

The owner, of the You page: "too blocky, divide them".

**Chosen.** Six groups of two to four links instead of three long lists: Your progress (Progress, Your map, Rewards),
Revise and play (Flashcards, the Games, Focus and diary), Organise (To-do, Moodle), Learning to learn (How it works,
Study methods, Study tips), Behind the app (the science, the code), Your plan (Settings, Connections, the calendar
feed, feedback). On a laptop the groups stand two side by side. The Games are linked here too (D262).

**Rejected.** Tiles in a grid (each link's line of explanation would be cut), or fewer links (each leads somewhere
the sidebar or Today does not).

**Disclosed.** Checked in Chromium at 393 px and 1280 px.

## D266. The terms and the privacy page brought up to date (2026-12-16)

The owner: "repetita.eu/terms … need to update this".

**Chosen.** The terms, still a draft of 13 October, now say: an account with an e-mail and a password (D94) beside the
secret address; Moodle read with the student's key, also on its own once a day (D259), the files belonging to their
authors and the university, read only for the student and classmates with the same files, never published; what AI
makes from a course's files (its plan, the week's summary, flashcards) made once for the class and given without
names to classmates with the same files, AI on or off (D260, D263), to be checked against the course's materials;
the games a way to revise, not to replace studying. The privacy page says the same of what is sent and kept: the
files' text sent on the server's own look too, what is made from files alone kept and given without a name, what was
made for a classmate given to a student whose AI is off with nothing of theirs sent. Both are dated 16 December 2026,
in the four languages.

**Rejected.** Waiting for a lawyer's reading before saying what the app now does: the pages must say what it does
today; they stay marked as a draft not yet read by a lawyer.

**Disclosed.** Not read by a lawyer. The translations are the assistant's, not a translator's.

## D267. An achievement, announced (2026-12-16)

The owner: "I would love to have animations for achievements when a student gets them, like Duolingo, with sound
effects, animation sparks and motion and haptic feedback: a rotating emblem with the achievement, then boom, it lands
on the screen and says well done, or achievement reached, something motivating".

**Chosen.** A badge earned since the last look (a tier of a family, or a rare one, D189) is announced once, on the next
page of Today, Progress or the cards' review: the screen dims, its emblem waits, dark and floating, under "New
achievement!" and "Tap to reveal". The tap spins it three times, it lands with a bounce, a ring and turning rays, a
burst of confetti, a short fanfare made in the browser (a rising sweep, a low thump, four notes up) and a buzz; then
"Achievement unlocked!", its name and tier, what it was for, "Well done!" and Keep going. Several earned together are
one moment, the latest and highest, the others counted ("and 2 more, on Progress"). On a plan's first look, badges
earned more than two days before are taken as known, so nobody is greeted by a flood. Spark's tour waits for the next
page.

**Rejected.** Playing the sound and the buzz as the page opens: no phone lets a page do either without a tap, so the
tap to reveal is the moment's first beat, as a chest opened in a game. A recording for the sound (a file to fetch and
license; the browser makes these notes). Announcing on every page (working out the badges costs about 20 ms; three
pages are where a badge is earned or looked at).

**Disclosed.** The buzz is Android's vibration; on an iPhone, Safari has no vibration, and a switch toggled by the
tap, which Safari 18 makes felt, is tried instead, not seen on an iPhone here. Without the page's script, nothing is
announced. With reduced motion the emblem does not spin and no confetti falls; the sound plays. Checked in Chromium at
393 px.

## D268. Pointing at something is the owner's alone (2026-12-16)

The owner: "I really hope I am the only one who can point at something and report it".

**Chosen.** Point at something (D244) is shown only on the devices the owner marks, from the review page (Point from
this device; Stop on this device). The mark is a cookie holding a digest of the review key: worthless without the key,
void when the key changes. A message's target sent from an unmarked device is dropped. Students keep Send feedback,
at the foot of every page.

**Rejected.** D244's choice, pointing for every student. Marking the owner's plan instead of the device: a plan's
address is shared with nothing that proves who holds it, while the review key already is the owner's.

**Disclosed.** A device's mark lasts a year, or until the owner stops it there; another browser on the same computer
needs its own.

## D269. People one tap away, a way back, and a profile's achievements (2026-12-16)

The owner: "put the follow button and the profile button next to users: you can explore their profiles with their
achievements, logs, photos and notes"; "need a back button, like an arrow"; of Flashcards on a laptop, "why is it all
empty here?".

**Chosen.**
- Each person in the lists to discover (your university's, a search's) has Profile and Follow; one followed or asked
  says Following.
- The way back on every page is a chip with an arrow; a profile has one too, back to the page it was opened from (a
  page of the same plan), else People.
- A profile shows its owner's earned badges, small crests with their names, to them and to the people they accepted
  as followers; nobody else sees them, and the privacy page says so. Sessions, explanations, notes and photos were
  there already, each as its owner shared it.
- Flashcards on a laptop has the games (Mix, Quiz, Match, True or false) under the decks, where the column was empty.
- Under a comment's field, a row of ten emoji, one tap each, put where the cursor is (the owner: "I cannot comment
  with an emoji!": a laptop has no emoji key at hand).

**Rejected.** Badges for everyone who opens a profile: the owner keeps privacy first, and a follower is someone the
student chose.

**Disclosed.** Checked in Chromium at 393 px and 1280 px.

## D270. What a class is given from its files, written by the strongest model (2026-12-17)

The owner: "se dici che possiamo creare le flashcard etc solo una volta per tutta la classe possiamo usare opus5.5
perché i costi sarebbero contenuti comunque dal fatto che ne creiamo una volta sola?"

**Chosen.** What is made once for a class from a week's files on Moodle (D260, D263), the week's summary and its
cards with their check, is written by `ai.CLASS_MODEL` (Opus 5.5), or by the model `CPS_AI_CLASS_MODEL` names. A
card written for one student from their own notes keeps Sonnet (D248). `python benchmarks/class_pipeline.py` prints,
under its worst case (two characters a token, every answer at its cap): since D289's twelve questions a week, at most
1.118 $ for a class's two course-weeks, 0.559 $ a course-week whatever the class's size, against 0.282 $ with Sonnet;
a month of a class of 6 courses at most 14.53 $, against 7.33 $.

**Rejected.** Opus for every student's own cards: paid once a student, not once a class.

**Disclosed.** The month's AI cap (`CPS_AI_MONTHLY_CAP_USD`, 10 $ by default) gives half to what is made on its own;
a class of 6 courses can need more in its worst case, and what the cap stopped is made the next month. The owner
raises the cap on the server. Tried with stand-in models only.

## D271. A week's quiz and curiosities, from its files (2026-12-17)

The owner: "possiamo generare anche quiz e curiosita' sui materiali?"

**Chosen.** The week's summary (D260) asks the model, in the same call, for up to six questions of four answers
each, the right one's index and why it is right, and up to three curiosities, each from the files. A question is
kept only whole: four different answers and an index from 0 to 3. The course's page shows "Did you know?" under the
summary and leads to the week's quiz; Quiz (D264) plays a course's questions from its files first, the latest week's
first, each saying where it came from and, once answered, why; four of them make a round on their own, shorter than
ten. The answers are shuffled when shown: a model tends to write the right one in the same place.

**Rejected.** A call of its own for the quiz: the files are sent once already. Points for these rounds: Quiz has none.

**Disclosed.** Only weeks summarised from now on have a quiz and curiosities; written by a model from the files,
not checked by a teacher, as the summary says.

## D272. Show off and the day's recap, one feature (2026-12-17)

The owner, of a session's end: "why so small the day's recap and showoff, and why 2 different features??"

**Chosen.** The day's recap (D252) is Show off's first part, "Your day", above the last session and the other cards;
its old address leads there, its choices kept. A session's end has one button as wide as the page, "Show off your
day"; the end of a review leads there too. A choice of ground, lettering or scene keeps the others.

**Rejected.** Two pages linked to each other: two places for one wish, to share what one did.

**Disclosed.** Checked in Chromium at 393 px and 1280 px.

## D273. A focus step put right, not ticked (2026-12-17)

The owner: "i mistyped something and id like to change it but instead i get it done by clicking on it".

**Chosen.** A step of the focus session is a box that ticks and its words as a field: a change is kept as it is
made, Enter saves it without the script. Emptied, the step stays as it was. A week's title on the focus page breaks
anywhere, and a file's underscores read as spaces.

**Rejected.** Emptied to remove the step: the steps after it would move while the page still holds their places.

## D274. A course's page with one list of weeks (2026-12-17)

The owner, of a course's page: "it's very crammed and confusing".

**Chosen.** The study plan from Moodle (D208) was a list of weeks of its own above Week by week. Now each week's part
(topics with their key points, what to know first, how to study it) opens in its row of Week by week, under the
heading Study plan when there is one. The weeks taught and reviewed are the list's first line, not a card. The order
is the weeks, the classmates, then Moodle, whose four pages are one row of chips and which says where the plan came
from.

**Rejected.** Both lists, folded: two places for one week.

**Disclosed.** Checked in Chromium at 393 px and 1280 px.

## D275. Busy time kept busy (2026-12-17)

The owner, the day of an interview: "I want to remove the sessions from that time"; their yes to the proposal.

**Chosen.**
- A class skipped stays busy (an interview, a doctor), shown as skipped; "Use its time to study" gives its time to
  the plan. A skip saved before keeps its time free, as it was chosen.
- On Today, under the next session: "Busy now?" 1 h, 2 h, the rest of the day, or until a time, in one tap. It is a
  one-off block like one drawn on the calendar, from now to five minutes, and the plan is made again around it.

**Rejected.** A skipped class free by default, as before: the owner's case was a class skipped for something else.

## D276. A class's deck (2026-12-17)

The owner: "a deck per class with the possibility for a user to add cards to the deck if others allow too"; their
yes to the proposal.

**Chosen.** On a course's cards, a student shares their own cards with its class: the students linked to the same
course's page on Moodle. A classmate gets copies once they switch "Cards from classmates" on, each card once, as a
card of their own, scheduled for them. Who shared a card is never shown. A card three classmates say is wrong is no
longer given, and it leaves the deck of whoever said so. Taken out, the cards are no longer given and the copies
stay. A student's shared cards go with their plan and come in its copy.

**Rejected.** A class by course name: two universities' "Analysis 3" are not one class. Cards given without being
asked for: the owner's "if others allow".

**Disclosed.** Without the course linked to Moodle, no deck. A card's later changes reach the class when it is
shared again.

## D277. A test moved to when it really is (2026-12-17)

The owner, of a partial exam on the calendar: "i cant move the quiz to when it actually is".

**Chosen.** A test's sheet on the calendar asks "Is it at another time?" with its day and hours, filled in. A test
the student added (D194) takes them. A class of the timetable marked as a test (D61) becomes an ordinary class again
and the test, of the same kind and with the class's course, goes to the new time. The plan is made again at once.

**Rejected.** Dragging a test: a test's time is told by the teacher, typed once, not tried by hand.

## D278. Today's Community as a feed, as on Strava (2026-12-17)

The owner, of the pitch: "the community section in Today should become a feed of what people did, like Strava".

**Chosen.**
- A session ends and, as a run on Strava, it is an activity in the student's followers' feed: the course, the
  time, how focused, the steps of its aim, the streak when shown. Asked once on the session's end ("Show each
  session to your followers, as on Strava?" Yes, my followers / Only me), changed on the profile. Until asked,
  nothing is shown to anyone. Effort and progress are not guessed: they appear once the diary says them, and the
  diary's save completes the same activity, its reactions and comments kept.
- Today's Community is the feed: who studies now in one row with Join, then the four latest activities as
  Community draws them (reactions, comments, a first photo); while the people followed have shown fewer, what
  everyone at the student's university shared, marked so, and up to three people to follow.

**Rejected.** Shown to followers without asking: the owner keeps privacy first, and Strava asks too. Everyone by
default: a session says when and how long one studied.

**Disclosed.** Badges, ranks and the day's cards as activities of their own are not in this round. Checked in
Chromium at 393 px and 1280 px.

## D279. Lighter pages, measured (2026-12-17)

The owner approved round C of the cleanup: make the app faster, measured before and after.

**Measured.** On this machine the server answers the main pages in a few to about a hundred milliseconds,
so what a phone waits for is what it downloads and draws. `python benchmarks/page_weight.py` measured a first
visit to Today at 934 KB, 279 KB with gzip, half of it the stylesheet (600 KB, 133 KB).

**Chosen.**
- The stylesheet is sent without its comments and spare spaces (`web/assets.py`), made once when the app starts;
  the file in the repository stays as written, every rule saying its decision. A test checks that what is sent
  has the same characters in the same order, white space aside.
- The calendar's script is fetched only where there is a calendar, not on Today.
- A feed's posts, Today's widgets after the first two and a course's weeks are laid out and drawn only once
  scrolled near (`content-visibility`), the browser keeping their last size meanwhile.

After: a first visit to Today is 741 KB, 217 KB with gzip (`benchmarks/page_weight.py`), the stylesheet 91 KB.

**Rejected.**
- Fetching the next page as a link is touched: the pages are personal and never kept by the browser, and
  Safari (the owner's iPhone) has no speculation rules.
- The icons as one file of symbols: tried, it saved 1.4 KB of a compressed Today, which compression mostly did
  already.
- Removing the stylesheet's dead rules by a script: it found 235 rules (15 KB) no source seemed to write, but
  some were written by templates in parts (a quarter's class `q{{ i }}z{{ z }}`, the avatar maker's ids) or
  by a vendored script; a wrong removal would break a page for 3 % of the bytes.

**Disclosed.** Time to first paint on a phone four times slower than this machine was measured, but varied by
a third between runs of the same build; no time is claimed here.

## D280. A tidier app: fewer places, one explanation a screen (2026-12-17)

The owner approved round B of the cleanup, as proposed: "Today più corta", progress in one place, the games in
one place, Focus shorter, and at most one explaining sentence on each screen.

**Chosen.**
- Today's next session keeps what to do and its button. How far off the exam is and the memory model's estimate
  (D128) moved into its fold, "How, and why now", with the how and the why. Today starts with four widgets: the
  next step, the feed, the day and the tasks. Exams and On your mind are a switch away on Edit Today, and a
  student who already chose keeps their choice.
- Progress, Your map, Rewards and Show off are one Progress with four tabs: Overview, Map, Rewards, Show off
  (`_progress_nav.html`). Each tab keeps its own address, so links, a refresh and the back button still land on
  it, and it works without scripts. On the map, where the menus are hidden, the tabs sit under its title and are
  the way out. The sidebar and You have one row, Progress, lit on any of the four.
- The games live in Flashcards, under the decks, two by two on a phone. Today's row (Mix, Quiz, All games) stays
  their way in from Today. The sidebar's and You's own Games rows are gone, and You is five groups.
- On Focus, the clock, the steps and Study together stay open. Ask your own AI and the week's garden are folds
  under them.
- One explanation a screen: every page's tip (D135) is now the one-row form Focus had (D169), its research a tap
  away. Flashcards says one line and folds how the cards come back, including whose memory the intervals follow.
  Show off and Rewards keep one line under the tabs. Focus says once, under Finish, that the clock goes on away
  from the page.

**Rejected.**
- One Progress page that draws all four tabs and switches with a script: every visit would pay for the galaxy
  and the share cards, and a tab would have no address of its own.
- Removing the stakes from Today altogether: they are the reason to start now (D128); folded, they cost nothing.
- Hiding the tips: a student can already turn them off (D63); the one-row form keeps them without a second
  explanation on the page.

**Checked.** Before and after screenshots in Chromium of Today, Progress and its tabs, Flashcards, Games, Focus
(idle and running), You and Community, at 393 px and 1280 px, from `cps demo`. No page scrolls sideways.

## D281. A session of today moves even once its time has come (2026-12-17)

The owner, with the calendar's sheet of a self-test planned at 19:00 and opened at 19:44: "i can't move the
planned study session to when i prefer in the day?". A session that had started could only be reported, so a
student who had not studied at its time could not put it later that evening.

**Chosen.** A session of today that has started, or even ended, and whose outcome the student has not given
moves like one to come, by its sheet's "Move it" or by dragging it on the calendar. It did not happen at its
time, so it leaves the plan's past: the plan does not count it as done there, and the memory model does not
take it as studied then. It is studied at the new time, which stays where it was put, as any moved session.

**Rejected.**
- Moving a session already reported: what the student said of it is kept, so it stays.
- Moving a session of an earlier day: it is reported instead; a skip plans it again, and a day long gone has
  nothing to move into.

## D282. Badges and the day's flashcards in the feed (2026-12-17)

The owner approved the next step of the feed (D278): "Sì, badge nel feed". What a student earns is an activity
too, as on Strava, so the feed shows more than sessions ended.

**Chosen.**
- Under the same choice as sessions (D278: followers, once asked), a badge earned is a post for the student's
  followers when it is announced (D267). It is posted once, and a badge already known on a plan's first look is
  not. At most three are posted at once, the latest. A post keeps only the badge's key. Its name, how it is
  earned, its metal and tier are drawn from the key in each reader's language, so a follower reading in Italian
  reads it in Italian. Followers give it Kudos and comments.
- The day's flashcards (D249) go on their own, made once ten are answered or none is left to review, then
  renewed with the day's counts at each answer. One the student deleted is not made again that day.
- The question at a session's end, the profile's switch and the privacy page say that badges and the day's
  flashcards go too.

**Rejected.**
- A switch of its own for each kind: one more choice where the owner's first pillar asks for fewer (D165). Badges
  and counts of cards say less than a session does, which the student already shares.
- Posting the day's cards at the first answer: followers would see "1 card reviewed" grow through the day.
- Storing a badge's name in the post: a reader in another language would read the poster's.

**Disclosed.** Students who said yes before D282 said it for sessions; from now on their badges and day's cards
go to the same followers. The pilot is small, and the owner was told; the profile's switch turns all three off.

## D283. A smoother avatar, and a surprise to start from (2026-12-17)

The owner: "can we make the avatar making better? fix the svgs for example as they look very polygonal".

**Found.** Measured where one curve of a path meets the next: the hairlines met at angles (the short cut's at
35 and 43 degrees, the long cut's parting at 67, the bob's fringe at 55, the curtains' parting at 127), long
hair and the bob ended in square corners, the locs were bars, the braids slivers, and the shirt's collar, the
jacket's lapels, the bandana's knot and the neck were straight-sided.

**Chosen.**
- Every such outline is redrawn as one run of curves whose tangents meet in line. A point is kept where a style
  has one: at the temple, a curl's bump, a wolf cut's wisps, a V neck, a collar's tip. Long hair and the bob end in
  rounded curls. The locs are bent strands with round ends. The braids are plaited, link under link.
  `tests/test_avatar.py` measures the angles of eight hair styles and the beard, so a corner cannot come back
  unseen.
- The maker's preview, which follows the page as it scrolls, now has Save beside it, and "Surprise me": a whole
  avatar at random, shown to keep with Save or to change. It is never saved on its own, never wears an accessory
  still locked (D206), and keeps the student's flag. A part that can be none is none half the time.

**Rejected.**
- A new drawing style or a library of avatars: the owner asked for the same faces, less polygonal, and the
  student's saved choices must keep drawing the same person.
- Saving each tap as it is made (D165): a student trying parts would spend the edits a plan may make in an hour.
  Save beside the preview keeps one tap away instead.
- A floating Save at the page's bottom: the owner found such buttons covered fields on a phone (D141).

## D284. The owner's metrics on one page (2026-12-17)

The owner approved the first step of the review of what would make the app scale: "pagina metriche". The
pilot's measures were in `cps metrics`, run on the server; nothing showed them where the owner reads.

**Chosen.** A review page, `/admin/<key>/metrics`, the owner's alone. It shows:
- students, active this week and this month, and how many studied three planned sessions in a week (the
  north star proposed in the review);
- whether they come back on day 1, 7 and 30, and week by week of joining;
- how far new students get: made a plan, added courses, finished setting up, studied, chose a handle,
  share their sessions;
- the classes (a course's page on Moodle, as the class deck's, D276) with their students;
- the invitations (D285);
- AI this month by feature, per active student, against the cap;
- what the class's material saved: each copy given again without a call, at the average cost of making one
  (D248, D260, D263).
`engagement`'s measures are reused, not computed again in another way.

**Rejected.** A chart library for the page: a pilot's counts read better as numbers, and nothing new is
loaded. Keeping the measures in the terminal only: the owner does not run commands on the server.
Rates with tests: with a pilot, these are counts to read and ask about (D15).

## D285. A class invited on WhatsApp, and counted (2026-12-17)

The owner approved the second step: "class invite". A class's link existed (D104), made by hand at the
bottom of Courses, and nothing said whether classes came through it.

**Chosen.**
- "Invite your class on WhatsApp", one tap where a class is met: on Today's community while the feed is
  thin, and in the first run's class step for a student who came without a link. It makes the class link
  if the plan has none and opens WhatsApp with it. The line under it says what the link shows, as making it
  is the yes to that (D104).
- The link's page carries a preview for chat apps: the class's courses and its university.
- Measured: an opening by a person counts for the link's maker, a chat app fetching the preview does not;
  a plan started from the link keeps it (`joined_class`) after the first run. The metrics page (D284) shows
  links, openings, new students from a link and how many per link.

**Rejected.** A link per course: the class link already brings every course with topics, and one more link
to choose is one more step. Showing who invited whom: the measures count, they do not name (D15). Offering
the invitation on a full feed too: Today stays short (D280).

**The class's material, for the pitch.** `benchmarks/class_pipeline.py` and `tests/test_class_pipeline.py`
show what the owner asked to be assured of: with one student of a class of 30 saying yes to AI, every
classmate has each course's plan, the week's summary, cards and quizzes the same day; the models are called
8 times for two courses, however many students, and the same 8 when all 30 said yes.


## D286. What's new, told once (2026-12-17)

The owner: "notifiche dell'app aggiornamenti inviati agli utenti che mostra le nuove features". Nothing in
the app said what had changed; a student found a new part only by chance.

**Chosen.**
- `news.py` holds the changes worth telling, as the owner writes them: a number, the day it goes live, a
  title, one sentence and the page it opens. Five to start, from the week's changes a student can use.
- On Today the newest entry not told yet is the day's one message (D97), after the weekly and holiday
  questions and before the questions that make the plan fit, with "And n more" leading to What's new. "Got
  it" or its button tells them all.
- What's new lists every entry, newest first, the ones not told yet marked "New to you"; opening it tells
  them all. Its link is at the foot of You, beside Privacy and Terms, so You keeps its rows.
- A phone with reminders on gets one notification for the newest entry, in the two days after its day,
  never between bed and getting up (D129), never twice. On by default for those phones, since the student
  allowed the app's notifications; one tap in Settings, under Reminders, turns it off.
- A student who joined after an entry's day is not told about it: to them it is how the app is. An entry
  dated later is not told before its day.

**Rejected.** Every change told (the CHANGELOG is for that); entries written by a model from the CHANGELOG
(an entry says only what the owner chose to say); an e-mail per change (most students gave none, D94, and
it is the kind of mail people unsubscribe from); off by default for the notification (nobody would turn it
on, and the student already said yes to notifications); a notification for every entry (one, the newest).

**To add one.** Append an `Entry` with the next number and its day, put its words in the three catalogues
(tests/test_i18n.py asks), and merge on that day or the day before: the notification goes only in the two
days after it.


## D287. Who reacted, as on Strava (2026-12-17)

The owner: "I want to see who likes a post and interacts with it, as on Strava". A post said how many reacted,
not who.

**Chosen.** Under a post, the faces of the three who reacted last and the newest's handle ("@cleo and 2 others
reacted"), a tap to the post's page; there, everyone who reacted, the newest first, each with their reaction
(a session's four, or the one mark notes, methods, explanations and questions take), their university and a
link to their profile; the comments stay under it. Someone the reader blocked, or who blocked them, is in
neither list, as in the comments. The author sees the list too: it is theirs.

**Rejected.** A separate page of reactions (the post's page is one tap and holds the comments already); the
count alone on the post, as before (the owner asked for the people).

## D288. Every accent as readable as amber on the evening sky (2026-12-17)

The owner, with a screenshot of amber over the dark blue: "I find this contrast perfect, and I want every
theme, light and dark, and every colour chosen to keep it, because it makes everything easier to read and to
find". Amber's text on the cards was 11:1 and its button's label 9.7:1; blue on a dark theme was 3:1 against
the card, with white letters 5.1:1, and the light themes' accents were 5 to 6:1.

**Chosen.** Floors, held by tests/test_palette.py for every theme's own accent and every accent on every
theme of its mode: accent text 7:1 on every page and card (WCAG's AAA), a button's label 7:1 on its colour,
accent text 6:1 on its tint, and in the dark a button 5:1 against its card. In the dark each accent is a
bright tone under near-black letters, as amber is (blue moved from a deep blue under white to a bright one);
in the light each is a deeper tone under white letters, and amber there is a deep gold: yellow on white
cannot be read. The sky's own accent, which follows the hour, holds the same floors (`web/sky.py`).

**Rejected.** Bright fills under dark letters in the light themes too: the accent also draws lines, rings
and icons on the white page, where a bright yellow, teal or green falls to 2:1 and vanishes. Tinting the page
to the opposite of each accent (yellow on blue): luminance is what reading needs, and the theme stays the
student's choice.


## D289. Twelve questions a week, made once (2026-12-18)

The owner, after Quiz and Mix ran out: rather than a "make more" a student taps, which would cost more, make
more versions from the start. AUDIT 201 already gave every question in turn; a week still had at most six.

**Chosen.** The call that reads a week's files for the class's summary (D260, D270) writes up to twelve questions,
not six, each on a point of its own, no two asking the same thing, each answer reading on its own (so Mix can play
it as true or false). The answer's cap goes from 5000 tokens to 7000. `benchmarks/class_pipeline.py`'s worst case
(every answer at its cap): 0.559 $ a course-week for the whole class by Opus 5.5, from 0.519 $; 14.53 $ a month for
a class of 6 courses, from 13.48 $; with Sonnet 0.282 $ and 7.33 $. Weeks already made keep their six.

**Rejected.** Rewording the questions later with a cheaper model: without the files it cannot check that a
reworded question keeps its right answer, and a wrong one teaches something false; the files' reading, the costly
part, is paid once already. Making the weeks already done again: a whole call each, for six questions.


## D292. A quiz of one week, and what was missed again first (2026-12-18)

The owner: from Quiz, "choose to train on everything or the subtopics only"; "what you missed, to be re-explained";
and every useful thing made "for all, once" per update of the material, to keep costs down.

**Chosen.** Under the course chips, "Everything" and each week of the course with enough questions (QUIZ_LEAST,
four) to make a round; a week is offered only when it narrows the round (one week holding everything offers
nothing). A week's round takes its questions and cards; the wrong answers of a card's question still come from the
whole course's cards, so a small week has four answers to choose from. At the end of a round, "What you missed":
each question got wrong, with the right answer and the model's reason why, already in the page. The missed
questions come first in the next round, ahead of those never given (`games_missed` forgets when they were last
given). After a wrong answer the game waits for Next (AUDIT 203).

**Rejected.** Explaining a missed question again with a model, per student: it costs a call each time, and the
week's files have already given the reason, made once for the class (D270, D289). Weeks named by their topics:
a week's summary keeps no title; the week's number and its Monday is what the course page shows too. Topics of
the student's own cards (D239) as a second filter: two rows of chips over a quiz on a phone is too much; the week
covers the class material, which is most of the questions.

## D293. The class's material in the files' language, made once for every language (2026-12-18)

The owner, on Deep Learning's quiz written in Italian: "the program is in English, so content must be in English
regardless of the language setting of the user. At most it can be translated, but it should not cost more to
create language-personalised cards."

**Chosen.** What the class's files give (a week's summary, quiz and curiosities, the cards from the files, the
course's plan) is asked "in English unless the files are in another language, then in theirs", whatever the
language of the student whose reading makes it; no word of that student's language goes into the input either
(the week is its date). The instructions are then the same for every student, so what one reading made is given
to every classmate, in any language: `benchmarks/class_pipeline.py`'s class now speaks four languages and still
costs its eight calls. A student's own notes keep their own language, and the app's words around the material
(buttons, "From the week's files") stay in the student's.

**Rejected.** A copy per language: a call per language for the same files, and a class where each student reads
a different text. Translating on the fly when the language changes: a call per student and per language for a
text everyone can read in the course's own language; kept for later if students ask. Weeks already made in another
language are not made again: their files' next change makes them again, in the files' language.

## D294. The calendar on a phone, as Google and Apple Calendar work (2026-12-23)

The owner: the calendar is "very sensitive on the phone, not intuitive, very small on screen; literally copy
Google Calendar or Apple Calendar's mechanisms" (the principle of familiarity), "integrated with the background".

**Chosen.** On a phone (up to 900 px wide):
- The bar is one row: the month, the days shown, Today, and a button behind which the courses' switches wait.
  The arrows go: a swipe turns the days, as in both apps. The grid gains 74 px of a 664 px screen (from 348 px to
  422 px on an iPhone 13's), and the bar, the day names and the grid share one surface, light or dark.
- A swipe across turns one page of the days shown (three in 3 Days), and one swipe never runs past more than one
  page (`scroll-snap-stop: always`). On a laptop the strip still rests on any day (D68).
- A tap on empty time leaves a placeholder of an hour, as Google Calendar does; a tap on the placeholder opens the
  form, a tap elsewhere moves it. A tap within a quarter of a second of a scroll only stopped the scroll and adds
  nothing. Before, one tap opened the form, also the tap that stopped a scroll.
- A finger held still on a session the student may move lifts it, as a busy time already was (AUDIT 175); it is
  dropped where the finger lifts. Before, a session moved by touch only through its form.
- Two fingers pinch the hours taller or shorter (ctrl and the wheel on a laptop), from 0.6 to 2.4 times, the hour
  between the fingers kept in place; the size is kept on the device.
- The line of now passes under the day names, not over them.

Checked in Chromium with touch events at an iPhone 13's size (tap, second tap, hold and drag, swipe, pinch), not on
an iPhone: Safari may treat the second finger of a pinch differently (docs/LIMITS.md).

**Rejected.** Long-press to create, as Apple Calendar does: Google's tap and tap again is found faster, and a long
press already lifts what is under the finger. Turning a day at a time on a phone: a slight sideways drift while
scrolling moved the days, part of what the owner found "too sensitive". Arrows kept beside the swipe: a row of
buttons that both apps do without.

## D295. Spark tells you more: notifications for what happens (2026-12-23)

The owner: send notifications for coming back to study, a friend's activity (to send them kudos),
encouragement, someone new from the university, a follow request or acceptance, new content to revise,
league results: "anything that can be notified, we notify".

**Chosen.** Besides a session's reminder, a to-do line's hour and what is new (D286), a phone with
reminders on is told, in the student's language:
- **replies**: reactions and comments others left on the student's posts, several as one ("@cyril and 1
  more reacted to your post"); a comment with its first 120 characters. At most one an hour.
- **follows**: a request to follow the student, and a request of theirs accepted. An accepted follow is
  now dated when it was accepted, so the one who asked can be told.
- **streak**: from 8 pm, on a day with sessions planned and none done, a streak of a day or more
  ("Your 4-day streak ends tonight"); once a day.
- **league**: on Monday from 9 am, last week's place and the league it led to, as Today says it (D189).
- **material**: a week's summary, quiz and cards from a course's files, made in the last day.
- **friends**: the newest post of someone followed saying they studied (a session, the day's cards, a
  badge), with "Send a reaction"; at most one every three hours.
- **university**: who joined at the student's university in the last day, as one; once a day.
- **comeback**: in the late afternoon, after two days without opening the plan; once every three days.

In that order when several are due. At most four a day in all (`NUDGES_A_DAY`), never between going to
bed and getting up, nothing from or about someone blocked either way, and each kind can be turned off in
Settings, Phone, in one tap. They read what the store already holds (posts, reactions, comments, follows,
profiles, the class's weeks, visits), at the minute's look that sends reminders; what was told is claimed
in `push_sent`, kept three days, and every window is shorter, so nothing is told twice. No new table.

**Rejected.** A queue written when each thing happens: one more table to export and forget, and a hook
in every place a post, a reaction or a follow is made; the minute's look finds the same things. Telling
every reaction as it comes: a busy post would ring all evening. A notification for each newcomer, each
friend's session: the cap would be spent on the least useful.

## D296. Spark celebrates the end of a focus session (2026-12-23)

The owner: Spark "like the Duolingo owl", with an animation at the end of focus, haptic feedback and a
dopaminergic achievement tune.

**Chosen.** The tap on Finish shows Spark cheering (its "cheer" pose, D66) jumping in over a burst of
twelve sparks, "Session done!" and the time focused, with a short tune and a buzz; after 2.6 seconds, or
a tap, the form goes on to the log as before (1.2 seconds, without motion, under reduced motion). The
tune is the app's own: an E major arpeggio climbing to a bell, three high sparkles over it, made by the
browser (`jingle.js`), never a recording; it can play because it starts from the tap, which browsers
require. The buzz is `navigator.vibrate`. Without the page's script, Finish just goes.

**Rejected.** Duolingo's owl, its sounds or its screens: Spark is the app's own mascot, and the moment is
drawn for it. The celebration on the log page after the form: a page reached by a redirect has no tap,
so browsers would keep it silent. A switch for the tune: the phone's silent switch silences it where the
phone silences web pages (an iPhone does); asked for, it is one line.

## D297. The path to the exam (2026-12-23)

The owner: show students, simply, that the plan works: "if you study this today, then this next time, then
review this, you arrive at the exam knowing things". Trust in the planning engine is what sets the app apart
"else everyone can just create an agent to process their materials". A placebo would do, they said; it is not
needed, because the numbers exist.

**Chosen.** At the top of a course's page, "Your path to the exam":
- one sentence with the two numbers that matter: following the plan, the course's recall on exam day; stopping
  today, what it keeps. They are Progress's forecast (`service.forecast`), the same two numbers;
- a step line from the second to the first, rising at each of the course's sessions between now and the exam:
  after each, the recall on exam day if the student stopped there. FSRS's exact transitions over the sessions
  as reported, then as planned (a planned self-test counted as recalled, as the planner counts it): the model's
  estimates, never the search's optimistic bounds (invariant 1). The line starts from a floor a little under
  "stopping today", so its rise shows; both ends carry their numbers in words;
- the next four sessions, each with its day, kind and topic, the exam's recall after it, and for a self-test the
  recall it would find as it starts; the rest counted;
- once ten self-tests are answered, how right the forecasts were for this student: the recall predicted as
  each self-test began, on average, beside the share they recalled. On the demo plan it says 80 % and 70 %:
  the model has been optimistic for that student, and the page says so;
- a line saying these are the memory model's estimates, which move with every answer, and a link to how it works.

No call to a model: it costs nothing per student.

**Rejected.** A placebo, or numbers rounded up to encourage: the app's rule is that no number is made up
(invariant 12), and the real ones already show the plan working. A chart from 0 to 100 %: the line sat in the
top third with its rise flattened. A curve of recall day by day: it would show forgetting between sessions,
true but not the question the student asks, which is "where do I end up".

## D298. The session's page, pleasant to open and saying why now (2026-12-23)

The owner: "a more visibly pleasurable interface when opening the session page", and trust in the planning
engine. The page was a heading ("How did it go?", even before the session), a grey-edged card and a block of
sentences.

**Chosen.** The session in its course's colour, with Spark (waving before, thinking once begun, cheering once
answered), its kind, day, time and length, and one button: Start focus. Then, for a self-test, "Why now" drawn
as the model sees it: a gauge of the recall it gives the topic now, and the topic's forgetting from now to exam
day, with this session (solid, in the course's colour) and without it (dashed), on an axis from 0 to 100 %,
ending at the same two numbers as the sentence kept under it; then the engine's reason and the stakes in words,
and a link to how the forecast works. Then "What to do": the session's instructions as numbered steps (its
sentences, and the parts joined by semicolons), its cards and topics as buttons. Once the session has begun,
"How did it go?" comes first, with larger buttons. The cards rise in one after another (none under reduced
motion). Today's card is as it was.

**Rejected.** A chart starting above 0 % here: the two curves are compared with each other and with the gauge,
and the true scale is what makes "65 % against 85 %" readable. Hiding the sentences behind the drawings: they
are what a screen reader reads, and what the tests pin.

## D299. A drawing for each study method (2026-12-23)

The owner asked for illustrations on the study methods page (D225).

**Chosen.** Each of the five methods has its own drawing, made for the app in the notebook's hand (D228): ink
lines over the theme's soft fills and the course colours, a spark here and there. From memory: a closed
book, a question in a thought, a page being written. Theory, practice, reflection: an open book, an arrow,
a sheet of ticks. Try first: a pencil's dashed attempt rising to a light bulb. Mixing the exercises: three
cards A, B, C fanned under a shuffle. Explaining it simply: a speech bubble with a small diagram and a
listener who gets it. They sit on a tinted panel at the top of each method's card and, larger, of its page;
inline SVG with CSS classes only (nothing the style policy blocks), drawn in each theme's colours, light or
dark, and hidden from screen readers, since the name and the steps say it. A student's own method has none.

**Rejected.** Pictures from a stock library or a model: the app's look is its own, and a picture file per
method and theme weighs more than five small drawings. Photographs of students: nobody's face in the app's
own pages.

## D300. The Star look, after the blue of Paris's universities (2026-12-23)

The owner: a design like psl.eu's, blue gradients and its star and curve, since "this app starts as a project
from a PSL student to PSL students".

**Chosen.** Two new themes, Star (light) and Star night (dark), and "The Star look" in Appearance, which sets
both and their own royal blue in one tap. Star: a pale blue page, white cards, navy ink, a royal blue
(#1d3f9e) for buttons and links. Star night: a deep blue page, blue-grey cards, a bright blue (#7fa8ff) under
near-black labels. Both draw their header as a sky of blue gradients with scattered four-point stars and two
sweeping curves, an SVG made for the app (`static/themes/`), and keep Spark's solid cards and bars. Every text,
accent and button passes the palette's rules (tests/test_palette.py), Star's secondary text at 6.9:1 its lowest,
and every accent keeps 7:1 on both. Spark and Evening stay the start.

**Rejected.** PSL's logo, name or exact colours in the app: they are the university's marks, and the app is not
PSL's; using them would need PSL's permission (a question for the Pépite programme). A blue sky of the hour, as
Spark's: the stars are the motif, and a sky that changes with the hour would hide it half the day.

## D290. Spark in the feed (2026-12-23)

The owner: "Spark adesso ha un ruolo marginale ... rilascia post nel feed con consigli di studio e ogni tanto
chiede come va"; "i consigli di studio non devono rimanere reclusi nella loro pagina, ma devono entrare nel feed
dell'utente, se no non li va a cercare". The number was given when the batch was planned.

**Chosen.** Spark posts in Today's feed, among the people's posts and in its own look (its face, a teal edge):
every `SPARK_CHECKIN_EVERY` (4) days it asks "How is {course} going?" about the next exam's course first, then one
not asked lately, never on a plan's first two days; "Going well" leads to the course's path to the exam (D297),
"So-so" to a quiz of the course, "It's hard" to the classmates' room and the study methods; "Not now" puts it off
to the next round. The answer is kept in the plan (the last 20), seen by the student alone, and answered in place
where scripts run. With tips on, Spark also posts a tip a day with how strong its evidence is and its first
source, never one Today already shows, and this week's note while it is unread (which then leaves "More"). A
student without a handle sees them under the way into the community. The words are the app's, the tips the
tips page's: no model writes them.

**Rejected.** Spark's posts stored as posts: they would reach followers and need moderation. A model writing
Spark's words: a cost per student, and words it could not source. Spark on top of the feed: the people followed
are the feed; Spark comes before the first, third and fifth post.

## D301. A post's rewards opened, and the people followed invited into a group (2026-12-23)

The owner: "click on rewards and see what rewards they got, so users get motivated to achieve the same goals";
"we need to add the possibility to invite people already on the app into your study group".

**Chosen.** A session post's rewards open, in place, into what was earned: each reward of focus by its length,
the goal's marked, and the badges its author earned that day among the badge activities the reader may see
(D282), at most three; on a classmate's post, "Aim for the same: study like this" starts the same session
(D218). A group with room lists, under its invitation link's place, the people its member follows who are not in
it or invited, never across a block, each invited in one tap; they see the invitation and choose (D16).

**Rejected.** A page of its own for the rewards: three lines a tap away from the feed. Everyone at the student's
university as people to invite: strangers; the people followed are people the student chose.

## D302. Today's next step in the look's colour, with an icon of the student's (2026-12-23)

The owner, on the Star look: "why is the focus in a green shade though? can we customise the icon too and make
this less of a pugno nell'occhio?". The band took its course's colour and a red target (D171): Analysis 3's green
and the target's red beside the Star look's blue.

**Chosen.** The next step's band takes the look's accent, a lighter tint than before (12 % in place of 20 %), and
its icon the same colour; the course's colour stays on the dot before its name. In Appearance, "Today's next step"
lets the student take the course's colour again (D171's band, unchanged) and choose the icon among eight of
Lucide's (a target, the default, sparkles, a flame, a brain, an open book, a graduation cap, a light bulb, a
trophy), one tap each.

**Rejected.** Dropping the course's colour altogether: it tells the courses apart at a glance for whoever likes
it. Any icon: eight that read at 18 px and say "study" are enough, and each is one more file to ship.

## D291. Flashcards made on a phone: keys for mathematics, a photo per side (2026-12-23)

The owner asked (in Italian) that students be able to make flashcards, above all from a phone, with a keyboard that
writes mathematics as well as words, and perhaps photos on the cards. The number was given when the batch was
planned.

**Chosen.** Under each side of a card's form (new card, and a card changed), "Formula" opens a row of 29 keys that
write LaTeX where the cursor is (a fraction, a power, an index, a root, a sum, an integral, a limit, signs, Greek
letters, ℝ, a vector), inside `$…$`, opened for them when the cursor is outside one; the cursor lands where the next
thing goes, and a selected word goes inside (√ on "x" gives √x). The keys never take the focus, so the phone's
keyboard stays up. Once a side holds mathematics, a preview under it shows it typeset as the review will, drawn by
the server's own MathML (D199). Each side takes a photo, taken or chosen: shown as a small picture, sent redrawn as a
JPEG of at most 1600 px without its metadata, kept cleaned as a post's photos (D18), shown with its side in the
review, fetched only by the card's own student. A new photo replaces the old one and removes its file; taking it
off, deleting the card or the plan removes it too.

**Rejected.** A full keyboard of our own in place of the phone's: slower for words, and the phone's keyboard already
writes digits and letters; the keys add what it lacks. Typesetting in the page with a library (MathJax, KaTeX): a
download and a script for what the server already draws. Photos on pasted cards: a paste is text, one card at a time
takes a photo. Cards with a photo in the class's deck (D276) and in the games: a photo stays its student's, both show
words alone, and "What does this graph show?" asks nothing without its graph, so such a card is left out of both.

## D303. The calendar, second part: a session's length, a row for whole days, the day changed where it is drawn (2026-12-23)

The owner chose it from the list of what was left to improve: lengthening a session by its edge, an all-day row,
the routine editable from the calendar.

**Chosen.** *Length.* A session's lower edge is pulled, as a busy time's was: with the mouse, or on a phone by
holding the edge until it lifts; its sheet has the length too, from 15 minutes to four hours, for the keyboard and
for who prefers a list. It is placed there by the student, as a session moved is, and counts for what it is: a
session twice as long is two blocks of its task or of the exam's practice, so one less is planned elsewhere; half a
block leaves its block to do; the week's hours count it whole. One already begun can be made longer while it goes
well, and what came right after makes room. *Whole days.* Under the day names, held with them, a row for what lasts
the whole day (a bar over its days), the student's pauses and the tasks due, each ticked off from its sheet; only
the days in sight open rows, two on a phone and three on a laptop, the rest behind a "+". Until now a whole-day
event filled its column from midnight to midnight, over the day's sessions. A day it takes is shaded. *The day.*
Lunch is dragged and pulled like any box, for every day at once; a tap on lunch or on the trip changes it there;
"Your day" has all of it: getting up, going to bed, lunch, the trip, when studying goes best. Only what the sheet
shows is sent, and the plan is made again at once.

**Rejected.** Handles on both edges: the start is moved by moving the session, and two targets on a phone's box are
one too many. Counting a longer self-test as more memory: the model knows a review's grade, not its minutes. The
to-dos of a day in the row: ten small lines would push the hours down, and Today and To-do have them. Dragging the
hours the student gets up and goes to bed on the grid: an edge across every day, met while scrolling, would change
the whole plan by accident.

## D304. Tasks that come back, a reminder before one is due, its steps written with it (2026-12-23)

The owner chose it from the list of what was left: recurring tasks, subtasks, a reminder for each. Steps on a task
(D145), and lines of the to-do list that come back or remind at an hour (D202), were there already; what was
missing was the same for a task with hours and a deadline.

**Chosen.** *It comes back* every week, every two weeks or every month. Its next time is written once this one is
finished, or its deadline passes: a task of its own, named by its day ("Problem sheet (12 Oct)"), with the same
hours, course, reminder and steps, none ticked. One ahead, never more; of those missed, only the last stays, so a
month away leaves two, not five. Its work is planned from when the one before was due, since a sheet not yet given
out cannot be done. A tick taken back takes the next one away too, if nothing of it was done. "every Monday" typed in the new
task's line sets it. *It reminds* an hour, three hours, a day, two days or a week before: hours to the minute, days
on that morning at nine, or at getting up if later; once, whatever the sessions' reminders say, never for a
finished one. The card says when it comes. *Steps* can be written with the task, one on each line. The three wait
in a fold of the new task's sheet; on a card, repetition and reminder are in its menu, saved as they are chosen.

**Rejected.** All the semester's repetitions at once: fifteen tasks on the list for one, and the plan full of work
not given out. A reminder on by default: a phone that rings unasked is turned off, with what the student did ask
for. Every day: a line of the to-do list does it, without hours to plan. Steps planned one by one: the plan's
sessions count the hours, the steps are the student's words (D145).

## D305. The student's own calendar counts: read by its address, its times kept, not its words (2026-12-23)

The owner chose, from the list of what was left, syncing both ways with Google and Apple Calendar. One way was there:
the plan's feed, which any calendar app reads. This is the other.

**Chosen.** The student pastes the address their calendar gives out (Google's secret iCal address, iCloud's public
link, Outlook's published one) in Connections, with where to find it. It is read at once, then every few hours with
the timetable, and nothing is planned while they are busy there. Only when is kept: each stretch once, no title, no
place, no person, on the calendar as "Busy"; the address is sealed as Moodle's is (D175). An event marked as free is
left out, and so are this app's own sessions, should they be copied there; a class kept in both is drawn once. A
calendar that cannot be read leaves the last times, and Connections says so.

**Rejected.** Google's and Apple's own interfaces, for now: they would let the app write in the student's calendar
and learn of a change at once, but Google asks for an account of the owner's and a review of the app, and Apple for
an app password from each student; the addresses need neither. Showing the titles: useful on the grid, but the server
would hold a student's private life to draw what their own calendar already shows. Reading only the free and busy
view Google can share: it is a page of its own for each account, not an address an app can read.

## D306. How it went, as a neuron that fires (2026-12-23)

Of four styles drawn for the question at the end of a session, the owner chose the first, answers that fill as much
as one recalled, with one condition: Spark is the spark that neurons fire, so it "shouldn't look like a drop of water",
and the app has its stars, universe and rain to draw on.

**Chosen.** Each answer is a nerve cell whose nucleus is a star: asleep for "Nothing", two of its six branches lit for
"Some", four for "Most", all of them for "All" (`web/firing.py`: one geometry, every size). On the session's page the
question stands on a night sky; answered there, the student stays there: the cell sends its spark along to the one of
the day the memory now reaches ("It holds until 1 Jan"), or comes back, and when everything was recalled a rain of
sparks falls, once. The same cells, small, on Today and in the calendar's sheet. "Skipped" is words under them, no
picture. A session that is over asks first, "Start focus" is small beside it, and the line about "Hard" shows only
where there is a "Hard". Still under reduced motion.

**Rejected.** Water drops (the first drawing). A picture for each answer: four drawings drift apart. The forecast in
the picture before the answer: it would tell the student what to say (D125). Redrawing Spark, whose own body is a
drop: it is the app's face, on its icon and everywhere, and that is asked on its own.

## D307. Fill the gap: a formula with a piece missing, chosen or typed (2026-12-23)

The owner's idea: a gap in a text where a formula, or a piece of one, was; one chooses the right one, or types it with
the flashcards' keys (D291).

**Chosen.** Made from the cards that hold a formula, their own or the class's, by rules (`formulas.py`), so a round
costs no call and asks nothing that no card says. A formula is read into its parts, and one is left out: a numerator, an
exponent, a term, a side, a sum's limits, or, in a sentence, a short formula whole. The wrong answers are the mistakes
one makes: a sign turned, an exponent one off, a fraction upside down, P(A | B) for P(B | A), X Xᵀ for Xᵀ X; each is
checked to be different from the right one. "Type it" is one tap away at any moment and remembered on the device: what
is typed shows typeset in the gap, and is right however it is written: 2(a+b) and 2a + 2b, x/2 and ½x. The check gives
the letters numbers and compares, with order kept once a transpose says they are matrices. Where it does not know a way
to write a piece, "Mine is the same: count it" leaves the last word to the student. Like the other games: no points, no
card's memory changed, what was missed comes back first (D292).

**Rejected.** Asking a model to write the gaps: a cost for each class, and a wrong formula now and then, for what rules
do on the cards there are. A computer algebra library: a large dependency to compare a dozen signs. Grading typed text
letter by letter: it would call right answers wrong.

## D308. Figures: a game on the graphs of the student's own lectures (2026-12-23)

The owner asked for games made from the content, with "illustrations like graphs from the lectures so no need to
generate them just to screenshot them"; then saw a prototype and said yes to a new library, pypdfium2, and to keeping
the pictures cut on the server.

**Chosen.** *Cutting* (`figures.py`). When a student's Moodle key reads a course, each PDF's graphs and diagrams are
found by rules from what the page draws, drawn again at a phone's width, and kept as small pictures with the words
written in them, where they stand, and the page's title or the figure's caption. Left out: what is on every page,
tables, boxed text, photographs, and whatever has neither a title nor three words, since nothing can be asked of it.
*Asking*, with no model: one of a figure's words is hidden with up to three others and is to be chosen among them;
which of four figures a title is about; what a figure shows. Once answered, the lecture and its page are named, to go
back to. A figure that is no use goes with a tap: for the student at once, for all when two say so. *Whose they are.*
A file's figures are cut once and shown only to students whose own key read the same bytes; they go when the last of
them leaves the course or deletes their plan. The privacy page says so, and the copy of one's data names the files.
*Safety.* PDFium runs as a program of its own, one file at a time, held to forty seconds and 1.5 GB: a file that breaks
it gives no figures, and the server goes on.

**Rejected.** A model to write questions on each figure: the prototype's best questions, but a cost for each course and
answers nobody has checked; the three kinds above come first. PyMuPDF: its licence, AGPL, would bind the whole app.
Pictures embedded in the PDF alone: most graphs are drawn, not embedded. Sharing by the file's name or by course: two
universities' "Lecture 3" are two files. Figures of notes a student uploads: they are the student's, not the class's.

## D309. The first run, lighter: the plan before the questions (2026-12-23)

A friend of the owner drew an onboarding, and the owner found that "the concept is really good because it feels
frictionless"; "the graphics, I don't care, but let's see if there's anything that we can take from it and incorporate
into our onboarding to make it more streamlined". Ours asked seven things, three of them about other people, and never
showed the plan they were for.

**Taken from it.** *Something to touch first.* A ball that falls, and stays up longer at each tap, became our own neuron
(D306): it fades, a tap makes it fire, and it lasts 2, 11, 46, then 163 days. Those are the memory model's days
(`service.firing_days`), not made up. *Half-days.* With no timetable at hand, a student taps the half-days they are in
class; drawing each class (D32) is a link under it. A half-day is a class with no course's name until the student gives
it one on the calendar. *Exams first, and light.* Those found in the timetable are ticked; the rest is a name and a day,
and the button says how many go in. Familiarity, weight and practice keep their defaults, on each course's page.
*The plan before their eyes.* A step of its own: the first seven days drawn, at a pace, gentle, normal or intense, that
changes it at once, since the planner makes all three as the page is made; the recall the model expects on exam day,
beside what stopping today would leave (`exam_path`, D297). A pace that adds nothing says so. *One question at a time.*
Moodle (D216) is a yes or a later, its form opened by the yes.

**So the order changed.** Week, exams, plan, Moodle, first session with its promise (D227). D154's sentence, the owner's
choice, is kept: it is under the plan, where what it changes shows. Who is studying, the classmates and who sees the
sessions come after the first session, when there is one to share, and are passed once for good; whoever came by a class
link still meets the class before it. As the university is not known yet at Moodle's step, that field now takes the
university's name, where it took an address only.

**Measured** (`benchmarks/screen_load.mjs`, the same script on the version before and on this one, a timetable's file):
from the account to Today, 5 pages instead of 7, 518 words instead of 921, 5 taps instead of 8; from the front page to a
first session saved, 15 taps instead of 17.

**Left out of it.** Exam dates filled in by the app, course names guessed for the student, and percentages with no model
behind them (88, 95, 97 %): the app shows what it computes or asks. Its look: ours stays.

**The account stays first (D94).** In the friend's version the e-mail address is asked last, "I like it, save it".
Asked whether to do the same, the owner chose before ("prima così li acchiappiamo"): whoever stops halfway has an
account to come back to, and no plan is kept without one.

## D310. Spark's tip in the feed, with its picture (2026-12-23)

The owner, with the tips page and the feed side by side: "should spark share thought with the image directly from the
study tips page?"

**Chosen.** The tip Spark posts (D290) has the tip's own cover (D164), and the study's number on it where there is
one, under the advice; the label of its evidence has the tips page's colour. The picture and the title lead to the tip.
With a picture, fewer words: the evidence's first whole sentences, as many as say what was found (`SPARK_SAYS`),
where 240 characters were cut in the middle of one. The tip on spacing said "that review", which only the tips page
gave a meaning: it now names it.

**Rejected.** A picture on Spark's question or on the week's note: neither has one of its own, and one picture among
the posts is what stops the eye.

## D311. What's new as a screen to scroll, and to send (2026-12-23)

The owner wanted "a message with the last updates in scrollable format" for a group chat of students, saw the page made
for it and asked: "how does it work if you put it on repetita? can you make it appear as the latest updates screen?"

**One story, two doors.** `news.CHAPTERS` holds a season's story in five chapters, each a colour, a few words, what
keeps them honest, and one or two real screens. What's new (D286) opens on it: the neuron to tap (D309), then each
chapter with a button to where it is tried; the full list of changes is folded under it, open while something in it is
new to the student. `/new` is the same story for someone with no plan and no account: the link to send to a chat, which
shows its picture and its words (Open Graph, as D285's class link), and leads to the front page's first question. One
chapter, the first plan, is told only there: a student with a plan has passed it.

**On Today** the message about what is new says how many things there are, with a picture from the story, and opens the
screen; a single new thing keeps its own words and its own button. The screen never opens by itself: whoever opens the
app has come to study, and D97 allows one message at a time.

**What it does not say.** No university is named, since none has given its leave; "a student's project, not a service of
your university" is written on it, with "a pilot" and "a memory model's estimate, not a promise". No number of users, no
testimonial. The screens are the demo's made-up class, and the page says so. `benchmarks/news_shots.mjs` takes them in
the four languages with the clock held, as D188's, the link's picture included.

**Rejected.** The page on another site: a link of our own is what a friend trusts, and it changes with the app. A pop-up
at the first opening after an update: a tap more between a student and their session. A count of who opened `/new`: the
app has no trackers, and the metrics page already says how many students join each week.

## D312. What AI costs, on a page of its own, and the cap left to run out (2026-12-23)

Asked whether to raise the month's cap (10 dollars for everyone together) before inviting a large group, the owner chose
not to: "the cap stays as it is, but we must have a dashboard of our own to see how they are used and understand how to
optimise, so let's let them run out on purpose, so that we can improve this too."

**What was missing.** The ledger (D12) says what was paid. Past the cap nothing was written: the call was not made, the
rules answered, and nobody could tell whether one student had asked for one more thing or a class for its whole week. A
cap run out on purpose teaches nothing unless what it stops is counted. So each call a limit stops is noted
(`ai_refused`): the day, the part of the app, the model, and which limit, the month's cap, the half of it kept for what
is made on its own (`AUTO_SHARE`), or the student's own day. For a class's files a digest of them is kept, so that
thirty classmates waiting for the same week count as the one call it would take; of what a student wrote, nothing.

**The page** (`/admin/<key>/ai`, a month at a time). The money against the cap, with the day it ran out or will at this
week's pace; "Where to look first", at most a few sentences the numbers justify; each day; what was asked after the
limit, and about what it would have cost; each part, what a call costs, how much of it was usable; the same calls at the
other models' prices; what was made once for a class, how much of it went to one student only, and how many of its
flashcards were ever studied. The month's calls download as a file, to be worked on elsewhere: students are numbers
drawn for that file, and nothing they wrote is in it. The metrics page (D284) keeps one line and the link.

**What a student reads.** Before, "Claude could not write cards this time (or your AI limit for today is reached)",
which was false once the cap was everyone's (AUDIT 224). Now the month's AI "shared by everyone here, is used up" and
the day it comes back, on the cards, the coach and the course's page, whose week says why it has no summary yet.

**Rejected.** Lowering each student's allowance now, or moving everything to the smallest model: the page is there to
choose with. The price of a weaker model is not its worth, and the page says that too. A warning by e-mail at half the
cap: the owner wants it to run out. Naming the students who cost the most: the middle one and the highest are enough to
see whether a few take it all.

## D313. What's new comes as a gift, over the holidays (2026-12-23)

The owner wrote the invitation to the students' chat as "a Christmas gift" and asked: "can we still make the update page
Christmas-themed in time?"

**Chosen.** From 1 December to 6 January, every year, What's new and `/new` (D311) open on a wrapped box under a string
of lights, in the snow. A tap takes the lid off and out comes the app itself, a phone with a real screen (D314);
the chapters are "Gift 1 of 5" and on, one band is red, and Today's message is "a Christmas gift from Spark". The link's
picture is the box open (`cover-gift.jpg`). The date does it (`news.is_gift`): on 7 January the page is itself again
with nothing to remember. The words, the screens and the honest part are the same all year.

**Kept light.** Snow and lights are drawn by the style sheet and only move or fade, with no script behind them; six
seconds after the last touch they rest, as all that loops does (D93); with motion reduced they stand still and there is
no confetti. Without scripts the box is left out and the phone shows.

**Rejected.** The whole app dressed up: a student studying for January sees the calendar twenty times a day. A hat on
Spark: its drawing is not to be touched without the owner's yes. "Free for Christmas": it is free all year.

## D314. The neuron says what it is, and stands where forgetting is told (2026-12-23)

The owner, of the page that opened on it: "the neuron by itself, a bit out of context, is hard to understand, don't you
think?" It was: a stranger met a green creature that faded, and "a memory fades, tap it" explained neither.

**Chosen.** What's new and `/new` open on the thing being given: a phone with the first plan on it (in a plan, with the
newest game), out of the box over the holidays and on its own after. The neuron moves to the chapter on memory, and says
what it is: "This is Monday's lecture, in your memory. It is already fading: tap to review it." Its name is on it, a bar
under it empties as it fades and fills at each tap, and each tap is called what it stands for, a review: 2, 11, 46, then
163 days, the memory model's as before (D309). The front page's neuron says the same.

**Rejected.** Taking it out: tapped with its meaning, it shows in four taps why reviewing at the right day is worth it,
which no sentence did. A percentage on the bar: it empties in seconds for show, and no number would be true of it.

## D315. The app covers the whole phone screen (2026-12-23)

The owner, with the app opened from an iPhone's home screen: "check all the paddings again, make the app cover the
phone's screen entirely, the smart drop at the top included". The band behind the clock was white over a coloured
header (AUDIT 225).

**Chosen.** The band is the page's own top. Each page says one colour, that of its very edge: the sky of the hour there,
in light and in dark (`web/sky.py`, `tops`), or the look's own where no sky is drawn. It is said in the three places an
iPhone reads, as they differ: `theme-color` (iOS before 26, and Android), the bar held at the page's top, now opaque on a
phone, and the root's background (iOS 26, which leaves `theme-color` aside). The header begins in that same colour and
turns into its sky under the bar, so no edge shows; the colour moves on with the sky while a page is open, and dims with
the page under a sheet or the tour. At the foot, pages, the calendar and the maps run to the screen's end under the
floating bar, which stands clear of the home bar. On its side the screen is the page's too, with the words clear of the
island. The picture an installed app opens on has the ground of the plan's look.

**Rejected.** `black-translucent`, with which a page draws behind the clock itself: an Apple engineer calls it deprecated
(WebKit bug 317153), it writes a white clock on a pale morning, and on iOS 26 it leaves the page about 60 points short at
the foot (bugs 313800, 301994, 336512). A picture of the sky in the band: the phone takes one colour. A dark band over the
maps by day: whether iOS then writes the clock in white is not known here, so in the light the maps' night begins with a
short dusk under a light band; in the dark it goes on behind the clock.

## D316. A file goes to its own class, however its teacher names it (2026-12-23)

The owner: "tell me what I have to give you here so that you can run a test with my own Moodle materials". Trying the
reading on made-up courses first showed what it could not do (AUDIT 231, 232): on the commonest French course, a lecture
and a tutorial a week, "CM1" went to no week and "TD 12" to the sixth.

**Chosen.**
- **A number wherever it stands in the name**, by the words teachers use in the languages the app reads: "CM1", "Slides
  séance 4", "2026_CM3_Convexite", "Corrigé TD 3", "Foglio 3", "Blatt 4", "lec07_slides", "HW 5". Not a length, a date,
  a layout or several at once ("cours 2 h", "TD 12/10", "slides 4 per page", "Revision sheet 1-4").
- **Each kind counts its own classes.** The timetable says which classes practise and which are labs
  (`calendar_io.class_kind`): "TD 3" is the third tutorial, "TP 2" the second lab, "Cours 3" the third lecture. Every
  class counts where the timetable does not say, or where the numbers run past those of their kind ("Séance 24" of twelve
  lectures and twelve tutorials). A pasted program's "Lecture 5" is counted the same way.
- **A class or a week, whichever the list is as long as** (`syllabus.paced`): twelve sets of slides over twelve weeks of
  two classes are one a week. Numbers that reach under 70 % of either are chapters, an order (D213's rule 3 asked for
  half of every class held, tutorials among them).
- **Chapters keep their order beside the rest:** "Chapitre 3" is spread over the weeks (D212) while the tutorials go to
  their days; a tutorial with its chapter's number stays with the chapter. Sections that hold a numbered list are kinds of
  file, not steps of the course; numbers that start again in every section number nothing.
- **A topic says what it is about** when its file is only numbered: "Lecture 2 · Linear maps", from the section it is in,
  else from its first heading or the line that opens it.
- A course the rules had planned is read again once, on its daily look. One the model planned stays until its files
  change or the student reads it again: making it again would ask the model again.

**Rejected.** Asking the model where each file goes: a student without AI has the rules only, and the model is given the
files week by week, as the rules place them. Asking the student how their teacher numbers: the files say it (D213).
A number before the day a file was put on Moodle: where a teacher uploads as the course goes, D213's order stays.

**Disclosed.** Tried on made-up courses of seven countries (`tests/test_generality.py`), not yet on a real one. 70 %, and
85 % of the numbers with a class of their kind, are choices. A course whose timetable names no kinds and whose lists are
half as long as its classes is read by the week.

## D317. The owner's dashboard, inside the app (2026-12-23)

The owner had asked which key opened the pages on what students use and what AI costs. Asked whether these should open from
inside the app, from their own account alone: "sì".

**Chosen.** The three pages that only read, how many students there are and whether they come back (D284), what they use
(D96) and what AI costs (D312), also open under You as three tabs (`/p/<plan>/dashboard`), for one account: the one whose
address is the server's, `CPS_OWNER` or else the contact the privacy page shows, once a link sent to that address was opened.
Nothing to type, and nothing to set on a server that names its contact already. While the address is not confirmed, the
owner's row says so and leads to where the link is sent. For everyone else the pages do not exist, and nothing speaks of them.
- What acts on a student (messages, reset links, reported posts, premium codes) stays behind the review key: a phone left
  open on a table shows counts, and no more.
- A device keeps no copy of these pages, as it does of a plan's (D33), and opening them is not a visit: the owner would
  count themselves by looking.

**Rejected.** Typing the review key in the app, or a link that carries it: it would stay in a phone's history. Marking each
device from the review page, as for pointing (D268): it takes the key first, on every device. A role written by hand in the
database: a step on the server, once more for each move. The address without its confirmation: anyone can sign up with an
address they do not read.

**Disclosed.** Whoever reads that address's mail can open it. The demo, which shows its e-mails on the screen, and a server
that sends none have the review key only: there an address proves nothing.

## D318. A finished session is in the diary from the tap on Finish (2026-12-24)

Found on the way to the next look of Focus (AUDIT 236): Finish only opened the diary's page, and a student who closed the
app there lost the session, its minutes and the day of the streak. The owner's first pillar (D165) is a change saved as it
is made.

**Chosen.**
- **Finish keeps the session**, for its student alone, or as an activity for their followers when they said so once (D278).
  The page after it celebrates and adds: effort and progress are asked and not owed, "Save" with nothing said is enough,
  and so is leaving. In the diary its entry says "Say how it went" until another session ends.
- **The plan knows at once.** Work for a deadline and exam practice are reported done, a missed day is repaired (D126).
  **A self-test is not answered for the student**: the page asks how much came back, with the neurons of the session's own
  page (D306); the answer fires there and brings the session's points. Left without one, Today asks, as for any other. The
  diary's page saved without it still counts the self-test done, as before.
- **"Save" shows it to nobody new.** The page proposes whoever sees the session now, or whom the student chose in the first
  run (D107): with nothing owed, "Save" can be given in passing. Before, it proposed the followers to whoever had a handle.
- **Two lengths.** Under 5 minutes a session waits for Save, as before: a timer started by mistake is not a day studied.
  Past four hours, when "Studying now" stops believing a timer too (D108), it is kept, shown to nobody on its own, and the
  page asks whether the timer was left on.
- **"Don't keep this session"** takes back all that Finish did: the entry, the report, the repair. The link a session was
  sent with (D233) follows it when its page is saved, and stops when it is deleted, here or from the diary.
- **Finish is sent at the tap**, before Spark's moment (D296), and goes through if the page is left. Asked twice, it is one
  session. Without a network the page stays, and says to finish again.
- A session written by hand, or shared from the calendar (D158), has a form of its own, whatever the one just timed still
  waits for.
- **What the student wrote stays theirs.** An activity posted on its own shows the course, the time and how focused they
  were, as the question asked once says; the aim and its steps are read by others only once the page is saved for them.

**Rejected.** Asking before the page is left ("save this session?"): one more step, and a closed app asks nothing. Keeping
the session on the device until it is saved: lost with the browser's data, and unseen by the plan. A self-test counted as
recalled at Finish: silence is not success (D44). Making effort and progress optional for a session typed in by hand too:
without the timer they are all it says.

**Disclosed.** Five minutes and four hours are choices. An effort not said is in no average and adds no study load, so a
week of sessions nobody spoke of has hours and no load, as the page says. A session kept too long is right only once its
student changes the minutes.

## D319. The sounds to focus, on an iPhone with the ring off and the screen dark (2026-12-24)

The sounds (D207, D210) are for a phone put face down, and there an iPhone silenced them (AUDIT 237): the ring switch on
silent mutes what a page plays with Web Audio, and the screen going off stops it.

**Chosen.**
- **On an iPhone or an iPad a sound is one long file, played by an `<audio>` element**, which neither the switch nor a dark
  screen stops. The page puts it together from the recording it has fetched: twenty minutes of the loop's own MP3 frames,
  one turn after another, in its own memory. Nothing has to run on time while the phone is locked.
- **No seam, by construction.** Each recording is encoded again from its source so that no frame leans on the one before
  it (`-reservoir 0`), and its loop is a whole number of frames, its speed changed by less than two parts in ten thousand.
  The frame that follows a turn is then, to the byte, the one that starts it (`benchmarks/focus_sounds.py` checks it, and
  tests/test_focus_sound.py). What can be heard is the file starting again, once every twenty minutes.
- **Binaural**, made by the browser, is drawn ahead into a minute that joins itself, ten of them in the file.
- **The lock screen** names the sound and can pause it. **The volume is the phone's**: iOS keeps an element's volume to
  itself (Apple's guide to HTML5 audio), so the slider is not shown where it would do nothing.
- **Louder recordings**, since there the page cannot raise them: −20 LUFS from −24, the fire −24.1 from −27.7. The page
  brings them down by as much elsewhere: at its output every recording is within 2 LU of binaural, as before, the fire
  4.3 under (`benchmarks/focus_loudness.mjs`).
- Told apart by the engine and the touch screen, not by the phone's name. Everywhere else the sounds stay as they were.
- Only a running session's page may play media, and only from its own memory (`media-src blob:`).

**Rejected.** Two elements in turn, the second rising as the first fades: built first, then dropped, since on iOS nothing
new is heard with the screen off, even when the browser says it plays (WebKit bug 173332). The loop decoded into plain
sound: 11 to 28 MB for one turn, and a gap or a fade at each. Files of twenty minutes on the server: ten to twenty times
the download. A silent element beside Web Audio, the known way around the ring switch: heard with the ring off, and still
stopped by a dark screen. A native app: the owner's decision.

**Disclosed.** Not tried on an iPhone: it rests on WebKit's bug reports read on 2026-12-24 (237322, 276016, 198277, 173332)
and on Chromium given an iPhone's identity, where each sound started and went from one turn to the next at the same level.
A sound takes 9 to 23 MB of the phone's memory while it plays. Offline before a sound's first fetch, D207's own version plays, made live:
it asks iOS to be heard with the ring off (Safari 17), and stops with the screen. The files are 8.9 MB in all, from 7.9.

## D320. A focus session is spent in a place (2026-12-24)

The owner asked for Focus to be perfected: "blocco app, traguardi, sottofondi, tips". The prototype of seven places was
theirs to try (https://claude.ai/artifact/Rr8WsxnTFgCErFKZyPX58G), and their yes was to begin with it. The page it replaces
had everything one under the other, two screens of a phone, and three looks behind the clock that opened after 10, 25 and
50 sessions, so a student who starts never saw them. What staying earned came at 30 minutes and at an hour whatever the
length chosen: a session of 25 minutes, the one offered first, earned nothing but its own end.

**Chosen.**
- **Seven places, each with its own sound**: the sea, the rain, a fireplace, a forest, the stars, a café, a library
  (`focusplaces.py`), drawn on a canvas from nothing but shapes (`places.js`), so they fit any screen and weigh 14 KB
  sent. Open to everyone from the first session; the rings round the clock (D206) are still earned.
- **At each third of the length chosen something happens there**: a sail goes by, a whale comes up, the sea lights up. The
  page says what and when, and a flower opens on the ring. It takes no longer to earn in 25 minutes than in three hours:
  what counts is finishing what one set out to do. Drawn so that it happens in the half minute round the time given,
  however long the session. The sessions of before keep the rewards they had.
- **One screen.** The place fills it, with none of the app's bars; on it the clock in its vine, what comes next, the step to
  do, and four keys: the sound, where, the tools, Finish. The steps, the week's materials, one's own AI, the garden are
  under Tools; the classmates studying too and the room behind their faces. On a laptop the clock keeps to the left and the
  place opens beside it.
- **"Let's go" turns the page into the place, sound and all.** A phone starts a sound only from a tap and stops it when the
  page is left, so the tap starts it and the page never changes: no form of a running session opens it again (AUDIT 240).
  Opened from elsewhere, the sound waits for the first tap.
- **What is heard is one choice, said before the tap**: the place alone, with lo-fi, jazz, classical or binaural under it,
  or silence, for a library that is a real one. Two sounds together are as loud as one, within 2.5 LU of binaural
  (`benchmarks/focus_loudness.mjs`). A place whose own sound is music
  gives way to the music chosen. The sound picked before the places is the place or the music it became.
- **The postcard**: the place as it was left, with what happened in it, and "45 minutes of Algebra 3, by the sea". It opens
  the session's end, is sent as a picture (made on the device, nothing uploaded), and stays with the session in the diary.
  Under Rewards an album holds the seven at their best: 21 moments, what is still to see unnamed.
- **The day's goal is the plan's**: "45 min of 1 h 30 today", what the plan holds for the day, never a number of ours.

**Rejected.** Films or photographs: megabytes each, nothing in them can wait for a third of the session, and their licences
are not ours. Places earned by sessions: the ones a beginner needs most would be the ones they lack. A reward for more
hours: it pays for a timer left running. The switch "sound on" beside a list of sounds: two choices where one will do.
Confetti at each moment: the place is what one looks at. A floating clock, pauses with a bell and a guided rest, the
library lit by one's own university: next, in the order the owner agreed.

**Disclosed.** The places, their words and the thirds are choices; whether a place makes anyone stay is for the pilot, and
the page claims nothing. Drawn 30 times a second for a minute after a tap, then 10 and less sharply, and not at all when
out of sight. At phone size in a browser without a graphics chip that is 41 to 57 % of one core, then 20 % for the place
that costs most (`benchmarks/place_cost.mjs`): a phone, which has one, should pay less, but what it takes from its battery
is not measured. Nothing here was tried on an iPhone, nor that two sounds play there at once: if the phone allows one, the
last one started is heard. Checked in Chromium, at 393 by 852 and 1280 by 800, and at 320, 375, 820 and 1920 px, a phone
lying down, without the script and with reduced motion, in four languages.

## D321. The apps wait while a session runs (2026-12-24)

The second part of the plan of Focus the owner said yes to (D320): "blocco app". D196 had found that no page can block an
app, and left to the phone its own Focus and Screen Time, set by hand and for fixed hours. D198's extension for the
computer was written and not published.

**Found.** An iPhone runs a shortcut by itself each time an app is opened (Shortcuts, Automation, App), and a shortcut can
read an address and go to the Home Screen. one sec, an app made for this, is set up the same way
(https://tutorials.one-sec.app/en/articles/3034626, read on 2026-12-24). So the phone can ask us, without an app of ours.

**Chosen.**
- **The phone asks, Repetita answers.** Each student has an address, `/shield/<code>`, that says one line: "Repetita: 18
  minutes to go." while their session runs, "free" otherwise. The shortcut takes any answer with the app's name in it for
  "go back": it shows the line and goes to the Home Screen. The end is the one the extension uses (`focus_until`), so a
  session left running blocks nothing for ever, and Finish opens the apps at once.
- **It says and keeps as little as it can.** The code is not the plan's, and a new one ends the old. Which app was opened
  is never sent. Asked with no session, nothing is kept; Caddy keeps no log, and the app's own has the route without
  the address (D75).
- **What was turned away counts.** One app opened is one, however many times the phone asks within four seconds. The
  number comes up when the student is back on the session, stands at its end beside the moments and the streak, and stays
  in their diary, shown to nobody else.
- **Five minutes for what cannot wait**, first among the session's tools: without them a message from the group is a
  reason to take the shortcut away for good.
- **Tried before it is trusted**: for three minutes the phone is told that a session runs, and the page says "It works"
  when it has asked.
- **Shown to students once it has worked on a real iPhone.** The steps wait for the shortcut's link (`SHORTCUT` in
  `shield.py`); until then the owner alone sees them, from their account, to try them and make the link
  (docs/SHIELD.md).
- **The steps have a page of their own** for every device, and Focus keeps one line that leads there.
- **On a computer**, the extension takes YouTube, X and Reddit too, each ticked in its popup and asked of the browser only
  then; its calm page is the sea of D320. `extension/pack.py` makes the file the Chrome Web Store takes, for repetita.eu
  alone, and `extension/STORE.md` holds the listing's words.

**Rejected.** An app of our own with Apple's Screen Time API, which blocks for good: an entitlement, a store and weeks,
the owner's to decide later. The plan's own key in the shortcut: whoever is sent that shortcut would hold the plan. The
iPhone's Focus read by the shortcut instead of our address: it works offline, and is one more thing to turn on and off.
Opening the apps during the rhythm's pauses: five minutes, and the extension keeps the same rule. The extension counting
too: it would have to tell us, and what it says for itself is that it sends nothing.

**Disclosed.** Not tried on an iPhone. The steps' names are those of Apple's guide where it has them, in the four
languages; "Run Immediately" is one sec's guide's, "Is Opened" and "Go to Home Screen" are ours to check, and Apple's guide
for iOS 27 puts the automation inside the shortcut. Some people write on Apple's forum that "Go to Home Screen" did
nothing inside an "If". The app is on the screen for a moment before the phone goes back. It needs the network, and it can
be turned off: it stops a habit, not a decision. The page and the asking were checked in Chromium with an iPhone's
identity, in English, at 393 px; the extension by loading it there, without the browser's own question for YouTube, X and
Reddit, which a test cannot answer.

## D322. A class's link brings its topics by itself to a new plan (2026-12-24)

Found walking a classmate's path from the link in the chat to the first session, before the owner sends the app to their
class. The link's page says "No plan yet? Start one: your class comes with it" (D104). Then the first run's class step
asked for "Take the topics", a list to tick and "Take the ticked courses", and came back to the same step with the same
button (AUDIT 247). The owner's first pillar (D165) is no confirmation that need not be.

**Chosen.** In the first run of a plan started from a class's link, the topics of each course the plan shares with the class
come by themselves as the run reaches the class step, if that course has none of its own. The step says which courses came
and how many topics each has, and has one button, to go on. It counts as one use of the link, as the tap did.
The link's page, and those of a group's and a room's link, say what the app is and have "Start one" as the button that
stands out, since most who open such a link have no plan; on a device that has opened a plan, joining with it comes first.

**Rejected.** The same for a plan that existed before the link was opened: D104 rejected taking a matched course without
asking because a student's own topics are theirs to keep, and that plan keeps its list to tick. Taking them where the exams
are chosen, two steps earlier: the Moodle step comes between, and a course whose topics come from there keeps those.

**Disclosed.** What came is changed on the course's own page, not in the step. Checked in Chromium at 393 px, in the four
languages.

## D323. The pauses of a focus session (2026-12-24)

The third part of the plan of Focus the owner said yes to (D320, D321): "il campanello, la pausa a richiesta, il ritmo a
scelta, un consiglio alla volta, il patto". Until now a session could be neither paused nor made longer, its one rhythm was
25 minutes and 5, the pause said the same three things each time, and a phone lying on the table told nobody that it had come.

**Chosen.**
- **A pause when it is wanted**, a key under the clock, as long as the rhythm's (5 minutes without one). The clock stops; the
  stretch it cuts short is done and the next one is whole. The place moves to the top of the page, a tap away, to make room:
  it is chosen before a session and seldom during one. No pause comes by itself that is longer than what is left to do: one
  taken at 19:50 of 45 minutes would bring the next at 44:50.
- **Ten minutes more**, asked for once the length is reached, as often as one likes. No pause comes by itself in them.
- **Three rhythms**: 25 + 5, 50 + 10, no pauses; the last one chosen is the next one's.
- **A bell** as a pause begins and ends and, twice, as the length is reached: a struck bowl made by the browser. It rings
  "with the sound", which is where it starts: silence chosen in a library is silence. "Always" is for who has music of their
  own, which goes on under it where a phone can be asked to; "never" for who wants none. At its loudest it is 4 to 10 LU
  above the places' own sounds (`benchmarks/focus_loudness.mjs`).
- **A notification when the page is not in front**: the same three moments, sent by the reminders' round, within a minute,
  if no heartbeat has come since. An iPhone with its screen off starts no new sound from a page, so the bell alone would
  not be heard there; and a page out of sight whose sound keeps its clock going sends no heartbeat, which would keep the
  notification back. Each takes the place of the one before. Nothing is sent once three minutes late, nor a quarter of an
  hour past the length, or three hours into a session without one: a session left running would ring all night.
- **One way to rest at a time**, another at each pause or at a tap, with what a study found said as it is: do nothing for a
  while (memory: [ref:weng2025]), leave the phone where it is ([ref:kang2019]), stairs ([ref:randolph2017]), slow breaths
  that the circle leads ([ref:balban2023]), water ([ref:edmonds2013]), the sea or something green ([ref:johnson2022]).
- **A pact**, one tap before starting: "If I feel like picking up my phone, then I take a sip of water" (an if-then plan,
  [ref:gollwitzer2006]). It is said again at the moment it is for, when an app is opened meanwhile and the phone goes back
  (D321).
- **What the student's own sessions say**: "Of your sessions of 45 min you finish 5 in 6; of those of 1 h 30, 1 in 4", on
  the page before a session, from four of each and only where they differ clearly. The counts are shown, no advice is given.
- The clock has a module of its own, `focusrhythm.py`, pure; `focus.js` keeps the same rule between two heartbeats.

**Rejected.** Pauses that open the apps kept away: D321 said why. A pause of any length: a number to choose is one more step,
and "Back to work now" or a second pause do it. The green view as the prototype told it (40 seconds of a green roof and fewer
slips, one study of 2015): the same group's later studies found that people felt more rested and did no better, so the page
says that. A bell from the server's side alone: a minute late is late for a sound.

**Disclosed.** 25 and 50 minutes are conventions, not measured optima. The studies are read in their abstracts; the one on
breathing is a month of daily practice, not one pause. The bell on an iPhone, over a place and its music, is untried on one.
The notification needs the reminders turned on on that device.

## D324. The Figures game looks as it is opened, and takes a PDF by hand (2026-12-24)

The owner, with their Moodle linked, opened the game of D308 on their phone and could not play it (AUDIT 250).

**Chosen.** *The look starts as the game is opened*, for the courses read before their figures were looked for, once in ten
minutes; the reminders' round does the same for who does not open it. The page says how many courses are done and becomes
the game by itself. *When nothing is found it says why*: how many PDFs were looked through, how many figures they gave.
*A lecture's PDF can be added by hand*, 30 a course at most, for who has no Moodle key or gets the slides some other way.
It is cut as Moodle's are and not kept; its figures are shown to who has the same bytes, as D308 has it, so nobody is shown
the figures of a file they do not have. *The owner's dashboard counts* the PDFs looked through, those with figures, those
that could not be read.

**Rejected.** D308 left out files a student uploads, since they are theirs and not the class's: the rule of the same bytes
answers that. Cutting while the request waits: a long PDF takes tens of seconds, and the whole server would wait on it.

**Disclosed.** The owner's own PDFs are untried here: the page and the dashboard now say what came of them.

## D325. The app's screens at once (2026-12-24)

The owner: "improve drastically how fast the app runs (is it slow because it is a web app?)".

**Is it?** In part. An app from a store keeps its screens on the phone and asks the network for what is in them; ours asked
the server for a whole page at every tap, drew it, and faded it in. A web app may keep its screens too.

**Measured** with `benchmarks/tap_speed.py`: WebKit, the engine of an iPhone, behind a line of 60 ms; medians, the same
demo before and after.

| | before | after |
|---|---|---|
| from a tap on a tab to its screen's first paint | 247 ms | 58 ms |
| from the icon to the app's first paint, once used that day | 634 ms | 404 ms |

Before, a fade of 180 ms came after that. The longer the line, the more it mattered; the times after do not depend on it.

**Chosen.**
- *A screen is shown from the copy the phone made earlier that day, and asked for again behind it* (`sw.js`, `fresh.js`).
  The server names each screen by what it says (`X-Page`); asked again by a phone that has it, it sends nothing. If it says
  something else, the page is loaded again from that answer, unless something is being pressed, typed or read in a sheet.
  Whatever is sent from the phone drops every copy, so after a change a screen is the server's, and so does a notification.
  The five places are asked for ahead once the page shown is at rest, and a tab as it is touched. The app left open for
  five minutes, or overnight, asks for its screen again when it is come back to: it used to show yesterday's Today.
- *What is shown once is not spent on a copy*: a badge or a section's first tour is counted as shown only by a page that
  is opened. What nobody has opened yet is not counted as used (D96), and gives way when the server is busy.
- *No fade between pages.* D30's held the next page back, as the browser draws both before it starts, and then took its
  180 ms. The cards of a review keep theirs.
- *The sky is in the app's files.* Each page asked for the colours of its moment (D76), a new address every few minutes,
  and nothing was painted before they came. They are all in one file now, a sky each quarter of an hour or so.
- *The calendar comes with its days*, which its script asked for only after the page.
- *The server does less.* A page opened the database for each thing it read, and read the same plan again for each of its
  parts; within one request it now does each once. The seven pages of `benchmarks/page_weight.py` took 362 to 402 ms
  together, now 217 to 226.
- The app's files, named under a version, are not asked for again nor written again by the worker at every page.

**Rejected.** One page whose parts are swapped by script, as many web apps are: every script of ours is written for a page
that arrives, and forty would change at once. Asking for whatever link is touched: on a phone most touches on a list are
the start of a scroll. A copy of the day before: Today's sessions would be yesterday's. Splitting the stylesheet: tried with
none at all, a page is painted little sooner on a tap.

**Disclosed.** WebKitGTK on a computer with no graphics chip is not an iPhone: the figures compare two versions. A friend's
post of a moment ago may appear a blink after the screen does. The first visit of all is as long as it was.

## D326. What's new at Christmas, with the whole batch in it (2026-12-24)

The owner: "refine the Christmas screen with the Christmas batch of updates (the look, the focus, the new games)". The
page of D311 and D313 told of the app as it was on the 23rd.

**Chosen.**
- *The places are there to try, not a picture of them.* A window on the seven, painted and heard by the code of a session's
  own page (`places.js`, `sound.js`), and a slider that goes through a session: what staying gives is seen in ten seconds,
  before anyone starts one. The sound comes at a tap and stops as the window leaves the screen. The code is fetched as the
  window comes near; without a script, or offline, there is the place's postcard.
- *Each chapter comes in its paper*, two sheets and a bow which part as it is reached. The script puts it on, so without one,
  or with motion reduced, nothing is covered.
- *What comes out of the box is a session by the fire.* On /new it stays the plan: a stranger has to see first what the
  app is.
- The look has its own chapter, by day and by night; the games show four screens, in a row to swipe; the class's link says
  that the topics come with it (D322). Five entries more in the list, the newest told once (D286).
- The pictures are the app's own screens as before (`benchmarks/news_shots.mjs`): for a session almost done and for its
  pause the demo's clock is moved on.

**Rejected.** A film of the app: heavy, four languages to make again at each change, and still on a phone that saves its
battery. The sound without a tap: browsers refuse it, and the page is opened in class. A chapter for each of the 23
changes: they are listed under the story.

**Disclosed.** On an iPhone a sound is played by the phone's own player (D319), which the browser allows only where the
page's rules say so: they did not on What's new, found by playing it as such a phone would, before anyone could meet it.
Seen in WebKit, not on an iPhone.

## D327. A game from the lectures: the course, then the lecture, then what it says (2026-12-24)

The owner, on the Figures game: "I input the course, but it doesn't go and read from the course. Maybe it should ask you the
course and then from the course the topic, or lecture, and then go and retrieve from that [...] I don't have the PDF, that's
the whole point. The student should just go on the app, and be able to retrieve processed material from the pipeline". Twenty
of their PDFs had given it nothing (AUDIT 253).

**Chosen.**
- *The course, then the lecture.* The game opens on the courses the app has read from Moodle, the one chosen, and its lectures,
  the latest first, each with how many questions it gives; "Everything in this course" is one tap. The course asked for is
  read first when some are still to read, and the page follows. No file is asked of who has Moodle linked. Under the list, the
  other games ready on that course, so nobody is left at an empty page.
- *What a lecture says, not only what it draws* (`cps/statements.py`). The word a definition defines, the name of a theorem, a
  word its author set in bold, a slide's title: hidden wherever it stands, to choose among others of its kind that the same
  course says, the same lecture's first. By rules, from which letters stand where and in which font, with no model and no cost:
  the author has already marked what matters.
- *The page's own print, set again for a phone.* A line of a page is twice what a phone shows large enough to read. The statement's
  words are moved into a narrow column as they are printed, formulas and all, as a book reader does with a scanned page. What
  belongs to a word goes with it, a limit under its sum, a matrix between its brackets, the frame around a formula; a line
  is broken where TeX breaks it, and only a formula wider than the column is drawn smaller. The ink is counted: if any of it
  would be left behind, the page's own cut is shown instead, and where that is small print on a phone and the lecture has
  enough else, it is left out (AUDIT 254).
- Files cut by older rules are cut again as they are read (`figures.RULES`).
- The game is called "From your lectures".

**Measured** on 41 public files of university courses (`benchmarks/lecture_pieces.py`): eleven sets of notes, in French and in
English, seven of them without a figure, give 6 to 30 statements each; three decks whose pages are pictures and two exercise
sheets give nothing; of 293 statements 256 were set again for a phone, most of the others being narrow already; each file
takes less than eight seconds here.

**Rejected.** Questions written by a model from each lecture: the class has those (D271), they cost, and only who said yes to AI
has them; these are for everyone. The text of a statement in place of its picture: a formula's signs come out of a PDF in an
order nobody can read. Any word of a page: most are not worth knowing.

**Disclosed.** The rules are tried on public files, two of them notes of a course at the ENS, not on the owner's. A round mixes no flashcards and no questions of the
model's: they are one tap away, on the same page.

## D328. The Star look is a night with its stars (2026-12-24)

The owner, of the look as What's new shows it: "I don't see many stars. Like we announced the star look, but mostly it
looks like royal navy blue"; "maybe you could put the icon next to Algebra 3 with the star, and maybe in general altogether
we could put more stars in the theme in a non-distracting way". D300 had drawn eight stars and thirty dots across 1200
points, of which a phone shows a third.

**Chosen.**
- *The header is a sky*: over three hundred stars of uneven size and strength, thicker along a Milky Way of soft light, nine
  that shine. By day they are white on the header's blue and go out as it turns pale, as at dawn.
- *The phone's bar has them too*, the same sky running through it, as a layer over its own plain colour: the band behind the
  clock takes its colour from the bar, and a bar with a picture for a ground may leave it white (D315).
- *The Big Dipper beside a page's title*, in place of the sprout: its seven stars where they are in the sky, each as large as
  it is bright.
- *A few faint stars behind the whole page*, and a spray of them in the corner of Today's next step, which on a phone is
  most of what is seen.
- *A course's mark is a four-pointed star* in the course's own colour, wherever the other looks have a dot.
- The pictures come from `benchmarks/star_sky.py`, with fixed seeds, eight files of 13 kB at most; a test draws them again.
- What's new's chapter on the look is a night of its own, and its two pictures of the app are taken again.

**So that they do not distract.** Nothing moves in the app. The larger stars keep clear of where a phone writes the app's name
and a page's title. The cards stay plain.

**Rejected.** Stars that twinkle on every page: a page is there to be read (D93); they breathe in What's new alone, and rest
while it is read. A dark header by day: a title in white over a page in ink, for one look. A photograph of the sky: heavier,
and someone's.

## D329. The size of text and icons on a phone (2026-12-24)

The owner, with three pictures of the games: "I will give the user the chance to select the size of text and icons on the
phones, because this is pretty big and it's okay, but sometimes you want to read the mathematical lines in one single line,
and when it goes on to the next line because there's not enough room, that can become annoying".

**Chosen.**
- *Four sizes*: smallest, small, standard, large. Each is the scale at which a phone shows the whole page (0.88, 0.94, 1,
  1.1): the text, the icons, the bars and the room around them change together, and the page is laid out as on a phone that is
  wider or narrower by as much. A phone 393 points wide shows what one of 446, 418, 393 or 357 would, widths the pages are
  already checked at, so nothing runs off the screen.
- *In You, Settings, Language and appearance*, and from an "Aa" beside the count of each game and of the flashcards' review,
  where a line breaks and one wants it whole: it changes at once, the round goes on, and it is kept with the plan for every
  phone the student opens it on. The "Aa" stands only there; the other pages are changed from Appearance.
- *What is read is one size* in the games and on the cards, question, statement and formula (AUDIT 256); a formula a little
  wider than its line is still made smaller to stay on it.
- Not offered where a mouse points: a computer's browser has its own zoom, kept by site, and does not heed this one.

**Rejected.** A larger or smaller letter alone, with the icons and the bars as they are: every row would have to be looked at
again at each size, and the owner asked for both. Two fingers' zoom, which is there already: it enlarges a page without laying
it out again. The size kept in the browser: the server could not write it in the page, which would be drawn at one size and
jump to the other. The phone's own text size: iOS gives it to a web page for a few fonts of its own only.

**Disclosed.** Tried in Chromium as a phone, not on an iPhone: there it rests on what Safari is documented to do with a page
that gives a scale and no width. Its own enlarging of a page when a small field is touched, which it leaves enlarged, is kept
from going past the size chosen; two fingers still can.

## D330. The neuron drawn with a pen (2026-12-24)

The owner, of the neuron that answers "How much could you recall?" (D306) and fades on What's new: "it looks a bit like
it's basically just geometric shapes nested and stacked with each other to build up a neuron, you know? I want something
that feels more organic, less of a paint result", and asked for "some 3-5 designs so I can pick". Of the five drawn
(alive in light, under a microscope, with a pen, a tree, threads of light) they chose the pen's.

**Chosen.**
- *A cell as Santiago Ramón y Cajal drew his*: in pencil while it is asleep, in ink and gold once it is recalled, an arm
  more in ink the more came back, as before (D306). It is grown, not composed: arms that wander, thin out and fork from
  one body, inked with a hand's wobble, the ink darker where it pools, the small thorns along the branches
  (`benchmarks/neuron_ink.py`; the same seed gives the same cell).
- *Pictures, not shapes*: three strips of the same cell with 0, 1, 2, 3, 4 and 6 arms in ink, teal by day and gold by
  night, 42, 37 and 100 KB; a page asks only for the one it shows. The small sizes are drawn again with a broader nib and
  no thorns, as a typeface is cut for small sizes: made smaller, the pen's line was too thin to see on Today.
- *The ink runs*: after an answer, and at each tap on What's new and the front page, it spreads from the body along the
  arms, over the pencil. Still under reduced motion.
- On the cards of Today and in the calendar's sheet it is 56 and 64 points instead of 38 and 52, as finer lines need.

**Rejected.** The same drawing as vector shapes: lighter, but the ink's wash and the wobble, which are what makes it
look drawn, would be lost. One picture made smaller everywhere (above). A drawing in the browser at each visit: seconds
of work on a phone for a picture that never changes.

**Disclosed.** Looked at in Chromium, light and dark, phone and laptop, and its ink frame by frame; not on an iPhone.

## D331. Focus in the middle of the bar, the to-do on Today (2026-12-24)

The owner: "to-do and focus also more frictionless and easily reachable because they are the node of a students work that
comes even before the community and all the fancy things". From any page but Today both were behind You. Shown a proposal to
try, with Focus in the middle of the bar and Community moved to the top to make room, they liked it "tantissimo" and feared
"che la community così non si veda", that Community would not be seen there.

**Chosen.**
- *The bar*: Today, Calendar, Focus, Community, You. Focus is a disc in the middle, on every page. On its own page the same
  place starts the session, under the thumb however far the page has been read; while a session runs it is a ring with the
  minutes left. The page says when the session began and ends, never how long is left, so that it stays the same page
  while it runs (D325).
- *The courses are an icon in the top bar*, one tap from every page as they were, and asked for ahead like the bar's places.
- *Community counts what is new for you*, in red on its place in the bar: the reactions, the comments, who asks to follow and
  who accepted, of the last seven days and since Community was last opened. It opens with them, five at most, each leading
  to its post or to its person. What someone blocked did is not counted.
- *The to-do is always on Today*, under the next step: the student's own lines and the plan's tasks in one list, first what
  is late or for today, then the rest of the seven days from today, then the lines without a day, then what is further off;
  five of them, and "All" with how many. A tick is one tap, with Undo; a line is written there and the next one after it, the keyboard open.
  It stands in for two widgets that showed half of it each and could be switched off, Tasks and On your mind (D145, D171).
  "Close the day" waits folded under it in the evening.
- *The next step asks for one thing, to start.* "Busy now?" (D275) is in the card's menu, how it went under "Already done?"
  while its time runs; once it is over "How did it go?" asks for it, as before.
- *The flashcards and the games come after the to-do*, beside it on a laptop. They had been first on Today since D254, by the
  owner's word of 16 December; this one is later.
- On a laptop To-do, with how many lines are for today, and Focus are rows of the sidebar under Today.

**Rejected.** Community in the top bar and the courses in the bar, as first proposed: the owner's fear, above. Courses only
from Today and from You: they are opened every day to study from. Six places: "Communauté" and "Aujourd'hui" would not fit on a phone of 320 points.
A disc that starts the plan's session at once: what, for how long and where would be guessed, and a tap by mistake would
start a clock; Today's button does it for the session it names. The posts of the people one follows in Community's number:
it would be red every day, and mean nothing.

**Disclosed.** Five lines, five to-dos and seven days are choices. Looked at in Chromium from 320 to 1280 px, by day and by
night, in the four languages, and in WebKitGTK, the engine of Safari; not on an iPhone. Whether more sessions start from the
middle of the bar is for the pilot to say.

## D332. You is the student's numbers, as Strava's (2026-12-24)

The owner: "when you open the profile "you" on bottone right instead of having progress as a sub page it should be like
strava with immediately your activities stats progress etc", and "settings more easily accessible". You was a list of places
since D97, and Progress, with its four tabs (D280), a page under it. Shown as something to try with D331's bar, they liked it
"tantissimo".

**Chosen.**
- *You opens on the numbers.* This week: the time, the sessions done of those planned, the streak, over the hours of up to
  twelve weeks. The last five weeks day by day, a day filled where one studied, with the pause under them. How ready each
  exam is, the level and the league; then Map, Rewards, Badges and Flashcards, a tile each; studying together, the memory
  ranks, the records, how the exams went. What else Progress held is one tap further, under "More detail".
- *Activities is the other tab*: the diary (D16, D100), which was in a fold at the foot of Progress. Newest first, each week
  with its sum, a dozen at a time, one course or all of them in a tap. Each of the two is asked for ahead from the other, as
  the bar's places are (D325), so the tap shows it from the phone's copy.
- *Settings is the gear at the top*, in the same place on both, the arrow to share beside it. What the plan is linked to
  (Connections, the phone's calendar, Moodle) were rows of You and are now at the foot of Settings.
- *The rest is where it is used*: the to-do and Focus are on Today and in the bar (D331), the climb (D100) is in Trends, the
  map and the rewards are pages of their own with the way back to You; the study methods, the tips, how the app works and
  What's new are You's last card.
- `/progress` leads to You, or to Activities where a session has just been logged: a bookmark or an old notification still
  arrives.

**Rejected.** You as it was, with the week's numbers over the list: Progress would still be a page under it. Three strengths of
the accent for a day of one, two or three sessions: the day's number was too faint on the middle one, so there are a light
one and a full one, and a ring round the days of three or more.

**Disclosed.** Twelve weeks, five weeks and a dozen are choices. The usage page counts You and Activities under "Progress",
where the old page was, so that number is not the one of before. Looked at in Chromium from 320 to 1280 points, by day and by
night, in the four languages, and in WebKitGTK, the engine of Safari; not on an iPhone.

## D333. The timetable and Moodle, brought by the student, step by step (2026-12-24)

The owner, asked whether to give each year a link with its timetable and its courses already in: "no, too much hassle: for
now we let them import the calendar and Moodle themselves, with a tutorial done well". Until then a new student read two
lines on where a timetable's address is ("Export it from your university's timetable…"), and Moodle's form began at a row to
tap without saying where the page with that row is.

**Chosen.**
- *One question, where the timetable is*, before the half-days (D309), which stay for who has no address or only a PDF. ADE,
  Hyperplanning, Google Calendar, the iPhone's, Outlook, another site, or the link in hand: the answer opens its own steps, one
  at a time, and the last of them is the field to paste the address in.
- *The taps are the maker's own*, from its help, in the student's language, where the labels are Google's, Apple's and
  Microsoft's: ADE as [Montpellier 3](https://www.univ-montp3.fr/fr/aide-%C3%A0-la-consultation-0),
  [INSA Toulouse](https://wiki.etud.insa-toulouse.fr/books/tutos/chapter/emploi-du-temps/export/html) and La Réunion explain it,
  [Index Éducation](https://docs.index-education.com/docs_fr/fr-pronote-campus-support-fiche-537-2190-recuperer-son-emploi-du-temps-au-format-ical.php),
  [Google](https://support.google.com/calendar/answer/37648), [Apple](https://support.apple.com/guide/iphone/iph7613c4fb/ios),
  [Microsoft](https://support.microsoft.com/office/7ecef8ae-139c-40d9-bae2-a23977ee58d5), all read on 2026-12-24.
- *What to tap is drawn*, in HTML: a window in a few lines, the one thing to tap lit under a pointer. It follows the theme,
  the language and the size of the text, and shows nobody's logo.
- *Pasting is the answer*: one tap pastes, and an address pasted is read at once, as a file chosen is.
- *What was found is said at once*, over the exams: how many courses, up to which day. When it stops within three weeks the
  page says to bring it again with a later last day: ADE's export covers the weeks one asks for, two at La Réunion unless told.
- *An address that is not a calendar's comes back to the steps of the system it is from*, with why: ADE's page pasted under
  Google opens ADE's. Outlook's page of a published calendar is taken for the calendar beside it.
- *The timetable can be brought later, or changed* (`/p/<plan>/bring`): whoever is on a phone taps their half-days now. The
  classes tapped or drawn give way to the timetable's, its exams join the plan's, and the rest stays. From the day after, Today
  asks whoever started without one, and whoever put Moodle off, until they are shown how or say not now (D98).
- *Moodle's steps, numbered in the order they are done*, the same everywhere the key is asked: the university, the page
  Security keys, Reset, the new key, the field. A university is found as students call it, "PSL" (AUDIT 267).
- *The same steps on a page to send* (`/guide`), in the four languages, with a preview in a chat; `/guide#way-ade` opens on ADE.

**Rejected.** A link per year with the timetable in it: the owner's word. Screenshots of each system: they show one
university's version in one language, and somebody's timetable. Reading a PDF or a photo of a timetable: a model would have to
guess the hours, and a wrong class is worse than a half-day. Guessing ADE's calendar address from its page's: tried on no real
ADE. Asking for the university's password to fetch both: never.

**Disclosed.** The steps come from the makers' help, not from trying each system: a university may show them otherwise, or
have turned the export off, and the page says so where the help does. "Three weeks" is a choice. The pictures and the pages were
looked at in Chromium from 320 to 1280 px, by day and by night, in the four languages, and in WebKitGTK, the engine of Safari;
not on an iPhone, where the button that pastes asks once more. How many students get through is for the pilot to say.

## D334. The owner's list of students, one by one, each a number (2026-12-25)

The owner, on the dashboard's fifteen students: "can i have a report user by user?"

**Chosen.**
- *One line a student*, in a tab of the dashboard (D317) and behind the review key: how many sessions and hours, two weeks
  of days as squares (studied, opened, neither), on how many of their days they opened the app, their days in a row, their
  flashcards, when they joined and whether by a class's link, what they have not set up, and the step where setting up
  stands for who has not finished it.
- *In three groups*, as one would do something different about each: studied this week; opened it, no session; not seen for a
  week. The last seen first.
- *A number, not a name.* Students were told that the log of their plan is kept "to count how often plans are used", that
  which parts they use is read as totals, "never one student's counts" (D96), and what AI costs as totals or a list of numbers
  drawn anew (D312). So the list has no name, address, handle, university or course, and neither of the last two. The privacy
  page now says that it exists and what is in it, in the four languages.
- *The number stays theirs* (`student_numbers`) while their plan is there, and is given to nobody after: following one student
  from day to day is what the list is for, and a place in a list moves when somebody before it leaves. It is in the copy of
  their data.
- *Accounts without a plan are counted* above the list: whoever stopped at the first question has no plan to show, and that
  question is the one D333 changed. The overview says how many brought their timetable, connected Moodle, turned reminders on
  and have somebody they follow.

**Rejected.** Names, or a number that leads to a profile, without asking: it is not what students were told, and here they
are classmates the owner meets. It takes their yes, and is put to the owner. Which parts each one opens: promised as totals.
A file to download: one more copy of it. A mark for each student: nothing says how much a day, a session and an hour weigh.

**Disclosed.** In a class of fifteen a number can be guessed from the day somebody joined: it says less than a name, it does not
make them anonymous. Days are UTC's. A session counts once it is reported or timed: whoever studies without saying so looks idle.
"Not seen for a week" says that the app was not opened, not why.

## D335. A student's name beside their number, with their yes (2026-12-25)

The owner, told that names on the list of students (D334) take each student's yes, one more question in the app: "chiedi anche
i nomi" (ask for the names too).

**Chosen.**
- *Asked once, on Today*, with what the list says, from the day after the plan was made, so that a first day is the plan and
  not a question about data (D106). Its words, and what the name is for, are D337's. On a server that names nobody who answers
  for the data (`CPS_CONTROLLER`), in the demo and to the person who runs the app, it is not asked.
- *The yes is the name itself*, written in the card. The no is a button as near and as large, and is not said to anybody: on
  the list, who said no looks the same as who was not asked.
- *Never in the way.* It comes before the questions that make the plan fit (D98), but only every other day, and answering it does
  not take the day's question: who leaves it there still meets "Connect your Moodle".
- *Theirs to take back.* Settings, under AI and your data, changes the name or deletes it. It is kept in the plan, so it is in the
  copy of their data and goes with the plan. The privacy page says all of it, and no longer that a name is not asked for.

**Rejected.** A field for the name when the account is made: everybody would see it, also who never comes back, and those are the
ones to help; but it is one more thing to weigh at the step where most is lost. The name taken from the e-mail address: nobody
said yes to that. Marking who said no: it would make the no cost something among classmates.

**Disclosed.** Whoever does not come back after the first day is never asked, so has no name there. The owner is a classmate: a yes
may be politeness.

## D336. Pegasus, first among the places a timetable can be (2026-12-25)

The owner, reading the tutorial (D333): "at PSL we use Pegasus, would that be what you call ADE?" It is not (AUDIT 272).

**Chosen.** Pegasus is the first answer to "Where is your timetable?": it is the portal of the pilot's students, PSL's and
the ENS's, and of other schools (Helvetius makes it). Its steps give the way in, with the addresses of
[PSL's](https://psl-etud.helvetius.net/pegasus/) and the [ENS's](https://ens-etud.helvetius.net/pegasus/), what to look for
there, and a field that takes the link or the file. Its pages pasted by mistake open these steps.

**Rejected.** Steps drawn from what such a page probably looks like: its maker has no public help on the export, and nobody
here has seen it. They wait for the owner's own screen.

**Disclosed.** That Pegasus gives a calendar is known from the owner's file, not from trying it. Which button gives it, and
whether as a link that follows the changes or only as a file, is not known here yet.

**The same morning, from the owner's own screens**: «Vie Académique», «Mon Emploi du Temps ICAL», «Copier le lien». The steps
are those three taps, in the words of its pages in French, with its menu and the page of the link drawn as the others'. It
gives a link ("to be used by iCal"), made for one student: the steps say to keep it, as Google's do. Seen at PSL only: a school
whose menu is another one is told what to look for, as before.

## D337. The name, asked for the app's creator and for the data analysis of a project (2026-12-25)

The owner, on D335's question, before it was live: ask not by name but whether "the app's creator" may see it, and say what it
is for: data analysis, for the project at PSL. "For the university it serves to identify who tried the app and improved their
score, and to compare it with other data."

**Chosen.**
- *Who*: "Can the app's creator see your name?" Which person that is stands at the top of the privacy page, as the law wants.
- *What for, in the question itself*: the data analysis of a project at PSL, who tried the app, whether their results improved,
  how that compares with other data. A yes covers what its question says, so the reason cannot come after it. The project is
  the server's to name (`CPS_PROJECT`, PSL in the pilot's compose file, so nothing to change on the server): where none is
  named, no name is asked for.
- *What comes with a name, said there too*: the days they open the app, how much they study and, new on the list, how their
  self-tests went, the first half of them beside the second, scored as on their own Progress (nothing 0, some 33, most 67, all
  100). Only beside a name: whoever is a number was not told of it.
- *Name and surname, to write.* The field no longer starts from the handle, which says nothing to whoever compares the list with
  another; the phone's own suggestion fills it in with one tap.
- *The privacy page* has a section on it in the four languages, and its "Why" no longer says that nothing is used for anything
  else: what one says yes to is used for what its question says.

**Rejected.** The marks of the exams beside the name: each was given to be read "without your name" (D56), and this yes does not
undo that. A file to download (D334): one more copy of names, until the analysis needs it. Saying that the university sees the
names: the owner asked whether the creator may.

**Disclosed.** The yes is to the app's creator alone: before a name goes to a teacher or an office of the university, its student
is to be asked, as the list's page says. "Other data" is as wide as that. A study at a university may have to be told to its data
protection officer or an ethics committee: nobody was asked here. A share recalled that rises is no proof that the app did it
(docs/LIMITS.md). The run that would have put D335's words online was stopped before it did: nobody was asked in them.

## D338. Surprise me: another look each time the app is opened (2026-12-25)

The owner: "since we have so many themes and colours we have reached a factorial number of possible combinations,
interchangeable at almost immediate speed, so let's make, as an option for the theme, a random assignment, light or dark,
colour and kind, and every time you open the app it changes style."

**Chosen.**
- *One more choice in Appearance's first row*, after Automatic, Light and Dark. While it is on, a card says which look is on the
  screen, draws another, and keeps this one for good; a tap on a theme or a colour settles on the look shown with that in it.
- *Ninety-one looks*: five light themes and seven dark ones, each in eight colours, less five that were another's twin, pixel by
  pixel (Spark's own colour is Orange, `OWN_ACCENT`). They are a deck, not a die: none comes back on a device before all the
  others have come, and two in a row nearly always differ in both the theme and the colour. The orders they may come in are 91
  factorial: the owner's word was right.
- *Drawn on the device, before the first paint* (`surprise.js`, in the head and not deferred, only on the pages of whoever chose
  it). The page is the same whatever is drawn, so the copy a phone shows at once (D325) stays good in every look; the server
  gives each theme's colour for the band behind the clock (D315) and hears of a look only when it is kept.
- *What an opening is*: a new window or tab; on a phone, the app on the home screen each time it is come back to; a tab, after half
  an hour away, as switching between two tabs is not opening anything. Never while something is written or a sheet is open, nor
  on a game's round, a flashcard or a running session.

**Rejected.** A draw on the server at each opening: the app opens on the phone's own copy without asking the server, so the page
would show in one look and turn into another, and every kept screen would be thrown away each time. Light only by day and dark
only by night: the owner asked for either. A new look at every page: the app would seem several. The icon of the next step and
the glass in the draw: they are not the theme.

**Disclosed.** Each device draws for itself. A browser that keeps nothing between pages shows the device's own light or dark. Seen
in Chromium, as a tab and as a phone's app, and in WebKitGTK, Safari's engine; not on an iPhone. The screen a phone shows while
the app starts is the system's, not the look's.

## D339. The app's icon in the look's colour (2026-12-25)

The owner, on Surprise me: "and remember that the app's icon must change colour in the logo on the home screen or desktop."

**What a system allows.** An icon already on a home screen or a desktop does not change with the app.
- *iPhone and iPad* keep the one the app was added with; a report of it to WebKit was closed as needing a fix outside WebKit
  (bug 216197).
- *Chrome* can change it since version 144, and asks: when the app's manifest names another icon, "Review app update" comes in the
  app's three-dot menu, to accept or to ignore (Google, "A better way to update your web apps", January 2026).

**Chosen.**
- *At once, where the app draws it*: the mark in the top bar and the icon of the browser's tab take the colour of the look, at
  each drawing too. By day a tile of the colour with white days, by night a deep one whose days go from the accent to the text in
  it; the ring is still the week, with today in gold (D74).
- *Where the app is added, in the colour of that moment*: an icon of each of the seven colours, by day and by night, for an
  iPhone, for Android and for a computer. With Surprise me on, each student's comes as the draw has it.
- *Once it is installed, only a choice asks for another*: a colour or a side the student picks, or a look they keep. A look drawn at
  random does not, or Chrome's menu would have an update to review at each opening; nor does the night (AUDIT 274). The device
  remembers which icon it took (`pwa.js`, `cps:icon`) and forgets it when the browser offers to install the app again.
- *Appearance shows the icon* under the colours, and says in a line what the one on this device takes to be the same.
- *Which colour*: the accent picked; with Automatic, the one the theme's own is nearest to (Star is blue, Dim is amber), and on the
  sky's themes the sky's of the hour, as before. Until a colour is picked the icon stays the owner's of D74, live in the bar, white or
  graphite on the phone, though the app starts with orange buttons.

**Rejected.** Promising an icon that changes at each opening: no phone lets a site do it. A new one asked for at each drawing (above). Only
the ring in the colour, on a white tile: drawn beside the other, it said the colour much less at a phone's size. Icons packed
in 256 colours, half as heavy: rings showed around the gold light. Pictures made by the server when asked: nothing it has turns a
drawing into a picture, and fifty-six files (2.6 MB) are no reason for a new dependency.

**Disclosed.** Seen in Chromium, which finds nothing against installing the app with the coloured icons; not on an iPhone nor on
Android, where neither the adding nor Chrome's offer has been tried. An app installed before this is taken to have the white icon, or
the graphite one if the device is dark the first time it is opened since. Edge, Firefox and Samsung's browser have rules of their own,
which were not read.

## D340. What a lecture is about, and its week, from what the file says (2026-12-25)

The owner, with their Moodle key: "please take a tour and check that everything works well and above all that the materials
generated are reasonable." They were not (AUDIT 278): the names teachers give their files, and the day they put them on Moodle, were
all the rules went by.

**Chosen.**
- *The title is the one the file opens with*: after its number ("Algebra 3: Lecture 05: Permutations"), else the first line of its
  first page that is not the course's name, its teacher's, its school's or a day. What the files of a course share is set aside by
  counting it: a line that opens three of them is not one's title. A title broken over two lines is joined when it ends on a
  joining word, or when the two words the break parts stand side by side elsewhere in the course ("Gradient" / "Descent").
- *The label stays the teacher's* ("cm 09 · Normal Subgroups and Factor Groups"), so that the student finds the file; "-students",
  "annotated" and the words every file begins with go.
- *Only notes are topics.* Exercises, solutions, past exams, articles, books, the syllabus are told by their names, their section or their
  first lines, and serve the week without naming it. The same subject in three files is one topic. Its points are the sections of the
  file: its plan, else its numbered headings; for notes written by hand, what the course's calendar lists that day.
- *The week is the surest thing said*: what the student chose or the name says; the day on the first page, when the course met that
  day; the line of the course's own calendar that says the same words; a day near a class; last, the day of the upload, less as
  many weeks as this teacher is usually late. Then the numbers: a series never goes back in time, what contradicts it is dropped, and
  what is between two known weeks is spread between them, so five lectures uploaded on one evening take the five weeks they were given in. A
  tutorial's week tells the lecture's of the same number, where the two series go together.
- *A lecture is read up to 30 MB*, three times what a student's own notes may weigh, as slides with photographs are; a larger one, or one
  past the course's limits, is known by its file's name. Books over 10 MB are not downloaded.
- *Plans the rules made are made again once*, at the daily look (`MOODLE_READER`); one the model wrote stays until its files change,
  as making it again would ask the model again. From then on the model too is given the files on their right weeks.

**Rejected.** Asking the model for the names and the weeks: most students have no AI, and the rules read a title for nothing. The size of
the type, to tell a title: the text is read without its layout, in a tenth of the time. Dropping the teacher's label: "Normal Subgroups"
alone reads better and leaves the student looking for the file. The calendar's words as the week's topic where there are notes: the
notes are what the student reads.

**Disclosed.** Tried on the seven courses of one semester, read with their student's key, and on made-up courses of five countries; no other
school's Moodle has been read. No name, mark or page of those courses is in this repository.

## D341. A session in fewer words (2026-12-25)

The owner, sending Today's card, the calendar's sheet and the session's page as they are on their iPhone: "I still think there is a bunch of
text here."

**What was there.** The same things two and three times over: the recall expected now as a dial and in a sentence, which said 80 % and 81 %;
the recall on exam day as a curve, in its key and in a sentence; the days to the exam three times; "a model's estimate" three times. And the
instructions as a paragraph that began with the session's own name.

**Chosen.**
- *What to do is two or three short lines*, the same on the three screens (`service.SHORT_STEPS`): "Write down what you remember, without notes",
  "Check your notes and fill the gaps", "Redo one worked example". The sentences they were stay in the calendar file, which is read in
  another app with nothing beside it.
- *Why now is three figures*, on Today and in the calendar: the recall now, exam day's without the session and with it ("60 → 70 %"), the day the
  topic then holds until; one line says how far the exam is and that these are the memory model's estimate. The session's own page keeps
  the dial and the curve (D298), and nothing is said again under them.
- *What the week was about, first*: with the course's topics known, "cm 09 · Normal Subgroups and Factor Groups" stands under the course's name and
  "week of 23 Nov" after it.
- *A sentence only for what no figure says*: a topic kept fresher for its course's quizzes, a deadline's due day.
- *Once the session has begun* the recall expected now waits for the answer on all three screens, as the page already promised ("Answer
  first: the model's forecast shows after").
- The two gaps that were missing: between the date and the hours in the calendar's sheet, and above "Your cards for this week".

On the made-up class's phone the words fell from 114 to 54 in Today's fold, and from 199 to 110 on the session's page.

**Rejected.** Dropping "why now" altogether: the owner asked for it to be seen (D298). The figures on Today without a tap: the card says one
thing, what to do now (D280). Shorter sentences instead of figures: they would still say each number twice.

## D342. The game on the lectures, made of what is worth asking (2026-12-25)

The owner's tour of their own Moodle again (D340): the materials the app makes should be reasonable. The game on the lectures (D308, D327) is
made of them too, and on real files some of it was not (AUDIT 279).

**Chosen.**
- *A lecture is listed once, by what it is about*: "Lecture 5 · Backpropagation", the name it has in the plan (D340), with its versions
  (students, solutions, annotated) in one; what two versions both say is asked once, and "no use" said of one holds for the other. The
  round's title is the topic, the file's name under it.
- *What a course says of itself is not asked*: its syllabus and calendar as files; as slides and paragraphs, its description, its objectives, how it
  is marked, what to install before the session, in five languages.
- *A round on the whole course is made of its lectures and sheets.* Its books and articles go far beyond them, and are there to be chosen by
  name.
- *A title is the first line of the page set nearly as large as any there*, whole over two or three lines, by the size of its letters. Not
  the head every page has, not a sentence of the text, not a formula.
- *A figure is something drawn*: a line that is no side of a box, a rule across it, three boxes, many small marks, or short words standing here and
  there (an algorithm, a plane with names on it). A box with a text or nothing in it is not one.
- *On a scanned page* only words that are surely words are asked: what the machine read there is a guess.

**Rejected.** The model to choose the questions: most students have no AI, and a page is cut once for the class for nothing. Leaving scanned books
out: half of what they gave was right. The books' pieces in every round, as before: a chapter nobody has reached is no revision.

**Disclosed.** Tried on the files of the owner's seven courses and on 41 public ones (`benchmarks/lecture_pieces.py`). A slide whose title is no
larger than its text and ends without a stop still passes for one; a word in bold for the voice may still pass for a term.

## D343. A lecture missed is learned, then tested (2026-12-25)

The owner: "knowing that i skipped the last 5 algebra lectures i realised a student could not be able to follow the what to do from the
sessions page and recall the lecture notes, so maybe we need additional understanding of the students academic keepupness to follow them with
a tailored study plan". Proposed in three parts (say which, learn them, plan again); the owner's yes the same day.

**What was there.** The plan took every class of the timetable for attended. A self-test on a week the student had not been at asked them to
write down what they remembered of it, and "Nothing" brought it back sooner, as another self-test on a lecture never seen. A class skipped
ahead of time could bring a task as long as the class (D60); the plan went on testing it as if it had been followed.

**Chosen.**
- *A lecture missed is one taught later*, on the day the student learns it. Until then nothing of it is known, on any page or in any forecast;
  from the end of the session that finishes it, it is as a lecture just taught, and its first self-test comes a few days after.
- *Said where one notices it, in a tap*: "I missed this lecture" on a self-test (Today, its page, the calendar) and on a class of the past, in
  the calendar and in the week's list; several at once on the course's page, a week a row, each saved as it is tapped (D165). Two halves of a
  lecture with a break between them are one to tap. Said during a self-test, that session is the one that learns it. "I was there after all"
  gives back exactly the plan there was.
- *The session has the lecture at hand*: three questions on that week to try before reading, from the class's quiz or cards; its files and
  their sections, to read one at a time and say back with the notes closed; then one example redone. In experiments, questions tried before
  reading beat a longer reading even when got wrong [ref:richland2009], and reading, saying it back and checking beat rereading
  [ref:mcdaniel2009]. It is as long as the classes were: "More to do" plans one more session, "Learned" ends it.
- *One study block in two, while there is time*, the lectures in the order taught; every block once half would not be enough, but one of
  practice for each exam not rehearsed yet. Practice for the same exam waits for them while it still fits after. What does not fit is said on
  the course's page and on Today, with the lecture to start from.

**Measured** (`benchmarks/missed_lectures.py`): the sample semester, each of its six courses in turn the one behind, the memory model's estimate
with every review recalled, against the plan that goes on testing them.

| Missed and said | Hours a week | Those weeks, recalled on exam day | The course | All six courses |
|---|---|---|---|---|
| the last 5 lectures, the day lectures end | 15 | 73 → 91 % | 87 → 91 % | 92 → 92 % |
| the last 5, ten days before the first exam | 15 | 26 → 74 % | 74 → 87 % | 90 → 91 % |
| the last 10, ten days before the first exam | 10 | 3 → 46 % | 48 → 68 % | 79 → 82 % |
| the last 5, in November | 10 | 70 → 69 % | 78 → 78 % | 84 → 83 % |

The time comes from somewhere: in the third case the six exams keep 4 blocks of practice of 11, and over the twelve cases up to 8 of the 66
weeks of lectures fewer are at 90 % on exam day. One block in one, in three or in four end within seven points of one in two on those weeks and
within three on the course.

**Rejected.** Asking after each class whether the student was there: a question a day for everyone, for what they know at once. Guessing it from
"Nothing": they may have been there and forgotten, so the button stands under that answer instead. Every block until they have caught up: a
week of one course, for the same result. D60's task for these courses: work in a list, while the plan goes on testing it.

**Disclosed.** No student has been measured. That a catch-up takes as long as the class is a guess, and so is one block in two. Only for courses
whose lectures are in the timetable, with an exam in the plan: elsewhere D60's task remains. The questions and the files are there when the
course's Moodle was read or cards were made; without them the page says what to do and leads to the course's material.

## D344. What was taught before a plan began, by its weeks; what was skipped, by its name (2026-12-25)

The owner, on how the plan of whoever starts now would change, and on D343's list of days (translated): "maybe we should ask which topics
they skipped instead of which weeks, because reasonably nobody remembers the weeks they skipped". On 26 December the app goes to the chats of
four classes whose lectures are over: for them everything was "taught before the plan".

**What was there.** Everything taught before a plan began was one topic of its course, however many weeks it was, rated once by the student. A
course of eleven weeks had two or three self-tests on "what was taught before 25 Dec", and the app said they would reach the exam recalling
about 100 % of it (AUDIT 283). What they had skipped was asked by the days of the lectures.

**Chosen.**
- *The weeks behind a plan are its topics, as those after it are*, two to a session: 45 minutes for a week of lectures is the shortest
  self-test the app plans (D48), and a session is an hour and a half. With sessions of an hour, one. A week of many hours (D50) has a session
  of its own. A session is called by what both weeks were on ("Groups · Vector spaces"), and has the cards, the files and the study plan of
  both. The weeks go in the order taught: they are the oldest, and the others build on them.
- *The courses take turns.* All that is behind a plan fades together, at the one rating the student gave, and the course of the first exam took
  every block. Of the topics just as faded, the next is one of the course least far on, counted in weeks: counted in topics, a course with
  lectures missed, whose weeks are topics of their own, was taken for further on than it was, and two weeks of it were never tested. A quiz in
  class takes the latest weeks, not the first.
- *The topics first, then the past papers.* An exam's practice (D46) waits for the weeks of its course not gone over yet, as long as every
  exam's still fits before it, with a session to spare; in its last days it is what there is. Two weeks before the exams every course was in its
  last days, and the papers took every block: a paper on a course not looked at since September, and most of the course never. And when there
  is not time for all of it, a block nothing else needs goes to one of those weeks before it has faded. Who began with the lectures has their
  practice when they did.
- *A pace has the hours it takes* (AUDIT 284): "Intense", three sessions a day, is up to 27 hours a week and not 15, and says so. Hours the
  student wrote are theirs at any pace.
- *What the plan has no time for is said*, by name, under the path to the exam ("No time to test you on: Bilinear forms, Inner products"), with
  the way to make room; and on the first plan, how many weeks of lectures each pace leaves out, before one is chosen (since AUDIT 339, how
  many lectures in ten it has time for, beside the pace).
- *What was skipped is asked by name*: a topic to tap, its days small under it, from the course's Moodle, its program or a classmate's list, which
  is offered there. Two lectures and two topics in a week are one each; otherwise a week is one. Where there are no names, "the last 3, 5 or
  10" in a tap, and the days as before: who stopped going knows how many, not which.
- *It is asked once, on Today*, of whoever started with five lectures or more behind them, from the first day and right under the next step: it
  changes their plan more than any other question. It opens a page with every course; Courses leads there later.
- *Who had a plan already* keeps what they did: a self-test on the one topic counts for the next two weeks of its course, in turn.

**Measured** (`benchmarks/late_start.py`): the sample semester, six courses, 66 weeks of lectures, begun on 25 December, every self-test
recalled. "Known" is the memory model's estimate for exam day if a session goes over two weeks of lectures and no more.

| Begun on 25 December | Self-tests | Weeks never tested | The plan said | Known |
|---|---|---|---|---|
| 15 hours a week, one topic | 17 | 32 | 100 % | 81 % |
| 15 hours a week, a week each | 35 | 31 | 79 % | 79 % |
| 15 hours a week, two weeks | 35 | 3 | 90 % | 90 % |
| 10 hours a week, one topic | 7 | 52 | 88 % | 70 % |
| 10 hours a week, two weeks | 18 | 30 | 79 % | 79 % |

Begun on the day the lectures end, at 15 hours, no week is left out; begun on 5 January, 23 are, and the plan says so. Begun on 11 January, two
weeks before the first exam, "Normal" leaves out 40, "Intense" 5; within the 15 hours it had, "Intense" left out 38 (`--paces`).

**Rejected.** The course with the most left to go over per day before its exam first, as with practice: the last exams' courses had a session or
none. Fewer past papers for who starts late: what one is worth beside a self-test is not in the model, and the student can say how many. A week
a session: as many self-tests, half the weeks. Three or more: nothing says an hour and a half is enough, and three names
are not read at a glance. Asking it while setting up: one more step before the plan, for a question that reads better beside it. Names guessed
from the course's title: a topic nobody was taught, to say one skipped. Rating each week behind the plan: eleven questions a course.

**Disclosed.** No student has been measured, and that two weeks of lectures fit a session is a choice. The one rating stands for every week of
the course, so they fade alike, and what is left out is the end of a course rather than what its student knows least: a self-test's answer tells
one week from another only once it is given. A course with no lectures in the timetable is still one topic. A week's names are all its lectures':
one of them missed is said in the calendar.

## D345. Pictures: the lecture's own graphs, and drawings the app makes of what it is about (2026-12-25)

The owner, playing: "the mini game with drawings and pictures from the lectures has become literally the same as fill the gap game, because you
did not take pictures from the lectures, but rather you took definitions and you removed some bits of them. So this game makes no sense. […] And
perchance we can make images of our own based on the lectures."

**What was there.** D327 had put a course's definitions and theorems in the game on its figures, because few lectures have figures that can be
cut (D308); in most courses nothing else was left of it (AUDIT 285).

**Chosen.**
- *A game each.* The definitions and theorems, a word hidden, are in Fill the gap, in turn with the formulas of the cards, and need no card.
  Pictures holds pictures alone.
- *The app draws* (`cps.drawings`): eighty-seven kinds of drawing, of algebra, analysis, probability, programming and machine learning, each a rule
  that makes a question with new numbers every time. The answer is worked out from the same numbers as the drawing. It is given by tapping the
  place in the drawing, by choosing one drawing of four, or in words; then what was hidden shows (the right angle of a projection, the tangent)
  and a sentence says what to remember. Free, for everyone, with no model and no consent to ask.
- *Of what the lecture is about*, told by its own words, in English, French, Italian and Spanish: a phrase that belongs to one subject alone, said
  often enough for a text of its length, or once in the title. The words another subject uses too are left out: "successioni" is a course of law,
  "determinants" of health, "derivatives" of finance; or they count only where the text, or its course's name, is of mathematics, statistics or
  computing: "discontinuità", LIFO, a market's equilibrium (AUDIT 287). A course not read yet goes by its topics, else by its name, and the page
  says which.
- *A round* of ten is half drawings and half the lecture's own graphs, where there are as many of each. A lecture on one thing gets others beside
  it, the course's and then its subject's: the same question twice in a round is none.

**Measured.** Of forty public files of mathematics and computing (`benchmarks/lecture_pieces.py --drawings`) thirty-one get drawings, told in some
ten milliseconds at most; of sixty-four of other subjects (`--others`) two, on what they speak of. Each kind is made forty times over in `tests/test_drawings.py`, its answer worked out there another way: reading the rules again for it
found a question with two right answers, an outlier drawn where the rule for one says it is none, and a widest road that was not.

**Rejected.** A model that makes images: it draws a plausible graph, not the right one. Drawings a language model describes, for these subjects: a
cost for each lecture, only for who said yes to AI, and nobody to check them. Images from the web: they are someone's. Any word a drawing's
subject uses as a sign of it: a law course had drawings of sequences.

**Disclosed.** Only the subjects above are drawn: a course of law or of biology has its own graphs, its definitions and its cards, and no drawing
made by a rule. A lecture is told by its first pages, twelve thousand characters. What a course goes by from its name alone may be more than was
taught, or less. The notation is the app's, not the teacher's. Like the other games it changes no card's memory and gives no points.

## D346. What a lecture says, asked by rules: any subject, any Moodle (2026-12-25)

The owner, on the drawings of D345: "the point is not to create a solution to this problem for this class and this course, it is to create a
system, a dynamic and flexible pipeline able to do the same for no matter which student of which university. You link the Moodle and the pipeline
should in theory be able to go into the lectures and make quizzes, true or false, games, pictures, minigames."

**What was there.** Any Moodle could be linked and its files read, but Quiz, Mix, True or false and Match waited for cards, which a model writes for
who said yes to AI, or a student by hand; Pictures drew mathematics and computing alone. A student of law who linked Moodle and left AI off had
their topics, and few games or none.

**Chosen.**
- *Three kinds of fact* (`cps.facts`), read by rules from a file's text while it is read, in English, French, Italian and Spanish: what a word means
  ("Term: what it is", "A term is a …"), a sentence with one year in it, the points under a title. No model, no cost, nobody's consent to ask, and
  the subject does not matter.
- *Every game has them.* Quiz asks what a word means, what a thing is called, in which year, which of four stands under a title; Mix and True or
  false take the same; Match pairs a word with its meaning, an event with its year; Pictures draws a line of time where the event is to be put, a
  title whose branches have one that is another's, a point to hang under its title (`drawings.told`). A wrong answer is something the lecture says
  of another thing, never one it says of the thing asked. A student's cards and a model's questions come first, facts after.
- *Little rather than nonsense*, for nobody reads a fact before it is played: a label that names nothing alone ("Consequences: …"), somebody
  speaking, what a course says of itself, a publisher, a line of the contents, a stretch of years, the four answers of a multiple-choice question, a
  sentence the page cuts, a formula out of its page make none. "No use as a question", under each, drops it for who says so.
- *From more pages than are kept.* A file is read to 48,000 characters where it stopped at 12,000; what is kept of its text is still 12,000. When
  the rules change, what they found on the other pages is read again from its own words (`facts.again`).
- *What is written on Moodle itself*, pages and books, is read as files are, thirty a course at most, once its files are counted.
- On a phone the courses, and a course's weeks, are a row to slide: every course with lectures is there now, and wrapped they would push the
  question off the screen.

**Measured** (`benchmarks/lecture_pieces.py --facts`). On 64 public lectures of other subjects than ours, from law to neuroscience, in the four
languages: 202 meanings, 83 years and 56 titles; 45 files say one thing or more and 25 make a quiz alone. On 40 of mathematics and computing: 78,
24 and 9; 32 and 10. Reading to 12,000 characters, 16 and 6 made one. All of them were read by eye and what made a silly question became a refusal,
so these files flatter the rules: on others expect less. In `tests/test_facts_games.py` a course linked on a made-up Moodle, with no card and no model
asked, has a quiz, and one of history every game.

**Rejected.** A model for every file: it is what D263 does for who says yes, at a cost for each week of each course. Guessing the terms by how often
a word comes back: a name without its meaning asks nothing. Meanings from a dictionary or an encyclopaedia: not what the teacher said, and what is
asked at the exam is. Keeping four times the text: the disk grows with every student, for what a few facts say. A question dropped for the whole class when
one student finds it of no use.

**Disclosed.** A lecture alone makes a quiz less than half the time; it is a course, its lectures together, that has its games. Transcripts and scans
give next to nothing. What a lecture says wrongly is asked as it says it, and a point under one title may be true of another. Easy to rule out, some
wrong answers will be. Like the other games it changes no card's memory and gives no points.

## D347. The sounds of the stars, the library and the forest: soft, with no tune (2026-12-25)

The owner: "There's a little thing I don't like, which is the sounds in the focus section. Some of them are cool, but for example, the night sky
music is disturbing. Like, you want to have soft, smooth sounds that help you focus rather than something that distracts you like that. So we
should pay extra attention to that. Maybe propose some sound."

**What was there.** The stars played a lo-fi piece, with a melody and drums, and the library Bach's prelude: chosen in D210 as music, they became two
places' own sound in D320, heard by whoever picked the place for its picture. The forest was birds close by, over silence.

**Chosen.**
- *A place has no tune of its own.* Music is what a student adds: lo-fi, jazz and the piano are still there, a tap away.
- *The stars: long chords* (`pads`). Four of them, D, G, B minor and A, with the same E above them all: each stands for sixteen seconds and turns into
  the next in sixteen, what two share does not move. Dull notes, mostly their own echo, a breath of air under them; no beat, no melody.
- *The library: a hush* (`hush`), brown noise with a little more above, so that a phone's speaker has something to say.
- *The forest: the same birds, 6 dB behind a wind in the leaves.*
- *Both new sounds may be heard in any place too*, first in the list, as Soft chords and Brown noise.
- *Made here by a rule* (`benchmarks/focus_sounds.py`), the two and the wind: every wave goes round its loop a whole number of times, so there is no
  seam; there is no licence to keep. A device offline before it fetched them hears a plainer one the browser makes.

**Measured**, for nobody listens to anything here (`benchmarks/focus_sounds.py --restless`): how far the loudness goes up and down, how many times a
minute something begins, how much the colour changes in a quarter of a second.

| | up and down | begins a minute | changes |
|---|---|---|---|
| Stars: lo-fi, before | 8.8 dB | 17.5 | 3.71 dB |
| Stars: long chords | 3.3 dB | 0 | 0.75 dB |
| Library: the piano, before | 14.1 dB | 34.5 | 2.15 dB |
| Library: the hush | 1.6 dB | 0 | 0.86 dB |
| Forest, before | 9.7 dB | 20.5 | 1.53 dB |
| Forest, behind the wind | 3.7 dB | 0 | 1.15 dB |
| Sea, as it was | 5.9 dB | 0 | 1.07 dB |

In Chromium each is within 1 LU of binaural at the middle volume (`benchmarks/focus_loudness.mjs`).

**What is known.** Sound that changes disturbs memory more than sound that repeats itself [ref:bell2019]; on reading, noise, voices and music each do
a little harm, words the most [ref:vasilev2018]; steady white or pink noise helps a little who has ADHD or many of its signs and harms a little who
has not, and of brown noise there was no study [ref:nigg2024]. So the page still promises nothing, and Silence stays in the list.

**Rejected.** Another lo-fi, calmer: it has a beat and a tune. A recording of pads under CC0: with these numbers in hand one can be made that has what is
asked. Filtering the forest's highs: birds are all it has. Softening the café's cups and the fire's crackles: asked for as they are (D210).

**Disclosed.** Nobody has listened to them yet: they rest on these numbers and on how such sounds are made. A phone's speaker does not play the chords'
lowest notes. Who had chosen the stars or the library for their music finds it among the sounds.

## D348. A file of a course is fetched and read once for a whole class (2026-12-25)

The owner, about to share the app with a group of 172 students: "are we ready for the serious attempt?"

**What was there.** Each student who links Moodle has their courses read in one queue, a course at a time (D211, D215), with their own key. A
lecture's pictures were already cut once for everybody who has the very same file (D308); its download and its text were not: thirty classmates were
thirty downloads and thirty readings of the same slides, one after another, and the last in the queue waited for all of them.

**Chosen.**
- *Moodle says which copy it has*: a file's address, its size and when it was last changed (`studyplan.File.copy`). A file whose very copy was read
  before, by the student or by a classmate, is given as it was read: its text, what the games ask of it, its pictures (`service._read_already`). No
  download, no reading.
- *Only to who may have it.* The list of files comes from the student's own key, asked each time: Moodle lists a file to who can open it. The address
  carries the Moodle's own, so another university's is another file.
- *Where Moodle gives no date*, or the copy is another, it is fetched and read as before. A list of the class is still never kept (AUDIT 277), so
  there is none to give.
- *Nothing new is kept.* What is given is copied from the plan that has it to the plan that asks: it goes with each of them. `READ_AS`, raised when files
  are read another way, has them all read again.

**Measured** (`benchmarks/class_reading.py`: twelve public lectures, a made-up Moodle that answers at once). The first student of a class takes 40 to 60
seconds here, mostly the cutting of pictures; each one after 0.3, where it was 6 to 9; four students ask Moodle for 12 files, where they asked for 48.

**Rejected.** More readers at once: the same work, all together, on a small server. Reading for a class at night: the first evening is the one that
counts. Asking Moodle for each file's first bytes, to be surer it is the same: thirty times the questions, to learn what Moodle says already.

**Disclosed.** Whoever is first in a class still waits for it, about a minute a course here and longer on the server; students of other courses wait
behind them, for there is one queue. A file replaced with another of the same size at the same second, at the same address, would pass for the same.

## D349. Eight looks with a place of their own, in pairs, and a reel to draw one (2026-12-25)

(D354 took two of them away, Deep sea and Neon: six looks, and 139 to draw from.)

The owner: "i want more themes, propose them because it gets people hooked dopaminely by having such a slot machine behaviour in aesthetic terms".

**What was there.** Five themes by day and seven by night; only the Star look (D300) had drawings of its own, the others were colours. "Surprise
me" (D338) drew among 91 looks that were, most of them, the same page in another colour.

**Chosen.**
- *Five by day, three by night*: Sakura, Riviera, Matcha, Café, Snow; Aurora, Deep sea, Neon. Each has its ground, its ink and its colour, a scene in
  Today's header, a corner of the next step's card, faint marks on the page, and a shape for a course's mark (a flower, a sail, a leaf, a bean, a snow
  star, a diamond). All drawn by a rule with fixed seeds (`benchmarks/look_art.py`), so nothing is anyone else's.
- *The scene is Today's alone.* Measured at eleven widths, Today writes a title and one button on its header, always in the same places, and what is
  large stands clear of them; the other pages write whole lines there, so theirs is a quiet sky: the light, the hills or the sea, pale marks.
- *Whole looks in one tap*: six pairs, a day's and a night's that go together, above the two lists. A look taken alone brings its own colour too,
  unless the student has chosen one: the orange the app starts with is not a choice.
- *A reel*: "Draw another" rolls themes and colours by in two small windows and stops on the next, from 155 looks now. Only the windows move: a page
  that flashed through looks could hurt whoever is sensitive to flashes (WCAG 2.3.1). Still where motion is reduced.

**Measured.** Every text of nine pages against what is painted behind it, in the eight looks: none under what it needs
(`benchmarks/legible.mjs`); the owner's 7:1 on every button (D288) holds, with every accent on every theme (`tests/test_palette.py`). The style sheet
is 2.7 KB heavier to download, compressed; a look's four pictures, 9 to 33 KB (2 to 4 to download), are fetched by who wears it.

**Rejected.** A theme for a gift (D350): a look is also comfort for the eyes, and stays open to everyone. A season's look that goes away: something to
lose. PSL's colours or mark: not without its leave.

**Disclosed.** Seen in Chromium only, on a phone's size and three laptops'; not on an iPhone.

## D350. Spark's gifts: a box after some sessions, a surprise in each (2026-12-25)

The owner, in the same words: "slot machine behaviour in aesthetic terms, then let's add more rewards".

**Chosen.**
- *When*: after the first session timed with Focus, the third, the sixth, the tenth and so on, each a little further than the last. The session's end says
  a gift is there; the rewards page has the box, to open in a tap.
- *What*: one of fourteen things for the avatar (D351) the student does not have yet, drawn as the box opens: eight friends, a wizard's hat, a space
  helmet, star glasses, three places behind them. One tap puts it on; without an avatar, the maker opens with it.
- *What a slot machine has and this has not*: a gift is never empty, the next one is always announced, nothing comes twice, nothing is lost by staying
  away, nothing can be bought, and none of it is needed to study. What keeps a player at a machine is not knowing when it will pay; what is wanted here is
  a student glad to have finished a session, and then gone.
- Two more rings for the focus page, at 75 and 120 sessions, for whoever has the four.

**Rejected.** A chance at each opening of the app, with nothing most times: it rewards opening it, not studying. Rarer and commoner things, which make the
others worth less. A streak that a gift depends on: something to lose again.

**Disclosed.** The thresholds are choices. Whether gifts bring more sessions, or longer ones left running, is for the pilot to say. What was drawn is kept
in the plan, and goes with it.

## D351. The avatar's maker by pictures, and more to wear (2026-12-25)

The owner: "let's add more features to customise the avatars".

**What was there.** Ten kinds of shapes to choose by their names in words ("Mullet", "Bucket hat"), one long page of them.

**Chosen.**
- *Every choice drawn on the student's own face*, as it is saved, close to where the part is, in the colours checked now; what would hide it (a hat over
  the hair, dark glasses over the eyes) is left out of that drawing. One part at a time under the preview, by tabs, where the script runs; without it all
  of them one after another, as before.
- *More of them*: a friend beside the student and a place behind them, four cuts of hair, seven things on the head (a Santa's hat among them), four
  pairs of glasses, four kinds of clothes, two details, in the same ink. Fourteen come in Spark's gifts (D350).
- *Surprise me rolls* through seven faces, slower and slower, and stops on one, without another page; Save keeps it. A headscarf comes without a beard or a
  hat over it.

**Rejected.** An owl among the friends: another app's. Parts made from a photo: nothing is uploaded (D115).

**Disclosed.** The page is heavier than it was, about 390 KB of drawings, 38 KB to download. Seen in Chromium only.

## D352. The Christmas story, with the last days' news (2026-12-25)

The owner: "and then we update the christmas gifts with all the news".

**Chosen.** Two chapters more on What's new and on the page a student sends to a chat (D311, D313): who skipped lectures says which (D343, D344), as that
is what most need in the weeks before the January exams, and Spark's gifts with the avatar (D350, D351). The chapter on the look tells the eight new
ones (D349). Nine gifts to unwrap where there were seven, their screens from the app itself in the four languages (`benchmarks/news_shots.mjs`).

**Rejected.** An entry for each, which would also notify who has reminders on: the owner decides when the app speaks to a phone (D286).

## D353. The first minutes, counted: what new students bring, and why it is refused (2026-12-25)

The owner, before a message to a class: "I prefer to send it straight to the groups and have their feedback, whether they manage to start the app or
not". A poll says it of who answers; the Metrics page said how many had brought a timetable, not how many had tried.

**Chosen.** Each step of the first minutes is counted when it is taken and when it is refused: an account, a timetable by the system it came from (D333's
answers), a Moodle's key, a course read from Moodle. The reason is told by the sentence the student read, looked for among the app's own in their language, so
that the steps themselves are as they were; a sentence it does not know is "something else". A timetable with no class in it, or last semester's, is
taken, and counted as gone wrong. The owner's page has the last seven days, the commonest reason first.

**What is kept.** A day, a step, a system, a reason, a number: no plan, no address, no name, no hour. For sixty days. The privacy page says so.

**Rejected.** Keeping the address that was refused, which would say which university's system it was and is also somebody's own link. A line for each
student: where setting up stopped is on the owner's list already (D334). An outside service for errors: it would see students.

**Disclosed.** A count of refusals is not of students: one who tries four times counts four. Who leaves before trying is not in it.

## D354. Deep sea and Neon taken away (2026-12-25)

The owner, an hour after D349 went online: "i don't like abyss nor neon" (Deep sea is "Abisso" in Italian).

**Chosen.** Both looks out, with their drawings: eighteen themes instead of twenty, six of them with a place of their own, and 139 looks for Surprise me to
draw from. The two pairs they were in go on with a night of their colours: Sakura with Evening, Riviera with Star night. Who was wearing one sees Evening
from the next page and may choose again; a look drawn for the day is drawn anew. What's new shows Snow, Aurora, Sakura and Riviera.

**Rejected.** Leaving them to who had chosen them, out of the list: two looks to keep right on every page, for the hour they were there.

## D355. The to-do list as a note (2026-12-26)

The owner, with a picture of the page on their phone: "can we make the to-do lists as streamlined, frictionless, intuitive as possible, leveraging the
principle of creating something people are already acquainted to, like Notion to-do lists or iPhone notes, so that it feels effortless to switch onto
using our app's to-do list".

In that picture the lines' words were cut, each line said its course under a heading that said it, and had a bin and an arrow of its own; the field to write in
was over the list, with a row of keys to learn; and a card explained that nothing was due.

**Chosen.** What Notes, Reminders and Notion do, since a student's hands know it already:

- a round box, words that wrap, the next line written under the last one, in the same paper;
- Return in a line opens one under it, wherever the line is, and takes down the words after the caret; Backspace in an empty one takes it away and goes up; Tab
  makes a step; the arrows go from line to line. Each is seen at once and kept in the background; what the server answers is put in place line by line,
  so the line being written keeps its words and the keyboard, and one left half written is kept when the page is closed or the phone put away;
- on a phone a line is its box and its words. "Today", "Tomorrow", the bin and the rest come under the line tapped;
- a line ticked off stays a moment, struck through, and goes with those ticked after it, as in Reminders: the next one to tick is still under the finger;
- **a list copied from another app is pasted as it is**: boxes open or ticked, bullets, numbers, headings and steps are read by their marks, a day and hours in
  a line are planned as if typed, and one tap takes the whole list back. The empty page says so;
- a line rewritten with a day takes it, as a new one does; it was read only the first time.

The keys stay in a line under the list where there is a keyboard. The templates are folded once there is a list, and open when there is none. The card about
today shows when hours are due today. The table's columns (the owner's pick of 2026-11-25, D195) stay where the list has the room, from 680 px; under that the
day, the hours and the course are a small line under the words, without the course where the heading names it.

**Rejected.** An editor of one long text, as Notion's page is: a line here has a day, hours in the plan, a course and a box, and a mistake in a text would lose
them. Swiping a line to delete it, as in Reminders: a page that is also swept sideways to go back would do both. Importing from Notion with an account:
one more key to make, for what a copy does. A new entry in What's new: the owner decides when the app speaks to a phone (D286).

**Disclosed.** The page was written on in Chromium at phone and laptop size, with a slow line and with none, and in WebKitGTK, which has an iPhone's engine and
not its keyboard; nobody has tried it on an iPhone yet.

## D356. The first screens, for whoever opens the link (2026-12-26)

The owner, on the morning the link goes to the whole intake, with three screens of a laptop: /new, "perché non e' a schermo intero ed avvolgente?"; "aggiusta
solo un po' la grafica quando fai il piano"; "give the chance not to have a study session immediately, maybe a student that opens the message is not able to at
the moment"; "when opening it for the first time the theme should be automatic sky for system settings so light or dark".

**Chosen.**

- **/new and What's new fill the window at any width.** Each chapter is a band from edge to edge, as it was on a phone, and on a wide screen as high as the window
  up to 60 rem, larger letters and screens with it; its words and pictures stay in the middle 76 rem.
- **The first plan is drawn as a calendar.** Days above, today's date in a disc, hours beside with a line each, every box apart from the next. On a wide
  screen a box says its course and its hour, tinted as on the calendar; a phone's columns, 43 px, take the whole colour. The key names each course instead
  of a square of three colours, and an empty day off says "free". Letters no longer grow with the drawing: they were 22 px on a laptop.
- **"Not now" is an answer to "When do you start?"**, the last one, in sight without scrolling and with where the plan is kept; and the choice the page opens
  on is the plan's own next moment, not "Start now". Where nothing is planned today or tomorrow, the plan's next session is offered on its day (AUDIT 300).
- **A new plan starts on Sky by day and Night sky by night, as the device is set**, in the sky's own colour, as before D222; so do the pages without a plan and
  the ground under the icon. The look is kept with the plan as it begins: one from before today, with none chosen, stays on Spark, Evening and orange,
  since a look does not change by itself.

**Rejected.** Taking the promise away (D227): who can start is asked to, and one tap declines it. Asking for reminders on "Not now": the question comes after the first
session (D309), when there is one to be reminded of; the calendar and Settings have it before. Moving everybody to the sky: a look chosen by use is a choice too.

**Disclosed.** Looked at in Chromium at 393, 900, 1280, 1440 and 2000 px, light and dark. The pictures of the first plan on /new are taken again; those on the
front page still show the notebook's look, which a student may choose.

---

## D357. The plan before the account (2026-12-26)

The owner, a few hours after the link went to a group of students: "ok nessuno si iscrive per ora...". Asked whether to put the plan before the account:
"Sì, prima il piano".

D94 had put the account first, by the owner's choice. Walked again as a newcomer on a phone, "Plan my exams" on the invitation opened a form for an e-mail and a
password of twelve characters, and after it a timetable to fetch from another site: nothing of the app had been seen by then. And in the last week of December a
school's calendar can be empty, which ended the way in (AUDIT 303).

**Chosen.**

- **The exams first, and nothing else.** /start asks which exams, a name and a day each, and "See my plan" shows it. Three taps from the front page, none for
  an account; it took six, with the timetable's file already in hand (`benchmarks/screen_load.mjs`, run on the app before and after). The timetable is under
  it, by the ways of D333, and can come any time after; a class's link brings its courses' names, each waiting for its day.
- **The plan is theirs at once, a guest's.** The server makes an account without an address ("guest:" and a random id where the e-mail goes, and no password,
  so nothing typed opens it), and the browser gets the cookie of whoever is signed in. A plan not saved keeps D94's rule: its address alone opens nothing.
- **Saved once it has been seen.** After "I like it", an e-mail and a password, by D94's rules, make that account theirs, in place. An address whose account
  never made a plan takes this one, with its password, there or by signing in; one with a plan keeps its own. "Look around first" opens the whole app; a line
  on each page says the day the plan goes, and leads there. A passkey or a recovery code keeps it as well.
- **Not saved, it goes 7 days after it was last opened**, where a saved one goes after 12 months (D36): what nobody can come back to is not kept of a student.
- **A first plan to believe.** With no class known, every session was at eight in the morning, New Year's Day included: such a plan starts its day at ten, until
  the student says otherwise. Its day of rest is given up when it leaves nothing before the exams, as on a Saturday with an exam on Monday.
- **How many times the pages before a plan are opened is counted**: the invitation, the front page, the first question, by day, beside the counts of D353, to
  tell a message nobody taps from a page nobody passes. An opening is a browser asking for the page: not a chat's preview, not a page fetched ahead, not
  whoever is signed in; and nothing says whose. The privacy page and the terms say what is new here.

**Rejected.** Keeping the plan in the browser until there is an account: the planner is the server's, and every page would be two. A plan open to whoever has its
address until it is saved: a picture of the screen would give it away. The e-mail alone, with a link to sign in: a link lost in the spam is a plan lost.
A made-up plan to look at: the demo is that, and it is nobody's. Counting people instead of openings: it takes something that recognises a person.

**Disclosed.** Walked in Chromium at 393 px in three languages and at 1280 px. Whether more students start, the counts will say: none was asked.

---

## D358. A session kept in sight over the other apps (2026-12-26)

The owner: "can we allow repetita to be a pip when on focus in order to swap onto apps like chatgpt for studying and pdf readers?"

The session went on already while the student was in another app (D236), and out of sight: to know where one was, one came back to the page, and the time
spent reading a PDF was said to be time away from it (D17).

**Chosen.**

- **"Keep in sight", at the top of a running session.** On a computer it opens a small window that stays above every other one (Document
  Picture-in-Picture: Chrome and Edge since 116, Firefox since 151): the place, moving, the clock, what comes next, the step to tick, and the page's
  keys. Made smaller it says less, down to the clock and Pause. Its keys press the page's own, so nothing of a session is decided in two places; Finish
  brings the page back to the front.
- **In sight, the student is here.** The clock and the heartbeats go by the small window's timers, since a browser slows those of a page nobody sees
  down to one a minute. An hour on a PDF with the window open is an hour of the session, with no time away in it.
- **One tap.** What the tools open to study with, a file of the course or one's own ChatGPT, Claude or Gemini (D238), brings the window with it. Closed
  while in another app, it comes back only if asked for.
- **Safari and Android have a video in its place**, the one thing their browsers keep above the others: the same place and clock, drawn once a second;
  the browser's pause key on it is the session's.
- **An app opened from an iPhone's home screen may have neither** (WebKit bug 303885, open). There the phone's music controls, which stay over any other
  app while a sound is heard, now have the course, the place's picture and how far through the session is; their pause is the session's too. They had the
  sound's name, and the place in its loop.
- **In Safari on an iPhone the video is the owner's to try first**, as the shield's steps were (D321): whether its clock goes on once Safari itself is out
  of sight we found written nowhere, and a clock that stands still is worse than none.

**Rejected.** A window opened with `window.open`: the next app covers it. One that opens by itself as the page is left: a thing that jumps over one's work
unasked, which browsers allow only to calls and players. An app to install on the computer: a download, for a clock. The iPhone's own timer, started by a
shortcut: it would be in the island without any sound, but it is one more shortcut to install, when the shield's is not out yet.

**Disclosed.** Tried in Chromium alone, with the page told that it is hidden (`benchmarks/float_window.mjs`), and looked at from 240 × 300 to 560 × 340: not
in Firefox, in Safari, on Android or on an iPhone.

---

## D359. A course kept out when its teacher asks (2026-12-26)

The owner, about to write to the teachers of their university: "maybe i can send an email to all professors". Asked whether they wanted a button to take a
course away if whoever teaches it asked: "Costruisci il tasto".

A student's own key reads the files of the courses they linked (D208), and what is made of them is the whole class's (D263, D348). A teacher had no way to
say no but to write, and the owner none to answer but to change the server by hand.

**Chosen.**

- **One button, the owner's.** Under Courses, in the review and in the dashboard inside the app, the course's address on Moodle is looked up (or one of the
  owner's own courses is tapped), and the page says what is held of it, in totals: students, files read, pieces cut, what was made for the class. "Keep this
  course out" does it for everybody at once; "Let it back" undoes it, and the course is read again as if for the first time.
- **By the course's page on Moodle**, its site and its number, and not by its name, which every student writes their own way and two universities can share.
  It can be done before any student links it.
- **What was taken goes, what is the student's stays.** Gone for every student: the text of its files, the pieces and pictures cut from them, the plan by
  week, the topics read from them, the links, the class's deck and all that the models made of them. Kept: their sessions, notes, topics typed by hand,
  documents and links they added themselves, and the cards already in their own decks.
- **It is not read again**: neither by a tap, nor by the server's hourly look, nor from the course's page saved by hand; a reading under way when the button
  is pressed leaves nothing behind. Moodle is not even asked.
- **The student is told why**, in their language and as what it is, not as a failure, with the two ways on: write its topics, or go by the lectures of the
  timetable. No button that would only refuse them.
- **The privacy page tells a teacher** where to write, and what happens then.

**The page is inside the app too**, where D317 had left behind the review key whatever acts on a student: this acts on a course, is undone with a tap, and a
teacher's message is answered from wherever the owner is.

**Rejected.** A form for teachers to press it themselves: the app cannot tell a teacher from anybody else, and a course would be taken from a class by a
stranger. Deleting the cards in the students' decks: they are studied, edited and mixed with their own, and FSRS holds weeks of answers on them. Hiding the
course without deleting: what was asked is that the files not be used.

**Disclosed.** docs/LIMITS.md says what the button cannot reach. No teacher has asked yet.

---

## D360. The games' questions by the strongest model, from the whole lecture (2026-12-26)

The owner, after playing: "comunque le "mix&match", "true or false", "quiz" ecc escono male come è possibile visto che usiamo opus 5.5".

Because Opus 5.5 wrote almost none of them. For each course it wrote the latest week's quiz (D271, D289); all the rest of Quiz, Mix, True or false and Match
was cut from the slides by rules (D346), or was a card with three other cards' answers drawn at random. On public lectures the rules asked what "BART" is and
gave "A Bayesian Method", which is the title of its slide. And what the model did write, it wrote from each file's first 12,000 characters, the pages a plan keeps
(AUDIT 306): the title, the outline and the introduction.

**Chosen.**

- **One lecture, one call, all of its text.** The class's model (D270) reads a lecture to its end and writes what the four games of words need: ten questions
  with three wrong answers that a student who half understood would give, each with its why; ten sentences, half of them false for one precise reason; eight
  notions with what tells them apart; eight sentences without the piece that carries the idea. It is told what is worth asking (when a result holds and what
  breaks without a condition, why a step works, what sets two notions apart) and what is not (who, when, the name of an example, what a picture shows), and that
  each item stands on its own (`cps/questions.py`).
- **What comes back is looked at before it is kept**: an item with an answer missing or twice, half a formula, a right answer told by its length, "None of
  these", or a question that points at the slide, is dropped.
- **Once for everybody who has the lecture**, by the digest of its text: a classmate is given them with AI on or off, and the second to play costs nothing.
- **When somebody first plays on it.** The latest week's lectures are written as they are read, within the share of the cap that is for this; any other as its
  game is opened: "Writing the questions of «Lecture 5»", and they open by themselves. The page asks once it is on screen, so a page fetched ahead asks for
  nothing; two who open it together wait for one call. While one lecture is written, a round on the others can be played.
- **What to play on, in one list**: all the lectures so far, one of them, one still to come, or one's own flashcards. A card's wrong answers are now the ones that
  could pass for its own, a formula among formulas, and no longer any three.
- **No rule writes a question any more.** Without a model, or with AI off and nothing written yet, the page says so, and turns AI on in one tap. The rules of D346
  stay for Pictures: its lines of time and its branches.
- **Files are read to their end**, to 300 pages and 400,000 characters: in some courses one PDF holds the whole semester. The text is kept once for everybody
  who has the file, and the cards and the summary of a week are made from the whole of its files too. A course read before is read again, once, as a game is
  opened or on the server's look; its plan stays as it is, and the page says what is being done.

**What it costs.** For 26 public slide decks a call is at most 0.30 $ and about 0.10 $ (`benchmarks/lecture_pieces.py --read`, at the prices and the assumptions
`syllabus_cost.py` states); a course of 12 lectures at most 3.54 $, once for its class, and a course's week, with its summary and cards, at most 0.933 $
(`benchmarks/class_pipeline.py`). The month's cap is the owner's, 10 $ unless set, which is 34 lectures at the most a lecture can cost, with nothing else made.
The page on what AI costs says how many lectures wait and about what they would come to.

**Rejected.** Better rules: they tell what a line looks like, not whether it is worth knowing. A cheaper model, at half the price: the quality was the complaint,
and a class pays once; `CPS_AI_CLASS_MODEL` changes it. Writing every lecture of every course as it is read: most would be paid for and never played. Keeping the
rules' questions until the model's are there: they are what came out badly. A second call to check the first, as cards have (D138): twice the price, before
one real question has been seen; "No use as a question" drops one, and is counted.

**Disclosed.** The real model has not written one yet: its key is on the server alone. The pages were tried with a set written by hand on one public lecture, in
Chromium at 393 and 1280 px, by day and by night, in English and Italian.

---

## D361. The public pages can be found with a search engine (2026-12-26)

The owner, asked whether the front page should be found on Google: "Mettila su Google". Every page had asked search engines not to list it since the first
hosted version, so whoever heard of the app and looked for it found nothing.

**Chosen.**

- **Four pages may be listed**: the front page, the first question, What's new and the guide to bring the timetable and Moodle, as a stranger reads them. Each says
  its own address and the same page's in the other languages (canonical, `hreflang`); `/robots.txt` and `/sitemap.xml` say where they are, as the front page has no
  link to the other three.
- **Everything else still says not to**, on the page and in its header: plans, shared sessions, the links of a class, a group or a room, the account's pages, the
  owner's; and these same four with a class's code in the address, or in a browser that is signed in. A new page says no unless it is added to the list
  (`IN_SEARCH`).
- **Only on the app's own public address** (`CPS_BASE_URL`): a demo and a server at home stay out.
- **The front page's title**, which is the link a search engine shows, says what the app is: "a study planner for your exams". It was "your timetable, your deadlines,
  your week", which says it to no one who does not know it yet.

**Rejected.** The privacy page and the terms, though public: the owner's name and e-mail are on them, and a search for the name would find them there. Shutting the
plans in `/robots.txt`: a page shut there can still be listed from a link to it, by its address, which for a plan without an account is its key, and its own line asking
not to be is never read (Google's documentation, <https://developers.google.com/search/docs/crawling-indexing/block-indexing>, read on 2026-12-26).

**Disclosed.** This lets a search engine list the pages; it does not make one come. Google says a few days to a few weeks once asked, and promises nothing. Asking is
for the owner, in Search Console, with their own account.

---

## D362. The courses by their exams, and the sidebar's rows from Settings (2026-12-27)

The owner, of two screenshots of the laptop's sidebar: "sort by deadline" (the course with an exam in 13 days came last) and "toggle from settings" (the nine rows
under You).

**Chosen.**

- **The courses come in the order of their exams**, the soonest first, in the sidebar, on Courses and in its semester. A course whose exam is over, or that has none, comes
  after them, in the order it was added. The sidebar lists eight, now the eight soonest. A course's number in its address is still its place in the plan.
- **Each row under You is shown or hidden from Settings**, in Language and appearance, by a tap that saves itself. Settings is not one of them: it is where the others come
  back. The owner's Dashboard is offered to the owner alone.
- **Hidden is not gone**: every one of those pages is still reached from You, or from Settings.

**Rejected.** Sorting by hand, by dragging: an order to keep up, where the one that matters is known. Fewer rows for everybody by default: the owner asked to choose.

---

## D363. Italy's universities, first part: the way in (2026-12-27)

The owner: "dobbiamo estenderla alle universita' italiane". The plan is already anyone's (invariant 13); what stopped a student in Italy was the way in. The list
of universities had theirs in English, so that "Padova" found nothing; its Moodle was looked for at addresses that several do not use; and the question "Where is
your timetable?" had the steps of French systems, while the sites that show a timetable in Italy seldom show a calendar to copy.

**Chosen.**

- **Each university by the name it goes by**, ninety-nine of them (`data/universities-it.tsv`), found by its other names too: in full, for short, its city, the English
  one. Whoever had chosen an English name is moved to the new one, with the topics they shared, so that one class stays one class. Eight have a Moodle where the usual
  addresses miss it: that one is tried first.
- **The page is enough.** What every student has is the page their timetable is on, and its address in the browser's bar. Three systems are told from it
  (`cps/timetables.py`): EasyStaff's portals ("Portale Studenti", "Agenda Web"), which several universities use, whose page has a calendar beside it at the same
  address written another way, asked for the whole year and not for the week the page is open on; the courses of the University of Bologna; and Cineca's University Planner. The plan goes on following it, as it does any link. The last
  two are read at most once in three hours for everyone who gives the same page, and a teacher's name in what they answer is not kept.
- **One answer, "A university in Italy"**, not one for each system: a student knows their university, not who made its software. It comes first in Italian and
  where the device's clock is Italy's, after the French ones elsewhere.
- **Titles as they are written there**: AUDIT 309.

**Rejected.** A list of courses with the address of each one's timetable: thousands, to be mended every year, when the right one is on the student's screen. Reading any
university's page by what it looks like: each is another, and changes. Trying the three on real pages now: no university has been asked whether a program may, and a
student who pastes their own page is the use it is made for.

**Disclosed.** None of the three has been tried on a real page. What they answer was read on 2026-12-27 in the code of open-source projects that use them:
<https://github.com/raffaelecalza/unimi-calendar> and <https://github.com/fgaz/unitncal> (EasyStaff), <https://github.com/cartabinaria/unibo-go> (Bologna),
<https://github.com/UniPi-Orari/api-wrapper> (University Planner; its own page says that it may no longer work); the tests answer in that shape. A page that has changed says
so to the student, and is counted for the owner under its own reason. On the public pages of Sapienza, the Politecnico di Milano and the Politecnico di Torino no calendar to
copy was found: half-days, or the exams typed. An Italian timetable has no exams in it: its courses are offered, and the student gives each one's day. An exam there
is held on several days of a session, the "appelli", and the student chooses one: a plan knows one day for each exam, and that is for the next part.

---

## D364. Neurons, by day and by night, and a night for each look (2026-12-27)

The owner, with a picture of the dark themes: "improve the theme neurons and create it both light and dark, then i want dark themes for coffee matcha sakura
seaside".

**Chosen.**

- **Neurons is a look of the app.** There was none: neurons were the front page's ground (D58) and the picture of an answer (D330). It is drawn as those of an answer are,
  with a pen, after Ramón y Cajal: a cell whose arms wander, thin out and fork, a sheathed axon to the next one, and gold where a signal is. Teal ink on
  paper by day, pale ink on violet by night.
- **Sakura, Riviera, Matcha and Café each have their own night**, the same place some hours later: paper lanterns in the branch, the moon and a village on
  the sea, fireflies over the tea, a cup under a string of lights. In one tap each comes with its own; until now they borrowed Evening, Star night, Aurora and Dim.
- **Whoever wears a pair keeps it**: a look is changed by its student alone. Surprise me draws from 187 looks.

**Rejected.** The day's drawings darkened: petals and sails on a dark ground lose what they are lit by. A picture from a photograph: heavier, and not the app's hand.

**Disclosed.** Contrast is held by the tests of every theme (`tests/test_palette.py`) and was measured on nine pages at a phone's size, in Chromium: no text under what
it needs (`benchmarks/legible.mjs`).

---

## D365. The front page redone: ask first, then say why it can be believed (2026-12-27)

The owner: "we should restyle the landing page according to our latest updates focusing on interpretability and trustworthiness as well as impeccable ux and ui";
and, with the counts of those days, "conversion rate così così, dobbiamo renderlo ancora più veloce?".

The page of D188, D191, D203 and D205 told the app in eight questions, with eleven scenes that played: 16,505 px at a phone's size, more than nineteen of its
screens, in the colours of before. What it asked for came after a tap and a second page. And what makes the app worth believing was near its end, among points and badges.

**Chosen.**

- **The exams are asked on the first screen.** The form is the first question's own (D357), and its answer is the plan: one page and one tap fewer. The timetable's
  ways are at the page's end, and Sign in is on the first screen too.
- **Every session says why it is there.** One session as the app explains it (D298), with the model's own numbers beside the four things it says: why today, what it buys, why at that
  hour, and what it cannot know.
- **What is proven, and what is not**, side by side: testing oneself and spreading study out, each with its source; and that Repetita raises marks, which nobody has
  measured. The curve of three ways to prepare stays, called what it is, an estimate.
- **Your data, in plain words**: what is asked for, who sees it, when AI is sent something, how long it is kept. Four lines, and the notice for the rest.
- **Two things to try**, neither with a script: a day taken off the week, which the planner had worked out, and a question of the kind the games ask. The neuron to tap stays (D314).
- **It wears Neurons** (D364), by day and by night, with a ground drawn for it (`look_art.py`'s `front`), and so does its picture of the app. A new plan still starts on the sky (D356).
- **Still, but for the curve's lines.** It is 8,632 px at a phone's size in English, 10.1 screens, its forms included.

**Rejected.** A page of the first question alone: it is there already, /start, and says nothing to who asks what this is. Quotes from students, a count of them, a mark to
expect: there are none to show. A day filled in for whoever has not typed one: it would be a plan for a date nobody gave. Keeping the scenes under a fold: a second page to look after, for whoever opens it.

**Disclosed.** Looked at in Chromium only, at 393 and 1280 px, by day and by night, in four languages. Whether more visitors start, the counts of D357 will say: the first question is
now on the front page, so its own opens will fall for that reason alone. They count opens, not people.

---

## D366. The front page alive: follow the spark (2026-12-27)

The owner, an hour after D365 went live: "the new landing page is so boring tho it needs to be as captivating as the prior one !!!! even more!!! animations,
images, sounds, effects to frame the super features of our app".

**Chosen.** One thread through the page instead of a scene here and there: the signal a neuron sends, which is what the app is about.

- **The first screen fires.** Neurons drawn with a pen on a canvas (`net.js`): the signal runs out along the arms in gold and down an axon to the next cell, by
  itself now and then and wherever the page is touched. The phone beside the exams goes through six of the app's screens. The exams stay where D365 put them.
- **An axon goes down the page**, lit as far as it has been read, and each band it reaches does something of the app's, once, and then is the visitor's:
  a lecture in the memory that takes light at each tap; a week whose sessions fall into their gaps, then fly to others when Tuesday is taken off; four
  questions as the games ask them, with points; the seven places of a focus session, as wide as the window, from the sunset to the night; a classmate to
  join, and the league climbed; a week's streak, its missed day repaired.
- **The looks are tried on the page itself**, all of it, and the plan made there starts with the one worn.
- **Sound, off until asked for**, by a button always in reach: notes made by the browser, all in one scale, so that anything touched in any order goes together.
  Each place has its own recording, by its own button (D326).
- **What D365 was for is kept**, after them: why a session is there, what is proven and what is not, what is kept of a student.
- **A style sheet of its own**, `front.css`, which no other page loads.

**Rejected.** The scenes of D203 back as they were: eleven films to watch, where these are to be touched. Sound from the first tap: whoever opens a link in a lecture hall has
not asked for it. A video: heavy, in one language and one mode, and nothing in it answers. A 3D library: hundreds of kilobytes for what a canvas draws.

**Disclosed.** Longer again: 14.4 screens at a phone's size in English against D365's 10.1; the exams are on the first one. Without a script, or with motion reduced, every part stands
complete. Neurons and phone come to rest by themselves. Played through in Chromium at 393 and 1280 px, by day and by night, in four languages; on an iPhone, neither
seen nor heard. Whether it brings more students to begin, the counts of D357 will say.

---

## D367. The signal goes by itself, and a fire with the number in it (2026-12-27)

The owner, of D366 on their iPhone: the neuron moves in jerks, "e la streak ha la fiamma che copre i numeri, facciamo meglio".

**Chosen.** *The signal* leaves a band's neuron as the band is reached, goes down the axon at its own pace with a tail of light, leaves it lit, and wakes the next neuron
if that is in sight; while the band is read another goes by now and then, four times. It followed the scroll before, which a phone cannot do smoothly (AUDIT 312).
*The streak's fire* is a drawing of our own, three tongues one inside the other, the number in the pale one; number and fire grow together. Each day sends its light up to
it, the missed one makes it shrink, the repair makes it flare; the days wear the same shape, small.

**Rejected.** The scroll itself as the clock (`animation-timeline: view()`): iPhones have had it only since iOS 26, and a browser may still work it out on the page's own thread.
Fewer neurons, painted as before: still in jerks. The icon's flame made larger, the number under its hook: a line drawn for 24 pixels, with no room for a number.

**Disclosed.** How far the page has been read is no longer told by the axon, only which parts have been reached. Looked at in Chromium at 393 and 1280 px, by day and by night.

---

## D368. Whoever may write, somebody writes (2026-12-27)

The owner, before a lecture whose questions were put off to the next day: "the flash card pipeline doesn't work so either we find an open model so we don't care about how much
we spend and we keep producing [...] or else we need to perfect this paramount pipeline, because it's kind of what the whole app is based on, apart from the planning. So we need to make
1000% sure that it works, and it is within cap costs."

**Chosen.** Two writers instead of one and a closed door.

- **The strongest model writes while it may** (Opus 5.5, D270): eight lectures a day for one student, and three quarters of the month's cap for all it does.
- **Then the small one** (Haiku 5.5, at a fortieth of the price), also when the strongest gave nothing usable. A quarter of the cap is kept for it and for what
  is as cheap, so no stronger call can take its place away. At the most a lecture can cost it is 0.024 $, its check included: the quarter of 10 $ pays for 105 of the longest lectures
  if nothing else uses it (`tests/test_writers_ladder.py`).
- **What the small one writes is answered again**, by a second call that is given the lecture and the questions but not which answer was meant. What it does not answer as it was
  meant is dropped: a wrong key, two right answers, a sentence that can be read both ways.
- **The same ladder for a week's summary and flashcards**, asked for or made on their own, which used to wait for the next month past half the cap.
- **The cap still holds**, for every call, at the most it can cost. When all of it is used the page says so, as before.
- **The owner compares them** on a lecture of their own, from the dashboard: each model's questions under a letter, its name, price and time one tap away.

**Rejected.** An open model: the cheapest found on 2026-12-24 costs no less than Haiku 5.5 does, and brings another company that reads the lectures, another key and another contract; on our own server
one good enough took 8 to 12 minutes a short lecture (2026-12-11). The small model for everything: its flashcards were the owner's complaint once (D101), and nobody
has compared them since. A higher cap: it is the owner's money, and only moves the door. Writing every lecture ahead at night by the batch, at half the price: most are never played (D360).

**Disclosed.** No real model was asked here: the ladder was tried with stand-ins, and what Haiku 5.5's questions are worth is for the owner's comparison to say. A check by the model that wrote them
can miss what it does not know. A lecture the small one wrote stays as it wrote it.

---

## D369. Made when somebody asks, for the whole class (2026-12-27)

The owner: "can't the student start with no flash cards nor games and only create the ones they need then they are sent to their class (recognised by where they study and
program and year as well as the calendar matching exactly) so once they are created then they are shared by the class"; their yes to the proposal.

**Chosen.**

- **Nothing is made by itself.** Since D260 the server made the latest week's summary and flashcards as it read a course, and since D360 its lectures' questions, wanted or not: the
  month's AI went to courses nobody was studying, and decks filled with cards nobody had asked for. Reading a course still makes its plan by week, which the timetable needs.
- **A button on each week with files**, past ones too: "Create summary and flashcards". Without a yes to AI it says so and asks for it in the same tap. The page follows the making and
  shows it by itself. In the games, a lecture's questions are written when it is chosen, no longer as "All the lectures so far" is opened or while another round is played; the
  list says which are ready and which are to create.
- **The class has it at once.** Everybody whose course has one of the same files is offered what was made, with no call: the summary is on their page, the cards wait for a tap, "Take the class's
  14 flashcards", so that nobody's deck fills by itself. Who joins later is offered it as their files are read. Their phones say "A classmate had a week's summary and flashcards made", or
  that a lecture's questions are ready, within the day's few notifications (D295); never the phone of who asked, and never who it was.
- **Files that changed** since are said: "make them again".

**Rejected.** Cards put in every classmate's deck as they are made: a student who joins in December would find a semester of them due. Making ahead what an exam is near for: it is the same guess, dearer.

**Disclosed.** A class is still known by its files: the timetable, the programme and the year, the owner's way for who has no Moodle, come next. The first to ask waits a minute or two; before, the
latest week was often there already. A class of 30 costs what it did, once somebody has asked for everything (`benchmarks/class_pipeline.py`: 1.868 $ at the most for two courses' week).

## D370. What was studied counts, where it was studied (2026-12-30)

The owner, after a day of one course where the plan had two others: "the calendar should update and show the sessions i have worked instead and re-plan accordingly".

**Chosen.**

- **A session timed on a course of the student's own choosing is work the plan had ahead.** At Finish it becomes the next session the plan has of that course, today's first or one of the next seven days;
  the one whose topic the session's aim names, when it names one. That session is moved to when the work was done, its old time is free again and the plan is made again at once. A
  self-test moved so still asks how much came back: the plan never guesses it.
- **Two thirds of its length** are enough, and the minutes of one day on one course add up: three times forty minutes are not three times nothing.
- **What it took the place of** is planned again: a session of another course that the work covered half of, and of which the student has said nothing, is said skipped.
- **The page of the session's end says all of it**, in two lines, with one tap for "It was something else": the diary keeps the hour, the plan has its session ahead again.
- **The calendar shows every session timed**, those the plan has nothing of too, with a tick and a dotted edge.

**Rejected.** Asking which session it was before starting: a question more, at the moment that must have none. Counting it only as time: the plan would then ask for the same work again tomorrow.

**Disclosed.** Nothing checks that the topic studied is the topic the plan moved; the student's words choose it when they name it, and the tap undoes it. The two thirds and the seven days are choices, not
results. A session the student pinned to its time is never moved so, nor one written by hand, whose hour is not known.

## D371. Lunch for a day, for a holiday, or none (2026-12-30)

The owner: "maybe i want to change lunch for today, or for a week of holidays but there is no option to delete". Lunch was one time for every day. Tapped on the calendar it now asks for which
days: that one, from it until another, or every day; and "No lunch" takes it away from them. Dragged, it moves on that day alone, and the line that says so offers every day in a tap. Kept by
date, forgotten once past. **Rejected:** lunch as a busy time like the others, repeated by hand: every other place that reads the student's day would have had to look for it.

## D372. Long notes read to their end (2026-12-30)

The owner, with 62 pages of notes: "it makes good cards but it stops at 60k characters". Notes are read up to 300,000 characters. The model reads them a part of about 45,000 at a time, cut before a heading
where there is one, all at once so that the page does not wait longer; each part's cards are checked against that part (D138). The first is written by the student's model, the others by the
small one (D368), twenty times cheaper than Sonnet. **Rejected:** the student's model for all of it: one student's semester would take as much of the month as several classes' weeks. **Disclosed:** a student's day of
calls counts the first part alone; the month's cap counts them all, and past it the cards are those of the parts read so far.

## D373. Room to explain, and mathematics to do it with (2026-12-30)

The owner: "we need the option to write for longer in 'in simple words' as well as having mathematical calculator to write". "In simple words" takes 5,000 characters, not 400, the notes for oneself 3,000 and an
explanation for the community 5,000; each has the flashcards' keys of formulas and their preview (D291), and a post draws its formulas. A long one is folded in the feed, "Read all" opens it. The
summary of a week is asked for in one shape whatever the course: five to eight points, each the idea's name and what it says, then four to eight terms. **Disclosed:** the summaries made before keep the
shape they had.

## D374. A conversation with Spark (2026-12-30)

The owner, of the coach's page: "it freezes for the time it writes the answer whereas it should feel more dynamic and alive like a real chatbot and also it answers with our rules but i want to embed an llm here".
They said yes on 27 December to building it on Haiku first.

**Chosen.**

- **The answer is shown as the model writes it**, drawn: formulas, lists, programs; a formula or a bold word once it is whole. The question stays above it, Stop ends it, and the page never waits still.
- **Spark opens over every page and knows which.** On a lecture it has the lecture's own text, on a session its week's files, on Today the next exam; "this" is what is on the screen. It is told the exams, the topics
  least likely to be recalled and the sessions of ten days; never the timetable's other events, a place, a note or a classmate.
- **A tutor, not the tips read aloud.** It explains from the course's files, says when something is not in them, and for an exercise gives the idea and the next step before the solution: a chatbot with no such guard
  raised the grades of practice and lowered those of the exam, one told to guide did not [ref:bastani2025]. How to study still rests on the tips, each with its evidence one tap away.
- **It does things**, when asked: questions to tap one after the other, flashcards to add, a session moved, a line on the to-do, each of the last two with Undo; what the plan refuses is said in the plan's words.
- **Thirty answers a day** for everyone, not five: the longest costs at most 0.0082 USD and one to a line 0.0028 (`benchmarks/syllabus_cost.py`; 0.0074 and 0.0020 before D383). After them, with AI off or the model down, the tips answer and it says why.
- **Kept on the device alone**, and sent again with the next message; the server keeps neither side of it. AI is asked for in the conversation, with what is sent, the first time it is needed.
- **It speaks first, seldom**: on Today, once a day, when an exam is three days away or less.

**Rejected.** A second call after each act, so that the model may comment on it: twice the wait and the cost to say what the page shows. An open model: weighed and left in D368, for its price, another company that reads the lectures, and what our
server can run. A rule that reads the answer before it is shown, as the coach had: nothing could then be shown until the end.

**Disclosed.** Tried with a stand-in only: no real answer of Haiku's has been read. The privacy page and Settings say what is sent.

## D375. The student's headquarters (2026-12-30)

The owner, preparing for exams: "I have my mental tabs thinking, okay, I'm halfway through this, I'm halfway through that, I made the deck for this, I need to read the PDF for that, I want to have this in the
app [...] like in a Notion style, where a student can create pages and can track the progress on these". They approved a page for each exam and project, with its pieces, notes, files, sessions and progress, an exam's
filled by the course.

**Chosen.**

- **One place with everything being prepared**, the nearest first: each exam and project with the days left, a ring that says how far it is, and its next pieces. On Today the same in a row to sweep, for what is
  due in thirty days; on a laptop a place of its own in the column; from the to-do list, its first view.
- **A project is one line**: "Biology presentation 12 May" gives its name, its day, its course and its kind, and the page opens with that kind's usual pieces (a presentation's end with a rehearsal and the questions
  that may come), each to change or take away. An empty page would ask for a plan before giving one.
- **An exam's page is there by itself**: its weeks of lectures are its pieces, done once a self-test of theirs is, as on the course's page; with the forecast for the day of the exam and the next sessions.
- **How far a piece is, in quarters**, tapped where it is as the stars of a review are given, also from the first page. The last quarter ticks it. "Halfway" is what the owner said, and a box says only yes or no.
- **The lines are the to-do list's own** (D195, D355): written, pasted, ticked and dragged the same way. "Slides 4 h" is for the page's day, and the plan finds its time. What has no day stays on its page: neither
  the list nor Today is crowded by it.
- **The whole is counted plainly**: every piece one, every week one; never 100 % with something left. A project's day is on the calendar and opens its page; moved, it takes with it the pieces that were for it.
- **Put away when done, and deleted only from there**: two taps where a confirmation would have been.

**Rejected.** Free pages as Notion's, with blocks of every kind: a page to design is work that is not studying, and nothing in it could be planned. A percentage typed by hand for the whole: it says how one feels,
and does not say what is left. Weighing the pieces by their hours: most have none written.

**Disclosed.** Files are links written in a line, or the course's own from Moodle: none is uploaded to a project's page. How far a piece is does not shorten the hours the plan keeps for it; ticking it does. The
pages are the student's alone: a project is not shared with who works on it yet.

## D376 What was studied is shared as a run is: one card, whose picture only that session could draw

**Status:** accepted (2026-12-30). **Asked by the owner:** "we NEED to make SHARING ON SOCIAL MEDIA masterpiece aesthetics subtle awarding [...] like in strava like a user needs to feel like publishing how long they
could focus for is in itself an achievement to share with such aesthetics that don't make them seem cringe but rather driven determined".

What people share of a run is its map: a shape nobody chose, that only that run could draw, with three figures under it and no praise. A study session had nothing like it, and "Show off" offered ten cards in as many
styles, with a name that made one look as if they were.

**Decision.**

- **The trace**: a neuron grown from the minutes, a segment for each (for each 2, 3... past 520 of them), and a light for each thing recalled. The same session always grows the same neuron, from its own number; a day has a side
  for each session, a week for each day studied, a course for each week. It is drawn, not measured: only its length and its lights say something, and the page says what.
- **One card, four subjects**: the last session, its day, its week, and each course studied two hours or more, the nearest exam first. A name, a day, three figures out of those there are, the app's name small. No sentence speaks for
  the student.
- **The award is quiet**: one line in gold, only when it is true, for the longest session and the best week, once there are two others to be longer or better than; or the days left before the exam.
- **Four grounds**: dark, paper, the student's own photo, and none, a sticker to paste over a photo in a story, as Strava's is. Five colours, a story's shape or a post's, kept for the next time.
- **It grows at the end of each session**, where the effort was just made, and the button under it opens the device's own share sheet at once.
- **Called "Share"** where it was "Show off". The older cards (the day's recap, the scenes, the streak, the rank, the league, WhatsApp's link) stay under "More cards", closed.
- **Drawn on the device**, on a canvas and in the app's own lettering, which the pictures the server draws cannot use. Neither the picture nor a photo is sent to the server.

**Rejected.** A curve or a ring of the minutes: every session of an hour looks the same. The app's own Spark on the card: dear in the app, childish on a story. Percentiles among students ("top 5 %"): there are too few of them, and it
makes of a card a comparison. Posting to Instagram for the student: it needs their account; the share sheet has them all.

**Disclosed.** The figures are the app's: minutes timed or written by hand (these are called study, not focus), and recalled is the student's own answer. "Copy" is there only where the browser lets a page copy a picture. Instagram's own
way of putting a sticker straight into a story is for apps from a store: here it is copied and pasted.

## D377 Before the timer: what to finish, how, and a minute to arrive

**Status:** accepted (2026-12-30). **Asked by the owner:** a task before the focus that gathers all of a student's attention on what they study: "before starting the timer: what do they want to
accomplish in this session? how? breathing or focus exercises to get in the attention mood"; and insights "about their focus, progress, intentions" to unlock.

An aim could already be given (D178), in a fold of the Focus page that a session started from Today, a course or the headquarters never showed.

**Decision.**

- **One screen over the place, wherever the session is started from**: what to finish (typed, or tapped among three ideas for that kind of session), how (from memory first, exercises, aloud, reading with questions, a piece at a
  time), and two buttons: a minute of breath, then start; or start now. Nothing is required.
- **The clock starts after it**, from zero. A page left there for more than ten minutes keeps its time: the session had begun without it.
- **The breath** is a circle that opens for four seconds and closes for six, as in the pauses (D323), with the words for who cannot follow it; the aim stays under it.
- **It leaves by itself**: "Don't ask before sessions", or three sessions in a row started at once with nothing said, and it is gone; "An aim and a breath" on the Focus page brings it back. The first pillar (D165) is that a tap that
  need not be is not there, and only the student knows which this is.
- **Not in a first run**, whose session is one tap from the plan, and not in a room studied in together, whose clock is everyone's.
- **The aim is answered where the end is celebrated**, in one tap that saves itself, no longer among the diary's fields.
- **An insight it unlocks** (D80): from the fourth aim answered, how many of the last twenty were finished; and, once two ways of working have three sessions each and differ by 15 points or more, the one they are finished with most.

**Rejected.** A step for each question, one screen after the other: three taps where one is enough. Making it compulsory, or giving points for it: an aim written for the points is not one. Saying that the breath makes one study better:
the study read (Balban et al. 2023) is of five minutes a day for a month, and of mood.

**Disclosed.** A minute, four seconds and six, three sessions and ten minutes are choices, not results. The insight compares sessions that also differ in what was studied, and says so. Questions to make the plan more personal, the last part
of what the owner asked, come after this.

## D378 One menu at the top right, and one look from the front page to the first plan

**Status:** accepted (2026-12-30). **Asked by the owner:** "in the landing page and the onboarding we need a dropdown menu with the sections, to navigate faster" (translated), and "make the theme in the onboarding same theme as the
intro".

**Decision.**

- **The same menu on every public page**: make a plan, first; seven parts of the front page; the timetable's guide, the science, what's new; sign in. From another page a part opens on the front page, at its place.
- **In a first run, its steps**, numbered as its progress is, each a tap away, back or ahead, with Today and Settings under them. The first run had one way forward and nothing else (D98); it still has one button that goes on,
  and whoever wants to look around, or to correct a step, no longer has to finish.
- **A `<details>`**, like the language's beside it: it opens without a script, and with one closes at a choice, a tap elsewhere or Escape.
- **The first question and a new plan wear the front page's neurons**, by day and by night as the device is set, in place of the sky (D356). Plans already made keep what they have.

**Rejected.** A bar of links across the top: there is no room for it on a phone, and most who come are on one. The menu inside the app after the first run: the bar and the sidebar are there.

**Disclosed.** The parts of the front page that the menu leaves out (the streak, the looks, why each session is there) are reached by scrolling.

## D379 The questions of the day, the same for the whole class

**Status:** accepted (2026-12-30). **Asked by the owner:** "we need daily challenges", then "you forgot the daily challenges, the surprise challenges when the new material comes out by itself" (translated).

**Decision.**

- **Three questions a day**, on one of the student's courses: two with four answers and a sentence to judge, from those written of the lectures so far (D360). Any lecture so far, not the last alone: what comes back weeks later is what a
  test of memory is for.
- **The same for everybody in the class**, in the same order, without the server keeping what it asked: the choice is the order of digests of the day and the questions (`cps.dares`), so who has the same files is asked the same. What is written
  today is asked from tomorrow, or who plays in the evening would be asked other things.
- **Played once, judged by the server.** Two points an answer right, in the week's points: six at most, less than a session done. Not a day studied.
- **The squares to send**, on WhatsApp or with the phone's own sheet: what was right, never what was asked. Then the friends of the league, how many of the class have played and, from three, how they did on average.
- **No clock** and no order of arrival: on the day's questions one thinks. The days in a row are said, and nothing is lost when they stop.
- **From one's own cards** where no question is written: a student alone, or without Moodle, has them too, not to be compared.
- **On Today**, one row above the cards; nothing where there is nothing to ask.

**Rejected.** One question alone: a second try at luck says too little. A set kept in the store by the first who opens: a table to fill, and a first one to decide for all. The strictest order, by time: it rewards who guesses fast.

## D380 A surprise round when new questions come

**Status:** accepted (2026-12-30). **Asked by the owner:** "competitions like BeReal: a random notification when the new games are out, so students from the same program can compete".

**Decision.**

- **When a lecture's questions are written, a round of five of them opens for the whole class**, for two hours, at a moment between 10 and 20 that nobody knows: not who had them written, not the pages, which say nothing before. The moment comes
  from the lecture's digest, the same for all; written after about 19:30, it is the next day's. The first to open of the day is the day's: one at most.
- **A phone with notifications is told** when it opens, or as soon as the class, the test or the exam going on is over; a kind of its own to turn off (D295), within the day's four. It takes the place of "the questions are ready", which would give
  it away. Everybody is told the same, who had them written too, and who that was is never said.
- **Most right first, then the fastest.** Who comes after it closed can still play that day, after those in time. A name only between the friends of the league, who see each other's points already; anybody else is "a classmate".

**Rejected.** A ranking with every name: a student gave their name to people they follow, not to a class. Points for coming first: whoever is in a laboratory at that hour would lose them for being there.

**Disclosed.** The right answer is in the page, as in the other games, and the time is the page's: who wants to cheat can. Five questions, two hours, the hours of the day and two points are choices, not results. Two classmates with different
files of the same course, or one who said a question is no use, may be asked other things: they are then not compared. Which hour works, and whether anybody comes, is still to be seen: the first class has to use it.

## D381 The diary of the days: where they go, and what the better ones had

**Status:** accepted (2026-12-30). **Asked by the owner:** "in the attention section we want the breakdown of focus, sports, leisure, social etc for a student to keep a journal of metrics and see what worked best for them".

**Decision.**

- **"Your days", You's third tab.** A day is one word (heavy, so-so, good, great) and four rows to tap: sleep, sport, people, screens for fun. Each tap is kept as it is made and taken back by tapping it again; the last seven days can be said.
- **What the app knows it does not ask**: focus from the timer, classes from the timetable, training from the routine, already lit, to be corrected.
- **Asked on Today from 18**, the word first and the rows after it, to who has studied once; "Don't ask in the evening" ends it. Until 4 in the morning it is still the day before.
- **Two weeks as columns, and the week's averages** beside the week before.
- **What the better days had**: the good and great days against the others, once there are five of each. A difference is said when it is 2.6 standard errors away and twenty minutes at least: on days drawn at random something then shows about one time in
  ten, where at two standard errors it would about one in three (`tests/test_daybook.py` measures both). The price is patience: with an hour more of sleep on the better days, it is seen one time in two after eight weeks. When nothing
  stands out, the page says that.
- **It says what went together, not what caused it**, and that a better day may be a Sunday.
- **Nobody else sees it**, the app's creator neither, not even as totals. It can be deleted on its own.

**Rejected.** Reading the phone's screen time: neither an iPhone nor Android gives it to a web page. Minutes to type: nobody knows them, and a tap is quicker. A score of the day by the app: only the student knows how it was. Points for
filling it in: a diary written for points is not true. A goal for each part: the page is there to look, not to press.

**Disclosed.** What is tapped is a memory of the day, rounded to the hour. The parts can overlap (a film with friends is both), so a column is not a day of 24 hours. Five days, twelve weeks looked at and twenty minutes are choices.

## D382 Six questions that make the plan more the student's

**Status:** accepted (2026-12-30). **Asked by the owner:** a pop-up "hey do you want the plans and studying to be more personalised to you?" with "relevant questions"; the six and what each changes were shown to them first ("the questions are fine for now", translated).

**Decision.**

- **Six questions, each with what it does under every answer**: when the head is clearest, how long before one gets distracted, what holds one back, how one reaches an exam, where a good mark is needed, alone or with someone.
- **Every answer sets something the app already has**, and nothing else: the part of the day (D42), the length of sessions with their pauses (D323), the first session of the day asking for 15 minutes, the pact for the phone (D323), the steps left open, a topic
  tested again at 93 % of recall and not at 90, exam practice from three weeks before and not two, six hours of it for who reaches it worried, an exam's weight (D49), friends on Today and in the notifications.
- **What it changed is said at once, counted** on the plan before and the plan after ("120 sessions in the evening, 1 before"), or that the plan was like this already; and "Undo" gives back exactly the plan there was, but for what the student has changed since.
- **One a day on Today**, from the third session studied, in the day's one message (D97) and counted with the questions of D98: a timetable and Moodle come first. Not asked when Settings says it already, and "Not now" sends it to its page, "How you study", in
  Settings, where all six can be answered and changed.
- **Spark is told the answers** (D374), and the privacy page says so.

**Rejected.** Sessions of 25 minutes for who holds 25: on the sample semester half-hour sessions lose a third of the hours of study, because a topic is tested once a sitting; an hour with a pause every 25 minutes loses under 5 % (`tests/test_yours.py`). All six at
once, when signing up: nobody knows yet what they are for. An answer guessed from the student's data: that comes after, as a proposal.

**Disclosed.** 15 minutes, 93 %, three weeks and six hours are choices, not results: that the plan fits better is what the student says, not something measured. "Alone" hides friends on Today and their notifications, it does not leave the community.

## D383 Spark is told the open work: to-dos, deadlines and projects

**Status:** accepted (2026-12-30). **Asked of the owner first, in five lines, and answered yes:** the titles and the deadlines of the to-dos and the projects go to Anthropic with what the student writes to Spark, for who has AI on; the notes stay out; the
privacy page says so at the same time.

**Decision.**

- **What it is told**: the open lines of the to-do, the deadlines the plan has that no line stands for, and the projects not put away, each by its words, its course, the project it is of and its day, the nearest first. "What do I do tonight?" had an answer
  from the sessions alone, and the report due on Friday was not in it.
- **What it is not told**: notes, a project's own and those among the lines; headings, steps, questions for a teacher; the addresses in a line; how far a piece is and its hours; what is done or put away. Titles and days are what was asked for and agreed.
- **Forty lines and twelve projects at most**, and the number of those left out, so that Spark does not take a part for the whole.
- **On a project's page "it" is the project**: Spark opens with its name and three questions about it, and can show the button to the Headquarters.
- **A line that is not about studying is the student's**: Spark is told to speak of it only when they do.
- **The privacy page, Settings and Spark's own request for the yes say it**, in the four languages. Nothing new is kept.

**Rejected.** Sending them only when the words of the message ask for it: "I am lost" asks for it too, and rules that guess fail silently. Leaving out the lines that are not about studying: no rule tells them apart, and who
reads the privacy page must be able to believe it to the letter.

**Disclosed.** A line is sent as it is written, a private errand with the others: who does not want it sent keeps it elsewhere or leaves AI off. An answer costs more, at most 0.0026 USD to a line where it was 0.0020 (0.0028 since D388; `benchmarks/syllabus_cost.py`).
Never tried with the real model from here.

## D384 After an answer of Spark's: another one, the question corrected, and none lost with the page

**Status:** accepted (2026-12-30), a small thing done without asking, by the owner's rule of that day. It comes from the review of a list of ideas they shared: a chat without "try again" makes one type the question twice.

**Decision.**

- **Two taps under the last answer**: "Another answer" and "Correct the question", which puts the question back in the field; what is sent takes the place of the old question and its answer. "Leave it as it was" goes back.
- **Another answer is another way in**: Spark is told the one that did not serve, up to 3,000 characters, for the same question brings much the same words. If none comes, the first stays.
- **An answer that stops halfway is kept, and says so**: the line lost, or the page left while it was being written. "Try again" asks for it whole.
- **Not after it has done something**: a session moved or a line on the to-do would be done twice. Undo is there.

**Rejected.** The server going on writing after the page is left, to show the answer on the next one: it would have to keep it, and the promise is that nothing of the conversation stays there. Asking again by itself on the next page: each
answer counts among the day's thirty, and the student may have left because they had read enough.

**Disclosed.** An answer stopped or asked again counts as one of the day's. Only the last question can be corrected. Seen in Chromium with a stand-in for the model; not on an iPhone.

## D385 An assignment becomes the steps of its project

**Status:** accepted (2026-12-30). **Shown to the owner first, in five lines, and answered yes.** From the review of a list of ideas they shared: "assignment PDF to checklist".

**Decision.**

- **A project's page asks for the assignment**, above its pieces, until one has been read. A PDF, a Word file or its pasted text; a file is read as soon as it is chosen.
- **What comes back is a proposal on a page of its own**: the day and the hour, the steps in order, what is handed in and how it is marked. Every line can be corrected or left out, and nothing is on the project before "Add to the page".
- **The day stands beside the sentence it was read in.** A day the model gives is believed only if its sentence is in the text and holds that day's number; else the rules look for it. A wrong deadline costs more than a missing one.
- **Its steps take the place of the usual pieces nobody has begun** (D375), if the student leaves that ticked; what has been begun stays.
- **What is handed in and how it is marked go in the page's notes**, after what is written there.
- **By the smallest model, with AI on**: at most 0.0036 USD an assignment of 40,000 characters (`benchmarks/syllabus_cost.py`), within the student's day of calls. It is told to say what is to be done, never how it is solved.
- **Without AI, by rules**: the day beside a deadline's word, in seven languages, and the questions or parts that are numbered. What is handed in and how it is marked are left for the student to write.
- **Kept: only what the student adds.** Neither the file nor its text. The privacy page and Settings say that the text goes to Anthropic, with the project's name.

**Rejected.** Adding the steps at once with an Undo: a wrong day would move hours in the plan before being seen. Hours guessed for each step: nobody knows them, the student writes "4 h" where they do. Reading Moodle's assignments by itself: what is
sent would then not be what the student chose to give.

**Disclosed.** Never tried with the real model from here. A photo or a scan is not read. A step's own day is in its words, not in the plan. A date all in numbers is read day first, as in Europe, unless it cannot be: "05/06/2027" on an American sheet is wrong,
and its sentence is there to see it.

## D386 Spark searches the course's files, names them, and says what it left out

**Status:** accepted (2026-12-30), the third piece of the order shown to the owner ("long documents without hidden cuts"). No new kind of data leaves the server: the same files, within the same 40,000 characters a message, chosen better.

**Decision.**

- **A file is searched to its end.** What is too long is given as its beginning and the passages the message is about, in their order, with a mark where something is missing. Until now it was cut at its first pages (AUDIT 319).
- **What the words name is looked for in the other files too**, up to 10,000 characters: "what is the Cramér-Rao bound?" finds its slide from any page, without naming the lecture. A message about nothing in the files brings nothing.
- **By words, on our server**: how rare each word of the question is in the files (BM25), words compared by their first letters, so that a question in Italian finds slides in English when the words are alike. Five million characters took a quarter of a second.
- **A sentence that rests on a file carries its name.** Spark marks it, the app writes the name, and a mark of no file is dropped.
- **What was read in part is said twice**: to Spark, told to say "it is not there" only of what it was given, and to the student, under the answer.

**Rejected.** An index of meanings (embeddings): another model and another company, or a heavier server, before knowing that words are not enough. Giving the whole file: a course's notes are ten times what a message costs today. The page's number beside the name: the
texts were kept without their pages, and a number worked out from them could be wrong.

**Disclosed.** The name says which file Spark says it used, not that the sentence is right. Passages of 1,200 characters, five letters, 10,000 and 30,000 characters are choices, not measured on real lectures.

## D387 A mock exam with open questions, at almost no cost, with a free model where there is one

**Status:** accepted (2026-12-30). **Shown to the owner first; their answer:** "yes, but the costs must be contained, find a way to embed a free model in the app".

**Decision.**

- **What costs is done once.** A lecture's open questions, with the two to five points of a full answer, are written by the smallest model (Haiku 5.5) for everybody whose course has the same file, at most 0.0068 USD a lecture: 0.082 for a course of twelve, for its
  whole class (`benchmarks/syllabus_cost.py`). Three lectures at most a paper, nine a day for a student; past papers among the files come first.
- **Looking at an answer is free for everybody.** The points whose words are in it are ticked, by rules, on our server; the student, with the points and a full answer before them, corrects the ticks.
- **The free model is the one inside the browser.** Chrome on a computer has one (`LanguageModel`, from version 148): it proposes the ticks, nothing written leaves the computer, and nobody pays. The button is there only where Chrome says the model can run. It is asked one
  answer at a time, for it is small, and for its words only in a language it says it knows; in the others, Italian among them today, it proposes the ticks alone.
- **Claude when the student asks**, one call a paper, three papers a day: at most 0.0036 USD for ninety minutes.
- **No mark.** So many points of so many, and the lectures with fewer than half of theirs, each with its game to go back to.
- **No answer is kept**: on the device until it is handed in, shown once, gone. What stays is the count, those lectures, and which questions were asked, so that they do not come back while there are others.

**Rejected.** A model downloaded into the page (WebLLM, one or two gigabytes): people report Safari on an iPhone reloading in the middle of an answer with models of one billion parameters, and most of our students are on phones. One on our server: 8 to 12 minutes for a short
lecture when it was tried (D368). The free tiers of others: Mistral's may train on what is sent, Google's terms for them in Europe are unclear, Cloudflare's is worth 0.11 USD a day and brings another company that reads the students' answers. A mark out of thirty:
a point missed by a small model is one tap to correct, a mark is not.

**Disclosed.** Neither model has been tried for real from here: Claude only with a stand-in, Chrome's only as far as asking whether it is there, which Chromium 158 answers for English and refuses for Italian and French. It asks for a good computer (Chrome's page: 16 GB of memory
or a graphics card with more than 4, and 22 GB free on the disk), so few will see the button. The rules read words, not "not". Questions and points written by the smallest model can be wrong, and no second call checks them.

**Counted since the same day.** Whether Spark too should answer with the browser's model, with AI off or the day's answers used, waits for a number: the owner agreed to see first how many have it. Each page of answers says once whether its browser has a free model, and when
that model or Claude has checked; kept as totals by day with those of D353, sixty days, on the owner's metrics page and named on the privacy page.

## D388 What Spark knows about you, on one page

**Status:** accepted (2026-12-30). **Shown to the owner first, in five lines, and answered yes**, with the principle to build by: "the integrated student workspace plus a responsive AI assistant that can actually understand its contents. Once those work,
the other features become much more powerful because they share the same underlying context".

**Decision.**

- **One page with all that a message to Spark carries of the student**: how they study, exams, projects, to-dos and deadlines, the sessions of ten days, what they may be forgetting, the files it can search; and what it is never told.
- **Read from the message's own context** (`_spark_context`), not written beside it: a test fails when something is sent that the page does not show.
- **Corrected where it is kept**, a tap away: there is one place for an exam, a project or a to-do, and Spark and the pages read the same.
- **Lines to keep in mind**, eight at most, in the student's words ("explain with examples from football"): written, said another way, or taken away in a tap, with four to add ready-made. "Remember that..." in the conversation does the same, with
  an Undo, and only when asked.
- **The only new thing kept and sent**: those lines, with the plan and deleted with it. The page asks for nothing on health or on other people; the privacy page, Settings and Spark's request for the yes say it.
- **From Spark's sheet, Settings and "How you study"**. With AI off it says that none of it is sent.

**Rejected.** A memory Spark fills by itself from what is said: the student would find there things they never asked to be kept, and the promise is that nothing of the conversation stays on the server. A box of free text: a line can be taken away alone.
Copies of the exams and to-dos to correct on this page: two places to change one thing.

**Disclosed.** The longest answer costs 0.0082 USD at most where it was 0.0080, one to a line 0.0028 where it was 0.0026, with D389 (`benchmarks/syllabus_cost.py`). Never tried with the real model from here.

## D389 Spark prepares a project's page

**Status:** accepted (2026-12-30), a small thing easily taken back, by the owner's rule of that day; from their list: "organise a project", "create tasks from a conversation", "avoid creating duplicate tasks".

**Decision.**

- **"I have to prepare an economics presentation for the 23rd" makes its page** in the Headquarters, with its day and the steps this work needs, in order; they take the place of the kind's usual pieces (D375). A button opens it, and Undo takes it away.
- **"Break it into steps" on a project's page adds what is missing**: a step already there is not written twice, and a day the student gave is not changed.
- **Steps, never the work**: the rule of a tutor stands (D374). Hours only where the student gave them.
- **On the Headquarters Spark opens with it**: what are you preparing, for when.

**Rejected.** A proposal to tick first, as for an assignment (D385): there a wrong day could move hours before being seen; here the student has just said the day, and each step can be taken away on the page. A project of the same name made again: they
would be told apart by nobody.

**Disclosed.** Never tried with the real model from here. Spark sees a project's open steps, not those done, its notes or how far a piece is.

## D390 A page for each timetable system

**Status:** accepted (2026-12-30), a small thing easily taken back, by the owner's rule of that day; the first step of what the owner asked for on being found ("fammi un po' di seo
anche"). Articles are not in it: what goes out in the owner's name needs their yes.

**Decision.**

- **Five pages for anyone** (`/guide/pegasus`, `ade`, `hyperplanning`, `italy`, `moodle`), in four languages: a student who looks for "my Pegasus timetable on my phone" looks for that, not
  for a study planner. Each has the steps to the link, those of the guide and of the first run (D333, one file for the three), then how an iPhone, Google Calendar and Outlook take a link,
  and only then what else it can do: plan the exams.
- **Useful to who never opens the app**: the calendars' steps are in their makers' own words, read in their help on 2026-12-30 (Apple 102301, Google 37100, Microsoft
  cff1429c-5af6-41ec-a5b4-74f2c278e98c), with how often each looks at a link again where the maker says it.
- **The link pasted there becomes one tap**, on an Apple device ("webcal:") and on a computer with Google Calendar. It is made in the page: the link, which is a key to somebody's timetable,
  is sent to nobody, and the field has no name and is in no form. On Android and without the script it is not shown, and the steps stay.
- **They may be listed** as the guide is (D361): address, languages and sitemap from the same list.

**Rejected.** One page with a heading for each system: a search engine shows a page, not a heading. A page for the calendars every phone has: their makers' own help is better placed. The link
passing by our server to be made a tap: it is a key to somebody's timetable, and nothing needs it there. Outlook in one tap: its address for it is not in Microsoft's help.

**Disclosed.** The steps to each system's link are those of the makers' help, not tried on each (docs/LIMITS.md, D333). Google's address for one tap is not in its help either, and was not tried with an
account; the steps by hand are under it. Not tried on a real iPhone. That a page may be listed does not make a search engine list it.

## D391 Flashcards go to Anki, and come from it

**Status:** accepted (2026-12-30), a small thing easily taken back, by the owner's rule of that day. The strategy given that day asks that students stay for what they build here and
can always take it away: what somebody cannot take away is not theirs. And who already had decks in Anki started again from none.

**Decision.**

- **"Your cards in Anki"**: a course's cards, or every deck, as one file that Anki opens on a phone or a computer. Questions, answers, photos, topics (Anki's tags) and formulas; and what is
  remembered of each: when it comes back, FSRS's stability and difficulty, every answer given. Anki has FSRS too, so it goes on from there instead of from nothing.
- **A second file brings the first up to date**: a card, a deck and the kind of card keep their names from one file to the next.
- **From Anki, the text it exports, pasted whole**: its first lines say how it is written; the HTML becomes words, a sentence with gaps becomes a card for each, the tags become topics, a deck
  comes in one time (2,000 cards, which is as many as a student has here) and what cannot be a card here is counted and said.
- **A course of more than 60 cards shows its topics closed**, each with its count: a deck come whole made a page as long as itself, with "New card" at the end of it on a phone.

**Rejected.** Anki's newer package: it needs a kind of compression Python 3.13 does not have, so a dependency, and Anki still opens the older one. Text for the way out: it would leave the photos and
the memory behind. Reading a package on the way in: a database somebody else wrote, opened on our server, for what a paste already does, except the photos.

**Disclosed.** Opened with Anki 26.11's own library (`benchmarks/anki_opens.py`), not in its window nor on a phone. Anki asks whether to bring in what is remembered ("Import any learning progress"),
and without that tick every card is new. 60 MB of photos at most in a file. From Anki the photos do not come, nor cards longer than a card's sides here (300 and 600 characters).

## D393 A deploy waits for the same checks as a merge

**Status:** accepted (2026-12-30): how the work is done, not what the app does. The owner, that day: "sei diventato molto lento".

A merge went online 72 to 103 minutes after it, the six of that day that did, and one made meanwhile waited for the run before it: on main the whole suite ran in one piece, with coverage, on three
versions of Python and two systems, 26 to 77 minutes a job (GitHub's own times, run 52772596321). The server runs one of them, Python 3.13 on Linux (Dockerfile).

**Decision.**

- **Before a deploy, what is asked before a merge**: the whole suite on Python 3.13, on Linux and Windows, in four parts at once, with the style, the types and the image. Those parts took 6 to 15
  minutes on the pull request before this one (258). Only a green run deploys, as before.
- **Python 3.11 and 3.12, whole and with coverage, beside it** (`versions.yml`, "Every Python"), holding nothing back. One that fails is a defect to mend, looked at when a batch of work ends.

**Rejected.** No second run on main, the pull request's having passed: two that pass alone can fail together. The older versions dropped: somebody may run this on their laptop (`requires-python`). Windows only
beside: the maintainer's computer runs it, and four defects showed there alone (AUDIT 21).

**Disclosed.** A defect of the older versions alone is known after the deploy, not before; the server has none of them.

## D394 Liquid glass in every look, and the looks' things made of it

**Status:** accepted (2026-12-30). The owner, that day: "i want liquid glass in every theme, and the themes updates to accomodate the liquid glass, like the boat the sakura the tent the stars
everything becomes liquidy glassy", and "it shouldn't feel like a flat plain html page but rather a dynamic, alive app". It ends D222's solid cards; the notebook keeps its page, its header and its grid.

**Decision.**

- **One rule makes every look's panes.** A pane is a part of its look's own card colour, more at its top, less at its foot, with a sheen from the top left, a bright edge, its accent gathered at the foot
  and a shadow under it. Each look has four lights behind its page, in its own colours, which come through; the notebook's are the hour's.
- **No pane blurs.** Nothing sharp is behind one, only those lights, which stand still. So a card costs a phone what a flat one did (D93) and Safari leaves no words unpainted under it (AUDIT 188). The
  bars, and what opens over a page, blur as before.
- **Tinted, as D132 chose.** Clear glass made the owner nauseous: through a bar and a sheet what scrolls barely shows, through the calendar's own head nothing does, and nothing is tied to the scroll.
  See-through is there for who wants it clear.
- **It answers the hand.** Light gathers behind the glass where it is touched or clicked, and goes out; what is pressed gives and comes back past its size; the drop on the phone's bar goes from one place to
  the next; the look's scene is set down as Today opens and rocks once. With less motion asked for, none of it moves.
- **What moves is small, and ends** (the same evening: "the app is considerably slower, we need it faster", AUDIT 330). The first version had the lights drift behind the whole page and a light that followed
  the mouse: beautiful, and ten times the work. Life comes from what answers, not from what never stops.
- **On and off is the student's** ("the user can turn on and off the liquid glass remember"): Settings, Appearance, beside light and dark, in words that say so. Turned off, the page is flat, with nothing
  drawn behind it, and High contrast has none at all.
- **The things in glass.** The boat, the blossoms, the tent, the cup, the stars, the nerve cell, the garden of the streak: modelled by our own code and rendered by Blender (`benchmarks/glass_art.py`), so
  nothing is anyone else's. A page fetches the two pictures of the look it wears.
- **The calendar is made of it too**: a class is a clear drop, a session to study a drop of its colour, an exam a red one.
- **Spark too** (the same evening: "make spark liquid glass too"). The same face, hands and moods, in one drawing everywhere he is; his body is the outline he had, turned on a lathe and filled with light
  at the root of his flame and at his foot, one picture of 8 kB laid over the drawn one. The flame is gold now, not water's green: he is the spark a neuron fires, and in clear glass he would have been a drop
  of water, which the owner had ruled out. He moves as before and costs what he did; with the glass turned off his body is the drawn one.

**Rejected.** A blur behind every card, as in Apple's own: it is work on every frame, which this app gave up once (D93), and it needs something sharp behind it to show. Glass that bends what is behind it, drawn
by the browser: Safari does not draw that filter behind an element. The pictures in WebGL, live: a scene of its own for a corner of a card, and a battery for it.

**Disclosed.** Seen in Chromium only, at phone and laptop sizes; how it moves on an iPhone was not tried. The least contrast of the looks' words on their glass is worked out over their strongest lights (`tests/test_palette.py`:
4.5:1 or more as it comes, 4:1 under a finger with See-through) and looked at in nine pages (`benchmarks/legible.mjs`). The pages that explain, the public ones and High contrast have no glass.

## D395 A course finished: its last star, its cards, and Your story

**Status:** accepted (2026-12-30). The owner, that day, of the ways to share the app had: "I don't think anyone would share them, studying is not something one shows off as running is; they have to become a real boast". From a page of
twelve proposals they chose nine and said to begin with "the finished course and the first four cards"; and yes, "for everybody", to keeping a semester's map when the next one starts.

**Decision.**

- **A semester's map is kept** (`options["volumes"]`, twelve at most): each course with its exam's day, hours and days, its topics with every test of them, how much of it was held each day, and the longest session. Starting the
  next semester put the plan away and kept only totals: what somebody would want to look at again in two years was thrown away at the very moment it became complete. Only the student sees it; it goes with the plan and is in the
  copy of one's data.
- **The moment a course ends.** From the exam on, for three weeks, Today has a card beside the question on how it went: one star is missing. Its page is a night the whole screen wide, the course's topics a constellation from the
  first lecture at the foot; a tap lights the last, the light runs up from the foot, and the course's theorem rises with its Q.E.D. No confetti, and no word on the mark.
- **Four cards, set as a page of mathematics is.** *Theorem*: "Fifteen topics are learned in thirty-five days. Proof. By practice", the proof being every test of every topic, full when recalled and empty when not. *Fig. 2*: how much of
  the course was held, a line a day to the morning of the exam, with the longest pause in ink and a line by hand under the student's own pen ("here I gave up for a week"). *Annals*: the semester as a volume with its number, its
  sky and its contents in hours. *Plate 4*: the longest session, a segment a minute. What makes one worth showing is that it cannot be had without the work, and that it shows the work, failures too.
- **Measured and estimated are told apart.** Days, hours and tests are counted; the figure is the memory model's, says so on the card, is rounded to five (D24) and is the forecast the app gave for that exam. Under 50 it is not offered.
- **No mark, and a name only by choice.** The mark a student may have typed (D56) never reaches a card. Whose it is, the course's name and the hours are taken off in a tap and remembered on the device.
- **Drawn on the device** (`static/storycards.js`), in letters cut from Latin Modern Roman under a name of their own, as its licence asks (`benchmarks/modern_fonts.py`; 127 kB for all six files, loaded by these pages alone). The
  server is told that a card of a kind was shared or saved, to know whether finishing a course is something people keep; never what is on it.
- **Your story**, a page under You: three figures, then the moments by their dates, a finished course a square, a record a dot, a return after a pause a ring, each beside the card it left.

**Rejected.** Points, medals or a percentile on a card: they say how one stands among others, which is not what a proof is for. A video: heavier to make on a phone and nothing it would say better; it may come. The threads read from the course by
the model at once: the owner said yes, once for a class and corrected by it, but it costs and is sent out; until then a topic is joined to one taught shortly before it.

**Disclosed.** Only the plan's self-tests are the proof's dots, not flashcards. A topic with no name of its own is the week it was taught in. A semester ended before this has no map. Where a star stands in the sky is for the eye: its ring is the week, its side
the course, its size how long the topic holds, red under 70 %. Tried in Chromium only; the share sheet of an iPhone was not.

## D396 A course as a constellation, over the blue squares

**Status:** accepted (2026-12-30), its first part: a course's page. The owner, of the page "La prossima direzione": yes to the constellation as Repetita's sign, "above the blue notebook"; yes to its threads being read once by the model and
corrected by the class; and no to putting the rest of a page away in a drawer: "leave everything as it is".

**Decision.**

- **A course's page opens on its topics as stars**, in the order they were taught, the first at the foot, over the notebook's squares: ink by day, light by night, in every look. The longer a topic holds the larger its star; under
  70 % it is red, with a ring; taught and not tested yet it is hollow; of what is to come the next two show, as dots.
- **Under it, the one to begin with**: the topic the plan comes to next, with how much would be recalled today, how long it holds and the hour the plan has for it. "Review it" starts that session now, and its answer is the plan's own;
  "Ask Spark" asks for that topic by name. A star touched has its card at once, with no page to load.
- **It never says more than the model knows.** The model knows a week of lectures: topics of one week share its light, their card names the others, and the page says so. A week whose topics are not known is called by its day. Past 24
  topics there is a star a week, named by its first.
- **The server writes, the device draws.** The page has the topics as a list, each a link to its card, so it works and is read out without a script. `static/constellation.js` measures the names in the device's own letters, gives each a
  row, and loosens where the stars stand until the threads are slanted and lie on no name. The same course has the same figure each time.
- **The names are set as mathematics is** (Repetita Modern, D395), here as on a finished course's cards: it is the same sky, on the way.
- The rest of the page is where it was; its four buttons are now the app's own row, with the constellation first. No AI, no cost, nothing new kept or sent.

**Rejected.** Places worked out by the server: it cannot know how wide a name is on a phone set to large letters, and would work on them while everybody else waits. A picture on a canvas: its names would be neither links nor words. Threads
that say what a topic rests on, guessed by rules: tried on the courses of the proposal, they were wrong as often as not. Until the model reads them, once for a class, a topic is joined to one taught shortly before it, and
nothing is said of the threads.

**Disclosed.** Where a star stands is for the eye. Tried in Chromium only, at phone and laptop sizes, in four languages.

### Second part (2026-12-31): the map

**Status:** accepted (2026-12-30), with the first: on the page the owner chose from it was "the map: from a galaxy of weeks to constellations of topics". It takes the place of D230's galaxy and solar systems.

**Decision.**

- **One sky for the semester.** `/p/<plan>/sky` is a planisphere, the whole screen: a course is a side of it, with its name round the rim; a week is a ring, the first in the middle; a topic is a star of its course's constellation, the
  same stars as on the course's own page, larger the longer they hold, red with a ring as they fade, hollow until a self-test, a dot while they are to come.
- **Closer, the topics have their names**, as many as there is room for, the longest held first, each only where it lies on no other name and on no star. Seen whole the sky stays quiet; a finger's zoom reads it. The galaxy had a star's
  name only once it was touched.
- **One place for a course.** Its side, its name and its stars open the course's page, where a star has its card, the plan its hour and Spark its question. The page a course had on the map, D230's solar system, said the same with less:
  it is gone, and its address goes to the course.
- **A star stays where it is.** Its place comes from the course's name and from when its topic was taught, never from what is remembered: as the weeks pass the sky lights and does not move. The server works it out
  (`web/starchart.py`): of a few places on its ring each star has the one clear of the others whose thread is short and crosses nothing. It is worked out once for a timetable, then kept.
- **A friend who visits sees one star a week** (D232), lit or not and how bright, the courses' names and the decorations: never a topic's name, a percentage or a date. The switch and the privacy page now say "how bright" too.
- **One colour of night** for the map, a course's page by night and a finished course's cards: the notebook's blue, in place of an almost black one.
- Decorations stay (D231); one a star now stands on is drawn in the nearest empty place. No AI, no cost, nothing new kept or sent.

**Rejected.** The rank's metal on each star (D226): bronze beside the red of what fades reads as the same warning; the metals stay beside the courses' names. A colour for each course: red would no longer mean one thing, and a course is
told by its side and its name. Places worked out on the device, as on a course's page: there they wait for how wide the names are, while here the names come and go, and the sky has to be whole without a script. A course's names always
written: at a phone's size they covered each other.

**Disclosed.** Where on its ring a star stands is for the eye. The threads say nothing of what rests on what, as on a course's page, until the model reads them. A name longer than its side is cut at whole words. Tried in Chromium only, at phone and laptop sizes, by day and by night, on made-up semesters of one to seven courses; two fingers on a real phone were not tried.

## D397 The semester's sky, to share: "My sky" and "The same sky"

**Status:** accepted (2026-12-30), two of the nine cards the owner chose on the page "La prossima direzione"; built on 2026-12-31, on the map of D396.

**Decision.**

- **"My sky"** is the map as a star chart to hang on a wall: the courses round the rim, the names of the topics that hold longest, and under it how many topics, courses and days of study. The map's "Share my sky" opens it, at any time of a semester.
- **"The same sky"** is the semester four times, at moments as far apart as each other, the last of them now: the same stars, first few and then many. It carries no name of a topic or a course. It waits until there is a change to see: four weeks from
  the first answer, and six stars lit.
- **It is the map's own sky**, star for star and in the same places, which the server gives the card. The semester kept when the next one starts (D395) now keeps its sky too, at its four moments; the Annals draw it as well, where they worked
  out a sky of their own.
- **A course that is over stays as it was on the day of its exam.** What fades after it is not what a semester was. The page says so beside the card.
- As every card of a story: drawn on the device, never with a mark, the names taken off in a tap, and only its kind told to the server when it is shared or saved.
- The older "My sky", of dots in the metals of the ranks, is gone, with the drawing only it used.

**Rejected.** The moments at the end of each month: a semester begun in November would have two. A star for each week on the card, as before: the map has a star a topic, and the two would not be the same sky.

**Disclosed.** How long a topic holds is the memory model's estimate; that it was tested is not. A semester kept before this has its sky from its topics, at one moment. Tried in Chromium only; the share sheet of an iPhone was not.

## D398 A course as a plate of a star atlas

**Status:** accepted (2026-12-30), another of the nine cards the owner chose ("The Cube: a whole course becomes a constellation, with a name of its own"); built on 2026-12-31.

**Decision.**

- **A course's constellation is a card**, in the frame of an old star atlas: its topics by name, how many are lit of all there are, the days and the hours, and the four sizes of a star with how long each holds. It is offered from the
  course's page ("Share this constellation") and from Your story, before the exam as after it, once three topics are lit.
- **A figure behind it, and the name that comes with it**, as the old atlases drew one: the Cube, the Bell, the Saddle, the Scales, the Serpent and twelve more, drawn by the app (`static/storyfigures.js`). It is chosen from the words of
  the course's name, in the four languages, or else from what most of its topics are about (`story.figure_of`); a course that says nothing of itself has the Key. The student may choose another, and the device remembers it.
- The stars are set out by the rules of the course's page (D396), each name on one line. The name of the course takes the topics' with it when it is taken off.

**Rejected.** A figure made by a model for each course: a cost for each, and nothing says it would be right. A figure traced through the stars: seventeen of them, whatever the stars, would be a lie the eye sees. A mark, a rank, a percentile:
what is shown is the work.

**Disclosed.** The figure is an ornament: it says what a course is about by a word in its name, and may miss. Tried in Chromium only.

## D399 What a topic rests on, read once and put right by the class

**Status:** accepted (2026-12-30) by the owner, on the page "La prossima direzione": "The model reads them once, the class puts them right"; built on 2026-12-31.

**Decision.**

- **A thread says something.** On a course's constellation (D396) a line joined a star to one of the three before it, for the figure's sake. Now it goes from a topic to one it cannot be understood without; dots join what only comes
  after. A star touched lights what it rests on and what rests on it, near or far, and its card names them, each with its reason in a few words. A topic that is not held yet and rests on one that is fading says to begin there.
- **The small model reads them, once for a class** (`threads.py`, `service.read_threads`): it is sent the topics' names and at most three of the key points their files already gave, and says at most two a topic, only among those taught
  before it. The first student with AI on who looks at the constellation has them read; everybody whose course has the same topics finds them there, AI on or off. At most 0.0033 $ for a course of 12 topics and 0.0043 $ for one of 60
  (`benchmarks/class_pipeline.py`).
- **The class puts them right.** "Not so?" on the card opens the topics taught before it, to tap; a tap is saved as it is made. It holds for who said it at once, and for the class once two more say it than say the opposite. Nobody sees
  who. What says nothing new is not kept, and one's word goes with one's plan.

**Rejected.** The lectures' whole text: many times the cost, for what the names mostly say. The class's larger model: the small one is asked something short, and its mistakes can be put right. Asking in the server's own round: most
courses' pages are never opened. A word that changes everybody's page at once: one student could undo the course for a class. Moving the plan's sessions by the threads: the memory model knows weeks of lectures and no relation between
them, and nothing measured says that it would help.

**Disclosed.** Never tried with the real model: its threads were written by hand in the demo and by a stand-in in the tests. A thread is a reading of names, not a fact about the course, and the page says that AI read it. Tried in
Chromium only.

## D400 What's new for the new year: the app before and after, under one sky

**Status:** accepted (2026-12-31), asked by the owner: "make a new page of updates, send a notification to all users, give me a new message to share for the new year, with a new landing page that shows the graphic transformation and the updates".

**Decision.**

- **One page, two doors.** What's new (D311) is written anew, and it is also the page a message links to: `/2027`, short enough to say, with a picture of its own in a chat. In a plan each chapter leads to where it is tried; for anyone else the
  page also says what the app already did, and leads to a first plan. Who has the app and comes from the chat is sent to their own plan.
- **The transformation is shown, not told.** Five pages of the same made-up student, as they were in the app's first week online (11 December) and as they are, one under the other, with a pane of glass to drag between them. Both are real screens,
  the old ones taken from that version of the code (`benchmarks/news_shots.mjs`), each in the look a new plan began with on its day.
- **One sky from midnight to dawn**, the map's own idea (D396): a star at the head of each chapter, on a thread that comes down from the one before. Around New Year it opens on the year written in stars: fireworks rise, and their sparks come to
  rest as its stars. A tap sends up another. They end by themselves: nothing loops, and with motion reduced everything stands as it ends.
- **What can be tried is there to try**: a look, a semester week by week, a question back from Spark, a place to study. Each shows once by itself what it does.
- **From New Year's Eve to 31 January**, in the one year it was written for; then the same page opens on its phones. December keeps its gift (D313), which now ends on the 30th.
- **The notification** is the one What's new always sends (D286): once, to a phone with reminders on that did not turn it off, never at night. This entry greets, so it is said in its own words, and not before eleven on New Year's Day. On Today
  it comes before what is asked of one student, until "Got it", under the next step, where it is seen without looking for it (AUDIT 343).

**Rejected.** An e-mail to everyone (D286 says why). A notification for each of the twelve changes. The proposals of the design audit (docs/VISUAL_REDESIGN_PLAN.md) among the "after" pictures: they are not in the app. A page apart from What's new: two
stories to keep true. Blurring what is behind the panes: over a smooth ground nobody sees it, and a phone pays for it (AUDIT 330).

**Disclosed.** Seen in Chromium only. The words with Spark and the semester are made up, and the page says so. In `docs/LIMITS.md`.

## D401 The places side by side: a finger across the screen turns the page

**Status:** accepted (2026-12-31), asked by the owner, with a picture of Today on their iPhone: "to make it feel like an app we should have it scroll left and right to go from a page to the other".

**Decision.**

- **The five places lie side by side, in the bar's order**: Today, Calendar, Focus, Community, You, and then You's other two pages. On a phone, a finger across a page brings the next one in beside it, and the page goes on if it is let go
  past a third of the screen or fast; else it comes back. With nothing beside it, it gives a little. The bar's drop goes along.
- **The bar is a way too.** On every page that has it, a finger slid along it carries the drop from place to place, and the one it is let go on opens. It never starts a session: that stays a tap on "Let's go".
- **What comes in is the page one is about to see**, not a blank or a picture of it: the copy the phone already keeps to show it at once (D325), its scripts left out, the calendar and the place Focus is spent in drawn once by their own code.
  Measured, it is the page that then opens (`benchmarks/place_swipes.mjs`, in light and dark). Whatever is sent from the phone, a tick or a line, has the two pages beside asked for again at once, so that they say it too. What a page tells once
  is not told again as it comes in, and while a session runs Focus comes in as the place it is spent in.
- **Each finger keeps its meaning.** The calendar's hours still turn its days (D294): there the title above them, or the bar, turns the page. What scrolls sideways does so, up to its end (AUDIT 342); the screen's two edges are the phone's, for its own
  way back; over a field being written in, or with a sheet open, the page stays.
- **Reading comes first.** No listener holds a finger back, so that a page scrolls as freely as before, whatever its scripts are at; only once a finger has gone across does the page stand still up and down. A second finger gives it back.
- Reduced motion: the page follows the finger, and nothing glides after it. On a computer nothing changes.

**Rejected.** One page that holds the five, as an app does: each keeps its own address, its own copy and its own scripts, and all five would be loaded to show one. The other pages in frames: a second browser each, and a phone kills them for memory. The
browser's own sideways scroller: every page would have to live in it, and the screen's top and foot, pull to refresh and a page's place on the way back would be lost. A picture kept of each page: heavy, old, and wrong in another look. Page transitions between
documents: they start once the finger has gone, and do not follow it. Turning the page from the calendar's hours at the end of its days: nobody could tell which of the two a finger would do.

**Disclosed.** Tried with real touches in Chromium and with touches made by a script in WebKitGTK, Safari's engine on a computer; not on an iPhone. In `docs/LIMITS.md`.

## D402 A semester as a contact sheet of the places it was spent in

**Status:** accepted (2026-12-30), the last but one of the nine cards the owner chose ("Contact sheet: one roll, five exams"); built on 2026-12-31.

**Decision.**

- **A frame a session.** Strips of black and white film, each frame the place a session was spent in (D320), with what had been seen there when it was left. The last session before each exam comes out in colour, circled in red grease
  pencil. Under it, by the same pencil, "three exams" or whatever the student writes; then the season, the hours and the days.
- **Offered from the first exam**, once ten sessions had a place, in Your story beside the last exam circled, and it grows with the next ones. More than thirty-five are thinned evenly, never those circled, and the card says how many it shows.
- **Nothing more is kept.** The places are in the diary's sessions already: one deleted leaves the sheet too, and a semester kept from before has its own from them.
- **Drawn on the device** as the others are (`static/storyfilm.js`), from the places' own postcards. Black and white is worked out dot by dot: a canvas's own `filter` is newer than some iPhones.

**Rejected.** The student's photographs in the frames, as on the proposal: thirty-five to choose, on a phone, before there is anything to look at. They may come, one at a time, and would stay on the device. "Five out of five", as on the
proposal: the app does not know how an exam went and no card says it (D395); the student may write it. Numbers along the film's edge: at a phone's size they are dust.

**Disclosed.** Only sessions timed with Focus have a place, since D320: one logged by hand is not on it, so the frames are fewer than the sessions. Tried in Chromium only; the share sheet of an iPhone was not.

## D403 One universe: the whole app in the glass and the sky

**Status:** accepted (2027-01-01) by the owner, who asked for it ("bring icons, avatars, leagues, You, rewards, badges, settings into the new identity"), saw it drawn in six looks and answered "I approve it all, I find it impressive, except the
study tips, which lose their purpose, to be understood at a glance". Built in nine phases, one pull request each (docs/VISUAL_REDESIGN_PLAN.md).

**Decision.**

- **What is earned is light; what is missing is engraved**, as on the semester's map (D396). One shape for each idea, so that one is never taken for another: a star is how well a topic is remembered, a constellation a level, a body in the sky a
  league, a glass lens a badge. The reasons are in docs/VISUAL_COHESION_AUDIT.md, the rules in docs/DESIGN_SYSTEM_ALIGNMENT.md.
- **Only the drawing changes**: points, thresholds, conditions, moves, records, saved avatars and decorations are as they were, and nothing new is kept.
- **The study tips stay as they are.** Other ideas for them come after, understood at a glance.

**Phase 1, the common ground.** The sizes of text written by hand were 83 in one style sheet (`benchmarks/design_audit.py`); now they are nine, and the corners six and a mark's. The nine are whole pixels, those that move the least of what was
there; the largest is 30 and not 32, where some titles of a phone took a second line. Every kind of page was photographed before and after, at a phone's and a laptop's size: none is wider than its screen. A corner no longer passes to what lies in
the card: a browser that draws continuous corners rounded a small thing as much as its card, and four rules were there to undo it. The material of glass is the one the app has (D394): what a small thing in glass needs is added with the first one
that uses it.

**Phase 2, leagues and levels.** One six-sided shield said four things: a level, a league, a badge's tier, a memory's rank. Now:

- **A league is a body of the sky**: a ringed planet for bronze, the Moon for silver, the Sun for gold, a comet for ice, the northern lights for aurora; the same in every look, as the sky is. "How the league works" shows the five in their order, those ahead
  as their outline.
- **A level is a real constellation with as many stars as its number**, at their true places, from the Pole Star to Orion; above the eighth it stays Orion. The names are as they were.
- **The week's league is a skyline**: each at the height of their points over a horizon, a line where one begins to move up. It takes the place of D223's podium, which showed three and said nothing of how far one was. Up to six have their names under them;
  of more, a list follows.
- **Moving is one scene**: the body one leaves sets, the new one rises, over a night sky, on the week's own screen and when a climb is announced (AUDIT 315). Going down is the same, without a word of blame. No confetti there; a second tap ends it.
- **A memory's rank is a star**, as large as the topic holds, through the thirteen steps it always had, and is called by its magnitude, the first being the brightest: bronze, silver, gold and ice were the leagues' names too. A division (Silver II) is now only a larger star: its
  days say how long it holds.

Points, thresholds, who moves and when are untouched, and so is what is kept.

**Phase 3, *You*, the league in front.** The page opened on the week's figures, and the level, the league, the badges and the map were a card, four tiles and a folded part. Now:

- **The head says where one stands**: the face in a ring that fills as the next level comes nearer, the level's constellation, and the league with each friend at the height of their week. Without a league the head is the face and the level.
- **The map is a picture**: the semester's own sky, its stars lit or not and the decorations where the student put them, and a tap opens the map. No name is on it: at that size none could be read.
- **Four badges on a shelf**, the highest earned first, or the first to earn of each group, and how many of all. A badge is a lens of glass; what goes round it is its group (ticks for Habit, stars for Memory, a cross-hair for Focus, two orbits for Together),
  its lit satellites its tier. The full collection takes the same drawing in phase 5.
- **Your story, Rewards and Flashcards are a list**, each with an icon of its own: a line, one plane of glass, one lit star. The card that named the story a second time is gone.
- Everything that was there is there, in the same words; the exams' bars keep the courses' colours and end in a star.

The shelf reads the badges already announced (D267), not the whole count, which asks the store for everything the student ever did; a look at the page that announces one counts it. The league is read without the friends' levels, which ask each friend's plan.

**Phase 4, icons.** Lucide drew everything, and its `sparkles` stood for AI, for the map, for a surprise, for points and for a comet; behind some twenty icons a tile had a colour of its own, the same in every look. Now there are two families:

- **What one does is Lucide's**: close, add, share. Where one goes is the app's: twenty-one places with an icon of their own (the map, the league, badges, rewards, flashcards, your story, trends, activities, your days, methods, tips, focus, to-do, Spark, the week, exams, the account,
  reminders, the look, your data, connections), on the same grid: one line, one plane of glass, one lit star, always one.
- **Every tile takes the look's accent.** The study tips keep their colours, by the owner's word: there the colour is the topic's.
- **`sparkles` is what AI writes**, and nothing else; a surprise is two dice, decorating a brush, points a bolt, a comet sent a paper plane.
- **A line goes with the size it is seen at**: the grid's own up to 21 px, thinner from 22 and again from 28, where one width for all made a large icon coarse. The place one is in, on the phone's bar, has the heavier line.
- **Two rows of a list never have the same drawing**: with the colours gone, the drawing alone tells them apart (tests/test_lively.py).
- **The sidebar and the phone's bar keep Lucide's**: five signs met a hundred times a day, each already known, and some of them (today, community) are no place of their own.

**Phase 5, badges, rewards, the sky's decorations.**

- **A badge is a lens of glass wherever it shows**: the collection, a profile, a post, the front page, the moment it is announced. The metals are gone: they were the leagues' names, and a tier is told by its satellites. What is still to earn is its outline, with an arc for how far the
  first step is. The collection is a card for each group; every condition and every threshold is there in the words it had.
- **Nothing falls any more.** What was celebrated with confetti lights up where it stands: a thread is drawn round it, each star on it lights as it is reached, and they go out, in a second and a half. Once for each thing, as before; not at all where motion is reduced. The same on the front
  page and in the holidays' gift.
- **A badge is announced by the night**, as a change of league is: it waits engraved, and a tap lights the lens and its satellites one by one. The spin, the rays and the grey screen are gone; the sound and the buzz stay.
- **The eight decorations of the map are drawn again** in the light of the leagues' bodies, each a file of its own (`benchmarks/emblems.py`), and stand where the student put them. While decorating, a free place is a light cross-hair; none is offered under a topic's name, and no name is
  written over a decoration.
- **Rewards**: a ring still to come is its dotted outline, a bar ends in a star and shows none at nothing, a session's rewards in a post are stars.

**Phase 6, avatars.** In ink since D143, a black line round every shape: nothing else in the app has one any more.

- **The same parts, under the same names, in another finish**: no line, the light from the upper left as on the leagues' bodies, hair made of strands, its shadow on the face, an iris and its glint. Nothing saved changes: an avatar is the names of its parts, and each was drawn beside what it
  was before. A skin is no longer a tint of itself.
- **An avatar is a picture of its own** (`web/faces.py`, `templates/face.svg`), at an address that is the names of its parts: drawn once by the server, kept for good by the browser, the same file in every look. It was in the page whole, once for each time it showed, painted by a hundred and fifty rules of the
  style sheet; now a page names it (tests/test_avatar.py). The address says nothing of whose it is.
- **The first background stays the look's colour**, painted by the page under the picture.
- **The maker asks for the picture each choice makes**, from the moment the finger is down on it; the choices of the part shown follow, and so does the flag, which waited for Save. Without the script it shows what was saved, and still saves; before, it followed through the style sheet alone.

**Rejected.** A scale by ratio, as type foundries advise: it moves every page, and the sizes of a screen read at arm's length are a pixel apart for a reason. Sizes by role ("caption", "headline"): this app has more roles than sizes, and the
names would be argued over. Leaving the sizes alone: each new page added one. Magnitudes to a decimal, as astronomers write them (4.7, then 4.3): exact, and nobody would read them at a glance, least of all that less is more. The stars' colours by rank:
the metals again. A friend's place on a globe or an orbit: pretty, and one could not see who is ahead. Three columns on a laptop: the page is as wide as its text, and the days of the month ran into each other. Icons for every thing one does: a close and a share are known from every other app. A star on those too: then it says nothing. A tint by group (settings green, study orange): the rainbow again, and a code nobody would learn. Keeping the metals inside the lens: two signs for one tier, and silver a league's. Stars that fall, in place of confetti: then it is confetti. Avatars of glass, or as constellations: a face is to be known at 24 pixels. Keeping the drawing in the page: a light and a shade on every shape doubled what was already sent ten times by a ranking of ten. A decoration larger on the map, as first drawn: those already placed would have come
over the stars near them, and nothing placed was to move.
