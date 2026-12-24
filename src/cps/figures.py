"""
The figures of a lecture, cut out of its PDF (DECISIONS.md D308): graphs, diagrams, trees, for the
games to ask about. Found by rules from what the page is made of, with no model.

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

MOST = 40  # figures of one file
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
    written in it with their place, in thousandths of its width and height, and its picture."""

    page: int
    caption: str
    labels: tuple[tuple[str, int, int, int, int], ...]
    width: int
    height: int
    png: bytes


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
    return [figure for figure, _picture in out[:MOST]]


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
