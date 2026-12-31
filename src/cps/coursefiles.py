"""
What the files of a course on Moodle are about, and when each was taught, from what they hold
(DECISIONS.md D340).

The names teachers give say little ("cm 09-students", "Econ_AI_03", "Lecture 12", "Slides S1"), and the day
a file was put on Moodle can say something false: five lectures put there together on the last evening were
not given in one week. What the files open with says it: a title, a day; and a course's calendar, where
there is one, says it for all of them.

- `kind_of`: notes to learn from, exercises, solutions, exam practice, a book or an article, or a
  file about the course itself; only the first are topics;
- `names`: how each file is called as a topic, "cm 09 · Normal Subgroups and Factor Groups", its
  title read from its first lines, those that the course's files share left aside;
- `points`: the sections of a file, from its numbered headings or its plan;
- `settle`: the teaching week of each file, from the best that is said of it, the numbers of a series in
order;
- `of_class`: whether a file is a list of the class, never read (AUDIT 277).

Pure functions on text: nothing is downloaded or kept here.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import pairwise
from typing import NamedTuple

from . import coursepages, syllabus
from .coursepages import folded, plain_word, spaced

# --------------------------------------------------------------------------- #
# A list of the class is not notes (AUDIT 277)
# --------------------------------------------------------------------------- #

# A line of a list of the class: a name and perhaps its marks ("7. Ada LOVELACE 15.5 12",
# "Noether, Emmy abs"), or a student's number and theirs ("22301234 15.5").
_MARK = r"(?:\d{1,3}(?:[.,]\d{1,2})?(?: ?/ ?\d{1,3})?|abs\w*|n/?a|-)"
_PERSON = re.compile(
    r"(?:\d{1,9}[.)]?[ ;|]+)?(?P<name>[^\W\d_][^\W\d_'’.\-]*(?:,? ?[ '’.\-][^\W\d_][^\W\d_'’.\-]*){1,5})"
    rf"(?P<marks>(?:[ |;,:]+{_MARK})*)|[a-z]?\d{{6,9}}(?P<alone>(?:[ |;,:]+{_MARK})+)",
    re.IGNORECASE,
)
_ONLY_MARKS = re.compile(rf"{_MARK}(?:[ |;,:]+{_MARK})*", re.IGNORECASE)
_NUMBER = re.compile(r"\d{1,3}(?:[.,]\d{1,2})?")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
CLASS_LEAST = 8  # lines of people before a file is taken for a list of them


def of_class(text: str) -> bool:
    """Whether a file's text is a list of the class, with its marks or without, whatever the file is called
    (AUDIT 277): most of its lines are people. The titles of a table of contents look alike, but the numbers
    after them only grow; a list without numbers has its surnames in capitals, or an address a line."""
    lines = [line for raw in text.splitlines() if (line := " ".join(raw.split()))][:400]
    people, sure, others = 0, 0, 0
    marks: list[float] = []
    named = False  # whether the line before was a person's: a table read a cell a line has the mark after
    for line in lines:
        if len(line) > 160:  # a paragraph
            others, named = others + 1, False
            continue
        found = _PERSON.fullmatch(line)
        words = (found["name"] or "").replace(",", " ").split() if found else []
        if _EMAIL.search(line):
            people, sure, named = people + 1, sure + 1, False
            continue
        if found and (found["alone"] or sum(w[:1].isupper() for w in words) > 1):
            people, named = people + 1, True
            sure += _in_capitals(words)
            tail = found["alone"] or found["marks"]
        elif _ONLY_MARKS.fullmatch(line):
            tail = line if named else ""
        else:
            others, named = others + 1, False
            continue
        if number := _NUMBER.search(tail):
            marks.append(float(number[0].replace(",", ".")))
            named = False
    if people < CLASS_LEAST or people < others:
        return False
    if 2 * len(marks) >= people:
        return 5 * sum(b < a for a, b in pairwise(marks)) >= len(marks)
    return 2 * sure >= people


def _in_capitals(words: Sequence[str]) -> bool:
    """Whether some words are in capitals and some not, as a surname among a person's names is written."""
    loud = [w.isupper() for w in words if len(w) > 2]
    return any(loud) and not all(loud)


# --------------------------------------------------------------------------- #
# What a file is for
# --------------------------------------------------------------------------- #

_EXERCISES = re.compile(
    r"\b(exercises?|exercices?|esercizi\w*|esercitazion[ei]|ejercicios?|problems|"
    r"problem (?:sets?|sheets?|class(?:es)?|\d+)|worksheets?|"
    r"td ?\d*|tp ?\d*|travaux (?:diriges|pratiques)|tutorials?|homeworks?|assignments?|devoirs?|uebung\w*|"
    r"ubung\w*|oefening\w*|werkcolleges?|series?|feuilles?|practicals?|practical sessions?|labs?|"
    r"laboratori\w*|"
    r"(?:group |final |course )?projects?(?= description| topics?| guidelines?| brief|$))\b"
)
_SOLUTIONS = re.compile(
    r"\b(solutions?|solved|sol|corriges?|corrigees?|correction|soluzion[ei]|svolt[oi]|risolt[oi]|"
    r"soluciones?|resuelt[oa]s?|loesung\w*|losung\w*|geloste?|antwoorden|uitwerking\w*|answers?)\b"
)
_EXAM = re.compile(
    r"\b(past (?:paper|exam)s?|exams?|examens?|esam[ei]|examenes|annales|partiels?|midterms?|finals?|"
    r"mock|quizz?(?:es)?|pruefung\w*|prufung\w*|klausur\w*|tentamens?)\b"
)
# What is read beside the course: a week's topic only where the week has nothing else. A book is of no week.
_BESIDE = re.compile(
    r"\b(references?|bibliogra\w*|further reading|articles?|articoli|articulos|papers?|pour aller plus loin|"
    r"approfondiment[oi]|(?:revision|mind) ?maps?|mindmaps?|cheat ?sheets?|formula (?:sheets?|booklets?)|"
    r"formulaires?|formulari[oi])\b"
)
_BOOK = re.compile(
    r"\b(textbooks?|books?|ouvrages?|livres?|manuels?|libr[oi]s?|manuale|bucher|lehrbuch|boeken)\b"
)
_ISBN = re.compile(r"\bisbn\b", re.IGNORECASE)
# What is about the course and not of it. The words that a topic could bear too ("Programme linéaire", "Rules
# of inference") say so only when the name says nothing else.
_OF_COURSE = re.compile(
    r"\b(syllab\w*|sillab\w*|plan de cours|course (?:guide|information|outline|description)|guia docente|"
    r"guide (?:du cours|de l'etudiant)|scheda (?:del corso|insegnamento)|reading list|modulbeschreibung|"
    r"announcements?|annonces?|avvisi|anuncios)\b"
)
_MAY_BE_COURSE = re.compile(
    r"\b(program(?:me|ma|a|m)?|outline|calend\w*|schedule|planning|orario|horario|regolamento|rules|"
    r"organi[sz]ation|info(?:rmation)?s?)\b"
)


# How a sheet of exercises and a test call themselves on their first lines, whatever their file is called.
_SHEET = re.compile(
    r"^(?:tutorial|td|tp|(?:exercise|problem|work) ?(?:sheet|set)|homework|assignment|"
    r"travaux (?:diriges|pratiques)|"
    r"feuille(?: d.exercices)?|serie(?: d.exercices)?|foglio(?: di esercizi)?|esercitazione|hoja|"
    r"(?:ubungs)?blatt|ubung|werkcollege|practical session|lab)\W*(?:n\W{0,2}|no\W*)?\d"
)
_TEST = re.compile(
    r"\b(?:(?:mock|final|past|midterm|partial|written|sample|practice) exam(?:ination)?|midterm|quiz|partiel|"
    r"(?:revision|practice|sample) test|examen (?:final|partiel|blanc)|prova scritta|parziale|parcial|"
    r"klausur|tentamen)\b"
)


def kind_of(name: str, section: str = "", text: str = "") -> str:
    """What a file is for: "reading" (slides, notes, a chapter), "exercises", "solutions", "exam" practice,
    "beside" (an article), a "book", or "course" (its syllabus, its calendar). From its name; else from the
    section it stands in ("Tutorials", "Books") or its first lines ("Tutorial 1: ..."), unless its name says
    it is a lecture; a book from its ISBN."""
    words = folded(spaced(name))
    if _SOLUTIONS.search(words):
        return "solutions"
    if _OF_COURSE.search(words) or (
        _MAY_BE_COURSE.search(words) and not subject(_MAY_BE_COURSE.sub(" ", name))
    ):
        return "course"
    for kind, pattern in (("exam", _EXAM), ("exercises", _EXERCISES), ("book", _BOOK), ("beside", _BESIDE)):
        if pattern.search(words):
            return kind
    if coursepages.series_of(name) in ("practice", "homework", "lab"):
        return "exercises"
    if _ISBN.search(text[:6000]):
        return "book"
    if coursepages.series_of(name) == "lecture":
        return "reading"
    within = folded(spaced(section))
    for kind, pattern in (("exercises", _EXERCISES), ("book", _BOOK), ("beside", _BESIDE)):
        if pattern.search(within):
            return kind
    for line in (folded(line) for line in _opening(text)[:3] if len(line.split()) <= 12):
        if _SHEET.match(line):
            return "exercises"
        if _TEST.search(line) and syllabus.marked(line) is None:
            return "exam"
    return "reading"


# --------------------------------------------------------------------------- #
# What a file is about
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Read:
    """One file read: what it is called, the week it is on (a Monday, or "" for the whole
    course, or "exams"), its kind, its text and the section of the course it stands in; its own name, when
    its activity on Moodle holds several, and the day it was put there."""

    title: str
    week: str
    text: str
    kind: str
    section: str = ""
    file: str = ""
    uploaded: date | None = None


# The small words that only join a name's others, in its languages: they say nothing of its subject.
_JOINING = frozenset(
    word
    for words in (
        "the and for with from les des une aux sur pour avec dans par dei degli delle della dello del nel",
        "nella sul sulla sulle sui sugli alla alle agli con per tra fra una uno gli los las para por sobre",
        "der die das den dem und von zum zur mit het een van voor met",
    )
    for word in words.split()
)
# Those that a title broken over two lines may end on: what follows goes on with it.
_AND = frozenset(("and", "or", "of", "et", "ou", "de", "du", "e", "o", "di", "y", "und", "oder", "von", "en"))
_GOES_ON = (
    _JOINING
    | _AND
    | frozenset(("in", "to", "an", "a", "on", "la", "le", "l", "d", "al", "da", "il", "lo", "&"))
)
_WORD = re.compile(r"\d+(?:\.\d+)*|[^\W\d_]+(?:['’][^\W\d_]+)*")
_ENDING = re.compile(r"\.(?:pdf|pptx?|docx?|od[tp]|md|txt)$", re.IGNORECASE)
_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
_HEADING = re.compile(r"^#{1,3}\s+(.{3,90})$", re.M)
_ACADEMIC = re.compile(
    r"\b(universit\w*|hochschule|school|ecole|scuola|escuela|institut\w*|college|department|departement|"
    r"dipartimento|departamento|faculty|faculte|facolta|facultad|fakultat|laborator\w*|licence|bachelor|"
    r"master|cnrs|inria)\b"
)
_YEARS = re.compile(
    r"^\W*(?:a\.?\s*[ay]\.?\s*|annee\s+|anno\s+(?:accademico\s+)?)?(?:19|20)\d\d\s*[-–/]\s*(?:20)?\d\d\W*$"
)
_PLAN = re.compile(
    r"^(?:outline|plan|agenda|contents?|table of contents|today|sommaire|table des matieres|"
    r"plan de la seance|indice|sommario|contenuti|scaletta|contenidos?|inhalt(?:sverzeichnis)?|"
    r"gliederung|overzicht|inhoud|"
    r"roadmap|overview)\W*$"
)
# Titles on their own though plain words of a name: a first or a last lecture is called so.
_BARE = re.compile(
    r"^(?:introduction|introduzione|introduccion|einfuhrung|inleiding|general introduction|overview|"
    r"conclusions?|revisions?|review|ripasso|repaso|wiederholung)$"
)
OPENING = 16  # lines of a file its title is looked for in
TITLE_MOST = 100  # characters of a title: a longer line is a sentence
SHARED_LEAST = (
    3  # numbers or files a line opens before it is the course's: its name, its teacher's, its school's
)


def clip(text: str, most: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def subject(name: str) -> str:
    """D316: what a name is about, once what numbers it is set aside: "Linear maps" of "Week 2 - Linear maps",
    "Convexité" of "CM 3 : Convexité"; "" when nothing else is left ("Lecture 2", "Slides séance 4")."""
    name = _ENDING.sub("", spaced(name))

    def says(word: str) -> bool:
        last = re.split(r"['’]", word)[-1]
        return len(last) > 2 and folded(last) not in _JOINING and not plain_word(last)

    cut = 0
    for found in _WORD.finditer(name):
        word = found.group()
        if word[0].isdigit() or (not says(word) and re.match(r"\s*[-–—:;·|,.)]", name[found.end() :])):
            cut = found.end()  # "Week 2", "Slides:": what numbers it, or says only what it is
        elif says(word):
            break
    rest = name[cut:].strip(" -–—:;,.·|()")
    return rest if any(says(w) for w in _WORD.findall(rest)) else ""


_PARTED = re.compile(r"\s*[·:|]\s+|\s+[-–—]\s+|(?<=\d)[.)]\s+")


def unnumbered(title: str) -> str:
    """AUDIT 336: a topic without what numbers it: "Diagonalisation" of "Lecture 7 · Diagonalisation". One
    that opens with something it says ("Theorem 3: ...", "1914-1918: ...", "2-categories"), or that is its
    number and nothing else, is as it was."""
    title = title.strip()
    if parted := _PARTED.search(title):
        before, rest = title[: parted.start()], title[parted.end() :]
        counts = "·" in parted.group() or re.search(r"\d", before)  # the app's own form, or a number
        if counts and not re.search(r"\d{4}", before) and not subject(before) and subject(rest):
            return unnumbered(rest)
    return title


def headings(text: str, most: int = 3) -> list[str]:
    """The first headings of a file's text, as `notefiles` marks them (slide titles,
    a document's headings), each once."""
    seen: list[str] = []
    for found in _HEADING.finditer(text):
        title = " ".join(found.group(1).split()).strip(" :.-–—")
        if title and folded(title) not in {folded(s) for s in seen}:
            seen.append(title)
        if len(seen) >= most:
            break
    return seen


def _opening(text: str) -> list[str]:
    """The lines a file opens with, each on its own, a heading's marks off."""
    lines = (
        " ".join(raw.split()).lstrip("#").strip() for raw in text[:4000].translate(_LIGATURES).splitlines()
    )
    return [line for line in lines if line][:OPENING]


def _stems(text: str) -> frozenset[str]:
    """A text's words by how they begin, for telling a course's name in a neighbouring language."""
    return frozenset(folded(w)[:5] for w in _WORD.findall(text) if len(w) > 2 or w.isdigit())


def _without(line: str, course: str) -> str:
    """The line without the course's name where it opens or closes it: "Algebra 3: Lecture 05: Permutations",
    "Lecture 02 of Deep Learning 1" ("" when the line is the course's name)."""
    name = [folded(w) for w in _WORD.findall(course)]
    words = [(folded(m.group()), m.start(), m.end()) for m in _WORD.finditer(line)]
    if not name or not words:
        return line
    said = _stems(line)
    if said and said <= _stems(course):
        return ""
    if [w for w, _s, _e in words[: len(name)]] == name and len(words) > len(name):
        return line[words[len(name) - 1][2] :].strip(" :;,.·|–—-")
    if [w for w, _s, _e in words[-len(name) :]] == name:
        return re.sub(r"\W*\b(?:of|de|du|del|di|des|von|van)?\W*$", "", line[: words[-len(name)][1]])
    squeezed = "".join(name)  # "Lecture 04 ofDeep Learning 1": the space a PDF loses
    tail = "".join(w for w, _s, _e in words)
    if tail.endswith(squeezed) and re.match(r"^[a-z]*\d+(?:of|de|du|di)?$", tail[: -len(squeezed)]):
        return ""
    return line


def _day_of(line: str) -> list[str]:
    """The day a line is, and nothing else: "Friday, 25 September 2026", "09/10/2026" (which can be two
    days). Not one with an hour, which is when the file was made."""
    if len(line) > 40 or not re.search(r"\d", line):
        return []
    left = re.sub(r"\d+(?:st|nd|rd|th|er)?\b", " ", folded(line))
    words = [w for w in re.findall(r"[a-z]+", left) if w not in _DATE_WORDS]
    if words or re.search(r"\d[:h]\d\d|\b[ap]m\b", folded(line)):
        return []
    found = [syllabus.day_in(line)]
    numeric = re.search(r"\b(\d{1,2})([./-])(\d{1,2})\2(\d{4})\b", line)
    if numeric is not None and int(numeric[1]) <= 12:
        found.append(f"{numeric[4]}-{int(numeric[1]):02d}-{int(numeric[3]):02d}")  # the month first
    return [day for day in dict.fromkeys(found) if day]


_DATE_WORDS = syllabus.CALENDAR_WORDS | frozenset(
    word
    for words in (
        "jan feb mar apr may jun jul aug sep sept oct nov dec janv fevr avr juil",
        "gen mag giu lug ago set ott dic",
        "ene abr mrt mei okt dez mon tue tues wed thu thur thurs fri sat sun lun mer jeu ven sam dim gio",
        "the of de di del le den am il",
    )
    for word in words.split()
)


def _aside(line: str) -> bool:
    """A line of a title page that is not its title: a day, a year, a school, an address, a number."""
    words = folded(line)
    return (
        not re.search(r"[^\W\d_]{3}", line)
        or bool(_day_of(line))
        or _YEARS.match(words) is not None
        or _ACADEMIC.search(words) is not None
        or _EMAIL.search(line) is not None
        or "http" in words
        or "www." in words
        or (
            len(line.split()) <= 5
            and _in_capitals(line.split())
            and any(w.isupper() and len(w) > 3 for w in line.split())
        )
    )


def _sentence(line: str) -> bool:
    return (
        len(line) > TITLE_MOST
        or len(line.split()) > 14
        or re.search(r"[.!?;]\s+\S", line) is not None
        or line.endswith((".", ";"))
        or not (line[0].isupper() or line[0].isdigit())
        or re.search(r"[=≡≤≥<>∈→∑∫⟨{]", line) is not None
        or sum(c.isalpha() or c.isspace() for c in line) < 0.7 * len(line)
    )


def _own_name(r: Read) -> str:
    """The name that is a file's own: its file's where its activity on Moodle holds several, "Handouts ·
    lec05.pdf"."""
    return r.file if r.file and r.title.endswith(f" · {r.file}") else r.title


def _key(title: str) -> str:
    """A name without its numbers and the plain words around it: what the names of one series share."""
    words = [w for w in _WORD.findall(folded(spaced(_ENDING.sub("", title)))) if not w[0].isdigit()]
    return " ".join(w for w in words if not re.fullmatch(r"s|students?|solutions?|annotated|annote|v|bis", w))


def _numbering(read: Sequence[Read]) -> set[str]:
    """The names that only number a series though they say something: "Econ_AI_01" to "Econ_AI_06", "Toolbox
    S1" to "Toolbox S5", a "Practical session" in every section."""
    by_key: dict[str, set[object]] = defaultdict(set)
    for r in read:
        numbers = re.findall(r"\d+", spaced(_own_name(r)))
        by_key[_key(_own_name(r))].add(numbers[-1].lstrip("0") if numbers else (r.section, r.week))
    return {key for key, found in by_key.items() if key and len(found) >= SHARED_LEAST}


class _Course:
    """What the files of a course share: the lines that open several of them, and the words they put side by
    side, for telling a title broken over two lines from a title and what stands under it."""

    def __init__(self, read: Sequence[Read], course: str) -> None:
        self.course = course
        self.numbering = _numbering(read)
        opened: dict[str, set[object]] = defaultdict(set)
        for r in read:
            numbers = re.findall(r"\d+", spaced(_own_name(r)))
            of = numbers[-1].lstrip("0") if numbers else r.title
            for line in _opening(r.text) if r.kind not in ("beside", "book") else ():
                if not _BARE.match(folded(line)):
                    opened[folded(line)].add(of)
        self.shared = {line for line, found in opened.items() if len(found) >= SHARED_LEAST}
        begun: Counter[tuple[str, ...]] = Counter()
        for title in {folded(_own_name(r).replace("_", " ")) for r in read}:
            words = _WORD.findall(title)
            begun.update(tuple(words[:n]) for n in range(1, len(words)))
        self.prefixes = {
            words
            for words, n in begun.items()
            if n >= SHARED_LEAST
            and not any(w[0].isdigit() or w in _JOINING or coursepages.series_word(w) for w in words)
        }
        self.said = "\n".join(folded(r.text.translate(_LIGATURES)) for r in read)

    def aside(self, line: str) -> bool:
        return folded(line) in self.shared or not _without(line, self.course) or _aside(line)

    def goes_on(self, title: str, line: str) -> bool:
        """Whether a line goes on with the title above it: it ends on a joining word, or the two words the
        break parts stand side by side elsewhere in the course ("Gradient" / "Descent")."""
        if folded(line) in self.shared or _aside(line) or _PLAN.match(folded(line)):
            return False
        if _stems(line) == _stems(self.course) or len(title) + len(line) > TITLE_MOST:
            return False
        last, first = title.split()[-1], line.split()[0]
        if first[0].islower() and re.search(r"[^\W\d_]{3}", first):
            return not _sentence(line[0].upper() + line[1:])
        if _sentence(line):
            return False
        if folded(last) in _GOES_ON or title.endswith((",", "&", "-")):
            return True
        pair = [re.escape(folded(w).strip(",.:;?!()")) for w in (last, first)]
        return all(pair) and re.search(rf"(?<!\w){pair[0]}[^\S\n]+{pair[1]}(?!\w)", self.said) is not None

    def whole(self, title: str, lines: Sequence[str]) -> str:
        for line in lines[:3]:
            if not self.goes_on(title, line):
                break
            title = f"{title} {line}"
        return title

    def about(self, r: Read) -> str:
        """What a file is about when its name does not say: the title its first lines give after its number
        ("Lecture 05: Permutations"); else its section's subject; else the title its first page opens with."""
        lines = _opening(r.text)
        for n, line in enumerate(lines):
            marked = syllabus.marked(_without(line, self.course))
            if marked is None or not (marked.lecture or marked.week) or not marked.title:
                continue
            title = self.whole(marked.title, lines[n + 1 :])
            if (found := self.kept(subject(title))) and not _sentence(title):
                return found
        if found := self.kept(subject(self.own(r.section))):
            return found
        for n, line in enumerate(_title_page(lines)):
            if self.aside(line) or (n + 1 < len(lines) and _school(lines[n + 1])):
                continue
            if _sentence(line):
                break
            title = self.whole(_without(line, self.course), lines[n + 1 :])
            if _BARE.match(folded(title)):
                return title
            if found := self.kept(subject(title)):
                return found
        for heading in headings(r.text):
            if (found := self.kept(subject(heading))) and folded(heading) not in self.shared:
                return found
        return self.kept(subject(self.own(r.file))) if r.file and _key(r.file) not in self.numbering else ""

    def own(self, name: str) -> str:
        return _without(_ENDING.sub("", spaced(name)), self.course)

    def bare(self, title: str) -> str:
        """A name without the words that open several of the course's: "AI as a GPT" of
        "Econ_AI-AI_as_a_GPT". One that is then only a number, or that counts ("Lecture 3 ..."), stays as it
        is."""
        words = [(folded(m.group()), m.end()) for m in _WORD.finditer(title.replace("_", " "))]
        longest = True
        for n in range(len(words) - 1, 0, -1):
            if tuple(w for w, _e in words[:n]) not in self.prefixes:
                continue
            rest = title[words[n - 1][1] :]
            apart = longest and re.match(r"[ _]*[-–—:;·|]", rest) is not None
            longest = False
            rest = rest.strip(" _-–—:;,.·|")
            plain = all(plain_word(w) for w, _e in words[:n]) and len(_words(rest)) >= 2
            if (apart or plain) and rest[:1].isalpha() and words[n][0] not in _AND and subject(rest):
                return rest[0].upper() + rest[1:]
        return title

    def kept(self, found: str) -> str:
        """The subject, unless it is the course's own name, a day or too long to be one."""
        if not found or len(found) > TITLE_MOST or not _without(found, self.course):
            return ""
        said = [w for w in _WORD.findall(folded(found)) if len(w) > 2 and w not in _DATE_WORDS]
        return found if any(not w[0].isdigit() and w not in _JOINING for w in said) else ""


def _school(line: str) -> bool:
    return _ACADEMIC.search(folded(line)) is not None or _EMAIL.search(line) is not None


def _title_page(lines: Sequence[str]) -> Sequence[str]:
    """The lines of a file's first page, as far as its text tells: up to the first day, page number or plan;
    its first three when none comes soon."""
    for n, line in enumerate(lines[:9]):
        if _day_of(line) or line.isdigit() or _PLAN.match(folded(line)):
            return lines[:n]
    return lines[:3]


# What a name ends with that says which copy of a file it is, not which file.
_COPY = re.compile(
    r"(?:[\s_·-]+(?:for[\s_]+)?(?:students?|etudiants?|studenti|annotated(?: version)?|annote[es]?|annotato|"
    r"handouts?|final(?: version)?|version finale|v\d|corrected|updated|copy|copie|print|"
    r"printable)|\s*\(\d{1,2}\))+$",
    re.IGNORECASE,
)


def label(title: str) -> str:
    """A file's name as a student reads it: "Econ AI 03" of "Econ_AI_03.pdf", "cm 09" of "cm 09-students"."""
    name = _ENDING.sub("", title).replace("_", " ")
    return " ".join(_COPY.sub("", name).split()) or title


_SOLVED = re.compile(
    r"[\s_·:-]*\(?\b(?:with[\s_]+|avec[\s_]+|con[\s_]+)?(?:solutions?|solved|sol|corrig[ée]e?s?|correction|"
    r"soluzion[ei]|svolt[oi]|risolt[oi]|soluciones?|soluci[óo]n|resuelt[oa]s?|l[öo]sung(?:en)?|uitwerkingen)\)?$",
    re.IGNORECASE,
)


def version_of(title: str) -> str:
    """The lecture a file is a version of, to know them for one: "cm 06" of "cm 06-students" and of "cm
    06-solutions", "slides s1" of "Slides S1 - Annotated"; the solutions alone keep their name."""
    name = label(title)
    return folded(label(_SOLVED.sub("", name)) or name)


class Named(NamedTuple):
    """How a file is called as a topic, what it is about, and whether its name does nothing but number it
    ("Slides S3", and not "Toolbox S3")."""

    called: str
    about: str
    numbers: bool = False


def names(read: Sequence[Read], course: str = "") -> list[Named]:
    """How each file is called as a topic, and what it is about: "cm 09 · Normal Subgroups and Factor Groups".
    A name that says it alone is left as the teacher wrote it (D316)."""
    known = _Course(read, course)
    out = []
    for r in read:
        title = known.bare(_own_name(r))
        own = known.kept(subject(known.own(title)))
        if not own or _key(title) not in known.numbering:  # "CM 13 (more on polynomials)": a remark
            title = re.sub(r"\s*\([^)]*\)\s*$", "", title) or title
            own = known.kept(subject(known.own(title)))
        if own and _key(title) not in known.numbering:
            out.append(Named(label(title), own))
            continue
        about = known.about(r)
        head, colon, rest = about.partition(":")  # "Toolbox S1", opening "Session 1 toolbox: estimators"
        if (
            colon
            and rest.strip()
            and set(folded(head).split()) <= set(_WORD.findall(folded(title.replace("_", " "))))
        ):
            about = rest.strip()
        about = about[:1].upper() + about[1:]
        called = label(title)
        if about and folded(about) not in folded(called):
            called = clip(f"{called} · {about}", syllabus.MAX_TITLE)
        out.append(Named(called, about or own or called, not own))
    return out


# --------------------------------------------------------------------------- #
# A file's sections
# --------------------------------------------------------------------------- #

_NUMBERED = re.compile(r"^(\d{1,2})(?:[.)]|\s*[-–])?\s+([^\W\d_][^\n]{2,70})$")
_ITEM = re.compile(r"^\s*(?:[-–•▪◦●■►*]|\d{1,2}[.)]|[a-z][.)])\s*")
_EMPTY = re.compile(
    r"^(?:introduction|introduzione|introduccion|einfuhrung|conclusions?|conclusioni|summary|"
    r"recap\w*|references?|"
    r"bibliogra\w*|questions?|exercises?|exercices?|motivations?|reminders?|rappels?|overview|"
    r"learning objectives|objectives?|note to the students?|appendix|annexes?|further reading|"
    r"(?:practice |more )?problems|"
    r"course (?:intro\w*|overview|organi[sz]ation))\W*$"
)


def points(text: str, most: int) -> list[str]:
    """The sections a file is made of: what its plan lists, on one of its first pages; else its numbered
    headings, in order from the first, each with something under it; else its own headings."""
    lines = [" ".join(raw.split()) for raw in text.translate(_LIGATURES).splitlines() if raw.strip()]
    for n, line in enumerate(lines[:40]):
        if not _PLAN.match(folded(line.lstrip("# "))):
            continue
        listed: list[str] = []
        bulleted = False
        for item in lines[n + 1 : n + 10]:
            words = _ITEM.sub("", item, count=1).strip()
            if item.isdigit() or item.startswith("#") or not _titled(words):
                break
            if bulleted and _ITEM.match(item) is None:
                break
            bulleted = _ITEM.match(item) is not None
            if not _EMPTY.match(folded(words)):
                listed.append(words)
        if len(listed) >= 2:
            return listed[:most]
    numbered: list[tuple[int, str]] = []
    for n, line in enumerate(lines):
        found = _NUMBERED.match(line)
        if found and int(found[1]) == len(numbered) + 1 and _titled(found[2]):
            numbered.append((n, found[2]))
    listed = [t for _n, t in numbered if not _EMPTY.match(folded(t))]
    apart = sum(b - a > 1 for (a, _t), (b, _u) in pairwise(numbered))
    if len(listed) >= 2 and 2 * apart >= len(numbered) - 1:
        return listed[:most]
    return [h for h in headings(text, most + 2) if not _EMPTY.match(folded(h))][:most]


def clauses(lines: Sequence[str], most: int) -> list[str]:
    """What the calendar's lines of a class list, for one whose notes are handwritten and say nothing:
    "Groups, examples of groups, basic properties" is three points."""
    parts = [p for line in lines for p in re.split(r"\s*[;:]\s+|\.\s*(?=[A-ZÀ-Ý])|,\s+", line)]
    found = [p[0].upper() + p[1:] for p in (p.strip(" .,;:") for p in parts) if re.search(r"[^\W\d_]{4}", p)]
    found = [
        p
        for p in dict.fromkeys(found)
        if len(p) <= 90
        and not p.endswith("…")
        and folded(p.split()[0]) not in _AND
        and not _EMPTY.match(folded(p))
        and re.search(r"\d+ ?min\b", p) is None
    ]
    return found[:most] if len(found) >= 2 else []


def _titled(words: str) -> bool:
    """Whether some words read as a section's title: short, begun as one, no sentence and no formula."""
    return (
        3 <= len(words) <= 70
        and words[0].isupper()
        and len(words.split()) <= 9
        and not words.endswith((".", ",", ";", ":"))
        and re.search(r"[=≡≤≥<>∈→∑∫⟨{]", words) is None
        and re.search(r"[^\W\d_]{4}", words) is not None
    )


# --------------------------------------------------------------------------- #
# When a file was taught
# --------------------------------------------------------------------------- #

# What places a file, the surest first: the day its first page says, when the course met that day; the
# course's own calendar; a day of a week the course met in; the day it was put on Moodle.
_SAID, _CALENDAR, _NEAR, _PUT = 8.0, 6.0, 2.0, 1.0
_EVE = timedelta(days=2)  # slides dated at the weekend are the week after's, as an upload is (D213)
ROWS_LEAST = 0.6  # a calendar is the course's when so many of its days are days the course meets
ALIKE_LEAST = 0.5  # share of a file's words that a calendar's line says, for the file to be that line's


class Line(NamedTuple):
    """A line of the course's own calendar: its day, what is taught, what is read for it."""

    day: date
    topic: str
    reading: str = ""


@dataclass(frozen=True)
class Placed:
    """What is known of a file's place: its number in a series ("CM 9"), whether the student or its name
    already fixed its week, whether the day it was put on Moodle tells it, and whether it is one of several
    files of a folder."""

    series: str = ""
    number: int | None = None
    fixed: bool = False
    put: bool = False
    inside: bool = False


def calendar(
    read: Sequence[Read], met: Collection[date], course: str = "", names: Sequence[str] = ()
) -> list[Line]:
    """The course's own calendar, where one of its files is one: the day and the topic of each line, the
    latest put on Moodle when it was put there again. Only one whose days are the days the course meets; of a
    programme of several courses (`names`, the student's), this one's part."""
    best: list[Line] = []
    when = date.min
    for r in read:
        if r.kind != "course" or not r.text:
            continue
        parts = syllabus.courses(r.text, [*names, course])
        ours = [c for c in parts if _stems(c.name) == _stems(course)] if course else []
        others = {_stems(n) for n in names} - {_stems(course)}
        if not ours and (len(parts) > 1 or _stems(parts[0].name) in others):
            continue  # a programme that says nothing of this course, or another course's page
        rows = []
        for topic in syllabus.read(ours[0].text if ours else r.text):
            if topic.day and topic.kind != "assessment":
                day = _with_year(topic.day, met)
                if day is not None:
                    rows.append(Line(day, topic.title, topic.material or ""))
        days = {line.day for line in rows}
        if len(days) < 3 or sum(day in met for day in days) < ROWS_LEAST * len(days):
            continue
        if (r.uploaded or date.min) >= when:
            best, when = rows, r.uploaded or date.min
    return best


def _with_year(day: str, met: Collection[date]) -> date | None:
    """A day as `syllabus` keeps it, "2026-09-25" or "09-25", in the year the course meets."""
    try:
        if len(day) == 10:
            return date.fromisoformat(day)
        near = [date(year, int(day[:2]), int(day[3:])) for year in {d.year for d in met}]
    except ValueError:
        return None
    return min(near, key=lambda d: min(abs(d - m) for m in met)) if near and met else None


def _words(text: str) -> frozenset[str]:
    """The words that tell a subject, by how they begin: "Subgroups" and "subgroup" are one."""
    return frozenset(
        folded(w)[:6].rstrip("s")
        for w in _WORD.findall(text)
        if len(w) > 2 and not w[0].isdigit() and folded(w) not in _JOINING and not plain_word(w)
    )


def _line_of(about: str, rows: Sequence[Line]) -> date | None:
    """The day of the calendar's line a file is: the one that says the most of its words, a word of one line
    worth more than one of every line, and says least besides ("Groups" is "Groups" and not "Cyclic groups").
    None when none says half of them, or two say as much."""
    words = _words(about)
    if not words:
        return None
    lines = [(line.day, _words(f"{line.topic} {line.reading}")) for line in rows]
    seen: Counter[str] = Counter(w for _d, said in lines for w in said)
    by_day: dict[date, set[str]] = defaultdict(set)
    for day, said in lines:
        by_day[day] |= said
    ranked = sorted(
        (
            (sum(1 / seen[w] for w in words & said), len(words & said) / len(said), day)
            for day, said in by_day.items()
            if len(words & said) >= ALIKE_LEAST * len(words)
        ),
        key=lambda found: (-found[0], -found[1], found[2]),
    )
    if not ranked:
        return None
    if len(ranked) > 1:
        (worth, close, _d), (second, near, _e) = ranked[:2]
        if second > 0.8 * worth and near > 0.8 * close:
            return None
    return ranked[0][2]


def settle(
    read: Sequence[Read],
    abouts: Sequence[str],
    places: Sequence[Placed],
    mondays: Sequence[date],
    met: Collection[date],
    rows: Sequence[Line] = (),
    paced: Mapping[str, Sequence[int]] | None = None,
) -> list[str]:
    """The week of each file: what is said of it, in the order above; and, in a series, its number: numbers
    go on in order, those put on Moodle together are spread between the ones known, and a tutorial's week
    tells the lecture's of the same number. Files of a folder, which has one place for all, go by the
    classes of their number (`paced`, the week of each, from 1) when nothing else says. What nothing says is
    left where it was."""
    if not mondays:
        return [r.week for r in read]
    index = {m.isoformat(): n for n, m in enumerate(mondays)}

    days = _first_days(read, places, met)
    known = [
        _known(r, about, place, index, mondays, met, rows, said)
        for r, about, place, said in zip(read, abouts, places, days, strict=True)
    ]
    late = _late(read, places, known, mondays)
    known = [
        (max(0, found[0] - late), found[1]) if found is not None and found[1] == _PUT else found
        for found in known
    ]
    out = [r.week for r in read]
    numbered: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for i, (r, place) in enumerate(zip(read, places, strict=True)):
        if r.kind == "book" and not place.fixed:
            out[i] = "course"
        elif place.number is not None and place.series and r.week != "exams" and not place.fixed:
            numbered[place.series][place.number].append(i)
        elif (found := known[i]) is not None and not place.fixed:
            out[i] = mondays[found[0]].isoformat()
    sure: dict[str, dict[int, tuple[int, float]]] = {}
    for series, files in numbered.items():
        sure[series] = _anchors(files, known, read)
    for series, files in numbered.items():
        anchors = dict(sure[series])
        for other, theirs in sure.items():
            if other != series and _keep_step(anchors, theirs):
                for number, (week, weight) in theirs.items():
                    if number not in anchors or anchors[number][1] < weight:
                        anchors[number] = (week, weight)
        put = {n: _put(read, files[n], mondays) for n in files}
        weeks = _in_step(sorted(files), anchors, len(mondays), put)
        if (
            not weeks
            and paced
            and paced.get(series)
            and any(places[i].inside for n in files for i in files[n])
        ):
            weeks = {n: paced[series][n - 1] - 1 for n in files if n <= len(paced[series])}
        for number, week in weeks.items():
            for i in files[number]:
                out[i] = mondays[week].isoformat()
    return out


def _from(day: date, mondays: Sequence[date]) -> int:
    """The teaching week a day is for: its own; in a week without classes the next one, after the last the
    last."""
    monday = day - timedelta(days=day.weekday())
    return next((n for n, m in enumerate(mondays) if m >= monday), len(mondays) - 1)


def _late(
    read: Sequence[Read],
    places: Sequence[Placed],
    known: Sequence[tuple[int, float] | None],
    mondays: Sequence[date],
) -> int:
    """How many weeks after its class a teacher puts a file on Moodle, by the files that say their day: the
    one in the middle, of three days at least; 0 when they say nothing. Solutions come later by design, and
    of several files put there together only the last one's class counts."""
    least: dict[date, int] = {}
    for r, place, week in zip(read, places, known, strict=True):
        if place.put and r.uploaded is not None and r.kind != "solutions" and week and week[1] >= _NEAR:
            weeks = _from(r.uploaded, mondays) - week[0]
            least[r.uploaded] = min(weeks, least.get(r.uploaded, weeks))
    found = sorted(least.values())
    return max(0, found[len(found) // 2]) if len(found) >= 3 else 0


def _put(read: Sequence[Read], files: Sequence[int], mondays: Sequence[date]) -> int | None:
    """The week the first of some files was put on Moodle for, None when Moodle does not say."""
    days = [day for i in files if (day := read[i].uploaded) is not None]
    return _from(min(days), mondays) if days else None


def _first_days(read: Sequence[Read], places: Sequence[Placed], met: Collection[date]) -> list[list[date]]:
    """The day each file's first lines say, as the two it can be when it is written in figures. A day that
    three files of different numbers say is the day they were printed, not a class's."""
    out: list[list[date]] = []
    said_by: dict[date, set[object]] = defaultdict(set)
    for r, place in zip(read, places, strict=True):
        written = next((found for line in _opening(r.text)[:10] if (found := _day_of(line))), [])
        days = [day for text in written if (day := _with_year(text, met)) is not None]
        out.append(days)
        for day in days:
            said_by[day].add(place.number if place.number is not None else subject(r.title) or r.title)
    printed = {day for day, by in said_by.items() if len(by) >= SHARED_LEAST}
    return [[day for day in days if day not in printed] for days in out]


def _known(
    r: Read,
    about: str,
    place: Placed,
    index: Mapping[str, int],
    mondays: Sequence[date],
    met: Collection[date],
    rows: Sequence[Line],
    days: Sequence[date],
) -> tuple[int, float] | None:
    """The week a file says it is of, and how much that is worth."""
    if r.week == "exams" or r.kind == "course" or place.fixed:
        return (index[r.week], _SAID) if place.fixed and r.week in index else None

    def week_of(day: date) -> int | None:
        return index.get((day - timedelta(days=day.weekday())).isoformat())

    for day in days:
        if day in met and (week := week_of(day)) is not None:
            return week, _SAID
    if (
        r.kind != "beside"
        and (taught := _line_of(about, rows)) is not None
        and (week := week_of(taught)) is not None
    ):
        return week, _CALENDAR
    for day in days:  # a day the course did not meet: the eve of its class, more often than not
        if mondays[0] - timedelta(days=7) <= day < mondays[-1] + timedelta(days=7):
            return _from(day + _EVE, mondays), _NEAR
    return (_from(r.uploaded, mondays), _PUT) if place.put and r.uploaded is not None else None


def _anchors(
    files: Mapping[int, Sequence[int]], known: Sequence[tuple[int, float] | None], read: Sequence[Read]
) -> dict[int, tuple[int, float]]:
    """The numbers of a series whose week is known, the solutions' only where nothing else has the number.
    Of the numbers put on Moodle on one day, the highest alone: the others were given before."""
    together: dict[date, set[int]] = defaultdict(set)
    for number, held in files.items():
        for i in held:
            if (found := known[i]) is not None and found[1] == _PUT and (day := read[i].uploaded) is not None:
                together[day].add(number)
    out: dict[int, tuple[int, float]] = {}
    for number, held in files.items():
        own = [i for i in held if read[i].kind != "solutions"] or list(held)
        best = None
        for i in own:
            found, at = known[i], read[i].uploaded
            if found is None or (
                found[1] == _PUT and at is not None and number < max(together.get(at) or {0})
            ):
                continue
            if best is None or (-found[1], found[0]) < (-best[1], best[0]):
                best = found
        if best is not None:
            out[number] = best
    return _rising(out)


def _rising(anchors: Mapping[int, tuple[int, float]]) -> dict[int, tuple[int, float]]:
    """The anchors worth the most together whose weeks never go back as the numbers go on; at equal worth,
    those of earlier weeks: a file is put on Moodle late more often than early."""
    numbers = sorted(anchors)
    best: list[tuple[float, int, tuple[int, ...]]] = []
    for k, number in enumerate(numbers):
        week, weight = anchors[number]
        options = [(0.0, 0, ())] + [b for j, b in enumerate(best) if anchors[numbers[j]][0] <= week]
        worth, late, chain = max(options, key=lambda b: (b[0], -b[1]))
        best.append((worth + weight, late + week, (*chain, numbers[k])))
    if not best:
        return {}
    chosen = max(best, key=lambda b: (b[0], -b[1]))[2]
    return {n: anchors[n] for n in chosen}


def _keep_step(ours: Mapping[int, tuple[int, float]], theirs: Mapping[int, tuple[int, float]]) -> bool:
    """Whether two series go by the same numbers ("CM 5" and "TD 5" in one week): seven in ten of the
    numbers both have are at most a week apart."""
    both = ours.keys() & theirs.keys()
    return len(both) >= 2 and sum(abs(ours[n][0] - theirs[n][0]) <= 1 for n in both) >= 0.7 * len(both)


def _in_step(
    numbers: Sequence[int],
    anchors: Mapping[int, tuple[int, float]],
    weeks: int,
    latest: Mapping[int, int | None],
) -> dict[int, int]:
    """The week of each number of a series: its own where it is known; between two known, spread evenly;
    after the last, at the pace of those before it, never later than where the file was."""
    anchors = _rising(anchors)
    if len(anchors) < 2:
        return {n: week for n, (week, _w) in anchors.items()}
    known = sorted(anchors)
    first, last = known[0], known[-1]
    pace = (anchors[last][0] - anchors[first][0]) / (last - first)
    out: dict[int, int] = {}
    for n in numbers:
        if n in anchors:
            out[n] = anchors[n][0]
        elif n < first:
            out[n] = max(0, round(anchors[first][0] - pace * (first - n)))
        elif n > last:
            most = latest.get(n)
            week = int(anchors[last][0] + pace * (n - last) + 0.5)
            out[n] = min(weeks - 1, week if most is None else min(week, max(most, anchors[last][0])))
        else:
            low = max(k for k in known if k < n)
            high = min(k for k in known if k > n)
            share = (n - low) / (high - low)
            out[n] = int(anchors[low][0] + share * (anchors[high][0] - anchors[low][0]) + 0.5)
    return out


def moved(read: Sequence[Read], weeks: Sequence[str]) -> list[Read]:
    return [replace(r, week=week) for r, week in zip(read, weeks, strict=True)]
