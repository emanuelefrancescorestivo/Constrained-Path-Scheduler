"""
The card of the day, and the one for who comes back (DECISIONS.md D425). The owner: "I would like us to think
of more daily or seasonal study challenges with rewards", then yes to the first two of ten ideas.

What must hold: no card before the first Monday of a student's new semester, none on a day the plan leaves
free, and none of a course whose exam is over; a card is one of the trials that student can do, not one of the
last three, the same on every device, and can be changed once; twelve in a month complete a deck and bring the
thirteenth, in gold, and a deck of a month gone by is finished by the cards after; it is taken by doing its
trial, a round, a blank page or a session of Focus, and a session thrown away takes it back; who comes back
after four days finds theirs, once a month, with a gift.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from html import unescape

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_auto_study import NOW, _student
from test_class_rounds import _web, _written

from cps import cards, daycards, service
from cps.store import Store
from cps.web import Config, create_app, monthsky

COURSE = "Algebra 3"
DAY = NOW.date()


@pytest.fixture(autouse=True)
def _since(monkeypatch):
    """The semester of the sample calendars is the one the card begins with."""
    monkeypatch.setattr(service, "CARD_SINCE", date(2026, 9, 28))


def _deck(root, sub, n: int = 12, week: str = "2026-09-28") -> None:
    rows = [(f"Question {i}?", f"Answer {i}") for i in range(n)]
    cards.add(Store(root), sub.token, COURSE, rows, NOW, week=week)


def _lecture_asked(root, sub) -> None:
    """A lecture's questions, as a classmate had them written."""
    _written(root, sub)
    with Store(root).connection() as db:  # under the lecture's own key, where the games look
        db.execute("UPDATE file_games SET key = substr(key, 2)")


def _turned(root, sub, kind: str, now: datetime = NOW) -> service.Subscription:
    """Today's card, turned on a given trial: as if the day had dealt it."""
    can = service._card_choices(root, sub, now)
    card = {"day": now.date().isoformat(), "kind": kind, **can[kind]}
    return service.replace(sub, options={**sub.options, "deck": {**service._deck(sub), "today": card}})


# -- which card, and which deck ----------------------------------------------------------------------------


def test_a_trial_is_not_dealt_again_soon_and_is_the_same_everywhere():
    lately: list[str] = []
    for day in range(200):
        kind = daycards.dealt(daycards.DEALT, lately, f"plan|{day}")
        assert kind == daycards.dealt(daycards.DEALT, lately, f"plan|{day}")
        assert kind not in lately[-daycards.LATELY :] and kind != "back"
        lately.append(kind)
    assert set(lately) == set(daycards.DEALT)  # every one comes
    for day in range(20):  # of two that can be done, the one not done last
        assert daycards.dealt(["clean", "blank"], ["mix", "blank"], str(day)) == "clean"
    assert daycards.dealt(["clean"], ["clean"], "x") == "clean"  # the only one there is
    assert daycards.dealt([], [], "x") is None


def test_twelve_cards_complete_a_deck_and_the_next_finish_one_left_begun():
    months: dict = {"2027-02": [["2027-02-03", "mix"]] * 7}
    for n in range(1, 13):
        months, to = daycards.taken(months, date(2027, 3, n), "sure")
        assert to == "2027-03" and len(months[to]) == n
    for n in range(8, 13):  # March is complete: February, begun, is finished in March
        months, to = daycards.taken(months, date(2027, 3, 20), "clean")
        assert to == "2027-02" and len(months[to]) == n
    months, to = daycards.taken(months, date(2027, 3, 25), "clean")
    assert to == "2027-03" and len(months[to]) == daycards.OF_A_DECK  # nothing left to finish
    assert daycards.filling({"2026-12": []}, date(2027, 3, 1)) == "2027-03"  # none was begun in December


def test_the_card_begins_with_the_semester_after_the_exams():
    mondays = {date(2027, 1, 4) + timedelta(weeks=n) for n in range(30)} - {date(2027, 1, 25)}
    exams = {date(2027, 1, 19), date(2027, 1, 28)}

    def begins(until, *, teaching=mondays, exams=exams, fresh=False, always=False, since=date(2027, 1, 11)):
        return daycards.first_monday(since, until, teaching, exams, fresh=fresh, always=always)

    # The Monday after the last exam, when there is teaching: not before, whenever it is asked.
    assert begins(date(2027, 1, 31)) is None
    assert begins(date(2027, 2, 1)) == begins(date(2027, 5, 1)) == date(2027, 2, 1)
    # A week without classes begins no semester; nor does one before the exams of a plan begun in autumn.
    late = {m for m in mondays if m >= date(2027, 2, 15)}
    assert begins(date(2027, 5, 1), teaching=late) == date(2027, 2, 15)
    assert begins(date(2027, 5, 1), exams={date(2027, 6, 10)}) is None
    assert begins(date(2027, 5, 1), exams=set()) is None
    # A plan begun with the semester has it from its first Monday; one with no timetable, by its exams alone.
    assert begins(date(2027, 3, 1), exams={date(2027, 6, 10)}, fresh=True) == date(2027, 1, 11)
    assert begins(date(2027, 3, 1), teaching=set(), always=True) == date(2027, 2, 1)
    assert begins(date(2027, 3, 1), since=date(2027, 2, 9), fresh=True) == date(2027, 2, 15)


# -- what Today shows --------------------------------------------------------------------------------------


def test_no_card_before_it_begins_nor_on_a_free_day(tmp_path, monkeypatch):
    sub, _algebra = _student(tmp_path)
    assert service.card_from(sub, NOW) == date(2026, 10, 5)
    assert service.card_today(sub, NOW - timedelta(days=4)) is None  # the Saturday before
    shown = service.card_today(sub, NOW)
    assert (shown["turned"], shown["done"], shown["count"], shown["of"]) == (False, False, 0, 12)
    assert shown["month"] == "October 2026" and "kind" not in shown  # covered: nothing is told of it
    plan = service.PlanReport.from_dict(sub.plan)
    busy = {x.start[:10] for x in plan.sessions}
    free = next(d for d in (DAY + timedelta(days=n) for n in range(1, 60)) if d.isoformat() not in busy)
    assert service.card_today(sub, datetime(free.year, free.month, free.day, 9, tzinfo=UTC)) is None
    monkeypatch.undo()  # the exams of the winter it was made in have none
    assert service.card_from(sub, datetime(2026, 12, 20, tzinfo=UTC)) is None


def test_it_waits_for_the_end_of_the_exams_of_a_plan_made_before(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "CARD_SINCE", date(2027, 1, 11))
    sub, _algebra = _student(tmp_path)
    exams = sorted(x.exam[:10] for x in service.PlanReport.from_dict(sub.plan).subjects)
    assert exams == ["2027-01-26", "2027-01-28"]
    for day in (date(2027, 1, 12), date(2027, 1, 27), date(2027, 2, 20)):
        # Its calendar ends with the exams: no class has come yet, so no semester has begun.
        assert service.card_from(sub, datetime(day.year, day.month, day.day, 9, tzinfo=UTC)) is None
    assert service.card_today(sub, datetime(2027, 1, 20, 9, tzinfo=UTC)) is None


def test_it_is_turned_once_and_changed_once(tmp_path):
    sub, _algebra = _student(tmp_path)
    _lecture_asked(tmp_path, sub)
    _deck(tmp_path, sub)
    with pytest.raises(service.InvalidInput):
        service.turn_card(tmp_path, sub, NOW - timedelta(days=4))
    turned = service.turn_card(tmp_path, sub, NOW)
    card = service.card_today(turned, NOW)
    assert card["turned"] and card["kind"] in daycards.DEALT and card["name"] and card["swaps"]
    assert service.turn_card(tmp_path, turned, NOW) is turned  # a second tap
    assert service.turn_card(tmp_path, sub, NOW).options["deck"] == turned.options["deck"]  # another device
    other = service.turn_card(tmp_path, turned, NOW, swap=True)
    assert service.card_today(other, NOW)["kind"] != card["kind"]
    assert not service.card_today(other, NOW)["swaps"]
    assert service.turn_card(tmp_path, other, NOW, swap=True) is other
    assert len(other.options["deck"]["lately"]) == 2
    # Tomorrow it is covered again, and the trial not done left nothing behind.
    after = service.card_today(other, NOW + timedelta(days=1))
    assert after is None or (not after["turned"] and after["count"] == 0)


def test_only_what_the_student_can_do_is_dealt(tmp_path):
    sub, _algebra = _student(tmp_path, ai_on=False)
    bare = service._card_choices(tmp_path, sub, NOW)
    assert set(bare) == {"blank", "clean"}  # no question written, no card, no yes to AI
    _deck(tmp_path, sub)
    own = service._card_choices(tmp_path, sub, NOW)
    assert set(own) == {"blank", "clean", "sure", "back", "faint"}  # one course alone is no mix
    _lecture_asked(tmp_path, sub)
    assert set(service._card_choices(tmp_path, service.set_ai(sub, True), NOW)) >= {"explain", "sure", "back"}
    # Once its exam is over a course is asked about no more.
    later = datetime(2027, 1, 27, 9, tzinfo=UTC)
    assert COURSE not in service._courses_on(sub, later.date()).values()
    assert not {"sure", "back", "faint"} & set(service._card_choices(tmp_path, sub, later))


# -- the trials, done ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("kind", "asks"), [("sure", 5), ("back", 4), ("faint", 5)])
def test_a_round_asks_what_its_card_says(tmp_path, kind, asks):
    sub, _algebra = _student(tmp_path)
    _lecture_asked(tmp_path, sub)
    _deck(tmp_path, sub)
    sub = _turned(tmp_path, sub, kind)
    view = service.card_play(tmp_path, sub, NOW)
    assert len(view["rounds"]) == len(set(view["keys"])) == asks
    assert view["sure"] is (kind == "sure") and {r["course"] for r in view["rounds"]} == {COURSE}
    if kind == "sure":
        assert {r["kind"] for r in view["rounds"]} == {"truth"}
    done, told = service.card_done(sub, {kind}, NOW)
    assert told == {"count": 1, "of": 12, "month": "October 2026", "gold": False}
    assert service.card_play(tmp_path, done, NOW) is None  # done: its round is closed
    assert service.card_done(done, {kind}, NOW) == (done, None)
    assert service.card_done(sub, {"clean"}, NOW) == (sub, None)  # another trial is not this one
    shown = service.card_today(done, NOW)
    assert shown["done"] and shown["count"] == 1 and not shown["swaps"]


def test_a_cold_start_asks_of_a_lecture_to_come(tmp_path, monkeypatch):
    sub, _algebra = _student(tmp_path)
    _lecture_asked(tmp_path, sub)
    assert "cold" not in service._card_choices(tmp_path, sub, NOW)
    real = service._game_lectures

    def to_come(*args):
        return [{**x, "week": "2026-10-19"} for x in real(*args)]

    monkeypatch.setattr(service, "_game_lectures", to_come)
    can = service._card_choices(tmp_path, sub, NOW)
    assert can["cold"]["courses"] == [COURSE] and can["cold"]["on"].startswith(f"{COURSE} · ")
    assert "back" not in can  # what was not taught yet is asked by this card alone
    view = service.card_play(tmp_path, _turned(tmp_path, sub, "cold"), NOW)
    assert len(view["rounds"]) == 3 and len({r["from"] for r in view["rounds"]}) == 1


def test_all_mixed_up_takes_from_several_courses(tmp_path):
    sub, _algebra = _student(tmp_path)
    for course in ("Algebra 3", "Analysis 3"):
        rows = [(f"{course} question {i}?", f"{course} answer {i}") for i in range(9)]
        cards.add(Store(tmp_path), sub.token, course, rows, NOW)
    view = service.card_play(tmp_path, _turned(tmp_path, sub, "mix"), NOW)
    asked = [r["course"] for r in view["rounds"]]
    assert sorted(set(asked)) == ["Algebra 3", "Analysis 3"] and len(asked) == 6
    assert asked.count("Algebra 3") == 3


def test_a_blank_page_says_afterwards_what_there_was_to_remember(tmp_path):
    sub, _algebra = _student(tmp_path)
    sub = _turned(tmp_path, sub, "blank")
    view = service.card_play(tmp_path, sub, NOW)
    assert view["seconds"] == 180 and view["rounds"] == [] and view["on"]
    assert view["covers"] or view["files"]


def _session(root, sub, minutes: int, *, left: int = 0, explain: bool = False) -> service.Subscription:
    sub = service.start_focus(sub, COURSE, goal=25, ritual=True, now=NOW)
    sub = service.begin_focus(sub, explain=explain, now=NOW)
    end = NOW + timedelta(minutes=minutes)
    for minute in range(1, minutes):
        sub = service.focus_beat(sub, now=NOW + timedelta(minutes=minute))
    focus = {**sub.options["focus"], "interruptions": left}
    sub = service.replace(sub, options={**sub.options, "focus": focus})
    return service.keep_finished_session(root, service.finish_focus(sub, now=end), end)


def test_twenty_five_minutes_without_leaving_are_one(tmp_path):
    sub, _algebra = _student(tmp_path)
    sub = _turned(tmp_path, sub, "clean")
    assert not service.card_today(_session(tmp_path, sub, 20), NOW)["done"]
    assert not service.card_today(_session(tmp_path, sub, 25, left=1), NOW)["done"]
    done = _session(tmp_path, sub, 26)
    assert service.card_today(done, NOW)["done"]
    # A session thrown away takes its card with it; one thrown away later does not.
    post = done.options["focus_draft"]["post"]
    undone, _post = service.drop_session(tmp_path, done, post, "", NOW)
    card = service.card_today(undone, NOW)
    assert card["turned"] and not card["done"] and card["count"] == 0
    assert service._card_untaken(done, "2026-10-07T20:00:00+00:00") is done


def test_an_explanation_given_is_one_and_one_let_go_is_not(tmp_path):
    sub, _algebra = _student(tmp_path)
    ended = _session(tmp_path, _turned(tmp_path, sub, "explain"), 26, explain=True)
    assert not service.card_today(ended, NOW)["done"]  # the session is not the trial: explaining it is
    assert not service.card_today(service.explaining_over(ended, False, NOW), NOW)["done"]
    assert service.card_today(service.explaining_over(ended, True, NOW), NOW)["done"]


def test_the_twelfth_card_brings_the_thirteenth(tmp_path):
    sub, _algebra = _student(tmp_path)
    _deck(tmp_path, sub)
    kept = {"months": {"2026-10": [[f"2026-10-{n:02}", "sure"] for n in range(1, 12)]}}
    sub = service.replace(sub, options={**sub.options, "deck": kept})
    done, told = service.card_done(_turned(tmp_path, sub, "sure"), {"sure"}, NOW)
    assert told["gold"] and told["count"] == 12 and service.card_today(done, NOW)["gold"]
    view = service.deck_view(done, NOW)
    (month,) = view["months"]
    assert month["gold"] and month["now"] and month["number"] == 10 and len(month["cards"]) == 12
    # The day after, a card more is taken, and no second gold.
    tomorrow = NOW + timedelta(days=1)
    more, told = service.card_done(_turned(tmp_path, done, "sure", tomorrow), {"sure"}, tomorrow)
    assert told == {"count": 12, "of": 12, "month": "October 2026", "gold": False}
    assert len(service.deck_view(more, tomorrow)["months"][0]["cards"]) == 12


# -- who comes back ----------------------------------------------------------------------------------------


def test_who_comes_back_finds_a_card_of_theirs_once_a_month(tmp_path):
    sub, _algebra = _student(tmp_path)
    _deck(tmp_path, sub)
    later = datetime(2026, 10, 20, 8, tzinfo=UTC)
    assert not service.comes_back(sub, later)  # never opened: nothing to come back to

    def opened(at: datetime) -> service.Subscription:
        service.mark_seen(tmp_path, sub.token, at)
        return service.load_subscription(tmp_path, sub.token)

    assert not service.card_today(opened(later - timedelta(days=4)), later)["back"]
    assert not service.card_today(opened(later - timedelta(hours=1)), later)["back"]  # an hour short of it
    opened(later - timedelta(days=4) + timedelta(days=31))
    sub = service.replace(sub, seen=(later - timedelta(days=4)).isoformat())
    service.save_subscription(tmp_path, sub)
    back = opened(later)
    shown = service.card_today(back, later)
    assert shown["back"] and not shown["turned"]
    turned = service.turn_card(tmp_path, back, later)
    card = service.card_today(turned, later)
    assert card["kind"] == "back" and card["gift"] and not card["swaps"]
    assert service.gifts_view(turned, 0)["waiting"] == service.gifts_view(sub, 0)["waiting"] + 1
    assert len(service.card_play(tmp_path, turned, later)["rounds"]) == 4
    done, _told = service.card_done(turned, {"back"}, later)
    # Away again in the same month: glad to see them, and no second card of the sort.
    assert not service.comes_back(done, later + timedelta(days=9))
    assert service.comes_back(done, datetime(2026, 11, 2, 8, tzinfo=UTC))


def test_coming_back_with_nothing_to_be_asked_is_a_session(tmp_path):
    sub, _algebra = _student(tmp_path)
    turned = service.turn_card(tmp_path, service.card_for_back(sub, NOW), NOW)
    card = service.card_today(turned, NOW)
    assert card["kind"] == "back" and card["focus"]
    assert service.card_play(tmp_path, turned, NOW) is None
    assert service.card_today(_session(tmp_path, turned, 12), NOW)["done"]


# -- on the pages -------------------------------------------------------------------------------------------


def _plain(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def _text(page) -> str:
    return _plain(page.text)


def test_today_deals_it_in_a_tap_and_lets_it_go_once_taken(tmp_path):
    sub, _algebra = _student(tmp_path)
    _deck(tmp_path, sub)
    at = f"/p/{sub.token}"
    with _web(tmp_path, NOW) as web:
        covered = web.get(at).text
        row = covered[covered.index('<form method="post" action="' + f"{at}/card/turn") :]
        row = row[: row.index("</form>")]
        assert 'id="day-card"' in row and 'data-region="#day-card"' in row  # put back alone (ui.js)
        assert "Card of the day October 2026: 0 of 12 Turn" in _plain(row)
        assert not any(t.name in covered for t in daycards.TRIALS.values())  # what it is stays covered
        turned = web.post(f"{at}/card/turn")
        assert turned.url.path == f"{at}/deck"  # the page Today takes the card from, lighter than Today
        name = service.card_today(service.load_subscription(tmp_path, sub.token), NOW)["name"]
        for page in (turned.text, web.get(at).text):
            assert 'class="card day-card is-turned"' in page and name in unescape(page)
        changed = web.post(f"{at}/card/turn", data={"swap": "1"})
        now = service.card_today(service.load_subscription(tmp_path, sub.token), NOW)
        assert now["name"] != name and "Change card" not in _text(changed)
        _keep(tmp_path, sub.token, lambda s: service.card_done(s, {now["kind"]}, NOW)[0])
        assert 'id="day-card"' not in web.get(at).text  # taken: Today has nothing more to say of it
        assert "1 of 12" in _text(web.get(f"{at}/deck"))
        assert web.get(f"/p/{'x' * 32}/deck").status_code == 404


def _keep(root, token: str, change) -> service.Subscription:
    kept = service.update_subscription(root, token, change)
    assert kept is not None
    return kept


def test_a_round_is_played_on_its_page_and_told_to_the_deck(tmp_path):
    sub, _algebra = _student(tmp_path)
    _deck(tmp_path, sub)
    _keep(tmp_path, sub.token, lambda s: _turned(tmp_path, s, "sure"))
    at = f"/p/{sub.token}/card"
    with _web(tmp_path, NOW) as web:
        page = web.get(f"{at}/play").text
        keys = re.findall(r'data-round data-key="([^"]+)"', page)
        assert len(keys) == 5 and page.count("data-maybe") == 10  # each answer as known or as a guess (D423)
        said = ",".join(f"{k}.{'00' if i == 0 else '11'}" for i, k in enumerate(keys))
        answer = web.post(
            f"{at}/play", data={"kind": "sure", "course": COURSE, "said": said, "missed": keys[0]}
        )
        assert answer.json() == {
            "said": ["Sure answers: 4 of 4 right.", "Guesses: 0 of 1 right."],
            "card": {"count": 1, "of": 12, "month": "October 2026", "gold": False},
        }
        again = web.post(f"{at}/play", data={"kind": "sure", "said": said})
        assert again.json()["card"] is None  # one card a day
        assert web.get(f"{at}/play").url.path == f"/p/{sub.token}/deck"
        assert web.post(f"/p/{'x' * 32}/card/play").status_code == 404


def test_a_page_says_what_it_played_and_no_other_trial_is_taken_by_it(tmp_path):
    sub, _algebra = _student(tmp_path)
    _deck(tmp_path, sub)
    _keep(tmp_path, sub.token, lambda s: _turned(tmp_path, s, "clean"))
    with _web(tmp_path, NOW) as web:
        for kind in ("clean", "sure", "blank"):  # a session is not done by saying so
            assert web.post(f"/p/{sub.token}/card/play", data={"kind": kind}).json()["card"] is None
        assert web.post(f"/p/{sub.token}/card/blank").url.path == f"/p/{sub.token}/deck"
    assert not service.card_today(service.load_subscription(tmp_path, sub.token), NOW)["done"]


def test_a_blank_page_sends_nothing_of_what_is_written_on_it(tmp_path):
    sub, _algebra = _student(tmp_path)
    _keep(tmp_path, sub.token, lambda s: _turned(tmp_path, s, "blank"))
    with _web(tmp_path, NOW) as web:
        page = web.get(f"/p/{sub.token}/card/play").text
        assert 'data-blank="180"' in page and "<textarea" in page
        field = re.search(r"<textarea[^>]*>", page)[0]
        before = page[: page.index(field)]
        assert " name=" not in field and before.count("<form") == before.count(
            "</form"
        )  # in no form, unnamed
        done = web.post(f"/p/{sub.token}/card/blank")
        assert str(done.url).endswith("/deck?taken=1") and "dk-slot is-new" in done.text
    assert service.card_today(service.load_subscription(tmp_path, sub.token), NOW)["done"]


def test_a_card_starts_its_own_session_and_the_end_tells_it(tmp_path):
    sub, _algebra = _student(tmp_path)
    _keep(tmp_path, sub.token, lambda s: _turned(tmp_path, s, "explain"))
    at = f"/p/{sub.token}"
    with _web(tmp_path, NOW) as web:
        assert web.post(f"{at}/card/focus").url.path == f"{at}/focus"
        running = service.load_subscription(tmp_path, sub.token)
        assert running.options["focus"]["goal"] == 25 and running.options["focus"]["explain"] is True
        assert service.focus_view(running, NOW)["ritual"]["explain"] is True  # the box is ticked already
        web.post(f"{at}/card/focus")  # a second tap starts no other
        same = service.load_subscription(tmp_path, sub.token)
        assert same.options["focus"]["started"] == running.options["focus"]["started"]
    end = NOW + timedelta(minutes=26)

    def ended(s: service.Subscription) -> service.Subscription:
        s = service.begin_focus(s, explain=True, now=NOW)
        return service.keep_finished_session(tmp_path, service.finish_focus(s, now=end), end)

    _keep(tmp_path, sub.token, ended)
    with _web(tmp_path, end) as web:
        assert "Card taken" not in _text(web.get(f"{at}/log"))  # not before it is explained
        _keep(tmp_path, sub.token, lambda s: service.explaining_over(s, True, end))
        assert "Card taken 1 of 12 · October 2026" in _text(web.get(f"{at}/log"))


def test_the_visit_after_some_days_finds_the_card_of_who_comes_back(tmp_path, monkeypatch):
    sub, _algebra = _student(tmp_path)
    monkeypatch.setattr(
        service.Store, "log_daily", lambda *_args, **_kw: True
    )  # each opening is a day's first
    days = [NOW, NOW + timedelta(days=5)]
    for at in days:
        with _web(tmp_path, at) as web:
            page = _text(web.get(f"/p/{sub.token}"))
    assert "A card was waiting for you, and a gift." in page and "Good to see you" in page


def test_a_deck_completed_becomes_a_poster(tmp_path):
    sub, _algebra = _student(tmp_path)
    cards_of = [[f"2026-10-{n:02}", "mix" if n % 2 else "sure"] for n in range(1, 13)]
    deck = {"months": {"2026-10": cards_of, "2026-11": cards_of[:3]}}
    sub = _keep(tmp_path, sub.token, lambda s: service.replace(s, options={**s.options, "deck": deck}))
    (gold,) = [p for p in service.posters_view(tmp_path, sub, NOW) if p["kind"] == "gold"]
    assert (gold["number"], gold["title"], gold["anchor"]) == (10, "Andromeda", "deck")
    assert gold["cards"].count("mix") == 6 and "October 2026" in gold["words"]
    with _web(tmp_path, NOW) as web:
        assert f"/p/{sub.token}/show#deck" in web.get(f"/p/{sub.token}/deck").text
        assert '"figure": {"stars"' in unescape(web.get(f"/p/{sub.token}/show").text)


def test_every_month_has_its_stars_where_they_are():
    assert len(monthsky.MONTHS) == len(daycards.SKIES) == 12
    for stars, threads in monthsky.MONTHS:
        assert {n for pair in threads for n in pair} == set(range(len(stars)))  # every star is joined
    for n in range(1, 13):
        drawn = monthsky.month(n)
        assert all(8 <= float(s[k]) <= 112 for s in drawn["stars"] for k in "xy")
        assert len(drawn["threads"]) == len(monthsky.MONTHS[n - 1][1])
    # Two that anybody can check in the sky: the Crown opens to the north, the Lion looks west.
    crown = [float(s["y"]) for s in monthsky.month(6)["stars"]]
    assert crown[0] < crown[3] > crown[6]
    lion = monthsky.MONTHS[2][0]
    assert lion[0][0] < lion[7][0]  # Regulus rises before Denebola


def test_the_owner_reads_what_decides_whether_it_stays_as_totals(tmp_path):
    sub, _algebra = _student(tmp_path)
    other, _algebra = _student(tmp_path)
    now = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: the last four whole weeks began on 12 October
    with Store(tmp_path).connection() as db:
        rows = [(sub.token, f"2026-10-{d}T09:00:00+00:00", "visit", "") for d in (13, 20, 27)]
        rows += [(other.token, "2026-10-13T09:00:00+00:00", "visit", "")]
        turned = [f"2026-10-{d}" for d in (13, 15, 20)] + ["2026-10-13"]  # one changed for another that day
        rows += [(sub.token, f"{d}T09:00:0{i}+00:00", "card turned", "") for i, d in enumerate(turned)]
        db.executemany("INSERT INTO events (token, at, kind, detail) VALUES (?, ?, ?, ?)", rows)
    kept = {"months": {"2026-10": [["2026-10-06", "mix"], ["2026-10-13", "sure"], ["2026-10-20", "clean"]]}}
    _keep(tmp_path, sub.token, lambda s: service.replace(s, options={**s.options, "deck": kept}))
    found = service.card_measures(tmp_path, now)
    assert found["have"] == found["compared"] == 2
    assert (found["active"], found["two"], found["taken"]) == (4, 1, 2)
    assert found["before"] == 0.0  # both plans were made the week they had it
    page = _metrics_page(tmp_path, now)
    assert "Two cards a week or more 1 / 4 · 25%" in page and sub.token not in page


def _metrics_page(root, now: datetime) -> str:
    key = "k" * 32
    config = Config(
        store=root, clock=lambda: now, background=False, sweep_every=None, remind_every=None, admin_token=key
    )  # fmt: skip
    with TestClient(create_app(config)) as web:
        return _text(web.get(f"/admin/{key}/metrics"))
