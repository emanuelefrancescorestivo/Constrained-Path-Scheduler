"""
The passages of a course's files a question is about (D386, AUDIT 319): long documents, read without a
hidden cut.

What must hold: what the words ask about is found wherever it is in the files, also in another language; a
text given in part says where something is missing, is never longer than its room, and keeps its order; Spark
is told which files are whole, names the one a sentence rests on, and the page says what was read in part.
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
from test_auto_study import _student
from test_made_when_asked import _web
from test_spark_talk import Talker, _events, _me, _talk, _told

from cps import ai, passages, service
from cps.store import Store

RAO = (
    "The Cramér-Rao bound: the variance of an unbiased estimator is at least the inverse of the information."
)
FILLER = "\n\n".join(
    f"Slide {i}. We go on with the course, word{i} and topic{i} are defined, then an example is given."
    for i in range(600)
)
LONG = f"Statistics, lecture notes\n\n{FILLER[:30000]}\n\n{RAO}\n\n{FILLER[30000:]}"


def _add(root, sub, title: str, text: str, *, whole: str = "", week: str = "") -> None:
    with Store(root).connection() as db:
        db.execute(
            "INSERT INTO course_texts (token, course, item, title, week, text, read, whole) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sub.token,
                service.course_key("Algebra 3"),
                title,
                title,
                week,
                text[:12000],
                "2026-10-01",
                whole,
            ),
        )
        if whole:
            columns = {r[1] for r in db.execute("PRAGMA table_info(whole_texts)")}
            row = {"sign": whole, "text": text, "created": "2026-10-01"}
            used = [c for c in row if c in columns]
            db.execute(
                f"INSERT INTO whole_texts ({', '.join(used)}) VALUES ({', '.join('?' * len(used))})",
                [row[c] for c in used],
            )


def test_a_text_is_cut_and_put_together_again():
    cut = passages.split(LONG)
    assert "".join(LONG[p.start : p.end] for p in cut) == LONG
    assert max(p.end - p.start for p in cut) <= 1.5 * passages.PASSAGE
    assert passages.joined(LONG, cut) == LONG.strip()
    solid = "x" * 10_000  # no place to cut
    assert "".join(solid[p.start : p.end] for p in passages.split(solid)) == solid
    assert passages.split("") == [] and passages.ranked("x", []) == []


@pytest.mark.parametrize(
    "question",
    ["What is the Cramér-Rao bound?", "spiegami la varianza minima di uno stimatore (Cramer Rao)", "cramer"],
)
def test_the_passage_is_found_in_the_students_words(question):
    best = passages.ranked(question, ["Another file about rings and ideals.\n\n" * 40, LONG])[0]
    assert best.file == 1 and RAO in LONG[best.start - 200 : best.end + 200]
    kept, whole = passages.fitted(LONG, question, 6000)
    assert not whole and len(kept) <= 6000 and RAO in kept
    assert kept.startswith("Statistics, lecture notes") and passages.SKIPPED in kept
    assert kept.index("Slide 1.") < kept.index(RAO)


def test_what_nobody_wrote_about_finds_nothing_and_a_short_text_is_whole():
    assert passages.ranked("photosynthesis in plants", [LONG]) == []
    assert passages.ranked("go on with the course", [LONG]) == []  # on every slide
    kept, whole = passages.fitted(LONG, "photosynthesis", 5000)
    assert not whole and kept.startswith("Statistics") and "Slide 9." in kept  # its first pages
    assert passages.fitted("Short.", "anything", 5000) == ("Short.", True)


def test_spark_finds_it_past_the_first_pages_and_says_what_it_read_in_part(tmp_path, monkeypatch):
    """AUDIT 319: of a file the words named, Spark was given the first 12,000 characters, without a word."""
    sub, _ = _student(tmp_path)
    _add(tmp_path, sub, "Inference notes", LONG, whole="sign-of-notes")
    talker = Talker("At least that. [[m1]] And more [[m99]].")
    events = _talk(tmp_path, sub, talker, "In the inference notes, what is the Cramér-Rao bound?")
    told = _told(talker)["materials"]
    assert told[0]["title"] == "Inference notes" and RAO in told[0]["text"] and not told[0]["whole"]
    assert sum(len(m["text"]) for m in told) <= service.SPARK_MATERIALS
    assert len({m["id"] for m in told}) == len(told) and all("cut" not in m for m in told)
    assert "Inference notes" in events[-1]["end"]["part"]
    # On the page the mark is the file's name, a mark of no file is nothing, and neither is sent again.
    monkeypatch.setattr(ai, "coach_from_env", lambda: talker)
    with _web(tmp_path) as web:
        got = _events(
            web.post(f"/p/{sub.token}/spark/talk", json={"turns": _me("inference notes: Cramér-Rao?")})
        )
    text = [e for e in got if e["kind"] == "text"][-1]
    assert '<span class="chat-file">Inference notes</span>' in text["html"][0] and "[[" not in text["html"][0]
    assert "[[" not in text["text"] and got[-1]["part"]


def test_a_question_that_names_no_file_finds_the_passage_and_no_more(tmp_path):
    sub, _ = _student(tmp_path)
    _add(tmp_path, sub, "Week 9 slides", LONG, whole="sign-of-slides")
    talker = Talker("x")
    events = _talk(tmp_path, sub, talker, "Explain the Cramér-Rao bound and its variance")
    told = _told(talker)["materials"]
    found = next(m for m in told if m["title"] == "Week 9 slides")
    assert RAO in found["text"] and len(found["text"]) <= service.SPARK_FOUND + 100 and not found["whole"]
    assert "part" not in events[-1]["end"]  # nothing the student named was cut
    _talk(tmp_path, sub, talker, "Hi, how are you?")
    assert not any(m["title"] == "Week 9 slides" for m in _told(talker)["materials"])


def test_somebody_elses_files_are_never_searched(tmp_path):
    sub, _ = _student(tmp_path)
    other, _ = _student(tmp_path)
    _add(tmp_path, other, "Private notes", LONG, whole="sign-of-other")
    talker = Talker("x")
    _talk(tmp_path, sub, talker, "Explain the Cramér-Rao bound and its variance")
    assert not any(m["title"] == "Private notes" for m in _told(talker)["materials"])
