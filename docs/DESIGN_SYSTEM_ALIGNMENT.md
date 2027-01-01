# One universe: aligning the design system

What the areas of [VISUAL_COHESION_AUDIT.md](VISUAL_COHESION_AUDIT.md) are to become. Approved by the owner on
1 January 2027, all but the study tips, which stay as they are: a tip has to be understood at a glance. It adds to
[DESIGN.md](DESIGN.md), which stays the working description of what is live; how far it has come is in
[VISUAL_REDESIGN_PLAN.md](VISUAL_REDESIGN_PLAN.md).

## The rule

**What you have earned is light; what is missing is engraved.** It is already how the map works: a topic you
remember is a lit star, one you have not met is a faint point on the chart. The same rule holds for a league, a
level, a badge and a decoration, so a person learns it once.

## One shape for each idea

| Idea | Shape | Says how much with | Missing |
| --- | --- | --- | --- |
| How well a topic is remembered | A star | Its size and light, as on the map | A small ring |
| Level | A real constellation | As many stars as its number | Its threads, dotted |
| League | A body in the sky | Which body: planet, Moon, Sun, comet, northern lights | Its outline |
| Badge | A lens of glass | Its orbit is its group, its lit satellites its tier | The lens engraved, an arc for how far it is |
| Rare badge | A lens with a corona | It has no tier | The corona's outline |

No two ideas share a shape, and no shape needs its colour to be told from another.

**The levels' stars** (names in the app stay: Spark, Neuron, Synapse, Circuit, Cortex, Network, Insight,
Mastery): the Pole Star, Canis Minor, Triangulum, the Southern Cross, Cassiopeia, Lyra, the Big Dipper, Orion.
Their places come from the stars' right ascension and declination (J2000), checked against Wikipedia's lists of the
stars of each constellation; the Big Dipper's are the ones `benchmarks/star_sky.py` already uses. Above level 8 the
name stays and Orion with it, and the number grows.

**The groups' orbits:** ticks like days for Habit, small stars for Memory, a cross-hair for Focus, two orbits for
Together.

## Four layers, kept apart

1. **Structure**: sizes, corners, line widths, spaces, the order of a page. The same in every look.
2. **Theme colours**: the look's own tokens. A part asks for a role (`--accent`, `--surface`, `--line`), never for
   a colour.
3. **Decorative assets**: what a look brings (its sky, its thing in glass, its ground) and what the sky holds
   (bodies, decorations). Loaded where they are seen, never needed to understand the page.
4. **What a person chose**: their look, glass on or off, their avatar, their decorations. Never recoloured by the
   other three.

A new look is then only layer 2 and, if it wants, layer 3. No part may ask which look it is in.

## The scales

- **Text**: nine sizes, from 12 px up; a phone's fields stay at 16 px or more (`tests/test_design.py`).
- **Corners**: a mark, a chip, a field, a tile, a card, a sheet, and round.
- **Lines in drawings**: four, chosen by the size the drawing is seen at, not by the drawing.
- **Shadows**: the ones that are properties today, and no others.

The values are fixed in the first phase from what the pages use most, so that most things do not move.

## The material

A thing in glass has one light, from the upper left, and five layers: its body, the shade on the lower right, a
bright rim, a sheen, the shadow it casts. Each is worked out from the look's `--accent` and `--surface` once for
light looks and once for dark ones. With glass turned off the same thing is flat, with the same outline: it never
loses its meaning. Nothing small moves or blurs what is behind it, for the speed won in AUDIT 330.

Dense things stay plain: tables, charts, small text, the calendar's blocks. Glass is for what is held or pressed.

## The parts

| Part | Sizes | States | Where |
| --- | --- | --- | --- |
| `level(n, progress)` | 28, 44, 120 px | Lit, dotted | *You*, a profile, the bar, a post |
| `league(name)` | 28, 44, 150 px | Lit, outline | *You*, Community, the league's page, a post |
| `badge(family, tier, progress)` | 44, 98 px | Lit, engraved, rare | Rewards, *You*, a post |
| `place_icon(name)` | 20, 24, 32 px | Rest, chosen | Menu, tiles, settings |
| `ring(parts)` | 64, 122 px | Still, running | Methods, focus, the avatar's level |
| `row(label, value, action)` | One | Rest, pressed, disabled | Settings, the league's rules |
| `decoration(key, size)` | 28, 64 px | Lit, outline | The map, rewards |

Each is one macro and one block of style, with its name said to a screen reader once and the drawing hidden from
it. A part is shown in the six looks that ask most of it (Café, Spark, Matcha, Evening, Starry night, High
contrast) before it goes on a page.

## Avatars

The parts keep their names and paths. The finish changes: no outline; a shade and a light for each colour, both
worked out from it; the light from the upper left like everything else; a soft shadow of the hair on the face and
of the head on the neck; an iris and a glint; brows and lips in a darker tone of the hair and the skin. Below
40 px the small shadows go. An avatar takes nothing from the look around it.

## Movement

- Something earned *lights up* where it stands: threads are drawn, then the star, in under a second and a half.
- A change of league is one scene, short, that can be skipped: one body sets, the other rises. Going down is the
  same scene, calm, without a word of blame.
- Nothing falls, bounces or shakes. With "reduce motion" everything appears as it ends.

## To stay readable

- Text on glass is measured against what is really behind it (`benchmarks/legible.mjs`): 4.5 to 1, or 3 to 1 when
  large.
- A shape that matters has 3 to 1 against its ground, lit or engraved.
- Colour is never alone: a tier is a number of satellites, a league has its name, a trend its value.
- What can be tapped is 44 px on a phone.

## What this does not touch

Points, levels' thresholds, the leagues' sizes and moves, badges' conditions, gifts, streaks, the memory model, the
planner, any record, any saved avatar or decoration, the words of the app (but for the memory ranks' names, if the
owner says yes).
