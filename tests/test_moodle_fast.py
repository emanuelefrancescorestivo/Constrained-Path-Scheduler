"""
Moodle without copying and pasting, and fast (DECISIONS.md D211). The owner, after D209: "it's
taking ages to plan this", "it takes time to copy and paste everything", "all the links from
all courses".

What must hold: the key finds the student's courses on Moodle (`core_enrol_get_users_courses`)
and links each plan course to the one whose name holds its words, the closest when several do,
none when two are as close, never over a course already linked; the rest are chosen from the
list, not pasted; the key may come first, with the Moodle's address. A course is read in two
goes: a plan from its sections and files' names at once, the files still to read counted; then
the files, several at a time, the progress kept on the plan for every page to show, a refusal
kept in its place, a reading that stopped moving shown as stopped; the pages follow it, and
"Plan all my courses" plans every linked course in one tap. A PDF is read for its first pages
only when quick.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_program import pdf

from cps import notefiles, pdftext, service, showcase, studyplan
from cps.web import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 10, 7, 8, 0, tzinfo=UTC)  # the sample semester's second teaching week
SITE = showcase.DEMO_MOODLE
KEY = showcase.DEMO_KEY


def _plan(root: Path, courses: tuple[str, ...] = ("Algebra 3", "Analysis 3")) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec(c, None, familiarity=3) for c in courses],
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


def _app(root: Path, **extra) -> TestClient:
    config = Config(
        store=root,
        clock=lambda: NOW,
        background=False,
        sweep_every=None,
        remind_every=None,
        moodle_call=showcase.demo_moodle_call,
        fetch_file=showcase.demo_fetch_file,
        **extra,
    )
    return TestClient(create_app(config))


def test_plan_courses_are_matched_to_moodle_s_by_the_words_of_their_names():
    moodle = [
        (1, "Algebra 1 · 2025–26 ALG1"),
        (3, "Algebra 3 · 2026–27 ALG3"),
        (4, "Algebra · 2026–27"),
        (5, "Analisi Matematica II (2026/27)"),
        (6, "Statistics A"),
        (7, "Statistics B"),
        (8, "Introduction à la Probabilité"),
    ]
    plan = ["Algebra", "Algebra 3", "Analisi matematica 2", "Statistics", "Introduction Probabilité"]
    plan.append("Optics")
    found = studyplan.match_courses(plan, moodle)
    # The most specific first: "Algebra 3" takes its own, "Algebra" the one left closest.
    assert found["Algebra 3"] == 3 and found["Algebra"] == 4
    assert found["Analisi matematica 2"] == 5  # a Roman numeral is its number, case and accents folded
    assert found["Introduction Probabilité"] == 8  # small words left out
    assert "Statistics" not in found  # two as close: the student chooses
    assert "Optics" not in found  # none
    assert studyplan.name_words("Analisi Matematica II") == {"analisi", "matematica", "2"}


def test_the_key_finds_the_courses_and_links_the_ones_with_the_same_name(tmp_path):
    sub = _plan(tmp_path)
    algebra = service.topic_courses(sub).index("Algebra 3")
    analysis = service.topic_courses(sub).index("Analysis 3")
    # No Moodle known and none typed: the key cannot be checked.
    with pytest.raises(service.InvalidInput, match="Type your Moodle's address"):
        service.connect_moodle_key(sub, KEY, call=showcase.demo_moodle_call, now=NOW)
    # A course linked by hand to another number stays as it is.
    sub = service.link_moodle_course(sub, algebra, {"address": f"{SITE}/course/view.php?id=9999"})
    sub = service.connect_moodle_key(
        sub, KEY, call=showcase.demo_moodle_call, now=NOW, site_text="https://moodle.example.edu/my/"
    )
    kept = sub.options["moodle_key"]
    assert kept["user"] == showcase.DEMO_USER and kept["lists"]
    listed = service.moodle_list(sub)
    assert len(listed) == 6 and {"id", "name", "short"} == set(listed[0])
    linked = sub.options["moodle_courses"]
    assert linked[service.course_key("Algebra 3")]["id"] == 9999  # not taken over
    assert linked[service.course_key("Analysis 3")] == {"site": SITE, "id": 4023, "found": True}
    # Another chosen from the list, not pasted; one not in the list is refused.
    sub = service.link_moodle_course(sub, algebra, {"moodle_id": "4021"})
    assert sub.options["moodle_courses"][service.course_key("Algebra 3")] == {"site": SITE, "id": 4021}
    with pytest.raises(service.InvalidInput):
        service.link_moodle_course(sub, analysis, {"moodle_id": "12345"})


def test_hidden_courses_are_left_out_and_a_moodle_without_the_list_still_takes_the_key(tmp_path):
    sub = _plan(tmp_path)
    answers = {
        "core_webservice_get_site_info": {
            "sitename": "U",
            "userid": 3,
            "functions": [{"name": "core_course_get_contents"}, {"name": "core_enrol_get_users_courses"}],
        },
        "core_enrol_get_users_courses": [
            {"id": 1, "fullname": "  Algebra   3 ", "shortname": "A3", "visible": 1},
            {"id": 2, "fullname": "Analysis 3", "shortname": "AN3", "visible": 0},
            {"id": "x", "fullname": "Broken"},
            {"id": 4, "fullname": ""},
            # AUDIT 181: Moodle sends names as HTML; the page showed "Ethics &amp; Philo".
            {"id": 5, "fullname": "Ethics &amp; Philosophy of AI", "shortname": "E&amp;P", "visible": 1},
        ],
    }
    asked = []

    def call(site, key, function, params=None):
        asked.append((function, params))
        return answers[function]

    found = service.connect_moodle_key(sub, KEY, call=call, now=NOW, site_text="moodle.u.example")
    # AUDIT 290: with the site's filters on, as Moodle's own app asks; off, a name comes in every language.
    assert asked[-1] == ("core_enrol_get_users_courses", {"userid": 3, "moodlewssettingfilter": 1})
    assert service.moodle_list(found) == [
        {"id": 1, "name": "Algebra 3", "short": "A3"},
        {"id": 5, "name": "Ethics & Philosophy of AI", "short": "E&P"},
    ]
    # D254: a course on Moodle linked to none of the plan's is named on the guide, not dropped.
    assert [c["name"] for c in service.moodle_guide_view(found)["outside"]] == ["Ethics & Philosophy of AI"]
    # A list kept before the fix reads as text too.
    old = {**found.options["moodle_list"], "courses": [{"id": 5, "name": "Ethics &amp; Philo", "short": ""}]}
    assert service.moodle_list(replace(found, options={**found.options, "moodle_list": old}))[0]["name"] == (
        "Ethics & Philo"
    )
    assert service.course_key("Analysis 3") not in found.options["moodle_courses"]  # hidden on Moodle
    # A Moodle whose mobile service does not list courses: the key is kept, the list is not read.
    answers["core_webservice_get_site_info"]["functions"] = [{"name": "core_course_get_contents"}]
    asked.clear()
    kept = service.connect_moodle_key(sub, KEY, call=call, now=NOW, site_text="moodle.u.example")
    assert service.moodle_key_view(kept)["linked"] and not kept.options["moodle_key"]["lists"]
    assert [f for f, _p in asked] == ["core_webservice_get_site_info"] and not service.moodle_list(kept)


def test_a_moodle_s_courses_are_named_as_its_pages_name_them_and_the_latest_are_kept(tmp_path):
    """AUDIT 290: a site and its courses as a web service names them, HTML codes and two languages at once;
    and a student whom their university put in more courses than are kept."""
    sub = _plan(tmp_path)
    courses = [
        {"id": 1, "fullname": "{mlang en}Algebra 3{mlang}{mlang fr}Algèbre 3{mlang}", "startdate": 90},
        {"id": 2, "fullname": "{mlang fr}Analyse 3{mlang}{mlang en}Analysis 3{mlang}", "startdate": 91},
        *({"id": 100 + n, "fullname": f"A community {n}", "startdate": n} for n in range(85)),
    ]
    answers = {
        "core_webservice_get_site_info": {
            "sitename": "Moodle · Sciences &amp; Lettres",
            "userid": 3,
            "functions": [{"name": "core_course_get_contents"}, {"name": "core_enrol_get_users_courses"}],
        },
        "core_enrol_get_users_courses": courses,
    }
    found = service.connect_moodle_key(
        sub, KEY, call=lambda _site, _key, function, _params=None: answers[function], now=NOW, site_text=SITE
    )
    assert found.options["moodle_key"]["name"] == "Moodle · Sciences & Lettres"
    linked = found.options["moodle_courses"]
    assert linked[service.course_key("Algebra 3")]["id"] == 1  # by its name in the student's language
    assert linked[service.course_key("Analysis 3")]["id"] == 2
    kept = service.moodle_list(found)
    assert len(kept) == service.MOODLE_LIST_MOST == 80
    # The oldest seven are left out, not the last of the alphabet.
    assert {c["id"] for c in kept} == {1, 2, *range(107, 185)}
    assert [c["name"] for c in kept] == sorted((c["name"] for c in kept), key=str.casefold)


def test_a_course_written_in_two_languages_is_asked_again_as_its_page_shows_it(tmp_path):
    """AUDIT 290: with Moodle's own filter a text has a tag for each language and a name, which keeps no tags,
    has them all in a row: asked again with the filters on, once, and only where a course is written so."""
    sub = service.connect_moodle_key(
        _plan(tmp_path), KEY, call=showcase.demo_moodle_call, now=NOW, site_text=SITE
    )
    algebra = service.topic_courses(sub).index("Algebra 3")
    asked = []

    def call(site, key, function, params=None):
        assert function == "core_course_get_contents"
        asked.append(params)
        one = "moodlewssettingfilter" in params
        both = '<span lang="en" class="multilang">Notes</span><span lang="fr" class="multilang">Cours</span>'
        page = f"{SITE}/mod/resource/view.php?id=7"
        file = {"type": "file", "filename": "w3.md", "filesize": 900}
        file |= {"fileurl": f"{SITE}/webservice/pluginfile.php/7/mod_resource/content/0/w3.md"}
        lecture = {"id": 7, "modname": "resource", "url": page, "contents": [file]}
        lecture |= {"name": "Lecture 3: Rings" if one else "Lecture 3: RingsCours 3 : Anneaux"}
        section = {"id": 1, "section": 1, "name": "Week 3" if one else "Week 3Semaine 3"}
        return [{**section, "summary": "Notes" if one else both, "modules": [lecture]}]

    read, _summary = service.read_moodle_course(
        tmp_path,
        sub,
        algebra,
        call=call,
        fetch=lambda _url, limit: b"# Rings\n\nSome text.",
        now=NOW,
        ai=False,
    )
    number = sub.options["moodle_courses"][service.course_key("Algebra 3")]["id"]
    assert asked == [{"courseid": number}, {"courseid": number, "moodlewssettingfilter": 1}]
    kept = read.options["materials"][service.course_key("Algebra 3")]
    assert [m["title"] for m in kept if m.get("source")] == ["Lecture 3: Rings"]
    # A course in one language is asked once.
    asked.clear()
    plain = [{"id": 1, "section": 1, "name": "Week 3", "summary": "Notes", "modules": []}]
    with pytest.raises(service.InvalidInput):
        service.read_moodle_course(
            tmp_path, sub, algebra, call=lambda *_a: asked.append(1) or plain, fetch=None, now=NOW, ai=False
        )
    assert asked == [1]


def test_a_course_is_planned_from_its_files_names_at_once_then_from_their_text(tmp_path, monkeypatch):
    sub = _plan(tmp_path)
    sub = service.connect_moodle_key(sub, KEY, call=showcase.demo_moodle_call, now=NOW, site_text=SITE)
    service.save_subscription(tmp_path, sub)
    algebra = service.topic_courses(sub).index("Algebra 3")
    fetched = []

    def fetch(url, *, limit):
        fetched.append(url)
        return showcase.demo_fetch_file(url, limit=limit)

    # The first go: one call to Moodle, no file fetched, the plan from the names.
    summary = service.plan_moodle_course(
        tmp_path, sub.token, algebra, call=showcase.demo_moodle_call, now=NOW
    )
    assert summary["by"] == "names" and summary["pending"] == 26 and not fetched
    sub = service.load_subscription(tmp_path, sub.token)
    plan = service.study_plan_view(sub, algebra, NOW, store=tmp_path)
    assert plan["by_names"] and plan["pending"] == 26 and plan["weeks"]
    assert plan["weeks"][0]["topics"][0]["title"].startswith("Lecture 1 · ")
    assert plan["reading"] == {
        "error": "",
        "done": 0,
        "total": 26,
        "stopped": False,
        "percent": 0,
        "queued": False,
    }
    readings = service.moodle_readings(tmp_path, sub, NOW)
    assert readings["reading"] and readings["courses"][0]["said"] == "0 of 26 files read"
    # The second go: the files, a few at a time, the progress kept on the plan as they come.
    # Each progress written, as written: every three files read, then gone once the plan is made.
    # (Recorded where it is kept, not seen from a download: the made-up files come at once, and
    # a download may finish before any progress is written, as it did on a CI runner.)
    kept = []
    keep = service._set_reading

    def recorded(store, token, key, state):
        kept.append(state and (state.get("done"), state.get("total")))
        keep(store, token, key, state)

    monkeypatch.setattr(service, "_set_reading", recorded)
    done = service.read_moodle_files(
        tmp_path, sub.token, algebra, call=showcase.demo_moodle_call, fetch=fetch, clock=lambda: NOW
    )
    assert done["by"] == "rules" and done["files"] == 26 and done["pending"] == 0
    assert len(fetched) == 26
    assert kept == [(n, 26) for n in range(0, 26, 3)] + [(26, 26), None]  # 0: started, no longer waiting
    sub = service.load_subscription(tmp_path, sub.token)
    plan = service.study_plan_view(sub, algebra, NOW, store=tmp_path)
    assert not plan["by_names"] and plan["files"] == 26 and plan["reading"] is None
    after = service.moodle_readings(tmp_path, sub, NOW)
    assert (after["courses"], after["reading"]) == ([], False)
    assert len(service.course_texts(tmp_path, sub, "Algebra 3")) == 26


def test_an_edit_made_while_reading_stays_and_a_refusal_or_a_stop_is_said(tmp_path):
    sub = _plan(tmp_path)
    sub = service.connect_moodle_key(sub, KEY, call=showcase.demo_moodle_call, now=NOW, site_text=SITE)
    service.save_subscription(tmp_path, sub)
    algebra = service.topic_courses(sub).index("Algebra 3")
    service.plan_moodle_course(tmp_path, sub.token, algebra, call=showcase.demo_moodle_call, now=NOW)

    def fetch(url, *, limit):  # the student changes their language while the files are read
        if url.endswith("lecture-01.md?token=" + KEY):
            service.update_subscription(
                tmp_path, sub.token, lambda current: service.set_language(current, "it", now=NOW)
            )
        return showcase.demo_fetch_file(url, limit=limit)

    service.read_moodle_files(
        tmp_path, sub.token, algebra, call=showcase.demo_moodle_call, fetch=fetch, clock=lambda: NOW
    )
    assert service.language_of(service.load_subscription(tmp_path, sub.token)) == "it"

    # Moodle says no on the second go: the refusal is kept where the progress was.
    def refuse(site, key, function, params=None):
        raise service.MoodleError("Invalid token", "invalidtoken")

    assert service.read_moodle_files(tmp_path, sub.token, algebra, call=refuse, clock=lambda: NOW) is None
    sub = service.load_subscription(tmp_path, sub.token)
    state = service.moodle_reading(tmp_path, sub, "Algebra 3", NOW)
    assert state["error"].startswith("Moodle did not accept this key")
    assert not service.moodle_readings(tmp_path, sub, NOW)["reading"]
    # A reading that has not moved for ten minutes (the server restarted) is stopped.
    stale = (NOW - service.MOODLE_STALE - timedelta(seconds=1)).isoformat()
    service._set_reading(
        tmp_path, sub.token, service.course_key("Algebra 3"), {"done": 3, "total": 26, "at": stale}
    )
    assert service.moodle_reading(tmp_path, sub, "Algebra 3", NOW)["stopped"]
    with service.use("en"):
        said = service.moodle_readings(tmp_path, sub, NOW)["courses"][0]["said"]
    assert said == "The reading stopped: read it again."


def test_the_pages_show_the_reading_and_plan_every_course_in_one_tap(tmp_path):
    sub = _plan(tmp_path)
    token = sub.token
    algebra = service.topic_courses(sub).index("Algebra 3")
    analysis = service.topic_courses(sub).index("Analysis 3")
    with _app(tmp_path) as web:
        web.post(f"/p/{token}/moodle/key", data={"key": KEY, "site": SITE, "back": "guide"})
        # A course page reading its files: the plan from the names, the meter and its words.
        service.plan_moodle_course(tmp_path, token, analysis, call=showcase.demo_moodle_call, now=NOW)
        page = unescape(web.get(f"/p/{token}/courses/{analysis}").text)
        assert f'data-reading="/p/{token}/moodle/reading"' in page
        # Six weeks of lecture notes, five exercise sheets and a past paper.
        assert "0 of 12 files read" in page and "from the names of 12 files on Moodle" in page
        assert "while their text is read" in page
        state = web.get(f"/p/{token}/moodle/reading").json()
        assert state["reading"] and state["courses"][0]["index"] == analysis
        assert web.get("/p/nope/moodle/reading").status_code == 404
        guide = unescape(web.get(f"/p/{token}/guide/moodle").text)
        assert 'data-reading-course="' in guide and "See how far it is" in guide
        # "Plan all my courses": the one being read is left to its reading, the other planned.
        web.post(f"/p/{token}/moodle/read-all")
        sub = service.load_subscription(tmp_path, token)
        assert (
            service.study_plan_view(sub, algebra, NOW, store=tmp_path)["files"] == 26
        )  # its weeks and a past paper
        assert service.study_plan_view(sub, analysis, NOW, store=tmp_path)["by_names"]
        # A course not linked is chosen from the list on its page.
        web.post(f"/p/{token}/courses/{analysis}/moodle", data={"action": "unlink"})
        page = unescape(web.get(f"/p/{token}/courses/{analysis}").text)
        assert 'name="moodle_id"' in page and "Analysis 3 · 2026–27" in page
        chosen = web.post(
            f"/p/{token}/courses/{analysis}/moodle",
            data={"moodle_id": "4023", "back": "guide"},
            follow_redirects=False,
        )
        assert chosen.headers["location"] == f"/p/{token}/guide/moodle#step-link"
        found = web.post(f"/p/{token}/moodle/find", follow_redirects=False)
        assert found.headers["location"] == f"/p/{token}/guide/moodle#step-link"
        # Moodle's own words for its pages, in each language: the dictionary's entry, never its
        # method (`kw.keys` in a template is dict.keys, which a browser check caught). They are
        # where the key is asked for, so it is forgotten first (D333).
        service.update_subscription(tmp_path, token, service.forget_moodle_key)
        for lang, keys in (
            ("en", "Security keys"),
            ("fr", "Clefs de sécurité"),
            ("it", "Chiave di sicurezza"),
        ):
            service.update_subscription(
                tmp_path, token, lambda c, lang=lang: service.set_language(c, lang, now=NOW)
            )
            for path in ("guide/moodle", "connections", f"courses/{analysis}"):
                page = unescape(web.get(f"/p/{token}/{path}").text)
                assert "built-in method" not in page, path
            assert keys in unescape(web.get(f"/p/{token}/guide/moodle").text)


def test_a_course_s_file_is_read_to_its_end_and_no_further_than_asked():
    """D360: a semester's notes in one PDF, read once for the class; before, its first 48,000 characters."""
    pytest.importorskip("pypdf")
    line = "Page {p}, line {n}: a sentence of the course's notes."
    data = pdf([[line.format(p=p, n=n) for n in range(40)] for p in range(90)])
    notes = notefiles.text("notes.pdf", data)  # a student's own, for cards: with the layout's reading
    quick = notefiles.text("notes.pdf", data, quick=True)
    assert not notes.cut and notes.read == 90  # D372: whole too
    assert (quick.parts, quick.read, quick.cut) == (
        90,
        90,
        False,
    )  # more than the 80 pages read of a syllabus
    assert quick.text.startswith("Page 0, line 0") and "Page 89, line 39" in quick.text
    some = notefiles.text("notes.pdf", data, quick=True, most=5_000)
    assert some.read < 5 and len(some.text) <= 5_000
    assert pdftext.text(data, most=100).read == 1  # pages after the limit are not even read
    many = pdf([[f"Slide {p}"] for p in range(notefiles.QUICK_PAGES + 5)])
    assert notefiles.text("slides.pdf", many, quick=True).read == notefiles.QUICK_PAGES
