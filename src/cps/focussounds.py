"""
The recordings behind the focus page's sounds (DECISIONS.md D210).

D207 made every sound in the browser; the owner, 2026-11-26: "the sounds for focus are not
really what they are meant to be, pick better more earthy vibes, add lo-fi, i want the hum and
chatter from the café, the rain droplets on the window, the crackle of the fire". Each sound but
binaural is now a recording in the public domain (CC0), named here with where it comes from and
the part of it the page loops. `benchmarks/focus_sounds.py` makes the files from this table
(`web/static/sounds/<key>.mp3`) and their notice; `service.focus_sound` tells the page which
sounds are recorded and how long each loop is. Binaural stays made by the browser: two tones a
few hertz apart are what it is.

Rejected: recordings under a licence that asks for credit or forbids changes (CC BY, CC BY-NC,
Pixabay's): CC0 asks nothing, so the files can be cut, mixed and shipped with the app without a
condition to keep. Recordings longer than the loops: a minute or more of an ambience does not
show its seam, and each file stays under about a megabyte, fetched only when its sound is played.

D319: an iPhone plays a sound with its screen off only as one file that goes on by itself, so there
the page puts the loop's MP3 frames one turn after another into a file of twenty minutes
(`sound.js`). For that a loop is a whole number of frames, and each frame is whole in itself.

D347 (the owner, 2026-12-25: "you want to have soft, smooth sounds that help you focus rather
than something that distracts you"): the stars and the library, whose own sound was music with a
tune and a beat, have one made by a rule instead (`MADE`), long chords that turn into one another
and a low steady hush; the forest's birds are behind a wind made the same way (`behind`). Lo-fi,
jazz and the piano are there for who chooses them.
"""

from __future__ import annotations

from dataclasses import dataclass

PAD = 0.25  # seconds of the loop's other end kept on each side of it in the file
RATE = 44_100  # samples a second
FRAME = 1152  # samples in an MP3 frame


class _Loop:
    """A loop's length in its file, in whole MP3 frames (D319)."""

    key: str
    length: float
    rest: float

    @property
    def frames(self) -> int:
        return round((self.length + self.rest) * RATE / FRAME)

    @property
    def loop(self) -> float:
        """The same in seconds: the page loops from `PAD` to `PAD + loop`."""
        return round(self.frames * FRAME / RATE, 6)


@dataclass(frozen=True)
class Source(_Loop):
    key: str  # the sound's key in `service.FOCUS_SOUNDS`
    title: str  # as its author named it
    author: str
    page: str  # where it is described, with its licence
    url: str  # the file fetched
    licence: str
    start: float  # seconds into the recording where the loop starts
    length: float  # the loop's length in seconds
    fade: float  # the crossfade at the loop's seam; 0 for a piece that ends and starts again
    rest: float = 0.0  # seconds of silence after a piece that ends
    mono: bool = False
    # LUFS: every sound alike, but a fire's crackles, held lower than its peaks ask. As loud as a
    # phone's own volume needs (D319); where the page sets the volume, `sound.js` brings it down.
    level: float = -20.0
    behind: float = 0.0  # D347: dB the recording is under a wind made here, 0 with none


@dataclass(frozen=True)
class Made(_Loop):
    """A sound made by a rule of `benchmarks/focus_sounds.py` (D347): no author, nothing to license."""

    key: str
    length: float
    rest: float = 0.0
    level: float = -20.0


CC0 = "CC0 1.0 Universal (public domain)"
FREESOUND = "https://cdn.freesound.org/previews"

# Each chosen among Freesound's recordings under CC0 for its kind, the most downloaded with the
# steadiest minute (`benchmarks/focus_sounds.py` measures each loop), and its licence read on its
# own page; the Bach is from the Internet Archive, where its pianist released it under CC0.
SOURCES: tuple[Source, ...] = (
    Source(
        "nature",
        "MidwestForestSummerMorningMay2018.WAV",
        "kvgarlic",
        "https://freesound.org/people/kvgarlic/sounds/427769/",
        f"{FREESOUND}/427/427769_1050391-hq.mp3",
        CC0,
        start=26,
        length=70,
        fade=5,
        behind=6,
    ),
    Source(
        "rain",
        "RAIN on glass window.wav",
        "nicoproson",
        "https://freesound.org/people/nicoproson/sounds/648529/",
        f"{FREESOUND}/648/648529_457982-hq.mp3",
        CC0,
        start=15,
        length=75,
        fade=5,
    ),
    Source(
        "sea",
        "ocean waves 04",
        "rucisko",
        "https://freesound.org/people/rucisko/sounds/583836/",
        f"{FREESOUND}/583/583836_2978883-hq.mp3",
        CC0,
        start=20,
        length=80,
        fade=6,
    ),
    Source(
        "cafe",
        "Coffeeshop in Vienna, Austria",
        "Alcappuccino",
        "https://freesound.org/people/Alcappuccino/sounds/320462/",
        f"{FREESOUND}/320/320462_4536481-hq.mp3",
        CC0,
        start=5.5,
        length=60,
        fade=5,
    ),
    # Made as a loop: 36 bars at 87 beats a minute are 99.31 seconds, the file's length.
    Source(
        "lofi",
        "Sad & Relaxing Lo-fi Melody Loop (87 BPM)",
        "Jadis0x",
        "https://freesound.org/people/Jadis0x/sounds/840001/",
        f"{FREESOUND}/840/840001_11915007-hq.mp3",
        CC0,
        start=0,
        length=99.31,
        fade=0,
    ),
    Source(
        "jazz",
        "Jazz Chords Gm approximately",
        "nicpressley",
        "https://freesound.org/people/nicpressley/sounds/770969/",
        f"{FREESOUND}/770/770969_16510175-hq.mp3",
        CC0,
        start=1.9,
        length=122.9,
        fade=0,
        rest=2,
    ),
    Source(
        "classical",
        "J. S. Bach, Prelude No. 1 in C major, BWV 846",
        "Kimiko Ishizaka",
        "https://archive.org/details/bach-well-tempered-clavier-book-1",
        "https://archive.org/download/bach-well-tempered-clavier-book-1/"
        "Kimiko%20Ishizaka%20-%20Bach-%20Well-Tempered%20Clavier%2C%20Book%201%20-%2001%20Prelude"
        "%20No.%201%20in%20C%20major%2C%20BWV%20846.mp3",
        CC0,
        start=1.3,
        length=155.5,
        fade=0,
        rest=2.5,
    ),
    Source(
        "fireplace",
        "Wood fire crackling, near flames",
        "felix.blume",
        "https://freesound.org/people/felix.blume/sounds/779877/",
        f"{FREESOUND}/779/779877_1661766-hq.mp3",
        CC0,
        start=40,
        length=70,
        fade=5,
        level=-23,
    ),
)
RECORDED = {s.key: s for s in SOURCES}
MADE: tuple[Made, ...] = (Made("pads", 128), Made("hush", 60))
LOOPS = {s.key: s.loop for s in (*SOURCES, *MADE)}  # of every file the page may play
