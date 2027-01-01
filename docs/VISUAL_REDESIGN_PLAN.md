# Visual redesign: the plan

The order in which [DESIGN_SYSTEM_ALIGNMENT.md](DESIGN_SYSTEM_ALIGNMENT.md) would be built, for the reasons in
[VISUAL_COHESION_AUDIT.md](VISUAL_COHESION_AUDIT.md). **Status: approved by the owner on 1 January 2027, all but the
study tips** ("they lose their purpose, to be understood at a glance"): those stay as they are, and other ideas for
them come after. The five questions at the end were answered as advised.

| Phase | State |
| --- | --- |
| 1. Common ground | Done (DECISIONS.md D403) |
| 2. Leagues and levels | Done (D403) |
| 3. *You* | Done (D403) |
| 4. Icons | Done (D403) |
| 5. Badges, rewards, decorations | Done (D403) |
| 6. Avatars | Done (D403) |
| 7. Methods, statistics | Done (D403) |
| 8. Settings | Done (D403) |
| 9. Every look | Done (D403) |

## How each phase goes

1. The owner approved them all at once, so each starts when the one before is merged; they see each one's before
   and after, and can stop or undo any.
2. One branch, one pull request, one merge: undoing a phase is one revert, and no data has to be moved back,
   because no phase writes any.
3. It ends with the pages before and after, the tests' result, what was measured, and what is next.

## The order

The owner's document put the leagues fourth and *You* fifth, after icons and avatars. Here they come second and
third: they are what the owner asked to see first, and *You* is made of the leagues' pieces.

| Phase | What | Touches | Rests on |
| --- | --- | --- | --- |
| 1 | Common ground: scales, the material of glass, the ceilings of the tests | `style.css`, `tests/test_design.py` | |
| 2 | Leagues and levels: five bodies, eight constellations, the ranking at the height of its points, the move | `_crest.html`, `league_week.html`, `community.html`, `person.html`, `_post.html` | 1 |
| 3 | *You*, the league in front | `you.html`, `activities.html`, the days | 1, 2 |
| 4 | Icons: twenty places, one stroke for the rest | `_art.html`, the menu, tiles | 1 |
| 5 | Badges, rewards, decorations | `rewards.html`, `_decor.html`, the gifts, the places offered on the map | 1, 2 |
| 6 | Avatars: the new finish on every part | `_avatar.html`, `avatar.html` | 1 |
| 7 | Methods, statistics | `_method_art.html`, `methods.html`, `trends.html` | 1 |
| 8 | Settings | `settings.html`, `settings_part.html` | 1, 4 |
| 9 | Every look once more: contrast, phone, keyboard, speed | nothing new | all |

*You* needs the badges' lens and three of the places' icons: they are drawn in phase 3, for that page alone, and
reused in phases 4 and 5.

## What each phase must show

**1. Common ground.** Every page at a phone's and a laptop's size, before and after, laid over each other: what
moved, and by how much. `design_audit.py` before and after. Risk: things that move by a hair. It hardly shows, and
the rest needs it.

**2. Leagues and levels.** The emblems at 28, 44 and 150 px in six looks; the week's ranking; a rise, a fall, a
week without a move; a post with an emblem. The tests of points, thresholds and moves unchanged and green. Risk:
low, only drawings.

**3. *You*.** The page of a student on their first day, after a month and after a year (made-up ones); each entry
of today's page, and where it is now. Risk: who knows today's order has to look twice. Nothing is taken away.

**4. Icons.** The twenty side by side in six looks at 20 and 32 px; every icon of the app and what it became.

**5. Badges, rewards, decorations.** The whole collection with nothing earned, a few and all; each badge's
condition word for word as before; the places offered on a full map, none over a name.

**6. Avatars.** Each of the 146 choices, old beside new, and a hundred at random; the weight of a ranking of ten,
before and after. All of it in one day: half the class in one hand and half in the other would look broken. Risk:
the highest of the nine, somebody who no longer sees themselves. So it comes late, when the rest is ready for it.

**7. Methods, statistics.** The same numbers from the same data, old chart beside new.

**8. Settings.** The list of entries before and after, equal; keyboard and screen reader.

**9. Every look.** `legible.mjs`, `spaces.mjs` and `page_cost.mjs` on the pages touched, in the twenty-four looks,
glass on, clear and off. What is found is mended before the last stop.

## Dependencies and risks

- **No new package**, no new font, no service.
- **Speed.** The bodies and lenses are drawn in a few lines each and shared within a page; avatars are served as
  cached drawings (phase 6). `page_cost.mjs` is run at phases 3, 5 and 6 against the version before.
- **Shared pictures.** The cards and posts a student shares are drawn on the device from some of the same parts:
  they are in the before and after of phases 2, 3 and 6.
- **The words.** Four languages; a new name is a new row in each.
- **Updates.** Who has the app open while a phase goes live keeps the old sheet until the next page, as today.

## Questions for the owner, answered on 1 January 2027

1. Do the four shapes (star, constellation, body in the sky, lens) convince? Everything else rests on them.
2. May the memory ranks be called as stars are, by magnitude, instead of bronze, silver, gold and ice like the
   leagues? Advised: yes. It changes words, not thresholds.
3. No more confetti, anywhere? Advised: yes. In their place, a light that comes on where it was earned.
4. Above level 8, does Orion stay while the number grows? Advised: yes.
5. Does phase 1 begin?
