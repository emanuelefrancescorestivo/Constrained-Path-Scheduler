"""
Study methods (DECISIONS.md D225): a session's shape to try, after a gym's workout plans
("schede"), each a few steps with their minutes, how strong the evidence is that it works, the
studies it rests on and what they do not show. The owner, 2026-12-07: "templates with study
frameworks to try (theory, exercise, reflection; recall what you know, fill the gaps, exercise;
exercise, find the gaps, retry) but they must have a solid anecdotal or neuroscientific base".

The rules, which `tests/test_studymethods.py` checks, are the tips' (D62): every source is one of
`tips.SOURCES`, an entry of docs/REFERENCES.md marked checked; a number in a method's words is one
its sources state; a method no study tests says so ("anecdotal") and names the nearest evidence.
The words are English; `service` translates them where they are shown. Pure data.
"""

from __future__ import annotations

from dataclasses import dataclass

# How strong the evidence is, with as many dots: strong and moderate as the tips say them (D62);
# "anecdotal" for a method known from practice that no study tests as such.
STRENGTHS = {
    "strong": ("Strong evidence", 3),
    "moderate": ("Moderate evidence", 2),
    "anecdotal": ("Anecdotal", 1),
}


@dataclass(frozen=True)
class Step:
    name: str
    minutes: int
    what: str  # what to do in it, in a sentence


@dataclass(frozen=True)
class Method:
    key: str
    name: str
    steps: tuple[Step, ...]
    strength: str
    why: str
    limits: str
    sources: tuple[str, ...]  # keys of `tips.SOURCES`

    @property
    def minutes(self) -> int:
        return sum(s.minutes for s in self.steps)


METHODS = (
    Method(
        "recall-first",
        "Recall, fill the gaps, practise",
        (
            Step("From memory", 10, "Close your notes and write down all you remember of the topic."),
            Step("Fill the gaps", 15, "Open your notes: mark what was missing and read it again."),
            Step("Practise", 20, "Exercises on what was missing, without looking."),
            Step("One line", 5, "Write what slipped your mind: it is where you start next time."),
        ),
        "strong",
        "Recalling from memory fixes a topic more than reading it again (Karpicke & Roediger, 2008). "
        "In classrooms, tests raised results to a medium extent across 222 studies (Yang et al., 2021). "
        "Trying before studying helps when the right answers are studied after (Pan & Carpenter, 2023): "
        "that is why the second step is never skipped.",
        "The studies used vocabulary, texts and lectures; over a whole exam the effect may differ.",
        ("karpicke2008", "yang2021", "pan2023"),
    ),
    Method(
        "theory-practice",
        "Theory, practice, reflection",
        (
            Step("Theory", 20, "Read the notes once, slowly, explaining each step to yourself."),
            Step("Practice", 30, "Exercises without the solutions; check each one after."),
            Step("Reflection", 10, "For each mistake, write in a line why it happened."),
        ),
        "moderate",
        "Practice testing is among the techniques of high use, explaining to yourself among the "
        "moderate ones, in a review of ten techniques (Dunlosky et al., 2013).",
        "Its parts were studied, not this order of them.",
        ("dunlosky2013",),
    ),
    Method(
        "try-first",
        "Try, find the gaps, try again",
        (
            Step("Try", 15, "Do the exercises before opening your notes, as well as you can."),
            Step("Find the gaps", 15, "Check the solutions and study what you got wrong."),
            Step("Try again", 15, "Do the same exercises again, without looking."),
        ),
        "moderate",
        "Being tested helps more than studying again (Adesope et al., 2017), and trying before studying "
        "helps even with many wrong first answers, when the right answers are studied after "
        "(Pan & Carpenter, 2023).",
        "It works through the second step: guessing alone does not teach.",
        ("adesope2017", "pan2023"),
    ),
    Method(
        "interleave",
        "Mix the exercises",
        (
            Step("Mix", 30, "Take exercises from two or three topics and take them in turns."),
            Step("Check", 10, "Check each answer and note which kind of problem tripped you."),
        ),
        "moderate",
        "Taking kinds of problems in turns helped to a moderate extent across 59 studies, for mathematical "
        "tasks too (Brunmair & Richter, 2019), and in a trial with 787 grade-7 students "
        "(Rohrer et al., 2020).",
        "For words, studying them in blocks did better (Brunmair & Richter, 2019).",
        ("brunmair2019", "rohrer2020"),
    ),
    Method(
        "explain",
        "Explain it simply",
        (
            Step("Explain", 10, "Explain the topic in plain words, as to a friend, without notes."),
            Step("Stumbles", 10, "Open your notes where you stumbled and read just that."),
            Step("Explain again", 10, "Explain it again, from the start."),
        ),
        "anecdotal",
        "Known as the Feynman technique, from practice. The nearest evidence is explaining to yourself, "
        "of moderate use in a review of ten techniques (Dunlosky et al., 2013).",
        "No study tests the technique itself.",
        ("dunlosky2013",),
    ),
)
BY_KEY = {m.key: m for m in METHODS}


def sentences() -> list[str]:
    """Every sentence a student reads here, for `tests/test_i18n.py`."""
    out = [label for label, _dots in STRENGTHS.values()]
    for m in METHODS:
        out += [m.name, m.why, m.limits]
        for s in m.steps:
            out += [s.name, s.what]
    return out
