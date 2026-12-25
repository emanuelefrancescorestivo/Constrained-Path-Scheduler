"""The scenes there are: each a drawing's rule, what it is called, the subjects it belongs to, and the words
by which a lecture shows it is about it (DECISIONS.md D345)."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from .sheet import Drawing
from .terms import TERMS

Rule = Callable[[random.Random], Drawing]


@dataclass(frozen=True, slots=True)
class Scene:
    key: str
    name: str  # in English: shown through `_`
    subjects: tuple[str, ...]
    terms: str  # "a|b|c", in the languages courses are taught in
    rule: Rule

    def draw(self, rng: random.Random) -> Drawing:
        return self.rule(rng)


SCENES: dict[str, Scene] = {}


def scene(key: str, name: str, subjects: str) -> Callable[[Rule], Rule]:
    def kept(rule: Rule) -> Rule:
        SCENES[key] = Scene(key, name, tuple(subjects.split()), TERMS[key], rule)
        return rule

    return kept
