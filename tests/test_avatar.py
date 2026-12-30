"""The student's own avatar (D115): made from parts on its page, kept as their names,
and the student who asks in How it works (D116)."""

import itertools
import math
import random
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service, usage
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
EXAMPLES = ROOT / "examples"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)


def plan(options: dict) -> service.Subscription:
    return service.Subscription(
        token="t",
        created="2026-09-29",
        source_url=None,
        ics_text=None,
        busy_rows=(),
        subjects=(),
        options=options,
    )


MINE = {"skin": "s5", "hair": "curly", "colour": "auburn", "face": "beard", "glasses": "round", "top": "c3"}
# D137's parts, each away from where the maker starts.
MINE |= {"eyes": "happy", "brows": "thick", "mouth": "grin", "head": "cap", "detail": "freckles"}
MINE |= {"outfit": "hoodie", "bg": "b3"}


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    config = Config(
        store=tmp_path_factory.mktemp("avatar"), clock=lambda: NOW, background=False, sweep_every=None
    )
    with TestClient(create_app(config)) as client:
        yield client


@pytest.fixture(scope="module")
def token(web) -> str:
    files = {"file": ("timetable.ics", (EXAMPLES / "sample-semester.ics").read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    return start.headers["location"].split("/")[2]


def test_an_avatar_is_its_parts_names_and_nothing_else():
    empty = plan({})
    assert service.avatar_of(empty) is None and service.avatar_of(None) is None
    made = service.set_avatar(empty, MINE)
    # D143: and a flag, none until one is chosen; D351: no friend and no place until chosen.
    whole = {**MINE, "pal": "none", "scene": "none", "flag": ""}
    assert service.avatar_of(made) == whole and made.options["avatar"] == whole
    # A part left out starts where the maker starts; a name it does not draw is refused.
    assert (
        service.avatar_of(service.set_avatar(empty, {"hair": "bun"}))["skin"] == service.AVATAR_START["skin"]
    )
    with pytest.raises(service.InvalidInput):
        service.set_avatar(empty, {**MINE, "hair": "mohawk"})
    with pytest.raises(service.InvalidInput):
        service.set_avatar(empty, {**MINE, "skin": '"><script>'})
    # Saved by an earlier version under a name no longer drawn: back to the start.
    old = plan({"avatar": {**MINE, "glasses": "monocle"}})
    assert service.avatar_of(old)["glasses"] == "none" and service.avatar_of(old)["hair"] == "curly"


def test_the_student_makes_it_and_then_it_is_them_in_how_it_works(web, token):
    you = web.get(f"/p/{token}/you").text
    assert "Make your avatar" in you and f'href="/p/{token}/avatar"' in you and "av-ghost" in you
    maker = web.get(f"/p/{token}/avatar").text
    gifts = [part for part, _name, _words in service.GIFTS]  # D350: not among the choices until opened
    for part, names in service.AVATAR_PARTS.items():
        assert len(re.findall(rf'type="radio" name="{part}"', maker)) == len(names) - gifts.count(part)
        assert (
            f'id="av-{part}-{service.AVATAR_START[part]}" value="{service.AVATAR_START[part]}" checked'
            in maker
        )
    # The preview draws every part, for the radios to choose from without a script.
    for style in service.AVATAR_PARTS["hair"]:
        assert f"hs-{style}" in maker
    assert web.get(f"/p/{token}/garden").text.count("av-ghost") >= 1  # not made yet
    saved = web.post(f"/p/{token}/avatar", data=MINE, follow_redirects=False)
    assert saved.status_code == 303 and saved.headers["location"] == f"/p/{token}/avatar?saved=1"
    assert "now the student in How it works" in web.get(f"/p/{token}/avatar?saved=1").text
    assert "Your avatar" in web.get(f"/p/{token}/you").text
    page = web.get(f"/p/{token}/garden").text
    chats = page.count('class="chat scroll-fig"')
    drawn = page.count('class="av-face av skin-s5 col-auburn top-c3 bg-b3"')
    assert chats == 1 and drawn == chats and "av-ghost" not in page
    assert "hs-curly" in page and "fh-beard" in page and "gl-round" in page
    for drawn_part in ("ey-happy", "mo-grin", "hd-cap", "dt-freckles", "ot-hoodie", "is-thick"):
        assert drawn_part in page, drawn_part
    assert "ey-wide" not in page and "ot-tee" not in page and "hd-beanie" not in page
    assert 'class="avo hs-long av-hair"' not in page
    # The technical pages are for the curious again (D116): no chat, no avatar.
    for path in ("how", "science"):
        assert "chat scroll-fig" not in web.get(f"/p/{token}/{path}").text
    refused = web.post(f"/p/{token}/avatar", data={**MINE, "top": "gold"}, follow_redirects=False)
    assert refused.status_code == 400
    assert 'class="av-face av skin-s5 col-auburn top-c3 bg-b3"' in web.get(f"/p/{token}/garden").text  # kept
    assert web.get("/p/not-a-plan/avatar").status_code == 404


def test_the_preview_follows_the_radios_with_the_avatars_own_colours():
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    word = {"skin": "skin", "col": "colour", "top": "top", "bg": "bg"}
    own = dict(
        ((k, v), d) for k, v, d in re.findall(r"^\.av\.(skin|col|top|bg)-([a-z0-9]+) (\{[^}]*\})$", css, re.M)
    )
    shown = dict(
        ((k, v), d)
        for k, v, d in re.findall(
            r"^\.av-maker:has\(#av-(skin|colour|top|bg)-([a-z0-9]+):checked\) \.av-preview (\{[^}]*\})$",
            css,
            re.M,
        )
    )
    for short, part in word.items():
        for name in service.AVATAR_PARTS[part]:
            assert own[(short, name)] == shown[(part, name)]  # the same colours both ways
    # Every style, beard, moustache and pair of glasses shows when its radio is checked,
    # and every eye, brow, mouth, hat, detail and garment of D137.
    shapes = (("hair", "hs"), ("face", "fh"), ("glasses", "gl"), ("eyes", "ey"), ("brows", "br"))
    shapes += (("mouth", "mo"), ("head", "hd"), ("detail", "dt"), ("outfit", "ot"))
    shapes += (("pal", "pl"), ("scene", "sc"))  # D351
    for part, prefix in shapes:
        for name in service.AVATAR_PARTS[part]:
            if name != "none":
                assert f".av-maker:has(#av-{part}-{name}:checked) .{prefix}-{name}" in css
    # A browser without :has keeps the avatar's colours and shows it as saved.
    assert not re.search(r"^\.av\.[^{]*,[^{]*:has", css, re.M)
    assert "@supports not selector(:has(*))" in css


def test_making_it_counts_as_you():
    assert usage.part_of("GET", "/avatar") == "you" and usage.part_of("POST", "/avatar") == "you"


def test_a_flag_is_where_you_are_from_on_your_avatar_and_your_initial(web, token, tmp_path):
    """D143: a flag chosen on the avatar page (none until then; the university's and the
    time zone's countries offered first, then every country) is a round badge on the
    avatar, and on the student's initial in Community once they have a handle."""
    empty = plan({})
    assert service.avatar_of(service.set_avatar(empty, {**MINE, "flag": "it"}))["flag"] == "it"
    picked = service.set_avatar(empty, {**MINE, "flag": "it", "flag_other": "jp"})
    assert service.avatar_of(picked)["flag"] == "jp"  # the list, picked later, wins
    assert service.avatar_of(service.set_avatar(empty, {**MINE, "flag": "none"}))["flag"] == ""
    for bad in ("xx", "../../etc", "IT"):
        with pytest.raises(service.InvalidInput):
            service.set_avatar(empty, {**MINE, "flag": bad})
    assert service.avatar_of(plan({"avatar": {**MINE, "flag": "zz"}}))["flag"] == ""  # not on the list
    codes = [code for code, _name in service.flag_countries()]
    assert len(codes) == len(set(codes)) == 249 and "it" in codes and "fr" in codes
    for code in codes:  # every country offered has its flag shipped
        assert (STATIC / "vendor" / "flags" / "1x1" / f"{code}.svg").exists(), code
    assert (STATIC / "vendor" / "flags" / "LICENSE").read_text(encoding="utf-8").startswith("The MIT License")
    # The page: the countries first (Paris's time zone: France), every country in the list.
    maker = web.get(f"/p/{token}/avatar").text
    assert 'id="av-flag-none"' in maker and 'id="av-flag-fr"' in maker
    other = maker.split('id="av-flag-other"', 1)[1].split("</select>", 1)[0]
    assert other.count("<option value=") == 250  # every country, and "Choose a country"
    picked = {**MINE, "flag": "none", "flag_other": "it"}
    saved = web.post(f"/p/{token}/avatar", data=picked, follow_redirects=False)
    assert saved.status_code == 303
    you = web.get(f"/p/{token}/you").text
    assert re.search(r'<image href="/static/v/[0-9a-f]{10}/vendor/flags/1x1/it\.svg"', you)
    # Community: the badge comes with the handle, and follows the avatar's flag.
    person = web.get(f"/p/{token}/u/flagged")
    assert person.status_code == 404  # no handle yet: nothing in Community
    made = web.post(
        f"/p/{token}/profile",
        data={"handle": "flagged", "university": "Sapienza", "old_enough": "1"},
        follow_redirects=False,
    )
    assert made.status_code == 303

    def badge(code: str) -> str:
        return r'<img class="avatar-flag" src="/static/v/[0-9a-f]{10}/vendor/flags/1x1/' + code + r'\.svg"'

    assert re.search(badge("it"), web.get(f"/p/{token}/u/flagged").text)  # the avatar's, made before
    web.post(f"/p/{token}/avatar", data={**MINE, "flag": "fr"})
    assert re.search(badge("fr"), web.get(f"/p/{token}/u/flagged").text)  # and after
    web.post(f"/p/{token}/avatar", data={**MINE, "flag": "none"})
    assert 'class="avatar-flag"' not in web.get(f"/p/{token}/u/flagged").text  # none shows none


def test_every_option_is_drawn_and_the_hair_has_no_line_through_it():
    # D150 (the owner, 2026-11-19): "you can still see the border of the head" was the
    # sheen, shown on the maker by the hair's own rule; "hair is too tall" was the swept
    # cut, its crown at 6 over a head at 23. Every option of a shape is drawn, tagged.
    drawing = (STATIC.parent / "templates" / "_avatar.html").read_text(encoding="utf-8")
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "av-sheen" not in drawing and "av-sheen" not in css
    swept = re.search(r'hs-swept"><path class="av-hair" d="([^"]+)"', drawing).group(1)
    ys = [float(y) for y in re.findall(r"[-\d.]+ ([-\d.]+)", swept)]
    assert min(ys) >= 16
    shapes = (("hair", "hs"), ("face", "fh"), ("glasses", "gl"), ("eyes", "ey"), ("brows", "br"))
    shapes += (("mouth", "mo"), ("head", "hd"), ("detail", "dt"), ("outfit", "ot"))
    shapes += (("pal", "pl"), ("scene", "sc"))  # D351
    for part, prefix in shapes:
        for name in service.AVATAR_PARTS[part]:
            if name != "none":
                assert re.search(rf'class="avo [^"]*\b{prefix}-{name}\b', drawing), (part, name)
    for name in ("fade", "mullet", "curtains", "crop", "wolf", "locs", "spacebuns", "pixie", "cornrows"):
        assert name in service.AVATAR_PARTS["hair"]


def test_the_avatar_a_student_made_is_on_their_posts_and_community_is_a_main_section(web):
    """D153 (the owner, 2026-11-19: "the avatar does not pop out here"; "community is at the
    very bottom"): an avatar made is kept with the profile, as its flag is (D143), and drawn
    where the initial was, each drawing with its own clip path; without one, the initial.
    Community sits among the main sections, after the calendar."""
    files = {"file": ("timetable.ics", (EXAMPLES / "sample-semester.ics").read_bytes(), "text/calendar")}
    start = web.post("/start", data={"tz": "Europe/Paris"}, files=files, follow_redirects=False)
    mine = start.headers["location"].split("/")[2]
    profile = {"university": "Sapienza", "old_enough": "1"}
    assert web.post(f"/p/{mine}/profile", data={**profile, "handle": "drawn"}).status_code == 200
    post = {"concept": "Eigenvalues", "course": "Algebra 3", "text": "A direction a matrix only stretches."}
    for concept in ("Eigenvalues", "Kernels"):
        web.post(f"/p/{mine}/explain", data={**post, "concept": concept, "visibility": "everyone"})
    initials = web.get(f"/p/{mine}/community").text
    assert '<span class="avatar c' in initials and ">D<" in initials  # no avatar yet: the initial
    web.post(f"/p/{mine}/avatar", data={**MINE, "flag": "it"})
    feed = web.get(f"/p/{mine}/community").text
    # What D153 says a drawing weighs: under 4 KB each time it is drawn, before gzip.
    one = re.search(r'<span class="avatar avatar-face".*?</span>', feed, re.S).group(0)
    assert len(one.encode()) < 4000
    face = r'<span class="avatar avatar-face" aria-hidden="true">\s*<svg class="av-face av ([^"]+)"'
    drawn = re.findall(face, feed)
    assert len(drawn) >= 2 and all("skin-s5" in d and "col-auburn" in d for d in drawn)
    ids = re.findall(r'<clipPath id="(pa\d+)-round">', feed)
    assert len(ids) >= 2 and len(ids) == len(set(ids))  # one id per drawing
    assert re.search(r'<img class="avatar-flag" src="/static/v/[0-9a-f]{10}/vendor/flags/1x1/it\.svg"', feed)
    # Only part names reach the page: anything else kept on a profile is dropped.
    from cps import social

    assert social._face('{"skin": "s5", "hair": "<script>"}') == {"skin": "s5"}
    assert social._face("not json") is None and social._face("[1]") is None and social._face("") is None
    # The sidebar's main sections: since D242 the phone's, Community among them (D153); since D251 each the
    # head of a fold of what lives in it, but for Today, the to-do and Focus, a row each (D331).
    side = web.get(f"/p/{mine}").text.split('class="side-nav side-tree"', 1)[1].split("</nav>", 1)[0]
    rows = re.findall(r'<a class="side-row" href="/p/[^/"]+(/[a-z]*)?"', side)
    heads = re.findall(r'<summary><a href="/p/[^/"]+(/[a-z]*)?"', side)
    assert (rows, heads) == (["", "/hq", "/todo", "/focus"], ["/week", "/courses", "/community", "/you"])


def _corners(d: str, most: float = 25.0) -> list[tuple[tuple[float, float], int]]:
    """Where one curve of a path meets the next at an angle over `most` degrees: the joint, and the
    angle between the incoming and the outgoing tangent (0 is smooth). Absolute M, C, L, H, V, Z."""
    tokens = re.findall(r"[MCLHVZ]|-?\d*\.?\d+", d)
    segments, at, start, command, i = [], (0.0, 0.0), (0.0, 0.0), "", 0
    while i < len(tokens):
        if tokens[i] in "MCLHVZ":
            command, i = tokens[i], i + 1
            if command == "Z":
                segments.append(("L", at, start))
                at = start
            continue
        if command == "C":
            points = [(float(tokens[i + k]), float(tokens[i + k + 1])) for k in (0, 2, 4)]
            segments.append(("C", at, *points))
            at, i = points[2], i + 6
            continue
        if command in "ML":
            point = (float(tokens[i]), float(tokens[i + 1]))
            start = point if command == "M" else start
            segments.append(("L", at, point)) if command == "L" else None
            at, command, i = point, "L", i + 2
            continue
        point = (float(tokens[i]), at[1]) if command == "H" else (at[0], float(tokens[i]))
        segments.append(("L", at, point))
        at, i = point, i + 1
    found = []
    for a, b in itertools.pairwise(segments):
        if a[0] != "C" or b[0] != "C":
            continue
        joint, before, after = a[4], a[3], b[2]
        v1, v2 = (joint[0] - before[0], joint[1] - before[1]), (after[0] - joint[0], after[1] - joint[1])
        if not math.hypot(*v1) or not math.hypot(*v2):
            continue
        cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
        angle = math.degrees(math.acos(max(-1.0, min(1.0, cos))))
        if angle > most:
            found.append((joint, round(angle)))
    return found


def test_the_outlines_are_smooth_where_hair_has_no_point():
    """D283 (the owner: "fix the svgs as they look very polygonal"): a hairline is one sweep, its
    curves meeting in line; before, the short cut's met at 35 and 43 degrees, the long one's at 67.
    A point is left where hair has one: at the temple, where the crown turns into the hairline."""
    drawing = (STATIC.parent / "templates" / "_avatar.html").read_text(encoding="utf-8")
    smooth = ("short", "long", "bob", "mullet", "curtains", "locs", "pixie", "crop")
    for name in smooth:
        for d in re.findall(rf'class="avo [^"]*\bhs-{name}\b[^"]*"[^>]*\bd="([^"]+)"', drawing):
            assert [c for c in _corners(d) if c[0][0] < 86] == [], name
    beard = re.search(r'class="avo fh-beard av-hair" d="([^"]+)"', drawing).group(1)
    assert [c for c in _corners(beard) if c[0][0] < 86] == []
    # The locs are strands, no longer bars; the braids are plaited, link under link.
    assert "hs-locs" in drawing and '<rect x="25" y="44"' not in drawing
    assert re.search(r'hs-braids av-hair">\{% for y in', drawing)


def test_surprise_me_draws_a_whole_avatar_to_keep_and_never_saves_it(web, token):
    """D283: "Surprise me" shows a whole avatar at random, every part one of its names, an
    accessory still locked never, the flag the student's own; only Save keeps it."""
    locked = {"mortarboard", "laurel", "crown"}
    for seed in range(40):
        drawn = service.surprise_avatar({"flag": "it"}, locked, random.Random(seed))
        assert drawn["flag"] == "it" and drawn["head"] not in locked
        assert all(drawn[part] in names for part, names in service.AVATAR_PARTS.items())
        assert drawn["hair"] != "scarf" or drawn["face"] == drawn["head"] == "none"
        # D350: nor what is in a gift not opened yet.
        shut = service.still_wrapped(plan({}))
        drawn = service.surprise_avatar(None, locked, random.Random(seed), wrapped=shut)
        assert not shut & set(drawn.items())
    nones = sum(service.surprise_avatar(None, (), random.Random(s))["glasses"] == "none" for s in range(200))
    assert 70 < nones < 130  # none about half the time, not one time in four

    def saved() -> str:
        """The avatar as saved: the maker's own face of it, drawn from what is kept."""
        page = web.get(f"/p/{token}/avatar").text
        return re.search(r'<svg class="av-face av [^"]* av-saved".*?</svg>', page, re.S).group(0)

    before = saved()
    page = web.get(f"/p/{token}/avatar?surprise=1").text
    assert "Not saved yet: Save keeps it." in page and "?surprise=1#maker" in page
    assert saved() == before


def test_every_shape_is_chosen_by_its_drawing_on_the_student_s_own_face(web, token):
    """D351 (the owner: "let's add more features to customise the avatars"): each choice of a shape is drawn
    on the avatar as it is, close to where it goes, its colours those checked; one part at a time under its
    tab where the script runs, all of them one after another where it does not."""
    maker = web.get(f"/p/{token}/avatar").text
    swatches = ("skin", "colour", "top", "bg")
    shown = re.findall(r'id="av-(\w+)-(\w+)" value="\2"', maker)
    shapes = [(part, name) for part, name in shown if part in service.AVATAR_PARTS and part not in swatches]
    assert len(shapes) > 80
    for part, name in shapes:
        tile = maker.split(f'for="av-{part}-{name}">', 1)[1].split("</label>", 1)[0]
        assert "av-preview av-mini" in tile and f'id="m-{part}-{name}-round"' in tile, (part, name)
        assert "<image" not in tile  # no flag to fetch a hundred times
    # A choice is not hidden by another part: no hat over the hair, no dark glasses over the eyes.
    web.post(f"/p/{token}/avatar", data={**MINE, "head": "cap", "glasses": "sun"})
    maker = web.get(f"/p/{token}/avatar").text
    hair = maker.split('for="av-hair-bun">', 1)[1].split("</label>", 1)[0]
    eyes = maker.split('for="av-eyes-wide">', 1)[1].split("</label>", 1)[0]
    assert "hs-bun" in hair and "hd-cap" not in hair and "gl-sun" not in eyes and "ey-wide" in eyes
    # The tabs are the script's: without it none shows and no part is hidden.
    assert '<div class="av-tabs" data-tabs hidden>' in maker and maker.count("<fieldset") == 16
    tabs = re.findall(r'class="av-tab" value="(\w+)"', maker)
    assert set(re.findall(r'<fieldset class="card av-part[^"]*" data-tab="(\w+)"', maker)) == set(tabs)
    # What Community sees is said as it is (AUDIT 289): the avatar, not only its flag.
    assert "In Community it stands beside your handle" in maker and "only its flag" not in maker
