"""
The neuron drawn with a pen (DECISIONS.md D330): the pictures behind web/firing.py.

    python benchmarks/neuron_ink.py              # writes src/cps/web/static/neuron/*.webp
    python benchmarks/neuron_ink.py --look DIR   # the strips on the grounds they stand on, to look at

The owner asked for a neuron that is less "geometric shapes nested and stacked" and chose, of
five, the one drawn as Santiago Ramón y Cajal drew his: in pencil while it is asleep, in ink and
gold once it is recalled. A cell is grown from a seed (arms that wander, thin out and fork,
`GROWN`), then inked point by point by how far each is from the nearest arm, with a hand's
wobble, ink that pools along the edges, the small thorns he drew along every branch and the
grains in the body. Each file is a strip of `STRIP`, the same cell with one arm more in ink each
time, by day (teal on paper) and by night (gold on the sky).

A pen's line does not shrink with the drawing: what is shown small (up to 84 points) is drawn
with a broader nib and without the thorns, as a typeface is cut again for small sizes; what is
shown large is the drawing itself.

Needs numpy, and Pillow, which comes with the `app` extra. Same seed, same pictures.
"""

from __future__ import annotations

import argparse
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cps.web.firing import FULL, STRIP

OUT = Path(__file__).resolve().parents[1] / "src" / "cps" / "web" / "static" / "neuron"
SEED = 318  # of 399 tried, the cell whose arms spread most evenly and cross least
HALF = 52.0  # the drawing goes from -52 to 52 both ways
N = 1024  # points a side, before it is made smaller
# Each arm: its angle, its share of the reach, how stout it is.
GROWN = (
    (-98, 1.0, 1.0),
    (-38, 1.0, 0.85),
    (18, 0.96, 0.85),
    (80, 1.0, 0.95),
    (140, 0.96, 0.85),
    (200, 1.0, 0.9),
)
BODY = 6.4
LIT_FIRST = (0, 3, 1, 4, 2, 5)  # opposite arms in turn, so half a cell is lit all round
Points = np.ndarray


@dataclass
class Cell:
    """A skeleton of short pieces: where each begins and ends, how thick, which arm, how far along it."""

    a: list[Points] = field(default_factory=list)
    b: list[Points] = field(default_factory=list)
    ra: list[float] = field(default_factory=list)
    rb: list[float] = field(default_factory=list)
    arm: list[int] = field(default_factory=list)
    along: list[float] = field(default_factory=list)
    tips: list[tuple[float, float]] = field(default_factory=list)
    soma: list[tuple[float, float, float]] = field(default_factory=list)


def _unit(v: Points) -> Points:
    return v / (np.linalg.norm(v) + 1e-9)


def _slow(rng: np.random.Generator, n: int, length: float) -> Points:
    """A smooth wander: a few slow waves."""
    s = np.linspace(0, 1, n)
    y = np.zeros(n)
    for k in range(1, 5):
        y += rng.normal(0, 1 / k**1.1) * np.sin(math.pi * k * s * length + rng.uniform(0, 6.28))
    return y


def grow(seed: int = SEED, reach: float = 47.0) -> Cell:
    """The cell: six arms from one body, each forking three times."""
    rng = np.random.default_rng(seed)
    cell = Cell()
    turn = rng.uniform(0, 6.28)
    cell.soma = [(0.0, 0.0, BODY)]
    for i in range(3):
        x, y = BODY * 0.34 * math.cos(turn + i * 2.2), BODY * 0.34 * math.sin(turn + i * 2.2)
        rng.normal(0, 0.6)  # its depth, which a drawing on paper has no use for
        cell.soma.append((x, y, BODY * rng.uniform(0.70, 0.82)))
    step, thick, taper, flat = 0.7, 1.75, 0.42, 0.25

    def go(
        pos: Points,
        d: Points,
        r: float,
        r_end: float,
        length: float,
        arm: int,
        done: float,
        total: float,
        left: int,
    ):
        m = max(int(length / step), 3)
        bend = _slow(rng, m, max(length / 26, 0.5)) * 1.05
        lift = _slow(rng, m, 0.7) * flat
        w = 1 + 0.12 * _slow(rng, m, max(length / 9, 1.0))
        heading, z, p, r0, turned = math.atan2(d[1], d[0]), d[2], pos.copy(), r, 0.0
        for k in range(m):
            f = (k + 1) / m
            here = math.atan2(p[1], p[0]) if math.hypot(p[0], p[1]) > BODY * 0.8 else heading
            away = (here - heading + math.pi) % (2 * math.pi) - math.pi
            turned = heading + 0.42 * bend[k] + 0.30 * away * min(1.0, f * 2)
            q = p + _unit(np.array([math.cos(turned), math.sin(turned), z * (1 - f) + 0.4 * lift[k]])) * step
            r1 = max((r0 + (r_end - r0) * f**0.85) * w[k], 0.35)
            cell.a.append(p), cell.b.append(q), cell.ra.append(r), cell.rb.append(r1)
            cell.arm.append(arm), cell.along.append(min((done + (k + 1) * step) / total, 1.0))
            p, r = q, r1
        if left <= 0:
            cell.tips.append((float(p[0]), float(p[1])))
            return
        rest = total - done - m * step
        side = rng.choice([-1, 1])
        wide, narrow = (
            side * math.radians(rng.uniform(20, 42)),
            -side * math.radians(rng.uniform(20, 42)) * 1.15,
        )
        for off, share, fat in ((wide, 1.0, 0.88), (narrow, rng.uniform(0.62, 0.95), 0.72)):
            part = rest * share * (1.0 if left == 1 else rng.uniform(0.44, 0.60))
            to = np.array([math.cos(turned + off), math.sin(turned + off), rng.normal(0, flat * 0.5)])
            thin = r * fat
            go(
                p.copy(),
                to,
                thin,
                max(thin * taper, 0.42),
                max(part, 5 * step),
                arm,
                done + m * step,
                total,
                left - 1,
            )

    for i, (angle, share, fat) in enumerate(GROWN):
        th = math.radians(angle + rng.normal(0, 5))
        total = reach * share - BODY * 0.5
        out = np.array([math.cos(th), math.sin(th), 0.0])
        to = np.array([math.cos(th), math.sin(th), rng.normal(0, flat * 0.5)])
        first = total * rng.uniform(0.26, 0.40)
        go(out * BODY * 0.5, to, thick * fat * 1.25, thick * fat * 0.72, first, i, 0.0, total, 3)
    return cell


def _ease(a: float, b: float, x: Points) -> Points:
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _mix(a: Points, b: Points, f: Points) -> Points:
    f = f[..., None] if np.ndim(f) == 2 else f
    return np.asarray(a) * (1 - f) + np.asarray(b) * f


def _noise(scale: float, seed: int, octaves: int = 4) -> Points:
    """Smooth clouds between 0 and 1."""
    rng = np.random.default_rng(seed)
    out, amp = np.zeros((N, N)), 1.0
    for o in range(octaves):
        m = max(int(scale * 2**o), 2)
        side = round((m + 3) * (N + 8) / m)
        cloud = Image.fromarray(rng.random((m + 3, m + 3)).astype(np.float32)).resize(
            (side, side), Image.BICUBIC
        )
        out += amp * np.asarray(cloud)[:N, :N]
        amp *= 0.5
    return (out - out.min()) / (np.ptp(out) + 1e-9)


def _blur(p: Points, sigma: float) -> Points:
    size = int(3 * sigma) + 1
    kernel = np.exp(-(np.arange(-size, size + 1) ** 2) / (2 * sigma * sigma))
    kernel /= kernel.sum()
    for _ in range(2):
        padded = np.pad(p, ((0, 0), (size, size)), mode="edge")
        p = np.stack([np.convolve(row, kernel, "valid") for row in padded]).T
    return p


def _nearest(
    a: Points, b: Points, ra: Points, rb: Points, reach: float = 9.0
) -> tuple[Points, Points, Points]:
    """For each point, the nearest piece of the skeleton: how far its skin is, which one, how thick there."""
    u = N / (2 * HALF)
    best, who, thick = np.full((N, N), 1e9), np.full((N, N), -1), np.ones((N, N))
    at = (np.arange(N) + 0.5) / u - HALF
    for s in range(len(a)):
        lo = np.clip(((a[s] - reach + HALF) * u).astype(int), 0, N)
        hi = np.clip(((a[s] + reach + HALF) * u).astype(int) + 1, 0, N)
        box = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
        qx, qy = at[box[1]][None, :] - a[s, 0], at[box[0]][:, None] - a[s, 1]
        dx, dy = b[s] - a[s]
        h = np.clip((qx * dx + qy * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
        r = ra[s] + (rb[s] - ra[s]) * h
        d = np.hypot(qx - dx * h, qy - dy * h) - r
        nearer = d < best[box]
        best[box] = np.where(nearer, d, best[box])
        who[box] = np.where(nearer, s, who[box])
        thick[box] = np.where(nearer, r, thick[box])
    return best, who, thick


def _over(bottom: Points, top: Points) -> Points:
    """One see-through picture on another."""
    a, b = top[..., 3:], bottom[..., 3:]
    o = a + b * (1 - a)
    return np.concatenate([(top[..., :3] * a + bottom[..., :3] * b * (1 - a)) / np.maximum(o, 1e-6), o], -1)


def _rgba(colour: Points, a: Points) -> Points:
    return np.concatenate(
        [np.clip(np.broadcast_to(colour, (*a.shape, 3)), 0, 1), np.clip(a, 0, 1)[..., None]], -1
    )


@dataclass
class Drawing:
    """One cell, asleep and awake, by day and by night, and which arm every point belongs to."""

    asleep: dict[str, Points]
    awake: dict[str, Points]
    arm: Points
    body: Points


def draw(cell: Cell, nib: float = 0.98, least: float = 0.20, thorns: bool = True) -> Drawing:
    """The cell in pencil and in ink. `nib` and `least`: how broad the pen is, and its thinnest line."""
    k, u = N / 1024, N / (2 * HALF)
    rng = np.random.default_rng(SEED + 11)
    a3, b3 = np.array(cell.a), np.array(cell.b)
    along, arms = np.array(cell.along), np.array(cell.arm)
    pen = lambda r: np.maximum(np.asarray(r) * nib - 0.10, least)  # noqa: E731
    a, b, ra, rb = a3[:, :2], b3[:, :2], pen(cell.ra), pen(cell.rb)
    spikes = []  # the thorns: short strokes off the branch, never on the body
    for i in range(len(a3)):
        if np.hypot(*a3[i, :2]) < 9 or rng.random() > 0.24:
            continue
        d = b3[i] - a3[i]
        q = np.array([-d[1], d[0], 0]) * rng.choice([-1, 1]) + d * rng.uniform(-0.5, 0.5)
        q /= np.linalg.norm(q) + 1e-9
        spikes.append(
            (a3[i, :2], (a3[i] + q * (cell.rb[i] + rng.uniform(0.40, 0.95)))[:2], arms[i], along[i])
        )
    if thorns:
        a, b = np.vstack([a, [s[0] for s in spikes]]), np.vstack([b, [s[1] for s in spikes]])
        ra, rb = np.r_[ra, np.full(len(spikes), 0.11)], np.r_[rb, np.full(len(spikes), 0.17)]
        arms = np.r_[arms, [s[2] for s in spikes]].astype(int)
    d, who, thick = _nearest(a, b, ra, rb)
    yy, xx = np.mgrid[0:N, 0:N]
    x, y = (xx + 0.5) / u - HALF, (yy + 0.5) / u - HALF
    heart = np.min([np.hypot(x - sx, y - sy) - r * 0.93 for sx, sy, r in cell.soma], 0)
    # The arms leave the body in a curve, as a pen turns; the hand is never quite steady.
    skin = -np.log(np.exp(-np.minimum(d, 400) * 0.9) + np.exp(-heart * 0.9)) / 0.9
    wobble = (_noise(60, SEED, 3) - 0.5) * 0.42 + (_noise(190, SEED + 1, 2) - 0.5) * 0.20
    paper = _noise(210, 77, 2)
    edge = skin + wobble * np.clip(0.35 + np.clip(thick, 0, 1.6) * 0.5, 0, 1)
    soft = 0.55 / u
    ink = 1 - _ease(-soft, soft, edge)
    arm = np.where(who >= 0, arms[np.maximum(who, 0)], 0)
    # In the ink: darker along the edge, where it pools, and the grains put in the body with the pen's tip.
    pool, wash = np.exp(-np.clip(-edge, 0, 9) / 0.55), _noise(9, SEED + 2, 4)
    grains = np.zeros((N, N))
    for _ in range(330):
        way, far = rng.uniform(0, 6.28), 6.2 * math.sqrt(rng.random())
        gx, gy = far * math.cos(way), far * math.sin(way)
        if math.hypot(gx + 0.4, gy + 0.4) > 3.2:
            size = rng.uniform(0.10, 0.22)
            grains += np.exp(-((x - gx) ** 2 + (y - gy) ** 2) / (2 * size * size))
    grains = np.clip(grains, 0, 1)
    nucleus = np.hypot((x + 0.4) * 1.05, y + 0.4) + wobble * 1.2
    ring, white = np.exp(-(((nucleus - 2.75) / 0.20) ** 2)), 1 - _ease(2.55, 2.8, nucleus)
    dot = 1 - _ease(0.75, 0.95, np.hypot(x + 0.8, y - 0.1) + wobble * 0.6)
    gold = np.zeros((N, N))
    for tx, ty in cell.tips:
        gold = np.maximum(gold, np.exp(-((np.hypot(x - tx, y - ty) / 2.5) ** 2)))
    light, inside = _blur(ink, 9 * k), 1 - _ease(-1.0, 0.2, heart)

    def awake(night: bool) -> Points:
        dark, pale = (
            ((0.02, 0.30, 0.33), (0.03, 0.47, 0.45)) if not night else ((1.0, 0.84, 0.47), (1.0, 0.93, 0.70))
        )
        spark = (0.93, 0.62, 0.10) if not night else (1.0, 0.78, 0.30)
        a = ink * (0.74 + 0.26 * np.clip(pool + 0.35 * wash, 0, 1))
        a = np.maximum(a * (1 - inside * 0.52 * (1 - pool)), grains * ink * 0.9) * (1 - white)
        a = np.maximum(a, np.maximum(ring * 0.9, dot))
        c = _mix(_mix(pale, dark, np.clip(pool * 0.8 + wash * 0.35, 0, 1)), spark, dot)
        blot = np.maximum(
            gold * (0.55 + 0.45 * _noise(30, SEED + 4)) * (0.40 if night else 0.34), white * 0.55
        )
        halo = np.clip(light * 1.5, 0, 1) * (0.5 + 0.5 * wash) * (0.10 if night else 0.16)
        glow = _rgba(np.array([0.95, 0.72, 0.30] if night else [0.10, 0.70, 0.66]), halo)
        return _over(_over(glow, _rgba(spark, blot)), _rgba(_mix(c, spark, gold**1.4 * 0.85), a))

    def asleep(night: bool) -> Points:
        line = (
            ink * np.clip(1.35 - 1.05 * paper, 0.25, 1) * (0.45 + 0.55 * np.exp(-np.clip(-edge, 0, 9) / 0.30))
        )
        line = np.maximum(line * (1 - white), ring * 0.6 * (1.1 - paper))
        return _rgba((0.50, 0.58, 0.92) if night else (0.36, 0.43, 0.57), line * (0.95 if night else 1.0))

    grounds = {"day": False, "night": True}
    return Drawing(
        {g: asleep(n) for g, n in grounds.items()},
        {g: awake(n) for g, n in grounds.items()},
        arm,
        1 - _ease(0, 3, heart),
    )


def lit(drawing: Drawing, ground: str, level: int) -> Points:
    """The cell with `level` of its arms in ink, the rest in pencil; its body is inked with the first."""
    on = np.isin(drawing.arm, LIT_FIRST[:level]).astype(float)
    on = np.maximum(on, drawing.body) if level else on * 0
    on = _blur(on, N / 512 * 2.2)[..., None]
    off, awake = drawing.asleep[ground], drawing.awake[ground]
    a = off[..., 3:] * (1 - on) + awake[..., 3:] * on
    c = (off[..., :3] * off[..., 3:] * (1 - on) + awake[..., :3] * awake[..., 3:] * on) / np.maximum(a, 1e-6)
    return np.concatenate([c, a], -1)


def _smaller(p: Points, px: int) -> Points:
    """Smaller, each colour weighed by how solid it is, so that no dark rim appears."""
    a = p[..., 3:]
    layers = np.concatenate([p[..., :3] * a, a], -1).astype(np.float32)
    small = [np.asarray(Image.fromarray(layers[..., i]).resize((px, px), Image.LANCZOS)) for i in range(4)]
    q = np.clip(np.stack(small, -1), 0, 1)
    return np.concatenate([q[..., :3] / np.maximum(q[..., 3:], 1e-4), q[..., 3:]], -1)


def strip(drawing: Drawing, ground: str, px: int) -> Image.Image:
    """`STRIP`, side by side: the pictures web/firing.py chooses from."""
    cells = np.concatenate([_smaller(lit(drawing, ground, level), px) for level in STRIP], 1)
    return Image.fromarray((np.clip(cells, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


# Three points for each of a phone's at the largest each is shown (84 and 180); the large one is only on the
# night.
SMALL: dict[str, float | bool] = {"nib": 1.35, "least": 0.42, "thorns": False}
STRIPS = (("small", 252, SMALL, ("day", "night")), ("large", 540, {}, ("night",)))


def _made(which: tuple[str, int, dict, tuple[str, ...]]) -> list[tuple[str, Image.Image]]:
    size, px, pen, grounds = which
    drawing = draw(grow(), **pen)
    return [(f"{size}-{ground}", strip(drawing, ground, px)) for ground in grounds]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--look", type=Path, help="write the strips on their grounds there, and nothing in the app"
    )
    look = parser.parse_args().look
    assert len(GROWN) == FULL
    out = look or OUT
    out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(len(STRIPS)) as pool:
        drawn = [one for made in pool.map(_made, STRIPS) for one in made]
    for name, art in drawn:
        path = out / f"{name}.{'png' if look else 'webp'}"
        if look:
            ground = (13, 20, 52, 255) if name.endswith("night") else (246, 248, 252, 255)
            sheet = Image.new("RGBA", (art.width, art.height + 3 * 72), ground)
            sheet.alpha_composite(art)
            sheet.alpha_composite(art.resize((3 * 72 * len(STRIP), 3 * 72), Image.LANCZOS), (0, art.height))
            sheet.convert("RGB").save(path)
        else:
            art.save(path, quality=74, method=6, alpha_quality=60)
        print(f"{path.name}: {art.width} x {art.height}, {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
