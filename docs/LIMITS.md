# Known defects and limits

Moved out of CLAUDE.md on 2026-12-10, as docs/MAP.md was. Each entry says what a feature does not
do or was not checked on; AUDIT.md has the defects. Read the entries of what you change; update them in
the same commit.

## Limits

- Lectures missed (D343): the app knows only what the student says, and takes a class nobody spoke of for attended. A catch-up as long as the
  class was, one block in two and three questions before reading are choices; on a simulated semester they help most close to the exams, and
  not at all with two months left (`benchmarks/missed_lectures.py`); no student was measured. Only for a course whose lectures are in the
  timetable and whose exam is in the plan. A lecture in two halves is one to tap when no more than half an hour lies between them. Checked in
  Chromium only, at 393 and 1280 px.
- What was taught before a plan began (D344): that a session of an hour and a half goes over two weeks of lectures is a choice, and nobody
  was measured; so is going over the topics before the past papers, whose worth is not in the memory model. A plan made during a day has no
  session that day once its usual hours are past: Today offers a short one. One rating a course stands for all its weeks behind the plan, so
  they fade alike and go in the order taught: what there is no time for is the end of the course, not what its student knows least. A course
  with no lectures in the timetable is still one topic, and so are the lectures given earlier in the week a plan begins in. The names to tap
  come from the course's Moodle, its program or a classmate's list; a week with more or fewer names than lectures is one row, all of its
  lectures. "The last 5" counts its tutorials too. Self-tests done on "taught before …" by a plan from before count for its weeks in turn,
  two by two, whatever they were on.
- The screens shown at once (D325): from the phone's copy of the same day, so for the time of one answer a screen may lack
  what others did since, and keeps lacking it if something was pressed meanwhile, until it is opened again. Only where
  there is a service worker: a private window asks the server for every page. Timed in WebKitGTK and Chromium on a
  computer (`benchmarks/tap_speed.py`), not on an iPhone. The first visit of a device, and of a day, waits as before.
- The day's recap (D252), a receipt since D420: its memory days and chances are the memory model's estimate, a flashcard's recomputed with
  today's parameters; a day counts the answers of local midnight to midnight, not one session's.
- A phone's whole screen (D315): the band behind the clock has the colour the page asks for, one colour, never a
  picture. It was checked in Chromium with an iPhone's insets drawn over the page, not on an iPhone: which of the three
  places iOS 26 reads comes from others' reports, and whether it repaints an open page's band as the sky moves is
  unknown here. On the owner's iPhone, in a picture of 31 December, it stayed lit over a page dimmed by a sheet: a WebKit
  engineer calls that a matter of Safari's design ([302272](https://bugs.webkit.org/show_bug.cgi?id=302272)), and no way
  for a page to dim it was found. By day the maps keep a light band over their night, as whether iOS turns the clock white over a dark one
  is not known; pulled up past its end, a page shows the look's own ground only once it is near its foot. A week's
  titles break inside a word where the browser cannot hyphenate (D250).
- The spaces of the pages (AUDIT 227): `benchmarks/spaces.mjs` measures words, buttons and cards in Chromium with the
  demo's texts; a longer course name, a larger text size on the device or another browser's font can still crowd a line.
- The places side by side (D401): tried with real touches in Chromium and with touches made by a script in WebKitGTK, not
  on an iPhone, whose own handling of a finger is not in either: there a slanted swipe may also scroll the page a little.
  What comes in is the phone's own copy of the page (the screens shown at once, above): a day's first visit, a private
  window or a device without a service worker shows the place's name until the page is there, and in the three seconds
  after a change it may still be as it was before it. It is a still picture, trimmed at the screen's foot, and it opens at
  its top. The 24 px at each side are left to the phone. At a quarter of a laptop's speed a swipe's slowest frame took
  about a tenth of a second (67 to 117 ms, `benchmarks/place_swipes.mjs`). A third of the screen, and how fast is fast,
  are choices.
- The calendar's gestures on a phone (D294): tap and tap again, hold and drag, a page per swipe and the pinch were
  checked in Chromium with touch events at an iPhone 13's size, not on an iPhone. If Safari starts scrolling before the
  second finger lands, that pinch scrolls instead of zooming; lifting both fingers and pinching again works. Since
  AUDIT 207 Safari's own gesture events are refused over the calendar, so a pinch there should not zoom the page;
  Chromium sends none, so this too waits for an iPhone. On an iPhone the buzzes (the end of focus, a card's answer)
  are a switch's tick, which Safari 18 and later give, not checked on a device.
- The lectures' own graphs and definitions, in Pictures and in Fill the gap (D308, D327, D345), need PDFs whose text can be read. Of 41 public files
  (`benchmarks/lecture_pieces.py`) three decks whose pages are pictures and two exercise sheets give nothing, and the page says
  so. PowerPoint files are not cut. The words come from how the author set them: where nothing is in bold or italics there
  is nothing to hide, and a word raised for the voice may pass for a term, a table for a figure; of the figures with a name in these
  files and in 64 lectures of other subjects, about one in ten shows little of it, judged by eye (`--sheet`, AUDIT 293): the tap that drops
  one is for that. Nor is everything asked that could be: a photograph or a drawing put on a slide without a caption is asked only by the words
  the page writes on it, and what stands on a deck's first two slides is not. A lecture's versions are one when their names differ only by
  "students", "solutions", "annotated" and the like (D342); on a scanned page the letters are a machine's reading. A statement is set again in a narrow column only when every sign of
  it is carried over (its ink is counted); else it is the page's own cut, left out where a phone shows it small and the file
  has eight others. Letters whose font gives no names (a scan, some old files) are not read. Two terms for one thing, in two lectures,
  may both be offered as answers. The owner's dashboard counts the PDFs looked through, those
  with something to ask, of what kind, and those that could not be read (AUDIT 250).
- The games' questions (D360) are written by a model. The strongest one's are checked by nobody before they are played, only looked at for their shape; the small
  one's (D368) are answered again by the same model, which can be wrong twice in the same way. How good the small one's are had not been seen when it was released: the owner
  compares them on their page. The real model had not written one when D360 was released, and what a call costs is an estimate until the owner's page on AI has an average of its own. A lecture is
  its text: what is only in a picture, on the board or said aloud is not asked, and a scan has none. A file is read to 300 pages and 400,000 characters; one
  that holds a whole semester makes parts with a number, not a name and not a week, so "all the lectures so far" has the chapters to come in it. A lecture
  has ten questions and ten sentences at most: who plays one every day soon sees them again. Eight lectures a day are written for one student by the strongest model, sixty
  in all, and none for anybody once the whole of the month's cap is used; a lecture the small model wrote is not written again by the strongest; those written before go on being played. PowerPoint files are read, not cut into pictures; .doc and .ppt of before
  2007 are not read, nor files on another site than the Moodle's, nor its lessons and quizzes.
- What a lecture says is read by rules (D346) for Pictures alone since D360: its years and what is under its titles, in English, French, Italian and Spanish. Of 64
  public lectures of other subjects 8 give a round by themselves, of 40 of mathematics and computing 2 (`benchmarks/lecture_pieces.py --facts`). It is asked as
  the lecture says it, right or wrong; a point under one title may be true of another. What a word means is still read and kept, and asked by no game. "No use as
  a question", there as in the other games, is for the student who taps it, not for the class.
- The app's own drawings, in Pictures (D345), are of algebra, analysis, probability, programming and machine learning alone, and a lecture is told
  by words of its first twelve thousand characters, in English, French, Italian and Spanish: of forty public files of those subjects nine get none
  (`benchmarks/lecture_pieces.py --drawings`). A course nobody has read is told by its topics or its name, and may be drawn more, or less, than was
  taught. The notation is the app's.
- Fill the gap (D307) reads formulas written as LaTeX: one written in words, or in a photo, is not played. Its check
  knows algebra, not mathematics: sin²x + cos²x is not 1 to it, nor is a series its sum; the student can say theirs is
  the same. A formula wrong on a card is wrong in the game.
- The size of text and icons (D329) is a phone's: a computer has its browser's zoom. It is one for all the phones a plan is
  opened on. Tried in Chromium as a phone, not on an iPhone. A formula too long for its box breaks after its equals sign or
  another relation; one without any is made smaller, to about half its size, and past that it is cut (AUDIT 256).
- The student's own calendar (D305) is read every few hours, not at once: a meeting added now is planned around after
  the next read, or after "Read now". The other way, a calendar app reads the plan's feed when it chooses. Tried with
  files written as Google writes them, not with a live account.
- A task that comes back (D304) every month keeps the day it came to: one due on the 31st comes back on the 28th of
  February, then on the 28th. Its reminder reaches the phones and computers with reminders on; none, and it is only
  on its card. A task renamed in Settings is a new one: its steps, repetition and reminder stay with the old name.
- A session's length (D303): the memory model knows a review's grade, not its minutes, so a self-test made longer
  counts more of the week's hours and gives its topic no more memory. A session cannot run past midnight. The edge
  held by touch was checked in Chromium with touch events, not on a phone.
- Whole days marked as free (AUDIT 209): only whole-day events are read so; a timed event its calendar marks as
  free is still busy, because a university's export may mark its classes that way.
- A week's summary and flashcards (D260, D369): made when a student asks, twelve weeks a day each at most; made by models and
  checked (the cards) against the files, never by a teacher; made by a student who said yes to AI and given to
  every classmate with the same files (D263); within the month's AI cap (D368). A classmate is one whose course has one of the same files, or whose
  timetable has the same lectures and who said yes (D392); without either nothing reaches them. Who asks a second time while the first is being made waits for it on that server alone: started again, it is asked again. From all of the week's files since D360, 60,000
  characters of them together. Tried with fake models only.
- The class known by its lectures (D392): tried on made-up timetables only, as six systems write them, never on two real students'. It needs one classmate with Moodle here, three lectures or more, and a timetable
  read from a link or a file. What a class is told by are shares chosen, not measured: one lecture in three by the event's name or the university's address, four in five when the place is only the
  university two students typed. Two groups at one hour, with no room and no name of their own, look alike: the student is asked, and can say no later. A course linked before this release is known to its class
  from the server's first look at Moodle after it. A new file on Moodle changes a classmate's topics within the hour.
- One reading for the class (D263): given only when a classmate's reading is the same (the same files, course name
  as typed, language); the plans that said yes are read first only within one look. `benchmarks/class_pipeline.py`
  uses stand-in models and the demo's Moodle, so its 10 calls and 1.868 $ (by Opus 5.5, D270, D360) are the pipeline's worst
  case for lectures of 24,000 characters under an assumed two characters a token, not a bill. A class of 6 courses can need
  more than the month's share of the default cap; the small model goes on after it (D368), and only the whole cap stops it.
- Lighter pages (D279): measured in bytes (`benchmarks/page_weight.py`); the time a phone takes was measured on a
  slowed Chromium and varied by a third between runs, so no time is claimed. What is below the screen is drawn
  once scrolled near on browsers with `content-visibility` (Chromium, Safari 18); others draw it at once, as before.
- Today's feed (D278): four activities; a session shown to followers only, when the student said so; a session ended
  whose page was never saved stays an activity without effort, progress or the words of its aim (D318). Badges and the day's cards are
  activities since D282, under the same choice: a badge once, when it is announced (one earned while the student
  does not open Today, You or a review waits for that page), at most three at once; the day's cards after ten
  answers or once none is left, so a short review left half done is not shown.
- A class's deck (D276): only for a course linked to Moodle, or of a class that is, by its lectures (D392); a card's later changes reach the class when shared
  again; the copies a classmate has stay theirs when it is taken out. Three flags hide a card, whoever they are.
- Moodle's subsections (AUDIT 197): read from the web service's `component` and `itemid`, else by name; tried on
  made-up courses of Moodle 4.5's shape only.
- Busy now (D275): from now to five minutes, today only, past midnight cut at midnight.
- A week's curiosities (D271): only weeks summarised since; a model's, checked against the files by no one.
- Formulas on a phone (AUDIT 188): a formula set apart is made smaller to fit down to two thirds of its size, then
  scrolls; a formula within a line cannot break and can still run past a narrow card. On a touch screen the panes
  are solid, not frosted; that this ends the blank panes seen on an iPhone is not verified here.
- An achievement announced (D267): only on Today, You and the cards' review, one at a time; the sound and the
  buzz need the tap that reveals it; an iPhone's buzz is a Safari 18 trick, not seen on an iPhone here.
- Pointing at something (D268): only on the owner's marked devices; a device's mark is a cookie that lasts a year.
- The tips as stories (D404): fifty-two drawings and a line for each tip, checked against the tip's words and sources, not with students. A button speaks of the student's own courses only where the plan holds something to speak of, and the
  page says nothing of which tips were seen. Checked in Chromium only, with a finger, the keys and without the script.
- A profile's achievements (D269): seen by its owner and their accepted followers only.
- The six questions (D382) set what the app already had; no answer is known to make anybody study better. What one changed
  is counted on the sessions still to come, so the same answer says other numbers another day.
- The diary of the days (D381) holds what a student taps, rounded, from memory; the app cannot read a phone's screen time.
  About one time in ten it says that something stands out when nothing does, and it needs weeks to see what does. It finds
  what went together: weekends, exams and moods are not told apart.
- The rounds with the class (D379, D380): the right answers are in the page and the time is the page's own, so who wants to
  cheat can. Two classmates with different files of a course, or one who left a question out, may be asked other things and
  are not compared. A deck's round is one's own. A surprise round needs a lecture's questions newly written, by somebody who
  asked for them (D369): a class that writes nothing has none. Nobody has played one yet.
- Sure, or a guess (D423): counted in Quiz and Mix alone, and from the first "?" on. A mistake one was sure of comes back after
  a week, the one delay its study tried, on questions of general knowledge; nobody has measured it on a course. Of four answers a
  guess is right one time in four, of two one in two: the end of a round counts them together. What comes back waits for
  a round of its course: no notification says it.
- Quiz and Mix (D264): recognising, no points; on a deck a wrong answer is another card's, the most like it since D360, so two
  cards that say the same can make two right answers, the card's own taken as the only one.
- Moodle on its own (D259): the server looks once a day per course, so a file put on Moodle reaches the plan within
  a day, not at once; a key Moodle stops accepting is said at the next tap, not by the round; a new file's
  flashcards are still made by a tap (D248's cost). Tried against the demo's made-up Moodle only.
- True or false (D261): as Match, recognising and no points; a statement shown false can be true in other words
  (two cards that say the same), the card's own answer being the only one taken as right.
- Match (D257): a round is recognising, not recalling: it changes no card's schedule and gives no points; six
  cards a round, both sides 90 characters at most; the best time is kept per course on the plan.
- The review as a game (D258): a hint hides each word's letters after its first, so a one-word answer of two
  letters is half given; the run of answers in a row lives in the address and starts again on a new visit;
  the bar of how far through counts every answer of the day, not only this course's or week's.
- Points for flashcards (D249): +1 a card answered, at most 20 a day, in the level and the league; a deck of
  easy cards made for points earns them too, within the day's 20. The day's cards shared as a post show counts
  only. Whether points make students review in their free time is for the pilot. Checked in Chromium only.
- Flashcards to Anki and from it (D391): opened with the library of Anki 26.11 on a computer (`benchmarks/anki_opens.py`), not in its window nor on a phone. What is remembered of a card comes
  only with the tick Anki asks for, and Anki may ask to turn FSRS on. At most 60 MB of photos in a file, the cards after them without theirs. The other way brings words only: no photo,
  no memory, no card longer than 300 characters in front and 600 behind, 2,000 cards in all.
- Flashcards by the middle model, made once a class (D248): Sonnet 5.5's cards and Opus 5.5's (premium) ran against
  a fake provider only, so how much better Opus's are was not measured. A file's cards are given to a classmate
  only when the text read from their Moodle is the same to the character; a teacher's file posted again with one
  change is a new call. The pilot's month (`benchmarks/syllabus_cost.py`) bills every answer's whole cap and
  assumes three new files a course a week and cards from every one by everyone: an upper bound, not a forecast.
  The cards of a file come from all of it since D360, 150,000 characters at most of what is chosen together.
- Flashcards from the file picked (D247): the runs of a proof and the check ran against a fake provider only. The
  rules read the notes, never a course's files (AUDIT 177). Checked in Chromium only, at phone size and 1280 px.
- The day of an exam (D246): a free block before it goes to it, which costs other exams a little on the benchmark
  semester (the lowest recall at an exam 0.793 against 0.829 at 15 hours a week). A busy time held to be moved on a
  phone (AUDIT 175): a swipe over it is scrolled by the script, without the browser's own bounce at the ends. Checked
  in Chromium with touch only, not on a real phone.
- Pointing at a part of a page (D244): the CSS path is the page as it was built when tapped, and may point nowhere
  after a template changes (its first 200 characters find it then); copying for Claude needs a secure page and a
  clipboard, otherwise the text is there to select in its box; the privacy page's line was approved by the owner on 2026-12-11 (C2).
  Checked in Chromium only, at phone size with touch and 1280 px, light and dark.
- Study rooms (D241, D418): who is in is as fresh as each page's heartbeat; a room's link works for anyone who has it
  until the room ends, with no taking it down. Who opens it without a plan gets one of their own, kept in that browser: a
  friend whose plan is in the app on an iPhone's home screen is not known in Safari, and signs in or begins a second
  one. Checked with the tests and with two browsers on one computer, not between two real phones.
- Asking each other in a room (D428) needs the same lectures: who came by the link without a plan, or has another
  class's, is not asked and not told why. Who is not in a pause hears that they were asked within half a minute. To
  talk it over one must be at the same table or on a call. Not tried between two real phones.
- A session thrown away (D417) can be taken back for a quarter of an hour, unless the server restarts meanwhile.
- A course's room (D240): classmates are matched by the course's name as each wrote it (ignoring case and spaces),
  their university's first; a course named differently is another room. The tutor's first answer ran against a fake
  provider only and is one of the coach's answers of the day. No notification when a question is answered.
- Flashcards by topic (D239): the cards made before have none until moved; the notes' subject the model names was
  checked against a fake provider only; a topic's case is matched for Latin letters only; deleting has no undo.
- The coach as a tutor (D238): ran against a fake provider only; a course's files are matched to a question by their
  titles' words; without them it answers from general knowledge, which it says. The links to ChatGPT and Claude carry
  the words in their address as those services take them today; Gemini's are copied. Checked with the tests only.
- Time away is studied time (D236): a clock left running while the student does something else counts, up to
  twelve hours; the diary's minutes can be changed before saving. Checked with the tests and the server's numbers, not
  yet on a phone left on another app.
- The product runs the assistant (rules); the FSRS + AO* planner is the research
  reference and saves about one session in twenty on its own objective
  (`benchmarks/rule_vs_planner.py`, AUDIT item 36). Do not present the search as
  what makes the product better; `docs/PRODUCT.md` is the product plan.

- Two memory models (D52): the product's plans and flashcards run FSRS-6, the research
  planner and every row of `benchmarks/rule_vs_planner.py` FSRS-4.5, so the numbers
  below that come from it are FSRS-4.5's. Scored by FSRS-6, a plan made with FSRS-6 is
  not better on every measure (`benchmarks/fsrs6_product.py`: at 15 hours a week, 44
  of 69 topics at 90% against 50, the lowest recall 0.793 against 0.792). FSRS-6 was
  chosen for its forecast, not for the plan.
- A student's own parameters (D53) are measured on made-up students only: how far real
  students are from the population, and how they grade, are assumptions in
  `fitting.py`. The gain there is small (log loss 0.0035 lower at 400 answers) and the
  plan's topics keep the population's parameters.
- CP-SAT was tried against the rules (D54) and lost: a few more topics at 90%, a much
  lower floor. The product keeps the rules and never imports OR-Tools.
- Quick self-tests (D48) count as full reviews in FSRS, which ignores a review's
  length: part of their gain in `benchmarks/rule_vs_planner.py` (52 of 69 topics at
  90% instead of 51 at 15 hours a week, 53 before D183 kept the time around exams free) is the
  model's, not the student's.
- When the student studies best (D45) moves which topics reach 90%: with evening
  sessions, 45 of 69 instead of 51 at 15 hours a week; mean recall at the exams is
  the same within 0.005 (`benchmarks/rule_vs_planner.py`).
- The time around an exam (D183): the hour before and the half hour after are choices, an exam typed
  by hand is taken to last two hours; on the benchmark semester it costs one topic at 90 % with quick
  self-tests and one with Algebra 3 weighing more (`benchmarks/rule_vs_planner.py`).
- Holidays (D184) are read from the timetable's gaps: seven days without a class of the plan's courses
  or of a course with an exam, between two days with one; seven days and asking two weeks ahead are
  choices. The weeks after the last class are never a holiday. A rested holiday moves its sessions to
  the days after it, as a pause does. Checked in Chromium only, at 1280 px and phone size.
- Courses without an exam (D185) are every course of the timetable with no exam found, a club among
  them; a date given plans one. Checked in Chromium only, at 1280 px and phone size.
- The planner beats a fixed-0.90 scheduler on durability past the exam, not on
  exam-day recall; say so wherever results are quoted.
- With lectures in the calendar, a topic is one week of one subject (a week with more
  than three hours of its lectures is split, D50), reviewed in one
  block and starting "seen once and shaky"; each window considers at most four
  topics (METHOD.md §7). A semester takes about half a minute to plan.
- Sessions not reported count as done as planned, except a self-test a day after it
  ended, which counts as unknown and gains no memory (D44). In `cps web` a report reaches the
  feed; in the Streamlit page it does not. Since 2026-12-10 the pilot runs at repetita.eu on the
  owner's Hetzner server in Helsinki (docs/HETZNER.md, checkpoint C1 of docs/ROADMAP.md), behind
  Caddy with Let's Encrypt; its e-mail goes through OVH's mail on port 587 (AUDIT 163). The GitHub
  deploy is not set up, and no student has used it yet. The privacy page's lines since D133 (AUDIT 123) were approved by the
  owner on 2026-12-11 (C2). Google Calendar
  refreshes a subscribed feed on its own schedule, often hours apart.
- The exam forecast and each self-test's gain (D24) come from FSRS with population
  weights and a guessed starting state; they are estimates, rounded to 5 %, and say
  so. Study load (D23) describes work, not learning.
- Motion (D30): page transitions and the sliding tab pill need cross-document view
  transitions (Chrome, Edge, Safari 18.2+); elsewhere pages simply load. Checked in
  Chromium only.
- A course's topics (D81), a whole course page (D83) and a semester's program (D90) are
  read by rules; a list without weeks is spread by lecture hours, each topic running to the next (D187),
  an even pace no course keeps. Two real programs were tried (the owner's, not in the repository; AUDIT
  items 74 and 122, the first year's since D180); the other shapes are written for the tests. Weeks count the timetable's weeks
  with lectures; a schedule's dates place topics first. A PDF is read for its text only
  (no OCR), within 10 MB and 80 pages; a PDF crafted to make pypdf work long is not
  stopped. Course names and classmates' lists match by the words as written.
- The tips on the brain and on motivation (D91) rest on abstracts; most are single
  laboratory or animal studies, and say how far they carry to a semester is not known.
- Moodle is never signed in to with a password (D92): links, the calendar export and the program
  import; since D208 a student's own key reads the courses they linked, read-only (docs/CURRICULUM.md §5a
  says what a university's agreement would add).
- The workload check (D86) counts the timetable's lectures and the plan's sessions, not hours logged
  alone; credits are a typical student's workload. A plan begun a week or more into a course counts
  from its first day, the credits' share by the days left to the exam (D186), a choice. A week
  of Courses (D88) is "reviewed" once one of its sessions is done. The phone's bar has five
  tabs and Spark is in the top bar (D97), checked in Chromium only.
- The app opens on Today for everyone again (D124; D102 had opened on the feed), checked in
  Chromium only; a home-screen app added under D102 may keep opening on the feed until it is
  added again.
- The memory loop's first slice (D125) is the model's estimate with average weights, said on
  each card: the chance of recall is shown only after the answer, so D55's calibration is not
  anchored; "against the odds" is a recall the model gave under 50 %, a threshold chosen, not
  measured; with a plan that reviews at 90 %, most answers read "as forecast", and the
  surprises come after a lapse or a missed week. Whether the loop keeps students on their plan
  is for the pilot (docs/PRODUCT.md). Checked in Chromium only.
- Studying together (D127): a pair's count and "studied today" give away each one's days
  studied, as a group of two gives away its hours; checked in Chromium only.
- The stakes and a curious start (D128) rest on two laboratory studies (money as the reward,
  trivia as the questions); the 90 % day assumes a recall graded good, with average weights.
  The opening question needs cards in the session's week. Checked in Chromium only.
- Reminders that vary (D129) rotate their lines in turn; Duolingo's study chose templates by
  results as well as freshness, so whether rotation brings sessions here is for the pilot.
  Not tried on a real phone.
- The study map (D133) loads OpenStreetMap's tiles, which see each viewer's internet address and
  the area viewed, with no guarantee of service; places are what students tapped, not checked,
  and cannot be reported yet; a count of one at a small place can tell who is there. Checked in
  Chromium only, with tiles loaded.
- Unannounced moments (D130): a month and three answers are choices; the month is the memory
  model's estimate with average weights. A week with every topic above 90 % was rejected:
  on a plan followed exactly, some topic is always below it. Checked in Chromium only.
- A new semester's timetable (D131's recap leads there) begins with none of the topics of the one before, nor what was
  remembered of them. The sessions, their words, the flashcards and the recap stay.
- The semester recap (D131) counts what was reported or logged, as You does (D332); its memory
  figures are the model's estimate. The share sheet was not tried (headless Chromium has
  none); the copy button was. Checked in Chromium only.
- Repair and pause (D126): the two days and the 25 minutes are choices, not measured; a pause
  moves the sessions it displaces to the days after it, which near an exam means more in fewer
  days. Checked in Chromium only.
- The full check's fixes (D106) were checked in Chromium only, at 320 to 1280px with touch
  emulated, not on a real phone nor with a screen reader. Tap areas are asked of the page
  21px above and below each control: 47 controls on 17 pages still answer over less, where
  controls sit close. The tab bar's labels are 11px under 376px (401px in French), 10px
  under 341px; the rest of the text is 12px or more. Dark mode's buttons keep 4.5:1, darker
  than Apple's blue (D78 kept 3.3).
- The first run (D107) was checked in Chromium only, at phone size with touch emulated and at
  1280px, not on a real phone; Strava's flow is described from teardowns, not tried. It costs
  taps: 8 from the home page to Today since D419, 11 to a first session saved (9 and 16 before it, AUDIT 155); 6 and 9
  with a face or a finger (`benchmarks/screen_load.mjs`, `FACE=1`, a made-up one: no real phone's was tried). Every step
  after the account can be skipped. Whether it brings students back on day 7 is for the pilot.
- The lighter first run (D309): a half-day is 8:30 to 12:30 or 14:00 to 18:00 for everyone, until moved on the
  calendar. An exam typed with no timetable is planned as one topic, a few long self-tests far apart, until its weeks
  come from Moodle, a program or by hand: its first plan looks almost empty, and is. The recall shown counts every
  planned self-test as recalled, is rounded to 5 and never says more than 95 %. An exam with no day at all is not kept.
  The questions about the people come later, so fewer students may choose a handle: for the pilot to say. Checked in
  Chromium only, at 360, 393 and 1280px, light and dark, not on a real phone.
- A page for each timetable system (D390): the calendars' steps are their makers', read on 2026-12-30, and change when they do. The one tap for Google Calendar uses an address its help does not
  give, not tried with an account; the one for an iPhone was not tried on one. Outlook and Android have the steps alone.
- The timetable and Moodle step by step (D333): the taps are from each maker's help, read on 2026-12-24, not tried on
  each system; a university may show them otherwise or have turned the export off. CELCAT, TimeEdit and others have no
  steps of their own, only what to look for. Which system an address is from is read
  from its host and folder. Brought in the middle of a semester, an exam the student had typed under another name than the
  timetable's is there twice until one is taken out. A date typed by hand gives way to the timetable's when there was no
  timetable. Pasting in one tap was tried in Chromium, not on an iPhone, which asks once more.
- Italy's universities (D363): the three systems read from a page's address (EasyStaff's portals, corsi.unibo.it, University
  Planner) were never tried on a real one; what they answer was read in open-source projects, one of which says it may no longer
  work, and nobody promises it stays so. Sapienza and the Politecnici di Milano and Torino have no calendar that was found. Of the
  ninety-nine universities four did not answer when their site was looked at (named in `cps/universities.py`), and a Moodle with an address of its
  own is known for eight; one split by school or by year is found only by its address. An exam has one day in a plan: of several "appelli" the student gives
  the one they aim at, and changes it by hand if they put it off.
- How the code works (D109) runs demo.py's small example, whose optimum leaves the week free (five
  evenings cannot reach the target); the page says so. Its figures, and the science page's, draw
  themselves only where the browser ties animations to scrolling (Chrome, Edge, Safari 26);
  checked in Chromium only, at phone size and 1280px. From D120 to D407 the explaining pages had no sky; they wear the plan's look now.
  The 3D (D111) is CSS only and still where motion is off; what a tilting card costs a slow
  device was not measured. The scenes that run as they are scrolled through (D112) need scroll
  timelines too (elsewhere each is complete, its steps a list); the search's disc draws the 114
  nodes AO* opened and the states its best plans reached, not every state it produced. The
  technical pages' panels are solid whatever the glass setting (AUDIT 94). The science page's
  scenes (D113) run the same way, checked in Chromium only; its landscape starts at topics that
  hold 3 days, because FSRS-6 treats a review on the same day apart.
- How it works (D116) is a likeness: the garden's water is the memory model's estimate with
  average weights, and each chapter says where its picture stops. The month to plan (D121) has three
  made-up courses; there and in the cramming chapter a revision works with the chance its recall
  gives, as an expected value (not one student's luck), and since D142 the app's plan is its
  self-test rule and a last pass before the exam, standing for the exam practice it plans (D46),
  each comparison at equal effort. Its sentences are kept under 25 words by a
  test; its wording is the owner's to review, and the Italian was not written by a native speaker.
  Its 3D is WebGL (D117), checked in Chromium only with software rendering, at phone size and three
  laptop sizes, light and dark, with motion and without, the month also without a script; not on a
  real graphics chip, a phone, Safari or Firefox. Without WebGL or a script a flat drawing shows instead. What it costs a slow device
  was not measured. The plants (D119), a rosette when light and a plant of light when dark, and their
  glow and flowers are choices of taste. The explaining pages' layout (D118, D120) was checked in Chromium only, at two laptop
  sizes, four shorter laptop windows (to fit its panels) and a phone's; on a laptop the pages are 10 to 18 %
  longer than D118's, each pinned panel holding the window for four fifths of a screen of scrolling;
  the lit step follows the scene's part, not exactly the window's middle. How it works (D121) is
  17.3 screens long at 1440 × 900 and 12.0 on a phone since D146's chapter on the evenings (15.3 and
  10.7 before it; 23.6 on a phone before D142's scenes stopped pinning there); a chapter's words still fading in as they enter leave a band empty for a moment.
- The evenings redrawn (D146): the dials, the tubes and the card of lights are the owner's choice
  from a page of four designs, drawn from the worked example's week (the same lectures every day,
  one block an evening) and three made-up topics; the tubes are FSRS-6's estimate with average
  weights, every revision a success, on a scale from 80 to 100 % that the figure says. Checked in
  Chromium only, at phone size and two laptop sizes, light and dark, with motion and without.
- The student's avatar (D115, D137, D150, D351) has eight skin tones, twenty-five hair styles (a fade, a mullet,
  curtains, locs, cornrows among them), six eyes, five brows, five mouths, seventeen things on the head, eight
  details (one at a time), ten kinds of clothes, eight friends, eight places and a background, a choice and not every person; it
  is shown on the student's own pages, in How it works and, since D153, on their posts and profile
  in Community once saved with a profile (before that, the initial on a colour). A flag of where the
  student is from, which they
  choose (none until then), is a round badge on it and on their initial in Community; the
  countries' names are in English; flag-icons 7.6.0 (MIT) is shipped with its licence.
  Since D403 it is a picture the server draws: without a network, a choice never tried before does not show in the
  maker, and without the script its preview shows the avatar as saved. Checked in Chromium only.
  Since D283 its outlines are smooth curves, a point kept where a style has one, checked by the angles
  where curves meet for eight hair styles and the beard only; "Surprise me" draws at random among the
  parts, with no taste of its own, and a browser without `:has` shows the surprise only once saved.
- The front page (D365, D366): its pictures are the demo's made-up class, in light and dark as the device asks, taken again by hand (`benchmarks/landing_shots.mjs`)
  when the screens change; its curves and the session it explains are FSRS-6's estimate with average weights; the round's questions are examples written by hand or drawn by
  the app's rules, not read from a lecture; the classmates, the league and the avatars are made up. The marks' study is an average over 222 classrooms, not a promise, and the
  app never sees marks. Played through in Chromium only, at 393 and 1280 px, light and dark, in four languages: its sounds were never heard on a phone. On an
  iPhone it moved in jerks; since AUDIT 312 the device moves the neurons and the signal by itself, not seen there again yet, while the places of a focus session are painted frame
  by frame, slower on a phone that saves power. How many start from it is counted in opens, not in people (D357).
- Crests and the league (D189): every threshold, the 50 and 100 points, the level's step, three up and
  three down, three days, three diary sessions a day and Today's three days are choices, not measured.
  A league is among friends who follow each other back, on until left; the privacy page's line was approved by the
  owner on 2026-12-11 (C2). Points are what students report: two friends can report sessions never
  studied. A friend's level counts their badges as their You last computed them. Whether a league
  brings more sessions or more anxious ones is for the pilot. Checked in Chromium only, at 1440 × 900
  and phone size, light and dark, in English, French and Italian.
- The front page's week (D191) is the planner's on the sample timetable, kept as data and checked against the planner by a test; its day off is a real switch.
- Rewards to unlock (D206, D350): the thresholds (5 to 120 sessions timed with Focus for the rings, 1 to 105 for the
  fourteen gifts, levels 2, 4 and 6) and the looks are choices; whether they bring more timed sessions is for the pilot, and
  a reward for time on the clock may reward leaving it running. The demo's students log without the timer, so theirs start
  locked. Checked in Chromium only, at phone size and 1280 px, light and dark.
- A course's file opened in the app (D422): tried with a made-up Moodle, in Chromium at phone size and 1280 px and in
  WebKitGTK 2.52, never with a real Moodle nor on a real iPhone. It needs the student's key, and a file of 30 MB at
  most: a video opens on Moodle. Only PDFs and pictures are shown as they are; a presentation or a document by its
  words, without its pictures. The links inside a PDF are not live, and one that leaves out the letters of a Chinese,
  Japanese or Korean font may miss some. Moodle does not count it as seen, for a course that ticks off what is opened
  there. Four files are asked of Moodle at once, for everybody: a fifth waits. PDF.js 4.10.38 is two years old, kept
  because what came after needs WebAssembly; a page of ours cannot run a script hidden in a PDF.
- A course read from Moodle and planned (D208): with the student's own key, before any university's
  agreement (the owner's choice; docs/CURRICULUM.md §5a); tried against a made-up Moodle only; a
  university can turn its mobile service off; with single sign-on the key may appear only after the Moodle
  app is used once. The model's plan ran against a fake provider only; 0.009 to 0.013 USD a course with
  Haiku (`benchmarks/syllabus_cost.py`). The privacy page's lines were approved by the owner on 2026-12-11 (C2). Checked
  in Chromium only, at phone size and 1280 px, light and dark.
- The backbone (D213): a file goes in the week it was put on Moodle when the course's files went up over three
  of its weeks or more, a weekend's for the week after, unless the file or the course's calendar says another (D340). A
  teacher who uploads a week ahead, on files that say no day, puts them a week early. Checked in Chromium only, at
  1440 × 900 and phone size, light and dark.
- A file's number (D316): it is counted on the timetable's classes of its kind when the numbers reach 70 % of them, or
  of the weeks; tried on made-up courses of seven countries, not on a real one. A timetable that names its classes in
  words the app does not know has them all counted together; a word it does not know leaves a file for the whole
  course, where the student can move it. A course the model planned before keeps its weeks until its files change or it
  is read again.
- What a file is about and when it was taught (D340): read from the first lines of its text, tried on the owner's seven courses, all
  of one school and one semester, and on made-up ones of other countries. Notes written by hand or scanned say nothing: they keep
  their file's name, with what the course's calendar lists for that week. A PDF gives no sizes of type here, so a title is told from
  what stands under it by words: one with no number, after its teacher's name in small letters, on the only file of a course, can be
  taken for that name. A first page's day counts only when the course met that day, or near it; slides made again at the end of the
  term, all with that day, are placed as before. The calendar is read from a file that says it is the course's syllabus or calendar, in its
  first 12,000 characters, and used when six in ten of its days are days of the timetable's classes. A course the model planned
  before keeps its topics until its files change or it is read again.
- A file on Moodle is read once for everyone it is listed to (D348), by its address, size and date: the first of a class waits for its reading, some
  40 to 60 seconds for twelve lectures here (`benchmarks/class_reading.py`), each one after 0.3; courses still wait their turn in one queue.
- Reading Moodle in a queue (D215): the owner's 502 on "Plan all my courses" was on the demo's free host, not
  reproduced here; whether memory or time stopped it is in the host's logs, the owner's. One reader per process
  makes a student wait behind another's courses; the queue is lost on a restart, its courses then said stopped.
- The pledge (D227): the source tested plans that say when and where, not a signature held on a screen; 1.5 s, three
  days, an hour after a class and 25 minutes are choices. Checked in Chromium only,
  at phone size and 1366 px, light and dark, held with a pointer and without the script.
- The constellations map (D226): a star is the model's estimate with average weights from answers the student grades;
  three answers and 80 % are choices; the shapes are drawn, not meaningful; flashcards do not move a star. Checked in
  Chromium only, at phone size and 1366 px, light and dark.
- The name (D235): Repetita, the owner's choice, not searched in a trademark register from here; the package, command,
  repository and the demo's address keep their working names. `www.` leads to the bare domain.
- E-mail and AI for the launch (D234): on the pilot's server one test e-mail through OVH's mail reached a Gmail inbox and
  Claude Haiku 5.5 answered one test question (2026-12-10, after AUDIT 162 to 165); HETZNER.md's Brevo example is not
  checked from here.
- A session sent as a link (D233): its page is public to anyone with the link for thirty days or until taken down, never
  listed by search engines; the preview's picture is the app's icon (the poster is drawn on the device that opens the page,
  and a chat asks the server; a PNG made there needs a library, the owner's call);
  WhatsApp's preview was not tried; the privacy page's line was approved by the owner on 2026-12-11 (C2). Checked in Chromium only, at
  phone size and 1366 px, light and dark.
- Visits and comets (D232): only friends of the league, with the owner's yes; a visitor sees a friend's courses, which of
  their weeks are lit and how bright, never a topic, a percentage or a date; one comet a day, a week and thirty kept are choices; the privacy page's line was approved by the
  owner on 2026-12-11 (C2). Checked in Chromium only, at phone size and 1366 px, light and dark.
- Decorations (D231): the eight shapes, their levels, a dozen, the clearances and the lattice are choices; a decoration never
  covers a star: where one came to stand on it (D396) it is drawn in the nearest empty place. Checked in Chromium only, at phone size and 1366 px, light and dark, with a pointer, a finger and without the script.
- The map (D230, D396): a topic shares its week's light, the model knowing a week, not each topic; where on its ring a star
  stands is for the eye, and its threads say nothing of what rests on what; a course's name longer than its side is cut.
  Checked in Chromium only, at phone and laptop sizes, light and dark, with a
  pointer and without the script; two fingers on a real phone were not tried.
- Study methods from students (D229): a student's experience, not a study, which each card says; reported, hidden and
  reviewed as any post; two to five steps, 120 minutes and twelve shown are choices; the privacy page's line naming them
  was approved by the owner on 2026-12-11 (C2). Checked in Chromium only, at phone size and 1366 px, light and dark.
- Study methods (D225): five sequences of steps tested in parts, not as sequences; the explaining one rests on practice
  (the Feynman technique); "works best for you" compares the student's own answers over three sessions or more, a
  choice. Checked in Chromium only, at phone size and 1366 px, light and dark.
- The posters for a story (D420): the share sheet and Instagram itself were not tried (headless Chromium has none), and no
  iPhone has drawn them yet. The receipt takes the device's typewriter face, and lists four courses. A flame holds 150
  stars: past as many days a star stands for more than one, and says so. The hardest recall quotes its question only when
  it is short and holds no formula. A session spent in no place is shown under the stars. Checked in Chromium, in four
  languages, at phone size and 1280 px, and in WebKitGTK 2.52 in Italian.
- Leagues, levels and ranks drawn as the sky (D403): the constellations are the stars' real places, flattened where
  they stand, not a map projection, and only the stars that make the count; a friend with as many points as the last
  who moves up stands over the line too, and the handle decides between them, as before. More than six in a league
  have their names in the list under the picture. Seen in Chromium only, at a phone's and a laptop's size, in eight
  looks; a climb was announced on a made-up week.
- You (D403): the sky on its card is cut above and below on a phone, and the whole of it is a tap away. Its shelf
  counts the badges already announced: one earned since is counted by the look that announces it.
- One look (D222): every plan that never chose in Appearance changes look at once. Checked in Chromium only, at phone size
  and 1440 × 900, light and dark.
- The handwriting (D228): Caveat, one weight, for Spark's lines, Today's date and the pledge's sentence; its Latin file is
  50 KB of a first visit to Today's 741 KB (217 KB with gzip since D279, `benchmarks/page_weight.py`), cached a year; before it
  arrives the device's own script face, or none, shows. Checked in Chromium only, at phone size and 1366 px, light and dark.
- Records (D221) are what the app counts at its best, the topic's and the week's the model's estimate with average
  weights. Checked in Chromium only, at phone size and 1366 px, light and dark.
- The streak shown (D220): off until the student says yes; a post keeps the count it was shared with. Checked
  in Chromium only, at phone size and 1366 px, light and dark.
- Head to head (D219): only friends of the league; courses matched by the words of their names; ranks the
  model's estimate. Checked in Chromium only, at phone size and 1366 px, light and dark.
- What a session taught (D218): "recalled" is the student's answer, not a check; kept as shared, so a post
  from before shows none. Checked in Chromium only, at phone size and 1366 px, light and dark.
- Memory ranks (D217): the floors (3 days to a year) are choices, not measurements; a rank is the model's
  estimate with average weights; a topic is ranked once a self-test on it is answered. Checked in Chromium only,
  at phone size and 1366 px, light and dark.
- Moodle in the first run (D216): the address typed is checked with the Moodle's own public answer, tried
  against made-up answers only; which address the owner typed when the link failed (AUDIT 146) was not seen, and
  a Moodle that signs in through another page may still open its home page after signing in, which the page
  says. The guesses from a university's domains are four common shapes, not a measured list, asked once per
  plan. The key now plans the courses it links wherever it is given. Checked in Chromium only, at 1280 px and
  phone size, light and dark, and without the script.
- Courses around the week (D214): the trace that found AUDIT 142 to 144 ran on a Moodle written from the
  owner's screenshots, not on their course; why their course gave nothing is for its new message to say. Once a
  day, the digest's parts and two sessions are choices; a week after the last file goes on with the last part
  until the next look; links in a text area are read only to Moodle's own files on the course's site; the engine
  still plans when from the timetable's lectures. Checked in Chromium only, at 1440 × 900 and phone size, light
  and dark.
- Moodle as each teacher uses it (D212): a course whose sections name no week is planned in its order, each
  part an equal share of the lecture hours, an even pace no course keeps until the student moves a file; half
  the sections, three files and the course-wide words are choices, tried on pages written for the tests and the
  demo only. Exams and deadlines are never read from a course on Moodle. Checked in Chromium only, at 1280 px and
  phone size, light and dark.
- Moodle without copying and pasting (D211): courses are matched by the words of their names, tried on names
  written for the tests and the demo only; the list read is kept with the plan (the privacy page's line was approved by
  the owner on 2026-12-11, C2); a reading in the background stops if the server restarts, and the page says so; six
  at once, three seconds and ten minutes are choices. Tried against a made-up Moodle only. Checked in Chromium
  only, at 1280 px and phone size, light and dark. Names written in two languages with Moodle's own filter come in one
  only where the site applies its filters to names ("filter all strings"); elsewhere both, in a row (AUDIT 290).
- Planning from Moodle step by step (D209): the guide's pictures are drawn, not Moodle's own; Moodle's menu
  words are Moodle 4.5's in the app's language. The demo's made-up Moodle leads nowhere when its links are
  opened. Checked in Chromium only, at 1280 px and phone size, light and dark.
- A finished session (D318) is in the diary from the tap on Finish: from 5 minutes, and up to four hours to be shown to
  followers on its own, both choices. A timer left on is kept at its length until its student changes the minutes.
  Without a network Finish waits: the clock goes on until it goes through. An effort not said is in no average and
  adds no study load. Checked in Chromium only, at phone size and 1280 px, light and dark.
- Sounds to focus (D207, D210): since D210 every sound but binaural is a recording under CC0 (Freesound, the
  Internet Archive), chosen by its kind, downloads and steadiest minute, not by ear, here; 10.9 MB in all with the two
  the app makes (D347: the stars' chords, the library's hush, known by their measures and not by ear), each
  fetched only when played. D207's sounds made by the browser play instead before a first fetch offline.
  Whether any sound helps focus was not measured, and the page claims nothing: for reading, studies find sound a small
  harm, voices and songs the most (D347). Their loudness was matched
  in Chromium only (LUFS, then at the output); not tried on a phone's speaker nor in Safari.
- The places to focus in (D320): seven, what happens in each and at which thirds are choices; whether a place makes
  anyone stay longer is for the pilot, and the page claims nothing. A scene that moves costs a browser without a
  graphics chip 63 to 87 % of one core at phone size, and 31 % once untouched for a minute
  (`benchmarks/place_cost.mjs`, 1 January 2027, with the dock's glass over it); what it takes from a phone's battery is not measured. A page opened while a session
  runs (from Today, or again) waits for the first tap to be heard. On an iPhone the place and its music are two
  players: if it lets one play at a time, the last one started is heard. A browser from before popovers (Safari before
  17) opens the page's sheets by the script. Drawn by hand, the scenes were looked at in Chromium only, at 393, 820,
  1280 and 1920 px, upright and lying down, with reduced motion and without the script. A postcard keeps the place a
  session ended in, wherever it had begun, and its moments are the clock's.
- A session's dock and its Studio (D416): looked at in Chromium only, 320 to 1920 px, never on an iPhone. The dock's glass is
  blurred over a picture that moves, which is drawn again at each step of it: in a browser without a
  graphics chip that is 4 to 8 points of one core more than the page before it took on the same three places. A device that was
  slow to blur gets flat panes (D93), and so does who turns the glass off. Where the screen is shorter than 640 px a question
  to start with makes the page scroll.
- How much of a session was understood (D416): what its student says right after it, which is known to run ahead of what a
  test finds. Nothing reads it but the diary: not the plan, not the insights, not Spark.
- The pauses of a focus session (D323): 25 + 5 and 50 + 10 are conventions. What the ways to rest are said to do is from
  abstracts: one study each, but for doing nothing (37 together); 18 women students for the stairs, 34 people for the water;
  the one on slow breaths is a month of five minutes a day, not one pause. The bell was heard by nobody: its loudness is measured in Chromium, and on
  an iPhone, over a place and its music or over another app's, it is untried; with the screen off only the notification
  says a pause, up to a minute late, and only where reminders are on. The lengths a student finishes are counted from their
  timed sessions of eight weeks, four of each at least and 80 % against 40 %: choices, and a length may be left for a reason
  of the day. Whether the pact keeps anyone from their phone is for the pilot.
- The sounds on an iPhone or an iPad (D319): not tried on one. That an `<audio>` element is heard with the ring
  switch on silent and goes on with the screen dark is WebKit's bug reports' word (237322, 276016, 198277, 173332,
  read on 2026-12-24). The file starts again every twenty minutes (binaural ten), which may be heard; it takes 9 to
  23 MB of memory; the volume is the phone's. A sound first asked for offline is made live, and stops with the screen.
- The small window over the other apps (D358) is the browser's: it goes with the page it came from, so going on to another page of
  the app closes it while the session runs on, and where it stands and how large it is are the browser's to remember. It was tried in
  Chromium alone, with the page told that it is hidden: not in Firefox 151, in Safari, on Android or on an iPhone. The video of Safari
  and Android shows no step and no key but pause, and whether a phone goes on drawing it for long with its browser out of sight is
  not known; on an iPhone it is offered to the owner alone until they have seen it. The music controls of an iPhone have the time left
  only while a sound is heard, and what they show was not seen on one.
- The blocking extension (D198, D321) is not published: the owner's to do (`extension/README.md`). Checked by loading it
  in Chromium, but for the browser's question when YouTube, X or Reddit is ticked; Firefox and Safari not tried. A block
  that cannot be undone on a phone needs native apps (Apple's Screen Time API, Android's usage access): the owner's
  decision.
- The apps that wait on an iPhone (D321): not tried on one, so its steps are shown to the owner alone until the shortcut
  has its link. The app opens for a moment before the phone goes back; it needs the network, and without it, or with the
  server down, the apps open. The phone asks at every opening of a chosen app, with no session running too: nothing is
  kept of it then. The number of temptations is of apps opened, on the phone alone, one per four seconds. Android has
  only its own Focus mode.
- Focus and distracting apps (D196): a website cannot block other apps; its page gives the phone's own
  steps (iPhone Focus and Screen Time, Android Focus mode) and, on an iPhone, Focus opens the student's shortcut.
  Menu names may differ by maker and version. Not tried on a real phone nor in Safari; checked in Chromium with
  an iPhone's and a Pixel's User-Agent. Blocking from the app itself needs native apps: the owner's decision.
- Tests the timetable does not show (D194): quizzes in class hold a recent week at 95 % for 14 days, both
  choices; on the sample semester the recall a quiz would find rises by 0.2 to 2.2 points for 0 to 6
  self-tests more, and a midterm told brings 2 sessions of practice before it (`benchmarks/quiz_ready.py`):
  the model's estimate with average weights. Checked in Chromium only, at 1280 px and phone size, light and dark.
- A quiz marked on a class (D253): two self-tests of its course in the four days before it, both choices; on the
  sample semester the recall a quiz finds rises from 0.953 to 0.978 for the same self-tests (`benchmarks/quiz_ready.py`,
  the model's estimate). Only a quiz marked on its class is prepared for; a presentation has no kind of its own.
- A course's document (D256): a program is told by the rules alone (a content heading, or a schedule by week,
  lecture or date); a document that is not one changes no topics; a scan has no text and is refused.
- The front page in four languages (D193): the mode chosen rides in the address and is
  forgotten by the explaining pages.
- Spanish everywhere (D201): 3,575 sentences, not written by a native speaker (the owner's to review), with
  informal "tú"; Moodle's menu words from its 4.5 Spanish pack; tasks typed in Spanish read by rules.
  Checked in Chromium only, by the front page's pictures taken again in Spanish. Checked in Chromium only, at 1440 × 900 and phone size, light and dark.
- Calm colours (D192): classes grey, sessions in the accent, tests red; Today's strip keeps the courses'
  colours. Whether students find their way better is for the pilot. Checked in Chromium only.
- The demo in a first year (D182): its sample keeps a real first year's courses, hours, exams and cancelled
  classes (no person); a demo student plans three of the year's courses. Checked in Chromium only.
- Studying now and reactions (D108) were checked in Chromium only, at phone size and 1280px;
  the reactions are the device's emoji. Studying now is off until a student says yes, and seen
  only by their followers; whether Join brings more sessions is for the pilot.
- How an exam went beside its forecast (D105) sets the model's estimate (average weights, a
  guessed starting state) beside a pass, not a mark; checked in Chromium only, with a plan whose
  clock stood after its exams: no demo student has an exam behind them yet.
- A class's link (D104) matches courses by the words of their names, as a program's are; checked in
  Chromium only. Whether whole classes join this way is for the pilot. Since D285 an opening counts
  unless the browser says it is a chat app fetching a preview (WhatsApp, Telegram and a few others,
  by name only); a plan started from a link before D285 is not counted as the link's; Today offers
  the invitation only while the feed is thin.
- The top bar's fix for an iPhone (AUDIT 202) was checked in Chromium only, by setting `data-bar="js"` by hand:
  the defect itself was not reproduced here. Accent contrast (D288) is measured on each theme's flat colours.
- Words on the sky (AUDIT 273): the test works out the lights of the hundred skies at their middle, where they are strongest;
  `benchmarks/legible.mjs` looks at nine pages at a phone's size, in Chromium, with the glass tinted as it comes: with
  "See-through" chosen, text on glass still depends on what is behind it. What a page draws itself, a chart or a map, is not read.
- Surprise me (D338): each device draws for itself, and an update that adds a theme starts no new deck, the new looks come with
  the next. Where a browser keeps nothing between pages, the device's own light or dark stays. Not seen on an iPhone.
- A class's course is told from its title by rules (AUDIT 41, 295), tried on twenty-two shapes, each a synthetic
  semester (six of them made up; the only real export read whole is the owner's): a portal that writes otherwise may
  give a wrong name, seen at once in the list of courses the first run shows. A programme's name before every title is
  known for one only where four courses or more come after it; a title that says a lecture's topic and not its course
  ("Lecture 3: Rings") makes the topic a course.
- The bar after an iPhone's keyboard (AUDIT 311) is worked around, not cured: the fault is iOS's, the remedy was played with an iPhone's
  numbers in Chromium and not seen on one. If the phone draws the bar elsewhere than its numbers say, nothing in a page can tell.
- The looks with a place of their own (D349, D354, D364, D394): the scene beside Today's title lies under its words, so a long greeting
  is read over it on a phone, and it is paler under 360 px. Seen in Chromium only.
- Quiz and Mix (AUDIT 201) give every question of a course in turn, but there are only as many as its lectures and
  cards have. An answer that leans on the others ("None of these") is told by its words, in five languages, and its
  question dropped; worded otherwise it may still be asked, among answers that are shuffled (D360).
- What's new (D286) tells only what the owner writes in `news.py`, on the day written there: an entry
  merged after its day is told on Today but never notified. Its notification goes to a phone with
  reminders on unless the student turned it off, once per entry (a sent mark kept three days, the window
  two); a student without reminders learns it on Today. Checked in Chromium only.
- What's new's story (D311) is written by hand, as its pictures are taken by hand (`benchmarks/news_shots.mjs`): neither
  follows a change of the app by itself. The screens are in the look a new plan begins with, whatever the reader's is. The
  window on the places (D326) was heard in Chromium, as a browser and as an iPhone plays it, and seen in WebKit, not on an
  iPhone. In December (D313) and around New Year (D400) the day is the server's, in UTC, so the gift and the year in stars
  come and go at that midnight; a chat keeps the picture it fetched when the link was sent.
- The page as one sky (D400) was seen in Chromium alone, at a phone's and a laptop's size: not on an iPhone, nor in Safari or
  Firefox. "As it was" is the app of 11 December 2026 on the same made-up student, taken once from that version; the plan it
  shows is that version's too, so an hour may differ. The semester to drag through lights its stars by a rule of the page
  (tested the week after it is taught, larger week by week, one in six left too long), not by the memory model, and the page
  calls it an example; the words with Spark are made up, and say so. The greeting of New Year's Day reaches a phone only where
  reminders are on; everyone else reads it on Today.
- What AI costs (D312): what a stopped call would have cost is that part's average so far, unknown for a part never
  answered; the price of the same calls on another model takes the same number of tokens, which another model would not
  write exactly, and says nothing of quality. "Never studied" matches a class's flashcards to the decks by their
  question, so one a student reworded is not counted. The cap is checked against a call's longest possible answer, so a
  large call stops while small ones still go through, a little under the cap. Calls stopped before this version are not
  known. The page was seen with made-up numbers only.
- The owner's dashboard inside the app (D317) opens for whoever reads the mail of the address the server names. It needs
  a server that sends e-mail, to confirm that address; without one, and in the demo, there is the review key only. Not
  tried on a real iPhone.
- A course kept out because its teacher asked (D359) is known by its address on Moodle: the same files on another page, a teacher's own site, or a PDF a
  student adds by hand are still read. Cards already in a student's deck stay there, and so do topics a classmate took through a class's link, which do not
  say where they came from. The server's daily copies keep what was deleted for the seven days they are kept. What was made before 2026-12-26 did not say
  its course: all that a student of the course had made goes then, other courses' too, and is made again when wanted.
- The owner's list of students (D334): a number is not anonymity in a class of fifteen, where the day somebody joined can
  give them away. A session counts once reported or timed, a day is UTC's, and which parts of the app one student uses or
  what AI cost for one are not there, as they were promised as totals. It reads every plan each time, as the metrics do.
  A name is there only with a yes (D335), asked from the second day: whoever never comes back is not asked.
  How their self-tests went, beside a name (D337), is what they said themselves, and does not show that the app improved
  their results: the plan asks when it expects a topic to be mostly there still, after a longer gap each time, so the same
  share recalled is already progress, a rising one may be easier topics, and nobody without the app is measured. The yes is
  to the app's creator alone: not to a teacher, an office or the university.
- Pegasus's steps (D336) are PSL's, in French, from the owner's screens of 2026-12-25; another school's menu may differ, and its
  maker has no public help on it.
- The owner's metrics (D284) are computed when the page is opened, reading every plan: fine for a
  pilot, slow for thousands. A cohort's weeks need the plan's "start" event, which plans made by the
  demo or before the event log have not. "Saved" is an estimate: what the class's copies cost to make,
  on average, times the classmates given them without a call.
- Lighter pages (D103) were measured by `benchmarks/screen_load.mjs` and checked in Chromium
  only; a bookmark to a part of the old Settings page (`…/settings#ai`) reaches its page only
  with the page's script, and without it lands on the list. The pilot switch for extras
  (package C3 of the review) waits for the owner's choice.
- The pictures (D99, D100) were checked in Chromium only. The climb's milestones are a
  choice; a diary session's picture is read by rules from its title's words, a compound
  word missed. Whether the climb motivates more than the weekly columns is for the pilot.
- Cards from notes by Claude (D138) are written and then checked by a second call; both ran
  against a fake provider only (no key here): no real answer has been tried on real notes. At most
  0.46 USD a file with Sonnet 5.5, the cards' model since D248 (0.93 with Opus 5.5, premium's), 0.023 with Haiku (`benchmarks/syllabus_cost.py`). Since D151 a PDF of notes is read with its
  words spaced and its mathematics marked (`R^{n}`, `x_{i}`), drawn on cards as superscripts and
  subscripts; tried on one page made by pdfTeX (`tests/data/latex-notes.tex`), not on the owner's file nor
  other TeX engines; since D166 fractions (`\frac{a}{b}`, drawn on cards over a rule), limits and big
  delimiters are read from where they are drawn, tried on pdfTeX, LuaTeX and dvipdfmx (`tests/data/latex-fractions.tex`)
  but not on the owner's file, whose run-together words were not reproduced (AUDIT 115); fractions and a sum's limits are stacked scripts, and pypdf can hand two limits as one
  piece (∑ with "ni" over "=1"). Since D199 a card's LaTeX is typeset as MathML by the browser, since D200 in Latin Modern Math, shipped (GUST
  Font License, 391 KB, fetched only by a page with mathematics; offline before its first fetch, the device's font); D197's spans are the fallback.
- Flashcards from a file of notes (D134) are read by rules, for free: prose gives few cards;
  tried on files written by the tests and by LibreOffice, not by Microsoft Office, Google Docs or
  note-taking apps; photos, scans, equations and tables' layout are not read. Checked in
  Chromium only.
- Cards from notes (D84) are read by rules from shapes notes commonly take, not from real
  students' notes; the model's cards, from a note or a course's materials (D101; Sonnet 5.5 since D248, Opus 5.5 with premium),
  ran against a fake provider only. A classmate's notes reach the model under the reader's
  yes alone (AUDIT 81). Photos of notes are
  not read. A group's notes (D85) were checked in Chromium only.
- Your memory (D82) is the memory model's estimate with average weights, not a
  measurement; recall reps count what was reported. Checked in Chromium only.
- The insights (D80) rest on small numbers, said on each card; their thresholds are
  choices, not results. Starting on time counts only sessions started with the timer,
  from logs written since 2026-10-21. Checked in Chromium only.
- The layout pass (D149): on a laptop the top bar is the sidebar's head, the calendar has no tip
  line, Today's widgets are packed by `app.js` (a grid of 2px rows; without the script, rows as
  tall as their tallest widget). Checked in Chromium only, light and dark; the countries' list fix
  (AUDIT 109) was not tried on Windows, where it was seen. A LaTeX PDF's run-together words the
  owner met are not reproduced here (AUDIT 99).
- Hours for your exams (D147) are the memory model's estimate with average weights, if every
  session is kept; four blocks, a first week, two weeks and a week before the last exam are choices. A last pass
  before each exam was measured (`benchmarks/last_pass.py`) and rejected: on the benchmark semester
  it never fired over 3 to 21 days, and lost a topic over 28. Checked in Chromium only.
- A study group's list (D204): members see who wrote and ticked each line, said on the page and the privacy page (approved by the
  owner on 2026-12-11, C2); no notice when a line is added; 100 lines and 200 characters are choices; a line sent from
  one's own list then lives apart. Checked in Chromium only, at 1280 px and phone size, light and dark.
- The whole to-do page (D202): the list shared with a study group (proposal 12) came with D204; "every" is read in four languages, an hour as the new-task sheet reads one (English "at 10" alone is not one); a note without a course offers no card; today's fit counts the hours written in the lines' tasks against the plan's free time; without the script a line is moved from its menu. Checked in Chromium only, at 1800 px dark, the board and phone size.
- The to-do list as a note (D355): of a list pasted, the first 60 lines and 160 characters of each; one level of steps, where Notes and Notion have
  several; what is read is the mark before a line (a box, a bullet, a number, "#"), so a list copied without marks gives a to-do a line, its title too. The
  columns need 680 px of list. Written on in Chromium at phone and laptop size, with a slow connection and with none, and in WebKitGTK; not on an iPhone.
- The to-do page (D195) reads each line by rules (D12): "6 h" is work, "6h" alone a time, as "18h" is in
  French; editing a line does not rename its task; 200 lines are a choice. Its table is the owner's pick of
  three mock-ups. Checked in Chromium only, at 1280 px and phone size, light and dark.
- You on the student's numbers (D332): twelve weeks of hours, five of days and a dozen activities at a time are
  choices; a day's shade is how many sessions it had, one, two, or three and more, not how long; the usage page counts
  You and Activities under "Progress", more than the old page alone. Checked in Chromium and WebKitGTK, not on an iPhone.
- The bar with Focus and the to-do on Today (D331): five lines of news, five to-dos and seven days are choices;
  Community's number leaves out what the people one follows posted, and counts from when Community was last
  opened on any device. Without its script the ring says a session runs, not how long is left. Checked in Chromium
  and WebKitGTK, not on an iPhone.
- The to-do on Today and steps (D145, D331) rest on two laboratory studies (Masicampo and Baumeister, 2011;
  Scullin et al., 2018), read in their abstracts; whether a list in an app does the same is not
  known. Three hours before bed and three things are choices. Checked in Chromium
  only, at phone size and 1280px, light and dark.
- Focus and attention from Today (D144): the card's three lengths, its four courses and the
  shortest length chosen are choices; the part of the day is named from four timed sessions in
  four weeks and two per part, thresholds chosen, not measured, and describes the sessions a
  student chose to time; minutes typed by hand are not drawn. Checked in Chromium only, at phone
  size and 1280px, light and dark.
- Themes and accents (D156): the themes' values are the owner's choice of a page of options, the
  accents' chosen and measured (`tests/test_palette.py`, every text at 4.5:1 or more); an installed
  icon keeps the colour it was added with (D339). Checked in
  Chromium only, at phone size and 1280px, light and dark.
- Moodle within reach (D163): the four pages are Moodle 4.5's standard addresses, read in its source, not
  tried on a real university's Moodle; a course is linked by pasting its address once. On the focus screen
  the materials open in another tab, studied time for the clock since D236. Checked in Chromium
  only, at phone size and 1280px, light and dark.
- The list and its context (D162): two columns from 960px; at 1100px, beside the sidebar, the list is
  about 480px. On Community the side column comes first in the page, so a keyboard reaches Studying
  now before the feed on a laptop too; groups and classmates beside the feed show on a wide screen
  only. This week's time for tasks counts as done only sessions the plan has moved to its past.
  Checked in Chromium only, at phone size and 1000, 1100 and 1440px, light and dark.
- Settings as a dashboard (D161): each card a summary of its part; whether the app is installed is not
  known to the server. Checked in Chromium only, at two laptop sizes and phone size, light and dark.
- The tips' covers (D164, after D160's pictures, drawn again under D168) are a matter of taste, drawn by hand and checked against
  each tip's advice, not with students; D168's at three times their size, light and dark; fifteen of 27 tips have a number under theirs, each checked against
  the tip's text. The limits fold one tap away. Checked in Chromium only, at phone size and two laptop sizes,
  light and dark, with the default accent and amber.
- The new-task sheet's month and times (D159) were checked in Chromium only; Firefox and Safari were
  not tried and may show their own calendar button beside the app's. A phone keeps its own wheel.
- Points and proof of work (D158): a vouch is a classmate's word, not a check; two friends can
  vouch for sessions that never happened. The 10 and 20 are choices; whether points bring more
  sessions or more honest reports is for the pilot. Points are private, with no ranking. Checked in
  Chromium only, at phone size and 1440px, light and dark.
- The calendar, cleaner (D157): a title is 40 % of its course's colour (A's 55 % failed on Soft
  day); the ribbon is today's sky beside every day shown, for the time zone's main city; the kinds'
  marks are a choice; courses hidden are kept on the device only. Checked in Chromium only, at
  phone size and two laptop sizes, light and dark.
- Connections and the sealed link (D175): the key kept in the store protects a plan's document, its
  copy and the logs, not a stolen database; `CPS_SEAL_KEY` on the host keeps them apart. The timetable's
  own link is not sealed yet. How a Moodle signs in is its own public answer, asked once a month. Checked in
  Chromium only, at 1280 px and phone size.
- A course's materials (D174) are read by rules from the pages a student brings: a course page saved
  from Moodle (a computer's step), a teacher's site or a shared document read from its address. Tried on
  the owner's six course pages, one teacher's site and one reading list (not in the repository); Moodle 3's
  markup was not tried on a real page. Without the student's key the files open on Moodle with their own
  sign-in, and with it here (D422); only names and addresses are kept.
  Checked in Chromium only, at 1280 px and phone size, light and dark.
- Busy times in Settings (D173): the same name and hours on several days are one card; checked in Chromium
  only, at 1280 px and phone size.
- Busy times, flexible (D172): four shifts per busy time and the clock's chips are choices; the clock
  replaces the system's list on a computer only. Checked in Chromium only, at 1280 px and phone size.
- Today as one thing (D171): the owner's choice from three mock-ups; the strip's labels are cut short on a
  narrow block, and a phone gets a list. Checked in Chromium only, at 1600 and 1280 px and phone size,
  light and dark, in French.
- Spark's tour for a new student (D170): the tours wait for the first run to reach Today; a plan whose
  tours were spent unseen before D170 gets them back from Settings only. Checked in Chromium only.
- Edit Today saves each switch as it is flipped (D165): a flip made just before leaving may be lost
  if the answer has not come back. Checked in Chromium only.
- Focus as one sentence (D169): the owner's choice from three mock-ups; without CSS `:has` the "Other…"
  field always shows. Checked in Chromium only, at phone size, dark and French.
- Lighter pages (D167): a course's page is 4.6 screens at phone size instead of 5.9; Progress's diary is
  tidier, not shorter. The exam's fields are saved as they change, as on Edit Today. Checked in Chromium
  only, at phone size.
- Edit Today (D155): five widgets to start (six since D177, Community second; four since D280; three since D331: the next
  step, the feed, the day, with the to-do always there), the owner's choice from a mock-up that did not list This
  week or Flashcards; both start off, so the streak's days are on You until turned on. Checked in
  Chromium only, at phone size and 1280px.
- Today as home (D140): its widgets and their order are choices, longer than D97 left Today; the
  classmates' window shows two posts; "Yours" is the hours awake less the timetable and the plan,
  meals and travel in it; attention counts sessions timed with Focus only; "Open Moodle" shows only
  when the deadlines link is a Moodle calendar export; checked in Chromium only, at phone, tablet and
  laptop sizes.
- Spark's tour in every section and peer checks (D141): each section's tour shows once, with its
  line, even if left half way; "It's right" is a reader's word, not a verification, and readers who
  share a mistake can check it. Checked in Chromium only.
- The look (D139): one face and Lucide's icons (0.460.0, ISC, shipped with the licence), the tiles'
  hues a choice of taste; checked in Chromium only, light and dark.
- The sidebar (D136) shows from 1100px and was checked in Chromium only, light and dark; a
  phone keeps the tab bar.
- The tips in context (D135) are chosen by rules from the plan, one a page; their lines tie
  research done elsewhere to the plan, and each says what it does not show. Checked in Chromium
  only.
- The tips (D62) rest on abstracts and database records, not full texts; their wording is the
  owner's to review, and a tip may cite only a checked reference (`tests/test_tips.py`).
- AI (D12), the coach (D65) included, has answered the review page's one test question on the pilot's
  server (D234); no student's sentence has been tried yet. With no `ANTHROPIC_API_KEY`, the rules answer, as they do whenever
  the model is off, over the cap or wrong.
- What people say to each other (D409): a name is a handle written whole with its @, and one written before its owner
  changed it is a name of nobody. An edited profile does not take back a notice sent. A challenge counts the minutes of the
  timer, which a phone left on a table also makes, and says nothing of what was learned. Who was at a session is two
  people's word. Nothing reads what is written: a report is what brings it to the owner. Tried in Chromium by made-up
  students, never between two phones.
- The calendar by hand (D412, D413): tried with a mouse and with touches in Chromium, never on an iPhone or an iPad. What
  stays is the plan of two weeks; what comes after is planned again. Only the last change is taken back, for fifteen minutes,
  and a restart of the server forgets it. A class moved by the student is moved this time only, and if the timetable then
  moves that class itself, it is where the timetable says. A class of a holiday the timetable takes out is gone wherever it
  was put. How many sessions move with one, and what it costs, were measured on one semester made up, not on students.
- The week set first (D414): tried with a mouse and with touches in Chromium, never on an iPhone. "Cancel" goes back for three
  hours and not after a release, as what it goes back to is in the server's memory; what was put in can still be taken out one by
  one. While the plan waits, a calendar app that reads it, and Focus, still have the sessions where they were, for ten minutes at
  most once the student has left.
- An order by hand (D410): dragged with a mouse and with touches in Chromium, never on an iPhone or an iPad, where the page's
  bar and keyboard may move it under the finger. The order is the plan's, on all its devices. One card at a time, and nothing
  is dropped on a fold that is closed.
- The to-do list as the student's own (D411): a line kept from before 2027-01-01 did not say where it was written, so one
  without a day written on the list for a course with an exam is folded under that exam too. A course's exam taken out of the
  plan brings its pieces back to the list.
- The headquarters (D375): a kind not told by its name is "Something else", to change on the page; an exam's weeks are
  those of the timetable, so a course without lectures there has only the pieces written. Hours planned stay as they
  are when a piece is said half done. No file is uploaded to a project's page, and a project is one student's.
- Before the timer (D377): what a minute of breathing does for a study session is not known from here; the study cited in the
  pauses is of five minutes a day and of mood. The insight on aims rests on the student's own answers, and the ways of
  working it compares are chosen for different things: it says which goes with more aims finished, not why.
- The card to share (D376): what the trace says is its length and its lights, not where its branches go; past 520 minutes a
  segment is worth more than one, and more things recalled than it has segments are not all lit. A course's card goes back
  sixteen weeks at most. Instagram opens from the device's share sheet: a page cannot put a sticker in a story by itself.
- Spark's conversation (D374): never tried with the real model from here, only with a stand-in and the SDK's own
  stream played back; how good, how quick and how careful Haiku is in it is for the owner to see. Its answer is
  shown as it is written, so no rule reads it first, as one did for the coach: a tip it invents is dropped, a wrong
  sentence is not. Thirty answers a day free and 200 with premium are choices, and every call counts, a failed
  one too. The longest answer costs at most 0.0082 USD at the highest estimate and one to a line 0.0028
  (`benchmarks/syllabus_cost.py`): the month's cap pays for 1,221 of the first, 3,611 of the second, and what the
  API reads again at a tenth of its price is counted whole. An answer left in the middle is counted by its
  characters. The conversation is on one device, does not follow the student to another, and goes with the site's
  data; premium comes from the owner's codes, nothing is sold. The plan's facts it is told are the memory model's estimate with average weights;
  whether they make answers better is for the pilot. Checked in Chromium only.
- The card of the day (D425): it begins with the calendar, so who brings no new timetable after the exams waits for one, and a
  plan whose exams are all ahead waits for the first of them to be behind. A cold start needs a lecture given ahead on Moodle with
  its questions written. That a blank page was filled is the student's word, and a session "face down" is one the page was never
  left in, whichever way up the phone lay. Twelve cards, four days and a fifth of the students are choices, not findings; what
  Metrics says of it has nobody to set beside. Checked in Chromium, never on a real iPhone.
- A session explained to Spark (D424): never tried with the real model from here; what it finds missing or wrong is the smallest
  model's reading of that week's files, which nobody checks, and the page says so. A session not of the plan is read beside the
  latest week taught; without files it goes by what the model knows. Said aloud, it is the device's keyboard that listens. That explaining
  to an app does what explaining to people did in the studies is an assumption. At most 0.0043 USD each (`benchmarks/syllabus_cost.py`).
- Mock exams (D387): the questions and their points are written by the smallest model and nobody checks them; the free ticks are
  by words alone; Chrome's own model was never run from here, asks for a good computer and does not say it knows Italian. The result
  does not change the plan or the memory of a topic: it says which lectures to go back to, no more. On an iPhone or Android there is
  no free model yet.
- Spark's search in a course's files (D386) compares words by their first five letters: an idea asked about in other words, or
  in a language whose word is not alike ("stimatore", "estimator"), is found only if another word of the question is. How often it
  finds the right passage in real lectures was not measured. The name of the file is said, not its page: the pages were not kept
  when the files were read. Spark's page without a script still reads each file's first 12,000 characters.
- An assignment read for a project (D385): never tried with the real model, whose steps can miss one or put two together; the
  rules see only numbered questions and a day beside a deadline's word. A scan is not read, a date all in numbers is read day
  first, and past 40,000 characters the rest is left out, which the page says.
- What Spark knows about you (D388) shows what a message carries, but for the pieces of the files, which depend on the
  message, and the page it is written from. A line to keep in mind goes to Anthropic as it is written: the page asks for
  nothing on health or other people, and nothing checks it. Whether the lines make better answers was not measured.
- A project made in the conversation (D389): never tried with the real model, whose steps can be too many, too general or in
  another order; they are on the page at once, with an Undo. A project is found by its exact name.
- What Spark is told of the open work (D383): 40 lines and 12 projects, the nearest first, by their words as the
  student wrote them, a private errand among them; how far a piece is, its hours and its notes are not told, so it
  cannot say how much work is left. A deadline gone by is told only if it is a line of the student's.
- The end of a session celebrated (D177): the streak shown counts today, assuming the log is saved;
  Community second on Today is the owner's choice, whether it brings sessions is for the pilot.
  Checked in Chromium only, at phone size and 1280 px.
- Focus, the owner's picks (D178): 25 and 5 minutes are the Pomodoro technique's usual lengths, a
  convention; the aim's ideas and the garden's half are choices; whether aims, steps and cheers bring more
  done is for the pilot. A cheer is seen within a heartbeat while the page is open and cannot be
  answered. Checked in Chromium only, at phone size and 1280 px, light and dark, in Italian.
- The ring is the vine (D179): since D236 the clock counts from the start less the pauses, time
  away included (measured and said in the diary, never taken off). The twelve leaves are a
  choice. The line of classmates' chevron (AUDIT 121) was not tried on Safari. Checked in Chromium
  only, at phone size, 320 px and 1280 px, light and dark.
- Moodle deadlines (D148) are read in eight languages, from Moodle 4.5's own strings
  (English, French, Italian, Spanish, German, Portuguese, Brazilian Portuguese, Dutch), on
  exports written for the tests, not a real university's; a site's own changed strings, and
  other languages, are not read. An event a person named "… closes" (or the same in another of
  the eight) is taken as a deadline. Their hours are a guess (2 h) until the student changes
  them. Tasks typed in one line are read by rules in English, French, Italian and Spanish (D201) only. The
  Italian (D34) was not written by a native speaker.
- Offline and install (D33) were checked in Chromium only, not on an iPhone. So was the
  calendar's sideways strip (D68), with touch emulated.
- Calm glass (D73) was checked in Chromium only, with phone sizes emulated; browsers
  without backdrop blur show the glass as a translucent fill.
- A finished course and its cards (D395): the proof's dots are the plan's self-tests, not flashcards; a topic without a
  name of its own is the week it was taught in; two topics are joined because one was taught shortly before the other, not
  because one needs the other. The figure is the memory model's estimate, average weights included, and says so. "Finished"
  means that the day of the exam has passed, whatever came of it. Semesters ended before this have no map. Tried in Chromium
  only: neither an iPhone's share sheet nor how its canvas sets the letters.
- The figure behind a course's constellation (D398) is chosen from words of its name or its topics, in the app's four languages: a
  course named by a code alone has the Key until the student chooses. Tried in Chromium only.
- The contact sheet (D402) has a frame only for sessions timed with Focus in a place, so none from before D320 or logged by
  hand, and under ten there is none. Which frames are left out past thirty-five is by their order, not by what they were.
- The semester's sky on a card (D397) is the map's: a course that is over is drawn as it was on the day of its exam, while the map
  goes on fading. "The same sky" is not offered in the first four weeks, nor under six stars. A semester kept before it has one
  moment, from its topics. Tried in Chromium only, not from an iPhone's share sheet.
- A course's constellation (D396) shows a week's light on each of its topics: the model knows no topic alone. On a phone with large
  letters a course of many topics is taller than the screen. Tried in Chromium only.
- What a topic rests on (D399) is what a small model reads in the topics' names and a few key points, not in the lectures: it may be
  wrong or miss one, until the student or two of the class put it right. Never tried with the real model. A course with fewer than
  four topics, or more than twenty-four (a star a week), has none; the plan does not follow them. Tried in Chromium only.
- Liquid glass (D394) was seen in Chromium only, at phone and laptop sizes: how its drops and the bar's drop move on an iPhone
  was not tried, nor how long a phone takes to draw it: what it costs (AUDIT 330) is a processor's time, on a machine without a
  graphics card, against the app of the day before. A page still takes a little longer to arrive than it did then. Its pictures are rendered once and kept; `benchmarks/glass_art.py` makes one again to the eye, not to
  the byte. High contrast has none of it, by choice, and neither have the pages that explain and the public ones.
- Calm glass (D132): which effect made the owner feel sick was not isolated; the tint and the
  removed movements are the likely causes. Nothing on the app's pages moves with the scroll
  (`tests/test_tinted_glass.py`); the explaining pages keep their scenes with motion on.
- What a page costs a device (D93) was measured in headless Chromium on one machine, its
  software rendering standing in for a weak graphics chip, not on a real low-end phone or
  laptop, nor in Safari or Firefox. A page at rest takes 0 to 5 % of a core; the first six
  seconds after it opens or after a tap still take about half a core with see-through
  glass, a fifth with the glass turned off.
- The sky follows the sun of the time zone's main city (D76): a student far from it
  (Brest under Europe/Paris) sees a sunset about half an hour early. Checked in
  Chromium only.
- Spark's tour (D77) and the accent of the moment (D78) were checked in Chromium only,
  not with a screen reader nor on a real phone; without a script there is no tour.
  The accent's hues are a choice of taste; only their contrast is measured.
- The live icon (D74) was checked in Chromium only. An installed icon stays as it was
  installed, in the look's colour of that moment (D339): on an iPhone until the app is added again, and in
  Chrome until the student accepts another in the app's menu. Neither was tried on a phone. Safari's
  tab shows the white PNG.
- The number on the installed icon (D427) changes when a page opens, when a session is ticked off and with a
  notification, and at no other time: an app left alone for days keeps the number of its last day. An iPhone
  shows it only with notifications allowed, Android never. It was not seen on a real icon.
- The interface polish (D37) was checked in Chromium only; continuous corners and
  the scroll-linked top bar fall back to circular corners and a solid bar elsewhere.
- Passkeys (D35) were checked with a simulated device and Chromium's virtual
  authenticator, not on a real phone. A plan with neither a passkey nor a recovery
  code cannot be found again without its address. Passkeys belong to the host name:
  use `localhost`, not `127.0.0.1`, on a computer.
- The trip to campus (D42) is kept around every timed event of the timetable on a
  day: a personal calendar with dinners in it gets trips around dinner too, and
  online classes are not told apart from classes on campus.
- The list of universities (D39) names most in English; a typed local name and the
  list's English one do not match as classmates.
- Accounts (D94) were checked with the test client and in Chromium; the pilot sent one real test
  e-mail (D234), no student's confirmation yet. An address is not the student's until it is
  confirmed. A plan without an account (the demo's students, any made before D94) still
  opens by its address, which its calendar feed carries (AUDIT 76). The blocklist of
  obvious passwords is short and written by hand.
- A plan not saved yet (D357) is lost with the browser's cookies: a private window, another app's own browser, a
  phone changed; the line on each page says the day it goes, not this. Its day starts at ten also once a timetable
  comes, until changed in Settings. An exam tomorrow leaves nothing to plan, so its student goes on without having seen a
  plan. The openings counted are of pages, not of people: one person who comes back is two, a browser that does not say
  why it asks for a page (`Sec-Fetch-Mode`, older than 2023 on an iPhone) is none, and a class is not told from anybody else. In the
  owner's list a plan not saved is "Without: account".
- The public pages may be listed by a search engine (D361), which comes when it likes, if at all, and shows the page's own sentence or another it picks. That nothing
  else is listed rests on the search engine doing as each page asks; a plan of an account shows a stranger only the page to sign in.
- Notes as PDFs (D95) were tried on PDFs made by the tests and by pypdf, not on files from
  note-taking apps; they are downloaded, not shown in the site; there is no limit on a
  student's total storage.
- What a student uses (D96) is counted only for those who said yes, who may use the app
  differently from those who did not; a part used through a script alone (a fold, Spark's
  sheet, the calendar's views) is not seen. A day is a UTC day.
- The lighter app (D97, D98) was measured by `benchmarks/screen_load.mjs` in Chromium only
  (AUDIT 77 fixed how it counted folds); whether students find their way better is for the
  pilot to say. Words still to approve are listed in D97.
- Setting up as one sentence (D154): its choices are around where most students' days fall;
  Moodle's words are those of Moodle 4.5's English, French and Italian packs, the app's
  language, not necessarily the student's Moodle's. Without `::details-content` each value sits
  on its own line. A student who adds nothing keeps the defaults, and Today's questions about the
  week come from the second day. Checked in Chromium only, at phone size with touch and 1280px.
- Reminders (D38) need the server awake: on a host that sleeps when idle (the free
  demo), they arrive only while it is awake. A push was accepted by Google's push
  service and shown by the service worker in Chromium; not tried on a real phone.
- Plans are deleted 12 months after the last visit (D36); the feed being read does
  not count. Between two semesters, Progress waits for the new semester's first exam
  or deadline; the past sessions are kept.
- FSRS weights are population defaults; a subject's starting stability and
  difficulty are user-supplied guesses. The target and the 40-block failure penalty
  are stated choices.
- Spark's notifications (D295): read at the minute's look, so what happened while the server slept for more
  than three hours (friends, replies, follows) is not told; a busy day's later kinds wait for the next day
  once four have gone. Only phones with reminders on get them, and on an iPhone only the installed app. A
  league result is worked out once a Monday from the friends who play that day. Checked with tests and a
  fake push service, not on a phone.
- Spark's moment at the end of focus (D296): iPhones give web pages no vibration, so the buzz is felt on
  Android only; the tune follows the phone's silent switch where the phone applies it to web pages. Checked
  in Chromium, not on a phone.
- The path to the exam (D297): a planned self-test is counted as recalled, as the planner counts it, so the line is
  the plan's promise if each self-test goes well; a forgotten one lowers it at the next look. The forecast check
  counts self-tests only (not flashcards) and "recalled" is anything but "nothing"; it needs ten answers. Exam
  practice and deadline work are on the list but do not move the line (the memory model has no topic for them).

