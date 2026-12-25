"""
Rewards to unlock (DECISIONS.md D206): the focus page's rings come with the sessions timed with
Focus and saved in the diary, the avatar's accessories with the level; what is locked is refused,
what is unlocked is chosen in one tap and drawn. The backdrops of then are places open to everyone
since D320 (tests/test_focus_places.py).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cps import service, social
from cps.store import Store
from cps.web.app import Config, create_app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOW = datetime(2026, 9, 29, 16, 0, tzinfo=UTC)


def _plan(tmp_path) -> service.Subscription:
    sub = service.new_subscription(
        subjects=[service.SubjectSpec("Algebra 3", None, familiarity=3)],
        start=date(2026, 9, 29),
        tz="Europe/Paris",
        ics=(EXAMPLES / "sample-semester.ics").read_bytes(),
        preferences=service.DEFAULT_PREFERENCES,
        now=NOW,
    )
    service.save_subscription(tmp_path, sub)
    return sub


def _timed(tmp_path, sub, n):
    """n sessions timed with Focus and saved in the diary, as the focus page saves them."""
    for k in range(n):
        social.create_post(
            Store(tmp_path),
            sub.token,
            "session",
            day=f"2026-09-{1 + k % 28:02d}",
            visibility="me",
            data={
                "course": "Algebra 3",
                "effort": 5,
                "progress": 3,
                "minutes": 25,
                "timed": True,
                "checked": True,
            },
            now=NOW,
        )


def test_rings_unlock_with_sessions_timed(tmp_path):
    sub = _plan(tmp_path)
    view = service.rewards_view(tmp_path, sub, NOW)
    assert view["sessions"] == 0
    assert [x["unlocked"] for x in view["rings"]] == [True, False, False, False, False, False]
    assert view["rings"][0]["chosen"]
    with pytest.raises(service.InvalidInput, match="unlocked after 5 sessions"):
        service.choose_look(tmp_path, sub, "ring", "gold", NOW)
    _timed(tmp_path, sub, 4)
    assert service.unlocks_next(tmp_path, sub, NOW) == ["Gold"]  # the fifth unlocks it
    _timed(tmp_path, sub, 1)
    chosen = service.choose_look(tmp_path, sub, "ring", "gold", NOW)
    assert service.focus_look(chosen) == {"ring": "gold"}
    gold = next(x for x in service.rewards_view(tmp_path, chosen, NOW)["rings"] if x["key"] == "gold")
    assert gold["unlocked"] and gold["chosen"] and gold["percent"] == 100
    with pytest.raises(service.InvalidInput, match="choose one of the options"):
        service.choose_look(tmp_path, sub, "ring", "rainbow", NOW)
    # A look saved under a name this version does not draw falls back to the first.
    odd = service.replace(sub, options={**sub.options, "look": {"ring": "rainbow"}})
    assert service.focus_look(odd)["ring"] == "vine"


def test_accessories_unlock_with_the_level(tmp_path):
    sub = _plan(tmp_path)
    spec = {**service.AVATAR_START, "head": "crown"}
    with pytest.raises(service.InvalidInput, match="unlocked at level 6"):
        service.set_avatar(sub, spec, level=5)
    worn = service.set_avatar(sub, spec, level=6)
    assert service.avatar_of(worn)["head"] == "crown"
    view = service.rewards_view(tmp_path, sub, NOW)
    assert [(x["key"], x["level"], x["unlocked"]) for x in view["accessories"]] == [
        ("mortarboard", 2, False),
        ("laurel", 4, False),
        ("crown", 6, False),
    ]
    assert all(x["key"] in service.AVATAR_PARTS["head"] for x in view["accessories"])


def test_the_pages_show_and_choose_the_rewards(tmp_path):
    sub = _plan(tmp_path)
    _timed(tmp_path, sub, 10)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        page = web.get(f"/p/{sub.token}/rewards").text
        assert "Focus rings" in page and "Avatar accessories" in page and "Level 6" in page
        assert page.count('class="rw-ring ring-') == len(service.REWARD_RINGS)
        answer = web.post(f"/p/{sub.token}/rewards/ring", data={"key": "gold"})
        assert answer.status_code == 200 and "Your focus page has its new look." in answer.text
        assert web.post(f"/p/{sub.token}/rewards/ring", data={"key": "aurora"}).status_code == 400  # at 15
        assert web.post(f"/p/{sub.token}/rewards/hat", data={"key": "x"}).status_code == 404
        saved = service.load_subscription(tmp_path, sub.token)
        assert service.focus_look(saved)["ring"] == "gold"
        avatar = web.get(f"/p/{sub.token}/avatar").text
        assert 'id="av-head-crown"' in avatar and "disabled" in avatar.split('id="av-head-crown"')[1][:40]


def test_a_gift_waits_after_the_first_session_and_a_little_later_each_time(tmp_path):
    """D350 (the owner: "slot machine behaviour in aesthetic terms, then let's add more rewards"): the box and
    the surprise of one, without what makes a slot machine hard to leave. A gift always has something the
    student has not got, when the next one comes is known, and none is lost by not coming back."""
    assert service.GIFT_AT[:5] == (1, 3, 6, 10, 15) and len(service.GIFT_AT) == len(service.GIFTS) == 14
    for part, name, _words in service.GIFTS:
        assert name in service.AVATAR_PARTS[part]
    sub = _plan(tmp_path)
    view = service.rewards_view(tmp_path, sub, NOW)["gifts"]
    assert (view["waiting"], view["left"], view["opened"], view["of"]) == (0, 1, [], 14)
    assert service.gift_earned(tmp_path, sub, NOW)  # the session about to be saved is the first
    with pytest.raises(service.InvalidInput, match="no gift to open yet"):
        service.open_gift(tmp_path, sub, NOW)
    _timed(tmp_path, sub, 4)  # two gifts: after the first session and after the third
    assert not service.gift_earned(tmp_path, sub, NOW)  # the fifth brings none; the sixth will
    view = service.rewards_view(tmp_path, sub, NOW)["gifts"]
    assert (view["waiting"], view["left"], view["percent"]) == (2, 2, 33)
    once = service.open_gift(tmp_path, sub, NOW)
    twice = service.open_gift(tmp_path, once, NOW)
    found = service.gifts_opened(twice)
    assert len(set(found)) == 2 and found[0] == service.gifts_opened(once)[0]  # kept in the order opened
    with pytest.raises(service.InvalidInput, match="no gift to open yet"):
        service.open_gift(tmp_path, twice, NOW)
    # Every gift opened, each thing has come once.
    _timed(tmp_path, sub, service.GIFT_AT[-1])
    for _n in range(12):
        twice = service.open_gift(tmp_path, twice, NOW)
    assert set(service.gifts_opened(twice)) == {(p, n) for p, n, _w in service.GIFTS}
    view = service.gifts_view(twice, 200)
    assert (view["waiting"], view["left"], view["percent"]) == (0, 0, 100)
    # Kept under a name this version does not draw, or twice, or as anything else: it is not counted.
    odd = service.replace(
        sub, options={**sub.options, "gifts": [["pal", "owl"], ["pal", "cat"], ["pal", "cat"], 3]}
    )
    assert service.gifts_opened(odd) == [("pal", "cat")]


def test_what_is_in_a_gift_is_worn_once_it_is_opened(tmp_path):
    sub = _plan(tmp_path)
    with pytest.raises(service.InvalidInput, match="still in one of Spark's gifts"):
        service.set_avatar(sub, {**service.AVATAR_START, "pal": "fox"})
    has = service.replace(sub, options={**sub.options, "gifts": [["pal", "fox"]]})
    worn = service.set_avatar(has, {**service.AVATAR_START, "pal": "fox"})
    assert service.avatar_of(worn)["pal"] == "fox"
    with pytest.raises(service.InvalidInput):  # no avatar to put it on yet: the maker makes one with it
        service.wear_gift(has, "pal", "fox")
    made = service.set_avatar(has, service.AVATAR_START)
    assert service.avatar_of(service.wear_gift(made, "pal", "fox"))["pal"] == "fox"
    with pytest.raises(service.InvalidInput):
        service.wear_gift(made, "scene", "space")
    # Worn already, it stays worn whatever the gifts say.
    kept = service.replace(worn, options={k: v for k, v in worn.options.items() if k != "gifts"})
    assert service.avatar_of(service.set_avatar(kept, service.avatar_of(kept)))["pal"] == "fox"


def test_the_pages_open_a_gift_and_put_it_on(tmp_path):
    sub = _plan(tmp_path)
    config = Config(store=tmp_path, clock=lambda: NOW, background=False, sweep_every=None, remind_every=None)
    with TestClient(create_app(config)) as web:
        at = f"/p/{sub.token}"
        page = web.get(f"{at}/rewards").text
        assert "The first is one session away" in page and "gf-tap" not in page
        assert "nothing here is sold" in page
        assert web.post(f"{at}/rewards/gift").status_code == 400  # none waits
        _timed(tmp_path, sub, 3)
        page = web.get(f"{at}/rewards").text
        assert "2 gifts are waiting for you" in page and "The next one in 3 sessions timed with Focus" in page
        assert '<i aria-label="2 gifts to open">2</i>' in web.get(f"{at}/you").text
        opened = web.post(f"{at}/rewards/gift", follow_redirects=False)
        assert opened.status_code == 303 and opened.headers["location"] == f"{at}/rewards?opened=1#gifts"
        kept = service.load_subscription(tmp_path, sub.token)
        (part, name) = service.gifts_opened(kept)[0]
        page = web.get(f"{at}/rewards?opened=1").text
        # No avatar yet: it is made with what came out; the maker tries it on, and Save keeps it.
        assert "is-opening" in page and f'href="{at}/avatar?wear={part}:{name}#maker"' in page
        maker = web.get(f"{at}/avatar?wear={part}:{name}").text
        assert f'id="av-{part}-{name}" value="{name}" checked' in maker
        assert "data-unsaved>" in maker and "data-unsaved hidden>" in web.get(f"{at}/avatar").text
        (other, still) = next(x for x in service.still_wrapped(kept) if x[0] == "pal")
        assert f'id="av-{other}-{still}"' not in maker and "/rewards#gifts" in maker
        assert f'value="{still}" checked' not in web.get(f"{at}/avatar?wear={other}:{still}").text
        # With an avatar, one tap puts it on.
        web.post(f"{at}/avatar", data=service.AVATAR_START)
        put = web.post(f"{at}/rewards/wear", data={"part": part, "key": name}, follow_redirects=False)
        assert (
            put.status_code == 303
            and "Done: your avatar has it now." in web.get(put.headers["location"]).text
        )
        assert service.avatar_of(service.load_subscription(tmp_path, sub.token))[part] == name
        assert web.post(f"{at}/rewards/wear", data={"part": other, "key": still}).status_code == 400
