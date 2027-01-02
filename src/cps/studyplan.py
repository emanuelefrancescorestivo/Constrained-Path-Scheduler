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
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from html.parser import HTMLParser
from urllib.parse import unquote

from . import notefiles, syllabus
from .coursefiles import Line, Named, Read, clauses, clip, kind_of, names, points
from .coursepages import as_shown, folded, of_people
from .sources import parts_of

# What is downloaded and read: notes' kinds (`notefiles`), within the limits below. A
# course of twelve weeks of slides is usually 20 to 60 files; a video or an archive is
# never fetched.
READABLE = (".pdf", ".pptx", ".docx", ".odt", ".odp", ".md", ".txt")
FILE_MOST = notefiles.LECTURE_MOST  # bytes of one file: a lecture's slides with their pictures (D340)
BOOK_MOST = notefiles.MAX_BYTES  # of a book, which is no week's topic and is often a scan
FILES_MOST = 60  # files read from one course
WRITTEN = ("page", "book")  # D346: what teachers write on Moodle itself, a page or a book's chapters
WRITTEN_MOST = 30  # of those, read once the files are counted: a book's chapters are many and short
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
    written: bool = False  # D346: written on Moodle, not a file put there: Moodle says no size
    # D348: what Moodle says of this very copy, its size and when it was last changed; "" if it does not say
    # when. At the same address, the same copy is the same file for every student Moodle lists it to.
    copy: str = ""

    @property
    def readable(self) -> bool:
        return self.written or (self.filename.lower().endswith(READABLE) and 0 < self.size <= FILE_MOST)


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


def _text_files(
    html: object, host: str, name: str, section: str, number: int, lang: str = "en"
) -> list[Activity]:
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
        if not found or (parts_of(href).hostname or "").lower() != host:
            continue
        base, path = found.group(1), found.group(2)
        filename = unquote(path.rsplit("/", 1)[-1])
        if not filename.lower().endswith(READABLE) or path in seen:
            continue
        seen.add(path)
        title = as_shown(words, lang) if len(words) > 2 else (name or filename)
        address = f"{base}/webservice/pluginfile.php{path}"
        file = File(title, f"{base}/pluginfile.php{path}", filename, address, 1, section, number)
        out.append(Activity(title, "resource", file.page, (file,)))
    return out


def ways_out(contents: object) -> dict[str, str]:
    """D422: where each link of a course leads, by its page on Moodle: an address elsewhere, which asks for no
    sign-in to Moodle. Only http and https."""
    out: dict[str, str] = {}
    for raw in contents if isinstance(contents, list) else []:
        for module in (raw.get("modules") or []) if isinstance(raw, Mapping) else []:
            if not isinstance(module, Mapping) or module.get("modname") != "url":
                continue
            for item in module.get("contents") or []:
                address = str(item.get("fileurl") or "") if isinstance(item, Mapping) else ""
                if item.get("type") == "url" and re.match(r"https?://[^\s/]", address, re.IGNORECASE):
                    out.setdefault(str(module.get("url") or ""), address)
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


def in_languages(contents: object) -> bool:
    """Whether a course's texts are written in more than one language for Moodle's own filter (AUDIT 290).
    Names keep no tags, so theirs then come with every language in a row ("Week 3Semaine 3")."""
    for raw in contents if isinstance(contents, list) else []:
        if not isinstance(raw, Mapping):
            continue
        modules = [module for module in raw.get("modules") or [] if isinstance(module, Mapping)]
        if any("multilang" in str(text or "") for text in (raw.get("summary"), *map(_description, modules))):
            return True
    return False


def _description(module: Mapping) -> object:
    return module.get("description")


def sections(contents: object, site: str, lang: str = "en") -> list[Section]:
    """Moodle's answer to `core_course_get_contents` read into sections, keeping only the
    activities that hold material and only files on the same site as the course (a file's
    address carries the student's key when it is fetched, so it must never lead
    elsewhere). Anything not shaped as Moodle answers is left out; so is what its name, its
    section's or its file's says is a list of the class or of its marks, never fetched (AUDIT 277).
    Names are read as its page shows them, in `lang` where they are in several (AUDIT 290)."""
    host = (parts_of(site).hostname or "").lower()
    read: list[_Read] = []
    for raw in contents if isinstance(contents, list) else []:
        if not isinstance(raw, Mapping):
            continue
        name = as_shown(raw.get("name"), lang)
        number = raw.get("section")
        number = number if isinstance(number, int) else len(read)
        ours = not of_people(name)
        activities = [a for a in _text_files(raw.get("summary"), host, name, name, number, lang) if ours]
        breaks: list[tuple[int, object, str]] = []  # AUDIT 197: where each subsection sits
        for module in raw.get("modules") or []:
            if not isinstance(module, Mapping):
                continue
            if module.get("visible") == 0 or module.get("uservisible") is False:
                continue
            if module.get("modname") == "subsection":
                label = as_shown(module.get("name"), lang)
                breaks.append((len(activities), module.get("instance"), label))
                continue
            if module.get("modname") == "label":  # D214: a text area, and the files it links
                title = as_shown(module.get("name"), lang)
                linked = _text_files(module.get("description"), host, title, name, number, lang)
                activities.extend(a for a in linked if ours and not of_people(a.name))
                continue
            if module.get("modname") not in _KINDS:
                continue
            title = as_shown(module.get("name"), lang)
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
                if (parts_of(address).hostname or "").lower() != host or not address.startswith("http"):
                    continue
                if of_people(str(item.get("filename") or "")):
                    continue
                if module["modname"] in WRITTEN:
                    # The text of a page, or of a chapter, whose title is its `content`; not its pictures.
                    if str(item.get("filename") or "").lower() != "index.html":
                        continue
                    chapter = as_shown(item.get("content"), lang)
                    written = File(
                        title,
                        page,
                        f"{chapter or title}.html",
                        address,
                        1,
                        name,
                        number,
                        written=True,
                        copy=_copy(item),
                    )
                    if not of_people(chapter):
                        files.append(written)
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
                        copy=_copy(item),
                    )
                )
            activities.append(Activity(title, str(module["modname"]), page, tuple(files)))
        read.append((Section(name, number, tuple(activities)), raw, breaks))
    return _subsections_in_place(read)


def _copy(item: Mapping) -> str:
    changed = item.get("timemodified")
    return f"{item.get('filesize') or 0}|{changed}" if isinstance(changed, int) and changed > 0 else ""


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
    `COURSE_BYTES`; and how many readable files were left out by those limits. A large book is not.
    What is written on Moodle itself (D346) has the room the files leave, `WRITTEN_MOST` at most."""
    chosen: list[File] = []
    total = 0
    left = 0
    files = sum(f.readable and not f.written for s in found for a in s.activities for f in a.files)
    room = max(0, min(WRITTEN_MOST, FILES_MOST - files))
    for section in found:
        for activity in section.activities:
            for file in activity.files:
                if not file.readable:
                    continue
                if file.written:
                    if room == 0:
                        left += 1
                        continue
                    room -= 1
                if file.size > BOOK_MOST and kind_of(file.activity, file.section) == "book":
                    continue
                if len(chosen) >= FILES_MOST or total + file.size > COURSE_BYTES:
                    left += 1
                    continue
                chosen.append(file)
                total += file.size
    return chosen, left


def by_name(found: Sequence[Section], read: Collection[str]) -> list[File]:
    """The notes that were not read (`read`, the addresses that were), too large or past the limits: known by
    their names alone, so that a lecture with many pictures does not vanish from its week (D340)."""
    return [
        file
        for section in found
        for activity in section.activities
        for file in activity.files
        if file.filename.lower().endswith(READABLE)
        and file.address not in read
        and kind_of(file.activity, file.section) == "reading"
    ]


def with_key(address: str, key: str) -> str:
    """A file's address for the web service: Moodle reads the key from the address, as its
    own app sends it (`webservice/pluginfile.php`)."""
    joiner = "&" if "?" in address else "?"
    return f"{address}{joiner}token={key}"


# -- the rules' plan, when the model is not used --------------------------------------------


def rules_plan(
    weeks: Sequence[tuple[str, int]],
    read: Sequence[Read],
    *,
    continued: bool = False,
    course: str = "",
    rows: Sequence[Line] = (),
) -> list[dict]:
    """A plan without the model: for each teaching week (its Monday, its number) that has files, the topics
    are what its notes are about, each once however many files are on it, with the sections they are made of
    (`coursefiles`, D340); where a week has no notes, what the course's own calendar says of it (`rows`),
    else its exercises', else what it gives to read; and the "how" comes from the kinds of files there are.
    Its words are keys the page translates. With `continued` (a course read in its order, D212), a week with
    nothing to learn goes on with the last one that had some, marked so, as a chapter runs over its weeks
    (D187)."""
    named = names(read, course)
    taught: dict[str, list[str]] = {}
    for line in rows:
        taught.setdefault((line.day - timedelta(days=line.day.weekday())).isoformat(), []).append(line.topic)
    out: list[dict] = []
    for monday, number in weeks:
        here = [(r, n) for r, n in zip(read, named, strict=True) if r.week == monday]
        kinds = {r.kind for r, _n in here}
        lines = taught.get(monday, [])
        topics = _topics([x for x in here if x[0].kind == "reading"])
        if len(topics) == 1 and not topics[0]["points"]:
            topics[0]["points"] = clauses(lines, POINTS_A_TOPIC)
        if not topics:
            topics = [{"title": clip(said, syllabus.MAX_TITLE), "points": []} for said in lines]
        for kind in ("exercises", "beside", "exam"):
            topics = topics or _topics([x for x in here if x[0].kind == kind])
        if not topics:
            last = next((w for w in reversed(out) if not w.get("continued")), None)
            if continued and last is not None:
                out.append({**last, "monday": monday, "number": number, "continued": last["number"]})
            continue
        how = []
        if kinds & {"reading", "beside"}:
            how.append({"kind": "read", "what": ""})
        if "reading" in kinds or lines:
            how.append({"kind": "self-test", "what": ""})
        if "exercises" in kinds:
            how.append({"kind": "exercises", "what": ""})
        if "exam" in kinds:
            how.append({"kind": "exam-practice", "what": ""})
        out.append(
            {
                "monday": monday,
                "number": number,
                "topics": topics[:TOPICS_A_WEEK],
                "needs": [],
                "how": how[:HOW_A_WEEK],
            }
        )
    return out


def _topics(files: Sequence[tuple[Read, Named]]) -> list[dict]:
    """The topics some files are on, each once: "Slides S1", their annotated copy and "Toolbox S1" are one,
    called by the file whose name only numbers it, with the sections of the first that has some."""
    groups: dict[str, list[tuple[Read, Named]]] = {}
    for r, n in files:
        groups.setdefault(re.sub(r"[\W_]+", "", folded(n.about)), []).append((r, n))
    out = []
    for group in groups.values():
        called = next((n.called for _r, n in group if n.numbers), group[0][1].called)
        listed = next((found for r, _n in group if (found := points(r.text, POINTS_A_TOPIC))), [])
        out.append({"title": called, "points": listed})
    return out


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
