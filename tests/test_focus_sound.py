"""
Sounds to focus, and the focus page that fits full screen (DECISIONS.md D207, D210, D319).

What must hold: the eight sounds the owner listed and lo-fi are offered; since D210 each but
binaural a recording in the public domain from the app's own files, binaural made by the page's
own script, and nothing from an address outside the app; the one tapped and its volume are
saved on the plan as they change and offered again in one tap; a name this version does not
make, or a volume outside 0 to 100, is refused. The focus page starts at the top when it is
taller than the screen (AUDIT 137), and the clock's size follows the dial's.

D319 (AUDIT 237): on an iPhone a sound is a file of twenty minutes the page puts together from the
recording's frames, played by an <audio> element, which the ring switch and a dark screen leave
alone. What must hold: the frames of each recording can follow themselves without a seam, to the
byte, and only a running session's page may play media at all.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import focussounds, service
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
STATIC = Path(__file__).resolve().parent.parent / "src" / "cps" / "web" / "static"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)


def _plan(root: Path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    sub = service.finish_first_run(sub)
    service.save_subscription(root, sub)
    return sub


def test_the_eight_sounds_are_offered_and_the_choice_is_kept(tmp_path):
    sub = _plan(tmp_path)
    first = service.focus_sound(sub)
    assert first["key"] == "" and first["volume"] == service.FOCUS_VOLUME
    keys = [s["key"] for s in first["sounds"]]
    assert keys == ["nature", "rain", "binaural", "sea", "cafe", "lofi", "jazz", "classical", "fireplace"]
    chosen = service.set_focus_sound(sub, "rain", "35")
    assert service.focus_sound(chosen) | {"sounds": None} == {
        "key": "rain",
        "name": "Rain",
        "volume": 35,
        "pad": focussounds.PAD,  # D210: the file's margin around each recording's loop
        "sounds": None,
    }
    # The volume alone keeps the sound; out of range is held to 0..100.
    assert service.focus_sound(service.set_focus_sound(chosen, "rain", 140))["volume"] == 100
    with pytest.raises(service.InvalidInput):
        service.set_focus_sound(sub, "techno")
    with pytest.raises(service.InvalidInput):
        service.set_focus_sound(sub, "rain", "loud")
    # A sound saved under a name this version does not make is none.
    odd = service.replace(sub, options={**sub.options, "focus_sound": {"key": "whale", "volume": "x"}})
    assert (
        service.focus_sound(odd)["key"] == "" and service.focus_sound(odd)["volume"] == service.FOCUS_VOLUME
    )


def test_each_sound_is_a_recording_in_the_public_domain_or_made_by_the_script():
    """D210: every sound but binaural is a recording under CC0, its file among the app's own
    and in the notice; the browser's own version of each stays for a device offline, lo-fi
    playing the jazz's; nothing is fetched from anywhere but the app."""
    script = (STATIC / "sound.js").read_text(encoding="utf-8")
    made = set(re.findall(r"^    (\w+)\(out\) \{", script, re.M))
    keys = {key for key, _name, _icon in service.FOCUS_SOUNDS}
    recorded = set(focussounds.RECORDED)
    assert recorded == keys - {"binaural"}
    assert made | {"lofi"} == keys and 'STAND_IN = { lofi: "jazz" }' in script
    assert "http" not in script.replace("https://", "") and "new Audio(" not in script
    assert "createDynamicsCompressor" in script  # no sound at full volume clips
    notice = (STATIC / "sounds" / "NOTICE.md").read_text(encoding="utf-8")
    for source in focussounds.SOURCES:
        file = STATIC / "sounds" / f"{source.key}.mp3"
        assert file.exists() and file.stat().st_size < 1_600_000, source.key  # fetched only when played
        assert file.read_bytes()[:2] in (b"\xff\xfb", b"\xff\xf3") or file.read_bytes()[:3] == b"ID3"
        assert source.licence == focussounds.CC0 and f"## {source.key}.mp3" in notice
        assert source.page in notice and source.author in notice
        assert source.loop >= 45  # a minute or so: its seam is not heard every few seconds


def _frames(data: bytes) -> list[bytes]:
    """An MP3's frames, the header one first (MPEG-1 layer III at 44.1 kHz, as the app's are)."""
    kbps = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
    out, i = [], 0
    while i + 4 <= len(data):
        assert data[i] == 0xFF and data[i + 1] & 0xFE == 0xFA and not data[i + 2] >> 2 & 3, i
        size = 144_000 * kbps[data[i + 2] >> 4] // focussounds.RATE + (data[i + 2] >> 1 & 1)
        out.append(data[i : i + size])
        i += size
    return out


def test_a_recording_s_turns_follow_each_other_without_a_seam():
    """D319: the page repeats a loop's frames for an iPhone, so the frame after a turn has to be the
    one that starts it, and no frame may lean on the bits of the one before (the bit reservoir)."""
    script = (STATIC / "sound.js").read_text(encoding="utf-8")
    first = int(re.search(r"const FIRST = (\d+);", script).group(1))
    assert f"const FRAME = {focussounds.FRAME};" in script and f"const RATE = {focussounds.RATE};" in script
    for source in focussounds.SOURCES:
        frames = _frames((STATIC / "sounds" / f"{source.key}.mp3").read_bytes())
        assert frames[0][36:40] == b"Xing", source.key  # the header the page writes the new length in
        assert not any(f[4] << 1 | f[5] >> 7 for f in frames), source.key
        turn = source.frames
        assert abs(source.loop * focussounds.RATE - turn * focussounds.FRAME) < 0.5, source.key
        assert abs(source.loop - source.length - source.rest) < 0.02, source.key
        for k in range(first - 1, first + 3):
            assert frames[k] == frames[k + turn], (source.key, k)


def test_an_iphone_plays_a_sound_with_the_ring_off_and_the_screen_dark(tmp_path):
    """AUDIT 237. What a test here can hold: the way it is played, and that the page may. Heard on
    an iPhone, it is not verified (docs/LIMITS.md)."""
    script = (STATIC / "sound.js").read_text(encoding="utf-8")
    phone = script[script.index("the phone's own player (D319)") :]
    assert 'document.createElement("audio")' in phone and "deck.loop = true" in phone
    assert "navigator.maxTouchPoints > 1" in phone and "mediaSession" in phone
    assert 'navigator.audioSession.type = "playback"' in phone  # for what is still made live there
    # Nothing new starts while the screen is dark: the one element, no timer that must run on time.
    assert "setInterval" not in phone and "timeupdate" not in phone
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        idle = web.get(f"/p/{sub.token}/focus").headers["content-security-policy"]
        assert "media-src" not in idle and "default-src 'none'" in idle
        service.save_subscription(tmp_path, service.start_focus(sub, "Algebra 3", now=NOW))
        running = web.get(f"/p/{sub.token}/focus")
        policy = running.headers["content-security-policy"]
        assert policy == f"{idle}; media-src blob:"  # its own memory, no address
        assert 'data-from="Repetita · Focus"' in unescape(running.text)  # what the lock screen says
        assert "media-src" not in web.get(f"/p/{sub.token}").headers["content-security-policy"]


def test_the_page_offers_the_sounds_and_saves_the_choice(tmp_path):
    sub = _plan(tmp_path)
    service.save_subscription(tmp_path, service.start_focus(sub, "Algebra 3", goal=60, now=NOW))
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert 'id="focus-sound"' in page and "/static/" in page and "sound.js" in page
        box = page[
            page.index('id="focus-sound"') - 30 : page.index("</details>", page.index('id="focus-sound"'))
        ]
        assert " hidden>" in box  # shown by its script only: without it there is no sound
        assert box.count("data-sound-key=") == 9 and 'id="sound-toggle" aria-pressed="false" hidden' in box
        # D210: each recording from the app's own files, with its loop; binaural made by the script.
        assert box.count('data-src="/static/v/') == 8 and "/sounds/cafe.mp3" in box
        assert re.search(r'data-sound-key="binaural"[^>]*aria-pressed', box) and 'data-pad="0.25"' in page
        assert "Where the recordings come from" in box and "freesound.org" in box
        assert web.post(f"/p/{sub.token}/focus/sound", data={"key": "sea", "volume": "60"}).status_code == 204
        page = unescape(web.get(f"/p/{sub.token}/focus").text)
        assert (
            'data-sound="sea"' in page and '<span id="sound-name">Sea</span>' in page and 'value="60"' in page
        )
        assert web.post(f"/p/{sub.token}/focus/sound", data={"key": "techno"}).status_code == 400


def test_the_focus_page_fits_full_screen_and_the_clock_follows_the_dial():
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    focus = css[css.index("\n.focus {") : css.index("}", css.index("\n.focus {"))]
    assert "justify-content: safe center" in focus  # AUDIT 137: never spilling above the top
    full = css[css.index(".focus:fullscreen {") : css.index("}", css.index(".focus:fullscreen {"))]
    assert "overflow-y: auto" in full
    assert (
        "container-type: inline-size"
        in css[css.index(".focus-dial {") : css.index("}", css.index(".focus-dial {"))]
    )
    assert re.search(r"\.focus-dial \.focus-timer \{[^}]*font-size: 19cqi", css)
    assert ".focus-timer.is-hours { font-size: 13cqi; }" in css


def test_spark_celebrates_a_finished_session_with_a_tune_and_a_buzz(tmp_path):
    """D296: the running session's page holds Spark's moment, which the tap on Finish shows with the
    app's own tune and a buzz before the form goes on; without the script, Finish just goes."""
    sub = _plan(tmp_path)
    service.save_subscription(tmp_path, service.start_focus(sub, "Algebra 3", now=NOW))
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/focus").text)
    assert "data-finish" in page and 'id="spark-finish"' in page and "Session done!" in page
    assert "{time} of focus" in page and page.count("<i></i>") >= 12
    script = (STATIC / "focus.js").read_text(encoding="utf-8")
    tune = (STATIC / "jingle.js").read_text(encoding="utf-8")
    assert 'import { buzz, jingle } from "./jingle.js";' in script and "finishForm.submit()" in script
    assert (
        "createOscillator" in tune and "navigator.vibrate" in tune and "fetch(" not in tune
    )  # made, not fetched
