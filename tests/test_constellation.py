"""
D396: a course as a constellation at the head of its page. Each topic is a star, in the order they
were taught; the longer it holds the larger it is, and it reddens as it fades. What it says is its
week's, as the memory model knows a week of lectures and no topic alone, and the page says so.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from cps import service
from cps.web import Config, create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src/cps/web/static"
NOW = datetime(2026, 9, 29, 6, 0, tzinfo=UTC)  # a Tuesday, 08:00 in Paris
SIX = """Week 1: Vector spaces
Week 1: Subspaces
Week 2: Bases
Week 3: Linear maps
Week 4: Kernels
Week 5: Rank"""


def _plan(where: Path, topics: str = SIX) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(ROOT / "examples/sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    if topics:
        sub = service.save_course_topics(where, sub, 0, topics, share=False)
    service.save_subscription(where, sub)
    return sub


def _sky(where: Path, sub: service.Subscription, now: datetime) -> dict | None:
    return service.course_view(where, sub, 0, now)["sky"]


def test_a_star_is_a_topic_in_the_order_they_were_taught(tmp_path):
    sub = _plan(tmp_path)
    later = NOW + timedelta(days=15)  # the third week of lectures
    sky = _sky(tmp_path, sub, later)
    assert sky is not None
    # Two topics of one week are two stars; of those to come, two show.
    names = ["Vector spaces", "Subspaces", "Bases", "Linear maps", "Kernels", "Rank"]
    assert [s["name"] for s in sky["stars"]] == names
    assert [s["state"] for s in sky["stars"]] == ["new"] * 4 + ["ahead"] * 2
    # They share their week's light, and its card names the one beside it.
    one, other = sky["stars"][:2]
    assert one["beside"] == ["Subspaces"] and other["beside"] == ["Vector spaces"] and sky["shared"]
    assert (one["recall"], one["next"]) == (other["recall"], other["next"])
    # The first is the one the plan comes to next.
    planned = {i: s["next"]["start"] for i, s in enumerate(sky["stars"]) if s["next"]}
    assert planned and planned[sky["first"]] == min(planned.values())
    session = service.find_session(sub, sky["stars"][sky["first"]]["next"]["id"])
    assert session is not None and session.kind in ("review", "first review")


def test_a_star_is_called_by_its_subject_and_spark_is_asked_for_the_whole_title(tmp_path):
    """AUDIT 336: a topic planned from its files is "Lecture 1 · Vector spaces": on the sky the number was
    said at each star, and its dot was left alone where the name went on to another line."""
    titles = [*(f"Lecture {x}" for x in ("1 · Vector spaces", "1 · Bases", "2 · Rank", "3 · Rank"))]
    sub = _plan(tmp_path, "\n".join(f"Week {min(i, 3)}: {t}" for i, t in enumerate(titles, 1)))
    sky = _sky(tmp_path, sub, NOW + timedelta(days=15))
    called = {s["topic"]: s["name"] for s in sky["stars"]}
    assert called[titles[0]] == "Vector spaces" and called[titles[1]] == "Bases"
    assert called[titles[2]] == titles[2]  # two with one name keep what tells them apart
    assert next(s["beside"] for s in sky["stars"] if s["topic"] == titles[3]) == [titles[2]]
    page = TestClient(create_app(Config(store=tmp_path, clock=lambda: NOW + timedelta(days=15)))).get(
        f"/p/{sub.token}/courses/0"
    )
    assert (
        "Explain Lecture 1 · Vector spaces to me" in page.text and "<span>Vector spaces</span>" in page.text
    )
    assert "<span>Lecture 2\u00a0· Rank</span>" in page.text  # the dot never opens a line


def test_the_plant_is_not_under_a_notice_that_opens_the_page():
    """AUDIT 335: on Today a notice is above the title, where the plant of the days in a row grows."""
    opens = "body[data-sky]:has(:is(.panel, main) > :is(.notice, .alert):first-child)"
    assert f"{opens} .g-sprout {{ display: none; }}" in (STATIC / "style.css").read_text(encoding="utf-8")


def test_a_star_grows_with_the_days_it_holds_and_reddens_as_it_fades(tmp_path):
    sub = _plan(tmp_path)
    plan = service.PlanReport.from_dict(sub.plan)
    first = next(s for s in plan.sessions if s.topic == "Algebra 3 · week of 28 Sep")
    after = datetime.fromisoformat(first.end) + timedelta(hours=1)
    done = service.report_session(sub, service.session_id(first), "most", now=after)
    star = _sky(tmp_path, done, after)["stars"][0]
    assert star["state"] == "held" and star["recall"] >= service.STARS_FADING
    assert star["size"] == service._star_size(star["holds"])
    assert [service._star_size(d) for d in (0, 6.9, 7, 20, 21, 59, 60, 400)] == [4, 4, 3, 3, 2, 2, 1, 1]
    # Left alone for two months it is red, and its page says how much is left.
    faded = _sky(tmp_path, done, after + timedelta(days=60))["stars"][0]
    assert faded["state"] == "fading" and faded["recall"] < service.STARS_FADING


def test_the_stars_are_sized_as_a_finished_course_s_card_draws_them():
    script = (STATIC / "storysky.js").read_text(encoding="utf-8")
    assert "holds >= 60 ? 1 : holds >= 21 ? 2 : holds >= 7 ? 3 : 4" in script


def test_a_week_with_no_topics_is_called_by_its_day_and_many_topics_by_their_week(tmp_path):
    later = NOW + timedelta(days=15)
    bare = _sky(tmp_path, _plan(tmp_path, ""), later)
    assert [s["name"] for s in bare["stars"][:3]] == ["28 Sep", "5 Oct", "12 Oct"]
    assert bare["stars"][0]["called"] == "week of 28 Sep" and not bare["named"]
    many = "\n".join(f"Week {w}: Topic {w}.{n}" for w in range(1, 11) for n in range(1, 4))
    sky = _sky(tmp_path, _plan(tmp_path, many), later)
    assert [s["name"] for s in sky["stars"][:3]] == ["Topic 1.1 +2", "Topic 2.1 +2", "Topic 3.1 +2"]
    assert sky["stars"][0]["beside"] == ["Topic 1.2", "Topic 1.3"]


def test_no_constellation_before_anything_is_taught(tmp_path):
    sub = _plan(tmp_path)
    assert service.constellation(sub, "Algebra 3", []) is None
    assert _sky(tmp_path, sub, NOW - timedelta(days=30)) is None


def test_the_page_has_its_topics_as_a_list_and_a_card_for_each(tmp_path):
    sub = _plan(tmp_path)
    clock = [NOW + timedelta(days=15)]
    with TestClient(create_app(Config(store=tmp_path, background=False, clock=lambda: clock[0]))) as web:
        page = web.get(f"/p/{sub.token}/courses/0").text
        assert 'data-constellation="Algebra 3"' in page and "constellation.js" in page
        # Without a script: links in the order taught, each to the card of its topic.
        listed = re.findall(r'<a href="#(t\d+)"><svg[^>]*><use [^>]*/></svg><span>([^<]+)</span></a>', page)
        assert [name for _t, name in listed][:3] == ["Vector spaces", "Subspaces", "Bases"]
        assert all(f'id="{at}"' in page for at, _name in listed)
        said = unescape(page)
        assert (
            "Taught, not tested yet." in said
            and "First, " in said
            and "With Subspaces, of the same week." in said
        )
        assert "the model knows a week of lectures, not each topic" in said
        # Its buttons do what they say: the plan's own session starts, and Spark is asked by name.
        [first] = re.findall(r'<article class="card cs-card is-first is-on".*?</article>', page, re.S)
        sid = re.search(r'name="sid" value="([^"]+)"', first).group(1)
        assert service.find_session(sub, sid) is not None
        assert re.search(r'data-spark data-ask="Explain [^"]+ to me, from my course\."', first)
        started = web.post(f"/p/{sub.token}/focus/start", data={"sid": sid}, follow_redirects=False)
        assert started.status_code == 303
        # What is to come has a card and nothing to press; the page's other parts are where they were.
        [ahead] = re.findall(r'<article class="card cs-card" id="t5">.*?</article>', page, re.S)
        assert "To come: Week 4" in ahead and "<button" not in ahead
        assert all(f'id="{part}"' in page for part in ("weeks", "classmates", "material", "exam", "path"))
        # Before the first lecture there is nothing to light, and the page is as it was.
        clock[0] = NOW - timedelta(days=30)
        bare = web.get(f"/p/{sub.token}/courses/0").text
        assert (
            "data-constellation" not in bare and "constellation.js" not in bare and 'class="room-bar"' in bare
        )


LAYOUT = """
const { layout, threads } = await import(%s);
const wide = [44, 150, 158, 96, 120, 158, 60, 151, 80, 158, 140, 40, 110, 158, 72];
const names = wide.map((w, i) => ({ w, h: w > 145 ? 38 : 19, week: String(Math.floor(i / 1.5)) }));
const run = (W, seed) => {
  const stars = layout(names, W, seed);
  return { stars, threads: threads(stars).map(([a, b]) => [stars.indexOf(a), stars.indexOf(b)]) };
};
const said = Object.fromEntries([360, 393, 700].map((W) => [W, run(W, "Algebra 3")]));
const [again, other] = ["Algebra 3", "Analysis 3"].map((course) => run(393, course));
const one = layout(names.slice(0, 1), 393, "x");
console.log(JSON.stringify({ said, again, other, one }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the page's script")
def test_no_name_lies_on_another_or_leaves_the_screen():
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", LAYOUT % json.dumps((STATIC / "constellation.js").as_uri())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    said = json.loads(ran.stdout)
    for width, sky in said["said"].items():
        boxes = []
        for s in sky["stars"]:
            left, right = (
                (s["x"] + 16, s["x"] + 16 + s["w"]) if s["side"] > 0 else (s["x"] - 16 - s["w"], s["x"] - 16)
            )
            assert left >= 9 and right <= int(width) - 9, (width, s)  # as AUDIT 227 asks of a phone's words
            assert 16 <= s["x"] <= int(width) - 16
            boxes.append((left, right, s["y"] - s["h"] / 2, s["y"] + s["h"] / 2))
        for i, a in enumerate(boxes):  # the first taught at the foot, each name on rows of its own
            for b in boxes[i + 1 :]:
                assert b[2] >= a[3]
        assert all(0 < to - came <= 3 for came, to in sky["threads"])
        assert len(sky["threads"]) == len(sky["stars"]) - 1
        # A figure, not a column: it crosses at least half of the room its longest names leave.
        across = [s["x"] for s in sky["stars"]]
        assert max(across) - min(across) > 0.3 * int(width)
    assert said["again"] == said["said"]["393"] and said["other"] != said["again"] and len(said["one"]) == 1


def test_it_lights_up_once_and_only_its_page_loads_it():
    style = (STATIC / "constellation.css").read_text(encoding="utf-8")
    plain = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
    assert "infinite" not in plain and "@media (scripting: enabled)" in plain
    moving = [r for r in re.findall(r"([^{}]+)\{[^{}]*\banimation: ", plain) if "@keyframes" not in r]
    assert moving and all(':root:not([data-motion="reduce"])' in r for r in moving)
    templates = ROOT / "src/cps/web/templates"
    loads = {p.name for p in templates.glob("*.html") if "constellation.css" in p.read_text(encoding="utf-8")}
    assert loads == {"course.html"}
