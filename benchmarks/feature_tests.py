"""
Which of the app's features a test names (a professor's feedback, 2026-12-16: "tests on every feature").

    python benchmarks/feature_tests.py

Each feature has a decision in DECISIONS.md (D1, D2, …); a test that checks one says so in its words
("DECISIONS.md D264", "D263: …"). This counts the decisions no test file names, and lists them. A
decision named is not proof that all of it is checked, and one not named may be checked under another
name: the list is where to look first, not a verdict. Line coverage is measured apart, by
`pytest -m "slow or not slow" --cov=cps`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cps.console import ensure_utf8_output  # noqa: E402


def decisions() -> list[tuple[str, str]]:
    """Each decision's number and title, in DECISIONS.md's order."""
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    return re.findall(r"^## (D\d+)\. (.+)$", text, re.M)


def named_by_tests() -> set[str]:
    """The decisions some test file names."""
    words = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "tests").glob("*.py")))
    return {f"D{n}" for n in re.findall(r"\bD(\d+)\b", words)}


def main() -> None:
    ensure_utf8_output()
    every = decisions()
    named = named_by_tests()
    missing = [(d, title) for d, title in every if d not in named]
    print(f"{len(every)} decisions; {len(every) - len(missing)} named by a test; {len(missing)} not:")
    for d, title in missing:
        print(f"  {d}  {title}")


if __name__ == "__main__":
    main()
