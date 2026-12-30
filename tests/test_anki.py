"""Flashcards to Anki and from it (D391). The package is read back here as the SQLite and the zip it is; that
Anki itself opens it, with its photos, dates and memory, is `benchmarks/anki_opens.py`, which needs Anki's own
library. The texts pasted are Anki 26.11's own, exported on 2026-12-30 with every choice of its dialog."""

from __future__ import annotations

import io
import json
import re
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta

import pytest

from cps import anki, cards, service
from cps.store import Store

NOW = datetime(2026, 12, 30, 9, tzinfo=UTC)
DAY = timedelta(days=1)
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc0000003"
    "01010018dd8db00000000049454e44ae426082"
)
EVERYTHING = (
    "#separator:tab\n#html:true\n#guid column:1\n#notetype column:2\n#deck column:3\n#tags column:6\n"
    "Iq!cS)]YNP\tBasic\tAlgebra 3\tWhat is \\(A\\)?\ta &lt; b\tForma_di_Jordan\n"
    'C4jjwsr>~~\tBasic\tAlgebra 3\tTwo<br>lines\t"He said ""yes""<br>then no"\t\n'
    'w=&e>hS{2A\tBasic\tAlgebra 3\t"Tab\there"\t"<b>bold</b> and <img src=""p1.png"">"\tmaths::groups x\n'
    'B_oEb=hE6*\tBasic\tAlgebra 3\t"Real\nnew line"\tok\t\n'
)
PLAIN = '#separator:tab\n#html:false\nWhat is \\(A\\)?\ta < b\nTwo lines\t"He said ""yes"" then no"\n'


def _opened(data: bytes) -> tuple[zipfile.ZipFile, sqlite3.Connection]:
    z = zipfile.ZipFile(io.BytesIO(data))
    db = sqlite3.connect(":memory:")
    db.deserialize(z.read("collection.anki2"))
    db.row_factory = sqlite3.Row
    return z, db


def _pack(*notes: anki.Note, photos: dict[str, bytes] | None = None):
    out = io.BytesIO()
    kept = anki.package(out, notes, (photos or {}).get, NOW)
    return kept, *_opened(out.getvalue())


# -- to Anki --------------------------------------------------------------------------------------


def test_a_side_is_html_and_its_mathematics_mathjax():
    assert anki.side("What is $A$ if $a<b$ & c?") == "What is \\(A\\) if \\(a&lt;b\\) &amp; c?"
    assert anki.side("$$\\int_0^1\nx\\,dx$$") == "\\[\\int_0^1 x\\,dx\\]"  # no line ends inside a formula
    assert anki.side("one\ntwo", "p.png") == 'one<br>two<br><img src="p.png">'
    assert anki.side("$5 and $10") == "$5 and $10"  # money
    assert anki.tag(" Forma di  Jordan ") == "Forma_di_Jordan"


def test_a_card_goes_with_its_photo_its_topic_and_what_is_remembered_of_it():
    known = anki.Note(
        id="aa1",
        deck="Algebra 3",
        front="Q",
        back="A",
        created=NOW - 40 * DAY,
        topic="Forma di Jordan",
        front_photo="p1.png",
        back_photo="gone.png",  # its file is no longer there
        memory=anki.Memory(
            stability=31.52349,
            difficulty=6.2,
            last=NOW - 3 * DAY,
            due=NOW + 28 * DAY,
            reps=3,
            lapses=1,
            answers=[(NOW - 30 * DAY, 3, None), (NOW - 20 * DAY, 1, 10.0), (NOW - 3 * DAY, 3, 17.0)],
        ),
    )
    kept, z, db = _pack(known, anki.Note("bb1", "Statistics", "new", "n", NOW), photos={"p1.png": PNG})
    assert kept == 1 and json.loads(z.read("media")) == {"0": "p1.png"} and z.read("0") == PNG
    col = db.execute("SELECT * FROM col").fetchone()
    decks = {int(k): v["name"] for k, v in json.loads(col["decks"]).items()}
    ask = "SELECT c.*, n.flds, n.tags FROM cards c JOIN notes n ON n.id = c.nid ORDER BY c.id"
    one, other = db.execute(ask)
    assert (decks[one["did"]], decks[other["did"]]) == ("Algebra 3", "Statistics")
    assert one["flds"] == 'Q<br><img src="p1.png">\x1fA' and one["tags"].split() == ["Forma_di_Jordan"]
    # A review: its day counted from the package's day 0, its interval, and FSRS's own two numbers.
    due = datetime.fromtimestamp(col["crt"], UTC) + timedelta(days=one["due"])
    assert (one["type"], one["queue"], due.date()) == (2, 2, (NOW + 28 * DAY).date())
    assert (one["ivl"], one["reps"], one["lapses"]) == (31, 3, 1)
    assert json.loads(one["data"]) == {"s": 31.5235, "d": 6.2}
    assert (other["type"], other["queue"], other["data"]) == (0, 0, "{}")
    log = db.execute("SELECT id, ease, ivl, type FROM revlog WHERE cid = ? ORDER BY id", (one["id"],))
    rows = [tuple(r) for r in log]
    assert [r[1:] for r in rows] == [(3, 0, 0), (1, 10, 1), (3, 17, 1)]
    assert rows[0][0] == int((NOW - 30 * DAY).timestamp() * 1000)


def test_a_second_package_is_the_same_cards():
    """A card's name, its deck's and the note type's stay, so that Anki brings its copies up to date."""
    first, second = (_pack(anki.Note("aa1", "Algebra 3", "Q", back, NOW))[2] for back in ("A", "B"))
    ask = "SELECT n.guid, n.mid, c.did FROM notes n JOIN cards c ON c.nid = n.id"
    assert tuple(first.execute(ask).fetchone()) == tuple(second.execute(ask).fetchone())


# -- from Anki ------------------------------------------------------------------------------------


def test_the_text_anki_exports_is_read_whole():
    assert anki.read_text(EVERYTHING) == [
        ("What is \\(A\\)?", "a < b", "Forma di Jordan"),
        ("Two\nlines", 'He said "yes"\nthen no', ""),
        ("Tab here", "bold and", "groups"),
        ("Real new line", "ok", ""),
    ]
    assert anki.read_text("\ufeff" + PLAIN.replace("\n", "\r\n")) == [
        ("What is \\(A\\)?", "a < b", ""),
        ("Two lines", 'He said "yes" then no', ""),
    ]
    assert anki.read_text("#separator:Semicolon\n#html:false\nQ;A\n") == [("Q", "A", "")]
    assert anki.read_text("Q\tA") is None and anki.read_text("#1 question\tA") is None  # not Anki's


def test_a_sentence_with_gaps_is_a_card_for_each():
    sentence = "The {{c1::rank}} plus the {{c2::nullity::kernel}} is n"
    assert anki.read_text(f"#separator:tab\n#html:true\n{sentence}\tRank-nullity\n") == [
        ("The […] plus the nullity is n", "rank\nRank-nullity", ""),
        ("The rank plus the [kernel] is n", "nullity\nRank-nullity", ""),
    ]


@pytest.fixture
def web(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from cps.web import Config, create_app

    config = Config(store=tmp_path, background=False, sweep_every=None, remind_every=None, clock=lambda: NOW)
    with TestClient(create_app(config)) as client:
        exam = {"s0_name": "Algebra 3", "s0_exam": "2027-01-20"}
        made = client.post("/start", data={"lang": "en", "exams": "1", **exam})
        client.plan = re.search(r"/p/([A-Za-z0-9_-]+)", str(made.url))[1]
        yield client


def test_a_deck_comes_from_anki_and_goes_back(web, tmp_path):
    """Pasted whole, Anki's lines and all (AUDIT 320: its first one was refused); then taken away again."""
    plan = f"/p/{web.plan}"
    long = f"g\tBasic\tD\t{'Q' * 400}\tA\n"
    page = web.post(f"{plan}/cards", data={"course": "Algebra 3", "paste": EVERYTHING + long}).text
    assert "4 cards added. Left out: 1, with a picture alone or too long for a card here." in page
    assert "topic-fold" not in page  # a few cards are all in sight
    kept = cards.of(Store(tmp_path), web.plan)
    assert [(c.front, c.topic) for c in kept] == [
        ("What is \\(A\\)?", "Forma di Jordan"),
        ("Two\nlines", None),
        ("Tab here", "groups"),
        ("Real new line", None),
    ]
    mine = service.load_subscription(tmp_path, web.plan)
    service.answer_card(tmp_path, mine, kept[0].id, "good", now=NOW)
    link = re.search(r'href="([^"]+/cards/anki[^"]*)" download', page)[1].replace("&amp;", "&")
    file = web.get(link)
    assert file.headers["content-disposition"] == 'attachment; filename="Algebra-3.apkg"'
    _z, db = _opened(file.content)
    assert db.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 4
    assert [r[0] for r in db.execute("SELECT type FROM cards ORDER BY type")] == [0, 0, 0, 2]
    assert db.execute("SELECT ease FROM revlog").fetchall()[0][0] == int(cards.GRADES["good"])
    # Every deck, from the page without a course; and a course with no cards says so.
    assert f'href="{plan}/cards/anki" download' in web.get(f"{plan}/cards").text
    assert web.get(f"{plan}/cards/anki").headers["content-disposition"].endswith('"Repetita.apkg"')
    assert web.get(f"{plan}/cards/anki?course=History").status_code == 404
    assert web.get("/p/nobody/cards/anki").status_code == 404


def test_a_text_with_no_words_is_refused_and_a_deck_longer_than_a_paste_is_not(web, tmp_path):
    plan = f"/p/{web.plan}"
    only = '#separator:tab\n#html:true\n<img src="a.png">\t<img src="b.png">\n'
    answer = web.post(f"{plan}/cards", data={"course": "Algebra 3", "paste": only})
    assert answer.status_code == 400 and "words on both sides" in answer.text
    many = "#separator:tab\n#html:false\n" + "".join(f"Q{i}\tA{i}\n" for i in range(300))
    page = web.post(f"{plan}/cards", data={"course": "Algebra 3", "paste": many}).text
    # A long list starts closed, each topic with its count, so that the rest of the page is in reach.
    assert "300 cards added." in page and '<details class="pop-more topic-fold"><summary>300 cards<' in page
    assert len(cards.of(Store(tmp_path), web.plan)) == 300


def test_a_deck_heavy_with_its_style_is_read_and_one_too_long_is_told_so(web):
    """The page's form sends the text as one part, which Starlette stops at 1 MB with an answer in JSON."""

    def send(rows: int, wide: int) -> tuple[int, str]:
        side = f'<span style="{"x" * wide}">Q%d</span>\tA%d\n'
        paste = "#separator:tab\n#html:true\n" + "".join(side % (i, i) for i in range(rows))
        data = {"course": "Algebra 3", "paste": paste}
        answer = web.post(f"/p/{web.plan}/cards", data=data, files={"front_photo": ("", b"")})
        return answer.status_code, answer.text

    status, page = send(1200, 1000)
    assert status == 200 and "1200 cards added." in page
    status, page = send(900, 10)  # with those there, more than a student's cards may be
    assert status == 400 and "at most 2000 cards in all" in page
    status, page = send(9, 1024 * 1024)
    assert status == 400 and "export one deck at a time" in page and "Decks" in page
