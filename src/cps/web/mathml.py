"""
A card's mathematics typeset by the browser (DECISIONS.md D199): LaTeX read into MathML.

D151, D166 and D197 drew a card's mathematics with spans: a superscript was a `<sup>`, a
fraction two stacked boxes. It read, but it did not look like mathematics: the letters were
upright, a sum's limits sat at its side, a root's bar was a border. The browsers the app
supports typeset MathML Core themselves (Chrome and Edge since 109, Safari, Firefox), with the
device's mathematics font, as a LaTeX document is typeset. So the server reads the LaTeX of a
card into MathML: `x^{2}` a `<msup>`, `\\frac{a}{b}` a `<mfrac>`, `\\sum_{i=1}^{n}` a
`<munderover>` with its limits above and below, `\\begin{pmatrix}` a `<mtable>` in brackets.

What is mathematics in a card's text: what `$…$`, `$$…$$`, `\\(…\\)` or `\\[…\\]` hold, and, without
them, a run of signs around a mark of LaTeX (`\\`, `^`, `_`) that no word of two letters or more
interrupts, as notes read from a LaTeX PDF mark it (`R^{n} → R^{m}`). A formula alone on a card is
set apart, as LaTeX's display mathematics. What cannot be read (a brace left open) is left to the
spans of D197, and everything is escaped: no markup gets through.

Nothing to install and nothing run in the page: MathML is markup, under the app's
Content-Security-Policy, and it reads without a script.
"""

from __future__ import annotations

import re
from html import escape
from itertools import accumulate

from cps import service

segments = service.formula_segments  # where the mathematics is in a text (`cps.formulas`)

# Letters as LaTeX's fonts set them: blackboard bold, script.
_DOUBLE = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ", strict=True))
_SCRIPT = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵", strict=True))
_FRAKTUR = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ", strict=True))


def _pairs(words: str) -> dict[str, str]:
    parts = words.split()
    return dict(zip(parts[::2], parts[1::2], strict=True))


# Letters: identifiers, set in italic when they are one letter, as LaTeX does.
_LETTERS = _pairs(
    "alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ iota ι "
    "kappa κ lambda λ mu μ nu ν xi ξ pi π varpi ϖ rho ρ varrho ϱ sigma σ varsigma ς tau τ upsilon υ "
    "phi ϕ varphi φ chi χ psi ψ omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ "
    "Upsilon Υ Phi Φ Psi Ψ Omega Ω infty ∞ partial ∂ nabla ∇ hbar ℏ ell ℓ aleph ℵ emptyset ∅ "
    "varnothing ∅ Re ℜ Im ℑ wp ℘ imath ı jmath ȷ"
)
# Operators and relations: set upright, spaced by the browser as their kind asks.
_OPERATORS = _pairs(
    "cdot ⋅ times × div ÷ pm ± mp ∓ ast ∗ star ⋆ circ ∘ bullet ∙ le ≤ leq ≤ ge ≥ geq ≥ ne ≠ neq ≠ "
    "approx ≈ equiv ≡ sim ∼ simeq ≃ cong ≅ propto ∝ ll ≪ gg ≫ to → rightarrow → leftarrow ← gets ← "
    "Rightarrow ⇒ Leftarrow ⇐ implies ⟹ impliedby ⟸ iff ⟺ Leftrightarrow ⇔ leftrightarrow ↔ "
    "longrightarrow ⟶ longmapsto ⟼ mapsto ↦ uparrow ↑ downarrow ↓ hookrightarrow ↪ in ∈ notin ∉ "
    "ni ∋ subset ⊂ subseteq ⊆ subsetneq ⊊ supset ⊃ supseteq ⊇ cup ∪ cap ∩ setminus ∖ forall ∀ "
    "exists ∃ nexists ∄ neg ¬ lnot ¬ land ∧ wedge ∧ lor ∨ vee ∨ oplus ⊕ otimes ⊗ perp ⊥ "
    "parallel ∥ mid ∣ nmid ∤ angle ∠ ldots … dots … cdots ⋯ vdots ⋮ ddots ⋱ prime ′ "
    "langle ⟨ rangle ⟩ lfloor ⌊ rfloor ⌋ lceil ⌈ rceil ⌉ vert | Vert ‖ lvert | rvert | lVert ‖ "
    "rVert ‖ colon : models ⊨ vdash ⊢ triangle △ square □ degree ° backslash ∖ top ⊤ bot ⊥ "
    "sqcup ⊔ sqcap ⊓ uplus ⊎ preceq ⪯ succeq ⪰ prec ≺ succ ≻ lesssim ≲ gtrsim ≳ dagger † "
    "therefore ∴ because ∵ Longrightarrow ⟹ Longleftrightarrow ⟺ longleftrightarrow ⟷ leadsto ⇝ "
    "rightsquigarrow ⇝ rightharpoonup ⇀ rightleftharpoons ⇌ nearrow ↗ searrow ↘ twoheadrightarrow ↠ "
    "triangleq ≜ doteq ≐ asymp ≍ ltimes ⋉ rtimes ⋊ trianglelefteq ⊴ blacksquare ■ lbrace { rbrace } "
    "lbrack [ rbrack ] nsubseteq ⊈ nleq ≰ ngeq ≱ coloneqq ≔ ldotp ."
)
# AUDIT 314: arrows that grow with what is written over them, "converges in distribution": the owner's
# summary of a week read "\\xrightarrowdN(0, 1)".
_LONG_ARROWS = _pairs("xrightarrow → xleftarrow ← xRightarrow ⇒ xLeftarrow ⇐ xleftrightarrow ↔ xmapsto ↦")
_BRACES = {"overbrace": ("mover", "⏞"), "underbrace": ("munder", "⏟")}
# Big operators: their limits go above and below, in display; at their side, in a line.
_BIG = _pairs("sum ∑ prod ∏ coprod ∐ bigcup ⋃ bigcap ⋂ bigoplus ⨁ bigotimes ⨂ bigvee ⋁ bigwedge ⋀")
_INTEGRALS = _pairs("int ∫ iint ∬ iiint ∭ oint ∮")
# Functions, set upright; those whose limits go under them.
_FUNCTIONS = frozenset(
    (
        "sin",
        "cos",
        "tan",
        "cot",
        "sec",
        "csc",
        "arcsin",
        "arccos",
        "arctan",
        "sinh",
        "cosh",
        "tanh",
        "coth",
        "log",
        "ln",
        "lg",
        "exp",
        "det",
        "dim",
        "ker",
        "deg",
        "gcd",
        "lcm",
        "arg",
        "hom",
        "Pr",
        "mod",
        "sgn",
        "tr",
        "rank",
        "span",
        "diag",
    )
)
_LIMITS = frozenset(("lim", "liminf", "limsup", "max", "min", "sup", "inf", "argmax", "argmin"))
_ACCENTS = {"hat": "^", "widehat": "^", "vec": "→", "overrightarrow": "→",
            "tilde": "~", "widetilde": "~", "check": "ˇ", "breve": "˘"}  # fmt: skip
# A bar and dots drawn by the style sheet over what they belong to, where the sign itself, kept for who has
# the page read aloud, is set at no size (AUDIT 256). As signs they were lost or floated: the mathematics font
# has no U+203E, and Safari draws nothing for a sign its font lacks, so a mean read as the letter under it.
_DRAWN = {"bar": ("m-bar", "‾"), "overline": ("m-over", "‾"), "underline": ("m-under", "_"),
          "dot": ("m-dot", "˙"), "ddot": ("m-ddot", "¨")}  # fmt: skip
_SPACES = {",": "0.1667em", ";": "0.2778em", ":": "0.2222em", " ": "0.25em", "quad": "1em",
           "qquad": "2em", "enspace": "0.5em", "thinspace": "0.1667em", "medspace": "0.2222em",
           "thickspace": "0.2778em"}  # fmt: skip
_FENCES = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"),
           "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"), "smallmatrix": ("", ""), "cases": ("{", ""),
           "aligned": ("", ""), "align": ("", ""), "align*": ("", ""), "gathered": ("", ""),
           "array": ("", ""), "split": ("", "")}  # fmt: skip
_DELIMS = {"(": "(", ")": ")", "[": "[", "]": "]", "\\{": "{", "\\}": "}", "|": "|", "\\|": "‖", ".": "",
           "\\langle": "⟨", "\\rangle": "⟩", "\\lvert": "|", "\\rvert": "|", "\\lVert": "‖", "\\rVert": "‖",
           "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉", "/": "/"}  # fmt: skip

_TOKEN = re.compile(
    r"\\[A-Za-z]+\*?|\\.|\d+(?:\.\d+)?|[A-Za-z]|\s+|.",
    re.S,
)
# Characters set as identifiers rather than operators when met bare.
_LETTERISH = re.compile(r"[A-Za-zα-ωΑ-Ωϵϑϕϖϱς∞∂∇ℏℓℵ∅ℝℕℤℚℂℙℍ𝔼]")

# The room TeX leaves between a function's name and the letters beside it: "U log p", not "Ulogp".
_THIN = '<mspace width="0.1667em"></mspace>'
_APPLIED = "<mo>&#x2061;</mo>"  # said by a screen reader, not seen
_OPENING = frozenset(("(", "[", "\\{", "\\langle", "\\lfloor", "\\lceil", "\\lvert", "\\lVert"))
_CLOSING = frozenset((")", "]", "\\}", "\\rangle", "\\rfloor", "\\rceil", "\\rvert", "\\rVert", "!"))
_SIGNED = {"-": "−", "+": "+", "\\pm": "±", "\\mp": "∓"}
_LIMITS_WHERE = frozenset(("\\limits", "\\nolimits"))
# In what is drawn, the same.
_HIGH = ("<mfrac", "<mtable", "<munder", "<msqrt", "<mroot")
# What makes a row taller than its letters.
_TALL = frozenset(f"\\{n}" for n in (*_BIG, *_INTEGRALS, "frac", "dfrac", "tfrac", "cfrac", "binom", "begin"))


# Commands and groups one inside the other, more than any formula has: `\\frac{}\\frac{}\\frac{}…`, each the
# denominator of the one before, went as deep as it was long, and past what Python allows the page fell
# (AUDIT 328).
DEEPEST = 80


class Unreadable(ValueError):
    """The LaTeX could not be read (a brace or an environment left open)."""


def _mates(tokens: list[str]) -> dict[int, int]:
    """Where the bracket closing each one opened is, and the other way round, each kind for itself: found once
    for the whole formula. Looked for again from each bracket, a text of brackets took a time that grew as the
    square of its length (AUDIT 328)."""
    open_: dict[str, list[int]] = {")": [], "]": []}
    out: dict[int, int] = {}
    for i, token in enumerate(tokens):
        if token in ("(", "["):
            open_[")" if token == "(" else "]"].append(i)
        elif open_.get(token):
            mate = open_[token].pop()
            out[mate], out[i] = i, mate
    return out


class _Reader:
    """A small recursive reader for the LaTeX a card holds."""

    def __init__(self, latex: str) -> None:
        self.tokens = [t for t in _TOKEN.findall(latex)]
        self.mates = _mates(self.tokens)
        self.tall = [0, *accumulate(t in _TALL for t in self.tokens)]  # how many tall ones before each
        self.at = 0
        self.depth = 0
        self.inside = 0
        self.leads = False  # the sign about to be read has nothing before it to be added to

    # -- tokens ---------------------------------------------------------------------------

    def peek(self, skip_space: bool = True) -> str | None:
        at = self.at
        while skip_space and at < len(self.tokens) and self.tokens[at].isspace():
            at += 1
        return self.tokens[at] if at < len(self.tokens) else None

    def take(self, skip_space: bool = True) -> str:
        while skip_space and self.at < len(self.tokens) and self.tokens[self.at].isspace():
            self.at += 1
        if self.at >= len(self.tokens):
            raise Unreadable("ended early")
        token = self.tokens[self.at]
        self.at += 1
        return token

    def raw_group(self) -> str:
        """The text of the next `{…}` as written (for `\\text`, environments' names)."""
        if self.take() != "{":
            raise Unreadable("a group was expected")
        depth, out = 1, list[str]()
        while True:
            token = self.take(skip_space=False)
            if token == "{":
                depth += 1
            elif token == "}":
                depth -= 1
                if depth == 0:
                    return "".join(out)
            out.append(token)

    # -- structure ------------------------------------------------------------------------

    def row(self, stops: tuple[str, ...] = ()) -> str:
        """Nodes until the end, or one of `stops` (left for the caller)."""
        self.depth += 1
        if self.depth > 40:
            raise Unreadable("nested too deep")
        out: list[str] = []
        before = ""
        while True:
            token = self.peek()
            if token is None or token in stops or (token == "\\end" and "\\end" in stops):
                break
            if token == "}":
                raise Unreadable("a brace closed that was not open")
            now = self._class(token)
            # "= -3": a minus with nothing to take from, set close to its number.
            self.leads = now == "sign" and bool(out) and before in ("open", "sign")
            node = self.node()
            if not node:
                continue
            if (now == "function" and before in ("letter", "close", "inner", "function")) or (
                before == "function" and now == "letter"
            ):
                out.append(_THIN)
            out.append(node)
            if now == "function":
                out.append(_APPLIED)
            before = now
        self.depth -= 1
        return "".join(out)

    @staticmethod
    def _class(token: str) -> str:
        """What a node starting here is to the ones beside it, as TeX's classes have it: a function's
        name, a bracket, a sign, a letter (a group and a fraction are one too)."""
        name = token[1:] if token.startswith("\\") else ""
        if name in _FUNCTIONS or name in _LIMITS or name == "operatorname":
            return "function"
        if token in _OPENING:
            return "open"
        if token in _CLOSING:
            return "close"
        if name in _SPACES:
            return "space"
        if name in ("left", "begin", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):
            return "inner"
        if name in _OPERATORS or name in _BIG or name in _INTEGRALS:
            return "sign"
        if len(token) == 1 and token not in "{|" and not token.isdigit() and not _LETTERISH.fullmatch(token):
            return "sign"
        return "letter"

    def argument(self) -> str:
        """One argument: a group, or the next single token."""
        token = self.peek()
        if token == "{":
            self.take()
            inner = self.row(("}",))
            self.take()
            return f"<mrow>{inner}</mrow>"
        return self.atom() or "<mrow></mrow>"

    def node(self) -> str:
        base, kind = self.atom_with_kind()
        sub = sup = None
        while True:
            token = self.peek()
            if token in _LIMITS_WHERE:
                self.take()
                if token == "\\limits":
                    kind, base = "limit", base.replace(' movablelimits="true"', "")
                else:
                    kind = ""
            elif token == "^" and sup is None:
                self.take()
                sup = self.argument()
            elif token == "_" and sub is None:
                self.take()
                sub = self.argument()
            elif token == "'" and sup is None:
                primes = ""
                while self.peek() == "'":
                    self.take()
                    primes += "′"
                sign = f'<mo lspace="0" rspace="0">{primes}</mo>'
                if kind or sub is not None or self.peek() == "_" or any(t in base for t in _HIGH):
                    # Beside an index, or by a bracket as tall as a fraction: raised, less than a number is.
                    sup = f'<mpadded voffset="-0.35em" height="0.45em">{sign}</mpadded>'
                else:
                    # On the line: the font's own sign already stands where LaTeX raises it, and raised once
                    # more it floated over the letter, away from it (AUDIT 256).
                    base = f"<mrow>{base}{sign}</mrow>"
            else:
                break
        if sub is None and sup is None:
            return base
        base = base or "<mrow></mrow>"
        under = kind in ("big", "limit")
        if sub is not None and sup is not None:
            return (
                f"<munderover>{base}{sub}{sup}</munderover>"
                if under
                else f"<msubsup>{base}{sub}{sup}</msubsup>"
            )
        if sub is not None:
            return f"<munder>{base}{sub}</munder>" if under else f"<msub>{base}{sub}</msub>"
        return f"<mover>{base}{sup}</mover>" if under else f"<msup>{base}{sup}</msup>"

    def atom(self) -> str:
        return self.atom_with_kind()[0]

    def atom_with_kind(self) -> tuple[str, str]:
        """One sign, group or command, and its kind; `Unreadable` past `DEEPEST` one inside the other."""
        self.inside += 1
        if self.inside > DEEPEST:
            raise Unreadable("nested too deep")
        found = self._atom()
        self.inside -= 1
        return found

    def _atom(self) -> tuple[str, str]:
        token = self.take()
        if token == "{":
            inner = self.row(("}",))
            self.take()
            return f"<mrow>{inner}</mrow>", ""
        if token in ("^", "_"):
            # A script with nothing before it: on an empty base.
            self.at -= 1
            return "<mrow></mrow>", ""
        if token.startswith("\\") and token not in _SIGNED:
            return self.command(token)
        if token.isdigit() or re.fullmatch(r"\d+\.\d+", token):
            return f"<mn>{token}</mn>", ""
        if _LETTERISH.fullmatch(token):
            return f"<mi>{escape(token)}</mi>", ""
        if token in _SIGNED:
            alone, self.leads = self.leads, False
            return f'<mo form="prefix">{_SIGNED[token]}</mo>' if alone else f"<mo>{_SIGNED[token]}</mo>", ""
        if token == "/":  # a letter to TeX: no room beside it (Chromium gave it an infix sign's)
            return '<mo lspace="0" rspace="0">/</mo>', ""
        if token == "&":
            raise Unreadable("a column outside a table")
        if token == "|":
            # As LaTeX has it: a letter's size, no room of its own. MathML gave the second bar of |q| the
            # room of an infix sign (AUDIT 214).
            return '<mo stretchy="false" lspace="0" rspace="0">|</mo>', ""
        if token in ("(", "[", ")", "]"):
            # LaTeX's bare brackets keep a letter's size. MathML's grow to the row's height, so f(x)
            # beside an integral or a fraction had brackets as tall as they are (AUDIT 214), and g(x)
            # beside e^{-x} taller ones than f(x) alone (AUDIT 256).
            still = self._keeps_size()
            return f'<mo stretchy="false">{token}</mo>' if still else f"<mo>{token}</mo>", ""
        return f"<mo>{escape(token)}</mo>", ""

    def _keeps_size(self) -> bool:
        """Whether a bare bracket, just taken, is to keep its size: unless something tall is inside it (a
        fraction typed between bare brackets has them as tall as itself, though not when the closing one
        carries an exponent, which would not grow)."""
        here = self.at - 1
        end = self.mates.get(here, here)
        first, last = min(here, end), max(here, end)
        after = last + 1
        while after < len(self.tokens) and self.tokens[after].isspace():
            after += 1
        raised = after < len(self.tokens) and self.tokens[after] in ("^", "_")
        return raised or self.tall[last] == self.tall[first]

    def command(self, token: str) -> tuple[str, str]:
        name = token[1:]
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            top, bottom = self.argument(), self.argument()
            return f"<mfrac>{top}{bottom}</mfrac>", ""
        if name == "binom":
            top, bottom = self.argument(), self.argument()
            return f'<mrow><mo>(</mo><mfrac linethickness="0">{top}{bottom}</mfrac><mo>)</mo></mrow>', ""
        if name == "sqrt":
            index = None
            if self.peek() == "[":
                self.take()
                index = self.row(("]",))
                self.take()
            body = self.argument()
            return (f"<mroot>{body}<mrow>{index}</mrow></mroot>" if index else f"<msqrt>{body}</msqrt>"), ""
        if name in ("text", "textrm", "mbox", "textit", "textnormal"):
            return f"<mtext>{escape(self.raw_group())}</mtext>", ""
        if name in _DRAWN:
            look, sign = _DRAWN[name]
            tag, kind = ("munder", "accentunder") if name == "underline" else ("mover", "accent")
            return f'<{tag} {kind}="true" class="{look}">{self.argument()}<mo>{sign}</mo></{tag}>', ""
        if name in _LONG_ARROWS:
            under = None
            if self.peek() == "[":
                self.take()
                under = self.row(("]",))
                self.take()
            over = f'<mpadded lspace="0.3em" width="+0.6em">{self.argument()}</mpadded>'
            arrow = f'<mo stretchy="true">{_LONG_ARROWS[name]}</mo>'
            if under:
                return f"<munderover>{arrow}<mrow>{under}</mrow>{over}</munderover>", ""
            return f"<mover>{arrow}{over}</mover>", ""
        if name in ("overset", "stackrel", "underset"):
            mark, body = self.argument(), self.argument()
            tag = "munder" if name == "underset" else "mover"
            return f"<{tag}>{body}{mark}</{tag}>", ""
        if name in _BRACES:
            tag, sign = _BRACES[name]
            return f'<{tag}>{self.argument()}<mo stretchy="true">{sign}</mo></{tag}>', "big"
        if name in ("mathop", "mathbin", "mathrel", "mathord", "boxed"):
            return self.argument(), ("limit" if name == "mathop" else "")
        if name == "tag":
            return f'<mspace width="2em"></mspace><mtext>({escape(self.raw_group())})</mtext>', ""
        if name in ("operatorname*", "mathrm", "operatorname", "mathsf", "mathtt"):
            words = re.sub(r"\\,|\\ |\s+", " ", self.raw_group()).strip()
            return f"<mi>{escape(words)}</mi>", ("limit" if words in _LIMITS or name[-1] == "*" else "")
        if name in ("mathbf", "boldsymbol", "bm", "textbf"):
            return f'<mrow class="mbf">{self.argument()}</mrow>', ""
        if name in ("mathit",):
            return self.argument(), ""
        if name in ("mathbb", "mathbbm", "mathds", "mathcal", "mathscr", "mathfrak"):
            table = _FRAKTUR if name == "mathfrak" else _DOUBLE if name[4:] in ("bb", "bbm", "s") else _SCRIPT
            letters = self.raw_group().strip()
            each = [f"<mi>{escape(table.get(c, c))}</mi>" for c in letters if not c.isspace()]
            return each[0] if len(each) == 1 else f"<mrow>{''.join(each)}</mrow>", ""
        if name in _ACCENTS:
            body = self.argument()
            stretch = ' stretchy="true"' if name in ("widehat", "widetilde", "overrightarrow") else ""
            return f'<mover accent="true">{body}<mo{stretch}>{_ACCENTS[name]}</mo></mover>', ""
        if name in ("left", "right", "bigl", "bigr", "Bigl", "Bigr", "big", "Big", "bigg", "Bigg", "middle"):
            delim = self.take()
            sign = _DELIMS.get(delim, delim.lstrip("\\"))
            if name == "left":
                start = self.at
                inner = self.row(("\\right",))
                # Round letters alone they are a letter's size: Chromium gives a bracket that may grow the
                # room of its largest, "( x )".
                grows = "true" if any(t in _TALL for t in self.tokens[start : self.at]) else "false"
                if self.peek() != "\\right":
                    raise Unreadable("\\left without \\right")
                self.take()
                closing = _DELIMS.get(self.take(), "")
                left = f'<mo fence="true" stretchy="{grows}">{escape(sign)}</mo>' if sign else ""
                right = f'<mo fence="true" stretchy="{grows}">{escape(closing)}</mo>' if closing else ""
                return f"<mrow>{left}{inner}{right}</mrow>", ""
            if name == "right":
                raise Unreadable("\\right without \\left")
            return (f'<mo stretchy="false">{escape(sign)}</mo>' if sign else ""), ""
        if name == "begin":
            return self.environment(self.raw_group().strip()), ""
        if token == service.FORMULA_GAP:  # the gap a game leaves in a formula, to be filled (D307)
            return '<mrow class="gap"><mo>?</mo></mrow>', ""
        if name in _SPACES:
            return f'<mspace width="{_SPACES[name]}"></mspace>', ""
        if name in ("!", "displaystyle", "textstyle", "\\", "label", "nonumber"):
            if name == "label":
                self.raw_group()
            return "", ""
        if name in _BIG:
            return f'<mo largeop="true" movablelimits="true">{_BIG[name]}</mo>', "big"
        if name in _INTEGRALS:
            return f'<mo largeop="true">{_INTEGRALS[name]}</mo>', ""
        if name in _LIMITS:
            return f"<mi>{name}</mi>", "limit"
        if name in _FUNCTIONS:
            return f"<mi>{name}</mi>", ""
        if name in _LETTERS:
            return f"<mi>{_LETTERS[name]}</mi>", ""
        if (bar := {"\\|": "‖"}.get(token) or _OPERATORS.get(name)) in ("|", "‖"):
            # AUDIT 305: a norm's two bars, "\\|", were read as an absolute value's one. The bars by name too
            # are a letter's size, with no room of their own, as those typed are (AUDIT 214).
            return f'<mo stretchy="false" lspace="0" rspace="0">{bar}</mo>', ""
        if name in _OPERATORS:
            return f"<mo>{_OPERATORS[name]}</mo>", ""
        if len(name) == 1 and not name.isalpha():
            return f"<mo>{escape(name)}</mo>", ""
        # A command this reader does not know is shown as it was typed.
        return f"<mtext>{escape(token)}</mtext>", ""

    def environment(self, name: str) -> str:
        if name not in _FENCES:
            raise Unreadable(f"environment {name}")
        if name == "array" and self.peek() == "{":
            self.raw_group()  # its columns' alignment
        rows: list[list[str]] = [[]]
        while True:
            cell = self.row(("&", "\\\\", "\\end"))
            rows[-1].append(cell)
            token = self.take()
            if token == "&":
                continue
            if token == "\\\\":
                rows.append([])
                continue
            if self.raw_group().strip() != name:
                raise Unreadable("an environment closed under another name")
            break
        if rows and rows[-1] in ([], [""]):
            rows.pop()
        left_align = name in ("cases", "aligned", "align", "align*", "split")
        align = (
            ' columnalign="left"' if name == "cases" else (' columnalign="right left"' if left_align else "")
        )
        table = "".join("<mtr>" + "".join(f"<mtd>{cell}</mtd>" for cell in row) + "</mtr>" for row in rows)
        opening, closing = _FENCES[name]
        fence = f'<mo fence="true" stretchy="true">{escape(opening)}</mo>' if opening else ""
        end = f'<mo fence="true" stretchy="true">{escape(closing)}</mo>' if closing else ""
        return f"<mrow>{fence}<mtable{align}>{table}</mtable>{end}</mrow>"


def to_mathml(latex: str, display: bool = False) -> str:
    """`latex` as one `<math>` element; `Unreadable` when it cannot be read."""
    reader = _Reader(latex)
    body = reader.row()
    if reader.peek() is not None:
        raise Unreadable("left over")
    mode = ' display="block"' if display else ""
    return f"<math{mode}>{body}</math>"
