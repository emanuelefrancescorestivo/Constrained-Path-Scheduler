"""
A course's study plan from its own materials on Moodle (DECISIONS.md D208).

The owner, 2026-11-26: "the most important step: connect the materials from Moodle and
parse them, and so create a structured plan of what to study, in what progression and
how, even if it requires API calls as long as they don't cost too much." Then: the
student gives the course's Moodle address as before (D163), the app reads the course with
the student's own Moodle key, read-only, keeps the text and the plan, not the files.

This module is pure: what Moodle's `core_course_get_contents` answered, read into the
course's sections and their files; which files are read, within limits; and the plan
built from the files' text by rules, when the model is not used. The model's plan is
asked for and checked in `ai.py`; the network is `sources.py`'s; the plan's place in the
student's plan is `service.py`'s.

What the plan is, week by week: the topics in the order to learn them, each with what the
materials say are its key points; what must be known first; and how to study it, by the
methods the app's tips rest on (testing oneself, worked examples before problems, exam
practice). The rules know the files' names and headings only, so their plan says less:
the topics are the files' and sections' titles, and the "how" follows from the kind of
file (slides, exercises, solutions, a past exam).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from itertools import pairwise
from urllib.parse import unquote, urlsplit

from . import syllabus
from .coursepages import folded, of_people, plain_word, spaced

# What is downloaded and read: notes' kinds (`notefiles`), within the limits below. A
# course of twelve weeks of slides is usually 20 to 60 files; a video or an archive is
# never fetched.
READABLE = (".pdf", ".pptx", ".docx", ".odt", ".odp", ".md", ".txt")
FILE_MOST = 10 * 1024 * 1024  # bytes of one file: `notefiles.MAX_BYTES`
FILES_MOST = 60  # files read from one course
COURSE_BYTES = 120 * 1024 * 1024  # bytes downloaded for one course, all files
TEXT_PER_FILE = 12_000  # characters kept from one file: its first pages say what it is about
TEXT_MOST = 160_000  # characters of a course sent to the model: under 100,000 tokens, its price step
# (`ai.LONG_PROMPTS`), even at two characters a token (`benchmarks/syllabus_cost.py`)
TOPICS_A_WEEK = 6
POINTS_A_TOPIC = 4
HOW_A_WEEK = 4
HOW_KINDS = ("read", "self-test", "worked-example", "exercises", "summary", "exam-practice")


@dataclass(frozen=True)
class File:
    """One file of a course on Moodle: the activity it belongs to (its name, its page on
    Moodle), the file's own name, its address for the web service, its size."""

    activity: str
    page: str
    filename: str
    address: str
    size: int
    section: str
    number: int
    uploaded: int = 0  # D213: when it was put on Moodle (seconds since 1970, UTC), 0 when unknown

    @property
    def readable(self) -> bool:
        return self.filename.lower().endswith(READABLE) and 0 < self.size <= FILE_MOST


@dataclass(frozen=True)
class Activity:
    """One activity of a section that holds material: its name, kind (`modname`), its page
    on Moodle and its files."""

    name: str
    kind: str
    page: str
    files: tuple[File, ...] = ()

    @property
    def uploaded(self) -> int:
        """D213: when its first file was put on Moodle, 0 when Moodle did not say."""
        return min((f.uploaded for f in self.files if f.uploaded), default=0)


@dataclass(frozen=True)
class Section:
    name: str
    number: int
    activities: tuple[Activity, ...] = ()


_KINDS = ("resource", "folder", "page", "book", "lesson", "imscp", "url", "quiz", "h5pactivity")


class _Links(HTMLParser):
    """The links of a piece of Moodle's HTML: each address with the words it is written as."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._words: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or None
            self._words = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._words.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._words).split())))
            self._href = None


_PLUGINFILE = re.compile(r"^(https?://[^/]+(?:/[^?#]*?)?)/(?:webservice/)?pluginfile\.php(/[^?#]+)")


def _text_files(html: object, host: str, name: str, section: str, number: int) -> list[Activity]:
    """D214 (AUDIT 143): the files a teacher links in a text: a text area on the course page
    (Moodle's "label") or a section's description. Only Moodle's own files on the course's site,
    of notes' kinds; each becomes an activity of its own, as a file would be: its page the
    address a browser opens with the student's own sign-in, its address the web service's."""
    if not isinstance(html, str) or "pluginfile.php" not in html:
        return []
    parser = _Links()
    try:
        parser.feed(html)
        parser.close()
    except (AssertionError, ValueError):  # markup HTMLParser cannot follow: nothing read from it
        return []
    out = []
    seen = set()
    for href, words in parser.links:
        found = _PLUGINFILE.match(href.strip())
        if not found or (urlsplit(href).hostname or "").lower() != host:
            continue
        base, path = found.group(1), found.group(2)
        filename = unquote(path.rsplit("/", 1)[-1])
        if not filename.lower().endswith(READABLE) or path in seen:
            continue
        seen.add(path)
        title = words if len(words) > 2 else (name or filename)
        address = f"{base}/webservice/pluginfile.php{path}"
        file = File(title, f"{base}/pluginfile.php{path}", filename, address, 1, section, number)
        out.append(Activity(title, "resource", file.page, (file,)))
    return out


def inventory(contents: object) -> Counter[str]:
    """D214: what Moodle sent for a course, its activities counted by kind (`modname`), those
    hidden from the student left out; for saying why nothing could be read."""
    kinds: Counter[str] = Counter()
    for raw in contents if isinstance(contents, list) else []:
        if not isinstance(raw, Mapping):
            continue
        for module in raw.get("modules") or []:
            if (
                isinstance(module, Mapping)
                and module.get("uservisible") is not False
                and module.get("visible") != 0
            ):
                kinds[str(module.get("modname") or "")] += 1
    return kinds


_Read = tuple[Section, Mapping, list[tuple[int, object, str]]]  # a section, Moodle's answer, its subsections


def sections(contents: object, site: str) -> list[Section]:
    """Moodle's answer to `core_course_get_contents` read into sections, keeping only the
    activities that hold material and only files on the same site as the course (a file's
    address carries the student's key when it is fetched, so it must never lead
    elsewhere). Anything not shaped as Moodle answers is left out; so is what its name, its
    section's or its file's says is a list of the class or of its marks, never fetched (AUDIT 277)."""
    host = (urlsplit(site).hostname or "").lower()
    read: list[_Read] = []
    for raw in contents if isinstance(contents, list) else []:
        if not isinstance(raw, Mapping):
            continue
        name = " ".join(str(raw.get("name") or "").split())
        number = raw.get("section")
        number = number if isinstance(number, int) else len(read)
        ours = not of_people(name)
        activities = [a for a in _text_files(raw.get("summary"), host, name, name, number) if ours]
        breaks: list[tuple[int, object, str]] = []  # AUDIT 197: where each subsection sits
        for module in raw.get("modules") or []:
            if not isinstance(module, Mapping):
                continue
            if module.get("visible") == 0 or module.get("uservisible") is False:
                continue
            if module.get("modname") == "subsection":
                label = " ".join(str(module.get("name")).split())
                breaks.append((len(activities), module.get("instance"), label))
                continue
            if module.get("modname") == "label":  # D214: a text area, and the files it links
                title = " ".join(str(module.get("name") or "").split())
                linked = _text_files(module.get("description"), host, title, name, number)
                activities.extend(a for a in linked if ours and not of_people(a.name))
                continue
            if module.get("modname") not in _KINDS:
                continue
            title = " ".join(str(module.get("name") or "").split())
            if not ours or of_people(title):
                continue
            page = str(module.get("url") or "")
            if not title or not page.lower().startswith(("https://", "http://")):
                continue
            files = []
            for item in module.get("contents") or []:
                if not isinstance(item, Mapping) or item.get("type") != "file":
                    continue
                address = str(item.get("fileurl") or "")
                if (urlsplit(address).hostname or "").lower() != host or not address.startswith("http"):
                    continue
                if of_people(str(item.get("filename") or "")):
                    continue
                size = item.get("filesize")
                # D213: when the teacher put it there; its first upload, else its last change.
                stamp = item.get("timecreated") or item.get("timemodified")
                files.append(
                    File(
                        title,
                        page,
                        str(item.get("filename") or ""),
                        address,
                        size if isinstance(size, int) else 0,
                        name,
                        number,
                        stamp if isinstance(stamp, int) and stamp > 0 else 0,
                    )
                )
            activities.append(Activity(title, str(module["modname"]), page, tuple(files)))
        read.append((Section(name, number, tuple(activities)), raw, breaks))
    return _subsections_in_place(read)


def _subsections_in_place(read: Sequence[_Read]) -> list[Section]:
    """AUDIT 197 (the owner's course: "the latest content should be the one on generative ai"): since
    Moodle 4.5 a section may hold subsections (`mod_subsection`). The web service gives each one as a
    section of its own, marked by `component` and `itemid`, while its place is a module of the parent
    (`modname` "subsection", its `instance` the `itemid`). Each is put back where it sits: the parent
    is cut there, so the course reads in the order its page shows, each piece a section of its own (a
    step of a course read in order, D212), the parent's pieces after the first numbered past every
    section's. A subsection inside a section that names its week, day or lecture takes that name in
    front of its own, so it stays there. One found nowhere stays where Moodle gave it."""
    delegated = {
        raw.get("itemid"): section
        for section, raw, _ in read
        if str(raw.get("component") or "") == "mod_subsection" and raw.get("itemid") is not None
    }
    by_name: dict[str, list[Section]] = {}
    for section in delegated.values():
        by_name.setdefault(folded(section.name), []).append(section)
    used: set[int] = set()
    spare = max((section.number for section, _, _ in read), default=0)
    out: list[Section] = []
    for section, _raw, breaks in read:
        if id(section) in {id(s) for s in delegated.values()}:
            continue  # put in place below, or at the end if its place is not found
        if not breaks:
            out.append(section)
            continue
        placing = syllabus.marked(section.name)
        says = placing is not None and bool(placing.week or placing.lecture or getattr(placing, "day", None))
        start, number = 0, section.number
        for at, instance, name in breaks:
            found = delegated.get(instance)
            if found is None:
                twins = by_name.get(folded(name)) or []
                found = twins[0] if len(twins) == 1 else None
            if found is None or id(found) in used:
                continue
            used.add(id(found))
            out.append(Section(section.name, number, section.activities[start:at]))
            inner = f"{section.name} · {found.name}" if says else found.name
            out.append(Section(inner, found.number, found.activities))
            spare += 1
            start, number = at, spare
        out.append(Section(section.name, number, section.activities[start:]))
    out += [s for s in delegated.values() if id(s) not in used]
    return out


def to_read(found: Sequence[Section]) -> tuple[list[File], int]:
    """The files to download and read, in the course's order, within `FILES_MOST` and
    `COURSE_BYTES`; and how many readable files were left out by those limits."""
    chosen: list[File] = []
    total = 0
    left = 0
    for section in found:
        for activity in section.activities:
            for file in activity.files:
                if not file.readable:
                    continue
                if len(chosen) >= FILES_MOST or total + file.size > COURSE_BYTES:
                    left += 1
                    continue
                chosen.append(file)
                total += file.size
    return chosen, left


# AUDIT 277: a line of a list of the class: a name and perhaps its marks ("7. Ada LOVELACE 15.5 12",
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
            loud = [w.isupper() for w in words if len(w) > 2]
            sure += any(loud) and not all(loud)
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


def with_key(address: str, key: str) -> str:
    """A file's address for the web service: Moodle reads the key from the address, as its
    own app sends it (`webservice/pluginfile.php`)."""
    joiner = "&" if "?" in address else "?"
    return f"{address}{joiner}token={key}"


# -- the rules' plan, when the model is not used --------------------------------------------

_EXERCISES = re.compile(
    r"\b(exercises?|exercices?|esercizi\w*|ejercicios?|problems?|problem sets?|worksheets?|td\d*|tp\d*|"
    r"homework|devoirs?|uebung\w*|übung\w*|oefening\w*|series?|feuilles?)\b"
)
_SOLUTIONS = re.compile(
    r"\b(solutions?|corrig[eé]s?|correction|soluzion[ei]|soluciones?|loesung\w*|lösung\w*|answers?)\b"
)
_EXAM = re.compile(
    r"\b(past (?:paper|exam)s?|exams?|examens?|esam[ei]|ex[aá]menes|annales|partiels?|midterms?|finals?|"
    r"mock|pruefung\w*|prüfung\w*|tentamen)\b"
)
_HEADING = re.compile(r"^#{1,3}\s+(.{3,90})$", re.M)


def kind_of(name: str) -> str:
    """What a file is for, from its name: exercises, solutions, exam practice, or reading
    (slides, notes, a chapter)."""
    words = folded(name)
    if _SOLUTIONS.search(words):
        return "solutions"
    if _EXAM.search(words):
        return "exam"
    if _EXERCISES.search(words):
        return "exercises"
    return "reading"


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


@dataclass(frozen=True)
class Read:
    """One file read: what it is called, the week it is on (a Monday, or "" for the whole
    course, or "exams"), its kind, its text and the section of the course it stands in."""

    title: str
    week: str
    text: str
    kind: str
    section: str = ""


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
_WORD = re.compile(r"\d+(?:\.\d+)*|[^\W\d_]+(?:['’][^\W\d_]+)*")
_ENDING = re.compile(r"\.(?:pdf|pptx?|docx?|od[tp]|md|txt)$", re.IGNORECASE)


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


def _about(read: Read, course: str) -> str:
    """What a file is about when its name does not say: the subject of its section, else of its first
    heading or of the line that opens it ("Lecture 3: Convolutions"), the course's own name aside."""
    if found := subject(read.section):
        return found
    opening = [" ".join(line.split()) for line in read.text[:1500].splitlines() if line.strip()][:12]
    named = [t.title for line in opening if (t := syllabus.marked(line.lstrip("# "))) is not None]
    for title in (*named, *headings(read.text)):
        if (found := subject(title)) and folded(found) != folded(course) and len(found) <= 80:
            return found
    return ""


def called(read: Read, course: str = "") -> str:
    """A file as a topic: its name, with what it is about when the name only numbers it (D316)."""
    about = "" if subject(read.title) else _about(read, course)
    return clip(f"{read.title} · {about}", syllabus.MAX_TITLE) if about else read.title


def rules_plan(
    weeks: Sequence[tuple[str, int]], read: Sequence[Read], *, continued: bool = False, course: str = ""
) -> list[dict]:
    """A plan without the model: for each teaching week (its Monday, its number) that has
    files, the topics are the reading's titles and its first headings, and the "how" comes
    from the kinds of files there are. Its words are keys the page translates. With
    `continued` (a course read in its order, D212), a week without files goes on with the
    last week that had some, marked so, as a chapter runs over its weeks (D187)."""
    out: list[dict] = []
    for monday, number in weeks:
        here = [r for r in read if r.week == monday]
        if not here:
            last = next((w for w in reversed(out) if not w.get("continued")), None)
            if continued and last is not None:
                out.append({**last, "monday": monday, "number": number, "continued": last["number"]})
            continue
        topics = []
        for r in here:
            if r.kind != "reading":
                continue
            topics.append({"title": called(r, course), "points": headings(r.text)[:POINTS_A_TOPIC]})
        kinds = {r.kind for r in here}
        how = []
        if "reading" in kinds:
            how += [{"kind": "read", "what": ""}, {"kind": "self-test", "what": ""}]
        if "exercises" in kinds:
            how.append({"kind": "exercises", "what": ""})
        if "exam" in kinds:
            how.append({"kind": "exam-practice", "what": ""})
        out.append(
            {
                "monday": monday,
                "number": number,
                "topics": topics[:TOPICS_A_WEEK]
                or [{"title": called(r, course), "points": []} for r in here][:TOPICS_A_WEEK],
                "needs": [],
                "how": how[:HOW_A_WEEK],
            }
        )
    return out


def clip(text: str, most: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def checked_plan(data: object, weeks: Sequence[tuple[str, int]]) -> list[dict] | None:
    """The model's plan, kept to its shape and to the course's weeks: each week once and in
    order, at most `TOPICS_A_WEEK` topics of at most `POINTS_A_TOPIC` points, at most
    `HOW_A_WEEK` ways to study of the known kinds. None when nothing usable came back."""
    if not isinstance(data, Mapping) or not isinstance(data.get("weeks"), list):
        return None
    by_number = {number: monday for monday, number in weeks}
    out: dict[int, dict] = {}
    for raw in data["weeks"]:
        if not isinstance(raw, Mapping):
            continue
        number = raw.get("week")
        if not isinstance(number, int) or number not in by_number or number in out:
            continue
        topics = []
        for t in raw.get("topics") or []:
            if not isinstance(t, Mapping) or not str(t.get("title") or "").strip():
                continue
            points = [clip(p, 200) for p in (t.get("points") or []) if str(p).strip()][:POINTS_A_TOPIC]
            topics.append({"title": clip(t["title"], 120), "points": points})
        how = []
        for h in raw.get("how") or []:
            if isinstance(h, Mapping) and h.get("kind") in HOW_KINDS and str(h.get("what") or "").strip():
                how.append({"kind": h["kind"], "what": clip(h["what"], 240)})
        needs = [clip(n, 120) for n in (raw.get("needs") or []) if str(n).strip()][:4]
        if topics:
            out[number] = {
                "monday": by_number[number],
                "number": number,
                "topics": topics[:TOPICS_A_WEEK],
                "needs": needs,
                "how": how[:HOW_A_WEEK],
            }
    return [out[n] for n in sorted(out)] or None


# -- D211: the student's courses on Moodle, matched to the plan's by their names ------------------
# The owner, after D209: "it takes time to copy and paste everything ... all the links from all
# courses". With the key, Moodle lists the courses the student is enrolled in
# (`core_enrol_get_users_courses`); each plan course is matched to the one whose name holds all its
# words, a code, a year or a semester around them being left over (ADE and Moodle are fed from the
# same catalogue, so the words are the same; a Roman numeral reads as its number).

_SMALL_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "the",
        "of",
        "for",
        "to",
        "in",
        "on",
        "de",
        "des",
        "du",
        "la",
        "le",
        "les",
        "l",
        "d",
        "et",
        "en",
        "un",
        "une",
        "au",
        "aux",
        "di",
        "del",
        "della",
        "dei",
        "e",
        "il",
        "lo",
        "gli",
        "y",
        "el",
        "los",
        "las",
        "por",
    ]
)
_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8"}


def name_words(name: str) -> frozenset[str]:
    """A course's name as the set of its words that tell it apart: folded, Roman numerals as
    numbers, small words dropped, but a capital letter alone kept, the label of a group
    ("Statistics A" is not "Statistics B")."""
    out = set()
    for raw in re.findall(r"[^\W_]+", name):
        label = len(raw) == 1 and raw.isupper()
        for word in re.findall(r"[a-z0-9]+", folded(raw)):
            if word not in _SMALL_WORDS or label:
                out.add(_ROMAN.get(word, word))
    return frozenset(out)


def match_courses(plan: Sequence[str], moodle: Sequence[tuple[int, str]]) -> dict[str, int]:
    """Each plan course to the Moodle course (its number, its names) whose name holds all the
    plan course's words, the closest when several do (fewest words left over); a Moodle course
    goes to one plan course at most; a plan course with none, or with two as close, is left for
    the student to choose."""
    wanted = {name: name_words(name) for name in plan}
    offered = [(number, name_words(names)) for number, names in moodle]
    out: dict[str, int] = {}
    taken: set[int] = set()
    # The most specific plan courses first, so "Algebra 3" is not taken by "Algebra".
    for name in sorted(plan, key=lambda n: -len(wanted[n])):
        words = wanted[name]
        if not words:
            continue
        close = sorted((len(have - words), number) for number, have in offered if words <= have)
        close = [(extra, number) for extra, number in close if number not in taken]
        if not close or (len(close) > 1 and close[0][0] == close[1][0]):
            continue
        out[name] = close[0][1]
        taken.add(close[0][1])
    return out
