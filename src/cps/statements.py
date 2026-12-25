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

import bisect
import collections
import ctypes
import itertools
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any
from unicodedata import category, normalize

from cps import pdftext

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
    size: float = 0.0  # of its font, in points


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


_ACCENTS = dict(
    zip("´`ˆ¨¸˜¯˘˙˚ˇ", "\u0301\u0300\u0302\u0308\u0327\u0303\u0304\u0306\u0307\u030a\u030c", strict=True)
)


def _composed(letters: list[Sign]) -> list[Sign]:
    """The letters with their accents: LaTeX without its newer fonts draws "é" as an accent and an "e", so
    a page of French or Italian says "D´efinition". A hat over a formula's letter stays a sign."""
    out: list[Sign] = []
    waiting: Sign | None = None  # an accent, before its letter
    for s in letters:
        if s.text in _ACCENTS:
            waiting = s
            out.append(s)
            continue
        if waiting is not None:
            tall = s.box[3] - s.box[1]
            near = abs(waiting.box[0] + waiting.box[2] - s.box[0] - s.box[2]) < 0.9 * tall
            one = normalize("NFC", {"\u0131": "i"}.get(s.text, s.text) + _ACCENTS[waiting.text])
            if near and len(one) == 1 and s.style != "m" and abs(waiting.base - s.base) < 0.4 * tall:
                out.pop()
                s = Sign(one, s.style, _around([s.box, waiting.box]), s.base, waiting.apart, s.size)
        waiting = None
        out.append(s)
    return out


_LIGATURES = {
    0xFB00: "ff",
    0xFB01: "fi",
    0xFB02: "fl",
    0xFB03: "ffi",
    0xFB04: "ffl",
}  # one sign in some files

# How far a letter goes under and over its line, in sizes of its font: the file says how tall its boxes
# are as the font's maker wished, from half the size to a third more, so every font is given the same.
DOWN, UP = 0.24, 0.9


def signs(page: Any, raw: Any, seen: Callable[[float, float, float, float], Box]) -> list[Sign]:
    """The letters of a page, in the order it writes them; spaces are found again from the gaps. A
    slide may write some out of its edges, where nobody sees them."""
    words = page.get_textpage()
    wide, high = page.get_size()
    out: list[Sign] = []
    name = ctypes.create_string_buffer(200)
    flags = ctypes.c_int()
    edges, matrix = raw.FS_RECTF(), raw.FS_MATRIX()
    x, y = ctypes.c_double(), ctypes.c_double()
    sides = [ctypes.c_double() for _ in range(4)]  # left, right, bottom, top
    styles: dict[bytes, str] = {}
    sizes: dict[tuple[bytes, float], float] = {}
    apart = False
    codes = [raw.FPDFText_GetUnicode(words, i) for i in range(min(words.count_chars(), 12_000))]
    joined = pdftext.joined("".join(chr(c) if c < 0xD800 else "\ufffd" for c in codes))  # AUDIT 279
    for i, code in enumerate(codes):
        if code == 2:
            code = 0xAD  # how the library says a word broken at the end of its line
        if code in (9, 10, 13, 32, 0xA0) or raw.FPDFText_IsGenerated(words, i) == 1:
            apart = True
            continue
        nameless = i not in joined and (code < 32 or 0xD800 <= code <= 0xDFFF or code >= 0xFFFE)  # a root
        if not raw.FPDFText_GetLooseCharBox(words, i, edges):
            continue
        raw.FPDFText_GetCharOrigin(words, i, x, y)
        length = raw.FPDFText_GetFontInfo(words, i, name, 200, flags)
        font = name.raw[: max(min(length, 200) - 1, 0)]
        if font not in styles:
            styles[font] = style_of(font.decode("utf-8", "replace"))
        style = "m" if nameless or chr(code) in _ACCENTS else styles[font]
        if style == "m":  # a formula's signs have boxes of their own, some far from the ink
            raw.FPDFText_GetCharBox(words, i, *sides)
            edges.left, edges.right, edges.bottom, edges.top = (v.value for v in sides)
        box = seen(edges.left, edges.bottom, edges.right, edges.top)
        if not (0 <= box[0] < box[2] <= wide + 1 and -1 <= box[1] < box[3] <= high + 1):
            continue
        base = seen(x.value, y.value, x.value + 1, y.value + 1)[1]
        if chr(code) == "I" and re.search(rb"MSAM|[TP]XSYA", font, re.I):
            code = 0x25B6  # a slide's bullet: these fonts do not say what their signs are
        key = font, round(edges.top - edges.bottom, 1)
        if key not in sizes:
            raw.FPDFText_GetMatrix(words, i, matrix)
            sizes[key] = raw.FPDFText_GetFontSize(words, i) * (matrix.b**2 + matrix.d**2) ** 0.5
        told = "\ufffd" if nameless else joined.get(i) or _LIGATURES.get(code) or chr(code)
        wide_one = (box[2] - box[0]) / len(told)
        for k, ch in enumerate(told):
            one = (box[0] + k * wide_one, box[1], box[0] + (k + 1) * wide_one, box[3])
            out.append(Sign(ch, style, one, base, apart and not k, sizes[key]))
        apart = False
    # Some files write their letters at size one on a page drawn larger: how wide they are says how much.
    text = [s for s in out if s.style != "m"]
    wides = sorted((s.box[2] - s.box[0]) / s.size for s in text if s.text.islower() and s.size > 0)
    wider = 2.1 * wides[len(wides) // 2] if wides else 1.0  # a letter is about half as wide as its size
    larger = 1.0 if 0.7 < wider < 1.4 else wider
    for s in out:
        s.size = s.size * larger or (s.box[3] - s.box[1]) / (UP + DOWN)
    for s in text:
        s.box = (s.box[0], s.base - DOWN * s.size, s.box[2], s.base + UP * s.size)
    return _composed(out)


def _size(letters: Sequence[Sign]) -> float:
    count = collections.Counter(round(s.size, 1) for s in letters if s.style != "m" and s.text.isalpha())
    return count.most_common(1)[0][0] if count else 0.0


def rows(letters: Sequence[Sign]) -> list[Row]:
    """The lines of a page from the top down, each with the small signs beside it: an index stands a
    little under its line, a power a little over it."""
    if not letters:
        return []
    body = _size(letters)
    if not body:
        return []
    main = [s for s in letters if s.style != "m" and s.size >= 0.8 * body]
    small = [s for s in letters if s.style == "m" or s.size < 0.8 * body]
    out: list[Row] = []
    for s in sorted(main, key=lambda s: -s.base):
        if out and out[-1].base - s.base < 0.28 * body:
            out[-1].signs.append(s)
        else:
            out.append(Row(s.base, [s]))
    left: list[tuple[Sign, float]] = []
    for s in small:
        s.style = "m"  # an index, a power, a note's number: no word of the sentence's
        # A tall bracket or a sum hangs from a line of its own: it stands where its middle is.
        middle = (s.box[1] + s.box[3]) / 2 - 0.3 * body
        base = s.base if abs(middle - s.base) < 0.6 * body else middle
        line = min(out, key=lambda r: abs(r.base - base), default=None)
        if line is not None and abs(line.base - base) < 0.15 * body:
            line.signs.append(s)
        else:
            left.append((s, base))
    for r in out:
        r.signs.sort(key=lambda s: s.box[0])
    told = {id(r): [s.box[0] for s in r.signs] for r in out}

    def off(s: Sign, r: Row) -> float:
        """How far a sign is from the letters of a line beside it."""
        first = bisect.bisect_left(told[id(r)], s.box[0] - 1.5 * body)
        last = bisect.bisect_right(told[id(r)], s.box[2] + 0.5 * body)
        far = 9.0 * body
        for t in r.signs[first:last]:
            low, top = (t.box[1], t.box[3]) if t.style == "m" else (t.base, t.base + 0.62 * body)
            across = max(t.box[0] - s.box[2], s.box[0] - t.box[2], 0.0)
            far = min(far, across + max(low - s.box[3], s.box[1] - top, 0.0))
        return far

    joined: list[tuple[Row, Sign]] = []
    for s, base in left:
        near = sorted((abs(r.base - base), k) for k, r in enumerate(out) if abs(r.base - base) < 0.75 * body)
        if len(near) > 1:  # between two lines: with the one whose letters it touches
            joined.append((out[min(near, key=lambda n: (round(off(s, out[n[1]])), n[0]))[1]], s))
        elif near and near[0][0] < 0.62 * body:
            joined.append((out[near[0][1]], s))
        else:
            joined.append((Row(base), s))
    apart: list[Row] = []
    for r, s in joined:
        if r.signs:
            continue
        line = min(apart, key=lambda x: abs(x.base - r.base), default=None)
        if line is None or abs(line.base - r.base) >= 0.62 * body:
            apart.append(line := r)
        line.signs.append(s)
    for r, s in joined:
        if id(r) in told:
            r.signs.append(s)
    for a, b in itertools.pairwise(out):
        fall = a.base - b.base
        if fall < 1.3 * body:  # set tight: no letter's box reaches into the line beside it
            for s in (s for s in b.signs if s.style != "m"):
                top = max(s.base + 0.74 * s.size, min(s.box[3], a.base - DOWN * body - 1.2))
                s.box = (s.box[0], s.box[1], s.box[2], top)
            for s in (s for s in a.signs if s.style != "m"):
                foot = min(s.base - 0.2 * s.size, max(s.box[1], b.base + 0.76 * body + 1.2))
                s.box = (s.box[0], foot, s.box[2], s.box[3])
    out = sorted([*out, *apart], key=lambda r: -r.base)
    for r in out:
        r.signs.sort(key=lambda s: s.box[0])
    return out


# -- what is worth asking ----------------------------------------------------------------------------

_KINDS = (
    r"d[ée]finitions?|definizion[ei]|definici[oó]n(?:es)?|th[ée]or[èe]me|theorem|teorema|proposition|"
    r"proposizione|proposici[oó]n|lemm[ae]|lema|corollaire|corollary|corollario|corolario|propri[ée]t[ée]s?|"
    r"propert(?:y|ies)|propriet[àa]|propiedad(?:es)?|axiome?|assioma|axioma|postulat|postulate"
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
        setting goal open access good bad true false vrai faux time times much many very
        conséquence conséquences consequence consequences conseguenza conseguenze consecuencia consecuencias
        que qui une uns des les est par pas ses son leur nous elle elles aux tel telle tels telles unique
        claim claims easy examples impossible possible one two three four five six seven eight nine ten
        few extra rule rules key thing things takeaway takeaways reminder recall both neither nothing
        everything something trois quatre cinq règle clé chose choses rappel rappels peu rien tre quattro
        cinque regola chiave cosa cose richiamo poco niente dos tres cuatro cinco regla clave cosas nada
        todo
        existe existent suppose supposons pose posons défini définie suivant suivante suivants suivantes
        donné donnée called all any are can has its one two for tale tali che una uno per con nel esiste
        esistono tal tales por unico unica único única""",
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
    r"is|are|be|has|have|not|est|sont|è|sono|es|son|"
    r"il|lo|gli|i|uno|una|di|del|della|dei|delle|el|los|las|unos|unas|y|e|o)(?:\s+|(?<=')))+",
    re.I,
)
_AFTER = re.compile(
    r"(?:\s+(?:de|du|des|d'|à|au|en|par|sur|le|la|les|un|une|et|ou|est|the|an?|of|to|for|in|by|on|with|and|"
    r"or|is|are|has|have|contains?|out|di|da|del|della|per|con|su|il|lo|y|e|o|por|para|el|es|si|if))+$",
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
    if any(ch.isdigit() or ch in "=<>+*/\\|{}[]_^@#~.,;:!?" or not ch.isprintable() for ch in text):
        return False
    if any("\ue000" <= ch <= "\uf8ff" or ch == "\ufffd" for ch in text):
        return False
    if sum(1 for ch in text if ch.isalpha() or ch in " '’-") < 0.9 * len(text):
        return False
    told = [w.strip("'’-") for w in re.split(r"[\s'’]", plain) if len(w) > 2]
    if re.match(r"[IVXLC]+[.)]|[A-Z][.)]", text) or " -" in text or any(w in _NOT for w in told):
        return False
    return bool(told) and not all(w in _VOICE for w in told) and not _NEXT.match(text)


@dataclass
class _Run:
    """Words in one style, in one line or going on in the next ones (`rows`, by their place)."""

    style: str
    text: str
    rows: list[int]


def _runs(block: Sequence[Row]) -> list[_Run]:
    out: list[_Run] = []
    for k, r in enumerate(block):
        here: list[_Run] = []
        for s in r.spaced():
            if here and (s.text == " " or here[-1].style == s.style):
                here[-1].text += s.text
            else:
                here.append(_Run(s.style, s.text, [k]))
        if here and out and out[-1].rows[-1] == k - 1 and out[-1].style == here[0].style:
            before = out[-1].text.rstrip()
            space = "" if before.endswith(("\u00ad", "-")) else " "
            out[-1].text = before.rstrip("\u00ad") + space + here[0].text
            out[-1].rows.append(k)
            here = here[1:]
        out += here
    return out


def _voice(block: Sequence[Row]) -> str:
    """The style most of the words are in: what stands out is what is in another."""
    count: collections.Counter[str] = collections.Counter()
    for r in block:
        for s in r.signs:
            if s.style != "m" and s.text.isalpha():
                count[s.style] += 1
    return count.most_common(1)[0][0] if count else ""


def _sought(words: str) -> re.Pattern[str]:
    """Some words with other endings too: "orthogonal" beside "orthogonaux" would give the answer away."""
    ways = []
    for word in words.split():
        stem, ending = (word[: max(5, len(word) - 2)], 4) if len(word) > 4 else (word, 1)
        ways.append(re.escape(stem).replace(r"\-", "-?") + (rf"\w{{0,{ending}}}" if len(word) > 3 else ""))
    return re.compile(rf"(?<!\w){' '.join(ways)}(?!\w)", re.I)


def _places(block: Sequence[Row], words: str) -> list[Box]:
    """Every place some words stand in, whatever their style: two boxes where a line ends among them."""
    flat: list[tuple[str, Sign, int]] = []
    for k, r in enumerate(block):
        flat += [(s.text[0], s, k) for s in r.spaced()]
        if flat and flat[-1][0] == "\u00ad":
            flat.pop()
        elif flat and k < len(block) - 1:
            flat.append((" ", flat[-1][1], k))
    out: list[Box] = []
    for m in _sought(words).finditer("".join(ch for ch, _s, _k in flat).replace("’", "'")):
        for _k, some in itertools.groupby(flat[m.start() : m.end()], key=lambda x: x[2]):
            boxes = [s.box for ch, s, _row in some if ch != " "]
            if boxes:
                out.append(_around(boxes))
    return out


def _terms(block: Sequence[Row], *, bold_only: bool) -> list[tuple[str, tuple[Box, ...]]]:
    """The words of a block its author made stand out, each once."""
    voice = _voice(block)
    # A line of the statement, in italics, may be among plain ones: each has its own voice.
    voices = [voice if (mine := _said_in(r, 25)) is None else mine for r in block]
    out: dict[str, tuple[str, tuple[Box, ...]]] = {}
    for run in _runs(block):
        said = _clean(run.text)
        lines = " ".join(block[k].text.strip() for k in run.rows)
        if run.style == "m" or any(run.style == voices[k] for k in run.rows) or not _worth(said):
            continue
        if len(said) > 0.8 * len(lines):
            continue
        mine = voices[run.rows[0]]
        strong = "b" in run.style and "b" not in mine
        told = " ".join(block[k].text for k in {max(run.rows[0] - 1, 0), *run.rows})
        if not strong and (bold_only or mine == "i") and not _DEFINES.search(told):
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
    than any between two words, or as wide as a letter is tall where lines well under way start again from
    the same edge (a table's cells, AUDIT 279)."""
    holes: list[tuple[float, float]] = []
    edges: list[float] = []
    for r in block:
        for a, b in zip(r.signs, r.signs[1:], strict=False):
            if "m" in (a.style, b.style):
                continue
            tall = a.box[3] - a.box[1]
            hole, done = b.box[0] - a.box[2], a.box[2] - r.signs[0].box[0]  # done: a list's mark is short
            if hole > 1.3 * tall and done > 2.5 * tall:
                holes.append((a.box[2], b.box[0]))
            if hole > 0.75 * tall and done > 6 * tall:
                edges.append(b.box[0])
    return any(sum(1 for c, d in holes if c < b and d > a) >= 2 for a, b in holes) or any(
        sum(1 for other in edges if abs(other - edge) < 1.5) >= 2 for edge in edges
    )


def _said_in(row: Row, least: int = 8) -> str | None:
    """The style of most of a line's letters; None when it has few, no word ("lim inf") or no such style."""
    count = collections.Counter(s.style for s in row.signs if s.style != "m" and s.text.isalpha())
    words = "".join(" " if s.style == "m" else s.text for s in row.spaced())
    if count.total() < least or not _WORDY.search(words):
        return None
    style, most = count.most_common(1)[0]
    return style if most >= 0.6 * count.total() else None


def _statement(page: Sequence[Row], at: int, rest: Row, pitch: float, frame: Box | None) -> list[Row] | None:
    """The lines of the statement whose heading is line `at`, of which `rest` is what follows the heading;
    None when its end cannot be told. Many are in italics, and end where the italics do."""
    block = [page[at]]
    spoken = next((v for r in (rest, *page[at + 1 : at + 3]) if (v := _said_in(r)) is not None), None)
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
        voice = _said_in(r)
        if spoken == "i" and voice == "":
            break
        goes_on = (spoken == voice == "i") or bool(_ITEM.match(text))
        if gap > 0.55 * pitch and _whole(told) and len(block) > 1 and not goes_on:
            break
        if gap > 2.2 * pitch:
            return block if _whole(told) else None
        if len(block) >= ROWS_MOST:  # up to its last whole sentence
            ends = [k for k, x in enumerate(block, 1) if k > 2 and _whole(x.text)]
            return block[: ends[-1]] if ends else None
        block.append(r)
    return block


def _heading(row: Row) -> re.Match[str] | None:
    """A statement's heading: its kind, set apart from the words that follow or alone on its line."""
    found = _HEAD.match(row.text)
    if not found:
        return None
    first = next((s for s in row.signs if s.text.isalpha()), None)
    if first is None or first.text.islower():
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
    some = [s for s in row.spaced()[head.start("name") : head.end("name")] if s.text != " "]
    if not some or any(s.style == "m" for s in some):
        return None  # "Properties of f"
    return name, _around([s.box for s in some])


# An entry of a bibliography: names with their initials, and a year. Its title stands out, and is no term.
_INITIALS = re.compile(r"\b[A-Z]\.\s?(?:[A-Z]\.\s?)*[A-Z][a-zà-ÿ]+|\b[A-Z][a-zà-ÿ]+,\s+[A-Z]\.")
_YEAR = re.compile(r"\b(?:1[89]|20)\d\d\b")


_TASK = re.compile(
    r"^\W{0,3}(?:mini-)?(?:exerci[cs]es?|eserciz[io]i?|ejercicios?|problems?|problèmes?|solutions?|corrigé|"
    r"indications?|homework|devoir)\b",
    re.I,
)


# What a course says of itself, and not of its subject (AUDIT 279): its description, how it is marked.
_OF_COURSE = (
    r"(?:course|module|class) (?:description|format|objectives?|outline|overview|content|structure|policy|"
    r"organi[sz]ation|information|material|requirements?|goals?|schedule|website)s?|"
    r"learning (?:objectives?|outcomes?|goals?)|pre-?requisites?|"
    r"(?:\(?\w+\)? )?assessment(?: criteria| methods?)?|"
    r"attendance|grading|examination|(?:applied|transferable|soft) skills|"
    r"(?:\(?\w+\)? )?presentations? (?:structure|guidelines?|schedule|instructions?|format)|"
    r"(?:before|after) (?:the|this|each|every|next) (?:session|class|lecture|tutorial|seminar)|"
    r"(?:your|last|the) (?:\w+ )?quiz\b.*|"
    r"(?:description|contenu|objectifs?|organisation|plan|programme) (?:du|de ce) (?:cours|module)|"
    r"objectifs? (?:p[ée]dagogiques?|d'apprentissage)|pr[ée]-?requis|[ée]valuation|"
    r"contr[ôo]le des connaissances|"
    r"modalit[ée]s? (?:d'|de |du )\w+|avant (?:la|chaque|cette) (?:s[ée]ance|classe)|"
    r"(?:descrizione|obiettivi|contenuti|organizzazione|programma) del corso|obiettivi formativi|"
    r"prerequisiti|modalit[àa] d'esame|valutazione|prima della lezione|"
    r"(?:descripci[oó]n|objetivos|contenidos?|organizaci[oó]n|programa) (?:del curso|de la asignatura)|"
    r"objetivos de aprendizaje|requisitos previos|evaluaci[oó]n|antes de (?:la|cada) clase"
)
_COURSE_HEAD = re.compile(rf"^\W{{0,3}}(?:{_OF_COURSE})\s*(?:[:.–—-]|$)", re.I)


def _aside(text: str) -> bool:
    """An entry of a bibliography, an exercise, what a course says of itself: what stands out in them is
    no term."""
    return bool(
        _TASK.match(text) or _COURSE_HEAD.match(text) or (_INITIALS.search(text[:60]) and _YEAR.search(text))
    )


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
        if wide < high and not _whole(block[-1].text):  # it goes on over the page: up to its last sentence
            ends = [k for k, r in enumerate(block, 1) if k > 1 and _whole(r.text)]
            if not name or not ends:
                return
            block = block[: ends[-1]]
            foot = block[-1].box[1] - 1
            words = [(w, some) for w, places in words if (some := tuple(b for b in places if b[1] > foot))]
        box = _around([r.box for r in block])
        if _columns(block):
            return  # two texts side by side
        if words and box[3] - box[1] <= TALL_MOST * high and box[2] - box[0] >= 0.2 * wide:
            out.append(Said(number, box, name, tuple(words[:6]), rank, tuple(block)))

    for i, row in enumerate(page):
        if i in used or (head := _heading(row)) is None:
            continue
        frame = _framed(row.box, frames)
        rest = Row(row.base, row.signs[len(head.group(0).replace(" ", "")) :])
        block = _statement(page, i, rest, pitch, frame)
        if block is None or sum(len(r.text) for r in block) < 45:
            continue
        used.update(range(i, i + len(block)))
        named = _named(row, head)
        body = [rest, *block[1:]]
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
            told = " ".join(r.text for r in block)
            first = next((ch for ch in told if ch.isalpha()), "")
            if _aside(told) or (wide < high and first.islower() and not _ITEM.match(told)):
                words = []  # or the end of a sentence of the page before
            if words and letters >= 60 and sum(len(w) for w, _p in words) < 0.3 * letters:
                keep(block, "", words, 1)
        i += len(block)
    return out


def read_by_a_machine(piece: Said) -> Said | None:
    """A statement of a scanned page (AUDIT 279), with the words that are surely words: none with a capital
    inside, which is two run together or a sign misread ("RenyiTheorem", "IfQo"). None when no word is left.
    Its first line is given room: the machine says roughly where a line stands."""
    words = tuple(w for w in piece.words if not re.search(r"[a-zß-ÿ][A-ZÀ-Þ]", w[0]))
    if not words:
        return None
    name = piece.name if any(w[0] == piece.name for w in words) else ""
    left, low, right, top = piece.box
    return replace(piece, name=name, words=words, box=(left, low, right, top + 0.35 * size(piece.lines)))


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
_ITEM = re.compile(
    r"^\s*(?:(?P<bullet>[•▪■□◦‣●○–—*§►▶▸▹➢➤➔❑✓✔\uf020-\uf0ff-])|\(?(?:\d{1,2}|[ivx]{1,4}|[a-h])[.)])"
    r"(?:\s+|$)",
    re.I,
)


NEAR = 1.1  # points beside a word's letters: an italic leans out of its box


@dataclass(frozen=True)
class Piece:
    """What is moved whole: some letters without a space among them, or a formula. One wider than the
    column is drawn smaller, by `scale`."""

    box: Box
    left: float  # where it goes, from the column's upper left corner down
    top: float
    scale: float = 1.0
    beside: tuple[float, float] = (NEAR, NEAR)  # how far its ink may lean out, before and after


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
            if x1 - x0 < 0.6 or y1 - y0 < 0.8 * (box[3] - box[1]):
                continue
            left, top = p.left + (x0 - p.box[0]) * p.scale, p.top + (p.box[3] - y1) * p.scale
            new = (left, top, left + (x1 - x0) * p.scale, top + (y1 - y0) * p.scale)
            last = out[-1] if out else None
            if last and abs(last[1] - new[1]) < 0.5 * (new[3] - new[1]) and 0 <= new[0] - last[2] < 12:
                out[-1] = (last[0], min(last[1], new[1]), new[2], max(last[3], new[3]))
            else:
                out.append(new)
        return out


@dataclass
class _Word:
    """Some letters without a space among them; a formula's signs stay together, with what stands under
    or over them and the frame the page draws around them."""

    signs: list[Sign]
    before: float  # the space before it
    frame: Box | None = None
    beside: tuple[float, float] = (NEAR, NEAR)

    @property
    def box(self) -> Box:
        ink = _around([s.box for s in self.signs if s.text != "\u00ad"] or [self.signs[0].box])
        return ink if self.frame is None else _around([ink, self.frame])


@dataclass
class _Line:
    row: Row
    words: list[_Word]
    formula: bool  # signs of a formula and no word

    @property
    def box(self) -> Box:
        return _around([w.box for w in self.words])


_HYPHENED = frozenset(
    re.findall(
        r"\S+",
        """sous non semi quasi pseudo demi mi self well c'est cest peut avant arrière vis celui celle ceux
        two three one real vector left right time long short high low first second third order co anti""",
    )
)
_OPENS = frozenset("([{«“‘")
_CLOSES = frozenset(")]}»”’:;,.!?…")
_OPERATES = frozenset("=<>≤≥⩽⩾≠≡≈∼≃≅∈∉∋⊂⊃⊆⊇⊊→←↦↪⇒⇐⇔⟹⟺+−-×·∘∪∩⊕⊗∧∨|∣")


def _together(word: Sequence[Sign], then: Sequence[Sign], row: Row, body: float) -> bool:
    """Whether the space between two words of the page may not end a line. A formula is broken where TeX
    breaks it, after a relation or an operator and out of its brackets, unless it is long; and no line
    begins with a colon, with dots, with a relation or with an index."""
    last, first = word[-1], then[0]
    space = first.box[0] - max(s.box[2] for s in word)
    if space < 0.04 * body:
        return True  # an accent and its letter
    if first.text in _CLOSES or last.text in _OPENS:
        return space < 0.6 * body
    if first.style == "m" and abs(first.base - row.base) > 0.12 * body and space < 0.35 * body:
        return True
    letters = [sum(s.text.isalpha() for s in some) for some in (word, then)]
    sums = [any(s.style == "m" for s in some) or not n for some, n in zip((word, then), letters, strict=True)]
    across = last.box[2] - word[0].box[0]
    if first.text in _OPERATES:
        return across < 11 * body and space < body
    told = [s.text for s in word]
    inside = sum(t in "([{" for t in told) > sum(t in ")]}" for t in told)
    if last.text in "+-−±" and (len(word) == 1 or word[-2].text in _OPERATES or word[-2].text in _OPENS):
        return True  # a sign before a number
    if last.text in _OPERATES or last.text in ",;":
        short = sums[1] or letters[1] <= 2
        return short and across < (11 if inside and any(sums) else 5 if last.text in _OPERATES else 0) * body
    return (all(sums) or (inside and any(sums))) and across < 11 * body and space < 0.7 * body


def _split(row: Row, body: float) -> list[_Word]:
    apart: list[tuple[list[Sign], float]] = [([], 0.0)]
    for s in row.spaced():
        if s.text != " ":
            apart[-1][0].append(s)
        elif apart[-1][0]:
            apart.append(([], s.box[2] - s.box[0]))
    out: list[_Word] = []
    for some, before in apart:
        if not some:
            continue
        if out and _together(out[-1].signs, some, row, body):
            out[-1].signs.extend(some)
        else:
            out.append(_Word(some, before))
    if out and out[-1].signs[-1].text == "\u00ad":  # broken at the line's end, or at a hyphen of its own
        half = "".join(s.text for s in out[-1].signs[:-1] if s.text.isalpha()).casefold()
        if half in _HYPHENED:
            out[-1].signs[-1] = replace(out[-1].signs[-1], text="-")
    return out


def _maths(row: Row) -> float:
    """How much of a line is a formula's signs, an accent set apart among them."""
    signs = sum(1 for s in row.signs if s.style == "m" or not s.text.isalpha() or category(s.text) == "Lm")
    return signs / max(len(row.signs), 1)


def _told(line: _Line) -> bool:
    """Whether a line has a word."""
    words = ("".join(s.text for s in w.signs) for w in line.words if w.signs[0].style != "m")
    return bool(_WORDY.search(" ".join(words)))


def _joined(lines: Sequence[Row], body: float) -> list[_Line]:
    """The lines in words. What stands under or over a line, a limit of a sum, an index's own index, a
    hat, the rows of a matrix, is a line of its own on the page and belongs to a word of the line beside
    it: it is joined to that word, or stands between two of them as one."""
    out = [_Line(r, _split(r, body), False) for r in lines]
    for line in out:
        small = max(s.box[3] - s.box[1] for s in line.row.signs) < 0.9 * body
        line.formula = (_maths(line.row) > 0.8 or small) and not _told(line)
    left: list[_Line] = []
    for k, line in enumerate(out):
        above = next((x for x in reversed(out[:k]) if not x.formula), None)
        below = next((x for x in out[k + 1 :] if not x.formula), None)
        to = [_beside(some, above, below, body) for some in _groups(line.row, body)] if line.formula else []
        if not to or None in to:
            left.append(line)  # a line of the text, or a formula on a line of its own, or a part of one
            continue
        made: list[_Word] = []
        for some, (x, word) in zip(_groups(line.row, body), (t for t in to if t), strict=True):
            if word is None:
                # Between two words: a power beside the one before; or a fraction, whose line is drawn.
                before = max((w for w in x.words if w.box[0] < some[0].box[0]), key=lambda w: w.box[2])
                if before in made or some[0].box[0] - before.box[2] < 0.2 * body:
                    word = before
                else:
                    word = _Word([], 0.0)
                    x.words.insert(x.words.index(before) + 1, word)
                    made.append(word)
            word.signs.extend(some)
    for line in left:
        words = line.words[:1]
        for w in line.words[1:]:
            if w.box[0] < words[-1].box[2] - 0.3:
                words[-1].signs.extend(w.signs)  # a limit wider than its sum reaches under the next word
            else:
                w.before = w.box[0] - words[-1].box[2]
                words.append(w)
        line.words = words
    return left


def _groups(row: Row, body: float) -> list[list[Sign]]:
    """The signs of a line that stand together."""
    out: list[list[Sign]] = []
    for s in row.signs:
        if out and s.box[0] - max(t.box[2] for t in out[-1]) < 0.6 * body:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def _beside(
    some: Sequence[Sign], above: _Line | None, below: _Line | None, body: float
) -> tuple[_Line, _Word | None] | None:
    """The line some signs touch from under or over, and its word there, if it is not between two."""
    box = _around([s.box for s in some])
    best: tuple[float, _Line, _Word | None] | None = None
    for x in (above, below):
        if x is None or not x.box[0] <= (box[0] + box[2]) / 2 <= x.box[2] + 0.6 * body:
            continue
        over = [w for w in x.words if w.box[0] - 1.5 < box[2] and w.box[2] + 1.5 > box[0]]
        word = min(over, key=lambda w: abs(w.box[0] + w.box[2] - box[0] - box[2]), default=None)
        if word is None:
            low, top = x.row.base - DOWN * body, x.row.base + UP * body
        else:
            low, top = word.box[1], word.box[3]
        gap = max(low - box[3], box[1] - top)
        if max(s.size for s in some) < 0.85 * body:  # limits, indices
            near = gap < 0.3 * body
        else:  # a matrix's row, between its brackets; a hat; a fraction's half; not the next line of the text
            near = -gap > 0.6 * (box[3] - box[1]) or abs(some[0].base - x.row.base) < 0.95 * body
        if near and (best is None or gap < best[0]):
            best = (gap, x, word)
    return None if best is None else best[1:]


def bar(d: Box) -> bool:
    """Whether what is drawn is a bar down the side of a statement, as some set their theorems."""
    return d[2] - d[0] <= 14 and d[3] - d[1] >= 2.5 * (d[2] - d[0])


def _framings(lines: Sequence[_Line], drawn: Sequence[Box], whole: Box) -> list[Box]:
    """What the page draws among the words and could not be moved with them. A frame around some words of
    a line makes them one; one around it all, or a bar beside it, is no matter."""
    out: list[Box] = []
    wide = whole[2] - whole[0]
    for d in drawn:
        across, tall = d[2] - d[0], d[3] - d[1]
        if tall <= 14 or across <= 3 or d[2] <= whole[0] or d[0] >= whole[2]:
            continue
        if (across <= 8 or across >= 0.97 * wide) and tall >= 30:
            continue
        inside = [
            (line, k)
            for line in lines
            for k, w in enumerate(line.words)
            if d[0] < (w.box[0] + w.box[2]) / 2 < d[2] and d[1] < (w.box[1] + w.box[3]) / 2 < d[3]
        ]
        if not inside:
            if not bar(d):
                out.append(d)
            continue
        line = inside[0][0]
        if line.formula or any(x is not line for x, _k in inside):
            out.append(d)
            continue
        first, last = inside[0][1], inside[-1][1]
        while last + 1 < len(line.words) and line.words[last + 1].box[0] < d[2] + 1.6:
            last += 1  # the full stop after the frame
        while first and line.words[first - 1].box[2] > d[0] - 1.6:
            first -= 1
        one = line.words[first]
        one.signs = [s for w in line.words[first : last + 1] for s in w.signs]
        one.frame = d
        del line.words[first + 1 : last + 1]
    return out


LEAST = 0.6  # how small a formula wider than the column is drawn, to fit in it


def size(lines: Sequence[Row]) -> float:
    """The size of most of the letters of some lines, in points; 0 when there is none."""
    return _size([s for r in lines for s in r.signs])


def setting(lines: Sequence[Row], drawn: Sequence[Box] = ()) -> Setting | None:
    """A statement's words set again in a column a phone shows large enough to read, in the order and with
    the signs of the page; None when it is narrow already, or not plain lines (a diagram, two columns).
    `drawn` is what the page draws among them: a frame around a formula goes with it."""
    body = size(lines)
    if not body:
        return None
    whole = _around([r.box for r in lines])
    wide = whole[2] - whole[0]
    column = COLUMN * body
    if wide <= 1.12 * column:
        return None
    placed: list[Piece] = []
    line: list[tuple[_Word, float, float, float]] = []  # its base, left and scale
    y = 0.0
    x = indent = 0.0

    def close() -> None:
        nonlocal y, line
        if not line:
            return
        up = max((w.box[3] - base) * k for w, base, _left, k in line)
        down = max((base - w.box[1]) * k for w, base, _left, k in line)
        for w, base, left, k in line:
            placed.append(Piece(w.box, left, y + up - (w.box[3] - base) * k, k, w.beside))
        y += up + down + 0.16 * body
        line = []

    alone: list[_Line] = []  # a formula on lines of its own
    joined = _joined(lines, body)
    text = [r for r in joined if _told(r) and 0.85 < _size(r.row.signs) / body < 1.18]
    edge = max((r.box[2] for r in text), default=whole[2]) - 0.02 * wide
    falls = (a.row.base - b.row.base for a, b in itertools.pairwise(text))
    pitch = min((f for f in falls if f > 0.9 * body), default=1.7 * body)
    left_out = _framings(joined, drawn, whole)
    for r in joined:
        ends = ["\u00ad" in {s.text for s in w.signs} for w in r.words]
        spaces = [9.0, *(w.before for w in r.words[1:]), 9.0]
        for w, before, after, end in zip(r.words, spaces, spaces[1:], ends, strict=False):
            w.beside = min(NEAR, 0.45 * before), 0.2 if end else min(NEAR, 0.45 * after)

    def show() -> bool:
        nonlocal y, alone, x, left_out
        if not alone:
            return True
        close()
        box = _around([r.box for r in alone])
        framing = [d for d in left_out if box[1] - 14 < d[1] and d[3] < box[3] + 14]
        left_out = [d for d in left_out if d not in framing]
        box = _around([box, *framing])
        scale = min(1.0, column / (box[2] - box[0]))
        y += 0.2 * body
        placed.append(Piece(box, (column - (box[2] - box[0]) * scale) / 2, y, scale))
        y += (box[3] - box[1]) * scale + 0.35 * body
        alone, x = [], 0.0
        return scale >= LEAST

    last: _Line | None = None
    broken = False  # the line before ends in the middle of a word
    for r, then in zip(joined, [*joined[1:], None], strict=True):
        words, box = r.row.text, r.box
        # The line before goes to the edge: this one's first word had no room there.
        full = last is not None and last.box[2] + 0.3 * body + r.words[0].box[2] - r.words[0].box[0] > edge
        item = _ITEM.match(words)
        if item and not item.group("bullet") and full and last is not None:
            item = item if last.row.text.rstrip()[-1:] in ".;:!?,)" else None  # "de F sur | E."
        goes_on = full and not alone and last is not None and abs(box[0] - last.box[0]) < 1.2 * body
        cases = then is not None and then.row.box[3] > r.row.box[1] + 0.45 * body  # "0 if x < 1 | f(x) ="
        within = box[0] - whole[0] > 0.12 * wide and (_maths(r.row) > 0.5 or not _told(r) or cases)
        if (within or r.formula) and not item and not goes_on:
            alone.append(r)
            last = r
            continue
        if last is not None and r.row.box[3] > last.row.box[1] + 0.45 * body:
            if not alone:
                return None  # two lines at one height, and no telling which comes first
            alone.append(r)  # beside the formula's limits or its fraction
            last = r
            continue
        begins = not full or bool(alone or item)
        if last is not None and not begins:
            there, here = _size(last.row.signs), _size(r.row.signs)
            tall = last.box[1] < last.row.base - 0.3 * body or box[3] > r.row.base + body
            begins = not 0.85 < here / (there or here or 1) < 1.18  # a title, and its text
            begins = begins or last.row.base - r.row.base > (2.1 * body if tall else 1.22 * pitch)
        if not show():
            return None
        if begins:
            close()
            x = indent = min(max(0.0, box[0] - whole[0]), 1.6 * body)
        for k, w in enumerate(r.words):
            where = w.box
            across = where[2] - where[0]
            scale = min(1.0, 1.04 * column / across)
            if scale < LEAST:
                return None
            across *= scale
            space = 0.0 if not line or (broken and not k) else w.before if k else 0.28 * body
            if line and x + space + across > column:
                half = line.pop() if broken and not k and len(line) > 1 else None
                close()
                x, space = indent if indent + across <= 1.04 * column else 0.0, 0.0
                if half:  # a word broken at the end of the page's line, whole again
                    line.append((half[0], half[1], x, half[3]))
                    x += (half[0].box[2] - half[0].box[0]) * half[3]
            line.append((w, r.row.base, x + space, scale))
            x += space + across
        tail = r.words[-1].signs[-2:]
        broken = tail[-1].text == "\u00ad" or (
            len(tail) > 1 and tail[1].text == "-" and tail[0].text.isalpha()
        )
        last = r
    if not show() or left_out:
        return None
    close()
    across = max(p.left + (p.box[2] - p.box[0]) * p.scale for p in placed)
    return Setting(max(column, across), y, tuple(placed))


# -- a deck's slides ---------------------------------------------------------------------------------

SLIDES_MOST = 20
SLIDE_WORDS = 12  # words under a title for the slide to say something about it
_NO_TITLE = re.compile(
    r"^\W*(?:outline|agenda|plan|contents?|table of contents|sommaire|indice|índice|summary|recap|review|"
    r"questions?|q ?& ?a|references?|bibliograph\w*|thank\w*|merci|grazie|gracias|the end|fin|fine|appendix|"
    r"annexe|today|overview|introduction|conclusions?|break|credits)\W*$|"
    r"\b(?:administrati\w+|copyright|logistics|schedule|next week|la semaine prochaine|"
    r"homework|announcements?|assignments?|grading|staff|assistants?|"
    r"midterms?|enrol\w+|instructors?|office hours|due|due date|evaluation|modalités|calendrier)\b",
    re.I,
)


@dataclass(frozen=True)
class Slide:
    page: int
    where: tuple[Box, ...]  # its title's lines
    title: str
    lines: tuple[Row, ...]
    marks: int  # what is drawn on it
    size: tuple[float, float]


def _formula(title: str) -> bool:
    """Whether a title is a formula with some words, which no list of titles can show as it is."""
    signs = sum(1 for ch in title if ch in "∑∏∫√′^_" or (ch in _OPERATES and ch not in "-·"))
    return signs >= 2 or (signs == 1 and len(_WORDY.findall(title)) < 3)


def titled(slides: Sequence[Slide]) -> list[Said]:
    """The slides to know by their title, hidden: one for each title, the last of those it is on, which
    is the whole of a slide that builds up. None when the deck has too few titles to choose from."""
    last: dict[str, Said] = {}
    for s in slides:
        title = " ".join(s.title.split()).strip(" .:;–—-*")
        if not 6 <= len(title) <= 90 or not _WORDY.search(title) or _NO_TITLE.match(title):
            continue
        if _COURSE_HEAD.match(title) or _formula(title):
            continue
        if any("\ue000" <= ch <= "\uf8ff" or ch == "\ufffd" or not ch.isprintable() for ch in title):
            continue
        words = sum(len(r.text.split()) for r in s.lines)
        if words - len(title.split()) < SLIDE_WORDS and s.marks < 6:
            continue
        wide, high = s.size
        last[title.casefold()] = Said(s.page, (0, 0, wide, high), title, ((title, s.where),), 2)
    out = sorted(last.values(), key=lambda s: s.page)
    if len(out) < 4:
        return []
    return out if len(out) <= SLIDES_MOST else [out[i * len(out) // SLIDES_MOST] for i in range(SLIDES_MOST)]
