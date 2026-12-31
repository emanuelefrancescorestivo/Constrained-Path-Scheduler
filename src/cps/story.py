"""
What a semester leaves (DECISIONS.md D395): each course as it was, topic by topic, with every recall, the
hours and the days, and how much of it was held from one day to the next. It is kept when the next semester
starts, where only hours and totals were; the finished course's cards and "Your story" are made from it.

Pure functions over what the plan already holds: nothing here reads a store, knows a page or speaks a
language, except for the numbers a card writes in words.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise

from .memory import Grade, MemoryState, Model

VOLUMES_KEPT = 12  # semesters, the last ones: six years of them
NAME_MOST = 80  # characters of a topic's or a course's name kept
FEW_TOPICS, FEW_ANSWERS = 3, 5  # under these a course has no proof to show
GAP_LEAST = 6  # days without the course before a pause is worth a word
RUN_LEAST = 4  # days of study in the ten after a pause that make it a comeback
STUBBORN_LEAST = 3  # recalls missed before a topic is said to have been hard
HELD_LONG = 30.0  # days of stability of a topic said to hold


@dataclass(frozen=True)
class Topic:
    """A topic as the plan starts it: when it was taught and what its lecture left."""

    name: str
    day: float  # taught, in days from the plan's start
    stability: float
    difficulty: float
    last: float  # the day its memory starts from
    weight: float = 1.0  # the weeks of lectures it stands for


@dataclass(frozen=True)
class Answer:
    """A recall of a topic, by the day it was given on."""

    topic: str
    day: float
    grade: Grade


def _after(topics: Sequence[Topic], answers: Iterable[Answer], model: Model, end: float) -> dict:
    """Each topic's memory and the day of its last recall, after the answers up to `end`."""
    state = {t.name: (MemoryState(t.stability, t.difficulty), t.last) for t in topics}
    for a in answers:
        if a.day <= end and a.topic in state:
            memory, last = state[a.topic]
            state[a.topic] = (model.review(memory, max(0.0, a.day - last), a.grade), a.day)
    return state


def held(topics: Sequence[Topic], answers: Sequence[Answer], model: Model, end: float) -> dict[str, tuple]:
    """Of each topic taught by `end`: the chance of recalling it then, and the days it holds."""
    out = {}
    for name, (memory, last) in _after([t for t in topics if t.day <= end], answers, model, end).items():
        out[name] = (model.retrievability(max(0.0, end - last), memory.stability), memory.stability)
    return out


def curve(
    topics: Sequence[Topic], answers: Sequence[Answer], model: Model, ends: Sequence[float]
) -> list[int]:
    """How much of a course would have been recalled at each of `ends`, out of a hundred: every topic of it
    counts, one not taught yet as nothing. An estimate of the memory model, and said to be one wherever it
    is shown."""
    if not topics:
        return [0 for _ in ends]
    out, state, rest = [], _after(topics, (), model, -math.inf), list(answers)
    whole = sum(t.weight for t in topics)
    for end in ends:
        while rest and rest[0].day <= end:
            a = rest.pop(0)
            if a.topic in state:
                memory, last = state[a.topic]
                state[a.topic] = (model.review(memory, max(0.0, a.day - last), a.grade), a.day)
        now = [
            t.weight * model.retrievability(max(0.0, end - state[t.name][1]), state[t.name][0].stability)
            for t in topics
            if t.day <= end
        ]
        out.append(round(100 * sum(now) / whole))
    return out


def widest_gap(days: Iterable[date], end: date) -> tuple[date, date] | None:
    """The longest stretch without study between two days of it, or up to `end`: its first and last empty
    day, when it is as long as `GAP_LEAST`."""
    studied = sorted(d for d in set(days) if d < end)
    best: tuple[date, date] | None = None
    for a, b in pairwise([*studied, end]):
        empty = (a + timedelta(days=1), b - timedelta(days=1))
        if (empty[1] - empty[0]).days + 1 >= GAP_LEAST and (
            best is None or empty[1] - empty[0] > best[1] - best[0]
        ):
            best = empty
    return best


def comeback(days: Iterable[date]) -> dict | None:
    """The best return after a pause: the first day of study after `GAP_LEAST` days without, when the ten days
    from it had at least `RUN_LEAST` of study. With how long the pause was and how many days in a row came
    after it."""
    studied = sorted(set(days))
    known, best = set(studied), None
    for a, b in pairwise(studied):
        empty = (b - a).days - 1
        soon = sum(1 for k in range(10) if b + timedelta(days=k) in known)
        if empty < GAP_LEAST or soon < RUN_LEAST:
            continue
        run = 1
        while b + timedelta(days=run) in known:
            run += 1
        found = {"day": b, "empty": empty, "run": run}
        if best is None or (run, empty) > (best["run"], best["empty"]):
            best = found
    return best


def stubborn(topics: Iterable[Mapping]) -> dict | None:
    """The topic that took the most tries: recalled in the end, after `STUBBORN_LEAST` times it was not. With
    the day it went in."""
    best: dict | None = None
    for topic in topics:
        log = topic["log"]
        missed = sum(1 for _day, ok in log if not ok)
        if missed < STUBBORN_LEAST or not log[-1][1]:
            continue
        last = max(i for i, (_day, ok) in enumerate(log) if not ok)
        found = {"topic": topic["name"], "missed": missed, "day": log[last + 1][0]}
        if best is None or missed > best["missed"]:
            best = found
    return best


def thinned(n: int, always: Iterable[int], most: int) -> list[int]:
    """Which of `n` things in a row are shown where there is room for `most`: `always`, and of the others as
    many as are left, as far apart as each other."""
    if n <= most:
        return list(range(n))
    fixed = set(always)
    others = [i for i in range(n) if i not in fixed]
    left = max(0, most - len(fixed))
    return sorted([*fixed, *(others[math.floor((k + 0.5) * len(others) / left)] for k in range(left))])


def can_prove(course: Mapping) -> bool:
    """Whether a course has enough behind it for its cards: a few topics, each put to the test."""
    tested = [t for t in course["topics"] if t["log"]]
    return len(tested) >= FEW_TOPICS and sum(len(t["log"]) for t in tested) >= FEW_ANSWERS


# -- the figure behind a course's constellation (DECISIONS.md D398) ---------------------------------------
# An old atlas drew one behind the stars and called them by it. Here it is chosen from the words of the
# course's name, then of its topics, in the languages the app speaks; the first that is about one. The
# student may choose another. The drawings are the page's (`static/storyfigures.js`).

_FIGURES = (
    ("staff", r"medic|clinic|anatom|physiolog|fisiolog|patholog|patolog|histolog|istolog|nurs|infermier|"
              r"infirmier|enfermer|health|\bsante\b|salut|\bsalud|cardio|epidemi|surger|chirurg|cirug|dental|odont"),
    ("neuron", r"neuro|machine learning|deep learning|apprentissage|apprendimento|aprendizaje automat|"
               r"artificial|artificiel|intelligen|cogniti|psycho|psico|psychia|psichi|psiqu"),
    ("helix", r"biolog|biochem|biochim|bioquim|genetic|genom|molecul|molecol|botan|zoolog|"
              r"ecolog|microb|cellul"),
    ("flask", r"chem|chim|quimic|pharmac|farmac|material|\bmatter\b"),
    ("scales", r"econom(?!etr)|financ|finanz|account|contabil|comptab|\bmarket|marketing|business|management|"
               r"gestion|\bdroit|\bdiritt|derecho|\blaws?\b|legal|juridi|giurid|tribut|\btax|fiscal"),
    ("bell", r"statist|estadist|probab|stocast|stochast|estocast|econometr|\bdata\b|\bdati\b|donnees|"
             r"\bdatos\b|bayes|sampling|random"),
    ("serpent", r"python|program|informati|comput|algorit|coding|software|database|bases de donnees|\bweb\b|"
                r"\bcode\b|cryptograph|crittograf|operating system|systemes d.exploitation"),
    ("cube", r"algebr|linear|lineaire|geometr|matri|vector|vettor|vectori|topolog|number theory|combinator|"
             r"discrete|discret|logic|logiqu"),
    ("saddle", r"analys|analis|calcul|differenti|diferenci|differenzi|equation|equazion|ecuacion|optimi|"
               r"ottimizz|convex|conve|mathemat|matemat|\bmaths?\b"),
    ("pendulum", r"physic|physique|\bfisic|mechan|meccanic|mecan|dynam|dinami|thermo|termo|quantum|quantique|"
                 r"quantistic|cuantic|waves|\bondes|optic|optique|ottic|electr|elettr|magnet"),
    ("gear", r"machin|macchin|maquin|motor|robot|automat|manufactur|production|produzion|produccion|"
             r"industri"),
    ("compasses", r"engineer|ingegn|ingenier|\bdesign|disegno|dessin|dibujo|architect|architett|arquitect|"
                  r"construct|costruzion|construccion|structures|struttur|urban"),
    ("globe", r"geograph|geograf|geolog|internat|internaz|internac|politi|geopolit|sociolog|anthropolog|"
              r"antropolog|\bglobal|\beurop|climat|\bclima"),
    ("column", r"histor|\bstoria\b|histoire|archeolog|arqueolog|classic|\blatin|\bgreek|\bgrec|\bgreco|roman|"
               r"\barts?\b|\bartes?\b|\barte\b|museum|patrimoin|philosoph|filosof|ethic|ethique|\betica"),
    ("lyre", r"\bmusi|\bsound\b|\bsuono|theatr|teatr|cinema|\bfilm|\bdanse|\bdanza|\bdance"),
    ("quill", r"letterat|literat|litterat|\blettres|lingu|langue|language|linguaggi|english|anglais|inglese|"
              r"ingles|french|francais|francese|frances|german|allemand|tedesco|aleman|spanish|espagnol|spagnol|"
              r"espanol|italian|writing|scrittura|ecriture|escritura|journalis|giornalis|period|communicat|"
              r"comunicaz|comunicac|pedagog|educat|educaz|educac"),
)  # fmt: skip
FIGURE_ELSE = "key"  # of a course that says nothing of itself


def figure_of(course: str, topics: Iterable[str] = ()) -> str:
    """The figure of a course: what its name is about, or else what most of its topics are."""

    def about(words: str) -> str | None:
        plain = unicodedata.normalize("NFKD", words.casefold())
        plain = "".join(c for c in plain if not unicodedata.combining(c))
        return next((key for key, said in _FIGURES if re.search(said, plain)), None)

    named = about(course)
    if named:
        return named
    found = Counter(key for topic in topics if (key := about(topic)))
    return found.most_common(1)[0][0] if found else FIGURE_ELSE


# -- numbers in words ----------------------------------------------------------------------------------
# A theorem writes its numbers in words. From nought to ninety-nine; past it, in figures.

_UNITS = {
    "en": "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen",
    "it": "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici "
    "quindici sedici diciassette diciotto diciannove",
    "fr": "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
    "dix-sept dix-huit dix-neuf",
    "es": "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
    "dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro "
    "veinticinco veintiséis veintisiete veintiocho veintinueve",
}
_TENS = {
    "en": "twenty thirty forty fifty sixty seventy eighty ninety",
    "it": "venti trenta quaranta cinquanta sessanta settanta ottanta novanta",
    "fr": "vingt trente quarante cinquante soixante",
    "es": "veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa",
}


def in_words(n: int, lang: str) -> str:
    """A whole number as a sentence writes it before a noun: "thirty-five", "trentacinque", "trente-cinq",
    "treinta y cinco"; and in Spanish "treinta y un temas"."""
    lang = lang if lang in _UNITS else "en"
    units = _UNITS[lang].split()
    if not 0 <= n <= 99:
        return str(n)
    if lang == "es" and n % 10 == 1 and n != 11:
        return {1: "un", 21: "veintiún"}.get(n) or f"{_TENS[lang].split()[n // 10 - 2]} y un"
    if n < len(units):
        return units[n]
    tens = _TENS[lang].split()
    ten, one = divmod(n, 10)
    if lang == "fr":
        if n < 70:
            word = tens[ten - 2]
            return word if not one else f"{word} et un" if one == 1 else f"{word}-{units[one]}"
        if n < 80:
            return "soixante et onze" if n == 71 else f"soixante-{units[n - 60]}"
        return "quatre-vingts" if n == 80 else f"quatre-vingt-{units[n - 80]}"
    word = tens[ten - 2]
    if not one:
        return word
    if lang == "es":
        return f"{word} y {units[one]}"
    if lang == "it":  # ventuno, trentotto: the ten loses its vowel before another; ventitré has an accent
        return (word[:-1] if one in (1, 8) else word) + ("tré" if one == 3 else units[one])
    return f"{word}-{units[one]}"


def roman(n: int) -> str:
    """A volume's number: III."""
    out = ""
    for value, sign in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + sign, n - value
    return out
