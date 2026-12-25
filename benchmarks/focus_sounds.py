"""
The focus page's recorded sounds (DECISIONS.md D210), made again from their sources.

The owner, 2026-11-26, after D207's sounds made by the browser: "the sounds for focus are not
really what they are meant to be, pick better more earthy vibes, add lo-fi, i want the hum and
chatter from the café, the rain droplets on the window, the crackle of the fire". Each sound is
now a recording in the public domain (CC0), listed in `SOURCES` with where it comes from; this
script cuts each one into a loop that never jumps, brings them to one loudness and writes the
MP3 files the focus page plays (`src/cps/web/static/sounds/`) and their notice.

A loop is `length` seconds of the recording from `start`, its first `fade` seconds mixed with
the `fade` seconds that follow the loop's end (an equal-power crossfade), so its last sample
leads into its first. A piece of music that ends ends: it gets a moment of silence and starts
again (`fade` 0). The file then carries a quarter of a second of the loop's end before it and of
its start after it (`PAD`), so that a decoder that adds or drops a few milliseconds at the start
still loops between `PAD` and `PAD + length` on the same samples: the page loops there
(`sound.js`, `RECORDED`).

D319: on an iPhone the page repeats the loop's MP3 frames one turn after another, since only a file
that goes on by itself is heard there with the screen off. So a loop is brought to a whole number of
frames (its speed changed by less than two parts in ten thousand, a third of a hundredth of a
semitone), and the encoder is told not to share bits between frames (`-reservoir 0`). The margins
then make the frame that follows a turn the same, to the byte, as the one that starts it, which
`seamless` checks: turns put together are what the encoder would have made of an endless loop.

D347: two sounds are made here by a rule, `pads` and `hush`, and the forest's birds are put behind a wind
(`wind`). All of it is made going round the loop, so there is no seam to hide. How restful a sound is
is measured, for it cannot be heard here: how far its loudness goes up and down, how many times a
minute something begins, how much its colour changes in a quarter of a second (`restless`).

Needs ffmpeg with libmp3lame, NumPy, and the network (Freesound's previews, the Internet
Archive). Run from the repository's root:

    python benchmarks/focus_sounds.py               # every file, and their notice
    python benchmarks/focus_sounds.py pads hush     # these alone
    python benchmarks/focus_sounds.py --restless    # nothing made: how restful the files there are

Prints each sound's loop, loudness before and after, peak and file size.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from itertools import pairwise
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from cps.focussounds import FRAME, MADE, PAD, RATE, SOURCES, Made, Source

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "cps" / "web" / "static" / "sounds"
CACHE = ROOT / ".cache" / "focus_sounds"  # the downloads, kept out of the repository
PEAK = -2.0  # dBFS: at most this, whatever the loudness asks
# LAME's variable bitrate: about 115 kbit/s for an ambience, whose noise needs the bits, and
# about 100 for a piece of music, longer and kinder to the encoder.
QUALITY = {"ambience": "6", "music": "7"}


def fetch(source: Source) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{source.key}{Path(source.url).suffix or '.mp3'}"
    if not path.exists():
        request = urllib.request.Request(source.url, headers={"User-Agent": "cps-focus-sounds/1"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            path.write_bytes(answer.read())
    return path


def decode(path: Path) -> np.ndarray:
    """The recording as stereo float samples at `RATE`."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"],
        check=True,
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(np.float64)


def loudness(samples: np.ndarray) -> tuple[float, float]:
    """Integrated loudness (LUFS) and sample peak (dBFS), by ffmpeg's EBU R 128 meter."""
    found = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-f",
            "f32le",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-i",
            "-",
            "-af",
            "ebur128=peak=sample",
            "-f",
            "null",
            "-",
        ],
        input=samples.astype("<f4").tobytes(),
        capture_output=True,
        check=True,
    ).stderr.decode()
    summary = found[found.rindex("Summary:") :]
    lufs = float(summary.split("I:")[1].split("LUFS")[0])
    peak = float(summary.split("Peak:")[1].split("dBFS")[0])
    return lufs, peak


def looped(samples: np.ndarray, source: Source) -> np.ndarray:
    """The loop: `length` seconds from `start`, its seam crossfaded, or a piece and its rest."""
    a = int(source.start * RATE)
    n = round(source.length * RATE)
    if source.fade == 0:
        piece = samples[a : a + n]
        return np.concatenate([piece, np.zeros((int(source.rest * RATE), 2))])
    x = int(source.fade * RATE)
    seg = samples[a : a + n + x]
    if len(seg) < n + x:
        raise SystemExit(f"{source.key}: the recording is shorter than start + length + fade")
    t = np.linspace(0, np.pi / 2, x)[:, None]
    out = seg[:n].copy()
    out[:x] = seg[:x] * np.sin(t) + seg[n : n + x] * np.cos(
        t
    )  # equal power: uncorrelated noise keeps its level
    return out


def whole(loop: np.ndarray, source: Source) -> np.ndarray:
    """The loop resampled to a whole number of MP3 frames (D319). It goes round, so its spectrum
    says it exactly: a longer or shorter one of the same waves is the same sound."""
    n = source.frames * FRAME
    if n == len(loop):
        return loop
    return np.fft.irfft(np.fft.rfft(loop, axis=0), n, axis=0) * (n / len(loop))


def limited(loop: np.ndarray) -> np.ndarray:
    """The loop with its loudest moments (a crackle, a cup) held under `PEAK` by ffmpeg's
    look-ahead limiter, run over two turns of the loop and the second kept, so the limiter
    comes to the seam already listening and the loop still joins."""
    twice = np.concatenate([loop, loop])
    limit = 10 ** (PEAK / 20)
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-i",
            "-",
            "-af",
            f"alimiter=limit={limit:.4f}:attack=2:release=40:level=0:latency=1",
            "-f",
            "f32le",
            "-",
        ],
        input=twice.astype("<f4").tobytes(),
        capture_output=True,
        check=True,
    ).stdout
    out = np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(np.float64)
    return out[len(loop) : 2 * len(loop)]


# -- D347: made here -------------------------------------------------------------------------------
# Every wave of these goes round its loop a whole number of times, so the end is the start.


def ear(f: np.ndarray) -> np.ndarray:
    """What the ear gives each frequency (A-weighting), as a gain."""
    f2 = np.maximum(f, 1e-3) ** 2
    top = 12194**2 * f2**2
    return 1.2589 * top / ((f2 + 20.6**2) * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2)) * (f2 + 12194**2))


def low(f: np.ndarray, at: float, order: int) -> np.ndarray:
    return 1 / np.sqrt(1 + (f / at) ** (2 * order))


def high(f: np.ndarray, at: float, order: int) -> np.ndarray:
    return 1 / np.sqrt(1 + (at / np.maximum(f, 1e-3)) ** (2 * order))


def noise(n: int, rng: np.random.Generator, gain: np.ndarray) -> np.ndarray:
    """Noise whose spectrum is `gain`, one ear."""
    waves = (rng.normal(size=len(gain)) + 1j * rng.normal(size=len(gain))) * gain
    waves[0] = 0
    out = np.fft.irfft(waves, n)
    return out / np.sqrt((out**2).mean())


def wide(n: int, rng: np.random.Generator, gain: np.ndarray, apart: float) -> np.ndarray:
    """The same in two ears, half of it shared."""
    both = noise(n, rng, gain)
    return np.stack([both + apart * noise(n, rng, gain) for _ear in range(2)], axis=1)


def wander(n: int, rng: np.random.Generator, turns: tuple[int, ...], depth: float) -> np.ndarray:
    """A gain that rises and falls by some `depth` dB in slow waves, so many `turns` to the loop."""
    t = np.arange(n) / n
    return 10 ** (depth * sum(np.cos(2 * np.pi * (k * t + rng.random())) for k in turns) / len(turns) / 20)


def heard(x: np.ndarray) -> np.ndarray:
    """The power of each moment as the ear has it."""
    gain = ear(np.fft.rfftfreq(len(x), 1 / RATE))
    return sum(np.fft.irfft(np.fft.rfft(x[:, k]) * gain, len(x)) ** 2 for k in range(2))


def even(x: np.ndarray, seconds: float = 3.0, share: float = 0.85) -> np.ndarray:
    """As loud all along: what swells over a few seconds is held."""
    blur = np.exp(-2 * (np.pi * np.fft.rfftfreq(len(x), 1 / RATE) * seconds / 2.5) ** 2)
    level = np.maximum(np.fft.irfft(np.fft.rfft(heard(x)) * blur, len(x)), 1e-12)
    return x * ((level / level.mean()) ** (-share / 2))[:, None]


def room(x: np.ndarray, rng: np.random.Generator, seconds: float) -> np.ndarray:
    """In a wide room: to each ear its own tail of noise that dies away, all round the loop."""
    n, out = len(x), np.zeros_like(x)
    t = np.arange(int(2 * seconds * RATE)) / RATE
    dull = low(np.fft.rfftfreq(n, 1 / RATE), 1400, 2)
    for k in range(2):
        tail = np.zeros(n)
        tail[: len(t)] = rng.normal(size=len(t)) * 10 ** (-3 * t / seconds) * np.minimum(1, t / 0.05)
        wet = np.fft.irfft(np.fft.rfft(x[:, k]) * np.fft.rfft(tail) * dull, n)
        out[:, k] = wet * np.sqrt((x[:, k] ** 2).mean() / (wet**2).mean())
    return out


def hush(n: int) -> np.ndarray:
    """A low steady noise, darker than a fan's: brown noise with enough above its lowest notes for a
    phone's speaker."""
    rng = np.random.default_rng(1)
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = high(f, 70, 2) * low(f, 600, 1) * low(f, 4000, 2) / np.sqrt(np.maximum(f, 40))
    return wide(n, rng, gain, 0.8) * wander(n, rng, (1, 2, 3), 1.2)[:, None]


# Four chords with the same E above them all, so nothing up there makes a tune: D, G, B minor, A.
CHORDS = ((38, 45, 54, 57, 64), (43, 50, 55, 59, 64), (35, 47, 50, 54, 57, 64), (45, 52, 57, 61, 64))


def pads(n: int) -> np.ndarray:
    """Long chords. Each stands for sixteen seconds and turns into the next in sixteen; a note two
    chords share does not move. Dull notes, three to a voice a hair apart, mostly their room, and a
    breath of air under them."""
    rng = np.random.default_rng(5)
    t, long = np.arange(n) / RATE, n / RATE
    count, place = len(CHORDS), np.arange(n) / n * len(CHORDS)
    share = []
    for k in range(count):
        far = np.abs((place - k + count / 2) % count - count / 2)
        share.append(np.cos(np.pi * np.clip((far - 0.25) / 0.5, 0, 1) / 2) ** 2)
    out = np.zeros((n, 2))
    for note in sorted({x for chord in CHORDS for x in chord}):
        there = np.sqrt(sum(s for s, chord in zip(share, CHORDS, strict=True) if note in chord))
        weight = 1.0 if note < 48 else 0.75 if note < 60 else 0.4
        for cents, pan, much in ((-1.6, 0.2, 0.6), (0, 0.5, 1.0), (1.76, 0.8, 0.6)):
            voice = np.zeros(n)
            for k in range(1, 9):
                hz = 440 * 2 ** ((note - 69) / 12 + cents / 1200) * k
                hz = round(hz * long) / long  # a whole number of waves in the loop
                if hz > 2400:
                    break
                voice += np.cos(2 * np.pi * (hz * t + rng.random())) / k**2 * low(np.array([hz]), 1100, 2)[0]
            voice *= weight * much * there * wander(n, rng, (2, 3, 5), 1.0)
            out += voice[:, None] * np.array([np.cos(pan * np.pi / 2), np.sin(pan * np.pi / 2)])
    out /= np.sqrt((out**2).mean())
    out = 0.5 * out + 1.1 * room(out, rng, 6.0)
    out /= np.sqrt((out**2).mean())
    f = np.fft.rfftfreq(n, 1 / RATE)
    air = high(f, 180, 2) * low(f, 700, 1) / np.sqrt(np.maximum(f, 40))
    breath = np.stack([noise(n, rng, air) for _ear in range(2)], axis=1)
    return even(out + 0.14 * breath * wander(n, rng, (1, 2, 3), 2.0)[:, None])


def wind(n: int) -> np.ndarray:
    """Wind in leaves, some way off: it comes and goes, and hisses little."""
    rng = np.random.default_rng(3)
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = high(f, 160, 2) * low(f, 900, 1) * low(f, 5000, 2) / np.sqrt(np.maximum(f, 40))
    return wide(n, rng, gain, 0.9) * wander(n, rng, (2, 3, 5, 7), 3.5)[:, None]


def behind(x: np.ndarray, db: float) -> np.ndarray:
    """A recording `db` under the wind, both as the ear has them."""
    air = wind(len(x))
    return air / np.sqrt(heard(air).mean()) + x / np.sqrt(heard(x).mean()) * 10 ** (-db / 20)


def restless(x: np.ndarray) -> tuple[float, float, float]:
    """How far the loudness of half a second goes up and down, in dB (its 5th to its 95th percentile);
    how many times a minute something begins (a tenth of a second 4 dB over the second before it); how much
    the colour changes in a quarter of a second, in dB, over the third octaves from 60 Hz to 16 kHz."""
    size, hop = 4096, RATE // 20
    f = np.fft.rfftfreq(size, 1 / RATE)
    windows = np.lib.stride_tricks.sliding_window_view(x.mean(axis=1), size)[::hop]
    power = (np.abs(np.fft.rfft(windows * np.hanning(size), axis=1)) * ear(f)) ** 2
    every = power.sum(axis=1)
    half = 10 * np.log10(np.convolve(every, np.ones(10) / 10, mode="valid") + 1e-12)
    tenth = 10 * np.log10(np.convolve(every, np.ones(2) / 2, mode="valid") + 1e-12)
    begun, last = 0, -99
    for i in range(20, len(tenth)):
        if tenth[i] > np.median(tenth[i - 20 : i]) + 4:
            begun, last = begun + (i - last > 4), i
    edges = 1000 * 2 ** (np.arange(-12, 14) / 3)
    bands = np.stack([power[:, (f >= a) & (f < b)].sum(axis=1) for a, b in pairwise(edges)])
    colour = 10 * np.log10(bands + bands.max() * 1e-5)
    colour = np.stack([np.convolve(band, np.ones(5) / 5, mode="valid") for band in colour])
    up_and_down = np.percentile(half, 95) - np.percentile(half, 5)
    return up_and_down, begun / (len(tenth) * hop / RATE / 60), np.abs(colour[:, 5:] - colour[:, :-5]).mean()


def write(source: Source | Made) -> dict:
    if isinstance(source, Made):
        loop = {"pads": pads, "hush": hush}[source.key](source.frames * FRAME)
        return save(source, loop, "music" if source.key == "pads" else "ambience")
    samples = decode(fetch(source))
    if source.mono:
        samples = np.repeat(samples.mean(axis=1, keepdims=True), 2, axis=1)
    loop = whole(looped(samples, source), source)
    if source.behind:
        loop = behind(loop, source.behind)
    return save(source, loop, "ambience" if source.fade else "music")


def save(source: Source | Made, loop: np.ndarray, kind: str) -> dict:
    before, crest = loudness(loop)
    crest -= before  # how far its loudest sample stands over its average, in dB
    loop = loop * 10 ** ((source.level - before) / 20)
    if 20 * np.log10(np.abs(loop).max() + 1e-12) > PEAK:
        loop = limited(loop)
    p = int(PAD * RATE)
    padded = np.concatenate([loop[-p:], loop, loop[:p]])
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{source.key}.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "f32le",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-i",
            "-",
            *(["-ac", "1"] if isinstance(source, Source) and source.mono else []),
            "-c:a",
            "libmp3lame",
            "-q:a",
            QUALITY[kind],
            "-reservoir",
            "0",
            "-map_metadata",
            "-1",
            "-id3v2_version",
            "0",
            "-write_xing",
            "1",
            str(target),
        ],
        input=padded.astype("<f4").tobytes(),
        check=True,
    )
    after, top = loudness(loop)
    # Decoded again, the file is its loop and the two margins, to the sample: the encoder's
    # delay is written in its header (`-write_xing`) and taken off.
    decoded = len(decode(target)) / RATE
    return {
        "key": source.key,
        "loop": round(len(loop) / RATE, 3),
        "decoded": round(decoded - len(padded) / RATE, 4),
        "crest": crest,
        "before": before,
        "after": after,
        "peak": top,
        "bytes": target.stat().st_size,
        "seamless": seamless(target.read_bytes(), source),
    }


KBPS = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
FIRST = 5  # the frame a turn starts from: past the header, inside the loop's margin (`sound.js`)


def frames(data: bytes) -> list[bytes]:
    """An MP3's frames, the header one first."""
    out, i = [], 0
    while i + 4 <= len(data):
        if data[i] != 0xFF or data[i + 1] & 0xFE != 0xFA:
            raise SystemExit(f"no frame at byte {i}")
        size = 144_000 * KBPS[data[i + 2] >> 4] // RATE + (data[i + 2] >> 1 & 1)
        out.append(data[i : i + size])
        i += size
    return out


def seamless(data: bytes, source: Source | Made) -> bool:
    """Whether the loop's frames can follow themselves (D319): none leans on the bits of the one
    before, and those around the end of a turn are, to the byte, those around its start."""
    found = frames(data)
    alone = not any(f[4] << 1 | f[5] >> 7 for f in found)
    return alone and all(found[k] == found[k + source.frames] for k in range(FIRST - 1, FIRST + 3))


def notice() -> str:
    lines = [
        "# The focus page's sounds",
        "",
        "Recordings in the public domain, cut into loops and brought to one loudness by",
        "`benchmarks/focus_sounds.py` (DECISIONS.md D210), their speed changed by less than 0.02 % so",
        "that a loop is a whole number of MP3 frames (D319). Nothing else of them is changed, but where",
        "it says so. Two sounds are the app's own, made by a rule of that script (D347): pads.mp3 and",
        "hush.mp3.",
        "",
    ]
    for s in SOURCES:
        lines += [
            f"## {s.key}.mp3",
            "",
            f"- {s.title}, by {s.author}",
            f"- {s.page}",
            f"- Licence: {s.licence}",
            f"- From {s.start:g} s, {s.length:g} s long"
            + (f", the seam crossfaded over {s.fade:g} s" if s.fade else f", then {s.rest:g} s of silence"),
            *([f"- {s.behind:g} dB under a wind made by the same script (D347)"] if s.behind else []),
            "",
        ]
    return "\n".join(lines)


def main() -> int:
    if "--restless" in sys.argv:
        print(f"{'':10}{'up and down':>13}{'begins a minute':>17}{'changes':>9}")
        for file in sorted(OUT.glob("*.mp3")):
            wide_dB, begins, change = restless(decode(file))
            print(f"{file.stem:10}{wide_dB:10.1f} dB{begins:17.1f}{change:6.2f} dB")
        return 0
    named = set(sys.argv[1:])
    rows = [write(s) for s in (*SOURCES, *MADE) if not named or s.key in named]
    (OUT / "NOTICE.md").write_text(notice(), encoding="utf-8")
    for r in rows:
        print(
            f"{r['key']:10} loop {r['loop']:7.3f} s (decoded {r['decoded']:+.4f} s)  "
            f"crest {r['crest']:4.1f} dB  {r['before']:6.1f} → {r['after']:6.1f} LUFS  "
            f"peak {r['peak']:5.1f} dBFS  {r['bytes'] / 1024:6.0f} KB  "
            + ("its frames follow themselves" if r["seamless"] else "ITS TURNS SHOW A SEAM")
        )
    print(json.dumps({r["key"]: r["loop"] for r in rows}))
    print(f"total {sum(r['bytes'] for r in rows) / 1024 / 1024:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
