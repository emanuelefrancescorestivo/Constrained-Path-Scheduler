# Visual cohesion audit

Asked by the owner on 31 December 2026: bring every area that still looks like the old app into the new
identity (liquid glass, warm neutral grounds, the semester's sky), without redesigning what works. This is the
first stage: it looks, measures and proposes. No application source was changed for it. What to build is in
[DESIGN_SYSTEM_ALIGNMENT.md](DESIGN_SYSTEM_ALIGNMENT.md), in what order in
[VISUAL_REDESIGN_PLAN.md](VISUAL_REDESIGN_PLAN.md). Nothing starts before the owner's yes.

## What it found, in five lines

1. **One hexagon says four different things.** A level, a league, a badge's tier and a memory rank all wear the
   same shape and the same metals, so a person has to read to know which one they are looking at.
2. **The new identity stops at the panels.** The glass, the grounds and the sky are one hand; the things that lie
   on them (icons, crests, avatars, methods, tips, decorations) are from four earlier ones.
3. **Half of the colours written by hand are in these areas**, the same in all twenty-four looks: they are why a
   league crest is black and gold on a pink page.
4. **The league, which the owner wants in front, is one word** beside a level's crest on *You*, and half of that
   screen is empty on a laptop.
5. **Nothing needs a migration.** Avatars are kept as the names of their parts, levels, leagues and badges are
   worked out from what the student did: all of it can be drawn anew without touching a record.

## How it was done

- The code: the theme system, every icon, the avatar's parts, crests, ranks, leagues, badges, gifts, methods,
  tips, trends, settings, the sky's decorations.
- `python benchmarks/design_audit.py` counts what is written by hand in the style sheets and the templates
  (`--where` says on which lines). Every count below is its output on 31 December 2026.
- `benchmarks/legible.mjs`, its pages changed for *You*, the days, rewards, the avatar's maker, methods, tips,
  trends and settings: every text of them against what is painted behind it, in the twenty-four looks.
- The six pictures the owner sent of their own laptop, taken as the source of truth. They are not in the
  repository: they show the owner's courses and address. The mock-ups shown to the owner use invented students.

## The numbers

| What is written in the style sheets | Different values | Uses |
| --- | --- | --- |
| Text sizes (`font-size`) | 83 | 805 |
| Line widths in drawings (`stroke-width`) | 39 | 174 |
| Corners (`border-radius`) | 34 | 339 |
| Text weights (`font-weight`) | 10 | 554 |
| Shadows (`box-shadow`) | 78 | 61 of them from a property |
| Colours by hand, outside the looks' own tokens | 138 | 198 |

The 198 colours by hand, by area: levels, leagues, ranks and badges 33; study methods and tips 33; avatars 31;
the sky and its decorations 28; rewards and gifts 13; *You* and its pages 2; the rest 58.

Icons: 88 Lucide files, 59 of them named in templates, 292 times; the most used are `circle-check` (30) and
`sparkles` (27). Drawings written straight into templates: 80, in 37 files. Emoji in templates: 20, 16 different.

## Area by area

### 1. Tokens and shared parts

- **Today.** The looks are well made: 311 custom properties, each look a set of them, the glass in three
  settings (`data-glass`: on, clear, solid). `docs/DESIGN.md` says how.
- **What is wrong.** There are tokens for colours and glass and almost none for the rest: sizes, corners and line
  widths are chosen each time, so two cards side by side differ by a hair. 58 colours by hand are spread in parts
  that belong to no area.
- **Wanted.** Nine text sizes, six corners, four line widths, one material for "a thing in glass" worked out from
  the look's accent and surface.
- **How.** New properties beside the old ones, areas moved one at a time, the ceilings of `tests/test_design.py`
  lowered at each step so the count can only go down.
- **Depends on** nothing. Everything else depends on it.
- **Risk in the looks.** A size that moves by a pixel moves a page: every page is photographed before and after.

### 2. Icons

- **Today.** Lucide for everything, and a coloured tile behind (`_art.html`, `style.css` `.art-*`) in some twenty
  fixed hues, the same in every look.
- **What is wrong.** `sparkles` stands for Spark, for AI, for rewards and for "new". The tiles are a rainbow on a
  page of three colours. Drawn at many sizes with one stroke, a small icon looks heavy and a large one thin.
- **Wanted.** Two families. What one *does* (close, search, add, share) stays Lucide, with one optical stroke.
  The app's *places* (the map, the league, badges, your days, methods, and so on) get twenty of their own: one
  line, one pane of glass, one lit star.
- **How.** One macro, `place_icon(name, size)`, taking its colours from the look; the tiles lose their hues.
- **Depends on** the line widths and the glass material of area 1.
- **Risk in the looks.** The star must be seen on light and dark, and in High contrast, where the pane becomes an
  outline.

### 3. Avatars

- **Today.** 146 choices in 15 parts (`service.AVATAR_PARTS`), drawn by `_avatar.html` with 114 colours by hand
  there and an outline in `style.css` (`--av-ink`).
- **What is wrong.** The black outline is what makes them childish; hair is one flat colour; the features sit low
  in the face; at 28 px, in the bar and the ranking, the outline is all one sees.
- **Wanted.** The same faces, softer: no outline, light from the upper left, a shadow under the hair, two tones
  for each thing, eyes that look somewhere. Recognisable at 28 px and in every look: skin, hair and clothes never
  take the look's colours.
- **How.** The same paths and the same names of parts, new finish. `options["avatar"]` does not change, so every
  saved avatar is itself, in the new hand.
- **Depends on** area 1. The new drawing is heavier than today's (about three times, in the mock-up; to be
  measured in the app before it ships): each avatar is served as one cached drawing, not written into every page.
- **Risk in the looks.** None in colour. The risk is a person who no longer sees themselves: every choice is
  compared, old beside new, before it goes live.

### 4. Leagues and levels

- **Today.** `src/cps/crests.py` has eight levels, five leagues and four badge tiers; `_crest.html` draws them
  all as a hexagon with a metal edge (`style.css` `.crest`, `.metal-*`), `_rank.html` and `_ranks.html` the memory
  ranks (`.rank-*`), with the leagues' own names, bronze to ice.
- **What is wrong.** See line 1 above. The black heart of the crest belongs to no look. The league's page is a
  podium with the same crests.
- **Wanted.** A level is a real constellation with as many stars as its number: the Pole Star, Canis Minor,
  Triangulum, the Southern Cross, Cassiopeia, Lyra, the Big Dipper, Orion. A league is a body in the sky: a ringed
  planet for bronze, the Moon for silver, the Sun for gold, a comet for ice, northern lights for aurora. A move
  between leagues is one body setting and the other rising.
- **How.** Drawings only. Points, thresholds, who moves up or down, the size of a group and every record stay as
  they are, in the same code.
- **Depends on** area 1.
- **Risk in the looks.** The bodies keep their own colours (the Moon is silver everywhere), so each is checked on
  the lightest and the darkest ground; the constellations take the look's accent.

### 5. *You*

- **Today.** `you.html`: a header, three tabs, two columns (`.you-cols`), then four equal buttons.
- **What is wrong.** On a laptop the league is a word beside a black hexagon in a small card; half of the right
  column is empty; the map, rewards, badges and flashcards are four buttons of the same weight.
- **Wanted.** Who you are and where you stand, at once: the avatar in the level's ring, the constellation, the
  league across half the width with friends at the height of their points. Then three full columns, the map as a
  picture, the badges on a shelf.
- **How.** A new order of the same parts. Records, memory ranks and details stay on the page, further down.
- **Depends on** areas 1 and 4, and on the badges' lens and three place icons, which come forward for it.
- **Risk in the looks.** The map stays dark in every look, on purpose.

### 6. Rewards, badges and the sky's decorations

- **Today.** Twenty families of badges in four groups and four rare ones, on the same hexagon; Spark's gifts and
  the postcards in grey boxes; eight decorations drawn flat (`_decor.html`) on a sky that is new.
- **What is wrong.** Earned and missing differ by a grey. Confetti (`celebrate` in `motion.js`, D30) fall over the
  very words that say what was earned. When a decoration is being placed, the numbered places lie over the topics'
  names: `SKY_DECOR_CLEAR` keeps them away from stars and from other decorations, not from words.
- **Wanted.** A badge is a glass lens: its orbit says its group, its lit satellites say its tier, a corona says it
  is rare. What is missing is engraved, with how far it is. Decorations in the same light as the leagues; the
  places shown as small sights, only where no name lies.
- **How.** Drawings, and one more thing to keep clear of when a place is offered. No badge, condition or gift is
  added or changed.
- **Depends on** areas 1 and 4.
- **Risk in the looks.** The engraved state must not vanish on pale grounds: it is a line, not a transparency.

### 7. Methods, tips and statistics

- **Today.** Each study method has a small scene with dark outlines (`_method_art.html`, `.ma-*`), each tip a
  coloured tile, each chart its own way of ending.
- **What is wrong.** The scenes decorate and say nothing; the tips' six hues mean nothing; the charts are right
  and look borrowed.
- **Wanted.** A method is a ring whose arcs are as long as its minutes; a tip is a small figure of what the study
  found; a line ends in a lit star where the student is now; the exam's forecast is two points joined.
- **How.** The same data and the same words. A tip's figure shows the idea and says that it is not a measure.
- **Depends on** area 1.
- **Risk in the looks.** Courses keep their own colours; the rest takes the accent.

### 8. Settings

- **Today.** The right entries in the right order, each with an icon in its own colour.
- **What is wrong.** Many colours, cards of unequal height, an e-mail address broken over two lines.
- **Wanted.** The same entries, neutral tiles in the look's colour, rows aligned, an address on one line.
- **How.** `settings.html` and `settings_part.html`; nothing moves to another place.
- **Depends on** areas 1 and 2.
- **Risk in the looks.** None beyond area 1's.

## Today's parts in the twenty-four looks

The words are readable: of 33,280 texts seen in 1,728 pictures of the nine pages (each look, a phone's width, and for
the looks that draw the sky, eleven hours of the day), two are under what they need, both by a little:

- "Moderate evidence" on *Study methods* in Night: 4.22 to 1 where 4.5 is wanted.
- A weekday's letter on *Your days* in Neurons by night, at one hour of the eleven: 4.40 to 1.

So the looks are not the trouble, and must not become it: the trouble is what does not listen to them. In every
look the crests keep a black heart and the metals of a cup, the tiles their twenty hues, the methods' scenes their
dark outlines, the tips their six colours. On Café or Matcha they are the loudest things on the page; in High
contrast they are the only ones with a gradient; on the dark looks the crest's black sinks into the page and only
its edge is left.

## What is kept, what goes

- **Kept and reused:** the looks' tokens, the three settings of the glass, `glass_art.py`'s things in glass, the
  chart of the sky (D396) and its stars, Spark in glass, the neuron of the answers, the avatars' paths, Lucide,
  the fire of the streak, the photographs of the focus places.
- **Goes, once nothing uses it:** the hexagon and its metals, the ranks' chips, the tiles' hues, the methods'
  scenes, the avatars' outline, the confetti if the owner agrees. Each is looked for in the whole repository before
  it is taken away.

## Not looked at

A real iPhone (the pictures of the owner's phone are of other screens); other browsers than Chromium for the nine
pages; how a person who has used the app since October feels about each change, which only the owner's friends can
say.
