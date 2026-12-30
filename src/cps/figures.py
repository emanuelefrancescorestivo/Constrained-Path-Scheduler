"""
The figures of a lecture, cut out of its PDF (DECISIONS.md D308): graphs, diagrams, trees, for the
games to ask about. Found by rules from what the page is made of, with no model. And what the lecture
says, as it is printed: its definitions, its theorems, its slides (D327; `cps.statements` finds them).

PDFium (`pypdfium2`, in the `web` extra; the owner approved it on 2026-12-23) says what a page
draws: lines, shapes, pictures, and where each piece of text is. Marks near one another are one
figure; what is on many pages is the template; a frame, a table's grid and a boxed paragraph are
left out. Each figure is drawn again from the page, larger and sharp, kept as a PNG of few colours,
with the words written in it and where they are, and what the page calls it.

**Apart from the server.** PDFium is a large C++ library reading a file somebody else made, and it
is not made for threads. So `cut` runs this module as a program of its own (`python -m
cps.figures`), one at a time, with a limit on its time and memory: a file that breaks it gives no
figures, and the server goes on.

Rejected: PyMuPDF (its licence, AGPL, would bind the whole app), the pictures embedded in the file
alone (a graph is usually drawn, not embedded), a model to find them (a cost for every page).
"""

from __future__ import annotations

import base64
import collections
import contextlib
import ctypes
import itertools
import json
import re
import struct
import subprocess
import sys
import threading
import zlib
from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from . import pdftext
from . import statements as _statements

RULES = 6  # raised when the rules find more or less: a file cut by the ones before is cut again (D327)
MOST = 40  # figures of one file
LOST_MOST = 0.004  # of a statement's ink that setting it again may leave behind: specks at the edges
SET_WIDE = 780  # pixels of a statement set again for a phone, two and a half to each of its points
SMALL = 38  # sizes of its letters across a cut: more, and on a phone they are under nine pixels
READABLE = 8  # statements and slides of a file with which the small ones are left out
ENOUGH = 15  # figures and statements of a file with which its slides are not needed
PAGES_MOST = 150
SECONDS = 40.0  # one file's reading, then it is given up
MEMORY = 1_500 * 1024 * 1024  # bytes, where the system can hold a program to them
WIDE = 900  # pixels of a figure's longer side
WEIGHT = 180 * 1024  # bytes of a figure; a photograph beyond it is made smaller, then left out
CAPTION_MOST = 90
LABELS_LEAST = 3  # words written in a figure, for one of them to be hidden and asked
BUILDS = 2  # pages over which a slide builds up: two graphs alike farther apart are two (AUDIT 279)
SHADES_MOST = 20  # colours of most of a picture: more, and with no words in it, it is a photograph
LOOKED_AT = 300  # points of a picture's longer side, to look for what is drawn in it (AUDIT 293)
EDGE = 20  # of 255: how much a colour changes from one point to the next, where something is drawn
LONG = 0.35  # of a picture's side: a straight line of it is an axis, a frame or a rule, and no drawing
SHAPE = 0.15  # of a picture's sides: the least a line that is a drawing goes, both ways
PROSE = 4  # words of a line that is a sentence's, and no part's name
STROKES = 25  # small strokes, each unlike the others, that are somebody's handwriting
COVERS = 2  # first slides of a deck of `DECK` or more, dressed with a picture that shows nothing of it
DECK = 10


@dataclass(frozen=True)
class Figure:
    """One figure: its page (from 1), what the page calls it ("" when nothing does), the words
    written in it with their place, in thousandths of its width and height, and its picture.

    D327: a statement ("said") or a slide ("slide") is kept the same way: its words are those that can be
    hidden, one written in several places as many times; its caption a theorem's name, a slide's title."""

    page: int
    caption: str
    labels: tuple[tuple[str, int, int, int, int], ...]
    width: int
    height: int
    png: bytes
    kind: str = "figure"


_ONE_AT_A_TIME = threading.Lock()


def cut(data: bytes, *, seconds: float = SECONDS) -> list[Figure] | None:
    """The figures of a PDF, perhaps none; None when it could not be read or took too long, which
    another time may go better (AUDIT 250)."""
    if b"%PDF-" not in data[:1024]:
        return []
    with _ONE_AT_A_TIME:
        try:
            done = subprocess.run(
                [sys.executable, "-m", "cps.figures"], input=data, capture_output=True, timeout=seconds
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
    if done.returncode != 0:
        return None
    try:
        found = json.loads(done.stdout)
    except ValueError:
        return None
    return [
        Figure(
            f["page"],
            f["caption"],
            tuple((str(t), int(x), int(y), int(w), int(h)) for t, x, y, w, h in f["labels"]),
            f["width"],
            f["height"],
            base64.b64decode(f["png"]),
            str(f["kind"]),
        )
        for f in found
    ]


# -- a picture kept small ----------------------------------------------------------------------------


def png(pixels: np.ndarray) -> bytes:
    """An RGB picture as a PNG of at most 256 colours: as many levels of each as fit. A graph has a
    few colours and their blends, so it loses nothing one sees; a photograph loses some."""
    height, width = pixels.shape[:2]
    levels = 32
    for levels in (32, 16, 10, 6):  # six levels of three colours are 216: always enough
        codes = np.rint(pixels.astype(np.float32) * ((levels - 1) / 255)).astype(np.int64)
        single = codes[..., 0] * levels * levels + codes[..., 1] * levels + codes[..., 2]
        used, places = np.unique(single, return_inverse=True)
        if len(used) <= 256:
            break
    palette = np.stack([used // (levels * levels), used // levels % levels, used % levels], axis=1)
    palette = np.rint(palette * (255 / (levels - 1))).astype(np.uint8)
    rows = np.zeros((height, width + 1), dtype=np.uint8)  # each row begins with its filter: none
    rows[:, 1:] = places.reshape(height, width).astype(np.uint8)

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
        + chunk(b"PLTE", palette.tobytes())
        + chunk(b"IDAT", zlib.compress(rows.tobytes(), 9))
        + chunk(b"IEND", b"")
    )


# -- the program of its own --------------------------------------------------------------------------

Box = tuple[float, float, float, float]  # left, bottom, right, top, as the page is seen, in points


@dataclass
class _Line:
    box: Box
    text: str


@dataclass
class _Title(_Line):
    lines: tuple[Box, ...] = ()  # each of its lines


@dataclass(frozen=True)
class _Mark:
    box: Box
    picture: bool = False
    frame: bool = False  # a box, a bar, a rule: what text is set in, and no drawing by itself


@dataclass
class _Cluster:
    box: list[float]
    marks: int
    picture: bool


def _upright(page: Any) -> Any:
    """A box of the page's own coordinates as it is seen: from its corner, and turned as it is."""
    left, bottom, right, top = page.get_cropbox()
    wide, high = right - left, top - bottom
    turn = page.get_rotation()

    def seen(x0: float, y0: float, x1: float, y1: float) -> Box:
        x0, x1, y0, y1 = x0 - left, x1 - left, y0 - bottom, y1 - bottom
        turned: dict[int, Box] = {
            0: (x0, y0, x1, y1),
            90: (y0, wide - x1, y1, wide - x0),
            180: (wide - x1, high - y1, wide - x0, high - y0),
            270: (high - y1, x0, high - y0, x1),
        }
        return turned[turn]

    return seen


def _is_frame(item: Any, raw: Any) -> bool:
    """Whether a path is a box, its corners round or not, or a straight rule: it runs along the sides of
    the space it takes, and never across it."""
    x, y = ctypes.c_float(), ctypes.c_float()
    count = raw.FPDFPath_CountSegments(item)
    if not 2 <= count <= 60:
        return False
    points = []
    for i in range(count):
        if not raw.FPDFPathSegment_GetPoint(raw.FPDFPath_GetPathSegment(item, i), x, y):
            return False
        points.append((x.value, y.value))
    left, right = min(p[0] for p in points), max(p[0] for p in points)
    low, top = min(p[1] for p in points), max(p[1] for p in points)
    wide, high = right - left, top - low
    if min(wide, high) < 0.02 * max(wide, high):
        return True
    turn = min(0.12 * max(wide, high), 0.5 * min(wide, high) + 1e-6)

    def cornered(p: tuple[float, float]) -> bool:
        return min(p[0] - left, right - p[0]) <= turn and min(p[1] - low, top - p[1]) <= turn

    def along(p: tuple[float, float], q: tuple[float, float]) -> bool:
        side = min(p[0] - left, right - p[0]) <= 0.02 * wide or min(p[1] - low, top - p[1]) <= 0.02 * high
        return side and (abs(p[0] - q[0]) <= 0.02 * wide or abs(p[1] - q[1]) <= 0.02 * high)

    return all(along(p, q) or (cornered(p) and cornered(q)) for p, q in itertools.pairwise(points))


def _marks(page: Any, raw: Any) -> list[_Mark]:
    """What the page draws, each with whether it is a picture; not its ground, not a rule across it."""
    wide, high = page.get_size()
    seen = _upright(page)
    out: list[_Mark] = []
    drawn = (raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_SHADING)
    for item in page.get_objects(max_depth=6):
        if item.type not in drawn:
            continue
        try:
            box, inside = item.get_bounds(), item.container
            while inside is not None:  # a plot put into the page has coordinates of its own
                box, inside = inside.get_matrix().on_rect(*box), inside.container
            x0, y0, x1, y1 = seen(*box)
        except Exception:
            continue
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, wide), min(y1, high)
        w, h = x1 - x0, y1 - y0
        if (w <= 0 and h <= 0) or max(w, 0) * max(h, 0) > 0.8 * wide * high:
            continue
        if item.type == raw.FPDF_PAGEOBJ_PATH and h < 2 and w > 0.6 * wide:
            continue
        path = item.type == raw.FPDF_PAGEOBJ_PATH
        frame = item.type == raw.FPDF_PAGEOBJ_SHADING or (
            path and (min(w, h) < 1.6 or max(w / wide, h / high) > 0.05) and _is_frame(item, raw)
        )
        out.append(_Mark((x0, y0, x1, y1), item.type == raw.FPDF_PAGEOBJ_IMAGE, frame))
        if len(out) >= 4000:
            break
    return out


def _scanned(page: Any, raw: Any) -> bool:
    """Whether the page is a picture of a printed one, with what a machine read in it written under it, or
    unseen: a word of it may be a guess ("IfQo" for "If Q0", AUDIT 279), and where it stands too. Not a slide
    whose ground is a picture, drawn before its text, nor one with a pen's strokes over it, a picture that
    lets the page through."""
    wide, high = page.get_size()
    seen = _upright(page)
    words: list[tuple[float, float]] = []
    unseen = 0
    over: list[tuple[Any, int]] = []
    for item in page.get_objects(max_depth=2):
        try:
            if item.type == raw.FPDF_PAGEOBJ_TEXT:
                x0, y0, x1, y1 = seen(*item.get_bounds())
                words.append(((x0 + x1) / 2, (y0 + y1) / 2))
                unseen += raw.FPDFTextObj_GetTextRenderMode(item) == raw.FPDF_TEXTRENDERMODE_INVISIBLE
            elif item.type == raw.FPDF_PAGEOBJ_IMAGE and words:
                x0, y0, x1, y1 = seen(*item.get_bounds())
                if (x1 - x0) * (y1 - y0) > 0.35 * wide * high:
                    over.append((item, sum(1 for x, y in words if x0 <= x <= x1 and y0 <= y <= y1)))
        except Exception:
            continue
    if not words or unseen > 0.8 * len(words):
        return bool(words)
    for item, under in over:
        if under > 0.8 * len(words):
            try:
                drawn = item.get_bitmap(render=True).to_numpy()
            except Exception:
                continue
            if drawn.ndim < 3 or drawn.shape[2] < 4 or drawn[..., 3].mean() > 200:
                return True
    return False


def _lines(page: Any) -> list[_Line]:
    """The page's text, a line at a time; two words far apart on one line are two."""
    words = page.get_textpage()
    seen = _upright(page)
    out: list[_Line] = []
    for i in range(words.count_rects()):
        where = words.get_rect(i)
        text = " ".join(pdftext.mended(words.get_text_bounded(*where)).split())
        if not text:
            continue
        box = seen(*where)
        last = out[-1] if out else None
        if last:
            tall = max(last.box[3] - last.box[1], box[3] - box[1], 1)
            level = min(last.box[3], box[3]) - max(last.box[1], box[1]) > 0.5 * min(
                last.box[3] - last.box[1], box[3] - box[1]
            )
            gap = box[0] - last.box[2]
            if level and -0.3 * tall < gap < 0.6 * tall:
                space = " " if gap > 0.12 * tall else ""
                last.box = (last.box[0], min(last.box[1], box[1]), box[2], max(last.box[3], box[3]))
                last.text += space + text
                continue
        out.append(_Line(box, text))
    return out


_BULLET = re.compile(r"^\s*(?:[•▪■□◦‣⁃●○–—§➢➤✓]|[-*]\s)\s*")


def _readable(text: str) -> bool:
    """Whether a font said which letters it draws: some files give shapes without names."""
    odd = sum(1 for c in text if not c.isprintable() or "\ue000" <= c <= "\uf8ff" or c == "\ufffd")
    return odd == 0 and not re.search(r"[A-Za-zÀ-ÿ][#<>=~\\^{}|][A-Za-zÀ-ÿ]", text)


def _said(text: str) -> str:
    """A line without its numbers, to know a foot of the page again on the next one."""
    bare = re.sub(r"\d+", "", text).strip()
    return bare if len(bare) >= 4 else text


def _together(marks: list[_Mark], gap: float) -> list[_Cluster]:
    """Marks near one another, as one thing."""
    items = [_Cluster(list(m.box), 1, m.picture) for m in marks]
    moved = True
    while moved:
        moved = False
        out: list[_Cluster] = []
        for m in items:
            for o in out:
                a, b = m.box, o.box
                if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                    o.box = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    o.marks += m.marks
                    o.picture = o.picture or m.picture
                    moved = True
                    break
            else:
                out.append(m)
        items = out
    return items


def _place(box: Box) -> tuple[int, ...]:
    return tuple(round(v / 4) for v in box)


_CALLED = re.compile(
    r"^\s*(?:fig(?:ure|ura|\.)?|abb(?:ildung|\.)?|schéma|table|tableau)\s*"
    r"(?:\d[\d.\-–\s]*|[IVX]+\b[.\-–\s]*)?[:.–—-]?\s*",
    re.I,
)
_LETTERS = re.compile(r"[^\W\d_]")
# Words on a figure that name no part of it: small ones, and pieces of a formula or of the text around it.
_NO_LABEL = re.compile(
    r"^(?:an?|and|as|at|by|for|from|if|in|is|of|on|or|so|the|to|with|et|ou|de|du|des|le|la|les|un|une|en|si|"
    r"il|lo|i|gli|di|da|e|o|con|per|se|el|los|las|y|que)$|[∈=<>≤≥→]|^(?:\w,\s*)+\w$|"
    r"^(?:example|exemple|esempio|ejemplo|remark|remarque|proof|preuve|exercise|exercice)\b",
    re.I,
)


def _is_caption(text: str) -> bool:
    return bool(re.match(r"\s*(?:fig(?:ure|ura|\.)|abb(?:ildung|\.)|table(?:au)?)\s*\d", text, re.I))


def _parts(row: _statements.Row) -> list[_statements.Row]:
    """A line's texts, set far apart: a title, and the name of the course at the page's other side."""
    out: list[_statements.Row] = []
    for s in row.signs:
        if out and s.box[0] - out[-1].signs[-1].box[2] < 2.5 * max(s.size, 1):
            out[-1].signs.append(s)
        else:
            out.append(_statements.Row(row.base, [s]))
    return out


# AUDIT 302: how a title says it goes on over several slides: "(2)", "(1/3)", "2/3", "(cont'd)", "(suite)".
# After a word, or "SO(3)" and "f(2)" would lose theirs; no "(I)" nor "(V)", a current's and a voltage's.
_ONE_OF = re.compile(
    r"(?<=[^\W\d_]{3})\s+(?:\(\s*(?:\d{1,2}(?:\s*/\s*\d{1,2})?|II|III|IV|VI{1,3}|IX|ii|iii|iv|vi{1,3}|ix|"
    r"(?i:(?:cont|ctd|continu\w*|suite|suite et fin|segue|seguito|sigue|fin)[.'’]?d?\.?|"
    r"(?:part|parte|partie|pt\.?)\s*(?:\d{1,2}|[ivx]{1,4})))\s*\)|\d{1,2}\s?/\s?\d{1,2})$"
)


def _left_open(text: str) -> bool:
    """Whether a bracket is open at its end: a line cut from a sentence, or a title from its second line."""
    deep = 0
    for ch in text:
        if ch == "(":
            deep += 1
        elif deep and ch in ")]}":  # "(0, 1]" is whole
            deep -= 1
    return deep > 0


def _title(rows: Sequence[_statements.Row], high: float, common: Collection[str] = ()) -> _Title | None:
    """The page's title: the first line of its top set nearly as large as anything there, and the lines that
    go on with it. By the letters' size: by a line's height, one with an index or a sum in it passed for the
    title (AUDIT 279). Not the head every page has (`common`), nor a sentence of the text; and without the
    count of its own slides (AUDIT 302), or a slide would be asked among its own next ones."""
    top: list[tuple[float, _statements.Row]] = []
    for row in rows:
        for part in _parts(row) if row.base > 0.68 * high else ():
            sizes = sorted(s.size for s in part.signs if s.style != "m" and s.text.isalpha())
            if len(sizes) >= 4 and not _BULLET.match(part.text) and _bare(part.text) not in common:
                top.append((sizes[len(sizes) // 2], part))
    if not top:
        return None
    largest = max(size for size, _part in top)
    at = next(k for k, (size, _part) in enumerate(top) if size >= 0.78 * largest)
    size = top[at][0]
    kept = [top[at][1]]
    for of, part in top[at + 1 :]:
        a, b = kept[-1].box, part.box
        if not (0.96 * size <= of <= 1.04 * size and 0 < kept[-1].base - part.base < 1.45 * size):
            break
        if a[0] >= b[2] or b[0] >= a[2]:
            break
        kept.append(part)
    boxes = tuple(r.box for r in kept)
    text = " ".join(" ".join(r.text.replace("\u00ad", "") for r in kept).split())
    for sign, over in (("ˆ", "\u0302"), ("˜", "\u0303"), ("¯", "\u0304")):
        text = re.sub(rf"([^\W\d_])\s?{sign}", rf"\1{over}", text)  # "p" and a hat beside it
    of_text = size <= 1.04 * _statements.size([r for r in rows if r.signs]) and (
        len(text) > CAPTION_MOST or text[:1].islower() or text.endswith((".", ",", ":", ";"))
    )
    text = _ONE_OF.sub("", text) or text
    return None if len(kept) > 3 or of_text or _left_open(text) else _Title(_around(boxes), text, boxes)


def _bare(text: str) -> str:
    """A line's letters alone, to know the same one on another page."""
    return "".join(ch for ch in text if ch.isalpha()).casefold()


def _heads(pages: Sequence[Sequence[_statements.Row]], high: Sequence[float]) -> set[str]:
    """The heads of a document's pages, which are no title of any: on most of them, or with the page's own
    number ("34  2. Statistical Learning"). A title may be on several slides, and count them ("Quiz 3",
    "Heuristics (2)"): a page's number is one of a count that runs through the document (AUDIT 302)."""
    seen: collections.Counter[str] = collections.Counter()
    numbered: collections.Counter[tuple[str, int]] = collections.Counter()
    count: collections.Counter[int] = collections.Counter()
    for i, rows in enumerate(pages):
        top = [p.text for r in rows if r.base > 0.68 * high[i] for p in _parts(r)]
        seen.update({_bare(t) for t in top})
        here = {(_bare(t), int(n) - i) for t in top for n in re.findall(r"\d{1,4}", t)}
        numbered.update(here)
        count.update({far for _b, far in here})
    most = 0.6 * len(pages)
    often = {b for b, n in seen.items() if n > max(3, most)}
    return (often | {b for (b, far), n in numbered.items() if n >= 3 and count[far] > most}) - {""}


def _around(boxes: Sequence[Box]) -> Box:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def _part_of(line: _Line, title: _Line | None) -> bool:
    """Whether a line of the page is one of its title's."""
    if title is None:
        return False
    x, y = (line.box[0] + line.box[2]) / 2, (line.box[1] + line.box[3]) / 2
    return title.box[0] - 2 <= x <= title.box[2] + 2 and title.box[1] - 1 <= y <= title.box[3] + 1


def _named(
    figure: Box, lines: list[_Line], title: _Line | None, high: float, slide: bool
) -> tuple[str, bool]:
    """What the page calls the figure: its caption, just under or over it, or on a slide its title; and
    whether it is its caption. Nothing when those words stand inside the figure, where they would give the
    answer away, nor when a title says only what kind of slide it is (AUDIT 293)."""
    for line in lines:
        near = (
            -0.02 * high < figure[1] - line.box[3] < 0.1 * high or 0 <= line.box[1] - figure[3] < 0.08 * high
        )
        if near and _is_caption(line.text):
            said = _CALLED.sub("", line.text, count=1).strip()
            if len(_LETTERS.findall(said)) >= 6:
                return _short(said), True
    if slide and title and not _names_nothing(title.text):
        over = title.box[1] + 0.25 * (
            title.box[3] - title.box[1]
        )  # its letters stand higher than their boxes
        if over >= figure[3] - 1 or title.box[0] >= figure[2] or title.box[2] <= figure[0]:
            return _short(title.text), False
    return "", False


def _short(text: str) -> str:
    """The words as a question can use them; none when the file does not give them whole, nor when they go on
    from others ("consider a second, green filter"), but for one that a letter starts ("k-means")."""
    if not _readable(text) or re.match(r"\s*(?:\(|[^\W\d_A-Z](?<![^a-zà-ÿ])(?!\W?[-–]))", text):
        return ""
    text = " ".join(text.split()).strip(" .:;–—-")
    if len(text) <= CAPTION_MOST:
        return text
    cut_at = text.rfind(" ", 0, CAPTION_MOST - 1)
    return text[: cut_at if cut_at > 40 else CAPTION_MOST - 1].rstrip(" ,;:") + "…"


def _labels(figure: Box, lines: list[_Line]) -> list[tuple[str, int, int, int, int]]:
    """The words written in the figure that name a part of it: short, with letters, each once."""
    left, bottom, right, top = figure
    w, h = right - left, top - bottom
    found: list[tuple[str, int, int, int, int]] = []
    said = collections.Counter(x.text.casefold() for x in lines if _within(x.box, figure))
    for line in lines:
        x0, y0, x1, y1 = line.box
        text = line.text.strip(" .,:;")
        if not _within(line.box, figure) or said[line.text.casefold()] > 1:
            continue
        if not 2 <= len(text) <= 28 or len(text.split()) > 4 or len(_LETTERS.findall(text)) < 2:
            continue
        if not _readable(text) or _BULLET.match(line.text) or _NO_LABEL.search(text):
            continue
        if (x1 - x0) * (y1 - y0) > 0.08 * w * h:
            continue
        found.append(
            (
                text,
                round((x0 - left) / w * 1000),
                round((top - y1) / h * 1000),
                round((x1 - x0) / w * 1000),
                round((y1 - y0) / h * 1000),
            )
        )
    return found[:24]


def _within(inner: Box, outer: Box) -> bool:
    return inner[0] >= outer[0] and inner[2] <= outer[2] and inner[1] >= outer[1] and inner[3] <= outer[3]


def _beside(line: _Line, figure: list[float], lines: list[_Line], wide: float, high: float) -> bool:
    """Whether a line just outside the marks is one of the figure's own words, an axis's or a part's
    name: short, level with the figure or under its middle, or alone right beside it; not a bullet
    or a paragraph of the text next to it."""
    x0, y0, x1, y1 = line.box
    if len(line.text.split()) > 6 or _BULLET.match(line.text) or x1 - x0 > 0.7 * (figure[2] - figure[0]):
        return False
    across, down = (x0 + x1) / 2, (y0 + y1) / 2
    level = figure[1] - 0.09 * high < down < figure[3] + 0.03 * high
    if figure[0] - 0.03 * wide < across < figure[2] + 0.03 * wide:
        return level
    touching = x0 < figure[2] + 0.03 * wide and x1 > figure[0] - 0.03 * wide
    tall = max(y1 - y0, 1)
    paragraph = any(
        o is not line and abs(o.box[0] - x0) < 4 and abs(o.box[1] - y0) < 2.5 * tall for o in lines
    )
    return level and touching and not paragraph


def _a_table(inside: list[_Line]) -> bool:
    """Whether the words stand in rows and columns, as a table's do."""
    if len(inside) < 6:
        return False
    rows = collections.Counter(round((x.box[1] + x.box[3]) / 2 / 5) for x in inside)
    columns = collections.Counter(round(x.box[0] / 6) for x in inside)
    middles = collections.Counter(round((x.box[0] + x.box[2]) / 2 / 6) for x in inside)
    set_out = sum(
        1
        for x in inside
        if rows[round((x.box[1] + x.box[3]) / 2 / 5)] >= 2
        and max(columns[round(x.box[0] / 6)], middles[round((x.box[0] + x.box[2]) / 2 / 6)]) >= 3
    )
    return set_out >= 0.6 * len(inside)


def _a_drawing(marks: Sequence[_Mark], box: Box) -> bool:
    """Whether something is drawn there, and not only boxes for the text to stand in: a line that is no side
    of a box, a rule from top to bottom inside, three boxes, or many small marks. An empty frame to fill in
    during the lecture, or a theorem in its box, was asked as a figure (AUDIT 279)."""
    wide, high = box[2] - box[0], box[3] - box[1]
    boxes: list[Box] = []
    small = 0
    for m in marks:
        x0, y0, x1, y1 = m.box
        w, h = x1 - x0, y1 - y0
        if m.picture or (not m.frame and max(w / wide, h / high) > 0.05):
            return True
        if not m.frame:
            small += 1
        elif w < 1.6 and h > 0.15 * high and x0 > box[0] + 0.02 * wide and x1 < box[2] - 0.02 * wide:
            return True
        elif w > 3 and h > 3 and w < 0.62 * wide:
            boxes.append(m.box)
    apart: list[Box] = []  # a box and its heading, one on the other, are one
    for b in sorted(boxes, key=lambda b: (b[0], -b[3])):
        if not any(abs(a[0] - b[0]) < 3 and abs(a[2] - b[2]) < 3 and b[3] > a[1] - 4 for a in apart):
            apart.append(b)
    return len(apart) >= 3 or small >= 12


def _a_listing(inside: Sequence[_Line]) -> bool:
    """Whether the words in a box are a drawing's or an algorithm's: short lines, standing here and there or
    set in by steps, and not a text from one edge."""
    told = [x for x in inside if len(_LETTERS.findall(x.text)) >= 4]
    short = sum(1 for x in told if len(x.text.split()) <= 8 and not x.text.rstrip().endswith((".", ",")))
    return len(told) >= 5 and short >= 0.8 * len(told) and len({round(x.box[0] / 4) for x in told}) >= 3


def _prose(inside: Sequence[_Line]) -> bool:
    """Whether what stands there is mostly sentences: a theorem in its box, a definition with a pen's
    highlights over it, a list (AUDIT 293). A graph's words are its axes' and its parts' names."""
    told = [len(x.text.split()) for x in inside if len(_LETTERS.findall(x.text)) >= 4]
    long = [n for n in told if n >= PROSE]
    return sum(long) >= 12 and (len(long) >= 2 or sum(long) > 0.6 * sum(told)) and len(told) - len(long) < 6


def _handwritten(marks: Sequence[_Mark], box: Box) -> bool:
    """Whether a pen went over it: many small strokes, each unlike the others, where a graph's points are all
    alike and a diagram's parts nearly so."""
    side = 0.12 * max(box[2] - box[0], box[3] - box[1])
    small = [
        (round(m.box[2] - m.box[0]), round(m.box[3] - m.box[1]))
        for m in marks
        if not m.picture and not m.frame and max(m.box[2] - m.box[0], m.box[3] - m.box[1]) < side
    ]
    return len(small) >= STROKES and len(set(small)) > 0.55 * len(small)


def _outlines(pixels: np.ndarray, box: Box, lines: Sequence[_Line], pictures: Sequence[_Mark]) -> np.ndarray:
    """Where the colours of a picture change, `LOOKED_AT` points along its longer side: its lines, and the
    sides of what is filled; not where a line of text stands, nor along the sides of the `pictures` put
    there, which are no lines of theirs."""
    v = pixels.astype(np.int16)
    edges = np.zeros(v.shape[:2], dtype=bool)
    edges[:, 1:] |= np.abs(np.diff(v, axis=1)).max(axis=2) > EDGE
    edges[1:, :] |= np.abs(np.diff(v, axis=0)).max(axis=2) > EDGE
    high, wide = v.shape[0], v.shape[1]

    def clear(x0: float, y0: float, x1: float, y1: float) -> None:
        left, right = ((x - box[0]) / (box[2] - box[0]) * wide for x in (x0, x1))
        top, low = ((box[3] - y) / (box[3] - box[1]) * high for y in (y1, y0))
        if right > 0 and low > 0:
            edges[max(int(top), 0) : int(low) + 1, max(int(left), 0) : int(right) + 1] = False

    for line in lines:
        x0, y0, x1, y1 = line.box
        about = 0.35 * (y1 - y0)
        clear(x0 - about, y0 - about, x1 + about, y1 + about)
    near = 0.008 * max(box[2] - box[0], box[3] - box[1])
    for x0, y0, x1, y1 in (m.box for m in pictures):
        for x in (x0, x1):
            clear(x - near, y0, x + near, y1)
        for y in (y0, y1):
            clear(x0, y - near, x1, y + near)
    step = max(1, -(-max(high, wide) // LOOKED_AT))
    rows = np.logical_or.reduceat(edges, np.arange(0, high, step), axis=0)
    return np.logical_or.reduceat(rows, np.arange(0, wide, step), axis=1)


def _runs(edges: np.ndarray) -> list[list[tuple[int, int]]]:
    """The stretches of each row that are lines, from where to where."""
    steps = np.diff(np.pad(edges.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    out: list[list[tuple[int, int]]] = [[] for _ in range(edges.shape[0])]
    for (row, a), (_row, b) in zip(np.argwhere(steps == 1), np.argwhere(steps == -1), strict=True):
        out[int(row)].append((int(a), int(b)))
    return out


def _dashed(runs: Sequence[tuple[int, int]], least: float) -> tuple[int, int] | None:
    """Where a row is a line of dashes, its gaps small: from where to where."""
    first = last = -1
    pieces = 0
    for a, b in [*runs, (10**6, 10**6)]:
        if pieces and a - last <= 5 and b - a <= 0.3 * least:
            last, pieces = b, pieces + 1
            continue
        if pieces >= 8 and last - first >= least:
            return first, last
        first, last, pieces = a, b, 1
    return None


def _wider(row: np.ndarray) -> np.ndarray:
    """A row with each of its points a point wider on both sides."""
    out = row.copy()
    out[1:] |= row[:-1]
    out[:-1] |= row[1:]
    return out


def _unruled(edges: np.ndarray) -> tuple[np.ndarray, bool]:
    """The outlines without their long straight lines, a frame's, a table's, an axis's, but where another
    line crosses them; and whether there were both, across and down, inside the picture and not at its sides,
    as a graph's axes are. A line of dashes with nothing beside it is one too: the frame a teacher leaves
    empty, to fill in."""
    left = edges.copy()
    both = []
    for turned in (False, True):
        seen = edges.T if turned else edges
        out = left.T if turned else left
        high, wide = seen.shape
        lines = []
        for row, runs in enumerate(_runs(seen)):
            long = [(row, a, b) for a, b in runs if b - a >= LONG * wide]
            lines += long
            if not long and (at := _dashed(runs, LONG * wide)):
                a, b = at
                beside = [seen[r, a:b].mean() for r in (row - 4, row + 4) if 0 <= r < high]
                if max(beside, default=0) < 0.15:
                    lines.append((row, a, b))
        both.append(any(0.04 * high < row < 0.96 * high - 1 for row, _a, _b in lines))
        for row, a, b in lines:
            crossed = _wider(seen[max(row - 2, 0), a:b]) & _wider(seen[min(row + 2, high - 1), a:b])
            out[max(row - 1, 0) : row + 2, a:b] &= crossed
    return left, all(both)


def _a_shape(edges: np.ndarray) -> bool:
    """Whether what is left is a drawing's: one line of it, or lines that meet, going `SHAPE` of the picture
    both ways, or right across it. Letters, points and the ticks of an axis do not."""
    high, wide = edges.shape
    grown = edges.copy()  # lines a point apart meet
    grown[1:] |= edges[:-1]
    grown[:, 1:] |= grown[:, :-1].copy()
    waiting = grown
    for y, x in np.argwhere(grown):
        if not waiting[y, x]:
            continue
        waiting[y, x] = False
        line = [(int(y), int(x))]
        x0 = x1 = int(x)
        y0 = y1 = int(y)
        while line:
            a, b = line.pop()
            x0, x1, y0, y1 = min(x0, b), max(x1, b), min(y0, a), max(y1, a)
            for c in range(max(a - 1, 0), min(a + 2, high)):
                for d in range(max(b - 1, 0), min(b + 2, wide)):
                    if waiting[c, d]:
                        waiting[c, d] = False
                        line.append((c, d))
        w, h = (x1 - x0) / wide, (y1 - y0) / high
        if min(w, h) >= SHAPE or (w >= 0.45 and h >= 0.07):
            return True
    return False


def _points(marks: Sequence[_Mark], box: Box) -> bool:
    """Whether many marks of one size stand all over it: the points of a graph."""
    side = 0.05 * max(box[2] - box[0], box[3] - box[1])
    of = collections.defaultdict(set)
    for m in marks:
        w, h = m.box[2] - m.box[0], m.box[3] - m.box[1]
        if not m.picture and max(w, h) < side and min(w, h) > 0.4 * max(w, h):
            of[round(w), round(h)].add((round(m.box[0] / 6), round(m.box[1] / 6)))
    return any(len(at) >= 10 and len({y for _x, y in at}) >= 6 for at in of.values())


# The words of a slide's title that say only what kind of slide it is, in English, French, Italian and
# Spanish, with the small ones between them: "Example 3", "Rappel de cours", "The main ideas".
_NO_NAMES = frozenset(
    """
    an the of and to in for on this our your more some other very last next first new short quick bit main
    what which why how is are do does we it here there about all things thing say said know now new
    un une le la les des du de et en ce cette nos plus autre autres
    qu est que quoi quel quelle quels quelles pourquoi comment qui sont on y a t il où neuf nouveau
    che cosa come perché quale quali è sono si fa qui nuovo nuovi novità
    qué cómo por cuál cuáles es son hay nuevo nuevos
    uno il lo gli di del della dei per altri altro el los las una unos otros y
    example examples exemple exemples esempio esempi ejemplo ejemplos
    definition definitions définition définitions definizione definizioni definición definiciones
    theorem theorems théorème théorèmes teorema teoremi teoremas lemma lemmas lemme lemmes lema
    proof proofs preuve preuves démonstration dimostrazione dimostrazioni demostración
    property properties propriété propriétés proprietà propiedad propiedades
    remark remarks remarque remarques osservazione osservazioni observación observaciones
    note notes nota notas exercise exercises exercice exercices esercizio esercizi ejercicio ejercicios
    solution solutions soluzione soluzioni solución soluciones corrigé corrigés
    problem problems problème problèmes problema problemi problemas
    outline plan agenda overview content contents sommaire indice índice summary résumé riassunto resumen
    recap reminder reminders rappel rappels richiamo richiami riepilogo repaso review
    introduction introduzione introducción conclusion conclusions conclusione conclusioni conclusión
    motivation motivations motivazione motivazioni motivación history histoire storia historia
    goal goals objective objectives objectif objectifs obiettivo obiettivi objetivo objetivos
    question questions domanda domande pregunta preguntas quiz idea ideas idée idées idee
    general generally général générale generale result results résultat résultats risultato risultati
    resultado resultados topic topics sujet sujets thème thèmes argomento argomenti tema temi temas
    continued input inputs output outputs entrée entrées sortie sorties data données dati datos
    element elements resource resources lecture lectures course cours corso curso session séance class classe
    lezione lección clase part partie parte chapter chapitre capitolo capítulo section time today aujourd hui
    oggi hoy thank thanks you merci grazie gracias try it yourself reference references référence références
    """.split()  # noqa: SIM905
)
# What a title begins with that says what its slide is for in the lecture, whatever comes after.
_NO_NAME = re.compile(
    r"(?:recap|last (?:time|lecture|week)|next|preview|teaser|review|rappel|richiam[io]|repaso|riepilogo)\b",
    re.IGNORECASE,
)


def _names_nothing(title: str) -> bool:
    """Whether a slide's title says nothing of what is drawn on it (AUDIT 293)."""
    words = re.findall(r"[^\W\d_]+", title.casefold())
    return bool(_NO_NAME.match(title.strip())) or all(len(w) == 1 or w in _NO_NAMES for w in words)


def _colours(pixels: np.ndarray) -> np.ndarray:
    """How many points of a picture are of each colour in it, of sixteen levels of red, green and blue."""
    small = pixels[::3, ::3].reshape(-1, 3).astype(np.int32) // 16
    return np.unique(small[:, 0] * 256 + small[:, 1] * 16 + small[:, 2], return_counts=True)[1]


def _shades(pixels: np.ndarray) -> int:
    """How many colours most of the picture is made of: a graph has a few, a photograph dozens."""
    counts = _colours(pixels)
    share = np.cumsum(np.sort(counts)[::-1]) / counts.sum()
    return int(np.searchsorted(share, 0.95)) + 1


def _a_photograph(pixels: np.ndarray) -> bool:
    """Whether a picture is of more colours than a graph, or, black and white, has no ground most of it is."""
    counts = _colours(pixels)
    return _shades(pixels) > SHADES_MOST or (len(counts) > 9 and counts.max() < 0.3 * counts.sum())


def _seen(pixels: np.ndarray, box: Box, lines: Sequence[_Line], marks: Sequence[_Mark]) -> tuple[bool, bool]:
    """Whether something is seen to be drawn there, and whether it is a graph or a diagram, which shows what
    its slide's title says (AUDIT 293). A picture put on the slide is one when it has axes and is no
    photograph: the others, a statue, a robot, a tick, dress it."""
    put = [m for m in marks if m.picture]
    left, ruled = _unruled(_outlines(pixels, box, lines, put))
    if not _a_shape(left) and not _points(marks, box):
        return False, False
    share = sum((m.box[2] - m.box[0]) * (m.box[3] - m.box[1]) for m in put)
    mostly = share > 0.4 * (box[2] - box[0]) * (box[3] - box[1])
    return True, not mostly or (ruled and not _a_photograph(pixels))


def _draw(page: Any, box: Box, side: int) -> np.ndarray:
    wide, high = page.get_size()
    x0, y0, x1, y1 = box
    scale = min(side / max(x1 - x0, y1 - y0, 1), 5.0)
    drawn = page.render(scale=scale, crop=(x0, y0, wide - x1, high - y1), rev_byteorder=True)
    return np.array(drawn.to_numpy()[..., :3])


def _worth_it(pixels: np.ndarray) -> bool:
    """Whether something is drawn: not a blank box, nor one full of a single colour."""
    small = pixels[::4, ::4].reshape(-1, 3).astype(np.int32)
    codes = (small[:, 0] // 16) * 256 + (small[:, 1] // 16) * 16 + small[:, 2] // 16
    _used, counts = np.unique(codes, return_counts=True)
    ground = counts.max() / len(codes)
    return bool(len(counts) >= 3 and 0.15 < ground < 0.985)


def _look(pixels: np.ndarray) -> np.ndarray:
    """The figure as 24 by 24 greys, to tell one from the same one a step further."""
    grey = pixels.mean(axis=2)
    rows = np.linspace(0, grey.shape[0], 25).astype(int)
    cols = np.linspace(0, grey.shape[1], 25).astype(int)
    return np.array(
        [
            [
                grey[rows[i] : max(rows[i + 1], rows[i] + 1), cols[j] : max(cols[j + 1], cols[j] + 1)].mean()
                for j in range(24)
            ]
            for i in range(24)
        ]
    )


def find(data: bytes) -> list[Figure]:
    """The figures of a PDF, read in this very process (`cut` runs it apart)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    book = pdfium.PdfDocument(data)
    count = min(len(book), PAGES_MOST)
    drawn = [_marks(book[i], raw) for i in range(count)]
    # What stands in the same place on many pages is the template's: a logo, a bar, a frame.
    often = collections.Counter(place for marks in drawn for place in {_place(m.box) for m in marks})
    most = max(2, 0.25 * count)
    texts = [_lines(book[i]) for i in range(count)]
    said = [
        _statements.rows(_statements.signs(page, raw, _upright(page)))
        for page in map(book.get_page, range(count))
    ]
    repeated = collections.Counter(said for lines in texts for said in {_said(x.text) for x in lines})
    common = _heads(said, [book[i].get_size()[1] for i in range(count)])
    out: list[tuple[Figure, np.ndarray]] = []
    for i in range(count):
        marks = [m for m in drawn[i] if often[_place(m.box)] <= most]
        if not marks:
            continue
        page = book[i]
        wide, high = page.get_size()
        title = _title(said[i], high, common)
        # The line at the foot of every slide is no word of the figure's.
        lines = [x for x in texts[i] if _part_of(x, title) or repeated[_said(x.text)] <= max(3, most)]
        for c in _together(marks, 0.02 * wide):
            x0, y0, x1, y1 = c.box
            w, h = (x1 - x0) / wide, (y1 - y0) / high
            if w * h < 0.045 or w < 0.14 or h < 0.12 or (not c.picture and c.marks < 5):
                continue
            inside = [x for x in lines if x.box[0] < x1 and x.box[2] > x0 and x.box[1] < y1 and x.box[3] > y0]
            words = sum(len(x.text.split()) for x in inside)
            if words > max(40, 0 if c.picture else c.marks * 1.5) or _a_table(inside):
                continue  # a boxed paragraph, a page of text over a picture, a table
            held = [m for m in marks if _within(m.box, (x0, y0, x1, y1))]
            if not _a_drawing(held, (x0, y0, x1, y1)) and not _a_listing(inside):
                continue
            for x in lines:
                if (
                    not _part_of(x, title)
                    and not _is_caption(x.text)
                    and _beside(x, c.box, lines, wide, high)
                ):
                    x0, y0 = min(x0, x.box[0]), min(y0, x.box[1])
                    x1, y1 = max(x1, x.box[2]), max(y1, x.box[3])
            box = (max(x0 - 4, 0), max(y0 - 4, 0), min(x1 + 4, wide), min(y1 + 4, high))
            named, captioned = _named(box, lines, title, high, slide=wide > high)
            labels = tuple(_labels(box, lines))
            cover = i < COVERS and count >= DECK and wide > high and not captioned
            if cover or (not named and len(labels) < LABELS_LEAST):
                continue  # what a cover is dressed with (AUDIT 293); nothing to ask about it
            pixels = _draw(page, box, WIDE)
            if not _worth_it(pixels) or (len(labels) < LABELS_LEAST and _shades(pixels) > SHADES_MOST):
                continue  # a blank box; a photograph, a cover, a page of logos
            if not captioned and not _a_listing(inside):
                held = [m for m in marks if _within(m.box, (x0 - 1, y0 - 1, x1 + 1, y1 + 1))]
                if _prose(inside) or _handwritten(held, box):
                    continue
                shape, graph = _seen(pixels, box, texts[i], held)
                named = named if graph else ""
                if not shape or (not named and len(labels) < LABELS_LEAST):
                    continue
            picture = png(pixels)
            if len(picture) > WEIGHT:
                pixels = _draw(page, box, WIDE * 3 // 5)
                picture = png(pixels)
            if len(picture) > WEIGHT:
                continue
            made = Figure(i + 1, named, labels, pixels.shape[1], pixels.shape[0], picture)
            look = _look(pixels)
            # A slide that builds up shows a figure again with one more part: the last one is kept.
            again = next(
                (
                    k
                    for k in range(len(out) - 1, max(-1, len(out) - 4), -1)
                    if made.page - out[k][0].page <= BUILDS
                    and abs(out[k][0].width / out[k][0].height - made.width / made.height) < 0.12
                    and np.abs(out[k][1] - look).mean() < 9
                ),
                None,
            )
            if again is not None:
                out[again] = (made, look)
            else:
                out.append((made, look))
    figures = [figure for figure, _picture in out[:MOST]]
    return figures + _what_it_says(book, drawn, said, common, raw, figures)


def _what_it_says(
    book: Any,
    drawn: list[list[_Mark]],
    rows: list[list[_statements.Row]],
    common: Collection[str],
    raw: Any,
    figures: list[Figure],
) -> list[Figure]:
    """D327: the lecture's own statements, each with the words to hide; and the slides of a deck that
    gives little else, with their titles, but those a figure is already asked by its title on."""
    asked = {f.page for f in figures}
    found: list[_statements.Said] = []
    slides: list[_statements.Slide] = []
    for i, marks in enumerate(drawn):
        wide, high = size = book[i].get_size()
        lines = rows[i]
        frames = [
            m.box
            for m in marks
            if not m.picture and m.box[2] - m.box[0] > 0.35 * wide and m.box[3] - m.box[1] > 20
        ]
        here = _statements.said(lines, i + 1, size, frames)
        if here and _scanned(book[i], raw):
            here = [sure for s in here if (sure := _statements.read_by_a_machine(s)) is not None]
        found += here
        title = _title(lines, high, common) if wide > high and i + 1 not in asked else None
        if title is not None and not _names_nothing(title.text):  # no slide is known by "What is new today"
            slides.append(_statements.Slide(i + 1, title.lines, title.text, tuple(lines), len(marks), size))
    kept = [("said", s) for s in _statements.spread(found)]
    if len(figures) + len(kept) < ENOUGH:
        kept += [("slide", s) for s in _statements.titled(slides)]
    out: list[Figure] = []
    small: list[Figure] = []  # statements that would be small print on a phone
    for kind, said in kept:
        page = book[said.page - 1]
        wide, high = page.get_size()
        if kind == "said" and (again := _set_again(page, said, drawn[said.page - 1])) is not None:
            out.append(again)
            continue
        x0, y0, x1, y1 = said.box
        box = (max(x0 - 6, 0), max(y0 - 5, 0), min(x1 + 6, wide), min(y1 + 5, high))
        left, top, w, h = box[0], box[3], box[2] - box[0], box[3] - box[1]
        labels = tuple(
            _label(word, (a - left) / w, (top - d) / h, (c - a) / w, (d - b) / h)
            for word, places in said.words
            for a, b, c, d in places
        )
        try:
            pixels = _draw(page, box, WIDE)
            if kind == "said":
                pixels = _edged(pixels, (top - y1 - 1) / h, (top - y0 + 1) / h)
            picture = png(pixels)
            if len(picture) > WEIGHT:
                pixels = _draw(page, box, WIDE * 3 // 5)
                picture = png(pixels)
        except ValueError:
            continue  # a page the library cannot draw costs its own pieces, not the file's
        if len(picture) <= WEIGHT:
            size_px = pixels.shape[1], pixels.shape[0]
            made = Figure(said.page, said.name, labels, *size_px, picture, kind)
            (small if kind == "said" and w > SMALL * _statements.size(said.lines) else out).append(made)
    if len(out) >= READABLE:
        return out  # enough to play with: what a phone shows small is left out
    return sorted([*out, *small], key=lambda f: f.page)


def _ground(pixels: np.ndarray) -> np.ndarray:
    """The colour a picture is on: the page's own, or a box's."""
    shades, count = np.unique(pixels[::3, ::3].reshape(-1, 3), axis=0, return_counts=True)
    return np.asarray(shades[count.argmax()])


def _edged(pixels: np.ndarray, first: float, last: float) -> np.ndarray:
    """A statement's cut, without the feet of the line above it and the heads of the one below."""
    out = pixels.copy()
    out[: max(round(first * len(out)), 0)] = out[min(round(last * len(out)), len(out)) :] = _ground(out)
    return out


def _set_again(page: Any, said: _statements.Said, marks: list[_Mark]) -> Figure | None:
    """A statement's own signs, moved into a column a phone shows large enough to read; None where the
    page has them narrow already, or draws something among them."""
    x0, y0, x1, y1 = said.box
    among = [
        m
        for m in marks
        if m.box[0] < x1 and m.box[2] > x0 and m.box[1] < y1 - 1.5 and m.box[3] > y0 + 1.5  # not the next's
    ]
    if any(m.picture for m in among):
        return None
    new = _statements.setting(said.lines, [m.box for m in among])
    if new is None or new.height > 2.4 * new.width:
        return None
    edge = 0.03 * new.width
    scale = SET_WIDE / (new.width + 2 * edge)
    wide, high = page.get_size()
    boxes = [said.box, *(p.box for p in new.pieces)]
    left, bottom = max(min(b[0] for b in boxes) - 6, 0), max(min(b[1] for b in boxes) - 6, 0)
    right, top = min(max(b[2] for b in boxes) + 6, wide), min(max(b[3] for b in boxes) + 6, high)

    def drawn(a: float, b: float, c: float, d: float, scale: float) -> np.ndarray:
        crop = (a, b, wide - c, high - d)
        return np.array(page.render(scale=scale, crop=crop, rev_byteorder=True).to_numpy()[..., :3])

    try:
        there = drawn(left, bottom, right, top, scale)
        smaller = {
            k: drawn(
                max(p.box[0] - p.beside[0], 0),
                max(p.box[1] - 0.6, 0),
                p.box[2] + p.beside[1],
                p.box[3] + 0.6,
                scale * p.scale,
            )
            for k, p in enumerate(new.pieces)
            if p.scale < 1
        }
    except ValueError:
        return None
    ground = _ground(there)  # the page's own: some set their definitions on a colour
    sheet = np.empty((round((new.height + 2 * edge) * scale), SET_WIDE, 3), dtype=np.uint8)
    sheet[:] = ground
    # What would be left behind: no sign of the page may be lost on the way (a bracket the file has no name
    # for, a root's line). What is drawn, a frame or a bar beside the text, may; so may its neighbours' ink.
    ink = np.abs(there.astype(np.int16) - ground.astype(np.int16)).max(axis=2) > 90
    ink[: max(round((top - y1 - 1.2) * scale), 0)] = False
    ink[max(round((top - y0 + 1.2) * scale), 0) :] = False
    whole = int(ink.sum())
    for a, b, c, d in (m.box for m in among):
        edges = ((a, b, a, d), (c, b, c, d), (a, b, c, b), (a, d, c, d))
        for e, f, g, k in ((a, b, c, d),) if c - a <= 8 or _statements.bar((a, b, c, d)) else edges:
            ink[
                max(round((top - k - 1.5) * scale), 0) : max(round((top - f + 1.5) * scale), 0),
                max(round((e - 1.5 - left) * scale), 0) : max(round((g + 1.5 - left) * scale), 0),
            ] = False
    for n, piece in enumerate(new.pieces):
        a, b, c, d = piece.box
        before, after = piece.beside
        across = slice(max(round((a - before - left) * scale), 0), max(round((c + after - left) * scale), 0))
        down = slice(max(round((top - d - 0.6) * scale), 0), max(round((top - b + 0.6) * scale), 0))
        part = smaller.get(n, there[down, across])
        ink[down, across] = False
        at_y = max(round((piece.top - 0.6 * piece.scale + edge) * scale), 0)
        at_x = max(round((piece.left - before * piece.scale + edge) * scale), 0)
        part = part[: sheet.shape[0] - at_y, : sheet.shape[1] - at_x]
        here = sheet[at_y : at_y + part.shape[0], at_x : at_x + part.shape[1]]
        np.minimum(here, part, out=here)  # two pieces' edges may touch: the ink of both stays
    if ink.sum() > LOST_MOST * whole:
        return None
    w, h = new.width + 2 * edge, new.height + 2 * edge
    labels = tuple(
        _label(word, (a + edge) / w, (b + edge) / h, (c - a) / w, (d - b) / h)
        for word, places in said.words
        for place in places
        for a, b, c, d in new.places(place)
    )
    kept = png(sheet)
    if len(kept) > WEIGHT or not labels:
        return None
    return Figure(said.page, said.name, labels, sheet.shape[1], sheet.shape[0], kept, "said")


def _label(word: str, x: float, y: float, w: float, h: float) -> tuple[str, int, int, int, int]:
    """A word and its place, in thousandths."""
    return word, round(x * 1000), round(y * 1000), round(w * 1000), round(h * 1000)


def _limits() -> None:
    """Held to its time and memory by the system, where it can (not on Windows)."""
    with contextlib.suppress(ImportError, ValueError, OSError):
        import os
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (int(SECONDS), int(SECONDS)))
        os.nice(10)


def main() -> int:
    _limits()
    found = find(sys.stdin.buffer.read())
    rows = [{**asdict(f), "png": base64.b64encode(f.png).decode()} for f in found]
    sys.stdout.write(json.dumps(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
