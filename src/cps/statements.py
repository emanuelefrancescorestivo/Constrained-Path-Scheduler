"""
What a lecture says, cut out of its PDF as it is printed (DECISIONS.md D327): a definition with the word
it defines, a theorem with its name, a sentence with the words its author set in bold, a slide with its
title. The word is what the game hides and asks for.

Why: the figures of a lecture (`cps.figures`, D308) are in slides. Notes and exercise sheets written in
LaTeX, which is most of what a course of mathematics puts on Moodle, draw nothing, and gave the game
nothing to play with (AUDIT 253). What they have is set by their author as clearly as a figure: a heading
in bold ("Définition 2."), the word defined in italics or in bold, the name of a theorem in brackets.

By rules, from which letters stand where and in which font, with no model. It runs in `cps.figures`' own
program, apart from the server, and is held to the same time and memory.

Rejected: the text of the statement in place of its picture (a formula's signs come out of a PDF in an
order nobody can read); any word of the page (a word is worth asking when the author marked it).
"""

from __future__ import annotations

import collections
import ctypes
import itertools
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

Box = tuple[float, float, float, float]  # left, bottom, right, top, as the page is seen, in points

SAID_MOST = 30  # statements of one file, spread over it when there are more
TALL_MOST = 0.5  # of a page's height: a statement longer than that is not read on a phone
ROWS_MOST = 14


@dataclass
class Sign:
    """One letter as it is printed."""

    text: str
    style: str  # "" plain, "b" bold, "i" italic, "bi" both, "m" of a formula
    box: Box
    base: float  # the line it stands on
    apart: bool = False  # the page writes a space before it


@dataclass
class Row:
    """A line of the page, with the letters of its formulas."""

    base: float
    signs: list[Sign] = field(default_factory=list)

    @property
    def box(self) -> Box:
        return _around([s.box for s in self.signs])

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spaced())

    def spaced(self) -> list[Sign]:
        """The letters from left to right, with a space where the page leaves one."""
        out: list[Sign] = []
        for s in self.signs:
            if out:
                last = out[-1]
                tall = max(s.box[3] - s.box[1], 1)
                if (s.apart or s.box[0] - last.box[2] > 0.16 * tall) and last.text != " ":
                    out.append(
                        Sign(" ", last.style, (last.box[2], last.box[1], s.box[0], last.box[3]), last.base)
                    )
            out.append(s)
        return out


@dataclass(frozen=True)
class Said:
    """A piece of a page to ask about: where it is, its name if it has one, and the words of it that can
    be hidden, each with every place it stands in."""

    page: int
    box: Box
    name: str
    words: tuple[tuple[str, tuple[Box, ...]], ...]
    rank: int  # 0 a definition or a theorem, 1 a sentence with a word in bold, 2 a slide
    lines: tuple[Row, ...] = ()  # a statement's, to be set again for a phone


def _around(boxes: Sequence[Box]) -> Box:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


# -- the letters -------------------------------------------------------------------------------------

_MATHS = re.compile(
    r"CMMI|CMSY|CMEX|MSAM|MSBM|EUFM|EUSM|RSFS|WASY|STMARY|MTMI|TXMI|TXSY|TXEX|MATH|SYMBOL|(?:^|[^A-Z])MI\d",
    re.I,
)
_BOLD = re.compile(r"bold|black|heavy|demi|medi(?!um)|BX(?:TI|SL)?\d|-Bd|SFB[XSL]|SFSX|SFBI", re.I)
_ITALIC = re.compile(r"ital|obli|slant|TI\d|SL\d|-It\b|-LtIt|SFTI|SFSL|SFBI|SFSI", re.I)


def style_of(font: str) -> str:
    """Bold, italic, both, a formula's or plain, by the font's name; "" when it has none."""
    name = font.split("+")[-1]
    if _MATHS.search(name):
        return "m"
    return ("b" if _BOLD.search(name) else "") + ("i" if _ITALIC.search(name) else "")


def signs(page: Any, raw: Any, seen: Callable[[float, float, float, float], Box]) -> list[Sign]:
    """The letters of a page, in the order it writes them; spaces are found again from the gaps. A
    slide may write some out of its edges, where nobody sees them."""
    words = page.get_textpage()
    wide, high = page.get_size()
    out: list[Sign] = []
    name = ctypes.create_string_buffer(200)
    flags = ctypes.c_int()
    edges = raw.FS_RECTF()
    x, y = ctypes.c_double(), ctypes.c_double()
    sides = [ctypes.c_double() for _ in range(4)]  # left, right, bottom, top
    styles: dict[bytes, str] = {}
    apart = False
    for i in range(min(words.count_chars(), 12_000)):
        code = raw.FPDFText_GetUnicode(words, i)
        if code == 2:
            code = 0xAD  # how the library says a word broken at the end of its line
        if code in (9, 10, 13, 32, 0xA0) or raw.FPDFText_IsGenerated(words, i) == 1:
            apart = True
            continue
        nameless = code < 32 or 0xD800 <= code <= 0xDFFF or code >= 0xFFFE  # a tall bracket, a root
        if not raw.FPDFText_GetLooseCharBox(words, i, edges):
            continue
        raw.FPDFText_GetCharOrigin(words, i, x, y)
        length = raw.FPDFText_GetFontInfo(words, i, name, 200, flags)
        font = name.raw[: max(min(length, 200) - 1, 0)]
        if font not in styles:
            styles[font] = style_of(font.decode("utf-8", "replace"))
        style = "m" if nameless else styles[font]
        if style == "m":  # a formula's signs have boxes of their own, some far from the ink
            raw.FPDFText_GetCharBox(words, i, *sides)
            edges.left, edges.right, edges.bottom, edges.top = (v.value for v in sides)
        box = seen(edges.left, edges.bottom, edges.right, edges.top)
        if not (0 <= box[0] < box[2] <= wide + 1 and -1 <= box[1] < box[3] <= high + 1):
            continue
        base = seen(x.value, y.value, x.value + 1, y.value + 1)[1]
        out.append(Sign("\ufffd" if nameless else chr(code), style, box, base, apart))
        apart = False
    return out


def rows(letters: Sequence[Sign]) -> list[Row]:
    """The lines of a page from the top down, each with the small signs beside it: an index stands a
    little under its line, a power a little over it."""
    if not letters:
        return []
    heights = collections.Counter(round(s.box[3] - s.box[1]) for s in letters if s.text.isalpha())
    if not heights:
        return []
    body = heights.most_common(1)[0][0]
    main = [s for s in letters if s.box[3] - s.box[1] >= 0.8 * body and s.style != "m"]
    small = [s for s in letters if not (s.box[3] - s.box[1] >= 0.8 * body and s.style != "m")]
    out: list[Row] = []
    for s in sorted(main, key=lambda s: -s.base):
        if out and out[-1].base - s.base < 0.28 * body:
            out[-1].signs.append(s)
        else:
            out.append(Row(s.base, [s]))
    for s in small:
        s.style = "m"  # an index, a power, a note's number: no word of the sentence's
        # A tall bracket or a sum hangs from a line of its own: it stands where its middle is.
        middle = (s.box[1] + s.box[3]) / 2 - 0.3 * body
        base = s.base if abs(middle - s.base) < 0.6 * body else middle
        near = min(out, key=lambda r: abs(r.base - base), default=None)
        if near is not None and abs(near.base - base) < 0.62 * body:
            near.signs.append(s)
        else:
            out.append(Row(base, [s]))
            out.sort(key=lambda r: -r.base)
    for r in out:
        r.signs.sort(key=lambda s: s.box[0])
    return out


# -- what is worth asking ----------------------------------------------------------------------------

_KINDS = (
    r"d[ée]finitions?|definizion[ei]|definici[oó]n(?:es)?|th[ée]or[èe]me|theorem|teorema|proposition|"
    r"proposizione|proposici[oó]n|lemm[ae]|lema|corollaire|corollary|corollario|corolario|propri[ée]t[ée]|"
    r"property|propriet[àa]|propiedad|axiome?|assioma|axioma|postulat|postulate"
)
_HEAD = re.compile(
    rf"^\W{{0,3}}(?P<kind>{_KINDS})\b\s*(?P<number>(?:[A-Z]?\d+|[IVX]+)(?:[.\-]\d+)*\b)?\s*[.:]?\s*"
    r"(?:\((?P<name>[^()]{3,70})\))?",
    re.I,
)
_NEXT = re.compile(
    rf"^\W{{0,3}}(?:{_KINDS}|preuve|d[ée]monstration|proof|dimostrazione|demostraci[oó]n|remarques?|remarks?|"
    r"osservazion[ei]|observaci[oó]n(?:es)?|not[ea]s?|exemples?|examples?|esemp[io]i?|ejemplos?|exercices?|"
    r"exercises?|eserciz[io]i?|ejercicios?|solutions?|soluzion[ei]|soluci[oó]n(?:es)?|applications?|m[ée]thode|"
    r"mini-exercices|corrig[ée]|indications?|commentaires?|motivation|notation)\b",
    re.I,
)
_LETTERS = re.compile(r"[^\W\d_]")
_WORDY = re.compile(r"[^\W\d_]{4,}")
# Set in italics or bold for the voice, not because they are the lecture's words.
_VOICE = frozenset(
    re.findall(
        r"\S+",
        """ainsi alors aussi enfin puis quelque quelques sinon soient ensuite
        also always and attention avec cependant cest cette dans deux donc each else encore every example
        exactly exemple exists figure from have here important indeed into john jamais lorsque mais meme même
        moreover must never not nota note notez only onto other otherwise pour preuve proof quand remarque
        remember same sans savoir seulement should since solution some sont soit sous such sur that then there
        therefore these this those thus toujours tous tout toute under unless warning what when where whose
        with without your idem sempre solo soltanto ogni ovvero quindi allora dunque siempre cada entonces
        ejemplo esempio bene chapter chapitre capitolo section sezione partie part page video vidéo fiche mini
        exercice exercices table step steps initialisation hérédité initialization induction base case cas
        étape étapes question questions answer answers réponse respuesta risposta homework reading lecture
        cours course slide abstract résumé contents sommaire indice introduction conclusion references
        bibliographie best worst before after more less most least first last next idea idée fact motivation
        setting goal open access good bad true false vrai faux time times much many very""",
    )
)
# Half a sentence, not a term.
_NOT = frozenset(
    ["pas", "not", "non", "never", "jamais", "n'est", "isn't", "doesn't", "don't"]
)  # half a sentence, not a term
_DEFINES = re.compile(
    r"\b(?:is|are|be) (?:called|said|known)|\bcalled\b|known as|we (?:call|say)|refer(?:red)? to|is defined|"
    r"on (?:dit|appelle|note|définit)|s.appelle|est (?:dite?|appelée?)|sont (?:dite?s|appelée?s)|appelée?s? |"
    r"si (?:dice|chiama|definisce)|è (?:detto|detta|chiamat)|chiamat[oai]|se (?:dice|llama|define)|"
    r"llamad[oa]",
    re.I,
)


# The words around a term that are not it: "de la loi interne", "sous-anneau de".
_BEFORE = re.compile(
    r"^(?:(?:de|du|des|d'|à|au|aux|en|par|pour|le|la|les|l'|un|une|et|ou|the|an?|of|to|for|in|by|and|or|"
    r"il|lo|gli|i|uno|una|di|del|della|dei|delle|el|los|las|unos|unas|y|e|o)(?:\s+|(?<=')))+",
    re.I,
)
_AFTER = re.compile(
    r"(?:\s+(?:de|du|des|d'|à|au|en|par|sur|le|la|les|un|une|et|ou|est|the|an?|of|to|for|in|by|on|with|and|"
    r"or|is|di|da|del|della|per|con|su|il|lo|y|e|o|por|para|el|es|si|if))+$",
    re.I,
)


def _clean(text: str) -> str:
    text = " ".join(text.replace("’", "'").split()).strip(" .,:;–—-«»\"'“”‘[]")
    if text.count("(") != text.count(")"):
        text = text.strip("()") if re.fullmatch(r"[^()]*[()]|[()][^()]*", text) else ""
    return _AFTER.sub("", _BEFORE.sub("", text)).strip()


def _worth(text: str) -> bool:
    """Whether some words are ones to ask for: a term of the lecture's, not a voice raised."""
    plain = text.casefold()
    words = plain.split()
    if not 4 <= len(text) <= 44 or len(words) > 5 or not _WORDY.search(text):
        return False
    if any(ch.isdigit() or ch in "=<>+*/\\|{}[]_^@#~" or not ch.isprintable() for ch in text):
        return False
    if any("\ue000" <= ch <= "\uf8ff" or ch == "\ufffd" for ch in text):
        return False
    if sum(1 for ch in text if ch.isalpha() or ch in " '’-") < 0.9 * len(text):
        return False
    told = [w.strip("'’-") for w in re.split(r"[\s'’]", plain) if len(w) > 2]
    if re.match(r"[IVXLC]+[.)]|[A-Z][.)]", text) or " -" in text or any(w in _NOT for w in told):
        return False
    return bool(told) and not all(w in _VOICE for w in told) and not _NEXT.match(text)


def _runs(row: Row) -> list[tuple[str, str, Box]]:
    """The row's letters by style: (style, words, where), a space joined to what stands before it."""
    out: list[tuple[str, list[Sign]]] = []
    for s in row.spaced():
        style = out[-1][0] if out and s.text == " " else s.style
        if out and out[-1][0] == style:
            out[-1][1].append(s)
        else:
            out.append((style, [s]))
    return [
        (
            style,
            "".join(s.text for s in some),
            _around([s.box for s in some if s.text != " "] or [some[0].box]),
        )
        for style, some in out
    ]


def _voice(block: Sequence[Row]) -> str:
    """The style most of the words are in: what stands out is what is in another."""
    count: collections.Counter[str] = collections.Counter()
    for r in block:
        for s in r.signs:
            if s.style != "m" and s.text.isalpha():
                count[s.style] += 1
    return count.most_common(1)[0][0] if count else ""


def _places(block: Sequence[Row], words: str) -> list[Box]:
    """Every place some words stand in, whatever their style; none when they are broken over two lines."""
    out: list[Box] = []
    sought = re.compile(rf"(?<!\w){re.escape(words)}(?!\w)", re.I)
    for r in block:
        spaced = r.spaced()
        for m in sought.finditer("".join(s.text[0] for s in spaced).replace("’", "'")):
            out.append(_around([s.box for s in spaced[m.start() : m.end()] if s.text != " "]))
    return out


def _terms(block: Sequence[Row], *, bold_only: bool) -> list[tuple[str, tuple[Box, ...]]]:
    """The words of a block its author made stand out, each once."""
    voice = _voice(block)
    out: dict[str, tuple[str, tuple[Box, ...]]] = {}
    before, line = "", ""
    for r in block:
        before, line = line.rstrip(), r.text
        for style, text, _box in _runs(r):
            said = _clean(text)
            if style in ("m", voice) or not _worth(said) or len(said) > 0.8 * len(line.strip()):
                continue
            if text.rstrip().endswith(("-", "\u00ad")) and line.rstrip().endswith(text.rstrip()):
                continue  # a word broken at the end of its line
            if before.endswith(("-", "\u00ad")) and line.lstrip().startswith(text.strip()):
                continue  # and its other half
            strong = "b" in style and "b" not in voice
            if not strong and (bold_only or voice == "i") and not _DEFINES.search(line):
                continue  # in italics for the voice, or upright in a theorem set in italics
            places = _places(block, said)
            if places:
                out.setdefault(said.casefold(), (said, tuple(places)))
    # "terme" beside "terme général": hidden alone it would leave half of the other.
    return [
        x
        for key, x in out.items()
        if not any(key != other and re.search(rf"(?<!\w){re.escape(key)}(?!\w)", other) for other in out)
    ]


def _framed(row: Box, frames: Sequence[Box]) -> Box | None:
    """The smallest box drawn around a line, when the page draws one."""
    around = [
        f
        for f in frames
        if f[0] <= row[0] + 2 and f[1] <= row[1] + 2 and f[2] >= row[2] - 2 and f[3] >= row[3] - 2
    ]
    return min(around, key=lambda f: (f[2] - f[0]) * (f[3] - f[1]), default=None)


def _whole(text: str) -> bool:
    return text.rstrip().endswith((".", "!", "?", "»", "□", "■", ";")) or not text.strip()


def _columns(block: Sequence[Row]) -> bool:
    """Whether the lines are of two columns side by side: a space at the same place in several, wider
    than any between two words."""
    holes: list[tuple[float, float]] = []
    for r in block:
        for a, b in zip(r.signs, r.signs[1:], strict=False):
            if "m" not in (a.style, b.style) and b.box[0] - a.box[2] > 1.3 * (a.box[3] - a.box[1]):
                holes.append((a.box[2], b.box[0]))
    return any(sum(1 for c, d in holes if c < b and d > a) >= 2 for a, b in holes)


def _statement(page: Sequence[Row], at: int, pitch: float, frame: Box | None) -> list[Row] | None:
    """The lines of the statement whose heading is line `at`; None when its end cannot be told."""
    block = [page[at]]
    for r in page[at + 1 :]:
        box, last = r.box, block[-1].box
        if frame is not None:
            if box[1] < frame[1] - 2:
                break
            block.append(r)
            continue
        text = r.text
        marked = (bool(r.signs) and r.signs[0].style not in ("", "m")) or bool(_HEAD.match(text))
        if _NEXT.match(text) and marked:
            break
        gap = last[1] - box[3]
        told = block[-1].text
        if gap > 0.55 * pitch and _whole(told) and len(block) > 1:
            break
        if gap > 2.2 * pitch or len(block) >= ROWS_MOST:
            return None if len(block) >= ROWS_MOST else block if _whole(told) else None
        block.append(r)
    return block


def _heading(row: Row) -> re.Match[str] | None:
    """A statement's heading: its kind, set apart from the words that follow or alone on its line."""
    found = _HEAD.match(row.text)
    if not found:
        return None
    first = next((s for s in row.signs if s.text.isalpha()), None)
    if first is None:
        return None
    rest = row.text[found.end() :].strip(" .:–—-")
    after = {s.style for s in row.signs[len(found.group(0).replace(" ", "")) :] if s.text.isalpha()} - {"m"}
    return found if first.style not in ("", "m") or not rest or (after and first.style not in after) else None


_NO_NAME = re.compile(
    r"\b(?:suite|admis[e]?|continued|cont|rappel|recall|see|voir|cf|page|ch|chap|section|hors|bis|ter|i|ii|iii|"
    r"informal|bonus|optional|facultatif)\b\.?$|\d{4}",
    re.I,
)


def _named(row: Row, head: re.Match[str]) -> tuple[str, Box] | None:
    """The name in brackets after a statement's heading, and where it stands."""
    if not head.group("name"):
        return None
    name = _clean(head.group("name"))
    if not _worth(name) and not (_WORDY.search(name) and len(name) <= 60 and not re.search(r"[=<>\\]", name)):
        return None
    if _NO_NAME.search(name) or sum(ch.isdigit() for ch in name) > 2:
        return None
    spaced = row.spaced()
    some = [s.box for s in spaced[head.start("name") : head.end("name")] if s.text != " "]
    return (name, _around(some)) if some else None


def said(page: Sequence[Row], number: int, size: tuple[float, float], frames: Sequence[Box]) -> list[Said]:
    """What a page says that can be asked, from the top down."""
    wide, high = size
    gaps = collections.Counter(
        round((a.base - b.base) * 2) / 2 for a, b in itertools.pairwise(page) if a.base - b.base > 5
    )
    if not gaps:
        return []
    pitch = gaps.most_common(1)[0][0]
    out: list[Said] = []
    used: set[int] = set()

    def keep(block: Sequence[Row], name: str, words: list[tuple[str, tuple[Box, ...]]], rank: int) -> None:
        box = _around([r.box for r in block])
        if (wide < high and not name and not _whole(block[-1].text)) or _columns(block):
            return  # it goes on over the page, half of what it says; or two texts side by side
        if words and box[3] - box[1] <= TALL_MOST * high and box[2] - box[0] >= 0.2 * wide:
            out.append(Said(number, box, name, tuple(words[:6]), rank, tuple(block)))

    for i, row in enumerate(page):
        if i in used or (head := _heading(row)) is None:
            continue
        frame = _framed(row.box, frames)
        block = _statement(page, i, pitch, frame)
        if block is None or sum(len(r.text) for r in block) < 45:
            continue
        used.update(range(i, i + len(block)))
        named = _named(row, head)
        body = [Row(row.base, row.signs[len(head.group(0).replace(" ", "")) :]), *block[1:]]
        words = _terms([r for r in body if r.signs], bold_only=False)
        if named:
            places = _places(block, named[0]) or [named[1]]
            words = [(named[0], tuple(places)), *(w for w in words if w[0].casefold() != named[0].casefold())]
        keep(block, named[0] if named else "", words, 0)
    # A sentence of the text with a word its author set in bold, or defines in italics.
    i = 0
    while i < len(page):
        block = [page[i]]
        while (
            i + len(block) < len(page)
            and block[-1].base - page[i + len(block)].base <= 1.3 * pitch
            and i + len(block) not in used
        ):
            block.append(page[i + len(block)])
        if i not in used and 2 <= len(block) <= 9:
            letters = sum(1 for r in block for s in r.signs if s.text.isalpha())
            words = _terms(block, bold_only=True)
            if words and letters >= 60 and sum(len(w) for w, _p in words) < 0.3 * letters:
                keep(block, "", words, 1)
        i += len(block)
    return out


def spread(found: Sequence[Said], most: int = SAID_MOST) -> list[Said]:
    """The best of a file's statements: definitions and theorems before sentences, spread over it; one
    said again as a slide builds up is one."""
    once = {re.sub(r"\W", "", "".join(r.text for r in s.lines)).casefold(): s for s in found}
    found = list(once.values())
    first = [s for s in found if s.rank == 0]
    then = [s for s in found if s.rank == 1]

    def some(line: list[Said], n: int) -> list[Said]:
        return line if len(line) <= n else [line[i * len(line) // n] for i in range(n)]

    kept = some(first, most)
    kept += some(then, max(0, most - len(kept)))
    return sorted(kept, key=lambda s: (s.page, -s.box[3]))


# -- set again for a phone ---------------------------------------------------------------------------

COLUMN = 24.0  # letters' heights to a line: a page's line is 40 or more, small print on a phone
_ITEM = re.compile(r"^\s*(?:[•▪■□◦‣●○–—*-]|\(?(?:\d{1,2}|[ivx]{1,4}|[a-h])[.)])\s*", re.I)


@dataclass(frozen=True)
class Piece:
    """What is moved whole: some letters without a space among them, or a formula on a line of its own."""

    box: Box
    base: float
    left: float  # where it goes, from the column's upper left corner down
    top: float


@dataclass(frozen=True)
class Setting:
    width: float
    height: float
    pieces: tuple[Piece, ...]

    def places(self, box: Box) -> list[Box]:
        """Where a part of the page went: left, top, right, bottom; more than one if a line breaks in it."""
        out: list[Box] = []
        for p in self.pieces:
            x0, x1 = max(box[0], p.box[0]), min(box[2], p.box[2])
            y0, y1 = max(box[1], p.box[1]), min(box[3], p.box[3])
            if x1 - x0 < 0.6 or y1 - y0 < 0.4 * (box[3] - box[1]):
                continue
            left, top = p.left + x0 - p.box[0], p.top + p.box[3] - y1
            new = (left, top, left + x1 - x0, top + y1 - y0)
            last = out[-1] if out else None
            if last and abs(last[1] - new[1]) < 0.5 * (new[3] - new[1]) and 0 <= new[0] - last[2] < 12:
                out[-1] = (last[0], min(last[1], new[1]), new[2], max(last[3], new[3]))
            else:
                out.append(new)
        return out


def _pieces(row: Row) -> list[tuple[list[Sign], float]]:
    """A line's words, each with the space before it; a formula's signs stay together."""
    out: list[tuple[list[Sign], float]] = []
    some: list[Sign] = []
    before = 0.0
    spaced = row.spaced()
    for k, s in enumerate(spaced):
        if s.text != " ":
            some.append(s)
            continue
        after = next((n for n in spaced[k + 1 :] if n.text != " "), None)
        both = some and after and some[-1].style == "m" and after.style == "m"
        if some and not (both and _around([x.box for x in some])[2] - some[0].box[0] < 90):
            out.append((some, before))
            some, before = [], s.box[2] - s.box[0]
    if some:
        out.append((some, before))
    return out


def setting(lines: Sequence[Row], drawn: Sequence[Box] = ()) -> Setting | None:
    """A statement's words set again in a column a phone shows large enough to read, in the order and with
    the signs of the page; None when it is narrow already, or not plain lines (a diagram, two columns).
    `drawn` is what the page draws among them: a frame around a formula goes with it."""
    heights = collections.Counter(
        round(s.box[3] - s.box[1]) for r in lines for s in r.signs if s.style != "m" and s.text.isalpha()
    )
    if not heights:
        return None
    body = float(heights.most_common(1)[0][0])
    whole = _around([r.box for r in lines])
    wide = whole[2] - whole[0]
    column = COLUMN * body
    if wide <= 1.12 * column:
        return None
    placed: list[Piece] = []
    line: list[tuple[Box, float, float]] = []  # box, base, left
    y = 0.0
    x = indent = 0.0

    def close() -> None:
        nonlocal y, line
        if not line:
            return
        up = max(box[3] - base for box, base, _left in line)
        down = max(base - box[1] for box, base, _left in line)
        for box, base, left in line:
            placed.append(Piece(box, base, left, y + up - (box[3] - base)))
        y += up + down + 0.16 * body
        line = []

    alone: list[Row] = []  # a formula on lines of its own
    left_out = [
        d for d in drawn if d[3] - d[1] > 14 and d[2] - d[0] > 3 and d[2] > whole[0] and d[0] < whole[2]
    ]
    # One around it all is no matter, nor a bar beside it.
    left_out = [d for d in left_out if 8 < d[2] - d[0] < 0.97 * wide or d[3] - d[1] < 30]

    def show() -> None:
        nonlocal y, alone, x, left_out
        if not alone:
            return
        close()
        box = _around([r.box for r in alone])
        framing = [d for d in left_out if box[1] - 14 < d[1] and d[3] < box[3] + 14]
        left_out = [d for d in left_out if d not in framing]
        box = _around([box, *framing])
        y += 0.2 * body
        placed.append(Piece(box, box[1], max(0.0, (column - (box[2] - box[0])) / 2), y))
        y += box[3] - box[1] + 0.35 * body
        alone, x = [], 0.0

    last: Row | None = None
    broken = False  # the line before ends in the middle of a word
    for r in lines:
        text = r.text
        box = r.box
        under = last is not None and last.box[1] - box[3] < 0.2 * body and box[3] - box[1] < 0.8 * body
        if under and not alone:
            return None  # what is written under an arrow, in the middle of a sentence
        maths = sum(1 for s in r.signs if s.style == "m" or not s.text.isalpha()) / max(len(r.signs), 1)
        words = _WORDY.search(
            " ".join("".join(s.text for s in some) for some, _b in _pieces(r) if some[0].style != "m")
        )
        if (box[0] - whole[0] > 0.12 * wide and (maths > 0.5 or not words)) or (maths > 0.8 and not words):
            alone.append(r)
            last = r
            continue
        over = last is not None and box[3] > last.box[1] + 0.45 * body
        if over and alone:
            alone.append(r)  # beside the formula's limits or its fraction
            last = r
            continue
        if over:
            return None
        begins = bool(
            last is None
            or alone
            or _ITEM.match(text)
            or last.box[2] < whole[2] - 0.14 * wide
            or last.base - r.base > 2.1 * body
        )
        show()
        if begins:
            close()
            x = indent = min(max(0.0, box[0] - whole[0]), 1.6 * body)
        for k, (some, before) in enumerate(_pieces(r)):
            where = _around([s.box for s in some if s.text != "\u00ad"] or [some[0].box])
            w = where[2] - where[0]
            space = 0.0 if not line or (broken and not k) else before if k else 0.28 * body
            if line and x + space + w > column:
                close()
                x, space = indent, 0.0
            if x + w > 1.06 * column:
                return None  # a formula wider than the column, in the middle of a sentence
            line.append((where, r.base, x + space))
            x += space + w
        broken = text.rstrip().endswith("\u00ad")
        last = r
    show()
    close()
    if left_out:
        return None
    if any(p.box[2] - p.box[0] > 1.35 * column for p in placed):
        return None
    across = max(p.left + p.box[2] - p.box[0] for p in placed)
    return Setting(max(column, across), y, tuple(placed))


# -- a deck's slides ---------------------------------------------------------------------------------

SLIDES_MOST = 20
SLIDE_WORDS = 12  # words under a title for the slide to say something about it
_NO_TITLE = re.compile(
    r"^\W*(?:outline|agenda|plan|contents?|table of contents|sommaire|indice|índice|summary|recap|review|"
    r"questions?|q ?& ?a|references?|bibliograph\w*|thank\w*|merci|grazie|gracias|the end|fin|fine|appendix|"
    r"annexe|today|overview|introduction|conclusions?|break|credits)\W*$|"
    r"\b(?:administrati\w+|copyright|logistics|homework|announcements?|assignments?|grading|staff|assistants?|"
    r"midterms?|enrol\w+|instructors?|office hours|due|due date|evaluation|modalités|calendrier)\b",
    re.I,
)


@dataclass(frozen=True)
class Slide:
    page: int
    where: Box  # its title's
    title: str
    lines: tuple[Row, ...]
    marks: int  # what is drawn on it
    size: tuple[float, float]


def titled(slides: Sequence[Slide]) -> list[Said]:
    """The slides to know by their title, hidden: one for each title, the last of those it is on, which
    is the whole of a slide that builds up. None when the deck has too few titles to choose from."""
    last: dict[str, Said] = {}
    for s in slides:
        title = " ".join(s.title.split()).strip(" .:;–—-")
        if not 6 <= len(title) <= 70 or not _WORDY.search(title) or _NO_TITLE.match(title):
            continue
        if any("\ue000" <= ch <= "\uf8ff" or ch == "\ufffd" or not ch.isprintable() for ch in title):
            continue
        tall = s.where[3] - s.where[1]
        head = [  # a title over two lines is hidden whole
            r.box
            for r in s.lines
            if r.box[3] - r.box[1] > 0.7 * tall and abs(r.box[1] - s.where[1]) < 1.6 * tall
        ] or [s.where]
        words = sum(len(r.text.split()) for r in s.lines)
        if words - len(title.split()) < SLIDE_WORDS and s.marks < 6:
            continue
        wide, high = s.size
        last[title.casefold()] = Said(s.page, (0, 0, wide, high), title, ((title, tuple(head)),), 2)
    out = sorted(last.values(), key=lambda s: s.page)
    if len(out) < 4:
        return []
    return out if len(out) <= SLIDES_MOST else [out[i * len(out) // SLIDES_MOST] for i in range(SLIDES_MOST)]
