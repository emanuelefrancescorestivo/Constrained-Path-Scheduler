"""
The app's own drawings, for the Pictures game (DECISIONS.md D345): the owner, on a game that had become
definitions with a word taken out, "perchance we can make images of our own based on the lectures".

Each scene (`registry.SCENES`) is a rule that makes a question on a drawing, with new numbers every time: the
answer is worked out from the same numbers the drawing is made of, so it is right, there is no end of them,
and they cost nothing. `reading` tells which a lecture is about from its own words. `told` draws what a lecture
says, whatever it is about (D346).

Rejected: pictures by a model that makes images, which draw a plausible graph and not the right one; pictures
described by a language model, for who said yes to AI alone, at a cost for each lecture, with nobody to check
them; ready-made images from the web, which are someone's.
"""

from __future__ import annotations

from . import algebra, analysis, chance, computing, machines, told
from .reading import RULES, about, of_subject, together
from .registry import SCENES, Scene
from .sheet import Drawing, Option

__all__ = ["RULES", "SCENES", "Drawing", "Option", "Scene", "about", "algebra", "analysis", "chance",
           "computing", "machines", "of_subject", "together", "told"]  # fmt: skip
