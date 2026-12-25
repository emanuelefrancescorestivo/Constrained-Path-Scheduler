"""
What a lecture is about, of what the app can draw (DECISIONS.md D345), from the words it says: a phrase that
belongs to one subject alone (`terms.TERMS`), said often enough for a text of its length, or once in its title.
A course nobody has read yet is told by its name, and then by its subject only.

No model, no cost, and nothing kept but the drawings' keys. Rejected: a match on any word a drawing's subject
uses, which gave a law course on "successioni" drawings of sequences.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from functools import cache

from .registry import SCENES

RULES = 1  # raised when what is found changes: what is kept with a lecture's text is worked out again
MOST = 8  # drawings for one lecture, those it says the most about
LEAST = 4  # points: a phrase counts two, a word one, so two mentions of the one or four of the other
LONG = 2500  # words of text for each point asked: a book names in passing what it is not about
SHORT = 150  # words under which one mention is enough: a list of topics, a week of a programme

_WORD = re.compile(r"[^\W_]+")


def words(text: str) -> list[str]:
    """The words of a text in the form they are compared in: no capitals, no accents, no plural."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    return [_one(w) for w in _WORD.findall("".join(c for c in plain if not unicodedata.combining(c)))]


def _one(word: str) -> str:
    if word.endswith("eaux"):
        return word[:-1]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


@cache
def _phrases() -> dict[str, list[tuple[tuple[str, ...], str]]]:
    """Every phrase, by its first word: (its words, the drawing it speaks of)."""
    out: dict[str, list[tuple[tuple[str, ...], str]]] = {}
    for key, scene in SCENES.items():
        for phrase in dict.fromkeys(tuple(words(t)) for t in scene.terms.split("|")):
            out.setdefault(phrase[0], []).append((phrase, key))
    return out


def _said(text: Sequence[str]) -> Counter[tuple[tuple[str, ...], str]]:
    index = _phrases()
    out: Counter[tuple[tuple[str, ...], str]] = Counter()
    for i, word in enumerate(text):
        for phrase, key in index.get(word, ()):
            if len(phrase) == 1 or tuple(text[i : i + len(phrase)]) == phrase:
                out[phrase, key] += 1
    return out


def about(text: str, title: str = "") -> list[str]:
    """The drawings a lecture is about, those it speaks of most first."""
    body = words(text)
    least = 1.0 if len(body) < SHORT else max(LEAST, len(body) / LONG)
    points: Counter[str] = Counter()
    for (phrase, key), n in _said(body).items():
        points[key] += min(n, 6) * min(len(phrase), 2)
    points = Counter({key: n for key, n in points.items() if n >= least})
    for (_phrase, key), _n in _said(words(title)).items():
        points[key] += 1000
    return [key for key, _n in points.most_common(MOST)]


# --------------------------------------------------------------------------------------------- #
# By a course's name
# --------------------------------------------------------------------------------------------- #

_KINDS = (
    "real|complex|functional|mathematical|numerical|advanced|vector|multivariable|introduction|to|differential|and|integral|"
    "reelle|complexe|fonctionnelle|mathematique|numerique|approfondie|differentiel|integral|et|a|l|une|"
    "reale|complessa|funzionale|matematica|matematico|numerica|differenziale|integrale|e|di|"
    "real|compleja|funcional|matematico|diferencial|y|de|i|ii|iii|iv|v|vi|elements|cours|course|corso"
)
SUBJECTS: tuple[tuple[str, str], ...] = (
    ("algebra", r"\balgebr\w*|\blinear maths?\b"),
    # "Analysis 3" is of functions; data, finance, texts and markets are analysed too.
    ("analysis", rf"^(?:(?:{_KINDS}|\d+)\s)*(?:analysis|analyse|analisi|calculus|calcul|calcolo|calculo)(?:\s(?:{_KINDS}|\d+\w?|[a-d]))*$"),
    ("chance", r"\bprobabilit\w*|\bprobabilidad\w*|\bstati?sti\w*|\bestadistic\w*|\bstochasti\w*|\bstocasti\w*|\beconometri\w*|\bbiostat\w*|\bdata analysis\b|\banalyse de donnee"),
    ("computing", r"\bprogramm\w*|\bprogramacion\b|\binformati(?:que|ca)\b|\bcomputer science\b|\balgorithm\w*|\balgoritm\w*|\bdata structure|\bstructures? de donnee|\bstrutture dati|\bestructuras? de dato|\bpython\b|\bjava\b|\bsoftware\b|\bcoding\b|\bcompiler|\bcomputability"),
    ("learning", r"\bmachine learning\b|\bdeep learning\b|\bstatistical learning\b|\bapprentissage (?:automatique|statistique|profond|machine|par)\b|\bapprendimento (?:automatico|statistico|profondo)\b|\baprendizaje (?:automatico|profundo|estadistico)\b|\bneural\w*|\bneurone\b|\bartificial intelligence\b|\bintelligence artificielle\b|\bintelligenza artificiale\b|\binteligencia artificial\b|\breinforcement\b|\bnatural language\b|\bcomputer vision\b|\bdata science\b|\bscience des donnee|\b(?:ai|ia|ml|nlp)\b"),
    ("discrete", r"\bdiscret\w*|\bcombinator\w*|\bgraph theory\b|\btheorie des graphe|\bteoria dei grafi\b|\bteoria de grafo|\blogic\b|\blogique\b|\blogica\b"),
    ("optimisation", r"\boptimi[sz]\w*|\bottimizzazione\b|\boptimizacion\b|\boperations? research\b|\brecherche operationnelle\b|\bricerca operativa\b"),
    ("maths", r"\bmaths?\b|\bmathemati\w*|\bmatematic\w*"),
)  # fmt: skip
_ETHICS = re.compile(r"\b(?:ethic|ethique|etica|philosoph|filosofi)\w*")
_MACHINES = re.compile(
    r"\b(?:ai|ia|artifici\w*|algorithm\w*|algoritm\w*|data|donnee|digital\w*|numerique|tech\w*)\b"
)


def of_subject(course: str) -> list[str]:
    """The drawings of a course's subject, told by its name alone; none when it says none of them."""
    name = " ".join(words(course))
    if _ETHICS.search(name):
        subjects = {"ethics"} if _MACHINES.search(name) else set()
    else:
        subjects = {subject for subject, rule in SUBJECTS if re.search(rule, name)}
        if len(subjects) > 1:
            subjects.discard("maths")  # "Mathematics: linear algebra" is linear algebra
    return [key for key, scene in SCENES.items() if subjects & set(scene.subjects)]


def together(lists: Iterable[Sequence[str]]) -> list[str]:
    """Several lectures' drawings as one course's: each once, what more of them speak of first."""
    seen: Counter[str] = Counter()
    for keys in lists:
        seen.update(dict.fromkeys(keys, 1))
    return [key for key, _n in seen.most_common()]
