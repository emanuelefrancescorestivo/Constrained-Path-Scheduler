"""
A card's formulas as a game reads them (DECISIONS.md D307): where the mathematics is in a
text, which piece of a formula can be left out, pieces that look right and are not, and
whether what a student typed is the same piece written another way.

Pure: text in, text out; nothing is asked of a model. A formula is read into a tree with the
place of each part in its source, by the ordinary rules of algebra as LaTeX writes them.

**The same, written another way.** `2(a+b)` and `2a + 2b`, `\\frac{1}{2}x` and `x/2`, are one
answer. The two trees are given numbers for their letters, the same for both and drawn from
the letters' names, and compared (`same`). What is no arithmetic (a sum's limits, `P(A | B)`,
an integral) is a number drawn from its parts' numbers, so it is equal when its parts are.
A transpose means matrices, whose product does not commute: there the order of the factors
counts. What cannot be read is compared as text. Two different formulas would have to agree
at two random points to pass for one; one formula written in a way these rules do not know
is refused, so the game lets the student say it was right.

**Near misses.** A sign turned, an exponent one off, a fraction upside down, a square
dropped, `P(A | B)` for `P(B | A)`: what one gets wrong. Each is checked to differ from the
piece before it is offered.
"""

from __future__ import annotations

import functools
import hashlib
import math
import random
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

GAP = "\\gapbox"  # what stands for the piece left out; `web/mathml.py` draws it


# What is mathematics in a card's text: what stands between two marks.
_OPENING = re.compile(r"\$\$|\\\[|\\\(|\$")
_CLOSED_BY = {"$$": "$$", "\\[": "\\]", "\\(": "\\)"}
_IN_LINE = re.compile(r"\$([^$\n]{1,400}?)\$")
_MARK = re.compile(r"[\\^_]")
_ENVIRONMENT = re.compile(r"\\begin\{(\w+\*?)\}")
# A run of signs around marks: commands with their groups, scripts, letters alone, digits, signs.
_RUN_TOKEN = re.compile(
    # a command and its groups
    r"\\[A-Za-z]+\*?(?:\[[^\]\n]{0,20}\])?(?:\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})*"
    r"|[\^_](?:\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\\[A-Za-z]+|.)"  # a script
    r"|\\[^A-Za-z]"  # \, \{ and the like
    r"|\{(?:[^{}]|\{[^{}]*\})*\}"  # a group
    r"|(?<![A-Za-z])(?:d[xyzt]|[A-Za-z])(?![A-Za-z])"  # a letter alone, or an integral's dx
    r"|[0-9]+(?:[.,][0-9]+)?"
    r"|[ \t]+"
    r"|[=+\-−*/<>|()\[\]:,.'′″!≤≥≠≈≡∈∉⊂⊆⊃⊇∪∩→←↦⇒⇔×·∘∑∏∫∞∂∇±∓αβγδεϵζηθϑικλμνξπρσςτυφϕχψωΓΔΘΛΞΠΣΦΨΩℝℕℤℚℂ]",
    re.S,
)


def _runs(text: str) -> list[tuple[str, bool]]:
    """The text cut into prose and runs of mathematics (each holding a mark of LaTeX)."""
    out: list[tuple[str, bool]] = []
    unclosed: set[str] = set()

    def token(at: int) -> int:
        """Where the piece of a formula that begins here ends; `at` itself where none does."""
        begun = _ENVIRONMENT.match(text, at)
        if begun and begun[1] not in unclosed:  # an environment, whole
            closed = f"\\end{{{begun[1]}}}"
            end = text.find(closed, begun.end())
            if end >= 0:
                return end + len(closed)
            unclosed.add(begun[1])  # and the text is not read to its end again for the next one
        m = _RUN_TOKEN.match(text, at)
        return m.end() if m else at

    at, n = 0, len(text)
    prose_from = 0
    while at < n:
        # A run never begins inside a word: "snake_case" is not a subscript.
        if token(at) == at or (at > 0 and text[at - 1].isalnum() and text[at] in "^_{"):
            at += 1
            continue
        # Extend a run over consecutive tokens.
        start, end, marked = at, at, False
        while (after := token(end)) > end:
            marked = marked or _MARK.search(text, end, after) is not None
            end = after
        if marked:
            # Trim spaces and a sentence's punctuation off the run's ends.
            s, e = start, end
            while s < e and text[s] in " \t,.;:":
                s += 1
            while e > s and text[e - 1] in " \t,.;:" and text[e - 2 : e - 1] != "\\":
                e -= 1
            if s > prose_from:
                out.append((text[prose_from:s], False))
            out.append((text[s:e], True))
            prose_from = e
        at = max(end, at + 1)
    if prose_from < n:
        out.append((text[prose_from:], False))
    return out


def between_marks(text: str) -> Iterator[tuple[int, int, str, str]]:
    """What stands between the marks of mathematics, in order: where it begins and ends, marks included, the
    mark that opens it and what is inside. A closing mark that the text has no more of is looked for once: to
    the end from each of many left open, a text of them took a time that grew as the square of its length
    (AUDIT 328)."""
    at = 0
    unclosed: set[str] = set()
    while opened := _OPENING.search(text, at):
        begins, mark = opened.start(), opened.group()
        at = begins + 1
        if mark == "$":
            if alone := _IN_LINE.match(text, begins):
                at = alone.end()
                yield begins, at, mark, alone.group(1)
        elif mark not in unclosed:
            end = text.find(_CLOSED_BY[mark], opened.end() + 1)  # a sign inside, at least
            if end < 0:
                unclosed.add(mark)
                continue
            at = end + 2
            yield begins, at, mark, text[opened.end() : end]


def segments(text: str) -> list[tuple[str, str]]:
    """The text as ("prose", words), ("inline", latex) and ("block", latex) parts."""
    parts: list[tuple[str, str]] = []
    at = 0
    for begins, ends, mark, body in between_marks(text):
        if (
            mark == "$"
            and not _MARK.search(body)
            and not re.search(r"[=+<>]", body)
            and (body[:1].isspace() or body[-1:].isspace())
        ):
            continue  # "$5 and $10" is money
        if begins > at:
            parts.extend(_undelimited(text[at:begins]))
        parts.append(("block" if mark in ("$$", "\\[") else "inline", body))
        at = ends
    if at < len(text):
        parts.extend(_undelimited(text[at:]))
    # A formula alone on a card is set apart.
    content = [p for p in parts if not (p[0] == "prose" and not p[1].strip())]
    if len(content) == 1 and content[0][0] == "inline":
        parts = [("block", content[0][1])]
    return parts


def _undelimited(text: str) -> list[tuple[str, str]]:
    return [("inline" if maths else "prose", part) for part, maths in _runs(text)]


# -- a formula read ----------------------------------------------------------------------------

_TOKEN = re.compile(r"\\[A-Za-z]+\*?|\\.|\d+(?:\.\d+)?|[^\W\d_]|.", re.S)
_RELATIONS = {
    "=": "=", "\\equiv": "=", "≡": "=", "\\coloneqq": "=", "<": "<", "\\lt": "<", ">": ">", "\\gt": ">",
    "\\le": "≤", "\\leq": "≤", "≤": "≤", "\\leqslant": "≤", "\\ge": "≥", "\\geq": "≥", "≥": "≥",
    "\\geqslant": "≥", "\\ne": "≠", "\\neq": "≠", "≠": "≠", "\\approx": "≈", "≈": "≈", "\\sim": "∼", "~": "∼",
    "\\simeq": "≃", "\\cong": "≅", "\\propto": "∝", "∝": "∝", "\\to": "→", "\\rightarrow": "→", "→": "→",
    "\\mapsto": "↦", "\\Rightarrow": "⇒", "\\implies": "⇒", "⇒": "⇒", "\\iff": "⇔", "\\Leftrightarrow": "⇔",
    "⇔": "⇔", "\\in": "∈", "∈": "∈", "\\notin": "∉", "∉": "∉", "\\subset": "⊂", "⊂": "⊂", "\\subseteq": "⊆",
    "⊆": "⊆", "\\supset": "⊃", "\\supseteq": "⊇", "\\perp": "⊥", "\\ll": "≪", "\\gg": "≫",
}  # fmt: skip
_TURNED = {">": "<", "≥": "≤", "⊃": "⊂", "⊇": "⊆", "≫": "≪"}  # read the other way round, the same thing
_EITHER_WAY = frozenset("=≠≈≃≅⇔⊥")
_PLUS = {"+": 1, "-": -1, "−": -1, "–": -1}
_PLUS_MINUS = {"\\pm": "±", "±": "±", "\\mp": "∓", "∓": "∓"}
_OTHER_OPS = {
    "\\cup": "∪", "∪": "∪", "\\cap": "∩", "∩": "∩", "\\setminus": "∖", "\\oplus": "⊕", "\\otimes": "⊗",
    "\\land": "∧", "\\wedge": "∧", "\\lor": "∨", "\\vee": "∨", "\\circ": "∘", "∘": "∘", "\\ast": "∗",
}  # fmt: skip
_TIMES = frozenset(("\\cdot", "\\times", "*", "·", "×", "⋅"))
_OPENS = {
    "(": ")",
    "[": "]",
    "\\{": "\\}",
    "\\langle": "\\rangle",
    "\\lfloor": "\\rfloor",
    "\\lceil": "\\rceil",
}
_CLOSES = frozenset(_OPENS.values())
_BARS = {"|": "abs", "\\vert": "abs", "\\lvert": "abs", "\\rvert": "abs", "\\mid": "abs", "\\|": "norm",
         "\\Vert": "norm", "\\lVert": "norm", "\\rVert": "norm", "‖": "norm"}  # fmt: skip
_SPLITS = frozenset((",", ";", ":", "\\colon"))
_NOTHING = frozenset(
    ("\\left", "\\right", "\\middle", "\\big", "\\Big", "\\bigg", "\\Bigg", "\\bigl", "\\bigr", "\\Bigl",
     "\\Bigr", "\\,", "\\;", "\\:", "\\!", "\\ ", "\\quad", "\\qquad", "\\displaystyle", "\\textstyle",
     "\\limits", "\\nolimits", "\\thinspace", "\\enspace", "\\medspace", "~")
)  # fmt: skip
_BIG = {"\\sum": "∑", "∑": "∑", "\\prod": "∏", "∏": "∏", "\\int": "∫", "∫": "∫", "\\iint": "∬", "\\oint": "∮",
        "\\bigcup": "⋃", "\\bigcap": "⋂", "\\lim": "lim", "\\max": "max", "\\min": "min", "\\sup": "sup",
        "\\inf": "inf", "\\argmax": "argmax", "\\argmin": "argmin", "\\limsup": "limsup",
        "\\liminf": "liminf"}  # fmt: skip
_FUNCTIONS = frozenset(
    ("\\sin", "\\cos", "\\tan", "\\cot", "\\sec", "\\csc", "\\arcsin", "\\arccos", "\\arctan", "\\sinh",
     "\\cosh", "\\tanh", "\\log", "\\ln", "\\lg", "\\exp", "\\det", "\\dim", "\\ker", "\\deg", "\\gcd",
     "\\Pr", "\\arg", "\\sgn", "\\tr", "\\rank")
)  # fmt: skip
_STYLES = frozenset(
    ("\\mathbf", "\\mathbb", "\\mathcal", "\\mathscr", "\\mathfrak", "\\mathit", "\\boldsymbol", "\\bm",
     "\\vec", "\\overrightarrow", "\\underline")
)  # fmt: skip
_WORDS = frozenset(
    ("\\text", "\\mathrm", "\\operatorname", "\\textrm", "\\textbf", "\\mathsf", "\\mathtt", "\\mbox",
     "\\textit", "\\textnormal")
)  # fmt: skip
_ACCENTS = {"\\hat": "hat", "\\widehat": "hat", "\\bar": "bar", "\\overline": "bar", "\\tilde": "tilde",
            "\\widetilde": "tilde", "\\dot": "dot", "\\ddot": "ddot"}  # fmt: skip
_FRACTIONS = frozenset(("\\frac", "\\dfrac", "\\tfrac", "\\cfrac"))
_TRANSPOSE = frozenset(("T", "\\top", "⊤", "\\intercal", "\\dagger", "\\prime"))


def _greek() -> dict[str, str]:
    names = (
        "alpha beta gamma delta epsilon zeta eta theta iota kappa lamda mu nu xi pi rho sigma tau upsilon "
        "phi chi psi omega"
    )
    found: dict[str, str] = {}
    for name in names.split():
        spelt = "lambda" if name == "lamda" else name
        small = unicodedata.lookup(f"GREEK SMALL LETTER {name.upper()}")
        found[f"\\{spelt}"] = found[small] = small
        found[f"\\var{spelt}"] = small
        capital = unicodedata.lookup(f"GREEK CAPITAL LETTER {name.upper()}")
        found[f"\\{spelt.capitalize()}"] = found[capital] = capital
    return {**found, "ϵ": "ε", "ϕ": "φ", "ϑ": "θ", "ϱ": "ρ", "ς": "σ"}


_GREEK = _greek()
_GREEK_LETTERS = frozenset(_GREEK.values())

Node = tuple  # (what it is, its parts…): ("num", 2.0), ("var", "x"), ("add", ((1, node), …)) and so on


class Unread(ValueError):
    """The formula could not be read."""


@dataclass(frozen=True)
class Part:
    """A piece of a formula: what it is there (a numerator, an exponent, a side…), its place in
    the source and how many signs it has."""

    kind: str
    start: int
    end: int
    size: int


class _Reader:
    """A formula into a tree, by the rules of algebra as LaTeX writes them."""

    def __init__(self, latex: str) -> None:
        self.source = latex
        self.tokens: list[str] = []
        self.places: list[tuple[int, int]] = []
        for m in _TOKEN.finditer(latex):
            if m.group(0).isspace() or m.group(0) in _NOTHING:
                continue
            if m.group(0) == "." and self.source[: m.start()].rstrip().endswith(("\\left", "\\right")):
                continue
            self.tokens.append(m.group(0))
            self.places.append(m.span())
        self.at = 0
        self.depth = 0
        self.parts: list[Part] = []

    def peek(self, ahead: int = 0) -> str | None:
        i = self.at + ahead
        return self.tokens[i] if i < len(self.tokens) else None

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise Unread("ended early")
        self.at += 1
        return token

    def need(self, token: str) -> None:
        if self.take() != token:
            raise Unread(f"{token} was expected")

    def note(self, kind: str, start: int, end: int) -> None:
        """The tokens from `start` to `end` are a piece that could be left out."""
        while end - start > 1 and self.tokens[start] == "{" and self._closes(start) == end - 1:
            start, end = start + 1, end - 1
        if end > start:
            size = sum(1 for t in self.tokens[start:end] if t not in "{}")
            self.parts.append(Part(kind, self.places[start][0], self.places[end - 1][1], size))

    def _closes(self, start: int) -> int:
        depth = 0
        for i in range(start, len(self.tokens)):
            depth += {"{": 1, "}": -1}.get(self.tokens[i], 0)
            if depth == 0:
                return i
        return -1

    # -- the grammar --------------------------------------------------------------------------

    def whole(self) -> Node:
        node = self.listed(())
        if self.peek() is not None:
            raise Unread("left over")
        return node

    def listed(self, stops: tuple[str, ...]) -> Node:
        """Relations with commas or bars between them: `x, y` and `A | B`."""
        self.depth += 1
        if self.depth > 30:
            raise Unread("nested too deep")
        items, seps = [self.relation(stops)], []
        while (token := self.peek()) is not None and token not in stops:
            if token in _SPLITS or token in _BARS:
                seps.append("|" if token in _BARS else ",")
                self.take()
                items.append(self.relation(stops))
            else:
                raise Unread(f"{token} was not expected")
        self.depth -= 1
        return items[0] if len(items) == 1 else ("fn", "list" + "".join(seps), *items)

    def relation(self, stops: tuple[str, ...]) -> Node:
        begins = [self.at]
        first = self.sum(stops)
        chain: list[tuple[str, Node]] = []
        before = self.at
        while (token := self.peek()) in _RELATIONS and token not in stops:
            self.take()
            begins.append(self.at)
            side = self.sum(stops)
            self.note("side", begins[-1], self.at)
            chain.append((_RELATIONS[token or ""], side))
        if not chain:
            return first
        # The name of what is defined is no question: the first side is one only when it is the longer.
        if before - begins[0] > 3 >= self.at - begins[1]:
            self.note("side", begins[0], before)
        node = first
        for op, side in chain:
            left, right = node, side
            if op in _TURNED:
                op, left, right = _TURNED[op], right, left
            node = ("either" if op in _EITHER_WAY else "fn", op, left, right)
        return node

    def sum(self, stops: tuple[str, ...]) -> Node:
        terms: list[tuple[int, Node]] = []
        spans: list[tuple[int, int]] = []
        sign = 1
        while self.peek() in _PLUS:
            sign *= _PLUS[self.take()]
        lead = self.at
        node = self.product(stops)
        spans.append((lead, self.at))
        terms.append((sign, node))
        while (token := self.peek()) is not None and token not in stops:
            if token in _PLUS:
                sign = 1
                while self.peek() in _PLUS:
                    sign *= _PLUS[self.take()]
                start = self.at
                terms.append((sign, self.product(stops)))
                spans.append((start, self.at))
            elif token in _PLUS_MINUS or token in _OTHER_OPS:
                op = _PLUS_MINUS.get(token) or _OTHER_OPS[token]
                self.take()
                start = self.at
                right = self.product(stops)
                spans.append((start, self.at))
                kind = "either" if op in "∪∩∧∨" else "fn"
                terms = [(1, (kind, op, ("add", tuple(terms)), right))]
            else:
                break
        if len(spans) > 1:
            for start, end in spans:
                self.note("term", start, end)
        return terms[0][1] if terms == [(1, terms[0][1])] else ("add", tuple(terms))

    def _factor_next(self, stops: tuple[str, ...]) -> bool:
        token = self.peek()
        return not (
            token is None
            or token in stops
            or token in _RELATIONS
            or token in _PLUS
            or token in _PLUS_MINUS
            or token in _OTHER_OPS
            or token in _SPLITS
            or token in _CLOSES
            or token in _BARS
            or token in ("}", "&", "\\\\", "\\end", "^", "_", "!")
        )

    def _bars_open(self, stops: tuple[str, ...]) -> bool:
        """Whether the bar that comes next opens a size (‖x‖ ‖y‖) rather than stands between two things
        (A | B): one that opens has another to close it before the bracket around them ends."""
        token = self.peek()
        if token not in _BARS or token in stops:
            return False
        bars, depth = 0, 0
        for t in self.tokens[self.at :]:
            if t in _OPENS or t == "{":
                depth += 1
            elif t in _CLOSES or t == "}":
                depth -= 1
                if depth < 0:
                    break
            elif depth == 0 and t in _BARS and _BARS[t] == _BARS[token]:
                bars += 1
        return bars >= 2 and bars % 2 == 0

    def product(self, stops: tuple[str, ...], short: bool = False) -> Node:
        """Factors one after another, with or without a sign between them. `short`: a function's
        argument written without brackets, which ends at a sign or at the next function."""
        factors: list[Node] = []
        spans: list[tuple[int, int]] = []
        begin = self.at
        factors.append(self.power(stops))
        spans.append((begin, self.at))
        while True:
            token = self.peek()
            if token in _TIMES and not short and token not in stops:
                self.take()
                start = self.at
                factors.append(self.power(stops))
                spans.append((start, self.at))
            elif token == "/" and not short:
                self.take()
                start = self.at
                over = self.power(stops)
                self.note("under", start, self.at)
                factors.append(("inverse", over))
            elif self._bars_open(stops) or (
                self._factor_next(stops) and not (short and token in _FUNCTIONS | _BIG.keys())
            ):
                start = self.at
                factors.append(self.power(stops))
                spans.append((start, self.at))
            else:
                break
        whole: list[tuple[int, int]] = []
        for start, end in spans:
            # A name and the bracket right after it are one piece: f(x), never "f" and "(x)".
            if (
                whole
                and self.tokens[start] in _OPENS
                and whole[-1][1] == start
                and self.tokens[start - 1] != ")"
            ):
                whole[-1] = (whole[-1][0], end)
            else:
                whole.append((start, end))
        if not short and len(whole) > 1:
            for start, end in whole:
                measure = self.tokens[start] == "d" and end - start == 2  # "dx" is asked by nobody
                if not self.tokens[start][0].isdigit() and not measure:
                    self.note("factor", start, end)
        return factors[0] if len(factors) == 1 else ("mul", tuple(factors))

    def argument(self) -> Node:
        """What a command or a script takes: a group, a bracket typed for one, or one sign."""
        token = self.peek()
        if token == "{":
            self.take()
            if self.peek() == "}":
                self.take()
                return ("var", "")
            node = self.listed(("}",))
            self.need("}")
            return node
        if token in _PLUS:  # x^-1, as one types it
            return ("add", ((_PLUS[self.take()], self.argument()),))
        if token in ("*", "\\ast", "\\star", "∗"):
            self.take()
            return ("var", "∗")
        return self.atom(())

    def power(self, stops: tuple[str, ...]) -> Node:
        token = self.peek()
        if token in _BIG:
            return self.big(stops)
        if token in _FUNCTIONS:
            return self.function(stops)
        return self.scripts(self.atom(stops))

    def scripts(self, node: Node) -> Node:
        while (token := self.peek()) in ("^", "_", "'", "′", "!"):
            self.take()
            if token == "!":
                node = ("fn", "!", node)
            elif token in ("'", "′"):
                node = ("fn", "prime", node)
            elif token == "_":
                kept = len(self.parts)
                node = ("fn", "sub", node, self.argument())
                del self.parts[kept:]  # an index is part of its letter's name, never left out alone
            else:
                start = self.at
                written = self.peek()
                bare = (
                    self.tokens[start + 1] if written == "{" and self._closes(start) == start + 2 else written
                )
                over = self.argument()
                self.note("exponent", start, self.at)
                if bare in _TRANSPOSE:
                    node = ("fn", "transpose", node)
                elif bare in ("*", "\\ast", "\\star", "∗"):
                    node = ("fn", "star", node)
                else:
                    node = ("pow", node, over)
        return node

    def limits(self) -> tuple[Node, Node]:
        low: Node = ("var", "")
        high: Node = ("var", "")
        while (token := self.peek()) in ("_", "^"):
            self.take()
            start = self.at
            node = self.argument()
            self.note("limit", start, self.at)
            if token == "_":
                low = node
            else:
                high = node
        return low, high

    def big(self, stops: tuple[str, ...]) -> Node:
        name = _BIG[self.take()]
        low, high = self.limits()
        start = self.at
        if not self._factor_next(stops) and self.peek() not in _BARS:
            return ("fn", name, low, high)
        body = self.product(stops)
        self.note("body", start, self.at)
        return ("fn", name, low, high, body)

    def function(self, stops: tuple[str, ...]) -> Node:
        name = {"\\ln": "log", "\\lg": "log"}.get(self.peek() or "", (self.peek() or "")[1:])
        self.take()
        over: Node | None = None
        under: Node | None = None
        while (token := self.peek()) in ("^", "_"):
            self.take()
            if token == "^":
                over = self.argument()
            else:
                under = self.argument()
        if self.peek() in _OPENS or self.peek() == "{":
            inside = self.atom(stops)
        elif self._factor_next(stops) or self.peek() in _BARS:
            inside = self.product(stops, short=True)
        else:
            inside = ("var", "")
        node: Node = ("pow", ("num", math.e), inside) if name == "exp" else ("fn", name, inside)
        if under is not None:
            node = ("fn", "base", node, under)
        return node if over is None else ("pow", node, over)

    def atom(self, stops: tuple[str, ...]) -> Node:
        token = self.take()
        if token == "{":
            node = self.listed(("}",))
            self.need("}")
            return node
        if token in _OPENS:
            closing = _OPENS[token]
            start = self.at
            # An interval may close on the other bracket: [0, 1).
            also = {")": "]", "]": ")"}.get(closing, closing)
            if self.peek() in (closing, also):
                self.take()
                return ("var", "()")
            node = self.listed((closing, also))
            if self.at - start > 1:
                self.note("inside", start, self.at)
            closed = self.take()
            if token == "(" and closed == ")" and not (node[0] == "fn" and str(node[1]).startswith("list")):
                return node
            return node if token == "[" and closed == "]" else ("fn", f"{token}{closed}", node)
        if token in _BARS:
            closing_bars = tuple(b for b, kind in _BARS.items() if kind == _BARS[token])
            node = self.relation(closing_bars)
            if self.peek() not in closing_bars:
                raise Unread("a bar left open")
            self.take()
            return ("fn", _BARS[token], node)
        if token[0].isdigit():
            return ("num", float(token))
        if token in _FRACTIONS:
            pieces = []
            for kind in ("over", "under"):
                start = self.at
                if (self.peek() or "").isdigit() and len(self.peek() or "") > 1:
                    raise Unread("a fraction of two digits without braces")
                pieces.append(self.argument())
                self.note(kind, start, self.at)
            return ("mul", (pieces[0], ("inverse", pieces[1])))
        if token == "\\binom":
            return ("fn", "binom", self.argument(), self.argument())
        if token in ("\\sqrt", "√"):
            index: Node = ("num", 2.0)
            if self.peek() == "[":
                self.take()
                index = self.listed(("]",))
                self.need("]")
            start = self.at
            inside = self.argument()
            self.note("root", start, self.at)
            return ("pow", inside, ("inverse", index))
        if token in _STYLES:
            return self.argument()
        if token in _WORDS:
            self.need("{")
            words = []
            while (t := self.take()) != "}":
                words.append(t)
            return ("var", "".join(words))
        if token in _ACCENTS:
            return ("fn", _ACCENTS[token], self.argument())
        if token == "\\begin":
            start = self.at - 1
            depth = 1
            while depth:
                t = self.take()
                depth += {"\\begin": 1, "\\end": -1}.get(t, 0)
            self.argument()
            return ("var", "".join(self.tokens[start : self.at]))
        # ∂f and dx are one thing each, so that dy/dx is a quotient of two of them.
        if token in ("\\partial", "∂") and self._factor_next(stops):
            return ("fn", "∂", self.scripts(self.atom(stops)))
        if (
            token == "d"
            and (self.peek() or "").isalpha()
            and self.places[self.at][0] == self.places[self.at - 1][1]
        ):
            return ("fn", "d", self.atom(stops))
        if token in _GREEK:
            letter = _GREEK[token]
            return ("num", math.pi) if letter == "π" else ("var", letter)
        if token.startswith("\\") and token[1:].isalpha():
            return ("var", token)
        if token.isalpha():
            return ("num", math.e) if token == "e" else ("var", token)
        if token in ("∞", "∂", "∇", "ℓ", "∅", "…", "%", "\\%", "°", "?", "∀", "∃"):
            return ("var", {"\\%": "%"}.get(token, token))
        raise Unread(f"{token} was not expected")


# -- the same, written another way ----------------------------------------------------------------


def _draw(seed: int, *parts: object) -> complex:
    """A number between 1.2 and 2.8 drawn from what it stands for: the same parts, the same number."""
    said = "\x1f".join(
        f"{p.real:.7g},{p.imag if abs(p.imag) > 1e-7 else 0:.7g}" if isinstance(p, complex) else str(p)
        for p in parts
    )
    digest = hashlib.sha256(f"{seed}\x1e{said}".encode()).digest()
    return complex(1.2 + 1.6 * int.from_bytes(digest[:7], "big") / 2**56)


def _walk(node: Node) -> Iterable[Node]:
    yield node
    for part in node[1:]:
        if not isinstance(part, tuple):
            continue
        if part and isinstance(part[0], str):
            yield from _walk(part)
        else:
            for child in part:  # an "add"'s (sign, node) pairs, a "mul"'s nodes
                yield from _walk(child[1] if isinstance(child[0], int) else child)


def _value(node: Node, seed: int, matrices: bool) -> complex:
    kind = node[0]
    if kind == "num":
        return complex(node[1])
    if kind == "var":
        return _draw(seed, "var", node[1])
    if kind == "add":
        return complex(sum(sign * _value(n, seed, matrices) for sign, n in node[1]))
    if kind == "mul":
        if matrices:
            alone, kept = complex(1), list[complex]()
            for n in node[1]:
                scalar = not any(
                    v[0] == "var" and v[1][:1].isalpha() and v[1] not in _GREEK_LETTERS for v in _walk(n)
                )
                if scalar:
                    alone *= _value(n, seed, matrices)
                else:
                    kept.append(_value(n, seed, matrices))
            if not kept:
                return alone
            return alone * (kept[0] if len(kept) == 1 else _draw(seed, "product", *kept))
        out = complex(1)
        for n in node[1]:
            out *= _value(n, seed, matrices)
        return out
    if kind == "inverse":
        return 1 / _value(node[1], seed, matrices)
    if kind == "pow":
        return _value(node[1], seed, matrices) ** _value(node[2], seed, matrices)
    values = [_value(n, seed, matrices) for n in node[2:]]
    if kind == "either":
        values.sort(key=lambda v: (v.real, v.imag))
    return _draw(seed, node[1], *values)


def _read(latex: str) -> Node | None:
    try:
        return _Reader(latex).whole()
    except (Unread, RecursionError):
        return None


def _plain(latex: str) -> str:
    return re.sub(r"\\(?:left|right|,|;|!|:|quad|qquad)(?![A-Za-z])|[\s{}$]", "", latex)


_ASCII = re.compile(r"(?<![\\A-Za-z])([A-Za-z]{2,})(?![A-Za-z])")
_TYPED = {"inf": "\\infty", "infty": "\\infty", "infinity": "\\infty", "sqrt": "\\sqrt", "transpose": "\\top"}


def typed(text: str) -> str:
    """What a student typed as LaTeX: the signs of mathematics off its ends, `sqrt(x)`, `lambda`
    and `exp(-x)` written without a backslash as the commands they name."""
    text = re.sub(r"^\s*(?:\$\$?|\\[(\[])|(?:\$\$?|\\[)\]])\s*$", "", text.strip()).strip()

    def word(m: re.Match[str]) -> str:
        name = m.group(1)
        command = f"\\{name}"
        if name in _TYPED:
            return _TYPED[name] + " "
        known = command in _FUNCTIONS or command in _BIG or command in _GREEK
        return command + " " if known else name

    text = _ASCII.sub(word, text).replace("<=", "\\le ").replace(">=", "\\ge ").replace("!=", "\\ne ")
    return re.sub(r"\\sqrt\s*\(([^()]*)\)", r"\\sqrt{\1}", text)


def same(a: str, b: str) -> bool:
    """Whether two pieces of a formula are one, written in two ways."""
    if _plain(a) == _plain(b):
        return bool(_plain(a))
    left, right = _read(a), _read(b)
    if left is None or right is None:
        return False
    matrices = any(n[0] == "fn" and n[1] == "transpose" for tree in (left, right) for n in _walk(tree))
    try:
        for seed in (1, 2):
            x, y = _value(left, seed, matrices), _value(right, seed, matrices)
            if abs(x - y) > 1e-6 * max(1.0, abs(x), abs(y)):
                return False
    except (ArithmeticError, ValueError):
        return False
    return True


# -- the piece left out ----------------------------------------------------------------------------

# How often each kind of piece is the one left out: what a formula is remembered wrong by.
_WEIGHT = {"side": 3, "term": 3, "over": 3, "under": 3, "exponent": 3, "root": 2, "inside": 2, "body": 2,
           "limit": 1, "factor": 1}  # fmt: skip
PIECE_MOST = 16  # signs of a piece, so that four fit a phone
LEAST = 4  # signs a formula needs, for a gap to leave something to go by


@dataclass(frozen=True)
class Gap:
    """A formula with one of its pieces left out."""

    kind: str
    piece: str
    shown: str  # the formula, `GAP` where the piece was


@functools.lru_cache(maxsize=4096)
def gaps(latex: str) -> tuple[Gap, ...]:
    """The pieces of a formula that can be left out, each once; none when it cannot be read or
    is too short to say anything without one."""
    reader = _Reader(latex)
    try:
        reader.whole()
    except (Unread, RecursionError):
        return ()
    total = sum(1 for t in reader.tokens if t not in "{}")
    if total < LEAST:
        return ()
    out: dict[tuple[int, int], Gap] = {}
    for part in reader.parts:
        if not 1 <= part.size <= PIECE_MOST or total - part.size < 2 or (part.start, part.end) in out:
            continue
        piece = latex[part.start : part.end].strip()
        # A piece that the rest of the formula shows whole asks nothing; a single sign may repeat.
        rest = latex[: part.start] + " " + latex[part.end :]
        if part.size > 2 and _plain(piece) in _plain(rest):
            continue
        shown = f"{latex[: part.start]}{{{GAP}}}{latex[part.end :]}"
        out[part.start, part.end] = Gap(part.kind, piece, shown)
    return tuple(out.values())


def pick(found: Sequence[Gap], rng: random.Random) -> Gap | None:
    """One of a formula's gaps, by how much each is worth asking."""
    if not found:
        return None

    def worth(gap: Gap) -> float:
        alone = len(_TOKEN.findall(_plain(gap.piece))) == 1 and gap.kind in ("term", "factor", "side")
        return _WEIGHT.get(gap.kind, 1) * (0.3 if alone else 1)

    return rng.choices(found, [worth(g) for g in found])[0]


_SWAPS = {
    "\\sin": "\\cos", "\\cos": "\\sin", "\\tan": "\\cot", "\\sinh": "\\cosh", "\\cosh": "\\sinh",
    "\\max": "\\min", "\\min": "\\max", "\\sup": "\\inf", "\\inf": "\\sup", "\\sum": "\\prod",
    "\\prod": "\\sum", "\\cup": "\\cap", "\\cap": "\\cup", "\\land": "\\lor", "\\lor": "\\land",
    "\\le": "\\ge", "\\ge": "\\le", "\\leq": "\\geq", "\\geq": "\\leq", "<": ">", ">": "<", "+": "-",
    "-": "+", "\\log": "\\exp", "\\ln": "\\exp", "\\exp": "\\log", "\\forall": "\\exists",
    "\\subset": "\\supset", "\\subseteq": "\\supseteq", "\\mu": "\\sigma", "\\sigma": "\\mu",
    "\\alpha": "\\beta", "\\beta": "\\alpha", "T": "{-1}", "\\top": "{-1}", "\\infty": "0", "0": "1",
}  # fmt: skip
_POWER = re.compile(r"\^(?:\{[^{}]*\}|\\[A-Za-z]+|.)")
_GIVEN = re.compile(r"\(([^()|]+?)\s*(\\mid(?![A-Za-z])|\\\||\|)\s*([^()|]+?)\)")


def _variants(piece: str, kind: str, whole: str) -> tuple[list[str], list[str]]:
    """Ways to get a piece wrong: the mistakes one makes, and changes that only look like one."""
    tokens = _TOKEN.findall(piece)
    likely: list[str] = []
    plain: list[str] = []

    def swap(i: int, new: str, until: int | None = None) -> str:
        space = " " if new[-1:].isalpha() and new.startswith("\\") else ""
        return "".join([*tokens[:i], new + space, *tokens[(until or i) + 1 :]])

    def next_sign(i: int) -> str:
        return next((t for t in tokens[i + 1 :] if not t.isspace()), "")

    def last_sign(i: int) -> str:
        return next((t for t in reversed(tokens[:i]) if not t.isspace()), "")

    given = _GIVEN.search(piece)
    if given:
        a, bar, b = given.groups()
        likely.append(f"{piece[: given.start()]}({b} {bar} {a}){piece[given.end() :]}")
    fraction = re.fullmatch(
        r"(.*?)\\([dt]?frac)(\{(?:[^{}]|\{[^{}]*\})*\})(\{(?:[^{}]|\{[^{}]*\})*\})(.*)", piece, re.S
    )
    if fraction:
        before, name, top, bottom, after = fraction.groups()
        likely.append(f"{before}\\{name}{bottom}{top}{after}")
    split = re.fullmatch(r"\s*(.+?)\s*(\\mid(?![A-Za-z])|\|)\s*(.+?)\s*", piece)
    if split and not given and "|" not in split.group(3):
        likely.append(f"{split.group(3)} {split.group(2)} {split.group(1)}")
    turned = re.fullmatch(r"\s*([^+\-{}()]+?)\s*-\s*([^+\-{}()]+?)\s*", piece)
    if turned:
        likely.append(f"{turned.group(2)} - {turned.group(1)}")
    gram = re.fullmatch(r"\s*(\w)\s*\^\{?(T|\\top)\}?\s*\1\s*", piece)
    if gram:
        likely.append(f"{gram.group(1)} {gram.group(1)}^{gram.group(2)}")
    first = next((i for i, t in enumerate(tokens) if not t.isspace()), 0)
    for i, token in enumerate(tokens):
        if token in _PLUS and i == first:
            likely.append("".join(tokens[i + 1 :]))
        elif token in _GREEK and next_sign(i) in _OPENS:
            continue  # σ(x) is a function here: μ(x) would be nothing
        elif token in _SWAPS and not (token == "T" and kind != "exponent" and last_sign(i) != "^"):
            likely.append(swap(i, _SWAPS[token]))
        elif token.isdigit() and len(token) < 4:
            n, coefficient = int(token), next_sign(i)[:1].isalpha() or next_sign(i).startswith("\\")
            likely.append(swap(i, str(n + 1)))
            if n > 1:
                likely.append(swap(i, "" if n == 2 and coefficient else str(n - 1)))
    power = _POWER.search(piece)
    if power:
        likely.append(_POWER.sub("", piece, count=1))
    if len([t for t in tokens if t.strip()]) == 1:
        one = piece.strip()
        if one.isdigit():
            likely = [v for v in likely if not (kind == "exponent" and v == "1")] + ["n", "-1"]
        elif one not in ("\\infty", "∞"):
            likely += [f"{one}^{{2}}", f"{one}-1", f"{one}+1", f"\\sqrt{{{one}}}", f"2{one}"]
            plain.append(f"-{one}")
    # Another letter of the same formula where one of the piece's was: not a function's name, not an
    # index, not a word's letter, and not one the piece has already.
    bare = re.sub(r"\\(?:operatorname|text\w*|mathrm|mathsf)\*?\s*\{[^{}]*\}|_\{[A-Za-z]{2,}\}", " ", whole)
    named = set(re.findall(r"(\\[A-Za-z]+|[A-Za-z])\s*(?:\\left\s*)?\(", bare))
    letters = [
        t
        for t in dict.fromkeys(_TOKEN.findall(bare))
        if (re.fullmatch(r"[A-Za-z]", t) or t in _GREEK) and t not in named and t not in tokens
    ]
    for i, token in enumerate(tokens):
        if not (re.fullmatch(r"[A-Za-z]", token) or token in _GREEK) or token in ("d", "e", "\\pi"):
            continue
        if next_sign(i) in _OPENS or token in named:
            continue
        if next_sign(i) == "_" or last_sign(i) == "_":
            continue
        kin = [o for o in letters if o not in ("d", "e", "\\pi") and (o in _GREEK) == (token in _GREEK)]
        (likely if len(tokens) == 1 else plain).extend(swap(i, o) for o in kin[:3])
    return likely, plain


def near_misses(gap: Gap, whole: str, others: Iterable[str], rng: random.Random, count: int = 3) -> list[str]:
    """`count` pieces that are not the one left out: the mistakes one makes first, then a letter
    taken for another, then the same piece of other formulas (`others`), then a factor or a root
    too many. Each can be read, and none is the right one or another of them written in a
    different way. Fewer when there are not enough."""
    likely, plain = _variants(gap.piece, gap.kind, whole)
    borrowed = [o for o in others if _plain(o) != _plain(gap.piece)]
    piece = gap.piece
    held = f"({piece})" if re.search(r"[+\-]", piece) else piece
    last = [f"2{held}" if not piece[:1].isdigit() else f"-{held}", f"-{held}", f"\\sqrt{{{piece}}}"]
    if re.search(r"\\mid(?![A-Za-z])|[|,=<>]|\\[lg]eq?(?![A-Za-z])", piece):
        last = []  # twice "A given B" means nothing
    out: list[str] = []
    for line in (likely, plain, borrowed, last):
        rng.shuffle(line)
        for text in line:
            if len(out) == count:
                return out
            if _read(text) is None or same(text, piece) or any(same(text, o) for o in out):
                continue
            out.append(text)
    return out
