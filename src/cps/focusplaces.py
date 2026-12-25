"""
The places a focus session is studied in (DECISIONS.md D320).

Seven scenes that move, each with its own sound: the page draws them (`web/static/places.js`),
and this table says what each is, what it sounds like and what happens in it. At every third
of the length chosen something happens there: a sail goes by, a whale comes up, the sea lights
up. So what a student earns by staying is something they see, and it takes no longer to earn in
a session of 25 minutes than in one of three hours: what counts is finishing what one set out to
do. What was seen stays on the session's postcard, in the diary and in the album.

Called scenes in the code: a "place" elsewhere in it is one on the study map (D133).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

MOMENTS = 3  # in a session, one at each third of its length
OPEN = 60  # minutes: the length the thirds are taken of when none was chosen


@dataclass(frozen=True)
class Scene:
    key: str  # the scene's name in `web/static/places.js`, and of its pictures
    name: str
    sound: str  # its own, a key of `service.FOCUS_SOUNDS`
    where: str  # the postcard's words, after "45 minutes of Algebra 3,"
    moments: tuple[str, str, str]  # what happens at each third, said after "In 12 min"
    top: str  # the colour at the page's very top as a session starts there, for the phone's own bar


SCENES: tuple[Scene, ...] = (
    Scene(
        "sea",
        "Sea",
        "sea",
        "by the sea",
        ("a sail goes by", "a whale comes up", "the sea lights up"),
        "#281e3e",
    ),
    Scene(
        "rain",
        "Rain",
        "rain",
        "while it rained",
        ("the rain eases", "the moon comes out", "a star falls"),
        "#101826",
    ),
    Scene(
        "fire",
        "Fireplace",
        "fireplace",
        "by the fire",
        ("the fire catches", "the cat arrives", "it snows outside"),
        "#130f17",
    ),
    Scene(
        "forest",
        "Forest",
        "nature",
        "in the forest",
        ("birds fly by", "a deer looks out", "the fireflies come out"),
        "#293c36",
    ),
    Scene(
        "stars",
        "Stars",
        "pads",
        "under the stars",
        ("the Milky Way lights up", "stars fall", "the constellation is complete"),
        "#060817",
    ),
    Scene(
        "cafe",
        "Café",
        "cafe",
        "at the café",
        ("the lamps come on", "a snack arrives", "the evening lights come on"),
        "#221817",
    ),
    Scene(
        "library",
        "Library",
        "hush",
        "at the library",
        ("someone arrives", "a row of lamps lights up", "the room is full"),
        "#181215",
    ),
)
BY_KEY = {s.key: s for s in SCENES}

# What a student may study with, "" none, the softest first (D347). A scene whose own sound is music (the
# stars') gives way to it; every other is heard under it.
MUSIC = ("", "pads", "hush", "lofi", "jazz", "classical", "binaural")

# D207's one list of sounds, before the places: each choice kept then, as a place or as music.
WAS_SOUND = {"rain": "rain", "sea": "sea", "nature": "forest", "cafe": "cafe", "fireplace": "fire"}


def sentences() -> set[str]:
    """Every word of the table, translated where it is shown."""
    return {words for s in SCENES for words in (s.name, s.where, *s.moments)}


def moments_at(goal: int) -> tuple[int, ...]:
    """The seconds of focus at which a session of `goal` minutes (0: no length) sees its moments."""
    length = (goal or OPEN) * 60
    return tuple(round(length * k / MOMENTS) for k in range(1, MOMENTS + 1))


def moments_seen(goal: int, seconds: float) -> int:
    """How many of them `seconds` of focus reach."""
    return sum(seconds >= at for at in moments_at(goal))


def picture(key: str, seen: int) -> str:
    """The postcard's picture with `seen` moments in it, among the app's own files."""
    return f"places/{key}-{max(0, min(MOMENTS, seen))}.webp"


def of(data: Mapping) -> tuple[Scene, int] | None:
    """The scene a session's post was studied in and the moments it saw, or None."""
    scene = BY_KEY.get(str(data.get("scene") or ""))
    if scene is None:
        return None
    try:
        seen = int(data.get("moments") or 0)
    except (TypeError, ValueError):
        seen = 0
    return scene, max(0, min(MOMENTS, seen))
