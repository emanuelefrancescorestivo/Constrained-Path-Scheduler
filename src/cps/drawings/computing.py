"""Drawings of programming, data structures, algorithms and logic (DECISIONS.md D345)."""

from __future__ import annotations

import heapq
import itertools
import math
import random
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

from ..i18n import _
from .registry import scene
from .sheet import Drawing, Plane, Point, Sheet, choose

# --------------------------------------------------------------------------------------------- #
# Trees
# --------------------------------------------------------------------------------------------- #


@dataclass
class Node:
    value: int | str
    left: Node | None = None
    right: Node | None = None


def insert(root: Node | None, value: int) -> Node:
    if root is None:
        return Node(value)
    if value < int(root.value):
        root.left = insert(root.left, value)
    else:
        root.right = insert(root.right, value)
    return root


def in_order(root: Node | None) -> list[Node]:
    return [] if root is None else [*in_order(root.left), root, *in_order(root.right)]


def depth(root: Node | None) -> int:
    return 0 if root is None else 1 + max(depth(root.left), depth(root.right))


def search_tree(rng: random.Random, n: int, deepest: int) -> tuple[Node, list[int]]:
    while True:
        values = rng.sample(range(5, 96), n)
        root: Node | None = None
        for v in values:
            root = insert(root, v)
        assert root is not None
        if depth(root) <= deepest and min(abs(a - b) for a in values for b in values if a != b) >= 4:
            return root, values


@scene("search-tree", "Binary search trees", "computing")
def search_tree_scene(rng: random.Random) -> Drawing:
    n = 6
    while True:
        root, values = search_tree(rng, n, 4)
        new = rng.randrange(6, 95)
        if min(abs(new - v) for v in values) < 2:
            continue
        way: list[int] = []
        at: Node | None = root
        while at is not None:
            way.append(int(at.value))
            at = at.left if new < int(at.value) else at.right
        if len(way) >= 3:
            break
    order = in_order(root)
    # Between its nodes, in order, are the empty places: one at each end and one between two.
    step = 300 / (2 * n + 1)
    level: dict[int, int] = {}

    def walk(node: Node | None, d: int) -> None:
        if node is not None:
            level[id(node)] = d
            walk(node.left, d + 1)
            walk(node.right, d + 1)

    walk(root, 0)
    tall = 46.0
    sheet = Sheet(320, tall * depth(root) + 46)
    place = {
        id(node): (10 + step * (2 * i + 1.5), 22 + tall * level[id(node)]) for i, node in enumerate(order)
    }
    gaps: list[tuple[Point, Point, bool]] = []
    for node in order:
        p = place[id(node)]
        for child, side in ((node.left, -1), (node.right, 1)):
            if child is not None:
                sheet.line(p, place[id(child)], "ln km")
            else:
                q = (p[0] + side * step, p[1] + tall)
                gaps.append((p, q, int(node.value) == way[-1] and (new < int(node.value)) == (side < 0)))
    for p, q, _right in gaps:
        sheet.line(p, q, "ln km thin dash")
    for node in order:
        sheet.node(place[id(node)], node.value, 15)
    for _p, q, right in gaps:
        with sheet.spot(right, _("An empty place")):
            sheet.touch(q, 21)
            sheet.dot(q, "node dash", 11)
            sheet.ring(q, 11)
    return Drawing(
        _("Tap the empty place where {n} goes in this search tree.", n=new),
        _("Smaller goes left, larger goes right: {way}, and there is the place.", way=" → ".join(map(str, way))),
        sheet.svg(_("Binary search trees")),
        facts={"values": values, "new": new, "way": way},
    )  # fmt: skip


@scene("tree-walk", "Walking through a tree", "computing")
def tree_walk(rng: random.Random) -> Drawing:
    shapes = (
        {1: (2, 3), 2: (4, 5), 3: (None, 6)}, {1: (2, 3), 2: (4, None), 3: (5, 6)},
        {1: (2, 3), 2: (None, 4), 3: (5, 6)}, {1: (2, 3), 2: (4, 5), 3: (6, None)},
    )  # fmt: skip
    shape: dict[int, tuple[int | None, int | None]] = dict(rng.choice(shapes))
    letters = dict(zip(range(1, 7), rng.sample("ABCDEFGHKLMNPRST", 6), strict=True))
    at: dict[int, Point] = {1: (160.0, 24.0), 2: (90.0, 82.0), 3: (230.0, 82.0)}
    for parent in (2, 3):
        for child, side in zip(shape.get(parent, (None, None)), (-1, 1), strict=True):
            if child is not None:
                at[child] = (at[parent][0] + side * 40, 142.0)

    def visit(node: int | None, kind: str) -> str:
        if node is None:
            return ""
        a, b = shape.get(node, (None, None))
        left, right = visit(a, kind), visit(b, kind)
        me = letters[node]
        return {"pre": me + left + right, "in": left + me + right, "post": left + right + me}[kind]

    rows: deque[int] = deque([1])
    by_level = ""
    while rows:
        node = rows.popleft()
        by_level += letters[node]
        rows.extend(c for c in shape.get(node, (None, None)) if c is not None)
    orders = {k: visit(1, k) for k in ("pre", "in", "post")} | {"level": by_level}
    if len(set(orders.values())) < 4:
        return tree_walk(rng)
    asks = {
        "pre": (
            _("In which order does a pre-order visit go through this tree?"),
            _("Pre-order: the node first, then its left side, then its right side."),
        ),
        "in": (
            _("In which order does an in-order visit go through this tree?"),
            _("In-order: the left side first, then the node, then its right side."),
        ),
        "post": (
            _("In which order does a post-order visit go through this tree?"),
            _("Post-order: the left side, then the right side, and the node last."),
        ),
        "level": (
            _("In which order does a breadth-first visit go through this tree?"),
            _("Breadth-first: level by level, from left to right."),
        ),
    }
    kind = rng.choice(list(asks))
    sheet = Sheet(320, 168)
    for parent, children in shape.items():
        for child in children:
            if child is not None:
                sheet.line(at[parent], at[child], "ln km")
    for node, p in at.items():
        sheet.node(p, letters[node], 17, size=16)
    return choose(
        rng,
        asks[kind][0],
        sheet.svg(_("Walking through a tree")),
        " ".join(orders[kind]),
        [" ".join(orders[k]) for k in orders if k != kind],
        asks[kind][1],
        kind=kind,
        shape=shape,
        letters=letters,
    )


@scene("heap", "Heaps", "computing")
def heap(rng: random.Random) -> Drawing:
    most = rng.random() < 0.6
    while True:
        values = rng.sample(range(5, 96), 7)
        keyed = [-v for v in values] if most else values[:]
        heapq.heapify(keyed)
        tree = [abs(v) for v in keyed]
        k = rng.randrange(1, 7)
        parent = tree[(k - 1) // 2]
        rest = [tree[c] for c in (2 * k + 1, 2 * k + 2) if c < 7]
        low, high = (parent + 2, 99) if most else (1, parent - 2)
        fits = [
            v
            for v in range(low, high + 1)
            if v not in tree and all((v > c) if most else (v < c) for c in rest)
        ]
        if fits:
            tree[k] = rng.choice(fits)
            break
    at = (
        [(160.0, 24.0)]
        + [(84.0 + 152 * i, 84.0) for i in range(2)]
        + [(46.0 + 76 * i, 146.0) for i in range(4)]
    )
    sheet = Sheet(320, 172)
    for i in range(1, 7):
        sheet.line(at[(i - 1) // 2], at[i], "ln km")
    for i, v in enumerate(tree):
        with sheet.spot(i == k, str(v)):
            sheet.touch(at[i], 24)
            sheet.node(at[i], v, 17, size=15)
    return Drawing(
        _("Tap the number that breaks the rule of a max-heap: it is larger than the one above it.")
        if most
        else _("Tap the number that breaks the rule of a min-heap: it is smaller than the one above it."),
        _("In a max-heap no number is larger than its parent, so the largest is at the top.")
        if most
        else _("In a min-heap no number is smaller than its parent, so the smallest is at the top."),
        sheet.svg(_("Heaps")),
        facts={"tree": tree, "most": most, "wrong_one": k},
    )


# --------------------------------------------------------------------------------------------- #
# Graphs
# --------------------------------------------------------------------------------------------- #


def distances(edges: Sequence[tuple[int, int]], start: int) -> dict[int, int]:
    """How many edges each place is from `start`."""
    out, line = {start: 0}, deque([start])
    while line:
        a = line.popleft()
        for p, q in edges:
            for here, there in ((p, q), (q, p)):
                if here == a and there not in out:
                    out[there] = out[a] + 1
                    line.append(there)
    return out


@scene("graph-distance", "Distances in a graph", "computing discrete")
def graph_distance(rng: random.Random) -> Drawing:
    at = [(38.0, 50.0), (38.0, 150.0), (118.0, 28.0), (118.0, 100.0), (118.0, 172.0),
          (202.0, 64.0), (202.0, 138.0), (282.0, 34.0), (282.0, 162.0)]  # fmt: skip
    near = [(0, 1), (0, 2), (0, 3), (1, 3), (1, 4), (2, 3), (2, 5), (3, 4), (3, 5), (3, 6), (4, 6), (5, 6),
            (5, 7), (6, 8), (7, 8)]  # fmt: skip
    while True:
        edges = [e for e in near if rng.random() < 0.68]
        start = rng.choice((0, 1, 7, 8))
        away = distances(edges, start)
        far = max(away.values())
        last = [n for n, d in away.items() if d == far]
        if len(away) == 9 and far >= 3 and len(last) == 1:
            break
    letters = dict(zip(range(9), rng.sample("ABCDEFGHI", 9), strict=True))
    sheet = Sheet(320, 200)
    for a, b in edges:
        sheet.line(at[a], at[b], "ln km")
    with sheet.after():
        for n, d in away.items():
            sheet.text(at[n], str(d), 13, "kb", dx=22, dy=-15)
    for n, p in enumerate(at):
        if n == start:
            sheet.node(p, letters[n], 17, "ka-edge", 15)
        else:
            with sheet.spot(n in last, letters[n]):
                sheet.touch(p, 24)
                sheet.node(p, letters[n], 17, size=15)
    return Drawing(
        _("A breadth-first search starts from {start}. Tap the place it reaches last.", start=letters[start]),
        _("It goes out ring by ring: the neighbours first, then theirs. {last} is {n} steps away.",
          last=letters[last[0]], n=far),
        sheet.svg(_("Distances in a graph")),
        facts={"edges": edges, "start": start, "last": last},
    )  # fmt: skip


@scene("shortest-path", "Shortest paths", "computing discrete optimisation")
def shortest_path(rng: random.Random) -> Drawing:
    at = {"A": (30.0, 104.0), "B": (116.0, 34.0), "C": (116.0, 174.0), "D": (206.0, 34.0), "E": (206.0, 174.0),
          "F": (290.0, 104.0)}  # fmt: skip
    pairs = [
        ("A", "B"),
        ("A", "C"),
        ("B", "C"),
        ("B", "D"),
        ("C", "E"),
        ("D", "E"),
        ("D", "F"),
        ("E", "F"),
        ("C", "D"),
    ]
    ways = [("A", *mid, "F") for k in range(1, 5) for mid in itertools.permutations("BCDE", k)]
    while True:
        cost = {p: rng.randint(1, 9) for p in pairs}
        cost |= {(b, a): c for (a, b), c in cost.items()}
        totals = {
            w: sum(cost[e] for e in itertools.pairwise(w))
            for w in ways
            if all(e in cost for e in itertools.pairwise(w))
        }
        best = min(totals.values())
        short = [w for w, t in totals.items() if t == best]
        fewest = min(t for w, t in totals.items() if len(w) == 4)
        if len(short) == 1 and len(short[0]) >= 5 and fewest > best:
            break
    way = short[0]
    sheet = Sheet(320, 208)
    for a, b in pairs:
        sheet.line(at[a], at[b], "ln km")
    with sheet.after():
        for a, b in itertools.pairwise(way):
            sheet.line(at[a], at[b], "ln kb thick")
    for a, b in pairs:
        (x, y), (u, v) = at[a], at[b]
        t = 0.36 if (a, b) == ("C", "D") else 0.5
        sheet.text((x + (u - x) * t, y + (v - y) * t), cost[a, b], 15)
    for name, p in at.items():
        sheet.node(p, name, 16, "ka-edge" if name in "AF" else "", 15)
    other = sorted({t for t in totals.values() if t != best})
    wrong = [fewest, *(t for t in (*other, best - 1, best + 1, best + 2) if t != fewest)]
    return choose(
        rng,
        _("The numbers are lengths. How long is the shortest way from A to F?"),
        sheet.svg(_("Shortest paths")),
        str(best),
        [str(t) for t in wrong],
        _("{way}: {sum}. More steps can be shorter.", way=" → ".join(way),
          sum=" + ".join(str(cost[e]) for e in itertools.pairwise(way)) + f" = {best}"),
        cost=cost,
        best=best,
    )  # fmt: skip


@scene("bridge", "Bridges of a graph", "computing discrete")
def bridge(rng: random.Random) -> Drawing:
    left = [(28.0, 58.0), (28.0, 144.0), (128.0, 101.0), (90.0, 26.0), (90.0, 176.0)]
    right = [(320 - x, y) for x, y in left]
    at = [*left, *right]
    if rng.random() < 0.5:
        at = [(x, 202 - y) for x, y in at]
    ring = [(0, 1), (1, 4), (4, 2), (2, 3), (3, 0)]
    chords = rng.sample([(0, 2), (1, 2)], rng.choice((0, 1)))
    other = [(a + 5, b + 5) for a, b in (*ring, *rng.sample([(0, 2), (1, 2)], rng.choice((0, 1))))]
    link = rng.choice(((3, 8), (4, 9), (2, 7)))
    edges = [*ring, *chords, *other, link]
    sheet = Sheet(320, 202)
    for a, b in edges:
        with sheet.spot((a, b) == link, _("An edge")):
            sheet.line(at[a], at[b], "ln touch-line")
            sheet.line(at[a], at[b], "ln km edge")
    for p in at:
        sheet.dot(p, "fl kt", 7)
    return Drawing(
        _("Tap the edge that cuts this graph in two when it goes."),
        _("Every other edge lies on a cycle: without it there is still a way round. This one is a bridge."),
        sheet.svg(_("Bridges of a graph")),
        facts={"edges": edges, "link": link},
    )


# --------------------------------------------------------------------------------------------- #
# Costs, structures, programs
# --------------------------------------------------------------------------------------------- #


@scene("growth", "How fast a cost grows", "computing")
def growth(rng: random.Random) -> Drawing:
    every = {
        r"$\log n$": lambda n: 2.1 * math.log2(n),
        "$n$": lambda n: 1.9 * n,
        r"$n \log n$": lambda n: 1.35 * n * math.log2(n),
        "$n^2$": lambda n: 1.1 * n * n,
        "$2^n$": lambda n: 0.75 * 2**n,
    }
    names = list(every)
    left_out = rng.choice((0, 4))
    shown = [x for i, x in enumerate(names) if i != left_out]
    letters = dict(zip(shown, rng.sample("ABCD", 4), strict=True))
    plane = Plane((1, 11), (0, 62), h=205)
    plane.line((1, 0), (11, 0), "ln km thin")
    plane.line((1, 0), (1, 62), "ln km thin")
    plane.text((11, 0), "n", 14, "it", dx=-4, dy=-10)
    for name in shown:
        f = every[name]
        end = next((n / 20 for n in range(20, 221) if f(n / 20) > 61), 10.4)
        plane.graph(f, "ln ka", 1, end, 160)
        at = (end, min(f(end), 59))
        if name == "$2^n$":
            at = (end - 0.42, 57)
        elif name == "$n^2$":
            at = (end + 0.45, 57)
        plane.dot(at, "node", 11)
        plane.text(at, letters[name], 14, "in")
    asked = rng.choice(shown)
    made = choose(
        rng,
        _("Which curve is {cost}?", cost=asked),
        plane.svg(_("How fast a cost grows")),
        letters[asked],
        [letters[x] for x in shown if x != asked],
        _(r"From the slowest to the fastest: $\log n$, $n$, $n \log n$, $n^2$, $2^n$."),
        shown=shown,
        letters=letters,
        asked=asked,
    )
    return Drawing(
        made.ask, made.why, made.svg, tuple(sorted(made.options, key=lambda o: o.text)), made.facts
    )


@scene("stack-queue", "Stacks and queues", "computing")
def stack_queue(rng: random.Random) -> Drawing:
    stack = rng.random() < 0.5
    letters = rng.sample("ABCDEFGH", 4)
    sheet = Sheet(320, 96)
    order = list(range(4))
    if rng.random() < 0.5:
        order.reverse()  # which end came first is told by the question, not by the side it is on
    right = 3 if stack else 0
    for spot, i in enumerate(order):
        x = 40.0 + spot * 60
        with sheet.spot(i == right, letters[i]):
            sheet.box(x + 2, 22, 56, 52, "node", 8)
            sheet.text((x + 30, 48), letters[i], 18, "in")
    names = ", ".join(letters)
    return Drawing(
        _("{letters} went into a stack, in this order. Tap the first to come out.", letters=names)
        if stack
        else _("{letters} went into a queue, in this order. Tap the first to come out.", letters=names),
        _("A stack gives back the last one in: it is on top of the others.")
        if stack
        else _("A queue gives back the first one in: it has waited longest."),
        sheet.svg(_("Stacks and queues")),
        facts={"letters": letters, "stack": stack},
    )


@scene("references", "Names and lists in Python", "computing")
def references(rng: random.Random) -> Drawing:
    first = rng.sample(range(1, 9), 2)
    new = rng.choice([k for k in range(1, 10) if k not in first])
    copied = rng.random() < 0.5
    code = [
        f"a = [{first[0]}, {first[1]}]",
        "b = a[:]" if copied else "b = a",
        f"b.append({new})",
        "print(a)",
    ]
    sheet = Sheet(320, 184)
    for k, line in enumerate(code):
        sheet.text((14, 16 + 21 * k), line, 15, "mono", "start")

    def cells(x: float, y: float, values: Sequence[int], cls: str) -> None:
        for k, v in enumerate(values):
            sheet.box(x + 30 * k, y, 30, 30, f"wash {cls}")
            sheet.box(x + 30 * k, y, 30, 30, f"ln {cls} thin")
            sheet.text((x + 30 * k + 15, y + 15), v, 15)

    with sheet.after():
        sheet.text((40, 122), "a", 16, "mono")
        sheet.text((40, 164), "b", 16, "mono")
        if copied:
            cells(110, 107, first, "ka")
            cells(110, 149, [*first, new], "kb")
            sheet.arrow((52, 122), (106, 122), "kt")
            sheet.arrow((52, 164), (106, 164), "kt")
        else:
            cells(110, 128, [*first, new], "ka")
            sheet.arrow((52, 122), (106, 139), "kt")
            sheet.arrow((52, 164), (106, 147), "kt")
    after = [*first] if copied else [*first, new]
    lists = [[*first], [*first, new], [new], [*first, *first], [new, *first]]
    return choose(
        rng,
        _("What does this program print?"),
        sheet.svg(_("Names and lists in Python")),
        str(after),
        [str(x) for x in lists if x != after],
        _("a[:] is a new list with the same values, so a does not see what is added to b.")
        if copied
        else _("b = a copies no list: both names point at the same one, so a sees what is added through b."),
        code=code[:3],
    )


@scene("slices", "Slices of a list", "computing")
def slices(rng: random.Random) -> Drawing:
    n = 8
    while True:
        a, b = sorted(rng.sample(range(n + 1), 2))
        step = rng.choice((1, 1, 2))
        chosen = list(range(n))[a:b:step]
        if 2 <= len(chosen) <= 5:
            break

    def name(p: int, q: int, s: int = 1) -> str:
        return f"a[{p}:{q}{f':{s}' if s != 1 else ''}]"

    right = name(a, b, step)
    tries = [(a, b - 1, step), (a, b + 1, step), (a + 1, b, step), (a + 1, b + 1, step), (a, len(chosen), step), (a, b, 3 - step)]  # fmt: skip
    wrong = [name(*t) for t in tries if t[0] < t[1] <= n + 1 and list(range(n))[t[0] : t[1] : t[2]] != chosen]
    sheet = Sheet(320, 92)
    values = rng.sample(range(10, 100), n)
    for k in range(n):
        x = 12 + 37 * k
        if k in chosen:
            sheet.box(x, 30, 37, 40, "zone ka")
        sheet.box(x, 30, 37, 40, "ln km thin")
        sheet.text((x + 18.5, 50), values[k], 15)
        sheet.text((x + 18.5, 17), k, 13, "km")
    return choose(
        rng,
        _("Which slice of the list a is coloured?"),
        sheet.svg(_("Slices of a list")),
        right,
        wrong,
        _("It starts at the first number and stops before the second: here from {first} to {last}.",
          first=chosen[0], last=b - 1) if step == 1
        else _("It starts at the first number, stops before the second, and takes one in two."),
        chosen=chosen,
        n=n,
    )  # fmt: skip


@scene("automaton", "Automata", "computing discrete")
def automaton(rng: random.Random) -> Drawing:
    at = [(70.0, 78.0), (250.0, 78.0), (160.0, 176.0)]
    while True:
        moves = {(s, c): rng.randrange(3) for s in range(3) for c in "ab"}
        reached = {0}
        for _k in range(3):
            reached |= {moves[s, c] for s in reached for c in "ab"}
        loops = sum(moves[s, c] == s for s in range(3) for c in "ab")
        if (
            len(reached) == 3
            and 1 <= loops <= 2
            and all(len({moves[s, c] for c in "ab"}) == 2 for s in range(3))
        ):
            word = "".join(rng.choice("ab") for _k in range(4))
            way = [0]
            for c in word:
                way.append(moves[way[-1], c])
            if len(set(way)) == 3:
                break
    sheet = Sheet(320, 226)
    sheet.arrow((14, 78), (at[0][0] - 19, 78), "kt")
    for (s, c), to in moves.items():
        if s == to:
            end = sheet.loop(at[s], {0: 2.1, 1: 1.05, 2: -math.pi / 2}[s], 18)
            sheet.text(end, c, 15, "it", dx={0: -9, 1: 9, 2: 14}[s], dy=-3)
        else:
            two = any(moves[to, d] == s for d in "ab")
            mid = sheet.bend(at[s], at[to], 13 if two else 0, gap=19)
            (x, y), (u, v) = at[s], at[to]
            long = math.hypot(u - x, v - y)
            sheet.text(mid, c, 15, "it", dx=(v - y) / long * 12, dy=-(u - x) / long * 12)
    for s, p in enumerate(at):
        with sheet.spot(s == way[-1], str(s + 1)):
            sheet.touch(p, 25)
            sheet.node(p, s + 1, 18, size=16)
    return Drawing(
        _("The automaton starts in 1 and reads {word}. Tap the state it ends in.", word=word),
        _("One arrow for each letter: {way}.", way=" → ".join(str(s + 1) for s in way)),
        sheet.svg(_("Automata")),
        facts={"moves": moves, "word": word, "end": way[-1]},
    )


@scene("recursion", "Recursive calls", "computing")
def recursion(rng: random.Random) -> Drawing:
    top = 5
    calls: list[tuple[int, Point, Point | None]] = []
    leaves = itertools.count()
    counted: dict[int, int] = {}

    def call(n: int, level: int) -> Point:
        counted[n] = counted.get(n, 0) + 1
        mine = len(calls)
        calls.append((n, (0.0, 0.0), None))
        if n < 2:
            p = (20 + 40.0 * next(leaves), 20 + 43.0 * level)
        else:
            a, first = len(calls), call(n - 1, level + 1)
            b, second = len(calls), call(n - 2, level + 1)
            p = ((first[0] + second[0]) / 2, 20 + 43.0 * level)
            for child in (a, b):
                calls[child] = (calls[child][0], calls[child][1], p)
        calls[mine] = (n, p, None)
        return p

    call(top, 0)
    asked = rng.choice((0, 1, 2, 3))
    sheet = Sheet(320, 212)
    for _n, p, parent in calls:
        if parent:
            sheet.line(p, parent, "ln km")
    for n, p, _parent in calls:
        sheet.node(p, n, 14, size=14)
    with sheet.after():
        for n, p, _parent in calls:
            if n == asked:
                sheet.dot(p, "ln kb thick", 14)
    right = counted[asked]
    return choose(
        rng,
        _("All the calls that fib(5) makes, where fib(n) = fib(n − 1) + fib(n − 2). How many are fib({n})?", n=asked),
        sheet.svg(_("Recursive calls")),
        str(right),
        [str(k) for k in (right + 1, right - 1, right + 2, right + 3, 1) if k > 0 and k != right],
        _("The same call comes back again and again. Keep each answer, and it is worked out once."),
        asked=asked,
        top=top,
    )  # fmt: skip


@scene("hash-table", "Hash tables", "computing")
def hash_table(rng: random.Random) -> Drawing:
    m = 7
    while True:
        held = rng.sample(range(10, 90), 5)
        new = rng.randrange(20, 98)
        chains = [sum(v % m == k for v in held) for k in range(m)]
        if new not in held and chains[new % m] and new % m and max(chains) <= 2:
            break
    sheet = Sheet(320, 144)
    for k in range(m):
        x = 6 + 44 * k
        with sheet.spot(k == new % m, str(k)):
            sheet.box(x, 22, 44, 118, "touch")
            sheet.box(x + 1.5, 26, 41, 36, "node", 6)
            sheet.text((x + 22, 44), k, 16, "in")
        chain = [v for v in held if v % m == k]
        y = 62.0
        for v in chain:
            sheet.line((x + 22, y), (x + 22, y + 12), "ln km")
            sheet.box(x + 5, y + 12, 34, 26, "wash ka", 5)
            sheet.text((x + 22, y + 25), v, 14)
            y += 38
    return Drawing(
        _("The slot of a key is its remainder when divided by 7. Tap the slot where {key} goes.", key=new),
        _("{key} = {times} × 7 + {rest}: slot {rest}, where it joins the keys already there.",
          key=new, times=new // m, rest=new % m),
        sheet.svg(_("Hash tables")),
        facts={"held": held, "new": new, "m": m},
    )  # fmt: skip


@scene("logic", "Logic of two inputs", "computing discrete")
def logic(rng: random.Random) -> Drawing:
    every = {
        "x AND y": lambda x, y: x and y,
        "x OR y": lambda x, y: x or y,
        "x XOR y": lambda x, y: x != y,
        "NOT (x AND y)": lambda x, y: not (x and y),
        "NOT (x OR y)": lambda x, y: not (x or y),
        "x → y": lambda x, y: (not x) or y,
        "x = y": lambda x, y: x == y,
    }
    whys = {
        "x AND y": _("AND is 1 when both are."),
        "x OR y": _("OR is 1 as soon as one of them is, or both."),
        "x XOR y": _("XOR is 1 when exactly one of them is: no straight line parts its 1s from its 0s."),
        "NOT (x AND y)": _("It is 0 only when both are 1: that is NAND."),
        "NOT (x OR y)": _("It is 1 only when both are 0: that is NOR."),
        "x → y": _("“If x then y” fails in one case only: x is 1 and y is 0."),
        "x = y": _("It is 1 when the two are the same: XOR turned round."),
    }
    name, *others = rng.sample(list(every), 4)
    f = every[name]
    sheet = Sheet(320, 190)
    for x in (0, 1):
        for y in (0, 1):
            p = (110.0 + 100 * x, 134.0 - 92 * y)
            on = bool(f(bool(x), bool(y)))
            sheet.dot(p, "fl ka" if on else "node", 18)
            sheet.text(p, "1" if on else "0", 16, "in on" if on else "in")
        sheet.text((110.0 + 100 * x, 168), f"x = {x}", 14, "km")
        sheet.text((50, 134.0 - 92 * x), f"y = {x}", 14, "km")
    return choose(
        rng,
        _("Two inputs, x and y, each 0 or 1. Which function gives this?"),
        sheet.svg(_("Logic of two inputs")),
        name,
        others,
        whys[name],
        name=name,
    )


def after_passes(kind: str, values: Sequence[int], passes: int) -> list[int]:
    """The list after some passes of a sort."""
    v = list(values)
    n = len(v)
    for k in range(passes):
        if kind == "selection":
            low = min(range(k, n), key=v.__getitem__)
            v[k], v[low] = v[low], v[k]
        elif kind == "insertion":
            j = k + 1
            while j > 0 and v[j - 1] > v[j]:
                v[j - 1], v[j] = v[j], v[j - 1]
                j -= 1
        else:  # bubble
            for j in range(n - 1 - k):
                if v[j] > v[j + 1]:
                    v[j], v[j + 1] = v[j + 1], v[j]
    return v


def sorts_seen(before: list[int], after: list[int], passes: int) -> list[str]:
    """The sorts whose mark a line carries after some passes."""
    done, k = sorted(before), passes + 1
    marks = {
        "insertion": after[:k] == sorted(before[:k]) and after[k:] == before[k:],
        "selection": after[:passes] == done[:passes],
        "bubble": after[-passes:] == done[-passes:],
    }
    return [name for name, seen in marks.items() if seen]


@scene("sorting", "Sorting, half way", "computing")
def sorting(rng: random.Random) -> Drawing:
    n, passes = 7, 3
    kinds = ("insertion", "selection", "bubble")
    while True:
        values = rng.sample(range(1, 10), n)
        results = {k: after_passes(k, values, passes) for k in kinds}
        # Each leaves its own mark and none of the others': the question has one answer.
        if all(sorts_seen(values, results[k], passes) == [k] for k in kinds):
            break
    kind = rng.choice(kinds)
    sheet = Sheet(320, 202)
    for row, (name, line) in enumerate(((_("before"), values), (_("after"), results[kind]))):
        base = 84.0 + 96 * row
        sheet.text((4, base - 34), name, 13, "km", "start")
        for k, v in enumerate(line):
            x = 62.0 + 36 * k
            sheet.box(x, base - 7 * v, 28, 7 * v, "zone ka", 3)
            sheet.text((x + 14, base + 10), v, 14)
    names = {"insertion": _("Insertion sort"), "selection": _("Selection sort"), "bubble": _("Bubble sort")}
    whys = {
        "insertion": _("The first four are in order among themselves, and the rest has not been touched."),
        "selection": _(
            "The three smallest are in their places: each pass picks the smallest of what is left."
        ),
        "bubble": _("The three largest are in their places at the end: each pass pushes the largest up."),
    }
    return choose(
        rng,
        _("Three passes of one sort. Which one?"),
        sheet.svg(_("Sorting, half way")),
        names[kind],
        [names[k] for k in kinds if k != kind],
        whys[kind],
        kind=kind,
        before=values,
        after=results[kind],
    )


@scene("inheritance", "Classes and inheritance", "computing")
def inheritance(rng: random.Random) -> Drawing:
    # A is the parent of B and C, B of D and E.
    parent = {"B": "A", "C": "A", "D": "B", "E": "B"}
    at = {"A": (190.0, 26.0), "B": (112.0, 96.0), "C": (264.0, 96.0), "D": (58.0, 166.0), "E": (166.0, 166.0)}
    while True:
        speaks = {"A", *(k for k in "BCDE" if rng.random() < 0.45)}
        of = rng.choice("DEC")
        found, up = of, 0
        while found not in speaks:
            found, up = parent[found], up + 1
        if up and len(speaks) >= 2:
            break
    names = dict(zip("ABCDE", ("Animal", "Dog", "Cat", "Husky", "Poodle"), strict=True))
    sheet = Sheet(320, 192)
    for child, above in parent.items():
        (x, y), (u, v) = at[child], at[above]
        sheet.arrow((x, y - 22), (u + (x - u) * 0.12, v + 22), "km", head=9)
    for key, (x, y) in at.items():
        with sheet.spot(key == found, names[key]):
            sheet.box(x - 47, y - 22, 94, 44, "node", 7)
            sheet.text((x, y - (8 if key in speaks else 0)), names[key], 14, "in")
            if key in speaks:
                sheet.text((x, y + 10), "speak()", 13, "in mono")
    return Drawing(
        _("x is a {kind}, and an arrow goes from a class to its parent. Tap the class whose speak() runs on x.speak().",
          kind=names[of]),
        _("It is looked for in the object's own class, then in its parent, and up: the first one found runs."),
        sheet.svg(_("Classes and inheritance")),
        facts={"speaks": sorted(speaks), "of": of, "found": found, "parent": parent},
    )  # fmt: skip
