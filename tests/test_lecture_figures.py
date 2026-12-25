"""D308: the figures of a course's lectures, cut from their PDFs once for the class, and the game on them."""

from __future__ import annotations

import re
import struct
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pypdfium2")
from fastapi.testclient import TestClient

from cps import figures, service, showcase
from cps.web import Config, create_app

SEMESTER = Path(__file__).resolve().parents[1] / "examples" / "sample-semester.ics"
NOW = datetime(2026, 11, 18, 7, 0, tzinfo=UTC)
COURSE = "Algebra 3"
FILES = f"{showcase.DEMO_MOODLE}/webservice/pluginfile.php/9/mod_resource/content/0"


# -- cutting -----------------------------------------------------------------------------------------


def test_the_figures_of_a_deck_with_their_titles_and_their_words():
    found = figures.cut(showcase.demo_drawings())
    assert [f.caption for f in found] == [
        "Adding two vectors",
        "Projection onto a line",
        "Kernel and image of a linear map",
        "An eigenvector keeps its direction",
        "The determinant as an area",
    ]  # three pairs of lines side by side are no figure
    kernel = found[2]
    assert kernel.page == 3 and {label[0] for label in kernel.labels} == {
        "domain",
        "kernel",
        "codomain",
        "image",
    }
    # Each word where it is drawn: "domain" on the left, "codomain" on the right, both near the top.
    place = {text: (x + w / 2, y) for text, x, y, w, _h in kernel.labels}
    assert place["domain"][0] < 400 < 600 < place["codomain"][0]
    assert place["domain"][1] < place["kernel"][1]
    for f in found:
        assert f.png.startswith(b"\x89PNG") and len(f.png) < figures.WEIGHT
        assert struct.unpack(">II", f.png[16:24]) == (f.width, f.height) and max(f.width, f.height) <= 901


def test_a_plot_put_into_the_page_is_found_where_it_stands():
    """A plot saved as a PDF and included in LaTeX's slides has coordinates of its own."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    plot = pdfium.PdfDocument(showcase.slides_pdf([("", [("oval", 480, 270, 400, 200)] * 6)]))
    deck = pdfium.PdfDocument.new()
    page = deck.new_page(960, 540)
    put = plot.pages[0] if hasattr(plot, "pages") else plot[0]
    form = pdfium.PdfDocument.new()
    del put, form
    inside = raw.FPDF_NewXObjectFromPage(deck, plot, 0)
    item = pdfium.PdfObject(raw.FPDF_NewFormObjectFromXObject(inside), pdf=deck)
    item.set_matrix(pdfium.PdfMatrix(0.5, 0, 0, 0.5, 400, 100))  # half as large, to the right
    page.insert_obj(item)
    page.gen_content()
    marks = figures._marks(page, raw)
    assert len(marks) == 6
    for x0, y0, x1, y1 in (m.box for m in marks):
        assert abs(x0 - 440) < 4 and abs(x1 - 840) < 4 and abs(y0 - 135) < 4 and abs(y1 - 335) < 4


def test_tables_bullets_and_what_is_on_every_page_are_no_figures():
    frame = [("line", 40, 40, 920, 40), ("line", 40, 40, 40, 460), ("line", 920, 40, 920, 460)]
    logo = [("oval", 850, 80, 60 + k, 60) for k in range(6)]
    rows = [(150 + 150 * c, 380 - 50 * r) for r in range(5) for c in range(4)]
    table = [("line", 130, 420 - 50 * r, 760, 420 - 50 * r) for r in range(6)]
    table += [("line", 130 + 157 * c, 170, 130 + 157 * c, 420) for c in range(5)]
    table += [("text", x, y, 18, f"cell {i}x") for i, (x, y) in enumerate(rows)]
    bullets = [("text", 80, 400 - 40 * k, 20, f"- a line of text number {k}") for k in range(6)]
    deck = showcase.slides_pdf(
        [
            ("A table", [*frame, *logo, *table]),
            ("Some text", [*frame, *logo, *bullets]),
            ("More text", [*frame, *logo, *bullets]),
            ("The end", [*frame, *logo]),
        ]
    )
    assert figures.cut(deck) == []


def test_a_broken_file_or_a_slow_one_gives_no_figures():
    assert figures.cut(b"not a pdf") == []
    assert figures.cut(b"%PDF-1.7 and nothing else") is None  # not read: not the same as none in it
    assert figures.cut(showcase.demo_drawings()[:900]) is None
    assert figures.cut(showcase.demo_drawings(), seconds=0.001) is None  # given up, the server goes on


# -- kept for the class ------------------------------------------------------------------------------


def _contents(*names: str) -> list[dict]:
    modules = [
        {
            "id": 30 + n,
            "modname": "resource",
            "name": f"Lecture {n}",
            "url": f"{showcase.DEMO_MOODLE}/mod/resource/view.php?id={30 + n}",
            "contents": [
                {
                    "type": "file",
                    "filename": name,
                    "filesize": 7000,
                    "fileurl": f"{FILES}/{name}",
                }
            ],
        }
        for n, name in enumerate(names, 1)
    ]
    return [{"id": 1, "section": 1, "name": "Week 1", "modules": modules}]


def _call(names: tuple[str, ...]):
    def call(site: str, key: str, function: str, params: dict | None = None) -> object:
        if function == "core_course_get_contents":
            return _contents(*names)
        return showcase.demo_moodle_call(site, key, function, params)

    return call


def _fetch(url: str, *, limit: int) -> bytes:
    return showcase.demo_drawings() if ".pdf" in url else b"# Notes\n\nSome text."


def _student(root: Path, *names: str, read: bool = True) -> service.Subscription:
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    index = service.topic_courses(sub).index(COURSE)
    sub = service.link_moodle_course(
        sub, index, {"address": f"{showcase.DEMO_MOODLE}/course/view.php?id=4021"}
    )
    sub = service.connect_moodle_key(sub, showcase.DEMO_KEY, call=showcase.demo_moodle_call, now=NOW)
    if read:
        sub, _summary = service.read_moodle_course(
            root, sub, index, call=_call(names), fetch=_fetch, now=NOW, ai=False
        )
    service.save_subscription(root, sub)
    return sub


def _pictures(root: Path) -> list[Path]:
    return sorted((root / "figures").glob("*.png")) if (root / "figures").exists() else []


def test_cut_once_shown_to_who_has_the_file_and_gone_with_the_last_of_them(tmp_path, monkeypatch):
    cuts: list[int] = []
    real = figures.cut
    monkeypatch.setattr(service._figures, "cut", lambda data: cuts.append(1) or real(data))
    first = _student(tmp_path, "lecture.pdf", "notes.md")
    before = _student(tmp_path, "lecture.pdf")
    other = _student(tmp_path, "notes.md")
    assert len(cuts) == 1 and len(_pictures(tmp_path)) == 5  # once for the class
    name = _pictures(tmp_path)[0].stem
    _pictures(tmp_path)[0].unlink()  # a database put back without its pictures: the next reading cuts again
    second = _student(tmp_path, "lecture.pdf")
    assert len(cuts) == 2 and len(_pictures(tmp_path)) == 5
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        given = web.get(f"/p/{first.token}/fig/{name}.png")
        assert given.status_code == 200 and given.headers["content-type"] == "image/png"
        assert "private" in given.headers["cache-control"]
        assert web.get(f"/p/{second.token}/fig/{name}.png").status_code == 200
        assert web.get(f"/p/{other.token}/fig/{name}.png").status_code == 404  # not on their Moodle
        assert web.get(f"/p/{first.token}/fig/..%2F..%2Fcps.png").status_code == 404
        page = unescape(web.get(f"/p/{other.token}/play/figures?lecture=all").text)
        assert "data-round " in page and "/fig/" not in page  # the app's drawings, none of that file's (D345)
        assert "graphs and diagrams" in unescape(web.get("/privacy").text)
    copy = service._store(tmp_path).export(first.token)["files_with_figures"]
    assert [f["figures"] for f in copy] == [5]
    assert copy[0]["title"].startswith("Lecture 1 · Adding two vectors")  # called as in the plan (D342)
    service.delete_subscription(tmp_path, first.token)
    service.delete_subscription(tmp_path, before.token)
    assert len(_pictures(tmp_path)) == 5  # the second student still has the file
    service.delete_subscription(tmp_path, second.token)
    assert _pictures(tmp_path) == []
    with service._store(tmp_path).connection() as db:
        for table in ("course_files", "cut_files", "file_figures"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_they_go_with_the_course_and_with_the_file(tmp_path):
    sub = _student(tmp_path, "lecture.pdf")
    index = service.topic_courses(sub).index(COURSE)
    # The teacher takes the file away: the next reading no longer has it.
    service.read_moodle_course(
        tmp_path, sub, index, call=_call(("notes.md",)), fetch=_fetch, now=NOW, ai=False
    )
    assert _pictures(tmp_path) == []
    sub = _student(tmp_path, "lecture.pdf")
    options = {**sub.options, "moodle_courses": {}}  # the course unlinked from Moodle
    service.tidy_figures(tmp_path, service.replace(sub, options=options))
    assert _pictures(tmp_path) == []


def _read_before(root: Path, *names: str) -> service.Subscription:
    """A student whose course was read from Moodle before the game was there."""
    sub = _student(root, *names)
    key = service.course_key(COURSE)
    service._forget_files(root, sub.token, key)
    plans = {**sub.options["study_plans"]}
    plans[key] = {k: v for k, v in plans[key].items() if k != "cut"}
    old = service.update_subscription(
        root, sub.token, lambda s: service.replace(s, options={**s.options, "study_plans": plans})
    )
    assert old is not None and not service.figures_view(root, old, NOW)["graphs"]
    return old


def test_a_course_read_before_gets_its_figures_on_the_next_look(tmp_path):
    sub = _read_before(tmp_path, "lecture.pdf")
    index = service.topic_courses(sub).index(COURSE)
    later = NOW + timedelta(days=1)
    _read, summary = service.read_moodle_course(
        tmp_path, sub, index, call=_call(("lecture.pdf",)), fetch=_fetch, now=later, ai=False, again=True
    )
    assert summary["unchanged"] and service.figures_view(tmp_path, sub, later)["graphs"]


def test_the_game_opened_looks_at_once_at_the_files_read_before_it(tmp_path):
    """AUDIT 250: it waited for the daily look, and said nothing of it."""
    sub = _read_before(tmp_path, "lecture.pdf")
    index = service.topic_courses(sub).index(COURSE)
    assert service.moodle_due(sub, NOW) == [] and service.figures_due(tmp_path, sub) == [index]
    [look] = service.moodle_round(tmp_path, NOW, call=_call(("lecture.pdf",)))
    assert look.again == [index]  # the server's own round, within the hour
    down = [True]

    def fetch(url: str, *, limit: int) -> bytes:
        if down[0]:
            raise service._sources.SourceError("Moodle does not answer")
        return _fetch(url, limit=limit)

    clock = [NOW]
    config = Config(
        store=tmp_path, clock=lambda: clock[0], background=False, sweep_every=None, remind_every=None
    )
    config.moodle_call, config.fetch_file = _call(("lecture.pdf",)), fetch
    with TestClient(create_app(config)) as web:
        page = unescape(web.get(f"/p/{sub.token}/play/figures").text)
        assert "Reading the lectures of this course" in page and "0 of 1 course looked through" in page
        said = web.get(f"/p/{sub.token}/play/figures/looking").json()
        # Its text was read, so there are drawings of what it is about to play on meanwhile (D345).
        assert said == {"going": True, "ready": True, "said": "0 of 1 course looked through"}
        down[0], clock[0] = False, NOW + timedelta(minutes=5)
        assert "Reading the lect" in web.get(f"/p/{sub.token}/play/figures").text  # asked a moment ago
        clock[0] = NOW + timedelta(minutes=11)
        page = unescape(web.get(f"/p/{sub.token}/play/figures").text)
        assert "Everything in this course" in page and "Reading the lectures" not in page
        page = unescape(web.get(f"/p/{sub.token}/play/figures?lecture=all").text)
        assert page.count("data-round ") == 10
        assert web.get(f"/p/{sub.token}/play/figures/looking").json()["ready"]
    now = service.load_subscription(tmp_path, sub.token)
    assert now is not None and service.figures_due(tmp_path, now) == []
    assert {f["week"] for f in service._figure_rows(tmp_path, now)} != {""}  # on their weeks, to choose from


def test_a_file_whose_cutting_failed_is_tried_again_and_then_left(tmp_path, monkeypatch):
    tried: list[int] = []
    real, fails = figures.cut, [2]

    def cut(data: bytes) -> list | None:
        tried.append(1)
        return None if len(tried) <= fails[0] else real(data)

    monkeypatch.setattr(service._figures, "cut", cut)
    for cut_now in (False, False, True, True):
        sub = _student(tmp_path, "lecture.pdf")
        assert bool(service.figures_view(tmp_path, sub, NOW)["graphs"]) is cut_now
    assert len(tried) == 3
    other, fails[0] = tmp_path / "other", 99
    for _ in range(5):
        _student(other, "lecture.pdf")
    assert len(tried) == 3 + service.CUT_TRIES


def test_a_lecture_added_by_hand_is_played_without_moodle(tmp_path):
    sub = service.start_subscription(tz="Europe/Paris", ics=SEMESTER.read_bytes(), now=NOW)
    service.save_subscription(tmp_path, sub)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    pdf = {"file": ("graph_theory.pdf", showcase.demo_drawings(), "application/pdf")}
    with TestClient(create_app(config)) as web:
        at = f"/p/{sub.token}/play/figures"
        page = unescape(web.get(at).text)
        assert "These go by the course's name" in page and "Add a lecture's PDF" in page
        page = unescape(web.post(f"{at}/add", data={"course": COURSE}, files=pdf).text)
        assert "<b>graph theory</b>" in page and web.get(f"{at}/looking").json()["ready"]
        page = unescape(web.get(f"{at}?course={COURSE}&lecture=all").text)
        assert page.count("data-round ") == 10 and "of graph theory" in page
        for course, file in ((COURSE, ("x.pdf", b"text", "application/pdf")), ("Other", pdf["file"])):
            assert web.post(f"{at}/add", data={"course": course}, files={"file": file}).status_code == 400
    kept = service.load_subscription(tmp_path, sub.token)
    assert kept is not None
    service.tidy_figures(tmp_path, kept)  # not one of Moodle's: it stays without it
    assert len(_pictures(tmp_path)) == 5
    service.delete_subscription(tmp_path, sub.token)
    assert _pictures(tmp_path) == []


# -- the game ----------------------------------------------------------------------------------------


def test_a_round_asks_the_words_and_the_titles(tmp_path):
    sub = _student(tmp_path, "lecture.pdf")
    kinds: set[str] = set()
    for _ in range(6):
        view = service.figures_view(tmp_path, sub, NOW)
        assert view["ready"] and view["count"] == 10 and view["course"] == COURSE
        # Half of the lecture's own, each once; half drawn by the app on what it is about (D345).
        graphs = [r for r in view["rounds"] if r["kind"] != "drawing"]
        assert view["graphs"] == len(graphs) == 5 and view["drawn"] == 5
        assert len({r["key"] for r in graphs}) == len({r["figure"]["id"] for r in graphs}) == 5
        for r in graphs:
            kinds.add(r["kind"])
            assert sum(o["right"] for o in r["options"]) == 1 and len(r["options"]) >= 3
            if r["kind"] == "word":
                assert sum(m["asked"] for m in r["masks"]) == 1 and len(r["masks"]) == len(r["options"])
                for m in r["masks"]:
                    assert 0 <= m["x"] <= m["x"] + m["w"] <= r["figure"]["width"] + 1
    assert kinds == {"word", "which", "what"}


def test_the_page_plays_keeps_the_best_and_drops_what_is_no_use(tmp_path):
    sub = _student(tmp_path, "lecture.pdf")
    second = _student(tmp_path, "lecture.pdf")
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        assert f"/p/{sub.token}/play/figures" in web.get(f"/p/{sub.token}").text  # one tap from Today
        page = unescape(web.get(f"/p/{sub.token}/play/figures").text)
        # AUDIT 252: with Moodle linked the lectures are the app's to find, never asked of the student.
        assert "Add a lecture's PDF" not in page and 'type="file"' not in page
        page = unescape(web.get(f"/p/{sub.token}/play/figures?lecture=all").text)
        assert page.count("data-round ") == 10 and "style=" not in page.split("<main")[1]
        assert re.search(r"Page \d of Lecture 1", page)
        kept = web.post(
            f"/p/{sub.token}/play/quiz",
            data={"kind": "figures", "course": COURSE, "right": "9", "rounds": "10", "seconds": "61"},
        )
        assert kept.json()["new_best"] and "9/10" in web.get(f"/p/{sub.token}/play").text
        name = _pictures(tmp_path)[2].stem
        for who in (sub, second):
            assert len(service._figure_rows(tmp_path, second)) == 5  # one word is not enough for others
            said = web.post(f"/p/{who.token}/play/figures/flag", data={"figure": name})
            assert said.json() == {"flagged": True}
        assert name not in {f["id"] for f in service._figure_rows(tmp_path, sub)}
        assert web.post(f"/p/{sub.token}/play/figures/flag", data={"figure": "x"}).status_code == 400
    # One student's word leaves it to the others; two students' takes it from everybody.
    third = _student(tmp_path, "lecture.pdf")
    assert name not in {f["id"] for f in service._figure_rows(tmp_path, third)}
