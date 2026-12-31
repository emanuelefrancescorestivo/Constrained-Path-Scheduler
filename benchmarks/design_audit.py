"""
What the app's look is made of, counted (docs/VISUAL_COHESION_AUDIT.md): how much of it follows the look a
student chose, and how much is written once for all of them.

    python benchmarks/design_audit.py            # the tables
    python benchmarks/design_audit.py --where    # each colour written by hand, with its line

A colour "written by hand" is a hex, rgb or hsl value outside a custom property: a property is where a look
may put its own (the 24 looks set about sixty of them), and what is written in a rule is the same in all.
Counted from the files as they are; what a screen shows of it depends on the page.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "src" / "cps" / "web"
STATIC, TEMPLATES = WEB / "static", WEB / "templates"
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla|oklch)\([^()]*\)")
PURE = re.compile(r"^(#fff(fff)?|#000(000)?|rgb\((255 255 255|0 0 0)( / [\d.]+%?)?\))$", re.I)
# The areas of the audit, by the names their rules begin with.
AREAS = {
    "avatars": r"\.(av-|av\b|avatar|avo|skin-|col-|top-|bg-b|maker)",
    "levels, leagues, ranks, badges": (
        r"\.(crest|metal-|rank|league|podium|mini-stage|cheer|pill-(bronze|silver|gold|ice|aurora))"
    ),
    "rewards and gifts": r"\.(gift|reward|ring-|rw-)",
    "the sky and its decorations": r"\.(map-|sky-|decor|cs-)",
    "You, activities, days, trends": r"\.(you|yd|yt|acts|day-|days|climb|trend|insight|record|story)",
    "study methods and tips": r"\.(method|ma-|tip|ta-)",
    "category tiles": r"\.art\b|\.art-",
    "settings": r"\.(set-|sets|settings|pref)",
}
EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf]")


def rules(css: str):
    """(selector, body, line) of every rule, the ones inside an at-rule too."""
    css = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group()), css, flags=re.S)
    for found in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        yield found.group(1).strip(), found.group(2), css.count("\n", 0, found.start(2)) + 1


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ask.add_argument("--where", action="store_true", help="each colour written by hand, with its line")
    where = ask.parse_args().where
    sheets = sorted(p for p in STATIC.glob("*.css") if p.name not in ("front.css", "skies.css"))
    by_hand, by_area, by_token = Counter(), Counter(), Counter()
    measured = ("border-radius", "font-size", "font-weight", "stroke-width")
    values: dict[str, Counter] = {p: Counter() for p in measured}
    shadows, selectors = Counter(), 0
    for sheet in sheets:
        for selector, body, line in rules(sheet.read_text(encoding="utf-8")):
            selectors += 1
            area = next((name for name, begin in AREAS.items() if re.search(begin, selector)), "the rest")
            for name, value in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body):
                if name.startswith("--"):
                    by_token[name] += 1
                    continue
                if name in values:
                    values[name][value.strip()] += 1
                if name == "box-shadow":
                    shadows[value.strip()] += 1
                for colour in COLOUR.findall(value):
                    if PURE.match(colour):
                        continue
                    by_hand[colour.lower()] += 1
                    by_area[area] += 1
                    if where:
                        print(f"{sheet.name}:{line}  {area}  {selector[:60]}  {colour}")
    print(f"\nStyle sheets of the app: {', '.join(p.name for p in sheets)}; {selectors} rules")
    print(f"Custom properties: {len(by_token)} names")
    print(f"Colours written by hand in rules: {sum(by_hand.values())}, {len(by_hand)} different")
    for area, count in by_area.most_common():
        print(f"  {area:34} {count:5}")
    for name, found in values.items():
        fixed = Counter({v: n for v, n in found.items() if "var(" not in v and "%" not in v})
        print(
            f"{name}: {len(fixed)} different values written, {sum(fixed.values())} uses; "
            f"the first ten: {', '.join(f'{v} ({n})' for v, n in fixed.most_common(10))}"
        )
    of_a_property = sum("var(" in s for s in shadows)
    print(f"box-shadow: {len(shadows)} different, {of_a_property} of them from a property")

    # What is drawn in the templates.
    lucide, emoji, inline, fills = Counter(), Counter(), Counter(), Counter()
    for page in sorted(TEMPLATES.glob("*.html")):
        text = re.sub(r"\{#.*?#\}", "", page.read_text(encoding="utf-8"), flags=re.S)
        for name in re.findall(r"lucide\(\s*['\"]([\w-]+)", text):
            lucide[name] += 1
        for sign in EMOJI.findall(text):
            emoji[sign] += 1
        inline[page.name] = len(re.findall(r"<svg\b", text))
        fills[page.name] = len(re.findall(r"(?:fill|stroke)=\"#[0-9a-fA-F]{3,6}\"", text))
    files = sorted((STATIC / "vendor" / "lucide").glob("*.svg"))
    print(
        f"\nLine icons (Lucide): {len(files)} files, {len(lucide)} named in templates, "
        f"{sum(lucide.values())} times"
    )
    print("  most used:", ", ".join(f"{n} ({c})" for n, c in lucide.most_common(12)))
    print(
        f"Drawings written in templates: {sum(inline.values())} in "
        f"{sum(1 for n in inline.values() if n)} files"
    )
    print("  with colours written by hand:", ", ".join(f"{n} ({c})" for n, c in fills.most_common(9) if c))
    shown = " ".join(e for e, _ in emoji.most_common(24))
    print(f"Emoji in templates: {sum(emoji.values())}, {len(emoji)} different: {shown}")


if __name__ == "__main__":
    main()
