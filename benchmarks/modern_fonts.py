"""The letters of the finished course's cards (DECISIONS.md D395), cut from Latin Modern Roman.

    python benchmarks/modern_fonts.py <a folder with the lmroman*.otf files>

In a venv of its own: pip install fonttools brotli. The OpenType files are those of the Latin Modern fonts
2.005 (B. Jackowski and J. M. Nowacki, https://ctan.org/pkg/lm; Debian's package fonts-lmodern has them too).

A theorem, a figure and a journal's cover are set in the letters mathematics is printed in. Each file keeps
only the characters a card writes (the languages of Europe in Latin letters, the punctuation of a page), so
all six are loaded for the weight of one photograph, by the story's pages alone. A font cut and turned to
WOFF2 is a derived work: as the GUST Font License asks, it takes a name of its own, "Repetita Modern", said
in its manifest.
"""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FONTS = Path(__file__).resolve().parent.parent / "src" / "cps" / "web" / "static" / "fonts"
FAMILY = "Repetita Modern"
WORDS = [*range(0x20, 0x7F), *range(0xA0, 0x180), *range(0x218, 0x21C), *range(0x2010, 0x2016)]
WORDS += [*range(0x2018, 0x201F), 0x2020, 0x2022, 0x2026, 0x2032, 0x2033, 0x2039, 0x203A, 0x20AC, 0x2212]
# What each is cut from, the style it is called by, and the characters it keeps.
CUTS = {
    "regular": ("lmroman10-regular", "Regular", WORDS),
    "italic": ("lmroman10-italic", "Italic", WORDS),
    "bold": ("lmroman10-bold", "Bold", WORDS),
    "display": ("lmroman17-regular", "Display", WORDS),
    # A line of the journal's cover, and its title alone.
    "caps": ("lmromancaps10-regular", "Caps", [*range(0x20, 0x7F), *range(0xA0, 0x100)]),
    "dunhill": ("lmromandunh10-regular", "Dunhill", [*range(0x41, 0x5B), *range(0x61, 0x7B)]),
}


def cut(source: Path, style: str, characters: list[int], out: Path) -> int:
    """One file: only these characters, kerned and with their ligatures, under its new name."""
    options = subset.Options(flavor="woff2", layout_features=["kern", "liga"], name_IDs=["*"])
    options.notdef_outline = True
    font = TTFont(source, recalcTimestamp=False)
    keep = subset.Subsetter(options)
    keep.populate(unicodes=characters)
    keep.subset(font)
    names = font["name"]
    for record in list(names.names):
        if record.nameID not in (0, 13, 14):  # the copyright and the licence stay as they are
            names.removeNames(nameID=record.nameID)
    postscript = f"{FAMILY.replace(' ', '')}-{style}"
    said = {1: f"{FAMILY} {style}", 2: "Regular", 3: f"{postscript} (from {source.stem})"}
    said |= {4: f"{FAMILY} {style}", 5: "Version 1.0", 6: postscript, 16: FAMILY, 17: style}
    for number, words in said.items():
        names.setName(words, number, 3, 1, 0x409)
    cff = font["CFF "].cff
    cff.fontNames = [postscript]
    cff.topDictIndex[0].rawDict |= {"FullName": f"{FAMILY} {style}", "FamilyName": FAMILY}
    font.flavor = "woff2"
    font.save(out)
    return out.stat().st_size


def main() -> None:
    folder = Path(sys.argv[1])
    total = 0
    for name, (source, style, characters) in CUTS.items():
        size = cut(folder / f"{source}.otf", style, characters, FONTS / f"repetita-modern-{name}.woff2")
        total += size
        print(f"repetita-modern-{name}.woff2  {size / 1000:.1f} kB, from {source}.otf")
    print(f"all six: {total / 1000:.0f} kB")


if __name__ == "__main__":
    main()
