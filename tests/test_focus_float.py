"""
A session kept in sight over the other apps (DECISIONS.md D358; the owner, 2026-12-26: "can we allow
repetita to be a pip when on focus in order to swap onto apps like chatgpt for studying and pdf readers?").

What must hold, as far as it can be read without a browser (benchmarks/float_window.mjs opens one, presses
each of its keys and counts the heartbeats). The page carries the small window's card, written by the server
in the student's language; every word the card asks for is one the page's script says, and every key in it
presses one of the page's own, so that nothing of a session is decided in two places. The key is hidden until
the script finds that the browser can. A page nobody sees goes by the small window's timers, and only then is
its student here.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)


def _plan(tmp_path, lang="en") -> str:
    made = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples/sample-semester.ics").read_bytes(),
        tasks=[],
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
        lang=lang,
    )
    service.save_subscription(tmp_path, service.finish_first_run(made))
    return made.token


@pytest.fixture
def plan(tmp_path):
    return _plan(tmp_path)


@pytest.fixture
def web(tmp_path):
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as client:
        yield client


def _script(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _card(page: str) -> str:
    begins = page.index('<template id="float-card"')  # Spark's own templates come before it (D416)
    return page[begins : page.index("</template>", begins)]


@pytest.mark.parametrize(
    "lang, key, finish",
    [
        ("en", "Keep in sight", "Finish"),
        ("fr", "Toujours visible", "Terminer"),
        ("it", "Sempre in vista", "Fine"),
        ("es", "Siempre a la vista", "Terminar"),
    ],
)
def test_a_running_session_carries_the_card_of_its_small_window(web, tmp_path, lang, key, finish):
    plan = _plan(tmp_path, lang)
    before = web.get(f"/p/{plan}/focus").text
    assert 'id="float-card"' not in before and 'id="live-float"' not in before  # nothing to keep in sight yet
    web.post(f"/p/{plan}/focus/start", data={"course": "Algebra 3", "goal": "25"})
    page = unescape(web.get(f"/p/{plan}/focus").text)
    button = page[page.index('id="live-float"') :]
    button = button[: button.index("</button>")]
    assert button.split(">", 1)[0].endswith(" hidden") and f"<span>{key}</span>" in button
    card = _card(page)
    assert "Algebra 3" in card and f">{finish}</button>" in card
    assert "<form" not in card and "<script" not in card and "style=" not in card  # it only shows and presses


def test_each_word_and_key_of_the_card_is_the_page_s_own(web, plan):
    web.post(f"/p/{plan}/focus/start", data={"course": "Algebra 3", "goal": "25"})
    page = web.get(f"/p/{plan}/focus").text
    card, script = _card(page), _script("focus.js")
    asked = script[script.index("small.say(") : script.index("// D358: what the phone's own player")]
    words = set(re.findall(r'data-says="(\w+)"', card))
    assert words == {"clock", "next", "step"} == set(re.findall(r"^      (\w+): ", asked, re.M))
    acts = script[script.index("  acts: {") : script.index("  moved(view)")]
    keys = set(re.findall(r'data-act="(\w+)"', card))
    assert keys == {"sound", "pause", "resume", "more", "step", "finish"}
    assert keys == set(re.findall(r"^    (\w+)(?:: |\(\) \{)", acts, re.M))
    # What each presses is on the page: the forms by where they go, the step's by its place.
    for form in ("/focus/pause", "/focus/resume", "/focus/more", "/focus/finish"):
        assert f'action="/p/{plan}{form}"' in page, form
    assert 'id="focus-more"' in page and 'id="live-sound"' in page and 'id="live-step"' in page
    # And no key of it asks the server for anything by itself.
    assert "fetch(" not in _script("float.js") and "/focus/" not in _script("float.js")


def test_a_page_nobody_sees_goes_by_the_small_window_s_timers(web):
    script = _script("focus.js")
    assert "const away = () => document.hidden && clockwork === window;" in script
    for timer in (
        "clockwork.setTimeout(tick",
        "clockwork.setInterval(beat",
        "clockwork.clearInterval(beatTimer)",
    ):
        assert timer in script, timer
    assert not re.search(r"(?<!clockwork\.)\bsetInterval\(beat", script)
    # Where it is a video, a worker's: the policy lets the page start one, from its own files alone.
    assert 'new Worker(new URL("./ticker.js", import.meta.url))' in _script("float.js")
    home = web.get("/")
    assert "worker-src 'self'" in home.headers["content-security-policy"]
    served = re.search(r"/static/v/\w+/", home.text)
    assert served and "postMessage(id)" in web.get(f"{served[0]}ticker.js").text


def test_on_an_iphone_only_the_owner_tries_the_video_first(web, plan):
    """It was never seen on a real one: until the owner has, nobody else is offered it there."""
    web.post(f"/p/{plan}/focus/start", data={"course": "Algebra 3", "goal": "25"})
    button = re.search(r'<button[^>]*id="live-float"[^>]*>', web.get(f"/p/{plan}/focus").text)
    assert button and "data-try" not in button[0]
    assert '(!PHONE || "try" in key.dataset)' in _script("float.js")
    template = (ROOT / "src/cps/web/templates/_live.html").read_text(encoding="utf-8")
    assert '{% if dashboard == "yes" %} data-try{% endif %}' in template  # D317: the owner's account alone
    # And everyone's phone has the time left in its music controls, said where a sound is chosen.
    page = unescape(web.get(f"/p/{plan}/focus").text)
    assert '<p class="hint" id="sound-air" hidden>With a sound on, the time left is in your phone' in page
    assert "setPositionState" in _script("sound.js")
