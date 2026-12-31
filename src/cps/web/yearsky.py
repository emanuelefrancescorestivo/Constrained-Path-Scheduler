"""A year written in stars (DECISIONS.md D400): the digits What's new opens on around New Year, each a small
constellation, as a topic is a star and a course its figure (D396). Where the stars stand depends on the year
alone, so the page is the same at every opening."""

from __future__ import annotations

import random
from functools import lru_cache
from itertools import pairwise

HIGH, WIDE, BETWEEN, EDGE = 150, 100, 34, 24  # a digit's box, what is left between two and round them all
SIZES = (2, 3, 2, 4, 3, 3, 4)  # after a digit's two brightest, how large its other stars are, in turn

# Each digit's stars, in its box, and the strokes that join them.
DIGITS: dict[str, tuple[tuple[tuple[int, int], ...], tuple[tuple[int, ...], ...]]] = {
    "0": (
        ((50, 2), (88, 27), (98, 76), (84, 126), (50, 148), (14, 124), (2, 75), (14, 25)),
        ((0, 1, 2, 3, 4, 5, 6, 7, 0),),
    ),
    "1": (((16, 36), (56, 4), (53, 54), (56, 102), (54, 148)), ((0, 1, 2, 3, 4),)),
    "2": (
        ((7, 40), (34, 7), (75, 12), (92, 47), (62, 84), (30, 116), (5, 146), (52, 139), (97, 147)),
        ((0, 1, 2, 3, 4, 5, 6, 7, 8),),
    ),
    "3": (
        ((9, 17), (50, 2), (88, 30), (68, 66), (36, 71), (95, 106), (74, 140), (34, 148), (5, 124)),
        ((0, 1, 2, 3, 4), (3, 5, 6, 7, 8)),
    ),
    "4": (((72, 4), (36, 52), (4, 98), (70, 94), (99, 92), (68, 148)), ((0, 1, 2, 3, 4), (0, 3, 5))),
    "5": (
        ((92, 4), (20, 9), (13, 64), (58, 57), (93, 92), (80, 134), (40, 148), (5, 130)),
        ((0, 1, 2, 3, 4, 5, 6, 7),),
    ),
    "6": (
        ((78, 3), (34, 34), (8, 84), (21, 131), (60, 148), (93, 116), (76, 80), (36, 77)),
        ((0, 1, 2, 3, 4, 5, 6, 7, 2),),
    ),
    "7": (((3, 11), (50, 4), (97, 12), (75, 56), (53, 101), (38, 148)), ((0, 1, 2, 3, 4, 5),)),
    "8": (
        ((50, 2), (86, 30), (51, 67), (14, 32), (94, 108), (54, 148), (7, 110)),
        ((0, 1, 2, 3, 0), (2, 4, 5, 6, 2)),
    ),
    "9": (
        ((22, 147), (66, 116), (92, 66), (79, 19), (40, 2), (7, 34), (24, 70), (64, 73)),
        ((0, 1, 2, 3, 4, 5, 6, 7, 2),),
    ),
}


@lru_cache(maxsize=4)
def of(year: int) -> dict:
    """The drawing of a year: its size, its stars (where, how large from 1 to 4, of which digit) and the
    threads between them, in the order they are drawn."""
    stars: list[dict] = []
    threads: list[str] = []
    text = str(year)
    for n, digit in enumerate(text):
        draw = random.Random(f"{year}-{n}")
        points, strokes = DIGITS[digit]
        left = EDGE + n * (WIDE + BETWEEN)
        at = [(left + x + draw.uniform(-4, 4), EDGE + y + draw.uniform(-4, 4)) for x, y in points]
        bright = draw.sample(range(len(at)), 2)
        for i, (x, y) in enumerate(at):
            size = 1 if i in bright else SIZES[(i + n) % len(SIZES)]
            stars.append({"x": round(x, 1), "y": round(y, 1), "size": size, "digit": n})
        for stroke in strokes:
            for a, b in pairwise(stroke):
                threads.append(f"M{at[a][0]:.1f} {at[a][1]:.1f}L{at[b][0]:.1f} {at[b][1]:.1f}")
    return {
        "wide": 2 * EDGE + len(text) * WIDE + (len(text) - 1) * BETWEEN,
        "high": 2 * EDGE + HIGH,
        "digits": len(text),
        "stars": stars,
        "threads": threads,
    }
