# Design system and screens

*How the hosted app looks and why. The rules come from Apple's Human Interface
Guidelines, which are public; nothing is copied from Apple's or any other app's
artwork. The code is `src/cps/web/static/style.css` (tokens and components) and
`src/cps/web/templates/` (screens). Screenshots are retaken by a browser run
whenever a screen changes, and live in `docs/`.*

## The look: "Il quaderno di Spark" (D222)

The words the screens are made of, so a new one looks like the rest:

| word | what it is | tokens |
|---|---|---|
| **page** | white by day (Spark), near-black by night (Evening), with four still lights behind it in the look's own colours (D394) | `--bg`, `--sky-1` … `--sky-4`, `--lit-high`, `--lit-low` |
| **header** | the sky of the hour (D76) as a band across the top of each page, under a 16 px grid, fading into the page | `--sky-base`, `--sky-1`, `--sky-2`, `--grid-line` |
| **card** | glass (D394): a part of the look's card colour, light in its top left corner and a little in the one across, a bright edge, the accent gathered at its foot; one flat colour under them and one shadow, never a blur (AUDIT 330) | `--pane`, `--sheen`, `--pane-light`, `--g-top`, `--g-low` |
| **drop** | what can be pressed: light on its top, its colour under it; it gives under the finger and comes back, and light gathers behind the glass where it is touched | `--beam`, `--drop-shine`, `--drop-top`, `--spring` |
| **lit from inside** | the one thing to look at first on Today (D406): coloured glass, its light rising from the foot, and the two buttons pressed most, clear glass. What anything lets fall is grey, never its own colour | `--lit`, `--pearl`, `--pearl-ink`, `--drop-fall`, `--pane-fall` |
| **field** | a step darker than the card | `--surface-2` |
| **act** | orange: buttons, links, the selected tab | `--accent`, `--accent-ink` (text), `--on-accent` |
| **meaning** | red for exams and today, green for done, the course colours for courses | `--danger`, `--ok`, `--c0` … `--c6` |
| **bars** | the top bar, the tab bar and what opens over a page: the same glass, tinted, and the only one that blurs | `--glass-bar`, `--glass-solid`, `--g-bar`, `--g-sheet` |
| **Spark** | the mascot speaks where the app explains itself; one drawing (`templates/_mascot.html`), its body a picture in glass (D394) | |
| **hand** | Caveat (D228): what Spark says, Today's date, the pledge's sentence; never advice, explanations or numbers to compare | `--font-hand` |
| **page** | Repetita Modern (D395), the letters mathematics is printed in: a finished course's cards, the titles and figures of Your story, the night its last star is lit, the names on a course's constellation and on the map (D396); nowhere else | `--font-page`, `--font-page-big` (`story.css`), `constellation.css`, `skymap.css` |
| **what is reached** | as the sky has it (D403): how well a topic is remembered is a star, a level a real constellation with as many stars as its number, a league a body (ringed planet, Moon, Sun, comet, northern lights). Lit once reached, its outline before. Stars and threads in the accent, bodies in their own colours in every look | `templates/_crest.html`, `_rank.html`, `web/emblems.py` |
| **a badge** | a lens of glass: its group goes round it, its lit satellites are its tier; still to earn, its outline with an arc for how far it is. Flat, in the same outline, without glass | `badge_lens` in `_crest.html`, `.bd`, `web/emblems.py` |
| **a place** | an icon of its own: a line, one plane of glass, one lit star, never two; on a tile in the accent, or alone over a title. What one does is Lucide's, and `sparkles` is what AI writes | `place_icon`, `art`, `OWN` in `web/icons.py` |
| **an icon's line** | by the size it is seen at: up to 21 px, from 22, from 28 | `--pen`, `--pen-lg`, `--pen-xl` |
| **the move** | from one league to the next: one body sets, the other rises, over a night that is the same in every look; under a second and a half, ended by a tap, still where motion is reduced; no confetti | `--scene`, `--scene-hill`, `--scene-halo` |
| **something earned** | it lights up where it stands: a thread and a few stars round it, a second and a half, once; on the night when it is a badge. Nothing falls, spins or shakes | `celebrate` in `motion.js`, `.lit-sky`, `cheer.js` |

Rules use tokens. `tests/test_design.py` counts the colours, font sizes, radii and shadows typed by hand in rules
and fails when one is added: a new value comes as a token. The other themes of Appearance (D156) keep their looks.

The scales (D403), the same in every look:

| scale | steps | tokens |
|---|---|---|
| **text** | 12, 13, 14, 15, 16, 17, 20, 24 and 30 px, in `rem` so that they follow the reader's own size (D329); 15 is a page's text, 17 a card's title, 30 a page's | `--type-1` … `--type-9` |
| **corners** | a mark 4, a chip 7, a field 11, a tile 14, a card 20, a sheet 26 px, and round; a little more where the browser draws them continuous | `--radius-mark`, `-xs`, `-sm`, `--radius`, `-lg`, `-xl`, `-full` |

Outside the scales, and written where they are: the words inside a drawing, as large as the drawing is; titles that
grow with the screen (`clamp`); a phone's fields, 16 px whatever the reader's size (AUDIT 299); the tab bar's names on
the narrowest phones; the clock of a session.

## Principles

1. **One question per screen.** Today answers "what now?"; Calendar "when?"; Tasks
   "what is due?"; You "am I keeping up?"; Settings "how should it plan?".
2. **Calm, then clear.** Grey grouped backgrounds, white cards, one accent colour
   for what can be tapped, colour for meaning only (course colours; red for exams,
   today and risk; green for done).
3. **Facts, not cheerleading.** "4 of 6 sessions this week", not "Amazing!!". A
   number the student can check against the calendar beats an adjective.
4. **Works without its scripts.** Every form posts; every page reads. Scripts add
   dragging, background saves and toasts.
5. **Phone first, keyboard welcome.** 44-pixel targets, a tab bar on a phone; N, T
   and the arrow keys on a desk.

## Tokens

All in `:root` of `style.css`, redefined for dark mode. The table is the first set (D37);
D156's themes and D222's Spark and Evening redefine them per theme.

| group | tokens | values (light / dark) |
|---|---|---|
| backgrounds | `--bg`, `--surface`, `--elevated`, `--material` | `#f2f2f7` / `#0e1015` (ink, not pure black, D58), `#fff` / `#1a1c23`, translucent bars |
| labels | `--text`, `--muted`, `--faint` | black, 60 % and 30 % grey; white and greys in dark |
| tint | `--accent`, `--accent-soft` | `#007aff` / `#0a84ff` |
| meaning | `--danger`, `--warn`, `--ok`, `--now` | red (exams, today, risk), orange (soon), green (done) |
| courses | `--c0` … `--c6`, `--c-none` | seven colours checked for colour-blind separation in both themes; no red |
| shape | the corners above (D403) | |
| type | Plus Jakarta Sans (D139), the platform's own as the fallback; the sizes above (D403) | |
| progress | `--ring` (the ring's colour: `--ok` when complete, `--accent` otherwise) | |

## Components

Existing: top bar with a segmented control, tab bar, cards, inset lists, stat
tiles, badges, progress bars (`w0`…`w100` classes, no inline style), pills, sheets
(native `popover`), the toast capsule, the calendar.

Added in this stage:

| component | what it shows | notes |
|---|---|---|
| **ring** | sessions done of planned, this week | an SVG circle with `pathLength="100"` whose `stroke-dasharray` attribute carries the share (an SVG attribute, not a style, so the Content-Security-Policy's ban on inline style holds); the number is written beside it, so the ring is never the only carrier of the value |
| **streak chip** | the streak in days, a flame-free mark | words, not emoji; a best streak beside it on You |
| **day grid** | the weeks since the plan began (four at least, counting weeks to come; twelve at most), one square per day: studied (green, three shades by sessions), forgiven, missed, rest, future | a `<table>` with a text label per cell for screen readers; colour plus shape (a dot for forgiven) |
| **milestone row** | reached milestones, and the next one with "2 days to go" | no badges, no unlock animation |
| **review card** | last week's numbers, one paragraph, one suggestion | "written by AI" when it was |
| **post card** | a focus session (course, what was done, time, effort, progress, whether the focus was checked, note, photos) or an explanation; the author's avatar, handle and university; Kudos (or "I got it" on an explanation) and Comment | the counts are of kudos and comments on this post, never of followers; a kudos tap is sent in the background and the bar is replaced in place |
| **stat tile** | a label, this week's value, and the student's own 4-week average beside it | deltas in muted text, never red or green: no guilt |
| **column chart** | a value per week, the current week in the accent and the earlier ones a tint of it, the 4-week average as a line and the weekly limit as a hairline on the same axis | SVG stretched to the width, text in HTML, a tooltip on each column, a table below (D22) |
| **meter** | the exam forecast: with the plan, and if the student stopped today, in the course's colour | rounded to 5 %, labelled as a model's estimate (D24) |
| **avatar** | the one the student made, a picture at an address of its own (`web/faces.py`, D403), the light from the upper left; until then the handle's first letter on one of the seven course colours | no photos of people, so no faces to moderate |
| **person row** | avatar, handle, university and programme, one action (Accept, Unfollow, Remove) | an inset list, as in iOS Settings |
| **typed task field** | one line in the new-task sheet: type a sentence, the fields below fill in | the fields stay editable; nothing is saved without "Add" |

## Screens

**Today** (`/p/<token>`). Title and date; a strip with the streak and the week's ring;
"Now" or "Up next" with what to do; sessions waiting for a report; on Mondays and
Tuesdays, last week's review card until it is opened; cheers received; tasks;
exams. On a wide screen the calendar is beside it.

**Calendar** (`/p/<token>/week`). Day, 3 Days, Week; drag to move a session, draw to
add a busy time. Unchanged in this stage.

**Tasks** (`/p/<token>/tasks`). Unchanged, except the new-task sheet's typed field.

**You** (`/p/<token>/you`; D332, once Progress). The week's time, sessions and streak over the
weeks before; the last five weeks day by day; each exam's readiness; the level; the memory
ranks and the records; more detail in a fold. Settings is the gear at its top.

**Activities** (`/p/<token>/you/activities`; D332). Every session logged, whoever sees it, week
by week, one course or all: the diary.

**Trends** (`/p/<token>/trends`; D22). The period (4 weeks, 12 weeks, the semester),
four stat tiles, a sentence on the direction, the exam forecast per course, hours
per week, sessions kept, study load, the numbers as a table, hours per course, the
parts of the day sessions are kept, focus. Progress shows a trajectory card linking
here.

**Focus** (`/p/<token>/focus`, the tab bar's centre). A course, or the plan's next
session, and Start; then the full-screen timer and Finish; then the log (D17).

**Community** (`/p/<token>/community`, new tab; D16). Without a handle, a card that
says what joining means and "Choose a handle", above the feeds. A segmented control:
Following (one's own shared posts and those of people one follows) and Explore
(everyone-posts, filtered by university, programme, course and kind). "People" with
the number of follow requests, and "Explain something".

**Post** (`/p/<token>/post/<id>`). The card, then its comments and a comment box;
the author of a comment and the author of the post can delete it.

**Profile** (`/p/<token>/profile`). Handle, university, programme, a line about
oneself, "I am 15 or older", a link to the guidelines; "Leave the network" keeps
the diary.

**A person** (`/p/<token>/u/<handle>`). Avatar, handle, university and programme,
bio; Follow, Requested, or Following; "Follows you"; the posts the viewer may see.
No follower counts.

**People** (`/p/<token>/people`). Search by handle, university or programme; those
asking to follow (Accept, Decline); following; followers (Remove); requests waiting.

**Explain it simply** (`/p/<token>/explain`; D19). The idea, its course, the
explanation, a sketch; for everyone by default.

**Tab bar.** Today, Calendar, Focus, Community, You: five, as iOS allows, Focus a disc in the
middle (D331). The courses are the book in the top bar; tasks are in Today's to-do and
behind the + button.

**Settings.** Adds the language, the appearance (Automatic, Light, Dark; D21), and
AI: on or off, with what is sent and to whom.

## Writing

- Second person, present tense, short sentences. French uses *tu*.
- Numbers as numerals, units spelled out once ("6 h of study").
- A button says what it does: "Add", "Follow", "Leave the network", not "OK".
- No exclamation marks in the interface; at most one, in a milestone.
- Never blame: "Nothing reported yesterday" rather than "You missed yesterday".

## Accessibility

Contrast at least 4.5:1 for text in both themes; a visible focus ring; every
graphic carries its value in text; `prefers-reduced-motion` turns off the ring's
animation; pages read in order without CSS.
