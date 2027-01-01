"""The student's avatar as a picture (DECISIONS.md D403, phase 6): the parts of D115 under the names they
are kept with, drawn once for each avatar and kept by the browser under an address that says what it shows.

The drawing was in every page, one for each face, painted by a hundred and fifty rules of the style sheet: a
ranking of ten sent it ten times. Now `templates/face.svg` is drawn here, with its colours in it, and a page
names it. Only the first background is the look's own colour, as it always was: the page paints it under the
picture."""

from __future__ import annotations

import functools
import hashlib
from collections.abc import Mapping
from pathlib import Path

import jinja2

from cps import service

TEMPLATES = Path(__file__).with_name("templates")

# Each skin: its tone, lit, in the shade, its lines, the lips.
SKINS = {
    "s0": ("#fbe6da", "#fff6f0", "#ecc4ae", "#cf9a80", "#c05f5c"),
    "s1": ("#f9dfcc", "#fff1e6", "#e8b99c", "#c98a6c", "#b8524c"),
    "s2": ("#f0c6a4", "#ffe2c8", "#d99e78", "#b27250", "#a9473f"),
    "s3": ("#dca67e", "#f4c9a4", "#bd7f58", "#935a38", "#96403a"),
    "s4": ("#b97e57", "#d9a078", "#935c3b", "#6d3f25", "#84382f"),
    "s5": ("#8d5a3b", "#b17a56", "#683e26", "#472817", "#6c2b26"),
    "s6": ("#5f3c28", "#845841", "#432818", "#2a170d", "#56211f"),
    "s7": ("#452a1c", "#6a4633", "#2f1b11", "#1b0f08", "#46191a"),
}
# Each colour of hair: itself, lit, in the shade.
HAIR = {
    "dark": ("#46291a", "#8a5a3c", "#24130b"),
    "black": ("#25232a", "#5c5a6c", "#100f14"),
    "brown": ("#6d4530", "#ad7a58", "#3d2417"),
    "auburn": ("#933f22", "#d67c4e", "#561f0e"),
    "blonde": ("#dcb56b", "#fbe3a8", "#9d763a"),
    "grey": ("#aaa6a4", "#e6e4e2", "#6f6b69"),
    "pink": ("#e589b4", "#ffc6df", "#a64f7b"),
    "blue": ("#5a7fd6", "#a5c0ff", "#30498f"),
    "red": ("#b8452a", "#ee8a63", "#6d2010"),
    "platinum": ("#e9e2d3", "#fffdf6", "#aea48f"),
    "green": ("#4f9a6a", "#96d6a9", "#275a3b"),
    "purple": ("#7d5cc0", "#b9a0f0", "#472f7d"),
}
CLOTH = {
    "c0": "#3577d4",
    "c1": "#e56a3a",
    "c2": "#24a878",
    "c3": "#e09c16",
    "c4": "#dd789f",
    "c5": "#2f8a35",
    "c6": "#5647b8",
    "k0": "#3a3d46",
    "k1": "#f2f1ee",
    "k2": "#d6bf98",
}
# Behind the head: where the light falls, and away from it.
GROUNDS = {
    "b0": ("#ffffff", "#ffffff"),  # light alone: the look's colour shows through (`.av-face.is-look`)
    "b1": ("#e2f7ec", "#a3dcc0"),
    "b2": ("#ffe9de", "#f6b795"),
    "b3": ("#efe9ff", "#b9adf2"),
    "b4": ("#e0efff", "#a9c8f2"),
    "b5": ("#fbf3dc", "#e6cf96"),
    "b6": ("#59627a", "#2b3142"),
}
# The colour a choice is known by on the maker: (part, its name) -> what its button shows.
SWATCHES = {
    **{("skin", name): tones[0] for name, tones in SKINS.items()},
    **{("colour", name): tones[0] for name, tones in HAIR.items()},
    **{("top", name): tone for name, tone in CLOTH.items()},
    **{("bg", name): tones[1] for name, tones in GROUNDS.items() if name != "b0"},
}
EYES = {"wink": ("soft", "closed")}
CURLED = frozenset({"afro", "curly", "locs", "cornrows"})  # hair that takes the light in small turns
STRAIGHT_STRANDS = (
    *("M62 20C48 24 36 36 32 58", "M63 20C52 27 43 36 38 50", "M66 20C80 24 88 38 89 58"),
    *("M65 21C75 28 81 38 84 50", "M30 60C28 72 28 84 32 98", "M37 62C35 76 35 88 40 100"),
    *("M90 60C92 72 92 84 88 98", "M83 62C85 76 85 88 80 100"),
)
CURLS = (
    *((30, 30), (40, 20), (52, 14), (64, 12), (77, 17), (88, 24), (96, 35), (27, 44), (98, 48), (36, 34)),
    *((47, 26), (59, 23), (71, 25), (82, 33), (91, 43), (33, 52), (90, 56), (42, 42), (76, 42), (26, 56)),
)


def _darker(colour: str, kept: float) -> str:
    return "#" + "".join(f"{round(int(colour[i : i + 2], 16) * kept):02x}" for i in (1, 3, 5))


def _strands(hair: str, light: str, deep: str) -> str:
    """What makes a mass read as hair: a few strands or turns, lit towards the light and dark away from it."""
    if hair in ("scarf", "shaved", "bald"):
        return ""
    if hair in ("afro", "curly"):
        lit = "".join(f"M{x - 4.2:g} {y + 1}a4.3 4.3 0 0 1 7.6-3" for x, y in CURLS if x + y < 84)
        dim = "".join(f"M{x - 4.2:g} {y + 1}a4.3 4.3 0 0 1 7.6-3" for x, y in CURLS if x + y >= 84)
        width, seen = 1.7, (0.55, 0.6)
    else:
        lit, dim = "".join(STRAIGHT_STRANDS[::2]), "".join(STRAIGHT_STRANDS[1::2])
        width, seen = 1.3, (0.34, 0.42)
    return (
        f'<path d="{lit}" stroke="{light}" stroke-width="{width}" opacity="{seen[0]}"/>'
        f'<path d="{dim}" stroke="{deep}" stroke-width="{width}" opacity="{seen[1]}"/>'
    )


class _Brushes:
    """A shape painted in the student's colours. What is over the head is remembered: it has a shadow."""

    def __init__(self, strands: bool) -> None:
        self.strands = strands
        self.made = 0
        self.over: list[str] = []

    def _named(self, d: str) -> tuple[str, str]:
        self.made += 1
        return f"p{self.made}", f'<path id="p{self.made}" d="{d}"'

    def hair(self, d: str) -> str:
        name, shape = self._named(d)
        self.over.append(name)
        lit = f'<use href="#{name}" fill="url(#hair-lit)"/>'
        if not self.strands:
            return f'<g fill="url(#hair)">{shape}/></g>{lit}'
        cut = f'<clipPath id="c{self.made}"><use href="#{name}"/></clipPath>'
        return (
            f'<defs>{shape}/>{cut}</defs><use href="#{name}" fill="url(#hair)"/>{lit}'
            f'<use href="#strands" clip-path="url(#c{self.made})"/>'
        )

    def beard(self, d: str) -> str:
        return f'<path d="{d}" fill="url(#hair)"/><path d="{d}" fill="url(#hair-lit)"/>'

    def cloth(self, d: str) -> str:
        return f'<path d="{d}" fill="url(#cloth)"/><path d="{d}" fill="url(#lit)"/>'

    def hat(self, d: str) -> str:
        name, shape = self._named(d)
        self.over.append(name)
        return f'<g fill="url(#hat)">{shape}/></g><use href="#{name}" fill="url(#lit)"/>'

    def own(self, colour: str, d: str) -> str:
        return f'<path d="{d}" fill="{colour}"/><path d="{d}" fill="url(#lit)"/>'


_drawing = jinja2.Environment(
    loader=jinja2.FileSystemLoader(TEMPLATES), trim_blocks=True, lstrip_blocks=True, autoescape=False
).get_template("face.svg")
# In the address, so that another finish is another file: what the browsers keep is never an older one.
MADE = hashlib.sha256((TEMPLATES / "face.svg").read_bytes() + Path(__file__).read_bytes()).hexdigest()[:8]


def code(spec: Mapping[str, str]) -> str:
    """An avatar in an address: its parts names in order, one it does not know as the maker starts (D115)."""
    return "-".join(
        spec[part] if spec.get(part) in names else service.AVATAR_START[part]
        for part, names in service.AVATAR_PARTS.items()
    )


def address(spec: Mapping[str, str]) -> str:
    return f"/face/{MADE}/{code(spec)}.svg"


@functools.lru_cache(maxsize=512)
def drawn(written: str) -> str:
    """The picture of an avatar written as `code` writes it; ValueError for anything else."""
    names = written.split("-")
    parts = service.AVATAR_PARTS
    if len(names) != len(parts) or any(
        name not in parts[part] for part, name in zip(parts, names, strict=True)
    ):
        raise ValueError("no such avatar")
    s = dict(zip(parts, names, strict=True))
    skin, light, shade, deep, lip = SKINS[s["skin"]]
    hair, hair_light, hair_deep = HAIR[s["colour"]]
    strands = _strands(s["hair"], hair_light, hair_deep)
    brushes = _Brushes(bool(strands))
    fair = s["skin"] in ("s0", "s1", "s2", "s3")
    text = _drawing.render(
        s=s,
        c={
            "skin": skin,
            "light": light,
            "shade": shade,
            "deep": deep,
            "lip": lip,
            "blush": "#ef6f5e" if fair else lip,
            "hair": hair,
            "hair_light": hair_light,
            "hair_deep": hair_deep,
            # Under a headscarf the colour chosen is the scarf's.
            "brow": "#3a2418" if s["hair"] == "scarf" else hair_deep,
            "sheen": 0.5 if s["hair"] in CURLED else 0.8,
            "cloth": CLOTH[s["top"]],
            "cloth_deep": _darker(CLOTH[s["top"]], 0.74),
            "ground": GROUNDS[s["bg"]],
            "halo": 0.16 if s["bg"] == "b6" else 0.5,
        },
        strands=strands,
        eyes=EYES.get(s["eyes"], (s["eyes"], s["eyes"])),
        outfit=s["outfit"],
        lens="#23222b" if s["glasses"] == "sun" else "#fff",
        lens_opacity=0.92 if s["glasses"] == "sun" else 0.24,
        over=brushes.over,
        hair=brushes.hair,
        beard=brushes.beard,
        cloth=brushes.cloth,
        hat=brushes.hat,
        own=brushes.own,
    )
    return "".join(line.strip() for line in text.splitlines())
