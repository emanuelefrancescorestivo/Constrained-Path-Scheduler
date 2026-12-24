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
import json
import re
import struct
import subprocess
import sys
import threading
import zlib
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from . import statements as _statements

RULES = 3  # raised when the rules find more: a file cut by the ones before is cut again (D327)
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
SHADES_MOST = 20  # colours of most of a picture: more, and with no words in it, it is a photograph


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


def _marks(page: Any, raw: Any) -> list[tuple[Box, bool]]:
    """What the page draws, each with whether it is a picture; not its ground, not a rule across it."""
    wide, high = page.get_size()
    seen = _upright(page)
    out: list[tuple[Box, bool]] = []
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
        out.append(((x0, y0, x1, y1), item.type == raw.FPDF_PAGEOBJ_IMAGE))
        if len(out) >= 4000:
            break
    return out


def _lines(page: Any) -> list[_Line]:
    """The page's text, a line at a time; two words far apart on one line are two."""
    words = page.get_textpage()
    seen = _upright(page)
    out: list[_Line] = []
    for i in range(words.count_rects()):
        where = words.get_rect(i)
        text = " ".join(words.get_text_bounded(*where).split())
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


def _together(marks: list[tuple[Box, bool]], gap: float) -> list[_Cluster]:
    """Marks near one another, as one thing."""
    items = [_Cluster(list(box), 1, picture) for box, picture in marks]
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
    r"^\s*(?:fig(?:ure|ura|\.)?|abb(?:ildung|\.)?|schéma|table|tableau)\s*[\dIVX.\-–]*\s*[:.–—-]?\s*", re.I
)
_LETTERS = re.compile(r"[^\W\d_]")


def _is_caption(text: str) -> bool:
    return bool(re.match(r"\s*(?:fig(?:ure|ura|\.)|abb(?:ildung|\.)|table(?:au)?)\s*\d", text, re.I))


def _title(lines: list[_Line], high: float) -> _Line | None:
    """The page's title: the largest line of its top, with letters in it."""
    top = [
        x
        for x in lines
        if x.box[1] > 0.7 * high and len(_LETTERS.findall(x.text)) >= 4 and not _BULLET.match(x.text)
    ]
    return max(top, key=lambda x: (round(x.box[3] - x.box[1]), x.box[1]), default=None)


def _named(figure: Box, lines: list[_Line], title: _Line | None, high: float, slide: bool) -> str:
    """What the page calls the figure: its caption, just under or over it, or on a slide its title.
    Nothing when those words stand inside the figure, where they would give the answer away."""
    for line in lines:
        near = (
            -0.02 * high < figure[1] - line.box[3] < 0.1 * high or 0 <= line.box[1] - figure[3] < 0.08 * high
        )
        if near and _is_caption(line.text):
            said = _CALLED.sub("", line.text, count=1).strip()
            if len(_LETTERS.findall(said)) >= 6:
                return _short(said)
    if (
        slide
        and title
        and (title.box[1] >= figure[3] - 1 or title.box[0] >= figure[2] or title.box[2] <= figure[0])
    ):
        return _short(title.text)
    return ""


def _short(text: str) -> str:
    """The words as a question can use them; none when the file does not give them whole."""
    if not _readable(text):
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
        if not _readable(text) or _BULLET.match(line.text):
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


def _shades(pixels: np.ndarray) -> int:
    """How many colours most of the picture is made of: a graph has a few, a photograph dozens."""
    small = pixels[::3, ::3].reshape(-1, 3).astype(np.int32) // 16
    counts = np.unique(small[:, 0] * 256 + small[:, 1] * 16 + small[:, 2], return_counts=True)[1]
    share = np.cumsum(np.sort(counts)[::-1]) / counts.sum()
    return int(np.searchsorted(share, 0.95)) + 1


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
    often = collections.Counter(place for marks in drawn for place in {_place(b) for b, _picture in marks})
    most = max(2, 0.25 * count)
    texts = [_lines(book[i]) for i in range(count)]
    repeated = collections.Counter(said for lines in texts for said in {_said(x.text) for x in lines})
    out: list[tuple[Figure, np.ndarray]] = []
    for i in range(count):
        marks = [m for m in drawn[i] if often[_place(m[0])] <= most]
        if not marks:
            continue
        page = book[i]
        wide, high = page.get_size()
        title = _title(texts[i], high)
        # The line at the foot of every slide is no word of the figure's.
        lines = [x for x in texts[i] if x is title or repeated[_said(x.text)] <= max(3, most)]
        for c in _together(marks, 0.02 * wide):
            x0, y0, x1, y1 = c.box
            w, h = (x1 - x0) / wide, (y1 - y0) / high
            if w * h < 0.045 or w < 0.14 or h < 0.12 or (not c.picture and c.marks < 5):
                continue
            inside = [x for x in lines if x.box[0] < x1 and x.box[2] > x0 and x.box[1] < y1 and x.box[3] > y0]
            words = sum(len(x.text.split()) for x in inside)
            if words > max(40, 0 if c.picture else c.marks * 1.5) or _a_table(inside):
                continue  # a boxed paragraph, a page of text over a picture, a table
            for x in lines:
                if x is not title and not _is_caption(x.text) and _beside(x, c.box, lines, wide, high):
                    x0, y0 = min(x0, x.box[0]), min(y0, x.box[1])
                    x1, y1 = max(x1, x.box[2]), max(y1, x.box[3])
            box = (max(x0 - 4, 0), max(y0 - 4, 0), min(x1 + 4, wide), min(y1 + 4, high))
            named = _named(box, lines, title, high, slide=wide > high)
            labels = tuple(_labels(box, lines))
            if not named and len(labels) < LABELS_LEAST:
                continue  # nothing to ask about it
            pixels = _draw(page, box, WIDE)
            if not _worth_it(pixels) or (len(labels) < LABELS_LEAST and _shades(pixels) > SHADES_MOST):
                continue  # a blank box; a photograph, a cover, a page of logos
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
                    if abs(out[k][0].width / out[k][0].height - made.width / made.height) < 0.12
                    and np.abs(out[k][1] - look).mean() < 9
                ),
                None,
            )
            if again is not None:
                out[again] = (made, look)
            else:
                out.append((made, look))
    figures = [figure for figure, _picture in out[:MOST]]
    return figures + _what_it_says(book, drawn, texts, raw, figures)


def _what_it_says(
    book: Any, drawn: list[Any], texts: list[list[_Line]], raw: Any, figures: list[Figure]
) -> list[Figure]:
    """D327: the lecture's own statements, each with the words to hide; and the slides of a deck that
    gives little else, with their titles, but those a figure is already asked by its title on."""
    asked = {f.page for f in figures}
    found: list[_statements.Said] = []
    slides: list[_statements.Slide] = []
    for i, marks in enumerate(drawn):
        page = book[i]
        wide, high = size = page.get_size()
        lines = _statements.rows(_statements.signs(page, raw, _upright(page)))
        frames = [b for b, picture in marks if not picture and b[2] - b[0] > 0.35 * wide and b[3] - b[1] > 20]
        found += _statements.said(lines, i + 1, size, frames)
        if wide > high and i + 1 not in asked and (title := _title(texts[i], high)) is not None:
            slides.append(_statements.Slide(i + 1, title.box, title.text, tuple(lines), len(marks), size))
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


def _set_again(page: Any, said: _statements.Said, marks: list[tuple[Box, bool]]) -> Figure | None:
    """A statement's own signs, moved into a column a phone shows large enough to read; None where the
    page has them narrow already, or draws something among them."""
    x0, y0, x1, y1 = said.box
    among = [
        (m, picture)
        for m, picture in marks
        if m[0] < x1 and m[2] > x0 and m[1] < y1 - 1.5 and m[3] > y0 + 1.5  # not the next one's frame
    ]
    if any(picture for _m, picture in among):
        return None
    new = _statements.setting(said.lines, [m for m, _picture in among])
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
    for (a, b, c, d), _picture in among:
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
