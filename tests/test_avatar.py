"""The student's own avatar (D115): made from parts on its page, kept as their names,
and the student who asks in How it works (D116)."""

import itertools
import math
import random
import re
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from cps import service, usage
from cps.web import Config, create_app, faces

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
    # D403: each choice is a picture of its own, in the part's place among the names in its address.
    place = list(service.AVATAR_PARTS).index("hair")
    faced = {code.split("-")[place] for code in re.findall(rf"/face/{faces.MADE}/([\w-]+)\.svg", maker)}
    assert faced == set(service.AVATAR_PARTS["hair"])
    assert web.get(f"/p/{token}/garden").text.count("av-ghost") >= 1  # not made yet
    saved = web.post(f"/p/{token}/avatar", data=MINE, follow_redirects=False)
    assert saved.status_code == 303 and saved.headers["location"] == f"/p/{token}/avatar?saved=1"
    assert "now the student in How it works" in web.get(f"/p/{token}/avatar?saved=1").text
    assert "Your avatar" in web.get(f"/p/{token}/you").text
    page = web.get(f"/p/{token}/garden").text
    chats = page.count('class="chat scroll-fig"')
    mine = faces.address(MINE)
    drawn = page.count(f'src="{mine}"')
    assert chats == 1 and drawn == chats and "av-ghost" not in page
    assert re.fullmatch(
        r"/face/[0-9a-f]{8}/s5-curly-auburn-happy-thick-grin-beard-round-cap-none-freckles-hoodie-c3-b3-none\.svg",
        mine,
    )
    # The technical pages are for the curious again (D116): no chat, no avatar.
    for path in ("how", "science"):
        assert "chat scroll-fig" not in web.get(f"/p/{token}/{path}").text
    refused = web.post(f"/p/{token}/avatar", data={**MINE, "top": "gold"}, follow_redirects=False)
    assert refused.status_code == 400
    assert f'src="{mine}"' in web.get(f"/p/{token}/garden").text  # kept
    assert web.get("/p/not-a-plan/avatar").status_code == 404


def test_an_avatar_is_a_picture_whose_address_says_what_it_shows(web):
    """D403: drawn once by the server and kept by the browser for good; only names the app has are drawn, and
    an address says nothing about whose avatar it is."""
    mine = faces.address(MINE)
    kept = web.get(mine)
    assert kept.status_code == 200 and kept.headers["content-type"].startswith("image/svg+xml")
    assert "immutable" in kept.headers["cache-control"]
    # Kept by a page of an earlier finish: today's drawing, for a day.
    old = web.get(f"/face/0123abcd/{faces.code(MINE)}.svg")
    assert old.text == kept.text and "immutable" not in old.headers["cache-control"]
    for wrong in ("s5", "x-" + faces.code(MINE), faces.code(MINE).replace("curly", "mohawk")):
        assert web.get(f"/face/{faces.MADE}/{wrong}.svg").status_code == 404
    # A part left out, or saved under a name no longer drawn, is as the maker starts.
    assert faces.code({"glasses": "monocle"}) == faces.code(service.AVATAR_START)
    assert token_free(mine)
    # The service worker keeps it with the app's own files.
    assert r"(static\/v|icon|face)" in (STATIC / "sw.js").read_text(encoding="utf-8")


def token_free(address: str) -> bool:
    return address.count("/") == 3 and set(address) <= set("abcdefghijklmnopqrstuvwxyz0123456789-./")


def test_the_style_sheet_paints_no_part_of_it():
    # Before D403 a hundred and fifty rules did, one for each choice; the first background is the look's.
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ":has(#av-" not in css and "--av-" not in css
    assert ".av-face.is-look { background:" in css and ("bg", "b0") not in faces.SWATCHES
    for part in ("skin", "colour", "top", "bg"):
        for name in service.AVATAR_PARTS[part]:
            assert name == "b0" or re.fullmatch("#[0-9a-f]{6}", faces.SWATCHES[(part, name)])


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
    assert re.search(r'<img class="avatar-flag" src="/static/v/[0-9a-f]{10}/vendor/flags/1x1/it\.svg"', you)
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
    # D150 (the owner, 2026-11-19): "you can still see the border of the head" was the sheen; "hair is too
    # tall" was the swept cut, its crown at 6 over a head at 23. Every option makes a drawing of its own,
    # and a whole one: read as one, every gradient and shape it names in it.
    seen = {}
    for part, names in service.AVATAR_PARTS.items():
        for name in names:
            drawing = faces.drawn(faces.code({part: name}))
            tree = ElementTree.fromstring(drawing)
            ids = {e.get("id") for e in tree.iter() if e.get("id")}
            assert set(re.findall(r"url\(#([\w-]+)\)|href=\"#([\w-]+)\"", drawing)) <= {
                pair for i in ids for pair in ((i, ""), ("", i))
            }, (part, name)
            seen.setdefault(drawing, []).append((part, name))
            assert len(drawing) < 9000, (part, name)
    start = [(part, name) for part, name in service.AVATAR_START.items()]
    assert sorted(seen.pop(faces.drawn(faces.code({})))) == sorted(start)
    assert all(len(same) == 1 for same in seen.values()), [s for s in seen.values() if len(s) > 1]
    drawing = (faces.TEMPLATES / "face.svg").read_text(encoding="utf-8")
    swept = re.search(r's\.hair in \("swept",\) %\}<g>\{\{ hair\("([^"]+)"\)', drawing).group(1)
    ys = [float(y) for y in re.findall(r"[-\d.]+ ([-\d.]+)", swept)]
    assert min(ys) >= 16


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
    # D403: a face is its picture's address, the same each time it is drawn, so it is fetched once.
    drawn = re.findall(r'<span class="avatar avatar-face" aria-hidden="true">(.*?)</span>', feed, re.S)
    assert len(drawn) >= 2 and all(
        f'src="{faces.address(MINE)}"' in d and len(d.encode()) < 500 for d in drawn
    )
    assert all(
        d.count("avatar-flag") <= 1
        for d in re.findall(r'<span class="avatar avatar-face".*?</span>.*?</span>', feed)
    )
    assert re.search(r'<img class="avatar-flag" src="/static/v/[0-9a-f]{10}/vendor/flags/1x1/it\.svg"', feed)
    # Only part names reach the page: anything else kept on a profile is dropped.
    from cps import social

    assert social._face('{"skin": "s5", "hair": "<script>"}') == {"skin": "s5"}
    assert social._face("not json") is None and social._face("[1]") is None and social._face("") is None
    # The sidebar's main sections: since D242 the phone's, Community among them (D153); since D251 each the
    # head of a fold of what lives in it, but for Today, the to-do and Focus, a row each (D331).
    side = web.get(f"/p/{mine}").text.split('class="side-nav side-tree"', 1)[1].split("</nav>", 1)[0]
    rows = re.findall(r'<a class="side-row" href="/p/[^/"]+(/[a-z]*)?"', side)
    heads = re.findall(r'<div class="side-fold">\s*<a href="/p/[^/"]+(/[a-z]*)?"', side)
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
    drawing = (faces.TEMPLATES / "face.svg").read_text(encoding="utf-8")
    smooth = ("short", "long", "bob", "mullet", "curtains", "locs", "pixie", "crop")
    for name in smooth:
        lines = re.findall(rf's\.hair in \([^)]*"{name}"[^)]*\) %\}}(.*)', drawing)
        found = [d for line in lines for d in re.findall(r'hair\("([^"]+)"\)', line)]
        assert found, name
        for d in found:
            assert [c for c in _corners(d) if c[0][0] < 86] == [], name
    beard = re.search(r'\("beard",\) %\}\{\{ beard\("([^"]+)"', drawing).group(1)
    assert [c for c in _corners(beard) if c[0][0] < 86] == []
    # The locs are strands, no longer bars; the braids are plaited, link under link.
    assert '<rect x="25" y="44"' not in drawing
    assert re.search(r's\.hair in \("braids",\) %\}<g fill="url\(#hair\)">\{% for y in', drawing)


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
        """The avatar as saved: the maker's preview, drawn from what is kept."""
        page = web.get(f"/p/{token}/avatar").text
        return re.search(r'<picture class="av-face av[^"]* av-preview".*?</picture>', page, re.S).group(0)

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
        code = re.search(rf'src="/face/{faces.MADE}/([\w-]+)\.svg"', tile).group(1).split("-")
        assert code[list(service.AVATAR_PARTS).index(part)] == name, (part, name)
        assert "avatar-flag" not in tile and 'loading="lazy"' in tile  # a part not shown asks for nothing
    # A choice is not hidden by another part: no hat over the hair, no dark glasses over the eyes.
    web.post(f"/p/{token}/avatar", data={**MINE, "head": "cap", "glasses": "sun"})
    maker = web.get(f"/p/{token}/avatar").text
    hair = maker.split('for="av-hair-bun">', 1)[1].split("</label>", 1)[0]
    eyes = maker.split('for="av-eyes-wide">', 1)[1].split("</label>", 1)[0]
    assert "-bun-" in hair and "-cap-" not in hair and "-sun-" not in eyes and "-wide-" in eyes
    # The tabs are the script's: without it none shows and no part is hidden.
    assert '<div class="av-tabs" data-tabs hidden>' in maker and maker.count("<fieldset") == 16
    tabs = re.findall(r'class="av-tab" value="(\w+)"', maker)
    assert set(re.findall(r'<fieldset class="card av-part[^"]*" data-tab="(\w+)"', maker)) == set(tabs)
    # What Community sees is said as it is (AUDIT 289): the avatar, not only its flag.
    assert "In Community it stands beside your handle" in maker and "only its flag" not in maker
