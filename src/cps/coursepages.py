"""
A course's materials, read from where its teacher keeps them (DECISIONS.md D174).

The owner, about their university's Moodle: "not all courses are managed the same way
by teachers, so it will need to be handled situation by situation". One semester's six
courses showed six ways:

* sections by kind, their files numbered: "L3. Compactness" under Lectures,
  "3. Compactness SOLVED" under Tutorials, the mock exam under Exams;
* a section per session, its slides and a folder of references in each;
* subsections, one of them dated: "Session 1 (18 Nov.)";
* one link to the teacher's own site, whose programme is a table of dated classes,
  each with its exercises and solutions;
* a reading list in a shared document, week by week ("Week four … Oct 8th");
* nothing at all.

So two readers give one result:

* `moodle` reads a course page saved from Moodle 4 (Ctrl+S in the browser): its
  sections and subsections in order, each activity's kind, name and address;
* `page` reads any other page, a teacher's site or a shared document: its headings,
  table rows, paragraphs and items, each link under the week, lecture or day the text
  gave last.

What places an item is read the way `syllabus` reads a programme: a day ("Session 1
(18 Nov.)"), a week ("Week 3", "Week four"), a lecture ("L3.", "Lecture 3", "Session 3",
"Tutorial 3", "3. …", "Econ_AI_03"), from the item's own name first, then its
subsection's, then its section's. What names none is for the whole course; what names an
exam, a mock or a quiz is exam practice. `syllabus.place` then puts each placed item on a
teaching week of the student's timetable.

Pure functions. The page is read for its items' names and addresses, never rendered nor
kept; the addresses open in the student's own browser, where Moodle asks for its own
sign-in. Rejected: downloading the files with the student's Moodle session (a password
or a key the app would have to hold, D92), and a script run on Moodle's pages (code of
ours inside the university's site).
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from typing import NamedTuple
from urllib.parse import parse_qs, urljoin

from . import syllabus
from .sources import parts_of

MAX_ITEMS = 200  # one course's materials: the largest of the six courses had 79
MAX_CHARACTERS = 4_000_000  # a saved course page: the largest of the six was 363 KB
KINDS = ("file", "folder", "page", "link", "quiz")
SHELVES = ("course", "exams")

# Moodle's activities that hold material, and the kind each is shown as. Forums,
# assignments (their deadlines come with the calendar, D92), feedback, external tools,
# labels and the rest are left out.
_MOODLE_KINDS = {
    "resource": "file",
    "folder": "folder",
    "page": "page",
    "book": "page",
    "lesson": "page",
    "imscp": "page",
    "url": "link",
    "quiz": "quiz",
    "h5pactivity": "quiz",
}
_FILE_ENDINGS = frozenset(
    [
        "pdf",
        "ppt",
        "pptx",
        "pps",
        "ppsx",
        "key",
        "doc",
        "docx",
        "odt",
        "odp",
        "ods",
        "rtf",
        "txt",
        "md",
        "tex",
        "zip",
        "tar",
        "gz",
        "7z",
        "ipynb",
        "py",
        "r",
        "m",
        "c",
        "cpp",
        "java",
        "csv",
        "xls",
        "xlsx",
        "json",
        "mp4",
        "mp3",
    ]
)

# A week or a lecture spelled out ("Week four", "Semaine trois", "Lezione due"): one to
# twenty in English, French, Italian and Spanish, read as their numbers.
_SPELLED = {
    word: n
    for n, words in enumerate(
        (
            "one un une uno",
            "two deux due dos",
            "three trois tre tres",
            "four quatre quattro cuatro",
            "five cinq cinque cinco",
            "six sei seis",
            "seven sept sette siete",
            "eight huit otto ocho",
            "nine neuf nove nueve",
            "ten dix dieci diez",
            "eleven onze undici once",
            "twelve douze dodici doce",
            "thirteen treize tredici trece",
            "fourteen quatorze quattordici catorce",
            "fifteen quinze quindici quince",
            "sixteen seize sedici dieciseis",
            "seventeen dix-sept diciassette diecisiete",
            "eighteen dix-huit diciotto dieciocho",
            "nineteen dix-neuf diciannove diecinueve",
            "twenty vingt venti veinte",
        ),
        start=1,
    )
    for word in words.split()
}
_UNIT_WORDS = (
    r"weeks?|semaines?|settimana|semanas?|wochen?|lectures?|lessons?|class|sessions?|le[cç]ons?|"
    r"cours|s[eé]ances?|lezioni|lezione|clases?|sitzung"
)
_SPELLED_UNIT = re.compile(
    rf"^((?:{_UNIT_WORDS})\.?\s+)("
    + "|".join(sorted(map(re.escape, _SPELLED), key=len, reverse=True))
    + r")\b",
    re.IGNORECASE,
)
# A sheet of exercises numbered as the lectures are: "Tutorials 3 - Modes of convergence",
# "TD 2", "Esercitazione 4", "Problem set 5". Its number is read as a lecture's.
_EXERCISES = re.compile(
    r"^(?:tutorials?|tutorats?|td|tp|travaux diriges|exercises?|exercise sheets?|"
    r"problem sets?|problem sheets?|worksheets?|esercitazion[ei]|esercizi|ejercicios|practicas?|"
    r"ubung(?:en|sblatt)?|uebung(?:en)?|"
    r"werkcollege|labs?)\.?\s*(?:n[o°]\.?\s*)?(\d{1,2})(?!\d)",
)
# "3. Accumulation points", "03 - Lambda calculus": a number that orders a section's items.
_LEADING = re.compile(r"^(\d{1,2})\s*[.)–—-]\s+\S")
# A file's name with its number at the end: "Econ_AI_03", "References_03", "tut-03-sol".
_TRAILING = re.compile(
    r"^[^\s]*?[_-](\d{1,2})(?:[_-](?:sol|solved|solutions?|corr|corrige|correction|soluzioni|soluzione))?"
    r"(?:\.\w{2,4})?$"
)
_EXAM = re.compile(
    r"\b(?:exams?|examens?|esami|esame|midterms?|mid-term|partiels?|parziali?|mocks?|quiz+|quizzes|annales|"
    r"past papers?|klausur(?:en)?|tentamens?|examenes|parcial(?:es)?|esoneri|esonero)\b"
)
# AUDIT 277: a list of the class's marks, or of its students: other people's data, never a course's material.
# "Results" are marks beside a test ("Results of midterm 1"), a theorem's elsewhere ("Main results"), and
# French and Spanish have one word for marks and for notes ("Notes du partiel", "Notes de cours").
_MARKS = r"(?:grades?|marks|voti|valutazioni|calificaciones|cijfers|bewertung(?:en)?|noten)"
_RESULTS = r"(?:results?|resultats?|risultati|esit[io]|resultados|ergebnisse|uitslag(?:en)?)"
_TESTED = (
    r"(?:exams?|examens?|esam[ei]|examenes|midterms?|partiels?|parziali?|parcial(?:es)?|quizz?(?:es)?|"
    r"klausur\w*|tentamens?|prov[ae]|controles?(?= continus?| ?\d|$)|cc ?\d*|tests? ?\d+)"
)
_OF = r"(?:(?:of|the|du|des?|d|del|dell[ao]?|degli|di|der|l|la|le|final|written|oral|first|second)\b[\W\d]*)"
_SAT = r"(?:(?:session|gro?up\w*|gruppo|re(?:take|sit)|rattrapage|appello|final|written|oral|[a-z])\b[\W\d]*)"
_PEOPLE = re.compile(
    rf"^{_MARKS}\b|(?<!question )(?<!quotation )(?<!punctuation )\b{_MARKS}$|^esiti\b"
    rf"|\b{_RESULTS}\b[\W\d]*{_OF}{{0,4}}{_TESTED}(?!\w)|\b{_TESTED}(?!\w)[\W\d]*{_SAT}{{0,2}}{_RESULTS}\b"
    rf"|^(?:notes?|notas)\b[\W\d]*{_OF}{{0,4}}(?:examens?|partiels?|parcial(?:es)?|finales|cc ?\d*|"
    r"controles?(?= continus?| ?\d|$))(?!\w)|^releves? de notes\b"
    r"|^(?:students?|class|etudiants|studenti|alumnos)[ -]lists?$"
    r"|^(?:list[ae]?|elenco) (?:of |de[s ] ?|degli |d.)?(?:etudiants|students|studenti|alumnos|inscrits|"
    r"iscritti)\b"
    r"|^(?:attendance|trombinoscope|emargement|feuilles? (?:de presence|d.emargement)|anwesenheitsliste)\b"
)
# D316: the number a teacher gives a file, wherever it stands in its name: "Slides séance 4", "Corrigé TD
# 3", "2026_CM3_Convexite", "lec07_slides", "HW 5", "Foglio n. 3". Each series is counted on its own by
# `service`: tutorials with the timetable's tutorials, labs with its labs, the rest with its lectures. A
# word that says neither ("séance", "slides") takes the series of its section. Accents are removed first.
_SERIES = {
    "lab": r"tp|labs?|labo|laborator(?:y|io)|practicals?|practicas?|praktik(?:um|a)|practicum",
    "homework": r"homeworks?|hw|problem sets?|psets?|ps",
    "practice": (
        r"tutorials?|tutorats?|tutori(?:um|en)|tut|tds?|pc|exercises?|exercices|exos|"
        r"(?:exercise |problem |work)?sheets?|problem class(?:es)?|recitations?|discussions?|workshops?|"
        r"seminars?|seminaires?|seminari[oe]?s?|esercitazion[ei]|esercizi|fogli[oi]?|sched[ae]|ejercicios|hojas?|"
        r"[a-z]*blatt(?:er)?|ue?bung(?:en)?|aufgaben|werkcolleges?|werkgroep(?:en)?|wc|opgaven|feuilles?|fiches?|"
        r"serie"
    ),
    "lecture": (
        r"lectures?|lect?|lecons?|cours|cm|amphis?|lezion[ei]|lez|clases?|vorlesung(?:en)?|vl|"
        r"hoorcolleges?|hc|colleges?|aulas?"
    ),
    "any": (
        r"seances?|sessions?|sesion(?:es)?|class|sitzung|slides?|diapos?|diapositives?|diapositivas|"
        r"transparents|lucidi|dispens[ae]|(?:vorlesungs)?folien|notes|notas|apuntes|appunti"
    ),
}
_NUMBER = r"\.?\s*(?:n(?:[o°º]|r)?\.?\s*|#\s*)?"
# A length, a mark or a layout, not the number of a class: "cours 2 h", "slides 4 per page".
_MEASURE = r"%|(?:h|heures?|hours?|ore|min|minutes?|pts?|points?|ects|cfu|pages?|per|par|pro|por|x)\b"
_INSIDE = re.compile(
    r"(?<![a-z0-9])(?:"
    + "|".join(f"(?P<{series}>{words})" for series, words in _SERIES.items())
    + rf"){_NUMBER}(?P<n>\d{{1,2}})(?:bis|ter|[a-d])?(?![a-z0-9])"
    rf"(?!\s*[/–-]\s*\d|\s*(?:{_MEASURE}))"  # nor a date nor several at once: "TD 12/10", "sheet 1-4"
)
_WEEK_INSIDE = re.compile(
    rf"(?<![a-z0-9])(?:weeks?|wk|semaines?|settiman[ae]|semanas?|wochen?){_NUMBER}(\d{{1,2}})(?![a-z0-9])"
)
# The number a file dropped on Moodle opens with: "01_Introduction", "02-Convexité", "10-Séries"; not
# "3 laws of motion", "2-SAT" nor "10-fold".
_FILE_LEADING = re.compile(r"^(?:(\d{1,2})_|(0\d)\s*-?\s*|(\d{2})-(?=[A-ZÀ-Ý]))(?=[^\W\d_])")
_OF_SERIES = {k: re.compile(rf"(?<![a-z0-9])(?:{w})(?![a-z0-9])") for k, w in _SERIES.items()}
# A chapter, a unit, a topic: numbered parts of a course, in its order and not on its days. A "part" is one
# only as a name opens: "CM3 partie 2" is the third lecture still.
_PARTS = (
    r"chapters?|chapitres?|chap|ch|cap|capitol[oi]|capitulos?|kapitel|kap|hoofdstuk|units?|unite|unita|"
    r"unidade?|modules?|modul[oe]?|topics?|themes?|temas?|thema|argomento|sequences?|blocs?|blocks?|"
    r"parts?|partie|parte|teil|deel"
)
_PART = re.compile(
    rf"(?:^(?:parts?|partie|parte|teil|deel)|(?<![a-z0-9])(?!parts?|partie|parte|teil|deel)(?:{_PARTS}))"
    rf"{_NUMBER}(?P<n>\d{{1,2}}|[ivx]{{1,5}})(?![a-z0-9])"
)
_PART_WORD = re.compile(_PARTS)
_ROMAN = {"i": 1, "v": 5, "x": 10}
# A part of a page that is about the page, not the course.
_NOISE = re.compile(
    r"^(?:acknowledg|credits|contacts?$|about|thanks|remerciements|ringraziamenti|impressum|legal|privacy|"
    r"mentions legales|colophon)"
)
# A link whose words only say what it is ("exercises", "slides", "solutions"), named
# after the class it belongs to.
_SHORT_WORDS = 3


def folded(text: str) -> str:
    """Lower case, accents removed."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


# AUDIT 290: Moodle's web service gives a name as HTML ("Groups &amp; rings") and in every language its
# teacher wrote it in, where a page shows one of them: `{mlang fr}…{mlang}`, a filter many Moodles add since
# names keep no tags, and Moodle's own `<span lang="fr" class="multilang">`.
_SAID_IN = re.compile(
    r"\{\s*mlang\s+(?P<mlang>[^{}]+?)\s*\}(?P<braced>.*?)(?=\{\s*mlang\b|\Z)"
    r"|<span\b(?=[^>]*\bmultilang\b)(?=[^>]*\blang\s*=\s*[\"']?(?P<span>[\w-]+))[^>]*>(?P<tagged>.*?)</span>",
    re.IGNORECASE | re.DOTALL,
)
_MLANG = re.compile(r"\{\s*mlang\b[^{}]*(?:\}|\Z)", re.IGNORECASE)
_TAG = re.compile(r"</?([a-z][a-z0-9]*)\b[^<>]*>", re.IGNORECASE)


def _languages(said: re.Match[str]) -> set[str]:
    listed = (said["mlang"] or said["span"] or "").casefold().replace("-", "_").split(",")
    return {one.strip().split("_")[0] for one in listed}


def as_shown(name: object, lang: str = "en") -> str:
    """A name from Moodle's web service as its page shows it (AUDIT 290): characters for their HTML codes, no
    tags, and one language of those it is written in: `lang`, the student's, else what is there for any other,
    else English, else the first."""
    text = str(name or "")
    spoken = [one for said in _SAID_IN.finditer(text) for one in sorted(_languages(said))]
    if spoken:
        wanted = next((one for one in (lang, "other", "en") if one in spoken), spoken[0])
        text = _SAID_IN.sub(
            lambda said: (said["braced"] or said["tagged"] or "") if wanted in _languages(said) else "", text
        )
    text = _MLANG.sub("", text)
    text = _TAG.sub(lambda tag: " " if tag[1].lower() in ("br", "p", "div", "li") else "", text)
    return " ".join(html.unescape(text).split())


@dataclass(frozen=True)
class Material:
    """One item of a course's materials: its name, its address, its kind, the section
    it is under, and what places it (a week, a lecture, a day), else its shelf."""

    title: str
    url: str
    kind: str = "link"
    group: str = ""
    week: int | None = None
    lecture: int | None = None
    day: str | None = None
    shelf: str = "course"  # where it stays when nothing places it: the whole course, or "exams"
    # D212: its place in the course's progression (its section's, from 1), when the course's
    # Moodle gives an order and not the weeks; spread over the weeks of lectures by `service`.
    step: int | None = None
    # D213: when the teacher put it on Moodle (seconds since 1970), kept for the items whose
    # names give no day nor week, which `service` may place by it; None otherwise.
    uploaded: int | None = None
    # D316: what `lecture` counts ("lecture", "practice", "homework", "lab"), and the chapter it is of.
    series: str = "lecture"
    part: int | None = None

    @property
    def placed(self) -> bool:
        return self.shelf != "exams" and (self.week is not None or self.lecture is not None or bool(self.day))

    @property
    def ordered(self) -> bool:
        return self.shelf != "exams" and self.step is not None

    def topic(self) -> syllabus.Topic:
        return syllabus.Topic(self.title, self.week, self.lecture, self.day)


@dataclass(frozen=True)
class Reading:
    """What a page gave: where it came from ("moodle" or "page"), the course's name as
    it says it, Moodle's address and the course's number there (from a Moodle page),
    its items in the page's order, and the links left out because the page did not
    say where they lead (relative links in a page saved without its address)."""

    source: str
    name: str
    items: tuple[Material, ...] = ()
    site: str | None = None
    course_id: int | None = None
    unresolved: int = 0
    in_order: bool = False  # D212: placed by the order of its sections, not by weeks it names


# --------------------------------------------------------------------------- #
# A page as a tree
# --------------------------------------------------------------------------- #

_VOID = frozenset(
    [
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    ]
)
_SKIP = frozenset({"script", "style", "noscript", "template", "svg", "math"})


class _Node:
    __slots__ = ("attrs", "children", "parent", "tag")

    def __init__(self, tag: str, attrs: dict[str, str], parent: _Node | None) -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[_Node | str] = []

    def get(self, name: str) -> str:
        return self.attrs.get(name) or ""

    @property
    def classes(self) -> frozenset[str]:
        return frozenset(self.get("class").split())

    def nodes(self) -> Iterator[_Node]:
        for child in self.children:
            if isinstance(child, _Node):
                yield child
                yield from child.nodes()

    def text(self, leave: frozenset[str] = frozenset()) -> str:
        """The words inside, without those of elements whose class is in `leave`."""
        out: list[str] = []

        def walk(node: _Node) -> None:
            for child in node.children:
                if isinstance(child, str):
                    out.append(child)
                elif not (leave and child.classes & leave):
                    if child.tag in ("br", "p", "div", "li", "td", "th"):
                        out.append(" ")
                    walk(child)

        walk(self)
        return " ".join("".join(out).split())


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("#root", {}, None)
        self.at = self.root
        self.skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skipping or tag in _SKIP:
            self.skipping += tag in _SKIP
            return
        node = _Node(tag, {k: v or "" for k, v in attrs}, self.at)
        self.at.children.append(node)
        if tag not in _VOID:
            self.at = node

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self.skipping:
            self.at.children.append(_Node(tag, {k: v or "" for k, v in attrs}, self.at))

    def handle_endtag(self, tag: str) -> None:
        if self.skipping:
            self.skipping -= tag in _SKIP
            return
        node: _Node | None = self.at
        while node is not None and node is not self.root and node.tag != tag:
            node = node.parent
        if node is not None and node is not self.root and node.parent is not None:
            self.at = node.parent

    def handle_data(self, data: str) -> None:
        if not self.skipping and data:
            self.at.children.append(data)


def _tree(html: str) -> _Node:
    parser = _Tree()
    parser.feed(html[:MAX_CHARACTERS])
    parser.close()
    return parser.root


def _title_of(root: _Node) -> str:
    title = next((n for n in root.nodes() if n.tag == "title"), None)
    return title.text() if title is not None else ""


_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))


def _clean(text: str) -> str:
    text = " ".join(text.translate(_INVISIBLE).split()).strip(" \t-–—:;,·|")
    if len(text) > syllabus.MAX_TITLE:
        text = text[: syllabus.MAX_TITLE - 1].rsplit(" ", 1)[0].rstrip(" ,;:-–—") + "…"
    return text


# --------------------------------------------------------------------------- #
# What places an item
# --------------------------------------------------------------------------- #


def _undated(topic: str) -> str:
    """A class's topic without the date written with it: "Tris (5 octobre 2026)" is
    "Tris"; "Oct 8th" alone is nothing."""
    topic = re.sub(
        r"\s*[(\[]([^)\]]*)[)\]]", lambda m: "" if syllabus.day_in(m.group(1)) else m.group(0), topic
    )
    return "" if syllabus.day_in(topic) and len(topic.split()) <= 3 else _clean(topic)


def _spelled(text: str) -> str:
    """ "Week four (AI and moral obligation)" read as "Week 4 (…)"."""
    found = _SPELLED_UNIT.match(text)
    if found is None:
        return text
    return found.group(1) + str(_SPELLED[folded(found.group(2))]) + text[found.end() :]


class _Mark(NamedTuple):
    """What a name gives: a week, a class's number and the series it counts in ("any" when the name does
    not say), a day."""

    week: int | None = None
    lecture: int | None = None
    day: str | None = None
    series: str = "any"


def number_of(name: str, above: Sequence[str] = ()) -> tuple[str, int] | None:
    """The series and the number a file's name gives it in its course, "CM 9" the ninth lecture; a word that
    says neither ("Slides 4") takes the series of what it stands under, as `_placed` has it (D316). None for a
    name that says a week or a day, or none."""
    mark = _mark(name)
    if mark is None or mark.lecture is None or mark.week is not None:
        return None
    series = mark.series
    if series == "any":
        series = next((s for n in above if (s := series_of(n)) != "any"), "lecture")
    return series, mark.lecture


def of_people(name: str) -> bool:
    """Whether a name, an activity's, a file's or both ("Handouts · Quiz1_grades.pdf"), says a list of the
    class's marks or of its students (AUDIT 277)."""
    parts = (re.sub(r"\.[a-z]{2,4}$", "", part, flags=re.IGNORECASE) for part in name.split(" · "))
    return any(_PEOPLE.search(folded(spaced(part))) for part in parts)


def spaced(text: str) -> str:
    """A file's name with its words apart: "TD3Corrige" and "2026_CM3" are written with spaces."""
    text = re.sub(r"(?<=\d)(?=[A-Z][a-z])|(?<=[a-z])(?=[A-Z])", " ", text)
    return " ".join(text.replace("_", " ").split())


def _words(text: str) -> str:
    return folded(spaced(text))


# D316: the words of a name that say what it is ("Slides", "corrigé", "final version") and not what it is
# about, beside those that number it; a month or a day of the week says when.
_PLAIN = frozenset(
    word
    for words in (
        "week weeks wk semaine semaines settimana settimane semana semanas woche wochen travaux diriges",
        "pratiques magistral magistraux exercice exercise esercizio ejercicio aufgabe homework problem",
        "problems probleme solution solutions solved sol corrige corriges corrigee correction corrections",
        "soluzione soluzioni svolti solucion soluciones resueltos losung losungen enonce enonces sujet",
        "sujets answers slide deck presentation presentations polycopie poly handout handouts support",
        "supports script skript dispensa dispense resume resumen riassunto summary synthese zusammenfassung",
        "material materials materiel materiale materiali didattico document documents doc docs docx file",
        "files fichier fichiers pdf ppt pptx resource resources ressource ressources risorse recursos",
        "additional complementary complementaire complementaires extra supplementary optional optionnel",
        "bonus link links lien liens video videos recording recordings enregistrement enregistrements",
        "reading readings bibliography bibliographie final version new nouveau nouvelle updated complete",
        "complet full annotated annote annotee annotes print printable student students etudiant etudiants",
        "studenti teacher prof draft brouillon copy copie general generale generalites allgemeines overview",
        "plan outline contents content table sommaire indice index agenda introduction introduzione",
        "introduccion einfuhrung intro welcome bienvenue information informations info infos course corso",
        "curso kurs college tutorial theory theorie teoria pratique pratica revision revisions ripasso",
        "repaso wiederholung page pages pagina pagine paginas seiten",
    )
    for word in words.split()
)


def plain_word(word: str) -> bool:
    """Whether a word of a name says what a file is or when, and nothing of its subject."""
    word = folded(word)
    return (
        word in _PLAIN
        or re.fullmatch(r"[ivx]+", word) is not None
        or any(p.fullmatch(word) for p in _OF_SERIES.values())
        or _PART_WORD.fullmatch(word) is not None
        or word in syllabus.CALENDAR_WORDS
        or _EXAM.fullmatch(word) is not None
    )


def series_word(word: str) -> bool:
    """Whether a word counts classes or files: "lecture", "td", "slides", "séance"."""
    return any(p.fullmatch(folded(word)) for p in _OF_SERIES.values())


def series_of(text: str) -> str:
    """The one series a name's words belong to ("Travaux dirigés", "Corrigé du TD"), else "any"."""
    words = _words(text).replace("travaux diriges", "td").replace("travaux pratiques", "tp")
    found = [k for k, pattern in _OF_SERIES.items() if k != "any" and pattern.search(words)]
    return found[0] if len(found) == 1 else "any"


def _mark(text: str, *, numbered: bool = True) -> _Mark | None:
    """The week, lecture and day a name gives, or None. `numbered` reads a bare number
    that orders a section's items ("3. Compactness") and a file's trailing number
    ("Econ_AI_03") as a lecture's; a section's own name is not read so."""
    text = _spelled(" ".join(text.split()))
    if not text:
        return None
    topic = syllabus.marked(text)
    if topic is not None and topic.lecture and re.match(_MEASURE, folded(topic.title)):
        topic = None  # "Cours 2 h"
    day = syllabus.day_in(text)
    inside = _INSIDE.search(_words(text))
    said = next(k for k in _SERIES if inside[k]) if inside is not None else "any"
    if (topic is None or topic.week is None) and (week := _WEEK_INSIDE.search(_words(text))) is not None:
        return _Mark(int(week[1]) or None, None, day)  # "Slides week 4", "TD semaine 5"
    if topic is not None:
        counted = inside is not None and int(inside["n"]) == topic.lecture
        return _Mark(topic.week, topic.lecture, topic.day or day, said if counted else "any")
    exercises = _EXERCISES.match(folded(text))
    if exercises is not None:
        said = said if said in ("lab", "homework") else "practice"
        return _Mark(None, int(exercises.group(1)) or None, day, said)
    if numbered:
        for pattern in (_LEADING, _TRAILING, _FILE_LEADING):
            found = pattern.match(text)
            number = int(next(filter(None, found.groups()), 0)) if found is not None else 0
            if number > 0:
                return _Mark(None, number, day, series_of(text))
    if inside is not None and int(inside["n"]) > 0:
        return _Mark(None, int(inside["n"]), day, said)
    if day is not None:
        return _Mark(day=day)
    return None


def _part(text: str) -> int | None:
    """The chapter, unit or topic a name numbers ("Chapitre 3", "Cap. IV"), None when it names none or
    numbers a class first ("CM 3 chapitre 2")."""
    words = _words(text)
    found, inside = _PART.search(words), _INSIDE.search(words)
    if found is None or (inside is not None and inside.start() < found.start()):
        return None
    if found["n"].isdigit():
        return int(found["n"]) or None
    values = [_ROMAN[c] for c in found["n"]]
    return sum(-v if v < after else v for v, after in zip(values, [*values[1:], 0], strict=True))


def _exam(text: str) -> bool:
    return _EXAM.search(folded(text)) is not None


def _kind_of(url: str) -> str:
    parts = parts_of(url)
    ending = parts.path.rsplit(".", 1)[-1].lower() if "." in parts.path.rsplit("/", 1)[-1] else ""
    if ending in _FILE_ENDINGS:
        return "file"
    if (parts.hostname or "").endswith("drive.google.com") and "/folders/" in parts.path:
        return "folder"
    return "link"


def _placed(item: Material, names: list[str], *, numbered: bool) -> Material:
    """The item with what places it. A section or subsection that gives a day or a week
    is the course's calendar ("28 settembre - 4 ottobre", "Week 3"), and outranks the
    item's own number ("Esercitazione 2" in the week of 5 October is that week's);
    else the item's own name ("L3.", "Econ_AI_03"); else a section's number ("Session
    3"). Exam practice stays on its shelf. A chapter's number, the item's own or its section's, is kept
    apart (`part`, D316): it orders what nothing else places."""
    if _exam(item.title) or any(_exam(n) for n in names):
        return replace(item, shelf="exams")
    above = [m for m in (_mark(n, numbered=False) for n in names) if m is not None]
    dated = next((m for m in above if m.week is not None or m.day is not None), None)
    mark = dated or _mark(item.title, numbered=numbered) or (above[0] if above else None)
    item = replace(item, part=_part(item.title) or next((p for n in names if (p := _part(n))), None))
    if mark is None:
        return item
    series = mark.series
    if series == "any":  # "3. Norms" under Tutorials, "Séance 4" under TD
        series = next((s for n in names if (s := series_of(n)) != "any"), "lecture")
    return replace(item, week=mark.week, lecture=mark.lecture, day=mark.day, series=series)


# --------------------------------------------------------------------------- #
# A course page saved from Moodle
# --------------------------------------------------------------------------- #


def _section(node: _Node) -> tuple[str, int | None] | None:
    """A Moodle section's name and number, or None for anything else."""
    if node.tag != "li" or "section" not in node.classes or not node.get("id").startswith("section-"):
        return None
    name = node.get("data-sectionname") or node.get("aria-label")
    if not name:
        heading = next(
            (n for n in node.nodes() if n.tag in ("h3", "h4") and "sectionname" in n.classes), None
        )
        name = heading.text() if heading is not None else ""
    number = node.get("data-number") or node.get("id").removeprefix("section-")
    return _clean(name), int(number) if number.isdigit() else None


def _modtype(node: _Node) -> str | None:
    if node.tag != "li" or "activity" not in node.classes:
        return None
    return next((c.removeprefix("modtype_") for c in node.classes if c.startswith("modtype_")), None)


def _activity_name(node: _Node) -> str:
    named = next((n for n in node.nodes() if n.get("data-activityname")), None)
    if named is not None:
        return named.get("data-activityname")
    instance = next((n for n in node.nodes() if "instancename" in n.classes), None)
    return instance.text(frozenset({"accesshide"})) if instance is not None else ""


class _Marking:
    """A section's name as it is read for placing: one that goes on from numbered ones
    without its own number ("Session: AI as a GPT" after "Session 6") is the next
    ("Session 7: AI as a GPT"). It remembers the last numbered section, so one is made
    per course."""

    def __init__(self) -> None:
        self.last: tuple[str, int] | None = None  # the unit word and number of the last numbered section

    def __call__(self, name: str) -> str:
        topic = syllabus.marked(_spelled(name))
        word = re.match(r"^([^\W\d_]+)", name)
        if topic is not None and (topic.week or topic.lecture) and word:
            self.last = (folded(word.group(1)), topic.week or topic.lecture or 0)
            return name
        if self.last and word and folded(word.group(1)) == self.last[0] and not re.search(r"\d", name):
            number = self.last[1] + 1
            self.last = (self.last[0], number)
            return f"{word.group(1)} {number}: {name[word.end() :].strip(' :-–—')}"
        return name


# D212: the owner, 2026-11-26: "none of our professors uses moodle in a homogeneous standardised
# way ... moodle only serves to parse lecture materials week by week if done properly or else just
# for the topic progression". A course whose sections name their weeks, days or lectures is placed
# by them, as before; one whose sections do not (a section per chapter or topic, named or not, or
# every file in the first section) gives its order only: each section is a step of the course,
# spread over its weeks of lectures by `service`, as a list without weeks is (D187). Which one is
# decided by the sections that hold material: under half of them placing anything is an order.
# In the first section alone, what names the whole course (a syllabus, a reading list, a
# calendar) stays for the whole course; `ORDER_LEAST` files at least make an order there.
ORDER_LEAST = 3
_COURSE_WIDE = re.compile(
    r"\b(syllab\w*|sillab\w*|program(?:me|ma|a|m)?|course (?:guide|information|outline)|guida|"
    r"guide (?:du cours|de l'etudiant)|guia docente|plan de cours|bibliogra\w*|reading list|textbooks?|"
    r"manuel|libro di testo|calend\w*|schedule|orario|regolamento|rules|announcements?|avvisi|annonces?|"
    r"anuncios|forum|info(?:rmation)?s?)\b"
)


LIST_LEAST = 3  # numbers that make a section a list ("Chapitre 1" to "Chapitre 6"), not a step


def _numbers(items: list[Material], steps: list[object]) -> dict[object, set[tuple[str, int]]]:
    """D316: the numbers each section's files give, of classes and, where none, of chapters."""
    out: dict[object, set[tuple[str, int]]] = {}
    for item, k in zip(items, steps, strict=True):
        if k is None or item.shelf == "exams" or item.week is not None or item.day:
            continue
        if item.lecture is not None:
            out.setdefault(k, set()).add((item.series, item.lecture))
        elif item.part is not None:
            out.setdefault(k, set()).add(("part", item.part))
    return out


def _listed(items: list[Material], steps: list[object]) -> bool:
    """Whether half of the files or more stand in sections that hold a numbered list, chapters or classes:
    such sections are kinds of file ("Cours", "TD"), not the course's steps (D316)."""
    lists = {k for k, found in _numbers(items, steps).items() if len(found) >= LIST_LEAST}
    held = [k for item, k in zip(items, steps, strict=True) if k is not None and item.shelf != "exams"]
    return bool(lists) and 2 * sum(k in lists for k in held) >= len(held)


def _start_again(items: list[Material], steps: list[object]) -> bool:
    """Whether the numbers start again in each section ("Slides 1", "Slides 2" under every topic): then they
    number nothing of the course, whose order is its sections' (D316). Of three short lists at least."""
    lists = list(_numbers(items, steps).values())
    if len(lists) < 3 or any(len(found) > 5 for found in lists):
        return False
    seen: set[tuple[str, int]] = set()
    again = 0
    for found in lists:
        again += len(found & seen)
        seen |= found
    return 2 * again >= sum(map(len, lists))


def _by_chapter(items: list[Material]) -> list[Material]:
    """The items without their class's number where it is their chapter's ("TD 3" in "Chapitre 3", all along
    the course): what goes with a chapter stays with it (D316)."""
    both = [i for i in items if i.lecture is not None and i.part is not None and i.week is None and not i.day]
    same = [i for i in both if i.lecture == i.part]
    parts: dict[tuple[str, int | None], set[int | None]] = {}
    for i in both:
        parts.setdefault((i.series, i.lecture), set()).add(i.part)
    # Or the numbers start again in each chapter: "Module 1 - Lecture 1", "Module 2 - Lecture 1".
    again = 2 * sum(len(found) > 1 for found in parts.values()) >= len(parts) > 0
    if not again and (len({i.part for i in same}) < LIST_LEAST or 3 * len(same) < 2 * len(both)):
        return items
    return [
        replace(i, lecture=None) if i.part is not None and i.week is None and not i.day else i for i in items
    ]


def _in_order(items: list[Material], steps: list[object]) -> tuple[list[Material], bool]:
    """The items, each given its section's place in the course when its sections give an
    order and not the weeks (D212), and whether they do. `steps` names each item's section,
    None for the first one ("General")."""
    holding = list(
        dict.fromkeys(
            k for item, k in zip(items, steps, strict=True) if k is not None and item.shelf != "exams"
        )
    )
    marked = {k for item, k in zip(items, steps, strict=True) if k is not None and item.placed}
    if len(holding) >= 2 and (
        (2 * len(marked) < len(holding) and not _listed(items, steps)) or _start_again(items, steps)
    ):
        rank = {k: n for n, k in enumerate(holding, start=1)}
        return [
            replace(item, week=None, lecture=None, day=None, part=None, step=rank[k])
            if k in rank and item.shelf != "exams"
            else item
            for item, k in zip(items, steps, strict=True)
        ], True
    if holding or any(item.placed for item in items):
        return _by_chapter(items), False
    # Every file in the first section, nothing naming a week: the files in their order.
    flat = [
        n
        for n, item in enumerate(items)
        if item.shelf != "exams" and not _COURSE_WIDE.search(folded(item.title))
    ]
    if len(flat) < ORDER_LEAST:
        return items, False
    rank = {n: r for r, n in enumerate(flat, start=1)}
    return [replace(item, step=rank[n]) if n in rank else item for n, item in enumerate(items)], True


def sections(
    name: str,
    site: str,
    course_id: int,
    found: Sequence[tuple[str, int, Sequence[tuple[str, ...] | tuple[str, str, str, int]]]],
) -> Reading:
    """A course as Moodle's web service gives it (D208): each section's name and number,
    and each activity's name, page and kind (`modname`), and since D213 when it was put on
    Moodle, placed by the same rules as a page saved from Moodle (`moodle`)."""
    marking = _Marking()
    items: list[Material] = []
    steps: list[object] = []
    for section_name, number, activities in found:
        section_name = _clean(section_name)
        mark = marking(section_name) if number != 0 else section_name
        names = [mark] if mark and number != 0 else []
        for activity in activities:
            title, url, modtype = str(activity[0]), str(activity[1]), str(activity[2])
            stamp = activity[3] if len(activity) > 3 else 0
            kind = _MOODLE_KINDS.get(modtype)
            title = _clean(title)
            if kind is None or not title or not url or of_people(title):
                continue
            if section_name and of_people(section_name):
                continue
            item = Material(title, url, kind, section_name, uploaded=int(stamp) or None)
            items.append(_placed(item, names, numbered=number != 0))
            steps.append(number if number != 0 else None)
    items, in_order = _in_order(items, steps)
    # D213: the day it was put on Moodle may place what names no day nor week: not exam
    # practice, nor what stays for the whole course (the first section's, outside an order).
    items = [
        item
        if item.uploaded is not None
        and item.shelf != "exams"
        and item.week is None
        and not item.day
        and (k is not None or item.step is not None)
        else replace(item, uploaded=None)
        for item, k in zip(items, steps, strict=True)
    ]
    return Reading("moodle", name, tuple(_unique(items)), site.rstrip("/"), course_id, in_order=in_order)


def moodle(html: str) -> Reading | None:
    """A course page saved from Moodle: each activity that holds material, under its
    section and subsection, placed by their names. None when the page is not one."""
    root = _tree(html)
    if not any(_modtype(n) for n in root.nodes()):
        return None
    found = re.search(r'"wwwroot"\s*:\s*"(https?:[^"]+)"', html)
    site = found.group(1).replace("\\/", "/").rstrip("/") if found else None
    body = next((n for n in root.nodes() if n.tag == "body"), None)
    number = re.search(r"\bcourse-(\d+)\b", body.get("class")) if body is not None else None
    title = _title_of(root)
    name = _clean(re.sub(r"\s*\|\s*[^|]*$", "", title.split(":", 1)[-1] if ":" in title else title))
    items: list[Material] = []
    steps: list[object] = []
    marking = _Marking()

    def walk(node: _Node, path: tuple[tuple[str, int | None, str], ...]) -> None:
        for child in node.children:
            if not isinstance(child, _Node):
                continue
            section = _section(child)
            if section is not None:
                name, number = section
                walk(child, (*path, (name, number, marking(name) if not path else name)))
                continue
            modtype = _modtype(child)
            if modtype is None:
                walk(child, path)
                continue
            if modtype == "subsection":
                walk(child, path)  # its section, inside it, names its items
                continue
            kind = _MOODLE_KINDS.get(modtype)
            link = next(
                (n for n in child.nodes() if n.tag == "a" and f"/mod/{modtype}/" in n.get("href")), None
            )
            title = _clean(_activity_name(child))
            if kind is None or link is None or not title:
                continue
            url = link.get("href")
            if not re.match(r"^https?://", url, re.IGNORECASE):
                url = urljoin(site + "/", url) if site else ""
            if not url or of_people(title) or any(of_people(n) for n, _, _ in path):
                continue
            general = bool(path) and path[0][1] == 0
            names = [m for _, number, m in reversed(path) if m and number != 0]
            group = next((n for n, _, _ in reversed(path) if n), "")
            item = Material(title, url, kind, group)
            items.append(_placed(item, names, numbered=not general))
            steps.append(None if not path or general else (path[0][1], path[0][0]))

    walk(root, ())
    items, in_order = _in_order(items, steps)
    return Reading(
        "moodle",
        name,
        tuple(_unique(items)),
        site,
        int(number.group(1)) if number else None,
        in_order=in_order,
    )


def _unique(items: list[Material]) -> list[Material]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item.url not in seen:
            seen.add(item.url)
            out.append(item)
    return out[:MAX_ITEMS]


# --------------------------------------------------------------------------- #
# Any other page: a teacher's site, a shared document
# --------------------------------------------------------------------------- #

_BLOCK_TAGS = frozenset(
    [
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "li",
        "tr",
        "dt",
        "dd",
        "blockquote",
        "pre",
        "caption",
        "div",
        "section",
        "article",
        "header",
        "footer",
        "main",
        "nav",
        "aside",
    ]
)


@dataclass
class _Block:
    tag: str
    words: list[str]
    pieces: list[tuple[str, str]]  # in order: ("text", words) and ("link", words + "\x00" + address)
    cells: list[list[str]]  # a row's cells' words
    link_words: list[str]
    hidden: bool = False  # inside a page's navigation or footer

    @property
    def text(self) -> str:
        return " ".join(" ".join(self.words).split())

    @property
    def links(self) -> list[tuple[str, str]]:
        return [tuple(p[1].split("\x00", 1)) for p in self.pieces if p[0] == "link"]  # type: ignore[misc]


_PLAIN_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"]+[^\s<>\".,;:)\]]")


def _blocks(root: _Node) -> list[_Block]:
    blocks: list[_Block] = []

    def text_piece(block: _Block, text: str) -> None:
        """A run of words, an address written in it made a link of its own."""
        at = 0
        for found in _PLAIN_URL.finditer(text):
            block.pieces.append(("text", text[at : found.start()]))
            address = found.group(0) if found.group(0).startswith("http") else "https://" + found.group(0)
            block.pieces.append(("link", found.group(0) + "\x00" + address))
            at = found.end()
        block.pieces.append(("text", text[at:]))

    def walk(node: _Node, block: _Block | None, cell: list[str] | None, hidden: bool) -> None:
        for child in node.children:
            if isinstance(child, str):
                if block is not None:
                    block.words.append(child)
                    text_piece(block, child)
                    if cell is not None:
                        cell.append(child)
                continue
            if child.tag in ("head", "title"):
                continue
            inside = hidden or child.tag in ("nav", "footer") or child.get("role") == "navigation"
            if child.tag in _BLOCK_TAGS:
                inner = _Block(child.tag, [], [], [], [], inside)
                blocks.append(inner)
                walk(child, inner, None, inside)
                if block is not None:
                    block.words.append(" ")
                continue
            if block is not None and block.tag == "tr" and child.tag in ("td", "th"):
                new_cell: list[str] = []
                block.cells.append(new_cell)
                block.words.append(" ")
                walk(child, block, new_cell, inside)
                block.words.append(" ")
                continue
            if child.tag == "a" and child.get("href") and block is not None:
                words = child.text()
                block.pieces.append(("link", words + "\x00" + child.get("href")))
                block.link_words.append(words)
                block.words.append(" " + words + " ")
                if cell is not None:
                    cell.append(" " + words + " ")
                continue
            if child.tag == "br" and block is not None:
                block.words.append(" ")
                block.pieces.append(("text", " "))
            walk(child, block, cell, inside)

    walk(root, None, None, False)
    return [b for b in blocks if not b.hidden and (b.text or b.links)]


def _address(href: str, base: str | None) -> str | None:
    """A link's full address: relative ones against the page's own, Google's redirect
    unwrapped; None for one that leads nowhere this app opens."""
    href = href.strip()
    if not href or href.startswith(("#", "mailto:", "javascript:", "tel:", "data:")):
        return None
    if not re.match(r"^https?://", href, re.IGNORECASE):
        if base is None:
            return None
        try:
            href = urljoin(base, href)
        except ValueError:  # "//[x" (AUDIT 310)
            return None
    parts = parts_of(href)
    if (parts.hostname or "").endswith("google.com") and parts.path == "/url":
        target = parse_qs(parts.query).get("q", [""])[0]
        return target if re.match(r"^https?://", target, re.IGNORECASE) else None
    return href if parts.scheme in ("http", "https") and parts.hostname else None


_LABELS = re.compile(
    r"^(?:primary|secondary|required|recommended|optional|further|essential|core|"
    r"obligatoire|facultatif|complementaire|obbligatori[oa]|facoltativ[oa]|consigliat[oa])"
    r"(?:\s+(?:readings?|lectures?|letture))?\s*[:.-]?\s+",
    re.IGNORECASE,
)


_ADDRESS_WORDS = re.compile(r"^(?:https?://|www\.|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/)\S*$", re.IGNORECASE)


def _named(words: str, context: str, before: str) -> str:
    """A link's name: its words, after its class's topic when they only say what it is
    ("Turing machines · exercises"); the words written before it when they are an
    address ("Nagel, T. (1974). What is it like to be a bat? https://…")."""
    words = _clean(words.strip().strip("()[]"))
    if not words or _ADDRESS_WORDS.match(words):
        return _clean(_LABELS.sub("", " ".join(before.split()))) or words
    if context and len(words.split()) <= _SHORT_WORDS:
        return _clean(f"{context} · {words}")
    return words


def _row_topic(block: _Block) -> str:
    """A table row's topic: its longest cell that is neither its number, its day nor
    only links."""
    best = ""
    for cell in block.cells:
        text = " ".join(" ".join(cell).split())
        for words in block.link_words:
            if words.strip():
                text = text.replace(words.strip(), " ")
        text = " ".join(re.sub(r"\(\s*\)|\[\s*\]", " ", text).split()).strip(" .,;:·-")
        text = re.sub(r"\s+([.,;:])", r"\1", text)
        mark = syllabus.marked(text) if text else None
        if not text or (mark is not None and not mark.title):
            continue
        if len(text.split()) > len(best.split()):
            best = text
    return _clean(best)


def page(html: str, base: str | None = None) -> Reading:
    """Any page with a course's materials: each link under the week, lecture or day the
    text gave last (a heading, a table's row, a short line), else for the whole course.
    `base` is the page's own address, for its relative links; a page saved without it
    loses those, counted in `unresolved`."""
    root = _tree(html)
    title = _clean(_title_of(root))
    items: list[Material] = []
    unresolved = 0
    unit: tuple[int | None, int | None, str | None] | None = None
    unit_topic = ""
    unit_level = 99
    group = ""
    begun = False  # past the page's own title and introduction
    orphan = ""  # the last paragraph without a link: a reference whose address comes next
    for block in _blocks(root):
        text = _spelled(block.text)
        level = int(block.tag[1]) if re.fullmatch(r"h[1-6]", block.tag) else None
        row_unit = None
        context = unit_topic
        if level is not None:
            topic = syllabus.marked(text)
            if topic is not None:
                unit = (topic.week, topic.lecture, topic.day or syllabus.day_in(text))
                unit_topic, unit_level, group, begun = _undated(topic.title), level, text, True
            elif level <= unit_level or unit is None:
                unit, unit_topic, unit_level = None, "", 99
                group = _clean(text)
                begun = begun or level > 1
            context = unit_topic
        elif block.tag == "tr":
            cells = [" ".join(" ".join(c).split()) for c in block.cells]
            topic = syllabus.marked(_spelled(" ".join(c for c in cells[:3] if c)))
            if topic is not None:
                row_unit = (topic.week, topic.lecture, topic.day)
                context = _row_topic(block)
                begun = True
        else:
            topic = syllabus.marked(text) if len(text.split()) <= 12 else None
            if topic is not None and (topic.week is not None or topic.lecture is not None):
                unit = (topic.week, topic.lecture, topic.day or syllabus.day_in(text))
                unit_topic, unit_level, begun = _undated(topic.title), 7, True
                context = unit_topic
            elif unit is not None and unit[2] is None and len(text.split()) <= 4 and syllabus.day_in(text):
                unit = (unit[0], unit[1], syllabus.day_in(text))
        if _NOISE.match(folded(group)):
            continue
        before = "" if block.text.strip() != "".join(w for w, _ in block.links).strip() else orphan
        orphan = "" if block.links else block.text
        for piece, value in block.pieces:
            if piece == "text":
                before += value
                continue
            words, href = value.split("\x00", 1)
            url = _address(href, base)
            if url is None:
                unresolved += not re.match(r"^(?:#|mailto:|javascript:|tel:|data:)", href.strip())
                continue
            here = row_unit or unit
            kind = _kind_of(url)
            name = _named(words, context, before)
            before = ""
            if (here is None and not begun and kind == "link") or not name:
                continue  # the page's own introduction: its authors' pages, a wiki entry
            item = Material(name, url, kind, group if here is None else "")
            if _exam(name) or (row_unit is None and unit is None and _exam(group)):
                items.append(replace(item, shelf="exams"))
            elif here is not None:
                items.append(replace(item, week=here[0], lecture=here[1], day=here[2]))
            else:
                items.append(item)
    return Reading("page", title, tuple(_unique(items)), unresolved=unresolved)


def read(html: str, base: str | None = None) -> Reading:
    """A course page saved from Moodle, else any other page. Another of Moodle's pages
    (the list of courses, the dashboard) gives no items: its links are Moodle's own."""
    found = moodle(html)
    if found is not None:
        return found
    if re.search(r'"wwwroot"\s*:\s*"https?:', html) and "M.cfg" in html:
        return Reading("moodle", _clean(_title_of(_tree(html))))
    return page(html, base)
