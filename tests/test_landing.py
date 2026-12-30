"""The front page (D188, D365): the exams asked on its first screen, then why a session is where it is, what
is proven and what is not; its numbers the model's, its pictures in each language, whole without a script."""

from __future__ import annotations

import importlib.util
import itertools
import json
import math
import re
import struct
import sys
from datetime import date, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import cards, i18n, memory, service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
CSS = (STATIC / "front.css").read_text(encoding="utf-8")  # D366: the front page's own sheet
LANGS = ("en", "fr", "it")
PICTURES = ("today-phone",)


def _web(tmp_path, **extra) -> TestClient:
    config = Config(store=tmp_path, background=False, sweep_every=None, remind_every=None, **extra)
    return TestClient(create_app(config))


def _soon() -> str:
    return (date.today() + timedelta(days=14)).isoformat()


def _jpeg_size(path: Path) -> tuple[int, int]:
    """A JPEG's width and height, read from its frame header (no imaging library)."""
    data = path.read_bytes()
    assert data[:2] == b"\xff\xd8", path
    at = 2
    while at < len(data):
        marker, length = data[at + 1], struct.unpack(">H", data[at + 2 : at + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return width, height
        at += 2 + length
    raise AssertionError(f"no frame header in {path}")


def _spacing():
    spec = importlib.util.spec_from_file_location("figures", ROOT / "benchmarks" / "figures.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["figures"] = module
    spec.loader.exec_module(module)
    return module.spacing_data(memory.FSRS_6)


def test_the_story_s_numbers_are_the_app_s_own():
    view = service.landing_view()
    # The three ways of preparing an exam: benchmarks/figures.py's method, with FSRS-6.
    reference = _spacing()
    for name in ("spaced", "crammed", "once"):
        curve = view["spacing"][name]
        assert curve["end"] == round(100 * reference[name]["end"]), name
        assert curve["exam"] == round(100 * reference[name]["exam"]), name
        assert curve["sessions"] == len(reference[name]["days"]), name
    spaced, crammed, once = (view["spacing"][n] for n in ("spaced", "crammed", "once"))
    assert spaced["end"] > crammed["end"] > once["end"]
    assert spaced["sessions"] < crammed["sessions"]  # fewer sessions, and more kept
    assert view["weeks_after"] == 12
    # The ends' labels never sit on one another.
    labels = sorted(c["label_y"] for c in view["curves"])
    assert all(b - a >= 14 for a, b in itertools.pairwise(labels))
    assert view["kept_months"] == 12 and service.RETENTION.days == 365


def test_the_session_explained_is_the_model_s_own():
    """D365: the session that says why it is there: a topic seen once, tested when its recall has fallen to
    about 72 %, and the days it then stays above the app's target."""
    told = service.landing_view()["session"]
    first = service.FSRS_6.initial_state(memory.Grade.GOOD)
    again = service.FSRS_6.review(first, told["after_days"], memory.Grade.GOOD)
    assert (
        told["before"]
        == 72
        == round(100 * service.FSRS_6.retrievability(told["after_days"], first.stability))
    )
    assert told["days"] == math.floor(service.FSRS_6.interval(again.stability, cards.RETENTION))
    assert told["target"] == round(100 * cards.RETENTION)
    assert ".fr-w72 { width: 72%; }" in CSS  # the bar drawn is that number


@pytest.mark.parametrize("lang", LANGS)
def test_the_front_page_asks_the_exams_first_and_says_what_it_rests_on(tmp_path, lang):
    page = unescape(_web(tmp_path).get(f"/?lang={lang}").text)
    view = service.landing_view()
    # The exams are the first screen's, before any of the story; the timetable is the last thing asked.
    exams, story, start = (page.index(f'id="{i}"') for i in ("exams", "story", "start"))
    assert (
        exams
        < page.index('name="s0_name"')
        < page.index("landing-phone")
        < story
        < start
        < page.index('id="signin"')
    )
    assert page.count('name="s0_name"') == 1 and page.count('class="card way way-tap"') == 1
    # The picture is the real app in the page's own language, its size given.
    for name in PICTURES:
        shown = rf'src="(/static/v/[^/]+/landing/{lang}/{name}\.jpg)" width="(\d+)" height="(\d+)"'
        found = re.search(shown, page)
        assert found, name
        assert _jpeg_size(STATIC / "landing" / lang / f"{name}.jpg") == (int(found[2]), int(found[3])), name
        # The same screen in dark, shown where the reader's device is dark.
        dark = f'srcset="{found[1][: -len(".jpg")]}-dark.jpg" media="(prefers-color-scheme: dark)"'
        assert dark in page, name
    # The numbers are the model's, the study's and the app's.
    for curve in view["curves"]:
        assert f"{curve['end']} %" in page
    told = view["session"]
    assert f"{told['before']}\u00a0%" in page and f"<b data-up>+{told['days']}</b>" in page
    with i18n.use(lang):
        testing = service.landing_view()["testing"]
    assert testing["studies"] == 222 and re.sub(r"\D", "", testing["students"]) == "48478"
    assert testing["students"] in page and "Yang et al., 2021" in page and "Dunlosky et al., 2013" in page
    # What nobody has measured is said as plainly as what is proven.
    assert page.count('class="fr-tag is-yes"') == 2 and page.count('class="fr-tag is-open"') == 1
    # One main heading, levels never skipped, no id twice, no style attribute (CSP).
    assert page.count("<h1") == 1 and " style=" not in page
    levels = [int(n) for n in re.findall(r"<h([1-6])\b", page)]
    assert all(b <= a + 1 for a, b in itertools.pairwise(levels)), levels
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    # It wears the app's own look, by day and by night (D364).
    assert (
        f'data-light="{service.FRONT_LOOK["light"]}"' in page
        and f'data-dark="{service.FRONT_LOOK["dark"]}"' in page
    )
    assert service.PALETTE_PRESETS["neurons"] == service.FRONT_LOOK


def test_the_exams_typed_on_the_front_page_make_the_plan(tmp_path):
    """The first screen's form is the first question's own (D357): its answer is the plan, with no account."""
    web = _web(tmp_path, accounts=True, show_mail=True)
    made = web.post("/start", data={"lang": "en", "exams": "1", "s0_name": "Algebra", "s0_exam": _soon()})
    assert made.status_code == 200 and "/start/plan" in str(made.url) and "Algebra" in made.text


@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_the_round_of_games_has_one_right_answer_each_and_needs_no_script(tmp_path, lang):
    """D366: four questions, two of them on drawings the app makes itself, an answer a radio button."""
    page = _web(tmp_path).get(f"/?lang={lang}").text
    rounds = re.findall(r'<fieldset class="fr-quiz" data-round>.*?</fieldset>', page, re.S)
    with i18n.use(lang):
        asked = service.landing_view()["rounds"]
    assert (
        len(rounds) == len(asked) == 4 and sum(bool(r["svg"] or r["options"][0]["svg"]) for r in asked) == 2
    )
    for shown, said in zip(rounds, asked, strict=True):
        assert shown.count('type="radio"') == len(said["options"]) >= 2
        assert shown.count("is-right") == 1 == sum(o["right"] for o in said["options"])
        assert " hidden" not in shown and "<script" not in shown and " style=" not in shown
        assert 'class="fr-because"' in shown and said["why"]
    assert ".fr-quiz:has(input:checked) .is-right + label" in CSS


def test_what_the_visitor_touches_is_the_app_s_own(tmp_path):
    """D366: the looks to try are the app's pairs, the places the focus page's seven with their sounds, the
    points of a session done and vouched for the community's, and what repairs a day its make-up session."""
    page = unescape(_web(tmp_path).get("/?lang=en").text)
    view = service.landing_view()
    for key, pair in service.PALETTE_PRESETS.items():
        assert f'data-look="{key}" data-light="{pair["light"]}" data-dark="{pair["dark"]}"' in page
    assert page.count("data-pick=") == 7 == len(view["places"]["places"]) and 'id="sounds"' in page
    assert (view["points"]["done"], view["points"]["proof"]) == (service.POINTS_DONE, service.POINTS_PROOF)
    # The league shown ends as it does once both are won: from one place below to one place up.
    mine = view["league"][-1]["points"] + service.POINTS_DONE
    others = sorted((r["points"] for r in view["league"]), reverse=True)
    assert mine - service.POINTS_DONE - service.POINTS_PROOF < others[-1] < mine < others[-2]
    assert view["repair"] == service.REPAIR_MINUTES and f"of {view['repair']} minutes repairs it" in page
    assert len(view["days"]) == 7 and sum(d["missed"] for d in view["days"]) == 1
    assert view["badge"]["metal"] == "silver"  # seven days: the streak's second tier (3, 7, 30, 100)
    for face in view["faces"]:
        assert all(value in service.AVATAR_PARTS[part] for part, value in face.items())


def test_the_look_tried_on_the_front_page_is_the_plan_s(tmp_path):
    """D366: the plan made there wears it; a name no pair has, or none, leaves the page's own (D378)."""
    for look, worn in (("sakura", service.PALETTE_PRESETS["sakura"]), ("nope", None), (None, None)):
        web = _web(tmp_path / str(look))
        data = {"lang": "en", "exams": "1", "s0_name": "Algebra", "s0_exam": _soon()}
        made = web.post("/start", data=data | ({"look": look} if look else {}))
        token = str(made.url).split("/p/")[1].split("/")[0]
        kept = service.palette_of(service.load_subscription(tmp_path / str(look), token))
        assert kept == (worn or service.FRONT_LOOK), look


def test_a_place_is_heard_on_the_front_page_and_no_sound_starts_by_itself(tmp_path):
    web = _web(tmp_path)
    assert "media-src blob:" in web.get("/").headers["content-security-policy"]
    assert "media-src" not in web.get("/start").headers["content-security-policy"]
    assert 'data-sound-toggle aria-pressed="false" hidden' in web.get("/").text  # shown by the script alone
    chime = (STATIC / "chime.js").read_text(encoding="utf-8")
    assert "let on = false;" in chime and chime.count("if (!on) return;") == 2  # each of its two voices
    front = (STATIC / "front.js").read_text(encoding="utf-8")
    assert front.count("chime.turn(") == 1  # by its own button and nothing else


def test_the_phone_s_screens_are_in_each_language_by_day_and_by_night():
    names = ("session", "focus", "game", "league", "week")
    for lang in sorted(i18n.LANGUAGES):
        folder = STATIC / "landing" / lang
        kept = {p.name for p in folder.glob("*.webp")}
        assert kept == {f"{n}.webp" for n in names} | {f"{n}-dark.webp" for n in names if n != "focus"}
        assert all((folder / name).stat().st_size < 45_000 for name in kept), lang


def test_the_demo_tells_the_story_with_its_own_buttons(tmp_path):
    page = _web(tmp_path, demo=lambda year: "").get("/?lang=en").text
    assert 'id="story"' in page
    # The demo's two buttons, at the top and again at the close.
    assert page.count('name="year" value="1"') == 2 and page.count('name="year" value="2"') == 2


def test_a_failed_start_puts_the_form_first(tmp_path):
    failed = _web(tmp_path).post("/start", data={"tz": "Europe/Paris"}).text
    assert 'id="story"' not in failed and 'class="hero' not in failed and 'id="start"' in failed


@pytest.mark.parametrize("lang", LANGS)
def test_each_language_has_every_picture_in_light_and_dark_and_stays_light(lang):
    folder = STATIC / "landing" / lang
    names = [*PICTURES, *(f"{name}-dark" for name in PICTURES)]
    assert sorted(p.stem for p in folder.glob("*.jpg")) == sorted([*names, "link"])
    # A whole phone, 390 × 844 at 1.5 (benchmarks/landing_shots.mjs).
    for name in names:
        width, height = _jpeg_size(folder / f"{name}.jpg")
        assert (width, height) == (585, 1266), name
    # A reader downloads one theme's pictures: under 150 kB.
    for dark in (False, True):
        theme = [folder / f"{name}{'-dark' if dark else ''}.jpg" for name in PICTURES]
        assert sum(p.stat().st_size for p in theme) < 150_000, dark


@pytest.mark.parametrize("lang", sorted(i18n.LANGUAGES))
def test_the_app_s_address_sent_in_a_chat_shows_what_it_is(tmp_path, lang):
    """AUDIT 308: the front page and the first question, the two addresses the app is passed around
    with, give a chat app the page's own heading, a sentence and a picture; a plan's page, sent by
    mistake, gives it nothing."""
    web = _web(tmp_path)
    for path in ("/", "/start"):
        page = web.get(f"{path}?lang={lang}").text
        told = dict(re.findall(r'<meta property="og:([a-z:_]+)" content="([^"]*)">', page))
        heading = re.sub(r"<[^>]+>", "", re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)[1]).strip()
        assert unescape(told["title"]) == unescape(heading), path
        assert 40 < len(unescape(told["description"])) < 160, path
        assert told["url"] == f"http://testserver{path}"  # in the reader's own language, not the sender's
        assert told["image"] == f"http://testserver/static/landing/{lang}/link.jpg"
        assert web.get(told["image"]).headers["content-type"] == "image/jpeg"
        assert 'name="twitter:card" content="summary_large_image"' in page
    picture = STATIC / "landing" / lang / "link.jpg"
    assert _jpeg_size(picture) == (1200, 630) and picture.stat().st_size < 300_000
    made = web.post("/start", data={"lang": lang, "exams": "1", "s0_name": "Algebra", "s0_exam": _soon()})
    assert "/p/" in str(made.url) and "og:" not in made.text


def test_the_page_is_whole_and_still_without_its_script_or_without_motion():
    """D366: what is played starts from the page as it stands and ends there. The sheet hides nothing but
    what the script itself adds or takes away, and every movement asks first whether there may be any."""
    plain = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    assert "@keyframes landing-draw { from { stroke-dashoffset: 1; } }" in plain
    tied = [x for x in CSS.splitlines() if "landing-line" in x and "animation" in x]
    assert len(tied) == 4 and all(':root:not([data-motion="reduce"])' in x for x in tied)
    # One thing goes on for ever, the bars of the sound while it is on, and it rests with the page (D93).
    assert plain.count("infinite") == 1 and ":root[data-rest] .fr-sound i" in plain
    hidden = {
        rule.strip()
        for rule, body in re.findall(r"([^{}]+)\{([^{}]*)\}", plain)
        if re.search(r"(?<![-\w])opacity: 0(?![.\d])", body)
    }
    ours = (
        ".fr-net",
        ".fr-shot",
        ".fr-chip",
        ".is-waiting",
        ".is-armed",
        ".fr-ring",
        ".fr-head",
        ".fr-gold",
        ".lw-",
    )
    assert hidden and all(any(o in rule for o in ours) for rule in hidden), hidden
    front = (STATIC / "front.js").read_text(encoding="utf-8")
    assert "still() || !node.animate ? null" in front  # `move`, which plays them
    home = (ROOT / "src/cps/web/templates/home.html").read_text(encoding="utf-8")
    assert "is-waiting" not in home and "is-armed" not in home


def test_what_moves_on_the_front_page_is_moved_by_the_device_not_painted_by_the_script():
    """AUDIT 312: a phone that saves power gives a script half its frames, or fewer. The neurons ask for none,
    and the signal down the axon follows no scroll: both are handed over whole."""
    neurons = (STATIC / "net.js").read_text(encoding="utf-8")
    assert "requestAnimationFrame" not in neurons and "clearRect" not in neurons
    front = (STATIC / "front.js").read_text(encoding="utf-8")
    axon = front[front.index("// -- the axon") : front.index("// -- what each band does")]
    assert "requestAnimationFrame" not in axon and '"scroll"' not in axon and "strokeDash" not in axon


def test_the_number_of_the_streak_stands_inside_its_fire(tmp_path):
    """D367: the number grows with the fire, over its pale tongue, the last drawn; no line crosses it."""
    page = _web(tmp_path).get("/?lang=en").text
    fire = re.search(r'<p class="fr-flame".*?</p>', page, re.S)[0]
    assert fire.count('class="fr-tongue"') == 3 and "stroke" not in fire
    assert re.search(r'fill="#fff3c9"[^>]*/></svg>\s*<b data-days>7</b></span></span></p>$', fire)


# --------------------------------------------------------------------------- #
# The front page's week (D191)
# --------------------------------------------------------------------------- #


def test_the_front_page_s_week_is_the_app_s_own_plan():
    """The week the front page draws is kept as data, since a server's package has no
    examples; made again here, by the app's own rules, it is the same. If the planner
    changed, `python benchmarks/landing_week.py` writes it again."""
    from cps.showcase import sample_path

    made = service.landing_week_compute(sample_path().read_bytes())
    kept = json.loads(service.LANDING_WEEK_FILE.read_text(encoding="utf-8"))
    assert made == kept
    week = service.landing_week()
    assert week["count"] == len(kept["sessions"]) and week["off"] == 2
    # Taking Tuesday off moves its sessions, and some after them; nothing before it moves.
    moved = [s for s in week["sessions"] if s["to"] != "stay"]
    assert moved and all(s["day"] >= week["off"] for s in moved)
    assert all(s["to"] is None or s["to"]["day"] > week["off"] for s in moved)
    assert week["moved"] + week["later"] == len(moved)
    # A block never sits on a class of the same day, before or after the change.
    busy = {(b["day"], r) for b in week["busy"] for r in range(b["row"], b["row"] + b["span"])}
    for s in week["sessions"]:
        for place in (s, s["to"]) if isinstance(s["to"], dict) else (s,):
            assert all(
                (place["day"], r) not in busy for r in range(place["row"], place["row"] + place["span"])
            )


def test_the_week_is_drawn_whole_and_its_day_off_needs_no_script(tmp_path):
    page = _web(tmp_path).get("/?lang=en").text
    week = service.landing_view()["week"]
    # Every session where the plan put it, those that move a second time.
    assert page.count('class="lw-sess from') == week["count"]
    assert page.count('class="lw-sess to') == week["moved"]
    assert '<input type="checkbox" id="lw-off" class="lw-toggle visually-hidden">' in page


# D193: the front page's language and its light or dark.


def _misses(monkeypatch):
    """The sentences looked up in Spanish and not found: what a reader would see in English."""
    from cps import i18n

    missed: set[str] = set()
    real = i18n.catalogue

    class Recording(dict):
        def get(self, key, default=None):
            if key not in self:
                missed.add(key)
            return super().get(key, default)

    monkeypatch.setattr(i18n, "catalogue", lambda lang: Recording(real(lang)) if lang == "es" else real(lang))
    return missed


@pytest.mark.parametrize(
    "extra",
    [{}, {"demo": lambda year: "x"}, {"accounts": True, "show_mail": True}],
    ids=["plain", "demo", "accounts"],
)
def test_the_front_page_and_the_account_s_pages_speak_spanish_whole(tmp_path, monkeypatch, extra):
    missed = _misses(monkeypatch)
    web = _web(tmp_path, **extra)
    spanish = {"accept-language": "es-ES,es;q=0.9,en;q=0.5"}
    for path in (
        "/",
        "/?theme=dark",
        "/account/forgot",
        "/account/signin",
        "/account/reset/x",
        "/account/confirm/x",
    ):
        page = web.get(path, headers=spanish).text
        assert '<html lang="es"' in page, path
    if extra.get("accounts"):
        origin = {**spanish, "origin": "http://testserver"}
        web.post("/account/signup", data={"email": "nope", "password": "x"}, headers=origin)
        web.post("/account/signin", data={"email": "a@b.example", "password": "x"}, headers=origin)
        web.post("/account/forgot", data={"email": "a@b.example"}, headers=origin)
    assert not missed, "in English on a Spanish front page:\n" + "\n".join(sorted(missed))


def test_spanish_is_everywhere_a_plan_too(tmp_path):
    """D201 (D193 had kept Spanish at the door): a plan, its pages and the explaining
    pages speak Spanish as French and Italian do."""
    from cps import i18n

    assert i18n.pick("es-ES,es;q=0.9,fr;q=0.8") == "es"
    assert i18n.pick("es-ES,es;q=0.9,fr;q=0.8", front=True) == "es"
    with i18n.use("es"):
        assert service.LANGUAGES["es"] == "Español" and service.FRONT_LANGUAGES == service.LANGUAGES
        # A plan begun while the front page was in Spanish is planned in Spanish.
        sub = service.start_subscription(tz="Europe/Madrid", draw=True, now=service.LANDING_WEEK_START)
        assert sub.options["lang"] == "es"
        assert service.set_language(sub, "fr").options["lang"] == "fr"
        assert i18n.format_date(date(2026, 10, 19)) == "lunes 19 de octubre"
        assert i18n.format_date(date(2026, 10, 19), "short") == "lun 19 oct"
        assert i18n.number(1.5) == "1,5"
        assert service.MOODLE_EXPORT_WORDS["es"]["button"] == "Obtener URL del calendario"
    web = _web(tmp_path)
    assert '<html lang="es"' in web.get("/garden", headers={"accept-language": "es"}).text
    assert '<html lang="es"' in web.get("/?lang=es").text
    assert "front-note" not in web.get("/?lang=es").text  # no word that the app is in English


def test_the_front_page_switches_language_and_mode_without_a_script(tmp_path):
    web = _web(tmp_path, demo=lambda year: "x")
    page = web.get("/?lang=it").text
    menu = page[page.index('<details class="lang-menu">') : page.index("</details>")]
    for code in ("en", "fr", "it", "es"):
        assert f'href="?lang={code}"' in menu
    assert 'href="?lang=it" hreflang="it" lang="it" aria-current="true"' in menu
    # AUDIT 133: on a wide screen they say their names, so they read as controls.
    assert '<span class="fs-name" aria-hidden="true">Italiano</span>' in menu
    assert '<span class="fs-name" aria-hidden="true">Scuro</span>' in page
    # The device decides until the switch is used: both ways offered, CSS shows the other one.
    assert "data-theme" not in page[: page.index("<head>")]
    assert 'href="?lang=it&amp;theme=dark" data-mode="dark"' in page
    assert 'media="(prefers-color-scheme: dark)" data-dark' in page
    # Chosen dark: the page, its pictures and every link and form carry it.
    dark = web.get("/?lang=it&theme=dark").text
    assert '<html lang="it" data-theme="dark"' in dark
    assert (
        dark.count('media="all" data-dark') == len(PICTURES)
        and 'prefers-color-scheme: dark)" data-dark' not in dark
    )
    assert 'href="?lang=fr&amp;theme=dark"' in dark and 'href="?lang=es&amp;theme=dark"' in dark
    assert '<form method="post" action="/demo?lang=it"' in dark
    assert '<input type="hidden" name="theme" value="dark" data-front-mode>' in dark
    light = web.get("/?theme=light").text
    assert 'data-theme="light"' in light and light.count('media="not all" data-dark') == len(PICTURES)
    assert "data-theme" not in web.get("/?theme=purple").text[:400]
    # D193's note that the app spoke only English, French and Italian is gone with D201.
    note = "front-note"
    assert note not in web.get("/?lang=es").text and note not in page


def test_the_demo_student_keeps_the_mode_chosen_on_the_front_page(tmp_path):
    made: list[str] = []

    def demo(year):
        sub = service.start_subscription(tz="Europe/Paris", draw=True, now=service.LANDING_WEEK_START)
        service.save_subscription(tmp_path, sub)
        made.append(sub.token)
        return sub.token

    web = _web(tmp_path, demo=demo)
    answer = web.post(
        "/demo?lang=fr",
        data={"year": "1", "theme": "dark"},
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert answer.status_code == 303
    assert service.theme_of(service.load_subscription(tmp_path, made[0])) == "dark"


def test_one_menu_leads_everywhere_from_the_public_pages_and_through_a_first_run(tmp_path):
    """D378: a <details>, so it opens without a script. On the front page its parts are where the menu says;
    on the others they are the front page's; in a first run it has the run's steps, each a tap away, the one
    on the screen marked, and the way out; once the run is over there is none."""
    web = _web(tmp_path)

    def menu(path: str) -> str:
        page = web.get(path).text
        return page[page.index('<details class="lang-menu site-menu"') :].split("</details>")[0]

    front = web.get("/?lang=en").text
    parts = re.findall(r'href="#(part-\w+)"', menu("/?lang=en"))
    assert len(parts) == 7 and all(front.count(f'id="{part}"') == 1 for part in parts)
    for path in ("/start", "/science", "/how", "/guide", "/privacy", "/new"):
        there = menu(f"{path}?lang=it")
        assert 'href="/?lang=it#part-week"' in there and 'href="/start?lang=it"' in there, path
    for address in set(re.findall(r'href="(/[^"#]*)"', menu("/science?lang=en"))):
        assert web.get(address).status_code == 200, address

    data = {"lang": "en", "exams": "1", "s0_name": "Algebra", "s0_exam": _soon()}
    token = str(web.post("/start", data=data).url).split("/p/")[1].split("/")[0]
    there = menu(f"/p/{token}/start/plan")
    assert f'<a href="/p/{token}/start/plan" aria-current="page"><b>2</b>Your plan</a>' in there
    assert "Your week" not in there and "Your class" not in there  # typed exams, and no class's link
    for address in re.findall(r'href="([^"]*)"', there):
        assert web.get(address).status_code == 200, address
    service.update_subscription(tmp_path, token, service.finish_first_run)
    assert "site-menu" not in web.get(f"/p/{token}").text
