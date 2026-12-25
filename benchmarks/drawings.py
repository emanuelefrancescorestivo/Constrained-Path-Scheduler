"""
Every drawing of the Pictures game (DECISIONS.md D345) on one page, to look at after adding or changing one:
its question, its answers with the right one marked, what a wrong answer reads, at a phone's width.

    python benchmarks/drawings.py sheet.html                 # each drawing, three times over
    python benchmarks/drawings.py sheet.html --only sets --times 12 --lang it --theme dark
"""

from __future__ import annotations

import argparse
import html
import random
import re
from pathlib import Path

from cps import drawings
from cps.i18n import use
from cps.web.app import _maths_inline

STYLE = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static" / "style.css"
PAGE = """<!doctype html><html lang="{lang}" data-theme="{theme}"><meta charset="utf-8">
<title>Drawings</title><style>{style}</style><style>
body {{ margin: 0; padding: 12px; }}
.all {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, 361px); align-items: start; }}
.one {{ margin: 0; padding: 14px; }} .is-answer {{ outline: 3px solid var(--ok); }}
.one .key {{ color: var(--muted); font-size: 0.8rem; margin: 0; }}
.one .why {{ color: var(--muted); margin: 8px 0 0; }}
</style><body><div class="all">{cards}</div></body></html>"""


def card(key: str, made: drawings.Drawing, answered: bool) -> str:
    options = "".join(
        f'<button type="button" class="quiz-option{" is-answer" if o.right else ""}">'
        f"{o.svg or _maths_inline(o.text)}</button>"
        for o in made.options
    )
    if options:
        kind = " fig-options draw-options" if made.options[0].svg else ""
        options = f'<div class="quiz-options{kind}">{options}</div>'
    svg = made.svg
    if answered:
        svg = re.sub(r'class="spot"([^>]*data-right="1")', r'class="spot is-picked-right"\1', svg)
    drawn = f'<div class="draw">{svg}</div>' if svg else ""
    state = " is-right" if answered else ""
    return (
        f'<section class="card one"><p class="key">{html.escape(key)}</p>'
        f'<div class="truth-card draw-card{state}"><p class="flash-front">{_maths_inline(made.ask)}</p>'
        f'{drawn}{options}</div><p class="why">{_maths_inline(made.why)}</p></section>'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--only", nargs="*", default=(), help="these drawings alone, by their keys")
    parser.add_argument("--times", type=int, default=3)
    parser.add_argument("--lang", default="en")
    parser.add_argument("--theme", default="light", choices=("light", "dark"))
    parser.add_argument("--answered", action="store_true", help="as they look once answered")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    with use(args.lang):
        cards = [
            card(key, scene.draw(random.Random(f"{key} {args.seed + k}")), args.answered)
            for key, scene in drawings.SCENES.items()
            if not args.only or key in args.only
            for k in range(args.times)
        ]
    style = STYLE.read_text(encoding="utf-8")
    page = PAGE.format(lang=args.lang, theme=args.theme, style=style, cards="".join(cards))
    args.out.write_text(page, encoding="utf-8")
    print(f"{len(cards)} drawings, {args.out}")


if __name__ == "__main__":
    main()
